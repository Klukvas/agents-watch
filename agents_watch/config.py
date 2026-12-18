"""Thresholds, paths and environment-driven settings."""

import os
import re

DEFAULT_INTERVAL_SECONDS = 2.0
MIN_INTERVAL_SECONDS = 0.2
SPINNER_TICK_SECONDS = 0.25

CLAUDE_DIR = os.path.expanduser("~/.claude")
SESSIONS_DIR = os.path.join(CLAUDE_DIR, "sessions")
PROJECTS_DIR = os.path.join(CLAUDE_DIR, "projects")


def worker_skill(base):
    for name in ("morse", "factory"):
        folder = os.path.join(base, "skills", name)
        if os.path.isfile(os.path.join(folder, "scripts", "run-worker.sh")):
            return folder
    return None


SKILL_DIR = worker_skill(CLAUDE_DIR)
LIMITS_DIR = os.path.join(SKILL_DIR or os.path.join(CLAUDE_DIR, "skills", "factory"), ".limits")
CODEX_SESSIONS_DIR = os.path.expanduser("~/.codex/sessions")
# AGENTS_WATCH_STATE_DIR exists so a trial run can use a scratch directory.
STATE_DIR = os.environ.get("AGENTS_WATCH_STATE_DIR") or os.path.expanduser(
    "~/Library/Application Support/Agents Watch"
)

KINDS = ("claude", "codex", "cursor")
WORKER_KINDS = ("codex", "cursor")
IDLE_STATUS = "idle"

# Longer than the 10-minute quiet alert, otherwise a quiet subagent vanishes before it can fire.
SUBAGENT_ACTIVE_SECONDS = 3600
WORKER_CPU_ACTIVE_PERCENT = 1.0

ELAPSED_WARN_SECONDS = 20 * 60
ELAPSED_ALERT_SECONDS = 40 * 60

QUIET_SHOW_SECONDS = 60
QUIET_WARN_SECONDS = 3 * 60
QUIET_ALERT_SECONDS = 8 * 60

BAR_CELLS = 8
BAR_WARN_FRACTION = 0.7
BAR_ALERT_FRACTION = 0.9

TIMEOUT_ENV_VAR = "FACTORY_WORKER_TIMEOUT"
DEFAULT_WORKER_TIMEOUT_SECONDS = 2700
# A forged or typo'd limit file must not block a worker (or overflow datetime) forever.
MAX_QUOTA_HORIZON_SECONDS = 366 * 86400

# Alerts
ALERT_QUIET_SECONDS = 10 * 60
ALERT_TIMEOUT_FRACTION = 0.9
ALERTS_OFF_FLAG = "alerts-off"

# Limits
LIMIT_SHOW_FRACTION = 0.8
LIMIT_STALE_SECONDS = 3600
CODEX_ROLLOUT_CANDIDATES = 4
CODEX_TAIL_BYTES = 512 * 1024
CLAUDE_LIMITS_FILE = "claude-rate-limits.json"
MAX_LIMIT_FILE_BYTES = 64 * 1024

# Tokens
TOKEN_SCAN_BUDGET_BYTES = 25 * 1024 * 1024
TOKEN_ENTRY_KEEP_SECONDS = 24 * 3600
TOKEN_CACHE_FILE = "tokens.json"

# Needs-input markers
NEEDS_INPUT_DIR = "needs-input"
NEEDS_INPUT_MAX_AGE_SECONDS = 12 * 3600
NEEDS_INPUT_ANSWER_SLACK_SECONDS = 2

# Journal
JOURNAL_DIR = "journal"
JOURNAL_KEEP_DAYS = 30
OUTCOME_READ_BYTES = 2048

_POSITIVE_INT = re.compile(r"[0-9]{1,9}")


def worker_timeout_seconds(environ):
    """Worker kill timeout from the environment; anything but a positive int means the default."""
    raw = environ.get(TIMEOUT_ENV_VAR, "").strip()
    if _POSITIVE_INT.fullmatch(raw) and int(raw) > 0:
        return int(raw)
    return DEFAULT_WORKER_TIMEOUT_SECONDS
