<!-- Copyright 2026 Rattle contributors -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# Security

Rattle is a research toolchain with known holes and no security audit. Don't use it in production or to check code you don't trust.

## Report a fault privately

Use GitHub's private vulnerability reporting: open the repository's **Security** tab and choose **Report a vulnerability**. Only the maintainers see the report. Please don't open a public issue for it first.

Report privately if the fault could harm someone who relies on Rattle, for example:

- AnTT or Rattle accepts a false statement, or reads a text as something other than what it says, and it is not already listed.
- A check reports success without listing an axiom or a hole that it rests on.
- A build or check runs code, reads files or writes files that it should not.
- A published download or its checksum is wrong.

For everything else, including faults already listed in [the soundness record](antt/docs/soundness-record.md) or [the threat model](rattle/docs/THREAT_MODEL.md), a public [bug report](https://github.com/rattlelang/rattle/issues/new?template=bug.yml) is fine.

## What to include

- The commit or release, and your machine's system and processor.
- The smallest files that show the fault, and the exact command.
- What you saw and what you expected.
- Whether you know of anyone affected, and whether you have told anyone else.

Use made-up data. Don't send passwords, keys or private code.

## What happens next

This is a volunteer research project, so we can't promise a response time. We will try to reproduce the fault, tell you what we find, and agree with you when to publish. A confirmed fault gets a test where possible and a row in the soundness record. We credit you unless you ask us not to.

Fixes go to the main branch. Older releases are not patched, and a ready-made download can be older than the latest fixes.

The project pays no rewards for reports.

## Limits that are by design

A check does not defend against hostile build files or forged caches, and native extensions are trusted. See [Security considerations](README.md#security-considerations).
