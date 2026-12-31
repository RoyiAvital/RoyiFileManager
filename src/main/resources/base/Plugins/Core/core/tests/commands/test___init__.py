from core.commands import About, CreateAndEditFile, History, Move, NewEmptyFile, \
	OpenWithEditor, ViewFile, SetTextEditor, SetTextViewer, \
	ResetWindowGeometry, \
	SyncPaneLocation, \
	_from_human_readable, \
	get_dest_suggestion, _find_extension_start, \
	_recent_commands, _COMMAND_PALETTE_HISTORY, CommandPalette, CommandPaletteItem
from core.tests import StubUI
from core.commands import _hidden_file_filter
from core.quicksearch_matchers import display_positions
from core.util import filenotfounderror
from fman import OK, YES, NO
from fman.impl.plugins.plugin import _get_command_name
from fman.impl.product import APP_NAME
from fman.url import join, as_human_readable, as_url, dirname
from unittest import TestCase, skipUnless
from unittest.mock import call, Mock, patch

import json
import os
import os.path
import yaml

@skipUnless(os.name == 'nt', 'Windows shell Properties')
class ExplorerPropertiesTest(TestCase):
	def setUp(self):
		from core.commands import explorer_properties
		self.properties = explorer_properties
		self.desktop = Mock()
		self.folder = self.desktop.BindToObject.return_value
		self.folder.ParseDisplayName.side_effect = lambda owner, context, name: (
			0, 'pidl:' + name, 0
		)
		self.menu = Mock()
		self.folder.GetUIObjectOf.return_value = (0, self.menu)
		self.menu.QueryContextMenu.return_value = 3
		self.menu.GetCommandString.side_effect = [b'open', b'copy', b'properties']
		for name, replacement in (
			('SHILCreateFromPath', Mock(return_value=('parent-pidl', 0))),
			('SHGetDesktopFolder', Mock(return_value=self.desktop)),
			('win32gui', Mock())):
			patcher = patch.object(explorer_properties, name, replacement)
			patcher.start()
			self.addCleanup(patcher.stop)

	def test_properties_uses_numeric_offset_for_files_and_folders(self):
		for names in (['file.txt'], ['folder'], ['file.txt', 'folder']):
			with self.subTest(names=names):
				self.menu.reset_mock()
				self.properties.win32gui.reset_mock()
				self.menu.GetCommandString.side_effect = [b'open', b'copy', b'properties']
				self.properties._show_file_properties('C:\\fixture', names)
				self.folder.GetUIObjectOf.assert_called_with(
					None, ['pidl:' + name for name in names],
					self.properties.IID_IContextMenu, 0
				)
				self.menu.InvokeCommand.assert_called_once_with(
					(0, None, 2, '', '', 1, 0, None)
				)
				self.menu.QueryContextMenu.assert_called_once()
				self.properties.win32gui.DestroyMenu.assert_called_once_with(
					self.properties.win32gui.CreatePopupMenu.return_value
				)

	def test_unavailable_verbs_are_skipped_and_unicode_verbs_are_supported(self):
		self.menu.QueryContextMenu.return_value = 0x10003
		self.menu.GetCommandString.side_effect = [
			self.properties.com_error(-2147467263, 'Unsupported', None, None),
			'open', 'properties'
		]
		self.properties._show_file_properties('C:\\fixture', ['file.txt'])
		self.menu.InvokeCommand.assert_called_once_with((0, None, 2, '', '', 1, 0, None))

	def test_no_properties_command_does_not_invoke_another_verb(self):
		self.menu.GetCommandString.side_effect = [b'open', b'copy', b'delete']
		self.properties._show_file_properties('C:\\fixture', ['file.txt'])
		self.menu.InvokeCommand.assert_not_called()
		self.properties.win32gui.DestroyMenu.assert_called_once()

	def test_shell_failures_release_menu(self):
		for operation in ('QueryContextMenu', 'InvokeCommand'):
			with self.subTest(operation=operation):
				self.menu.reset_mock(side_effect=True)
				self.menu.QueryContextMenu.return_value = 1
				self.menu.GetCommandString.return_value = b'properties'
				self.properties.win32gui.reset_mock()
				getattr(self.menu, operation).side_effect = self.properties.com_error(
					-2147467259, 'Shell failure', None, None
				)
				with self.assertRaises(self.properties.com_error):
					self.properties._show_file_properties('C:\\fixture', ['file.txt'])
				self.properties.win32gui.DestroyMenu.assert_called_once()

	def test_vanished_selection_does_not_invoke_shell_with_empty_children(self):
		self.folder.ParseDisplayName.side_effect = self.properties.com_error(
			-2147024894, 'File not found', None, None
		)
		self.properties._show_file_properties('C:\\fixture', ['missing.txt'])
		self.folder.GetUIObjectOf.assert_not_called()
		self.properties.win32gui.CreatePopupMenu.assert_not_called()

class CommandSynonymsTest(TestCase):
	def test_synonyms_preserve_primary_aliases_and_command_ids(self):
		from core.commands import UnpackArchive
		from core.quick_view import ToggleQuickView
		from favorites import ShowFavorites
		for command, primary, synonym, identity in (
			(ShowFavorites, 'Open favorites manager', 'Bookmarks', 'show_favorites'),
			(UnpackArchive, 'Unpack archive', 'Extract archive', 'unpack_archive'),
			(ToggleQuickView, 'Toggle QuickView', 'Preview', 'toggle_quick_view')):
			with self.subTest(command=identity):
				self.assertEqual(primary, command.aliases[0])
				self.assertIn(synonym, command.aliases)
				self.assertEqual(identity, _get_command_name(command))

class GoToClipboardPathTest(TestCase):
	def test_supported_formats_dispatch_existing_navigation_once(self):
		from core.commands import GoToClipboardPath
		for text, url in (
			('C:\\Users\\..\\Windows', 'file://C:/Windows'),
			('C:/Work//folder/../file.txt', 'file://C:/Work/file.txt'),
			('file://C:\\Windows', 'file://C:/Windows'),
			('file://C:/Work/../Windows', 'file://C:/Windows'),
			('file://\\\\server\\share\\folder\\..\\a%20b', 'file:////server/share/a%20b'),
			('\\\\server\\share\\folder\\..\\file.txt', 'file:////server/share/file.txt'),
			('file:////server/share/folder/../a%20b', 'file:////server/share/a%20b'),
			('file://C:/folder/..', 'file://C:'),
			('network://server/../other', 'network://server/../other'),
			('\r\n C:\\Work \r\n', 'file://C:/Work'),
			('  "C:\\Work\\a b.txt"  ', 'file://C:/Work/a b.txt'),
			('\\\\server\\share\\folder', 'file:////server/share/folder'),
			('file://C:', 'file://C:'),
			('file://C:/literal%20name.txt', 'file://C:/literal%20name.txt'),
			('file:////server/share/a%20b', 'file:////server/share/a%20b'),
			('network://', 'network://'), ('zip://C:/archive.zip', 'zip://C:/archive.zip'),
			# A search result's address (Done/FSPaneArch007.md, part 3), quotes of its line kept.
			(' C:\\src > rg "a b" ', 'search://C:\\src > rg "a b"'),
			('search://C:\\src > fd x', 'search://C:\\src > fd x')):
			with self.subTest(text=text), patch('core.commands.clipboard.get_text', return_value=text) as read:
				pane = Mock()
				GoToClipboardPath(pane)()
				read.assert_called_once_with()
				pane.run_command.assert_called_once_with('open_directory', {'url': url})

	def test_empty_invalid_and_multiline_do_not_navigate(self):
		from core.commands import GoToClipboardPath
		for text in ('', '   ', 'relative', 'C:relative', 'file://C:Work',
			'file://server/share/file', 'file:///C:/a%20b.txt', 'C:\\one\nC:\\two',
			'\\\\?\\C:\\Work', '""'):
			with self.subTest(text=text), patch('core.commands.clipboard.get_text', return_value=text), \
					patch('core.commands.show_alert'), patch('core.commands.show_status_message'):
				pane = Mock()
				GoToClipboardPath(pane)()
				pane.run_command.assert_not_called()


class ExplorerArchiveItemsTest(TestCase):
	ITEMS = ['zip://C:/Data/sample.zip/folder', 'zip://C:/Data/sample.zip/report.txt']

	def test_paste_and_drop_copy_archive_items(self):
		from core.commands import DragAndDropListener, Paste
		pane = Mock()
		pane.get_path.return_value = 'file://C:/target'
		with patch('core.commands.clipboard.get_files', return_value=self.ITEMS), \
				patch('core.commands.clipboard.files_were_cut', return_value=False):
			Paste(pane)()
		pane.run_command.assert_called_once_with('copy', {'files': self.ITEMS, 'dest_dir': 'file://C:/target'})
		pane = Mock()
		# Shift-drop reports a move; leaving the archive scheme still copies.
		DragAndDropListener(pane).on_files_dropped(self.ITEMS, 'file://C:/target', False)
		pane.run_command.assert_called_once_with('copy', {'files': self.ITEMS, 'dest_dir': 'file://C:/target'})

	def test_paste_explains_a_refused_explorer_selection(self):
		from core.commands import Paste
		for problem in ('sample.rar: this archive type has no entry in archive_handlers (AppSettings.yaml).', None):
			with self.subTest(problem=problem), \
					patch('core.commands.clipboard.get_files', return_value=[]), \
					patch('fman.impl.shell_items.clipboard_problem', return_value=problem), \
					patch('core.commands.show_alert') as alert:
				pane = Mock()
				Paste(pane)()
				pane.run_command.assert_not_called()
				if problem:
					alert.assert_called_once_with(problem)
				else:
					alert.assert_not_called()

class GoToLinkTargetTest(TestCase):
	def setUp(self):
		from core.commands import GoToLinkTarget
		self.pane = Mock()
		self.pane.get_file_under_cursor.return_value = 'file://C:/links/highlighted'
		self.pane.get_selected_files.return_value = ['file://C:/elsewhere/marked']
		self.command = GoToLinkTarget(self.pane)

	def test_visibility_has_no_io_and_uses_highlight(self):
		with patch('core.commands.os.lstat', side_effect=AssertionError), patch('core.commands.os.path.islink', side_effect=AssertionError):
			self.assertTrue(self.command.is_visible())
			self.pane.get_file_under_cursor.return_value = 'zip://C:/archive.zip/file'
			self.assertFalse(self.command.is_visible())
			self.pane.get_file_under_cursor.return_value = None
			self.assertFalse(self.command.is_visible())

	def test_invocation_navigation_and_refusals(self):
		for link, target, failure in ((False, 'C:\\target', None), (True, 'C:\\target\\file.txt', None),
			(True, '\\\\server\\share\\folder', None), (True, 'C:\\missing', FileNotFoundError),
			(True, 'C:\\private', PermissionError), (True, '\\\\?\\Volume{fixture}\\', None),
			(True, '\\\\?\\C:\\target', None), (True, '\\\\?\\UNC\\server\\share', None)):
			with self.subTest(target=target, link=link), patch('core.commands.os.lstat'), \
					patch('core.commands.os.path.islink', return_value=link), patch('core.commands.os.path.isjunction', return_value=False), \
					patch('core.commands.os.path.realpath', return_value=target) as resolve_target, \
					patch('core.commands.os.stat', side_effect=failure) as check, patch('core.commands.show_alert') as alert, \
					patch('core.commands.show_status_message'):
				self.pane.reset_mock()
				self.command()
				if link and failure is None and not target.startswith('\\\\?\\'):
					self.pane.run_command.assert_called_once_with('open_directory', {'url': as_url(target)})
				else:
					self.pane.run_command.assert_not_called()
				if not link:
					resolve_target.assert_not_called()
				if target.startswith('\\\\?\\'):
					check.assert_not_called()
				if failure is FileNotFoundError:
					self.assertIn('Broken link', alert.call_args.args[0])
				if failure is PermissionError:
					self.assertIn('Could not resolve link target', alert.call_args.args[0])

	def test_os_errors_report_reason_once_without_navigation(self):
		import ctypes
		for operation in ('lstat', 'realpath', 'stat'):
			for error in (FileNotFoundError('entry vanished'), PermissionError('access denied'), ctypes.WinError(1921)):
				with self.subTest(operation=operation, error=error), patch('core.commands.os.lstat') as inspect, \
						patch('core.commands.os.path.islink', return_value=True), \
						patch('core.commands.os.path.realpath', return_value='C:\\target') as resolve_target, \
						patch('core.commands.os.stat') as target_stat, patch('core.commands.show_alert') as alert, \
						patch('core.commands.as_url') as convert:
					{'lstat': inspect, 'realpath': resolve_target, 'stat': target_stat}[operation].side_effect = error
					self.pane.reset_mock()
					self.command()
					alert.assert_called_once()
					self.pane.run_command.assert_not_called()
					convert.assert_not_called()
					if isinstance(error, FileNotFoundError):
						if operation == 'lstat':
							self.assertIn('The highlighted item no longer exists', alert.call_args.args[0])
							self.assertNotIn('Broken link', alert.call_args.args[0])
							resolve_target.assert_not_called()
							target_stat.assert_not_called()
						else:
							self.assertIn('Broken link', alert.call_args.args[0])
					else:
						self.assertNotIn('Broken link', alert.call_args.args[0])
						self.assertIn(str(error), alert.call_args.args[0])

class SwapPanesTest(TestCase):
	def test_captured_locations_noop_refusal_and_no_focus_change(self):
		from core.commands import SwapPanes
		for paths in (('file://C:/left', 'file://D:/right'), ('file://C:', 'file://C:'), ('null://', 'file://C:')):
			left, right = Mock(), Mock()
			left.window.get_panes.return_value = [left, right]
			left.get_path.return_value, right.get_path.return_value = paths
			with patch('core.commands.show_status_message'):
				SwapPanes(left)()
			if paths[0] != paths[1] and 'null://' not in paths:
				left.set_path.assert_called_once_with(paths[1])
				right.set_path.assert_called_once_with(paths[0])
			else:
				left.set_path.assert_not_called()
				right.set_path.assert_not_called()
			left.focus.assert_not_called()
			right.focus.assert_not_called()
		left.window.get_panes.return_value = [left]
		self.assertFalse(SwapPanes(left).is_visible())
		with patch('core.commands.show_status_message'):
			SwapPanes(left)()

class HiddenFileFilterTest(TestCase):
	def test_unchanged_sort_settings_do_not_write(self):
		from core.commands import RememberSortSettings
		pane = Mock()
		pane.get_path.return_value = 'file://C:/root'
		pane.get_columns.return_value = ['core.Name', 'core.Size']
		settings = {}
		listener = RememberSortSettings(pane)
		with patch('core.commands.load_json', return_value=settings), patch('core.commands.save_json') as save:
			pane.get_sort_column.return_value = ('core.Name', True)
			listener._remember_curr_sort_column()
			save.assert_not_called()
			pane.get_sort_column.return_value = ('core.Size', False)
			listener._remember_curr_sort_column()
			listener._remember_curr_sort_column()
			self.assertEqual(1, save.call_count)
			pane.get_sort_column.return_value = ('core.Name', True)
			listener._remember_curr_sort_column()
			self.assertEqual(2, save.call_count)
			self.assertEqual({}, settings)
	def test_compare_listing_failure_preserves_both_selections(self):
		from core.commands import CompareDirectories
		left, right = Mock(), Mock()
		left.window.get_panes.return_value = [left, right]
		with patch('core.commands.iterdir', side_effect=[['one'], PermissionError('denied')]), \
			patch('core.commands.show_alert') as alert:
			CompareDirectories(left)()
			alert.assert_called_once()
		left.clear_selection.assert_not_called()
		right.clear_selection.assert_not_called()
	def test_url_checks_use_qt_without_querying_provider_cache(self):
		for hidden in (True, False):
			with patch('core.commands.query', side_effect=AssertionError), \
				patch('core.commands.is_hidden', return_value=hidden) as fallback:
				for _ in range(3):
					self.assertIs(not hidden, _hidden_file_filter('file://C:/entry'))
				self.assertEqual(3, fallback.call_count)
	def test_nonlocal_urls_bypass_local_checks(self):
		with patch('core.commands.query', side_effect=AssertionError), \
			patch('core.commands.is_hidden', side_effect=AssertionError):
			self.assertTrue(_hidden_file_filter('zip://archive/entry'))

