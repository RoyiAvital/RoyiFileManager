from . import clipboard
from .url import dirname as _url_dirname
from .listing import LocationInfo
from fbs_runtime.build_settings import get_build_settings
from .impl.task import StubProgressDialog, ChildProgressDialog
from contextlib import contextmanager
from fbs_runtime import platform
from os import getenv
from os.path import abspath, dirname, join
from PyQt5.QtWidgets import QMessageBox
from threading import local

import re
import sys

__all__ = [
	'ApplicationCommand', 'DirectoryPaneCommand', 'DirectoryPaneListener',
	'load_json', 'save_json', 'load_settings', 'save_settings',
	'show_alert', 'show_prompt', 'show_status_message', 'clear_status_message',
	'show_file_open_dialog',
	'show_quicksearch', 'QuicksearchItem',
	'get_application_commands', 'run_application_command',
	'get_application_command_aliases', 'get_application_command_category',
	'load_plugin', 'unload_plugin',
	'clipboard',
	'submit_task', 'Task',
	'PLATFORM', 'APP_VERSION', 'DATA_DIRECTORY',
	'OK', 'CANCEL', 'YES', 'NO', 'YES_TO_ALL', 'NO_TO_ALL', 'ABORT'
]

YES = QMessageBox.Yes
NO = QMessageBox.No
YES_TO_ALL = QMessageBox.YesToAll
NO_TO_ALL = QMessageBox.NoToAll
ABORT = QMessageBox.Abort
OK = QMessageBox.Ok
CANCEL = QMessageBox.Cancel

APP_VERSION = get_build_settings()['version']

PLATFORM = platform.name()

def _get_data_directory():
	override = getenv('ROYIFILEMANAGER_USER_SETTINGS')
	if override:
		return abspath(override)
	if getattr(sys, 'frozen', False):
		application_dir = dirname(sys.executable)
	else:
		application_dir = dirname(dirname(dirname(dirname(dirname(__file__)))))
	return join(application_dir, 'UserSettings')


DATA_DIRECTORY = _get_data_directory()

class ApplicationCommand:

	category = ''

	def __init__(self, window):
		self.window = window
	def __call__(self, *args, **kwargs):
		raise NotImplementedError()
	@property
	def aliases(self):
		return re.sub(r'([a-z])([A-Z])', r'\1 \2', self.__class__.__name__) \
				   .lower().capitalize(),

def _set_path_onerror(e, url):
	if isinstance(e, FileNotFoundError):
		return _url_dirname(url)
	raise

