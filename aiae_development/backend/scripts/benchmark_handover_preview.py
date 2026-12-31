"""Pair archive-first and manifest-first Handover file access on synthetic inputs."""

import argparse
import asyncio
import hashlib
import json
import math
import random
import unittest
from io import BytesIO
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from zipfile import ZipFile

from sqlalchemy import event

from core.v1.services.build.package_manifest import PackageManifest
from core.v1.services.build.reader import BuildReader
from tests.agent_stream_fakes import MemoryArtifactStorage


def distribution(times: list[float]) -> dict[str, float]:
    """Report the median and nearest-rank 95th percentile in milliseconds."""
    return {
        "median": round(median(times), 3),
        "p95": round(sorted(times)[math.ceil(0.95 * len(times)) - 1], 3),
    }


def benchmark_api() -> None:
    """Compare two first-preview paths through the same authorized HTTP application."""
    from tests.test_final_testing_lifecycle import FinalTestingLifecycleTests

    class PairedPreview(FinalTestingLifecycleTests):
        """Exercise both preview routes on the same rollback-isolated build."""

        async def measure(self) -> None:
            """Time cold access after approval and compare the returned README bytes."""
            build_id, final_id = await self.completed_build()
            approved = await self._stream(
                dict(
                    action="decide_final_tests",
                    artifact_id=final_id,
                    decision="approve",
                )
            )
            self.assertNotIn("workflow_failed", approved.text)
            url = f"/systems/{self.system.id}/builds/{build_id}"
            loop = asyncio.get_running_loop()
            self.addCleanup(loop.set_debug, loop.get_debug())
            loop.set_debug(False)
            queries = 0

            def count_statements(*args: object) -> None:
                """Count database round trips inside each timed request."""
                nonlocal queries
                queries += 1

            bind = self.session.sync_session.get_bind()
            event.listen(bind, "before_cursor_execute", count_statements)
            self.addCleanup(
                event.remove, bind, "before_cursor_execute", count_statements
            )
            pairs = 50
            arms = ("read_from_zip", "selected_preview")
            timings = {name: [] for name in (*arms, "warm_preview")}
            statements = {name: [] for name in timings}
            for pair in range(pairs):
                values = []
                for arm in arms if pair % 2 else reversed(arms):
                    with (
                        TemporaryDirectory() as temp,
                        patch(
                            "core.v1.services.build.handover._package_root",
                            return_value=Path(temp),
                        ),
                    ):
                        queries = 0
                        started = perf_counter()
                        if arm == "read_from_zip":
                            response = await self.client.get(url + "/handover.zip")
                            response.raise_for_status()
                            with ZipFile(BytesIO(response.content)) as zipped:
                                content = zipped.read("README.md")
                        else:
                            response = await self.client.get(
                                url + "/handover-preview", params={"path": "README.md"}
                            )
                            response.raise_for_status()
                            content = response.json()["content"].encode()
                        timings[arm].append((perf_counter() - started) * 1000)
                        statements[arm].append(queries)
                        values.append(content)
                        if arm == "selected_preview":
                            queries = 0
                            started = perf_counter()
                            response = await self.client.get(
                                url + "/handover-preview", params={"path": "README.md"}
                            )
                            response.raise_for_status()
                            warm = response.json()["content"].encode()
                            timings["warm_preview"].append(
                                (perf_counter() - started) * 1000
                            )
                            statements["warm_preview"].append(queries)
                            self.assertEqual(content, warm)
                self.assertEqual(values[0], values[1])
            print(
                json.dumps(
                    {
                        "pairs": pairs,
                        "units": "milliseconds",
                        "scope": (
                            "Local ASGI HTTP and PostgreSQL approval, synthetic build, "
                            "in-memory source storage, asyncio debug disabled. Cold "
                            "directories per arm, one repeat per direct preview."
                        ),
                        "median_sql_statements": {
                            name: median(counts) for name, counts in statements.items()
                        },
                        "results": {
                            name: distribution(times) for name, times in timings.items()
                        },
                    },
                    indent=2,
                )
            )

    trial = unittest.TestResult()
    PairedPreview("measure").run(trial)
    if trial.errors or trial.failures or trial.skipped:
        raise RuntimeError(str([*trial.errors, *trial.failures, *trial.skipped]))


async def main() -> None:
    """Measure file access after qualification and compare exact contents and modes."""
    results = {
        metric: []
        for metric in ("archive_first", "manifest_first", "first_zip", "cached_zip")
    }
    rng = random.Random(42)
    storage = MemoryArtifactStorage()
    for pair in range(20):
        entries = [("README.md", b"Installation and test instructions", False)]
        for index in range(48):
            content = rng.randbytes(32768)
            entries.append((f"project/file-{index}.bin", content, index % 5 == 0))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "manifest.json"
            for arm in (
                ("archive_first", "manifest_first")
                if pair % 2
                else ("manifest_first", "archive_first")
            ):
                started = perf_counter()
                if arm == "archive_first":
                    packed = await asyncio.to_thread(BuildReader._zip, entries)
                    with ZipFile(BytesIO(packed)) as archive:
                        names = archive.namelist()
                        preview = archive.read("README.md")
                else:
                    saved = await asyncio.to_thread(
                        PackageManifest.publish, path, entries, {}
                    )
                    names = list(saved.entries)
                    preview = await saved.read("README.md", storage)
                    assert not path.with_suffix(".zip").exists()
                results[arm].append((perf_counter() - started) * 1000)
                assert (
                    names == [name for name, _, _ in entries]
                    and preview == entries[0][1]
                )
            started = perf_counter()
            archive_path = await saved.archive(storage)
            results["first_zip"].append((perf_counter() - started) * 1000)
            started = perf_counter()
            assert await saved.archive(storage) == archive_path
            results["cached_zip"].append((perf_counter() - started) * 1000)
            with ZipFile(archive_path) as actual, ZipFile(BytesIO(packed)) as previous:
                for reference in previous.infolist():
                    entry = actual.getinfo(reference.filename)
                    assert entry.external_attr == reference.external_attr
                    assert (
                        hashlib.sha256(actual.read(entry)).digest()
                        == hashlib.sha256(previous.read(reference)).digest()
                    )
    print(
        json.dumps(
            {
                "pairs": 20,
                "entries": len(entries),
                "bytes_per_pair": sum(len(data) for _, data, _ in entries),
                "units": "milliseconds",
                "results": {key: distribution(times) for key, times in results.items()},
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--api",
        action="store_true",
        help="Measure authenticated HTTP using a rollback-isolated database",
    )
    if parser.parse_args().api:
        benchmark_api()
    else:
        asyncio.run(main())
