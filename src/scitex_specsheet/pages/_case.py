"""Shared case checks and language settings for validation and rendering."""

import json
import re

REFERENCES = "excerpts.references.json"

TASK = re.compile(r"\[([ xX])\][ \t]+(\S.*)")
PICTURE = re.compile(
    r"[ \t\u3000]*!\[([^\]\n]+)\]\(src/([A-Za-z0-9_-][A-Za-z0-9_.-]*\.(?:png|jpe?g|svg))\)[ \t]*"
)


def read_object(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(
            f"{path}: file missing. Restore it or choose the correct sheet folder."
        ) from error
    except json.JSONDecodeError as error:
        raise ValueError(
            f"{path}: invalid JSON at line {error.lineno}, column {error.colno}. "
            "Fix the syntax and try again."
        ) from error
    except UnicodeError as error:
        raise ValueError(
            f"{path}: save this JSON file as UTF-8 and try again."
        ) from error
    require(
        isinstance(data, dict),
        f"{path}: expected a JSON object. Use braces around its fields.",
    )
    return data


def japanese(case):
    """A page is in English unless its case says "lang": "ja"."""
    return case.get("lang") == "ja"


def say(lang, ja, en):
    return ja if lang == "ja" else en


def require(condition, message):
    if not condition:
        raise ValueError(message)


AGREEMENT_KINDS = {
    "adjusted": ("調整", "Adjusted"),
    "added": ("追加", "Added"),
    "settled": ("確定", "Settled"),
}
AGREEMENT_STATES = {"decided", "proposed"}


def pictures(text):
    return [
        m[2]
        for m in map(PICTURE.fullmatch, text.replace("\r\n", "\n").split("\n"))
        if m
    ]


def proof_parts(entry):
    proof = entry.get("proof", "")
    return (
        (proof, [])
        if isinstance(proof, str)
        else (proof.get("text", ""), proof.get("clips", []))
    )


def implementation_parts(case):
    """Yield every rendered implementation and proof with its case.json path."""
    groups = [(row, f"row {i}") for i, row in enumerate(case["rows"])]
    groups.extend(
        (item, f"row {i}.agreed[{j}]")
        for i, row in enumerate(case["rows"])
        for j, item in enumerate(row.get("agreed", []))
    )
    groups.extend(
        (item, f"case.agreed[{i}]") for i, item in enumerate(case.get("agreed", []))
    )
    for entry, where in groups:
        yield where, entry.get("implementation", ""), entry.get("clips", [])
        proof = entry.get("proof")
        if isinstance(proof, list):
            for index, item in enumerate(proof, 1):
                text = item.get("text", "") if isinstance(item, dict) else item
                yield f"{entry.get('ref') or where}: proof[{index}]", text, []
        elif "proof" in entry:
            text, clips = proof_parts(entry)
            yield where + ".proof", text, clips


# Column headers: bid cases name the documents themselves,
# 仕様書 and 応札仕様書; a job whose specification the vendor wrote says so.
COLUMN_LABELS = {
    "bid": {"spec": "仕様書", "proposal": "応札仕様書"},
    "commissioned": {"spec": "仕様書（仮；弊社が作製）", "proposal": "提案書"},
}


ENGLISH_COLUMNS = {
    "bid": {"spec": "Specification", "proposal": "Proposal"},
    "commissioned": {
        "spec": "Draft specification (by the vendor)",
        "proposal": "Proposal",
    },
}


def column_labels(case):
    """The 仕様/提案 column headers: a preset name or {"spec": ..., "proposal": ...}."""
    value = case.get("column_labels", "bid")
    labels = (
        (COLUMN_LABELS if japanese(case) else ENGLISH_COLUMNS).get(value)
        if isinstance(value, str)
        else value
    )
    require(
        isinstance(labels, dict)
        and set(labels) == {"spec", "proposal"}
        and all(isinstance(v, str) and v.strip() for v in labels.values()),
        f"column_labels must be {sorted(COLUMN_LABELS if japanese(case) else ENGLISH_COLUMNS)} or {{spec, proposal}}: {value!r}",
    )
    return labels


# One form for 実装 on every page: the state first, then what
# was done, how it was seen, what is left, and our proposal where a decision is asked.
STATES = (
    "実装した",
    "一部を実装した",
    "試作した",
    "まだ実装していない",
    "対応した",
    "対応中",
    "まだ対応していない",
)
PARTS = ("したこと", "確かめたこと", "残り", "当社案")


def check_form(rows):
    """Only our source is checked; what is edited on the page is free."""
    wrong = []
    for row in rows:
        lines = [
            line
            for line in row["implementation"].replace("\r\n", "\n").split("\n")
            if line.strip()
        ]
        if lines == ["—"]:  # a heading row
            continue
        state = re.fullmatch(r"\*\*状態：(.+)\*\*", lines[0])
        parts = [line[3:].strip() for line in lines if line.startswith("## ")]
        why = (
            "the first line must be **状態：…** with one of " + "、".join(STATES)
            if not state or state[1] not in STATES
            else "headings must be " + "、".join(PARTS) + " in this order"
            if not parts or parts != [p for p in PARTS if p in parts]
            else "after the state comes a heading"
            if not lines[1].startswith("## ")
            else "a heading without text"
            if any(
                a.startswith("## ") and b.startswith("## ")
                for a, b in zip(lines, lines[1:] + ["## "])
            )
            else ""
        )
        if why:
            wrong.append(f"{row['ref']}: {why}")
    require(not wrong, "実装 is not in the agreed form\n" + "\n".join(wrong))
