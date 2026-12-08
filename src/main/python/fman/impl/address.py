"""Addresses of search results (Plan/FSPaneArch007.md, part 3): a chain of searches as text.

`C:\\src > fd *.cpp > [test] rg TODO` finds the .cpp files below C:\\src, then the lines
with TODO in those the Filter Bar text `test` shows. Visiting an address runs its
searches; the pane shows the last step's result. It is what a user types:

	address = source " > " step *(" > " step)
	source  = an absolute drive or UNC folder, or "My Computer"
	step    = ["[" filter "]" ["(hidden)"] " "] tool ["(" option *(" " option) ")"] [" " line]
	tool    = "fd" / "rg" / "es"
	option  = key ":" value

A step begins at " > " followed by a tool (then a space, "(" or the end) or by "[". The
line is the Search Strip's line as typed, to the end of its step: no quotes and no
escapes; the lines of fd and rg are trimmed, as the strip trims them. An address is one
line. In a filter, "]]" is a "]". The options are the toggles that differ from
DEFAULTS, which are frozen here: an address reads the same in later versions. One writer
and one reader; a chain whose text does not read back the same has no address.
"""

from dataclasses import dataclass

import ntpath
import re

SCHEME = 'search://'
MY_COMPUTER = 'My Computer'
SEPARATOR = ' > '
MAX_STEPS = 8
MAX_LENGTH = 2000
# The Search Strip's generators by tool.
KINDS = {'fd': 'names', 'rg': 'contents', 'es': 'everything'}
TOOLS = {kind: tool for tool, kind in KINDS.items()}
# The format's defaults: changing one changes what existing addresses mean.
DEFAULTS = {
	'fd': {'mode': 'glob', 'case': 'smart', 'recursive': True, 'hidden': False, 'ignore': True, 'links': False},
	'rg': {'mode': 'literal', 'case': 'smart', 'recursive': True, 'rows': 'lines'},
	'es': {'match_case': False, 'whole_words': False, 'match_path': False, 'regex': False},
}
CHOICES = {'mode': ('literal', 'glob', 'regex'), 'case': ('smart', 'sensitive', 'insensitive'), 'rows': ('lines', 'files')}
HIDDEN = '(hidden)'
_STEP = re.compile(r' > (?=(?:fd|rg|es)(?:[ (]|$)|\[)')
_TOOL = re.compile(r'([a-z]+)(?:\(([^)]*)\))?(?: (.*)|$)')
_UNC = re.compile(r'\\\\[^\\?.][^\\]*\\[^\\]+')


@dataclass(frozen=True)
class Stage:
	"""One step: its `tool`, the query `line`, the `options` that differ from DEFAULTS
	((key, value) pairs sorted by key) and whether it runs on the `shown` items of what
	precedes it, with their Filter Bar text (`filter`) and, for a folder, whether it
	showed `hidden` entries. A later step always runs on the rows before it."""
	tool: str
	line: str = ''
	options: tuple = ()
	shown: bool = False
	filter: str = ''
	hidden: bool = False

	@property
	def kind(self):
		return KINDS[self.tool]

	def state(self):
		"""The strip's toggles for this step."""
		return dict(DEFAULTS[self.tool], **dict(self.options))


@dataclass(frozen=True)
class Address:
	"""A `source` folder ('' for My Computer) and its `stages`, first to last."""
	source: str
	stages: tuple


def is_address(url):
	return isinstance(url, str) and url.startswith(SCHEME)


def looks_like_address(text):
	"""Whether typed text is an address rather than a path: it holds " > "."""
	return SEPARATOR in text


def text_of(url):
	return url[len(SCHEME):]


def options_of(tool, state):
	"""The (key, value) pairs of `state` (the strip's toggles) that differ from the tool's
	defaults; ValueError for a toggle the format doesn't know."""
	defaults = DEFAULTS[tool]
	unknown = set(state) - set(defaults)
	if unknown:
		raise ValueError('Not part of an address: %s' % ', '.join(sorted(unknown)))
	return tuple(sorted((key, value) for key, value in state.items() if value != defaults[key]))


def write(address):
	"""The text of `address`."""
	parts = [address.source or MY_COMPUTER]
	for index, stage in enumerate(address.stages):
		text = ''
		if stage.shown and (index == 0 or stage.filter):
			text = '[%s]%s ' % (stage.filter.replace(']', ']]'), HIDDEN if stage.hidden else '')
		text += stage.tool
		if stage.options:
			text += '(%s)' % ' '.join('%s:%s' % (key, _value_text(value)) for key, value in stage.options)
		if stage.line:
			text += ' ' + stage.line
		parts.append(text)
	return SEPARATOR.join(parts)


