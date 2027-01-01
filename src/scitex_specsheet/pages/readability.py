"""Read-only checks for common readability problems in a sheet case."""

import ipaddress
import re
from collections import Counter
from pathlib import Path

from .. import storage
from . import project
from ._case import read_object, require
from ._matching_lists import prepare_lists
from ._tick_hints import COMPLETED, tick_hints
from .columns import configured_columns
from .result_links import FILE_ENDINGS, words_only

LIMITS = {
    "max_rows": 60,
    "max_points": 5,
    "max_answer_chars": 220,
    "max_sentence_chars": 70,
}
POINT = re.compile(r"(?m)^\s*(?:[-*+]\s+|\d+[.)]\s+|[・●○▪•])")
SENTENCE = re.compile(r"[。！？!?]+|\.(?=\s|$)|\n")
HASH = re.compile(
    r"(?i)\b(?=[a-f0-9]{12,128}\b)(?=[a-f0-9]*[a-f])(?=[a-f0-9]*\d)[a-f0-9]+\b"
)
HOME = re.compile(r"(?i)(?:~/|/(?:home|users)/|\b[A-Z]:\\users\\|%userprofile%)")
IP = re.compile(
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b|(?<![\w:])(?:[0-9a-fA-F:]*:[0-9a-fA-F:]+)(?![\w:])"
)
DONE = re.compile(
    r"(?i)^(?:(?:done|completed|implemented)\b|実装済み|対応済み|実装した|対応した|確かめたこと|確認したこと)"
)
PLAN = re.compile(
    r"(?i)\b(?:will|plan(?:ned|ning)? to|not yet|todo|scheduled to)\b|予定|検討中|未実装"
)
PROTOTYPE = re.compile(r"(?i)\bprototypes?\b|試作|プロトタイプ")
IMPLEMENTED = {"implemented", "実装済み", "実装した"}
STATE = re.compile(r"(?im)^\s*\*\*(?:状態|status)\s*[:：]\s*([^*\r\n]+)\*\*")

JAPANESE_BULLET = r"・[ \t\u3000]*"
BOX = re.compile(rf"^(?:[-*+]\s+|{JAPANESE_BULLET})?\[([ xX])\]")
OPEN_TASK = re.compile(rf"(?m)^[ \t\u3000]*(?:[-*] +|{JAPANESE_BULLET})\[ \][ \t]+\S")
VAGUE = re.compile(
    r"適宜|随時|必要に応じて|適切に|(?i:\b(?:as appropriate|as needed|in due course)\b)"
)


def _files(folder):
    repository = project.legacy_repository(folder) or project.repository(folder)
    kept = repository / storage.PROJECT_DIR
    require(kept.resolve() == kept, f"{kept}: use a real sheet directory")
    for source in (kept, repository / "src", storage.legacy_sheet_dir(repository)):
        case_path = source / "case.json"
        if not case_path.is_symlink() and case_path.is_file():
            return case_path, source / "config.yaml"
    raise ValueError(
        "No case.json found. Choose a repository or folder with src/case.json."
    )


def _options(config):
    options = config.get("readability", {})
    require(isinstance(options, dict), "config.yaml readability must be a mapping")
    words = options.get("forbidden_words", [])
    require(
        isinstance(words, list)
        and all(isinstance(word, str) and word.strip() for word in words),
        "config.yaml readability.forbidden_words must be a list of nonempty text",
    )
    overrides = {
        key: value for key, value in options.items() if key != "forbidden_words"
    }
    for key, value in overrides.items():
        require(
            key in LIMITS and type(value) is int and value >= 0,
            f"config.yaml readability {key!r}: use a known limit and a nonnegative integer",
        )
    return {**LIMITS, **overrides}, tuple(word.strip().casefold() for word in words)


def _has_forbidden_word(text, words):
    folded = text.casefold()
    return any(word in folded for word in words)


def _marked_implemented(row):
    if row.get("status", "").strip().casefold() in IMPLEMENTED:
        return True
    return any(
        marker.strip().casefold() in IMPLEMENTED
        for marker in STATE.findall(row.get("implementation", ""))
    )


def _length(text):
    return sum(not character.isspace() for character in text)


def _local_address(text):
    if re.search(r"(?i)\blocalhost\b", text):
        return True
    for token in IP.findall(text):
        try:
            address = ipaddress.ip_address(token)
        except ValueError:
            continue
        if (
            address.is_loopback
            or address.is_private
            or address.is_link_local
            or address.is_unspecified
        ):
            return True
    return False


def _plan_in_done(answer, status):
    done = status in {"shown", "implemented", "done", "実装済み", "対応済み"}
    for line in answer.splitlines():
        line = line.strip()
        if line.startswith("#"):
            done = bool(DONE.match(line.lstrip("# ")))
        else:
            box = BOX.match(line)
            completed = box[1].lower() == "x" if box else done
            if completed and PLAN.search(line):
                return True
    return False


def _text_hints(text):
    if HASH.search(text):
        yield "contains a hash."
    if _local_address(text):
        yield "contains a local address."
    if HOME.search(text):
        yield "contains a home path."
    vague = sorted(set(match.casefold() for match in VAGUE.findall(text)))
    if vague:
        yield f"vague wording: {', '.join(vague)}."


