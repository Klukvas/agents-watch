"""Plain immutable records shared across the package."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ProcessRow:
    pid: int
    ppid: int
    etime: str
    cpu: float
    command: str


@dataclass(frozen=True)
class Worker:
    """Group sessions and their workers."""

    key: int
    pid: int
    kind: str
    role: str
    repo: str
    model: str
    effort: str
    elapsed_seconds: int
    state: str
    is_cpu_active: bool
    out_file: str = ""


@dataclass(frozen=True)
class Session:
    pid: int
    session_id: str
    name: str
    cwd: str
    status: str
    status_since: float = 0
    host_id: str = ""


@dataclass(frozen=True)
class Subagent:
    session_id: str
    agent_id: str
    parent_id: str
    role: str
    label: str
    model: str
    effort: str
    started_at: float
    modified_at: float
    transcript: str = ""


@dataclass(frozen=True)
class Node:
    """One row of the tree; `children` holds nested subagents."""

    node_id: str
    kind: str
    role: str
    model: str
    label: str
    elapsed_seconds: float
    state: str
    is_active: bool
    quiet_seconds: float | None = None
    has_idle_cpu: bool = False
    timeout_fraction: float | None = None
    children: tuple = ()
    pid: int = 0
    out_file: str = ""
    log_path: str = ""
    usage: object = None


@dataclass(frozen=True)
class Group:
    key: str
    title: str
    location: str
    is_idle: bool
    children: tuple
    session_id: str = ""
    needs_input: str = ""
    usage: object = None
    needs_at: float = 0.0
    since: float = 0


@dataclass(frozen=True)
class Tree:
    groups: tuple
    total: int
    idle_sessions: int
    counts: dict
    needing: int = 0


@dataclass(frozen=True)
class Snapshot:
    tree: Tree
    quotas: dict
    now: float
    limits: object = None
    alerts_on: bool = True
    dead_markers: tuple = ()
    desktop_events: tuple = ()
    warning: str = ""
    progress: tuple = ()
    parents: dict = field(default_factory=dict)
    stream: tuple = ()
    meters: tuple = ()
    logging: bool = True


@dataclass(frozen=True)
class Extras:
    """Optional facts joined onto the tree: usage by node id / session id, needs-input marker by
    session id (a needs_input.Marker), live-log path by worker key."""

    usage: dict = field(default_factory=dict)
    needs: dict = field(default_factory=dict)
    log_paths: dict = field(default_factory=dict)
