"""QuickView's videos (Done/QuickView006.md), against the downloaded clips of video_fixtures.

Run by `python build.py test-video`, never by `build.py test` or the GitHub workflows. Cases whose
clip needs a Microsoft Store extension skip, naming it, when Windows lacks the decoder; a skip is not
a pass for a release. Set VIDEO_TEST_RECYCLE_BIN=1 to include the cases that fill the Recycle Bin.
"""
from fman_integrationtest.test_qt import FilterBarIT, QtIT, _QtApp
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter, sleep
from unittest import TestCase
from unittest.mock import Mock, patch

import hashlib
import os
import shutil
import video_fixtures

PLAYABLE = ('bear-1280x720.mp4', 'bear_silent.mp4', 'bear-1280x720.ts', 'bear_rotate_90.mp4', 'bear-1280x720-hevc.mp4',
	'bear-vp9-opus.webm', 'bear-av1.mp4', 'Big_Buck_Bunny_1080_10s_1MB.mp4')


def setUpModule():
	_QtApp.start()


def tearDownModule():
	_QtApp.shutdown()


def sha256(path):
	return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def video_result(path, url=None):
	from fman.impl.quick_view_images import ImageRequest, load_video
	from fman.url import as_url
	return load_video(ImageRequest(1, url or as_url(path)), lambda: False, lambda url: url)


class VideoIT(QtIT):
	"""A VideoPreview in a shown host, with a focusable stand-in for the source pane."""
	files = None

	def setUp(self):
		self.temporary = TemporaryDirectory()
		self.addCleanup(self.temporary.cleanup)
		self.root = Path(self.temporary.name).resolve()
		def create():
			from fman.impl.quick_view_video import VideoPreview
			from PyQt5.QtWidgets import QLineEdit, QVBoxLayout, QWidget
			host = QWidget()
			host.resize(640, 420)
			source = QLineEdit(host)
			source._controller = Mock(handle_shortcut=Mock(return_value=False))
			view = VideoPreview(source, host, self.files)
			layout = QVBoxLayout(host)
			layout.addWidget(source)
			layout.addWidget(view, 1)
			host.show()
			return host, source, view
		self.host, self.source, self.view = self.run_in_app(create)
		self.addCleanup(self.run_in_app, self._dispose)

	def _dispose(self):
		self.view.close_player()
		self.host.close()
		self.host.deleteLater()

	def wait(self, predicate, timeout=10, message='Timed out'):
		deadline = monotonic() + timeout
		while monotonic() < deadline:
			if self.run_in_app(predicate):
				return
			sleep(.02)
		self.fail(message)

	def show(self, name, path=None, url=None):
		"""Opens a clip and waits for its paused first frame or its message; skips when the clip's Store
		extension is missing."""
		from fman.impl.quick_view_video import CODEC_MESSAGE
		path = path or video_fixtures.path(name)
		self.run_in_app(self.view.open, url or path_url(path), video_result(path, url))
		self.wait(lambda: self.paused_first_frame() or bool(self.view.canvas.message), message='No frame for ' + name)
		extension = video_fixtures.extension(name)
		if extension and self.run_in_app(lambda: self.view.canvas.message) == CODEC_MESSAGE:
			self.skipTest('%s needs %s' % (name, extension))

	def paused_first_frame(self):
		from PyQt5.QtMultimedia import QMediaPlayer
		player = self.view.player
		return player is not None and self.view.canvas.frame is not None and player.state() == QMediaPlayer.PausedState

	def state(self):
		from PyQt5.QtMultimedia import QMediaPlayer
		player = self.view.player
		return None if player is None else {QMediaPlayer.PlayingState: 'playing', QMediaPlayer.PausedState: 'paused',
			QMediaPlayer.StoppedState: 'stopped'}[player.state()]

	def play(self, beyond=600):
		self.run_in_app(self.view.action, 'play_pause')
		self.wait(lambda: self.state() == 'playing' and self.view.player.position() > beyond, message='Not playing')

	def frame_digest(self):
		image = self.run_in_app(self.view.canvas.still_image)
		return hashlib.sha1(image.constBits().asstring(image.sizeInBytes())).hexdigest()

	def painted_box(self):
		"""(width, height) of the painted picture: the canvas outside it is black."""
		def measure():
			image = self.view.canvas.grab().toImage()
			columns, rows = set(), set()
			for y in range(0, image.height(), 3):
				for x in range(0, image.width(), 3):
					if image.pixelColor(x, y).value() > 24:
						columns.add(x)
						rows.add(y)
			return (max(columns) - min(columns), max(rows) - min(rows)) if columns else (0, 0)
		return self.run_in_app(measure)


