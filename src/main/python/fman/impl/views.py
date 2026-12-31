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

from bisect import bisect_left, bisect_right
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace
from threading import Condition, Event, Lock, Thread, Timer, local
from time import monotonic, perf_counter, sleep

import logging
import ntpath
import os
import stat
import struct
import subprocess

from fman.fs import Column, FileSystem
from fman.impl.journal import ADDED, CHANGED, MOVED, REMOVED, WINDOW
from fman.impl.model.file_watcher import defer_call
from fman.impl.model.listing import TableField
from fman.impl.native import _items
from fman.listing import Listing
from fman.url import as_human_readable, as_url, splitscheme
from typing import NamedTuple

SCHEME = 'view://'
MAX_ROWS = 1_000_000
RETAINED_ROWS = 4_000_000
# A running view no pane shows for this long stops (Ctrl+Enter's transfer happens within it).
LEAVE_GRACE = .5
# Publication (Done/GeneratedViews001.md): the first FIRST_ROWS rows once they are in, else
# after FIRST_PUBLISH, which fill the pane at once; then at most every PUBLISH_INTERVAL, and at the end. Each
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
READ_ONLY = 'This command works in a folder, not in a search result. In a search result, Copy, Move, Rename and ' \
	'Delete work on its files.'
# Following changes (Done/FSPaneArch006.md): a view follows the application's own changes
# through the journal; a change it cannot follow surely makes it stale.
STALE = 'Changed since the search: Ctrl+R updates'
# A result with no address (Done/FSPaneArch007.md, part 3).
NO_ADDRESS = 'This search result has no address: a step searched selected items, or its query cannot be ' \
	'written as an address.'
# A changed folder reads its rows again only up to this many; more make the view stale.
RESTAT_ROWS = 256
# The follower's thread ends after this long without work.
FOLLOWER_IDLE = 5.0

RUNNING, COMPLETE, STOPPED, LIMITED, ERROR, EXPIRED = 'running', 'complete', 'stopped', 'limited', 'error', 'expired'
# A view made from an address (Done/FSPaneArch007.md, part 3) that has not run yet: it runs
# when a pane shows it.
PENDING = 'pending'
# A step on a view's rows says when that view, or one before it, stopped short; every later
# step says it too.
INPUT_LIMITED, INPUT_INCOMPLETE = 'Its input was limited: ', 'Its input was incomplete: '
NAMES, LINES, FILES = 'names', 'lines', 'files'
LINE_COLUMN, TEXT_COLUMN = 'fman.impl.views.Line', 'fman.impl.views.Text'
# My Computer (Done/FindFiles003.md): the root of a view whose rows come from any drive.
# A label is then an absolute path on a drive, `C:\src\a.cpp`; the location above such a
# view is the drives'. Its file rows show their name and folder in two columns, from the
# provider columns `file_name` and `folder`.
MY_COMPUTER, COMPUTER_URL = '', 'drives://'
FILE_NAME_COLUMN, FOLDER_COLUMN = 'fman.impl.views.FileName', 'fman.impl.views.Folder'
CREATED_COLUMN, ATTRIBUTES_COLUMN = 'fman.impl.views.Created', 'fman.impl.views.Attributes'
# What a step's label starts with: the tool its generator runs.
TOOLS = {'names': 'fd', 'contents': 'rg', 'everything': 'es'}


class Stopped(Exception):
	"""A run was stopped: by Stop, by a newer run of its view or by leaving it."""


@dataclass(frozen=True)
class Step:
	"""What a view ran: the generator `kind` ('names', 'contents' or 'everything'), the
	strip's `query` line and `state` (pattern mode, case and toggles, as sorted pairs),
	the `scope` ('folder', 'shown', 'selected', 'other' or 'computer'), the `options` the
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
		return '%s %s' % (TOOLS.get(self.kind, self.kind), text or '(all)')


def build_step(kind, line, scope, state, folder='', columns=()):
	"""The step of `kind` ('names', 'contents' or 'everything') for the query `line` with the
	strip's toggles `state` (a dict): the Search Strip, Flat view and addresses build their
	steps here, so a step is the same however it was made (Done/FSPaneArch007.md, part 2).
	Everything also takes the `folder` it searches ('' for its whole database) and its
	optional `columns`."""
	from fman.impl.search_query import step_options
	options = step_options(kind, line, state, folder, columns)
	rows = NAMES if kind in ('names', 'everything') else FILES if options.get('rows') == 'files' else LINES
	return Step(kind, line, scope, tuple(sorted(options.items())), tuple(sorted(state.items())), rows)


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
	folder, or MY_COMPUTER for rows from any drive; a folder is searched when the
	input has neither `items` ((relative path, is_dir, size) per item; absolute
	paths below My Computer) nor a `capture` of them. A rerun recomputes the items
	from `source` (the input location) with its Filter Bar text and hidden-files
	setting (shown items) or the selected keys. `within` holds the folders the parent
	view searched (searched_prefixes), when it declared them: a later step's row moved
	out of them leaves, as the parent's does."""
	root: str
	items: tuple | None = None
	source: str = ''
	filter_text: str = ''
	hidden_shown: bool = True
	keys: tuple | None = None
	capture: Capture | None = None
	within: tuple = ()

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
	# The journal's sequence the listing reflects, and whether a change it could not follow made it stale.
	through: int = 0
	stale: bool = False
	# The folders its run searched, as prefixes (searched_prefixes): a row moved out of them leaves.
	within: tuple = ()
	# Reruns of later steps reading its rows: eviction keeps them meanwhile.
	held: int = 0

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


class Outcome(NamedTuple):
	"""How a run ended: what a step on its rows reads (Run.outcome)."""
	status: str
	listing: object
	notes: tuple
	within: tuple
	stale: bool


def _outcome(view):
	"""Under the lock: the view's state, as an Outcome."""
	return Outcome(view.status, view.listing, view.notes, view.within, view.stale)


def _input_notes(outcome, label):
	"""The notes of a step on the rows of the view labelled `label`, which ended as
	`outcome`: those it passed on, and whether it was limited or incomplete itself."""
	notes = tuple(note for note in outcome.notes if note.startswith((INPUT_LIMITED, INPUT_INCOMPLETE)))
	if outcome.status == LIMITED:
		notes += (INPUT_LIMITED + label,)
	if any(note.startswith('Incomplete: ') for note in outcome.notes):
		notes += (INPUT_INCOMPLETE + label,)
	return notes


def _rereads(input_):
	"""Whether `input_` holds no items but how to read them again: a finished rerun keeps
	that, not its items (Done/FSPaneArch007.md, Astra 3)."""
	return input_.items == () and input_.capture is None and bool(input_.source)


def is_view(url):
	return isinstance(url, str) and url.startswith(SCHEME)


def is_shown(view, listing):
	"""Whether `listing`, the rows a pane shows, is the view's. Not always the same object:
	a pane keeps the listing it shows when a reload brings an equal one, as a run's final
	rows are when its last publication already held them all."""
	return listing is view.listing or listing is not None and listing == view.listing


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


def computer_label(path):
	"""`path` as a label below My Computer: an absolute path on a drive, its drive letter
	upper-cased. Raises ValueError for any other path: a UNC or relative one, a drive's
	root, which is no row, or one Windows cannot address exactly (_unaddressable)."""
	path = path.replace('/', '\\')
	if len(path) < 4 or path[1:3] != ':\\' or not (path[0].isascii() and path[0].isalpha()) or \
			path.endswith('\\') or '\\\\' in path or '\0' in path:
		raise ValueError('Not a file or folder on a drive: ' + path)
	if _unaddressable(path):
		raise ValueError('Windows cannot address a name that ends with a dot or a space: ' + path)
	return path[0].upper() + path[1:] if path[0].islower() else path


