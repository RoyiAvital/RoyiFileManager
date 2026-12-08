"""Names for the Search Strip (Done/FSPaneArch005.md): `fd` as a generator of views.

The Find Files form (find_files) stays as it is, an example of the UI Elements;
this package adapts its engine to generated views through host internals.
"""

from fman import DirectoryPaneCommand, show_alert
from fman.impl.address import DEFAULTS
from fman.impl.plugins.plugin import PluginService
from fman.impl.views import MY_COMPUTER, Input, build_step, open_view, register_generator, root_of, \
	unregister_generator
from search_names.generator import GENERATOR


class SearchNamesService(PluginService):
	def start(self):
		register_generator(GENERATOR)

	def dispose(self):
		unregister_generator(GENERATOR)


class SearchNames(DirectoryPaneCommand):
	category = 'Search'
	aliases = ('Find files (fd)', 'Find files by name (fd)')

	def __call__(self):
		self.pane._widget.open_search_strip('names', self.pane)


class FlatView(DirectoryPaneCommand):
	category = 'Search'
	aliases = ('Flat view', 'Show the files of all subfolders')

	def __call__(self):
		try:
			root = root_of(self.pane.get_path())
		except (ValueError, FileNotFoundError) as error:
			show_alert(str(error))
			return
		if root == MY_COMPUTER:
			show_alert('Flat view needs a folder; this search result has rows from any folder.')
			return
		open_view(self.pane, flat_step(self.pane._widget._hidden_files_shown), Input(root))


def flat_step(hidden):
	"""Every file below a folder (Done/FSPaneArch007.md, part 2): no ignore file applies,
	and hidden entries are listed when the pane shows them (`hidden`). Its address is
	`C:\\src > fd(ignore:off)`, or with `hidden:on`."""
	return build_step('names', '', 'folder', dict(DEFAULTS['fd'], hidden=hidden, ignore=False))
