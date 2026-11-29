"""Export reproducible run timings and separate evaluator/model change histories."""

import argparse
import csv
import json
import math
import statistics
from collections import Counter
from html import escape
from pathlib import Path


def summarize(directory: Path) -> dict:
    """Read saved evidence only; never infer a pass from a model's assertion."""
    report = json.loads((directory / "generation-report.json").read_text())
    ledger = json.loads((directory / "change-ledger.json").read_text())
    requests = ledger["evaluator_change_requests"]
    stage_changes = Counter(item["stage"] for item in requests)
    rejections = [
        item
        for item in report.get("progress_steps", [])
        if item.get("step") == "refining"
    ]
    stage_rejections = Counter(item.get("stage") for item in rejections)
    stages = []
    for name in dict.fromkeys([*report["stages"], *stage_changes]):
        stage = report["stages"].get(name)
        history = [*stage.get("runs", []), stage] if stage else []
        calls = [call for call in report["calls"] if call.get("stage") == name]
        stages.append(
            {
                "stage": name,
                "status": stage["status"] if stage else "separate QA reports",
                "stage_attempts": len(history),
                "seconds": (
                    None
                    if not stage or stage["status"] == "running"
                    else round(sum(row.get("seconds", 0) for row in history), 2)
                ),
                "logical_model_invocations": len(calls),
                "failed_model_invocations": sum(c["status"] == "failed" for c in calls),
                "cancelled_model_invocations": sum(
                    c.get("error") == "CancelledError" for c in calls
                ),
                "evaluator_change_requests": stage_changes[name],
                "recorded_validation_or_review_rejections": stage_rejections[name],
                "accuracy": None,
                "accuracy_basis": "not independently measured for this artifact",
            }
        )
    reviews, coding = [], []
    for call in report["calls"]:
        file = directory / call.get("file", "missing")
        if not file.is_file():
            continue
        value = json.loads(file.read_text())
        if call["schema"] == "ArtifactQualityReview":
            findings = value.get("findings", [])
            if findings:
                reviews.append(
                    {
                        "call": call["call"],
                        "stage": call["stage"],
                        "findings": findings,
                    }
                )
        if call["schema"] in {"CodingTurn", "ProjectRepair"}:
            patch = value.get("patch") if call["schema"] == "CodingTurn" else value
            if patch:
                coding.append(
                    {
                        "call": call["call"],
                        "stage": call["stage"],
                        "rationale": value.get("rationale", ""),
                        "proposed_patch": patch,
                        "application_status": "see coding journal/check evidence",
                    }
                )
    review_counts = Counter(item["stage"] for item in reviews)
    for stage in stages:
        stage["automated_reviews_with_findings"] = review_counts[stage["stage"]]
    model_timings = []
    for stage, schema in sorted({(c["stage"], c["schema"]) for c in report["calls"]}):
        samples = [
            c["latency_ms"]
            for c in report["calls"]
            if c["stage"] == stage
            and c["schema"] == schema
            and c.get("status") == "returned"
            and "latency_ms" in c
        ]
        if samples:
            model_timings.append(
                {
                    "stage": stage,
                    "schema": schema,
                    "returned_calls": len(samples),
                    "median_ms": statistics.median(samples),
                    "p95_ms": sorted(samples)[math.ceil(0.95 * len(samples)) - 1],
                    "max_ms": max(samples),
                }
            )
    result = {
        "run": ledger["run"],
        "generation_active_elapsed_seconds": report["elapsed_seconds"],
        "generation_elapsed_basis": (
            "cumulative evaluator process time; excludes gaps between resumed processes"
        ),
        "logical_model_invocations": len(report["calls"]),
        "wire_request_count": None,
        "wire_request_basis": (
            "Captured AIAE provider invocations only; SDK transport retries, cache "
            "calls and Codex conversation/tool requests are not counted separately"
        ),
        "user_scope_change_requests": ledger["user_scope_change_requests"],
        "evaluator_change_request_count": len(requests),
        "evaluator_change_requests": requests,
        "platform_fixes": ledger["platform_fixes"],
        "automated_reviews_with_findings": len(reviews),
        "automated_review_findings": reviews,
        "recorded_validation_or_review_rejections": rejections,
        "proposed_coding_patches": coding,
        "model_step_latency": model_timings,
        "stages": stages,
        "business_acceptance": (
            "not measured; human business/Japanese-language review required"
        ),
    }
    for name, filename in (
        ("independent_uat", "independent-japan-uat-report.json"),
        ("runtime_latency", "runtime-latency.json"),
        ("final_regression", "final-test-report.json"),
        ("browser", "independent-browser-report.json"),
        ("business_ui", "business-ui-journey-report.json"),
        ("verification_revision", "verification-revision-cr013.json"),
        ("source_qa_comparison", "final-source-qa-comparison.json"),
        ("demo", "demo-seed.json"),
        ("dataset_validation", "dataset-validation.json"),
        ("citation_validation", "context-citation-validity.json"),
    ):
        path = directory / filename
        result[name] = json.loads(path.read_text()) if path.exists() else None
    result["native_execution_history"] = []
    for path in sorted(directory.glob("native-check-*.json")):
        check = json.loads(path.read_text())
        result["native_execution_history"].append(
            {
                "file": path.name,
                **{
                    key: check.get(key)
                    for key in (
                        "tests_run",
                        "failures",
                        "errors",
                        "skipped",
                        "latency_ms",
                        "project_sha256",
                        "verification_sha256",
                    )
                },
            }
        )
    return result


