from copy import replace
from dataclasses import FrozenInstanceError
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fman.listing import Listing, reconcile

class LocationInfoTest(TestCase):
	def test_classification_is_immutable_pure_and_location_bound(self):
		from fman.listing import LocationInfo, NATIVE_LOCAL, NETWORK, UNKNOWN
		from fman.impl.location_info import location_info
		known = (123, b'1' * 16)
		for location, scope, expected in (
			('file://C:/native', known, NATIVE_LOCAL), ('file://E:/usb', known, NATIVE_LOCAL),
			('file:////server/share', known, NETWORK), ('network://', (0, bytes(16)), NETWORK),
			('file://Z:/mapped', (0, bytes(16)), UNKNOWN), ('zip://C:/file.zip', known, UNKNOWN),
			('file://C:/fallback', (0, bytes(16)), UNKNOWN), ('process://', (0, bytes(16)), UNKNOWN)):
			with self.subTest(location=location), patch('os.stat', side_effect=AssertionError('No I/O')):
				listing = Listing.create(location, (), scope=scope)
				info = location_info(location, listing)
				self.assertEqual(LocationInfo(location, expected), info)
				with self.assertRaises(FrozenInstanceError):
					info.access_hint = UNKNOWN
				self.assertIsNone(location_info(location, None))
				self.assertIsNone(location_info(location + '/other', listing))


