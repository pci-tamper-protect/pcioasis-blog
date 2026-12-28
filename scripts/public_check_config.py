#!/usr/bin/env python3
"""Read and write the private term lists that public_check.py uses. They live in a private bucket.

  scripts/public_check_config.py pull                     refresh the local copy the hooks read
  scripts/public_check_config.py show [LIST]              print counts, or one list
  scripts/public_check_config.py add LIST TERM...         add terms, then refresh the local copy
  scripts/public_check_config.py add LIST --from FILE     add every term in a .txt or .json file
  scripts/public_check_config.py remove LIST TERM...      remove terms
  scripts/public_check_config.py init                     create an empty config, only if there is none

LIST is one of:
  block  blocked as whole words
  allow  blocked terms cleared for publication
  never  blocked anywhere, even inside a word; allow can't override it

Needs the gcloud CLI, signed in with access to the bucket. Set up once per clone, and don't write
the bucket name into this public repo:

  git config publiccheck.bucket BUCKET
  git config publiccheck.config ~/.config/public-check/config.json
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from public_check import LISTS, configured, git, parse_config, read_terms

OBJECT = "config.json"


def fail(msg):
    sys.exit("public check config: " + msg)


def url():
    bucket = git("config", "--get", "publiccheck.bucket", check=False).strip()
    if not bucket:
        fail("no bucket set. Run: git config publiccheck.bucket BUCKET")
    return "gs://%s/%s" % (bucket, OBJECT)


def gcloud(*args, data=None):
    try:
        r = subprocess.run(["gcloud", "storage", *args], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as e:
        fail("gcloud didn't run: %s" % e)
    if r.returncode:
        fail("gcloud failed, nothing changed locally.\n" + r.stderr.decode("utf-8", "replace").strip())
    return r.stdout


def fetch():
    """The config and its generation, so a write can refuse to overwrite someone else's change."""
    gen = gcloud("objects", "describe", url(), "--format=value(generation)").decode().strip()
    if not gen.isdigit():
        fail("unexpected answer for %s" % url())
    return parse_config(gcloud("cat", "%s#%s" % (url(), gen)).decode("utf-8"), url()), gen


def save_local(config):
    paths = configured("config")
    if len(paths) != 1:
        fail("set exactly one local path. Run: git config publiccheck.config PATH")
    path = paths[0]
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent))  # created readable by you only
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=1, ensure_ascii=False)
    os.replace(tmp, str(path))
    print("Local copy updated: " + ", ".join("%s %d" % (k, len(config[k])) for k in LISTS))


def write(config, gen):
    data = json.dumps(config, indent=1, ensure_ascii=False).encode("utf-8")
    gcloud("cp", "-", url(), "--if-generation-match=" + gen, "--content-type=application/json", data=data)


def main(argv):
    if argv == ["pull"]:
        return save_local(fetch()[0])
    if argv == ["init"]:
        config = {k: [] for k in LISTS}
        write(config, "0")
        return save_local(config)
    if argv[:1] == ["show"] and (len(argv) == 1 or argv[1:] in [[k] for k in LISTS]):
        config = fetch()[0]
        print("\n".join(config[argv[1]] if len(argv) == 2 else ["%s %d" % (k, len(config[k])) for k in LISTS]))
        return None
    if len(argv) >= 3 and argv[0] in ("add", "remove") and argv[1] in LISTS:
        action, name, terms = argv[0], argv[1], argv[2:]
        if terms[0] == "--from":
            if len(terms) != 2:
                fail("--from takes one file")
            terms = read_terms(Path(terms[1]).expanduser())
        terms = {t.strip().lower() for t in terms} - {""}
        config, gen = fetch()
        before = set(config[name])
        after = before | terms if action == "add" else before - terms
        if after == before:
            print("No change to %s." % name)
        else:
            config[name] = sorted(after)
            write(config, gen)
            print("%s: %d -> %d" % (name, len(before), len(after)))
        return save_local(config)
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
