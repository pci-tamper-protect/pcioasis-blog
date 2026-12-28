#!/usr/bin/env python3
"""Check that nothing private is about to be published. This repository is PUBLIC.

Permitted here: company names already cleared for publication, IoCs and TTPs.
Commits, branch names, draft PRs, and PR text and its edit history are all readable by anyone.

  scripts/public_check.py install       install the git hooks
  scripts/public_check.py staged        check the staged changes, file names and branch name
  scripts/public_check.py message FILE  check a commit message, minus what git is about to discard
  scripts/public_check.py text FILE     check any text, such as a PR body ("-" for stdin)

The terms to block are private, so they must never be committed here. They live in a private bucket;
scripts/public_check_config.py reads and writes them and keeps the local copy this script uses.
You can also point git at more private files (settings are local to your clone and shared by its
worktrees):

  git config --add publiccheck.list  /path/to/terms.txt    one term per line, "#" for comments
  git config --add publiccheck.list  /path/to/sites.json   object whose keys are domains or names
  git config --add publiccheck.allow /path/to/allow.txt    listed terms cleared for publication
  git config --add publiccheck.never /path/to/never.txt    blocked anywhere, even inside a word;
                                                           the allow file can't override these

Spaces, hyphens, underscores and line breaks inside a term match each other. Git runs no hook for
cherry-pick and most rebases, so those commits aren't checked again.

A list only catches the names that are on it. New domains and binary files are printed for you to
look at, because the script can't tell whether they're cleared.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HOST = r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:xn--[a-z0-9-]*[a-z0-9]|[a-z]{2,})(?![\w-])"
DOMAIN = re.compile(r"(?<![\w.@-])" + HOST, re.I)
# In a URL or an email address, the host is a domain whatever it ends in.
EXPLICIT = re.compile(r"(?:(?<![\w:/])//(?:[^\s/@]*@)?|\w://(?:[^\s/@]*@)?|[\w.+-]@)(" + HOST + ")", re.I)
NOT_TLD = {"md", "js", "py", "html", "css", "json", "svg", "png", "jpg", "jpeg", "gif", "webp", "toml",
           "yml", "yaml", "txt", "xml", "sh", "csv", "php", "jsp", "gz", "zip", "pdf", "ts", "lock"}

LISTS = ("block", "allow", "never")
STALE_DAYS = 7
SEPARATOR = re.compile(r"[\s_\-\u2010-\u2015]+")
CUT = " ------------------------ >8 ------------------------\n"
CODE = (".py", ".js", ".ts", ".sh")  # "os.path" looks like a domain; terms and URLs are still checked in these


def git(*args, check=True):
    r = subprocess.run(["git", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and r.returncode:
        sys.exit("public check: git %s failed: %s" % (args[0], r.stderr.decode("utf-8", "replace").strip()))
    return r.stdout.decode("utf-8", "replace")


def configured(key):
    return [Path(p).expanduser() for p in git("config", "--get-all", "publiccheck." + key, check=False).splitlines() if p]


def read_terms(path, may_be_empty=False):
    """A configured file that can't be read, or holds nothing, must block rather than pass everything."""
    try:
        text = path.read_text(encoding="utf-8-sig")
        if path.suffix == ".json":
            data = json.loads(text)
            if not isinstance(data, dict):
                raise ValueError("expected an object whose keys are the terms")
            terms = [k.strip() for k in data]
            if not all(terms):
                raise ValueError("it has an empty key")
        else:
            terms = [t.strip() for t in text.splitlines() if t.strip() and not t.strip().startswith("#")]
    except (OSError, ValueError) as e:
        sys.exit("public check: can't read %s (%s). Fix the file or its git config entry." % (path, e))
    if not terms and not may_be_empty:
        sys.exit("public check: no terms found in %s. Fix the file or its git config entry." % path)
    return terms


def parse_config(text, where):
    """All three lists must be present, so a damaged config can't quietly allow everything."""
    try:
        config = json.loads(text)
        lists = {k: config[k] for k in LISTS}
        if not all(isinstance(v, list) and all(isinstance(t, str) and t.strip() for t in v) for v in lists.values()):
            raise ValueError("each list must hold non-empty strings")
    except (ValueError, KeyError, TypeError) as e:
        sys.exit("public check: %s isn't a valid config (%r)." % (where, e))
    return lists