def path_url(path):
	from fman.url import as_url
	return as_url(path)


class ReleaseRuleTest(TestCase):
	"""MotherFileSystem releases an open file before a change to it or, for a removal or rename, to a
	folder above it; never for additions."""
	FILE = 'file://C:/Videos/Clip.mp4'

	def setUp(self):
		from fman.fs import RenameResult
		from fman.impl.plugins.mother_fs import MotherFileSystem
		child = Mock()
		child.rename_no_replace.side_effect = lambda source, destination: RenameResult(source, destination, False)
		child.read_only_message = ''
		self.filesystem = MotherFileSystem()
		self.filesystem.add_child('file://', child)
		self.release = Mock()
		self.filesystem.set_open_file(self.FILE, self.release)

	def released(self, call):
		"""Whether `call` released the file; the release precedes the provider, which may refuse."""
		from io import UnsupportedOperation
		self.release.reset_mock()
		try:
			call()
		except UnsupportedOperation:
			pass
		return self.release.called

	def test_removal_sources_release_for_the_file_and_folders_above(self):
		filesystem = self.filesystem
		removals = (lambda url: filesystem.move(url, 'file://D:/Elsewhere'),
			lambda url: filesystem.prepare_move(url, 'file://D:/Elsewhere'),
			lambda url: filesystem.rename_no_replace(url, url + '2'), filesystem.move_to_trash,
			filesystem.prepare_trash, filesystem.delete, filesystem.prepare_delete)
		for index, removal in enumerate(removals):
			for url in (self.FILE, 'file://C:/Videos', 'file://C:', 'file://c:/VIDEOS/', 'file://C:/Videos/clip.MP4'):
				with self.subTest(removal=index, url=url):
					self.assertTrue(self.released(lambda: removal(url)))
			for url in ('file://C:/Vid', 'file://C:/Videos/Clip.mp4.part', 'file://C:/Other', 'file://D:/Videos'):
				with self.subTest(removal=index, url=url):
					self.assertFalse(self.released(lambda: removal(url)))

	def test_destinations_release_only_for_the_file_itself(self):
		filesystem = self.filesystem
		self.assertTrue(self.released(lambda: filesystem.copy('file://D:/Other.mp4', self.FILE)))
		self.assertTrue(self.released(lambda: filesystem.prepare_copy('file://D:/Other.mp4', self.FILE)))
		self.assertTrue(self.released(lambda: filesystem.move('file://D:/Other.mp4', self.FILE)))
		self.assertTrue(self.released(lambda: filesystem.touch(self.FILE)))
		for call in (lambda: filesystem.makedirs('file://C:/Videos'), lambda: filesystem.mkdir('file://C:/Videos/New'),
				lambda: filesystem.copy('file://D:/Other.mp4', 'file://C:/Videos/Other.mp4'),
				lambda: filesystem.move('file://D:/Other.mp4', 'file://C:/Videos/Other.mp4'),
				lambda: filesystem.touch('file://C:/Videos/New.txt'), lambda: filesystem.copy(self.FILE, 'file://D:/Copy.mp4')):
			self.assertFalse(self.released(call))

	def test_a_cleared_slot_releases_nothing(self):
		self.filesystem.set_open_file(None, None)
		self.assertFalse(self.released(lambda: self.filesystem.delete('file://C:/Videos')))


