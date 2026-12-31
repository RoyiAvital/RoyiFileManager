from array import array
from collections import OrderedDict
from dataclasses import dataclass, replace
from threading import Event as ThreadEvent, Lock, Thread
from time import perf_counter, sleep
import sys

from fman.impl.journal import ALL
from fman.impl.model.drag_and_drop import DragAndDrop
from fman.impl.model.entry_badges import (
	BADGE_NONE, ENTRY_BADGE_ROLE, NEEDS_PROBE, classify_attributes
)
from fman.impl.model.file_watcher import FileWatcher
from fman.impl.status_bar import StatusEntries
from fman.impl.util import Event
from fman.impl.util.qt.thread import run_in_main_thread
from fman.listing import reconcile
from fman.url import basename, dirname, join
from PyQt5.QtCore import QModelIndex, Qt, pyqtSignal


class Canceled(Exception):
	pass


YIELD_INTERVAL = .016
# Row map (R05): up to this many requested entries are located with
# index() (tuple < 2 ms, native array('I') order ~3 ms each at 200k rows);
# beyond it the full map is cheaper.
ROW_MAP_LIMIT = 8

class ScanObservation:
	"""What a navigation scan hands its model (Done/FSPaneArch004.md): the provider
	watch, held from before the scan, and the journal's sequence read after taking
	it. The model asks `changed()` once it watches the location itself."""
	def __init__(self, fs, location):
		self._fs, self._location = fs, location
		self._watch = fs.watch(location)
		self.sequence = fs.journal.sequence()
		self._closed = False
		self._lock = Lock()

	def changed(self):
		"""Whether a record since the scan began concerns the location."""
		return bool(self._fs.journal.touched(self._location, self.sequence))

	def close(self):
		with self._lock:
			if self._closed:
				return
			self._closed = True
		self._watch.release()


class LatestJobs:
	def __init__(self, capacity=1, cooperative=False, on_closed=None):
		self._capacity = capacity
		self._cooperative = cooperative
		self._lock = Lock()
		self._active = set()
		self._pending = None
		self._closed = False
		self._on_closed = on_closed

	def submit(self, work, deliver, canceled_callback=None):
		failed = None
		with self._lock:
			if self._closed:
				retired = work, deliver, canceled_callback
			else:
				retired = self._pending
				for canceled in self._active:
					canceled.set()
				self._pending = work, deliver, canceled_callback
				failed = self._start()
		self._retire(retired)
		if failed is not None:
			job, error = failed
			self._retire(job)
			raise error

	@staticmethod
	def _retire(job):
		if job is not None and job[2] is not None:
			job[2]()

	def _start(self):
		if self._pending is None or len(self._active) >= self._capacity:
			return
		work, deliver, canceled_callback = self._pending
		self._pending = None
		canceled = ThreadEvent()
		self._active.add(canceled)
		try:
			Thread(target=self._run, args=(work, deliver, canceled, canceled_callback), daemon=True).start()
		except BaseException as error:
			self._active.remove(canceled)
			return (work, deliver, canceled_callback), error

	def _run(self, work, deliver, canceled, canceled_callback):
		# Cooperative lanes hand the GIL to the Qt thread about once per frame
		# (Done/FSPaneArch002.md R04). Measured on the 200k filter benchmark:
		# sleep(0) does not reliably hand over the GIL (Qt heartbeat gaps up to
		# 85 ms); sleep(.001) every 4 ms kept gaps at 11 ms but cost ~20 % of
		# the projection time; sleep(.001) every 16 ms gives 17 ms gaps.
		deadline = perf_counter() + YIELD_INTERVAL
		def check():
			nonlocal deadline
			if canceled.is_set():
				raise Canceled()
			if self._cooperative and perf_counter() >= deadline:
				sleep(.001)
				if canceled.is_set():
					raise Canceled()
				deadline = perf_counter() + YIELD_INTERVAL
		try:
			try:
				check()
				result = work(check)
				check()
			except Canceled:
				if canceled_callback is not None:
					canceled_callback()
				return
			except Exception as error:
				if canceled.is_set():
					if canceled_callback is not None:
						canceled_callback()
				else:
					deliver(None, error)
			else:
				deliver(result, None)
		finally:
			with self._lock:
				self._active.remove(canceled)
				failed = self._start()
				closed_callback = self._take_closed_callback()
			try:
				if failed is not None:
					job, error = failed
					job[1](None, error)
			finally:
				if closed_callback is not None:
					closed_callback()

	def cancel(self):
		with self._lock:
			retired, self._pending = self._pending, None
			for canceled in self._active:
				canceled.set()
		self._retire(retired)

	def close(self):
		with self._lock:
			self._closed = True
			retired, self._pending = self._pending, None
			for canceled in self._active:
				canceled.set()
			closed_callback = self._take_closed_callback()
		try:
			self._retire(retired)
		finally:
			if closed_callback is not None:
				closed_callback()

	def _take_closed_callback(self):
		if self._closed and not self._active:
			callback, self._on_closed = self._on_closed, None
			return callback


