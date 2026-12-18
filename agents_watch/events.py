"""Factory event stream, read independently of the observer's sampling interval."""

import json
import os
import re
import stat
from datetime import datetime, timedelta
from pathlib import Path

from .config import STATE_DIR
from .statefs import read_json_file, write_json_atomic

URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/[1-9][0-9]*")
FAILS = {"failed", "timeout", "violation", "rejected"}
MAX_BYTES = 12 * 1024 * 1024


def valid(e, now):
    if not isinstance(e, dict) or e.get("v") != 1 or type(e.get("ts")) not in (int, float):
        return False
    if not 0 < e["ts"] <= now + 10 or not isinstance(e.get("kind"), str):
        return False
    for key in (
        "run",
        "event",
        "project",
        "session",
        "workspace",
        "worker",
        "role",
        "branch",
        "model",
        "verdict",
        "stage",
        "plan",
        "effort",
        "lens",
        "url",
        "label",
        "parent",
    ):
        if (
            not isinstance(e.get(key, ""), str)
            or len(e.get(key, "")) > 256
            or re.search(r"[\ud800-\udfff]", e.get(key, ""))
        ):
            return False
    for key in ("pid", "exit", "critical", "high", "low", "medium", "tokens"):
        if type(e.get(key, 0)) is not int or not 0 <= e.get(key, 0) < 10**15:
            return False
    if e["kind"] in ("worker", "ship", "integrate"):
        if not e.get("event") or not e.get("run") or not e.get("pid") or not e.get("project"):
            return False
        if e.get("event") == "end" and "exit" not in e:
            return False
    if e["kind"] == "meter" and (
        not e.get("session") or "tokens" not in e or e.get("event") not in ("codex", "claude")
    ):
        return False
    for field in ("done", "count"):
        if type(e.get(field, 0)) is not int or not 0 <= e.get(field, 0) < 100000:
            return False
    return True


def read_stream(now, days=30, root=STATE_DIR):
    today = datetime.fromtimestamp(now).date()
    result = []
    for i in range(days):
        path = Path(root) / "factory" / ((today - timedelta(days=i)).isoformat() + ".jsonl")
        try:
            if path.is_symlink() or not path.is_file():
                continue
            with path.open("rb") as f:
                size = os.fstat(f.fileno()).st_size
                if size > MAX_BYTES:
                    f.seek(size - MAX_BYTES)
                    f.readline(4096)
                for line in f:
                    if len(line) > 4096:
                        continue
                    try:
                        item = json.loads(line)
                        if valid(item, now):
                            result.append(item)
                    except (ValueError, TypeError, OverflowError, RecursionError):
                        continue
        except OSError:
            continue
    return sorted(result, key=lambda e: e["ts"])