class CompareDirectoriesTest(TestCase):
	def test_counts_only_selected_visible_differences(self):
		message, left, right = self._compare(
			['common', 'visible', 'hidden'], ['common', 'filtered'], ['visible'], []
		)
		self.assertEqual(
			'Selected 1 visible file in the left pane not present on the right.<br/>'
			'The remaining differences are hidden, filtered, or otherwise not selectable.', message
		)
		self.assertEqual({'file://C:/left/visible', 'file://C:/left/hidden'}, set(left.requested_selection))
		self.assertEqual(['file://D:/right/filtered'], right.requested_selection)
	def test_unselectable_differences_are_not_equality(self):
		message, _, _ = self._compare(['hidden'], [], [], [])
		self.assertEqual(
			'The directories contain different file names, but none of the differences can currently be selected.',
			message
		)
	def test_equal_names_ignore_visibility(self):
		message, left, right = self._compare(['shared'], ['shared'], ['shared'], [])
		self.assertEqual(
			'The directories contain the same file <em>names</em>.'
			'<br/>(Did not compare contents, Size or Modified.)', message
		)
		self.assertEqual([], left.requested_selection)
		self.assertEqual([], right.requested_selection)
	def test_hidden_opposite_match_is_not_a_difference(self):
		message, left, right = self._compare(
			['shared'], ['shared', 'right-only'], ['shared'], ['right-only']
		)
		self.assertEqual('Selected 1 visible file in the right pane not present on the left.', message)
		self.assertEqual([], left.requested_selection)
		self.assertEqual(['file://D:/right/right-only'], right.requested_selection)
	def test_exact_case_and_unicode_names_across_providers(self):
		left_names = ['Readme', 'Stra\u00dfe', '\u00e9']
		right_names = ['README', 'STRASSE', 'e\u0301']
		for right_path in ('file://D:/right', 'zip://C:/archive.zip'):
			with self.subTest(right_path=right_path):
				message, left, right = self._compare(
					left_names, right_names, left_names, right_names, right_path
				)
				self.assertEqual(
					'Selected 3 visible files in the left pane not present on the right.<br/>'
					'Selected 3 visible files in the right pane not present on the left.', message
				)
				self.assertEqual({join('file://C:/left', name) for name in left_names}, set(left.requested_selection))
				self.assertEqual({join(right_path, name) for name in right_names}, set(right.requested_selection))
	def _compare(self, left_names, right_names, left_visible, right_visible, right_path='file://D:/right'):
		from core.commands import CompareDirectories
		left = self._pane('file://C:/left', left_visible)
		right = self._pane(right_path, right_visible)
		right.window.get_panes.return_value = [left, right]
		with patch('core.commands.iterdir', side_effect=[iter(left_names), iter(right_names)]) as listing, \
			patch('core.commands.show_alert') as alert:
			CompareDirectories(right)()
		self.assertEqual([call('file://C:/left'), call(right_path)], listing.call_args_list)
		for pane in (left, right):
			pane.clear_selection.assert_called_once_with()
			pane.select.assert_called_once()
			pane.get_selected_files.assert_called_once_with()
		alert.assert_called_once()
		return alert.call_args.args[0], left, right
	def _pane(self, path, visible):
		pane = Mock()
		pane.get_path.return_value = path
		selected = [join(path, 'previous-selection')]
		visible_urls = {join(path, name) for name in visible}
		pane.requested_selection = []
		def select(urls):
			requested = list(urls)
			pane.requested_selection.extend(requested)
			selected.extend(url for url in requested if url in visible_urls)
		pane.select.side_effect = select
		pane.clear_selection.side_effect = selected.clear
		pane.get_selected_files.side_effect = lambda: list(selected)
		return pane

class DuplicateFileTest(TestCase):
	def setUp(self):
		from core.commands import DuplicateFile
		self.pane = Mock()
		self.pane.get_path.return_value = 'file://C:/reports'
		self.pane.get_selected_files.return_value = []
		self.pane.get_file_under_cursor.return_value = 'file://C:/reports/report.txt'
		self.command = DuplicateFile(self.pane)
		for target, options in (('core.commands.os.lstat', {'side_effect': FileNotFoundError}),
			('fman.fs.exists', {'return_value': False})):
			patcher = patch(target, **options)
			patcher.start()
			self.addCleanup(patcher.stop)

	def test_command_name_and_aliases(self):
		self.assertEqual('duplicate_file', _get_command_name(type(self.command)))
		self.assertEqual(('Duplicate item', 'Copy file here', 'Duplicate file'), self.command.aliases)

	def test_delegates_to_copy_with_active_destination(self):
		from core.commands import Copy
		for path in ('file://C:/reports', 'file:////server/share', 'zip://C:/archive.zip'):
			with self.subTest(path=path), patch.object(Copy, '__call__') as copy:
				self.pane.get_path.return_value = path
				self.command()
				copy.assert_called_once_with(dest_dir=path)

	def test_numbered_suggestions_and_unchanged_multiple_selection(self):
		from core.commands import Copy
		for path, names, directory, expected in (
			('file://C:/reports', ('report.txt',), False, 'report Copy 1.txt'),
			('file://C:/reports', ('archive.tar.gz',), False, 'archive Copy 1.tar.gz'),
			('file://C:/reports', ('.gitignore',), False, '.gitignore Copy 1'),
			('file://C:/reports', ('README',), False, 'README Copy 1'),
			('file://C:/reports', ('folder.v1',), True, 'folder.v1 Copy 1'),
			('file://C:/reports', ('report Copy 2.txt',), False, 'report Copy 3.txt'),
			('file://C:/reports', ('folder.v1 Copy 2',), True, 'folder.v1 Copy 3'),
			('file://C:/reports', ('one.txt', 'two.txt'), False, None),
			('file:////server/share', ('report.txt',), False, 'report Copy 1.txt'),
			('zip://C:/archive.zip', ('report.txt',), False, 'report Copy 1.txt'),
		):
			with self.subTest(path=path, names=names), patch('fman.fs.is_dir', return_value=directory), \
				patch('fman.show_prompt', return_value=('', False)) as prompt, \
				patch('core.commands._get_opposite_pane', side_effect=AssertionError('Opposite pane used')), \
				patch('core.commands.submit_task') as submit:
				self.pane.get_path.return_value = path
				self.pane.get_selected_files.return_value = [join(path, name) for name in names]
				self.command()
				self.assertEqual(as_human_readable(join(path, expected)) if expected else as_human_readable(path), prompt.call_args.args[1])
				submit.assert_not_called()

	def test_candidate_gaps_and_lookup_errors(self):
		with patch('core.commands.os.lstat', side_effect=[Mock(), Mock(), FileNotFoundError]), \
				patch('fman.fs.is_dir', return_value=False), patch('fman.show_prompt', return_value=('', False)) as prompt:
			self.command()
			self.assertTrue(prompt.call_args.args[1].endswith('report Copy 3.txt'))
		with patch('core.commands.os.lstat', side_effect=PermissionError('denied')), \
				patch('fman.fs.is_dir', return_value=False), self.assertRaises(PermissionError):
			self.command()

	def test_uses_copy_visibility(self):
		from core.commands import Copy
		self.assertIs(Copy.is_visible, type(self.command).is_visible)

	def test_accepts_edited_destination_like_copy(self):
		with patch('fman.fs.is_dir', return_value=False), patch('fman.fs.exists', return_value=False), \
			patch('fman.show_prompt', return_value=('C:\\elsewhere\\new name.txt', True)), \
			patch('core.commands.submit_task') as submit:
			self.command()
		from core.fileoperations import CopyFiles
		task = submit.call_args.args[0]
		self.assertIsInstance(task, CopyFiles)
		self.assertEqual(['file://C:/reports/report.txt'], task._files)
		self.assertEqual('file://C:/elsewhere', task._dest_dir)
		self.assertEqual('new name.txt', task._dest_name)

	def test_cancel_and_empty_name_do_nothing(self):
		for result in (('copy.txt', False), ('', True)):
			with self.subTest(result=result), patch('fman.fs.is_dir', return_value=False), \
				patch('fman.show_prompt', return_value=result), patch('core.commands.submit_task') as submit:
				self.command()
				submit.assert_not_called()

	def test_empty_selection_uses_copy_alert(self):
		self.pane.get_file_under_cursor.return_value = None
		with patch('fman.show_alert') as alert, patch('fman.show_prompt') as prompt, \
			patch('core.commands.submit_task') as submit:
			self.command()
			alert.assert_called_once_with('No file is selected!')
			prompt.assert_not_called()
			submit.assert_not_called()

class PackTest(TestCase):
	def test_same_folder_commands_are_exported_and_in_context_menu(self):
		from core import DuplicateFile, PackHere, UnpackArchive, UnpackArchiveTo
		from pathlib import Path
		menu_path = Path(__file__).resolve().parents[3] / 'File Context Menu.yaml'
		entries = yaml.safe_load(menu_path.read_text(encoding='utf-8'))
		for command_type, caption in ((DuplicateFile, 'Duplicate...'), (PackHere, 'Pack here...'),
				(UnpackArchiveTo, 'Unpack to...'), (UnpackArchive, 'Unpack here')):
			with self.subTest(command=command_type.__name__):
				matching = [entry for entry in entries if entry.get('command') == _get_command_name(command_type)]
				self.assertEqual([{'command': _get_command_name(command_type), 'caption': caption}], matching)

	def test_multi_file_suggestions(self):
		cases = (
			(as_url('C:\\'), 'C.zip'),
			('file://C:/', 'C.zip'),
			('file://C:/reports', 'reports.zip'),
			('file://C:/reports/', 'reports.zip'),
			('file:////server/share', 'share.zip'),
			('file:////server/share/', 'share.zip'),
			('file:///', 'archive.zip'),
			('drives://', 'archive.zip'),
			('zip://C:/source.zip/folder', 'folder.zip'),
		)
		for path, expected in cases:
			with self.subTest(path=path):
				self._check_suggestion(path, ['file://C:/one', 'file://C:/two'], expected)
	def test_single_file_suggestion_is_unchanged(self):
		self._check_suggestion('file://C:', ['file://C:/report.txt'], 'report.zip')
	def test_pack_here_creates_archive_from_selection_or_cursor(self):
		from core.commands import PackHere
		for selected in ([], ['file://C:/reports/one.txt', 'file://C:/reports/two.txt']):
			for suffix, scheme, archive_type in (('.zip', 'zip://', 'zip'), ('.7z', '7z://', '7z'), ('.tar', 'tar://', 'tar')):
				with self.subTest(selected=selected, suffix=suffix), \
					patch('core.commands.show_prompt', return_value=('packed' + suffix, True)), \
					patch('core.commands._get_handler_for_archive', return_value=scheme), \
					patch('core.commands.os.path.lexists', return_value=False), \
					patch('core.commands.submit_task') as submit:
					pane = Mock()
					pane.get_path.return_value = 'file://C:/reports'
					pane.get_selected_files.return_value = selected
					pane.get_file_under_cursor.return_value = 'file://C:/reports/cursor.txt'
					command = PackHere(pane)
					self.assertTrue(command.is_visible())
					command()
					task = submit.call_args.args[0]
					self.assertEqual([as_human_readable(url) for url in selected or ['file://C:/reports/cursor.txt']],
						task._sources)
					self.assertEqual(as_human_readable('file://C:/reports/packed' + suffix), task._destination)
					self.assertEqual(archive_type, task._type)
	def test_pack_here_empty_selection_or_unsupported_format_does_nothing(self):
		from core.commands import PackHere
		for files in ([], ['file://C:/reports/file.txt']):
			for handler in (None, 'ctar://'):
				with self.subTest(files=files, handler=handler), patch('core.commands.show_alert') as alert, \
					patch('core.commands.show_prompt', return_value=('packed.tar.gz', True)), \
					patch('core.commands._get_handler_for_archive', return_value=handler), \
					patch('core.commands.submit_task') as submit:
					pane = Mock()
					pane.get_path.return_value = 'file://C:/reports'
					command = PackHere(pane)
					with patch.object(command, 'get_chosen_files', return_value=files):
						command()
					alert.assert_called_once()
					submit.assert_not_called()
	def test_pack_refuses_an_existing_name_and_items_that_are_not_local(self):
		from core.commands import PackHere
		for files, exists, message in (
				(['file://C:/reports/file.txt'], True, 'Destination already exists: packed.zip'),
				(['zip://C:/reports/a.zip/file.txt'], False, 'Pack requires local files and a local destination folder.')):
			with self.subTest(message), patch('core.commands.show_alert') as alert, \
				patch('core.commands.show_prompt', return_value=('C:/reports/packed.zip', True)), \
				patch('core.commands._get_handler_for_archive', return_value='zip://'), \
				patch('core.commands.os.path.lexists', return_value=exists), \
				patch('core.commands.submit_task') as submit:
				pane = Mock()
				pane.get_path.return_value = 'file://C:/reports'
				command = PackHere(pane)
				with patch.object(command, 'get_chosen_files', return_value=files):
					command()
				alert.assert_called_once_with(message)
				submit.assert_not_called()
	def test_pack_here_uses_pack_call_and_visibility(self):
		from core.commands import Pack, PackHere
		self.assertIs(Pack.__call__, PackHere.__call__)
		self.assertIs(Pack.is_visible, PackHere.is_visible)
	def test_pack_here_uses_current_folder(self):
		from core.commands import PackHere
		for path, files, expected in (
			('file://C:/reports', ['file://C:/reports/report.txt'], 'report.zip'),
			('file://C:/reports', ['file://C:/reports/one', 'file://C:/reports/two'], 'reports.zip'),
			('file://C:/', ['file://C:/one', 'file://C:/two'], 'C.zip'),
			('zip://C:/archive.zip/folder', ['zip://C:/archive.zip/folder/report.txt'], 'report.zip'),
		):
			with self.subTest(path=path, files=files):
				pane = Mock()
				pane.get_path.return_value = path
				command = PackHere(pane)
				with patch.object(command, 'get_chosen_files', return_value=files), \
					patch('core.commands._get_opposite_pane', side_effect=AssertionError('Opposite pane used')), \
					patch('core.commands.show_prompt', return_value=('', False)) as prompt, \
					patch('core.commands.submit_task') as submit:
					command()
				self.assertEqual(as_human_readable(join(path, expected)), prompt.call_args.args[1])
				submit.assert_not_called()
	def _check_suggestion(self, path, files, expected):
		from core.commands import Pack
		pane, opposite = Mock(), Mock()
		pane.get_path.return_value = path
		opposite.get_path.return_value = 'file://D:/output'
		command = Pack(pane)
		with patch.object(command, 'get_chosen_files', return_value=files), \
			patch('core.commands._get_opposite_pane', return_value=opposite), \
			patch('core.commands.show_prompt', return_value=('', False)) as prompt, \
			patch('core.commands.submit_task') as submit:
			command()
		self.assertEqual(as_human_readable(join('file://D:/output', expected)), prompt.call_args.args[1])
		submit.assert_not_called()

