from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from fman.impl.location_info import native_local_scope
from fman.url import as_human_readable, join
from itertools import compress
from operator import not_
import shutil
from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot, QTimer
from PyQt5.QtWidgets import QWidget, QHBoxLayout, QLabel


DISABLED = 'disabled'
ACTIVE_PANE = 'single'
MODES = DISABLED, ACTIVE_PANE
DEFAULT_SETTINGS = {
	'mode': DISABLED,
	'max_entries': 5000,
	'size_divisor': 1024
}
_size_divisor = 1024

StatusEntry = namedtuple(
	'StatusEntry', ('url', 'is_dir', 'is_loaded', 'is_selected')
)


class StatusEntries:
	"""Displayed rows captured from an immutable listing; entries are built on iteration."""

	__slots__ = ('_location', '_listing', '_visible', '_selected')

	def __init__(self, location, listing, visible, selected_urls):
		self._location, self._listing = location, listing
		self._visible, self._selected = visible, selected_urls
	def __len__(self):
		return len(self._visible)
	def __iter__(self):
		location, listing, selected = self._location, self._listing, self._selected
		for index in self._visible:
			url = join(location, listing.name_at(index))
			yield StatusEntry(url, listing.is_dir_at(index), True, url in selected)
StatusSummary = namedtuple(
	'StatusSummary', (
		'directory_count', 'file_count', 'size_bytes', 'size_complete',
		'size_supported', 'size_limited', 'selected_directory_count',
		'selected_file_count', 'selected_size_bytes',
		'selected_size_complete', 'free_bytes', 'total_bytes', 'line_count', 'selected_line_count'
	), defaults=(None, None, None, None)
)
PaneStatusSnapshot = namedtuple(
	'PaneStatusSnapshot', ('location', 'entries', 'all_rows_loaded', 'show_hidden', 'free_space_path', 'view'),
	defaults=(None, None)
)
# A search result (Done/FSPaneArch005.md): its mark, whether its rows are lines, its
# immutable listing, the shown entries and the marked ones.
ViewStatus = namedtuple('ViewStatus', ('title', 'lines', 'listing', 'visible', 'selected'))

def free_space_path(location, listing):
	return as_human_readable(location) if native_local_scope(location, listing) else None


def calculate_status_snapshot(snapshot, query_size, max_entries, is_cancelled):
	if snapshot.view is not None:
		result = calculate_view_summary(snapshot.view)
	else:
		result = calculate_status_summary(snapshot.entries, query_size, snapshot.all_rows_loaded, max_entries, is_cancelled)
	if result is None or is_cancelled():
		return None
	if snapshot.free_space_path:
		try:
			usage = shutil.disk_usage(snapshot.free_space_path)
		except OSError:
			pass
		else:
			result = result._replace(free_bytes=usage.free, total_bytes=usage.total)
	return None if is_cancelled() else result


def calculate_view_summary(view):
	"""A search result's totals, from the sizes its search read: no file system call. Each
	step is one C-level pass over a column, so 200,000 rows hold the GIL a few
	milliseconds. Line rows count lines, and each file once."""
	listing = view.listing
	total = _view_totals(listing, view.visible, view.lines)
	selected = _view_totals(listing, view.selected, view.lines)
	return StatusSummary(total[0], total[1], total[2], total[3], True, False,
		selected[0], selected[1], selected[2], selected[3],
		line_count=total[4], selected_line_count=selected[4])


def _view_totals(listing, entries, lines):
	"""(folders, files, bytes, every size known, lines or None) of `entries`."""
	count = len(entries)
	if listing is None or not count:
		return 0, 0, 0, True, 0 if lines else None
	every = count == len(listing)
	pick = (lambda column: column) if every else (lambda column: tuple(map(column.__getitem__, entries)))
	sizes = pick(listing.sizes)
	if lines:
		files = dict(zip(pick(listing.display_names), sizes)).values()
		return 0, len(files), sum(filter(None, files)), None not in files, count
	folders = pick(listing.is_dir)
	files = tuple(compress(sizes, map(not_, folders)))
	return count - len(files), len(files), sum(filter(None, files)), None not in files, None


def validate_status_bar_settings(value):
	result = DEFAULT_SETTINGS.copy()
	if not isinstance(value, dict):
		return result
	if value.get('mode') in MODES:
		result['mode'] = value['mode']
	max_entries = value.get('max_entries')
	if isinstance(max_entries, int) and not isinstance(max_entries, bool) \
		and max_entries > 0:
		result['max_entries'] = max_entries
	if value.get('size_divisor') in (1000, 1024):
		result['size_divisor'] = value['size_divisor']
	return result


