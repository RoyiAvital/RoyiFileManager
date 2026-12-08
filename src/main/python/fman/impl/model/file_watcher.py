from contextlib import contextmanager
from fman.impl.journal import ENTRY, LOCATION, concerns
from threading import Lock, local
from weakref import WeakSet

SETTINGS = 'AppSettings.yaml'
LIVE_REFRESH = 'live_refresh_during_file_operations'

_state = local()

def live_refresh_enabled():
	"""Return the Core setting; missing or invalid values keep live refresh on."""
	try:
		settings = _load_settings()
	except (OSError, ValueError):
		return True
	value = settings.get(LIVE_REFRESH, True) if isinstance(settings, dict) else True
	return value if isinstance(value, bool) else True

def _load_settings():
	# Never creates the application context: tasks also run in tests and tools without one.
	from fman.impl.application_context import get_existing_application_context
	context = get_existing_application_context()
	return {} if context is None else context.config.load_json(SETTINGS, {})

@contextmanager
def deferred_refresh(defer=True):
	"""Defer pane reloads raised on this thread until the outermost scope exits."""
	if not defer or getattr(_state, 'models', None) is not None:
		yield
		return
	_state.models, _state.calls = WeakSet(), {}
	try:
		yield
	finally:
		models, _state.models = list(_state.models), None
		calls, _state.calls = _state.calls, None
		for model in models:
			try:
				model.reload()
			except RuntimeError:
				pass # Qt object already deleted
		for call, items in calls.items():
			call(items)

def defer_call(call, items):
	"""Inside this thread's deferred_refresh scope, call `call` once with every item deferred
	to it when the scope exits, and return True; outside one, False."""
	calls = getattr(_state, 'calls', None)
	if calls is None:
		return False
	calls.setdefault(call, set()).update(items)
	return True

def _defer(model):
	models = getattr(_state, 'models', None)
	if models is None:
		return False
	models.add(model)
	return True

class FileWatcher:
	"""Reloads its model for records that concern the model's location
	(Done/FSPaneArch004.md), and keeps the provider watching it meanwhile."""
	def __init__(self, fs, model):
		self._fs = fs
		self._model = model
		self._lock = Lock()
		self._watch = None
	def start(self):
		with self._lock:
			location = self._model.get_location()
			self._location, self._key = location, location.lower()
			self._fs.journal.subscribe(self._on_record)
			try:
				self._watch = self._fs.watch(location)
			except BaseException:
				self._fs.journal.unsubscribe(self._on_record)
				raise
	def shutdown(self):
		with self._lock:
			self._fs.journal.unsubscribe(self._on_record)
			watch, self._watch = self._watch, None
		if watch is not None:
			watch.release()
	def _on_record(self, record):
		kind = concerns(record, self._location, self._key)
		if (kind is ENTRY or kind is LOCATION) and not _defer(self._model):
			try:
				self._model.reload()
			except RuntimeError:
				pass # Qt object already deleted