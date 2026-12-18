"""The state directory: private on-demand creation, atomic JSON writes, the recorder lock."""

import contextlib
import fcntl
import json
import os
import tempfile

DIR_MODE = 0o700
LOCK_FILE = "recorder.lock"


def ensure_dir(path):
    os.makedirs(path, mode=DIR_MODE, exist_ok=True)
    return path


def write_json_atomic(path, data):
    """Temp file in the same directory, then rename: readers never see a half-written file."""
    ensure_dir(os.path.dirname(path))
    handle, temp_path = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(data, stream, separators=(",", ":"))
        os.replace(temp_path, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp_path)
        raise


def read_json_file(path, max_bytes=None):
    """Parsed JSON, or None when the file is missing, unreadable or malformed."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read(max_bytes) if max_bytes else handle.read()
        return json.loads(raw)
    except (OSError, ValueError):
        return None


@contextlib.contextmanager
def recorder_lock(state_dir):
    """Yields True when this process may record; False when another one already does."""
    ensure_dir(state_dir)
    with open(os.path.join(state_dir, LOCK_FILE), "a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def flag_is_set(state_dir, name):
    return os.path.exists(os.path.join(state_dir, name))


def set_flag(state_dir, name, is_set):
    path = os.path.join(ensure_dir(state_dir), name)
    if is_set:
        with open(path, "a"):
            pass
    else:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
