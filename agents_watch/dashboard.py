"""One display model for the menu and the native window."""

from datetime import datetime, timedelta

from .i18n import tr
from .config import KINDS, STATE_DIR
from .control import factory_view
from .desktop import desktop_data
from .events import merge_history
from .journal import read_events
from .needs_input import UUID_SHAPE
from .text import clean_text, format_elapsed
from .tree import OTHER_GROUP_KEY, iter_nodes
from .usage import usage_text

FAILURES = {"timeout", "failed", "violation", "rejected"}
RESULTS = {
    "changes": "Changes requested",
    "rejected": "Rejected",
    "done": "Completed",
    "failed": "Failed",
    "violation": "Policy violation",
    "timeout": "Timed out",
    "interrupted": "Interrupted",
    "unknown": "No result",
    "no quota": "No quota",
}
STAGES = {
    "dev": "Development",
    "qa": "QA",
    "live": "QA",
    "design": "Design",
    "ui-audit": "Design",
    "verify": "Verification",
    "audit": "Audit",
    "plan": "Planning",
    "review": "Review",
    "ship": "Release",
    "deploy": "Deploy",
}
LABELS = {"week": "weekly", "5h": "5 h", "spend": "spending"}


def period_events(snapshot, days=1, state_dir=STATE_DIR, enabled=KINDS):
    today = datetime.fromtimestamp(snapshot.now).date()
    if days == 1 or "codex" not in enabled:
        events = list(snapshot.desktop_events)
    else:
        _, events, warning = desktop_data(snapshot.now, days)
        if warning:
            events = list(snapshot.desktop_events)
    for offset in range(days):
        entries, _ = read_events(state_dir, today - timedelta(days=offset))
        events.extend(
            e
            for e in entries
            if e.get("event") == "end"
            and type(e.get("ts")) in (float, int)
            and 0 < e["ts"] <= snapshot.now
        )
    start = datetime.combine(today - timedelta(days=days - 1), datetime.min.time()).timestamp()
    events = merge_history(
        events,
        snapshot.stream,
        {g.session_id: g.title for g in snapshot.tree.groups if g.session_id},
        start,
    )
    return sorted(
        (e for e in events if e.get("kind") in enabled), key=lambda e: e["ts"], reverse=True
    )


