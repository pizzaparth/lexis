import json

import pytest
from fastapi.testclient import TestClient

from lexis.server.app import create_app

SMALL = {
    "islands": 2,
    "population": 60,
    "evaluations_per_epoch": 300,
    "max_epochs": 2,
    "workers": 1,
}


@pytest.fixture
def client():
    return TestClient(create_app())


def follow(client, run_id):
    with client.stream("GET", f"/api/runs/{run_id}/events") as stream:
        return [json.loads(line[6:]) for line in stream.iter_lines() if line.startswith("data: ")]


def test_upload_run_and_report(client):
    rows = "\n".join(f"{m},{a},{m * a}" for m in range(1, 8) for a in range(1, 8))
    text = "m [kg],a [m/s^2],F [N]\n" + rows
    file = client.post("/api/files", files={"file": ("force.csv", text)}).json()
    assert [c["unit"] for c in file["columns"]] == ["kg", "m/s^2", "N"]
    assert file["rows"] == 49

    experiment = {
        "name": "Force",
        "unit_mode": "infer",
        "units": {"m": "kg", "a": "m/s^2", "F": "N"},
        "data": {"target": "F"},
        "search": SMALL,
    }
    started = client.post("/api/runs", json={"file": file["file"], "experiment": experiment})
    assert started.status_code == 201
    run_id = started.json()["id"]
    events = follow(client, run_id)
    assert events[0]["type"] == "start"
    assert events[-1] == {"type": "end", "status": "done"}

    run = client.get(f"/api/runs/{run_id}").json()
    assert run["verdict"] == "supported"
    assert run["equations"] == [{"name": "F", "latex": r"a\,m"}]
    assert "<math" in client.get(f"/api/runs/{run_id}/report").text
    assert [r["id"] for r in client.get("/api/runs").json()] == [run_id]


def test_cancel(client):
    file = client.post("/api/samples/gravity").json()
    experiment = {"data": {"target": "F"}, "search": {**SMALL, "max_epochs": 100000}}
    run_id = client.post("/api/runs", json={"file": file["file"], "experiment": experiment}).json()[
        "id"
    ]
    assert client.post(f"/api/runs/{run_id}/cancel").json() == {"status": "cancelled"}
    assert follow(client, run_id)[-1]["status"] == "cancelled"
    assert client.get(f"/api/runs/{run_id}/report").status_code == 409


def test_failed_run_reports_why(client):
    file = client.post("/api/files", files={"file": ("c.csv", "x,y\n1,2\n2,2\n3,2\n4,2\n5,2\n")})
    body = {"file": file.json()["file"], "experiment": {"data": {"target": "y"}, "search": SMALL}}
    run_id = client.post("/api/runs", json=body).json()["id"]
    assert follow(client, run_id)[-1]["status"] == "failed"
    assert "constant" in client.get(f"/api/runs/{run_id}").json()["error"]


@pytest.mark.parametrize("name", ["kepler_1618", "lynx_hare", "pendulum", "lorenz"])
def test_samples_load(client, name):
    assert name in {s["name"] for s in client.get("/api/samples").json()}
    data = client.post(f"/api/samples/{name}").json()
    assert data["rows"] > 10
    assert data["suggested"]["kind"] in ("static", "ode")


def test_mistakes_get_clear_answers(client):
    bad = client.post("/api/files", files={"file": ("empty.csv", "")})
    assert bad.status_code == 422
    assert "empty.csv" in bad.json()["detail"]
    file = client.post("/api/samples/pendulum").json()["file"]
    body = {"file": file, "experiment": {"sede": 1}}
    assert "unknown setting sede" in client.post("/api/runs", json=body).json()["detail"]
    assert client.post("/api/runs", json={**body, "file": "../x"}).status_code == 404
    assert client.get("/api/runs/nope").status_code == 404


def test_other_sites_cannot_drive_the_server(client):
    evil = {"origin": "https://evil.example"}
    assert client.post("/api/samples/pendulum", headers=evil).status_code == 403
    assert client.get("/api/runs", headers={"host": "evil.example"}).status_code == 400
    assert client.post(
        "/api/samples/pendulum", headers={"origin": "http://localhost:5173"}
    ).is_success
