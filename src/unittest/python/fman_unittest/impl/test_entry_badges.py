import _winapi
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from fman.impl.model.entry_badges import (
	BADGE_BROKEN_LINK, BADGE_CLOUD, BADGE_JUNCTION, BADGE_NONE, BADGE_SPARSE,
	BADGE_SYMLINK, FILE_ATTRIBUTE_DIRECTORY, FILE_ATTRIBUTE_NORMAL,
	FILE_ATTRIBUTE_OFFLINE, FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS,
	FILE_ATTRIBUTE_RECALL_ON_OPEN, FILE_ATTRIBUTE_REPARSE_POINT,
	FILE_ATTRIBUTE_SPARSE_FILE, IO_REPARSE_TAG_MOUNT_POINT,
	IO_REPARSE_TAG_SYMLINK, LINK_INACCESSIBLE, LINK_MISSING, LINK_OK,
	LinkInfo, NEEDS_PROBE, classify_attributes, format_target_path,
	inspect_link, probe_reparse_entry, read_link_target
)


def _stat_info(attrs=0, tag=0):
	return SimpleNamespace(st_file_attributes=attrs, st_reparse_tag=tag)


class ClassifyAttributesTest(TestCase):
	def test_ordinary_entry_requires_no_badge_or_probe(self):
		self.assertEqual(BADGE_NONE, classify_attributes(0))
		self.assertEqual(BADGE_NONE, classify_attributes(FILE_ATTRIBUTE_NORMAL))
		self.assertEqual(BADGE_NONE, classify_attributes(FILE_ATTRIBUTE_DIRECTORY))

	def test_cloud_attributes_take_precedence_with_zero_io(self):
		for flag in (
			FILE_ATTRIBUTE_OFFLINE,
			FILE_ATTRIBUTE_RECALL_ON_OPEN,
			FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS,
		):
			self.assertEqual(BADGE_CLOUD, classify_attributes(flag))
			self.assertEqual(
				BADGE_CLOUD,
				classify_attributes(flag | FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_SPARSE_FILE)
			)

	def test_reparse_point_without_cloud_flags_requests_probe(self):
		self.assertEqual(NEEDS_PROBE, classify_attributes(FILE_ATTRIBUTE_REPARSE_POINT))
		self.assertEqual(
			NEEDS_PROBE,
			classify_attributes(FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_SPARSE_FILE)
		)

	def test_local_sparse_file_without_reparse_or_cloud_flags(self):
		self.assertEqual(BADGE_SPARSE, classify_attributes(FILE_ATTRIBUTE_SPARSE_FILE))


class ProbeReparseEntryTest(TestCase):
	def test_healthy_broken_and_inaccessible_symlink(self):
		info = _stat_info(FILE_ATTRIBUTE_REPARSE_POINT, IO_REPARSE_TAG_SYMLINK)
		self.assertEqual(
			BADGE_SYMLINK,
			probe_reparse_entry(
				'C:\\link', lstat=lambda _: info, readlink=lambda _: r'C:\target', stat_fn=lambda _: info
			)
		)
		self.assertEqual(
			BADGE_BROKEN_LINK,
			probe_reparse_entry(
				'C:\\broken',
				lstat=lambda _: info,
				readlink=lambda _: r'C:\missing',
				stat_fn=lambda _: (_ for _ in ()).throw(FileNotFoundError())
			)
		)
		# Access denied is inaccessible, NOT a broken link.
		self.assertEqual(
			BADGE_SYMLINK,
			probe_reparse_entry(
				'C:\\restricted',
				lstat=lambda _: info,
				readlink=lambda _: r'C:\secret',
				stat_fn=lambda _: (_ for _ in ()).throw(PermissionError())
			)
		)

	def test_healthy_broken_and_volume_mount_point(self):
		info = _stat_info(FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY, IO_REPARSE_TAG_MOUNT_POINT)
		self.assertEqual(
			BADGE_JUNCTION,
			probe_reparse_entry(
				'C:\\junc',
				lstat=lambda _: info,
				readlink=lambda _: r'\??\D:\Projects',
				stat_fn=lambda _: info
			)
		)
		self.assertEqual(
			BADGE_BROKEN_LINK,
			probe_reparse_entry(
				'C:\\broken_junc',
				lstat=lambda _: info,
				readlink=lambda _: r'\??\D:\Gone',
				stat_fn=lambda _: (_ for _ in ()).throw(FileNotFoundError())
			)
		)
		for volume_target in (
			r'\\?\Volume{11111111-2222-3333-4444-555555555555}\\',
			r'\??\Volume{11111111-2222-3333-4444-555555555555}\\',
		):
			self.assertIsNone(
				inspect_link(
					'C:\\volume_mount',
					lstat=lambda _: info,
					readlink=lambda _p, t=volume_target: t,
					stat_fn=lambda _: info
				)
			)
			self.assertEqual(
				BADGE_NONE,
				probe_reparse_entry(
					'C:\\volume_mount',
					lstat=lambda _: info,
					readlink=lambda _p, t=volume_target: t,
					stat_fn=lambda _: info
				)
			)

	def test_hydrated_cloud_reparse_point_is_not_badged(self):
		hydrated_cloud = _stat_info(
			FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_SPARSE_FILE,
			0x9000001A
		)
		self.assertEqual(
			BADGE_NONE,
			probe_reparse_entry('C:\\OneDrive\\file.docx', lstat=lambda _: hydrated_cloud)
		)

	def test_cloud_placeholder_detected_in_lstat_never_calls_stat(self):
		placeholder = _stat_info(
			FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS,
			0x9000001A
		)
		stat_called = []
		self.assertEqual(
			BADGE_CLOUD,
			probe_reparse_entry(
				'C:\\OneDrive\\cloud.docx',
				lstat=lambda _: placeholder,
				stat_fn=lambda p: stat_called.append(p)
			)
		)
		self.assertEqual([], stat_called)

	def test_sparse_non_cloud_reparse_point_gets_sparse_badge(self):
		sparse_other = _stat_info(
			FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_SPARSE_FILE,
			0x8000001B
		)
		self.assertEqual(
			BADGE_SPARSE,
			probe_reparse_entry('C:\\other', lstat=lambda _: sparse_other)
		)

	def test_missing_path_returns_none(self):
		self.assertEqual(
			BADGE_NONE,
			probe_reparse_entry('C:\\gone', lstat=lambda _: (_ for _ in ()).throw(FileNotFoundError()))
		)


