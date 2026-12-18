"""Factory status derived from observed records, never from executing project code."""

from collections import Counter, defaultdict
from datetime import datetime

from .i18n import tr
from .events import FAILS, URL, result, runs
from .text import clean_text

STEPS = {
    "commit": "Commit",
    "push": "Push",
    "pr": "Pull request",
    "ci_start": "Waiting for CI",
    "ci_pass": "CI passed",
    "ci_failed": "CI failed",
    "ci_skipped": "CI skipped",
    "merge": "Merge",
    "deploy_start": "Deploying",
    "deployed": "Deployed",
    "deploy_failed": "Deployment failed",
    "deploy_skipped": "Deployment skipped",
    "smoke_failed": "Smoke test failed",
    "smoke_pass": "Smoke test passed",
    "rolled_back": "Rolled back",
    "rollback_failed": "Rollback failed",
    "package_merged": "Package merged",
    "start": "Run",
}
ROLES = {
    "architecture": "Architecture",
    "testability": "Testability",
    "dev": "Development",
    "verify": "Verification",
    "audit": "Audit",
    "qa": "QA",
    "live": "QA",
    "design": "Design",
    "ui-audit": "Design",
    "security": "Security",
    "correctness": "Correctness",
    "style": "Style",
    "plan": "Plan",
    "review": "Review",
}
RESULT = {
    "done": "Done",
    "unknown": "No verdict",
    "rejected": "Rejected",
    "failed": "Failed",
    "changes": "Changes requested",
    "violation": "Policy violation",
    "no quota": "No quota",
    "timeout": "Timed out",
    "running": "In progress",
}


def title(r, names):
    return r.get("plan") or names.get(r.get("session")) or r.get("workspace") or r["project"]


def key(r):
    return (r["project"], r.get("session") or r.get("workspace", ""), r.get("plan", ""))


def round_numbers(all_runs):
    rounds = Counter()
    active, last, efforts = {}, {}, {}
    failures = defaultdict(set)
    for r in all_runs:
        if r["kind"] != "worker":
            continue
        base = key(r)[:2]
        dev = r.get("role") == "dev"
        if dev and not r.get("fix"):
            active.pop(base, None)
        if r.get("plan"):
            active[base] = r["plan"]
        elif base in active:
            r["plan"] = active[base]
        k = key(r)
        role = r.get("lens", r.get("role", ""))
        phase = (
            "design"
            if role in ("design", "ui-audit")
            else "qa"
            if role in ("qa", "live")
            else "verify"
            if role == "verify"
            else "review"
        )
        if dev:
            if not r.get("fix"):
                last[k] = "verify"
                for name in ("qa", "verify", "review", "design"):
                    rounds[k, name] = 0
                    failures[k, name].clear()
            phase = last.get(k, "verify")
            if r.get("fix") and r.get("exit") != 75:
                rounds[k, phase] += 1
        elif result(r) in FAILS or result(r) == "changes":
            last[k] = phase
            if result(r) == "rejected":
                failures[k, phase].add(rounds[k, phase])
        r["round"] = rounds[k, phase]
        r["loop"] = phase
        r["exhausted"] = not dev and len(failures[k, phase]) >= 3 and result(r) == "rejected"
        effort = r.get("effort", "")
        previous = efforts.get((k, role))
        if previous and effort and previous != effort:
            r["effort_change"] = previous + " → " + effort
        if effort:
            efforts[k, role] = effort
    return rounds


