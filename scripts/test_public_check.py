"""Run with: python3 scripts/test_public_check.py   (all names here are made up)"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("public_check.py")


class PublicCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.com")
        self.commit("base.md", "start\n")
        files = {"terms.txt": "# comment\nacme widgets\nzed\nclearedco\n", "sites.json": '{"victim.example": {}}',
                 "allow.txt": "clearedco\nhushname\n", "never.txt": "hushname\n"}
        for name, text in files.items():
            (self.tmp / name).write_text(text)
        for key, name in (("list", "terms.txt"), ("list", "sites.json"), ("allow", "allow.txt"), ("never", "never.txt")):
            self.git("config", "--add", "publiccheck." + key, str(self.tmp / name))
        self.run_ok("python3", str(SCRIPT), "install")

    def run_cmd(self, *cmd, **kw):
        return subprocess.run(cmd, cwd=kw.pop("cwd", self.repo), env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True, **kw)

    def run_ok(self, *cmd):
        r = self.run_cmd(*cmd)
        self.assertEqual(r.returncode, 0, r.stdout)
        return r.stdout

    def git(self, *args):
        return self.run_ok("git", *args)

    def commit(self, name, text, msg="update", cwd=None):
        cwd = cwd or self.repo
        (cwd / name).write_text(text)
        self.run_cmd("git", "add", "-A", cwd=cwd)
        return self.run_cmd("git", "commit", "-m", msg, cwd=cwd)

    def blocked(self, r):
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("BLOCKED", r.stdout)

    def test_blocks_listed_terms_and_domains(self):
        self.blocked(self.commit("a.md", "We saw Acme Widgets\n"))
        self.blocked(self.commit("a.md", "https://shop.victim.example/x\n"))

    def test_short_term_inside_a_word_passes(self):
        self.assertEqual(self.commit("a.md", "amazed\n").returncode, 0)

    def test_allowed_term_passes(self):
        self.assertEqual(self.commit("a.md", "Clearedco\n").returncode, 0)

    def test_never_matches_inside_words_and_beats_allow(self):
        self.blocked(self.commit("a.md", "xHushNameEurope\n"))

    def test_blocks_message_file_name_and_branch(self):
        self.blocked(self.commit("a.md", "fine\n", "fix for hushname"))
        self.blocked(self.commit("hushname.md", "fine\n"))
        self.git("rm", "-qf", "--cached", "hushname.md")
        (self.repo / "hushname.md").unlink()
        self.git("checkout", "-q", "-b", "fix/hushname")
        self.blocked(self.commit("a.md", "fine\n"))

    def test_line_that_looks_like_a_diff_header_is_scanned(self):
        self.blocked(self.commit("a.md", "++ hushname\n"))

    def test_removing_a_term_passes(self):
        (self.repo / "a.md").write_text("hushname\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "old")
        self.assertEqual(self.commit("a.md", "gone\n").returncode, 0)

    def test_merge_ignores_what_the_other_side_already_had(self):
        self.git("checkout", "-q", "-b", "side")
        (self.repo / "old.md").write_text("zed\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "old")
        self.git("checkout", "-q", "main")
        self.commit("b.md", "b\n")
        self.git("merge", "-q", "--no-commit", "side")
        self.assertEqual(self.run_cmd("git", "commit", "-m", "merge").returncode, 0)

    def test_merge_still_blocks_a_new_term(self):
        self.git("checkout", "-q", "-b", "side")
        self.commit("c.md", "c\n")
        self.git("checkout", "-q", "main")
        self.commit("b.md", "b\n")
        self.git("merge", "-q", "--no-commit", "side")
        self.blocked(self.commit("d.md", "zed\n"))

    def test_covers_worktrees(self):
        self.git("worktree", "add", "-q", "-b", "wt", str(self.tmp / "wt"))
        self.blocked(self.commit("a.md", "zed\n", cwd=self.tmp / "wt"))

    def test_missing_list_blocks(self):
        (self.tmp / "terms.txt").unlink()
        r = self.commit("a.md", "fine\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("can't read", r.stdout)

    def test_unconfigured_warns_but_passes(self):
        for key in ("list", "allow", "never"):
            self.git("config", "--unset-all", "publiccheck." + key)
        r = self.commit("a.md", "fine\n")
        self.assertEqual(r.returncode, 0)
        self.assertIn("NOT checked", r.stdout)

    def test_reports_new_domains(self):
        r = self.commit("a.md", "see unknown-shop.com and notes.md\n")
        self.assertEqual(r.returncode, 0)
        self.assertIn("unknown-shop.com", r.stdout)
        self.assertNotIn("  notes.md", r.stdout)
        self.assertNotIn("new to this repo", self.commit("a.py", "os.path\n").stdout)
        self.blocked(self.commit("a.py", "x = 'zed'\n"))

    def test_text_from_stdin(self):
        r = self.run_cmd("python3", str(SCRIPT), "text", "-", input="PR about zed\n")
        self.blocked(r)

    def text(self, text):
        return self.run_cmd("python3", str(SCRIPT), "text", "-", input=text)

    def test_separators_match_each_other(self):
        for text in ("acme-widgets", "acme_widgets", "Acme  Widgets", "by Acme\nWidgets today", "fix/zed_report"):
            self.blocked(self.text(text + "\n"))
        self.assertIn("line:2:", self.text("fine\nby Acme\nWidgets\n").stdout)
        self.assertEqual(self.text("acmewidgets amazed zed1\n").returncode, 0)
        self.blocked(self.commit("a.md", "by Acme\nWidgets\n"))
        self.git("rm", "-qf", "--cached", "a.md")
        self.blocked(self.commit("acme-widgets.md", "fine\n"))

    def test_allow_matches_whatever_the_separator(self):
        (self.tmp / "allow.txt").write_text("acme-widgets\n")
        self.assertEqual(self.text("Acme Widgets\n").returncode, 0)

    def test_lists_with_a_bom_or_names_as_keys(self):
        (self.tmp / "terms.txt").write_bytes(b"\xef\xbb\xbffirstterm\n")
        (self.tmp / "sites.json").write_text('{"victim.example": {}, "shop.xn--p1ai": {}, "plainname": {}}')
        for term in ("firstterm", "shop.xn--p1ai", "plainname"):
            self.blocked(self.text(term + "\n"))

    def test_empty_or_malformed_list_blocks_but_empty_allow_is_fine(self):
        (self.tmp / "allow.txt").write_text("")
        self.assertEqual(self.text("fine\n").returncode, 0)
        for name, bad in (("terms.txt", "# none\n"), ("never.txt", ""), ("sites.json", "{}"), ("sites.json", '["a"]')):
            good = (self.tmp / name).read_text()
            (self.tmp / name).write_text(bad)
            self.assertNotEqual(self.text("fine\n").returncode, 0, (name, bad))
            (self.tmp / name).write_text(good)

    def test_text_is_scanned_below_scissors_and_in_headings(self):
        self.blocked(self.text("ok\n# ------------------------ >8 ------------------------\nzed\n"))
        self.blocked(self.text("# zed\n"))

    def edited(self, first_line, *args, **config):
        """Commit through an editor that puts first_line above git's template."""
        editor = self.tmp / "editor.py"
        editor.write_text("import sys\np = sys.argv[1]\nt = open(p).read()\nopen(p, 'w').write(%r + '\\n' + t)\n" % first_line)
        self.env["GIT_EDITOR"] = "python3 '%s'" % editor
        for k, v in config.items():
            self.git("config", k.replace("_", "."), v)
        n = len(list(self.repo.iterdir()))
        (self.repo / ("f%d.md" % n)).write_text("fine\n")
        self.git("add", "f%d.md" % n)
        return self.run_cmd("git", "commit", *args)

    def test_only_discarded_comments_are_skipped(self):
        (self.repo / "zed.txt").write_text("untracked, so git lists it in the template\n")
        self.assertEqual(self.edited("fine").returncode, 0)
        self.assertEqual(self.edited("fine", "-v").returncode, 0)
        self.assertEqual(self.edited("fine", "--cleanup=scissors").returncode, 0)
        self.blocked(self.edited("about zed"))
        self.blocked(self.edited("# zed", "--cleanup=scissors"))
        self.blocked(self.edited("fine", "--cleanup=whitespace"))
        self.assertEqual(self.edited("fine", core_commentChar=";").returncode, 0)
        self.blocked(self.edited("# zed"))

    def test_message_without_an_editor_is_scanned_whole(self):
        self.blocked(self.commit("a.md", "a\n", "ok\n\n# ------------------------ >8 ------------------------\nzed"))
        self.blocked(self.commit("a.md", "a\n", "ok\n\n# zed"))

    def test_automatic_merge(self):
        self.git("checkout", "-q", "-b", "side")
        (self.repo / "old.md").write_text("zed\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "old")
        self.git("checkout", "-q", "main")
        self.commit("b.md", "b\n")
        self.git("checkout", "-q", "-b", "fix/zed")
        self.blocked(self.run_cmd("git", "merge", "--no-edit", "-m", "merge", "side"))
        self.git("merge", "--abort")
        self.git("checkout", "-q", "main")
        self.git("merge", "--no-edit", "-m", "merge", "side")  # the other side already had the name
        self.assertTrue((self.repo / "old.md").exists())

    def test_git_am(self):
        def patch(text, msg):
            self.git("checkout", "-q", "-B", "side", "main")
            (self.repo / "p.md").write_text(text)
            self.git("add", "p.md")
            self.git("commit", "-q", "--no-verify", "-m", msg)
            (self.tmp / "p.patch").write_text(self.git("format-patch", "-1", "--stdout"))
            self.git("checkout", "-q", "main")
            return self.run_cmd("git", "am", str(self.tmp / "p.patch"))
        self.blocked(patch("zed\n", "fine"))
        self.git("am", "--abort")
        self.blocked(patch("fine\n", "about zed"))
        self.git("am", "--abort")
        self.assertEqual(patch("fine\n", "fine").returncode, 0)

    def test_reports_url_and_email_hosts_and_binaries(self):
        r = self.commit("a.md", "contact@mail-shop.com https://customer.sh/x //cdn-new.zip/y build.sh a.md\n")
        for host in ("mail-shop.com", "customer.sh", "cdn-new.zip"):
            self.assertIn(host, r.stdout)
        self.assertNotIn("build.sh", r.stdout)
        self.assertIn("in-code.com", self.commit("a.py", "u = 'https://in-code.com'\n").stdout)
        (self.repo / "caf\u00e9.png").write_bytes(b"\0\1\2")
        self.git("add", "-A")
        self.assertIn("caf\u00e9.png", self.run_cmd("git", "commit", "-m", "image").stdout)

    def test_relative_hooks_path_is_refused(self):
        self.git("config", "core.hooksPath", ".githooks")
        r = self.run_cmd("python3", str(SCRIPT), "install")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("relative", r.stdout)
        self.assertFalse((self.repo / ".githooks").exists())

    def test_keeps_an_existing_hook(self):
        hook = self.repo / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\necho mine\n")
        self.assertNotEqual(self.run_cmd("python3", str(SCRIPT), "install").returncode, 0)
        self.assertIn("mine", hook.read_text())


if __name__ == "__main__":
    unittest.main()
