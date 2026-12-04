from fman.impl.plugins.key_bindings import get_shortcuts_for_command, sanitize_key_bindings
from unittest import TestCase

class GetShortcutsForCommandTest(TestCase):
	def test_no_shortcut(self):
		self._check([{'keys': ['Enter'], 'command': 'open'}], 'copy', [])
	def test_simple(self):
		self._check([{'keys': ['Enter'], 'command': 'open'}], 'open', ['Enter'])
	def test_two_shortcuts(self):
		self._check(
			[{'keys': ['Enter'], 'command': 'open'},
			 {'keys': ['Down'], 'command': 'open'}],
			'open', ['Enter', 'Down']
		)
	def test_shortcut_only_displayed_for_one_command(self):
		bindings = [
			{'keys': ['Enter'], 'command': 'open'},
			{'keys': ['Enter'], 'command': 'alternative'}
		]
		self._check(bindings, 'open', ['Enter'])
		self._check(bindings, 'alternative', [])
	def test_none_disables_a_later_binding(self):
		bindings = [{'keys': ['F8'], 'command': 'none'}, {'keys': ['F8'], 'command': 'delete'},
			{'keys': ['Delete'], 'command': 'delete'}]
		self._check(bindings, 'delete', ['Delete'])
	def _check(self, key_bindings, command, expected_shortcuts):
		actual = list(get_shortcuts_for_command(key_bindings, command))
		self.assertEqual(expected_shortcuts, actual)

class SanitizeKeyBindingsTest(TestCase):
	def test_non_list(self):
		self.assertEqual(
			([], ['Error: Key bindings should be a list [...], not {...}.']),
			sanitize_key_bindings({}, [])
		)
	def test_command_not_specified(self):
		self.assertEqual(
			([], ['Error: Each key binding must specify a "command".']),
			sanitize_key_bindings([{'keys': ['F3']}], [])
		)
	def test_command_non_str(self):
		self.assertEqual(
			([], [
				'Error: A key binding\'s "command" must be a string "...", not '
				'int.'
			]),
			sanitize_key_bindings([{'keys': ['F3'], 'command': 3}], [])
		)
	def test_keys_not_specified(self):
		self.assertEqual(
			([], ['Error: Each key binding must specify "keys": [...].']),
			sanitize_key_bindings([{'command': 'foo'}], ['foo'])
		)
	def test_keys_non_list(self):
		self.assertEqual(
			([], [
				'Error: A key binding\'s "keys" must be a list ["..."], not '
				'"...".'
			]),
			sanitize_key_bindings([{'command': 'foo', 'keys': 'F3'}], ['foo'])
		)
	def test_keys_empty_list(self):
		self.assertEqual(
			([], [
				'Error: A key binding\'s "keys" must be a non-empty list '
				'["..."], not [].'
			]),
			sanitize_key_bindings([{'command': 'foo', 'keys': []}], ['foo'])
		)
	def test_nonexistent_command(self):
		self.assertEqual(
			([], ["Error in key bindings: Command 'foo' does not exist."]),
			sanitize_key_bindings([{'command': 'foo', 'keys': ['F3']}], [])
		)
	def test_malformed_entries_are_skipped_alone(self):
		valid = {'command': 'foo', 'keys': ['F3']}
		bindings = [None, 'F4', valid, {'command': 'foo', 'keys': [1]}, {'command': 'foo', 'keys': [True]},
			{'command': 'foo', 'keys': ['']}, {'command': 'foo', 'keys': ['F5'], 'args': ['x']}]
		result, errors = sanitize_key_bindings(bindings, ['foo'])
		self.assertEqual([valid], result)
		self.assertEqual([
			'Error: Each key binding must be a dict {...}, not NoneType.',
			'Error: Each key binding must be a dict {...}, not "...".',
		] + ['Error: A key binding\'s "keys" must be non-empty strings ["..."]. Quote keys such as "1" or "Yes".'] * 3
		+ ['Error: A key binding\'s "args" must be a dict {...}, not [...].'], errors)