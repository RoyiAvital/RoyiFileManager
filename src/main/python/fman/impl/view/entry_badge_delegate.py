"""Column-0 item delegate painting VS Code-style trailing entry badges.

Set only on column 0 of FileListView so other columns stay in C++. Ordinary
rows take the fast path straight to QStyledItemDelegate.paint; badged rows
reserve a narrow trailing strip so long filenames elide cleanly before the
indicator without changing display text, filtering, sorting or inline rename.
"""

from time import monotonic

from PyQt5.QtCore import QRect, Qt
from PyQt5.QtGui import QColor, QIcon, QImage, QPainter, QPalette
from PyQt5.QtWidgets import QApplication, QStyle, QStyleOptionViewItem

from fman.impl.model.entry_badges import (
	BADGE_SLOT, ENTRY_BADGE_ROLE, distinct_entry_badges_enabled, paint_cell_badge
)
from fman.impl.view.multiple_delegates import CompositeItemDelegate


class EntryBadgeDelegate(CompositeItemDelegate):
	def __init__(self, parent=None):
		super().__init__(parent)
		self._distinct_cache = (0.0, True)
		self._color_cache = {}

	def _distinct(self):
		now = monotonic()
		expires, value = self._distinct_cache
		if now >= expires:
			value = distinct_entry_badges_enabled()
			self._distinct_cache = (now + 0.5, value)
		return value

	def _text_color(self, option, selected):
		app = QApplication.instance()
		app_ss = app.styleSheet() if app is not None else ''
		widget = option.widget
		widget_ss = widget.styleSheet() if widget is not None else ''
		key = (id(widget), app_ss, widget_ss, selected)
		color = self._color_cache.get(key)
		if color is not None:
			return color
		fallback = option.palette.color(QPalette.HighlightedText if selected else QPalette.Text)
		style = widget.style() if widget is not None else None
		if style is not None and (app_ss or widget_ss):
			probed = _probe_qss_text_color(style, widget, option)
			if probed is not None:
				fallback = probed
		if len(self._color_cache) > 16:
			self._color_cache.clear()
		self._color_cache[key] = fallback
		return fallback

	def sizeHint(self, option, index):
		hint = super().sizeHint(option, index)
		if index.isValid() and index.column() == 0 and index.data(ENTRY_BADGE_ROLE):
			hint.setWidth(hint.width() + BADGE_SLOT)
		return hint

	def paint(self, painter, option, index):
		badge = index.data(ENTRY_BADGE_ROLE) if index.isValid() and index.column() == 0 else ''
		if not badge or option.rect.width() <= BADGE_SLOT + 24:
			super().paint(painter, option, index)
			return
		left_rect = option.rect.adjusted(0, 0, -BADGE_SLOT, 0)
		right_rect = QRect(left_rect.right() + 1, option.rect.top(), BADGE_SLOT - 4, option.rect.height())

		bg_option = QStyleOptionViewItem(option)
		self.initStyleOption(bg_option, index)
		style = bg_option.widget.style() if bg_option.widget is not None else None
		if style is not None:
			bg_option.text = ''
			bg_option.icon = QIcon()
			bg_option.features &= ~(QStyleOptionViewItem.HasDisplay | QStyleOptionViewItem.HasDecoration)
			style.drawControl(QStyle.CE_ItemViewItem, bg_option, painter, bg_option.widget)

		left_option = QStyleOptionViewItem(option)
		left_option.rect = left_rect
		super().paint(painter, left_option, index)

		selected = bool(bg_option.state & QStyle.State_Selected)
		color = self._text_color(bg_option, selected)
		paint_cell_badge(
			painter,
			right_rect,
			badge,
			distinct=self._distinct(),
			selected=selected,
			color=color
		)


def _probe_qss_text_color(style, widget, option):
	"""Sample the foreground color Qt's QSS engine actually paints for this item state."""
	rect = QRect(0, 0, 24, 18)
	base = QStyleOptionViewItem(option)
	base.rect = rect
	base.icon = QIcon()
	base.features = QStyleOptionViewItem.HasDisplay
	bg_img = QImage(rect.size(), QImage.Format_ARGB32)
	bg_img.fill(Qt.transparent)
	fg_img = QImage(rect.size(), QImage.Format_ARGB32)
	fg_img.fill(Qt.transparent)

	base.text = ''
	p = QPainter(bg_img)
	try:
		style.drawControl(QStyle.CE_ItemViewItem, base, p, widget)
	finally:
		p.end()

	base.text = '\u2588'
	p = QPainter(fg_img)
	try:
		style.drawControl(QStyle.CE_ItemViewItem, base, p, widget)
	finally:
		p.end()

	best = None
	best_dist = 0
	for y in range(2, rect.height() - 2):
		for x in range(2, rect.width() - 2):
			c_fg = fg_img.pixelColor(x, y)
			c_bg = bg_img.pixelColor(x, y)
			if c_fg.alpha() < 200 or c_fg == c_bg:
				continue
			dist = abs(c_fg.red() - c_bg.red()) + abs(c_fg.green() - c_bg.green()) + abs(c_fg.blue() - c_bg.blue())
			if dist > best_dist:
				best_dist = dist
				best = QColor(c_fg.red(), c_fg.green(), c_fg.blue())
	return best
