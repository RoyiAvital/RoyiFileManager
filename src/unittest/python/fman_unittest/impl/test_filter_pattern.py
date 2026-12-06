from fman.impl.filter_pattern import compile_filter, MAX_FILTER_LENGTH
from itertools import product
from random import Random
from time import perf_counter
from unittest import TestCase

import re
import warnings

# (query, names it accepts, names it rejects); the reference and the native matcher both pass them.
GLOB_CASES = [
	('r?p', ['rep', 'RAP'], ['rp', 'reep']),
	('[abc]', ['b', 'Cat'], ['xyz']),
	('[a-z]', ['R'], ['123']),
	('[!x]', ['y'], ['xxx']),
	('[]a]', [']', 'a'], ['b']),
	('[*]', ['*'], ['abc']),
	('[a*]', ['a', '*'], ['b']),
	('[[]', ['['], ['b']),
	('[draft', ['[draft]'], ['draft']),
	('^rep', ['Report.pdf'], ['Annual Report.pdf']),
	('.py$', ['foo.py'], ['foo.pyc']),
	('^a*z$', ['abz', 'az'], ['xabz', 'abzy']),
	('^rep*$', ['report', 'rep'], ['Annualrep']),
	('^*rep$', ['Annualrep', 'rep'], ['report']),
	('^**rep**$', ['Annualreport', 'rep'], ['abc']),
	('^*$', ['', 'anything'], []),
	('!*', [], ['', 'anything']),
	('!^*$', [], ['anything']),
	('^', ['^x'], ['x']),
	('$', ['$RECYCLE.BIN'], ['name']),
	('^$', ['a^$b'], ['ab']),
	('$RE', ['$RECYCLE.BIN'], ['RECYCLE.BIN']),
	('a^b', ['a^b'], ['ab']),
	('!tmp', ['report'], ['backup.tmp']),
	('!^tmp', ['a.tmp'], ['tmpfile']),
	('!', ['!important'], ['important']),
	('!^$', ['!^$'], ['anything']),
	('a!b', ['a!b'], ['ab']),
	(r'share\$', ['share$', 'share$x'], ['share']),
	(r'\^x', ['^x'], ['x']),
	(r'\!x', ['!x'], ['x']),
	(r'\*', ['*'], ['anything']),
	(r'\?', ['?'], ['anything']),
	(r'\[a]', ['[a]'], ['a']),
	('[$]', ['$'], ['a']),
	('abc\\', ['abc'], ['abd']),
	(r'\\', ['\\'], ['abc']),
	(r'[\]]', [']'], ['a']),
	(r'[a\-c]', ['a', '-', 'c'], ['b']),
	('[z-a]', ['[z-a]'], ['z', 'a']),
	('rep 2024', ['rep 2024'], ['2024 rep']),
]

class SelectionPatternTest(TestCase):
	def test_seed_anchors_and_escapes_extension(self):
		from fman.impl.filter_pattern import selection_pattern
		for name, pattern in (('file.TXT', '*.TXT$'), ('archive.tar.gz', '*.gz$'),
			('README', '*'), ('.gitignore', '*'), ('name.[x]', r'*.\[x\]$')):
			self.assertEqual(pattern, selection_pattern(name))
		self.assertEqual('*', selection_pattern('folder.txt', True))
		self.assertFalse(compile_filter(selection_pattern('file.txt')).matches('file.txt.bak'))
		self.assertTrue(compile_filter(selection_pattern('name.[x]')).matches('other.[x]'))

	def test_preview_fixed_baseline_visible_display_names_empty_and_cancellation(self):
		from fman.impl.filter_pattern import selection_preview
		from fman.listing import Listing
		listing = Listing.create('file://C:/root', ('a', 'b', 'c'), labels=('one.txt', 'two.py', 'hidden.txt'))
		baseline = frozenset({1})
		self.assertEqual((frozenset({0}), frozenset({0, 1})), selection_preview(listing, (0, 1), baseline, '*.txt$', True, lambda: None))
		self.assertEqual((frozenset({1}), frozenset()), selection_preview(listing, (0, 1), baseline, '*.py$', False, lambda: None))
		for selecting in (False, True):
			self.assertEqual((frozenset(), baseline), selection_preview(listing, (0, 1), baseline, '', selecting, lambda: None))
		def cancel():
			raise InterruptedError()
		with self.assertRaises(InterruptedError):
			selection_preview(listing, (0, 1), baseline, '*', True, cancel)