def _unaddressable(path):
	"""Whether a part of `path` ends with a dot or a space, `.` and `..` included. Windows
	drops them from a path, which then reaches another item: `C:\\a\\paired.txt.` reaches
	`C:\\a\\paired.txt`. Such a name is no row below My Computer (Done/FindFiles003.md)."""
	return any(part.endswith(('.', ' ')) for part in path.split('\\')[1:])


def _parts(label):
	"""(folder, file name) of an absolute label; a drive's own folder reads `C:\\`."""
	folder, _, name = label.rpartition('\\')
	return (folder + '\\' if len(folder) == 2 else folder), name


def provider_columns(root, options=(), lines=False):
	"""The provider columns of a view's rows: a result of `lines` has each line's number,
	text and match spans; file rows have none below a folder, and below My Computer each
	row's file name and folder, and its creation time when the step's `options` (sorted
	pairs) show the Created column."""
	if lines:
		return 'line', 'text', 'spans'
	if root != MY_COMPUTER:
		return ()
	created = 'created' in (dict(options).get('columns') or ())
	return ('file_name', 'folder', 'created') if created else ('file_name', 'folder')


def _empty(location, root, step):
	"""A view's listing without rows: it has the view's provider columns, so it sorts by them
	(a result of lines that found nothing sorts by Line)."""
	columns = provider_columns(root, step.options, step.rows == LINES)
	return Listing.create(location, (), extra=tuple((key, ()) for key in columns))


def searched_prefixes(folders):
	"""`folders` as what a path inside one of them starts with, compared as Windows
	compares names (ntpath.normcase): `D:\\Masse` is not inside `D:\\Maße`."""
	return tuple(ntpath.normcase(folder).rstrip('\\') + '\\' for folder in folders)


def is_inside(path, prefixes):
	"""Whether `path` is one of the folders of `prefixes` (searched_prefixes) or inside one."""
	return ntpath.normcase(path + '\\').startswith(prefixes)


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
	return [None if value is _UNREADABLE else value for value in _reread(paths, follow)]


# A path that exists but cannot be read now (access denied, a busy volume): not gone.
_UNREADABLE = object()


def _reread(paths, follow):
	"""As _metadata, but _UNREADABLE for a path that cannot be read, None only for a gone one."""
	result = []
	for path in paths:
		try:
			info, directory, attributes = _stat(path, follow)
		except (FileNotFoundError, NotADirectoryError):
			result.append(None)
			continue
		except OSError:
			result.append(_UNREADABLE)
			continue
		result.append((directory, None if directory else info.st_size, info.st_mtime_ns, attributes))
	return result


