from dataclasses import replace
from io import BytesIO
import os
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from find_files.engine import Collector, Options, Result, Runner, arguments, count_text, date_arguments, records, size_bytes, split_list


class FindFilesTest(TestCase):
	def test_child_start_failure_reaps_and_unregisters(self):
		from find_files.engine import Child
		from unittest.mock import Mock
		runner = Runner(self.options)
		process = Mock()
		with patch('find_files.engine.subprocess.Popen', return_value=process), \
			patch('find_files.engine.Thread', side_effect=RuntimeError('start failed')):
			with self.assertRaises(RuntimeError):
				Child(runner)
		process.kill.assert_called_once()
		process.wait.assert_called_once()
		process.stdout.close.assert_called_once()
		process.stderr.close.assert_called_once()
		self.assertIsNone(runner.child)
	def test_saver_start_failure_retains_pending_values(self):
		from find_files import FindSession, DEFAULTS
		from threading import Lock
		from unittest.mock import Mock
		session = FindSession.__new__(FindSession)
		session.settings = dict(DEFAULTS)
		session.save_lock = Lock()
		session.saving = False
		session.enable_form = Mock()
		values = dict(DEFAULTS, recursive=False)
		with patch('find_files.Thread', side_effect=RuntimeError('start failed')):
			with self.assertRaises(RuntimeError):
				session.changed(values)
		self.assertFalse(session.saving)
		self.assertEqual(values, dict(session.pending_settings))
	def test_fd_command_uses_find_label(self):
		from find_files import FindFiles
		self.assertEqual(('Find files with fd (UI Demo)', 'Find files (UI Demo)'), FindFiles.aliases)

	def test_settings_and_session_only_inputs(self):
		from find_files import DEFAULTS, options_from_values, settings_snapshot
		settings = settings_snapshot({'pattern_mode': 'bad', 'recursive': 1, 'type': 'ed', 'max_results': None})
		self.assertEqual('glob', settings['pattern_mode'])
		self.assertIs(True, settings['recursive'])
		self.assertEqual('ed', settings['type'])
		self.assertNotIn('max_results', settings)
		options = options_from_values(self.options.root, dict(DEFAULTS, pattern='test', max_results=None, root='ignored', size_label='Size'))
		self.assertEqual('test', options.pattern)
		self.assertIsNone(options.max_results)
		self.assertEqual(self.options.root, options.root)

	def setUp(self):
		self.options = Options(os.path.abspath('.'))

	def test_all_modes_and_flags(self):
		self.assertIsNone(self.options.max_results)
		for mode, flag in (('literal', '--fixed-strings'), ('glob', '--glob'), ('regex', '--regex')):
			args = arguments(replace(self.options, pattern='-report', pattern_mode=mode, extensions='.txt;tar.gz', exclude='build;*.bak'))
			self.assertIn(flag, args)
			self.assertEqual(['--', '-report'], args[-2:])
			self.assertIn('--extension=tar.gz', args)
			self.assertIn('--exclude=build', args)
			self.assertNotIn(self.options.root, args)
		self.assertIn('--no-require-git', args)
		self.assertNotIn('--max-results=10000', args)
		for case, flag in (('sensitive', '--case-sensitive'), ('insensitive', '--ignore-case')):
			self.assertIn(flag, arguments(replace(self.options, case_mode=case)))
		args = arguments(replace(self.options, full_path=True, recursive=False, max_depth=8, hidden=True,
			honor_gitignore=False, follow_symlinks=True, type='ed', max_results=20000))
		for flag in ('--full-path', '--max-depth=1', '--hidden', '--no-ignore-vcs', '--follow', '--type=e', '--type=d', '--max-results=20000'):
			self.assertIn(flag, args)
		self.assertNotIn('--no-ignore', args)

	def test_delivery_declarations_and_assets(self):
		import ast
		import yaml
		from pathlib import Path
		root = Path(__file__).parents[4]
		plugin = root / 'src/main/resources/base/Plugins/FindFiles'
		spec = (root / 'application.spec').read_text()
		ast.parse(spec)
		self.assertIn("'fd.exe'), 'resources/Plugins/FindFiles/bin'", spec)
		build = (root / 'build.py').read_text()
		ast.parse(build)
		self.assertIn("'FindFiles'", build)
		self.assertIn('fd-find', (root / 'conda-lock.yml').read_text())
		# Shift+F7 opens the Search Strip; the Find Files form keeps no default key (Done/FSPaneArch005.md).
		self.assertEqual([{'keys': ['Shift+F7'], 'command': 'search_names'}], yaml.safe_load((plugin / 'Key Bindings.yaml').read_text()))
		for name in ('LICENSE-MIT', 'THIRDPARTY.yml'):
			self.assertGreater((plugin / 'licenses' / name).stat().st_size, 0)

	def test_exact_sizes(self):
		self.assertEqual(5000000000, size_bytes(5, 'g', 'Size'))
		self.assertEqual(0, size_bytes(0, 'k', 'Size'))
		self.assertIsNone(size_bytes(None, 'b', 'Size'))
		args = arguments(replace(self.options, min_size=1, min_size_unit='k', max_size=1000))
		self.assertIn('--size=+1000b', args)
		self.assertIn('--size=-1000b', args)
		for value in (-1, 1.5, True, '1e3', 2**64):
			with self.subTest(value=value), self.assertRaises(ValueError):
				size_bytes(value, 'b', 'Size')
		with self.assertRaises(ValueError):
			replace(self.options, min_size=2, min_size_unit='g', max_size=1)

	def test_preferences_preserve_unknown_keys_without_query_fields(self):
		from find_files import DEFAULTS, FindSession
		from threading import Lock
		from unittest.mock import Mock
		session = object.__new__(FindSession)
		session.owner = Mock(active=True)
		session.panel = Mock()
		session.panel.cancelled.is_set.return_value = False
		session.save_lock = Lock()
		session.pending_settings = tuple(dict(DEFAULTS, type='ed').items())
		session.saving = True
		loaded = {'unknown': 'preserved'}
		with patch('find_files.load_settings', return_value=loaded), patch('find_files.save_settings') as save:
			session.save_preferences()
		self.assertEqual({'unknown': 'preserved'}, loaded)
		self.assertEqual(dict(DEFAULTS, type='ed', unknown='preserved'), save.call_args.args[1])
		self.assertFalse(session.saving)

	def test_local_boundary_rejects_dst_gaps_and_ambiguity(self):
		from datetime import datetime
		from find_files.engine import local_boundary
		boundary = datetime(2026, 1, 15)
		stamp = boundary.timetuple()
		with patch('find_files.engine.mktime', side_effect=(10, 10, 10)), patch('find_files.engine.localtime', return_value=stamp):
			local_boundary(boundary)
		with patch('find_files.engine.mktime', side_effect=(10, 10, 20)), patch('find_files.engine.localtime', return_value=stamp):
			with self.assertRaisesRegex(ValueError, 'ambiguous'):
				local_boundary(boundary)
		with patch('find_files.engine.mktime', return_value=10), patch('find_files.engine.localtime', return_value=datetime(2026, 1, 15, 1).timetuple()):
			with self.assertRaisesRegex(ValueError, 'nonexistent'):
				local_boundary(boundary)

	def test_dates_are_independent_inclusive_days(self):
		with patch('find_files.engine.local_boundary'):
			self.assertEqual([], date_arguments(None, None))
			self.assertEqual(['--changed-within=2026-01-14 23:59:59.999999999', '--changed-before=2026-01-16 00:00:00'], date_arguments('2026-01-15', '2026-01-15'))
			self.assertEqual(['--changed-before=2024-03-01 00:00:00'], date_arguments(None, '2024-02-29'))
			self.assertEqual(1, len(date_arguments('2040-01-01', None)))
		for start, end in (('2026-02-30', None), ('20260101', None), ('2026-02-01', '2026-01-01'), (None, '9999-12-31')):
			with self.subTest(start=start, end=end), self.assertRaises(ValueError):
				date_arguments(start, end)
		with patch('find_files.engine.local_boundary', side_effect=ValueError('ambiguous')), self.assertRaisesRegex(ValueError, 'ambiguous'):
			date_arguments('2026-01-01', None)

	def test_lists_and_command_limit(self):
		self.assertEqual(('*.bak', 'name;part', 'dir\\*'), split_list(r'*.bak;name\;part;dir\*', True))
		self.assertEqual(('tar.gz', 'txt'), split_list('.tar.gz;txt'))
		for value in ('txt;;cmd', '*.txt', 'a/b', '.'):
			with self.assertRaises(ValueError):
				split_list(value)
		with self.assertRaisesRegex(ValueError, '24,000'):
			arguments(replace(self.options, pattern='a' * 25000))

	def test_transport_chunks_and_errors(self):
		class Chunks:
			def __init__(self):
				self.chunks = iter((b'one\0tw', b'o\0', b''))
			def read(self, count):
				return next(self.chunks)
		self.assertEqual([b'one', b'two'], list(records(Chunks())))
		for raw in (b'unterminated', b'a' * 131073 + b'\0'):
			with self.assertRaises(ValueError):
				list(records(BytesIO(raw)))

	def test_truncated_output_respects_cancellation(self):
		for cancellation in (None, 'stop', 'external'):
			with self.subTest(cancellation=cancellation), patch('find_files.engine.Child') as child_type:
				cancelled = Event()
				runner = Runner(self.options, cancelled)
				chunks = iter((b'complete.txt\0unfinished', b''))
				def read_chunk(count):
					chunk = next(chunks)
					if not chunk:
						if cancellation == 'stop':
							runner.stop()
						elif cancellation == 'external':
							cancelled.set()
					return chunk
				child = child_type.return_value
				child.process.stdout.read.side_effect = read_chunk
				child.finish.return_value = (0, '')
				result = runner.run()
				self.assertEqual('Stopped' if cancellation else 'Error', result.status)
				self.assertEqual('' if cancellation else 'Incomplete fd output record.', result.reason)
				self.assertFalse(result.complete)
				self.assertEqual(1, result.total)
				self.assertEqual(['complete.txt'], [hit.relative_path for hit in result.rows])
				self.assertEqual(result.status, runner.progress.phase)
				child.finish.assert_called_once_with()

	def test_exact_count_after_table_fills(self):
		collector = Collector(replace(self.options, max_rows=2))
		for index in range(20000):
			collector.accept(('file-%d.txt' % index).encode())
		self.assertEqual(20000, collector.total)
		self.assertEqual(2, len(collector.rows))
		self.assertTrue(collector.limited)
		result = Result(tuple(collector.rows), collector.total, True, True, 'Complete', '')
		self.assertEqual('Showing 2 / 20,000 entries (Maximum table size reached)', count_text(2, result))
		self.assertEqual('Showing 1 / 20,000 entries (Maximum table size reached)', count_text(1, result))
		self.assertIn('total incomplete', count_text(2, replace(result, complete=False, status='Stopped')))

	def test_byte_capacity_exact_capacity_and_paths(self):
		collector = Collector(replace(self.options, max_rows=1))
		collector.accept(b'./-file.txt')
		self.assertFalse(collector.limited)
		self.assertEqual('-file.txt', collector.rows[0].relative_path)
		collector.accept('nonascii-\U0001f600.txt'.encode('utf-8'))
		self.assertTrue(collector.limited)
		collector = Collector(replace(self.options, max_text_bytes=1))
		collector.accept(b'file.txt')
		self.assertEqual(1, collector.total)
		self.assertEqual([], collector.rows)
		invalid = (b'../escape', b'/absolute', b'C:/absolute', b'file:stream', b'', b'\xff')
		for raw in invalid:
			collector.accept(raw)
		self.assertEqual(1 + len(invalid), collector.total)
		self.assertEqual([], collector.rows)
		for raw in invalid:
			with self.subTest(raw=raw), self.assertRaises((ValueError, UnicodeError)):
				Collector(self.options).accept(raw)
		for raw in invalid:
			with self.subTest(after_row_cap=raw):
				collector = Collector(replace(self.options, max_rows=1))
				collector.accept(b'kept.txt')
				self.assertFalse(collector.limited)
				collector.accept(raw)
				self.assertTrue(collector.limited)
				self.assertEqual(2, collector.total)
				self.assertEqual(['kept.txt'], [row.relative_path for row in collector.rows])


