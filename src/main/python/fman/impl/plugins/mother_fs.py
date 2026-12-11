from fman.impl.journal import Journal, MOVED, REMOVED, describe
from fman.impl.util import filenotfounderror
from fman.url import splitscheme, dirname
from io import UnsupportedOperation
from threading import Lock
import logging

class MotherFileSystem:
	def __init__(self):
		super().__init__()
		# Every change report goes through it (Done/FSPaneArch004.md).
		self.journal = Journal()
		self._children = {}
		self._columns = {}
		# (lower-cased URL, release) of a file a preview holds open, or None (Done/QuickView006.md).
		self._open_file = None
	def add_child(self, scheme, child):
		previous = self._children.get(scheme)
		if previous is not None and previous is not child:
			previous._attach(None)
		child._attach(self.journal)
		self._children[scheme] = child
	def remove_child(self, scheme):
		child = self._children.pop(scheme)
		child._attach(None)
		# Panes in the scheme leave it.
		self.journal.publish(REMOVED, scheme)
	def set_open_file(self, url, release):
		"""Host-internal: `release()` runs before a change to `url` or, for a removal or rename,
		to a folder above it. QuickView holds a shown video open this way; None clears it."""
		self._open_file = None if url is None else (url.rstrip('/').lower(), release)
	def watch(self, url):
		"""A handle that keeps the provider watching `url` until released; bound to the
		provider instance, so a provider registered later for the scheme is unaffected."""
		child, path = self._split(url)
		child._acquire_watch(path)
		return _Watch(child, path)
	def register_column(self, column_name, column):
		self._columns[column_name] = column
	def unregister_column(self, column_name):
		del self._columns[column_name]
	def get_registered_column_names(self):
		return list(self._columns)
	def get_optional_columns(self, names):
		result = []
		for name in dict.fromkeys(names):
			if name in self._columns:
				result.append(self._columns[name])
			else:
				logging.getLogger(__name__).warning('Unknown optional column: %s', name)
		return tuple(result)
	def get_columns(self, url):
		child, path = self._split(url)
		child_get_cols = child.get_default_columns
		column_names = child_get_cols(path)
		try:
			return tuple(self._columns[name] for name in column_names)
		except KeyError as e:
			available_columns = ', '.join(map(repr, self._columns))
			fn_descr = child_get_cols.__qualname__.replace('.', '#') + '(...)'
			message = '%s returned a column that does not exist: %r. ' \
					  'Should have been one of %s.' % \
					  (fn_descr, e.args[0], available_columns)
			raise KeyError(message) from None
	def exists(self, url):
		child, path = self._split(url)
		return child.exists(path)
	def iterdir(self, url):
		child, path = self._split(url)
		return child.iterdir(path)
	def get_snapshot_scanner(self, url, columns):
		if not all(
			callable(getattr(column, 'text', None)) and callable(getattr(column, 'keys', None))
			for column in columns):
			raise TypeError('Pane columns must implement text(listing, index) and keys(listing, ascending)')
		child, path = self._split(url)
		def scan(check):
			from fman.listing import Listing
			listing = child.scan(path, check)
			if not isinstance(listing, Listing) or listing.location != url:
				raise TypeError('Filesystem scan must return a Listing for ' + url)
			return listing
		return scan
	def query(self, url, fs_method_name):
		child, path = self._split(url)
		return getattr(child, fs_method_name)(path)
	def is_dir(self, existing_url):
		return self.query(existing_url, 'is_dir')
	def touch(self, url):
		child, path = self._writable(url)
		child.touch(path)
	def mkdir(self, url):
		child, path = self._writable(url)
		child.mkdir(path)
	def makedirs(self, url, exist_ok=True):
		child, path = self._writable(url)
		child.makedirs(path, exist_ok=exist_ok)
	def move(self, src_url, dst_url):
		"""
		:param dst_url: must be the final destination url, not just the parent
		                directory.
		"""
		src_fs, src_path = self._writable(src_url, removes=True)
		dst_fs, dst_path = self._writable(dst_url)
		try:
			src_fs.move(src_url, dst_url)
		except (UnsupportedOperation, NotImplementedError):
			if src_fs == dst_fs:
				raise
			else:
				# Maybe the destination FS can handle the operation:
				dst_fs.move(src_url, dst_url)
	def prepare_move(self, src_url, dst_url):
		src_fs, src_path = self._writable(src_url, removes=True)
		dst_fs, dst_path = self._writable(dst_url)
		try:
			return src_fs.prepare_move(src_url, dst_url)
		except (UnsupportedOperation, NotImplementedError):
			if src_fs == dst_fs:
				raise
			else:
				# Maybe the destination FS can handle the operation:
				try:
					return dst_fs.prepare_move(src_url, dst_url)
				except Exception as e:
					# Don't show previous UnsupportedOperation in traceback.
					raise e from None
	def rename_no_replace(self, source_url, destination_url):
		from fman.fs import RenameResult
		source_fs, source_path = self._writable(source_url, removes=True)
		destination_fs, destination_path = self._writable(destination_url)
		if source_fs is not destination_fs or dirname(source_url) != dirname(destination_url):
			raise UnsupportedOperation('Rename requires the same filesystem and parent folder.')
		result = source_fs.rename_no_replace(source_url, destination_url)
		if not isinstance(result, RenameResult):
			raise TypeError('rename_no_replace providers must return RenameResult.')
		if not result.changed:
			return result
		warnings = list(result.notification_warnings)
		try:
			failures = source_fs._publish(MOVED, source_path, destination_path)
		except BaseException as error:
			failures = [describe(error)]
		warnings.extend(failures[:16 - len(warnings)])
		return RenameResult(result.source_url, result.destination_url, True, tuple(warnings))
	def move_to_trash(self, url):
		child, path = self._writable(url, removes=True)
		child.move_to_trash(path)
	def prepare_trash(self, url):
		child, path = self._writable(url, removes=True)
		return child.prepare_trash(path)
	def delete(self, url):
		child, path = self._writable(url, removes=True)
		child.delete(path)
	def prepare_delete(self, url):
		child, path = self._writable(url, removes=True)
		return child.prepare_delete(path)
	def resolve(self, url):
		child, path = self._split(url)
		return child.resolve(path)
	def samefile(self, url1, url2):
		fs_1, path_1 = self._split(self.resolve(url1))
		fs_2, path_2 = self._split(self.resolve(url2))
		return fs_1 == fs_2 and fs_1.samefile(path_1, path_2)
	def copy(self, src_url, dst_url):
		src_fs, src_path = self._split(src_url)
		dst_fs, dst_path = self._writable(dst_url)
		try:
			src_fs.copy(src_url, dst_url)
		except (UnsupportedOperation, NotImplementedError):
			if src_fs == dst_fs:
				raise
			else:
				# Maybe the destination FS can handle the operation:
				try:
					dst_fs.copy(src_url, dst_url)
				except Exception as e:
					# Don't show previous UnsupportedOperation in traceback.
					raise e from None
	def prepare_copy(self, src_url, dst_url):
		src_fs, src_path = self._split(src_url)
		dst_fs, dst_path = self._writable(dst_url)
		try:
			return src_fs.prepare_copy(src_url, dst_url)
		except (UnsupportedOperation, NotImplementedError):
			if src_fs == dst_fs:
				raise
			else:
				# Maybe the destination FS can handle the operation:
				try:
					return dst_fs.prepare_copy(src_url, dst_url)
				except Exception as e:
					# Don't show previous UnsupportedOperation in traceback.
					raise e from None
	def clear_cache(self, url):
		child, path = self._split(url)
		child.cache.clear(path)
	def notify_file_added(self, url):
		child, path = self._split(url)
		child.notify_file_added(path)
	def notify_file_changed(self, url):
		child, path = self._split(url)
		child.notify_file_changed(path)
	def notify_file_removed(self, url):
		child, path = self._split(url)
		child.notify_file_removed(path)
	def notify_file_moved(self, source_url, destination_url):
		source_fs, source_path = self._split(source_url)
		destination_fs, destination_path = self._split(destination_url)
		if source_fs is not destination_fs:
			raise ValueError('A move between file systems is reported as a removal and an addition.')
		source_fs.notify_file_moved(source_path, destination_path)
	def _split(self, url):
		scheme, path = splitscheme(url)
		try:
			child = self._children[scheme]
		except KeyError:
			raise filenotfounderror(url)
		return child, path
	def _writable(self, url, removes=False):
		"""Like _split(...), but refuses a read-only file system before any provider runs.
		`removes`: `url` is renamed, moved or deleted, so a file open below it is released too."""
		child, path = self._split(url)
		message = getattr(child, 'read_only_message', '')
		if message and isinstance(message, str):
			raise UnsupportedOperation(message)
		held = self._open_file
		if held is not None:
			changed = url.rstrip('/').lower()
			if held[0] == changed or (removes and held[0].startswith(changed + '/')):
				held[1]()
		return child, path

class _Watch:
	def __init__(self, child, path):
		self._child, self._path = child, path
		self._lock = Lock()
		self._released = False
	def release(self):
		"""Once; later calls do nothing."""
		with self._lock:
			if self._released:
				return
			self._released = True
		self._child._release_watch(self._path)
