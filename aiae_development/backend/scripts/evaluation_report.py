"""Export a readable, inert companion to measured lifecycle evaluation JSON.

This report displays observed timings and executable results without turning model
review coverage into an accuracy claim or asserting production approval.
"""

import json
from collections import defaultdict
from html import escape
from math import ceil
from pathlib import Path
from statistics import median


def write_evaluation_report(
    directory: Path, report: dict, *, title: str = "Auth and CRUD lifecycle evidence"
) -> None:
    """Summarize recorded attempts and tests; escape all model-owned labels."""
    steps = defaultdict(list)
    for call in report["calls"]:
        steps[(call.get("stage", "unknown"), call["schema"])].append(call)
    step_rows = []
    for (stage, schema), calls in steps.items():
        latencies = sorted(
            c["latency_ms"]
            for c in calls
            if c["status"] == "returned" and c.get("latency_ms") is not None
        )
        step_rows.append(
            [
                stage,
                schema,
                len(calls),
                sum(c["status"] == "failed" for c in calls),
                sum(c.get("material_findings", 0) for c in calls),
                round(sum(c.get("seconds", 0) for c in calls), 2),
                len(latencies),
                round(median(latencies), 2) if latencies else "Not measured",
                latencies[ceil(len(latencies) * 0.95) - 1]
                if latencies
                else "Not measured",
                "Not measured",
            ]
        )
    stage_rows = []
    for stage, item in report["stages"].items():
        history = [*item.get("runs", []), item]
        stage_rows.append(
            [
                stage,
                item["status"],
                item["attempt"],
                round(sum(r.get("seconds", 0) for r in history), 2),
                sum(r.get("request_changes", 0) for r in history),
                "Not measured",
            ]
        )

    def table(headings: list[str], rows: list[list[object]]) -> str:
        """Keep report values inert, including malicious test names or errors."""
        return (
            '<div class="scroll"><table><thead><tr>'
            + "".join("<th>" + escape(h) + "</th>" for h in headings)
            + "</tr></thead><tbody>"
            + "".join(
                "<tr>"
                + "".join("<td>" + escape(str(v)) + "</td>" for v in row)
                + "</tr>"
                for row in rows
            )
            + "</tbody></table></div>"
        )

    tests = "<p>Final regression has not completed.</p>"
    independent = "<p>Independent final application checks have not completed.</p>"
    independent_path = directory / "independent-japan-uat-report.json"
    if not independent_path.exists():
        independent_path = directory / "independent-auth-crud-report.json"
    if independent_path.exists():
        observed = json.loads(independent_path.read_text())
        independent = table(
            ["Behavior", "Result", "Milliseconds", "Diagnostic"],
            [
                [c["name"], c["status"], c["latency_ms"], c.get("detail", "")]
                for c in observed["cases"]
            ],
        )
    final_path = directory / "final-test-report.json"
    if final_path.exists():
        final = json.loads(final_path.read_text())
        tests = table(
            ["Test", "Requirements", "Native function", "Result", "Diagnostics"],
            [
                [
                    c["test_id"],
                    ", ".join(c["requirement_ids"]),
                    c["test_name"],
                    c["automated_result"],
                    json.dumps(c.get("diagnostics", [])),
                ]
                for c in final["cases"]
            ],
        )
    html = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy"
