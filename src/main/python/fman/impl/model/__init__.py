from fman.impl.journal import GONE, concerns
from fman.impl.util.qt.thread import run_in_main_thread
from fman.impl.util.url import is_pardir
from fman.url import dirname, splitscheme
from PyQt5.QtCore import pyqtSignal, QIdentityProxyModel, Qt
from threading import Thread

import errno
import sip


def _discard(observation):
	"""Close an unused ScanObservation off Qt, as releasing its watch may block."""
	if observation is not None:
		Thread(target=observation.close, daemon=True).start()

class SortedFileSystemModel(QIdentityProxyModel):

	location_changed = pyqtSignal(str)
	location_loaded = pyqtSignal(str)
	all_rows_loaded = pyqtSignal()
	file_renamed = pyqtSignal(str, str)
	files_dropped = pyqtSignal(list, str, bool)
	sort_order_changed = pyqtSignal(int, int)
	transaction_ended = pyqtSignal()
	files_changed = pyqtSignal()
	snapshot_about_to_commit = pyqtSignal()
	snapshot_committed = pyqtSignal(object)
	_snapshot_ready = pyqtSignal(object, object, object)
	_location_gone = pyqtSignal(str, object)

	def __init__(self, parent, fs, null_location):
		super().__init__(parent)
		self._fs = fs
		self._null_location = null_location
		self._filters = []
		self._navigation_request = None
		self._location_generation = 0
		# The shown location as (url, url.lower(), the generation that showed it): the
		# only state the journal subscriber reads on a reporting thread.
		self._watched = (null_location, null_location.lower(), 0)
		# (shown generation, navigation generation) of the latest leave (_leave).
		self._leaving = None
		# Navigation (Done/FSPaneArch007.md, part 1): the location the newest navigation goes
		# to while it loads, as (generation, URL); and the count of navigations no ordered key
		# (Go Up, Open, Back, Forward) began, which makes keys pressed before them stale.
		self._target = None
		self.outside_navigations = 0
		# (generation, the last view) of an address the newest navigation made into views,
		# until they show: a navigation that ends without showing them removes them.
		self._address_views = None
		self._closed = False
		self._extra_columns = {}
		self._default_columns = ()
		# Set by the file view; forwarded to each ListingModel (R05 row map).
		self.snapshot_state_provider = None
		from fman.impl.model.listing import LatestJobs
		self._snapshot_scans = LatestJobs(capacity=2)
		self._snapshot_refreshes = LatestJobs()
		self._snapshot_views = LatestJobs(cooperative=True)
		self._snapshot_icons = None
		self._snapshot_badges = None
		self._snapshot_ready.connect(self._finish_snapshot_navigation, Qt.QueuedConnection)
		self._location_gone.connect(self._leave, Qt.QueuedConnection)
		self.destroyed.connect(self._snapshot_scans.close)
		self.destroyed.connect(self._snapshot_refreshes.close)
		self.destroyed.connect(self._snapshot_views.close)
		self.set_location(null_location)
		self._fs.journal.subscribe(self._on_record)
	def set_location(
		self, url, sort_column='', ascending=True, callback=None, onerror=None, generation=None
	):
		"""`generation`: a navigation already begun on Qt (_leave), else a new one begins. A
		navigation of an ordered key that another navigation made stale does nothing."""
		from fman.impl.navigation import current_request, ordered_stamp
		request = current_request()
		if generation is None:
			generation = self._begin_navigation(request, url, ordered_stamp())
			if generation is None:
				return
		if request and not request.active:
			request.cancel()
			return
		if callback is None:
			callback = lambda: None
		if onerror is None:
			def onerror(*_):
				raise
		error_urls = {url}
		try:
			while True:
				try:
					self._set_location(url, sort_column, ascending, callback, request, generation, onerror)
					break
				except Exception as e:
					url = onerror(e, url)
					if url in error_urls:
						raise
					error_urls.add(url)
		except BaseException:
			self._settle_target(generation)
			raise
	@run_in_main_thread
	def _begin_navigation(self, request, url=None, stamp=None):
		"""The new navigation's generation; None when the model is closed, or when an ordered
		key's navigation (`stamp`, see fman.impl.navigation.ordered) is stale."""
		if self._closed:
			if request:
				request.cancel()
			return None
		if stamp is None:
			self.outside_navigations += 1
		elif stamp != self.outside_navigations:
			return None
		self._snapshot_scans.cancel()
		if self._navigation_request and self._navigation_request is not request:
			self._navigation_request.cancel()
		self._navigation_request = request
		self._drop_address_views()
		self._location_generation += 1
		self._target = self._location_generation, url
		return self._location_generation
	@run_in_main_thread
	def _settle_target(self, generation):
		"""The navigation of `generation` ended without showing: it has no target any more,
		and the views of an address it made go."""
		if self._target is not None and self._target[0] == generation:
			self._target = None
		self._drop_address_views(generation)
	@run_in_main_thread
	def _made_address_views(self, generation, url):
		"""The navigation of `generation` made an address into views, `url` the last."""
		self._drop_address_views()
		self._address_views = generation, url
		if generation != self._location_generation:
			self._drop_address_views()
	def _drop_address_views(self, generation=None):
		"""Qt thread: remove the views of an address that the navigation of `generation` (any,
		when None) made and did not show."""
		if self._address_views is not None and generation in (None, self._address_views[0]):
			from fman.impl.views import discard_unshown
			url, self._address_views = self._address_views[1], None
			discard_unshown(url)
	def get_target_location(self):
		"""Where the newest navigation goes while it loads, else the location shown: relative
		navigation (Go Up) starts there (CodeReview008 F15). A navigation whose request ended
		(it timed out, or its window closed) goes nowhere. Qt thread."""
		target, request = self._target, self._navigation_request
		if request is not None and not request.active:
			return self.get_location()
		if target is not None and target[1] and not target[1].startswith('search://'):
			return target[1]
		return self.get_location()
	def _set_location(self, url, sort_column, ascending, callback, request=None, generation=None, onerror=None):
		if self._closed:
			return
		if url.startswith('search://'):
			# An address becomes its views; the pane shows the last (Done/FSPaneArch007.md, part 3).
			from fman.impl.views import open_address
			url = open_address(url)
			self._made_address_views(generation, url)
		try:
			url_resolved = self._fs.resolve(url)
		except FileNotFoundError:
			raise
		except OSError as e:
			if e.errno == errno.ENOENT:
				raise
			# For example: On Windows, Path(...).resolve()'ing on a directory
			# in a Cryptomator mapped drive gives:
			# 	OSError: [WinError 1] Incorrect function
			# But we can still list the dir's contents and do everything else
			# that's required. So ignore the error and continue:
			url_resolved = url
		if splitscheme(url_resolved)[0] != splitscheme(url)[0]:
			# In general, we do not want to simply rewrite the URL to its
			# resolved form. This is for instance because we don't want to
			# rewrite C:\Windows\System32 -> ...\SysWOW64. However, if the
			# file system changes, we do need to follow the rewrite to support
			# cases such as zip:/// resolving to file:///.
			url = url_resolved
		old_model = self.sourceModel()
		if old_model:
			if url == old_model.get_location() and request is None:
				self._settle_target(generation)
				callback()
				return
		columns = self._fs.get_columns(url)
		sort_col_index = 0
		if sort_column:
			column_names = [col.get_qualified_name() for col in columns]
			try:
				sort_col_index = column_names.index(sort_column)
			except ValueError:
				pass
		scanner = self._fs.get_snapshot_scanner(url, columns)
		if old_model is None and url == self._null_location:
			from fman.listing import Listing
			self._set_location_main(url, columns, sort_col_index, ascending, callback,
				request, generation, listing=Listing.create(url, ()), scanner=scanner)
			return
		self._prepare_snapshot_navigation(url, columns, sort_col_index,
			ascending, callback, request, generation, scanner, onerror)
	@run_in_main_thread
	def _prepare_snapshot_navigation(self, url, columns, sort_index, ascending,
		callback, request, generation, scanner, onerror):
		if generation != self._location_generation:
			return
		# The navigation goes to the resolved URL (zip:// of a plain folder becomes file://).
		self._target = generation, url
		if request:
			request.started = True
		if not all(callable(getattr(column, method, None))
			for column in self._with_extra_columns(url, columns) for method in ('text', 'keys')):
			raise TypeError('Pane columns must implement snapshot text and keys methods')
		arguments = url, columns, sort_index, ascending, callback, request, generation, scanner, onerror
		observations = []
		def close_observation():
			for observation in observations:
				observation.close()
		def work(check):
			from fman.impl.model.listing import ScanObservation
			if request and not request.begin_initialization():
				from fman.impl.model.listing import Canceled
				raise Canceled()
			try:
				observation = ScanObservation(self._fs, url)
				observations.append(observation)
				listing = scanner(check)
				return listing, observation
			except BaseException:
				close_observation()
				raise
			finally:
				if request:
					request.end_initialization()
		def deliver(result, error):
			try:
				self._snapshot_ready.emit(arguments, result, error)
			except RuntimeError:
				close_observation()
		self._snapshot_scans.submit(work, deliver, close_observation)
	def _finish_snapshot_navigation(self, arguments, result, error):
		url, columns, sort_index, ascending, callback, request, generation, scanner, onerror = arguments
		listing, observation = result if result is not None else (None, None)
		if self._closed or generation != self._location_generation or request and not request.active:
			_discard(observation)
			return
		if error is not None:
			self._settle_target(generation)
			if request:
				request.fail(error)
			else:
				try:
					if onerror:
						try:
							raise error
						except Exception:
							fallback = onerror(error, url)
						if fallback and fallback != url:
							self.set_location(fallback, callback=callback, onerror=onerror)
							return
					else:
						raise error
				except Exception as failure:
					import sys
					sys.excepthook(type(failure), failure, failure.__traceback__)
			return
		self._set_location_main(url, columns, sort_index, ascending, callback,
			request, generation, listing=listing, scanner=scanner,
			observation=observation)
	@run_in_main_thread
	def _set_location_main(
		self, url, columns, sort_col_index, ascending, callback, request=None, generation=None,
		listing=None, scanner=None, observation=None
	):
		if generation is not None and generation != self._location_generation:
			if request:
				request.cancel()
			_discard(observation)
			return
		if request and not request.active:
			request.cancel()
			_discard(observation)
			return
		if self._address_views is not None and self._address_views[0] == generation:
			# Shown: the address's views are the pane's now.
			self._address_views = None
		self._settle_target(generation)
		self._default_columns = tuple(columns)
		columns = self._with_extra_columns(url, columns)
		old_model = self.sourceModel()
		if old_model:
			old_model.shutdown()
			self._disconnect_signals(old_model)
		from fman.impl.model.entry_badges import EntryBadgeProber
		from fman.impl.model.listing import ListingModel
		from fman.impl.model.listing_icons import ListingIcons
		if self._snapshot_icons is None:
			self._snapshot_icons = ListingIcons(self)
		if self._snapshot_badges is None:
			self._snapshot_badges = EntryBadgeProber(self)
		else:
			self._snapshot_badges.invalidate()
		new_model = ListingModel(self._fs, url, columns, scanner,
			self._snapshot_refreshes, self._snapshot_views, sort_col_index,
			ascending, self._filters, listing, self._snapshot_icons, observation,
			self._snapshot_badges)
		if request:
			request.started = True
			new_model._navigation_request = request
			original_callback = callback
			def callback():
				if request.active and generation == self._location_generation:
					try:
						original_callback()
					except Exception as error:
						request.fail(error)
					else:
						request.finish('success')
				else:
					request.cancel()
		self.setSourceModel(new_model)
		self._connect_signals(new_model)
		self._watched = (url, url.lower(), self._location_generation)
		self.location_changed.emit(url)
		if url.startswith('view://'):
			# A search result that never ran, or whose rows expired, runs now that it shows.
			from fman.impl.views import REGISTRY, split
			REGISTRY.shown(split(url)[0])
		order = Qt.AscendingOrder if ascending else Qt.DescendingOrder
		self.sort_order_changed.emit(sort_col_index, order)
		# Start model at the very end to ensure the above signals, in particular
		# location_changed, are processed beforehand. The motivation for this is
		# that the FilterBar relies on this signal to clear its filter. If we
		# start the model before the FilterBar has had a chance to do this, then
		# the model may start loading files with the wrong filter.
		new_model.start(callback)
	def _with_extra_columns(self, url, defaults, extra_columns=None):
		names = [column.get_qualified_name() for column in defaults]
		extra_names = []
		for schemes in (self._extra_columns if extra_columns is None else extra_columns).values():
			for name in schemes.get(splitscheme(url)[0], ()):
				if name not in names and name not in extra_names:
					extra_names.append(name)
		return tuple(defaults) + (self._fs.get_optional_columns(extra_names) if extra_names else ())
	def set_extra_columns(self, owner, schemes, sort_column, ascending, callback):
		if self._extra_columns.get(owner, {}) == schemes:
			return False
		proposed = dict(self._extra_columns)
		if schemes:
			proposed[owner] = schemes
		else:
			proposed.pop(owner, None)
		url = self.get_location()
		columns = self._with_extra_columns(url, self._default_columns, proposed)
		if not all(callable(getattr(column, method, None))
			for column in columns for method in ('text', 'keys')):
			raise TypeError('Pane columns must implement snapshot text and keys methods')
		self._extra_columns = proposed
		if columns == tuple(self.get_columns()):
			return False
		names = [column.get_qualified_name() for column in columns]
		if sort_column not in names:
			sort_column, ascending = 'core.Name', True
		sort_index = names.index(sort_column) if sort_column in names else 0
		self.sourceModel().set_columns(columns, sort_index, ascending, callback)
		return True
	def refresh_files(self, urls):
		self.sourceModel().refresh_files(tuple(urls))
	def shutdown(self):
		if self._closed:
			return
		self._closed = True
		self._location_generation += 1
		if self._navigation_request:
			self._navigation_request.cancel()
		self._snapshot_scans.close()
		self._snapshot_refreshes.close()
		self._snapshot_views.close()
		if self._snapshot_icons is not None:
			self._snapshot_icons.close()
		if self._snapshot_badges is not None:
			self._snapshot_badges.close()
		self.sourceModel().shutdown()
		self._fs.journal.unsubscribe(self._on_record)
	def setSourceModel(self, model):
		# Without this call, #sourceModel() sometimes returns None on Arch:
		sip.transferto(model, None)
		super().setSourceModel(model)
	def get_location(self):
		return self.sourceModel().get_location()
	def get_columns(self):
		return self.sourceModel().get_columns()
	def get_status_entries(self, selected_urls):
		return self.sourceModel().get_status_entries(selected_urls)
	def reload(self):
		self.sourceModel().reload()
	def sort(self, column, order=Qt.AscendingOrder):
		self.sourceModel().sort(column, order)
	@run_in_main_thread
	def add_filter(self, filter_):
		owner = getattr(filter_, '__self__', None)
		if not (
			callable(getattr(filter_, 'snapshot_filter', None)) or
			callable(getattr(owner, 'snapshot_filter', None))):
			raise TypeError('Pane filters must supply snapshot_filter() returning a listing predicate')
		self._filters.append(filter_)
		self.sourceModel().add_filter(filter_)
	@run_in_main_thread
	def remove_filter(self, filter_):
		self._filters.remove(filter_)
		self.sourceModel().remove_filter(filter_)
	def url(self, index):
		return self.sourceModel().url(self.mapToSource(index))
	def urls_for_rows(self, rows):
		return self.sourceModel().urls_for_rows(rows)
	def find(self, url):
		return self.mapFromSource(self.sourceModel().find(url))
	def find_rows(self, urls):
		# An identity proxy: source rows are its rows.
		return self.sourceModel().find_rows(urls)
	def _on_record(self, record):
		# On the reporting thread: reads only the immutable snapshot of the shown location.
		location, key, generation = self._watched
		if concerns(record, location, key) is GONE:
			try:
				self._location_gone.emit(record.url, generation)
			except RuntimeError:
				pass # Qt object already deleted
	def _on_location_disappeared(self, url):
		self._leave(url, self._watched[2])
	def _leave(self, url, generation):
		"""The location `generation` showed, or a folder above it, is gone: go to the nearest
		existing folder above. The navigation begins here, on Qt, so a later one replaces
		it; one per shown location until another navigation replaces it."""
		location, _key, shown = self._watched
		if self._closed or generation != shown or not is_pardir(url, location) \
			or self._leaving == (shown, self._location_generation):
			return
		navigation = self._begin_navigation(None)
		if navigation is not None:
			self._leaving = shown, navigation
			Thread(target=self._go_up, args=(url, navigation), daemon=True).start()
	def _go_up(self, url, generation):
		# On a worker: resolving a folder can block (an offline share).
		def onerror(error, failed):
			# In a perfect world, would like to only handle FileNotFoundError here. But
			# on a network share, listing a parent we have no access to can raise a
			# PermissionError, for example. So go up on any OSError, at worst to null://.
			if not isinstance(error, OSError):
				raise error
			parent = dirname(failed)
			return self._null_location if parent == failed else parent
		target = dirname(url)
		try:
			self.set_location(self._null_location if target == url else target, onerror=onerror,
				generation=generation)
		except RuntimeError:
			if not sip.isdeleted(self):
				raise
	def _connect_signals(self, model):
		# Would prefer signal.connect(self.signal.emit) here. But PyQt doesn't
		# support it. So we need Python wrappers "_emit_...":
		model.location_loaded.connect(self._emit_location_loaded)
		model.all_rows_loaded.connect(self._emit_all_rows_loaded)
		model.files_changed.connect(self._emit_files_changed)
		model.location_disappeared.connect(self._on_location_disappeared)
		model.file_renamed.connect(self._emit_file_renamed)
		model.files_dropped.connect(self._emit_files_dropped)
		model.sort_order_changed.connect(self._emit_sort_order_changed)
		model.transaction_ended.add_callback(self._emit_transaction_ended)
		model.about_to_commit.connect(self.snapshot_about_to_commit)
		model.committed.connect(self.snapshot_committed)
		model.state_provider = self._request_snapshot_state
	def _request_snapshot_state(self):
		provider = self.snapshot_state_provider
		return provider() if provider is not None else None
	def _disconnect_signals(self, model):
		# Would prefer signal.disconnect(self.signal.emit) here. But PyQt
		# doesn't support it. So we need Python wrappers "_emit_...":
		model.location_loaded.disconnect(self._emit_location_loaded)
		model.all_rows_loaded.disconnect(self._emit_all_rows_loaded)
		model.files_changed.disconnect(self._emit_files_changed)
		model.location_disappeared.disconnect(self._on_location_disappeared)
		model.file_renamed.disconnect(self._emit_file_renamed)
		model.files_dropped.disconnect(self._emit_files_dropped)
		model.sort_order_changed.disconnect(self._emit_sort_order_changed)
		model.transaction_ended.remove_callback(self._emit_transaction_ended)
		model.about_to_commit.disconnect(self.snapshot_about_to_commit)
		model.committed.disconnect(self.snapshot_committed)
		model.state_provider = None
	def _emit_location_loaded(self, location):
		self.location_loaded.emit(location)
	def _emit_all_rows_loaded(self):
		self.all_rows_loaded.emit()
	def _emit_files_changed(self):
		if self.sender() is self.sourceModel():
			self.files_changed.emit()
	def _emit_file_renamed(self, old, new):
		self.file_renamed.emit(old, new)
	def _emit_files_dropped(self, urls, dest, is_copy):
		self.files_dropped.emit(urls, dest, is_copy)
	def _emit_sort_order_changed(self, column, order):
		self.sort_order_changed.emit(column, order)
	def _emit_transaction_ended(self):
		self.transaction_ended.emit()
	def __str__(self):
		return '<%s: %s>' % (self.__class__.__name__, self.get_location())