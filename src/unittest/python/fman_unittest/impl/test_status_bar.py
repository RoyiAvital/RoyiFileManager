from fman.impl.status_bar import ACTIVE_PANE, DEFAULT_SETTINGS, DISABLED, \
	PaneStatusSnapshot, StatusCalculationService, StatusEntry, \
	PaneStatusWidget, _CancellationToken, calculate_status_summary, format_size, \
	next_status_bar_mode, validate_status_bar_settings
from PyQt5.QtCore import QCoreApplication, QEventLoop, QObject, QThread, \
	QTimer, pyqtSignal, pyqtSlot
from PyQt5.QtWidgets import QApplication
from unittest import TestCase


class _ResultReceiver(QObject):
	def __init__(self, event_loop):
		super().__init__()
		self._event_loop = event_loop
		self.result = None
		self.received_on_thread = None
	@pyqtSlot(object, int, object)
	def receive(self, owner_id, generation, summary):
		self.result = owner_id, generation, summary
		self.received_on_thread = QThread.currentThread()
		self._event_loop.quit()


class _Pane(QObject):
	status_changed = pyqtSignal()
	def enable_status_tracking(self):
		pass
	def disable_status_tracking(self):
		pass
	def get_status_snapshot(self):
		return PaneStatusSnapshot(
			'file:///',
			(StatusEntry('file:///selected.txt', False, True, True),),
			True, False
		)


class _FileSystem:
	def query(self, _url, _attribute):
		return 42


class PaneStatusSnapshotTest(TestCase):
	def test_complete_snapshot_does_not_traverse_entries_again(self):
		from fman.impl.widgets import DirectoryPaneWidget
		from types import SimpleNamespace
		from unittest.mock import Mock
		entries = Mock()
		model = Mock()
		model.get_status_entries.return_value = entries
		model.get_location.return_value = 'file:///root'
		pane = SimpleNamespace(_model=model, _hidden_files_shown=True,
			get_selected_files=Mock(return_value=['file:///root/selected']), get_listing=Mock(return_value=None))
		self.assertEqual(PaneStatusSnapshot('file:///root', entries, True, True),
			DirectoryPaneWidget.get_status_snapshot(pane))
		model.get_status_entries.assert_called_once_with({'file:///root/selected'})


class StatusBarSettingsTest(TestCase):
	def test_free_space_gate_query_skip_error_and_cancellation(self):
		from fman.impl.status_bar import free_space_path, calculate_status_snapshot
		from fman.listing import Listing
		from unittest.mock import Mock, patch
		listing = Listing.create('file://C:/mount', (), scope=(1, b'1' * 16))
		self.assertEqual('C:\\mount', free_space_path(listing.location, listing))
		for location in ('file:////server/share', 'file://Z:/mapped', 'zip://C:/archive.zip'):
			self.assertIsNone(free_space_path(location, Listing.create(location, ())))
		for path in (None, 'C:\\mount'):
			for failure in (None, PermissionError):
				with patch('fman.impl.status_bar.shutil.disk_usage', return_value=Mock(free=100, total=200), side_effect=failure) as usage:
					result = calculate_status_snapshot(PaneStatusSnapshot(listing.location, (), True, False, path), Mock(), 5000, lambda: False)
					self.assertEqual(100 if path and not failure else None, result.free_bytes)
					self.assertEqual(bool(path), usage.called)
		with patch('fman.impl.status_bar.shutil.disk_usage') as usage:
			self.assertIsNone(calculate_status_snapshot(PaneStatusSnapshot(listing.location, (), True, False, 'C:\\mount'), Mock(), 5, lambda: True))
			usage.assert_not_called()

	def test_defaults_and_mode_cycle(self):
		self.assertEqual(DEFAULT_SETTINGS, validate_status_bar_settings(None))
		self.assertEqual(ACTIVE_PANE, next_status_bar_mode(DISABLED))
		self.assertEqual(DISABLED, next_status_bar_mode(ACTIVE_PANE))
	def test_invalid_values_fall_back_independently(self):
		self.assertEqual({
			'mode': ACTIVE_PANE, 'max_entries': 5000, 'size_divisor': 1024
		}, validate_status_bar_settings({
			'mode': ACTIVE_PANE, 'max_entries': True, 'size_divisor': 7
		}))


class FormatSizeTest(TestCase):
	def test_binary_units(self):
		self.assertEqual('1.0 KiB', format_size(1024))
		self.assertEqual('1.0 MiB', format_size(1024 ** 2))
	def test_decimal_units(self):
		self.assertEqual('1.0 KB', format_size(1000, 1000))
		self.assertEqual('1.0 MB', format_size(1000 ** 2, 1000))


