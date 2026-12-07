from fman.impl.search_query import CONTENTS, NAMES, case_variants, names_pattern, parse, set_token
from unittest import TestCase

import re


class ParseTest(TestCase):
	def test_tokens_set_options_and_the_rest_is_the_pattern(self):
		query = parse('test ext:cpp;.h  depth:3 main', NAMES)
		self.assertEqual('test main', query.text)
		self.assertEqual({'ext': ('cpp', 'h'), 'depth': 3}, query.options)
		self.assertEqual(['ext', 'depth'], [token.key for token in query.tokens])
		self.assertEqual('ext:cpp;.h', 'test ext:cpp;.h  depth:3 main'[query.tokens[0].start:query.tokens[0].end])

	def test_quotes_keep_spaces_and_colons_literal(self):
		query = parse('"TODO:  fix" name:"my file*" max:5', CONTENTS)
		self.assertEqual('TODO:  fix', query.text)
		self.assertEqual({'name': ('glob', 'my file*'), 'max': 5}, query.options)
		# A key of the other mode, or an unknown one, is text: Contents may search for "http://".
		self.assertEqual('type:d http://x', parse('type:d http://x', CONTENTS).text)

	def test_an_unreadable_token_is_reported_and_ignored(self):
		query = parse('a size:10q type:zz depth:0 mod:<7y case:any hidden:yes', NAMES)
		self.assertEqual({}, query.options)
		self.assertEqual(['size', 'type', 'depth', 'mod', 'case', 'hidden'], [token.key for token in query.errors])
		self.assertIn('10k', query.errors[0].error)

	def test_values(self):
		options = parse('size:>10k mod:2026-12-01.. not:build;a\\;b ext:tar.gz path:on links:off max:7', NAMES).options
		self.assertEqual((10000, None), options['size'])
		self.assertEqual(('dates', '2026-12-01', None), options['modified'])
		self.assertEqual(('build', 'a;b'), options['exclude'])
		self.assertEqual(('tar.gz',), options['ext'])
		self.assertEqual((True, False, 7), (options['full_path'], options['links'], options['max']))
		self.assertEqual(('within', '7d'), parse('mod:<7d', NAMES).options['modified'])
		self.assertEqual((1000000, 5000000), parse('size:1m..5m', NAMES).options['size'])
		self.assertEqual(('regex', r'test_\d+'), parse(r'name:/test_\d+/', CONTENTS).options['name'])
		self.assertTrue(parse('name:/(/', CONTENTS).errors)
		self.assertTrue(parse('size:5m..1m', NAMES).errors)

	def test_set_token_replaces_appends_and_removes(self):
		self.assertEqual('main ext:cpp', set_token('main', 'ext', 'cpp'))
		self.assertEqual('main ext:h depth:2', set_token('main ext:cpp depth:2', 'ext', 'h'))
		self.assertEqual('main depth:2', set_token('main ext:cpp depth:2 ext:c', 'ext', None))
		self.assertEqual('"a  b" name:"my file"', set_token('"a  b"', 'name', 'my file'))
		self.assertEqual('', set_token('ext:cpp', 'ext', None))


class NamesPatternTest(TestCase):
	def test_glob_reads_the_filter_bar_syntax_with_literal_bang(self):
		pattern, mode, sensitive, check = names_pattern('!a*b?$', 'glob', 'sensitive')
		self.assertEqual(('regex', True, None), (mode, sensitive, check))
		self.assertEqual(r'\x{21}a.*b.$', pattern)
		pattern, mode, sensitive, check = names_pattern('^[a-c!]x', 'glob', 'sensitive')
		self.assertEqual(r'^[a-c\x{21}]x', pattern)

	def test_ignoring_case_widens_literals_and_keeps_the_filter_bar_as_judge(self):
		pattern, mode, sensitive, check = names_pattern('i[x]', 'glob', 'smart')
		self.assertEqual(r'[Ii\x{130}\x{131}].', pattern)
		self.assertTrue(sensitive)
		self.assertEqual([True, True, True, False], [check.matches(name) for name in ('Ix', '\u0131X', '\u0130x', 'iy')])

	def test_smart_case_is_sensitive_with_an_upper_case_letter(self):
		self.assertIsNone(names_pattern('Main', 'glob', 'smart')[3])
		self.assertIsNotNone(names_pattern('main', 'glob', 'insensitive')[3])
		self.assertEqual(('a.b', 'literal', False, None), names_pattern('a.b', 'literal', 'smart'))

	def test_an_overlong_glob_is_refused(self):
		with self.assertRaises(ValueError):
			names_pattern('a' * 256, 'glob', 'smart')

	def test_case_variants_are_exactly_what_re_matches(self):
		for char in 'ikså\u03c3\u01c6\u00df9-':
			with self.subTest(char=char):
				expected = [code for code in range(0x20000) if re.fullmatch(re.escape(char), chr(code), re.I)]
				self.assertEqual(expected, case_variants(ord(char)))