def duration(seconds):
    m, s = divmod(max(0, int(seconds)), 60)
    if m >= 60:
        return tr("{} h {:02} min").format(m // 60, m % 60)
    return tr("{} min").format(m) if m else tr("{} s").format(s)


def clock(ts, now):
    dt = datetime.fromtimestamp(ts)
    return dt.strftime(
        "%H:%M" if dt.date() == datetime.fromtimestamp(now).date() else "%d.%m %H:%M"
    )


def limits(snapshot):
    rows = []
    for kind in KINDS:
        info = getattr(snapshot.limits, kind, None)
        if info and info.windows:
            for w in info.windows:
                label = tr(LABELS.get(w.label, w.label))
                detail = tr("resets") + " " + clock(w.resets_at, snapshot.now)
                percent = w.percent
                if snapshot.now >= w.resets_at:
                    detail, percent = tr("window reset"), None
                if info.captured_at and snapshot.now - info.captured_at > 3600:
                    detail += " · " + tr("as of") + " " + clock(info.captured_at, snapshot.now)
                rows.append(
                    dict(
                        name=kind.capitalize(),
                        label=label,
                        percent=percent,
                        detail=detail,
                        reset=snapshot.now >= w.resets_at,
                    )
                )
        elif kind not in snapshot.quotas:
            detail = tr("waiting for data") if kind == "claude" else tr("no data")
            if kind == "cursor":
                detail = tr("percentage unavailable")
            rows.append(dict(name=kind.capitalize(), label="", percent=None, detail=detail))
        if snapshot.quotas.get(kind, 0) > snapshot.now:
            rows.append(
                dict(
                    name=kind.capitalize(),
                    label="",
                    percent=None,
                    quotaBlocked=True,
                    detail=tr("no quota until") + " " + clock(snapshot.quotas[kind], snapshot.now),
                )
            )
    return rows


def group_url(group):
    if group.key.startswith("desktop:"):
        sid = group.key[8:]
        return "codex://threads/" + sid if UUID_SHAPE.fullmatch(sid) else ""
    if group.key == OTHER_GROUP_KEY:
        return ""
    return "claude://code/" + ("needs-input" if group.needs_input else "main-window")


def summary(group, now):
    if group.needs_input:
        what = (
            tr("Approval required")
            if group.needs_input == "permission"
            else tr("Waiting for input")
        )
        return what + (" · " + duration(now - group.needs_at) if group.needs_at else "")
    if group.children:
        n = sum(not node.children for node in iter_nodes(group.children))
        return tr("Workers") + f" · {n}"
    if group.is_idle:
        return tr("Idle")
    return "Claude" + (" · " + format_elapsed(now - group.since) if group.since else "")


def node_state(node):
    if node.state == "starting":
        return tr("starting")
    if node.timeout_fraction and node.timeout_fraction >= 0.9:
        return tr("timeout") + f" {node.timeout_fraction:.0%}"
    if node.quiet_seconds and node.quiet_seconds >= 180:
        return tr("no updates for") + " " + duration(node.quiet_seconds)
    if node.children:
        return tr("coordinating")
    return ""


def group_title(g):
    return tr("Other processes") if g.key == OTHER_GROUP_KEY else g.title


def detail_row(n, depth):
    return dict(
        id=n.node_id,
        provider=n.kind.capitalize(),
        role=tr(STAGES[n.role]) if n.role in STAGES else tr(n.role),
        label=n.label,
        model=n.model,
        elapsed=format_elapsed(n.elapsed_seconds),
        state=node_state(n),
        usage=usage_text(n.usage),
        level=depth,
    )


def details(nodes, depth=0):
    for n in nodes:
        yield detail_row(n, depth)
        yield from details(n.children, depth + 1)


def session_row(g, now):
    return dict(
        id=g.key,
        title=group_title(g),
        project=g.location,
        url=group_url(g),
        status=summary(g, now),
        needs=bool(g.needs_input),
        idle=g.is_idle and not g.children and not g.needs_input,
        usage=usage_text(g.usage),
        nodes=list(details(g.children)),
    )


def history_row(e, i):
    result = e.get("outcome", "done")
    thread = e.get("thread", "")
    role = clean_text(e.get("role", ""))
    label = e.get("session") if e.get("session") != "other" else ""
    usage = e.get("tokens") or {}
    count = (
        sum(
            v
            for k, v in usage.items()
            if k in ("total", "in", "out") and type(v) is int and 0 < v < 10**15
        )
        if isinstance(usage, dict)
        else 0
    )
    return dict(
        tokens=count,
        fix=bool(e.get("fix")),
        id=f"{e['ts']}-{e.get('id', i)}",
        time=e["ts"],
        provider=clean_text(e.get("kind", "")).capitalize(),
        title=clean_text(label or e.get("label") or tr("Untitled"))[:120],
        project=clean_text(
            e.get("project", "") if e.get("id", "").startswith("sub:") else e.get("label", "")
        )[:80],
        model=clean_text(e.get("model", "")),
        role=tr(STAGES[role]) if role in STAGES else tr(role),
        seconds=max(0, e.get("duration") or 0),
        result=tr(RESULTS.get(result, "No result")),
        failed=result in FAILURES,
        completed=result == "done",
        url="codex://threads/" + thread if UUID_SHAPE.fullmatch(thread) else "",
    )


def panel(snapshot, enabled=KINDS):
    tree = snapshot.tree
    history = period_events(snapshot, 30, enabled=enabled)
    return dict(
        factory=factory_view(snapshot, history),
        plans=[p.data() for p in snapshot.progress],
        time=snapshot.now,
        count=tree.total,
        waiting=tree.needing,
        warning=tr(snapshot.warning),
        sessions=[session_row(g, snapshot.now) for g in tree.groups],
        limits=limits(snapshot),
        history=[history_row(e, i) for i, e in enumerate(history)],
    )
