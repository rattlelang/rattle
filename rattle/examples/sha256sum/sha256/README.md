<!-- Copyright 2026 Rattle contributors -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# sha256

SHA-256 in Rattle, with a proof that the code gives what FIPS 180-4 defines.

```rust
let digest: [u8; 32] = sha256::digest(bytes);

// Or in pieces. Each piece but the last has to be whole blocks of 64 bytes.
let state = sha256::blocks(sha256::start(), first);
let state = sha256::blocks(state, second);
let digest = sha256::finish(state, rest, len_of_it_all);
```

- [`specs/Lib.antt`](specs/Lib.antt) is the definition, section by section after the standard.
- [`specs/Examples.antt`](specs/Examples.antt) has four texts with known digests. AnTT computes each from the definition.
- `digest` is proved to give `sha256 bytes`. Hashing in pieces is proved to be the same as hashing at once: `blocks-joined` and `pieces` in [`lemmas/Pieces.antt`](lemmas/Pieces.antt).
- With the preconditions in [`src/lib.rt`](src/lib.rt), no function panics, leaves the bounds of its input or runs forever.

Nothing says that it takes the same time for all inputs of one length, so think before you use it with secrets.
