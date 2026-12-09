# Contributing

Reproduce a bug in a failing test first. Derive expected values from the formula, a documented venue sample, or the independent Python oracle. Keep venue access in the recorder and every rate paired with its interval.

From the repository root run `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets -- -D warnings`, and `cargo test -p fundingkit -p fundingkit-schema`. After changing the schema, run `cargo run -p fundingkit-schema --bin codegen` and commit both generated files. The CI workflow lists the binding setup and parity commands for a clean checkout.

Contributions are licensed under MIT OR Apache-2.0.
