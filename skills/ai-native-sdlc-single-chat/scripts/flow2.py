"""Local helpers. Never dispatch, execute project commands or grant approval."""
import argparse, hashlib, json, sys, subprocess
from pathlib import Path
from datetime import datetime, timezone

def main():
    args=sys.argv[1:]
    aliases={"snapshot":"freeze","resume":"resume"}
    if args and args[0] in aliases:
        return subprocess.call([sys.executable,"-B",str(Path(__file__).with_name("sdlc.py")),aliases[args[0]],*args[1:]])
    p=argparse.ArgumentParser(description="snapshot/resume delegate to sdlc.py. diff OLD NEW; verify REPORT...; note RUN SHA256 TEXT")
    p.add_argument("action",choices=["diff","verify","note"])
    p.add_argument("values",nargs="+")
    a=p.parse_args()
    def load(path):
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if a.action=="diff":
        old,new=a.values
        x,y=load(old),load(new)
        if x["scope"]!=y["scope"] or x["absent"]!=y["absent"] or x["replay"]!=y["replay"]:
            p.error("scope, deletion or replay changed: review manually")
        x,y=x["files"],y["files"]
        changed={k:"added" if k not in x else "deleted" if k not in y else "modified" for k in sorted(x.keys()|y.keys()) if x.get(k)!=y.get(k)}
        print(json.dumps(changed))
        return int(bool(changed))
    if a.action=="verify":
        failed=False
        candidate=None
        for path in a.values:
            try:
                r=load(path)
                ok=isinstance(r,dict) and r.get("status")=="PASS" and isinstance(r.get("candidate"),str) and bool(r["candidate"].strip()) and bool(r.get("check"))
                if ok:
                    if candidate is None: candidate=r["candidate"]
                    ok=r["candidate"]==candidate
            except (ValueError,OSError):
                ok=False
            print(json.dumps([path,"PASS" if ok else "INCOMPLETE"]))
            failed |= not ok
        return int(failed)
    path,digest,text=a.values
    f=Path(path)
    if f.name!="run.md" or f.is_symlink() or not text.strip() or len(text)>500 or not text.isprintable():
        p.error("expected regular run.md and one short printable note")
    with f.open("r+b") as h:
        data=h.read()
        data.decode("utf-8-sig")
        if hashlib.sha256(data).hexdigest()!=digest.lower():
            p.error("stale record")
        nl=b"\r\n" if b"\r\n" in data else b"\n"
        h.write((b"" if data.endswith(b"\n") else nl)+("- "+datetime.now(timezone.utc).isoformat()+" · "+text).encode()+nl)
    return 0

if __name__=="__main__":
    sys.exit(main())
