import os
from struct import Struct

from fman.impl.native import _items
from fman.listing import Listing


_RECORD = Struct('<IIqqqqqqIIII16s')
_EPOCH = 116444736000000000
# The longest Windows path as UTF-16: no name is longer (NTFS and ReFS allow 255 units).
_MAX_NAME_BYTES = 2 * 32767
_LINK_TAGS = (0xA0000003, 0xA000000C)


def records(data):
	"""Reference parser: what `_items` computes per record, in Python.

	Not used by scan(); kept as the readable specification that the tests and
	src/misc/benchmark_items.py compare the native module against.
	"""
	offset = 0
	while True:
		if offset + _RECORD.size > len(data):
			raise ValueError('Truncated directory record')
		values = _RECORD.unpack_from(data, offset)
		next_offset, _, created, _, modified, _, size, _, attributes, length, _, tag, identity = values
		end = offset + _RECORD.size + length
		if not length or length % 2 or length > _MAX_NAME_BYTES or end > len(data) or size < 0:
			raise ValueError('Invalid directory record')
		if next_offset and (next_offset % 8 or next_offset < _RECORD.size + length
			or offset + next_offset + _RECORD.size > len(data)):
			raise ValueError('Invalid directory record offset')
		name = data[offset + _RECORD.size:end].decode('utf-16-le', errors='surrogatepass')
		if name not in ('.', '..'):
			# Other NTFS drivers can store these; Listing rejects them, so the parser must too.
			if '/' in name or '\\' in name or '\x00' in name:
				raise ValueError('Invalid directory entry name')
			yield name, size, _nanoseconds(modified, None), attributes, tag, identity, _nanoseconds(created, 0)
		if not next_offset:
			return
		offset += next_offset


def _nanoseconds(filetime, unknown):
	"""Unix nanoseconds of a FILETIME; `unknown` outside 64 bits, such as FILETIME 0 ("not set")."""
	value = (filetime - _EPOCH) * 100
	return value if -2**63 < value < 2**63 else unknown


def scan(location, path, check_canceled, previous=None):
	"""Native enumeration (Done/DirectoryEnumerator001.md) into an item table
	(Done/FSPaneArch003.md); its Listing creates Python objects only for what
	is read.

	`_items.scan` reads the folder's FILE_ID_EXTD_DIR_INFO batches (see
	records()) on its own threads, sorts the Name order and returns the
	folder's scope and table, or None for a volume without stable identities
	(UNC, FAT, ...). Per entry, in Python:
	  names.append(name); is_dir.append(bool(attributes & FILE_ATTRIBUTE_DIRECTORY))
	  sizes.append(size); mtimes.append(modified); attributes.append(attributes)
	  created.append(birth); identities.extend(identity)
	and for a reparse point with a tag in _LINK_TAGS, when it succeeds:
	  metadata = os.stat(os.path.join(path, name))
	  is_dir, size, modified = S_ISDIR(metadata.st_mode), metadata.st_size, metadata.st_mtime_ns
	With `previous`, the last scanned Listing of this location, an unchanged
	folder returns `previous` itself.
	"""
	check_canceled()
	if path.startswith('\\\\') or not os.path.isabs(path):
		return None
	if previous is not None and previous.location != location:
		previous = None
	result = _items.scan('\\\\?\\' + os.path.abspath(path), os.path.join(path, ''), _LINK_TAGS, check_canceled,
		previous)
	if result is None or result is previous:
		return result
	scope, table = result
	return Listing._from_table(location, scope, table)