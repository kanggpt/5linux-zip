<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Copyright (C) 2026 Hongfeng Kang -->
# The `.5lz` file format (version 1)

A `.5lz` file is one ZIP archive encrypted with a passphrase. It is written
by `protection.encrypt()` and read by `protection.decrypt()` in
`src/protection.py`. This document describes 5Linux Zip 0.6.0 and 0.7.0,
which use the same format. All integers are big-endian.

## Layout

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | Magic `35 4C 5A 01` (`"5LZ"` + version byte 1) |
| 4 | 1 | Mode: `P` (0x50) plain, `F` (0x46) with first-open deadline |
| 5 | 16 | Salt, random (`secrets.token_bytes`) |
| 21 | 12 | AES-GCM nonce, random |
| 33 | 16 | Mode `F` only: `start` and `end`, two unsigned 64-bit Unix times |
| 33 or 49 | n + 16 | AES-256-GCM ciphertext of the whole ZIP, then the 16-byte tag |

The header (the first 33 bytes for `P`, 49 bytes for `F`) is the AES-GCM
associated data, so any change to the mode, salt, nonce or times makes
decryption fail.

Mode bytes `T` and `D` belonged to earlier preview builds and are rejected
with a message.

## Key derivation

    material = PBKDF2-HMAC-SHA512(passphrase as UTF-8, salt, 600000 iterations, 64 bytes)
    aes_key  = material[0:32]    AES-256-GCM key
    auth_key = material[32:64]   key for the first-open unlock record

The passphrase must be 12 to 256 characters and not only whitespace.

## Limits

- Plaintext: a valid ZIP of at most 64 MiB (67,108,864 bytes).
- Mode `F`: `0 < start < end < 4102444800`, and `end - start` is exactly
  60 seconds (the trial in the window) or a whole number of hours from 1 to
  168.

## First-open deadline (mode `F`)

At encryption `start` is the local time and `end` is `start` plus the
chosen period.

At decryption the program first looks for an unlock record:

    path = $XDG_STATE_HOME/5Linux/zip/opened/<hex SHA-256 of the whole .5lz>.ok
           (default ~/.local/state/5Linux/zip/opened/)
    content = HMAC-SHA256(auth_key, b"5Linux Zip | first-open | v1\0" + SHA-256(.5lz))

The record only counts when it is a regular file owned by the current user
and its content matches. Without a valid record:

- if the local time is at or after `end`, decryption is refused;
- if the local time is more than 300 seconds before `start`, decryption is
  refused with a clock warning;
- the time is checked again after decryption, and when the restored ZIP has
  been saved the record is written, so later decryptions on the same profile
  are not time-limited (the passphrase is still required).

## Security notes

- The confidentiality of the content rests on AES-256-GCM and on the
  strength of the passphrase. There is no passphrase recovery.
- The first-open deadline is enforced only by the local clock and by this
  client. **Setting the system clock back, or using a modified client,
  bypasses it.** Anyone holding the file and the passphrase can decrypt it.
  Deleting the state directory or using another device makes the deadline
  apply again for that profile; it does not revoke a ZIP already restored.
  The deadline is a convenience, not a recall, DRM or access-control system.
- The whole file is held in memory, which is why the size is limited.
