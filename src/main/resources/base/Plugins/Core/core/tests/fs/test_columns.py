from core import Name, Size, Modified
from fman.impl.model.listing import sort_order
from fman.listing import Listing
from unittest import TestCase

class ColumnTest:
	def setUp(self):
		self._entries = {
			'a': {
				'is_dir': False, 'size': 1, 'mtime': 1473339042.0
			},
			'b': {
				'is_dir': False, 'size': 0, 'mtime': 1473339043.0
			},
			'B': {
				'is_dir': False, 'size': 2, 'mtime': 1473339042.0
			},
			'a_dir': {
				'is_dir': True, 'size': 3, 'mtime': 1473339045.0
			},
			'b_dir': {
				'is_dir': True, 'size': 4, 'mtime': 1473339046.0
			},
			'unknown': {
				'is_dir': False, 'size': None, 'mtime': None
			}

		}
		self._column = self.column_class()
	def displayed(self, *paths, is_ascending=True):
		"""`paths` in the order the pane shows them, sorted by this column."""
		entries = [self._entries.get(path, {}) for path in paths]
		listing = Listing.create('test://', paths,
			is_dir=tuple(entry.get('is_dir', False) for entry in entries),
			sizes=tuple(entry.get('size') for entry in entries),
			mtimes_ns=tuple(None if entry.get('mtime') is None else int(entry['mtime'] * 1_000_000_000)
				for entry in entries))
		return tuple(paths[index] for index in sort_order(listing, self._column, is_ascending))
	def check_order(self, *chain, is_ascending=True):
		for shuffled in (chain, tuple(reversed(chain))):
			self.assertEqual(chain, self.displayed(*shuffled, is_ascending=is_ascending))

class NameTest(ColumnTest, TestCase):

	column_class = Name

	def test_numeric_boundaries_unicode_and_arbitrary_lengths(self):
		from fman.impl.util.natural import natural_key
		names = ['file' + digits for digits in ('0', '2', '10', '999999', '1000000', '9' * 99, '1' + '0' * 99, '9' * 5000)]
		self.assertEqual(names, sorted(reversed(names), key=natural_key))
		self.assertEqual(natural_key('file2'), natural_key('file\u0660\u0662'))
		self.assertEqual(natural_key('FILE000'), natural_key('file\u0660'))
		self.check_order(*names)
		self.check_order(*reversed(names), is_ascending=False)
	def test_sort_matches_reference_across_segments_and_empty_labels(self):
		from fman.impl.util.natural import natural_key
		count = 2 * 4096 + 3
		names = tuple('entry%d' % index for index in range(count))
		labels = ('',) + names[1:-1] + ('',)
		is_dir = tuple(index % 2 == 0 for index in range(count))
		listing = Listing.create('test://', names, is_dir=is_dir, labels=labels)
		for ascending in (False, True):
			keys = tuple(('1' if d ^ ascending else '0') + natural_key(label) for label, d in zip(labels, is_dir))
			expected = sorted(range(count), key=keys.__getitem__, reverse=not ascending)
			self.assertEqual(expected, list(sort_order(listing, self._column, ascending)))
	def test_mixed_text_punctuation_and_numeric_ties(self):
		from fman.impl.util.natural import natural_key
		names = ['a', 'a!', 'a-2', 'a.2', 'a0', 'a2', 'a02', 'a2!', 'a2a', 'a10', 'a_', 'ab']
		self.assertEqual(names, sorted(names, key=natural_key))
		self.assertEqual(list(reversed(names)), sorted(reversed(names), key=natural_key, reverse=True))
	def test_less(self):
		self.check_order('a', 'b')
	def test_less_numbers(self):
		self.check_order('foo 2.txt', 'foo 10.txt')
		self.check_order('2 foo.txt', '10 foo.txt')
		self.check_order('2', '10')
		self.check_order('2', 'a1.txt')
		self.check_order('file.txt', 'file1.txt')
		self.check_order('02 Google Apps.pdf', '15 Tarsnap.pdf')
	def test_upper_case(self):
		self.check_order('a', 'B')
	def test_directories_before_files(self):
		self.check_order('a_dir', 'b_dir', 'a')
	def test_descending(self):
		self.check_order('b_dir', 'a_dir', 'b', 'a', is_ascending=False)

class SizeTest(ColumnTest, TestCase):

	column_class = Size

	def test_less(self):
		self.check_order('b', 'a')
	def test_descending(self):
		self.check_order('a', 'b', is_ascending=False)
	def test_unknown_sizes_last_in_both_directions(self):
		self.check_order('b', 'a', 'unknown')
		self.check_order('a', 'b', 'unknown', is_ascending=False)
	def test_directories_by_name_before_files(self):
		self.check_order('a_dir', 'b_dir', 'b')
	def test_directories_by_name_before_files_descending(self):
		self.check_order('a_dir', 'b_dir', 'a', 'b', is_ascending=False)

class ModifiedTest(ColumnTest, TestCase):

	column_class = Modified

	def test_less(self):
		self.check_order('a', 'b')
	def test_descending(self):
		self.check_order('b', 'a', is_ascending=False)
	def test_unknown_times_last_in_both_directions(self):
		self.check_order('a', 'b', 'unknown')
		self.check_order('b', 'a', 'unknown', is_ascending=False)
	def test_equal_times_keep_name_order_in_both_directions(self):
		self.check_order('a', 'B', 'b')
		self.check_order('b', 'a', 'B', is_ascending=False)
	def test_directories_before_files(self):
		self.check_order('a_dir', 'b_dir', 'a')