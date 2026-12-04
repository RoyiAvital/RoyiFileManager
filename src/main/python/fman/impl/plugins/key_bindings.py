from fman.impl.plugins.util import describe_type

class KeyBindings:
	def __init__(self):
		self._sanitized_bindings = []
		self._available_commands = []
	def register_command(self, command):
		self._available_commands.append(command)
	def unregister_command(self, command):
		self._available_commands.remove(command)
	def load(self, bindings):
		sanitized, errors = \
			sanitize_key_bindings(bindings, self._available_commands)
		self._sanitized_bindings = sanitized + self._sanitized_bindings
		return errors
	def unload(self, bindings):
		try:
			for binding in bindings:
				try:
					self._sanitized_bindings.remove(binding)
				except ValueError as not_in_list:
					pass
		except TypeError as not_iterable:
			pass
	def get_sanitized_bindings(self):
		return self._sanitized_bindings

def get_shortcuts_for_command(key_bindings, command):
	"""Shortcuts that run `command`, in precedence order: a key bound earlier
	in `key_bindings` (also to `none`, which disables it) is taken."""
	occupied = set()
	for binding in key_bindings:
		try:
			shortcut = binding['keys'][0]
			bound = binding['command']
		except (KeyError, IndexError, TypeError):
			# Malformed Key Bindings.yaml
			continue
		if not isinstance(shortcut, str):
			continue
		if bound == command and shortcut not in occupied:
			yield shortcut
		occupied.add(shortcut)

def sanitize_key_bindings(bindings, available_commands):
	if not isinstance(bindings, list):
		return [], [('Error: Key bindings should be a list [...], not %s.' %
					 describe_type(bindings))]
	result, errors = [], []
	for binding in bindings:
		if not isinstance(binding, dict):
			errors.append(
				'Error: Each key binding must be a dict {...}, not %s.' %
				describe_type(binding)
			)
			continue
		this_binding_errors = []
		try:
			command = binding['command']
		except KeyError:
			this_binding_errors.append(
				'Error: Each key binding must specify a "command".'
			)
		else:
			if not isinstance(command, str):
				this_binding_errors.append(
					'Error: A key binding\'s "command" must be a string "...", '
					'not %s.' % describe_type(command)
				)
			else:
				if command not in available_commands:
					this_binding_errors.append(
						'Error in key bindings: Command %r does not exist.'
						% command
					)
		try:
			keys = binding['keys']
		except KeyError:
			this_binding_errors.append(
				'Error: Each key binding must specify "keys": [...].'
			)
		else:
			if not isinstance(keys, list):
				this_binding_errors.append(
					'Error: A key binding\'s "keys" must be a list ["..."], '
					'not %s.' % describe_type(keys)
				)
			if not keys:
				this_binding_errors.append(
					'Error: A key binding\'s "keys" must be a non-empty list '
					'["..."], not [].'
				)
			elif isinstance(keys, list) and not all(isinstance(key, str) and key for key in keys):
				this_binding_errors.append(
					'Error: A key binding\'s "keys" must be non-empty strings '
					'["..."]. Quote keys such as "1" or "Yes".'
				)
		args = binding.get('args')
		if args is not None and not isinstance(args, dict):
			this_binding_errors.append(
				'Error: A key binding\'s "args" must be a dict {...}, not %s.'
				% describe_type(args)
			)
		if this_binding_errors:
			errors.extend(this_binding_errors)
		else:
			result.append(binding)
	return result, errors