class CalculateStatusSummaryTest(TestCase):
	def test_unreadable_total_does_not_invalidate_readable_selection(self):
		from unittest.mock import Mock
		entries = (StatusEntry('selected', False, True, True), StatusEntry('denied', False, True, False))
		result = calculate_status_summary(entries, Mock(side_effect=[0, PermissionError()]), True, 10)
		self.assertFalse(result.size_complete)
		self.assertTrue(result.selected_size_complete)
		self.assertEqual(0, result.size_bytes)
	def test_counts_and_sizes_visible_entries(self):
		entries = (
			StatusEntry('file://dir', True, True, True),
			StatusEntry('file://a', False, True, True),
			StatusEntry('file://b', False, True, False)
		)
		result = calculate_status_summary(
			entries, {'file://a': 10, 'file://b': 20}.__getitem__, True, 10
		)
		self.assertEqual((1, 2, 30), result[:3])
		self.assertEqual((1, 1, 10), result[6:9])
		self.assertTrue(result.size_complete)
	def test_unloaded_and_limited_entries_are_incomplete(self):
		entries = (
			StatusEntry('file://a', False, True, False),
			StatusEntry('file://b', False, True, True),
			StatusEntry('file://c', False, False, True)
		)
		result = calculate_status_summary(entries, lambda _: 5, False, 1)
		self.assertEqual(5, result.size_bytes)
		self.assertTrue(result.size_limited)
		self.assertFalse(result.size_complete)
		self.assertFalse(result.selected_size_complete)
	def test_unsupported_sizes_show_as_unsupported(self):
		def unsupported(_):
			raise NotImplementedError()
		result = calculate_status_summary(
			(StatusEntry('drives://C', False, True, False),),
			unsupported, True, 10
		)
		self.assertFalse(result.size_supported)
	def test_a_file_system_without_sizes_shows_them_as_unsupported(self):
		def missing(_):
			raise AttributeError('size_bytes')
		result = calculate_status_summary((StatusEntry('other://a', False, True, False),), missing, True, 10)
		self.assertEqual((1, False), (result.file_count, result.size_supported))
	def test_cancellation_discards_result(self):
		result = calculate_status_summary(
			(StatusEntry('file://a', False, True, False),),
			lambda _: 1, True, 10, lambda: True
		)
		self.assertIsNone(result)


class ViewSummaryTest(TestCase):
	"""A search result's totals come from its table, never from the file system."""

	def test_names_count_folders_and_files_and_sum_known_sizes(self):
		from array import array
		from fman.impl.status_bar import ViewStatus, calculate_view_summary
		from fman.listing import Listing
		listing = Listing.create('view://1', ('a', 'sub', 'b', 'c'), is_dir=(False, True, False, False),
			sizes=(10, None, 20, None))
		every = calculate_view_summary(ViewStatus('', False, listing, array('I', (3, 0, 1, 2)), array('I', (2,))))
		self.assertEqual((1, 3, 30, False), every[:4])
		self.assertEqual((0, 1, 20, True), every[6:10])
		self.assertIsNone(every.line_count)
		# Filtered: only the shown rows count, and every size of them is known.
		shown = calculate_view_summary(ViewStatus('', False, listing, array('I', (0, 2)), array('I')))
		self.assertEqual((0, 2, 30, True), shown[:4])
		self.assertEqual((0, 0, 0), shown[6:9])

	def test_lines_count_each_file_once(self):
		from array import array
		from fman.impl.status_bar import ViewStatus, calculate_view_summary
		from fman.listing import Listing
		listing = Listing.create('view://2', ('a.cpp:1', 'a.cpp:5', 'sub|b.h:2'), sizes=(100, 100, 7),
			labels=('a.cpp', 'a.cpp', 'sub\\b.h'))
		result = calculate_view_summary(ViewStatus('', True, listing, array('I', (0, 1, 2)), array('I', (0, 1))))
		self.assertEqual((3, 2, 107, True), (result.line_count, result.file_count, result.size_bytes, result.size_complete))
		self.assertEqual((2, 1, 100), (result.selected_line_count, result.selected_file_count, result.selected_size_bytes))


class PaneStatusWidgetTest(TestCase):
	def test_worker_result_renders_selected_details(self):
		app = QApplication.instance() or QApplication([])
		event_loop = QEventLoop()
		service = StatusCalculationService(_FileSystem())
		widget = PaneStatusWidget(service, 10, 1024)
		widget.bind(_Pane())
		QTimer.singleShot(500, event_loop.quit)
		event_loop.exec()
		service.shutdown()
		self.assertEqual('1 files', widget._files.text())
		self.assertEqual(
			'Selected: 0 dirs, 1 files, 42 B', widget._selection.text()
		)
		self.assertIsNotNone(app)
	def test_a_failed_calculation_clears_the_last_totals(self):
		app = QApplication.instance() or QApplication([])
		event_loop = QEventLoop()
		failing = _FileSystem()
		failing.query = lambda url, attribute: 1 / 0
		service = StatusCalculationService(failing)
		widget = PaneStatusWidget(service, 10, 1024)
		widget._files.setText('36 files')
		widget._size.setText('Size: 65.2 MiB')
		widget.bind(_Pane())
		QTimer.singleShot(500, event_loop.quit)
		event_loop.exec()
		service.shutdown()
		self.assertEqual(('', ''), (widget._files.text(), widget._size.text()))
		self.assertEqual('Hidden: hidden', widget._hidden.text())
		self.assertIsNotNone(app)


class StatusCalculationServiceTest(TestCase):
	def test_worker_result_is_published_on_qt_thread(self):
		app = QCoreApplication.instance() or QCoreApplication([])
		event_loop = QEventLoop()
		receiver = _ResultReceiver(event_loop)
		service = StatusCalculationService(_FileSystem())
		service.finished.connect(receiver.receive)
		snapshot = PaneStatusSnapshot(
			'file:///',
			(StatusEntry('file:///selected.txt', False, True, True),),
			True, False
		)
		QTimer.singleShot(
			0, lambda: service.submit(
				7, 3, snapshot, 10, _CancellationToken()
			)
		)
		QTimer.singleShot(2000, event_loop.quit)
		event_loop.exec()
		service.shutdown()
		self.assertIsNotNone(receiver.result)
		self.assertEqual((7, 3), receiver.result[:2])
		self.assertEqual(1, receiver.result[2].selected_file_count)
		self.assertEqual(service.thread(), receiver.received_on_thread)
		self.assertIsNotNone(app)