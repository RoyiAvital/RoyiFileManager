from collections.abc import Mapping
from core.commands.util import get_program_files, get_program_files_x86, \
	is_hidden
from core.fileoperations import CopyFiles, MoveFiles, without_descendants
from core.os_ import open_terminal_in_directory, open_native_file_manager, \
	get_popen_kwargs_for_opening
from core.util import listdir_absolute, is_parent
from core.quicksearch_matchers import basename_starts_with, contains_chars, \
	contains_chars_after_separator, contains_substring, display_positions, \
	path_starts_with
from core.quick_view import switch_quick_view as _switch_quick_view
from fman import *
from fman.fs import exists, touch, is_dir, delete, samefile, \
	iterdir, resolve, prepare_copy, prepare_move, prepare_delete, \
	FileSystem, prepare_trash, query, makedirs, notify_file_added
from fman.impl import address, views
from fman.impl.plugins.key_bindings import get_shortcuts_for_command
from fman.impl.product import APP_NAME
from fman.impl.util.qt.thread import run_in_main_thread
from fman.url import splitscheme, as_url, join, basename, as_human_readable, \
	dirname, relpath, normalize
from fman.url import basename as url_basename
from html import escape
from io import UnsupportedOperation
from itertools import chain
from os import strerror
from os.path import basename, pardir
from pathlib import PurePath
from subprocess import Popen
from threading import Lock, Thread, local

import errno
import fman.fs
import ntpath
import os
import os.path
import re
import sys
import weakref

from .goto import *
from .goto import unexpand_user

class About(ApplicationCommand):
	category = 'Application'
	aliases = ('About', f'Zen of {APP_NAME}')
	def __call__(self):
		_show_about()

@run_in_main_thread
def _show_about():
	from core.about import AboutWindow
	from fman.impl.application_context import get_application_context
	context = get_application_context()
	AboutWindow(APP_NAME, context.build_settings, context.get_resource('Icon.ico'),
		context.main_window).show_centered()

class Help(ApplicationCommand):
	category = 'Application'

	aliases = ('Help', 'Show keyboard shortcuts', 'Show key bindings')

	def __call__(self):
		from fman.impl.application_context import get_application_context
		get_application_context().show_shortcuts()

class MoveCursorDown(DirectoryPaneCommand):
	category = 'Navigation'
	def __call__(self, toggle_selection=False):
		self.pane.move_cursor_down(toggle_selection)

class MoveCursorUp(DirectoryPaneCommand):
	category = 'Navigation'
	def __call__(self, toggle_selection=False):
		self.pane.move_cursor_up(toggle_selection)

class MoveCursorHome(DirectoryPaneCommand):
	category = 'Navigation'
	def __call__(self, toggle_selection=False):
		self.pane.move_cursor_home(toggle_selection)

class MoveCursorEnd(DirectoryPaneCommand):
	category = 'Navigation'
	def __call__(self, toggle_selection=False):
		self.pane.move_cursor_end(toggle_selection)

class MoveCursorPageUp(DirectoryPaneCommand):
	category = 'Navigation'
	def __call__(self, toggle_selection=False):
		self.pane.move_cursor_page_up(toggle_selection)

class MoveCursorPageDown(DirectoryPaneCommand):
	category = 'Navigation'
	def __call__(self, toggle_selection=False):
		self.pane.move_cursor_page_down(toggle_selection)

class ToggleSelection(DirectoryPaneCommand):
	category = 'Selection'
	def __call__(self):
		file_under_cursor = self.pane.get_file_under_cursor()
		if file_under_cursor:
			self.pane.toggle_selection(file_under_cursor)

class MoveToTrash(DirectoryPaneCommand):
	category = 'File'

	aliases = ('Delete', 'Move to trash', 'Move to recycle bin')

	def __call__(self, urls=None):
		chosen = _chosen_for_delete(self, urls)
		if chosen is None:
			return
		urls, description, note, kinds = chosen
		msg = "Do you really want to move %s to the Recycle Bin?%s" % (description or _describe(urls, 'these %d files'), note)
		if show_alert(msg, YES | NO, YES) & YES:
			submit_task(_Delete(urls, prepare_trash, _TRASH_UNSUPPORTED, kinds))
	def is_visible(self):
		return bool(self.pane.get_file_under_cursor())

def _chosen_for_delete(command, urls):
	"""(files, their description or None, a note, their kinds or None) for Delete; in a
	search result, each file once and checked as for Move (Done/FSPaneArch006.md). None
	after an alert."""
	listing = None
	if urls is None:
		urls, listing = _chosen(command)
	if not urls:
		show_alert('No file is selected!')
		return None
	if not any(views.is_view(url) for url in urls):
		return urls, None, '', None
	chosen = _view_targets(urls, listing, 'delete', distinct_names=False)
	if chosen is None:
		return None
	files, kinds, note = chosen
	return files, _describe_targets(files, kinds), note, kinds

_TRASH_UNSUPPORTED = (
	'The Recycle Bin is not available in %s. Nothing was deleted. '
	'Use Delete permanently instead.'
)

class DeletePermanently(DirectoryPaneCommand):
	category = 'File'
	def __call__(self, urls=None):
		chosen = _chosen_for_delete(self, urls)
		if chosen is None:
			return
		urls, description, note, kinds = chosen
		message = \
			"Do you really want to PERMANENTLY delete %s? This action cannot " \
			"be undone!%s" % (description or _describe(urls, 'these %d items'), note)
		if show_alert(message, YES | NO, YES) & YES:
			submit_task(_Delete(urls, prepare_delete, kinds=kinds))

class _Delete(Task):
	def __init__(self, urls, prepare_fn, unsupported='Deleting files in %s is not supported.', kinds=None):
		super().__init__('Deleting ' + _describe(urls))
		self._urls = urls
		self._num_urls_prepared = 0
		self._prepare_fn = prepare_fn
		self._unsupported = unsupported
		self._tasks = []
		# Search-result targets {url: views.Kind}, confirmed by the user (Done/FSPaneArch006.md),
		# and those skipped because they changed since: (url, reason).
		self._kinds = kinds or {}
		self._skipped = []
	def __call__(self):
		try:
			self._gather_tasks()
		except (UnsupportedOperation, NotImplementedError) as error:
			failing_url = self._urls[self._num_urls_prepared]
			# A read-only file system explains itself, e.g. "Archives are read-only. ..."
			message = str(error) if isinstance(error, UnsupportedOperation) else ''
			self.show_alert(message or self._unsupported % splitscheme(failing_url)[0])
			return
		ignore_errors = False
		for i, task in enumerate(self._tasks):
			self.check_canceled()
			try:
				self.run(task)
			except FileNotFoundError:
				# Perhaps the file has already been deleted.
				pass
			except OSError as e:
				if ignore_errors:
					continue
				text = task.get_title()
				message = 'Error ' + text[0].lower() + text[1:]
				reason = e.strerror or ''
				if not reason and e.errno is not None:
					reason = strerror(e.errno)
				if reason:
					message += ': ' + reason
				message += '.'
				is_last = i == len(self._tasks) - 1
				if is_last:
					self.show_alert(message)
				else:
					message += ' Do you want to continue?'
					choice = self.show_alert(message, YES | NO | YES_TO_ALL, YES)
					if choice & NO:
						break
					if choice & YES_TO_ALL:
						ignore_errors = True
		if self._skipped:
			self.show_alert(_skipped_note(self._skipped, 'Skipped, changed since you confirmed:').strip())
	def _gather_tasks(self):
		for url in self._urls:
			self._prepare(url, self._prepare_fn)
			self._num_urls_prepared += 1
		self.set_size(sum(t.get_size() for t in self._tasks))
	def _prepare(self, url, prepare_fn):
		kind = self._kinds.get(url)
		if kind is not None:
			# Read again now: the confirmation may have waited long.
			reason = views.changed(url, kind)
			if reason is not None:
				if reason != views.GONE:
					self._skipped.append((url, reason))
				return
		url_tasks = []
		for task in prepare_fn(url):
			self.check_canceled()
			url_tasks.append(task)
			if task.get_size():
				num = len(self._tasks) + len(url_tasks)
				self.set_text('Preparing to delete {:,} files.'.format(num))
		if kind is not None and not kind.is_dir and len(url_tasks) > 1:
			# A file prepares one task; more means it became a folder since the check above.
			# Never delete what a confirmed file's path now holds.
			self._skipped.append((url, 'is now a folder'))
			return
		self._tasks.extend(url_tasks)

def _describe(files, template='%d files'):
	if len(files) == 1:
		return basename(files[0])
	return template % len(files)

class GoUp(DirectoryPaneCommand):
	category = 'Navigation'
	# One at a time per pane, in the order pressed (Done/FSPaneArch007.md, part 1).
	_ordered = True

	aliases = ('Go up', 'Go to parent directory')

	def __call__(self):
		go_up(self.pane, self.pane._target_location())

def go_up(pane, start=None):
	"""Go to the parent of `start`, the location a navigation still loading goes to; else
	of the location shown."""
	path_before = start or pane.get_path()
	if views.is_view(path_before):
		_leave_view(pane, path_before)
		return
	scheme, path = splitscheme(path_before)
	if scheme == 'file://' and re.fullmatch('[A-Za-z]:/?', path):
		parent_dir = _get_volumes_url()
		path = path.rstrip('/').upper()
	else:
		parent_dir = dirname(path_before)
	def callback():
		path_now = pane.get_path()
		# Only move the cursor if we actually changed directories; For
		# instance, we don't want to move the cursor if the user presses
		# Backspace while at drives:// and the cursor is already at
		# drives://C:
		if path_now != path_before:
			# Consider: The user is in zip:///Temp.zip and invokes GoUp.
			# This takes us to file:///. We want to place the cursor at
			# file:///Temp.zip. "Switch" schemes to make this happen:
			cursor_dest = splitscheme(path_now)[0] + path
			try:
				pane.place_cursor_at(cursor_dest)
			except ValueError as dest_doesnt_exist:
				pane.move_cursor_home()
	try:
		pane.set_path(parent_dir, callback)
	except FileNotFoundError:
		pass

def _leave_view(pane, url):
	"""Go Up from a search result: back to its input, with that location's Filter Bar
	text and cursor as they were when the search began (Done/FSPaneArch005.md)."""
	try:
		parent, filter_text, cursor = views.parent_of(url)
	except FileNotFoundError:
		parent, filter_text, cursor = None, '', None
	parent = parent or views.root_folder(url)
	if not parent:
		return
	def restore():
		if filter_text:
			pane._widget.set_filter_text(filter_text)
		if cursor:
			try:
				pane.place_cursor_at(cursor)
			except ValueError:
				pass
	pane.set_path(parent, restore)

class Open(DirectoryPaneCommand):
	category = 'File'
	_ordered = True
	def __call__(self, url=None):
		if url is None:
			url = self.pane.get_file_under_cursor()
		if url and views.is_view(url):
			# A row opens its file as in a folder: a folder or an archive row leaves the
			# result for it (Done/FSPaneArch007.md, part 4).
			url = _row_target(self.pane, url)
			if url is None:
				show_alert('The file is no longer in the search result.')
				return
		if url:
			try:
				url_is_dir = is_dir(url)
			except OSError as e:
				show_alert(
					'Could not read from %s (%s)' % (as_human_readable(url), e)
				)
				return
			# Use `run_command` to delegate the actual opening. This makes it
			# possible for plugins to modify the default open behaviour by
			# implementing DirectoryPaneListener#on_command(...).
			if url_is_dir:
				self.pane.run_command('open_directory', {'url': url})
			else:
				self._open_file(url)
		else:
			show_alert('No file is selected!')

	def _open_file(self, url):
		"""Open a file from an ordered key: nothing when a navigation began since the key
		was pressed. An archive is browsed in the key's place among the pane's keys; any
		other file launches on a thread of its own, as a program slow to start (or a
		shortcut to an offline share) would hold the pane's next keys."""
		from fman.impl.navigation import ordered_stamp
		stamp = ordered_stamp()
		if stamp is not None and self.pane._navigation_stamp() != stamp:
			return
		if stamp is None or _get_handler_for_archive(basename(url)):
			self.pane.run_command('open_file', {'url': url})
		else:
			Thread(target=self.pane.run_command, args=('open_file', {'url': url}), daemon=True).start()

class OpenListener(DirectoryPaneListener):
	def on_doubleclicked(self, file_url):
		self.pane.run_command('open', {'url': file_url})

class OpenDirectory(DirectoryPaneCommand):
	category = 'File'
	def __call__(self, url):
		from fman.impl.navigation import current_request
		request = current_request()
		if address.is_address(url):
			# Done/FSPaneArch007.md, part 3: a malformed address says why; the pane stays.
			try:
				views.check_address(url)
			except ValueError as error:
				if request:
					request.fail(error)
				else:
					show_alert('Could not open the address %s\n\n%s' % (address.text_of(url), error))
				return
		try:
			url_is_dir = is_dir(url)
		except OSError as e:
			if request:
				request.fail(e)
				return
			show_alert(
				'Could not read from %s (%s)' % (as_human_readable(url), _reason(e))
			)
			return
		if url_is_dir:
			if request:
				try:
					self.pane.set_path(url, onerror=None)
				except PermissionError as error:
					request.fail(error)
				return
			try:
				self.pane.set_path(url, onerror=_report_unreadable_folder)
			except OSError:
				pass # _report_unreadable_folder has shown it.
		else:
			def callback():
				try:
					self.pane.place_cursor_at(url)
				except ValueError as file_disappeared:
					if request:
						raise
			self.pane.set_path(dirname(url), callback=callback, onerror=None)
	def is_visible(self):
		return False

