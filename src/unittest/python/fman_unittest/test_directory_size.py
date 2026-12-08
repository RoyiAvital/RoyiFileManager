from core.directory_size.calculator import DirSize, scan_folders, walk_directory
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from unittest.mock import Mock

import os
import subprocess


class DirectorySizeCommandTest(TestCase):
	def test_a_folder_has_its_own_value_only(self):
		from core.directory_size import DirectorySizeService, _key
		from fman.url import as_url
		service = DirectorySizeService(Mock(), Mock())
		parent, child = as_url('C:\\A\\B'), as_url('C:\\A\\B\\C')
		service._results[_key(parent)] = DirSize(None, complete=True, errors=True)
		self.assertIsNone(service.result(child))
		own = DirSize(3, complete=True)
		service._results[_key(child)] = own
		self.assertIs(own, service.result(child))

	def test_values_stay_while_a_pane_shows_their_folder(self):
		# Done/FSPaneArch007.md, part 5: a navigation walks only what has no value.
		from core.directory_size import DirectorySizeService, _path_key
		service = DirectorySizeService(Mock(), Mock(active=True))
		service._active = service.enabled = True
		left, right = Mock(), Mock()
		service._panes = [left, right]
		kept, dropped = _path_key('C:\\a\\x'), _path_key('C:\\b\\y')
		service._results = {kept: DirSize(1, complete=True), dropped: DirSize(2, complete=True)}
		service._receive(service._generation, {}, {left: frozenset({kept}), right: frozenset()})
		self.assertEqual({kept}, set(service._results))
		self.assertTrue(service._known(kept))
		# A size of a folder the right pane shows repaints it alone.
		service._shown = {left: frozenset({kept}), right: frozenset({dropped})}
		with patch('core.directory_size.sip.isdeleted', return_value=False):
			service._receive(service._generation, {'C:\\b\\y': DirSize(5, complete=True)}, None)
		right._widget.refresh_files.assert_called_once_with(())
		left._widget.refresh_files.assert_not_called()
		# A late delivery of an older job is dropped.
		service._receive(service._generation - 1, {'C:\\a\\x': DirSize(9, complete=True)}, None)
		self.assertEqual(1, service._results[kept].size_bytes)

	def test_a_navigated_panes_rows_go_first_and_sizes_show_as_pending_at_once(self):
		from core.directory_size import DirectorySizeService
		inline = Mock(run_in_thread=lambda thread, function, args, kwargs: function(*args, **kwargs))
		for target, options in (('fman.impl.util.qt.thread.Executor.instance', {'return_value': inline}),
				('core.directory_size.sip.isdeleted', {'return_value': False}),
				('core.directory_size.shown_folders', {'side_effect': lambda pane: (pane, pane._widget.get_listing())})):
			patcher = patch(target, **options)
			patcher.start()
			self.addCleanup(patcher.stop)
		service = DirectorySizeService(Mock(), Mock(active=True))
		service._active = service.enabled = True
		service._delivery, service._executor = Mock(), Mock()
		service._executor.submit.return_value.done.return_value = False
		left, right = Mock(), Mock()
		service._panes = [left, right]
		for pane in service._panes:
			service._attach(pane)
		submit = service._executor.submit
		job = lambda: tuple(item[0] for item in submit.call_args.args[1])
		# The right pane navigates while the left pane's folders are walked.
		right.on_path_changed.call_args.args[0]()
		walking = service._canceled
		right._widget.get_listing.return_value = object()
		rows_loaded = {pane: pane._widget.rows_loaded.connect.call_args.args[0] for pane in service._panes}
		rows_loaded[right]()
		self.assertTrue(walking.is_set())
		self.assertEqual((right, left), job())
		# A new listing that no navigation brought waits for the walk under way.
		calls, walking = submit.call_count, service._canceled
		left._widget.get_listing.return_value = object()
		rows_loaded[left]()
		self.assertEqual((calls, False, True), (submit.call_count, walking.is_set(), service._again))
		# Recalculate shows '...' in both panes at once.
		for pane in service._panes:
			pane._widget.refresh_files.reset_mock()
		service.restart()
		for pane in service._panes:
			pane._widget.refresh_files.assert_called_once_with(())

	def test_settings_and_partial_formatting(self):
		from core.directory_size import settings_snapshot, format_result, summary_text
		self.assertEqual({'enabled': False, 'max_files': 10000000}, settings_snapshot({}))
		for invalid in (True, -1, '100', None):
			self.assertEqual({'enabled': False, 'max_files': 10000000},
				settings_snapshot({'enabled': 'yes', 'max_files': invalid}))
		for limit in (0, 2, 10000000):
			self.assertEqual(limit, settings_snapshot({'max_files': limit})['max_files'])
		self.assertEqual(10000000, settings_snapshot({'max_entries': 200000})['max_files'])
		self.assertEqual('...', format_result(None))
		self.assertEqual('2 B...', format_result(DirSize(2)))
		self.assertEqual('2 B+?', format_result(DirSize(2, complete=True, capped=True, errors=True)))
		self.assertEqual('', format_result(DirSize(None, skipped_link=True)))
		text = summary_text(['first', 'second'], [DirSize(2, 1, 3, True, capped=True), DirSize(None, complete=True, errors=True)])
		self.assertIn('at least 2 B (1 files)', text)
		self.assertIn('file limit, errors', text)
		self.assertIn('linked directories skipped', summary_text(['link'], [DirSize(None, skipped_link=True)]))

	def test_column_reads_results_without_scanning_and_sorts_both_directions(self):
		from core import Size
		from fman.impl.model.listing import sort_order
		from fman.listing import Listing
		service = Mock(enabled=True, _active=True)
		service.result.return_value = DirSize(12, complete=True)
		names = ('file', 'folder', 'other')
		local = Listing.create('file://C:/fixture', names, is_dir=(False, True, True), sizes=(1024, None, None))
		archive = Listing.create('zip://C:/fixture.zip', names, is_dir=(False, True, True), sizes=(1024, None, None))
		column = Size()
		def other_unknown(url):
			return None if url.endswith('/other') else DirSize(12, complete=True)
		with patch('core.directory_size._service', service), patch('core.directory_size.scan_folders', side_effect=AssertionError()):
			self.assertEqual('12 B', column.text(local, 1))
			self.assertEqual('', column.text(archive, 1))
			service.result.side_effect = other_unknown
			# Folders first by their computed size, an unknown one last; then files.
			self.assertEqual({1: 12, 2: None}, column.overlay(local))
			self.assertIsNone(column.overlay(archive))
			for ascending in (False, True):
				self.assertEqual([1, 2, 0], list(sort_order(local, column, ascending)))
			service.result.side_effect = None
			from fman.impl.status_bar import format_size
			for enabled in (False, True):
				service.enabled = enabled
				for divisor in (1000, 1024):
					with patch('fman.impl.status_bar._size_divisor', divisor):
						for listing in (local, archive):
							self.assertEqual(format_size(1024, divisor), column.text(listing, 0))
			service.result.return_value = None
			self.assertEqual('...', column.text(local, 1))
			self.assertEqual(None, column.overlay(local)[1])
			service.result.return_value = DirSize(12, complete=True, capped=True)
			self.assertEqual('12 B+', column.text(local, 1))
			service.result.return_value = DirSize(None, complete=True, errors=True)
			self.assertEqual('?', column.text(local, 1))
			service.enabled = False
			self.assertEqual('', column.text(local, 1))
			self.assertIsNone(column.overlay(local))
			for ascending in (False, True):
				self.assertEqual([1, 2, 0], list(sort_order(local, column, ascending)))

	def test_a_search_results_folder_rows_show_their_folders_sizes(self):
		from core import Size
		from fman.impl import views
		from fman.listing import Listing
		registry = views.Registry()
		number = registry.create(views.Step('names', 'x'), views.Input('C:\\src'), 'file://C:/src')
		listing = Listing.create('view://%d' % number, ('docs|api', 'a.txt'), labels=('docs\\api', 'a.txt'),
			is_dir=(True, False), sizes=(None, 3))
		service = Mock(enabled=True, _active=True)
		service.result.side_effect = lambda url: DirSize(12, complete=True) if url == 'file://C:/src/docs/api' else None
		with patch.object(views, 'REGISTRY', registry), patch('core.directory_size._service', service):
			self.assertEqual('12 B', Size().text(listing, 0))
			self.assertEqual({0: 12}, Size().overlay(listing))
		# A result that no longer exists shows no folder sizes.
		with patch.object(views, 'REGISTRY', views.Registry()), patch('core.directory_size._service', service):
			self.assertEqual('', Size().text(listing, 0))
			self.assertIsNone(Size().overlay(listing))

	def test_toggle_saves_only_own_settings_and_notifies_after_success(self):
		from core.directory_size import DirectorySizeService
		service = DirectorySizeService(Mock(), Mock(active=True))
		service._active = True
		service.set_enabled = lambda enabled: setattr(service, 'enabled', enabled)
		with patch('core.directory_size.save_settings') as save, patch('core.directory_size.show_status_message') as status:
			service.toggle()
			save.assert_called_once_with('DirectorySize.yaml', dict(service.settings, enabled=True))
			status.assert_called_once_with('Directory sizes: On', timeout_secs=5)
			service.toggle()
			self.assertEqual('Directory sizes: Off', status.call_args.args[0])
		with patch('core.directory_size.save_settings', side_effect=PermissionError('denied')), \
			patch('core.directory_size.show_status_message') as status, patch('core.directory_size.show_alert') as alert:
			service.toggle()
			self.assertFalse(service.enabled)
			status.assert_not_called()
			alert.assert_called_once()


