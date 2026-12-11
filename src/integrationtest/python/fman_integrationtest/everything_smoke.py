import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
from queue import Queue
import statistics
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4
import winreg

from everything_search.instance import Manager, Settings
from everything_search.ipc import IpcClient, Native


ROOT = Path(__file__).resolve().parents[4]


def registry_snapshot():
	def read(path):
		try:
			with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
				children, values, _ = winreg.QueryInfoKey(key)
				return (tuple(winreg.EnumValue(key, index) for index in range(values)),
					tuple((name, read(path + '\\' + name)) for name in
						(winreg.EnumKey(key, index) for index in range(children))))
		except FileNotFoundError:
			return None
	return read(r'Software\voidtools')


def file_snapshot(directory):
	if not directory.exists():
		return ()
	return tuple(sorted((str(path.relative_to(directory)), path.stat().st_size,
		path.stat().st_mtime_ns) for path in directory.rglob('*') if path.is_file()))


DAY = 86400


def view_fixture(pages):
	"""The files of the view checks, made before Everything indexes them: 2,500 for the
	pages, two folders that differ by an accent, a file per type of the options sheet
	and files for each form its footer teaches."""
	import ctypes
	from time import time
	for folder in ('pack', 'cafe', 'caf\u00e9', 'types', 'forms/x', 'forms/y', 'forms/empty-folder', 'forms/dup/a',
			'forms/dup/b'):
		(pages / folder).mkdir(parents=True)
	for index in range(2500):
		(pages / 'pack' / ('f%04d.pqr' % index)).touch()
	for folder in ('cafe', 'caf\u00e9'):
		(pages / folder / 'one.nqx').touch()
	for extension in ('mp3', 'zip', 'docx', 'exe', 'jpg', 'mp4'):
		(pages / 'types' / ('a.' + extension)).touch()
	forms = pages / 'forms'
	(forms / 'x' / 'Case.pqx').touch()
	(forms / 'y' / 'case.pqx').touch()
	now = time()
	for name, size, age in (('big.dat', 20480, 0), ('small.dat', 10, 0), ('hidden.dat', 10, 0),
			('yesterday.dat', 10, DAY), ('week.dat', 10, 7 * DAY + 3600), ('old.dat', 10, 10 * DAY)):
		(forms / name).write_bytes(b'x' * size)
		os.utime(forms / name, (now - age, now - age))
	ctypes.windll.kernel32.SetFileAttributesW(str(forms / 'hidden.dat'), 2)
	for name in ('log.txt', 'catalog.txt', 'draft-report.rpt', 'final-report.rpt', 'legal-two.uzq', 'legal-\ud800.uzq'):
		(forms / name).touch()
	for folder in ('a', 'b'):
		(forms / 'dup' / folder / 'same.dup').write_bytes(b'y' * 12345)
		os.utime(forms / 'dup' / folder / 'same.dup', (now - 3 * DAY, now - 3 * DAY))