class NamesGeneratorTest(TestCase):
	"""The Search Strip's Names (fd) into a generated view, with the bundled fd."""

	def setUp(self):
		from fman.impl import views
		from find_files.engine import resolve_engine
		from tempfile import TemporaryDirectory
		from pathlib import Path
		if not os.path.isfile(resolve_engine()):
			self.skipTest('The bundled fd.exe is unavailable')
		temporary = TemporaryDirectory()
		self.addCleanup(temporary.cleanup)
		self.root = Path(temporary.name).resolve()
		self.registry = views.Registry()
		patcher = patch.object(views, 'REGISTRY', self.registry)
		patcher.start()
		self.addCleanup(patcher.stop)

	def search(self, query, **state):
		from fman.impl import views
		from fman.impl.search_query import NAMES, parse
		from search_names.generator import GENERATOR
		parsed = parse(query, NAMES)
		options = dict({'mode': 'glob', 'case': 'smart', 'type': 'f'}, **state)
		options.update(parsed.options, pattern=parsed.text)
		number = self.registry.create(views.Step('names', query, options=tuple(sorted(options.items()))),
			views.Input(str(self.root)), '')
		run = self.registry.start(number, generator=GENERATOR)
		self.assertTrue(run.finished.wait(10))
		return self.registry.get(number)

	def write(self, *names):
		for name in names:
			path = self.root / name
			path.parent.mkdir(parents=True, exist_ok=True)
			path.write_bytes(b'x')

	def test_glob_matches_as_the_filter_bar_does_ignoring_case(self):
		self.write('1-I.txt', '2-\u0131.txt', '3-\u0130.txt', '4-x.txt', 'sub/5-i.md')
		view = self.search('i')
		self.assertEqual('complete', view.status)
		self.assertEqual(['1-I.txt', '2-\u0131.txt', '3-\u0130.txt', 'sub\\5-i.md'], sorted(view.listing.display_names))
		self.assertEqual(['1-I.txt'], sorted(self.search('I').listing.display_names))
		# `!` is literal, not the Filter Bar's negation.
		self.assertEqual([], list(self.search('!x').listing.display_names))
		self.assertEqual(['4-x.txt'], list(self.search('x.', mode='literal').listing.display_names))

	def test_options_reach_fd(self):
		self.write('a.cpp', 'b.H', 'c.txt', 'deep/d.cpp', 'deep/deeper/e.cpp', '.hidden.cpp')
		names = lambda query: sorted(self.search(query).listing.display_names)
		self.assertEqual(['a.cpp', 'b.H'], names('ext:cpp;h depth:1'))
		self.assertEqual(['.hidden.cpp', 'a.cpp'], names('ext:cpp depth:1 hidden:on'))
		self.assertEqual(['deep', 'deep\\deeper'], names('type:d'))
		self.assertEqual(['a.cpp', 'deep\\d.cpp', 'deep\\deeper\\e.cpp'], names('.cpp not:.hidden*'))
		view = self.search('cpp max:2')
		self.assertEqual(('limited', 2), (view.status, len(view.listing)))

	def test_a_name_fd_cannot_print_exactly_is_counted_not_listed(self):
		self.write('row_\ud800.txt', 'row_\ufffd.txt', 'plain.txt')
		view = self.search('row')
		self.assertEqual((), view.listing.display_names)
		self.assertIn('2 names could not be read exactly', view.notes)

	def test_output_outside_the_root_is_refused(self):
		from search_names.generator import _relatives
		self.assertEqual((['a\\b.txt', 'x..y'], ['dir']), _relatives(b'./a/b.txt\0dir/\0x..y', None))
		for block in (b'', b'a\0\0b', b'/abs', b'a\0\\\\server\\share', b'C:x', b'../up', b'a/../b', b'a\0..'):
			with self.assertRaises(ValueError, msg=block):
				_relatives(block, None)

	def test_a_refused_output_block_ends_the_search_without_stop(self):
		# More output than the pipe and one read hold: fd still writes when the block is refused.
		from search_names import generator
		for index in range(3000):
			(self.root / ('file_%04d_%s.txt' % (index, 'x' * 40))).write_bytes(b'')
		with patch.object(generator, '_relatives', side_effect=ValueError('Invalid fd result path.')):
			view = self.search('file')
		self.assertEqual(('error', ('Invalid fd result path.',)), (view.status, view.notes))


