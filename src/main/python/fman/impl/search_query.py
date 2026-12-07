"""The Search Strip's query line (Done/FSPaneArch005.md): free text and `key:value` tokens.

The free text is the pattern. A token sets one option for this query; one that
cannot be read is reported with its span and ignored. Free text in double quotes
is literal, spaces and colons included. Values with spaces are quoted the same way.
"""

from dataclasses import dataclass
from datetime import date

import re

NAMES, CONTENTS = 'names', 'contents'
MODES = ('literal', 'glob', 'regex')
CASES = ('smart', 'sensitive', 'insensitive')
TYPES = ('all', 'f', 'd', 'l', 'x', 'ef', 'ed', 's', 'p', 'b', 'c')
UNITS = {'': 1, 'b': 1, 'k': 1000, 'm': 1000000, 'g': 1000000000}
DURATION = re.compile(r'(\d{1,9})(min|s|h|d|w)')
MAX_PATTERN = 255

# key: (option, kinds, meaning, example)
TOKENS = {
	'ext': ('ext', (NAMES, CONTENTS), 'Extensions, separated by ;', 'ext:cpp;h'),
	'not': ('exclude', (NAMES, CONTENTS), 'Exclude names or paths matching these globs', 'not:build;*.tmp'),
	'name': ('name', (CONTENTS,), 'Files whose name matches a glob, or /a regular expression/', 'name:*test*'),
	'type': ('type', (NAMES,), 'Entry type: f, d, l, x, ef, ed, s, p, b, c or all', 'type:d'),
	'size': ('size', (NAMES,), 'Size in bytes, k, m or g (inclusive)', 'size:>10k  size:1m..5m'),
	'mod': ('modified', (NAMES,), 'Modified within (<) or before (>) a duration, or between dates', 'mod:<7d  mod:2026-12-01..'),
	'depth': ('depth', (NAMES, CONTENTS), 'Search at most this many folder levels', 'depth:3'),
	'case': ('case', (NAMES, CONTENTS), 'Case: smart, sensitive or insensitive', 'case:sensitive'),
	'path': ('full_path', (NAMES,), 'Match the full path, not only the name', 'path:on'),
	'hidden': ('hidden', (NAMES,), 'Include hidden entries', 'hidden:on'),
	'ignore': ('ignore', (NAMES,), 'Honor .gitignore files', 'ignore:off'),
	'links': ('links', (NAMES,), 'Follow symbolic links', 'links:on'),
	'enc': ('encoding', (CONTENTS,), 'Text encoding: auto or windows-1252', 'enc:windows-1252'),
	'max': ('max', (NAMES, CONTENTS), 'Keep at most this many rows', 'max:1000'),
	'rows': ('rows', (CONTENTS,), 'One row per matching line, or per file', 'rows:files'),
}


@dataclass(frozen=True)
class Token:
	start: int
	end: int
	key: str
	text: str
	error: str = ''


@dataclass(frozen=True)
class Query:
	text: str
	tokens: tuple
	options: dict

	@property
	def errors(self):
		return tuple(token for token in self.tokens if token.error)


def keys(kind):
	return tuple(key for key, spec in TOKENS.items() if kind in spec[1])


def parse(line, kind):
	"""The free text, the tokens (with their spans and errors) and the options they set."""
	words, tokens, options = [], [], {}
	position, length = 0, len(line)
	known = keys(kind)
	while position < length:
		if line[position].isspace():
			position += 1
			continue
		start = position
		match = re.match(r'([a-z]+):', line[position:])
		if match and match.group(1) in known:
			key = match.group(1)
			value, position = _value(line, position + len(match.group(0)))
			error = ''
			try:
				options[TOKENS[key][0]] = _read(key, value)
			except ValueError as failure:
				error = str(failure)
			tokens.append(Token(start, position, key, value, error))
			continue
		value, position = _value(line, position)
		words.append(value)
	return Query(' '.join(words), tuple(tokens), options)