@dataclass(frozen=True, slots=True)
class Projection:
	listing: object
	visible: tuple | array  # entry indices in row order
	rows: dict
	remap: dict | None
	column: int
	ascending: bool
	prefix: str = ''
	preferred: object = None
	order: object = None
	columns: tuple = ()
	complete: bool = True  # rows covers every visible entry
	# The journal sequence read before `listing` was scanned (Done/FSPaneArch004.md).
	sequence: object = None

	def row_of(self, entry):
		"""Row of a visible entry, or None. `rows` holds the entries the view
		asked for when the projection was requested (Done/FSPaneArch002.md R05);
		anything else (cursor moved meanwhile) is located once and remembered."""
		if entry is None:
			return None
		row = self.rows.get(entry)
		if row is None and not self.complete:
			try:
				row = self.visible.index(entry)
			except ValueError:
				return None
			self.rows[entry] = row
		return row

	def complete_rows(self):
		"""Fill `rows` for every visible entry (one linear pass) before many
		lookups that were not requested up front."""
		if not self.complete:
			self.rows.update((entry, row) for row, entry in enumerate(self.visible))
			object.__setattr__(self, 'complete', True)

	def rows_of(self, entries):
		"""Rows of the visible `entries`, {entry: row}; an entry that is not
		visible is absent. Beyond ROW_MAP_LIMIT entries not yet located, one
		pass over the visible rows finds them all instead of one search each."""
		missing = set() if self.complete else {entry for entry in entries if entry not in self.rows}
		if len(missing) <= ROW_MAP_LIMIT:
			return {entry: row for entry in entries if (row := self.row_of(entry)) is not None}
		rows = self.rows
		rows.update((entry, row) for row, entry in enumerate(self.visible) if entry in missing)
		return {entry: rows[entry] for entry in entries if entry in rows}


@dataclass(frozen=True, slots=True)
class TableField:
	"""A bundled column's opt-in to the native sort, as its `field` attribute
	(host-private until the plug-in API replacement, Done/FSPaneArch007.md P7):
	`key` is 'name', 'size', 'modified' or ('extra', provider column key). A
	plug-in's own `field` or `overlay` attribute of any other type is ignored."""
	key: object


def sort_order(listing, column, ascending):
	"""Every entry index in display order for `column` (Done/FSPaneArch003.md):
	natively by the TableField the column declares (with an optional
	`overlay(listing)` of folder sizes), else its `order()`, else its `keys()`
	sorted in Python."""
	field = getattr(column, 'field', None)
	if type(field) is TableField:
		overlay = getattr(column, 'overlay', None)
		return listing._sort(field.key, ascending, None if overlay is None else overlay(listing))
	native = getattr(column, 'order', None)
	order = native(listing, ascending) if native is not None else None
	if order is None:
		keys = column.keys(listing, ascending)
		order = tuple(sorted(range(len(listing)), key=keys.__getitem__, reverse=not ascending))
	return order