def write_changes(root, now, rows):
    """Only store changes. Never copy a checklist, a tool call or a question."""
    path = Path(root) / "event-state.json"
    previous = read_json_file(path, 2**20)
    if not isinstance(previous, dict):
        previous = {}
    current = {key: value for key, value in rows}
    updates = []
    for key, v in current.items():
        if previous.get(key) != v:
            row = dict(v=1, ts=now, **v)
            if v.get("kind") == "meter" and key not in previous:
                row["baseline"] = True
            updates.append(row)
    if current == previous:
        return
    folder = Path(root) / "factory"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.is_symlink():
        return
    today = datetime.fromtimestamp(now).date()
    file = folder / (today.isoformat() + ".jsonl")
    fd = os.open(
        file, os.O_CREAT | os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600
    )
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
            return
        for e in updates:
            os.write(fd, (json.dumps(e, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
    finally:
        os.close(fd)
    write_json_atomic(str(path), current)
    for p in folder.glob("????-??-??.jsonl"):
        if (
            re.fullmatch(r"\d{4}-\d{2}-\d{2}\.jsonl", p.name)
            and p.stem < (today - timedelta(days=30)).isoformat()
        ):
            p.unlink(missing_ok=True)


def observe(snapshot, root):
    if not snapshot.logging:
        try:
            (Path(root) / "event-state.json").unlink(missing_ok=True)
        except OSError:
            pass
        return
    rows = []
    for sid, provider, project, total in snapshot.meters:
        rows.append(
            (
                "meter:" + sid,
                dict(
                    kind="meter",
                    event=provider,
                    session=sid,
                    project=os.path.basename(project)[:80],
                    tokens=total,
                ),
            )
        )
    for p in snapshot.progress:
        if p.key.startswith("session:"):
            rows.append(
                (
                    p.key,
                    dict(
                        kind="plan",
                        event=p.state,
                        session=p.key[8:],
                        done=p.done,
                        count=len(p.steps),
                        active=[
                            i + 1
                            for i, (_, s) in enumerate(p.steps)
                            if s in ("in_progress", "blocked")
                        ],
                    ),
                )
            )
    for child, parent in snapshot.parents.items():
        rows.append(
            ("parent:" + child, dict(kind="link", event="linked", session=child, parent=parent))
        )
    for group in snapshot.tree.groups:
        if group.needs_input:
            rows.append(
                (
                    "ask:" + group.key,
                    dict(kind="input", event=group.needs_input, session=group.session_id),
                )
            )
    for kind in ("codex", "claude"):
        limits = getattr(snapshot.limits, kind, None)
        if not limits or not limits.captured_at or abs(snapshot.now - limits.captured_at) > 3600:
            continue
        for w in limits.windows:
            if w.resets_at > snapshot.now:
                rows.append(
                    (
                        kind + w.label,
                        dict(
                            kind="limit",
                            event=kind,
                            label=w.label,
                            percent=w.percent,
                            reset=w.resets_at,
                        ),
                    )
                )
    try:
        write_changes(root, snapshot.now, rows)
    except (OSError, ValueError, TypeError, OverflowError):
        pass


def runs(stream):
    grouped = {}
    for e in stream:
        if e["kind"] not in ("worker", "ship", "integrate"):
            continue
        r = grouped.setdefault(e["run"], dict(actions=[], started=e["ts"]))
        r.update(
            {
                k: v
                for k, v in e.items()
                if k not in ("exit", "actions", "started", "round") and v != ""
            }
        )
        if e["event"] == "end":
            r["exit"] = e["exit"]
        else:
            r["actions"].append(e["event"])
    return sorted(grouped.values(), key=lambda e: e["started"])


def result(run):
    if "exit" not in run:
        return "running"
    code = run["exit"]
    if code:
        return {66: "rejected", 75: "no quota", 124: "timeout", 65: "violation"}.get(code, "failed")
    if run.get("verdict") in ("fail", "reject") or run.get("critical") or run.get("high"):
        return "rejected"
    if run.get("role") in (
        "verify",
        "audit",
        "qa",
        "review",
        "live",
        "design",
        "ui-audit",
    ) and not run.get("verdict"):
        return "unknown"
    if run.get("verdict") == "approve-with-changes":
        return "changes"
    return "done"


def merge_history(events, stream, titles, since=0):
    """The observer may see a run too. Keep its token measurement, count a single end."""
    observed = {}
    for e in events:
        if str(e.get("id", "")).startswith("worker:"):
            observed.setdefault(e["id"], []).append(e)
    excluded = set()
    merged = []
    for r in runs(stream):
        if r["kind"] != "worker" or "exit" not in r:
            continue
        pid = "worker:" + str(r["pid"])
        match = next(
            (x for x in observed.get(pid, []) if r["started"] - 2 <= x["ts"] <= r["ts"] + 45), None
        )
        if match:
            excluded.add(id(match))
        if r["ts"] < since:
            continue
        task = (
            r.get("plan")
            or titles.get(r.get("session"))
            or (match or {}).get("session")
            or r.get("workspace", r["project"])
        )
        usage = {"total": r["tokens"]} if r.get("tokens") else (match or {}).get("tokens", {})
        merged.append(
            dict(
                event="end",
                id="factory:" + r["run"],
                kind=r.get("worker", "worker"),
                ts=r["ts"],
                duration=max(0, r["ts"] - r["started"]),
                label=r["project"],
                session=task,
                role=r.get("role", ""),
                model=r.get("model", ""),
                outcome=result(r),
                tokens=usage,
                verdict=r.get("verdict", ""),
                fix=bool(r.get("fix")) and r.get("role") == "dev" and r["exit"] != 75,
                sid=r.get("session", ""),
            )
        )
    return [e for e in events if id(e) not in excluded] + merged