def _value(line, position):
	"""A word from `position`: up to the next space, or a quoted text without its quotes."""
	if position < len(line) and line[position] == '"':
		position += 1
		parts = []
		while position < len(line) and line[position] != '"':
			if line[position] == '\\' and line[position + 1:position + 2] in ('"', '\\'):
				position += 1
			parts.append(line[position])
			position += 1
		return ''.join(parts), position + 1
	end = position
	while end < len(line) and not line[end].isspace():
		end += 1
	return line[position:end], end


def quote(value):
	if value and not any(char.isspace() or char == '"' for char in value):
		return value
	return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def set_token(line, key, value):
	"""`line` with `key:value` replacing its `key` tokens, or appended; a None value removes them."""
	query = parse(line, CONTENTS if key in ('name', 'enc', 'rows') else NAMES)
	spans = [token for token in query.tokens if token.key == key]
	text = None if value is None else key + ':' + quote(value)
	for token in reversed(spans):
		start, end = token.start, token.end
		if token is spans[0] and text is not None:
			line = line[:start] + text + line[end:]
			continue
		if end < len(line) and line[end] == ' ':
			end += 1
		elif start and line[start - 1] == ' ':
			start -= 1
		line = line[:start] + line[end:]
	if not spans and text is not None:
		line = line.rstrip() + (' ' if line.strip() else '') + text
	return line


def _flag(value):
	if value not in ('on', 'off'):
		raise ValueError('Use on or off.')
	return value == 'on'


def _integer(value, maximum=10**9):
	if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= maximum:
		raise ValueError('Use a whole number from 1 to {:,}.'.format(maximum))
	return int(value)


def _list(value, exclusions):
	if not value:
		raise ValueError('Give at least one value.')
	parts, current, index = [], [], 0
	while index < len(value):
		if exclusions and value[index:index + 2] == '\\;':
			current.append(';')
			index += 2
			continue
		if value[index] == ';':
			parts.append(''.join(current).strip())
			current = []
		else:
			current.append(value[index])
		index += 1
	parts.append(''.join(current).strip())
	if any(not part for part in parts):
		raise ValueError('An entry is empty.')
	if not exclusions:
		parts = [part[1:] if part.startswith('.') else part for part in parts]
		if any(not part or any(char in part for char in '*?[]/\\:') for part in parts):
			raise ValueError('Use extensions without wildcards, such as cpp;h.')
	return tuple(parts)


def _bytes(value):
	match = re.fullmatch(r'(\d{1,15})([bkmg]?)', value.lower())
	if not match:
		raise ValueError('Use a number with b, k, m or g, such as 10k.')
	return int(match.group(1)) * UNITS[match.group(2)]


def _size(value):
	"""(minimum, maximum) in bytes, inclusive; None for an open end."""
	for prefix in ('>=', '<=', '>', '<'):
		if value.startswith(prefix):
			amount = _bytes(value[len(prefix):])
			return (amount, None) if prefix[0] == '>' else (None, amount)
	if '..' in value:
		low, high = value.split('..', 1)
		result = (_bytes(low) if low else None, _bytes(high) if high else None)
		if result == (None, None) or None not in result and result[0] > result[1]:
			raise ValueError('Give a range such as 1m..5m.')
		return result
	amount = _bytes(value)
	return amount, amount


def _day(value):
	try:
		parsed = date.fromisoformat(value)
	except ValueError:
		raise ValueError('Use dates as 2026-12-01.') from None
	if parsed.isoformat() != value or parsed < date(1752, 9, 14):
		raise ValueError('Use dates as 2026-12-01, from 1752-09-14.')
	return value


def _modified(value):
	"""('within' or 'before', duration) or ('dates', start, end); a date bound may be None."""
	for prefix, relation in (('<', 'within'), ('>', 'before')):
		if value.startswith(prefix):
			duration = value[1:]
			if not DURATION.fullmatch(duration):
				raise ValueError('Use a duration such as 30min, 12h, 7d or 2w.')
			return relation, duration
	if '..' in value:
		low, high = value.split('..', 1)
		start, end = (_day(low) if low else None), (_day(high) if high else None)
		if start is None and end is None or start and end and start > end:
			raise ValueError('Give dates such as 2026-12-01..2026-12-07.')
		return 'dates', start, end
	day = _day(value)
	return 'dates', day, day


