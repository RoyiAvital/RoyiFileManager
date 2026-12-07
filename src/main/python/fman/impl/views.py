"""Generated views (Done/FSPaneArch005.md): search results as pane locations, `view://<n>`.

A generator, registered by its plug-in (Names by fd, Contents by rg), fills a
view's rows on a run's thread. The pane shows the view's latest immutable
listing, which ViewFileSystem.scan returns, and reloads when the run publishes
a newer one. Rows are addressed as `view://<n>/<key>`; resolve() maps a row to
its target file.

Row keys are slash-free: the path relative to the view's root with `\\` written
as `|`, and `:<line>` for a matching line (Windows names hold neither). The
display name (label) is the relative path, so the Filter Bar matches it, and a
row's target is the view's root joined to it: a view's root never changes.
"""

from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from threading import Event, Lock, Thread, Timer, local
from time import monotonic, perf_counter, sleep

import os
import stat
import struct
import subprocess

from fman.fs import Column, FileSystem
from fman.impl.model.listing import TableField
from fman.impl.native import _items
from fman.listing import Listing
from fman.url import as_human_readable, as_url, splitscheme

SCHEME = 'view://'
MAX_ROWS = 1_000_000
RETAINED_ROWS = 4_000_000
# A running view no pane shows for this long stops (Ctrl+Enter's transfer happens within it).
LEAVE_GRACE = .5
# Publication (Done/GeneratedViews001.md): the first FIRST_ROWS rows after FIRST_PUBLISH,
# which fill the pane at once; then at most every PUBLISH_INTERVAL, and at the end. Each
# publication rebuilds the table and resets the pane's model, so a subsecond search
# publishes twice.
FIRST_PUBLISH = .05
FIRST_ROWS = 512
PUBLISH_INTERVAL = 1.0
# The publisher checks every TICK; every FIRST_TICK until it first publishes, so the first
# rows don't wait a whole TICK more when they arrive just after FIRST_PUBLISH.
TICK = .05
FIRST_TICK = .01
# Metadata: os.stat reads ~350,000 files a second in one folder on 4 threads; the kernel
# call is the limit, so more threads barely help. While the tool runs, one chunk is read
# at a time, so its output keeps the GIL; after it, the rows of a folder holding
# DENSE_ROWS of them are read with one native scan of it (200,000 files: ~95 ms with the
# name join, against ~600 ms).
STAT_THREADS = 4
STAT_CHUNK = 2048
DENSE_ROWS = 1024
# Junctions and symbolic links, followed as Core's folder scan follows them.
LINK_TAGS = (0xA0000003, 0xA000000C)
# Workers hand the GIL over (Pace) after this much work, and loop over rows a PIECE at a
# time. Measured: the pane's longest stall fell from 45-49 to 14-16 ms on 200,000 rows.
YIELD_AFTER = .0013
PIECE = 1024
ERROR_HEAD_BYTES = 1024
READ_ONLY = 'Search results are read-only for now. Copy (F5) works; move, rename or delete the files in their folder.'

RUNNING, COMPLETE, STOPPED, LIMITED, ERROR, EXPIRED = 'running', 'complete', 'stopped', 'limited', 'error', 'expired'
NAMES, LINES, FILES = 'names', 'lines', 'files'
LINE_COLUMN, TEXT_COLUMN = 'fman.impl.views.Line', 'fman.impl.views.Text'


class Stopped(Exception):
	"""A run was stopped: by Stop, by a newer run of its view or by leaving it."""


@dataclass(frozen=True)
class Step:
	"""What a view ran: the generator `kind` ('names' or 'contents'), the strip's
	`query` line and `state` (pattern mode, case and toggles, as sorted pairs),
	the `scope` ('folder', 'shown', 'selected' or 'other'), the `options` the
	generator reads (sorted pairs) and the `rows` it makes (names, lines or files)."""
	kind: str
	query: str
	scope: str = 'folder'
	options: tuple = ()
	state: tuple = ()
	rows: str = NAMES

	@property
	def label(self):
		text = self.query.strip()
		return ('fd ' if self.kind == 'names' else 'rg ') + (text or '(all)')


class Capture:
	"""Shown or selected entries of a listing, taken on the Qt thread; a run's thread
	expands them into the items a step searches (relative path, is_dir, size) and, when
	selected, into their keys. The items are kept while the strip that took them is open
	(it reruns as you type), then released. Equal only to itself."""

	def __init__(self, listing, entries, root, selected=False):
		self.listing, self.entries, self.root, self.selected = listing, entries, root, selected
		self._lock = Lock()
		self._items = self._keys = None
		self._released = False

	def items(self, check=None):
		with self._lock:
			if self._items is not None:
				return self._items
			items = items_of(self.listing, self.entries, self.root, check)
			if not self._released:
				self._items = items
			return items

	def release(self):
		with self._lock:
			self._items, self._released = None, True

	def keys(self):
		with self._lock:
			if self._keys is None:
				names = self.listing.names
				self._keys = tuple(names[entry] for entry in self.entries)
			return self._keys


