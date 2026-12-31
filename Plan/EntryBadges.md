# Entry Badges and Link Target Status Bar

Indicate filesystem links (symbolic links, directory junctions and broken links), cloud-only placeholders (OneDrive-style Files On-Demand) and local sparse files with VS Code–style corner icon overlays in the existing Name column, without adding a column or slowing down directory scans. When the cursor rests on a symbolic link or directory junction, show its target path in the status bar.

## Task & Guidelines

- **Goal**: operator, 2026-12-31 ([TODO.md](../TODO.md)): "Add indication of a file / folder being a junction / symbolic links / etc..." with VS Code–style icon badges, distinct symbols, cloud/sparse file indication and status bar target display.
- **Operator Decisions** (2026-12-31):
  - Visual style: clean, colorless, borderless trailing vector indicator right-aligned at the right edge of the Name column (matching VS Code Explorer's placement after the text, tinted from the row's text color: `↗`, `⇄`, `✕`, `☁`, `⬚`), leaving file/folder icons untouched; no extra column and no filename text modification.
  - Symbols: support distinct symbols per entry kind, with an option (`distinct_entry_badges` in `AppSettings.yaml`, default `true`) to switch between distinct symbols and a unified link arrow.
  - Sparse and cloud files: indicate **both** cloud-only placeholders (OneDrive Files On-Demand / offline recall attributes) and local sparse files.
  - Target visibility: **Go to link target** stays the navigation action; show the highlighted link's target in the **Status Bar**; do **not** add a context-menu entry.
  - Documentation: document with a repeatable screenshot once implemented.
  - Process: create task document, document decisions and implement directly; review happens on the implementation.
- **Scope**:
  - **Included**:
    - Distinct bottom-right vector icon badges composited and cached by [ListingIcons](../src/main/python/fman/impl/model/listing_icons.py):
      - Symbolic link (file or folder, `IO_REPARSE_TAG_SYMLINK = 0xA000000C`): curved up-right link arrow.
      - Directory junction (`IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003` verified as a junction): forked/double-link teal arrow (or unified arrow when `distinct_entry_badges` is `false`).
      - Broken/dangling symbolic link or junction: red crossed-out badge.
      - Cloud-only placeholder (`FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS`, `FILE_ATTRIBUTE_RECALL_ON_OPEN` or `FILE_ATTRIBUTE_OFFLINE`): sky-blue cloud outline.
      - Local sparse file (`FILE_ATTRIBUTE_SPARSE_FILE` without cloud/offline attributes or cloud reparse tags): muted dotted hollow box.
    - Works in local folder panes (NTFS/ReFS native scan and `os.scandir` fallback) and generated search result views (`view://`) without changing `_items.pyd` or `Listing`.
    - Status bar link-target readout when the active pane's cursor rests on a local symbolic link or junction (or a `view://` row targeting one), showing e.g. `Symbolic link -> <target>`, `Junction -> <target>` or `Broken symbolic link -> <target>`.
    - Documentation in `docs/basics.md` and `Core/README.md`, plus a repeatable capture in `src/misc/generate_docs_screenshots.py`.
  - **Excluded**:
    - Extra columns, inline text glyphs in `Name.text`, context menu additions, link creation/operation policy changes (tracked separately in [LinkOperationPolicy.md](LinkOperationPolicy.md)), automatic hydration of cloud placeholders and shell `.lnk` shortcut target resolution.
  - **Compatibility**: preserves the public `fman` and `fman.listing.Listing` APIs, `_items.pyd` format and Windows portability (`UserSettings` only).
- **Acceptance Criteria**:
  - Visible symbolic links, directory junctions, broken links, cloud-only placeholders and local sparse files display crisp corner badges on their icons without mutating Name text, Filter Bar matching or sort order.
  - Ordinary files incur zero additional filesystem I/O during scan, paint or cursor movement.
  - Cloud-only placeholders never trigger target resolution, `SHGetFileInfoW` on disk paths or file hydration; hydrated cloud files (reparse point without recall/offline flags) are not falsely badged as cloud-only or links.
  - Resting the cursor on a symbolic link or junction displays its kind and target in the status bar as plain text (never HTML) and clears cleanly when moving off, without clobbering Filter Bar counts or transient command messages.
  - Setting `distinct_entry_badges: false` in `AppSettings.yaml` switches junction and symlink badges to the unified link arrow.
  - Focused unit tests, Qt integration tests, `python build.py doc` and `python build.py test-docs` pass.

