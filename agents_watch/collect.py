"""Collect local activity in a single snapshot."""

import os
import time
from pathlib import Path

from .claude_state import (
    load_sessions,
    scan_subagents,
    select_live_sessions,
    session_transcripts,
)
from .config import (
    ALERTS_OFF_FLAG,
    CODEX_SESSIONS_DIR,
    IDLE_STATUS,
    KINDS,
    LIMITS_DIR,
    PROJECTS_DIR,
    SESSIONS_DIR,
    STATE_DIR,
    worker_timeout_seconds,
)
from .desktop import desktop_data, desktop_meters
from .events import read_stream
from .limits import LimitsReport, read_claude_limits, read_codex_limits
from .models import Extras, Snapshot
from .needs_input import read_needs_input
from .phases import collect_progress, design_progress, script_phases
from .procs import classify_workers, live_claude_pids, read_process_table
from .quota import read_quotas
from .statefs import flag_is_set
from .token_cache import cached_usage, scan_and_save
from .tree import build_tree
from .usage import Usage
from .worker_files import codex_worker_tokens, lookup_worker_files


def shown_sessions(sessions, subagents):
    """Sessions whose rows are on screen: busy ones and any that still own subagents."""
    with_children = {sub.session_id for sub in subagents}
    return [s for s in sessions if s.status != IDLE_STATUS or s.session_id in with_children]


def transcript_targets(shown, subagents, transcripts):
    """(path, usage key) for every transcript worth counting."""
    shown_ids = {s.session_id for s in shown}
    targets = [(transcripts[sid], f"session:{sid}") for sid in shown_ids if sid in transcripts]
    targets += [
        (sub.transcript, f"sub:{sub.agent_id}")
        for sub in subagents
        if sub.transcript and sub.session_id in shown_ids
    ]
    return targets


def claude_usage(state_dir, targets, now, is_recorder):
    paths = [path for path, _ in targets]
    by_path = (
        scan_and_save(state_dir, paths, now) if is_recorder else cached_usage(state_dir, paths)
    )
    return {key: by_path[path] for path, key in targets if path in by_path}


def worker_details(workers, now):
    """(live log path by worker key, usage by node id) from one lsof call per running worker."""
    logs, usage = {}, {}
    for worker in workers:
        if worker.state != "running":
            continue
        files = lookup_worker_files(worker.pid)
        if files.log_path:
            logs[worker.key] = files.log_path
        total = (
            codex_worker_tokens(files.rollout_path, now - worker.elapsed_seconds)
            if worker.kind == "codex"
            else None
        )
        if total:
            usage[f"worker:{worker.key}"] = Usage(total_tokens=total)
    return logs, usage


def collect_snapshot(
    tracker=None,
    environ=os.environ,
    state_dir=STATE_DIR,
    is_recorder=False,
    enabled=KINDS,
    source=None,
    factory=True,
):
    """`tracker` (live mode) supplies idle times; `is_recorder` lets this run advance the token scan."""
    rows = read_process_table()
    now = time.time()
    sessions = (
        select_live_sessions(load_sessions(SESSIONS_DIR), live_claude_pids(rows))
        if "claude" in enabled
        else []
    )
    subagents = scan_subagents(PROJECTS_DIR, [s.session_id for s in sessions], now)
    workers = [w for w in classify_workers(rows) if w.kind in enabled]
    idle_for = tracker.observe(workers, now) if tracker else {}
    transcripts = session_transcripts(PROJECTS_DIR, [s.session_id for s in sessions])
    markers, dead = read_needs_input(state_dir, transcripts, {s.session_id for s in sessions}, now)
    if source and sessions:
        external, _ = read_needs_input(source, transcripts, {s.session_id for s in sessions}, now)
        markers.update(external)
    targets = transcript_targets(shown_sessions(sessions, subagents), subagents, transcripts)
    logs, worker_usage = worker_details(workers, now)
    usage = claude_usage(state_dir, targets, now, is_recorder) | worker_usage
    desktop, events, warning = desktop_data(now) if "codex" in enabled else ((), [], "")
    if source and warning and not any((Path.home() / ".codex").glob("thread_history_*.sqlite")):
        warning = ""
    tree = build_tree(
        rows,
        sessions,
        subagents,
        workers,
        now,
        idle_for,
        worker_timeout_seconds(environ),
        Extras(usage, markers, logs),
        desktop,
    )
    parents = {}
    hosts = {s.host_id: s.session_id for s in sessions if s.host_id}
    progress = collect_progress(
        tree,
        transcripts,
        script_phases(rows, sessions),
        state_dir,
        now,
        is_recorder,
        parents,
        hosts,
    )
    events_local = read_stream(now, 30, state_dir)
    if source and factory:
        events_local.extend(
            e for e in read_stream(now, 30, source) if e["kind"] in ("worker", "ship", "integrate")
        )
    stream = tuple(
        sorted(
            (
                e
                for e in events_local
                if (e["kind"] == "worker" and factory and e.get("worker") in enabled)
                or (e["kind"] in ("ship", "integrate") and factory)
                or (e["kind"] in ("plan", "link", "input") and "claude" in enabled)
                or (e["kind"] in ("meter", "limit") and e.get("event") in enabled)
            ),
            key=lambda e: e["ts"],
        )
    )
    progress = design_progress(progress, stream, now)
    logging = not flag_is_set(state_dir, "factory-off")
    meters = []
    if is_recorder and logging:
        meters = desktop_meters(now) if "codex" in enabled else []
        for g in tree.groups:
            u = usage.get("session:" + g.session_id)
            if u and not u.is_partial:
                meters.append(
                    (g.session_id, "claude", g.location, u.input_tokens + u.output_tokens)
                )
    quotas = (
        {k: v for k, v in read_quotas(LIMITS_DIR, now).items() if k in enabled} if factory else {}
    )
    limits = LimitsReport(
        read_codex_limits(CODEX_SESSIONS_DIR, now) if "codex" in enabled else None,
        read_claude_limits(source or state_dir, now) if "claude" in enabled else None,
    )
    return Snapshot(
        tree,
        quotas,
        now,
        limits,
        not flag_is_set(state_dir, ALERTS_OFF_FLAG),
        tuple(dead),
        tuple(events),
        warning,
        progress,
        parents,
        stream,
        tuple(meters),
        logging,
    )
