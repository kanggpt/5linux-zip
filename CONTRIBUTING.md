<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Copyright (C) 2026 Hongfeng Kang -->
# Contributing to 5Linux Zip

Thank you for helping. 5Linux Zip is licensed GPL-3.0-or-later, and every
contribution is accepted under the same license.

## Developer Certificate of Origin

Every commit must be signed off. By adding a `Signed-off-by` line you
certify the Developer Certificate of Origin 1.1
(https://developercertificate.org/), in short: you wrote the change, or have
the right to submit it under the project's open-source license.

    git commit -s

produces a line such as

    Signed-off-by: Your Name <you@example.org>

Use your real name. Commits without a sign-off cannot be merged.

## Ground rules

- No network access at build, test or run time. No bundled third-party
  code, fonts, images or binaries; depend on packages available in Debian.
- Put the SPDX header on new files:
  `SPDX-License-Identifier: GPL-3.0-or-later` and a copyright line.
- Run `make check` before sending a change; add a test for new behaviour.
- Keep both interface languages (English and Simplified Chinese) in step:
  strings go through `core.tr(chinese, english)`.
- Do not change the `.5lz` format without updating docs/5lz-format.md and
  bumping its version byte.

## Reporting problems

Write to admin@5linux.com. Never attach private keys, passphrases or real
credentials, even when reporting a credential-check bug; use made-up values.
