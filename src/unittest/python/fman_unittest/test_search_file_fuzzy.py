from pathlib import Path
from stat import FILE_ATTRIBUTE_HIDDEN
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import ANY, Mock, patch

from search_file_fuzzy import SearchFilesInCurrentFolder, SearchFilesRecursively, \
	_get_settings
from search_file_fuzzy.indexer import IndexResult, _is_directory_link, build_index
from search_file_fuzzy.matcher import Matcher, SearchEntry, normalize, _score, \
	_mapped_normalize
from search_file_fuzzy.query import Term, parse
from fman.url import as_url

import os
import shutil
import subprocess
import sys


class NormalizeTest(TestCase):
	def test_normalizes_camel_case_and_separators(self):
		self.assertEqual(
			'security health host exe', normalize('SecurityHealthHost.exe')
		)

	def test_preserves_french_and_spanish_letters(self):
		self.assertEqual(
			'résumé annuel año pdf', normalize('Résumé_Annuel-Año.pdf')
		)

	def test_splits_unicode_camel_case(self):
		self.assertEqual(
			'résumé annuel año fiscal', normalize('RésuméAnnuel_AñoFiscal')
		)


class QueryTest(TestCase):
	def test_adjacent_or_terms_are_anded_with_other_sets(self):
		self.assertEqual((
			(Term('fuzzy', 'foo', False),),
			(Term('fuzzy', 'bar', False), Term('fuzzy', 'baz', False)),
		), parse('foo bar | baz'))

	def test_operators(self):
		for query, kind, text, negate in (
			("'report", 'exact', 'report', False),
			('^src', 'prefix', 'src', False),
			('.py$', 'suffix', '.py', False),
			('^file$', 'equal', 'file', False),
			('!tmp', 'exact', 'tmp', True),
			('!^src', 'prefix', 'src', True),
			('!.py$', 'suffix', '.py', True),
			("!'tmp", 'fuzzy', 'tmp', True),
			("'word'", 'boundary', 'word', False),
			("!'word'", 'boundary', 'word', True),
			('$', 'fuzzy', '$', False),
			("''", 'exact', "'", False),
			("'foo$", 'exact', 'foo', False),
		):
			with self.subTest(query=query):
				self.assertEqual(((Term(kind, text, negate),),), parse(query))

	def test_only_spaces_are_escaped(self):
		self.assertEqual(((Term('exact', 'two words', False),),),
			parse("'two\\ words"))
		self.assertEqual(((Term('fuzzy', r'\^src', False),),),
			parse(r'\^src'))
		self.assertEqual(((Term('fuzzy', 'end ', False),),),
			parse('end\\ '))
		self.assertEqual(((Term('fuzzy', 'two words', False),),),
			parse('two\twords'))

	def test_empty_terms_are_ignored(self):
		for query in ('', ' ', "'", '^', '!', '^$', '!^$', "!'"):
			with self.subTest(query=query):
				self.assertEqual((), parse(query))

	def test_partial_bars_follow_fzf(self):
		self.assertEqual(((Term('fuzzy', '|', False),),), parse('|'))
		self.assertEqual(((Term('fuzzy', 'foo', False),),), parse('foo |'))
		self.assertEqual((
			(Term('fuzzy', 'foo', False), Term('fuzzy', '|', False)),
			(Term('fuzzy', 'bar', False),),
		), parse('foo | | bar'))


class MatcherTest(TestCase):
	def setUp(self):
		self.entries = [
			SearchEntry('file:///root/docs/report.txt', 'report.txt', 'docs/report.txt'),
			SearchEntry(
				'file:///root/SecurityHealthHost.exe',
				'SecurityHealthHost.exe', 'SecurityHealthHost.exe'
			),
			SearchEntry('file:///root/helper.py', 'helper.py', 'helper.py'),
		]

	def test_preparation_normalizes_identical_raw_paths_once(self):
		entries = self.entries + [
			SearchEntry('unicode', 're\u0301sume\u0301.txt', 're\u0301sume\u0301.txt'),
			SearchEntry('case', 'FILE.txt', 'file.txt'),
		]
		expected = [(normalize(entry.name), normalize(entry.relative_path))
			for entry in entries]
		arguments = [text for entry in entries for text in
			([entry.name] if entry.name == entry.relative_path else
			 [entry.name, entry.relative_path])]
		for mode in ('fuzzy', 'regular'):
			with self.subTest(mode=mode), \
				patch('search_file_fuzzy.matcher.normalize', wraps=normalize) as normalizer:
				matcher = Matcher(entries, mode=mode)
				self.assertEqual(arguments, [call.args[0] for call in normalizer.call_args_list])
				self.assertEqual(expected, matcher._normalized)

	def test_preparation_still_checks_cancellation_with_shared_names(self):
		entry = self.entries[1]
		check = Mock(side_effect=[None, RuntimeError('canceled')])
		with patch('search_file_fuzzy.matcher.normalize', wraps=normalize) as normalizer:
			with self.assertRaisesRegex(RuntimeError, 'canceled'):
				Matcher([entry] * 300, check_canceled=check)
			self.assertEqual(256, normalizer.call_count)
		self.assertEqual(2, check.call_count)

	def test_regular_search_is_normalized_substring_search(self):
		matcher = Matcher(self.entries, mode='regular')
		self.assertEqual(
			[self.entries[1]], matcher('security health')
		)

	def test_fuzzy_search_matches_subsequences(self):
		matcher = Matcher(self.entries, mode='fuzzy')
		self.assertEqual(self.entries[1], matcher('scrty hlth')[0])

	def test_fuzzy_search_matches_unicode_filename(self):
		entry = SearchEntry(
			'file:///root/Résumé_Annuel.pdf', 'Résumé_Annuel.pdf',
			'Résumé_Annuel.pdf'
		)
		self.assertEqual(entry, Matcher([entry])('résmé anel')[0])

	def test_filename_match_ranks_before_path_match(self):
		path_match = SearchEntry(
			'file:///root/report/archive.txt', 'archive.txt',
			'report/archive.txt'
		)
		matcher = Matcher([path_match, self.entries[0]], mode='fuzzy')
		self.assertEqual(self.entries[0], matcher('report')[0])

	def test_result_count_is_bounded(self):
		for mode in ('fuzzy', 'regular'):
			with self.subTest(mode=mode):
				matcher = Matcher(self.entries, mode=mode, max_results=2)
				self.assertEqual(2, len(matcher('e')))

	def test_rejects_unknown_mode(self):
		with self.assertRaises(ValueError):
			Matcher(self.entries, mode='typo')


