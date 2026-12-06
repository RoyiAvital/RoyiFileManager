"""Gauges for the item table (Done/FSPaneArch003.md): the rows of its baseline
table, measured the same way on 0.22.x and on later builds.

    python src/misc/benchmark_listing.py [--local FOLDER ...] [--archive ZIP ...] [--repeat 3]

Defaults: target/performance/fixtures/flat-large-v1/data (python build.py
measure creates it) and D:\\TMP\\CelebAAligned.zip when present. Per source,
medians of --repeat runs:

* scan     -- the provider's scan (LocalFileSystem; ZipFileSystem at the archive
              root with its member list already cached)
* create   -- Listing.create of the scan's columns
* Name, Size, Modified -- the order project() computes for Core's column, ascending
* Text extra, Int extra -- the same for Everything's Path and Process Pane's PID
              columns, on the scan's names with a generated path and number per entry
* load     -- scan plus the Name order (an archive root without Qt)
* objects  -- Python memory the listing holds (tracemalloc): after the scan, and
              after the sort and one screen of cell texts
* Filter Bar (Done/FilterFiles002.md, builds with the native Filter Bar), on a
              fresh listing, per catalog query: compile (Python, the Qt thread),
              prepare (the native call on an empty order), matching with hidden
              files shown and hidden, and the cursor row; the worst gap of a 1 ms
              heartbeat thread while matching; a dense `*` preview; the time a
              cancelled slow query takes to return; whether a whole column was built

Read-only. Run it from the repository root with the environment of build.py.
"""

import argparse
import gc
import os
import statistics
import sys
import threading
import time
import tracemalloc
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGINS = ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins'
sys.path[:0] = [str(ROOT / 'src' / 'main' / 'python'), str(PLUGINS / 'Core'), str(PLUGINS / 'Everything'),
	str(PLUGINS / 'ProcessPane')]

from core import Modified, Name, Size  # noqa: E402
from core.fs.local import LocalFileSystem  # noqa: E402
from core.fs.zip import ZipFileSystem  # noqa: E402
from everything_search import IndexedFolderPath  # noqa: E402
from fman.impl.model import listing as model  # noqa: E402
from fman.listing import Listing  # noqa: E402
from fman.url import as_url  # noqa: E402
from process_pane import Pid  # noqa: E402

COLUMNS = (('Name', Name()), ('Size', Size()), ('Modified', Modified()))
SCREEN = 60


def pane_order(listing, column):
	"""project()'s order before filters, ascending, on either build."""
	if hasattr(model, 'sort_order'):
		return model.sort_order(listing, column, True)
	order = column.order(listing, True)
	if order is None:
		keys = column.keys(listing, True)
		order = sorted(range(len(keys)), key=keys.__getitem__)
	return order


def timed(function, repeat):
	values = []
	for _ in range(repeat):
		gc.collect()
		started = time.perf_counter()
		result = function()
		values.append((time.perf_counter() - started) * 1000)
		del result
	return statistics.median(values)


def held(function):
	"""MiB of Python memory the listing `function` returns holds, after it and after a sort and a screen."""
	gc.collect()
	tracemalloc.start()
	try:
		before = tracemalloc.get_traced_memory()[0]
		listing = function()
		gc.collect()
		built = tracemalloc.get_traced_memory()[0] - before
		order = pane_order(listing, Name())
		for row in range(min(SCREEN, len(order))):
			for _, column in COLUMNS:
				column.text(listing, order[row])
		del order
		gc.collect()
		shown = tracemalloc.get_traced_memory()[0] - before
		del listing
	finally:
		tracemalloc.stop()
	return built / 2**20, shown / 2**20


def columns_of(listing):
	return dict(is_dir=listing.is_dir, sizes=listing.sizes, mtimes_ns=listing.mtimes_ns,
		attributes=listing.attributes, created_ns=listing.created_ns, identities=listing.identities,
		scope=listing.scope, labels=listing.labels)


def gauge(label, scan, repeat):
	listing = scan()
	names, columns = listing.names, columns_of(listing)
	rows = [('scan', timed(scan, repeat)),
		('create', timed(lambda: Listing.create(listing.location, names, **columns), repeat))]
	for name, column in COLUMNS:
		rows.append((name, timed(lambda: pane_order(listing, column), repeat)))
	count = len(names)
	extras = Listing.create(listing.location, names, extra=(
		('path', tuple('C:\\work\\group%02d\\sample%d.txt' % (index % 97, index * 100003 % count) for index in range(count))),
		('pid', tuple(index * 100003 % count for index in range(count)))))
	for name, column in (('Text extra', IndexedFolderPath()), ('Int extra', Pid())):
		rows.append((name, timed(lambda: pane_order(extras, column), repeat)))
	del extras
	rows.append(('load', timed(lambda: pane_order(scan(), Name()), repeat)))
	del listing, names, columns
	built, shown = held(scan)
	print('%s: %d entries' % (label, len(scan().names)))
	for name, value in rows:
		print('  %-9s %9.1f ms' % (name, value))
	print('  objects   %9.2f MiB after the scan, %.2f MiB shown and sorted' % (built, shown))