class RoutingTest(TestCase):
	def test_clips_route_to_video_with_windows_properties(self):
		expected = {'bear-1280x720.mp4': ('MP4', 0, 29.97), 'bear_rotate_90.mp4': ('MP4', 90, 30.0),
			'bear-1280x720.ts': ('TS', 0, 29.97), 'Big_Buck_Bunny_1080_10s_1MB.mp4': ('MP4', 0, 60.0)}
		for name, (container, rotation, rate) in expected.items():
			with self.subTest(name=name):
				result = video_result(video_fixtures.path(name))
				self.assertEqual(('video', container, rotation, rate), (result.kind, result.format, result.rotation, result.frame_rate))

	def test_typescript_and_unsuitable_paths_are_not_videos(self):
		with TemporaryDirectory() as directory:
			root = Path(directory)
			for name in ('app.ts', 'module.mts'):
				(root / name).write_text('export const greeting: string = "Hello";\n' * 20, encoding='utf-8')
			(root / 'folder.mp4').mkdir()
			(root / 'empty.mp4').write_bytes(b'')
			from fman.impl.quick_view_images import ImageRequest, load_preview
			load = lambda name: load_preview(ImageRequest(1, path_url(root / name)), lambda: False, lambda url: url)
			self.assertEqual(['text', 'text'], [load(name).kind for name in ('app.ts', 'module.mts')])
			self.assertEqual(('error', 'Folder'), (load('folder.mp4').kind, load('folder.mp4').message))
			self.assertEqual(('error', 'Empty file'), (load('empty.mp4').kind, load('empty.mp4').message))

	def test_routing_a_video_does_not_import_multimedia(self):
		import subprocess
		import sys
		script = ('import sys; import fman.impl.quick_view; from fman.impl.quick_view_images import ImageRequest, '
			'load_preview; from fman.url import as_url; result = load_preview(ImageRequest(1, as_url(sys.argv[1])), '
			'lambda: False, lambda url: url); print(result.kind, "PyQt5.QtMultimedia" in sys.modules)')
		run = subprocess.run([sys.executable, '-c', script, str(video_fixtures.path('bear-1280x720.mp4'))],
			capture_output=True, text=True, timeout=60)
		self.assertEqual('video False', run.stdout.strip(), run.stderr)


