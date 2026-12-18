"""The recorder duties of one run: journal and marker cleanup. Held by one process at a time."""

import os
from datetime import datetime

from .events import observe, result, runs
from .journal import append_events, diff_agents, prune_journal
from .outcome import read_outcome
from .records import agent_records, session_records
from .statefs import read_json_file, write_json_atomic

STATE_FILE = "state.json"
STATE_VERSION = 1
# A state older than this is from before the recorder paused (sleep, quit): don't invent ends.
MAX_STATE_AGE_SECONDS = 300


def load_state(state_dir):
    """The previous run's state when its shape is right, else None."""
    data = read_json_file(os.path.join(state_dir, STATE_FILE))
    if not isinstance(data, dict) or data.get("version") != STATE_VERSION:
        return None
    if not isinstance(data.get("agents"), dict) or not isinstance(data.get("sessions"), dict):
        return None
    return data


def is_fresh(state, now):
    updated = state.get("updated_at") if state else None
    return isinstance(updated, (int, float)) and 0 <= now - updated <= MAX_STATE_AGE_SECONDS


def remove_dead_markers(paths):
    for path in paths:
        try:
            os.unlink(path)
        except FileNotFoundError:
            continue


def record(snapshot, state_dir, enabled):
    now, tree = snapshot.now, snapshot.tree
    observe(snapshot, state_dir)
    stored = load_state(state_dir)
    previous = stored if is_fresh(stored, now) else None
    agents, sessions = agent_records(tree, now), session_records(tree)
    events = (
        diff_agents(
            previous["agents"],
            agents,
            now,
            lambda rec: read_outcome(rec["out_file"], rec["started_at"], rec.get("role", "")),
        )
        if previous
        else []
    )
    events = [e for e in events if enabled is None or e.get("kind") in enabled]
    ends = [e for e in events if e["event"] == "end"]
    for item in runs(snapshot.stream):
        if item["kind"] == "worker" and "exit" in item:
            for e in ends:
                if e["id"] == "worker:" + str(item["pid"]) and abs(e["ts"] - item["ts"]) < 45:
                    e["outcome"] = result(item)
    append_events(state_dir, events)
    write_json_atomic(
        os.path.join(state_dir, STATE_FILE),
        {
            "version": STATE_VERSION,
            "updated_at": now,
            "agents": agents,
            "sessions": sessions,
            "total": tree.total,
        },
    )
    prune_journal(state_dir, datetime.fromtimestamp(now).date())
    remove_dead_markers(snapshot.dead_markers)