class SameFolderOperationsTest(TestCase):
	def setUp(self):
		from pathlib import Path
		from tempfile import TemporaryDirectory
		from core.fs.local import LocalFileSystem
		from core.fs.zip import ZipFileSystem
		from fman.impl.plugins.mother_fs import MotherFileSystem
		temporary = TemporaryDirectory()
		self.addCleanup(temporary.cleanup)
		self.root = Path(temporary.name)
		self.source = self.root / 'report.txt'
		self.source.write_bytes(b'original\x00\xffpayload')
		self.pane = Mock()
		self.pane.get_path.return_value = as_url(self.root)
		self.pane.get_selected_files.return_value = []
		self.pane.get_file_under_cursor.return_value = as_url(self.source)
		filesystem = MotherFileSystem()
		filesystem.add_child('file://', LocalFileSystem())
		filesystem.add_child('zip://', ZipFileSystem(filesystem, {'.zip'}))
		patcher = patch('fman.fs._get_mother_fs', return_value=filesystem)
		patcher.start()
		self.addCleanup(patcher.stop)
		for name in ('show_prompt', 'show_alert', 'submit_task', 'load_settings'):
			patcher = patch('core.commands.' + name)
			setattr(self, name, patcher.start())
			self.addCleanup(patcher.stop)
		for name in ('show_prompt', 'show_alert'):
			patcher = patch('fman.' + name, getattr(self, name))
			patcher.start()
			self.addCleanup(patcher.stop)
		self.load_settings.return_value = {'archive_handlers': {'.zip': 'zip://'}}
		self.submit_task.side_effect = lambda task: task()

	def test_duplicate_creates_byte_identical_file_and_preserves_source(self):
		from core.commands import DuplicateFile
		self.show_prompt.return_value = ('report - Copy.txt', True)
		DuplicateFile(self.pane)()
		self.assertEqual(b'original\x00\xffpayload', self.source.read_bytes())
		self.assertEqual(self.source.read_bytes(), (self.root / 'report - Copy.txt').read_bytes())
		self.assertEqual(2, len(list(self.root.iterdir())))
		self.show_alert.assert_not_called()

	def test_duplicate_enter_accepts_available_numbered_name_and_reuses_gap(self):
		from core.commands import DuplicateFile
		(self.root / 'report Copy 1.txt').mkdir()
		(self.root / 'report Copy 3.txt').write_bytes(b'keep')
		self.show_prompt.side_effect = lambda message, default, *args: (default, True)
		DuplicateFile(self.pane)()
		self.assertEqual(self.source.read_bytes(), (self.root / 'report Copy 2.txt').read_bytes())
		self.assertEqual(b'keep', (self.root / 'report Copy 3.txt').read_bytes())
		self.show_alert.assert_not_called()

	def test_duplicate_existing_target_uses_copy_confirmation(self):
		from core.commands import DuplicateFile
		destination = self.root / 'copy.txt'
		self.show_prompt.return_value = (destination.name, True)
		for answer in (NO, YES):
			with self.subTest(answer=answer), patch('fman.Task.show_alert', return_value=answer) as confirm:
				destination.write_bytes(b'keep')
				DuplicateFile(self.pane)()
				self.assertEqual(b'original\x00\xffpayload', self.source.read_bytes())
				self.assertEqual(b'keep' if answer == NO else self.source.read_bytes(), destination.read_bytes())
				confirm.assert_called_once()

	def test_duplicate_cannot_overwrite_its_source(self):
		from core.commands import DuplicateFile
		for name in ('report.txt', 'REPORT.TXT'):
			with self.subTest(name=name), patch('fman.Task.show_alert') as alert:
				self.show_prompt.return_value = (name, True)
				DuplicateFile(self.pane)()
				alert.assert_called_once()
				self.assertEqual(b'original\x00\xffpayload', self.source.read_bytes())
				self.assertEqual([self.source], list(self.root.iterdir()))

	def test_duplicate_cancellation_before_transfer_creates_nothing(self):
		from core.commands import DuplicateFile
		from fman import Task
		self.show_prompt.return_value = ('copy.txt', True)
		with patch('fman.Task.check_canceled', side_effect=Task.Canceled), self.assertRaises(Task.Canceled):
			DuplicateFile(self.pane)()
		self.assertEqual(b'original\x00\xffpayload', self.source.read_bytes())
		self.assertEqual([self.source], list(self.root.iterdir()))

	def test_pack_here_writes_real_zip_with_exact_selection(self):
		from core.commands import PackHere
		from zipfile import ZipFile
		second = self.root / 'second.txt'
		second.write_bytes(b'second')
		self.pane.get_selected_files.return_value = [as_url(self.source), as_url(second)]
		self.pane.get_file_under_cursor.return_value = as_url(self.root / 'unselected.txt')
		self.show_prompt.return_value = ('packed.zip', True)
		PackHere(self.pane)()
		with ZipFile(self.root / 'packed.zip') as archive:
			self.assertEqual({'report.txt', 'second.txt'}, set(archive.namelist()))
			self.assertEqual(self.source.read_bytes(), archive.read('report.txt'))
			self.assertEqual(second.read_bytes(), archive.read('second.txt'))
		self.assertEqual(b'original\x00\xffpayload', self.source.read_bytes())
		self.assertEqual(b'second', second.read_bytes())
		self.show_alert.assert_not_called()

class DeleteTaskTest(TestCase):
	def test_continue_answers_use_task_alert(self):
		from core.commands import _Delete
		from fman import YES_TO_ALL
		for answer, expected_runs, expected_alerts in ((NO, 1, 1), (YES, 3, 3), (YES_TO_ALL, 3, 1)):
			with self.subTest(answer=answer):
				prepare = Mock(side_effect=AssertionError('Unexpected filesystem access'))
				task = _Delete(['file://C:/first', 'file://C:/second', 'file://C:/third'], prepare)
				task._tasks = [Mock(), Mock(), Mock()]
				for child in task._tasks:
					child.get_title.return_value = 'Deleting a file'
				with patch.object(task, '_gather_tasks'), patch.object(task, 'check_canceled'), \
					patch.object(task, 'run', side_effect=PermissionError(13, 'denied')) as run, \
					patch.object(task, 'show_alert', return_value=answer) as alert, \
					patch('core.commands.show_alert', side_effect=AssertionError('Bypassed task alert')):
					task()
				self.assertEqual(expected_runs, run.call_count)
				self.assertEqual(expected_alerts, alert.call_count)
				alert.assert_any_call(
					'Error deleting a file: denied. Do you want to continue?',
					YES | NO | YES_TO_ALL, YES
				)
				if answer == YES:
					self.assertEqual(call('Error deleting a file: denied.'), alert.call_args_list[-1])
				prepare.assert_not_called()
	def test_missing_file_does_not_prompt_or_stop(self):
		from core.commands import _Delete
		task = _Delete(['file://C:/first', 'file://C:/second'], Mock())
		task._tasks = [Mock(), Mock()]
		with patch.object(task, '_gather_tasks'), patch.object(task, 'check_canceled'), \
			patch.object(task, 'run', side_effect=[FileNotFoundError(), None]) as run, \
			patch.object(task, 'show_alert') as alert, patch('core.commands.show_alert') as global_alert:
			task()
		self.assertEqual(2, run.call_count)
		alert.assert_not_called()
		global_alert.assert_not_called()
	def test_trash_unsupported_refuses_without_permanent_delete(self):
		from core.commands import MoveToTrash
		urls = ['file://C:/archive.zip', 'zip://C:/archive.zip/report.txt']
		local_task = Mock()
		def prepare_trash(url):
			if url.startswith('zip://'):
				raise NotImplementedError()
			return [local_task]
		with patch('core.commands.show_alert', return_value=YES), \
			patch('core.commands.submit_task') as submit, \
			patch('core.commands.prepare_trash', side_effect=prepare_trash), \
			patch('core.commands.prepare_delete', side_effect=AssertionError('Permanent delete fallback')):
			MoveToTrash(Mock())(urls=urls)
			task = submit.call_args.args[0]
			with patch.object(task, 'run') as run, patch.object(task, 'show_alert') as alert:
				task()
		run.assert_not_called()
		alert.assert_called_once_with(
			'The Recycle Bin is not available in zip://. Nothing was deleted. '
			'Use Delete permanently instead.'
		)
	def test_read_only_file_system_explains_the_refusal(self):
		from core.commands import _Delete
		from core.fs.zip import READ_ONLY_MESSAGE
		from io import UnsupportedOperation
		task = _Delete(['zip://C:/archive.zip/report.txt'], Mock(side_effect=UnsupportedOperation(READ_ONLY_MESSAGE)))
		with patch.object(task, 'run') as run, patch.object(task, 'show_alert') as alert:
			task()
		run.assert_not_called()
		alert.assert_called_once_with(READ_ONLY_MESSAGE)

class GoUpTest(TestCase):
	def test_drive_roots_open_drives_and_select_previous_drive(self):
		from core.commands import GoUp
		for root in ('file://C:', 'file://D:', 'file://C:/', 'file://z:'):
			with self.subTest(root=root):
				pane = Mock()
				# Go Up starts where a navigation still loading goes (Done/FSPaneArch007.md).
				pane._target_location.return_value = root
				pane.get_path.return_value = 'drives://'
				GoUp(pane)()
				self.assertEqual('drives://', pane.set_path.call_args.args[0])
				pane.set_path.call_args.args[1]()
				pane.place_cursor_at.assert_called_once_with('drives://' + root[7:].rstrip('/').upper())
				pane.move_cursor_home.assert_not_called()

	def test_parent_navigation_keeps_child_and_archive_cursor_targets(self):
		from core.commands import go_up
		for before, requested, after, cursor in (
			('file://C:/folder', 'file://C:', 'file://C:', 'file://C:/folder'),
			('zip://C:/archive.zip', 'zip://C:', 'file://C:', 'file://C:/archive.zip'),
			('file:////server/share/folder', 'file:////server/share',
				'file:////server/share', 'file:////server/share/folder'),
		):
			with self.subTest(before=before):
				pane = Mock()
				pane.get_path.side_effect = [before, after]
				go_up(pane)
				self.assertEqual(requested, pane.set_path.call_args.args[0])
				pane.set_path.call_args.args[1]()
				pane.place_cursor_at.assert_called_once_with(cursor)

	def test_drive_list_root_keeps_current_cursor(self):
		from core.commands import go_up
		pane = Mock()
		pane.get_path.return_value = 'drives://'
		go_up(pane)
		self.assertEqual('drives://', pane.set_path.call_args.args[0])
		pane.set_path.call_args.args[1]()
		pane.place_cursor_at.assert_not_called()
		pane.move_cursor_home.assert_not_called()

	def test_missing_previous_drive_falls_back_to_first_row(self):
		from core.commands import go_up
		pane = Mock()
		pane.get_path.side_effect = ['file://D:', 'drives://']
		pane.place_cursor_at.side_effect = ValueError('Drive no longer listed')
		go_up(pane)
		self.assertEqual('drives://', pane.set_path.call_args.args[0])
		pane.set_path.call_args.args[1]()
		pane.move_cursor_home.assert_called_once_with()


class CommandCleanupTest(TestCase):
	def test_clipboard_text_and_messages(self):
		from core.commands import CopyFilePath
		pane = Mock()
		pane.get_path.return_value = 'file://C:/folder'
		for files in ([], ['file://C:/one'], ['file://C:/one', 'file://C:/two']):
			with self.subTest(files=files):
				command = CopyFilePath(pane)
				with patch.object(command, 'get_chosen_files', return_value=files), \
					patch('core.commands.clipboard.clear') as clear, \
					patch('core.commands.clipboard.set_text') as set_text, \
					patch('core.commands.show_status_message') as status:
					command()
				paths = [as_human_readable(url) for url in files or ['file://C:/folder']]
				clear.assert_called_once_with()
				set_text.assert_called_once_with('\n'.join(paths))
				message = 'Copied ' + paths[0]
				if len(paths) == 2:
					message += ' and 1 other path'
				status.assert_called_once_with(message + ' to the clipboard', timeout_secs=3)
	def test_recycle_bin_message_is_unchanged(self):
		from core.commands import MoveToTrash
		with patch('core.commands.show_alert', return_value=NO) as alert, \
			patch('core.commands.submit_task') as submit:
			MoveToTrash(Mock())(urls=['file://C:/report.txt'])
		alert.assert_called_once_with(
			'Do you really want to move report.txt to the Recycle Bin?', YES | NO, YES
		)
		submit.assert_not_called()
	def test_explorer_message_and_local_path_are_unchanged(self):
		from core.commands import OpenNativeFileManager
		pane = Mock()
		for path in ('zip://C:/archive.zip', 'file://C:/folder'):
			with self.subTest(path=path):
				pane.get_path.return_value = path
				with patch('core.commands.show_alert') as alert, \
					patch('core.commands.open_native_file_manager') as launch:
					OpenNativeFileManager(pane)()
				if path.startswith('zip://'):
					alert.assert_called_once_with('Cannot open Explorer in zip://')
					launch.assert_not_called()
				else:
					alert.assert_not_called()
					launch.assert_called_once_with(as_human_readable(path))
	def test_go_up_keeps_missing_parent_handling(self):
		from core.commands import go_up
		pane = Mock()
		pane.get_path.return_value = 'file://C:/folder'
		pane.set_path.side_effect = FileNotFoundError()
		go_up(pane)
		self.assertEqual('file://C:', pane.set_path.call_args.args[0])
		pane.place_cursor_at.assert_not_called()
		pane.move_cursor_home.assert_not_called()

class CopyItemTextTest(TestCase):
	def test_single_file_folder_and_provider_text(self):
		from core.commands import CopyFileName, CopyFilePath
		for url, name, path in (
			('file://C:/folder/report.tar.gz', 'report.tar.gz', 'C:\\folder\\report.tar.gz'),
			('file://C:/folder/Project notes', 'Project notes', 'C:\\folder\\Project notes'),
			('file://C:/folder/caf\u00e9.txt', 'caf\u00e9.txt', 'C:\\folder\\caf\u00e9.txt'),
			('file:////server/share/Folder', 'Folder', '\\\\server\\share\\Folder'),
			('zip://C:/archive.zip/folder/item.txt', 'item.txt', 'zip://C:/archive.zip/folder/item.txt'),
		):
			for command_type, text in ((CopyFileName, name), (CopyFilePath, path)):
				with self.subTest(url=url, command=command_type.__name__):
					pane = Mock()
					pane.get_selected_files.return_value = [url]
					pane.get_file_under_cursor.return_value = 'file://C:/other'
					command = command_type(pane)
					with patch('core.commands.clipboard.clear') as clear, \
						patch('core.commands.clipboard.set_text') as set_text, \
						patch('core.commands.show_status_message') as status:
						self.assertTrue(command.is_visible())
						command()
					clear.assert_called_once_with()
					set_text.assert_called_once_with(text)
					status.assert_called_once_with('Copied %s to the clipboard' % path, timeout_secs=3)
					pane.get_path.assert_not_called()
	def test_cursor_multiple_items_and_empty_selection(self):
		from core.commands import CopyFileName, CopyFilePath
		for command_type in (CopyFileName, CopyFilePath):
			for selected, cursor, name_text, path_text in (
				([], 'file://C:/folder', 'folder', 'C:\\folder'),
				([], None, None, 'C:\\current'),
				(['file://C:/one', 'file://C:/two'], 'file://C:/one', 'one\ntwo', 'C:\\one\nC:\\two'),
			):
				with self.subTest(command=command_type.__name__, selected=selected, cursor=cursor):
					pane = Mock()
					pane.get_selected_files.return_value = selected
					pane.get_file_under_cursor.return_value = cursor
					pane.get_path.return_value = 'file://C:/current'
					text = name_text if command_type is CopyFileName else path_text
					command = command_type(pane)
					with patch('core.commands.clipboard.clear') as clear, \
						patch('core.commands.clipboard.set_text') as set_text, \
						patch('core.commands.show_status_message') as status:
						self.assertEqual(text is not None, command.is_visible())
						command()
					if text is not None:
						clear.assert_called_once_with()
						set_text.assert_called_once_with(text)
					else:
						clear.assert_not_called()
						set_text.assert_not_called()
						status.assert_not_called()
					if text == 'C:\\current':
						pane.get_path.assert_called_once_with()
					else:
						pane.get_path.assert_not_called()
	def test_removed_path_command_is_not_exported(self):
		import core
		from core import commands
		self.assertFalse(hasattr(commands, 'CopyPathsToClipboard'))
		self.assertFalse(hasattr(core, 'CopyPathsToClipboard'))
	def test_execution_rechecks_selection(self):
		from core.commands import CopyFileName, CopyFilePath
		for command_type in (CopyFileName, CopyFilePath):
			pane = Mock()
			pane.get_selected_files.return_value = ['file://C:/one']
			command = command_type(pane)
			self.assertTrue(command.is_visible())
			pane.get_selected_files.return_value = ['file://C:/one', 'file://C:/two']
			with patch('core.commands.clipboard.clear') as clear, \
				patch('core.commands.clipboard.set_text') as set_text, patch('core.commands.show_status_message'):
				command()
			clear.assert_called_once_with()
			set_text.assert_called_once_with('one\ntwo' if command_type is CopyFileName else 'C:\\one\nC:\\two')

