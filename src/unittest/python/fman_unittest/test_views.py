from fman.impl import views
from fman.impl.journal import Journal
from fman.impl.views import COMPLETE, ERROR, EXPIRED, LIMITED, LINES, STOPPED, Input, Registry, Step, ViewFileSystem
from fman.listing import reconcile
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
