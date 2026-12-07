"""Contents for the Search Strip (Done/FSPaneArch005.md): `rg` as a generator of views.

The Search Files form (search_files) stays as it is, an example of the UI
Elements on the public API; this package adapts its engine to generated views
through host internals.
"""

from fman import DirectoryPaneCommand
from fman.impl.plugins.plugin import PluginService
from fman.impl.views import register_generator, unregister_generator
from search_contents.generator import GENERATOR


class SearchContentsService(PluginService):
	def start(self):
		register_generator(GENERATOR)

	def dispose(self):
		unregister_generator(GENERATOR)


class SearchContents(DirectoryPaneCommand):
	category = 'Search'
	aliases = ('Search files (rg)', 'Search files content (rg)', 'Search text in files (rg)', 'Grep (rg)')

	def __call__(self):
		self.pane._widget.open_search_strip('contents', self.pane)
