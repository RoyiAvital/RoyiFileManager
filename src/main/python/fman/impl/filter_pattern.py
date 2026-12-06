from dataclasses import dataclass
from functools import cached_property

import ntpath
import re


MAX_FILTER_LENGTH = 255

def selection_pattern(name, directory=False):
	extension = '' if directory else ntpath.splitext(name)[1]
	if not extension:
		return '*'
	return '*' + ''.join('\\' + char if char in '\\*?[]^$!' else char for char in extension) + '$'


def selection_preview(listing, visible, baseline, text, selecting, check):
	"""The rows of `visible` (entries of `listing`) whose display names match `text`,
	and the marks they leave on `baseline`. Empty text matches nothing. Native."""
	check()
	matches = frozenset(listing._matching(visible, compile_filter(text).program, check, positions=True)) \
		if text else frozenset()
	check()
	return matches, frozenset(baseline | matches if selecting else baseline - matches)


@dataclass(frozen=True)
class FilterMatcher:
	"""A compiled Filter Bar text (Done/FilterFiles002.md).

	`program` is plain data for the native matcher (`Listing._matching`):
	(negate, anchored_start, anchored_end, segments), each segment a tuple of
	atoms: a code point, None (`?`) or a class (negated, ((first, last), ...)).
	`matches` is the reference: the regular expressions `texts`, compiled on
	its first call, never per keystroke."""
	texts: tuple = ()
	negate: bool = False
	text: str = ''
	program: tuple = (False, False, False, ())

	@cached_property
	def _reference(self):
		try:
			return tuple(re.compile(text, re.I) for text in self.texts), self.negate
		except re.error:
			return (re.compile(re.escape(self.text), re.I),), False

	def matches(self, name):
		segments, negate = self._reference
		if len(segments) == 1:
			return bool(segments[0].search(name)) != negate
		position = 0
		for segment in segments:
			match = segment.search(name, position)
			if match is None:
				return negate
			position = match.end()
		return not negate


def compile_filter(text):
	text = text[:MAX_FILTER_LENGTH]
	original = tuple(_tokenize(text))
	tokens = list(original)
	negate = bool(tokens and tokens[0][:2] == ('literal', '!'))
	if negate:
		tokens.pop(0)
	anchored_start = bool(tokens and tokens[0][:2] == ('literal', '^'))
	if anchored_start:
		tokens.pop(0)
	anchored_end = bool(tokens and tokens[-1][:2] == ('literal', '$'))
	if anchored_end:
		tokens.pop()
	if not tokens:
		tokens = original
		negate = anchored_start = anchored_end = False
	leading_star = bool(tokens and tokens[0][0] == 'star')
	trailing_star = bool(tokens and tokens[-1][0] == 'star')
	segments, programs = [], []
	current, atoms = [], []
	for kind, value, atom in tokens:
		if kind == 'star':
			if current:
				segments.append(''.join(current))
				programs.append(tuple(atoms))
				current, atoms = [], []
		else:
			current.append(value if kind == 'pattern' else re.escape(value))
			atoms.append(atom)
	if current:
		segments.append(''.join(current))
		programs.append(tuple(atoms))
	start = bool(segments) and anchored_start and not leading_star
	end = bool(segments) and anchored_end and not trailing_star
	if start:
		segments[0] = r'\A' + segments[0]
	if end:
		segments[-1] += r'\Z'
	if any(type(atom) is tuple and any(first > last for first, last in atom[1]) for atoms in programs for atom in atoms):
		# A range such as [z-a], which re refuses: the whole text is literal.
		program = (False, False, False, (tuple(map(ord, text)),))
	else:
		program = (negate, start, end, tuple(programs))
	return FilterMatcher(tuple(segments), negate, text, program)


def _tokenize(text):
	"""(kind, regular-expression text, atom) per token; the atom as in FilterMatcher.program."""
	position = 0
	while position < len(text):
		char = text[position]
		if char == '\\':
			position += 1
			if position < len(text):
				yield 'escaped', text[position], ord(text[position])
		elif char == '*':
			yield 'star', '', None
		elif char == '?':
			yield 'pattern', '.', None
		elif char == '[':
			character_class = _read_class(text, position)
			if character_class is not None:
				pattern, position, atom = character_class
				yield 'pattern', pattern, atom
			else:
				yield 'literal', char, ord(char)
		else:
			yield 'literal', char, ord(char)
		position += 1


def _read_class(text, start):
	position = start + 1
	negate = position < len(text) and text[position] == '!'
	position += int(negate)
	members = []
	while position < len(text):
		char = text[position]
		escaped = char == '\\' and position + 1 < len(text)
		if escaped:
			position += 1
			char = text[position]
		elif char == ']' and members:
			hyphens = [value == '-' and not literal and 0 < index < len(members) - 1
				and members[index - 1][0] != '-' and members[index + 1][0] != '-'
				for index, (value, literal) in enumerate(members)]
			body = ''.join('-' if hyphen else re.escape(value) for hyphen, (value, literal) in zip(hyphens, members))
			return '[' + ('^' if negate else '') + body + ']', position, (negate, _ranges(members, hyphens))
		members.append((char, escaped))
		position += 1
	return None


def _ranges(members, hyphens):
	"""A class's ranges, read left to right as re reads its text: a range hyphen
	joins the members on either side, unless the member before it ended a range."""
	ranges, index = [], 0
	while index < len(members):
		first = ord(members[index][0])
		if index + 2 < len(members) and hyphens[index + 1]:
			ranges.append((first, ord(members[index + 2][0])))
			index += 3
		else:
			ranges.append((first, first))
			index += 1
	return tuple(ranges)