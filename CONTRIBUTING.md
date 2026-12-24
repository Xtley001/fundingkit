# Contributing

Reproduce a bug in a failing test first. Derive expected values from the formula, a documented venue sample, or the independent Python oracle. Keep venue access in the recorder and every rate paired with its interval.

From the repository root run `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets -- -D warnings`, and `cargo test -p fundingkit -p fundingkit-schema`. After changing the schema, run `cargo run -p fundingkit-schema --bin codegen` and commit both generated files. The CI workflow lists the binding setup and parity commands for a clean checkout.

## Nightly venue checks

The recorder and both adapter suites check public endpoints without credentials. They use GitHub's Ubuntu runners by default. On the default branch only, maintainers can set the Actions repository variable `VENUE_CONTRACT_RUNNER` to a dedicated Linux runner label with authorized access to all five venues. Use isolated, ephemeral runners with no trading credentials. Keep the label unique to this pool.

Before counting a night, confirm that the recorder and all ten adapter jobs passed on the expected revision. A denial, DNS failure, timeout or missing result breaks the streak. Inspect failed jobs by venue and language. Never replace live checks with fixtures or treat an inaccessible endpoint as a pass. Clear the variable to restore the default runner.

Contributions are licensed under MIT OR Apache-2.0.
