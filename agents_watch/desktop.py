"""Read local desktop turn metadata without accessing message bodies or opening a writer."""

import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote_from_bytes

from .models import Group, Node
from .needs_input import UUID_SHAPE
from .text import clean_text

HOME = Path.home() / ".codex"
DAY = 86400


def parent_id(source):
    try:
        value = json.loads(source)["subagent"]["thread_spawn"]["parent_thread_id"]
        return value if isinstance(value, str) and UUID_SHAPE.fullmatch(value) else ""
    except (ValueError, KeyError, TypeError):
        return ""


def readonly(folder, stem):
    versions = [p for p in Path(folder).glob(stem + "_*.sqlite") if p.stem.split("_")[-1].isdigit()]
    if not versions:
        raise FileNotFoundError(stem)
    path = max(versions, key=lambda p: int(p.stem.split("_")[-1]))
    db = sqlite3.connect(
        "file://" + quote_from_bytes(os.fsencode(path.absolute())) + "?mode=ro",
        uri=True,
        timeout=0.15,
    )
    db.row_factory = sqlite3.Row
    return db


def root_of(sid, threads):
    seen = {sid}
    while sid in threads:
        parent = threads[sid]["parent"]
        if not parent or parent in seen:
            break
        seen.add(parent)
        sid = parent
    return sid


def desktop_data(now, days=1, folder=HOME):
    start = datetime.fromtimestamp(now).date() - timedelta(days=days - 1)
    since = datetime.combine(start, datetime.min.time()).timestamp()
    try:
        with (
            closing(readonly(folder, "state")) as state,
            closing(readonly(folder, "thread_history")) as history,
        ):
            rows = state.execute(
                """
                SELECT id, name, cwd, source, model, reasoning_effort, agent_nickname, agent_path,
                       updated_at, archived
                FROM threads WHERE originator='Codex Desktop' AND updated_at>=?
                AND (source='vscode' OR source LIKE '{"subagent":%')
                """,
                (min(now - DAY, since),),
            )
            threads = {
                r["id"]: dict(r, parent=parent_id(r["source"]))
                for r in rows
                if UUID_SHAPE.fullmatch(r["id"])
            }
            return read_turns(history, threads, since, now)
    except (sqlite3.Error, OSError, TypeError, ValueError):
        return (), [], "Desktop chat data unavailable"


def read_turns(history, threads, since, now):
    live, events = {}, []
    for sid, thread in threads.items():
        root = root_of(sid, threads)
        owner = threads.get(root, thread)
        title = clean_text(owner["name"] or "Desktop chat")[:100]
        project = clean_text(os.path.basename(owner["cwd"] or ""))
        if project.startswith("new-chat-"):
            project = ""
        role = (
            thread["agent_nickname"]
            or os.path.basename(thread["agent_path"] or "")
            or ("Agent" if thread["parent"] else "Chat")
        )
        model = clean_text(thread["model"] or "Codex")
        effort = clean_text(thread["reasoning_effort"] or "")
        turns = history.execute(
            """
            SELECT turn_id, status, started_at, completed_at, duration_ms
            FROM thread_turns WHERE thread_id=? AND (completed_at>=? OR completed_at IS NULL)
            ORDER BY rollout_ordinal DESC""",
            (sid, since),
        )
        for index, row in enumerate(turns):
            status, end = row["status"], row["completed_at"]
            if status == "inProgress":
                if (
                    index
                    or thread["archived"]
                    or end
                    or thread["updated_at"] < now - DAY
                    or not row["started_at"]
                    or not 0 <= now - row["started_at"] <= DAY
                ):
                    continue
                node = Node(
                    "desktop:" + sid,
                    "codex",
                    clean_text(role),
                    model + ("/" + effort if effort else ""),
                    project,
                    now - row["started_at"],
                    "running",
                    True,
                    quiet_seconds=max(0, now - thread["updated_at"]),
                )
                live.setdefault(root, (title, project, []))[2].append(node)
            elif end and since <= end <= now:
                result = {"completed": "done", "failed": "failed", "interrupted": "interrupted"}
                events.append(
                    dict(
                        id="desktop:" + row["turn_id"],
                        kind="codex",
                        event="end",
                        ts=end,
                        role=clean_text(role),
                        label=project,
                        session=title,
                        model=model,
                        thread=root,
                        outcome=result.get(status, "unknown"),
                        duration=max(0, (row["duration_ms"] or 0) / 1000),
                    )
                )
    groups = []
    for root, (title, project, nodes) in live.items():
        # A parent with active children is shown as their heading, never an extra executor.
        parents = {threads[n.node_id[8:]]["parent"] for n in nodes}
        leaves = tuple(n for n in nodes if n.node_id[8:] not in parents) or tuple(nodes)
        groups.append(Group("desktop:" + root, title, project, False, leaves))
    return tuple(groups), events, ""


def desktop_meters(now, folder=HOME):
    try:
        with closing(readonly(folder, "state")) as state:
            return [
                (sid, "codex", os.path.basename(cwd or ""), total)
                for sid, cwd, total in state.execute(
                    """
                      SELECT id,cwd,tokens_used FROM threads
                      WHERE originator='Codex Desktop' AND source='vscode' AND updated_at>=?""",
                    (now - DAY,),
                )
                if UUID_SHAPE.fullmatch(sid) and type(total) is int and total >= 0
            ]
    except (sqlite3.Error, OSError, TypeError, ValueError):
        return []
