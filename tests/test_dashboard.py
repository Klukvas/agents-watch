import json
import unittest
from unittest.mock import patch

from agents_watch.dashboard import panel, session_row
from tests.samples import NOW, snapshot_of, subagent, tree_from_ps


class DashboardTests(unittest.TestCase):
    def test_native_rows_keep_depth_and_count_leaves(self):
        tree = tree_from_ps(subagents=[subagent("manager"), subagent("leaf", parent="manager")])
        group = next(g for g in tree.groups if g.session_id == "sid-a")
        row = session_row(group, NOW)
        levels = {n["id"]: n["level"] for n in row["nodes"]}
        self.assertEqual(levels["sub:manager"], 0)
        self.assertEqual(levels["sub:leaf"], 1)
        self.assertEqual(row["status"], "Исполнителей · 2")

    def test_panel_serializes_all_active_workers(self):
        tree = tree_from_ps()
        with patch("agents_watch.dashboard.period_events", return_value=[]):
            report = panel(snapshot_of(tree))
        decoded = json.loads(json.dumps(report))
        self.assertEqual(decoded["count"], tree.total)
        self.assertTrue(any(g["nodes"] for g in decoded["sessions"]))