def _stat(path, follow):
	"""(os.stat result, is_dir, own_attributes) of `path`, links followed when `follow`;
	always retains the entry's own attributes (matching Core's native scan), and a broken
	link reads as itself. Raises OSError."""
	own = os.stat(path, follow_symlinks=False)
	own_attributes = getattr(own, 'st_file_attributes', 0)
	info = own
	if follow and (stat.S_ISLNK(own.st_mode) or (
		(own_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
		and getattr(own, 'st_reparse_tag', 0) in LINK_TAGS
	)):
		try:
			info = os.stat(path, follow_symlinks=True)
		except OSError:
			info = own
	is_dir = stat.S_ISDIR(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_DIRECTORY)
	return info, is_dir, own_attributes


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
	Rows keep only their key and relative path; the target is the root joined to it.
	Below My Computer a path is absolute, and file rows keep their file name and folder
	(and, with `created`, their creation time) as provider columns."""

	def __init__(self, run, root, follow, created=False, lines=False):
		self._run, self._follow = run, follow
		self.root = root
		self._prefix = os.path.join(root, '')
		self._computer = root == MY_COMPUTER
		self._created = created and self._computer
		self.file_names, self.folders, self.created = [], [], []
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
		# A result of lines has their columns from the start: one that finds none sorts by Line.
		self._line_rows = lines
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

	@property
	def stopped(self):
		"""Whether the run stopped: for a generator that waits on something it can cancel."""
		return self._run.stopped

	def within(self, folders):
		"""Declare the folders the run searches: a row the application later moves out of
		them leaves the result (Done/FindFiles003.md). A generator that searches less than
		its root calls it before it adds rows."""
		self._run.within = searched_prefixes(folders)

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
		if self._computer:
			relatives = [computer_label(path) for path in relatives]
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
				if self._computer:
					self._split([batch[key] for key in fresh])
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

	def add_entries(self, paths, is_dir, sizes, mtimes_ns, attributes, created_ns=None):
		"""Rows with their metadata, in one step (Done/FindFiles003.md): no os.stat and no
		scan reads them. The paths are as add_paths takes them, and the other arguments
		hold a value per path. A generator adds its rows this way or by path, not both.
		False once the view is full."""
		self._run.check()
		if not paths:
			return True
		labels = [computer_label(path) if self._computer else path.replace('/', '\\') for path in paths]
		batch = {}
		for index, label in enumerate(labels):
			batch.setdefault(label.replace('\\', '|'), index)
		with self._lock:
			seen = self._seen
			fresh = [key for key in batch if key not in seen]
			room = self.limit - len(self.keys)
			full = len(fresh) > room
			if full:
				del fresh[room:]
				self.limited = self.limit_reason
			if fresh:
				rows = [batch[key] for key in fresh]
				count = len(fresh)
				seen.update(fresh)
				self.keys += fresh
				self.labels += [labels[row] for row in rows]
				self._labelled = True
				if self._computer:
					self._split([labels[row] for row in rows],
						None if created_ns is None else [created_ns[row] for row in rows])
				self.is_dir += [bool(is_dir[row]) for row in rows]
				self.sizes += [sizes[row] for row in rows]
				self.mtimes += [mtimes_ns[row] for row in rows]
				self.attributes += [attributes[row] for row in rows]
				values = [1] * (2 * count)
				values[0::2] = map(hash, fresh)
				self._identities += struct.pack('<%dq' % (2 * count), *values)
			# Nothing is left to read for them.
			self._submitted = len(self.keys)
		self.pace()
		return not full

	def _split(self, labels, created=None):
		# Under the lock: the folder, file name and creation time of new rows below My Computer.
		parts = [_parts(label) for label in labels]
		self.folders += [folder for folder, name in parts]
		self.file_names += [name for folder, name in parts]
		self.created += [None] * len(labels) if created is None else created

	def add_line(self, relative, line, text, spans=()):
		"""A matching line: its file (relative to the root), number, text and match spans in it."""
		self._run.check()
		relative = computer_label(relative) if self._computer else relative.replace('/', '\\')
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
			elif self._computer:
				extra = (('file_name', tuple(self.file_names[:count])), ('folder', tuple(self.folders[:count])))
				if self._created:
					extra += (('created', tuple(self.created[:count])),)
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
		# Following (Done/FSPaneArch006.md): the journal's sequence its rows are read after,
		# then the sequence its ops reach; set by the journal's subscriber when a change
		# may concern the view, so the next tick publishes. Only the run's publisher, one
		# thread at a time, reads and changes these.
		self.through = registry._sequence()
		self.ops, self.edits, self.stale, self.dirty = [], None, False, False
		# The folders the generator declared it searches (Sink.within), as prefixes.
		self.within = ()
		# Notes on its input a rerun found (an input that was limited), shown with its own.
		self.input_notes = ()
		# How it ended as its view's run (Outcome, set by _finish); None while it runs, or
		# when another run replaced it first. A step on its rows reads this, not its view,
		# which may belong to a newer run by then.
		self.outcome = None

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

	def generate(self, generator, request, lines=False):
		"""Run `generator` into this run's view, a result of `lines` or of files; publish as
		rows arrive and at the end. Returns the final status."""
		sink = Sink(self, request.root, bool(request.options.get('links')),
			'created' in (request.options.get('columns') or ()), lines)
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
				# New rows, or a change to follow once the view shows rows.
				if (count <= published and not (self.dirty and last is not None)) or self.stopped:
					continue
				if last is None:
					# A screen of rows shows at once; fewer wait for FIRST_PUBLISH, so a few early
					# rows don't stand alone for a PUBLISH_INTERVAL.
					due, limit = now - started >= FIRST_PUBLISH or count >= FIRST_ROWS, FIRST_ROWS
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
		notes.extend(self.input_notes)
		try:
			listing = sink.snapshot(SCHEME + str(self.number)) if status != STOPPED or sink.count() else None
		except Exception as error:
			listing, status = None, ERROR
			notes.append(str(error))
		finally:
			sink.cancel()
		self._registry._finish(self, listing, status, tuple(notes))
		return status


# Following changes (Done/FSPaneArch006.md). A record becomes an op on labels relative to
# the root: (REMOVED, label, None), (MOVED, label, destination label, or None when it
# left the root), (CHANGED, label, None), '' for the root; (REMOVED, None, None) when the
# root or a folder above it was removed.

class _Unsure(Exception):
	"""A record names a row's path only ignoring case: the view cannot follow it surely."""


_ABOVE, _FOLDED = object(), object()


def _root_prefix(root):
	url = as_url(root)
	return url if url.endswith('/') else url + '/'


# My Computer's prefix: every file URL is below it.
_COMPUTER_PREFIX = 'file://'


def _place(url, prefix):
	"""Where a record's URL is to a root (`prefix`, its URL and '/'): its label below the
	root, '' for the root, _ABOVE for a folder above it, _FOLDED when it is one of them
	only ignoring case, else None. A scheme's root (a provider leaving) is never above.
	Below My Computer a file or folder on a drive is its absolute path, as its row's
	label spells it (computer_label); a drive is `C:`; anything else, a path Windows
	cannot address exactly included, is None: a row moved there leaves."""
	if not splitscheme(url)[1]:
		return None
	if prefix == _COMPUTER_PREFIX:
		path = url[len(prefix):].replace('/', '\\').rstrip('\\') if url.startswith(prefix) else ''
		if len(path) < 2 or path[1] != ':' or path[2:3] not in ('', '\\') or not (path[0].isascii() and path[0].isalpha()) \
				or _unaddressable(path):
			return None
		return path[0].upper() + path[1:]
	if url.startswith(prefix):
		return url[len(prefix):].replace('/', '\\')
	if url + '/' == prefix:
		return ''
	if prefix.startswith(url.rstrip('/') + '/'):
		return _ABOVE
	lowered, key = url.lower(), prefix.lower()
	if lowered.startswith(key) or lowered + '/' == key or key.startswith(lowered.rstrip('/') + '/'):
		return _FOLDED
	return None


def convert(records, root, exists=os.path.lexists):
	"""The journal's `records` as ops on a view of `root`: (ops, stale). A move from outside
	the root onto a path in it is a change there (the file at it was replaced). Stale when
	a record moves the root, or names a path in it only ignoring case, or when a move's
	destination, carried through the later moves, does not exist: the reports arrived
	out of order. Below My Computer every move on a drive is an op, so follow() checks
	the destinations of those that concern a row instead."""
	prefix, ops = _root_prefix(root), []
	for record in records:
		if record.kind == ADDED or record.url.startswith(SCHEME):
			continue
		source = _place(record.url, prefix)
		if source is _FOLDED:
			return ops, True
		if record.kind == MOVED:
			destination = _place(record.destination, prefix)
			if source is None:
				# An arrival; onto the root or above it, the root is another folder now.
				if destination == '' or destination is _ABOVE or destination is _FOLDED:
					return ops, True
				if destination is not None:
					ops.append((CHANGED, destination, None))
				continue
			if source == '' or source is _ABOVE or destination == '' or destination is _ABOVE or \
					destination is _FOLDED:
				return ops, True
			ops.append((MOVED, source, destination))
		elif source is None or (source is _ABOVE and record.kind == CHANGED):
			continue
		elif record.kind == REMOVED:
			ops.append((REMOVED, None, None) if source == '' or source is _ABOVE else (REMOVED, source, None))
		elif record.kind == CHANGED:
			ops.append((CHANGED, source, None))
	if root == MY_COMPUTER:
		return ops, False
	edits, steps, existing = _Edits(ops), {}, {}
	for index, (kind, source, destination) in enumerate(ops):
		if kind == MOVED and destination is not None:
			try:
				final = edits.final(destination, index, steps)
			except _Unsure:
				return ops, True
			if final is not None:
				if final not in existing:
					existing[final] = exists(os.path.join(root, final))
				if not existing[final]:
					return ops, True
	return ops, False


class _Edits:
	"""Ops indexed by the labels they name, to walk a row's label through them in order."""

	def __init__(self, ops):
		self.ops = ops
		self.removes_all = any(source is None for kind, source, destination in ops)
		# {label: the ascending indices of the ops naming it}.
		self.sources, self.destinations, self.changes, self.spellings = {}, {}, {}, {}
		for index, (kind, source, destination) in enumerate(ops):
			if source is None:
				continue
			(self.changes if kind == CHANGED else self.sources).setdefault(source, []).append(index)
			if destination is not None:
				self.destinations.setdefault(destination, []).append(index)
			for label in (source, destination):
				if label:
					self.spellings.setdefault(label.lower(), set()).add(label)
		# Rows in no op's path, ignoring case, need no walk; a changed root concerns the rows in it.
		self._everyone = '' in self.changes

	def concerns(self, label):
		if self._everyone:
			return True
		lowered, spellings, start = label.lower(), self.spellings, 0
		while True:
			end = lowered.find('\\', start)
			if end < 0:
				return lowered in spellings
			if lowered[:end] in spellings:
				return True
			start = end + 1

	def _next(self, label, after):
		"""The first move or removal after `after` naming `label` or a folder above it, or
		None. Raises _Unsure when an op names its path only ignoring case."""
		nearest, prefix = None, ''
		for part in label.split('\\'):
			prefix = prefix + '\\' + part if prefix else part
			spelled = self.spellings.get(prefix.lower())
			if spelled is not None and prefix not in spelled:
				raise _Unsure(prefix)
			for table in (self.sources, self.destinations):
				indices = table.get(prefix)
				if indices:
					position = bisect_right(indices, after)
					if position < len(indices) and (nearest is None or indices[position] < nearest):
						nearest = indices[position]
		return nearest

	def _changed(self, label, after, before):
		"""Whether a change between the ops `after` and `before` concerns the row at `label`:
		its own, or its folder's (whose entries changed)."""
		for name in (label, label.rpartition('\\')[0]):
			indices = self.changes.get(name)
			if indices:
				position = bisect_right(indices, after)
				if position < len(indices) and indices[position] < before:
					return True
		return False

	def walk(self, label, after=-1):
		"""The row at `label` through the ops after `after`: (its label, None when it left;
		the moves whose destination it was at; the moves that moved it; whether a change
		concerns it). Raises _Unsure when an op names its path only ignoring case."""
		displaced, moved, changed = [], [], False
		while True:
			nearest = self._next(label, after)
			if self.changes and not changed:
				changed = self._changed(label, after, len(self.ops) if nearest is None else nearest)
			if nearest is None:
				return label, displaced, moved, changed
			kind, source, destination = self.ops[nearest]
			if label == source or label.startswith(source + '\\'):
				if kind == REMOVED or destination is None:
					return None, displaced, moved, changed
				label = destination + label[len(source):]
				moved.append(nearest)
			else:
				displaced.append(nearest)
			after = nearest

	def final(self, label, after, steps):
		"""Where a row at `label` ends after the ops after `after` (None when it leaves).
		`steps` keeps the answer of each step walked, so a chain of moves is walked once
		for all its moves."""
		walked = []
		while True:
			step = label, after
			if step in steps:
				result = steps[step]
				break
			walked.append(step)
			nearest = self._next(label, after)
			if nearest is None:
				result = label
				break
			kind, source, destination = self.ops[nearest]
			if label == source or label.startswith(source + '\\'):
				if kind == REMOVED or destination is None:
					result = None
					break
				label = destination + label[len(source):]
			after = nearest
		for step in walked:
			steps[step] = result
		return result


def _verifier(root):
	"""follow()'s `exists` for a view of `root`: below a folder convert() has checked the moves."""
	return os.path.lexists if root == MY_COMPUTER else None


def follow(listing, root, edits, lines=False, links=False, read=None, check=None, within=(), exists=None):
	"""A view's `listing` after `edits` (an _Edits): (listing, stale); the same listing when
	nothing changed for it. Rows of removed targets, or moved out of the root, leave; moved
	ones keep their key, so marks and the cursor stay, with a new label; a move's
	destination row that another row now takes leaves (it was replaced). A changed row,
	or one overwritten by a file no row showed, is read again (`read`, as _reread); a gone
	one, or one now of another kind, leaves. Stale, with `listing` unchanged, when an op
	names a row's path only ignoring case, a result of lines has a changed file, more than
	RESTAT_ROWS rows need reading again, or one cannot be read now.

	`within` (searched_prefixes): a moved row now outside those folders leaves. `exists`,
	for a view below My Computer: stale too when the destination of a move that moved or
	displaced a row, carried through the later moves, does not exist (as convert checks
	every move below a folder)."""
	if edits.removes_all:
		return Listing.create(listing.location, (), scope=listing.scope,
			extra=tuple((key, ()) for key in listing._keys)), False
	labels, pace, memo, concerned = listing.display_names, Pace(), {}, {}
	try:
		for offset in range(0, len(labels), PIECE):
			for row in range(offset, min(len(labels), offset + PIECE)):
				label = labels[row]
				if edits.concerns(label):
					# Lines of one file share their walk.
					fate = memo.get(label)
					if fate is None:
						fate = memo[label] = edits.walk(label)
					concerned[row] = fate
			if check is not None:
				check()
			pace()
	except _Unsure:
		return listing, True
	retargeting = set()
	for fate in memo.values():
		retargeting.update(fate[2])
	if exists is not None and not _moves_done(edits, memo, root, exists):
		return listing, True
	left, changed = set(), {}
	for row, (label, displaced, moved, touched) in concerned.items():
		if label is None or not retargeting.isdisjoint(displaced):
			left.add(row)
		elif moved and within and not is_inside(label, within):
			left.add(row)
		elif touched or displaced:
			changed.setdefault(label, []).append(row)
	if changed and (lines or len(changed) > RESTAT_ROWS):
		return listing, True
	if not left and not retargeting and not changed:
		return listing, False
	metadata = dict(zip(changed, (read or _reread)([os.path.join(root, label) for label in changed], links)))
	# A row whose file is gone, or now of another kind, leaves: it is another item now.
	values = {}
	for label, rows in changed.items():
		value = metadata[label]
		if value is _UNREADABLE:
			return listing, True
		for row in rows:
			if value is None or value[0] != listing.is_dir_at(row):
				left.add(row)
			else:
				values[row] = value
	return _rebuilt(listing, concerned, left, values, bool(retargeting), pace), False


def _moves_done(edits, fates, root, exists):
	"""Whether the moves that moved or displaced a row (its walk in `fates`) were done as
	reported: the destination of each, carried through the later moves, exists. False too
	when one names a path only ignoring case."""
	concerning = set()
	for label, displaced, moved, touched in fates.values():
		concerning.update(displaced)
		concerning.update(moved)
	steps, existing = {}, {}
	try:
		for index in sorted(concerning):
			kind, source, destination = edits.ops[index]
			if kind == MOVED and destination is not None:
				final = edits.final(destination, index, steps)
				if final is not None:
					if final not in existing:
						existing[final] = exists(os.path.join(root, final))
					if not existing[final]:
						return False
	except _Unsure:
		return False
	return True


# Rows copied between two hand-overs of the GIL while a listing is rebuilt.
COPY_ROWS = 16384


def _rebuilt(listing, concerned, left, values, retargeted, pace):
	"""`listing` without the rows in `left`, with the new labels of `concerned` rows and the
	metadata in `values`. The surviving rows are copied as spans, a piece at a time,
	handing the GIL over as the Sink does; a flat result needs no labels."""
	removed, spans, start, count = sorted(left), [], 0, len(listing)
	for row in removed:
		if row > start:
			spans.extend((offset, min(row, offset + COPY_ROWS)) for offset in range(start, row, COPY_ROWS))
		start = row + 1
	spans.extend((offset, min(count, offset + COPY_ROWS)) for offset in range(start, count, COPY_ROWS))
	def pick(column):
		result = []
		for begin, end in spans:
			result += column[begin:end]
			pace()
		return result
	def position(row):
		return row - bisect_left(removed, row)
	labels = None
	if listing.labels is not None or retargeted:
		labels = pick(listing.display_names)
		for row, fate in concerned.items():
			if row not in left:
				labels[position(row)] = fate[0]
		labels = tuple(labels)
	columns = [pick(listing.is_dir), pick(listing.sizes), pick(listing.mtimes_ns), pick(listing.attributes)]
	for row, value in values.items():
		for column, item in zip(columns, value):
			column[position(row)] = item
	identities = listing.identities
	packed = b''.join([identities[16 * begin:16 * end] for begin, end in spans])
	extra = {key: pick(column) for key, column in listing.extra}
	if retargeted and 'file_name' in extra:
		# Below My Computer a retargeted row shows its new file name and folder.
		for row, fate in concerned.items():
			if row not in left:
				extra['folder'][position(row)], extra['file_name'][position(row)] = _parts(fate[0])
	return Listing.create(listing.location, pick(listing.names), is_dir=tuple(columns[0]), sizes=tuple(columns[1]),
		mtimes_ns=tuple(columns[2]), attributes=tuple(columns[3]), created_ns=tuple(pick(listing.created_ns)),
		identities=packed, scope=listing.scope, labels=labels,
		extra=tuple((key, tuple(column)) for key, column in extra.items()))


class Registry:
	"""The session's views, guarded by one lock; publications notify the panes
	through the journal (a record for the view's location)."""

	def __init__(self, scan_folder=None):
		self._lock = Lock()
		self._views = {}
		self._next = 1
		self._fs = None
		self._scan_folder = scan_folder
		# Following (Done/FSPaneArch006.md): (number, root key, run) of the views a change
		# can concern, those shown or running; the journal subscribed while there are any.
		self._roots = ()
		self._subscribed = None
		# Finished views a change may concern, and the follower's thread that applies them.
		self._follow = Condition()
		self._dirty = set()
		self._follower = None

	def attach(self, file_system):
		self._fs = file_system

	def _journal(self):
		return getattr(self._fs, '_journal', None)

	def _sequence(self):
		journal = self._journal()
		return journal.sequence() if journal is not None else 0

	def create(self, step, input_, parent, origin=('', None), status=RUNNING):
		with self._lock:
			number = self._next
			self._next += 1
			self._views[number] = View(number, step, input_, parent, origin, status,
				listing=_empty(SCHEME + str(number), input_.root, step))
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
			lines = step.rows == LINES
			if _rereads(input_):
				# Edit search on a rerun result: its input's rows are read again, as they are now.
				body = lambda run: self._rerun_chain(run, number, False, generator)
			else:
				body = lambda run: run.generate(generator,
					Request(input_.root, dict(step.options), input_.item_list(run.check)), lines)
			run = view.run = Run(self, number, body)
			run.within = input_.within
			view.status, view.notes, view.stale = RUNNING, (), False
		if previous is not None:
			previous.stop()
		self._update_subscription()
		self._notify(number)
		run.start()
		return run

	def rerun(self, number):
		"""Ctrl+R: rerun the view's chain on one worker, the input views first."""
		with self._lock:
			view = self._views[number]
			previous = view.run
			run = view.run = Run(self, number, lambda run: self._rerun_chain(run, number))
			view.status, view.notes, view.stale = RUNNING, (), False
		if previous is not None:
			previous.stop()
		self._update_subscription()
		self._notify(number)
		run.start()
		return run

	def shown(self, number):
		"""A pane shows view `number`: one that never ran (made from an address) or whose
		rows expired runs its chain now (Done/FSPaneArch007.md, part 3)."""
		with self._lock:
			view = self._views.get(number)
			due = view is not None and view.run is None and view.status in (PENDING, EXPIRED)
		if due:
			self.rerun(number)

	def _rerun_chain(self, run, number, rerun_input=True, generator=None):
		"""Run view `number`'s step on its input read now: a view it reads reruns first,
		unless `rerun_input` is off and that view has finished rows to read."""
		view = self.get(number)
		input_ = view.input
		if input_.searches_items:
			input_, failure, notes = self._recapture(run, input_, rerun_input)
			with self._lock:
				if view.run is run:
					# The view keeps how to read its items again, not the items: a result
					# visited again and again would keep a list each time (Astra 3).
					view.input = replace(input_, items=())
			if failure:
				self._finish(run, _empty(view.location, input_.root, view.step), ERROR, (failure,))
				return
			if not input_.items:
				# Its input found nothing: so does this step, which is no error.
				self._finish(run, _empty(view.location, input_.root, view.step), COMPLETE,
					notes + ('No items to search',))
				return
			run.input_notes = notes
		generator = generator or get_generator(view.step.kind)
		if generator is None:
			self._finish(run, None, ERROR, ('No %s search is installed.' % view.step.kind,))
			return
		run.within = input_.within
		run.generate(generator, Request(input_.root, dict(view.step.options), input_.items), view.step.rows == LINES)

	def _recapture(self, run, input_, rerun=True):
		"""(the input with the items of `input_.source` now, why it cannot run or '', notes):
		a view reruns first (or, without `rerun`, gives its finished rows when it has them),
		and a step on its rows fails when that run fails, stops or is replaced; shown items
		reapply the recorded Filter Bar text (and hidden-files setting), selected ones keep
		their keys. The view's rows are held until they are read."""
		from fman.impl.filter_pattern import compile_filter
		source = input_.source
		notes, parent_view = (), None
		try:
			if is_view(source):
				parent_view = self.get(split(source)[0])
				with self._lock:
					parent_view.held += 1
					ready = not rerun and parent_view.run is None and parent_view.listing is not None and \
						parent_view.status not in (PENDING, EXPIRED)
					outcome = _outcome(parent_view) if ready else None
				if outcome is None:
					outcome = self._rerun_input(run, parent_view)
				label = parent_view.step.label
				# The run it waited for: a run another one replaced first counts as stopped.
				if outcome is None or outcome.status in (ERROR, STOPPED) or outcome.stale:
					failed = outcome is not None and outcome.status == ERROR
					return input_, 'Its input %s: %s' % ('failed' if failed else 'stopped', label), ()
				notes = _input_notes(outcome, label)
				# The folders the parent searched this time: the database's may have changed.
				listing, within = outcome.listing, outcome.within
			else:
				listing = self._scan_folder(source, run.check) if self._scan_folder else _scan_folder(source, run.check)
				within = input_.within
			run.check()
			keys = input_.selected_keys()
			if listing is None:
				return Input(input_.root, (), input_.source, input_.filter_text, input_.hidden_shown, keys,
					within=within), '', notes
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
				input_.filter_text, input_.hidden_shown, keys, within=within), '', notes
		finally:
			if parent_view is not None:
				with self._lock:
					parent_view.held -= 1

	def _rerun_input(self, run, view):
		"""Rerun `view`, which the step of `run` reads, and wait for it: its Outcome, None
		when another run replaced it first. Stopping `run` stops it, unless a pane shows it."""
		number = view.number
		inner = Run(self, number, lambda inner: self._rerun_chain(inner, number))
		with self._lock:
			previous, view.run = view.run, inner
			view.status, view.notes, view.stale = RUNNING, (), False
		if previous is not None:
			previous.stop()
		self._update_subscription()
		self._notify(number)
		inner.start()
		while not inner.finished.wait(.05):
			if run.stopped:
				# Its input goes on when a pane shows it.
				if not view.watched:
					inner.stop()
				run.check()
		return inner.outcome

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
		self._update_subscription()

	def set_sort(self, number, sort):
		with self._lock:
			view = self._views.get(number)
			if view is not None:
				view.sort = sort

	def _publish(self, run, listing):
		"""Store a run's listing, after the changes since the run started, unless a newer
		run or Stop retired it; False then. A run whose changes cannot be followed surely
		stops, and its view keeps the rows it last published (_follow_run)."""
		listing, through = self._follow_run(run, listing)
		with self._lock:
			view = self._views.get(run.number)
			if view is None or view.run is not run or run.stopped:
				return False
			if listing is None:
				view.stale = True
			else:
				view.listing, view.through, view.within = listing, through, run.within
		self._notify(run.number)
		if listing is None:
			run.stop()
			return False
		return True

	def _finish(self, run, listing, status, notes):
		if listing is not None:
			listing, through = self._follow_run(run, listing)
		with self._lock:
			view = self._views.get(run.number)
			if view is None or view.run is not run:
				return
			if run.stale:
				view.stale = True
			elif listing is not None:
				view.listing, view.through, view.within = listing, through, run.within
			view.status, view.notes = status, notes
			view.run = None
			run.outcome = _outcome(view)
			behind = self._behind(view)
		self._update_subscription()
		self._notify(run.number)
		self._evict()
		# Changes after the run's last read are the follower's.
		if behind:
			self._wake((run.number,))

	def _behind(self, view):
		"""Under the lock: whether a shown, finished view has changes of files left to follow
		(not only the views' own publications), or lost some to the journal's window."""
		journal = self._journal()
		if journal is None or not view.watched or view.run is not None or view.stale or view.listing is None:
			return False
		through, records = journal.records(view.through)
		return records is None or any(not record.url.startswith(SCHEME) for record in records)

	def _follow_run(self, run, listing):
		"""A run's snapshot after the changes since the run started: (listing, the journal's
		sequence it reflects). The run's ops apply to each raw snapshot afresh, so each
		applies once to it. Once a change cannot be followed surely (or the run's ops
		outgrow the journal's window), the listing is None: the view keeps its last
		publication, never the raw rows, which would bring back what a change removed."""
		run.dirty = False
		if run.stale:
			return None, run.through
		with self._lock:
			view = self._views.get(run.number)
		journal = self._journal()
		if view is None:
			return listing, run.through
		root, lines, links = view.input.root, view.step.rows == LINES, bool(dict(view.step.options).get('links'))
		if journal is not None:
			through, records = journal.records(run.through)
			ops, stale = convert(records, root) if records is not None else ((), True)
			if stale or len(run.ops) + len(ops) > WINDOW:
				run.stale = True
				return None, run.through
			if ops:
				run.ops += ops
				run.edits = _Edits(run.ops)
			run.through = through
		if run.edits is not None:
			listing, stale = follow(listing, root, run.edits, lines, links, within=run.within, exists=_verifier(root))
			if stale:
				run.stale = True
				return None, run.through
		return listing, run.through

	def _update_subscription(self):
		"""Subscribe to the journal while a view is shown or running, with their roots."""
		journal = self._journal()
		with self._lock:
			self._roots = roots = tuple((view.number, _root_prefix(view.input.root).lower(), view.run)
				for view in self._views.values() if view.watched or view.run is not None)
			if roots and self._subscribed is None and journal is not None:
				journal.subscribe(self._on_record)
				self._subscribed = journal
			elif not roots and self._subscribed is not None:
				self._subscribed.unsubscribe(self._on_record)
				self._subscribed = None

	def _on_record(self, record):
		"""On the reporting thread, so it only posts: mark the views `record` may concern,
		in their root, the root or a folder above it. With live refresh off, the follower
		waits for the end of the operation, as pane reloads do."""
		if record.url.startswith(SCHEME):
			return
		finished = []
		for number, key, run in self._roots:
			for url, side_key, parent_key, name in record._sides:
				if side_key.startswith(key) or key.startswith(side_key.rstrip('/') + '/'):
					break
			else:
				continue
			if run is not None:
				run.dirty = True
			else:
				finished.append(number)
		if finished and not defer_call(self._wake, finished):
			self._wake(finished)

	def _wake(self, numbers):
		with self._follow:
			self._dirty.update(numbers)
			if self._follower is None:
				self._follower = Thread(target=self._follow_loop, name='view-follower', daemon=True)
				self._follower.start()
			else:
				self._follow.notify()

	def _follow_loop(self):
		"""The follower: applies changes to finished views. The first changes after a pause
		publish at once; while they keep coming during a publication (one operation's
		reports, live refresh on), at most once per PUBLISH_INTERVAL. Ends after
		FOLLOWER_IDLE without work."""
		published, burst = 0.0, False
		while True:
			with self._follow:
				if not self._follow.wait_for(lambda: self._dirty, FOLLOWER_IDLE):
					self._follower = None
					return
			if burst:
				delay = published + PUBLISH_INTERVAL - monotonic()
				if delay > 0:
					sleep(delay)
			with self._follow:
				numbers, self._dirty = self._dirty, set()
			for number in sorted(numbers):
				try:
					if self._follow_view(number):
						published = monotonic()
				except Exception:
					logging.getLogger(__name__).exception('Following changes in view %d failed', number)
			with self._follow:
				burst = bool(self._dirty)

	def _follow_view(self, number):
		"""Apply the changes since a shown, finished view's listing to it; True when it
		published. Stored only if the listing is still the one read: a run or another
		publication in between, and it starts again from the stored one."""
		while True:
			with self._lock:
				view = self._views.get(number)
				if view is None or not view.watched or view.run is not None or view.listing is None or view.stale:
					return False
				base, since, within = view.listing, view.through, view.within
			journal = self._journal()
			if journal is None:
				return False
			through, records = journal.records(since)
			listing, stale = base, records is None
			if not stale:
				ops, stale = convert(records, view.input.root)
				if ops and not stale:
					listing, stale = follow(base, view.input.root, _Edits(ops), view.step.rows == LINES,
						bool(dict(view.step.options).get('links')), within=within, exists=_verifier(view.input.root))
			with self._lock:
				if view.listing is not base or view.through != since or view.run is not None or \
						self._views.get(number) is not view:
					continue
				view.through, view.stale = through, stale
				if not stale:
					view.listing = listing
			if listing is base and not stale:
				return False
			self._notify(number)
			return True

	def _notify(self, number):
		file_system = self._fs
		if file_system is not None:
			file_system.notify_file_changed(str(number))

	def watch(self, number):
		with self._lock:
			view = self._views.get(number)
			if view is not None:
				view.watched += 1
			behind = view is not None and self._behind(view)
		self._update_subscription()
		# A view shown again catches up with the changes since it was last shown.
		if behind:
			self._wake((number,))

	def unwatch(self, number):
		with self._lock:
			view = self._views.get(number)
			if view is None:
				return
			view.watched = max(0, view.watched - 1)
			if view.discarded and not view.watched:
				del self._views[number]
				leaving = False
			else:
				leaving = not view.watched and view.run is not None
		self._update_subscription()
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
				if view.watched or view.held or view.run is not None or view.listing is None or not len(view.listing):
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
	target once; relative to `root`, the folder searched, or absolute below My Computer.
	For many entries it runs on a run's thread (Capture): `check` is called, and the GIL
	handed over, a piece at a time."""
	if is_view(listing.location):
		folder, names = REGISTRY.get(split(listing.location)[0]).input.root, listing.display_names
	else:
		folder, names = as_human_readable(listing.location), listing.names
	if root == MY_COMPUTER:
		# A view below My Computer: its labels are absolute.
		prefix = ''
	else:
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
	"""The folder a location searches: a folder itself, or a view's root (MY_COMPUTER for
	a view of rows from any drive, which has no folder)."""
	if is_view(url):
		return REGISTRY.get(split(url)[0]).input.root
	scheme, path = splitscheme(url)
	if scheme != 'file://':
		raise ValueError('Search needs a local folder.')
	return as_human_readable(url)


def within_of(url):
	"""The folders a view's run declared it searched (searched_prefixes), else (): what a
	later step on its rows keeps them within."""
	if not is_view(url):
		return ()
	try:
		return REGISTRY.get(split(url)[0]).within
	except FileNotFoundError:
		return ()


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


def folder_targets(listing):
	"""For a search result's `listing`: a function from a row to its target URL; None when
	its view is gone (the Size column reads folder sizes by them, Done/FSPaneArch007.md,
	part 5)."""
	try:
		view = REGISTRY.get(split(listing.location)[0])
	except FileNotFoundError:
		return None
	root = view.input.root
	prefix = _root_prefix(root)
	return lambda index: _target_url(prefix, root, listing.display_name_at(index))


def _target(view, listing, index, prefix=None):
	label = listing.display_name_at(index)
	return _target_url(prefix or _root_prefix(view.input.root), view.input.root, label)


def _target_url(prefix, root, label):
	"""The URL of `label` below `root`, whose URL and '/' is `prefix`: as_url(root\\label),
	without its path parsing for a plain relative label (no drive, no '.' or empty part)."""
	if label[1:2] == ':' or '\\\\' in label or label.startswith(('\\', '.\\')) or label.endswith('\\') or \
			'\\.\\' in label or label == '.' or label.endswith('\\.'):
		return as_url(os.path.join(root, label))
	return prefix + label.replace('\\', '/')


class Kind(NamedTuple):
	"""What a chosen row listed for its target: a folder or not, and whether its search
	followed links; a command reads the target again with that rule."""
	is_dir: bool
	links: bool


GONE = 'is no longer there'


def changed(url, kind):
	"""Why the target `url` is no longer what its row listed (`kind`), read now, uncached;
	None when it still is. A replacement of the same kind still is: no file IDs (single
	user, Done/FSPaneArch006.md)."""
	try:
		is_dir = _stat(as_human_readable(url), kind.links)[1]
	except (FileNotFoundError, NotADirectoryError):
		return GONE
	except OSError as error:
		return 'cannot be read (%s)' % (error.strerror or type(error).__name__)
	if is_dir != kind.is_dir:
		return 'is now a folder' if is_dir else 'is now a file'
	return None


def targets(urls, listing=None):
	"""The target file URLs of `urls`, each once, in order; rows that no longer exist are
	left out. Rows resolve in `listing`, the one the pane shows, when it is their view's
	(Done/FSPaneArch007.md, part 4), else in their view's latest, each read once."""
	return [url for url, kind in _chosen_targets(urls, listing)]