def next_status_bar_mode(mode):
	try:
		return MODES[(MODES.index(mode) + 1) % len(MODES)]
	except ValueError:
		return DISABLED


def set_size_divisor(divisor):
	global _size_divisor
	if divisor not in (1000, 1024):
		raise ValueError('divisor must be 1000 or 1024')
	_size_divisor = divisor


def format_size(size_bytes, divisor=None):
	if divisor is None:
		divisor = _size_divisor
	if divisor not in (1000, 1024):
		raise ValueError('divisor must be 1000 or 1024')
	units = ('B', 'KB', 'MB', 'GB', 'TB') if divisor == 1000 else \
		('B', 'KiB', 'MiB', 'GiB', 'TiB')
	value = max(0, size_bytes)
	unit_index = 0
	while value >= divisor and unit_index < len(units) - 1:
		value /= divisor
		unit_index += 1
	if unit_index == 0:
		return '%d %s' % (value, units[unit_index])
	return '%.1f %s' % (value, units[unit_index])


def calculate_status_summary(
	entries, query_size, all_rows_loaded, max_entries, is_cancelled=lambda: False
):
	directory_count = file_count = 0
	selected_directory_count = selected_file_count = 0
	size_bytes = selected_size_bytes = 0
	size_supported = True
	size_limited = False
	selected_size_complete = True
	size_complete = all_rows_loaded
	queried = 0
	for entry in entries:
		if is_cancelled():
			return None
		if entry.is_dir:
			directory_count += 1
			if entry.is_selected:
				selected_directory_count += 1
			continue
		file_count += 1
		if entry.is_selected:
			selected_file_count += 1
		if not entry.is_loaded:
			size_complete = False
			if entry.is_selected:
				selected_size_complete = False
			continue
		if queried >= max_entries:
			size_limited = True
			if entry.is_selected:
				selected_size_complete = False
			continue
		queried += 1
		try:
			size = query_size(entry.url)
		except (NotImplementedError, AttributeError):
			# A file system without size_bytes (AttributeError) has no sizes to show.
			size_complete = False
			size_supported = False
			if entry.is_selected:
				selected_size_complete = False
			continue
		except (FileNotFoundError, OSError):
			size_complete = False
			if entry.is_selected:
				selected_size_complete = False
			continue
		if size is None:
			size_complete = False
			size_supported = False
			if entry.is_selected:
				selected_size_complete = False
			continue
		size_bytes += size
		if entry.is_selected:
			selected_size_bytes += size
	return StatusSummary(
		directory_count, file_count, size_bytes,
		size_complete and not size_limited, size_supported, size_limited,
		selected_directory_count, selected_file_count, selected_size_bytes,
		selected_size_complete
	)


class _CancellationToken:
	def __init__(self):
		self.cancelled = False


class StatusCalculationService(QObject):

	finished = pyqtSignal(object, int, object)

	def __init__(self, fs, parent=None):
		super().__init__(parent)
		self._fs = fs
		self._executor = ThreadPoolExecutor(
			max_workers=1, thread_name_prefix='status-bar'
		)
		self._shutdown = False
	def submit(self, owner_id, generation, snapshot, max_entries, token):
		future = self._executor.submit(
			calculate_status_snapshot, snapshot,
			lambda url: self._fs.query(url, 'size_bytes'),
			max_entries,
			lambda: token.cancelled
		)
		future.add_done_callback(
			lambda result: self._on_finished(owner_id, generation, result)
		)
	def _on_finished(self, owner_id, generation, future):
		if self._shutdown or future.cancelled():
			return
		try:
			result = future.result()
		except Exception:
			# Published as None: the widget clears its totals rather than keep the last ones.
			result = None
		try:
			self.finished.emit(owner_id, generation, result)
		except RuntimeError:
			pass
	def shutdown(self):
		self._shutdown = True
		self._executor.shutdown(wait=False, cancel_futures=True)


