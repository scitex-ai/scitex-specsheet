---
description: |
  [TOPIC] Python API
  [DETAILS] Verify a sheet or its quotes and check a saved pass from Python.
tags: [scitex-specsheet-python-api]
---

# Python API

Import the verification functions from `scitex_specsheet`.

| Function | What it checks |
| --- | --- |
| `verify_sheet(sheet, originals, start="")` | Checks that the sheet quotes the originals without additions or omissions. |
| `verify_quotes(sheet, originals, start="")` | Checks that every quoted cell appears in the originals as whole sentences. |
| `why_not(path)` | Returns `None` if the saved pass is valid, or a string explaining why the file has no valid pass. |

Both verification functions save and return a dictionary. Its `result` is
`PASS` or `FAIL`, and `findings` lists the issues found. If the files cannot
be checked, the functions can raise `ValueError` for invalid input,
`OSError` for file or tool access failures, or `subprocess.SubprocessError`
if an external tool fails.

First run the README quick start in Bash. Open Python from the directory it
created, using the same SpecSheet home. Run this in the same shell:

```bash
cd "$work"
SCITEX_SPECSHEET_DIR="$work/state" SCITEX_SPECSHEET_TITLES= python
```

Paste this into Python:

```python
from scitex_specsheet import verify_sheet, why_not

result = verify_sheet("sheet.html", ["spec.md"])
reason = why_not("sheet.html")
assert (result["result"], reason) == ("PASS", None)
```

`__version__` reports the installed distribution version, or `0.0.0+local` when
distribution metadata is unavailable.
