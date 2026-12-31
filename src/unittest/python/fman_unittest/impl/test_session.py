from unittest import TestCase
from unittest.mock import Mock, patch

from fman.impl.session import SessionManager, _encode
from fman.impl.util.settings import Settings
from pathlib import Path
from tempfile import TemporaryDirectory

import json


class SettingsSafetyTest(TestCase):
	def test_pretty_nested_settings_round_trip(self):
		value = {'window': {'size': [1280, 800], 'title': 'caf\u00e9'},
			'panes': [{'location': 'file://C:/Work', 'hidden': False}], 'optional': None}
		with TemporaryDirectory() as directory:
			path = Path(directory, 'Session.json')
			path.write_text(json.dumps(value), encoding='utf-8')
			settings = Settings(path)
			settings.flush()
			self.assertEqual(json.dumps(value, indent=2) + '\n', path.read_text(encoding='utf-8'))
			restarted = Settings(path)
			for key, expected in value.items():
				self.assertEqual(expected, restarted.get(key, None))
			restarted.flush()
			self.assertEqual(json.dumps(value, indent=2) + '\n', path.read_text(encoding='utf-8'))
			self.assertEqual([path], list(Path(directory).iterdir()))

	def test_utf8_files_read_exactly_and_other_encodings_reset(self):
		location = 'file://C:/R\u00e9sum\u00e9/\u05e9\u05dc\u05d5\u05dd'
		with TemporaryDirectory() as directory:
			path = Path(directory, 'Session.json')
			for prefix in (b'', b'\xef\xbb\xbf'):
				with self.subTest(bom=bool(prefix)):
					path.write_bytes(prefix + json.dumps({'location': location}, ensure_ascii=False).encode('utf-8'))
					self.assertEqual(location, Settings(path).get('location', None))
			path.write_bytes('{"location": "R\u00e9sum\u00e9"}'.encode('cp1252'))
			self.assertIsNone(Settings(path).get('location', None))
			settings = Settings(path)
			settings['location'] = location + '\udc80'
			settings.flush()
			self.assertEqual(location + '\udc80', Settings(path).get('location', None))

	def test_unknown_link_count_allows_settings_save(self):
		from types import SimpleNamespace
		with TemporaryDirectory() as directory:
			path = Path(directory, 'settings.json')
			path.write_text('{"saved": 1}')
			settings = Settings(path)
			settings['saved'] = 2
			metadata = SimpleNamespace(st_mode=path.stat().st_mode, st_nlink=0)
			with patch('fman.impl.util.settings.os.lstat', return_value=metadata):
				settings.flush()
			self.assertEqual(2, Settings(path).get('saved', None))
			self.assertEqual([path], list(Path(directory).iterdir()))

	def test_hardlinked_settings_are_not_replaced(self):
		import os
		with TemporaryDirectory() as directory:
			path, alias = Path(directory, 'settings.json'), Path(directory, 'alias.json')
			path.write_text('{"saved": 1}')
			os.link(path, alias)
			settings = Settings(path)
			settings['saved'] = 2
			with self.assertRaises(OSError):
				settings.flush()
			self.assertTrue(os.path.samefile(path, alias))
			self.assertEqual('{"saved": 1}', alias.read_text())
	def test_failed_serialization_and_replace_preserve_old_json(self):
		for serialize_failure in (False, True):
			with self.subTest(serialize_failure=serialize_failure), TemporaryDirectory() as directory:
				path = Path(directory, 'settings.json')
				path.write_text('{"saved": 1}')
				settings = Settings(path)
				settings['new'] = object() if serialize_failure else 2
				with patch('fman.impl.util.settings.os.replace', side_effect=PermissionError('locked')):
					with self.assertRaises((TypeError, PermissionError)):
						settings.flush()
				self.assertEqual('{"saved": 1}', path.read_text())
				self.assertEqual([path], list(Path(directory).iterdir()))
	def test_non_object_roots_reset_and_round_trip(self):
		for root in ('[]', 'null', '42', '"text"'):
			with self.subTest(root=root), TemporaryDirectory() as directory:
				path = Path(directory, 'settings.json')
				path.write_text(root)
				settings = Settings(path)
				self.assertIsNone(settings.get('missing', None))
				settings['saved'] = 1
				settings.flush()
				self.assertEqual(1, Settings(path).get('saved', None))


