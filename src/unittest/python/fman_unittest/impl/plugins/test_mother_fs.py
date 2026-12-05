from fman.fs import FileSystem, cached
from fman.impl.plugins.mother_fs import MotherFileSystem
from fman_unittest.impl.model import StubFileSystem
from threading import Thread, Lock
from time import sleep
from unittest import TestCase

class MotherFileSystemTest(TestCase):
	def test_optional_columns_skip_unknown_and_duplicates(self):
		mother = MotherFileSystem()
		column = object()
		mother.register_column('size.Column', column)
		with self.assertLogs('fman.impl.plugins.mother_fs', level='WARNING'):
			self.assertEqual((column,), mother.get_optional_columns(['missing.Column', 'size.Column', 'size.Column']))
	def test_exists(self):
		fs = StubFileSystem({
			'a': {}
		})
		mother_fs = self._create_mother_fs(fs)
		self.assertTrue(mother_fs.exists('stub://a'))
		self.assertFalse(mother_fs.exists('stub://b'))
		mother_fs.touch('stub://b')
		self.assertTrue(mother_fs.exists('stub://b'))
	def test_delete_removes_from_parent_listing(self):
		fs = StubFileSystem({
			'a': {
				'is_dir': True, 'files': ['b']
			},
			'a/b': {}
		})
		mother_fs = self._create_mother_fs(fs)
		self.assertEqual(['b'], list(mother_fs.iterdir('stub://a')))
		mother_fs.delete('stub://a/b')
		self.assertEqual([], list(mother_fs.iterdir('stub://a')))
		self.assertFalse(mother_fs.exists('stub://a/b'))
	def test_delete_removes_children(self):
		fs = StubFileSystem({
			'': {'is_dir': True, 'files': ['a']},
			'a': {
				'is_dir': True, 'files': ['b']
			},
			'a/b': {}
		})
		mother_fs = self._create_mother_fs(fs)
		# Put in cache:
		mother_fs.is_dir('stub://a/b')
		mother_fs.delete('stub://a')
		self.assertFalse(mother_fs.exists('stub://a/b'))
	def test_default_prepare_trash_moves_to_trash(self):
		fs = TrashOnlyFileSystem()
		mother_fs = self._create_mother_fs(fs)
		tasks = mother_fs.prepare_trash('trash://a/b')
		self.assertEqual(1, len(tasks))
		self.assertEqual('Deleting b', tasks[0].get_title())
		tasks[0]()
		self.assertEqual(['a/b'], fs.trashed)
		self.assertEqual([], fs.deleted)
	def test_default_prepare_trash_requires_move_to_trash(self):
		fs = StubFileSystem({'a': {}})
		mother_fs = self._create_mother_fs(fs)
		with self.assertRaises(NotImplementedError):
			mother_fs.prepare_trash('stub://a')
	def test_iterdir_is_lazy_and_uncached(self):
		fs = LazyFileSystem({'a': ['b', 'c']})
		mother_fs = self._create_mother_fs(fs)
		names = mother_fs.iterdir('lazy://a')
		mother_fs.notify_file_added('lazy://a/b')
		self.assertEqual(0, fs.num_yielded)
		self.assertEqual(['b', 'c'], list(names))
		fs._dirs['a'].append('d')
		self.assertEqual(['b', 'c', 'd'], list(mother_fs.iterdir('lazy://a')))
	def test_no_concurrent_is_dir_queries(self):
		fs = FileSystemCountingIsdirCalls()
		mother_fs = self._create_mother_fs(fs)
		def _new_thread():
			return Thread(target=mother_fs.is_dir, args=('fscic://test',))
		t1, t2 = _new_thread(), _new_thread()
		t1.start()
		t2.start()
		t1.join()
		t2.join()
		self.assertEqual(1, fs.num_is_dir_calls)
	def test_permission_error(self):
		fs = FileSystemRaisingError()
		mother_fs = self._create_mother_fs(fs)
		# Put 'foo' in cache:
		mother_fs.is_dir('fsre://foo')
		with self.assertRaises(PermissionError):
			mother_fs.iterdir('fsre://foo')
	def test_is_dir_file(self):
		fs = StubFileSystem({
			'a': {}
		})
		mother_fs = self._create_mother_fs(fs)
		self.assertFalse(mother_fs.is_dir('stub://a'))
	def test_is_dir_nonexistent(self):
		fs = StubFileSystem({})
		mother_fs = self._create_mother_fs(fs)
		url = 'stub://non-existent'
		with self.assertRaises(FileNotFoundError):
			mother_fs.is_dir(url)
		self.assertFalse(mother_fs.exists(url))
		mother_fs.mkdir(url)
		self.assertTrue(mother_fs.is_dir(url))
	def test_remove_child(self):
		fs = StubFileSystem({
			'a': {'is_dir': True}
		})
		mother_fs = self._create_mother_fs(fs)
		self.assertTrue(mother_fs.is_dir('stub://a'))
		mother_fs.remove_child(fs.scheme)
		mother_fs.add_child(fs.scheme, StubFileSystem({}))
		with self.assertRaises(FileNotFoundError):
			mother_fs.is_dir('stub://a')
	def test_mkdir_publishes_an_addition(self):
		mother_fs = self._create_mother_fs(StubFileSystem({}))
		url = 'stub://test'
		with self.assertRaises(FileNotFoundError):
			# This should not put `url` in cache:
			mother_fs.is_dir(url)
		records = []
		mother_fs.journal.subscribe(records.append)
		mother_fs.mkdir(url)
		self.assertEqual([('added', url)], [(record.kind, record.url) for record in records])
	def test_a_provider_registered_through_the_plugin_wrapper_publishes(self):
		from fman.impl.plugins.plugin import FileSystemWrapper
		from unittest.mock import Mock
		fs = StubFileSystem({})
		mother_fs = MotherFileSystem()
		mother_fs.add_child(fs.scheme, FileSystemWrapper(fs, mother_fs, Mock()))
		records = []
		mother_fs.journal.subscribe(records.append)
		mother_fs.mkdir('stub://new')
		mother_fs.watch('stub://new').release()
		self.assertEqual(['stub://new'], [record.url for record in records])
	def test_moves_are_reported_within_one_file_system(self):
		mother_fs = self._create_mother_fs(StubFileSystem({'a': {}}))
		mother_fs.add_child('other://', StubFileSystem({}))
		records = []
		mother_fs.journal.subscribe(records.append)
		mother_fs.notify_file_moved('stub://a', 'stub://b')
		with self.assertRaises(ValueError):
			mother_fs.notify_file_moved('stub://b', 'other://b')
		self.assertEqual([('moved', 'stub://a', 'stub://b')],
			[(record.kind, record.url, record.destination) for record in records])
	def test_a_removed_file_system_reports_its_root_and_publishes_nothing_more(self):
		fs = ValuesFileSystem({'folder/file': 'old'})
		mother_fs = self._create_mother_fs(fs)
		self.assertEqual('old', mother_fs.query('values://folder/file', 'stat'))
		records = []
		mother_fs.journal.subscribe(records.append)
		mother_fs.remove_child(fs.scheme)
		fs.values['folder/file'] = 'new'
		fs.notify_file_changed('folder/file')
		self.assertEqual([('removed', 'values://')], [(record.kind, record.url) for record in records])
		# Its cache is still cleared.
		self.assertEqual('new', fs.stat('folder/file'))
	def test_a_replaced_file_system_publishes_nothing_more(self):
		fs = ValuesFileSystem({'file': 'old'})
		mother_fs = self._create_mother_fs(fs)
		mother_fs.add_child(fs.scheme, ValuesFileSystem({}))
		records = []
		mother_fs.journal.subscribe(records.append)
		fs.notify_file_changed('file')
		self.assertEqual([], records)
	def test_a_change_is_reported_even_when_clearing_its_cached_metadata_fails(self):
		from unittest.mock import patch
		deep = '/'.join(['d'] * 1100) + '/file'
		fs = ValuesFileSystem({deep: 'old'})
		mother_fs = self._create_mother_fs(fs)
		records = []
		mother_fs.journal.subscribe(records.append)
		self.assertEqual('old', mother_fs.query('values://' + deep, 'stat'))
		fs.values[deep] = 'new'
		fs.notify_file_changed(deep)
		self.assertEqual('new', mother_fs.query('values://' + deep, 'stat'))
		with patch.object(fs.cache, 'clear', side_effect=[MemoryError('no room'), None]) as clear, \
			self.assertLogs('fman.fs', 'WARNING'):
			self.assertEqual(['no room'], fs._publish('changed', 'file'))
		self.assertEqual('', clear.call_args.args[0])
		self.assertEqual(['values://' + deep, 'values://file'], [record.url for record in records])
	def test_relative_paths(self):
		mother_fs = self._create_mother_fs(StubFileSystem({
			'a': {'is_dir': True},
			'a/b': {'is_dir': True}
		}))
		self.assertTrue(mother_fs.is_dir('stub://a/b/..'))
		mother_fs.move('stub://a', 'stub://b')
		with self.assertRaises(FileNotFoundError):
			mother_fs.is_dir('stub://a/b/..')
		mother_fs.touch('stub://a/../c')
		self.assertTrue(mother_fs.exists('stub://c'))
		mother_fs.mkdir('stub://a/../dir')
		self.assertTrue(mother_fs.is_dir('stub://a/../dir'))
		self.assertTrue(mother_fs.is_dir('stub://dir'))
		mother_fs.move('stub://a/b', 'stub://a/../b')
		self.assertTrue(mother_fs.exists('stub://b'))
	def test_notify_file_changed_clears_cached_children_before_subscribers(self):
		fs = ValuesFileSystem({'folder/file': 'old'})
		mother_fs = self._create_mother_fs(fs)
		url = 'values://folder/file'
		self.assertEqual('old', mother_fs.query(url, 'stat'))
		fs.values['folder/file'] = 'new'
		self.assertEqual('old', mother_fs.query(url, 'stat'))
		seen = []
		mother_fs.journal.subscribe(lambda record: seen.append(mother_fs.query(url, 'stat')))
		mother_fs.notify_file_changed('values://folder')
		self.assertEqual(['new'], seen)
	def test_read_only_file_system_is_refused_before_it_or_the_fallback_runs(self):
		from io import UnsupportedOperation
		from unittest.mock import Mock
		read_only, other = Mock(scheme='ro://', read_only_message='Read-only here.'), Mock(scheme='rw://')
		other.read_only_message = ''
		mother_fs = MotherFileSystem()
		for fs in (read_only, other):
			mother_fs.add_child(fs.scheme, fs)
		inside, outside = 'ro://a/b', 'rw://a/c'
		for name, call in (
				('touch', lambda: mother_fs.touch(inside)), ('mkdir', lambda: mother_fs.mkdir(inside)),
				('makedirs', lambda: mother_fs.makedirs(inside)), ('delete', lambda: mother_fs.delete(inside)),
				('prepare_delete', lambda: mother_fs.prepare_delete(inside)),
				('move_to_trash', lambda: mother_fs.move_to_trash(inside)),
				('prepare_trash', lambda: mother_fs.prepare_trash(inside)),
				('move out', lambda: mother_fs.move(inside, outside)),
				('prepare_move in', lambda: mother_fs.prepare_move(outside, inside)),
				('rename_no_replace', lambda: mother_fs.rename_no_replace(inside, 'ro://a/d')),
				('copy in', lambda: mother_fs.copy(outside, inside)),
				('prepare_copy in', lambda: mother_fs.prepare_copy(outside, inside))):
			with self.subTest(name), self.assertRaisesRegex(UnsupportedOperation, 'Read-only here.'):
				call()
		self.assertEqual([], [call for call in read_only.mock_calls if call[0] != '_attach'])
		self.assertEqual([], [call for call in other.mock_calls if call[0] != '_attach'])
		other.prepare_copy.return_value = ['task']
		read_only.prepare_copy.return_value = ['extract']
		self.assertEqual(['extract'], mother_fs.prepare_copy(inside, outside))
	def test_file_system_with_an_empty_message_is_writable(self):
		fs = StubFileSystem({})
		mother_fs = self._create_mother_fs(fs)
		self.assertEqual('', fs.read_only_message)
		mother_fs.mkdir(fs.scheme + 'new')
		self.assertTrue(mother_fs.is_dir(fs.scheme + 'new'))
	def _create_mother_fs(self, fs):
		result = MotherFileSystem()
		result.add_child(fs.scheme, fs)
		return result

