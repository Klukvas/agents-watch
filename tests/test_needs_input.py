import os
import tempfile
import unittest

from agents_watch.needs_input import (
    Marker,
    marker_state,
    parse_marker,
    read_needs_input,
)
from agents_watch.statefs import write_json_atomic

NOW = 1_800_000_000.0
SID = "0f8fad5b-d9cb-469f-a165-70867728950e"


class MarkerRulesTest(unittest.TestCase):
    def test_parse(self):
        good = parse_marker({"session_id": SID, "at": NOW, "kind": "permission"}, SID)
        self.assertEqual(good, Marker(SID, NOW, "permission"))
        self.assertEqual(
            parse_marker({"session_id": SID, "at": NOW, "kind": "weird"}, SID).kind, "other"
        )
        for bad in (
            None,
            [],
            {"session_id": "x", "at": NOW},
            {"session_id": SID},
            {"session_id": SID, "at": "1"},
            {"session_id": SID, "at": True},
            {"session_id": SID, "at": -5},
        ):
            self.assertIsNone(parse_marker(bad, SID))

    def test_validity_rules(self):
        marker = Marker(SID, NOW - 100, "idle")
        self.assertEqual(marker_state(marker, NOW, True, None), "active")
        self.assertEqual(
            marker_state(marker, NOW, True, NOW - 100 + 2), "active"
        )  # within the 2 s slack
        self.assertEqual(marker_state(marker, NOW, True, NOW - 100 + 2.5), "answered")
        self.assertEqual(marker_state(marker, NOW, False, None), "gone")
        old = Marker(SID, NOW - 12 * 3600, "idle")
        self.assertEqual(marker_state(old, NOW, True, None), "expired")
        future = Marker(SID, NOW + 3600, "idle")
        self.assertEqual(marker_state(future, NOW, True, None), "expired")


class ReadTest(unittest.TestCase):
    def test_active_and_dead_markers(self):
        with tempfile.TemporaryDirectory() as state:
            folder = os.path.join(state, "needs-input")
            other = "11111111-2222-3333-4444-555555555555"
            write_json_atomic(
                os.path.join(folder, f"{SID}.json"),
                {"session_id": SID, "at": NOW - 5, "kind": "permission"},
            )
            write_json_atomic(
                os.path.join(folder, f"{other}.json"), {"session_id": other, "at": NOW - 5}
            )
            with open(os.path.join(folder, "junk.json"), "w") as handle:
                handle.write("{}")
            with open(os.path.join(folder, f"{SID[:-1]}9.json"), "w") as handle:
                handle.write("not json")
            active, dead = read_needs_input(state, {}, {SID}, NOW)
            self.assertEqual(set(active), {SID})
            self.assertIn(f"{other}.json", [os.path.basename(p) for p in dead])
            self.assertNotIn(
                "junk.json", [os.path.basename(p) for p in dead]
            )  # not UUID-named: ignored

    def test_later_transcript_activity_means_answered(self):
        with tempfile.TemporaryDirectory() as state:
            write_json_atomic(
                os.path.join(state, "needs-input", f"{SID}.json"),
                {"session_id": SID, "at": NOW - 50, "kind": "idle"},
            )
            transcript = os.path.join(state, "t.jsonl")
            open(transcript, "w").close()
            os.utime(transcript, (NOW - 10, NOW - 10))
            active, dead = read_needs_input(state, {SID: transcript}, {SID}, NOW)
            self.assertEqual((active, len(dead)), ({}, 1))