def _report_unreadable_folder(error, url):
	"""set_path's onerror: say why a folder or an archive cannot be read; the pane stays."""
	if not isinstance(error, OSError):
		raise error
	message = 'Could not read from %s (%s)' % (as_human_readable(url), _reason(error))
	# A failed scan calls this on the Qt thread: do not hold it with a dialog.
	Thread(target=show_alert, args=(message,), daemon=True).start()
	# The same URL ends the navigation without a fallback.
	return url

def _reason(error):
	"""An OS error's text without the "[Errno N]" prefix."""
	return getattr(error, 'strerror', None) or str(error)

class OpenFile(DirectoryPaneCommand):
	category = 'File'
	def __call__(self, url):
		_open_files([url], self.pane)
	def is_visible(self):
		return False

def _open_files(urls, pane):
	local_file_paths = []
	for url in urls:
		# On Windows, CMD can handle mapped drives Z:\ but not UNC paths
		# //192.168.0.2. If the former maps to the latter, then CMD fails to
		# run .bat files in that location. So only resolve if absolutely
		# necessary, i.e. when not a file:// URL:
		if not _is_file_url(url):
			try:
				url = resolve(url)
			except FileNotFoundError:
				# No sense to try to open a file that does not exist.
				continue
			except OSError as e:
				# Not all OSErrors need prevent us from opening the file.
				# So only skip this file if it does not exist:
				if e.errno == errno.ENOENT:
					continue
		scheme = splitscheme(url)[0]
		if scheme != 'file://':
			show_alert(
				'Opening files from %s is not supported. If you are a plugin '
				'developer, you can implement this with '
				'DirectoryPaneListener#on_command(...).' % scheme
			)
			return
		# Use as_human_readable(...) instead of the result from splitscheme(...)
		# above to get backslashes on Windows:
		local_file_paths.append(as_human_readable(url))
	_open_local_files(local_file_paths, pane)

def _is_file_url(url):
	return splitscheme(url)[0] == 'file://'

def _open_local_files(paths, pane):
	_open_local_files_win(paths, pane)

def _open_local_files_win(paths, pane):
	# Whichever implementation is used here, it should support:
	#  * C:\picture.jpg
	#  * C:\notepad.exe
	#  * C:\a & b.txt
	#  * C:\batch.bat should print the current dir:
	#        echo %cd%
	#        pause
	#  * \\server\share\picture.jpg
	#  * D:\Book.pdf
	#  * \\cryptomator-vault\app.exe
	for path in paths:
		if path.endswith('.lnk'):
			import win32com.client
			shell = win32com.client.Dispatch("WScript.Shell")
			shortcut = shell.CreateShortCut(path)
			target_url = as_url(shortcut.TargetPath)
			if is_dir(target_url):
				pane.set_path(target_url)
				return
		try:
			from win32api import ShellExecute
			from win32con import SW_SHOWNORMAL
			cwd = os.path.dirname(path)
			ShellExecute(0, None, path, None, cwd, SW_SHOWNORMAL)
		except OSError:
			# This for instance happens when the file is an .exe that requires
			# Admin privileges, but the user cancels the UAC "do you want to run
			# this file?" dialog.
			pass

class OpenSelectedFiles(DirectoryPaneCommand):
	category = 'File'
	def __call__(self):
		file_under_cursor = self.pane.get_file_under_cursor()
		selected_files = self.pane.get_selected_files()
		urls = selected_files if file_under_cursor in selected_files else [file_under_cursor]
		if views.is_view(self.pane.get_path()):
			# Rows as the files the pane shows them for (Done/FSPaneArch007.md, part 4).
			urls = views.targets(urls, self.pane.get_listing())
		_open_files(urls, self.pane)
	def is_visible(self):
		return bool(self.get_chosen_files())

class OpenWithEditor(DirectoryPaneCommand):
	category = 'File'

	aliases = ('Edit',)
	role = 'editor'

	def __call__(self, url=None):
		from core.text_editor import open_file
		if url is None:
			url = self.pane.get_file_under_cursor()
		if url and views.is_view(url):
			url = _row_target(self.pane, url)
		open_file(url, self.role)

class ViewFile(OpenWithEditor):
	aliases = ('View',)
	role = 'viewer'

class SetTextEditor(DirectoryPaneCommand):
	category = 'Settings'
	aliases = ('Set text editor',)
	role = 'editor'

	def __call__(self):
		from core.text_editor import configure
		configure(self.role)

class SetTextViewer(SetTextEditor):
	aliases = ('Set text viewer',)
	role = 'viewer'

class EditSettings(ApplicationCommand):
	category = 'Settings'
	aliases = ('Edit settings',)

	def __call__(self):
		from core.text_editor import _load_settings, open_file
		try:
			configured = bool(_load_settings().get('editor'))
		except ValueError as error:
			show_alert(str(error))
			return
		if not configured:
			show_alert('No text editor was set. Use "Set text editor" in Command Center '
				'to define a text editor.')
			return
		from fman.impl.plugins.config import APP_SETTINGS, settings_template
		path = os.path.join(DATA_DIRECTORY, APP_SETTINGS)
		try:
			os.makedirs(DATA_DIRECTORY, exist_ok=True)
			with open(path, 'x', encoding='utf-8', newline='\n') as file:
				file.write(settings_template(PurePath(__file__).parents[2] / APP_SETTINGS))
		except FileExistsError:
			pass
		except OSError as error:
			show_alert('Could not create %s: %s' % (path, error))
			return
		if open_file(as_url(path), 'editor'):
			show_status_message('Restart %s after saving settings.' % APP_NAME, timeout_secs=5)

class UpdateSettingsFileTemplate(ApplicationCommand):
	category = 'Settings'
	aliases = ('Update settings file template',)

	def __call__(self):
		from fman.impl.plugins.config import APP_SETTINGS, update_settings_template
		from fman.ui import settings_resource
		path = os.path.join(DATA_DIRECTORY, APP_SETTINGS)
		try:
			with settings_resource(APP_SETTINGS).lock:
				added = update_settings_template(PurePath(__file__).parents[2] / APP_SETTINGS, path)
		except (OSError, ValueError) as error:
			show_alert('Could not update settings file template %s: %s' % (path, error))
			return
		message = 'Settings file template is already up to date.' if not added else \
			'Added %d commented default%s to the settings file.' % (added, '' if added == 1 else 's')
		show_status_message(message, timeout_secs=5)

class SetFileComparator(DirectoryPaneCommand):
	category = 'Settings'
	aliases = ('Set file comparator',)
	role = 'file'

	def __call__(self):
		from core.comparator import configure
		configure(self.role)

class SetFolderComparator(SetFileComparator):
	aliases = ('Set folder comparator',)
	role = 'folder'

class CompareFiles(DirectoryPaneCommand):
	category = 'Tools'
	aliases = ('Compare files',)
	role = 'file'

	def __call__(self):
		from core.comparator import compare
		compare(self.pane, self.role)

class CompareFolders(CompareFiles):
	aliases = ('Compare folders',)
	role = 'folder'

def _show_app_open_dialog(caption):
	return show_file_open_dialog(
		caption, _get_applications_directory(),
		'Applications (*.exe)'
	)

def _get_applications_directory():
	result = get_program_files()
	if not os.path.exists(result):
		result = get_program_files_x86()
	if not os.path.exists(result):
		result = PurePath(sys.executable).anchor
	return result

def _prompt_for_file(pane, caption):
	file_under_cursor = pane.get_file_under_cursor()
	default_name = ''
	if file_under_cursor:
		try:
			file_is_dir = is_dir(file_under_cursor)
		except OSError:
			file_is_dir = False
		if not file_is_dir:
			default_name = basename(file_under_cursor)
	selection_end = _find_extension_start(default_name)
	file_name, ok = show_prompt(
		caption, default_name, selection_end=selection_end
	)
	if ok and file_name:
		return join(pane.get_path(), file_name)

def _touch_file_if_missing(file_url, unsupported_message):
	"""Return True if created, False if present, or None after an alert."""
	if exists(file_url):
		return False
	try:
		touch(file_url)
	except PermissionError:
		show_alert(
			"You do not have enough permissions to create %s."
			% as_human_readable(file_url)
		)
		return None
	except NotImplementedError:
		show_alert(unsupported_message)
		return None
	except OSError as error:
		show_alert(
			'Could not create %s: %s' % (
				as_human_readable(file_url), error.strerror or str(error)
			)
		)
		return None
	return True

def _place_cursor_at(pane, file_url):
	try:
		pane.place_cursor_at(file_url)
	except ValueError:
		# This can happen when the file is hidden. Eg .bashrc on Linux.
		pass

class NewEmptyFile(DirectoryPaneCommand):
	category = 'File'

	aliases = ('New file', 'Create file', 'New empty file', 'Create empty file', 'Touch')

	def __call__(self):
		file_url = _prompt_for_file(self.pane, 'Enter file name to create:')
		if file_url is None:
			return
		if _touch_file_if_missing(
			file_url, 'Sorry, creating a file is not supported here.'
		):
			_place_cursor_at(self.pane, file_url)
	def is_visible(self):
		scheme = splitscheme(self.pane.get_path())[0]
		return _fs_implements(scheme, 'touch')

class CreateAndEditFile(OpenWithEditor):

	aliases = ('Edit new file', 'Create and edit file')

	def __call__(self, url=None):
		file_to_edit = _prompt_for_file(
			self.pane, 'Enter file name to create/edit:'
		)
		if file_to_edit is None:
			return
		creation_result = _touch_file_if_missing(
			file_to_edit,
			'Sorry, creating a file for editing is not supported here.'
		)
		if creation_result is None:
			return
		_place_cursor_at(self.pane, file_to_edit)
		super().__call__(file_to_edit)

def _find_extension_start(file_name, start=0):
	for dual_extension in ('.pkg.tar.xz', '.tar.xz', '.tar.gz', '.tar.bz2', '.tar.zst'):
		if file_name.endswith(dual_extension):
			return len(file_name) - len(dual_extension)
	try:
		return file_name.rindex('.', start)
	except ValueError as not_found:
		return None

class _TreeCommand(DirectoryPaneCommand):
	category = 'File'
	_defer_preparation = False
	# Whether the command takes search results (rows of a view://): Copy and Move.
	_takes_views = False
	def __call__(self, files=None, dest_dir=None):
		listing = None
		if files is None:
			files, listing = _chosen(self)
			src_dir = self.pane.get_path()
		else:
			# This for instance happens in Drag and Drop operations.
			src_dir = None
		note, kinds = '', None
		if views.is_view(src_dir or '') or any(views.is_view(url) for url in files) or views.dragged(files):
			if not self._takes_views:
				show_alert(views.READ_ONLY)
				return
			chosen = _view_targets(files, listing, self._verb())
			if chosen is None:
				return
			files, kinds, note = chosen
			src_dir = None
		if dest_dir is None:
			dest_dir = _get_opposite_pane(self.pane).get_path()
		if views.is_view(dest_dir):
			show_alert('A search result is not a folder. Choose a folder to %s the files to.' % self._verb())
			return
		proceed = self._confirm_tree_operation(files, dest_dir, src_dir, note=note)
		if proceed:
			dest_dir, dest_name = proceed
			if not self._defer_preparation:
				makedirs(dest_dir, exist_ok=True)
			self._call(files, dest_dir, dest_name, kinds)
	def _call(self, files, dest_dir, dest_name=None, kinds=None):
		"""`kinds`: the search-result targets' views.Kind, checked again when the task prepares."""
		raise NotImplementedError()
	@classmethod
	def _confirm_tree_operation(
		cls, files, dest_dir, src_dir, ui=fman, fs=fman.fs, note=''
	):
		if not files:
			ui.show_alert('No file is selected!')
			return
		selection_start = 0
		selection_end = None # Select everything
		if len(files) == 1:
			file_, = files
			dest_name = basename(file_)
			files_descr = '"%s"' % dest_name
			try:
				exists_and_is_dir = fs.is_dir(file_)
			except FileNotFoundError:
				exists_and_is_dir = False
			except OSError as e:
				ui.show_alert(
					'Could not read from %s (%s)' %
					(as_human_readable(file_), e)
				)
				return
			if exists_and_is_dir:
				"""
				There is only one reasonable course of action when the file to
				be copied is a dir: Suggest the parent directory and copy the
				dir into it as a folder. The alternative would be to suggest the
				destination directory and copy the dir's *contents*. But this 
				brings a host of problems: Say we copy folder src/ to (inside) 
				dst/ once, and then a second time. Then src/dst is suggested. It
				already exists. This leads to the remaining logic in this class
				copying to src/dst/dst instead of overwriting the previously 
				copied files.
				
				Another problem with the alternative approach would be that the
				user may copy a folder with a lot of files, and manually type in
				an existing destination directory. If we copied the folder's 
				contents, then the user may end up with thousands of files 
				scattered all over the existing directory when he intended for 
				them to be contained in a separate, single directory.
				
				Finally, the alternative approach might not be able to preserve
				the directory's permissions when an existing destination folder
				is supplied.
				"""
				suggested_dst = as_human_readable(dest_dir)
			else:
				dest_url = join(dest_dir, dest_name)
				suggested_dst, selection_start, selection_end = \
					get_dest_suggestion(dest_url)
			suggested_dst, selection_start, selection_end = cls._suggest_destination(
				file_, dest_dir, exists_and_is_dir, fs,
				(suggested_dst, selection_start, selection_end))
		else:
			files_descr = '%d files' % len(files)
			suggested_dst = as_human_readable(dest_dir)
		message = '%s %s to' % (cls._verb().capitalize(), files_descr)
		if note:
			message = note.strip() + '\n\n' + message
		dest, ok = ui.show_prompt(
			message, suggested_dst, selection_start, selection_end
		)
		if dest and ok:
			dest_url = _from_human_readable(dest, dest_dir, src_dir)
			if fs.exists(dest_url):
				try:
					dest_is_dir = fs.is_dir(dest_url)
				except OSError as e:
					ui.show_alert('Could not read from %s (%s)' % (dest, e))
					return
				if dest_is_dir:
					if len(files) == 1 and fs.samefile(dest_url, files[0]):
						# This happens when renaming a/ -> A/ on
						# case-insensitive file systems.
						return _split(dest_url)
					if not cls._defer_preparation:
						for file_ in files:
							if is_parent(file_, dest_url, fs):
								ui.show_alert(
									'You cannot %s a file to itself!' % cls._verb()
								)
								return
					return dest_url, None
				else:
					if len(files) == 1:
						return _split(dest_url)
					else:
						ui.show_alert(
							'You cannot %s multiple files to a single file!' %
							cls._verb()
						)
			else:
				if len(files) == 1:
					return _split(dest_url)
				else:
					choice = ui.show_alert(
						'%s does not exist. Do you want to create it '
						'as a directory and %s the files there?' %
						(as_human_readable(dest_url), cls._verb()),
						YES | NO, YES
					)
					if choice & YES:
						return dest_url, None
	@classmethod
	def _suggest_destination(cls, source, destination, directory, fs, default):
		return default
	@classmethod
	def _verb(cls):
		return cls.__name__.lower()
	def is_visible(self):
		return bool(self.pane.get_file_under_cursor())

