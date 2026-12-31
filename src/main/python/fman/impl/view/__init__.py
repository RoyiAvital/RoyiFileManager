from array import array
from fman.impl.model.listing import ROW_MAP_LIMIT, typed_name_at
from fman.impl.util.qt import Key_Home, Key_End, \
	ShiftModifier, Key_Return, Key_Enter, ToolTipRole, connect_once
from fman.impl.view.drag_and_drop import DragAndDrop
from fman.impl.view.move_without_updating_selection import \
	MoveWithoutUpdatingSelection
from fman.impl.view.resize_cols_to_contents import ResizeColumnsToContents
from fman.impl.view.single_row_mode import SingleRowMode
from PyQt5.QtCore import QEvent, QItemSelection, QItemSelectionModel as QISM, QRect, Qt, \
	pyqtSignal
from PyQt5.QtGui import QPen, QContextMenuEvent, QKeySequence, QDrag
from PyQt5.QtWidgets import QTableView, QLineEdit, QVBoxLayout, QStyle, \
	QStyledItemDelegate, QProxyStyle, QHeaderView, QToolTip, QMenu, QAction

class FileListView(
	SingleRowMode, MoveWithoutUpdatingSelection, DragAndDrop,
	ResizeColumnsToContents
):
	def __init__(self, parent, get_context_menu):
		super().__init__(parent)
		self._get_context_menu = get_context_menu
		self.key_press_event_filter = lambda event: False
		self.setShowGrid(False)
		self.setSortingEnabled(True)
		self.horizontalHeader().setStretchLastSection(True)
		self.horizontalHeader().setHighlightSections(False)
		self.horizontalHeader().setDefaultAlignment(Qt.AlignLeft)
		self.setWordWrap(False)
		self.setTabKeyNavigation(False)
		# Double click should not open editor:
		self.setEditTriggers(self.NoEditTriggers)
		self._init_vertical_header()
		self._delegate = FileListItemDelegate()
		self.add_delegate(self._delegate)
		from fman.impl.view.entry_badge_delegate import EntryBadgeDelegate
		self._entry_badges = self.column_delegate(EntryBadgeDelegate)
		self.setItemDelegateForColumn(0, self._entry_badges)
		from fman.impl.view.match_highlights import MatchHighlights
		self._highlights = self.column_delegate(MatchHighlights)
		self._highlighted_column = None
		self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
		self.setContextMenuPolicy(Qt.DefaultContextMenu)
		self._snapshot_state = None
		self._restored_projection = None
		self._view_generation = 0
		self._pending_cursor = None
		self._delegate.preview_rows = None
	def set_selection_preview(self, rows):
		self._delegate.preview_rows = rows
		self.viewport().update()
	def contextMenuEvent(self, event):
		index = self.indexAt(event.pos())
		updated_selection = False
		if index.isValid():
			file_under_mouse = self.model().url(index)
			if event.reason() == QContextMenuEvent.Mouse:
				# Our context menu implementation simply calls plugin commands.
				# Many commands act on the selected files, or the file under the
				# cursor if no file is selected. This lets the user press Insert
				# to select files and move the cursor down, then perform actions
				# on the selected files above - and not(!) the file under the
				# cursor.
				# Consider what happens in the above scenario when the user
				# launches the context menu on the file under the cursor with
				# the mouse. The expectation would be for this to act on the
				# file under the cursor (because it was just selected with the
				# mouse). But without special treatment of this case, our
				# implementation would call the command on the selected files,
				# as if it had been invoked via the keyboard.
				# To solve this, we reset the selection to the file that was
				# clicked on when the user opens the context menu by mouse. This
				# way, the command sees (and naturally acts on) the correct
				# "selected" file. This behaviour exactly mimics that of Total
				# Commander.
				model = self.selectionModel()
				if not model.isSelected(index):
					model.select(index, QISM.ClearAndSelect | QISM.Rows)
					updated_selection = True
		else:
			file_under_mouse = None
		try:
			menu = Menu(self)
			entries = self._get_context_menu(event, file_under_mouse)
			if not entries:
				return
			for caption, shortcut, callback in entries:
				if caption == '-':
					menu.addSeparator()
				else:
					action = QAction(caption, self)
					# Need `c=callback` to create one lambda per loop:
					action.triggered.connect(lambda _, c=callback: c())
					if shortcut:
						action.setShortcut(QKeySequence(shortcut))
					menu.addAction(action)
			pos = event.globalPos()
			if event.reason() != QContextMenuEvent.Mouse:
				# For some reason, event.globalPos() does not take the header into
				# account when not caused by mouse. Correct for this:
				pos.setY(pos.y() + self.horizontalHeader().height())
			menu.exec(pos)
		finally:
			if updated_selection:
				self.clearSelection()
	def toggle_selection(self, file_url):
		self._change_selection(file_url, QISM.Toggle)
	def select(self, file_urls, ignore_errors=False):
		if isinstance(file_urls, str):
			raise ValueError('It should be select([file]) not select(file).')
		self._change_selections(file_urls, QISM.Select, ignore_errors)
	def _change_selections(self, file_urls, action, ignore_errors):
		# Rows found before a failure (the iteration or a missing URL) still change; then it propagates.
		model, selection = self.model(), QItemSelection()
		urls, rows = [], set()
		try:
			for url in file_urls:
				urls.append(url)
		finally:
			found = model.find_rows(urls)
			try:
				for url in urls:
					row = found.get(url)
					if row is None and not ignore_errors:
						raise ValueError('%r is not in list' % url)
					if row is not None:
						rows.add(row)
			finally:
				first = last = None
				for row in sorted(rows):
					if first is None:
						first = last = row
					elif row == last + 1:
						last = row
					else:
						selection.select(model.index(first, 0), model.index(last, model.columnCount() - 1))
						first = last = row
				if first is not None:
					selection.select(model.index(first, 0), model.index(last, model.columnCount() - 1))
				if selection:
					self.selectionModel().select(selection, action | QISM.Rows)
	def deselect(self, file_urls, ignore_errors=False):
		if isinstance(file_urls, str):
			raise ValueError(
				'It should be deselect([file]) not deselect(file).'
			)
		self._change_selections(file_urls, QISM.Deselect, ignore_errors)
	def _change_selection(self, file_url, action, ignore_errors=False):
		try:
			row = self.model().find(file_url)
		except ValueError:
			if not ignore_errors:
				raise
		else:
			self.selectionModel().select(row, action | QISM.Rows)
	def get_selected_files(self):
		model = self.model()
		selection = self.selectionModel()
		ranges = selection.selection()
		if not ranges:
			return []
		urls_for_rows = getattr(model, 'urls_for_rows', None)
		last_column = model.columnCount() - 1
		if urls_for_rows is not None and all(
			span.left() == 0 and span.right() == last_column for span in ranges
		):
			if len(ranges) == 1:
				rows = range(ranges[0].top(), ranges[0].bottom() + 1)
			else:
				rows = dict.fromkeys(row for span in ranges
					for row in range(span.top(), span.bottom() + 1))
			return urls_for_rows(rows)
		return [model.url(index) for index in selection.selectedRows(column=0)]
	def marked_entries(self, visible):
		"""The entries (`visible[row]`) of the marked rows, in the pane's order. Read as row
		ranges: a mark per row would take seconds on Qt for 200,000 marked rows (Ctrl+A)."""
		selection = self.selectionModel()
		ranges = selection.selection()
		if not ranges:
			return array('I')
		last = self.model().columnCount() - 1
		if all(span.left() == 0 and span.right() == last for span in ranges):
			rows = sorted((span.top(), span.bottom()) for span in ranges)
		else:
			rows = [(row, row) for row in sorted(index.row() for index in selection.selectedRows(0))]
		result, end = array('I'), 0
		for top, bottom in rows:
			top = max(top, end)
			if top <= bottom:
				result.extend(visible[top:bottom + 1])
				end = bottom + 1
		return result
	def get_file_under_cursor(self):
		index = self.currentIndex()
		if index.isValid():
			return self.model().url(index)
	def place_cursor_at(self, file_url):
		try:
			index = self.model().find(file_url)
		except ValueError:
			source = self.model().sourceModel()
			from fman.url import dirname
			if hasattr(source, '_displayed') and dirname(file_url) == source.get_location():
				self._pending_cursor = source, file_url, source._scan_revision + (not source._scanning)
				if not source._scanning:
					source.reload()
				return
			raise
		self._pending_cursor = None
		self.setCurrentIndex(index)
	def edit_name(self, file_url, selection_start=0, selection_end=None):
		def on_editor_shown(editor):
			set_selection(editor, selection_start, selection_end)
		connect_once(self._delegate.editor_shown, on_editor_shown)
		self.edit(self.model().find(file_url))
	def keyPressEvent(self, event):
		if event.key() in (Key_Return, Key_Enter) \
			and self.state() == self.EditingState:
			# When we're editing - ie. renaming a file - and the user presses
			# Enter, we don't want that key stroke to propagate because it's
			# already "handled" by the editor closing. So "ignore" the event:
			return
		if not self.key_press_event_filter(event):
			super().keyPressEvent(event)
	def setModel(self, model):
		old_model = self.model()
		if old_model:
			self._disconnect_signals(old_model)
		super().setModel(model)
		old_header_selection = getattr(self, '_header_selection_model', None)
		header = self.horizontalHeader()
		self._header_selection_model = QISM(model, header)
		header.setSelectionModel(self._header_selection_model)
		if old_header_selection is not None:
			old_header_selection.deleteLater()
		self._connect_signals(model)
	def _connect_signals(self, model):
		model.sort_order_changed.connect(self._on_sort_order_changed)
		model.transaction_ended.connect(self._on_transaction_ended)
		if hasattr(model, 'snapshot_about_to_commit'):
			model.snapshot_about_to_commit.connect(self._capture_snapshot_state)
			model.snapshot_committed.connect(self._restore_snapshot_state)
			model.snapshot_state_provider = self.snapshot_state
	def _disconnect_signals(self, model):
		model.sort_order_changed.disconnect(self._on_sort_order_changed)
		model.transaction_ended.disconnect(self._on_transaction_ended)
		if hasattr(model, 'snapshot_about_to_commit'):
			model.snapshot_about_to_commit.disconnect(self._capture_snapshot_state)
			model.snapshot_committed.disconnect(self._restore_snapshot_state)
			model.snapshot_state_provider = None
	def _capture_snapshot_state(self):
		self._snapshot_state = self.snapshot_state()
	def snapshot_state(self):
		# Also the model's state provider: the entries this state names are
		# the ones _restore_snapshot_state will look up after the commit.
		source = self.model().sourceModel()
		current = self.currentIndex().row()
		entry = source._visible[current] if 0 <= current < len(source._visible) else None
		selected = set()
		for selection in self.selectionModel().selection():
			selected.update(source._visible[selection.top():selection.bottom() + 1])
		return source._displayed, entry, current, selected, self.verticalScrollBar().value()
	def _restore_snapshot_state(self, projection):
		if self._snapshot_state is None:
			return
		_previous, entry, old_row, selected, scroll = self._snapshot_state
		self._snapshot_state = None
		if projection is self._restored_projection:
			# Unchanged refresh (R03): the rows the view shows are this very
			# projection, so marks, cursor and scroll are already in place.
			self._resolve_pending_cursor(projection)
			return
		self._restored_projection = projection
		same = projection.remap is None
		if not projection.complete and len(selected) > ROW_MAP_LIMIT:
			projection.complete_rows()
		def row_of(entry):
			return projection.row_of(entry if same else projection.remap.get(entry))
		rows = sorted(row for entry in selected if (row := row_of(entry)) is not None)
		selection = QItemSelection()
		start = end = None
		for row in rows:
			if end is not None and row != end + 1:
				selection.select(self.model().index(start, 0), self.model().index(end, self.model().columnCount() - 1))
				start = None
			if start is None:
				start = row
			end = row
		if start is not None:
			selection.select(self.model().index(start, 0), self.model().index(end, self.model().columnCount() - 1))
		self.selectionModel().select(selection, QISM.ClearAndSelect)
		row = row_of(entry) if entry is not None else None
		if projection.preferred is not None and (row is None or not
			typed_name_at(projection.listing, projection.visible[row]).lower().startswith(projection.prefix)):
			row = projection.row_of(projection.preferred)
		if row is None and self.model().rowCount():
			row = min(max(old_row, 0), self.model().rowCount() - 1)
		if row is not None:
			self.setCurrentIndex(self.model().index(row, 0))
		self.verticalScrollBar().setValue(scroll)
		self._resolve_pending_cursor(projection)
	def _resolve_pending_cursor(self, projection):
		if self._pending_cursor:
			source, url, scan_revision = self._pending_cursor
			if source is self.model().sourceModel():
				try:
					index = self.model().find(url)
				except ValueError:
					if source._scan_revision >= scan_revision and not source._scanning and not source._dirty \
						and projection.listing is source._listing:
						self._pending_cursor = None
				else:
					self._pending_cursor = None
					self.setCurrentIndex(index)
			else:
				self._pending_cursor = None
	def _on_sort_order_changed(self, column, order):
		self.sortByColumn(column, order)
	def _on_transaction_ended(self):
		if self.model().rowCount() > 0:
			current = self.currentIndex()
			if not current.isValid():
				# This can for instance occur when the file list was previously
				# empty and a filter was removed so now there are files. Ensure
				# we have a valid cursor in this case:
				self.move_cursor_home()
			else:
				# Need to execute the layout or else _is_row_visible(...)
				# sometimes gives the wrong result. Also, without re-layouting,
				# scrollTo(...) has no effect when there are now more rows than
				# before so that `current` has been scrolled out of view.
				self.executeDelayedItemsLayout()
				if not self._is_row_visible(current.row()):
					self.scrollTo(current, self.PositionAtTop)
	def _is_row_visible(self, i):
		visible = self.get_visible_row_range()
		return visible.start <= i < visible.stop
	def _on_model_reset(self):
		self._view_generation += 1
		self._dragged_index = None
		if self.state() == self.DraggingState:
			QDrag.cancel()
		self._place_highlights()
		super()._on_model_reset()
	def _place_highlights(self):
		# Match highlights paint the Text column of line results only (Done/GeneratedViews001.md).
		from fman.impl.views import TEXT_COLUMN
		source = getattr(self.model(), 'sourceModel', lambda: None)()
		column = None
		if getattr(source, '_groups_lines', False):
			names = [column.get_qualified_name() for column in source.get_columns()]
			column = names.index(TEXT_COLUMN) if TEXT_COLUMN in names else None
		if column != self._highlighted_column:
			if self._highlighted_column is not None:
				self.setItemDelegateForColumn(
					self._highlighted_column,
					self._entry_badges if self._highlighted_column == 0 else None
				)
			if column is not None:
				self.setItemDelegateForColumn(column, self._highlights)
			self._highlighted_column = column
	def _init_vertical_header(self):
		# The vertical header is what would in Excel be displayed as the row
		# numbers 0, 1, ... to the left of the table. Qt displays it by default.
		vertical_header = self.verticalHeader()
		vertical_header.hide()
		# Don't let the vertical header determine the row height:
		vertical_header.setStyleSheet("QHeaderView::section { padding: 0px; }")
		vertical_header.setMinimumSectionSize(0)
		vertical_header.setSectionResizeMode(QHeaderView.Fixed)

