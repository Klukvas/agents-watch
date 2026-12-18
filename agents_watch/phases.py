"""Reconstruct the last published checklist of each session. Never execute transcript content."""

import json
import os
import re
from dataclasses import dataclass, replace
from datetime import datetime

from .i18n import tr
from .procs import ancestors, program_and_args
from .statefs import read_json_file, write_json_atomic
from .text import clean_text
from .tree import OTHER_GROUP_KEY, iter_nodes

INDEX = "plan-offsets-v3.json"
MAX_LINE = 512 * 1024
MAX_SCAN = 32 * 1024 * 1024
MAX_STEPS = 64
PLAN = "mcp__ccd_turn__update_plan"
WRAP = "mcp__ccd_turn__wrap_up"
ROUTE = ("Setup", "Plan", "Development", "Checks", "Review", "QA", "Release", "Report")
WORK = {"dev": 2, "verify": 3, "review": 4, "qa": 5, "ship": 6, "deploy": 6, "plan": 1}
PHASES = (
    (
        "Design",
        r"\bdesign(?: review| audit)?\b|ui[- ]?audit|визуальн(?:ая|ый|ое) (?:аудит|проверка|сравнение)|дизайн|slop[- ]?check",
    ),
    ("Setup", r"setup|worktree|подготов|разведк|прочитать"),
    ("Plan", r"план|\bplan(?:ner|ning)?\b"),
    ("Integration", r"integrat|интеграц|сведени"),
    ("QA", r"\bqa\b|live test|жив[а-я]+ провер"),
    ("Checks", r"verif|проверк|проверить|checks|lint|typecheck"),
    ("Review", r"review|ревью|аудит"),
    ("Release", r"release|ship|коммит|commit|push|deploy|депло|merge|релиз|выпуск|слияни"),
    ("Report", r"report|отч[её]т"),
    ("Development", r"development|implement|разработ|реализ|правк|исправ|developer|fix\b|доработ"),
)


def phase_name(label):
    for name, pattern in PHASES:
        if name == "Design" and re.search(
            r"(?:database|schema|API|system|architecture|backend) design\b|"
            r"(?:design|дизайн[а-я]*)\s+(?:of\s+)?(?:API|database|schema|backend|архитектур|схем|баз[ыау]|БД|бэкенд)",
            label,
            re.I,
        ):
            continue
        if re.search(pattern, label, re.I):
            return name
    return ""


@dataclass(frozen=True)
class Progress:
    key: str
    title: str
    steps: tuple
    source: str
    state: str
    updated: float
    live: str = ""
    inferred_design: bool = False

    @property
    def done(self):
        return sum(status == "completed" for _, status in self.steps)

    def _current(self, translate):
        if self.state == "Closed":
            return translate("Plan closed")
        if self.state == "Done":
            return translate("All steps complete")
        if self.live:
            return " + ".join(translate(role) for role in self.live.split(" + "))
        active = []
        for label, status in self.steps:
            if status in ("in_progress", "blocked"):
                phase = phase_name(label)
                active.append(translate(phase) if phase else label)
        return " + ".join(active) if active else translate("Next step")

    @property
    def current(self):
        return self._current(str)

    @property
    def display_current(self):
        return self._current(tr)

    def data(self):
        generated = self.source in ("Estimated workflow", "Role only")
        return dict(
            id=self.key,
            title=self.title,
            source=self.source,
            state=self.state,
            updated=self.updated,
            current=self.display_current,
            done=self.done,
            steps=[
                dict(
                    id=i,
                    title=tr(name)
                    if generated or (self.inferred_design and name == "Design")
                    else name,
                    status=status,
                )
                for i, (name, status) in enumerate(self.steps)
            ],
        )


