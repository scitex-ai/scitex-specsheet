"""Check that a sheet quotes its specification completely and word for word."""

import difflib
import hashlib
import html.parser
import json
import os
import re
import subprocess
from bisect import bisect_right
from collections import Counter
from datetime import datetime
from pathlib import Path

from ._pdf import load_pymupdf
from . import source

SPACE = re.compile('\\s+')
# Column titles that mark the quoted column, compared after spaces are removed.
TITLES = r"(仕様書?|要求(仕様|事項)?|要件)(の(原文|本文|全文|文))?(（.*）|\(.*\))?|(?i:specifications?|requirements?)(\(.*\))?"
CLAUSE = re.compile('[0-9０-９]{1,2}[.．、)）]|[（(][0-9０-９ア-ンa-z]{1,2}[)）]|第[0-9０-９]+|[①-⑳]|[ア-ン][.．、]?(?=[^ァ-ヶー])|[・※•●■▪◆➢✓]|[0-9０-９]{1,2}(?=[^0-9０-９.．,，%％])')
EXCEPTION = re.compile('ただし|但し|なお|この場合|その際|※')
SMALL = 8.0
WHITE = 16777215
# The printed reading sheet uses this fill for the source/reference band.
PDF_LABEL_FILL = (227, 232, 237)
PDF_PAGE_LABEL = r'(?:p(?:age)?\.\s*|p(?:age)?\s+)\d+(?:\s*/\s*\d+)?'
PDF_CLAUSE_NUMBER = r'\d+(?:[.．]\d+)*'
PDF_LABEL = re.compile(
    rf'(?:{PDF_PAGE_LABEL}|(?:clause|section|requirement)\s+{PDF_CLAUSE_NUMBER}|'
    r'第?\s*\d+\s*(?:頁|ページ|項))',
    re.IGNORECASE,
)
PDF_BAND_LABEL = re.compile(
    r'(?:(?:specifications?|requirements?|仕様書|要件)\s*)?'
    rf'(?:{PDF_PAGE_LABEL}\s+)?{PDF_CLAUSE_NUMBER}[.)）]?',
    re.IGNORECASE,
)
# These versions already used the current HTML reader.
COMPATIBLE_HTML_VERSIONS = {'d84bedd449c037e1', '383f846d9b324865', 'fa406f20890d7c8d'}

def _column_titles():
    pattern = os.environ.get("SCITEX_SPECSHEET_TITLES") or TITLES
    try:
        return re.compile(pattern)
    except re.error as error:
        raise ValueError(
            f"SCITEX_SPECSHEET_TITLES is invalid ({error}). Correct the pattern or unset the variable."
        ) from error


def squeeze(text):
    return SPACE.sub('', text).translate(source.BULLETS)

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
STAMP = re.compile('(?:版|案|[Vv]ersion)\\s*(v\\d+\\.\\d+)?\\s*(20\\d\\d-\\d\\d-\\d\\d \\d\\d:\\d\\d)(?:\\s*[｜|]\\s*仕様書[:：]\\s*([^\\n<]{1,120}))?')

def printed_version(path):
    path = Path(path)
    if path.suffix == '.html':
        text = re.sub('<(script|style)\\b.*?</\\1>', ' ', path.read_text(encoding='utf-8'), flags=re.S)
        text = html.unescape(re.sub('<[^>]+>', '\n', re.sub('</?(?:b|span|small)\\b[^>]*>', ' ', text)))
    else:
        with load_pymupdf().open(path) as doc:
            text = doc[0].get_text()
    found = STAMP.search(re.sub('[ \\t\\u3000]+', ' ', text)[:6000])
    return {'number': found[1], 'stamp': found[2], 'specification': (found[3] or '').strip() or None} if found else None

def _record_error(path):
    return f'{path}: invalid saved verification record. Move it out of the passes folder and verify again.'


