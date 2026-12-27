# Versions

This crate reads, writes and compares version numbers as [Semantic Versioning 2.0.0](https://semver.org) defines them. It uses only `core` and allocates nothing.

```rattle
let old = versions::read(b"1.0.0-rc.1")?;
let new = versions::read(b"1.0.0")?;
let order = versions::compare(old, new);  // Less

let mut out = [0; 80];
let size = versions::write(old, &mut out)?;
```

```sh
bazel build //examples/versions       # proves it
bazel test //examples/versions/...    # also runs its tests
```

## What is proved

[`specs/Text.antt`](specs/Text.antt) says how a version is written, and [`specs/Order.antt`](specs/Order.antt) which one comes first. They have about 150 lines.

- **Reading.** If `read` gives a version, the text is how that version is written. If it gives `None`, no version is written like that, at least none whose three numbers have at most 64 bits.
- **Writing.** If the version's names are valid, `write` gives how it is written. It always has room if `out` has 64 bytes more than the names.
- **Reading what was written gives the same version:** `read-again` in [`proofs/Again.antt`](proofs/Again.antt).
- **Order.** `compare` gives the specified order. That order is total, and a version is equal only to itself: `order-total` and `order-same` in [`proofs/Order.antt`](proofs/Order.antt).
- The functions never panic and always return.

To see a proof fail, let `src/read.rt` accept a zero in front of a number, as in `1.02.3`.

## What isn't

- **That the definition is the standard's.** Compare them yourself. The proofs check it against eight examples from section 11, and the tests against a few more.
- **The order of build metadata.** Under the standard, versions that differ only in that have the same precedence. Here one of them comes first, as in the Rust crate [semver](https://github.com/dtolnay/semver), so that equal versions are the same version.
- **Names that aren't valid.** `write` takes them, and then its contract says nothing about the text.
