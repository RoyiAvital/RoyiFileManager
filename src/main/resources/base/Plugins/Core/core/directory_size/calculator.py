from dataclasses import dataclass
from stat import S_ISDIR, S_ISLNK
from time import monotonic

import os


@dataclass(frozen=True)
class DirSize:
	size_bytes: int | None = 0
	files: int = 0
	entries: int = 0
	complete: bool = False
	capped: bool = False
	errors: bool = False
	skipped_link: bool = False


def walk_directory(path, max_files, check, clock=monotonic):
	check()
	try:
		info = os.lstat(path)
		if S_ISLNK(info.st_mode) or os.path.isjunction(path):
			yield DirSize(None, complete=True, skipped_link=True)
			return
		if not S_ISDIR(info.st_mode):
			raise NotADirectoryError(path)
	except OSError:
		yield DirSize(None, complete=True, errors=True)
		return
	size_bytes = files = entries = 0
	errors = False
	pending = [os.fspath(path)]
	last_progress = clock()
	while pending:
		check()
		directory = pending.pop()
		try:
			with os.scandir(directory) as children:
				for entry in children:
					if entries % 256 == 0:
						check()
					entries += 1
					try:
						if entry.is_symlink() or entry.is_junction():
							continue
						if entry.is_dir(follow_symlinks=False):
							pending.append(entry.path)
						elif entry.is_file(follow_symlinks=False):
							if max_files and files >= max_files:
								yield DirSize(size_bytes, files, entries, True, True, errors)
								return
							size_bytes += entry.stat(follow_symlinks=False).st_size
							files += 1
					except OSError:
						errors = True
					if clock() - last_progress >= .2:
						check()
						yield DirSize(size_bytes, files, entries, errors=errors)
						last_progress = clock()
		except InterruptedError:
			raise
		except OSError:
			if directory == os.fspath(path):
				yield DirSize(None, complete=True, errors=True)
				return
			errors = True
	check()
	yield DirSize(size_bytes, files, entries, True, errors=errors)


def scan_folders(paths, max_files, check, publish, clock=monotonic):
	"""The sizes of the folders `paths` (Done/FSPaneArch007.md, part 5): each outermost one
	is walked once, and the folders inside it are totaled by the same walk. A walk that
	cannot total them (its folder is a link or unreadable, or the file limit cut it short)
	leaves them to walks of their own. Calls publish({path: DirSize}) at most every 0.2 s
	and at the end."""
	changed = {}
	last_publish = clock() - .2
	groups = list(_outermost(paths).items())
	while groups:
		outer, inner = groups.pop(0)
		reached = set()
		for path, result in walk_folders(outer, inner, max_files, check, clock):
			changed[path] = result
			if path != outer:
				reached.add(os.path.normcase(path))
			if clock() - last_publish >= .2:
				check()
				publish(dict(changed))
				changed.clear()
				last_publish = clock()
		left = [path for path in inner if os.path.normcase(path) not in reached]
		if left:
			groups.extend(_outermost(left).items())
	check()
	if changed:
		publish(changed)


def outermost(paths):
	"""The folders of `paths` that no other one holds."""
	return list(_outermost(paths))


def _outermost(paths):
	"""{folder of `paths` that no other one holds: the paths inside it}."""
	groups = {}
	for path in sorted(set(paths), key=lambda path: path.count('\\')):
		parts = os.path.normcase(path).split('\\')
		for count in range(1, len(parts)):
			group = groups.get('\\'.join(parts[:count]))
			if group is not None:
				group[1].append(path)
				break
		else:
			groups['\\'.join(parts)] = (path, [])
	return dict(groups.values())


def walk_folders(path, inner, max_files, check, clock=monotonic):
	"""Walk `path` as walk_directory does and total the folders `inner` (inside it) on the
	way: yields (path, DirSize), the walk's progress of `path`, then the final sizes of
	`path` and of the inner folders it walked whole. It yields none for an inner folder
	behind a link, and none at all for inner folders when `path` is a link, cannot be
	read or reaches the file limit."""
	if not inner:
		for result in walk_directory(path, max_files, check, clock):
			yield path, result
		return
	check()
	try:
		info = os.lstat(path)
		if S_ISLNK(info.st_mode) or os.path.isjunction(path):
			yield path, DirSize(None, complete=True, skipped_link=True)
			return
		if not S_ISDIR(info.st_mode):
			raise NotADirectoryError(path)
	except OSError:
		yield path, DirSize(None, complete=True, errors=True)
		return
	wanted = {os.path.normcase(folder): folder for folder in inner}
	# Per inner folder reached: [bytes, files, entries, errors, readable].
	totals = {}
	size_bytes = files = entries = 0
	errors = False
	root = os.fspath(path)
	pending = [(root, ())]
	last_progress = clock()
	while pending:
		check()
		directory, owners = pending.pop()
		try:
			with os.scandir(directory) as children:
				for entry in children:
					if entries % 256 == 0:
						check()
					entries += 1
					for owner in owners:
						totals[owner][2] += 1
					try:
						if entry.is_symlink() or entry.is_junction():
							key = os.path.normcase(entry.path)
							if key in wanted:
								totals[key] = 'link'
							continue
						if entry.is_dir(follow_symlinks=False):
							key = os.path.normcase(entry.path)
							if key in wanted:
								totals[key] = [0, 0, 0, False, True]
								pending.append((entry.path, owners + (key,)))
							else:
								pending.append((entry.path, owners))
						elif entry.is_file(follow_symlinks=False):
							if max_files and files >= max_files:
								# The inner folders' sizes are not known whole: they get walks of their own.
								yield path, DirSize(size_bytes, files, entries, True, True, errors)
								return
							size = entry.stat(follow_symlinks=False).st_size
							size_bytes += size
							files += 1
							for owner in owners:
								totals[owner][0] += size
								totals[owner][1] += 1
					except OSError:
						errors = True
						for owner in owners:
							totals[owner][3] = True
					if clock() - last_progress >= .2:
						check()
						yield path, DirSize(size_bytes, files, entries, errors=errors)
						last_progress = clock()
		except InterruptedError:
			raise
		except OSError:
			if directory == root:
				yield path, DirSize(None, complete=True, errors=True)
				return
			errors = True
			for owner in owners:
				totals[owner][3] = True
			if owners and os.path.normcase(directory) == owners[-1]:
				totals[owners[-1]][4] = False
	check()
	yield path, DirSize(size_bytes, files, entries, True, errors=errors)
	for key, total in totals.items():
		if total == 'link':
			yield wanted[key], DirSize(None, complete=True, skipped_link=True)
		elif not total[4]:
			yield wanted[key], DirSize(None, complete=True, errors=True)
		else:
			yield wanted[key], DirSize(total[0], total[1], total[2], True, errors=total[3])