class PaneStatusWidget(QWidget):
	def __init__(self, service, max_entries, size_divisor, parent=None):
		super().__init__(parent)
		self.setObjectName('pane-status')
		self._service = service
		self._max_entries = max_entries
		self._size_divisor = size_divisor
		self._pane = None
		self._generation = 0
		self._token = None
		self._hidden = QLabel(self)
		self._hidden.setObjectName('pane-status-kind')
		self._directories = QLabel(self)
		self._files = QLabel(self)
		self._size = QLabel(self)
		self._selection = QLabel(self)
		self._free_space = QLabel(self)
		layout = QHBoxLayout(self)
		layout.setContentsMargins(4, 1, 4, 1)
		layout.setSpacing(8)
		for label in (
			self._hidden, self._directories, self._files, self._size,
			self._selection
		):
			layout.addWidget(label)
		layout.addStretch()
		layout.addWidget(self._free_space)
		self._timer = QTimer(self)
		self._timer.setInterval(150)
		self._timer.setSingleShot(True)
		self._timer.timeout.connect(self._calculate)
		service.finished.connect(self._on_finished)
	def bind(self, pane):
		if pane is self._pane:
			return
		if self._pane is not None:
			self._pane.status_changed.disconnect(self.schedule_refresh)
			self._pane.disable_status_tracking()
		self._cancel()
		self._pane = pane
		if pane is not None:
			pane.status_changed.connect(self.schedule_refresh)
			pane.enable_status_tracking()
			self.schedule_refresh()
	def schedule_refresh(self):
		self._cancel()
		self._free_space.clear()
		self._timer.start()
	def deactivate(self):
		self._timer.stop()
		self.bind(None)
		try:
			self._service.finished.disconnect(self._on_finished)
		except TypeError:
			pass
	def _cancel(self):
		self._generation += 1
		if self._token is not None:
			self._token.cancelled = True
		self._token = None
	def _calculate(self):
		if self._pane is None:
			return
		snapshot = self._pane.get_status_snapshot()
		view = snapshot.view
		# A search result is marked as one: the pane's hidden-files setting doesn't apply to it.
		self._hidden.setText(view.title if view is not None else
			'Hidden: shown' if snapshot.show_hidden else 'Hidden: hidden')
		if self._hidden.property('virtual') != (view is not None):
			self._hidden.setProperty('virtual', view is not None)
			self._hidden.style().unpolish(self._hidden)
			self._hidden.style().polish(self._hidden)
		if snapshot.location.startswith('null://'):
			self._clear()
			return
		self._token = _CancellationToken()
		self._service.submit(
			id(self), self._generation, snapshot, self._max_entries,
			self._token
		)
	@pyqtSlot(object, int, object)
	def _on_finished(self, owner_id, generation, summary):
		if owner_id != id(self) or generation != self._generation:
			return
		if summary is None:
			for label in (self._directories, self._files, self._size, self._selection, self._free_space):
				label.clear()
			return
		self._render(summary)
	def _render(self, summary):
		self._free_space.setText('' if summary.free_bytes is None else 'Free: %s of %s' % (
			format_size(summary.free_bytes, self._size_divisor), format_size(summary.total_bytes, self._size_divisor)))
		lines = summary.line_count is not None
		if lines:
			self._directories.setText('{:,} lines'.format(summary.line_count))
			self._files.setText('in {:,} files'.format(summary.file_count))
		else:
			self._directories.setText('%d dirs' % summary.directory_count)
			self._files.setText('%d files' % summary.file_count)
		if not summary.size_supported:
			size = '-'
		elif summary.size_limited:
			size = format_size(summary.size_bytes, self._size_divisor) + '+'
		elif not summary.size_complete:
			size = '...'
		else:
			size = format_size(summary.size_bytes, self._size_divisor)
		self._size.setText('Size: ' + size)
		selected = summary.selected_directory_count + summary.selected_file_count
		if not selected:
			self._selection.clear()
			return
		if not summary.size_supported:
			selected_size = '-'
		elif not summary.selected_size_complete:
			selected_size = '...'
		else:
			selected_size = format_size(
				summary.selected_size_bytes, self._size_divisor
			)
		if lines:
			self._selection.setText('Selected: {:,} lines in {:,} files, {}'.format(
				summary.selected_line_count, summary.selected_file_count, selected_size))
			return
		self._selection.setText(
			'Selected: %d dirs, %d files, %s' % (
				summary.selected_directory_count, summary.selected_file_count,
				selected_size
			)
		)
	def _clear(self):
		for label in (
			self._hidden, self._directories, self._files, self._size,
			self._selection, self._free_space
		):
			label.clear()