# Code Review 010: Low-Risk Bugs and Edge Cases

Small, localized bugs and edge cases found during the 2026-12-04 repository code review. Each finding is independent, low-risk and verified against the current source without touching deferred backlog items in [CodeReview099.md](../Plan/CodeReview099.md).

## Task & Guidelines

- **Goal**: Fix small, concrete, zero-risk bugs and boundary edge cases across Core commands, shortcuts, configuration validation, Windows drive queries and URL normalization.
- **Scope**:
  - Included: Eight localized findings (F01–F08) listed below, each paired with focused unit regression tests.
  - Excluded: Larger architectural changes, legacy CSS selector compatibility (`test_css.py`), deferred items in [CodeReview099.md](../Plan/CodeReview099.md) and full-suite or freeze runs.
- **Acceptance Criteria**:
  - Every approved finding is fixed cleanly without altering unrelated behavior.
  - Each fix has focused regression tests that fail before the change and pass after.
  - All targeted unit test modules pass under `build._environment()` and `QT_QPA_PLATFORM=offscreen`.

## Design Review

### Initial Design - Gemini 4 Neon

- Date: 2026_12_04
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Architecture & Data Flow**: All changes stay within existing module boundaries; no new threads, timers, caches, settings keys or public API breaks are introduced.
- **Alternatives Considered**: Broad refactoring of `GoTo` or key-binding loading was rejected to keep every fix minimal, reviewable and zero-risk.
- **Runtime Effects**: Zero steady-state CPU, memory or I/O overhead; fixes execute only on existing user actions, startup or config load.
- **Planned Tests**: Focused unit tests in `fman_unittest.impl.test_session` / `settings`, `core.tests.commands.test___init__`, `core.tests.commands.test_goto`, `fman_unittest.impl.test_shortcuts`, `fman_unittest.impl.plugins.test_context_menu`, `fman_unittest.impl.plugins.test_key_bindings`, `core.tests.fs.test_drives` and `fman_unittest.impl.util.test_path`.

#### Findings & Proposals

- **F01 — `Settings` read/write encoding mismatch (`Session.json`, `Dialogs.json`)**
  - **Finding**: [Settings.flush](../src/main/python/fman/impl/util/settings.py) writes with `encoding='utf-8'` and `json.dumps(..., ensure_ascii=True)` (pure 7-bit ASCII bytes), while [Settings.__init__](../src/main/python/fman/impl/util/settings.py) opens with the Windows locale codepage (no explicit `encoding`) and does not catch `UnicodeDecodeError`. A file containing raw UTF-8 bytes crashes startup with `UnicodeDecodeError`.
  - **7-Bit ASCII Note**: JSON with `ensure_ascii=True` encodes every Unicode character (Hebrew, CJK, emoji, accented paths) using pure 7-bit ASCII `\uXXXX` escapes, so there is **no limitation** for machine-written `Session.json` or `Dialogs.json` files. The only trade-off is if a user manually edits one of these internal JSON files with raw non-ASCII characters: `encoding='ascii'` rejects it and resets to `{}` instead of crashing, while `encoding='utf-8-sig'` reads both ASCII-escaped and raw UTF-8 files while still writing pure 7-bit ASCII.
  - **Proposal (`Gemini 4 Neon`)**: Align `Settings.flush` (`encoding='ascii'`, explicit `ensure_ascii=True`) and `Settings.__init__` (`encoding='ascii'`), and catch `UnicodeDecodeError` alongside `(FileNotFoundError, JSONDecodeError)` so any non-ASCII or damaged file safely falls back to `{}`. (Alternative: read with `encoding='utf-8-sig'` if manual UTF-8 edits should also be accepted.)
  - **Operator Decision**: Pending.

