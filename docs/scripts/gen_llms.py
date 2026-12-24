"""Generate llms.txt and llms-full.txt (https://llmstxt.org) from the docs site.

    python docs/scripts/gen_llms.py           # write every copy
    python docs/scripts/gen_llms.py --check   # CI: fail if any copy is stale

The page list and order come from the nav in docs/mkdocs.yml, and each link's note
from the page's front-matter description. llms-full.txt is every page in nav order
with example includes expanded and front matter removed. Both files are written at
the repository root and inside every package, so they ship with each release.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
PAGES = DOCS / "pages"
sys.path.insert(0, str(Path(__file__).parent))
from postbuild import expand  # noqa: E402

# Every package that ships the two files: npm fundingkit and fundingkit-data, the
# Python package (sdist and wheel), and the crate.
COPIES = [
    Path("."),
    Path("bindings/node"),
    Path("bindings/data"),
    Path("bindings/exec"),
    Path("bindings/mcp"),
    Path("crates/schema"),
    Path("bindings/python/python/fundingkit"),
    Path("crates/fundingkit-core"),
]
OPTIONAL = {"comparison.md", "exec.md", "mcp.md"}

SUMMARY = """\
# fundingkit

> Unit-safe funding-rate and carry math for perpetual futures. One Rust core with Python, Node and WebAssembly bindings that return bit-identical results, plus read-only data adapters for Hyperliquid, Binance, Bybit, OKX and dYdX.

Conventions that hold in every runtime:

- A `Rate` is a decimal per interval and always carries its interval (`Rate(0.0001, "8h")` is 0.01% per 8 hours). Compare rates only after `to_interval` to one interval.
- Positive funding means longs pay shorts.
- Fees are basis points per side (`Fees(maker_bps, taker_bps)`); costs are decimals of one leg's notional.
- `annualize(rate, "simple")` is APR, `"compound"` is APY; there is no default. A year is 365 days.
- Timestamps are UTC epoch milliseconds; history windows are `[start, end)`.
- Errors carry stable codes: `invalid_argument`, `invalid_interval`, `overflow`.
- Python: `import fundingkit as fk` (snake_case). Node: `require("fundingkit")` (camelCase), data adapters in `fundingkit-data`. Rust: crate `fundingkit`.
- The packages read public data and compute; they hold no keys and send no orders.
"""


def site_url() -> str:
    config = yaml.safe_load((DOCS / "mkdocs.yml").read_text(encoding="utf-8").split("\nmarkdown_extensions:")[0])
    return config["site_url"].rstrip("/") + "/"


def nav() -> list[tuple[str, str, str]]:
    """(section, title, path) for every page, in nav order."""
    text = (DOCS / "mkdocs.yml").read_text(encoding="utf-8")
    block = yaml.safe_load(text[text.index("\nnav:") :])["nav"]
    out: list[tuple[str, str, str]] = []

    def walk(items: list, section: str) -> None:
        for item in items:
            if isinstance(item, str):
                out.append((section, "", item))
                continue
            ((title, value),) = item.items()
            if isinstance(value, list):
                walk(value, title)
            else:
                out.append((section, title, value))

    walk(block, "")
    return out


def front_matter(path: str) -> tuple[dict, str]:
    text = (PAGES / path).read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return (yaml.safe_load(m.group(1)), text[m.end() :]) if m else ({}, text)


def heading(body: str) -> str:
    m = re.search(r"^# (.+)$", body, re.M)
    return m.group(1).strip() if m else ""


def generate() -> tuple[str, str]:
    base = site_url()
    sections: dict[str, list[str]] = {}
    full = [SUMMARY, f"Documentation: {base}\nSource: https://github.com/Xtley001/fundingkit\n"]
    for section, title, path in nav():
        meta, body = front_matter(path)
        name = heading(body) or title
        url = base + path
        group = "Optional" if path in OPTIONAL else (section or "Docs")
        sections.setdefault(group, []).append(f"- [{name}]({url}): {meta.get('description', '').strip()}")
        full.append(f"\n---\n\nSource: {url}\n\n{expand(body).strip()}\n")
    order = [s for s in sections if s != "Optional"] + (["Optional"] if "Optional" in sections else [])
    llms = SUMMARY + "".join(f"\n## {s}\n\n" + "\n".join(sections[s]) + "\n" for s in order)
    return llms, "".join(full)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    llms, full = generate()
    stale = []
    for directory in COPIES:
        for name, content in (("llms.txt", llms), ("llms-full.txt", full)):
            target = ROOT / directory / name
            if args.check:
                current = target.read_text(encoding="utf-8").replace("\r\n", "\n") if target.exists() else None
                if current != content:
                    stale.append(target.relative_to(ROOT).as_posix())
            else:
                target.write_text(content, encoding="utf-8", newline="\n")
    for path in stale:
        print(f"FAIL {path} is stale: run python docs/scripts/gen_llms.py", file=sys.stderr)
    if not args.check:
        print(f"wrote llms.txt ({len(llms):,} chars) and llms-full.txt ({len(full):,} chars) to {len(COPIES)} places")
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