# The catalog's filter queries (src/performancetest/catalog.yaml).
FILTER_QUERIES = ('report', '^common', '.txt$', '!tmp', '?*?*?*?*?*?*?*?Z', 'a*a*a*a*a*a*a*a*Z', r'\[draft\]', 'strasse')


def filter_gauge(label, scan, repeat):
	"""The native Filter Bar on a fresh listing (Done/FilterFiles002.md)."""
	if not hasattr(Listing, '_matching'):
		print('%s: no native Filter Bar in this build' % label)
		return
	from fman.impl.filter_pattern import compile_filter, selection_preview
	listing = scan()
	shown = pane_order(listing, Name())
	hidden = listing._without_attributes(shown, 2)
	print('%s: Filter Bar, %d entries (%d without hidden files)' % (label, len(listing), len(hidden)))
	print('  %-20s %8s %8s %8s %8s %8s %8s' % ('query', 'compile', 'prepare', 'shown', 'hidden', 'cursor', 'rows'))
	for text in FILTER_QUERIES:
		matcher = compile_filter(text)
		visible = listing._matching(shown, matcher.program)
		print('  %-20s %8.3f %8.3f %8.2f %8.2f %8.2f %8d' % (text, timed(lambda: compile_filter(text), repeat),
			timed(lambda: listing._matching(array('I'), matcher.program), repeat),
			timed(lambda: listing._matching(shown, matcher.program), repeat),
			timed(lambda: listing._matching(hidden, matcher.program), repeat),
			timed(lambda: listing._first_with_prefix(visible, text.lower()), repeat), len(visible)))
	ticks, stop = [], threading.Event()
	def heartbeat():
		while not stop.is_set():
			ticks.append(time.perf_counter())
			time.sleep(.001)
	thread = threading.Thread(target=heartbeat)
	thread.start()
	try:
		for text in FILTER_QUERIES:
			matcher = compile_filter(text)
			listing._first_with_prefix(listing._matching(shown, matcher.program), text.lower())
	finally:
		stop.set()
		thread.join()
	gaps = [later - earlier for earlier, later in zip(ticks, ticks[1:])]
	if gaps:
		print('  worst heartbeat gap while matching: %.2f ms' % (max(gaps) * 1000))
	else:
		print('  worst heartbeat gap while matching: not measured (matching ended before two beats)')
	preview = timed(lambda: selection_preview(listing, shown, frozenset(), '*', True, lambda: None), repeat)
	tracemalloc.start()
	selection_preview(listing, shown, frozenset(), '*', True, lambda: None)
	peak = tracemalloc.get_traced_memory()[1]
	tracemalloc.stop()
	print('  dense preview (*, every row): %.2f ms, %.1f MiB traced peak' % (preview, peak / 2**20))
	slow = Listing.create('file://C:/slow', tuple('a' * 190 + '%06d' % index for index in range(20000)))
	program, order = compile_filter('a' * 100 + 'b').program, array('I', range(20000))
	full = timed(lambda: slow._matching(order, program), repeat)
	def cancel():
		raise InterruptedError()
	started = time.perf_counter()
	try:
		slow._matching(order, program, cancel)
	except InterruptedError:
		pass
	print('  slow query (20,000 names of 196): %.1f ms; cancelled after %.1f ms' % (
		full, (time.perf_counter() - started) * 1000))
	print('  whole columns built: %s' % (', '.join(sorted(_set_slots(listing))) or 'none'))


def _set_slots(listing):
	names = set()
	for name in ('names', 'display_names', 'labels'):
		try:
			object.__getattribute__(listing, name)
		except AttributeError:
			continue
		names.add(name)
	return names


def main(argv=None):
	parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
	parser.add_argument('--local', action='append', default=[])
	parser.add_argument('--archive', action='append', default=[])
	parser.add_argument('--repeat', type=int, default=3)
	args = parser.parse_args(argv)
	if not args.local and not args.archive:
		args.local = [str(ROOT / 'target' / 'performance' / 'fixtures' / 'flat-large-v1' / 'data')]
		args.archive = [path for path in (r'D:\TMP\CelebAAligned.zip',) if os.path.isfile(path)]
	for folder in args.local:
		path = as_url(os.path.abspath(folder))[len('file://'):]
		gauge(folder, lambda: LocalFileSystem().scan(path, lambda: None), args.repeat)
		filter_gauge(folder, lambda: LocalFileSystem().scan(path, lambda: None), args.repeat)
	for archive in args.archive:
		provider = ZipFileSystem(suffixes={'.zip'})
		path = Path(archive).resolve().as_posix()
		provider.scan(path, lambda: None)
		gauge(archive, lambda: provider.scan(path, lambda: None), args.repeat)
	return 0


if __name__ == '__main__':
	sys.exit(main())
