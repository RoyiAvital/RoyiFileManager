from base64 import b64encode, b64decode
from concurrent.futures import ThreadPoolExecutor
from fman.impl.util.path import make_absolute
from fman.impl.util.url import get_existing_pardir
from fman.url import as_url, dirname, as_human_readable
from os import getcwd
from os.path import expanduser
from pathlib import Path
from threading import Thread

import concurrent
import logging
import sys

_LOG = logging.getLogger(__name__)

class SessionManager:

	DEFAULT_NUM_PANES = 2
	DEFAULT_WINDOW_SIZE = 1280, 800
	_MAIN_WINDOW_VERSION = 1

	def __init__(self, settings, fs, error_handler, app_version):
		self.is_first_run = not settings
		self._settings = settings
		self._fs = fs
		self._error_handler = error_handler
		self._app_version = app_version
		self._save_failure_reported = False
		self._window_geometry_reset = False
	def show_main_window(self, window):
		main_window = window._widget
		self._restore_window_geometry(main_window)
		pane_infos = self._settings.get('panes', None)
		if not pane_infos:
			# We did not supply this default value in self._settings.get(...) to
			# handle the case where the pane infos in the settings are set but
			# empty. This can happen when there are bugs in fman that make it
			# start without any panes.
			pane_infos = [{}] * self.DEFAULT_NUM_PANES
		panes = [window.add_pane() for _ in range(len(pane_infos))]
		for pane, pane_info in zip(panes, pane_infos):
			saved_history = pane_info.get('history') if isinstance(pane_info, dict) else None
			if isinstance(saved_history, list):
				pane._widget.set_restored_history(saved_history)
		self._show_startup_messages(main_window)
		if not self._settings.get('window_geometry', None):
			main_window.resize(*self.DEFAULT_WINDOW_SIZE)
			main_window.show()
		else:
			# In this case, we assume that _restore_window_geometry restored the
			# window to its previous size/location. We don't want to overwrite
			# these, so call show() without resizing:
			main_window.show()
		thread_args = (panes, pane_infos, sys.argv[1:])
		Thread(target=self._init_panes, args=thread_args).start()
	def _restore_window_geometry(self, main_window):
		geometry = self._decoded_setting('window_geometry')
		if geometry is not None and not main_window.restoreGeometry(geometry):
			self._settings.pop('window_geometry', None)
		window_state = self._decoded_setting('window_state')
		if window_state is not None:
			main_window.restoreState(window_state, self._MAIN_WINDOW_VERSION)
	def _decoded_setting(self, key):
		value = self._settings.get(key, None)
		if not value:
			return None
		try:
			return _decode(value)
		except (TypeError, ValueError):
			_LOG.warning('Ignoring invalid session value %r.', key)
			self._settings.pop(key, None)
			return None
	def _show_startup_messages(self, main_window):
		previous_version = self._previous_app_version()
		status_message = 'v%s ready.' % self._app_version
		if previous_version and previous_version != self._app_version:
			status_message = 'Updated to v%s.' % self._app_version
		main_window.show_status_message(status_message, timeout_secs=5)
	def _previous_app_version(self):
		return self._settings.get(
			'app_version', self._settings.get('fman_version', None)
		)
	def _init_panes(self, panes, pane_infos, paths_on_cmdline):
		with ThreadPoolExecutor(max_workers=len(panes)) as executor:
			futures = [
				executor.submit(self._init_pane, *args) for args in
				self._get_pane_args(panes, pane_infos, paths_on_cmdline)
			]
			for future in concurrent.futures.as_completed(futures):
				# Re-raise any exceptions:
				future.result()
	def _get_pane_args(self, panes, pane_infos, paths_on_cmdline):
		for i, (pane_info, pane) in enumerate(zip(pane_infos, panes)):
			try:
				path = paths_on_cmdline[i]
			except IndexError:
				path = None
			yield pane, path, pane_info
	def _init_pane(self, pane, cmdline, pane_info):
		if cmdline:
			path = make_absolute(cmdline, getcwd())
		else:
			# Note that pane_info['location'] may be None if the pane hadn't
			# yet received a location the last time fman was closed. This
			# likely happens when an error occurs during startup.
			# To cope with this, we use the below instead of
			#     pane_info.get('location', expanduser('~')).
			path = pane_info.get('location')
			if not path or path == 'null://':
				path = expanduser('~')
		url = path if '://' in path else as_url(path)
		col_widths = pane_info.get('col_widths')
		callback = None
		home_dir = as_url(expanduser('~'))
		try:
			if not cmdline and self._visit_address(pane, pane_info.get('address')):
				location = None
			elif self._exists_and_is_dir(url):
				location = url
			elif self._fs.exists(url):
				location = dirname(url)
				def callback(pane=pane, url=url):
					try:
						pane.place_cursor_at(url)
					except ValueError as file_disappeared:
						pass
			else:
				location = get_existing_pardir(url, self._exists_and_is_dir) \
						   or home_dir
			if location is not None:
				pane.set_path(location, callback)
		except Exception:
			msg = 'Could not load folder %s.' % \
			      (cmdline or as_human_readable(url))
			self._error_handler.report(msg, exc=False)
			try:
				pane.set_path(home_dir)
			except FileNotFoundError:
				# This can happen for two reasons:
				#  1) The file:// system isn't loaded.
				#  2) The home directory doesn't exist.
				# Some research showed that 1) is surprisingly common. But there
				# was no indication that it was caused by a bug in fman itself.
				# Maybe the users modified the source code of the Core plugin in
				# such a way that the file:// system failed to load.
				root = as_url(Path(sys.executable).anchor)
				try:
					pane.set_path(root)
				except Exception:
					_LOG.exception('Could not open %s.', root)
		if col_widths or pane_info.get('column_widths_by_name'):
			try:
				pane._widget.restore_column_widths(pane_info.get('column_widths_by_name'), col_widths)
			except ValueError:
				# This for instance happens when the old and new numbers of
				# columns don't match (eg. 2 columns before, 3 now).
				pass
	def _exists_and_is_dir(self, url):
		try:
			return self._fs.is_dir(url)
		except FileNotFoundError:
			return False
	def _visit_address(self, pane, url):
		"""Run a search result's saved address (Done/FSPaneArch007.md, part 3) when it reads,
		its searches are installed and its folder exists; False to restore the folder."""
		from fman.impl.address import is_address
		from fman.impl.views import check_address
		if not is_address(url):
			return False
		try:
			recipe = check_address(url)
			if recipe.source and not self._exists_and_is_dir(as_url(recipe.source)):
				return False
		except (ValueError, OSError):
			return False
		pane.set_path(url)
		return True
	def reset_window_geometry(self, window):
		self._window_geometry_reset = True
		self._settings.pop('window_geometry', None)
		self._settings.pop('window_state', None)
		self._flush_settings()
		window.reset_geometry(*self.DEFAULT_WINDOW_SIZE)
	def on_close(self, main_window):
		if not self._window_geometry_reset:
			self._settings['window_geometry'] = _encode(main_window.saveGeometry())
			self._settings['window_state'] = \
				_encode(main_window.saveState(self._MAIN_WINDOW_VERSION))
		self._settings['panes'] = \
			list(map(self._read_pane_settings, main_window.get_panes()))
		self._settings['app_version'] = self._app_version
		self._settings.pop('fman_version', None)
		self._settings.pop('is_licensed', None)
		self._flush_settings()
	def _flush_settings(self):
		try:
			self._settings.flush()
		except OSError as error:
			if not self._save_failure_reported:
				self._save_failure_reported = True
				self._error_handler.report('Session state could not be saved: %s' % error, exc=False)
	def _read_pane_settings(self, pane):
		from fman.impl.views import address_of, is_view, root_folder
		location = pane.get_location()
		address = None
		if is_view(location):
			# Search results live for the session: restore their address, else the folder
			# they searched (Done/FSPaneArch007.md, part 3). Older versions read the folder.
			address = address_of(location)
			location = root_folder(location) or 'null://'
		result = {
			'location': location,
			'col_widths': pane.get_default_column_widths(),
			'column_widths_by_name': pane.get_column_widths_by_name()
		}
		if address:
			result['address'] = address
		history = pane.get_session_history()
		if isinstance(history, list) and history:
			result['history'] = history
		return result

def _encode(bytes_):
	return b64encode(bytes_).decode('ascii')

def _decode(str_b64):
	return b64decode(str_b64)