#!/usr/bin/env python3
"""Read-only consistency check for the skill's opted-in acceptance ledger."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ACCEPTANCE_ID = r"AC-[0-9]{2,}"
INDEX_ID = r"[A-Za-z][A-Za-z0-9_.-]*[0-9][A-Za-z0-9_.-]*"
SECTION = re.compile(r"^##[ \t]+验收标准[ \t]*$")
NEXT_SECTION = re.compile(r"^#{1,2}[ \t]+\S")
NESTED_CRITERION = re.compile(r"^[-+*][ \t]+\[AC-")
ITEM = re.compile(rf"- \[({ACCEPTANCE_ID})\][ \t]+(\S.*)")
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
COMMENT_BLOCK = re.compile(r" {0,3}<!--")
RAW_HTML_START = re.compile(r"<(?:[!?]|/?[A-Za-z][A-Za-z0-9-]*(?=[ \t/>]|$))")
INLINE_TOKEN = re.compile(
    r"\\[\\`<]"  # Escaped backslash, backtick, or '<'.
    r"|(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`)"  # Same-line code span.
    r"|`+|<!--"
)
STATUSES = {"passed", "failed", "blocked", "not_run"}
METHODS = {"automated", "manual"}


class InputError(ValueError):
    pass


def configure_utf8_output():
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="backslashreplace")


def strip_inline_comments(line, number):
    """Strip same-line comments while preserving escaped text and code spans."""
    visible = []
    offset = 0
    while True:
        for token in INLINE_TOKEN.finditer(line, offset):
            if token[0] == "<!--":
                break
        else:
            visible.append(line[offset:])
            return "".join(visible)
        visible.append(line[offset:token.start()])
        end = line.find("-->", token.end())
        if end == -1:
            # The marker can also be literal text in a multiline code span.
            raise InputError(f"spec line {number}: inline HTML comment must close on the same line. "
                             "Use a standalone comment block or fenced code for multiline content.")
        offset = end + 3


def visible_spec_lines(text):
    fence = None
    fence_indent = 0
    comment_block = None
    in_item = False
    for number, line in enumerate(text.splitlines(), start=1):
        expanded = line.expandtabs(4)
        indented = expanded.startswith("  ")
        has_content = bool(expanded.strip())
        if comment_block is not None:
            start, indent = comment_block
            if indent and has_content and not indented:
                raise InputError(f"spec line {start}: HTML comment must close inside its list item")
            if "-->" in line:
                comment_block = None
            continue
        if fence is not None:
            # Dedenting from a list item also ends a fence inside it.
            if fence_indent and has_content and not indented:
                fence = None
            else:
                match = FENCE.fullmatch(expanded[fence_indent:])
                if match and match[1].startswith(fence) and not match[2].strip(" "):
                    fence = None
                continue
        indent = 2 if in_item and indented else 0
        block_line = expanded[indent:]
        match = FENCE.fullmatch(block_line)
        opens_fence = match and (match[1][0] == "~" or "`" not in match[2])
        opens_comment = COMMENT_BLOCK.match(block_line)
        if not indent and expanded.startswith(" ") and (opens_fence or opens_comment):
            raise InputError(f"spec line {number}: start document-level fences and HTML comments at column 1")
        if opens_fence:
            fence = match[1]
            fence_indent = indent
            in_item = bool(indent)
            continue
        if opens_comment:
            if "-->" not in line:
                comment_block = (number, indent)
            in_item = bool(indent)
            continue
        if RAW_HTML_START.match(expanded.lstrip(" ")):
            raise InputError(f"spec line {number}: raw HTML blocks are unsupported. Use a Markdown fence for examples.")
        if "<!--" in line:
            line = strip_inline_comments(line, number)
        if line.strip() and not indented:
            in_item = ITEM.fullmatch(line.rstrip()) is not None
        yield number, line
    if comment_block is not None:
        raise InputError(f"spec line {comment_block[0]}: HTML comment block must close with '-->'")


def acceptance_ids(text):
    lines = list(visible_spec_lines(text))
    starts = [index for index, (_, line) in enumerate(lines) if SECTION.fullmatch(line)]
    if len(starts) != 1:
        raise InputError("spec must have exactly one level-2 acceptance section (验收标准)")
    ids = set()
    for number, raw_line in lines[starts[0] + 1:]:
        line = raw_line.rstrip()
        if NEXT_SECTION.match(line):
            break
        if not line:
            continue
        match = ITEM.fullmatch(line)
        if match is None:
            if ids and line.expandtabs(4).startswith("  ") and not NESTED_CRITERION.match(line.lstrip()):
                continue
            raise InputError(f"spec line {number}: expected '- [AC-01] criterion' or an indented description")
        item, criterion = match.groups()
        if criterion.startswith("〈") and criterion.endswith("〉"):
            raise InputError(f"spec line {number}: replace the acceptance template placeholder")
        if item in ids:
            raise InputError(f"duplicate acceptance ID in spec: {item}")
        ids.add(item)
    if not ids:
        raise InputError("spec has no acceptance criteria")
    return ids


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise InputError("evidence JSON contains a duplicate object key")
        obj[key] = value
    return obj


def decode_json(text, *, parse_float=float):
    def invalid_constant(value):
        raise InputError(f"invalid JSON number: {value}")

    return json.loads(text, object_pairs_hook=unique_object,
                      parse_constant=invalid_constant, parse_float=parse_float)


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def table_index(spec, matrix, section):
    """Collect all pipe tables in one explicitly selected H2 section."""
    if not is_text(section) or not re.fullmatch(r"## [^#].*", section):
        raise InputError("specify an exact level-2 heading including ##")
    lines = list(visible_spec_lines(matrix.decode("utf-8-sig")))
    starts = [i for i, (_, line) in enumerate(lines) if line.strip() == section]
    if len(starts) != 1:
        raise InputError(f"expected exactly one section {section!r}")
    rows, ids = [], set()
    table = []

    def collect():
        if not table:
            return
        width = len(table[0][1])
        if (len(table) < 3 or width < 2 or
                any(not re.fullmatch(r":?-{3,}:?", cell) for cell in table[1][1])):
            raise InputError(f"matrix line {table[0][0]}: missing table header, separator or data")
        for i, (number, cells) in enumerate(table):
            if len(cells) != width:
                raise InputError(f"matrix line {number}: inconsistent number of cells")
            if i < 2:
                continue
            key = cells[0].split(maxsplit=1)[0] if cells[0] else ""
            if not re.fullmatch(INDEX_ID, key) or key in ids or not any(cells[1:]):
                raise InputError(f"matrix line {number}: check empty, invalid or duplicate ID {key!r}")
            ids.add(key)
            rows.append({"id": key, "line": number, "anchor": cells[0]})
        table.clear()

    for number, raw in lines[starts[0] + 1:]:
        line = raw.strip()
        if NEXT_SECTION.match(line):
            break
        if "|" in line:
            if not (line.startswith("|") and line.endswith("|")):
                raise InputError(f"matrix line {number}: ambiguous pipe row")
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", line[1:-1])]
            table.append((number, cells))
        else:
            collect()
    collect()
    if not rows:
        raise InputError("no numbered table in section")
    return {"spec_sha256": hashlib.sha256(spec).hexdigest(),
            "matrix_sha256": hashlib.sha256(matrix).hexdigest(), "section": section, "items": rows}


def indexed_ids(spec, path, approved_hash, matrix=None):
    """Read the reviewed mapping, including criteria whose names live outside the spec."""
    data = path.read_bytes()
    if not is_text(approved_hash) or hashlib.sha256(data).hexdigest() != approved_hash.lower():
        raise InputError("index SHA-256 must match the independently approved mapping")
    index = decode_json(data.decode("utf-8-sig"))
    if not isinstance(index, dict) or index.get("spec_sha256") != hashlib.sha256(spec).hexdigest():
        raise InputError("index points to a different spec SHA-256")
    if matrix or "matrix_sha256" in index:
        if matrix is None or index != table_index(spec, matrix.read_bytes(), index.get("section")):
            raise InputError("index and --matrix differ or matrix missing; recheck all rows")
        return {row["id"] for row in index["items"]}
    rows = index.get("items")
    if not isinstance(rows, list) or not rows:
        raise InputError("index requires a nonempty items array")
    lines = spec.decode("utf-8-sig").splitlines()
    ids = set()
    sources = set()
    for pos, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise InputError(f"index item {pos}: expected an object")
        key, number, anchor = (row.get(k) for k in ("id", "line", "anchor"))
        if not is_text(key) or not re.fullmatch(INDEX_ID, key) or key in ids:
            raise InputError(f"index item {pos}: invalid or duplicate ID {key!r}")
        if type(number) is not int or not 1 <= number <= len(lines):
            raise InputError(f"index item {key}: invalid spec line {number!r}")
        if not is_text(anchor) or lines[number - 1].count(anchor) != 1 or (number, anchor) in sources:
            raise InputError(f"index item {key}: missing or ambiguous anchor on line {number}")
        ids.add(key)
        sources.add((number, anchor))
    return ids


def load_ledger(path, pattern=ACCEPTANCE_ID):
    data = decode_json(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not is_text(data.get("revision")):
        raise InputError("evidence must be a JSON object with a nonempty revision")
    digest = data.get("spec_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9A-Fa-f]{64}", digest):
        raise InputError("spec_sha256 must contain exactly 64 hexadecimal digits")
    if not isinstance(data.get("results"), list):
        raise InputError("results must be a JSON array")

    rows = {}
    for index, row in enumerate(data["results"], start=1):
        item = row.get("id") if isinstance(row, dict) else None
        if not isinstance(item, str) or not re.fullmatch(pattern, item):
            raise InputError(f"result {index}: invalid acceptance ID")
        if item in rows:
            raise InputError(f"duplicate acceptance ID in evidence: {item}")
        status, method, reference = (row.get(key) for key in ("status", "method", "evidence"))
        if not isinstance(status, str) or status not in STATUSES:
            raise InputError(f"{item}: invalid status")
        if not isinstance(method, str) or method not in METHODS:
            raise InputError(f"{item}: method must be automated or manual")
        if not is_text(reference):
            raise InputError(f"{item}: evidence or reason must be nonempty")
        rows[item] = status
    return data["revision"], digest.lower(), rows


def main(argv=None):
    configure_utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--revision", required=True, help="identifier of the candidate snapshot being reviewed")
    parser.add_argument("--index", type=Path, help="reviewed criterion-to-source mapping")
    parser.add_argument("--index-sha256", help="approved digest of the entire index")
    parser.add_argument("--matrix", type=Path, help="source table for a generated index")
    parser.add_argument("--acceptance-id", action="append", metavar="ID",
                        help="repeat for each criterion in scope (default: check the whole spec)")
    args = parser.parse_args(argv)
    try:
        if not is_text(args.revision):
            raise InputError("the candidate revision must not be empty")
        spec = args.spec.read_bytes()
        if (args.index is None) != (args.index_sha256 is None):
            raise InputError("supply --index and --index-sha256 together")
        if args.matrix and not args.index:
            raise InputError("--matrix requires --index")
        spec_ids = (indexed_ids(spec, args.index, args.index_sha256, args.matrix)
                    if args.index else acceptance_ids(spec.decode("utf-8-sig")))
        expected = spec_ids
        if args.acceptance_id:
            expected = set(args.acceptance_id)
            if len(expected) != len(args.acceptance_id):
                raise InputError("duplicate --acceptance-id value")
            unknown = expected - spec_ids
            if unknown:
                raise InputError("unknown --acceptance-id values: " + ", ".join(sorted(unknown)))
        revision, digest, observed = load_ledger(args.evidence, INDEX_ID if args.index else ACCEPTANCE_ID)
    except (InputError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2

    findings = []
    if revision != args.revision:
        findings.append("Evidence revision does not match the candidate revision.")
    if digest != hashlib.sha256(spec).hexdigest():
        findings.append("Evidence spec SHA-256 does not match the supplied spec.")
    missing = expected - observed.keys()
    extra = observed.keys() - spec_ids
    if missing:
        findings.append("Missing results: " + ", ".join(sorted(missing)))
    if extra:
        findings.append("Unknown acceptance IDs: " + ", ".join(sorted(extra)))
    for item in sorted(expected & observed.keys()):
        if observed[item] != "passed":
            findings.append(f"{item}: {observed[item]}")
    if findings:
        print("\n".join(findings), file=sys.stderr)
        return 1

    scope = " in the selected scope" if args.acceptance_id else ""
    print(f"Ledger consistent: {len(expected)} recorded pass(es){scope}. Evidence and approval are not independently verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
