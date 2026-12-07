"""The Search Strip (Done/FSPaneArch005.md, FSPaneArch005.html): the pane's location bar as a query line.

Shift+F7 (Names, fd) and Alt+F7 (Contents, rg) open it in the active pane.
Typing runs the search into a pending view the pane shows; Enter or Down keeps
it as a step (it enters history), Ctrl+Enter keeps it in the other pane, Esc
stops a running search and then returns to where the strip opened.

The line is the query: free text is the pattern, `key:value` tokens set
options. Toggles, pattern mode and case are strip state, kept in
SearchStrip.yaml with the recent queries; a token overrides its toggle.
"""

from array import array
from threading import Lock, Thread

from fman.impl import views
from fman.impl.search_query import CONTENTS, NAMES, TOKENS, keys, parse, quote, set_token
from fman.impl.ui.table import table_icon
from fman.url import as_human_readable
from PyQt5.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, QTimer, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QKeyEvent, QPainter, QPalette, QPen, QPolygonF, \
	QSyntaxHighlighter, QTextCharFormat, QTextCursor, QTextOption, QIcon
from PyQt5.QtWidgets import QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, \
	QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QSizePolicy, QToolButton, QVBoxLayout, QWidget

SETTINGS = 'SearchStrip.yaml'
RECENT = 20
# Names runs as you type; Contents too on items, and on Enter only for a folder.
DELAYS = {NAMES: 150, CONTENTS: 400}
DEFAULTS = {
	NAMES: {'mode': 'glob', 'case': 'smart', 'recursive': True, 'hidden': False, 'ignore': True, 'links': False},
	CONTENTS: {'mode': 'literal', 'case': 'smart', 'recursive': True, 'rows': 'lines'},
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
}
SCOPES = {'folder': 'The folder', 'shown': 'Shown items', 'selected': 'Selected items', 'other': "The other pane's folder"}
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
	`complete`: the rows are all a search result will have (it was not running)."""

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
				self.complete = view.run is None and self.listing is view.listing
			self.root = views.root_of(self.location)
		except (ValueError, FileNotFoundError):
			self.root = None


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

	def set_text(self, text, cursor=None):
		self.setPlainText(text)
		position = len(text) if cursor is None else cursor
		text_cursor = self.textCursor()
		text_cursor.setPosition(min(position, len(text)))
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
		for token in parse(self.text(), self.strip.kind).tokens:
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
		cursor.setPosition(min(position, len(self.text())))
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
		for token in parse(text, self.strip.kind).tokens:
			length = len(token.key) + 1
			self.setFormat(token.start, length, self.key)
			self.setFormat(token.start + length, token.end - token.start - length, self.error if token.error else self.value)


class Completer(QListWidget):
	"""Token names that start with the word at the cursor; Tab or Enter completes."""

	def __init__(self, strip):
		super().__init__(strip.widget)
		self.strip = strip
		self.setObjectName('search-completer')
		self.setFocusPolicy(Qt.NoFocus)
		self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
		self.hide()

	def offer(self, kind, prefix, everything=False):
		self.clear()
		for key in keys(kind):
			if everything or key.startswith(prefix):
				option, kinds, meaning, example = TOKENS[key]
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
	tall as the longest option needs, so moving between fields doesn't resize the sheet."""

	def __init__(self, parent):
		super().__init__(parent)
		self.name, self.label, self.error = None, '', ''
		self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

	def reserve(self, names):
		lines = max(2 + (len(SHEET_HELP[name][2]) + 1) // 2 + len(SHEET_HELP[name][3]) for name in names)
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
		help_line, token, pairs, notes = SHEET_HELP[self.name]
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
		painter.setPen(QColor(SHEET['strong']))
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
		painter.setPen(QPen(QColor(edge), 1))
		painter.setBrush(QColor(SHEET['focus']) if checked else Qt.NoBrush)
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
		self.fields, self.tokens, self.help, self.labels = {}, {}, {}, {}
		self.kind = self.current = None
		strip.widget.installEventFilter(self)
		self.hide()

	def eventFilter(self, watched, event):
		if watched is self.strip.widget and event.type() == QEvent.Resize and self.isVisible():
			self.place()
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
			layout.setColumnStretch(3, 1)
		self.fields, self.tokens, self.help, self.labels = {}, {}, {}, {}
		self.kind = kind = self.strip.kind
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
		if self.current not in self.fields:
			self.current = rows[0][0]
		self.show()
		self.sync()
		self.place()
		if focus:
			self.enter()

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
		"""Esc, Ctrl+Space or Enter returns to the query line; the strip's Alt keys work here
		too. No other key leaves the sheet: F5 in a field must not copy the pane's files."""
		key, modifiers = event.key(), event.modifiers() & ~Qt.KeypadModifier
		if key in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter) or key == Qt.Key_Space and modifiers == Qt.ControlModifier:
			self.hide()
			self.strip.query.setFocus()
		elif modifiers == Qt.AltModifier:
			self.strip._alt(key)
		event.accept()

	def focusNextPrevChild(self, forward):
		"""Tab and Shift+Tab go round the fields: they never leave the sheet."""
		fields = [field for role, field in self.fields.values()]
		focus = QApplication.focusWidget()
		index = next((index for index, field in enumerate(fields) if field is focus or field.isAncestorOf(focus)), -1)
		fields[(index + (1 if forward else -1)) % len(fields)].setFocus(Qt.TabFocusReason if forward else Qt.BacktabFocusReason)
		return True

	def place(self):
		"""Below the strip, across its pane; the shadow takes SHADOW more on each side."""
		strip, widget = self.strip, self.strip.widget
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
		for name in (NAMES, CONTENTS):
			saved = settings.get(name) if isinstance(settings.get(name), dict) else {}
			state = dict(DEFAULTS[name])
			for key, default in DEFAULTS[name].items():
				value = (saved.get('state') or {}).get(key) if isinstance(saved.get('state'), dict) else None
				if type(value) is type(default) and (key not in CHOICES or value in CHOICES[key]):
					state[key] = value
			self.states[name] = state
			recent = saved.get('recent')
			self.recent[name] = [entry for entry in recent if isinstance(entry, str)][:RECENT] if isinstance(recent, list) else []
		self.lines = {NAMES: '', CONTENTS: ''}
		self.home = Home(widget)
		self.edit, self.fixed_input = edit, None
		self.parent_location = self.home.location
		self.parent_origin = (self.home.filter_text, self.home.cursor)
		if edit is not None:
			view = views.REGISTRY.get(edit)
			kind = view.step.kind
			self.states[kind].update(dict(view.step.state))
			self.lines[kind] = view.step.query
			self.fixed_input, self.scope = view.input, view.step.scope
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
		self.kind_button = self._button('', 'Names (Shift+F7) or contents (Alt+F7)')
		self.kind_button.setPopupMode(QToolButton.InstantPopup)
		menu = QMenu(self.kind_button)
		menu.addAction('&Names (fd)    Shift+F7', lambda: self.switch(NAMES))
		menu.addAction('&Contents (rg)    Alt+F7', lambda: self.switch(CONTENTS))
		self.kind_button.setMenu(menu)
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
		if self.kind == CONTENTS and self._narrowed():
			return 'shown'
		return 'folder' if home.root is not None else 'other'

	def _narrowed(self):
		home = self.home
		return home.listing is not None and (views.is_view(home.location) or bool(home.filter_text))

	def scopes(self):
		"""The scopes this mode offers here, with their labels."""
		if self.edit is not None:
			return [(self.scope, SCOPES[self.scope])]
		home, result = self.home, []
		if home.root is not None:
			result.append(('folder', '%s: %s' % (SCOPES['folder'], home.root)))
		if self.kind == CONTENTS and home.root is not None and home.listing is not None:
			if len(home.visible) or self._narrowed():
				result.append(('shown', '%s: %s' % (SCOPES['shown'], format(len(home.visible), ','))))
			if len(home.selected):
				result.append(('selected', '%s: %s' % (SCOPES['selected'], format(len(home.selected), ','))))
		other = self._other_root()
		if other is not None:
			result.append(('other', '%s: %s' % (SCOPES['other'], other)))
		return result

	def _other_pane(self):
		panes = self.pane.window.get_panes() if self.pane is not None and self.pane.window is not None else []
		return next((pane for pane in panes if pane is not self.pane), None)

	def _other_root(self):
		other = self._other_pane()
		if other is None:
			return None
		try:
			return views.root_of(other.get_path())
		except (ValueError, FileNotFoundError):
			return None

	def effective(self, name):
		"""A toggle's or choice's value for this query: its token, else the strip's state."""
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
		position = self.query.textCursor().position()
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
		if self.kind == NAMES or self.scope in ('shown', 'selected'):
			self.timer.start(DELAYS[self.kind])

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
			if self.scope == 'shown':
				cached = views.Input(home.root, None, home.location, home.filter_text, home.hidden_shown, capture=capture)
			else:
				cached = views.Input(home.root, None, home.location, capture=capture)
			self._items[self.scope] = cached
		return cached

	def _finished_home(self):
		"""The strip opened on a running search, which shows some of its rows: searching them
		would look like searching all of them. Its rows once it has finished and the pane
		shows them all."""
		view = views.REGISTRY.get(views.split(self.home.location)[0])
		if view.run is not None or self.pending is None and \
				self.widget._model.sourceModel()._displayed is not view.listing:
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
		# Names runs on tokens alone (ext:cpp) as you type; with neither text nor tokens it lists
		# every file, so only on Enter. Contents always needs text.
		if not query.text and (self.kind == CONTENTS or not (explicit or query.options)):
			self._show_home()
			self._refresh()
			return True
		if views.get_generator(self.kind) is None:
			self._message('This search is not installed.')
			return False
		try:
			input_ = self._input()
		except ValueError as error:
			self._message(str(error))
			return False
		options = self.options(query)
		rows = views.NAMES if self.kind == NAMES else views.FILES if options.get('rows') == 'files' else views.LINES
		step = views.Step(self.kind, self.query.text().strip(), self.scope, tuple(sorted(options.items())),
			tuple(sorted(self.state.items())), rows)
		if self.pending is not None and self.last_run == (step, input_):
			return True
		self.last_run = step, input_
		# A pending view keeps its rows' kind and its root (a row's target is its label joined
		# to the root): a change of either, such as another scope, makes a new view.
		if self.pending is not None and self.pending_rows == rows and \
				views.REGISTRY.get(self.pending).input.root == input_.root:
			views.REGISTRY.start(self.pending, step, input_)
		else:
			previous = self.pending
			self.pending = views.REGISTRY.create(step, input_, self.parent_location, self.parent_origin)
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
		text = self.query.text().strip()
		recent = self.recent[self.kind]
		if text:
			if text in recent:
				recent.remove(text)
			recent.insert(0, text)
			del recent[RECENT:]
		_save({name: {'state': dict(self.states[name]), 'recent': list(self.recent[name])} for name in (NAMES, CONTENTS)})

	# -- Display ------------------------------------------------------------------------------

	def _refresh(self):
		kind = self.kind
		self.kind_button.setText('Names \u25be' if kind == NAMES else 'Contents \u25be')
		home = self.home
		chain = views.is_view(self.parent_location)
		crumbs = views.describe(self.parent_location).split(' \u00b7 ')[0] if chain else (home.root or '')
		# A folder shows in the scope pill; a search result shows the chain that made it.
		self.crumbs.setVisible(chain)
		self.crumbs.setText(self.crumbs.fontMetrics().elidedText(crumbs, Qt.ElideLeft, 180))
		self.crumbs.setToolTip(crumbs)
		mode = self.state['mode']
		self.mode_button.setIcon(self._icon(MODE_ICONS[mode]))
		self.mode_button.setToolTip('%s (Alt+R cycles)' % MODE_NAMES[mode])
		self.case_button.setText(CASE_TEXT[self.effective('case')])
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
		self.query.setPlaceholderText('Name, as the Filter Bar reads it (Enter: every file)' if kind == NAMES else
			'Text to search for' + ('' if self.scope in ('shown', 'selected') else ' (Enter searches)'))
		self.query.viewport().update()
		self.sheet.sync()
		self._update_status()

	def _scope_text(self, labels):
		label = labels.get(self.scope)
		if label is None:
			return 'in nothing'
		value = label.split(': ', 1)[-1]
		if self.scope in ('shown', 'selected'):
			return 'in %s %s items' % (value, self.scope)
		return 'in ' + self.scope_button.fontMetrics().elidedText(value, Qt.ElideLeft, 160)

	def _fill_scopes(self):
		menu = self.scope_button.menu()
		menu.clear()
		for index, (scope, label) in enumerate(self.scopes(), 1):
			action = menu.addAction('&%d  %s' % (index, label), lambda scope=scope: self.set_scope(scope))
			action.setCheckable(True)
			action.setChecked(scope == self.scope)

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
			if key in (Qt.Key_Tab, Qt.Key_Return, Qt.Key_Enter):
				self._complete(completer.chosen())
				return True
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
		if key == Qt.Key_Space and modifiers == Qt.ControlModifier:
			self.toggle_sheet()
			return True
		if key == Qt.Key_F1 and not modifiers:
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
			*self.toggle_buttons.values(), self.rows_button, self.scope_button]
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
		elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space, Qt.Key_F7) or modifiers == Qt.AltModifier:
			self.key_pressed(event)
		elif event.text().isprintable() and event.text():
			self.query.setFocus()
			QApplication.sendEvent(self.query, QKeyEvent(QEvent.KeyPress, key, event.modifiers(), event.text()))
		return True

	def _alt(self, key):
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
		text, position = self.query.text(), self.query.textCursor().position()
		start = position
		while start and not text[start - 1].isspace():
			start -= 1
		return start, text[start:position]

	def _offer_completion(self):
		if not self.isVisible():
			return
		start, word = self._word()
		if word and ':' not in word and not word.startswith('"') and word.isalpha():
			self.completer.offer(self.kind, word)
		else:
			self.completer.hide()

	def _complete(self, key):
		self.completer.hide()
		if key is None:
			return
		start, word = self._word()
		text = self.query.text()
		position = self.query.textCursor().position()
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
