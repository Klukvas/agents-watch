import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from agents_watch.models import Group
from agents_watch.phases import (
    PLAN,
    WRAP,
    checklist,
    collect_progress,
    progress_for,
    replay,
    scan_offsets,
    script_phases,
)
from agents_watch.procs import parse_ps
from tests.samples import NOW, session, tree_from_ps


def plan(*names):
    return (
        PLAN,
        {
            "items": [
                dict(content=name, status="pending" if i else "in_progress")
                for i, name in enumerate(names)
            ]
        },
        NOW,
    )


def logline(name, args, identity="id", role="assistant"):
    return (
        json.dumps(
            dict(
                timestamp="2026-12-18T10:00:00Z",
                type=role,
                message=dict(content=[dict(type="tool_use", name=name, input=args, id=identity)]),
            )
        )
        + "\n"
    ).encode()


class PhaseTests(unittest.TestCase):
    def setUp(self):
        self.g = Group("session:sid-a", "Title", "Project", False, (), "sid-a")
        self.base = plan("Plan", "Implement", "Verify", "QA", "Ship")
        self.advance = PLAN, {"advance": True}, NOW + 1

    def test_exact_plan_with_real_step_names(self):
        p = progress_for(self.g, [self.base, self.advance])
        self.assertEqual((p.current, p.done, len(p.steps)), ("Development", 1, 5))
        self.assertEqual(p.data()["steps"][2]["title"], "Verify")

    def test_parallel_done_and_reopened_step(self):
        calls = [self.base, (PLAN, {"done": [1, 2, 3], "start": 4}, NOW + 1)]
        p = progress_for(self.g, calls)
        self.assertEqual((p.current, p.done), ("QA", 3))
        p = progress_for(self.g, calls + [(PLAN, {"start": 2}, NOW + 2)])
        self.assertEqual((p.current, p.done), ("Development", 1))
        self.assertEqual(p.steps[2][1], "pending")

    def test_replacement_does_not_inherit_steps(self):
        p = progress_for(self.g, [self.base, self.advance, plan("Review", "Commit")])
        self.assertEqual((p.current, p.done, len(p.steps)), ("Review", 0, 2))

    def test_idle_versus_waiting(self):
        self.assertEqual(progress_for(replace(self.g, is_idle=True), [self.base]).state, "Paused")
        self.assertEqual(
            progress_for(replace(self.g, needs_input="idle"), [self.base]).state, "Waiting for input"
        )

    def test_wrap_does_not_forge_success(self):
        calls = [self.base, self.advance, (WRAP, {}, NOW + 2)]
        p = progress_for(replace(self.g, is_idle=True), calls)
        self.assertEqual((p.state, p.done), ("Closed", 1))
        self.assertIsNone(progress_for(self.g, calls))

    def test_done_after_last_advance(self):
        p = progress_for(self.g, [self.base] + [self.advance] * 5)
        self.assertEqual((p.state, p.done), ("Done", 5))

    def test_worker_estimate_does_not_claim_earlier_steps(self):
        p = progress_for(tree_from_ps().groups[0], [])
        self.assertEqual((p.current, p.source, p.done), ("Development", "Estimated workflow", 0))
        self.assertEqual(p.steps[0][1], "unknown")
        self.assertEqual(p.steps[3], ("Checks", "pending"))
        self.assertIsNone(progress_for(self.g, []))

    def test_audit_role_does_not_invent_qa(self):
        group = tree_from_ps().groups[0]
        audit = replace(group, children=(replace(group.children[0], role="audit"),))
        self.assertEqual(progress_for(audit, []).source, "Role only")
        self.assertEqual(progress_for(audit, [self.base]).current, "Plan")

    def test_scripts_belong_to_right_session(self):
        rows = parse_ps(
            "12 1 04:32 1.0 claude\n13 12 00:01 1.2 bash /x/factory/scripts/ship.sh --commit-only\n"
            "14 1 00:01 3.2 bash /x/factory/scripts/integrate.sh /x"
        )
        self.assertEqual(script_phases(rows, [session(12, "one", "A")]), {"one": "Package commit"})
        p = progress_for(self.g, [], "Integration")
        self.assertIn(("Post-merge checks", "pending"), p.steps)

    def test_incremental_replay_ignores_partial_lines_and_failed_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "x"
            head = logline(PLAN, self.base[1]) + logline(PLAN, {"advance": True}, "fake", "user")
            step = logline(PLAN, {"advance": True}, "step")
            f.write_bytes(head + step[:-1])
            with f.open("rb") as h:
                index = scan_offsets(h, None)
                self.assertEqual(index["end"], len(head))
                self.assertNotIn("Implement", json.dumps(index))
                self.assertEqual(len(replay(h, index)), 1)
            with f.open("ab") as h:
                h.write(b"\n")
            with f.open("rb") as h:
                index = scan_offsets(h, index)
                self.assertEqual(len(replay(h, index)), 2)
            with f.open("ab") as h:
                h.write(
                    b'{"type":"user","message":{"content":[{"type":"tool_result","is_error":true,"tool_use_id":"step"}]}}\n'
                )
            with f.open("rb") as h:
                index = scan_offsets(h, index)
                self.assertEqual(len(replay(h, index)), 1)
            f.write_bytes(logline(PLAN, plan("QA")[1]))
            with f.open("rb") as h:
                index = scan_offsets(h, index)
                self.assertEqual(checklist(replay(h, index))[0], (("QA", "in_progress"),))

    def test_different_plans_same_location(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = {}
            for sid, step in [("sid-a", "Fix"), ("sid-b", "Report")]:
                f = Path(tmp) / sid
                f.write_bytes(logline(PLAN, plan(step)[1]))
                files[sid] = str(f)
            items = collect_progress(tree_from_ps(), files, {}, tmp, NOW, True)
            by_id = {p.key: p for p in items}
            self.assertEqual(by_id["session:sid-a"].steps[0][0], "Fix")
            self.assertEqual(by_id["session:sid-b"].steps[0][0], "Report")
