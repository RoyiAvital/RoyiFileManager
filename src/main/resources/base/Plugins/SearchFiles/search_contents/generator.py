"""Contents for the Search Strip (Done/FSPaneArch005.md): `rg` into a generated view.

On a folder, `rg` walks it. On items (a view's or a folder's shown or selected
entries), the targets go as paths relative to the root, in batches of at most
24,000 UTF-16 units, 4 at a time. Extensions narrow a walk with `--iglob`;
since a whitelist lets hidden files through (rg still prunes hidden folders),
the host drops them, and applies `name:` to each matched file's name. Explicit
files pass the same filters in the host before `rg` gets them, hidden ones too.
Below My Computer (Done/FindFiles003.md) there is no folder: the items and the
paths `rg` reports are absolute, and `rg` runs without a working folder.
"""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from fman.impl.search_query import is_sensitive
from fman.impl.views import MY_COMPUTER
from itertools import chain
from search_files.engine import COMMAND_UNITS, data_bytes, glob_to_regex, make_hit, records, resolve_engine

import json
import ntpath
import os
import re
import stat
import subprocess

MAX_FILE_LINES = 200
MAX_FILE_BYTES = 50 * 1024 * 1024
PARALLEL = 4


class Full(Exception):
	"""The view holds its maximum of rows."""


class ContentsGenerator:
	kind = 'contents'

	def run(self, request, sink):
		search = Search(request, sink)
		if request.items is not None:
			search.items(request.items)
		elif search.computer:
			raise ValueError('A search result of My Computer has no folder: search its shown or selected items.')
		else:
			search.walk(['.'])


class Search:
	def __init__(self, request, sink):
		self.root, self.options, self.sink = request.root, request.options, sink
		# Below My Computer (Done/FindFiles003.md) the items and the paths rg reports are
		# absolute, and rg has no working folder.
		self.computer = self.root == MY_COMPUTER
		if not self.computer and not os.path.isdir(self.root):
			raise ValueError('The folder is missing or cannot be read: ' + self.root)
		pattern = self.options.get('pattern', '')
		if not pattern:
			raise ValueError('Enter the text to search for.')
		self.lines = self.options.get('rows', 'lines') == 'lines'
		self.extensions = tuple(value.lower() for value in self.options.get('ext', ()))
		self.name = _name_filter(self.options.get('name'))
		self.exclusions = tuple(re.compile(glob_to_regex(value), re.I | re.S).fullmatch
			for value in self.options.get('exclude', ()))
		self.engine = resolve_engine()
		self.base = self._base(pattern)
		self.full = False
		self._hidden = {}

	def _base(self, pattern):
		options = self.options
		mode = options.get('mode', 'literal')
		case = options.get('case', 'smart')
		result = [self.engine, '--no-config', '--no-ignore', '--no-follow', '--no-mmap', '--crlf', '--line-buffered',
			'--max-filesize', str(MAX_FILE_BYTES), '--encoding', options.get('encoding', 'auto')]
		result.append('--case-sensitive' if is_sensitive(pattern, case) else '--ignore-case')
		if self.lines:
			result.extend(('--json', '--line-number', '--max-count', str(MAX_FILE_LINES)))
		else:
			result.extend(('--files-with-matches', '--null'))
		if mode == 'literal':
			result.append('--fixed-strings')
		elif mode == 'glob':
			pattern = glob_to_regex(pattern, substring=True)
		return result + ['-e', pattern]

	def _walk_arguments(self):
		result = []
		for extension in self.extensions:
			result.extend(('--iglob', '*.' + extension))
		for exclusion in self.options.get('exclude', ()):
			result.extend(('--iglob', '!' + exclusion))
		depth = self.options.get('depth') or (None if self.options.get('recursive', True) else 1)
		if depth is not None:
			result.extend(('--max-depth', str(depth)))
		return result

	def walk(self, folders):
		self._read(self.base + self._walk_arguments() + ['--'] + list(folders))

	def items(self, items):
		folders, files = [], []
		for relative, is_dir, size in items:
			(folders if is_dir else files).append((relative, size))
		# A folder or file inside a chosen folder is searched with that folder, once.
		folders = _outermost(folder for folder, size in folders)
		chosen = tuple(folder + '\\' for folder in folders)
		batches = chain(self._batches(self.base + self._walk_arguments() + ['--'], folders),
			self._batches(self.base + ['--threads', '2', '--max-depth', '0', '--'], self._files(files, chosen), explicit=True))
		# Each batch starts as soon as it is packed, with at most PARALLEL running.
		with ThreadPoolExecutor(PARALLEL, thread_name_prefix='view-rg') as pool:
			running = deque()
			for arguments, explicit in batches:
				if len(running) >= PARALLEL:
					running.popleft().result()
				if self.full:
					break
				running.append(pool.submit(self._read, arguments, explicit))
			while running:
				running.popleft().result()

	def _files(self, files, chosen):
		"""The explicit files to search: not inside a chosen folder, passing the filters, and
		not over MAX_FILE_BYTES. `-` goes as `.\\-`: alone, rg reads it as its input."""
		for relative, size in files:
			self.sink.check()
			if relative.startswith(chosen) or not self._wanted(relative):
				continue
			if size is None:
				size = _file_size(os.path.join(self.root, relative))
			if size is None or size > MAX_FILE_BYTES:
				self.sink.skip('skipped')
				continue
			yield '.\\-' if relative == '-' else relative

	def _batches(self, prefix, paths, explicit=False):
		"""(`prefix` with as many of `paths` as fit 24,000 UTF-16 units, `explicit`) per batch;
		a path that fits no batch is skipped. A command line is the arguments, each quoted
		alone, joined by spaces: each path adds its quoted length and a space."""
		base, batch = _units(prefix), []
		used = base
		for path in paths:
			self.sink.check()
			try:
				units = 1 + _units([path])
			except UnicodeEncodeError:
				# An unpaired surrogate: rg could not report this name exactly either.
				self.sink.skip('unreadable')
				continue
			if base + units > COMMAND_UNITS:
				self.sink.skip('skipped')
				continue
			if batch and used + units > COMMAND_UNITS:
				yield prefix + batch, explicit
				batch, used = [], base
			batch.append(path)
			used += units
		if batch:
			yield prefix + batch, explicit

	def _wanted(self, relative):
		"""An explicit file passes `ext:`, `not:` and `name:` as a walk would pass it."""
		name = relative.rsplit('\\', 1)[-1]
		if self.extensions and not any(name.lower().endswith('.' + extension) for extension in self.extensions):
			return False
		if any(exclusion(name) or exclusion(relative) for exclusion in self.exclusions):
			return False
		return self.name is None or bool(self.name(name))

	def _visible(self, relative):
		"""A file `rg` matched: drop a hidden one its whitelist let through, and apply name:."""
		name = relative.rsplit('\\', 1)[-1]
		if self.name is not None and not self.name(name):
			return False
		if not self.extensions:
			return True
		hidden = self._hidden.get(relative)
		if hidden is None:
			hidden = name.startswith('.') or _hidden_attribute(os.path.join(self.root, relative))
			self._hidden[relative] = hidden
		return not hidden

	def _read(self, arguments, explicit=False):
		"""Run `rg` and add its rows. `explicit`: the paths are files, filtered already;
		otherwise `rg` walked folders, and the hidden files its whitelist let through go."""
		if self.full:
			return
		if _units(arguments) > COMMAND_UNITS:
			raise ValueError('The search command exceeds 24,000 UTF-16 units.')
		child = self.sink.spawn(arguments, cwd=self.root or None)
		received = False
		try:
			if self.lines:
				pending = {}
				for record in records(child.stdout):
					self.sink.check()
					received = True
					self._line_record(json.loads(record), pending, explicit)
			else:
				for record in records(child.stdout, b'\x00', 131072):
					self.sink.check()
					received = True
					relative = self._reported(record.decode('utf-8', errors='replace'))
					if self._readable(relative) and (explicit or self._visible(relative)) and not self.sink.add(relative):
						raise Full()
		except Full:
			self.full = True
			child.kill()
		except BaseException:
			# Its output is no longer read: rg would wait on a full pipe, and finish() on rg.
			child.kill()
			raise
		finally:
			code, error = child.finish()
		self.sink.check()
		if code not in (0, 1) and not self.full:
			if not received:
				raise OSError(error or 'rg exited with code %d.' % code)
			self.sink.warn(error or 'rg exited with code %d.' % code)

	def _readable(self, relative):
		if '\ufffd' in relative:
			# rg prints an unpaired surrogate as U+FFFD: the name cannot be read exactly.
			self.sink.skip('unreadable')
			return False
		return True

	def _reported(self, path):
		"""A path rg reported, as its row's path: relative to the root it ran in; below My
		Computer absolute, where the sink refuses any other."""
		return path.replace('/', '\\') if self.computer else _relative(path)

	def _line_record(self, message, pending, explicit=False):
		kind, data = message['type'], message['data']
		if kind not in ('begin', 'match', 'end'):
			return
		path = data_bytes(data['path'])
		if kind == 'begin':
			pending[path] = []
		elif kind == 'match':
			if path in pending:
				# Below My Computer a hit is checked against its own drive.
				root = ntpath.splitdrive(os.fsdecode(path))[0] + '\\' if self.computer else self.root
				pending[path].append(make_hit(root, data))
		else:
			hits = pending.pop(path, ())
			# A binary file's matches end with its binary offset: they are not text lines.
			if not hits or data.get('binary_offset') is not None:
				return
			relative = self._reported(hits[0].path if self.computer else hits[0].relative_path)
			if not self._readable(relative) or not (explicit or self._visible(relative)):
				return
			for hit in hits:
				if not self.sink.add_line(relative, hit.line, hit.snippet, hit.spans):
					raise Full()