class SessionManagerWindowTest(TestCase):
	def test_linked_settings_save_failure_is_reported_once(self):
		import os
		with TemporaryDirectory() as directory:
			path, alias = Path(directory, 'Session.json'), Path(directory, 'alias.json')
			path.write_text('{}')
			os.link(path, alias)
			errors = Mock()
			manager = SessionManager(Settings(path), Mock(), errors, 'test')
			window = Mock()
			window.saveGeometry.return_value = b'geometry'
			window.saveState.return_value = b'state'
			window.get_panes.return_value = []
			manager.reset_window_geometry(window)
			manager.on_close(window)
			manager.on_close(window)
			errors.report.assert_called_once()
			self.assertIn('Session state could not be saved', errors.report.call_args.args[0])
			self.assertIn('linked settings', errors.report.call_args.args[0])
			self.assertEqual({'exc': False}, errors.report.call_args.kwargs)
			self.assertTrue(os.path.samefile(path, alias))
			self.assertEqual('{}', alias.read_text())
			self.assertEqual({path, alias}, set(Path(directory).iterdir()))

	def test_named_widths_and_legacy_widths_are_forwarded(self):
		manager = SessionManager({}, Mock(), Mock(), 'test')
		for named in (None, {'core.Name': 181, 'core.Size': 91}):
			with self.subTest(named=named):
				pane = Mock()
				settings = {'location': 'file://C:/', 'col_widths': [171, 83]}
				if named is not None:
					settings['column_widths_by_name'] = named
				manager._init_pane(pane, None, settings)
				pane._widget.restore_column_widths.assert_called_once_with(named, [171, 83])

	def test_a_saved_search_result_runs_its_address_else_opens_its_folder(self):
		# Done/FSPaneArch007.md, part 3.
		from fman.impl import views
		fs = Mock()
		fs.is_dir.return_value = True
		manager = SessionManager({}, fs, Mock(), 'test')
		previous = dict(views._generators)
		self.addCleanup(lambda: (views._generators.clear(), views._generators.update(previous)))
		views._generators['names'] = Mock(kind='names')
		for address, opened in (
			('search://C:\\src > fd *.cpp', 'search://C:\\src > fd *.cpp'),
			('search://C:\\src > fx *.cpp', 'file://C:/src'),
			('search://C:\\src > fd x > rg TODO', 'file://C:/src'),
			(None, 'file://C:/src')):
			with self.subTest(address=address):
				pane = Mock()
				settings = {'location': 'file://C:/src'}
				if address:
					settings['address'] = address
				manager._init_pane(pane, None, settings)
				self.assertEqual(opened, pane.set_path.call_args.args[0])

	def test_a_search_result_saves_its_folder_and_its_address(self):
		from fman.impl import views
		manager = SessionManager({}, Mock(), Mock(), 'test')
		pane = Mock()
		pane.get_location.return_value = 'view://7'
		with patch.object(views, 'address_of', return_value='search://C:\\src > fd x'), \
				patch.object(views, 'root_folder', return_value='file://C:/src'):
			settings = manager._read_pane_settings(pane)
		self.assertEqual(('file://C:/src', 'search://C:\\src > fd x'), (settings['location'], settings['address']))

	def test_pane_history_restores_on_qt_show_and_saves_only_on_close(self):
		saved_urls = ['file://C:/Work/B', 'file://C:/Work/A']
		settings = {
			'panes': [
				{'location': 'file://C:/Work/B', 'history': saved_urls},
				{'location': 'file://C:/Work', 'history': 'bad'},
			]
		}
		manager = SessionManager(settings, Mock(), Mock(), 'test')
		window = Mock()
		panes = [Mock(), Mock()]
		window.add_pane.side_effect = panes
		with patch('fman.impl.session.Thread'):
			manager.show_main_window(window)
		panes[0]._widget.set_restored_history.assert_called_once_with(saved_urls)
		panes[1]._widget.set_restored_history.assert_not_called()
		# Saving serializes a nonempty list and omits empty/missing history.
		pane_widget = Mock()
		pane_widget.get_location.return_value = 'file://C:/Work/B'
		pane_widget.get_default_column_widths.return_value = [200]
		pane_widget.get_column_widths_by_name.return_value = {'core.Name': 200}
		pane_widget.get_session_history.return_value = saved_urls
		saved = manager._read_pane_settings(pane_widget)
		self.assertEqual(saved_urls, saved['history'])
		pane_widget.get_session_history.return_value = []
		self.assertNotIn('history', manager._read_pane_settings(pane_widget))

	def test_startup_version_messages_and_persistence(self):
		version = '0.3.0'
		for key, previous_version in (
			(None, None), ('app_version', version),
			('app_version', '0.2.2'), ('fman_version', '1.7.5')
		):
			with self.subTest(key=key, previous_version=previous_version):
				settings = _Settings({})
				if key is not None:
					settings[key] = previous_version
				manager = SessionManager(settings, None, None, version)
				window = Mock()
				window.saveGeometry.return_value = b'geometry'
				window.saveState.return_value = b'state'
				window.get_panes.return_value = []
				expected = 'v%s ready.' % version
				if previous_version and previous_version != version:
					expected = 'Updated to v%s.' % version

				manager._show_startup_messages(window)

				window.show_status_message.assert_called_once_with(
					expected, timeout_secs=5
				)
				manager.on_close(window)
				self.assertEqual(version, settings['app_version'])
				self.assertNotIn('fman_version', settings)
				self.assertNotIn('is_licensed', settings)
				self.assertEqual(1, settings.flush_calls)
				restored = SessionManager(settings, None, None, version)
				window.show_status_message.reset_mock()
				restored._show_startup_messages(window)
				window.show_status_message.assert_called_once_with(
					'v%s ready.' % version, timeout_secs=5
				)

	def test_current_app_version_takes_precedence_over_legacy_value(self):
		settings = _Settings({
			'app_version': '0.3.0',
			'fman_version': '1.7.5'
		})
		manager = SessionManager(settings, None, None, '0.3.0')
		window = Mock()

		manager._show_startup_messages(window)

		window.show_status_message.assert_called_once_with(
			'v0.3.0 ready.', timeout_secs=5
		)

	def test_first_run_starts_windowed_at_default_size(self):
		window = _Window()
		manager = SessionManager({}, None, None, '1.7.5')

		with patch('fman.impl.session.Thread'):
			manager.show_main_window(window)

		self.assertEqual([(1280, 800)], window._widget.resize_calls)
		self.assertEqual(1, window._widget.show_calls)
		self.assertEqual(0, window._widget.show_maximized_calls)

	def test_saved_window_geometry_and_state_are_restored(self):
		geometry = b'geometry'
		state = b'state'
		settings = {
			'window_geometry': _encode(geometry),
			'window_state': _encode(state),
			'panes': [{}, {}]
		}
		window = _Window()
		manager = SessionManager(settings, None, None, '1.7.5')

		with patch('fman.impl.session.Thread'):
			manager.show_main_window(window)

		self.assertEqual([geometry], window._widget.restored_geometries)
		self.assertEqual([(state, manager._MAIN_WINDOW_VERSION)],
						 window._widget.restored_states)
		self.assertEqual([], window._widget.resize_calls)
		self.assertEqual(1, window._widget.show_calls)

	def test_reset_window_geometry_clears_settings_and_resizes_window(self):
		settings = _Settings({
			'window_geometry': 'geometry',
			'window_state': 'state',
			'panes': [{}, {}]
		})
		window = _Window()
		manager = SessionManager(settings, None, None, '1.7.5')

		manager.reset_window_geometry(window)

		self.assertNotIn('window_geometry', settings)
		self.assertNotIn('window_state', settings)
		self.assertIn('panes', settings)
		self.assertEqual(1, settings.flush_calls)
		self.assertEqual([(1280, 800)], window.reset_geometry_calls)

	def test_reset_window_geometry_survives_close_and_restart(self):
		settings = _Settings({
			'window_geometry': _encode(b'previous position'),
			'window_state': _encode(b'previous state'),
			'panes': [{}, {}]
		})
		manager = SessionManager(settings, None, None, 'test')
		window = Mock()
		window._widget.saveGeometry.return_value = b'previous position'
		window._widget.saveState.return_value = b'previous state'
		window._widget.get_panes.return_value = []

		manager.reset_window_geometry(window)
		manager.on_close(window._widget)

		self.assertNotIn('window_geometry', settings)
		self.assertNotIn('window_state', settings)
		self.assertEqual('test', settings['app_version'])
		self.assertEqual(2, settings.flush_calls)
		restarted = _Window()
		with patch('fman.impl.session.Thread'):
			SessionManager(settings, None, None, 'test').show_main_window(restarted)
		self.assertEqual([], restarted._widget.restored_geometries)
		self.assertEqual([], restarted._widget.restored_states)
		self.assertEqual([(1280, 800)], restarted._widget.resize_calls)

	def test_existing_session_without_geometry_uses_default_size(self):
		window = _Window()
		manager = SessionManager({'panes': [{}, {}]}, None, None, 'test')

		with patch('fman.impl.session.Thread'):
			manager.show_main_window(window)

		self.assertEqual([(1280, 800)], window._widget.resize_calls)
		self.assertEqual([], window._widget.restored_geometries)
		self.assertEqual(1, window._widget.show_calls)

	def test_invalid_geometry_or_state_falls_back_to_defaults(self):
		for geometry, state in (('abcde', _encode(b'state')), (_encode(b'rejected'), 7), (12, 'abcde')):
			with self.subTest(geometry=geometry, state=state):
				settings = {'window_geometry': geometry, 'window_state': state, 'panes': [{}, {}]}
				window = _Window()
				with patch('fman.impl.session.Thread'):
					SessionManager(settings, None, None, 'test').show_main_window(window)
				self.assertEqual([(1280, 800)], window._widget.resize_calls)
				self.assertEqual(1, window._widget.show_calls)
				self.assertNotIn('window_geometry', settings)
				self.assertEqual(state == _encode(b'state'), 'window_state' in settings)
				self.assertEqual([(b'state', 1)] if state == _encode(b'state') else [], window._widget.restored_states)


class _Window:
	def __init__(self):
		self._widget = _MainWindow()
		self.reset_geometry_calls = []

	def add_pane(self):
		return object()

	def reset_geometry(self, width, height):
		self.reset_geometry_calls.append((width, height))


class _Settings(dict):
	def __init__(self, values):
		super().__init__(values)
		self.flush_calls = 0

	def flush(self):
		self.flush_calls += 1


class _MainWindow:
	def __init__(self):
		self.resize_calls = []
		self.show_calls = 0
		self.show_maximized_calls = 0
		self.restored_geometries = []
		self.restored_states = []

	def resize(self, width, height):
		self.resize_calls.append((width, height))

	def show(self):
		self.show_calls += 1

	def showMaximized(self):
		self.show_maximized_calls += 1

	def restoreGeometry(self, geometry):
		self.restored_geometries.append(geometry)
		return geometry != b'rejected'

	def restoreState(self, state, version):
		self.restored_states.append((state, version))

	def show_status_message(self, text, timeout_secs=None):
		pass