class DirectoryPane:
	def __init__(self, window, widget, command_registry):
		self.window = window
		self._widget = widget
		self._command_registry = command_registry
		self._listeners = []
		self._command_context = local()

	def _add_listener(self, listener):
		self._listeners.append(listener)
	def _broadcast(self, event, *args):
		for listener in self._listeners:
			getattr(listener, event)(*args)

	def get_commands(self):
		return self._command_registry.get_commands()
	def on_path_changed(self, callback):
		from fman.impl.util.qt.thread import run_in_main_thread
		if not callable(callback):
			raise TypeError('The pane-path callback must be callable.')
		@run_in_main_thread
		def register():
			active_callback = callback
			def changed(*args):
				if active_callback is not None:
					active_callback()
			self._widget.location_changed.connect(changed)
			@run_in_main_thread
			def unsubscribe():
				nonlocal active_callback
				active_callback = None
				try:
					self._widget.location_changed.disconnect(changed)
				except (RuntimeError, TypeError):
					pass
			return unsubscribe
		return register()
	def on_closed(self, callback):
		from fman.impl.util.qt.thread import run_in_main_thread
		if not callable(callback):
			raise TypeError('The pane-close callback must be callable.')
		@run_in_main_thread
		def register():
			active_callback = callback
			def closed():
				nonlocal active_callback
				pending, active_callback = active_callback, None
				if pending is not None:
					pending()
			self._widget.destroyed.connect(closed)
			@run_in_main_thread
			def unsubscribe():
				nonlocal active_callback
				active_callback = None
				try:
					self._widget.destroyed.disconnect(closed)
				except (RuntimeError, TypeError):
					pass
			return unsubscribe
		return register()
	def run_command(self, name, args=None):
		if args is None:
			args = {}
		while True:
			for listener in self._listeners:
				rewritten = listener.on_command(name, args)
				if rewritten:
					name, args = rewritten
					break
			else:
				break
		return self._command_registry.execute_command(name, args, self)
	def _cancel_selection_preview(self):
		if self._widget is not None:
			self._widget.cancel_pattern_selection()
	def get_command_aliases(self, command_name):
		return self._command_registry.get_command_aliases(command_name)
	def get_command_category(self, command_name):
		return self._command_registry.get_command_category(command_name)
	def is_command_visible(self, command_name):
		return self._command_registry.is_command_visible(command_name, self)

	def _add_filter(self, filter_):
		self._widget.add_filter(filter_)
	def _remove_filter(self, filter_):
		self._widget.remove_filter(filter_)
	def _set_hidden_files_shown(self, value):
		self._widget.set_hidden_files_shown(value)

	def get_selected_files(self):
		return self._widget.get_selected_files()
	def _get_rows(self):
		"""(the marked rows, the cursor's row, the listing they come from), read together on
		the Qt thread: a search result's rows resolve against what the pane shows
		(Done/FSPaneArch006.md)."""
		selected, cursor, listing = self._widget.get_chosen_rows()
		override = getattr(self._command_context, 'cursor', ())
		return selected, override[0] if override else cursor, listing
	def get_file_under_cursor(self):
		override = getattr(self._command_context, 'cursor', ())
		if override:
			return override[0]
		return self._widget.get_file_under_cursor()
	def move_cursor_down(self, toggle_selection=False):
		self._widget.move_cursor_down(toggle_selection)
	def move_cursor_up(self, toggle_selection=False):
		self._widget.move_cursor_up(toggle_selection)
	def move_cursor_home(self, toggle_selection=False):
		self._widget.move_cursor_home(toggle_selection)
	def move_cursor_end(self, toggle_selection=False):
		self._widget.move_cursor_end(toggle_selection)
	def move_cursor_page_down(self, toggle_selection=False):
		self._widget.move_cursor_page_down(toggle_selection)
	def move_cursor_page_up(self, toggle_selection=False):
		self._widget.move_cursor_page_up(toggle_selection)
	def place_cursor_at(self, file_url):
		self._widget.place_cursor_at(file_url)
	# TODO: Rename to get_location()
	def get_path(self):
		return self._widget.get_location()
	def _target_location(self):
		"""Where the pane goes while a navigation loads, else get_path(): Go Up starts there."""
		return self._widget.get_target_location()
	def _navigation_stamp(self):
		return self._widget.navigation_stamp()
	def get_listing(self):
		return self._widget.get_listing()
	def get_location_info(self) -> LocationInfo | None:
		return self._widget.get_location_info()
	# TODO: Rename to set_location(...)
	def set_path(self, dir_url, callback=None, onerror=_set_path_onerror):
		from fman.impl.navigation import current_request
		request = current_request()
		if request and (not request.active or request.pane is not self):
			request.fail('Navigation no longer belongs to the invoking pane.')
			return
		args = dir_url, '', True
		while True:
			for listener in self._listeners:
				rewritten = listener.before_location_change(*args)
				if rewritten and rewritten != args:
					args = rewritten
					break
			else:
				break
		self._widget.set_location(args[0], args[1], args[2], callback, onerror)
	def reload(self, on_done=None):
		if on_done is not None and not callable(on_done):
			raise TypeError('Reload completion must be callable.')
		if on_done is None:
			self._widget.reload()
		else:
			self._widget.reload(on_done=on_done)
	def edit_name(self, file_url, selection_start=0, selection_end=None):
		self._widget.edit_name(file_url, selection_start, selection_end)
	def select_all(self):
		self._widget.select_all()
	def clear_selection(self):
		self._widget.clear_selection()
	def toggle_selection(self, file_url):
		self._widget.toggle_selection(file_url)
	def select(self, file_urls):
		self._widget.select(file_urls, ignore_errors=True)
	def deselect(self, file_urls):
		self._widget.deselect(file_urls, ignore_errors=True)
	def focus(self):
		self._widget.focus()
	def get_columns(self):
		return self._widget.get_columns()
	def set_sort_column(self, column, ascending=True):
		self._widget.set_sort_column(column, ascending)
	def get_sort_column(self):
		return self._widget.get_sort_column()
	@contextmanager
	def _override_file_under_cursor(self, value):
		previous = getattr(self._command_context, 'cursor', ())
		self._command_context.cursor = (value,)
		try:
			yield
		finally:
			self._command_context.cursor = previous

class Window:
	def __init__(self, widget, panecmd_registry):
		self._widget = widget
		self._panecmd_registry = panecmd_registry
		self._panes = []
	def get_panes(self):
		return self._panes
	def minimize(self):
		self._widget.minimize()
	def reset_geometry(self, width, height):
		self._widget.reset_geometry(width, height)
	def set_extended_status_bar(self, settings):
		self._widget.set_extended_status_bar(settings)
	def add_pane(self):
		pane_widget = self._widget.add_pane()
		pane = DirectoryPane(self, pane_widget, self._panecmd_registry)
		self._panes.append(pane)
		_get_controller().register_pane(pane_widget, pane)
		return pane

class DirectoryPaneCommand:

	category = ''

	def __init__(self, pane):
		self.pane = pane
	def __call__(self, *args, **kwargs):
		raise NotImplementedError()
	def is_visible(self):
		return True
	def get_chosen_files(self):
		selected_files = self.pane.get_selected_files()
		if selected_files:
			return selected_files
		file_under_cursor = self.pane.get_file_under_cursor()
		if file_under_cursor:
			return [file_under_cursor]
		return []

class DirectoryPaneListener:
	def __init__(self, pane):
		self.pane = pane
	def on_doubleclicked(self, file_url):
		pass
	def on_name_edited(self, file_url, new_name):
		pass
	# TODO: Rename to after_location_change()
	def on_path_changed(self):
		pass
	def before_location_change(self, url, sort_column='', ascending=True):
		pass
	def on_files_dropped(self, file_urls, dest_dir, is_copy_not_move):
		pass
	def on_command(self, command_name, args):
		pass
	def on_location_bar_clicked(self):
		pass

