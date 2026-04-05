"""A single-file HTML report. It needs no network, fonts, or scripts."""

from __future__ import annotations

from html import escape
from typing import Any

from lexis.report import plots

_VERDICTS = {
    "supported": "Every check that could be run passed. This equation is a candidate and not a "
    "proven law: other equations may fit equally well.",
    "tentative": "The critical checks passed, but at least one other check did not. See below.",
    "unsupported": "At least one critical check failed. Do not rely on this equation.",
}

_CSS = """
:root{--ink:#1b2430;--muted:#5c6774;--line:#dfe4ea;--paper:#fff;--wash:#f4f6f9;--good:#17734f;
--warn:#9a5b00;--bad:#b3261e}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 system-ui,sans-serif}
main{max-width:1000px;margin:0 auto;padding:48px 24px 80px}
h1{font-size:30px;line-height:1.2;margin:0 0 4px}h2{font-size:20px;margin:44px 0 12px}
p{max-width:70ch}.muted{color:var(--muted)}
.equation{background:var(--wash);padding:28px 20px;margin:24px 0 16px;overflow-x:auto}
.equation math{font-size:26px}
.verdict{font-weight:650}.supported,.pass{color:var(--good)}.tentative{color:var(--warn)}
.unsupported,.fail{color:var(--bad)}
table{border-collapse:collapse;width:100%;font-size:14.5px}
th,td{text-align:left;padding:8px 12px 8px 0;border-bottom:1px solid var(--line);
vertical-align:top}th{color:var(--muted);font-weight:550}
td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
.scroll{overflow-x:auto}.plots{display:flex;flex-wrap:wrap;gap:24px}
svg{max-width:100%;height:auto}
code{font-size:13px;overflow-wrap:anywhere}
@media print{main{padding:0}}
"""


def render(name: str, result: dict[str, Any], config: dict[str, Any]) -> str:
    """Build the report for a finished run."""
    body = _ode(result) if result["kind"] == "ode" else _static(result)
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{escape(name)} | Lexis report</title><style>{_CSS}</style></head><body><main>"
        f"<h1>{escape(name)}</h1>{body}{_limits(result)}{_provenance(result, config)}"
        "</main></body></html>"
    )


def _number(value: float | None, digits: int = 4) -> str:
    return "n/a" if value is None else f"{value:.{digits}g}"


def _table(head: list[str], rows: list[list[str]]) -> str:
    top = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(cells) + "</tr>" for cells in rows)
    return (
        f"<div class='scroll'><table><thead><tr>{top}</tr></thead><tbody>{body}</tbody></table>"
        "</div>"
    )


def _td(text: str, number: bool = False) -> str:
    return f"<td class='n'>{text}</td>" if number else f"<td>{text}</td>"


def _verdict(verdict: str) -> str:
    label = f"<span class='verdict {verdict}'>{verdict.capitalize()}.</span>"
    return f"<p>{label} {_VERDICTS[verdict]}</p>"


def _checks(checks: list[dict[str, Any]]) -> str:
    words = {
        True: "<span class='pass'>Passed</span>",
        False: "<span class='fail'>Failed</span>",
        None: "<span class='muted'>Not run</span>",
    }
    rows = [
        [
            _td(escape(c["name"])),
            _td(words[c["passed"]]),
            _td("yes" if c["critical"] else "no"),
            _td(escape(c["detail"])),
        ]
        for c in checks
    ]
    return "<h2>Checks</h2>" + _table(["Check", "Result", "Critical", "Detail"], rows)