class FlatViewTest(TestCase):
	def test_a_result_below_my_computer_has_no_folder_to_flatten(self):
		from fman.impl import views
		from search_names import FlatView
		from unittest.mock import Mock
		registry = views.Registry()
		number = registry.create(views.Step('everything', 'report'), views.Input(views.MY_COMPUTER), views.COMPUTER_URL)
		pane = Mock()
		pane.get_path.return_value = views.SCHEME + str(number)
		with patch.object(views, 'REGISTRY', registry), patch('search_names.show_alert') as alert, \
				patch('search_names.open_view') as open_view:
			FlatView(pane)()
		alert.assert_called_once()
		open_view.assert_not_called()

	def test_flat_view_lists_every_file_and_hidden_ones_as_the_pane_shows_them(self):
		from fman.impl import views
		from search_names import FlatView
		from search_names.generator import arguments
		from unittest.mock import Mock
		pane = Mock()
		pane.get_path.return_value = 'file://C:/src'
		for hidden in (False, True):
			with self.subTest(hidden=hidden):
				pane._widget._hidden_files_shown = hidden
				with patch('search_names.open_view') as open_view:
					FlatView(pane)()
				step, input_ = open_view.call_args.args[1:]
				self.assertEqual(('names', '', views.NAMES), (step.kind, step.query, step.rows))
				self.assertEqual('C:\\src', input_.root)
				args = arguments(dict(step.options), '', 'glob', False, 'fd.exe')
				self.assertIn('--no-ignore', args)
				self.assertIn('--hidden' if hidden else '--no-hidden', args)
				self.assertIn('--type=f', args)