from core.commands.goto import _shrink_visited_paths, SuggestLocations
from core.util import filenotfounderror
from os.path import normpath
from unittest import TestCase, skipIf

import os

class ShrinkVisiblePathsTest(TestCase):
	def test_navigation_retains_offline_history_without_probing(self):
		from core.commands.goto import GoToListener
		from unittest.mock import Mock, patch
		pane = Mock()
		pane.get_path.return_value = 'file://C:/current'
		listener = GoToListener(pane)
		listener.is_first_path_change = False
		visited = {'Z:\\offline': 3}
		with patch('core.commands.goto.load_json', return_value=visited), \
			patch('core.commands.goto.os.path.isdir', side_effect=AssertionError('No background probing')):
			listener.on_path_changed()
		self.assertEqual(3, visited['Z:\\offline'])
	def test_basic(self):
		vps = {'a': 1, 'b': 2, 'c': 3, 'd': 4, 'e': 5}
		_shrink_visited_paths(vps, 3)
		self.assertEqual({'c': 1, 'd': 2, 'e': 3}, vps)
	def test_multiple_similar(self):
		vps = {'a': 1, 'b': 1, 'c': 3, 'd': 3, 'e': 5}
		_shrink_visited_paths(vps, 3)
		self.assertEqual({'c': 1, 'd': 1, 'e': 2}, vps)

class GoToAddressTest(TestCase):
	"""Go To takes a search result's address (Done/FSPaneArch007.md, part 3)."""
	def test_an_address_is_opened_without_suggestions_or_existence_checks(self):
		from core.commands.goto import GoTo
		from unittest.mock import Mock, patch
		suggest = SuggestLocations({'C:\\src': 1}, Mock(isdir=Mock(side_effect=AssertionError('No probing'))))
		self.assertEqual([], suggest('C:\\src > fd x'))
		pane = Mock()
		with patch('core.commands.goto.show_quicksearch', return_value=('C:\\src > rg a b ', None)), \
				patch('core.commands.goto.load_json', return_value={'C:\\x': 1, 'C:\\y': 1, 'C:\\z': 1}), \
				patch('core.commands.goto.exists', side_effect=AssertionError('No existence check')):
			GoTo(pane)()
		pane.run_command.assert_called_once_with('open_directory', {'url': 'search://C:\\src > rg a b'})

