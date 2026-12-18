import unittest

from agents_watch.procs import classify_workers, parse_ps
from agents_watch.tree import IdleTracker, iter_nodes
from tests.samples import NOW, TREE_PS_SAMPLE, session, subagent, tree_from_ps


def ids(nodes):
    return [n.node_id for n in nodes]


class TreeTest(unittest.TestCase):
    def test_grouping_counts_and_ordering(self):
        sessions = [
            session(700, "sid-a", "Busy one"),
            session(710, "sid-b", "Idle\x07 with sub\x1b[2J", "idle"),
            session(999, "sid-c", "Stale"),
        ]
        subs = [
            subagent("x1", session_id=sid, started_ago=252, label="Ship\x1b[2J it\n!")
            for sid in ("sid-b", "sid-gone")
        ]
        tree = tree_from_ps(sessions=sessions, subagents=subs)
        self.assertEqual([g.title for g in tree.groups], ["Busy one", "Idle with sub [2J", "other"])
        self.assertEqual([n.kind for n in tree.groups[0].children], ["codex"])
        self.assertEqual([n.label for n in tree.groups[2].children], ["lonely"])
        child = tree.groups[1].children[0]
        self.assertEqual((child.label, child.elapsed_seconds), ("Ship [2J it !", 252))
        self.assertEqual((tree.total, tree.idle_sessions), (3, 0))
        self.assertEqual(tree.counts, {"claude": 1, "codex": 2, "cursor": 0})

    def test_nested_subagents_attach_to_running_parent(self):
        subs = [
            subagent("p1", started_ago=500),
            subagent("c1", "p1", started_ago=100),
            subagent("c2", "p1", started_ago=200),
            subagent("g1", "c1", started_ago=50),
        ]
        group = tree_from_ps(subagents=subs).groups[0]
        parent = group.children[0]
        self.assertEqual(parent.node_id, "sub:p1")
        self.assertEqual(ids(parent.children), ["sub:c2", "sub:c1"])
        self.assertEqual(ids(parent.children[1].children), ["sub:g1"])
        self.assertEqual(len([n for n in iter_nodes(group.children)]), 5)

    def test_missing_parent_attaches_to_session(self):
        group = tree_from_ps(subagents=[subagent("c1", "ghost")]).groups[0]
        self.assertEqual(ids(group.children)[:1], ["sub:c1"])

    def test_parent_cycles_do_not_loop_or_duplicate(self):
        subs = [subagent("a", "b"), subagent("b", "a"), subagent("c", "c")]
        group = tree_from_ps(subagents=subs).groups[0]
        found = ids(iter_nodes(group.children))
        self.assertEqual(sorted(found), ["sub:a", "sub:b", "sub:c", "worker:701"])

    def test_subagent_activity_follows_quiet_time(self):
        subs = [subagent("fresh", quiet=30), subagent("stale", quiet=200)]
        nodes = {n.node_id: n for n in tree_from_ps(subagents=subs).groups[0].children}
        self.assertTrue(nodes["sub:fresh"].is_active)
        self.assertFalse(nodes["sub:stale"].is_active)
        self.assertEqual(nodes["sub:stale"].quiet_seconds, 200)

    def test_worker_timeout_fraction_and_idle_state(self):
        tree = tree_from_ps(timeout=360)
        running = tree.groups[0].children[0]
        self.assertEqual(running.timeout_fraction, 0.5)
        self.assertTrue(running.is_active)
        lonely = tree.groups[-1].children[0]
        self.assertTrue(lonely.has_idle_cpu and not lonely.is_active)

    def test_idle_tracker_reports_since_when(self):
        workers = classify_workers(parse_ps(TREE_PS_SAMPLE))
        lonely = next(w for w in workers if w.repo == "lonely")
        tracker = IdleTracker()
        self.assertEqual(tracker.observe(workers, NOW), {lonely.key: 0})
        self.assertEqual(tracker.observe(workers, NOW + 90), {lonely.key: 90})
        self.assertEqual(tracker.observe([], NOW + 100), {})
        self.assertEqual(tracker.observe(workers, NOW + 200), {lonely.key: 0})

    def test_tracked_idle_time_reaches_the_node(self):
        workers = classify_workers(parse_ps(TREE_PS_SAMPLE))
        lonely = next(w for w in workers if w.repo == "lonely")
        tree = tree_from_ps(idle_for={lonely.key: 125})
        self.assertEqual(tree.groups[-1].children[0].quiet_seconds, 125)

    def test_build_tree_does_not_mutate_inputs(self):
        subs = [subagent("p1"), subagent("c1", "p1")]
        before = list(subs)
        tree_from_ps(subagents=subs)
        self.assertEqual(subs, before)
