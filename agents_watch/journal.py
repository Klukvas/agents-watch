"""Journal of agent starts and ends (JSONL per day) and the summary built from it."""

import json
import os
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .config import JOURNAL_DIR, JOURNAL_KEEP_DAYS, SUBAGENT_ACTIVE_SECONDS
from .outcome import DONE, FAILED, NO_QUOTA, TIMEOUT, UNKNOWN, VIOLATION
from .statefs import ensure_dir

FILE_PATTERN = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})\.jsonl")
MAX_JOURNAL_LINE_BYTES = 8192


def start_event(key, record, now):
    return {
        "ts": now,
        "event": "start",
        "id": key,
        "kind": record["kind"],
        "role": record["role"],
        "model": record["model"],
        "label": record["label"],
        "session": record["session"],
    }


def end_event(key, record, now, outcome):
    event = start_event(key, record, now) | {
        "event": "end",
        "duration": max(now - record["started_at"], 0),
    }
    for field in ("sid", "project"):
        if record.get(field):
            event[field] = record[field]
    if record["is_worker"]:
        event["outcome"] = outcome.kind
        if outcome.exit_code is not None:
            event["exit"] = outcome.exit_code
    elif (record.get("quiet_seconds") or 0) + max(
        0, now - record.get("observed_at", now)
    ) >= SUBAGENT_ACTIVE_SECONDS:
        event["outcome"] = UNKNOWN
    if record["usage"]:
        event["tokens"] = record["usage"]
    return event


def diff_agents(previous, current, now, outcome_for):
    """Start events for new agents and end events (with worker outcome) for vanished ones."""
    events = [start_event(key, rec, now) for key, rec in current.items() if key not in previous]
    for key, record in previous.items():
        if key not in current:
            events.append(end_event(key, record, now, outcome_for(record)))
    return events


def journal_path(state_dir, day):
    return os.path.join(state_dir, JOURNAL_DIR, f"{day.isoformat()}.jsonl")


def append_events(state_dir, events):
    """Each event lands in the file of its own local day."""
    by_day = {}
    for event in events:
        by_day.setdefault(datetime.fromtimestamp(event["ts"]).date(), []).append(event)
    for day, day_events in by_day.items():
        ensure_dir(os.path.join(state_dir, JOURNAL_DIR))
        text = "".join(
            json.dumps(e, separators=(",", ":"), ensure_ascii=False) + "\n" for e in day_events
        )
        with open(journal_path(state_dir, day), "a", encoding="utf-8") as handle:
            handle.write(text)


def file_day(name):
    match = FILE_PATTERN.fullmatch(name)
    if not match:
        return None
    try:
        return date(*map(int, match.groups()))
    except ValueError:
        return None


def prune_journal(state_dir, today, keep_days=JOURNAL_KEEP_DAYS):
    """Delete journal files older than `keep_days`; only exact YYYY-MM-DD.jsonl names qualify."""
    directory = os.path.join(state_dir, JOURNAL_DIR)
    try:
        names = os.listdir(directory)
    except OSError:
        return 0
    cutoff = today - timedelta(days=keep_days)
    removed = 0
    for name in names:
        day = file_day(name)
        if day is not None and day < cutoff:
            os.unlink(os.path.join(directory, name))
            removed += 1
    return removed


def read_events(state_dir, day):
    """(events, malformed line count) for one day; a missing file is simply an empty day."""
    events, malformed = [], 0
    try:
        with open(journal_path(state_dir, day), encoding="utf-8") as handle:
            for line in handle:
                try:
                    event = json.loads(line)
                except ValueError:
                    malformed += 1
                    continue
                if isinstance(event, dict) and event.get("event") in ("start", "end"):
                    events.append(event)
                else:
                    malformed += 1
    except FileNotFoundError:
        pass
    return events, malformed


@dataclass(frozen=True)
class TodaySummary:
    by_kind: dict
    finished: int
    failed: int
    timeouts: int
    no_quota: int
    unknown: int
    total_seconds: float
    longest_seconds: float
    tokens_out: int
    tokens_in: int
    tokens_total: int
    busiest_session: str
    busiest_count: int
    malformed: int
    interrupted: int = 0

    @property
    def ended(self):
        return (
            self.finished
            + self.failed
            + self.timeouts
            + self.no_quota
            + self.unknown
            + self.interrupted
        )

    @property
    def failures(self):
        return self.failed + self.timeouts


def tokens_of(event, key):
    tokens = event.get("tokens")
    value = tokens.get(key) if isinstance(tokens, dict) else 0
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def number_or_zero(value):
    return (
        value
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
        else 0
    )


def summarize(events, malformed=0):
    ends = [e for e in events if e.get("event") == "end"]
    outcomes = Counter(e.get("outcome", DONE) for e in ends)
    durations = [number_or_zero(e.get("duration")) for e in ends]
    sessions = Counter(str(e.get("session", "")) for e in ends if e.get("session"))
    busiest = sessions.most_common(1)[0] if sessions else ("", 0)
    return TodaySummary(
        by_kind=dict(Counter(str(e.get("kind", "?")) for e in ends)),
        finished=outcomes[DONE],
        interrupted=outcomes["interrupted"],
        failed=outcomes[FAILED] + outcomes[VIOLATION] + outcomes["rejected"],
        timeouts=outcomes[TIMEOUT],
        no_quota=outcomes[NO_QUOTA],
        unknown=outcomes[UNKNOWN] + outcomes["changes"],
        total_seconds=sum(durations),
        longest_seconds=max(durations, default=0),
        tokens_out=sum(tokens_of(e, "out") for e in ends),
        tokens_in=sum(tokens_of(e, "in") for e in ends),
        tokens_total=sum(tokens_of(e, "total") for e in ends),
        busiest_session=busiest[0],
        busiest_count=busiest[1],
        malformed=malformed,
    )
