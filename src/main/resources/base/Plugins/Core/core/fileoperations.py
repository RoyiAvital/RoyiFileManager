from fman import Task, YES, NO, YES_TO_ALL, NO_TO_ALL, ABORT, OK
from fman.url import basename, join, dirname, splitscheme, relpath, \
	as_human_readable
from pathlib import Path
from stat import S_ISREG

import fman.fs
import os

_REPORTED_ERRORS = 10
_REPORTED_ERROR_LENGTH = 200

def _describe_error(error):
	# Providers may wrap the OS error, e.g. FileExistsError(path) from WinError 183.
	for candidate in (error, error.__cause__):
		strerror = getattr(candidate, 'strerror', None)
		if strerror:
			return strerror[0].lower() + strerror[1:]
	return error.__class__.__name__

def without_descendants(files):
	"""`files` without those inside another of them, in order. Compared exactly: NTFS tells
	some names apart that str.lower() folds together (the Kelvin sign, U+212A, and `K`), and a
	file wrongly taken as inside a chosen folder would be silently left out."""
	chosen = set(files)
	result = []
	for url in files:
		parent, current = dirname(url), url
		while parent != current:
			if parent in chosen:
				break
			parent, current = dirname(parent), parent
		else:
			result.append(url)
	return result

class FileTreeOperation(Task):
	def __init__(
		self, descr_verb, files, dest_dir, dest_name=None, fs=fman.fs, kinds=None
	):
		if dest_name and len(files) > 1:
			raise ValueError(
				'Destination name can only be given when there is one file.'
			)
		super().__init__(self._get_title(descr_verb, files))
		# Search-result targets {url: Kind}, confirmed by the user: each is read again when it
		# is prepared, and skipped if it changed since (Done/FSPaneArch006.md).
		self._kinds = kinds or {}
		# A file inside a chosen folder comes with the folder: transfer it once. Only files
		# from a search result cannot be inside each other: no path walk for them.
		if not self._kinds or any(kind is None or kind.is_dir for kind in self._kinds.values()):
			files = without_descendants(files)
		self._files = files
		self._dest_dir = dest_dir
		self._descr_verb = descr_verb
		self._dest_name = dest_name
		self._fs = fs
		# A relative destination is relative to the first file's folder.
		self._src_dir = dirname(files[0])
		# Each chosen file or folder lands directly in the destination, whatever folder it
		# comes from and in whichever order (Plan/FSPaneArch007.md F19).
		self._tops = frozenset(files)
		self._tasks = []
		self._destination_task = None
		self._num_files = 0
		self._override_all = None
		self._ignore_exceptions = False
		self._skipped_errors = 0
		self._suppressed_errors = 0
		self._skipped_examples = []
		self._ancestor_identities = {}
		self._resolved = {}
		# Tasks that take further items of one batch, e.g. the Extract of an archive.
		self._open_batches = {}
	def _prepare_transfer(self, src, dest):
		raise NotImplementedError()
	def _can_transfer_samefile(self):
		raise NotImplementedError()
	def _does_postprocess_directory(self):
		return False
	def _postprocess_directory(self, src_dir_path):
		return None
	def __call__(self):
		try:
			self._prepare_and_transfer()
		except Task.Canceled:
			self._report_skipped_errors()
			raise
		self._report_skipped_errors()
	def _prepare_and_transfer(self):
		self.set_text('Gathering files...')
		try:
			gathered = self._gather_files()
		except OSError as error:
			self.show_alert(str(error), OK, OK)
			return
		finally:
			self._ancestor_identities.clear()
			self._resolved.clear()
			self._open_batches.clear()
		if not gathered or self._tasks == [self._destination_task]:
			return
		self.set_size(sum(task.get_size() for task in self._tasks))
		for i, task in enumerate(self._iter(self._tasks)):
			is_last = i == len(self._tasks) - 1
			progress_before = self.get_progress()
			try:
				self.run(task)
			except (OSError, IOError) as e:
				if task is self._destination_task:
					self.show_alert('Could not create the destination folder %s (%s).' %
						(as_human_readable(self._get_dest_dir_url()), _describe_error(e)), OK, OK)
					# Nothing was transferred; this stays the batch's only alert.
					self._suppressed_errors = 0
					return
				title = task.get_title()
				message = 'Error ' + (title[0].lower() + title[1:])
				if not self._handle_exception(message, is_last, e):
					break
				self.set_progress(progress_before + task.get_size())
	def _gather_files(self):
		dest_dir_url = self._get_dest_dir_url()
		self._destination_task = Task(
			'Preparing ' + basename(dest_dir_url), fn=self._fs.makedirs,
			 args=(dest_dir_url,), kwargs={'exist_ok': True}
		)
		self._enqueue([self._destination_task])
		for i, src in enumerate(self._iter(self._files)):
			is_last = i == len(self._files) - 1
			dest = self._get_dest_url(src)
			kind = self._kinds.get(src)
			if kind is not None:
				from fman.impl.views import changed
				# Read again now, uncached: the prompt for the destination may have waited long.
				reason = changed(src, kind)
				if reason is not None:
					self._suppressed_errors += 1
					self._record_skipped('%s %s.' % (as_human_readable(src), reason))
					continue
				is_dir = kind.is_dir
			else:
				try:
					is_dir = self._fs.is_dir(src)
				except OSError as e:
					error_message = 'Could not %s %s' % \
									(self._descr_verb, as_human_readable(src))
					if self._handle_exception(error_message, is_last, e):
						continue
					return False
			destination_exists = self._fs.exists(dest)
			if self._contains_destination(src, dest, is_dir, destination_exists):
				if src != dest and self._can_transfer_samefile():
					try:
						is_samefile = self._fs.samefile(src, dest)
					except OSError:
						is_samefile = False
					if is_samefile:
						self._enqueue(self._prepare_transfer(src, dest))
						continue
				self.show_alert(
					"You cannot %s a file to itself." % self._descr_verb
				)
				return False
			if is_dir:
				if destination_exists:
					if not self._merge_directory(src):
						return False
				else:
					self._enqueue(self._prepare_transfer(src, dest))
			else:
				if destination_exists:
					should_overwrite = self._should_overwrite(dest)
					if should_overwrite == NO:
						continue
					elif should_overwrite == ABORT:
						return False
					else:
						assert should_overwrite == YES, should_overwrite
				self._enqueue(self._prepare_transfer(src, dest))
		return True
	def _contains_destination(self, source, destination, is_dir, destination_exists):
		if source == destination:
			return True
		if splitscheme(source)[0] == splitscheme(destination)[0] == 'file://':
			try:
				source_path, destination_path = as_human_readable(source), as_human_readable(destination)
				metadata = os.stat(source_path) if is_dir else os.lstat(source_path)
				identity = metadata.st_dev, metadata.st_ino
				if not all(identity):
					return self._is_parent(source, destination)
				if not is_dir and (not S_ISREG(metadata.st_mode) or getattr(metadata, 'st_reparse_tag', 0) & 0x20000000):
					return self._is_parent(source, destination)
				if destination_exists:
					target = os.stat(destination_path)
					if not target.st_dev or not target.st_ino:
						return self._is_parent(source, destination)
					if identity == (target.st_dev, target.st_ino):
						return True
				if not is_dir:
					return False
				parent = os.path.dirname(destination_path)
				if parent not in self._ancestor_identities:
					paths = set()
					for start in (Path(parent).absolute(), Path(parent).resolve(strict=False)):
						paths.update((start, *start.parents))
					identities = set()
					for path in paths:
						self.check_canceled()
						try:
							ancestor = path.stat()
						except FileNotFoundError:
							continue
						if not ancestor.st_dev or not ancestor.st_ino:
							identities = None
							break
						identities.add((ancestor.st_dev, ancestor.st_ino))
					self._ancestor_identities[parent] = identities
				identities = self._ancestor_identities[parent]
				if identities is not None:
					return identity in identities
			except OSError:
				pass
		return self._is_parent(source, destination)
	def _is_parent(self, source, destination):
		"""Whether `destination` is `source` or inside it. Each URL is resolved once per operation."""
		resolved = self._resolve(source)
		if resolved is None:
			return False
		scheme = splitscheme(resolved)[0]
		url = destination
		while True:
			target = self._resolve(url)
			# samefile(...) is only true within one file system.
			if target is not None and splitscheme(target)[0] == scheme:
				if target == resolved:
					return True
				try:
					if self._fs.samefile(target, resolved):
						return True
				except FileNotFoundError:
					pass
			parent_url = dirname(url)
			if parent_url == url:
				return False
			url = parent_url
	def _resolve(self, url):
		try:
			return self._resolved[url]
		except KeyError:
			pass
		try:
			result = self._fs.resolve(url)
		except FileNotFoundError:
			result = None
		self._resolved[url] = result
		return result
	def _merge_directory(self, src):
		for url in (src, self._get_dest_url(src)):
			if splitscheme(url)[0] == 'file://':
				path = as_human_readable(url)
				if os.path.islink(path) or os.path.isjunction(path):
					raise OSError('Cannot merge through a directory link: ' + path)
		for file_name in self._iter(self._fs.iterdir(src)):
			file_url = join(src, file_name)
			try:
				src_is_dir = self._fs.is_dir(file_url)
			except OSError:
				src_is_dir = False
			dst = self._get_dest_url(file_url)
			if src_is_dir:
				try:
					dst_is_dir = self._fs.is_dir(dst)
				except OSError:
					dst_is_dir = False
				if dst_is_dir:
					if not self._merge_directory(file_url):
						return False
				else:
					self._enqueue(self._prepare_transfer(file_url, dst))
			else:
				if self._fs.exists(dst):
					should_overwrite = self._should_overwrite(dst)
					if should_overwrite == NO:
						continue
					elif should_overwrite == ABORT:
						return False
					else:
						assert should_overwrite == YES, \
							should_overwrite
				self._enqueue(self._prepare_transfer(file_url, dst))
		if self._does_postprocess_directory():
			# Post-process the parent directories bottom-up. For Move, this
			# ensures that each directory is empty when post-processing.
			self._enqueue([self._postprocess_directory(src)])
		return True
	def _should_overwrite(self, file_url):
		if self._override_all is None:
			choice = self.show_alert(
				"%s exists. Do you want to overwrite it?" % basename(file_url),
				YES | NO | YES_TO_ALL | NO_TO_ALL | ABORT, YES
			)
			if choice & YES:
				return YES
			elif choice & NO:
				return NO
			elif choice & YES_TO_ALL:
				self._override_all = True
			elif choice & NO_TO_ALL:
				self._override_all = False
			else:
				assert choice & ABORT, choice
				return ABORT
		return YES if self._override_all else NO
	def _enqueue(self, tasks):
		for task in self._iter(tasks):
			if task.get_size() > 0:
				self._num_files += 1
				self.set_text(
					'Preparing to {} {:,} files.'
						.format(self._descr_verb, self._num_files)
				)
			batch = getattr(task, 'batch_key', None)
			if batch is not None:
				open_task = self._open_batches.get(batch)
				if open_task is not None and open_task.absorb(task):
					continue
				self._open_batches[batch] = task
			self._tasks.append(task)
	def _handle_exception(self, message, is_last, exc):
		failure = '%s (%s).' % (message, _describe_error(exc))
		if self._ignore_exceptions:
			self._suppressed_errors += 1
			self._record_skipped(failure)
			return True
		if is_last:
			buttons = OK
			default_button = OK
			message = failure
		else:
			buttons = YES | YES_TO_ALL | ABORT
			default_button = YES
			message = failure + ' Do you want to continue?'
		choice = self.show_alert(message, buttons, default_button)
		if is_last:
			proceed = choice & OK
		else:
			if choice & YES_TO_ALL:
				self._ignore_exceptions = True
			proceed = choice & YES or choice & YES_TO_ALL
		if proceed:
			self._record_skipped(failure)
		return proceed
	def _record_skipped(self, failure):
		self._skipped_errors += 1
		if len(self._skipped_examples) < _REPORTED_ERRORS:
			if len(failure) > _REPORTED_ERROR_LENGTH:
				# Elide the middle: the file name and cause are at the end.
				half = _REPORTED_ERROR_LENGTH // 2
				failure = failure[:half - 1] + '\u2026' + failure[-half:]
			self._skipped_examples.append(failure)
	def _report_skipped_errors(self):
		# Errors shown individually need no repeat; only report silently skipped ones.
		if not self._suppressed_errors:
			return
		self._suppressed_errors = 0
		count = self._skipped_errors
		lines = list(self._skipped_examples)
		if count > len(lines):
			lines.append('... and {:,} more.'.format(count - len(lines)))
		self.show_alert('{}: {:,} {} skipped.\n\n{}'.format(
			self.get_title(), count, 'error was' if count == 1 else 'errors were',
			'\n'.join(lines)
		), OK, OK)
	def _get_dest_dir_url(self):
		try:
			splitscheme(self._dest_dir)
		except ValueError as not_a_url:
			is_url = False
		else:
			is_url = True
		return self._dest_dir if is_url else join(self._src_dir, self._dest_dir)
	def _get_dest_url(self, src_file):
		"""Where `src_file`, a chosen file or folder or an entry inside a chosen folder, lands."""
		top = src_file
		while top not in self._tops:
			parent = dirname(top)
			if parent == top:
				top = src_file
				break
			top = parent
		name = self._dest_name or basename(top)
		rest = '' if top == src_file else relpath(src_file, top)
		return join(self._get_dest_dir_url(), name, rest)
	def _iter(self, iterable):
		for item in iterable:
			self.check_canceled()
			yield item
	def _get_title(self, descr_verb, files):
		verb = descr_verb.capitalize()
		result = (verb[:-1] if verb.endswith('e') else verb) + 'ing '
		if len(files) == 1:
			result += basename(files[0])
		else:
			result += '{:,} files'.format(len(files))
		return result