class ListingTest(TestCase):
	def test_status_entries_are_complete_displayed_rows_during_pending_scan(self):
		from fman.impl.model.listing import ListingModel
		from fman.impl.status_bar import StatusEntry
		from fman.url import join
		from types import SimpleNamespace
		for location in ('file://C:/fixture', 'zip://archive', 'process://'):
			listing = Listing.create(location, ('folder', 'selected', 'other'),
				is_dir=(True, False, False))
			self.assertEqual((None, None, None), listing.sizes)
			self.assertEqual((None, None, None), listing.mtimes_ns)
			selected_url = join(location, 'selected')
			for visible in ((), (2, 1), (0, 1, 2)):
				with self.subTest(location=location, visible=visible):
					model = SimpleNamespace(_location=location, _displayed=listing,
						_visible=visible, _scanning=True,
						_listing=Listing.create(location, ('pending',)))
					entries = ListingModel.get_status_entries(model, {selected_url})
					self.assertEqual(len(visible), len(entries))
					self.assertEqual(tuple(StatusEntry(join(location, listing.names[index]),
						listing.is_dir[index], True, index == 1) for index in visible), tuple(entries))

	def test_provider_columns_are_detached_and_missing_metadata_is_explicit(self):
		labels, pids = ['Example'], [123]
		listing = Listing.create('process://', ['123'], labels=labels, extra=[('pid', pids)])
		labels[0], pids[0] = 'Changed', 456
		self.assertEqual(('Example',), listing.display_names)
		self.assertEqual((123,), listing.column('pid'))
		self.assertEqual((None,), listing.sizes)
		self.assertEqual((None,), listing.mtimes_ns)
		with self.assertRaises(ValueError):
			Listing.create('process://', ['123'], extra=[('pid', [object()])])
		with self.assertRaises(ValueError):
			Listing.create('process://', ['123'], labels=[])

	def listing(self, names=('first', 'second'), ids=(1, 2), created=None):
		count = len(names)
		return Listing('file://C:/fixture', names, (False,) * count, (1,) * count,
			(10,) * count, (0,) * count, created or (5,) * count,
			b''.join(identity.to_bytes(16, 'little') for identity in ids),
			(123, (100).to_bytes(16, 'little')))

	def test_storage_is_immutable_and_detached(self):
		names = ['first', 'second']
		listing = self.listing(names)
		names[0] = 'changed'
		self.assertEqual(('first', 'second'), listing.names)
		with self.assertRaises(FrozenInstanceError):
			listing.names = ()
		with self.assertRaises(TypeError):
			listing.names[0] = 'changed'

	def test_rejects_malformed_columns(self):
		listing = self.listing()
		for changes in ({'names': ('same', 'same')}, {'sizes': ()},
			{'sizes': (-1, 1)}, {'is_dir': (0, 1)}, {'identities': b''},
			{'scope': (1, b'')}, {'names': ('../escape', 'ok')},
			{'mtimes_ns': ('invalid', 1)}, {'attributes': ([], 1)}):
			with self.subTest(changes=changes), self.assertRaises(ValueError):
				replace(listing, **changes)

	def test_value_rules_raise_the_column_messages(self):
		long_text = 'x' * 32768
		for bad, message in (
			(dict(sizes=(2**63,)), 'Invalid numeric listing column: sizes'),
			(dict(attributes=(2**32,)), 'Invalid numeric listing column: attributes'),
			(dict(attributes=(-1,)), 'Invalid numeric listing column: attributes'),
			(dict(created_ns=(None,)), 'Invalid numeric listing column: created_ns'),
			(dict(names=('\ud83d\ude00',)), 'Invalid directory entry name'),
			(dict(names=(long_text,)), 'Invalid directory entry name'),
			(dict(labels=('\ud83d\ude00',)), 'Invalid display labels'),
			(dict(labels=(long_text,)), 'Invalid display labels'),
			(dict(labels=('a\x00',)), 'Invalid display labels'),
			(dict(extra=(('x', (long_text,)),)), 'Invalid provider column'),
			(dict(extra=(('x', (float('nan'),)),)), 'Invalid provider column'),
			(dict(extra=(('x', (b'bytes',)),)), 'Invalid provider column'),
			(dict(names=('a', 'b'), extra=(('x', (1, 1.5)),)), 'Invalid provider column'),
			(dict(names=('a', 'b'), extra=(('x', (1, True)),)), 'Invalid provider column'),
			(dict(names=('a', 'b'), extra=(('x', ('text', 1)),)), 'Invalid provider column'),
			(dict(extra=(('x', (2**63,)),)), 'Invalid provider column')):
			with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, '^%s$' % message):
				Listing.create('process://', bad.pop('names', ('a',)), **bad)

	def test_values_read_back_and_dates_outside_64_bits_read_as_unknown(self):
		names = ('plain', 'caf\xe9', '\U0001f600 emoji', 'lone\udc80', 'x' * 32767)
		listing = Listing.create('process://', names, is_dir=(True, False, False, False, False),
			sizes=(0, 2**63 - 1, None, 5, 6), mtimes_ns=(-2**63 + 1, 2**63 - 1, 2**63, -2**63, None),
			attributes=(0, 2**32 - 1, 2, 3, 4), created_ns=(-1, 2**70, -2**70, 7, 8),
			labels=('', 'B', '\U0001f600', 'x\udc80y', '\ud800'),
			extra=(('int', (1, None, -2**63, 2**63 - 1, 0)), ('float', (0.5, -0.0, None, 1e308, -1.0)),
				('bool', (True, False, None, True, False)), ('text', ('t', None, '\U0001f600', '', 'x' * 32767)),
				('none', (None,) * 5)))
		self.assertEqual(names, listing.names)
		self.assertEqual((0, 2**63 - 1, None, 5, 6), listing.sizes)
		self.assertEqual((-2**63 + 1, 2**63 - 1, None, None, None), listing.mtimes_ns)
		self.assertEqual((-1, 0, 0, 7, 8), listing.created_ns)
		self.assertEqual(('', 'B', '\U0001f600', 'x\udc80y', '\ud800'), listing.labels)
		self.assertEqual((('int', (1, None, -2**63, 2**63 - 1, 0)), ('float', (0.5, -0.0, None, 1e308, -1.0)),
			('bool', (True, False, None, True, False)), ('text', ('t', None, '\U0001f600', '', 'x' * 32767)),
			('none', (None,) * 5)), listing.extra)
		self.assertEqual([[type(value) for value in values] for key, values in listing.extra],
			[[int, type(None), int, int, int], [float, float, type(None), float, float],
				[bool, bool, type(None), bool, bool], [str, type(None), str, str, str], [type(None)] * 5])
		for index, name in enumerate(names):
			self.assertEqual(name, listing.name_at(index))
			self.assertEqual(listing.labels[index], listing.display_name_at(index))
			self.assertEqual(index, listing.index_of(name))
		self.assertEqual(-1, listing.index_of('\ud83d\ude00 emoji'))
		self.assertEqual(-0.0, listing.column_at('float', 1))
		with self.assertRaises(IndexError):
			listing.name_at(5)
		with self.assertRaises(KeyError):
			listing.column_at('missing', 0)

	def test_single_reads_and_sorts_build_no_column(self):
		from core import Modified, Name, Size
		from fman.impl.model.listing import project
		listing = Listing.create('file://C:/fixture', ('b', 'a'), sizes=(1, None), extra=(('pid', (2, 1)),))
		with patch('fman.listing._items.column', side_effect=AssertionError('A whole column was built')):
			for column in (Name(), Size(), Modified()):
				project(listing, None, column, 0, False, (), lambda: None)
				column.text(listing, 0)
			self.assertEqual((2, 'b', 'b', False, 1, None, 0), (listing.column_at('pid', 0), listing.name_at(0),
				listing.display_name_at(0), listing.is_dir_at(0), listing.size_at(0), listing.mtime_ns_at(0),
				listing.attributes_at(0)))
		self.assertIs(listing.names, listing.names)

	def test_column_builds_only_the_requested_provider_column(self):
		from fman.impl.native import _items
		listing = Listing.create('process://', ('a', 'b'), extra=(('pid', (2, 1)), ('path', ('x', 'y'))))
		with patch('fman.listing._items.column', wraps=_items.column) as built:
			with self.assertRaises(KeyError):
				listing.column('missing')
			self.assertEqual(0, built.call_count)
			self.assertEqual((2, 1), listing.column('pid'))
			self.assertIs(listing.column('pid'), listing.column('pid'))
			self.assertEqual(1, built.call_count)
			self.assertEqual((('pid', (2, 1)), ('path', ('x', 'y'))), listing.extra)
			self.assertEqual(2, built.call_count)

	def test_plug_in_field_and_overlay_attributes_keep_their_own_sort(self):
		from fman.fs import Column
		from fman.impl.model.listing import sort_order
		listing = Listing.create('test://', ('a', 'b'), sizes=(1, 2), extra=(('pid', (1, 2)),))
		for field in ('size', 'my_plugin_metric', ('extra', 'pid')):
			column = type('Metric', (Column,), dict(field=field, overlay=lambda self, listing: {},
				keys=lambda self, listing, ascending: (1, 0)))()
			with self.subTest(field=field):
				self.assertEqual([1, 0], list(sort_order(listing, column, True)))

	def test_view_is_immutable_weakly_referable_and_replaceable(self):
		import weakref
		listing = self.listing()
		for name in ('names', 'location', 'anything'):
			with self.assertRaises(FrozenInstanceError):
				setattr(listing, name, None)
			with self.assertRaises(FrozenInstanceError):
				delattr(listing, name)
		self.assertIs(listing, weakref.ref(listing)())
		changed = replace(listing, sizes=(3, 4))
		self.assertEqual((3, 4), changed.sizes)
		self.assertEqual(listing.names, changed.names)
		self.assertNotEqual(listing, changed)
		self.assertEqual(listing, replace(listing))
		self.assertEqual(hash(listing), hash(replace(listing)))
		self.assertNotEqual(listing, replace(listing, location='file://C:/other'))
		self.assertNotEqual(listing, object())
		with self.assertRaises(TypeError):
			replace(listing, unknown=1)
		empty = Listing.create('file://C:/fixture', ())
		self.assertEqual(0, len(empty))
		self.assertTrue(empty)

	def test_extra_named_size_and_built_in_sizes_sort_separately(self):
		listing = Listing.create('test://', ('a', 'b', 'c'), sizes=(3, 1, 2), extra=(('size', (None, 5, 4)),))
		self.assertEqual([1, 2, 0], list(listing._sort('size', True)))
		self.assertEqual([2, 1, 0], list(listing._sort(('extra', 'size'), True)))
		self.assertEqual([1, 2, 0], list(listing._sort(('extra', 'size'), False)))
		with self.assertRaises(KeyError):
			listing._sort(('extra', 'pid'), True)

	def test_extras_sort_by_type_with_unknown_values_last(self):
		names = ('a', 'b', 'c', 'd')
		listing = Listing.create('test://', names, extra=(('int', (3, None, -1, 3)), ('float', (0.0, -0.0, -1.5, None)),
			('bool', (True, False, None, False)), ('text', ('x10', None, 'X9', 'y')), ('none', (None,) * 4)))
		for key, ascending, expected in (('int', True, 'cadb'), ('int', False, 'adcb'), ('float', True, 'cabd'),
			('float', False, 'abcd'), ('bool', True, 'bdac'), ('bool', False, 'abdc'), ('text', True, 'cadb'),
			('text', False, 'dacb'), ('none', False, 'abcd')):
			with self.subTest(key=key, ascending=ascending):
				self.assertEqual(expected, ''.join(names[index] for index in listing._sort(('extra', key), ascending)))
		# Text extras may hold NUL: it sorts after the end of a shorter text.
		nul = Listing.create('test://', ('a', 'b'), extra=(('text', ('x\x00', 'x')),))
		self.assertEqual(([1, 0], [0, 1]), (list(nul._sort(('extra', 'text'), True)), list(nul._sort(('extra', 'text'), False))))

	def test_exact_rename_and_hardlink_identity(self):
		self.assertEqual({0: 1, 1: 0}, reconcile(self.listing(),
			self.listing(('second', 'renamed'), (2, 1))))
		self.assertEqual({0: 0}, reconcile(self.listing(ids=(1, 1)),
			self.listing(('first', 'renamed'), (1, 1))))
		self.assertEqual({}, reconcile(self.listing(ids=(1, 1)),
			self.listing(('renamed',), (1,))))

	def test_replacements_reused_ids_and_unknown_ids_do_not_match(self):
		self.assertEqual({}, reconcile(self.listing(), self.listing(ids=(3, 4))))
		self.assertEqual({}, reconcile(self.listing(), self.listing(created=(6, 6))))
		self.assertEqual({}, reconcile(self.listing(ids=(0, 0)), self.listing(ids=(0, 0))))

	def test_unknown_creation_times_never_carry_state(self):
		# Outside 64-bit nanoseconds, or the marker -2**63 itself: read back as 0 but unverifiable,
		# under the same name or renamed. A known 0 still verifies.
		for old, new in ((2**64, 2**65), (-2**63, -2**63)):
			for names in (('first', 'second'), ('replacement', 'second')):
				with self.subTest(created=(old, new), names=names):
					current = self.listing(names, created=(new, 5))
					self.assertEqual((0, 5), current.created_ns)
					self.assertEqual({1: 1}, reconcile(self.listing(created=(old, 5)), current))
		self.assertEqual({0: 1, 1: 0}, reconcile(self.listing(created=(0, 0)),
			self.listing(('second', 'renamed'), (2, 1), created=(0, 0))))

	def test_changed_reconciliation_distinguishes_zero_and_sparse_ids(self):
		for byte_index in range(16):
			identity = 1 << (8 * byte_index)
			previous = self.listing(('unknown', 'known'), (0, identity))
			for current, expected in (
				(self.listing(('known', 'unknown'), (identity, 0)), {1: 0}),
				(self.listing(('renamed', 'unknown'), (identity, 0)), {1: 0}),
				(replace(previous, created_ns=(5, 6)), {}),
			):
				with self.subTest(byte_index=byte_index, names=current.names, created=current.created_ns):
					self.assertEqual(expected, reconcile(previous, current))

	def test_unchanged_reconciliation_keeps_only_known_ids_including_hardlinks(self):
		previous = self.listing(('first', 'alias', 'unknown'), (1, 1, 0))
		current = replace(previous, sizes=(3, 4, 5), mtimes_ns=(6, 7, 8))
		with patch.object(Listing, 'identity', side_effect=AssertionError('No per-entry identity tuples')):
			self.assertEqual({0: 0, 1: 1}, reconcile(previous, current))

	def test_unchanged_known_ids_use_sentinel_including_cross_boundary_zeros(self):
		previous = self.listing(('first', 'second', 'alias'), (1, 1 << 120, 1))
		current = replace(previous, sizes=(3, 4, 5), mtimes_ns=(6, 7, 8))
		with patch.object(Listing, 'identity', side_effect=AssertionError('No per-entry identity tuples')):
			self.assertIsNone(reconcile(previous, current))
		empty = Listing.create('file://C:/fixture', ())
		self.assertIsNone(reconcile(empty, replace(empty)))

	def test_aligned_zero_ids_never_use_sentinel(self):
		identities = (1, 1 << 120, 256, 1, 1 << 120)
		names = tuple('entry%d' % index for index in range(len(identities)))
		for unknown in range(len(identities)):
			with self.subTest(unknown=unknown):
				previous = self.listing(names, tuple(0 if index == unknown else identity
					for index, identity in enumerate(identities)))
				self.assertEqual({index: index for index in range(len(names)) if index != unknown},
					reconcile(previous, replace(previous)))

	def test_other_directory_or_volume_does_not_inherit_state(self):
		listing = self.listing()
		for changes in ({'location': 'file://C:/other'},
			{'scope': (124, listing.scope[1])}, {'scope': (123, bytes(16))}):
			self.assertEqual({}, reconcile(listing, replace(listing, **changes)))

	def test_untouched_names_without_identities_pair_by_their_values(self):
		from core import Name
		from fman.impl.journal import ALL
		from fman.impl.model.listing import _keeps_rows, project
		def listing(names, sizes):
			return Listing.create('file://C:/share', names, sizes=sizes, mtimes_ns=(7,) * len(names))
		previous = listing(('a', 'B.txt', 'c'), (1, 2, 3))
		current = listing(('new', 'c', 'B.txt', 'a'), (9, 3, 2, 1))
		self.assertEqual({}, reconcile(previous, current))
		self.assertEqual({0: 3, 1: 2, 2: 1}, reconcile(previous, current, touched=()))
		# A touched name, in any case, or another size: no pair.
		resized = listing(('new', 'c', 'B.txt', 'a'), (9, 4, 2, 1))
		self.assertEqual({0: 3}, reconcile(previous, resized, touched=('b.TXT',)))
		check = lambda: None
		self.assertEqual({0: 3, 2: 1}, project(current, previous, Name(), 0, True, (), check,
			touched=lambda: frozenset({'B.TXT'})).remap)
		# An equal rescan keeps its rows unless a touched entry without an identity would lose its mark.
		self.assertTrue(_keeps_rows(previous, replace(previous), frozenset(), check))
		self.assertTrue(_keeps_rows(previous, replace(previous), frozenset({'other'}), check))
		self.assertFalse(_keeps_rows(previous, replace(previous), frozenset({'A'}), check))
		self.assertFalse(_keeps_rows(previous, replace(previous), ALL, check))
		identified = self.listing()
		self.assertTrue(_keeps_rows(identified, replace(identified), ALL, check))
		# The same listing object keeps every row, unless the marks must be rechecked.
		touched = lambda: frozenset({'A'})
		self.assertIsNone(project(previous, previous, Name(), 0, True, (), check, touched=touched).remap)
		self.assertEqual({1: 1, 2: 2}, project(previous, previous, Name(), 0, True, (), check, touched=touched,
			recheck=True).remap)

	def test_reconciliation_can_cancel_exact_and_ambiguous_work(self):
		from fman.impl.model.listing import Canceled
		from unittest.mock import Mock
		previous = self.listing()
		for current, checkpoints in ((previous, 1), (self.listing(('renamed', 'other')), 2)):
			check = Mock(side_effect=[None] * (checkpoints - 1) + [Canceled()])
			with self.assertRaises(Canceled):
				reconcile(previous, current, check)
			self.assertEqual(checkpoints, check.call_count)

	def test_index_uses_provider_labels_but_keeps_entry_keys(self):
		from search_file_fuzzy.indexer import index_listing
		listing = Listing.create('process://', ['internal~123~99'], labels=['Example.exe'])
		entry = index_listing(listing).entries[0]
		self.assertEqual('process://internal~123~99', entry.url)
		self.assertEqual('Example.exe', entry.name)


