from fman.impl import views
from fman.impl.journal import MOVED, REMOVED, Journal
from fman.impl.views import COMPLETE, ERROR, EXPIRED, LIMITED, LINES, STOPPED, Input, Registry, Step, ViewFileSystem
from fman.listing import Listing, reconcile
from fman.url import as_url
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

import os


class Generator:
	"""Adds `paths` (or line tuples) and, with `hold`, waits for it before adding `later`."""
	kind = 'names'

	def __init__(self, paths=(), later=(), hold=None, lines=False):
		self.paths, self.later, self.hold, self.lines = paths, later, hold, lines
		self.requests = []
		self.added = Event()

	def run(self, request, sink):
		self.requests.append(request)
		self._add(sink, self.paths)
		self.added.set()
		if self.hold is not None:
			while not self.hold.wait(.01):
				sink.check()
			self._add(sink, self.later)

	def _add(self, sink, items):
		for item in items:
			if self.lines:
				sink.add_line(*item)
			elif not sink.add(item):
				return


class ViewsTest(TestCase):
	def setUp(self):
		temporary = TemporaryDirectory()
		self.addCleanup(temporary.cleanup)
		self.root = Path(temporary.name).resolve()
		(self.root / 'src').mkdir()
		(self.root / 'src' / 'a.cpp').write_bytes(b'12345')
		(self.root / 'b.txt').write_bytes(b'')
		self.journal = Journal()
		self.registry = Registry()
		self.fs = ViewFileSystem(self.registry)
		self.fs._attach(self.journal)
		self.records = []
		self.journal.subscribe(self.records.append)
		previous = dict(views._generators)
		self.addCleanup(lambda: (views._generators.clear(), views._generators.update(previous)))
		patcher = patch.object(views, 'REGISTRY', self.registry)
		patcher.start()
		self.addCleanup(patcher.stop)

	def view(self, generator, step=None, input_=None, parent=None):
		views.register_generator(generator)
		step = step or Step(generator.kind, '*.cpp')
		number = self.registry.create(step, input_ or Input(str(self.root)), parent or as_url(str(self.root)))
		return number, self.registry.start(number)

	def finish(self, run):
		self.assertTrue(run.finished.wait(5))

	def test_rows_publish_with_metadata_and_resolve_to_their_targets(self):
		number, run = self.view(Generator(('src/a.cpp', 'b.txt', 'src')))
		self.finish(run)
		view = self.registry.get(number)
		self.assertEqual(COMPLETE, view.status)
		listing = self.fs.scan(str(number), lambda: None)
		self.assertEqual('view://%d' % number, listing.location)
		self.assertEqual(('src|a.cpp', 'b.txt', 'src'), listing.names)
		self.assertEqual(('src\\a.cpp', 'b.txt', 'src'), listing.labels)
		self.assertEqual((5, 0, None), listing.sizes)
		self.assertEqual((False, False, True), listing.is_dir)
		self.assertEqual(as_url(str(self.root / 'src' / 'a.cpp')), self.fs.resolve('%d/src|a.cpp' % number))
		self.assertEqual('view://%d' % number, self.fs.resolve(str(number)))
		self.assertTrue(self.fs.is_dir('%d/src' % number))
		self.assertFalse(self.fs.exists('%d/missing' % number))
		self.assertEqual(('core.Name', 'core.Size', 'core.Modified'), self.fs.get_default_columns(str(number)))
		# Each publication is a journal record for the view's location, which reloads its panes.
		self.assertTrue(self.records)
		self.assertTrue(all(record.url == 'view://%d' % number and record.kind == 'changed' for record in self.records))

	def test_identities_keep_marks_across_publications(self):
		hold = Event()
		number, run = self.view(Generator(('b.txt',), ('src/a.cpp',), hold))
		first = self.wait_rows(number, 1)
		hold.set()
		self.finish(run)
		second = self.registry.listing(number)
		self.assertEqual(2, len(second))
		self.assertEqual({0: second.index_of('b.txt')}, reconcile(first, second))

	def wait_rows(self, number, count):
		from time import monotonic, sleep
		deadline = monotonic() + 5
		while monotonic() < deadline:
			listing = self.registry.listing(number)
			if listing is not None and len(listing) >= count:
				return listing
			sleep(.01)
		self.fail('No publication of %d rows' % count)

	def test_rows_publish_before_their_metadata_is_read(self):
		hold, release = Event(), Event()
		read = views._metadata
		def slow(paths, follow):
			release.wait(5)
			return read(paths, follow)
		with patch.object(views, '_metadata', slow):
			number, run = self.view(Generator(('b.txt', 'src/a.cpp'), (), hold))
			self.assertEqual((None, None), self.wait_rows(number, 2).sizes)
			hold.set()
			release.set()
			self.finish(run)
		self.assertEqual((0, 5), self.registry.listing(number).sizes)

	def test_the_first_publication_is_capped_and_flat_rows_need_no_labels(self):
		hold = Event()
		with patch.object(views, 'FIRST_ROWS', 2):
			number, run = self.view(Generator(('b.txt', 'c.txt', 'd.txt'), ('src/a.cpp',), hold))
			first = self.wait_rows(number, 1)
			self.assertEqual(('b.txt', 'c.txt'), first.names)
			self.assertIsNone(first.labels)
			# The next publication waits a second; the status counts every row found.
			self.assertTrue(views.status_text(self.registry.get(number)).startswith('3 items'))
			hold.set()
			self.finish(run)
		self.assertEqual(('b.txt', 'c.txt', 'd.txt', 'src\\a.cpp'), self.registry.listing(number).display_names)

	def test_a_dense_folder_is_read_with_one_scan_as_os_stat_reads_its_rows(self):
		(self.root / 'src' / 'b.md').write_bytes(b'xy')
		class Batch:
			kind = 'names'
			def run(self, request, sink):
				sink.add_paths(('src/a.cpp', 'src/b.md', 'b.txt', 'src', 'src/gone.txt'))
		def metadata():
			# One row is read while the tool runs; the others after it.
			with patch.object(views, 'STAT_CHUNK', 1):
				number, run = self.view(Batch())
				self.finish(run)
			listing = self.registry.listing(number)
			return listing.is_dir, listing.sizes, listing.mtimes_ns, listing.attributes
		expected = metadata()
		self.assertEqual((False, False, False, True, False), expected[0])
		with patch.object(views, 'DENSE_ROWS', 1), patch.object(views, '_scan', wraps=views._scan) as scan:
			self.assertEqual(expected, metadata())
		self.assertEqual(2, scan.call_count)

	def test_a_stopped_run_keeps_its_rows_and_rejects_later_output(self):
		hold = Event()
		generator = Generator(('b.txt',), ('src/a.cpp',), hold)
		number, run = self.view(generator)
		self.assertTrue(generator.added.wait(5))
		self.registry.stop(number)
		hold.set()
		self.finish(run)
		view = self.registry.get(number)
		self.assertEqual(STOPPED, view.status)
		self.assertEqual(('b.txt',), view.listing.names)

	def test_a_newer_run_retires_the_previous_one(self):
		hold = Event()
		old = Generator(('b.txt',), ('src/a.cpp',), hold)
		number, first = self.view(old)
		self.assertTrue(old.added.wait(5))
		views.register_generator(Generator(('src',)))
		second = self.registry.start(number)
		hold.set()
		self.finish(first)
		self.finish(second)
		self.assertEqual(('src',), self.registry.listing(number).names)
		self.assertEqual(COMPLETE, self.registry.get(number).status)

	def test_repeated_rows_count_once_and_max_limits_the_view(self):
		generator = Generator(('b.txt', 'b.txt', 'src', 'src/a.cpp'))
		views.register_generator(generator)
		number = self.registry.create(Step('names', 'x', options=(('max', 2),)), Input(str(self.root)), '')
		run = self.registry.start(number)
		self.finish(run)
		view = self.registry.get(number)
		self.assertEqual(('b.txt', 'src'), view.listing.names)
		self.assertEqual(LIMITED, view.status)
		self.assertIn('max:2 reached', view.notes)

	def test_line_rows_carry_line_text_and_spans_but_no_metadata(self):
		generator = Generator((('src/a.cpp', 3, 'a TODO b', ((2, 6),)), ('src/a.cpp', 10, 'TODO', ((0, 4),))), lines=True)
		number, run = self.view(generator, Step('names', 'TODO', rows=LINES))
		self.finish(run)
		listing = self.registry.listing(number)
		self.assertEqual(('src|a.cpp:3', 'src|a.cpp:10'), listing.names)
		self.assertEqual((3, 10), listing.column('line'))
		self.assertEqual(('2-6', '0-4'), listing.column('spans'))
		self.assertEqual((None, None), listing.sizes)
		self.assertEqual(('core.Name', views.LINE_COLUMN, views.TEXT_COLUMN), self.fs.get_default_columns(str(number)))
		self.assertEqual(10, views.line_of('view://%d/src|a.cpp:10' % number))
		target = as_url(str(self.root / 'src' / 'a.cpp'))
		self.assertEqual([target], views.targets(['view://%d/src|a.cpp:3' % number, 'view://%d/src|a.cpp:10' % number]))
		other = as_url(str(self.root / 'b.txt'))
		self.assertEqual([target, other], views.targets(['view://%d/src|a.cpp:3' % number, other,
			'view://%d/gone|x.cpp:1' % number, 'view://%d/src|a.cpp:10' % number, other]))

	def test_a_failing_generator_marks_the_view(self):
		class Failing:
			kind = 'names'
			def run(self, request, sink):
				sink.add('b.txt')
				raise ValueError('fd exited with code 2')
		number, run = self.view(Failing())
		self.finish(run)
		view = self.registry.get(number)
		self.assertEqual(ERROR, view.status)
		self.assertIn('fd exited with code 2', view.notes)
		self.assertEqual(('b.txt',), view.listing.names)

	def test_leaving_a_running_view_stops_it(self):
		hold = Event()
		generator = Generator(('b.txt',), (), hold)
		number, run = self.view(generator)
		self.assertTrue(generator.added.wait(5))
		with patch.object(views, 'LEAVE_GRACE', .01):
			self.fs.watch(str(number))
			self.fs.unwatch(str(number))
			self.finish(run)
		self.assertEqual(STOPPED, self.registry.get(number).status)

	def test_old_views_nobody_shows_expire_beyond_the_retained_rows(self):
		numbers = []
		for paths in (('b.txt',), ('src', 'b.txt')):
			number, run = self.view(Generator(paths))
			self.finish(run)
			numbers.append(number)
		self.fs.watch(str(numbers[1]))
		with patch.object(views, 'RETAINED_ROWS', 2):
			self.registry._evict()
		first, second = (self.registry.get(number) for number in numbers)
		self.assertEqual(EXPIRED, first.status)
		self.assertIsNone(first.listing)
		self.assertEqual(0, len(self.fs.scan(str(numbers[0]), lambda: None)))
		self.assertEqual(COMPLETE, second.status)

	def test_a_listing_a_step_captured_counts_once_in_the_retained_rows(self):
		from array import array
		parent, run = self.view(Generator(('src', 'b.txt')))
		self.finish(run)
		listing = self.registry.get(parent).listing
		capture = views.Capture(listing, array('I', (0, 1)), str(self.root))
		child, run = self.view(Generator(('b.txt',)), input_=Input(str(self.root), capture=capture))
		self.finish(run)
		with patch.object(views, 'RETAINED_ROWS', 2):
			self.registry._evict()
		# The parent's two rows stay in memory with the child's capture: the child expires too.
		self.assertEqual((EXPIRED, EXPIRED), tuple(self.registry.get(number).status for number in (parent, child)))

	def test_a_discarded_view_stays_readable_until_its_pane_leaves_it(self):
		hold = Event()
		self.addCleanup(hold.set)
		number, run = self.view(Generator(('b.txt',), hold=hold))
		self.fs.watch(str(number))
		self.registry.remove(number)
		self.finish(run)
		self.assertEqual(STOPPED, self.registry.get(number).status)
		self.fs.unwatch(str(number))
		with self.assertRaises(FileNotFoundError):
			self.registry.get(number)
		# No pane shows it: it goes at once.
		number, run = self.view(Generator(('b.txt',)))
		self.finish(run)
		self.registry.remove(number)
		with self.assertRaises(FileNotFoundError):
			self.registry.get(number)

	def test_an_error_after_stop_is_a_stop(self):
		# Stop kills the tool: its output can then end mid-record.
		class Truncated:
			kind = 'names'
			started = Event()
			def run(self, request, sink):
				sink.add('b.txt')
				self.started.set()
				while True:
					try:
						sink.check()
					except views.Stopped:
						raise ValueError('Incomplete fd output record.')
					Event().wait(.005)
		generator = Truncated()
		number, run = self.view(generator)
		self.assertTrue(generator.started.wait(5))
		self.registry.stop(number)
		self.finish(run)
		view = self.registry.get(number)
		self.assertEqual((STOPPED, ()), (view.status, view.notes))

	def test_rerun_reruns_the_input_view_and_reapplies_its_filter_text(self):
		names = Generator(('b.txt', 'src/a.cpp'))
		parent, run = self.view(names)
		self.finish(run)

		class Contents:
			kind = 'contents'
			def __init__(self):
				self.items = []
			def run(self, request, sink):
				self.items.append(request.items)
				for relative, is_dir, size in request.items:
					sink.add(relative)
		contents = Contents()
		views.register_generator(contents)
		listing = self.registry.listing(parent)
		capture = views.Capture(listing, [1], str(self.root))
		input_ = Input(str(self.root), None, 'view://%d' % parent, 'cpp', capture=capture)
		child = self.registry.create(Step('contents', 'TODO', 'shown'), input_, 'view://%d' % parent)
		self.finish(self.registry.start(child))
		self.assertEqual(('src|a.cpp',), views.Capture(listing, [1], str(self.root), selected=True).keys())
		names.paths = ('b.txt', 'src/a.cpp', 'src/c.cpp')
		(self.root / 'src' / 'c.cpp').write_bytes(b'')
		run = self.registry.rerun(child)
		self.finish(run)
		self.assertEqual(2, len(names.requests))
		self.assertEqual([(('src\\a.cpp', False, 5),), (('src\\a.cpp', False, 5), ('src\\c.cpp', False, 0))],
			contents.items)
		self.assertEqual(('src|a.cpp', 'src|c.cpp'), self.registry.listing(child).names)

	def test_breadcrumbs_show_the_chain_and_the_status(self):
		number, run = self.view(Generator(('b.txt',)))
		self.finish(run)
		self.assertEqual('%s \u203a fd *.cpp \u00b7 1 items' % self.root, views.describe('view://%d' % number))
		self.assertEqual(as_url(str(self.root)), views.root_folder('view://%d' % number))

	def url(self, relative):
		return as_url(str(self.root / relative))

	def wait_labels(self, number, labels):
		from time import monotonic, sleep
		deadline = monotonic() + 5
		while monotonic() < deadline:
			listing = self.registry.listing(number)
			if listing is not None and listing.display_names == labels:
				return
			sleep(.01)
		self.fail('Labels %r, not %r' % (self.registry.listing(number).display_names, labels))

	def test_targets_resolve_in_the_shown_listing_and_are_read_now(self):
		number, run = self.view(Generator(('b.txt', 'src/a.cpp', 'src')))
		self.finish(run)
		shown, row = self.registry.listing(number), lambda key: 'view://%d/%s' % (number, key)
		# The registry's latest listing maps the key elsewhere than the pane still shows.
		(self.root / 'c.txt').write_bytes(b'')
		self.registry.get(number).listing = views.follow(shown, str(self.root), views._Edits([(MOVED, 'b.txt', 'c.txt')]))[0]
		self.assertEqual(([(self.url('b.txt'), views.Kind(False, False))], []), views.check_targets([row('b.txt')], shown))
		self.assertEqual([self.url('c.txt')], views.targets([row('b.txt')]))
		# Read now: a file replaced by a folder, and one gone, are left out with their reason.
		(self.root / 'b.txt').unlink()
		(self.root / 'b.txt').mkdir()
		(self.root / 'src' / 'a.cpp').unlink()
		present, problems = views.check_targets([row('b.txt'), row('src|a.cpp'), row('src'), row('b.txt')], shown)
		self.assertEqual([(self.url('src'), views.Kind(True, False))], present)
		self.assertEqual([(self.url('b.txt'), 'is now a folder'), (self.url('src/a.cpp'), 'is no longer there')], problems)

	def test_a_running_view_that_cannot_follow_surely_keeps_its_rows_and_stops(self):
		journal = Journal(window=4)
		self.fs._attach(journal)
		hold = Event()
		number, run = self.view(Generator(('b.txt', 'src/a.cpp'), ('src',), hold))
		self.wait_rows(number, 2)
		journal.publish(REMOVED, self.url('b.txt'))
		self.wait_labels(number, ('src\\a.cpp',))
		# Records the run never read leave the journal's window: it cannot follow surely.
		for index in range(5):
			journal.publish(views.CHANGED, as_url('C:\\elsewhere%d' % index))
		with patch.object(views, 'PUBLISH_INTERVAL', .05):
			hold.set()
			self.finish(run)
		view = self.registry.get(number)
		self.assertTrue(view.stale)
		# Never the raw rows: b.txt was deleted and stays out.
		self.assertEqual(('src\\a.cpp',), view.listing.display_names)
		self.assertTrue(views.status_text(view).endswith(views.STALE))

	def test_separate_changes_follow_at_once_and_an_idle_view_starts_no_follower(self):
		from time import monotonic
		number, run = self.view(Generator(('b.txt', 'src/a.cpp')))
		self.finish(run)
		self.registry.watch(number)
		self.assertIsNone(self.registry._follower)
		with patch.object(views, 'PUBLISH_INTERVAL', 30):
			self.journal.publish(REMOVED, self.url('b.txt'))
			self.wait_labels(number, ('src\\a.cpp',))
			started = monotonic()
			self.journal.publish(REMOVED, self.url('src/a.cpp'))
			self.wait_labels(number, ())
		self.assertLess(monotonic() - started, 5)

	def test_a_drag_resolves_in_the_shown_rows_until_it_ends(self):
		number, run = self.view(Generator(('b.txt',)))
		self.finish(run)
		shown = self.registry.listing(number)
		(self.root / 'c.txt').write_bytes(b'')
		self.registry.get(number).listing = views.follow(shown, str(self.root), views._Edits([(MOVED, 'b.txt', 'c.txt')]))[0]
		urls = views.drag_targets(['view://%d/b.txt' % number], shown)
		self.assertEqual([self.url('b.txt')], urls)
		self.assertTrue(views.dragged(urls))
		views.forget_drag()
		self.assertFalse(views.dragged(urls))

	def test_a_target_url_is_the_root_joined_to_its_label(self):
		for root, label in (('C:\\', 'a.txt'), ('C:\\r', 'sub\\a b.txt'), ('\\\\server\\share', 'x\\y.txt'),
				('C:\\r', '.git\\config'), ('C:\\r', 'sub\\.\\a.txt'), ('C:\\r', 'a.txt.'), ('C:\\r', 'D:\\x\\y.txt'),
				('C:\\r', '\\\\server\\share\\y.txt')):
			with self.subTest(root=root, label=label):
				self.assertEqual(as_url(os.path.join(root, label)), views._target_url(views._root_prefix(root), root, label))

	def test_a_shown_view_follows_changes_and_subscribes_only_while_shown_or_running(self):
		hold = Event()
		number, run = self.view(Generator(('b.txt',), ('src/a.cpp',), hold))
		self.assertIs(self.journal, self.registry._subscribed)
		hold.set()
		self.finish(run)
		self.assertIsNone(self.registry._subscribed)
		# A change while no pane shows it is caught up when one does.
		self.journal.publish(MOVED, self.url('src/a.cpp'), self.url('a.cpp'))
		(self.root / 'src' / 'a.cpp').rename(self.root / 'a.cpp')
		self.registry.watch(number)
		self.assertIs(self.journal, self.registry._subscribed)
		self.wait_labels(number, ('b.txt', 'a.cpp'))
		self.assertEqual(('b.txt', 'src|a.cpp'), self.registry.listing(number).names)
		self.journal.publish(REMOVED, self.url('b.txt'))
		self.wait_labels(number, ('a.cpp',))
		self.registry.unwatch(number)
		self.assertIsNone(self.registry._subscribed)

	def test_a_batch_read_before_a_delete_and_published_after_it_stays_out(self):
		hold = Event()
		number, run = self.view(Generator(('src/a.cpp',), ('b.txt',), hold))
		self.wait_rows(number, 1)
		self.journal.publish(REMOVED, self.url('b.txt'))
		hold.set()
		self.finish(run)
		self.assertEqual(('src\\a.cpp',), self.registry.listing(number).display_names)
		# A new run follows from its own start.
		self.finish(self.registry.rerun(number))
		self.assertEqual(('src\\a.cpp', 'b.txt'), self.registry.listing(number).display_names)

	def test_a_change_reported_while_a_publication_is_built_is_followed(self):
		follow_run, reported = self.registry._follow_run, []
		def late(run, listing):
			result = follow_run(run, listing)
			if not reported:
				reported.append(self.journal.publish(REMOVED, self.url('b.txt')))
			return result
		number = self.registry.create(Step('names', '*.cpp'), Input(str(self.root)), as_url(str(self.root)))
		views.register_generator(Generator(('b.txt', 'src/a.cpp')))
		self.registry.watch(number)
		with patch.object(self.registry, '_follow_run', late):
			self.finish(self.registry.start(number))
		self.wait_labels(number, ('src\\a.cpp',))

	def test_with_live_refresh_off_a_view_follows_at_the_end_of_the_operation(self):
		from fman.impl.model.file_watcher import deferred_refresh
		number, run = self.view(Generator(('b.txt', 'src/a.cpp')))
		self.finish(run)
		self.registry.watch(number)
		with patch.object(self.registry, '_wake') as wake:
			with deferred_refresh():
				self.journal.publish(REMOVED, self.url('b.txt'))
				self.journal.publish(REMOVED, self.url('src/a.cpp'))
				wake.assert_not_called()
			wake.assert_called_once_with({number})

	def test_a_change_it_cannot_follow_surely_makes_the_view_stale(self):
		from time import monotonic, sleep
		number, run = self.view(Generator(('b.txt', 'src/a.cpp')))
		self.finish(run)
		self.registry.watch(number)
		self.journal.publish(REMOVED, self.url('B.TXT'))
		deadline = monotonic() + 5
		while not self.registry.get(number).stale and monotonic() < deadline:
			sleep(.01)
		self.assertTrue(views.status_text(self.registry.get(number)).endswith(views.STALE))
		self.assertEqual(('b.txt', 'src\\a.cpp'), self.registry.listing(number).display_names)