class ExtendedMatcherTest(TestCase):
	paths = (
		'src/core.py', 'src/core.rb', 'docs/core.py', 'src/helper.pyc',
		'docs/annual report.pdf', 'tmp/report.pdf', 'word_word.txt',
		'sword.txt', 'word.txt', 'abbreviation.txt', 'a!b.txt',
		"Don't panic.txt", '$RECYCLE.BIN', 'two  words.txt',
	)

	def matcher(self, paths=None, **kwargs):
		paths = self.paths if paths is None else paths
		return Matcher([
			SearchEntry('file:///root/' + path, path.rsplit('/', 1)[-1], path)
			for path in paths
		], **kwargs)

	def test_syntax_match_sets(self):
		for query, expected in (
			("'report", {'docs/annual report.pdf', 'tmp/report.pdf'}),
			('^src .py$ | .rb$', {'src/core.py', 'src/core.rb'}),
			('^core', set()),
			('!tmp .pdf$', {'docs/annual report.pdf'}),
			('!^src .py$', {'docs/core.py'}),
			('!.py$ ^src', {'src/core.rb', 'src/helper.pyc'}),
			('^src\\core.py$', {'src/core.py'}),
			("'annual\\ report", {'docs/annual report.pdf'}),
			("'word'", {'word_word.txt', 'word.txt'}),
			("!'word' .txt$", {'sword.txt', 'abbreviation.txt', 'a!b.txt',
				"Don't panic.txt", 'two  words.txt'}),
			("!'abt .txt$", {'word_word.txt', 'sword.txt', 'word.txt',
				"Don't panic.txt", 'two  words.txt'}),
			("'a!b", {'a!b.txt'}),
			("'Don't", {"Don't panic.txt"}),
			('$RECYCLE', {'$RECYCLE.BIN'}),
		):
			with self.subTest(query=query):
				self.assertEqual(expected, {entry.relative_path for entry in self.matcher()(query)})

	def test_prefix_suffix_whitespace_and_escaped_spaces(self):
		matcher = self.matcher(['  file  ', 'file', 'file name', 'filename'])
		for query, count in [('^file$', 2), ('^\\ \\ file', 1),
			('file\\ \\ $', 1), ('file\\ name', 1)]:
			with self.subTest(query=query):
				self.assertEqual(count, len(matcher(query)))

	def test_every_query_prefix_is_safe(self):
		matcher = self.matcher()
		for query in ("^src .py$ | .rb$ !'tmp", "'annual\\ report", "!'word'", r'\^$'):
			for end in range(len(query) + 1):
				with self.subTest(query=query[:end]):
					matcher.matches(query[:end])

	def test_marker_only_queries_and_literal_dollar(self):
		matcher = self.matcher()
		for query in ("'", '^', '!', '^$', '!^$', "!'"):
			self.assertEqual(list(self.paths), [entry.relative_path for entry in matcher(query)])
		self.assertEqual(['$RECYCLE.BIN'], [entry.name for entry in matcher('$')])

	def test_ordinary_ranking_is_unchanged(self):
		matcher = self.matcher()
		for query in ('report pdf', 'src core', 'wrd txt', 'py', '', 'core.py'):
			normalized = normalize(query)
			scored = [(max(_score(normalized, normalize(entry.name), True),
				_score(normalized, normalize(entry.relative_path), False)), -index, entry)
				for index, entry in enumerate(matcher._entries)]
			expected = [entry for score, _, entry in sorted(scored, reverse=True)
				if score != float('-inf')] if normalized else matcher._entries
			self.assertEqual(expected, matcher(query))

	def test_ranked_candidates_stream_with_exact_order_and_highlights(self):
		from heapq import nlargest
		from search_file_fuzzy.matcher import _prepare, _select
		paths = ['report.txt', 'docs/report.txt', 'rpt.txt',
			're\u0301port.txt', 'tmp/report.txt', 'unmatched.bin'] * 50
		entries = [SearchEntry(str(index), path.rsplit('/', 1)[-1], path)
			for index, path in enumerate(paths)]
		for limit in (1, 7, 400):
			matcher = Matcher(entries, max_results=limit)
			for query in ('rpt', 'rpt !tmp', 'rpt | unmatched .txt$'):
				with self.subTest(limit=limit, query=query):
					groups = _prepare(parse(query)) if '!' in query or '|' in query else None
					scored = []
					for index, entry in enumerate(entries):
						name, path = matcher._normalized[index]
						if groups is None:
							score = max(_score(query, name, True), _score(query, path, False))
							if score == float('-inf'):
								continue
						else:
							selected = _select(groups, matcher._literal_paths[index])
							if selected is None:
								continue
							score = sum(max(_score(text, name, True), _score(text, path, False))
								for term, text in selected if term.kind == 'fuzzy' and text)
						scored.append((score, -index, entry))
					expected = [(entry, matcher._highlights(entry, query, groups))
						for _, _, entry in sorted(scored, reverse=True)[:limit]]
					def consume(count, candidates):
						self.assertIs(candidates, iter(candidates))
						return nlargest(count, candidates)
					with patch('search_file_fuzzy.matcher.heapq.nlargest', side_effect=consume) as heap:
						self.assertEqual(expected, matcher.matches(query))
						heap.assert_called_once()

	def test_streaming_cancellation_and_unranked_early_limit(self):
		matcher = self.matcher(['report.txt'] * 600, max_results=2)
		for query in ('rpt', 'rpt !tmp'):
			with self.subTest(query=query):
				check = Mock(side_effect=[None, None, RuntimeError('canceled')])
				with self.assertRaisesRegex(RuntimeError, 'canceled'):
					matcher(query, check_canceled=check)
				self.assertEqual(3, check.call_count)
		check = Mock(side_effect=[None, None, AssertionError('past early limit')])
		self.assertEqual(matcher._entries[:2], matcher("'report", check_canceled=check))
		self.assertEqual(2, check.call_count)

	def test_filter_order_and_limit(self):
		matcher = self.matcher(max_results=2)
		self.assertEqual(matcher._entries[:2], matcher("'src"))
		self.assertEqual(matcher._entries[:2], matcher('!missing'))
		self.assertEqual(2, len(matcher('c | r')))

	def test_matching_and_highlighting_share_one_query_preparation(self):
		from search_file_fuzzy.matcher import _prepare
		matcher = self.matcher()
		for query in ('^src .py$ | .rb$', '!', "'annual\\ report"):
			with self.subTest(query=query):
				expected = matcher(query)
				with patch('search_file_fuzzy.matcher.parse', wraps=parse) as parser, \
					patch('search_file_fuzzy.matcher._prepare', wraps=_prepare) as prepare:
					matches = matcher.matches(query)
					parser.assert_called_once_with(query)
					prepare.assert_called_once()
				self.assertEqual(expected, [entry for entry, highlights in matches])

	def test_ordinary_and_regular_queries_do_not_parse_extended_syntax(self):
		for mode, query in (('fuzzy', 'report pdf'), ('regular', '!^src')):
			with self.subTest(mode=mode):
				matcher = self.matcher(mode=mode)
				expected = matcher(query)
				with patch('search_file_fuzzy.matcher.parse', side_effect=AssertionError('Unexpected parser')):
					self.assertEqual(expected, [entry for entry, highlights in matcher.matches(query)])

	def test_documented_use_cases(self):
		matcher = self.matcher([
			'docs/annual report.pdf', 'tmp/report.pdf', 'docs/annual-report.pdf',
			'src/core.py', 'src/tools/build.rb', 'src/tests/test_core.py',
			'docs/core.py', 'src/core.pyc', 'report_notes.txt', 'annualreport.txt',
			'backup.txt', '!important.txt', 'README.md', 'docs/README.md', 'notes.txt',
		])
		for query, expected in (
			('rpt pdf', {'docs/annual report.pdf', 'tmp/report.pdf', 'docs/annual-report.pdf'}),
			("'report .pdf$ !tmp", {'docs/annual report.pdf', 'docs/annual-report.pdf'}),
			('^src .py$ | .rb$ !test', {'src/core.py', 'src/tools/build.rb'}),
			("'annual\\ report .pdf$", {'docs/annual report.pdf'}),
			('^src\\core.py$', {'src/core.py'}),
			("'report' .txt$", {'report_notes.txt'}),
			(".txt$ !'bkp", {'report_notes.txt', 'annualreport.txt', '!important.txt', 'notes.txt'}),
			("'!important", {'!important.txt'}),
			('^README.md$', {'README.md'}),
		):
			with self.subTest(query=query):
				self.assertEqual(expected, {entry.relative_path for entry, highlights in matcher.matches(query)})

	def test_highlights_use_first_positive_or_term_and_not_negations(self):
		matcher = self.matcher(['foo bar'])
		for query, positions in [("'foo | 'bar", [0, 1, 2]),
			("!missing | 'bar", [4, 5, 6]), ('!missing', []),
			("'foo 'bar", [0, 1, 2, 4, 5, 6])]:
			with self.subTest(query=query):
				self.assertEqual(positions, matcher.matches(query)[0][1])

	def test_literal_and_fuzzy_highlights_map_to_utf16(self):
		for path, query, expected in (
			('docs/report.py', '.py$', [11, 12, 13]),
			('docs/report.py', 'rpt', [5, 7, 10]),
			('\U0001f600/report.txt', "'report", list(range(3, 9))),
			('\U0001f600/report.txt', "'\U0001f600", [0, 1]),
			('Stra\u00dfe.txt', "'strasse", list(range(6))),
			('re\u0301sume\u0301.txt', "'r\u00e9sum\u00e9", list(range(8))),
			('SecurityHealth.exe', 'scrty hlth', [0, 2, 4, 6, 7, 8, 11, 12, 13]),
		):
			with self.subTest(path=path, query=query):
				self.assertEqual(expected, self.matcher([path]).matches(query)[0][1])

	def test_mapped_normalization_matches_existing_normalizer(self):
		for text in ('SecurityHealth.exe', 'a___b', '\uff21\uff22.txt',
			'Stra\u00dfe.txt', 're\u0301sume\u0301.txt', '\u1100\u1161.txt',
			'\U0001f600/hello', '  a  ', '\ufb03.txt', ''):
			self.assertEqual(normalize(text), _mapped_normalize(text)[0])

	def test_regular_mode_keeps_its_old_operator_handling(self):
		matcher = self.matcher(mode='regular')
		self.assertEqual(matcher('src'), matcher('!^src'))
		self.assertTrue(all(not positions for _, positions in matcher.matches('src')))


