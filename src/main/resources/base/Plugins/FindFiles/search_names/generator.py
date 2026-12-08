"""Names for the Search Strip (Done/FSPaneArch005.md): `fd` into a generated view.

The arguments follow the Find Files form's (engine.arguments), from the strip's
options instead of the form's fields. The host's sink reads each row's metadata.
"""

from find_files.engine import CHUNK_BYTES, RECORD_BYTES, date_arguments, resolve_engine
from fman.impl.search_query import names_pattern

import os
import subprocess

COMMAND_UNITS = 24000


class NamesGenerator:
	kind = 'names'

	def run(self, request, sink):
		root, options = request.root, request.options
		if not os.path.isdir(root):
			raise ValueError('The folder is missing or cannot be read: ' + root)
		text = options.get('pattern', '')
		pattern, mode, sensitive, check = names_pattern(text, options.get('mode', 'glob'), options.get('case', 'smart'))
		child = sink.spawn(arguments(options, pattern, mode, sensitive), cwd=root)
		full_path = bool(options.get('full_path'))
		full = False
		def matching(relatives):
			if check is None:
				return relatives
			return [relative for relative in relatives if check.matches(
				os.path.join(root, relative) if full_path else relative.rsplit('\\', 1)[-1])]
		try:
			for files, folders in _blocks(child.stdout, sink):
				sink.check()
				if not sink.add_paths(matching(files)) or folders and not sink.add_paths(matching(folders), True):
					full = True
					break
		except BaseException:
			# Its output is no longer read: fd would wait on a full pipe, and finish() on fd.
			child.kill()
			raise
		finally:
			if full:
				child.kill()
			code, error = child.finish()
		sink.check()
		if code and not full:
			raise OSError(error or 'fd exited with code %d.' % code)
		if error:
			sink.warn(error.removeprefix('[fd error]:').strip())


def _blocks(stream, sink):
	"""fd's records, a pipe read at a time, as (files, folders): Windows paths relative
	to the root. Whole-block string operations keep the GIL free for the pane's paint."""
	pending = b''
	while chunk := stream.read(CHUNK_BYTES):
		data = pending + chunk if pending else chunk
		end = data.rfind(0)
		pending = data[end + 1:]
		if len(pending) > RECORD_BYTES:
			raise ValueError('fd output record exceeds its size limit.')
		if end >= 0:
			yield _relatives(data[:end], sink)
	if pending:
		raise ValueError('Incomplete fd output record.')


def _relatives(block, sink):
	text = block.decode('utf-8', errors='replace')
	if text.startswith('./'):
		text = text[2:]
	text = text.replace('\0./', '\0')
	# fd ends a folder with the path separator: the row is a folder before its metadata is read.
	stripped = text.replace('/\0', '\0').removesuffix('/')
	probe = ('\0' + stripped + '\0').replace('\\', '/')
	if ':' in text or '\0\0' in probe or '\0/' in probe or any(part in probe for part in _PARENT):
		raise ValueError('Invalid fd result path.')
	if len(stripped) == len(text):
		files, folders = stripped.replace('/', '\\').split('\0'), []
	else:
		files, folders = [], []
		for record in text.replace('/', '\\').split('\0'):
			if record.endswith('\\'):
				folders.append(record[:-1])
			else:
				files.append(record)
	if '\ufffd' in text:
		# fd prints an unpaired surrogate as U+FFFD: the name cannot be read exactly.
		readable = [[relative for relative in relatives if '\ufffd' not in relative] for relatives in (files, folders)]
		sink.skip('unreadable', len(files) + len(folders) - len(readable[0]) - len(readable[1]))
		files, folders = readable
	return files, folders


_PARENT = ('/../', '\0../', '/..\0', '\0..\0')


def arguments(options, pattern, mode, sensitive, binary=None):
	result = [binary or resolve_engine(), '--color=never', '--hyperlink=never', '--print0',
		'--strip-cwd-prefix=always', '--path-separator=/', '--show-errors',
		{'literal': '--fixed-strings', 'glob': '--glob', 'regex': '--regex'}[mode],
		'--hidden' if options.get('hidden') else '--no-hidden',
		'--follow' if options.get('links') else '--no-follow',
		'--case-sensitive' if sensitive else '--ignore-case']
	if options.get('ignore', True):
		result.extend(('--ignore-vcs', '--no-require-git'))
	else:
		# Off: no ignore file applies, .ignore and .fdignore neither (Done/FSPaneArch007.md).
		result.append('--no-ignore')
	if options.get('full_path'):
		result.append('--full-path')
	depth = options.get('depth') or (None if options.get('recursive', True) else 1)
	if depth is not None:
		result.append('--max-depth=%d' % depth)
	kind = options.get('type', 'f')
	if kind != 'all':
		result.extend('--type=' + letter for letter in kind)
	result.extend('--extension=' + value for value in options.get('ext', ()))
	result.extend('--exclude=' + value for value in options.get('exclude', ()))
	modified = options.get('modified')
	if modified is not None:
		if modified[0] == 'within':
			result.append('--changed-within=' + modified[1])
		elif modified[0] == 'before':
			result.append('--changed-before=' + modified[1])
		else:
			result.extend(date_arguments(modified[1], modified[2]))
	size = options.get('size')
	if size is not None:
		if size[0] is not None:
			result.append('--size=+%db' % size[0])
		if size[1] is not None:
			result.append('--size=-%db' % size[1])
	result.extend(('--', pattern))
	if len(subprocess.list2cmdline(result).encode('utf-16-le')) // 2 > COMMAND_UNITS:
		raise ValueError('The search command exceeds 24,000 UTF-16 units.')
	return result


GENERATOR = NamesGenerator()
