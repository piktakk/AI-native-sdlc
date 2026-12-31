"""Summarize one explicitly supplied SDLC task or slice per JSONL line."""

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
from check_evidence import InputError, configure_utf8_output, decode_json, is_text

GROUP_FIELDS = ("kind", "risk", "environment", "workflow", "mode", "preset")
INTERVAL_FIELDS = ("waiting_s", "recovery_s")
TIME_FIELDS = ("first_usable_s", "elapsed_s", *INTERVAL_FIELDS)
COUNT_FIELDS = (
    "assignments", "reworks", "checks_run", "checks_reused", "missed_issues",
    "environment_reruns", "driver_fixes", "recoveries",
)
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


def interval_duration(field, intervals, elapsed):
    label = f"intervals.{field}"
    if not isinstance(intervals, list):
        raise InputError(f"{label} must be an array of [start, end] pairs")
    bounds = []
    for index, interval in enumerate(intervals):
        location = f"{label}[{index}]"
        if not isinstance(interval, list) or len(interval) != 2:
            raise InputError(f"{location} must be a [start, end] pair")
        start, end = interval
        if not nonnegative_number(start) or not nonnegative_number(end):
            raise InputError(f"{location} endpoints must be nonnegative finite numbers")
        if start > end:
            raise InputError(f"{location} start must not exceed end")
        if elapsed is not None and end > elapsed:
            raise InputError(f"{location} end must not exceed elapsed_s")
        bounds.append((start, end))

    # Merge each union before measuring it, and round only the final duration.
    start = end = 0
    duration = Fraction()
    for next_start, next_end in sorted(bounds):
        if next_start > end:
            duration += Fraction(end) - Fraction(start)
            start, end = next_start, next_end
        else:
            end = max(end, next_end)
    duration += Fraction(end) - Fraction(start)
    try:
        total = duration.numerator if duration.denominator == 1 else float(duration)
    except OverflowError as exc:
        raise InputError(f"{label} duration exceeds the finite numeric range") from exc
    if not nonnegative_number(total):
        raise InputError(f"{label} duration exceeds the finite numeric range")
    # The union fits within the bounds, even if rounding crosses an integer limit.
    return min(total, elapsed) if elapsed is not None else total


def interval_times(row, elapsed):
    if "intervals" not in row:
        return {}
    intervals = row["intervals"]
    if not isinstance(intervals, dict):
        raise InputError("intervals must be an object")
    derived = {}
    for field, bounds in intervals.items():
        if field not in INTERVAL_FIELDS:
            raise InputError(f"intervals has unsupported field {field!r}")
        if row.get(field) is not None:
            raise InputError(f"{field} cannot supply both a number and intervals.{field}")
        derived[field] = interval_duration(field, bounds, elapsed)
    return derived


def clock_times(row):
    if "clock" not in row:
        return {}
    clock = row["clock"]
    if not isinstance(clock, dict) or not {"start", "end"} <= clock.keys() <= {"start", "end", "first_usable"}:
        raise InputError("clock needs start, end and optionally first_usable")

    def timestamp(key):
        text = clock[key]
        form = (r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])")
        if not isinstance(text, str) or not re.fullmatch(form, text):
            raise InputError(f"clock.{key} needs a timestamp with time zone")
        # Python 3.10 requires an explicit offset and exactly 3 or 6 fractional digits.
        text = re.sub(r"\.([0-9]+)", lambda m: "." + m[1].ljust(6, "0"), text)
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise InputError(f"clock.{key} is not a valid timestamp") from exc

    start = timestamp("start")
    times = {}
    for key, field in (("end", "elapsed_s"), ("first_usable", "first_usable_s")):
        if key in clock:
            if row.get(field) is not None:
                raise InputError(f"cannot supply both {field} and clock.{key}")
            times[field] = (timestamp(key) - start).total_seconds()
    return times


def validate(row):
    if not isinstance(row, dict):
        raise InputError("expected a sample object")
    for field in ("task", "slice", *GROUP_FIELDS):
        if not is_text(row.get(field)):
            raise InputError(f"{field} must be a nonempty string")
    row = row | clock_times(row)
    for field in TIME_FIELDS:
        value = row.get(field)
        if value is not None and not nonnegative_number(value):
            raise InputError(f"{field} must be a nonnegative finite number or null")
    elapsed = row.get("elapsed_s")
    for field in ("first_usable_s", *INTERVAL_FIELDS):
        value = row.get(field)
        if elapsed is not None and value is not None and value > elapsed:
            raise InputError(f"{field} must not exceed elapsed_s")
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
    return row | interval_times(row, elapsed)


def read_samples(path):
    first_seen = {}
    with path.open("rb") as handle:
        for number, line in enumerate(handle, 1):
            try:
                encoding = "utf-8-sig" if number == 1 else "utf-8"
                row = validate(decode_json(line.decode(encoding), parse_float=finite_float))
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
    program = "sdlc.py metrics" if argv is not None else None
    parser = argparse.ArgumentParser(prog=program, description=__doc__)
    parser.add_argument("--input", type=Path, required=True, action="append",
                        help="path to an explicitly supplied UTF-8 JSONL file (supply once with --review)")
    parser.add_argument("--review", action="store_true",
                        help="also validate review details and show per-sample shares, reworks and elapsed time")
    args = parser.parse_args(argv)
    try:
        if args.review and len(args.input) != 1:
            raise InputError("supply exactly one --input with --review")
        input_path = args.input[-1]
        if args.review and not input_path.is_file():
            raise InputError("--review requires a regular input file")
        rows = list(read_samples(input_path))
        report = summarize(rows)
        if args.review:
            import review_metrics
            report["review"] = review_metrics.summarize(rows)
        print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
    except (OSError, ValueError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
