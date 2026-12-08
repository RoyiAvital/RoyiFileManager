from copy import deepcopy
from favorites import AddCurrentFolderToFavorites, RemoveFromFavorites, \
	RenameFavorite, ShowFavorites, get_favorite_items
from favorites.store import AddResult, DEFAULT_MAX_FAVORITES, Favorite, \
	FavoritesStore
from fman import YES
from fman.impl.plugins.plugin import _get_command_name
from threading import Thread
from unittest import TestCase
from unittest.mock import Mock, patch

import favorites


class FavoritesStoreTest(TestCase):
	def test_adds_new_favorite_at_top_with_default_name(self):
		store = FavoritesStore.load({'favorites': [
			{'name': 'Old', 'url': 'file:///C:/Old'}
		]}, windows=True)

		store.add('file:///D:/Projects/')

		self.assertEqual(
			(
				Favorite('Projects', 'file:///D:/Projects'),
				Favorite('Old', 'file:///C:/Old')
			),
			store.favorites
		)

	def test_existing_favorite_moves_to_top_without_changing_name(self):
		store = FavoritesStore.load({'favorites': [
			{'name': 'Keep this name', 'url': 'file:///D:/Projects'},
			{'name': 'Other', 'url': 'file:///C:/Other'}
		]}, windows=True)

		result = store.add('file:///d:/projects/', 'Ignored replacement')

		self.assertEqual(2, len(store.favorites))
		self.assertEqual('Keep this name', store.favorites[0].name)
		self.assertEqual(store.favorites[0], result.favorite)
		self.assertIsNone(result.evicted)

	def test_non_file_identity_remains_case_sensitive(self):
		store = FavoritesStore(windows=True)
		store.add('example://Folder', 'Upper')
		store.add('example://folder', 'Lower')

		self.assertEqual(2, len(store.favorites))

	def test_file_identity_ignores_case_but_not_unicode_folding(self):
		store = FavoritesStore(windows=True)
		store.add('file:///C:/Stra\u00dfe', 'Sharp s')
		store.add('file:///C:/strasse', 'Double s')
		store.add('file:///c:/STRASSE', 'Upper')
		store.add('file:///C:/\u00c4rger', 'Umlaut')
		store.add('file:///C:/\u00e4rger', 'Lower umlaut')

		self.assertEqual(['Umlaut', 'Double s', 'Sharp s'], [favorite.name for favorite in store.favorites])
		self.assertEqual('file:///C:/strasse', store.favorites[1].url)

	def test_drive_root_uses_human_readable_name(self):
		store = FavoritesStore(windows=True)

		store.add('file:///C:/')

		self.assertEqual('C:\\', store.favorites[0].name)

	def test_a_search_address_is_kept_as_written_and_a_numbered_result_is_invalid(self):
		# Done/FSPaneArch007.md, part 3: normalize would read "https?://x" as a path.
		address = 'search://C:\\src > rg(mode:regex) https?://x/../y'
		store = FavoritesStore.load({'favorites': [{'name': 'Old', 'url': 'view://3'}]}, windows=True)
		store.add(address)
		self.assertEqual((Favorite('C:\\src > rg(mode:regex) https?://x/../y', address),), store.favorites)
		self.assertEqual(1, store.invalid_count)
		self.assertTrue(store.contains(address))
		self.assertFalse(store.contains(address.lower()))
		with self.assertRaises(ValueError):
			store.add('view://4')

	def test_remove_and_rename_preserve_remaining_order(self):
		store = FavoritesStore.load({'favorites': [
			{'name': 'A', 'url': 'file:///C:/A'},
			{'name': 'B', 'url': 'file:///C:/B'},
			{'name': 'C', 'url': 'file:///C:/C'}
		]}, windows=True)

		self.assertTrue(store.rename('file:///c:/b', 'Renamed'))
		self.assertEqual('A', store.favorites[0].name)
		self.assertEqual('Renamed', store.favorites[1].name)
		self.assertEqual('C', store.favorites[2].name)
		self.assertEqual('A', store.remove('file:///c:/a').name)
		self.assertEqual(['Renamed', 'C'], [f.name for f in store.favorites])

	def test_invalid_entries_and_settings_fall_back(self):
		store = FavoritesStore.load({
			'favorites': [
				{'name': 'Valid', 'url': 'file:///C:/Valid'},
				{'name': '', 'url': 'file:///C:/Blank'},
				{'name': 'Missing URL'},
				'not a mapping'
			],
			'max_favorites': True
		}, windows=True)

		self.assertEqual((Favorite('Valid', 'file:///C:/Valid'),), store.favorites)
		self.assertEqual(DEFAULT_MAX_FAVORITES, store.max_favorites)
		self.assertEqual(4, store.invalid_count)

	def test_limit_discards_entries_below_cap_and_evicts_bottom(self):
		store = FavoritesStore.load({
			'favorites': [
				{'name': 'A', 'url': 'file:///C:/A'},
				{'name': 'B', 'url': 'file:///C:/B'},
				{'name': 'C', 'url': 'file:///C:/C'}
			],
			'max_favorites': 2
		}, windows=True)

		self.assertEqual(['A', 'B'], [f.name for f in store.favorites])
		self.assertEqual(1, store.invalid_count)
		self.assertTrue(store.would_evict('file:///C:/D'))
		self.assertEqual(
			AddResult(
				Favorite('D', 'file:///C:/D'),
				Favorite('B', 'file:///C:/B')
			),
			store.add('file:///C:/D')
		)
		self.assertEqual(['D', 'A'], [f.name for f in store.favorites])

	def test_to_json_returns_independent_round_trip_data(self):
		store = FavoritesStore(windows=True)
		store.add('file:///C:/A', 'A')

		data = store.to_json()
		data['favorites'][0]['name'] = 'Changed'

		self.assertEqual('A', store.favorites[0].name)
		self.assertEqual(
			store.to_json(), FavoritesStore.load(store.to_json(), windows=True).to_json()
		)

	def test_usage_is_recorded_kept_and_round_tripped(self):
		from favorites.store import NO_USAGE, Usage
		store = FavoritesStore.load({'favorites': [
			{'name': 'Old', 'url': 'file:///C:/Old'},
			{'name': 'Bad', 'url': 'file:///C:/Bad', 'added': 'yesterday', 'count': -2},
		]}, windows=True)
		self.assertEqual(0, store.invalid_count)
		self.assertEqual((NO_USAGE, NO_USAGE), store.usages)
		store.add('file:///C:/New', when='2026-10-05T10:00:00+03:00')
		self.assertTrue(store.record_open('file:///c:/new', when='2026-10-05T11:00:00+03:00'))
		self.assertTrue(store.record_open('file:///C:/New', when='2026-10-05T12:00:00+03:00'))
		self.assertFalse(store.record_open('file:///C:/Missing'))
		store.rename('file:///C:/New', 'Renamed')
		usage = Usage('2026-10-05T10:00:00+03:00', '2026-10-05T12:00:00+03:00', 2)
		self.assertEqual(usage, store.usages[0])
		store.add('file:///C:/Old', when='2026-10-06T09:00:00+03:00')
		self.assertEqual(Usage('2026-10-06T09:00:00+03:00', None, 0), store.usages[0])
		reloaded = FavoritesStore.load(store.to_json(), windows=True)
		self.assertEqual(store.usages, reloaded.usages)
		self.assertNotIn('count', store.to_json()['favorites'][2])
		reloaded.remove('file:///C:/New')
		self.assertEqual(2, len(reloaded.usages))

	def test_eviction_drops_usage(self):
		store = FavoritesStore(max_favorites=1, windows=True)
		store.add('file:///C:/A', when='2026-10-05T10:00:00')
		store.record_open('file:///C:/A')
		store.add('file:///C:/B', when='2026-10-05T11:00:00')
		store.add('file:///C:/A', when='2026-10-05T12:00:00')
		self.assertEqual(0, store.usages[0].count)


