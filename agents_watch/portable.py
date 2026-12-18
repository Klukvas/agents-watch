import json
import os
import sys
from pathlib import Path

from .collect import collect_snapshot
from .config import KINDS, STATE_DIR
from .dashboard import panel
from .recorder import record
from .statefs import recorder_lock

home = Path.home()
source = home / ".local" / "state" / "agents-watch"
private = Path(STATE_DIR)


def available():
    found = set()
    hints = {
        "claude": (".claude/sessions", ".claude/projects", ".claude/local/claude"),
        "codex": (".codex/sessions", ".codex/threads"),
        "cursor": (".cursor/cli-config.json", ".local/share/cursor-agent"),
    }
    for provider, paths in hints.items():
        binary = "cursor-agent" if provider == "cursor" else provider
        if any((home / p).exists() for p in paths) or any(
            os.access(folder / binary, os.X_OK)
            for folder in (
                home / ".local/bin",
                Path("/opt/homebrew/bin"),
                Path("/usr/local/bin"),
                home / ".npm-global/bin",
            )
        ):
            found.add(provider)
    if any((home / ".codex").glob("state_*.sqlite")) or any(
        (folder / "Codex.app").exists() for folder in [home / "Applications", Path("/Applications")]
    ):
        found.add("codex")
    return found


def main(args):
    enabled = tuple(k for k in KINDS if k not in args)
    installed = (home / ".claude/skills/factory/scripts/run-worker.sh").is_file() or (
        source / "factory"
    ).is_dir()
    has_factory = "factory-off" not in args and (installed or "factory-on" in args)
    with recorder_lock(private) as locked:
        snapshot = collect_snapshot(
            is_recorder=locked, enabled=enabled, source=source, factory=has_factory
        )
        if locked:
            record(snapshot, private, enabled)
    data = panel(snapshot, enabled)
    found = available()
    found.update(k for k, n in snapshot.tree.counts.items() if n)
    if any(g.session_id for g in snapshot.tree.groups):
        found.add("claude")
    found.update(r["provider"].lower() for r in data["history"])
    found.update(k for k in snapshot.quotas)
    found.update(k for k in KINDS if getattr(snapshot.limits, k, None))
    data["limits"] = [
        r
        for r in data["limits"]
        if r["name"].lower() in enabled
        and (r["percent"] is not None or r["detail"].startswith(("нет квоты", "окно обновилось")))
    ]
    data["available"] = sorted(found.intersection(KINDS))
    data["counts"] = {k: snapshot.tree.counts.get(k, 0) for k in enabled if k in found}
    data["hasFactory"] = has_factory
    data["factoryInstalled"] = installed
    data["factory"]["logging"] = not (source / "factory-off").exists()
    if not has_factory:
        data["factory"]["changes"] = []
        data["factory"]["tree"] = []
    print(json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main(sys.argv[1:])
