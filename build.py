import argparse
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

from src.main.python.fbs_runtime.build_settings import load_build_settings as _load_build_settings


ROOT = Path(__file__).resolve().parent
TARGET_DIR = ROOT / 'target'
SETTINGS_PATH = ROOT / 'src' / 'AppMeta.json'
BUILD_SETTINGS = _load_build_settings(SETTINGS_PATH)
APP_NAME = BUILD_SETTINGS['app_name']
DIST_DIR = TARGET_DIR / APP_NAME
WORK_DIR = TARGET_DIR / '.pyinstaller'
ENVIRONMENT_PATH = ROOT / 'environment.yml'
CONDA_LOCK_PATH = ROOT / 'conda-lock.yml'
SEVEN_ZIP_VERSION = '26.03'
SEVEN_ZIP_PATH = (
	ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' / 'Core' /
	'bin' / 'windows' / '7za.exe'
)
SEVEN_ZIP_RELEASE_URL = (
	f'https://github.com/ip7z/7zip/releases/download/{SEVEN_ZIP_VERSION}'
)
SEVEN_ZIP_ARCHIVE_URL = (
	f'{SEVEN_ZIP_RELEASE_URL}/7z{SEVEN_ZIP_VERSION.replace(".", "")}-extra.7z'
)
SEVEN_ZIP_EXTRACTOR_URL = f'{SEVEN_ZIP_RELEASE_URL}/7zr.exe'
SEVEN_ZIP_ARCHIVE_SHA256 = \
	'191894e6acb3647ffb69ce630479ff318523b2e2b9890aa7f05c1127c2e59b8f'
SEVEN_ZIP_EXTRACTOR_SHA256 = \
	'ad4c82fadcbdf93c03b4fc440f300509c7d60c5c2f4d183e35d9d70d6957037d'
SEVEN_ZIP_BINARY_SHA256 = \
	'edbee35370e14030e4c785cf88200f42dc651c1eb4217c1e3963c38a12f099b0'
EVERYTHING_VERSION = '1.4.1.1032'
EVERYTHING_DIRECTORY = ROOT / 'src/main/resources/base/Plugins/Everything/bin'
EVERYTHING_ARCHIVE_URL = f'https://www.voidtools.com/Everything-{EVERYTHING_VERSION}.x64.zip'
# voidtools has answered HTTP 403 to GitHub-hosted runners; the mirror is an unmodified release asset.
EVERYTHING_ARCHIVE_URLS = (
	EVERYTHING_ARCHIVE_URL,
	'https://github.com/RoyiAvital/RoyiFileManager/releases/download/'
	f'v0.10.2/Everything-{EVERYTHING_VERSION}.x64.zip',
)
EVERYTHING_LICENSE = EVERYTHING_DIRECTORY.parent / 'licenses/Everything.txt'
EVERYTHING_ARCHIVE_SHA256 = \
	'698df475ec44e638f66f1b6a32d28fea613cec78d3b6310e6abe53431eeb940c'
EVERYTHING_BINARY_SHA256 = \
	'f191f756996a14a11e5445fa7103d302efd510cf2fbf920e6c0c8ed51d512e36'
EVERYTHING_LICENSE_SHA256 = \
	'252a9d0a811b6c648202d3660493d859fb0a30a3d520a4d3dbadfec72b6a3910'
DOWNLOAD_SETTLE_SECONDS = 0.25
DOWNLOAD_RETRY_DELAYS = (1, 2, 4)
DOWNLOAD_USER_AGENT = f'{APP_NAME}-build (+https://github.com/RoyiAvital/RoyiFileManager)'
NATIVE_ITEMS_DIRECTORY = ROOT / 'src' / 'main' / 'rust' / 'items'
NATIVE_ITEMS_BINARY = NATIVE_ITEMS_DIRECTORY / '_items.pyd'


