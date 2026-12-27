"""Emit one checkpoint record from existing digests. No file operations."""
import json
import re
import sys
from datetime import datetime, timezone


def record(task, assignment, state, *entries):
    def valid(label):
        return re.fullmatch(r"[A-Za-z0-9_-]{1,80}", label)

    if not valid(task) or not valid(assignment):
        raise ValueError("invalid identifier")
    if state not in ("started", "implemented", "tested", "review", "blocked"):
        raise ValueError("invalid state")
    evidence = {}
    for entry in entries:
        key, _, value = entry.partition("=")
        if not valid(key) or key in evidence or not re.fullmatch(r"[0-9a-fA-F]{64}", value):
            raise ValueError("expected unique label=SHA256")
        evidence[key] = value.lower()
    return json.dumps(dict(task=task, assignment=assignment, state=state,
                           utc=datetime.now(timezone.utc).isoformat(), evidence=evidence))


if __name__ == "__main__":
    print(record(*sys.argv[1:]))
