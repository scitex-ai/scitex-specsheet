---
description: |
  [TOPIC] Environment variables
  [DETAILS] Variables the package reads.
tags: [scitex-specsheet-env-vars]
---

# Environment variables

| Variable | Meaning |
|---|---|
| `SCITEX_SPECSHEET_DIR` | SpecSheet home for the library index, verification records and access key (default `~/.scitex/specsheet/`) |
| `SCITEX_SPECSHEET_ROOT` | Folder searched in place, defaulting to the managed library. `gui serve FOLDER` overrides it |
| `SCITEX_SPECSHEET_TITLES` | Pattern of recognised column titles |
| `SCITEX_SPECSHEET_INTERNAL_WORDS` | Regular expression of words that must not reach a client copy |
| `SCITEX_SPECSHEET_KEY_FILE` | Access-key file override (default `access.key` under the SpecSheet home) |