class VideoViewIT(VideoIT):
	def test_each_clip_starts_paused_and_muted_on_its_first_frame(self):
		for name in PLAYABLE:
			with self.subTest(name=name):
				self.show(name)
				self.assertTrue(self.run_in_app(self.paused_first_frame))
				self.assertTrue(self.run_in_app(self.view.player.isMuted))
				self.assertLess(self.run_in_app(self.view.player.position), 500)
		self.assertEqual('MP4  1920 x 1080  |  60 fps', self.run_in_app(self.view.info.text))

	def test_play_pause_seek_while_paused_and_play_after_the_end(self):
		self.show('bear-1280x720.mp4')
		self.play()
		self.run_in_app(self.view.action, 'play_pause')
		self.wait(lambda: self.state() == 'paused')
		position = self.run_in_app(self.view.player.position)
		sleep(.3)
		self.assertEqual(position, self.run_in_app(self.view.player.position))
		before = self.frame_digest()
		self.run_in_app(self.view.slider.seek.emit, 300)
		self.wait(lambda: abs(self.view.player.position() - 300) < 100)
		self.wait(lambda: self.frame_digest() != before, message='Seeking while paused showed no new frame')
		self.assertEqual('paused', self.state())
		self.play(beyond=0)
		from PyQt5.QtMultimedia import QMediaPlayer
		self.wait(lambda: self.view.player.mediaStatus() == QMediaPlayer.EndOfMedia, message='No end of media')
		self.run_in_app(self.view.action, 'play_pause')
		self.wait(lambda: self.state() == 'playing' and self.view.player.position() < 1500, message='Play after the end')

	def test_mute_applies_to_play_and_is_kept_by_the_view(self):
		self.show('bear-1280x720.mp4')
		self.play()
		self.assertTrue(self.run_in_app(self.view.player.isMuted))
		self.run_in_app(self.view.action, 'mute')
		self.assertEqual((False, False), self.run_in_app(lambda: (self.view.muted, self.view.player.isMuted())))
		self.run_in_app(self.view.action, 'mute')
		self.assertEqual((True, True), self.run_in_app(lambda: (self.view.muted, self.view.player.isMuted())))

	def test_rotation_by_buttons_and_keys_turns_only_the_view(self):
		from PyQt5.QtCore import Qt
		from PyQt5.QtTest import QTest
		path = self.root / 'phone.mp4'
		shutil.copyfile(video_fixtures.path('bear_rotate_90.mp4'), path)
		before = sha256(path), path.stat().st_mtime_ns
		self.show('bear_rotate_90.mp4', path)
		self.assertEqual('MP4  1280 x 720  |  30 fps  |  rotated 90\u00b0', self.run_in_app(self.view.info.text))
		width, height = self.painted_box()
		self.assertGreater(height, width)
		self.run_in_app(QTest.mouseClick, self.view.rotate_right, Qt.LeftButton)
		self.assertEqual(180, self.run_in_app(lambda: self.view.canvas.rotation))
		width, height = self.painted_box()
		self.assertGreater(width, height)
		for key, rotation in ((Qt.Key_L, 90), (Qt.Key_R, 180), (Qt.Key_R, 270), (Qt.Key_R, 0)):
			self.run_in_app(QTest.keyClick, self.view.canvas, key)
			self.assertEqual(rotation, self.run_in_app(lambda: self.view.canvas.rotation))
		self.run_in_app(QTest.mouseClick, self.view.rotate_left, Qt.LeftButton)
		self.assertTrue(self.run_in_app(self.view.info.text).endswith('rotated 270\u00b0'))
		self.run_in_app(self.view.close_player)
		self.assertEqual(before, (sha256(path), path.stat().st_mtime_ns))

	def test_inline_messages_disable_the_controls_and_another_file_recovers(self):
		from fman.impl.quick_view_video import CODEC_MESSAGE, NO_VIDEO_MESSAGE
		truncated = self.root / 'truncated.mp4'
		truncated.write_bytes(video_fixtures.path('bear-1280x720.mp4').read_bytes()[:2048])
		cases = (('bear.avi', None, lambda message: message == CODEC_MESSAGE),
			('truncated.mp4', truncated, lambda message: message.startswith('Cannot play video: ')),
			('bear-opus.mp4', None, lambda message: message == NO_VIDEO_MESSAGE))
		for name, path, expected in cases:
			with self.subTest(name=name):
				self.show(name, path)
				message = self.run_in_app(lambda: self.view.canvas.message)
				self.assertTrue(expected(message), message)
				self.assertIsNone(self.run_in_app(lambda: self.view.player))
				self.assertEqual([False] * 5, self.run_in_app(lambda: [widget.isEnabled() for widget in
					(self.view.play, self.view.slider, self.view.mute, self.view.rotate_left, self.view.rotate_right)]))
		with patch('fman.impl.quick_view_video.create_player', return_value=None):
			self.show('bear-1280x720.mp4')
		self.assertEqual('Video playback needs Windows Media Foundation', self.run_in_app(lambda: self.view.canvas.message))
		self.show('bear-1280x720.mp4')
		self.assertTrue(self.run_in_app(self.paused_first_frame))
		self.assertEqual('', self.run_in_app(lambda: self.view.canvas.message))

	def test_release_closes_the_file_keeps_the_frame_and_play_resumes(self):
		path = self.root / 'clip.mp4'
		shutil.copyfile(video_fixtures.path('Big_Buck_Bunny_1080_10s_1MB.mp4'), path)
		self.show('Big_Buck_Bunny_1080_10s_1MB.mp4', path)
		self.play(beyond=1500)
		self.view.release()
		self.assertIsNone(self.run_in_app(lambda: self.view.player))
		resume = self.run_in_app(lambda: self.view.resume)
		self.assertGreater(resume, 1400)
		self.assertIsNotNone(self.run_in_app(lambda: self.view.canvas.still))
		self.assertTrue(self.run_in_app(self.view.play.isEnabled))
		os.rename(path, self.root / 'renamed.mp4')
		os.rename(self.root / 'renamed.mp4', path)
		self.run_in_app(self.view.action, 'mute')
		def play():
			self.view.action('play_pause')
			return self.view.player.isMuted()
		self.assertTrue(self.run_in_app(play), 'Audible before the resume seek')
		self.wait(lambda: self.state() == 'playing' and self.view.player.position() >= resume, message='Play did not resume')
		self.assertFalse(self.run_in_app(self.view.player.isMuted))
		self.view.release()
		self.run_in_app(self.view.clear)
		self.assertEqual((None, None, False, 0), self.run_in_app(lambda: (self.view.canvas.still, self.view.resume,
			self.view.play.isEnabled(), self.view.slider.maximum())))

	def test_play_after_a_release_at_the_end_starts_over(self):
		from PyQt5.QtMultimedia import QMediaPlayer
		self.show('bear_silent.mp4')
		self.play(beyond=0)
		self.wait(lambda: self.view.player.mediaStatus() == QMediaPlayer.EndOfMedia, message='No end of media')
		self.view.release()
		self.assertEqual(0, self.run_in_app(lambda: self.view.resume))
		self.run_in_app(self.view.action, 'play_pause')
		self.wait(lambda: self.state() == 'playing' and 0 < self.view.player.position() < 900, message='Play did not start over')

	def test_play_before_the_first_frame_keeps_playing(self):
		name = 'Big_Buck_Bunny_1080_10s_1MB.mp4'
		def open_and_play():
			self.view.open(path_url(video_fixtures.path(name)), result)
			before = self.view.play.toolTip()
			self.view.action('play_pause')
			return before, self.view.play.toolTip()
		result = video_result(video_fixtures.path(name))
		self.assertEqual(('Play (Space)', 'Pause (Space)'), self.run_in_app(open_and_play))
		self.wait(lambda: self.state() == 'playing' and self.view.canvas.frame is not None
			and self.view.player.position() > 500, message='Early Play paused or showed no frame')
		self.assertTrue(self.run_in_app(self.view.player.isMuted))

	def test_a_new_video_resets_the_slider_and_clock(self):
		self.show('Big_Buck_Bunny_1080_10s_1MB.mp4')
		self.play(beyond=1500)
		result = video_result(video_fixtures.path('bear-1280x720.mp4'))
		def switch():
			self.view.open(path_url(video_fixtures.path('bear-1280x720.mp4')), result)
			return self.view.slider.maximum(), self.view.slider.value(), self.view.time.text()
		self.assertEqual((0, 0, ''), self.run_in_app(switch))

	def test_keys_act_while_the_canvas_has_focus(self):
		from PyQt5.QtCore import Qt
		from PyQt5.QtTest import QTest
		self.show('bear-1280x720.mp4')
		canvas = self.view.canvas
		self.run_in_app(canvas.setFocus)
		self.run_in_app(QTest.keyClick, canvas, Qt.Key_Space)
		self.wait(lambda: self.state() == 'playing')
		self.run_in_app(QTest.keyClick, canvas, Qt.Key_Space)
		self.wait(lambda: self.state() == 'paused')
		self.run_in_app(QTest.keyClick, canvas, Qt.Key_M)
		self.assertFalse(self.run_in_app(lambda: self.view.muted))
		self.run_in_app(QTest.keyClick, canvas, Qt.Key_Tab)
		self.assertTrue(self.run_in_app(self.source.hasFocus))
		self.run_in_app(canvas.setFocus)
		self.run_in_app(QTest.keyClick, canvas, Qt.Key_F8)
		self.source._controller.handle_shortcut.assert_called_once()
		self.assertTrue(self.run_in_app(self.source.hasFocus))