@skipUnless(os.environ.get('FZF_REFERENCE_TESTS') == '1', 'Opt-in fzf reference check')
class FzfReferenceTest(TestCase):
	@classmethod
	def setUpClass(cls):
		cls.executable = shutil.which('fzf')
		if not cls.executable:
			raise RuntimeError('FZF_REFERENCE_TESTS=1 requires fzf on PATH')
		cls.environment = {key: value for key, value in os.environ.items()
			if not key.upper().startswith('FZF_')}
		cls.environment['FZF_DEFAULT_OPTS_FILE'] = os.devnull
		version = subprocess.run([cls.executable, '--version'],
			capture_output=True, check=True, timeout=10, env=cls.environment)
		print('\nfzf reference: ' + version.stdout.decode('utf-8').strip(), file=sys.stderr)

	def test_all_extended_syntax_against_installed_fzf(self):
		paths = ExtendedMatcherTest.paths + (
			'foo bar', 'foo baz', 'bar baz', 'foo|bar', 'foo | bar',
			'foo', 'foo.txt', 'a.b', 'a b', r'\^src', 'foo$',
			"'", '^', '!', '|', '$', '$$', '\\', ' file ', '  file  ',
			'file', 'file name', 'filename', 'file\t',
			'R\u00e9sum\u00e9.txt', '\U0001f600/file.py', 'foo_bar',
			'foobar', 'fooBar', 'foo1', 'foo-foo', 'foo.',
		)
		entries = [SearchEntry(str(index), path.rsplit('/', 1)[-1], path)
			for index, path in enumerate(paths)]
		matcher = Matcher(entries, max_results=len(entries))
		titles = [path.replace('/', '\\') for path in paths]
		payload = ('\0'.join(titles) + '\0').encode('utf-8')
		queries = {
			'', 'foo bar | baz', 'foo | bar baz', 'foo | | bar', '| foo',
			'foo |', '|', '$', '$$', '^$', '!^$', "''", "'''", '\\',
			r'\^src', '^src\\core.py$', "'annual\\ report", "'a!b",
			"'Don't", '$RECYCLE', 'file\\ name', '^\\ file',
			'file\\ $', '^file$', '^\\ \\ file', 'file\\ \\ $',
			'foo\tbar', "'R\u00c9SUM\u00c9", "'\U0001f600", "'foo$",
			'foo | !missing', '!missing | foo', 'foo !missing | bar',
		}
		for prefix in ('', '!', "'", "!'", '^', '!^'):
			for text in ('foo', 'bar', '.py', 'word', 'file'):
				for suffix in ('', '$', "'"):
					queries.add(prefix + text + suffix)
		for query in ("^src .py$ | .rb$ !'tmp", "'annual\\ report", "!'word'"):
			queries.update(query[:end] for end in range(len(query) + 1))
		for query in sorted(queries):
			with self.subTest(query=query):
				reference = subprocess.run([
					self.executable, '--extended', '--ignore-case', '--literal',
					'--no-sort', '--read0', '--print0', '--filter=' + query,
				], input=payload, capture_output=True, timeout=10, env=self.environment)
				self.assertIn(reference.returncode, (0, 1), reference.stderr.decode('utf-8'))
				expected = set(reference.stdout.decode('utf-8').rstrip('\0').split('\0')) \
					if reference.stdout else set()
				actual = {entry.relative_path.replace('/', '\\') for entry in matcher(query)}
				self.assertEqual(expected, actual)
		print('Compared %s queries against %s candidates.' % (len(queries), len(paths)),
			file=sys.stderr)