class ReadLinkTargetTest(TestCase):
	def test_format_target_path_strips_extended_prefixes(self):
		self.assertEqual(r'C:\Data\target.txt', format_target_path(r'\\?\C:\Data\target.txt'))
		self.assertEqual(r'D:\Folder', format_target_path(r'\??\D:\Folder'))
		self.assertEqual(r'\\server\share\dir', format_target_path(r'\\?\UNC\server\share\dir'))
		self.assertEqual(r'\\server\share\dir', format_target_path(r'\??\UNC\server\share\dir'))
		self.assertEqual(r'..\relative\file.txt', format_target_path(r'..\relative\file.txt'))
		self.assertEqual(r'\??\Volume{1234}\foo', format_target_path(r'\??\Volume{1234}\foo'))

	def test_reads_healthy_broken_and_inaccessible_symlink_and_junction(self):
		sym = _stat_info(FILE_ATTRIBUTE_REPARSE_POINT, IO_REPARSE_TAG_SYMLINK)
		junc = _stat_info(FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY, IO_REPARSE_TAG_MOUNT_POINT)
		self.assertEqual(
			LinkInfo(BADGE_SYMLINK, r'C:\Target\doc.txt', LINK_OK),
			inspect_link(
				'C:\\link.txt',
				lstat=lambda _: sym,
				readlink=lambda _: r'\\?\C:\Target\doc.txt',
				stat_fn=lambda _: sym
			)
		)
		self.assertEqual(
			'Symbolic link \u2192 C:\\Target\\doc.txt',
			read_link_target(
				'C:\\link.txt',
				lstat=lambda _: sym,
				readlink=lambda _: r'\\?\C:\Target\doc.txt',
				stat_fn=lambda _: sym
			)
		)
		self.assertEqual(
			'Broken symbolic link \u2192 ..\\missing.txt',
			read_link_target(
				'C:\\broken.txt',
				lstat=lambda _: sym,
				readlink=lambda _: r'..\missing.txt',
				stat_fn=lambda _: (_ for _ in ()).throw(FileNotFoundError())
			)
		)
		self.assertEqual(
			'Symbolic link (inaccessible) \u2192 C:\\Locked',
			read_link_target(
				'C:\\locked.txt',
				lstat=lambda _: sym,
				readlink=lambda _: r'C:\Locked',
				stat_fn=lambda _: (_ for _ in ()).throw(PermissionError())
			)
		)
		self.assertEqual(
			'Junction \u2192 D:\\Projects',
			read_link_target(
				'C:\\junc',
				lstat=lambda _: junc,
				readlink=lambda _: r'\??\D:\Projects',
				stat_fn=lambda _: junc
			)
		)
		self.assertEqual(
			'Broken junction \u2192 D:\\Gone',
			read_link_target(
				'C:\\broken_junc',
				lstat=lambda _: junc,
				readlink=lambda _: r'D:\Gone',
				stat_fn=lambda _: (_ for _ in ()).throw(FileNotFoundError())
			)
		)
		self.assertEqual(
			'Junction (inaccessible) \u2192 D:\\Secret',
			read_link_target(
				'C:\\secret_junc',
				lstat=lambda _: junc,
				readlink=lambda _: r'D:\Secret',
				stat_fn=lambda _: (_ for _ in ()).throw(PermissionError())
			)
		)

	def test_real_junction_and_views_metadata_keep_own_reparse_attributes(self):
		from fman.impl.views import _metadata
		with TemporaryDirectory() as directory:
			root = Path(directory).resolve(strict=True)
			target = root / 'TargetDir'
			target.mkdir()
			junction = root / 'LinkDir'
			_winapi.CreateJunction(str(target), str(junction))
			self.assertEqual(BADGE_JUNCTION, probe_reparse_entry(str(junction)))
			self.assertEqual('Junction \u2192 ' + str(target), read_link_target(str(junction)))
			# Followed metadata in views._metadata must preserve the entry's own reparse attribute.
			for follow in (False, True):
				entry = _metadata([str(junction)], follow=follow)[0]
				self.assertIsNotNone(entry)
				self.assertTrue(entry[0])
				self.assertTrue(entry[3] & FILE_ATTRIBUTE_REPARSE_POINT)
			# Removing the target makes it broken.
			target.rmdir()
			self.assertEqual(BADGE_BROKEN_LINK, probe_reparse_entry(str(junction)))
			self.assertEqual('Broken junction \u2192 ' + str(target), read_link_target(str(junction)))

	def test_ignores_cloud_placeholders_and_non_link_reparse_points(self):
		cloud = _stat_info(
			FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS,
			0x9000001A
		)
		readlink_called = []
		self.assertIsNone(
			read_link_target(
				'C:\\OneDrive\\a.docx',
				lstat=lambda _: cloud,
				readlink=lambda p: readlink_called.append(p)
			)
		)
		self.assertEqual([], readlink_called)
		other = _stat_info(FILE_ATTRIBUTE_REPARSE_POINT, 0x8000001B)
		self.assertIsNone(read_link_target('C:\\appexec', lstat=lambda _: other))
