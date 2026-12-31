"""Entry badges and link-target inspection for local and generated-view rows.

Classifies Windows attributes synchronously with zero I/O, probes visible
reparse points off-Qt without hydrating cloud placeholders or calling the Shell
on link paths, and draws clean VS Code-style trailing vector badges in the Name
column without overlaying icons or adding an extra column.
"""

from collections import OrderedDict
import os
import re
from threading import Lock, Thread
from typing import NamedTuple

from PyQt5.QtCore import QObject, QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen

SETTINGS = 'AppSettings.yaml'
DISTINCT_BADGES = 'distinct_entry_badges'
ENTRY_BADGE_ROLE = Qt.UserRole + 37
BADGE_SLOT = 24

FILE_ATTRIBUTE_DIRECTORY = 0x10
FILE_ATTRIBUTE_NORMAL = 0x80
FILE_ATTRIBUTE_SPARSE_FILE = 0x200
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
FILE_ATTRIBUTE_OFFLINE = 0x1000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x40000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x400000
CLOUD_ATTRIBUTES = (
	FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)

IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003
IO_REPARSE_TAG_SYMLINK = 0xA000000C

BADGE_NONE = ''
BADGE_SYMLINK = 'symlink'
BADGE_JUNCTION = 'junction'
BADGE_BROKEN_LINK = 'broken_link'
BADGE_CLOUD = 'cloud'
BADGE_SPARSE = 'sparse'
NEEDS_PROBE = 'probe'

LINK_OK = 'ok'
LINK_MISSING = 'missing'
LINK_INACCESSIBLE = 'inaccessible'

_MISSING_WINERRORS = frozenset((2, 3, 123, 161, 1921))
_DRIVE_PREFIX = re.compile(r'^(?:\\\\\?\\|\\\?\?\\)([A-Za-z]:\\.*)$')
_UNC_PREFIX = re.compile(r'^(?:\\\\\?\\|\\\?\?\\)UNC\\(.*)$', re.IGNORECASE)
_VOLUME_PREFIX = re.compile(r'^(?:\\\\\?\\|\\\?\?\\)Volume\{', re.IGNORECASE)


class LinkInfo(NamedTuple):
	kind: str
	target: str
	state: str


def location_prefix(listing):
	"""Return (native_folder_prefix, uses_labels) for local or view:// listings, else None."""
	location = listing.location
	if location.startswith('file://'):
		return location[7:].rstrip('/').replace('/', '\\') + '\\', False
	if location.startswith('view://'):
		from fman.impl import views
		try:
			root = views.REGISTRY.get(views.split(location)[0]).input.root
		except FileNotFoundError:
			return None
		return (root.rstrip('\\') + '\\' if root else ''), True
	return None


def row_path(listing, index, place=None):
	"""Native path for a listing entry using shared location_prefix semantics, else None."""
	if place is None:
		place = location_prefix(listing)
	if place is None:
		return None
	prefix, labelled = place
	name = listing.display_name_at(index) if labelled else listing.name_at(index)
	return prefix + name.replace('/', '\\')


def is_cloud_reparse_tag(tag):
	"""True for Windows Cloud Filter reparse tags (IO_REPARSE_TAG_CLOUD through CLOUD_F)."""
	return (tag & 0xFFFF0FFF) == 0x9000001A


def distinct_entry_badges_enabled():
	"""Return the AppSettings.yaml option; missing or invalid values default to True."""
	try:
		settings = _load_settings()
	except (OSError, ValueError):
		return True
	value = settings.get(DISTINCT_BADGES, True) if isinstance(settings, dict) else True
	return value if isinstance(value, bool) else True


def _load_settings():
	from fman.impl.application_context import get_existing_application_context
	context = get_existing_application_context()
	return {} if context is None else context.config.load_json(SETTINGS, {})


def classify_attributes(attributes):
	"""Zero-I/O classification from Win32 file attributes."""
	if attributes & CLOUD_ATTRIBUTES:
		return BADGE_CLOUD
	if attributes & FILE_ATTRIBUTE_REPARSE_POINT:
		return NEEDS_PROBE
	if attributes & FILE_ATTRIBUTE_SPARSE_FILE:
		return BADGE_SPARSE
	return BADGE_NONE


def format_target_path(target):
	"""Strip Windows extended-path prefixes from os.readlink() for display."""
	match = _UNC_PREFIX.match(target)
	if match:
		return '\\\\' + match.group(1)
	match = _DRIVE_PREFIX.match(target)
	if match:
		return match.group(1)
	return target


def _target_state(path, stat_fn):
	try:
		stat_fn(path)
	except (FileNotFoundError, NotADirectoryError):
		return LINK_MISSING
	except PermissionError:
		return LINK_INACCESSIBLE
	except OSError as error:
		if getattr(error, 'winerror', None) in _MISSING_WINERRORS:
			return LINK_MISSING
		return LINK_INACCESSIBLE
	return LINK_OK


