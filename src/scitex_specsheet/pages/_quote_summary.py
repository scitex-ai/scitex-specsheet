"""Summarize quotation coverage and identify unanswered clauses."""

from html import escape

from ._case import say
from .quotes import quote_report


UNANSWERED = "未対応：当社の書類に、答えの文がありません"
UNANSWERED_EN = "Open: our documents do not answer this"


def unanswered(row, case):
    """A clause that asks something of us and that our papers do not answer."""
    answered = row.get("proposal") or row.get("capability")
    return (
        "proposal_text" in case
        and not answered
        and row["implementation"].strip() != "—"
    )


def quote_line(case, src):
    """A red line above the table: a missing part of the specification, or unanswered clauses.

    Nothing stands there when all is well. The build reports the check instead.
    """
    lang = case.get("lang")
    whole, words = (
        quote_report(case, src)
        if case.get("spec_text")
        else (
            False,
            say(
                lang,
                "仕様書の原本を、登録していません。",
                "The original specification is not registered.",
            ),
        )
    )
    parts = [] if whole else [words]
    open_rows = sum(unanswered(row, case) for row in case["rows"])
    if open_rows:
        parts.append(
            say(
                lang,
                f"当社の書類に答えのない項目：{open_rows} 件（「未対応」の行）。",
                f"Items our documents do not answer: {open_rows} (rows marked Open).",
            )
        )
    text = say(lang, "", " ").join(parts)
    return f'<p id="quoted" class=short>{escape(text)}</p>' if text else ""