def _chosen_targets(urls, listing=None):
	"""(target URL, Kind) of `urls`, each target once, in order: rows resolve in `listing`,
	the one the pane shows, when it is their view's, else in their view's latest; targets
	of the current drag out of a view keep what it listed; other URLs pass as they are
	(Kind None). Rows no longer there are left out."""
	result, seen, resolved = [], set(), {}
	for url in urls:
		if is_view(url):
			number, key = split(url)
			if number not in resolved:
				try:
					view = REGISTRY.get(number)
				except FileNotFoundError:
					view = None
				shown = listing if listing is not None and listing.location == SCHEME + str(number) else \
					view.listing if view is not None else None
				links = view is not None and bool(dict(view.step.options).get('links'))
				resolved[number] = view, shown, links, _root_prefix(view.input.root) if view is not None else ''
			view, shown, links, prefix = resolved[number]
			index = shown.index_of(key) if key and shown is not None and view is not None else -1
			if index < 0:
				continue
			entry = _target(view, shown, index, prefix), Kind(shown.is_dir_at(index), links)
		else:
			entry = url, _dragged.get(url)
		if entry[0] not in seen:
			seen.add(entry[0])
			result.append(entry)
	return result


def check_targets(urls, listing=None):
	"""The targets of chosen rows, for a command that changes files (Done/FSPaneArch006.md):
	(present, problems). Each target once, resolved in `listing` (the one the pane
	shows), and read now, uncached, with its view's link rule: `present` holds (url,
	Kind) of those still at their path and of the listed kind; `problems` holds (url,
	reason) of the others. A URL that is no row passes unread, with Kind None."""
	present, problems = [], []
	for url, kind in _chosen_targets(urls, listing):
		reason = None if kind is None else changed(url, kind)
		if reason is None:
			present.append((url, kind))
		else:
			problems.append((url, reason))
	return present, problems


