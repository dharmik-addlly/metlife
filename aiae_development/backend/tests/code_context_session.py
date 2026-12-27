"""Controlled persistence failures around real Git worktrees and filesystem patches."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from model.database.v1 import CodeFileChange


class CodeContextSession:
    def __init__(self, fixture):
        self.fixture = fixture
        (
            self.pending_rows,
            self.pending_events,
            self.events,
            self.changes,
            self.checks,
        ) = [], [], [], [], []
        self.plan_approved, self.current_version, self.feedback = True, None, None
        self.add = Mock(side_effect=self.pending_rows.append)
        self.scalar = AsyncMock(side_effect=self.read_scalar)
        self.scalars = AsyncMock(side_effect=self.read_scalars)
        self.commit = AsyncMock(side_effect=self.persist)
        self.refresh = AsyncMock()
        self.rollback = AsyncMock(side_effect=self.undo)
        self.saved = None

    def record_event(self, session, run, kind, payload, actor, correlation):
        run.event_sequence += 1
        self.pending_events.append(
            SimpleNamespace(
                event_type=kind, payload=payload, sequence=run.event_sequence
            )
        )

    async def persist(self):
        self.events.extend(self.pending_events)
        self.pending_events.clear()
        self.changes.extend(
            row for row in self.pending_rows if isinstance(row, CodeFileChange)
        )
        self.pending_rows.clear()
        run = self.fixture.__dict__.get("run")
        if run:
            self.saved = (run.state, run.event_sequence, run.state_version)

    async def undo(self):
        self.pending_events.clear()
        self.pending_rows.clear()
        if self.saved:
            run = self.fixture.run
            run.state, run.event_sequence, run.state_version = self.saved

    async def read_scalar(self, statement):
        sql = str(statement)
        if "pg_try_advisory_xact_lock" in sql:
            return True
        if "systems.working_version_id" in sql:
            return self.current_version or self.fixture.run.system_version_id
        if "FROM approvals" in sql and len(statement.selected_columns) == 1:
            return uuid4() if self.plan_approved else None
        if "FROM approvals" in sql:
            return SimpleNamespace(comment=self.feedback) if self.feedback else None
        parameters = list(statement.compile().params.values())
        kind = next(
            (
                value
                for value in parameters
                if value in ("PlanProposed", "PatchApplied")
            ),
            None,
        )
        for event in reversed(self.events):
            if event.event_type != kind:
                continue
            if (
                "patch_id" in parameters
                and event.payload.get("patch_id") not in parameters
            ):
                continue
            return event
        return None

    async def read_scalars(self, statement):
        sql = str(statement)
        if "FROM code_file_changes" in sql:
            values = self.changes
        elif "event_type IN" in sql:
            values = [
                event
                for event in self.events
                if event.event_type
                in (
                    "BuildAssessed",
                    "CodeReviewAssessed",
                    "ReviewDecisionRecorded",
                )
            ]
        else:
            values = [
                event for event in self.events if event.event_type == "PatchApplied"
            ]
        return SimpleNamespace(all=lambda: values)
