from fman import OK
from array import array
from fman.impl.filter_pattern import compile_filter, MAX_FILTER_LENGTH, selection_pattern, selection_preview
from fman.impl.model import SortedFileSystemModel
from fman.impl.model.entry_badges import (
	CLOUD_ATTRIBUTES, FILE_ATTRIBUTE_REPARSE_POINT, read_link_target, row_path
)
from fman.impl.model.listing import LatestJobs
from fman.impl.product import APP_NAME
from fman.impl.quicksearch import Quicksearch
from fman.impl.status_bar import ACTIVE_PANE, DISABLED, \
	PaneStatusSnapshot, PaneStatusWidget, StatusCalculationService, \
	set_size_divisor
from fman.impl.util.qt import Key_Escape, NoFocus, Key_Backspace
from fman.impl.util.qt.thread import run_in_main_thread
from fman.impl.view.location_bar import LocationBar
from fman.impl.view import FileListView, Layout, set_selection
from fman.url import as_human_readable, dirname
from PyQt5.QtCore import pyqtSignal, QTimer, Qt, QEvent, QSize
from PyQt5.QtWidgets import QWidget, QMainWindow, QSplitter, QStatusBar, \
	QMessageBox, QInputDialog, QLineEdit, QFileDialog, QLabel, QDialog, \
	QHBoxLayout, QPushButton, QVBoxLayout, QSplitterHandle, QApplication, \
	QFrame, QSizePolicy, QProgressDialog, QProgressBar
from PyQt5 import sip

# A search result's lines: the Name column's share of the pane's width when it loads.
LINES_NAME_SHARE = 0.3
FOLDERS_NAME_SHARE = 0.3

class Application(QApplication):
	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self._main_window = None
		self.applicationStateChanged.connect(self._on_state_changed)
	def set_main_window(self, main_window):
		self._main_window = main_window
		# Ensure all other windows are closed as well when the main window
		# is closed. (This in particular closes windows opened by plugins.)
		main_window.closed.connect(self.quit)
	@run_in_main_thread
	def exit(self, returnCode=0):
		if self._main_window is not None:
			self._main_window.close()
		super().exit(returnCode)
	@run_in_main_thread
	def set_style_sheet(self, stylesheet):
		self.setStyleSheet(stylesheet)
	def _on_state_changed(self, new_state):
		if new_state == Qt.ApplicationActive:
			for pane in self._main_window.get_panes():
				pane.reload()

