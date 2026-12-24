"""After `mkdocs build`: serve every page as .md too, then check the built site.

    python docs/scripts/postbuild.py build/docs-site

1. Writes <page>.md next to each <page>.html, with example includes expanded, so
   agents and scripts can fetch plain Markdown at a stable URL.
2. Fails on a broken internal link or anchor in any built HTML page (MkDocs --strict
   checks Markdown links; this also covers links written by the theme and in HTML).
3. Fails if a page lacks its canonical URL, OpenGraph tags or JSON-LD, or if
   sitemap.xml does not list it.
"""

from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
PAGES = ROOT / "docs" / "pages"
SNIPPET = re.compile(r'^(\s*)--8<--\s+"([^"]+)"\s*$')
SKIP = {"404.html"}


def expand(text: str) -> str:
    out = []
    for line in text.splitlines():
        m = SNIPPET.match(line)
        if m:
            body = (ROOT / m.group(2)).read_text(encoding="utf-8").rstrip("\n")
            out.extend(m.group(1) + x if x else x for x in body.splitlines())
        else:
            out.append(line)
    return "\n".join(out) + "\n"


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.meta: dict[str, str] = {}
        self.canonical = ""
        self.jsonld: list[str] = []
        self._ld = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "a" and "href" in a:
            self.links.append(a["href"])
        if tag in ("link", "script", "img") and (a.get("href") or a.get("src")):
            if a.get("rel") == "canonical":
                self.canonical = a["href"]
            elif tag != "link" or a.get("rel") in ("stylesheet", "alternate", "icon"):
                self.links.append(a.get("href") or a.get("src", ""))
        if tag == "meta" and ("property" in a or "name" in a):
            self.meta[a.get("property") or a["name"]] = a.get("content", "")
        if tag == "script" and a.get("type") == "application/ld+json":
            self._ld = True
            self.jsonld.append("")

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._ld = False

    def handle_data(self, data: str) -> None:
        if self._ld:
            self.jsonld[-1] += data


def main(site: Path) -> int:
    problems: list[str] = []
    for md in sorted(PAGES.rglob("*.md")):
        target = site / md.relative_to(PAGES)
        if not target.with_suffix(".html").exists():
            problems.append(f"{md.relative_to(ROOT).as_posix()}: no built page")
            continue
        target.write_text(expand(md.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")

    for name in ("llms.txt", "llms-full.txt"):  # llmstxt.org: served from the site root
        if (ROOT / name).exists():
            (site / name).write_bytes((ROOT / name).read_bytes())

    spec = ROOT / "docs" / "spec" / "v0" / "schema.json"  # served at its $id
    if spec.exists():
        (site / "spec" / "v0").mkdir(parents=True, exist_ok=True)
        (site / "spec" / "v0" / "schema.json").write_bytes(spec.read_bytes())

    parsed: dict[Path, Page] = {}
    for html in sorted(site.rglob("*.html")):
        p = Page()
        p.feed(html.read_text(encoding="utf-8"))
        parsed[html.resolve()] = p

    sitemap = (site / "sitemap.xml").read_text(encoding="utf-8") if (site / "sitemap.xml").exists() else ""
    if not sitemap:
        problems.append("sitemap.xml missing")
    for html, page in parsed.items():
        rel = html.relative_to(site.resolve()).as_posix()
        if rel in SKIP or rel.startswith("assets/"):
            continue
        for key in ("og:title", "og:description", "og:url", "og:type"):
            if not page.meta.get(key):
                problems.append(f"{rel}: missing {key}")
        if not page.canonical:
            problems.append(f"{rel}: missing canonical URL")
        elif page.canonical not in sitemap:
            problems.append(f"{rel}: {page.canonical} not in sitemap.xml")
        types = set()
        for block in page.jsonld:
            try:
                types.add(json.loads(block)["@type"])
            except (ValueError, KeyError) as e:
                problems.append(f"{rel}: bad JSON-LD ({e})")
        if "SoftwareSourceCode" not in types:
            problems.append(f"{rel}: missing SoftwareSourceCode JSON-LD")
        for link in page.links:
            parts = urlsplit(link)
            if parts.scheme or parts.netloc or link.startswith(("mailto:", "data:", "javascript:")):
                continue
            path = unquote(parts.path)
            dest = html if not path else (html.parent / path).resolve()
            if path.endswith("/") or dest.is_dir():
                dest = dest / "index.html"
            if not dest.exists():
                problems.append(f"{rel}: broken link {link}")
            elif parts.fragment and dest.suffix == ".html":
                ids = parsed.get(dest.resolve())
                if ids is not None and unquote(parts.fragment) not in ids.ids:
                    problems.append(f"{rel}: broken anchor {link}")
    for problem in problems:
        print("FAIL", problem, file=sys.stderr)
    print(f"checked {len(parsed)} HTML files, {sum(len(p.links) for p in parsed.values())} links")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