class BuildIndexTest(TestCase):
	def test_traverses_local_directories_breadth_first(self):
		with TemporaryDirectory() as root:
			root_path = Path(root)
			(root_path / 'a').mkdir()
			(root_path / 'a' / 'c').mkdir()
			(root_path / 'b').mkdir()
			(root_path / 'root.txt').touch()
			(root_path / 'a' / 'a.txt').touch()
			(root_path / 'a' / 'c' / 'deep.txt').touch()
			(root_path / 'b' / 'b.txt').touch()

			result = build_index(as_url(root), recursive=True)

		paths = [entry.relative_path for entry in result.entries]
		self.assertEqual('root.txt', paths[0])
		self.assertEqual(
			{'root.txt', 'a/a.txt', 'b/b.txt', 'a/c/deep.txt'}, set(paths)
		)
		self.assertLess(paths.index('a/a.txt'), paths.index('a/c/deep.txt'))
		self.assertLess(paths.index('b/b.txt'), paths.index('a/c/deep.txt'))
		self.assertFalse(result.truncated)

	def test_inaccessible_root_error_is_not_swallowed(self):
		with TemporaryDirectory() as root:
			with patch(
				'search_file_fuzzy.indexer.os.scandir',
				side_effect=PermissionError('denied')
			):
				with self.assertRaises(PermissionError):
					build_index(as_url(root), recursive=True)

	def test_inaccessible_descendant_is_skipped_but_other_results_remain(self):
		with TemporaryDirectory() as root:
			root_path = Path(root)
			blocked = root_path / 'blocked'
			blocked.mkdir()
			(blocked / 'blocked.txt').touch()
			allowed = root_path / 'allowed'
			allowed.mkdir()
			(allowed / 'allowed.txt').touch()
			real_scandir = os.scandir

			def scandir(path):
				if os.path.normcase(os.fspath(path)) == \
						os.path.normcase(str(blocked)):
					raise PermissionError('denied')
				return real_scandir(path)

			with patch(
				'search_file_fuzzy.indexer.os.scandir', side_effect=scandir
			):
				result = build_index(as_url(root), recursive=True)

		self.assertEqual(
			['allowed/allowed.txt'],
			[entry.relative_path for entry in result.entries]
		)
		self.assertFalse(result.truncated)

	def test_partial_descendant_results_survive_iteration_error(self):
		with TemporaryDirectory() as root:
			root_path = Path(root)
			partial = root_path / 'partial'
			partial.mkdir()
			(partial / 'first.txt').touch()
			(partial / 'second.txt').touch()
			(root_path / 'root.txt').touch()
			real_scandir = os.scandir

			class FailingIterator:
				def __init__(self, path):
					self._iterator = real_scandir(path)
					self._yielded = False

				def __enter__(self):
					return self

				def __exit__(self, *args):
					self._iterator.close()

				def __iter__(self):
					return self

				def __next__(self):
					if self._yielded:
						raise PermissionError('denied during iteration')
					self._yielded = True
					return next(self._iterator)

			def scandir(path):
				if os.path.normcase(os.fspath(path)) == \
						os.path.normcase(str(partial)):
					return FailingIterator(path)
				return real_scandir(path)

			with patch(
				'search_file_fuzzy.indexer.os.scandir', side_effect=scandir
			):
				result = build_index(as_url(root), recursive=True)

		paths = [entry.relative_path for entry in result.entries]
		self.assertIn('root.txt', paths)
		self.assertEqual(1, len([path for path in paths if path.startswith('partial/')]))
		self.assertFalse(result.truncated)

	def test_second_local_index_sees_new_file(self):
		with TemporaryDirectory() as root:
			root_url = as_url(root)
			self.assertEqual([], build_index(root_url).entries)
			(Path(root) / 'nouveau.txt').touch()

			result = build_index(root_url)

		self.assertEqual(['nouveau.txt'], [entry.name for entry in result.entries])

	def test_stops_at_entry_limit(self):
		with TemporaryDirectory() as root:
			for name in ('a', 'b', 'c'):
				(Path(root) / name).touch()
			result = build_index(as_url(root), max_entries=2)

		self.assertEqual(2, len(result.entries))
		self.assertTrue(result.truncated)

	def test_keeps_visible_dot_prefixed_entries(self):
		with TemporaryDirectory() as root:
			(Path(root) / '.gitignore').touch()
			(Path(root) / 'visible').touch()
			result = build_index(as_url(root), include_hidden=False)

		self.assertCountEqual(['.gitignore', 'visible'], [entry.name for entry in result.entries])

	def test_keeps_visible_dot_prefixed_directories(self):
		with TemporaryDirectory() as root:
			root_path = Path(root)
			(root_path / '.visible').mkdir()
			(root_path / '.visible' / 'nested.txt').touch()
			(root_path / 'visible.txt').touch()

			result = build_index(
				as_url(root), recursive=True, include_hidden=False
			)

		self.assertCountEqual(
			['visible.txt', '.visible/nested.txt'], [entry.relative_path for entry in result.entries]
		)

	def test_can_exclude_windows_hidden_file_and_directory_tree(self):
		import ctypes

		get_attributes = ctypes.windll.kernel32.GetFileAttributesW
		get_attributes.argtypes = [ctypes.c_wchar_p]
		get_attributes.restype = ctypes.c_uint32
		set_attributes = ctypes.windll.kernel32.SetFileAttributesW
		set_attributes.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32]
		set_attributes.restype = ctypes.c_bool
		with TemporaryDirectory() as root:
			hidden = Path(root) / 'hidden.txt'
			hidden.touch()
			hidden_directory = Path(root) / 'hidden-directory'
			hidden_directory.mkdir()
			(hidden_directory / 'nested.txt').touch()
			attributes = [(path, get_attributes(str(path))) for path in (hidden, hidden_directory)]
			try:
				for path, value in attributes:
					self.assertTrue(set_attributes(str(path), value | FILE_ATTRIBUTE_HIDDEN))
				for metadata in (False, True):
					self.assertEqual([], build_index(as_url(root), recursive=True,
						include_hidden=False, collect_metadata=metadata).entries)
					self.assertCountEqual(['hidden.txt', 'hidden-directory/nested.txt'],
						[entry.relative_path for entry in build_index(as_url(root), recursive=True,
							include_hidden=True, collect_metadata=metadata).entries])
			finally:
				for path, value in attributes:
					set_attributes(str(path), value)

	@skipUnless(hasattr(os, 'symlink'), 'symbolic links are unavailable')
	def test_does_not_follow_directory_symlink(self):
		with TemporaryDirectory() as root:
			root_path = Path(root)
			(root_path / 'target').mkdir()
			(root_path / 'target' / 'nested.txt').touch()
			try:
				os.symlink(
					root_path, root_path / 'target' / 'loop',
					target_is_directory=True
				)
			except OSError as error:
				self.skipTest('Creating directory symlinks is unavailable: %s' % error)

			result = build_index(as_url(root), recursive=True, max_entries=20)

		self.assertEqual(
			['target/nested.txt'],
			[entry.relative_path for entry in result.entries]
		)
		self.assertFalse(result.truncated)

	def test_does_not_follow_junction_cycle(self):
		import _winapi

		with TemporaryDirectory() as root:
			root_path = Path(root)
			target = root_path / 'target'
			target.mkdir()
			(target / 'nested.txt').touch()
			junction = target / 'loop'
			_winapi.CreateJunction(str(root_path), str(junction))
			try:
				result = build_index(
					as_url(root), recursive=True, max_entries=20
				)
			finally:
				os.rmdir(junction)

		self.assertEqual(
			['target/nested.txt'],
			[entry.relative_path for entry in result.entries]
		)
		self.assertFalse(result.truncated)

	@patch('search_file_fuzzy.indexer.is_dir', return_value=False)
	@patch('search_file_fuzzy.indexer.iterdir', return_value=['remote.txt'])
	def test_non_local_scheme_uses_fman_filesystem(self, iterdir, is_dir):
		result = build_index('example://root')

		self.assertEqual(['remote.txt'], [entry.name for entry in result.entries])

	def test_non_local_scheme_keeps_visible_dot_entries_and_directories(self):
		names = {'example://root': ['.config', '.gitignore'],
			'example://root/.config': ['nested.txt']}
		with patch('search_file_fuzzy.indexer.iterdir', side_effect=names.__getitem__), \
				patch('search_file_fuzzy.indexer.is_dir', side_effect=lambda url: url.endswith('/.config')):
			result = build_index('example://root', recursive=True, include_hidden=False)
		self.assertCountEqual(['.gitignore', '.config/nested.txt'],
			[entry.relative_path for entry in result.entries])

	def test_detects_junction(self):
		entry = Mock()
		entry.is_junction.return_value = True

		self.assertTrue(_is_directory_link(entry))

	def test_detects_directory_symlink(self):
		entry = Mock()
		entry.is_junction.return_value = False
		entry.is_symlink.return_value = True
		entry.is_dir.return_value = True

		self.assertTrue(_is_directory_link(entry))


