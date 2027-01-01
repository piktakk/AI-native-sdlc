#!/usr/bin/env python3
"""Read-only checks for the single-chat workflow. No dispatch, execution or approval."""
import argparse
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import sys

sys.dont_write_bytecode = True
import check_evidence as evidence


class Mismatch(ValueError):
    """The current materials differ from recorded facts."""


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def decode(data):
    return json.loads(data.decode("utf-8-sig"), object_pairs_hook=evidence.unique_object)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))


def strings(value):
    return isinstance(value, list) and all(evidence.is_text(x) for x in value)


def local(root, name):
    require(evidence.is_text(name) and "\\" not in name and ":" not in name
            and not PureWindowsPath(name).anchor
            and all(part not in ("", ".", "..") for part in name.split("/")),
            f"expected a relative path below root: {name!r}")
    path = root
    for part in name.split("/"):
        path = path / part
        require(not path.is_symlink() and not getattr(path, "is_junction", lambda: False)(),
                f"linked path needs separate review: {name}")
    require(path.resolve().is_relative_to(root), f"path outside root: {name}")
    return path


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def replay_files(data, revision, files):
    require(isinstance(data, dict) and set(data) == {"revision", "argv"},
            "replay needs revision and argv")
    if data["revision"] != revision:
        raise Mismatch("replay revision differs from candidate")
    args = data["argv"]
    require(isinstance(args, list) and len(args) > 0, "empty replay argv")
    for arg in args:
        if isinstance(arg, dict) and set(arg) == {"file"}:
            if not evidence.is_text(arg["file"]) or arg["file"] not in files:
                raise Mismatch(f"replay file outside frozen scope: {arg!r}")
        else:
            require(evidence.is_text(arg) and re.fullmatch(r"[A-Za-z0-9_-]+", arg),
                    f"unsupported replay token, use a file reference or check manually: {arg!r}")


def snapshot(root, revision, scope, absent, replay):
    require(root.is_dir() and evidence.is_text(revision), "need root directory and revision")
    require(strings(scope) and scope and strings(absent) and strings(replay),
            "scope, absent and replay must be path lists")
    files = {}

    def visit(name):
        path = local(root, name)
        if path.is_dir():
            for child in path.iterdir():
                visit(child.relative_to(root).as_posix())
        elif path.is_file():
            files[name] = file_hash(path)
        else:
            raise Mismatch(f"missing file or unsupported object: {name}")

    for name in scope:
        visit(name)
    require(files, "empty snapshot")
    for name in absent:
        if local(root, name).exists():
            raise Mismatch(f"expected deletion: {name}")
    for name in replay:
        require(name in files, "replay JSON must be within snapshot scope")
        replay_files(decode(local(root, name).read_bytes()), revision, files)
    return {"revision": revision, "scope": sorted(set(scope)), "absent": sorted(set(absent)),
            "replay": sorted(set(replay)), "files": files}


def verified(root, revision, path, digest):
    data = path.read_bytes()
    if sha(data) != digest.lower():
        raise Mismatch("snapshot SHA-256 differs from recorded digest")
    ref = decode(data)
    require(isinstance(ref, dict) and isinstance(ref.get("files"), dict), "invalid snapshot")
    if ref.get("revision") != revision:
        raise Mismatch("snapshot revision differs from requested revision")
    now = snapshot(root, revision, ref.get("scope"), ref.get("absent"), ref.get("replay"))
    if ref != now:
        old, new = ref["files"], now["files"]
        changed = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
        raise Mismatch("snapshot drift: " + ", ".join(changed[:12]))
    return len(now["files"])


GATES = ["01-intent", "02-spec", "03-plan", "03-code", "04-verify", "05-release", "06-operate"]
MARK = chr(96) * 3
SECTION = re.compile(r"^" + MARK + r"sdlc-state[ \t]*\n(.*?)^" + MARK + r"[ \t]*$", re.M | re.S)
# Recognize malformed openers as structured input too. Keep the exact format in SECTION.
STATE_MARKER = re.compile(r"^[ \t]*(?:`{2,}|~{2,})[ \t]*sdlc-state|" + MARK + r"sdlc-state",
                          re.M | re.I)