@dataclass(frozen=True)
class Input:
	"""A step's input, captured when its scope was chosen. `root` is an absolute
	folder; it is searched when the input has neither `items` ((relative path,
	is_dir, size) per item) nor a `capture` of them. A rerun recomputes the items
	from `source` (the input location) with its Filter Bar text and hidden-files
	setting (shown items) or the selected keys."""
	root: str
	items: tuple | None = None
	source: str = ''
	filter_text: str = ''
	hidden_shown: bool = True
	keys: tuple | None = None
	capture: Capture | None = None

	@property
	def searches_items(self):
		return self.items is not None or self.capture is not None

	def item_list(self, check=None):
		"""The items, expanded from the capture on first use (a run's thread)."""
		return self.capture.items(check) if self.items is None and self.capture is not None else self.items

	def selected_keys(self):
		if self.keys is None and self.capture is not None and self.capture.selected:
			return self.capture.keys()
		return self.keys


@dataclass(frozen=True)
class Request:
	"""What a generator gets: the root folder, the options and the items (or None)."""
	root: str
	options: dict
	items: tuple | None = None


@dataclass
class View:
	number: int
	step: Step
	input: Input
	parent: str
	origin: tuple = ('', None)  # the parent's Filter Bar text and cursor URL, restored by Go Up
	status: str = RUNNING
	notes: tuple = ()
	listing: Listing | None = None
	kept: bool = False
	sort: tuple | None = None
	run: object = None
	watched: int = 0
	discarded: bool = False
	created: float = field(default_factory=monotonic)

	@property
	def location(self):
		return SCHEME + str(self.number)


_generators = {}


def register_generator(generator):
	"""Make `generator` (with `kind` and `run(request, sink)`) the one for its kind."""
	_generators[generator.kind] = generator


def unregister_generator(generator):
	if _generators.get(generator.kind) is generator:
		del _generators[generator.kind]


def get_generator(kind):
	return _generators.get(kind)


def is_view(url):
	return isinstance(url, str) and url.startswith(SCHEME)


def split(url_or_path):
	"""(view number, row key) of a `view://` URL or path; the key is '' for the view."""
	path = splitscheme(url_or_path)[1] if is_view(url_or_path) else url_or_path
	number, _, key = path.partition('/')
	try:
		return int(number), key
	except ValueError:
		raise FileNotFoundError(SCHEME + path) from None


def row_key(relative, line=None):
	key = relative.replace('/', '\\').replace('\\', '|')
	return key if line is None else '%s:%d' % (key, line)


def _identity(key):
	# Views live for the session, so the session's string hash is a stable identity.
	return struct.pack('<qq', hash(key), 1)


_stat_pool = None
_stat_pool_lock = Lock()


def _stat_executor():
	global _stat_pool
	with _stat_pool_lock:
		if _stat_pool is None:
			_stat_pool = ThreadPoolExecutor(STAT_THREADS, thread_name_prefix='view-metadata')
		return _stat_pool


def _metadata(paths, follow):
	"""(is_dir, size, mtime_ns, attributes) per path, or None; a broken link reads as itself."""
	result = []
	for path in paths:
		try:
			try:
				info = os.stat(path, follow_symlinks=follow)
			except FileNotFoundError:
				if not follow:
					raise
				info = os.stat(path, follow_symlinks=False)
		except OSError:
			result.append(None)
			continue
		attributes = getattr(info, 'st_file_attributes', 0)
		directory = stat.S_ISDIR(info.st_mode) or bool(attributes & stat.FILE_ATTRIBUTE_DIRECTORY)
		result.append((directory, None if directory else info.st_size, info.st_mtime_ns, attributes))
	return result


def _scan(folder, follow, check):
	"""A local folder's entries with their metadata from Core's native scan; None where
	it does not apply (UNC, FAT, ...) or the folder cannot be read. Links are followed
	only when `follow`."""
	if folder.startswith('\\\\') or not os.path.isabs(folder):
		return None
	try:
		result = _items.scan('\\\\?\\' + os.path.abspath(folder), os.path.join(folder, ''),
			LINK_TAGS if follow else (), check, None)
	except OSError:
		return None
	if result is None:
		return None
	scope, table = result
	return Listing._from_table('', scope, table)