def _static(r: dict[str, Any]) -> str:
    best = next(c for c in r["candidates"] if c["chosen"])
    target = r["target"]
    rows = r["rows"]
    out = [
        f"<p class='muted'>Search for {escape(target)} as a function of "
        f"{escape(', '.join(r['inputs']))}. {rows['train']} training rows, "
        f"{rows['validation']} validation rows, {rows['test']} test rows. "
        f"{escape(r['cleaning'])}</p>",
        f"<div class='equation'>{best['mathml']}</div>",
        _verdict(best["verdict"]),
    ]
    if best["constants"]:
        out.append("<h2>Fitted constants</h2>")
        out.append(
            _table(
                ["Value", "95% interval", "Units"],
                [
                    [
                        _td(_number(c["value"], 6), True),
                        _td(f"{_number(c['low'], 6)} to {_number(c['high'], 6)}", True),
                        _td(escape(c["unit"] or "not checked")),
                    ]
                    for c in best["constants"]
                ],
            )
        )
        out.append("<p class='muted'>Constants are listed in the order they appear.</p>")
    out.append(_checks(best["checks"]))
    if best["predicted"]:
        out.append("<h2>Fit</h2><div class='plots'>")
        out.append(plots.fit(r["points"], best["predicted"], target))
        out.append(plots.residuals(r["points"], best["predicted"], target))
        out.append("</div>")
    out.append(
        "<h2>All candidates</h2><p>Lexis keeps the most accurate equation at each level of "
        "complexity. It picks the simplest one whose validation error is within two standard "
        "errors of the best.</p>"
    )
    out.append(plots.front(r["candidates"]))
    out.append(
        _table(
            ["Equation", "Complexity", "Validation error", "Test R²", "Found by", "Verdict"],
            [
                [
                    _td(
                        f"<code>{escape(c['short'])}</code>" + (" (chosen)" if c["chosen"] else "")
                    ),
                    _td(str(c["complexity"]), True),
                    _td(_number(c["validation_error"], 3), True),
                    _td(_number(c["test"]["r2"], 5) if c["test"] else "undefined", True),
                    _td("sparse regression" if c["method"] == "sparse" else "symbolic search"),
                    _td(f"<span class='{c['verdict']}'>{c['verdict']}</span>"),
                ]
                for c in r["candidates"]
            ],
        )
    )
    out.append("<h2>Simple fits for comparison</h2>")
    out.append(
        _table(
            ["Model", "Test RMSE", "Test R²"],
            [
                [_td(escape(k)), _td(_number(m["rmse"]), True), _td(_number(m["r2"]), True)]
                for k, m in {**r["baselines"], "chosen equation": best["test"] or {}}.items()
                if m
            ],
        )
    )
    s = r["search"]
    if s["epochs"]:
        out.append(
            f"<h2>Search</h2><p>{s['created']:,} candidates were created and {s['evaluated']:,} "
            f"were evaluated in {s['elapsed_s']} seconds and {s['epochs']} epochs. "
            f"{s['invalid']:,} were undefined on the data, {s['wrong_units']:,} had inconsistent "
            f"units (of which {s['repaired']:,} were repaired), and {s['duplicate']:,} were "
            f"repeats. The search stopped because of: {escape(s['stopped_by'])}.</p>"
        )
    return "".join(out)


def _ode(r: dict[str, Any]) -> str:
    out = [
        f"<p class='muted'>System of equations for {escape(', '.join(r['states']))} over "
        f"{escape(r['time'])}. {r['rows']['train']} training rows, {r['rows']['test']} held-out "
        "rows.</p><div class='equation'>",
        *(e["mathml"] for e in r["equations"]),
        "</div>",
        _verdict(r["verdict"]),
        "<h2>Simulation</h2><p>The system is integrated from a starting state only. The dashed "
        "line marks the start of the held-out part, where the simulation is started again.</p>",
        plots.paths(r),
    ]
    if len(r["states"]) >= 2:
        out.append(plots.phase(r))
    terms = [
        [
            _td(f"d{escape(e['state'])}/dt"),
            _td(f"<code>{escape(t['text'])}</code>"),
            _td(_number(t["value"], 5), True),
            _td(f"{_number(t['low'], 5)} to {_number(t['high'], 5)}", True),
            _td(f"{t['inclusion']:.0%}", True),
        ]
        for e in r["equations"]
        for t in e["terms"]
    ]
    if terms:
        out.append("<h2>Terms</h2>")
        out.append(
            _table(["Equation", "Term", "Coefficient", "95% interval", "Selected in"], terms)
        )
        out.append(
            "<p class='muted'>The last column is the share of resampled datasets in which the term "
            "was selected.</p>"
        )
    out.append(_checks(r["checks"]))
    if r["alternatives"]:
        out.append("<h2>Other derivative methods</h2>")
        out.append(
            _table(
                ["Method", "Equation"],
                [
                    [_td(escape(m)), _td(f"<code>d{escape(k)}/dt = {escape(v)}</code>")]
                    for m, system in r["alternatives"].items()
                    for k, v in system.items()
                ],
            )
        )
    return "".join(out)


def _limits(r: dict[str, Any]) -> str:
    items = [
        *r["notes"],
        "The equation was tested only inside the ranges covered by this dataset.",
        "Intervals come from resampling and do not cover errors in the form of the equation.",
        "No physical law was assumed. Only the constraints listed under Checks were applied.",
    ]
    return "<h2>Limitations</h2><ul>" + "".join(f"<li>{escape(i)}</li>" for i in items) + "</ul>"


def _provenance(r: dict[str, Any], config: dict[str, Any]) -> str:
    data = config["data"]
    versions = ", ".join(f"{k} {v}" for k, v in r["environment"].items())
    rows = [
        ("Data source", data["source"] or "not recorded"),
        ("Data licence", data["licence"] or "not recorded"),
        ("Data SHA-256", r["data_sha256"]),
        ("Seed", str(config["seed"])),
        ("Versions", versions),
    ]
    return "<h2>Reproduce</h2>" + _table(
        ["Item", "Value"], [[_td(k), _td(f"<code>{escape(v)}</code>")] for k, v in rows]
    )
