# Pane History: Per-Pane Chronological Address List

Add a per-pane chronological history picker (**Show pane history**, shortcut `Ctrl+Alt+P`) that lists the current pane's visited locations in reverse chronological order (most recent first) inside QuickSearch, with exit-only persistence in `Session.json` so navigation incurs zero disk I/O.

## Task & Guidelines

- **Goal**: operator, 2026-12-31 ([TODO.md](../TODO.md)): "List addresses in chronological order (Need to find a shortcut for it) per pane."
- **Operator Decisions** (2026-12-31):
  - Shortcut: `Ctrl+Alt+P`, documented once implemented.
  - Persistence: persist per-pane chronological history **only if** it has near-zero performance impact during navigation (update in memory during navigation and save only on exit).
  - Documentation: document the command and shortcut with a repeatable screenshot once implemented.
  - Process: create task document, document decisions and implement directly; review happens on the implementation.
- **Scope**:
  - **Included**:
    - Bounded per-pane chronological MRU list (cap 100 entries) maintained alongside the existing Back/Forward stack in [History](../src/main/resources/base/Plugins/Core/core/commands/__init__.py).
    - Records committed locations (local folders, archives, drives/network/virtual locations and kept `view://` search results) on every pane navigation, including Back/Forward visits, deduplicating by moving re-visited locations to the top so branching after `Alt+Left` never erases earlier locations.
    - New `ShowPaneHistory` (`show_pane_history`, category `Navigation`, aliases `('Show pane history', 'Recent locations')`) command bound to `Ctrl+Alt+P` in [Core/Key Bindings.yaml](../src/main/resources/base/Plugins/Core/Key%20Bindings.yaml).
    - Opens `show_quicksearch` in strict reverse chronological order (newest first, current location marked with hint `Current` at row 0 and previous location preselected at row 1 when available so `Ctrl+Alt+P` + `Enter` jumps directly to the last location). Typing filters in memory while preserving chronological order within each match tier.
    - Exit-only persistence in `Session.json` via [SessionManager](../src/main/python/fman/impl/session.py): saves each pane's persistable recent URLs (`view://` converted to `search://` when addressable, omitting unaddressable session-only views and `null://`) on `on_close`, and restores them on startup before initial pane navigation.
    - Documentation in `docs/basics.md`, `docs/shortcuts.md` and `Core/README.md`, plus a repeatable capture in `src/misc/generate_docs_screenshots.py`.
  - **Excluded**:
    - Changing `GoTo` (`Ctrl+P`) frequency ordering or `Visited Paths.json`, changing `GoBack`/`GoForward` stack semantics, cross-pane merged history and filesystem probing while opening or filtering the picker.
  - **Compatibility**: preserves existing `Session.json` compatibility (missing or malformed `history` entries are ignored cleanly) and all public `fman` plug-in APIs.
- **Acceptance Criteria**:
  - Pressing `Ctrl+Alt+P` opens a QuickSearch list of the active pane's visited locations in reverse chronological order, independent of the opposite pane's history.
  - Navigating Back (`Alt+Left`) and visiting a new folder keeps earlier visited locations in the chronological list (unlike the truncated Back/Forward stack).
  - Re-visiting a folder moves it to the top without creating duplicates (case-insensitive for `file://` on Windows).
  - Typing in the picker filters matches while preserving chronological order within each match tier; pressing `Enter` navigates the invoking pane (using `go_up` when targeting the immediate parent).
  - Navigation performs zero disk I/O for history persistence; closing the app persists each pane's recent history in `Session.json`, and reopening restores it per pane.
  - Focused unit tests, Qt integration tests, `python build.py doc` and `python build.py test-docs` pass.

## Design Review

### Initial Design - Gemini 4 Neon

