from os.path import dirname, isdir, pardir, join

import os

def get_resource(rel_path):
	resources_dir = join(dirname(__file__), pardir, pardir, 'resources')
	return join(resources_dir, *rel_path.split('/'))

def use_windows_fonts():
	"""Qt's offscreen platform reads fonts from QT_QPA_FONTDIR, not from Windows: without
	it, text measures unlike in the application. As build.py test does; call before
	creating the QApplication."""
	if os.environ.get('QT_QPA_PLATFORM') == 'offscreen' and 'QT_QPA_FONTDIR' not in os.environ:
		fonts = join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
		if isdir(fonts):
			os.environ['QT_QPA_FONTDIR'] = fonts