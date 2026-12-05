from fman.impl.journal import ALL, ENTRY, GONE, LOCATION, Journal, concerns
from unittest import TestCase


class JournalTest(TestCase):
	def test_touched_names_are_those_of_the_location_after_a_sequence(self):
		journal = Journal()
		journal.publish('added', 'file://C:/shown/a.txt')
		since = journal.sequence()
		journal.publish('changed', 'file://C:/shown/B.txt')
		journal.publish('moved', 'file://C:/shown/c', 'file://C:/other/d')
		journal.publish('moved', 'file://C:/other/e', 'file://C:/shown/f')
		journal.publish('added', 'file://C:/shown/sub/deep.txt')
		journal.publish('removed', 'file://C:/showncase/x')
		self.assertEqual(frozenset({'B.txt', 'c', 'f'}), journal.touched('file://C:/shown', since))
		# Case-insensitive: a case variant of the location sees the same names.
		self.assertEqual(frozenset({'B.txt', 'c', 'f'}), journal.touched('file://c:/SHOWN', since))
		self.assertEqual(frozenset({'d', 'e'}), journal.touched('file://C:/other', since))
		self.assertEqual(frozenset(), journal.touched('file://C:/shown', journal.sequence()))

	def test_a_change_of_the_location_itself_or_above_touches_every_name(self):
		journal = Journal()
		for kind, url in (('changed', 'file://C:/shown'), ('removed', 'file://C:'), ('removed', 'file://'),
			('moved', 'file://C:/shown')):
			with self.subTest(kind=kind, url=url):
				since = journal.sequence()
				journal.publish(kind, url, 'file://C:/moved' if kind == 'moved' else None)
				self.assertIs(ALL, journal.touched('file://C:/shown', since))
		# A change of a folder above that keeps it, such as its attributes, does not.
		since = journal.sequence()
		journal.publish('changed', 'file://C:')
		self.assertEqual(frozenset(), journal.touched('file://C:/shown', since))

	def test_evicted_records_touch_every_name_of_the_folders_they_may_concern(self):
		journal = Journal(window=3)
		first = journal.sequence()
		for name in 'abcd':
			journal.publish('added', 'file://C:/shown/' + name)
		# Record 1 left the window: it named an entry of shown, so it may have removed shown/sub.
		self.assertIs(ALL, journal.touched('file://C:/shown', first))
		self.assertIs(ALL, journal.touched('file://C:/Shown/sub', first))
		self.assertEqual(frozenset(), journal.touched('file://C:/other', first))
		through, records = journal.records(first)
		self.assertEqual((4, None), (through, records))
		# A query since the highest evicted sequence is complete: records 2 to 4 are in the window.
		self.assertEqual(frozenset({'b', 'c', 'd'}), journal.touched('file://C:/shown', 1))
		through, records = journal.records(1)
		self.assertEqual((4, ['b', 'c', 'd']), (through, [record.url[-1] for record in records]))

	def test_beyond_the_remembered_folders_evicted_records_touch_every_location(self):
		from unittest.mock import patch
		with patch('fman.impl.journal.EVICTED_FOLDERS', 2):
			journal = Journal(window=1)
			for folder in ('a', 'b', 'c', 'd'):
				journal.publish('added', 'file://C:/%s/x' % folder)
		self.assertIs(ALL, journal.touched('file://C:/unrelated', 0))
		self.assertEqual(frozenset(), journal.touched('file://C:/unrelated', 3))
		with self.assertRaises(ValueError):
			Journal(window=0)

	def test_a_scheme_root_counts_as_the_location_before_its_own_parent(self):
		journal = Journal()
		for kind in ('changed', 'removed', 'added'):
			with self.subTest(kind=kind):
				since = journal.sequence()
				journal.publish(kind, 'virt://')
				self.assertIs(ALL, journal.touched('virt://', since))
		since = journal.sequence()
		journal.publish('added', 'virt://a')
		self.assertEqual(frozenset({'a'}), journal.touched('virt://', since))

	def test_how_a_record_concerns_a_location(self):
		journal = Journal()
		location = 'file://C:/Shown'
		def kind(*arguments):
			journal.publish(*arguments)
			record = journal.records(journal.sequence() - 1)[1][0]
			return concerns(record, location, location.lower())
		for arguments, expected in (
				(('added', 'file://C:/Shown/a'), ENTRY),
				(('changed', 'file://C:/Shown'), LOCATION),
				(('added', 'file://C:/shown'), LOCATION),
				(('removed', 'file://C:/Shown'), GONE),
				(('removed', 'file://C:'), GONE),
				# Leaving the location is exact; a case variant only reloads.
				(('removed', 'file://C:/shown'), LOCATION),
				(('moved', 'file://C:/Shown', 'file://C:/Kept'), GONE),
				(('moved', 'file://C:/x', 'file://C:/Shown'), LOCATION),
				(('moved', 'file://C:/Shown/a', 'file://C:/other/a'), ENTRY),
				(('moved', 'file://C:/other/a', 'file://C:/Shown/a'), ENTRY),
				(('changed', 'file://C:'), None),
				(('changed', 'file://C:/Shown/sub/a'), None),
				(('removed', 'file://C:/Shownext'), None),
				(('changed', 'zip://C:/Shown/a'), None)):
			with self.subTest(arguments=arguments):
				self.assertEqual(expected, kind(*arguments))
		# A scheme's root is never an entry of itself.
		root = 'everything-folders://'
		journal.publish('changed', root)
		record = journal.records(journal.sequence() - 1)[1][0]
		self.assertEqual(LOCATION, concerns(record, root, root))

	def test_subscribers_run_in_order_and_a_failing_one_never_stops_the_others(self):
		journal = Journal()
		class Unformattable(Exception):
			def __str__(self):
				raise KeyboardInterrupt()
		seen = []
		def failing(record):
			raise Unformattable()
		journal.subscribe(lambda record: seen.append(('first', record.sequence)))
		journal.subscribe(failing)
		journal.subscribe(lambda record: seen.append(('last', record.sequence)))
		with self.assertLogs('fman.impl.journal', 'WARNING'):
			failures = journal.publish('added', 'file://C:/a')
		self.assertEqual(['Notification failed (details unavailable).'], failures)
		self.assertEqual([('first', 1), ('last', 1)], seen)
		journal.unsubscribe(failing)
		journal.unsubscribe(failing)
		self.assertEqual([], journal.publish('added', 'file://C:/b'))
		# A bound method unsubscribes through a new bound method object.
		class Pane:
			def on_record(self, record):
				seen.append(('pane', record.sequence))
		pane = Pane()
		journal.subscribe(pane.on_record)
		journal.unsubscribe(pane.on_record)
		journal.publish('added', 'file://C:/c')
		self.assertNotIn(('pane', 3), seen)
