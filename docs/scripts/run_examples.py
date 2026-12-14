"""Run every documentation example and compare its output with the committed .out file.

    python docs/scripts/run_examples.py            # check (CI)
    python docs/scripts/run_examples.py --update   # rewrite the .out files

Examples live in docs/examples/{python,ts,rust}. Each runs from the repository root
against the locally built packages: the Python binding installed in the running
interpreter, bindings/node and bindings/data linked into docs/examples/ts, and
crates/fundingkit-core by path for Rust. Pages may show code only by including an
example file, so every code block on the site has been run.
"""

from __future__ import annotations

import argparse
import difflib
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "docs" / "examples"
PAGES = ROOT / "docs" / "pages"
CODE = {"python", "py", "ts", "typescript", "js", "javascript", "mjs", "rust", "rs"}
SNIPPET = re.compile(r'^\s*--8<--\s+"([^"]+)"\s*$')


def examples() -> list[tuple[str, Path]]:
    found = [("python", p) for p in sorted((EXAMPLES / "python").glob("*.py"))]
    found += [("ts", p) for p in sorted((EXAMPLES / "ts").glob("*.mjs"))]
    found += [("rust", p) for p in sorted((EXAMPLES / "rust" / "src" / "bin").glob("*.rs"))]
    return found


def command(lang: str, path: Path, python: str) -> list[str]:
    if lang == "python":
        return [python, str(path)]
    if lang == "ts":
        return ["node", str(path)]
    manifest = EXAMPLES / "rust" / "Cargo.toml"
    return ["cargo", "run", "--quiet", "--manifest-path", str(manifest), "--bin", path.stem]


def run(lang: str, path: Path, python: str) -> str:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run(
        command(lang, path, python), cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env=env
    )
    if done.returncode:
        raise SystemExit(f"{path.relative_to(ROOT)} exited {done.returncode}\n{done.stdout}{done.stderr}")
    return done.stdout.replace("\r\n", "\n")


def page_problems() -> list[str]:
    """Every code block on a page must only include example files, and every example must be shown."""
    problems: list[str] = []
    shown: set[str] = set()
    for page in sorted(PAGES.rglob("*.md")):
        fence: str | None = None
        lang = ""
        for n, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if fence is None:
                m = re.match(r"^(`{3,}|~{3,})\s*([\w+-]*)", stripped)
                if m:
                    fence, lang = m.group(1), m.group(2).lower()
                continue
            if stripped.startswith(fence):
                fence = None
                continue
            snippet = SNIPPET.match(line)
            if snippet:
                shown.add(snippet.group(1))
            elif lang in CODE and stripped:
                rel = page.relative_to(ROOT)
                problems.append(f"{rel}:{n}: inline {lang} code; include an example from docs/examples instead")
    for _, path in examples():
        rel = path.relative_to(ROOT).as_posix()
        if rel not in shown:
            problems.append(f"{rel}: not included by any page")
    return problems + number_problems()


NUMBER = re.compile(r"\d[\d,]*\.\d+%?|\d+(?:\.\d+)?%")


def number_problems() -> list[str]:
    """On question pages every number in prose or FAQ answers must come from an example's output.

    Decimals and percentages written in plain text are checked; numbers inside
    `inline code` (formula constants such as the ±0.05% clamp) are exempt.
    """
    problems: list[str] = []
    for page in sorted((PAGES / "questions").glob("*.md")):
        text = page.read_text(encoding="utf-8")
        outputs = "\n".join(
            (ROOT / m.group(1)).read_text(encoding="utf-8") if (ROOT / m.group(1)).exists() else ""
            for m in re.finditer(r'--8<--\s+"([^"]+\.out)"', text)
        )
        prose = re.sub(r"(`{3,}|~{3,}).*?\1", "", text, flags=re.S)  # fenced blocks
        prose = re.sub(r"`[^`]*`", "", prose)  # inline code
        for token in sorted(set(NUMBER.findall(prose))):
            if token not in outputs:
                problems.append(f"{page.relative_to(ROOT).as_posix()}: {token} is not in any included output")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--update", action="store_true", help="rewrite the .out files")
    parser.add_argument("--python", default=sys.executable, help="interpreter with fundingkit installed")
    parser.add_argument("--lang", choices=["python", "ts", "rust"], action="append")
    args = parser.parse_args()

    failed: list[str] = []
    for lang, path in examples():
        if args.lang and lang not in args.lang:
            continue
        out = path.with_name(path.name + ".out")
        got = run(lang, path, args.python)
        rel = path.relative_to(ROOT).as_posix()
        if args.update:
            out.write_text(got, encoding="utf-8", newline="\n")
            print(f"wrote {out.relative_to(ROOT).as_posix()}")
            continue
        want = out.read_text(encoding="utf-8") if out.exists() else ""
        if got != want:
            diff = "".join(difflib.unified_diff(want.splitlines(True), got.splitlines(True), "committed", "ran"))
            failed.append(f"{rel}: output differs from {out.name}\n{diff}")
        else:
            print(f"ok {rel}")
    failed += page_problems()  # after the run, so --update checks the new outputs
    for problem in failed:
        print("FAIL", problem, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