# The targets of the drag out of a view under way, {url: Kind}: a drop of exactly them is
# checked as a command from the view (Done/FSPaneArch006.md). Qt thread; the drag's end
# clears it (forget_drag), and a drop runs its command before that.
_dragged = {}


def drag_targets(urls, listing=None):
	"""The targets of rows dragged out of a view, each once, resolved in `listing` (the one
	the pane shows) and remembered for the drop."""
	entries = _chosen_targets(urls, listing)
	_dragged.clear()
	_dragged.update(entries)
	return [url for url, kind in entries]


def forget_drag():
	_dragged.clear()


def dragged(urls):
	"""Whether `urls` are the targets of the drag out of a view under way."""
	return bool(urls) and set(urls) == _dragged.keys()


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
	"""A location to restore after a restart: a view's root folder (the drives for a view
	below My Computer), else the location."""
	if not is_view(url):
		return url
	try:
		root = REGISTRY.get(split(url)[0]).input.root
	except FileNotFoundError:
		return None
	return as_url(root) if root != MY_COMPUTER else COMPUTER_URL


def is_pending(url):
	"""Whether `url` is a view the Search Strip shows but has not kept (not in history)."""
	if not is_view(url):
		return False
	try:
		return not REGISTRY.get(split(url)[0]).kept
	except FileNotFoundError:
		return False