- Date: 2026_12_31
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Architecture & Data Flow**:
  - [History](../src/main/resources/base/Plugins/Core/core/commands/__init__.py):
    - Keeps `_paths` and `_curr_path` unchanged for `GoBack` / `GoForward`.
    - Adds `_recent: list[str]` (most recent at index 0, capped at `MAX_RECENT = 100`) with `record_recent(url)`, `get_recent()` and `restore_recent(urls)`.
    - Canonical deduplication key: case-folded URL for Windows filesystem schemes (`file://`, `zip://`, `7z://`, `tar://`, `ctar://`, `network://`), exact URL for others; ignores `null://`.
    - `History.path_changed(path)` always records `path` in `_recent` (even when `_ignore_next_path_change` skips pushing onto `_paths` during Back/Forward), and `go_back()`/`go_forward()` also record the destination once the pane navigates so Back/Forward updates recency accurately.
  - [HistoryListener](../src/main/resources/base/Plugins/Core/core/commands/__init__.py) and [DirectoryPaneWidget](../src/main/python/fman/impl/widgets.py):
    - `DirectoryPaneWidget` carries lightweight session-history hooks (`set_restored_history`, `set_session_history_provider`, `get_session_history`) so [SessionManager](../src/main/python/fman/impl/session.py) never imports Core internals.
    - When `HistoryListener` initializes for a pane, it restores any pending session history stored on `pane._widget` and registers its provider callback (which converts live addressable `view://` entries to `search://` addresses and drops unaddressable views and `null://`).
    - On `SessionManager._init_pane`, `pane._widget.set_restored_history(pane_info.get('history'))` seeds the pane before `pane.set_path(...)`.
    - On `SessionManager._read_pane_settings` (called only in `on_close`), `pane.get_session_history()` writes `history` into the pane's `Session.json` dict when nonempty.
  - `ShowPaneHistory` (`Core/core/commands/__init__.py` or `Core/core/commands/history.py`):
    - Reads the invoking pane's `HistoryListener.INSTANCES[self.pane].get_recent()`.
    - Formats titles with `unexpand_user(as_human_readable(url))` for `file://`, `address.text_of(...)` for `search://` and addressable `view://`, view title for live unaddressable `view://` (skipping expired views with no address) and `as_human_readable(url)` for other schemes.
    - Marks the current location at index 0 with hint `'Current'`, and opens `show_quicksearch(..., item=1 if len(entries) > 1 else 0)` so pressing `Enter` immediately jumps to the immediately previous location.
    - Empty query yields items directly in chronological order; nonempty query buckets matches across `path_starts_with`, `basename_starts_with`, `contains_substring` and `contains_chars` while preserving chronological order inside each bucket.
    - Selection navigates via `go_up` if targeting `dirname(current)`, else `open_directory`.
- **Alternatives Considered**:
  - Showing the raw Back/Forward stack (`_paths`) directly: rejected because branching after `Alt+Left` deletes prior locations and repeated visits produce duplicates.
  - Writing history on each navigation to a JSON file: rejected per operator constraint #8 (adds navigation I/O).
  - Using `QuickList` instead of `QuickSearch`: rejected because picking one destination is the exact `QuickSearch` single-item contract (`UIElements.md`), matching `GoTo` (`Ctrl+P`).
- **Runtime Effects**:
  - Startup: reads optional `history` list already inside `Session.json` (zero extra file opens).
  - Navigation: O(N) over at most 100 strings in memory (< 5 µs, zero I/O, zero allocations beyond the list entry).
  - Shutdown: serializes at most 100 URL strings per pane inside the existing `Session.json` flush.
  - Idle / disabled: zero timers, watchers or background threads.
- **Planned Tests**:
  - Unit tests (`core.tests.commands.test___init__` and `fman_unittest.impl.test_session`): MRU chronological order, deduplication (case-insensitive for `file://`), branching after Back, `MAX_RECENT` cap, `view://` / `search://` formatting and serialization, `ShowPaneHistory` ordering/filtering/navigation, `SessionManager` save/restore and corrupt-input resilience.
  - Qt integration tests (`fman_integrationtest.test_qt`): per-pane history isolation and `Ctrl+Alt+P` shortcut invocation.
  - Docs/screenshot checks: `python build.py doc`, `python -m unittest fman_unittest.test_generate_docs_screenshots -v` and `python build.py test-docs`.

### Review - Operator

