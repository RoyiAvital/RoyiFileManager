from dataclasses import FrozenInstanceError, dataclass
from array import array

from fman.impl.native import _items

NATIVE_LOCAL = 'native_local'
NETWORK = 'network'
UNKNOWN = 'unknown'


@dataclass(frozen=True, slots=True)
class LocationInfo:
	location: str
	access_hint: str


_FIELDS = ('location', 'names', 'is_dir', 'sizes', 'mtimes_ns', 'attributes', 'created_ns', 'identities', 'scope',
	'labels', 'extra')
_SORT_FIELDS = {'name': _items.DISPLAY_NAMES, 'size': _items.SIZES, 'modified': _items.MTIMES_NS}
_COLUMNS = {'names': _items.NAMES, 'is_dir': _items.IS_DIR, 'sizes': _items.SIZES, 'mtimes_ns': _items.MTIMES_NS,
	'attributes': _items.ATTRIBUTES, 'created_ns': _items.CREATED_NS, 'identities': _items.IDENTITIES,
	'labels': _items.LABELS}


class Listing:
	"""An immutable snapshot of a location's entries (Done/FSPaneArch003.md).

	The entries live in one native item table. The column attributes
	(`names`, `is_dir`, `sizes`, `mtimes_ns`, `attributes`, `created_ns`,
	`identities`, `labels`, `extra`) build their tuples on first read and keep
	them, so reading a whole column costs its objects once per listing. The
	`*_at(index)` readers return single values without building a column; a
	listing that is only shown and sorted holds no column objects.

	Values: `int`, `float`, `bool` or `str`, with None for unknown. Integers
	fit 64 bits and attributes 32 bits. A date outside 64-bit nanoseconds
	(1677-2262), or exactly -2**63, reads back as unknown: None in `mtimes_ns`,
	0 in `created_ns`. Texts hold at most 32,767 UTF-16 units and survive
	UTF-16 unchanged (no surrogate pair written as two code points); names and
	labels hold no NUL. Each provider column holds one type; NaN is rejected.
	"""

	__slots__ = ('location', 'scope', '_table', '_count', '_keys', '_extras', 'names', 'is_dir', 'sizes', 'mtimes_ns',
		'attributes', 'created_ns', 'identities', 'labels', 'extra', 'display_names', '__weakref__')

	def __init__(self, location, names, is_dir, sizes, mtimes_ns, attributes, created_ns, identities, scope,
		labels=None, extra=()):
		if type(scope) is not tuple or len(scope) != 2 or type(scope[0]) is not int or \
			type(scope[1]) is not bytes or len(scope[1]) != 16:
			raise ValueError('Invalid directory identity scope')
		extra = tuple((key, values) for key, values in extra)
		keys = tuple(key for key, values in extra)
		if any(type(key) is not str or not key for key in keys) or len(set(keys)) != len(keys):
			raise ValueError('Invalid provider column')
		table = _items.build(names, is_dir, sizes, mtimes_ns, attributes, created_ns, identities, labels,
			tuple(values for key, values in extra))
		_initialize(self, location, scope, table, keys)

	@classmethod
	def create(cls, location, names, *, is_dir=None, sizes=None, mtimes_ns=None,
		attributes=None, created_ns=None, identities=None, scope=None, labels=None, extra=()):
		names = tuple(names)
		count = len(names)
		zeros = (0,) * count
		return cls(location, names, (False,) * count if is_dir is None else is_dir,
			(None,) * count if sizes is None else sizes,
			(None,) * count if mtimes_ns is None else mtimes_ns,
			zeros if attributes is None else attributes,
			zeros if created_ns is None else created_ns,
			bytes(16 * count) if identities is None else identities,
			(0, bytes(16)) if scope is None else scope, labels, extra)

	@classmethod
	def _from_table(cls, location, scope, table):
		"""A listing of a table the native scan filled (core.fs.local.windows.listing):
		its entries are valid by construction."""
		listing = object.__new__(cls)
		_initialize(listing, location, scope, table, ())
		return listing

	def __getattr__(self, name):
		"""Builds a column attribute on its first read; its slot then answers every later read
		directly. Two threads may both build it; either result is the same."""
		field = _COLUMNS.get(name)
		if field is not None:
			value = _items.column(self._table, field)
		elif name == 'extra':
			value = tuple((key, self.column(key)) for key in self._keys)
		elif name == 'display_names':
			value = self.names if self.labels is None else self.labels
		else:
			raise AttributeError('%r object has no attribute %r' % (type(self).__name__, name))
		object.__setattr__(self, name, value)
		return value

	def column(self, name):
		"""Provider column `name` as a tuple, built on its first read; the other columns stay unread."""
		values = self._extras.get(name)
		if values is None:
			values = self._extras.setdefault(name, _items.column(self._table, _items.EXTRA + self._key_index(name)))
		return values

	def name_at(self, index):
		return _items.get(self._table, _items.NAMES, index)

	def display_name_at(self, index):
		return _items.get(self._table, _items.DISPLAY_NAMES, index)

	def is_dir_at(self, index):
		return _items.get(self._table, _items.IS_DIR, index)

	def size_at(self, index):
		return _items.get(self._table, _items.SIZES, index)

	def mtime_ns_at(self, index):
		return _items.get(self._table, _items.MTIMES_NS, index)

	def attributes_at(self, index):
		return _items.get(self._table, _items.ATTRIBUTES, index)

	def column_at(self, name, index):
		return _items.get(self._table, _items.EXTRA + self._key_index(name), index)

	def identity(self, index):
		return _items.get(self._table, _items.IDENTITIES, index), _items.get(self._table, _items.CREATED_NS, index)

	def index_of(self, name):
		"""The entry named `name`, or -1; the first lookup builds a name index (12 B per entry)."""
		return _items.find(self._table, name)

	def _sort(self, field, ascending, overlay=None):
		"""Every entry in display order (Done/FSPaneArch003.md D1): folders first, values in
		the direction, unknown values last, ties in ascending Name order. `field` is 'name',
		'size', 'modified' or ('extra', key). For 'size', folders sort by `overlay`
		({entry: bytes or None}; unknown when absent) and files by their size."""
		code = _items.EXTRA + self._key_index(field[1]) if type(field) is tuple else _SORT_FIELDS[field]
		return array('I', _items.sort(self._table, code, ascending, overlay))

	def _without_attributes(self, order, mask):
		"""The entries of `order` without any `mask` attribute bit, in that order."""
		return array('I', _items.filter(self._table, _entries(order), (_items.ATTRIBUTES, 'none_of', mask)))

	def _matching(self, order, program, check=None, positions=False):
		"""The entries of `order` whose display names match `program`
		(fman.impl.filter_pattern.FilterMatcher.program), in that order; with
		`positions`, their positions in `order`. Native, without the GIL; `check`
		runs about every 10 ms (Done/FilterFiles002.md)."""
		return array('I', _items.filter(self._table, _entries(order), (_items.DISPLAY_NAMES, 'pattern', program),
			check, positions))

	def _first_with_prefix(self, order, prefix, check=None):
		"""The position in `order` of the first entry whose display name, lowered as
		str.lower() lowers it, starts with `prefix`; None when there is none."""
		position = _items.first(self._table, _entries(order), (_items.DISPLAY_NAMES, 'lower_prefix', prefix), check)
		return None if position < 0 else position

	def _folders(self):
		"""The folder entries, in Name order."""
		return array('I', _items.folders(self._table))

	def _key_index(self, name):
		try:
			return self._keys.index(name)
		except ValueError:
			raise KeyError(name) from None

	def __len__(self):
		return self._count

	def __bool__(self):
		# A snapshot is true even when it is empty, as before it had a length.
		return True

	def __eq__(self, other):
		if type(other) is not Listing:
			return NotImplemented
		return self.location == other.location and self.scope == other.scope and self._keys == other._keys \
			and _items.equal(self._table, other._table)

	def __hash__(self):
		return hash((self.location, self._count))

	def __repr__(self):
		return 'Listing(%r, %d entries)' % (self.location, self._count)

	def __replace__(self, **changes):
		"""copy.replace(listing, field=value, ...): a new listing, validated as `Listing(...)`."""
		unknown = changes.keys() - set(_FIELDS)
		if unknown:
			raise TypeError('Unknown Listing fields: ' + ', '.join(sorted(unknown)))
		return Listing(**{field: changes[field] if field in changes else getattr(self, field) for field in _FIELDS})

	def __setattr__(self, name, value):
		raise FrozenInstanceError('cannot assign to field %r' % name)

	def __delattr__(self, name):
		raise FrozenInstanceError('cannot delete field %r' % name)


