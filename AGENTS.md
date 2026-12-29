# AGENTS.md

Instructions for coding agents working in this repository. Humans: see [CONTRIBUTING.md](CONTRIBUTING.md). Users of the library: see [llms.txt](llms.txt) or the docs site.

## What this is

fundingkit: funding-rate and carry math for perpetual futures. A pure Rust core (no I/O, no clock, no randomness) with bindings that must return bit-identical results.

| Path | What |
|---|---|
| `crates/fundingkit-core` | The Rust core, crate `fundingkit` |
| `crates/schema` | Shared record schema; `codegen` writes the TS and Python schema files |
| `bindings/python` | PyO3 package `fundingkit` (maturin); `python/fundingkit/data` holds the adapters, `datasets.py` the loader |
| `bindings/node` | napi package `fundingkit` (also builds the WASM fallback) |
| `bindings/wasm` | wasm-bindgen build |
| `bindings/data` | npm `fundingkit-data`: venue adapters, streams, ccxt bridge |
| `oracle/` | Independent exact (`Fraction`/`Decimal`) Python oracle |
| `fixtures/` | Golden cases, recorded venue data, datasets. Never edit by hand to make a test pass |
| `tools/parity` | Cross-runtime parity runner |
| `docs/` | Docs site (`pages/`), runnable examples (`examples/`), generators (`scripts/`) |

## Rules

- A rate never travels without its interval. Positive funding means longs pay shorts. Fees are bps per side; costs are decimals of one leg's notional.
- Reproduce a bug in a failing test first. Derive expected values from the formula, a documented venue sample or the oracle, never from the implementation's own output.
- Venue access lives in the adapters and the recorder, never in the core.
- Every public function exists with the same behaviour in Rust, Python, Node and WASM; the parity runner must stay green.
- After a schema change run `cargo run -p fundingkit-schema --bin codegen` and commit the generated files.

## Commands (from the repository root)

```text
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test -p fundingkit -p fundingkit-schema
cargo run -p fundingkit-schema --bin codegen -- --check

uv venv .venv && uv pip install --group bindings/python/pyproject.toml:dev -e oracle
uv run --no-project maturin develop --release --uv --manifest-path bindings/python/Cargo.toml
uv run --no-project pytest bindings/python/tests oracle/tests

npm ci --prefix bindings/node && npm run build --prefix bindings/node && npm test --prefix bindings/node
npm ci --prefix bindings/data && npm run build --prefix bindings/data && npm test --prefix bindings/data
uv run --no-project python tools/parity/run.py
```

`.github/workflows/ci.yml` is the full, authoritative list.

## Docs

- Pages are `docs/pages/**/*.md`. Code on a page must be an include of a file in `docs/examples/` (`--8<-- "docs/examples/..."`); inline code blocks fail CI.
- After changing an example or the library: `python docs/scripts/run_examples.py --update`, then review the `.out` diff.
- On question pages every decimal or percentage in prose must appear in an included example's output.
- After changing any page: `python docs/scripts/gen_llms.py` regenerates `llms.txt` and `llms-full.txt` at the root and in every package. CI fails if they are stale.
- Build: `pip install -r docs/requirements.txt && mkdocs build -f docs/mkdocs.yml --strict && python docs/scripts/postbuild.py build/docs-site`.

## Do not

- Publish, tag or create releases; the release workflow is dry-run unless a maintainer dispatches it.
- Commit build output (`target/`, `build/`, `dist/`, `node_modules/`, `.venv/`) or regenerate fixtures without saying why.
