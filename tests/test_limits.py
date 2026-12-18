import json
import os
import tempfile
import unittest

from agents_watch.limits import (
    last_rate_limits,
    newest_rollouts,
    parse_claude_limits,
    parse_codex_rate_limits,
    read_claude_limits,
    read_codex_limits,
    window_label,
)
from agents_watch.models import Snapshot
from tests.samples import NOW, tree_from_ps


def token_count(primary=None, secondary=None, stamp="2026-12-18T01:31:15.308Z"):
    return {
        "timestamp": stamp,
        "type": "event_msg",
        "payload": {
            "type": "token_count",
            "info": {},
            "rate_limits": {"primary": primary, "secondary": secondary},
        },
    }


def window(percent=33.0, minutes=10080, resets=NOW + 3600):
    return {"used_percent": percent, "window_minutes": minutes, "resets_at": resets}


class CodexParseTest(unittest.TestCase):
    def test_null_secondary_and_labels(self):
        windows = parse_codex_rate_limits(token_count(window()), NOW)
        self.assertEqual([(w.label, w.percent) for w in windows], [("week", 33.0)])
        self.assertEqual(
            [window_label(m) for m in (300, 10080, 1440, 4320, 90, 120)],
            ["5h", "week", "1d", "3d", "2h", "2h"],
        )

    def test_both_windows(self):
        record = token_count(window(10, 300), window(50, 10080))
        self.assertEqual([w.label for w in parse_codex_rate_limits(record, NOW)], ["5h", "week"])

    def test_junk_is_skipped(self):
        bad = [
            window(150),
            window(-1),
            window("x"),
            window(10, None),
            window(10, 300, 5),
            window(10, 300, NOW * 10),
            {"used_percent": True, "window_minutes": 300, "resets_at": NOW + 5},
            "text",
            None,
        ]
        for raw in bad:
            self.assertEqual(parse_codex_rate_limits(token_count(raw), NOW), (), raw)
        self.assertIsNone(parse_codex_rate_limits({"payload": {"type": "other"}}, NOW))
        self.assertIsNone(parse_codex_rate_limits([], NOW))

    def test_last_usable_line_of_a_tail(self):
        lines = [
            json.dumps(token_count(window(20))),
            "not json {",
            json.dumps(token_count(window(40))),
            '{"rate_limits": broken',
        ]
        windows, observed = last_rate_limits("\n".join(lines), NOW)
        self.assertEqual(windows[0].percent, 40.0)
        self.assertIsNotNone(observed)
        self.assertIsNone(last_rate_limits("nothing here", NOW))

    def test_newest_file_without_limits_falls_back_to_older(self):
        with tempfile.TemporaryDirectory() as root:
            for day, content in (("17", json.dumps(token_count(window(77)))), ("18", "{}")):
                folder = os.path.join(root, "2026", "12", day)
                os.makedirs(folder)
                with open(
                    os.path.join(folder, f"rollout-2026-12-{day}T01-00-00-x.jsonl"), "w"
                ) as f:
                    f.write(content + "\n")
            self.assertEqual(len(newest_rollouts(root, 4)), 2)
            self.assertEqual(read_codex_limits(root, NOW).windows[0].percent, 77.0)
            self.assertIsNone(read_codex_limits(os.path.join(root, "none"), NOW))


class ClaudeCacheTest(unittest.TestCase):
    def test_missing_windows_and_junk(self):
        data = {
            "captured_at": NOW - 10,
            "rate_limits": {
                "five_hour": {"used_percentage": 23.5, "resets_at": NOW + 60},
                "seven_day": {"used_percentage": 400, "resets_at": NOW + 60},
                "spend_limit": {"used_percentage": 120, "resets_at": NOW + 60},
            },
        }
        parsed = parse_claude_limits(data, NOW)
        self.assertEqual([w.label for w in parsed.windows], ["5h", "spend"])
        self.assertEqual(parsed.captured_at, NOW - 10)
        self.assertEqual(parse_claude_limits({"rate_limits": []}, NOW).windows, ())
        self.assertEqual(parse_claude_limits("junk", NOW).windows, ())

    def test_read_missing_and_malformed_file(self):
        with tempfile.TemporaryDirectory() as state:
            self.assertIsNone(read_claude_limits(state, NOW))
            with open(os.path.join(state, "claude-rate-limits.json"), "w") as f:
                f.write("{broken")
            self.assertIsNone(read_claude_limits(state, NOW))


def snapshot_with(limits, quotas=None):
    return Snapshot(tree_from_ps(), quotas or {}, NOW, limits)