class CopyFiles(FileTreeOperation):
	def __init__(self, *super_args, **super_kwargs):
		super().__init__('copy', *super_args, **super_kwargs)
	def _can_transfer_samefile(self):
		# Can never copy to the same file.
		return False
	def _prepare_transfer(self, src, dest):
		return self._fs.prepare_copy(src, dest)

class MoveFiles(FileTreeOperation):
	def __init__(self, *super_args, **super_kwargs):
		super().__init__('move', *super_args, **super_kwargs)
	def _can_transfer_samefile(self):
		# May be able to move to the same file on case insensitive file systems.
		# Consider a/ and A/: They are the "same" file yet it does make sense to
		# rename one to the other.
		return True
	def _prepare_transfer(self, src, dest):
		return self._fs.prepare_move(src, dest)
	def _does_postprocess_directory(self):
		return True
	def _postprocess_directory(self, src_dir_path):
		return Task(
			'Postprocessing ' + basename(src_dir_path),
			fn=self._do_postprocess_directory, args=(src_dir_path,)
		)
	def _do_postprocess_directory(self, src_dir_path):
		if self._is_empty(src_dir_path):
			try:
				self._fs.delete(src_dir_path)
			except OSError:
				pass
	def _is_empty(self, dir_url):
		try:
			next(iter(self._fs.iterdir(dir_url)))
		except StopIteration:
			return True
		return False