def parse(text):
	"""The Address of `text`; ValueError, with the reason, for one that cannot be read."""
	if len(text) > MAX_LENGTH:
		raise ValueError('An address has at most {:,} characters.'.format(MAX_LENGTH))
	if any(character in text for character in '\r\n\0'):
		raise ValueError('An address is one line, with no line breaks.')
	pieces = _STEP.split(text)
	if len(pieces) < 2:
		if SEPARATOR in text:
			word = text.split(SEPARATOR, 1)[1].split(' ', 1)[0].split('(', 1)[0]
			raise ValueError('Unknown tool "%s": use fd, rg or es.' % word)
		raise ValueError('An address is a folder, " > " and a search, such as C:\\src > fd *.cpp')
	if len(pieces) - 1 > MAX_STEPS:
		raise ValueError('An address has at most %d steps.' % MAX_STEPS)
	source = _source(pieces[0])
	stages = tuple(_stage(piece, index == 0) for index, piece in enumerate(pieces[1:]))
	_check(source, stages)
	return Address(source, stages)


def _value_text(value):
	if value is True:
		return 'on'
	if value is False:
		return 'off'
	return value


def _source(text):
	if text.strip().lower() == MY_COMPUTER.lower():
		return ''
	if '"' in text or '\0' in text or '>' in text:
		raise ValueError('Not a folder: %s' % text)
	drive = re.match(r'[A-Za-z]:(\\|$)', text)
	if not (drive or _UNC.match(text)):
		raise ValueError('An address starts with a folder, such as C:\\src, or with My Computer: %s' % text)
	return ntpath.normpath(text + ('\\' if re.fullmatch(r'[A-Za-z]:', text) else ''))


def _stage(text, first):
	shown, filter_, hidden, position = False, '', False, 0
	if text.startswith('['):
		shown, position, parts = True, 1, []
		while True:
			end = text.find(']', position)
			if end < 0:
				raise ValueError('A filter needs its closing "]": %s' % text)
			if text[end + 1:end + 2] == ']':
				parts.append(text[position:end + 1])
				position = end + 2
				continue
			parts.append(text[position:end])
			position = end + 1
			break
		filter_ = ''.join(parts)
		if text.startswith(HIDDEN, position):
			hidden, position = True, position + len(HIDDEN)
		if text[position:position + 1] != ' ':
			raise ValueError('A tool follows the filter, as in [*.log] rg error: %s' % text)
		position += 1
	match = _TOOL.match(text, position)
	if match is None or match.group(1) not in KINDS:
		word = text[position:].split(' ', 1)[0].split('(', 1)[0]
		if word in KINDS and text.startswith(word + '(', position):
			if ')' not in text[position:]:
				raise ValueError('The options need their closing ")": %s' % text)
			raise ValueError('A space follows the options, as in fd(hidden:on) *.cpp: %s' % text)
		raise ValueError('Unknown tool "%s": use fd, rg or es.' % word)
	tool, options, line = match.group(1), match.group(2), match.group(3) or ''
	if tool != 'es':
		# The strip trims the lines of fd and rg; Everything's line is read as typed.
		line = line.strip()
	return Stage(tool, line, _options(tool, options) if options is not None else (),
		shown or not first, filter_, hidden)


def _options(tool, text):
	defaults, result = DEFAULTS[tool], {}
	if not text.strip():
		raise ValueError('Write options as %s(key:value), or leave the parentheses out.' % tool)
	for word in text.split():
		key, _, value = word.partition(':')
		if key not in defaults:
			raise ValueError('%s has no option "%s": %s' % (tool, key, ', '.join(defaults)))
		if key in result:
			raise ValueError('Option "%s" is set twice.' % key)
		if key in CHOICES:
			if value not in CHOICES[key]:
				raise ValueError('%s:%s: use %s.' % (key, value, ', '.join(CHOICES[key])))
		elif value in ('on', 'off'):
			value = value == 'on'
		else:
			raise ValueError('%s:%s: use on or off.' % (key, value))
		result[key] = value
	return tuple(sorted((key, value) for key, value in result.items() if value != defaults[key]))


def _check(source, stages):
	first = stages[0]
	for index, stage in enumerate(stages):
		if index and stage.tool != 'rg':
			raise ValueError('%s starts a chain: only rg follows a step.' % stage.tool)
		if stage.hidden and (index or not stage.shown):
			raise ValueError('(hidden) belongs to the shown items of a folder: [*.log](hidden) rg error')
	if first.tool == 'es':
		if first.shown:
			raise ValueError('es searches the Everything database, not shown items.')
	elif not source:
		raise ValueError('%s needs a folder; My Computer is searched with es.' % first.tool)
	elif first.tool == 'fd' and first.shown:
		raise ValueError('fd searches a folder, not shown items.')
