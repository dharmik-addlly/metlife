"""Reject placeholder verification without prescribing application behavior."""

import unittest
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.build.schemas import ProjectFile, VerificationSuite
from core.v1.services.build.verification_integrity import (
    bind_setup_json,
    missing_browser_reloads,
    reject_fixed_due_date_fixtures,
    reject_placeholder_assertions,
    reject_swallowed_http_setup,
    validate_fixture_literals,
)


class VerificationIntegrityTests(unittest.TestCase):
    def test_closed_http_client_is_caught_before_freezing(self):
        source = """import httpx
def test_sign_in():
    client = httpx.Client()
    with client:
        assert client.get("/first").is_success
    with client:
        assert client.get("/second").is_success
"""
        file = ProjectFile(path="test_login.py", content=source)
        with self.assertRaisesRegex(ValueError, "test_login.py:6: HTTP client"):
            validate_fixture_literals([file])
        file.content = source.replace(
            '    with client:\n        assert client.get("/second',
            "    client = httpx.Client()\n    with client:\n"
            '        assert client.get("/second',
        )
        validate_fixture_literals([file])

    def test_sign_in_helper_cannot_return_already_open_httpx_client_to_with(self):
        file = ProjectFile(
            path="test_sign_in.py",
            content="""import httpx
def signed_in():
    client = httpx.Client()
    response = client.post("/login")
    assert response.is_success
    return client
def test_task():
    with signed_in() as client:
        assert client.get("/tasks").is_success
""",
        )
        with self.assertRaisesRegex(ValueError, "test_sign_in.py:8: HTTP client"):
            validate_fixture_literals([file])
        file.content = file.content.replace("    return client", "    yield client")
        validate_fixture_literals([file])

    def test_status_only_setup_cannot_supply_a_json_record(self):
        text = """def test_record(assert_http_setup):
    lead = assert_http_setup(request("東京"), 201, step="Capture")
    lead_id = lead["record"]["id"]
    result = assert_http_setup(
        req, 200, step="Review",
    )
    if result.get("gate"):
        assert result["gate"] == "pending"
    assert_http_setup(req, 204, step="Confirm")
"""
        file = ProjectFile(path="test_record.py", content=text)
        with self.assertRaisesRegex(ValueError, "status only"):
            validate_fixture_literals([file])
        fixed = bind_setup_json(file)
        self.assertEqual(
            fixed.content,
            text.replace(
                'step="Capture"', 'expected_fields={}, step="Capture"'
            ).replace('step="Review"', 'expected_fields={}, step="Review"'),
        )
        self.assertEqual(file.content, text)
        self.assertIs(bind_setup_json(fixed), fixed)
        validate_fixture_literals([fixed])

    def test_setup_binding_preserves_explicit_assertions_and_unknown_calls(self):
        for code in (
            "obj = assert_http_setup(r, 200, step='A', expected_fields={'x': 1})"
            "\n    assert obj['x']",
            "obj = assert_http_setup(r, 200, step='A', **options)\n    assert obj['x']",
            "obj = assert_http_setup(r, 204, step='A')\n    assert obj is None",
            "obj = assert_http_setup(r, 204, step='A')"
            "\n    assert obj is None or obj['x']",
            "obj = assert_http_setup(r, 204, step='A')"
            "\n    xs = [obj['x'] for obj in records]",
            "obj = assert_http_setup(r, 204, step='A')"
            "\n    obj = other\n    assert obj['x']",
            "obj = client.assert_http_setup(r, 200, step='A')\n    assert obj['x']",
        ):
            file = ProjectFile(
                path="test_fixture.py",
                content="def test_x(assert_http_setup):\n    " + code,
            )
            self.assertIs(bind_setup_json(file), file)
            validate_fixture_literals([file])

    def test_control_requests_must_not_use_the_application_setup_fixture(self):
        body = """def control():
    return os.environ["AIAE_ACCEPTANCE_CONTROL_URL"].rstrip("/")
def test_freeze(assert_http_setup):
    request = Request(f"{control()}/session-clock/freeze", method="POST")
    assert_http_setup(request, 200, step="Freeze")
"""
        file = ProjectFile(path="test_time.py", content=body)
        for invalid in (
            body,
            body.replace("request, 200", 'Request(control()+"/clock/advance"), 200'),
            body.replace(
                'Request(f"{control()}/session-clock/freeze", method="POST")',
                'make_request("/clock/advance", base=control())',
            ).replace("    assert_http_setup", "    return assert_http_setup"),
            body.replace(
                'Request(f"{control()}/session-clock/freeze", method="POST")',
                'request_json("POST", "/clock/advance", base_url=control())',
            ),
        ):
            with self.assertRaisesRegex(ValueError, "only the application URL"):
                validate_fixture_literals(
                    [file.model_copy(update={"content": invalid})]
                )
        for valid in (
            body.replace("AIAE_ACCEPTANCE_CONTROL_URL", "AIAE_ACCEPTANCE_URL"),
            body.replace(
                'Request(f"{control()}/session-clock/freeze", method="POST")',
                'make_request("/clock/advance", base=app_url, payload=control())',
            ),
            body.replace(
                "    assert_http_setup(request",
                "    request = Request(app_url)\n    assert_http_setup(request",
            ),
            body.replace(
                'assert_http_setup(request, 200, step="Freeze")',
                "assert urlopen(request).status == 200",
            ),
        ):
            validate_fixture_literals([file.model_copy(update={"content": valid})])

    def test_setup_null_is_exact_and_cannot_supply_a_required_string(self):
        body = (
            "def prepare(assert_http_setup) -> str:\n"
            "    data = assert_http_setup(req, 200, step='Read', "
            "expected_fields={'key': None})\n"
            "    return data['key']\n"
        )
        file = ProjectFile(path="test_setup.py", content=body)
        with self.assertRaisesRegex(ValueError, "requires JSON null"):
            validate_fixture_literals([file])
        for variant in (
            body.replace("-> str:", "-> str | None:"),
            body.replace("'key': None", "'other': None"),
            body.replace("'key': None", "'key': 'required'"),
            body.replace("return data", "return other"),
        ):
            validate_fixture_literals([file.model_copy(update={"content": variant})])

    def test_setup_cannot_turn_an_http_error_into_empty_gate_state(self):
        path = "test_gate_setup.py"
        unsafe = ProjectFile(
            path=path,
            content=(
                "def test_pending_gate():\n"
                "    try:\n"
                "        with urllib.request.urlopen(req) as response:\n"
                "            items = json.load(response)['items']\n"
                "    except Exception:\n"
                "        items = []\n"
                "    assert items\n"
            ),
        )
        with self.assertRaisesRegex(ValueError, "HTTP test setup swallows"):
            reject_swallowed_http_setup([unsafe])
        visible = unsafe.model_copy(
            update={"content": unsafe.content.replace("items = []", "raise")}
        )
        reject_swallowed_http_setup([visible])

    def test_api_readback_cannot_replace_an_explicit_browser_reload(self):
        path = "test_register.py"
        suite = VerificationSuite(
            contract="Browser and API",
            files=[
                ProjectFile(
                    path=path,
                    content=(
                        "def test_saved_record():\n"
                        '    assert client.get("/records").status_code == 200\n'
                    ),
                )
            ],
            cases=[
                dict(
                    test_id="TC-006",
                    requirement_ids=["REQ-001"],
                    test_name="test_saved_record",
                )
            ],
        )
        source = AISource(
            artifact_id=UUID(int=1),
            display_name="Approved cases",
            category="test_case_baseline",
            media_type="text/markdown",
            content="TC-006: The record remains visible after a page refresh.",
        )
        self.assertIn("TC-006", missing_browser_reloads(suite, (source,))[path][0])
        suite.files[0].content = (
            "def test_saved_record(page):\n"
            "    page.reload()\n"
            "    assert page.get_by_text('Saved record').is_visible()\n"
        )
        self.assertEqual(missing_browser_reloads(suite, (source,)), {})

    def test_appointment_payload_dates_follow_the_branch_clock(self):
        file = ProjectFile(
            path="test_appointments.py",
            content=(
                "def test_list():\n"
                '    visit = "2026-04-10"\n'
                '    client.post("/appointments", json={"preferred_date": visit, '
                '"birth_date": "1980-02-01"})\n'
            ),
        )
        source = AISource(
            artifact_id=UUID(int=1),
            display_name="Approved cases",
            category="test_case_baseline",
            media_type="text/markdown",
            content=(
                "TC-001: Choose a preferred date after the current branch date. "
                "Example: 2026-04-10."
            ),
        )
        with self.assertRaisesRegex(ValueError, "line 2 \\(2026-04-10"):
            reject_fixed_due_date_fixtures([file], (source,))

    def test_due_date_fixture_remains_relative_unless_case_pins_date(self):
        file = ProjectFile(
            path="test_tasks.py",
            content=(
                'first = {"due_date": "2027-03-25T12:00:00Z"}\n'
                'second = {"due_date": "2027-03-26"}\n'
            ),
        )
        source = AISource(
            artifact_id=UUID(int=1),
            display_name="Approved cases",
            category="test_case_baseline",
            media_type="text/markdown",
            content="TC-001: Verify specifically the calendar date 2027-03-26.",
        )
        with self.assertRaises(ValueError) as error:
            reject_fixed_due_date_fixtures([file], (source,))
        self.assertIn("test_tasks.py: line 1 (2027-03-25", str(error.exception))
        self.assertNotIn("2027-03-26", str(error.exception))

        file.content = (
            "next_day = datetime.now(UTC) + timedelta(days=1)\n"
            'first = {"due_date": next_day.isoformat()}\n'
            'second = {"due_date": "2027-03-26"}\n'
        )
        reject_fixed_due_date_fixtures([file], (source,))

    def test_helper_schedule_keywords_keep_pinned_dates_and_report_all_literals(self):
        file = ProjectFile(
            path="test_setup.py",
            content=(
                "def setup():\n"
                '    when = "2026-06-20T10:00:00Z"\n'
                "    make_task(due_date=when)\n"
                '    make_task(scheduled_date="2026-06-21")\n'
                '    make_task(due_date="2026-06-22", birth_date="1980-01-02")\n'
                '    make_task("2026-06-23", due_date=clock.today(), **extra)\n'
            ),
        )
        cases = AISource(
            UUID(int=1),
            "Cases",
            "test_case_baseline",
            "text/markdown",
            "TC-001: Use the exact calendar date 2026-06-22.",
        )
        with self.assertRaises(ValueError) as caught:
            reject_fixed_due_date_fixtures([file], (cases,))
        detail = str(caught.exception)
        self.assertIn("line 2 (2026-06-20T10:00:00Z)", detail)
        self.assertIn("line 4 (2026-06-21)", detail)
        self.assertNotIn("2026-06-22", detail)
        self.assertNotIn("1980-01-02", detail)
        self.assertNotIn("2026-06-23", detail)

    def test_duplicate_columns_are_rejected_in_checks_and_shared_fixtures(self):
        for filename in ("test_storage.py", "conftest.py"):
            with self.subTest(filename=filename):
                file = ProjectFile(
                    path=filename,
                    content="params = {'column': 'id', 'column': 'status'}",
                )
                with self.assertRaisesRegex(
                    ValueError, f"{filename}:1: duplicate dictionary key 'column'"
                ):
                    validate_fixture_literals([file])
                file.content = "params = [('column', 'id'), ('column', 'status')]"
                validate_fixture_literals([file])

    def test_resolves_literal_alias_for_relative_date_case(self):
        file = ProjectFile(
            path="test_due_dates.py",
            content=(
                "def test_future_due_date():\n"
                '    future_due_date = "2026-04-05T17:00:00Z"\n'
                '    initial_due_date = "2026-04-10T17:00:00Z"\n'
                '    client.post("/tasks", json={"due_date": initial_due_date})\n'
                '    client.put("/tasks/1", json={"due_date": future_due_date})\n'
                "def test_exact_calendar_date():\n"
                '    future_due_date = "2026-02-28"\n'
                '    client.post("/tasks", json={"due_date": future_due_date})\n'
            ),
        )
        source = AISource(
            artifact_id=UUID(int=1),
            display_name="Approved cases",
            category="test_case_baseline",
            media_type="text/markdown",
            content=(
                "TC-012: Set a due date later than the creation date.\n"
                "The example sets a date of 2026-04-05.\n"
                "TC-065: Verify specifically the calendar date 2026-02-28."
            ),
        )
        with self.assertRaises(ValueError) as error:
            reject_fixed_due_date_fixtures([file], (source,))
        self.assertIn("line 2 (2026-04-05T17:00:00Z)", str(error.exception))
        self.assertIn("line 3 (2026-04-10T17:00:00Z)", str(error.exception))
        self.assertNotIn("2026-02-28", str(error.exception))

    def test_literal_payload_encoding_cannot_fail_before_the_request(self):
        for policy in ("strict", "surrogateescape"):
            code = (
                "def test_request():\n    payload = 'value\\ud800'.encode("
                f"'utf8', errors='{policy}')\n    assert response == 400\n"
            )
            with (
                self.subTest(policy=policy),
                self.assertRaisesRegex(ValueError, "literal test payload"),
            ):
                reject_placeholder_assertions(
                    [ProjectFile(path="test_api.py", content=code)]
                )
        intentional = (
            "def test_encoding():\n    with pytest.raises(UnicodeEncodeError):\n"
            "        'value\\ud800'.encode('utf8')\n"
        )
        reject_placeholder_assertions(
            [ProjectFile(path="test_encoding.py", content=intentional)]
        )

    def test_real_assertions_pass_but_all_placeholder_locations_are_reported(self):
        reject_placeholder_assertions(
            [
                ProjectFile(
                    path="test_real.py",
                    content="def test_real():\n    assert 1 + 1 == 2\n",
                )
            ]
        )
        files = [
            ProjectFile(
                path="test_fake.py",
                content=(
                    "def test_first():\n    assert True\n"
                    "def test_second():\n    assert result or True\n"
                    "class Tests:\n    def test_third(self):\n"
                    "        self.assertTrue(True)\n"
                ),
            )
        ]
        with self.assertRaises(ValueError) as failure:
            reject_placeholder_assertions(files)
        for name in ("test_first", "test_second", "test_third"):
            self.assertIn(name, str(failure.exception))