class VideoFileOperationsIT(VideoIT):
	"""The application's own file operations on a playing video, through MotherFileSystem and Core's
	LocalFileSystem, from a thread other than Qt's, as file operations run."""
	def setUp(self):
		from core.fs.local import LocalFileSystem
		from fman.impl.plugins.mother_fs import MotherFileSystem
		from fman.impl.plugins.plugin import FileSystemWrapper
		self.errors = Mock()
		self.files = MotherFileSystem()
		self.files.add_child('file://', FileSystemWrapper(LocalFileSystem(), self.files, self.errors))
		super().setUp()
		self.clip = video_fixtures.path('Big_Buck_Bunny_1080_10s_1MB.mp4')
		self.other = video_fixtures.path('bear_silent.mp4')

	def playing(self, case):
		"""A playing copy of the clip at <case>/Videos/clip.mp4; returns that folder."""
		folder = self.root / case / 'Videos'
		folder.mkdir(parents=True)
		shutil.copyfile(self.clip, folder / 'clip.mp4')
		self.show('Big_Buck_Bunny_1080_10s_1MB.mp4', folder / 'clip.mp4')
		self.play(beyond=300)
		return folder

	def assertReleased(self, released):
		self.assertEqual(released, self.run_in_app(lambda: self.view.player is None))
		if not released:
			self.assertEqual('playing', self.state())

	def test_operations_on_the_video_and_its_folders(self):
		url = path_url
		files = self.files
		cases = (
			('rename video', lambda folder: files.rename_no_replace(url(folder / 'clip.mp4'), url(folder / 'renamed.mp4')),
				True, lambda folder: folder / 'renamed.mp4', self.clip),
			('move video', lambda folder: files.move(url(folder / 'clip.mp4'), url(folder.parent / 'clip.mp4')),
				True, lambda folder: folder.parent / 'clip.mp4', self.clip),
			('copy video', lambda folder: files.copy(url(folder / 'clip.mp4'), url(folder.parent / 'copy.mp4')),
				False, lambda folder: folder.parent / 'copy.mp4', self.clip),
			('copy over video', lambda folder: files.copy(url(self.other), url(folder / 'clip.mp4')),
				True, lambda folder: folder / 'clip.mp4', self.other),
			('delete video', lambda folder: files.delete(url(folder / 'clip.mp4')), True, None, None),
			('rename folder', lambda folder: files.rename_no_replace(url(folder), url(folder.parent / 'Renamed')),
				True, lambda folder: folder.parent / 'Renamed' / 'clip.mp4', self.clip),
			('move folder', lambda folder: files.move(url(folder), url(folder.parent / 'Moved')),
				True, lambda folder: folder.parent / 'Moved' / 'clip.mp4', self.clip),
			('delete folder', lambda folder: files.delete(url(folder)), True, None, None),
			('copy into folder', lambda folder: files.copy(url(self.other), url(folder / 'other.mp4')),
				False, lambda folder: folder / 'other.mp4', self.other),
			('create folder in folder', lambda folder: files.makedirs(url(folder / 'New')), False, None, None)
		)
		if os.environ.get('VIDEO_TEST_RECYCLE_BIN') == '1':
			cases += (('Recycle Bin video', lambda folder: files.move_to_trash(url(folder / 'clip.mp4')), True, None, None),
				('Recycle Bin folder', lambda folder: files.move_to_trash(url(folder)), True, None, None))
		for index, (name, operation, released, destination, expected) in enumerate(cases):
			with self.subTest(name):
				folder = self.playing('case%d' % index)
				operation(folder)
				self.assertReleased(released)
				if destination is not None:
					self.assertEqual(sha256(expected), sha256(destination(folder)))
				elif released:
					self.assertFalse((folder / 'clip.mp4').exists())
		self.errors.assert_not_called()


