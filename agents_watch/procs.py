"""Parse and classify running processes."""

import math
import os
import re
import subprocess

from .config import WORKER_CPU_ACTIVE_PERCENT
from .models import ProcessRow, Worker
from .text import clean_text

PS_COMMAND = ["/bin/ps", "-U", str(os.getuid()), "-ww", "-o", "pid=,ppid=,etime=,%cpu=,command="]
INTERPRETERS = {"node", "bash", "sh", "zsh", "env", "python", "python3"}
CHATGPT_APP_PREFIX = "/Applications/ChatGPT.app"
WRAPPER_KIND = "wrapper"
SECONDS_PER_DAY = 86400


def parse_cpu(raw):
    try:
        value = float(raw.replace(",", "."))
    except ValueError:
        return 0.0
    return value if math.isfinite(value) else 0.0


def parse_ps(text):
    rows = []
    for line in text.splitlines():
        parts = line.split(None, 4)
        if len(parts) == 5 and parts[0].isdigit() and parts[1].isdigit():
            rows.append(
                ProcessRow(int(parts[0]), int(parts[1]), parts[2], parse_cpu(parts[3]), parts[4])
            )
    return rows


def etime_seconds(etime):
    """Parse ps etime ([[dd-]hh:]mm:ss); malformed input counts as 0."""
    days, _, clock = etime.rpartition("-")
    try:
        fields = [int(part) for part in clock.split(":")]
        day_count = int(days) if days else 0
    except ValueError:
        return 0
    seconds = 0
    for field in fields:
        seconds = seconds * 60 + field
    return day_count * SECONDS_PER_DAY + seconds


def program_and_args(command):
    """Return (program path, remaining tokens), skipping a leading interpreter."""
    tokens = command.split()
    if not tokens:
        return "", []
    index = 0
    if os.path.basename(tokens[0]) in INTERPRETERS:
        index = 1
        while index < len(tokens) and tokens[index].startswith("-"):
            index += 1
    if index >= len(tokens):
        return "", []
    return tokens[index], tokens[index + 1 :]


def executable_name(command):
    """Basename of the executable for commands whose path may contain spaces."""
    head = re.match(r"(.*?)(?=\s-|$)", command).group(1)
    return os.path.basename(head).split(" ")[0]


def option_value(command, pattern):
    match = re.search(pattern, command)
    return match.group(1) if match else ""


def repo_name(command, flag):
    value = option_value(command, rf"\s{flag}[ =](.+?)(?=\s-\S|$)")
    return clean_text(os.path.basename(value.rstrip("/")))


def match_kind(row):
    """Parse and classify running processes."""
    if row.command.startswith(CHATGPT_APP_PREFIX):
        return None
    program, args = program_and_args(row.command)
    name = os.path.basename(program)
    if name == "run-worker.sh":
        return WRAPPER_KIND
    if name == "codex" and args and args[0] == "exec":
        return "codex"
    is_cursor_entry = name == "index.js" and "/cursor-agent/" in program
    if name in ("cursor-agent", "agent") or is_cursor_entry:
        if "-p" in args or "--print" in args:
            return "cursor"
    return None


EFFORTS = ("low", "medium", "high")
WRAPPER_PATH_ARGS = 3  # repo-dir, brief-file, out-file


def path_groups(tokens):
    """ps loses quoting, so a path with spaces arrives as several tokens; a new group starts at `/`."""
    groups = []
    for token in tokens:
        if token.startswith("/") or not groups:
            groups.append([token])
        else:
            groups[-1].append(token)
    return [" ".join(group) for group in groups]


def wrapper_tail(args):
    """(repo, out_file, effort) from the args after <kind> <role>; out_file is '' when unsure."""
    rest = list(args)
    effort = rest.pop() if rest and rest[-1] in EFFORTS else ""
    groups = path_groups(rest)
    if len(groups) == WRAPPER_PATH_ARGS and all(g.startswith("/") for g in groups):
        return groups[0], groups[2], effort
    repo = rest[0] if rest else ""
    out_file = rest[-1] if len(rest) >= WRAPPER_PATH_ARGS and rest[-1].startswith("/") else ""
    return repo, out_file, effort