class ExternalAppConfigurationTest(TestCase):
	def test_edit_app_uses_windows_picker_and_keeps_associations(self):
		from core import commands
		apps = {'Old': 'C:/old.exe'}
		associations = {'.txt': {'Old': 3}}
		with patch.object(commands, '_load_apps', return_value=apps), \
			patch.object(commands, '_load_file_associations', return_value=associations), \
			patch.object(commands, 'show_prompt', return_value=('New', True)), \
			patch.object(commands, 'show_file_open_dialog', return_value='C:/new.exe') as picker, \
			patch.object(commands, '_save_apps') as save_apps, \
			patch.object(commands, '_save_file_associations') as save_associations, \
			patch.object(commands, 'show_alert'):
			commands.EditApp(['C:/sample.txt']).on_selected('Old')
		picker.assert_called_once_with('Pick an executable', 'C:/old.exe', 'Applications (*.exe)')
		self.assertEqual({'New': 'C:/new.exe'}, apps)
		self.assertEqual({'.txt': {'New': 3}}, associations)
		save_apps.assert_called_once_with()
		save_associations.assert_called_once_with()

	def test_terminal_and_explorer_keep_settings_and_missing_configuration_alerts(self):
		from core import os_
		for name, command in (('terminal', os_.open_terminal_in_directory), ('native_file_manager', os_.open_native_file_manager)):
			with self.subTest(name=name), patch.object(os_, 'load_settings', return_value={}), \
				patch.object(os_, 'Popen') as process, patch.object(os_, 'show_alert') as alert:
				command('C:/fixture')
				process.assert_not_called()
				self.assertIn('AppSettings.yaml', alert.call_args.args[0])
			with patch.object(os_, 'load_settings', return_value={name: {'args': ['app.exe', '{curr_dir}']}}), \
				patch.object(os_, 'Popen') as process:
				command('C:/fixture')
				process.assert_called_once_with(args=['app.exe', 'C:/fixture'])

	def test_terminal_opens_in_the_native_folder(self):
		from core import commands
		for location, expected in (('file://C:', 'C:\\'), ('file:////server/share/dir', '\\\\server\\share\\dir')):
			with self.subTest(location=location), patch.object(commands, 'open_terminal_in_directory') as terminal:
				pane = Mock()
				pane.get_path.return_value = location
				commands.OpenTerminal(pane)()
				terminal.assert_called_once_with(expected)

	def test_enter_without_a_matching_item_cancels(self):
		from core import commands
		apps, associations = {'App': 'C:/app.exe'}, {}
		with patch.object(commands, 'show_quicksearch', return_value=('typo', None)), \
			patch.object(commands, '_load_apps', return_value=apps), \
			patch.object(commands, '_load_file_associations', return_value=associations), \
			patch.object(commands, '_save_apps') as save_apps, \
			patch.object(commands, '_save_file_associations') as save_associations, \
			patch.object(commands, 'show_alert'), patch.object(commands, 'show_prompt', return_value=('', False)):
			for screen in (commands.ShowAppsForOpening, commands.EditApp, commands.RemoveApp):
				with self.subTest(screen=screen.__name__):
					screen(['C:/sample.txt']).show()
			pane = Mock()
			pane.get_columns.return_value = ['core.Name', 'core.Size']
			pane.get_sort_column.return_value = ('core.Name', True)
			commands.SortByColumn(pane)()
		self.assertEqual(({'App': 'C:/app.exe'}, {}), (apps, associations))
		save_apps.assert_not_called()
		save_associations.assert_not_called()
		pane.set_sort_column.assert_not_called()


class LiveRefreshSettingTest(TestCase):
	def setUp(self):
		from fman.impl.plugins.config import Config
		from tempfile import TemporaryDirectory
		from time import sleep
		directory = TemporaryDirectory()
		self.addCleanup(directory.cleanup)
		self.config = Config()
		self.config.add_dir(directory.name)
		self.config.save_json('AppSettings.yaml', {'quickview_table_max_file_mb': 512})
		def slow_save(name, value=None):
			sleep(.05) # Widens the read-modify-save window a missing lock would lose
			self.config.save_json(name, value)
		self.save = Mock(side_effect=slow_save)
		patcher = patch('fman.impl.model.file_watcher._load_settings',
			side_effect=lambda: self.config.load_json('AppSettings.yaml', {}))
		patcher.start()
		self.addCleanup(patcher.stop)
		for target in ('fman.load_settings', 'core.commands.load_settings', 'core.text_editor.load_settings'):
			patcher = patch(target, side_effect=self.config.load_json)
			patcher.start()
			self.addCleanup(patcher.stop)
		for target in ('fman.save_settings', 'core.commands.save_settings', 'core.text_editor.save_settings'):
			patcher = patch(target, self.save)
			patcher.start()
			self.addCleanup(patcher.stop)

	def stored(self):
		return self.config.load_json('AppSettings.yaml')

	def test_toggle_saves_setting_and_keeps_other_keys(self):
		from core.commands import ToggleLiveRefreshDuringFileOperations
		for expected, status in ((False, 'Off'), (True, 'On')):
			with self.subTest(expected=expected), patch('core.commands.show_status_message') as message:
				ToggleLiveRefreshDuringFileOperations(Mock())()
				self.assertEqual({'quickview_table_max_file_mb': 512,
					'live_refresh_during_file_operations': expected}, self.stored())
				message.assert_called_once_with('Live refresh during file operations: ' + status, timeout_secs=5)

	def test_save_failure_alerts_and_keeps_setting(self):
		from core.commands import ToggleLiveRefreshDuringFileOperations
		self.save.side_effect = OSError('read-only')
		with patch('core.commands.show_alert') as alert, patch('core.commands.show_status_message') as message:
			ToggleLiveRefreshDuringFileOperations(Mock())()
		alert.assert_called_once_with('read-only')
		message.assert_not_called()
		self.assertEqual({'quickview_table_max_file_mb': 512}, self.stored())

	def test_concurrent_core_settings_writers_keep_every_update(self):
		import sys
		from core import comparator, text_editor
		from core.commands import ToggleLiveRefreshDuringFileOperations
		from fman.impl.quick_view_csv import save_table_preset
		from fman.ui import settings_resource
		from threading import Thread
		self.assertIs(settings_resource('AppSettings.yaml').lock, comparator._settings_lock)
		toggle = lambda: ToggleLiveRefreshDuringFileOperations(Mock())()
		editor = lambda: text_editor.configure('editor')
		with patch('core.commands.show_status_message'), \
			patch.object(text_editor, 'show_quicksearch', return_value=('', 'Notepad++')), \
			patch.object(text_editor, 'show_file_open_dialog', return_value=sys.executable), \
			patch.object(text_editor, 'show_status_message'), patch.object(text_editor, 'show_alert') as alert:
			threads = [Thread(target=target) for target in (toggle, toggle, editor, lambda: save_table_preset(1024))]
			for thread in threads:
				thread.start()
			for thread in threads:
				thread.join(10)
		alert.assert_not_called()
		stored = self.stored()
		self.assertTrue(stored['live_refresh_during_file_operations'])
		self.assertEqual(1024, stored['quickview_table_max_file_mb'])
		self.assertEqual(sys.executable, stored['editor']['executable'])


class EditSettingsTest(TestCase):
	def setUp(self):
		from tempfile import TemporaryDirectory
		directory = TemporaryDirectory()
		self.addCleanup(directory.cleanup)
		self.root = directory.name
		self.path = os.path.join(self.root, 'AppSettings.yaml')
		for target, kwargs in (('core.commands.DATA_DIRECTORY', dict(new=self.root)),
				('core.commands.show_alert', {}), ('core.commands.show_status_message', {}),
				('core.text_editor.open_file', dict(return_value=True)),
				('core.text_editor._load_settings', dict(return_value={'editor': {'executable': 'editor.exe'}}))):
			patcher = patch(target, **kwargs)
			setattr(self, target.rsplit('.', 1)[1], patcher.start())
			self.addCleanup(patcher.stop)

	def run_command(self):
		from core.commands import EditSettings
		EditSettings(Mock())()

	def test_creates_commented_template_and_opens_it_in_the_editor(self):
		self.run_command()
		with open(self.path, encoding='utf-8') as file:
			text = file.read()
		self.assertIsNone(yaml.safe_load(text), 'The template must only contain comments')
		self.assertIn('# live_refresh_during_file_operations: true', text)
		self.assertIn('\n# false: panes refresh once', text)
		self.open_file.assert_called_once_with(as_url(self.path), 'editor')
		self.show_alert.assert_not_called()
		self.assertIn('Restart', self.show_status_message.call_args.args[0])

	def test_existing_file_is_kept(self):
		with open(self.path, 'w', encoding='utf-8') as file:
			file.write('live_refresh_during_file_operations: false\n')
		self.run_command()
		with open(self.path, encoding='utf-8') as file:
			self.assertEqual('live_refresh_during_file_operations: false\n', file.read())
		self.open_file.assert_called_once_with(as_url(self.path), 'editor')

	def test_without_editor_alerts_and_creates_nothing(self):
		self._load_settings.return_value = {}
		self.run_command()
		self.assertIn('Set text editor', self.show_alert.call_args.args[0])
		self.assertFalse(os.path.exists(self.path))
		self.open_file.assert_not_called()

	def test_failed_launch_shows_no_restart_hint(self):
		self.open_file.return_value = None
		self.run_command()
		self.show_status_message.assert_not_called()

	def test_create_failure_alerts(self):
		with patch('builtins.open', side_effect=PermissionError('denied')):
			self.run_command()
		self.assertIn('denied', self.show_alert.call_args.args[0])
		self.open_file.assert_not_called()

	def test_updates_missing_template_defaults_without_opening_an_editor(self):
		from core.commands import UpdateSettingsFileTemplate
		self.assertEqual('update_settings_file_template', _get_command_name(UpdateSettingsFileTemplate))
		self.assertEqual(('Update settings file template',), UpdateSettingsFileTemplate.aliases)
		self.assertEqual('Settings', UpdateSettingsFileTemplate.category)
		original = '# My settings\nlive_refresh_during_file_operations: false  # Keep off\n'
		with open(self.path, 'w', encoding='utf-8') as file:
			file.write(original)
		self._load_settings.return_value = {}
		UpdateSettingsFileTemplate(Mock())()
		with open(self.path, encoding='utf-8') as file:
			updated = file.read()
		self.assertTrue(updated.startswith(original))
		self.assertIn('# quickview_table_max_file_mb: 2048', updated)
		self.assertEqual(yaml.safe_load(original), yaml.safe_load(updated))
		self.open_file.assert_not_called()
		self.show_alert.assert_not_called()
		UpdateSettingsFileTemplate(Mock())()
		self.show_status_message.assert_called_with('Settings file template is already up to date.', timeout_secs=5)
		with open(self.path, encoding='utf-8') as file:
			self.assertEqual(updated, file.read())


class AboutTest(TestCase):
	def test_includes_the_zen_and_opens_the_about_window(self):
		self.assertEqual(('About', f'Zen of {APP_NAME}'), About.aliases)
		self.assertEqual('Application', About.category)
		with patch('core.commands._show_about') as show:
			About(Mock())()
		show.assert_called_once_with()
		import core.commands
		self.assertFalse(hasattr(core.commands, 'ZenOfFman'))

class CommandPaletteHistoryTest(TestCase):
	def setUp(self):
		from fman.impl.plugins.config import Config
		from fman.ui import Resource
		from pathlib import Path
		from tempfile import TemporaryDirectory
		self.temporary = TemporaryDirectory()
		self.addCleanup(self.temporary.cleanup)
		self.root = Path(self.temporary.name)
		self.config = Config()
		self.config.add_dir(str(self.root))
		self.history_path = self.root / 'Command Palette History.json'
		self.resource = Resource()
		self.load_patch = patch('core.commands.load_json', side_effect=self.config.load_json)
		self.load_patch.start()
		self.addCleanup(self.load_patch.stop)
		resource_patch = patch('fman.ui.settings_resource', return_value=self.resource)
		resource_patch.start()
		self.addCleanup(resource_patch.stop)
	def test_record_eviction_and_dict_identity(self):
		document = self.config.load_json(_COMMAND_PALETTE_HISTORY, default={'other': True})
		for name in ('first', 'second', 'third', 'fourth', 'second'):
			_recent_commands(executed=('pane', name))
		self.assertEqual((('pane', 'second'), ('pane', 'fourth'), ('pane', 'third')), _recent_commands())
		self.assertIs(document, self.config.load_json(_COMMAND_PALETTE_HISTORY))
		self.assertTrue(document['other'])
		self.assertFalse(self.history_path.exists())
	def test_quit_restart_round_trip_without_session_writes(self):
		from fman.impl.plugins.config import Config
		_recent_commands(executed=('application', 'quit'))
		self.assertEqual([], list(self.root.iterdir()))
		self.config.on_quit()
		restarted = Config()
		restarted.add_dir(str(self.root))
		with patch('core.commands.load_json', side_effect=restarted.load_json):
			self.assertEqual((('application', 'quit'),), _recent_commands())
	def test_invalid_files_use_shared_fallback_without_overwriting(self):
		from fman.impl.plugins.config import Config
		for contents in ('{', 'null', '[]', '42', '"history"'):
			with self.subTest(contents=contents):
				self.history_path.write_text(contents, encoding='utf-8')
				config = Config()
				config.add_dir(str(self.root))
				with patch('core.commands.load_json', side_effect=config.load_json):
					_recent_commands(executed=('pane', 'copy'))
					self.assertEqual((('pane', 'copy'),), _recent_commands())
				self.assertNotIn(_COMMAND_PALETTE_HISTORY, config._save_on_quit)
				config.on_quit()
				self.assertEqual(contents, self.history_path.read_text(encoding='utf-8'))
	def test_read_errors_use_fallback(self):
		with patch('core.commands.load_json', side_effect=PermissionError):
			self.assertEqual((('pane', 'copy'),), _recent_commands(executed=('pane', 'copy')))
			self.assertEqual((('pane', 'copy'),), _recent_commands())
	def test_fallback_survives_command_module_reload(self):
		from subprocess import run
		from textwrap import dedent
		import sys
		script = dedent('''\
			import core.commands as commands
			from fman.ui import settings_resource
			from importlib import reload
			from unittest.mock import patch
			resource = settings_resource(commands._COMMAND_PALETTE_HISTORY)
			with patch('core.commands.load_json', side_effect=PermissionError):
				commands._recent_commands(executed=('pane', 'copy'))
			reload(commands)
			assert settings_resource(commands._COMMAND_PALETTE_HISTORY) is resource
			with patch('core.commands.load_json', side_effect=PermissionError):
				assert commands._recent_commands() == (('pane', 'copy'),)
		''')
		result = run([sys.executable, '-c', script], capture_output=True, text=True)
		self.assertEqual(0, result.returncode, result.stdout + result.stderr)
	def test_valid_history_retains_dict_on_config_reload(self):
		_recent_commands(executed=('pane', 'copy'))
		self.config.on_quit()
		document = self.config.load_json(_COMMAND_PALETTE_HISTORY)
		self.config.add_dir(str(self.root / 'another_plugin'))
		self.assertIs(document, self.config.load_json(_COMMAND_PALETTE_HISTORY))
		self.assertEqual((('pane', 'copy'),), _recent_commands())
	def test_unsaved_history_survives_plugin_reload_and_quit(self):
		from core.commands import ReloadPlugins
		_recent_commands(executed=('pane', 'copy'))
		self.config.on_quit()
		before = self.history_path.read_bytes()
		_recent_commands(executed=('pane', 'paste'))
		plugin = str(self.root)
		with patch('core.commands._get_plugins', return_value=[plugin]), \
			patch('core.commands.PreservePanePaths'), \
			patch('core.commands.unload_plugin', side_effect=self.config.remove_dir), \
			patch('core.commands.load_plugin', side_effect=self.config.add_dir), \
			patch('core.commands.show_status_message'):
			ReloadPlugins(Mock())()
		self.assertEqual(before, self.history_path.read_bytes())
		self.config.on_quit()
		self.assertEqual([
			{'kind': 'pane', 'name': 'paste'}, {'kind': 'pane', 'name': 'copy'}
		], json.loads(self.history_path.read_text(encoding='utf-8'))['recent'])
	def test_normalize_before_display_and_preserve_scopes(self):
		entries = [None, 'legacy', {}, {'kind': 'pane', 'name': ''},
			{'kind': 'pane', 'name': ' '}, {'kind': [], 'name': 'bad'},
			{'kind': 'pane', 'name': 'x' * 257}]
		entries += [{'kind': 'pane', 'name': 'same'}] * 10
		entries += [{'kind': 'application', 'name': 'same'},
			{'kind': 'pane', 'name': 'third'}, {'kind': 'pane', 'name': 'fourth'}]
		self.history_path.write_text(json.dumps({'recent': entries}), encoding='utf-8')
		self.assertEqual((('pane', 'same'), ('application', 'same'), ('pane', 'third')), _recent_commands())
	def test_bounds_input_scan(self):
		self.history_path.write_text(json.dumps({'recent': [None] * 256 + [
			{'kind': 'pane', 'name': 'beyond_bound'}]}), encoding='utf-8')
		self.assertEqual((), _recent_commands())
	def test_wrong_recent_value_resets_in_valid_dict(self):
		for value in (None, 'text', {}, 3):
			with self.subTest(value=value):
				document = self.config.load_json(_COMMAND_PALETTE_HISTORY, default={})
				document['recent'] = value
				self.assertEqual((), _recent_commands())
				self.assertEqual([], document['recent'])
	def test_prune_missing_registry_entries(self):
		_recent_commands(executed=('pane', 'missing'))
		_recent_commands(executed=('pane', 'hidden_but_registered'))
		self.assertEqual((('pane', 'hidden_but_registered'),),
			_recent_commands(registered={('pane', 'hidden_but_registered')}))
	def test_concurrent_record_and_prune(self):
		from concurrent.futures import ThreadPoolExecutor
		identities = tuple(('pane', name) for name in ('first', 'second', 'third'))
		with ThreadPoolExecutor(max_workers=4) as workers:
			futures = [workers.submit(_recent_commands, registered=set(identities), executed=identity)
				for identity in identities for repeat in range(20)]
			for future in futures:
				self.assertLessEqual(len(future.result()), 3)
		self.assertEqual(set(identities), set(_recent_commands()))