LEGACY_HEAD_LINES = 16
LEGACY_TAIL_LINES = 8
LEGACY_LINE_WIDTH = 180
LEGACY_GATE = re.compile(r"(?<![a-z0-9_-])(?:" + "|".join(GATES) + r")(?![a-z0-9_-])", re.I)
LEGACY_FIELD = re.compile(
    r"(?:^|[|。；;])\s*(?:\d{4}-\d{2}-\d{2}\s+)?"
    r"(?:(?P<gate>当前关口、版本和状态|(?:当前)?(?:关口|阶段)|(?:current\s+)?gate)|"
    r"(?P<status>当前状态|状态|(?:current\s+)?status))"
    r"(?:\s*[:：=·|]\s*|\s+)(?P<value>[^|。；;]+)", re.I)
LEGACY_STATUS_NAMES = {
    "pending": ("待开始", "待执行", "未开始", "pending", "not started"),
    "running": ("执行中", "进行中", "running", "in progress"),
    "review": ("待审核", "待审", "pending review"),
    "changes": ("待修改", "需修改", "返工中", "changes requested", "rework"),
    "paused": ("暂缓", "暂停", "已暂停", "停办", "停工", "paused", "on hold", "stopped", "suspended"),
    "blocked": ("阻塞", "blocked"),
    "confirmation": ("待人工确认", "pending manual confirmation"),
    "ready": ("可继续", "可执行", "ready"),
    "passed": ("已通过", "通过", "passed", "pass"),
    "completed": ("已完成", "completed", "done"),
}
LEGACY_STATUS_MAP = {word: name for name, words in LEGACY_STATUS_NAMES.items() for word in words}
LEGACY_STATUS = re.compile(
    r"(?<![a-z未不无])(?:" + "|".join(sorted(LEGACY_STATUS_MAP, key=len, reverse=True))
    + r")(?=$|[\s，,。；;：:/）)\]])", re.I)
LEGACY_HOLD = re.compile(
    r"(?:(?:开发|任务|实施|工作|流程)(?:现已|已|保持)?|"
    r"(?:按(?:照)?|(?:^|[。；;])\s*(?:\d{4}-\d{2}-\d{2}\s+)?)(?:用户|负责人)要求)\s*"
    r"(?:暂停|停办|停工|停止)(?=$|[\s，,。；;：:])|"
    r"^(?:\d{4}-\d{2}-\d{2}\s+)?(?:已|保持)?(?:暂停|停办|停工)(?:开发|任务|派工)?"
    r"(?=$|[\s，,。；;：:])|"
    r"\b(?:development|work|task) (?:is |was )?(?:paused|on hold|halted|suspended|stopped)\b", re.I)


def legacy_fields(line):
    """Recognize a few comparable fields or direct status phrases in free text."""
    line = re.sub(r"^(?:[-+*]|#{1,6})\s+", "", line.strip()).replace("**", "")
    line = line.replace(chr(96), "")
    labeled = set()
    for field in LEGACY_FIELD.finditer(line):
        value = field["value"].strip()
        if field["gate"]:
            gates = {gate.lower() for gate in LEGACY_GATE.findall(value)}
            if len(gates) == 1:
                labeled.add("gate")
                yield "gate", gates.pop(), True
        status = None
        if field["status"]:
            status = LEGACY_STATUS.match(value)
        elif field["gate"] == "当前关口、版本和状态":
            status = LEGACY_STATUS.search(value)
        if status:
            labeled.add("status")
            yield "status", LEGACY_STATUS_MAP[status[0].lower()], True
    # Some logs put the gate and situation in prose rather than labeled fields.
    gate_matches = list(LEGACY_GATE.finditer(line))
    if len(gate_matches) == 1:
        gate = gate_matches[0]
        clause = re.split(r"[。；;]", line[gate.end():], maxsplit=1)[0]
        status = LEGACY_STATUS.search(clause)
        if status:
            if "gate" not in labeled:
                yield "gate", gate[0].lower(), False
            if "status" not in labeled:
                yield "status", LEGACY_STATUS_MAP[status[0].lower()], False
    if LEGACY_HOLD.search(line):
        yield "status", "paused", False