def get_dest_suggestion(dst_url):
	scheme = splitscheme(dst_url)[0]
	if scheme == 'file://':
		sep = os.sep
		suggested_dst = as_human_readable(dst_url)
		offset = 0
	else:
		sep = '/'
		suggested_dst = dst_url
		offset = len(scheme)
	try:
		last_sep = suggested_dst.rindex(sep, offset)
	except ValueError as no_sep:
		selection_start = offset
	else:
		selection_start = last_sep + 1
	selection_end = _find_extension_start(suggested_dst, selection_start)
	return suggested_dst, selection_start, selection_end

def _get_opposite_pane(pane):
	panes = pane.window.get_panes()
	return panes[(panes.index(pane) + 1) % len(panes)]

def _chosen(command):
	"""The chosen files of `command`'s pane and, in a search result, the listing it shows:
	its rows resolve against what the pane shows (Done/FSPaneArch006.md)."""
	if views.is_view(command.pane.get_path()):
		selected, cursor, listing = command.pane._get_rows()
		return selected or ([cursor] if cursor else []), listing
	return command.get_chosen_files(), None

_PAST = {'copy': 'copied', 'move': 'moved', 'delete': 'deleted'}

def _view_targets(urls, listing=None, verb='copy', distinct_names=True):
	"""The files of search-result rows for `verb` (Done/FSPaneArch006.md): each once
	(several lines of one file are one file), without those inside a chosen folder (they go
	with it), read now: those gone or of another kind are left out. (files, {file:
	views.Kind}, a note naming the left-out ones), or None after an alert when none is
	left, or when two share a name, ignoring case, with `distinct_names`: both would land
	in one folder."""
	present, problems = views.check_targets(urls, listing)
	kinds, past = dict(present), _PAST.get(verb, 'changed')
	files = _without_descendants(kinds)
	note = _skipped_note(problems)
	if not files:
		show_alert(('Nothing was %s.' % past + note) if problems else
			'The chosen files are no longer in the search result.')
		return None
	if distinct_names:
		names = {}
		for url in files:
			names.setdefault(url_basename(url).casefold(), []).append(url)
		clashes = [group for group in names.values() if len(group) > 1]
		if clashes:
			lines = [as_human_readable(url) for group in clashes[:5] for url in group]
			more = len(clashes) - 5
			show_alert('These files have the same name and would overwrite each other. Nothing was %s.\n\n' % past
				+ '\n'.join(lines) + ('\n... and %d more names' % more if more > 0 else ''))
			return None
	return files, kinds, note

def _without_descendants(kinds):
	"""The files of `kinds` ({url: views.Kind or None}) without those inside a chosen
	folder; when all are files, none can be inside another (no path walk)."""
	if all(kind is not None and not kind.is_dir for kind in kinds.values()):
		return list(kinds)
	return without_descendants(list(kinds))

def _skipped_note(problems, heading='Skipped, changed since the search:'):
	"""A note on chosen files that changed since the search (or the confirmation): they are skipped."""
	if not problems:
		return ''
	lines = ['%s %s' % (as_human_readable(url), reason) for url, reason in problems[:5]]
	more = len(problems) - 5
	return '\n\n' + heading + '\n' + '\n'.join(lines) + \
		('\n... and %d more' % more if more > 0 else '')

def _describe_targets(files, kinds):
	"""`files` from a search result for a confirmation: a name, or how many files and
	folders; a folder goes with its contents."""
	is_folder = lambda url: kinds.get(url) is not None and kinds[url].is_dir
	if len(files) == 1:
		return basename(files[0]) + (' and its contents' if is_folder(files[0]) else '')
	folders = sum(1 for url in files if is_folder(url))
	parts = []
	if len(files) > folders:
		parts.append('%d files' % (len(files) - folders) if len(files) - folders > 1 else '1 file')
	if folders:
		parts.append('%d folders with their contents' % folders if folders > 1 else '1 folder with its contents')
	return ' and '.join(parts)

def _from_human_readable(path_or_url, dest_dir, src_dir):
	try:
		splitscheme(path_or_url)
	except ValueError as no_scheme:
		dest_scheme, dest_dir_path = splitscheme(dest_dir)
		if src_dir:
			# Treat dest as relative to src_dir:
			src_scheme, src_path = splitscheme(src_dir)
			dest_path = PurePath(src_path, path_or_url).as_posix()
		else:
			dest_path = PurePath(dest_dir_path, path_or_url).as_posix()
		path_or_url = dest_scheme + dest_path
	return path_or_url

def _split(url):
	scheme, tail = splitscheme(url)
	head, tail = re.match('(/*)(.*?)$', tail).groups()
	if '/' in tail:
		h2, tail = tail.rsplit('/', 1)
		head += h2
	return scheme + head, tail

class Copy(_TreeCommand):
	_defer_preparation = True
	_takes_views = True
	def _call(self, files, dest_dir, dest_name=None, kinds=None):
		submit_task(CopyFiles(files, dest_dir, dest_name, kinds=kinds))

class DuplicateFile(Copy):
	aliases = ('Duplicate item', 'Copy file here', 'Duplicate file')

	def __call__(self):
		super().__call__(dest_dir=self.pane.get_path())

	@classmethod
	def _suggest_destination(cls, source, destination, directory, fs, default):
		name = url_basename(source)
		extension_start = None if directory else _find_extension_start(name)
		if extension_start == 0:
			extension_start = None
		stem, extension = name[:extension_start], name[extension_start:] if extension_start is not None else ''
		series = re.fullmatch(r'(.+) Copy ([1-9][0-9]*)', stem)
		sequence = 1
		if series:
			stem, sequence = series[1], int(series[2]) + 1
		while True:
			candidate = join(destination, '%s Copy %d%s' % (stem, sequence, extension))
			if splitscheme(candidate)[0] == 'file://':
				try:
					os.lstat(as_human_readable(candidate))
				except FileNotFoundError:
					occupied = False
				else:
					occupied = True
			else:
				occupied = fs.exists(candidate)
			if not occupied:
				text, start, end = get_dest_suggestion(candidate)
				return text, start, None if directory else end
			sequence += 1

	@classmethod
	def _verb(cls):
		return 'copy'

class Move(_TreeCommand):
	_defer_preparation = True
	_takes_views = True
	def _call(self, files, dest_dir, dest_name=None, kinds=None):
		submit_task(MoveFiles(files, dest_dir, dest_name, kinds=kinds))

class DragAndDropListener(DirectoryPaneListener):
	def on_files_dropped(self, file_urls, dest_dir, is_copy_not_move):
		command = self._get_command(file_urls, dest_dir, is_copy_not_move)
		self.pane.run_command(
			command, {'files': file_urls, 'dest_dir': dest_dir}
		)
	def _get_command(self, file_urls, dest_dir, is_copy_not_move):
		schemes = set(splitscheme(url)[0] for url in file_urls)
		src_scheme = next(iter(schemes)) if len(schemes) == 1 else ''
		dest_scheme = splitscheme(dest_dir)[0]
		if src_scheme != dest_scheme:
			# The default value for `is_copy_not_move` is False. But consider
			# the case where the user drags a file from a Zip archive to the
			# local file system. In this case, `is_copy_not_move` might indicate
			# "move" simply because it's the default. But most likely, the user
			# simply wants to extract the file and not also remove it from the
			# Zip file. Respect this:
			is_copy_not_move = True
		return 'copy' if is_copy_not_move else 'move'

class Symlink(_TreeCommand):

	aliases = ('Symlink', 'Create symbolic link')

	def is_visible(self):
		if not super().is_visible():
			return False
		return _is_file_url(self.pane.get_path()) and \
			   _is_file_url(_get_opposite_pane(self.pane).get_path())

	def __call__(self):
		src_url = self.pane.get_path()
		if not _is_file_url(src_url):
			self._refuse()
			return
		dest_url = _get_opposite_pane(self.pane).get_path()
		if not _is_file_url(dest_url):
			self._refuse()
			return
		super().__call__()

	def _call(self, files, dest_dir, dest_name=None, kinds=None):
		ignore_exists = False
		for i, f_url in enumerate(files):
			dest_url = join(dest_dir, dest_name or basename(f_url))
			if not _is_file_url(f_url) or not _is_file_url(dest_url):
				self._refuse()
				return
			f_path = as_human_readable(f_url)
			dest_path = as_human_readable(dest_url)
			try:
				os.symlink(f_path, dest_path, is_dir(f_url))
			except FileExistsError:
				if ignore_exists:
					continue
				has_more = i < len(files) - 1
				if has_more:
					answer = show_alert(
						"%s exists and cannot be symlinked. Continue?"
						% basename(f_url),
						YES | NO | YES_TO_ALL, YES
					)
					if answer & YES_TO_ALL:
						ignore_exists = True
					elif answer & NO:
						break
				else:
					show_alert(
						"%s exists and cannot be symlinked." % basename(f_url)
					)
			else:
				notify_file_added(dest_url)

	def _refuse(self):
		show_alert('Sorry, can only create symlinks between local files.')

class Rename(DirectoryPaneCommand):
	category = 'File'
	def __call__(self):
		listing = None
		if views.is_view(self.pane.get_path()):
			_selected, file_under_cursor, listing = self.pane._get_rows()
		else:
			file_under_cursor = self.pane.get_file_under_cursor()
		if file_under_cursor:
			if listing is not None:
				# A search result's row renames its file, captured now (Done/FSPaneArch006.md).
				target = _view_rename_target(file_under_cursor, listing)
				if target is None:
					return
				global _view_rename
				_view_rename = file_under_cursor, weakref.ref(listing)
				name, file_is_dir = basename(target[0]), target[1].is_dir
			else:
				try:
					file_is_dir = is_dir(file_under_cursor)
				except OSError as e:
					show_alert(
						'Could not read from %s (%s)' %
						(as_human_readable(file_under_cursor), e)
					)
					return
				name = basename(file_under_cursor)
			selection_end = None if file_is_dir else _find_extension_start(name)
			self.pane.edit_name(file_under_cursor, selection_end=selection_end)
		else:
			show_alert('No file is selected!')
	def is_visible(self):
		return bool(self.pane.get_file_under_cursor())

# The row Rename last opened in a search result, with the listing shown then (weakly, so a
# cancelled edit holds no rows): the edit renames the file the row showed then.
_view_rename = None

def _view_rename_target(row_url, listing):
	"""(file URL, views.Kind) of a search result's row in `listing`, read now; None after an alert."""
	present, problems = views.check_targets([row_url], listing)
	if problems:
		url, reason = problems[0]
		show_alert('Nothing was renamed: %s %s.' % (as_human_readable(url), reason))
		return None
	if not present:
		show_alert('The file is no longer in the search result.')
		return None
	return present[0]