def tools_in(line):
    if b'"tool_use"' not in line:
        return
    try:
        record = json.loads(line)
        if record.get("type") != "assistant" or record.get("isSidechain"):
            return
        stamp = datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")).timestamp()
        for call in record["message"]["content"]:
            if not isinstance(call, dict) or call.get("type") != "tool_use":
                continue
            name, args = call.get("name"), call.get("input")
            if not isinstance(args, dict):
                continue
            if name in (PLAN, WRAP) or (
                name == "Skill" and args.get("skill") in ("factory", "morse")
            ):
                yield name, args, stamp, call.get("id")
            elif name == "Bash" and re.search(
                r'(?:^|[/\s])run-worker\.sh["\x27]?\s+(?:codex|cursor|primary|fallback)\s+(dev|qa|verify|audit|review|design|live|ui-audit)\b',
                str(args.get("command", "")),
            ):
                yield "worker", {}, stamp, call.get("id")
    except (
        ValueError,
        KeyError,
        AttributeError,
        OSError,
        TypeError,
        RecursionError,
        OverflowError,
    ):
        return


def scan_offsets(handle, previous):
    """Persist only positions in the journal. Nothing from a prompt or checklist is copied."""
    st = os.fstat(handle.fileno())
    size = st.st_size
    if not (
        isinstance(previous, dict)
        and isinstance(previous.get("positions"), list)
        and previous.get("inode") == st.st_ino
        and type(previous.get("end")) is int
        and 0 <= previous["end"] <= size
        and (previous["end"] != size or previous.get("mtime") == st.st_mtime_ns)
    ):
        previous = {}
    start = previous.get("end", 0)
    found = list(previous.get("positions", []))
    if start == size and previous:
        return previous
    if size - start > MAX_SCAN:
        handle.seek(size - MAX_SCAN)
        handle.readline(MAX_LINE)
        found = []
    else:
        handle.seek(start)
    partial = False
    while handle.tell() < size:
        offset = handle.tell()
        line = handle.readline(min(MAX_LINE, size - offset))
        if not line:
            break
        if not line.endswith(b"\n"):
            if handle.tell() == size:
                handle.seek(offset)
                break
            partial = True
            continue
        if (
            not partial
            and b"Started session " in line
            and b'"tool_result"' in line
            and b"session_id: local_" in line
        ):
            found.append(offset)
        elif not partial and (
            b'__update_plan"' in line
            or b'__wrap_up"' in line
            or b'"Skill"' in line
            or b"run-worker.sh" in line
        ):
            if any(tools_in(line)):
                found.append(offset)
        elif not partial and b'"is_error"' in line and b'"tool_result"' in line:
            if re.search(rb'"is_error"\s*:\s*true', line):
                found.append(offset)
        partial = False
    return dict(inode=st.st_ino, mtime=st.st_mtime_ns, end=handle.tell(), positions=found[-256:])


def replay(handle, index, links=None):
    calls, failed = [], set()
    for pos in index["positions"]:
        if type(pos) is not int or not 0 <= pos < index["end"]:
            continue
        handle.seek(pos)
        line = handle.readline(MAX_LINE)
        if b'"tool_result"' in line and (b'"is_error"' in line or b"Started session " in line):
            try:
                row = json.loads(line)
                if row.get("type") == "user":
                    for part in row["message"]["content"]:
                        if isinstance(part, dict) and part.get("is_error") is True:
                            failed.add(part.get("tool_use_id"))
                        elif (
                            links is not None
                            and isinstance(part, dict)
                            and part.get("type") == "tool_result"
                        ):
                            for block in part.get("content", []):
                                if isinstance(block, dict) and block.get("type") == "text":
                                    m = re.match(
                                        r"^Started session .+?\(session_id: (local_[0-9a-f-]{36})[,)]",
                                        str(block.get("text", "")),
                                    )
                                    if m:
                                        links.add(m[1])
            except (TypeError, AttributeError, KeyError, ValueError, RecursionError):
                continue
        calls.extend(tools_in(line))
    return [(name, args, stamp) for name, args, stamp, key in calls if key not in failed]


