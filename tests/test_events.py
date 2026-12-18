import json
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from agents_watch.control import factory_view, forecast
from agents_watch.events import merge_history, observe, read_stream, result
from agents_watch.limits import LimitsReport, LimitWindow, ProviderLimits
from agents_watch.models import Group, Snapshot, Tree
from agents_watch.outcome import classify_outcome
from agents_watch.phases import Progress

NOW = 1800000000


def snapshot(events=(), groups=(), **kwargs):
    return Snapshot(Tree(groups, 0, 0, {}), {}, NOW, stream=tuple(events), **kwargs)


def worker(n, role="verify", code=0, **fields):
    return dict(
        v=1,
        kind="worker",
        event="end",
        ts=NOW - 100 + n,
        run=str(n),
        pid=n,
        project="app",
        worker="codex",
        session="s",
        role=role,
        exit=code,
        **fields,
    )


class FactoryTest(unittest.TestCase):
    def test_findings(self):
        for verdict, expected in [
            ("pass", "done"),
            ("approve", "done"),
            ("fail", "rejected"),
            ("reject", "rejected"),
            ("approve-with-changes", "changes"),
        ]:
            self.assertEqual(result(worker(1, verdict=verdict)), expected)
            self.assertEqual(classify_outcome("**VERDICT:** " + verdict, "verify").kind, expected)
        self.assertEqual(result(worker(1, verdict="approve", high=1)), "rejected")
        self.assertEqual(result(worker(1)), "unknown")
        self.assertEqual(result(worker(1, code=124, verdict="pass")), "timeout")
        self.assertEqual(classify_outcome("no findings", "audit").kind, "unknown")

    def test_dedup(self):
        e = worker(1, verdict="fail")
        started = dict(e, event="start", ts=e["ts"] - 20)
        del started["exit"]
        match = dict(id="worker:1", ts=e["ts"] + 3, tokens={"total": 100})
        other = dict(match, ts=NOW - 86400)
        history = merge_history([match, other], [started, e], {})
        self.assertEqual(history[0], other)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[1]["outcome"], "rejected")
        self.assertEqual(history[1]["tokens"], match["tokens"])
        self.assertEqual(history[1]["duration"], 20)

    def test_loops(self):
        seq = [
            worker(1, verdict="fail", effort="low", plan="test"),
            worker(2, "dev", 75, fix=True),
            worker(3, "dev", fix=True),
            worker(4, verdict="fail", effort="medium"),
            worker(5, "dev", fix=True),
            worker(6, verdict="fail", effort="high"),
        ]
        data = factory_view(snapshot(seq), [])
        self.assertIn("Retry limit", data["issues"][0]["detail"])
        self.assertIn("medium → high", data["timeline"][0]["detail"])
        self.assertEqual(data["timeline"][0]["round"], 2)
        self.assertEqual(sum(r["fix"] for r in data["timeline"]), 2)
        seq.extend(
            [worker(7, verdict="pass"), worker(8, "qa", verdict="fail"), worker(9, "dev", fix=True)]
        )
        data = factory_view(snapshot(seq), [])
        self.assertEqual(len(data["issues"]), 1)
        self.assertIn("QA · fix 1/3", data["timeline"][0]["label"])

    def test_parallel_reviews(self):
        events = [
            worker(i, "audit", verdict="reject", lens=name)
            for i, name in enumerate(("security", "style", "correctness"), 1)
        ]
        issues = factory_view(snapshot(events), [])["issues"]
        self.assertEqual(len(issues), 3)
        self.assertFalse(any("Retry limit" in i["detail"] for i in issues))

    def test_release(self):
        url = "https://github.com/x/y/pull/42"
        events = [
            dict(worker(1), kind="ship", event=name, url=url, exit=5)
            for name in (
                "start",
                "pr",
                "ci_pass",
                "merge",
                "deployed",
                "smoke_failed",
                "rollback_failed",
                "end",
            )
        ]
        data = factory_view(snapshot(events), [])
        item = data["timeline"][0]
        self.assertFalse(item["deployed"])
        self.assertIn("Rollback failed", data["issues"][0]["detail"])
        self.assertEqual(item["checks"], url + "/checks")
        events[-1]["url"] = "file:///tmp/x"
        self.assertFalse(factory_view(snapshot(events), [])["timeline"][0]["url"])

    def test_plan_privacy_and_delta(self):
        plan = Progress(
            "session:s", "private title", (("private info", "in_progress"),), "", "In progress", NOW
        )
        snap = snapshot(progress=[plan], meters=(("s", "claude", "/path/app", 900),))
        with tempfile.TemporaryDirectory() as tmp:
            observe(snap, tmp)
            observe(snap, tmp)
            observe(replace(snap, meters=(("s", "claude", "app", 970),)), tmp)
            events = read_stream(NOW, root=tmp)
            self.assertNotIn("private", json.dumps(events))
            self.assertEqual(len(events), 3)
            data = factory_view(snapshot(events), [])
            self.assertEqual([m["tokens"] for m in data["meters"]], [70])
            self.assertEqual(len(data["changes"]), 1)

    def test_pause_meter(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = snapshot(meters=(("s", "claude", "app", 1000),))
            observe(snap, tmp)
            observe(replace(snap, logging=False), tmp)
            observe(replace(snap, meters=(("s", "claude", "app", 5000),)), tmp)
            self.assertFalse(factory_view(snapshot(read_stream(NOW, root=tmp)), [])["meters"])

    def test_priority(self):
        groups = [Group("session:" + s, s, "app", True, (), session_id=s) for s in ("a", "b", "c")]
        plans = [
            Progress("session:" + s, s, (), "", state, NOW - 600)
            for s, state in [("a", "Closed"), ("b", "Closed"), ("c", "Paused")]
        ]
        view = factory_view(snapshot(groups=groups, parents={"c": "b"}, progress=plans), [])
        self.assertEqual([r["id"] for r in view["tree"]], ["b", "c", "a"])

    def test_bad_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "factory"
            path.mkdir()
            file = path / (datetime.fromtimestamp(NOW).date().isoformat() + ".jsonl")
            e = worker(1)
            bad = dict(e, session=[])
            no_event = dict(e)
            del no_event["event"]
            file.write_text("bad\n" + "\n".join(map(json.dumps, [bad, no_event, e])) + "\n{")
            self.assertEqual(read_stream(NOW, root=tmp), [e])

    def test_limits(self):
        reset = NOW + 5000
        limits = LimitsReport(ProviderLimits((LimitWindow("5h", 92, reset),), NOW))
        seq = [
            dict(kind="limit", event="codex", label="5h", percent=p, ts=NOW - i, reset=reset)
            for i, p in [(2000, 81), (1000, 86), (0, 92)]
        ]
        self.assertIn("min", forecast(snapshot(seq, limits=limits))[0])
        self.assertFalse(forecast(snapshot(seq[1:], limits=limits)))
        seq[0]["reset"] -= 10000
        self.assertFalse(forecast(snapshot(seq, limits=limits)))

    def test_family(self):
        groups = [Group("session:" + s, s, "app", True, (), session_id=s) for s in ("a", "b")]
        plans = [
            Progress("session:" + s, s, (), "", state, NOW - 600)
            for s, state in [("a", "Paused"), ("b", "Closed")]
        ]
        snap = snapshot(groups=groups, parents={"b": "a"}, progress=plans)
        view = factory_view(snap, [])
        self.assertFalse(view["issues"])
        self.assertEqual([r["level"] for r in view["tree"]], [0, 1])
        self.assertIn("1/1", view["tree"][0]["detail"])
        updated = replace(snap, stream=[dict(worker(1, verdict="pass"), session="b")])
        self.assertIn("merge", factory_view(updated, [])["issues"][0]["detail"])
