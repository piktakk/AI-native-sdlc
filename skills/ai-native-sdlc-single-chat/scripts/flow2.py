"""Local helpers. Never dispatch, execute project commands or grant approval."""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
from check_evidence import configure_utf8_output, decode_json, is_text


def diff_snapshots(old, new):
    before, after = (json.loads(path.read_text(encoding="utf-8-sig")) for path in (old, new))
    if any(before[key] != after[key] for key in ("scope", "absent", "replay")):
        raise ValueError("scope, deletion or replay changed: review manually")
    before_files, after_files = before["files"], after["files"]
    changes = {}
    for path in sorted(before_files.keys() | after_files.keys()):
        if path not in before_files:
            changes[path] = "added"
        elif path not in after_files:
            changes[path] = "deleted"
        elif before_files[path] != after_files[path]:
            changes[path] = "modified"
    print(json.dumps(changes, ensure_ascii=False))
    return int(bool(changes))


def read_receipt(path):
    report = decode_json(path.read_text(encoding="utf-8-sig"))
    if not isinstance(report, dict):
        raise ValueError("expected a report object")
    candidate, check = report.get("candidate"), report.get("check")
    if not is_text(candidate) or not is_text(check):
        raise ValueError("candidate and check must be nonempty strings")
    if report.get("status") != "PASS":
        raise ValueError("expected status PASS")
    return candidate, check.strip()


def verify_reports(reports, candidate, expected):
    seen_paths = set()
    passed = set()
    failed = False
    for name in reports:
        result = "INCOMPLETE"
        try:
            path = Path(name).resolve()
            if path in seen_paths:
                raise ValueError("duplicate report path")
            seen_paths.add(path)
            revision, check = read_receipt(path)
            if candidate is None:
                candidate = revision
            if revision != candidate:
                raise ValueError(f"candidate mismatch: expected {candidate!r}, got {revision!r}")
            if check in passed:
                raise ValueError(f"duplicate check: {check!r}")
            if expected is not None and check not in expected:
                raise ValueError(f"unexpected check: {check!r}")
            passed.add(check)
            result = "PASS"
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"{name}: {exc}", file=sys.stderr)
            failed = True
        print(json.dumps([name, result], ensure_ascii=False))
    if expected is not None and (missing := expected - passed):
        print("Missing passing checks: " + ", ".join(repr(check) for check in sorted(missing)), file=sys.stderr)
        failed = True
    return int(failed)


def append_note(path, digest, text):
    if (path.name != "run.md" or not path.is_file() or path.is_symlink()
            or not text.strip() or len(text) > 500 or not text.isprintable()):
        raise ValueError("expected regular run.md and one short printable note")
    with path.open("r+b") as handle:
        data = handle.read()
        data.decode("utf-8-sig")
        if hashlib.sha256(data).hexdigest() != digest.lower():
            raise ValueError("stale record")
        newline = b"\r\n" if b"\r\n" in data else b"\n"
        prefix = b"" if data.endswith(b"\n") else newline
        timestamp = datetime.now(timezone.utc).isoformat()
        handle.write(prefix + f"- {timestamp} · {text}".encode("utf-8") + newline)
    return 0


def main(argv=None):
    configure_utf8_output()
    argv = sys.argv[1:] if argv is None else argv
    aliases = {"snapshot": "freeze", "resume": "resume"}
    if argv and argv[0] in aliases:
        script = Path(__file__).with_name("sdlc.py")
        return subprocess.call([sys.executable, "-B", str(script), aliases[argv[0]], *argv[1:]])

    parser = argparse.ArgumentParser(description="snapshot/resume delegate to sdlc.py.")
    actions = parser.add_subparsers(dest="action", required=True)
    diff = actions.add_parser("diff", help="compare two snapshots")
    diff.add_argument("old", type=Path)
    diff.add_argument("new", type=Path)
    verify = actions.add_parser("verify", help="check test receipts")
    verify.add_argument("reports", metavar="REPORT", nargs="+")
    verify.add_argument("--candidate", metavar="ID", action="append", help="require this exact candidate ID")
    verify.add_argument("--expect-check", metavar="ID", action="append", help="repeat for every expected check ID")
    note = actions.add_parser("note", help="append a short note to run.md")
    note.add_argument("run", type=Path)
    note.add_argument("sha256")
    note.add_argument("text")
    args = parser.parse_args(argv)

    if args.action == "verify":
        candidate = None
        if args.candidate is not None:
            if len(args.candidate) != 1 or not is_text(args.candidate[0]):
                verify.error("--candidate requires one nonempty ID")
            candidate = args.candidate[0]
        expected = None
        if args.expect_check is not None:
            expected = {check.strip() for check in args.expect_check}
            if "" in expected or len(expected) != len(args.expect_check):
                verify.error("--expect-check values must be nonempty and unique")
        return verify_reports(args.reports, candidate, expected)
    try:
        if args.action == "diff":
            return diff_snapshots(args.old, args.new)
        return append_note(args.run, args.sha256, args.text)
    except (KeyError, OSError, TypeError, ValueError, RecursionError) as exc:
        parser.error(str(exc))

if __name__=="__main__":
    sys.exit(main())
