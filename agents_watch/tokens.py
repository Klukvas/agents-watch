"""Incrementally account for input and output tokens."""

import json
import os
from dataclasses import dataclass, replace

from .usage import Usage

USAGE_MARKER = b'"usage"'
USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)
READ_BLOCK_BYTES = 4 * 1024 * 1024
# A transcript line longer than this is skipped rather than buffered whole.
MAX_LINE_BYTES = 16 * 1024 * 1024
FINISH_LINE_BLOCK_BYTES = 64 * 1024
ZERO = (0, 0, 0, 0)


@dataclass(frozen=True)
class FileTokens:
    """Scan state of one transcript; `totals` excludes the still-open last message."""

    inode: int = 0
    size: int = 0
    offset: int = 0
    totals: tuple = ZERO
    last_id: str = ""
    last_usage: tuple = ZERO
    seen_at: float = 0.0

    def counters(self):
        return tuple(a + b for a, b in zip(self.totals, self.last_usage))

    def to_usage(self):
        fresh_input, output, _cache_read, cache_creation = self.counters()
        return Usage(output, fresh_input + cache_creation, self.offset < self.size)

    def to_dict(self):
        return {
            "inode": self.inode,
            "size": self.size,
            "offset": self.offset,
            "totals": list(self.totals),
            "last_id": self.last_id,
            "last_usage": list(self.last_usage),
            "seen_at": self.seen_at,
        }


def counter_tuple(raw):
    if (
        isinstance(raw, list)
        and len(raw) == 4
        and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in raw)
    ):
        return tuple(raw)
    return None


def file_tokens_from_dict(data):
    """Rebuild a cached entry; anything malformed means 'scan again from the start'."""
    if not isinstance(data, dict):
        return None
    totals, last = counter_tuple(data.get("totals")), counter_tuple(data.get("last_usage"))
    numbers = [data.get(k) for k in ("inode", "size", "offset", "seen_at")]
    if totals is None or last is None or not isinstance(data.get("last_id"), str):
        return None
    if not all(isinstance(n, (int, float)) and not isinstance(n, bool) and n >= 0 for n in numbers):
        return None
    return FileTokens(
        int(numbers[0]),
        int(numbers[1]),
        int(numbers[2]),
        totals,
        data["last_id"],
        last,
        float(numbers[3]),
    )


def message_usage(line):
    """(message id, 4 counters) for an assistant line with usage, else None."""
    if USAGE_MARKER not in line:
        return None
    try:
        record = json.loads(line)
    except ValueError:
        return None
    message = record.get("message") if isinstance(record, dict) else None
    if record.get("type") != "assistant" or not isinstance(message, dict):
        return None
    usage, message_id = message.get("usage"), message.get("id")
    if not isinstance(usage, dict) or not isinstance(message_id, str) or not message_id:
        return None
    counters = tuple(
        usage[k]
        if isinstance(usage.get(k), int) and not isinstance(usage.get(k), bool) and usage[k] >= 0
        else 0
        for k in USAGE_KEYS
    )
    return message_id, counters


def add_line(state, line):
    found = message_usage(line)
    if found is None:
        return state
    message_id, counters = found
    if message_id == state.last_id:
        return replace(state, last_usage=counters)
    return replace(state, totals=state.counters(), last_id=message_id, last_usage=counters)


def consume_lines(state, chunk):
    """Fold complete lines of `chunk` into `state`; returns (state, bytes consumed)."""
    end = chunk.rfind(b"\n") + 1
    for line in chunk[:end].split(b"\n"):
        if line:
            state = add_line(state, line)
    return state, end


def fresh_state(stat, now):
    return FileTokens(inode=stat.st_ino, seen_at=now)


def reusable_state(cached, stat, now):
    """Keep the cache only for the same file that has not shrunk."""
    if cached is None or cached.inode != stat.st_ino or stat.st_size < cached.offset:
        return fresh_state(stat, now)
    return cached


def read_lines_chunk(handle, offset, size, budget):
    """Bytes from `offset` ending on a newline, at most `budget` (more only to finish one line)."""
    handle.seek(offset)
    chunk = handle.read(min(budget, size - offset))
    original_had_newline = b"\n" in chunk
    while b"\n" not in chunk and offset + len(chunk) < size and len(chunk) < MAX_LINE_BYTES:
        chunk += handle.read(min(FINISH_LINE_BLOCK_BYTES, size - offset - len(chunk)))
    end = chunk.find(b"\n") + 1
    return chunk[:end] if end and end < len(chunk) and not original_had_newline else chunk


def scan_file(path, cached, budget, now):
    """(new state, bytes read) for one transcript, or None when it cannot be statted."""
    try:
        stat = os.stat(path)
    except OSError:
        return None
    state = reusable_state(cached, stat, now)
    used = 0
    try:
        with open(path, "rb") as handle:
            while used < budget and state.offset < stat.st_size:
                chunk = read_lines_chunk(
                    handle, state.offset, stat.st_size, min(READ_BLOCK_BYTES, budget - used)
                )
                state, consumed = consume_lines(state, chunk)
                if consumed == 0:
                    consumed = skip_unterminated(chunk, state, stat.st_size)
                if consumed == 0:
                    break
                state = replace(state, offset=state.offset + consumed)
                used += consumed
    except OSError:
        return replace(state, size=stat.st_size, seen_at=now), used
    return replace(state, size=stat.st_size, seen_at=now), used


def skip_unterminated(chunk, state, file_size):
    """A last line still being written is left for the next run; an oversized one is skipped."""
    is_tail = state.offset + len(chunk) >= file_size
    return 0 if is_tail or len(chunk) < MAX_LINE_BYTES else len(chunk)


def scan_many(paths, cache, budget, now):
    """Scan the smallest backlogs first so most rows finish early. Returns (new cache, usage map)."""
    order = sorted(paths, key=lambda p: backlog(p, cache.get(p)))
    updated = dict(cache)
    for path in order:
        result = scan_file(path, cache.get(path), max(budget, 0), now)
        if result is None:
            continue
        state, used = result
        updated[path] = state
        budget -= used
    return updated, {p: updated[p].to_usage() for p in paths if p in updated}


def backlog(path, cached):
    try:
        size = os.stat(path).st_size
    except OSError:
        return 0
    return size - (cached.offset if cached else 0)


def prune_cache(cache, wanted, now, keep_seconds):
    """Entries for files not shown right now survive a day, so a returning session isn't rescanned."""
    return {
        path: state
        for path, state in cache.items()
        if path in wanted or now - state.seen_at < keep_seconds
    }
