from PyQt5.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QBrush, QIcon, QImage, QMovie, QPainter
from PyQt5.QtWidgets import (
	QAbstractScrollArea, QApplication, QButtonGroup, QHBoxLayout, QLabel,
	QSizePolicy, QStackedLayout, QStyle, QToolButton, QVBoxLayout, QWidget
)
from PyQt5 import sip
from fman.impl.quick_view_images import ImageLoader, ImageRequest, fit_scale, zoom_scale, load_preview
from fman.impl.util.qt.thread import run_in_main_thread
from fman.url import basename
from math import ceil
from html import escape


class PreviewCanvas(QAbstractScrollArea):
	image_action = pyqtSignal(str, object)
	changed = pyqtSignal()

	def __init__(self, source, parent):
		super().__init__(parent)
		self.source = source
		self.message = 'No file selected'
		self.image = None
		self.animated = False
		self.mode = 'fit'
		self.scale = 1.0
		self._ratio = self.devicePixelRatioF()
		self._last_size = self.viewport().size()
		self._updating = False
		self._drag = None
		self.setFocusPolicy(Qt.StrongFocus)
		self.horizontalScrollBar().setFocusPolicy(Qt.NoFocus)
		self.verticalScrollBar().setFocusPolicy(Qt.NoFocus)
		self.setAccessibleName('QuickView image')
		self.setAcceptDrops(False)
		self.viewport().setAcceptDrops(False)
		self.horizontalScrollBar().valueChanged.connect(self.viewport().update)
		self.verticalScrollBar().valueChanged.connect(self.viewport().update)
		self._checker = QImage(24, 24, QImage.Format_RGB32)
		self._checker.fill(self.palette().light().color())
		painter = QPainter(self._checker)
		painter.fillRect(0, 0, 12, 12, self.palette().midlight())
		painter.fillRect(12, 12, 12, 12, self.palette().midlight())
		painter.end()

	def set_image(self, image, mode='fit', message=''):
		self.image = image
		self.message = message
		self.mode = mode
		self.scale = 1.0
		self._drag = None
		self.viewport().setCursor(Qt.OpenHandCursor if image is not None else Qt.ArrowCursor)
		self._refresh(center=True)

	def set_frame(self, image):
		"""Show the next animation frame, keeping the fit/zoom mode and scroll position."""
		resized = self.image is None or image.size() != self.image.size()
		self.image = image
		if resized:
			self._refresh()
		else:
			self.viewport().update()

	def _origin(self, size=None):
		if self.image is None:
			return QPointF()
		size = size or self.viewport().size()
		factor = self.scale / self._ratio
		return QPointF(
			max(0, (size.width() - self.image.width() * factor) / 2) - self.horizontalScrollBar().value(),
			max(0, (size.height() - self.image.height() * factor) / 2) - self.verticalScrollBar().value()
		)

	def _image_point(self, position, size=None):
		return (QPointF(position) - self._origin(size)) * (self._ratio / self.scale)

	def _refresh(self, center=False, anchor=None, position=None):
		if self._updating:
			return
		self._updating = True
		try:
			if self.image is not None and anchor is None:
				anchor = QPointF(self.image.width() / 2, self.image.height() / 2) if center else self._image_point(QPointF(self._last_size.width() / 2, self._last_size.height() / 2), self._last_size)
			self._ratio = self.devicePixelRatioF()
			for _ in range(2):
				size = self.viewport().size()
				if self.image is None or self.mode == 'fit':
					self.horizontalScrollBar().setRange(0, 0)
					self.verticalScrollBar().setRange(0, 0)
					if self.image is not None:
						self.scale = fit_scale(self.image.width(), self.image.height(), size.width(), size.height(), self._ratio)
				else:
					factor = self.scale / self._ratio
					self.horizontalScrollBar().setRange(0, max(0, ceil(self.image.width() * factor - size.width())))
					self.verticalScrollBar().setRange(0, max(0, ceil(self.image.height() * factor - size.height())))
				self.horizontalScrollBar().setPageStep(size.width())
				self.verticalScrollBar().setPageStep(size.height())
			if self.image is not None and anchor is not None:
				position = position or QPointF(self.viewport().width() / 2, self.viewport().height() / 2)
				factor = self.scale / self._ratio
				self.horizontalScrollBar().setValue(round(anchor.x() * factor - position.x()))
				self.verticalScrollBar().setValue(round(anchor.y() * factor - position.y()))
			self._last_size = self.viewport().size()
		finally:
			self._updating = False
		self.viewport().update()
		self.changed.emit()

	def set_mode(self, mode):
		if self.image is None:
			return
		anchor = self._image_point(QPointF(self.viewport().width() / 2, self.viewport().height() / 2))
		self.mode = mode
		if mode == 'actual_size':
			self.scale = 1.0
		self._refresh(anchor=anchor)

	def zoom(self, steps, position=None):
		if self.image is None:
			return
		position = position or QPointF(self.viewport().width() / 2, self.viewport().height() / 2)
		anchor = self._image_point(position)
		self.mode = 'custom'
		self.scale = zoom_scale(self.scale, steps)
		self._refresh(anchor=anchor, position=position)

	def pan(self, direction, large=False):
		if self.image is None or direction not in ('left', 'right', 'up', 'down'):
			return
		bar = self.horizontalScrollBar() if direction in ('left', 'right') else self.verticalScrollBar()
		bar.setValue(bar.value() + (128 if large else 32) * (-1 if direction in ('left', 'up') else 1))

	def resizeEvent(self, event):
		super().resizeEvent(event)
		self._refresh()

	def focusNextPrevChild(self, forward):
		return False

	def keyPressEvent(self, event):
		key, modifiers = event.key(), event.modifiers()
		if key in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr):
			event.accept()
			return
		if key in (Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Escape):
			self.source.setFocus()
		elif self.animated and modifiers == Qt.NoModifier and key == Qt.Key_Space:
			self.image_action.emit('play_pause', None)
		elif modifiers == Qt.NoModifier and key in (Qt.Key_F, Qt.Key_1):
			self.image_action.emit('fit' if key == Qt.Key_F else 'actual_size', None)
		elif modifiers in (Qt.NoModifier, Qt.ShiftModifier) and key in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
			self.image_action.emit('zoom', -1 if key == Qt.Key_Minus else 1)
		elif modifiers in (Qt.NoModifier, Qt.ShiftModifier) and key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
			direction = {Qt.Key_Left: 'left', Qt.Key_Right: 'right', Qt.Key_Up: 'up', Qt.Key_Down: 'down'}[key]
			self.image_action.emit('pan', (direction, modifiers == Qt.ShiftModifier))
		else:
			self.source.setFocus()
			if self.source.hasFocus():
				self.source._controller.handle_shortcut(self.source, event)
		event.accept()

	def mousePressEvent(self, event):
		self.source.setFocus(Qt.MouseFocusReason)
		self.setFocus(Qt.MouseFocusReason)
		if self.image is not None and event.button() == Qt.LeftButton:
			self._drag = event.pos(), self.horizontalScrollBar().value(), self.verticalScrollBar().value()
			self.viewport().setCursor(Qt.ClosedHandCursor)
			event.accept()
		else:
			super().mousePressEvent(event)

	def mouseMoveEvent(self, event):
		if self._drag is not None:
			position, horizontal, vertical = self._drag
			delta = event.pos() - position
			self.horizontalScrollBar().setValue(horizontal - delta.x())
			self.verticalScrollBar().setValue(vertical - delta.y())
			event.accept()
		else:
			super().mouseMoveEvent(event)

	def mouseReleaseEvent(self, event):
		self._drag = None
		self.viewport().setCursor(Qt.OpenHandCursor if self.image is not None else Qt.ArrowCursor)
		super().mouseReleaseEvent(event)

	def wheelEvent(self, event):
		if event.modifiers() & Qt.ControlModifier:
			self.zoom(event.angleDelta().y() / 120, QPointF(event.pos()))
			event.accept()
		elif event.modifiers() & Qt.ShiftModifier:
			bar = self.horizontalScrollBar()
			bar.setValue(bar.value() - event.angleDelta().y())
			event.accept()
		else:
			super().wheelEvent(event)

	def paintEvent(self, event):
		if self._ratio != self.devicePixelRatioF():
			self._refresh()
		painter = QPainter(self.viewport())
		painter.fillRect(self.viewport().rect(), self.palette().base())
		if self.image is None:
			painter.setPen(self.palette().text().color())
			painter.drawText(self.viewport().rect().adjusted(16, 16, -16, -16), Qt.AlignCenter | Qt.TextWordWrap, self.message)
			return
		factor = self.scale / self._ratio
		origin = self._origin()
		if self.scale == 1:
			origin = QPointF(round(origin.x() * self._ratio) / self._ratio, round(origin.y() * self._ratio) / self._ratio)
		destination = QRectF(origin.x(), origin.y(), self.image.width() * factor, self.image.height() * factor)
		visible = destination.intersected(QRectF(self.viewport().rect()))
		if visible.isEmpty():
			return
		painter.fillRect(visible, QBrush(self._checker))
		region = QRectF((visible.x() - origin.x()) / factor, (visible.y() - origin.y()) / factor, visible.width() / factor, visible.height() / factor)
		painter.setRenderHint(QPainter.SmoothPixmapTransform, self.scale != 1)
		painter.drawImage(visible, self.image, region)