class MetadataIndexTest(TestCase):
	def test_local_values_include_zero_and_default_fields_are_none(self):
		with TemporaryDirectory() as root:
			path = Path(root) / 'empty.txt'
			path.touch()
			stat_result = path.stat()
			entry, = build_index(as_url(root), collect_metadata=True).entries
			self.assertEqual(0, entry.size_bytes)
			self.assertEqual(stat_result.st_mtime_ns, entry.modified_ns)
			plain, = build_index(as_url(root)).entries
			self.assertEqual((None, None), plain[3:])
			self.assertEqual(plain[:3], entry[:3])

	def local_entry(self, *, include_hidden=True, collect_metadata=True):
		from unittest.mock import MagicMock
		children = MagicMock()
		children.__enter__.return_value = iter([self.child])
		with patch('search_file_fuzzy.indexer.os.scandir', return_value=children):
			return build_index('file://C:/root', include_hidden=include_hidden,
				collect_metadata=collect_metadata).entries

	def setUp(self):
		from types import SimpleNamespace
		self.stat_result = SimpleNamespace(st_size=12, st_mtime_ns=345, st_file_attributes=0)
		self.child = Mock(name='child')
		self.child.name = 'report.txt'
		self.child.is_junction.return_value = False
		self.child.is_symlink.return_value = False
		self.child.is_dir.return_value = False
		self.child.stat.return_value = self.stat_result

	def test_hidden_check_reuses_stat_and_disabled_path_does_not_stat(self):
		entry, = self.local_entry(include_hidden=False)
		self.assertEqual((12, 345), entry[3:])
		self.child.stat.assert_called_once_with(follow_symlinks=False)
		self.child.stat.reset_mock()
		self.local_entry(collect_metadata=False)
		self.child.stat.assert_not_called()
		self.stat_result.st_file_attributes = FILE_ATTRIBUTE_HIDDEN
		self.assertEqual([], self.local_entry(include_hidden=False))

	def test_metadata_error_keeps_entry_but_hidden_filter_error_still_skips(self):
		for error in (FileNotFoundError(), PermissionError()):
			with self.subTest(error=type(error).__name__):
				self.child.stat.side_effect = error
				entry, = self.local_entry()
				self.assertEqual((None, None), entry[3:])
				self.assertEqual([], self.local_entry(include_hidden=False))

	def test_file_links_follow_target_and_fallback_only_when_missing(self):
		from types import SimpleNamespace
		from unittest.mock import call
		self.child.is_symlink.return_value = True
		target = SimpleNamespace(st_size=100, st_mtime_ns=678)
		for result, expected in ((target, (100, 678)), (FileNotFoundError(), (12, 345)),
			(PermissionError(), (None, None))):
			with self.subTest(result=result):
				self.child.stat.reset_mock()
				self.child.stat.side_effect = [self.stat_result, result]
				entry, = self.local_entry()
				self.assertEqual(expected, entry[3:])
				self.assertEqual([call(follow_symlinks=False), call()], self.child.stat.call_args_list)

	def test_provider_values_are_independent_and_disabled_queries_are_absent(self):
		from datetime import datetime, timezone
		stamp = datetime(2026, 9, 18, 12, tzinfo=timezone.utc)
		with patch('search_file_fuzzy.indexer.iterdir', return_value=['file']), \
			patch('search_file_fuzzy.indexer.is_dir', return_value=False), \
			patch('search_file_fuzzy.indexer.query') as query:
			for supplied, expected in (
				([0, stamp], (0, int(stamp.timestamp() * 1_000_000_000))),
				([12, None], (12, None)), ([None, None], (None, None)),
				([NotImplementedError(), stamp], (None, int(stamp.timestamp() * 1_000_000_000))),
				([0, OSError()], (0, None)), ([AttributeError(), ValueError()], (None, None)),
			):
				query.side_effect = supplied
				entry, = build_index('test://root', collect_metadata=True).entries
				self.assertEqual(expected, entry[3:])
			query.reset_mock()
			build_index('test://root')
			query.assert_not_called()

	def test_cancellation_between_provider_calls_discards_partial_index(self):
		from fman import Task
		from threading import Event
		canceled = Event()
		def check():
			if canceled.is_set():
				raise Task.Canceled()
		def size(*args):
			canceled.set()
			return 0
		with patch('search_file_fuzzy.indexer.iterdir', return_value=['file']), \
			patch('search_file_fuzzy.indexer.is_dir', return_value=False), \
			patch('search_file_fuzzy.indexer.query', side_effect=size) as query:
			with self.assertRaises(Task.Canceled):
				build_index('test://root', collect_metadata=True, check_canceled=check)
			query.assert_called_once_with('test://root/file', 'size_bytes')

	def test_zip_provider_supplies_zero_size_and_modified_time(self):
		from core.fs.zip import ZipFileSystem
		from datetime import datetime
		from fman.impl.plugins.mother_fs import MotherFileSystem
		from zipfile import ZipFile, ZipInfo
		with TemporaryDirectory() as root:
			archive = Path(root) / 'test.zip'
			with ZipFile(archive, 'w') as writer:
				writer.writestr(ZipInfo('empty.txt', (2026, 9, 18, 12, 34, 0)), b'')
			filesystem = MotherFileSystem()
			filesystem.add_child('zip://', ZipFileSystem(suffixes={'.zip'}))
			with patch('fman.fs._get_mother_fs', return_value=filesystem):
				entry, = build_index(as_url(archive, 'zip://'), collect_metadata=True).entries
			self.assertEqual(0, entry.size_bytes)
			self.assertEqual(datetime(2026, 9, 18, 12, 34), datetime.fromtimestamp(entry.modified_ns / 1e9))


class DescribeMetadataTest(TestCase):
	def test_zero_partial_missing_and_out_of_range_values(self):
		from datetime import datetime
		from search_file_fuzzy import describe_metadata
		stamp = int(datetime(2026, 9, 18, 12, 34).timestamp() * 1_000_000_000)
		for size, modified, expected in (
			(0, stamp, '2026-09-18 12:34, 0 B'),
			(0, 0, datetime.fromtimestamp(0).strftime('%Y-%m-%d %H:%M') + ', 0 B'),
			(None, stamp, '2026-09-18 12:34'), (0, None, '0 B'),
			(None, None, ''), (0, 10**40, '0 B'),
		):
			with self.subTest(size=size, modified=modified):
				self.assertEqual(expected, describe_metadata(SearchEntry('url', 'name', 'path', size, modified)))
		self.assertEqual('', describe_metadata(SearchEntry('url', 'name', 'path')))

	def test_size_uses_current_pane_divisor(self):
		from search_file_fuzzy import describe_metadata
		for divisor, expected in ((1000, '1.0 KB'), (1024, '1000 B')):
			with patch('fman.impl.status_bar._size_divisor', divisor):
				self.assertEqual(expected, describe_metadata(SearchEntry('url', 'name', 'path', 1000)))


