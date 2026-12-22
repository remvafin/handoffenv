import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from handoffenv.core import python_uses, js_uses, compose_uses, scan
from handoffenv.cli import main


class ScannerTests(unittest.TestCase):
    def test_python_aliases_and_defaults(self):
        source = """import os as operating
from os import getenv as env, environ as e
env("TOKEN")
operating.environ.get("URL", "private")
e["DATABASE_URL"]
e["SET_ONLY"] = "secret"
env(dynamic_key)
# env("COMMENT")
"""
        self.assertEqual({u.name for u in python_uses(source, "app.py")}, {"TOKEN", "URL", "DATABASE_URL"})

    def test_js_literals_and_comments(self):
        source = """// process.env.COMMENT
/* process.env.OTHER */
const a = process.env.API_KEY;
const b = process.env['DATABASE_URL'];
const c = import.meta.env.VITE_URL;
const d = Deno.env.get("DENO_KEY");
const s = "process.env.NOT_REAL";
process.env[dynamic];
"""
        self.assertEqual({u.name for u in js_uses(source, "app.ts")}, {"API_KEY", "DATABASE_URL", "VITE_URL", "DENO_KEY"})

    def test_compose(self):
        src = "image: app:${TAG:-latest}\n# ${COMMENT}\ncommand: $${ESCAPED}\n"
        self.assertEqual({u.name for u in compose_uses(src, "compose.yml")}, {"TAG"})

    def test_exact_locations(self):
        self.assertEqual(js_uses("\n// comment\nprocess.env.API_KEY", "test.ts")[0].line, 3)

    def test_skip_vendor_excludes_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"node_modules").mkdir()
            (root/"node_modules"/"a.js").write_text("process.env.VENDOR")
            (root/"a.js").write_text("process.env.EXCLUDE")
            (root/"b.py").write_text("import os\nos.getenv('YES')")
            (root/"link.py").symlink_to(root/"b.py")
            uses, warnings = scan(root, ["a.js"])
            self.assertEqual([(u.name, u.path) for u in uses], [("YES", "b.py")])
            self.assertFalse(warnings)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root/"app.js").write_text("process.env.API_KEY; process.env.NODE_ENV; process.env['DATABASE_URL']")
        (self.root/".env.example").write_text("API_KEY=DO_NOT_PRINT_ME\nSTALE=ANOTHER_PRIVATE_VALUE\n")
        (self.root/".env").write_text("DATABASE_URL=DO_NOT_READ_ME\n")

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_json_and_exit_code_no_values(self):
        code, out, err = self.call("check", str(self.root), "--format", "json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["missing"], ["DATABASE_URL"])
        self.assertEqual(data["unused"], ["STALE"])
        self.assertEqual(data["locations"], [{"name":"DATABASE_URL", "path": "app.js", "line": 1}])
        for secret in ["DO_NOT_PRINT_ME", "ANOTHER_PRIVATE_VALUE", "DO_NOT_READ_ME"]:
            self.assertNotIn(secret, out + err)

    def test_template_blank_and_deterministic(self):
        code, out, _ = self.call("template", str(self.root))
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[1:], ["API_KEY=", "DATABASE_URL="])

    def test_ignore_and_strict(self):
        self.assertEqual(self.call("check", str(self.root), "--ignore", "DATABASE_*")[0], 0)
        self.assertEqual(self.call("check", str(self.root), "--ignore", "DATABASE_*", "--strict")[0], 1)

    def test_duplicate(self):
        (self.root/".env.example").write_text("API_KEY=\nDATABASE_URL=\nAPI_KEY=\n")
        self.assertEqual(self.call("check", str(self.root))[0], 1)

    def test_missing_example(self):
        (self.root/".env.example").unlink()
        self.assertEqual(self.call("check", str(self.root))[0], 2)

    def test_parse_warning_strict(self):
        (self.root/".env.example").write_text("API_KEY=\nDATABASE_URL=\n")
        (self.root/"broken.py").write_text("invalid python !")
        code, out, _ = self.call("check", str(self.root), "--strict")
        self.assertEqual(code, 2)
        self.assertIn("syntax error", out)