class CommandPaletteRecentTest(TestCase):
	def setUp(self):
		from fman.ui import Resource
		self.document = {'recent': []}
		self.bindings = [{'keys': ['Ctrl+A'], 'command': 'alpha'}]
		self.pane = Mock()
		self.aliases = {'alpha': ['Alpha'], 'beta': ['Beta'], 'files': ['Find files', 'Search files']}
		self.app_aliases = {'exit': ['Exit']}
		self.categories = {}
		self.pane.get_commands.side_effect = lambda: list(self.aliases)
		self.pane.is_command_visible.return_value = True
		self.pane.get_command_aliases.side_effect = self.aliases.__getitem__
		self.pane.get_command_category.side_effect = lambda name: self.categories.get(name, '')
		patches = [
			patch('core.commands.load_json', return_value=self.document),
			patch('core.commands.load_settings', side_effect=lambda name, **kwargs: self.bindings),
			patch('core.commands.get_application_commands', side_effect=lambda: list(self.app_aliases)),
			patch('core.commands.get_application_command_aliases', side_effect=self.app_aliases.__getitem__),
			patch('core.commands.get_application_command_category', side_effect=lambda name: self.categories.get(name, '')),
			patch('fman.ui.settings_resource', return_value=Resource())
		]
		for patcher in patches:
			patcher.start()
			self.addCleanup(patcher.stop)
		self.palette = CommandPalette(self.pane)
	def test_item_labels_and_direct_path_shortcut(self):
		from core.commands import CopyFileName, CopyFilePath, DuplicateFile
		from fman.impl.plugins.command_registry import _get_default_aliases
		self.aliases.clear()
		for command in (CopyFileName, CopyFilePath, DuplicateFile):
			self.aliases[_get_command_name(command)] = getattr(command, 'aliases', _get_default_aliases(command))
		self.bindings[:] = [
			{'keys': ['F11'], 'command': 'copy_file_path'},
			{'keys': ['Shift+F11'], 'command': 'copy_file_name'},
		]
		items = {item.title: item for item in self.open()}
		self.assertIn('Duplicate item', items)
		self.assertEqual('Shift+F11', items['Copy item(s) name'].hint)
		self.assertEqual('F11', items['Copy item(s) path'].hint)
		for old_title in ('Create a duplicate file', 'Copy file name', 'Copy file path', 'Copy paths to clipboard'):
			self.assertNotIn(old_title, items)
		items['Copy item(s) path'].value()
		self.pane.run_command.assert_called_once_with('copy_file_path')
		self.seed(('pane', 'copy_paths_to_clipboard'), ('pane', 'copy_file_path'))
		self.assertEqual(['Copy item(s) path'], [item.title for item in self.open('path')])
		self.bindings[0]['keys'] = ['Ctrl+F11']
		self.assertEqual('Ctrl+F11 \u00b7 Recent', self.open('path')[0].hint)
		self.bindings.append({'keys': ['Alt+F11'], 'command': 'copy_file_path'})
		self.assertEqual('Ctrl+F11, Alt+F11 \u00b7 Recent', self.open('path')[0].hint)
		self.pane.is_command_visible.side_effect = lambda name: name != 'copy_file_path'
		self.assertEqual([], self.open('path'))
	def test_removed_path_command_is_pruned_from_history(self):
		self.aliases.clear()
		self.aliases['copy_file_path'] = ['Copy item(s) path']
		self.seed(('pane', 'copy_paths_to_clipboard'))
		self.assertEqual(['Copy item(s) path'], [item.title for item in self.open('path')])
		self.assertEqual((), _recent_commands())
	def seed(self, *identities):
		self.document['recent'] = [{'kind': kind, 'name': name} for kind, name in identities]
	def test_roadmap_synonyms_match_once_dispatch_and_keep_identity(self):
		from core.commands import UnpackArchive
		from core.quick_view import ToggleQuickView
		from favorites import ShowFavorites
		for name, command, synonym in (('show_favorites', ShowFavorites, 'Bookmarks'),
			('unpack_archive', UnpackArchive, 'Extract archive'), ('toggle_quick_view', ToggleQuickView, 'Preview')):
			with self.subTest(command=name):
				self.aliases = {name: command.aliases}
				self.pane.get_command_aliases.side_effect = self.aliases.__getitem__
				self.seed()
				items = self.open(synonym)
				self.assertEqual([synonym], [item.title for item in items])
				self.open(synonym, (synonym, items[0].value))
				self.pane.run_command.assert_called_with(name)
				self.assertEqual((('pane', name),), _recent_commands())
				self.assertEqual(1, [item.title for item in self.open('')].count(command.aliases[0]))
	def open(self, query='', result=None):
		items = []
		def show(provider, **kwargs):
			items.extend(provider(query))
			return result
		with patch('core.commands.show_quicksearch', side_effect=show):
			self.palette()
		return items
	def test_empty_query_sorts_by_label_with_hints_and_no_highlights(self):
		items = self.open()
		self.assertEqual(['Alpha', 'Beta', 'Exit', 'Find files'], [item.title for item in items])
		self.assertEqual(['Ctrl+A', '', '', ''], [item.hint for item in items])
		self.assertTrue(all(not item.highlight for item in items))
	def test_category_labels_group_and_rank_after_title_matches(self):
		self.categories.update({'alpha': 'File', 'files': 'Search', 'exit': 'Application'})
		self.assertEqual(['Application: Exit', 'Beta', 'File: Alpha', 'Search: Find files'],
			[item.title for item in self.open()])
		items = self.open('fi')
		self.assertEqual([('Search: Find files', [8, 9]), ('File: Alpha', [0, 1])],
			[(item.title, item.highlight) for item in items])
		self.assertEqual('Ctrl+A', items[1].hint)
		self.assertEqual(['File: Alpha'], [item.title for item in self.open('file:')])
		self.seed(('pane', 'alpha'))
		self.assertEqual(['File: Alpha', 'Search: Find files'], [item.title for item in self.open('fi')])
	def test_best_alias_wins_over_first_matching_alias(self):
		self.aliases.clear()
		self.aliases['copy'] = ['Recolor', 'Copy']
		self.categories['copy'] = 'File'
		items = self.open('co')
		self.assertEqual([('File: Copy', [6, 7])], [(item.title, item.highlight) for item in items])
	def test_unicode_category_highlights_use_title_utf16_positions(self):
		self.aliases.clear()
		self.app_aliases.clear()
		self.aliases.update({'turkish': ['Edit'], 'emoji': ['Edit']})
		self.categories.update({'turkish': '\u0130', 'emoji': '\U0001f527 Tools'})
		items = {item.title: item.highlight for item in self.open('i edit')}
		self.assertEqual([0, 2, 3, 4, 5, 6], items['\u0130: Edit'])
		items = {item.title: item.highlight for item in self.open('edit')}
		self.assertEqual([3, 4, 5, 6], items['\u0130: Edit'])
		self.assertEqual([10, 11, 12, 13], items['\U0001f527 Tools: Edit'])
	def test_lowercases_query_once_and_each_alias_once(self):
		class CountedText(str):
			def __new__(cls, value):
				instance = super().__new__(cls, value)
				instance.lower_calls = 0
				return instance
			def lower(self):
				self.lower_calls += 1
				return super().lower()
			def casefold(self):
				raise AssertionError('Palette must retain lower semantics')
		self.aliases['unicode'] = ['Stra\u00dfe \u00f6ffnen', '\u0130STANBUL']
		for query in ('', 'SEARCH', 'AF', 'missing', 'STRA\u00dfE', '\u0130ST'):
			with self.subTest(query=query):
				for aliases in (self.aliases, self.app_aliases):
					for name, values in aliases.items():
						aliases[name] = [CountedText(value) for value in values]
				counted_query = CountedText(query)
				items = self.palette._suggest_commands(counted_query)
				self.assertEqual(1, counted_query.lower_calls)
				for aliases in (self.aliases, self.app_aliases):
					for values in aliases.values():
						for alias in values:
							self.assertEqual(1, alias.lower_calls)
				for item in items:
					title = str(item.title)
					highlights = [matcher(title.lower(), query.lower())
						for matcher in self.palette._MATCHERS]
					first = next(value for value in highlights if value is not None)
					self.assertEqual(display_positions(title, title.lower(), first), item.highlight)

	def test_suggestion_pass_keeps_visibility_aliases_and_bindings_live(self):
		self.assertEqual(['Alpha'], [item.title for item in self.palette._suggest_commands('alpha')])
		self.pane.is_command_visible.side_effect = lambda name: name != 'alpha'
		self.assertEqual([], self.palette._suggest_commands('alpha'))
		self.pane.is_command_visible.side_effect = None
		self.aliases['alpha'] = ['Changed Alias']
		self.bindings[:] = [{'keys': ['Ctrl+Z'], 'command': 'alpha'}]
		self.assertEqual([], self.palette._suggest_commands('alpha'))
		items = self.palette._suggest_commands('changed')
		self.assertEqual([('Changed Alias', 'Ctrl+Z')], [(item.title, item.hint) for item in items])

	def test_pinned_items_have_hints_and_no_duplicates(self):
		self.seed(('pane', 'alpha'), ('pane', 'files'))
		items = self.open()
		self.assertEqual(['Alpha', 'Find files', 'Beta', 'Exit'], [item.title for item in items])
		self.assertEqual(['Ctrl+A \u00b7 Recent', 'Recent', '', ''], [item.hint for item in items])
	def test_multiple_shortcuts_retain_original_order(self):
		self.bindings.append({'keys': ['Alt+A'], 'command': 'alpha'})
		self.seed(('pane', 'alpha'))
		self.assertEqual('Ctrl+A, Alt+A \u00b7 Recent', self.open()[0].hint)
	def test_nonmatching_recent_omitted_and_matching_alias_highlight_preserved(self):
		baseline = list(self.palette._suggest_commands('search'))
		self.seed(('pane', 'alpha'), ('pane', 'files'))
		items = self.open('search')
		self.assertEqual(['Search files'], [item.title for item in items])
		self.assertEqual(baseline[0].highlight, items[0].highlight)
		self.assertEqual('Recent', items[0].hint)
	def test_tier_and_alias_precedence_unchanged(self):
		self.aliases.update({'contiguous': ['Amazing Bee'], 'fuzzy': ['Aardvark']})
		baseline = list(self.palette._suggest_commands('ab'))
		self.seed(('pane', 'alpha'))
		items = self.open('ab')
		self.assertEqual([(item.title, item.highlight) for item in baseline],
			[(item.title, item.highlight) for item in items])
	def test_records_before_execution_and_retains_query(self):
		command = CommandPaletteItem(self.pane.run_command, 'files')
		self.pane.run_command.side_effect = lambda name: self.assertEqual((('pane', 'files'),), _recent_commands())
		self.open(result=('file', command))
		self.pane.run_command.assert_called_once_with('files')
		self.assertEqual('file', self.palette._last_query)
	def test_cancelling_or_accepting_no_match_does_not_record(self):
		self.seed(('pane', 'alpha'))
		for result in (None, ('not found', None)):
			self.open(result=result)
			self.assertEqual((('pane', 'alpha'),), _recent_commands())
		self.pane.run_command.assert_not_called()
	def test_hidden_history_survives_pane_context_change(self):
		self.seed(('pane', 'alpha'))
		self.pane.is_command_visible.side_effect = lambda name: name != 'alpha'
		self.assertNotIn('Alpha', [item.title for item in self.open()])
		self.assertEqual((('pane', 'alpha'),), _recent_commands())
		self.pane.is_command_visible.side_effect = None
		self.palette = CommandPalette(self.pane)
		self.assertEqual('Alpha', self.open()[0].title)
	def test_missing_commands_are_pruned(self):
		self.seed(('pane', 'missing'), ('pane', 'alpha'))
		self.open()
		self.assertEqual((('pane', 'alpha'),), _recent_commands())
	def test_duplicate_names_keep_both_rows_and_correct_dispatch(self):
		self.app_aliases['alpha'] = ['Application Alpha']
		self.seed(('application', 'alpha'))
		with patch('core.commands.run_application_command') as run:
			items = self.open()
			self.assertEqual('Application Alpha', items[0].title)
			self.assertIn('Alpha', [item.title for item in items])
			self.open(result=('', items[0].value))
			run.assert_called_once_with('alpha')
		self.pane.run_command.assert_not_called()
		self.assertEqual((('application', 'alpha'),), _recent_commands())
	def test_empty_history_keeps_duplicate_names(self):
		self.app_aliases['alpha'] = ['Application Alpha']
		items = self.open()
		self.assertEqual(2, sum(item.value.name == 'alpha' for item in items))
	def test_cursor_restoration_uses_scoped_identity(self):
		self.app_aliases['alpha'] = ['Application Alpha']
		self.seed(('pane', 'alpha'), ('application', 'alpha'))
		self.palette._last_cmd_name = 'alpha'
		self.palette._last_cmd_kind = 'application'
		self.palette._last_query = 'alpha'
		with patch('core.commands.show_quicksearch', return_value=None) as show:
			self.palette()
		self.assertEqual(1, show.call_args.kwargs['item'])
		self.assertEqual('alpha', show.call_args.kwargs['query'])
		self.assertEqual('', self.palette._last_query)
		self.assertEqual('', self.palette._last_cmd_name)
		self.assertEqual('pane', self.palette._last_cmd_kind)
	def test_empty_query_restores_most_recent_at_zero(self):
		self.seed(('pane', 'files'))
		self.palette._last_cmd_name = 'files'
		with patch('core.commands.show_quicksearch', return_value=None) as show:
			self.palette()
		self.assertEqual(0, show.call_args.kwargs['item'])
	def test_provider_does_not_load_history(self):
		self.seed(('pane', 'alpha'))
		def show(provider, **kwargs):
			with patch('core.commands._recent_commands', side_effect=AssertionError('History on Qt')):
				self.assertTrue(list(provider('')))
				self.assertTrue(list(provider('a')))
		with patch('core.commands.show_quicksearch', side_effect=show):
			self.palette()
	def test_snapshot_stable_during_other_pane_recording(self):
		self.seed(('pane', 'alpha'))
		def show(provider, **kwargs):
			_recent_commands(executed=('pane', 'beta'))
			self.assertEqual('Alpha', list(provider(''))[0].title)
		with patch('core.commands.show_quicksearch', side_effect=show):
			self.palette()
		self.assertEqual('Beta', self.open()[0].title)

