#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Usage: bash examples/03_columns_and_excerpts.sh NEW_FOLDER" >&2
  exit 2
fi

python - "$1" <<'PY'
"""Make an invented reading sheet and its two-page PDF."""

import sys
import json
from pathlib import Path

from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages.build import run

COLUMNS = [
    ("spec", "仕様書", True),
    ("proposal", "応札仕様書", True),
    ("capability", "技術的裏付け", True),
    ("implementation", "実装", False),
    ("checks", "確認事項", False),
    ("video", "動画", False),
]
WORDS = ("The green light marks the start.", "Turn the dial one notch.")


def make_example(folder):
    src = folder / "src"
    src.mkdir(parents=True)
    pdf = load_pymupdf()
    with pdf.open() as document:
        for words in WORDS:
            document.new_page().insert_text((54, 72), words, fontsize=16)
        document.save(src / "manual.pdf")
    (src / "config.yaml").write_text(
        "columns:\n"
        + "".join(
            f"  - {{key: {key}, label: {label}, print: {str(paper).lower()}}}\n"
            for key, label, paper in COLUMNS
        ),
        encoding="utf-8",
    )
    case = {
        "lang": "ja",
        "draft": True,
        "client": "読み手",
        "vendor": "作り手",
        "project": "練習用の表示灯",
        "title": "表示灯の手順",
        "date": "2030-01-01",
        "version": "1",
        "video": "",
        "spec_text": "manual.pdf",
        "capability_open": True,
        "documents": {"manual.pdf": {"cutout": True}},
        "rows": [
            {
                "group": "表示灯",
                "ref": "1",
                "source": "manual.pdf",
                "spec": "\n".join(WORDS),
                "proposal_source": "手順案",
                "proposal": "緑の印とつまみで操作します。",
                "capability": "表示灯とつまみの図",
                "capability_source": "練習用の説明",
                "implementation": "つまみを一目盛り回した。",
                "status": "draft",
                "clips": [],
                "checks": ["緑の印を確認した"],
                "excerpts": [
                    {
                        "column": "spec",
                        "document": "manual.pdf",
                        "parts": [
                            {"page": 1, "quote": WORDS[0]},
                            {"page": 2, "printed_page": 7, "quote": WORDS[1]},
                        ],
                    }
                ],
            }
        ],
    }
    (src / "case.json").write_text(
        json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    run(folder, build=True)
    return folder / "index.html"


print(make_example(Path(sys.argv[1]).resolve()))
PY