def project(listing, previous, column, column_index, ascending, filters, check, prefix='', order=None, wanted=None,
	touched=None, recheck=False):
	"""`wanted`: entries of `previous` the view will look up after the commit
	(cursor and marks), or None for a complete row map. `touched`: None, or a
	function returning the journal's touched names since `previous` was scanned,
	called on this worker. The marks are carried by reconciliation when the listing
	changed or `recheck` is set (the same listing, rescanned after reports); else
	every entry keeps its index (remap None)."""
	check()
	if order is None:
		order = sort_order(listing, column, ascending)
		check()
	visible = order
	for predicate in filters:
		select = getattr(predicate, 'filter_indices', None)
		if select is not None:
			visible = select(listing, visible, check)
			continue
		filtered = []
		for position, index in enumerate(visible):
			if position % 256 == 0:
				check()
			if predicate(listing, index):
				filtered.append(index)
		visible = filtered
	check()
	if previous is None:
		remap = {}
	elif previous is listing and not recheck:
		remap = None
	else:
		remap = reconcile(previous, listing, check, _names(touched() if touched is not None else None))
	# A native order stays an array('I') instead of becoming a tuple of ints.
	if not isinstance(visible, array):
		visible = tuple(visible)
	preferred_row = _first_with_prefix(listing, visible, prefix, check) if prefix else None
	preferred = None if preferred_row is None else visible[preferred_row]
	if wanted is None or len(wanted) > ROW_MAP_LIMIT:
		rows, complete = {entry: row for row, entry in enumerate(visible)}, True
	else:
		targets = wanted if remap is None else {remap.get(entry) for entry in wanted} - {None}
		rows, complete = {}, False
		for entry in targets:
			try:
				rows[entry] = visible.index(entry)
			except ValueError:
				pass
		if preferred is not None:
			rows[preferred] = preferred_row
	return Projection(listing, visible, rows, remap, column_index, ascending, prefix,
		preferred, order, complete=complete)


def _typed_names(listing):
	"""Whether the cursor's jump by typing reads a row's provider column `file_name`: in a
	search result below My Computer (fman.impl.views), whose display name is the whole path
	and which shows a file's name beside its folder. Only a search result's rows: another
	listing's provider column of that name is its provider's own."""
	return listing.location.startswith('view://') and 'file_name' in listing._keys


def typed_name_at(listing, index):
	"""The name the cursor's jump by typing reads for entry `index`."""
	return listing.column_at('file_name', index) if _typed_names(listing) else listing.display_name_at(index)


def _first_with_prefix(listing, visible, prefix, check):
	"""The position in `visible` of the first entry whose name (typed_name_at), lowered,
	starts with `prefix`, or None. Below My Computer the names are read a piece at a time."""
	if not _typed_names(listing):
		return listing._first_with_prefix(visible, prefix, check)
	names = listing.column('file_name')
	for start in range(0, len(visible), 4096):
		check()
		for position in range(start, min(len(visible), start + 4096)):
			if names[visible[position]].lower().startswith(prefix):
				return position
	return None


def _names(touched):
	"""reconcile's `touched` for a journal answer: None, so no pairing by name, for ALL."""
	return None if touched is ALL else touched


def _keeps_rows(previous, current, touched, check):
	"""Whether a rescan equal to the shown listing may keep its rows and marks: every
	entry keeps its index under the touched names, so no mark on an entry without a
	verifiable identity is dropped (Done/FSPaneArch004.md). Under ALL only entries
	with a verified identity keep theirs."""
	return not touched or reconcile(previous, current, check, _names(touched)) is None