def _answer_hints(answer, status, limits, *, check_points):
    points = len(POINT.findall(answer))
    if check_points and points > limits["max_points"]:
        yield f"{points} points exceeds the per-answer limit of {limits['max_points']}."
    length = _length(answer)
    if length > limits["max_answer_chars"]:
        yield f"{length} answer characters exceeds the limit of {limits['max_answer_chars']}."
    longest = max(map(_length, SENTENCE.split(answer)), default=0)
    if longest > limits["max_sentence_chars"]:
        yield f"a sentence has {longest} characters, above the limit of {limits['max_sentence_chars']}."
    if _plan_in_done(answer, status):
        yield "a plan appears among completed work."


def _entry_hints(entry, label, limits, forbidden_words, *, allow_open=False):
    require(isinstance(entry, dict), f"{label} must be an object")
    reason = entry.get("read_exception")
    if reason is not None:
        require(
            isinstance(reason, str) and reason.strip(),
            f"{label}.read_exception needs a reason",
        )
        return
    status = entry.get("status", "")
    require(isinstance(status, str), f"{label}.status must be text")
    text = []
    for key in ("text", "proposal", "capability", "implementation"):
        value = entry.get(key, "")
        require(isinstance(value, str), f"{label}.{key} must be text")
        text.append(value)
    proof = entry.get("proof", "")
    items = proof if isinstance(proof, list) else [proof]
    lines = [item.get("text", "") if isinstance(item, dict) else item for item in items]
    require(
        all(isinstance(line, str) for line in lines), f"{label}.proof must contain text"
    )
    for line in lines:
        name = words_only(line).strip().strip("`").removeprefix("src/")
        if storage.english_name(name) and name.lower().endswith(FILE_ENDINGS):
            yield f"{label}: proof only names a file. Say what the file shows."
            break
    proof = "\n".join(lines)
    yield from (f"{label}: {hint}" for hint in _text_hints("\n".join([*text, proof])))
    checks = entry.get("checks", [])
    if isinstance(checks, list):
        checks = [check for check in checks if isinstance(check, str)]
        text.extend(checks)
    else:
        checks = []
    for number, tick in enumerate(
        COMPLETED.findall(entry.get("implementation", "")), 1
    ):
        for hint in tick_hints(tick):
            yield f"{label}, tick {number}: {hint}"
    for number, check in enumerate(checks, 1):
        for hint in tick_hints(check):
            yield f"{label}, check {number}: {hint}"
    if any(_has_forbidden_word(field, forbidden_words) for field in [*text, proof]):
        yield f"{label}: contains wording listed in readability.forbidden_words."
    for key in ("implementation", "proposal"):
        answer = entry.get(key, "")
        if answer:
            if key == "implementation" and not allow_open and OPEN_TASK.search(answer):
                yield f"{label} {key}: contains an open task box."
            for hint in _answer_hints(
                answer,
                status if key == "implementation" else "",
                limits,
                check_points=not allow_open,
            ):
                yield f"{label} {key}: {hint}"


def read(folder):
    case_path, config_path = _files(Path(folder))
    case = read_object(case_path)
    config = project._config(config_path)
    limits, forbidden_words = _options(config)
    rows = case.get("rows")
    require(isinstance(rows, list), "case.rows must be a list")
    columns = configured_columns({**config, **case})
    case, _ = prepare_lists(case, columns)
    rows = case["rows"]
    notes = case.get("notes", [])
    require(
        isinstance(notes, list) and all(isinstance(note, str) for note in notes),
        "case.notes must be a list of text notes",
    )
    prototype = any(PROTOTYPE.search(note) for note in notes)
    hints = []
    for number, note in enumerate(notes, 1):
        if _has_forbidden_word(note, forbidden_words):
            hints.append(
                f"Note {number}: contains wording listed in readability.forbidden_words."
            )
    if len(rows) > limits["max_rows"]:
        hints.append(
            f"Sheet has {len(rows)} rows, above the limit of {limits['max_rows']}."
        )
    repeated = Counter()
    for index, row in enumerate(rows, 1):
        ref = row.get("ref", index) if isinstance(row, dict) else index
        label = f"Row {ref}"
        hints.extend(
            _entry_hints(
                row,
                label,
                limits,
                forbidden_words,
                allow_open=isinstance(case.get("proof_check"), dict),
            )
        )
        if not row.get("read_exception"):
            if prototype and _marked_implemented(row):
                hints.append(
                    f"{label}: marked implemented but the case notes say prototype. "
                    "Align the row status and notes."
                )
            checks = row.get("checks", [])
            require(
                isinstance(checks, list)
                and all(isinstance(check, str) for check in checks),
                f"{label}.checks must be a list of text",
            )
            repeated.update(
                {
                    " ".join(check.casefold().split())
                    for check in checks
                    if check.strip()
                }
            )
        agreements = row.get("agreed", [])
        require(isinstance(agreements, list), f"{label}.agreed must be a list")
        for number, entry in enumerate(agreements, 1):
            hints.extend(
                _entry_hints(
                    entry, f"{label}, agreement {number}", limits, forbidden_words
                )
            )
    standalone = case.get("agreed", [])
    require(isinstance(standalone, list), "case.agreed must be a list")
    for number, entry in enumerate(standalone, 1):
        hints.extend(
            _entry_hints(
                entry, f"Standalone agreement {number}", limits, forbidden_words
            )
        )
    for count in sorted(repeated.values(), reverse=True):
        if count > 4:
            hints.append(f"A repeated check appears in {count} rows.")
    return hints
