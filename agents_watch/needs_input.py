"""Sessions waiting for the user, from marker files written by the Notification hook."""

import os
import re
from dataclasses import dataclass

from .config import (
    NEEDS_INPUT_ANSWER_SLACK_SECONDS,
    NEEDS_INPUT_DIR,
    NEEDS_INPUT_MAX_AGE_SECONDS,
)
from .statefs import read_json_file

KINDS = ("permission", "idle", "other")
MAX_MARKER_BYTES = 4096
MARKER_SUFFIX = ".json"
UUID_SHAPE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# Markers dated in the future by more than clock noise are forged or broken.
MAX_FUTURE_SKEW_SECONDS = 60


@dataclass(frozen=True)
class Marker:
    session_id: str
    at: float
    kind: str


def parse_marker(data, expected_session_id):
    """A Marker from parsed JSON, or None when shape, id or numbers are off."""
    if not isinstance(data, dict) or data.get("session_id") != expected_session_id:
        return None
    at = data.get("at")
    if not isinstance(at, (int, float)) or isinstance(at, bool) or at != at or at <= 0:
        return None
    kind = data.get("kind")
    return Marker(expected_session_id, float(at), kind if kind in KINDS else "other")


def marker_state(marker, now, is_live, transcript_mtime):
    """'active', or why it is dead: 'expired', 'answered', 'gone'."""
    if not is_live:
        return "gone"
    if now - marker.at >= NEEDS_INPUT_MAX_AGE_SECONDS or marker.at - now > MAX_FUTURE_SKEW_SECONDS:
        return "expired"
    if (
        transcript_mtime is not None
        and transcript_mtime > marker.at + NEEDS_INPUT_ANSWER_SLACK_SECONDS
    ):
        return "answered"
    return "active"


def marker_files(state_dir):
    """(session id, path) for every file named like a UUID; anything else is ignored."""
    directory = os.path.join(state_dir, NEEDS_INPUT_DIR)
    try:
        names = os.listdir(directory)
    except OSError:
        return []
    return [
        (name[: -len(MARKER_SUFFIX)], os.path.join(directory, name))
        for name in names
        if name.endswith(MARKER_SUFFIX) and UUID_SHAPE.fullmatch(name[: -len(MARKER_SUFFIX)])
    ]


def mtime_or_none(path):
    try:
        return os.stat(path).st_mtime
    except OSError:
        return None


def read_needs_input(state_dir, transcripts, live_ids, now):
    """(active {session_id: Marker}, dead marker paths). `transcripts` maps session id -> path."""
    active, dead = {}, []
    for session_id, path in marker_files(state_dir):
        marker = parse_marker(read_json_file(path, MAX_MARKER_BYTES), session_id)
        if marker is None:
            dead.append(path)
            continue
        mtime = mtime_or_none(transcripts[session_id]) if session_id in transcripts else None
        if marker_state(marker, now, session_id in live_ids, mtime) == "active":
            active[session_id] = marker
        else:
            dead.append(path)
    return active, dead