def _name(value):
	if len(value) >= 2 and value.startswith('/') and value.endswith('/'):
		try:
			re.compile(value[1:-1], re.I)
		except re.error as error:
			raise ValueError('Invalid regular expression: %s' % error) from None
		return 'regex', value[1:-1]
	if not value:
		raise ValueError('Give a glob such as *test*.')
	return 'glob', value


def _read(key, value):
	if key == 'ext':
		return _list(value, False)
	if key == 'not':
		return _list(value, True)
	if key == 'name':
		return _name(value)
	if key == 'type':
		if value not in TYPES:
			raise ValueError('Type is one of ' + ', '.join(TYPES) + '.')
		return value
	if key == 'size':
		return _size(value)
	if key == 'mod':
		return _modified(value)
	if key == 'depth':
		return _integer(value, 1000)
	if key == 'max':
		return _integer(value, 1000000)
	if key == 'case':
		if value not in CASES:
			raise ValueError('Case is smart, sensitive or insensitive.')
		return value
	if key == 'enc':
		if value not in ('auto', 'windows-1252'):
			raise ValueError('Encoding is auto or windows-1252.')
		return value
	if key == 'rows':
		if value not in ('lines', 'files'):
			raise ValueError('Rows are lines or files.')
		return value
	return _flag(value)


def is_sensitive(text, case):
	"""Smart case is sensitive when the text has an upper-case letter."""
	return case == 'sensitive' or case == 'smart' and any(char.isupper() for char in text)


def names_pattern(text, mode, case):
	"""What `fd` gets for the free text: (pattern, fd mode, sensitive, check). `check` is
	None, or the Filter Bar's matcher, which then decides on each name `fd` returns.

	Glob mode reads the text as the Filter Bar does, with `!` literal. When matching
	ignores case, each literal becomes the class of every code point `re` matches to it
	and `?` and classes become `.`, so `fd` returns a superset; else the expression is exact."""
	if mode != 'glob':
		return text, mode, is_sensitive(text, case), None
	if len(text) > MAX_PATTERN:
		raise ValueError('A glob pattern holds at most %d characters.' % MAX_PATTERN)
	from fman.impl.filter_pattern import compile_filter
	matcher = compile_filter('\\' + text if text.startswith('!') else text)
	negate, start, end, segments = matcher.program
	sensitive = is_sensitive(text, case)
	parts = [''.join(_atom(atom, sensitive) for atom in segment) for segment in segments]
	pattern = ('^' if start else '') + '.*'.join(parts) + ('$' if end else '')
	return pattern, 'regex', True, None if sensitive else matcher


def _escape(code_point):
	char = chr(code_point)
	return char if char.isascii() and char.isalnum() else '\\x{%X}' % code_point


def _atom(atom, sensitive):
	if atom is None:
		return '.'
	if type(atom) is int:
		if sensitive:
			return _escape(atom)
		variants = case_variants(atom)
		return _escape(atom) if len(variants) == 1 else '[' + ''.join(map(_escape, variants)) + ']'
	if not sensitive:
		return '.'
	negated, ranges = atom
	body = ''.join(_escape(first) if first == last else _escape(first) + '-' + _escape(last) for first, last in ranges)
	return '[' + ('^' if negated else '') + body + ']'


_inverse = None


def case_variants(code_point):
	"""Every code point `re` matches to `code_point` when ignoring case, sorted."""
	global _inverse
	import _sre
	if _inverse is None:
		inverse = {}
		for other in range(0x20000):
			lower = _sre.unicode_tolower(other)
			if lower != other:
				inverse.setdefault(lower, []).append(other)
		_inverse = inverse
	from re import _compiler
	lower = _sre.unicode_tolower(code_point)
	result = {code_point}
	for target in (lower, *getattr(_compiler, '_EXTRA_CASES', {}).get(lower, ())):
		result.add(target)
		result.update(_inverse.get(target, ()))
	return sorted(result)