class FilterPatternTest(TestCase):
	def test_legacy_matching(self):
		names = ['', 'Annual Report.pdf', 'rep 2024', 'a.b', 'a+b', '(x)', 'ABC']
		names.extend(''.join(chars) for size in range(4) for chars in product('ab ', repeat=size))
		queries = ['', 'rep', 'rep*pdf', 'a*b*c', 'a.b', 'a+b', '(x)', 'rep 2024']
		queries.extend(''.join(chars) for size in range(4) for chars in product('ab* ', repeat=size))
		for query in queries:
			old = re.compile('.*'.join(map(re.escape, query.split('*'))), re.I)
			matcher = compile_filter(query)
			for name in names:
				self.assertEqual(bool(old.search(name)), matcher.matches(name), (query, name))

	def test_globs_anchors_negation_and_escapes(self):
		for query, accepted, rejected in GLOB_CASES:
			with self.subTest(query=query):
				matcher = compile_filter(query)
				for name in accepted:
					self.assertTrue(matcher.matches(name), name)
				for name in rejected:
					self.assertFalse(matcher.matches(name), name)

	def test_character_class_hyphen_positions(self):
		cases = [
			('[-]', '-', 'abc'),
			('[-ac]', '-ac', 'bd'),
			('[ac-]', 'ac-', 'bd'),
			('[a-c]', 'abcB', '-d'),
			('[-a-c]', '-abc', 'd'),
			('[a-c-]', 'abc-', 'd'),
			(r'[a\-c]', 'a-c', 'bd'),
			('[--]', '-', 'abc'),
			('[a--c]', 'a-c', 'bd'),
			('[!-ac]', 'bd', '-ac'),
			('[!ac-]', 'bd', 'ac-'),
			('[!a-c-]', 'de', 'abc-'),
			(r'[!a\-c]', 'bd', 'a-c'),
		]
		for query, accepted, rejected in cases:
			with self.subTest(query=query), warnings.catch_warnings():
				warnings.simplefilter('error', FutureWarning)
				matcher = compile_filter(query)
				for name in accepted:
					self.assertTrue(matcher.matches(name), name)
				for name in rejected:
					self.assertFalse(matcher.matches(name), name)
				self.assertFalse(matcher.matches(''))

	def test_every_prefix_and_random_input_is_safe(self):
		random = Random(123)
		queries = [r'!^a*[!x-z]\?$']
		queries.extend(''.join(random.choices('ab!?[]^$*\\-&', k=30)) for count in range(200))
		for query in queries:
			for length in range(len(query) + 1):
				with warnings.catch_warnings():
					warnings.simplefilter('error', FutureWarning)
					matcher = compile_filter(query[:length])
				self.assertIsInstance(matcher.matches('a' * 255), bool)
		self.assertTrue(compile_filter('a' * (MAX_FILTER_LENGTH + 10)).matches('a' * MAX_FILTER_LENGTH))

	def test_adversarial_matching_results(self):
		queries = ['?*?*?*?*?*?*?*?Z', 'a*a*a*a*a*a*a*a*Z', '*' * 100]
		for query in queries:
			matcher = compile_filter(query)
			for length in (0, 1, 32, 255):
				self.assertEqual(query == '*' * 100, matcher.matches('a' * length))