class Menu(QMenu):
	def resizeEvent(self, e):
		super().resizeEvent(e)

def set_selection(qlineedit, selection_start, selection_end=None):
	"""
	Set the selection and/or cursor on the given QLineEdit. The indices
	`selection_start` and `selection_end` identify the respective "gap" between
	characters, where the cursor can be placed. If you want to only set the
	cursor position without selecting anything, use
	selection_start = selection_end. The default of selection_end=None indicates
	that everything from selection_start until the end of the text is to be
	selected.
	"""
	text_len = len(qlineedit.text())
	if selection_end is None:
		selection_end = text_len
	cursor_pos = selection_start
	if selection_start == selection_end:
		qlineedit.setCursorPosition(cursor_pos)
	else:
		selection_len = selection_end - selection_start
		qlineedit.setSelection(cursor_pos, selection_len)

class FileListItemDelegate(QStyledItemDelegate):

	editor_shown = pyqtSignal(QLineEdit)
	preview_rows = None

	def eventFilter(self, editor, event):
		if not editor:
			# Are required to return True iff "editor is a valid QWidget and the
			# given event is handled". No editor means not valid:
			return False
		if event.type() == QEvent.Show:
			self.editor_shown.emit(editor)
		elif event.type() == QEvent.KeyPress:
			# On Mac, the default implementation of Qt jumps to the first/last
			# list item when the user presses Home/End while editing a file. We
			# want to jump to the start/end of the text in the editor instead:
			key = event.key()
			if key in (Key_Home, Key_End):
				update_cursor = editor.home if key == Key_Home else editor.end
				update_cursor(bool(event.modifiers() & ShiftModifier))
				return True
		return False
	def adapt_style_option(self, option, index):
		if self.preview_rows is not None:
			if index.row() in self.preview_rows:
				option.state |= QStyle.State_Selected
			else:
				option.state &= ~QStyle.State_Selected
		# We want to be able to style the first and last columns with QSS.
		# However, unlike QTreeView::item, QTableView::item has no :first or
		# :last selectors. We work around this by setting the fake
		# :has-children and :open selectors:
		if index.column() == 0:
			option.state |= QStyle.State_Children
		if index.column() == index.model().columnCount() - 1:
			option.state |= QStyle.State_Open
	def helpEvent(self, event, view, option, index):
		if not event or not view:
			# Mimic super implementation.
			return False
		if event.type() == QEvent.ToolTip:
			from fman.impl.model.entry_badges import BADGE_SLOT, ENTRY_BADGE_ROLE
			text_width = self.sizeHint(view.viewOptions(), index).width()
			column_width = view.columnWidth(index.column())
			if index.column() == 0 and index.data(ENTRY_BADGE_ROLE):
				column_width -= BADGE_SLOT
			if text_width > column_width:
				# Show the tooltip.
				tooltip_text = index.data(ToolTipRole)
			else:
				# Hide the tooltip.
				tooltip_text = ''
			QToolTip.showText(event.globalPos(), tooltip_text, view)
			return True
		return super().helpEvent(event, view, option, index)
	def createEditor(self, parent, option, index):
		result = super().createEditor(parent, option, index)
		result.setObjectName('editor')
		return result

