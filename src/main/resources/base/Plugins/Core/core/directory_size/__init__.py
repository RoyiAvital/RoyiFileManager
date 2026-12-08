from concurrent.futures import ThreadPoolExecutor
from fman import ApplicationCommand, DirectoryPaneCommand, Task, load_settings, save_settings, \
	show_alert, show_status_message
from fman.impl import views
from fman.impl.plugins.plugin import PluginService
from fman.impl.status_bar import format_size
from fman.impl.util.qt.thread import run_in_main_thread
from fman.url import as_human_readable
from PyQt5.QtCore import QObject, Qt, pyqtSignal, pyqtSlot
from PyQt5.QtWidgets import QApplication
from PyQt5 import sip
from threading import Event, Lock

from core.directory_size.calculator import DirSize, outermost, scan_folders, walk_directory

import os


SETTINGS = 'DirectorySize.yaml'
COLUMN = 'core.Size'
DEFAULTS = {'enabled': False, 'max_files': 10000000}
_service = None


def settings_snapshot(value):
	result = dict(value) if isinstance(value, dict) else {}
	for name, default in DEFAULTS.items():
		current = result.get(name)
		valid = type(current) is bool if type(default) is bool else type(current) is int and current >= 0
		if not valid:
			result[name] = default
	return result


def _key(url):
	return _path_key(as_human_readable(url))


def _path_key(path):
	return os.path.normcase(os.path.normpath(path))


def format_result(result):
	if result is None:
		return '...'
	if result.skipped_link:
		return ''
	if result.size_bytes is None:
		return '?'
	return format_size(result.size_bytes) + ('...' if not result.complete else '') + \
		('+' if result.capped else '') + ('?' if result.errors else '')


def get_value(url):
	service = _service
	if service is None or not service._active or not service.enabled or not url.startswith('file://'):
		return None
	result = service.result(url)
	size = result.size_bytes if result is not None and result.size_bytes is not None else -1
	return format_result(result), size


def is_enabled():
	service = _service
	return service is not None and service._active and service.enabled


class _Delivery(QObject):
	changed = pyqtSignal(int, object, object)
	finished = pyqtSignal(int)

	def __init__(self, receive, finished):
		super().__init__()
		self._receive = receive
		self._finished = finished
		self.changed.connect(self.deliver, Qt.QueuedConnection)
		self.finished.connect(self.end, Qt.QueuedConnection)

	@pyqtSlot(int, object, object)
	def deliver(self, generation, results, shown):
		self._receive(generation, results, shown)

	@pyqtSlot(int)
	def end(self, generation):
		self._finished(generation)


def shown_folders(pane):
	"""What a pane shows folder rows of, taken on Qt for the service's worker: (pane, its
	listing, the path its rows' names are joined to, whether they are named by their
	labels), or None. A folder's subfolders; a finished search result's folder rows, below
	its root or absolute below My Computer (Done/FSPaneArch007.md, part 5)."""
	widget = pane._widget
	if sip.isdeleted(widget):
		return None
	location, listing = widget.get_location(), widget.get_listing()
	if listing is None or listing.location != location:
		return None
	if location.startswith('file://'):
		return pane, listing, as_human_readable(location).rstrip('\\') + '\\', False
	if views.is_view(location):
		try:
			view = views.REGISTRY.get(views.split(location)[0])
		except FileNotFoundError:
			return None
		if view.run is not None or not views.is_shown(view, listing):
			return None
		root = view.input.root
		return pane, listing, root.rstrip('\\') + '\\' if root else '', True
	return None