class NativeListingTest(TestCase):
	def test_the_host_requires_the_module(self):
		from fman.impl import native
		self.assertIsNotNone(native._items)
		with patch.object(native.Path, 'is_file', return_value=False):
			with self.assertRaisesRegex(ImportError, 'not found.*git lfs pull'):
				native._load()

	def test_loader_candidates_and_lfs_pointer(self):
		from fman.impl import native
		with patch.object(native.sys, 'frozen', True, create=True), \
			patch.object(native.sys, '_MEIPASS', 'C:\\_internal', create=True):
			self.assertEqual([Path('C:\\_internal\\_items.pyd')], native._candidates())
		with TemporaryDirectory() as temporary:
			pointer = Path(temporary) / '_items.pyd'
			pointer.write_bytes(b'version https://git-lfs.github.com/spec/v1\noid sha256:0\nsize 1\n')
			with patch.object(native, '_candidates', return_value=[pointer]):
				with self.assertRaisesRegex(ImportError, 'Git LFS pointer.*git lfs pull'):
					native._load()

	def test_public_constructors_validate_and_have_no_trusted_path(self):
		self.assertFalse(hasattr(Listing, 'trusted'))
		self.assertFalse(hasattr(Listing, '_trusted'))
		for bad in (
			dict(names=('a/b',)), dict(names=('',)), dict(names=('.',)), dict(names=('a', 'a')),
			dict(names=('a',), is_dir=(1,)), dict(names=('a',), sizes=(-1,)), dict(names=('a',), sizes=('1',))):
			with self.subTest(bad):
				with self.assertRaises(ValueError):
					Listing.create('file://C:/fixture', **bad)
		columns = (('a', 'b'), (False, True), (1, 0), (2, 3), (32, 16), (4, 5), bytes(32), (1, bytes(16)))
		self.assertEqual(Listing('file://C:/fixture', *columns), Listing('file://C:/fixture', *columns))

	def test_modified_sorts_by_instant_with_unknown_values_last(self):
		from core import Modified
		from fman.impl.model.listing import sort_order
		values = tuple(value for value in (None, -1, 0, 1, 10**30, 1700000000000000000, None)
			for repeat in range(4))
		listing = Listing.create('file://C:/fixture', ['entry%d' % index for index in range(len(values))], mtimes_ns=values)
		# 10**30 is beyond 64-bit nanoseconds: unknown, like None.
		known = [index for index, value in enumerate(values) if value is not None and value < 2**63]
		unknown = [index for index in range(len(values)) if index not in known]
		for ascending in (True, False):
			# sorted() is stable in both directions: equal times keep Name order, as the pane does.
			expected = sorted(known, key=values.__getitem__, reverse=not ascending)
			self.assertEqual(expected + unknown, list(sort_order(listing, Modified(), ascending)))

	def test_unreadable_link_targets_keep_own_metadata_in_the_fallback_scanner(self):
		# The native scanner's case is core.tests.fs.test_items (dangling junction).
		from core.fs.local import LocalFileSystem
		from stat import S_IFDIR, FILE_ATTRIBUTE_DIRECTORY, FILE_ATTRIBUTE_REPARSE_POINT
		from unittest.mock import Mock
		attributes = FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT
		for error in (PermissionError('denied'), OSError('network unavailable'), FileNotFoundError('missing')):
			with self.subTest(error=type(error).__name__):
				entry = Mock(path='C:\\fixture\\link')
				entry.name = 'link'
				entry.stat.return_value = Mock(st_mode=S_IFDIR, st_size=12, st_mtime_ns=34,
					st_file_attributes=attributes, st_reparse_tag=0xa0000003, st_birthtime_ns=56)
				with patch('core.fs.local.os.scandir') as scandir, \
					patch('core.fs.local.os.stat', side_effect=error):
					scandir.return_value.__enter__.return_value = [entry]
					listing = LocalFileSystem()._scan_entries('C:/fixture', 'C:\\fixture', Mock())
					self.assertEqual(('link',), listing.names)
					self.assertEqual((True,), listing.is_dir)
					self.assertEqual((12,), listing.sizes)
					self.assertEqual((34,), listing.mtimes_ns)
					self.assertEqual((attributes,), listing.attributes)
					self.assertEqual((56,), listing.created_ns)

	def test_local_provider_uses_same_snapshot_when_native_scan_is_unavailable(self):
		from core.fs.local import LocalFileSystem
		from fman.url import as_url
		from unittest.mock import Mock, patch
		with TemporaryDirectory() as temporary:
			folder = Path(temporary).resolve()
			(folder / 'entry.txt').write_bytes(b'payload')
			(folder / 'directory').mkdir()
			with patch('core.fs.local.windows.listing.scan', return_value=None):
				listing = LocalFileSystem().scan(as_url(folder)[7:], Mock())
			self.assertEqual({'entry.txt', 'directory'}, set(listing.names))
			self.assertEqual(7, listing.sizes[listing.names.index('entry.txt')])
			self.assertTrue(listing.is_dir[listing.names.index('directory')])

	def test_fallback_scan_is_a_validated_listing(self):
		from core.fs.local import LocalFileSystem
		from fman.url import as_url
		from unittest.mock import Mock, patch
		with TemporaryDirectory() as temporary:
			folder = Path(temporary).resolve()
			(folder / 'entry.txt').write_bytes(b'payload')
			(folder / '.hidden').write_bytes(b'')
			(folder / 'directory').mkdir()
			location = as_url(folder)
			with patch('core.fs.local.windows.listing.scan', return_value=None):
				listing = LocalFileSystem().scan(location[7:], Mock())
			self.assertEqual(listing, replace(listing))
			for name in ('names', 'is_dir', 'sizes', 'mtimes_ns', 'attributes', 'created_ns'):
				self.assertIs(tuple, type(getattr(listing, name)), name)
			entry = Mock(path=str(folder / 'same'))
			entry.name = 'same'
			entry.is_symlink.return_value = False
			entry.stat.return_value = Mock(st_mode=0o100666, st_size=1, st_mtime_ns=2,
				st_file_attributes=32, st_reparse_tag=0)
			with patch('core.fs.local.os.scandir') as scandir:
				scandir.return_value.__enter__.return_value = [entry, entry]
				with self.assertRaisesRegex(ValueError, 'Duplicate'):
					LocalFileSystem()._scan_entries(location[7:], str(folder), Mock())

	def test_process_and_archive_scans_capture_provider_data(self):
		from core.fs.zip import ZipFileSystem
		from process_pane import Processes, Pid
		from process_pane.processes import ProcessRecord
		from unittest.mock import Mock, patch
		from zipfile import ZipFile
		provider = Mock(snapshot=Mock(return_value=[ProcessRecord(123, 'Example.exe', 99)]))
		with patch('process_pane.get_provider', return_value=provider):
			listing = Processes().scan('', Mock())
		self.assertEqual(('Example.exe',), listing.display_names)
		self.assertEqual('123', Pid().text(listing, 0))
		self.assertEqual((123,), listing.column('pid'))
		self.assertEqual((123).to_bytes(16, 'little'), listing.identity(0)[0])
		with TemporaryDirectory() as temporary:
			archive = Path(temporary) / 'test.zip'
			with ZipFile(archive, 'w') as output:
				output.writestr('implicit/file.txt', b'abc')
				output.writestr('file.txt', b'payload')
			filesystem = ZipFileSystem(suffixes={'.zip'})
			listing = filesystem.scan(archive.as_posix(), Mock())
			self.assertEqual({'implicit', 'file.txt'}, set(listing.names))
			self.assertEqual(7, listing.sizes[listing.names.index('file.txt')])
			self.assertTrue(listing.is_dir[listing.names.index('implicit')])
			inside = filesystem.scan(archive.as_posix() + '/implicit', Mock())
			self.assertEqual(('file.txt',), inside.names)
			self.assertEqual((3,), inside.sizes)

	def test_provider_labels_and_unknown_metadata_render_without_io(self):
		from core import Name, Size, Modified
		from core.fs.local.windows.drives import DrivesFileSystem, DriveName
		from fman.impl.model.listing import sort_order
		from fman.impl.plugins.builtin import NullFileSystem, NullColumn
		from unittest.mock import Mock, patch
		listing = Listing.create('process://', ['entry'], labels=['Example'])
		for column, expected in ((Name(), 'Example'), (Size(), ''), (Modified(), '')):
			self.assertEqual(expected, column.text(listing, 0))
			self.assertEqual([0], list(sort_order(listing, column, True)))
		with patch.object(DrivesFileSystem, '_get_drives', return_value=['C:']), \
			patch.object(DrivesFileSystem, '_get_volume_name', return_value='System'):
			listing = DrivesFileSystem().scan('', Mock())
		self.assertEqual(('C: System', 'Network...'), listing.display_names)
		self.assertEqual('C: System', DriveName().text(listing, 0))
		empty = NullFileSystem().scan('', Mock())
		self.assertEqual((), empty.names)
		self.assertEqual((), NullColumn().keys(empty, True))

	def test_native_long_unicode_path_and_entry_attributes(self):
		from core.fs.local.windows.listing import scan
		from fman.url import as_url
		from win32file import SetFileAttributes
		with TemporaryDirectory() as temporary:
			folder = Path(temporary).resolve().joinpath(*(['long-directory-' * 6] * 3))
			folder.mkdir(parents=True)
			for name, attributes in (('hidden.txt', 2), ('system.txt', 4), ('.dot', 32), ('name\u0131\U0001f600.txt', 32)):
				path = folder / name
				path.write_bytes(b'payload')
				SetFileAttributes('\\\\?\\' + str(path), attributes)
			listing = scan(as_url(folder), str(folder), lambda: None)
			self.assertIsNotNone(listing)
			self.assertEqual(set(os.listdir(folder)), set(listing.names))
			for index, name in enumerate(listing.names):
				self.assertEqual(os.stat(folder / name).st_file_attributes, listing.attributes[index])

	def test_native_icon_pixels(self):
		from fman.impl.model.listing_icons import extract_icon
		pixels = extract_icon('example.txt', 32, True)
		self.assertIsNotNone(pixels)
		self.assertEqual(32 * 32 * 4, len(pixels))
		self.assertTrue(any(pixels))

	def test_name_sort_preserves_padding_and_unicode_digit_semantics(self):
		from core import Name
		from fman.impl.model.listing import sort_order
		names = ('file999999', 'file1000000', 'file02', 'file2', '002a09b',
			'no-digits', 'FILE0000000', 'v\u0662\u0663', 'v\uff12', '9' * 80)
		labels = tuple(reversed(names))
		listing = Listing.create('file://C:/fixture', names, labels=labels)
		for ascending in (True, False):
			shown = [labels[index] for index in sort_order(listing, Name(), ascending)]
			for first, second in (('file999999', 'file1000000'), ('v\uff12', 'v\u0662\u0663')):
				self.assertEqual(ascending, shown.index(first) < shown.index(second))

	def test_name_sort_matches_python_reference(self):
		from core import Name
		from fman.impl.model.listing import sort_order
		from fman.impl.util.natural import natural_key
		names = ('File2.txt', 'a' + '9' * 80, '000', 'Straße_café_CAFÉ_12', 'İstanbul 5',
			'K 7', 'lone\udc80 3', '\U0001F600 42', '\U0001D7CE\U0001D7D7', '\u0660\u0661\u0662 3')
		is_dir = tuple(index % 3 == 0 for index in range(len(names)))
		listing = Listing.create('file://C:/fixture', names, is_dir=is_dir)
		for ascending in (True, False):
			keys = tuple(('1' if d ^ ascending else '0') + natural_key(name) for name, d in zip(names, is_dir))
			expected = sorted(range(len(names)), key=keys.__getitem__, reverse=not ascending)
			self.assertEqual(expected, list(sort_order(listing, Name(), ascending)))

	def test_core_column_goldens_both_sort_directions(self):
		from core import LocalFileSystem, Name, Size, Modified
		from fman.impl.model.listing import sort_order
		from fman.url import as_url, splitscheme
		from PyQt5.QtCore import QDateTime, QLocale
		provider = LocalFileSystem()
		with TemporaryDirectory() as temporary:
			folder = Path(temporary).resolve()
			for name in ('file999999', 'file1000000', 'file02', 'file2', 'Zeta', 'alpha'):
				(folder / name).write_bytes(b'payload' * len(name))
			for name in ('directory02', 'Directory1'):
				(folder / name).mkdir()
			for entry in folder.iterdir():
				os.utime(entry, (1473339042, 1473339042))
			location = as_url(folder)
			listing = provider.scan(splitscheme(location)[1], lambda: None)
			date_text = QDateTime.fromMSecsSinceEpoch(1473339042000).toString(
				QLocale().dateTimeFormat(QLocale.ShortFormat).replace('yyyy', 'yy'))
			by_name = ['Directory1', 'directory02', 'alpha', 'file02', 'file2', 'file999999', 'file1000000', 'Zeta']
			# 'file02' and 'file2' have equal natural keys: they keep their enumeration order in both directions.
			enumerated = [name for name in listing.names if name in ('file02', 'file2')]
			by_name[3:5] = enumerated
			expected = {
				(Name, True): by_name,
				(Name, False): ['directory02', 'Directory1', 'Zeta', 'file1000000', 'file999999'] + enumerated + ['alpha'],
				# Folders have no size of their own: Name order; files by size (7 bytes per character).
				(Size, True): by_name[:2] + ['Zeta', 'alpha', 'file2', 'file02', 'file999999', 'file1000000'],
				(Size, False): by_name[:2] + ['file1000000', 'file999999', 'file02', 'alpha', 'file2', 'Zeta'],
				# Equal times: Name order in both directions.
				(Modified, True): by_name,
				(Modified, False): by_name,
			}
			for column in (Name(), Size(), Modified()):
				for ascending in (True, False):
					with self.subTest(column=type(column).__name__, ascending=ascending):
						self.assertEqual(expected[type(column), ascending],
							[listing.names[index] for index in sort_order(listing, column, ascending)])
				for index, name in enumerate(listing.names):
					is_dir = name in ('directory02', 'Directory1')
					if isinstance(column, Name):
						text = name
					elif isinstance(column, Size):
						text = '' if is_dir else '%d B' % (7 * len(name))
					else:
						text = date_text
					self.assertEqual(text, column.text(listing, index))

	def test_record_bounds_and_128_bit_identity(self):
		from core.fs.local.windows.listing import _RECORD, records
		name = 'example'.encode('utf-16-le')
		identity = (1 << 90).to_bytes(16, 'little')
		data = _RECORD.pack(0, 0, 0, 0, 0, 0, 4, 4, 32, len(name), 0, 0, identity) + name
		result = list(records(data))
		self.assertEqual('example', result[0][0])
		self.assertEqual(identity, result[0][5])
		for invalid in (data[:10], data[:-1], b'\x01\x00\x00\x00' + data[4:]):
			with self.assertRaises(ValueError):
				list(records(invalid))

	def test_native_ntfs_and_refs_parity(self):
		from core.fs.local.windows.listing import scan
		from fman.url import as_url
		roots = [None] + [drive + ':/' for drive in ('E', 'F') if Path(drive + ':/').is_dir()]
		for root in roots:
			with self.subTest(root=root), TemporaryDirectory(dir=root) as temporary:
				folder = Path(temporary).resolve()
				(folder / 'file10.txt').write_bytes(b'payload')
				(folder / 'folder').mkdir()
				os.link(folder / 'file10.txt', folder / 'hardlink.txt')
				listing = scan(as_url(folder), str(folder), lambda: None)
				self.assertIsNotNone(listing)
				self.assertEqual(set(os.listdir(folder)), set(listing.names))
				for index, name in enumerate(listing.names):
					metadata = os.stat(folder / name, follow_symlinks=False)
					self.assertEqual(metadata.st_ino, int.from_bytes(listing.identity(index)[0], 'little'))
					self.assertEqual(metadata.st_mtime_ns, listing.mtimes_ns[index])
					self.assertEqual(metadata.st_file_attributes, listing.attributes[index])
					if not listing.is_dir[index]:
						self.assertEqual(metadata.st_size, listing.sizes[index])
				before = listing
				(folder / 'file10.txt').rename(folder / 'renamed.txt')
				after = scan(as_url(folder), str(folder), lambda: None)
				mapping = reconcile(before, after)
				self.assertNotIn(before.names.index('file10.txt'), mapping)
				self.assertEqual(after.names.index('hardlink.txt'), mapping[before.names.index('hardlink.txt')])