class NewEmptyFileTest(TestCase):
	def test_has_command_center_identifier_and_aliases(self):
		self.assertEqual('new_empty_file', _get_command_name(NewEmptyFile))
		self.assertEqual(
			('New file', 'Create file', 'New empty file', 'Create empty file', 'Touch'),
			NewEmptyFile.aliases
		)
	@patch('core.commands.touch')
	@patch('core.commands.exists', return_value=False)
	@patch('core.commands.show_prompt', return_value=('report.txt', True))
	@patch('core.commands.OpenWithEditor.__call__')
	def test_creates_file_and_places_cursor_without_editor(
		self, open_mock, show_prompt_mock, exists_mock, touch_mock
	):
		pane = self._create_pane()

		NewEmptyFile(pane)()

		show_prompt_mock.assert_called_once_with(
			'Enter file name to create:', '', selection_end=None
		)
		exists_mock.assert_called_once_with('file:///folder/report.txt')
		touch_mock.assert_called_once_with('file:///folder/report.txt')
		pane.place_cursor_at.assert_called_once_with(
			'file:///folder/report.txt'
		)
		open_mock.assert_not_called()
	@patch('core.commands.exists', return_value=True)
	@patch('core.commands.is_dir', return_value=False)
	@patch('core.commands.show_prompt', return_value=('', False))
	def test_suggests_file_under_cursor_and_selects_stem(
		self, show_prompt_mock, is_dir_mock, exists_mock
	):
		pane = self._create_pane()
		pane.get_file_under_cursor.return_value = \
			'file:///folder/source.tar.gz'

		NewEmptyFile(pane)()

		show_prompt_mock.assert_called_once_with(
			'Enter file name to create:', 'source.tar.gz', selection_end=6
		)
	@patch('core.commands.is_dir', return_value=True)
	@patch('core.commands.show_prompt', return_value=('', False))
	def test_directory_under_cursor_is_not_suggested(
		self, show_prompt_mock, is_dir_mock
	):
		pane = self._create_pane()
		pane.get_file_under_cursor.return_value = 'file:///folder/subfolder'

		NewEmptyFile(pane)()

		show_prompt_mock.assert_called_once_with(
			'Enter file name to create:', '', selection_end=None
		)
	@patch('core.commands.touch')
	@patch('core.commands.exists', return_value=True)
	@patch('core.commands.show_prompt', return_value=('existing.txt', True))
	def test_existing_path_is_no_op(
		self, show_prompt_mock, exists_mock, touch_mock
	):
		pane = self._create_pane()

		NewEmptyFile(pane)()

		exists_mock.assert_called_once_with('file:///folder/existing.txt')
		touch_mock.assert_not_called()
		pane.place_cursor_at.assert_not_called()
	@patch('core.commands.exists')
	@patch('core.commands.show_prompt', return_value=('', False))
	def test_cancel_is_no_op(self, show_prompt_mock, exists_mock):
		pane = self._create_pane()

		NewEmptyFile(pane)()

		exists_mock.assert_not_called()
		pane.place_cursor_at.assert_not_called()
	@patch('core.commands.exists')
	@patch('core.commands.show_prompt', return_value=('', True))
	def test_empty_name_is_no_op(self, show_prompt_mock, exists_mock):
		pane = self._create_pane()

		NewEmptyFile(pane)()

		exists_mock.assert_not_called()
		pane.place_cursor_at.assert_not_called()
	@patch('core.commands.show_alert')
	@patch('core.commands.touch', side_effect=PermissionError)
	@patch('core.commands.exists', return_value=False)
	@patch('core.commands.show_prompt', return_value=('blocked.txt', True))
	def test_permission_error_is_reported(
		self, show_prompt_mock, exists_mock, touch_mock, show_alert_mock
	):
		pane = self._create_pane()

		NewEmptyFile(pane)()

		self.assertIn(
			'blocked.txt', show_alert_mock.call_args.args[0]
		)
		pane.place_cursor_at.assert_not_called()
	@patch('core.commands.show_alert')
	@patch('core.commands.touch', side_effect=NotImplementedError)
	@patch('core.commands.exists', return_value=False)
	@patch('core.commands.show_prompt', return_value=('unsupported.txt', True))
	def test_unsupported_filesystem_is_reported(
		self, show_prompt_mock, exists_mock, touch_mock, show_alert_mock
	):
		pane = self._create_pane()

		NewEmptyFile(pane)()

		show_alert_mock.assert_called_once_with(
			'Sorry, creating a file is not supported here.'
		)
		pane.place_cursor_at.assert_not_called()
	@patch('core.commands.show_alert')
	@patch(
		'core.commands.touch', side_effect=OSError(123, 'Invalid file name')
	)
	@patch('core.commands.exists', return_value=False)
	@patch('core.commands.show_prompt', return_value=('a?b', True))
	def test_other_os_error_is_reported(
		self, show_prompt_mock, exists_mock, touch_mock, show_alert_mock
	):
		pane = self._create_pane()

		NewEmptyFile(pane)()

		message = show_alert_mock.call_args.args[0]
		self.assertIn('a?b', message)
		self.assertIn('Invalid file name', message)
		pane.place_cursor_at.assert_not_called()
	@patch('core.commands.touch')
	@patch('core.commands.exists', return_value=False)
	@patch('core.commands.show_prompt', return_value=('hidden.txt', True))
	def test_hidden_file_cursor_failure_is_ignored(
		self, show_prompt_mock, exists_mock, touch_mock
	):
		pane = self._create_pane()
		pane.place_cursor_at.side_effect = ValueError

		NewEmptyFile(pane)()

		touch_mock.assert_called_once_with('file:///folder/hidden.txt')
	def test_ctrl_n_binding(self):
		bindings_path = os.path.abspath(os.path.join(
			os.path.dirname(__file__), '..', '..', '..', 'Key Bindings.yaml'
		))
		with open(bindings_path, encoding='utf-8') as bindings_file:
			bindings = yaml.safe_load(bindings_file)
		self.assertIn(
			{'keys': ['Ctrl+N'], 'command': 'new_empty_file'}, bindings
		)
	@patch('core.commands._fs_implements')
	def test_visibility_requires_touch_support(self, fs_implements_mock):
		pane = self._create_pane()
		fs_implements_mock.side_effect = [True, False]
		command = NewEmptyFile(pane)

		self.assertTrue(command.is_visible())
		self.assertFalse(command.is_visible())
		self.assertEqual(
			[call('file://', 'touch'), call('file://', 'touch')],
			fs_implements_mock.call_args_list
		)

	@staticmethod
	def _create_pane():
		pane = Mock()
		pane.get_file_under_cursor.return_value = None
		pane.get_path.return_value = 'file:///folder'
		return pane

class CreateDirectoryTest(TestCase):
	def test_os_errors_alert_with_reason(self):
		from core.commands import CreateDirectory
		pane = Mock()
		pane.get_file_under_cursor.return_value = None
		pane.get_path.return_value = 'file://C:/folder'
		error = OSError(22, 'The filename, directory name, or volume label syntax is incorrect')
		with patch('core.commands.show_prompt', return_value=('bad<name', True)), \
				patch('core.commands.makedirs', side_effect=error), \
				patch('core.commands.show_alert') as alert:
			CreateDirectory(pane)()
		alert.assert_called_once_with('Could not create C:\\folder\\bad<name: '
			'The filename, directory name, or volume label syntax is incorrect')
		pane.place_cursor_at.assert_not_called()
	def test_existing_folder_alert_is_unchanged(self):
		from core.commands import CreateDirectory
		pane = Mock()
		pane.get_file_under_cursor.return_value = None
		pane.get_path.return_value = 'file://C:/folder'
		with patch('core.commands.show_prompt', return_value=('existing', True)), \
				patch('core.commands.makedirs', side_effect=FileExistsError()), \
				patch('core.commands.show_alert') as alert:
			CreateDirectory(pane)()
		alert.assert_called_once_with('A file with this name already exists!')
		pane.place_cursor_at.assert_called_once_with('file://C:/folder/existing')
class TextEditorCommandsTest(TestCase):
	def test_command_center_identifiers_and_aliases(self):
		from core.commands import EditSettings
		for command, name, alias in (
			(OpenWithEditor, 'open_with_editor', 'Edit'),
			(ViewFile, 'view_file', 'View'),
			(SetTextEditor, 'set_text_editor', 'Set text editor'),
			(SetTextViewer, 'set_text_viewer', 'Set text viewer'),
			(EditSettings, 'edit_settings', 'Edit settings')):
			with self.subTest(command=name):
				self.assertEqual(name, _get_command_name(command))
				self.assertEqual((alias,), command.aliases)

	@patch('core.text_editor.open_file')
	def test_launch_commands_route_cursor_and_explicit_target(self, open_file):
		pane = Mock()
		pane.get_file_under_cursor.return_value = 'file:///cursor.txt'
		for command, role in ((OpenWithEditor, 'editor'), (ViewFile, 'viewer')):
			command(pane)()
			open_file.assert_called_with('file:///cursor.txt', role)
			command(pane)('file:///explicit.txt')
			open_file.assert_called_with('file:///explicit.txt', role)
		self.assertEqual(4, open_file.call_count)

	@patch('core.text_editor.configure')
	def test_setup_commands_route_independently_without_target(self, configure):
		pane = Mock()
		SetTextEditor(pane)()
		SetTextViewer(pane)()
		self.assertEqual([call('editor'), call('viewer')], configure.call_args_list)
		pane.get_file_under_cursor.assert_not_called()

class CreateAndEditFileTest(TestCase):
	def test_has_command_center_identifier_and_aliases(self):
		self.assertEqual('create_and_edit_file', _get_command_name(CreateAndEditFile))
		self.assertEqual(('Edit new file', 'Create and edit file'), CreateAndEditFile.aliases)
		self.assertFalse(set(CreateAndEditFile.aliases) & set(NewEmptyFile.aliases))

	@patch('core.commands.OpenWithEditor.__call__')
	@patch('core.commands.show_alert')
	@patch('core.commands.touch', side_effect=OSError(2, 'Folder vanished'))
	@patch('core.commands.exists', return_value=False)
	@patch('core.commands.show_prompt', return_value=('new.txt', True))
	def test_os_error_is_reported_without_opening_editor(
		self, show_prompt_mock, exists_mock, touch_mock, show_alert_mock,
		open_mock
	):
		pane = Mock()
		pane.get_file_under_cursor.return_value = None
		pane.get_path.return_value = 'file:///folder'

		CreateAndEditFile(pane)()

		self.assertIn('Folder vanished', show_alert_mock.call_args.args[0])
		pane.place_cursor_at.assert_not_called()
		open_mock.assert_not_called()
	@patch('core.commands.OpenWithEditor.__call__')
	@patch('core.commands.touch')
	@patch('core.commands.exists', return_value=False)
	@patch('core.commands.show_prompt', return_value=('new.txt', True))
	def test_new_file_is_created_selected_and_opened(
		self, show_prompt_mock, exists_mock, touch_mock, open_mock
	):
		pane = Mock()
		pane.get_file_under_cursor.return_value = None
		pane.get_path.return_value = 'file:///folder'

		CreateAndEditFile(pane)()

		touch_mock.assert_called_once_with('file:///folder/new.txt')
		pane.place_cursor_at.assert_called_once_with('file:///folder/new.txt')
		open_mock.assert_called_once_with('file:///folder/new.txt')
	@patch('core.commands.OpenWithEditor.__call__')
	@patch('core.commands.touch')
	@patch('core.commands.exists', return_value=True)
	@patch('core.commands.show_prompt', return_value=('existing.txt', True))
	def test_existing_file_is_selected_and_opened_without_touch(
		self, show_prompt_mock, exists_mock, touch_mock, open_mock
	):
		pane = Mock()
		pane.get_file_under_cursor.return_value = None
		pane.get_path.return_value = 'file:///folder'

		CreateAndEditFile(pane)()

		touch_mock.assert_not_called()
		pane.place_cursor_at.assert_called_once_with(
			'file:///folder/existing.txt'
		)
		open_mock.assert_called_once_with('file:///folder/existing.txt')

class ResetWindowGeometryTest(TestCase):
	def test_has_command_center_identifier_and_alias(self):
		self.assertEqual('reset_window_geometry', _get_command_name(ResetWindowGeometry))
		self.assertEqual(('Reset window geometry',), ResetWindowGeometry.aliases)

	def test_resets_active_session_window(self):
		window = object()
		session_manager = Mock()
		application_context = Mock(session_manager=session_manager)

		with patch(
			'fman.impl.application_context.get_application_context',
			return_value=application_context
		):
			ResetWindowGeometry(window)()

		session_manager.reset_window_geometry.assert_called_once_with(window)

class SyncPaneLocationTest(TestCase):
	def test_has_command_center_identifier_and_alias(self):
		self.assertEqual(
			'sync_pane_location', _get_command_name(SyncPaneLocation)
		)
		self.assertEqual(('Sync pane location',), SyncPaneLocation.aliases)
	def test_syncs_opposite_pane_to_active_path(self):
		left_pane = Mock()
		right_pane = Mock()
		left_pane.window.get_panes.return_value = [left_pane, right_pane]
		left_pane.get_path.return_value = 'file:///C:/source'
		right_pane.get_path.return_value = 'file:///D:/target'

		SyncPaneLocation(left_pane)()

		right_pane.set_path.assert_called_once_with('file:///C:/source')
		left_pane.set_path.assert_not_called()
		left_pane.focus.assert_not_called()
		right_pane.focus.assert_not_called()
	def test_syncs_left_pane_when_right_is_active(self):
		left_pane = Mock()
		right_pane = Mock()
		right_pane.window.get_panes.return_value = [left_pane, right_pane]
		right_pane.get_path.return_value = 'file:///C:/source'
		left_pane.get_path.return_value = 'file:///D:/target'

		SyncPaneLocation(right_pane)()

		left_pane.set_path.assert_called_once_with('file:///C:/source')
		right_pane.set_path.assert_not_called()
		left_pane.focus.assert_not_called()
		right_pane.focus.assert_not_called()
	def test_visibility_requires_an_opposite_pane(self):
		pane = Mock()
		pane.window.get_panes.return_value = [pane]
		self.assertFalse(SyncPaneLocation(pane).is_visible())

		other_pane = Mock()
		pane.window.get_panes.return_value = [pane, other_pane]
		self.assertTrue(SyncPaneLocation(pane).is_visible())
	@patch('core.commands.show_status_message')
	def test_single_pane_invocation_reports_without_navigation(
		self, show_status_message_mock
	):
		pane = Mock()
		pane.window.get_panes.return_value = [pane]

		SyncPaneLocation(pane)()

		pane.set_path.assert_not_called()
		show_status_message_mock.assert_called_once_with(
			'No other pane to sync.', timeout_secs=3
		)
	@patch('core.commands.show_status_message')
	def test_null_location_is_not_synchronized(self, show_status_message_mock):
		pane = Mock()
		other_pane = Mock()
		pane.window.get_panes.return_value = [pane, other_pane]
		pane.get_path.return_value = 'null://'

		SyncPaneLocation(pane)()

		other_pane.set_path.assert_not_called()
		show_status_message_mock.assert_called_once_with(
			'No location to sync.', timeout_secs=3
		)
	def test_same_location_does_not_reload_opposite_pane(self):
		pane = Mock()
		other_pane = Mock()
		pane.window.get_panes.return_value = [pane, other_pane]
		pane.get_path.return_value = 'file:///C:/same'
		other_pane.get_path.return_value = 'file:///C:/same'

		SyncPaneLocation(pane)()

		other_pane.set_path.assert_not_called()