class VideoSessionIT(QtIT):
	"""QuickView's session shows a video among other previews and holds the file open only meanwhile."""
	setUp = FilterBarIT.setUp
	close_window = FilterBarIT.close_window
	navigate = FilterBarIT.navigate
	drain = FilterBarIT.drain
	wait = VideoIT.wait

	def test_video_among_other_previews(self):
		from fman.impl.quick_view import QuickViewSession
		from fman.impl.quick_view_images import ImageResult
		from fman_unittest.test_quick_view_pdf import pdf_bytes
		from PyQt5.QtGui import QImage
		from PyQt5.QtMultimedia import QMediaPlayer
		clip = self.root / 'clip.mp4'
		shutil.copyfile(video_fixtures.path('bear-1280x720.mp4'), clip)
		(self.root / 'doc.pdf').write_bytes(pdf_bytes())
		url = path_url(clip)
		result = video_result(clip)
		with patch('fman.load_settings', return_value={}):
			session = self.run_in_app(QuickViewSession, self.window, *self.panes)
		overlay = session.overlay
		def show_video():
			# The cursor's own preview must not replace the video.
			session.timer.stop()
			session.generation = session.bridge.loader.invalidate()
			session._url = url
			session.show_result(result)
		def first_frame():
			player = overlay.video_view.player
			return player is not None and overlay.video_view.canvas.frame is not None and \
				player.state() == QMediaPlayer.PausedState
		try:
			self.run_in_app(show_video)
			self.wait(first_frame)
			self.assertTrue(self.run_in_app(lambda: overlay.content.currentWidget() is overlay.video_view))
			self.assertEqual([False] * 6, self.run_in_app(lambda: [widget.isVisible()
				for widget in (*overlay.buttons.values(), overlay.metadata)]))
			self.assertEqual(url.lower(), self.filesystem._open_file[0])
			self.run_in_app(overlay.focus_canvas)
			self.assertTrue(self.run_in_app(overlay.video_view.canvas.hasFocus))
			self.run_in_app(overlay.video_view.action, 'play_pause')
			self.wait(lambda: overlay.video_view.player.state() == QMediaPlayer.PlayingState)
			self.run_in_app(overlay.hide)
			self.wait(lambda: overlay.video_view.player.state() == QMediaPlayer.PausedState, message='Hidden video kept playing')
			self.run_in_app(overlay.show)
			sleep(.3)
			self.assertEqual(QMediaPlayer.PausedState, self.run_in_app(overlay.video_view.player.state))
			image = QImage(40, 30, QImage.Format_RGB32)
			self.run_in_app(session.show_result, ImageResult(image, format='png'))
			self.assertTrue(self.run_in_app(lambda: overlay.content.currentWidget() is overlay.canvas
				and overlay.canvas.image is image and overlay.buttons['fit'].isVisible()))
			self.assertEqual((None, None), (self.run_in_app(lambda: overlay.video_view.player), self.filesystem._open_file))
			self.run_in_app(show_video)
			self.wait(first_frame)
			self.run_in_app(session.show_result, ImageResult(kind='pdf', path=str(self.root / 'doc.pdf')))
			self.wait(lambda: overlay.content.currentWidget() is overlay.pdf_view and bool(overlay.pdf_view.canvas.sizes),
				message='No PDF after a video')
			self.assertIsNone(self.filesystem._open_file)
			self.run_in_app(show_video)
			self.wait(first_frame)
			self.run_in_app(session._clear, 'Loading')
			self.assertEqual((None, None), (self.run_in_app(lambda: overlay.video_view.player), self.filesystem._open_file))
			self.run_in_app(show_video)
			self.wait(first_frame)
		finally:
			self.run_in_app(session.close)
		self.assertIsNone(self.filesystem._open_file)


