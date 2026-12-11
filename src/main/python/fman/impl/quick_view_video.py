"""QuickView's video preview: Qt 5 multimedia over Windows Media Foundation (Done/QuickView006.md).

Imported with the first video. Media Foundation opens the file and decodes on its own threads; the
Qt thread receives frames and paints them. Before the application changes the shown video or a
folder above it, MotherFileSystem asks the view to release the file.
"""
import os

from PyQt5.QtCore import QCoreApplication, QEvent, QRectF, QSizeF, Qt, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QIcon, QImage, QPainter
from PyQt5.QtMultimedia import QAbstractVideoBuffer, QAbstractVideoSurface, QMediaContent, QMediaPlayer, QVideoFrame
from PyQt5.QtWidgets import (
	QHBoxLayout, QLabel, QSizePolicy, QSlider, QStyle, QStyleOptionSlider, QToolButton, QVBoxLayout, QWidget
)
from fman.impl.util.qt.thread import run_in_main_thread

CODEC_MESSAGE = 'Windows lacks a decoder for this video or its audio. ' \
	'HEVC, VP9, AV1 and MPEG-2 need video extensions from the Microsoft Store.'
# Qt's own error text, untranslated: the application installs no Qt translations.
QT_CODEC_ERROR = 'Unsupported media, a codec is missing.'
NO_VIDEO_MESSAGE = 'No video stream Windows can decode'
KEYS = {Qt.Key_Space: 'play_pause', Qt.Key_M: 'mute', Qt.Key_R: 'rotate_right', Qt.Key_L: 'rotate_left'}


def create_player():
	"""A player on Media Foundation, or None. Qt 5 picks DirectShow, which opens no MP4, unless this
	variable names Media Foundation when its first player is created. Programs started later see the
	variable as it was."""
	previous = os.environ.get('QT_MULTIMEDIA_PREFERRED_PLUGINS')
	os.environ['QT_MULTIMEDIA_PREFERRED_PLUGINS'] = 'windowsmediafoundation'
	try:
		player = QMediaPlayer()
	finally:
		if previous is None:
			del os.environ['QT_MULTIMEDIA_PREFERRED_PLUGINS']
		else:
			os.environ['QT_MULTIMEDIA_PREFERRED_PLUGINS'] = previous
	service = player.service()
	if service is None or service.metaObject().className() != 'MFPlayerService':
		player.deleteLater()
		QCoreApplication.sendPostedEvents(player, QEvent.DeferredDelete)
		return None
	return player