def view_checks(pages, manager, client, settings, activate):
	"""Find files (Everything) into a generated view (Done/FindFiles003.md), on the live
	engine: the pages, the flags, the folder scope, the types and forms of the options
	sheet, the Created column and Stop. Returns the seconds 2,500 rows took."""
	from everything_search import generator as module
	from everything_search.generator import EverythingGenerator
	from fman.impl import views
	from fman.impl.search_query import EVERYTHING_TYPES
	from types import SimpleNamespace
	from unittest.mock import patch
	service = SimpleNamespace(closed=False, client=client, manager=manager)
	current = [settings]
	generator = EverythingGenerator(lambda: ({}, current[0]), lambda _settings: service)
	registry = views.Registry()

	def search(query, wait=True, **options):
		options['query'] = query
		step = views.Step('everything', query, 'computer', tuple(sorted(options.items())))
		number = registry.create(step, views.Input(views.MY_COMPUTER), views.COMPUTER_URL)
		run = registry.start(number, generator=generator)
		if wait:
			assert run.finished.wait(70), query
		return registry.get(number), run

	def names(query, **options):
		view = search(query, **options)[0]
		assert view.status == 'complete', (query, view.status, view.notes)
		return sorted(view.listing.column('file_name'))

	# Pages: 2,500 rows in three requests, with the metadata of the index.
	started = perf_counter()
	view = search('ext:pqr')[0]
	seconds = perf_counter() - started
	assert (view.status, len(view.listing), view.notes) == ('complete', 2500, ()), (view.status, view.notes)
	listing = view.listing
	assert set(listing.column('folder')) == {str(pages / 'pack')}, listing.column_at('folder', 0)
	assert listing.display_name_at(0) == str(pages / 'pack' / listing.column_at('file_name', 0))
	assert set(listing.sizes) == {0} and all(listing.mtimes_ns) and not any(listing.is_dir)
	with patch.object(module, 'MAX_ROWS', 2000):
		view = search('ext:pqr')[0]
	assert (view.status, len(view.listing), view.notes) == ('limited', 2000, ('2,000 of 2,500',)), view.notes
	# The flags go beside the line.
	assert names('Case ext:pqx') == ['Case.pqx', 'case.pqx']
	assert names('Case ext:pqx', match_case=True) == ['Case.pqx']
	assert names('log ext:txt') == ['catalog.txt', 'log.txt']
	assert names('log ext:txt', whole_words=True) == ['log.txt']
	assert names('forms ext:rpt') == []
	assert names('forms ext:rpt', match_path=True) == ['draft-report.rpt', 'final-report.rpt']
	assert len(names(r'^f00\d\d\.pqr$', regex=True)) == 100
	# A folder scope finds its folder only: `cafe` is not `caf\u00e9`. Also under each flag, and with Regex.
	for folder in ('cafe', 'caf\u00e9'):
		for flags in ({}, {'match_case': True, 'whole_words': True, 'match_path': True}, {'regex': True}):
			view = search(r'one\.nqx' if flags.get('regex') else 'ext:nqx', folder=str(pages / folder), **flags)[0]
			assert view.listing.display_names == (str(pages / folder / 'one.nqx'),), (folder, flags, view.listing.display_names)
	# The scope binds to the whole line: an alternative does not escape it.
	view = search('f24 | one', folder=str(pages / 'pack') + '\\')[0]
	assert (len(view.listing), view.notes) == (100, ()), (len(view.listing), view.notes)
	# Each type of the sheet writes extensions Everything finds.
	found = [names('ext:' + extensions, folder=str(pages / 'types')) for value, label, extensions in EVERYTHING_TYPES]
	assert found == [['a.mp3'], ['a.zip'], ['a.docx'], ['a.exe'], ['a.jpg'], ['a.mp4']], found
	# Every form the sheet's footer teaches is one Everything reads as the footer says.
	recent = ['big.dat', 'hidden.dat', 'small.dat']
	for query, expected in (
			('ext:dat size:>1kb', ['big.dat']), ('ext:dat size:10kb..50kb', ['big.dat']),
			('ext:dat size:<=100kb', recent + ['old.dat', 'week.dat', 'yesterday.dat']),
			('ext:dat size:tiny', ['hidden.dat', 'old.dat', 'small.dat', 'week.dat', 'yesterday.dat']),
			('ext:dat dm:today', recent), ('ext:dat dm:yesterday', ['yesterday.dat']),
			('ext:dat dm:last7days', recent + ['yesterday.dat']),
			('ext:dat dm:last2weeks', recent + ['old.dat', 'week.dat', 'yesterday.dat']),
			('startwith:draft', ['draft-report.rpt']), ('endwith:report.rpt', ['draft-report.rpt', 'final-report.rpt']),
			('ext:rpt len:>15', ['draft-report.rpt', 'final-report.rpt']), ('ext:rpt len:10..15', []),
			('ext:rpt !draft', ['final-report.rpt']), ('file: report', ['draft-report.rpt', 'final-report.rpt']),
			('folder: dup', ['dup']), ('empty: empty-folder', ['empty-folder']),
			('childcount:0 empty-folder', ['empty-folder']), ('childcount:>1 dup', ['dup']),
			('parent:"%s" ext:rpt' % (pages / 'forms'), ['draft-report.rpt', 'final-report.rpt']),
			('parent:"%s" ext:pqx' % (pages / 'forms'), []),
			('ext:dat attrib:h', ['hidden.dat']), ('ext:dup dupe:', ['same.dup', 'same.dup']),
			('ext:dup sizedupe:', ['same.dup', 'same.dup']), ('ext:dup dmdupe:', ['same.dup', 'same.dup']),
			('ext:rpt dupe:', []),
			# A name with an unpaired surrogate arrives as Windows holds it, beside its neighbour.
			('ext:uzq', ['legal-two.uzq', 'legal-\ud800.uzq'])):
		assert names(query) == sorted(expected), (query, names(query))
	# `lastweek` is the previous calendar week, which starts on Sunday or Monday by locale: which fixtures it
	# holds depends on today's weekday. No fixed ages fit every weekday beside `last7days` and `last2weeks`.
	def last_week(first_day):
		from datetime import date, timedelta
		start = date.today() - timedelta(days=(date.today().weekday() - first_day) % 7)
		return sorted(name for name in recent + ['old.dat', 'week.dat', 'yesterday.dat']
			if start - timedelta(days=7) <= date.fromtimestamp((pages / 'forms' / name).stat().st_mtime) < start)
	assert names('ext:dat dm:lastweek') in (last_week(0), last_week(6)), (names('ext:dat dm:lastweek'), last_week(0))
	# Stop ends a run at once, and the next search is served.
	view, run = search('ext:pqr', wait=False)
	registry.stop(view.number)
	assert run.finished.wait(2) and view.status == 'stopped', view.status
	started = perf_counter()
	assert names('ext:nqx') == ['one.nqx', 'one.nqx']
	assert perf_counter() - started < 2
	# The Created column puts the creation dates in the database and in the rows.
	current[0] = replace(settings, columns=('created',))
	activate(current[0])
	view = search('ext:nqx', columns=('created',))[0]
	created = dict(zip(view.listing.display_names, view.listing.column('created')))
	for path, value in created.items():
		info = os.stat(path)
		assert value is not None and abs(value - getattr(info, 'st_birthtime_ns', info.st_ctime_ns)) < 1000, (path, value)
	assert len(created) == 2
	return seconds