def _scan(job, known, max_files, canceled, generation, emit):
	"""On the service's worker: the folders the panes of `job` (shown_folders) show, then the
	sizes of those without a complete one (`known`). Emits (generation, {}, {pane: keys})
	first, then (generation, {path: DirSize}, None) as sizes arrive."""
	def check():
		if canceled.is_set():
			raise InterruptedError()
	def publish(results):
		check()
		emit(generation, results, None)
	try:
		wanted, shown = {}, {}
		for pane, listing, prefix, labelled in job:
			names = listing.display_names if labelled else listing.names
			keys = set()
			for entry in listing._folders():
				path = prefix + names[entry]
				key = _path_key(path)
				wanted[key] = path
				keys.add(key)
			shown[pane] = frozenset(keys)
		check()
		emit(generation, {}, shown)
		scan_folders([path for key, path in wanted.items() if not known(key)], max_files, check, publish)
	except InterruptedError:
		pass
	except (RuntimeError, AttributeError):
		# The delivery is gone: the service was disposed.
		canceled.set()


class DirectorySizeService(PluginService):
	def __init__(self, window, owner):
		super().__init__(window, owner)
		self.settings = dict(DEFAULTS)
		self._initialized = False
		self.enabled = False
		self._active = False
		self._panes = []
		self._callbacks = {}
		self._executor = None
		self._future = None
		self._canceled = Event()
		self._generation = 0
		self._results = {}
		self._result_lock = Lock()
		self._toggle_lock = Lock()
		self._delivery = None
		self._explicit_task = None
		# The folders each pane shows, {pane: keys}, as the latest job found them; a job asked
		# for while one runs, unless a navigation cancels that one.
		self._shown = {}
		self._listings = {}
		self._again = False
		# Panes that navigated and have not loaded the new location's rows yet.
		self._navigated = set()

	def start(self):
		self._start_ui()

	@run_in_main_thread
	def _start_ui(self):
		global _service
		self._active = True
		_service = self
		self._delivery = _Delivery(self._receive, self._finished)
		QApplication.instance().aboutToQuit.connect(self.owner.invalidate)

	@run_in_main_thread
	def on_pane_added(self, pane):
		if not self._active or pane in self._panes:
			return
		self._panes.append(pane)
		if not self._initialized:
			self._initialized = True
			self.settings = settings_snapshot(load_settings(SETTINGS, default={}))
			self.set_enabled(self.settings['enabled'])
			return
		if self.enabled:
			self._attach(pane)
			self.update(cancel=True)

	def _attach(self, pane):
		"""A pane's navigation walks the folders it shows now; a new listing it loads (a
		finished search result, a folder after a change) walks the folders without a size.
		The first listing after a navigation goes first: it stops a walk under way, of the
		other pane's folders, say, which goes on after it."""
		widget = pane._widget
		def rows_loaded():
			if widget.get_listing() is not self._listings.get(pane):
				navigated = pane in self._navigated
				self._navigated.discard(pane)
				self.update(cancel=navigated, first=pane)
		def path_changed():
			self._navigated.add(pane)
			self.update(cancel=True)
		widget.rows_loaded.connect(rows_loaded)
		def disconnect():
			try:
				widget.rows_loaded.disconnect(rows_loaded)
			except (TypeError, RuntimeError):
				pass
		self._callbacks[pane] = (
			pane.on_path_changed(path_changed),
			pane.on_closed(lambda: self._pane_closed(pane)),
			disconnect
		)

	def _pane_closed(self, pane):
		for unsubscribe in self._callbacks.pop(pane, ()):
			unsubscribe()
		self._navigated.discard(pane)
		if pane in self._panes:
			self._panes.remove(pane)
		self.update(cancel=True)

	@run_in_main_thread
	def set_enabled(self, enabled):
		if not self._active or enabled == self.enabled:
			return
		self.enabled = enabled
		if enabled:
			self._panes = [pane for pane in self._panes if not sip.isdeleted(pane._widget)]
			self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='directory-size')
			for pane in self._panes:
				self._attach(pane)
			self.update(cancel=True)
			# '...' at once, where the sizes are being walked.
			self._repaint()
		else:
			self._cancel()
			for pane, callbacks in tuple(self._callbacks.items()):
				for unsubscribe in callbacks:
					unsubscribe()
			self._callbacks.clear()
			self._executor.shutdown(wait=False, cancel_futures=True)
			self._executor = None
			self._shown = {}
			self._navigated = set()
			self._repaint()

	def _repaint(self):
		for pane in self._panes:
			if not sip.isdeleted(pane._widget):
				pane._widget.refresh_files(())

	def _cancel(self):
		self._generation += 1
		self._canceled.set()
		if self._future is not None:
			self._future.cancel()
		self._future = None
		self._again = False
		with self._result_lock:
			self._results.clear()

	@run_in_main_thread
	def restart(self):
		"""Recalculate: every folder the panes show is walked again."""
		self.update(cancel=True, recalculate=True)
		self._repaint()

	@run_in_main_thread
	def update(self, cancel=False, recalculate=False, first=None):
		"""Walk the folders the panes show that have no size yet (Done/FSPaneArch007.md, part
		5), those of the pane `first` first; the sizes of the others stay. `cancel` stops the
		walk under way (a navigation); otherwise a walk under way finishes first."""
		if not self._active or not self.enabled:
			return
		if self._future is not None and not self._future.done():
			if not (cancel or recalculate):
				self._again = True
				return
			self._canceled.set()
		self._again = False
		self._generation += 1
		generation = self._generation
		if recalculate:
			with self._result_lock:
				self._results.clear()
		panes = sorted(self._panes, key=lambda pane: pane is not first)
		job = tuple(filter(None, map(shown_folders, panes)))
		# The listings this job reads: a pane that loads another one asks for a new job.
		self._listings = {item[0]: item[1] for item in job}
		self._canceled = Event()
		finished = self._delivery.finished.emit
		self._future = self._executor.submit(_scan, job, self._known, self.settings['max_files'],
			self._canceled, generation, self._delivery.changed.emit)
		def done(future):
			try:
				finished(generation)
			except (RuntimeError, AttributeError):
				# The delivery is gone: the service was disposed.
				pass
		self._future.add_done_callback(done)

	def _known(self, key):
		with self._result_lock:
			result = self._results.get(key)
		return result is not None and result.complete

	def _receive(self, generation, results, shown):
		if not self._active or not self.owner.active or not self.enabled or generation != self._generation:
			return
		if shown is not None:
			# A value stays while some pane shows its folder.
			self._shown = shown
			keep = frozenset().union(*shown.values())
			with self._result_lock:
				self._results = {key: result for key, result in self._results.items() if key in keep}
		if not results:
			return
		keys = {_path_key(path) for path in results}
		with self._result_lock:
			self._results.update({_path_key(path): result for path, result in results.items()})
		# Repaint, and sort again, the panes that show a changed size: no rescan.
		for pane in self._panes:
			shown_keys = self._shown.get(pane)
			if shown_keys and not shown_keys.isdisjoint(keys) and not sip.isdeleted(pane._widget):
				pane._widget.refresh_files(())

	def _finished(self, generation):
		if generation == self._generation and self._again:
			self.update()

	def result(self, url):
		with self._result_lock:
			return self._results.get(_key(url))

	@run_in_main_thread
	def begin_explicit_calculation(self, paths):
		if not self._active or not self.owner.active:
			return
		task = _DirectorySizeTask(paths, self.settings['max_files'])
		if not self.owner.attach(task.cancel_event.set):
			return
		if self._explicit_task is not None:
			self._explicit_task.cancel_event.set()
		self._explicit_task = task
		text = 'Calculating %s size...' % paths[0] if len(paths) == 1 else \
			'Calculating sizes of %d directories...' % len(paths)
		show_status_message(text)
		return task

	@run_in_main_thread
	def finish_explicit_calculation(self, task):
		self.owner.detach(task.cancel_event.set)
		if self._explicit_task is not task:
			return
		self._explicit_task = None
		if not self._active or not self.owner.active:
			return
		if task.results is not None:
			show_status_message(summary_text(task.paths, task.results), timeout_secs=5)
		elif task.cancel_event.is_set():
			show_status_message('Directory size calculation canceled.', timeout_secs=5)

	def toggle(self):
		with self._toggle_lock:
			if not self._active:
				return
			settings = dict(self.settings, enabled=not self.enabled)
			try:
				save_settings(SETTINGS, settings)
			except (OSError, ValueError) as error:
				show_alert(str(error))
				return
			if not self._active:
				return
			self.settings = settings
			self.set_enabled(settings['enabled'])
			show_status_message('Directory sizes: ' + ('On' if self.enabled else 'Off'), timeout_secs=5)

	@run_in_main_thread
	def dispose(self):
		global _service
		if not self._active:
			return
		self.set_enabled(False)
		self._active = False
		self._panes.clear()
		if _service is self:
			_service = None
		QApplication.instance().aboutToQuit.disconnect(self.owner.invalidate)
		self._delivery.deleteLater()