class RenameListener(DirectoryPaneListener):
	def on_name_edited(self, file_url, new_name):
		cursor_url = None
		if views.is_view(file_url):
			global _view_rename
			pending, _view_rename = _view_rename, None
			listing = pending[1]() if pending is not None and pending[0] == file_url else None
			if listing is None:
				listing = self.pane.get_listing()
			target = _view_rename_target(file_url, listing) if new_name else None
			if target is None:
				return
			cursor_url, file_url = file_url, target[0]
		old_name = basename(file_url)
		if not new_name or new_name == old_name:
			return
		is_relative = \
			os.sep in new_name or new_name in (pardir, '.') \
			or (('/' in new_name))
		if is_relative:
			show_alert(
				'Relative paths are not supported. Please use Move (F6) '
				'instead.'
			)
			return
		new_url = join(dirname(file_url), new_name)
		if exists(new_url):
			# Don't show dialog when "Foo" was simply renamed to "foo":
			if not samefile(new_url, file_url):
				show_alert(new_name + ' already exists!')
				return
		submit_task(_Rename(self.pane, file_url, new_url, cursor_url))

class _Rename(Task):
	def __init__(self, pane, src_url, dst_url, cursor_url=None):
		self._pane = pane
		self._src_url = src_url
		self._dst_url = dst_url
		# In a search result the row keeps its URL: the cursor stays on it.
		self._cursor_url = cursor_url or dst_url
		super().__init__('Renaming ' + basename(src_url))
	def __call__(self):
		self.set_text('Preparing...')
		try:
			self.check_canceled()
			try:
				result = fman.fs.rename_no_replace(self._src_url, self._dst_url)
			except NotImplementedError:
				tasks = list(prepare_move(self._src_url, self._dst_url))
				self.set_size(sum(task.get_size() for task in tasks))
				for task in tasks:
					self.check_canceled()
					self.run(task)
			else:
				self.set_size(1)
				self.set_progress(1)
				if result.notification_warnings:
					self.show_alert('Renamed successfully, but the view may be stale:\n' +
						'\n'.join(result.notification_warnings))
		except UnsupportedOperation as error:
			self.show_alert(str(error))
		except OSError as e:
			if isinstance(e, PermissionError):
				message = 'Access was denied trying to rename %s to %s.'
			else:
				message = 'Could not rename %s to %s.'
			old_name = basename(self._src_url)
			new_name = basename(self._dst_url)
			self.show_alert(message % (old_name, new_name))
		else:
			try:
				self._pane.place_cursor_at(self._cursor_url)
			except ValueError as file_disappeared:
				pass

class CreateDirectory(DirectoryPaneCommand):
	category = 'File'

	aliases = (
		'New folder', 'Create folder', 'New directory', 'Create directory'
	)

	def __call__(self):
		file_under_cursor = self.pane.get_file_under_cursor()
		if file_under_cursor:
			default = basename(file_under_cursor).split('.', 1)[0]
		else:
			default = ''
		name, ok = show_prompt("New folder (directory)", default)
		if ok and name:
			# Support recursive creation of directories:
			name = name.replace('\\', '/')
			base_url = self.pane.get_path()
			dir_url = join(base_url, name)
			try:
				makedirs(dir_url)
			except FileExistsError:
				show_alert("A file with this name already exists!")
			except OSError as error:
				show_alert('Could not create %s: %s' % (
					as_human_readable(dir_url), error.strerror or str(error)))
				return
			# Use normalize(...) instead of resolve(...) to avoid the following
			# problem: Say c/ is a symlink to a/b/. We're inside c/ and create
			# d. Then # resolve(c/d) would give a/b/d and the relative path
			# further down # would be ../a/b/d. We could not place the cursor at
			# that. If on # the other hand, we use normalize(...), then we
			# compute the relpath from c -> c/d, which does work.
			effective_url = normalize(dir_url)
			select = relpath(effective_url, base_url).split('/')[0]
			if select != '..':
				try:
					self.pane.place_cursor_at(join(base_url, select))
				except ValueError as dir_disappeared:
					pass
	def is_visible(self):
		fs = splitscheme(self.pane.get_path())[0]
		return _fs_implements(fs, 'mkdir')

def _fs_implements(scheme, method_name):
	# Using query(...) in this way is quite hacky, but works:
	method = query(scheme + method_name, '__getattr__')
	return method.__func__ is not getattr(FileSystem, method_name)

class OpenTerminal(DirectoryPaneCommand):
	category = 'Tools'

	aliases = (
		'Terminal', 'Shell', 'Open terminal', 'Open shell'
	)

	def __call__(self):
		url = self.pane.get_path()
		if splitscheme(url)[0] != 'file://':
			show_alert(
				"Can currently open the terminal only in local directories."
			)
			return
		open_terminal_in_directory(as_human_readable(url))

class OpenNativeFileManager(DirectoryPaneCommand):
	category = 'Tools'
	def __call__(self):
		url = self.pane.get_path()
		if views.is_view(url):
			url = _result_folder(self.pane, url)
			if url is None:
				return
		scheme = splitscheme(url)[0]
		if scheme != 'file://':
			show_alert("Cannot open Explorer in %s" % scheme)
			return
		open_native_file_manager(as_human_readable(url))

def _result_folder(pane, location):
	"""The folder Explorer opens in a search result (Done/FSPaneArch007.md, part 4): the one
	that holds the cursor's row, a folder row too; for no row, the folder searched."""
	cursor = pane.get_file_under_cursor()
	target = _row_target(pane, cursor) if cursor else None
	if target is not None:
		return dirname(target)
	folder = views.root_folder(location)
	if not folder or folder == views.COMPUTER_URL:
		show_alert('This search result has no folder: its rows come from any drive.')
		return None
	return folder

class CopyFilePath(DirectoryPaneCommand):
	category = 'Clipboard'
	aliases = ('Copy item(s) path',)

	def __call__(self):
		to_copy = _files_of_rows(self) or [_folder_of(self.pane.get_path())]
		clipboard.clear()
		clipboard.set_text('\n'.join(map(as_human_readable, to_copy)))
		_report_clipboard_action('Copied', to_copy, ' to the clipboard', 'path')

class GoToClipboardPath(DirectoryPaneCommand):
	category = 'Navigation'
	aliases = ('Go to clipboard path', 'Open clipboard location')

	def __call__(self):
		text = clipboard.get_text()
		if not text or not text.strip():
			show_status_message('The clipboard contains no path.', timeout_secs=3)
			return
		try:
			url = _clipboard_location(text)
		except ValueError as error:
			show_alert(str(error))
			return
		self.pane.run_command('open_directory', {'url': url})

class GoToLinkTarget(DirectoryPaneCommand):
	category = 'Navigation'
	aliases = ('Go to link target', 'Reveal link target')

	def is_visible(self):
		url = self.pane.get_file_under_cursor()
		return bool(url and url.startswith(('file://', views.SCHEME)))

	def __call__(self):
		url = self.pane.get_file_under_cursor()
		if url and views.is_view(url):
			url = _row_target(self.pane, url)
		if not url or not url.startswith('file://'):
			show_status_message('Highlight a filesystem link.', timeout_secs=3)
			return
		path = as_human_readable(url)
		source_inspected = False
		try:
			os.lstat(path)
			source_inspected = True
			if not (os.path.islink(path) or os.path.isjunction(path)):
				show_status_message('The highlighted item is not a symbolic link or junction.', timeout_secs=3)
				return
			target = os.path.realpath(path)
			if target.startswith('\\\\?\\'):
				show_alert('This link resolves to an unsupported Windows namespace.')
				return
			os.stat(target)
		except FileNotFoundError:
			message = 'Broken link: ' if source_inspected else 'The highlighted item no longer exists: '
			show_alert(message + escape(path))
			return
		except OSError as error:
			show_alert('Could not resolve link target: %s\n%s' % (escape(path), escape(str(error))))
			return
		self.pane.run_command('open_directory', {'url': as_url(target)})

def _clipboard_location(text):
	text = text.strip()
	if any(char in text for char in '\r\n\x00'):
		raise ValueError('Use one absolute path or application URL, not multiple lines.')
	if address.looks_like_address(text) and not address.is_address(text):
		# A search result's address (Done/FSPaneArch007.md, part 3); OpenDirectory reads it.
		return address.SCHEME + text
	if len(text) >= 2 and text.startswith('"') and text.endswith('"'):
		text = text[1:-1]
	try:
		scheme, path = splitscheme(text)
	except ValueError:
		scheme, path = None, text
	if scheme not in (None, 'file://'):
		return text
	if scheme == 'file://' and path.startswith('/') and not path.startswith('//'):
		raise ValueError('Use an absolute path or application URL, not a standard file URI.')
	if scheme == 'file://' and re.fullmatch('[A-Za-z]:', path):
		return text
	path = path.replace('/', '\\')
	drive, tail = ntpath.splitdrive(path)
	local = re.fullmatch('[A-Za-z]:', drive) is not None and tail.startswith('\\')
	parts = drive.split('\\')
	unc = len(parts) == 4 and parts[:2] == ['', ''] and all(parts[2:]) and parts[2] not in ('?', '.')
	if not (local or unc) or '"' in path:
		raise ValueError('Use an absolute drive or UNC path, or an application URL.')
	return as_url(ntpath.normpath(path))

class CopyFileName(DirectoryPaneCommand):
	category = 'Clipboard'
	aliases = ('Copy item(s) name',)

	def __call__(self):
		files = _files_of_rows(self)
		if files:
			clipboard.clear()
			clipboard.set_text('\n'.join(map(url_basename, files)))
			_report_clipboard_action('Copied', files, ' to the clipboard', 'name')
	def is_visible(self):
		return bool(self.get_chosen_files())

def _files_of_rows(command):
	"""The chosen files of `command`'s pane, each once: search-result rows as the files the
	pane shows them for (Done/FSPaneArch007.md, part 4); other URLs as they are."""
	urls = command.get_chosen_files()
	if not any(views.is_view(url) for url in urls):
		return urls
	urls, listing = _chosen(command)
	return views.targets(urls, listing)

def _row_target(pane, url):
	"""The file of one search-result row as the pane shows it, else None; other URLs as
	they are."""
	if not views.is_view(url):
		return url
	files = views.targets([url], pane.get_listing())
	return files[0] if files else None

def _folder_of(url):
	"""A search result's folder; other locations as they are."""
	return views.root_folder(url) or url if views.is_view(url) else url

def _report_clipboard_action(verb, files, suffix='', ftype='file'):
	num = len(files)
	first_file = as_human_readable(files[0])
	if num == 1:
		message = '%s %s%s' % (verb, first_file, suffix)
	else:
		plural = 's' if num > 2 else ''
		message = '%s %s and %d other %s%s%s' % \
				  (verb, first_file, num - 1, ftype, plural, suffix)
	show_status_message(message, timeout_secs=3)

class CopyToClipboard(DirectoryPaneCommand):
	category = 'Clipboard'
	def __call__(self):
		files = _files_of_rows(self)
		if files:
			clipboard.copy_files(files)
			_report_clipboard_action('Copying', files)
		else:
			show_alert('No file is selected!')
	def is_visible(self):
		return bool(self.pane.get_file_under_cursor())

class Cut(DirectoryPaneCommand):
	category = 'Clipboard'
	def __call__(self):
		files = self.get_chosen_files()
		if files:
			clipboard.cut_files(files)
			_report_clipboard_action('Cutting', files)
		else:
			show_alert('No file is selected!')
	def is_visible(self):
		return bool(self.pane.get_file_under_cursor())

class Paste(DirectoryPaneCommand):
	category = 'Clipboard'
	def __call__(self):
		files = clipboard.get_files()
		if not files:
			from fman.impl.shell_items import clipboard_problem
			problem = clipboard_problem()
			if problem:
				show_alert(problem)
			return
		if clipboard.files_were_cut():
			self.pane.run_command('paste_cut')
		else:
			dest = self.pane.get_path()
			self.pane.run_command('copy', {'files': files, 'dest_dir': dest})
	def is_visible(self):
		return bool(clipboard.get_files())

class PasteCut(DirectoryPaneCommand):
	category = 'Clipboard'
	def __call__(self):
		files = clipboard.get_files()
		if not any(map(exists, files)):
			# This can happen when the paste-cut has already been performed.
			return
		dest_dir = self.pane.get_path()
		self.pane.run_command('move', {
			'files': files,
			'dest_dir': dest_dir
		})

class SelectAll(DirectoryPaneCommand):
	category = 'Selection'
	def __call__(self):
		self.pane.select_all()

class Deselect(DirectoryPaneCommand):
	category = 'Selection'
	def __call__(self):
		self.pane.clear_selection()

class InvertSelection(DirectoryPaneCommand):
	category = 'Selection'
	@run_in_main_thread
	def __call__(self, *args, **kwargs):
		selected = self.pane.get_selected_files()
		self.pane.select_all()
		self.pane.deselect(selected)

