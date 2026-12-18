import os
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

from agents_watch.control import factory_view
from agents_watch.dashboard import history_row, limits, node_state, session_row
from agents_watch.i18n import tr
from agents_watch.phases import Progress, design_progress
from tests.samples import NOW, snapshot_of, tree_from_ps


class LanguageTests(unittest.TestCase):
    def language(self, value):
        return patch.dict(os.environ, AGENTS_WATCH_LANGUAGE=value)

    def test_labels_only(self):
        plan = Progress(
            "session:s",
            "Design",
            (("Review payment rules", "in_progress"),),
            "Factory",
            "In progress",
            NOW,
        )
        with self.language("ru"):
            data = plan.data()
            self.assertEqual(data["title"], "Design")
            self.assertEqual(data["state"], "In progress")
            self.assertEqual(data["current"], "Ревью")
            self.assertEqual(data["steps"][0]["title"], "Review payment rules")
            generated = replace(plan, steps=(("Review", "pending"),), source="Estimated workflow")
            self.assertEqual(generated.data()["steps"][0]["title"], "Ревью")
        with self.language("en"):
            self.assertEqual(plan.data()["current"], "Review")

    def test_launch_and_inferred_design(self):
        plan = Progress("session:s", "Demo", (("QA", "pending"),), "Factory", "In progress", NOW)
        event = dict(kind="worker", event="design_required", session="s", ts=NOW, task_id="a")
        custom = replace(plan, steps=(("Design", "pending"),))
        with self.language("ru"):
            self.assertEqual(node_state(SimpleNamespace(state="starting")), "запуск")
            inferred, written = design_progress([plan, custom], [event], NOW)
            self.assertEqual(inferred.data()["steps"][0]["title"], "Дизайн")
            self.assertEqual(written.data()["steps"][0]["title"], "Design")

    def test_switch_does_not_change_results_or_user_content(self):
        row = dict(ts=NOW, outcome="failed", session="Review", label="Design", role="dev")
        with self.language("ru"):
            ru = history_row(row, 0)
        with self.language("en"):
            en = history_row(row, 0)
        self.assertEqual(ru["role"], "Разработка")
        self.assertEqual(ru["result"], "Ошибка")
        self.assertEqual(ru["title"], "Review")
        self.assertEqual(ru["project"], "Design")
        for key in ("id", "failed", "completed", "title", "project"):
            self.assertEqual(en[key], ru[key])
        self.assertTrue(ru["failed"])

    def test_quota_status_and_alerts_are_independent_of_language(self):
        tree = tree_from_ps()
        snap = snapshot_of(tree, {"codex": NOW + 900})
        with self.language("ru"):
            rows = limits(snap)
            issues = factory_view(snap, [])["issues"]
            self.assertTrue(
                any("Исполнителей" in session_row(g, NOW)["status"] for g in tree.groups)
            )
            self.assertTrue(any("Нет квоты" in row["detail"] for row in issues))
            self.assertTrue(
                any(row["detail"].startswith("нет квоты") and row["quotaBlocked"] for row in rows)
            )
        with self.language("en"):
            self.assertEqual(
                [x["id"] for x in issues], [x["id"] for x in factory_view(snap, [])["issues"]]
            )
        with self.language("de"):
            self.assertEqual(tr("Release"), "Release")
