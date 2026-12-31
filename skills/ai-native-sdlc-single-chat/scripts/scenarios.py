"""Compare an explicitly supplied scenario plan with one batch of results."""

import hashlib
import re
import stat
from pathlib import Path

from check_evidence import decode_json


_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_SHA256 = re.compile(r"[0-9a-fA-F]{64}")
_PATH_LABELS = ("entry", "state", "event", "action", "expect")
_DEVICE_GROUP = ("device", "installed")
_IDENTITY_GROUP = ("setup", "login", "subject")
_MATCH_FIELDS = (*_PATH_LABELS, *_DEVICE_GROUP, *_IDENTITY_GROUP)
_REQUIRED_LABELS = {"id", *_PATH_LABELS}
_OPTIONAL_LABELS = {*_DEVICE_GROUP, *_IDENTITY_GROUP}
_STATUSES = ("PASS", "FAIL", "BLOCKED", "NOT_RUN")


def _read_json(path, argument):
    try:
        entry = path.lstat()
        attributes = getattr(entry, "st_file_attributes", 0)
        if not stat.S_ISREG(entry.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("expected a regular file")
        data = path.read_bytes()
        return data, decode_json(data.decode("utf-8-sig"))
    except OSError as exc:
        raise OSError(f"{argument}: {exc}") from exc
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{argument} {path}: {exc}") from exc


def _fields(value, location, required, optional=()):
    if not isinstance(value, dict):
        raise ValueError(f"{location} must be an object")
    missing = required - value.keys()
    if missing:
        raise ValueError(f"{location} missing fields: {', '.join(sorted(missing))}")
    unknown = value.keys() - required.union(optional)
    if unknown:
        names = ", ".join(repr(name) for name in sorted(unknown))
        raise ValueError(f"{location} unknown fields: {names}")


def _digest(value, location):
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ValueError(f"{location} must be 64 hexadecimal characters")
    return value.lower()


def _labels(row, location):
    for group in (_DEVICE_GROUP, _IDENTITY_GROUP):
        count = sum(field in row for field in group)
        if 0 < count < len(group):
            raise ValueError(f"{location} needs all or none of {', '.join(group)}")

    labels = {}
    for field in ("id", *_MATCH_FIELDS):
        if field not in row:
            continue
        value = row[field]
        if field == "installed":
            labels[field] = _digest(value, f"{location}.{field}")
        elif isinstance(value, str) and _LABEL.fullmatch(value):
            labels[field] = value
        else:
            raise ValueError(f"{location}.{field} must be an ID matching {_LABEL.pattern}")
    return labels


def _planned_paths(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("--plan paths must be a nonempty array")
    paths = {}
    combinations = {}
    for index, row in enumerate(rows):
        location = f"--plan paths[{index}]"
        _fields(row, location, _REQUIRED_LABELS, _OPTIONAL_LABELS)
        labels = _labels(row, location)
        path_id = labels["id"]
        if path_id in paths:
            raise ValueError(f"{location}.id duplicate ID {path_id!r}")
        combination = tuple(labels.get(field) for field in _MATCH_FIELDS)
        if combination in combinations:
            raise ValueError(f"{location} duplicates the combination for {combinations[combination]!r}")
        paths[path_id] = labels
        combinations[combination] = path_id
    return paths


def _actual_results(actual, candidate, plan_sha256, paths):
    _fields(actual, "--actual", {"candidate", "plan_sha256", "results"})
    if _digest(actual["candidate"], "--actual candidate") != candidate:
        raise ValueError("--actual candidate differs from --plan candidate")
    if _digest(actual["plan_sha256"], "--actual plan_sha256") != plan_sha256:
        raise ValueError("--actual plan_sha256 differs from the SHA-256 of the raw --plan bytes")
    rows = actual["results"]
    if not isinstance(rows, list):
        raise ValueError("--actual results must be an array")

    results = {}
    for index, row in enumerate(rows):
        location = f"--actual results[{index}]"
        _fields(row, location, _REQUIRED_LABELS | {"status"}, _OPTIONAL_LABELS | {"evidence_sha256"})
        labels = _labels(row, location)
        path_id = labels["id"]
        if path_id not in paths:
            raise ValueError(f"{location}.id {path_id!r} is not in --plan")
        if path_id in results:
            raise ValueError(f"{location}.id duplicate ID {path_id!r}")
        for field in _MATCH_FIELDS:
            if labels.get(field) != paths[path_id].get(field):
                raise ValueError(f"{location}.{field} differs from --plan for {path_id!r}")

        status = row["status"]
        if status not in _STATUSES:
            raise ValueError(f"{location}.status must be one of {', '.join(_STATUSES)}")
        evidence = None
        if "evidence_sha256" in row or status in ("PASS", "FAIL"):
            evidence = _digest(row.get("evidence_sha256"), f"{location}.evidence_sha256")
        results[path_id] = {"id": path_id, "status": status, "evidence_sha256": evidence}
    return results


def check(plan: Path, actual: Path | None = None) -> tuple[dict, int]:
    """Return a complete report and exit code, or raise on invalid input."""
    data, planned = _read_json(plan, "--plan")
    plan_sha256 = hashlib.sha256(data).hexdigest()
    _fields(planned, "--plan", {"candidate", "paths"})
    candidate = _digest(planned["candidate"], "--plan candidate")
    paths = _planned_paths(planned["paths"])

    results = {}
    if actual is not None:
        _, observed = _read_json(actual, "--actual")
        results = _actual_results(observed, candidate, plan_sha256, paths)
    checks = [results.get(path_id, {"id": path_id, "status": "MISSING", "evidence_sha256": None})
              for path_id in paths]
    report = {"candidate": candidate, "plan_sha256": plan_sha256, "checks": checks}
    return report, int(any(row["status"] != "PASS" for row in checks))