- **F02 — `OpenTerminal` (F9) passes raw `splitscheme` path instead of `as_human_readable(url)`**
  - **Finding**: [OpenTerminal.__call__](../src/main/resources/base/Plugins/Core/core/commands/__init__.py) passes the raw `path` from `splitscheme(url)` to `open_terminal_in_directory`, unlike [OpenNativeFileManager](../src/main/resources/base/Plugins/Core/core/commands/__init__.py) right below it. At a drive root (`file://C:`), `path` is `'C:'` (relative to the process's current working directory on `C:`) instead of `'C:\\'`; on UNC locations (`file:////server/share`), it passes forward slashes `//server/share`.
  - **Proposal (`Gemini 4 Neon`)**: Pass `as_human_readable(url)` to `open_terminal_in_directory(...)`, matching `OpenNativeFileManager`.
  - **Operator Decision**: Pending.

- **F03 — `SortByColumn` and `QuicksearchScreen` (`OpenWith`) crash on Enter with no matching item**
  - **Finding**: `show_quicksearch(...)` returns `(query, None)` when Enter is pressed with zero matching items, which is truthy. [SortByColumn.__call__](../src/main/resources/base/Plugins/Core/core/commands/__init__.py) checks `if result:` and crashes in `columns.index(None)` (`ValueError`). [QuicksearchScreen.show](../src/main/resources/base/Plugins/Core/core/commands/__init__.py) checks `if choice:` and passes `None` to `ShowAppsForOpening` / `EditApp` / `RemoveApp` (`KeyError` or writing `None` into `File Associations.json`).
  - **Proposal (`Gemini 4 Neon`)**: Check `if result and result[1] is not None:` in `SortByColumn` and `if choice and choice[1] is not None:` in `QuicksearchScreen.show` (falling back to `on_cancelled()` when no item was chosen, or returning cleanly).
  - **Operator Decision**: Pending.

- **F04 — Disabled (`command: none`) and overridden shortcuts leak into F1 Shortcuts and Context Menus**
  - **Finding**:
    1. In [collect_shortcuts](../src/main/python/fman/impl/shortcuts.py), disabling a shortcut with `- {keys: [Delete], command: none}` displays a bogus `None | Delete` row under *Plug-ins -> Custom shortcuts* in the F1 dialog.
    2. In [ContextMenuProvider._get_shortcuts_for_command](../src/main/python/fman/impl/plugins/context_menu.py), occupied shortcuts are not tracked (unlike `_get_shortcuts_for_command` in Command Palette), so disabling or reassigning a shortcut such as `F11`, `F8` or `Delete` still displays the old shortcut on the right-click menu.
  - **Proposal (`Gemini 4 Neon`)**:
    1. In `collect_shortcuts`, still call `occupied.add(shortcut)` so lower-precedence bindings stay suppressed, but skip `result.append(...)` when `command == 'none'`.
    2. In `ContextMenuProvider._get_shortcuts_for_command`, track `occupied = set()` in precedence order so shadowed or disabled shortcuts are not shown.
  - **Operator Decision**: Pending.

- **F05 — `sanitize_key_bindings` crashes on malformed YAML entries and accepts non-string keys**
  - **Finding**: In [sanitize_key_bindings](../src/main/python/fman/impl/plugins/key_bindings.py), `Key Bindings.yaml` is a user-edited YAML 1.1 file (`yaml.CSafeLoader`). Two real user-editing mistakes break loading or runtime:
    1. A non-dict list item (e.g., a stray `- ` empty bullet parsing as `None`, or `- F3`) raises an uncaught `TypeError`, causing `_configure_component_from_json` to discard the entire `Key Bindings.yaml` file instead of skipping the bad item like [sanitize_context_menu](../src/main/python/fman/impl/plugins/context_menu.py) does.
    2. An unquoted YAML digit or boolean key (e.g., `- {keys: [1], command: foo}`, parsed as `[1]` `int`) passes sanitization silently and then crashes `QtKeyEvent.matches` (`AttributeError: 'int' object has no attribute 'split'`) on **every keypress** in the file pane.
  - **Proposal (`Gemini 4 Neon`)**: Reject non-dict list entries with a clear error message (skipping only that entry), and validate that every element of `keys` is a non-empty `str`.
  - **Operator Decision**: Pending.

- **F06 — `GoTo` (`Ctrl+P`) lowercase drive, sibling home prefix and `listdir` error edge cases**
  - **Finding**:
    1. [SuggestLocations._normalize_query](../src/main/resources/base/Plugins/Core/core/commands/goto.py) uses `r'^[A-Z]:$'`, missing lowercase drive letters (`e:` stays `'e:'` instead of `'e:\\'`).
    2. [unexpand_user](../src/main/resources/base/Plugins/Core/core/commands/goto.py) checks `path.startswith(home_dir)`, turning a sibling user folder `C:\Users\Royi\Docs` into `~i\Docs` when home is `C:\Users\Roy`.
    3. [GoTo._get_nonhidden_subdirs](../src/main/resources/base/Plugins/Core/core/commands/goto.py) lacks `try/except OSError` around `os.listdir` and `is_hidden`.
  - **Proposal (`Gemini 4 Neon`)**: Change the regex to `r'^[A-Za-z]:$'`; in `unexpand_user`, require `path == home_dir or path.startswith(home_dir + os.sep)` (case-insensitive on Windows or exact prefix with separator boundary); wrap `os.listdir` and per-entry `is_hidden` in `try/except OSError`.
  - **Operator Decision**: Pending.

- **F07 — `DrivesFileSystem._get_volume_name` passes byte size instead of `WCHAR` count to Win32**
  - **Finding**: [DrivesFileSystem._get_volume_name](../src/main/resources/base/Plugins/Core/core/fs/local/windows/drives.py) allocates `ctypes.create_unicode_buffer(1024)` (`1024` UTF-16 code units, `2048` bytes) and passes `ctypes.sizeof(buffer)` (`2048`) to `GetVolumeInformationW`'s `nVolumeNameSize`, which expects a TCHAR (`WCHAR`) count.
  - **Proposal (`Gemini 4 Neon`)**: Pass `len(buffer)` instead of `ctypes.sizeof(buffer)`.
  - **Operator Decision**: Pending.

- **F08 — `fman.impl.util.path.normalize` resolves only one `..` level and mishandles leading `..`**
  - **Finding**: [normalize](../src/main/python/fman/impl/util/path.py) runs a single `re.subn(r'(^|/)([^/]+)/\.\.(?:$|/)', r'\1', path_)`. Nested `..` segments are only collapsed once (`file:///a/b/../../c` -> `file:///a/../c`), and `[^/]+` matches `..` itself (`file:///../../c` -> `file:///c`).
  - **Proposal (`Gemini 4 Neon`)**: Replace the regex with a small segment stack loop that resolves repeated `..` segments cleanly, never treats `..` as a parent directory to pop, and preserves existing behavior for leading `/`, `.` and trailing `/`.
  - **Operator Decision**: Pending.

### Review - Claude Opus 5.5

- Date: 2026_12_04
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Verdict**: Approved with changes.
- **Findings**: all eight findings are real, and none overlaps [CodeReview099.md](../Plan/CodeReview099.md) or [TODO.md](../TODO.md). F05 is worse than stated and F07 has no observable effect. F01, F03, F04 and F08 need a firmer rule before implementation.

  | Finding | Checked | Severity | Verdict                       |
  | ------- | ------- | -------- | ----------------------------- |
  | F01     | Probe   | Medium   | Accept; read UTF-8, not ASCII |
  | F02     | Probe   | Medium   | Accept as proposed            |
  | F03     | Source  | Low      | Accept; no item means cancel  |
  | F04     | Probe   | Low      | Accept; one shared helper     |
  | F05     | Probe   | High     | Accept; the impact is larger  |
  | F06     | Probe   | Low      | Accept 1 and 2; narrow 3      |
  | F07     | Source  | Nit      | Accept; no regression test    |
  | F08     | Probe   | Medium   | Accept; define the anchors    |

  - **F01**:
    - On this computer (locale `cp1252`, UTF-8 mode off), a raw UTF-8 Hebrew name raises `UnicodeDecodeError` while `Session.json` loads. An accented name does not raise: `C:\Résumé` reads back as `C:\RÃ©sumÃ©`, and the next flush saves the corrupted text.
    - Reading as ASCII turns both cases into an empty session, which the next flush writes over the file. `flush` already writes UTF-8 (pure ASCII is valid UTF-8), so reading UTF-8 fixes both cases.
  - **F02**: with the application's working directory on `C:`, `cwd='C:'` starts the terminal there, not in `C:\`. A forward-slash UNC `cwd` works (`CreateProcess` accepts it); the slashes matter only where `{curr_dir}` appears in `args`.
  - **F03**:
    - `Quicksearch._accept` returns `(query, None)` when no row is current. Only these two callers misread it; the other twelve `show_quicksearch` callers in the bundled plug-ins check the value.
    - With `None`: `SortByColumn` raises `ValueError`. `ShowAppsForOpening` writes a `null` app into `File Associations.json`, then fails the lookup. `EditApp` and `RemoveApp` raise `KeyError`; `Configure` does nothing.
  - **F04**:
    - `collect_shortcuts` returns `('Settings', 'none', 'Delete')`, so F1 shows a row for the `none` command.
    - The context menu takes the first binding of a command even when a binding earlier in the list owns that key.
    - Core's `_get_shortcuts_for_command` already does this correctly. Adding a third copy of the precedence rule would let the copies drift apart.
  - **F05**:
    - The `TypeError` is not caught in `_configure_component_from_json`. It escapes to `ExternalPlugin.load`, which reports "Plugin 'Settings' failed to load", so the user's own context menus are never loaded. This is more than discarding one file.
    - `keys: [1]` and `keys: [true]` pass sanitizing. Every key press then raises in `QtKeyEvent._replace`, because the user's bindings come first in the list.
  - **F06**:
    - (1) `ntpath.isabs('e:')` is False, so a lowercase drive falls back to visited paths instead of listing the drive.
    - (2) This affects the title and Tab completion only: selecting an item still uses its real path, and `ntpath.expanduser('~i\\Docs')` leaves the text unchanged.
    - (3) Only `os.listdir(home)` can raise, and only on a fresh install (two or fewer visited paths). `os.path.isdir` and `is_hidden` (`QFileInfo.isHidden`) do not raise.
  - **F07**: correct, but volume labels are at most 32 characters, so the oversized count is never reached. A test cannot fail before the fix without restating the implementation.
  - **F08**:
    - Besides the cases listed, `a/../b/../c` gives `b/../c` and `file://C:/..` gives `file://`.
    - `fman.url.normalize` is public API ([PlugIn.md](../PlugIn.md): "lexical normalization"). `FileSystem.resolve` uses it by default, and so do `OpenDirectory` and Favorites. The fix therefore changes plug-in-visible results, and that needs a stated rule.
- **Recommendations**:
  - **F01**: read with `encoding='utf-8-sig'`, as `read_settings_file` does, and catch `UnicodeDecodeError` with the other two errors. Leave `flush` unchanged; it already writes ASCII through `ensure_ascii`. Tests: Hebrew and accented UTF-8 files round-trip; a `cp1252` file falls back to `{}`.
  - **F03**: an Enter with no current item means cancel. `SortByColumn` returns; `QuicksearchScreen.show` calls `on_cancelled()`, as Escape does.
  - **F04**: move Core's `_get_shortcuts_for_command` into `fman.impl.plugins.key_bindings` and use it from the Command Palette and the context menu. In `collect_shortcuts`, keep occupying the key but skip the row when the command is `none`.
  - **F05**:
    - Correct the impact statement.
    - Skip a non-mapping entry with an error, as `sanitize_context_menu` does.
    - Require every `keys` element to be a non-empty `str`.
    - Optional, same class of bug: require `args`, when present, to be a mapping.
  - **F06**:
    - (1) and (2) as proposed. In (2), compare case-insensitively (`ntpath.normcase`) and keep the remainder's original case.
    - (3) Wrap only `os.listdir(home)`.
  - **F07**: fix it in one line without a regression test. The acceptance criterion "Each fix has focused regression tests" must exempt it.
  - **F08**: state the rule before coding:
    - `..` removes the previous normal segment.
    - It never removes an anchor: a leading `/`, a drive (`C:`) or a UNC root (`//server/share`). At an anchor, `..` is dropped (`file://C:/..` gives `file://C:`).
    - In a relative path, a `..` with nothing to remove is kept (`../../c` stays `../../c`).
    - Existing `test_path` and `test_url` cases keep passing. Record the fix under `### Fixed` in [CHANGELOG.md](../CHANGELOG.md) as a plug-in-visible change.
  - **Planned Tests**: Settings tests live in `fman_unittest.impl.test_session`; there is no `settings` test module. The Final Design should list the exact commands.
  - **CHANGELOG**: F01-F06 and F08 change user-visible behavior and go under `### Fixed`. F07 does not.
- **Review Validation**:
  - Read every cited function. Ran disposable probes with the repository's `python`: `Settings` on raw UTF-8 files, `subprocess` `cwd` values from a parent on `C:`, `collect_shortcuts` with a `none` binding, `sanitize_key_bindings` on malformed entries, `ntpath.isabs`/`expanduser` and `normalize`/`fman.url.normalize` on nested, leading and anchored `..`.
  - Confirmed that the planned test modules exist, except a `settings` module.
  - No application code, tests or build were changed or run.

### Final Design - Claude Opus 5.5

- Date: 2026_12_04
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Consolidated Design**: the eight fixes of the Initial Design, with the Review's rules and these operator decisions (2026-12-04): all findings approved ("Fix all").
  - **F01**: UTF-8 on both sides. Read with `utf-8-sig` (UTF-8 that also accepts a byte order mark) and fall back to `{}` on `UnicodeDecodeError`; write UTF-8 as today. Writes keep JSON `\u` escapes: an unpaired surrogate, legal in NTFS names, cannot be encoded as raw UTF-8.
  - **F02**: `OpenTerminal` passes `as_human_readable(url)`.
  - **F03**: an Enter with no current item is a cancel, in `SortByColumn` and `QuicksearchScreen.show`.
  - **F04**: Core's `_get_shortcuts_for_command` moves to `fman.impl.plugins.key_bindings.get_shortcuts_for_command`. The Command Palette and the context menu use it. `collect_shortcuts` lets a `none` binding occupy its key without a row.
  - **F05**: `sanitize_key_bindings` skips a non-mapping entry with an error, and requires every `keys` element to be a non-empty `str` and `args`, when present, to be a mapping.
  - **F06**: `[A-Za-z]` drive pattern; `unexpand_user` matches the home folder at a separator boundary with `os.path.normcase`; only `os.listdir(home)` is guarded.
  - **F07**: `len(buffer)`, without a test (operator decision).
  - **F08**: "Stick to what the OS does". Measured with `GetFullPathNameW` and PowerShell's `[System.IO.Path]::GetFullPath`: `C:\a\b\..\..\c` is `C:\c`, `C:\..` is `C:\` and `\\server\share\a\..\..\b` is `\\server\share\b`. `..` never leaves a drive, a UNC share or a leading `/`. Windows resolves a relative `..` against the current folder, which a lexical function does not have, so a leading `..` stays, as in `ntpath.normpath`.
- **Review Decisions**: every Review recommendation is accepted, including the optional `args` check in F05. The Review's F01 proposal "leave `flush` unchanged" stands: it already writes UTF-8.
- **Implementation Steps**: F01-F08 in order, each with its regression test in an existing module; then the CHANGELOG `### Fixed` entries and the `normalize` row in [PlugIn.md](../PlugIn.md).
- **Validation Plan**: the new tests must fail on the previous sources and pass after; then the focused modules and the Qt classes that reach the changed code (commands listed under Implementer).

## Implementation

### Implementer - Claude Opus 5.5

- Date: 2026_12_04
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Changes**:
  - F01: [settings.py](../src/main/python/fman/impl/util/settings.py) reads `utf-8-sig` and catches `UnicodeDecodeError`; a comment records why writes keep `\u` escapes.
  - F02, F03: [commands/\_\_init\_\_.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py) `OpenTerminal`, `SortByColumn` and `QuicksearchScreen.show`.
  - F04: `get_shortcuts_for_command` in [key_bindings.py](../src/main/python/fman/impl/plugins/key_bindings.py), used by the Command Palette and [context_menu.py](../src/main/python/fman/impl/plugins/context_menu.py); Core's copy is removed. [shortcuts.py](../src/main/python/fman/impl/shortcuts.py) skips the `none` row.
  - F05: `sanitize_key_bindings` in [key_bindings.py](../src/main/python/fman/impl/plugins/key_bindings.py). Every bundled `Key Bindings.yaml` (seven files, 80 bindings) still sanitizes without errors.
  - F06: [goto.py](../src/main/resources/base/Plugins/Core/core/commands/goto.py). In the application `c:` resolves to `C:\`, as `C:` does.
  - F07: [drives.py](../src/main/resources/base/Plugins/Core/core/fs/local/windows/drives.py).
  - F08: [path.py](../src/main/python/fman/impl/util/path.py) replaces the single regular-expression pass with a segment loop and a `_ROOT` pattern.
  - Tests: `test_session`, Core `test___init__` (terminal folder, Enter without a match), `test_key_bindings` (the moved helper tests, a `none` case and malformed entries), `test_shortcuts`, `test_context_menu`, `test_goto`, `test_path` and `test_url`.
  - Documentation: `### Fixed` in [CHANGELOG.md](../CHANGELOG.md); the `normalize` contract in [PlugIn.md](../PlugIn.md).
- **Deviations**: none. The Enter-without-a-match test patches `show_alert` and `show_prompt`: with the previous code the "Open with" screens reached a real dialog and the test waited for input instead of failing.
- **Validation Results** (`build._environment()`, `QT_QPA_PLATFORM=offscreen`):
  - Against the previous sources (a temporary worktree of `HEAD` with the new tests): every new test fails, 18 failures and 7 errors. `test_key_bindings` cannot import there, because the shared helper is new; a probe showed the old `sanitize_key_bindings` raising `TypeError`. `test_pack_here_writes_real_zip_with_exact_selection` errors only in that worktree; it is unchanged and passes in the working tree.
  - `python -m unittest fman_unittest.impl.util.test_path fman_unittest.test_url fman_unittest.impl.test_session core.tests.commands.test_goto core.tests.fs.test_drives fman_unittest.impl.plugins.test_key_bindings fman_unittest.impl.plugins.test_context_menu fman_unittest.impl.test_shortcuts core.tests.commands.test___init__`: 281 tests, OK.
  - Every test module in `fman_unittest.impl.plugins`, `fman_unittest.impl.model` and `core.tests.commands`, plus `test_application_context`, `test_listing`, `test_favorites`, `core.tests.fs.test_zip`, `core.tests.test_fileoperations` and `fman_integrationtest.impl.plugins.test_favorites_plugin` (20 modules): 642 tests, OK, 3 skipped.
  - `fman_integrationtest.test_qt`: `MainWindowIT`, `TableIT`, `TextEditorIT`, `RobocopyIT`, `RoadmapCommandsIT`, `ProcessPaneIT`, `SearchFileMetadataIT`, `ClipboardCommandsIT`, `FavoritesManagerIT`, `EverythingIT`, `WindowsCleanupIT` and `DirectorySizeIT`: 98 tests, OK, 1 skipped.

### Implementation Review - Claude Opus 5.5

- Date: 2026_12_04
- Agent: GitHub Copilot (code-review subagent)
- Model: Not exposed by host
- Effort: Not exposed by host
- Context Window: Not exposed by host

- **Verdict**: Approved.
- **Findings**: no issues. The reviewer re-ran the targeted modules (381 tests, OK) and checked these points:
  - **F05**: every bundled and user `Key Bindings*.yaml` in the repository sanitizes without new errors.
  - **F04**: the shared helper returns the same Command Palette hints as the removed Core copy, and nothing else imported that copy. The context-menu precedence matches `Controller.handle_shortcut`.
  - **F08**: rooted cases agree with `GetFullPathNameW`. The Zip `resolve`, `samefile` and Favorites keys still work. One more case is fixed: creating a folder named `..` in a drive root used to normalize to `file://`, which made `relpath` raise; it now gets `file://C:`.
  - **F01**: every earlier `flush` wrote ASCII, so reading `utf-8-sig` cannot reset an existing `Session.json` or `Dialogs.json`.
  - **F02**: the bundled terminal setting passes the folder as `cwd`, which needs `C:\` and the backslash UNC form.
  - **F05 `args`**: `args: null` still passes, which is harmless: `run_command` treats `None` as `{}`.
- **Required Changes**: none.

### Implementation Review - Gemini 4 Neon

- Date: 2026_12_04
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Approved.
- **Findings**: No blocking bugs, regressions or test gaps across F01–F08. Verified the full source/test/doc diff, probed edge cases in `path.normalize`/`url.normalize` and independently re-ran the 9 focused test modules (281 tests OK in 0.94 s).
  - **F01–F07**: Clean, surgical implementations matching the Final Design. `Settings` UTF-8 + unpaired-surrogate handling, `OpenTerminal` native path conversion, `QuicksearchScreen`/`SortByColumn` empty-Enter cancel handling, shared `get_shortcuts_for_command` deduplication, `sanitize_key_bindings` YAML hardening, `GoTo` drive/home/unreadable-dir fixes and `len(buffer)` in `drives.py` are all sound and well-tested.
  - **F08**: Root anchors (`C:`, `//server/share`, `/`) and multi-level/relative `..` cases behave cleanly and match Windows path semantics. Non-blocking note: malformed shareless UNC input `//server/..` is retained verbatim because `_ROOT` treats `..` as the share segment (matching `ntpath.normpath`).
  - **Docs & Housekeeping**: `PlugIn.md`, `CHANGELOG.md` and `Plan.md` are updated accurately.
- **Required Changes**: none.

## Final Implementation

- Date: 2026_12_04
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Final Summary**: F01-F08 are fixed as specified in the Final Design, with a regression test for every finding except F07 (operator decision). The implementation review required no changes. User-visible fixes are under `### Fixed` in [CHANGELOG.md](../CHANGELOG.md); the `fman.url.normalize` contract is updated in [PlugIn.md](../PlugIn.md).
- **Validation Results**: as recorded under Implementer: the new tests fail on the previous sources; 281 focused tests, 642 tests in 20 related modules and 98 Qt integration tests pass. The full `build.py test` suite, `freeze` and `package` were not run (not requested; no packaging change).
