"""Usage-limit windows per provider: pure parsers plus small file readers."""

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime

from .config import (
    CLAUDE_LIMITS_FILE,
    CODEX_ROLLOUT_CANDIDATES,
    CODEX_TAIL_BYTES,
    MAX_LIMIT_FILE_BYTES,
)
from .desktop import readonly
from .statefs import read_json_file

MIN_SANE_EPOCH = 1_000_000_000
MAX_FUTURE_SECONDS = 400 * 86400
MAX_PERCENT = 100.0
MAX_SPEND_PERCENT = 1000.0  # a spend limit can be exceeded
WEEK_MINUTES, FIVE_HOUR_MINUTES = 10080, 300
CLAUDE_WINDOWS = (
    ("five_hour", "5h", MAX_PERCENT),
    ("seven_day", "week", MAX_PERCENT),
    ("spend_limit", "spend", MAX_SPEND_PERCENT),
)


@dataclass(frozen=True)
class LimitWindow:
    label: str
    percent: float
    resets_at: float


@dataclass(frozen=True)
class ProviderLimits:
    windows: tuple = ()
    captured_at: float | None = None  # when the numbers were observed; None = unknown


@dataclass(frozen=True)
class LimitsReport:
    codex: ProviderLimits | None = None
    claude: ProviderLimits | None = None  # None: no cache file


def valid_number(value, low, high):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value == value
        and low <= value <= high
    )


def valid_epoch(value, now):
    return valid_number(value, MIN_SANE_EPOCH, now + MAX_FUTURE_SECONDS)


def window_label(minutes):
    if not valid_number(minutes, 1, 10**7):
        return None
    minutes = int(minutes)
    if minutes == FIVE_HOUR_MINUTES:
        return "5h"
    if minutes == WEEK_MINUTES:
        return "week"
    if minutes % 1440 == 0:
        return f"{minutes // 1440}d"
    return f"{max(round(minutes / 60), 1)}h"


def codex_window(raw, now):
    if not isinstance(raw, dict):
        return None
    label = window_label(raw.get("window_minutes"))
    percent, resets_at = raw.get("used_percent"), raw.get("resets_at")
    if (
        label is None
        or not valid_number(percent, 0, MAX_PERCENT)
        or not valid_epoch(resets_at, now)
    ):
        return None
    return LimitWindow(label, float(percent), float(resets_at))


def parse_codex_rate_limits(record, now):
    """Windows from one parsed rollout line (a token_count event); None when it is not one."""
    payload = record.get("payload") if isinstance(record, dict) else None
    limits = payload.get("rate_limits") if isinstance(payload, dict) else None
    if not isinstance(limits, dict) or payload.get("type") != "token_count":
        return None
    windows = [codex_window(limits.get(name), now) for name in ("primary", "secondary")]
    return tuple(w for w in windows if w is not None)


def parse_iso_epoch(text):
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def last_rate_limits(tail_text, now):
    """(windows, observed-at epoch or None) from the last usable token_count line of a file tail."""
    for line in reversed(tail_text.splitlines()):
        if '"rate_limits"' not in line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        windows = parse_codex_rate_limits(record, now)
        if windows:
            return windows, parse_iso_epoch(record.get("timestamp"))
    return None


def read_tail(path, max_bytes):
    """Last `max_bytes` of a file as text, without a leading partial line."""
    with open(path, "rb") as handle:
        size = os.fstat(handle.fileno()).st_size
        handle.seek(max(size - max_bytes, 0))
        data = handle.read()
    text = data.decode("utf-8", errors="replace")
    return text if size <= max_bytes else text.partition("\n")[2]


def newest_rollouts(sessions_dir, limit):
    """Newest rollout files by walking YYYY/MM/DD directories from the latest down."""
    found = []

    def descend(path, depth):
        for name in sorted(os.listdir(path), reverse=True):
            if len(found) >= limit:
                return
            child = os.path.join(path, name)
            if depth < 3 and os.path.isdir(child):
                descend(child, depth + 1)
            elif depth == 3 and name.startswith("rollout-") and name.endswith(".jsonl"):
                found.append(child)

    try:
        descend(sessions_dir, 0)
    except OSError:
        pass
    return found


def read_codex_limits(sessions_dir, now):
    candidates = newest_rollouts(sessions_dir, CODEX_ROLLOUT_CANDIDATES)
    # A resumed chat can live under a much older date.
    try:
        with closing(readonly(os.path.dirname(sessions_dir), "state")) as db:
            rows = db.execute(
                "SELECT rollout_path FROM threads WHERE archived=0 ORDER BY updated_at DESC LIMIT 4"
            )
            for (path,) in rows:
                if (
                    path
                    and os.path.realpath(path).startswith(os.path.realpath(sessions_dir) + os.sep)
                    and os.path.basename(path).startswith("rollout-")
                    and path.endswith(".jsonl")
                ):
                    candidates.append(path)
    except (OSError, sqlite3.Error):
        pass
    latest = None
    for path in dict.fromkeys(candidates):
        try:
            found = last_rate_limits(read_tail(path, CODEX_TAIL_BYTES), now)
            observed = found[1] if found and found[1] else os.path.getmtime(path)
        except OSError:
            continue
        if found and (not latest or observed > latest.captured_at):
            latest = ProviderLimits(found[0], observed)
    return latest


def parse_claude_limits(data, now):
    """Windows from the cache file shape; absent or invalid windows are skipped."""
    limits = data.get("rate_limits") if isinstance(data, dict) else None
    captured = data.get("captured_at") if isinstance(data, dict) else None
    if not isinstance(limits, dict):
        return ProviderLimits()
    windows = []
    for name, label, max_percent in CLAUDE_WINDOWS:
        raw = limits.get(name)
        if (
            isinstance(raw, dict)
            and valid_number(raw.get("used_percentage"), 0, max_percent)
            and valid_epoch(raw.get("resets_at"), now)
        ):
            windows.append(
                LimitWindow(label, float(raw["used_percentage"]), float(raw["resets_at"]))
            )
    return ProviderLimits(tuple(windows), float(captured) if valid_epoch(captured, now) else None)


def read_claude_limits(state_dir, now):
    data = read_json_file(os.path.join(state_dir, CLAUDE_LIMITS_FILE), MAX_LIMIT_FILE_BYTES)
    return None if data is None else parse_claude_limits(data, now)


def read_limits(sessions_dir, state_dir, now):
    return LimitsReport(read_codex_limits(sessions_dir, now), read_claude_limits(state_dir, now))
