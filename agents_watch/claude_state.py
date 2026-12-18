"""Read local session and subagent metadata."""

import glob
import json
import os
import re

from .config import IDLE_STATUS, SUBAGENT_ACTIVE_SECONDS
from .models import Session, Subagent
from .text import text_field

AGENT_META_NAME = re.compile(r"agent-([A-Za-z0-9_-]+)\.meta\.json")
META_SUFFIX = ".meta.json"
SAFE_ID = re.compile(r"[A-Za-z0-9_-]+")


def parse_session_record(data):
    """Return a Session from a parsed sessions/<pid>.json, or None if unusable."""
    if not isinstance(data, dict):
        return None
    pid, session_id = data.get("pid"), data.get("sessionId")
    if not isinstance(pid, int) or isinstance(pid, bool):
        return None
    if not isinstance(session_id, str) or not session_id:
        return None
    updated = data.get("statusUpdatedAt")
    since = updated / 1000 if type(updated) is int and 0 < updated < 10**14 else 0
    return Session(
        pid,
        session_id,
        text_field(data, "name"),
        text_field(data, "cwd"),
        text_field(data, "status", IDLE_STATUS),
        since,
        text_field(data, "hostSessionId"),
    )


def select_live_sessions(sessions, live_pids):
    """Read local session and subagent metadata."""
    return [s for s in sessions if s.pid in live_pids]


def is_running_subagent(meta, mtime, now):
    return (
        isinstance(meta, dict)
        and isinstance(meta.get("agentType"), str)
        and meta.get("finished") is not True
        and now - mtime <= SUBAGENT_ACTIVE_SECONDS
    )


def agent_id_from_path(meta_path):
    match = AGENT_META_NAME.fullmatch(os.path.basename(meta_path))
    return match.group(1) if match else ""


def parent_agent_id(meta):
    """parentAgentId may or may not carry the `agent-` filename prefix."""
    return text_field(meta, "parentAgentId").removeprefix("agent-")


def build_subagent(session_id, agent_id, meta, started_at, modified_at, transcript=""):
    return Subagent(
        session_id,
        agent_id,
        parent_agent_id(meta),
        text_field(meta, "agentType", "-"),
        text_field(meta, "description"),
        text_field(meta, "model", "-"),
        text_field(meta, "effort"),
        started_at,
        modified_at,
        transcript,
    )


def read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None  # unreadable or mid-write: skip this round


def load_sessions(sessions_dir):
    paths = glob.glob(os.path.join(glob.escape(sessions_dir), "*.json"))
    return [s for s in map(parse_session_record, map(read_json, paths)) if s]


def birth_time(stat):
    return getattr(stat, "st_birthtime", stat.st_ctime)


def read_subagent(session_id, meta_path, now):
    """The meta file is rewritten on each (re)start, so its birth time is the honest start."""
    agent_id = agent_id_from_path(meta_path)
    transcript = meta_path[: -len(META_SUFFIX)] + ".jsonl"
    try:
        transcript_stat = os.stat(transcript)
        meta_stat = os.stat(meta_path)
    except OSError:
        return None
    meta = read_json(meta_path)
    if not agent_id or not is_running_subagent(meta, transcript_stat.st_mtime, now):
        return None
    return build_subagent(
        session_id, agent_id, meta, birth_time(meta_stat), transcript_stat.st_mtime, transcript
    )


def scan_subagents(projects_dir, session_ids, now):
    found = []
    for session_id in session_ids:
        pattern = os.path.join(
            glob.escape(projects_dir),
            "*",
            glob.escape(session_id),
            "subagents",
            "**",
            "agent-*.meta.json",
        )
        found.extend(
            filter(
                None,
                (
                    read_subagent(session_id, path, now)
                    for path in glob.glob(pattern, recursive=True)
                ),
            )
        )
    return found


def session_transcripts(projects_dir, session_ids):
    """Map session id -> its transcript path, for sessions whose file exists."""
    found = {}
    for session_id in session_ids:
        if not SAFE_ID.fullmatch(session_id):
            continue
        pattern = os.path.join(glob.escape(projects_dir), "*", glob.escape(session_id) + ".jsonl")
        matches = glob.glob(pattern)
        if matches:
            found[session_id] = max(matches, key=os.path.getmtime)
    return found
