from fman.impl.view.resize_cols_to_contents import \
	_get_ideal_column_widths, _lines_widths, _resize_column, ResizeColumnsToContents
from types import SimpleNamespace
from unittest import TestCase

class ApplyColumnWidthsTest(TestCase):
	def test_suppresses_handler_and_restores_previous_state(self):
		for enabled in (True, False):
			with self.subTest(enabled=enabled):
				calls = []
				view = SimpleNamespace(_handle_col_resize=enabled)
				def resize(column, width):
					self.assertFalse(view._handle_col_resize)
					calls.append((column, width))
				view.setColumnWidth = resize
				ResizeColumnsToContents._apply_column_widths(view, [120, 80, 60])
				self.assertEqual([(0, 120), (1, 80), (2, 60)], calls)
				self.assertIs(enabled, view._handle_col_resize)
	def test_restores_previous_state_after_error(self):
		for enabled in (True, False):
			with self.subTest(enabled=enabled):
				view = SimpleNamespace(_handle_col_resize=enabled)
				def resize(column, width):
					self.assertFalse(view._handle_col_resize)
					raise RuntimeError('resize failed')
				view.setColumnWidth = resize
				with self.assertRaisesRegex(RuntimeError, 'resize failed'):
					ResizeColumnsToContents._apply_column_widths(view, [120])
				self.assertIs(enabled, view._handle_col_resize)

class GetIdealColumnWidthsTest(TestCase):
	def test_one_column_no_change(self):
		self._expect([1], [1], [1], 1)
	def test_one_column_truncated(self):
		self._expect([2], [1], [2], 2)
	def test_one_column_too_large(self):
		self._expect([1], [2], [1], 1)
	def test_two_cols(self):
		self._expect([2, 1], [1, 2], [2, 1], 3)
	def test_truncate_first_col(self):
		self._expect([400, 100], [500, 100], [500, 100], 500, delta_percent=3)
	def test_maximize_window(self):
		self._expect([2, 1], [1, 1], [1, 1], 3)
	def test_spare_width_can_go_to_the_last_column(self):
		# A search result's Text keeps the room it has, and gets what a resize adds.
		self.assertEqual([100, 40, 260], _get_ideal_column_widths([100, 40, 160], [60, 40, 50], 400, True))
		self.assertEqual([100, 40, 160], _get_ideal_column_widths([100, 40, 160], [60, 40, 50], 300, True))
	def test_lines_give_the_first_column_a_share_and_the_last_the_rest(self):
		self.assertEqual([180, 45, 375], _lines_widths([60, 45, 2000], 600, .3))
	def _expect(
		self, result, widths, min_widths, available_width, delta_percent=0
	):
		actual = \
			_get_ideal_column_widths(widths, min_widths, available_width)
		self.assertEqual(len(result), len(actual))
		if delta_percent:
			for r, a in zip(result, actual):
				if delta_percent:
					delta = int(r * delta_percent / 100)
					self.assertLessEqual(r - delta, a)
					self.assertGreaterEqual(r + delta, a)
		else:
			self.assertEqual(result, actual)

class ResizeColumnTest(TestCase):
	def test_enlarge(self):
		self._expect([2, 1, 1], 0, 2, [1, 2, 1], [1, 1, 1])
	def test_shrink(self):
		self._expect([1, 2, 1], 0, 1, [2, 1, 1], [1, 1, 1])
	def test_shrink_below_available_width(self):
		self._expect([1, 1, 2], 0, 1, [2, 1, 2], [1, 1, 2], 4)
	def test_shrink_last_but_one(self):
		self._expect([1, 1, 2], 1, 1, [1, 2, 1], [2, 1, 2])
	def test_enlarge_trims_last_col(self):
		self._expect([2, 1], 0, 2, [1, 2], [1, 1], 3)
	def test_rightalign_last_col(self):
		self._expect([1, 2, 1], 0, 1, [2, 1, 1], [1, 1, 1])
	def _expect(
		self, result, col, old_size, widths, min_widths, available_width=None
	):
		if available_width is None:
			available_width = sum(widths)
		actual = _resize_column(
			col, old_size, widths, min_widths, available_width
		)
		self.assertEqual(result, actual)