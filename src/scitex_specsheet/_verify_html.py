"""Read specification text from an offline sheet or an HTML table."""

import html.parser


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
        self.column = None
        self.keyed = False

    def _inside(self, name):
        return any(name in classes for _, classes, _ in self.stack)

    def open_tag(self, tag, attrs, hidden):
        if tag == 'article' and not hidden:
            self.rows.append([])
            self.cell = -1
        elif tag == 'div' and self.stack and not self.stack[-1][2]:
            if self.stack[-1][0] == 'article':
                self.cell += 1
                self.column = attrs.get('data-column')
            elif 'columns' in self.stack[-1][1]:
                self.titles.append('')
                self.keyed |= 'data-column' in attrs

    def add_text(self, data):
        if self._inside('columns') and self.titles and not any(t == 'button' for t, _, _ in self.stack):
            self.titles[-1] += data.strip()
        spec = self.column == 'spec' if self.keyed else self.cell == 0
        if self.rows and spec and not self._inside('rowExcerpts') and any(t == 'article' for t, _, _ in self.stack):
            self.rows[-1].append((self._inside('cellHead'), data))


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