def _read_saved_record(path):
    try:
        record = json.loads(path.read_text(encoding='utf-8'))
    except ValueError as error:
        raise ValueError(_record_error(path)) from error
    if not isinstance(record, dict):
        raise ValueError(_record_error(path))
    notes = record.get('notes')
    if notes is not None and not isinstance(notes, str):
        raise ValueError(_record_error(path))
    if not notes and record.get('settled_sha256') and not isinstance(record.get('file'), str):
        raise ValueError(_record_error(path))
    return record


def version_findings(ours, printed):
    if printed is None:
        return [{'kind': 'no version', 'ours': Path(ours).name, 'text': 'print "version v1.0 2030-01-01 09:00" (or 版 …) under the title'}]
    mine, out = (digest(ours), [])
    for place in store().glob('*.json'):
        old = _read_saved_record(place)
        try:
            same = Path(old['file']) == Path(ours).resolve() and old['sha256'] != mine and old['result'] == 'PASS'
            if same and old.get('version') and printed['number'] and (old['version']['number'] == printed['number']) and (old['version']['stamp'] != printed['stamp']):
                out.append({'kind': 'same version', 'ours': Path(ours).name, 'text': f"{printed['number']} was already given to the content of {old['version']['stamp']}: count up"})
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(_record_error(place)) from error
    return out[:1]

def version():
    from .storage import VERIFIER_VERSION_ALIASES

    here = Path(__file__).resolve()
    fingerprint = hashlib.sha256(here.read_bytes() + here.with_name('source.py').read_bytes()).hexdigest()[:16]
    return VERIFIER_VERSION_ALIASES.get(fingerprint, fingerprint)

def store():
    from .storage import home

    return home() / 'passes'

class Text:

    def __init__(self):
        self.text, self.places, self.before = ('', [], 0)
        self.original_ends = []

    def add(self, line, place):
        line = squeeze(line)
        self.text += line
        self.places += [place] * len(line)

    def place(self, at):
        if not self.places:
            return '-'
        return self.places[min(at, len(self.places) - 1)]

def _cut(text, start):
    if text.text.count(start) != 1:
        raise ValueError(f'--from must stand exactly once in the original, found {text.text.count(start)}: {start}')
    at = text.text.index(start)
    rest = Text()
    rest.text, rest.places = (text.text[at:], text.places[at:])
    rest.before = at
    rest.original_ends = [end - at for end in text.original_ends if end > at]
    return rest


def _read_pdf(path, readings):
    pymupdf = load_pymupdf()

    first, second = Counter(), Counter()
    unread = []
    with pymupdf.open(path) as doc:
        numbers = []
        for n, page in enumerate(doc, 1):
            numbers.append(source.page_numbers(page))
            text = squeeze(page.get_text())
            second.update(text)
            if not text and (page.get_images() or page.get_drawings()):
                unread.append({'kind': 'no text', 'file': path.name, 'page': n})
    for n in source.picture_pages(path):
        if {'kind': 'no text', 'file': path.name, 'page': n} not in unread:
            unread.append({'kind': 'picture', 'file': path.name, 'page': n})
    for name, option in (('content order', ['-raw']), ('reading order', [])):
        out = subprocess.run(['pdftotext', *option, str(path), '-'], check=True, capture_output=True, timeout=120)
        for n, body in enumerate(out.stdout.decode('utf-8').split('\x0c')[:len(numbers)], 1):
            lines = source.without_numbers(body.splitlines(), numbers[n - 1])
            if name == 'content order':
                normalized = Counter(squeeze(''.join(lines)))
                first.update(normalized)
                second -= Counter(squeeze(body)) - normalized
            for k, line in enumerate(lines, 1):
                readings[name].add(line, f'{path.name} p.{n} line {k}')
    if second and first != second:
        lost, more = (''.join((second - first).elements()), ''.join((first - second).elements()))
        unread.append({'kind': 'readers differ', 'file': path.name, 'text': f'two PDF readers do not find the same characters: {lost[:60]!r} / {more[:60]!r}'})
    return unread


