from fman import Task
from fman.impl.fs_cache import Cache
from fman.impl.journal import ADDED, CHANGED, MOVED, REMOVED, describe
from fman.impl.util.path import parent
from fman.url import basename, normalize
from functools import wraps
from threading import Lock
from dataclasses import dataclass

import logging


@dataclass(frozen=True, slots=True)
class RenameResult:
	source_url: str
	destination_url: str
	changed: bool
	notification_warnings: tuple = ()

	def __post_init__(self):
		if not isinstance(self.source_url, str) or not isinstance(self.destination_url, str) or type(self.changed) is not bool:
			raise TypeError('RenameResult requires URL strings and a boolean outcome.')
		warnings = tuple(self.notification_warnings)
		if len(warnings) > 16 or any(not isinstance(message, str) or len(message) > 512 for message in warnings):
			raise ValueError('Rename warnings must be at most 16 strings of 512 characters.')
		object.__setattr__(self, 'notification_warnings', warnings)


def rename_no_replace(source_url, destination_url):
	return _get_mother_fs().rename_no_replace(source_url, destination_url)

def exists(url):
	return _get_mother_fs().exists(url)

def touch(url):
	_get_mother_fs().touch(url)

def mkdir(url):
	_get_mother_fs().mkdir(url)

def makedirs(url, exist_ok=False):
	_get_mother_fs().makedirs(url, exist_ok=exist_ok)

def is_dir(existing_url):
	return _get_mother_fs().is_dir(existing_url)

def move(src_url, dst_url):
	_get_mother_fs().move(src_url, dst_url)

def prepare_move(src_url, dst_url):
	return _get_mother_fs().prepare_move(src_url, dst_url)

def move_to_trash(url):
	_get_mother_fs().move_to_trash(url)

def prepare_trash(url):
	return _get_mother_fs().prepare_trash(url)

def delete(url):
	_get_mother_fs().delete(url)

def prepare_delete(url):
	return _get_mother_fs().prepare_delete(url)

def samefile(url1, url2):
	return _get_mother_fs().samefile(url1, url2)

def copy(src_url, dst_url):
	_get_mother_fs().copy(src_url, dst_url)

def prepare_copy(src_url, dst_url):
	return _get_mother_fs().prepare_copy(src_url, dst_url)

def iterdir(url):
	return _get_mother_fs().iterdir(url)

def query(url, fs_method_name):
	return _get_mother_fs().query(url, fs_method_name)

def resolve(url):
	return _get_mother_fs().resolve(url)

def notify_file_added(url):
	_get_mother_fs().notify_file_added(url)

def notify_file_changed(url):
	_get_mother_fs().notify_file_changed(url)

def notify_file_removed(url):
	_get_mother_fs().notify_file_removed(url)

def notify_file_moved(source_url, destination_url):
	_get_mother_fs().notify_file_moved(source_url, destination_url)