def describe(r):
    status = result(r)
    if r["kind"] == "integrate":
        if r.get("exit") in (3, 4):
            return tr("Merge conflict")
        return tr("Integration") + " · " + tr(RESULT[status])
    if r["kind"] == "ship":
        last = r["actions"][-1] if r["actions"] else ""
        if status == "running":
            return tr(STEPS.get(last, "Release"))
        if status == "done":
            return tr("Package commit") if r.get("package") else tr(STEPS.get(last, "Released"))
        if last in ("rollback_failed", "rolled_back", "ci_failed", "smoke_failed", "deploy_failed"):
            return tr(STEPS[last])
        return tr("Release failed · exit code {}").format(r["exit"])
    label = tr(ROLES.get(r.get("lens", r.get("role")), "Run"))
    wording = r.get("verdict", "").upper() or tr(RESULT[status])
    if status in FAILS and r.get("verdict") not in ("fail", "reject"):
        wording = tr(RESULT[status])
    severity = "".join(
        f" · {r[level]} {level.upper()}"
        for level in ("critical", "high", "medium", "low")
        if r.get(level)
    )
    cycle = (
        " · " + tr(ROLES[r["loop"]]) + " · " + tr("fix {}/3").format(r["round"])
        if r.get("round") and r.get("role") == "dev"
        else ""
    )
    if r.get("exhausted"):
        cycle += " · " + tr("3 failed rounds")
    return f"{label} · {wording}{severity}{cycle}"


def attention(snapshot, all_runs, names):
    now = snapshot.now
    issues = []

    def add(identity, label, detail, severity=1):
        issues.append(
            dict(id=identity, title=clean_text(label), detail=clean_text(detail), severity=severity)
        )

    groups = {g.session_id: g for g in snapshot.tree.groups if g.session_id}
    for g in groups.values():
        if g.needs_input:
            add(
                "ask:" + g.key,
                g.title,
                tr("Approval required")
                if g.needs_input == "permission"
                else tr("Waiting for input"),
            )
    for p in snapshot.progress:
        if p.state == "Blocked":
            add("blocked:" + p.key, p.title, tr("Blocked") + " · " + p.display_current, 2)
    for k, ts in snapshot.quotas.items():
        if ts > now:
            add(
                "quota:" + k,
                k.capitalize(),
                tr("No quota until") + " " + datetime.fromtimestamp(ts).strftime("%d.%m %H:%M"),
                0,
            )
    for k in ("codex", "claude"):
        provider = getattr(snapshot.limits, k, None)
        if provider and provider.captured_at and now - provider.captured_at < 3600:
            for w in provider.windows:
                if w.resets_at > now and w.percent >= 85:
                    add(
                        "limit:" + k + w.label,
                        k.capitalize(),
                        tr("{}% used").format(f"{w.percent:.0f}") + " · " + tr(w.label),
                        1,
                    )
    latest = {}
    for r in all_runs:
        if now - r["ts"] > 86400:
            continue
        ident = (key(r), r.get("lens", r.get("role", r["kind"])), r.get("branch", ""))
        latest[ident] = r
    for r in latest.values():
        status = result(r)
        age = now - r["ts"]
        name = title(r, names)
        desc = describe(r)
        if status in FAILS:
            if "rolled_back" in r["actions"]:
                desc = tr("Release failed · rolled back")
            if r.get("exhausted"):
                desc = tr("Retry limit") + " · " + desc
            add(r["run"], name, desc, 2)
        elif status == "unknown" or status == "changes":
            add(r["run"], name, desc, 1)
        elif status == "running" and age > 7200:
            add(r["run"], name, tr("No completion event for over 2 hours"), 1)
    # A quiet parent is actionable only with fresh dispatches and explicit unfinished work.
    plans = {p.key[8:]: p for p in snapshot.progress if p.key.startswith("session:")}
    packages = defaultdict(list)
    for child, parent in snapshot.parents.items():
        packages[parent].append(child)
    for sid, p in plans.items():
        g = groups.get(sid)
        if not g or g.children or g.needs_input or p.state in ("Done", "Closed", "Blocked"):
            continue
        related = [r for r in all_runs if r.get("session") == sid]
        ids = packages.get(sid, [])
        if (
            ids
            and any(r.get("session") in ids for r in all_runs)
            and all(c in plans and plans[c].state in ("Closed", "Done") for c in ids)
        ):
            last = max(plans[c].updated for c in ids)
            if 300 < now - last < 86400 and not any(
                r["started"] >= last and r["kind"] in ("ship", "integrate") for r in related
            ):
                add("join:" + sid, g.title, tr("Child sessions finished · no merge detected"), 1)
        elif (
            related
            and result(related[-1]) == "done"
            and 600 < now - related[-1]["ts"] < 14400
            and p.updated <= related[-1]["ts"]
        ):
            add("stalled:" + sid, g.title, tr("Plan open · no new run for over 10 min"), 0)
    return sorted(issues, key=lambda x: -x["severity"])


