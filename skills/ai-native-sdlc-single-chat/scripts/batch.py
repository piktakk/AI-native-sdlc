"""Verify one explicit batch against its plan and original execution records."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from receipt_files import checked_root, verify_reference
from scenarios import _digest, _fields, _LABEL, _read_json


_IDENTITY = {"id", "candidate", "plan_sha256", "status"}
_PATH = {"entry", "assertion"}


def _label(value, location):
    if not isinstance(value, str) or not _LABEL.fullmatch(value):
        raise ValueError(f"{location} must match {_LABEL.pattern}")
    return value


def _failure_code(code):
    return type(code) is int and code != 0


def _plan(path):
    data, plan = _read_json(path, "--plan")
    _fields(plan, "--plan", {"batch", "candidate", "purpose", "checks"})
    _label(plan["batch"], "batch")
    plan["candidate"] = _digest(plan["candidate"], "candidate")
    purpose = plan["purpose"]
    if purpose not in ("acceptance", "calibration"):
        raise ValueError("purpose must be acceptance or calibration")
    if not isinstance(plan["checks"], list) or not plan["checks"]:
        raise ValueError("checks must be a nonempty array")

    checks = {}
    negative = 0
    for index, item in enumerate(plan.pop("checks")):
        where = f"checks[{index}]"
        _fields(item, where, {"id"} | _PATH, {"error", "exit_code"})
        for key in ("id", "entry", "assertion"):
            _label(item[key], f"{where}.{key}")
        if item["id"] in checks:
            raise ValueError(f"{where} duplicate check ID")
        if "error" in item or "exit_code" in item:
            if purpose != "calibration" or not _failure_code(item.get("exit_code")):
                raise ValueError(f"{where} only calibration may expect a nonzero exit_code")
            _label(item.get("error"), f"{where}.error")
            negative += 1
        checks[item["id"]] = item
    if purpose == "calibration" and not 0 < negative < len(checks):
        raise ValueError("calibration requires both positive and negative checks")
    return {**plan, "plan_sha256": hashlib.sha256(data).hexdigest()}, checks


def _check_outcome(record):
    status, code, error = record["status"], record["exit_code"], record["error"]
    if status == "PASS":
        valid = type(code) is int and code == 0 and error is None
    elif status == "FAIL":
        _label(error, "FAIL error")
        valid = _failure_code(code)
    elif status in ("BLOCKED", "INTERRUPTED", "NOT_RUN"):
        valid = error is None and (code is None or (status != "NOT_RUN" and _failure_code(code)))
    else:
        raise ValueError("unknown status")
    if not valid:
        raise ValueError(f"{status} conflicts with exit_code or error")
    detail = record["detail"]
    if not isinstance(detail, str) or not detail.strip():
        raise ValueError("expected nonempty detail")
    detail.encode("utf-8")


def _result(path, root, header, checks):
    data, receipt = _read_json(path, "receipt")
    _fields(receipt, "receipt", _IDENTITY | {"reference", "reference_sha256"})
    name = _label(receipt["id"], "receipt.id")
    if name not in checks:
        raise ValueError(f"unplanned check {name}")
    for key in ("candidate", "plan_sha256"):
        if _digest(receipt[key], key) != header[key]:
            raise ValueError(f"receipt {key} mismatch")

    original_sha = verify_reference(root, receipt)
    raw, record = _read_json(root / receipt["reference"], "original")
    if hashlib.sha256(raw).hexdigest() != original_sha:
        raise ValueError("original changed during verification")
    _fields(record, "original", _IDENTITY | _PATH | {"exit_code", "error", "detail"})
    item = checks[name]
    for key in ("candidate", "plan_sha256"):
        if _digest(record[key], key) != header[key]:
            raise ValueError(f"original {key} mismatch")
    for key in ("id", "status"):
        if record[key] != receipt[key]:
            raise ValueError(f"original {key} differs from receipt")
    for key in ("entry", "assertion"):
        if record[key] != item[key]:
            raise ValueError(f"original {key} differs from plan")
    _check_outcome(record)

    status = record["status"]
    if "error" in item:
        matched = (status == "FAIL" and record["error"] == item["error"]
                   and record["exit_code"] == item["exit_code"])
        outcome = "COUNTEREXAMPLE" if matched else "GAP"
    elif status != "PASS":
        outcome = "GAP"
    else:
        outcome = "CONTROL" if header["purpose"] == "calibration" else "PASS"
    return {"id": name, "status": status, "outcome": outcome,
            "error": record["error"], "exit_code": record["exit_code"],
            "reference": receipt["reference"], "reference_sha256": original_sha,
            "receipt_sha256": hashlib.sha256(data).hexdigest()}


def check(plan, root, receipts):
    header, checks = _plan(plan)
    root = checked_root(root)
    results = {}
    for path in receipts:
        try:
            result = _result(path, root, header, checks)
            name = result["id"]
            if name in results:
                raise ValueError(f"duplicate result for {name}")
            results[name] = result
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc

    rows = [results.get(name, {"id": name, "status": "MISSING", "outcome": "GAP"})
            for name in checks]
    gaps = [row["id"] for row in rows if row["outcome"] == "GAP"]
    return {**header, "checks": rows, "gaps": gaps}, int(bool(gaps))


def _path(value):
    if not value.strip():
        raise argparse.ArgumentTypeError("expected a nonempty path")
    return Path(value)


def main(argv):
    parser = argparse.ArgumentParser(prog="sdlc.py batch", description=__doc__, allow_abbrev=False)
    parser.add_argument("--plan", type=_path, required=True, action="append", metavar="FILE")
    parser.add_argument("--evidence-root", type=_path, required=True, action="append", metavar="DIR")
    parser.add_argument("receipts", type=_path, nargs="*")
    try:
        args = parser.parse_args(argv)
        if len(args.plan) != 1 or len(args.evidence_root) != 1:
            parser.error("supply exactly one --plan and one --evidence-root")
    except SystemExit as exc:
        return exc.code
    try:
        report, code = check(args.plan[0], args.evidence_root[0], args.receipts)
    except (ValueError, OSError, RuntimeError, OverflowError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code
