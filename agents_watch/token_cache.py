"""Persistence of the token scan state (one JSON file in the state dir)."""

import os

from .config import TOKEN_CACHE_FILE, TOKEN_ENTRY_KEEP_SECONDS, TOKEN_SCAN_BUDGET_BYTES
from .statefs import read_json_file, write_json_atomic
from .tokens import file_tokens_from_dict, prune_cache, scan_many

CACHE_VERSION = 1


def load_cache(state_dir):
    data = read_json_file(os.path.join(state_dir, TOKEN_CACHE_FILE))
    files = (
        data.get("files")
        if isinstance(data, dict) and data.get("version") == CACHE_VERSION
        else None
    )
    if not isinstance(files, dict):
        return {}
    entries = ((path, file_tokens_from_dict(raw)) for path, raw in files.items())
    return {path: state for path, state in entries if state is not None and isinstance(path, str)}


def save_cache(state_dir, cache):
    files = {path: state.to_dict() for path, state in cache.items()}
    write_json_atomic(
        os.path.join(state_dir, TOKEN_CACHE_FILE), {"version": CACHE_VERSION, "files": files}
    )


def cache_differs(old, new):
    """Ignore seen_at drift so a caught-up run does not rewrite the file every 5 seconds."""

    def core(cache):
        return {p: {**s.to_dict(), "seen_at": 0} for p, s in cache.items()}

    return core(old) != core(new)


def scan_and_save(state_dir, paths, now, budget=TOKEN_SCAN_BUDGET_BYTES):
    """Recorder only: advance the scan within the byte budget; returns path -> Usage."""
    cache = load_cache(state_dir)
    updated, usage = scan_many(sorted(set(paths)), cache, budget, now)
    pruned = prune_cache(updated, set(paths), now, TOKEN_ENTRY_KEEP_SECONDS)
    if cache_differs(cache, pruned):
        save_cache(state_dir, pruned)
    return usage


def cached_usage(state_dir, paths):
    """Read-only views (no lock): whatever the recorder has scanned so far."""
    cache = load_cache(state_dir)
    return {p: cache[p].to_usage() for p in paths if p in cache}