class Child:
	"""A tool process of a run: stdout is the caller's; stderr is read here, its head kept."""

	def __init__(self, arguments, cwd, stdin):
		self.process = subprocess.Popen(arguments, cwd=cwd, shell=False, bufsize=0,
			stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
			stdout=subprocess.PIPE, stderr=subprocess.PIPE,
			creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
		self.stdout = self.process.stdout
		self.head = bytearray()
		self.error_lines = 0
		self._errors = Thread(target=self._read_errors, daemon=True)
		self._errors.start()
		self._writer = None
		if stdin is not None:
			self._writer = Thread(target=self._write, args=(stdin,), daemon=True)
			self._writer.start()

	def _read_errors(self):
		try:
			while chunk := self.process.stderr.read(65536):
				self.head.extend(chunk[:max(0, ERROR_HEAD_BYTES - len(self.head))])
				self.error_lines += chunk.count(b'\n') or 1
		except (OSError, ValueError):
			pass

	def _write(self, data):
		try:
			self.process.stdin.write(data)
		except OSError:
			pass
		finally:
			try:
				self.process.stdin.close()
			except OSError:
				pass

	def kill(self):
		try:
			self.process.kill()
		except OSError:
			pass

	def finish(self):
		"""Wait for the process; (exit code, the first error line)."""
		code = self.process.wait()
		self._errors.join()
		if self._writer is not None:
			self._writer.join()
		for stream in (self.process.stdout, self.process.stderr):
			try:
				stream.close()
			except OSError:
				pass
		lines = [line.strip() for line in bytes(self.head).decode('utf-8', 'replace').splitlines() if line.strip()]
		return code, lines[0] if lines else ''


class Pace:
	"""Makes a worker hand the GIL over: after YIELD_AFTER of work it sleeps 1 ms, so the Qt
	thread, which takes the GIL back at every call into Python while it paints, gets it.
	A bare release (sleep(0)) does not hand it over (Done/FSPaneArch002.md R04); per thread."""

	def __init__(self):
		self._local = local()

	def __call__(self):
		now = perf_counter()
		deadline = getattr(self._local, 'deadline', None)
		if deadline is None:
			self._local.deadline = now + YIELD_AFTER
		elif now >= deadline:
			sleep(.001)
			self._local.deadline = perf_counter() + YIELD_AFTER


class Sink:
	"""A run's rows: generators add them (from any thread), the run publishes them.
	Rows keep only their key and relative path; the target is the root joined to it."""

	def __init__(self, run, root, follow):
		self._run, self._follow = run, follow
		self.root = root
		self._prefix = os.path.join(root, '')
		self._lock = Lock()
		self.pace = Pace()
		self.keys, self.labels = [], []
		# Whether some label is not its key (a nested path or a line): flat results need no labels column.
		self._labelled = False
		self.lines, self.texts, self.spans = [], [], []
		self.is_dir, self.sizes, self.mtimes, self.attributes = [], [], [], []
		self._identities = bytearray()
		self._seen = set()
		self._chunks = []  # (rows, future) of os.stat reads not yet applied
		self._submitted = 0  # the rows before it are read or being read
		self._settling = False
		self._line_rows = False
		self.limit = MAX_ROWS
		self.limit_reason = 'Limit of {:,} rows reached'.format(MAX_ROWS)
		self.limited = ''
		self.notes = {}
		self.warning = ''

	def check(self):
		"""Raises Stopped once the run stopped; generators call it per record, which also
		hands the GIL over now and then."""
		self._run.check()
		self.pace()

	def spawn(self, arguments, cwd=None, stdin=None):
		"""Start a tool process the run kills when it stops."""
		return self._run.spawn(arguments, cwd, stdin)

	def add(self, relative, is_dir=None):
		"""A path relative to the root; its metadata is read here. False once the view is full."""
		return self.add_paths((relative,), is_dir)

	def add_paths(self, relatives, is_dir=None):
		"""Paths relative to the root, in one step; False once the view is full."""
		self._run.check()
		if not relatives:
			return True
		# Whole-batch string operations keep this thread's GIL time short.
		labels = '\0'.join(relatives)
		if '/' in labels:
			labels = labels.replace('/', '\\')
		nested = '\\' in labels
		if nested:
			batch = dict(zip(labels.replace('\\', '|').split('\0'), labels.split('\0')))
		else:
			batch = dict.fromkeys(labels.split('\0'))
		with self._lock:
			seen = self._seen
			fresh = list(batch) if seen.isdisjoint(batch) else [key for key in batch if key not in seen]
			room = self.limit - len(self.keys)
			full = len(fresh) > room
			if full:
				del fresh[room:]
				self.limited = self.limit_reason
			if fresh:
				count = len(fresh)
				seen.update(fresh)
				self.keys += fresh
				self.labels += [batch[key] for key in fresh] if nested else fresh
				self._labelled = self._labelled or nested
				self.is_dir += [bool(is_dir)] * count
				self.sizes += [None] * count
				self.mtimes += [None] * count
				self.attributes += [0] * count
				values = [1] * (2 * count)
				values[0::2] = map(hash, fresh)
				self._identities += struct.pack('<%dq' % (2 * count), *values)
			self._feed()
		self.pace()
		return not full

	def add_line(self, relative, line, text, spans=()):
		"""A matching line: its file (relative to the root), number, text and match spans in it."""
		self._run.check()
		relative = relative.replace('/', '\\')
		with self._lock:
			accepted = self._accept('%s:%d' % (relative.replace('\\', '|'), line))
			if not accepted:
				return accepted is not None
			self._line_rows = self._labelled = True
			self.labels.append(relative)
			self.lines.append(line)
			self.texts.append(text)
			self.spans.append(';'.join('%d-%d' % span for span in spans))
			self.is_dir.append(False)
			self.sizes.append(None)
			self.mtimes.append(None)
			self.attributes.append(0)
		self.pace()
		return True

	def _accept(self, key):
		# Under the lock: True for a new row, False for a repeated key, None once the view is full.
		if key in self._seen:
			return False
		if len(self.keys) >= self.limit:
			self.limited = self.limit_reason
			return None
		self._seen.add(key)
		self.keys.append(key)
		self._identities += _identity(key)
		return True

	def skip(self, kind, count=1):
		"""Count rows left out: 'unreadable' (names not read exactly) or 'skipped' items."""
		with self._lock:
			self.notes[kind] = self.notes.get(kind, 0) + count

	def warn(self, message):
		"""A tool's error that left the result incomplete; the first one is kept."""
		with self._lock:
			if not self.warning:
				self.warning = message

	def _feed(self):
		# Under the lock: while the tool runs, os.stat one chunk of new rows at a time, so
		# the tool's output keeps the GIL; settle() reads the rest after it.
		start, end = self._submitted, len(self.keys)
		if self._line_rows or self._settling or start == end or \
				any(not future.done() for rows, future in self._chunks):
			return
		self._submitted = min(end, start + STAT_CHUNK)
		self._submit(range(start, self._submitted))

	def _submit(self, rows):
		# Under the lock: os.stat the rows (indices) on the shared pool.
		prefix, labels = self._prefix, self.labels
		paths = [prefix + labels[row] for row in rows]
		self._chunks.append((rows, _stat_executor().submit(_metadata, paths, self._follow)))

	def feed(self):
		with self._lock:
			self._feed()

	def count(self):
		with self._lock:
			return len(self.keys)

	def settle(self):
		"""After the tool's output, read the metadata of every row left, while the run keeps
		publishing: the rows of a folder holding DENSE_ROWS of them with one native scan of
		it, joined by name a piece at a time; the others with os.stat on the pool."""
		with self._lock:
			self._settling = True
			start, end = self._submitted, len(self.keys)
			self._submitted = end
			line_rows = self._line_rows
		if start < end and not line_rows:
			groups = self._by_folder(start, end)
			sparse = []
			for rows in groups.values():
				if len(rows) < DENSE_ROWS:
					sparse += rows
					if len(sparse) >= STAT_CHUNK:
						self._submit_rows(sparse)
						sparse = []
			self._submit_rows(sparse)
			for folder, rows in groups.items():
				if len(rows) >= DENSE_ROWS:
					self._submit_rows(self._join(folder, rows))
		with self._lock:
			pending = [future for rows, future in self._chunks]
		while pending:
			self._run.check()
			pending = wait(pending, TICK).not_done

	def _by_folder(self, start, end):
		"""The rows from `start` to `end` by the folder (relative to the root) holding them."""
		if not self._labelled:
			return {'': range(start, end)}
		labels, groups = self.labels, {}
		for offset in range(start, end, PIECE):
			for row in range(offset, min(end, offset + PIECE)):
				groups.setdefault(labels[row].rpartition('\\')[0], []).append(row)
			self.check()
		return groups

	def _join(self, folder, rows):
		"""Read the metadata of `rows`, all in `folder`, from one native scan of it, joined by
		exact name a piece at a time; returns the rows the scan did not find."""
		listing = _scan(os.path.join(self.root, folder), self._follow, self._run.check)
		if listing is None:
			return rows
		names, positions = listing.names, {}
		for offset in range(0, len(names), PIECE):
			positions.update(zip(names[offset:offset + PIECE], range(offset, offset + PIECE)))
			self.check()
		is_dir, sizes, mtimes, attributes = listing.is_dir, listing.sizes, listing.mtimes_ns, listing.attributes
		cut = len(folder) + 1 if folder else 0
		labels, missing = self.labels, []
		for offset in range(0, len(rows), PIECE):
			part = rows[offset:offset + PIECE]
			indices = [positions.get(labels[row][cut:]) for row in part]
			if None in indices:
				missing += [row for row, index in zip(part, indices) if index is None]
				found = [(row, index) for row, index in zip(part, indices) if index is not None]
				part, indices = [row for row, index in found], [index for row, index in found]
			if part:
				directories = [is_dir[index] for index in indices]
				values = [None if directory else sizes[index] for directory, index in zip(directories, indices)], \
					[mtimes[index] for index in indices], [attributes[index] for index in indices]
				with self._lock:
					if isinstance(part, range):
						self.is_dir[part.start:part.stop] = directories
						self.sizes[part.start:part.stop], self.mtimes[part.start:part.stop], \
							self.attributes[part.start:part.stop] = values
					else:
						for row, directory, size, mtime, attribute in zip(part, directories, *values):
							self.is_dir[row], self.sizes[row], self.mtimes[row], self.attributes[row] = \
								directory, size, mtime, attribute
			self.check()
		return missing

	def _submit_rows(self, rows):
		with self._lock:
			for offset in range(0, len(rows), STAT_CHUNK):
				self._submit(rows[offset:offset + STAT_CHUNK])

	def snapshot(self, location, limit=None):
		"""The rows so far, or the first `limit` of them, as a Listing with the metadata read
		so far: rows are shown before their metadata is read (Done/FSPaneArch005.md)."""
		with self._lock:
			pending = []
			for rows, future in self._chunks:
				if not future.done():
					pending.append((rows, future))
					continue
				for row, value in zip(rows, future.result()):
					if value is not None:
						self.is_dir[row], self.sizes[row], self.mtimes[row], self.attributes[row] = value
			self._chunks = pending
			count = len(self.keys) if limit is None else min(limit, len(self.keys))
			keys, identities = tuple(self.keys[:count]), bytes(self._identities[:16 * count])
			# Flat rows: the key is the label, which the table then shows (no labels column).
			labels = tuple(self.labels[:count]) if self._labelled else None
			is_dir, sizes, mtimes, attributes = tuple(self.is_dir[:count]), tuple(self.sizes[:count]), \
				tuple(self.mtimes[:count]), tuple(self.attributes[:count])
			extra = ()
			if self._line_rows:
				extra = (('line', tuple(self.lines[:count])), ('text', tuple(self.texts[:count])),
					('spans', tuple(self.spans[:count])))
		return Listing.create(location, keys, is_dir=is_dir, sizes=sizes, mtimes_ns=mtimes, attributes=attributes,
			created_ns=(1,) * count, identities=identities, labels=labels, extra=extra)

	def cancel(self):
		with self._lock:
			for rows, future in self._chunks:
				future.cancel()
			self._chunks.clear()


class Run:
	"""One execution of a view's step: a thread, its processes and its rows."""
	_ids = 0
	_ids_lock = Lock()

	def __init__(self, registry, number, body):
		with Run._ids_lock:
			Run._ids += 1
			self.id = Run._ids
		self._registry, self.number, self._body = registry, number, body
		self._stopped = Event()
		self._lock = Lock()
		self._children = set()
		self.finished = Event()
		# Rows the run has (the view publishes them at most once a second), for its status.
		self.accepted = 0

	def start(self):
		Thread(target=self._execute, name='view-%d' % self.number, daemon=True).start()

	def stop(self):
		self._stopped.set()
		with self._lock:
			children = tuple(self._children)
		for child in children:
			child.kill()

	@property
	def stopped(self):
		return self._stopped.is_set()

	def check(self):
		if self._stopped.is_set():
			raise Stopped()

	def spawn(self, arguments, cwd, stdin):
		with self._lock:
			self.check()
			child = Child(arguments, cwd, stdin)
			self._children.add(child)
		return child

	def _execute(self):
		try:
			self._body(self)
		except Stopped:
			self._registry._finish(self, None, STOPPED, ())
		except Exception as error:
			if self.stopped:
				self._registry._finish(self, None, STOPPED, ())
			else:
				self._registry._finish(self, None, ERROR, (str(error) or type(error).__name__,))
		finally:
			with self._lock:
				children = tuple(self._children)
				self._children.clear()
			for child in children:
				child.kill()
			self.finished.set()

	def generate(self, generator, request):
		"""Run `generator` into this run's view; publish as rows arrive and at the end.
		Returns the final status."""
		sink = Sink(self, request.root, bool(request.options.get('links')))
		maximum = request.options.get('max')
		if isinstance(maximum, int) and 0 < maximum < MAX_ROWS:
			sink.limit, sink.limit_reason = maximum, 'max:{:,} reached'.format(maximum)
		started = monotonic()
		ticking = Event()
		def tick():
			published, last = 0, None
			while not ticking.wait(TICK if last is not None else FIRST_TICK):
				sink.feed()
				count = self.accepted = sink.count()
				now = monotonic()
				if count <= published or self.stopped:
					continue
				if last is None:
					due, limit = now - started >= FIRST_PUBLISH, FIRST_ROWS
				else:
					due, limit = now - last >= PUBLISH_INTERVAL, None
				if due:
					try:
						listing = sink.snapshot(SCHEME + str(self.number), limit)
					except Exception:
						continue
					if not self._registry._publish(self, listing):
						return
					published, last = len(listing), monotonic()
		ticker = Thread(target=tick, name='view-%d-publish' % self.number, daemon=True)
		ticker.start()
		status, reason = COMPLETE, ''
		try:
			try:
				generator.run(request, sink)
				self.check()
				sink.settle()
			finally:
				ticking.set()
				ticker.join()
		except Stopped:
			status = STOPPED
		except Exception as error:
			# Stop kills the tool: its output can then end mid-record, which is no error.
			status, reason = (STOPPED, '') if self.stopped else (ERROR, str(error) or type(error).__name__)
		if status == COMPLETE and sink.limited:
			status, reason = LIMITED, sink.limited
		notes = []
		if reason:
			notes.append(reason)
		if sink.warning:
			notes.append('Incomplete: ' + sink.warning)
		if sink.notes.get('unreadable'):
			notes.append('{:,} names could not be read exactly'.format(sink.notes['unreadable']))
		if sink.notes.get('skipped'):
			notes.append('{:,} items skipped'.format(sink.notes['skipped']))
		try:
			listing = sink.snapshot(SCHEME + str(self.number)) if status != STOPPED or sink.count() else None
		except Exception as error:
			listing, status = None, ERROR
			notes.append(str(error))
		finally:
			sink.cancel()
		self._registry._finish(self, listing, status, tuple(notes))
		return status


class Registry:
	"""The session's views, guarded by one lock; publications notify the panes
	through the journal (a record for the view's location)."""

	def __init__(self, scan_folder=None):
		self._lock = Lock()
		self._views = {}
		self._next = 1
		self._fs = None
		self._scan_folder = scan_folder

	def attach(self, file_system):
		self._fs = file_system

	def create(self, step, input_, parent, origin=('', None)):
		with self._lock:
			number = self._next
			self._next += 1
			self._views[number] = View(number, step, input_, parent, origin, listing=Listing.create(SCHEME + str(number), ()))
		return number

	def get(self, number):
		with self._lock:
			view = self._views.get(number)
			if view is None:
				raise FileNotFoundError(SCHEME + str(number))
			return view

	def views(self):
		with self._lock:
			return dict(self._views)

	def listing(self, number):
		view = self.get(number)
		return view.listing

	def start(self, number, step=None, input_=None, generator=None):
		"""Run the view's step (or `step` on `input_`, which replace them), stopping its
		previous run. Returns the run. A new input keeps the view's root: the shown
		rows' targets are their labels joined to it."""
		with self._lock:
			view = self._views[number]
			if input_ is not None and input_.root != view.input.root:
				raise ValueError('A view keeps its root: %s, not %s.' % (view.input.root, input_.root))
			if step is not None:
				view.step = step
			if input_ is not None:
				view.input = input_
			step, input_ = view.step, view.input
			previous = view.run
			generator = generator or get_generator(step.kind)
			if generator is None:
				raise ValueError('No %s search is installed.' % step.kind)
			run = view.run = Run(self, number, lambda run: run.generate(generator,
				Request(input_.root, dict(step.options), input_.item_list(run.check))))
			view.status, view.notes = RUNNING, ()
		if previous is not None:
			previous.stop()
		self._notify(number)
		run.start()
		return run

	def rerun(self, number):
		"""Ctrl+R: rerun the view's chain on one worker, the input views first."""
		with self._lock:
			view = self._views[number]
			previous = view.run
			run = view.run = Run(self, number, lambda run: self._rerun_chain(run, number))
			view.status, view.notes = RUNNING, ()
		if previous is not None:
			previous.stop()
		self._notify(number)
		run.start()
		return run

	def _rerun_chain(self, run, number):
		view = self.get(number)
		input_ = view.input
		if input_.searches_items:
			input_ = self._recapture(run, input_)
			with self._lock:
				view.input = input_
			if not input_.items:
				self._finish(run, Listing.create(view.location, ()), ERROR, ('No items to search',))
				return
		generator = get_generator(view.step.kind)
		if generator is None:
			self._finish(run, None, ERROR, ('No %s search is installed.' % view.step.kind,))
			return
		run.generate(generator, Request(input_.root, dict(view.step.options), input_.items))

	def _recapture(self, run, input_):
		"""The items of `input_.source` now: a view reruns first; shown items reapply the
		recorded Filter Bar text (and hidden-files setting), selected ones keep their keys."""
		from fman.impl.filter_pattern import compile_filter
		source = input_.source
		if is_view(source):
			parent = split(source)[0]
			parent_view = self.get(parent)
			inner = Run(self, parent, lambda inner: self._rerun_chain(inner, parent))
			with self._lock:
				previous, parent_view.run = parent_view.run, inner
				parent_view.status, parent_view.notes = RUNNING, ()
			if previous is not None:
				previous.stop()
			self._notify(parent)
			inner.start()
			while not inner.finished.wait(.05):
				if run.stopped:
					inner.stop()
					run.check()
			listing = self.listing(parent)
		else:
			listing = self._scan_folder(source, run.check) if self._scan_folder else _scan_folder(source, run.check)
		run.check()
		keys = input_.selected_keys()
		if listing is None:
			return Input(input_.root, (), input_.source, input_.filter_text, input_.hidden_shown, keys)
		order = range(len(listing))
		if keys is not None:
			entries = [index for index in (listing.index_of(key) for key in keys) if index >= 0]
		else:
			entries = list(order)
			if not input_.hidden_shown and not is_view(source):
				entries = list(listing._without_attributes(entries, 2))
			if input_.filter_text:
				entries = list(listing._matching(entries, compile_filter(input_.filter_text).program, run.check))
		return Input(input_.root, items_of(listing, entries, input_.root, run.check), input_.source,
			input_.filter_text, input_.hidden_shown, keys)

	def stop(self, number):
		with self._lock:
			view = self._views.get(number)
			run = view.run if view is not None else None
		if run is not None:
			run.stop()

	def keep(self, number, kept=True):
		with self._lock:
			self._views[number].kept = kept
		self._evict()

	def remove(self, number):
		"""Forget a view nobody keeps (a strip's discarded preview). It stops at once; a pane
		still showing it, until it navigates away, can still read it."""
		with self._lock:
			view = self._views.get(number)
			if view is None:
				return
			view.discarded, run = True, view.run
			if not view.watched:
				del self._views[number]
		if run is not None:
			run.stop()

	def set_sort(self, number, sort):
		with self._lock:
			view = self._views.get(number)
			if view is not None:
				view.sort = sort

	def _publish(self, run, listing):
		"""Store a run's listing unless a newer run or Stop retired it; False then."""
		with self._lock:
			view = self._views.get(run.number)
			if view is None or view.run is not run or run.stopped:
				return False
			view.listing = listing
		self._notify(run.number)
		return True

	def _finish(self, run, listing, status, notes):
		with self._lock:
			view = self._views.get(run.number)
			if view is None or view.run is not run:
				return
			if listing is not None:
				view.listing = listing
			view.status, view.notes = status, notes
			view.run = None
		self._notify(run.number)
		self._evict()

	def _notify(self, number):
		file_system = self._fs
		if file_system is not None:
			file_system.notify_file_changed(str(number))

	def watch(self, number):
		with self._lock:
			view = self._views.get(number)
			if view is not None:
				view.watched += 1

	def unwatch(self, number):
		with self._lock:
			view = self._views.get(number)
			if view is None:
				return
			view.watched = max(0, view.watched - 1)
			if view.discarded and not view.watched:
				del self._views[number]
				return
			leaving = not view.watched and view.run is not None
		if leaving:
			timer = Timer(LEAVE_GRACE, self._left, (number,))
			timer.daemon = True
			timer.start()

	def _left(self, number):
		with self._lock:
			view = self._views.get(number)
			run = view.run if view is not None and not view.watched else None
		if run is not None:
			run.stop()

	def _evict(self):
		"""Keep at most RETAINED_ROWS rows: the oldest views no pane shows lose theirs. A step
		on a view's items holds that view's listing too (its capture): a listing counts once,
		and frees its rows only when nothing holds it."""
		notify = []
		with self._lock:
			holders, rows = {}, {}
			for view in self._views.values():
				capture = view.input.capture
				for listing in (view.listing, capture.listing if capture is not None else None):
					if listing is not None:
						holders[id(listing)] = holders.get(id(listing), 0) + 1
						rows[id(listing)] = len(listing)
			total = sum(rows.values())
			for view in sorted(self._views.values(), key=lambda view: view.number):
				if total <= RETAINED_ROWS:
					break
				if view.watched or view.run is not None or view.listing is None or not len(view.listing):
					continue
				key = id(view.listing)
				holders[key] -= 1
				if not holders[key]:
					total -= rows[key]
				view.listing = None
				view.status, view.notes = EXPIRED, ('Expired: Ctrl+R reruns',)
				notify.append(view.number)
		for number in notify:
			self._notify(number)


REGISTRY = Registry()


def _scan_folder(url, check):
	from fman.impl.application_context import get_application_context
	return get_application_context().mother_fs.get_snapshot_scanner(url, ())(check)


def items_of(listing, entries, root, check=None):
	"""(relative path, is_dir, size) per entry of a folder's or a view's listing, each
	target once; relative to `root`, the folder searched. For many entries it runs on a
	run's thread (Capture): `check` is called, and the GIL handed over, a piece at a time."""
	if is_view(listing.location):
		folder, names = REGISTRY.get(split(listing.location)[0]).input.root, listing.display_names
	else:
		folder, names = as_human_readable(listing.location), listing.names
	base = os.path.relpath(folder, root)
	prefix = '' if base == os.curdir else base + os.sep
	is_dir, sizes = listing.is_dir, listing.sizes
	pace, result, seen = Pace(), [], set()
	for offset in range(0, len(entries), PIECE):
		for entry in entries[offset:offset + PIECE]:
			relative = prefix + names[entry]
			if relative not in seen:
				seen.add(relative)
				result.append((relative, is_dir[entry], sizes[entry]))
		if check is not None:
			check()
		pace()
	return tuple(result)


def root_of(url):
	"""The folder a location searches: a folder itself, or a view's root."""
	if is_view(url):
		return REGISTRY.get(split(url)[0]).input.root
	scheme, path = splitscheme(url)
	if scheme != 'file://':
		raise ValueError('Search needs a local folder.')
	return as_human_readable(url)


def open_view(pane, step, input_, kept=True):
	"""Run `step` on `input_` into a new view shown in `pane`; Go Up returns to the
	pane's location with its Filter Bar text and cursor."""
	origin = (pane._widget.get_filter_text(), pane.get_file_under_cursor())
	number = REGISTRY.create(step, input_, pane.get_path(), origin)
	REGISTRY.keep(number, kept)
	REGISTRY.start(number)
	pane.set_path(SCHEME + str(number))
	return number


def target(url):
	"""The target file URL of a row URL; other URLs are returned unchanged."""
	if not is_view(url):
		return url
	number, key = split(url)
	view = REGISTRY.get(number)
	listing = view.listing
	index = listing.index_of(key) if key and listing is not None else -1
	if index < 0:
		raise FileNotFoundError(url)
	return _target(view, listing, index)


def _target(view, listing, index):
	return as_url(os.path.join(view.input.root, listing.display_name_at(index)))


def targets(urls):
	"""The target file URLs of `urls`, each once, in order; rows that no longer exist are
	left out. Each view's listing is read once, so its rows come from one publication."""
	result, seen, listings = [], set(), {}
	for url in urls:
		if is_view(url):
			number, key = split(url)
			if number not in listings:
				try:
					view = REGISTRY.get(number)
				except FileNotFoundError:
					view = None
				listings[number] = view, view.listing if view is not None else None
			view, listing = listings[number]
			index = listing.index_of(key) if key and listing is not None else -1
			if index < 0:
				continue
			url = _target(view, listing, index)
		if url not in seen:
			seen.add(url)
			result.append(url)
	return result


def line_of(url):
	"""The line number of a matching-line row, else None."""
	if not is_view(url):
		return None
	number, key = split(url)
	listing = REGISTRY.listing(number)
	if listing is None or 'line' not in listing._keys:
		return None
	index = listing.index_of(key)
	return listing.column_at('line', index) if index >= 0 else None


def preview_of(url):
	"""What QuickView shows for a row: (target file URL, line or None, literal text to find,
	whether case matters). Another URL is (url, None, '', False)."""
	if not is_view(url):
		return url, None, '', False
	number, key = split(url)
	view = REGISTRY.get(number)
	listing = view.listing
	index = listing.index_of(key) if key and listing is not None else -1
	if index < 0:
		raise FileNotFoundError(url)
	file_url = _target(view, listing, index)
	if 'line' not in listing._keys:
		return file_url, None, '', False
	from fman.impl.search_query import is_sensitive
	options = dict(view.step.options)
	pattern = options.get('pattern', '')
	find = pattern if options.get('mode') == 'literal' else ''
	return file_url, listing.column_at('line', index), find, is_sensitive(pattern, options.get('case', 'smart'))


def parent_of(url):
	"""(parent location, its Filter Bar text, its cursor URL) of a view."""
	view = REGISTRY.get(split(url)[0])
	return view.parent, view.origin[0], view.origin[1]


def root_folder(url):
	"""A location to restore after a restart: a view's root folder, else the location."""
	if not is_view(url):
		return url
	try:
		return as_url(REGISTRY.get(split(url)[0]).input.root)
	except FileNotFoundError:
		return None


def is_pending(url):
	"""Whether `url` is a view the Search Strip shows but has not kept (not in history)."""
	if not is_view(url):
		return False
	try:
		return not REGISTRY.get(split(url)[0]).kept
	except FileNotFoundError:
		return False


def describe(url):
	"""The breadcrumbs of a view, `C:\\src › fd *.cpp › rg TODO`, with its status."""
	crumbs, current = [], url
	status = ''
	while is_view(current):
		try:
			view = REGISTRY.get(split(current)[0])
		except FileNotFoundError:
			break
		label = view.step.label
		if current != url and view.status not in (COMPLETE, RUNNING):
			label += ' (%s)' % view.status
		crumbs.append(label)
		if current == url:
			status = status_text(view)
		current = view.parent
	if not is_view(current) and current:
		try:
			crumbs.append(as_human_readable(current))
		except ValueError:
			crumbs.append(current)
	text = ' \u203a '.join(reversed(crumbs))
	return text + (' \u00b7 ' + status if status else '')


def status_title(view):
	"""The status bar's mark of a search result, `Search result: fd *.md`, with its state
	unless it is complete."""
	title = 'Search result: ' + view.step.label
	return title if view.status == COMPLETE else '%s (%s)' % (title, view.status)


def status_text(view):
	count = len(view.listing) if view.listing is not None else 0
	run = view.run
	if view.status == RUNNING and run is not None:
		count = max(count, run.accepted)
	noun = 'lines' if view.step.rows == LINES else 'items'
	parts = ['{:,} {}'.format(count, noun)] if view.status != EXPIRED else []
	if view.status == RUNNING:
		parts.append('running')
	elif view.status == STOPPED:
		parts.append('stopped, Ctrl+R reruns')
	elif view.status in (LIMITED, ERROR):
		parts.append(view.status)
	parts.extend(view.notes)
	return ' \u00b7 '.join(parts)


class ViewFileSystem(FileSystem):
	"""`view://<n>` shows view n's latest listing; `view://<n>/<key>` is one of its rows."""

	scheme = SCHEME
	read_only_message = READ_ONLY

	def __init__(self, registry=None):
		super().__init__()
		self._registry = registry or REGISTRY
		self._registry.attach(self)

	def _view(self, path):
		number, key = split(path)
		return self._registry.get(number), key

	def get_default_columns(self, path):
		view, key = self._view(path)
		if view.step.rows == LINES:
			return 'core.Name', LINE_COLUMN, TEXT_COLUMN
		return 'core.Name', 'core.Size', 'core.Modified'

	def scan(self, path, check_canceled):
		view, key = self._view(path)
		if key:
			raise NotADirectoryError(SCHEME + path)
		check_canceled()
		return view.listing if view.listing is not None else Listing.create(view.location, ())

	def iterdir(self, path):
		listing = self.scan(path, lambda: None)
		return list(listing.names)

	def _entry(self, path):
		view, key = self._view(path)
		listing = view.listing
		index = listing.index_of(key) if key and listing is not None else -1
		if index < 0:
			raise FileNotFoundError(SCHEME + path)
		return listing, index

	def is_dir(self, existing_path):
		view, key = self._view(existing_path)
		if not key:
			return True
		listing, index = self._entry(existing_path)
		return listing.is_dir_at(index)

	def name(self, path):
		view, key = self._view(path)
		if not key:
			return view.step.label
		listing, index = self._entry(path)
		return listing.display_name_at(index)

	def resolve(self, path):
		view, key = self._view(path)
		if not key:
			return view.location
		listing, index = self._entry(path)
		return _target(view, listing, index)

	def watch(self, path):
		number, key = split(path)
		if not key:
			self._registry.watch(number)

	def unwatch(self, path):
		number, key = split(path)
		if not key:
			self._registry.unwatch(number)


class Line(Column):
	keys_depend_on_external_data = False
	display_name = 'Line'
	field = TableField(('extra', 'line'))

	def text(self, listing, index):
		return str(listing.column_at('line', index))

	def keys(self, listing, ascending):
		return listing.column('line')


class Text(Column):
	keys_depend_on_external_data = False
	display_name = 'Text'
	field = TableField(('extra', 'text'))

	def text(self, listing, index):
		return listing.column_at('text', index)

	def keys(self, listing, ascending):
		return listing.column('text')