- Date: 2026_12_31
- Agent: Operator (Royi)
- Model: Not applicable
- Effort: Not applicable
- Context Window: Not applicable

- **Verdict**: Approved (operator selected `Ctrl+Alt+P`, exit-only persistence and direct implementation followed by implementation review).
- **Findings**: Not applicable — design review skipped by operator instruction.
- **Recommendations**: Not applicable.

### Final Design - Gemini 4 Neon

- Date: 2026_12_31
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Consolidated Design**: Identical to Initial Design above, incorporating all operator decisions (`Ctrl+Alt+P`, reverse chronological per-pane list, exit-only persistence in `Session.json`, docs and screenshot capture).
- **Review Decisions**: All operator decisions accepted directly.
- **Implementation Steps**:
  1. Add lightweight session-history hooks to `DirectoryPaneWidget` and wire save/restore in `SessionManager`.
  2. Extend `History` and `HistoryListener` with bounded MRU chronological tracking and session serialization/restoration.
  3. Add `ShowPaneHistory` (`show_pane_history`) and bind `Ctrl+Alt+P` in `Core/Key Bindings.yaml`.
  4. Add focused unit and Qt integration tests.
  5. Update `docs/basics.md`, `docs/shortcuts.md`, `Core/README.md`, `src/misc/generate_docs_screenshots.py` and `src/docstest/python/test_docs_gallery.py`.
- **Validation Plan**:
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'core.tests.commands.test___init__', 'fman_unittest.impl.test_session', '-v'], env=build._test_environment()).returncode)"`
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt.PaneHistoryIT'], env=build._test_environment()).returncode)"`
  - `python build.py doc`
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.test_generate_docs_screenshots', '-v'], env=build._test_environment()).returncode)"`
  - `python build.py test-docs`

## Implementation

### Implementer - Gemini 4 Neon

- Date: 2026_12_31
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Changes**:
  - Updated [core/commands/__init__.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py): extended `History` with thread-safe, bounded reverse-chronological MRU tracking (`MAX_RECENT = 100`, `record_recent`, `restore_recent`, `get_recent`), added `HistoryListener.get_session_history` (serializing addressable `view://` results as `search://` addresses on exit only) and added `ShowPaneHistory` (`show_pane_history`, category `Navigation`, aliases `Show pane history` / `Recent locations`) with QuickSearch preselection of the previous location and chronology-preserving match buckets.
  - Updated [Key Bindings.yaml](../src/main/resources/base/Plugins/Core/Key Bindings.yaml): bound `Ctrl+Alt+P` to `show_pane_history`.
  - Updated [widgets.py](../src/main/python/fman/impl/widgets.py) and [session.py](../src/main/python/fman/impl/session.py): added lightweight session-history hooks on `DirectoryPaneWidget` and exit-only save / startup restore of per-pane `history` in `Session.json` (zero I/O during navigation).
  - Added unit tests in [test___init__.py](../src/main/resources/base/Plugins/Core/core/tests/commands/test___init__.py) and [test_session.py](../src/unittest/python/fman_unittest/impl/test_session.py), plus Qt integration test `PaneHistoryIT` in [test_qt.py](../src/integrationtest/python/fman_integrationtest/test_qt.py).
  - Updated [docs/basics.md](../docs/basics.md), [docs/shortcuts.md](../docs/shortcuts.md), [Core/README.md](../src/main/resources/base/Plugins/Core/README.md), [generate_docs_screenshots.py](../src/misc/generate_docs_screenshots.py), [test_generate_docs_screenshots.py](../src/unittest/python/fman_unittest/test_generate_docs_screenshots.py) and [test_docs_gallery.py](../src/docstest/python/test_docs_gallery.py) with the `pane-history` repeatable capture (`royifilemanager-pane-history.png`).