class SelectSameExtension(DirectoryPaneCommand):
	category = 'Selection'
	aliases = ('Select same extension', 'Select files with the same extension')

	def __call__(self):
		self._select(self.pane.get_file_under_cursor())

	@run_in_main_thread
	def _select(self, cursor):
		listing = self.pane.get_listing()
		if listing is None or not cursor or dirname(cursor) != listing.location:
			show_status_message('Highlight a file with an extension.', timeout_secs=3)
			return
		index = listing.index_of(url_basename(cursor))
		if index < 0:
			return
		# A search result's keys hold more than the name (a.cpp:1 for a line): compare labels.
		names = listing.display_names if views.is_view(listing.location) else listing.names
		extension = os.path.splitext(names[index])[1].casefold()
		if listing.is_dir_at(index) or not extension:
			show_status_message('Highlight a file with an extension.', timeout_secs=3)
			return
		self.pane.select([join(listing.location, key) for key, name, directory in
			zip(listing.names, names, listing.is_dir) if not directory and os.path.splitext(name)[1].casefold() == extension])

class SelectByPattern(DirectoryPaneCommand):
	category = 'Selection'
	aliases = ('Select by pattern', 'Select group')

	def __call__(self):
		self.pane._widget.begin_pattern_selection(True)

class DeselectByPattern(DirectoryPaneCommand):
	category = 'Selection'
	aliases = ('Deselect by pattern', 'Deselect group')

	def __call__(self):
		self.pane._widget.begin_pattern_selection(False)

class ToggleHiddenFiles(DirectoryPaneCommand):
	category = 'View'

	aliases = ('Toggle hidden files', 'Show / hide hidden files')

	def __call__(self):
		_toggle_hidden_files(self.pane, not _is_showing_hidden_files(self.pane))

class ToggleLiveRefreshDuringFileOperations(ApplicationCommand):
	category = 'Settings'

	aliases = ('Toggle live refresh during file operations',)

	def __call__(self):
		from fman.impl.model.file_watcher import LIVE_REFRESH, SETTINGS, live_refresh_enabled
		from fman.ui import settings_resource
		try:
			with settings_resource(SETTINGS).lock:
				enabled = not live_refresh_enabled()
				settings = load_settings(SETTINGS, default={})
				settings = dict(settings) if isinstance(settings, dict) else {}
				settings[LIVE_REFRESH] = enabled
				save_settings(SETTINGS, settings)
		except (OSError, ValueError) as error:
			show_alert(str(error))
			return
		show_status_message('Live refresh during file operations: ' + ('On' if enabled else 'Off'), timeout_secs=5)

class InitHiddenFilesFilter(DirectoryPaneListener):
	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		# We need to do this somewhere when fman starts. We can't do it in the
		# __init__ of ToggleHiddenFiles, because fman instantiates commands
		# lazily.
		if not _is_showing_hidden_files(self.pane):
			_toggle_hidden_files(self.pane, False)
		else:
			self.pane._set_hidden_files_shown(True)

def _is_showing_hidden_files(pane):
	return _get_pane_info(pane)['show_hidden_files']

def _toggle_hidden_files(pane, value):
	if value:
		pane._remove_filter(_hidden_file_filter)
	else:
		pane._add_filter(_hidden_file_filter)
	_get_pane_info(pane)['show_hidden_files'] = value
	# Consider a scenario where the user:
	#  1. shows hidden files, then
	#  2. reloads plugins.
	# The second step reloads the settings. This reverts 'Panes.json' to the
	# version that was last saved. If we only relied on the save_on_quit
	# functionality of load_json(...), then the last saved version would be the
	# one when fman was last closed. But this does not reflect the fact that we
	# are now showing hidden files. So we flush Panes.json immediately to disk:
	save_json('Panes.json')
	pane._set_hidden_files_shown(value)
	# When we toggle hidden files again, this avoids an error caused by
	# `_remove_filter` being called for a non-active filter.

def _get_pane_info(pane):
	settings = load_json('Panes.json', default=[])
	default = {'show_hidden_files': False}
	pane_index = pane.window.get_panes().index(pane)
	for _ in range(pane_index - len(settings) + 1):
		settings.append(default.copy())
	return settings[pane_index]

def _hidden_file_filter(url):
	scheme, path = splitscheme(url)
	if scheme != 'file://':
		return True
	return not is_hidden(path)

def _snapshot_hidden_file_filter():
	# A search result's Hidden toggle already decided which hidden entries it holds.
	def predicate(listing, index):
		return listing.location.startswith(views.SCHEME) or not listing.attributes_at(index) & 2
	def filter_indices(listing, order, check):
		check()
		if listing.location.startswith(views.SCHEME):
			return order
		return listing._without_attributes(order, 2)
	predicate.filter_indices = filter_indices
	return predicate

_hidden_file_filter.snapshot_filter = _snapshot_hidden_file_filter

class _OpenInPaneCommand(DirectoryPaneCommand):
	category = 'Navigation'
	def __call__(self):
		panes = self.pane.window.get_panes()
		num_panes = len(panes)
		if num_panes < 2:
			raise NotImplementedError()
		this_pane = panes.index(self.pane)
		source_pane = panes[self.get_source_pane(this_pane, num_panes)]
		if source_pane is self.pane:
			# A search result's row opens as its file would: a folder or an archive is
			# browsed, a file shown in its folder (Done/FSPaneArch007.md, part 4).
			cursor = source_pane.get_file_under_cursor()
			to_open = (_row_target(source_pane, cursor) if cursor else None) or \
					  source_pane.get_path()
		else:
			# This for instance happens when the right pane is active and the
			# user asks to "open in the right pane". The source pane in this
			# case is the left pane. The cursor in the left pane is not visible
			# (because the right pane is active) - but it still exists and might
			# be over a directory! If we opened the directory under the cursor,
			# we would thus open a subdirectory of the left pane. That's not
			# what we want. We want to open the directory of the left pane:
			to_open = source_pane.get_path()
		dest_pane = panes[self.get_destination_pane(this_pane, num_panes)]
		dest_pane.run_command('open_directory', {'url': to_open})
	def get_source_pane(self, this_pane, num_panes):
		raise NotImplementedError()
	def get_destination_pane(self, this_pane, num_panes):
		raise NotImplementedError()

class OpenInRightPane(_OpenInPaneCommand):
	def get_source_pane(self, this_pane, num_panes):
		if this_pane == num_panes - 1:
			return this_pane - 1
		return this_pane
	def get_destination_pane(self, this_pane, num_panes):
		return min(this_pane + 1, num_panes - 1)

class OpenInLeftPane(_OpenInPaneCommand):
	def get_source_pane(self, this_pane, num_panes):
		if this_pane > 0:
			return this_pane
		return 1
	def get_destination_pane(self, this_pane, num_panes):
		return max(this_pane - 1, 0)

class ShowVolumes(DirectoryPaneCommand):
	category = 'Navigation'

	aliases = ('Show volumes', 'Show drives')

	def __call__(self, pane_index=None):
		if pane_index is None:
			pane = self.pane
		else:
			pane = self.pane.window.get_panes()[pane_index]
		def callback():
			pane.focus()
			pane.move_cursor_home()
		pane.set_path(_get_volumes_url(), callback=callback)

def _get_volumes_url():
	return 'drives://'

_RECENT_COMMANDS_LIMIT = 3
_COMMAND_PALETTE_HISTORY = 'Command Palette History.json'

def _recent_commands(registered=None, executed=None):
	from fman.ui import settings_resource
	resource = settings_resource(_COMMAND_PALETTE_HISTORY)
	with resource.lock:
		try:
			document = load_json(_COMMAND_PALETTE_HISTORY, default={'recent': []})
			if isinstance(document, dict):
				document = load_json(
					_COMMAND_PALETTE_HISTORY, save_on_quit=True, preserve_on_reload=True
				)
		except (OSError, ValueError, TypeError):
			document = None
		if not isinstance(document, dict):
			if not hasattr(resource, '_command_palette_fallback'):
				resource._command_palette_fallback = {'recent': []}
			document = resource._command_palette_fallback
		entries = document.get('recent', [])
		entries = entries[:256] if isinstance(entries, list) else []
		if executed is not None:
			entries.insert(0, {'kind': executed[0], 'name': executed[1]})
		recent = []
		for entry in entries:
			if not isinstance(entry, dict):
				continue
			kind, name = entry.get('kind'), entry.get('name')
			if kind not in ('pane', 'application') or not isinstance(name, str):
				continue
			if not name.strip() or name != name.strip() or len(name) > 256:
				continue
			identity = kind, name
			if identity in recent or registered is not None and identity not in registered:
				continue
			recent.append(identity)
			if len(recent) == _RECENT_COMMANDS_LIMIT:
				break
		document['recent'] = [{'kind': kind, 'name': name} for kind, name in recent]
		return tuple(recent)

class CommandPalette(DirectoryPaneCommand):
	category = 'Application'

	_MATCHERS = (contains_chars_after_separator(' '), contains_chars)

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self._last_query = ''
		self._last_cmd_name = ''
		self._last_cmd_kind = 'pane'
		self._recent = ()
	def __call__(self):
		registered = {('pane', name) for name in self.pane.get_commands()}
		registered.update(('application', name) for name in get_application_commands())
		self._recent = _recent_commands(registered=registered)
		if self._last_cmd_name:
			initial_suggestions = [
				quicksearch_item.value.identity
				for quicksearch_item in self._suggest_commands(self._last_query)
			]
			try:
				initial_item = initial_suggestions.index((self._last_cmd_kind, self._last_cmd_name))
			except ValueError:
				initial_item = 0
		else:
			initial_item = 0
		result = show_quicksearch(
			self._suggest_commands, query=self._last_query, item=initial_item
		)
		if result:
			query, command = result
			if command:
				self._last_query = query
				self._last_cmd_name = command.name
				self._last_cmd_kind = command.kind
				_recent_commands(executed=command.identity)
				command()
		else:
			self._last_query = self._last_cmd_name = ''
			self._last_cmd_kind = 'pane'
	def _suggest_commands(self, query):
		# Per matcher, an alias match ranks above a match that needs the category.
		buckets = [[] for _ in range(2 * len(self._MATCHERS))]
		key_bindings = load_settings('Key Bindings.yaml', default=[])
		query = query.lower()
		for cmd_name, aliases, category, command in self._get_all_commands():
			prefix = category + ': ' if category else ''
			best = None
			for alias in aliases:
				found = _match_command_alias(self._MATCHERS, alias, prefix, query)
				if found is not None and (best is None or found[0] < best[0]):
					best = found
			if best is None:
				continue
			bucket, alias, label, lowered, positions = best
			highlight = display_positions(label, lowered, positions)
			hint = ', '.join(get_shortcuts_for_command(key_bindings, cmd_name))
			order = len(label if bucket % 2 else alias), label
			buckets[bucket].append((order, QuicksearchItem(command, label, highlight, hint)))
		if query:
			ranked = [item for bucket in buckets
				for _, item in sorted(bucket, key=lambda entry: entry[0])]
		else:
			ranked = sorted((item for bucket in buckets for _, item in bucket),
				key=lambda item: item.title.casefold())
		if not self._recent:
			return ranked
		by_identity = {item.value.identity: item for item in ranked}
		recent_items = []
		for identity in self._recent:
			item = by_identity.pop(identity, None)
			if item is not None:
				hint = item.hint + ' \u00b7 Recent' if item.hint else 'Recent'
				recent_items.append(QuicksearchItem(item.value, item.title, item.highlight, hint))
		return recent_items + [item for item in ranked if item.value.identity in by_identity]
	def _get_all_commands(self):
		result = []
		for cmd_name in self.pane.get_commands():
			if not self.pane.is_command_visible(cmd_name):
				continue
			aliases = self.pane.get_command_aliases(cmd_name)
			category = self.pane.get_command_category(cmd_name)
			command = CommandPaletteItem(self.pane.run_command, cmd_name)
			result.append((cmd_name, aliases, category, command))
		for cmd_name in get_application_commands():
			aliases = get_application_command_aliases(cmd_name)
			category = get_application_command_category(cmd_name)
			command = CommandPaletteItem(run_application_command, cmd_name, 'application')
			result.append((cmd_name, aliases, category, command))
		return result

def _match_command_alias(matchers, alias, prefix, query):
	lower_alias = alias.lower()
	lower_prefix = prefix.lower()
	lower_label = lower_prefix + lower_alias
	label = prefix + alias
	for i, matcher in enumerate(matchers):
		positions = matcher(lower_alias, query)
		if positions is not None:
			return 2 * i, alias, label, lower_label, [index + len(lower_prefix) for index in positions]
		if prefix:
			positions = matcher(lower_label, query)
			if positions is not None:
				return 2 * i + 1, alias, label, lower_label, positions
	return None

class CommandPaletteItem:
	def __init__(self, run_fn, cmd_name, kind='pane'):
		self._run_fn = run_fn
		self.name = cmd_name
		self.kind = kind
	@property
	def identity(self):
		return self.kind, self.name
	def __call__(self):
		self._run_fn(self.name)

class Quit(ApplicationCommand):
	category = 'Application'

	aliases = ('Quit', 'Exit')

	def __call__(self):
		sys.exit(0)

class OpenDataDirectory(DirectoryPaneCommand):
	category = 'Application'
	def __call__(self):
		self.pane.set_path(as_url(DATA_DIRECTORY))