def describe(url):
	"""The chain of a view as its address reads (Done/FSPaneArch007.md, part 3), with its
	status: `C:\\src › fd *.cpp › [test] rg TODO`; a step on selected items reads
	`[3 selected] rg TODO`."""
	try:
		source, chain = _chain(split(url)[0])
	except FileNotFoundError:
		return url
	crumbs = ['My Computer' if source == MY_COMPUTER else source]
	for view in chain:
		input_, label = view.input, view.step.label
		selected = _selected_count(input_)
		if selected is not None:
			label = '[{:,} selected] {}'.format(selected, label)
		elif input_.searches_items and (input_.filter_text or view is chain[0]):
			hidden = '(hidden)' if view is chain[0] and input_.hidden_shown else ''
			label = '[%s]%s %s' % (input_.filter_text, hidden, label)
		if view is not chain[-1] and view.status not in (COMPLETE, RUNNING):
			label += ' (%s)' % view.status
		crumbs.append(label)
	status = status_text(chain[-1])
	text = ' \u203a '.join(crumbs)
	return text + (' \u00b7 ' + status if status else '')


def _chain(number):
	"""(the folder the chain of view `number` starts from, '' for My Computer; its views,
	first to last), from what each step searched: a step on shown or selected items
	continues at its input's source (Done/FSPaneArch007.md, part 3), never at its parent,
	where Backspace goes. FileNotFoundError when a view of it is gone."""
	chain = [REGISTRY.get(number)]
	while chain[-1].input.searches_items and is_view(chain[-1].input.source):
		chain.append(REGISTRY.get(split(chain[-1].input.source)[0]))
	chain.reverse()
	first = chain[0]
	if first.step.kind == 'everything':
		source = dict(first.step.options).get('folder') or MY_COMPUTER
	elif first.input.searches_items and first.input.source:
		source = as_human_readable(first.input.source)
	else:
		source = first.input.root
	return source, chain