class VideoResponsivenessIT(VideoIT):
	"""Recorded: the Qt thread's longest pause and the first frame's delay. The pause is the longest wait
	for a no-op posted to the Qt thread every 4 ms: Qt's own timers can tick at Windows' 15.6 ms."""
	def heartbeat(self, seconds, during=None, every=.15):
		longest, next_step = 0, monotonic()
		deadline = monotonic() + seconds
		while monotonic() < deadline:
			if during is not None and monotonic() >= next_step:
				start = perf_counter()
				during()
				longest = max(longest, (perf_counter() - start) * 1000)
				next_step = monotonic() + every
			start = perf_counter()
			self.run_in_app(lambda: None)
			longest = max(longest, (perf_counter() - start) * 1000)
			sleep(.004)
		return longest

	def test_playing_1080p60_and_moving_through_the_clips(self):
		from PyQt5.QtCore import QElapsedTimer
		name = 'Big_Buck_Bunny_1080_10s_1MB.mp4'
		result = video_result(video_fixtures.path(name))
		clock = QElapsedTimer()
		def open_clip():
			clock.start()
			self.view.open(path_url(video_fixtures.path(name)), result)
		self.run_in_app(open_clip)
		self.wait(lambda: self.view.canvas.frame is not None)
		first_frame = clock.elapsed()
		self.wait(self.paused_first_frame)
		self.run_in_app(self.view.action, 'play_pause')
		playing = self.heartbeat(3)
		clips = [(path_url(video_fixtures.path(clip)), video_result(video_fixtures.path(clip))) for clip in PLAYABLE]
		def next_clip():
			url, clip = clips[0]
			clips.append(clips.pop(0))
			self.run_in_app(self.view.open, url, clip)
		switching = self.heartbeat(3, next_clip)
		print('\nFirst 1080p60 frame %d ms; longest Qt pause: playing %.1f ms, switching %.1f ms' % (first_frame, playing, switching))
		self.assertLess(first_frame, 500)
		self.assertLessEqual(playing, 17)
		# Qt 5's Media Foundation backend opens each file on the Qt thread: 70-170 ms measured, accepted.
		self.assertLess(switching, 250)