def load_json(name, default=None, save_on_quit=False, *, preserve_on_reload=False):
	"""Load merged JSON; optionally retain the cached value across plug-in reloads.

	RoyiFileManager's preserve_on_reload option keeps in-memory state until exit
	or an explicit save_json replacement. Ordinary settings continue to reload.
	"""
	return _get_plugin_support().load_json(
		name, default, save_on_quit, preserve_on_reload=preserve_on_reload
	)

def save_json(name, value=None):
	return _get_plugin_support().save_json(name, value)

def load_settings(name, default=None, save_on_quit=False):
	"""Load layered YAML settings ('Name.yaml'); user files may contain comments."""
	_check_settings_name(name)
	return _get_plugin_support().load_json(name, default, save_on_quit)

def save_settings(name, value=None):
	"""Save the user layer of 'Name.yaml', keeping comments on retained keys."""
	_check_settings_name(name)
	return _get_plugin_support().save_json(name, value)

def _check_settings_name(name):
	if not name.lower().endswith('.yaml'):
		raise ValueError('Settings names end with .yaml: %r' % name)

def show_alert(text, buttons=OK, default_button=OK):
	return _get_ui().show_alert(text, buttons, default_button)

def show_prompt(text, default='', selection_start=0, selection_end=None):
	return _get_ui().show_prompt(text, default, selection_start, selection_end)

def show_status_message(text, timeout_secs=None):
	return _get_ui().show_status_message(text, timeout_secs)

def clear_status_message():
	return _get_ui().clear_status_message()

def show_file_open_dialog(caption, dir_path, filter_text=''):
	return _get_ui().show_file_open_dialog(caption, dir_path, filter_text)

def show_quicksearch(get_items, get_tab_completion=None, query='', item=0):
	return _get_ui().show_quicksearch(
		get_items, get_tab_completion, query, item
	)

class QuicksearchItem:
	def __init__(
		self, value, title=None, highlight=None, hint='', description=''
	):
		if title is None:
			title = value
		if highlight is None:
			highlight = []
		self.value = value
		self.title = title
		self.highlight = highlight
		self.hint = hint
		self.description = description
	def __repr__(self):
		return '<%s: %s>' % (self.__class__.__name__, self.title)

def get_application_commands():
	return _get_plugin_support().get_application_commands()

def run_application_command(name, args=None):
	if args is None:
		args = {}
	return _get_plugin_support().run_application_command(name, args)

def get_application_command_aliases(command_name):
	return _get_plugin_support().get_application_command_aliases(command_name)

def get_application_command_category(command_name):
	return _get_plugin_support().get_application_command_category(command_name)

def load_plugin(plugin_path):
	return _get_plugin_support().load_plugin(plugin_path)

def unload_plugin(plugin_path):
	"""
	Raises ValueError if the plugin was not loaded.
	"""
	_get_plugin_support().unload_plugin(plugin_path)

class Task:

	class Canceled(KeyboardInterrupt):
		pass

	def __init__(self, title, size=0, fn=lambda: None, args=(), kwargs=None):
		if kwargs is None:
			kwargs = {}
		self._title = title
		self._fn = fn
		self._args = args
		self._kwargs = kwargs
		self._size = size
		self._dialog = StubProgressDialog()
	def __call__(self):
		self._fn(*self._args, **self._kwargs)
	def get_title(self):
		return self._title
	def set_text(self, text):
		self._dialog.set_text(text)
	def set_size(self, size):
		self._size = size
		self._dialog.set_task_size(size)
	def get_size(self):
		return self._size
	def set_progress(self, progress):
		self._dialog.set_progress(progress)
	def get_progress(self):
		return self._dialog.get_progress()
	def check_canceled(self):
		if self._dialog.was_canceled():
			raise self.Canceled()
	def run(self, subtask):
		self.set_text(subtask.get_title())
		subtask._dialog = ChildProgressDialog(self._dialog)
		subtask()
		# Some tasks, especially those with size 1, may not "complete" their
		# progress at the end. Do it for them:
		subtask.set_progress(subtask.get_size())
	def show_alert(self, *args, **kwargs):
		return self._dialog.show_alert(*args, **kwargs)
	def __str__(self):
		return self._title

def submit_task(task):
	from fman.impl.model.file_watcher import deferred_refresh, live_refresh_enabled
	dialog = _get_ui().create_progress_dialog(task.get_title(), task.get_size())
	dialog_before = task._dialog
	task._dialog = dialog
	try:
		with deferred_refresh(not live_refresh_enabled()):
			task()
	except Task.Canceled:
		pass
	finally:
		dialog.cancel()
		task._dialog = dialog_before

def _get_plugin_support():
	return _get_app_ctxt().plugin_support

def _get_controller():
	return _get_app_ctxt().controller

def _get_ui():
	return _get_app_ctxt().main_window

def _get_app_ctxt():
	from fman.impl.application_context import get_application_context
	return get_application_context()