def clock(milliseconds):
	seconds = max(0, milliseconds) // 1000
	return '%d:%02d:%02d' % (seconds // 3600, seconds // 60 % 60, seconds % 60) if seconds >= 3600 \
		else '%d:%02d' % (seconds // 60, seconds % 60)


def frames_per_second(rate):
	return ('%.2f' % rate).rstrip('0').rstrip('.') + ' fps'


def _wrap(frame):
	"""A QImage over a mapped frame's bits, valid until unmap(). RGB32 and ARGB32 share one layout;
	a video has no meaningful alpha."""
	return QImage(frame.bits(), frame.width(), frame.height(), frame.bytesPerLine(), QImage.Format_RGB32)


class VideoSurface(QAbstractVideoSurface):
	"""Hands each frame to the canvas on the Qt thread. It must outlive every player it serves."""
	def __init__(self, canvas):
		super().__init__(canvas)
		self._canvas = canvas

	def supportedPixelFormats(self, handle_type=QAbstractVideoBuffer.NoHandle):
		if handle_type != QAbstractVideoBuffer.NoHandle:
			return []
		return [QVideoFrame.Format_RGB32, QVideoFrame.Format_ARGB32]

	def present(self, frame):
		# Never call the player from here: it is inside its frame delivery. Without a player, a frame
		# would outlive the session that owns its buffer.
		if frame.isValid() and self._canvas.view.player is not None:
			self._canvas.set_frame(QVideoFrame(frame))
		return True


class VideoCanvas(QWidget):
	def __init__(self, view, source):
		super().__init__(view)
		self.view, self.source = view, source
		self.frame = None
		# A copy of the last frame, kept after a release closes the player.
		self.still = None
		self.rotation = 0
		self.message = ''
		self.setFocusPolicy(Qt.StrongFocus)
		self.setAccessibleName('QuickView video')
		self.setAttribute(Qt.WA_OpaquePaintEvent)
		self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

	def set_frame(self, frame):
		self.frame = frame
		self.update()
		self.view.frame_presented(frame)

	def still_image(self):
		frame = self.frame
		if frame is None or not frame.map(QAbstractVideoBuffer.ReadOnly):
			return self.still
		try:
			return _wrap(frame).copy()
		finally:
			frame.unmap()

	def paintEvent(self, event):
		painter = QPainter(self)
		if self.message:
			painter.fillRect(self.rect(), self.palette().base())
			painter.setPen(self.palette().text().color())
			painter.drawText(self.rect().adjusted(16, 16, -16, -16), Qt.AlignCenter | Qt.TextWordWrap, self.message)
			return
		painter.fillRect(self.rect(), Qt.black)
		frame = self.frame
		if frame is None:
			if self.still is not None:
				self._paint(painter, self.still)
			return
		if not frame.map(QAbstractVideoBuffer.ReadOnly):
			return
		try:
			self._paint(painter, _wrap(frame))
		finally:
			frame.unmap()

	def _paint(self, painter, image):
		"""Letterboxed, smoothly scaled and turned clockwise by `rotation` about the center."""
		turned = self.rotation in (90, 270)
		shown = QSizeF(image.height(), image.width()) if turned else QSizeF(image.size())
		shown.scale(QSizeF(self.size()), Qt.KeepAspectRatio)
		width, height = (shown.height(), shown.width()) if turned else (shown.width(), shown.height())
		painter.setRenderHint(QPainter.SmoothPixmapTransform)
		painter.translate(self.width() / 2, self.height() / 2)
		painter.rotate(self.rotation)
		painter.drawImage(QRectF(-width / 2, -height / 2, width, height), image)

	def focusNextPrevChild(self, forward):
		return False

	def keyPressEvent(self, event):
		key, modifiers = event.key(), event.modifiers() & ~Qt.KeypadModifier
		if key in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr):
			event.accept()
			return
		if key in (Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Escape):
			self.source.setFocus()
		elif modifiers == Qt.NoModifier and key in KEYS:
			self.view.action(KEYS[key])
		else:
			self.source.setFocus()
			if self.source.hasFocus():
				self.source._controller.handle_shortcut(self.source, event)
		event.accept()

	def mousePressEvent(self, event):
		self.source.setFocus(Qt.MouseFocusReason)
		self.setFocus(Qt.MouseFocusReason)
		super().mousePressEvent(event)


class SeekSlider(QSlider):
	"""Seeks once: on a click on the track, which jumps there, or when a drag ends."""
	seek = pyqtSignal(int)

	def __init__(self, parent):
		super().__init__(Qt.Horizontal, parent)
		self.setFocusPolicy(Qt.NoFocus)
		self.setMinimumWidth(60)
		self.sliderReleased.connect(lambda: self.seek.emit(self.value()))

	def mousePressEvent(self, event):
		if event.button() == Qt.LeftButton and self.maximum() > self.minimum():
			option = QStyleOptionSlider()
			self.initStyleOption(option)
			handle = self.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, self)
			if not handle.contains(event.pos()):
				groove = self.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderGroove, self)
				value = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(),
					event.x() - groove.x() - handle.width() // 2, max(1, groove.width() - handle.width()))
				self.setValue(value)
				self.seek.emit(value)
				event.accept()
				return
		super().mousePressEvent(event)

	def wheelEvent(self, event):
		# It would move the handle without seeking.
		event.ignore()