class GoBack(DirectoryPaneCommand):
	category = 'Navigation'
	_ordered = True
	def __call__(self):
		HistoryListener.INSTANCES[self.pane].go_back()

class GoForward(DirectoryPaneCommand):
	category = 'Navigation'
	_ordered = True
	def __call__(self):
		HistoryListener.INSTANCES[self.pane].go_forward()

class ShowPaneHistory(DirectoryPaneCommand):
	category = 'Navigation'
	aliases = ('Show pane history', 'Recent locations')

	_MATCHERS = (
		path_starts_with, basename_starts_with, contains_substring,
		contains_chars
	)

	def __call__(self):
		listener = HistoryListener.INSTANCES.get(self.pane)
		recent = listener.get_recent() if listener is not None else ()
		current_url = self.pane.get_path()
		current_key = _history_key(current_url) if current_url else ''
		entries = []
		seen = set()
		for url in recent:
			item = _format_history_entry(url)
			if item is None:
				continue
			target_url, full_title, tilde_title, base_hint = item
			key = _history_key(target_url)
			if key in seen:
				continue
			seen.add(key)
			is_current = key == current_key or _history_key(url) == current_key
			if is_current:
				hint = 'Current' if not base_hint else 'Current \u00b7 ' + base_hint
			else:
				hint = base_hint
			entries.append((target_url, full_title, tilde_title, hint, is_current))
		if not entries:
			show_status_message('No history for this pane yet.', timeout_secs=3)
			return
		initial_item = 1 if len(entries) > 1 and entries[0][4] else 0
		home_parent = os.path.dirname(os.path.expanduser('~')).lower()
		def get_items(query):
			use_tilde = not (home_parent and query.lower().startswith(home_parent))
			if not query:
				return [
					QuicksearchItem(target_url, tilde_title if use_tilde else full_title, hint=hint)
					for target_url, full_title, tilde_title, hint, _ in entries
				]
			buckets = [[] for _ in self._MATCHERS]
			lower_query = query.lower()
			for target_url, full_title, tilde_title, hint, _ in entries:
				title = tilde_title if use_tilde else full_title
				lower_title = title.lower()
				for i, matcher in enumerate(self._MATCHERS):
					match = matcher(lower_title, lower_query)
					if match is not None:
						buckets[i].append(QuicksearchItem(
							target_url, title,
							highlight=display_positions(title, lower_title, match),
							hint=hint
						))
						break
			return list(chain.from_iterable(buckets))
		result = show_quicksearch(get_items, item=initial_item)
		if not result or not result[1]:
			return
		chosen_url = result[1]
		if _history_key(chosen_url) == current_key:
			return
		if chosen_url.startswith('file://') and not os.path.exists(as_human_readable(chosen_url)):
			if listener is not None:
				listener.remove_recent(chosen_url)
			show_status_message(
				'Location no longer exists: %s' % as_human_readable(chosen_url),
				timeout_secs=4
			)
			return
		if current_url and chosen_url == dirname(current_url):
			go_up(self.pane)
		else:
			self.pane.run_command('open_directory', {'url': chosen_url})

_CASE_INSENSITIVE_SCHEMES = ('file://', 'zip://', '7z://', 'tar://', 'ctar://', 'network://')
_SCHEME_PREFIX = re.compile(r'^[a-zA-Z][a-zA-Z0-9+.-]*://')

def _history_key(url):
	"""Canonical comparison key; separates identity from the live navigation URL."""
	if not isinstance(url, str) or not url:
		return ''
	if views.is_view(url):
		addr = views.address_of(url)
		return addr if addr else url
	if address.is_address(url):
		return url
	lower = url.lower()
	for scheme in _CASE_INSENSITIVE_SCHEMES:
		if lower.startswith(scheme):
			return lower
	return url

def _is_valid_persisted_url(url):
	"""Lexical validation of Session.json history entries (no filesystem I/O)."""
	if not isinstance(url, str) or not url or any(ch in url for ch in '\r\n\0'):
		return False
	if not _SCHEME_PREFIX.match(url):
		return False
	scheme, path = splitscheme(url)
	scheme_lower = scheme.lower()
	if scheme_lower in ('null://', views.SCHEME):
		return False
	if scheme_lower == 'file://':
		return bool(path)
	if scheme_lower == address.SCHEME:
		try:
			address.parse(address.text_of(url))
		except ValueError:
			return False
		return True
	return True

def _format_history_entry(url):
	"""Return (target_url, full_title, tilde_title, hint) for a history URL, or None to omit."""
	if not url or url == 'null://':
		return None
	if url.startswith('file://'):
		full = as_human_readable(url)
		return url, full, unexpand_user(full), ''
	if views.is_view(url):
		addr = views.address_of(url)
		if addr:
			text = address.text_of(addr)
			return url, text, text, 'Search result'
		try:
			view = views.REGISTRY.get(views.split(url)[0])
		except FileNotFoundError:
			return None
		if view.status == views.EXPIRED:
			return None
		title = views.status_title(view) or url
		return url, title, title, 'Search result'
	if address.is_address(url):
		text = address.text_of(url)
		return url, text, text, 'Search result'
	text = as_human_readable(url)
	return url, text, text, ''

class HistoryListener(DirectoryPaneListener):

	INSTANCES = {}

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self._history = History()
		# Set on the thread that runs Back or Forward while it navigates.
		self._own = local()
		self._sync_recent = False
		self.INSTANCES[self.pane] = self
		widget = getattr(self.pane, '_widget', None)
		if widget is not None and hasattr(widget, 'set_session_history_hooks'):
			widget.set_session_history_hooks(
				self.get_session_history, self._history.restore_recent
			)
		if widget is not None and hasattr(widget, 'location_changed') and hasattr(widget, 'get_location'):
			# Record MRU synchronously on Qt so rapid navigations and search keeps never race.
			self._sync_recent = True
			self._widget_ref = weakref.ref(widget)
			widget.location_changed.connect(self._on_qt_location_changed)
			widget.destroyed.connect(self._on_widget_destroyed)
	def _on_qt_location_changed(self, *_):
		widget = self._widget_ref()
		if widget is None:
			return
		path = widget.get_location()
		if path and not views.is_pending(path):
			self._history.record_recent(path)
	def _on_widget_destroyed(self, *_):
		widget = self._widget_ref()
		if widget is not None:
			try:
				widget.location_changed.disconnect(self._on_qt_location_changed)
			except (TypeError, RuntimeError):
				pass
	def get_recent(self):
		return self._history.get_recent()
	def remove_recent(self, url):
		self._history.remove_recent(url)
	def get_session_history(self):
		"""Persistable chronological URLs for Session.json; called only on exit."""
		result = []
		seen = set()
		for url in self._history.get_recent():
			if not url or url == 'null://':
				continue
			if views.is_view(url):
				url = views.address_of(url)
				if not url:
					continue
			if not _is_valid_persisted_url(url):
				continue
			key = _history_key(url)
			if key in seen:
				continue
			seen.add(key)
			result.append(url)
		return result
	def go_back(self):
		try:
			path = self._history.go_back()
		except ValueError:
			return
		self._navigate_to(path)
	def go_forward(self):
		try:
			path = self._history.go_forward()
		except ValueError:
			return
		self._navigate_to(path)
	def _navigate_to(self, path):
		self._own.navigating = True
		try:
			if path == dirname(self.pane.get_path()):
				# Place the cursor at the current directory after going up:
				go_up(self.pane)
			else:
				self.pane.set_path(path)
		finally:
			self._own.navigating = False
	def before_location_change(self, url, sort_column='', ascending=True):
		if not getattr(self._own, 'navigating', False):
			# Another navigation replaces a Back or Forward still loading: record where it goes.
			self._history.navigation_began()
	def on_path_changed(self):
		path = self.pane.get_path()
		# A search the strip shows enters history when it is kept.
		if not views.is_pending(path):
			self._history.path_changed(path, record_recent=not self._sync_recent)

class History:

	MAX_RECENT = 100

	def __init__(self):
		self._paths = []
		self._curr_path = -1
		self._ignore_next_path_change = False
		self._recent = []
		self._recent_lock = Lock()
	def record_recent(self, path):
		if not isinstance(path, str) or not path or path == 'null://':
			return
		key = _history_key(path)
		with self._recent_lock:
			self._recent = [
				existing for existing in self._recent
				if _history_key(existing) != key
			]
			self._recent.insert(0, path)
			if len(self._recent) > self.MAX_RECENT:
				del self._recent[self.MAX_RECENT:]
	def remove_recent(self, path):
		key = _history_key(path)
		if not key:
			return
		with self._recent_lock:
			self._recent = [
				existing for existing in self._recent
				if _history_key(existing) != key
			]
	def restore_recent(self, urls):
		"""Seed chronological history from Session.json before/around startup navigation."""
		if not isinstance(urls, (list, tuple)):
			return
		cleaned = [url for url in urls if _is_valid_persisted_url(url)]
		if not cleaned:
			return
		with self._recent_lock:
			merged = []
			seen = set()
			for url in chain(self._recent, cleaned):
				key = _history_key(url)
				if key in seen:
					continue
				seen.add(key)
				merged.append(url)
				if len(merged) >= self.MAX_RECENT:
					break
			self._recent = merged
	def get_recent(self):
		with self._recent_lock:
			return tuple(self._recent)
	def go_back(self):
		if self._curr_path <= 0:
			raise ValueError()
		self._curr_path -= 1
		self._ignore_next_path_change = True
		return self._paths[self._curr_path]
	def go_forward(self):
		if self._curr_path >= len(self._paths) - 1:
			raise ValueError()
		self._curr_path += 1
		self._ignore_next_path_change = True
		return self._paths[self._curr_path]
	def navigation_began(self):
		"""A navigation Back or Forward did not start: the next location shown is new."""
		self._ignore_next_path_change = False
	def path_changed(self, path, *, record_recent=True):
		if path == 'null://':
			return
		if record_recent:
			self.record_recent(path)
		if self._ignore_next_path_change:
			self._ignore_next_path_change = False
			return
		if 0 <= self._curr_path < len(self._paths) and self._paths[self._curr_path] == path:
			return
		self._curr_path += 1
		del self._paths[self._curr_path:]
		self._paths.append(path)

_THIRDPARTY_PLUGINS_DIR = os.path.join(DATA_DIRECTORY, 'Plugins', 'Third-party')

def _get_thirdparty_plugins():
	return _list_plugins(_THIRDPARTY_PLUGINS_DIR)

def _list_plugins(dir_path):
	try:
		return list(filter(os.path.isdir, listdir_absolute(dir_path)))
	except FileNotFoundError:
		return []

class RemovePlugin(ApplicationCommand):
	category = 'Application'

	aliases = ('Remove plugin', 'Uninstall plugin')

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self._installed_plugins = None
	def __call__(self):
		self._installed_plugins = _get_thirdparty_plugins()
		if not self._installed_plugins:
			show_alert("You don't seem to have any plugins installed.")
		else:
			result = show_quicksearch(self._get_matching_plugins)
			if result:
				plugin_dir = result[1]
				if plugin_dir:
					try:
						unload_plugin(plugin_dir)
					except ValueError as plugin_was_not_loaded:
						pass
					delete(as_url(plugin_dir))
					show_alert(
						'Plugin %r was successfully removed.'
						% os.path.basename(plugin_dir)
					)
	def _get_matching_plugins(self, query):
		for plugin_dir in self._installed_plugins:
			plugin_name = os.path.basename(plugin_dir)
			match = contains_chars(plugin_name.lower(), query.lower())
			if match or not query:
				yield QuicksearchItem(plugin_dir, plugin_name, highlight=match)

class ReloadPlugins(ApplicationCommand):
	category = 'Application'
	def __call__(self):
		plugins = _get_plugins()
		with PreservePanePaths(self.window):
			for plugin in reversed(plugins):
				try:
					unload_plugin(plugin)
				except ValueError as plugin_had_not_been_loaded:
					pass
			for plugin in plugins:
				load_plugin(plugin)
		num_plugins = len(plugins)
		plural = 's' if num_plugins > 1 else ''
		show_status_message(
			'Reloaded %d plugin%s.' % (num_plugins, plural), timeout_secs=2
		)

class PreservePanePaths:
	# When a pane is currently displaying a location with a file system that
	# is "reloaded", its location gets lost. So save the locations and
	# restore them later.
	def __init__(self, window):
		self._window = window
		self._paths_before = []
	def __enter__(self):
		self._paths_before = \
			[pane.get_path() for pane in (self._window.get_panes())]
		return self
	def __exit__(self, exc_type, exc_val, exc_tb):
		for pane, path in zip(self._window.get_panes(), self._paths_before):
			pane.set_path(path)

def _get_plugins():
	return _get_thirdparty_plugins() + _get_user_plugins()

def _get_user_plugins():
	result = []
	settings_plugin = ''
	user_plugins_dir = os.path.join(DATA_DIRECTORY, 'Plugins', 'User')
	for plugin_dir in _list_plugins(user_plugins_dir):
		if os.path.basename(plugin_dir) == 'Settings':
			settings_plugin = plugin_dir
		else:
			result.append(plugin_dir)
	# According to the fman docs, the Settings plugin is loaded last:
	if settings_plugin:
		result.append(settings_plugin)
	return result

