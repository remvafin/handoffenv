import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from handoffenv.cli import main

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root/"main.ts").write_text("process.env.DATABASE_URL; process.env.NEXT_PUBLIC_STRIPE_SECRET_KEY; process.env.NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY;")
        (self.root/".env.example").write_text("NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY=not-a-real-key\nNEXT_PUBLIC_STRIPE_SECRET_KEY=DO_NOT_PRINT\n")
    def tearDown(self): self.tmp.cleanup()
    def report(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["audit",str(self.root),"--format","json",*args])
        return code,json.loads(out.getvalue()),out.getvalue()
    def test_missing_and_exposure(self):
        code, report, raw = self.report()
        self.assertEqual(code,1)
        self.assertEqual(report["blank_template_additions"], ["DATABASE_URL="])
        warnings = [x for x in report["findings"] if x["code"] == "POTENTIALLY_PUBLIC_SECRET_NAME"]
        self.assertEqual([x["key"] for x in warnings],["NEXT_PUBLIC_STRIPE_SECRET_KEY"])
        self.assertNotIn("DO_NOT_PRINT",raw)
        self.assertNotIn("not-a-real-key",raw)
    def test_unavailable_template(self):
        (self.root/".env.example").unlink()
        code, rpt, _ = self.report()
        self.assertEqual(code,1)
        self.assertFalse(rpt["template_available"])
        self.assertEqual(len(rpt["blank_template_additions"]),3)
    def test_review_not_error_unless_strict(self):
        with (self.root/".env.example").open("a") as out: out.write("DATABASE_URL=\n")
        self.assertEqual(self.report()[0],0)
        self.assertEqual(self.report("--strict")[0],1)
    def test_tracked_env_paths_only(self):
        subprocess.run(["git","init","-q",str(self.root)],check=True)
        (self.root/".env").write_text("TOKEN=NEVER_PRINT_ACTUAL_ENV")
        subprocess.run(["git","-C",str(self.root),"add",".env",".env.example"],check=True)
        _, rpt, raw = self.report()
        self.assertEqual(rpt["git_tracking_check"],"checked")
        tracked=[x["path"] for x in rpt["findings"] if x["code"]=="TRACKED_ENV_FILE"]
        self.assertEqual(tracked,[".env"])
        self.assertNotIn("NEVER_PRINT_ACTUAL_ENV",raw)
    def test_ignored_keys(self):
        _,rpt,_=self.report("--ignore","DATABASE_URL")
        self.assertEqual(rpt["blank_template_additions"],[])
    def test_audit_never_edits_file(self):
        before=(self.root/".env.example").read_bytes()
        self.report()
        self.assertEqual(before,(self.root/".env.example").read_bytes())
    def test_safe_clean_report(self):
        (self.root/"main.ts").write_text("process.env.PUBLIC_URL")
        (self.root/".env.example").write_text("PUBLIC_URL=\n")
        code,rpt,_=self.report()
        self.assertEqual(code,0)
        self.assertEqual(rpt["status"],"no_findings")