class VideoPreview(QWidget):
	"""One player per shown file. A new file plays muted to its first frame, then pauses there."""
	def __init__(self, source, parent=None, files=None):
		super().__init__(parent)
		# MotherFileSystem: it calls release() before the application changes the open file.
		self.files = files
		self.player = None
		self.url = self.path = self.label = ''
		self.frame_rate = 0.0
		self.muted = True
		# The position Play reopens the file at, after a release.
		self.resume = None
		self._frame_size = None
		self._pause_on_frame = False
		self._pending_position = 0
		self.canvas = VideoCanvas(self, source)
		self.surface = VideoSurface(self.canvas)
		layout = QVBoxLayout(self)
		layout.setContentsMargins(0, 0, 0, 0)
		layout.setSpacing(4)
		layout.addWidget(self.canvas, 1)
		controls = QHBoxLayout()
		controls.setSpacing(4)
		def button(name, text='', theme=''):
			widget = QToolButton(self)
			widget.setText(text)
			if theme and not QIcon.fromTheme(theme).isNull():
				widget.setIcon(QIcon.fromTheme(theme))
			widget.setFocusPolicy(Qt.NoFocus)
			widget.clicked.connect(lambda checked=False: self.action(name))
			controls.addWidget(widget)
			return widget
		self.play = button('play_pause')
		self.slider = SeekSlider(self)
		self.slider.seek.connect(self._seek)
		controls.addWidget(self.slider, 2)
		self.time = QLabel(self)
		controls.addWidget(self.time)
		self.mute = button('mute')
		self.rotate_left = button('rotate_left', '\u21ba', 'object-rotate-left')
		self.rotate_right = button('rotate_right', '\u21bb', 'object-rotate-right')
		for widget, text in ((self.rotate_left, 'Rotate 90\u00b0 counterclockwise (L)'),
				(self.rotate_right, 'Rotate 90\u00b0 clockwise (R)')):
			widget.setToolTip(text)
			widget.setAccessibleName(text)
			font = widget.font()
			font.setPointSizeF(font.pointSizeF() * 1.3)
			widget.setFont(font)
		self.info = QLabel(self)
		self.info.setTextFormat(Qt.PlainText)
		self.info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
		controls.addWidget(self.info, 3)
		layout.addLayout(controls)
		self.update_controls()

	def open(self, url, result):
		"""Show a new file: `result` is load_video's ImageResult; `url` is the pane's, as file
		operations name it."""
		self.url, self.path, self.label, self.frame_rate = url, result.path, result.format, result.frame_rate
		self.canvas.rotation = result.rotation
		self.canvas.still = None
		self.muted = True
		self._frame_size = None
		self.slider.setRange(0, 0)
		self.time.setText('')
		self._start(0, play=False)

	def _start(self, position, play):
		self.close_player()
		self.resume = None
		self.canvas.message = ''
		self.canvas.update()
		player = create_player()
		if player is None:
			self.show_message('Video playback needs Windows Media Foundation')
			return
		self.player = player
		player.setVideoOutput(self.surface)
		player.setNotifyInterval(250)
		# Muted until the first frame, or until a resume seek lands: Media Foundation starts at zero.
		player.setMuted(self.muted if play and not position else True)
		player.mediaStatusChanged.connect(lambda status, player=player: self._status(player, status))
		player.error.connect(lambda *_, player=player: self._error(player))
		player.durationChanged.connect(lambda *_, player=player: self._progress(player))
		player.positionChanged.connect(lambda *_, player=player: self._progress(player))
		player.stateChanged.connect(lambda *_, player=player: player is self.player and self.update_controls())
		player.seekableChanged.connect(lambda *_, player=player: player is self.player and self.update_controls())
		if self.files is not None:
			self.files.set_open_file(self.url, self.release)
		self._pause_on_frame = not play
		self._pending_position = position
		player.setMedia(QMediaContent(QUrl.fromLocalFile(self.path)))
		player.play()
		self.update_info()
		self.update_controls()

	def close_player(self):
		"""Deletes the player, which closes the file at once. Its frame goes first: the frame's buffer
		belongs to the player's session."""
		player, self.player = self.player, None
		self._pause_on_frame = False
		self._pending_position = 0
		self.canvas.frame = None
		if self.files is not None:
			self.files.set_open_file(None, None)
		if player is not None:
			player.blockSignals(True)
			# Deleted inside a Qt call, which releases the GIL: while the player shuts down, Media Foundation's
			# threads call the surface's Python methods, and would wait forever for a GIL this thread held.
			player.deleteLater()
			QCoreApplication.sendPostedEvents(player, QEvent.DeferredDelete)

	@run_in_main_thread
	def release(self):
		"""From any thread, before the application changes the open file or a folder above it: the file
		is closed when this returns. The view keeps the frame, paused; Play opens the file again."""
		player = self.player
		if player is None:
			return
		position = 0 if player.mediaStatus() == QMediaPlayer.EndOfMedia else player.position()
		self.canvas.still = self.canvas.still_image()
		self.close_player()
		self.resume = position
		self.canvas.update()
		self.update_controls()

	def clear(self):
		"""Leaves the video: closes the player and drops the kept frame, position and message."""
		self.close_player()
		self.canvas.still = None
		self.canvas.message = ''
		self.resume = None
		self.update_controls()

	def show_message(self, text):
		self.close_player()
		self.resume = None
		self.canvas.still = None
		self.canvas.message = text
		self.canvas.update()
		self.update_controls()

	def pause(self):
		# The muted start to the first frame pauses itself there; pausing earlier would show no frame.
		if self.player is not None and not self._pause_on_frame and self.player.state() == QMediaPlayer.PlayingState:
			self.player.pause()

	def action(self, name):
		if self.canvas.message:
			return
		if name == 'play_pause':
			self._toggle_play()
		elif name == 'mute':
			self.muted = not self.muted
			if self.player is not None and not self._pause_on_frame:
				self.player.setMuted(self.muted)
			self.update_controls()
		elif name in ('rotate_right', 'rotate_left'):
			self.canvas.rotation = (self.canvas.rotation + (90 if name == 'rotate_right' else 270)) % 360
			self.canvas.update()
			self.update_info()

	def _toggle_play(self):
		player = self.player
		if player is None:
			if self.resume is not None:
				self._start(self.resume, play=True)
			return
		if player.state() == QMediaPlayer.PlayingState and self._pause_on_frame:
			# Play during the muted start to the first frame: keep playing instead of pausing there.
			self._pause_on_frame = False
			player.setMuted(self.muted)
			self.update_controls()
			return
		if player.state() == QMediaPlayer.PlayingState:
			player.pause()
			return
		self._pause_on_frame = False
		player.setMuted(self.muted)
		if player.mediaStatus() == QMediaPlayer.EndOfMedia:
			player.setPosition(0)
		player.play()

	def frame_presented(self, frame):
		player = self.player
		if player is None:
			return
		if self._frame_size != (frame.width(), frame.height()):
			self._frame_size = frame.width(), frame.height()
			self.update_info()
		# Queued: calling the player inside its frame delivery fails fast when it is deleted later.
		if self._pause_on_frame:
			self._pause_on_frame = False
			QTimer.singleShot(0, lambda: player is self.player and player.pause())

	def _status(self, player, status):
		if player is not self.player:
			return
		if status == QMediaPlayer.LoadedMedia and not player.isVideoAvailable():
			self._fail(player, NO_VIDEO_MESSAGE)
			return
		if status == QMediaPlayer.BufferedMedia and self._pending_position:
			# Earlier, even at the first frame, Media Foundation ignores a seek.
			position, self._pending_position = self._pending_position, 0
			QTimer.singleShot(0, lambda: player is self.player and self._resume(player, position))
		self.update_controls()

	def _resume(self, player, position):
		player.setPosition(position)
		player.setMuted(self.muted)

	def _error(self, player):
		if player is not self.player:
			return
		error = player.errorString()
		self._fail(player, CODEC_MESSAGE if error == QT_CODEC_ERROR else 'Cannot play video: ' + error)

	def _fail(self, player, text):
		"""Shows `text` once the player's signal has returned: Qt still uses the player after emitting it,
		so deleting it here would free it under Qt. Until then the player stays open, and released."""
		player.blockSignals(True)
		QTimer.singleShot(0, lambda: player is self.player and self.show_message(text))

	def _progress(self, player):
		if player is not self.player:
			return
		duration, position = player.duration(), player.position()
		if self.slider.maximum() != duration:
			self.slider.setRange(0, max(0, duration))
		if not self.slider.isSliderDown():
			self.slider.setValue(position)
		self.time.setText('%s / %s' % (clock(position), clock(duration)) if duration > 0 else '')

	def _seek(self, position):
		if self.player is not None:
			self.player.setPosition(position)

	def update_info(self):
		parts = [self.label + ('  %d x %d' % self._frame_size if self._frame_size else '')]
		if self.frame_rate:
			parts.append(frames_per_second(self.frame_rate))
		if self.canvas.rotation:
			parts.append('rotated %d\u00b0' % self.canvas.rotation)
		text = '  |  '.join(parts)
		self.info.setText(text)
		self.info.setToolTip(text)

	def update_controls(self):
		player, usable = self.player, not self.canvas.message
		# The muted start to the first frame plays, but shows as paused: it stops on that frame.
		playing = player is not None and not self._pause_on_frame and player.state() == QMediaPlayer.PlayingState
		style = self.style()
		self.play.setEnabled(player is not None or self.resume is not None)
		self.play.setIcon(style.standardIcon(QStyle.SP_MediaPause if playing else QStyle.SP_MediaPlay))
		self.mute.setIcon(style.standardIcon(QStyle.SP_MediaVolumeMuted if self.muted else QStyle.SP_MediaVolume))
		for widget, text in ((self.play, 'Pause (Space)' if playing else 'Play (Space)'),
				(self.mute, 'Unmute (M)' if self.muted else 'Mute (M)')):
			widget.setToolTip(text)
			widget.setAccessibleName(text)
		self.slider.setEnabled(player is not None and player.isSeekable())
		for widget in (self.mute, self.rotate_left, self.rotate_right):
			widget.setEnabled(usable)
		if player is None and self.resume is None:
			self.slider.setRange(0, 0)
			self.time.setText('')