def forecast(snapshot):
    forecasts = []
    for provider in ("codex", "claude"):
        limits = getattr(snapshot.limits, provider, None)
        if not limits:
            continue
        for w in limits.windows:
            if (
                w.resets_at <= snapshot.now
                or not limits.captured_at
                or snapshot.now - limits.captured_at > 3600
            ):
                continue
            points = [
                (e["ts"], e.get("percent"))
                for e in snapshot.stream
                if e["kind"] == "limit"
                and e.get("event") == provider
                and e.get("label") == w.label
                and e.get("reset") == w.resets_at
                and 0 <= snapshot.now - e["ts"] <= 21600
                and type(e.get("percent")) in (float, int)
                and 0 <= e["percent"] <= 100
            ]
            if (
                len(points) < 3
                or points[-1][0] - points[0][0] < 1800
                or snapshot.now - points[-1][0] > 3600
            ):
                continue
            gain = points[-1][1] - points[0][1]
            if gain < 2 or w.percent >= 100 or any(a[1] > b[1] for a, b in zip(points, points[1:])):
                continue
            seconds = (100 - w.percent) * (points[-1][0] - points[0][0]) / gain
            hint = (
                tr("on track to last until reset")
                if snapshot.now + seconds >= w.resets_at
                else tr("≈ {} min remaining").format(max(1, round(seconds / 60)))
            )
            forecasts.append(f"{provider.capitalize()} · {tr(w.label)} · {hint}")
    return forecasts


def family_tree(snapshot, all_runs):
    groups = {g.session_id: g for g in snapshot.tree.groups if g.session_id}
    plans = {p.key[8:]: p for p in snapshot.progress if p.key.startswith("session:")}
    children = defaultdict(list)
    for child, parent in snapshot.parents.items():
        if child in groups and parent in groups:
            children[parent].append(child)
    priorities = {}
    live = {
        str(r["pid"]): r
        for r in all_runs
        if r["kind"] == "worker" and "exit" not in r and snapshot.now - r["ts"] < 7200
    }
    for sid, g in groups.items():
        plan = plans.get(sid)
        rank = (
            0
            if g.needs_input or (plan and plan.state == "Blocked")
            else (
                1
                if g.children or not g.is_idle
                else 2
                if plan and plan.state not in ("Closed", "Done")
                else 3
            )
        )
        score = (rank, -plan.updated if plan else 0)
        seen = set()
        parent = sid
        while parent in groups and parent not in seen:
            seen.add(parent)
            priorities[parent] = min(priorities.get(parent, score), score)
            parent = snapshot.parents.get(parent)
    rows = []
    seen = set()

    def visit(sid, depth):
        if sid in seen or sid not in groups:
            return
        seen.add(sid)
        g = groups[sid]
        plan = plans.get(sid)
        status = tr("Idle" if g.is_idle else "In progress")
        if plan:
            status = (
                tr(plan.state) + " · " + plan.display_current
                if plan.state not in ("Closed", "Done")
                else tr(plan.state)
            )
        if g.needs_input:
            status = tr("Waiting for input")
        kids = children[sid]
        if kids:
            complete = sum(c in plans and plans[c].state in ("Done", "Closed") for c in kids)
            status += " · " + tr("Closed") + f" {complete}/{len(kids)}"
        rows.append(dict(id=sid, title=g.title, level=depth, detail=status, owner=bool(kids)))

        def agents(nodes, level):
            for node in nodes:
                yield node, level
                yield from agents(node.children, level + 1)

        for n, level in agents(g.children, depth + 1):
            current = live.get(n.node_id.removeprefix("worker:"))
            detail = n.model
            if current:
                detail = describe(current) + " · " + detail
            rows.append(
                dict(
                    id=n.node_id,
                    title=n.kind.capitalize() + " · " + tr(ROLES.get(n.role, n.role)),
                    level=level,
                    detail=detail,
                    owner=False,
                )
            )
        for child in sorted(kids, key=lambda c: (priorities[c], groups[c].title)):
            visit(child, depth + 1)

    for sid in sorted(groups, key=priorities.get):
        g = groups[sid]
        if snapshot.parents.get(sid) not in groups and (
            children.get(sid) or sid in plans or g.children or not g.is_idle
        ):
            visit(sid, 0)
    return rows


