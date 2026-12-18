from dataclasses import replace
from unittest import TestCase
from agents_watch.phases import phase_name, progress_for, design_progress
from agents_watch.control import describe, round_numbers
from agents_watch.dashboard import STAGES
from tests.samples import NOW, tree_from_ps


class DesignTests(TestCase):
    def test_role(self):
        group = tree_from_ps().groups[0]
        active = replace(group, children=(replace(group.children[0], role="design"),))
        p = progress_for(active, [])
        labels = [n for n, _ in p.steps]
        self.assertEqual(p.current, "Дизайн")
        self.assertEqual(labels.index("QA"), labels.index("Дизайн") + 1)
        self.assertNotIn("Дизайн", dict(progress_for(group, []).steps))
        self.assertEqual(phase_name("Проверка дизайна"), "Дизайн")
        self.assertEqual(STAGES["design"], "Дизайн")
        for label in ("API design", "Проверка дизайна БД", "Design database schema"):
            self.assertNotEqual(phase_name(label), "Дизайн")

    def test_runtime_evidence(self):
        p = replace(progress_for(tree_from_ps().groups[0], []), key="session:example")
        e = dict(
            kind="worker",
            role="design",
            event="end",
            task_id="test",
            session="example",
            exit=66,
            ts=NOW,
            project="UI",
        )

        def read(*items):
            return design_progress([p], list(items), NOW)[0]

        self.assertEqual(read(e).state, "Блокировка")
        self.assertNotIn("Дизайн", dict(read(dict(e, session="other")).steps))
        self.assertEqual(
            dict(read(dict(e, event="design_required", role="verify")).steps)["Дизайн"], "pending"
        )
        self.assertEqual(dict(read(dict(e, exit=0, verdict="pass")).steps)["Дизайн"], "completed")
        self.assertNotIn("Дизайн", dict(read(e, dict(e, event="start", role="dev")).steps))
        self.assertNotIn(
            "Дизайн", dict(read(e, dict(e, event="start", role="review", task_id="next")).steps)
        )
        round_numbers([e])
        self.assertEqual(e["loop"], "design")
        self.assertIn("Дизайн", describe(e))

    def test_worker_skill(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from agents_watch.config import worker_skill

        with TemporaryDirectory() as home:
            self.assertIsNone(worker_skill(home))
            for name in ("factory", "morse"):
                folder = Path(home) / "skills" / name
                (folder / "scripts").mkdir(parents=True)
                (folder / "scripts/run-worker.sh").touch()
                self.assertEqual(worker_skill(home), str(folder))
