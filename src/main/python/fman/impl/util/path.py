from os.path import splitdrive, normpath, expanduser, realpath
from pathlib import PurePosixPath

import re

def make_absolute(file_path, cwd):
	if normpath(file_path) == '.':
		return cwd
	file_path = expanduser(file_path)
	file_path = _add_backslash_to_drive_if_missing(file_path)
	return realpath(file_path)

def _add_backslash_to_drive_if_missing(file_path): # Copied from Core plugin
	"""
	Normalize "C:" -> "C:\". Required for some path functions on Windows.
	"""
	if file_path:
		drive_or_unc, path = splitdrive(file_path)
		is_drive = drive_or_unc.endswith(':')
		if is_drive and file_path == drive_or_unc:
			return file_path + '\\'
	return file_path

def parent(path): # Copied from Core plugin
	if path == '/':
		return ''
	result = str(PurePosixPath(path).parent) if path else ''
	return '' if result == '.' else result

# The part '..' cannot leave: a UNC share, a drive or a leading '/'.
_ROOT = re.compile(r'(?://[^/]+(?:/[^/]+)?|[A-Za-z]:(?=/|$))?/?')

def normalize(path_):
	"""Resolve '.', '..' and repeated '/' lexically, as Windows does
	(GetFullPathNameW): '..' stops at a root, `C:`, `//server/share` or '/'.
	Without a root a leading '..' stays; there is no current folder here."""
	# Resolve a/./b and a//b; a leading '//' (UNC) is kept:
	path_ = str(PurePosixPath(path_))
	root = _ROOT.match(path_).group(0)
	segments = []
	for segment in path_[len(root):].split('/'):
		if segment in ('', '.'):
			continue
		if segment != '..':
			segments.append(segment)
		elif segments and segments[-1] != '..':
			segments.pop()
		elif not root:
			segments.append('..')
	return (root + '/'.join(segments)).rstrip('/')