class DirectoryPaneWidget(QWidget):

	location_changed = pyqtSignal(QWidget)
	location_bar_clicked = pyqtSignal(QWidget)
	status_changed = pyqtSignal()
	cursor_changed = pyqtSignal()
	filter_changed = pyqtSignal(str, int, int)
	filter_cleared = pyqtSignal()
	# Host-private: the pane committed a listing (Directory Size reads a finished result's).
	rows_loaded = pyqtSignal()

	def __init__(self, fs, null_location, parent, controller):
		super().__init__(parent)
		self._location_bar = LocationBar(self)
		self._model = SortedFileSystemModel(self, fs, null_location)
		self.destroyed.connect(self._model.shutdown)
		self._model.file_renamed.connect(self._on_file_renamed)
		self._model.files_dropped.connect(self._on_files_dropped)
		self._file_view = FileListView(
			self, lambda *args: controller.on_context_menu(self, *args)
		)
		self._file_view.setModel(self._model)
		self._file_view.selectionModel().currentRowChanged.connect(self._on_cursor_changed)
		self._file_view.doubleClicked.connect(self._on_doubleclicked)
		self._file_view.key_press_event_filter = self._on_key_pressed
		self.setLayout(Layout(self._location_bar, self._file_view))
		self._location_bar.setFocusProxy(self._file_view)
		self.setFocusProxy(self._file_view)
		self._controller = controller
		self._model.location_changed.connect(self._on_location_changed)
		self._model.location_loaded.connect(self._on_location_loaded)
		# A view's status (running, stopped, ...) changes with its publications.
		self._model.all_rows_loaded.connect(self._on_rows_loaded)
		self._model.all_rows_loaded.connect(self._on_cursor_changed)
		self._location_bar.clicked.connect(
			lambda: self.location_bar_clicked.emit(self)
		)
		self._filter_bar = FilterBar(self, self._model, self._file_view)
		self._filter_bar.filter_changed.connect(self.filter_changed)
		self._filter_bar.filter_cleared.connect(self.filter_cleared)
		self._hidden_files_shown = False
		self._status_tracking = False
		self._column_widths_by_name = {}
		self._search_strip = None
		self._restored_history = None
		self._history_provider = None
		self._history_restore = None
	def set_restored_history(self, urls):
		cleaned = list(urls) if isinstance(urls, list) else None
		if cleaned is None:
			return
		if self._history_restore is not None:
			self._history_restore(cleaned)
		else:
			self._restored_history = cleaned
	def set_session_history_hooks(self, provider, restore):
		self._history_provider = provider
		self._history_restore = restore
		if self._restored_history is not None:
			pending, self._restored_history = self._restored_history, None
			restore(pending)
	def get_session_history(self):
		if self._history_provider is not None:
			return self._history_provider()
		return list(self._restored_history) if self._restored_history else []
	def _on_cursor_changed(self, *_):
		self.cursor_changed.emit()
	def get_cursor_reparse_path(self):
		"""Native path of the current row when it is a non-cloud reparse point, else None (zero I/O)."""
		index = self._file_view.currentIndex()
		if not index.isValid():
			return None
		source = self._model.sourceModel()
		listing = getattr(source, '_displayed', None)
		visible = getattr(source, '_visible', None)
		if listing is None or visible is None or not 0 <= index.row() < len(visible):
			return None
		entry = visible[index.row()]
		attributes = listing.attributes_at(entry)
		if not (attributes & FILE_ATTRIBUTE_REPARSE_POINT) or (attributes & CLOUD_ATTRIBUTES):
			return None
		return row_path(listing, entry)
	def resizeEvent(self, e):
		super().resizeEvent(e)
		self._filter_bar.reposition()
	@run_in_main_thread
	def move_cursor_up(self, toggle_selection=False):
		if toggle_selection:
			self.cancel_pattern_selection()
		self._file_view.move_cursor_up(toggle_selection)
	@run_in_main_thread
	def move_cursor_down(self, toggle_selection=False):
		if toggle_selection:
			self.cancel_pattern_selection()
		self._file_view.move_cursor_down(toggle_selection)
	@run_in_main_thread
	def move_cursor_home(self, toggle_selection=False):
		if toggle_selection:
			self.cancel_pattern_selection()
		self._file_view.move_cursor_home(toggle_selection)
	@run_in_main_thread
	def move_cursor_end(self, toggle_selection=False):
		if toggle_selection:
			self.cancel_pattern_selection()
		self._file_view.move_cursor_end(toggle_selection)
	@run_in_main_thread
	def move_cursor_page_up(self, toggle_selection=False):
		if toggle_selection:
			self.cancel_pattern_selection()
		self._file_view.move_cursor_page_up(toggle_selection)
	@run_in_main_thread
	def move_cursor_page_down(self, toggle_selection=False):
		if toggle_selection:
			self.cancel_pattern_selection()
		self._file_view.move_cursor_page_down(toggle_selection)
	@run_in_main_thread
	def focus(self):
		self.setFocus()
	@run_in_main_thread
	def select_all(self):
		self.cancel_pattern_selection()
		self._file_view.selectAll()
	@run_in_main_thread
	def clear_selection(self):
		self.cancel_pattern_selection()
		self._file_view.clearSelection()
	@run_in_main_thread
	def toggle_selection(self, file_url):
		self.cancel_pattern_selection()
		self._file_view.toggle_selection(file_url)
	@run_in_main_thread
	def select(self, file_urls, ignore_errors=False):
		self.cancel_pattern_selection()
		self._file_view.select(file_urls, ignore_errors)
	@run_in_main_thread
	def deselect(self, file_urls, ignore_errors=False):
		self.cancel_pattern_selection()
		self._file_view.deselect(file_urls, ignore_errors)
	@run_in_main_thread
	def get_selected_files(self):
		return self._file_view.get_selected_files()
	@run_in_main_thread
	def get_file_under_cursor(self):
		return self._file_view.get_file_under_cursor()
	@run_in_main_thread
	def get_location(self):
		return self._model.get_location()
	@run_in_main_thread
	def get_target_location(self):
		return self._model.get_target_location()
	def navigation_stamp(self):
		"""The count of navigations no ordered key began (fman.impl.navigation.ordered)."""
		return self._model.outside_navigations
	@run_in_main_thread
	def get_listing(self):
		return getattr(self._model.sourceModel(), '_displayed', None)
	@run_in_main_thread
	def get_chosen_rows(self):
		"""(marked row URLs, the cursor's URL, the listing shown), from one read."""
		return self._file_view.get_selected_files(), self._file_view.get_file_under_cursor(), self.get_listing()
	@run_in_main_thread
	def get_location_info(self):
		from fman.impl.location_info import location_info
		return location_info(self._model.get_location(), self.get_listing())
	@run_in_main_thread
	def begin_pattern_selection(self, selecting=True):
		return self._filter_bar.begin_selection(selecting)
	@run_in_main_thread
	def cancel_pattern_selection(self):
		self._filter_bar.finish_selection()
	def set_location(
		self, url, sort_column='', ascending=True, callback=None, onerror=None
	):
		self._model.set_location(url, sort_column, ascending, callback, onerror)
	def reload(self, on_done=None):
		if on_done is None:
			self._model.reload()
		else:
			self._reload_with_callback(on_done)
	@run_in_main_thread
	def _reload_with_callback(self, on_done):
		source = self._model.sourceModel()
		if self._model._closed or source._shutdown:
			return
		revision = source._scan_revision
		active = True
		def cancel(*_):
			nonlocal active
			if not active:
				return
			active = False
			for signal, callback in connections:
				try:
					signal.disconnect(callback)
				except (TypeError, RuntimeError):
					pass
		def completed():
			if source._shutdown or self._model.sourceModel() is not source:
				cancel()
			elif (source._successful_scan_revision == source._scan_revision > revision and
					not source._scanning and not source._dirty and source._displayed is source._listing and
					source._committed_revision == source._revision):
				cancel()
				on_done()
		connections = ((source.all_rows_loaded, completed),
			(self._model.location_changed, cancel), (self.destroyed, cancel), (source.destroyed, cancel))
		window = QWidget.window(self)
		if isinstance(window, MainWindow):
			connections += ((window.closed, cancel),)
		for signal, callback in connections:
			signal.connect(callback)
		self._model.reload()
	@run_in_main_thread
	def place_cursor_at(self, file_url):
		self._file_view.place_cursor_at(file_url)
	@run_in_main_thread
	def edit_name(self, file_url, selection_start=0, selection_end=None):
		self._file_view.edit_name(file_url, selection_start, selection_end)
	@run_in_main_thread
	def add_filter(self, filter_):
		self.cancel_pattern_selection()
		self._model.add_filter(filter_)
	@run_in_main_thread
	def remove_filter(self, filter_):
		self.cancel_pattern_selection()
		self._model.remove_filter(filter_)
	@run_in_main_thread
	def is_filtering(self):
		return self._filter_bar.is_active()
	@run_in_main_thread
	def get_filter_text(self):
		return self._filter_bar.text()
	@run_in_main_thread
	def set_filter_text(self, text):
		self._filter_bar.set_text(text)
	@run_in_main_thread
	def open_search_strip(self, kind, pane, edit=None):
		"""Show the Search Strip in place of the location bar (Done/FSPaneArch005.md); `edit`
		is a view whose step it edits. An open strip switches to `kind`."""
		from fman.impl.view.search_strip import SearchStrip
		strip = self._search_strip
		if strip is None:
			strip = self._search_strip = SearchStrip(self, pane, kind, edit)
			self.layout().replaceWidget(self._location_bar, strip)
			self._location_bar.hide()
			strip.show()
		else:
			strip.switch(kind)
		strip.query.setFocus()
		return strip
	@run_in_main_thread
	def close_search_strip(self, strip):
		if strip is not self._search_strip:
			return
		self._search_strip = None
		self.layout().replaceWidget(strip, self._location_bar)
		self._location_bar.show()
		strip.hide()
		for widget in (strip.completer, strip.sheet, strip):
			widget.deleteLater()
		self._refresh_location_bar()
		self._file_view.setFocus()
	def get_search_strip(self):
		return self._search_strip
	@run_in_main_thread
	def publish_filter_count(self):
		self._filter_bar.publish_count()
	def set_hidden_files_shown(self, value):
		self._hidden_files_shown = value
		self.status_changed.emit()
	def get_status_snapshot(self):
		from fman.impl.status_bar import ViewStatus, free_space_path
		from fman.impl import views
		location = self._model.get_location()
		if views.is_view(location):
			# A search result: totals from its table, in place of a query per file.
			try:
				view = views.REGISTRY.get(views.split(location)[0])
			except FileNotFoundError:
				view = None
			if view is not None:
				source = self._model.sourceModel()
				listing = source._displayed
				visible = array('I', source._visible) if listing is not None else array('I')
				return PaneStatusSnapshot(location, (), True, self._hidden_files_shown, view.input.root,
					ViewStatus(views.status_title(view), view.step.rows == views.LINES, listing, visible,
						self._file_view.marked_entries(visible)))
		selected_urls = set(self.get_selected_files())
		entries = self._model.get_status_entries(selected_urls)
		location = self._model.get_location()
		return PaneStatusSnapshot(
			location, entries, True, self._hidden_files_shown, free_space_path(location, self.get_listing())
		)
	def enable_status_tracking(self):
		if self._status_tracking:
			return
		self._status_tracking = True
		self._file_view.selectionModel().selectionChanged.connect(
			self._on_status_changed
		)
		self._model.transaction_ended.connect(self._on_status_changed)
		self._model.all_rows_loaded.connect(self._on_status_changed)
	def disable_status_tracking(self):
		if not self._status_tracking:
			return
		self._status_tracking = False
		self._file_view.selectionModel().selectionChanged.disconnect(
			self._on_status_changed
		)
		self._model.transaction_ended.disconnect(self._on_status_changed)
		self._model.all_rows_loaded.disconnect(self._on_status_changed)
	def _on_status_changed(self, *_):
		self.status_changed.emit()
	@property
	def window(self):
		return self.parentWidget().parentWidget()
	def get_columns(self):
		return [
			column.get_qualified_name() for column in self._model.get_columns()
		]
	@run_in_main_thread
	def set_sort_column(self, column, ascending=True):
		self.cancel_pattern_selection()
		column_index = self.get_columns().index(column)
		order = Qt.AscendingOrder if ascending else Qt.DescendingOrder
		self._file_view.sortByColumn(column_index, order)
	@run_in_main_thread
	def get_sort_column(self):
		header = self._file_view.horizontalHeader()
		column_index = header.sortIndicatorSection()
		column = self.get_columns()[column_index]
		ascending = header.sortIndicatorOrder() == Qt.AscendingOrder
		return column, ascending
	@run_in_main_thread
	def get_column_widths(self):
		return [self._file_view.columnWidth(index) for index in range(self._model.columnCount() - 1)]
	@run_in_main_thread
	def get_column_widths_by_name(self):
		from fman.impl.views import is_view
		# A search result's widths stay its own: folders keep the ones they remembered.
		if not is_view(self._model.get_location()):
			self._column_widths_by_name.update(zip(self.get_columns(), self.get_column_widths()))
		return dict(self._column_widths_by_name)
	@run_in_main_thread
	def get_default_column_widths(self):
		widths = self.get_column_widths_by_name()
		return [widths.get(column.get_qualified_name(), self._file_view.columnWidth(index))
			for index, column in enumerate(self._model._default_columns[:-1])]
	@run_in_main_thread
	def restore_column_widths(self, by_name, legacy=None):
		if isinstance(by_name, dict):
			widths = by_name
		else:
			names = [column.get_qualified_name() for column in self._model._default_columns]
			widths = dict(zip(names, legacy or ()))
		self._column_widths_by_name.update({name: width for name, width in widths.items()
			if isinstance(name, str) and type(width) is int and width > 0})
		self._apply_column_widths()
	def _apply_column_widths(self):
		for index, name in enumerate(self.get_columns()[:-1]):
			if name in self._column_widths_by_name:
				self._file_view.setColumnWidth(index, self._column_widths_by_name[name])
	@run_in_main_thread
	def set_extra_columns(self, owner, columns_by_scheme):
		self.get_column_widths_by_name()
		cursor = self.get_file_under_cursor()
		selected = self.get_selected_files()
		sort_column, ascending = self.get_sort_column()
		new_model = None
		@run_in_main_thread
		def restore():
			if sip.isdeleted(self) or sip.isdeleted(self._model) or self._model.sourceModel() is not new_model:
				return
			self._size_columns()
			self.select(selected, ignore_errors=True)
			if cursor:
				try:
					self.place_cursor_at(cursor)
				except ValueError:
					pass
		self._model.set_extra_columns(owner, columns_by_scheme, sort_column, ascending, restore)
		new_model = self._model.sourceModel()
	@run_in_main_thread
	def refresh_files(self, urls):
		location = self.get_location()
		self._model.refresh_files(tuple(url for url in urls if dirname(url) == location))
	def _on_doubleclicked(self, index):
		self.cancel_pattern_selection()
		self._controller.on_doubleclicked(self, self._model.url(index))
	def _on_key_pressed(self, event):
		if self._filter_bar._selection_session is not None:
			if self._filter_bar.selection_keypress(event):
				return True
		keypad_text = bool(event.modifiers() & Qt.KeypadModifier and event.text() and event.text().isprintable() and
			not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
		if self._filter_bar.isVisible() and (event.key() == Key_Backspace or keypad_text):
			self._filter_bar.handle_keypress(event)
			return True
		if self._controller.handle_shortcut(self, event):
			return True
		if self._filter_bar.handle_keypress(event):
			return True
		if self._controller.handle_nonexistent_shortcut(self, event):
			return True
		event.ignore()
		return False
	def _on_file_renamed(self, *args):
		self._controller.on_file_renamed(self, *args)
	def _on_files_dropped(self, *args):
		self._controller.on_files_dropped(self, *args)
	def _on_location_changed(self, url):
		self._filter_bar.finish_selection()
		self._filter_bar.close()
		self._refresh_location_bar(url)
		self.status_changed.emit()
	def _refresh_location_bar(self, url=None):
		from fman.impl.views import describe, is_view
		url = self._model.get_location() if url is None else url
		if is_view(url):
			text = describe(url)
			self._location_bar.setText(text)
			self._location_bar.setToolTip(text)
		elif url is not None:
			self._location_bar.setText(as_human_readable(url))
			self._location_bar.setToolTip('')
	def _on_location_loaded(self, url):
		if not self.get_file_under_cursor():
			self.move_cursor_home()
		self._size_columns()
		self.location_changed.emit(self)
	def _size_columns(self):
		"""Fit the columns to the rows, then apply the widths remembered from folders. A search
		result's lines instead give their Text the room (it loads before its rows stream in).
		Either way, only this location's table changes."""
		from fman.impl.views import FILE_NAME_COLUMN, FOLDER_COLUMN, TEXT_COLUMN
		columns = self.get_columns()
		if columns[-1:] == [TEXT_COLUMN]:
			self._file_view.fit_lines(LINES_NAME_SHARE)
			return
		if columns[:2] == [FILE_NAME_COLUMN, FOLDER_COLUMN]:
			# A result below My Computer: a file's name, then its folder, which takes the room.
			self._file_view.fit_folders(FOLDERS_NAME_SHARE)
			return
		self._file_view.resizeColumnsToContents()
		self._apply_column_widths()
	def _on_rows_loaded(self):
		if self._model.get_location().startswith('view://'):
			self._refresh_location_bar()
		self.rows_loaded.emit()

class FilterBar(QFrame):
	filter_changed = pyqtSignal(str, int, int)
	filter_cleared = pyqtSignal()
	_selection_ready = pyqtSignal(object, int, object, object)

	def __init__(self, parent, model, file_view):
		super().__init__(parent)
		self._model = model
		self._file_view = file_view
		self.setVisible(False)
		self._input = QLineEdit()
		self._input.setMaxLength(MAX_FILTER_LENGTH)
		self._input.textChanged.connect(self._on_text_changed)
		self.setFrameShape(QFrame.Box)
		self.setFrameShadow(QFrame.Raised)
		layout = QVBoxLayout()
		layout.addWidget(self._input)
		layout.setContentsMargins(0, 0, 0, 0)
		self.setLayout(layout)
		self.setFocusPolicy(NoFocus)
		self._input.setFocusPolicy(NoFocus)
		self._matcher = compile_filter('')
		self._active = False
		self._selection_session = None
		self._selection_jobs = None
		self._selection_label = None
		self._model.add_filter(self.snapshot_filter)
		self._model.files_changed.connect(self.publish_count)
		file_view.verticalScrollBar().rangeChanged.connect(
			self._on_scroll_range_changed
		)
	def is_active(self):
		return self._active
	def text(self):
		"""The filter text; the selection preview's text is not it."""
		session = self._selection_session
		return session['text'] if session is not None else self._input.text()
	def set_text(self, text):
		self.finish_selection()
		self._input.setText(text[:MAX_FILTER_LENGTH])
	def begin_selection(self, selecting):
		from fman.impl.model.listing import LatestJobs
		self.finish_selection()
		source = self._model.sourceModel()
		listing = getattr(source, '_displayed', None)
		if listing is None:
			return False
		if self._selection_jobs is None:
			self._selection_jobs = LatestJobs(cooperative=True)
			self.destroyed.connect(self._selection_jobs.close)
			self._selection_ready.connect(self._selection_result, Qt.QueuedConnection)
			self._selection_label = QLabel(self)
			self._selection_label.setTextFormat(Qt.PlainText)
			self.layout().insertWidget(0, self._selection_label)
		view = self._file_view
		baseline = frozenset(index.row() for index in view.selectionModel().selectedRows(0))
		visible = array('I', source._visible)
		current = view.currentIndex()
		entry = visible[current.row()] if current.isValid() and current.row() < len(visible) else None
		query = selection_pattern(listing.name_at(entry), listing.is_dir_at(entry)) if entry is not None else '*'
		session = dict(source=source, listing=listing, visible=visible, baseline=baseline, selecting=selecting,
			text=self._input.text(), shown=self.isVisible(), placeholder=self._input.placeholderText(),
			revision=0, result=None, accept=None, connections=[])
		self._selection_session = session
		def cancel(*args):
			self.finish_selection()
		for signal in (self._model.snapshot_about_to_commit, self._model.sort_order_changed,
			self._model.location_changed, view.selectionModel().selectionChanged):
			signal.connect(cancel)
			session['connections'].append((signal, cancel))
		window = QWidget.window(self)
		if isinstance(window, MainWindow):
			window.closed.connect(cancel)
			session['connections'].append((window.closed, cancel))
		self._input.setPlaceholderText('Select' if selecting else 'Deselect')
		self._input.blockSignals(True)
		self._input.setText(query)
		self._input.selectAll()
		self._input.blockSignals(False)
		self._selection_label.show()
		self.show()
		self._preview_selection(query)
		self.adjustSize()
		self.reposition()
		view.setFocus()
		return True
	def _preview_selection(self, text):
		session = self._selection_session
		session['revision'] += 1
		revision = session['revision']
		session['accept'] = session['result'] = None
		self._file_view.set_selection_preview(session['baseline'])
		mode = 'Select' if session['selecting'] else 'Deselect'
		self._selection_label.setText(mode + ' preview: matching...')
		self._selection_label.setToolTip('')
		listing, visible, baseline, selecting = (session[name] for name in ('listing', 'visible', 'baseline', 'selecting'))
		def deliver(result, error):
			try:
				self._selection_ready.emit(session, revision, result, error)
			except RuntimeError:
				pass
		try:
			self._selection_jobs.submit(lambda check: selection_preview(listing, visible, baseline, text, selecting, check), deliver)
		except Exception as error:
			deliver(None, error)
	def _selection_result(self, session, revision, result, error):
		if session is not self._selection_session or revision != session['revision']:
			return
		mode = 'Select' if session['selecting'] else 'Deselect'
		if error is not None:
			session['accept'] = None
			self._selection_label.setText(mode + ' preview failed')
			self._selection_label.setToolTip(str(error))
			return
		session['result'] = result
		self._file_view.set_selection_preview(result[1])
		self._selection_label.setToolTip('')
		self._selection_label.setText('%s preview: %d matches, %d marked' % (mode, len(result[0]), len(result[1])))
		self.adjustSize()
		self.reposition()
		if session['accept'] == revision:
			self.finish_selection(True)
	def finish_selection(self, accept=False):
		session = self._selection_session
		if session is None:
			return
		if accept and session['result'] is None:
			session['accept'] = session['revision']
			return
		self._selection_session = None
		self._selection_jobs.cancel()
		for signal, callback in session['connections']:
			try:
				signal.disconnect(callback)
			except (RuntimeError, TypeError):
				pass
		if sip.isdeleted(self) or sip.isdeleted(self._file_view) or sip.isdeleted(self._input):
			return
		self._file_view.set_selection_preview(None)
		self._selection_label.hide()
		self._input.blockSignals(True)
		self._input.setText(session['text'])
		self._input.setPlaceholderText(session['placeholder'])
		self._input.blockSignals(False)
		self.setVisible(session['shown'])
		self.adjustSize()
		self.reposition()
		if accept and self._model.sourceModel() is session['source'] and session['source']._displayed is session['listing']:
			from fman.url import join
			matches = session['result'][0]
			urls = [join(session['listing'].location, session['listing'].name_at(session['visible'][row])) for row in sorted(matches)]
			operation = self.parent().select if session['selecting'] else self.parent().deselect
			operation(urls, ignore_errors=True)
		self._file_view.setFocus()
	def selection_keypress(self, event):
		from fman.impl.util.qt.key_event import QtKeyEvent
		if QtKeyEvent(event.key(), event.modifiers()).is_modifier_only():
			return True
		key = event.key()
		if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
			self.finish_selection(key != Qt.Key_Escape)
			return True
		modifiers = event.modifiers() & ~Qt.KeypadModifier
		editing = key in (Qt.Key_Backspace, Qt.Key_Delete, Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End) or \
			bool(event.text() and not modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) or \
			bool(modifiers & Qt.ControlModifier and key in (Qt.Key_A, Qt.Key_C, Qt.Key_V, Qt.Key_X, Qt.Key_Z, Qt.Key_Y))
		if editing:
			self._input.keyPressEvent(event)
			return True
		self.finish_selection()
		return False
	def handle_keypress(self, event):
		if event.key() == Key_Escape:
			self.close()
			return True
		query_before = self._input.text()
		self._input.keyPressEvent(event)
		query = self._input.text()
		result = query != query_before
		# Prevent Arrow-Left/-Right from changing the cursor position:
		self._input.setCursorPosition(len(query))
		self.setVisible(bool(query))
		return result
	def close(self):
		self.finish_selection()
		self.hide()
		self._input.setText('')
	def reposition(self, scroll_bar_visible=None):
		padding = QSize(5, 5)
		pos = self.parent().size() - self.size() - padding
		scroll_bar = self._file_view.verticalScrollBar()
		if scroll_bar_visible is None:
			scroll_bar_visible = scroll_bar.isVisible()
		if scroll_bar_visible:
			pos -= QSize(scroll_bar.width(), 0)
		self.move(pos.width(), pos.height())
	def _on_scroll_range_changed(self, min_, max_):
		self.reposition(scroll_bar_visible=min_ or max_)
	def _on_text_changed(self, text):
		if self._selection_session is not None:
			self._preview_selection(text)
			return
		was_active = self._active
		self._matcher = compile_filter(text)
		self._active = bool(text)
		self.setVisible(self._active)
		self._model.sourceModel().update()
		if self._active:
			self.publish_count()
		elif was_active:
			self.filter_cleared.emit()
	def publish_count(self):
		if self._active:
			self.filter_changed.emit(self._input.text(), self._model.rowCount(),
				len(self._model.sourceModel().get_rows()))
	def snapshot_filter(self):
		matcher, active = self._matcher, self._active
		if not active:
			def accept_all(listing, index):
				return True
			accept_all.filter_indices = lambda listing, order, check: order
			return accept_all
		def predicate(listing, index):
			return matcher.matches(listing.display_name_at(index))
		# Native, on the table's display names (Done/FilterFiles002.md); `predicate` stays the per-row form.
		predicate.filter_indices = lambda listing, order, check: listing._matching(order, matcher.program, check)
		return predicate
	def snapshot_prefix(self):
		return self._input.text().lower()

class MainWindow(QMainWindow):

	shown = pyqtSignal()
	closed = pyqtSignal()
	before_dialog = pyqtSignal(QDialog)
	_link_target_ready = pyqtSignal(int, object)

	def __init__(
		self, app, theme, progress_bar_palette, fs,
		null_location
	):
		super().__init__()
		self.setMinimumSize(960, 600)
		self._controller = None
		self._app = app
		self._theme = theme
		self._progress_bar_palette = progress_bar_palette
		self._fs = fs
		self._null_location = null_location
		self._panes = []
		self._active_pane = None
		self._extended_status_mode = DISABLED
		self._status_service = None
		self._single_pane_status = None
		self._status_focus_tracking = False
		self._splitter = Splitter(self)
		central = QWidget(self)
		self._central_layout = QVBoxLayout(central)
		self._central_layout.setContentsMargins(0, 0, 0, 0)
		self._central_layout.setSpacing(0)
		self._central_layout.addWidget(self._splitter, 1)
		self._panel_dock = None
		self.setCentralWidget(central)
		self._status_bar = QStatusBar(self)
		self._status_bar_text = QLabel(self._status_bar)
		self._status_bar_text.setOpenExternalLinks(True)
		self._status_bar.addWidget(self._status_bar_text, 1)
		self._status_bar.setSizeGripEnabled(False)
		self.setStatusBar(self._status_bar)
		self._timer = QTimer(self)
		self._timer.timeout.connect(self._on_status_timeout)
		self._timer.setSingleShot(True)
		self._status_owner = 'ready'
		self._link_target_generation = 0
		self._link_target_pending_path = None
		self._link_target_full_text = ''
		self._link_target_jobs = LatestJobs(capacity=1)
		self._link_target_closed = False
		self._link_target_timer = QTimer(self)
		self._link_target_timer.setSingleShot(True)
		self._link_target_timer.timeout.connect(self._dispatch_link_target)
		self._link_target_ready.connect(self._on_link_target_ready, Qt.QueuedConnection)
		self._shown_timer = QTimer(self)
		self._shown_timer.setSingleShot(True)
		self._shown_timer.timeout.connect(self.shown)
		self._dialog = None
		self._app.focusChanged.connect(self._on_focus_changed)
		self._status_focus_tracking = True
	def set_controller(self, controller):
		self._controller = controller
	def set_bottom_panel(self, panel, close_session, focus_session=None):
		from fman.impl.ui.panel import PanelDock
		if self._panel_dock is not None:
			if self._panel_dock.panel is panel:
				return
			previous = self._panel_dock
			previous.close_session()
			self.remove_bottom_panel(previous.panel)
		self._panel_dock = PanelDock(panel, close_session, self.centralWidget(), focus_session)
		self._central_layout.addWidget(self._panel_dock)
		self._panel_dock.show()
		panel.show()
	def remove_bottom_panel(self, panel):
		if self._panel_dock is None or self._panel_dock.panel is not panel:
			return
		dock = self._panel_dock
		self._panel_dock = None
		dock.hide()
		self._central_layout.removeWidget(dock)
		dock.deleteLater()
	@run_in_main_thread
	def show_alert(
		self, text, buttons=OK, default_button=OK, allow_escape=True
	):
		alert = MessageBox(self, allow_escape)
		# API users might pass arbitrary objects as text when trying to
		# debug, eg. exception instances. Convert to str(...) to allow for
		# this:
		alert.setText(str(text))
		alert.setStandardButtons(buttons)
		alert.setDefaultButton(default_button)
		return self.exec_dialog(alert)
	@run_in_main_thread
	def show_file_open_dialog(self, caption, dir_path, filter_text):
		# Let API users pass arbitrary objects by converting with str(...):
		return QFileDialog.getOpenFileName(
			self, str(caption), str(dir_path), str(filter_text)
		)[0]
	@run_in_main_thread
	def show_prompt(
		self, text, default='', selection_start=0, selection_end=None
	):
		# Let API users pass arbitrary objects by converting str(text):
		text_str = str(text)
		dialog = Prompt(
			self, APP_NAME, text_str, default,
			selection_start, selection_end
		)
		dialog.setTextValue(default)
		result = self.exec_dialog(dialog)
		if result:
			return dialog.textValue(), True
		return '', False
	@run_in_main_thread
	def show_quicksearch(
		self, get_items, get_tab_completion=None, query='', item=0
	):
		css = self._theme.get_quicksearch_item_css()
		dialog = Quicksearch(
			self, self._app, css, get_items, get_tab_completion, query, item
		)
		result = self.exec_dialog(dialog)
		return result
	@run_in_main_thread
	def create_progress_dialog(self, title, task_size):
		return ProgressDialog(
			self, title, task_size, self._progress_bar_palette
		)
	@run_in_main_thread
	def exec_dialog(self, dialog):
		self._dialog = dialog
		self.before_dialog.emit(dialog)
		dialog.moveToThread(self._app.thread())
		dialog.setParent(self)
		try:
			return dialog.exec()
		finally:
			self._dialog = None
			# Destroy now: a closed dialog kept alive (e.g. by a Python reference
			# cycle) can leave the window inactive until garbage collection.
			dialog.deleteLater()
	@run_in_main_thread
	def show_status_message(self, text, timeout_secs=None):
		self._status_owner = 'message'
		self._link_target_full_text = ''
		self._status_bar_text.setToolTip('')
		self._status_bar_text.setTextFormat(Qt.AutoText)
		self._status_bar_text.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
		self._status_bar_text.setWordWrap(False)
		self._status_bar_text.setText(text)
		if timeout_secs:
			self._timer.start(int(timeout_secs * 1000))
		else:
			self._timer.stop()
	@run_in_main_thread
	def clear_status_message(self):
		self._reset_to_ready()
		self._schedule_link_target_update()
	def _reset_to_ready(self):
		self._status_owner = 'ready'
		self._link_target_full_text = ''
		self._timer.stop()
		self._status_bar_text.setToolTip('')
		self._status_bar_text.setTextFormat(Qt.AutoText)
		self._status_bar_text.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
		self._status_bar_text.setWordWrap(False)
		self._status_bar_text.setText('Ready.')
	def _on_status_timeout(self):
		self._reset_to_ready()
		self._schedule_link_target_update()
	def _on_pane_cursor_changed(self):
		if self.sender() is self._active_pane:
			self._schedule_link_target_update()
	def _schedule_link_target_update(self):
		self._link_target_generation += 1
		self._link_target_timer.stop()
		self._link_target_jobs.cancel()
		self._link_target_pending_path = None
		if self._status_owner == 'link':
			self._reset_to_ready()
		pane = self._active_pane
		if self._link_target_closed or pane is None or pane.is_filtering() or self._status_owner != 'ready':
			return
		path = pane.get_cursor_reparse_path()
		if path is None:
			return
		self._link_target_pending_path = path
		self._link_target_timer.start(40)
	def _dispatch_link_target(self):
		path = self._link_target_pending_path
		if self._link_target_closed or path is None or self._status_owner != 'ready':
			return
		generation = self._link_target_generation
		def work(check):
			check()
			return read_link_target(path)
		def deliver(text, error):
			if not self._link_target_closed:
				try:
					self._link_target_ready.emit(generation, None if error is not None else text)
				except RuntimeError:
					pass
		self._link_target_jobs.submit(work, deliver)
	def _apply_elided_link_target(self):
		text = self._link_target_full_text
		if not text:
			return
		available = self._status_bar_text.contentsRect().width()
		if available <= 0:
			available = max(120, self._status_bar.width() - 24)
		elided = self._status_bar_text.fontMetrics().elidedText(text, Qt.ElideMiddle, available)
		self._status_bar_text.setText(elided)
	def _on_link_target_ready(self, generation, text):
		if self._link_target_closed or generation != self._link_target_generation:
			return
		if self._active_pane is None or self._active_pane.is_filtering() or self._status_owner != 'ready':
			return
		if text:
			self._status_owner = 'link'
			self._link_target_full_text = text
			self._status_bar_text.setTextFormat(Qt.PlainText)
			self._status_bar_text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
			self._status_bar_text.setWordWrap(False)
			self._status_bar_text.setToolTip(text)
			self._apply_elided_link_target()
	def resizeEvent(self, event):
		super().resizeEvent(event)
		if self._status_owner == 'link':
			self._apply_elided_link_target()
	@run_in_main_thread
	def add_pane(self):
		result = DirectoryPaneWidget(
			self._fs, self._null_location, self._splitter, self._controller
		)
		self._panes.append(result)
		self._splitter.addWidget(result)
		result.filter_changed.connect(self._on_filter_changed)
		result.filter_cleared.connect(self._on_filter_cleared)
		result.cursor_changed.connect(self._on_pane_cursor_changed)
		if self._active_pane is None:
			self._set_active_pane(result)
		if self._extended_status_mode == ACTIVE_PANE:
			self._single_pane_status.bind(self._active_pane)
		return result
	@run_in_main_thread
	def set_extended_status_bar(self, settings):
		self._clear_extended_status_bar()
		self._status_settings = settings
		set_size_divisor(settings['size_divisor'])
		self._extended_status_mode = settings['mode']
		if self._extended_status_mode == DISABLED:
			return
		self._on_focus_changed(None, self._app.focusWidget())
		self._status_service = StatusCalculationService(self._fs, self)
		widget = PaneStatusWidget(
			self._status_service, settings['max_entries'],
			settings['size_divisor'], self._status_bar
		)
		self._single_pane_status = widget
		self._status_bar.addPermanentWidget(widget)
		widget.bind(self._active_pane)
	def _clear_extended_status_bar(self):
		if self._single_pane_status is not None:
			self._single_pane_status.deactivate()
			self._status_bar.removeWidget(self._single_pane_status)
			self._single_pane_status.deleteLater()
			self._single_pane_status = None
		if self._status_service is not None:
			self._status_service.shutdown()
			self._status_service = None
	def _on_focus_changed(self, _old, new):
		if new is None:
			return
		for pane in self._panes:
			if pane is new or pane.isAncestorOf(new):
				self._set_active_pane(pane)
				return
	def _set_active_pane(self, pane):
		if pane is self._active_pane:
			return
		previous = self._active_pane
		self._active_pane = pane
		if self._single_pane_status is not None:
			self._single_pane_status.bind(pane)
		if pane.is_filtering():
			pane.publish_filter_count()
		elif previous is not None and previous.is_filtering():
			self.clear_status_message()
		self._schedule_link_target_update()
	def _on_filter_changed(self, text, matched, total):
		if self.sender() is self._active_pane:
			self.show_status_message('Filter "%s": %d of %d items' % (text, matched, total))
			self._status_owner = 'filter'
			self._status_bar_text.setTextFormat(Qt.PlainText)
			self._status_bar_text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
			self._status_bar_text.setWordWrap(True)
	def _on_filter_cleared(self):
		if self.sender() is self._active_pane:
			self._reset_to_ready()
			self._schedule_link_target_update()
	def get_panes(self):
		return self._panes
	@run_in_main_thread
	def minimize(self):
		self.setWindowState(Qt.WindowMinimized)
	@run_in_main_thread
	def reset_geometry(self, width, height):
		self.showNormal()
		self.resize(width, height)
	def showEvent(self, *args):
		super().showEvent(*args)
		# singleShot after 50 ms (not 0) ensures that the window is already
		# fully visible. Any alerts we show in response to .shown are then
		# placed correctly over the center of the window.
		self._shown_timer.start(50)
	def closeEvent(self, _):
		self._shown_timer.stop()
		self._link_target_closed = True
		self._link_target_generation += 1
		self._link_target_timer.stop()
		self._link_target_jobs.close()
		if self._status_focus_tracking:
			self._app.focusChanged.disconnect(self._on_focus_changed)
			self._status_focus_tracking = False
		if self._panel_dock is not None:
			dock = self._panel_dock
			dock.close_session()
			self.remove_bottom_panel(dock.panel)
		self._clear_extended_status_bar()
		self.closed.emit()
		for pane in self._panes:
			pane._model.shutdown()
	@run_in_main_thread
	def show_overlay(self, overlay):
		overlay.resize(overlay.sizeHint())
		self._position_overlay(overlay)
		overlay.show()
	def _position_overlay(self, overlay):
		if self._dialog is None:
			pos_x = (self.width() - overlay.width()) / 2
			pos_y = (self.height() - overlay.height()) / 2
		else:
			dialog_pos = self._dialog.pos()
			pos_x = dialog_pos.x() - self.pos().x() + self._dialog.width() + 30
			pos_y = dialog_pos.y() - self.pos().y() + self._dialog.height() + 30
			right_margin = self.width() - pos_x - overlay.width()
			if right_margin / self.width() < 0.1:
				pos_x = 0.9 * self.width() - overlay.width()
		# The calculations above produce floats, but move(...) only accepts ints.
		overlay.move(int(pos_x), int(pos_y))
	def saveState(self, version=0):
		self_state = super().saveState(version)
		splitter_state = self._splitter.saveState()
		return self_state + splitter_state + bytes([len(self_state)])
	def restoreState(self, state, version=0):
		self_state_len = state[-1]
		if not super().restoreState(state[0:self_state_len], version):
			return False
		self._splitter.restoreState(state[self_state_len:-1])
		return True
	def focusNextPrevChild(self, next):
		if self._panel_dock is not None and self._panel_dock.isAncestorOf(self.focusWidget()):
			return self._panel_dock.focusNextPrevChild(next)
		# Returning False here lets us receive Tab in keyPressEvent(...).
		# This in turn lets us define our own key binding for the Tab key.
		return False

class MessageBox(QMessageBox):

	shown = pyqtSignal()

	def __init__(self, parent, allow_escape=True):
		super().__init__(parent)
		self.setWindowTitle(APP_NAME)
		self._allow_escape = allow_escape
	def setStandardButtons(self, buttons):
		super().setStandardButtons(buttons)
	def keyPressEvent(self, event):
		if self._allow_escape or event.key() != Key_Escape:
			super().keyPressEvent(event)
	def showEvent(self, event):
		super().showEvent(event)
		self.shown.emit()

class Prompt(QInputDialog):
	"""
	Most of the code in this otherwise simple class solves the following
	problem: Say we want the user to enter a file path, and we want to
	pre-select the default file's base name without the extension. The file path
	is likely too long to be contained in the text field. We want to see:

		/path/to/my/file.txt
			 |      ----   |

	where --- is the selection and |   | are the visible borders of the text
	field. Instead, by default we see:

		/path/to/my/file.txt
		  |         ----|

	In other words, "file" is highlighted but the ".txt" suffix is cut off.

	QInputDialog and thus this class use QLineEdit for text input. That class
	internally uses a `hscroll` parameter to indicate the horizontal scroll
	position which distinguishes the two figures above. The problem is,
	`hscroll` is not settable from the outside. In fact, it is only set by
	QLineEdit::paintEvent(...). We thus perform the initial paintEvent(...)
	twice: First with the cursor at the end and then with the cursor / selection
	at the correct position. This sets `hscroll` to the required value.
	"""

	shown = pyqtSignal()

	def __init__(
		self, parent, title, text, default='', selection_start=0,
		selection_end=None
	):
		super().__init__(parent)
		self.setWindowTitle(title)
		self.setLabelText(text)
		self._selection_start = selection_start
		self._selection_end = selection_end
		if default:
			self.setTextValue(default)
		self.setTextEchoMode(QLineEdit.Normal)
		self._request_immediate_repaint = False
		self._is_second_paint = False
	def setVisible(self, visible):
		"""
		Unfortunately, our double call to paintEvent(...) leads to flickering
		effects on slower systems. The super() implementation of this function
		selects the text edit's entire text. This makes the flickering effect
		especially noticeable. To alleviate this, we only place the cursor at
		the end of the text field (via .end(...)). This still has the desired
		effect of getting Qt to not cut off the rightmost characters of the text
		field, yet has less visual effect.
		"""
		if visible:
			self.labelText() # Call private ensureLayout() of the superclass
			self._get_line_edit().end(False)
			self._request_immediate_repaint = True
		QDialog.setVisible(self, visible)
	def paintEvent(self, e):
		if self._request_immediate_repaint:
			self._request_immediate_repaint = False
			# Request the second paint:
			self.update()
			self._is_second_paint = True
		elif self._is_second_paint:
			self._is_second_paint = False
			self._set_cursor_and_selection()
	def showEvent(self, event):
		super().showEvent(event)
		self.shown.emit()
	def _set_cursor_and_selection(self):
		line_edit = self._get_line_edit()
		set_selection(line_edit, self._selection_start, self._selection_end)
	def _get_line_edit(self):
		for child in self.children():
			if isinstance(child, QLineEdit):
				return child
		raise AssertionError('Should not reach here')

class Splitter(QSplitter):
	def createHandle(self):
		result = QSplitterHandle(self.orientation(), self)
		result.installEventFilter(self)
		return result
	def eventFilter(self, splitter_handle, event):
		if event.type() == QEvent.MouseButtonDblClick:
			self._distribute_handles_evenly(splitter_handle.width())
			return True
		return False
	def _distribute_handles_evenly(self, handle_width):
		width_increment = self.width() // self.count()
		for i in range(1, self.count()):
			self.moveSplitter(i * width_increment - handle_width // 2, i)

class Overlay(QFrame):
	def __init__(self, parent, html, buttons=None):
		super().__init__(parent)

		self.setFrameShape(QFrame.Box)
		self.setFrameShadow(QFrame.Raised)
		self.setFocusPolicy(Qt.NoFocus)

		layout = QVBoxLayout()
		layout.setContentsMargins(20, 20, 20, 20)

		self.label = QLabel(self)
		self.label.setWordWrap(True)
		self.label.setText(html)

		# The following two lines prevent the label from being "cut off" at the
		# bottom under some circumstances:
		layout.setSizeConstraint(layout.SetMinAndMaxSize)
		self.label.setSizePolicy(
			QSizePolicy.MinimumExpanding, QSizePolicy.Minimum
		)

		layout.addWidget(self.label)

		if buttons:
			button_container = QWidget(self)
			button_layout = QHBoxLayout()
			for button_label, action in buttons:
				button = QPushButton(button_label, button_container)
				button.clicked.connect(lambda *_, action=action: action())
				# Prevent button from stealing focus from the directory pane:
				button.setFocusPolicy(Qt.NoFocus)
				button_layout.addWidget(button)
			button_container.setLayout(button_layout)
			layout.addWidget(button_container)

		self.setLayout(layout)
	def close(self):
		self.setParent(None)

class ProgressDialog(QProgressDialog):

	"""
	Instead of using @run_in_main_thread on #set_text(...) and
	#set_progress(...), this class uses #_update_timer to only update the GUI
	every 100ms. This avoids the unnecessary overhead of syncing with the main
	thread for every status update, and thus improves performance.
	"""

	_MAX_C_INT = 2147483647
	_MINIMUM_DURATION_MS = 1000
	_UPDATE_INTERVAL_MS = 100

	@run_in_main_thread
	def __init__(self, parent, title, size, progress_bar_palette):
		# Would like the dialog to be non-resizable on all platforms, but only
		# Windows supports it as a flag. On other platforms, we use
		# setFixedSize(...). See #resizeEvent(...) below.
		args = (Qt.MSWindowsFixedSizeDialogHint,)
		super().__init__(parent, *args)
		self._title = title
		self._size = self.maximum()
		self._text = ''
		self._progress = 0
		self._was_canceled = False
		self.findChild(QProgressBar).setPalette(progress_bar_palette)
		self.setMinimumDuration(self._MINIMUM_DURATION_MS)
		self.setAutoReset(False)
		self.setWindowTitle(title)
		self.set_task_size(size)
		self.canceled.disconnect(super().cancel)
		self.canceled.connect(self.request_cancel)
		self._update_timer = QTimer(self)
		self._update_timer.timeout.connect(self._update)
		# Ensure the progress dialog appears in 1 sec starting *now*:
		self.setValue(0)
	def set_text(self, text):
		self._text = text
	@run_in_main_thread
	def set_task_size(self, size):
		self._size = size
		self.setMaximum(min(size, self._MAX_C_INT))
	def set_progress(self, progress):
		self._progress = progress
	def get_progress(self):
		return self._progress
	def reject(self):
		# Called when the user presses the "Close window" button.
		self.request_cancel()
	@run_in_main_thread
	def cancel(self):
		super().cancel()
	@run_in_main_thread
	def request_cancel(self):
		self.set_text('Canceling...')
		cancel_button = self.findChild(QPushButton)
		cancel_button.setEnabled(False)
		self._was_canceled = True
	@run_in_main_thread
	def show_alert(self, *args, **kwargs):
		# Prevent the progress dialog from popping up while the alert is shown:
		self.setMinimumDuration(self._MAX_C_INT)
		try:
			return self.parent().show_alert(*args, **kwargs)
		finally:
			self.setMinimumDuration(self._MINIMUM_DURATION_MS)
	def was_canceled(self):
		return self._was_canceled
	def showEvent(self, e):
		self._update()
		self._update_timer.start(self._UPDATE_INTERVAL_MS)
		super().showEvent(e)
	def closeEvent(self, e):
		self._update_timer.stop()
		super().closeEvent(e)
	def resizeEvent(self, e):
		super().resizeEvent(e)
		# Prevent the dialog from being resizable:
	def _update(self):
		if self.wasCanceled():
			return
		self.setLabelText(self._text)
		self._set_value(self._progress)
	def _set_value(self, progress):
		if self._size > self._MAX_C_INT:
			# QProgressDialog#setValue(...) can only handle ints. If `progress`
			# is too large, we need to scale it down. If we didn't do this and
			# pass a larger number, it would overflow to a negative value.
			progress = self._MAX_C_INT * progress // self._size
		self.setValue(progress)