def original(paths, start=''):
    readings = {'content order': Text(), 'reading order': Text()}
    unread_by_original = []
    for path in map(Path, paths):
        if path.suffix == '.md':
            for n, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                line = re.sub('^#+\\s|\\*\\*|`', '', line)
                for reading in readings.values():
                    reading.add(line, f'{path.name} line {n}')
            unread_by_original.append([])
        else:
            unread_by_original.append(_read_pdf(path, readings))
        for reading in readings.values():
            reading.original_ends.append(len(reading.text))
    if Counter(readings['reading order'].text) != Counter(readings['content order'].text):
        del readings['reading order']
    if start:
        ends = readings['content order'].original_ends
        readings = {name: _cut(reading, squeeze(start)) for name, reading in readings.items()}
        content = readings['content order']
        first_original = bisect_right(ends, content.before)
        unread_by_original = unread_by_original[first_original:]
        # The anchor page number applies only to the original that contains it.
        page_match = re.search(r' p\.(\d+) line \d+\Z', content.places[0])
        if page_match:
            first_page = int(page_match[1])
            unread_by_original[0] = [
                finding for finding in unread_by_original[0]
                if finding.get('page', first_page) >= first_page
            ]
    return readings, [finding for findings in unread_by_original for finding in findings]

def _column(page, titles, drawings):
    heads = [box for box, text, _, _ in source.page_lines(page) if titles.fullmatch(squeeze(text))]
    drawn = [d['rect'] for d in drawings]
    upright = [r for r in drawn if r.width < 2 and r.height > 5]
    cells = [r for r in drawn if r.width > 20 and r.height > 8 and (r.height < page.rect.height * 0.98)]
    for box in heads:
        middle, line = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        bars = [r for r in cells if r.x0 <= middle <= r.x1 and r.y0 <= line <= r.y1 and (r.height < 60)]
        rules = [r for r in upright if r.y0 <= line + 40 and r.y1 >= line]
        if not bars and len(rules) < 2:
            continue
        lefts = [r.x0 for r in bars] + [r.x0 for r in rules if r.x0 < middle]
        below = [r for r in upright if r.y1 > box[3]]
        rights = [r.x1 for r in bars] + [r.x0 for r in below if r.x0 > middle]
        if not lefts or not rights:
            continue
        right = min(rights)
        if any(bars) and right == min((r.x1 for r in bars)) and any((box[2] < other[0] < right and abs(other[1] - box[1]) < 5 for other, *_ in source.page_lines(page))):
            continue
        ends = [r.y1 for r in upright if abs(r.x0 - right) < 3] + [r.y1 for r in cells if abs(r.x1 - right) < 3 or abs(r.x0 - right) < 3]
        return (max(lefts), right, max([r.y1 for r in bars] or [box[3]]), max(ends or [page.rect.height]), box)
    return None

def _unpainted_pdf_boxes(page):
    pymupdf = load_pymupdf()

    painted, unpainted = set(), {}
    for span in page.get_texttrace():
        invisible = span['type'] == 3 or span.get('opacity', 1) == 0
        for code, _, origin, box in span['chars']:
            if code <= 0 or chr(code).isspace():
                continue
            if invisible:
                unpainted[code, origin] = box
            else:
                painted.add((code, origin))

    # A clipping-only glyph may be extracted without a corresponding paint trace.
    raw = page.get_text('rawdict', flags=pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES)
    for block in raw['blocks']:
        for line in block.get('lines', []):
            for span in line['spans']:
                if span.get('alpha') == 0:
                    for item in span['chars']:
                        char = item['c']
                        if len(char) == 1 and not char.isspace():
                            unpainted.setdefault((ord(char), item['origin']), item['bbox'])
    # A visible stroke can paint the glyph even when the fill is transparent.
    return [box for glyph, box in unpainted.items() if glyph not in painted]