def run(executable, repeat=30):
	local = ROOT / 'UserSettings' / 'Local'
	local.mkdir(parents=True, exist_ok=True)
	native = Native()
	unnamed = native.find('EVERYTHING_TASKBAR_NOTIFICATION', None)
	unnamed_identity = native.identity(unnamed) if unnamed else None
	registry_before = registry_snapshot()
	binary_before = file_snapshot(executable.parent)
	appdata = Path(os.environ['APPDATA']) / 'Everything'
	appdata_before = file_snapshot(appdata)
	instance = 'RFM_Smoke_' + uuid4().hex
	with TemporaryDirectory(prefix='EverythingSmoke-', dir=local) as temporary:
		base = Path(temporary)
		first = base / 'Folder, with space \u00e9'
		second = base / 'Second'
		first.mkdir()
		second.mkdir()
		(first / 'sample \u00e9.txt').write_text('sample', encoding='utf-8')
		(first / 'zero.txt').touch()
		(first / 'folder.txt').mkdir()
		(second / 'other.txt').write_text('other', encoding='utf-8')
		pages = base / 'Pages'
		view_fixture(pages)
		settings = Settings(folders=(str(first), str(base / 'Offline')),
			executable=str(executable), instance=instance, query_timeout_ms=500)
		notifications = Queue()
		client = IpcClient()
		manager = Manager(base / 'State', executable, notifications.put, prepare=client.start)

		def activate(desired, force=False):
			requested = manager.request(desired, force)
			state = notifications.get(timeout=35)
			assert state.generation == requested.generation, state
			assert state.status == ('ready' if desired.folders else 'stopped'), state
			return state

		def query(text):
			state = manager.snapshot()
			return client.query(instance, state.identity, text, timeout_ms=500)

		try:
			activate(settings)
			result = query('ext:txt')
			assert result.total == 2, result
			assert any(hit.path.endswith('zero.txt') and hit.size == 0 for hit in result.hits)
			folder = query('folder: folder.txt').hits[0]
			assert folder.is_folder
			sample = query('sample').hits[0]
			assert sample.path.endswith('sample \u00e9.txt') and sample.size == 6
			assert sample.modified_ns and sample.highlight
			assert ''.join(sample.path[index] for index in sample.highlight) == 'sample'
			timings = []
			for _ in range(repeat):
				started = perf_counter()
				assert query('ext:txt').total == 2
				timings.append((perf_counter() - started) * 1000)
			median = statistics.median(timings)
			assert median < 5, median
			view_settings = replace(settings, folders=(str(pages),))
			activate(view_settings)
			view_seconds = view_checks(pages, manager, client, view_settings, activate)
			activate(replace(settings, folders=(str(second),)))
			assert query('sample').total == 0
			assert query('other').hits[0].path == str(second / 'other.txt')
			activate(replace(settings, folders=()))
			assert not native.find_instance(instance)
			(first / 'created while stopped.txt').touch()
			activate(settings)
			assert query('"created while stopped"').total == 1
			activate(replace(settings, exit_with_application=False), force=True)
			identity = manager.snapshot().identity
			manager.close()
			assert native.identity(native.find_instance(instance)) == identity
			manager = Manager(base / 'State', executable, notifications.put, prepare=client.start)
			activate(settings)
			assert manager.snapshot().identity == identity, 'Unchanged owned instance was restarted'
			assert query('sample').total == 1
			record = {'version': '1.4.1.1032', 'repeat': repeat,
				'median_ms': median, 'milliseconds': timings, 'view_2500_rows_ms': view_seconds * 1000,
				'checks': ['metadata', 'highlights', 'Unicode and comma roots',
					'offline root retained', 'root replacement', 'empty-root shutdown',
					'changes while stopped', 'owned orphan recovery', 'unchanged owned instance reused',
					'view pages and limit', 'view flags', 'view folder scope', 'sheet types and forms',
					'unpaired surrogate name', 'view stop', 'created column']}
		finally:
			client.close()
			manager.close()
		assert not manager._thread.is_alive()
		assert not client._thread.is_alive()
		assert not native.find_instance(instance)
	assert native.find('EVERYTHING_TASKBAR_NOTIFICATION', None) == unnamed
	if unnamed:
		assert native.identity(unnamed) == unnamed_identity
	assert registry_snapshot() == registry_before, 'voidtools Registry settings changed'
	assert file_snapshot(appdata) == appdata_before, 'Everything AppData files changed'
	assert file_snapshot(executable.parent) == binary_before, 'Executable directory changed'
	(local / 'EverythingSmokeResults.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
	print('PASS: production IPC, folder management, owned recovery and clean shutdown')
	print('PASS: Find files (Everything) into a view: pages, flags, folder scope, sheet forms, Stop and Created')
	print('PASS: unnamed instance, executable directory, AppData and voidtools Registry unchanged')
	print(f'Warm IPC: {repeat} queries, median {median:.3f} ms; a view of 2,500 rows in {view_seconds * 1000:.0f} ms')


def main():
	parser = argparse.ArgumentParser(description='Isolated Everything portable runtime smoke test')
	parser.add_argument('--exe', type=Path,
		default=ROOT / 'src/main/resources/base/Plugins/Everything/bin/Everything.exe')
	parser.add_argument('--repeat', type=int, default=30)
	arguments = parser.parse_args()
	if not arguments.exe.is_file():
		parser.error('Portable Everything is missing; provision it with build._ensure_everything().')
	if arguments.repeat < 1:
		parser.error('--repeat must be positive')
	run(arguments.exe.resolve(), arguments.repeat)


if __name__ == '__main__':
	main()