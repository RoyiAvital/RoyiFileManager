[![Visitors](https://api.visitorbadge.io/api/combined?path=https%3A%2F%2Fgithub.com%2FRoyiAvital%2FStackExchangeCodes&labelColor=%23f47373&countColor=%23555555&style=plastic)](https://github.com/RoyiAvital/RoyiFileManager) <!-- https://www.visitorbadge.io -->

# RoyiFileManager - Development

## Development

Install a conda package manager then create the environment:

```powershell
conda env create -f environment.yml
conda activate RoyiFileManager
python build.py run
```

After updating an existing checkout, refresh its runtime dependencies with
`conda env update -f environment.yml` before running it.

The lock can also be generated manually:

```powershell
conda-lock lock -f environment.yml -p win-64
```

## Planning and Implementation Workflow

The [`Plan.md`](Plan.md) file is the task index. Each pending task has one standalone
document under [Plan](Plan/), and completed tasks move to [Done](Done/). Task
documents record design and review provenance, alternatives, runtime effects,
tests, acceptance criteria, implementation provenance, and validation results.

Repository-wide contribution and task-lifecycle requirements are defined in
[AGENTS.md](AGENTS.md). Completed user-visible work must also be reflected in
[CHANGELOG.md](CHANGELOG.md).

## Tests and Packaging

```powershell
python build.py doc
python build.py test
python build.py test-docs
python build.py test-video
python build.py freeze
python build.py smoke-everything
python build.py package
```

`doc` builds the documentation in strict mode. `test` checks application behavior and release/build inputs.
`freeze` embeds File Version, Product Version, Product Name and File Description
from [`src/AppMeta.json`](src/AppMeta.json) into the executable's Windows version
resource. Update that file only; no separate version file is needed. `version`
must contain three or four dot-separated integers from 0 to 65535, optionally
followed by a prerelease suffix such as `-rc.1`. File Version and Product Version
preserve the full string unchanged. Only Windows' binary version fields use four
numeric components (`0.20.4` becomes `0.20.4.0`). Prerelease executables also carry
the Windows prerelease flag.

`test-docs` runs the documentation gallery capture tests in `src/docstest`; the Pages
workflow runs it before capturing, and `test` does not. Benchmark harnesses,
synthetic performance fixtures, report generation and standalone PoCs are outside
normal discovery and CI. Their optional [development-tool checks](src/performancetest/README.md#development-tool-checks)
run separately; they are not release validation.

`test-video` runs QuickView's video suite in `src/videotest` against real clips.
It first downloads ten clips, about 3.2 MB, into `target/video-fixtures` and checks
each by SHA-256; the recipe is in
[`video_fixtures.py`](src/videotest/python/video_fixtures.py). Verified clips are
reused offline and are never committed. Neither `test` nor the GitHub workflows run
it: run it after changing video code. Cases whose clip needs a Microsoft Store
extension (HEVC, VP9, AV1, Opus) skip when Windows lacks the decoder. Set
`VIDEO_TEST_RECYCLE_BIN=1` to include two cases that send test files to the Recycle
Bin.

`test` prints each test name as it runs. Each discovery group emits Python
thread stacks every two minutes while still running and has a ten-minute timeout.
For a stalled CI run, use the last test name and thread dump to locate the wait;
the full GitHub Actions build also has a sixty-minute job limit.

`run`, `test`, and `freeze` download the pinned x64 `7za.exe` from the official
7-Zip distribution when it is not already present under the Core plug-in.
They also verify/provision Everything 1.4.1.1032 x64 from the official portable
ZIP under `Plugins/Everything/bin`, with the reviewed repository-owned license
under `Plugins/Everything/licenses`.
The archive, executable and license are SHA-256 pinned. No installer or SDK DLL
is used. `publish`/`release` inherit this through `freeze`; `package` only verifies
the frozen Everything files, and `clean`/`doc` do not download dependencies.
These commands therefore require internet access on their first run; verified
cached files can be reused offline.
Transient HTTP download failures are retried three times, after 1, 2, and 4
seconds. SHA-256 checks remain mandatory. Sources are tried in order; a source
with a permanent HTTP error, network error or hash mismatch is rejected and the
next one is tried. The build fails only when no source provides a verified file.

`test`, `freeze` and `package` also check that the native item table module
`src/main/rust/items/_items.pyd` (Git LFS) matches its Rust sources per
`items.sha256`, and `package` checks the frozen copy. Rebuilding it needs the
pinned Rust toolchain and a MinGW-w64 GCC on `PATH`; see
[the crate README](src/main/rust/items/README.md).
Everything falls back to an unmodified copy of the official ZIP, attached to
this repository's [v0.10.2 release](https://github.com/RoyiAvital/RoyiFileManager/releases/tag/v0.10.2),
because voidtools has answered HTTP 403 to GitHub-hosted runners. 7-Zip has one source.
A persistent outage of every source still requires a later retry of the workflow.

When `EVERYTHING_VERSION` changes, attach the new official ZIP to a release,
unmodified, and update the mirror URL in `EVERYTHING_ARCHIVE_URLS`. Check its
SHA-256 against `EVERYTHING_ARCHIVE_SHA256` before uploading:

```powershell
$version = '1.4.1.1032'
$zip = "target/Everything-$version.x64.zip"
Invoke-WebRequest "https://www.voidtools.com/Everything-$version.x64.zip" -OutFile $zip
(Get-FileHash $zip -Algorithm SHA256).Hash
```

Focused Everything checks use `build._environment()` for the child process:

```powershell
@'
import build, subprocess, sys
sys.exit(subprocess.run([
   sys.executable, '-m', 'unittest',
   'fman_unittest.test_everything'
], env=build._environment()).returncode)
'@ | python -
```

Using the same launcher, replace the child arguments with
`-m fman_integrationtest.qt_runner fman_integrationtest.test_qt.EverythingIT`
for Qt integration, or `-m fman_integrationtest.everything_smoke` for the isolated
live portable-runtime check and 30 warm IPC timings. The latter uses temporary
state under `UserSettings/Local` and never controls the unnamed instance.

`-m fman_integrationtest.explorer_archive_smoke` (with `QT_QPA_PLATFORM=windows`)
pastes and drops items from Explorer's ZIP view, and drops a folder from its view
of a `.tar.gz` with `./` names, into a real application. It checks the extracted
bytes, the prompts and that both archives are unchanged; the `.tar.gz` part is
skipped where Explorer cannot open that type. It replaces the current clipboard contents.

After freezing, `python build.py smoke-everything` verifies the bundled executable
and license, then runs the same live check using the frozen Everything plug-in
files and the development interpreter. It uses a restricted, medium-integrity
Windows token even on an administrator CI runner; it never bypasses the plug-in's
admin/AppData checks. Output is retained in `UserSettings/Local/EverythingSmoke.log`.
The check is offline and does not rebuild or modify the frozen files. It does not
replace a frozen application UI smoke test. Release CI requires it before packaging.

Content search uses conda-forge's installed `bin/rg.exe` from the active Python
prefix. PyInstaller bundles it with the notices under
[SearchFiles/licenses](src/main/resources/base/Plugins/SearchFiles/licenses),
without requiring the conda package cache. Refresh these notices when updating
ripgrep in the lock file. There are no custom downloads, version/hash checks or
integrity manifests. Packaged searches use the bundled executable, not a system
`rg` or Python installation.

Find Files similarly uses conda-forge's `bin/fd.exe` and bundles it with
[fd notices](src/main/resources/base/Plugins/FindFiles/licenses). Refresh those
notices when updating `fd-find` in the lock file.

`freeze` creates a PyInstaller onedir build. `package` produces
`target/RoyiFileManager-<version>-windows-x86_64.zip` with an empty
`UserSettings` directory. Both outputs include `environment.yml` and the
generated `conda-lock.yml`. Extract the archive to a writable directory before
running it.

Every folder under [plugins](plugins) (Batch File Renamer, File Attributes
Editor) must be listed in the `application.spec` datas. `freeze` and `package`
stop when a frozen copy under `_internal/resources/Plugins` is missing or differs
from its source, so the GitHub release build cannot ship without them.

All mutable application data is stored in `UserSettings` beside the
executable. Development and tests can override this path with the
`ROYIFILEMANAGER_USER_SETTINGS` environment variable.

RoyiFileManager does not intentionally write to the Windows Registry. Release
validation should confirm this with Process Monitor, filtering on the
RoyiFileManager process and Registry write operations.

## Releasing

Releases are built by the `Release` GitHub Actions workflow
(`.github/workflows/release.yml`). It never runs on ordinary pushes; it runs
only when a version tag is pushed:

1. Set `version` in `src/AppMeta.json`.
2. In `CHANGELOG.md`, add `## [X.Y.Z]` below the first section,
   `## [Unreleased]`, and move this release's entries into it. A
   ` - YYYY-MM-DD` date suffix is optional. Section bodies are free-form and
   may be empty; no `API compatibility:` statement is required.
3. Commit (`Release vX.Y.Z`), Tag and push.

   ```powershell
   git add -A
   git commit -m "Release vX.Y.Z"
   git push origin main
   git tag -a vX.Y.Z -m "RoyiFileManager vX.Y.Z"
   git push origin vX.Y.Z
   ```

The workflow verifies that the tag matches `version`, that `## [Unreleased]`
is the first changelog section and that a matching `## [X.Y.Z]` section exists.
It runs `python build.py test`, `freeze`, `smoke-everything` and `package`, then publishes a GitHub
release whose notes are that version's section and whose assets are the ZIP
and its SHA-256. Draft entries under `Unreleased` are not included in the
release notes. Tags with a suffix (`v1.0.0-rc.1`) are published as pre-releases.

The Freeze step embeds the version automatically through `application.spec`.
It reads `src/AppMeta.json` directly, without deriving or overriding metadata
from the tag. Both version strings retain the value in that file, including a
prerelease suffix. No separate embedding step or manual executable edit is needed.

Run the workflow manually from the Actions tab (`workflow_dispatch`) to build
without publishing; the ZIP is then available as a workflow artifact. The
changelog check can be previewed locally:

```powershell
python .github/scripts/release_notes.py --version X.Y.Z
```

### Retrying a Failed Release

In case of a failure of the GitHub Action, assuming fix is applied run:

```powershell
git add -A
git commit -m "Release vX.Y.Z"
git push origin main
git tag -f -a vX.Y.Z -m "RoyiFileManager vX.Y.Z"
git push --force origin refs/tags/vX.Y.Z
```

An alternative:

```powershell
$token = Read-Host "GitHub token" -AsSecureString
$credential = New-Object System.Net.NetworkCredential('', $token)

Invoke-RestMethod -Method Post `
  -Uri 'https://api.github.com/repos/RoyiAvital/RoyiFileManager/actions/workflows/release.yml/dispatches' `
  -Headers @{
    Authorization = "Bearer $($credential.Password)"
    Accept = 'application/vnd.github+json'
  } `
  -ContentType 'application/json' `
  -Body '{"ref":"vX.Y.Z"}'
```

## Miscellaneous Scripts

Developer utilities that are not included in release packages live under
`src/misc`.

### Checksum Reference Fixtures

Run `python src/misc/generate_checksum_fixtures.py <empty-directory>` to create
the deterministic checksum corpus directly in that directory, including 26 root
files and nested folders. In Total Commander, select the fixture files/folders,
excluding any existing checksum manifests, and save recursive manifests in the
root. Record the TC version and encoding/Unix-format options. The generator
refuses nonempty targets; `--verify` allows root-level checksum reference files
without changing them and rejects other unexpected entries. See the
[checksum task](Done/ChecksumFiles.md) for coverage and reference-test integration.

Five TC reference manifests are preserved byte-exactly in a
[JSON fixture](src/unittest/resources/ChecksumFiles/v2/references.json). Tests
regenerate all 83 files in temporary directories and compare 415 digests without
requiring the original folder or a Total Commander installation.

Focused check: `python -m unittest src.unittest.python.fman_unittest.test_checksum_fixtures -v`.

The implementation lives alongside the other bundled plug-ins under
[ChecksumFiles](src/main/resources/base/Plugins/ChecksumFiles/README.md).
Source runs use the environment's BLAKE3 dependency. The PyInstaller spec validates
the pinned native files and collects them and their license into the plug-in's
private package. Normal `python build.py freeze` includes the complete plug-in;
do not install a second copy under `UserSettings/Plugins/Third-party`.
Check the implementation with the repository environment, without the full suite:

```powershell
python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'src.unittest.python.fman_unittest.test_checksum_files', 'src.unittest.python.fman_unittest.test_checksum_fixtures', 'fman_integrationtest.impl.plugins.test_checksum_files_plugin', 'fman_integrationtest.test_qt.ChecksumFilesIT'], env=build._environment()).returncode)"
```

Set `CHECKSUM_FILES_PORTABLE_EXE` to an existing portable executable to include
the frozen-host smoke; otherwise that one test skips. It copies the host into a
temporary directory, replaces only that copy's ChecksumFiles resources with the
current spec's collected files, uses isolated settings and removes development
Python paths. Source and frozen probes check bundled discovery, both commands,
all backends and continued hashing after user-plugin reload. The original host
is untouched. This tests collected resources in an existing host, not a new freeze.
Exact executed configurations and remaining gates are recorded in the
[task's validation results](Done/ChecksumFiles.md#validation-results).

### Documentation Screenshots

[generate_docs_screenshots.py](src/misc/generate_docs_screenshots.py) creates
repeatable documentation screenshots using only public locations under `C:\`
and `C:\Windows`. Source mode captures the main window, Command Center,
Find a Location, Pane History, Entry Badges, pane filtering, image and Python QuickView, recursive fuzzy find, Everything, Search Files,
Find Files, the Search Strip, Favorites, directory sizes, File Hash, Checksum Files, the process pane,
Batch File Renamer, Edit attributes and the
Pack prompt. Command Center and Find a Location include the full application.
Favorites and directory sizes use seeded settings in their isolated `UserSettings`;
the process pane is filtered to `svchost`, and the Pack prompt is canceled.
Python QuickView uses a generated sample under the screenshot work directory,
waits for syntax colors, and captures the whole application. Its source location
label reads "Python sample" during the capture so no working path is shown.
Checksum Files generates and verifies three sample files in the isolated work
directory. Two results-window captures show the empty-background and file-row
menus, highlighting Show all results and Show only mismatches respectively.
Both actions are exercised; only relative sample paths appear in these images.
The Search Strip captures run **Find files (fd)** with `img ext:jpg size:>500k` in
`C:\Windows\Web`, then open its options sheet on Size, and **Search files (rg)** with the
regular expression `localhost|loopback` in `C:\Windows\System32\drivers\etc`. Each waits for
the whole result and fails on an empty or incomplete one.
Everything captures two live queries against only `C:\Windows\Web` and
`C:\Windows\Fonts`, using isolated settings and a private named instance.
The queries combine extension lists, size comparisons, path filtering, grouped OR
and exclusions; result predicates, metadata, highlights and query fit are checked
before capture. Source mode verifies/provisions the pinned portable Everything
dependency through the existing build helper. The instance stops on application exit.
The Everything folder-manager capture shows only the configured root rows and
asserts that opening the manager does not start the Everything service.
Source mode uses the Qt smoke-test approach and captures widgets directly.
The parent removes stale capture directories; each child creates its entire settings
tree and seeds session and plug-in settings after privilege reduction so it can save
them on shutdown. Parent-held logs are outside that tree.
Each source child closes the main window normally so pane models shut down before
Qt exits. Elevated hosts launch source children with a restricted, medium-integrity
Windows token on the caller's actual window station and desktop; ordinary launches
are unchanged. No interactive `WinSta0\\Default` desktop is assumed. Capture names
identify the active child in CI, and a watchdog dumps Python thread stacks if
startup or capture blocks past `--timeout`. Restricted-child output and fault traces
are retained in `UserSettings/Local/DocsScreenshots/<capture>.log` and printed when
the child exits. Launch failures, timeouts
and nonzero exits fail generation. Error alerts are logged, dismissed automatically,
and fail generation even during shutdown; they are never captured as feature dialogs.
The shared build launcher uses a Windows job
to terminate descendants on timeout or completion, without a UAC prompt or Registry changes.
For screenshots and `smoke-everything`, it grants the current user access in the
restricted token's default ACL so its process and threads can initialize even when
the original ACL grants access only to Administrators and SYSTEM. Administrator
rights remain disabled; parent-token, filesystem and desktop permissions are unchanged.
Packaged mode launches the frozen executable for a parity image.

```powershell
python src/misc/generate_docs_screenshots.py --mode source
python src/misc/generate_docs_screenshots.py --mode packaged
```

The default `all` mode runs both. Packaged mode requires
`target/RoyiFileManager/RoyiFileManager.exe`. Use `--output-dir`, `--width`,
`--height` and `--timeout` to change capture settings.

PNG files remain ignored by Git. The Pages workflow generates source captures
before building the site, so they exist only in its deployment artifact.

Focused regression tests (launcher and settings, then gallery captures):

```powershell
python -m unittest fman_unittest.test_generate_docs_screenshots -v
python build.py test-docs
```

### Fuzzy Search Benchmark

`benchmark_fuzzy_search.py` compares the built-in regular substring baseline
and three fuzzy-search implementations: a pure Python subsequence matcher,
RapidFuzz `QRatio`, and Jellyfish Jaro-Winkler similarity. By default, it scans
up to 75,000 files under the Windows and Program Files known folders and runs a
representative set of filename queries. RapidFuzz and Jellyfish must be
installed in the active Python environment.

```powershell
python src/misc/benchmark_fuzzy_search.py
```

Use `--max-files`, `--repeat`, `--limit`, and repeatable `--query` options to
change the workload. Folder paths supplied as positional arguments replace the
default roots:

```powershell
python src/misc/benchmark_fuzzy_search.py --max-files 50000 `
	--query "power shell" C:\Windows C:\Program Files
```

### Pane Snapshot Benchmark

[pane_arch_poc.py](src/misc/pane_arch_poc.py) compares the original simplified
matchers with the current Filter Bar and Fuzzy Find algorithms on a standalone
snapshot model. It does not replace the application's pane.

```powershell
python src/misc/pane_arch_poc.py "C:\Path\To\Folder" --platform windows --algorithms current --json target/diagnostics/pane-current.json
python src/misc/pane_arch_poc.py "C:\Path\To\Folder" --platform windows --algorithms simple --json target/diagnostics/pane-simple.json
```

Current mode is the default. `--queries` and `--fuzzy` accept query sequences;
`--max-results` limits fuzzy output (default 100, zero means all). Both modes
search pane-visible entries by default. Use `--fuzzy-scope files
--fuzzy-include-hidden` for file-only candidates independent of pane visibility.
The current wrapper computes highlights but this table does not draw them.
Reports separate index construction, matching, completed reset/paint and memory.
These are synchronous query calls, not real keyboard-latency measurements.
The simplified regex can stall on adversarial inputs; use current mode for those.
See [measurements and limits](Done/FSPaneArch001.md#current-matcher-experiment).

For the isolated unchanged-refresh and Windows watcher A/B experiment, use the
existing application Python environment:

```powershell
python src/misc/benchmark_snapshot_followup.py --qt-tests --merged
python src/misc/benchmark_snapshot_followup.py --measure --merged
python src/misc/benchmark_snapshot_followup.py --qt-restore --merged
```

These compare a retained baseline with the merged implementation using synthetic
200,000-entry snapshots; no disk fixture is needed. Omit `--merged` to exercise
the process-local prototypes. Application source files are never edited by the
runner. `--repeat` controls alternating pairs (default nine); optional `--output`
writes a new JSON file and refuses to overwrite one. The probes are separate
from `build.py measure` and do not establish end-to-end latency or memory limits.

### Native Item Table Gauges

[benchmark_items.py](src/misc/benchmark_items.py) checks the native NTFS/ReFS
scan of real folders against a pure-Python reference (columns, links, scope, Name
order and hidden-file filter), then times the kernel enumeration, the scan, an
unchanged rescan and the reference. It is read-only:

```powershell
python src/misc/benchmark_items.py "C:\Path\To\Large Folder" C:\Windows\System32 --repeat 7
```

Exit code 1 means a mismatch. Run it after every change to
[src/main/rust/items](src/main/rust/items/README.md).

[benchmark_listing.py](src/misc/benchmark_listing.py) times a scan,
`Listing.create`, the sort of each Core column and the archive root load, and
reports the Python memory a listing holds. It uses only APIs older builds have,
so the same script measures a baseline in a checkout of an earlier version:

```powershell
python src/misc/benchmark_listing.py --local target\performance\fixtures\flat-large-v1\data --archive "C:\Path\To\Large.zip"
```

### Directory Listing Benchmark

[benchmark_directory_listing.py](src/misc/benchmark_directory_listing.py) compares
`os.listdir()` plus one `os.stat()` per entry with `os.scandir()` metadata reuse.
It uses only the standard library, reads one directory level, and leaves files and
application behavior unchanged. Pass the folder that feels slow:

```powershell
python src/misc/benchmark_directory_listing.py "C:\Path\To\Folder" --repeat 30 --warmup 2
```

Multiple folder arguments are supported; no arguments uses the current directory.
Run order alternates; `--first scandir` reverses the initial order. Output includes
first-observed time, median/min/max, absolute milliseconds saved and a time ratio.
OS caches are not flushed: neither the first observation nor repeated runs prove
cold-storage performance. Each run enumerates afresh without the application's cache.

Names, directory flags, file sizes and modification times must agree across methods
and runs. Links follow targets, with the application's missing-target fallback.
Metadata errors or differences suppress the speedup and return exit code 1; use a
quiet folder. This is not a full pane benchmark: icons, sorting, date formatting,
Qt and plug-ins are excluded. Full identity fields are also excluded; on Windows,
`DirEntry.stat()` cannot replace the application's complete `stat()` cache used by
same-file checks and moves. A large ratio can still mean negligible absolute savings.

Focused regression tests:

```powershell
python -m unittest src/performancetest/python/fman_performancetest/test_directory_listing_benchmark.py -v
```

### Pane Rendering Benchmark

[benchmark_pane_rendering.py](src/misc/benchmark_pane_rendering.py) compares the
prepared 256-file and 200,000-file synthetic folders. Use the existing
application Python environment on Windows:

```powershell
python src/performancetest/run.py suite --test "pane.*" --prepare-only
python src/misc/benchmark_pane_rendering.py
```

The runner sets up application import paths automatically, performs three
alternating baseline/current pairs per folder, and prints median first-paint,
completion and loading arrow-to-paint timings. The default compares the snapshot
implementation with release `v0.8.1` commit `56e840a`, extracted into temporary
storage. Git and the compared revisions must be available locally.
`--baseline-ref` replaces the primary baseline. `--compare-version` adds another
release or Git revision and may be repeated; a semantic version such as `0.8.0`
resolves to tag `v0.8.0`. Each comparison gets a separate raw JSON artifact.
Raw samples normally go to `target/diagnostics/pane-rendering-three-folders.json`;
`--output` changes that destination. A missing folder, failed child or row/metadata
mismatch returns nonzero; invalid comparisons do not produce a summary. OS caches
are not flushed.

Folder arguments override the defaults; `--repeat 1` is a shorter smoke run:

```powershell
python src/misc/benchmark_pane_rendering.py --baseline reviewed --repeat 1
python src/misc/benchmark_pane_rendering.py "C:\Path\To\Folder" --show-hidden
python src/misc/benchmark_pane_rendering.py "D:\TMP\CelebAAligned" --compare-version 0.8.0
python -m unittest src/performancetest/python/fman_performancetest/test_pane_rendering_benchmark.py -v
```

[pane_rendering_benchmark.py](src/performancetest/python/fman_performancetest/pane_rendering_benchmark.py)
measures actual pane loading and arrow-to-paint latency in isolated fresh
processes. `--baseline current` compares the historical application with snapshots.
`--baseline before` and `--baseline reviewed` retain historical hidden-cache
experiments within the extracted application, not comparisons with snapshots.
Use `--repeat 3`, `--show-hidden` for the
filter-off control, and `--output` to retain JSON results. Child-only
`--rows-output` records final rows after timing to diagnose parity differences.
Run directly through `python src/performancetest/run.py pane` with folder arguments.
Historical CelebA results are not comparable to the new synthetic baseline.

### Repeatable Performance Suite

Performance workloads live under [src/performancetest](src/performancetest/README.md),
outside verification discovery. Definitions and comments live in
[catalog.yaml](src/performancetest/catalog.yaml); each run writes a new JSON record
with application version, source/harness hashes, environment, fixture hashes and
summary statistics. Repetition counts are unchanged; new records retain metric
counts, medians, ranges and p95 instead of raw observations. The runner never
rewrites the YAML or an existing result, and older raw records remain readable.

Run `python build.py measure` for the regular nineteen-row performance report,
including five selection patterns each for small and large folders. Add `--full`
to include medium-folder cases and five Copy workloads: 10,000 flat files at 4 KiB
and a 1,000-file tree at 8 KiB per file, plus the flat copy with live refresh off
and into a 200,000-entry destination with live refresh on and off,
with separate
full-run history. Selection latency and selected-file readback are measured
separately. See the [performance protocol](src/performancetest/README.md).

`python build.py test` runs correctness verification; `python build.py measure`
runs the regular performance suite, updates the version result, generates an offline
HTML report and opens it in the browser. No workload/profile selection is needed.
Results and `index.html` live under `UserSettings/Performance`, surviving `clean`.
Version identifiers are `X.Y.Z` for clean matching release tags, or `Unreleased`;
the source version and commit are retained separately. Reruns replace the version's
current result but preserve earlier runs. Failed runs never replace successful results.

The regular report has nineteen overview rows, including Selections Readback, separate QuickView Images
and Text rows, QuickView Table, Search Results, Refresh / Selection and a Navigation
aggregate of Page Up/Down, Home/End and wheel scrolling. Previous-version comparisons, charts
and detailed measurements use compatible results only; the first run establishes
a baseline. The original `src/performancetest/run.py suite` remains available for
developer diagnostics without updating this version history.

The default suite uses three fresh processes per test, synthetic 256-file and
200,000-file folders, and a 50,000-file recursive tree. It measures real pane
loading, Filter Bar, Quicksearch Fuzzy Find, recursive Find (`Ctrl+Shift+F`) and
QuickView image and TXT/Python/Markdown paints, responsiveness and memory. Page Up/Down, Home/End and
mouse-wheel latency are measured in both normal and QuickView-enabled panes.
QuickView Table opens a 64,000,000-byte, 32-column CSV and records the first
painted rows and the painted full import; the headline is the full import.
Search Results lists every file of the 200,000-file folder and of the tree with
`fd` from the Search Strip; the headline is the longest UI stall until the result
is complete, with first rows, Page Down while rows stream and Stop alongside.
Refresh / Selection averages 16 unchanged-refresh case medians: eight selection
patterns in both folder sizes, from no marks through scattered and all-marked
selections. Reload-to-completed-paint timings check snapshot, marks, cursor and
scroll preservation; per-case timings and process peak memory remain in the report.
Selections / Small and Selections / Large each average five case
medians: single file, all files, contiguous block, alternating and scattered rows.
Each case measures selection dispatch through a posted Down key, verified cursor
movement and completed paint (`input_ready_ms`, selection revision 5). Status is
disabled. The Selections Readback row follows the Selections rows and shows the
slowest of ten selected-file readback case
medians measured after this endpoint, not added to selection latency. QuickView
Images and Text rows are consecutive. Text averages three paint medians, with exact text, syntax-colour and rendered
Markdown checks. Missing or failed cases suppress their aggregate. Catalog
revision 13 adds full-only `copy-flat-v1` and `copy-tree-v1`; v2 flat fixtures remain for QuickView only and
v1 data is retained. Copy separately records Ctrl+A paint/readback, preparation,
first-file latency, total throughput and final pane refresh. Destination files
are isolated and removed after byte verification; shared fixtures are unchanged.
Older composite timings and changed harnesses are incompatible.
The last three select 64 rows in the small folder and 1,000 in the large folder.
All five patterns share a pane per repetition: six added processes, each limited
to 25 seconds.

`python build.py measure --full` adds medium (50,000-file) pane loading, refresh,
Filter Bar, Fuzzy Find, QuickView, navigation and selection cases, plus Copy.
The eleven extra workloads produce twenty-seven workloads and thirty overview rows total; refresh
averages 24 case medians and navigation 42. Medium selections use the same five
patterns, with 1,000 rows for each complex pattern. Full history and reports live
separately under `UserSettings/Performance/Full`. Regular runs do not prepare or
scan medium or Copy fixtures. The retained `0.14.0` versus `Unreleased` Copy
[reference table](src/performancetest/README.md#copy-reference-results) is unchanged;
no full-suite runtime is claimed.
See the [protocol and result format](src/performancetest/README.md).

### Historical Performance Retesting

Retest `0.9.0`, `0.9.1`, `0.9.2`, `0.9.3`, `0.10.0`, `0.10.1`, `0.10.2` and
current `HEAD` with one current harness and the existing Python environment:

```powershell
python src/performancetest/run.py historical --list
python src/performancetest/run.py historical --output UserSettings/Performance/Retest20261003 --repeat 3
```

Application sources must be committed; benchmark/documentation changes may be
uncommitted. The driver exports source without changing the checkout, verifies
shared fixtures, isolates application imports/settings, and alternates version
order per repetition. It runs the regular workloads except QuickView Table and
Search Results, which released versions do not have, including current
selection/readback checks on old releases. Pre-`0.10.0` versions skip only the
unavailable QuickView text cases. Application dependencies are not reinstalled.

The output directory retains source exports, fixtures, per-repetition JSON,
immutable run records and a version index. It does not update the normal version
history or overwrite previous results. Use a new output directory for a new run;
reusing a directory resumes only missing repetitions, after validating source,
harness, configuration and fixture fingerprints. Failed samples remain recorded.
For a compatibility smoke test, use a separate output directory with
`--test fuzzy.small --test quickview.small --test selection.small --repeat 1`.

The [2026-10-03 retest and regression analysis](CHANGELOG.md#performance-retest-2026-10-03)
also retains nine paired fuzzy UI measurements and a matcher implementation
comparison in its output directory. Native benchmarks require an interactive
desktop; do not interact with their windows. Do not run correctness tests or
other CPU-intensive work concurrently with measurements.

### Everything Search Backend Probe

[everything_probe.py](src/misc/everything_probe.py) evaluates
[voidtools Everything](https://www.voidtools.com) as a search backend. It runs a
portable Everything 1.4 executable as a *named* background instance with standard
privileges and folder indexing only, queries it through the built-in loopback HTTP
JSON API and reports index build time, memory, per-query latency and instance
isolation. Settings and the database are written to the work directory, never
beside the executable, and the instance is exited at the end. Standard library only.

```powershell
python src/misc/everything_probe.py --exe "D:\Tools\Everything\Everything.exe"
python src/misc/everything_probe.py --exe ... --all-drives --build-timeout 1800
python src/misc/everything_probe.py --exe ... --collision
```

Everything 1.5 moved the HTTP server into a plugin, so use a 1.4 build. Everything
prints nothing to a console and opens its options window on an unknown switch. The
`--collision` check verifies that a user's own unnamed Everything instance keeps
running untouched beside ours. Findings are recorded in
[Find Files 003](Done/FindFiles003.md).

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `python build.py doc` reports `No module named mkdocs` | The environment predates the documentation dependencies. Run `conda env update -f environment.yml`. If `mkdocs` then fails on `click`, run `micromamba update click --no-deps`. |
| `run`, `test` or `freeze` fails while downloading `7za.exe` or Everything | The first run needs internet access. Transient HTTP errors are retried and Everything has a verified fallback source. The error lists each rejected source; rerun after an outage. A file that fails its SHA-256 check is never used. |
| `_items.pyd is a Git LFS pointer` or `Native item table check failed` | Run `git lfs pull`. If the Rust sources changed, rebuild with `python src\main\rust\items\build_items.py --test`; see [the crate README](src/main/rust/items/README.md). |
| A focused test cannot import `fman`, `core` or a plug-in | Run it with the repository environment, as shown below. A terminal's previous `PYTHONPATH` is not enough. |
| A Qt test opens windows or behaves differently from CI | Set `QT_QPA_PLATFORM=offscreen`, as `build.py test` does. Use `windows` only for native checks. |
| `build.py test` stalls | Use the last printed test name and the thread dump emitted every two minutes. Each discovery group times out after ten minutes. |
| `python -m conda_lock` fails importing `BuildBackendException` | The repository's `build.py` shadows conda-lock's `build` dependency. Use the `conda-lock` command instead. |
| Symbolic-link tests are skipped | Creating symbolic links needs Developer Mode or the matching privilege. These skips are expected. |
| CI path assertions fail on `RUNNER~1` | Windows short temporary paths differ from resolved long paths. Resolve fixture roots with `Path(...).resolve(strict=True)` before building expected paths. |
| A benchmark or smoke test reads real settings | Set `ROYIFILEMANAGER_USER_SETTINGS` before importing `fman`; the data directory is captured at import. |
| Screenshot generation times out | Source mode needs an interactive desktop session. Packaged mode also needs a frozen build. Increase `--timeout` on slow machines. |

Run a focused test module with the test environment of `build.py test` (offscreen Qt with the Windows fonts):

```powershell
python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.test_url', '-v'], env=build._test_environment()).returncode)"
```

Replace `fman_unittest.test_url` with the module or test class to run.

Offscreen Qt reads fonts only from `QT_QPA_FONTDIR`. Without it, text measures
differently and Qt layout tests fail (an elided `…` shows as `�`). The Qt test
harness sets it to the Windows fonts when it is unset; a Qt process a test starts
needs `build._test_environment()` or the variable itself.