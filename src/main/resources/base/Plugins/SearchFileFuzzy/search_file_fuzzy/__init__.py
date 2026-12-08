from contextlib import ExitStack
from datetime import datetime
from threading import Event

from fman import ApplicationCommand, DirectoryPaneCommand, QuicksearchItem, \
	Task, clear_status_message, load_json, load_settings, save_settings, show_quicksearch, \
	show_status_message, submit_task
from fman.impl.status_bar import format_size
from fman.impl.util.qt.thread import run_in_main_thread
from fman.impl.views import is_view, root_of
from fman.url import as_human_readable, dirname

from search_file_fuzzy.indexer import build_index, index_listing, index_result
from search_file_fuzzy.matcher import Matcher


_DEFAULT_SETTINGS = {
	'mode': 'fuzzy',
	'max_recursive_entries': 50_000,
	'max_results': 100,
	'show_metadata': False,
}


class SearchFilesInCurrentFolder(DirectoryPaneCommand):
	category = 'Search'
	aliases = ('Find files in current folder',)

	def __call__(self, mode=None, query='', metadata=None):
		_search(self.pane, recursive=False, mode=mode, query=query, metadata=metadata)


class SearchFilesRecursively(DirectoryPaneCommand):
	category = 'Search'
	aliases = ('Find files recursively', 'Find files in subfolders')

	def __call__(self, mode=None, query='', metadata=None):
		_search(self.pane, recursive=True, mode=mode, query=query, metadata=metadata)


class ToggleSearchResultMetadata(ApplicationCommand):
	category = 'Search'
	aliases = ('Toggle find result metadata', 'Toggle modified date and size in find results')

	def is_visible(self):
		return True

	def __call__(self):
		enabled = not _get_settings()['show_metadata']
		configured = load_settings('SearchFileFuzzy.yaml', default={})
		values = dict(configured) if isinstance(configured, dict) else {}
		values['show_metadata'] = enabled
		try:
			save_settings('SearchFileFuzzy.yaml', values)
		except ValueError as error:
			show_status_message('Find result metadata settings conflict: %s' % error, timeout_secs=5)
			return
		except OSError as error:
			show_status_message('Could not save find result metadata: %s' % error, timeout_secs=5)
			return
		show_status_message('Find result metadata: %s' % ('On' if enabled else 'Off'), timeout_secs=3)


class _IndexFiles(Task):
	def __init__(self, build, stale):
		super().__init__('Indexing files')
		self.build = build
		self.stale = stale
		self.index = None

	def check_canceled(self):
		super().check_canceled()
		if self.stale.is_set():
			raise self.Canceled()

	def __call__(self):
		self.check_canceled()
		index = self.build(self.check_canceled)
		self.check_canceled()
		self.index = index


def _search(pane, recursive, mode=None, query='', metadata=None):
	settings = _get_settings(mode, metadata)
	with ExitStack() as subscriptions:
		# Leaving or closing the pane cancels indexing and the choice (Done/FSPaneArch007.md, part 6).
		stale = Event()
		subscriptions.callback(pane.on_path_changed(stale.set))
		subscriptions.callback(pane.on_closed(stale.set))
		root_url = pane.get_path()
		limit, collect = settings['max_recursive_entries'], settings['show_metadata']
		include_hidden = _pane_shows_hidden_files(pane)
		def check():
			if stale.is_set():
				raise Task.Canceled()
		show_status_message('Indexing files...')
		index = None
		indexing_error = None
		try:
			from fman.listing import Listing
			getter = getattr(pane, 'get_listing', None)
			listing = getter() if callable(getter) else None
			shown = isinstance(listing, Listing) and listing.location == root_url
			# Built from the rows in memory, or by reading folders (then a Task with metadata).
			in_memory = shown and not recursive
			if shown and is_view(root_url):
				# A search result: its rows as shown, and the files of its folder rows.
				root = root_of(root_url)
				build = lambda check: index_result(listing, root, recursive, limit, include_hidden, collect, check)
			elif in_memory and not any(attributes & 0x400 for attributes in listing.attributes):
				build = lambda check: index_listing(listing, limit, include_hidden, collect, check)
			else:
				in_memory = False
				build = lambda check: build_index(root_url, recursive=recursive, max_entries=limit,
					include_hidden=include_hidden, collect_metadata=collect, check_canceled=check)
			if collect and not in_memory:
				task = _IndexFiles(build, stale)
				submit_task(task)
				index = task.index
			else:
				index = build(check)
		except Task.Canceled:
			pass
		except OSError as error:
			indexing_error = error
		finally:
			clear_status_message()
		if stale.is_set() or pane.get_path() != root_url:
			return
		if indexing_error is not None:
			show_status_message(
				'Could not index %s: %s' % (as_human_readable(root_url), indexing_error),
				timeout_secs=5
			)
			return
		if index is None:
			show_status_message('Find files canceled.', timeout_secs=3)
			return
		_show_results(pane, index, settings, query, stale)