content="default-src 'none'; style-src 'unsafe-inline'">
<title>REPORT_TITLE</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f7fa;color:#182536;
font:15px/1.6 system-ui}main{max-width:1280px;margin:auto;padding:32px 24px}
h1{font-size:30px;letter-spacing:-.6px;margin:0}h2{font-size:20px;margin:36px 0 12px}
p{max-width:95ch;color:#4c5b6c}a{color:#075bb5}nav{display:flex;flex-wrap:wrap;gap:18px}
.scroll{overflow:auto;background:#fff;border:1px solid #dce3ec;border-radius:8px}
table{border-collapse:collapse;width:100%;text-align:left}th,td{padding:12px 16px;
border-bottom:1px solid #e7ecf2;vertical-align:top}th{font-size:12px;background:#f9fafb;
text-transform:uppercase;letter-spacing:.04em;white-space:nowrap}td{overflow-wrap:anywhere}
tr:last-child td{border-bottom:0}tbody tr:hover{background:#f7faff}
@media(max-width:600px){main{padding:20px 12px}h1{font-size:24px}}
</style><main><h1>REPORT_TITLE</h1>
<p>Real model generation and isolated execution on a synthetic application brief.
This evaluation asserts no production or human approval. Model reviews are not
accuracy measurements. Business accuracy requires independently labeled
business UAT.</p>
<nav><a href="generation-report.json">Raw timings and attempts</a>
<a href="final-test-report.json">Final test evidence</a>
<a href="dataset-validation.json">ER constraint checks</a>
<a href="prototype-browser.json">Browser checks and known findings</a>
INDEPENDENT_LINK
<a href="source.zip">Source ZIP</a><a href="qa.zip">QA ZIP</a></nav>
""".replace("REPORT_TITLE", escape(title)).replace(
        "INDEPENDENT_LINK",
        f'<a href="{independent_path.name}">Independent application checks</a>'
        if independent_path.exists()
        else "",
    )
    summary_path = directory / "verification-summary.json"
    if summary_path.exists():
        summary = json.loads(summary_path.read_text())
        backend = summary["backend_tests"]
        final = summary["final_application_tests"]
        http = summary["independent_http_checks"]
        html += "<h2>Last verified execution</h2>"
        html += table(
            ["Verification", "Passed", "Failed", "Skipped"],
            [
                [
                    "Backend unit/integration",
                    backend["passed"],
                    backend["failed"],
                    backend["skipped"],
                ],
                [
                    "Final application regression",
                    final["total"] - final["failed"] - final["skipped"],
                    final["failed"],
                    final["skipped"],
                ],
                ["Independent HTTP checks", http["passed"], http["failed"], 0],
            ],
        )
        html += (
            "<p>Verified source: <code>"
            + escape(summary["source_sha256"])
            + "</code>. "
        )
        html += '<a href="verification-summary.json">Summary and known findings</a> · '
        html += '<a href="evaluation-evidence.zip">Download evidence ZIP</a></p>'
    native_history_path = directory / "native-acceptance-history.json"
    if native_history_path.is_file():
        history = json.loads(native_history_path.read_text())
        if history:
            latest = history[-1]
            html += "<h2>Latest measured native run</h2>"
            html += table(
                ["Reported cases", "Results", "Source SHA-256"],
                [
                    [
                        latest["native_cases_reported"],
                        json.dumps(latest["results"]),
                        latest["source_sha256"],
                    ]
                ],
            )
            html += (
                "<p>Source-bound automated results; fixture and environment failures "
                "can also affect them. This does not establish production accuracy "
                "or acceptance of a later source revision. "
                '<a href="native-acceptance-history.json">Case evidence</a></p>'
            )
    html += "<h2>Lifecycle stages</h2>"
    html += table(
        [
            "Stage",
            "Status",
            "Attempts",
            "Total seconds",
            "Candidate refinements",
            "Accuracy",
        ],
        stage_rows,
    )
    html += "<h2>Model steps</h2><p>Counts include generation, review and repair. "
    html += (
        "Summed request times can overlap during parallel execution. Latency samples "
        "include returned logical calls with recorded timings; p95 uses nearest rank. "
        "Candidate refinements count stage correction events, including automated "
        "reviews; internal build retries are recorded separately. These are not "
        "business change approvals or exact provider wire request counts.</p>"
    )
    html += table(
        [
            "Stage",
            "Step",
            "Invocations",
            "Request failures",
            "Material findings",
            "Seconds",
            "Latency samples",
            "Median ms",
            "p95 ms",
            "Accuracy",
        ],
        step_rows,
    )
    html += "<h2>Frozen final acceptance results</h2>" + tests
    html += "<h2>Independent application checks</h2>" + independent + "</main></html>"
    for filename, label in (
        ("final-test-report.json", "Final test evidence"),
        ("dataset-validation.json", "ER constraint checks"),
        ("prototype-browser.json", "Browser checks and known findings"),
        ("source.zip", "Source ZIP"),
        ("qa.zip", "QA ZIP"),
    ):
        if not (directory / filename).is_file():
            html = html.replace(f'<a href="{filename}">{label}</a>', "")
    (directory / "evaluation-report.html").write_text(html)
