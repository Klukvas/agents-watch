import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from uuid import UUID

from agents_watch.dashboard import group_url, history_row
from agents_watch.desktop import desktop_data
from agents_watch.models import Extras
from agents_watch.needs_input import Marker
from agents_watch.outcome import classify_outcome
from agents_watch.records import agent_records
from agents_watch.tree import build_tree
from tests.samples import CLAUDE, NOW, session, tree_from_ps


class DesktopTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = sqlite3.connect(self.root / "state_5.sqlite")
        self.hist = sqlite3.connect(self.root / "thread_history_1.sqlite")
        self.addCleanup(self.state.close)
        self.addCleanup(self.hist.close)
        self.state.execute("""CREATE TABLE threads(id,name,cwd,source,model,reasoning_effort,
                          agent_nickname,agent_path,updated_at,archived,originator)""")
        self.hist.execute("""CREATE TABLE thread_turns(thread_id,turn_id,rollout_ordinal,status,
                           started_at,completed_at,duration_ms)""")

    def add(
        self, i, source="vscode", status="inProgress", age=30, archived=0, origin="Codex Desktop"
    ):
        sid = str(UUID(int=i))
        if isinstance(source, int):
            source = json.dumps(
                {"subagent": {"thread_spawn": {"parent_thread_id": str(UUID(int=source))}}}
            )
        self.state.execute(
            "INSERT INTO threads VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                sid,
                "a | bash=/test",
                "/proj/task",
                source,
                "model",
                "low",
                None,
                None,
                NOW - age,
                archived,
                origin,
            ),
        )
        self.hist.execute(
            "INSERT INTO thread_turns VALUES(?,?,?,?,?,?,?)",
            (sid, str(i), 1, status, NOW - age, None if status == "inProgress" else NOW - 2, 28000),
        )
        self.state.commit()
        self.hist.commit()
        return sid

    def read(self):
        groups, events, warning = desktop_data(NOW, folder=self.root)
        self.assertFalse(warning)
        return groups, events

    def test_only_real_live_desktop_chat(self):
        sid = self.add(1)
        self.add(2, "exec")
        self.add(3, archived=1)
        self.add(4, age=90000)
        self.add(5, origin="codex_exec")
        groups, events = self.read()
        self.assertEqual((len(groups), len(events)), (1, 0))
        self.assertEqual(group_url(groups[0]), "codex://threads/" + sid)
        tree = build_tree([], [], [], [], NOW, desktop=groups)
        self.assertEqual(tree.total, 1)
        self.assertFalse(agent_records(tree, NOW))

    def test_nested_children_counted_once(self):
        self.add(1)
        self.add(2, 1)
        self.add(3, 1)
        self.add(4, 3)
        groups, _ = self.read()
        self.assertEqual(len(groups), 1)
        self.assertEqual(build_tree([], [], [], [], NOW, desktop=groups).total, 2)

    def test_failed_cancelled_and_completed(self):
        self.add(1, status="failed")
        self.add(2, status="completed")
        self.add(3, status="interrupted")
        groups, events = self.read()
        self.assertFalse(groups)
        self.assertEqual({e["outcome"] for e in events}, {"failed", "done", "interrupted"})
        rows = [history_row(e, i) for i, e in enumerate(events)]
        self.assertEqual(sum(r["failed"] for r in rows), 1)
        self.assertEqual(sum(r["completed"] for r in rows), 1)

    def test_latest_result_supersedes_stale_turn(self):
        sid = self.add(1)
        self.hist.execute(
            "INSERT INTO thread_turns VALUES(?,?,?,?,?,?,?)",
            (sid, "t", 2, "completed", NOW - 4, NOW - 1, 3000),
        )
        self.hist.commit()
        g, e = self.read()
        self.assertEqual((len(g), len(e)), (0, 1))

    def test_no_database_created_or_empty_state_claimed(self):
        folder = self.root / "missing"
        self.assertTrue(desktop_data(NOW, folder=folder)[2])
        self.assertFalse(folder.exists())

    def test_bad_schema_is_nonfatal(self):
        self.hist.execute("DROP TABLE thread_turns")
        self.add_state_only()
        self.assertTrue(desktop_data(NOW, folder=self.root)[2])

    def add_state_only(self):
        self.state.execute(
            "INSERT INTO threads VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (str(UUID(int=9)), "x", "/a", "vscode", "m", "h", None, None, NOW, 0, "Codex Desktop"),
        )
        self.state.commit()

    def test_waiting_and_idle_not_counted(self):
        tree = tree_from_ps(
            f"700 1 11:00 0.1 {CLAUDE}",
            [session(700, "s", "hello")],
            extras=Extras(needs={"s": Marker("s", NOW - 10, "permission")}),
        )
        self.assertEqual((tree.total, tree.needing), (0, 1))

    def test_check_failed(self):
        for result in ["CHECK FAILED: could not verify what codex changed", "RESTORE FAILED"]:
            self.assertEqual(classify_outcome(result).kind, "failed")
