"""Plain-dict records of what is running now, so consecutive runs can be diffed."""

from .text import clean_text
from .tree import iter_nodes

MAX_RECORD_LABEL_CHARS = 80
WORKER_PREFIX = "worker:"
SUBAGENT_PREFIX = "sub:"


def usage_record(usage):
    return usage.to_dict() if usage is not None else None


def agent_record(node, group_title, now):
    return {
        "kind": node.kind,
        "role": clean_text(node.role),
        "model": clean_text(node.model),
        "label": clean_text(node.label)[:MAX_RECORD_LABEL_CHARS],
        "session": clean_text(group_title)[:MAX_RECORD_LABEL_CHARS],
        "started_at": now - node.elapsed_seconds,
        "observed_at": now,
        "quiet_seconds": node.quiet_seconds,
        "timeout_fraction": node.timeout_fraction,
        "out_file": node.out_file,
        "usage": usage_record(node.usage),
        "is_worker": node.node_id.startswith(WORKER_PREFIX),
    }


def session_record(group):
    return {
        "title": clean_text(group.title)[:MAX_RECORD_LABEL_CHARS],
        "is_idle": group.is_idle,
        "has_children": bool(group.children),
    }


def agent_records(tree, now):
    return {
        node.node_id: agent_record(node, group.title, now)
        | {"sid": group.session_id, "project": group.location}
        for group in tree.groups
        for node in iter_nodes(group.children)
        if not node.node_id.startswith("desktop:")
    }


def session_records(tree):
    return {group.key: session_record(group) for group in tree.groups if group.session_id}


def is_worker_id(node_id):
    return node_id.startswith(WORKER_PREFIX)


def is_subagent_id(node_id):
    return node_id.startswith(SUBAGENT_PREFIX)
