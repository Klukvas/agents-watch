import os
import tempfile
import unittest
from datetime import date, datetime

from agents_watch.journal import (
    append_events,
    diff_agents,
    file_day,
    prune_journal,
    read_events,
    summarize,
)
from agents_watch.outcome import DONE, FAILED, Outcome

NOW = datetime(2026, 12, 18, 12, 0, 0).timestamp()


def record(
    kind="codex",
    role="dev",
    label="cov-p1",
    session="S1",
    is_worker=True,
    started=NOW - 720,
    usage=None,
):
    return {
        "kind": kind,
        "role": role,
        "model": "m",
        "label": label,
        "session": session,
        "started_at": started,
        "quiet_seconds": None,
        "timeout_fraction": None,
        "out_file": "",
        "usage": usage,
        "is_worker": is_worker,
    }


class DiffTest(unittest.TestCase):
    def test_start_and_end_events_with_outcome_and_tokens(self):
        previous = {
            "worker:1": record(usage={"out": 0, "in": 0, "total": 500}),
            "sub:a": record(
                "claude", "general-purpose", is_worker=False, usage={"out": 45, "in": 7, "total": 0}
            ),
        }
        current = {"sub:b": record("claude", is_worker=False)}
        events = diff_agents(previous, current, NOW, lambda rec: Outcome(FAILED, 2))
        by_id = {e["id"]: e for e in events}
        self.assertEqual(by_id["sub:b"]["event"], "start")
        worker_end = by_id["worker:1"]
        self.assertEqual(
            (
                worker_end["event"],
                worker_end["outcome"],
                worker_end["exit"],
                worker_end["duration"],
                worker_end["tokens"]["total"],
            ),
            ("end", FAILED, 2, 720, 500),
        )
        self.assertNotIn("outcome", by_id["sub:a"])
        self.assertEqual(diff_agents(current, current, NOW, lambda rec: Outcome(DONE)), [])

    def test_expired_subagent_is_not_a_success(self):
        old = record("claude", is_worker=False) | {"quiet_seconds": 3598, "observed_at": NOW - 5}
        ends = diff_agents({"sub:test": old}, {}, NOW, lambda _: Outcome(DONE))
        self.assertEqual(ends[0]["outcome"], "unknown")
        self.assertEqual(summarize(ends).finished, 0)


class FilesTest(unittest.TestCase):
    def test_append_by_day_read_and_malformed_lines(self):
        with tempfile.TemporaryDirectory() as state:
            events = [
                {"ts": NOW, "event": "end", "id": "x", "kind": "codex"},
                {"ts": NOW + 86400, "event": "start", "id": "y", "kind": "codex"},
            ]
            append_events(state, events)
            day = datetime.fromtimestamp(NOW).date()
            path = os.path.join(state, "journal", f"{day.isoformat()}.jsonl")
            with open(path, "a") as handle:
                handle.write("garbage\n[1]\n")
            read, malformed = read_events(state, day)
            self.assertEqual((len(read), malformed), (1, 2))
            self.assertEqual(read_events(state, date(2000, 1, 1)), ([], 0))
            self.assertEqual(oct(os.stat(os.path.join(state, "journal")).st_mode & 0o777), "0o700")

    def test_prune_only_old_exact_names(self):
        with tempfile.TemporaryDirectory() as state:
            folder = os.path.join(state, "journal")
            os.makedirs(folder)
            names = [
                "2026-10-01.jsonl",
                "2026-12-01.jsonl",
                "2026-12-18.jsonl",
                "2026-10-01.jsonl.bak",
                "notes.txt",
                "2026-13-40.jsonl",
                "x2026-10-01.jsonl",
            ]
            for name in names:
                open(os.path.join(folder, name), "w").close()
            self.assertEqual(prune_journal(state, date(2026, 12, 18)), 1)
            self.assertEqual(sorted(os.listdir(folder)), sorted(names[1:]))
        self.assertIsNone(file_day("2026-13-40.jsonl"))


class SummaryTest(unittest.TestCase):
    def test_counts_times_tokens_and_busiest(self):
        def end(kind, outcome=None, duration=60, session="A", tokens=None):
            event = {"event": "end", "kind": kind, "duration": duration, "session": session}
            if outcome:
                event["outcome"] = outcome
            if tokens:
                event["tokens"] = tokens
            return event

        events = [
            end("claude", tokens={"out": 10, "in": 5}),
            end("claude", session="B", duration=3600),
            end("codex", "done", tokens={"total": 900}),
            end("codex", "failed"),
            end("codex", "timeout"),
            end("cursor", "no quota"),
            end("cursor", "violation"),
            end("codex", "unknown"),
            {"event": "start", "kind": "claude"},
        ]
        summary = summarize(events, malformed=2)
        self.assertEqual(
            (summary.finished, summary.failed, summary.timeouts, summary.no_quota), (3, 2, 1, 1)
        )
        self.assertEqual((summary.ended, summary.unknown), (8, 1))
        self.assertEqual(summary.by_kind, {"claude": 2, "codex": 4, "cursor": 2})
        self.assertEqual((summary.longest_seconds, summary.total_seconds), (3600, 3600 + 60 * 7))
        self.assertEqual(
            (summary.tokens_out, summary.tokens_in, summary.tokens_total), (10, 5, 900)
        )
        self.assertEqual((summary.busiest_session, summary.busiest_count), ("A", 7))