def _pane_shows_hidden_files(pane):
	settings = load_json('Panes.json', default=[])
	if not isinstance(settings, list) or not settings:
		return False
	pane_index = pane.window.get_panes().index(pane)
	if pane_index >= len(settings) or not isinstance(settings[pane_index], dict):
		return False
	return settings[pane_index].get('show_hidden_files', False) is True


def _show_results(pane, index, settings, query, stale):
	if not index.entries:
		show_status_message('No files found.', timeout_secs=3)
		return

	matcher = Matcher(
		index.entries, mode=settings['mode'],
		max_results=settings['max_results']
	)

	def get_items(current_query):
		if stale.is_set():
			return
		for entry, highlights in matcher.matches(current_query):
			yield QuicksearchItem(
				entry.url, title=entry.relative_path.replace('/', '\\'),
				highlight=highlights,
				description=(describe_metadata(entry) or ' ') if settings['show_metadata'] else ''
			)

	if stale.is_set():
		return
	result = show_quicksearch(get_items, query=query)
	if stale.is_set():
		return
	notes = []
	if index.truncated:
		notes.append('File list limited to the first %s entries.' % settings['max_recursive_entries'])
	if index.skipped:
		notes.append('%d folder row%s skipped: gone, unreadable or now a link.' %
			(index.skipped, '' if index.skipped == 1 else 's'))
	if notes:
		show_status_message(' '.join(notes), timeout_secs=3)
	if result and result[1]:
		_reveal(pane, result[1])
		pane.run_command('open_directory', {'url': result[1]})


@run_in_main_thread
def _reveal(pane, url):
	"""A chosen file of the pane that its Filter Bar text hides: clear the text, so the cursor
	can take it (Done/FSPaneArch007.md, part 6)."""
	widget = pane._widget
	if not widget.get_filter_text() or dirname(url) != widget.get_location():
		return
	try:
		widget._file_view.model().find(url)
	except ValueError:
		widget.set_filter_text('')


def describe_metadata(entry):
	parts = []
	if entry.modified_ns is not None:
		try:
			parts.append(datetime.fromtimestamp(entry.modified_ns / 1_000_000_000).strftime('%Y-%m-%d %H:%M'))
		except (OverflowError, OSError, ValueError):
			pass
	if entry.size_bytes is not None:
		parts.append(format_size(entry.size_bytes))
	return ', '.join(parts)


def _get_settings(mode=None, metadata=None):
	configured = load_settings(
		'SearchFileFuzzy.yaml', default=_DEFAULT_SETTINGS.copy()
	)
	result = _DEFAULT_SETTINGS.copy()
	if isinstance(configured, dict):
		result.update(configured)
	result.pop('include_hidden', None)
	if mode is not None:
		result['mode'] = mode
	if result['mode'] not in ('fuzzy', 'regular'):
		result['mode'] = _DEFAULT_SETTINGS['mode']
	result['max_recursive_entries'] = _positive_int(
		result['max_recursive_entries'],
		_DEFAULT_SETTINGS['max_recursive_entries']
	)
	result['max_results'] = _positive_int(
		result['max_results'], _DEFAULT_SETTINGS['max_results']
	)
	if metadata is not None:
		result['show_metadata'] = metadata
	if not isinstance(result['show_metadata'], bool):
		result['show_metadata'] = False
	return result


def _positive_int(value, default):
	try:
		value = int(value)
	except (TypeError, ValueError):
		return default
	return value if value > 0 else default