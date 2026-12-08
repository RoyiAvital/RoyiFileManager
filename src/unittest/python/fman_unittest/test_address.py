from fman.impl.address import Address, Stage, options_of, parse, write
from random import Random
from unittest import TestCase


class AddressTest(TestCase):
	"""Addresses of search results (Plan/FSPaneArch007.md, part 3)."""

	def test_examples_read_as_their_chains(self):
		cases = (
			('C:\\src > fd *.cpp', Address('C:\\src', (Stage('fd', '*.cpp'),))),
			('C:\\src > fd *.cpp > rg TODO', Address('C:\\src', (Stage('fd', '*.cpp'), Stage('rg', 'TODO', shown=True)))),
			('C:\\src > fd *.cpp > [test] rg TODO',
				Address('C:\\src', (Stage('fd', '*.cpp'), Stage('rg', 'TODO', shown=True, filter='test')))),
			('C:\\logs > [*.log] rg error', Address('C:\\logs', (Stage('rg', 'error', shown=True, filter='*.log'),))),
			('C:\\logs > [](hidden) rg error', Address('C:\\logs', (Stage('rg', 'error', shown=True, hidden=True),))),
			('C:\\src > rg(mode:regex) ^\\s*#include',
				Address('C:\\src', (Stage('rg', '^\\s*#include', (('mode', 'regex'),)),))),
			('My Computer > es(regex:on) ^IMG_\\d+', Address('', (Stage('es', '^IMG_\\d+', (('regex', True),)),))),
			('C:\\src > fd(hidden:on ignore:off)', Address('C:\\src', (Stage('fd', '', (('hidden', True), ('ignore', False))),))),
			('\\\\server\\share\\docs > es report', Address('\\\\server\\share\\docs', (Stage('es', 'report'),))),
			# The line is the strip's line as typed: its quotes are its own.
			('My Computer > es "annual report"', Address('', (Stage('es', '"annual report"'),))),
			('C:\\src > rg "name: value" ext:md', Address('C:\\src', (Stage('rg', '"name: value" ext:md'),))),
			('C:\\src > rg a > b', Address('C:\\src', (Stage('rg', 'a > b'),))),
			('C:\\src > fd x > [a]]b] rg y',
				Address('C:\\src', (Stage('fd', 'x'), Stage('rg', 'y', shown=True, filter='a]b')))),
		)
		for text, expected in cases:
			with self.subTest(text=text):
				self.assertEqual(expected, parse(text))
				self.assertEqual(text, write(expected))

	def test_defaults_are_left_out_and_the_source_is_normalized(self):
		self.assertEqual(Address('C:\\', (Stage('fd', 'x'),)), parse('C: > fd(hidden:off) x'))
		self.assertEqual(Address('C:\\src', (Stage('fd', 'x'),)), parse('C:\\src\\ > fd x'))
		self.assertEqual(Address('', (Stage('es', 'x'),)), parse('my computer > es x'))
		# The lines of fd and rg are trimmed, as the strip trims them; Everything's is as typed.
		self.assertEqual(Address('C:\\src', (Stage('fd', '*.cpp'), Stage('rg', 'TODO', shown=True))),
			parse('C:\\src > fd  *.cpp  > rg TODO '))
		self.assertEqual(Address('', (Stage('es', ' x '),)), parse('My Computer > es  x '))
		self.assertEqual((('ignore', False),), options_of('fd', {'mode': 'glob', 'ignore': False}))
		with self.assertRaises(ValueError):
			options_of('fd', {'rows': 'files'})

	def test_errors_say_why(self):
		cases = (
			('C:\\src', 'folder, " > " and a search'),
			('C:\\src > fx foo', 'Unknown tool "fx"'),
			('src > fd x', 'starts with a folder'),
			('My Computer > fd x', 'fd needs a folder'),
			('C:\\src > [x] fd y', 'fd searches a folder'),
			('C:\\src > fd x > fd y', 'only rg follows'),
			('C:\\src > fd x > es y', 'only rg follows'),
			('My Computer > [x] es y', 'not shown items'),
			('C:\\src > [x rg y', 'closing "]"'),
			('C:\\src > [x]rg y', 'A tool follows the filter'),
			('C:\\src > fd(colour:on) x', 'no option "colour"'),
			('C:\\src > fd(hidden:yes) x', 'use on or off'),
			('C:\\src > rg(rows:all) x', 'use lines, files'),
			('C:\\src > fd(hidden:on hidden:off) x', 'set twice'),
			('C:\\src > fd() x', 'leave the parentheses out'),
			('C:\\src > fd x > [y](hidden) rg z', '(hidden) belongs'),
			('C:\\src > fd(hidden:on *.cpp', 'closing ")"'),
			('C:\\src > fd(hidden:on)*.cpp', 'A space follows the options'),
			('C:\\src > fd a\nb', 'no line breaks'),
			('C:\\src > rg a\0', 'no line breaks'),
			('C:\\src' + ' > rg x' * 9, 'at most 8 steps'),
			('C:\\src > rg ' + 'x' * 2000, 'at most 2,000 characters'),
		)
		for text, message in cases:
			with self.subTest(text=text):
				with self.assertRaises(ValueError) as error:
					parse(text)
				self.assertIn(message, str(error.exception))

	def test_written_chains_read_back(self):
		"""A chain the writer writes reads back as itself, whatever its lines and filters hold,
		unless one holds ">": then it may read as another chain, and views.address_of, which
		compares, gives no address."""
		random = Random(7)
		alphabet = ['a', 'b', ' ', ']', '[', '(', ')', '"', '\\', ':', 'fd', 'rg', 'es', '\u203a', '(hidden)']
		def text():
			return ''.join(random.choice(alphabet) for _ in range(random.randrange(6))).strip()
		for _ in range(5000):
			first = random.choice(('fd', 'rg', 'es'))
			options = (('case', 'sensitive'),) if first != 'es' and random.random() < .3 else ()
			if first == 'rg' and random.random() < .5:
				stages = [Stage('rg', text(), options, True, text(), random.random() < .5)]
			else:
				stages = [Stage(first, text(), options)]
			stages += [Stage('rg', text(), (), True, text()) for _ in range(random.randrange(3))]
			recipe = Address('' if first == 'es' and random.random() < .5 else 'C:\\src', tuple(stages))
			self.assertEqual(recipe, parse(write(recipe)), write(recipe))
