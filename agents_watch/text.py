"""Helpers for untrusted free text and duration formatting."""

import re

CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600


def clean_text(value):
    """Free text from files and ps is untrusted: drop control characters, collapse whitespace."""
    return " ".join(CONTROL_CHARS.sub(" ", str(value)).split())


def text_field(data, key, default=""):
    value = data.get(key)
    return clean_text(value) if isinstance(value, str) and value else default


def format_elapsed(seconds):
    hours, rest = divmod(max(int(seconds), 0), SECONDS_PER_HOUR)
    minutes, secs = divmod(rest, SECONDS_PER_MINUTE)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def format_short_duration(seconds):
    """45s, 12m, 1h05m: for notifications and the quiet column."""
    seconds = max(int(seconds), 0)
    if seconds < SECONDS_PER_MINUTE:
        return f"{seconds}s"
    if seconds < SECONDS_PER_HOUR:
        return f"{seconds // SECONDS_PER_MINUTE}m"
    hours, rest = divmod(seconds, SECONDS_PER_HOUR)
    return f"{hours}h{rest // SECONDS_PER_MINUTE:02d}m"


def format_count(value):
    """Token counts: 842, 45k, 1.2M."""
    value = max(int(value), 0)
    if value < 1000:
        return str(value)
    if value < 100_000:
        return f"{value / 1000:.1f}k".replace(".0k", "k")
    if value < 1_000_000:
        return f"{value // 1000}k"
    return f"{value / 1_000_000:.1f}M".replace(".0M", "M")
