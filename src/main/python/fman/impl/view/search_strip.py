"""The Search Strip (Done/FSPaneArch005.md, FSPaneArch005.html): the pane's location bar as a query line.

Shift+F7 (Names, fd) and Alt+F7 (Contents, rg) open it in the active pane.
Typing runs the search into a pending view the pane shows; Enter or Down keeps
it as a step (it enters history), Ctrl+Enter keeps it in the other pane, Esc
stops a running search and then returns to where the strip opened.

The line is the query: free text is the pattern, `key:value` tokens set
options. Toggles, pattern mode and case are strip state, kept in
SearchStrip.yaml with the recent queries; a token overrides its toggle.

Ctrl+E opens a third mode, Find files (Everything) (Done/FindFiles003.md), when
its plug-in is loaded. There the line is Everything's own syntax and goes to
Everything as typed; the buttons are its search flags; the result is rows from
any drive, below My Computer, and starts a new chain.
"""

from array import array
from threading import Lock, Thread

from fman.impl import views
from fman.impl.search_query import CONTENTS, EVERYTHING, EVERYTHING_TYPES, FUNCTIONS, NAMES, TOKENS, \
	everything_exclude, everything_exclusions, everything_set, everything_terms, everything_value, keys, parse, quote, \
	set_token
from fman.impl.ui.table import table_icon
from fman.url import as_human_readable, as_url
from PyQt5.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, QTimer, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QKeyEvent, QPainter, QPalette, QPen, QPolygonF, \
	QSyntaxHighlighter, QTextCharFormat, QTextCursor, QTextOption, QIcon
from PyQt5.QtWidgets import QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, \
	QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QSizePolicy, QToolButton, QVBoxLayout, QWidget

SETTINGS = 'SearchStrip.yaml'
RECENT = 20
KINDS = (NAMES, CONTENTS, EVERYTHING)
KIND_NAMES = {NAMES: 'Names', CONTENTS: 'Contents', EVERYTHING: 'Everything'}
# Names and Everything run as you type; Contents too on items, and on Enter only for a folder.
DELAYS = {NAMES: 150, CONTENTS: 400, EVERYTHING: 150}
DEFAULTS = {
	NAMES: {'mode': 'glob', 'case': 'smart', 'recursive': True, 'hidden': False, 'ignore': True, 'links': False},
	CONTENTS: {'mode': 'literal', 'case': 'smart', 'recursive': True, 'rows': 'lines'},
	# Everything's search flags (Done/FindFiles003.md): they go beside the line, not into it.
	EVERYTHING: {'match_case': False, 'whole_words': False, 'match_path': False, 'regex': False},
}
CHOICES = {'mode': ('literal', 'glob', 'regex'), 'case': ('smart', 'sensitive', 'insensitive'), 'rows': ('lines', 'files')}
MODE_ICONS = {'literal': 'text', 'glob': 'asterisk', 'regex': 'regex'}
MODE_NAMES = {'literal': 'Literal', 'glob': 'Glob: * any text, ? one character, [ab] a set, ^ start, $ end',
	'regex': 'Regular expression'}
CASE_TEXT = {'smart': 'Aa smart', 'sensitive': 'Aa', 'insensitive': 'aA'}
# Toggles of line two: (state, token, icon or text, tooltip, Alt key).
TOGGLES = {
	NAMES: (('recursive', 'depth', 'folder-tree', 'Subfolders', Qt.Key_S),
		('hidden', 'hidden', 'eye', 'Hidden entries', Qt.Key_H),
		('ignore', 'ignore', 'git-branch', 'Honor .gitignore', Qt.Key_G),
		('links', 'links', 'link', 'Follow symbolic links', Qt.Key_L)),
	CONTENTS: (('recursive', 'depth', 'folder-tree', 'Subfolders', Qt.Key_S),),
	EVERYTHING: (),
}
# Everything's flags on line two: (state, the button's text, tooltip, Alt key).
FLAGS = (('match_case', 'Aa', 'Match case', Qt.Key_C), ('whole_words', 'ww', 'Whole words', Qt.Key_W),
	('match_path', 'path', 'Match path', Qt.Key_P), ('regex', '.*', 'Regular expression', Qt.Key_R))
SCOPES = {'folder': 'The folder', 'shown': 'Shown items', 'selected': 'Selected items', 'other': "The other pane's folder",
	'computer': 'My Computer'}
PLACEHOLDERS = {NAMES: 'Name, as the Filter Bar reads it (Enter: every file)', CONTENTS: 'Text to search for',
	EVERYTHING: 'Find in the Everything database (Enter: every item)'}
TYPE_LABELS = (('f', 'Files'), ('d', 'Folders'), ('all', 'All entries'), ('l', 'Symbolic links'), ('x', 'Executables'),
	('ef', 'Empty files'), ('ed', 'Empty folders'), ('s', 'Sockets'), ('p', 'Named pipes'), ('b', 'Block devices'),
	('c', 'Character devices'))
KEY_COLOR, VALUE_COLOR, ERROR_COLOR, CHIP_COLOR = '#66d9ef', '#e6db74', '#f92672', '#3e3d32'

_settings_lock = Lock()


def _settings():
	from fman.impl.application_context import get_existing_application_context
	context = get_existing_application_context()
	if context is None:
		return {}
	try:
		value = context.config.load_json(SETTINGS, {})
	except (OSError, ValueError):
		return {}
	return value if isinstance(value, dict) else {}


def _save(value):
	def save():
		from fman.impl.application_context import get_existing_application_context
		context = get_existing_application_context()
		if context is None:
			return
		with _settings_lock:
			try:
				context.config.save_json(SETTINGS, value)
			except Exception:
				# Preferences only: a failed save keeps the defaults of the last good one.
				pass
	Thread(target=save, name='search-strip-settings', daemon=True).start()


class Home:
	"""Where the strip opened: the location, its rows, marks, cursor and Filter Bar text.
	`complete`: the rows are all a search result will have (it was not running). `root`
	is what its rows are relative to, None where nothing can be searched; `folder` is
	that root as a folder, None for a result below My Computer, which has none."""

	def __init__(self, widget):
		model = widget._model
		source = model.sourceModel()
		self.location = model.get_location()
		self.listing = getattr(source, '_displayed', None)
		self.visible = array('I', source._visible) if self.listing is not None else array('I')
		self.selected = widget._file_view.marked_entries(self.visible)
		self.cursor = widget.get_file_under_cursor()
		self.filter_text = widget.get_filter_text()
		self.hidden_shown = widget._hidden_files_shown
		self.complete = True
		try:
			if views.is_view(self.location):
				view = views.REGISTRY.get(views.split(self.location)[0])
				self.complete = view.run is None and views.is_shown(view, self.listing)
			self.root = views.root_of(self.location)
		except (ValueError, FileNotFoundError):
			self.root = None
		self.folder = self.root or None


def _units(text, index):
	"""The Qt position of index `index` of `text`: Qt counts a character beyond U+FFFF, such
	as an emoji, as two UTF-16 units."""
	return index + sum(ord(character) > 0xFFFF for character in text[:index])


def _index(text, units):
	"""The index into `text` of the Qt position `units` (the inverse of _units)."""
	index = 0
	while units > 0 and index < len(text):
		units -= 2 if ord(text[index]) > 0xFFFF else 1
		index += 1
	return index


class QueryEdit(QPlainTextEdit):
	"""One line of query text; its tokens are drawn as chips."""

	def __init__(self, strip):
		super().__init__(strip)
		self.strip = strip
		self.setObjectName('search-query')
		self.setLineWrapMode(QPlainTextEdit.NoWrap)
		self.setWordWrapMode(QTextOption.NoWrap)
		self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
		self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
		self.setTabChangesFocus(False)
		self.document().setDocumentMargin(3)
		self.setFixedHeight(QFontMetrics(self.font()).height() + 12)
		self.setMinimumWidth(160)
		self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
		self.setAccessibleName('Search query')
		# The chips are painted before the text: the viewport must not paint over them.
		self.viewport().setAutoFillBackground(False)

	def text(self):
		return self.toPlainText()

	def cursor(self):
		"""The cursor's position as an index into text()."""
		return _index(self.text(), self.textCursor().position())

	def set_text(self, text, cursor=None):
		"""Show `text`, with the cursor at index `cursor` of it (its end by default)."""
		self.setPlainText(text)
		position = len(text) if cursor is None else min(cursor, len(text))
		text_cursor = self.textCursor()
		text_cursor.setPosition(_units(text, position))
		self.setTextCursor(text_cursor)

	def keyPressEvent(self, event):
		if self.strip.key_pressed(event):
			return
		if event.key() in (Qt.Key_Return, Qt.Key_Enter):
			return
		super().keyPressEvent(event)

	def insertFromMimeData(self, source):
		self.insertPlainText(' '.join(source.text().splitlines()))

	def paintEvent(self, event):
		painter = QPainter(self.viewport())
		painter.fillRect(self.viewport().rect(), self.palette().color(QPalette.Base))
		painter.setRenderHint(QPainter.Antialiasing)
		for token in self.strip.tokens(self.text()):
			start, end = self._x(token.start), self._x(token.end)
			top = self._cursor_rect(token.start)
			rect = QRect(start.left() - 2, top.top(), end.left() - start.left() + 4, top.height())
			painter.setPen(QColor(ERROR_COLOR) if token.error else Qt.NoPen)
			painter.setBrush(QColor(CHIP_COLOR))
			painter.drawRoundedRect(rect, 3, 3)
		painter.end()
		super().paintEvent(event)

	def _cursor_rect(self, position):
		cursor = QTextCursor(self.document())
		text = self.text()
		cursor.setPosition(_units(text, min(position, len(text))))
		return self.cursorRect(cursor)

	def _x(self, position):
		return self._cursor_rect(position)


class Highlighter(QSyntaxHighlighter):
	def __init__(self, strip):
		super().__init__(strip.query.document())
		self.strip = strip
		self.key = QTextCharFormat()
		self.key.setForeground(QColor(KEY_COLOR))
		self.value = QTextCharFormat()
		self.value.setForeground(QColor(VALUE_COLOR))
		self.error = QTextCharFormat()
		self.error.setForeground(QColor(ERROR_COLOR))
		self.error.setUnderlineStyle(QTextCharFormat.WaveUnderline)
		self.error.setUnderlineColor(QColor(ERROR_COLOR))

	def highlightBlock(self, text):
		for token in self.strip.tokens(text):
			start, value, end = (_units(text, index) for index in (token.start, token.start + len(token.key) + 1, token.end))
			self.setFormat(start, value - start, self.key)
			self.setFormat(value, end - value, self.error if token.error else self.value)


