"""Shared fixtures: ps output samples and small builders for trees."""

from agents_watch.claude_state import build_subagent, parse_session_record
from agents_watch.models import Snapshot
from agents_watch.procs import classify_workers, live_claude_pids, parse_ps
from agents_watch.tree import build_tree

NOW = 1_800_000_000.0
CLAUDE = "/Users/a/Library/Application Support/Claude/claude-code/1/claude.app/Contents/MacOS/claude --args-from-env"
WRAPPER = "/bin/bash /Users/a/.claude/skills/factory/scripts/run-worker.sh"

PS_SAMPLE = "\n".join(
    [
        f"100 1 05:00 0.0 {WRAPPER} codex dev /Users/a/Desktop/Projects/app /tmp/b.md /tmp/o.md high",
        '101 100 04:59 0.0 perl -e alarm shift; exec @ARGV or die "exec: $!" 2700 codex exec -C /Users/a/Desktop/Projects/app -s workspace-write -m gpt-5-codex -c model_reasoning_effort="high" -o /tmp/l.txt ROLE: dev.',
        '102 101 04:59 0.3 /opt/homebrew/bin/codex exec -C /Users/a/Desktop/Projects/app -s workspace-write -m gpt-5-codex -c model_reasoning_effort="high" -o /tmp/l.txt ROLE: dev.',
        "103 102 04:00 7.5 /usr/bin/cargo build",
        "200 1 01:10 0.2 /bin/bash /Users/a/.local/bin/cursor-agent -p --output-format text --model composer-2 --workspace /Users/a/Desktop/Projects/web --force ROLE: qa.",
        "201 200 01:09 0.4 /Users/a/.local/share/cursor-agent/versions/1/node --use-system-ca /Users/a/.local/share/cursor-agent/versions/1/index.js -p --model composer-2 --workspace /Users/a/Desktop/Projects/web --force ROLE: qa.",
        f"300 1 00:09 0.0 {WRAPPER} cursor audit /Users/a/Desktop/Projects/api /tmp/b2.md /tmp/o2.md medium",
        "401 1 07:00 0.0 /Applications/ChatGPT.app/Contents/Resources/codex exec -C /x",
        f"502 1 02:00 1.0 {CLAUDE}",
    ]
)

TREE_PS_SAMPLE = "\n".join(
    [
        f"700 1 09:00 0.0 {CLAUDE}",
        f"701 700 03:00 0.0 {WRAPPER} codex dev /Users/a/Desktop/Projects/app /tmp/b.md /tmp/o.md high",
        '702 701 03:00 12.0 /opt/homebrew/bin/codex exec -C /Users/a/Desktop/Projects/app -m gpt-5-codex -c model_reasoning_effort="high" -o /tmp/l.txt x',
        f"710 1 08:00 0.0 {CLAUDE}",
        '800 1 00:40 0.0 /opt/homebrew/bin/codex exec -C /Users/a/Desktop/Projects/lonely -m gpt-5-codex -c model_reasoning_effort="medium" -o /tmp/l.txt x',
    ]
)


def session(pid, session_id, name, status="busy", cwd="/p/proj"):
    return parse_session_record(
        {"pid": pid, "sessionId": session_id, "name": name, "cwd": cwd, "status": status}
    )


def subagent(
    agent_id,
    parent="",
    session_id="sid-a",
    started_ago=300,
    quiet=10,
    label="work",
    role="general-purpose",
    model="sonnet",
    effort="",
):
    meta = {
        "agentType": role,
        "description": label,
        "model": model,
        "effort": effort,
        "parentAgentId": parent,
    }
    return build_subagent(session_id, agent_id, meta, NOW - started_ago, NOW - quiet)


def tree_from_ps(
    text=TREE_PS_SAMPLE,
    sessions=None,
    subagents=(),
    idle_for=None,
    now=NOW,
    timeout=2700,
    extras=None,
):
    rows = parse_ps(text)
    live = (
        sessions
        if sessions is not None
        else [session(700, "sid-a", "Busy one"), session(710, "sid-b", "Idle one", "idle")]
    )
    live = [s for s in live if s.pid in live_claude_pids(rows)]
    return build_tree(
        rows, live, list(subagents), classify_workers(rows), now, idle_for, timeout, extras
    )


def snapshot_of(tree, quotas=None, now=NOW):
    return Snapshot(tree, quotas or {}, now)