def show_legacy(text):
    lines = text.splitlines()
    # Excerpts do not repeat the same lines for a short record.
    head_end = min(LEGACY_HEAD_LINES, max((len(lines) + 1) // 2, len(lines) - LEGACY_TAIL_LINES))
    tail_start = max(head_end, len(lines) - LEGACY_TAIL_LINES)
    print("Legacy excerpt; verify original records before resuming.")
    for label, start, end in (("Head", 0, head_end), ("Tail", tail_start, len(lines))):
        print(label + ":")
        for index in range(start, end):
            line = lines[index]
            if len(line) > LEGACY_LINE_WIDTH:
                line = line[: LEGACY_LINE_WIDTH - 61] + "…" + line[-60:]
            print(f"{index + 1}: {line}")

    comparable = {}
    conflicts = {}
    history = False
    for number, line in enumerate(lines, 1):
        if re.match(r"^\s*#{1,6}\s+", line):
            history = bool(re.search(r"历史|归档|\bhistory\b|\barchive\b", line, re.I))
        for key, value, labeled in legacy_fields(line):
            previous = comparable.setdefault(key, {})
            for other, start in previous.items():
                if value != other:
                    conflicts[key] = (start, number)
                    break
            if not history and (labeled or number <= LEGACY_HEAD_LINES):
                previous.setdefault(value, number)

    if conflicts:
        locations = ", ".join(f"{key} at " + (f"line {first}" if first == last
                                              else f"lines {first} and {last}")
                              for key, (first, last) in sorted(conflicts.items()))
        print(f"Needs manual verification: possible conflict in {locations}.", file=sys.stderr)
    else:
        print("Needs manual verification: current status cannot be determined from legacy clues.",
              file=sys.stderr)
    print("Check the original and its review history; the head may be newer than the tail.",
          file=sys.stderr)


def rework(state):
    gate, part = state["gate"], state["slice"]
    require(gate in GATES and evidence.is_text(part) and "/" not in part,
            "need gate and stable slice, use - for an unsliced task")
    scope = gate + "/" + part
    history = state["accepted_rework"]
    require(isinstance(history, dict) and scope in history, "missing current rework scope")
    limit = state["limit"]
    require(type(limit) is int and limit >= 0, "invalid rework limit")
    used = {}
    for group, ids in history.items():
        require(strings(ids), f"invalid rework IDs for {group}")
        for assignment in ids:
            require(used.setdefault(assignment, group) == group,
                    f"same assignment recorded across scopes: {assignment}")
    count = len(set(history[scope]))
    return {"scope": scope, "count": count, "limit": limit, "remaining": max(0, limit - count)}


def recorded_preset(state):
    """Resolve the saved policy for the current gate, without changing live assignments."""
    policy = state.get("resource_policy", {})
    require(isinstance(policy, dict), "resource_policy must be an object")

    def normalize(value):
        if value == "性能优先":
            return "质量优先"
        require(value in ("额度优先", "平衡", "质量优先"), f"unknown resource preset: {value!r}")
        return value

    base = normalize(policy.get("default", "平衡"))
    overrides = policy.get("overrides", {})
    require(isinstance(overrides, dict), "resource overrides must be an object")
    scopes = {"task", *GATES, *(gate[:2] for gate in GATES)}
    for scope, name in overrides.items():
        require(scope in scopes, f"unknown resource scope: {scope!r}")
        normalize(name)
    if overrides:
        require(policy.get("task_id") == state["task"], "resource overrides belong to a different task")
    if state["status"] != "已完成":
        gate = state["gate"]
        for scope in (gate, gate[:2], "task"):
            if scope in overrides:
                return {"name": normalize(overrides[scope]), "scope": scope}
    return {"name": base, "scope": "chat"}


def parse_state(text):
    from metrics import finite_float

    blocks = SECTION.findall(text)
    require(len(blocks) == 1 and len(STATE_MARKER.findall(text)) == 1,
            "need one sdlc-state block; for legacy records use status")
    state = evidence.decode_json(blocks[0], parse_float=finite_float)
    require(isinstance(state, dict), "invalid state")
    for key in ("task", "gate", "slice", "endpoint", "status", "next_action", "owner"):
        require(evidence.is_text(state.get(key)), f"missing state field: {key}")
    for key in ("open_issues", "pending", "writes"):
        require(strings(state.get(key)), f"need string array: {key}")
    require(isinstance(state.get("inflight"), list), "need inflight array")
    rework(state)
    return state


def reference(root, ref):
    require(isinstance(ref, dict) and evidence.is_text(ref.get("path"))
            and evidence.is_text(ref.get("sha256")), "need path and sha256")
    path = local(root, ref["path"])
    if not path.is_file() or file_hash(path) != ref["sha256"].lower():
        raise Mismatch(f"stale or missing reference: {ref['path']}")
    return path


def reconcile(state, root, gate_check):
    endpoint = state["endpoint"]
    require(endpoint in GATES, "use a gate ID for endpoint, put additional conditions in authority")
    if GATES.index(state["gate"]) > GATES.index(endpoint):
        raise Mismatch("current gate is beyond the authorized endpoint")
    if gate_check and state["status"] == "可继续" and state["gate"] == endpoint:
        raise Mismatch("endpoint reached; reconcile remaining slices or stop")
    if gate_check and state["status"] == "已完成" and state["gate"] != endpoint:
        raise Mismatch("claimed completion before the endpoint")
    if state["inflight"] or state["pending"]:
        raise Mismatch("reconcile in-flight assignments and pending records first")
    revision = state.get("candidate")
    require(evidence.is_text(revision), "no fixed candidate; reconcile manually")
    manifest = reference(root, state.get("snapshot"))
    verified(root, revision, manifest, state["snapshot"]["sha256"])
    upstream = state.get("upstream")
    require(isinstance(upstream, list), "need upstream array")
    if not upstream:
        require(state["gate"] in ("01-intent", "06-operate") and
                evidence.is_text(state.get("start_basis")), "need upstream references or start basis")
    for ref in upstream:
        reference(root, ref)
    refs = state.get("evidence")
    require(isinstance(refs, list), "provide an evidence array")
    if gate_check and not refs:
        raise Mismatch("need evidence or handoff references before release")
    for ref in refs:
        reference(root, ref)
    review = state.get("review")
    if review is not None:
        reference(root, review)
        if any(ref["path"] == review["path"] for ref in refs):
            raise Mismatch("review and execution evidence must have separate paths")
        if (review.get("candidate") != revision or
                review.get("snapshot_sha256") != state["snapshot"]["sha256"] or
                any(review.get(key) != state[key] for key in ("task", "gate", "slice"))):
            raise Mismatch("review does not identify this task, gate, slice and snapshot")
    if gate_check:
        if state["open_issues"] or state["status"] not in ("可继续", "已完成"):
            raise Mismatch("open issues or status requires manual resolution")
        if (not review or review.get("result") != "通过" or review.get("independent") is not True
                or not evidence.is_text(review.get("round"))):
            raise Mismatch("need recorded independent pass and round; adjudication is checked manually")


def saved_snapshot(pair):
    """Read a pinned freeze manifest. Never follow paths from its contents."""
    require(len(pair) == 1, "expected one SHA-256 and manifest per version")
    digest, path = pair[0]
    require(re.fullmatch(r"[0-9a-fA-F]{64}", digest), "expected manifest SHA-256")
    data = Path(path).read_bytes()
    if sha(data) != digest.lower():
        raise Mismatch("manifest differs from recorded SHA-256")
    obj = evidence.decode_json(data.decode("utf-8-sig"))
    require(isinstance(obj, dict) and set(obj) == {"revision", "scope", "absent", "replay", "files"}
            and evidence.is_text(obj["revision"]), "expected a freeze manifest")
    for key in ("scope", "absent", "replay"):
        entries = obj[key]
        require(strings(entries) and entries == sorted(set(entries)), f"invalid {key}")
    files = obj["files"]
    require(obj["scope"] and isinstance(files, dict) and files and
            all(evidence.is_text(k) and isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v)
                for k, v in files.items()), "invalid manifest files")
    require(not set(obj["absent"]).intersection(files) and set(obj["replay"]) <= files.keys(),
            "inconsistent absent or replay entries")
    return obj


def delta(args):
    old, new = saved_snapshot(args.before), saved_snapshot(args.after)
    left, right = old["files"], new["files"]
    changed = sorted(k for k in left.keys() & right.keys() if left[k] != right[k])
    missed = sorted(set(args.expect_modified).difference(changed))
    coverage = [k for k in ("scope", "absent", "replay") if old[k] != new[k]]
    emit({"before": old["revision"], "after": new["revision"],
          "added": sorted(right.keys() - left.keys()), "removed": sorted(left.keys() - right.keys()),
          "modified": changed, "unchanged_count": len(left.keys() & right.keys()) - len(changed),
          "coverage_changes": coverage, "missing_modifications": missed})
    return int(bool(missed or coverage))


def show_state(args):
    data = args.run.read_bytes()
    text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    compact = getattr(args, "compact", False)
    if args.action in ("status", "resume") and not STATE_MARKER.search(text):
        show_legacy(text)
        if compact:
            print(f"Record SHA-256: {sha(data)}")
            # A short pointer is a clue only. Keep original warnings and exit status.
            for number, line in reversed(list(enumerate(text.splitlines(), 1))):
                if line.startswith("SDLC-NEXT "):
                    print(f"Last SDLC-NEXT marker at line {number}: {line[10:190]}")
                    break
        return 0 if args.action == "status" else 2
    s = parse_state(text)
    if args.action == "rework":
        emit(rework(s))
        return 0
    preset = recorded_preset(s)
    if args.action == "report":
        keys = ("task", "endpoint", "gate", "slice", "candidate", "status", "delivered",
                "development", "acceptance", "release", "unverified", "decision", "next_action")
        emit({**{k: s.get(k, "未记录") for k in keys}, "recorded_preset": preset})
        return 0
    result = {k: v for k, v in s.items() if k != "accepted_rework"}
    if compact:
        keep = ("task", "workspace", "owner", "skill", "authority", "endpoint", "gate",
                "slice", "candidate", "status", "writes", "inflight", "pending", "open_issues",
                "snapshot", "review", "unverified", "recovery", "next_action")
        result = {key: s[key] for key in keep if key in s}
        result.update(run_sha256=sha(data), recorded_only=True)
        for key in ("evidence", "upstream"):
            if isinstance(s.get(key), list):
                result[key + "_count"] = len(s[key])
    emit({**result, "rework": rework(s), "recorded_preset": preset})
    if args.action in ("resume", "check-gate"):
        reconcile(s, args.root.resolve(), args.action == "check-gate")
        print("Recorded references consistent. Verify current ownership, review history and authority.",
              file=sys.stderr)
    return 0


def file_digest(path):
    require(path.is_file(), "expected regular file")
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def brief(args):
    """Summarize receipts without interpreting a test log or approving a gate."""
    pattern = r"[0-9a-fA-F]{64}"
    require(len(args.candidate) == 1 and re.fullmatch(pattern, args.candidate[0]),
            "provide exactly one candidate SHA-256")
    candidate = args.candidate[0].lower()
    root = None
    if args.evidence_root:
        from receipt_files import checked_root, verify_reference
        require(len(args.evidence_root) == 1, "expected a single evidence root")
        root = checked_root(args.evidence_root[0])
    rows = {}
    for key in args.expect_check:
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", key) and key not in rows,
                "expected distinct check IDs")
        rows[key] = {"check": key, "status": "MISSING", "sha256": None}
    for path in args.reports:
        require(path.is_file(), "expected regular receipt file")
        data = path.read_bytes()
        obj = evidence.decode_json(data.decode("utf-8-sig"))
        require(isinstance(obj, dict), "expected receipt object")
        revision, key, status = (obj.get(k) for k in ("candidate", "check", "status"))
        require(isinstance(revision, str) and revision.lower() == candidate, "candidate mismatch")
        require(isinstance(key, str) and key in rows, "unexpected check")
        require(rows[key]["status"] == "MISSING", "duplicate check")
        require(status in ("PASS", "FAIL", "BLOCKED", "NOT_RUN"), "invalid status")
        if root is not None:
            try:
                rows[key]["reference_sha256"] = verify_reference(root, obj)
            except (ValueError, OSError) as exc:
                raise ValueError(f"check {key}: original could not be verified: {exc}") from exc
        rows[key].update(status=status, sha256=sha(data))
    result = {"candidate": candidate, "checks": list(rows.values())}
    if args.returned:
        require(len(args.returned) == 1, "expected one completed review")
        expected, path = args.returned[0]
        require(re.fullmatch(pattern, expected), "expected review SHA-256")
        if file_digest(Path(path)) != expected.lower():
            raise Mismatch("review differs from returned SHA-256")
        result["review_sha256"] = expected.lower()
    emit(result)
    return int(any(row["status"] != "PASS" for row in rows.values()))


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["resources"]:
        import resources
        return resources.main(args[1:])
    if args[:1] == ["batch"]:
        import batch
        return batch.main(args[1:])
    if args[:1] == ["check-evidence"]:
        return evidence.main(args[1:])
    if args[:1] == ["metrics"]:
        import metrics
        return metrics.main(args[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("resources", help="check parallel disk budgets and sample available memory")
    sub.add_parser("batch", help="check calibration or acceptance receipts against original records")
    sub.add_parser("check-evidence", help="delegate to check_evidence.py")
    sub.add_parser("metrics", help="summarize task measurements and optional --review details")
    p = sub.add_parser("scenarios", help="compare planned paths with reported runs", allow_abbrev=False)
    p.add_argument("--plan", action="append", required=True, type=Path, metavar="FILE",
                   help="JSON plan for a single candidate")
    p.add_argument("--actual", action="append", type=Path, metavar="FILE",
                   help="JSON results for this plan (omit to list gaps)")
    p = sub.add_parser("brief", help="summarize test receipts and flag gaps", allow_abbrev=False)
    p.add_argument("--candidate", action="append", required=True, metavar="SHA256")
    p.add_argument("--expect-check", action="append", required=True, metavar="ID")
    p.add_argument("--returned", action="append", nargs=2, metavar=("SHA256", "REVIEW"))
    p.add_argument("--evidence-root", type=Path, action="append", metavar="DIR",
                   help="require each supplied receipt to match an original file below DIR")
    p.add_argument("reports", nargs="*", type=Path)
    for action in ("status", "resume", "report", "rework", "check-gate"):
        p = sub.add_parser(action)
        p.add_argument("--run", type=Path, required=True)
        if action in ("status", "resume"):
            p.add_argument("--compact", action="store_true", help="show a short recovery record")
        if action in ("resume", "check-gate"):
            p.add_argument("--root", type=Path, required=True)
    for action in ("freeze", "verify-snapshot"):
        p = sub.add_parser(action)
        p.add_argument("--root", type=Path, required=True)
        p.add_argument("--revision", required=True)
        if action == "freeze":
            p.add_argument("--scope", action="append", required=True)
            for opt in ("absent", "replay"):
                p.add_argument("--" + opt, action="append", default=[])
        else:
            p.add_argument("--manifest", type=Path, required=True)
            p.add_argument("--sha256", required=True)
    p = sub.add_parser("delta", help="compare two digest-pinned freeze manifests", allow_abbrev=False)
    for name in ("--before", "--after"):
        p.add_argument(name, action="append", required=True, nargs=2, metavar=("SHA256", "MANIFEST"))
    p.add_argument("--expect-modified", action="append", default=[], metavar="RELATIVE_PATH")
    p = sub.add_parser("index")
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument("--matrix", type=Path, required=True)
    p.add_argument("--section", required=True)
    opt = parser.parse_args(args)
    try:
        if opt.action == "scenarios":
            import scenarios
            require(len(opt.plan) == 1 and len(opt.actual or []) <= 1,
                    "supply one --plan and at most one --actual")
            report, code = scenarios.check(opt.plan[0], opt.actual[0] if opt.actual else None)
            emit(report)
            return code
        if opt.action == "delta":
            return delta(opt)
        if opt.action == "brief":
            return brief(opt)
        if opt.action == "index":
            emit(evidence.table_index(opt.spec.read_bytes(), opt.matrix.read_bytes(), opt.section))
        elif opt.action == "freeze":
            emit(snapshot(opt.root.resolve(), opt.revision, opt.scope, opt.absent, opt.replay))
        elif opt.action == "verify-snapshot":
            count = verified(opt.root.resolve(), opt.revision, opt.manifest, opt.sha256)
            print(f"{count} file(s) match the recorded scope and revision.")
        else:
            return show_state(opt)
    except Mismatch as exc:
        print(f"Check required: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    evidence.configure_utf8_output()
    sys.exit(main())
