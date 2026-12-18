import unittest

from agents_watch.procs import (
    classify_workers,
    etime_seconds,
    live_claude_pids,
    match_kind,
    parse_cpu,
    parse_ps,
)
from tests.samples import PS_SAMPLE


class WorkerClassificationTest(unittest.TestCase):
    def setUp(self):
        self.rows = parse_ps(PS_SAMPLE)
        self.workers = classify_workers(self.rows)

    def test_each_worker_counted_once(self):
        found = sorted((w.kind, w.role, w.repo, w.state) for w in self.workers)
        self.assertEqual(
            found,
            [
                ("codex", "dev", "app", "running"),
                ("cursor", "-", "web", "running"),
                ("cursor", "audit", "api", "starting"),
            ],
        )

    def test_model_effort_and_stable_key(self):
        codex = next(w for w in self.workers if w.kind == "codex")
        self.assertEqual((codex.model, codex.effort), ("gpt-5-codex", "high"))
        self.assertEqual((codex.key, codex.pid, codex.elapsed_seconds), (100, 102, 299))

    def test_descendant_cpu_marks_worker_active(self):
        codex = next(w for w in self.workers if w.kind == "codex")
        cursor = next(w for w in self.workers if w.repo == "web")
        self.assertTrue(codex.is_cpu_active)
        self.assertFalse(cursor.is_cpu_active)

    def test_chatgpt_app_and_live_claude(self):
        self.assertIsNone(match_kind(self.rows[7]))
        self.assertEqual(live_claude_pids(self.rows), {502})


class ParsingTest(unittest.TestCase):
    def test_etime_formats(self):
        self.assertEqual(etime_seconds("04:12"), 252)
        self.assertEqual(etime_seconds("2:03:04"), 7384)
        self.assertEqual(etime_seconds("2-00:00:01"), 172801)
        self.assertEqual(etime_seconds("junk"), 0)

    def test_cpu_parsing_is_defensive(self):
        self.assertEqual(parse_cpu("12,5"), 12.5)
        self.assertEqual(parse_cpu("x"), 0.0)
        self.assertEqual(parse_cpu("nan"), 0.0)

    def test_malformed_ps_lines_are_skipped(self):
        rows = parse_ps("garbage\n1 2 00:01 0.0\n3 1 00:02 0.1 /bin/x\n")
        self.assertEqual([r.pid for r in rows], [3])

    def test_control_chars_removed_from_worker_fields(self):
        ps = "9 1 00:05 0.0 /bin/bash /x/run-worker.sh codex d\x1b[2Jev /r/re\x07po /b /o high"
        worker = classify_workers(parse_ps(ps))[0]
        self.assertNotIn("\x1b", worker.role + worker.repo)
        self.assertNotIn("\x07", worker.repo)
