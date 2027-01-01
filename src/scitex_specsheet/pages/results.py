"""Render proof values from local JUnit reports."""

import re
from collections import Counter
from copy import deepcopy
from datetime import date
from itertools import chain
from xml.etree import ElementTree as ET

from ..storage import english_name
from ._case import proof_parts, require

NAME = r"[A-Za-z0-9_-]+"
TOKEN = re.compile(r"\{(" + NAME + r")\.(" + NAME + r")\}")
FIELDS = ("passed", "failed", "skipped", "date")


class _JUnitTree(ET.TreeBuilder):
    def doctype(self, name, public_id, system_id):
        raise ValueError("DOCTYPE declarations are forbidden in JUnit XML")


def _tag(element):
    return element.tag.rsplit("}", 1)[-1]


def _counts(element, filename):
    tag = _tag(element)
    if tag == "testcase":
        states = {_tag(child) for child in element}
        if states & {"failure", "error"}:
            return Counter(failed=1)
        if "skipped" in states:
            return Counter(skipped=1)
        return Counter(passed=1)
    totals = Counter()
    if tag not in {"testsuite", "testsuites"}:
        return totals
    for child in element:
        totals.update(_counts(child, filename))
    declared = 0
    for attribute in ("failures", "errors"):
        try:
            count = int(element.get(attribute, "0"))
        except ValueError as error:
            raise ValueError(
                f"{filename}: JUnit {attribute} must be a whole number"
            ) from error
        require(count >= 0, f"{filename}: JUnit {attribute} must not be negative")
        declared += count
    require(
        declared <= totals["failed"],
        f"{filename}: {tag} declares {declared} failures or errors but only "
        f"{totals['failed']} failed testcases are present",
    )
    return totals


def _report(path):
    require(
        not path.is_symlink() and path.is_file(),
        f"{path.name}: provide a local JUnit XML file",
    )
    try:
        root = ET.parse(path, parser=ET.XMLParser(target=_JUnitTree())).getroot()
    except (ET.ParseError, OSError, ValueError) as error:
        raise ValueError(f"{path.name}: cannot read JUnit XML ({error})") from error
    require(
        _tag(root) in {"testsuite", "testsuites"},
        f"{path.name}: expected a JUnit XML report",
    )
    totals = _counts(root, path.name)
    require(totals.total(), f"{path.name}: JUnit XML has no tests")
    dates = []
    for element in root.iter():
        if _tag(element) in {"testsuite", "testsuites"}:
            timestamp = element.get("timestamp", "")
            try:
                dates.append(date.fromisoformat(timestamp[:10]).isoformat())
            except ValueError:
                pass
    values = {key: totals[key] for key in ("passed", "failed", "skipped")}
    return {**values, "date": min(dates, default="")}


def render_results(case, src):
    """Return render data with proof tokens filled in, leaving source case data intact."""
    sources = case.get("results", {})
    require(isinstance(sources, dict), "case.results must map names to JUnit XML files")
    resolved = {}
    for name, filename in sources.items():
        require(
            re.fullmatch(NAME, name)
            and english_name(filename)
            and filename.endswith(".xml"),
            f"case.results: use a short name and a local .xml filename for {name!r}",
        )
        resolved[name] = _report(src / filename)

    def replace(token):
        name, key = token.groups()
        if name not in resolved and key not in FIELDS:
            return token[0]
        require(name in resolved, f"proof {token[0]}: add {name!r} to case.results")
        require(
            key in FIELDS, f"proof {token[0]}: use passed, failed, skipped, or date"
        )
        value = resolved[name][key]
        require(
            key != "date" or value,
            f"{sources[name]}: {token[0]} needs a JUnit timestamp",
        )
        return str(value)

    rendered = deepcopy(case)
    entries = chain(
        rendered["rows"],
        (item for row in rendered["rows"] for item in row.get("agreed", [])),
        rendered.get("agreed", []),
    )
    for entry in entries:
        if "proof" not in entry:
            continue
        if isinstance(entry["proof"], list):
            entry["proof"] = [
                {**item, "text": TOKEN.sub(replace, item.get("text", ""))}
                if isinstance(item, dict)
                else TOKEN.sub(replace, item)
                for item in entry["proof"]
            ]
            continue
        text, clips = proof_parts(entry)
        filled = TOKEN.sub(replace, text)
        if filled != text:
            entry["proof"] = (
                {**entry["proof"], "text": filled}
                if isinstance(entry["proof"], dict)
                else filled
            )
    return rendered