class ListingModel(DragAndDrop):
	location_loaded = pyqtSignal(str)
	all_rows_loaded = pyqtSignal()
	file_renamed = pyqtSignal(str, str)
	location_disappeared = pyqtSignal(str)
	files_changed = pyqtSignal()
	sort_order_changed = pyqtSignal(int, int)
	about_to_commit = pyqtSignal()
	committed = pyqtSignal(object)
	_result = pyqtSignal(str, int, object, object)
	_invalidate = pyqtSignal()

	def __init__(self, fs, location, columns, scanner, scan_jobs, view_jobs,
		sort_column=0, ascending=True, filters=None, listing=None, icons=None,
		observation=None, badges=None):
		super().__init__()
		self._fs, self._location, self._columns = fs, location, columns
		self._scanner = scanner
		self._observation = observation
		# The journal sequences read before the scans of `_listing` and of the shown
		# listing (Done/FSPaneArch004.md); 0 when unknown, so every report counts.
		self._listing_sequence = 0 if observation is None else observation.sequence
		self._shown_sequence = None
		# The shown marks must be checked against the journal although the listing is
		# the same: set by a rescan that could not verify them, cleared by the commit
		# of a projection that checked them.
		self._recheck = False
		self._reload_posted = False
		self._icons = icons
		if icons is not None:
			icons.changed.connect(self._icons_changed)
		self._badges = badges
		if badges is not None:
			badges.changed.connect(self._badges_changed)
		self._scan_jobs, self._view_jobs = scan_jobs, view_jobs
		self._sort_column, self._sort_ascending = sort_column, ascending
		self._filters = list(filters or ())
		self._listing = listing
		self._displayed = None
		self._visible = ()
		self._groups_lines = False
		self._last_projection = None
		self._text_cache = OrderedDict()
		self._icon_cells = OrderedDict()
		self._badge_cells = OrderedDict()
		self._order_cache = None
		self._pending_columns = None
		self._columns_callback = None
		self._revision = 0
		self._committed_revision = 0
		self._projecting = False
		self._scan_revision = 0
		self._successful_scan_revision = 0
		self._scanning = False
		self._dirty = False
		self._shutdown = False
		self._navigation_request = None
		self._callback = None
		self._watching = False
		# Set by the owning view (through the proxy model): returns the view's
		# snapshot state (displayed listing, cursor entry, row, marks, scroll)
		# so the projection only maps the rows it will be asked about (R05).
		self.state_provider = None
		self._file_watcher = FileWatcher(fs, self)
		self.transaction_ended = Event()
		self._result.connect(self._receive, Qt.QueuedConnection)
		self._invalidate.connect(self._on_invalidate, Qt.QueuedConnection)

	def start(self, callback):
		self._callback = callback
		if self._listing is not None:
			self.update()
		self._request_scan()

	def _deliver(self, kind, revision, result, error):
		if not self._shutdown:
			try:
				self._result.emit(kind, revision, result, error)
			except RuntimeError:
				pass

	def _request_scan(self):
		if self._shutdown:
			return
		if self._scanning:
			self._dirty = True
			return
		self._scanning = True
		self._scan_revision += 1
		revision = self._scan_revision
		scanner, location, current = self._scanner, self._location, self._listing
		journal = self._fs.journal
		# Marks live on the shown listing: an equal rescan checks the names touched since it.
		since = self._shown_sequence if current is not None and current is self._displayed else None
		def work(check):
			check()
			if not self._watching:
				self._file_watcher.start()
				self._watching = True
				if self._shutdown:
					self._file_watcher.shutdown()
					check()
				if self._observation is not None:
					observation, self._observation = self._observation, None
					changed = observation.changed()
					observation.close()
					if not changed:
						return current, None, None
			sequence = journal.sequence()
			self._fs.clear_cache(location)
			result = scanner(check)
			# R03: an unchanged folder is reported as the listing already shown;
			# the comparison (~11 ms at 200k entries) runs here, off the Qt thread.
			if current is not None and result == current:
				check()
				if since is None:
					return current, sequence, None
				if _keeps_rows(current, result, journal.touched(location, since), check):
					return current, sequence, since
			return result, sequence, None
		self._scan_jobs.submit(work,
			lambda result, error: self._deliver('scan', revision, result, error),
			lambda: self._deliver('scan', revision, None, Canceled()))

	def _capture_filters(self):
		result = []
		for predicate in self._filters:
			factory = getattr(predicate, 'snapshot_filter', None)
			owner = getattr(predicate, '__self__', None)
			if factory is None and owner is not None:
				factory = getattr(owner, 'snapshot_filter', None)
			if factory is None:
				raise TypeError('Filter does not support immutable listings')
			else:
				result.append(factory())
		return tuple(result)

	@run_in_main_thread
	def update(self):
		if self._shutdown:
			return
		self._revision += 1
		if self._listing is None:
			return
		revision = self._revision
		listing = self._listing
		previous = self._displayed
		index, ascending = self._sort_column, self._sort_ascending
		columns = self._pending_columns if self._pending_columns is not None else self._columns
		column, filters = columns[index], self._capture_filters()
		prefix = ''
		for predicate in self._filters:
			owner = getattr(predicate, '__self__', None)
			if owner is not None and hasattr(owner, 'snapshot_prefix'):
				prefix = owner.snapshot_prefix()
		cache = self._order_cache
		order = cache[3] if cache is not None and cache[0] is listing and cache[1:3] == (index, ascending) else None
		wanted = None
		if self.state_provider is not None:
			state = self.state_provider()
			# Above ROW_MAP_LIMIT the worker builds the full map anyway (IR6).
			if state is not None and state[0] is previous and len(state[3]) <= ROW_MAP_LIMIT:
				wanted = frozenset(entry for entry in (state[1], *state[3]) if entry is not None)
		self._projecting = True
		journal, location, since = self._fs.journal, self._location, self._shown_sequence
		touched = None if since is None else (lambda: journal.touched(location, since))
		recheck = self._recheck
		# The shown sequence moves only with a projection that checked the marks.
		sequence = self._listing_sequence if previous is not listing or recheck else None
		self._view_jobs.submit(lambda check:
			replace(project(listing, previous, column, index, ascending, filters, check, prefix, order, wanted, touched,
				recheck), columns=tuple(columns), sequence=sequence),
			lambda result, error: self._deliver('view', revision, result, error))

	@run_in_main_thread
	def set_columns(self, columns, sort_index, ascending, callback):
		self._pending_columns = tuple(columns)
		self._sort_column, self._sort_ascending = sort_index, ascending
		self._order_cache = None
		self._columns_callback = callback
		self.update()

	def _receive(self, kind, revision, result, error):
		if self._shutdown:
			return
		if kind == 'scan':
			if revision != self._scan_revision:
				return
			self._scanning = False
			if isinstance(error, Canceled):
				return
			if error is None:
				result, sequence, checked = result
				if result is not None:
					self._successful_scan_revision = revision
					badges = getattr(self, '_badges', None)
					if badges is not None:
						badges.invalidate()
			if error is None:
				if result is None:
					error = OSError('Snapshot enumeration is no longer supported for this folder')
				elif result is not self._listing:
					self._listing, self._listing_sequence = result, sequence
					self.update()
				else:
					if sequence is not None:
						self._listing_sequence = sequence
						# The rescan checked the names touched since the shown sequence.
						if checked is not None and checked == self._shown_sequence and self._displayed is result:
							self._shown_sequence = sequence
						elif self._displayed is not None:
							# Not checked (a projection pending) or some mark must go: the
							# next projection checks the marks, replacing any pending one,
							# whose journal query may predate the reports this scan saw.
							self._recheck = True
					if self._projecting and not self._recheck:
						pass  # the projection in flight commits and notifies
					elif self._recheck or self._revision != self._committed_revision or self._displayed is not result \
						or self._last_projection is None \
						or self._columns[self._sort_column].keys_depend_on_external_data:
						if self._columns[self._sort_column].keys_depend_on_external_data:
							# The same listing may now sort differently (Directory Size off or recalculated).
							self._order_cache = None
						self.update()  # includes retrying a projection that failed (IR1)
					else:
						self._refresh_unchanged()
			if self._dirty:
				self._dirty = False
				self._request_scan()
		elif revision != self._revision:
			return
		elif error is None:
			self._projecting = False
			self._committed_revision = revision
			self._commit(result)
		else:
			self._projecting = False
		if error is not None:
			if self._navigation_request and self._navigation_request.active:
				self._navigation_request.fail(error)
			elif isinstance(error, (FileNotFoundError, PermissionError, NotADirectoryError)) or \
				isinstance(error, OSError) and getattr(error, 'winerror', None) in (2, 3, 5, 21):
				self.location_disappeared.emit(self._location)
			else:
				sys.excepthook(type(error), error, error.__traceback__)

	def _commit(self, result):
		self.about_to_commit.emit()
		self.beginResetModel()
		self._columns = result.columns
		self._pending_columns = None
		if result.sequence is not None:
			self._shown_sequence = result.sequence
		self._recheck = False
		self._displayed = result.listing
		self._visible = result.visible
		self._groups_lines = self._location.startswith('view://') and 'line' in result.listing._keys
		self._last_projection = result
		if result.order is not None:
			self._order_cache = result.listing, result.column, result.ascending, result.order
		self._text_cache.clear()
		self._icon_cells.clear()
		self._badge_cells.clear()
		self.endResetModel()
		self.committed.emit(result)
		columns_callback, self._columns_callback = self._columns_callback, None
		if columns_callback is not None:
			columns_callback()
		callback, self._callback = self._callback, None
		if callback is not None:
			callback()
			self.location_loaded.emit(self._location)
		self.sort_order_changed.emit(result.column,
			Qt.AscendingOrder if result.ascending else Qt.DescendingOrder)
		self.transaction_ended.trigger()
		self.files_changed.emit()
		self.all_rows_loaded.emit()

	def _refresh_unchanged(self):
		"""R03 (Done/FSPaneArch002.md): a rescan found the displayed listing
		unchanged and no projection is pending. Emit what a commit emits so
		pending cursors and status listeners resolve, but
		keep the rows, selection and scroll position: no projection, no model
		reset. Cell texts may still depend on external data (directory sizes),
		so the text cache is dropped and the rows repaint like refresh_files."""
		result = self._last_projection
		self.about_to_commit.emit()
		self._text_cache.clear()
		if self._visible:
			roles = [Qt.DisplayRole, ENTRY_BADGE_ROLE] if self._badge_cells else [Qt.DisplayRole]
			self._badge_cells.clear()
			self.dataChanged.emit(self.index(0, 0),
				self.index(len(self._visible) - 1, len(self._columns) - 1), roles)
		self.committed.emit(result)
		self.sort_order_changed.emit(result.column,
			Qt.AscendingOrder if result.ascending else Qt.DescendingOrder)
		self.transaction_ended.trigger()
		self.files_changed.emit()
		self.all_rows_loaded.emit()

	def rowCount(self, parent=QModelIndex()):
		return 0 if parent.isValid() else len(self._visible)
	def columnCount(self, parent=QModelIndex()):
		return 0 if parent.isValid() else len(self._columns)
	def data(self, index, role=Qt.DisplayRole):
		if not index.isValid() or not 0 <= index.row() < len(self._visible):
			return None
		if role in (Qt.DisplayRole, Qt.EditRole, Qt.ToolTipRole):
			key = self._visible[index.row()], index.column()
			if key not in self._text_cache:
				self._text_cache[key] = self._columns[index.column()].text(self._displayed, key[0])
				if len(self._text_cache) > 512:
					self._text_cache.popitem(last=False)
			text = self._text_cache[key]
			# Rename edits a search result's file name, not its path (Done/FSPaneArch006.md).
			if role == Qt.EditRole and index.column() == 0 and self._location.startswith('view://'):
				return text.rpartition('\\')[2]
			# Matching lines of one file show its path once (Done/FSPaneArch005.md): paint only.
			if role == Qt.DisplayRole and index.column() == 0 and self._groups_lines and index.row() and \
					self._displayed.display_name_at(self._visible[index.row() - 1]) == \
					self._displayed.display_name_at(key[0]):
				return '\u00b7'
			return text
		if role == Qt.DecorationRole and index.column() == 0:
			if self._icons is not None:
				entry = self._visible[index.row()]
				key = self._icons.key(self._displayed, entry)
				self._icon_cells[index.row()] = key
				if len(self._icon_cells) > 512:
					self._icon_cells.popitem(last=False)
				return self._icons.icon(self._displayed, entry, key=key)
			from PyQt5.QtGui import QIcon
			return QIcon()
		if role == ENTRY_BADGE_ROLE and index.column() == 0:
			entry = self._visible[index.row()]
			kind = classify_attributes(self._displayed.attributes_at(entry))
			if kind != NEEDS_PROBE:
				return kind
			if self._badges is None:
				return BADGE_NONE
			path = self._badges.probe_path(self._displayed, entry)
			if path is None:
				return BADGE_NONE
			self._badge_cells[index.row()] = path
			if len(self._badge_cells) > 512:
				self._badge_cells.popitem(last=False)
			return self._badges.badge(self._displayed, entry, path=path)
		return None
	def _icons_changed(self, key):
		if not self._shutdown:
			for row, requested in tuple(self._icon_cells.items()):
				if requested == key:
					self.dataChanged.emit(self.index(row, 0), self.index(row, 0), [Qt.DecorationRole])
	def _badges_changed(self, generation, path):
		if not self._shutdown and self._badges is not None and generation == self._badges.generation:
			for row, requested in tuple(self._badge_cells.items()):
				if requested == path:
					self.dataChanged.emit(self.index(row, 0), self.index(row, 0), [ENTRY_BADGE_ROLE])
	def headerData(self, section, orientation, role=Qt.DisplayRole):
		if orientation == Qt.Horizontal and role == Qt.DisplayRole:
			return self._columns[section].display_name
		return None
	def flags(self, index):
		# A generated view's rows are renamed and dragged as their files, and take no drop (Done/FSPaneArch006.md).
		generated = self._location.startswith('view://')
		if not index.isValid():
			return Qt.NoItemFlags if generated else Qt.ItemIsDropEnabled
		result = Qt.ItemIsSelectable | Qt.ItemIsEnabled
		if index.column() == 0:
			result |= Qt.ItemIsEditable | Qt.ItemIsDragEnabled
			if not generated and self._displayed.is_dir_at(self._visible[index.row()]):
				result |= Qt.ItemIsDropEnabled
		return result
	def setData(self, index, value, role=Qt.EditRole):
		if role == Qt.EditRole and index.isValid():
			self.file_renamed.emit(self.url(index), value)
			return True
		return False
	def get_location(self):
		return self._location
	def get_columns(self):
		return self._columns
	def get_rows(self):
		return range(len(self._displayed)) if self._displayed is not None else ()
	def url(self, index):
		if not index.isValid() or not 0 <= index.row() < len(self._visible):
			raise ValueError('Invalid index')
		return join(self._location, self._displayed.name_at(self._visible[index.row()]))
	def urls_for_rows(self, rows):
		location, listing, visible = self._location, self._displayed, self._visible
		result = []
		for row in rows:
			if not 0 <= row < len(visible):
				raise ValueError('Invalid row')
			result.append(join(location, listing.name_at(visible[row])))
		return result
	def find(self, url):
		listing, projection = self._displayed, self._last_projection
		entry = listing.index_of(basename(url)) if listing is not None and dirname(url) == self._location else -1
		row = projection.row_of(entry) if entry >= 0 and projection is not None else None
		if row is None:
			raise ValueError('%r is not in list' % url)
		return self.index(row, 0)
	def find_rows(self, urls):
		"""Rows of the shown `urls`, {url: row}; a URL that is not shown is absent."""
		listing, projection = self._displayed, self._last_projection
		if listing is None or projection is None:
			return {}
		entries = {}
		for url in urls:
			if dirname(url) == self._location:
				entry = listing.index_of(basename(url))
				if entry >= 0:
					entries[url] = entry
		rows = projection.rows_of(entries.values())
		return {url: rows[entry] for url, entry in entries.items() if entry in rows}
	def get_status_entries(self, selected_urls):
		"""Return fully loaded status entries for the currently displayed rows.

		Pending scans and unknown size or modification-time metadata do not
		affect this completeness guarantee. The capture is O(1); entries are
		built when iterated, on the status worker.
		"""
		return StatusEntries(self._location, self._displayed, self._visible if self._displayed is not None else (),
			selected_urls)
	@run_in_main_thread
	def sort(self, column, order=Qt.AscendingOrder):
		ascending = order == Qt.AscendingOrder
		if (column, ascending) != (self._sort_column, self._sort_ascending):
			self._sort_column, self._sort_ascending = column, ascending
			self.update()
	@run_in_main_thread
	def add_filter(self, predicate):
		self._filters.append(predicate)
		self.update()
	@run_in_main_thread
	def remove_filter(self, predicate):
		self._filters.remove(predicate)
		self.update()
	def reload(self):
		# Any thread; at most one reload waits in the Qt queue (Done/FSPaneArch004.md).
		if not self._reload_posted:
			self._reload_posted = True
			self._invalidate.emit()
	def _on_invalidate(self):
		self._reload_posted = False
		self._request_scan()
	@run_in_main_thread
	def refresh_files(self, urls):
		if self._shutdown:
			return
		self._text_cache.clear()
		columns = self._pending_columns if self._pending_columns is not None else self._columns
		if columns[self._sort_column].keys_depend_on_external_data:
			self._order_cache = None
			self.update()
		elif self._visible:
			self.dataChanged.emit(self.index(0, 0),
				self.index(len(self._visible) - 1, len(self._columns) - 1), [Qt.DisplayRole])
	def shutdown(self):
		if self._shutdown:
			return
		self._shutdown = True
		if self._icons is not None:
			self._icons.changed.disconnect(self._icons_changed)
		if self._badges is not None:
			self._badges.changed.disconnect(self._badges_changed)
		self._scan_jobs.cancel()
		self._view_jobs.cancel()
		if self._navigation_request:
			self._navigation_request.cancel()
		def cleanup():
			self._file_watcher.shutdown()
			if self._observation is not None:
				self._observation.close()
		Thread(target=cleanup, daemon=True).start()