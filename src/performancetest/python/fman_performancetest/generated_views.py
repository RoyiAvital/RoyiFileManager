"""Generated views (Done/GeneratedViews001.md): Enter in the Search Strip lists every file of
a fixture with `fd`, streamed into the pane. Records the first rows, Page Down while rows
stream, completion with its longest heartbeat gap, and Stop.

With `follow` (Done/FSPaneArch006.md), after the complete listing: the target check of
FOLLOW_ROWS rows, then, for each of FOLLOW_MARKS, a Delete of those rows' files as the view
follows it: their FOLLOW_ROWS removal records, published in one operation with live refresh
off, to the paint of the view without them. The files stay: the rows are restored between
the cases."""

import ctypes
import gc
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter, process_time, sleep

from fman_performancetest.filter_find import distribution, memory

# Page Down presses, after the first populated paint, while rows stream in (seconds).
KEY_OFFSETS = (.07, .175, .28)
FOLLOW_ROWS = 1000
# The marks while the view follows: none, the removed rows, FOLLOW_ROWS surviving rows spread
# through the result, every row.
FOLLOW_MARKS = ('none', 'removed', 'surviving', 'all')


def child(directory, viewport, expected, timeout=60, follow=False):
	with TemporaryDirectory(prefix='view-performance-', ignore_cleanup_errors=True) as temporary:
		settings = Path(temporary) / 'UserSettings'
		os.environ['ROYIFILEMANAGER_USER_SETTINGS'] = str(settings)
		from fman import DATA_DIRECTORY
		from fman.impl import views
		from fman.impl.application_context import get_application_context
		from fman.impl.util.qt.thread import run_in_main_thread
		from fman.impl.view import FileListView
		from fman.url import as_url
		from PyQt5.QtCore import QCoreApplication, QEvent, Qt, QTimer
		from PyQt5.QtGui import QKeyEvent
		if Path(DATA_DIRECTORY).resolve() != settings.resolve():
			raise RuntimeError('Settings isolation failed')
		user = settings / 'Plugins/User/Settings'
		user.mkdir(parents=True)
		(user / 'Panes.json').write_text(json.dumps([{'show_hidden_files': True}] * 2), encoding='utf-8')
		empty = Path(temporary) / 'empty'
		empty.mkdir()
		context = get_application_context()
		app = context.app
		window = context.main_window
		context.session_manager.is_first_run = False
		sys.argv = [sys.argv[0], str(directory), str(empty)]
		gui = lambda function: run_in_main_thread(function)()
		report = dict(settings_isolated=True, samples=[], errors=[], expected_rows=expected,
			notes='Fresh process and warm OS caches. A first search, stopped with Esc at fd\'s first output, '
			'then Enter in the Search Strip lists every file (fd, hidden and .gitignore off). A 1 ms precise '
			'heartbeat (timeBeginPeriod(1)) runs from Enter to the paint of the complete listing, metadata '
			'included. Paint means completed Qt paint cycle, not compositor presentation. Row counts and '
			'metadata are checked after timing.')
		original_hook = sys.excepthook
		def exception(error_type, error, trace):
			report['errors'].append(str(error))
			original_hook(error_type, error, trace)
		sys.excepthook = exception
		active = {}
		def painted(view):
			now = perf_counter()
			shown = view.model().sourceModel()._displayed
			if shown is None or not views.is_view(shown.location) or not len(shown):
				return
			key = active.get('key')
			if key is not None and 'changed' in key and not key['done'].is_set():
				active['keys'].append((now - key['posted']) * 1000)
				key['done'].set()
			if 'first' not in active:
				active['first'], active['number'] = now, views.split(shown.location)[0]
				active['first_paint'].set()
			if not active['complete'].is_set():
				state = views.REGISTRY.get(active['number'])
				if state.run is None and shown is state.listing:
					active['gaps'].append((now - active['last']) * 1000)
					active['end'], active['cpu_end'] = now, process_time()
					active['complete'].set()
			followed = active.get('follow')
			if followed is not None and not followed['done'].is_set() and len(shown) == followed['rows']:
				followed['gaps'].append((now - followed['last']) * 1000)
				followed['end'] = now
				followed['done'].set()
		original_paint = FileListView.paintEvent
		def paint(view, event):
			result = original_paint(view, event)
			if view is active.get('view'):
				painted(view)
			return result
		FileListView.paintEvent = paint
		original_page_down = FileListView.move_cursor_page_down
		def page_down(view, *args, **kwargs):
			key = active.get('key')
			before = view.currentIndex().row()
			result = original_page_down(view, *args, **kwargs)
			if key is not None and view is active.get('view'):
				if view.currentIndex().row() <= before + 1:
					key['error'] = 'Page Down did not move the cursor'
					key['done'].set()
				key['changed'] = perf_counter()
				view.viewport().update()
			return result
		FileListView.move_cursor_page_down = page_down
		def tick():
			now = perf_counter()
			if active.get('view') is not None and not active['complete'].is_set():
				active['gaps'].append((now - active['last']) * 1000)
				active['last'] = now
			followed = active.get('follow')
			if followed is not None and not followed['done'].is_set():
				followed['gaps'].append((now - followed['last']) * 1000)
				followed['last'] = now
		heartbeat = QTimer()
		heartbeat.setTimerType(Qt.PreciseTimer)
		heartbeat.setInterval(1)
		heartbeat.timeout.connect(tick)
		heartbeat.start()
		def wait_until(predicate, label):
			done = Event()
			def install():
				poll = QTimer(window)
				poll.setInterval(10)
				def check():
					if predicate():
						poll.stop()
						poll.deleteLater()
						done.set()
				poll.timeout.connect(check)
				poll.start()
				check()
			gui(install)
			if not done.wait(timeout):
				raise TimeoutError(label)
		def follow_cases(widget, rows):
			"""The target check of FOLLOW_ROWS rows, then a Delete of their files per marks case."""
			from fman.impl.journal import REMOVED
			from fman.impl.model.file_watcher import deferred_refresh
			number, journal = active['number'], context.mother_fs.journal
			def chosen():
				listing = widget._model.sourceModel()._displayed
				root = views.REGISTRY.get(number).input.root
				return listing, [listing.location + '/' + listing.name_at(index) for index in range(FOLLOW_ROWS)], \
					[as_url(os.path.join(root, listing.display_name_at(index))) for index in range(FOLLOW_ROWS)]
			def surviving():
				listing = widget._model.sourceModel()._displayed
				step = (len(listing) - FOLLOW_ROWS) // FOLLOW_ROWS
				return [listing.location + '/' + listing.name_at(FOLLOW_ROWS + index * step) for index in range(FOLLOW_ROWS)]
			def settled(count):
				state, source = views.REGISTRY.get(number), widget._model.sourceModel()
				return state.run is None and state.status == views.COMPLETE and not state.stale and \
					source._displayed is state.listing and len(state.listing) == count
			listing, chosen_rows, targets = gui(chosen)
			original = views.REGISTRY.get(number).listing
			# Windows keeps the 1 ms timer only for a visible window: keep it in front of others.
			gui(lambda: (window.setWindowFlag(Qt.WindowStaysOnTopHint, True), window.show(), window.raise_()))
			started = perf_counter()
			present, problems = views.check_targets(chosen_rows, listing)
			samples = [dict(action_id='view.follow.check', wall_ms=(perf_counter() - started) * 1000, targets=len(present))]
			if problems or len(present) != FOLLOW_ROWS:
				raise RuntimeError('The target check failed: %r' % (problems[:3],))
			for case in FOLLOW_MARKS:
				if case != FOLLOW_MARKS[0]:
					# The files stay: put the rows back, past the records already followed. A new
					# fd run would do as well, but after one Windows can stop honouring the 1 ms timer.
					state = views.REGISTRY.get(number)
					with views.REGISTRY._lock:
						state.listing, state.through = original, journal.sequence()
					views.REGISTRY._notify(number)
					wait_until(lambda: settled(rows), 'Rows restored before ' + case)
				marks = {'none': widget.clear_selection, 'all': widget.select_all,
					'removed': lambda: widget.select(chosen_rows, ignore_errors=True),
					'surviving': lambda: widget.select(surviving(), ignore_errors=True)}[case]
				gui(marks)
				sleep(.5)
				gc.collect()
				followed = dict(rows=rows - FOLLOW_ROWS, done=Event(), gaps=[])
				with deferred_refresh():
					for url in targets:
						journal.publish(REMOVED, url)
					followed['start'] = followed['last'] = perf_counter()
					active['follow'] = followed
				if not followed['done'].wait(timeout):
					raise TimeoutError('The view did not follow (%s)' % case)
				wait_until(lambda: settled(rows - FOLLOW_ROWS), 'The followed view (%s)' % case)
				kept = gui(lambda: len(widget._file_view.get_selected_files()))
				if kept != {'all': rows - FOLLOW_ROWS, 'surviving': FOLLOW_ROWS}.get(case, 0):
					raise RuntimeError('Marks after following (%s): %d' % (case, kept))
				active.pop('follow')
				samples.append(dict(action_id='view.follow.' + case, input_to_paint_ms=(followed['end'] - followed['start']) * 1000,
					row_count=rows - FOLLOW_ROWS, heartbeat_gap_ms=distribution(followed['gaps']),
					heartbeat_gaps_over_17_ms=sum(gap > 17 for gap in followed['gaps'])))
				# A median far above 1 ms means Windows ignored the 1 ms timer (an occluded window):
				# the gaps then show the timer, not stalls.
				if samples[-1]['heartbeat_gap_ms']['median'] > 2:
					raise RuntimeError('The 1 ms heartbeat degraded (%s): keep the window visible' % case)
			return samples
		def exercise():
			code = 1
			try:
				panes = context.window.get_panes()
				def loaded():
					for pane, location in zip(panes, (directory, empty)):
						listing = pane._widget.get_listing()
						model = pane._widget._model.sourceModel()
						if listing is None or listing.location != as_url(location) or model._scanning or \
								model._committed_revision != model._revision:
							return False
					return len(panes) == 2
				wait_until(loaded, 'Requested pane listings')
				left = panes[0]
				widget = left._widget
				gui(lambda: window.resize(*viewport))
				if gui(window.devicePixelRatioF) != 1:
					raise RuntimeError('Unexpected DPI scale')
				report['viewport'] = gui(lambda: [window.width(), window.height()])
				if views.get_generator('names') is None:
					raise RuntimeError('The Names generator is not installed')
				names = sys.modules['search_names.generator']
				original_relatives = names._relatives
				def relatives(block, sink):
					output = active.get('output')
					if output is not None and not output.is_set():
						active['first_output'] = perf_counter()
						output.set()
					return original_relatives(block, sink)
				names._relatives = relatives
				def open_strip():
					strip = widget.open_search_strip('names', left)
					strip.set_state('ignore', False)
					strip.timer.stop()
					if strip.scope != 'folder' or strip.effective('ignore') or strip.effective('hidden'):
						raise RuntimeError('Unexpected Search Strip state')
					return strip
				# Stop: Esc in the strip at fd's first output, until the run and fd have ended.
				active['output'] = output = Event()
				strip = gui(open_strip)
				gui(lambda: strip.run(explicit=True))
				number = gui(lambda: strip.pending)
				if not output.wait(timeout):
					raise TimeoutError('fd output')
				run = views.REGISTRY.get(number).run
				if run is None:
					raise RuntimeError('The search ended before Stop')
				with run._lock:
					processes = [child.process for child in run._children]
				fd_running = any(process.poll() is None for process in processes)
				started = perf_counter()
				QCoreApplication.postEvent(strip.query, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
				while not run.finished.is_set() or any(process.poll() is None for process in processes):
					if perf_counter() - started > timeout:
						raise TimeoutError('Stop')
					sleep(.0005)
				stop_ms = (perf_counter() - started) * 1000
				if views.REGISTRY.get(number).status != views.STOPPED:
					raise RuntimeError('Esc did not stop the search')
				gui(strip.escape)
				wait_until(loaded, 'The folder after Stop')
				active.clear()
				# The measured search: Enter keeps the result of every file.
				strip = gui(open_strip)
				view = widget._file_view
				gc.collect()
				active.update(output=Event(), gaps=[], keys=[], first_paint=Event(), complete=Event())
				cpu = process_time()
				active['start'] = active['last'] = perf_counter()
				active['view'] = view
				QCoreApplication.postEvent(strip.query, QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
				if not active['first_paint'].wait(timeout):
					raise TimeoutError('First rows')
				for offset in KEY_OFFSETS:
					sleep(max(0, active['first'] + offset - perf_counter()))
					key = dict(posted=perf_counter(), done=Event())
					active['key'] = key
					QCoreApplication.postEvent(view, QKeyEvent(QEvent.KeyPress, Qt.Key_PageDown, Qt.NoModifier))
					if not key['done'].wait(timeout):
						raise TimeoutError('Page Down paint')
					if 'error' in key:
						raise RuntimeError(key['error'])
				active['key'] = None
				if not active['complete'].wait(timeout):
					raise TimeoutError('Complete listing')
				start, first_output = active['start'], active['first_output']
				def validate():
					state = views.REGISTRY.get(active['number'])
					listing = state.listing
					if state.status != views.COMPLETE or len(listing) != expected or \
							view.model().rowCount() != expected:
						raise RuntimeError('The result differs from the fixture: %s, %d rows' % (state.status, len(listing)))
					if None in listing.sizes or any(listing.is_dir):
						raise RuntimeError('The result lacks metadata')
					return len(listing)
				rows = gui(validate)
				if follow:
					report['samples'] = follow_cases(widget, rows)
				else:
					report['samples'] = [dict(action_id='view.stop', wall_ms=stop_ms, fd_running=fd_running),
						dict(action_id='view.first-output', wall_ms=(first_output - start) * 1000),
						dict(action_id='view.first-rows', input_to_paint_ms=(active['first'] - start) * 1000,
							paint_ms=(active['first'] - first_output) * 1000)]
					report['samples'].extend(dict(action_id='view.page-down', input_to_paint_ms=value) for value in active['keys'])
					report['samples'].append(dict(action_id='view.complete', input_to_paint_ms=(active['end'] - start) * 1000,
						cpu_ms=(active['cpu_end'] - cpu) * 1000, row_count=rows, heartbeat_gap_ms=distribution(active['gaps']),
						heartbeat_gaps_over_17_ms=sum(gap > 17 for gap in active['gaps']), **memory()))
				if report['errors']:
					raise RuntimeError('Application exceptions')
				print('SUITE_RESULT ' + json.dumps(report), flush=True)
				code = 0
			except BaseException:
				import traceback
				traceback.print_exc()
			finally:
				active.clear()
				def stop():
					heartbeat.stop()
					for pane in context.window.get_panes():
						pane._widget._model.shutdown()
					app.exit(code)
				gui(stop)
		QTimer.singleShot(0, lambda: Thread(target=exercise, daemon=True).start())
		ctypes.windll.winmm.timeBeginPeriod(1)
		try:
			return context.run()
		finally:
			ctypes.windll.winmm.timeEndPeriod(1)