def _selected_count(input_):
	"""The count of selected items a step searched, else None; without listing their keys."""
	if input_.keys is not None:
		return len(input_.keys)
	if input_.capture is not None and input_.capture.selected:
		return len(input_.capture.entries)
	return None


def address_of(url):
	"""The address of view `url` (search://...), or None: a step on selected items, a line
	with a space at an end, or a chain whose text reads back as another has none
	(Done/FSPaneArch007.md, part 3)."""
	from fman.impl import address
	try:
		source, chain = _chain(split(url)[0])
	except FileNotFoundError:
		return None
	stages = []
	for index, view in enumerate(chain):
		step, input_ = view.step, view.input
		tool = address.TOOLS.get(step.kind)
		if tool is None or _selected_count(input_) is not None or step.query != step.query.strip():
			return None
		shown = input_.searches_items
		if shown and not input_.source:
			return None
		try:
			options = address.options_of(tool, dict(step.state))
		except ValueError:
			return None
		stages.append(address.Stage(tool, step.query, options, shown, input_.filter_text if shown else '',
			bool(shown and index == 0 and input_.hidden_shown)))
	recipe = address.Address(source, tuple(stages))
	try:
		text = address.write(recipe)
		if address.parse(text) != recipe:
			return None
	except ValueError:
		return None
	# The address rebuilds the steps that ran: not a step a plug-in made with other options.
	# Without reading settings: Everything's columns, which a comparison leaves out, are read
	# by visiting an address only (Astra 6).
	for view, stage in zip(chain, recipe.stages):
		rebuilt = _rebuilt_step(stage, source, 'folder', ())
		if (rebuilt.kind, rebuilt.query, rebuilt.rows, _comparable(rebuilt.options)) != \
				(view.step.kind, view.step.query, view.step.rows, _comparable(view.step.options)):
			return None
	return address.SCHEME + text


