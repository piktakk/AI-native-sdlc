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
    print(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True))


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
    blocks = SECTION.findall(text)
    require(len(blocks) == 1 and text.count(MARK + "sdlc-state") == 1,
            "need one sdlc-state block; for legacy records use status")
    state = json.loads(blocks[0], object_pairs_hook=evidence.unique_object)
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


def show_state(args):
    text = args.run.read_text(encoding="utf-8-sig")
    if args.action == "status" and MARK + "sdlc-state" not in text:
        # Legacy free text is only a locator. Never infer permissions or gate status.
        print("Legacy excerpt; verify original records before resuming.")
        print("\n".join(text.splitlines()[:16])[:2000])
        return
    s = parse_state(text)
    if args.action == "rework":
        emit(rework(s))
        return
    preset = recorded_preset(s)
    if args.action == "report":
        keys = ("task", "endpoint", "gate", "slice", "candidate", "status", "delivered",
                "development", "acceptance", "release", "unverified", "decision", "next_action")
        emit({**{k: s.get(k, "未记录") for k in keys}, "recorded_preset": preset})
        return
    emit({**{k: v for k, v in s.items() if k != "accepted_rework"},
          "rework": rework(s), "recorded_preset": preset})
    if args.action in ("resume", "check-gate"):
        reconcile(s, args.root.resolve(), args.action == "check-gate")
        print("Recorded references consistent. Verify current ownership, review history and authority.")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["check-evidence"]:
        return evidence.main(args[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("check-evidence", help="delegate to check_evidence.py")
    for action in ("status", "resume", "report", "rework", "check-gate"):
        p = sub.add_parser(action)
        p.add_argument("--run", type=Path, required=True)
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
    p = sub.add_parser("index")
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument("--matrix", type=Path, required=True)
    p.add_argument("--section", required=True)
    opt = parser.parse_args(args)
    try:
        if opt.action == "index":
            emit(evidence.table_index(opt.spec.read_bytes(), opt.matrix.read_bytes(), opt.section))
        elif opt.action == "freeze":
            emit(snapshot(opt.root.resolve(), opt.revision, opt.scope, opt.absent, opt.replay))
        elif opt.action == "verify-snapshot":
            count = verified(opt.root.resolve(), opt.revision, opt.manifest, opt.sha256)
            print(f"{count} file(s) match the recorded scope and revision.")
        else:
            show_state(opt)
    except Mismatch as exc:
        print(f"Check required: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