def shared_config():
    merged = {k: set() for k in LISTS}
    for path in configured("config"):
        try:
            text, age = path.read_text(encoding="utf-8-sig"), time.time() - path.stat().st_mtime
        except (OSError, ValueError) as e:
            sys.exit("public check: can't read %s (%s). Run scripts/public_check_config.py pull." % (path, e))
        for k, terms in parse_config(text, path).items():
            merged[k] |= {t.strip().lower() for t in terms}
        if age > STALE_DAYS * 86400:
            print("public check: the term lists are %d days old. Run scripts/public_check_config.py pull."
                  % (age // 86400), file=sys.stderr)
    return merged


def canonical(term):
    return SEPARATOR.sub(" ", term.strip().lower())


def pattern(terms):
    """Any separator matches any other, so "acme widgets" also finds acme-widgets and a wrapped line."""
    return "(?:" + "|".join(SEPARATOR.pattern.join(map(re.escape, t.split(" ")))
                            for t in sorted(terms, key=len, reverse=True)) + ")"


def matchers():
    listed, never, config = configured("list"), configured("never"), shared_config()
    if configured("config") and not config["block"] and not config["never"]:
        sys.exit("public check: the shared config holds no terms. Run scripts/public_check_config.py pull, or add some.")
    if not listed and not never and not configured("config"):
        print("public check: no private term lists configured, so names were NOT checked.\n"
              "  This repo is public. See scripts/public_check.py for setup.", file=sys.stderr)
    allow = {canonical(t) for p in configured("allow") for t in read_terms(p, may_be_empty=True)}
    allow |= {canonical(t) for t in config["allow"]}
    terms = {canonical(t) for p in listed for t in read_terms(p)} | {canonical(t) for t in config["block"]}
    nv = {canonical(t) for p in never for t in read_terms(p)} | {canonical(t) for t in config["never"]}
    out = []
    if nv:
        out.append(("never allowed", re.compile(pattern(nv), re.I)))
    if terms - allow:
        # Not inside a longer run of letters and digits, so a short term doesn't match in an ordinary word.
        out.append(("listed term", re.compile(r"(?<![^\W_])" + pattern(terms - allow) + r"(?![^\W_])", re.I)))
    return out


def scan(entries):
    """entries: (label, first line number or None, text)"""
    rx = matchers()
    return [(where if first is None else "%s:%d" % (where, first + text.count("\n", 0, m.start())),
             kind, " ".join(m.group(0).split()))
            for where, first, text in entries for kind, r in rx for m in r.finditer(text)]


def blocks(lines):
    """Join neighbouring added lines, so a name wrapped across two of them is found."""
    out = []
    for f, n, t in lines:
        if out and out[-1][0] == f and out[-1][1] + len(out[-1][2]) == n:
            out[-1][2].append(t)
        else:
            out.append((f, n, [t]))
    return [(f, n, "\n".join(ts)) for f, n, ts in out]


def added_lines(base):
    """(file, line number, text) for each line the index adds to base."""
    out, name, n = [], None, 0
    diff = git("-c", "core.quotePath=false", "diff", "--cached", "--unified=0", "--no-color", "--no-ext-diff",
               "--no-textconv", "--no-renames", "--src-prefix=a/", "--dst-prefix=b/", base)
    in_hunk = False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            in_hunk = False
        elif not in_hunk and line.startswith("+++ "):
            name = line[4:].rstrip("\t")
            name = name[2:] if name.startswith("b/") else name
        elif line.startswith("@@ "):
            in_hunk, n = True, int(re.search(r"\+(\d+)", line).group(1))
        elif in_hunk and line.startswith("+"):
            out.append((name, n, line[1:]))
            n += 1
    return out


def bases():
    head = git("rev-parse", "--verify", "-q", "HEAD", check=False).strip()
    if not head:
        return [git("hash-object", "-t", "tree", "/dev/null").strip()]
    heads = Path(git("rev-parse", "--git-path", "MERGE_HEAD").strip())
    merging = heads.read_text().split() if heads.exists() else []
    # pre-merge-commit runs before MERGE_HEAD is written, but git names the merged commits in the environment.
    merging = merging or [k[8:] for k in sorted(os.environ) if re.fullmatch(r"GITHEAD_[0-9a-f]{40,64}", k)]
    return [head] + merging


def staged():
    refs = bases()
    lines = added_lines(refs[0])
    files = set(git("diff", "--cached", "--name-only", "--no-renames", "--diff-filter=d", "-z", refs[0]).split("\0")) - {""}
    for ref in refs[1:]:  # in a merge, only what neither side already had
        seen = {(f, n) for f, n, _ in added_lines(ref)}
        lines = [x for x in lines if x[:2] in seen]
        files &= set(git("diff", "--cached", "--name-only", "--no-renames", "--diff-filter=d", "-z", ref).split("\0"))
    entries = blocks(lines) + [("file name", None, f) for f in sorted(files)]
    branch = git("symbolic-ref", "--short", "-q", "HEAD", check=False).strip()
    if branch:
        entries.append(("branch name", None, branch))
    hits = scan(entries)

    domains = {d.lower() for f, _, t in lines if not f.endswith(CODE) for d in DOMAIN.findall(t)
               if d.rsplit(".", 1)[1].lower() not in NOT_TLD}
    domains |= {d.lower() for _, _, t in lines for d in EXPLICIT.findall(t)}
    new = [d for d in sorted(domains) if subprocess.run(
        ["git", "grep", "-qiF", "-e", d, refs[0]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode]
    binary = [x.split("\t", 2)[2] for x in git("diff", "--cached", "--numstat", "--no-renames", "--diff-filter=d", "-z", refs[0])
              .split("\0") if x.startswith("-\t-\t") and x.split("\t", 2)[2] in files]
    if new:
        print("public check: domains new to this repo. Each must be an IoC or cleared for publication:\n  "
              + "\n  ".join(new[:40]) + ("\n  ... and %d more" % (len(new) - 40) if len(new) > 40 else ""), file=sys.stderr)
    if binary:
        print("public check: not scanned, look at these yourself:\n  " + "\n  ".join(binary), file=sys.stderr)
    return hits


def discarded_by_git(text):
    """Drop what git removes after an editor-based commit. When unsure, keep it, so it gets checked."""
    if os.environ.get("GIT_EDITOR") == ":":  # how git tells a hook that no editor was used
        return text
    char = "#"
    for line in git("config", "--get-regexp", r"^core\.comment(char|string)$", check=False).splitlines():
        char = line.partition(" ")[2]
    if not char or char == "auto":
        return text
    # A hook isn't told the command-line options, so read them from git's own command line.
    r = subprocess.run(["ps", "-o", "args=", "-p", str(os.getppid())], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    args = r.stdout.decode("utf-8", "replace")
    if r.returncode or not args.strip():
        return text
    modes = set(re.findall(r"\s--cl[a-z]*[= ](\w+)", args)) or {
        git("config", "--get", "commit.cleanup", check=False).strip() or "default"}
    verbose = re.search(r"\s(?:--verb[a-z]*|-[aeinopqsvz]*v[aeinopqsvz]*)(?=\s|$)", args) or git(
        "config", "--get", "commit.verbose", check=False).strip() not in ("", "false", "0", "no", "off")
    if modes == {"scissors"} or verbose:
        text = ("\n" + text).split("\n" + char + CUT, 1)[0][1:]
    if modes <= {"default", "strip"}:
        text = "\n".join("" if t.startswith(char) else t for t in text.split("\n"))
    return text


def message(path, from_git):
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8", errors="replace")
    return scan([("line", 1, discarded_by_git(text) if from_git else text)])


def install():
    path = git("config", "--type=path", "--get", "core.hooksPath", check=False).strip()
    if path and not os.path.isabs(path):
        sys.exit("public check: core.hooksPath is relative (%s), so each worktree would need its own hooks. "
                 "Nothing installed.\n  Set it to an absolute path, or unset it, then run install again." % path)
    hooks = Path(git("rev-parse", "--path-format=absolute", "--git-path", "hooks").strip())
    hooks.mkdir(parents=True, exist_ok=True)
    wanted = {"pre-commit": "staged", "pre-merge-commit": "staged", "commit-msg": 'message "$1"',
              "pre-applypatch": "staged", "applypatch-msg": 'text "$1"'}  # the last two are for git am
    marker = "# installed by scripts/public_check.py"
    for name in wanted:
        if (hooks / name).exists() and marker not in (hooks / name).read_text(errors="replace"):
            sys.exit("public check: %s already exists and isn't ours. Nothing installed." % (hooks / name))
    # A copy, so worktrees on branches without this script are covered too.
    shutil.copyfile(__file__, hooks / "public_check.py")
    for name, args in wanted.items():
        (hooks / name).write_text('#!/bin/sh\n%s\nexec python3 "$(dirname "$0")/public_check.py" %s\n' % (marker, args))
        (hooks / name).chmod(0o755)
    print("Installed %s in %s. Run install again after changing this script." % (", ".join(wanted), hooks))
    matchers()


def main(argv):
    if argv == ["install"]:
        return install()
    if argv == ["staged"]:
        hits = staged()
    elif len(argv) == 2 and argv[0] in ("message", "text"):
        hits = message(argv[1], from_git=argv[0] == "message")
    else:
        sys.exit(__doc__)
    if hits:
        print("public check: BLOCKED. This repo is public, and these aren't cleared for it:", file=sys.stderr)
        for where, kind, term in hits[:50]:
            print("  %s: %s: %s" % (where, kind, term), file=sys.stderr)
        print("Remove them. Only the repo owner clears a name for publication.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
