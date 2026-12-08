from core.commands import *
from core.fs import *
from core import directory_size
from core.directory_size import DirectorySizeService, ToggleDirectorySizeColumn, \
	RecalculateDirectorySizes, SortByDirectorySize, ShowDirectorySize
from core.quick_view import QuickViewService, ToggleQuickView, QuickViewFit, \
	QuickViewActualSize, QuickViewZoomIn, QuickViewZoomOut, QuickViewPan, SetQuickViewTableLimit
from datetime import datetime
from fman.fs import Column
from fman.impl import views
from fman.impl.model.listing import TableField
from fman.impl.status_bar import format_size
from PyQt5.QtCore import QLocale, QDateTime

# The columns sort natively by the table field they declare (`field`, a
# host-private TableField until the plug-in API replacement;
# Done/FSPaneArch003.md D1): folders first, then values with unknown ones last,
# ties in ascending Name order.

# Define here so get_default_columns(...) can reference it as core.Name:
class Name(Column):
	keys_depend_on_external_data = False
	field = TableField('name')

	def text(self, listing, index):
		return listing.display_name_at(index)

# Define here so get_default_columns(...) can reference it as core.Size:
class Size(Column):
	field = TableField('size')

	def text(self, listing, index):
		if listing.is_dir_at(index):
			url = _folder_url(listing, index)
			value = directory_size.get_value(url) if url else None
			return value[0] if value is not None else ''
		size = listing.size_at(index)
		return '' if size is None else format_size(size)
	def overlay(self, listing):
		"""Folder sizes for the sort, {entry: bytes or None}, as Directory Size reports them;
		None while it is off, without reading the listing. Folders show no size of their own.
		A search result's folder rows have the sizes of their folders (Done/FSPaneArch007.md)."""
		if not directory_size.is_enabled():
			return None
		if listing.location.startswith('file://'):
			location = listing.location.rstrip('/') + '/'
			url_of = lambda entry: location + listing.name_at(entry)
		elif views.is_view(listing.location):
			url_of = views.folder_targets(listing)
			if url_of is None:
				return None
		else:
			return None
		result = {}
		for entry in listing._folders():
			value = directory_size.get_value(url_of(entry))
			result[entry] = value[1] if value is not None and value[1] >= 0 else None
		return result

def _folder_url(listing, index):
	"""The URL whose size a folder row shows: a folder's child, or a search result's row's
	folder; None elsewhere."""
	location = listing.location
	if location.startswith('file://'):
		return location.rstrip('/') + '/' + listing.name_at(index)
	if views.is_view(location):
		url_of = views.folder_targets(listing)
		return url_of(index) if url_of is not None else None
	return None

# Define here so get_default_columns(...) can reference it as core.Modified:
class Modified(Column):
	keys_depend_on_external_data = False
	field = TableField('modified')

	def text(self, listing, index):
		modified = listing.mtime_ns_at(index)
		if modified is None:
			return ''
		try:
			mtime = datetime.fromtimestamp(modified / 1_000_000_000)
			timestamp = mtime.timestamp()
		except (OSError, OverflowError, ValueError):
			return ''
		mtime_qt = QDateTime.fromMSecsSinceEpoch(int(timestamp * 1000))
		return mtime_qt.toString(QLocale().dateTimeFormat(QLocale.ShortFormat).replace('yyyy', 'yy'))