class SuggestLocationsTest(TestCase):

	class StubLocalFileSystem:
		def __init__(self, files, home_dir):
			self.files = files
			self.home_dir = home_dir
		def isdir(self, path):
			if (path.endswith(' ')):
				# Strange behaviour on Windows: isdir('X ') returns True if X
				# (without space) exists.
				path = path.rstrip(' ')
			try:
				self._get_dir(path)
			except KeyError:
				return False
			return True
		def _get_dir(self, path):
			if not path:
				raise KeyError(path)
			path = normpath(path)
			parts = path.split(os.sep) if path != os.sep else ['']
			if len(parts) > 1 and parts[-1] == '':
				parts = parts[:-1]
			curr = self.files
			for part in parts:
				for file_name, items in curr.items():
					if self._normcase(file_name) == self._normcase(part):
						curr = items
						break
				else:
					raise KeyError(part)
			return curr
		def expanduser(self, path):
			return path.replace('~', self.home_dir)
		def listdir(self, path):
			try:
				return sorted(list(self._get_dir(path)))
			except KeyError as e:
				raise filenotfounderror(path) from e
		def resolve(self, path):
			is_case_sensitive = False
			if is_case_sensitive:
				return path
			dir_ = os.path.dirname(path)
			if dir_ == path:
				# We're at the root of the file system.
				return path
			dir_ = self.resolve(dir_)
			try:
				dir_contents = self.listdir(dir_)
			except OSError:
				matching_names = []
			else:
				matching_names = [
					f for f in dir_contents
					if f.lower() == os.path.basename(path).lower()
				]
			if not matching_names:
				return path
			return os.path.join(dir_, matching_names[0])
		def samefile(self, f1, f2):
			return self._get_dir(f1) == self._get_dir(f2)
		def find_folders_starting_with(self, prefix):
			return list(
				self._find_folders_recursive(self.files, prefix.lower()))
		def _find_folders_recursive(self, files, prefix):
			for f, subfiles in files.items():
				if f.lower().startswith(prefix):
					yield f
				for sub_f in self._find_folders_recursive(subfiles, prefix):
					# We don't use join(...) here because of the case f=''. We
					# want '/sub_f' but join(f, sub_f) would give just 'sub_f'.
					yield f + os.sep + sub_f
		def _normcase(self, path):
			return path.lower()

	def test_empty_suggests_recent_locations(self):
		expected_paths = [
			'~/Dropbox/Work', '~/Dropbox', '~/Downloads', '~/Dropbox/Private',
			'~/s-u-b-s-t-r', '~/My-substr', '~'
		]
		self._check_query_returns(
			'', expected_paths, [[]] * len(expected_paths)
		)
	def test_basename_matches(self):
		self._check_query_returns(
			'dow', ['~/Downloads', '~/Dropbox/Work'], [[2, 3, 4], [2, 4, 10]]
		)
	def test_exact_match_takes_precedence(self):
		expected_paths = [
			'~', '~/Dropbox', '~/Downloads', '~/s-u-b-s-t-r', '~/My-substr',
			'~/.hidden', '~/Unvisited'
		]
		self._check_query_returns(
			'~', expected_paths, [[0]] * len(expected_paths)
		)
	def test_prefix_match(self):
		self._check_query_returns('~/dow', ['~/Downloads'], [[0, 1, 2, 3, 4]])
	def test_existing_path(self):
		self._check_query_returns(
			'~/Unvisited', ['~/Unvisited', '~/Unvisited/Dir']
		)
	def test_existing_path_wrong_case(self):
		self._check_query_returns(
			'~/unvisited', ['~/Unvisited', '~/Unvisited/Dir']
		)
	def test_enter_path_slash(self):
		highlight = list(range(len('~/Unvisited')))
		self._check_query_returns(
			'~/Unvisited/', ['~/Unvisited', '~/Unvisited/Dir'],
			[highlight, highlight]
		)
	def test_trailing_space(self):
		self._check_query_returns('~/Downloads ', [])
	def test_hidden(self):
		self._check_query_returns('~/.', ['~/.hidden'])
	def test_filesystem_search(self):
		# No visited paths:
		self.instance = SuggestLocations({}, self.fs)
		# Should still find Downloads by prefix:
		self._check_query_returns('dow', ['~/Downloads'], [[2, 3, 4]])
	def test_home_dir_expanded(self):
		self._check_query_returns(
			os.path.dirname(self.home_dir),
			[os.path.dirname(self.home_dir), self.home_dir]
		)
	def test_substring(self):
		# Should return My-substr before ~/s-u-b-s-t-r even though the latter
		# has a higher count:
		self._check_query_returns(
			'sub', ['~/My-substr', '~/s-u-b-s-t-r'], [[5, 6, 7], [2, 4, 6]]
		)
	def test_unicode_highlights_use_utf16_positions_of_the_title(self):
		visited = {self.home_dir + os.sep + name: 1 for name in ('\U0001f4c1 Photos', '\u0130zmir')}
		self.instance = SuggestLocations(visited, self.fs)
		self._check_query_returns('photos', ['~/\U0001f4c1 Photos'], [[5, 6, 7, 8, 9, 10]])
		self._check_query_returns('zmir', ['~/\u0130zmir'], [[3, 4, 5, 6]])
	def test_drive_without_backslash_lists_the_drive_in_any_case(self):
		for query in ('C:', 'c:'):
			with self.subTest(query=query):
				self._check_query_returns(query, [query + '/', query + '/Users'])
	def test_home_prefix_only_at_a_folder_boundary(self):
		from core.commands.goto import unexpand_user
		expand = self.fs.expanduser
		self.assertEqual('~', unexpand_user(self.home_dir, expand))
		self.assertEqual('~\\Docs', unexpand_user(self.home_dir.upper() + '\\Docs', expand))
		self.assertEqual('C:\\Users\\michaela\\Docs', unexpand_user('C:\\Users\\michaela\\Docs', expand))
	def test_default_paths_skip_an_unreadable_home(self):
		from core.commands.goto import GoTo
		from tempfile import TemporaryDirectory
		from unittest.mock import Mock
		with TemporaryDirectory() as directory:
			self.assertEqual([], list(GoTo(Mock())._get_nonhidden_subdirs(os.path.join(directory, 'missing'))))
	def setUp(self):
		root = 'C:'
		files = {
			root: {
				'Users': {
					'michael': {
						'.hidden': {},
						'Downloads': {},
						'Dropbox': {
							'Work': {}, 'Private': {}
						},
						'Unvisited': {
							'Dir': {}
						},
						'My-substr': {},
						's-u-b-s-t-r': {},
					}
				}
			},
			'.': {}
		}
		self.home_dir = r'C:\Users\michael'
		self.fs = self.StubLocalFileSystem(files, home_dir=self.home_dir)
		visited_paths = {
			self._replace_pathsep(self.fs.expanduser(k)): v
			for k, v in [
				('~', 1),
				('~/Downloads', 5),
				('~/Dropbox', 6),
				('~/Dropbox/Work', 7),
				('~/Dropbox/Private', 4),
				('~/My-substr', 2),
				('~/s-u-b-s-t-r', 3) # Note: Higher count than My-substr
			]
		}
		self.instance = SuggestLocations(visited_paths, self.fs)
	def _check_query_returns(self, query, paths, highlights=None):
		query = self._replace_pathsep(query)
		paths = list(map(self._replace_pathsep, paths))
		if highlights is None:
			highlights = [self._full_range(query)] * len(paths)
		result = list(self.instance(query))
		self.assertEqual(paths, [item.title for item in result])
		self.assertEqual(highlights, [item.highlight for item in result])
	def _replace_pathsep(self, path):
		return path.replace('/', os.sep)
	def _full_range(self, string):
		return list(range(len(string)))