class FindExtensionStartTest(TestCase):
	def test_no_extension(self):
		self.assertIsNone(_find_extension_start('File'))
	def test_normal_extension(self):
		self.assertEqual(4, _find_extension_start('test.zip'))
	def test_tar_xz(self):
		self.assertEqual(7, _find_extension_start('archive.tar.xz'))
	def test_tar_gz(self):
		self.assertEqual(7, _find_extension_start('archive.tar.gz'))
	def test_tar_bz2_and_tar_zst(self):
		self.assertEqual(7, _find_extension_start('archive.tar.bz2'))
		self.assertEqual(7, _find_extension_start('archive.tar.zst'))

class OpenDirectoryTest(TestCase):
	def test_a_folder_that_cannot_be_read_shows_one_alert_and_the_pane_stays(self):
		from core.commands import OpenDirectory
		from errno import EIO
		url = 'zip://C:/data/bad.zip'
		error = OSError(EIO, 'Cannot read bad.zip: Unexpected end of archive')
		def scan_fails_later(url, onerror):
			# The same URL ends the navigation where it is.
			self.assertEqual(url, onerror(error, url))
		def listing_fails_at_once(url, onerror):
			onerror(error, url)
			raise error
		pane = Mock()
		with patch('core.commands.is_dir', return_value=True), \
				patch('core.commands.show_alert') as show_alert, \
				patch('core.commands.Thread', side_effect=lambda target, args, daemon:
					Mock(start=lambda: target(*args))):
			for set_path in (scan_fails_later, listing_fails_at_once):
				with self.subTest(set_path.__name__):
					show_alert.reset_mock()
					pane.set_path.side_effect = set_path
					OpenDirectory(pane)(url)
					show_alert.assert_called_once_with('Could not read from %s (Cannot read bad.zip: '
						'Unexpected end of archive)' % as_human_readable(url))

class ConfirmTreeOperationTest(TestCase):
	def test_copy_and_move_submit_before_mkdir_or_bulk_validation(self):
		from core.commands import Copy, Move
		from unittest.mock import Mock, patch
		for command_class in (Copy, Move):
			command = command_class(Mock())
			files = [self._a_txt, self._b_txt]
			with self.subTest(command=command_class.__name__), \
					patch.object(command_class, '_confirm_tree_operation', return_value=(self._dest, None)), \
					patch('core.commands.makedirs') as create, patch('core.commands.submit_task') as submit:
				command(files=files, dest_dir=self._dest)
				create.assert_not_called()
				submit.assert_called_once()
				self.assertEqual(files, submit.call_args.args[0]._files)

	class FileSystem:
		def __init__(self, files, case_sensitive=False):
			self._files = files
			self._case_sensitive = case_sensitive

		def exists(self, url):
			try:
				self._get(url)
			except KeyError:
				return False
			return True

		def is_dir(self, url):
			try:
				file_info = self._get(url)
			except KeyError:
				raise filenotfounderror(url) from None
			return file_info['is_dir']

		def samefile(self, url1, url2):
			if not self._case_sensitive:
				url1 = url1.lower()
				url2 = url2.lower()
			return url1 == url2

		def _get(self, url):
			dict_ = self._files
			if not self._case_sensitive:
				dict_ = {k.lower(): v for k, v in self._files.items()}
				url = url.lower()
			return dict_[url]

	def test_no_files(self):
		self._expect_alert(('No file is selected!',), answer=OK)
		self._check([], None)
	def test_one_file(self):
		dest_path = as_human_readable(join(self._dest, 'a.txt'))
		sel_start = dest_path.rindex(os.sep) + 1
		self._expect_prompt(
			('Move "a.txt" to', dest_path, sel_start, sel_start + 1),
			(dest_path, True)
		)
		self._check([self._a_txt], (self._dest, 'a.txt'))
	def test_one_dir(self):
		dest_path = as_human_readable(self._dest)
		self._expect_prompt(
			('Move "a" to', dest_path, 0, None), (dest_path, True)
		)
		self._check([self._a], (self._dest, None))
	def test_rename_dir_to_uppercase(self):
		dest_path = as_human_readable(self._src)
		self._expect_prompt(
			('Move "a" to', dest_path, 0, None), ('A', True)
		)
		self._check([self._a], (self._src, 'A'), dest_dir=self._src)
	def test_two_files(self):
		dest_path = as_human_readable(self._dest)
		self._expect_prompt(
			('Move 2 files to', dest_path, 0, None), (dest_path, True)
		)
		self._check([self._a_txt, self._b_txt], (self._dest, None))
	def test_into_subfolder(self):
		dest_path = as_human_readable(join(self._dest, 'a.txt'))
		sel_start = dest_path.rindex(os.sep) + 1
		self._expect_prompt(
			('Move "a.txt" to', dest_path, sel_start, sel_start + 1),
			('a', True)
		)
		self._check([self._a_txt], (self._a, None))
	def test_overwrite_single_file(self):
		dest_url = join(self._dest, 'a.txt')
		self._fs._files[dest_url] = {'is_dir': False}
		dest_path = as_human_readable(dest_url)
		sel_start = dest_path.rindex(os.sep) + 1
		self._expect_prompt(
			('Move "a.txt" to', dest_path, sel_start, sel_start + 1),
			(dest_path, True)
		)
		self._check([self._a_txt], (self._dest, 'a.txt'))
	def test_multiple_files_over_one(self):
		dest_url = join(self._dest, 'a.txt')
		self._fs._files[dest_url] = {'is_dir': False}
		dest_path = as_human_readable(dest_url)
		self._expect_prompt(
			('Move 2 files to', as_human_readable(self._dest), 0, None),
			(dest_path, True)
		)
		self._expect_alert(
			('You cannot move multiple files to a single file!',), answer=OK
		)
		self._check([self._a_txt, self._b_txt], None)
	def test_multiple_into_self(self):
		dest_path = as_human_readable(self._a)
		self._expect_prompt(
			('Move 2 files to', dest_path, 0, None), (dest_path, True)
		)
		self._check([self._a_txt, self._a], (self._a, None), dest_dir=self._a)
	def test_symlink_keeps_pre_task_descendant_refusal(self):
		from core.commands import Symlink
		dest_path = as_human_readable(self._a)
		self._expect_prompt(('Symlink 2 files to', dest_path, 0, None), (dest_path, True))
		self._expect_alert(('You cannot symlink a file to itself!',), answer=OK)
		self.assertIsNone(Symlink._confirm_tree_operation([self._a_txt, self._a], self._a, self._src, self._ui, self._fs))
		self._ui.verify_expected_dialogs_were_shown()
	def test_renamed_destination(self):
		dest_path = as_human_readable(join(self._dest, 'a.txt'))
		sel_start = dest_path.rindex(os.sep) + 1
		self._expect_prompt(
			('Move "a.txt" to', dest_path, sel_start, sel_start + 1),
			(as_human_readable(join(self._dest, 'z.txt')), True)
		)
		self._check([self._a_txt], (self._dest, 'z.txt'))
	def test_multiple_files_nonexistent_dest(self):
		dest_url = join(self._dest, 'dir')
		dest_path = as_human_readable(dest_url)
		self._expect_prompt(
			('Move 2 files to', as_human_readable(self._dest), 0, None),
			(dest_path, True)
		)
		self._expect_alert(
			('%s does not exist. Do you want to create it as a directory and '
			 'move the files there?' % dest_path, YES | NO, YES),
			answer=YES
		)
		self._check([self._a_txt, self._b_txt], (dest_url, None))
	def test_file_system_root(self):
		dest_path = as_human_readable(join(self._root, 'a.txt'))
		sel_start = dest_path.rindex(os.sep) + 1
		self._expect_prompt(
			('Move "a.txt" to', dest_path, sel_start, sel_start + 1),
			(dest_path, True)
		)
		self._check([self._a_txt], (self._root, 'a.txt'), dest_dir=self._root)
	def test_different_scheme(self):
		dest_path = as_human_readable(join(self._dest, 'a.txt'))
		sel_start = dest_path.rindex(os.sep) + 1
		self._expect_prompt(
			('Move "a.txt" to', dest_path, sel_start, sel_start + 1),
			(dest_path, True)
		)
		src_url = 'zip:///dest.zip/a.txt'
		src_dir = dirname(src_url)
		self._check([src_url], (self._dest, 'a.txt'), src_dir=src_dir)
	def _expect_alert(self, args, answer):
		self._ui.expect_alert(args, answer)
	def _expect_prompt(self, args, answer):
		self._ui.expect_prompt(args, answer)
	def _check(self, files, expected_result, src_dir=None, dest_dir=None):
		if src_dir is None:
			src_dir = self._src
		if dest_dir is None:
			dest_dir = self._dest
		actual_result = Move._confirm_tree_operation(
			files, dest_dir, src_dir, self._ui, self._fs
		)
		self._ui.verify_expected_dialogs_were_shown()
		self.assertEqual(expected_result, actual_result)
	def setUp(self):
		super().setUp()
		self._ui = StubUI(self)
		self._root = as_url('C:\\')
		self._src = join(self._root, 'src')
		self._dest = join(self._root, 'dest')
		self._a = join(self._root, 'src/a')
		self._a_txt = join(self._root, 'src/a.txt')
		self._b_txt = join(self._root, 'src/b.txt')
		self._fs = self.FileSystem({
			self._src: {'is_dir': True},
			self._dest: {'is_dir': True},
			self._a: {'is_dir': True},
			self._a_txt: {'is_dir': False},
			self._b_txt: {'is_dir': False},
		})

class GetDestSuggestionTest(TestCase):
	def test_file(self):
		file_path = os.path.join(self._root, 'file.txt')
		selection_start = file_path.rindex(os.sep) + 1
		selection_end = selection_start + len('file')
		self.assertEqual(
			(file_path, selection_start, selection_end),
			get_dest_suggestion(as_url(file_path))
		)
	def test_dir(self):
		dir_path = os.path.join(self._root, 'dir')
		selection_start = dir_path.rindex(os.sep) + 1
		selection_end = None
		self.assertEqual(
			(dir_path, selection_start, selection_end),
			get_dest_suggestion(as_url(dir_path))
		)
	def setUp(self):
		super().setUp()
		self._root = 'C:\\'

class FromHumanReadableTest(TestCase):
	def test_no_src_dir(self):
		path = __file__
		dir_url = as_url(os.path.dirname(path))
		self.assertEqual(
			as_url(path),
			_from_human_readable(path, dir_url, None)
		)