class Completer(QListWidget):
	"""Token names that start with the word at the cursor; Tab completes, and Enter does too
	except for Everything, whose words are the query."""

	def __init__(self, strip):
		super().__init__(strip.widget)
		self.strip = strip
		self.setObjectName('search-completer')
		self.setFocusPolicy(Qt.NoFocus)
		self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
		self.hide()

	def offer(self, kind, prefix, everything=False):
		self.clear()
		# Everything's functions (Done/FindFiles003.md), or the tokens of Names and Contents.
		entries = ((key, meaning, example) for key, (meaning, example) in FUNCTIONS.items()) if kind == EVERYTHING else \
			((key, TOKENS[key][2], TOKENS[key][3]) for key in keys(kind))
		for key, meaning, example in entries:
			if everything or key.startswith(prefix):
				item = QListWidgetItem('%s:   %s   (%s)' % (key, meaning, example))
				item.setData(Qt.UserRole, key)
				self.addItem(item)
		if not self.count():
			self.hide()
			return
		self.setCurrentRow(0)
		query = self.strip.query
		position = query.mapTo(self.strip.widget, query.cursorRect().bottomLeft())
		rows = min(self.count(), 8)
		self.setGeometry(position.x(), position.y() + 4, min(560, self.strip.widget.width() - position.x() - 4),
			rows * self.sizeHintForRow(0) + 4)
		self.show()
		self.raise_()

	def move_selection(self, step):
		self.setCurrentRow(max(0, min(self.count() - 1, self.currentRow() + step)))

	def chosen(self):
		item = self.currentItem()
		return item.data(Qt.UserRole) if item is not None else None


# The options sheet (Done/FSPaneArch005_002.html, layout C): its colours, the soft shadow
# around it, and what each option says. A help line is the row's; then the focused
# field's syntax: (form, meaning) pairs, two to a line, and notes. `Code` in backticks.
SHEET = {'panel': '#34352f', 'border': '#55564f', 'field': '#272822', 'rule': '#45463f', 'check': '#6c6d63',
	'text': '#8f908a', 'strong': '#f8f8f2', 'token': '#7d8f93', 'code': '#66d9ef', 'syntax': '#e6db74',
	'head': '#f68f33', 'error': '#f92672', 'focus': '#2a7fd4'}
SHADOW = 10
SHEET_LABELS = {'links': 'Follow links'}
SHEET_HELP = {
	'mode': ('Literal \u00b7 Glob: `*` `?` `[ab]` `^` `$` \u00b7 Regex', '',
		(('Literal', 'the text as typed'), ('Regex', 'a regular expression')),
		('Glob: `*` any text \u00b7 `?` one character \u00b7 `[ab]` a set \u00b7 `^` start \u00b7 `$` end. Alt+R cycles them.',)),
	'case': ('Smart: sensitive when the text has a capital', 'case:value',
		(('smart', 'sensitive with a capital'), ('sensitive', '`A` and `a` differ'), ('insensitive', '`A` and `a` match')),
		('Alt+C cycles them.',)),
	'ext': ('Without dots, `;` between', 'ext:value',
		(('md;txt', '.md and .txt files'), ('cpp', 'one extension')), ('Case is ignored.',)),
	'not': ('Globs on names or paths, `;` between', 'not:value',
		(('build', 'skip build and its contents'), ('*.tmp;~*', 'two globs'), ('a\\;b', 'a literal `;`')), ()),
	'name': ('Only files whose name matches', 'name:value',
		(('*test*', 'a glob on the name'), ('/^test_.*\\.py$/', 'a regular expression')),
		('Glob: `*` any text \u00b7 `?` one character \u00b7 `[ab]` a set. Case is ignored.',)),
	'type': ('`f` files \u00b7 `d` folders \u00b7 `l` links \u00b7 `x` executables \u00b7 `all`', 'type:value',
		(('f', 'files'), ('d', 'folders'), ('l', 'symbolic links'), ('x', 'executables'), ('ef ed', 'empty files, folders'),
		('all', 'every entry')), ('`s` `p` `b` `c`: sockets, named pipes, block and character devices.',)),
	'size': ('At least, at most or between; `k` `m` `g`', 'size:value',
		(('>10k', 'at least 10 kB'), ('<2g', 'at most 2 GB'), ('1m..5m', 'from 1 MB to 5 MB'), ('10k', 'exactly 10 kB'),
		('1m..', '1 MB or more'), ('..5m', '5 MB or less')),
		('Units: none or `b` bytes \u00b7 `k` 1,000 \u00b7 `m` 1,000,000 \u00b7 `g` 1,000,000,000. Both bounds are included.',)),
	'mod': ('Within or before a duration, or between dates', 'mod:value',
		(('<7d', 'in the last 7 days'), ('>2w', 'older than 2 weeks'), ('2026-12-01..', 'from that day'),
		('..2026-12-07', 'until that day'), ('2026-12-01', 'that day'), ('2026-12-01..2026-12-07', 'both days included')),
		('Durations: `min` minutes \u00b7 `s` seconds \u00b7 `h` hours \u00b7 `d` days \u00b7 `w` weeks',)),
	'depth': ('Folder levels; `1` is this folder only', 'depth:value',
		(('1', 'this folder only'), ('3', 'and two levels below')), ('From 1 to 1,000.',)),
	'path': ('Match the full path, not only the name', 'path:on',
		(('path:on', 'matches C:\\src\\core\\parser.cpp'),), ('Without it, the pattern matches the name only.',)),
	'enc': ('Automatic reads UTF-8, and UTF-16 with a mark', 'enc:value',
		(('auto', 'UTF-8, or UTF-16 with a byte-order mark'), ('windows-1252', 'older Western text')), ()),
	'rows': ('A row per matching line, or per file', 'rows:value',
		(('lines', 'a row per matching line'), ('files', 'a row per file')), ('Alt+W switches them.',)),
	'max': ('Stop after this many rows', 'max:value',
		(('1000', 'keep the first 1,000 rows'),), ('From 1 to 1,000,000; the result then says limited.',)),
	'recursive': ('Off searches this folder only', 'depth:1',
		(('on', 'the folder and its subfolders'), ('off', 'this folder only, as `depth:1`')), ('Alt+S switches it.',)),
	'hidden': ('Include hidden files and folders', 'hidden:on',
		(('on', 'hidden entries too'), ('off', 'leave them out')), ('Alt+H switches it.',)),
	'ignore': ('Skip what `.gitignore` files exclude', 'ignore:off',
		(('on', 'skip what .gitignore excludes'), ('off', 'list it too')), ('Also outside Git repositories. Alt+G switches it.',)),
	'links': ('Walk into linked folders', 'links:on',
		(('on', 'follow symbolic links'), ('off', 'list links, not their contents')), ('Alt+L switches it.',)),
}
# The Everything sheet (Done/FindFiles003.html, layout B): groups in two columns. A row is
# (name, label, role): 'flag' is a search flag of the strip; 'text' a field that writes
# `name:value`; 'check' a box that writes the bare `name:`; 'exclude' writes `!word` for
# each word; 'kind' writes `file:` or `folder:`; 'type' a list of extensions with `ext:`.
EVERYTHING_SHEET = (
	(('Match', (('match_case', 'Match case', 'flag'), ('whole_words', 'Whole words', 'flag'),
		('match_path', 'Match path', 'flag'), ('regex', 'Regex', 'flag'))),
	('Name', (('ext', 'Extensions', 'text'), ('startwith', 'Starts with', 'text'), ('endwith', 'Ends with', 'text'),
		('len', 'Length', 'text'), ('exclude', 'Exclude', 'exclude'))),
	('Kind', (('kind', 'Files, folders', 'kind'), ('type', 'Type', 'type'), ('empty', 'Empty folders', 'check')))),
	(('Size and Dates', (('size', 'Size', 'text'), ('dm', 'Modified', 'text'), ('dc', 'Created', 'text'),
		('da', 'Accessed', 'text'))),
	('Location', (('parent', 'In folder', 'text'), ('childcount', 'Items inside', 'text'))),
	('Attributes', (('attrib', 'Attributes', 'text'),)),
	('Duplicates', (('dupe', 'Same name', 'check'), ('sizedupe', 'Same size', 'check'), ('dmdupe', 'Same date', 'check')))),
)
# What a row of the Everything sheet writes, where it is not `name:`.
EVERYTHING_TOKENS = {'match_case': 'case:', 'whole_words': 'ww:', 'match_path': 'path:', 'regex': 'regex:',
	'exclude': '!', 'kind': 'file:', 'type': 'ext:'}
# The dates Everything 1.4.1 reads (Done/FindFiles003.md, review): `last` before a unit
# alone is the previous calendar unit; before a number it is the running period.
_DATES = (('today', 'since midnight'), ('yesterday', 'the day before'), ('thisweek', 'this week'),
	('lastweek', 'the previous week'), ('last7days', 'the last 7 days'), ('last2weeks', 'the last 14 days'),
	('2026-12', 'that month'), ('2026-01-01..2026-06-30', 'both days included'))
