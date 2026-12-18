"""Worker outcome from the first lines of its out-file (written by run-worker.sh)."""

import os
import re
import stat
from dataclasses import dataclass

from .config import OUTCOME_READ_BYTES

DONE, FAILED, TIMEOUT, NO_QUOTA, VIOLATION, UNKNOWN = (
    "done",
    "failed",
    "timeout",
    "no quota",
    "violation",
    "unknown",
)
NOTE_PREFIX = "NOTE:"
# Slack for clocks and file systems when judging whether an out-file predates the worker.
STALE_SLACK_SECONDS = 60

_NO_QUOTA = re.compile(r"(?:codex|cursor): no quota until ")
_TIMEOUT = re.compile(r"(?:codex|cursor) timed out after [0-9]+s")
_FAILED = re.compile(r"(?:codex|cursor) \([a-z]+\) failed with exit ([0-9]{1,3}):")


@dataclass(frozen=True)
class Outcome:
    kind: str
    exit_code: int | None = None


def verdict_info(text):
    report = text.partition("--- files touched")[0]
    m = re.search(
        r"(?im)^\s*[-#>*` ]*VERDICT[*` ]*:[ *`]*(approve[-_ ]with[-_ ]changes|reject|fail(?:ed)?|pass(?:ed)?|approve)\b",
        report,
    )
    value = m[1].lower().replace("_", "-").replace(" ", "-") if m else ""
    if re.search(r"(?im)^\s*[-*#>\d.) ]*\[(HIGH|CRITICAL)\]", report):
        return "rejected"
    if value in ("reject", "fail", "failed"):
        return "rejected"
    return "changes" if value == "approve-with-changes" else "done" if value else ""


def classify_outcome(head_text, role=""):
    """Classify from the first lines only; the report text itself is never kept."""
    lines = [line.strip() for line in head_text.splitlines() if line.strip()]
    if lines and lines[0].startswith(NOTE_PREFIX):
        lines = lines[1:]
    if not lines:
        return Outcome(UNKNOWN)
    first = lines[0]
    if _NO_QUOTA.match(first):
        return Outcome(NO_QUOTA)
    if _TIMEOUT.match(first):
        return Outcome(TIMEOUT)
    if first.startswith(("CHECK FAILED:", "RESTORE FAILED")):
        return Outcome(FAILED)
    if first.startswith("VIOLATION:"):
        return Outcome(VIOLATION)
    failed = _FAILED.match(first)
    if failed:
        return Outcome(FAILED, int(failed.group(1)))
    status = verdict_info(head_text)
    if not status and role in ("verify", "audit", "qa", "review", "live", "design", "ui-audit"):
        return Outcome(UNKNOWN)
    return Outcome(status or DONE)


def read_outcome(out_file, started_at, role=""):
    """Outcome of a worker that began at `started_at`; unknown if the file is absent, empty or older."""
    if not out_file or not os.path.isabs(out_file):
        return Outcome(UNKNOWN)
    try:
        with os.fdopen(
            os.open(out_file, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb"
        ) as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                return Outcome(UNKNOWN)
            if os.fstat(handle.fileno()).st_mtime < started_at - STALE_SLACK_SECONDS:
                return Outcome(UNKNOWN)
            head = handle.read(max(65536, OUTCOME_READ_BYTES))
    except OSError:
        return Outcome(UNKNOWN)
    return classify_outcome(head.decode("utf-8", errors="replace"), role)


def outcome_label(outcome):
    if outcome.kind == FAILED and outcome.exit_code is not None:
        return f"failed ({outcome.exit_code})"
    return outcome.kind