class ViewTargetsTest(TestCase):
	def rows(self, shown_names, latest_names, root='C:\\r', is_dir=None):
		"""A registry with view 1 at `root`: the pane shows `shown_names`, its latest listing
		holds `latest_names` for the same keys (a followed move)."""
		from fman.impl import views
		from fman.listing import Listing
		registry = views.Registry()
		patcher = patch.object(views, 'REGISTRY', registry)
		patcher.start()
		self.addCleanup(patcher.stop)
		number = registry.create(views.Step('names', 'x'), views.Input(root), as_url(root))
		keys = tuple(name.replace('\\', '|') for name in shown_names)
		shown = Listing.create('view://%d' % number, keys, labels=tuple(shown_names), is_dir=is_dir)
		registry.get(number).listing = Listing.create('view://%d' % number, keys, labels=tuple(latest_names),
			is_dir=is_dir)
		pane = Mock()
		pane.get_path.return_value = 'view://%d' % number
		pane.get_listing.return_value = shown
		return pane, ['view://%d/%s' % (number, key) for key in keys]

	def test_open_launches_a_file_on_its_own_thread_unless_its_key_is_stale(self):
		from core.commands import Open
		from fman.impl.navigation import ordered
		pane = Mock()
		pane._navigation_stamp.return_value = 3
		with patch('core.commands.is_dir', return_value=False), patch('core.commands.Thread') as thread, \
				patch('core.commands._get_handler_for_archive', side_effect=lambda name: name.endswith('.zip')):
			with ordered(3):
				Open(pane)(url='file://C:/a.txt')
				# An archive is browsed in its key's place among the pane's keys.
				Open(pane)(url='file://C:/p.zip')
			# A navigation began after this key: it opens nothing.
			with ordered(2):
				Open(pane)(url='file://C:/b.txt')
		thread.assert_called_once_with(target=pane.run_command, args=('open_file', {'url': 'file://C:/a.txt'}),
			daemon=True)
		pane.run_command.assert_called_once_with('open_file', {'url': 'file://C:/p.zip'})

	def test_open_acts_on_the_file_the_pane_shows(self):
		from core.commands import ArchiveOpenListener, Open
		# The registry followed before.zip to after.txt; the pane still shows before.zip.
		pane, rows = self.rows(['before.zip'], ['after.txt'])
		pane.get_file_under_cursor.return_value = rows[0]
		with patch('core.commands.is_dir', return_value=False):
			Open(pane)()
			pane.run_command.assert_called_once_with('open_file', {'url': 'file://C:/r/before.zip'})
			# An archive row's file is an archive: it is browsed, as in a folder.
			with patch('core.commands._get_handler_for_archive', return_value='zip://'):
				self.assertEqual(('open_directory', {'url': 'zip://C:/r/before.zip'}),
					ArchiveOpenListener(pane).on_command(*pane.run_command.call_args.args))

	def test_explorer_opens_the_folder_that_holds_the_cursors_row(self):
		from core.commands import OpenNativeFileManager
		pane, rows = self.rows(['src\\sub', 'b.txt'], ['src\\sub', 'b.txt'], is_dir=(True, False))
		for cursor, folder in ((rows[0], 'C:\\r\\src'), (None, 'C:\\r')):
			with self.subTest(cursor=cursor):
				pane.get_file_under_cursor.return_value = cursor
				with patch('core.commands.open_native_file_manager') as launch:
					OpenNativeFileManager(pane)()
				launch.assert_called_once_with(folder)

	def test_properties_of_rows_in_one_folder_else_of_the_cursors(self):
		from core.commands.explorer_properties import ShowExplorerProperties
		pane, rows = self.rows(['src\\a.cpp', 'src\\b.cpp', 'c.txt'], ['src\\a.cpp', 'src\\b.cpp', 'c.txt'])
		pane.get_file_under_cursor.return_value = rows[2]
		for selected, expected in ((rows[:2], ('C:\\r\\src', ['a.cpp', 'b.cpp'])), (rows, ('C:\\r', ['c.txt']))):
			with self.subTest(selected=selected):
				pane.get_selected_files.return_value = selected
				with patch('core.commands.explorer_properties._show_file_properties') as show:
					ShowExplorerProperties(pane)()
				show.assert_called_once_with(*expected)
		# Whether it shows in the menu reads no rows.
		with patch('core.commands.explorer_properties.views.targets') as targets:
			self.assertTrue(ShowExplorerProperties(pane).is_visible())
			pane.get_file_under_cursor.return_value = None
			self.assertFalse(ShowExplorerProperties(pane).is_visible())
		targets.assert_not_called()

	def test_open_in_the_other_pane_opens_the_rows_file(self):
		from core.commands import OpenInRightPane
		pane, rows = self.rows(['pack.zip', 'sub\\d.cpp'], ['pack.zip', 'sub\\d.cpp'])
		other = Mock()
		pane.window.get_panes.return_value = [pane, other]
		for row, url in zip(rows, ('file://C:/r/pack.zip', 'file://C:/r/sub/d.cpp')):
			with self.subTest(row=row):
				pane.get_file_under_cursor.return_value = row
				OpenInRightPane(pane)()
				# The other pane's archive listener browses pack.zip; d.cpp shows in its folder.
				other.run_command.assert_called_with('open_directory', {'url': url})

	def test_select_same_extension_compares_the_labels_of_lines(self):
		from core.commands import SelectSameExtension
		from fman.listing import Listing
		listing = Listing.create('view://1', ('a.cpp:1', 'sub|d.cpp:2', 'e.h:3'),
			labels=('a.cpp', 'sub\\d.cpp', 'e.h'))
		pane = Mock()
		pane.get_listing.return_value = listing
		# _select runs on the Qt thread; its undecorated body is enough here.
		SelectSameExtension._select.__wrapped__(SelectSameExtension(pane), 'view://1/a.cpp:1')
		pane.select.assert_called_once_with(['view://1/a.cpp:1', 'view://1/sub|d.cpp:2'])

	def test_a_file_inside_a_chosen_folder_is_no_name_clash(self):
		from core.commands import _view_targets
		from fman.impl.views import Kind
		root = 'file:///C:/r/'
		chosen = [(root + 'sub', Kind(True, False)), (root + 'sub/a.txt', Kind(False, False)),
			(root + 'other/a.txt', Kind(False, False))]
		with patch('core.commands.views.check_targets', return_value=(chosen, [])), \
				patch('core.commands.show_alert') as alert:
			# sub/a.txt is copied with sub: only sub and other/a.txt land in the destination.
			files, kinds, note = _view_targets(['view://1/x'])
			self.assertEqual([root + 'sub', root + 'other/a.txt'], files)
			self.assertEqual('', note)
			alert.assert_not_called()
		with patch('core.commands.views.check_targets', return_value=(chosen[1:], [])), \
				patch('core.commands.show_alert') as alert:
			self.assertIsNone(_view_targets(['view://1/x'], verb='move'))
		self.assertIn('same name', alert.call_args[0][0])
		self.assertIn('Nothing was moved', alert.call_args[0][0])
		# Delete takes same names: they stay in their folders.
		with patch('core.commands.views.check_targets', return_value=(chosen[1:], [])):
			self.assertEqual(2, len(_view_targets(['view://1/x'], verb='delete', distinct_names=False)[0]))

	def test_targets_that_changed_since_the_search_are_skipped_and_named(self):
		from core.commands import _view_targets
		from fman.impl.views import Kind
		present, problems = [('file:///C:/r/a.txt', Kind(False, False))], [('file:///C:/r/b.txt', 'is no longer there')]
		with patch('core.commands.views.check_targets', return_value=(present, problems)):
			files, kinds, note = _view_targets(['view://1/x'], verb='move')
		self.assertEqual(['file:///C:/r/a.txt'], files)
		self.assertIn('b.txt is no longer there', note)
		with patch('core.commands.views.check_targets', return_value=([], problems)), \
				patch('core.commands.show_alert') as alert:
			self.assertIsNone(_view_targets(['view://1/x'], verb='delete'))
		self.assertIn('Nothing was deleted', alert.call_args[0][0])

	def test_a_delete_counts_files_and_folders_not_rows(self):
		from core.commands import _describe_targets
		from fman.impl.views import Kind
		files = ['file:///C:/r/a', 'file:///C:/r/b', 'file:///C:/r/c']
		file, folder = Kind(False, False), Kind(True, False)
		self.assertEqual('2 files and 1 folder with its contents',
			_describe_targets(files, {files[0]: file, files[1]: folder, files[2]: file}))
		self.assertEqual('b and its contents', _describe_targets(files[1:2], {files[1]: folder}))
		self.assertEqual('a', _describe_targets(files[:1], {files[0]: file}))

	def test_a_confirmed_file_that_became_a_folder_is_neither_deleted_nor_moved(self):
		from contextlib import nullcontext
		from core.commands import _Delete
		from core.fileoperations import MoveFiles
		from core.fs.local import LocalFileSystem
		from fman.fs import prepare_delete, prepare_trash
		from fman.impl import views
		from fman.impl.plugins.mother_fs import MotherFileSystem
		from pathlib import Path
		from tempfile import TemporaryDirectory
		filesystem = MotherFileSystem()
		filesystem.add_child('file://', LocalFileSystem())
		def replaced(root):
			# Confirmed as a file; replaced by a folder while the confirmation waited.
			(root / 'a').mkdir()
			(root / 'a' / 'unselected.txt').write_bytes(b'keep')
			return as_url(str(root / 'a')), {as_url(str(root / 'a')): views.Kind(False, False)}
		cases = (('delete', None), ('delete', 'checked before it changed'), ('trash', None), ('move', None))
		for operation, late in cases:
			with self.subTest(operation=operation, late=late), TemporaryDirectory() as directory, \
					patch('fman.fs._get_mother_fs', return_value=filesystem):
				root = Path(directory)
				url, kinds = replaced(root)
				if operation == 'move':
					(root / 'out').mkdir()
					task = MoveFiles((url,), as_url(str(root / 'out')), fs=filesystem, kinds=kinds)
				else:
					task = _Delete([url], prepare_delete if operation == 'delete' else prepare_trash, kinds=kinds)
				# `late`: the folder appears after the check, so only the one-task rule stops it.
				changed = patch.object(views, 'changed', return_value=None) if late else nullcontext()
				with changed, patch.object(task, 'show_alert') as alert:
					task()
				self.assertTrue((root / 'a' / 'unselected.txt').exists())
				self.assertIn('is now a folder', alert.call_args.args[0])

class HistoryTest(TestCase):
	def test_empty_back(self):
		with self.assertRaises(ValueError):
			self._go_back()
	def test_empty_forward(self):
		with self.assertRaises(ValueError):
			self._go_forward()
	def test_single_back(self):
		self._go_to('single item')
		with self.assertRaises(ValueError):
			self._go_back()
	def test_single_forward(self):
		self._go_to('single item')
		with self.assertRaises(ValueError):
			self._go_forward()
	def test_go_back_forward(self):
		self._go_to('a', 'b', 'c')
		self.assertEqual('b', self._go_back())
		self.assertEqual('a', self._go_back())
		self.assertEqual('b', self._go_forward())
		self.assertEqual('c', self._go_forward())
	def test_go_to_after_back(self):
		self._go_to('a', 'b')
		self.assertEqual('a', self._go_back())
		self._go_to('c')
		self.assertEqual(['a', 'c'], self._history._paths)
	def test_a_repeated_location_is_one_entry(self):
		# Keeping a search result reports its location again (Done/FSPaneArch005.md).
		self._go_to('a', 'view://1', 'view://1')
		self.assertEqual(['a', 'view://1'], self._history._paths)
		self.assertEqual('a', self._go_back())
	def test_a_navigation_that_replaces_back_is_recorded(self):
		# Back asks for a; before it shows, Go To goes to c (Done/FSPaneArch007.md, part 1).
		self._go_to('a', 'b')
		self.assertEqual('a', self._history.go_back())
		self._history.navigation_began()
		self._history.path_changed('c')
		self.assertEqual(['a', 'c'], self._history._paths)
		self.assertEqual('a', self._go_back())
	def test_recent_preserves_reverse_chronological_order_across_branches_and_dedups(self):
		self._go_to('file://C:/Alpha', 'file://C:/Beta', 'file://C:/Gamma')
		self.assertEqual(
			('file://C:/Gamma', 'file://C:/Beta', 'file://C:/Alpha'),
			self._history.get_recent()
		)
		# Branching after Back keeps Gamma in chronological history.
		self._go_back()
		self._go_to('file://C:/Delta')
		self.assertEqual(
			('file://C:/Delta', 'file://C:/Beta', 'file://C:/Gamma', 'file://C:/Alpha'),
			self._history.get_recent()
		)
		# Re-visiting with different Windows casing moves to top without duplicating.
		self._go_to('file://c:/alpha')
		self.assertEqual(
			('file://c:/alpha', 'file://C:/Delta', 'file://C:/Beta', 'file://C:/Gamma'),
			self._history.get_recent()
		)
	def test_recent_caps_at_max_and_restores_cleanly(self):
		urls = ['file://C:/Dir%03d' % i for i in range(History.MAX_RECENT + 20)]
		corrupt = [
			'null://', 'not-a-url', None, 42, 'view://1', 'file://', '://',
			'search://not a search', 'file://C:/Bad\nPath'
		]
		self._history.restore_recent(corrupt + ['drives://'] + urls)
		recent = self._history.get_recent()
		self.assertEqual(History.MAX_RECENT, len(recent))
		self.assertEqual('drives://', recent[0])
		self.assertEqual('file://C:/Dir000', recent[1])
		# Live navigations stay ahead of restored entries.
		fresh = History()
		fresh.path_changed('file://C:/Live')
		fresh.restore_recent([
			'file://C:/Saved1', 'file://C:/Live', 'search://C:\\Work > fd *.py', 'file://C:/Saved2'
		])
		self.assertEqual(
			('file://C:/Live', 'file://C:/Saved1', 'search://C:\\Work > fd *.py', 'file://C:/Saved2'),
			fresh.get_recent()
		)
	def setUp(self):
		super().setUp()
		self._history = History()
	def _go_back(self):
		path = self._history.go_back()
		self._history.path_changed(path)
		return path
	def _go_forward(self):
		path = self._history.go_forward()
		self._history.path_changed(path)
		return path
	def _go_to(self, *paths):
		for path in paths:
			self._history.path_changed(path)


class ShowPaneHistoryTest(TestCase):
	def test_orders_most_recent_first_preselects_previous_and_preserves_order_when_filtering(self):
		from core.commands import HistoryListener, ShowPaneHistory
		from unittest.mock import Mock, patch
		pane = Mock()
		pane._widget = None
		listener = HistoryListener(pane)
		self.addCleanup(lambda: HistoryListener.INSTANCES.pop(pane, None))
		for url in ('file://C:/Work/Alpha', 'file://C:/Work/Beta', 'file://C:/Work/AlphaTwo'):
			pane.get_path.return_value = url
			listener.on_path_changed()
		captured = {}
		def fake_quicksearch(get_items, item=0):
			captured['initial_item'] = item
			captured['all'] = list(get_items(''))
			captured['filtered'] = list(get_items('alpha'))
			return ('', captured['all'][1].value)
		with patch('core.commands.show_quicksearch', side_effect=fake_quicksearch), \
				patch('core.commands.os.path.exists', return_value=True):
			ShowPaneHistory(pane)()
		self.assertEqual(1, captured['initial_item'])
		self.assertEqual(
			['file://C:/Work/AlphaTwo', 'file://C:/Work/Beta', 'file://C:/Work/Alpha'],
			[entry.value for entry in captured['all']]
		)
		self.assertEqual('Current', captured['all'][0].hint)
		self.assertEqual('', captured['all'][1].hint)
		# Filtered matches keep chronological order (AlphaTwo before Alpha).
		self.assertEqual(
			['file://C:/Work/AlphaTwo', 'file://C:/Work/Alpha'],
			[entry.value for entry in captured['filtered']]
		)
		pane.run_command.assert_called_once_with('open_directory', {'url': 'file://C:/Work/Beta'})

	def test_parent_selection_uses_go_up_and_session_history_serializes_views(self):
		from core.commands import HistoryListener, ShowPaneHistory
		from fman.impl import views
		from unittest.mock import Mock, patch
		pane = Mock()
		pane._widget = None
		listener = HistoryListener(pane)
		self.addCleanup(lambda: HistoryListener.INSTANCES.pop(pane, None))
		for url in ('file://C:/Work', 'view://42', 'view://99', 'file://C:/Work/Sub'):
			pane.get_path.return_value = url
			with patch.object(views, 'is_pending', return_value=False), \
					patch.object(views, 'address_of', side_effect=lambda u: 'search://C:\\Work > fd *.py' if u == 'view://42' else None):
				listener.on_path_changed()
		with patch.object(views, 'address_of', side_effect=lambda u: 'search://C:\\Work > fd *.py' if u == 'view://42' else None):
			saved = listener.get_session_history()
		self.assertEqual(['file://C:/Work/Sub', 'search://C:\\Work > fd *.py', 'file://C:/Work'], saved)
		with patch('core.commands.show_quicksearch', return_value=('', 'file://C:/Work')), \
				patch('core.commands.os.path.exists', return_value=True), \
				patch('core.commands.go_up') as mocked_go_up:
			ShowPaneHistory(pane)()
		mocked_go_up.assert_called_once_with(pane)

	def test_search_dedups_against_saved_address_matches_full_home_path_and_prunes_missing(self):
		from core.commands import HistoryListener, ShowPaneHistory, _format_history_entry
		from fman.impl import views
		from fman.url import as_url
		from pathlib import Path
		from tempfile import TemporaryDirectory
		from types import SimpleNamespace
		from unittest.mock import Mock, patch
		pane = Mock()
		pane._widget = None
		listener = HistoryListener(pane)
		self.addCleanup(lambda: HistoryListener.INSTANCES.pop(pane, None))
		# 1. Restored search address deduplicates with its live view://1 so previous folder is row 1.
		addr = 'search://C:\\Work > fd *.py'
		listener._history.restore_recent([addr, 'file://C:/Work'])
		with patch.object(views, 'address_of', side_effect=lambda u: addr if u in ('view://1', 'view://2') else None), \
				patch.object(views, 'is_pending', return_value=False):
			pane.get_path.return_value = 'view://1'
			listener.on_path_changed()
			# Re-running the same search replaces view://1 instead of taking a second slot.
			pane.get_path.return_value = 'view://2'
			listener.on_path_changed()
			self.assertEqual(('view://2', 'file://C:/Work'), listener.get_recent())
			captured = {}
			def grab(get_items, item=0):
				captured['item'] = item
				captured['entries'] = list(get_items(''))
				return None
			with patch('core.commands.show_quicksearch', side_effect=grab):
				ShowPaneHistory(pane)()
		self.assertEqual(1, captured['item'])
		self.assertEqual(['view://2', 'file://C:/Work'], [e.value for e in captured['entries']])
		self.assertIn('Current', captured['entries'][0].hint)
		# 2. Expired unaddressable view is omitted.
		with patch.object(views, 'address_of', return_value=None), \
				patch.object(views.REGISTRY, 'get', return_value=SimpleNamespace(status=views.EXPIRED)):
			self.assertIsNone(_format_history_entry('view://77'))
		# 3. Full home path query matches ~-shortened entries.
		home_sub = os.path.join(os.path.expanduser('~'), 'Documents')
		home_url = as_url(home_sub)
		listener._history.record_recent(home_url)
		pane.get_path.return_value = 'file://C:/Other'
		listener._history.record_recent('file://C:/Other')
		matched = {}
		def probe_home(get_items, item=0):
			matched['tilde'] = list(get_items(''))
			matched['full'] = list(get_items(home_sub[:len(home_sub) - 2]))
			return None
		with patch('core.commands.show_quicksearch', side_effect=probe_home):
			ShowPaneHistory(pane)()
		self.assertTrue(any(e.title.startswith('~') for e in matched['tilde']))
		self.assertEqual([home_url], [e.value for e in matched['full']])
		# 4. Choosing a deleted local folder prunes it and reports status instead of opening.
		with TemporaryDirectory() as directory:
			gone = Path(directory, 'Vanished')
			gone.mkdir()
			gone_url = as_url(str(gone))
			listener._history.record_recent(gone_url)
			listener._history.record_recent('file://C:/Other')
			pane.get_path.return_value = 'file://C:/Other'
			gone.rmdir()
			with patch('core.commands.show_quicksearch', return_value=('', gone_url)), \
					patch('core.commands.show_status_message') as status:
				ShowPaneHistory(pane)()
			status.assert_called_once()
			self.assertIn('no longer exists', status.call_args.args[0])
			pane.run_command.assert_not_called()
			self.assertNotIn(gone_url, listener.get_recent())