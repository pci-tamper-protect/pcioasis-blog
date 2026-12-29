"""Run with: python3 scripts/test_public_check_config.py   (uses a fake gcloud; all names are made up)"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
FAKE = '''#!/bin/sh
# Stores the object in $STORE/data and its generation in $STORE/gen.
shift
case "$1" in
  objects) [ -f "$STORE/gen" ] || { echo "not found" >&2; exit 1; }; cat "$STORE/gen"
           [ -f "$STORE/race" ] && { rm "$STORE/race"; echo 99 > "$STORE/gen"; }; exit 0 ;;
  cat) cat "$STORE/data" ;;
  cp) now=$(cat "$STORE/gen" 2>/dev/null || echo 0)
      [ "$4" = "--if-generation-match=$now" ] || { echo "precondition failed" >&2; exit 1; }
      cat > "$STORE/data"; echo $((now + 1)) > "$STORE/gen" ;;
esac
'''


class Config(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        fake = self.tmp / "gcloud"
        fake.write_text(FAKE)
        fake.chmod(0o755)
        self.local = self.tmp / "local" / "config.json"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(PATH="%s:%s" % (self.tmp, os.environ["PATH"]), STORE=str(self.tmp), PYTHONDONTWRITEBYTECODE="1",
                        GIT_CONFIG_GLOBAL=str(self.tmp / "gitconfig"), GIT_CONFIG_SYSTEM=os.devnull)
        (self.tmp / "gitconfig").write_text('[publiccheck]\n\tbucket = b\n\tconfig = "%s"\n' % self.local)

    def run_py(self, script, *args, **kw):
        return subprocess.run(["python3", str(SCRIPTS / script), *args], cwd=str(self.tmp), env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, **kw)

    def cfg(self, *args):
        return self.run_py("public_check_config.py", *args)

    def check(self, text):
        return self.run_py("public_check.py", "text", "-", input=text)

    def test_round_trip_and_enforcement(self):
        self.assertEqual(self.cfg("init").returncode, 0)
        self.assertEqual(self.cfg("add", "block", "Acme", "zed").returncode, 0)
        self.cfg("add", "never", "hush")
        self.cfg("add", "allow", "zed", "hush")
        self.assertEqual(self.local.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.check("acme").returncode, 1)
        self.assertEqual(self.check("zed").returncode, 0)
        self.assertEqual(self.check("xHushx").returncode, 1)
        self.cfg("remove", "block", "acme")
        self.assertEqual(self.check("acme").returncode, 0)

    def test_init_does_not_overwrite(self):
        self.cfg("init")
        self.cfg("add", "block", "acme")
        self.assertNotEqual(self.cfg("init").returncode, 0)
        self.assertIn("acme", self.cfg("show", "block").stdout)

    def test_concurrent_change_is_not_overwritten(self):
        self.cfg("init")
        before = (self.tmp / "data").read_text()
        (self.tmp / "race").write_text("")
        r = self.cfg("add", "block", "acme")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("precondition", r.stdout)
        self.assertEqual((self.tmp / "data").read_text(), before)

    def test_damaged_remote_keeps_the_local_copy(self):
        self.cfg("init")
        self.cfg("add", "never", "hush")
        for bad in ("", "[]", '{"block": [], "allow": []}', '{"block": [""], "allow": [], "never": []}'):
            (self.tmp / "data").write_text(bad)
            self.assertNotEqual(self.cfg("pull").returncode, 0, bad)
        self.assertEqual(json.loads(self.local.read_text())["never"], ["hush"])

    def test_missing_or_damaged_local_copy_blocks(self):
        self.assertNotEqual(self.check("fine").returncode, 0)
        self.local.parent.mkdir()
        self.local.write_text("{}")
        self.assertNotEqual(self.check("fine").returncode, 0)

    def test_old_local_copy_warns(self):
        self.cfg("init")
        os.utime(str(self.local), (0, 0))
        self.assertIn("days old", self.check("fine").stdout)

    def test_add_from_file(self):
        self.cfg("init")
        (self.tmp / "sites.json").write_text('{"shop.example": {}, "plain name": {}}')
        self.cfg("add", "block", "--from", str(self.tmp / "sites.json"))
        self.assertEqual(self.cfg("show", "block").stdout.splitlines(), ["plain name", "shop.example"])


if __name__ == "__main__":
    unittest.main()
