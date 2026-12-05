"""The native item table module `_items` (Done/FSPaneArch003.md); there is no Python fallback.

Source: src/main/rust/items. The frozen application ships the module in its
`_internal` folder; a repository checkout keeps it at
src/main/rust/items/_items.pyd (Git LFS), paired with its sources by
items.sha256 and checked by build.py.
"""

import importlib.machinery
import importlib.util
import sys
from pathlib import Path

_LFS_POINTER_PREFIX = b'version https://git-lfs.github.com/spec/v1'


def _candidates():
	if getattr(sys, 'frozen', False):
		return [Path(sys._MEIPASS) / '_items.pyd']
	return [Path(__file__).resolve().parents[3] / 'rust' / 'items' / '_items.pyd']


def _load():
	candidates = _candidates()
	for path in candidates:
		if not path.is_file():
			continue
		with open(path, 'rb') as handle:
			if handle.read(len(_LFS_POINTER_PREFIX)) == _LFS_POINTER_PREFIX:
				raise ImportError('%s is a Git LFS pointer, not the module: run `git lfs pull`.' % path)
		loader = importlib.machinery.ExtensionFileLoader('_items', str(path))
		spec = importlib.util.spec_from_file_location('_items', str(path), loader=loader)
		module = importlib.util.module_from_spec(spec)
		loader.exec_module(module)
		return module
	raise ImportError(
		'Native item table module _items.pyd not found (looked in %s). '
		'Run `git lfs pull`; see src/main/rust/items/README.md.' % ', '.join(map(str, candidates)))


_items = _load()
