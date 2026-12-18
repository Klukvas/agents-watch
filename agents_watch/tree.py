"""Pure tree building: sessions own subagents (nested by parent) and workers."""

import os

from .config import (
    DEFAULT_WORKER_TIMEOUT_SECONDS,
    IDLE_STATUS,
    KINDS,
    QUIET_WARN_SECONDS,
)
from .models import Extras, Group, Node, Tree
from .procs import ancestors
from .usage import sum_usage

OTHER_GROUP_TITLE = "other"
OTHER_GROUP_KEY = "other"


def model_label(model, effort):
    return f"{model}/{effort}" if effort else model


def cwd_name(session):
    return os.path.basename(session.cwd.rstrip("/"))


def iter_nodes(nodes):
    for node in nodes:
        yield node
        yield from iter_nodes(node.children)


def subagent_node(sub, now, children, usage=None):
    quiet = max(now - sub.modified_at, 0)
    return Node(
        node_id=f"sub:{sub.agent_id}",
        kind="claude",
        role=sub.role,
        model=model_label(sub.model, sub.effort),
        label=sub.label,
        elapsed_seconds=max(now - sub.started_at, 0),
        state="running",
        is_active=quiet < QUIET_WARN_SECONDS,
        quiet_seconds=quiet,
        children=children,
        usage=usage,
    )


def worker_node(worker, idle_seconds, timeout_seconds, extras=None):
    extras = extras or Extras()
    node_id = f"worker:{worker.key}"
    is_active = worker.is_cpu_active or worker.state == "starting"
    return Node(
        node_id=node_id,
        kind=worker.kind,
        role=worker.role,
        model=model_label(worker.model, worker.effort),
        label=worker.repo,
        elapsed_seconds=worker.elapsed_seconds,
        state=worker.state,
        is_active=is_active,
        quiet_seconds=None if is_active else idle_seconds,
        has_idle_cpu=not is_active,
        timeout_fraction=worker.elapsed_seconds / timeout_seconds,
        pid=worker.pid if worker.state == "running" else 0,
        out_file=worker.out_file,
        log_path=extras.log_paths.get(worker.key, ""),
        usage=extras.usage.get(node_id),
    )


def attached_parent(sub, by_id):
    """Parent id when the chain ends at a missing parent; None for roots and loops."""
    seen = {sub.agent_id}
    current = sub.parent_id
    while current in by_id:
        if current in seen:
            return None
        seen.add(current)
        current = by_id[current].parent_id
    return sub.parent_id if sub.parent_id in by_id else None


def nest_subagents(subagents, now, usage=None):
    """Roots first-started first; a subagent whose parent isn't running attaches to the session."""
    usage = usage or {}
    by_id = {sub.agent_id: sub for sub in subagents}
    parents = {agent_id: attached_parent(sub, by_id) for agent_id, sub in by_id.items()}

    def build(sub):
        kids = sorted(
            (by_id[i] for i, p in parents.items() if p == sub.agent_id),
            key=lambda s: (s.started_at, s.agent_id),
        )
        return subagent_node(
            sub, now, tuple(build(kid) for kid in kids), usage.get(f"sub:{sub.agent_id}")
        )

    roots = sorted(
        (by_id[i] for i, p in parents.items() if p is None),
        key=lambda s: (s.started_at, s.agent_id),
    )
    return [build(sub) for sub in roots]


def owning_session(worker, by_pid, sessions_by_pid):
    """Group sessions and their workers."""
    row = by_pid.get(worker.pid)
    if row is None:
        return None
    return next(
        (sessions_by_pid[a.pid] for a in ancestors(row, by_pid) if a.pid in sessions_by_pid), None
    )


def count_kinds(session_groups, orphans):
    counts = {kind: 0 for kind in KINDS}
    counts["claude"] = sum(
        1 for g in session_groups if not g.is_idle and not g.children and not g.needs_input
    )
    for group in (*session_groups, *orphans):
        for node in iter_nodes(group.children):
            if node.children:
                continue
            counts[node.kind] = counts.get(node.kind, 0) + 1
    return counts


def session_usage(session, children, extras):
    """The session's own tokens plus its subagents'; workers report differently and stay out."""
    parts = [extras.usage.get(f"session:{session.session_id}")]
    parts += [node.usage for node in iter_nodes(children) if node.node_id.startswith("sub:")]
    return sum_usage(parts)


def build_group(session, children, extras):
    marker = extras.needs.get(session.session_id)
    return Group(
        f"session:{session.session_id}",
        session.name or cwd_name(session) or "?",
        cwd_name(session),
        session.status == IDLE_STATUS,
        tuple(children),
        session.session_id,
        marker.kind if marker else "",
        session_usage(session, children, extras),
        marker.at if marker else 0.0,
        session.status_since,
    )


def build_tree(
    rows,
    sessions,
    subagents,
    workers,
    now,
    idle_for=None,
    timeout_seconds=DEFAULT_WORKER_TIMEOUT_SECONDS,
    extras=None,
    desktop=(),
):
    """Group sessions and their workers."""
    idle_for = idle_for or {}
    extras = extras or Extras()
    by_pid = {row.pid: row for row in rows}
    sessions_by_pid = {s.pid: s for s in sessions}
    owned = {
        s.pid: nest_subagents(
            [x for x in subagents if x.session_id == s.session_id], now, extras.usage
        )
        for s in sessions
    }
    orphans = []
    for worker in sorted(workers, key=lambda w: w.key):
        owner = owning_session(worker, by_pid, sessions_by_pid)
        node = worker_node(worker, idle_for.get(worker.key), timeout_seconds, extras)
        (owned[owner.pid] if owner else orphans).append(node)
    groups = [build_group(s, owned[s.pid], extras) for s in sessions]
    groups.extend(desktop)
    groups.sort(key=lambda g: (not g.needs_input, not g.children, g.title.casefold()))
    other = (
        [Group(OTHER_GROUP_KEY, OTHER_GROUP_TITLE, "", False, tuple(orphans))] if orphans else []
    )
    counts = count_kinds(groups, other)
    return Tree(
        tuple(groups + other),
        sum(counts.values()),
        sum(1 for g in groups if g.is_idle and not g.children and not g.needs_input),
        counts,
        sum(1 for g in groups if g.needs_input),
    )


class IdleTracker:
    """Remembers since when each worker has had idle CPU (live mode only)."""

    def __init__(self):
        self._idle_since = {}

    def observe(self, workers, now):
        """Map worker key -> seconds idle, for workers that are idle right now."""
        alive = {w.key for w in workers}
        self._idle_since = {k: v for k, v in self._idle_since.items() if k in alive}
        idle_for = {}
        for worker in workers:
            if worker.is_cpu_active:
                self._idle_since.pop(worker.key, None)
                continue
            since = self._idle_since.setdefault(worker.key, now)
            idle_for[worker.key] = now - since
        return idle_for