class FileSystem:

	scheme = ''
	# Non-empty for a read-only file system: fman refuses every change with it.
	read_only_message = ''

	def __init__(self):
		self.cache = Cache()
		# Set by MotherFileSystem while the provider is registered (Done/FSPaneArch004.md).
		self._journal = None
		self._watches = {}
		self._watches_lock = Lock()
	def get_default_columns(self, path):
		return 'core.Name',
	def scan(self, path, check_canceled):
		raise NotImplementedError('Filesystem providers must implement scan(path, check_canceled)')
	def name(self, path):
		"""
		Displayed by the Name column.
		"""
		return path.rsplit('/', 1)[-1]
	def is_dir(self, existing_path):
		"""
		N.B.: Should raise FileNotFoundError if the given path does not exist.
		This is unlike Python's isdir(...), which returns False.
		"""
		return False
	def exists(self, path):
		try:
			self.is_dir(path)
		except FileNotFoundError:
			return False
		return True
	def resolve(self, path):
		if not self.exists(path):
			raise FileNotFoundError(self.scheme + path)
		return normalize(self.scheme + path)
	def watch(self, path):
		pass
	def unwatch(self, path):
		pass
	def notify_file_added(self, path):
		self._publish(ADDED, path)
	def notify_file_removed(self, path):
		self._publish(REMOVED, path)
	def notify_file_changed(self, path):
		"""Report an entry that changed, or a folder whose entries changed in ways not
		reported one by one."""
		self._publish(CHANGED, path)
	def notify_file_moved(self, source_path, destination_path):
		self._publish(MOVED, source_path, destination_path)
	def _publish(self, kind, path, destination=None):
		"""Observers must not read metadata cached before the change. Returns the
		failures of subscribers (fman.impl.journal.Journal.publish). A failure to clear
		the paths clears the whole cache: the change is reported either way."""
		failures = []
		try:
			self.cache.clear(path)
			if destination is not None:
				self.cache.clear(destination)
		except Exception as error:
			self.cache.clear('')
			failures.append(describe(error))
			logging.getLogger(__name__).warning('Clearing cached metadata failed: %s', failures[0])
		journal = self._journal
		if journal is not None:
			failures += journal.publish(kind, self.scheme + path,
				None if destination is None else self.scheme + destination)
		return failures
	def _attach(self, journal):
		"""The journal to publish to while registered, or None (MotherFileSystem). A
		method, so it also reaches a provider through the plug-in wrapper."""
		self._journal = journal
	def samefile(self, path1, path2):
		return self.resolve(path1) == self.resolve(path2)
	def makedirs(self, path, exist_ok=True):
		# Copied / adapted from pathlib.Path#mkdir(...).
		try:
			self.mkdir(path)
		except FileExistsError:
			if not exist_ok or not self.is_dir(path):
				raise
		except FileNotFoundError:
			self.makedirs(parent(path))
			self.mkdir(path)
	def mkdir(self, path):
		"""
		Should raise FileExistsError if `path` already exists. If `path` is in
		a directory that does not yet exist, should raise a FileNotFoundError.
		"""
		raise self._operation_not_implemented()
	def delete(self, path):
		raise self._operation_not_implemented()
	def prepare_delete(self, path):
		if self.delete.__func__ is FileSystem.delete:
			# Does not implement #delete(...):
			raise self._operation_not_implemented()
		return [Task(
			'Deleting ' + path.rsplit('/', 1)[-1],
			fn=self.delete, args=(path,), size=1
		)]
	def move_to_trash(self, path):
		raise self._operation_not_implemented()
	def prepare_trash(self, path):
		if self.move_to_trash.__func__ is FileSystem.move_to_trash:
			# Does not implement #move_to_trash(...):
			raise self._operation_not_implemented()
		return [Task(
			'Deleting ' + path.rsplit('/', 1)[-1],
			fn=self.move_to_trash, args=(path,), size=1
		)]
	def touch(self, path):
		raise self._operation_not_implemented()
	def copy(self, src_url, dst_url):
		raise self._operation_not_implemented()
	def prepare_copy(self, src_url, dst_url):
		if self.copy.__func__ is FileSystem.copy:
			# Does not implement #copy(...):
			raise self._operation_not_implemented()
		return [Task(
			'Copying ' + basename(src_url),
			fn=self.copy, args=(src_url, dst_url)
		)]
	def move(self, src_url, dst_url):
		raise self._operation_not_implemented()
	def rename_no_replace(self, source_url, destination_url):
		raise self._operation_not_implemented()
	def prepare_move(self, src_url, dst_url):
		if self.move.__func__ is FileSystem.move:
			# Does not implement #move(...):
			raise self._operation_not_implemented()
		return [Task(
			'Moving ' + basename(src_url),
			fn=self.move, args=(src_url, dst_url)
		)]
	def _operation_not_implemented(self):
		message = self.__class__.__name__ + ' does not implement this function.'
		return NotImplementedError(message)
	def _acquire_watch(self, path):
		"""watch(path) for the first holder of `path`; a failure leaves no holder."""
		with self._watches_lock:
			count = self._watches.get(path, 0)
			if not count:
				self.watch(path)
			self._watches[path] = count + 1
	def _release_watch(self, path):
		"""unwatch(path) when the last holder of `path` releases it."""
		with self._watches_lock:
			count = self._watches.pop(path) - 1
			if count:
				self._watches[path] = count
			else:
				self.unwatch(path)

def cached(fs_method):
	@wraps(fs_method)
	def wrapper(self, path):
		cache_key = fs_method.__name__
		return self.cache.query(path, cache_key, lambda: fs_method(self, path))
	return wrapper

class Column:
	keys_depend_on_external_data = True

	@classmethod
	def get_qualified_name(cls): # For internal use
		return cls.__module__ + '.' + cls.__name__
	def text(self, listing, index):
		raise NotImplementedError('Pane columns must implement text(listing, index) without I/O')
	def keys(self, listing, ascending):
		raise NotImplementedError('Pane columns must implement keys(listing, ascending)')
	def order(self, listing, ascending):
		"""Optional: every entry index once, sorted for this direction, or None to sort by keys()."""
		return None
	@property
	def display_name(self):
		return self.__class__.__name__

def _get_mother_fs():
	from fman.impl.application_context import get_application_context
	return get_application_context().mother_fs