def _relative(path):
	"""A path `rg` reported, relative to the root it ran in; one outside it is refused."""
	path = path.replace('/', '\\')
	path = path[2:] if path.startswith('.\\') else path
	if not path or path.startswith('\\') or ntpath.splitdrive(path)[0] or '..' in path.split('\\'):
		raise ValueError('Search result is outside the captured root.')
	return path


def _units(arguments):
	"""The UTF-16 length of the command line of `arguments`."""
	return len(subprocess.list2cmdline(arguments).encode('utf-16-le')) // 2


def _outermost(folders):
	"""The folders not inside another of them, each once, in their order. Compared as
	spelled, as Core compares (Done/FSPaneArch006.md): items of one listing spell a folder
	one way, and lower() would make `K` and the Kelvin sign two spellings of one folder."""
	folders = [folder.rstrip('\\') for folder in folders]
	keys = set(folders)
	result, seen = [], set()
	for folder in folders:
		parts = folder.split('\\')
		if folder in seen or any('\\'.join(parts[:depth]) in keys for depth in range(1, len(parts))):
			continue
		seen.add(folder)
		result.append(folder)
	return result


def _name_filter(name):
	if name is None:
		return None
	kind, text = name
	if kind == 'regex':
		return re.compile(text, re.I).search
	return re.compile(glob_to_regex(text), re.I | re.S).fullmatch


def _file_size(path):
	try:
		info = os.stat(path)
	except OSError:
		return None
	return info.st_size if stat.S_ISREG(info.st_mode) else None


def _hidden_attribute(path):
	try:
		return bool(os.stat(path, follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)
	except OSError:
		return True


GENERATOR = ContentsGenerator()
