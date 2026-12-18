import os
import tempfile
import unittest

from agents_watch.outcome import (
    DONE,
    FAILED,
    NO_QUOTA,
    TIMEOUT,
    UNKNOWN,
    VIOLATION,
    classify_outcome,
    outcome_label,
    read_outcome,
)
from agents_watch.procs import parse_wrapper_args
from tests.samples import WRAPPER


class ClassifyTest(unittest.TestCase):
    def test_all_six_cases(self):
        cases = {
            "codex: no quota until 2026-12-18 14:00\n": NO_QUOTA,
            "cursor timed out after 2700s\n": TIMEOUT,
            "VIOLATION: worker edited .env\n": VIOLATION,
            "codex (dev) failed with exit 1:\nboom": FAILED,
            "# Report\nAll good\n--- files touched\na.py\n": DONE,
            "": UNKNOWN,
        }
        for text, kind in cases.items():
            self.assertEqual(classify_outcome(text).kind, kind, text)

    def test_exit_code_and_label(self):
        outcome = classify_outcome("cursor (qa) failed with exit 137:")
        self.assertEqual((outcome.kind, outcome.exit_code), (FAILED, 137))
        self.assertEqual(outcome_label(outcome), "failed (137)")

    def test_note_line_is_skipped_but_report_text_is_not_matched_later(self):
        self.assertEqual(
            classify_outcome("NOTE: model fallback\ncodex timed out after 5s").kind, TIMEOUT
        )
        self.assertEqual(classify_outcome("NOTE: x\nReport\nVIOLATION: quoted in text").kind, DONE)
        self.assertEqual(classify_outcome("NOTE: only a note").kind, UNKNOWN)


class ReadOutcomeTest(unittest.TestCase):
    def test_missing_empty_stale_and_fresh_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out file.md")
            self.assertEqual(read_outcome(path, 0).kind, UNKNOWN)
            open(path, "w").close()
            self.assertEqual(read_outcome(path, 0).kind, UNKNOWN)
            with open(path, "w") as handle:
                handle.write("codex timed out after 10s\n" + "x" * 5000)
            mtime = os.path.getmtime(path)
            self.assertEqual(read_outcome(path, mtime - 5).kind, TIMEOUT)
            self.assertEqual(read_outcome(path, mtime + 3600).kind, UNKNOWN)
            self.assertEqual(read_outcome("relative.md", 0).kind, UNKNOWN)


class WrapperPathTest(unittest.TestCase):
    def parse(self, args):
        return parse_wrapper_args(f"{WRAPPER} {args}")

    def test_plain_args_with_and_without_effort(self):
        parsed = self.parse("codex dev /r/app /t/b.md /t/o.md high")
        self.assertEqual(
            (parsed["repo"], parsed["out_file"], parsed["effort"]), ("app", "/t/o.md", "high")
        )
        parsed = self.parse("cursor qa /r/app /t/b.md /t/o.md")
        self.assertEqual((parsed["out_file"], parsed["effort"]), ("/t/o.md", ""))

    def test_paths_with_spaces(self):
        parsed = self.parse(
            "codex audit /Users/a/My Projects/web app /tmp/my brief.md /tmp/out dir/o file.md low"
        )
        self.assertEqual(parsed["repo"], "web app")
        self.assertEqual(parsed["out_file"], "/tmp/out dir/o file.md")
        self.assertEqual(parsed["effort"], "low")

    def test_unsure_cases_give_no_out_file(self):
        self.assertEqual(self.parse("codex dev /r/app")["out_file"], "")
        self.assertEqual(self.parse("codex dev")["repo"], "")
