"""Run a small CSV check and keep the evidence in a new directory."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve()
PYTHON = [sys.executable, "-B"]


def save(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_check(csv_file):
    header = csv_file.read_text(encoding="utf-8").splitlines()[0]
    error = {"id,name": None, "name,id": "column-order"}.get(header, "columns")
    print(json.dumps(dict(entry="export", assertion="header", error=error, detail=header)))
    return int(error is not None)


def execute(root, identity, name, contents):
    csv = root / (name + ".csv")
    with csv.open("x", encoding="utf-8") as stream:
        stream.write(contents)
    start = datetime.now(timezone.utc).isoformat()
    proc = subprocess.run([*PYTHON, str(HERE), "--check", str(csv)], capture_output=True)
    end = datetime.now(timezone.utc).isoformat()
    try:
        actual = json.loads(proc.stdout)
        status = "PASS" if proc.returncode == 0 else "FAIL"
        actual["detail"] = f"{start} to {end}, observed header: {actual['detail']}"
    except ValueError:
        status = "BLOCKED"
        actual = dict(entry="export", assertion="header", error=None,
                      detail=f"{start} to {end}, driver stopped: {proc.stderr!r}")
    shared = dict(identity, id=name, status=status)
    original = root / (name + ".json")
    sha = save(original, dict(shared, exit_code=proc.returncode, **actual))
    receipt = root / (name + ".receipt")
    save(receipt, dict(shared, reference=original.name, reference_sha256=sha))
    return receipt


def demo(root, calibration):
    root.mkdir()
    purpose = "calibration" if calibration else "acceptance"
    second = "swapped" if calibration else "next"
    checks = [dict(id=name, entry="export", assertion="header") for name in ("good", second)]
    if calibration:
        checks[1].update(error="column-order", exit_code=1)
    candidate = hashlib.sha256(HERE.read_bytes()).hexdigest()
    plan = root / "plan.json"
    sha = save(plan, dict(candidate=candidate, batch=root.name, purpose=purpose, checks=checks))
    identity = dict(candidate=candidate, plan_sha256=sha)
    command = [*PYTHON, HERE.with_name("sdlc.py"), "batch", "--plan", plan, "--evidence-root", root]
    first = execute(root, identity, "good", "id,name\n")
    partial = subprocess.run([*command, first], stdout=subprocess.PIPE)
    sys.stdout.buffer.write(partial.stdout)
    sys.stdout.buffer.flush()
    if partial.returncode != 1 or json.loads(partial.stdout)["gaps"] != [second]:
        raise SystemExit("Unexpected first result, inspect the saved records.")
    # Known stop between items. No pending writer or external side effect.
    last = execute(root, identity, second, "name,id\n" if calibration else "id,name\n1,A\n")
    subprocess.run([*command, first, last], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.check:
        sys.exit(run_check(args.directory))
    args.directory.mkdir()
    demo(args.directory / "smoke", True)
    demo(args.directory / "full", False)