class OneFolderPlugInsTest(TestCase):
	"""Commands written for one folder refuse a search result's rows at their own boundary,
	taking only file:// URLs (Done/FSPaneArch006.md, FSPaneArch007 F01). Compare resolves
	rows to their files and only reads them, so it works in a result."""

	def test_each_refuses_a_search_result(self):
		from checksum_files.commands import _local
		from core.commands.explorer_properties import ShowExplorerProperties
		from fman_unittest.batch_file_renamer_fixture import engine_module
		from fman_unittest.test_file_attributes_editor import plugin_module
		from robocopy_plugin.engine import from_url
		from unittest.mock import Mock
		row, location = 'view://1/src|a.cpp', 'view://1'
		with engine_module() as renamer, self.assertRaises(ValueError):
			renamer.capture([row])
		with plugin_module() as (attributes, engine), self.assertRaises(ValueError):
			attributes._local_paths([row])
		for refuse in (_local, from_url):
			with self.subTest(refuse.__module__), self.assertRaises(ValueError):
				refuse(location)
		with patch('core.commands.explorer_properties.show_alert') as alert:
			ShowExplorerProperties(Mock(get_path=Mock(return_value=location)))()
		alert.assert_called_once()


class FollowTest(TestCase):
	"""The rules of following (Done/FSPaneArch006.md), on labels relative to the root."""
	root = 'C:\\r'

	def url(self, label):
		return as_url(os.path.join(self.root, label))

	def listing(self, *labels, lines=None, sizes=None, is_dir=None):
		keys = tuple(views.row_key(label) if lines is None else views.row_key(label, line)
			for label, line in zip(labels, lines or labels))
		flat = lines is None and all('\\' not in label for label in labels)
		return Listing.create('view://1', keys, is_dir=is_dir, sizes=sizes, created_ns=(1,) * len(keys),
			identities=b''.join(views._identity(key) for key in keys), labels=None if flat else labels,
			extra=(('line', tuple(lines)),) if lines is not None else ())

	def follow(self, listing, *changes, lines=False, read=None, exists=lambda path: True):
		"""The listing after `changes` (journal records), or None when it is stale."""
		journal = Journal()
		for change in changes:
			journal.publish(*change)
		ops, stale = views.convert(journal.records(0)[1], self.root, exists)
		if not stale:
			result, stale = views.follow(listing, self.root, views._Edits(ops), lines, read=read)
		return None if stale else result

	def test_removed_rows_leave_with_those_in_a_removed_folder(self):
		listing = self.listing('a.txt', 'src\\b.cpp', 'src\\c.cpp', 'd.txt')
		result = self.follow(listing, (REMOVED, self.url('a.txt')), (REMOVED, self.url('src')))
		self.assertEqual(('d.txt',), result.display_names)

	def test_a_move_in_the_root_retargets_its_rows_and_out_of_it_removes_them(self):
		listing = self.listing('a.txt', 'src\\b.cpp', 'c.txt')
		result = self.follow(listing, (MOVED, self.url('a.txt'), self.url('sub\\a2.txt')),
			(MOVED, self.url('src'), self.url('lib')), (MOVED, self.url('c.txt'), as_url('C:\\elsewhere\\c.txt')))
		self.assertEqual(('sub\\a2.txt', 'lib\\b.cpp'), result.display_names)
		# The rows keep their keys and identities: marks and the cursor stay.
		self.assertEqual(('a.txt', 'src|b.cpp'), result.names)
		self.assertEqual({0: 0, 1: 1}, reconcile(listing, result))

	def test_a_moved_row_replaces_the_row_at_its_destination(self):
		result = self.follow(self.listing('a.txt', 'b.txt'), (MOVED, self.url('a.txt'), self.url('b.txt')))
		self.assertEqual((('a.txt',), ('b.txt',)), (result.names, result.display_names))
		# A row at the destination alone was overwritten by a file no row showed: read again.
		read = lambda paths, follow: [(False, 7, 9, 0)]
		result = self.follow(self.listing('b.txt', sizes=(1,)), (MOVED, self.url('a.txt'), self.url('b.txt')), read=read)
		self.assertEqual((('b.txt',), (7,)), (result.names, result.sizes))
		listing = self.listing('b.txt', lines=(3,))
		self.assertIsNone(self.follow(listing, (MOVED, self.url('a.txt'), self.url('b.txt')), lines=True))
		# So is one overwritten from outside the root.
		result = self.follow(self.listing('b.txt', sizes=(1,)), (MOVED, as_url('C:\\elsewhere\\x.txt'), self.url('b.txt')),
			read=read)
		self.assertEqual((7,), result.sizes)

	def test_a_change_before_a_move_is_its_own_not_the_destination_rows(self):
		# a.txt moved to b.txt, then a new a.txt changed: b.txt's lines are not stale.
		listing = self.listing('a.txt', 'a.txt', lines=(1, 2))
		result = self.follow(listing, (MOVED, self.url('a.txt'), self.url('b.txt')), (views.CHANGED, self.url('a.txt')),
			lines=True)
		self.assertEqual(('b.txt', 'b.txt'), result.display_names)

	def test_a_row_that_cannot_be_read_now_makes_the_view_stale_not_gone(self):
		read = lambda paths, follow: [views._UNREADABLE]
		self.assertIsNone(self.follow(self.listing('a.txt', 'b.txt'), (views.CHANGED, self.url('b.txt')), read=read))

	def test_a_chain_of_moves_is_verified_once_per_final_path(self):
		checked = []
		def exists(path):
			checked.append(path)
			return True
		journal = Journal()
		for index in range(300):
			journal.publish(MOVED, self.url('f%d.txt' % index), self.url('f%d.txt' % (index + 1)))
		ops, stale = views.convert(journal.records(0)[1], self.root, exists)
		self.assertFalse(stale)
		self.assertEqual([os.path.join(self.root, 'f300.txt')], checked)

	def test_a_case_only_rename_keeps_its_row(self):
		result = self.follow(self.listing('a.txt'), (MOVED, self.url('a.txt'), self.url('A.txt')))
		self.assertEqual((('a.txt',), ('A.txt',)), (result.names, result.display_names))

	def test_a_path_named_only_ignoring_case_makes_the_view_stale(self):
		self.assertIsNone(self.follow(self.listing('a.txt', 'b.txt'), (REMOVED, self.url('A.TXT'))))
		self.assertIsNone(self.follow(self.listing('a.txt'), (REMOVED, as_url('C:\\R\\a.txt'))))

	def test_lines_of_one_file_follow_it_and_a_changed_file_makes_them_stale(self):
		listing = self.listing('a.txt', 'a.txt', 'b.txt', lines=(1, 5, 2))
		result = self.follow(listing, (MOVED, self.url('a.txt'), self.url('c.txt')), lines=True)
		self.assertEqual(('c.txt', 'c.txt', 'b.txt'), result.display_names)
		self.assertEqual((1, 5, 2), result.column('line'))
		self.assertIsNone(self.follow(listing, (views.CHANGED, self.url('b.txt')), lines=True))

	def test_a_changed_row_is_read_again_and_leaves_when_gone_or_of_another_kind(self):
		listing = self.listing('a.txt', 'b.txt', 'c.txt', 'sub\\d.txt', sizes=(1, 1, 1, 1))
		metadata = {'a.txt': (False, 9, 7, 0), 'b.txt': None, 'c.txt': (True, None, 7, 16)}
		read = lambda paths, follow: [metadata[os.path.basename(path)] for path in paths]
		result = self.follow(listing, *((views.CHANGED, self.url(name)) for name in metadata), read=read)
		self.assertEqual((('a.txt', 'sub\\d.txt'), (9, 1)), (result.display_names, result.sizes))
		# A changed folder reads its rows again only up to RESTAT_ROWS.
		with patch.object(views, 'RESTAT_ROWS', 2):
			self.assertIsNone(self.follow(listing, (views.CHANGED, self.url('')), read=read))

	def test_the_root_removed_empties_the_view_and_moved_makes_it_stale(self):
		listing = self.listing('a.txt', 'b.txt')
		self.assertEqual(0, len(self.follow(listing, (REMOVED, as_url(self.root)))))
		self.assertEqual(0, len(self.follow(listing, (REMOVED, as_url('C:\\')))))
		self.assertIsNone(self.follow(listing, (MOVED, as_url(self.root), as_url('C:\\s'))))

	def test_moves_reported_out_of_order_make_the_view_stale(self):
		# Done a -> b -> c; reported b -> c first. Only c exists.
		exists = lambda path: path.endswith('c.txt')
		listing = self.listing('a.txt')
		moves = (MOVED, self.url('a.txt'), self.url('b.txt')), (MOVED, self.url('b.txt'), self.url('c.txt'))
		self.assertEqual(('c.txt',), self.follow(listing, *moves, exists=exists).display_names)
		self.assertIsNone(self.follow(listing, *reversed(moves), exists=exists))