_DATES_NOTE = 'Also `thismonth` `lastmonth` `thisyear` `lastyear` \u00b7 `<2026` before 2026 \u00b7 `>=2026-12-01` from that day'
# As SHEET_HELP, for the Everything sheet's footer: ('', what it writes, forms, notes).
EVERYTHING_HELP = {
	'match_case': ('', 'case:', (('case:Report', 'the case of one term'), ('nocase:report', 'one term without it')),
		('The box sets it for the whole line, beside the line. Alt+C switches it.',)),
	'whole_words': ('', 'ww:', (('ww:log', '`log.txt`, not `catalog.txt`'), ('noww:log', 'one term without it')),
		('The box sets it for the whole line, beside the line. Alt+W switches it.',)),
	'match_path': ('', 'path:', (('path:docs', '`docs` anywhere in the path'), ('\\docs\\', 'a term with `\\` matches the path anyway')),
		('The box sets it for the whole line, beside the line. Alt+P switches it.',)),
	'regex': ('', 'regex:', (('regex:^IMG_\\d+', 'one term as a regular expression'),),
		('With the box on, the whole line is one expression and the functions below do not apply. Alt+R switches it.',)),
	'ext': ('', 'ext:value', (('pdf', 'one extension'), ('pdf;docx', 'either of them')),
		('Without dots, `;` between. Type fills in a list.',)),
	'startwith': ('', 'startwith:value', (('draft', 'names that start with draft'),), ('The whole name, its extension included.',)),
	'endwith': ('', 'endwith:value', (('_old.txt', 'names that end with _old.txt'),), ('The whole name, its extension included.',)),
	'len': ('', 'len:value', (('>60', 'longer than 60 characters'), ('10..20', 'from 10 to 20')), ('The length of the name.',)),
	'exclude': ('', '!word', (('draft', 'writes `!draft`'), ('draft old', 'writes `!draft !old`')),
		('`!` excludes any term, typed in the line: `!attrib:h`.',)),
	'kind': ('', 'file:  folder:', (('Files', 'writes `file:`'), ('Folders', 'writes `folder:`')), ()),
	'type': ('', 'ext:value', (('Picture', 'writes `ext:bmp;gif;ico;...`'), ('Document', 'writes `ext:doc;docx;odt;...`')),
		('A list for Extensions: edit it there.',)),
	'empty': ('', 'empty:', (('empty:', 'folders with nothing inside'),), ()),
	'size': ('', 'size:value', (('>1mb', 'larger than 1 MB'), ('10kb..50kb', 'from 10 KB to 50 KB'), ('<=100kb', 'at most 100 KB'),
		('tiny', 'up to 10 KB')),
		('Units `kb` `mb` `gb`: 1 kb is 1,024 bytes. Names: `empty` `tiny` `small` `medium` `large` `huge` `gigantic`.',)),
	'dm': ('', 'dm:value', _DATES, (_DATES_NOTE,)),
	'dc': ('', 'dc:value', _DATES, (_DATES_NOTE, 'Slower unless the Created column is on: it puts these dates in the database.')),
	'da': ('', 'da:value', _DATES, (_DATES_NOTE, 'Slower: Everything reads these dates from disk.')),
	'parent': ('', 'parent:value', (('D:\\Docs', 'items directly in D:\\Docs'),), ('That folder only, not its subfolders.',)),
	'childcount': ('', 'childcount:value', (('0', 'folders with nothing inside'), ('>100', 'folders with more than 100 items')), ()),
	'attrib': ('', 'attrib:value', (('h', 'hidden'), ('rs', 'read-only and system')),
		('`R` read-only \u00b7 `H` hidden \u00b7 `S` system \u00b7 `A` archive \u00b7 `D` folder \u00b7 `L` link',)),
	'dupe': ('', 'dupe:', (('dupe:', 'items whose name another item has'),), ('Found in the whole database, not only in the results.',)),
	'sizedupe': ('', 'sizedupe:', (('size:>100mb sizedupe:', 'large files of the same size'),),
		('Found in the whole database, not only in the results.',)),
	'dmdupe': ('', 'dmdupe:', (('dmdupe:', 'items with the same date modified'),),
		('Found in the whole database, not only in the results.',)),
}
REGEX_ON = 'Regex is on: the line is one expression, so the functions do not apply.'
# The pane width from which the Everything sheet shows what each row writes beside its field.
EVERYTHING_WIDE = 620


def _runs(text, plain, code):
	"""`text` as (part, style) runs: `plain`, and `code` between backticks."""
	return tuple((part, code if index % 2 else plain) for index, part in enumerate(text.split('`')) if part)


def _sheet_fonts(widget):
	"""Style name: (font, colour), from the widget's font."""
	base = QFont(widget.font())
	text = QFont(base)
	text.setPointSizeF(max(6.0, base.pointSizeF() - 1))
	mono = QFont('Consolas')
	mono.setPointSizeF(text.pointSizeF())
	head = QFont(base)
	head.setPointSizeF(max(5.5, base.pointSizeF() - 1.5))
	head.setCapitalization(QFont.AllUppercase)
	head.setLetterSpacing(QFont.PercentageSpacing, 108)
	return {'text': (text, SHEET['text']), 'error': (text, SHEET['error']), 'head': (head, SHEET['head']),
		'code': (mono, SHEET['code']), 'syntax': (mono, SHEET['syntax']), 'token': (mono, SHEET['token']),
		'strong': (mono, SHEET['strong'])}


def _line_height(fonts):
	return max(QFontMetrics(font).height() for font, colour in fonts.values()) + 2


def _width(fonts, runs):
	return sum(QFontMetrics(fonts[style][0]).horizontalAdvance(text) for text, style in runs)


def _draw(painter, fonts, x, baseline, runs, right):
	"""Paint `runs` from `x`, cut with an ellipsis at `right`; returns where they end."""
	for text, style in runs:
		font, colour = fonts[style]
		metrics = QFontMetrics(font)
		width = metrics.horizontalAdvance(text)
		cut = x + width > right
		if cut:
			text = metrics.elidedText(text, Qt.ElideRight, max(0, right - x))
		painter.setFont(font)
		painter.setPen(QColor(colour))
		painter.drawText(x, baseline, text)
		x += metrics.horizontalAdvance(text)
		if cut:
			break
	return x


class SheetHelp(QWidget):
	"""A line of help, cut with an ellipsis when the pane is narrow."""

	def __init__(self, parent, right=False):
		super().__init__(parent)
		self.runs, self.right = (), right
		self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

	def set_runs(self, runs):
		if runs != self.runs:
			self.runs = runs
			self.setToolTip(''.join(text for text, style in runs))
			self.update()

	def sizeHint(self):
		fonts = _sheet_fonts(self)
		return QSize(_width(fonts, self.runs), _line_height(fonts))

	def paintEvent(self, event):
		painter = QPainter(self)
		fonts = _sheet_fonts(self)
		baseline = (self.height() + QFontMetrics(fonts['text'][0]).ascent() - QFontMetrics(fonts['text'][0]).descent()) // 2
		left = max(0, self.width() - _width(fonts, self.runs)) if self.right else 0
		_draw(painter, fonts, left, baseline, self.runs, self.width())


