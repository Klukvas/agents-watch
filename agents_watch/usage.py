"""Token usage records and their compact text."""

from dataclasses import dataclass, replace

from .i18n import tr
from .text import format_count


@dataclass(frozen=True)
class Usage:
    """`input_tokens` is fresh input + cache creation (cache reads excluded)."""

    output_tokens: int = 0
    input_tokens: int = 0
    is_partial: bool = False
    total_tokens: int = 0

    def __add__(self, other):
        return Usage(
            self.output_tokens + other.output_tokens,
            self.input_tokens + other.input_tokens,
            self.is_partial or other.is_partial,
            self.total_tokens + other.total_tokens,
        )

    def as_partial(self, is_partial):
        return replace(self, is_partial=is_partial)

    def to_dict(self):
        return {"out": self.output_tokens, "in": self.input_tokens, "total": self.total_tokens}


def sum_usage(items):
    total = None
    for item in items:
        if item is not None:
            total = item if total is None else total + item
    return total


def usage_parts(usage):
    """(primary text, dim secondary text); both '' when there is nothing to show."""
    if usage is None:
        return "", ""
    mark = "~" if usage.is_partial else ""
    if usage.total_tokens:
        return f"{mark}{tr('tok')} {format_count(usage.total_tokens)}", ""
    if not usage.output_tokens and not usage.input_tokens:
        return (f"{mark}{tr('out')} 0", "") if mark else ("", "")
    return (
        f"{mark}{tr('out')} {format_count(usage.output_tokens)}",
        f"{tr('in')} {format_count(usage.input_tokens)}",
    )


def usage_text(usage):
    primary, secondary = usage_parts(usage)
    return f"{primary}  {secondary}".strip()
