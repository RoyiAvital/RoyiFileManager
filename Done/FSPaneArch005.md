# File System and Pane Architecture 005: Generated Views

Status: Completed (2026-12-07), closed by the operator after the second review fixes; every gate the suite measures is met ([Generated Views 001](../Done/GeneratedViews001.md)). Superseded statuses (2026-12-07): Implemented, second review fixes applied, awaiting implementation review 3; Implemented, review fixes applied, awaiting implementation re-review; Implemented, awaiting implementation review; complete within 1 s met, heartbeat gap ≤ 17 ms missed and moved to Generated Views 001; Implemented, two speed gates missed; Final Design, implementing (operator: "Focus on `Plan\FSPaneArch005.md` and implement it."); Revised Design, reviewed by Neon and Astra (changes requested); scope narrowed the same day to presenting results (operator), with Move, Rename and Delete moved to [FSPaneArch006](../Done/FSPaneArch006.md). The first slice of P6 of [FSPaneArch007](../Plan/FSPaneArch007.md), the grand plan, on its [Generators, Shapers and Actions](../Plan/FSPaneArch007.md#generators-shapers-and-actions-operator-2026-12-07). Earlier superseded statuses (2026-12-07): Revised Design, awaiting review; Initial Design, awaiting review.

Shift+F7 (names, `fd`) and Alt+F7 (contents, `rg`) turn the pane's location bar into a Search Strip: one line of query, one line of toggles, and the results streaming into the pane as a generated view. A view is a pane location: breadcrumbs show how it was made, Backspace returns to the view or folder it came from, history covers it and Ctrl+R reruns its chain. A contents search runs on a folder or on what a view shows or selects, so `fd` then `rg` is a pipeline. Every view is an item table, so the Filter Bar, sort and QuickView work on it as in a folder, and Enter, View, Edit and Copy act on its files. Move, Rename and Delete follow in [FSPaneArch006](../Done/FSPaneArch006.md). The bundled `fd.exe` and `rg.exe` stay processes. The old Find Files and Search Files forms stay as they are, as examples of the UI Elements.

## Task & Guidelines

- **Goal**: Operator direction (2026-12-07): "One can use `fd` to search for some files and then we can use `ripgrep` to search their content. The grand vision was just like pipelining objects in PowerShell. Some operations create the main object and other operations work on it."
  - Today the results open in separate QuickTable windows ([search.md](../docs/search.md#results-table)): at most 10,000 rows, no marks, no F5, F6 or Delete, no QuickView and no second search on the results.
  - **Operator decisions (2026-12-07)**, recorded in the grand plan:
    - Generators create views; shapers (the Filter Bar, sort, hidden files) shape a view and never create one; actions act on items.
    - "Shown items" records the shapers' state (the Filter Bar text and the hidden-files setting), reapplied when the chain reruns. "Selected items" records the selected rows.
    - Ctrl+R in a view reruns the whole chain, each step on its recorded input.
    - Superseded the same day: "The `fd` and `rg` results tables retire." The old Find Files and Search Files forms and their results tables stay unchanged, as examples of the UI Elements.
    - The Search Strip, accepted with its [mockup](FSPaneArch005.html): the location bar becomes the query; every option is a toggle, a typed token or a field of an options sheet, all three editing the same query.
    - Copy and Move from a view refuse same-name files before starting and list them.
  - **Operator clarification (2026-12-07): file actions in the first slice.** This supersedes the read-only delivery recommendation below. Treat displayed files as static; browsing does not poll them. When the user invokes Copy, Move, Edit, Rename or Delete, capture the distinct target paths from the chosen rows. Before acting, check on the filesystem that each target is still at its captured path and is the expected kind. Check only those targets, not the whole view. Keep the command's existing confirmations and safety checks.
  - **Operator direction (2026-12-07, after the reviews): presenting results and Copy.** This narrows the clarification above.
    - "Limit `Plan\FSPaneArch005.md` to presenting results. Create `Plan\FSPaneArch006.md` for the additional operations."
    - "We aim for single computer single user use case." Verifying that a file is the exact same one matters only when several programs change the files at once, which is not a goal.
    - "Regular copy should just work. Copy internally checks the file location in any case. In case the file moved it will say the file is no longer there. The only issue is to handle intersection of 2 or more files with the same name. So we can add a check only for this."
    - So Enter, View (F3), Edit (F4), QuickView and Copy (F5) act on the rows' files with their existing checks: Copy reports a missing source ("Could not copy …", then Skip or Abort) and Edit refuses one ("Choose an existing file"). Copy adds one check: two chosen files with the same name refuse the Copy before anything is written, as Pack already does ([archives.md](../docs/archives.md)). Move, Rename, Delete, drag and drop and views following those changes move to [FSPaneArch006](../Done/FSPaneArch006.md).
  - **Operator direction (2026-12-07): smooth and fast.** "What I care is to keep things smooth and fast. Also for copy / move / delete file operations." With [AGENTS.md](../AGENTS.md)'s single user on his own computer, this ranks the design's choices:
    - No check is added that costs a file system call per file unless the operation needs it. Copy's same-name check runs in memory on the captured paths.
    - The Qt thread never waits on a tool, a file system call or a table build: streaming, metadata, matching and Copy's preparation run on workers, and the pane gets whole tables at a pace that keeps its heartbeat.
    - `fd` keeps doing the pruning: it gets a pattern widened to every case form the Filter Bar accepts (`i` becomes `[iIıİ]`), and the host filters only its output, natively. Probe (2026-12-07): the widened class found `I`, `ı` and `İ`; `fd` took 26 ms on 50,000 files whether it printed 500 rows or all of them.
    - Speed is a gate, not a goal: step 1 measures the budgets below before any optimization is chosen.
- **Scope**:
  - **Included**:
    - Views as pane locations (`view://`) for the session: breadcrumbs in the location bar, Backspace and Alt+Up to the input view or folder with its shapers and cursor, Alt+Left and Alt+Right, Ctrl+R, Stop.
    - The Search Strip (Revised Design): Shift+F7 and Alt+F7 open it in the active pane; toggles, tokens with autocomplete, the options sheet, search as you type, the scope menu and keeping a result as a step.
    - Names (`fd`) as a generator. Its input is a folder: the current one, the first folder of a view's chain or the other pane's.
    - Contents (`rg`) as a generator. Its input is a folder (as for Names), the shown items or the selected items; its rows are matching lines or files.
    - Flat view: Names with no pattern, as one command. It supersedes [Flat View](../Plan/FlatView.md) when approved.
    - Rows in the item table: a key, the relative path as display name, the target file, Size, Modified and attributes; Line and Text for matching lines.
    - Opening and copying the rows' files, each file once: Enter, View (F3), Edit (F4), QuickView and Copy (F5), with their existing checks. Copy puts the files directly in the destination and refuses two files with the same name, ignoring case, before writing anything. The `_src_dir` layout bug ([FSPaneArch007](../Plan/FSPaneArch007.md) F19) is fixed.
    - Commands that change files or the location (Move, Rename, Delete, Paste, New folder, Pack) refuse in a view, with a message, until [FSPaneArch006](../Done/FSPaneArch006.md). A view starts no drag and accepts no drop.
    - A view shows its results as found; browsing does not check them. Ctrl+R updates them.
    - Metadata of result paths read without the GIL, replacing the per-row Python `os.stat` of both plug-ins, if step 1 confirms the gain.
    - The generator contract, internal to the host; P7 publishes it.
    - [search.md](../docs/search.md), [advanced.md](../docs/advanced.md#same-named-files-in-one-batch) (Copy from a view refuses same-name files), the shortcuts page, the plug-ins' READMEs and CHANGELOG.
  - **Excluded**:
    - Move, Rename and Delete from a view, drag and drop, and views following the application's changes through the journal ([FSPaneArch004](../Done/FSPaneArch004.md)'s design): [FSPaneArch006](../Done/FSPaneArch006.md).
    - Everything as a generator: the [Find Files 003](../Plan/FindFiles003.md) revision.
    - Generators from plug-ins (P7); views in favorites, sessions or across restarts.
    - The advanced Filter Bar and column filters ([Filter Files 003](../Plan/FilterFiles003.md)).
    - `fd` on a view's items: its filters on names, sizes and dates are shapers on columns, for Filter Files 003.
    - Embedding `fd` or ripgrep in `_items`; a typed text form of the chain.
    - Fuzzy Find (Ctrl+F) stays a jump-to dialog.
    - Changes to the old Find Files and Search Files forms and their results tables.
  - **Compatibility**:
    - The `fman` plug-in API is unchanged.
    - Shift+F7 and Alt+F7 open the Search Strip. The old Find Files and Search Files commands keep their names, forms and results tables, reachable from the Command Palette and bindable, without a default key.
    - QuickTable stays, for the old forms, Checksum Files and plug-ins.
    - The old forms keep their limits (10,000 rows, 16 MiB of text); a view holds up to 1,000,000 rows.
    - Paste and drop into a folder keep "only the last file survives" ([advanced.md](../docs/advanced.md#same-named-files-in-one-batch)); only Copy from a view refuses same-name files. The layout fix changes one thing for every Copy, Move, Paste and drop: files from several folders land directly in the destination, whatever their order.
- **Acceptance Criteria**:
  - **The use case, by keyboard**: Shift+F7 opens the strip and typing `*.cpp` streams the files into the pane; Enter keeps the view; typing filters it; Alt+F7 searches its shown items for `TODO`; Enter keeps the lines view; Backspace restores the filter, the sort and the cursor; Ctrl+R reruns both steps; F5 on lines copies each file once.
  - **Every option reachable**: each option of today's Find Files and Search Files forms is a toggle, a token or a field of the options sheet. The sheet and the line always show the same query, and a token that cannot be read is shown in red and ignored, never stopping a search.
  - **Data safety**:
    - Enter, View, Edit and Copy on a file that is gone report it through their existing checks and do not act on it: Edit never launches an editor that would recreate it, and Copy never substitutes another row. Several matching lines of one file are one target. No search rerun is needed.
    - Copy from a view with two same-named files refuses before writing anything and lists the names.
    - An empty shown list or selection never becomes the folder: Search refuses (F18).
    - Move, Rename, Delete, Paste, New folder and Pack refuse in a view with a message; nothing is changed.
  - **Speed**, on the performance suite's fixtures, with targets confirmed by step 1:
    - The first rows paint within 100 ms of the first output of `fd`.
    - The pane's longest heartbeat gap stays ≤ 17 ms while results stream.
    - Metadata for 200,000 results takes ≤ 300 ms.
    - `rg`'s overhead on 1,000 shown items (process starts and batches) is measured and recorded.
    - Typing in the strip never stalls the pane: each keystroke's restart keeps the heartbeat ≤ 17 ms, and a stale run's output is never painted.
    - Copy from a view prepares as fast as Copy of the same files from their folders (within 5 %), and the same-name check adds no file system call.
  - **Cancellation**: a keystroke in the strip, Stop, leaving the view, closing the pane or a rerun ends the running processes within 100 ms; a kept view's rows stay, marked incomplete.
  - **No view or strip open**: no thread, timer, process or journal subscriber is added.
  - The strip opens no window; the old forms keep opening their results tables.

## Design Review

### Initial Design - Claude Opus 5.5

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Architecture & Data Flow**:
  - **`fd` and `rg` stay processes**. [find_files/engine.py](../src/main/resources/base/Plugins/FindFiles/find_files/engine.py) and [search_files/engine.py](../src/main/resources/base/Plugins/SearchFiles/search_files/engine.py) start them with today's arguments, so every panel option keeps its meaning, and keep their checks (a path outside the root is rejected). Only the sink changes: records become columns of an item table instead of QuickTable rows.
    - `fd`: each NUL-separated record (`--print0`) is a path relative to the root. Row key and display name: the relative path. Target: the root joined with it.
    - `rg` on a folder: as today. Lines come from `--json` (path, line number, submatches); Files rows from `--files-with-matches --null`.
    - `rg` on items: the targets are passed as arguments, in batches of at most 24,000 UTF-16 units, as today's file-name filter already does (`search_batch`). Batches run one after another; two at a time if step 1 shows that process starts dominate. A folder among the items is searched with its contents, as `rg` does; the form says so.
    - Line rows: key `relative path|line` (`|` cannot occur in a Windows path); display name the relative path; Line (integer) and Text (today's snippet and highlights) as extra columns.
  - **Metadata**: `fd` and `rg` print paths only, and both plug-ins call `os.stat` for each row, serially in Python. Proposed: `_items.attributes(paths)`. It reads size, times and attributes with `GetFileAttributesExW` on the crate's threads, without the GIL, and returns columns; a missing file reads as unknown. A link keeps its own metadata unless "Follow symbolic links" is on (FSPaneArch007 F21). Step 1 measures it against `os.stat` serial and on a thread pool; the simpler one that meets the target wins.
  - **Tables and streaming**: the generator appends rows to column lists on its worker. The view publishes an immutable listing (`Listing.create`, native) once the first rows exist, then at most every 500 ms, and at the end. The pane takes each one as a refresh of the same location, so marks, the cursor and the Filter Bar stay (rows keep their keys). Rows beyond 1,000,000 are counted, not kept, and the view says "limited".
  - **Views as locations**: `view://<n>`, `n` a session counter.
    - A registry on the Qt thread holds, per view: its step (the generator and its options), its input record, its latest listing, its status (running, complete, stopped, limited, error) and its shapers' state when left.
    - The input record is a folder URL, or the input view with either the shapers' state (shown items) or the selected keys (selected items).
    - A `view://` file system serves `scan()` from the registry: a reload never reruns a tool.
  - **Capturing the input** (FSPaneArch007 F18): pressing Search takes the targets of the shown or selected rows from the listing the pane shows at that moment. The list is fixed for the run; rows arriving later cannot enlarge it. An empty list refuses ("No items to search"), never falls back to the folder. Items input needs `file://` targets; any other view refuses it explicitly.
  - **Rerun** (Ctrl+R): each input view first, recursively from the folder; then the recorded shapers applied natively to the new input (`_matching`, `_without_attributes`); then the step. A selected-items input reruns on its recorded keys that still exist.
  - **Navigation**:
    - The location bar shows breadcrumbs, `C:\src › fd *.cpp [test] › rg "TODO"`; a click opens that view.
    - Backspace and Alt+Up open the input view or folder and restore its shapers and cursor.
    - Leaving a running view stops it; its rows stay, marked stopped, and Ctrl+R restarts it.
    - A view stays in the registry while the pane's history reaches it, up to 4,000,000 rows over all views. Beyond that the oldest keep only their chain and rerun when reopened.
    - After a restart, a pane that showed a view opens the view's first folder.
  - **Forms**: the Find Files and Search Files panels stay the forms. Search Files gains "Search in" (Folder, Shown items: n, Selected items: n) and "Rows" (Lines, Files); both gain "Open in" (this pane or the other). The panel stays open for the next search, as today.
  - **Commands on rows**: in a view, the pane's `get_selected_files()` and `get_file_under_cursor()` return the rows' target `file://` URLs, each once. Every command then acts on real files, unchanged.
    - Commands that need the pane's own folder (New file, New folder, Paste, Pack here, Unpack here) refuse in a view, as in `process://`. A view is never a Copy or Move destination.
    - `place_cursor_at(url)` puts the cursor on the first row of that target.
    - Copy and Move from a view put every file directly in the destination; same-name files refuse before starting, with the list; a file under a selected folder is skipped. Paste and Drop from Explorer keep their documented rule.
    - `FileTreeOperation._src_dir` takes one base folder from the first file. Files from several folders get each its own folder as base, which fixes F19's layout bug for every caller.
    - Rename (F2) renames the target's file; the journal moves the row. QuickView, Enter, F3 and F4 act on the target; Enter on a folder row opens the folder, and the view stays in history.
  - **Updates**: an open view subscribes to the journal and applies its records with FSPaneArch004's pure function and rules. Removed rows leave, a verified move retargets and a changed target is read again. An ambiguous case (FSPaneArch004 Astra 7) or an overflow marks the view stale ("Ctrl+R to update") and never retargets. Changes by other programs need Ctrl+R.
  - **Threads**: a generator runs on a worker, one `LatestJobs` lane per view. The Qt thread receives immutable listings through queued signals. Stop, leaving, closing and a rerun kill the processes.
  - **The contract** (internal): a `Generator` declares its inputs (folder, items) and its columns, and implements `run(input, options, check, emit)`. `fd`, `rg` and Flat view implement it; P7 publishes it.
- **Alternatives Considered**:
  - **Embed the crates of `fd` and ripgrep** (`ignore`, `grep-searcher`, `grep-regex`) in `_items`: no processes or argument batches, and metadata during the walk. Rejected for this slice: the crate has no dependencies and builds offline today. It would add the first ones, a larger binary and a reimplementation of the options the panels expose. Reconsider if step 1 shows process starts or batches dominate.
  - **Walk natively with the scanner** (`_items.scan` per folder) for Flat view: file IDs and metadata come free and `fd` is not needed, but `.gitignore` and `fd`'s options are lost. A later option for Flat view only.
  - **Keep the results tables, with "Open in pane"**: two surfaces for one result. Rejected (operator, 2026-12-07).
  - **Query URLs** such as `fd://C:/src?pattern=...` (FSPaneArch007): self-describing and persistable, but an input that is another view's shown items does not fit a URL. A session registry now; a text form of the chain comes with persistence.
  - **Resolve `view://` URLs in each command** (`FileSystem.resolve`): every command that assumes `file://` would need a change. Presenting targets at the pane keeps them as they are.
  - **`os.stat` per row on a thread pool**: no native code; measured in step 1.
- **Runtime Effects**:
  - **Startup and no view open**: nothing added.
  - **A running view**: its `fd` or `rg` process, a reader thread, the metadata reads and a publish at most every 500 ms.
  - **Memory**: one table per kept view, at most 4,000,000 rows in all; step 1 measures the bytes per row.
  - **Cancellation**: Stop, leaving, closing and rerunning kill the processes; the rows so far stay.
- **Planned Tests**:
  - **Unit**:
    - The chain record and its rerun: shown items with a filter and hidden files, selected rows, a selected row that no longer exists.
    - Input capture (F18): an empty list and an empty selection refuse, rows arriving during a run are not searched, a non-`file://` view refuses.
    - Rows from `fd` and `rg` records: keys, display names, targets, lines, paths outside the root.
    - The journal rules: FSPaneArch004's table, a replaced destination and moves reported out of order.
    - Commands on rows: each target once, the flat layout, the same-name refusal, a file under a selected folder, `_src_dir` across folders.
    - Metadata parity with `os.stat`, links included.
  - **Qt** (`build._test_environment()`), with the bundled `fd` and `rg` on a temporary tree: Shift+F7 opens a view; the Filter Bar filters it; Alt+F7 searches its shown items; Backspace restores filter, sort and cursor; Ctrl+R reruns; Stop keeps the rows; "Open in" the other pane; the F5 refusal; Delete removes rows without a rerun.
  - **Performance suite**: `view.fd.large` (every file of `flat-large-v1`: first rows, complete, heartbeat gap, peak working set) and `view.rg.items` (`rg` on 1,000 shown items: batches and total time).
- **Proposed Steps**, each verifiable on its own:
  1. Measure: `fd` and `rg` output rates on the fixtures; metadata by `os.stat` (serial, on threads) and by a native prototype; `Listing.create` at 1,000,000 rows; `rg`'s batch overhead.
  2. The `view://` location, the registry, breadcrumbs and navigation, with a test generator.
  3. `fd` as a generator, and Flat view.
  4. `rg` as a generator: three inputs, two row kinds.
  5. Commands on rows: targets at the pane, Copy and Move layout and refusal, the `_src_dir` fix.
  6. Journal updates.
  7. Retire the results tables; documentation and CHANGELOG.
- **Questions for Reviewers**:
  1. Publishing a whole listing at most every 500 ms, or appending to the table incrementally.
  2. Keeping views up to 4,000,000 rows in all, older ones rerunning when reopened.
  3. Leaving a running view stops it (proposed), or it keeps running.
  4. Copy and Move from a view: flat (proposed), or keeping the relative folders.
  5. Native metadata or `os.stat` on threads: step 1 decides; is the 300 ms target right?

### Revised Design - Claude Opus 5.5

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **What Changed Since the Initial Design** (operator, 2026-12-07):
  - **The UI is the Search Strip**, drawn in [FSPaneArch005.html](FSPaneArch005.html). It replaces the Initial Design's Forms bullet: the panels gaining "Search in", "Rows" and "Open in".
  - **The old tools stay**: the Find Files and Search Files forms and their results tables are unchanged, as examples of the UI Elements. Their commands give Shift+F7 and Alt+F7 to the strip and keep no default key.
  - **The rest of the Initial Design stands**: the processes, rows, metadata, views as locations, input capture, rerun, navigation, commands on rows, updates, threads and the contract. The steps and questions below replace and extend its own.
  - **Its words for the forms map to the strip**:
    - Pressing Search becomes starting a run: a pause in typing, or Enter. The input is captured at the start of each run (F18), so a restart while typing captures it again.
    - Stop is Esc in the strip. A kept view that is still running stops when it is left, as before.
    - "Open in" the other pane is Ctrl+Enter.
- **The Search Strip**:
  - **Opening**: Shift+F7 (Names) or Alt+F7 (Contents) replaces the active pane's location bar with the strip; the other key switches the mode. Names searches a folder. Contents starts at the shown items in a view or with the Filter Bar active, else at the folder.
  - **Line one**: the breadcrumbs of the current location, the mode button, the query and ⋯ (the options sheet).
  - **Line two**: toggles, the scope and the live count. The Alt keys act while the strip has the focus.
    - Both modes: the pattern mode (literal, glob, regex; Alt+R cycles) and the case (smart, sensitive, insensitive; Alt+C cycles).
    - Names: subfolders (Alt+S), hidden files (Alt+H), `.gitignore` (Alt+G), follow links (Alt+L).
    - Contents: subfolders, and Rows (lines or files).
    - The scope pill (Alt+I): the folder, the shown items, the selected items or the other pane's folder; 1 to 4 pick.
  - **The query**: free text is the pattern. `key:value` tokens set options and are drawn as chips. A token that cannot be read is red, explained in the status bar and ignored.
    - Names, glob mode: the free text reads as the Filter Bar reads it, a substring with `*`, `?`, `[ ]`, `^` and `$`. It goes to `fd` as a regular expression built from the Filter Bar's parsed program and escaped for `fd`'s Rust syntax, not from its Python `re` text. `!` has no meaning here; `not:` excludes.
    - Names, literal and regex modes: as the old form's.
    - Contents: as the old Search Files form's content pattern (literal, glob or regex).
  - **Tokens**:

    | Token                                   | Names (`fd`)                           | Contents (`rg`)                 |
    | --------------------------------------- | -------------------------------------- | ------------------------------- |
    | `ext:cpp;h`                             | `--extension`, per entry               | `--iglob *.cpp`, per entry      |
    | `not:build`                             | `--exclude`                            | `--iglob !build`                |
    | `name:*test*`, `name:/test_\d+/`        | — (the free text is the name)          | A glob, or a regular expression |
    | `type:f` (the form's types)             | `--type`                               | —                               |
    | `size:>10k`, `size:1m..5m`              | `--size`                               | —                               |
    | `mod:<7d`, `mod:2026-12-01..2026-12-07` | `--changed-within`, `--changed-before` | —                               |
    | `depth:3`                               | `--max-depth`                          | `--max-depth`                   |
    | `case:sensitive` (smart, insensitive)   | The case flags                         | The case flags                  |
    | `path:on`                               | `--full-path`                          | —                               |
    | `hidden:on`, `ignore:off`, `links:on`   | The toggles                            | —                               |
    | `enc:windows-1252`                      | —                                      | `--encoding`                    |
    | `max:1000`                              | `--max-results`                        | The rows kept                   |

  - **The options sheet** (Ctrl+Space or ⋯): every option as a field beside its token, in three groups (Match, Filters, Walk and limits). A field writes its token, a typed token fills its field and a default writes nothing. Tab moves through the fields; Esc closes the sheet and keeps the query.
  - **Autocomplete**: after a space, the tokens that start with what was typed, each with its meaning and an example; Tab completes. ↑ in an empty strip walks the last 20 queries of the mode.
  - **Search as you type**: Names restarts `fd` 150 ms after the last key, Contents restarts `rg` after 400 ms, and Enter runs at once. A strip runs one process at a time and kills it before the next starts. The results stream into the pane as a pending view, not in history.
  - **Keeping a result**: ↓ or Enter keeps it as a step, shown in the breadcrumbs as its query (`fd *.cpp`, `rg "TODO"`); Ctrl+Enter keeps it in the other pane. Esc stops the search, then closes the strip and returns to where it was opened.
  - **Editing a step**: Ctrl+L, or a click on a step's breadcrumb, reopens the strip with that step's query. Keeping it reruns the step and drops the steps after it.
  - **Lines**: in Path order, the lines of one file are grouped: the path shows on the first row and `·` on the others. The match is highlighted in Text.
  - **QuickView**: with QuickView on, the other pane shows the row's file at its line, with the matches highlighted; F3 moves between them.
  - **Settings**: the strip keeps its toggles and its recent queries in its own settings file under `UserSettings`, independent of the old forms'.
- **Qt Realization**, checked with a PyQt5 prototype rendered offscreen on 2026-12-07 (session scratch, not application code). Its renders: [the strip and results](FSPaneArch005-QtStrip.png) and [the options sheet](FSPaneArch005-QtSheet.png).
  - The strip is a `QFrame` that takes the place of the pane's `LocationBar` (a read-only `QLineEdit`) in its layout while open.
  - The query is a one-line `QPlainTextEdit` (no wrap, no scroll bars, Enter intercepted). A `QSyntaxHighlighter` colors keys and values; its viewport's `paintEvent` draws the chips (rounded rectangles from `cursorRect`) before the text.
  - The toggles are checkable `QToolButton`s with the Lucide icons the Panel already uses, tinted as [facade.py](../src/main/python/fman/impl/ui/facade.py) tints them. The mode and the scope are `QToolButton`s with menus.
  - The options sheet is a child `QFrame` over the results with a drop shadow. It is built from the Panel's controls (`TextField`, `Choice`, `Select`, `DateField`, `IntegerField`, `Toggle`), so empty dates and validation behave as in the forms; a bare `QDateEdit` cannot be empty.
  - Autocomplete is a popup at the cursor, drawn as Quicksearch items (title and description).
  - Match highlights: the pane's delegate draws the matched spans that the rows carry, as Quicksearch does.
  - QuickView moves its text preview to the line (`QTextCursor`) and marks the matches (extra selections).
  - Styles go in `styles.qss`, in the theme's palette. No new dependency.
- **Alternatives Considered**, beyond the Initial Design's:
  - **Docked forms with the results in the pane** (the Initial Design): two surfaces for one search. The forms stay, as examples.
  - **A typed pipeline line** (`fd *.cpp | rg TODO`): powerful, but a language to learn. The tokens are its words if open decision 6 of the grand plan adds it.
  - **Tokens only, without toggles or a sheet**: options become invisible. The sheet keeps them discoverable.
  - **A `QLineEdit` formatted through input-method attributes**: no rounded chips, and fragile. A one-line `QPlainTextEdit` is the usual way.
- **Runtime Effects**, beyond the Initial Design's: search as you type runs at most one process per strip, killed before the next starts; a closed strip runs nothing.
- **Planned Tests**, beyond the Initial Design's:
  - **Unit**:
    - Tokens: parsing and printing round trip (the line and the sheet's values); an unreadable token ignored, with its reason.
    - The `fd` and `rg` arguments of every token and toggle.
    - Free text in glob mode read as the Filter Bar reads it.
  - **Qt**:
    - Opening and closing: Shift+F7 opens the strip in the active pane; Esc restores the location bar.
    - Typing restarts the search and kills the previous process.
    - Ctrl+Space opens the sheet, and a field change writes its token; Tab completes a token; the Alt keys toggle; the scope menu.
    - Ctrl+L edits a step, and keeping it drops the later steps.
    - QuickView follows a line row.
- **Proposed Steps** (replacing the Initial Design's):
  1. Measure (as before).
  2. The `view://` location, the registry, breadcrumbs and navigation, with a test generator.
  3. Names (`fd`) as a generator, and Flat view.
  4. Contents (`rg`) as a generator: three inputs, two row kinds.
  5. The Search Strip: the query editor and its tokens, the toggles, the scope, search as you type, keeping and editing steps.
  6. The options sheet and autocomplete.
  7. Commands on rows: targets at the pane, the Copy and Move layout and refusal, the `_src_dir` fix.
  8. Journal updates.
  9. Key bindings (Shift+F7 and Alt+F7 to the strip, the old commands without default keys), documentation and CHANGELOG.
- **Questions for Reviewers**, beyond the Initial Design's five:
  6. Search as you type after 150 ms (Names) and 400 ms (Contents), or Contents only on Enter for a folder scope.
  7. Free text in glob mode read as the Filter Bar reads it (a substring), rather than as `fd`'s whole-name glob.
  8. The token names, shared with the advanced Filter Bar of [Filter Files 003](../Plan/FilterFiles003.md) (`size:`, `mod:`, `ext:`, `type:`).
  9. The strip's settings in their own file, independent of the old forms'.

### Review - Gemini 4 Neon

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested before implementation. The Search Strip UX, session `view://` locations, keeping `fd.exe` and `rg.exe` as processes, leaving the old forms intact and fixing `_src_dir` with same-name refusal are a strong, modular first slice of P6. The concrete conflicts below with the shipped `_items` table, pane selection/rename, `rg.exe` flags and `Ctrl+R`/hidden-file lifecycles should be resolved in the Final Design before step 2.
- **Findings**: Independently audited the Revised Design against [python_table.rs](../src/main/rust/items/src/python_table.rs), [listing.py](../src/main/python/fman/listing.py), [model/listing.py](../src/main/python/fman/impl/model/listing.py), [view/\_\_init\_\_.py](../src/main/python/fman/impl/view/__init__.py), [widgets.py](../src/main/python/fman/impl/widgets.py), [drag_and_drop.py](../src/main/python/fman/impl/model/drag_and_drop.py), [listing_icons.py](../src/main/python/fman/impl/model/listing_icons.py), [status_bar.py](../src/main/python/fman/impl/status_bar.py), [session.py](../src/main/python/fman/impl/session.py), [quick_view_text.py](../src/main/python/fman/impl/quick_view_text.py), [core/commands/\_\_init\_\_.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py), [Core/Key Bindings.yaml](../src/main/resources/base/Plugins/Core/Key%20Bindings.yaml), [find_files/engine.py](../src/main/resources/base/Plugins/FindFiles/find_files/engine.py), [search_files/engine.py](../src/main/resources/base/Plugins/SearchFiles/search_files/engine.py) and bundled `fd.exe` / `rg.exe`.
  1. **High - Row keys, highlight spans and `reconcile` conflict with the shipped `_items` table contract**:
     - `stored_name` in [python_table.rs](../src/main/rust/items/src/python_table.rs) rejects `/` and `\` in `Listing.names` (`ValueError: Invalid directory entry name`, verified). Neither `fd`'s relative path (`tests/lexer_test.cpp`) nor `rg`'s `relative path|line` can be stored in `names`.
     - `Listing.extra` accepts only `int`, `float`, `bool` or `str` (tuple extras raise `ValueError: Invalid provider column`, verified), so `rg` highlight spans cannot be stored as tuples in `extra`.
     - Without non-zero 16-byte `identities`, known `created_ns` and a per-view `scope`, `reconcile` returns `{}` whenever `sizes`/`mtimes_ns` are `None` (verified) or change on a `changed` journal re-stat — dropping marks and the cursor across streaming publishes and journal updates.
  2. **High - Target-URL vs row-URL split breaks selection commands, inline rename, drag-and-drop, icons and status totals (`F22`)**:
     - Returning deduplicated `file://` target URLs from `get_selected_files()` / `get_file_under_cursor()` while `model.url(index)` and `find_rows()` use `view://<n>/<key>` breaks `InvertSelection` (`pane.deselect(pane.get_selected_files())`), `SelectSameExtension` (`dirname(cursor) != listing.location`) and `FilterBar.finish_selection` (`join(listing.location, name_at(...))`), and on `rg` line rows cannot distinguish individual marked lines sharing one file target.
     - Core binds Rename to **`Shift+F6`**, not `F2`. `FileListView.edit_name` edits column 0 (`EditRole`) using `basename(file_url)` offsets and `RenameListener.on_name_edited` refuses `/` and `\` in `new_name`, so inline editing on a relative path or grouped `·` cell fails immediately.
     - `DragAndDrop.mimeData` emits `self.url(index)` (needs deduplicated target URLs), `canDropMimeData` must reject drops onto `view://` background/file rows (and specify whether dropping onto a folder row targets its real folder), `ListingIcons` currently skips shell icons for non-`file://` locations and `StatusEntries` queries sizes via `join(location, name)` (failing on `view://` and multiplying file sizes across `rg` line rows).
  3. **High - `rg.exe` flag interactions: `--iglob` OR-vs-AND, hidden-file leak, folder+file duplicates and `search_batch` mismatch**:
     - Verified with bundled `rg.exe`: combining `ext:cpp` and `name:*test*` as `--iglob *.cpp --iglob *test*` is **OR, not AND** (matched both `other.cpp` and `test_b.py`), and any positive `--iglob` overrides ripgrep's default hidden-file exclusion (matched `.hidden.cpp`).
     - Verified with bundled `rg.exe`: passing both a folder (`src`) and a file inside it (`src\test_a.cpp`) to `rg` searches `test_a.cpp` twice, producing duplicate keys that `Listing.create` rejects.
     - [search_files/engine.py](../src/main/resources/base/Plugins/SearchFiles/search_files/engine.py)'s `search_batch` hardcodes `--ignore-case`, `--max-depth 0` and `eligible()` (which rejects directories, hidden files and symlinks), conflicting with `case:`, folder items and `fd hidden:on` → `rg` pipelines.
     - Specify whether per-file line limits (`max_file_lines`), file-size caps (`max_file_bytes`), binary skipping and snippet length caps still apply in views so a single minified file cannot exhaust the 1,000,000-row cap or memory.
  4. **High - Lifecycle collisions: `Ctrl+R` vs `pane.reload()`, hidden-file shaper (`Ctrl+.`), `GoUp`/`History`, `RememberSortSettings` and `SessionManager`**:
     - Both `Reload` (`Ctrl+R`) and `Application._on_state_changed` (Alt-Tab back to the app) call `pane.reload()`. Because `view://` serves `scan()` from the registry ("a reload never reruns a tool"), `Reload` (`Ctrl+R`) must dispatch a view rerun explicitly while `pane.reload()` stays a read-only registry refresh.
     - Default panes run `_hidden_file_filter` (`attributes & 2`). Running `fd hidden:on` in a default pane will have every hidden result silently filtered out unless hidden-file ownership in views is defined (`F21`).
     - `go_up` currently calls `dirname('view://1')` → `'view://'`; `RememberSortSettings` writes visited URLs into `Sort Settings.json` (which would leak dead `view://<n>` entries across restarts and collide when `n` resets to `1`); `SessionManager._read_pane_settings` and `PreservePanePaths` (`ReloadPlugins`) need explicit `view://` handling (saving the root folder on close).
  5. **Medium - Search Strip grammar edge cases, grouped `·` rows and QuickView `F3` / Markdown**:
     - `compile_filter('!tmp')` strips `!` and sets `negate=True`; Names glob mode needs an option that keeps `!` literal. Define the strip's default `type:` for Names (`f` vs `all`, compared with Flat view's files-only) and how `subfolders:off` (`Alt+S`) reconciles with `depth:N` (e.g., `subfolders:off` writes `depth:1`).
     - Compute `·` grouping dynamically at display/delegate time from consecutive visible rows in Path order — never store `·` in `labels`, or Filter Bar filtering and sorting break. Note that in a lines view the Filter Bar matches relative paths (`display_names`), not line text (until `FilterFiles003`).
     - In Core, `F3` in the file list runs `view_file` (external viewer); `F3` moves between matches only when QuickView has focus (`TextPreview.eventFilter`). Also specify line jumping when QuickView is in rendered Markdown mode or when the match lies past QuickView's 2 MiB `READ_LIMIT`, and avoid reloading the file when moving between matches of the same file.
     - Clarify what happens if the user invokes a pane action (e.g. clicks a row or presses `F5`) while the strip is showing a pending (unkept) view.
- **Recommendations**:
  - Use opaque slash-free row keys in `names`, matching 16-byte `identities` + constant `created_ns` + per-view `scope`, relative paths in `labels`, target URLs in `extra=('target', ...)` and highlight spans as a compact `str` extra or view-owned side sequence.
  - Keep pane row-selection commands (`InvertSelection`, `SelectByPattern`, `SelectSameExtension`, `Selected items` capture) operating on row keys/indices while `get_selected_files()`, `get_file_under_cursor()` and `mimeData` expose deduplicated target `file://` URLs. Handle Rename in a view via basename-only editing (prompt or `EditRole` returning basename). Define view rules for drag-and-drop targets, shell icons and target-deduplicated status totals.
  - For `rg`: prune files under selected folders before batching; apply `ext:` and `name:` with AND semantics (not two positive `--iglob`s); map `case:` to `--smart-case`/`--case-sensitive`/`--ignore-case`; do not reject explicit hidden/symlink items passed from `fd`; carry per-file line/size/snippet caps into views.
  - Separate `Reload` (`Ctrl+R`, reruns chain) from `pane.reload()` (registry refresh); skip `_hidden_file_filter` in query-owned views (`fd`/`rg`), while defining Flat view's hidden behavior explicitly; exclude `view://` from `Sort Settings.json`; teach `GoUp`, `History`, `SessionManager` and `PreservePanePaths` about `view://`.
  - **Answers to the nine questions**:
    1. **500 ms publish vs incremental append**: Keep whole immutable `Listing` publishes (much simpler), with progressive backoff by row count (publish quickly at ~100 rows / 100 ms, every 500 ms up to ~50k rows, then back off to 1–2 s or final-only above ~100k so rebuilding huge tables and resetting Qt doesn't starve the stream).
    2. **4,000,000-row global cap**: Good starting row limit, paired with a byte/memory cap informed by step 1 — especially for `rg` line views carrying up to 500-char snippets.
    3. **Leaving a running view stops it**: Yes; prevents hidden background `fd`/`rg` work and matches the repository's no-background-work rule.
    4. **Copy/Move flat vs relative folders**: Flat with upfront same-name refusal and ancestor-subsumes-descendant pruning (matches operator decision, deterministic and safe).
    5. **Native metadata vs `os.stat` pool (300 ms target)**: Let step 1 decide; 300 ms at 200k warm files is realistic for a native `GetFileAttributesExW` worker pool, unlikely for GIL-bound Python `os.stat`. Ensure cancellation and dead-symlink/UNC safety.
    6. **Search as you type (150 ms / 400 ms)**: Good for Names and for Contents on shown/selected items; for Contents on a folder scope, require a minimum query length (e.g. ≥ 2–3 chars) or wait for Enter so typing one character in a large folder does not immediately flood I/O.
    7. **Glob mode as Filter Bar substring**: Yes — matches the Filter Bar and is more ergonomic than whole-name globs, with `!` kept literal.
    8. **Shared token names with FilterFiles003**: Good set (`ext:`, `not:`, `name:`, `type:`, `size:`, `mod:`, `depth:`, `case:`, `path:`, `enc:`, `max:`). Pin exact unit base (SI `k=1000` vs binary `1024`) and range syntax identically across both plans.
    9. **Separate strip settings file**: Yes — keeps the old forms cleanly isolated as UI Elements examples.
- **Validation**:
  - Audited referenced host, Core, QuickView, FindFiles, SearchFiles and Rust source files.
  - Two read-only probes verifying: (1) bundled `rg.exe` `--iglob` OR behavior, hidden-file override and folder+child duplicate hits, plus `fd.exe` empty pattern behavior; (2) `Listing.create` rejecting `/` and `\` in `names`, rejecting tuple `extra` columns and `reconcile` returning `{}` without `identities` vs `{0: 0}` with `identities`.
  - `git --no-pager diff --check -- Plan\FSPaneArch005.md`.

### Review - GPT-6.2 Astra

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested before implementation. Keep the approved Search Strip, external `fd`/`rg`, native item tables and existing forms. The design works as a way to *show* search results. It does not yet establish when a result can safely become the input of another search or a file operation. Make those two boundaries explicit before building the UI around them. The measurements in step 1 can proceed independently.

#### Data Integrity and Search Semantics

1. **High - Tool output is not always an unambiguous Windows path.** On this NTFS volume, `row_\ud800.txt` (one lone surrogate) and `row_\ufffd.txt` (the actual replacement character) were distinct files containing `MARK_A` and `MARK_B`. The bundled `fd` returned the **same valid UTF-8 bytes** for both, with exit code zero; the [existing collector](../src/main/resources/base/Plugins/FindFiles/find_files/engine.py) accepted both as the second file. Searching only for `MARK_A` with bundled `rg --json` also reported the second spelling. Strict UTF-8 decoding, containment under the root, deduplication and a successful `stat` of the reported path all miss this error. Even rechecking the wrong file's ID at action time would confirm the wrong target. Do not construct actionable URLs from ambiguous output. The simple first-slice policy is to mark such a result unavailable/incomplete, including ambiguity in a parent component, unless it can be associated uniquely with a losslessly enumerated native entry. Keep ordinary Unicode fully supported. Gate: neither preview, chained search nor a file action ever opens the `MARK_B` file on behalf of the `MARK_A` hit.

2. **High - Separate row selection, target capture and mutation.** Returning deduplicated `file://` URLs from generic pane getters loses both the selected match rows and the evidence of what was listed. It also makes an unadapted plug-in look as if it were operating in an ordinary folder. Keep row addresses round-trippable for cursor, marks and plug-in selection. Give reviewed commands an internal target adapter: capture the exact displayed revision, the marked visible row keys (cursor only if there were *no* marks), distinct target entries and their observed identity/type. Deduplicate several matches at one path, **not** distinct hard-link names merely because they share an ID. If every captured target is subsequently rejected, do nothing; never fall back to the cursor. Give read-only/unadapted operations an explicit refusal at execution, not just `is_visible()`.

   [Core's trash task](../src/main/resources/base/Plugins/Core/core/fs/local/__init__.py) retains a pathname. In a disposable probe, after preparation the file was replaced with different bytes, the same size and mtime and a different ID. A no-op trash spy received the **replacement**. Carry the original evidence through confirmation to the latest practical non-following check before execution. Skip/refuse unverifiable replacements; state the remaining race for path-based OS operations rather than promising atomic identity checks. `GetFileAttributesExW` supplies display metadata, not a file ID. A generated row key, a journal sequence and a synthetic listing identity are not substitutes. This is the [grand plan's F02-F04](../Plan/FSPaneArch007.md#data-safety), not a change to ordinary folder semantics.

3. **High - Bind the strip to its origin, not to the result it is painting.** “Capture at the start of each run” is ambiguous after the first keystroke has replaced the pane with a pending view. In a three-file probe, `RED` matched `red.txt` and `both.txt`; editing to `BLUE` should find `blue.txt` and `both.txt`. Recapturing the preview searched only `both.txt`. Capture an origin handle and its committed listing/projection, shapers and selection when the scope is chosen. Every edit uses that input, never its own output. A deliberate scope change captures a new input; explicit Ctrl+R reevaluates the kept recipe. Store the other pane's resolved folder, not “whatever the other pane shows later.” For an unrepeatable plug-in filter, retain explicit keys or refuse replay; never silently rerun on a wider scope. Define folder-row expansion explicitly. A captured file that has since become a directory is not permission for recursive search.

4. **High - Use one authoritative matcher per option; do not assume two regex engines agree.** With case explicitly insensitive, the shipped item-table pattern `i` selected `1-I`, `2-ı` and `3-İ`; bundled `fd --regex --ignore-case` selected only `1-I`. Escaping the program for Rust does not give Filter Bar parity. If that parity is the promise, let `fd` enumerate candidates and apply the host matcher to the specified basename/path field, or push down only predicates proven not to drop any valid match. Count `max:` **after** the final predicate. Specify how smart/sensitive case and literal `!` work; the current [Filter Bar compiler](../src/main/python/fman/impl/filter_pattern.py) also silently truncates after 255 code points, so an overlong strip pattern needs an explicit rule. Keep explicit regex mode tool-native.

   File operands need their own eligibility check. With `rg --max-filesize 32`, a folder search skipped a 260-byte test file, but passing that same file explicitly **searched it**. Reuse the relevant [explicit-file checks](../src/main/resources/base/Plugins/SearchFiles/search_files/engine.py), not the legacy flags wholesale; preserve intended hidden-file scope without dropping size, type or link checks. Deduplicate before argument batching, account for the complete quoted command line and report overlong/unreadable operands as skipped. An empty batch must not start `rg`. For line results keep the current `end`-record binary check: matches for one file are provisional until then.

5. **High - Define who wins between streaming, journal replay and an explicit rerun.** The [journal](../src/main/python/fman/impl/journal.py) provides ordered *reports* and `(through, records)`, not a transaction with the disk or a function that updates generated rows. Example: the reader buffers a hit for A, a move A→B is reported, the view applies it, then the old batch publishes A again. A new snapshot number assigned on arrival does not make that batch newer evidence. Use one worker-side publisher per run: serialise batch acceptance and journal reconciliation; publish the table, target evidence, status and replay boundary together. A delayed pre-move hit must not resurrect A; an existing row for old B must not silently become the incoming A. Unverified continuity, out-of-order moves or lost history mean stale, not speculative retargeting. Deduplicate rechecks by target, not by match row. Test the interleaving with barriers and verify that a late callback after Stop/rerun cannot change the visible result.

#### Recommended Architecture and Delivery

- **Keep three things separate.** A *recipe* is immutable: generator, typed options, parent recipe and scope rule. A *run* owns its captured input, cancellation, child processes, result builder and journal boundary. A *pane binding* owns draft versus kept state, focus, shapers and history. The `view://` provider serves the latest immutable published snapshot to scan workers; it does not read a Qt-owned registry or start a search. The strip's text, chips and sheet edit one draft. Define quoting for literal `ext:cpp`, paths, spaces and regex backslashes. An invalid token may stay red and ignored during preview as approved, but show the effective scope before keeping a broader result. `Enter` flushes and keeps that exact edit once; it must never accept the last result from the previous edit. `Esc` discards the draft, late results included. Keep file mutations unavailable on provisional rows.
- **Make history branch rather than mutate.** Editing a breadcrumb creates a new recipe branch; it must not rewrite a chain retained by the other pane or a downstream search. `Ctrl+Enter` transfers/attaches the intended run, not a second invocation. Stop background work when its last live owner leaves, without one pane cancelling another. Keep the recipe after row eviction and show “expired; Ctrl+R to rerun” rather than launching a potentially expensive search on Back/Forward, consistent with [F09](../Plan/FSPaneArch007.md#fewer-edge-cases). Propagate stopped, limited, failed and stale input status downstream: a successful `rg` scan of 1,000 retained paths is not a complete search of a truncated million-path result. Do not silently substitute new rows with the same ordinal or line number on selected-input replay.
- **Bound work, not just rows.** Start with whole immutable snapshots, not a new incremental store. Publish one small first batch; thereafter use increasing row thresholds plus a time budget and at most one outstanding Qt delivery. Coalesce obsolete *publications*, not unconsumed source records. Slow-drip output must not rebuild nearly a million rows twice a second. In a synthetic 100,000-line case (ten hits per target, 128-character snippets), the released `Listing.create` took **36.5 ms** for the final table versus **374.6 ms** for twenty cumulative builds of 5,000 more rows each (medians of three; inputs prepared, no tool, metadata, Qt or reconciliation). This is not an end-to-end benchmark. Gate first **correct paint** from both key/launch and first output, total time, heartbeat and peak memory during replacement/Stop. Budget bytes across pending batches, snippets/spans, target tables, retained old snapshots and history, not just four million rows. Don't destabilize an inline edit or drag by resetting its model.
- **Do not widen Copy/Move compatibility by accident.** Capture a complete top-level source→destination map before any write, with the selected folder's mapped destination carried through recursive merges. Refuse collisions for generated-view batches; preserve the separately approved external Paste/Drop policy. Once reduced to a bare URL list the caller's policy is lost, so carry it explicitly for F5/F6 and specify internal clipboard/drag behavior. Recheck destination changes after prompts; distinguish overriding an existing destination from two sources mapping to it. Test reordered inputs, folder plus descendant, distinct hard-link names and a collision with a not-yet-created destination: a refusal must leave **all** sources and the destination untouched.
- **Keep match coordinates separate from labels.** [The current `rg` parser](../src/main/resources/base/Plugins/SearchFiles/search_files/engine.py) produces snippet-relative highlights; they cannot also be passed to `QTextCursor`. For a UTF-8 line containing one astral character, 130 ASCII characters and `TODO`, the same match began at **134** in `rg` bytes, **131** in line code points, **132** in Qt UTF-16 units and **99** in the displayed snippet. Retain the logical line and source span separately from the rendered snippet, converting only for the decoded preview. For a changed file, mismatched decoding or a line beyond the preview limit, omit the highlight and say why. Never present a different line as the hit. Grouped `·` stays paint-only.
- **Implement a read-only vertical slice first.** Drive **folder → Names → Contents on shown/selected targets → Back** through the actual strip, with a slow/cancelled producer and both panes. Prove exact scope, row mapping, cold first paint and no late publications before enabling target-aware actions. Add guarded actions and journal reconciliation behind the same boundary, then complete options/autocomplete and shortcuts. Keep tool adapters with their owning plug-ins, with reusable argument/record code and a separate streaming sink; don't make the host import their private UI or loosen the old forms' limits. No new public plug-in API or native metadata module is needed to prove the slice.

#### Decisions for the Final Design

- **Q1-Q3 (publication, retention, leaving):** adaptive immutable publications first; byte- as well as row-bounded retention; no invisible run after its last owner leaves. Measure incremental append only if the bounded version misses its gates.
- **Q4-Q5 (layout and metadata):** flat for top-level view inputs; preserve each chosen folder's subtree. Keep 300 ms for 200,000 metadata lookups as a **hypothesis** (1.5 microseconds per result in aggregate), not a portability promise. Measure warm local, slow/network and duplicate-target line workloads separately; compare pooled `os.stat`, native batches and reuse of existing authoritative input metadata for display. Do not make first paint wait for all metadata or block Qt joining an uninterruptible OS call. Stop means immediate stale-result rejection as well as termination of the owned child; time those separately.
- **Q6-Q9 (interaction):** live Names and bounded item-scope Contents are reasonable; recommend Enter for an unbounded or network folder Contents scan, or a separately approved live-search budget. Flat View should invoke the expensive empty-pattern walk explicitly. Keep substring glob semantics with parity as above; share token names and value meanings, not a premature public grammar. Keep strip settings separate from old forms; persist only approved toggles and recent queries, never target lists or transient view IDs. Before declaring [Flat View](../Plan/FlatView.md) superseded, explicitly settle its prior root-command, hidden-directory, ignore-file and session-restore promises.
- **Validation**: Four `python -B -` probes used the repository interpreter and `build._environment()` import paths: bundled `fd` 10.5.0 / `rg` 15.2.0 on temporary fixtures for scope, casing, limits and offsets; the two distinct Windows filenames; in-memory listing publication timings; and a prepared recycle task with a no-op trash spy plus the pattern-length check. Seven focused baseline tests passed. No generated-view implementation or end-to-end latency is claimed. Exact commands:

  ```powershell
  python -B -
  python -c "import build,subprocess,sys; s='fman_unittest.test_search_files.SearchEngineTest.'; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q',s+'test_binary_matches_are_discarded_at_end',s+'test_real_engine_glob_regex_unicode_and_limits',s+'test_explicit_file_guards_and_invalid_regex',s+'test_cancelled_run_does_not_resolve_engine','fman_unittest.test_find_files.FindFilesTest.test_lists_and_command_limit','fman_unittest.test_journal.JournalTest.test_touched_names_are_those_of_the_location_after_a_sequence','core.tests.test_fileoperations.PreparationSafetyTest.test_destination_creation_failure_stops_copy_and_move'],env=build._test_environment()))"
  git --no-pager diff --check -- Plan\FSPaneArch005.md
  ```

### Final Design - Claude Opus 5.5

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Consolidated Design**: the Revised Design (the Search Strip, its tokens, sheet and Qt realization), narrowed by the operator to presenting results and Copy, with the review findings below folded in. Where this section and the earlier designs differ, this section rules.
  - **Ownership**:
    - Host: `view://` locations ([views.py](../src/main/python/fman/impl/views.py)), the query grammar ([search_query.py](../src/main/python/fman/impl/search_query.py)) and the strip ([search_strip.py](../src/main/python/fman/impl/view/search_strip.py)).
    - Plug-ins: Find Files owns the Names generator (`fd`) and the `search_names` command; Search Files owns the Contents generator (`rg`) and `search_contents`. Each registers its generator with the host through a `PluginService` and reuses its engine's argument and record code. The old forms and their limits are unchanged.
    - The generator contract is internal: `kind` and `run(request, sink)`. P7 publishes it.
  - **A view** is `view://<n>`, `n` a session counter. The registry, guarded by one lock, holds per view:
    - its **step**: the generator, the query line, the strip state (pattern mode, case, toggles) and the scope;
    - its **input**, captured when the scope was chosen, never from the strip's own preview: a folder, or the shown or selected items' targets with what reruns them (the input location and the Filter Bar text, or the selected keys);
    - its **parent** (the input location), the parent's Filter Bar text and cursor (restored by Backspace), its **status** (running, complete, stopped, limited, error, expired), its counts and its latest **listing**.
  - **Rows** in the item table:
    - `names` is a slash-free key: the path relative to the view's root with `\` as `|`, and `:line` for a matching line. Windows names cannot hold `|` or `:`.
    - `labels` holds the relative path, which the Filter Bar matches. Provider columns: `target` (the absolute path), and `line`, `text` and `spans` for lines.
    - Identities come from the key's session hash with a constant creation time, so `reconcile` keeps the cursor and marks across publications and reruns.
    - Names and Files rows carry size, modification time, attributes and kind; line rows carry none of them, so status totals do not multiply a file's size.
  - **Pane addresses stay row URLs** (`view://n/key`), so cursor, marks and selection commands round-trip. `resolve()` maps a row to its target `file://` URL. Open, View, Edit and QuickView resolve already; Copy, Copy path, Copy name and Copy to clipboard map rows to distinct targets through `views.targets()`. A command that does not know views gets `view://` URLs, which file operations refuse (`read_only_message`) and `file://` checks reject.
  - **Refusals** (read-only slice): a Core listener answers Move, Delete, Rename, Cut, Paste, New file, New folder, Duplicate, Pack, Unpack and Symlink in a view with one message. A view starts no drag, accepts no drop and edits no name.
  - **Copy from a view**: the rows' targets, each once; a file under a chosen folder is skipped; two targets with the same name, ignoring case, refuse before anything is written, with the names listed. `FileTreeOperation` maps every source from several folders directly into the destination, whatever the order (F19); a single folder keeps today's layout. Paste and drop into a folder keep "only the last file survives".
  - **Runs**: a run owns a thread, its processes and its rows. Stop, a newer run of the same view and leaving the view kill the processes; a stopped run's late output is rejected under the registry lock (`run id`).
    - Metadata: `os.stat` on a shared pool of 4 threads, in chunks of 2,048 rows, overlapping the tool's output.
    - Publication: the first rows after 50 ms, then when the rows double or a second has passed, then at the end, so the builds of one run cost at most twice the final build. The pane reloads through the journal's location record and coalesces reloads; `reconcile` keeps cursor and marks.
    - Limits: 1,000,000 rows per view; `max:` counts rows after the final match. A view past its limit stops, marked limited.
  - **Retention**: kept views stay for the session up to 4,000,000 rows in all. Beyond that, the oldest view no pane shows keeps its step and loses its rows ("expired, Ctrl+R reruns"). Back and Forward never rerun.
  - **Leaving**: a running view no pane has shown for 500 ms stops, its rows kept and marked stopped. Ctrl+R restarts it. Ctrl+Enter's transfer to the other pane happens within that grace.
  - **Rerun (Ctrl+R)** in a view reruns its chain on one worker: the input view first, then the shown items through the recorded Filter Bar text, or the selected keys that still exist, then the step. Ctrl+R in a folder reloads as before. `pane.reload()` (switching back to the application) only redisplays a view.
  - **Names (`fd`)**:
    - Glob mode reads the free text as the Filter Bar does: a substring with `*`, `?`, `[ ]`, `^` and `$`, with `!` literal. Text over 255 characters is refused.
    - `fd` receives a regular expression built from the Filter Bar's program. When case-insensitive, each literal becomes the class of every code point `re` matches to it (`i` becomes `[iIıİ]`), and `?` and classes become `.`. The host then checks each returned name with the Filter Bar's matcher. When case-sensitive, the expression is exact.
    - Literal and regex modes are `fd`'s own. A name holding U+FFFD is skipped and counted ("names could not be read exactly"), never offered as a target.
    - An empty query never runs as you type; Enter on it runs Flat view, the whole folder. The `flat_view` command does the same without the strip. [Flat View](../Plan/FlatView.md) stays pending until the operator settles it.
  - **Contents (`rg`)**:
    - On a folder, `rg` walks it with `ext:` as `--iglob` entries, `not:` as negative ones and `depth:`. The host drops hidden files the whitelist lets through (a dot name or the hidden attribute; `rg` still prunes hidden folders) and applies `name:` (a glob, or `/regex/`) to each matched file's name.
    - On items, the targets go as paths relative to the view's root, in batches of at most 24,000 UTF-16 units, 4 batches at a time, each batch built only after the previous ones end. Before batching:
      - targets are deduplicated, and files under a chosen folder pruned;
      - `ext:` and `name:` apply in the host;
      - files over 50 MiB are skipped and counted;
      - an empty batch starts no process, and an empty input refuses ("No items to search").
    - Lines come from `--json` with today's caps (200 lines per file, snippets of 506 characters) and the binary check at each file's `end` record; Files rows from `--files-with-matches --null`.
    - Case: smart, sensitive or insensitive map to `rg`'s flags.
  - **The strip**, as the Revised Design and the mockup describe, with these rules:
    - Names runs 150 ms after the last key. Contents runs 400 ms after it on items, and only on Enter on a folder.
    - Toggles, pattern mode and case are strip state, saved in `SearchStrip.yaml` with the last 20 queries per mode. A token in the line overrides its toggle for that query. A sheet field writes its token.
    - A pending result is a view outside history. Enter or ↓ keeps it: it enters history, its breadcrumb is `fd <query>` or `rg <query>` and the strip closes. Ctrl+Enter keeps it in the other pane. Esc stops a run, then closes the strip and restores the origin's location, Filter Bar text and cursor.
    - A new query runs in the same view while its columns stay the same; the previous rows stay until the new run's first publication.
    - Ctrl+L in a view opens the strip on that step. Keeping the edit creates a new view, a new history branch; the old view is unchanged.
  - **Pane integration**:
    - The location bar shows the breadcrumbs and a status suffix (` · running`, ` · stopped, Ctrl+R reruns`, ...).
    - In `fd` and `rg` views, the pane's hidden-file filter is off and the strip's Hidden toggle decides.
    - Sort Settings stores no `view://` URL. A saved session stores a view's root folder. History skips pending views and repeated locations.
    - QuickView previews a row's target. On a line row, in plain text, it moves to the line and selects the first match, and fills its Find bar so F3 steps through the matches. Moving between lines of one file does not reload it. In rendered Markdown or past the preview limit it says so instead.
    - Lines of one file show the path on the first row and `·` on the next ones (paint only). The Text column highlights the spans.
- **Review Decisions**:
  - Accepted from Neon:
    - slash-free keys with identities (N1);
    - row URLs with target mapping for the reviewed commands (N2);
    - `rg` AND filters, hidden handling and deduplication (N3);
    - Ctrl+R versus `pane.reload()`, the hidden-file filter, Go Up, Sort Settings and the session (N4);
    - literal `!`, `·` drawn at paint time, F3 in QuickView (N5).
  - Accepted from Astra:
    - ambiguous names refused (A1);
    - the input bound to the origin (A3);
    - one authoritative matcher with a superset pushed to `fd` (A4);
    - late output rejected (A5);
    - adaptive whole publications;
    - branching history;
    - status propagation (a stopped or limited input marks its chain's breadcrumb);
    - match coordinates kept apart from snippets;
    - tool adapters in the plug-ins;
    - the Copy map built before any write.
  - Moved to [FSPaneArch006](../Done/FSPaneArch006.md) by the operator: Move, Delete, Rename, drag and drop, journal-driven view updates (Neon 2 and Astra 2 and 5 where they concern those commands) and the file-ID evidence, dropped for the single-user target.
  - Rejected: a native metadata module. `os.stat` on 4 threads reads 200,000 files in 349 ms, overlapping `fd`'s 352 ms walk, with Qt pauses of at most 5.6 ms. The 300 ms target is replaced by the end-to-end gate below.
  - Flat View: not declared superseded (Astra Q6-Q9); the empty-pattern walk runs only on explicit request.
- **Step 1 Measurements** (2026-12-07, warm cache, bundled `fd` 10.5.0 and `rg` 15.2.0, scripts in the session's scratch folder):

  | Measurement                                              | Result                                                    |
  | -------------------------------------------------------- | --------------------------------------------------------- |
  | `fd`, `flat-large-v1` (200,000 files)                    | first output 136 ms, complete 352 ms                      |
  | `fd`, `recursive-v1` (50,000 files, 16 folders)          | first output 21 ms, complete 47 ms                        |
  | Metadata for 200,000 files: `os.stat` serial             | 1,508 ms (7.5 µs per file)                                |
  | `os.stat` on 4 / 8 / 16 threads                          | 349 / 337 / 532 ms; Qt pause at most 5.6 / 11.6 / 13.6 ms |
  | `os.scandir` per folder / native scan per folder         | 997 / 931 ms (Python lookups dominate)                    |
  | `Listing.create`, 200,000 / 1,000,000 rows with a target | 66 / 330 ms                                               |
  | Identities: `blake2b` / session `hash`, 200,000 keys     | 134 / 20 ms                                               |
  | `rg` on 1,000 explicit files: absolute, serial           | 9 batches, 190 ms                                         |
  | `rg` on 1,000 / 10,000 files: relative, 4 at a time      | 5 / 48 batches, 47 / 287 ms                               |
  | `rg` walking `recursive-v1`                              | 330 ms                                                    |

- **Implementation Steps**:
  1. Measure (done above).
  2. `views.py`: registry, `ViewFileSystem`, runs, the sink, publication, metadata, retention and helpers; `Line` and `Text` columns; model flags; breadcrumbs. Unit and Qt tests with a test generator.
  3. `search_query.py`: tokens, validation, printing and the `fd` expression. Unit tests.
  4. The Names generator, its service and the `search_names` and `flat_view` commands. Tests with the bundled `fd`.
  5. The Contents generator, its service and `search_contents`. Tests with the bundled `rg`.
  6. The strip, the options sheet and autocomplete. Qt tests.
  7. Core: Copy and the `_src_dir` fix, the clipboard and path commands, refusals, Reload, Go Up, history, Sort Settings, the hidden-file filter, the session; QuickView; grouping and highlights. Tests.
  8. Key bindings, documentation, READMEs and CHANGELOG.
- **Validation Plan**:
  - Focused unit tests: `fman_unittest.test_views`, `fman_unittest.test_search_query`, `fman_unittest.test_find_files`, `fman_unittest.test_search_files`, `core.tests.test_fileoperations`, with `build._test_environment()`.
  - Qt tests: `fman_integrationtest.test_qt.GeneratedViewsIT` and `SearchStripIT`.
  - Gates on `flat-large-v1`: first rows within 100 ms of `fd`'s first output; the 200,000-row view complete within 1 s; the pane's longest heartbeat gap ≤ 17 ms while it streams; Stop ends the processes within 100 ms.
  - `python build.py doc`; `git --no-pager diff --check`.

## Implementation

### Implementer - Claude Opus 5.5

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Changes**:
  - Host, new:
    - [views.py](../src/main/python/fman/impl/views.py): the registry, `ViewFileSystem` (`view://`), runs, the sink, publication, retention, the `Line` and `Text` columns and the helpers the strip, Core and QuickView use.
    - [search_query.py](../src/main/python/fman/impl/search_query.py): the tokens, their validation and printing, and the `fd` expression with case widening.
    - [search_strip.py](../src/main/python/fman/impl/view/search_strip.py): the strip, its chips, completer, options sheet and recent queries.
    - [match_highlights.py](../src/main/python/fman/impl/view/match_highlights.py): the Text column's match marks.
    - Seven icons from Find Files (text, asterisk, regex, folder-tree, eye, git-branch, link), with the icons' license notes.
  - Host, changed:
    - `builtin.py` registers the file system and columns.
    - `model/listing.py`: no drag, drop or edit in a view, and the `·` grouping of lines.
    - `widgets.py`: breadcrumbs, the strip's place in the location bar, Filter Bar text access.
    - `view/__init__.py` and `multiple_delegates.py`: the highlights delegate.
    - `quick_view.py` and `quick_view_text.py`: a row's target, and a line row's jump and Find bar.
    - `session.py`: a view's root folder.
    - `styles.qss`.
  - Plug-ins:
    - Find Files: [search_names](../src/main/resources/base/Plugins/FindFiles/search_names/__init__.py) (the service and the `search_names` and `flat_view` commands) and its generator.
    - Search Files: [search_contents](../src/main/resources/base/Plugins/SearchFiles/search_contents/__init__.py) (the service and `search_contents`) and its generator.
    - Core commands: Go Up and Backspace leave a view, Copy and the path, name and clipboard commands map rows to targets, Reload reruns, Ctrl+L edits a step, one refusal for the commands that change files, no hidden-file filter in views, History and Sort Settings.
    - Core `fileoperations.py`: the F19 layout, every source directly into the destination and a file inside a chosen folder transferred once.
    - Key bindings: Shift+F7, Alt+F7 and Ctrl+L. The forms' YAML comments and both READMEs.
  - Speed, after measuring the gates:
    - The Names generator reads `fd`'s output a pipe read at a time and validates, converts and splits it with whole-block string operations. `Sink.add_paths` deduplicates and packs identities per batch.
    - A publication takes only the rows whose metadata was read (`Sink.ready()`); it no longer waits for the backlog. The first metadata chunk is 256 rows, and the run keeps publishing until every row's metadata is read (`Sink.settle()`).
    - `Sink.add_paths` hands the GIL over once per batch.
  - Tests:
    - `test_views` (12), `test_search_query` (10).
    - `test_find_files`: `NamesGeneratorTest` (4); `test_search_files`: `ContentsGeneratorTest` (4).
    - `test_qt`: `SearchStripIT` (11) and a QuickView line jump in `QuickViewTextIT`.
    - Core: two F19 tests in `test_fileoperations` and a repeated location in `HistoryTest`.
    - The two smoke scripts' binding checks.
  - Documentation: [search.md](../docs/search.md) (the Search Strip), shortcuts, workflows, tools, advanced, and CHANGELOG.
- **Deviations**:
  - The generators live in sibling packages (`search_names`, `search_contents`): `test_search_files` keeps `search_files/*.py` free of host imports, so the old forms stay examples of the public API.
  - The Qt tests of generated views are in `SearchStripIT`; there is no `GeneratedViewsIT`.
  - QuickView fills its Find bar, so F3 steps through the matches, only for a literal search. A regular expression moves to the line and selects the first match.
  - A step's scope stays fixed while Ctrl+L edits it. Focus leaving the strip keeps a pending result. A token error also shows in the window's status bar.
  - Publication: the Final Design waited for the metadata of every row so far. With 200,000 rows that delayed the first rows by up to 1.4 s, so a publication now takes the rows whose metadata is read (above).
  - Metadata stays `os.stat` on 4 threads. The operator approved a native batch read during implementation. It was built in `_items` and measured: `GetFileAttributesExW` read 150,000 files in 1,118 ms on 4 threads against 710 ms for Python 3.14's `os.stat`, which uses Windows 11's by-name query. It did not shorten the paint stalls either, so it was reverted. `_items.pyd` and `items.sha256` are unchanged.
  - Two speed gates are missed: complete within 1 s and the heartbeat gap ≤ 17 ms (below).
- **Validation Results**:
  - Unit tests: `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.test_views', 'fman_unittest.test_find_files', 'fman_unittest.test_search_files', 'fman_unittest.test_search_query'], env=build._test_environment()).returncode)"`: 75 tests, OK.
  - Qt tests: the same with `'-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt.SearchStripIT', 'fman_integrationtest.test_qt.QuickViewTextIT'`: 20 tests, OK.
  - Core: the same with `'-m', 'unittest', 'discover', '-s', 'src/main/resources/base/Plugins/Core', '-t', 'src/main/resources/base/Plugins/Core'`: 594 tests, OK (8 skipped).
  - Unit discovery after the speed changes: the same with `'-m', 'unittest', 'discover', '-s', 'src/unittest/python', '-t', 'src/unittest/python'`: 1,006 tests, OK (4 skipped).
  - Earlier, before the speed changes, which touch only `views.py` and the Names generator: the whole `fman_integrationtest.test_qt` module (341 OK, 2 skipped), unit discovery (1,004 OK) and the other integration modules (98 OK).
  - The native experiment: `python src\main\rust\items\build_items.py --test` (31 Rust tests OK) and `check_hashes.py`. After the revert, a rebuild of the committed sources gave the committed binary; `git status` shows nothing under `src/main/rust`.
  - `python build.py doc`: built. `git --no-pager diff --check`: clean. The tables this task added or changed are width-normalized.
  - Gates, on `flat-large-v1` (200,000 files in one folder; the strip's default gitignore hides 50,005 of them) with a scratch harness: a real window (`QT_QPA_PLATFORM=windows`), 1280×800, the bundled `fd`, a 1 ms Qt timer as the heartbeat, three runs per process. The third run of a process often fell into a throttled state (15.6 ms timer ticks, every step slower) and is left out. Ranges cover the other runs of three processes.

    | Gate                                 | Target   | 200,000 rows (gitignore off) | 150,000 rows (defaults) | Result |
    | ------------------------------------ | -------- | ---------------------------- | ----------------------- | ------ |
    | First rows after `fd`'s first output | ≤ 100 ms | 72 ms (`fd`: 137 ms)         | 21–23 ms                | Pass   |
    | Complete                             | ≤ 1 s    | 1.30 s (1.19–1.38 s)         | 1.04 s                  | Miss   |
    | Longest heartbeat gap, streaming     | ≤ 17 ms  | 50 ms (42–57 ms)             | 35 ms                   | Miss   |
    | Stop ends the processes              | ≤ 100 ms | 5–6 ms                       | 4–6 ms                  | Pass   |

  - What the gaps are: Qt paint events of the table's viewport, one or two per publication. Each publication resets the model. A full repaint of a finished view takes 8–14 ms. While `fd`, the reader and the `os.stat` workers run, the same paint takes 20–60 ms: each of its ~100 Python callbacks waits for the GIL.
    - Measured and rejected: a 1 ms or 0.5 ms switch interval (no change); `fd` at below-normal priority (no change); the native, GIL-free metadata read (no change).
    - Measured and kept: whole-block ingestion (first rows 120 → 60 ms after `fd`'s output with the defaults); publishing only read rows (200,000 rows: first rows from up to 1.6 s to 0.21 s); the GIL hand-over per batch (200,000 rows: worst gap ~90 → ~50 ms).
    - Measured, not adopted: `fd --threads=4` completed 150,000 rows in 0.87 s instead of 1.0 s; deep trees are unmeasured.
  - Completion: with 200,000 rows, publishing during the walk costs about 0.25 s over waiting (1.04 s). `os.stat` slows about tenfold while `fd` walks the same folder.
  - Follow-up candidates: native ingestion of tool output (records to keys, labels and identities without per-row Python); fewer Python callbacks per painted cell; `fd`'s thread count measured on deep trees.

### Implementer, Performance Follow-Up - Claude Opus 5.5

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Changes** (operator: "Can we improve the missed performance targets?"):
  - Metadata ([views.py](../src/main/python/fman/impl/views.py)): while the tool runs, one `os.stat` chunk at a time. After it, the rows of a folder holding at least 1,024 of them are read with one native scan of the folder (`_items.scan`, as Core's folder view reads it) and joined by name; the others with `os.stat` on 4 threads. Links are followed only with the Links toggle, as before.
  - Publication: every row publishes as soon as it arrives, and its size and date fill in once read. `Sink.ready()` and the small first chunk are gone.
  - No `target` column: a row's target is the view's root joined to its label. `Registry.start` refuses an input with another root.
  - Names: a row is a folder from `fd`'s trailing separator, before its metadata is read.
  - [search.md](../docs/search.md) says sizes and dates fill in a moment after the names.
  - Tests in `test_views`: rows publish before their metadata, and a dense folder's scan reads what `os.stat` reads, a folder row and a missing file included. The `_relatives` test now expects files and folders apart.
- **Deviations**: the Final Design's metadata (`os.stat` on 4 threads beside the tool) and publication (rows once their metadata is read) are replaced as above.
- **Corrections to the Implementer record above**:
  - The 0.5 ms switch interval: once these changes were in, it cut the longest stall to 17–20 ms. It is not used because of its process-wide side effects (a performance suite A/B; operator's decision), not for lack of effect.
  - "`os.stat` slows about tenfold while `fd` walks the same folder" was a profiler artifact. The kernel call barely slows (625 against 695 ms for 200,000 files on 4 threads); the reader and `os.stat` compete for the GIL.
- **Validation Results**:
  - Gates, with the method of the record above and of [Generated Views 001](../Done/GeneratedViews001.md):

    | Gate                                 | Target   | 200,000 rows (gitignore off) | 150,000 rows (defaults) | Result |
    | ------------------------------------ | -------- | ---------------------------- | ----------------------- | ------ |
    | First rows after `fd`'s first output | ≤ 100 ms | 29–32 ms                     | 24–27 ms                | Pass   |
    | Complete                             | ≤ 1 s    | 0.65–0.69 s                  | 0.71–0.72 s             | Pass   |
    | Longest heartbeat gap, streaming     | ≤ 17 ms  | 49–62 ms                     | 43–44 ms                | Miss   |
    | Stop ends the processes              | ≤ 100 ms | 4–5 ms                       | 4–5 ms                  | Pass   |

  - The stall gate moves to [Generated Views 001](../Done/GeneratedViews001.md): the issue, every measurement and approach tried, and a request to the reviewers for other approaches (operator: "Write the issue for the reviewers, ask them to come up with other approaches to have better performance.").
  - Unit tests: `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.test_views', 'fman_unittest.test_find_files', 'fman_unittest.test_search_files', 'fman_unittest.test_search_query'], env=build._test_environment()).returncode)"`: 76 tests, OK.
  - Qt tests: the same with `'-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt.SearchStripIT', 'fman_integrationtest.test_qt.QuickViewTextIT'`: 20 tests, OK.
  - Unit discovery: the same with `'-m', 'unittest', 'discover', '-s', 'src/unittest/python', '-t', 'src/unittest/python'`: 1,007 tests, OK (4 skipped).
  - `python build.py doc`: built. `git --no-pager diff --check`: clean. The new and changed tables are width-normalized.
  - Switch interval A/B: `python src\performancetest\run.py suite --results <folder> --note <note>`, once per setting, then `--compare <baseline> <current>`; the flagged workloads again with `--test`.

### Implementation Review - Gemini 4 Neon

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested. The Search Strip, `view://` architecture, `search_query.py`, `FileTreeOperation` F19 layout fix, QuickView line jump and Core command integration are clean and well tested (171 focused unit tests and 20 Qt tests pass). Five functional bugs reproduced below need fixing before finalizing; the streaming-stall analysis and alternative approaches are detailed in [Generated Views 001](../Done/GeneratedViews001.md#review---gemini-4-neon).
- **Findings**: Independently audited [views.py](../src/main/python/fman/impl/views.py), [search_query.py](../src/main/python/fman/impl/search_query.py), [search_strip.py](../src/main/python/fman/impl/view/search_strip.py), [match_highlights.py](../src/main/python/fman/impl/view/match_highlights.py), [search_names/generator.py](../src/main/resources/base/Plugins/FindFiles/search_names/generator.py), [search_contents/generator.py](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py), [fileoperations.py](../src/main/resources/base/Plugins/Core/core/fileoperations.py), [core/commands/\_\_init\_\_.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py), [model/listing.py](../src/main/python/fman/impl/model/listing.py), [widgets.py](../src/main/python/fman/impl/widgets.py), [multiple_delegates.py](../src/main/python/fman/impl/view/multiple_delegates.py) and QuickView integration.
  1. **High - Switching scope between panes after typing crashes with `ValueError`**:
     In [search_strip.py](../src/main/python/fman/impl/view/search_strip.py) (`SearchStrip.run`), reusing `self.pending` checks only `self.pending_rows == rows`, not whether `input_.root` matches the pending view's root. Since the performance follow-up removed the `target` column and made `Registry.start` raise `ValueError('A view keeps its root: ...')` when `input_.root` changes, opening the strip in Pane 0 (`C:\a`), typing a query and pressing `Alt+I` to switch to "The other pane's folder" (`C:\b`) raises an unhandled `ValueError` (reproduced).
  2. **High - Token-only Names queries never run as you type**:
     In [search_strip.py](../src/main/python/fman/impl/view/search_strip.py) (`SearchStrip.run`), `if not query.text and (self.kind == CONTENTS or not explicit):` treats token-only Names queries (`ext:cpp`, `size:>10m`, `mod:<7d`, `type:d`, where `query.text == ''` and `query.options` is non-empty, reproduced) as empty: typing them never triggers search-as-you-type and even discards an existing pending view (`_show_home()`). For Names, only `not query.text and not query.options` should wait for explicit Enter.
  3. **High - Explicit hidden items from `fd hidden:on` are dropped by `rg` when `ext:` is set**:
     In [search_contents/generator.py](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py), `Search._read` calls `self._visible(relative)` for both folder walks and explicit item batches. When `ext:` is set, `_visible` drops every file starting with `.` or carrying `FILE_ATTRIBUTE_HIDDEN`. Reproduced: searching explicit items `('.hidden.cpp', 'visible.cpp')` with `ext:cpp` silently dropped `.hidden.cpp`, breaking `fd hidden:on` → `rg ext:cpp`. Also, `Search.items` prunes files inside chosen folders but not nested folders inside chosen folders (`sub` and `sub\nested`), and `files` mode (`--files-with-matches`) does not validate paths against escaping `root` as `make_hit` does for lines.
  4. **Medium - `_view_targets` falsely refuses valid Copy selections with folder + descendant + same-named sibling**:
     In [core/commands/\_\_init\_\_.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py), `_view_targets` checks basename collisions before `_without_descendants`. Reproduced: selecting `sub`, `sub\a.txt` and `other\a.txt` refuses the Copy ("These files have the same name"), even though `FileTreeOperation` drops `sub\a.txt` so only `sub` and `other\a.txt` land in the destination. Also add `unpack_archive_to` to `_VIEW_REFUSED`.
  5. **Medium - Streaming stalls and global delegate paint regression**:
     - Adding `CompositeItemDelegate.paint` in [multiple_delegates.py](../src/main/python/fman/impl/view/multiple_delegates.py) adds 117 extra C++ → Python GIL transitions per viewport repaint on **every** pane (even ordinary folders without match highlights; total measured: **1,521** callbacks per repaint).
     - `Sink.add_paths` uses `sleep(0)`, which does not yield the GIL on Windows CPython 3.14 (measured: **87.2 ms** uninterrupted GIL starvation over 200k paths, matching `LatestJobs`'s earlier finding). Full root-cause analysis and five ranked approaches (native ingestion, Qt GIL-coalesced paint / callback reduction, publication cadence, Python cooperative yielding and process isolation) are recorded in [Generated Views 001](../Done/GeneratedViews001.md#review---gemini-4-neon).
  6. **Low - Non-clickable breadcrumbs**:
     `DirectoryPaneWidget._location_bar` remains a plain `QLineEdit` showing `describe(url)`, and `LocationBarListener.on_location_bar_clicked` ignores `view://` URLs. Either note this as an explicit deviation (Ctrl+L and Backspace cover editing/navigation) or wire click handling.
- **Required Changes**:
  - Fix finding 1 (`SearchStrip.run` creates a new pending view when `input_.root` differs from the pending view's root), with a regression test switching scope between `folder` and `other`.
  - Fix finding 2 (`SearchStrip.run` guards empty Names queries with `not query.text and not query.options`), with a regression test for `ext:cpp`.
  - Fix finding 3 (apply `_visible`'s hidden-file filter only to folder-walk batches, not explicit item batches; prune nested folders in `Search.items`; guard `files`-mode relative paths against escaping `root`), with regression tests.
  - Fix finding 4 (run `_without_descendants` before the same-name check in `_view_targets`; add `unpack_archive_to` to `_VIEW_REFUSED`), with a regression test.
  - Fix the global `CompositeItemDelegate.paint` overhead (avoid overriding `paint` on non-line views or install `MatchHighlights` only for column 2 of line views) and address the streaming stall gate per [Generated Views 001](../Done/GeneratedViews001.md).
- **Validation Results**:
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', '-q', 'fman_unittest.test_views', 'fman_unittest.test_search_query', 'fman_unittest.test_find_files', 'fman_unittest.test_search_files', 'core.tests.test_fileoperations'], env=build._test_environment()).returncode)"`: **171 tests OK (2 skipped)**.
  - `python -c "import build, subprocess, sys; q = 'fman_integrationtest.test_qt.'; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', q + 'SearchStripIT', q + 'QuickViewTextIT'], env=build._test_environment()).returncode)"`: **20 tests OK**.
  - Five read-only Python probes reproducing findings 1–4, counting exact per-repaint callbacks (1,521) and measuring GIL wait gaps (`sleep(0)` 87.2 ms vs `sleep(0.001)` 7.7 ms; event-loop paint 205.0 ms vs `UpdateRequest` GIL-held repaint 2.5 ms under 100% Python CPU load).

### Implementation Review - GPT-6.2 Astra

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested on speed. The current 200k-file Names search already finishes inside one second; making `fd` finish earlier is not the same as making the pane responsive. A [real-window A/B with a smaller alternative](../Done/GeneratedViews001.md#review---gpt-62-astra) reduced the worst heartbeat from **44.6 to 16.6 ms** on 200,000 rows and from **56.4 to 15.4 ms** on the default-settings result. It used the existing native binary. The recursive control still reached 18.1 ms; do not close that gate yet. The earlier functional findings are separate from these measurements.
- **Additional speed findings**:
  1. **High - Starting Contents on shown items does substantial work on Qt.** [SearchStrip._input](../src/main/python/fman/impl/view/search_strip.py) calls [items_of](../src/main/python/fman/impl/views.py) synchronously. In a view the display names are already relative to its root, yet every row joins a path to the root and computes its relative path again. On a synthetic view with unique nested targets, the existing capture took **161.9 ms for 50,000 rows and 660.1 ms for 200,000**, before `rg` started. Reading the same relative labels, kind and size produced identical tuples in **13.0 and 48.3 ms** respectively (even the smaller cost is too high on Qt). Capture the immutable listing, visible order/selected keys and root on Qt; expand on a cancellable worker, reusing relative labels when the roots match. Keep distinct-target deduplication for line views. Gate opening an item-scope search and superseding it, not just child execution.
  2. **High - Argument construction can cost more than `rg`.** [Search._batches](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py) re-quotes and encodes the growing command at every path. It prepares all batches before launching the first child and does not check cancellation inside this loop. With 1,000 actual captured fixture paths (three batches, no matches), the median time to the first spawn was **337.0 ms**, search complete **364.9 ms**. Counting the quoted prefix once, then adding `1 + UTF16_units(list2cmdline([path]))` per operand produced **identical argument lists**: **3.9 ms** to first spawn and **31.3 ms** complete. With 10,000 synthetic paths containing spaces and astral text the packing alone fell from **4,585.9 to 15.1 ms**, with identical batch boundaries. Use that exact incremental count, check cancellation during packing and submit completed batches with bounded outstanding work. Retain the 24,000-unit ceiling and oversized-path reporting.
  3. **Medium - Copy's target deduplication is quadratic.** [targets](../src/main/python/fman/impl/views.py) searches an ever-growing Python list for each URL. At 2,000 / 8,000 / 16,000 distinct view rows it took **19 / 216 / 804 ms**. The same target resolver with insertion-ordered hash deduplication took **8 / 30 / 67 ms**, returning exactly the same URLs without a filesystem call. Use a set plus the ordered result, or an ordered dictionary. Capture a consistent listing for each view; retain the existing failure handling, descendant pruning and case-insensitive collision refusal. This measures **target preparation**, not the filesystem transfer or proof of the plan's 5% end-to-end Copy gate.
- **Recommended order**: fix the two avoidable preparation loops and move large scope expansion off Qt. For streaming, first trial the capped first publication, paced dense metadata gather and optional bounded first-paint handoff described in the linked review; keep the larger Rust ingestion design in reserve. These recommendations don't change which files are searched or add any per-file identity checks.
- **Validation**: Real-window streaming commands and parity checks are in [Generated Views 001](../Done/GeneratedViews001.md#review---gpt-62-astra). Two `python -B -` probes timed the actual target/input helpers and compared complete `rg` argument lists plus results. The 1,000-path comparison alternated stock and incremental implementations (three runs each) on the same captured `flat-large-v1` paths. The 16,000-row Copy values are medians of three; the 200,000-row capture was one paired measurement. Focused tests: 171 run, OK (2 skipped); the new performance suite workload was not run. Exact checks:

  ```powershell
  python -B -
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_search_query','fman_unittest.test_find_files','fman_unittest.test_search_files','core.tests.test_fileoperations'],env=build._test_environment()))"
  git --no-pager diff --check -- Plan\FSPaneArch005.md
  ```

### Implementer, Review Fixes - Claude Opus 5.5

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Changes** (operator: "Move one with fixing all as you suggested."), one item per review finding:
  - **Neon 1, another root**: the strip reuses its pending view only when the view's root is the new input's root; another scope's root makes a new pending view.
  - **Neon 2, tokens alone**: Names runs on tokens alone (`ext:cpp`) as you type. With neither text nor tokens, only Enter runs it (every file).
  - **Neon 3, `rg` on items**:
    - chosen items skip the generator's hidden filter (the host already filtered them);
    - folders inside chosen folders are pruned, as files were;
    - `_relative` refuses an empty path, a leading `\`, a drive or `..`, in Files and Lines rows alike.
  - **Neon 4, Copy targets**: descendants are pruned before the same-name check (`without_descendants`, now public in [fileoperations.py](../src/main/resources/base/Plugins/Core/core/fileoperations.py)). `unpack_archive_to` refuses views.
  - **Neon 5, paint on every pane**: `CompositeItemDelegate.paint` is gone.
    - [match_highlights.py](../src/main/python/fman/impl/view/match_highlights.py) is a column delegate sharing the composite's adapters (`MultipleDelegates.column_delegate`).
    - The view sets it on the Text column of line views at each model reset, and clears it elsewhere.
    - Ordinary panes make no extra Python call per cell.
  - **Neon 6, breadcrumbs**: a deviation, below.
  - **Astra 1, items on Qt**: the strip captures the listing, its rows, the root and the selection on Qt (`views.Capture`, no per-row work).
    - [items_of](../src/main/python/fman/impl/views.py) expands them on the run's thread, with cancellation checks and pacing. It computes the folder's relative path once and reuses a view's labels.
    - The strip refuses to search the items of a view still running: they are a prefix of its rows. [search.md](../docs/search.md) says so.
  - **Astra 2, `rg` batches**: the command line is counted exactly and incrementally, `base + Σ(1 + units(path))` in UTF-16 units, as Astra proposed.
    - Cancellation is checked per path.
    - Batches stream from a generator, at most `PARALLEL` running; the first spawns before the rest are packed.
    - The 24,000-unit ceiling and the report of oversized paths stay.
  - **Astra 3, Copy targets**: a set beside the ordered list, and one listing per view.
  - **Streaming stalls**: Astra's `caponly` and Neon's 2b, measured by a new suite workload. See [Generated Views 001](../Done/GeneratedViews001.md#implementer---claude-opus-55).
  - **Tests**:
    - Unit, the strip's fixes: `test_another_root_makes_a_new_pending_view_and_tokens_alone_run` (Qt);
    - Unit, `rg` on items: `test_hidden_items_chosen_explicitly_stay_with_extensions`, `test_folders_inside_chosen_folders_and_paths_outside_the_root`;
    - Unit, `rg` batches: `ContentsBatchesTest`, the incremental count against the whole command line for 3,000 random paths and an oversized one;
    - Unit, Copy targets: `ViewTargetsTest` in Core and the extended `targets` assertions in `test_views`;
    - Unit, publication: `test_the_first_publication_is_capped_and_flat_rows_need_no_labels`;
    - Qt, paint: `test_lines_of_one_file_show_its_path_once` checks the column delegate is set on line views and cleared on a folder.
- **Deviations**:
  - Breadcrumbs stay text, not links: Ctrl+L edits the location and Backspace returns a step. Neon's finding 6 allows either; links can follow if wanted.
  - Searching the items of a running view is refused, not queued. It is the simplest correct answer: a capture of a prefix would look like a search of every row.
  - Untested: the refusal of a running view's items, which a Qt test can't hold deterministically in the running state.
- **Validation Results**:
  - Unit discovery: `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/unittest/python', '-t', 'src/unittest/python'], env=build._test_environment()).returncode)"`: 1,011 tests, OK (4 skipped).
  - Core: the same with `'discover', '-s', 'src/main/resources/base/Plugins/Core', '-p', 'test*.py'`: 595 tests, OK (8 skipped).
  - Qt: the same with `'-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt'`: the whole module, as the delegate change touches every pane: 343 tests, OK (2 skipped).
  - Performance suite and its harness tests: in [Generated Views 001](../Done/GeneratedViews001.md#implementer---claude-opus-55).
  - `python build.py doc`: built. `git --no-pager diff --check`: clean.

### Implementation Review 2 - Gemini 4 Neon

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested. All prior findings from Gemini (Neon 1–6) and Astra (Astra 1–3) are cleanly resolved, and the streaming stall work in [Generated Views 001](../Done/GeneratedViews001.md) meets every speed gate (10.8–13.9 ms max heartbeat, 0.67–0.70 s completion on 200k files, 0 extra `paint` calls on ordinary panes). Two new race/state bugs introduced by the review fixes (one reproduced as a real failure in `SearchStripIT`) and one minor early-stop issue need fixing before finalizing.
- **Findings**: Independently re-audited [views.py](../src/main/python/fman/impl/views.py), [search_strip.py](../src/main/python/fman/impl/view/search_strip.py), [match_highlights.py](../src/main/python/fman/impl/view/match_highlights.py), [view/\_\_init\_\_.py](../src/main/python/fman/impl/view/__init__.py), [multiple_delegates.py](../src/main/python/fman/impl/view/multiple_delegates.py), [search_contents/generator.py](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py), [fileoperations.py](../src/main/resources/base/Plugins/Core/core/fileoperations.py) and [core/commands/\_\_init\_\_.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py), and re-ran focused unit, Qt, harness and doc checks plus four probes.
  - **Verified fixed**: Neon 1 (new pending view on root change), Neon 2 (token-only Names queries run), Neon 3 (`explicit` skips hidden filter, `_outermost` prunes nested folders, `_relative` rejects escaping paths), Neon 4 (`without_descendants` before collision check, `unpack_archive_to` refused), Neon 5 (`MatchHighlights` column delegate confirmed 0 calls on ordinary/Names panes and 39 calls on column 2 of Lines views, cleared on navigation), Neon 6 (documented deviation), Astra 1 (`Capture` defers `items_of` to the worker), Astra 2 (exact incremental UTF-16 batching), Astra 3 (O(N) set-based `targets`).
  - **New findings**:
    1. **High - `SearchStrip.run` and `_show_home` delete the active pending view while the pane is still navigating off it (real Qt test failure)**:
       In [search_strip.py](../src/main/python/fman/impl/view/search_strip.py), `SearchStrip.run` calls `self.pane.set_path(views.SCHEME + str(self.pending))` (which navigates asynchronously on a worker) and immediately calls `views.REGISTRY.remove(previous)`; `_show_home` similarly calls `views.REGISTRY.remove(number)` before `self._go_home()`. Because the pane still shows `view://<previous>` until navigation completes on Qt, any read of the current pane (`all_rows_loaded`, `describe`, `target`, `QuickView` or `SearchStripIT.settled_view`) hits `FileNotFoundError: view://1`. Reproduced as an actual failure in `SearchStripIT.test_another_root_makes_a_new_pending_view_and_tokens_alone_run` (`FileNotFoundError: view://1`, followed by `PermissionError: [WinError 32]` on temp-dir teardown while `fd` was still exiting).
    2. **High - Stale partial `Home` capture when the Search Strip opens on a `RUNNING` view that later completes**:
       In [search_strip.py](../src/main/python/fman/impl/view/search_strip.py), `Home(widget)` snapshots `home.listing` and `home.visible` when the strip opens (e.g., 512 rows of a running 200,000-row view). `_input()` checks `REGISTRY.get(...).status == views.RUNNING` only at run time, not whether `home` was captured while running. Reproduced: if the user opens `Alt+F7` while a view is running, sees the refusal, waits for the view to finish (now 100+ rows) and presses Enter/edits without reopening the strip, the `status == RUNNING` check now passes and `_input()` builds `Capture(home.listing, home.visible, ...)` from the stale 512-row prefix captured before completion.
    3. **Medium - `Search.items` keeps packing and queuing batches after `self.full` is hit**:
       In [search_contents/generator.py](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py), when a `max:` limit triggers `Full` in an early batch, `self.full = True` stops that single child, but the `for arguments, explicit in batches:` loop keeps iterating all remaining paths and submitting no-op futures to `pool`. Reproduced with `max=1` across 60 1-file batches: 30 batches were packed and submitted even though row 1 already hit the limit.
- **Required Changes**:
  - **Fix 1**: Stop discarded pending views immediately (`views.REGISTRY.stop(previous)`), and remove them from `REGISTRY` only once no pane watches them (e.g., mark discarded/unkept and pop in `Registry.unwatch` when `watched == 0`, or pop immediately only if `watched == 0`). Also wait for any killed `Run` in `SearchStripIT` teardown so temp folders never race with `fd` exiting.
  - **Fix 2**: Record on `Home` whether the view was still running when captured (or compare `home.listing is view.listing` when `views.is_view(home.location)`). While `self.pending is None`, if the view has since finished and the pane displays the completed listing, refresh `self.home = Home(self.widget)` before creating `Capture` (otherwise keep refusing). Add a unit/Qt regression test.
  - **Fix 3**: Break out of the `for arguments, explicit in batches:` loop in `Search.items` once `self.full` is `True` (and check `self.full` in `_batches`).
- **Validation Results**:
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', '-q', 'fman_unittest.test_views', 'fman_unittest.test_search_query', 'fman_unittest.test_find_files', 'fman_unittest.test_search_files', 'core.tests.test_fileoperations', 'core.tests.commands.test___init__'], env=build._test_environment()).returncode)"`: **348 tests OK (2 skipped)**.
  - `python -c "import build, subprocess, sys; q = 'fman_integrationtest.test_qt.'; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', q + 'SearchStripIT', q + 'QuickViewTextIT'], env=build._test_environment()).returncode)"`: **21 tests, 1 failed (`test_another_root_makes_a_new_pending_view_and_tokens_alone_run`: `FileNotFoundError: view://1` + teardown `WinError 32`)**; passed alone in 0.601 s (confirming timing race in finding 1).
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-q', '-s', 'src/performancetest/python', '-p', 'test_*.py'], env=build._test_environment()).returncode)"`: **137 tests OK (1 skipped)**.
  - `python build.py doc`: Documentation built cleanly in 0.45 s.
  - Read-only probe confirming: 0 `MatchHighlights.paint` calls on ordinary/Names panes vs 39 on Lines column 2; `Sink` flat-to-nested `labels` transition; stale partial `Home` capture (finding 2); and `Search.items` packing 30 batches after `max=1` (finding 3).

### Implementation Review 2 - GPT-6.2 Astra

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested for search correctness and lifecycle, **not** for the measured Names streaming speed. The revision fixes the repeated command-line packing, quadratic Copy-target lookup and intermediate table builds identified in my first review. It moves expansion of captured items to a worker, but capturing the selection itself can still freeze Qt. Keep the approved path-based file-action policy; none of the fixes below needs a file-ID check per result.
- **Independent performance check**: Ran the new `view.fd.*` workload against the working implementation, three fresh processes per fixture, run `cecc6da2-415c-4e2f-bd47-4f2c74efd5fd`. I checked the measured maxima rather than treating the runner's `passed` flag as a timing assertion.

  | Fixture                 | First output to paint | Complete with metadata | Longest heartbeat | Stop, slowest |
  | ----------------------- | --------------------: | ---------------------: | ----------------: | ------------: |
  | 200,000 files, flat     |          22.7–28.5 ms |         651.9–685.5 ms |           11.8 ms |        7.0 ms |
  | 50,000 files, recursive |          44.4–93.9 ms |         265.1–273.7 ms |           12.8 ms |        5.0 ms |

  The tree's worst first publication has only about 6 ms of margin. These tests cover an empty Names pattern, not a fully marked pane, broad Contents search or both panes generating simultaneously.

#### Findings and Required Changes

1. **High - Zero shown items can still turn into a whole-folder search.** In [the strip's scope selection](../src/main/python/fman/impl/view/search_strip.py), both the default and the availability of `shown` depend on `len(home.visible)`. In the real Qt fixture I filtered the origin to zero rows, opened Contents and pressed Enter on `TODO`. It defaulted to `folder` and returned `a.cpp`, `c.txt` and `sub\d.cpp`. Preserve the distinction between *no item scope* and *an empty item scope*. A filtered origin or generated view should default to `shown` even at zero; refuse without launching `rg` until the user explicitly selects a different scope.
2. **High - Enter can keep the previous query after the new one was refused.** [SearchStrip.keep](../src/main/python/fman/impl/view/search_strip.py) calls `run(explicit=True)` and then trusts the old `self.pending`. With an upstream generator held by an event, I previewed folder-scope `TODO`, changed to shown-scope `nothing` and pressed Enter while the origin was still running. The requested scope was refused, but the strip closed and **kept folder-scope `TODO`**. Have `run` distinguish refusal from successful launch/reuse and return the exact pending view for the accepted draft revision. A refusal must leave the strip open and must not keep or transfer any view. This is separate from the preceding review's stale-prefix and premature-removal races; those paths are still present and a green Qt suite is not evidence that they are fixed.
3. **High - A normal parser rejection can hang the search process.** [Search._read](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py) kills the child for a full result but otherwise waits in `finally`, even if stdout stopped being consumed because parsing failed. A 2 MiB, one-line text file containing `TODO` produced the expected 1 MiB transport-limit exception. Half a second after rejection the view was still `running`, `rg` was alive and the worker stack was in `Child.finish → process.wait`. Stopping that owned child released the wait and surfaced the original error. Kill before waiting on **any exceptional exit from the read loop**, preserving the original error; audit the equivalent `fd` path. Add a real oversized-record regression that terminates without user Stop. Keep the size limit.
4. **Medium - Explicit file inputs can be widened or silently lost.** [Search.items](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py) passes a captured file as a bare operand. In a real `rg` run a captured `chosen.txt` that had become a directory yielded `chosen.txt\not-selected.txt`; a valid root-level file named `-` yielded no hit because `rg` read stdin instead. Both runs reported `complete`. For the **file-only** batches use `--max-depth 0` and unambiguous relative operands (e.g. `.\-`), counted after quoting. Both controls worked with the bundled binary, without adding a filesystem call per file. Leave intentionally captured folders on the separate walk path.
5. **Medium - The Qt capture still does per-mark work.** [Home](../src/main/python/fman/impl/view/search_strip.py) eagerly calls `selectedRows(0)`, sorts all row numbers and maps them to entries, even for Names on a folder. On the real pane with 200,000 synthetic rows, `Home(widget)` took **1,724–1,877 ms** with Ctrl+A versus at most **0.1 ms** with no marks. The full selection was one range; capturing its bounds took **0.024–0.059 ms**. Capture immutable visible-order state and plain selection ranges on Qt, then expand only for selected-item scope on the worker. Preserve pane ordering and partial/disjoint selection semantics. The current streaming workload opens the strip without a large selection.
6. **Medium - Evicting a view does not necessarily release its table.** A child [Capture](../src/main/python/fman/impl/views.py) retains the parent `Listing`, entry vector and expanded tuple. [Registry eviction](../src/main/python/fman/impl/views.py) counts only `view.listing`. With the budget set to one row, a three-row parent became `expired` with a null listing slot, yet a weak reference to its listing remained live and all three expanded inputs remained cached by a completed one-row child. Separate the transient run/draft capture from the retained recipe: keep the source and shapers or compact selected keys needed for rerun, then release or explicitly budget the captured table and expanded tuples. This is an ownership fix, not a reason to rewrite the registry in Rust.

#### Long-Term Rust Recommendation

**Yes to a small Rust data-processing kernel; no to moving the entire generated-view pipeline or delaying this slice for a port.** The current Python orchestration already meets the measured responsiveness gates. The best first native candidate is the **exact-name join and gathering of metadata columns** in [Sink._join](../src/main/python/fman/impl/views.py), between the native directory table and the result rows. Today it materializes five Python columns, builds a name dictionary and gathers the values in Python before the final table build. In three separately instrumented 200k-file Names runs, the native scan took **36.0–36.3 ms**; the rest of the dense join took **118.4–128.3 ms wall time**, including deliberate yields. The final snapshot took another **55.5–57.1 ms**, part of which is already native. These are candidate costs, not promised savings.

Prototype one host-private **batch** operation on the existing [native table](../src/main/rust/items/src/segment.rs): take validated relative names or table/entry indices, look up exact names and return packed metadata plus missing indicators in **input order**. Release the GIL for the join, check cancellation between bounded units and leave missing entries on the existing fallback. Do not trade one Python tuple per row for another at the return boundary. Preserve Unicode spelling, size `0` versus unknown, link handling and stale-run rejection. Only consider native NUL-record ingestion or immutable segment sharing next if profiles still put significant cost there. Keep Qt and selection, scope policy, history, process ownership and `rg` argument batching in Python; Rust will not fix their state transitions or unblock an undrained pipe.

**Decision gate:** A/B the single kernel on the same fixtures, then on one million rows, broad nonempty Names, `rg` Files and two concurrent panes. Compare CPU, peak memory, actual key-to-paint and worst heartbeat alongside completion, first paint and Stop. Verify output and missing/link parity with the Python path. Adopt it for measurable end-to-end benefit or memory headroom without responsiveness regressions. If it only improves a microbenchmark, retain the simpler Python path.

- **Validation**: 348 focused unit tests ran successfully (2 skipped); all 21 strip/QuickView Qt tests passed on this run. The strict documentation build passed. The extra stdin probes used disposable fixtures, controlled run barriers and the current native module; the first scope probe expected two fixture hits, then the corrected probe verified the three actual hits listed above. No product code was changed. Commands:

  ```powershell
  python src\performancetest\run.py suite --test 'view.fd.*' --repeat 3 --results target\performance\runs --note 'FSPaneArch005 Astra revision review'
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_search_query','fman_unittest.test_find_files','fman_unittest.test_search_files','core.tests.test_fileoperations','core.tests.commands.test___init__'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'SearchStripIT',q+'QuickViewTextIT'],env=build._test_environment()))"
  python -B -
  python build.py doc
  git --no-pager diff --check -- Plan\FSPaneArch005.md
  ```

### Implementer, Review Fixes 2 - Claude Opus 5.5

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Changes** (operator: "Fix accoridng to your recommendations."), one item per finding of the second reviews:
  - **Astra 3, a hang after a refused record**: when reading a tool's output fails, both generators kill the tool before waiting for it, and the original error stays. The Find Files and Search Files engines already did this.
  - **Astra 2, Enter after a refusal**: `SearchStrip.run` returns False when it refuses the line. `keep` then keeps nothing and leaves the strip open, with the reason in its status.
  - **Neon 1, a discarded view removed while shown**: `Registry.remove` stops the view at once but forgets it only when no pane watches it; `unwatch` forgets it then. A pane leaves a view and installs its next model in one Qt slot, so no paint sees a forgotten view. `SearchStripIT` waits for stopped runs before deleting its folder.
  - **Neon 2, a home captured while running**: `Home.complete` says whether the rows are all a result will have.
    - If not, the strip re-reads the pane once the result has finished and the pane shows it all.
    - With a preview showing, it refuses: "This search finished after the strip opened: reopen the strip to search its items."
    - While the result runs, it refuses as before.
  - **Astra 1, zero shown items**: a search result or a filtered folder starts Contents on its shown items and offers that scope even when none show. With none, the strip refuses with "No items to search" and runs nothing.
  - **Astra 5, marks read on Qt**: `Home` reads the marks as row ranges and slices the shown rows; a partial-row selection falls back to `selectedRows`. Measured on 200,000 rows with Ctrl+A: 0.3–0.4 ms, against 1,716 ms with `selectedRows`, with identical entries.
  - **Astra 4, file arguments**: batches of chosen files run `rg` with `--max-depth 0`, so a file since replaced by a folder is not walked. A file named `-` goes as `.\-`, since alone rg reads it as its input; rows still show `-`.
  - **Neon 3, batches after `max:`**: no batch is built once the view is full.
  - **Astra 6, captures in memory**:
    - closing the strip releases the expanded items (`Capture.release`): Ctrl+R recaptures, and Edit expands them again on the run's thread;
    - eviction counts each listing once, a listing a capture holds included. Evicting a view frees its rows only when nothing else holds them.
  - **Found by the suite workload**: Stop kills `fd`, whose output can end mid-record. The reader's error then marked the view **error** instead of **stopped**, about one run in twenty. An exception after Stop is now a stop, in `Run.generate` and `Run._execute`. Details in [Generated Views 001](../Done/GeneratedViews001.md#final-implementation).
  - **First rows**: the publisher checks every 10 ms until it first publishes (Astra's 93.9 ms on the tree).
  - **Documentation**: [search.md](../docs/search.md) says a result or a filtered folder starts on its shown items, even when none show.
  - **Tests**:
    - `NamesGeneratorTest.test_a_refused_output_block_ends_the_search_without_stop`: real `fd` output larger than the pipe;
    - `ContentsGeneratorTest.test_an_oversized_line_ends_the_search_without_stop` (a 2 MiB line) and `test_explicit_files_are_not_walked_and_a_file_named_dash_is_read`;
    - `ContentsBatchesTest.test_no_batch_is_packed_once_the_view_is_full`;
    - `test_views`: `test_a_discarded_view_stays_readable_until_its_pane_leaves_it`, `test_a_listing_a_step_captured_counts_once_in_the_retained_rows` and `test_an_error_after_stop_is_a_stop`;
    - `SearchStripIT`: `test_zero_shown_items_stay_the_scope_and_a_refused_line_keeps_nothing`, `test_items_of_a_running_result_are_searched_once_it_has_finished` (a generator held mid-run) and `test_selected_items_are_read_in_the_pane_order`. `test_contents_searches_the_shown_items_of_a_view` also checks the release.
    - The four generator tests were run with their fix neutralized and failed: two timed out, one walked the folder and missed `-`, and one built 60 batches.
- **Deviations**:
  - Astra 6 is fixed by releasing and counting, not by Astra's split into a transient capture and a retained recipe: Edit still needs the captured rows.
  - The earlier deviation, that the refusal of a running view's items was untested, is resolved: `test_items_of_a_running_result_are_searched_once_it_has_finished` holds a generator mid-run.
- **Validation Results**:
  - Unit discovery: `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/unittest/python', '-t', 'src/unittest/python'], env=build._test_environment()).returncode)"`: 1,018 tests, OK (4 skipped).
  - Core: the same with `'discover', '-s', 'src/main/resources/base/Plugins/Core', '-p', 'test*.py'`: 595 tests, OK (8 skipped).
  - Qt: the same with `'-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt'`: 346 tests, OK (2 skipped). `SearchStripIT` alone, five times in a row: 15 tests, OK each time.
  - Performance suite and harness tests: in [Generated Views 001](../Done/GeneratedViews001.md#final-implementation).
  - `python build.py doc`: built. `git --no-pager diff --check`: clean.

## Final Implementation

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Final Summary** (operator: "Move what's needed to `Done`."): closed after the second review fixes, without a third review, on the operator's decision.
  - Delivered: the Search Strip (Names with `fd`, Contents with `rg`), generated views as pane locations with breadcrumbs, history, Ctrl+R and Ctrl+L, Flat view, and Enter, View, Edit, QuickView and Copy on a result's files. Commands that change files refuse in a view.
  - Both implementation reviews (Neon and Astra, two rounds each) are answered in the Implementer records above. The streaming stalls were solved in [Generated Views 001](../Done/GeneratedViews001.md), which added the `view.fd.large` and `view.fd.tree` suite workloads.
  - Acceptance Criteria:
    - Met, by the Qt tests: the keyboard use case; every option a toggle, token or sheet field; refusals (same names on Copy, empty or zero shown items, commands that change files); cancellation and kept rows after Stop.
    - Met, by the suite: first rows 11–46 ms after `fd`'s first output, the longest stall 10.7–12.4 ms, 200,000 rows complete in 650–677 ms, Stop in 3.7–6.5 ms.
    - Met, by review measurements: dense metadata for 200,000 rows in about 160 ms (Astra's instrumentation: a 36 ms scan and a 118–128 ms join), and `rg`'s overhead on 1,000 items (4 ms to the first process, 31 ms complete).
    - Not measured: the heartbeat while each keystroke restarts a search, and Copy preparation from a view against the same files from their folders (Astra measured target preparation only).
  - Next: [FSPaneArch006](../Done/FSPaneArch006.md) (Move, Rename and Delete in a view), [Flat View](../Plan/FlatView.md) (pending until the operator settles it) and the native join in [TODO.md](../TODO.md).
- **Validation Results**: as in Implementer, Review Fixes 2 above: unit discovery 1,018 OK (4 skipped), Core 595 OK (8 skipped), the Qt module 346 OK (2 skipped), the harness tests 137 OK (1 skipped), the `view.fd.*` suite run passed, `python build.py doc` built. The move to `Done` changed only plan links and source comments; checked again:
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.test_views', 'fman_unittest.test_find_files', 'fman_unittest.test_search_files', 'fman_unittest.test_search_query', 'core.tests.commands.test___init__'], env=build._test_environment()).returncode)"`: 260 tests, OK.
  - The same with `'-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt.SearchStripIT', 'fman_integrationtest.test_qt.QuickViewTextIT'`: 24 tests, OK.
  - `python build.py doc`: built. `git --no-pager diff --check`: clean. Every relative link in the moved and linking plans resolves.
