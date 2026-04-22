"""Local web server for the workbench.

It listens on 127.0.0.1 only. Requests must name a local host, and requests that change anything
must not come from another site, so a web page open in the same browser cannot drive it.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import signal
import subprocess
import sys
import threading
import webbrowser
from collections.abc import AsyncIterator, Awaitable, Callable
from importlib.resources import files
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from lexis import __version__
from lexis.data.library import EQUATIONS, SYSTEMS
from lexis.data.table import DataError, read_frame
from lexis.report.html import render
from lexis.runs.config import ConfigError, experiment_from, load_experiment
from lexis.runs.store import Run, RunError, list_runs, runs_root

LOCAL = ["127.0.0.1", "localhost"]
MAX_UPLOAD = 20 * 1024 * 1024
STATIC = Path(__file__).parent / "static"

_processes: dict[str, subprocess.Popen[bytes]] = {}


class NewRun(BaseModel):
    file: str
    experiment: dict[str, Any]


def create_app() -> FastAPI:
    app = FastAPI(title="Lexis", version=__version__, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[*LOCAL, "testserver"])

    @app.middleware("http")
    async def same_site_only(
        request: Request, proceed: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        origin = request.headers.get("origin")
        writes = request.method not in ("GET", "HEAD")
        if writes and origin is not None and urlsplit(origin).hostname not in LOCAL:
            return JSONResponse({"detail": "cross-site request refused"}, 403)
        return await proceed(request)

    @app.exception_handler(DataError)
    @app.exception_handler(ConfigError)
    async def bad_input(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 422)

    @app.exception_handler(RunError)
    async def no_run(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 404)

    @app.get("/api/samples")
    def samples() -> list[dict[str, str]]:
        out = [
            {
                "name": "kepler_1618",
                "title": "Kepler's planets, 1618",
                "about": "Six real planets for training. Orbits measured later for testing.",
                "group": "Real data",
            },
            {
                "name": "lynx_hare",
                "title": "Lynx and hare, 1900 to 1920",
                "about": "Yearly pelt counts from the Hudson's Bay Company.",
                "group": "Real data",
            },
        ]
        out += [
            {"name": n, "title": EQUATIONS[n].title, "about": "2% noise, 200 rows",
             "group": "Generated"}
            for n in ("pendulum", "gravity", "decay", "energy_total")
        ]  # fmt: skip
        out += [
            {"name": n, "title": SYSTEMS[n].title, "about": "Time series with 1% noise",
             "group": "Generated"}
            for n in ("lorenz", "van_der_pol")
        ]  # fmt: skip
        return out

    @app.post("/api/samples/{name}")
    def sample(name: str) -> dict[str, Any]:
        text, suggested = _sample(name)
        return {**_store(text.encode(), f"{name}.csv"), "suggested": suggested}

    @app.post("/api/files")
    async def upload(file: UploadFile = File()) -> dict[str, Any]:
        content = await file.read(MAX_UPLOAD + 1)
        if len(content) > MAX_UPLOAD:
            raise HTTPException(413, "The file is larger than 20 MB.")
        return _store(content, file.filename or "data.csv")

    @app.get("/api/runs")
    def runs() -> list[dict[str, Any]]:
        return [_brief(run) for run in list_runs()]

    @app.post("/api/runs", status_code=201)
    def start(request: NewRun) -> dict[str, str]:
        path = _uploads() / Path(request.file).name
        if not path.is_file():
            raise HTTPException(404, "Load the data file again.")
        raw = dict(request.experiment)
        raw["data"] = {**raw.get("data", {}), "path": str(path)}
        run = Run.create(experiment_from(raw))
        _launch(run)
        return {"id": run.id}

    @app.get("/api/runs/{run_id}")
    def run(run_id: str) -> dict[str, Any]:
        found = Run.open(run_id)
        error = None
        if (found.folder / "error.json").exists():
            error = found.read("error.json").get("message")
        return {
            **_brief(found),
            "config": found.read("config.json"),
            "result": found.result,
            "error": error,
        }

    @app.get("/api/runs/{run_id}/events")
    def events(run_id: str) -> StreamingResponse:
        return StreamingResponse(_follow(Run.open(run_id)), media_type="text/event-stream")

    @app.post("/api/runs/{run_id}/cancel")
    def cancel(run_id: str) -> dict[str, str]:
        found = Run.open(run_id)
        process = _processes.pop(found.id, None)
        if process is not None and process.poll() is None:
            _stop(process)
            if found.status != "done":
                found.write("error.json", {"status": "cancelled", "message": "Stopped by you."})
                found.log({"type": "end", "status": "cancelled"})
        return {"status": found.status}

    @app.get("/api/runs/{run_id}/report", response_class=HTMLResponse)
    def report(run_id: str) -> str:
        found = Run.open(run_id)
        result = found.result
        if result is None:
            raise HTTPException(409, "This run has no result yet.")
        return render(found.experiment.name, result, found.read("config.json"))

    if STATIC.is_dir():
        app.mount("/", StaticFiles(directory=STATIC, html=True), name="workbench")
    return app


def _sample(name: str) -> tuple[str, dict[str, Any]]:
    folder = files("lexis.examples")
    if name in ("kepler_1618", "lynx_hare"):
        suggested = load_experiment(Path(str(folder / f"{name}.toml"))).to_dict()
        suggested["data"].pop("path")
        return (folder / f"{name}.csv").read_text(), suggested
    if name in EQUATIONS:
        law = EQUATIONS[name]
        data = law.sample(200, 0.02)
        head = ",".join(f"{k} [{law.units[k]}]" for k in data.columns)
        rows = zip(*data.columns.values(), strict=True)
        text = "\n".join([head, *(",".join(f"{v:.6g}" for v in row) for row in rows)])
        return text, {"kind": "static", "unit_mode": "infer", "data": {"target": law.target}}
    if name in SYSTEMS:
        columns = SYSTEMS[name].sample(1500, 0.01)
        rows = zip(*columns.values(), strict=True)
        text = "\n".join([",".join(columns), *(",".join(f"{v:.6g}" for v in r) for r in rows)])
        degree = 3 if name == "van_der_pol" else 2
        return text, {"kind": "ode", "ode": {"time": "t"}, "sparse": {"degree": degree}}
    raise HTTPException(404, "There is no sample with that name.")


def _uploads() -> Path:
    folder = runs_root().parent / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _store(content: bytes, name: str) -> dict[str, Any]:
    suffix = ".tsv" if name.lower().endswith((".tsv", ".tab")) else ".csv"
    path = _uploads() / f"{hashlib.sha256(content).hexdigest()[:20]}{suffix}"
    path.write_bytes(content)
    try:
        frame, units = read_frame(path)
    except DataError as error:
        path.unlink()
        raise DataError(str(error).replace(path.name, name)) from error
    numeric = set(frame.select_dtypes("number").columns)
    head = frame.head(6).astype(object).where(frame.head(6).notna(), None)
    return {
        "file": path.name,
        "name": Path(name).stem,
        "rows": len(frame),
        "columns": [
            {
                "name": c,
                "unit": units.get(c, ""),
                "numeric": c in numeric,
                "missing": int(frame[c].isna().sum()),
            }
            for c in frame.columns
        ],
        "preview": [[_plain(v) for v in row] for row in head.itertuples(index=False)],
    }


def _plain(value: Any) -> Any:
    return value.item() if hasattr(value, "item") else value


def _brief(run: Run) -> dict[str, Any]:
    config = run.read("config.json")
    out = {
        "id": run.id,
        "name": config["name"],
        "kind": config["kind"],
        "status": run.status,
        "verdict": None,
        "equations": [],
    }
    result = run.result
    if result is not None:
        chosen = (
            result["equations"]
            if result["kind"] == "ode"
            else [c for c in result["candidates"] if c["chosen"]]
        )
        names = result["states"] if result["kind"] == "ode" else [result["target"]]
        out["verdict"] = result["verdict"] if result["kind"] == "ode" else chosen[0]["verdict"]
        out["equations"] = [
            {"name": n, "latex": c["latex"]} for n, c in zip(names, chosen, strict=True)
        ]
    return out


def _launch(run: Run) -> None:
    """Run in a separate process group, so that cancelling also stops its workers."""
    env = {**os.environ, "LEXIS_HOME": str(runs_root().parent.resolve())}
    with (run.folder / "output.log").open("wb") as log:
        _processes[run.id] = subprocess.Popen(
            [sys.executable, "-c", "from lexis.cli import main; main()", "execute", run.id],
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
            start_new_session=True,
        )


def _stop(process: subprocess.Popen[bytes]) -> None:
    if hasattr(os, "killpg"):
        os.killpg(process.pid, signal.SIGTERM)
    else:
        process.terminate()
    try:
        process.wait(5)
    except subprocess.TimeoutExpired:
        process.kill()


async def _follow(run: Run) -> AsyncIterator[str]:
    """Send events as they are written, then finish."""
    path = run.folder / "events.jsonl"
    position = 0
    while True:
        status = run.status
        if path.exists():
            with path.open() as file:
                file.seek(position)
                while (line := file.readline()).endswith("\n"):
                    position = file.tell()
                    yield f"data: {line}\n"
                    if json.loads(line)["type"] == "end":
                        return
        process = _processes.get(run.id)
        stopped = process is not None and process.poll() is not None
        if status not in ("running",) or stopped:
            final = "failed" if stopped and status in ("running", "interrupted") else status
            yield f"data: {json.dumps({'type': 'end', 'status': final})}\n\n"
            return
        await asyncio.sleep(0.15)


def serve(port: int, browser: bool) -> None:
    url = f"http://127.0.0.1:{port}"
    print(f"Lexis workbench: {url} (press Ctrl+C to stop)")
    if browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    try:
        uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")
    finally:
        for process in _processes.values():
            if process.poll() is None:
                _stop(process)