class ListPlugins(DirectoryPaneCommand):
	category = 'Application'
	def __call__(self):
		result = show_quicksearch(self._get_matching_plugins)
		if result:
			plugin_dir = result[1]
			if plugin_dir:
				self.pane.set_path(as_url(plugin_dir), onerror=None)
	def _get_matching_plugins(self, query):
		result = []
		for plugin_dir in _get_thirdparty_plugins():
			plugin_name = os.path.basename(plugin_dir)
			match = contains_chars(plugin_name.lower(), query.lower())
			if match or not query:
				result.append(QuicksearchItem(
					plugin_dir, plugin_name, highlight=match
				))
		for plugin_dir in _get_user_plugins():
			plugin_name = os.path.basename(plugin_dir)
			match = contains_chars(plugin_name.lower(), query.lower())
			if match or not query:
				result.append(
					QuicksearchItem(plugin_dir, plugin_name, highlight=match)
				)
		return sorted(result, key=lambda qsi: qsi.title)

try:
	from .explorer_properties import ShowExplorerProperties
except ImportError as e:
	# If we simply refer to `e` below, we get a NameError. This is likely
	# because the captured exception of `except` statements goes out of
	# scope as soon as the except block exits. So introduce a separate
	# variable that does not go out of scope:
	error = e
	class ShowExplorerProperties(DirectoryPaneCommand):
		def __call__(self):
			show_alert(
				'Sorry, the module for displaying file properties %r could '
				'not be loaded. Include your Windows version and architecture '
				'when reporting this problem.'
				% error.name
			)

class UnpackArchive(DirectoryPaneCommand):
	category = 'File'
	aliases = ('Unpack archive', 'Extract archive', 'Unpack here')
	def __call__(self):
		directory = self.pane.get_path()
		try:
			source, name, scheme = _chosen_archive(self.get_chosen_files(), directory)
			destination = join(directory, name)
			if os.path.lexists(as_human_readable(destination)):
				show_alert('Destination already exists: ' + name)
				return
			task = _UnpackArchive(source, scheme + splitscheme(source)[1], destination)
			try:
				submit_task(task)
			except OSError as error:
				show_alert(_unpack_error_text(error, destination))
				return
		except (OSError, ValueError) as error:
			show_alert(_reason(error))
			return
		if task.succeeded:
			show_status_message('Unpacked ' + name, timeout_secs=5)
			try:
				if self.pane.get_path() == directory:
					self.pane.place_cursor_at(destination)
			except (OSError, RuntimeError, ValueError):
				pass

class UnpackArchiveTo(DirectoryPaneCommand):
	category = 'File'
	aliases = ('Unpack to...', 'Unpack archive to...', 'Extract to...')
	def __call__(self):
		directory = self.pane.get_path()
		try:
			source, name, scheme = _chosen_archive(self.get_chosen_files(), directory)
		except (OSError, ValueError) as error:
			show_alert(_reason(error))
			return
		default = _get_opposite_pane(self.pane).get_path()
		if splitscheme(default)[0] != 'file://':
			default = directory
		text, ok = show_prompt('Unpack %s to' % basename(source), as_human_readable(default))
		if not (text and text.strip() and ok):
			return
		destination = _from_human_readable(text.strip(), directory, directory)
		try:
			if splitscheme(destination)[0] != 'file://':
				raise ValueError('Unpack to... requires a local folder.')
			path = os.path.normpath(as_human_readable(destination))
			destination = as_url(path)
			into = os.path.isdir(path)
			if not into and os.path.lexists(path):
				raise ValueError('Destination already exists: ' + os.path.basename(path))
			task = _UnpackArchive(source, scheme + splitscheme(source)[1], destination, into)
			try:
				submit_task(task)
			except OSError as error:
				show_alert(_unpack_error_text(error, destination))
				return
		except (OSError, ValueError) as error:
			show_alert(_reason(error))
			return
		if task.succeeded:
			show_status_message('Unpacked ' + basename(source), timeout_secs=5)

def _chosen_archive(chosen, directory):
	"""(archive URL, folder name, scheme) of the one archive chosen for Unpack."""
	if len(chosen) != 1:
		raise ValueError('Choose exactly one archive to unpack.')
	source = chosen[0]
	if splitscheme(directory)[0] != 'file://' or splitscheme(source)[0] != 'file://':
		raise ValueError('Unpack requires a local archive in the current folder.')
	if not samefile(dirname(source), directory) or is_dir(source):
		raise ValueError('Choose an archive file directly inside the current folder.')
	settings = load_settings('AppSettings.yaml', default={})
	handlers = settings.get('archive_handlers') if isinstance(settings, Mapping) else None
	name, scheme = _unpack_archive_name(basename(source), handlers)
	return source, name, scheme

def _unpack_archive_name(file_name, handlers):
	if not isinstance(handlers, Mapping) or any(
		not isinstance(suffix, str) or not suffix.startswith('.') or len(suffix) < 2 or
		suffix != suffix.lower() or not isinstance(scheme, str) or
		not scheme.endswith('://') or len(scheme) <= 3
		for suffix, scheme in handlers.items()
	):
		raise ValueError('Invalid archive_handlers in AppSettings.yaml.')
	match = _get_archive_handler(file_name, handlers)
	if match is None:
		raise ValueError('This archive format is not supported.')
	suffix, scheme = match
	name = file_name[:-len(suffix)]
	if name in ('', '.', '..'):
		raise ValueError('The archive name does not produce a valid folder name.')
	return name, scheme

class _UnpackArchive(Task):
	def __init__(self, source, archive, destination, into=False):
		super().__init__('Unpacking ' + basename(source), size=0)
		self._source = source
		self._archive = archive
		self._destination = destination
		self._into = into
		self.succeeded = False
	def __call__(self):
		from core.fs.zip import Extract
		self.check_canceled()
		children = list(prepare_copy(self._archive, self._destination))
		if len(children) != 1 or type(children[0]) is not Extract:
			raise UnsupportedOperation('This archive handler does not support safe Unpack.')
		require = children[0].require_existing_directory if self._into else \
			children[0].require_new_directory
		require(as_human_readable(self._source), as_human_readable(self._destination))
		self.set_size(sum(child.get_size() for child in children))
		for child in children:
			self.check_canceled()
			self.run(child)
		self.succeeded = True

def _unpack_error_text(error, destination):
	path = as_human_readable(destination)
	if isinstance(error, (FileExistsError, PermissionError)) and error.filename2 and \
		os.path.normcase(os.path.normpath(error.filename2)) == os.path.normcase(os.path.normpath(path)):
		try:
			if os.path.lexists(path):
				return 'Destination already exists: ' + basename(destination)
		except OSError:
			pass
	return _reason(error)

class Pack(DirectoryPaneCommand):
	category = 'File'

	aliases = 'Pack to archive (.zip, .7z, .tar)', 'Compress...'

	def __call__(self):
		files = self.get_chosen_files()
		if not files:
			show_alert('No file is selected!')
			return
		if len(files) == 1:
			dest_name = PurePath(basename(files[0])).stem + '.zip'
		else:
			scheme, path = splitscheme(self.pane.get_path())
			path = path.rstrip('/')
			folder_name = basename(scheme + path)
			if scheme == 'file://' and re.fullmatch('[A-Za-z]:', path):
				folder_name = path[0]
			dest_name = (folder_name or 'archive') + '.zip'
		dest_dir = self._get_dest_dir()
		dest_url = join(dest_dir, dest_name)
		suggested_dst, selection_start, selection_end = \
			get_dest_suggestion(dest_url)
		dest, ok = show_prompt(
			'Pack %s to (.zip, .7z, .tar):' % _describe(files), suggested_dst,
			selection_start, selection_end
		)
		if dest and ok:
			from core.fs.zip import PackArchive
			dest = _from_human_readable(dest, dest_dir, self.pane.get_path())
			archive_type = PackArchive.TYPES.get(_get_handler_for_archive(basename(dest)))
			if not archive_type:
				show_alert('Sorry, but this archive format is not supported.')
				return
			if any(splitscheme(url)[0] != 'file://' for url in [*files, dest]):
				show_alert('Pack requires local files and a local destination folder.')
				return
			path = as_human_readable(dest)
			if os.path.lexists(path):
				show_alert('Destination already exists: ' + basename(path))
				return
			try:
				submit_task(PackArchive([as_human_readable(url) for url in files], path, archive_type))
			except OSError as error:
				show_alert(_reason(error))
	def _get_dest_dir(self):
		return _get_opposite_pane(self.pane).get_path()
	def is_visible(self):
		return bool(self.pane.get_file_under_cursor())

class PackHere(Pack):
	aliases = ('Pack here', 'Compress here')

	def _get_dest_dir(self):
		return self.pane.get_path()

def _get_handler_for_archive(file_name):
	match = _get_archive_handler(file_name)
	return match[1] if match else None

def _get_archive_handler(file_name, handlers=None):
	if handlers is None:
		settings = load_settings('AppSettings.yaml', default={})
		handlers = settings.get('archive_handlers', {})
	archive_types = sorted(
		handlers.items(),
		key=lambda tpl: -len(tpl[0])
	)
	for suffix, scheme in archive_types:
		if file_name.lower().endswith(suffix):
			return suffix, scheme

class ArchiveOpenListener(DirectoryPaneListener):
	def on_command(self, command_name, args):
		if command_name in ('open_file', 'open_directory'):
			url = args['url']
			try:
				scheme, path = splitscheme(url)
			except (KeyError, ValueError):
				return None
			if scheme == 'file://':
				new_scheme = _get_handler_for_archive(basename(path))
				if new_scheme:
					try:
						if is_dir(url):
							return None
					except OSError:
						return None
					new_args = dict(args)
					new_args['url'] = new_scheme + path
					return 'open_directory', new_args

class Reload(DirectoryPaneCommand):
	category = 'View'

	aliases = ('Reload', 'Refresh')

	def __call__(self):
		url = self.pane.get_path()
		if views.is_view(url):
			# A search result reruns its chain; reloading a pane only redisplays it.
			try:
				views.REGISTRY.rerun(views.split(url)[0])
			except (KeyError, FileNotFoundError):
				self.pane.reload()
		else:
			self.pane.reload()

# Commands that need the pane's own folder, or that change files without the checks of a
# search result (Done/FSPaneArch006.md), refuse in one.
_VIEW_REFUSED = frozenset(('cut', 'paste', 'paste_cut',
	'create_directory', 'new_empty_file', 'create_and_edit_file', 'duplicate_file', 'pack', 'pack_here',
	'unpack_archive', 'unpack_archive_to', 'symlink'))

class SearchResultListener(DirectoryPaneListener):
	def on_command(self, command_name, args):
		if command_name in _VIEW_REFUSED and views.is_view(self.pane.get_path()):
			return 'search_result_read_only', {}

class SearchResultReadOnly(DirectoryPaneCommand):
	category = 'File'
	def __call__(self):
		show_alert(views.READ_ONLY)
	def is_visible(self):
		return False

class EditSearch(DirectoryPaneCommand):
	category = 'Search'
	aliases = ('Edit search', 'Edit the search of this result')

	def __call__(self):
		url = self.pane.get_path()
		if not views.is_view(url):
			show_status_message('Edit search works in a search result (Shift+F7 or Alt+F7).', timeout_secs=3)
			return
		try:
			view = views.REGISTRY.get(views.split(url)[0])
		except FileNotFoundError:
			return
		self.pane._widget.open_search_strip(view.step.kind, self.pane, view.number)
	def is_visible(self):
		return views.is_view(self.pane.get_path())

class SwitchPanes(DirectoryPaneCommand):
	category = 'View'
	def __call__(self, pane_index=None):
		if _switch_quick_view(self.pane, pane_index):
			return
		if pane_index is None:
			pane = _get_opposite_pane(self.pane)
		else:
			pane = self.pane.window.get_panes()[pane_index]
		pane.focus()

class SyncPaneLocation(DirectoryPaneCommand):
	category = 'View'
	aliases = ('Sync pane location',)

	def __call__(self):
		if not self.is_visible():
			show_status_message('No other pane to sync.', timeout_secs=3)
			return
		path = self.pane.get_path()
		if path == 'null://':
			show_status_message('No location to sync.', timeout_secs=3)
			return
		opposite_pane = _get_opposite_pane(self.pane)
		if opposite_pane.get_path() != path:
			opposite_pane.set_path(path)

	def is_visible(self):
		return len(self.pane.window.get_panes()) > 1

class SwapPanes(DirectoryPaneCommand):
	category = 'View'
	aliases = ('Swap pane locations',)

	def is_visible(self):
		return len(self.pane.window.get_panes()) > 1

	def __call__(self):
		if not self.is_visible():
			show_status_message('No other pane to swap.', timeout_secs=3)
			return
		left, right = self.pane.window.get_panes()[:2]
		left_url, right_url = left.get_path(), right.get_path()
		if 'null://' in (left_url, right_url):
			show_status_message('Both panes need a location to swap.', timeout_secs=3)
			return
		if left_url != right_url:
			left.set_path(right_url)
			right.set_path(left_url)

