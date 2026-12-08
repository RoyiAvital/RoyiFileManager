from collections import namedtuple
from datetime import datetime

from fman.url import as_human_readable, basename, normalize, splitscheme

import ntpath


DEFAULT_MAX_FAVORITES = 200
# A search result's address (Done/FSPaneArch007.md, part 3).
SEARCH = 'search://'
Favorite = namedtuple('Favorite', 'name url')
AddResult = namedtuple('AddResult', 'favorite evicted')
# added / opened are ISO 8601 local times or None (entries saved before usage tracking).
Usage = namedtuple('Usage', 'added opened count')
NO_USAGE = Usage(None, None, 0)


def now():
	return datetime.now().astimezone().isoformat(timespec='seconds')


class FavoritesStore:
	def __init__(
		self, favorites=(), max_favorites=DEFAULT_MAX_FAVORITES,
		invalid_count=0, windows=None
	):
		self._windows = True if windows is None else windows
		self._favorites = list(favorites)
		self._keys = [self.key(favorite.url, self._windows)
					  for favorite in self._favorites]
		self._usage = {}
		self.max_favorites = max_favorites
		self.invalid_count = invalid_count

	@classmethod
	def load(cls, value, windows=None):
		invalid_count = 0
		if not isinstance(value, dict):
			value = {}
			invalid_count += 1
		max_favorites = value.get('max_favorites', DEFAULT_MAX_FAVORITES)
		if isinstance(max_favorites, bool) or \
				not isinstance(max_favorites, int) or max_favorites < 1:
			max_favorites = DEFAULT_MAX_FAVORITES
			invalid_count += 1
		entries = value.get('favorites', [])
		if not isinstance(entries, list):
			entries = []
			invalid_count += 1
		store = cls((), max_favorites, invalid_count, windows)
		seen = set()
		for entry in entries:
			favorite = store._parse_entry(entry)
			if favorite is None:
				store.invalid_count += 1
				continue
			key = store.key(favorite.url, store._windows)
			if key in seen:
				store.invalid_count += 1
				continue
			seen.add(key)
			if len(store._favorites) == max_favorites:
				store.invalid_count += 1
				continue
			store._favorites.append(favorite)
			store._keys.append(key)
			usage = _parse_usage(entry)
			if usage != NO_USAGE:
				store._usage[key] = usage
		return store

	@property
	def favorites(self):
		return tuple(self._favorites)

	@property
	def usages(self):
		"""Usage records aligned with favorites."""
		return tuple(self._usage.get(key, NO_USAGE) for key in self._keys)

	def contains(self, url):
		return self.find(url) is not None

	def find(self, url):
		key = self.key(url, self._windows)
		try:
			return self._favorites[self._keys.index(key)]
		except ValueError:
			pass

	def would_evict(self, url):
		return not self.contains(url) and \
			len(self._favorites) >= self.max_favorites

	def add(self, url, name=None, when=None):
		url = self._normalize_url(url)
		key = self.key(url, self._windows)
		when = when or now()
		try:
			index = self._keys.index(key)
		except ValueError:
			pass
		else:
			favorite = self._favorites.pop(index)
			self._favorites.insert(0, favorite)
			self._keys.insert(0, self._keys.pop(index))
			self._usage[key] = self._usage.get(key, NO_USAGE)._replace(added=when)
			return AddResult(favorite, None)
		if name is None:
			name = self._default_name(url)
		name = self._normalize_name(name)
		favorite = Favorite(name, url)
		self._favorites.insert(0, favorite)
		self._keys.insert(0, key)
		self._usage[key] = NO_USAGE._replace(added=when)
		evicted = None
		if len(self._favorites) > self.max_favorites:
			evicted = self._favorites.pop()
			self._usage.pop(self._keys.pop(), None)
		return AddResult(favorite, evicted)

	def remove(self, url):
		key = self.key(url, self._windows)
		try:
			index = self._keys.index(key)
		except ValueError:
			return
		self._keys.pop(index)
		self._usage.pop(key, None)
		return self._favorites.pop(index)

	def record_open(self, url, when=None):
		key = self.key(url, self._windows)
		if key not in self._keys:
			return False
		usage = self._usage.get(key, NO_USAGE)
		self._usage[key] = usage._replace(opened=when or now(), count=usage.count + 1)
		return True

	def rename(self, url, name):
		name = self._normalize_name(name)
		key = self.key(url, self._windows)
		try:
			index = self._keys.index(key)
		except ValueError:
			return False
		favorite = self._favorites[index]
		self._favorites[index] = Favorite(name, favorite.url)
		return True

	def to_json(self):
		entries = []
		for favorite, usage in zip(self._favorites, self.usages):
			entry = favorite._asdict()
			if usage.added:
				entry['added'] = usage.added
			if usage.opened:
				entry['opened'] = usage.opened
			if usage.count:
				entry['count'] = usage.count
			entries.append(entry)
		return {'favorites': entries, 'max_favorites': self.max_favorites}

	def _parse_entry(self, entry):
		if not isinstance(entry, dict):
			return None
		name = entry.get('name')
		url = entry.get('url')
		try:
			name = self._normalize_name(name)
			url = self._normalize_url(url)
		except (TypeError, ValueError):
			return None
		return Favorite(name, url)

	@staticmethod
	def key(url, windows=None):
		url = FavoritesStore._normalize_url(url)
		scheme = splitscheme(url)[0]
		if windows is None:
			windows = True
		if windows and scheme == 'file://':
			# Simple per-character lowercase, like Windows names; casefold() would merge ß and ss.
			return ntpath.normcase(url)
		return url

	@staticmethod
	def _normalize_url(url):
		if not isinstance(url, str):
			raise TypeError()
		if url.startswith(SEARCH):
			# A search result's address is kept as written: its text is no path.
			return url
		if url.startswith('view://'):
			# A numbered search result lives for one session (Done/FSPaneArch007.md).
			raise ValueError()
		return normalize(url)

	@staticmethod
	def _normalize_name(name):
		if not isinstance(name, str):
			raise TypeError()
		name = name.strip()
		if not name:
			raise ValueError()
		return name

	@staticmethod
	def _default_name(url):
		if url.startswith(SEARCH):
			return url[len(SEARCH):]
		name = basename(url)
		if name:
			scheme = splitscheme(url)[0]
			if scheme == 'file://' and name.endswith(':'):
				return name + '\\'
			return name
		return as_human_readable(url)


def _parse_time(value):
	if not isinstance(value, str):
		return None
	try:
		datetime.fromisoformat(value)
	except ValueError:
		return None
	return value


def _parse_usage(entry):
	"""Invalid usage values are dropped; the favorite itself stays valid."""
	count = entry.get('count', 0)
	if type(count) is not int or count < 0:
		count = 0
	return Usage(_parse_time(entry.get('added')), _parse_time(entry.get('opened')), count)