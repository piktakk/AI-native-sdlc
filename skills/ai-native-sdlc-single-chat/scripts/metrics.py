"""Summarize one explicitly supplied SDLC task or slice per JSONL line."""

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
from check_evidence import InputError, configure_utf8_output, decode_json, is_text

GROUP_FIELDS = ("kind", "risk", "environment", "workflow", "mode", "preset")
TIME_FIELDS = ("first_usable_s", "elapsed_s", "waiting_s")
COUNT_FIELDS = ("assignments", "reworks", "checks_run", "checks_reused", "missed_issues")
REVIEW_RESULTS = ("pass", "changes", "blocked")
QUANTITY_FIELDS = ("usage", "cost")


def finite_float(token):
    value = float(token)
    if not math.isfinite(value):
        raise InputError(f"non-finite number: {token}")
    return value


def nonnegative_number(value):
    if type(value) not in (int, float) or value < 0:
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def validate(row):
    if not isinstance(row, dict):
        raise InputError("expected a sample object")
    for field in ("task", "slice", *GROUP_FIELDS):
        if not is_text(row.get(field)):
            raise InputError(f"{field} must be a nonempty string")
    for field in TIME_FIELDS:
        value = row.get(field)
        if value is not None and not nonnegative_number(value):
            raise InputError(f"{field} must be a nonnegative finite number or null")
    for field in COUNT_FIELDS:
        value = row.get(field)
        if value is not None and (type(value) is not int or not nonnegative_number(value)):
            raise InputError(f"{field} must be a nonnegative integer in the finite numeric range or null")
    review = row.get("first_review")
    if review is not None and review not in REVIEW_RESULTS:
        raise InputError("first_review must be pass, changes, blocked or null")
    for field in QUANTITY_FIELDS:
        amount = row.get(field)
        if amount is not None and (not isinstance(amount, dict)
                                   or not nonnegative_number(amount.get("value"))
                                   or not is_text(amount.get("unit"))):
            raise InputError(f"{field} must have a nonnegative finite value and nonempty unit, or be null")


def read_samples(path):
    first_seen = {}
    with path.open("rb") as handle:
        for number, line in enumerate(handle, 1):
            try:
                encoding = "utf-8-sig" if number == 1 else "utf-8"
                row = decode_json(line.decode(encoding), parse_float=finite_float)
                validate(row)
                key = row["task"], row["slice"]
                if key in first_seen:
                    raise InputError(f"duplicate task/slice {key!r}, first seen on line {first_seen[key]}")
                first_seen[key] = number
            except (ValueError, RecursionError) as exc:
                raise InputError(f"{path}: line {number}: {exc}") from exc
            yield row


def median(values):
    if not values:
        return None
    values = sorted(values)
    middle = len(values) // 2
    if len(values) % 2:
        return values[middle]
    lower, upper = values[middle - 1], values[middle]
    total = lower + upper
    if type(total) is int and total % 2 == 0:
        return total // 2
    if type(total) is float and not math.isfinite(total):
        # Finite endpoints can overflow when added before dividing.
        return lower / 2 + upper / 2
    return total / 2


def known_values(rows, field):
    return [row[field] for row in rows if row.get(field) is not None]


def summarize_group(key, rows):
    metrics = {}
    for field in (*TIME_FIELDS, *COUNT_FIELDS):
        values = known_values(rows, field)
        metrics[field] = {"known": len(values), "missing": len(rows) - len(values), "median": median(values)}

    reviews = known_values(rows, "first_review")
    counts = Counter(reviews)
    metrics["first_review"] = {
        "known": len(reviews),
        "missing": len(rows) - len(reviews),
        "counts": {result: counts[result] for result in REVIEW_RESULTS},
    }

    for field in QUANTITY_FIELDS:
        amounts = known_values(rows, field)
        units = defaultdict(list)
        for amount in amounts:
            units[amount["unit"]].append(amount["value"])
        metrics[field] = {
            "known": len(amounts),
            "missing": len(rows) - len(amounts),
            "units": {unit: {"known": len(values), "median": median(values)} for unit, values in sorted(units.items())},
        }
    return {**dict(zip(GROUP_FIELDS, key)), "samples": len(rows), "metrics": metrics}


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[field] for field in GROUP_FIELDS)].append(row)
    return {
        "samples": sum(map(len, groups.values())),
        "groups": [summarize_group(key, groups[key]) for key in sorted(groups)],
    }


def main(argv=None):
    configure_utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="path to an explicitly supplied UTF-8 JSONL file")
    args = parser.parse_args(argv)
    try:
        report = summarize(read_samples(args.input))
        print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
    except (OSError, ValueError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