CATALOG_QUERIES = ('report', '^common', '.txt$', '!tmp', '?*?*?*?*?*?*?*?Z', 'a*a*a*a*a*a*a*a*Z', r'\[draft\]', 'strasse')
# Characters whose case or syntax matters: re's case groups (i, s, sigma, k, micro),
# astral letters, a lone surrogate, line breaks and the Filter Bar's own syntax.
CANDIDATES = 'aAbBiI\u0130\u0131sS\u017f\u03a3\u03c3\u03c2kK\u212a\u00b5\u03bc\u00dfzZ0-_.[]!^$*?\\ \r\n\x85\u2028' \
	'\U00010400\U00010428\ud800'


def _listing(labels):
	from fman.listing import Listing
	return Listing.create('file://C:/root', tuple('n%d' % index for index in range(len(labels))), labels=tuple(labels))


def _built(listing, column):
	"""Whether `listing` built a whole column (Listing.__getattr__ fills its slot)."""
	try:
		object.__getattribute__(listing, column)
	except AttributeError:
		return False
	return True


class NativeFilterTest(TestCase):
	"""The native Filter Bar (Done/FilterFiles002.md) equals the reference matcher."""

	def assert_parity(self, listing, queries):
		from array import array
		order = array('I', range(len(listing)))
		names = [listing.display_name_at(entry) for entry in order]
		for query in queries:
			matcher = compile_filter(query)
			expected = [entry for entry in order if matcher.matches(names[entry])]
			self.assertEqual(expected, list(listing._matching(order, matcher.program)), ascii(query))

	def test_queries_and_a_seeded_corpus_with_and_without_labels(self):
		from fman.listing import Listing
		random = Random(2026)
		labels = [''.join(random.choices(CANDIDATES, k=random.randint(1, 12))) for _ in range(400)]
		labels += [name for _, accepted, rejected in GLOB_CASES for name in accepted + rejected if name]
		queries = list(CATALOG_QUERIES) + [query for query, _, _ in GLOB_CASES]
		queries += [''.join(random.choices('aiI\u0130s\u03a3\u03c2k?*[]!-^$\\zZ0 ', k=random.randint(0, 10)))
			for _ in range(300)]
		self.assert_parity(_listing(labels), queries)
		names = tuple(label.replace('\\', '_') + '#%d' % index for index, label in enumerate(labels))
		self.assert_parity(Listing.create('file://C:/root', names), queries)

	def test_every_class_up_to_five_characters(self):
		listing = _listing(['a', 'A', 'z', 'Z', '-', ']', '\\', '!', '[', '^', '_', '`', '0', '\U00010400',
			'\U00010428', '\u212a'])
		alphabet = ('a', 'Z', '-', ']', '\\', '!', '\U00010400')
		queries = ['[' + ''.join(body) + ']' for size in range(1, 6) for body in product(alphabet, repeat=size)]
		with warnings.catch_warnings():
			warnings.simplefilter('error', FutureWarning)
			self.assert_parity(listing, queries)

	def test_each_kind_of_atom_on_every_code_point(self):
		# NUL cannot be a label; the Rust tests cover it.
		from array import array
		codes = range(1, 0x110000)
		listing = _listing([chr(code) for code in codes])
		text = ''.join(map(chr, codes))
		order = array('I', range(len(codes)))
		for query in ('a', 'I', '\u0130', '\u0131', 's', '\u017f', '\u03a3', '\u03c2', '\u212a', '\u00b5', '\u00df',
			'\U00010428', '-', '?', '[a-z]', '[!s]', '[!a-z]', '[0-9]', '[\U00010400-\U0001044f]', '[A-\U0010ffff]'):
			matcher = compile_filter(query)
			(pattern,), negate = matcher._reference
			self.assertEqual(pattern.findall(text), [chr(codes[entry]) for entry in listing._matching(order, matcher.program)],
				ascii(query))

	def test_a_range_reaching_past_the_bmp_also_matches_by_upper_case(self):
		# As re's RANGE_UNI_IGNORE: \u0149 upper-cases to \u02bc and N, so [\u02b0-\U00010000] holds it.
		# Every boundary where an upper case does not lower back, on every cased BMP code point.
		from array import array
		from fman.impl.filter_pattern import selection_preview
		codes = sorted({code for code in range(1, 0xD800) if chr(code).upper() != chr(code) or chr(code).lower() != chr(code)}
			| {code for code in range(0xE000, 0x10000) if chr(code).upper() != chr(code) or chr(code).lower() != chr(code)}
			| {0x10000, 0x10400, 0x10428})
		listing = _listing([chr(code) for code in codes])
		text = ''.join(map(chr, codes))
		order = array('I', range(len(codes)))
		uppers = {ord(chr(code).upper()[0]) for code in codes if chr(code).upper()[0].lower() != chr(code)}
		self.assertIn(0x2BC, uppers)
		for upper in sorted(uppers):
			for first in (upper, upper + 1):
				for query in ('[\\%s-\U00010000]', '[!\\%s-\U00010000]', '[\\%s-\uffff]'):
					matcher = compile_filter(query % chr(first))
					(pattern,), negate = matcher._reference
					self.assertEqual(pattern.findall(text),
						[chr(codes[entry]) for entry in listing._matching(order, matcher.program)], ascii(query % chr(first)))
		# The preview marks exactly the matching rows.
		four = _listing(['\u0149', 'c', '\u02bc', '\U00010000'])
		rows = array('I', range(4))
		self.assertEqual((frozenset({0, 2, 3}), frozenset({0, 2, 3})),
			selection_preview(four, rows, frozenset(), '[\u02b0-\U00010000]', True, lambda: None))
		self.assertEqual((frozenset({1}), frozenset({1})),
			selection_preview(four, rows, frozenset(), '[!\u02b0-\U00010000]', True, lambda: None))

	def test_pinned_syntax(self):
		from array import array
		labels = ['s', '\u017f', '\n', 'axb', 'ab', '!^*[z-a]$', 'abc', 'abd', '!x', 'x', '[z-a]\\', '[z-a]', '\r', '\x85',
			'\u2028', 'anything']
		listing = _listing(labels)
		order = array('I', range(len(labels)))
		def shown(query):
			return [labels[entry] for entry in listing._matching(order, compile_filter(query).program)]
		self.assertEqual([label for label in labels if label not in ('s', '\u017f')], shown('[!s]'))
		self.assertEqual(['axb', '!x', 'x'], shown('^*x*$'))
		self.assertEqual(['!^*[z-a]$'], shown('!^*[z-a]$'))
		self.assertEqual(['abc'], shown('abc\\'))
		self.assertEqual(['!^*[z-a]$', '!x'], shown('!\\'))
		self.assertEqual(['[z-a]\\'], shown('[z-a]\\'))
		for query in ('\\', '*', '^*$'):
			self.assertEqual(labels, shown(query), query)
		self.assertEqual([], shown('!*'))
		self.assertEqual([label for label in labels if label != '\n'], shown('?'))
		self.assert_parity(listing, ('[!s]', '^*x*$', '!^*[z-a]$', 'abc\\', '\\', '!\\', '[z-a]\\', '*', '!*', '^*$', '?'))

	def test_the_cursor_rule_follows_str_lower(self):
		from array import array
		labels = ['Report', 'report2', '\u0130stanbul', '\u039f\u0394\u039f\u03a3', "\u0391\u03a3'\u0392", '\U00010000x', 'ab']
		listing = _listing(labels)
		order = array('I', range(len(labels)))
		for prefix in ('rep', 'REP', 'report2', 'i', 'i\u0307', 'is', 'i\u0307s', '\u03bf\u03b4\u03bf\u03c2',
			'\u03bf\u03b4\u03bf\u03c3', "\u03b1\u03c3'", '\ud800', '\U00010000', 'abc', 'zzz'):
			expected = next((row for row, entry in enumerate(order) if labels[entry].lower().startswith(prefix)), None)
			self.assertEqual(expected, listing._first_with_prefix(order, prefix), ascii(prefix))
		self.assertEqual(0, listing._first_with_prefix(order, 'rep'))
		self.assertIsNone(listing._first_with_prefix(order, 'zzz'))

	def test_the_cursor_row_is_found_after_every_filter(self):
		from core import Name
		from fman.impl.model.listing import project
		listing = _listing(['report1', 'report2', 'other'])
		def plugin(listing, index):
			return listing.display_name_at(index) != 'report1'
		check = lambda: None
		# Name order: other, report1, report2; the plug-in filter removes report1.
		self.assertEqual(1, project(listing, None, Name(), 0, True, (plugin,), check, 'rep').preferred)
		self.assertEqual(2, project(listing, None, Name(), 0, True, (plugin,), check, 'oth').preferred)
		self.assertIsNone(project(listing, None, Name(), 0, True, (plugin,), check, 'zzz').preferred)

	def test_orders_of_any_width_and_no_whole_column(self):
		from array import array
		from fman.impl.filter_pattern import selection_preview
		listing = _listing(['beta', 'alpha', 'gamma'])
		program = compile_filter('l').program
		for order in (array('H', [2, 0, 1]), (2, 0, 1), [2, 0, 1], array('I', [2, 0, 1]), bytes([2, 0, 1]),
			bytearray([2, 0, 1])):
			self.assertEqual([1], list(listing._matching(order, program)))
			self.assertEqual([2], list(listing._matching(order, program, positions=True)))
			self.assertEqual(1, listing._first_with_prefix(order, 'b'))
			self.assertEqual([2, 0, 1], list(listing._without_attributes(order, 2)))
		self.assertEqual((frozenset({0, 1, 2}), frozenset({0, 1, 2})),
			selection_preview(listing, array('I', [2, 0, 1]), frozenset(), 'a$', True, lambda: None))
		for column in ('names', 'display_names', 'labels'):
			self.assertFalse(_built(listing, column), column)

	def test_a_slow_query_checks_for_cancellation_and_malformed_specs_raise(self):
		from array import array
		from fman.impl.native import _items
		listing = _listing(['a' * 190 + '%06d' % index for index in range(20000)])
		order = array('I', range(len(listing)))
		calls = []
		def check():
			calls.append(None)
			raise InterruptedError()
		# Every name holds about 100 candidate positions of 101 atoms: tens of milliseconds.
		with self.assertRaises(InterruptedError):
			listing._matching(order, compile_filter('a' * 100 + 'b').program, check)
		self.assertEqual(1, len(calls))
		# Nine names of 16,000 letters, about 240 atom tests at each position (0.2 s in full):
		# the call stops inside a name, about 10 ms after it starts.
		long = _listing(['\u03b1' * 16000] * 9)
		started = perf_counter()
		with self.assertRaises(InterruptedError):
			long._matching(array('I', range(9)), compile_filter('\u03b1' * 240 + '\u03b2').program, check)
		self.assertLess(perf_counter() - started, .05)
		for program in ((False, False, False, ((),)), (False, False, False, ((0x110000,),)),
			(False, False, False, (((False, ((3, 2),)),),)), (False, False), 'text',
			(False, False, False, (tuple((False, ((0, 0x10FFFF),) * 1000) for _ in range(5)),))):
			with self.subTest(program=program), self.assertRaises((ValueError, TypeError)):
				listing._matching(order, program)
		with self.assertRaises(ValueError):
			_items.filter(listing._table, order, (_items.ATTRIBUTES, 'pattern', (False, False, False, ())))
		with self.assertRaises(ValueError):
			_items.first(listing._table, order, (_items.DISPLAY_NAMES, 'pattern', (False, False, False, ())))
		with self.assertRaises(TypeError):
			listing._matching(order, (False, False, False, ()), 'not callable')