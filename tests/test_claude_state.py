import json
import os
import tempfile
import time
import unittest

from agents_watch.claude_state import (
    is_running_subagent,
    load_sessions,
    parse_session_record,
    read_subagent,
    scan_subagents,
)
from agents_watch.config import SUBAGENT_ACTIVE_SECONDS


class SessionRecordTest(unittest.TestCase):
    def test_free_text_is_cleaned(self):
        good = {"pid": 1, "sessionId": "s", "cwd": "/a/b", "name": "N\x1b[31m\nx", "status": "busy"}
        self.assertEqual(parse_session_record(good).name, "N [31m x")

    def test_unusable_records_are_rejected(self):
        for bad in (None, [], {"pid": "1", "sessionId": "s"}, {"pid": True, "sessionId": "s"}):
            self.assertIsNone(parse_session_record(bad), bad)

    def test_running_subagent_rules(self):
        self.assertTrue(is_running_subagent({"agentType": "dev"}, 995, 1000))
        self.assertFalse(is_running_subagent({"agentType": "dev", "finished": True}, 995, 1000))
        stale = 1000 - SUBAGENT_ACTIVE_SECONDS - 1
        self.assertFalse(is_running_subagent({"agentType": "dev"}, stale, 1000))
        self.assertFalse(is_running_subagent({"description": "x"}, 1000, 1000))


class FilesystemTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)

    def write(self, relative, content):
        path = os.path.join(self.root.name, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def test_malformed_session_json_is_skipped(self):
        self.write("sessions/1.json", json.dumps({"pid": 1, "sessionId": "s1"}))
        self.write("sessions/2.json", "{not json")
        self.write("sessions/3.json", "[]")
        sessions = load_sessions(os.path.join(self.root.name, "sessions"))
        self.assertEqual([s.session_id for s in sessions], ["s1"])

    def test_start_is_meta_birth_time_not_transcript(self):
        transcript = self.write("p/sid/subagents/agent-abc.jsonl", "{}\n")
        time.sleep(0.05)
        meta = self.write(
            "p/sid/subagents/agent-abc.meta.json",
            json.dumps({"agentType": "dev", "parentAgentId": "agent-parent1"}),
        )
        sub = read_subagent("sid", meta, time.time())
        self.assertEqual(sub.started_at, os.stat(meta).st_birthtime)
        self.assertGreater(sub.started_at, os.stat(transcript).st_birthtime)
        self.assertEqual((sub.agent_id, sub.parent_id), ("abc", "parent1"))

    def test_scan_skips_finished_and_garbage_meta(self):
        for name, content in (
            ("agent-a1", {"agentType": "dev"}),
            ("agent-a2", {"agentType": "dev", "finished": True}),
        ):
            self.write(f"proj/sid/subagents/{name}.jsonl", "{}")
            self.write(f"proj/sid/subagents/{name}.meta.json", json.dumps(content))
        self.write("proj/sid/subagents/agent-a3.jsonl", "{}")
        self.write("proj/sid/subagents/agent-a3.meta.json", "oops")
        found = scan_subagents(self.root.name, ["sid"], time.time())
        self.assertEqual([s.agent_id for s in found], ["a1"])
