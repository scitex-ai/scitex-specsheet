# Python API

Import the verification functions from `scitex_specsheet`.

| Function | What it checks |
| --- | --- |
| `verify_sheet(sheet, originals, start="")` | Checks that the sheet quotes the originals without additions or omissions. |
| `verify_quotes(sheet, originals, start="")` | Checks that every quoted cell appears in the originals as whole sentences. |
| `why_not(path)` | Looks up the saved verification for the file and returns a reason and its record, if available. |

```python
from scitex_specsheet import verify_sheet, why_not

result = verify_sheet("sheet.html", ["specification.pdf"])
reason, record = why_not("sheet.html")
```

`__version__` reports the installed distribution version, or `0.0.0+local` when
distribution metadata is unavailable.
