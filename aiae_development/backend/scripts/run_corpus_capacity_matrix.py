"""Run matched synthetic corpus experiments and publish an aggregated local report."""

import argparse
import concurrent.futures
import json
import math
import platform
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import date
from importlib.metadata import version
from pathlib import Path


def _sample(
    out: Path, mode: str, pages: int, variant: str, trials: list[str]
) -> list[dict]:
    """Run a fresh isolated measurement for this invocation."""
    args = [
        sys.executable,
        "-m",
        "scripts.benchmark_corpus_requests",
        "--pages",
        str(pages),
        "--format",
        mode,
        "--variant",
        variant,
        "--runs",
        *trials,
        "--output",
        str(out),
    ]
    with out.with_suffix(".log").open("w") as log:
        subprocess.run(args, stdout=log, stderr=subprocess.STDOUT, check=True)
    return json.loads(out.read_text())


def series(settings: tuple[str, int, Path, int]) -> list[dict]:
    """Counterbalance searchable and scanned strategies with isolated storage."""
    mode, pages, directory, repeats = settings
    orders = (
        ("45k", "90k", "section"),
        ("90k", "section", "45k"),
        ("section", "45k", "90k"),
    )
    rows = []
    for rep in range(repeats):
        scanned = ("section", "45k") if rep % 2 == 0 else ("45k", "section")
        variants = orders[rep % 3] if mode == "searchable" else scanned
        for variant in variants:
            runs = ["cold", "warm"]
            if variant == "section" and rep == 0 and mode == "searchable":
                runs += ["local", "shared"]
            out = directory / f"{mode}-{pages}-{variant}-{rep}.json"
            samples = _sample(out, mode, pages, variant, runs)
            rows.extend(dict(row, repetition=rep + 1) for row in samples)
    return rows


def _cohort_errors(rows: list[dict], expected: set[tuple]) -> list[list]:
    """Require each scheduled fixture, trial and repetition exactly once."""
    recorded = Counter(
        (r["format"], r["pages_each"], r["variant"], r["trial"], r.get("repetition"))
        for r in rows
    )
    return [
        [*key, f"expected {int(key in expected)}, recorded {recorded[key]}"]
        for key in sorted(expected | recorded.keys(), key=str)
        if recorded[key] != int(key in expected)
    ]


def _run_error(row: dict) -> str | None:
    """Verify the corpus, capacity, evidence and recovery counters for this trial."""
    calls, trial = row["generation_requests"], row["trial"]
    seconds = row.get("seconds")
    if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds <= 0:
        return "invalid duration"
    if (
        row["documents"] != 100
        or row.get("remote_model_sends") != 0
        or not 0 <= row.get("max_concurrent_requests", -1) <= 4
    ):
        return "unexpected corpus or execution limits"
    if trial == "interrupt":
        if (
            row["status"] != "provider_timeout"
            or row.get("index_status") != "indexing"
            or calls.get("map") != 5
            or row.get("verified_groups_before_interruption") != 4
            or not row.get("pending_groups_in_current_document")
        ):
            return "missing interrupted checkpoint"
        return None
    if (
        row["status"] != "complete"
        or row.get("material_assertions") != 602
        or row.get("missing_assertions") != 0
    ):
        return "incomplete material evidence"
    if trial == "warm" and any(calls.values()):
        return "warm run repeated extraction"
    if trial == "cold" and (
        not calls.get("map")
        or row["format"] == "scanned"
        and calls.get("ocr") != row["pages_each"] * row["documents"]
    ):
        return "incomplete cold extraction"
    if row["variant"] != "section":
        return None
    groups = row.get("indexed_groups", 0)
    reused = row.get("reused_groups")
    if (
        row.get("index_status") != "complete"
        or row.get("indexed_documents") != row["documents"]
        or row.get("indexed_pages") != row["pages_each"] * row["documents"]
        or row.get("source_or_quote_mismatches") != 0
        or row.get("quote_positions_checked", 0) <= 0
        or groups <= 0
        or reused is None
        or reused + calls.get("map", 0) != groups
        or trial == "cold"
        and reused != 0
    ):
        return "incomplete section verification"
    if trial == "recovered" and reused != 4:
        return "did not resume the four verified groups"
    if trial in {"local", "shared"} and (
        calls.get("map") != 1
        or row.get("changed_dependency_bindings")
        != (1 if trial == "local" else row["documents"])
    ):
        return "incorrect dependency reuse"
    return None