def _verify_native_items():
	"""src/main/rust/items/_items.pyd must match its sources per items.sha256
	(Done/DirectoryEnumerator001.md).

	The source digest is line-ending normalised, so Git CRLF/LF conversion cannot
	fail this; a Git LFS pointer in place of the binary is reported as such.
	"""
	sys.path.insert(0, str(NATIVE_ITEMS_DIRECTORY))
	try:
		from items_hashes import check
	finally:
		sys.path.remove(str(NATIVE_ITEMS_DIRECTORY))
	problems = check()
	if problems:
		raise SystemExit('Native item table check failed:\n  ' + '\n  '.join(problems))
	print('Native item tables: src/main/rust/items/_items.pyd matches its sources')


def _require_windows():
	if sys.platform != 'win32':
		raise SystemExit('%s is supported on Windows only.' % APP_NAME)


def _run_restricted(command, environment, log, timeout):
	"""Run capture/smoke children without admin rights, as Everything requires.

	Windows CI runners are elevated, so restrict the current user's token rather
	than bypass Everything's checks. The child must create its own mutable files
	and directories so updating or replacing them does not require admin rights.
	"""
	import msvcrt
	import win32api
	import win32con
	import win32event
	import win32job
	import win32process
	import win32security
	import win32service

	disable_max_privilege, lua_token = 0x1, 0x4
	try:
		with ExitStack() as resources:
			output = resources.enter_context(log.open('wb'))
			input_stream = resources.enter_context(open(os.devnull, 'rb'))
			current = win32security.OpenProcessToken(
				win32api.GetCurrentProcess(), win32con.TOKEN_ALL_ACCESS
			)
			resources.callback(current.Close)
			administrators = win32security.CreateWellKnownSid(
				win32security.WinBuiltinAdministratorsSid
			)
			token = win32security.CreateRestrictedToken(
				current, disable_max_privilege | lua_token,
				[(administrators, 0)], None, None
			)
			resources.callback(token.Close)
			win32security.SetTokenInformation(token, win32security.TokenIntegrityLevel,
				(win32security.ConvertStringSidToSid('S-1-16-8192'), 0x20))
			# Keep new process/thread objects accessible after disabling Administrators.
			# This does not repair permissions on files created by the elevated parent.
			default_dacl = win32security.GetTokenInformation(token, win32security.TokenDefaultDacl)
			if default_dacl is not None:
				user_sid, _ = win32security.GetTokenInformation(token, win32security.TokenUser)
				default_dacl.AddAccessAllowedAce(win32security.ACL_REVISION, win32con.GENERIC_ALL, user_sid)
				win32security.SetTokenInformation(token, win32security.TokenDefaultDacl, default_dacl)
			job = win32job.CreateJobObject(None, '')
			resources.callback(job.Close)
			limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
			limits['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
			win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
			startup = win32process.STARTUPINFO()
			station = win32service.GetUserObjectInformation(
				win32service.GetProcessWindowStation(), win32con.UOI_NAME)
			desktop = win32service.GetUserObjectInformation(
				win32service.GetThreadDesktop(win32api.GetCurrentThreadId()), win32con.UOI_NAME)
			startup.lpDesktop = station + '\\' + desktop
			startup.dwFlags = win32con.STARTF_USESTDHANDLES
			startup.hStdInput = msvcrt.get_osfhandle(input_stream.fileno())
			startup.hStdOutput = startup.hStdError = msvcrt.get_osfhandle(output.fileno())
			for handle in (startup.hStdInput, startup.hStdOutput):
				os.set_handle_inheritable(handle, True)
			process, thread, _, _ = win32process.CreateProcessAsUser(
				token, command[0], subprocess.list2cmdline(command), None, None, True,
				win32con.CREATE_UNICODE_ENVIRONMENT | win32con.CREATE_NO_WINDOW | win32con.CREATE_SUSPENDED,
				{**environment, 'PYTHONIOENCODING': 'utf-8'}, str(ROOT), startup
			)
			resources.callback(process.Close)
			resources.callback(thread.Close)
			try:
				win32job.AssignProcessToJobObject(job, process)
			except BaseException:
				win32api.TerminateProcess(process, 1)
				raise
			win32process.ResumeThread(thread)
			if win32event.WaitForSingleObject(process, int(timeout * 1000)) == win32event.WAIT_TIMEOUT:
				win32job.TerminateJobObject(job, 1)
				win32event.WaitForSingleObject(process, 5000)
				error = subprocess.TimeoutExpired(command, timeout)
				error.add_note('Restricted child desktop: ' + startup.lpDesktop)
				raise error
			return_code = win32process.GetExitCodeProcess(process)
			if return_code:
				raise subprocess.CalledProcessError(return_code, command)
	finally:
		if log.is_file():
			print(log.read_text(encoding='utf-8', errors='replace'), end='', flush=True)


def _sha256(path):
	digest = hashlib.sha256()
	try:
		with path.open('rb') as file:
			for chunk in iter(lambda: file.read(1024 * 1024), b''):
				digest.update(chunk)
	except OSError:
		return None
	return digest.hexdigest()


def _verify_sha256(path, expected, description):
	actual = _sha256(path)
	if actual != expected:
		raise SystemExit(
			f'{description} failed SHA-256 verification: expected {expected}, '
			f'got {actual or "an unreadable file"}.'
		)


def _fetch(url, destination):
	"""Write url to destination, retrying transient HTTP errors."""
	request = Request(url, headers={'User-Agent': DOWNLOAD_USER_AGENT})
	for delay in (*DOWNLOAD_RETRY_DELAYS, None):
		try:
			with urlopen(request, timeout=120) as response, \
					destination.open('wb') as output:
				shutil.copyfileobj(response, output)
				output.flush()
				os.fsync(output.fileno())
			time.sleep(DOWNLOAD_SETTLE_SECONDS)
			return
		except HTTPError as error:
			error.close()
			if error.code not in (408, 429, 500, 502, 503, 504) or delay is None:
				raise
			print(f'HTTP {error.code} downloading {url}; retrying in {delay}s...')
		time.sleep(delay)


def _download(urls, destination, expected_sha256):
	"""Keep the first source, in order, whose file matches the SHA-256 pin."""
	failures = []
	for url in urls:
		verified = False
		try:
			_fetch(url, destination)
			actual = _sha256(destination)
			verified = actual == expected_sha256
			if verified:
				return
			failure = f'SHA-256 {actual or "of an unreadable file"}, expected {expected_sha256}'
		except OSError as error:
			failure = str(error)
		finally:
			if not verified:
				destination.unlink(missing_ok=True)
		failures.append(f'{url}: {failure}')
		print(f'Download rejected: {failures[-1]}')
	raise SystemExit('No source provided a verified download:\n  ' + '\n  '.join(failures))


def _ensure_7za(destination=SEVEN_ZIP_PATH):
	destination = Path(destination)
	if _sha256(destination) == SEVEN_ZIP_BINARY_SHA256:
		return
	print(f'Downloading 7-Zip {SEVEN_ZIP_VERSION} from GitHub...')
	with TemporaryDirectory() as temporary_directory:
		temporary_directory = Path(temporary_directory)
		extractor = temporary_directory / '7zr.exe'
		archive = temporary_directory / '7zip-extra.7z'
		extracted = temporary_directory / 'extracted'
		_download(
			(SEVEN_ZIP_EXTRACTOR_URL,), extractor, SEVEN_ZIP_EXTRACTOR_SHA256
		)
		_download((SEVEN_ZIP_ARCHIVE_URL,), archive, SEVEN_ZIP_ARCHIVE_SHA256)
		subprocess.run(
			[
				str(extractor), 'x', str(archive), f'-o{extracted}', '-y'
			],
			check=True, stdout=subprocess.DEVNULL
		)
		downloaded_7za = extracted / 'x64' / '7za.exe'
		_verify_sha256(
			downloaded_7za, SEVEN_ZIP_BINARY_SHA256,
			'The extracted x64/7za.exe'
		)
		destination.parent.mkdir(parents=True, exist_ok=True)
		temporary_destination = destination.with_suffix('.exe.tmp')
		shutil.copy2(downloaded_7za, temporary_destination)
		temporary_destination.replace(destination)


def _license_sha256(path):
	try:
		return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
	except OSError:
		return None


def _verify_everything_license(path):
	if _license_sha256(path) != EVERYTHING_LICENSE_SHA256:
		raise SystemExit('Everything redistribution license failed SHA-256 verification.')


def _verify_everything(directory):
	directory = Path(directory)
	_verify_sha256(directory / 'Everything.exe', EVERYTHING_BINARY_SHA256,
		f'Everything {EVERYTHING_VERSION} portable executable')
	_verify_everything_license(directory.parent / 'licenses/Everything.txt')


def _ensure_everything(destination=EVERYTHING_DIRECTORY):
	destination = Path(destination)
	_verify_everything_license(EVERYTHING_LICENSE)
	license_destination = destination.parent / 'licenses/Everything.txt'
	needs_binary = _sha256(destination / 'Everything.exe') != EVERYTHING_BINARY_SHA256
	needs_license = _license_sha256(license_destination) != EVERYTHING_LICENSE_SHA256
	if not needs_binary and not needs_license:
		return
	with TemporaryDirectory() as temporary_directory:
		staging = Path(temporary_directory)
		if needs_binary:
			print(f'Downloading verified Everything {EVERYTHING_VERSION} x64 portable runtime...')
			archive = staging / 'Everything.zip'
			_download(EVERYTHING_ARCHIVE_URLS, archive, EVERYTHING_ARCHIVE_SHA256)
			with ZipFile(archive) as zipped, zipped.open('everything.exe') as source, \
					(staging / 'Everything.exe').open('wb') as output:
				shutil.copyfileobj(source, output)
			_verify_sha256(staging / 'Everything.exe', EVERYTHING_BINARY_SHA256,
				'The extracted Everything executable')
		destination.mkdir(parents=True, exist_ok=True)
		for source, target, needed in (
				(staging / 'Everything.exe', destination / 'Everything.exe', needs_binary),
				(EVERYTHING_LICENSE, license_destination, needs_license)):
			if needed:
				target.parent.mkdir(parents=True, exist_ok=True)
				# A sibling inherits the folder ACL; tempfile folders are owner-only on Windows.
				temporary = target.with_name(target.name + '.download')
				try:
					shutil.copy2(source, temporary)
					temporary.replace(target)
				finally:
					temporary.unlink(missing_ok=True)
	_verify_everything(destination)


def _environment():
	environment = os.environ.copy()
	native_bin = Path(sys.prefix) / 'Library' / 'bin'
	if native_bin.is_dir():
		environment['PATH'] = os.pathsep.join(
			[str(native_bin), environment.get('PATH', '')]
		)
	paths = [
		ROOT / 'src' / 'main' / 'python',
		ROOT / 'src' / 'unittest' / 'python',
		ROOT / 'src' / 'integrationtest' / 'python',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' / 'Core',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' /
		'SearchFileFuzzy',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' /
		'Favorites',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' /
		'CalculateFileHash',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' /
		'ChecksumFiles',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' /
		'SearchFiles',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' /
		'FindFiles',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' /
		'ProcessPane',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' /
		'Everything',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' /
		'Robocopy'
	]
	existing = environment.get('PYTHONPATH')
	if existing:
		paths.append(Path(existing))
	environment['PYTHONPATH'] = os.pathsep.join(map(str, paths))
	return environment


def run():
	_require_windows()
	_ensure_7za()
	_ensure_everything()
	main_script = ROOT / 'src' / 'main' / 'python' / 'fman' / 'main.py'
	subprocess.run(
		[sys.executable, str(main_script)], check=True, env=_environment()
	)


def test():
	_require_windows()
	_ensure_7za()
	_ensure_everything()
	_verify_native_items()
	environment = _test_environment()
	test_directories = [
		ROOT / 'src' / 'unittest' / 'python',
		ROOT / 'src' / 'integrationtest' / 'python',
		ROOT / 'src' / 'main' / 'resources' / 'base' / 'Plugins' / 'Core'
	]
	for test_directory in test_directories:
		_run_test_directory(test_directory, environment)


def test_docs():
	"""Documentation gallery captures; the Pages workflow runs them before capturing."""
	_require_windows()
	_run_test_directory(ROOT / 'src' / 'docstest' / 'python', _test_environment())


def test_video():
	"""QuickView's video suite (Done/QuickView006.md). It downloads its clips first, so neither `test`
	nor the GitHub workflows run it."""
	_require_windows()
	_ensure_video_fixtures()
	_run_test_directory(ROOT / 'src' / 'videotest' / 'python', _test_environment())


def _ensure_video_fixtures():
	"""Each clip of the recipe, verified by SHA-256; verified files are reused offline."""
	from src.videotest.python.video_fixtures import DIRECTORY, RECIPE
	DIRECTORY.mkdir(parents=True, exist_ok=True)
	for name, folder, digest, needs in RECIPE:
		if _sha256(DIRECTORY / name) != digest:
			print(f'Downloading {name}', flush=True)
			_download([folder + name], DIRECTORY / name, digest)


def _test_environment():
	environment = _environment()
	environment.setdefault('QT_QPA_PLATFORM', 'offscreen')
	windows_fonts = Path(environment.get('WINDIR', r'C:\Windows')) / 'Fonts'
	if windows_fonts.is_dir():
		environment.setdefault('QT_QPA_FONTDIR', str(windows_fonts))
	return environment


def measure(full=False):
	_require_windows()
	launcher = ROOT / 'src' / 'performancetest' / 'run.py'
	return subprocess.run(
		[sys.executable, str(launcher), 'measure'] + (['--full'] if full else []), cwd=ROOT
	).returncode


def _run_test_directory(test_directory, environment, *, traceback_after=120, timeout=600):
	print('Running tests in %s (timeout: %s seconds)' % (test_directory, timeout), flush=True)
	runner = (
		'import faulthandler, sys, unittest; '
		'faulthandler.dump_traceback_later(%r, repeat=True); '
		'unittest.main(module=None, testRunner=unittest.TextTestRunner('
		'stream=sys.stdout, verbosity=2))'
	) % traceback_after
	return subprocess.run(
		[
			sys.executable, '-X', 'faulthandler', '-u', '-c', runner,
			'discover', '-s', str(test_directory), '-p', 'test*.py'
		],
		check=True, env=environment, timeout=timeout
	)


def clean():
	shutil.rmtree(TARGET_DIR, ignore_errors=True)
	for cache in ROOT.rglob('__pycache__'):
		shutil.rmtree(cache, ignore_errors=True)


def doc():
	subprocess.run(
		[sys.executable, '-m', 'mkdocs', 'build', '--strict'],
		check=True, cwd=ROOT
	)


def _ensure_conda_lock():
	if os.environ.get('CI', '').lower() == 'true':
		if CONDA_LOCK_PATH.is_file():
			return
		raise SystemExit(
			'CI requires the committed conda-lock.yml and will not generate it.'
		)
	if CONDA_LOCK_PATH.is_file() and \
		CONDA_LOCK_PATH.stat().st_mtime_ns >= \
		ENVIRONMENT_PATH.stat().st_mtime_ns:
		return
	conda_lock = shutil.which('conda-lock')
	if conda_lock is None:
		raise SystemExit(
			'conda-lock.yml is missing or outdated, but `conda-lock` is not '
			'available in the active environment.'
		)
	print('Generating conda-lock.yml for win-64...')
	subprocess.run(
		[
			conda_lock, 'lock', '-f', str(ENVIRONMENT_PATH), '-p', 'win-64'
		],
		check=True, cwd=ROOT
	)
	if not CONDA_LOCK_PATH.is_file():
		raise SystemExit('conda-lock did not create conda-lock.yml.')


def _copy_dependency_manifests():
	if not CONDA_LOCK_PATH.is_file():
		raise SystemExit(
			'Missing conda-lock.yml. Run '
			'`conda-lock lock -f environment.yml -p win-64` first.'
		)
	shutil.copy2(ENVIRONMENT_PATH, DIST_DIR)
	shutil.copy2(CONDA_LOCK_PATH, DIST_DIR)


def _remove_previous_freeze():
	if not DIST_DIR.exists():
		return
	try:
		shutil.rmtree(DIST_DIR)
	except PermissionError as error:
		raise SystemExit(
			f'Cannot replace {DIST_DIR}. Close {APP_NAME} and ensure no '
			'terminal has this directory as its current working directory, then '
			'run `python build.py freeze` again.'
		) from error


def freeze():
	_require_windows()
	_ensure_7za()
	_ensure_everything()
	_verify_native_items()
	_ensure_conda_lock()
	_remove_previous_freeze()
	subprocess.run(
		[
			sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
			'--distpath', str(TARGET_DIR),
			'--workpath', str(WORK_DIR),
			str(ROOT / 'application.spec')
		],
		check=True, cwd=ROOT, env=_environment()
	)
	_verify_bundled_plugins()
	(DIST_DIR / 'UserSettings').mkdir(exist_ok=True)
	_copy_dependency_manifests()


def smoke_everything():
	_require_windows()
	_verify_native_items_packaged()
	plugin = DIST_DIR / '_internal/resources/Plugins/Everything'
	_verify_everything(plugin / 'bin')
	environment = _environment()
	environment['PYTHONPATH'] = str(plugin) + os.pathsep + environment['PYTHONPATH']
	local = ROOT / 'UserSettings' / 'Local'
	local.mkdir(parents=True, exist_ok=True)
	_run_restricted([
		sys.executable, '-X', 'faulthandler', '-u', '-m',
		'fman_integrationtest.everything_smoke', '--exe', str(plugin / 'bin/Everything.exe'),
	], environment, local / 'EverythingSmoke.log', 180)


def package():
	_require_windows()
	if not DIST_DIR.is_dir():
		raise SystemExit('Run `python build.py freeze` first.')
	_verify_everything(DIST_DIR / '_internal/resources/Plugins/Everything/bin')
	_verify_native_items_packaged()
	_verify_bundled_plugins()
	_verify_pdf_helper_packaged()
	_verify_csv_helper_packaged()
	_verify_video_packaged()
	_copy_dependency_manifests()
	version = BUILD_SETTINGS['version']
	archive = TARGET_DIR / f'{APP_NAME}-{version}-windows-x86_64.zip'
	with ZipFile(archive, 'w', ZIP_DEFLATED) as zip_file:
		for path in sorted(DIST_DIR.rglob('*')):
			archive_path = Path(DIST_DIR.name) / path.relative_to(DIST_DIR)
			if path.is_dir():
				zip_file.writestr(archive_path.as_posix() + '/', '')
			else:
				zip_file.write(path, archive_path.as_posix())
	print(archive)


def publish():
	clean()
	freeze()
	package()


def _verify_native_items_packaged():
	"""The frozen tree carries the module where fman.impl.native loads it, byte-identical to the verified pair."""
	_verify_native_items()
	packaged = DIST_DIR / '_internal/_items.pyd'
	expected = _sha256(NATIVE_ITEMS_BINARY)
	if expected is None or _sha256(packaged) != expected:
		raise SystemExit(f'{packaged} is missing or differs from {NATIVE_ITEMS_BINARY}.')


def _verify_video_packaged():
	"""QuickView's videos need Qt's multimedia module with its Media Foundation and audio plug-ins, and
	Windows' property system (Done/QuickView006.md). Nothing is played or downloaded."""
	internal = DIST_DIR / '_internal'
	plugins = 'PyQt5/Qt5/plugins/'
	required = ('PyQt5/QtMultimedia.pyd', 'Qt5Multimedia*.dll', plugins + 'mediaservice/wmfengine.dll',
		plugins + 'audio/qtaudio_wasapi.dll', plugins + 'audio/qtaudio_windows.dll', 'win32com/propsys/propsys.pyd')
	missing = [pattern for pattern in required if not any(internal.glob(pattern))]
	if missing:
		raise SystemExit('The frozen build lacks files QuickView needs for videos: %s. '
			'Check the hidden imports in application.spec.' % ', '.join(missing))


def _verify_bundled_plugins():
	"""Every plug-in under plugins/ is frozen into resources/Plugins with identical files."""
	sources = sorted(path for path in (ROOT / 'plugins').iterdir() if path.is_dir())
	if not sources:
		raise SystemExit(f'No bundled plug-ins found under {ROOT / "plugins"}.')
	for source in sources:
		files = [path for path in source.rglob('*') if path.is_file() and '__pycache__' not in path.parts]
		for path in files:
			packaged = DIST_DIR / '_internal/resources/Plugins' / source.name / path.relative_to(source)
			if _sha256(packaged) != _sha256(path):
				raise SystemExit(f'{packaged} is missing or differs from {path}. '
					f'List plugins/{source.name} in the application.spec datas.')


def _pdf_smoke_fixture(sizes=((200, 200), (300, 150)), rotation=0):
	objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'']
	pages = []
	for index, (width, height) in enumerate(sizes):
		page_id = len(objects) + 1
		pages.append('%d 0 R' % page_id)
		color = '1 0 0' if index % 2 == 0 else '0 1 0'
		content = ('%s rg 0 0 %d %d re f\n' % (color, width, height)).encode('ascii')
		objects.append(('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] '
			'/Rotate %d /Resources << >> /Contents %d 0 R >>' %
			(width, height, rotation, page_id + 1)).encode('ascii'))
		objects.append(b'<< /Length ' + str(len(content)).encode('ascii') + b' >>\nstream\n' + content + b'endstream')
	objects[1] = ('<< /Type /Pages /Kids [%s] /Count %d >>' % (' '.join(pages), len(pages))).encode('ascii')
	output = bytearray(b'%PDF-1.4\n')
	offsets = [0]
	for number, content in enumerate(objects, 1):
		offsets.append(len(output))
		output.extend(('%d 0 obj\n' % number).encode('ascii') + content + b'\nendobj\n')
	xref = len(output)
	output.extend(('xref\n0 %d\n0000000000 65535 f \n' % len(offsets)).encode('ascii'))
	for offset in offsets[1:]:
		output.extend(('%010d 00000 n \n' % offset).encode('ascii'))
	output.extend(('trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(offsets), xref)).encode('ascii'))
	return bytes(output)


def _verify_pdf_helper_packaged():
	from src.main.python._quick_view_pdf_worker import FrameDecoder, PdfError, encode_frame
	executable = DIST_DIR / (APP_NAME + '.exe')
	if not executable.is_file():
		raise SystemExit(f'Packaged PDF helper is missing: {executable}')
	environment = {name: value for name, value in os.environ.items()
		if not name.upper().startswith(('PYTHON', 'CONDA', '_PYI', 'PYINSTALLER'))
		and name.upper() != 'PATH'}
	windows = Path(os.environ['SYSTEMROOT'])
	environment['PATH'] = os.pathsep.join((str(windows / 'System32'), str(windows)))
	try:
		with TemporaryDirectory(prefix='PdfSmoke-') as temporary:
			path = Path(temporary) / 'preview.pdf'
			path.write_bytes(_pdf_smoke_fixture())
			commands = [dict(type='open', path=str(path)),
				dict(type='render', page=0, width=200, height=200),
				dict(type='render', page=1, width=300, height=150), dict(type='close')]
			request = b''.join(encode_frame(dict(command, epoch=1, generation=1,
				operation=operation, revision=0)) for operation, command in enumerate(commands, 1))
			result = subprocess.run([str(executable), '--quick-view-pdf-worker'],
				input=request, capture_output=True, check=True, cwd=DIST_DIR,
				env=environment, timeout=30)
		decoder = FrameDecoder()
		frames = decoder.feed(result.stdout)
		decoder.finish()
		if [header.get('type') for header, payload in frames] != ['ready', 'document', 'page', 'page']:
			raise ValueError('Expected ready, document and two page replies')
		document = frames[1][0]
		if frames[0][1] or frames[1][1] or document.get('sizes') != [[200, 200], [300, 150]]:
			raise ValueError('Invalid two-page PDF metadata')
		fingerprint = document.get('fingerprint')
		if not isinstance(fingerprint, list) or len(fingerprint) != 4 or any(type(value) is not int for value in fingerprint):
			raise ValueError('Invalid PDF snapshot fingerprint')
		for operation, (header, payload) in enumerate(frames[1:], 1):
			expected = dict(epoch=1, generation=1, operation=operation, revision=0)
			if any(type(header.get(name)) is not int or header[name] != value for name, value in expected.items()):
				raise ValueError('PDF reply identity mismatch')
		for page, ((header, pixels), (width, height), color) in enumerate(zip(
			frames[2:], ((200, 200), (300, 150)), (b'\x00\x00\xff\xff', b'\x00\xff\x00\xff'))):
			expected = dict(page=page, width=width, height=height, stride=width * 4)
			if any(type(header.get(name)) is not int or header[name] != value for name, value in expected.items()):
				raise ValueError('PDF raster geometry mismatch')
			if header.get('fingerprint') != fingerprint or len(pixels) != width * height * 4:
				raise ValueError('PDF raster fingerprint or byte length mismatch')
			offset = (height // 2 * width + width // 2) * 4
			if pixels[offset:offset + 4] != color:
				raise ValueError('PDF page center pixel mismatch')
	except (OSError, subprocess.SubprocessError, PdfError, ValueError) as error:
		raise SystemExit(f'Packaged PDF helper smoke failed: {error}') from error
	print('Packaged PDF helper smoke passed (two pages, red/green pixels).')


def _verify_csv_helper_packaged():
	"""The frozen executable runs the offline DuckDB Table View helper with a restricted environment."""
	import json
	from src.main.python._quick_view_pdf_worker import FrameDecoder, PdfError, encode_frame
	executable = DIST_DIR / (APP_NAME + '.exe')
	environment = {name: value for name, value in os.environ.items()
		if not name.upper().startswith(('PYTHON', 'CONDA', '_PYI', 'PYINSTALLER'))
		and name.upper() != 'PATH'}
	windows = Path(os.environ['SYSTEMROOT'])
	environment['PATH'] = os.pathsep.join((str(windows / 'System32'), str(windows)))
	try:
		with TemporaryDirectory(prefix='CsvSmoke-') as temporary:
			path = Path(temporary) / 'table.csv'
			path.write_bytes('name;value\r\nalpha;"1;2"\r\nStra\u00dfe;\r\n'.encode('utf-8'))
			commands = [dict(type='open', path=str(path), limit=512000000, memory=128, options={},
				cache=str(Path(temporary) / 'cache')), dict(type='query', filters=[[0, 'substring', 'STRASSE']], text='', sort=None),
				dict(type='page', start=0, count=10), dict(type='close')]
			request = b''.join(encode_frame(dict(command, epoch=1, generation=1,
				operation=operation, revision=0)) for operation, command in enumerate(commands, 1))
			result = subprocess.run([str(executable), '--quick-view-csv-worker'],
				input=request, capture_output=True, check=True, cwd=DIST_DIR, env=environment, timeout=60)
		decoder = FrameDecoder()
		frames = decoder.feed(result.stdout)
		decoder.finish()
		kinds = [header.get('type') for header, payload in frames]
		if kinds != ['ready', 'preview', 'imported', 'projection', 'page']:
			raise ValueError('Unexpected helper replies: %s %s' % (kinds, [header.get('message') for header, _ in frames]))
		if frames[1][0].get('labels') != ['name', 'value'] or frames[2][0].get('count') != 2 or frames[3][0].get('count') != 1:
			raise ValueError('Invalid table metadata')
		if json.loads(frames[4][1])['rows'] != [[2, ['Stra\u00dfe', ''], []]]:
			raise ValueError('Invalid filtered page')
	except (OSError, subprocess.SubprocessError, PdfError, ValueError, KeyError) as error:
		raise SystemExit(f'Packaged CSV helper smoke failed: {error}') from error
	print('Packaged CSV helper smoke passed (strict import, Unicode fold filter).')


COMMANDS = {
	'clean': clean,
	'doc': doc,
	'freeze': freeze,
	'measure': measure,
	'package': package,
	'publish': publish,
	'release': publish,
	'run': run,
	'smoke-everything': smoke_everything,
	'test': test,
	'test-docs': test_docs,
	'test-video': test_video
}


def main(argv=None):
	parser = argparse.ArgumentParser(description='Build %s.' % APP_NAME)
	commands = parser.add_subparsers(dest='command', required=True)
	for command in sorted(COMMANDS):
		command_parser = commands.add_parser(command)
		if command == 'measure':
			command_parser.add_argument('--full', action='store_true', help='Include medium-folder benchmarks')
	args = parser.parse_args(argv)
	if args.command == 'measure':
		return COMMANDS[args.command](full=args.full)
	return COMMANDS[args.command]()


if __name__ == '__main__':
	sys.exit(main())