class SortByColumn(DirectoryPaneCommand):
	category = 'View'

	_MATCHERS = (contains_chars_after_separator(' '), contains_chars)

	def __call__(self, column_index=None):
		columns = self.pane.get_columns()
		if column_index is None:
			curr_sort_col = self.pane.get_sort_column()[0]
			curr_sort_col_index = columns.index(curr_sort_col)
			result = show_quicksearch(
				lambda q: self._get_items(columns, q), item=curr_sort_col_index
			)
			if result and result[1] is not None:
				column_index = columns.index(result[1])
		if column_index is not None:
			column = columns[column_index]
			sort_column, sort_column_is_ascending = self.pane.get_sort_column()
			if column == sort_column:
				ascending = not sort_column_is_ascending
			else:
				ascending = True
			self.pane.set_sort_column(column, ascending)
	def _get_items(self, columns, query):
		result = [[] for _ in self._MATCHERS]
		for col_qual_name in columns:
			col_name = col_qual_name.rsplit('.', 1)[1]
			for i, matcher in enumerate(self._MATCHERS):
				highlight = matcher(col_name.lower(), query.lower())
				if highlight is not None:
					item = QuicksearchItem(col_qual_name, col_name, highlight)
					result[i].append(item)
					break
		return chain.from_iterable(result)

class RememberSortSettings(DirectoryPaneListener):
	def before_location_change(self, url, sort_column='', ascending=True):
		self._remember_curr_sort_column()
		if url.startswith(address.SCHEME):
			# An address becomes a search result, whose sort lives with it.
			return
		if views.is_view(url):
			# A search result's sort lives with it for the session, not in Sort Settings.json.
			try:
				sort = views.REGISTRY.get(views.split(url)[0]).sort
			except FileNotFoundError:
				return
			return None if sort is None else (url, sort[0], sort[1])
		try:
			# Consider: We're at zip:///foo.zip and go up. This moves us to
			# zip:/// - which resolves to file:///. The sort settings will have
			# been saved for this latter URL. So we have to resolve(...) to go
			# from the former to the latter:
			url_resolved = resolve(url)
		except OSError:
			url_resolved = url
		settings = load_json('Sort Settings.json', default={})
		try:
			data = settings[url_resolved]
		except KeyError:
			return
		remembered_col, remembered_asc = data['column'], data['is_ascending']
		# Note that we return `url` here, not `url_resolved`. This is eg.
		# because we don't want to rewrite C:\Windows\System32 -> ...\SysWOW64.
		return url, remembered_col, remembered_asc
	def _remember_curr_sort_column(self):
		column, is_ascending = self.pane.get_sort_column()
		url = self.pane.get_path()
		if views.is_view(url):
			views.REGISTRY.set_sort(views.split(url)[0], (column, is_ascending))
			return
		settings = load_json('Sort Settings.json', default={})
		default = (self.pane.get_columns()[0], True)
		if (column, is_ascending) == default:
			if url not in settings:
				return
			del settings[url]
		else:
			updated = {
				'column': column,
				'is_ascending': is_ascending
			}
			if settings.get(url) == updated:
				return
			settings[url] = updated
		save_json('Sort Settings.json')

class Minimize(ApplicationCommand):
	category = 'Application'
	def __call__(self):
		self.window.minimize()

class ResetWindowGeometry(ApplicationCommand):
	category = 'Application'
	aliases = ('Reset window geometry',)
	def __call__(self):
		from fman.impl.application_context import get_application_context
		get_application_context().session_manager.reset_window_geometry(
			self.window
		)

class LocationBarListener(DirectoryPaneListener):
	def on_location_bar_clicked(self):
		url = self.pane.get_path()
		if views.is_view(url):
			# A search result: Go To with its address, to copy, edit or keep it.
			search = views.address_of(url)
			if search is None:
				show_status_message(views.NO_ADDRESS, timeout_secs=5)
			else:
				self.pane.run_command('go_to', {'query': address.text_of(search)})
			return
		if _is_file_url(url):
			path = as_human_readable(url)
			self.pane.run_command('go_to', {'query': path})
			ctrl = 'Ctrl'
			show_status_message(
				'Hint: You can also press %s+P to open GoTo. If you merely '
				'want to copy the current path, close GoTo, then press '
				'Backspace followed by F11.' % ctrl, timeout_secs=15
			)

class OpenWith(DirectoryPaneCommand):
	category = 'File'

	aliases = 'Open with...',

	_OTHER = 'Other...'

	def __call__(self, app=None):
		files, error_msg = self._get_chosen_files()
		if error_msg:
			show_alert(error_msg)
			return
		is_first_execution = not _load_apps()
		if is_first_execution:
			app = _add_app()
			if app:
				_open_files_with_app(files, app)
		else:
			if app is None:
				ShowAppsForOpening(files).show()
			else:
				_open_files_with_app(files, app)
	def _get_chosen_files(self):
		urls = _files_of_rows(self)
		if not urls:
			return [], 'No file is selected!'
		files = []
		for url in urls:
			try:
				url_resolved = resolve(url)
			except OSError:
				pass
			else:
				scheme, path = splitscheme(url_resolved)
				if scheme != 'file://':
					return \
						[], 'Sorry, opening %s files is not supported.' % scheme
				files.append(as_human_readable(url_resolved))
		return files, ''
	def is_visible(self):
		pane = self.pane
		location = pane.get_path()
		return (_is_file_url(location) or views.is_view(location)) and pane.get_file_under_cursor()

def _open_files_with_app(files, app):
	associations = _load_file_associations()
	for file_path in files:
		file_name = os.path.basename(file_path)
		try:
			extension = file_name[file_name.rindex('.'):]
		except ValueError:
			extension = ''
		ext_assocs = associations.setdefault(extension, {})
		ext_assocs[app] = ext_assocs.get(app, 0) + 1
	_save_file_associations()
	apps = _load_apps()
	try:
		app_path = apps[app]
	except KeyError:
		# We don't expect this to happen. But JSON files are always susceptible
		# by becoming corrupted, eg. when the user edits them.
		show_alert('Could not find the configuration for %s.' % app)
		return
	Popen(**get_popen_kwargs_for_opening(files, with_=app_path))

def _load_file_associations():
	return load_json('File Associations.json', {})

def _save_file_associations():
	save_json('File Associations.json')

def _load_apps():
	return load_json('Apps.json', {})

def _save_apps():
	save_json('Apps.json')

def _add_app():
	app_path = _show_app_open_dialog('Pick an application')
	if not app_path:
		return
	app_name = os.path.basename(app_path).split('.')[0].capitalize()
	app_name, ok = show_prompt(
		'Please enter a name for the application:', app_name
	)
	if not ok or not app_name:
		return
	apps = _load_apps()
	apps[app_name] = app_path
	_save_apps()
	return app_name

class QuicksearchScreen:

	_MATCHERS = (contains_chars_after_separator(' '), contains_chars)

	def show(self):
		options = list(self.get_options())
		choice = show_quicksearch(lambda q: self._filter_options(options, q))
		# Enter without a matching item is a cancel, as Escape is:
		if choice and choice[1] is not None:
			self.on_selected(choice[1])
		else:
			self.on_cancelled()
	def get_options(self):
		raise NotImplementedError()
	def on_selected(self, option):
		raise NotImplementedError()
	def on_cancelled(self):
		pass
	def _filter_options(self, options, query):
		already_yielded = set()
		for matcher in self._MATCHERS:
			for option in options:
				match = matcher(option.lower(), query.lower())
				if match or not query:
					if option not in already_yielded:
						yield QuicksearchItem(option, highlight=match)
						already_yielded.add(option)

class ShowAppsForOpening(QuicksearchScreen):

	_CONFIGURE = 'Configure...'

	def __init__(self, files):
		super().__init__()
		self._files = files
	def get_options(self):
		file_associations = sorted(
			_load_file_associations().items(),
			key=lambda tpl: len(tpl[0]), reverse=True
		)
		already_yielded = set()
		for file_path in self._files:
			fname = os.path.basename(file_path)
			for suffix, associations in file_associations:
				if fname.endswith(suffix) and (suffix or '.' not in fname):
					for app, count in sorted(
						associations.items(), key=lambda tpl: tpl[1],
						reverse=True
					):
						if app not in already_yielded:
							yield app
							already_yielded.add(app)
		for app in sorted(_load_apps()):
			if app not in already_yielded:
				yield app
		yield self._CONFIGURE
	def on_selected(self, option):
		if option == self._CONFIGURE:
			Configure(self._files).show()
		else:
			_open_files_with_app(self._files, option)

class Configure(QuicksearchScreen):

	_ADD_APP = 'Add app...'
	_EDIT_APP = 'Edit app...'
	_REMOVE_APP = 'Remove app...'

	def __init__(self, files):
		super().__init__()
		self._files = files
	def get_options(self):
		yield self._ADD_APP
		yield self._EDIT_APP
		yield self._REMOVE_APP
	def on_selected(self, option):
		if option == self._ADD_APP:
			app = _add_app()
			if app:
				_open_files_with_app(self._files, app)
		elif option == self._EDIT_APP:
			EditApp(self._files).show()
		elif option == self._REMOVE_APP:
			RemoveApp(self._files).show()
	def on_cancelled(self):
		ShowAppsForOpening(self._files).show()

class EditApp(QuicksearchScreen):
	def __init__(self, files):
		super().__init__()
		self._files = files
	def get_options(self):
		yield from sorted(_load_apps())
	def on_selected(self, app):
		new_name, ok = \
			show_prompt('Enter the new name for the application:', app)
		if not ok or not new_name:
			Configure(self._files).show()
			return
		apps = _load_apps()
		app_path = apps[app]
		new_path = show_file_open_dialog(
			"Pick an executable", app_path,
			'Applications (*.exe)'
		)
		if not new_path:
			Configure(self._files).show()
			return
		del apps[app]
		apps[new_name] = new_path
		_save_apps()
		associations = _load_file_associations()
		for suffix, app_counts_for_suffix in associations.items():
			try:
				app_counts_for_suffix[new_name] = app_counts_for_suffix.pop(app)
			except KeyError:
				pass
		_save_file_associations()
		show_alert('%s was updated.' % new_name)
	def on_cancelled(self):
		Configure(self._files).show()

class RemoveApp(QuicksearchScreen):
	def __init__(self, files):
		super().__init__()
		self._files = files
	def get_options(self):
		yield from sorted(_load_apps())
	def on_selected(self, app):
		apps = _load_apps()
		del apps[app]
		_save_apps()
		associations = _load_file_associations()
		for suffix, apps in list(associations.items()):
			apps.pop(app, None)
			if not apps:
				del associations[suffix]
		_save_file_associations()
		show_alert('%s was removed from your favorite apps.' % app)
	def on_cancelled(self):
		Configure(self._files).show()

class CompareDirectories(DirectoryPaneCommand):
	category = 'Tools'
	def __call__(self):
		this = self.pane
		panes = this.window.get_panes()
		this_index = panes.index(this)
		other_index = (this_index + 1) % len(panes)
		left = panes[min(this_index, other_index)]
		right = panes[max(this_index, other_index)]
		try:
			left_url, right_url = left.get_path(), right.get_path()
			left_names, right_names = set(iterdir(left_url)), set(iterdir(right_url))
		except OSError as error:
			show_alert('Could not compare directories: ' + str(error))
			return
		left_only, right_only = left_names - right_names, right_names - left_names
		left.clear_selection()
		right.clear_selection()
		left.select(join(left_url, name) for name in left_only)
		right.select(join(right_url, name) for name in right_only)
		res_left = len(left.get_selected_files())
		res_right = len(right.get_selected_files())
		if not left_only and not right_only:
			message = 'The directories contain the same file <em>names</em>.' \
			          '<br/>(Did not compare contents, Size or Modified.)'
		elif res_left == res_right == 0:
			message = 'The directories contain different file names, but none of ' \
			          'the differences can currently be selected.'
		else:
			msg_parts = []
			def report(count, side, opposite):
				if count:
					msg_parts.append(
						'Selected %d visible file%s in the %s pane not present on the %s.'
						% (count, '' if count == 1 else 's', side, opposite)
					)
			report(res_left, 'left', 'right')
			report(res_right, 'right', 'left')
			if res_left < len(left_only) or res_right < len(right_only):
				msg_parts.append(
					'The remaining differences are hidden, filtered, or otherwise not selectable.'
				)
			message = '<br/>'.join(msg_parts)
		show_alert(message)
class none(DirectoryPaneCommand):
	"""
	Assign key bindings to this command to effectively deactivate them.
	This is a DirectoryPaneCommand because ApplicationCommand currently does not
	support is_visible().
	"""
	def __call__(self):
		pass
	def is_visible(self):
		return False


class GoToRootOfCurrentDrive(DirectoryPaneCommand):
	category = 'Navigation'
	def __call__(self):
		url = _folder_of(self.pane.get_path())
		scheme = splitscheme(url)[0]
		if scheme == 'file://':
			dest = as_url(PurePath(as_human_readable(url)).anchor)
		else:
			dest = scheme
		try:
			self.pane.set_path(dest)
		except FileNotFoundError:
			pass