def parse_wrapper_args(command):
    _, args = program_and_args(command)
    kind, role = (args + ["", ""])[:2]
    kind = {"primary": "codex", "fallback": "cursor"}.get(kind, kind)
    repo, out_file, effort = wrapper_tail(args[2:])
    return {
        "kind": kind,
        "role": clean_text(role),
        "repo": clean_text(os.path.basename(repo.rstrip("/"))),
        "out_file": out_file,
        "effort": clean_text(effort),
    }


def ancestors(row, by_pid):
    seen = set()
    current = by_pid.get(row.ppid)
    while current is not None and current.pid not in seen:
        seen.add(current.pid)
        yield current
        current = by_pid.get(current.ppid)


def topmost(rows, kinds, by_pid):
    """Keep only matched rows that have no matched ancestor of the same kind."""
    return [
        row
        for row in rows
        if kinds.get(row.pid)
        and not any(kinds.get(a.pid) == kinds[row.pid] for a in ancestors(row, by_pid))
    ]


def children_index(rows):
    index = {}
    for row in rows:
        index.setdefault(row.ppid, []).append(row.pid)
    return index


def is_cpu_active(root_pid, by_pid, children_by_pid):
    """True when the process or any descendant burns more than the idle CPU threshold."""
    pending, seen = [root_pid], set()
    while pending:
        pid = pending.pop()
        if pid in seen:
            continue
        seen.add(pid)
        if pid in by_pid and by_pid[pid].cpu > WORKER_CPU_ACTIVE_PERCENT:
            return True
        pending.extend(children_by_pid.get(pid, ()))
    return False


def build_worker(row, kind, wrapper_row, is_active):
    wrapper = parse_wrapper_args(wrapper_row.command) if wrapper_row else {}
    effort = option_value(row.command, r'model_reasoning_effort=\\?"?(\w+)')
    model_pattern = r"\s-m[ =](\S+)" if kind == "codex" else r"\s--model[ =](\S+)"
    flag = "-C" if kind == "codex" else "--workspace"
    return Worker(
        key=wrapper_row.pid if wrapper_row else row.pid,
        pid=row.pid,
        kind=kind,
        role=wrapper.get("role") or "-",
        repo=repo_name(row.command, flag) or wrapper.get("repo") or "?",
        model=clean_text(option_value(row.command, model_pattern)) or "-",
        effort=clean_text(effort) or wrapper.get("effort") or "",
        elapsed_seconds=etime_seconds(row.etime),
        state="running",
        is_cpu_active=is_active,
        out_file=wrapper.get("out_file", ""),
    )


def starting_worker(row, is_active):
    wrapper = parse_wrapper_args(row.command)
    kind = wrapper["kind"] if wrapper["kind"] in ("codex", "cursor") else "codex"
    return Worker(
        row.pid,
        row.pid,
        kind,
        wrapper["role"] or "-",
        wrapper["repo"] or "?",
        "-",
        wrapper["effort"],
        etime_seconds(row.etime),
        "starting",
        is_active,
        wrapper["out_file"],
    )


def nearest_wrapper(row, by_pid, kinds):
    return next((a for a in ancestors(row, by_pid) if kinds[a.pid] == WRAPPER_KIND), None)


def classify_workers(rows):
    """Parse and classify running processes."""
    by_pid = {row.pid: row for row in rows}
    children = children_index(rows)
    kinds = {row.pid: match_kind(row) for row in rows}
    kept = topmost(rows, kinds, by_pid)
    workers, busy_wrappers = [], set()
    for row in kept:
        if kinds[row.pid] == WRAPPER_KIND:
            continue
        wrapper_row = nearest_wrapper(row, by_pid, kinds)
        if wrapper_row:
            busy_wrappers.add(wrapper_row.pid)
        workers.append(
            build_worker(row, kinds[row.pid], wrapper_row, is_cpu_active(row.pid, by_pid, children))
        )
    for row in kept:
        if kinds[row.pid] == WRAPPER_KIND and row.pid not in busy_wrappers:
            workers.append(starting_worker(row, is_cpu_active(row.pid, by_pid, children)))
    return workers


def live_claude_pids(rows):
    return {row.pid for row in rows if executable_name(row.command) == "claude"}


def read_process_table():
    try:
        result = subprocess.run(
            PS_COMMAND, capture_output=True, text=True, errors="replace", timeout=5, check=True
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"agents-watch: cannot run ps: {error}")
    return parse_ps(result.stdout)