def inspect_link(
	path, *, lstat=os.lstat, readlink=os.readlink, stat_fn=os.stat, _lstat_info=None
):
	"""Inspect one symbolic link or directory junction, returning LinkInfo or None.

	Shared by both the Name-cell badge prober and the status-bar link target
	reader. Volume mount points (\\\\?\\Volume{...}) and cloud placeholders
	return None. Distinguishes missing targets from inaccessible targets.
	"""
	if _lstat_info is None:
		try:
			info = lstat(path)
		except OSError:
			return None
	else:
		info = _lstat_info
	own_attrs = getattr(info, 'st_file_attributes', 0)
	if own_attrs & CLOUD_ATTRIBUTES:
		return None
	tag = getattr(info, 'st_reparse_tag', 0)
	if tag == IO_REPARSE_TAG_SYMLINK:
		kind = BADGE_SYMLINK
	elif tag == IO_REPARSE_TAG_MOUNT_POINT:
		kind = BADGE_JUNCTION
	else:
		return None
	try:
		raw_target = readlink(path)
	except OSError:
		return None
	if kind == BADGE_JUNCTION and _VOLUME_PREFIX.match(raw_target):
		return None
	return LinkInfo(kind, format_target_path(raw_target), _target_state(path, stat_fn))


def badge_for_link(link):
	if link is None:
		return BADGE_NONE
	if link.state == LINK_MISSING:
		return BADGE_BROKEN_LINK
	return link.kind


def format_link_status(link):
	if link is None:
		return None
	label = 'Symbolic link' if link.kind == BADGE_SYMLINK else 'Junction'
	if link.state == LINK_MISSING:
		return 'Broken %s \u2192 %s' % (label.lower(), link.target)
	if link.state == LINK_INACCESSIBLE:
		return '%s (inaccessible) \u2192 %s' % (label, link.target)
	return '%s \u2192 %s' % (label, link.target)


def probe_reparse_entry(
	path, attributes=0, *, lstat=os.lstat, readlink=os.readlink, stat_fn=os.stat
):
	"""Off-Qt classification for one visible reparse point without hydrating cloud files."""
	try:
		info = lstat(path)
	except OSError:
		return BADGE_NONE
	own_attrs = getattr(info, 'st_file_attributes', attributes)
	if own_attrs & CLOUD_ATTRIBUTES:
		return BADGE_CLOUD
	tag = getattr(info, 'st_reparse_tag', 0)
	if tag in (IO_REPARSE_TAG_SYMLINK, IO_REPARSE_TAG_MOUNT_POINT):
		return badge_for_link(
			inspect_link(path, lstat=lstat, readlink=readlink, stat_fn=stat_fn, _lstat_info=info)
		)
	if (own_attrs & FILE_ATTRIBUTE_SPARSE_FILE) and not is_cloud_reparse_tag(tag):
		return BADGE_SPARSE
	return BADGE_NONE


def read_link_target(
	path, *, lstat=os.lstat, readlink=os.readlink, stat_fn=os.stat
):
	"""Read kind and target display text for a symbolic link or directory junction, or None."""
	return format_link_status(
		inspect_link(path, lstat=lstat, readlink=readlink, stat_fn=stat_fn)
	)


class EntryBadgeProber(QObject):
	"""Dedicated off-Qt lane for probing visible reparse points, isolated from ListingIcons.

	Invalidating on every scan/refresh drops cached probes and rejects late
	results from earlier generations so broken or restored link targets update
	even when an unchanged directory listing is reused.
	"""

	changed = pyqtSignal(int, object)
	_ready = pyqtSignal(int, object, object)

	def __init__(self, parent=None, probe=probe_reparse_entry):
		super().__init__(parent)
		self._probe = probe
		self._generation = 0
		self._cache = OrderedDict()
		self._pending = OrderedDict()
		self._inflight = set()
		self._lock = Lock()
		self._running = False
		self._closed = False
		self._last_place = (None, None)
		self._ready.connect(self._receive, Qt.QueuedConnection)
		self.destroyed.connect(self.close)

	@property
	def generation(self):
		return self._generation

	def invalidate(self):
		"""Drop cached probes and ignore any in-flight probes started before this call."""
		with self._lock:
			self._generation += 1
			self._pending.clear()
		self._cache.clear()
		return self._generation

	def _place(self, listing):
		location = listing.location
		if self._last_place[0] == location:
			return self._last_place[1]
		place = location_prefix(listing)
		self._last_place = (location, place)
		return place

	def probe_path(self, listing, index):
		place = self._place(listing)
		if place is None:
			return None
		if place[1] and listing.mtime_ns_at(index) is None:
			# A view:// row whose metadata is not read yet (or line results without metadata).
			return None
		return row_path(listing, index, place=place)

	def badge(self, listing, index, path=None):
		attributes = listing.attributes_at(index)
		kind = classify_attributes(attributes)
		if kind != NEEDS_PROBE:
			return kind
		if path is None:
			path = self.probe_path(listing, index)
		if path is None:
			return BADGE_NONE
		if path in self._cache:
			self._cache.move_to_end(path)
			return self._cache[path]
		with self._lock:
			generation = self._generation
			inflight_key = (generation, path)
			if not self._closed and path not in self._pending and inflight_key not in self._inflight \
				and len(self._pending) + len(self._inflight) < 128:
				self._pending[path] = (generation, attributes)
				if not self._running:
					self._running = True
					try:
						Thread(target=self._run, name='entry-badges', daemon=True).start()
					except BaseException:
						self._running = False
						self._pending.pop(path, None)
						raise
		return BADGE_NONE

	def _run(self):
		while True:
			with self._lock:
				if self._closed or not self._pending:
					self._running = False
					return
				path, (generation, attributes) = self._pending.popitem(last=False)
				if generation != self._generation:
					continue
				inflight_key = (generation, path)
				self._inflight.add(inflight_key)
			try:
				badge = self._probe(path, attributes)
			except Exception:
				badge = BADGE_NONE
			with self._lock:
				self._inflight.discard(inflight_key)
				if self._closed:
					self._running = False
					return
				stale = generation != self._generation
			if not stale:
				try:
					self._ready.emit(generation, path, badge)
				except RuntimeError:
					return

	def _receive(self, generation, path, badge):
		if self._closed or generation != self._generation:
			return
		self._cache[path] = badge
		while len(self._cache) > 512:
			self._cache.popitem(last=False)
		self.changed.emit(generation, path)

	def close(self, *_):
		with self._lock:
			self._closed = True
			self._generation += 1
			self._pending.clear()
			self._inflight.clear()
		self._cache.clear()


