from dataclasses import replace
from unittest import TestCase
from agents_watch.phases import phase_name, progress_for, design_progress
from agents_watch.control import describe, round_numbers
from agents_watch.dashboard import STAGES
from tests.samples import NOW, tree_from_ps


class DesignTests(TestCase):
    def test_phase_labels_in_both_languages(self):
        for english, other in [
            ("Setup", "Подготовка"),
            ("Plan", "План"),
            ("Development", "Разработка"),
            ("Checks", "Проверки"),
            ("Review", "Ревью"),
            ("Design", "Дизайн"),
            ("QA", "Живая проверка"),
            ("Release", "Выпуск"),
            ("Report", "Отчёт"),
        ]:
            with self.subTest(stage=english):
                self.assertEqual(phase_name(english), english)
                self.assertEqual(phase_name(other), english)

    def test_role(self):
        group = tree_from_ps().groups[0]
        active = replace(group, children=(replace(group.children[0], role="design"),))
        p = progress_for(active, [])
        labels = [n for n, _ in p.steps]
        self.assertEqual(p.current, "Design")
        self.assertEqual(labels.index("QA"), labels.index("Design") + 1)
        self.assertNotIn("Design", dict(progress_for(group, []).steps))
        self.assertEqual(phase_name("Design review"), "Design")
        self.assertEqual(phase_name("Проверка дизайна"), "Design")
        self.assertEqual(STAGES["design"], "Design")
        for label in (
            "API design",
            "Database design review",
            "Проверка дизайна БД",
            "Design database schema",
        ):
            self.assertNotEqual(phase_name(label), "Design")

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

        self.assertEqual(read(e).state, "Blocked")
        self.assertNotIn("Design", dict(read(dict(e, session="other")).steps))
        self.assertEqual(
            dict(read(dict(e, event="design_required", role="verify")).steps)["Design"], "pending"
        )
        self.assertEqual(dict(read(dict(e, exit=0, verdict="pass")).steps)["Design"], "completed")
        self.assertNotIn("Design", dict(read(e, dict(e, event="start", role="dev")).steps))
        self.assertNotIn(
            "Design", dict(read(e, dict(e, event="start", role="review", task_id="next")).steps)
        )
        round_numbers([e])
        self.assertEqual(e["loop"], "design")
        self.assertIn("Design", describe(e))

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
