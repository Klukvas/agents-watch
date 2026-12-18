"""Worker quota blocks written by factory/scripts/run-worker.sh."""

import os
import re
from datetime import datetime

from .config import MAX_QUOTA_HORIZON_SECONDS, WORKER_KINDS

EPOCH_TEXT = re.compile(r"[0-9]{1,12}")
MAX_FILE_BYTES = 64


def parse_quota_until(text, now):
    """Epoch seconds the worker is blocked until, or None for junk, past or absurd values."""
    cleaned = text.strip()
    if not EPOCH_TEXT.fullmatch(cleaned):
        return None
    until = int(cleaned)
    if until <= now or until > now + MAX_QUOTA_HORIZON_SECONDS:
        return None
    return until


def read_quotas(limits_dir, now):
    """Map kind -> blocked-until epoch; only the files named after a worker kind count."""
    quotas = {}
    for kind in WORKER_KINDS:
        try:
            with open(os.path.join(limits_dir, kind), "rb") as handle:
                text = handle.read(MAX_FILE_BYTES).decode("ascii", errors="replace")
        except OSError:
            continue
        until = parse_quota_until(text, now)
        if until is not None:
            quotas[kind] = until
    return quotas


def active_quota_kinds(quotas, now):
    return sorted(kind for kind, until in quotas.items() if until > now)


def describe_quota(kind, until, now):
    moment = datetime.fromtimestamp(until)
    same_day = moment.date() == datetime.fromtimestamp(now).date()
    stamp = moment.strftime("%H:%M" if same_day else "%b %d %H:%M")
    return f"{kind}: no quota until {stamp}"