class ToggleDirectorySizeColumn(ApplicationCommand):
	category = 'View'
	aliases = ('Toggle directory sizes',)
	def is_visible(self):
		return True
	def __call__(self):
		if _service is not None:
			_service.toggle()


class RecalculateDirectorySizes(ApplicationCommand):
	category = 'View'
	def is_visible(self):
		return _service is not None and _service.enabled
	def __call__(self):
		if _service is not None:
			_service.restart()


class SortByDirectorySize(DirectoryPaneCommand):
	category = 'View'
	def is_visible(self):
		return _service is not None and _service.enabled and _has_folder_rows(self.pane.get_path()) and \
			COLUMN in self.pane.get_columns()
	@run_in_main_thread
	def __call__(self):
		if self.is_visible():
			column, ascending = self.pane.get_sort_column()
			self.pane.set_sort_column(COLUMN, not ascending if column == COLUMN else True)


def _has_folder_rows(location):
	"""Folders and search results show folder rows Directory Size reads."""
	return location.startswith('file://') or views.is_view(location)


class ShowDirectorySize(DirectoryPaneCommand):
	category = 'View'
	def is_visible(self):
		return _has_folder_rows(self.pane.get_path())
	def __call__(self):
		service = _service
		if service is None or not service.owner.active:
			return
		urls = self.get_chosen_files()
		if any(views.is_view(url) for url in urls):
			# Rows as the folders the pane shows them for (Done/FSPaneArch007.md, part 5).
			urls = views.targets(urls, self.pane.get_listing())
		paths = []
		for url in urls:
			if url.startswith('file://'):
				path = as_human_readable(url)
				if os.path.isdir(path) or os.path.islink(path) or os.path.isjunction(path):
					paths.append(path)
		if not paths:
			show_status_message('Choose a local directory.', timeout_secs=5)
			return
		# A chosen folder inside another chosen one goes with it: each file counts once.
		task = service.begin_explicit_calculation(tuple(outermost(paths)))
		if task is None:
			return
		try:
			task()
		except Task.Canceled:
			task.cancel_event.set()
		finally:
			service.finish_explicit_calculation(task)