def checklist(calls):
    steps, stamp, wrapped, factory = [], 0, False, False
    for name, args, at in calls:
        if name == "Skill":
            factory = True
            if wrapped:
                steps = []
                wrapped = False
        elif name == "worker":
            factory = True
        elif name == WRAP and steps:
            wrapped, stamp = True, at
        elif name == PLAN:
            if "items" in args:
                items = args["items"]
                if not isinstance(items, list) or not 0 < len(items) <= MAX_STEPS:
                    steps = []
                    continue
                replacement = []
                for item in items:
                    if not isinstance(item, dict) or not isinstance(item.get("content"), str):
                        break
                    status = item.get("status", "pending")
                    if status not in ("pending", "completed", "in_progress", "blocked"):
                        break
                    replacement.append((clean_text(item["content"])[:220], status))
                steps = replacement if len(replacement) == len(items) else []
            elif steps:
                if args.get("advance") is True:
                    i = next((i for i, (_, s) in enumerate(steps) if s == "in_progress"), None)
                    if i is not None:
                        steps[i] = (steps[i][0], "completed")
                    j = next((j for j, (_, s) in enumerate(steps) if s == "pending"), None)
                    if j is not None:
                        steps[j] = (steps[j][0], "in_progress")
                done = args.get("done", [])
                for idx in done if isinstance(done, list) else []:
                    if type(idx) is int and 1 <= idx <= len(steps):
                        steps[idx - 1] = (steps[idx - 1][0], "completed")
                start = args.get("start")
                if type(start) is int and 1 <= start <= len(steps):
                    if steps[start - 1][1] == "completed":
                        steps[start - 1 :] = [(title, "pending") for title, _ in steps[start - 1 :]]
                    steps[start - 1] = (steps[start - 1][0], "in_progress")
            wrapped, stamp = False, at
    return tuple(steps), stamp, wrapped, factory


def script_phases(rows, sessions):
    owners = {s.pid: s.session_id for s in sessions}
    by_pid = {r.pid: r for r in rows}
    phases = {}
    for row in rows:
        path, args = program_and_args(row.command)
        if not path.endswith(
            (
                "/factory/scripts/ship.sh",
                "/factory/scripts/integrate.sh",
                "/morse/scripts/ship.sh",
                "/morse/scripts/integrate.sh",
            )
        ):
            continue
        sid = next((owners[p.pid] for p in ancestors(row, by_pid) if p.pid in owners), None)
        if sid:
            phases[sid] = (
                "Integration"
                if path.endswith("integrate.sh")
                else "Package commit"
                if "--commit-only" in args
                else "Release"
            )
    return phases


def active_role(nodes, script):
    if script:
        return script
    roles = []
    for n in iter_nodes(nodes):
        if n.children:
            continue
        if n.role in ("design", "ui-audit"):
            label = "Design"
        elif n.role == "live":
            label = "QA"
        elif n.role in WORK:
            label = ROUTE[WORK[n.role]]
        elif n.role == "audit":
            label = "Audit"
        elif n.node_id.startswith("sub:"):
            label = phase_name(n.label)
        else:
            label = ""
        if label and label not in roles:
            roles.append(label)
    return " + ".join(roles)


def progress_for(group, calls, script="", now=0):
    steps, stamp, wrapped, factory = checklist(calls)
    live = active_role(group.children, script)
    busy = bool(group.children or script or not group.is_idle)
    if busy and (wrapped or (live and all(s == "completed" for _, s in steps))):
        steps = ()
    inferred_design = False
    if steps and "Design" in live:
        previous = len(steps)
        steps = with_design(steps, "in_progress")
        inferred_design = len(steps) > previous
    if steps and live == "Audit":
        # The same read-only role is used for planning, review and QA.
        live = ""
    if steps:
        if all(s == "completed" for _, s in steps):
            state = "Done"
        elif wrapped:
            state = "Closed"
        elif group.needs_input:
            state = "Waiting for input"
        elif any(s == "blocked" for _, s in steps):
            state = "Blocked"
        else:
            state = "In progress" if busy else "Paused"
        return Progress(
            group.key,
            group.title,
            steps,
            "Factory" if factory else "Session plan",
            state,
            stamp,
            live if busy else "",
            inferred_design,
        )
    worker = any(
        n.node_id.startswith("worker:") and n.role != "-" for n in iter_nodes(group.children)
    )
    if not live:
        if busy and factory and not wrapped and calls and calls[-1][0] == "Skill":
            live = "Setup"
        else:
            return None
    if not (script or factory or worker):
        return None
    # A role is evidence of current work only. Earlier gates remain unconfirmed.
    route = list(ROUTE)
    if "Design" in live:
        route.insert(route.index("QA"), "Design")
    if live == "Package commit":
        route[6] = live
    if live == "Integration":
        route[2:6] = [live, "Post-merge checks"]
    state = "Waiting for input" if group.needs_input else "In progress"
    if live == "Audit":
        return Progress(
            group.key, group.title, ((live, "in_progress"),), "Role only", state, now, live
        )
    indices = [i for i, s in enumerate(route) if s in live.split(" + ")]
    if not indices:
        return None
    steps = tuple(
        (s, "in_progress" if i in indices else "unknown" if i < max(indices) else "pending")
        for i, s in enumerate(route)
    )
    return Progress(group.key, group.title, steps, "Estimated workflow", state, now, live)


