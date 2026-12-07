#!/usr/bin/env python3
"""Fail if any built HTML page links outside /blog/ with a root-relative URL.

The site is served under https://www.pcioasis.com/blog/, so a root-relative URL such as
`/posts/x/` or `/` would hit the main site instead of the blog. Parses every attribute
that carries a URL (any quoting style) rather than pattern-matching raw HTML.

Usage: check_blog_links.py dist/blog [--prefix /blog/]
"""
import argparse
import sys
from html.parser import HTMLParser
from pathlib import Path

URL_ATTRS = {"href", "src", "action", "poster", "data", "formaction"}
SRCSET_ATTRS = {"srcset", "imagesrcset"}


def bad(url: str, prefix: str) -> bool:
    url = url.strip()
    # Root-relative only; protocol-relative (//host) and absolute URLs are out of scope.
    return url.startswith("/") and not url.startswith("//") and not url.startswith(prefix)


class LinkChecker(HTMLParser):
    def __init__(self, prefix: str):
        super().__init__(convert_charrefs=True)
        self.prefix = prefix
        self.problems: list[tuple[int, str, str]] = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if value is None:
                continue
            if name in URL_ATTRS:
                urls = [value]
            elif name in SRCSET_ATTRS:
                urls = [c.strip().split()[0] for c in value.split(",") if c.strip()]
            else:
                continue
            for u in urls:
                if bad(u, self.prefix):
                    self.problems.append((self.getpos()[0], f"<{tag} {name}>", u))

    handle_startendtag = handle_starttag


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--prefix", default="/blog/")
    args = ap.parse_args()

    failures = 0
    for page in sorted(args.root.rglob("*.html")):
        checker = LinkChecker(args.prefix)
        checker.feed(page.read_text(encoding="utf-8", errors="replace"))
        for line, where, url in checker.problems:
            failures += 1
            print(f"::error file={page},line={line}::{where} {url!r} escapes {args.prefix}")
    if failures:
        print(f"{failures} link(s) escape {args.prefix}. Prefix them with {args.prefix} or make them relative.")
        return 1
    print(f"OK: no root-relative links outside {args.prefix}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
