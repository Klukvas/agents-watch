import json
import os
import tempfile
import unittest

from agents_watch.token_cache import cached_usage, scan_and_save
from agents_watch.tokens import (
    FileTokens,
    file_tokens_from_dict,
    prune_cache,
    scan_file,
    scan_many,
)
from agents_watch.usage import Usage, usage_parts

NOW = 1_800_000_000.0


def line(message_id, out, inp=1, cache_read=100, cache_create=10, kind="assistant", text="secret"):
    usage = {
        "input_tokens": inp,
        "output_tokens": out,
        "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_create,
    }
    return (
        json.dumps(
            {
                "type": kind,
                "message": {"id": message_id, "usage": usage, "content": [{"text": text}]},
            }
        )
        + "\n"
    )


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "t.jsonl")

    def write(self, text, mode="a"):
        with open(self.path, mode) as handle:
            handle.write(text)

    def scan(self, cached=None, budget=10**9):
        return scan_file(self.path, cached, budget, NOW)

    def test_same_message_id_keeps_the_last_line_only(self):
        self.write(
            line("m1", 5)
            + line("m1", 50)
            + line("m2", 7)
            + line("m2", 9, inp=3)
            + line("x", 99, kind="user")
            + 'not json with "usage"\n'
        )
        state, _ = self.scan()
        usage = state.to_usage()
        self.assertEqual(usage.output_tokens, 50 + 9)
        self.assertEqual(usage.input_tokens, (1 + 10) + (3 + 10))
        self.assertFalse(usage.is_partial)

    def test_resume_from_offset_continues_the_open_message(self):
        self.write(line("m1", 5))
        first, used = self.scan()
        self.write(line("m1", 8) + line("m2", 4))
        second, used_again = self.scan(first)
        self.assertEqual(used_again, os.path.getsize(self.path) - used)
        self.assertEqual(second.to_usage().output_tokens, 8 + 4)

    def test_partial_last_line_waits_for_its_newline(self):
        full = line("m2", 4)
        self.write(line("m1", 5) + full[:20])
        state, _ = self.scan()
        self.assertEqual(state.to_usage().output_tokens, 5)
        self.assertTrue(state.to_usage().is_partial)
        self.write(full[20:])
        state, _ = self.scan(state)
        self.assertEqual(state.to_usage().output_tokens, 9)
        self.assertFalse(state.to_usage().is_partial)

    def test_truncated_or_replaced_file_restarts(self):
        self.write(line("m1", 5) + line("m2", 6))
        state, _ = self.scan()
        self.write(line("m9", 1), "w")
        again, _ = self.scan(state)
        self.assertEqual(again.to_usage().output_tokens, 1)

    def test_byte_cap_leaves_a_backlog_marked_partial(self):
        self.write("".join(line(f"m{i}", 10) for i in range(50)))
        size = os.path.getsize(self.path)
        state, used = self.scan(budget=size // 4)
        self.assertLess(used, size)
        self.assertTrue(state.to_usage().is_partial)
        state, _ = self.scan(state)
        self.assertEqual(state.to_usage().output_tokens, 500)
        self.assertFalse(state.to_usage().is_partial)

    def test_scan_many_spends_one_budget_smallest_backlog_first(self):
        small, big = os.path.join(self.tmp.name, "s.jsonl"), os.path.join(self.tmp.name, "b.jsonl")
        for path, count in ((small, 2), (big, 200)):
            with open(path, "w") as handle:
                handle.write("".join(line(f"m{i}", 1) for i in range(count)))
        _, usage = scan_many([big, small], {}, os.path.getsize(small) + 10, NOW)
        self.assertFalse(usage[small].is_partial)
        self.assertTrue(usage[big].is_partial)

    def test_missing_file_is_skipped_and_nothing_but_numbers_are_cached(self):
        self.assertIsNone(scan_file(os.path.join(self.tmp.name, "nope"), None, 1000, NOW))
        self.write(line("m1", 5, text="TOP-SECRET-TEXT"))
        state, _ = self.scan()
        self.assertNotIn("TOP-SECRET", json.dumps(state.to_dict()))

    def test_a_line_longer_than_the_budget_is_still_finished(self):
        self.write(line("m1", 5, text="y" * 5000) + line("m2", 7))
        state, _ = self.scan(budget=100)
        self.assertGreaterEqual(state.offset, len(line("m1", 5, text="y" * 5000)))
        self.assertEqual(state.to_usage().output_tokens, 5)


class CacheTest(unittest.TestCase):
    def test_roundtrip_and_malformed_entries(self):
        state = FileTokens(1, 10, 10, (1, 2, 3, 4), "m", (0, 1, 0, 0), 5.0)
        self.assertEqual(file_tokens_from_dict(state.to_dict()), state)
        for bad in (
            None,
            {},
            {**state.to_dict(), "totals": [1, 2]},
            {**state.to_dict(), "offset": -1},
            {**state.to_dict(), "last_id": 5},
        ):
            self.assertIsNone(file_tokens_from_dict(bad))

    def test_prune_keeps_wanted_and_recent(self):
        old, new = FileTokens(seen_at=0), FileTokens(seen_at=NOW)
        kept = prune_cache({"a": old, "b": old, "c": new}, {"a"}, NOW, 100)
        self.assertEqual(set(kept), {"a", "c"})

    def test_scan_and_save_then_read_only_view(self):
        with tempfile.TemporaryDirectory() as state_dir, tempfile.TemporaryDirectory() as data:
            path = os.path.join(data, "t.jsonl")
            with open(path, "w") as handle:
                handle.write(line("m1", 5))
            self.assertEqual(scan_and_save(state_dir, [path], NOW)[path].output_tokens, 5)
            self.assertEqual(cached_usage(state_dir, [path])[path].output_tokens, 5)
            self.assertEqual(cached_usage(state_dir, ["/nope"]), {})


class UsageTextTest(unittest.TestCase):
    def test_parts(self):
        self.assertEqual(usage_parts(Usage(45_000, 1_200_000)), ("out 45k", "in 1.2M"))
        self.assertEqual(usage_parts(Usage(1, 2, True)), ("~out 1", "in 2"))
        self.assertEqual(usage_parts(Usage(total_tokens=44_057)), ("tok 44.1k", ""))
        self.assertEqual(usage_parts(None), ("", ""))
        self.assertEqual((Usage(1, 2) + Usage(3, 4, True)).output_tokens, 4)