def factory_view(snapshot, history):
    names = {g.session_id: g.title for g in snapshot.tree.groups if g.session_id}
    records = runs(snapshot.stream)
    round_numbers(records)
    timeline = []
    for r in reversed(records):
        if r["kind"] == "worker":
            info = " · ".join(
                filter(
                    None,
                    [
                        r.get("worker", "").capitalize(),
                        r.get("effort_change", r.get("effort")),
                        r.get("model"),
                    ],
                )
            )
        else:
            info = " → ".join(tr(STEPS[k]) for k in r["actions"] if k in STEPS and k != "start")
            info = " · ".join(filter(None, [r.get("stage"), r.get("branch"), info]))
        url = r.get("url", "")
        if not URL.fullmatch(url):
            url = ""
        status = result(r)
        if status == "running" and snapshot.now - r["ts"] > 7200:
            status = "unknown"
        timeline.append(
            dict(
                id=r["run"],
                time=r["ts"],
                title=title(r, names),
                project=r["project"],
                detail=info,
                state=status,
                label=describe(r) if status != "unknown" or "exit" in r else tr("No final event"),
                worker=r["kind"] == "worker",
                url=url,
                checks=url + "/checks" if url else "",
                deployed="deployed" in r["actions"] and status == "done",
                fix=bool(r.get("fix")) and r.get("role") == "dev" and r.get("exit") != 75,
                passed=r.get("verdict") in ("pass", "approve") and status == "done",
                verified=r.get("role") == "verify"
                and r.get("lens") != "qa"
                and r.get("verdict") in ("pass", "fail")
                and "exit" in r,
                task="|".join(key(r)),
                round=r.get("round", 0),
            )
        )
    names.update(
        {e["thread"]: e["session"] for e in history if e.get("thread") and e.get("session")}
    )
    names.update({g.key[8:]: g.title for g in snapshot.tree.groups if g.key.startswith("desktop:")})
    meters = []
    previous = {}
    changes = []
    observed = set()
    for i, e in enumerate(snapshot.stream):
        sid = e.get("session", "")
        if e["kind"] == "meter":
            k = (e["event"], sid)
            delta = e["tokens"] - previous.get(k, e["tokens"])
            previous[k] = e["tokens"]
            if delta > 0 and not e.get("baseline"):
                project = clean_text(e.get("project", ""))
                if project.startswith("new-chat-"):
                    project = ""
                meters.append(
                    dict(
                        time=e["ts"],
                        provider=e["event"].capitalize(),
                        project=project,
                        title=names.get(sid) or project or tr("Session") + " " + sid[:8],
                        tokens=delta,
                    )
                )
        elif e["kind"] in ("plan", "input", "link") and sid:
            label = e.get("event", "")
            if e["kind"] == "plan":
                label = tr(label) + f" · {e.get('done', 0)}/{e.get('count', 0)}"
            elif e["kind"] == "input":
                label = (
                    tr("Approval required") if label == "permission" else tr("Waiting for input")
                )
            else:
                label = tr("Child chat") + " · " + names.get(e.get("parent"), tr("parent session"))
            if e["kind"] in ("plan", "link") and (e["kind"], sid) not in observed:
                observed.add((e["kind"], sid))
                label = tr("First snapshot") + " · " + label
            changes.append(
                dict(
                    id=f"{e['ts']}-{i}",
                    time=e["ts"],
                    title=names.get(sid, tr("Session") + " " + sid[:8]),
                    label=label,
                )
            )
    timeline.sort(key=lambda x: -x["time"])
    return dict(
        logging=snapshot.logging,
        meters=meters,
        changes=changes[::-1],
        issues=attention(snapshot, records, names),
        tree=family_tree(snapshot, records),
        timeline=timeline,
        forecasts=forecast(snapshot),
    )