class CalculatorTest(TestCase):
	def setUp(self):
		self.temporary = TemporaryDirectory()
		self.addCleanup(self.temporary.cleanup)
		self.root = Path(self.temporary.name)

	def walk(self, path=None, limit=10000000, check=lambda: None, clock=lambda: 0):
		return list(walk_directory(path or self.root, limit, check, clock))

	def test_nested_empty_and_metadata_only(self):
		(self.root / 'empty').mkdir()
		(self.root / 'nested').mkdir()
		(self.root / 'file').write_bytes(b'abc')
		(self.root / 'nested' / 'file').write_bytes(b'payload')
		with patch('builtins.open', side_effect=AssertionError('content read')):
			self.assertEqual(DirSize(10, 2, 4, True), self.walk()[-1])
		self.assertEqual(DirSize(complete=True), self.walk(self.root / 'empty')[-1])

	def test_running_subtotals_and_cap(self):
		for index in range(5):
			(self.root / str(index)).write_bytes(b'ab')
		clock = count(step=.25).__next__
		results = self.walk(clock=clock)
		self.assertFalse(results[0].complete)
		self.assertLess(results[0].size_bytes, results[-1].size_bytes)
		self.assertEqual(10, results[-1].size_bytes)
		self.assertEqual(DirSize(4, 2, 3, True, True), self.walk(limit=2)[-1])
		self.assertEqual(DirSize(10, 5, 5, True), self.walk(limit=5)[-1])
		self.assertEqual(DirSize(10, 5, 5, True), self.walk(limit=0)[-1])

	def test_file_limit_excludes_directories(self):
		(self.root / 'empty').mkdir()
		(self.root / 'nested').mkdir()
		(self.root / 'nested' / 'file').write_bytes(b'ab')
		self.assertEqual(DirSize(2, 1, 3, True), self.walk(limit=1)[-1])

	def test_scan_progresses_beyond_former_entry_limit(self):
		from contextlib import nullcontext
		from itertools import repeat
		from types import SimpleNamespace
		entry_count = 200256
		info = SimpleNamespace(st_size=2)
		entry = SimpleNamespace(is_symlink=lambda: False, is_junction=lambda: False,
			is_dir=lambda **kwargs: False, is_file=lambda **kwargs: True,
			stat=lambda **kwargs: info)
		with patch('core.directory_size.calculator.os.scandir',
			return_value=nullcontext(repeat(entry, entry_count))):
			results = self.walk(clock=count(step=.001).__next__)
		self.assertTrue(any(not result.complete and result.entries > 200000 for result in results))
		self.assertEqual(DirSize(entry_count * 2, entry_count, entry_count, True), results[-1])

	def test_missing_and_unreadable_root(self):
		self.assertEqual(DirSize(None, complete=True, errors=True), self.walk(self.root / 'missing')[-1])
		with patch('core.directory_size.calculator.os.scandir', side_effect=PermissionError()):
			self.assertEqual(DirSize(None, complete=True, errors=True), self.walk()[-1])

	def test_subdirectory_error_retains_subtotal(self):
		(self.root / 'blocked').mkdir()
		(self.root / 'file').write_bytes(b'abc')
		real_scandir = os.scandir
		def scandir(path):
			if Path(path).name == 'blocked':
				raise PermissionError()
			return real_scandir(path)
		with patch('core.directory_size.calculator.os.scandir', side_effect=scandir):
			self.assertEqual(DirSize(3, 1, 2, True, errors=True), self.walk()[-1])

	def test_cancel_closes_iterator_without_final_result(self):
		(self.root / 'file').write_bytes(b'ab')
		results = []
		def check():
			if results:
				raise InterruptedError()
		with self.assertRaises(InterruptedError):
			for result in walk_directory(self.root, 100, check, count(step=.25).__next__):
				results.append(result)
		self.assertFalse(any(result.complete for result in results))
		(self.root / 'file').unlink()

	def test_root_and_descendant_junction(self):
		target = self.root / 'target'
		target.mkdir()
		(target / 'file').write_bytes(b'abc')
		container = self.root / 'container'
		container.mkdir()
		junction = container / 'link'
		subprocess.run(['cmd', '/c', 'mklink', '/J', str(junction), str(target)], capture_output=True, check=True)
		self.assertEqual(DirSize(None, complete=True, skipped_link=True), self.walk(junction)[-1])
		self.assertEqual(DirSize(0, 0, 1, True), self.walk(container)[-1])

	def test_cancellation_inside_enumeration_is_not_a_filesystem_error(self):
		(self.root / 'file').write_bytes(b'ab')
		check = Mock(side_effect=[None, None, InterruptedError()])
		with self.assertRaises(InterruptedError):
			self.walk(check=check)
		(self.root / 'file').unlink()
		(self.root / 'folder').mkdir()
		publish = Mock()
		with patch('core.directory_size.calculator.walk_directory', side_effect=InterruptedError()):
			with self.assertRaises(InterruptedError):
				scan_folders([str(self.root / 'folder')], 100, lambda: None, publish)
		publish.assert_not_called()

	def test_root_symlink(self):
		link = self.root / 'link'
		try:
			link.symlink_to(self.root, target_is_directory=True)
		except OSError:
			self.skipTest('Windows symlink privilege unavailable')
		self.assertTrue(self.walk(link)[-1].skipped_link)

	def test_batches_throttle_and_flush(self):
		for index in range(20):
			(self.root / str(index)).mkdir()
		batches = []
		scan_folders([str(self.root / str(index)) for index in range(20)], 100, lambda: None, batches.append,
			clock=lambda: 0)
		self.assertEqual(2, len(batches))
		self.assertEqual(1, len(batches[0]))
		self.assertEqual(19, len(batches[1]))
		self.assertTrue(all(result.complete for batch in batches for result in batch.values()))

	def sizes(self, paths, limit=100):
		latest = {}
		scan_folders([str(self.root / path) for path in paths], limit, lambda: None, latest.update)
		return {str(Path(path).relative_to(self.root)): result for path, result in latest.items()}

	def test_nested_folders_are_totaled_by_one_walk(self):
		# Done/FSPaneArch007.md, part 5: rows A and A\B, as fd type:d lists them.
		(self.root / 'A' / 'B').mkdir(parents=True)
		(self.root / 'A' / 'a').write_bytes(b'x' * 10)
		(self.root / 'A' / 'B' / 'b').write_bytes(b'x' * 20)
		(self.root / 'C').mkdir()
		scandir, read = os.scandir, []
		def counted(path):
			read.append(os.path.basename(path))
			return scandir(path)
		with patch('core.directory_size.calculator.os.scandir', side_effect=counted):
			sizes = self.sizes(['A', 'A\\B', 'C'])
		self.assertEqual({'A': DirSize(30, 2, 3, True), 'A\\B': DirSize(20, 1, 1, True), 'C': DirSize(complete=True)},
			sizes)
		self.assertEqual(['A', 'B', 'C'], sorted(read))

	def test_a_limited_or_unreadable_walk_leaves_inner_folders_their_own(self):
		(self.root / 'A' / 'B').mkdir(parents=True)
		for name in ('1', '2', '3'):
			(self.root / 'A' / name).write_bytes(b'x')
		(self.root / 'A' / 'B' / 'b').write_bytes(b'xy')
		sizes = self.sizes(['A', 'A\\B'], limit=2)
		self.assertTrue(sizes['A'].capped)
		self.assertEqual(DirSize(2, 1, 1, True), sizes['A\\B'])
		scandir = os.scandir
		def blocked(path):
			if os.path.basename(path) == 'B':
				raise PermissionError()
			return scandir(path)
		with patch('core.directory_size.calculator.os.scandir', side_effect=blocked):
			sizes = self.sizes(['A', 'A\\B'])
		self.assertEqual(DirSize(3, 3, 4, True, errors=True), sizes['A'])
		self.assertEqual(DirSize(None, complete=True, errors=True), sizes['A\\B'])

	def test_an_inner_folder_behind_a_junction_is_walked_on_its_own(self):
		target = self.root / 'target'
		(target / 'inner').mkdir(parents=True)
		(target / 'inner' / 'file').write_bytes(b'abc')
		(self.root / 'A').mkdir()
		subprocess.run(['cmd', '/c', 'mklink', '/J', str(self.root / 'A' / 'link'), str(target)],
			capture_output=True, check=True)
		sizes = self.sizes(['A', 'A\\link', 'A\\link\\inner'])
		self.assertEqual(DirSize(0, 0, 1, True), sizes['A'])
		self.assertTrue(sizes['A\\link'].skipped_link)
		self.assertEqual(DirSize(3, 1, 1, True), sizes['A\\link\\inner'])

	def test_native_incremental_scan_sample(self):
		from time import monotonic
		for directory_index in range(20):
			directory = self.root / str(directory_index)
			directory.mkdir()
			for file_index in range(300):
				(directory / str(file_index)).write_bytes(b'payload')
		for scan_index in range(2):
			started = monotonic()
			arrivals = []
			latest = {}
			def publish(changed):
				arrivals.append(monotonic() - started)
				latest.update(changed)
			scan_folders([str(self.root / str(index)) for index in range(20)], 200000, lambda: None, publish)
			elapsed = monotonic() - started
			self.assertEqual(20, len(latest))
			self.assertEqual(6000, sum(result.files for result in latest.values()))
			self.assertTrue(all(result.complete and result.size_bytes == 2100 for result in latest.values()))
			self.assertGreaterEqual(len(arrivals), 2)
			print('DirectorySize native scan %d: 6000 files; first %.3fs, final %.3fs, %d batches' %
				(scan_index + 1, arrivals[0], elapsed, len(arrivals)))