class SheetSyntax(QWidget):
	"""The focused option's syntax, below the rows: its forms two to a line, and notes. As
	tall as the longest option needs, so moving between fields doesn't resize the sheet.
	`table` holds each option's help, as SHEET_HELP."""

	def __init__(self, parent, table=SHEET_HELP):
		super().__init__(parent)
		self.table = table
		self.name, self.label, self.error = None, '', ''
		self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

	def reserve(self, names):
		lines = max(2 + (len(self.table[name][2]) + 1) // 2 + len(self.table[name][3]) for name in names)
		self.setFixedHeight(6 + lines * _line_height(_sheet_fonts(self)))

	def show_option(self, name, label, error):
		if (name, label, error) != (self.name, self.label, self.error):
			self.name, self.label, self.error = name, label, error
			self.update()

	def paintEvent(self, event):
		if self.name is None:
			return
		painter = QPainter(self)
		painter.setPen(QColor(SHEET['rule']))
		painter.drawLine(0, 0, self.width(), 0)
		fonts = _sheet_fonts(self)
		line, right, gap = _line_height(fonts), self.width(), 10
		ascent = QFontMetrics(fonts['text'][0]).ascent()
		baseline = lambda row: 6 + row * line + ascent
		help_line, token, pairs, notes = self.table[self.name]
		end = _draw(painter, fonts, 0, baseline(0), ((self.label, 'head'),), right)
		if token:
			_draw(painter, fonts, end + 8, baseline(0), ((token, 'token'),), right)
		row = 1
		if self.error:
			_draw(painter, fonts, 0, baseline(row), ((self.error, 'error'),), right)
			row += 1
		widths = [max((_width(fonts, ((form, 'syntax'),)) for form, meaning in pairs[side::2]), default=0) for side in (0, 1)]
		meaning = max(0, (right - widths[0] - widths[1] - 3 * gap) // 2)
		second = widths[0] + gap + meaning + gap
		for index, (form, text) in enumerate(pairs):
			side, at = index % 2, baseline(row + index // 2)
			left = second if side else 0
			_draw(painter, fonts, left, at, ((form, 'syntax'),), left + widths[side])
			_draw(painter, fonts, left + widths[side] + gap, at, _runs(text, 'text', 'code'), second - gap if not side else right)
		row += (len(pairs) + 1) // 2
		for note in notes:
			_draw(painter, fonts, 0, baseline(row), _runs(note, 'text', 'strong'), right)
			row += 1


class SheetCombo(QComboBox):
	"""A drop-down drawn as the mockup's field: a dark box, its text and \u25be."""

	def __init__(self, parent):
		super().__init__(parent)
		self.error = False

	def paintEvent(self, event):
		painter = QPainter(self)
		box = self.rect().adjusted(0, 0, -1, -1)
		painter.fillRect(box, QColor(SHEET['field']))
		painter.setPen(QColor(SHEET['error'] if self.error else SHEET['focus'] if self.hasFocus() else SHEET['border']))
		painter.drawRect(box)
		painter.setPen(QColor(SHEET['strong'] if self.isEnabled() else SHEET['check']))
		painter.drawText(box.adjusted(6, 0, -18, 0), Qt.AlignVCenter | Qt.AlignLeft, self.currentText())
		painter.setPen(QColor(SHEET['text']))
		painter.drawText(box.adjusted(0, 0, -6, 0), Qt.AlignVCenter | Qt.AlignRight, '\u25be')


class SheetCheck(QCheckBox):
	"""A check box drawn as the mockup's: a blue square with a white tick when on."""

	def __init__(self, parent):
		super().__init__(parent)
		self.setFixedSize(16, 16)

	def hitButton(self, position):
		return self.rect().contains(position)

	def paintEvent(self, event):
		painter = QPainter(self)
		painter.setRenderHint(QPainter.Antialiasing)
		box = QRectF(1.5, 1.5, 13, 13)
		checked = self.isChecked()
		edge = SHEET['strong'] if checked and self.hasFocus() else SHEET['focus'] if checked or self.hasFocus() else SHEET['check']
		if not self.isEnabled():
			edge = SHEET['rule']
		painter.setPen(QPen(QColor(edge), 1))
		painter.setBrush(QColor(SHEET['focus'] if self.isEnabled() else SHEET['rule']) if checked else Qt.NoBrush)
		painter.drawRoundedRect(box, 2, 2)
		if checked:
			painter.setPen(QPen(QColor('#ffffff'), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
			painter.drawPolyline(QPolygonF((QPointF(4.6, 8.3), QPointF(7.1, 10.8), QPointF(11.6, 5.4))))


class OptionsSheet(QFrame):
	"""Every option as a field beside its token, with a line of help, and the focused
	field's syntax below them (Ctrl+Space or ⋯; Done/FSPaneArch005_002.html, layout C).
	Fields write their tokens; toggles and pattern mode edit the strip's state, as the
	buttons do. A token is grey as the syntax to type, cyan when the line sets it and red
	when it can't be read. The panel and its shadow are painted, not styled."""

	def __init__(self, strip):
		super().__init__(strip.widget)
		self.strip = strip
		self.setObjectName('search-sheet')
		self._syncing = False
		# (field, the line before its first change, the line it last wrote): _everything_edited.
		self._edit = None
		self.fields, self.tokens, self.help, self.labels = {}, {}, {}, {}
		self.kind = self.current = None
		strip.widget.installEventFilter(self)
		self.hide()

	def eventFilter(self, watched, event):
		if watched is self.strip.widget:
			if event.type() == QEvent.Resize and self.isVisible():
				self.place()
		elif event.type() == QEvent.KeyPress and (event.modifiers() & ~Qt.KeypadModifier) == Qt.AltModifier:
			# The strip's Alt keys, before the field: a text field would type the letter, and a
			# drop-down would pick by it.
			return self.strip._alt(event.key())
		return False

	def paintEvent(self, event):
		painter = QPainter(self)
		painter.setRenderHint(QPainter.Antialiasing)
		panel = QRectF(self.rect()).adjusted(SHADOW, 0, -SHADOW, -SHADOW)
		painter.setPen(Qt.NoPen)
		painter.setBrush(QColor(0, 0, 0, 12))
		for step in range(SHADOW, 0, -1):
			painter.drawRoundedRect(panel.adjusted(-step, -step + 4, step, step + 4), 4 + step, 4 + step)
		painter.setPen(QPen(QColor(SHEET['border']), 1))
		painter.setBrush(QColor(SHEET['panel']))
		painter.drawRoundedRect(panel.adjusted(.5, .5, -.5, -.5), 4, 4)

	def open(self):
		"""Build the rows for the strip's mode and show them below the strip. Built hidden: a
		layout counts only shown widgets, and those added to a shown sheet show later. The
		query holds the focus meanwhile: focus that leaves the strip closes it."""
		focus = self.isAncestorOf(QApplication.focusWidget())
		if focus:
			self.strip.query.setFocus()
		self.hide()
		layout = self.layout()
		if layout is not None:
			while layout.count():
				widget = layout.takeAt(0).widget()
				# Hidden first: show() below would show a child that waits for deletion.
				widget.hide()
				widget.deleteLater()
		else:
			layout = QGridLayout(self)
			layout.setContentsMargins(SHADOW + 10, 7, SHADOW + 10, SHADOW + 9)
			layout.setHorizontalSpacing(8)
			layout.setVerticalSpacing(5)
		self.fields, self.tokens, self.help, self.labels = {}, {}, {}, {}
		self.kind = kind = self.strip.kind
		# Everything's rows are closer: its two columns hold more of them.
		layout.setVerticalSpacing(3 if kind == EVERYTHING else 5)
		for column in range(8):
			layout.setColumnStretch(column, 0)
			layout.setColumnMinimumWidth(column, 0)
		first = self._build_everything(layout) if kind == EVERYTHING else self._build_tokens(layout, kind)
		if self.current not in self.fields:
			self.current = first
		self.show()
		self.sync()
		self.place()
		if focus:
			self.enter()

	def _build_tokens(self, layout, kind):
		"""The rows of Names or Contents: a field beside its token, with a line of help.
		Returns the first field's name."""
		layout.setColumnStretch(3, 1)
		title = QLabel('All options \u00b7 ' + ('Names (fd)' if kind == NAMES else 'Contents (rg)'), self)
		title.setObjectName('search-sheet-title')
		keys = SheetHelp(self, right=True)
		keys.set_runs((('Tab moves \u00b7 Esc closes \u00b7 a field writes its token', 'text'),))
		layout.addWidget(title, 0, 0, 1, 3)
		layout.addWidget(keys, 0, 3, 1, 2)
		rows = [('mode', 'Pattern', 'state'), ('case', 'Case', 'state')]
		if kind == NAMES:
			rows += [('ext', 'Extensions', 'token'), ('not', 'Exclude', 'token'), ('type', 'Type', 'token'),
				('size', 'Size', 'token'), ('mod', 'Modified', 'token'), ('depth', 'Depth', 'token'),
				('path', 'Full path', 'token'), ('max', 'Max results', 'token')]
		else:
			rows += [('ext', 'Extensions', 'token'), ('not', 'Exclude', 'token'), ('name', 'File name', 'token'),
				('depth', 'Depth', 'token'), ('enc', 'Encoding', 'token'), ('rows', 'Rows', 'state'),
				('max', 'Max results', 'token')]
		rows += [(state, SHEET_LABELS.get(state, label), 'toggle') for state, token, icon, label, key in TOGGLES[kind]]
		for row, (name, label, role) in enumerate(rows, 1):
			layout.addWidget(QLabel(label, self), row, 0)
			field = self._field(name, role)
			layout.addWidget(field, row, 1, Qt.AlignLeft | Qt.AlignVCenter)
			self.tokens[name] = token = QLabel(self)
			token.setObjectName('search-sheet-token')
			layout.addWidget(token, row, 2)
			self.help[name] = SheetHelp(self)
			layout.addWidget(self.help[name], row, 3)
			key = {'mode': 'Alt+R', 'case': 'Alt+C', 'rows': 'Alt+W'}.get(name, '')
			if role == 'toggle':
				key = 'Alt+' + chr([entry[4] for entry in TOGGLES[kind] if entry[0] == name][0])
			if key:
				chip = QLabel(key, self)
				chip.setObjectName('search-sheet-key')
				layout.addWidget(chip, row, 4, Qt.AlignRight | Qt.AlignVCenter)
			self.fields[name] = (role, field)
			self.labels[name] = label
		self.syntax = SheetSyntax(self)
		self.syntax.reserve(self.fields)
		layout.addWidget(self.syntax, len(rows) + 1, 0, 1, 5)
		return rows[0][0]

	def _build_everything(self, layout):
		"""Everything's functions in groups, two columns of them (Done/FindFiles003.html,
		layout B): a row is a field and what it writes; the focused field's help is in the
		footer. Returns the first field's name."""
		title = QLabel('All options \u00b7 Everything', self)
		title.setObjectName('search-sheet-title')
		keys = SheetHelp(self, right=True)
		keys.set_runs((('Tab moves \u00b7 Esc closes \u00b7 a field writes its function', 'text'),))
		layout.addWidget(title, 0, 0, 1, 3)
		layout.addWidget(keys, 0, 4, 1, 3)
		layout.setColumnMinimumWidth(3, 18)
		layout.setColumnStretch(2, 1)
		layout.setColumnStretch(6, 1)
		last = 0
		for side, groups in enumerate(EVERYTHING_SHEET):
			row, column = 1, 4 * side
			for group, entries in groups:
				head = QLabel(group.upper(), self)
				head.setObjectName('search-sheet-group')
				layout.addWidget(head, row, column, 1, 3)
				row += 1
				for name, label, role in entries:
					layout.addWidget(QLabel(label, self), row, column)
					field = self._everything_field(name, role)
					layout.addWidget(field, row, column + 1, Qt.AlignLeft | Qt.AlignVCenter)
					self.tokens[name] = token = QLabel(self)
					token.setObjectName('search-sheet-token')
					layout.addWidget(token, row, column + 2)
					self.fields[name] = (role, field)
					self.labels[name] = label
					row += 1
			last = max(last, row)
		self.syntax = SheetSyntax(self, EVERYTHING_HELP)
		self.syntax.reserve(self.fields)
		layout.addWidget(self.syntax, last, 0, 1, 7)
		return EVERYTHING_SHEET[0][0][1][0][0]

	def _everything_field(self, name, role):
		if role in ('flag', 'check'):
			field = SheetCheck(self)
			field.toggled.connect(lambda checked, name=name: self._everything_edited(name))
		elif role in ('kind', 'type'):
			field = SheetCombo(self)
			values = (('', 'Both'), ('file', 'Files'), ('folder', 'Folders')) if role == 'kind' else \
				(('', 'Any'),) + tuple((extensions, label) for value, label, extensions in EVERYTHING_TYPES)
			for value, label in values:
				field.addItem(label, value)
			field.activated.connect(lambda index, name=name: self._everything_edited(name))
		else:
			field = QLineEdit(self)
			field.textEdited.connect(lambda text, name=name: self._everything_edited(name))
		if not isinstance(field, SheetCheck):
			# Narrower than the other sheets' fields: two columns of them share the pane.
			field.setFixedSize(88, 20)
		field.setFocusPolicy(Qt.StrongFocus)
		field.installEventFilter(self)
		return field

	def _everything_edited(self, name):
		"""A field of the Everything sheet changed: a flag sets the strip's state; the others
		write their term into the line (search_query.everything_set). While one field changes
		the line and nothing else does, it writes into the line as it was before its first
		change: a term it had to append (to a group or a `|` it never rewrites) is replaced
		as the field changes, not added again, and goes when the field is cleared."""
		if self._syncing:
			return
		role, field = self.fields[name]
		strip = self.strip
		line = strip.query.text()
		if role == 'flag':
			strip.set_state(name, field.isChecked())
			return
		edit = self._edit
		if edit is not None and edit[0] == name and edit[2] == line:
			line = edit[1]
		base = line
		if role == 'check':
			line = everything_set(line, name, '' if field.isChecked() else None)
		elif role == 'kind':
			chosen = field.currentData()
			for key in ('file', 'folder'):
				line = everything_set(line, key, '' if chosen == key else None)
		elif role == 'type':
			line = everything_set(line, 'ext', field.currentData() or None)
		elif role == 'exclude':
			line = everything_exclude(line, field.text().split())
		else:
			line = everything_set(line, name, field.text().strip() or None)
		self._edit = (name, base, line)
		strip._replace_line(line)

	def _sync_everything(self):
		"""Show the line's plain terms and the strip's flags in the Everything sheet. With
		Regex on the line is one expression: the function rows are disabled."""
		strip = self.strip
		line, regex = strip.query.text(), bool(strip.state['regex'])
		terms = {}
		for term in everything_terms(line):
			if term.plain:
				terms.setdefault(term.key, term)
		focus = QApplication.focusWidget()
		if regex and any(field is focus for role, field in self.fields.values() if role != 'flag'):
			# A disabled field loses the focus, and focus that leaves the strip closes it.
			self.fields['regex'][1].setFocus()
		self._syncing = True
		try:
			for name, (role, field) in self.fields.items():
				written = name in terms
				if role == 'flag':
					written = bool(strip.state[name])
					field.setChecked(written)
				elif role == 'check':
					field.setChecked(written)
				elif role == 'kind':
					chosen = 'file' if 'file' in terms else 'folder' if 'folder' in terms else ''
					written = bool(chosen)
					field.setCurrentIndex(field.findData(chosen))
				elif role == 'type':
					# The type whose list the line holds, else Any: it is a preset of Extensions.
					index = field.findData(everything_value(terms['ext']).lower()) if 'ext' in terms else -1
					written = index > 0
					field.setCurrentIndex(max(0, index))
				elif role == 'exclude':
					excluded = everything_exclusions(line)
					written = bool(excluded)
					if not field.hasFocus():
						field.setText(' '.join(excluded))
				elif not field.hasFocus():
					field.setText(everything_value(terms[name]) if written else '')
				field.setEnabled(role == 'flag' or not regex)
				label = self.tokens[name]
				label.setText('folder:' if role == 'kind' and 'folder' in terms else EVERYTHING_TOKENS.get(name, name + ':'))
				_restyle(label, 'state', 'set' if written and (role == 'flag' or not regex) else '')
				if name == self.current:
					self.syntax.show_option(name, self.labels[name], REGEX_ON if regex and role != 'flag' else '')
		finally:
			self._syncing = False

	def enter(self):
		"""Focus the current field: the keyboard works the sheet from there."""
		self.fields[self.current][1].setFocus(Qt.TabFocusReason)

	def focused(self, widget):
		"""The focus moved within the sheet: show the syntax of its field."""
		for name, (role, field) in self.fields.items():
			if field is widget or field.isAncestorOf(widget):
				if name != self.current:
					self.current = name
					self.sync()
				return

	def _field(self, name, role):
		if role == 'state' and name in CHOICES or name in ('type', 'enc'):
			field = SheetCombo(self)
			values = {'type': TYPE_LABELS, 'enc': (('auto', 'Automatic'), ('windows-1252', 'Windows-1252'))}.get(name) or \
				tuple((value, value.capitalize()) for value in CHOICES[name])
			for value, label in values:
				field.addItem(label, value)
			field.activated.connect(lambda index, name=name, role=role: self._edited(name, role))
		elif role == 'toggle' or name == 'path':
			field = SheetCheck(self)
			field.toggled.connect(lambda checked, name=name, role=role: self._edited(name, role))
		else:
			field = QLineEdit(self)
			field.textEdited.connect(lambda text, name=name, role=role: self._edited(name, role))
		if not isinstance(field, SheetCheck):
			field.setFixedSize(112, 20)
		field.setFocusPolicy(Qt.StrongFocus)
		field.installEventFilter(self)
		return field

	def _edited(self, name, role):
		if self._syncing:
			return
		kind, field = self.fields[name]
		if role == 'state':
			self.strip.set_state(name, field.currentData())
		elif role == 'toggle':
			self.strip.set_state(name, field.isChecked())
		elif isinstance(field, QComboBox):
			value = field.currentData()
			default = {'type': 'f', 'enc': 'auto'}[name]
			self.strip.set_token(name, None if value == default else value)
		elif isinstance(field, QCheckBox):
			self.strip.set_token(name, 'on' if field.isChecked() else None)
		else:
			self.strip.set_token(name, field.text().strip() or None)

	def sync(self):
		"""Show the line's tokens and the strip's state: fields, token colours, help and the
		focused field's syntax. A hidden sheet, or one built for the other mode, waits: open()
		syncs it."""
		if self.isHidden() or self.kind != self.strip.kind:
			return
		if self.kind == EVERYTHING:
			self._sync_everything()
			return
		query = parse(self.strip.query.text(), self.strip.kind)
		tokens = {token.key: token for token in query.tokens}
		self._syncing = True
		try:
			for name, (role, field) in self.fields.items():
				if role in ('state', 'toggle'):
					value = self.strip.effective(name)
				else:
					value = tokens[name].text if name in tokens else None
				if isinstance(field, QComboBox):
					default = {'type': 'f', 'enc': 'auto'}.get(name)
					index = field.findData(value if value is not None else default)
					if index >= 0:
						field.setCurrentIndex(index)
				elif isinstance(field, QCheckBox):
					field.setChecked(bool(value) if role == 'toggle' else value == 'on')
				elif not field.hasFocus():
					field.setText(value or '')
				self._show_help(name, role, field, tokens)
		finally:
			self._syncing = False

	def _token_key(self, name, role):
		if role == 'toggle':
			return next(token for state, token, icon, label, key in TOGGLES[self.strip.kind] if state == name)
		return name if name in TOKENS else None

	def _show_help(self, name, role, field, tokens):
		key = self._token_key(name, role)
		token = tokens.get(key) if key else None
		error = bool(token and token.error)
		if token is None:
			text, state = (SHEET_HELP[name][1] if role == 'toggle' else TOKENS[key][3].split('  ')[0]) if key else '\u2014', ''
		else:
			text, state = key + ':' + quote(token.text), 'error' if error else 'set'
		label = self.tokens[name]
		label.setText(text)
		_restyle(label, 'state', state)
		self.help[name].set_runs(((token.error, 'error'),) if error else _runs(SHEET_HELP[name][0], 'text', 'code'))
		if isinstance(field, SheetCombo):
			if field.error != error:
				field.error = error
				field.update()
		elif isinstance(field, QLineEdit):
			_restyle(field, 'error', error)
		if name == self.current:
			reason = '%s:%s cannot be read: %s It is ignored.' % (key, quote(token.text), token.error) if error else ''
			self.syntax.show_option(name, self.labels[name], reason)

	def keyPressEvent(self, event):
		"""Esc, Ctrl+Space or Enter returns to the query line (the strip's Alt keys are taken
		before the fields: eventFilter). No other key leaves the sheet: F5 in a field must not
		copy the pane's files."""
		key, modifiers = event.key(), event.modifiers() & ~Qt.KeypadModifier
		if key in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter) or key == Qt.Key_Space and modifiers == Qt.ControlModifier:
			self.hide()
			self.strip.query.setFocus()
		event.accept()

	def focusNextPrevChild(self, forward):
		"""Tab and Shift+Tab go round the fields: they never leave the sheet."""
		fields = [field for role, field in self.fields.values() if field.isEnabled()]
		focus = QApplication.focusWidget()
		index = next((index for index, field in enumerate(fields) if field is focus or field.isAncestorOf(focus)), -1)
		fields[(index + (1 if forward else -1)) % len(fields)].setFocus(Qt.TabFocusReason if forward else Qt.BacktabFocusReason)
		return True

	def place(self):
		"""Below the strip, across its pane; the shadow takes SHADOW more on each side."""
		strip, widget = self.strip, self.strip.widget
		if self.kind == EVERYTHING:
			# A narrow pane has no room for what each row writes beside its field: the footer
			# names it for the focused one.
			wide = widget.width() >= EVERYTHING_WIDE
			for token in self.tokens.values():
				token.setVisible(wide)
		top = strip.mapTo(widget, QPoint(0, strip.height())).y() + 2
		self.setGeometry(8 - SHADOW, top, widget.width() - 16 + 2 * SHADOW, self.sizeHint().height())
		self.raise_()


def _restyle(widget, name, value):
	"""Set a property the style sheet selects on, and apply it."""
	if widget.property(name) != value:
		widget.setProperty(name, value)
		widget.style().unpolish(widget)
		widget.style().polish(widget)


class SearchStrip(QFrame):
	def __init__(self, widget, pane, kind, edit=None):
		super().__init__(widget)
		self.widget, self.pane = widget, pane
		settings = _settings()
		self.states, self.recent = {}, {}
		for name in KINDS:
			saved = settings.get(name) if isinstance(settings.get(name), dict) else {}
			state = dict(DEFAULTS[name])
			for key, default in DEFAULTS[name].items():
				value = (saved.get('state') or {}).get(key) if isinstance(saved.get('state'), dict) else None
				if type(value) is type(default) and (key not in CHOICES or value in CHOICES[key]):
					state[key] = value
			self.states[name] = state
			recent = saved.get('recent')
			self.recent[name] = [entry for entry in recent if isinstance(entry, str)][:RECENT] if isinstance(recent, list) else []
		self.lines = dict.fromkeys(KINDS, '')
		self.home = Home(widget)
		self.edit, self.fixed_input = edit, None
		self.parent_location = self.home.location
		self.parent_origin = (self.home.filter_text, self.home.cursor)
		# Everything (Done/FindFiles003.md): the database's folders, read once per look at
		# the scopes, and the folder of the step being edited.
		self._database, self.fixed_folder = None, ''
		if edit is not None:
			view = views.REGISTRY.get(edit)
			kind = view.step.kind
			self.states[kind].update(dict(view.step.state))
			self.lines[kind] = view.step.query
			self.fixed_input, self.scope = view.input, view.step.scope
			self.fixed_folder = dict(view.step.options).get('folder') or ''
			self.parent_location, self.parent_origin = view.parent, view.origin
		self.kind = kind
		self.scope = self.scope if edit is not None else self._default_scope()
		self.pending, self.pending_rows, self.last_run = None, None, None
		self.recall = None
		self._items = {}
		self.setObjectName('search-strip')
		self._build()
		self.timer = QTimer(self)
		self.timer.setSingleShot(True)
		self.timer.timeout.connect(self.run)
		self.status_timer = QTimer(self)
		self.status_timer.setInterval(200)
		self.status_timer.timeout.connect(self._update_status)
		QApplication.instance().focusChanged.connect(self._focus_changed)
		self.query.set_text(self.lines[kind])
		self.query.textChanged.connect(self._changed)
		self._refresh()

	# -- Building ---------------------------------------------------------------------------

	def _build(self):
		layout = QVBoxLayout(self)
		layout.setContentsMargins(4, 3, 4, 3)
		layout.setSpacing(2)
		first, second = QHBoxLayout(), QHBoxLayout()
		first.setSpacing(4)
		second.setSpacing(2)
		layout.addLayout(first)
		layout.addLayout(second)
		self.crumbs = QLabel(self)
		self.crumbs.setObjectName('search-crumbs')
		self.crumbs.setTextFormat(Qt.PlainText)
		self.crumbs.setMaximumWidth(180)
		first.addWidget(self.crumbs)
		self.kind_button = self._button('', 'Names (Shift+F7), contents (Alt+F7) or Everything (Ctrl+E)')
		self.kind_button.setPopupMode(QToolButton.InstantPopup)
		self.kind_button.setMenu(QMenu(self.kind_button))
		self.kind_button.menu().aboutToShow.connect(self._fill_kinds)
		first.addWidget(self.kind_button)
		self.query = QueryEdit(self)
		first.addWidget(self.query, 1)
		self.highlighter = Highlighter(self)
		self.sheet_button = self._button('\u22ef', 'All options (Ctrl+Space)')
		self.sheet_button.clicked.connect(self.toggle_sheet)
		first.addWidget(self.sheet_button)
		self.mode_button = self._button('', 'Pattern mode (Alt+R cycles)')
		self.mode_button.clicked.connect(lambda: self.cycle('mode'))
		second.addWidget(self.mode_button)
		self.case_button = self._button('', 'Case (Alt+C cycles)')
		self.case_button.clicked.connect(lambda: self.cycle('case'))
		second.addWidget(self.case_button)
		self.flag_buttons = {}
		for state, text, label, key in FLAGS:
			button = self._button(text, '%s (Alt+%s)' % (label, chr(key)))
			button.setCheckable(True)
			button.clicked.connect(lambda checked=False, state=state: self.flip(state))
			second.addWidget(button)
			self.flag_buttons[state] = button
		self.toggle_buttons = {}
		for kind in (NAMES, CONTENTS):
			for state, token, icon, label, key in TOGGLES[kind]:
				if state in self.toggle_buttons:
					continue
				button = self._button('', '%s (Alt+%s)' % (label, chr(key)))
				button.setCheckable(True)
				button.setProperty('icon_name', icon)
				button.clicked.connect(lambda checked=False, state=state: self.flip(state))
				second.addWidget(button)
				self.toggle_buttons[state] = button
		self.rows_button = self._button('', 'Rows: lines or files (Alt+W)')
		self.rows_button.clicked.connect(lambda: self.cycle('rows'))
		second.addWidget(self.rows_button)
		self.scope_button = self._button('', 'Search in (Alt+I)')
		self.scope_button.setPopupMode(QToolButton.InstantPopup)
		self.scope_button.setMenu(QMenu(self.scope_button))
		self.scope_button.menu().aboutToShow.connect(self._fill_scopes)
		second.addWidget(self.scope_button)
		self.status = QLabel(self)
		self.status.setObjectName('search-status')
		self.status.setTextFormat(Qt.PlainText)
		self.status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
		self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
		second.addWidget(self.status, 1)
		self.completer = Completer(self)
		self.sheet = OptionsSheet(self)
		self.setFocusProxy(self.query)

	def _button(self, text, tooltip):
		button = QToolButton(self)
		button.setText(text)
		button.setToolTip(tooltip)
		button.setAccessibleName(tooltip)
		# Tab reaches it, a click does not take the caret from the query.
		button.setFocusPolicy(Qt.TabFocus)
		button.setAutoRaise(True)
		button.installEventFilter(self)
		return button

	def _icon(self, name):
		ratio = self.devicePixelRatioF()
		return QIcon(table_icon(name, self.palette().color(QPalette.WindowText), ratio, 14))

	# -- State --------------------------------------------------------------------------------

	@property
	def state(self):
		return self.states[self.kind]

	def _default_scope(self):
		# A search result or a filtered folder: its shown items, even none (then refused).
		home = self.home
		if self.kind == EVERYTHING:
			return 'computer'
		if self.kind == CONTENTS and self._narrowed():
			return 'shown'
		return 'folder' if home.folder is not None else 'other'

	def _narrowed(self):
		home = self.home
		return home.listing is not None and (views.is_view(home.location) or bool(home.filter_text))

	def scopes(self):
		"""The scopes this mode offers here, with their labels."""
		if self.edit is not None:
			return [(self.scope, SCOPES[self.scope])]
		if self.kind == EVERYTHING:
			return self._everything_scopes()[0]
		home, result = self.home, []
		# A result below My Computer has rows to search, and no folder.
		if home.folder is not None:
			result.append(('folder', '%s: %s' % (SCOPES['folder'], home.folder)))
		if self.kind == CONTENTS and home.root is not None and home.listing is not None:
			if len(home.visible) or self._narrowed():
				result.append(('shown', '%s: %s' % (SCOPES['shown'], format(len(home.visible), ','))))
			if len(home.selected):
				result.append(('selected', '%s: %s' % (SCOPES['selected'], format(len(home.selected), ','))))
		other = self._other_root()
		if other is not None:
			result.append(('other', '%s: %s' % (SCOPES['other'], other)))
		return result

	def _everything_scopes(self):
		"""Find files (Everything) (Done/FindFiles003.md): (the scopes with their labels, the
		local folders outside the database as (scope, folder)). My Computer is the folders
		of the Everything database, and its entry says so; the pane's folder and the other
		pane's are scopes inside the database only."""
		generator = views.get_generator(EVERYTHING)
		if self._database is None:
			try:
				self._database = tuple(generator.folders()) if generator is not None else ()
			except (ValueError, RuntimeError, OSError):
				self._database = ()
		count = len(self._database)
		offered = [('computer', '%s (%s of the Everything database)' % (SCOPES['computer'],
			'1 folder' if count == 1 else '{:,} folders'.format(count)))]
		outside = []
		for scope, folder in (('folder', self.home.folder), ('other', self._other_root())):
			if folder is None or generator is None:
				continue
			if generator.covers(self._database, folder):
				offered.append((scope, '%s: %s' % (SCOPES[scope], folder)))
			else:
				outside.append((scope, folder))
		return offered, outside

	def _other_pane(self):
		panes = self.pane.window.get_panes() if self.pane is not None and self.pane.window is not None else []
		return next((pane for pane in panes if pane is not self.pane), None)

	def _other_root(self):
		"""The other pane's folder, or None when it shows none: also for a result below My Computer."""
		other = self._other_pane()
		if other is None:
			return None
		try:
			return views.root_of(other.get_path()) or None
		except (ValueError, FileNotFoundError):
			return None

	def tokens(self, text=None):
		"""The line's terms, drawn as chips: the tokens of Names and Contents; Everything's
		functions, and none of them with Regex on, when the line is one expression."""
		text = self.query.text() if text is None else text
		if self.kind != EVERYTHING:
			return parse(text, self.kind).tokens
		return () if self.state['regex'] else everything_terms(text)

	def effective(self, name):
		"""A toggle's or choice's value for this query: its token, else the strip's state."""
		if self.kind == EVERYTHING:
			return self.state.get(name)
		options = parse(self.query.text(), self.kind).options
		if name == 'recursive':
			return options['depth'] != 1 if 'depth' in options else self.state['recursive']
		option = {'hidden': 'hidden', 'ignore': 'ignore', 'links': 'links', 'case': 'case', 'rows': 'rows'}.get(name)
		if option is not None and option in options:
			return options[option]
		return self.state.get(name)

	def _token_of(self, name):
		return {'recursive': 'depth', 'hidden': 'hidden', 'ignore': 'ignore', 'links': 'links', 'case': 'case',
			'rows': 'rows'}.get(name)

	def set_state(self, name, value):
		token = self._token_of(name)
		if token is not None and any(item.key == token for item in parse(self.query.text(), self.kind).tokens):
			self._replace_line(set_token(self.query.text(), token, None))
		self.state[name] = value
		if name == 'regex':
			# Everything's Regex: the line is one expression, without chips or completion.
			self.highlighter.rehighlight()
			if value:
				self.completer.hide()
		self._changed()

	def flip(self, name):
		self.set_state(name, not self.effective(name))

	def cycle(self, name):
		if name == 'rows' and self.kind != CONTENTS:
			return
		choices = CHOICES[name]
		current = self.effective(name) if name != 'mode' else self.state['mode']
		self.set_state(name, choices[(choices.index(current) + 1) % len(choices)] if current in choices else choices[0])

	def set_token(self, key, value):
		self._replace_line(set_token(self.query.text(), key, value))

	def _replace_line(self, text):
		position = self.query.cursor()
		self.query.blockSignals(True)
		self.query.set_text(text, min(position, len(text)))
		self.query.blockSignals(False)
		self.query.viewport().update()
		self._changed()

	def switch(self, kind):
		if kind == self.kind or self.edit is not None or views.get_generator(kind) is None:
			return
		self.lines[self.kind] = self.query.text()
		self.kind = kind
		if self.scope not in dict(self.scopes()):
			self.scope = self._default_scope()
		self.query.blockSignals(True)
		self.query.set_text(self.lines[kind])
		self.query.blockSignals(False)
		self.highlighter.rehighlight()
		if self.sheet.isVisible():
			self.sheet.open()
		self._changed()

	def options(self, query):
		state = self.state
		options = {'mode': state['mode'], 'case': state['case'], 'recursive': state['recursive'], 'pattern': query.text}
		if self.kind == NAMES:
			options.update(hidden=state['hidden'], ignore=state['ignore'], links=state['links'], type='f')
		else:
			options['rows'] = state['rows']
		options.update(query.options)
		return options

	# -- Running ------------------------------------------------------------------------------

	def _changed(self):
		self.recall = None
		self._refresh()
		self.timer.stop()
		if self.kind in (NAMES, EVERYTHING) or self.scope in ('shown', 'selected'):
			self.timer.start(DELAYS[self.kind])

	def _line(self):
		"""The line a step keeps: Everything's as typed (it goes to Everything as it is); the
		other modes' without spaces around it."""
		text = self.query.text()
		return text if self.kind == EVERYTHING else text.strip()

	def _everything_plan(self, text):
		"""(input, options, parent, origin) of a Find files (Everything) step
		(Done/FindFiles003.md). Its rows are below My Computer whatever it searches. It
		starts a new chain: the result's parent is what it searched, My Computer or the
		scope's folder, never a search result."""
		generator = views.get_generator(EVERYTHING)
		if self.edit is not None:
			folder, parent, origin = self.fixed_folder, self.parent_location, self.parent_origin
		else:
			folder = '' if self.scope == 'computer' else self._other_root() if self.scope == 'other' else self.home.folder
			if folder is None:
				raise ValueError('The other pane shows no local folder.' if self.scope == 'other' else
					'This location has no folder: search My Computer.')
			parent, origin = (as_url(folder) if folder else views.COMPUTER_URL), ('', None)
		options = dict(self.state, query=text, folder=folder, columns=tuple(generator.columns()))
		return views.Input(views.MY_COMPUTER), options, parent, origin

	def _input(self):
		if self.fixed_input is not None:
			return self.fixed_input
		home = self.home
		if self.scope == 'other':
			root = self._other_root()
			if root is None:
				raise ValueError('The other pane shows no local folder.')
			return views.Input(root)
		if home.root is None:
			raise ValueError('Search needs a local folder or a search result.')
		if self.scope == 'folder':
			if home.folder is None:
				raise ValueError('This search result has no folder: search its shown or selected items.')
			return views.Input(home.root)
		cached = self._items.get(self.scope)
		if cached is None:
			if not home.complete:
				home = self._finished_home()
			entries = home.visible if self.scope == 'shown' else home.selected
			if not len(entries):
				raise ValueError('No items to search')
			# Expanded on the run's thread: a large result takes a while (Done/GeneratedViews001.md).
			capture = views.Capture(home.listing, entries, home.root, self.scope == 'selected')
			# A later step keeps the result's rows within the folders it searched.
			within = views.within_of(home.location)
			if self.scope == 'shown':
				cached = views.Input(home.root, None, home.location, home.filter_text, home.hidden_shown, capture=capture,
					within=within)
			else:
				cached = views.Input(home.root, None, home.location, capture=capture, within=within)
			self._items[self.scope] = cached
		return cached

	def _finished_home(self):
		"""The strip opened on a running search, which shows some of its rows: searching them
		would look like searching all of them. Its rows once it has finished and the pane
		shows them all."""
		view = views.REGISTRY.get(views.split(self.home.location)[0])
		if view.run is not None or self.pending is None and \
				not views.is_shown(view, self.widget._model.sourceModel()._displayed):
			raise ValueError('This search is still running: search its items once it has finished.')
		if self.pending is not None:
			raise ValueError('This search finished after the strip opened: reopen the strip to search its items.')
		self.home = Home(self.widget)
		self._refresh()
		return self.home

	def run(self, explicit=False):
		"""Start the search the line describes, unless it already runs. `explicit`: Enter,
		which also runs an empty Names query (every file) and a folder's Contents. False when
		the line is refused; the status says why."""
		self.timer.stop()
		query = parse(self.query.text(), self.kind)
		text = self.query.text().strip()
		# Names runs on tokens alone (ext:cpp) as you type; with neither text nor tokens it lists
		# every file, so only on Enter. Contents always needs text. Everything lists every item
		# of its database for an empty line, so only on Enter too.
		if self.kind == EVERYTHING:
			idle = not text and not explicit
		else:
			idle = not query.text and (self.kind == CONTENTS or not (explicit or query.options))
		if idle:
			self._show_home()
			self._refresh()
			return True
		if views.get_generator(self.kind) is None:
			self._message('This search is not installed.')
			return False
		if self.kind == EVERYTHING:
			# As typed: with Regex on, ` foo ` differs from `foo`.
			text = self._line()
		parent, origin = self.parent_location, self.parent_origin
		try:
			if self.kind == EVERYTHING:
				input_, options, parent, origin = self._everything_plan(text)
			else:
				input_, options = self._input(), self.options(query)
		except ValueError as error:
			self._message(str(error))
			return False
		rows = views.NAMES if self.kind in (NAMES, EVERYTHING) else \
			views.FILES if options.get('rows') == 'files' else views.LINES
		step = views.Step(self.kind, text, self.scope, tuple(sorted(options.items())),
			tuple(sorted(self.state.items())), rows)
		if self.pending is not None and self.last_run == (step, input_):
			return True
		self.last_run = step, input_
		# A pending view keeps its rows' kind, its root (a row's target is its label joined
		# to the root) and its parent: a change of one, such as another scope, makes a new view.
		pending = views.REGISTRY.get(self.pending) if self.pending is not None else None
		if pending is not None and self.pending_rows == rows and pending.input.root == input_.root and \
				pending.parent == parent:
			views.REGISTRY.start(self.pending, step, input_)
		else:
			previous = self.pending
			self.pending = views.REGISTRY.create(step, input_, parent, origin)
			self.pending_rows = rows
			views.REGISTRY.start(self.pending)
			self.pane.set_path(views.SCHEME + str(self.pending))
			if previous is not None:
				views.REGISTRY.remove(previous)
		self.status_timer.start()
		self._update_status()
		return True

	def _show_home(self):
		"""Back to where the strip opened, with its Filter Bar text and cursor."""
		if self.pending is None:
			return
		number, self.pending, self.last_run = self.pending, None, None
		views.REGISTRY.remove(number)
		self._go_home()

	def _go_home(self):
		home, widget = self.home, self.widget
		def restore():
			if home.filter_text:
				widget.set_filter_text(home.filter_text)
			if home.cursor:
				try:
					widget.place_cursor_at(home.cursor)
				except ValueError:
					pass
		self.pane.set_path(home.location, callback=restore)

	def keep(self, other=False):
		"""Enter (or Down): keep the result as a step; Ctrl+Enter keeps it in the other pane.
		A refused line keeps nothing: the pane may still show the previous line's result."""
		if not self.run(explicit=True):
			return
		number = self.pending
		if number is None:
			self.close()
			return
		self.pending = None
		views.REGISTRY.keep(number)
		self._remember()
		other_pane = self._other_pane() if other else None
		if other_pane is not None:
			other_pane.set_path(views.SCHEME + str(number))
			self._go_home()
		else:
			# The pane already shows the view: now it enters history.
			self.widget.location_changed.emit(self.widget)
		self.close()

	def escape(self):
		number = self.pending
		if number is not None and views.REGISTRY.get(number).run is not None:
			views.REGISTRY.stop(number)
			self._update_status()
			return
		self._show_home()
		self.close()

	def close(self):
		self.timer.stop()
		self.status_timer.stop()
		self.completer.hide()
		self.sheet.hide()
		try:
			QApplication.instance().focusChanged.disconnect(self._focus_changed)
		except (TypeError, RuntimeError):
			pass
		# A kept step needs no expanded items: Ctrl+R recaptures, Edit expands them again.
		for cached in self._items.values():
			cached.capture.release()
		self.widget.close_search_strip(self)

	def _remember(self):
		text = self._line()
		recent = self.recent[self.kind]
		if text.strip():
			if text in recent:
				recent.remove(text)
			recent.insert(0, text)
			del recent[RECENT:]
		_save({name: {'state': dict(self.states[name]), 'recent': list(self.recent[name])} for name in KINDS})

	# -- Display ------------------------------------------------------------------------------

	def _refresh(self):
		kind = self.kind
		everything = kind == EVERYTHING
		self.kind_button.setText(KIND_NAMES[kind] + ' \u25be')
		home = self.home
		# Everything starts a new chain: it shows no chain before it.
		chain = views.is_view(self.parent_location) and not everything
		crumbs = views.describe(self.parent_location).split(' \u00b7 ')[0] if chain else (home.root or '')
		# A folder shows in the scope pill; a search result shows the chain that made it.
		self.crumbs.setVisible(chain)
		self.crumbs.setText(self.crumbs.fontMetrics().elidedText(crumbs, Qt.ElideLeft, 180))
		self.crumbs.setToolTip(crumbs)
		# Line two: pattern mode and case for Names and Contents; Everything's four flags.
		self.mode_button.setVisible(not everything)
		self.case_button.setVisible(not everything)
		if not everything:
			mode = self.state['mode']
			self.mode_button.setIcon(self._icon(MODE_ICONS[mode]))
			self.mode_button.setToolTip('%s (Alt+R cycles)' % MODE_NAMES[mode])
			self.case_button.setText(CASE_TEXT[self.effective('case')])
		for state, button in self.flag_buttons.items():
			button.setVisible(everything)
			button.setChecked(everything and bool(self.state[state]))
		names = {state for state, token, icon, label, key in TOGGLES[kind]}
		for state, button in self.toggle_buttons.items():
			button.setVisible(state in names)
			button.setIcon(self._icon(button.property('icon_name')))
			button.setChecked(bool(self.effective(state)))
		self.rows_button.setVisible(kind == CONTENTS)
		self.rows_button.setText('Lines' if self.effective('rows') != 'files' else 'Files')
		labels = dict(self.scopes())
		if self.scope not in labels and labels:
			self.scope = next(iter(labels))
		self.scope_button.setText(self._scope_text(labels) + ' \u25be')
		self.scope_button.setToolTip('Search in %s (Alt+I)' % labels.get(self.scope, 'nothing'))
		self.scope_button.setEnabled(self.edit is None)
		self.query.setPlaceholderText(PLACEHOLDERS[kind] +
			(' (Enter searches)' if kind == CONTENTS and self.scope not in ('shown', 'selected') else ''))
		self.query.viewport().update()
		self.sheet.sync()
		self._update_status()

	def _scope_text(self, labels):
		label = labels.get(self.scope)
		if label is None:
			return 'in nothing'
		if self.scope == 'computer':
			# Its entry says what My Computer covers here; the pill keeps the name.
			return 'in ' + SCOPES['computer']
		value = label.split(': ', 1)[-1]
		if self.scope in ('shown', 'selected'):
			return 'in %s %s items' % (value, self.scope)
		return 'in ' + self.scope_button.fontMetrics().elidedText(value, Qt.ElideLeft, 160)

	def _fill_kinds(self):
		"""The modes whose search is installed; Everything's comes with its plug-in."""
		menu = self.kind_button.menu()
		menu.clear()
		for kind, text in ((NAMES, '&Names (fd)    Shift+F7'), (CONTENTS, '&Contents (rg)    Alt+F7'),
				(EVERYTHING, '&Everything    Ctrl+E')):
			if views.get_generator(kind) is not None:
				action = menu.addAction(text, lambda kind=kind: self.switch(kind))
				action.setCheckable(True)
				action.setChecked(kind == self.kind)

	def _fill_scopes(self):
		menu = self.scope_button.menu()
		menu.clear()
		# The database's folders are read again each time the menu opens.
		self._database = None
		for index, (scope, label) in enumerate(self.scopes(), 1):
			action = menu.addAction('&%d  %s' % (index, label), lambda scope=scope: self.set_scope(scope))
			action.setCheckable(True)
			action.setChecked(scope == self.scope)
		if self.kind != EVERYTHING or self.edit is not None:
			return
		# A local folder outside the database is no scope: it can be added, or searched with fd.
		generator = views.get_generator(EVERYTHING)
		for scope, folder in self._everything_scopes()[1]:
			menu.addSeparator()
			menu.addAction('%s: %s (not indexed)' % (SCOPES[scope], folder)).setEnabled(False)
			menu.addAction('Add %s to the Everything database\u2026' % folder,
				lambda folder=folder: generator.add_folder(self.pane, folder))
			menu.addAction('Find in %s with fd (Shift+F7)' % folder, lambda scope=scope: self._find_with_fd(scope))

	def _find_with_fd(self, scope):
		self.scope = scope
		self.switch(NAMES)

	def set_scope(self, scope):
		if scope != self.scope:
			self.scope = scope
			self._changed()

	def _message(self, text, error=False):
		self.status.setText(text)
		self.status.setToolTip(text)
		if self.status.property('error') != error:
			self.status.setProperty('error', error)
			self.status.style().unpolish(self.status)
			self.status.style().polish(self.status)

	def _update_status(self):
		query = parse(self.query.text(), self.kind)
		if query.errors:
			token = query.errors[0]
			message = '%s:%s \u2014 %s' % (token.key, token.text, token.error)
			self._message(message, True)
			# A narrow pane may hide line two's status: the window's status bar says it too.
			window = self.window()
			if hasattr(window, 'show_status_message'):
				from html import escape
				window.show_status_message(escape(message), 8)
			return
		if self.pending is None:
			self._message('Tab completes \u00b7 Ctrl+Space options \u00b7 Enter keeps' if query.text else
				'Type, then Enter keeps the result as a step')
			return
		try:
			view = views.REGISTRY.get(self.pending)
		except FileNotFoundError:
			return
		self._message(views.status_text(view))
		if view.run is None:
			self.status_timer.stop()

	def toggle_sheet(self):
		if self.sheet.isVisible():
			self.sheet.hide()
			self.query.setFocus()
			return
		self.sheet.open()
		self.sheet.enter()

	# -- Keys ---------------------------------------------------------------------------------

	def key_pressed(self, event):
		key, modifiers = event.key(), event.modifiers() & ~Qt.KeypadModifier
		completer = self.completer
		if completer.isVisible():
			if key in (Qt.Key_Up, Qt.Key_Down):
				completer.move_selection(-1 if key == Qt.Key_Up else 1)
				return True
			if key == Qt.Key_Tab or key in (Qt.Key_Return, Qt.Key_Enter) and self.kind != EVERYTHING:
				self._complete(completer.chosen())
				return True
			if key in (Qt.Key_Return, Qt.Key_Enter):
				# Everything's words are the query: Enter searches for `file`, Tab writes `file:`.
				completer.hide()
			if key == Qt.Key_Escape:
				completer.hide()
				return True
		if key in (Qt.Key_Return, Qt.Key_Enter):
			self.keep(other=bool(modifiers & Qt.ControlModifier))
			return True
		if key == Qt.Key_Escape:
			if self.sheet.isVisible():
				self.sheet.hide()
			else:
				self.escape()
			return True
		if key == Qt.Key_F7 and modifiers in (Qt.ShiftModifier, Qt.AltModifier):
			self.switch(NAMES if modifiers == Qt.ShiftModifier else CONTENTS)
			return True
		if key == Qt.Key_E and modifiers == Qt.ControlModifier:
			self.switch(EVERYTHING)
			return True
		if key == Qt.Key_Space and modifiers == Qt.ControlModifier:
			self.toggle_sheet()
			return True
		if key == Qt.Key_F1 and not modifiers:
			if not self._one_expression():
				self.completer.offer(self.kind, '', everything=True)
			return True
		if modifiers == Qt.AltModifier:
			return self._alt(key)
		if key == Qt.Key_Up and not modifiers:
			self._walk_recent(1)
			return True
		if key == Qt.Key_Down and not modifiers:
			if self.recall is not None:
				self._walk_recent(-1)
			else:
				self.keep()
			return True
		if key in (Qt.Key_Tab, Qt.Key_Backtab):
			if not modifiers & (Qt.ControlModifier | Qt.AltModifier):
				self.focusNextPrevChild(key == Qt.Key_Tab)
			return True
		QTimer.singleShot(0, self._offer_completion)
		return False

	def focusNextPrevChild(self, forward):
		"""Tab and Shift+Tab go round the query and the buttons in reading order: they never
		leave the strip."""
		controls = [self.kind_button, self.query, self.sheet_button, self.mode_button, self.case_button,
			*self.flag_buttons.values(), *self.toggle_buttons.values(), self.rows_button, self.scope_button]
		controls = [control for control in controls if control.isVisibleTo(self) and control.isEnabled()]
		focus = QApplication.focusWidget()
		index = next((index for index, control in enumerate(controls) if control is focus), controls.index(self.query))
		self.completer.hide()
		controls[(index + (1 if forward else -1)) % len(controls)].setFocus(
			Qt.TabFocusReason if forward else Qt.BacktabFocusReason)
		return True

	def eventFilter(self, watched, event):
		"""Keys on a focused button: Space presses it and Tab moves on, as Qt does; Enter, Alt
		and the strip's other keys work as in the query; Esc returns to the query, and typing
		types there. No other key leaves the strip: F5 or Del must not reach the pane."""
		if event.type() != QEvent.KeyPress:
			return False
		key, modifiers = event.key(), event.modifiers() & ~Qt.KeypadModifier
		if key in (Qt.Key_Tab, Qt.Key_Backtab) and not modifiers & (Qt.ControlModifier | Qt.AltModifier) or \
				key == Qt.Key_Space and not modifiers:
			return False
		if key == Qt.Key_Escape:
			self.query.setFocus()
		elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space, Qt.Key_F7) or modifiers == Qt.AltModifier or \
				key == Qt.Key_E and modifiers == Qt.ControlModifier:
			self.key_pressed(event)
		elif event.text().isprintable() and event.text():
			self.query.setFocus()
			QApplication.sendEvent(self.query, QKeyEvent(QEvent.KeyPress, key, event.modifiers(), event.text()))
		return True

	def _alt(self, key):
		if self.kind == EVERYTHING:
			# Its flags take Alt+C, W, P and R, which cycle case, rows and mode elsewhere.
			for state, text, label, flag_key in FLAGS:
				if key == flag_key:
					self.flip(state)
					return True
			if key == Qt.Key_I and self.scope_button.isEnabled():
				self.scope_button.showMenu()
			return key == Qt.Key_I
		for state, token, icon, label, toggle_key in TOGGLES[self.kind]:
			if key == toggle_key:
				self.flip(state)
				return True
		if key == Qt.Key_R:
			self.cycle('mode')
		elif key == Qt.Key_C:
			self.cycle('case')
		elif key == Qt.Key_W:
			self.cycle('rows')
		elif key == Qt.Key_I:
			if self.scope_button.isEnabled():
				self.scope_button.showMenu()
		else:
			return False
		return True

	def _walk_recent(self, step):
		recent = self.recent[self.kind]
		if self.recall is None:
			if self.query.text() or not recent or step < 0:
				return
			index = 0
		else:
			index = self.recall + step
		if not 0 <= index < len(recent):
			return
		self.query.blockSignals(True)
		self.query.set_text(recent[index])
		self.query.blockSignals(False)
		self._changed()
		self.recall = index

	def _word(self):
		"""(start, word) of the word before the cursor."""
		text, position = self.query.text(), self.query.cursor()
		start = position
		while start and not text[start - 1].isspace():
			start -= 1
		return start, text[start:position]

	def _offer_completion(self):
		if not self.isVisible():
			return
		start, word = self._word()
		if word and ':' not in word and not word.startswith('"') and word.isalpha() and not self._one_expression():
			self.completer.offer(self.kind, word)
		else:
			self.completer.hide()

	def _one_expression(self):
		"""Whether the line is one regular expression (Everything with Regex on): it has no
		functions to complete."""
		return self.kind == EVERYTHING and bool(self.state['regex'])

	def _complete(self, key):
		self.completer.hide()
		if key is None:
			return
		start, word = self._word()
		text = self.query.text()
		position = self.query.cursor()
		self.query.set_text(text[:start] + key + ':' + text[position:], start + len(key) + 1)

	def _focus_changed(self, old, new):
		if new is None or not self.isVisible():
			return
		window = new.window()
		if window is not None and window.windowFlags() & Qt.Popup == Qt.Popup:
			return
		if self.sheet.isAncestorOf(new):
			self.sheet.focused(new)
			return
		if self.isAncestorOf(new) or new is self.sheet:
			return
		# Focus left the strip (a click in the rows, the other pane, ...): keep what it shows.
		if self.pending is not None:
			self.keep()
		else:
			self.close()