class FavoriteItemsTest(TestCase):
	def setUp(self):
		self.favorites = (
			Favorite('Projects', 'file:///D:/Work'),
			Favorite('Archive', 'file:///D:/Projects/Archive')
		)

	def test_empty_query_preserves_order(self):
		self.assertEqual(
			['Projects', 'Archive'],
			[item.title for item in get_favorite_items(self.favorites, '')]
		)

	def test_name_match_ranks_before_path_match(self):
		items = get_favorite_items(self.favorites, 'pro')

		self.assertEqual(['Projects', 'Archive'], [item.title for item in items])
		self.assertEqual([0, 1, 2], items[0].highlight)
		self.assertEqual([], items[1].highlight)

	def test_mixed_case_path_query_is_case_insensitive(self):
		items = get_favorite_items(self.favorites, 'D:\\Pro')

		self.assertEqual(['Archive'], [item.title for item in items])
		self.assertEqual([], items[0].highlight)


class FavoriteCommandTest(TestCase):
	def setUp(self):
		super().setUp()
		from fman.ui import UiOwner
		owner = patch.object(favorites.FavoritesController, 'owner', UiOwner())
		owner.start()
		self.addCleanup(owner.stop)
		favorites._invalid_entries_reported = False

	def test_command_names_are_registered_from_class_names(self):
		self.assertEqual({
			'add_current_folder_to_favorites', 'show_favorites',
			'remove_from_favorites', 'rename_favorite'
		}, {
			_get_command_name(command) for command in (
				AddCurrentFolderToFavorites, ShowFavorites,
				RemoveFromFavorites, RenameFavorite
			)
		})
		self.assertEqual(
			('Open favorites manager', 'Favorites Manager', 'Favorites', 'Show favorites', 'Bookmarks'),
			ShowFavorites.aliases
		)

	@patch('favorites.show_status_message')
	@patch('favorites.save_json')
	def test_add_refuses_null_location(
		self, save_json_mock, show_status_message_mock
	):
		pane = Mock()
		pane.get_path.return_value = 'null://'

		AddCurrentFolderToFavorites(pane)()

		save_json_mock.assert_not_called()
		show_status_message_mock.assert_called_once()

	@patch('favorites.show_status_message')
	@patch('favorites.save_json')
	@patch('favorites.load_json', return_value={
		'favorites': [], 'max_favorites': 200
	})
	def test_add_current_folder_saves_favorite(
		self, load_json_mock, save_json_mock, show_status_message_mock
	):
		pane = Mock()
		pane.get_path.return_value = 'file:///D:/Projects'
		pane.get_file_under_cursor.return_value = 'file:///D:/Projects/report.txt'
		pane.get_selected_files.return_value = ['file:///D:/Projects/report.txt']

		AddCurrentFolderToFavorites(pane)()

		pane.get_file_under_cursor.assert_not_called()
		pane.get_selected_files.assert_not_called()
		self.assertEqual(
			'file:///D:/Projects',
			save_json_mock.call_args.args[1]['favorites'][0]['url']
		)
		show_status_message_mock.assert_called_once_with(
			'Added Projects to favorites.', timeout_secs=3
		)

	@patch('favorites.show_status_message')
	@patch('favorites.save_json')
	@patch('favorites.load_json', return_value={'favorites': [], 'max_favorites': 200})
	def test_a_search_result_is_added_as_its_address(self, load_json_mock, save_json_mock, status):
		pane = Mock()
		pane.get_path.return_value = 'view://5'
		for address in ('search://C:\\src > fd *.cpp', ValueError('This search result has no address: ...')):
			with self.subTest(address=address), patch('favorites.query', side_effect=[address]) as query:
				save_json_mock.reset_mock()
				status.reset_mock()
				AddCurrentFolderToFavorites(pane)()
				# Through the public file system API: the view file system's `address`.
				query.assert_called_once_with('view://5', 'address')
				if isinstance(address, str):
					self.assertEqual(address, save_json_mock.call_args.args[1]['favorites'][0]['url'])
				else:
					save_json_mock.assert_not_called()
					self.assertIn('no address', status.call_args.args[0])

	@patch('favorites.show_manager')
	def test_show_routes_to_manager_and_preserves_query(self, open_manager):
		pane = Mock()
		ShowFavorites(pane)('projects')
		open_manager.assert_called_once_with(pane, 'projects')
		pane.run_command.assert_not_called()

	@patch('favorites.show_manager')
	def test_show_opens_manager_without_requiring_bookmarks(self, open_manager):
		pane = Mock()
		ShowFavorites(pane)()
		open_manager.assert_called_once_with(pane, '')

	def test_legacy_commands_are_hidden_but_callable(self):
		self.assertIn('Show favorites', ShowFavorites.aliases)
		for command in (RemoveFromFavorites, RenameFavorite):
			self.assertFalse(command(Mock()).is_visible())
			self.assertTrue(callable(command(Mock())))

	@patch('favorites.show_status_message')
	@patch('favorites.show_alert', return_value=YES)
	@patch('favorites.save_json')
	@patch('favorites.load_json', return_value={
		'favorites': [{'name': 'Old', 'url': 'file:///C:/Old'}],
		'max_favorites': 1
	})
	def test_add_at_limit_confirms_and_evicts_oldest(
		self, load_json_mock, save_json_mock, show_alert_mock,
		show_status_message_mock
	):
		pane = Mock()
		pane.get_path.return_value = 'file:///C:/New'

		AddCurrentFolderToFavorites(pane)()

		show_alert_mock.assert_called_once()
		saved = save_json_mock.call_args.args[1]['favorites']
		self.assertEqual([('New', 'file:///C:/New')], [(entry['name'], entry['url']) for entry in saved])
		self.assertIn('added', saved[0])

	@patch('favorites.show_status_message')
	@patch('favorites.show_alert', return_value=YES)
	@patch('favorites.save_json')
	@patch('favorites.load_json')
	def test_remove_current_favorite_after_confirmation(
		self, load_json_mock, save_json_mock, show_alert_mock,
		show_status_message_mock
	):
		url = 'file:///C:/Current'
		load_json_mock.return_value = {
			'favorites': [{'name': 'Current', 'url': url}]
		}
		pane = Mock()
		pane.get_path.return_value = url

		RemoveFromFavorites(pane)()

		show_alert_mock.assert_called_once()
		self.assertEqual([], save_json_mock.call_args.args[1]['favorites'])

	@patch('favorites.show_status_message')
	@patch('favorites.show_alert', return_value=YES)
	@patch('favorites.show_quicksearch')
	@patch('favorites.save_json')
	@patch('favorites.load_json')
	def test_remove_chosen_favorite_when_current_is_not_favorite(
		self, load_json_mock, save_json_mock, show_quicksearch_mock,
		show_alert_mock, show_status_message_mock
	):
		url = 'file:///C:/Saved'
		load_json_mock.return_value = {
			'favorites': [{'name': 'Saved', 'url': url}]
		}
		show_quicksearch_mock.return_value = '', url
		pane = Mock()
		pane.get_path.return_value = 'file:///C:/Other'

		RemoveFromFavorites(pane)()

		self.assertEqual([], save_json_mock.call_args.args[1]['favorites'])

	@patch('favorites.show_prompt', return_value=('   ', True))
	@patch('favorites.show_quicksearch')
	@patch('favorites.save_json')
	@patch('favorites.load_json')
	def test_rename_ignores_blank_name(
		self, load_json_mock, save_json_mock, show_quicksearch_mock,
		show_prompt_mock
	):
		url = 'file:///C:/Current'
		load_json_mock.return_value = {
			'favorites': [{'name': 'Current', 'url': url}]
		}
		show_quicksearch_mock.return_value = '', url

		RenameFavorite(Mock())()

		save_json_mock.assert_not_called()

	@patch('favorites.show_prompt', return_value=('Changed', False))
	@patch('favorites.show_quicksearch')
	@patch('favorites.save_json')
	@patch('favorites.load_json')
	def test_rename_cancel_makes_no_change(
		self, load_json_mock, save_json_mock, show_quicksearch_mock,
		show_prompt_mock
	):
		url = 'file:///C:/Current'
		load_json_mock.return_value = {
			'favorites': [{'name': 'Current', 'url': url}]
		}
		show_quicksearch_mock.return_value = '', url

		RenameFavorite(Mock())()

		save_json_mock.assert_not_called()

	@patch('favorites.show_status_message')
	def test_invalid_entries_are_reported_once_per_session(
		self, show_status_message_mock
	):
		favorites._report_invalid_entries(2)
		favorites._report_invalid_entries(2)

		show_status_message_mock.assert_called_once_with(
			'Ignored 2 invalid or excess favorite entries.', timeout_secs=4
		)

	@patch('favorites.show_status_message')
	def test_concurrent_adds_preserve_both_updates(self, show_status_message_mock):
		state = {'favorites': [], 'max_favorites': 200}

		def load(*args, **kwargs):
			return deepcopy(state)

		def save(name, value):
			state.clear()
			state.update(deepcopy(value))

		left_pane = Mock()
		left_pane.get_path.return_value = 'file:///C:/Left'
		right_pane = Mock()
		right_pane.get_path.return_value = 'file:///C:/Right'
		with patch('favorites.load_json', side_effect=load), \
				patch('favorites.save_json', side_effect=save):
			threads = [
				Thread(target=AddCurrentFolderToFavorites(pane))
				for pane in (left_pane, right_pane)
			]
			for thread in threads:
				thread.start()
			for thread in threads:
				thread.join()

		self.assertEqual(
			{'file:///C:/Left', 'file:///C:/Right'},
			{favorite['url'] for favorite in state['favorites']}
		)

	@patch('favorites.show_status_message')
	def test_add_during_remove_confirmation_preserves_both_updates(
		self, show_status_message_mock
	):
		remove_url = 'file:///C:/Remove'
		keep_url = 'file:///C:/Keep'
		add_url = 'file:///C:/Added'
		state = {
			'favorites': [
				{'name': 'Remove', 'url': remove_url},
				{'name': 'Keep', 'url': keep_url}
			],
			'max_favorites': 200
		}

		def load(*args, **kwargs):
			return deepcopy(state)

		def save(name, value):
			state.clear()
			state.update(deepcopy(value))

		add_pane = Mock()
		add_pane.get_path.return_value = add_url

		def confirm(*args):
			thread = Thread(target=AddCurrentFolderToFavorites(add_pane))
			thread.start()
			thread.join()
			return YES

		remove_pane = Mock()
		remove_pane.get_path.return_value = remove_url
		with patch('favorites.load_json', side_effect=load), \
				patch('favorites.save_json', side_effect=save), \
				patch('favorites.show_alert', side_effect=confirm):
			RemoveFromFavorites(remove_pane)()

		self.assertEqual(
			{add_url, keep_url},
			{favorite['url'] for favorite in state['favorites']}
		)


