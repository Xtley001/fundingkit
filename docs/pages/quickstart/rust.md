---
description: Add the fundingkit crate, build unit-safe Rate values and compute carry in Rust.
---

# Rust quickstart

```text
cargo add fundingkit
```

The crate is pure: no I/O, no async, `#![forbid(unsafe_code)]`. Every fallible function returns `Result<_, fundingkit::Error>`.

```rust
--8<-- "docs/examples/rust/src/bin/quickstart.rs"
```

Output:

```text
--8<-- "docs/examples/rust/src/bin/quickstart.rs.out"
```

```rust
--8<-- "docs/examples/rust/src/bin/core.rs"
```

Output:

```text
--8<-- "docs/examples/rust/src/bin/core.rs.out"
```