class ValuesFileSystem(FileSystem):

	scheme = 'values://'

	def __init__(self, values):
		super().__init__()
		self.values = values
	@cached
	def stat(self, path):
		return self.values[path]

class FileSystemCountingIsdirCalls(FileSystem):

	scheme = 'fscic://'

	def __init__(self):
		super().__init__()
		self.num_is_dir_calls = 0
		self._num_is_dir_calls_lock = Lock()
	@cached # prevents execution by multiple threads at the same time
	def is_dir(self, _):
		with self._num_is_dir_calls_lock:
			self.num_is_dir_calls += 1
		# Give other threads a chance to run:
		sleep(.1)
		return True

class FileSystemRaisingError(FileSystem):

	scheme = 'fsre://'

	def is_dir(self, path):
		return True
	def iterdir(self, path):
		raise PermissionError(path)

class LazyFileSystem(FileSystem):

	scheme = 'lazy://'

	def __init__(self, dirs):
		super().__init__()
		self._dirs = dirs
		self.num_yielded = 0
	def iterdir(self, path):
		for name in self._dirs[path]:
			self.num_yielded += 1
			yield name

class TrashOnlyFileSystem(FileSystem):

	scheme = 'trash://'

	def __init__(self):
		super().__init__()
		self.trashed = []
		self.deleted = []
	def move_to_trash(self, path):
		self.trashed.append(path)
	def delete(self, path):
		self.deleted.append(path)
