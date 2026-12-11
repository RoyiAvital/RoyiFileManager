from collections.abc import Mapping
from core.external_program import MAX_COMMAND_UNITS, _check_argv, _check_text, parse_arguments
from fman import QuicksearchItem, load_settings, save_settings, show_alert, \
	show_file_open_dialog, show_prompt, show_quicksearch, show_status_message
from fman.fs import resolve
from fman.ui import settings_resource
from fman.url import as_human_readable, splitscheme
from subprocess import Popen, list2cmdline

import os


PRESETS = (
	('Notepad++', ('-multiInst', '-nosession', '-notabbar'),
		('-multiInst', '-nosession', '-notabbar', '-ro')),
	('CudaText', ('-n', '-ns', '-nh'), ('-r', '-n', '-ns', '-nh')),
	('Notepad 4', ('-ns',), ('-ro', '-ns')),
	('EmEditor', ('-nr', '-sp'), ('-nr', '-sp', '-r')),
	('Ecode', ('--zen-mode',), ('--zen-mode', '--read-only')),
	('Royi Text Editor', (), ('--read-only',)),
	('Nano Anvil', (), ('--read-only',)),
	('Token', ('--new-window', '--single-file'), ('--new-window', '--single-file', '--read-only')),
	('Fulgur', (), ('--read-only',)),
	('Slate', (), ('--read-only',)),
	('FastPad', ('--new-window',), ('--new-window', '--read-only')),
	('Editpad', ('--new-instance', '--single-file'), ('--new-instance', '--single-file', '--read-only')),
)
SETTINGS = 'AppSettings.yaml'
MANUAL = 'Manual configuration'


def prepare_launch(configuration, file_path):
	_check_text(file_path)
	if not isinstance(configuration, Mapping) or 'executable' not in configuration:
		raise ValueError('No valid program is configured.')
	executable = configuration['executable']
	arguments = configuration.get('arguments')
	_check_text(executable)
	if not isinstance(arguments, list):
		raise ValueError('Arguments must be a list of strings.')
	if os.path.splitext(executable)[1].lower() != '.exe':
		raise ValueError('Choose an .exe file.')
	result = {'args': [executable, *arguments, file_path], 'shell': False}
	_check_argv(result['args'])
	return result


def _load_settings():
	settings = load_settings(SETTINGS, default={})
	if not isinstance(settings, dict):
		raise ValueError('AppSettings.yaml must contain a mapping.')
	return settings


def _prefill(configuration):
	if not isinstance(configuration, Mapping):
		return '', ''
	executable = configuration.get('executable', '')
	arguments = configuration.get('arguments', [])
	if not isinstance(executable, str):
		executable = ''
	if not isinstance(arguments, list) or any(not isinstance(arg, str) for arg in arguments):
		arguments = []
	return executable, list2cmdline(arguments)


def configure(role):
	action = 'set'
	try:
		executable, argument_line = _prefill(_load_settings().get(role))
		clear_option = 'Clear %s' % role
		options = [preset[0] for preset in PRESETS] + [MANUAL, clear_option]
		choice = show_quicksearch(lambda query: (
			QuicksearchItem(option) for option in options
			if query.casefold() in option.casefold()
		))
		if not choice or choice[1] not in options:
			return
		selection = choice[1]
		if selection == clear_option:
			action = 'clear'
			with settings_resource(SETTINGS).lock:
				settings = dict(_load_settings())
				if settings.get(role) is not None:
					settings[role] = None
					save_settings(SETTINGS, settings)
			show_status_message('Text %s cleared.' % role, timeout_secs=3)
			return
		executable = show_file_open_dialog(
			'Set text %s' % role, executable, 'Applications (*.exe)'
		)
		if not executable:
			return
		if selection == MANUAL:
			argument_line, accepted = show_prompt('Arguments:', argument_line)
			if not accepted:
				return
			arguments = parse_arguments(argument_line)
		else:
			preset = next(preset for preset in PRESETS if preset[0] == selection)
			arguments = list(preset[1 if role == 'editor' else 2])
		configuration = {'executable': executable, 'arguments': arguments}
		prepare_launch(configuration, '')
		with settings_resource(SETTINGS).lock:
			settings = dict(_load_settings())
			settings[role] = configuration
			save_settings(SETTINGS, settings)
	except (OSError, ValueError, TypeError) as error:
		show_alert('Could not %s text %s: %s' % (action, role, error))
		return
	show_status_message('Text %s saved.' % role, timeout_secs=3)
	return configuration


def open_file(url, role):
	if not url:
		show_alert('No file is selected!')
		return
	try:
		url = resolve(url)
		scheme = splitscheme(url)[0]
		if scheme != 'file://':
			raise ValueError('Opening %s files in a text %s is not supported.' % (scheme, role))
		file_path = as_human_readable(url)
		if not os.path.isfile(file_path):
			raise ValueError('Choose an existing file, not a folder.')
		configuration = _load_settings().get(role)
		if not configuration:
			show_alert('No text %s was set. Use "Set text %s" in Command Center '
				'to define a text %s.' % (role, role, role))
			return
		kwargs = prepare_launch(configuration, file_path)
		Popen(**kwargs)
		return True
	except (OSError, ValueError, TypeError) as error:
		show_alert('Could not open file in text %s: %s\n'
			'Use "Set text %s" in Command Center to check its configuration.' % (role, error, role))