class SnapshotJobsTest(TestCase):
	def test_closed_callback_waits_for_active_work_and_runs_once_outside_lock(self):
		from fman.impl.model.listing import LatestJobs
		from threading import Event
		from unittest.mock import Mock
		entered, release, drained = Event(), Event(), Event()
		def on_closed():
			self.assertTrue(jobs._lock.acquire(blocking=False))
			jobs._lock.release()
			drained.set()
		callback = Mock(side_effect=on_closed)
		jobs = LatestJobs(on_closed=callback)
		def work(check):
			entered.set()
			self.assertTrue(release.wait(5))
		try:
			jobs.submit(work, Mock())
			self.assertTrue(entered.wait(5))
			jobs.cancel()
			jobs.close()
			jobs.close()
			self.assertFalse(drained.is_set())
		finally:
			release.set()
		self.assertTrue(drained.wait(5))
		jobs.close()
		callback.assert_called_once()

	def test_closed_callback_releases_idle_and_failed_start_lanes(self):
		from fman.impl.model.listing import LatestJobs
		from unittest.mock import Mock, patch
		for fails in (False, True):
			callback = Mock()
			jobs = LatestJobs(on_closed=callback)
			if fails:
				with patch('fman.impl.model.listing.Thread', side_effect=RuntimeError('start')):
					with self.assertRaises(RuntimeError):
						jobs.submit(Mock(), Mock())
			jobs.close()
			jobs.close()
			callback.assert_called_once()

	def test_icon_start_failure_can_retry(self):
		from collections import OrderedDict
		from threading import Lock
		from types import SimpleNamespace
		from unittest.mock import Mock, patch
		from fman.impl.model.listing_icons import ListingIcons
		icons = SimpleNamespace(_folder=None, _file=None, _cache={}, _pending=OrderedDict(),
			_inflight=set(), _lock=Lock(), _closed=False, _running=False, key=Mock(return_value='.txt'), _run=Mock(),
			_place=Mock(return_value=('C:\\root\\', False)))
		listing = SimpleNamespace(location='file://C:/root', attributes_at=lambda index: 0, is_dir_at=lambda index: False)
		with patch('fman.impl.model.listing_icons.Thread') as thread:
			thread.return_value.start.side_effect = [RuntimeError('start failed'), None]
			with self.assertRaises(RuntimeError):
				ListingIcons.icon(icons, listing, 0)
			self.assertFalse(icons._running)
			self.assertFalse(icons._pending)
			ListingIcons.icon(icons, listing, 0)
			self.assertEqual(2, thread.return_value.start.call_count)
	def test_status_entries_capture_without_joining_and_join_each_url_once_when_iterated(self):
		from types import SimpleNamespace
		from unittest.mock import patch
		from fman.impl.model.listing import ListingModel
		from fman.url import join
		model = SimpleNamespace(_location='file://C:/root', _visible=(0, 1),
			_displayed=Listing.create('file://C:/root', ('one', 'two'), is_dir=(False, True)))
		with patch('fman.impl.status_bar.join', wraps=join) as joined:
			entries = ListingModel.get_status_entries(model, {'file://C:/root/one'})
			self.assertEqual(0, joined.call_count)
			entries = tuple(entries)
			self.assertEqual(2, joined.call_count)
		self.assertTrue(entries[0].is_selected)
		self.assertFalse(entries[1].is_selected)
	def test_refresh_expected_errors_use_fallback(self):
		from types import SimpleNamespace
		from unittest.mock import Mock, patch
		from fman.impl.model.listing import ListingModel
		model = SimpleNamespace(_shutdown=False, _scan_revision=1, _dirty=False,
			_navigation_request=None, _location='file://C:/root', location_disappeared=Mock())
		with patch('fman.impl.model.listing.sys.excepthook') as report:
			for error in (PermissionError(), FileNotFoundError(), NotADirectoryError()):
				ListingModel._receive(model, 'scan', 1, None, error)
			report.assert_not_called()
			self.assertEqual(3, model.location_disappeared.emit.call_count)
			ListingModel._receive(model, 'scan', 1, None, ValueError('unexpected'))
			report.assert_called_once()
	def test_start_failure_releases_capacity_and_retires_outside_lock(self):
		from fman.impl.model.listing import LatestJobs
		from unittest.mock import Mock, patch
		from threading import Event
		for capacity in (1, 2):
			for construction in (False, True):
				with self.subTest(capacity=capacity, construction=construction):
					jobs = LatestJobs(capacity)
					error = RuntimeError('start failed')
					def retired():
						self.assertTrue(jobs._lock.acquire(blocking=False))
						jobs._lock.release()
					callback = Mock(side_effect=retired)
					with patch('fman.impl.model.listing.Thread') as thread:
						if construction:
							thread.side_effect = error
						else:
							thread.return_value.start.side_effect = error
						with self.assertRaises(RuntimeError) as raised:
							jobs.submit(Mock(), Mock(), callback)
						self.assertIs(error, raised.exception)
					callback.assert_called_once()
					self.assertEqual(set(), jobs._active)
					finished = Event()
					jobs.submit(lambda check: 1, lambda *args: finished.set())
					self.assertTrue(finished.wait(5))
					jobs.close()
	def test_queued_start_failure_delivers_once_outside_lock(self):
		from fman.impl.model.listing import LatestJobs
		from unittest.mock import Mock, patch
		for construction in (False, True):
			with self.subTest(construction=construction):
				jobs = LatestJobs()
				error = RuntimeError('queued start failed')
				def delivered(*args):
					self.assertTrue(jobs._lock.acquire(blocking=False))
					jobs._lock.release()
				deliver = Mock(side_effect=delivered)
				canceled, work = Mock(), Mock()
				with patch('fman.impl.model.listing.Thread') as thread:
					jobs.submit(Mock(), Mock())
					active_args = thread.call_args.kwargs['args']
					jobs.submit(work, deliver, canceled)
					if construction:
						thread.side_effect = error
					else:
						thread.return_value.start.side_effect = error
					jobs._run(*active_args)
				work.assert_not_called()
				canceled.assert_not_called()
				deliver.assert_called_once_with(None, error)
				self.assertEqual(set(), jobs._active)
				self.assertIsNone(jobs._pending)
				jobs.close()
	def test_batch_hidden_filter_matches_scalar_and_composes_with_plugin_filters(self):
		from core import Name
		from core.commands import _hidden_file_filter
		from fman.impl.model.listing import project
		from unittest.mock import Mock
		listing = Listing.create('file:///', ['Volumes', 'visible', 'hidden'], attributes=[2, 0, 2])
		predicate = _hidden_file_filter.snapshot_filter()
		order = (2, 1, 0)
		self.assertEqual((1,), tuple(predicate.filter_indices(listing, order, Mock())))
		self.assertEqual((1,), tuple(index for index in order if predicate(listing, index)))
		result = project(listing, None, Name(), 0, True,
			(predicate, lambda snapshot, index: snapshot.names[index] != 'visible'), Mock(), order=order)
		self.assertEqual((), result.visible)

	def test_batch_hidden_filter_checks_cancellation_before_the_native_pass(self):
		from core.commands import _hidden_file_filter
		from fman.impl.model.listing import Canceled
		from unittest.mock import Mock
		listing = Listing.create('file://C:/fixture', ['entry%d' % index for index in range(600)])
		check = Mock(side_effect=[Canceled()])
		with self.assertRaises(Canceled):
			_hidden_file_filter.snapshot_filter().filter_indices(listing, tuple(range(600)), check)
		self.assertEqual(1, check.call_count)

	def test_sorting_with_the_hidden_filter_then_clearing_it_recovers_every_row(self):
		from core import Name
		from core.commands import _hidden_file_filter
		from fman.impl.model.listing import project
		names = ('c', 'b', 'a', 'd')
		listing = Listing.create('file://C:/fixture', names, attributes=(2, 0, 2, 0))
		hidden = _hidden_file_filter.snapshot_filter()
		filtered = project(listing, None, Name(), 0, False, (hidden,), lambda: None)
		self.assertEqual(['d', 'b'], [names[index] for index in filtered.visible])
		cleared = project(listing, listing, Name(), 0, False, (), lambda: None, order=filtered.order)
		self.assertEqual(['d', 'c', 'b', 'a'], [names[index] for index in cleared.visible])

	def test_projection_cancellation_is_bounded_by_visited_rows(self):
		from core import Name
		from fman.impl.model.listing import Canceled, project
		from unittest.mock import Mock
		listing = Listing.create('file://C:/fixture', ['entry%d' % index for index in range(600)])
		order = tuple(index for index in range(600) if index % 256)
		predicate = Mock(spec=['__call__'], return_value=True)
		check = Mock(side_effect=[None, None, Canceled()])
		with self.assertRaises(Canceled):
			project(listing, None, Name(), 0, True, (predicate,), check, order=order)
		self.assertEqual(256, predicate.call_count)

	def test_unfiltered_projection_reuses_order(self):
		from core import Name
		from fman.impl.model.listing import project
		listing = Listing.create('file://C:/fixture', ['first', 'second'])
		order = (1, 0)
		result = project(listing, None, Name(), 0, True, (), lambda: None, order=order)
		self.assertIs(order, result.visible)
		self.assertEqual({1: 0, 0: 1}, result.rows)

	def test_find_rows_locates_many_urls_in_one_pass(self):
		from core import Name
		from fman.impl.model.listing import ListingModel, Projection, project
		from types import SimpleNamespace
		names = tuple('file%02d' % index for index in range(40))
		listing = Listing.create('file://C:/fixture', names)
		odd = lambda snapshot, index: index % 2 == 1
		projection = project(listing, None, Name(), 0, False, (odd,), lambda: None, wanted=frozenset())
		model = SimpleNamespace(_location='file://C:/fixture', _displayed=listing, _last_projection=projection)
		urls = ['file://C:/fixture/' + name for name in names] + ['file://C:/other/file01', 'file://C:/fixture/missing']
		with patch.object(Projection, 'row_of', side_effect=AssertionError('One search per URL')):
			rows = ListingModel.find_rows(model, urls)
		# Filtered-out entries, other folders and unknown names have no row.
		self.assertEqual({urls[index]: list(projection.visible).index(index) for index in range(1, 40, 2)}, rows)
		self.assertEqual({urls[3]: rows[urls[3]]}, ListingModel.find_rows(model, urls[2:4]))

	def test_unchanged_rescan_drops_the_cached_order_of_an_external_sort(self):
		from types import SimpleNamespace
		from unittest.mock import Mock
		from fman.impl.model.listing import ListingModel
		listing = Listing.create('file://C:/root', ('a',))
		for external in (True, False):
			with self.subTest(external=external):
				cache = (listing, 0, True, (0,))
				model = SimpleNamespace(_shutdown=False, _scan_revision=1, _scanning=True, _dirty=False,
					_listing=listing, _displayed=listing, _projecting=False, _recheck=False, _revision=2, _committed_revision=2,
					_last_projection=object(), _sort_column=0, _order_cache=cache, _successful_scan_revision=0,
					_columns=(SimpleNamespace(keys_depend_on_external_data=external),),
					update=Mock(), _refresh_unchanged=Mock())
				ListingModel._receive(model, 'scan', 1, (listing, None, None), None)
				self.assertEqual(None if external else cache, model._order_cache)
				self.assertEqual((external, not external), (model.update.called, model._refresh_unchanged.called))

	def test_provider_watch_failure_allows_clean_retry(self):
		from fman.fs import FileSystem
		from fman.impl.plugins.mother_fs import MotherFileSystem
		from unittest.mock import Mock
		def provider():
			result = FileSystem()
			result.watch, result.unwatch = Mock(), Mock()
			return result
		first = provider()
		first.watch.side_effect = [PermissionError('watch denied'), None]
		mother = MotherFileSystem()
		mother.add_child('stub://', first)
		with self.assertRaises(PermissionError):
			mother.watch('stub://folder')
		one, two = mother.watch('stub://folder'), mother.watch('stub://folder')
		self.assertEqual(2, first.watch.call_count)
		one.release()
		one.release()
		first.unwatch.assert_not_called()
		# A handle stays with its provider when another one takes the scheme.
		mother.remove_child('stub://')
		second = provider()
		mother.add_child('stub://', second)
		two.release()
		first.unwatch.assert_called_once_with('folder')
		second.unwatch.assert_not_called()

	def test_failed_watch_registration_removes_partial_subscriptions(self):
		from fman.impl.journal import Journal
		from fman.impl.model.file_watcher import FileWatcher
		from unittest.mock import Mock
		filesystem = Mock(journal=Journal())
		filesystem.watch.side_effect = PermissionError('watch denied')
		model = Mock(get_location=Mock(return_value='file://C:/folder'))
		watcher = FileWatcher(filesystem, model)
		with self.assertRaises(PermissionError):
			watcher.start()
		filesystem.journal.publish('added', 'file://C:/folder/a')
		model.reload.assert_not_called()
		watcher.shutdown()
		watcher.shutdown()

	def _watched(self, journal, location='file://C:/folder'):
		from fman.impl.model.file_watcher import FileWatcher
		from unittest.mock import Mock
		model = Mock(get_location=Mock(return_value=location))
		watcher = FileWatcher(Mock(journal=journal), model)
		watcher.start()
		self.addCleanup(watcher.shutdown)
		return model

	def test_deferred_refresh_batches_per_thread_and_flushes_once(self):
		from fman.impl.journal import Journal
		from fman.impl.model.file_watcher import deferred_refresh
		from threading import Thread
		journal = Journal()
		model = self._watched(journal)
		with deferred_refresh():
			with deferred_refresh():
				journal.publish('added', 'file://C:/folder/a')
				journal.publish('removed', 'file://C:/folder/b')
				journal.publish('changed', 'file://C:/folder/c')
				journal.publish('changed', 'file://C:/folder')
				journal.publish('moved', 'file://C:/folder/d', 'file://C:/other/d')
			model.reload.assert_not_called()
			other = Thread(target=journal.publish, args=('added', 'file://C:/folder/e'))
			other.start()
			other.join()
			model.reload.assert_called_once_with()
		self.assertEqual(2, model.reload.call_count)

	def test_live_refresh_scope_and_deleted_models_keep_current_behavior(self):
		from fman.impl.journal import Journal
		from fman.impl.model.file_watcher import deferred_refresh
		journal = Journal()
		model = self._watched(journal)
		with deferred_refresh(False):
			journal.publish('added', 'file://C:/folder/a')
		model.reload.assert_called_once_with()
		# Not in the folder, or a change of an entry below one of its entries.
		journal.publish('added', 'file://C:/elsewhere/a')
		journal.publish('changed', 'file://C:/folder/sub/a')
		model.reload.assert_called_once_with()
		model.reload.side_effect = RuntimeError('deleted')
		with deferred_refresh():
			journal.publish('removed', 'file://C:/folder/a')
		with self.assertNoLogs('fman.impl.journal'):
			journal.publish('removed', 'file://C:/folder/b')
		self.assertEqual(3, model.reload.call_count)

	def test_a_copy_over_a_shown_file_reloads_the_pane(self):
		from core.fs.local import LocalFileSystem
		from fman.impl.plugins.mother_fs import MotherFileSystem
		from fman.url import as_url
		with TemporaryDirectory() as directory:
			root = Path(directory)
			(root / 'shown').mkdir()
			(root / 'shown' / 'a.txt').write_bytes(b'old')
			(root / 'b.txt').write_bytes(b'new, longer')
			mother = MotherFileSystem()
			mother.add_child('file://', LocalFileSystem())
			model = self._watched(mother.journal, as_url(root / 'shown'))
			with patch('fman.fs._get_mother_fs', return_value=mother):
				mother.copy(as_url(root / 'b.txt'), as_url(root / 'shown' / 'a.txt'))
			self.assertEqual(b'new, longer', (root / 'shown' / 'a.txt').read_bytes())
			model.reload.assert_called_once_with()

	def test_reloads_from_any_thread_wait_once_in_the_queue(self):
		from fman.impl.model.listing import ListingModel
		from types import SimpleNamespace
		from unittest.mock import Mock
		model = SimpleNamespace(_reload_posted=False, _invalidate=Mock(), _request_scan=Mock())
		ListingModel.reload(model)
		ListingModel.reload(model)
		model._invalidate.emit.assert_called_once_with()
		ListingModel._on_invalidate(model)
		model._request_scan.assert_called_once_with()
		ListingModel.reload(model)
		self.assertEqual(2, model._invalidate.emit.call_count)

	def test_live_refresh_setting_defaults_on_for_missing_or_invalid_values(self):
		from fman.impl.model.file_watcher import live_refresh_enabled
		for settings, expected in (({}, True), ({'live_refresh_during_file_operations': False}, False),
			({'live_refresh_during_file_operations': True}, True),
			({'live_refresh_during_file_operations': 0}, True), ([], True)):
			with self.subTest(settings=settings), patch('fman.impl.model.file_watcher._load_settings', return_value=settings):
				self.assertEqual(expected, live_refresh_enabled())
		with patch('fman.impl.model.file_watcher._load_settings', side_effect=ValueError('bad JSON')):
			self.assertTrue(live_refresh_enabled())
		with patch('fman.impl.application_context.get_existing_application_context', return_value=None), \
			patch('fman.impl.application_context.get_application_context', side_effect=AssertionError('Created')):
			self.assertTrue(live_refresh_enabled())

	def test_submit_task_requests_final_reload_on_every_exit(self):
		from fman import Task, submit_task
		from fman.impl.journal import Journal
		journal = Journal()
		during = []
		def fail():
			journal.publish('added', 'file://C:/folder/a')
			during.append(model.reload.call_count)
			raise OSError('disk full')
		def cancel():
			journal.publish('added', 'file://C:/folder/a')
			during.append(model.reload.call_count)
			raise Task.Canceled()
		for live, fn, raised in ((False, fail, OSError), (False, cancel, None), (True, cancel, None)):
			with self.subTest(live=live, fn=fn.__name__), patch('fman._get_ui'), \
				patch('fman.impl.model.file_watcher.live_refresh_enabled', return_value=live):
				model = self._watched(journal)
				during.clear()
				task = Task('Copying', fn=fn)
				if raised:
					with self.assertRaises(raised):
						submit_task(task)
				else:
					submit_task(task)
				# Live: during the task; deferred: once, when it ends.
				self.assertEqual([1 if live else 0], during)
				model.reload.assert_called_once_with()

	def test_fuzzy_construction_and_queries_honor_cancellation(self):
		from search_file_fuzzy.matcher import Matcher, SearchEntry
		from fman.impl.model.listing import Canceled
		def canceled():
			raise Canceled()
		entries = [SearchEntry(index, 'candidate', 'candidate') for index in range(1000)]
		with self.assertRaises(Canceled):
			Matcher(entries, check_canceled=canceled)
		for mode in ('fuzzy', 'regular'):
			matcher = Matcher(entries, mode)
			for query in ('candidate', '!absent', ''):
				with self.assertRaises(Canceled):
					matcher.matches(query, check_canceled=canceled)

	def test_pending_and_failed_cancellations_are_acknowledged_once(self):
		from fman.impl.model.listing import LatestJobs
		from threading import Event
		started, release, finished = Event(), Event(), Event()
		retired, delivered = [], []
		jobs = LatestJobs()
		def blocked(check):
			started.set()
			if not release.wait(2):
				raise TimeoutError('release')
			raise PermissionError('late native error')
		def active_retired():
			retired.append('active')
			finished.set()
		try:
			jobs.submit(blocked, lambda *args: delivered.append(args), active_retired)
			self.assertTrue(started.wait(2))
			jobs.submit(lambda check: None, None, lambda: retired.append('replaced'))
			jobs.submit(lambda check: None, None, lambda: retired.append('closed'))
			jobs.close()
			jobs.submit(lambda check: None, None, lambda: retired.append('rejected'))
			release.set()
			self.assertTrue(finished.wait(2))
			self.assertEqual(['replaced', 'closed', 'rejected', 'active'], retired)
			self.assertEqual([], delivered)
		finally:
			release.set()
			jobs.close()

	def test_fuzzy_snapshot_index_scope_metadata_and_limits(self):
		from search_file_fuzzy.indexer import index_listing
		listing = replace(ListingTest().listing(('visible', '.dot'), (1, 2)), attributes=(0, 2))
		result = index_listing(listing, include_hidden=False, collect_metadata=True)
		self.assertEqual(['visible'], [entry.name for entry in result.entries])
		self.assertEqual(1, result.entries[0].size_bytes)
		self.assertEqual(10, result.entries[0].modified_ns)
		self.assertFalse(result.truncated)
		self.assertEqual(2, len(index_listing(listing, include_hidden=True).entries))
		limited = index_listing(listing, max_entries=1)
		self.assertTrue(limited.truncated)
		self.assertEqual(1, len(limited.entries))
		self.assertIsNone(limited.entries[0].size_bytes)

	def test_canceled_scan_acknowledges_retirement(self):
		from fman.impl.model.listing import LatestJobs
		from threading import Event
		started, release, retired = Event(), Event(), Event()
		jobs = LatestJobs()
		def work(check):
			started.set()
			if not release.wait(2):
				raise TimeoutError('release')
		try:
			jobs.submit(work, lambda *args: self.fail('Stale result published'), retired.set)
			self.assertTrue(started.wait(2))
			jobs.cancel()
			release.set()
			self.assertTrue(retired.wait(2))
		finally:
			release.set()
			jobs.close()

	def test_latest_pending_is_bounded_and_stale_result_is_discarded(self):
		from fman.impl.model.listing import LatestJobs
		from threading import Event
		started, release, finished = Event(), Event(), Event()
		results = []
		jobs = LatestJobs()
		def blocked(check):
			started.set()
			if not release.wait(2):
				raise TimeoutError('release')
			return 'old'
		def deliver(result, error):
			results.append((result, error))
			finished.set()
		try:
			jobs.submit(blocked, deliver)
			self.assertTrue(started.wait(2))
			for value in range(100):
				jobs.submit(lambda check, value=value: value, deliver)
			release.set()
			self.assertTrue(finished.wait(2))
			self.assertEqual([(99, None)], results)
		finally:
			release.set()
			jobs.close()

	def test_projection_preserves_production_filter_and_directional_order(self):
		from core import Name
		from fman.impl.filter_pattern import compile_filter
		from fman.impl.model.listing import project
		listing = ListingTest().listing(('a', 'ab'), (1, 2))
		for query, expected in (('!a', ()), ('!ab', (0,)), ('[ab]', (0, 1)), ('', (0, 1))):
			matcher = compile_filter(query)
			result = project(listing, None, Name(), 0, True,
				(lambda snapshot, index: matcher.matches(snapshot.names[index]),), lambda: None)
			self.assertEqual(expected, result.visible)

	def test_query_reuses_full_order_without_rebuilding_sort_keys(self):
		from core import Name
		from fman.impl.model.listing import project
		from unittest.mock import Mock
		listing = ListingTest().listing(('a', 'ab'), (1, 2))
		first = project(listing, None, Name(), 0, True,
			(lambda snapshot, index: index == 0,), lambda: None)
		column = Mock(keys=Mock(side_effect=AssertionError('Unnecessary sort')))
		second = project(listing, listing, column, 0, True, (), lambda: None, order=first.order)
		self.assertEqual((0, 1), tuple(second.visible))
		self.assertIs(first.order, second.order)