class VideoSoakIT(VideoIT):
	def test_200_open_and_switch_cycles_stay_bounded(self):
		import ctypes
		from ctypes import wintypes
		import win32api
		import win32process
		def usage():
			count = wintypes.DWORD()
			kernel32 = ctypes.windll.kernel32
			kernel32.GetCurrentProcess.restype = wintypes.HANDLE
			kernel32.GetProcessHandleCount.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
			kernel32.GetProcessHandleCount(kernel32.GetCurrentProcess(), ctypes.byref(count))
			return count.value, win32process.GetProcessMemoryInfo(win32api.GetCurrentProcess())['PagefileUsage']
		clips = [(path_url(video_fixtures.path(name)), video_result(video_fixtures.path(name)))
			for name in ('bear-1280x720.mp4', 'bear_silent.mp4')]
		def cycle(index):
			url, result = clips[index % 2]
			self.run_in_app(self.view.open, url, result)
			self.wait(self.paused_first_frame)
		for index in range(10):
			cycle(index)
		handles, memory = usage()
		for index in range(200):
			cycle(index)
		self.run_in_app(self.view.close_player)
		after_handles, after_memory = usage()
		print('\nAfter 200 cycles: handles %+d, private memory %+.1f MB' % (after_handles - handles, (after_memory - memory) / 2 ** 20))
		self.assertLess(after_handles - handles, 100)
		self.assertLess(after_memory - memory, 64 * 2 ** 20)