class FavoritesManagerLogicTest(TestCase):
	def test_projection_shows_usage_and_keeps_added_order(self):
		from datetime import datetime
		from favorites.store import NO_USAGE, Usage
		from favorites.ui import project
		records = (Favorite('Zulu', 'file:///C:/A'), Favorite('Alpha', 'file:///C:/Z'))
		usages = (Usage('2026-10-05T10:00:00', '2026-10-05T11:30:00', 3), NO_USAGE)
		items = project(records, usages)
		self.assertEqual(['Zulu', 'Alpha'], [item.title for item in items])
		opened = datetime.fromisoformat('2026-10-05T11:30:00').timestamp()
		self.assertEqual((('Added', 2, '2026-10-05 10:00'), ('Last opened', opened, '2026-10-05 11:30'),
			('Opened', 3, '3')), items[0].metadata)
		self.assertEqual((('Added', 1, ''), ('Last opened', None, ''), ('Opened', 0, '0')), items[1].metadata)
		self.assertEqual(items[1].metadata, project(records)[1].metadata)
		self.assertEqual('Zulu', records[0].name)

	def test_mutation_revalidates_captured_records_and_publishes_once(self):
		from favorites.ui import mutate
		from fman.impl.ui import UiOwner
		captured = (Favorite('Old', 'file:///C:/Old'), Favorite('Keep', 'file:///C:/Keep'))
		state = {'favorites': [
			{'name': 'Changed', 'url': captured[0].url},
			captured[1]._asdict(), {'name': 'Added', 'url': 'file:///C:/Added'}
		]}
		with patch('favorites.load_json', return_value=state), \
				patch('favorites.save_json') as save, \
				patch.object(favorites._resource, 'publish') as publish:
			self.assertEqual(('Old',), mutate(captured, None, UiOwner()))
			self.assertEqual(['Changed', 'Added'], [entry['name'] for entry in save.call_args.args[1]['favorites']])
			publish.assert_called_once()
		self.assertEqual(3, len(state['favorites']))

	def test_save_failure_does_not_publish_or_mutate_cached_data(self):
		from favorites.ui import mutate
		from fman.impl.ui import UiOwner
		record = Favorite('Keep', 'file:///C:/Keep')
		state = {'favorites': [record._asdict()]}
		with patch('favorites.load_json', return_value=state), \
				patch('favorites.save_json', side_effect=OSError('disk full')), \
				patch.object(favorites._resource, 'publish') as publish:
			with self.assertRaises(OSError):
				mutate((record,), None, UiOwner())
			publish.assert_not_called()
		self.assertEqual([record._asdict()], state['favorites'])

	def test_closed_or_unloaded_actions_do_not_write(self):
		from favorites.ui import mutate
		from fman.impl.ui import UiOwner
		owner = UiOwner()
		with patch('favorites.save_json') as save:
			mutate((), None, owner, lambda: False)
			owner.invalidate()
			mutate((), None, owner)
			save.assert_not_called()