class _DirectorySizeTask(Task):
	def __init__(self, paths, max_files):
		super().__init__('Directory size')
		self.paths = paths
		self.max_files = max_files
		self.cancel_event = Event()
		self.results = None
	def check_canceled(self):
		super().check_canceled()
		if self.cancel_event.is_set():
			raise self.Canceled()
	def __call__(self):
		results = []
		for path in self.paths:
			for result in walk_directory(path, self.max_files, self.check_canceled):
				if result.complete:
					results.append(result)
		self.check_canceled()
		self.results = results


def summary_text(paths, results):
	name = os.path.basename(paths[0]) if len(paths) == 1 else '%d directories' % len(paths)
	known = [result for result in results if result.size_bytes is not None]
	skipped = sum(result.skipped_link for result in results)
	errors = any(result.errors for result in results)
	capped = any(result.capped for result in results)
	if not known:
		return name + (': linked directories skipped' if skipped and not errors else ': size unavailable')
	text = name + ': ' + ('at least ' if errors or capped or skipped else '') + \
		format_size(sum(result.size_bytes for result in known)) + \
		' (%d files)' % sum(result.files for result in known)
	flags = [label for present, label in ((capped, 'file limit'), (errors, 'errors'), (skipped, 'links skipped')) if present]
	return text + (' (partial; ' + ', '.join(flags) + ')' if flags else '')