def _comparable(options):
	# Everything's optional columns are display settings, read when a step is made.
	return tuple(pair for pair in options if pair[0] != 'columns')


def _rebuilt_step(stage, source, scope, columns=None):
	"""The step of an address's `stage`; Everything's optional `columns` are read from its
	settings unless given."""
	if columns is None:
		generator = get_generator(stage.kind)
		columns = generator.columns() if stage.kind == 'everything' and generator is not None else ()
	return build_step(stage.kind, stage.line, scope, stage.state(), source if stage.kind == 'everything' else '',
		columns)


def check_address(url):
	"""The Address of `url`, a search:// URL; ValueError with the reason when it cannot be
	read or one of its searches is not installed."""
	from fman.impl import address
	recipe = address.parse(address.text_of(url))
	for stage in recipe.stages:
		if get_generator(stage.kind) is None:
			raise ValueError('The search %s of this address is not installed.' % stage.tool)
	return recipe


def open_address(url):
	"""The location of the last view of the address `url` (search://...): one view per step,
	each the parent of the next with its filter as the origin Go Up restores, kept and
	pending. A pane that shows one runs its chain (Registry.shown). Raises ValueError, as
	check_address does."""
	recipe = check_address(url)
	source, previous = recipe.source, None
	for stage in recipe.stages:
		if previous is None:
			parent = as_url(source) if source else COMPUTER_URL
			if stage.kind == 'everything':
				scope, input_ = ('folder' if source else 'computer'), Input(MY_COMPUTER)
			elif stage.shown:
				scope, input_ = 'shown', Input(source, (), as_url(source), stage.filter, stage.hidden)
			else:
				scope, input_ = 'folder', Input(source)
		else:
			parent, scope = SCHEME + str(previous), 'shown'
			input_ = Input(REGISTRY.get(previous).input.root, (), parent, stage.filter, False)
		number = REGISTRY.create(_rebuilt_step(stage, source, scope), input_, parent, (stage.filter, None), PENDING)
		REGISTRY.keep(number)
		previous = number
	return SCHEME + str(previous)


def discard_unshown(url):
	"""Forget the views an address made (open_address; `url`, the last) for a navigation
	that did not show them: they never ran, and nothing else leads to them."""
	try:
		source, chain = _chain(split(url)[0])
	except FileNotFoundError:
		return
	for view in chain:
		# A pending view never ran, so no pane shows it; a scan still watching it lets go of
		# it later, and remove then forgets it.
		if view.status == PENDING and view.run is None:
			REGISTRY.remove(view.number)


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
		# A search stopped because a change could not be followed says so (STALE, below).
		parts.append('stopped' if view.stale else 'stopped, Ctrl+R reruns')
	elif view.status in (LIMITED, ERROR):
		parts.append(view.status)
	parts.extend(view.notes)
	if view.stale:
		parts.append(STALE)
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

	def address(self, path):
		"""The address of view `path`, for fman.fs.query(url, 'address'): a search:// URL that
		runs its search again (Done/FSPaneArch007.md, part 3). ValueError, saying why, for a
		result that has none."""
		result = address_of(SCHEME + str(split(path)[0]))
		if result is None:
			raise ValueError(NO_ADDRESS)
		return result

	def get_default_columns(self, path):
		view, key = self._view(path)
		if view.step.rows == LINES:
			return 'core.Name', LINE_COLUMN, TEXT_COLUMN
		if view.input.root == MY_COMPUTER:
			# A file's name and its folder, which may be on any drive (Done/FindFiles003.md).
			optional = dict(view.step.options).get('columns') or ()
			return (FILE_NAME_COLUMN, FOLDER_COLUMN, 'core.Size', 'core.Modified',
				*((CREATED_COLUMN,) if 'created' in optional else ()),
				*((ATTRIBUTES_COLUMN,) if 'attributes' in optional else ()))
		return 'core.Name', 'core.Size', 'core.Modified'

	def scan(self, path, check_canceled):
		view, key = self._view(path)
		if key:
			raise NotADirectoryError(SCHEME + path)
		check_canceled()
		return view.listing if view.listing is not None else _empty(view.location, view.input.root, view.step)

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


class SearchFileSystem(FileSystem):
	"""`search://<address>` (Done/FSPaneArch007.md, part 3): an address, which a pane turns
	into views when it navigates to it (SortedFileSystemModel._set_location). Here it is
	only read: checking an address runs no search."""

	scheme = 'search://'

	def exists(self, path):
		try:
			check_address(self.scheme + path)
		except ValueError:
			return False
		return True

	def is_dir(self, existing_path):
		try:
			check_address(self.scheme + existing_path)
		except ValueError as error:
			raise FileNotFoundError(str(error)) from None
		return True

	def resolve(self, path):
		return self.scheme + path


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


# The columns of file rows below My Computer (Done/FindFiles003.md). Name and Folder sort
# natively by their provider columns, in natural order with ties in the label's order:
# the rows of a folder stay together, by name.

class FileName(Column):
	keys_depend_on_external_data = False
	display_name = 'Name'
	field = TableField(('extra', 'file_name'))

	def text(self, listing, index):
		return listing.column_at('file_name', index)

	def keys(self, listing, ascending):
		return listing.column('file_name')


class Folder(Column):
	keys_depend_on_external_data = False
	display_name = 'Folder'
	field = TableField(('extra', 'folder'))

	def text(self, listing, index):
		return listing.column_at('folder', index)

	def keys(self, listing, ascending):
		return listing.column('folder')


class Created(Column):
	keys_depend_on_external_data = False
	display_name = 'Created'
	field = TableField(('extra', 'created'))

	def text(self, listing, index):
		created = listing.column_at('created', index)
		if created is None:
			return ''
		from datetime import datetime
		from PyQt5.QtCore import QDateTime, QLocale
		try:
			timestamp = datetime.fromtimestamp(created / 1_000_000_000).timestamp()
		except (OSError, OverflowError, ValueError):
			return ''
		# As Core's Modified column shows a date.
		return QDateTime.fromMSecsSinceEpoch(int(timestamp * 1000)).toString(
			QLocale().dateTimeFormat(QLocale.ShortFormat).replace('yyyy', 'yy'))

	def keys(self, listing, ascending):
		return listing.column('created')


_ATTRIBUTE_LETTERS = ((0x1, 'R'), (0x2, 'H'), (0x4, 'S'), (0x20, 'A'), (0x400, 'L'), (0x800, 'C'), (0x4000, 'E'))


class Attributes(Column):
	"""A row's attributes as letters: Read-only, Hidden, System, Archive, Link (a reparse
	point), Compressed, Encrypted. Sorted in Python: only a step that asks for the column
	shows it, and Everything's results hold at most 10,000 rows."""
	keys_depend_on_external_data = False
	display_name = 'Attributes'

	def text(self, listing, index):
		attributes = listing.attributes_at(index)
		return ''.join(letter for bit, letter in _ATTRIBUTE_LETTERS if attributes & bit)

	def keys(self, listing, ascending):
		return listing.attributes