def _require_painted_pdf_text(boxes, rect, path, page_number):
    for x0, y0, x1, y1 in boxes:
        if rect.x0 <= (x0 + x1) / 2 <= rect.x1 and rect.y0 <= (y0 + y1) / 2 <= rect.y1:
            raise ValueError(
                f'{Path(path).name} page {page_number}: invisible text in the specification column. '
                'Export a PDF with visible text and verify again.'
            )


def sheet_pdf(path):
    pymupdf = load_pymupdf()
    titles = _column_titles()
    text, labels, findings, pages = (Text(), [], [], 0)
    with pymupdf.open(path) as doc:
        for n, page in enumerate(doc, 1):
            drawings = page.get_drawings()
            area = _column(page, titles, drawings)
            if not area:
                continue
            pages += 1
            left, right, top, bottom, heading = area
            unpainted = _unpainted_pdf_boxes(page)
            _require_painted_pdf_text(unpainted, pymupdf.Rect(heading), path, n)
            _require_painted_pdf_text(
                unpainted, pymupdf.Rect(left - 2, top, right, bottom + 2), path, n
            )
            wide = [d['rect'] for d in drawings if d['rect'].x1 > right + 3 and d['rect'].width > 20]
            label_bands = [
                drawing['rect'] for drawing in drawings
                if tuple(round(value * 255) for value in drawing.get('fill') or ()) == PDF_LABEL_FILL
            ]
            row = 0
            for box, line, size, color in source.page_lines(page):
                middle = (box[1] + box[3]) / 2
                if not (left - 2 <= box[0] < right - 1 and top <= middle <= bottom + 2):
                    continue
                row += 1
                place = f'p.{n} line {row}'
                if color == WHITE:
                    findings.append({'kind': 'invisible', 'ours': place, 'text': line.strip()})
                    continue
                spans = any((w.x0 <= box[0] and w.x1 >= box[2] and (w.y0 <= middle <= w.y1) and (w.height < 60) for w in wide))
                if box[2] > right + 3 and (not spans) or box[3] > page.rect.height:
                    findings.append({'kind': 'cut', 'ours': place, 'text': line.strip()})
                if size < SMALL:
                    value = line.strip()
                    in_label_band = PDF_BAND_LABEL.fullmatch(value) and any(
                        band.x0 <= box[0] and box[2] <= band.x1
                        and band.y0 <= middle <= band.y1 for band in label_bands
                    )
                    if PDF_LABEL.fullmatch(value) or in_label_band:
                        labels.append(value)
                        continue
                text.add(line, place)
    if not pages:
        findings.append({'kind': 'no column', 'ours': Path(path).name, 'text': 'no specification column was found'})
    return (text, labels, findings)