def collect_progress(
    tree, transcripts, scripts, state_dir, now, save=False, relations=None, hosts=None
):
    path = os.path.join(state_dir, INDEX)
    old = read_json_file(path, 2**20)
    old = old if isinstance(old, dict) else {}
    new, result = {}, []
    for group in tree.groups:
        sid = group.session_id
        if group.key == OTHER_GROUP_KEY:
            for child in group.children:
                item = replace(group, key=child.node_id, children=(child,), title=child.label)
                p = progress_for(item, [], now=now)
                if p:
                    result.append(p)
            continue
        if not sid:
            continue
        calls = []
        if sid in transcripts:
            try:
                with open(transcripts[sid], "rb") as handle:
                    new[sid] = scan_offsets(handle, old.get(sid))
                    links = set()
                    calls = replay(handle, new[sid], links)
                    if relations is not None and hosts:
                        for host in links:
                            child = hosts.get(host)
                            if child and child != sid:
                                relations[child] = sid
            except (OSError, ValueError, TypeError, KeyError, OverflowError):
                pass
        p = progress_for(group, calls, scripts.get(sid, ""), now)
        if p:
            result.append(p)
    if save and new != old:
        try:
            write_json_atomic(path, new)
        except OSError:
            pass
    rank = {
        "Waiting for input": 0,
        "Blocked": 0,
        "In progress": 1,
        "Paused": 2,
        "Closed": 3,
        "Done": 4,
    }
    return tuple(sorted(result, key=lambda p: (rank[p.state], -p.updated, p.key)))


def with_design(steps, status):
    items = list(steps)
    for i, (label, old) in enumerate(items):
        if phase_name(label) == "Design":
            items[i] = (label, status)
            break
    else:
        pos = next(
            (
                i
                for i, (label, _) in enumerate(items)
                if phase_name(label) in ("QA", "Release", "Report")
            ),
            len(items),
        )
        items.insert(pos, ("Design", status))
    return tuple(items)


def design_progress(progress, stream, now):
    """Match only the current package in its own session. Never invent passing stages."""
    recent = {}
    for e in stream:
        if e.get("kind") not in ("worker", "ship", "integrate") or now - e["ts"] > 7200:
            continue
        sid = e.get("session")
        if not sid or not e.get("task_id"):
            continue
        key = (e["task_id"], e.get("package_id", "main"))
        if sid not in recent or recent[sid][0] != key:
            recent[sid] = (key, None)
        role = e.get("role")
        if e["event"] == "start" and (role in ("dev", "verify") or e["kind"] == "integrate"):
            recent[sid] = (key, None)
        if e.get("event") == "design_required":
            recent[sid] = (key, "pending")
        if role == "design":
            if e["event"] == "start":
                recent[sid] = (key, "in_progress")
            elif e["event"] == "end":
                passed = e.get("exit") == 0 and e.get("verdict") == "pass"
                recent[sid] = (key, "completed" if passed else "blocked")
    result = []
    for p in progress:
        sid = p.key.removeprefix("session:")
        state = recent.get(sid, (None, None))[1]
        if state and p.state not in ("Closed", "Done"):
            if state == "in_progress" and "Design" not in p.live:
                state = "pending"
            steps = with_design(p.steps, state)
            p = replace(
                p, steps=steps, inferred_design=p.inferred_design or len(steps) > len(p.steps)
            )
            if state == "blocked" and p.state != "Waiting for input":
                p = replace(p, state="Blocked", live="Design")
        result.append(p)
    return tuple(result)
