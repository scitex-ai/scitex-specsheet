---
description: |
  [TOPIC] Project layout
  [DETAILS] Repository sheet files and the home library index.
tags: [scitex-specsheet-project-layout]
---

# Project layout

Keep the sheet files together inside each repository.

```text
REPOSITORY/
  .scitex/specsheet/
    config.yaml
    case.json
    spec.pdf -> ../../docs/spec.pdf
    page/
      index.html
      src/
    notes.jsonl
```

Put `case.json` in `.scitex/specsheet/`. Put source files there or declare
English file names in `config.yaml`:

```yaml
links:
  spec.pdf: docs/spec.pdf
  proposal.md: docs/proposal.md
  demo.mp4: demo/demo.mp4
```

Paths are relative to the repository root, or to an optional `source_root`
inside it. Run `scitex-specsheet page build REPOSITORY` to create the links
and copy the selected sources into `page/src/`. Memos and marks are saved
in `notes.jsonl` beside `case.json`. A standalone folder with `src/case.json`
can also be built in place.

Successful repository builds add a link to the home library. Use
`gui serve REPOSITORY` to open the repository directly or `gui serve` to open
the library. Use `sheet add FOLDER --name example-sheet` to give a built
sheet a library name. Verification records and the access key live under
`~/.scitex/specsheet/` and honor `SCITEX_SPECSHEET_DIR`.

## Moving from an earlier layout

- **`build the original repository to update its library listing`**
  The folder you passed to the build is inside the library. Run
  `scitex-specsheet page build REPOSITORY` with the repository root that
  owns the sheet.
- **`no case.json found. Put it in src/ or .scitex/specsheet/.`**
  If `case.json` sits directly in the folder you are building, move it to
  `.scitex/specsheet/case.json` for a repository sheet or `src/case.json`
  for a standalone sheet. Then build from the same folder.

An older home-library copy remains available. Rebuild from the repository
to use the repository case. If the repository has no case, the builder
recovers its previous managed inputs when it can identify them. If you
edited a previous library case, compare it with the repository case before
rebuilding. Existing memo history remains visible when opening the same
sheet after the change.

## Serving the sheet

The screen serves the generated page and its `src/` files to permitted
readers. Keep internal material out of the source selection. Opening the
screen requires its access key. By default the server listens on loopback.