class QuickViewOverlay(QWidget):
	close_requested = pyqtSignal()
	text_mode_requested = pyqtSignal(str)
	visibility_changed = pyqtSignal(bool)

	def __init__(self, window, source, target):
		super().__init__(window.centralWidget())
		self.source, self.target = source, target
		self.splitter = window._splitter
		self._disposed = False
		self._title = 'QuickView'
		self.image_format = ''
		self.frame_count = 0
		self.animation_note = ''
		self.pdf_view = None
		self.csv_view = None
		self.video_view = None
		self.setAutoFillBackground(True)
		self.setAcceptDrops(False)
		self.setObjectName('QuickView')
		self.setMinimumSize(0, 0)
		layout = QVBoxLayout(self)
		layout.setContentsMargins(6, 6, 6, 6)
		layout.setSpacing(4)
		header = QHBoxLayout()
		self.title = QLabel('QuickView', self)
		self.title.setTextFormat(Qt.PlainText)
		self.title.setMinimumWidth(0)
		self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
		header.addWidget(self.title, 1)
		close = QToolButton(self)
		close.setIcon(self.style().standardIcon(QStyle.SP_TitleBarCloseButton))
		close.setToolTip('Close QuickView')
		close.setAccessibleName('Close QuickView')
		close.setFocusPolicy(Qt.NoFocus)
		close.clicked.connect(self.close_requested)
		header.addWidget(close)
		layout.addLayout(header)
		self.canvas = PreviewCanvas(source, self)
		self.text_view = None
		self.content = QStackedLayout()
		self.content.addWidget(self.canvas)
		layout.addLayout(self.content, 1)
		controls = QHBoxLayout()
		self.buttons = {}
		self.modes = QButtonGroup(self)
		for name, text, tooltip, icon in (
			('fit', 'Fit', 'Fit image', ''), ('actual_size', '100%', 'One image pixel per screen pixel', ''),
			('zoom_out', '-', 'Zoom out', 'zoom-out'), ('zoom_in', '+', 'Zoom in', 'zoom-in'),
			('copy_image', 'Copy Image', 'Copy full-resolution image to clipboard (still frame)', 'edit-copy')
		):
			button = QToolButton(self)
			button.setText(text)
			if icon and not QIcon.fromTheme(icon).isNull():
				button.setIcon(QIcon.fromTheme(icon))
			button.setToolTip(tooltip)
			button.setAccessibleName(tooltip)
			button.setFocusPolicy(Qt.NoFocus)
			if name in ('fit', 'actual_size'):
				button.setCheckable(True)
				self.modes.addButton(button)
			button.clicked.connect(lambda checked=False, action=name: self.canvas.image_action.emit(action, None))
			self.buttons[name] = button
			controls.addWidget(button)
		# Kept out of self.buttons: it is shown only while an animation plays, not with the image controls.
		self.play = QToolButton(self)
		self.play.setFocusPolicy(Qt.NoFocus)
		self.play.clicked.connect(lambda checked=False: self.canvas.image_action.emit('play_pause', None))
		self.play.hide()
		self.set_playing(True)
		controls.addWidget(self.play)
		self.metadata = QLabel(self)
		self.metadata.setTextFormat(Qt.PlainText)
		self.metadata.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
		controls.addWidget(self.metadata, 1)
		layout.addLayout(controls)
		self.canvas.changed.connect(self.update_controls)
		self.update_controls()
		self.target.installEventFilter(self)
		self.splitter.installEventFilter(self)
		self.splitter.splitterMoved.connect(self.sync_geometry)
		self.sync_geometry()

	def focus_canvas(self):
		self.source.setFocus()
		if self.pdf_view is not None and self.content.currentWidget() is self.pdf_view:
			self.pdf_view.canvas.setFocus()
		elif self.csv_view is not None and self.content.currentWidget() is self.csv_view:
			self.csv_view.view.setFocus()
		elif self.text_view is not None and self.content.currentWidget() is self.text_view:
			self.text_view.browser.setFocus()
		elif self.video_view is not None and self.content.currentWidget() is self.video_view:
			self.video_view.canvas.setFocus()
		else:
			self.canvas.setFocus()

	def show_video(self, files):
		"""`files`: the MotherFileSystem, which asks the view to release a file before changing it."""
		if self.video_view is None:
			from fman.impl.quick_view_video import VideoPreview
			self.video_view = VideoPreview(self.source, self, files)
			self.content.addWidget(self.video_view)
		focused = self.isAncestorOf(QApplication.focusWidget())
		self.content.setCurrentWidget(self.video_view)
		for widget in (*self.buttons.values(), self.metadata, self.play):
			widget.hide()
		if focused:
			self.video_view.canvas.setFocus()
		return self.video_view

	def clear_video(self):
		"""Closes the player, and with it the file, even when another view is already current."""
		if self.video_view is None:
			return
		self.video_view.clear()
		if self.content.currentWidget() is self.video_view:
			focused = self.video_view.isAncestorOf(QApplication.focusWidget())
			self.content.setCurrentWidget(self.canvas)
			if focused:
				self.canvas.setFocus()
			for widget in (*self.buttons.values(), self.metadata):
				widget.show()

	def show_csv(self):
		if self.csv_view is None:
			from fman.impl.quick_view_csv import CsvPreview
			self.csv_view = CsvPreview(self.source, self)
			self.content.addWidget(self.csv_view)
		focused = self.isAncestorOf(QApplication.focusWidget())
		self.content.setCurrentWidget(self.csv_view)
		for widget in (*self.buttons.values(), self.metadata):
			widget.hide()
		if focused:
			self.csv_view.view.setFocus()
		return self.csv_view

	def clear_csv(self):
		if self.csv_view is None:
			return
		self.csv_view.clear()
		if self.content.currentWidget() is self.csv_view:
			focused = self.csv_view.isAncestorOf(QApplication.focusWidget())
			self.content.setCurrentWidget(self.canvas)
			if focused:
				self.canvas.setFocus()
			for widget in (*self.buttons.values(), self.metadata):
				widget.show()

	def show_pdf(self):
		if self.pdf_view is None:
			from fman.impl.quick_view_pdf_view import PdfPreview
			self.pdf_view = PdfPreview(self.source, self)
			self.content.addWidget(self.pdf_view)
		focused = self.isAncestorOf(QApplication.focusWidget())
		self.content.setCurrentWidget(self.pdf_view)
		for widget in (*self.buttons.values(), self.metadata):
			widget.hide()
		if focused:
			self.pdf_view.canvas.setFocus()
		return self.pdf_view

	def clear_pdf(self):
		if self.pdf_view is None or self.content.currentWidget() is not self.pdf_view:
			return
		if self.pdf_view is not None:
			focused = self.pdf_view.isAncestorOf(QApplication.focusWidget())
			self.pdf_view.canvas.clear()
			if self.content.currentWidget() is self.pdf_view:
				self.content.setCurrentWidget(self.canvas)
			if focused:
				self.canvas.setFocus()
		for widget in (*self.buttons.values(), self.metadata):
			widget.show()

	def show_text(self, result, table_note=None):
		if self.text_view is None:
			from fman.impl.quick_view_text import TextPreview
			self.text_view = TextPreview(self.source, self)
			self.text_view.mode_requested.connect(self.text_mode_requested)
			self.content.addWidget(self.text_view)
		focused = self.isAncestorOf(QApplication.focusWidget())
		self.content.setCurrentWidget(self.text_view)
		for widget in (*self.buttons.values(), self.metadata):
			widget.hide()
		self.text_view.show_result(result, table_note)
		if focused:
			self.text_view.browser.setFocus()

	def clear_text(self):
		if self.text_view is not None:
			focused = self.text_view.isAncestorOf(QApplication.focusWidget())
			self.text_view.clear()
			self.content.setCurrentWidget(self.canvas)
			if focused:
				self.canvas.setFocus()
		for widget in (*self.buttons.values(), self.metadata):
			widget.show()

	def set_title(self, title):
		self._title = title or 'QuickView'
		self.title.setToolTip('<qt>' + escape(self._title) + '</qt>')
		self.title.setText(self.title.fontMetrics().elidedText(self._title, Qt.ElideMiddle, self.title.width()))

	def resizeEvent(self, event):
		super().resizeEvent(event)
		self.set_title(self._title)

	def update_controls(self):
		canvas = self.canvas
		self.modes.setExclusive(False)
		for name, button in self.buttons.items():
			button.setEnabled(canvas.image is not None)
			if button.isCheckable():
				button.setChecked(name == canvas.mode)
		self.modes.setExclusive(True)
		text = '' if canvas.image is None else '%s  %s x %s  |  %g%%' % (self.image_format.upper(), canvas.image.width(), canvas.image.height(), round(canvas.scale * 100, 1))
		if text and self.frame_count > 1:
			text += '  |  %d frames' % self.frame_count
		if text and self.animation_note:
			text += '  |  ' + self.animation_note
		self.metadata.setText(text)
		self.metadata.setToolTip(text)

	def set_animation(self, frames):
		self.frame_count = frames
		self.animation_note = ''
		self.canvas.animated = frames > 1
		self.play.setVisible(frames > 1 and self.content.currentWidget() is self.canvas)
		self.set_playing(True)
		self.update_controls()

	def set_playing(self, playing):
		text = 'Pause animation (Space)' if playing else 'Play animation (Space)'
		self.play.setIcon(self.style().standardIcon(QStyle.SP_MediaPause if playing else QStyle.SP_MediaPlay))
		self.play.setToolTip(text)
		self.play.setAccessibleName(text)

	def showEvent(self, event):
		super().showEvent(event)
		self.visibility_changed.emit(True)

	def hideEvent(self, event):
		super().hideEvent(event)
		self.visibility_changed.emit(False)

	def sync_geometry(self, *_):
		if self._disposed:
			return
		self.setGeometry(QRect(self.target.mapTo(self.parentWidget(), QPoint(0, 0)), self.target.size()))
		self.setVisible(self.target.isVisible())
		self.raise_()

	def eventFilter(self, watched, event):
		if self._disposed:
			return False
		if watched is self.target and event.type() == QEvent.Hide:
			self.hide()
		elif (watched is self.target and event.type() in (QEvent.Resize, QEvent.Move, QEvent.Show)) or (
			watched is self.splitter and event.type() in (QEvent.Resize, QEvent.Move)
		):
			self.sync_geometry()
		return False

	def dispose(self):
		if self._disposed:
			return
		self._disposed = True
		if not sip.isdeleted(self.target):
			self.target.removeEventFilter(self)
		if not sip.isdeleted(self.splitter):
			self.splitter.removeEventFilter(self)
			self.splitter.splitterMoved.disconnect(self.sync_geometry)
		if not sip.isdeleted(self.source) and self.isAncestorOf(QApplication.focusWidget()):
			self.source.setFocus()
		self.canvas.set_image(None)
		if self.text_view is not None:
			self.text_view.clear()
		if self.csv_view is not None:
			self.csv_view.clear()
		if self.pdf_view is not None:
			self.pdf_view.canvas.clear()
		if self.video_view is not None:
			self.video_view.clear()
		self.hide()
		self.deleteLater()