def report(rows: list[dict], repeats: int, final: list[dict]) -> dict:
    """Aggregate timings and disclose the use of a local oracle."""
    groups = {}
    for row in rows:
        group = (row["format"], row["pages_each"], row["variant"], row["trial"])
        groups.setdefault(group, []).append(row)
    expected = {
        (mode, pages, variant, trial, rep)
        for mode in ("searchable", "scanned")
        for pages in (100, 200)
        for variant in (
            ("45k", "90k", "section") if mode == "searchable" else ("45k", "section")
        )
        for trial in ("cold", "warm")
        for rep in range(1, repeats + 1)
    }
    expected.update(
        ("searchable", pages, "section", trial, 1)
        for pages in (100, 200)
        for trial in ("local", "shared")
    )
    expected.update(
        ("searchable", 100, "section", trial, None)
        for trial in ("interrupt", "recovered")
    )
    safeguard = {
        ("searchable", 200, "section", trial, None)
        for trial in ("cold", "warm", "local", "shared")
    }
    errors = _cohort_errors(rows, expected)
    invalid = {tuple(issue[:4]) for issue in errors}
    errors.extend(["final replay", *e] for e in _cohort_errors(final, safeguard))
    for label, records in (("matrix", rows), ("final replay", final)):
        for row in records:
            if issue := _run_error(row):
                if label == "matrix":
                    invalid.add(
                        (row["format"], row["pages_each"], row["variant"], row["trial"])
                    )
                errors.append(
                    [
                        label,
                        row["format"],
                        row["pages_each"],
                        row["variant"],
                        row["trial"],
                        issue,
                    ]
                )
    scores = []
    for key, results in sorted(groups.items()):
        verified = key not in invalid and key[3] != "interrupt"
        times = [r["seconds"] for r in results] if key not in invalid else []
        scores.append(
            dict(
                format=key[0],
                pages_each=key[1],
                strategy=key[2],
                trial=key[3],
                samples=len(results),
                median_seconds=round(statistics.median(times), 3) if times else None,
                nearest_rank_p95_seconds=max(times) if times else None,
                verified_pages_per_second=(
                    round(
                        results[0]["documents"] * key[1] / statistics.median(times), 2
                    )
                    if verified
                    else None
                ),
                median_local_invocations={
                    kind: statistics.median(
                        r["generation_requests"].get(kind, 0) for r in results
                    )
                    for kind in ("map", "reduction", "ocr")
                },
                peak_process_rss_mib=max(r["peak_process_rss_mib"] for r in results),
                all_verified=verified,
            )
        )
    paired = []
    for pages in (100, 200):
        for mode in ("searchable", "scanned"):
            variants = ("90k", "section") if mode == "searchable" else ("section",)
            for variant in variants:
                for trial in ("cold", "warm"):
                    key = (mode, pages, variant, trial)
                    candidate = groups.get(key, [])
                    control = (mode, pages, "45k", trial)
                    baseline = groups.get(control, [])
                    if key in invalid or control in invalid:
                        continue
                    old = [r["seconds"] for r in baseline]
                    new = [r["seconds"] for r in candidate]
                    paired.append(
                        {
                            "format": mode,
                            "pages_each": pages,
                            "trial": trial,
                            "baseline": "45k",
                            "candidate": variant,
                            "pairs": repeats,
                            "median_change_percent": round(
                                (statistics.median(new) / statistics.median(old) - 1)
                                * 100,
                                2,
                            ),
                            "p95_change_percent": round(
                                (max(new) / max(old) - 1) * 100, 2
                            ),
                            "candidate_peak_mib": max(
                                r["peak_process_rss_mib"] for r in candidate
                            ),
                            "baseline_peak_mib": max(
                                r["peak_process_rss_mib"] for r in baseline
                            ),
                        }
                    )
    return {
        "assessment": {
            "local_controlled_capacity": "failed" if errors else "passed",
            "failed_runs": errors,
            "rollout": (
                "Hold. Review opt-in project evidence and provider measurements "
                "before changing defaults."
            ),
            "scope": (
                "The benchmark checks 602 seeded assertions per completed run. "
                "Accuracy on other documents requires independent evaluation."
            ),
        },
        "runtime": {
            "python": platform.python_version(),
            "pypdf": version("pypdf"),
            "pillow": version("pillow"),
            "system": platform.system(),
            "architecture": platform.machine(),
        },
        "fixture": "controlled-corpus-v1",
        "date": date.today().isoformat(),
        "verification": (
            "Every successful strategy must contain all 602 fixture controls. "
            "The section index also checks every stored quote offset and "
            "reconstructs all source text. The baseline exposes no equivalent "
            "durable section offsets. One deterministic provider timeout tests "
            "recovery. Production retry frequency requires operational telemetry."
        ),
        "method": (
            "Each run uses 100 locally generated PDFs. Searchable and raster "
            "versions contain the same lines. A deterministic extraction oracle "
            "stands in for the provider. OCR uses known raster bytes after "
            "real PDF page splitting. Every searchable strategy starts in an "
            "isolated process with cold caches, then repeats warm. Strategies "
            "rotate across repetitions. Four workloads share one host, so "
            "filesystem and CPU contention influence timing. Repeated background "
            "shares PDF content streams, making these PDFs physically smaller "
            "than many ordinary documents. This affects parsing and warm-cache timing."
        ),
        "timing": (
            "Source preparation and the independent material assertions are timed. "
            "Fixture creation is excluded. Quote verification is timed separately. "
            "RSS is the process high-water mark, including fixture creation. "
            "Nearest-rank p95 is the slowest sample in these small cohorts."
        ),
        "model_usage": (
            "The trial made zero remote calls. It measures local oracle "
            "invocations, including retries. Provider tokens, provider latency, "
            "semantic model quality and real OCR accuracy need separate trials."
        ),
        "command": (
            f"python -m scripts.run_corpus_capacity_matrix --repeats {repeats} "
            "--results <results-directory> --output <report.json>"
        ),
        "settings": {
            "documents": 100,
            "prepared_source_bytes": 150000,
            "source_bytes": 12000,
            "map_bytes": [45000, 90000],
            "section_bytes": 45000,
            "project_concurrency": 4,
            "max_ocr_pages_per_document": 200,
        },
        "measurements": scores,
        "comparisons": paired,
        "runs": rows,
        "unclassified_passage_check": {
            "purpose": (
                "An additional 20,000-page replay exercises the final conservative "
                "fallback for an omitted untagged passage."
            ),
            "runs": final,
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repeats", type=int, choices=(1, 2, 3), default=3)
    args = parser.parse_args()
    args.results.mkdir(exist_ok=True, parents=True)
    # Isolate concurrent and repeated invocations. Older files remain available
    # for inspection and cannot replace measurements from the current code.
    folder = Path(tempfile.mkdtemp(prefix="matrix-", dir=args.results.resolve()))
    settings = [
        (mode, n, folder, args.repeats)
        for n in (100, 200)
        for mode in ("searchable", "scanned")
    ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rows = [r for group in pool.map(series, settings) for r in group]
    rows += _sample(
        folder / "interruption.json",
        "searchable",
        100,
        "section",
        ["interrupt", "recovered"],
    )
    final = _sample(
        folder / "final-sections.json",
        "searchable",
        200,
        "section",
        ["cold", "warm", "local", "shared"],
    )
    result = report(rows, args.repeats, final)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    if result["assessment"]["failed_runs"]:
        raise SystemExit(
            "Capacity checks failed. See failed_runs in the output report."
        )