class ToggleMetadataTest(TestCase):
	def test_application_registry_exposes_toggle_and_alias(self):
		from fman.impl.plugins.command_registry import ApplicationCommandRegistry
		from search_file_fuzzy import ToggleSearchResultMetadata
		errors = Mock()
		registry = ApplicationCommandRegistry(Mock(), errors, Mock())
		registry.register_command('toggle_search_result_metadata', ToggleSearchResultMetadata)
		self.assertTrue(registry.is_command_visible('toggle_search_result_metadata'))
		self.assertIn('Toggle find result metadata', registry.get_command_aliases('toggle_search_result_metadata'))
		errors.report.assert_not_called()

	def test_real_config_persists_toggle_and_preserves_unrelated_settings(self):
		from fman.impl.plugins.config import Config
		from search_file_fuzzy import ToggleSearchResultMetadata
		import yaml
		with TemporaryDirectory() as root:
			user_settings = Path(root) / 'UserSettings/Plugins/User/Settings'
			user_settings.mkdir(parents=True)
			bundled = Path(__file__).parents[3] / 'main/resources/base/Plugins/SearchFileFuzzy'
			config = Config()
			config.add_dir(str(bundled))
			config.add_dir(str(user_settings))
			original = dict(config.load_json('SearchFileFuzzy.yaml'))
			original['max_results'] = 17
			config.save_json('SearchFileFuzzy.yaml', original)
			with patch('search_file_fuzzy.load_settings', side_effect=config.load_json), \
				patch('search_file_fuzzy.save_settings', side_effect=config.save_json), \
				patch('search_file_fuzzy.show_status_message'):
				ToggleSearchResultMetadata(Mock())()
			reloaded = Config()
			reloaded.add_dir(str(bundled))
			reloaded.add_dir(str(user_settings))
			self.assertTrue(reloaded.load_json('SearchFileFuzzy.yaml')['show_metadata'])
			self.assertEqual(17, reloaded.load_json('SearchFileFuzzy.yaml')['max_results'])
			self.assertFalse(original['show_metadata'])
			saved = yaml.safe_load((user_settings / 'SearchFileFuzzy.yaml').read_text())
			self.assertEqual({'max_results': 17, 'show_metadata': True}, saved)

	def test_toggle_copies_settings_and_preserves_keys(self):
		from search_file_fuzzy import ToggleSearchResultMetadata
		configured = {'mode': 'regular', 'max_results': 7}
		with patch('search_file_fuzzy.load_settings', side_effect=lambda *args, **kwargs: configured), \
			patch('search_file_fuzzy.save_settings') as save, \
			patch('search_file_fuzzy.show_status_message') as status:
			def saved(name, values):
				nonlocal configured
				self.assertIsNot(values, configured)
				self.assertEqual('regular', values['mode'])
				self.assertEqual(7, values['max_results'])
				configured = values
			save.side_effect = saved
			for enabled, text in ((True, 'On'), (False, 'Off')):
				ToggleSearchResultMetadata(Mock())()
				self.assertEqual(enabled, configured['show_metadata'])
				status.assert_called_with('Find result metadata: ' + text, timeout_secs=3)

	def test_save_error_preserves_loaded_value(self):
		from search_file_fuzzy import ToggleSearchResultMetadata
		for error, message in (
			(OSError('denied'), 'Could not save find result metadata: denied'),
			(ValueError('incompatible types'), 'Find result metadata settings conflict: incompatible types'),
		):
			with self.subTest(error=type(error).__name__):
				configured = {'show_metadata': False, 'max_results': 17}
				with patch('search_file_fuzzy.load_settings', return_value=configured), \
					patch('search_file_fuzzy.save_settings', side_effect=error), \
					patch('search_file_fuzzy.show_status_message') as status:
					ToggleSearchResultMetadata(Mock())()
					self.assertEqual({'show_metadata': False, 'max_results': 17}, configured)
					status.assert_called_once_with(message, timeout_secs=5)


class ResultIndexTest(TestCase):
	"""Ctrl+F and Ctrl+Shift+F in a search result (Done/FSPaneArch007.md, part 6)."""
	def test_rows_by_their_labels_then_the_files_of_outermost_folder_rows(self):
		from fman.listing import Listing
		from search_file_fuzzy.indexer import index_result
		with TemporaryDirectory() as directory:
			root = Path(directory)
			for path in ('docs/x.txt', 'docs/sub/y.txt', 'linked/z.txt'):
				(root / path).parent.mkdir(parents=True, exist_ok=True)
				(root / path).write_bytes(b'')
			labels = ('a.cpp', 'src\\b.cpp', 'src\\b.cpp', 'docs', 'docs\\sub', 'docs\\x.txt', 'linked', 'note.lnk')
			keys = ('a.cpp', 'src|b.cpp:3', 'src|b.cpp:9', 'docs', 'docs|sub', 'docs|x.txt', 'linked', 'note.lnk')
			# A link row is listed, hidden ones too (attribute 2): the result's search chose them.
			listing = Listing.create('view://1', keys, labels=labels,
				is_dir=(False, False, False, True, True, False, True, False), attributes=(2, 0, 0, 0, 0, 0, 0x400, 0x400))
			rows = index_result(listing, str(root))
			self.assertEqual(['a.cpp', 'src\\b.cpp', 'docs\\x.txt', 'note.lnk'], [entry.relative_path for entry in rows.entries])
			self.assertEqual('view://1/src|b.cpp:3', rows.entries[1].url)
			self.assertEqual('b.cpp', rows.entries[1].name)
			# docs is walked once, docs\sub inside it; its x.txt is a row already; linked is a link.
			deep = index_result(listing, str(root), recursive=True)
			self.assertEqual(['a.cpp', 'src\\b.cpp', 'docs\\x.txt', 'note.lnk', 'docs\\sub\\y.txt'],
				[entry.relative_path for entry in deep.entries])
			self.assertEqual(as_url(str(root / 'docs' / 'sub' / 'y.txt')), deep.entries[-1].url)
			self.assertTrue(index_result(listing, str(root), recursive=True, max_entries=2).truncated)

	def test_a_folder_row_gone_or_now_a_junction_is_skipped_and_the_rest_stays(self):
		import _winapi
		from fman.listing import Listing
		from search_file_fuzzy.indexer import index_result
		with TemporaryDirectory() as directory:
			root = Path(directory)
			for path in ('docs/x.txt', 'outside/outside-only.txt'):
				(root / path).parent.mkdir(parents=True, exist_ok=True)
				(root / path).write_bytes(b'')
			# swapped was a folder when the search listed it; it is a junction to outside now.
			_winapi.CreateJunction(str(root / 'outside'), str(root / 'swapped'))
			try:
				listing = Listing.create('view://1', ('gone', 'swapped', 'docs'), is_dir=(True, True, True))
				rows = index_result(listing, str(root), recursive=True)
			finally:
				os.rmdir(root / 'swapped')
			self.assertEqual(['docs\\x.txt'], [entry.relative_path for entry in rows.entries])
			self.assertEqual(2, rows.skipped)