## Design Review

### Initial Design - Gemini 4 Neon

- Date: 2026_12_31
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Architecture & Data Flow**:
  - New host helper [entry_badges.py](../src/main/python/fman/impl/model/entry_badges.py) owns:
    - Attribute constants (`FILE_ATTRIBUTE_SPARSE_FILE`, `FILE_ATTRIBUTE_REPARSE_POINT`, `FILE_ATTRIBUTE_OFFLINE`, `FILE_ATTRIBUTE_RECALL_ON_OPEN`, `FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS`) and reparse tag constants (`IO_REPARSE_TAG_MOUNT_POINT`, `IO_REPARSE_TAG_SYMLINK`, cloud tag mask).
    - Fast synchronous attribute classification (`classify_attributes(attributes)`) returning `BADGE_CLOUD`, `BADGE_SPARSE`, `NEEDS_PROBE` or `BADGE_NONE` with zero I/O.
    - Off-Qt reparse-point classification (`probe_reparse_entry(path, attributes)`) using `os.lstat(path)` (`st_reparse_tag`), `os.path.isjunction(path)` and target `os.stat(path)` (for symlinks/junctions only) to return `BADGE_SYMLINK`, `BADGE_JUNCTION`, `BADGE_BROKEN_LINK`, `BADGE_CLOUD`, `BADGE_SPARSE` or `BADGE_NONE`.
    - Off-Qt link-target reader (`read_link_target(path)`) returning `(kind_label, target_display, is_broken)` or `None` via `os.lstat`, `os.readlink` (stripping `\\?\` / `\??\` display prefixes cleanly) and `os.stat`.
    - Vector `QPainter` badge compositing onto 32×32 ARGB32 `QPixmap` icons with dark contrast halo and distinct glyphs per badge kind (respecting `distinct_entry_badges`).
  - [ListingIcons](../src/main/python/fman/impl/model/listing_icons.py):
    - Uses `classify_attributes` synchronously on Qt.
    - For `BADGE_CLOUD` and `BADGE_SPARSE`: returns badged generic fallback immediately, then loads the extension/folder generic icon via `SHGetFileInfoW(..., SHGFI_USEFILEATTRIBUTES)` (never touching disk) and composites the badge into `_cache`.
    - For `NEEDS_PROBE` (`FILE_ATTRIBUTE_REPARSE_POINT`): queues the visible row on the existing worker thread, probes via `probe_reparse_entry`, loads the safe generic extension/folder icon (never `SHGetFileInfoW` on the link path) and caches the badged icon keyed by `(path, identity, mtime, attributes, distinct_mode)`.
  - Status bar target display in [MainWindow](../src/main/python/fman/impl/widgets.py):
    - Tracks current row changes on the active pane (`selectionModel().currentRowChanged`, model commit and focus change).
    - Reads the current row's attributes from the committed `Listing` on Qt; when `attributes & FILE_ATTRIBUTE_REPARSE_POINT == 0`, does zero work and clears only its own `_showing_link_target` status text.
    - When `FILE_ATTRIBUTE_REPARSE_POINT` is set, starts a 40 ms single-shot debounce timer and runs `read_link_target` on a single lazily created daemon worker with generation checking and queued Qt delivery.
    - Sets `Qt.PlainText` on `_status_bar_text` (elided to fit, full text in tooltip) only if no Filter Bar or transient command message has taken ownership.
- **Alternatives Considered**:
  - Storing reparse tags inside `_items.pyd` (Rust): rejected because it adds binary/table format changes and requires rebuilding `_items.pyd` without improving visible-row latency, whereas `Listing.attributes` already identifies every reparse/cloud/sparse entry with zero extra scan I/O and `ListingIcons` already probes only visible rows off-Qt.
  - Adding a dedicated Type/Link column or mutating `Name.text`: rejected by operator (Option A chosen; keeps Name text pure for Filter Bar, sorting and rename).
  - Calling `SHGetFileInfoW` on link/cloud paths directly: rejected because Shell can hydrate cloud placeholders or stall on unreachable network link targets.
- **Runtime Effects**:
  - Startup and idle: zero background jobs, timers or threads until a visible reparse point or highlighted reparse row is encountered.
  - Directory scans: zero change to 200,000-file NTFS/ReFS scan speed or memory.
  - Ordinary files: one bitwise AND on `attributes` per painted row and cursor move.
  - Badged/link rows: bounded to visible rows (icons) and one debounced worker lookup for the single highlighted link (status bar), with cancellation/stale-generation rejection and shutdown cleanup.
- **Planned Tests**:
  - Unit tests (`fman_unittest.impl.test_entry_badges`): attribute classification, reparse-tag classification (symlink, junction, broken link, cloud tag, hydrated cloud file, local sparse file), link-target formatting and `\\?\` prefix cleanup, `ListingIcons` badge caching and distinct vs. unified mode.
  - Qt integration tests (`fman_integrationtest.test_qt`): link/sparse/cloud icon rendering in a real pane and status bar link-target display/clearing without clobbering Filter Bar or transient messages.
  - Docs/screenshot checks: `python build.py doc`, `python -m unittest fman_unittest.test_generate_docs_screenshots -v` and `python build.py test-docs`.

### Review - Operator

- Date: 2026_12_31
- Agent: Operator (Royi)
- Model: Not applicable
- Effort: Not applicable
- Context Window: Not applicable

- **Verdict**: Approved (operator chose Option A, both cloud and local sparse badges, distinct-symbol option and status bar target display, and requested direct implementation followed by implementation review).
- **Findings**: Not applicable — design review skipped by operator instruction.
- **Recommendations**: Not applicable.

### Final Design - Gemini 4 Neon

- Date: 2026_12_31
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Consolidated Design**: Identical to Initial Design above, incorporating all operator decisions (Option A icon overlays, distinct symbols with `distinct_entry_badges` setting in `AppSettings.yaml`, both cloud-only placeholders and local sparse files, status bar link-target readout without context-menu changes, docs and screenshot capture).
- **Review Decisions**: All operator decisions accepted directly.
- **Implementation Steps**:
  1. Add `distinct_entry_badges: true` to `Core/AppSettings.yaml` and wire config reading into `ListingIcons`.
  2. Create `src/main/python/fman/impl/model/entry_badges.py` with classification, link-target reading and vector badge compositing.
  3. Integrate entry badges into `src/main/python/fman/impl/model/listing_icons.py` and `SortedFileSystemModel` / `ListingModel`.
  4. Add debounced, generation-guarded status bar link-target readout in `src/main/python/fman/impl/widgets.py`.
  5. Add focused unit and Qt integration tests.
  6. Update `docs/basics.md`, `Core/README.md`, `src/misc/generate_docs_screenshots.py` and `src/docstest/python/test_docs_gallery.py`.
- **Validation Plan**:
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.impl.test_entry_badges', '-v'], env=build._test_environment()).returncode)"`
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt.EntryBadgesIT'], env=build._test_environment()).returncode)"`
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
  - Added [entry_badges.py](../src/main/python/fman/impl/model/entry_badges.py): zero-I/O attribute classification (`classify_attributes`), off-Qt reparse-tag probing (`probe_reparse_entry`), off-Qt link-target reading and Windows prefix cleanup (`read_link_target`, `format_target_path`), `distinct_entry_badges` setting reader and borderless VS Code-style vector cell indicator painting (`paint_cell_badge`) for symbolic links, directory junctions, broken links, cloud-only placeholders and local sparse files.
  - Added [entry_badge_delegate.py](../src/main/python/fman/impl/view/entry_badge_delegate.py) and wired it onto column 0 of `FileListView` in [view/__init__.py](../src/main/python/fman/impl/view/__init__.py): leaves file/folder icons clean, reserves a 24 px trailing strip only for badged rows so long names elide cleanly before the indicator, and accounts for the strip in elided-text tooltips.
  - Updated [listing_icons.py](../src/main/python/fman/impl/model/listing_icons.py) and [model/listing.py](../src/main/python/fman/impl/model/listing.py): kept icons clean, exposed `ListingIcons.badge()` via `ENTRY_BADGE_ROLE` on column 0, probed only visible reparse points off-Qt and extracted safe generic `SHGFI_USEFILEATTRIBUTES` icons so Shell never probes link paths or hydrates cloud files.
  - Updated [widgets.py](../src/main/python/fman/impl/widgets.py): added `DirectoryPaneWidget.cursor_changed` and `get_cursor_reparse_path` (zero-I/O check on committed listing) plus debounced, generation-guarded off-Qt status bar link-target display in `MainWindow` using `Qt.PlainText` and tooltip without clobbering Filter Bar counts or timed messages.
  - Updated [AppSettings.yaml](../src/main/resources/base/Plugins/Core/AppSettings.yaml): added `distinct_entry_badges: true`.
  - Added unit tests in [test_entry_badges.py](../src/unittest/python/fman_unittest/impl/test_entry_badges.py) and Qt integration tests (`EntryBadgesIT`) in [test_qt.py](../src/integrationtest/python/fman_integrationtest/test_qt.py).
  - Updated [docs/basics.md](../docs/basics.md), [Core/README.md](../src/main/resources/base/Plugins/Core/README.md), [generate_docs_screenshots.py](../src/misc/generate_docs_screenshots.py), [test_generate_docs_screenshots.py](../src/unittest/python/fman_unittest/test_generate_docs_screenshots.py) and [test_docs_gallery.py](../src/docstest/python/test_docs_gallery.py) with the `entry-badges` repeatable capture (`royifilemanager-entry-badges.png`).
- **Deviations**: Updated visual placement per operator screenshot feedback from corner icon overlay to clean trailing right-aligned Name-cell indicator matching VS Code Explorer.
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

- **Verdict**: Changes requested. The trailing, monochrome Name-cell indicator matches the operator's revised decision. Keep it rather than reverting to icon overlays. No change to the public listing format is needed.
- **Findings**:
  1. **High - A followed search result can hide a link and send its real path to the Shell.** With a real directory junction, `fd` through the bundled generator (`type:d links:on`) returned the junction, but [the metadata reader](../src/main/python/fman/impl/views.py#L396) supplied the target's `0x10` instead of the entry's `0x410`. [ListingIcons.key](../src/main/python/fman/impl/model/listing_icons.py#L117) treated it as a plain directory with an individual icon. [The status lookup](../src/main/python/fman/impl/widgets.py#L118) also skipped it. The native dense-folder path retains the entry's own attributes, so behavior depends on how the result was populated. Separately, [matching-line rows](../src/main/python/fman/impl/views.py#L668) have zero attributes and no metadata pass, not evidence of an ordinary file.
  2. **High - A rescan can leave a healthy badge on a broken junction.** [The probe key](../src/main/python/fman/impl/model/listing_icons.py#L126) describes the entry, not target availability. I let a real junction's badge settle, removed its empty target outside the shown folder and rescanned. With equal link and target modification times the native scan reused the listing. The badge still said `junction` while the status reader said `Broken junction`. A non-following generated result retained the same key too. Neither a fresh scan nor an unchanged refresh invalidates the probe. Clearing only `_badges` is insufficient: [the icon cache hit](../src/main/python/fman/impl/model/listing_icons.py#L174) prevents a new probe.
  3. **High - Obsolete target reads queue up and can delay exit.** [Dispatch](../src/main/python/fman/impl/widgets.py#L921) submits every debounced request to a single-worker executor. The generation check rejects delivery, not work. Blocking B and requesting C, D then E ran all four reads after release. A slow network target delays the current result behind every discarded request. [Window close](../src/main/python/fman/impl/widgets.py#L1040) cancels queued futures only. Python joins the running executor thread at shutdown even with `wait=False`, unlike the planned daemon worker.
  4. **Medium - The status can describe the wrong row or overwrite a command.** Moving from A to a blocked B left A's text and tooltip visible [until delivery](../src/main/python/fman/impl/widgets.py#L904). Posting `Indexing files...` without a timeout during a pending read then allowed the link result to replace it: [delivery](../src/main/python/fman/impl/widgets.py#L941) checks the timer, not message ownership. This is a real [Find by Name progress message](../src/main/resources/base/Plugins/SearchFileFuzzy/search_file_fuzzy/__init__.py#L96). The new Qt test does not activate a filter or wait for a blocked result to arrive.
  5. **Medium - Access denied is not a dangling link.** Injecting `PermissionError` from the target stat yielded both `broken_link` and `Broken symbolic link`. [Probe](../src/main/python/fman/impl/model/entry_badges.py#L90) and [status](../src/main/python/fman/impl/model/entry_badges.py#L152) treat every `OSError` as absence. Compare [Go to link target](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L1372), which distinguishes missing from unreadable.
  6. **Test gate - Three existing Qt regressions are red.** [The job shape](../src/integrationtest/python/fman_integrationtest/test_qt.py#L3212) gained `plain`, [the notification](../src/integrationtest/python/fman_integrationtest/test_qt.py#L3238) gained role 293 even for ordinary icons and [the fallback test](../src/integrationtest/python/fman_integrationtest/test_qt.py#L3273) still expects no worker for reparse/offline entries. These failures reflect changed expectations, not proof that a cloud file was opened. The new tests bypass the actual delegate. [The gallery](../src/misc/generate_docs_screenshots.py#L433) ignores sparse setup failure and waits for status and idle icons, not the badges it claims to show.
- **Required Changes**:
  - Preserve the entry's own flags independently of followed metadata. Keep unknown rows on safe generic icons. Cover the real `fd` case, including no real-path Shell call. Resolve the matching-line gap without adding per-line or paint-time I/O, or explicitly agree on a narrower scope.
  - Revalidate visible link health on refresh, including an unchanged listing. Reject late probe results from before the refresh. Keep generic icon reuse independent of probe freshness. Test removing and recreating the target. Share the distinction between missing and inaccessible targets across both displays.
  - Use one active job and one replaceable pending job, for example [LatestJobs](../src/main/python/fman/impl/model/listing.py#L53). Clear only the old link's text and tooltip immediately on a path change. Respect filter, timed and untimed command ownership. Test blocked reads, pane switches, filter changes and shutdown.
  - Reconcile the three existing tests with the intended loader arguments, role changes and I/O guarantees rather than deleting them. Exercise real Name-cell rendering and verify the junction, broken and sparse fixture states before capture. Keep the ordinary-row path lean: [both roles](../src/main/python/fman/impl/model/listing.py#L651) currently rebuild the same key, including parsing the suffix. Check attributes before building a badge key; avoid a [settings lookup per badged paint](../src/main/python/fman/impl/view/entry_badge_delegate.py#L47).
- **Validation Results** (combined with Pane History; no production edits):
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.impl.test_entry_badges','fman_unittest.test_listing','core.tests.commands.test___init__.HistoryTest','core.tests.commands.test___init__.ShowPaneHistoryTest','fman_unittest.impl.test_session','fman_unittest.test_generate_docs_screenshots'],env=build._test_environment()))"` - 141 passed.
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',*('fman_integrationtest.test_qt.'+t for t in 'EntryBadgesIT PaneHistoryIT MainWindowIT SnapshotFilterBarIT.test_icon_suffix_parsed_once_and_shell_arguments_preserved SnapshotFilterBarIT.test_model_decoration_reuses_key_for_misses_hits_and_notifications SnapshotFilterBarIT.test_precomputed_icon_keys_preserve_provider_and_attribute_fallbacks SnapshotFilterBarIT.test_icon_queue_bounds_pending_and_undelivered_results'.split())],env=build._test_environment()))"` - 6 passed, 3 failed as detailed above.
  - `python build.py doc` - passed in strict mode. `python build.py test-docs` - 9 passed.
  - `$probe | python -c "import build,subprocess,sys; subprocess.run([sys.executable,'-'],env=build._test_environment(),check=True)"` - inline probes for findings 1-5 used temporary junctions, the `fd` generator, a blocked status reader and injected access denial. No live cloud account or network outage was needed or tested.

### Implementation Review - Claude Opus 5.6

- Date: 2027_01_01
- Agent: GitHub Copilot
- Model: Claude Opus 5.6
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested. The indicator looks right: no paint seam on marked or cursor rows, no change to names, sorting or the scan. Astra's findings hold. I add one high and two medium defects, among them an icon regression on ordinary local files.
- **New Findings**:
  1. **High - One unreachable link stops every icon of its pane.** [The probe](../src/main/python/fman/impl/model/listing_icons.py#L215) reads the link's target on the pane's only icon thread. With one probe blocked, 0 of 3 icons of the *next* folder arrived in 2 s and all 3 arrived once it was released. One `os.stat` of an unreachable share took 21.0 s here, and each such link waits its turn. In 0.30.0 link rows never reached that thread.
  2. **Medium - Sparse files lose their own icons (regression).** [The key](../src/main/python/fman/impl/model/listing_icons.py#L131) treats a local sparse file as a cloud placeholder and asks the Shell for a generic icon. For a sparse copy of `regedit.exe`, 0.30.0 loaded the program's icon and this build loads the generic `.exe` one. Sparse `.ico`, `.lnk` and `.url` files are affected too. A sparse file is local, so reading it is safe. [The new test](../src/integrationtest/python/fman_integrationtest/test_qt.py#L13058) asserts the regression.
  3. **Medium - A mounted volume is reported as a junction.** On Windows `os.path.isjunction` is true for every mount-point tag, so [the guard](../src/main/python/fman/impl/model/entry_badges.py#L98) can never reject one. A folder linked to a volume GUID path got the junction indicator and `Junction → \\?\Volume{...}\`. [The unit test](../src/unittest/python/fman_unittest/impl/test_entry_badges.py#L88) passes only because it injects an `isjunction` that returns `False`.
  4. **Low - Fitting the column hides the end of a badged name.** [The delegate](../src/main/python/fman/impl/view/entry_badge_delegate.py#L19) has no `sizeHint`, so [the fit](../src/main/python/fman/impl/view/resize_cols_to_contents.py#L80) ignores the 24 px strip. A 394 px name got a 394 px column and 370 px of room.
  5. **Low - The indicator ignores the row's text color.** The style sheet turns a marked row's name pink (`#f92672`) and [the indicator](../src/main/python/fman/impl/view/entry_badge_delegate.py#L42), read from the palette, stays white. The decision was "tinted from the row's text color".
  6. **Low - A long target is cut without an ellipsis.** The design says "elided to fit". [The label](../src/main/python/fman/impl/widgets.py#L950) gets the whole text: 2,449 px in 958 px, with the target's end lost. The tooltip has it.
- **Astra's Findings, Checked Again**:

  | Finding                        | Result                                                                                                                                                    |
  | ------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | 1. Followed search results     | Confirmed: `views._metadata` gives a junction `0x410` without **Follow links** and `0x10` with it                                                         |
  | 2. Stale badge after a refresh | Confirmed in a real pane: the badge says `junction`, the status bar `Broken junction`                                                                     |
  | 3. Queued reads, late exit     | Exit confirmed: with a 6 s read, the process ended 6.00 s after its window closed. The queue: by reading                                                  |
  | 4. Overwritten message         | Confirmed: `Indexing files...` was replaced                                                                                                               |
  | 5. Access denied is "broken"   | Confirmed by reading                                                                                                                                      |
  | 6. Three red Qt tests          | Confirmed; the only failures among 164 tests                                                                                                              |
  | Ordinary-row cost              | No gate: 1.38 ms a frame of 20 rows with the delegate, 1.25 ms without; 2.05 and 1.14 ms if all are links. Reusing the key is a tidy-up                   |

- **Required Changes**, in this order:
  1. **Split icons from probes.** Give link rows an ordinary generic icon key and probe them on a separate lane with its own cache. Drop the probe results when a scan of the location finishes and reject those that began before it. This fixes finding 1 and Astra 2 together, and an icon cache hit no longer blocks a new probe.
  2. **One link reader for both displays.** `probe_reparse_entry` and `read_link_target` classify the same entry twice. Use one function that returns the kind, the target and its state: present, missing or unreadable (Astra 5). Tell a mounted volume by its `\\?\Volume{` target and drop the `isjunction` parameter. Test it on real entries: junctions need no privilege.
  3. **Sparse files keep their normal icon key**; only cloud placeholders stay generic. Correct the test.
  4. Fix Astra 1, 3 and 4 as proposed there. For Astra 3, the reader must also not hold up exit: use a daemon lane such as `LatestJobs`, not a `ThreadPoolExecutor`.
  5. Update the three Qt tests to the intended behavior.
- **Recommendations**: fix findings 4-6 in the same pass. Resolve the row's path through `ListingIcons._place` or `views.folder_targets`: [get_cursor_reparse_path](../src/main/python/fman/impl/widgets.py#L118) is one more copy of the root-and-label join that [Roadmap 002](Roadmap002.md) wants gone. Document `distinct_entry_badges` in [configuration.md](../docs/configuration.md) beside the other `AppSettings.yaml` options and add both captures to the list in [DEVELOPMENT.md](../DEVELOPMENT.md#documentation-screenshots). CHANGELOG is still to be written at completion.
- **For the Operator to Decide**: what a mounted volume shows. Proposed: no indicator, and `Mounted volume → <target>` in the status bar.
- **Not Verified**: downloaded OneDrive files. This process runs in Windows' placeholder mode 1, which hides a cloud file's reparse point. If such a file keeps its sparse flag it would show as a local sparse file. The OneDrive folder here has no placeholders to test with (20,013 entries, attributes only), so check this on a machine with Files On-Demand before release.
- **Validation Results** (combined with [Pane History](PaneHistory.md); no production edits):
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',*('fman_integrationtest.test_qt.'+t for t in 'SortedFileSystemModelIT UniformRowHeightsIT MainWindowIT FilterBarIT RoadmapCommandsIT PatternSelectionIT SnapshotFilterBarIT DirectorySizeIT ClipboardCommandsIT CommandPaletteRecentIT SearchFileSyntaxIT SearchStripIT EntryBadgesIT PaneHistoryIT'.split())],env=build._test_environment()))"` - 164 tests: 3 failed, 1 skipped.
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.impl.test_entry_badges','fman_unittest.test_listing','fman_unittest.test_views','fman_unittest.test_address','fman_unittest.test_app_name','fman_unittest.test_application_context','fman_unittest.impl.test_session','fman_unittest.impl.test_status_bar','fman_unittest.impl.plugins.test_key_bindings','fman_integrationtest.impl.plugins.test_config','core.tests.commands.test___init__','core.tests.commands.test_goto','fman_unittest.test_generate_docs_screenshots'],env=build._test_environment()))"` - 523 tests: 1 failed, see Pane History.
  - Probes through `build._test_environment()`, removed afterwards: temporary junctions, a volume link and a sparse program; a real pane with the application's palette, style and theme; `listing_icons.py` of `HEAD` against the working tree.
  - Not run: `python build.py doc` and `python build.py test-docs`, which passed in the previous review, and the full suite.

### Implementer - Gemini 4 Neon (Review Fixes)

- Date: 2027_01_01
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Operator Decisions** (2027-01-01):
  - Mounted volumes (`\\?\Volume{...}\`): omit indicator and status-bar display for now; tracked as a one-line item in [TODO.md](../TODO.md).
  - Matching-line search results (`rg` lines): omit entry badges so line results retain zero per-line `stat` overhead.
- **Changes**:
  - **Unified link inspection** ([entry_badges.py](../src/main/python/fman/impl/model/entry_badges.py)): added `LinkInfo`, `inspect_link`, `badge_for_link` and `format_link_status` as the single source of truth for both badges and status bar. Distinguishes `LINK_MISSING` (broken badge / `Broken ...`) from `LINK_INACCESSIBLE` (`PermissionError` / other `OSError` — keeps normal link badge and shows `(inaccessible) → ...`), excludes volume mount points by `\\?\Volume{` / `\??\Volume{` target prefix without `isjunction`, and provides shared `location_prefix` / `row_path`.
  - **Separated probe lane from icons** ([entry_badges.py](../src/main/python/fman/impl/model/entry_badges.py), [listing_icons.py](../src/main/python/fman/impl/model/listing_icons.py), [model/__init__.py](../src/main/python/fman/impl/model/__init__.py), [model/listing.py](../src/main/python/fman/impl/model/listing.py)): added dedicated daemon `EntryBadgeProber` owned by `SortedFileSystemModel`, invalidated on every location switch and scan completion (including unchanged listings) with generation-guarded stale-result rejection. Restored `ListingIcons` to its clean job/notification contract (all 3 `SnapshotFilterBarIT` tests pass unmodified), kept local sparse files on their own individual icons and guarded `FILE_ATTRIBUTE_RECALL_ON_OPEN` (`0x40000`) alongside existing cloud/reparse fallbacks. `ListingModel.data(ENTRY_BADGE_ROLE)` short-circuits ordinary rows with zero key building or suffix parsing.
  - **Preserved own attributes in followed search results** ([views.py](../src/main/python/fman/impl/views.py)): `_stat` reads `lstat` first and keeps `own_attributes` when following links, matching NTFS native scan semantics.
  - **Status bar ownership, daemon worker and elision** ([widgets.py](../src/main/python/fman/impl/widgets.py)): replaced `ThreadPoolExecutor` with daemon `LatestJobs(capacity=1)` (one active + one replaceable pending, non-blocking close), tracked explicit `_status_owner` (`ready` / `link` / `filter` / `message`), cleared old link text immediately on cursor move, protected both timed and untimed command messages (e.g. `Indexing files...`) and Filter Bar status, elided long targets (`Qt.ElideMiddle`) with full tooltip and re-elided on resize, and reused `row_path`.
  - **Delegate & docs polish** ([entry_badge_delegate.py](../src/main/python/fman/impl/view/entry_badge_delegate.py), [docs/configuration.md](../docs/configuration.md), [DEVELOPMENT.md](../DEVELOPMENT.md), [generate_docs_screenshots.py](../src/misc/generate_docs_screenshots.py), [TODO.md](../TODO.md)): added `sizeHint` reserving `BADGE_SLOT` for badged rows, cached QSS rendered foreground color so marked rows tint `#f92672`, cached `distinct_entry_badges_enabled()` (0.5 s TTL), verified sparse setup and `ENTRY_BADGE_ROLE` values in the screenshot capture, documented `distinct_entry_badges` in `docs/configuration.md` and added the captures to `DEVELOPMENT.md`.
  - **Tests** ([test_entry_badges.py](../src/unittest/python/fman_unittest/impl/test_entry_badges.py), [test_qt.py](../src/integrationtest/python/fman_integrationtest/test_qt.py)): added real junction, `views._metadata(follow=True)`, `PermissionError`, volume-mount, blocked-probe icon isolation, sparse custom icon, refresh broken/restored revalidation, delegate `sizeHint`/marked-color and status-bar ownership/elision/non-blocking-close regressions.
- **Validation Results**:
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.impl.test_entry_badges','fman_unittest.test_listing','fman_unittest.test_views','fman_unittest.test_address','fman_unittest.test_app_name','fman_unittest.test_application_context','fman_unittest.impl.test_session','fman_unittest.impl.test_status_bar','fman_unittest.impl.plugins.test_key_bindings','fman_integrationtest.impl.plugins.test_config','core.tests.commands.test___init__','core.tests.commands.test_goto','fman_unittest.test_generate_docs_screenshots'],env=build._test_environment()))"` — **525 passed, 0 failed** (16.23 s).
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',*('fman_integrationtest.test_qt.'+t for t in 'SortedFileSystemModelIT UniformRowHeightsIT MainWindowIT FilterBarIT RoadmapCommandsIT PatternSelectionIT SnapshotFilterBarIT DirectorySizeIT ClipboardCommandsIT CommandPaletteRecentIT SearchFileSyntaxIT SearchStripIT EntryBadgesIT PaneHistoryIT'.split())],env=build._test_environment()))"` — **165 passed, 0 failed, 1 skipped** (19.93 s).
  - `python build.py doc` — **passed** in strict mode (0.71 s).
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'src.docstest.python.test_docs_gallery.DocsGalleryTest.test_entry_badges_and_pane_history_captures_render_real_state', '-v'], env=build._test_environment()).returncode)"` — passed (note: `build.py test-docs` ran 8/9 passing, with unrelated `find-files-strip` losing Windows foreground focus while VS Code was active; `find-files-strip` passes under `QT_QPA_PLATFORM=offscreen`).


