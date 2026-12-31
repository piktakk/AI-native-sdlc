"""Summarize optional review attribution in already validated metrics rows."""

import re


_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_ORIGINS = ("first", "missed", "introduced", "extension", "new_evidence", "spec", "mixed", "unknown")
_KINDS = ("substantive", "evidence", "driver", "environment", "recovery", "mixed", "unknown")
_COMPLETE_WINDOW = "development_to_acceptance"


def _counts(items, field, category, choices):
    if items is None:
        return None
    if not isinstance(items, list):
        raise ValueError(f"{field} must be an array or null")

    counts = dict.fromkeys(choices, 0)
    seen = {}
    for index, item in enumerate(items):
        location = f"{field}[{index}]"
        if not isinstance(item, dict) or item.keys() != {"id", category, "source"}:
            raise ValueError(f"{location} needs exactly id, {category} and source")
        for label in ("id", "source"):
            value = item[label]
            if not isinstance(value, str) or not _LABEL.fullmatch(value):
                raise ValueError(f"{location}.{label} must be an ID matching {_LABEL.pattern}")
        value = item[category]
        if value not in choices:
            raise ValueError(f"{location}.{category} must be one of {', '.join(choices)}")

        item_id = item["id"]
        if item_id in seen:
            if item != items[seen[item_id]]:
                raise ValueError(f"{location} conflicts with {field}[{seen[item_id]}] for ID {item_id!r}")
            continue
        seen[item_id] = index
        counts[value] += 1
    return counts


def _share(numerator, denominator):
    return {
        "numerator": numerator,
        "denominator": denominator,
        "ratio": numerator / denominator if denominator else None,
    }


def _summarize_row(row):
    review = row.get("review")
    if review is None:
        review = {}
    if not isinstance(review, dict):
        raise ValueError("review must be an object or null")
    unknown = review.keys() - {"window", "issues", "assignments"}
    if unknown:
        names = ", ".join(repr(name) for name in sorted(unknown))
        raise ValueError(f"review unknown fields: {names}")

    window = review.get("window")
    if window not in (_COMPLETE_WINDOW, "partial", None):
        raise ValueError(f"review.window must be {_COMPLETE_WINDOW}, partial or null")
    origins = _counts(review.get("issues"), "review.issues", "origin", _ORIGINS)
    kinds = _counts(review.get("assignments"), "review.assignments", "kind", _KINDS)

    if origins is None:
        first_share = _share(None, None)
        introduced_share = _share(None, None)
    else:
        first = origins["first"]
        total = sum(origins.values())
        first_share = _share(first, total)
        introduced_share = _share(origins["introduced"], total - first)

    if kinds is not None and row.get("reworks") is not None and sum(kinds.values()) != row["reworks"]:
        raise ValueError("review.assignments distinct ID count differs from reworks")

    substantive_reworks = None
    development_s = None
    if window == _COMPLETE_WINDOW:
        development_s = row.get("elapsed_s")
        if kinds is not None and not kinds["mixed"] and not kinds["unknown"]:
            substantive_reworks = kinds["substantive"]

    return {
        "task": row["task"],
        "slice": row["slice"],
        "window": window,
        "first_share": first_share,
        "introduced_share": introduced_share,
        "origins": origins,
        "kinds": kinds,
        "substantive_reworks": substantive_reworks,
        "development_s": development_s,
    }


def summarize(rows) -> list:
    """Return one attribution summary per input row, in original order."""
    report = []
    for number, row in enumerate(rows, 1):
        try:
            report.append(_summarize_row(row))
        except ValueError as exc:
            raise ValueError(f"line {number}: {exc}") from exc
    return report