def export(directory: Path) -> dict:
    """Write stage/call CSVs and full change detail for business and QA review."""
    summary = summarize(directory)
    (directory / "run-summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
    )
    calls = json.loads((directory / "generation-report.json").read_text())["calls"]
    columns = (
        "call",
        "started_at",
        "stage",
        "schema",
        "prompt",
        "status",
        "seconds",
        "latency_ms",
        "input_tokens",
        "output_tokens",
        "material_findings",
        "file",
    )
    with (directory / "model-calls.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(calls)
    with (directory / "stage-metrics.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summary["stages"][0]))
        writer.writeheader()
        writer.writerows(summary["stages"])
    write_html(directory, summary)
    return summary


def write_html(directory: Path, summary: dict) -> None:
    """Keep model and synthetic-input strings inert in the review report."""

    def table(columns: list[str], rows: list[list[object]]) -> str:
        return (
            '<div class="scroll"><table><thead><tr>'
            + "".join("<th>" + escape(c) + "</th>" for c in columns)
            + "</tr></thead><tbody>"
            + "".join(
                "<tr>"
                + "".join(
                    "<td>" + escape("not measured" if v is None else str(v)) + "</td>"
                    for v in row
                )
                + "</tr>"
                for row in rows
            )
            + "</tbody></table></div>"
        )

    html = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy"
content="default-src 'none'; style-src 'unsafe-inline'">
<title>Japan lead nurturing — evaluation</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4f7fb;color:#182536;
font:15px/1.6 system-ui}main{max-width:1300px;margin:auto;padding:28px 20px}
h1{font-size:30px}h2{margin-top:32px}nav{display:flex;gap:16px;flex-wrap:wrap}
a{color:#065ba9}.scroll{overflow:auto;background:white;border:1px solid #dae2ec}
table{width:100%;border-collapse:collapse;text-align:left}th,td{padding:12px;
border-bottom:1px solid #e3e8ef;vertical-align:top;overflow-wrap:anywhere}
th{background:#eaf0f7}pre{white-space:pre-wrap;overflow-wrap:anywhere}
</style><main><h1>Japan lead nurturing — evaluation</h1>
<p>Fresh synthetic evaluation using local AIAE production generation engines.
No governed API lifecycle approvals or human business sign-off are asserted.
Runtime decisions are POC rules; simulated attempts and internal handoffs do not
establish external delivery. All results below refer to this recorded candidate.</p>
<nav><a href="BRD.md">BRD</a><a href="business-rules.md">Business rules</a>
<a href="prototype.html">Prototype</a><a href="evaluation-report.html">Model detail</a>
<a href="run-summary.json">Raw summary</a><a href="model-calls.csv">Model call CSV</a>
<a href="stage-metrics.csv">Stage CSV</a><a href="source.zip">Source ZIP</a>
<a href="qa.zip">Frozen QA ZIP</a>
<a href="evaluation-evidence.zip">Evidence ZIP</a></nav>
<p><a href="http://127.0.0.1:5181">Open running application</a>
· Synthetic demo: <strong>japan-demo</strong> / <strong>JapanDemo2026!</strong></p>
<p><a href="FINAL-REPORT.md">Complete development and QA report</a></p>
"""
    html += "<h2>Measured generation and changes</h2>" + table(
        ["Measurement", "Value"],
        [
            [key.replace("_", " "), summary[key]]
            for key in (
                "generation_active_elapsed_seconds",
                "logical_model_invocations",
                "user_scope_change_requests",
                "evaluator_change_request_count",
                "automated_reviews_with_findings",
            )
        ],
    )
    html += "<p>Generation time includes failed and resumed attempts, excluding gaps "
    html += "between evaluator processes. Model calls can overlap. Transport retries "
    html += "and cache requests are not individually counted.</p>"
    html += "<p>Stage executions include selected-artifact runs and explicit evaluator "
    html += "revalidation; they are not all failed attempts. Original histories are "
    html += "retained in generation-report.json.</p>"
    html += "<p>Independent QA runs outside the engine. Its zero recorded engine "
    html += "executions and unmeasured engine time do not mean its workflow checks "
    html += "were unexecuted; their actual results are reported below.</p>"
    html += "<h2>Stages</h2>" + table(
        [
            "Stage",
            "Status",
            "Executions",
            "Seconds",
            "Model calls",
            "Evaluator CRs",
            "Reviews with findings",
        ],
        [
            [
                r[k]
                for k in (
                    "stage",
                    "status",
                    "stage_attempts",
                    "seconds",
                    "logical_model_invocations",
                    "evaluator_change_requests",
                    "automated_reviews_with_findings",
                )
            ]
            for r in summary["stages"]
        ],
    )
    html += "<h2>Evaluator change requests and platform fixes</h2>" + table(
        ["ID", "Stage", "Finding", "Change made", "Recheck", "Status"],
        [
            [
                r.get(k, "")
                for k in (
                    "id",
                    "stage",
                    "finding",
                    "change",
                    "verification",
                    "status",
                )
            ]
            for r in (summary["evaluator_change_requests"] + summary["platform_fixes"])
        ],
    )
    html += "<h2>Independent workflow correctness</h2>"
    uat = summary["independent_uat"]
    if uat:
        html += table(
            ["Case", "Result", "Milliseconds", "Observation"],
            [
                [
                    r.get(k, "")
                    for k in (
                        "name",
                        "status",
                        "latency_ms",
                        "detail",
                    )
                ]
                for r in uat["cases"]
            ],
        )
    else:
        html += "<p>Not executed yet. No accuracy result is asserted.</p>"
    final = summary["final_regression"]
    if final:
        html += "<h2>Frozen final regression</h2>" + table(
            ["Measurement", "Value"],
            [
                [key, final.get(key)]
                for key in (
                    "passed",
                    "passed_cases",
                    "failed_cases",
                    "not_run_cases",
                    "skipped_cases",
                    "automated_pass_rate",
                    "latency_ms",
                    "source_sha256",
                )
            ],
        )
    html += "<h2>Returned model-step latency</h2>" + table(
        ["Stage", "Step", "Calls", "Median ms", "p95 ms", "Max ms"],
        [list(row.values()) for row in summary["model_step_latency"]],
    )
    for label, key in (
        ("Runtime latency", "runtime_latency"),
        ("Independent browser checks", "browser"),
        ("Deployed business UI walkthrough", "business_ui"),
        ("Reviewed verifier fixture correction", "verification_revision"),
        ("Independent/final source comparison", "source_qa_comparison"),
        ("Native execution history", "native_execution_history"),
    ):
        html += "<h2>" + label + "</h2><pre>"
        html += escape(json.dumps(summary[key], indent=2, ensure_ascii=False))
        html += "</pre>"
    html += "<h2>Automated review change detail</h2>" + table(
        ["Call", "Stage", "Severity", "Issue", "Requested correction"],
        [
            [
                review["call"],
                review["stage"],
                f.get("severity"),
                f.get("issue"),
                f.get("correction"),
            ]
            for review in summary["automated_review_findings"]
            for f in review["findings"]
        ],
    )
    html += "<p>Automated review findings and proposed coding patches are distinct "
    html += "from evaluator requests. Complete patches and their evidence references "
    html += "are retained in the raw summary and coding journals.</p>"
    html += "<p>Predictive-model accuracy and human business acceptance have not "
    html += "been measured. Workflow pass rates apply only to executed cases.</p>"
    (directory / "run-summary.html").write_text(html + "</main></html>")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    arguments = parser.parse_args()
    result = export(arguments.directory)
    print(
        json.dumps(
            {
                key: result[key]
                for key in (
                    "run",
                    "generation_active_elapsed_seconds",
                    "logical_model_invocations",
                    "evaluator_change_request_count",
                    "automated_reviews_with_findings",
                )
            },
            indent=2,
        )
    )