class Layout(QVBoxLayout):
	def __init__(self, path_view, file_view):
		super().__init__()
		self.addWidget(path_view)
		self.addWidget(file_view)
		self.setContentsMargins(0, 0, 0, 0)
		self.setSpacing(0)

class ProxyStyle(QProxyStyle):
	def drawPrimitive(self, element, option, painter, widget):
		if element == QStyle.PE_FrameFocusRect:
			# Prevent the ugly dotted border around focused elements on Windows:
			return
		if element == QStyle.PE_IndicatorItemViewItemDrop:
			# This element draws the drop indicator during drag and drop
			# operations, ie. the rectangle around the drop target. In the case
			# of a tree view for instance, the drop target could be the tree
			# item that is under the mouse cursor while dragging.
			rect = option.rect
			pen_width = 2
			if not rect.height():
				# This happens in two cases:
				#  1) Qt allows dropping items "between" rows. The drop
				#     indicator in this case is a horizontal line between the
				#     two rows, indicated by a rect of height 0.
				#     (DropIndicatorPosition "AboveItem" and "BelowItem")
				#  2) When the mouse cursor isn't over any item
				#     (DropIndicatorPosition "OnViewport")
				# In both cases, we want to draw a rectangle around the entire
				# viewport:
				margin = pen_width // 2
				width = widget.width() - margin * 2
				height = widget.height() - margin * 2
				if isinstance(widget, QTableView):
					# Painting on a QTableView actually starts painting below
					# the header - at the ` in the below picture:
					#          ___________
					#         |___________|
					#         |`          |
					#         |           |
					#         |___________|
					#
					# The .height() however includes the header's height. This
					# means that the rectangle (w, h) starting at ` would extend
					# too far to the bottom. Correct for this:
					height -= widget.horizontalHeader().height()
				rect = QRect(margin, margin, width, height)
			painter.save()
			pen = QPen(option.palette.light().color())
			pen.setWidth(pen_width)
			painter.setPen(pen)
			painter.drawRect(rect)
			painter.restore()
			return
		super().drawPrimitive(element, option, painter, widget)
	def styleHint(self, hint, *args):
		if hint == self.SH_ProgressDialog_TextLabelAlignment:
			return Qt.AlignLeft | Qt.AlignVCenter
		return super().styleHint(hint, *args)