def _entries(order):
	"""`order` as the uint32 buffer the native queries read: converted by value, so an
	order of another width (array('H'), a tuple or bytes from a column's order()) keeps its entries."""
	if type(order) is array and order.typecode == 'I':
		return order
	# array() would read bytes and bytearray as raw storage, not as indices.
	return array('I', iter(order) if isinstance(order, (bytes, bytearray)) else order)


def _initialize(listing, location, scope, table, keys):
	# The column slots stay unset until their first read (Listing.__getattr__).
	assign = object.__setattr__
	assign(listing, 'location', location)
	assign(listing, 'scope', scope)
	assign(listing, '_table', table)
	assign(listing, '_count', _items.count(table))
	assign(listing, '_keys', keys)
	assign(listing, '_extras', {})


def reconcile(previous, current, check_canceled=lambda: None, touched=None) -> dict | None:
	"""Return safe old-to-new indices, or None if every entry keeps its index.

	A pair needs a known (nonzero) identity and the same known creation time
	(an unknown one, read back as 0, verifies nothing): the entry of the same
	name first, else the only entry with that identity on both sides.

	`touched` (Done/FSPaneArch004.md): None, or the names the application
	changed since `previous` was scanned. With names, an entry without a
	verifiable identity also pairs with the current entry of the same name when
	that entry is not paired by identity, the name is not touched (compared
	case-insensitively), the kind is the same, size and modification time are
	known on both sides and equal, and the creation time and identity are equal
	where both sides know them. Native; `check_canceled` runs before and after."""
	if previous.location != current.location or previous.scope != current.scope:
		return {}
	check_canceled()
	result = _items.reconcile(previous._table, current._table, None if touched is None else tuple(touched))
	check_canceled()
	return result