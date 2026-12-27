"""Exercise the CLI against the HTTP command contracts without network access."""

import json
import unittest
from uuid import uuid4

import httpx

from model.api.v1.build_code import DecideCodeReviewAction, StartCodeAction
from scripts.repository_agent import endpoint, execute, parser, payload


class RepositoryAgentCliTests(unittest.TestCase):
    def setUp(self):
        self.system = str(uuid4())
        self.run = str(uuid4())
        self.root = "https://example.invalid/api/v1/"
        self.args = ["--system", self.system]

    def test_discovered_plan_fetches_details_and_does_not_decide(self):
        actions = []

        def request(req):
            actions.append(req.method)
            if req.method == "POST":
                self.assertEqual(
                    req.url.path, f"/api/v1/systems/{self.system}/agent-stream"
                )
                proposal = StartCodeAction.model_validate_json(req.content)
                self.assertTrue(proposal.discover_paths)
                result = dict(
                    system_id=self.system,
                    run_id=self.run,
                    state="awaiting_plan_approval",
                )
                return httpx.Response(
                    200,
                    text=": keepalive\n\nevent: code_plan_proposed\ndata: "
                    + json.dumps(result)
                    + "\n\n",
                )
            self.assertEqual(
                req.url.path, f"/api/v1/systems/{self.system}/code-runs/{self.run}"
            )
            return httpx.Response(
                200, json={"id": self.run, "plan": {"files": ["a.py"]}}
            )

        args = parser().parse_args(
            self.args
            + [
                "plan",
                "--version",
                str(uuid4()),
                "--context",
                str(uuid4()),
                "--repo",
                "project",
                "--discover",
                "--intent",
                "Repair eligibility calculation",
            ]
        )
        with httpx.Client(
            base_url=self.root, transport=httpx.MockTransport(request)
        ) as client:
            self.assertEqual(execute(client, args)["plan"]["files"], ["a.py"])
        self.assertEqual(actions, ["POST", "GET"])

    def test_run_requires_terminal_event_and_expected_scope(self):
        args = parser().parse_args(self.args + ["run", self.run])
        for name, run, step in (
            ("workflow_failed", self.run, "complete"),
            ("code_run_progress", str(uuid4()), "complete"),
            ("code_run_progress", self.run, "code_edited"),
        ):
            data = json.dumps(
                dict(system_id=self.system, run_id=run, step=step, state="edits_ready")
            )
            with (
                self.subTest(name=name, step=step),
                httpx.Client(
                    base_url=self.root,
                    transport=httpx.MockTransport(
                        lambda _, name=name, data=data: httpx.Response(
                            200, text=f"event: {name}\ndata: {data}\n\n"
                        )
                    ),
                ) as client,
                self.assertRaises(ValueError),
            ):
                execute(client, args)

    def test_review_binds_explicit_decision_to_hash(self):
        args = parser().parse_args(
            self.args + ["decide-review", self.run, "approve", "--hash", "a" * 64]
        )
        decision = DecideCodeReviewAction.model_validate(payload(args))
        self.assertEqual(decision.diff_sha256, "a" * 64)
        args.hash = "bad"
        with self.assertRaises(ValueError):
            payload(args)

    def test_token_destination_requires_tls_or_loopback(self):
        self.assertEqual(
            endpoint("http://localhost:8000/api/v1"), "http://localhost:8000/api/v1/"
        )
        for url in (
            "http://example.invalid",
            "https://user@host",
            "http://localhost@evil.invalid",
            "",
        ):
            with self.assertRaises(ValueError):
                endpoint(url)
