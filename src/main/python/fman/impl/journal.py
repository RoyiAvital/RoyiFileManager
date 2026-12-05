"""The change journal (Done/FSPaneArch004.md): the one path every change report takes.

A provider's notify methods publish here once MotherFileSystem registered it. Each
record gets the next sequence number and stays in a window of WINDOW records.
Subscribers are called with each record on the reporting thread, after it is
stored; they only post work. Rescans stay the truth about what a location holds;
the journal tells which names the application itself changed since a sequence.
"""

from collections import deque
from fman.url import basename, dirname
from threading import Lock

import logging

ADDED, REMOVED, CHANGED, MOVED = 'added', 'removed', 'changed', 'moved'
# How a record concerns a location (concerns()):
ENTRY, LOCATION, GONE = 'entry', 'location', 'gone'
# Bounded by the cost of the worst query, not by memory (D2): a mass rename
# inside the shown folder touches two names per record; 16,384 records take
# about 4 ms to query, 32,768 about 8 ms.
WINDOW = 16384
# The folders of evicted records remembered (about 200 bytes each).
EVICTED_FOLDERS = 16384


class _All:
	"""touched() when every name counts as touched."""
	__slots__ = ()

	def __contains__(self, name):
		return True

	def __bool__(self):
		return True

	def __repr__(self):
		return 'ALL'


# The location itself changed, it or a folder above it was removed or moved, or such a
# record may have left the window.
ALL = _All()


class Record:
	"""One reported change. `destination` is set for MOVED only."""
	__slots__ = ('sequence', 'kind', 'url', 'destination', '_sides')

	def __init__(self, sequence, kind, url, destination, sides):
		self.sequence, self.kind, self.url, self.destination, self._sides = sequence, kind, url, destination, sides

	def __repr__(self):
		target = '' if self.destination is None else ' -> ' + self.destination
		return 'Record(%d, %s, %s%s)' % (self.sequence, self.kind, self.url, target)


def _side(url):
	# (url, its key, its parent's key, its name), computed once per record.
	return url, url.lower(), dirname(url).lower(), basename(url)


def _within(parent, child):
	"""Whether `parent` is a folder above `child`; a scheme's root is above every URL of its scheme."""
	if not child.startswith(parent) or len(child) == len(parent):
		return False
	return parent.endswith('/') or child.startswith('/', len(parent))


def concerns(record, location, key):
	"""How `record` concerns `location` (`key` is location.lower()): GONE when a removal or
	a move's source is exactly the location or a folder above it; LOCATION when a record
	names the location itself, a case variant of a removed or moved location, or a move's
	destination above it; ENTRY when it names an entry of the location; else None.
	Only GONE, which navigates away, compares exactly."""
	result = None
	for index, (url, side_key, parent_key, name) in enumerate(record._sides):
		if side_key == key or _within(side_key, key):
			leaving = record.kind == REMOVED or (record.kind == MOVED and index == 0)
			if leaving and (url == location or _within(url, location)):
				return GONE
			if leaving or index == 1 or side_key == key:
				result = LOCATION
		elif parent_key == key and result is None:
			result = ENTRY
	return result


def describe(error):
	"""A failure's message, at most 512 characters, even when the error cannot be formatted."""
	try:
		return (str(error) or type(error).__name__)[:512]
	except BaseException:
		return 'Notification failed (details unavailable).'


class Journal:
	def __init__(self, window=WINDOW):
		if window < 1:
			raise ValueError('A journal holds at least one record.')
		self._lock = Lock()
		self._records = deque(maxlen=window)
		self._sequence = 0
		# The highest evicted sequence: a query since it or later is complete.
		self._floor = 0
		# The folders of evicted records, {folder key: highest such sequence}: a query below
		# the floor still knows which locations those records could concern.
		self._evicted = {}
		# Below it, records were evicted without a trace (more than EVICTED_FOLDERS folders).
		self._lost = 0
		self._subscribers = ()

	def sequence(self):
		"""The latest sequence; a scan that reads it first sees every change up to it."""
		return self._sequence

	def publish(self, kind, url, destination=None):
		"""Record a change, then call every subscriber. Returns the failures' messages."""
		sides = (_side(url),) if destination is None else (_side(url), _side(destination))
		with self._lock:
			self._sequence += 1
			record = Record(self._sequence, kind, url, destination, sides)
			if len(self._records) == self._records.maxlen:
				self._evict(self._records[0])
			self._records.append(record)
			subscribers = self._subscribers
		failures = []
		for subscriber in subscribers:
			try:
				subscriber(record)
			except Exception as error:
				message = describe(error)
				failures.append(message)
				logging.getLogger(__name__).warning('A change subscriber failed: %s', message)
		return failures

	def subscribe(self, subscriber):
		"""Call `subscriber(record)` for each later record, on the reporting thread. It must
		only post work: it runs before the reporting operation goes on."""
		with self._lock:
			self._subscribers += (subscriber,)

	def unsubscribe(self, subscriber):
		"""Stop calling `subscriber`; nothing when it is not subscribed. A publish already
		under way may still call it once."""
		with self._lock:
			# Equality, not identity: each access to a bound method makes a new object.
			self._subscribers = tuple(other for other in self._subscribers if other != subscriber)

	def touched(self, location, since):
		"""The names of `location`'s entries in records after `since`, as a frozenset; ALL
		when a record names the location itself, or removes or moves it or a folder above
		it, or when such a record may have left the window."""
		key = location.lower()
		with self._lock:
			if since < self._floor and self._lost_for(key, since):
				return ALL
			records = self._after(since)
		names = set()
		# One pass: concerns() only for a record naming the location or a folder above it.
		# The location check comes first: a scheme's root is its own parent.
		for record in records:
			check = False
			for url, side_key, parent_key, name in record._sides:
				if key.startswith(side_key):
					check = True
				elif parent_key == key:
					names.add(name)
			if check and concerns(record, location, key) not in (None, ENTRY):
				return ALL
		return frozenset(names)

	def _evict(self, record):
		# Under the lock.
		self._floor = record.sequence
		for url, side_key, parent_key, name in record._sides:
			self._evicted[parent_key] = record.sequence
		if len(self._evicted) > EVICTED_FOLDERS:
			self._evicted.clear()
			self._lost = record.sequence

	def _lost_for(self, key, since):
		"""Under the lock: whether an evicted record after `since` may concern the location
		`key`. Such a record names an entry of the location, the location or a folder above
		it, so its folder is the location or a folder above it (siblings count too: the
		safe side)."""
		if since < self._lost:
			return True
		folder = key
		while True:
			if self._evicted.get(folder, 0) > since:
				return True
			parent = dirname(folder)
			if parent == folder:
				return False
			folder = parent

	def records(self, since):
		"""(through, records after `since` up to `through`), from one read; records is None
		when some of them left the window."""
		with self._lock:
			if since < self._floor:
				return self._sequence, None
			return self._sequence, tuple(self._after(since))

	def _after(self, since):
		# Under the lock: back from the newest record, since sequences are consecutive.
		result = []
		for record in reversed(self._records):
			if record.sequence <= since:
				break
			result.append(record)
		result.reverse()
		return result
