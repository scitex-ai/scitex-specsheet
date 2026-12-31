#!/usr/bin/env bash
# An invented specification and a sheet that changes one word: the check fails.
set -eu
if ! command -v scitex-specsheet >/dev/null; then
    echo "Install scitex-specsheet from the checkout before running this example." >&2
    exit 127
fi
work=$(mktemp -d)
printf '1. The kiosk shall print a receipt.\n' > "$work/spec.md"
printf '%s' "<p>version v1.0 2030-01-01 09:00</p><div class='columns'><div>Specification</div></div>" \
    "<article><div>1. The kiosk shall show a receipt.</div></article>" > "$work/sheet.html"
status=0
result=$(SCITEX_SPECSHEET_TITLES= SCITEX_SPECSHEET_DIR="$work/state" scitex-specsheet sheet validate "$work/sheet.html" "$work/spec.md") || status=$?
printf '%s\n' "$result"
expected=$'    original: print\n    ours:     show\nFAIL: sheet.html, 1 findings'
if [[ "$status" -eq 1 && "$result" == *"$expected" ]]; then
    echo "Verifier exit code: 1 (the example found the intentional change)"
else
    echo "Expected exactly the change from print to show; verifier exited $status." >&2
    exit 1
fi