class MetadataCommandTest(TestCase):
	def setUp(self):
		import search_file_fuzzy
		self.plugin = search_file_fuzzy
		self.pane = Mock()
		self.pane.get_path.return_value = 'test://root'
		self.entry = SearchEntry('test://root/empty.txt', 'empty.txt', 'empty.txt', 0)
		for name, options in (
			('load_settings', {'return_value': {'show_metadata': True}}),
			('build_index', {'return_value': IndexResult([self.entry], False)}),
			('show_quicksearch', {'return_value': None}), ('show_status_message', {}),
			('clear_status_message', {}), ('submit_task', {'side_effect': lambda task: task()}),
		):
			patcher = patch('search_file_fuzzy.' + name, **options)
			patcher.start()
			self.addCleanup(patcher.stop)

	def test_current_folder_snapshot_uses_fuzzy_quicksearch_without_rescan(self):
		from fman.listing import Listing
		self.pane.get_listing.return_value = Listing.create('test://root',
			('report.txt', 'other.py'), sizes=(0, 10))
		def show(get_items, query=''):
			self.assertEqual('rpt', query)
			for text in ('rpt', '^rep .txt$', "'report", '.py$ | .txt$ !other'):
				items = list(get_items(text))
				self.assertEqual(['test://root/report.txt'], [item.value for item in items])
				self.assertTrue(items[0].highlight)
				self.assertEqual('0 B', items[0].description)
			self.assertEqual([], list(get_items('!report !other')))
			return query, 'test://root/report.txt'
		self.plugin.show_quicksearch.side_effect = show
		SearchFilesInCurrentFolder(self.pane)(query='rpt')
		self.plugin.show_quicksearch.assert_called_once()
		self.plugin.build_index.assert_not_called()
		self.plugin.submit_task.assert_not_called()
		self.pane.run_command.assert_called_once_with('open_directory', {'url': 'test://root/report.txt'})

	def test_both_commands_collect_and_reserve_description_without_query_io(self):
		for command, recursive in ((SearchFilesInCurrentFolder, False), (SearchFilesRecursively, True)):
			self.plugin.build_index.return_value = IndexResult([
				self.entry, SearchEntry('test://root/unknown', 'unknown', 'unknown')], False)
			def show(get_items, query=''):
				with patch('search_file_fuzzy.indexer.query', side_effect=AssertionError('Query I/O')):
					self.assertEqual(['0 B', ' '], [item.description for item in get_items('')])
				return '', self.entry.url
			self.plugin.show_quicksearch.side_effect = show
			command(self.pane)()
			options = self.plugin.build_index.call_args.kwargs
			self.assertTrue(options['collect_metadata'])
			self.assertEqual(recursive, options['recursive'])
			self.assertTrue(callable(options['check_canceled']))
			self.pane.run_command.assert_called_with('open_directory', {'url': self.entry.url})
			self.pane.on_path_changed.return_value.assert_called()
			self.pane.on_closed.return_value.assert_called()

	def test_disabled_override_creates_no_task_or_formatting(self):
		with patch('search_file_fuzzy.describe_metadata', side_effect=AssertionError('Formatting')):
			def show(get_items, query=''):
				self.assertEqual([''], [item.description for item in get_items('')])
			self.plugin.show_quicksearch.side_effect = show
			SearchFilesInCurrentFolder(self.pane)(metadata=False)
		self.plugin.submit_task.assert_not_called()
		self.assertFalse(self.plugin.build_index.call_args.kwargs['collect_metadata'])
		# Leaving the pane cancels the search with metadata off too (Done/FSPaneArch007.md, part 6).
		self.pane.on_path_changed.return_value.assert_called()
		self.pane.on_closed.return_value.assert_called()

	def test_cancel_or_stale_index_never_opens_picker(self):
		from fman import Task
		for event in ('cancel', 'on_path_changed', 'on_closed'):
			with self.subTest(event=event):
				self.plugin.clear_status_message.side_effect = self.plugin.show_status_message.reset_mock
				def index(*args, **kwargs):
					if event == 'cancel':
						raise Task.Canceled()
					getattr(self.pane, event).call_args.args[0]()
					return IndexResult([self.entry], False)
				self.plugin.build_index.side_effect = index
				SearchFilesRecursively(self.pane)()
				self.plugin.show_quicksearch.assert_not_called()
				self.pane.run_command.assert_not_called()
				self.pane.on_path_changed.return_value.assert_called()
				self.pane.on_closed.return_value.assert_called()
				if event == 'cancel':
					self.plugin.show_status_message.assert_called_once_with('Find files canceled.', timeout_secs=3)
				else:
					self.plugin.show_status_message.assert_not_called()

	def test_submit_task_without_completion_cannot_publish(self):
		self.plugin.submit_task.side_effect = None
		self.plugin.clear_status_message.side_effect = self.plugin.show_status_message.reset_mock
		SearchFilesInCurrentFolder(self.pane)()
		self.plugin.show_quicksearch.assert_not_called()
		self.plugin.show_status_message.assert_called_once_with('Find files canceled.', timeout_secs=3)
		self.pane.on_path_changed.return_value.assert_called_once()
		self.pane.on_closed.return_value.assert_called_once()

	def test_index_error_reports_failure_and_removes_subscriptions(self):
		self.plugin.build_index.side_effect = OSError('denied')
		SearchFilesInCurrentFolder(self.pane)()
		self.plugin.show_quicksearch.assert_not_called()
		self.assertIn('Could not index', self.plugin.show_status_message.call_args.args[0])
		self.pane.on_path_changed.return_value.assert_called_once()
		self.pane.on_closed.return_value.assert_called_once()

	def test_stale_while_picker_is_open_cannot_navigate(self):
		def show(get_items, query=''):
			self.pane.on_path_changed.call_args.args[0]()
			self.assertEqual([], list(get_items('')))
			return '', self.entry.url
		self.plugin.show_quicksearch.side_effect = show
		SearchFilesInCurrentFolder(self.pane)()
		self.pane.run_command.assert_not_called()


class SettingsTest(TestCase):
	@patch('search_file_fuzzy.load_settings')
	def test_metadata_requires_boolean_and_override_wins(self, load):
		for configured in ({}, {'show_metadata': 'true'}, {'show_metadata': 1}):
			load.return_value = configured
			self.assertIs(False, _get_settings()['show_metadata'])
		load.return_value = {'show_metadata': True}
		self.assertIs(True, _get_settings()['show_metadata'])
		self.assertIs(False, _get_settings(metadata=False)['show_metadata'])
		load.return_value = {'show_metadata': False}
		self.assertIs(True, _get_settings(metadata=True)['show_metadata'])

	@patch('search_file_fuzzy.load_settings')
	def test_invalid_values_use_defaults(self, load_settings):
		load_settings.return_value = {
			'mode': 'unknown',
			'max_recursive_entries': 0,
			'max_results': 'invalid',
			'include_hidden': 'false',
		}

		settings = _get_settings()

		self.assertEqual('fuzzy', settings['mode'])
		self.assertEqual(50_000, settings['max_recursive_entries'])
		self.assertEqual(100, settings['max_results'])
		self.assertNotIn('include_hidden', settings)

	@patch('search_file_fuzzy.load_settings', return_value={'mode': 'fuzzy'})
	def test_command_argument_overrides_configured_mode(self, load_settings):
		self.assertEqual('regular', _get_settings('regular')['mode'])


