import hashlib,json,subprocess,sys,tempfile,unittest
from pathlib import Path

class Flow(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d=Path(t.name)
    def call(self,rc,*args):
        cmd=[sys.executable,"-B",str(Path(__file__).resolve().with_name("flow2.py")),*args]
        r=subprocess.run(cmd,cwd=self.d,capture_output=True)
        self.assertEqual(r.returncode,rc,r.stderr)
        return r.stdout
    def test_note(self):
        f=self.d/"run.md"
        f.write_bytes(b"original")
        sha=hashlib.sha256(f.read_bytes()).hexdigest()
        self.call(0,"note",f,sha,"progress")
        self.call(2,"note",f,sha,"duplicate")
        self.assertTrue(f.read_bytes().startswith(b"original"))
        self.assertNotIn(b"duplicate",f.read_bytes())
    def test_receipts(self):
        for version,status,rc in [("a","PASS",0),("a","FAIL",1),("b","PASS",1)]:
            for name,v,s in [("one","a","PASS"),("two",version,status)]:
                (self.d/name).write_text(json.dumps(dict(candidate=v,status=s,check=name)))
            self.call(rc,"verify","one","two")
        self.call(1,"verify","one","missing")
    def test_diff(self):
        for name in ["a","b"]:
            (self.d/"source").write_text(name)
            (self.d/name).write_bytes(self.call(0,"snapshot","--root",".","--revision",name,"--scope","source"))
        self.call(0,"diff","a","a")
        self.assertEqual(json.loads(self.call(1,"diff","a","b")),{"source":"modified"})
        self.call(0,"resume","--help")