def paint_cell_badge(painter, rect, badge, *, distinct=True, selected=False, color=None):
	"""Paint a clean, colorless, borderless vector indicator centered inside `rect`."""
	if not badge:
		return
	effective = BADGE_SYMLINK if (not distinct and badge == BADGE_JUNCTION) else badge
	glyph_size = min(13.0, float(rect.height()) - 4.0, float(rect.width()) - 4.0)
	if glyph_size < 6.0:
		return
	if color is None:
		tone = QColor(220, 220, 220) if selected else QColor(175, 175, 175)
	else:
		tone = QColor(color)
		tone.setAlpha(230 if selected else 175)
	cx = rect.left() + (rect.width() - glyph_size) / 2.0
	cy = rect.top() + (rect.height() - glyph_size) / 2.0
	scale = glyph_size / 14.0
	painter.save()
	painter.setRenderHint(QPainter.Antialiasing, True)
	painter.translate(cx, cy)
	painter.scale(scale, scale)

	if effective == BADGE_SYMLINK:
		# Clean diagonal up-right arrow (↗).
		pen = QPen(tone, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
		painter.setPen(pen)
		painter.setBrush(Qt.NoBrush)
		painter.drawLine(QPointF(3.2, 10.8), QPointF(10.8, 3.2))
		painter.drawLine(QPointF(5.5, 3.2), QPointF(10.8, 3.2))
		painter.drawLine(QPointF(10.8, 3.2), QPointF(10.8, 8.5))
	elif effective == BADGE_JUNCTION:
		# Clean opposing horizontal arrows (⇄) for directory junctions.
		pen = QPen(tone, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
		painter.setPen(pen)
		painter.setBrush(Qt.NoBrush)
		painter.drawLine(QPointF(2.4, 4.7), QPointF(11.6, 4.7))
		painter.drawLine(QPointF(9.0, 2.3), QPointF(11.6, 4.7))
		painter.drawLine(QPointF(9.0, 7.1), QPointF(11.6, 4.7))
		painter.drawLine(QPointF(11.6, 9.5), QPointF(2.4, 9.5))
		painter.drawLine(QPointF(5.0, 7.1), QPointF(2.4, 9.5))
		painter.drawLine(QPointF(5.0, 11.9), QPointF(2.4, 9.5))
	elif effective == BADGE_BROKEN_LINK:
		# Clean cross (✕) for broken/dangling links.
		pen = QPen(tone, 1.5, Qt.SolidLine, Qt.RoundCap)
		painter.setPen(pen)
		painter.drawLine(QPointF(3.4, 3.4), QPointF(10.6, 10.6))
		painter.drawLine(QPointF(10.6, 3.4), QPointF(3.4, 10.6))
	elif effective == BADGE_CLOUD:
		# Clean monochrome cloud silhouette (☁) for cloud-only placeholders.
		painter.setPen(Qt.NoPen)
		painter.setBrush(QBrush(tone))
		cloud = QPainterPath()
		cloud.moveTo(3.6, 10.8)
		cloud.cubicTo(1.1, 10.8, 1.1, 6.6, 3.9, 6.4)
		cloud.cubicTo(4.4, 3.0, 9.6, 2.6, 10.6, 5.9)
		cloud.cubicTo(13.5, 5.7, 13.7, 10.8, 10.8, 10.8)
		cloud.closeSubpath()
		painter.drawPath(cloud)
	elif effective == BADGE_SPARSE:
		# Clean dotted/dashed hollow square (⬚) for local sparse files.
		pen = QPen(tone, 1.3, Qt.DotLine, Qt.FlatCap, Qt.MiterJoin)
		painter.setPen(pen)
		painter.setBrush(Qt.NoBrush)
		painter.drawRect(QRectF(2.8, 2.8, 8.4, 8.4))
	painter.restore()