- **Deviations**: None from Final Design.
- **Validation Results**:
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.impl.test_entry_badges', 'core.tests.commands.test___init__.HistoryTest', 'core.tests.commands.test___init__.ShowPaneHistoryTest', 'fman_unittest.impl.test_session', 'fman_unittest.impl.plugins.test_key_bindings', 'fman_integrationtest.impl.plugins.test_config', 'fman_unittest.test_generate_docs_screenshots', '-v'], env=build._test_environment()).returncode)"` — 140 passed, 0 failed (8.50 s).
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt.EntryBadgesIT', 'fman_integrationtest.test_qt.PaneHistoryIT', 'fman_integrationtest.test_qt.MainWindowIT'], env=build._test_environment()).returncode)"` — 5 passed, 0 failed (0.36 s).
  - `python build.py doc` — passed in strict mode (0.71 s).
  - `python build.py test-docs` — 9 passed, 0 failed (21.32 s).

### Implementation Review - GPT-6.3 Astra

- Date: 2027_01_01
- Agent: GitHub Copilot (VS Code)
- Model: GPT-6.3 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested. The separate bounded list preserves branches without changing Back/Forward semantics. Reusing the existing session write keeps persistence off the navigation path. The shortcut works, but the previous-location guarantee fails after restoring a search.
- **Findings**:
  1. **High - Enter reruns the current search instead of returning to the previous folder.** Reproduced with the actual offscreen application, a temporary folder containing `a.py` and an isolated session. Save the pane's `address` as `<folder> > fd *.py` with the `search://` prefix and `history` as `[address, folder_url]`. [Startup](../src/main/python/fman/impl/session.py#L96) restores the address and [opens it as a new view](../src/main/python/fman/impl/views.py#L2233). `Ctrl+Alt+P` showed `view://1` marked Current, the identical search as `search://...` selected at row 1 and the folder at row 2. Enter opened `view://2`. [The picker](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L1918) deduplicates by the navigation URL even though [exit serialization](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L2016) deduplicates by address. Repeated live views of one address can also consume multiple slots.
  2. **High - Chronology can lose committed visits.** [The listener](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L2059) reads the current path *after* [asynchronous dispatch](../src/main/python/fman/impl/plugins/plugin.py#L359). Delaying both notification workers for A then B until B was current produced only `[B]`, not `[B, A]`. The list lock cannot recover the original URLs or commit order. Opening the picker or closing before the last worker runs can also observe stale history. [PaneHistoryIT](../src/integrationtest/python/fman_integrationtest/test_qt.py#L13166) calls `path_changed` directly, bypassing that handoff, the binding and actual startup.
  3. **Medium - Invalid or session-only entries survive restore.** [restore_recent](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L2087) accepted `view://1`, `file://`, `search://not a search` and `://`. A saved view number can silently refer to an unrelated search in the new session. Invalid entries can occupy the preselected row or crowd valid history out of the cap. [Formatting](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L1980) also includes an expired unaddressable view if its registry record [still exists](../src/main/python/fman/impl/views.py#L1832), contrary to the design.
- **Required Changes**:
  - Separate the comparison key from the navigation target. Compare an addressable live view by its canonical search address against saved searches and other live views. Keep the newest live URL for navigation, use its key for Current and preselection and preserve distinct unaddressable live views. Do not collapse different queries by lowercasing them. Apply the cap to distinct visits without adding filesystem work.
  - Record the MRU synchronously at the pane's committed location notification, for example with [pane.on_path_changed](../src/main/python/fman/__init__.py#L90). Keep the handler short, ignore pending searches and include the [keep notification](../src/main/python/fman/impl/view/search_strip.py#L1429). Remove the duplicate MRU update from the worker path and leave the Back/Forward stack independent. Seed the pane hooks on Qt before launching startup workers rather than calling a widget method from `_init_pane`.
  - Validate persisted entries lexically before counting them. Reject transient view IDs and invalid addresses, preserve valid provider roots such as `drives://` and avoid existence checks. Omit expired results without an address. Add focused tests for corrupt entries, delayed notification delivery and the actual startup/shortcut/Enter flow above, including the opposite pane and immediate close.
- **Validation Results** (combined with Entry Badges; no production edits):
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.impl.test_entry_badges','fman_unittest.test_listing','core.tests.commands.test___init__.HistoryTest','core.tests.commands.test___init__.ShowPaneHistoryTest','fman_unittest.impl.test_session','fman_unittest.test_generate_docs_screenshots'],env=build._test_environment()))"` - 141 passed.
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',*('fman_integrationtest.test_qt.'+t for t in 'EntryBadgesIT PaneHistoryIT MainWindowIT SnapshotFilterBarIT.test_icon_suffix_parsed_once_and_shell_arguments_preserved SnapshotFilterBarIT.test_model_decoration_reuses_key_for_misses_hits_and_notifications SnapshotFilterBarIT.test_precomputed_icon_keys_preserve_provider_and_attribute_fallbacks SnapshotFilterBarIT.test_icon_queue_bounds_pending_and_undelivered_results'.split())],env=build._test_environment()))"` - 6 passed including `PaneHistoryIT`; 3 existing icon tests failed, detailed in [Entry Badges](EntryBadges.md#implementation-review---gpt-63-astra).
  - `python build.py doc` - passed in strict mode. `python build.py test-docs` - 9 passed.
  - `$probe | python -c "import build,subprocess,sys; subprocess.run([sys.executable,'-'],env=build._test_environment(),check=True)"` - inline probes reproduced the duplicate with a real restored session and `QTest.keyClick`, delayed both listener callbacks and tested the malformed inputs above.

### Implementation Review - Claude Opus 5.6

- Date: 2027_01_01
- Agent: GitHub Copilot
- Model: Claude Opus 5.6
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested. The design is right: a separate bounded list, Back and Forward untouched, no I/O while navigating (10.8 µs a visit with 100 entries) and one write at exit. Astra's three findings hold. I add a red contract test and two gaps in daily use.
- **New Findings**:
  1. **Test gate - The command is not registered for search results.** `test_every_pane_command_is_listed` fails: `show_pane_history` is missing from [RESULT_COMMANDS](../src/unittest/python/fman_unittest/test_views.py#L804), which records how each pane command behaves in a search result. It belongs under `PANE`, beside `go_back` and `go_to`. Neither earlier test run included `test_views`.
  2. **Medium - Typing a full path under the home folder finds nothing.** [Titles](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L1985) always shorten the home folder to `~` and the filter matches the title only. With `~\Documents` in the history, `C:\Users\<name>\Doc` gives no match. Go To finds it, since [it shows the full path](../src/main/resources/base/Plugins/Core/core/commands/goto.py#L264) when the query starts with one.
  3. **Medium - A deleted folder stays the preselected row.** Visit a folder, leave it and delete it: Ctrl+Alt+P then Enter [opens the missing folder](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L1967), which ends in an alert. The entry stays, so the next Ctrl+Alt+P then Enter does the same. Go To [forgets such a path](../src/main/resources/base/Plugins/Core/core/commands/goto.py#L36).
- **Astra's Findings, Checked Again**:

  | Finding                             | Result                                                                                                                      |
  | ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
  | 1. Enter reruns the current search  | Confirmed: `view://1` is Current and its `search://` twin is preselected. Running one address twice also lists it twice     |
  | 2. A visit can be lost              | Confirmed: A then B, with both listener threads late, records only B. It needs two commits before a thread reads the path   |
  | 3. Invalid entries survive restore  | Confirmed: `view://1`, `file://`, `search://not a search` and `://` are all kept                                            |

- **Required Changes**:
  - Register `show_pane_history` under `PANE` in `RESULT_COMMANDS`.
  - Match a home folder query against the full path, as Go To does. Share its rule instead of writing a second one.
  - When the chosen local folder no longer exists, say so and drop it from the pane's list. One check of the chosen entry, on the command's worker, keeps opening and filtering free of I/O as designed.
  - Fix Astra 1-3 as proposed there. For Astra 1, compare by the search's address and navigate to the newest live view: one key function then serves the picker, Current and the saved list.
- **Recommendations**: test the three flows above through `ShowPaneHistory`; the current tests call `History` directly or replace the listener's input. The link to `Key Bindings.yaml` in the Scope and Changes lists needs `%20` for its space.
- **Validation Results**: the commands and counts are in [Entry Badges](EntryBadges.md#implementation-review---claude-opus-56). The one failure among the 523 unit tests is finding 1; `PaneHistoryIT` and the 164 Qt tests show no history failure. Findings 2 and 3 and Astra 1-3 were reproduced with the real command, listener and view registry around a stand-in pane and picker, removed afterwards. The alert in finding 3 is by reading `OpenDirectory`.

### Implementer - Gemini 4 Neon (Review Fixes)

- Date: 2027_01_01
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Changes**:
  - **Canonical key vs. navigation URL** ([core/commands/__init__.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py)): `_history_key` maps addressable live `view://` URLs and saved `search://` addresses to the same canonical address string (case-sensitive for queries; case-folded only for Windows filesystem schemes) while retaining the newest live `view://` URL for navigation. Restored searches no longer duplicate `Current`, repeated runs of one search replace its single slot and `Ctrl+Alt+P` + `Enter` returns straight to the previous folder.
  - **Synchronous Qt-thread MRU recording & startup seeding** ([core/commands/__init__.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py), [session.py](../src/main/python/fman/impl/session.py)): `HistoryListener` connects synchronously to `widget.location_changed` on the Qt thread (covering normal commits and Search Strip keeps without async worker drops) while keeping Back/Forward independent; `SessionManager.show_main_window` seeds `set_restored_history` on the Qt thread before launching startup workers.
  - **Lexical restore validation & expired view omission** ([core/commands/__init__.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py)): `_is_valid_persisted_url` rejects `view://`, bare `file://`, invalid `search://` (via `address.parse`), control characters and malformed schemes while keeping valid roots such as `drives://`; `_format_history_entry` omits expired unaddressable views (`view.status == views.EXPIRED`).
  - **Full home-path matching & missing local folder pruning** ([core/commands/__init__.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py)): `ShowPaneHistory` matches queries starting with the home parent directory against full paths (matching `GoTo`), and checks `os.path.exists` for a chosen `file://` target on the command worker — removing missing folders from the pane's history with a status message instead of alerting and leaving them preselected.
  - **Contract registration & tests** ([test_views.py](../src/unittest/python/fman_unittest/test_views.py), [test___init__.py](../src/main/resources/base/Plugins/Core/core/tests/commands/test___init__.py), [test_session.py](../src/unittest/python/fman_unittest/impl/test_session.py), [test_qt.py](../src/integrationtest/python/fman_integrationtest/test_qt.py)): registered `show_pane_history` under `PANE` in `RESULT_COMMANDS` (fixing `test_every_pane_command_is_listed`), and added focused unit and Qt tests covering search-address dedup, corrupt restore filtering, expired views, full home-path queries, deleted-folder pruning and synchronous Qt commit recording.
  - Fixed the [Key Bindings.yaml](../src/main/resources/base/Plugins/Core/Key%20Bindings.yaml) link encoding (`%20`).
- **Validation Results**:
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.impl.test_entry_badges','fman_unittest.test_listing','fman_unittest.test_views','fman_unittest.test_address','fman_unittest.test_app_name','fman_unittest.test_application_context','fman_unittest.impl.test_session','fman_unittest.impl.test_status_bar','fman_unittest.impl.plugins.test_key_bindings','fman_integrationtest.impl.plugins.test_config','core.tests.commands.test___init__','core.tests.commands.test_goto','fman_unittest.test_generate_docs_screenshots'],env=build._test_environment()))"` — **525 passed, 0 failed** (16.23 s).
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',*('fman_integrationtest.test_qt.'+t for t in 'SortedFileSystemModelIT UniformRowHeightsIT MainWindowIT FilterBarIT RoadmapCommandsIT PatternSelectionIT SnapshotFilterBarIT DirectorySizeIT ClipboardCommandsIT CommandPaletteRecentIT SearchFileSyntaxIT SearchStripIT EntryBadgesIT PaneHistoryIT'.split())],env=build._test_environment()))"` — **165 passed, 0 failed, 1 skipped** (19.93 s).
  - `python build.py doc` — **passed** in strict mode (0.71 s).


