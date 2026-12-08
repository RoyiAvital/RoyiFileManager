"""Find files (Everything) for the Search Strip (Done/FindFiles003.md): Everything's index
into a generated view.

The line goes to Everything as typed, with its search flags: no syntax is parsed here.
The rows are absolute paths below My Computer with the metadata Everything returns, so
nothing is read from disk. A result holds at most MAX_ROWS rows, asked for a page at a
time. It is static: the application's own changes follow through the journal, and a
row moved out of the folders that were searched leaves.
"""

from everything_search import ipc
from everything_search.instance import contains
from everything_search.ipc import NotRunning, QueryTimeout
from fman.impl.views import computer_label, is_inside, searched_prefixes
from time import sleep

KIND = 'everything'
PAGE = 1000
MAX_ROWS = 10000
# Paths are unique, so an offset means the same rows in the next page's request.
SORT = 'path'
NO_FOLDERS = 'No folders in the Everything database: Manage Everything database folders adds them.'
CLOSED = 'Everything plug-in is closed.'


def query_text(line, folder, options):
	"""(text, search flags) of the request for the strip's `line`: the line as typed, with
	the flags of the strip's buttons. A `folder` scope puts Everything's term for "in this
	folder and below" before it: quoted, with one `\\` at its end, and kept clear of the
	flags and of accents (without `diacritics:` the term for `cafe` also finds `café`).
	With Regex on, the line is one expression: it goes as `regex:"..."` beside that term."""
	flags = (ipc.MATCH_CASE if options.get('match_case') else 0) | \
		(ipc.MATCH_WHOLE_WORD if options.get('whole_words') else 0) | \
		(ipc.MATCH_PATH if options.get('match_path') else 0) | (ipc.REGEX if options.get('regex') else 0)
	if not folder:
		return line, flags
	scope = 'diacritics:nocase:noww:"%s\\"' % folder.rstrip('\\')
	if not line:
		return scope, flags & ~ipc.REGEX
	if flags & ipc.REGEX:
		if '"' in line:
			raise ValueError('A regular expression with a folder scope cannot hold "; use \\x22.')
		return '%s regex:"%s"' % (scope, line), flags & ~ipc.REGEX
	return scope + ' ' + line, flags


class _Stop:
	"""A request's cancel: its run stopped."""

	def __init__(self, sink):
		self._sink = sink

	def is_set(self):
		return self._sink.stopped


class EverythingGenerator:
	"""`read_settings()` gives (data, Settings) and `get_service(settings)` the running
	service, both safe on any thread; `notify(message)` shows a status message."""
	kind = KIND

	def __init__(self, read_settings, get_service, notify=lambda message: None):
		self._read_settings, self._get_service, self._notify = read_settings, get_service, notify

	# -- For the Search Strip --------------------------------------------------------------

	def folders(self):
		"""The folders of the Everything database: what My Computer covers in this mode."""
		return self._read_settings()[1].folders

	def columns(self):
		"""The optional columns a new result shows."""
		return self._read_settings()[1].columns

	@staticmethod
	def covers(folders, folder):
		"""Whether `folder` is in the database: one of `folders` or inside one."""
		return any(contains(root, folder) for root in folders)

	@staticmethod
	def add_folder(pane, folder):
		pane.run_command('add_folder_to_everything_database', {'folder': folder})

	# -- The run ---------------------------------------------------------------------------

	def run(self, request, sink):
		options = request.options
		settings = self._read_settings()[1]
		if not settings.folders:
			raise ValueError(NO_FOLDERS)
		service = self._get_service(settings)
		state = self._ready(service, sink)
		folder = options.get('folder') or ''
		searched = (folder,) if folder else settings.folders
		sink.within(searched)
		prefixes = searched_prefixes(searched)
		text, flags = query_text(options.get('query', ''), folder, options)
		created = 'created' in (options.get('columns') or ())
		fields = ipc.VIEW_FLAGS | (ipc.DATE_CREATED if created else 0)
		offset = total = 0
		while offset < MAX_ROWS:
			sink.check()
			if service.closed:
				raise RuntimeError(CLOSED)
			try:
				results = service.client.query(settings.instance, state.identity, text, min(PAGE, MAX_ROWS - offset),
					SORT, ipc.VIEW_TIMEOUT_MS, offset=offset, search_flags=flags, request_flags=fields, cancel=_Stop(sink))
			except QueryTimeout as error:
				# Stop ends the run as stopped; a deadline as an error, with the rows so far.
				sink.check()
				raise OSError(str(error)) from error
			except NotRunning as error:
				if service.closed:
					raise RuntimeError(CLOSED) from error
				service.manager.invalidate(state, str(error))
				raise OSError('%s Ctrl+R searches again.' % error) from error
			if service.closed or service.manager.snapshot() != state:
				raise RuntimeError('Everything was restarted during the search: Ctrl+R searches again.')
			total, hits = results.total, results.hits
			if not hits:
				break
			self._add(sink, hits, prefixes, created)
			# By the rows returned, shown or not: a short last page is the end, not a gap.
			offset += len(hits)
			if offset >= total:
				break
		if total > offset:
			# The rows shown: a repeated or refused row was returned but is not one.
			sink.limited = '{:,} of {:,}'.format(sink.count(), total)

	def _ready(self, service, sink):
		"""The service's state once Everything runs, waited for in slices Stop interrupts."""
		state, said = service.manager.snapshot(), False
		while state.status == 'starting':
			if not said:
				self._notify('Starting Everything\u2026')
				said = True
			sink.check()
			sleep(.05)
			if service.closed:
				raise RuntimeError(CLOSED)
			state = service.manager.snapshot()
		if state.status == 'error':
			raise RuntimeError(state.error)
		if state.status != 'ready':
			raise RuntimeError(CLOSED if service.closed else NO_FOLDERS)
		return state

	@staticmethod
	def _add(sink, hits, prefixes, created):
		"""A page's rows with the metadata of its reply. A row outside the searched folders,
		or one that is no file or folder on a drive, is counted as skipped, never shown."""
		paths, is_dir, sizes, mtimes, attributes, created_ns = [], [], [], [], [], []
		for hit in hits:
			try:
				path = computer_label(hit.path)
			except ValueError:
				path = None
			if path is None or not is_inside(path, prefixes):
				sink.skip('skipped')
				continue
			paths.append(path)
			is_dir.append(hit.is_folder)
			# A folder's size is unknown, as in a result of fd.
			sizes.append(None if hit.is_folder else hit.size)
			mtimes.append(hit.modified_ns)
			attributes.append(hit.attributes)
			created_ns.append(hit.created_ns)
		sink.add_entries(paths, is_dir, sizes, mtimes, attributes, created_ns if created else None)
