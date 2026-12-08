from fman import ApplicationCommand, DirectoryPane, DirectoryPaneCommand
from fman.impl.plugins.command_registry import ApplicationCommandRegistry, \
	PaneCommandRegistry
from unittest import TestCase
from unittest.mock import Mock, patch

class FileCommand(DirectoryPaneCommand):
	category = ' File '

class InheritedFileCommand(FileCommand):
	pass

class PlainCommand(DirectoryPaneCommand):
	pass

class BadCategoryCommand(DirectoryPaneCommand):
	category = ('File',)

class SettingsCommand(ApplicationCommand):
	category = 'Settings'

class PlainApplicationCommand(ApplicationCommand):
	pass

class CommandCategoryTest(TestCase):
	def test_pane_registry(self):
		registry = PaneCommandRegistry(Mock(), Mock())
		for name, cls in (('file', FileCommand), ('inherited', InheritedFileCommand),
				('plain', PlainCommand), ('bad', BadCategoryCommand)):
			registry.register_command(name, cls)
		self.assertEqual('File', registry.get_command_category('file'))
		self.assertEqual('File', registry.get_command_category('inherited'))
		self.assertEqual('', registry.get_command_category('plain'))
		self.assertEqual('', registry.get_command_category('bad'))
		pane = DirectoryPane(Mock(), None, registry)
		self.assertEqual('File', pane.get_command_category('file'))
	def test_application_registry(self):
		registry = ApplicationCommandRegistry(Mock(), Mock(), Mock())
		registry.register_command('settings', SettingsCommand)
		registry.register_command('plain', PlainApplicationCommand)
		self.assertEqual('Settings', registry.get_command_category('settings'))
		self.assertEqual('', registry.get_command_category('plain'))
	def test_public_application_accessor(self):
		import fman
		support = Mock()
		support.get_application_command_category.return_value = 'Settings'
		with patch('fman._get_plugin_support', return_value=support):
			self.assertEqual('Settings', fman.get_application_command_category('settings'))
		support.get_application_command_category.assert_called_once_with('settings')

class OrderedKeysTest(TestCase):
	"""Go Up, Open, Back and Forward run in the order pressed (Done/FSPaneArch007.md, part 1)."""
	def setUp(self):
		from threading import Event, get_ident
		self.ran, self.release, self.stamp = [], Event(), 0
		test = self
		class Key(DirectoryPaneCommand):
			_ordered = True
			def __call__(self, name, inner=None):
				test.ran.append((name, get_ident()))
				if name == 'first':
					test.release.wait(5)
				if inner:
					self.pane.run_command('key', {'name': inner})
		widget = Mock()
		widget.navigation_stamp.side_effect = lambda: self.stamp
		self.registry = PaneCommandRegistry(Mock(), Mock())
		self.registry.register_command('key', Key)
		self.pane = DirectoryPane(Mock(), widget, self.registry)
	def wait_ran(self, count):
		from time import monotonic, sleep
		deadline = monotonic() + 5
		while len(self.ran) < count:
			if monotonic() > deadline:
				self.fail('Ran %r' % self.ran)
			sleep(.005)
	def test_keys_run_one_at_a_time_in_dispatch_order_on_one_thread(self):
		for name in ('first', 'second', 'third'):
			self.pane.run_command('key', {'name': name})
		self.wait_ran(1)
		self.assertEqual(['first'], [name for name, thread in self.ran])
		self.release.set()
		self.wait_ran(3)
		self.assertEqual(['first', 'second', 'third'], [name for name, thread in self.ran])
		self.assertEqual(1, len({thread for name, thread in self.ran}))
	def test_a_key_called_by_a_key_runs_inline(self):
		self.release.set()
		self.pane.run_command('key', {'name': 'outer', 'inner': 'inner'})
		self.wait_ran(2)
		self.assertEqual(['outer', 'inner'], [name for name, thread in self.ran])
	def test_a_navigation_from_outside_drops_the_keys_pressed_before_it(self):
		self.pane.run_command('key', {'name': 'first'})
		self.pane.run_command('key', {'name': 'stale'})
		self.wait_ran(1)
		# Go To or Favorites navigated meanwhile.
		self.stamp += 1
		self.pane.run_command('key', {'name': 'later'})
		self.release.set()
		self.wait_ran(2)
		from time import sleep
		sleep(.05)
		self.assertEqual(['first', 'later'], [name for name, thread in self.ran])
