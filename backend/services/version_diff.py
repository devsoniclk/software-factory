"""Field-level diffs between two document versions.

Kept free of web and database imports so it can be tested on its own.
"""
import difflib
from typing import Any, Optional


def _as_lines(value: Any) -> Optional[list[str]]:
    """The lines a field is compared by, or None when it has no line form.

    Strings are split on line breaks. A list of strings, such as a
    requirement's acceptance criteria, is compared item by item.
    """
    if value is None:
        return []
    if isinstance(value, str):
        return value.splitlines()
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    return None


def line_diff(before: list[str], after: list[str]) -> list[dict]:
    """Changed lines with up to three unchanged lines of context around each change."""
    lines: list[dict] = []
    diff = difflib.unified_diff(before, after, lineterm="", n=3)
    for position, line in enumerate(diff):
        # The first two lines are the ---/+++ file headers. Matching them by
        # position, not prefix, keeps a removed "-- note" or an added "++x".
        if position < 2 or line.startswith("@@"):
            continue
        marker, text = line[:1], line[1:]
        if marker == "+":
            lines.append({"type": "added", "text": text})
        elif marker == "-":
            lines.append({"type": "removed", "text": text})
        else:
            lines.append({"type": "unchanged", "text": text})
    return lines


def field_diff(content1: Any, content2: Any) -> list[dict]:
    """Compare two snapshots field by field."""
    content1 = content1 if isinstance(content1, dict) else {}
    content2 = content2 if isinstance(content2, dict) else {}
    fields = []
    for key in sorted(set(content1) | set(content2)):
        before = content1.get(key)
        after = content2.get(key)
        entry = {"field": key, "before": before, "after": after, "changed": before != after}
        before_lines = _as_lines(before)
        after_lines = _as_lines(after)
        if before_lines is not None and after_lines is not None and (before is not None or after is not None):
            entry["lines_diff"] = line_diff(before_lines, after_lines)
        fields.append(entry)
    return fields