class LoaderBridge(QObject):
	ready = pyqtSignal()

	def __init__(self, window, load=None):
		super().__init__(window)
		self.window = window
		self.closed = False
		self.loader = ImageLoader(self.ready.emit, load if load is not None else load_preview)
		self.ready.connect(self.receive, Qt.QueuedConnection)
		window.closed.connect(self.close)

	@pyqtSlot()
	def receive(self):
		if self.closed:
			return
		result = self.loader.take_result()
		session = getattr(self.window, '_quick_view_session', None)
		if session is not None and result is not None:
			request, image = result
			if request.generation == session.generation:
				session.show_result(image)
		if session is None and not self.loader.busy:
			self.close()

	def close(self):
		if self.closed:
			return
		self.closed = True
		self.loader.close()
		self.ready.disconnect(self.receive)
		try:
			self.window.closed.disconnect(self.close)
		except (RuntimeError, TypeError):
			pass
		if getattr(self.window, '_quick_view_loader', None) is self:
			self.window._quick_view_loader = None
		self.deleteLater()


class QuickViewSession(QObject):
	def __init__(self, window, source, target, owner=None, load=None):
		super().__init__(window)
		from fman import load_settings
		self.window, self.source, self.target, self.owner = window, source, target, owner
		self.closed = False
		self._connections = []
		self._loading_location = False
		self._snapshot_reset = False
		self._content_token = None
		self._url = None
		self._jump = None
		self._text_content = None
		self._pdf_controller = None
		self._animation = None
		self._animation_paused = False
		self._csv_controller = None
		self._csv = None
		self._csv_generation = 0
		self._csv_text = False
		self._csv_reset()
		from fman.impl.quick_view_csv import load_table_preset
		self.table_preset = load_table_preset()
		settings = load_settings('QuickView.yaml', default={})
		self.preferred_mode = settings.get('image_mode', 'fit') if isinstance(settings, dict) else 'fit'
		if self.preferred_mode not in ('fit', 'actual_size'):
			self.preferred_mode = 'fit'
		self.bridge = getattr(window, '_quick_view_loader', None)
		if self.bridge is None:
			self.bridge = window._quick_view_loader = LoaderBridge(window, load)
		self.generation = self.bridge.loader.invalidate()
		self.overlay = QuickViewOverlay(window, source, target)
		self.timer = QTimer(self)
		self.timer.setSingleShot(True)
		self.timer.setInterval(100)
		self._connect(self.timer.timeout, self._submit)
		self._connect(self.overlay.close_requested, self.close)
		self._connect(self.overlay.canvas.image_action, self.image_action)
		self._connect(self.overlay.text_mode_requested, self.text_mode)
		self._connect(self.overlay.visibility_changed, self._animation_visibility)
		self._connect(self.overlay.visibility_changed, self._video_visibility)
		self._connect(source._file_view.selectionModel().currentChanged, self.cursor_changed)
		self._connect(source._model.modelAboutToBeReset, self._model_resetting)
		self._connect(source._model.snapshot_committed, self._snapshot_committed)
		self._connect(source._model.location_changed, self._location_changed)
		self._connect(source._model.location_loaded, self._location_loaded)
		self._connect(source.destroyed, self.shutdown)
		self._connect(target.destroyed, self.shutdown)
		self._connect(window.closed, self.shutdown)
		window._quick_view_session = self
		if owner is not None and not owner.attach(self.shutdown):
			self.shutdown()
			return
		self.cursor_changed()

	def _connect(self, signal, callback):
		signal.connect(callback)
		self._connections.append((signal, callback))

	def _reset(self, *_):
		self._url = ''
		self._clear('Loading folder')
	def _model_resetting(self):
		# Hold previews until the snapshot commit restores the selection.
		self._snapshot_reset = True
	def _snapshot_committed(self, *_):
		self._snapshot_reset = False
		self.cursor_changed()
	def _cursor_token(self):
		model = self.source._model.sourceModel()
		listing = getattr(model, '_displayed', None)
		row = self.source._file_view.currentIndex().row()
		if listing is not None and 0 <= row < len(model._visible):
			entry = model._visible[row]
			return listing.scope, listing.identity(entry), listing.size_at(entry), listing.mtime_ns_at(entry)
		return None

	def _location_changed(self, *_):
		self._loading_location = True
		self._reset()

	def _location_loaded(self, *_):
		self._loading_location = False
		self.cursor_changed()

	def _clear(self, message):
		self.timer.stop()
		self.generation = self.bridge.loader.invalidate()
		self._stop_animation()
		self.overlay.clear_video()
		self._text_content = None
		self._clear_pdf()
		self._clear_csv()
		self._csv_reset()
		self.overlay.clear_text()
		self.overlay.image_format = ''
		self.overlay.canvas.set_image(None, self.preferred_mode, message)

	def cursor_changed(self, *_):
		if self.closed or self._loading_location or self._snapshot_reset:
			return
		url = self.source.get_file_under_cursor()
		jump = None
		if url and url.startswith('view://'):
			# A search result's row previews its file; a matching line also moves to it.
			from fman.impl.views import preview_of
			try:
				url, line, find, sensitive = preview_of(url)
			except FileNotFoundError:
				url = None
			else:
				jump = None if line is None else (line, find, sensitive)
		token = None if jump is not None else self._cursor_token()
		if url == self._url and token == self._content_token:
			if jump != self._jump:
				# Another line of the file shown: move there without reading the file again.
				self._jump = jump
				self._go_to_line()
			return
		self._jump = jump
		self._content_token = token
		self._url = url
		self._clear('Loading' if url else 'No file selected')
		self.overlay.set_title(basename(url) if url else 'QuickView')
		if url:
			self.timer.start()

	def _submit(self):
		if not self.closed and self._url:
			from fman.impl.quick_view_csv import preset_limits
			self.bridge.loader.submit(ImageRequest(self.generation, self._url, 'csv-text' if self._csv_text else 'rendered',
				colors=self._text_colors(), limit=preset_limits(self.table_preset)[0]))

	def _go_to_line(self):
		view = self.overlay.text_view
		if self._jump is None or view is None or self._text_content is None or \
				self.overlay.content.currentWidget() is not view:
			return
		view.go_to_line(*self._jump)

	def _text_colors(self):
		widget = self.overlay.text_view.browser if self.overlay.text_view is not None else self.overlay.canvas
		widget.ensurePolished()
		palette = widget.palette()
		return palette.text().color().name(), palette.base().color().name()

	def text_mode(self, mode):
		if self.closed:
			return
		if mode in ('table', 'csv-text'):
			self._switch_csv_mode(mode)
			return
		if self._text_content is None or mode not in ('source', 'rendered'):
			return
		self.timer.stop()
		self.generation = self.bridge.loader.invalidate()
		self.overlay.text_view.clear()
		self.bridge.loader.submit(ImageRequest(self.generation, self._url, mode,
			self._text_colors(), self._text_content))

	def show_result(self, result):
		self._stop_animation()
		if result.kind != 'video':
			self.overlay.clear_video()
		if result.kind == 'csv':
			self._clear_pdf()
			self._show_csv(result)
			return
		if not (self._csv_text and result.kind == 'text'):
			self._retire_csv()
		if result.kind == 'pdf':
			self._show_pdf(result.path)
			return
		self._clear_pdf()
		if result.kind == 'video':
			self._text_content = None
			self.overlay.clear_text()
			self.overlay.canvas.set_image(None)
			self.overlay.show_video(self.window._fs).open(self._url, result)
			return
		if result.kind == 'text':
			self._text_content = result.content
			self.overlay.canvas.set_image(None)
			if self._csv_text:
				self.overlay.show_text(result, self._csv_note or '')
				if self._csv_scroll is not None:
					self.overlay.text_view.browser.verticalScrollBar().setValue(self._csv_scroll)
			else:
				self.overlay.show_text(result)
				self._go_to_line()
			return
		self._text_content = None
		self.overlay.clear_text()
		self.overlay.image_format = result.format
		self.overlay.canvas.set_image(result.image, self.preferred_mode, result.message)
		if result.frames > 1:
			self._start_animation(result)

	# -- Animated images ------------------------------------------------------------------

	def _start_animation(self, result):
		from fman.impl.quick_view_animation import create_movie
		movie = create_movie(result, self)
		if movie is None:
			return
		self._animation, self._animation_paused = movie, False
		movie.frameChanged.connect(lambda number, movie=movie: self._animation_frame(movie))
		movie.finished.connect(lambda movie=movie: self._animation_finished(movie))
		movie.error.connect(lambda *_, movie=movie: self._animation_error(movie))
		self.overlay.set_animation(result.frames)
		movie.start()
		if not self.overlay.isVisible():
			movie.setPaused(True)
			self.overlay.set_playing(False)

	def _stop_animation(self):
		movie, self._animation = self._animation, None
		if movie is not None:
			movie.blockSignals(True)
			movie.stop()
			movie.deleteLater()
		if movie is not None or self.overlay.animation_note:
			self.overlay.set_animation(0)

	def _animation_frame(self, movie):
		if movie is self._animation:
			self.overlay.canvas.set_frame(movie.currentImage())

	def _animation_finished(self, movie):
		if movie is self._animation:
			self.overlay.set_playing(False)

	def _animation_error(self, movie):
		if movie is self._animation:
			self._stop_animation()
			self.overlay.animation_note = 'Animation stopped'
			self.overlay.update_controls()

	def _toggle_animation(self):
		movie = self._animation
		if movie is None:
			return
		if movie.state() == QMovie.Running:
			movie.setPaused(True)
			self._animation_paused = True
		else:
			movie.start()
			self._animation_paused = False
		self.overlay.set_playing(movie.state() == QMovie.Running)

	def _animation_visibility(self, visible):
		movie = self._animation
		if movie is None or self._animation_paused:
			return
		if not visible and movie.state() == QMovie.Running:
			movie.setPaused(True)
		elif visible and movie.state() == QMovie.Paused:
			movie.setPaused(False)
		self.overlay.set_playing(movie.state() == QMovie.Running)

	def _video_visibility(self, visible):
		# Hidden playback pauses and stays paused when shown again.
		if not visible and self.overlay.video_view is not None:
			self.overlay.video_view.pause()

	# -- CSV/TSV Table View -----------------------------------------------------------------

	def _csv_reset(self):
		from fman.impl.quick_view_csv import DEFAULT_OPTIONS
		self._csv = None
		self._csv_text = False
		self._csv_options = dict(DEFAULT_OPTIONS)
		self._csv_rejected = {}
		self._csv_state = None
		self._csv_note = None
		self._csv_scroll = None

	def _csv_key(self):
		return self._csv['fingerprint'], tuple(sorted(self._csv_options.items()))

	def _csv_view(self, generation):
		view = self.overlay.csv_view
		if self.closed or generation != self._csv_generation or view is None or view.generation != generation:
			return None
		return view

	def _clear_csv(self):
		self._csv_generation += 1
		if self._csv_controller is not None:
			self._csv_controller.invalidate()
		self.overlay.clear_csv()

	def _retire_csv(self):
		if self._csv_controller is not None:
			self._csv_controller.retire()
		self.overlay.clear_csv()

	def _csv_controller_for_window(self):
		if self._csv_controller is None:
			from fman.impl.quick_view_csv import CsvController
			controller = getattr(self.window, '_quick_view_csv_controller', None)
			if controller is None:
				controller = CsvController(self.window)
				self.window._quick_view_csv_controller = controller
			self._csv_controller = controller
			self._connect(controller.preview, self._csv_preview)
			self._connect(controller.imported, self._csv_imported)
			self._connect(controller.projected, self._csv_projected)
			self._connect(controller.page_ready, self._csv_page)
			self._connect(controller.action_done, self._csv_action)
			self._connect(controller.failed, self._csv_failed)
		return self._csv_controller

	def _show_csv(self, result):
		from fman.impl.quick_view_csv import TEXT_LIMIT, preset_limits
		self._csv_text = False
		self._text_content = None
		self.overlay.clear_text()
		self.overlay.canvas.set_image(None)
		fingerprint = tuple(result.fingerprint)
		if self._csv is not None and self._csv['fingerprint'] != fingerprint:
			state = None
			self._csv_rejected = {}
			self._csv_scroll = None
		else:
			state = self._csv_state
		self._csv = dict(path=result.path, fingerprint=fingerprint, size=fingerprint[2])
		self._csv_state = None
		view = self.overlay.show_csv()
		if not self._csv_signals(view):
			return
		text_available = self._csv['size'] <= TEXT_LIMIT
		self._csv_generation += 1
		rejected = self._csv_rejected.get(self._csv_key())
		if rejected is not None:
			view.show_error(rejected, text_available, self._csv_options)
			view.generation = self._csv_generation
			return
		controller = self._csv_controller_for_window()
		view.start(controller, self._csv_generation, self._csv_options, text_available, state)
		limit, memory = preset_limits(self.table_preset)
		controller.open(self._csv_generation, self._csv['path'], limit, memory, self._csv_options)

	def _csv_signals(self, view):
		if getattr(view, '_session_connected', None) is self:
			return True
		view._session_connected = self
		self._connect(view.mode_requested, self.text_mode)
		self._connect(view.options_changed, self._csv_options_changed)
		self._connect(view.retry_requested, self._csv_retry)
		return True

	def _restart_csv(self):
		if self.closed or self._csv is None:
			return
		if self._csv_controller is not None:
			self._csv_controller.invalidate()
		self.timer.stop()
		self.generation = self.bridge.loader.invalidate()
		self._csv_text = False
		self._submit()

	def _csv_options_changed(self, options):
		if self._csv is None or options == self._csv_options:
			return
		self._csv_options = dict(options)
		self._csv_state = None
		self._restart_csv()

	def _csv_retry(self):
		if self._csv is None:
			return
		view = self.overlay.csv_view
		if view is not None:
			self._csv_options = view.options()
		self._csv_rejected.pop(self._csv_key(), None)
		self._restart_csv()

	def _switch_csv_mode(self, mode):
		from fman.impl.quick_view_csv import TEXT_LIMIT
		if self._csv is None:
			return
		if mode == 'csv-text':
			if self._csv['size'] > TEXT_LIMIT:
				return
			if self.overlay.csv_view is not None and self.overlay.content.currentWidget() is self.overlay.csv_view:
				self._csv_state = self.overlay.csv_view.state()
			self._retire_csv()
			self.timer.stop()
			self.generation = self.bridge.loader.invalidate()
			self._csv_text = True
			self._submit()
		else:
			if self.overlay.text_view is not None:
				self._csv_scroll = self.overlay.text_view.browser.verticalScrollBar().value()
			self._csv_note = None
			self._restart_csv()

	def _csv_preview(self, generation, header, rows):
		view = self._csv_view(generation)
		if view is not None:
			view.show_preview(header, rows)

	def _csv_imported(self, generation, count):
		view = self._csv_view(generation)
		if view is not None:
			view.show_imported(count)

	def _csv_projected(self, generation, revision, count):
		view = self._csv_view(generation)
		if view is not None:
			view.show_projection(revision, count)

	def _csv_page(self, generation, revision, start, rows):
		view = self._csv_view(generation)
		if view is not None:
			view.add_page(revision, start, rows)

	def _csv_action(self, generation, kind, header, payload):
		view = self._csv_view(generation)
		if view is not None:
			view.action_done(kind, header, payload)

	def _csv_failed(self, generation, stage, kind, message):
		from fman.impl.quick_view_csv import TEXT_LIMIT
		view = self._csv_view(generation)
		if view is None or self._csv is None:
			return
		if stage == 'query':
			view.query_failed(message)
			return
		if stage not in ('open', 'helper'):
			view.action_failed(message)
			return
		self._csv_rejected[self._csv_key()] = message
		if self._csv['size'] <= TEXT_LIMIT:
			self._csv_note = message
			self._switch_csv_mode('csv-text')
		else:
			view.show_error(message, False, self._csv_options)
			view.generation = generation

	def table_limit_changed(self):
		from fman.impl.quick_view_csv import load_table_preset
		if self.closed:
			return
		self.table_preset = load_table_preset()
		if self._csv_text or self._url is None or not self._url:
			return
		from fman.impl.quick_view_csv import is_table_file
		if not is_table_file(self._url):
			return
		view = self.overlay.csv_view
		if view is not None and self.overlay.content.currentWidget() is view:
			self._csv_state = view.state()
		self._csv_rejected = {}
		if self._csv is None:
			self.timer.stop()
			self.generation = self.bridge.loader.invalidate()
			self._submit()
		else:
			self._restart_csv()

	def _clear_pdf(self):
		if self._pdf_controller is not None:
			self._pdf_controller.invalidate()
		self.overlay.clear_pdf()

	def _show_pdf(self, path):
		self._text_content = None
		self.overlay.clear_text()
		self.overlay.canvas.set_image(None)
		view = self.overlay.show_pdf()
		view.canvas.clear()
		if self._pdf_controller is None:
			from fman.impl.quick_view_pdf import PdfController
			controller = getattr(self.window, '_quick_view_pdf_controller', None)
			if controller is None:
				controller = PdfController(self.window)
				self.window._quick_view_pdf_controller = controller
			self._pdf_controller = controller
			self._connect(controller.document_ready, self._pdf_document)
			self._connect(controller.page_ready, self._pdf_page)
			self._connect(controller.page_failed, self._pdf_page_error)
			self._connect(controller.failed, self._pdf_error)
			self._connect(view.canvas.requested, self._pdf_request)
		self._pdf_controller.open(self.generation, path)

	def _pdf_request(self, revision, targets):
		if not self.closed:
			self._pdf_controller.request_pages(self.generation, revision, targets)

	def _pdf_document(self, generation, sizes, fingerprint):
		if not self.closed and generation == self.generation:
			self.overlay.pdf_view.canvas.set_document(sizes)

	def _pdf_page(self, generation, revision, request, result):
		if not self.closed and generation == self.generation:
			self.overlay.pdf_view.canvas.set_page(revision, request, result)

	def _pdf_page_error(self, generation, page, message):
		if not self.closed and generation == self.generation:
			self.overlay.pdf_view.canvas.set_error(page, message)

	def _pdf_error(self, generation, message):
		if not self.closed and generation == self.generation:
			self.overlay.pdf_view.canvas.clear(message)

	def switch_focus(self, pane_index=None):
		if self.closed:
			return False
		if pane_index is None:
			to_source = self.overlay.isAncestorOf(QApplication.focusWidget())
		else:
			pane = self.window.get_panes()[pane_index]
			to_source = pane is self.source
		if to_source:
			self.source.setFocus()
		else:
			self.overlay.focus_canvas()
		return True

	def image_action(self, name, value=None):
		canvas = self.overlay.canvas
		if canvas.image is None:
			return
		if name in ('fit', 'actual_size'):
			canvas.set_mode(name)
			self.preferred_mode = name
			from fman import load_settings, save_settings
			try:
				settings = load_settings('QuickView.yaml', default={})
				settings = dict(settings) if isinstance(settings, dict) else {}
				settings['image_mode'] = name
				save_settings('QuickView.yaml', settings)
			except (OSError, ValueError):
				self.window.show_status_message('QuickView preference could not be saved.', 3)
		elif name in ('zoom', 'zoom_in', 'zoom_out'):
			canvas.zoom(value if name == 'zoom' else (1 if name == 'zoom_in' else -1))
		elif name == 'pan':
			canvas.pan(*value)
		elif name == 'copy_image':
			QApplication.clipboard().setImage(canvas.image)
		elif name == 'play_pause':
			self._toggle_animation()

	def close(self, *_):
		if self.closed:
			return
		self.closed = True
		self._text_content = None
		self._stop_animation()
		if self._pdf_controller is not None:
			self._pdf_controller.invalidate()
		if self._csv_controller is not None:
			self._csv_controller.retire()
		self.timer.stop()
		self.bridge.loader.invalidate()
		for signal, callback in self._connections:
			try:
				signal.disconnect(callback)
			except (RuntimeError, TypeError):
				pass
		self._connections.clear()
		if self.owner is not None:
			self.owner.detach(self.shutdown)
		if getattr(self.window, '_quick_view_session', None) is self:
			self.window._quick_view_session = None
		self.overlay.dispose()
		if not self.bridge.loader.busy:
			self.bridge.close()
		self.deleteLater()

	@run_in_main_thread
	def shutdown(self, *_):
		self.close()
		self.bridge.close()