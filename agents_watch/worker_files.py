"""Locate worker log and rollout files."""

import json
import os
import re
import subprocess
from dataclasses import dataclass

from .config import CODEX_SESSIONS_DIR, CODEX_TAIL_BYTES
from .limits import read_tail

LSOF_TIMEOUT_SECONDS = 3
LOG_NAME = "worker.log"
ROLLOUT_NAME = re.compile(r"rollout-[^/]+\.jsonl")
# Characters a SwiftBar parameter can carry without quoting.
SAFE_PATH = re.compile(r"/[A-Za-z0-9_./+@=-]+")
ROLLOUT_START_SLACK_SECONDS = 5
STDOUT_FD = "1"


@dataclass(frozen=True)
class WorkerFiles:
    log_path: str = ""
    rollout_path: str = ""


def parse_lsof_fields(text):
    """[(fd, type, name)] from `lsof -Fftn` output."""
    entries, current = [], None
    for line in text.splitlines():
        if not line:
            continue
        tag, value = line[0], line[1:]
        if tag == "f":
            current = {"fd": value, "type": "", "name": ""}
            entries.append(current)
        elif current is not None and tag in ("t", "n"):
            current["type" if tag == "t" else "name"] = value
    return [(e["fd"], e["type"], e["name"]) for e in entries]


def pick_files(entries, codex_root):
    """Locate worker log and rollout files."""
    log_path = next(
        (
            name
            for fd, kind, name in entries
            if fd == STDOUT_FD
            and kind == "REG"
            and os.path.basename(name) == LOG_NAME
            and SAFE_PATH.fullmatch(name)
        ),
        "",
    )
    rollout = next(
        (
            name
            for _, kind, name in entries
            if kind == "REG"
            and name.startswith(codex_root + os.sep)
            and ROLLOUT_NAME.fullmatch(os.path.basename(name))
        ),
        "",
    )
    return WorkerFiles(log_path, rollout)


def lookup_worker_files(pid, runner=subprocess.run, codex_root=CODEX_SESSIONS_DIR):
    command = ["/usr/sbin/lsof", "-p", str(int(pid)), "-Fftn"]
    try:
        result = runner(
            command, capture_output=True, text=True, errors="replace", timeout=LSOF_TIMEOUT_SECONDS
        )
    except (OSError, subprocess.TimeoutExpired):
        return WorkerFiles()  # lsof missing or slow: the menu simply offers no log item
    return pick_files(parse_lsof_fields(result.stdout), codex_root)


def rollout_total_tokens(tail_text):
    """total_tokens of the last token_count line, or None."""
    for line in reversed(tail_text.splitlines()):
        if '"total_token_usage"' not in line:
            continue
        try:
            payload = json.loads(line).get("payload", {})
            total = payload["info"]["total_token_usage"]["total_tokens"]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if isinstance(total, int) and not isinstance(total, bool) and total >= 0:
            return total
    return None


def codex_worker_tokens(rollout_path, started_at):
    """Tokens only when the rollout is demonstrably this worker's: open in its process and born after it."""
    if not rollout_path:
        return None
    try:
        born = getattr(os.stat(rollout_path), "st_birthtime", None)
        if born is None or born < started_at - ROLLOUT_START_SLACK_SECONDS:
            return None
        return rollout_total_tokens(read_tail(rollout_path, CODEX_TAIL_BYTES))
    except OSError:
        return None