class _HTMLReader(html.parser.HTMLParser):
    VOID = {
        'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link',
        'meta', 'param', 'source', 'track', 'wbr', 'path',
    }
    HIDDEN = {'script', 'style', 'template'}
    SCRIPTS = {
        'sup': str.maketrans('0123456789+-=()−', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾⁻'),
        'sub': str.maketrans('0123456789+-=()−', '₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎₋'),
    }

    def __init__(self):
        super().__init__()
        self.stack = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        parent_hidden = bool(self.stack and self.stack[-1][2])
        hidden = parent_hidden or 'hidden' in attrs or tag in self.HIDDEN
        # A hidden cell keeps its column, but inert markup inside it has no structure.
        if not parent_hidden:
            self.open_tag(tag, attrs, hidden)
        if tag not in self.VOID:
            classes = (attrs.get('class') or '').split()
            self.stack.append((tag, classes, hidden))

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                for j in range(len(self.stack) - 1, i - 1, -1):
                    if j == 0 or not self.stack[j - 1][2]:
                        self.close_tag(self.stack[j][0])
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.stack and self.stack[-1][2]:
            return
        for name, _, _ in reversed(self.stack):
            if name in self.SCRIPTS:
                data = data.translate(self.SCRIPTS[name])
                break
        self.add_text(data)

    def open_tag(self, tag, attrs, hidden):
        pass

    def close_tag(self, tag):
        pass


class _Page(_HTMLReader):
    def __init__(self):
        super().__init__()
        self.rows, self.cell, self.titles = [], -1, []

    def _inside(self, name):
        return any(name in classes for _, classes, _ in self.stack)

    def open_tag(self, tag, attrs, hidden):
        if tag == 'article' and not hidden:
            self.rows.append([])
            self.cell = -1
        elif tag == 'div' and self.stack and not self.stack[-1][2]:
            if self.stack[-1][0] == 'article':
                self.cell += 1
            elif 'columns' in self.stack[-1][1]:
                self.titles.append('')

    def add_text(self, data):
        if self._inside('columns') and self.titles and not any(t == 'button' for t, _, _ in self.stack):
            self.titles[-1] += data.strip()
        if self.rows and self.cell == 0 and any(t == 'article' for t, _, _ in self.stack):
            self.rows[-1].append((self._inside('cellHead'), data))


def sheet_html(path):
    titles = _column_titles()
    page = _Page()
    page.feed(Path(path).read_text(encoding='utf-8'))
    text, labels, findings = (Text(), [], [])
    if not page.titles or not titles.fullmatch(squeeze(page.titles[0])):
        findings.append({'kind': 'no column', 'ours': Path(path).name, 'text': f'first column: {page.titles[:1]}'})
    for n, row in enumerate(page.rows, 1):
        for head, data in row:
            if head:
                if squeeze(data):
                    labels.append(data.strip())
            else:
                text.add(data, f'row {n}')
    return (text, labels, findings)

def compare(ours, theirs):
    findings = []
    match = difflib.SequenceMatcher(None, theirs.text, ours.text, autojunk=False)
    for op, a, b, c, d in match.get_opcodes():
        if op == 'equal':
            continue
        kind = {'delete': 'missing', 'insert': 'added', 'replace': 'changed'}[op]
        findings.append({'kind': kind, 'original': theirs.place(a), 'ours': ours.place(c), 'original_text': theirs.text[a:b], 'text': ours.text[c:d]})
    for gone in [f for f in findings if f['kind'] == 'missing' and len(f['original_text']) > 3]:
        for new in findings:
            if new['kind'] == 'added' and new['text'] == gone['original_text']:
                gone.update(kind='moved', text=new['text'], ours=new['ours'])
                findings.remove(new)
                break
    return findings

def notes_of(ours, *, record=None):
    beside = Path(str(ours) + '.settled.json')
    if beside.is_file():
        return beside
    if record is None:
        saved = store() / (digest(ours) + '.json')
        if not saved.is_file():
            return beside
        record = _read_saved_record(saved)
    if record.get('notes'):
        return Path(record['notes'])
    if record.get('settled_sha256'):
        return Path(record['file'] + '.settled.json')
    return beside

def settled_entries(path):
    if not path.is_file():
        return []
    try:
        entries = json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as error:
        raise ValueError(f'{path.name}: {error}') from error
    if not isinstance(entries, list) or any(not isinstance(item, dict) for item in entries):
        raise ValueError(f'{path.name}: expected a list of settlement objects')
    for item in entries:
        kind = item.get('kind')
        if kind not in ('picture', 'no text', 'moved', 'cut short'):
            raise ValueError(f'{path.name}: only picture, no text, moved and cut short can be settled: {item}')
        if any(not isinstance(item.get(key), str) or not item[key].strip() for key in ('by', 'reason')):
            raise ValueError(f'{path.name}: name who looked (by) and what they saw (reason): {item}')
        if kind in ('picture', 'no text'):
            if not isinstance(item.get('file'), str) or type(item.get('page')) is not int:
                raise ValueError(f'{path.name}: {kind} needs a file name and page number')
        if kind == 'picture':
            words = item.get('words', [])
            if not isinstance(words, list) or any(not isinstance(word, str) for word in words):
                raise ValueError(f'{path.name}: picture words must be a list of strings')
        if kind in ('moved', 'cut short') and not isinstance(item.get('text'), str):
            raise ValueError(f'{path.name}: {kind} needs the affected text')
    return entries

def _only(piece, words):
    piece = squeeze(piece)
    for word in sorted(words, key=len, reverse=True):
        piece = piece.replace(word, '')
    return not piece

def _settle(findings, entries):
    words = {squeeze(w) for e in entries if e['kind'] == 'picture' for w in e.get('words', [])}
    pages = {(e['kind'], e['file'], e['page']) for e in entries if e['kind'] in ('picture', 'no text')}
    pieces = {(e['kind'], squeeze(e['text'])) for e in entries if e['kind'] in ('moved', 'cut short')}
    still, done = ([], [])
    for f in findings:
        ok = (f['kind'], f.get('file'), f.get('page')) in pages or (f['kind'], squeeze(f.get('text', ''))) in pieces or (f['kind'] == 'added' and _only(f['text'], words))
        (done if ok else still).append(f)
    return (still, done)

def check_sheet(ours, originals, start='', *, notes=None):
    ours = Path(ours)
    text, labels, findings = (sheet_html if ours.suffix == '.html' else sheet_pdf)(ours)
    readings, unread = original(originals, start)
    results = [(name, compare(text, reading)) for name, reading in readings.items()]
    name, differences = min(results, key=lambda r: sum((len(f.get('original_text', '')) + len(f['text']) for f in r[1])))
    entries = settled_entries(notes if notes is not None else notes_of(ours))
    unseen = [{'kind': 'missing', 'original': f"{e['file']} p.{e['page']} picture", 'original_text': w, 'text': ''} for e in entries if e['kind'] == 'picture' for w in e.get('words', []) if squeeze(w) not in text.text]
    still, done = _settle([*findings, *differences, *unread, *unseen], entries)
    if not readings[name].text:
        still.append({'kind': 'no text', 'file': 'original', 'text': 'the original has no text at all'})
    return (still, done, {'reading': name, 'characters': len(readings[name].text), 'labels': sorted(set(labels)), 'starts_at': start or None, 'not_compared_before': readings['content order'].before})

class _Tables(_HTMLReader):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.nested = set()
        self.depth = 0
        self.rows = self.row = self.cell = None

    def open_tag(self, tag, attrs, hidden):
        if tag == 'table':
            if self.depth == 0:
                self.tables.append([])
                self.rows = None if hidden else self.tables[-1]
            elif not hidden:
                self.nested.add(len(self.tables))
            self.depth += 1
        if self.depth != 1 or self.rows is None:
            return
        if tag == 'tr':
            self.row = None if hidden else []
            if self.row is not None:
                self.rows.append(self.row)
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = []
            self.row.append((self.cell, 'colspan' in attrs or 'rowspan' in attrs))
        elif tag == 'br' and self.cell is not None and not hidden:
            self.cell.append('\n')

    def close_tag(self, tag):
        if tag == 'table':
            self.depth -= 1
            if self.depth == 0:
                self.rows = self.row = self.cell = None
        elif self.depth == 1:
            if tag in ('td', 'th', 'tr'):
                self.cell = None
            if tag == 'tr':
                self.row = None

    def add_text(self, data):
        if self.depth == 1 and self.cell is not None:
            self.cell.append(data)


def _html_cells(page, titles):
    parser = _Tables()
    parser.feed(page)
    parser.close()
    cells = []
    for n, rows in enumerate(parser.tables, 1):
        rows = [row for row in rows if row]
        hits = [
            i for i, (parts, _) in enumerate(rows[0])
            if titles.fullmatch(squeeze(''.join(parts)))
        ] if rows else []
        if not hits:
            continue
        if n in parser.nested:
            raise ValueError(f'table {n} contains a nested table: its column cannot be read for certain')
        if any(joined for row in rows for _, joined in row):
            raise ValueError(f'table {n} has joined cells: its column cannot be read for certain')
        index = hits[0]
        for row in rows[1:]:
            if index < len(row):
                value = ''.join(row[index][0])
                if squeeze(value):
                    cells.append((n, value))
    return cells

def cells_of(path):
    titles = _column_titles()
    if Path(path).suffix == '.html':
        return _html_cells(Path(path).read_text(encoding='utf-8'), titles)
    pymupdf = load_pymupdf()
    cells, index, width = ([], None, None)
    with pymupdf.open(path) as doc:
        for n, page in enumerate(doc, 1):
            unpainted = _unpainted_pdf_boxes(page)
            for table in source._tables(page):
                names = [squeeze(x or '') for x in table.header.names]
                hits = [i for i, x in enumerate(names) if titles.fullmatch(x)]
                if hits:
                    index, width = (hits[0], len(names))
                elif index is None or len(names) != width:
                    continue
                for row in table.rows:
                    rect = row.cells[index] if index < len(row.cells) else None
                    if rect:
                        clip = pymupdf.Rect(rect)
                        _require_painted_pdf_text(unpainted, clip, path, n)
                        value = page.get_text('text', clip=clip, sort=True)
                        if squeeze(value) and (not titles.fullmatch(squeeze(value))):
                            cells.append((n, value))
    return cells

def _border(text, at, end, original_start, original_end):

    def line_start(k):
        return k == original_start or text.places[k] != text.places[k - 1]
    body = text.text
    begins = (
        at == original_start
        or body[at - 1] == '。'
        or (line_start(at) and CLAUSE.match(body[at:original_end]))
    )
    if not begins and line_start(at):
        first = at - 1
        while not line_start(first):
            first -= 1
        begins = bool(CLAUSE.match(body[first:at])) and '。' not in body[first:at] and (at - first <= 30)
    ends = (
        end == original_end
        or body[end - 1] == '。'
        or (line_start(end) and CLAUSE.match(body[end:original_end]))
    )
    if not begins:
        return 'the beginning of the sentence is left out'
    if not ends:
        return 'the end of the sentence is left out'
    if EXCEPTION.match(body, end, original_end):
        return 'the sentence that limits it is left out'
    return None


def _quote_borders(reading, pattern):
    start = 0
    for end in reading.original_ends:
        for match in pattern.finditer(reading.text, start, end):
            yield _border(reading, match.start(), match.end(), start, end)
        start = end


def check_quotes(ours, originals, start='', *, notes=None):
    readings, _ = original(originals, start)
    cells = [(n, squeeze(value)) for n, value in cells_of(ours)]
    findings, k = ([], 0)
    while k < len(cells):
        n, part = cells[k]
        step = 1
        verdict = 'changed'
        crosses_originals = False
        for size in (1, 2):
            piece = ''.join((p for _, p in cells[k:k + size]))
            if len(cells[k:k + size]) < size:
                break
            pattern = re.compile(re.escape(piece))
            left = [border for reading in readings.values() for border in _quote_borders(reading, pattern)]
            if None in left:
                verdict, step = (None, size)
                break
            if size == 1:
                if left:
                    verdict = left[0]
                else:
                    crosses_originals = any(piece in reading.text for reading in readings.values())
        if verdict == 'changed':
            finding = {'kind': 'changed', 'ours': f'p.{n}', 'text': part, 'original_text': ''}
            if crosses_originals:
                finding['why'] = 'the quote spans more than one original'
            findings.append(finding)
        elif verdict:
            findings.append({'kind': 'cut short', 'ours': f'p.{n}', 'text': part, 'why': verdict})
        k += step
    if not cells:
        findings.append({'kind': 'no column', 'ours': Path(ours).name, 'text': 'no specification column was found'})
    still, done = _settle(findings, settled_entries(notes if notes is not None else notes_of(ours)))
    return (still, done, {'starts_at': start or None, 'cells': len(cells), 'note': 'quotes only: this says nothing about completeness'})

def validate(mode, ours, originals, start='', keep=True, *, notes=None):
    ours, originals = (Path(ours).resolve(), [Path(p).resolve() for p in originals])
    if ours in originals or digest(ours) in map(digest, originals):
        raise ValueError('our file and the original are the same file')
    notes = notes if notes is not None else notes_of(ours)
    still, done, facts = (check_sheet if mode == 'sheet' else check_quotes)(ours, originals, start, notes=notes)
    printed = printed_version(ours)
    still = [*still, *(version_findings(ours, printed) if mode == 'sheet' else [])]
    record = {'result': 'FAIL' if still else 'PASS', 'mode': mode, 'version': printed, 'file': str(ours), 'sha256': digest(ours), 'originals': [{'file': str(p), 'sha256': digest(p)} for p in originals], 'settled': done, 'notes': str(notes) if notes.is_file() else None, 'settled_sha256': digest(notes) if notes.is_file() else None, 'findings': still, 'validator': version(), 'time': datetime.now().astimezone().isoformat(timespec='seconds'), **facts}
    if keep:
        store().mkdir(parents=True, exist_ok=True)
        (store() / (record['sha256'] + '.json')).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
    return record

def why_not(path):
    reason, _ = saved_status(path)
    return reason


def saved_status(path):
    path = Path(path).resolve()
    place = store() / (digest(path) + '.json')
    if not place.is_file():
        return 'never validated in this form (a changed file needs a new check)', None
    try:
        record = _read_saved_record(place)
        return _saved_pass_reason(path, record), record
    except (ValueError, KeyError, TypeError, AttributeError):
        return _record_error(place), None


def _saved_pass_reason(path, record):
    result = record['result']
    if result not in ('PASS', 'FAIL'):
        raise ValueError('expected PASS or FAIL')
    if result == 'FAIL':
        findings = record['findings']
        if not isinstance(findings, list):
            raise ValueError('expected a list of findings')
        return f"FAIL with {len(findings)} findings"
    originals = record['originals']
    if not isinstance(originals, list):
        raise ValueError('expected a list of originals')
    validator = record['validator']
    saved_as_html = Path(record.get('file') or path).suffix == '.html'
    previous_html = saved_as_html and validator in COMPATIBLE_HTML_VERSIONS
    if validator != version() and not previous_html:
        return 'validated with an older validator: run it again'
    for item in originals:
        if not Path(item['file']).is_file():
            return f"the original is gone: {item['file']}"
        if digest(item['file']) != item['sha256']:
            return f"the original has changed: {item['file']}"
    notes = notes_of(path, record=record)
    notes_hash = digest(notes) if notes.is_file() else None
    if notes_hash != record['settled_sha256']:
        return 'the notes of the second reader have changed'
    if notes_hash is not None:
        try:
            settled_entries(notes)
        except (ValueError, OSError) as error:
            return f'the notes of the second reader are invalid: {error}'
    return None

def again():
    for place in sorted(store().glob('*.json')):
        old = _read_saved_record(place)
        files = [old['file'], *(o['file'] for o in old['originals'])]
        if all((Path(f).is_file() for f in files)) and digest(old['file']) == old['sha256']:
            yield validate(old['mode'], old['file'], files[1:], old.get('starts_at') or '')

def show(finding):
    where = ' / '.join((str(finding[k]) for k in ('file', 'page', 'original', 'ours') if k in finding))
    was, now = (finding.get('original_text', ''), finding.get('text', ''))
    where += f": {finding['why']}" if 'why' in finding else ''
    return f"{finding['kind']:9} {where}" + (f'\n    original: {was[:160]}' if was else '') + (f'\n    ours:     {now[:160]}' if now else '')
