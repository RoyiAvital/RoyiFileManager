"""The matches in a search result's Text column (Done/FSPaneArch005.md).

The cell is drawn as any other; translucent marks then cover the match spans
the row carries (offsets in its snippet, as rg reported them). The view sets this
delegate on the Text column of line results only, so other cells and panes never
call into Python to paint (Done/GeneratedViews001.md).
"""

from fman.impl.view.multiple_delegates import CompositeItemDelegate
from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QStyle, QStyleOptionViewItem

MARK = QColor(230, 219, 116, 90)


class MatchHighlights(CompositeItemDelegate):
	def paint(self, painter, option, index):
		super().paint(painter, option, index)
		source_model = getattr(index.model(), 'sourceModel', None)
		source = source_model() if source_model is not None else None
		listing, visible = getattr(source, '_displayed', None), getattr(source, '_visible', ())
		if listing is None or not 0 <= index.row() < len(visible):
			return
		spans = _spans(listing.column_at('spans', visible[index.row()]))
		if not spans:
			return
		option = QStyleOptionViewItem(option)
		self.initStyleOption(option, index)
		style = option.widget.style() if option.widget is not None else None
		if style is None:
			return
		rect = style.subElementRect(QStyle.SE_ItemViewItemText, option, option.widget)
		margin = style.pixelMetric(QStyle.PM_FocusFrameHMargin, None, option.widget) + 1
		metrics = option.fontMetrics
		text = option.text
		width = rect.width() - 2 * margin
		shown = len(metrics.elidedText(text, Qt.ElideRight, width))
		left = rect.left() + margin
		painter.save()
		painter.setClipRect(option.rect)
		painter.setPen(QColor(0, 0, 0, 0))
		painter.setBrush(MARK)
		for start, end in spans:
			end = min(end, shown)
			if start >= end:
				continue
			x = left + metrics.horizontalAdvance(text[:start])
			span = metrics.horizontalAdvance(text[start:end])
			painter.drawRoundedRect(QRectF(x - 1, rect.top() + 2, span + 2, rect.height() - 4), 2, 2)
		painter.restore()


def _spans(value):
	result = []
	for part in (value or '').split(';'):
		start, separator, end = part.partition('-')
		if separator and start.isdigit() and end.isdigit():
			result.append((int(start), int(end)))
	return result