class SearchCommandTest(TestCase):
	def test_filename_commands_use_find_labels(self):
		from search_file_fuzzy import SearchFilesInCurrentFolder, SearchFilesRecursively
		self.assertEqual(('Find files in current folder',), SearchFilesInCurrentFolder.aliases)
		self.assertEqual(('Find files recursively', 'Find files in subfolders'), SearchFilesRecursively.aliases)

	def test_missing_or_invalid_pane_preferences_default_to_hidden_off(self):
		from search_file_fuzzy import _pane_shows_hidden_files
		pane = Mock()
		pane.window.get_panes.return_value = [Mock(), pane]
		for configured in ([], [{}], [{}, {}], [{}, None], {},
				[{}, {'show_hidden_files': 'true'}], [{}, {'show_hidden_files': 1}]):
			with self.subTest(configured=configured), \
					patch('search_file_fuzzy.load_json', return_value=configured):
				self.assertIs(False, _pane_shows_hidden_files(pane))

	def test_commands_use_invoking_pane_hidden_preference(self):
		panes = [Mock(), Mock()]
		for pane in panes:
			pane.window.get_panes.return_value = panes
			pane.get_path.return_value = 'test://root'
			pane.get_listing.return_value = None
		for pane, hidden in zip(panes, (True, False)):
			for command in (SearchFilesInCurrentFolder, SearchFilesRecursively):
				for metadata in (False, True):
					with self.subTest(hidden=hidden, command=command.__name__, metadata=metadata):
						def settings(name, default=None):
							return ([{'show_hidden_files': True}, {'show_hidden_files': False}]
								if name == 'Panes.json' else {'include_hidden': not hidden})
						with patch('search_file_fuzzy.load_json', side_effect=settings), \
								patch('search_file_fuzzy.load_settings', side_effect=settings), \
								patch('search_file_fuzzy.build_index', return_value=IndexResult([], False)) as build, \
								patch('search_file_fuzzy.submit_task', side_effect=lambda task: task()), \
								patch('search_file_fuzzy.show_status_message'), \
								patch('search_file_fuzzy.clear_status_message'):
							command(pane)(metadata=metadata)
						self.assertIs(hidden, build.call_args.kwargs['include_hidden'])

	def test_snapshot_search_uses_pane_hidden_preference(self):
		from fman.listing import Listing
		pane = Mock()
		pane.window.get_panes.return_value = [pane]
		pane.get_path.return_value = 'test://root'
		pane.get_listing.return_value = Listing.create('test://root',
			('visible.txt', 'hidden.txt', '.gitignore'), attributes=(0, 2, 0))
		for hidden in (False, True):
			for metadata in (False, True):
				with self.subTest(hidden=hidden, metadata=metadata):
					shown = []
					def settings(name, default=None):
						return ([{'show_hidden_files': hidden}] if name == 'Panes.json'
							else {'include_hidden': not hidden})
					def show(get_items, query=''):
						shown.extend(item.title for item in get_items(''))
					with patch('search_file_fuzzy.load_json', side_effect=settings), \
							patch('search_file_fuzzy.load_settings', side_effect=settings), \
							patch('search_file_fuzzy.build_index', side_effect=AssertionError('Rescan')), \
							patch('search_file_fuzzy.show_quicksearch', side_effect=show), \
							patch('search_file_fuzzy.show_status_message'), \
							patch('search_file_fuzzy.clear_status_message'):
						SearchFilesInCurrentFolder(pane)(metadata=metadata)
					self.assertCountEqual(['visible.txt', 'hidden.txt', '.gitignore'] if hidden
						else ['visible.txt', '.gitignore'], shown)

	@patch('search_file_fuzzy.load_json', return_value={})
	@patch('search_file_fuzzy.clear_status_message')
	@patch('search_file_fuzzy.show_status_message')
	@patch('search_file_fuzzy.show_quicksearch')
	@patch('search_file_fuzzy.build_index')
	def test_repeated_queries_reuse_index_and_supply_highlights(
		self, build_index_mock, show_quicksearch, show_status_message,
		clear_status_message, load_json
	):
		entry = SearchEntry('file:///root/src/report.py', 'report.py', 'src/report.py')
		build_index_mock.return_value = IndexResult([entry], False)
		def search(get_items, query=''):
			with patch('search_file_fuzzy.indexer.os.scandir', side_effect=AssertionError('Query I/O')):
				for current_query in ('^src .py$', "'report", '!', 'report'):
					items = list(get_items(current_query))
					self.assertEqual([entry.url], [item.value for item in items])
					self.assertEqual('src\\report.py', items[0].title)
					self.assertEqual(bool(current_query != '!'), bool(items[0].highlight))
				self.assertEqual([], list(get_items('!report')))
			return None
		show_quicksearch.side_effect = search
		for command, recursive in ((SearchFilesInCurrentFolder, False), (SearchFilesRecursively, True)):
			with self.subTest(command=command.__name__):
				build_index_mock.reset_mock()
				pane = Mock()
				pane.get_path.return_value = 'file:///root'
				command(pane)()
				build_index_mock.assert_called_once_with('file:///root', recursive=recursive,
					max_entries=50000, include_hidden=False, collect_metadata=False, check_canceled=ANY)
				pane.run_command.assert_not_called()

	@patch('search_file_fuzzy.clear_status_message')
	@patch('search_file_fuzzy.show_status_message')
	@patch('search_file_fuzzy.show_quicksearch')
	@patch('search_file_fuzzy.build_index', side_effect=PermissionError('denied'))
	def test_inaccessible_root_reports_error_after_indexing_status_is_cleared(
		self, build_index_mock, show_quicksearch, show_status_message,
		clear_status_message
	):
		events = []
		show_status_message.side_effect = lambda message, **kwargs: \
			events.append(message)
		clear_status_message.side_effect = lambda: events.append('clear')
		pane = Mock()
		pane.get_path.return_value = as_url(r'C:\protected')

		SearchFilesInCurrentFolder(pane)()

		self.assertEqual(
			[
				'Indexing files...', 'clear',
				'Could not index C:\\protected: denied',
			],
			events
		)
		show_quicksearch.assert_not_called()

	@patch('search_file_fuzzy.clear_status_message')
	@patch('search_file_fuzzy.show_status_message')
	@patch('search_file_fuzzy.show_quicksearch')
	@patch('search_file_fuzzy.build_index')
	def test_selected_file_is_opened_in_its_directory(
		self, build_index_mock, show_quicksearch, show_status_message,
		clear_status_message
	):
		entry = SearchEntry(
			'file:///root/sub/report.txt', 'report.txt', 'sub/report.txt'
		)
		build_index_mock.return_value = IndexResult([entry], False)
		show_quicksearch.side_effect = lambda get_items, query='': (
			query, list(get_items('report'))[0].value
		)
		pane = Mock()
		pane.get_path.return_value = 'file:///root'

		SearchFilesInCurrentFolder(pane)()

		pane.run_command.assert_called_once_with(
			'open_directory', {'url': entry.url}
		)
		show_status_message.assert_called_once_with('Indexing files...')
		clear_status_message.assert_called_once_with()

	@patch('search_file_fuzzy.clear_status_message')
	@patch('search_file_fuzzy.show_status_message')
	@patch('search_file_fuzzy.show_quicksearch')
	@patch('search_file_fuzzy.build_index')
	def test_empty_index_does_not_open_quicksearch(
		self, build_index_mock, show_quicksearch, show_status_message,
		clear_status_message
	):
		build_index_mock.return_value = IndexResult([], False)
		pane = Mock()

		SearchFilesInCurrentFolder(pane)()

		show_quicksearch.assert_not_called()
		self.assertEqual(
			[
				(('Indexing files...',), {}),
				(('No files found.',), {'timeout_secs': 3}),
			],
			show_status_message.call_args_list
		)
		clear_status_message.assert_called_once_with()

	@patch('search_file_fuzzy.clear_status_message')
	@patch('search_file_fuzzy.show_status_message')
	@patch('search_file_fuzzy.show_quicksearch', return_value=None)
	@patch('search_file_fuzzy.build_index')
	def test_truncation_message_is_shown_after_quicksearch(
		self, build_index_mock, show_quicksearch, show_status_message,
		clear_status_message
	):
		entry = SearchEntry('file:///root/file.txt', 'file.txt', 'file.txt')
		build_index_mock.return_value = IndexResult([entry], True)
		events = []
		show_quicksearch.side_effect = lambda *args, **kwargs: \
			events.append('quicksearch')
		show_status_message.side_effect = lambda message, **kwargs: \
			events.append(message)
		pane = Mock()

		SearchFilesInCurrentFolder(pane)()

		self.assertEqual(
			[
				'Indexing files...', 'quicksearch',
				'File list limited to the first 50000 entries.',
			],
			events
		)