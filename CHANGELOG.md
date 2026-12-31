# Changelog

Notable implemented changes to the application are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.30.1] - 2026-12-31

### Added

- **Entry badges and link targets**: the Name column shows a monochrome trailing indicator for symbolic links (`↗`),
  directory junctions (`⇄`), broken links (`✕`), cloud-only placeholders (`☁`, never hydrated) and local sparse
  files (`⬚`) without adding a column or altering file names. Resting the cursor on a symbolic link or directory
  junction displays its kind and target path in the status bar. Set `distinct_entry_badges: false` in
  `AppSettings.yaml` to share one link arrow for symbolic links and junctions.
  See [Entry Badges and Link Targets](docs/basics.md#entry-badges-and-link-targets).
- **Show pane history** (`Ctrl+Alt+P`, alias **Recent locations**): lists the active pane's visited locations in
  reverse chronological order inside QuickSearch with the previous location preselected, keeping entries across
  Back/Forward branches and persisting them per pane in `Session.json` on exit with zero navigation I/O.
  See [Pane History](docs/basics.md#pane-history).

## [0.30.0] - 2026-12-11

This version extends the _QuickView_ capabilities and adds support for playing video files.

### Added

- QuickView previews videos (`.mp4`, `.mov`, `.mkv`, `.webm`, `.avi`, `.wmv`, `.ts` and more) with the codecs
  Windows provides: Play/Pause, seek, Mute and 90° rotation (`Space`, `M`, `R`, `L`). A video opens paused and
  muted, phone videos show upright and the info line shows the frame size and frame rate. The application's
  file operations on the shown video or its folders release it first.
  See [QuickView for Videos](docs/tools.md#quickview-for-videos).
- Text editor/viewer setup includes a [FastPad](https://github.com/coccor/Fastpad) preset: `--new-window` for
  editing and `--new-window --read-only` for viewing (FastPad 0.5.0 or later).
- Text editor/viewer setup includes an [Editpad](https://github.com/imluyg/editpad) preset:
  `--new-instance --single-file` for editing and `--new-instance --single-file --read-only` for viewing
  (Editpad 0.1.5 or later).

## [0.29.1] - 2026-12-08

### Added

- Text editor/viewer setup includes a [Slate](https://github.com/jamesccupps/Slate) preset: no additional arguments
  for editing and `--read-only` for viewing (Slate 0.13.0 or later).

### Documentation

- [Names Ending with a Dot or a Space](docs/file-system-operations.md#names-ending-with-a-dot-or-a-space): Windows
  trims them from paths, so a command on `paired.txt.` acts on `paired.txt`; how to rename or remove them.

## [0.29.0] - 2026-12-08

This release finalizes the implementation of _virtual folder_ concept.  
It smoothens some rough edges and brings the _virtual folder_ into parity with a regular folder.

### Added

- **Addresses** of search results: the searches of a result as text, such as `C:\src > fd *.cpp > [test] rg TODO`.
  Go To (Ctrl+P), **Go to clipboard path** and Favorites open an address by running its searches again; a click on
  the location bar of a result opens Go To with its address. After a restart, a pane that showed a result runs its
  address; it opened the folder the search started from.
- Folder rows of a search result show their sizes when directory sizes are on (Ctrl+Shift+D), and Ctrl+F4 sorts by
  them. **Show directory size** (Ctrl+Shift+Enter) totals the chosen rows.
- Rows of a search result act as their files, with their own icons: **Open with**, **Properties**, **Calculate file
  hash**, **Find blocking processes**, **Go to link target**, **Open in Explorer** and **Go to root of current
  drive** work on them. Enter on an archive row browses it.

### Changed

- **Flat view** also lists the files that ignore files exclude, and hidden entries when the pane shows them (Ctrl+.).
- The ignore toggle (Alt+G) and `ignore:off` of Find files (fd) also list what `.ignore` and `.fdignore` files
  exclude; they listed only what `.gitignore` files exclude.
- Find files (fd) and Find files (Everything) search 50 ms after the last key; it was 150 ms. A result shows its first
  512 rows as soon as they are in.
- Back (Alt+Left) to a result whose rows were freed for memory runs its searches again; it showed **Expired: Ctrl+R
  reruns**.

### Fixed

- Backspace, Enter, Alt+Left and Alt+Right pressed while a folder still loads act in order, from the folder the pane
  goes to: two quick Backspaces go up two levels. They started from the folder still shown.
- A folder opened while Back (Alt+Left) still loaded is recorded in the history; it was left out.
- Find by Name (Ctrl+F, Ctrl+Shift+F) in a search result lists its rows' files by their paths, hidden ones too, and
  Ctrl+Shift+F adds the files inside its folder rows. Ctrl+Shift+F listed internal keys (`src|a.cpp`), and Ctrl+F
  dropped hidden rows by the pane's Ctrl+. setting.
- Find by Name puts the cursor on a file that the Filter Bar text hides: it clears the text. The cursor stayed.
- Running a chain again (Ctrl+R): a step whose earlier step fails or is stopped ends with **Its input failed** or
  **Its input stopped**; it searched what the earlier step had found. A limited or incomplete earlier step adds
  **Its input was limited** or **Its input was incomplete** to every later step, and an earlier step that finds
  nothing gives an empty result, not an error. Stopping a step leaves an earlier step that another pane shows
  running. When another pane reruns the earlier step meanwhile, the step says **Its input stopped**; it took the
  earlier step's old rows and said it was complete.
- **Select same extension** in a search result of lines selects every line of files with that extension; it
  compared `.cpp:1` with `.cpp:2` and selected one line.

### Performance

A result shows its first rows as soon as a screen of them is in. The suite's `view.everything` and `view.fd.large`,
three fresh processes each, against their last records (0.27.0 and 0.25.0); the rest of both workloads is unchanged
within noise:

| Measure                                                            | Before     | Now        |
| ------------------------------------------------------------------ | ---------- | ---------- |
| Everything's first reply to the first rows on screen               | 60–66 ms   | 27–33 ms   |
| Enter to the first rows on screen, Find files (Everything)         | 71–75 ms   | 38–42 ms   |
| fd's first output to the first rows on screen, 200,000 files       | 23–29 ms   | 12–21 ms   |

- Directory sizes keep the totals of the folders still shown when a pane changes folder, and walk only folders
  without one, each once, the entered folder's first: a folder inside another listed folder is counted by the walk
  of the outer one. They recalculated both panes and reloaded them on every folder change.
- A result run again (Ctrl+R) keeps how to read its input, not the list of its input's files.

### Documentation

- [Addresses](docs/search.md#addresses): the syntax, with examples, and where an address opens. The
  [search results](docs/search.md#search-results) guide covers the row commands and folder sizes.
- [Search Pipelines by Text](docs/advanced.md#search-pipelines-by-text): building a pipeline by typing its address,
  with two examples and every option of its steps.

## [0.28.0] - 2026-12-08

This release bring the _virtual folder_ experience to _Find files (Everything)_.  
Apply operations to the list of files (Copy, Move, Rename, Delete, Search files, etc.) while enjoying the instant search of [Everything](https://www.voidtools.com).
The next step is: the rest of the virtual folders (more sources and steps), then a new plug-in API built on them.

### Added

- **Find files (Everything)** is a third mode of the Search Strip (Ctrl+E): files and folders of the Everything
  database stream into the pane as a search result, up to 10,000 rows asked for in pages of 1,000. The rows may come
  from any drive, below **My Computer**, with **Name** and **Folder** as two columns. Open, copy, move, rename and
  delete the files, or search inside them with Search files (rg), as in any search result.
- The scope of Find files (Everything) is **My Computer**, the folders of the Everything database, or a pane's folder
  inside it. A folder outside the database shows as **(not indexed)**, with actions to add it or to find in it with
  Find files (fd). A file moved out of the folders that were searched leaves the result, and a later step on its
  rows. A name Windows cannot address, ending with a dot or a space, is left out and counted as skipped.
- An options sheet for Find files (Everything) (Ctrl+Space): Everything's functions as fields in groups, each with
  what it writes and its forms. **Type** writes an `ext:` list. Four buttons set Match case, Whole words, Match path
  and Regex for the whole line (Alt+C, Alt+W, Alt+P, Alt+R); Tab completes a function, F1 lists them and Enter
  searches the line as typed.
- `"columns": ["created", "attributes"]` in `Everything.json` adds **Created** and **Attributes** columns to the
  results of Find files (Everything).

### Changed

- Ctrl+E opens the Search Strip instead of the Everything dialog. The dialog stays in Command Center as
  **Find files (Everything) (UI Demo)**, without a default key: bind `search_file_by_everything_demo` to keep one.
  `max_results`, `sort`, `show_metadata` and `query_timeout_ms` of `Everything.json` shape the dialog only.

### Fixed

- Search files (rg) on the items of a finished search result is no longer refused as **still running** when the
  result showed all its rows before its search ended.
- An Alt key of the Search Strip pressed in a text field of the options sheet switches its option: it no longer types
  its letter into the field.
- A file name that is not valid Unicode (an unpaired surrogate) no longer fails an Everything query.
- A folder is no longer taken as covered by a folder of the Everything database whose name differs from its own only
  as `Maße` differs from `Masse`.
- Search files (rg) in Lines that finds nothing no longer fails when sorted by **Line** or **Text**.
- Search files (rg) on two chosen folders whose names differ only as `K` differs from the Kelvin sign searches both;
  it searched one.
- Completion in the Search Strip works after a character beyond U+FFFF, such as an emoji; it failed.

### Performance

The performance suite's new `view.everything`: Find files (Everything) with the plug-in's generator on a stand-in for
Everything, which answers 10,000 rows in pages of 1,000, 2 ms a page; three fresh processes. It measures the
application from a reply to the paint, not Everything: on the bundled Everything, the live smoke fills a result of
2,500 rows, three pages, in 14–19 ms.

| Measure                                              | Target   | Measured    |
| ---------------------------------------------------- | -------- | ----------- |
| Everything's first reply to the first rows on screen | ≤ 100 ms | 60–66 ms    |
| Enter to all 10,000 rows on screen                   | —        | 86–90 ms    |
| Longest UI pause while the pages arrive              | ≤ 17 ms  | 9.7–12.4 ms |
| Esc to a stopped search, while a page is awaited     | ≤ 100 ms | 48–49 ms    |

### Documentation

- [Find Files (Everything)](docs/search.md#find-files-everything): where it searches, the line, the functions, sizes
  and dates, the options sheet, the results and examples.

## [0.27.0] - 2026-12-08

This release remove the "read only" property of a _virtual folder_.
It brings "destructive" operations to the _virtual folder_ view: Delete, Move, Rename, etc...  
The next step will bring the virtual folder experience to _Find files (Everything)_.

### Added

- Move (F6), Rename (Shift+F6) and Delete (F8, Delete, Shift+Delete) in a search result act on the files, each once.
  Each file is read again before the confirmation, which names those that are gone or changed between file and folder,
  and once more just before acting, as the confirmation may have waited: a file confirmed as a file is never deleted
  as a folder. Move refuses two files with the same name before anything moves; Rename edits the file name only.
- Dragging rows out of a search result copies the files, each once, to the other pane or to Explorer.
- A search result follows the application's changes without searching again: deleted files leave, a renamed file keeps
  its row and mark, a file moved within the searched folder shows its new path and a file replaced by a moved one is
  read again. A change it cannot follow surely, or a file it cannot read, marks it **Changed since the search: Ctrl+R
  updates**; a search still running then stops and keeps the rows it showed.

### Fixed

- Copy and Move no longer leave out a file whose folder matches a chosen folder only ignoring case in a way Windows
  does not: the Kelvin sign (U+212A) and the letter `K` name two folders.

### Performance

The performance suite's `view.fd.follow` (`flat-large-v1`): a search result of 200,000 files follows a Delete of 1,000
of them, with no row marked, the 1,000 removed rows, 1,000 other rows spread through the result or every row marked;
three fresh processes. The surviving rows are copied in spans, which cut the paint by about a third.

| Measure                                   | Target  | No marks   | 1,000 removed rows | 1,000 other rows | Every row  |
| ----------------------------------------- | ------- | ---------- | ------------------ | ---------------- | ---------- |
| Longest UI pause while the result follows | ≤ 17 ms | 7.3–8.6 ms | 6.9–8.6 ms         | 11.7–15.7 ms     | 61–67 ms   |
| Removal records to the paint without them | —       | 173–181 ms | 166–180 ms         | 181–199 ms       | 233–259 ms |

With every row marked, restoring Qt's selection of 199,000 rows makes the pause; that case is recorded, outside the
target.

The commands themselves, on 1,000 new files of one folder, from a search result against the same files from their
folder (median of 12 alternating pairs): Move **−12.5 %**, as only files are chosen and no path walk is needed;
permanent Delete **+10.7 %** (about 7 ms), its two fresh reads of each file, before the confirmation and before acting.
The check before the confirmation takes 4.6 ms for 1,000 files, down from 24 ms.

### Documentation

- [Search and Find](docs/search.md#changing-files-in-a-result): changing files in a search result and how it follows.

## [0.26.0] - 2026-12-08

This release makes the _Table Object_ based pipeline vision come true.  
_Find files (`fd`)_ and _Search files (`rg`)_ now run inside the pane.
The results form a _virtual folder_ you can browse, open, copy and search, one step after another as a _pipeline_.  
Next steps bring the same experience to _Find files (`Everything`)_, and allow move, rename and delete in a virtual folder.

### Added

- The Search Strip: **Shift+F7** (names, `fd`) and **Alt+F7** (contents, `ripgrep`) turn the pane's location bar into a
  query line, and the results stream into the pane as a search result. Options are toggles (Alt keys), `key:value`
  tokens (`ext:cpp;h`, `size:>10k`, `mod:<7d`, `name:*test*`, ...) or fields of an options sheet (Ctrl+Space); Tab
  completes a token and Up recalls the last queries.
- Search results are pane locations: the path bar shows how one was made (`C:\src › fd *.cpp › rg TODO`), Backspace
  returns to where the search ran with its filter and cursor, Ctrl+R reruns the chain and Ctrl+L edits a step. A
  contents search runs on a folder or on the items a result shows or selects, so `fd` then `rg` is a pipeline.
- In a search result, Enter, F3, F4, QuickView, Copy (F5) and the clipboard commands act on the files. QuickView shows a
  matching line's file at that line. Lines of one file show its path once, and the Text column marks the matches.
- **Flat view** in Command Center lists every file below the current folder.

### Changed

- Shift+F7 (**Find files (fd)**) and Alt+F7 (**Search files (rg)**) open the Search Strip. The panel forms stay in
  Command Center, without a default key, as **Find files with fd (UI Demo)** and **Search files (UI Demo)**.
- Search command names say what they do and with which tool: _Find_ matches names, _Search_ looks inside files. Ctrl+E
  is now **Find files (Everything)**; its old name, **Search file by Everything**, still finds it in Command Center.
- Copy and Move of files from several folders put each one directly into the destination, whatever their order; a file
  inside a chosen folder is transferred once, with its folder. Copy from a search result refuses two files with the
  same name before anything is written.

### Performance

On the reference machine, with the performance suite's `view.fd.large` (`flat-large-v1`) and `view.fd.tree`
(`recursive-v1`) workloads: **Find files (fd)** into a search result, three fresh processes each. 0.25.0 has no Search
Strip to compare with.

| Measure                                | Target   | 200,000 files, one folder | 50,000 files, a tree |
| -------------------------------------- | -------- | ------------------------- | -------------------- |
| Longest UI pause while results stream  | ≤ 17 ms  | 11.1 ms                   | 10.7–12.4 ms         |
| Whole result, sizes and dates included | ≤ 1 s    | 650–677 ms                | 255–279 ms           |
| First rows, after `fd`'s first output  | ≤ 100 ms | 11–23 ms                  | 44–46 ms             |
| Stop ends the search and `fd`          | ≤ 100 ms | 6.2–6.5 ms                | 3.7–4.2 ms           |
| Page Down to paint, while streaming    | —        | 5.6–8.2 ms                | 7.4–11.8 ms          |
| `fd`'s first output                    | —        | 144 ms                    | 25 ms                |
| Peak working set                       | —        | 257–262 MiB               | 143–144 MiB          |

> [!NOTE]
> * _Longest UI pause_: the pane's longest gap between heartbeats, measured every 1 ms until the result is complete. On the same 200,000 files, the streaming work of this release cut it from 45–49 ms to 14.2–16.2 ms in the review's reproduction.
> * A search of 200,000 files updates the pane twice: the first 512 rows at about 170 ms, then the whole result.
> * `fd`'s first output and the peak working set come from the previous run of the same workloads.

### Documentation

- The [search guide](docs/search.md) defines the Search Strip's parts and its query syntax: the pattern, tokens,
  quoting, pattern modes and case. **Find Files (fd)** and **Search Files (rg)** each have their tokens, size and date
  forms, worked examples and screenshots; the shortcuts page and the workflows use them.
- The panel forms, their results table and their settings moved to the new
  [UI Demos](docs/plugins/ui-demos.md) page of the plug-in section.

## [0.25.0] - 2026-12-06

This release focuses on a faster _Filter Bar_.  
Filtering now runs natively, in Rust, on the item table: it is 4 to 25 times faster in a 200,000 file folder.  
Besides the speed improvement it behaves as before.

### Changed

- The Filter Bar filters natively, on the item table, with the same rows, order, cursor row and case rules as before.
  Typing no longer compiles a regular expression, and a newer keystroke stops a slow query within about 10 ms. The
  Select/Deselect by pattern preview uses the same native matcher.

### Fixed

- A plug-in column whose `order()` returns `bytes` or a `bytearray` no longer fails the view while hidden files are
  hidden.

### Performance

On the reference machine, with 0.22.1 and 0.24.0 measured in the same session with the same harness. Filter Bar
queries in a 200,000-file folder, paint time, medians of three fresh processes. The first query is the first to read
the folder's names.

| Query                           | 0.22.1          | 0.24.0          | 0.25.0          |
| ------------------------------- | --------------- | --------------- | --------------- |
| `report` (the first query)      | 102.7 ms        | 112.7 ms        | 14.7 ms         |
| `^common`                       | 63.4 ms         | 58.7 ms         | 12.7 ms         |
| `.txt$`                         | 72.7 ms         | 69.2 ms         | 14.4 ms         |
| `!tmp`                          | 130.3 ms        | 126.8 ms        | 18.7 ms         |
| `?*?*?*?*?*?*?*?Z`              | 263.0 ms        | 261.9 ms        | 10.6 ms         |
| `a*a*a*a*a*a*a*a*Z`             | 210.2 ms        | 213.7 ms        | 11.0 ms         |
| `\[draft\]`                     | 56.7 ms         | 53.6 ms         | 14.6 ms         |
| `strasse`                       | 122.5 ms        | 119.5 ms        | 7.6 ms          |
| Slowest query, 50,000 files     | 66.6 ms         | 64.9 ms         | 10.7 ms         |
| Longest UI pause, first query   | 34.7 / 34.4 ms  | 17.4 / 28.9 ms  | 10.8 / 9.3 ms   |
| Longest UI pause, later queries | 17.6 ms         | 18.1 ms         | 14.5 ms         |
| Peak working set                | 181.1 MiB       | 154.7 MiB       | 136.7 MiB       |

> [!NOTE]
> * _Longest UI pause, first query_: the medians of two alternating runs of five fresh processes. The longest single pause was 34.8, 34.1 and 13.7 ms.
> * In a 256-file folder, no query is slower than in 0.24.0 (medians of two alternating runs of five fresh processes).
> * Matching alone takes 3 to 10 ms at 200,000 entries; the rest of each query is the view update and paint.

## [0.24.0] - 2026-12-05

This release focuses on building another step towards the vision of a virtualized file system based on a table object.  
In this version we built the change journal: every change the application makes is reported once, through one journal, to the panes it concerns.  
The journal tells which files the application changed, so marks survive a refresh even in folders without file IDs, such as network shares.  
In the next releases we'll build the _Filter Bar_ on the native table and, later, virtual folders that follow their own operations.

### Added

- Marks survive a refresh in folders without file IDs, such as network shares and FAT or exFAT drives. Only an entry
  the application changed since the shown listing, or one whose kind, size or modification time differs, loses its
  mark (every such entry after more than 16,384 reports, if a dropped one may concern the folder). Before, any change
  in such a folder dropped every mark.
- Plug-in API: `fman.fs.notify_file_moved(source_url, destination_url)` and `FileSystem.notify_file_moved` report a
  move or rename within one file system.

### Changed

- Every change report goes through one journal that numbers it and wakes only the panes it concerns. A failing
  subscriber is logged and no longer fails an operation that has already finished.
- Archive extraction, unpacking into an existing folder and the File Attributes Editor report the items they changed
  instead of their folders (the folder above 1,024 items in one folder), so marks on the other items stay.
- After a refresh that adds or removes a few entries, carrying marks to the new listing by file ID takes 3.1 ms
  instead of 12-14 ms at 200,000 entries (native pass).

### Fixed

- A pane did not refresh when a file it showed was copied over or touched, until a manual refresh.
- In a folder without file IDs, a mark stayed on a file the application replaced with one of the same size and date.
- When the folder a pane shows is removed or moved, finding the nearest existing folder above no longer blocks the
  operation's worker or the user interface on a slow or offline share.

### Performance

On the reference machine, with 0.23.0 measured in the same session. Carrying marks across a refresh of 200,000
entries, medians of seven runs. Names are `Document_` and 64 digits: alike in length and start, the worst case for
checking reported names.

| Measurement, 200,000 entries (time; longest UI pause) | 0.23.0                          | 0.24.0                   |
| ----------------------------------------------------- | ------------------------------- | ------------------------ |
| Refresh after one removal, file IDs                   | 26.4; 7.5 ms                    | 17.0; 7.2 ms             |
| Refresh after one removal, no file IDs                | 0.1; 1.5 ms, every mark dropped | 21.0; 6.6 ms, marks kept |
| Unchanged rescan after one report, no file IDs        | Not checked                     | 6.7; 1.6 ms              |
| Unchanged rescan after 16,384 renames, no file IDs    | Not checked                     | 10.9; 2.7 ms             |
| Unchanged rescan after 16,384 renames, file IDs       | Not checked                     | 1.1; 1.6 ms              |

> [!NOTE]
> * _Not checked_: 0.23.0 kept every mark of an unchanged folder without checking. Without file IDs, that kept a mark on a file the application replaced with one of the same size and date.
> * About 10 ms of each refresh after a removal is building the Python result of 200,000 entries.
> * An unchanged rescan without reports costs nothing more than in 0.23.0. Pane load and refresh times of the performance suite are unchanged, within run-to-run noise.

### Documentation

- [PlugIn.md](PlugIn.md): a Change Notifications section (what to report, and how panes respond), `notify_file_moved`
  and when entries without file IDs keep their marks.

## [0.23.0] - 2026-12-05

This release focuses on building another step towards the vision of a virtualized file system based on a table object.  
In this version we built the item table: every pane location keeps its entries in one native table.  
`Listing` is its read only view, so any column sorts natively and per column filters can follow.  
In the next releases we'll build the other foundations to allow a fully pipelined workflow on files.

### Changed

- Every pane location keeps its entries in one native table: local folders, archives, network shares, drives and
  plug-in locations. A listing no longer holds a Python object per entry and value. On the reference machine, a
  200,000-file folder holds 0.1 MiB of Python objects instead of 36 MiB, the pane's working set drops from 155 MiB to
  117 MiB and filtering it peaks at 155 MiB instead of 183 MiB.
- Sorting by Size or Modified is native. In a 200,000-file folder, Size sorts in 2.4 ms instead of 21 ms and Modified
  in 0.6 ms instead of 55 ms. At the root of a 202,600-entry ZIP archive, they sort in 4 ms and 0.8 ms instead of
  81 ms and 62 ms, and the root opens in about 145 ms instead of 190 ms.
- One sort rule for every column: folders first, then values in the chosen direction, unknown values last in both
  directions and equal values in Name order. Compared with before:
  - Modified sorts by instant instead of local wall time. They differ only within a daylight-saving fall-back hour.
  - A file with an unknown date or size sorts last. Before, an unknown date sorted first when ascending and an unknown
    size counted as 0 B.
  - Equal values in archives and plug-in locations, such as the Process Pane, follow Name order instead of the
    provider's order.
  - Everything's folder path sorts naturally (`file2` before `file10`) instead of case-folded.
- Plug-in API: `Listing` is an immutable view of the native table instead of a dataclass.
  - `len(listing)` counts the entries. A column attribute such as `names` or `sizes` is a tuple built on its first
    read, so reading a whole column costs one object per entry, once per listing.
  - `copy.replace(listing, field=value, ...)` replaces `dataclasses.replace`.
  - Values are checked when the listing is built. Integers fit 64 bits and attributes 32 bits; texts hold at most
    32,767 UTF-16 units and labels hold no NUL; a date outside 1677–2262, or exactly `-2**63`, reads back as unknown,
    and an unknown creation time never carries marks across a refresh. Each `extra` column holds one type, `int`,
    `float` (not NaN), `bool` or `str`, with `None` anywhere; mixed types raise `ValueError`. `listing.column(key)`
    builds only that column.
- The native module is renamed `_items` and ships with the application instead of the Core plug-in
  (`_internal\_items.pyd` in the frozen build). Its third-party notices are in `resources\licenses`.

### Removed

- Plug-in API: `bytes` values in `Listing` extras. No bundled plug-in used them.

### Performance

On the reference machine, with 0.22.1 measured in the same session:

| Measurement                                | 0.22.1       | 0.23.0           |
| ------------------------------------------ | ------------ | ---------------- |
| Python objects, 200,000-file folder        | 36.45 MiB    | 0.13 MiB         |
| Python objects, 202,600-entry archive root | 17.78 MiB    | 0.00 MiB         |
| Working set, 200,000-file pane             | 155 MiB      | 117-119 MiB      |
| Peak, filtering 200,000 files              | 183 MiB      | 155 MiB          |
| Peak, refreshing 200,000 files             | 182 MiB      | 144 MiB          |
| Sort by Size: folder; archive              | 21; 77 ms    | 2.5; 4.0 ms      |
| Sort by Modified: folder; archive          | 55; 57 ms    | 0.7; 0.9 ms      |
| Sort by an Int extra (Process Pane PID)    | 7-14 ms      | 3.6-4.2 ms       |
| Sort by a Text extra (Everything Path)     | 28-33 ms     | 32-34 ms         |
| Archive root: build plus Name order        | 83 ms        | 26 ms            |
| Archive root load, without Qt              | 178-185 ms   | 146 ms           |
| Select 256 URLs among 200,000 entries      | 35 ms        | 6 ms             |
| 1,000,000 files: load, largest UI pause    | 12-19 ms     | 2-5 ms           |
| 1,000,000 files: peak; settled memory      | 657; 505 MiB | 374-381; 221 MiB |

### Documentation

- `PlugIn.md` describes the listing's value rules, `len`, `copy.replace` and the cost of reading a whole column.
  [Architecture](docs/architecture.md) describes the native item table.

## [0.22.1] - 2026-12-04

This release focuses on solving some edge cases and adding support for more text editors with _read only_ mode.

### Added

- Text editor/viewer setup includes a [Nano Anvil](https://github.com/danpozmanter/lite-anvil) preset: no additional
  arguments for editing and `--read-only` for viewing (Lite Anvil 2.18.0 or later).
- Text editor/viewer setup includes a [Token](https://github.com/HelgeSverre/token) preset: `--new-window --single-file`
  for editing and `--new-window --single-file --read-only` for viewing (Token 0.7.1 or later).
- Text editor/viewer setup includes a [Fulgur](https://github.com/fulgur-app/Fulgur) preset: no additional arguments
  for editing and `--read-only` for viewing (Fulgur 0.15.0 or later).

### Fixed

- `Session.json` and `Dialogs.json` are read as UTF-8, as they are written. A file edited by hand with Hebrew or other
  non-Latin text no longer stops the application from starting, and accented paths are no longer read garbled.
- The terminal (`F9`) opens at a drive root such as `C:\` instead of the application's own folder on that drive.
- Pressing `Enter` when nothing matches in **Sort by column** or **Open with** cancels instead of raising an error;
  **Open with** no longer writes an empty application into `File Associations.json`.
- A shortcut disabled with `command: none` or taken by another binding is no longer shown in the keyboard shortcuts
  list (`F1`) or on the right-click menu.
- A malformed entry in `Key Bindings.yaml` (a stray `-`, a bare key) is reported and skipped instead of stopping the
  whole user `Settings` plug-in from loading. Unquoted keys such as `1` or `Yes`, and non-mapping `args`, are reported
  instead of raising an error on every key press.
- **Go to** (`Ctrl+P`) lists a drive typed in lowercase (`c:`), shows `~` only for folders inside the home folder, and
  opens when the home folder cannot be read.
- Plug-in API: `fman.url.normalize` resolves repeated `..` (`a/b/../../c` is `c`) and, like Windows, never goes above a
  drive, UNC share or `/` root. A leading `..` in a relative path is kept instead of dropped.

## [0.22.0] - 2026-11-27

This version focuses on revamping and improving the directory enumeration engine.  
Starting with version `0.13.0` the application was already very fast. This version makes it even faster.  
This is a first step to create a virtual file system that supports pipelined operations.

### Added

- Plug-in API: `Column.order(listing, ascending)`. A column can return its
  complete display order, for example an `array('I')`, instead of sort keys.

### Changed

- NTFS and ReFS folders load faster. A new native enumerator reads the folder
  on its own threads, overlaps the kernel calls with decoding and Python object
  creation, and sorts by name natively. On the reference machine, a
  200,000-file folder appears complete in 49 ms instead of 240 ms and is first
  painted after 60 ms instead of 255 ms; a 256-file folder is complete in 12 ms
  instead of 16 ms. A folder of 1,000,000 files loads in about 0.2 s instead of
  1.2 s, and the window stays responsive meanwhile.
- Refreshing an unchanged NTFS or ReFS folder reuses the shown listing without
  creating its objects again: 200,000 files repaint after 42 ms instead of
  124 ms. After a change, the unchanged leading entries are reused.
- The native enumerator is written in Rust (`src/main/rust/fsenum`) and replaces
  the C directory parser `_fsparser`. Its notices are in `Plugins/Core/licenses`.

### Removed

- The C directory parser `src/main/c` and its scripts
  `src/misc/benchmark_fsparser.py` and `src/misc/validate_fsparser.py`. Use
  `src/misc/benchmark_fsenum.py`.

### Documentation

- Updated [Performance](docs/performance.md) and `README.md` with `0.22.0`
  benchmark results, architecture milestones and Mermaid latency/memory charts.
- Added [Architecture](docs/architecture.md) explaining the Rust `fsenum`
  snapshot pipeline, out-of-process QuickView helpers and layered plug-in host
  with Mermaid diagrams; updated the API Overview with snapshot `FileSystem`
  and `Column.order` examples.
- Added a search-tool comparison table to [Search and Find](docs/search.md),
  a QuickView formats/limits summary to [Tools](docs/tools.md), an Upgrading
  guide to [Installation](docs/installation.md), and QuickView / Edit
  Attributes / Batch File Renamer tables to [Keyboard Shortcuts](docs/shortcuts.md).
- Added Mermaid flow diagrams to [Archives](docs/archives.md) and
  [UI Elements](docs/plugins/ui-elements.md), plus automated product
  screenshots for QuickView PDF, QuickView Markdown, Unpack to... and Find
  blocking processes.
- Linked [Everyday Workflows](docs/workflows.md) in the site navigation,
  updated feature availability to actual release versions, and replaced the
  removed `copy_paths_to_clipboard` example in [Configuration](docs/configuration.md)
  with `copy_file_path`.

### Performance

Results of the performance test suite per version. Run time in [ms], lower is better.
All columns come from the same computer; `0.22.0` was measured on 2026-11-27
with `python build.py measure` (medians of three fresh processes).

| Test                            |   0.9.0 |   0.9.3 | 0.10.3 | 0.13.0 | 0.13.1 | 0.22.0 |
|---------------------------------|--------:|--------:|-------:|-------:|-------:|-------:|
| Pane Load - Small Folder        |   42.23 |   35.20 |  33.93 |  37.52 |  37.02 |  33.98 |
| Pane Load - Large Folder        | 1001.54 |  964.31 | 958.23 | 758.64 | 266.27 |  57.78 |
| Filter Bar - Small Folder       |    8.96 |    8.69 |   8.79 |  10.88 |   9.77 |   8.31 |
| Filter Bar - Large Folder       |  332.17 |  331.28 | 338.27 | 364.34 | 289.53 | 260.81 |
| Fuzzy Find - Small Folder       |    4.57 |    4.55 |   7.17 |   5.28 |   4.86 |   4.52 |
| Fuzzy Find - Large Folder       |  408.47 |  407.95 | 441.02 | 357.29 | 354.73 | 354.89 |
| Fuzzy Find (Recursive)          |   91.68 |   91.05 |  91.91 |  92.54 |  91.28 |  90.79 |
| QuickView Images - Small Folder |  122.09 |  122.61 | 122.04 | 121.09 | 116.37 | 121.70 |
| QuickView Images - Large Folder |  123.29 |  121.14 | 135.86 | 119.46 | 120.62 | 121.10 |
| QuickView Text - Small Folder   |       - |       - | 133.03 | 129.55 | 132.58 | 134.23 |
| QuickView Text - Large Folder   |       - |       - | 129.47 | 132.35 | 131.50 | 131.74 |
| QuickView CSV - Full Import     |       - |       - |      - |      - |      - | 916.70 |
| Selections - Small Folder       |   15.67 |   15.24 |  15.35 |  16.18 |  15.79 |  13.60 |
| Selections - Large Folder       |   88.18 |   87.85 |  88.36 |  89.65 |  87.64 |  29.59 |
| Selections Readback             | 1994.44 | 1974.51 |  73.78 |  69.86 |  65.65 |  67.49 |
| Navigation                      |    7.17 |    7.36 |   7.17 |   7.05 |   6.97 |   6.36 |
| Refresh / Selection             |  581.97 |  592.84 | 585.17 | 355.99 |  67.59 |  24.29 |

[CelebA](https://mmlab.ie.cuhk.edu.hk/projects/CelebA.html) folder with about 200,000 entries. Lower is better.

| Measurement                | Ver. 0.8.0  | Ver. 0.8.1  | Ver. 0.9.0  | Ver. 0.9.2  | Ver. 0.13.0 | Ver. 0.13.1 | Ver. 0.22.0 |
|----------------------------|-------------|-------------|-------------|-------------|-------------|-------------|-------------|
| First Populated Pane Paint | 8.949 [s]   | 5.663 [s]   | 0.583 [s]   | 0.506 [s]   | 0.257 [s]   | 0.112 [s]   | 0.052 [s]   |
| Metadata Loading Complete  | 17.786 [s]  | 11.498 [s]  | 0.571 [s]   | 0.494 [s]   | 0.244 [s]   | 0.100 [s]   | 0.042 [s]   |
| Post Paint Qt Commit Work  | 2.765 [s]   | 1.282 [s]   | 0 [s]       | 0 [s]       | 0 [s]       | 0 [s]       | 0 [s]       |
| Settled Working Memory     | 771.1 [MiB] | 771.3 [MiB] | 165.6 [MiB] | 167.4 [MiB] | 160.3 [MiB] | 145.5 [MiB] | 138.1 [MiB] |

> [!NOTE]
> * Version `0.22.0` replaced the `C` directory parser with a native `Rust` enumerator that reads, keys and sorts a folder on its own threads and reuses an unchanged listing on refresh.
> * Version `0.13.1` added native `C` natural sort keys, an unchanged-refresh path without re-sorting or a table reset, a per-projection row map limited to the entries the view restores and a once-per-frame worker yield cadence.
> * Version `0.13.0` added a native `C` directory parser and a validation free snapshot fast path for `NTFS`/`ReFS` folders.
> * Versions `0.10.x` optimized the existing code and remove the slower legacy paths.
> * Version `0.9.x` is the 1st version with the new architecture (_Snapshot Architecture_) which is an order of magnitude faster than `0.8.1`.
> * Version `0.8.1` had an improved version of the `fman` architecture (About 30% faster than `0.8.0`).
> * Version `0.8.0` and earlier versions use the `fman` architecture and performance.

## [0.21.0] - 2026-11-23

This version streamlines and optimize the work with archives.  
It makes unpacking far more efficient while keeping them as "Read Only".

### Added

- The executable embeds File Version, Product Version, Product Name and File
  Description from the application metadata during freeze, including GitHub
  Actions release builds. Windows **Properties > Details** shows the values;
  both version strings preserve the value in the metadata, including prerelease
  suffixes such as `-rc.1`.
- Compressed tars open as archives: `.tar.gz`, `.tgz`, `.tar.bz2`, `.tbz2`,
  `.tbz`, `.tar.xz`, `.txz`, `.tar.zst` and `.tzst`. Browse them, copy items out
  and unpack them; paste and drop from Explorer's view of them work too. Nothing
  is written besides the output. The status bar shows the progress of reading one.
- **Unpack to...** puts an archive's content into a typed folder, by default the
  other pane's folder, without entering the archive. It only creates: an existing
  top-level item stops it before anything is extracted.
- The file context menu offers **Unpack to...** and **Unpack here**. **Unpack
  here** is a new name of **Unpack archive**.
- Plug-in API: `FileSystem.read_only_message`. A non-empty message makes the host
  refuse every change to that file system with this text.

### Changed

- Copying many items out of an archive is fast: all chosen items of one archive
  are extracted in one 7-Zip run. Enter, Select all and F5 on an archive of
  202,600 files took 95 seconds instead of an estimated 83 hours. If the
  run fails or is canceled, none of its items is copied. An item that cannot be
  moved into place is skipped; one message at the end names the skipped items.
- Folders inside an archive open from memory after the first listing; changing
  folders no longer reads the archive again.
- An archive that 7-Zip cannot read, for example a truncated one, does not open.
  One message gives the reason. Before, it opened with the entries 7-Zip could list.
- Pack creates a new archive in one 7-Zip run. An existing archive name, a missing
  folder, two chosen items with the same name and items that are not local are refused.
- Symbolic links inside an archive are skipped and reported, never created. Before,
  one link could fail a whole copy or Unpack.
- New folder is no longer offered inside an archive.

### Removed

- Changing archives: copy or move into an archive, Pack into an existing archive,
  move out of or between archives, and Rename, Delete and New folder inside an
  archive. Each is refused with one message.
  **Migration:** to change an archive, unpack it, change the files and pack them
  into a new archive. Copy items out instead of moving them.

### Fixed

- Archives whose entries start with `./`, as `tar` and Python's `shutil.make_archive`
  write them, open, copy out and unpack. Before, they could not be opened.
- Enter on a folder or archive that cannot be read shows why, and the pane stays.
  Before, nothing happened.
- An archive item copied on its own keeps its content when another item's name
  differs only by case (`Makefile` and `makefile`). Before, it could get the other's.

### Documentation

- The Archives guide describes the read-only policy, both Unpack commands,
  compressed tars, skipped links and names Windows changes on copy-out.
  `PlugIn.md` documents `read_only_message`.

## [0.20.4] - 2026-11-08

This release enables _copy and paste_ and _drag and drop_ of archive contents
from Windows Explorer into a pane.

### Added

- Copy and paste, or drag and drop, items from an archive opened in Windows
  Explorer (`.zip`, `.7z`, `.tar`) into a pane. They are extracted with the usual
  copy prompt, progress and Cancel. The archive is never changed: cut and
  `Shift` still copy. An archive type without an `archive_handlers` entry is
  refused with a message; items are never silently left out.

### Fixed

- An archive inside a folder named like an archive (`C:\Backups\old.zip\Reports.zip`)
  or containing `.zip` in its name (`C:\my.zipper\a.zip`) could not be opened,
  unpacked or copied from, and going up from it could fail. `.zipx` archives could
  also fail to open, depending on the session.

### Documentation

- The Archives guide explains working with Explorer's archive view.
  `PlugIn.md` describes how such items appear in `clipboard.get_files()` and
  `on_files_dropped`.

## [0.20.3] - 2026-11-04

### Fixed

- Backspace at a drive root opens the drive list and highlights that drive
  instead of reporting an invalid URL. Missing-folder navigation keeps a valid
  parent URL.

## [0.20.2] - 2026-11-03

### Added

- The pane's empty-space context menu offers **New file** to create an empty
  file without opening an editor, beside the sentence-case **New folder** entry.
- **Update settings file template** in Command Center adds missing application
  settings as commented defaults, preserving existing values, custom settings
  and comments. Existing examples are not duplicated; no editor is required.
- Batch File Renamer accepts `{UUID}`, `{HASHID}` and `{SQIDS}` as aliases for
  one eight-character random alphanumeric ID per file, using a dependency-free
  Sqids-style encoder. IDs stay stable through preview edits, sorting, filtering
  and execution; existing collision checks remain. The in-tool hint shows
  `{UUID}`; the other aliases are documented separately.

## [0.20.1] - 2026-10-31

This release adds a simple way to find processes keeping a file or folder open.  
It is called: "Find locking processes" or "find blocking processes". It is available 
on the _Context Menu_ as well. Works on a single item: Folder / File.
No administrator privileges are required.

### Added

- **Find blocking processes** (Process Pane plug-in): right-click one local
  file or folder to list processes keeping it open, not necessarily blocking
  rename or delete. Folders are checked with their contents, up to 100,000 items,
  without following links or junctions. Results retain at most 10,000 process/item
  pairs with bounded text and explicit truncation. Cancel is checked during
  scanning, name lookup and result preparation. Works with regular user rights;
  the original command ID remains unchanged. Both menus use the same name without
  an ellipsis or additional search aliases.

## [0.20.0] - 2026-10-31

The release adds the **Edit attributes** plug-in for files and folders.  
A simple, keyboard driven list sets the attributes of several items at once, optionally
recursively. It is built as a plug-in on the public API.  
It showcases a new UI element, `QuickCheckList`, which sets a state for each item in a list.

### Added

- **Edit attributes** (bundled File Attributes Editor plug-in): view and edit
  Read-only, Hidden, System, Archive, Not content indexed and Temporary for the
  chosen files and folders, from the file context menu (**Edit attributes...**)
  or Command Center. Enter applies to the chosen items; Shift+Enter, with
  a folder chosen, applies recursively without following links or junctions.
  Only changed attributes are written, and panes showing affected folders refresh.
- Plug-in API: `fman.ui.show_quick_check_list`, a QuickSearch-styled list for
  setting a state per item (`checkbox`, `checkbox3` or `star` presets). Enter and
  Shift+Enter approve with caller-defined meanings; a status bar shows the
  caller's key labels and the number of changed items. The title, summary and
  status are single elided lines and the window stays on screen. Themes can
  recolor the indicators with the `.quickchecklist-state*` selectors.

### Changed

- Plug-in API: `fman.fs.notify_file_changed(url)` clears cached metadata for the
  URL and everything below it before notifying consumers.

## [0.19.3] - 2026-10-28

This release focuses on removing legacy code inherited from `fman`.  
It means some operations are smoother, less bugs and edge cases.  
The code now is cleaner and shorter as well as the tests.

### Changed

- Application metadata now lives in `src/AppMeta.json`; the empty `src/build`
  directory is removed. The packaged metadata location is unchanged.
- Archive writes and renames are about 5 seconds faster each. 7-Zip now reports
  progress through pipes instead of a pseudo-terminal, and the `pywinpty`
  dependency is removed. Canceling an archive update lets the current 7-Zip
  write finish first, so no partial archive is left behind.
- Folder listings without the native parser (for example some network shares)
  are built faster.
- `fman.fs.iterdir` no longer caches names. Each call returns the folder's
  current contents.
- Plug-in columns are registered as the plug-in's own instance, without a host
  wrapper.

### Removed

- Unused plug-in APIs with no bundled caller:
  - `DirectoryPane.find_in_listing` and its in-pane Find mode. Use
    `show_quicksearch` over `pane.get_listing()`, as Search Files does.
  - `PaneToolWindow.set_panel` and `bottom_panel`. Use `show_panel`.
  - `ToolWindow.rename_prompt`. Use `show_prompt`.
- fman leftovers: the old icon provider and its icon cache, the licensing flag in
  session settings, the unused Open Sans font, and the Mac/Linux entries in the
  third-party license file.

### Fixed

- An error in a UI callback no longer closes the application. It is reported
  like other plug-in errors.
- Closing the Command Palette, Go To or another Quicksearch dialog could leave
  the window without keyboard focus when another application was in front.
  Closed dialogs are now destroyed at once, so focus returns to the pane.

### Documentation

- `PlugIn.md` drops the removed APIs and the `iterdir` caching note.
- `DEVELOPMENT.md` documents `python build.py test-docs`, which runs the
  documentation gallery capture tests. The Pages workflow runs it; `test` no
  longer does.

## [0.19.2] - 2026-10-27 

This version extends the _QuickView_ capabilities by adding support for animated images.  
The supported formats are: Animated PNG (`png` / `apng`),  GIF (`gif`), WebP (`webp`).  
The _Darg and Drop_ behavior is now aligned with Windows' File Explorer.

### Added

- QuickView plays animated GIF, WebP and APNG (`.png` or `.apng`) images. They start when shown and
  follow the file's loop count. A Play/Pause button, shown only for animations,
  and `Space` pause and resume them; fit, zoom and pan stay unchanged across
  frames, and Copy Image copies the frame on screen. Animations pause while
  QuickView is hidden. Frames over 16 MP still show only the first frame.

### Changed

- The **About** window has an olive border (`#75715e`) that sets it apart from
  the panes, which share its background.

### Fixed

- Dragging files to a folder on another drive moved them. As in Explorer, a drop
  now copies across drives or shares and moves within one; `Ctrl` always copies
  and `Shift` always moves. The drag cursor shows the action.

## [0.19.1] - 2026-10-27 

This release focuses on smoothing and easing edge cases.

### Added

- On startup, every missing user settings file is created from the plug-in's
  bundled `<Name>.yaml` defaults with each option commented out, including
  `UserSettings\AppSettings.yaml`. `Key Bindings.yaml`, `File Context Menu.yaml`
  and `Folder Context Menu.yaml` get a short commented header with an example.
  Existing files are never changed.
- Bundled `DirectorySize.yaml` and `QuickView.yaml` defaults.

### Changed

- Configuration and state files no longer have `(Windows)` variants: they are
  plain `<Name>.yaml` / `<Name>.json` (for example `Key Bindings.yaml`,
  `Favorites.json`, `Panes.json`). Bundled Windows theme rules are merged into
  `Theme.css`.
  **Migration:** in `UserSettings\Plugins\User\Settings`, remove ` (Windows)`
  from the names of existing files, for example `Favorites (Windows).json` to
  `Favorites.json`; otherwise favorites, pane state, visited paths and history
  start empty. Old `.json` settings files are ignored.
- Plug-ins with user settings must ship commented `<Name>.yaml` defaults.
- **About** opens a frameless window with the icon, version, description,
  project and documentation links, and the Zen of RoyiFileManager. It closes
  with Esc, Enter or a click elsewhere. The separate **Zen of RoyiFileManager**
  command is removed; searching for it finds **About**.
- The application metadata file `src/build/settings/base.json` is renamed to
  `AppMeta.json`.
- Moving files to another drive copies with the move's own progress and Cancel.
- Copying many small files reuses one read buffer (about 4% faster for
  2,000 files of 4 KiB in a local check).
- Status bar counts and sizes are prepared on the worker thread; selecting in a
  folder of 200,000 entries no longer blocks the window for about 0.1 s.
- Find Files counts results past the table limit without checking each one,
  so searches with many matches finish sooner.
- QuickView Table View: a filter that is still preparing a column keeps running
  when you type more, instead of starting over after every pause.
- QuickView Table View load errors are reported as format errors with a hint on
  DuckDB's strict CSV rules; TSV files follow the same rules.

### Removed

- The unused bundled `Plugins\Core\AppSettings.json`, left over from before the
  YAML conversion. Defaults are in `AppSettings.yaml`.

### Fixed

- Moving a file to another drive deleted the source even when it changed during
  the copy. The source is now kept and the move reports an error. Cancel after
  a file was copied keeps its source.
- A damaged saved window position no longer stops the application from starting;
  the default size is used.
- Favorites no longer merges different folders such as `Straße` and `Strasse`.
- **Quit** from the Command Center no longer shows an error.
- Quitting with a QuickView table open left its temporary cache (up to twice the
  file size) on disk.
- Copying QuickView table cells full of control characters failed with an
  unrelated PDF message.
- **New folder** with an invalid name, or in a read-only folder, shows the reason
  instead of a plug-in error report.

## [0.19.0] - 2026-10-27  

This release focuses on faster batch file operations: Copy, Delete, Move.  
It groups the _Command Palette_ into **Categories** for easier exploration.  
User facing configuration / settings files are converted to `yaml` format. 
It allows comments so the configuration files are self documenting.

### Added

- Command Center groups commands by category, for example **File: Copy**,
  **Settings: Edit settings** and **View: Toggle hidden files**. Typing a
  category name lists its commands; direct name matches still rank first. An
  empty query lists commands grouped by category after recent ones. Categories:
  Application, Settings, File, Clipboard, Selection, Navigation, View, Search,
  Favorites and Tools. Context menus are unchanged.
- Plug-in API: commands declare a `category` (`''` for none);
  `DirectoryPane.get_command_category()` and
  `get_application_command_category()` return it.
- **Toggle live refresh during file operations** in the Command Center, saved as
  `live_refresh_during_file_operations` in `AppSettings.yaml`. On (default)
  keeps the current behavior: panes update while Copy, Move, Delete and other
  file operations run. Off refreshes each affected pane once when the operation
  ends, including on error or cancel, which makes operations much faster in
  folders shown in a pane. Copying 10,000 files of 4 KiB until the destination
  pane shows them:

  | Destination before copy | Live refresh (default) | Live refresh off |
  | ----------------------- | ---------------------: | ---------------: |
  | Empty                   | 63.5 s                 | 10.4 s           |
  | 200,000 files           | 71.1 s                 | 10.3 s           |

  Medians of three runs (`copy.flat`, `copy.flat.deferred`, `copy.flat.large`,
  `copy.flat.large.deferred` in the full performance suite).
- **Edit settings** in the Command Center opens `UserSettings\AppSettings.yaml`
  in the configured text editor. If missing, it is created with every option
  listed as a comment. Without a text editor it shows an alert.
- Plug-in API: `load_settings(name)` and `save_settings(name, value)` read and
  write user-editable `<Name>.yaml` settings. `load_json` / `save_json` remain for
  internal state.

### Changed

- User configuration files are YAML and may contain `#` comments: application
  settings, plug-in settings, key bindings and context menus (for example
  `Key Bindings (Windows).yaml`, `File Context Menu (Windows).yaml`,
  `Status Bar.yaml`, `DirectorySize.yaml`, `QuickView.yaml`, `FindFiles.yaml`,
  `SearchFiles.yaml`, `SearchFileFuzzy.yaml`, `Robocopy.yaml`,
  `CalculateFileHash.yaml`, `ChecksumFiles.yaml`). Saving keeps the file's
  comments. Bundled defaults list every option with a comment. Application state
  (`Panes`, `Favorites`, `Visited Paths`, `Sort Settings`, command history, Apps,
  File Associations, Everything) stays JSON.
  **Migration:** existing `.json` user settings files are no longer read. Copy
  their values into the matching `.yaml` file; JSON content is valid YAML, so a
  file can usually be renamed as is.
- Application settings (text editor and viewer, comparators, terminal, Explorer,
  archive handlers, QuickView table limit, live refresh) are saved in
  `UserSettings\AppSettings.yaml`. The former `Core Settings.json` /
  `Core Settings (Windows).json` files under `UserSettings\Plugins\User\Settings`
  are no longer read; copy their values into `AppSettings.yaml` manually.
  `AppSettings.yaml` has no `(Windows)` variant.
  Plug-ins read these settings with `load_settings('AppSettings.yaml')`.
- QuickView image commands are named **QuickView fit**, **QuickView 100%**,
  **QuickView zoom in**, **QuickView zoom out** and **QuickView pan**; their
  command IDs are unchanged.
- QuickSearch lists, including the Command Center, are 10% wider (`165ex`), so
  every bundled command fits with its shortcuts and **Recent** at 100% scaling.

### Removed

- Legacy text editor launch mappings (`args` templates with `{file}`); configure
  the editor again with **Set text editor**.
- Search Files no longer reads `SearchFileContent.json` or the old
  `name_regex` / `content_regex` keys; use `name_mode` / `content_mode`.

### Fixed

- Concurrent saves to application settings (text editor and viewer, comparators,
  QuickView table limit) no longer overwrite each other's changes.
- A long QuickSearch hint (for example several shortcuts plus **Recent**) no
  longer draws over the item title; it is shortened in the middle instead.
- Command Center and Go to (`Ctrl+P`) highlight the right characters in names
  with emoji or letters that lengthen when lowercased (such as `İ`).

### Documentation

- Configuration and performance pages describe live refresh during file
  operations and its trade-off.
- Configuration, plug-in and API pages describe YAML settings, comments and
  `load_settings` / `save_settings`.

## [0.18.1] - 2026-10-26

### Fixed

- Choosing Properties for files or folders no longer crashes the application
  when invoking the Windows shell command.
- QuickView Table View sizes the record-number column from an estimated record
  count while loading, so it no longer starts wide and narrows when the import ends.

## [0.18.0] - 2026-10-26

This version focuses on adding support for `CSV` / `TSV` files in the _QuickView_ feature.  
It uses [DuckDB](https://github.com/duckdb/duckdb) for fast parsing and efficient
searching, filtering and sorting.

### Added

- QuickView shows `.csv` and `.tsv` files as a read-only **Table View**, backed by a
  bundled DuckDB helper process. Sorting, Fuzzy/Contains column filters, the
  all-columns filter and Find cover the whole file. Copy as TSV, hide or freeze
  columns, and inspect complete cells. Faulty files are never repaired: files up
  to 2 MiB switch to Text View with the reason, larger files show it in Table View.
- **Set QuickView table limit** chooses the largest table file: 512, 1,024 or
  2,048 MB (default), with 192, 384 or 768 MiB of engine memory.

### Changed

- The file context menu now labels the duplicate command **Duplicate...**;
  Command Center calls it **Duplicate item**. Its command ID and copy behavior
  are unchanged.
- Command Center uses **Copy item(s) name** and **Copy item(s) path**. Both
  support single and multiple items and share their implementations with the
  context menu's unchanged **Copy name** and **Copy path** actions. The path
  entry shows its current shortcut, including custom bindings.

### Removed

- Removed `copy_paths_to_clipboard` and its redundant Command Center entry.
  `F11`, the context menu and Everything now use `copy_file_path`. Update custom
  key bindings and plug-in calls/listeners to that ID; no compatibility alias remains.
  Multi-path and current-folder copying are unchanged.

## [0.17.1] - 2026-10-24

### Added

- Text editor/viewer setup includes a [Royi Text Editor](https://github.com/RoyiAvital/RoyiTextEditor) preset: no additional
  arguments for editing and `--read-only` for viewing.

### Changed

- The file context menu labels **Copy file name** and **Copy file path** are now
  **Copy name** and **Copy path**. Command Center names are unchanged.

### Fixed

- Find Files (fd) summarizes traversal errors as a count and the first message,
  such as `1,500 errors; first: ./locked: Access is denied.`, instead of placing
  up to 64 KiB of raw error output in the status line and results summary.

## [0.17.0] - 2026-10-22

This release focuses on improvements to selection capabilities.  
It imitates teh File Filter in order to add or remove from current 
selection with live preview. It also adds a shortcut to invert selection
and select files with teh same file extension as teh current highlighted
file. 

### Added

- `Ctrl+U` swaps pane locations. **Go to clipboard path** opens one copied path;
  **Go to link target** resolves the highlighted symbolic link or junction on demand.
- Keypad `+` / `-` preview Select/Deselect by pattern in the inline Filter Bar.
  Enter commits; Esc or another command cancels. Keypad `*` inverts visible marks;
  **Select same extension** marks visible files matching the highlighted suffix.
- Command Center synonyms: **Bookmarks**, **Extract archive** and **Preview**.
- Extended status shows available/total space for known local NTFS/ReFS locations,
  using its existing worker. Disabled status adds no free-space work.
- Public `DirectoryPane.get_location_info()` returns immutable
  `LocationInfo(location, access_hint)` with `NATIVE_LOCAL`, `NETWORK` or `UNKNOWN`,
  or `None` without a matching committed listing. The no-I/O hint is provisional
  and depends on native scanner scope; it is not measured speed or an access guarantee.

### Changed

- `Shift+F11` copies all chosen names, one per line. Copy file path stays single-item.
- Duplicate suggests available `name Copy N.ext` names for one file/folder, keeping
  the editable Copy prompt and normal late-conflict handling.
- Select and Deselect coalesce rows in current view order, avoiding fragmented
  Qt selection updates when many matching entries are sorted by another column.

## [0.16.4] - 2026-10-20

### Added

- **Create a duplicate file** (alias **Copy file here**) uses the existing Copy
  command with the active pane's folder as its default destination.
- **Pack here** uses the existing Pack command with the active pane's folder as
  its default archive destination. Both commands are available in the Command
  Center and file context menu; prompts, selection, provider support and operation
  behavior are unchanged.

### Fixed

- Plug-in API: the default `FileSystem.prepare_trash` now moves the item to the
  trash instead of permanently deleting it. This affects third-party file
  systems that implement `move_to_trash` without `prepare_trash`; bundled file
  systems are unchanged.
- **Delete** (`F8` / `Delete`) no longer permanently deletes items in locations
  without a Recycle Bin, such as archive entries, after asking to move them to
  the Recycle Bin. It now refuses and deletes nothing; use **Delete
  permanently** (`Shift+Delete`) instead.

### Documentation

- Fixed the README link to the Robocopy usage guide.

## [0.16.3] - 2026-10-14

### Added

- Batch File Renamer supports `{c}` for a random ASCII letter and `{d}` for a
  random digit. Repeat fields for longer strings. Values stay fixed per file
  during the session, so preview and execution agree; collisions remain blocked.

### Changed

- QuickBoard opens at 900 x 600, with compact numeric columns and more width for
  filename columns. Batch File Renamer's hint line now includes `{c}` and `{d}`.

### Fixed

- Batch File Renamer is now included in frozen builds instead of requiring
  separate installation. It remains an independent public API plug-in. Remove
  any manually installed duplicate when upgrading to a bundled build.
- **Copy file path** now displays the current path-copy shortcut (`F11` by
  default) in its context menu, preserving single-item visibility and existing
  keyboard behavior. A direct custom binding for the action takes precedence.

## [0.16.2] - 2026-10-10

### Added

- Single-item **Copy file name** and **Copy file path** actions in the row
  context menu and Command Center, including folders. `Shift+F11` copies the
  name; both actions are hidden for multiple items. Existing `F11` behavior is unchanged.

## [0.16.1] - 2026-10-10

### Added

- Text editor/viewer setup includes an Ecode preset: `--zen-mode` for editing
  and `--zen-mode --read-only` for viewing.

## [0.16.0] - 2026-10-08

This release integrates Windows' `robocopy` command. [Robocopy](https://en.wikipedia.org/wiki/Robocopy) 
is a _battle tested_ and optimized method to copy large (size and / or number of files) batch of files.

### Added

- Bundled Robocopy plug-in: **Copy with robocopy** and **Move with robocopy**
  use exact selected roots, a destination-only wizard, cancellable native jobs,
  approximate progress and optional Unicode transfer logs with external viewing.
  Native merge, overwrite and Move-skip policies apply, including destination
  link/hard-link effects; normal F5/F6 and pane-refresh scheduling are unchanged.
  Included automatically as a separate public-API plug-in, with no manual installation.

## [0.15.0] - 2026-10-07

This release added a fully feature _Batch File Renamer_ with options to filter and
sort the files coupled with Python's `f string` like syntax.  
The motivation for the plug in is to be a use case for the new `QuickBoard` UI 
element.  
In addition the release reduced greatly the latency to start copying large number
of files.

### Added

- Plug-in API: `fman.ui.show_quick_board` composes one string with a read-only,
  caller-generated typed preview. It preserves the draft on cancellation,
  passes and returns source-to-view row mappings, and bounds background work across
  open and closing dialogs. Callbacks must return `(rows, status)`, with `None`
  displaying no right-hand status. Text edits use a 100 ms trailing debounce;
  Enter flushes it. Supports up to 25,000 rows and 16 columns within the 16 MiB
  preview budget. No caller-supplied owner is required. The frameless
  dialog has a draggable title, uses the QuickTable theme, and shares one footer
  for row counts and preview status. Source-column errors identify the column
  and required flags; retained rows after an error are marked as stale.
- Independent Batch File Renamer plug-in: f-string-style templates with current
  and file dates, visible and whole-folder indices, filename and extension;
  visible-only renaming, collision hints, fresh preflight, progress/cancellation
  and partial reports retained on unexpected errors. Links and junctions are
  rejected before the preview opens; sparse files and cloud placeholders are
  supported. Install separately from `plugins/BatchFileRenamer`.
- Public `fman.fs.rename_no_replace` returns a confirmed `RenameResult` with
  notification warnings separated from mutation failure. Windows local Rename
  uses it and refuses links, junctions and files with multiple hard links;
  backslash-containing local URLs and existing source short-name aliases are
  rejected before mutation. Unformattable
  notification errors retain the confirmed result and use a fallback warning.
  Other providers retain their existing path until they implement it.
- `DirectoryPane.reload(on_done=...)` reports fresh reload completion without
  resetting pane filters. Completion requires a successful scan and settled
  projection; failed scans wait for a successful retry, and navigation/closure
  cancels the callback. Plain `reload()` keeps its original nonblocking refresh path.
- Favorites Manager shows when each favorite was added and last opened, and how
  often Go To opened it. The values are saved in `Favorites.json`;
  `Ctrl+F1`–`Ctrl+F5` sort by Name, Path, Added, Last opened or Opened.
  Favorites saved earlier show empty dates and keep their order.

### Changed

- Copy and Move start cancellable preparation before batch validation. Ordinary
  local files avoid repeated ancestor resolution; directory checks reuse
  task-local identities with conservative provider fallbacks. Overwrite decisions
  and destination creation retain prepare-before-execute ordering.
  Move supports missing destination folders, including nested paths, without
  creating them before preparation succeeds. If destination creation fails,
  the batch stops with one error instead of attempting each dependent transfer.
- Copy and Move: after **Yes to all**, skipped errors are reported once when the
  operation ends, is refused or is canceled, listing the first ten. If preparation
  leaves nothing to transfer, the destination folder is not created.
- Public file selection batches Qt selection updates, avoiding per-file UI stalls
  when restoring large rename results. Explicit-overwrite Move remains unchanged.
- QuickTable initially focuses the first filterable column (column zero if none
  are filterable), and retains the last current column when empty results refill.
- QuickTable tracks visibility by source position, including repeated row objects.
- QuickList: the sort bar is replaced by a footer listing the `Ctrl+F` keys with
  the current sort; a third press of a sort key restores the original order.
  Sort arrows have reserved space, so no text moves. Metadata fields are
  separated by a thin line and dates are no longer cut off; the window is
  frameless like QuickSearch, with the title as a header that moves the window
  when dragged (no `?` button).
- Fuzzy Find (`Ctrl+F` and `Ctrl+Shift+F`) follows the invoking pane's hidden-file
  visibility, pruning hidden directory trees while keeping visible Windows
  dotfiles. The former `SearchFileFuzzy.json` `include_hidden` override is ignored.
- Saved application and plug-in JSON uses two-space indentation and a final
  newline. Formatting is applied on writes; unchanged plug-in settings still
  avoid rewrites.

### Fixed

- Copying to an unavailable drive or network share shows one clear error instead
  of a plug-in error.

### Performance

Local Copy results measured on 2026-10-06, comparing `0.14.0` with the selected
Unreleased implementation (vanilla A). Medians of three runs per case using the
same test harness and warm filesystem caches; lower is better.

- **Flat:** 10,000 ordinary files, each 4 KiB (4,096 bytes), in one folder.
- **Tree:** 1,000 ordinary files, each 8 KiB (8,192 bytes), spread over 360 folders
  in ten top-level branches, with one to six nested levels. All ten branches
  are selected, not 1,000 individual pane rows.

Each run uses Ctrl+A then F5 to copy into an empty destination. Every file's
contents and the resulting folder structure are checked outside the timed work.
First-file and completion times start when the destination is confirmed;
preparation is included, not extra time to add.

| Fixture | Stage         |    0.14.0 | Unreleased |
| ------- | ------------- | --------: | ---------: |
| Flat    | Preparation   | 11,265 ms |     361 ms |
| Flat    | First file    | 21,585 ms |     376 ms |
| Flat    | Copy complete |   92.07 s |    67.27 s |
| Tree    | Preparation   |  31.16 ms |   27.21 ms |
| Tree    | First file    |  56.91 ms |   36.44 ms |
| Tree    | Copy complete |    2.08 s |     1.11 s |

These are retained Copy measurements, not new runs after selecting vanilla A
or Move timings. Both cases run only with `python build.py measure --full`.
See the [saved comparison and limitations](Done/FileOperations001.md#three-way-reference).

### Documentation

- Tools documents QuickView PDF previews, shows the QuickView availability
  notice that rendered empty and names the Command Center shortcut for the
  checksum commands.
- Configuration documents the Theme.css selectors and disabling a shortcut with
  `none`; it no longer lists the ignored Fuzzy Find `include_hidden` setting.
- The API overview attributes `get_chosen_files()` to pane commands. The README
  names the Process Pane command correctly and the Fuzzy Find README has a
  distinct title.

## [0.14.0] - 2026-10-05

This release focuses on user facing features:
 - The `QuickList` UI Element which drives a revised _Favorites Manager_.
 - support for PDF files in `QuickView` mode.

### Added

- QuickView PDF preview with continuous page scrolling, page navigation, Fit
  Page, Fit Width and zoom. A bundled pypdfium2/PDFium helper isolates rendering
  failures and timeouts; page rendering and caching are bounded. Packaging
  verifies the frozen helper's binary pipes and rendered page pixels before
  creating the ZIP.
- Plug-in API: `fman.ui.show_quick_list`, a Qt-free blocking multi-select list.
  Items can carry a metadata line; title, hint and metadata are sortable with
  `Ctrl+F1`…`Ctrl+F10`, and the sort can be saved. `Ctrl+I` inverts and
  `Ctrl+Shift+A` clears the selection. An `on_open` handle (`QuickListHandle`)
  reads its state, replaces items, focuses or closes it. Tab moves between a
  modeless list and the docked Panel.

### Changed

- Favorites Manager uses `show_quick_list` and `show_panel` and no longer
  imports Qt. It shows an `Added` position and sorts by Name, Path or Added with
  `Ctrl+F1`–`Ctrl+F3` instead of the sort drop-down. Enter or Go To opens one
  chosen favorite; the Delete key no longer deletes (use the Delete button).
- QuickTable text and column filters match ASCII text without per-character
  case folding, which makes filtering large result tables faster.

### Removed

- Plug-in API: the Qt widget exports `QuickList`, `Panel`, `IconButton`,
  `TextButton`, `DropDown` and `JsonSettings` were removed from `fman.ui`.
  Migrate to `show_quick_list`, `show_panel` controls and `load_json`/`save_json`.

### Fixed

- Resetting window geometry now keeps the saved placement cleared through
  shutdown, so the next launch uses the default size and position.
- The application could crash with an access violation when exiting, while
  Python tore down PyQt objects. After background threads and exit handlers
  finish, the process now exits without that teardown.

## [0.13.1] - 2026-10-04

This release focuses on performance. Name sort keys are now built in native
code. Refreshing an unchanged folder no longer re-sorts or resets the
table. Large folders load and refresh faster and the UI stays responsive
while they do.
Rendering time is now close to its lower bound. _RoyiFileManager_ should be
competitive with the fastest file managers available for Windows.

### Changed

- Name-column sort keys are built in C (`_fsparser.natural_keys`, same
  extension as the directory parser): 94 ms to 7 ms for 200k short names and
  515 ms to 67 ms for 200k long names, identical ordering (verified against the
  Python `natural_key` over every Unicode code point).
- Refreshing a folder whose contents did not change no longer re-sorts, resets
  the table or drops marks, the rename editor or a drag in progress; cells are
  repainted and the usual completion notifications are still sent.
- The projection worker yields to the UI thread every ~16 ms instead of
  every 4 ms (`sleep(0)` was measured and rejected: it does not reliably hand
  the GIL to the UI thread).
- The row map a projection carries covers only the cursor and marked entries
  the view will restore (full map above eight entries), saving ~14 ms and
  ~10 MB per sort, filter keystroke and refresh of a 200k-row pane.

Results on the _test suite_ (milliseconds, medians of three fresh processes,
native Qt, warm cache):

| Measurement                                           |   0.13.0 |  0.13.1 |   Target |
|-------------------------------------------------------|---------:|--------:|---------:|
| `pane.load.large` first paint (200k, long names)      |      759 | **262** |    < 500 |
| `refresh.large` unchanged refresh, no marks           |     ~356 |     123 |          |
| `refresh.large` unchanged refresh, all marked         |     ~356 |     128 |          |
| `filter.large` substring query paint                  |      137 |     115 |          |
| `filter.large` UI heartbeat gap, typical query        |       11 |      17 |     ≤ 16 |
| `filter.large` UI heartbeat gap, worst query          |       23 |      38 |     ≤ 16 |

### Performance

Results of the performance test suite per version. Run time in [ms], lower is better.

| Test                            |   0.9.0 |   0.9.3 | 0.10.3 | 0.13.0 | 0.13.1 |
|---------------------------------|--------:|--------:|-------:|-------:|-------:|
| Pane Load - Small Folder        |   42.23 |   35.20 |  33.93 |  37.52 |  37.02 |
| Pane Load - Large Folder        | 1001.54 |  964.31 | 958.23 | 758.64 | 266.27 |
| Filter Bar - Small Folder       |    8.96 |    8.69 |   8.79 |  10.88 |   9.77 |
| Filter Bar - Large Folder       |  332.17 |  331.28 | 338.27 | 364.34 | 289.53 |
| Fuzzy Find - Small Folder       |    4.57 |    4.55 |   7.17 |   5.28 |   4.86 |
| Fuzzy Find - Large Folder       |  408.47 |  407.95 | 441.02 | 357.29 | 354.73 |
| Fuzzy Find (Recursive)          |   91.68 |   91.05 |  91.91 |  92.54 |  91.28 |
| QuickView Images - Small Folder |  122.09 |  122.61 | 122.04 | 121.09 | 116.37 |
| QuickView Images - Large Folder |  123.29 |  121.14 | 135.86 | 119.46 | 120.62 |
| QuickView Text - Small Folder   |       - |       - | 133.03 | 129.55 | 132.58 |
| QuickView Text - Large Folder   |       - |       - | 129.47 | 132.35 | 131.50 |
| Selections - Small Folder       |   15.67 |   15.24 |  15.35 |  16.18 |  15.79 |
| Selections - Large Folder       |   88.18 |   87.85 |  88.36 |  89.65 |  87.64 |
| Selections Readback             | 1994.44 | 1974.51 |  73.78 |  69.86 |  65.65 |
| Navigation                      |    7.17 |    7.36 |   7.17 |   7.05 |   6.97 |
| Refresh / Selection             |  581.97 |  592.84 | 585.17 | 355.99 |  67.59 |

[CelebA](https://mmlab.ie.cuhk.edu.hk/projects/CelebA.html) folder with about 200,000 entries. Lower is better.

| Measurement                | Ver. 0.8.0  | Ver. 0.8.1  | Ver. 0.9.0  | Ver. 0.9.2  | Ver. 0.13.0 | Ver. 0.13.1 |
|----------------------------|-------------|-------------|-------------|-------------|-------------|-------------|
| First Populated Pane Paint | 8.949 [s]   | 5.663 [s]   | 0.583 [s]   | 0.506 [s]   | 0.257 [s]   | 0.112 [s]   |
| Metadata Loading Complete  | 17.786 [s]  | 11.498 [s]  | 0.571 [s]   | 0.494 [s]   | 0.244 [s]   | 0.100 [s]   |
| Post Paint Qt Commit Work  | 2.765 [s]   | 1.282 [s]   | 0 [s]       | 0 [s]       | 0 [s]       | 0 [s]       |
| Settled Working Memory     | 771.1 [MiB] | 771.3 [MiB] | 165.6 [MiB] | 167.4 [MiB] | 160.3 [MiB] | 145.5 [MiB] |

> [!NOTE]
> * Version `0.13.1` added native `C` natural sort keys, an unchanged-refresh path without re-sorting or a table reset, a per-projection row map limited to the entries the view restores and a once-per-frame worker yield cadence.
> * Version `0.13.0` added a native `C` directory parser and a validation free snapshot fast path for `NTFS`/`ReFS` folders.
> * Versions `0.10.x` optimized the existing code and remove the slower legacy paths.
> * Version `0.9.x` is the 1st version with the new architecture (_Snapshot Architecture_) which is an order of magnitude faster than `0.8.1`.
> * Version `0.8.1` had an improved version of the `fman` architecture (About 30% faster than `0.8.0`).
> * Version `0.8.0` and earlier versions use the `fman` architecture and performance.

## [0.13.0] - 2026-10-04

This release focuses on performance. It replaces a Python code with native code
for parsing the file system chucked data. It greatly improves the rendering 
time of large folders and the UI responsivity while parsing the data.

### Added

- Native NTFS directory parser (`src/main/c/fsparser.c`, abi3 extension,
  Git LFS binary paired with its source by `src/main/c/fsparser.sha256`):
  the local Windows scanner parses `FileIdExtdDirectoryInfo` batches in C and
  builds the pane snapshot through a validation-free `Listing` reserved for
  that scanner. Post-kernel scan of a 202,603-entry folder drops from 275 ms
  to 22 ms (1M entries: 1419 ms to 122 ms); link follow-up, cancellation
  points and results are identical to the previous Python loop, which is kept
  only as the reference the tests compare against. `build.py test`, `freeze`
  and `package` verify the source/binary pairing and fail on a mismatch.

### Performance

Results on the _test suite_:

| Test                            |   0.9.0 |   0.9.1 |   0.9.2 |   0.9.3 |  0.10.0 |  0.10.1 |  0.10.2 | 0.10.3 | 0.13.0 |
|---------------------------------|--------:|--------:|--------:|--------:|--------:|--------:|--------:|-------:|-------:|
| Pane Load - Small Folder        |   42.23 |   42.78 |   44.66 |   35.20 |   37.20 |   39.10 |   33.25 |  33.93 |  37.52 |
| Pane Load - Large Folder        | 1001.54 | 1014.82 |  978.07 |  964.31 |  956.75 |  971.12 |  975.83 | 958.23 | 758.64 |
| Filter Bar - Small Folder       |    8.96 |    9.21 |    8.70 |    8.69 |    8.84 |    9.28 |    8.80 |   8.79 |  10.88 |
| Filter Bar - Large Folder       |  332.17 |  331.48 |  333.62 |  331.28 |  335.02 |  332.78 |  332.76 | 338.27 | 364.34 |
| Fuzzy Find - Small Folder       |    4.57 |    4.52 |    4.51 |    4.55 |    4.53 |    4.51 |    4.51 |   7.17 |   5.28 |
| Fuzzy Find - Large Folder       |  408.47 |  379.09 |  389.25 |  407.95 |  416.37 |  421.48 |  439.31 | 441.02 | 357.29 |
| Fuzzy Find (Recursive)          |   91.68 |   91.09 |   91.12 |   91.05 |   91.06 |   91.78 |   91.39 |  91.91 |  92.54 |
| QuickView Images - Small Folder |  122.09 |  120.89 |  120.60 |  122.61 |  120.78 |  121.67 |  121.21 | 122.04 | 121.09 |
| QuickView Images - Large Folder |  123.29 |  128.92 |  125.64 |  121.14 |  123.83 |  136.21 |  131.20 | 135.86 | 119.46 |
| QuickView Text - Small Folder   |       - |       - |       - |       - |  132.81 |  132.11 |  133.05 | 133.03 | 129.55 |
| QuickView Text - Large Folder   |       - |       - |       - |       - |  132.65 |  131.57 |  131.73 | 129.47 | 132.35 |
| Selections - Small Folder       |   15.67 |   15.64 |   15.40 |   15.24 |   15.38 |   15.56 |   15.55 |  15.35 |  16.18 |
| Selections - Large Folder       |   88.18 |   88.37 |   88.94 |   87.85 |   87.42 |   87.53 |   87.51 |  88.36 |  89.65 |
| Selections Readback             | 1994.44 | 1987.26 | 1967.05 | 1974.51 | 1946.02 | 1980.19 |   72.84 |  73.78 |  69.86 |
| Navigation                      |    7.17 |    7.20 |    7.17 |    7.36 |    7.15 |    7.14 |    7.06 |   7.17 |   7.05 |
| Refresh / Selection             |  581.97 |  581.73 |  582.82 |  592.84 |  594.40 |  578.61 |  573.50 | 585.17 | 355.99 |

[CelebA](https://mmlab.ie.cuhk.edu.hk/projects/CelebA.html) folder with about 200,000 entries. Lower is better.

| Measurement                | ver. 0.8.0  | ver. 0.8.1  | ver. 0.9.0  | ver. 0.9.2  | ver. 0.13.0 |
|----------------------------|-------------|-------------|-------------|-------------|-------------|
| First Populated Pane Paint | 8.949 [s]   | 5.663 [s]   | 0.583 [s]   | 0.506 [s]   | 0.257 [s]   |
| Metadata Loading Complete  | 17.786 [s]  | 11.498 [s]  | 0.571 [s]   | 0.494 [s]   | 0.244 [s]   |
| Post Paint Qt Commit Work  | 2.765 [s]   | 1.282 [s]   | 0 [s]       | 0 [s]       | 0 [s]       |
| Settled Working Memory     | 771.1 [MiB] | 771.3 [MiB] | 165.6 [MiB] | 167.4 [MiB] | 160.3 [MiB] |

> [!NOTE]
> * Version `0.13.0` added a native `C` directory parser and a validation free snapshot fast path for `NTFS`/`ReFS` folders.
> * Versions `0.10.x` optimized the existing code and remove the slower legacy paths.
> * Version `0.9.x` is the 1st version with the new architecture (_Snapshot Architecture_) which is an order of magnitude faster than `0.8.1`.
> * Version `0.8.1` had an improved version of the `fman` architecture (About 30% faster than `0.8.0`).
> * Version `0.8.0` and earlier versions use the `fman` architecture and performance.

## [0.12.0] - 2026-10-04

This release focuses on the `QuickTable` UI element and defines its API and
rationale. The features that present results in it were revised: _Search Files_,
_Find files with fd_ and _Verify checksum file_.
`QuickTable` lets the user narrow the results with a text filter and a filter per
column.
In _Search Files_, the new **Extended** mode extends
[`ripgrep`](https://github.com/burntsushi/ripgrep) with filtering by date and size.

### Added

- Search Files **Extended** mode (tooltip "Extended metadata mode"): Size and
  Date Modified columns read once per returned file after ripgrep, plus a
  substring/quoted-phrase AND filter over File Path and Snippet. The toggle
  persists as `extended`; off mode is unchanged.
- Typed QuickTable columns via `fman.ui.QuickTableColumn`: text, file/folder
  name, file/folder/entry path, date and numeric kinds with natural,
  chronological and numeric sorting. Date and numeric cells take raw values;
  the host formats them (ISO 8601 dates, `12,345 B` sizes). Missing values sort
  last.
- QuickTable header icons: a sort arrow on the sorted column and a filter funnel
  on filterable columns. The funnel, Alt+Down or **Filter This Column...** opens
  a menu with date/number operators, byte units, Clear Filter, Clear All Filters
  and sort commands.
- `show_quick_table(truncated=...)`: truncated tables show a `truncated` note
  beside the row count.
- Find Files results sort and filter Size and Modified by value.

### Changed

- **Breaking plug-in API:** the results table is now **QuickTable**, a
  buttonless, blocking table for narrowing a static set:
  `show_quick_table(*, columns, rows, pane=None, title='', summary='',
  modal=True, text_filter='fuzzy', base_path=None, truncated=None)`.
  <kbd>Enter</kbd> returns the input positions of the visible rows, Escape
  returns `None`; Ctrl+Enter and double-click Go To. Migration from `show_table`:
  - Rename `show_table` / `TableColumn` / `TableRow` to `show_quick_table` /
    `QuickTableColumn` / `QuickTableRow`.
  - Describe columns with `QuickTableColumn(label, kind)` instead of
    `num_columns`, `columns_header` and the `*_path_column` indices; navigation
    follows the kind. `text_filter` replaces `fuzzy`.
  - Pass `rows` directly (no `get_rows`, row IDs or values); pass raw
    numbers/epoch nanoseconds in Date/Numeric cells. Optional
    `QuickTableRow(targets=...)` supplies absolute navigation paths per column
    when the displayed text differs from the real path (replaces `resolve_path`).
  - Removed: `owner`, `panel`, `TableHandle`/refresh, `TableAction`, `get_menu`,
    `get_background_menu`, `get_details`, `on_activate`, `on_closed`,
    `get_count_text`, `resolve_path` and `close_on_navigate`.
- Search Files, Find Files and Verify checksum file results: Enter closes the
  results; Go To is Ctrl+Enter or double-click.
- Table cells containing tabs, such as indented Search Files snippets, no longer
  render as an ellipsis.
- Verify checksum file shows every retained result in a non-modal table (problems
  only when the display limit is exceeded); the Show all results / Show only
  mismatches menus are gone.
- Find Files and Search Files show the search root and run summary above the
  results.
- QuickTable cell menus always offer the column's Copy action and filter commands.
- Find Files shows Modified as ISO 8601 with the UTC offset.
- Natural name sorting moved to a host helper shared by Core and QuickTable.

### Removed

- The Per pane mode of the Extended Status Bar, whose footers below each pane did
  not match the rest of the interface. Ctrl+S now toggles between Disabled and
  Active pane. A saved `"mode": "dual"` in `Status Bar.json` is invalid and
  falls back to Disabled. The theme selector `.statusbar-pane[active="true"]`
  was removed; themes that use it are ignored for that rule.

### Documentation

- PlugIn.md and UIElements.md document QuickTable: signature, keys, column
  kinds, the filter menu, `text_filter` and truncation status. The Search Files
  README documents Extended mode. Checksum, Find Files and Search Files docs
  describe the results keys; the checksum screenshot shows the results table.
- New Plug-ins documentation page **UI Elements**: the rationale, API and a
  screenshot of QuickSearch, QuickList, QuickTable, Panel and OutputTextBox.
  The screenshot generator captures the element-only images.
- Search and Find documents the results table of Search Files and Find Files:
  keys, sorting, the filter box, column filters and Go To, with a results
  screenshot for each.

## [0.11.0] - 2026-10-03

This release integrates the [Everything search engine](https://www.voidtools.com) for fast indexed file search.  
Together with fuzzy matching, filename search and content search, it gives the application a flexible suite of tools for finding files.

### Added

- Everything Search: Ctrl+E searches explicitly indexed local folders with
  Everything syntax, match highlights, modification dates and sizes. Manage
  Everything database folders opens shared roots in a pane with Name/Path columns,
  filtering, sorting, safe bulk removal and F5/drop additions. It replaces the
  old Remove folder command, retains offline roots and confirms parent replacement.
  Add favorite folders remains a command and imports local favorite folders in one batch without
  changing Favorites. Every folder-list update normalizes paths and removes
  duplicates and covered children. An isolated portable instance starts lazily,
  serializes folder updates and stops when no roots remain. Opening the manager
  does not start Everything or probe its roots. Runtime state stays under UserSettings;
  the user's unnamed Everything instance is untouched.
- Source run, test and freeze commands automatically provision hash-verified
  Everything 1.4.1.1032 x64 portable files. A reviewed redistribution license is
  included in the repository instead of fetched from a mutable URL. Frozen packages include
  both and the plug-in's Python dependencies; packaging verifies the portable
  files without downloading an installer or SDK DLL.

## [0.10.3] - 2026-10-03

This release brings the Files Checksum feature to generate and validate checksum files.

### Added

- Bundled ChecksumFiles plug-in with Generate checksum file and Verify
  checksum file commands, twelve algorithms including native BLAKE3, SHA256 defaults,
  recursive selection handling, staged publication and standalone problem-first
  results. Verification uses the highlighted supported manifest, otherwise the
  first in case-insensitive filename order. Normal application builds include
  its ABI-pinned private BLAKE3 dependency and license; no separate installation
  is needed. Supports navigated junction roots while refusing links below them.
  Results keep the summary above the table; result-row and empty-background
  menus switch between all results and mismatches without a synthetic row.
  See [usage and compatibility](src/main/resources/base/Plugins/ChecksumFiles/README.md).
- Optional `get_background_menu` callback in `fman.ui.show_table` for table-wide
  actions, including empty or fully filtered results. Existing row-menu callbacks
  are unchanged.

### Performance Retest - 2026-10-03

Fresh measurements of every release from `0.9.0` through `0.10.2` and current
application source `cb51127d46b9`. All eight versions used one harness, interpreter,
environment and shared fixtures, with alternating version order and three fresh
processes per workload. All 312 native repetitions and 120 companion search
algorithm measurements passed. These results do not replace earlier tables.

All timings are in milliseconds. Small folders contain 256 files, large folders
200,000 files, and recursive search uses 50,000 files. Each individual case uses
the **median of its three repetitions**, not the minimum or maximum repetition.
The row summaries follow the regular sixteen-row report:

- **Pane Load and QuickView Images:** the case median.
- **Filter Bar and Fuzzy Find:** the largest (slowest) query median.
- **QuickView Text, Selections, Navigation and Refresh / Selection:** the mean
  of their case medians. Refresh / Selection averages 16 case medians.
- **Selections Readback:** the largest (slowest) of ten case medians.

Values use two decimal places; `-` means text preview was unavailable in that
release. All other values, including historical readback, are measured.

| Test                            |   0.9.0 |   0.9.1 |   0.9.2 |   0.9.3 |  0.10.0 |  0.10.1 |  0.10.2 | Unreleased |
|---------------------------------|--------:|--------:|--------:|--------:|--------:|--------:|--------:|-----------:|
| Pane Load - Small Folder        |   42.23 |   42.78 |   44.66 |   35.20 |   37.20 |   39.10 |   33.25 |      33.93 |
| Pane Load - Large Folder        | 1001.54 | 1014.82 |  978.07 |  964.31 |  956.75 |  971.12 |  975.83 |     958.23 |
| Filter Bar - Small Folder       |    8.96 |    9.21 |    8.70 |    8.69 |    8.84 |    9.28 |    8.80 |       8.79 |
| Filter Bar - Large Folder       |  332.17 |  331.48 |  333.62 |  331.28 |  335.02 |  332.78 |  332.76 |     338.27 |
| Fuzzy Find - Small Folder       |    4.57 |    4.52 |    4.51 |    4.55 |    4.53 |    4.51 |    4.51 |       7.17 |
| Fuzzy Find - Large Folder       |  408.47 |  379.09 |  389.25 |  407.95 |  416.37 |  421.48 |  439.31 |     441.02 |
| Fuzzy Find (Recursive)          |   91.68 |   91.09 |   91.12 |   91.05 |   91.06 |   91.78 |   91.39 |      91.91 |
| QuickView Images - Small Folder |  122.09 |  120.89 |  120.60 |  122.61 |  120.78 |  121.67 |  121.21 |     122.04 |
| QuickView Images - Large Folder |  123.29 |  128.92 |  125.64 |  121.14 |  123.83 |  136.21 |  131.20 |     135.86 |
| QuickView Text - Small Folder   |       - |       - |       - |       - |  132.81 |  132.11 |  133.05 |     133.03 |
| QuickView Text - Large Folder   |       - |       - |       - |       - |  132.65 |  131.57 |  131.73 |     129.47 |
| Selections - Small Folder       |   15.67 |   15.64 |   15.40 |   15.24 |   15.38 |   15.56 |   15.55 |      15.35 |
| Selections - Large Folder       |   88.18 |   88.37 |   88.94 |   87.85 |   87.42 |   87.53 |   87.51 |      88.36 |
| Selections Readback             | 1994.44 | 1987.26 | 1967.05 | 1974.51 | 1946.02 | 1980.19 |   72.84 |      73.78 |
| Navigation                      |    7.17 |    7.20 |    7.17 |    7.36 |    7.15 |    7.14 |    7.06 |       7.17 |
| Refresh / Selection             |  581.97 |  581.73 |  582.82 |  592.84 |  594.40 |  578.61 |  573.50 |     585.17 |

Measured on the same development PC with Windows 11 build 26300, Python 3.14.7,
Qt 5.15.15 / PyQt 5.15.11, Balanced power policy, warm filesystem caches and a
1280 x 800 viewport at 1x DPI. Each historical version uses its original
application sources but the currently installed dependencies. QuickView uses
the same v2 fixtures for all releases; only unavailable text cases are omitted.
Local source exports, raw repetitions and immutable records are retained under
`UserSettings/Performance/Retest20261003/`. Harness fingerprint:
`ff0f8831ec3030fac471a10f4db86f2520a711ca5307ffe3d492cd57e4b4983a`.
See [reproduction instructions](DEVELOPMENT.md#historical-performance-retesting).

#### Regression Analysis

- **Refresh / Selection:** the previous approximately 56% increase from `0.9.2`
  to `0.10.2` did not recur: 582.82 versus 573.50 ms in this run. The Windows bulk
  scanner is byte-identical across all eight versions; projection, update and
  Qt commit functions have identical syntax trees. The `0.9.2` natural-sort
  correction predates the apparent increase. The `0.10.1` unknown-identity check
  optimization does not add work to the unchanged-listing fast path, and the
  `0.10.2` readback optimization is outside the refresh timing endpoint.
- **Fuzzy Find:** the full-run medians still differ, so a separate nine-pair,
  alternating, fresh-process `0.9.2`/`0.10.2` UI comparison was run. The slowest
  query measured **355.09 versus 356.48 ms**, a **0.4%** difference; observed
  ranges overlap (351.88-361.03 and 354.59-361.53 ms). All seven queries returned
  equal row counts. These supplementary results are not substituted into the
  full-run table.
- The only substantive matcher rewrite in this range is `0.9.3` (`3f122db`):
  reuse identical name/path normalization and stream ranked candidates into
  the bounded result heap. Scoring and subsequence functions are unchanged.
  A separate nine-pair in-memory comparison measured the difficult no-match
  query at **369.83 versus 370.18 ms** (0.09%); the other two tested queries were
  slightly faster. Ordered results and highlights matched for all seven catalog
  queries over 200,000 entries. No later matcher change explains the large gap.
- **Conclusion:** the earlier large increases are not reproduced as stable
  code-caused regressions. Run conditions substantially affect these timings;
  the specific environmental cause is not established. Three-sample overview
  differences alone are not regression verdicts. Existing duplicate name/path
  scoring remains an optimization opportunity, not an explanation for a newly
  introduced slowdown. No application optimization was applied during this retest.

## [0.10.2] - 2026-10-02

The focus of this release is an optimization of selections and solving few edge cases bugs.

This release speeds up retrieval of the selected file and metadata list. Readback now has a
dedicated measurement, separate from selection responsiveness.

| Test                            | Version: `0.9.0` | Version: `0.9.2` | Version: `0.10.1` | Version: `0.10.2` |
|---------------------------------|------------------|------------------|-------------------|-------------------|
| Pane Load - Small Folder        | 44.14 [ms]       | 42.37 [ms]       | 37.26 [ms]        | 33.54 [ms]        |
| Pane Load - Large Folder        | 1030.26 [ms]     | 983.77 [ms]      | 998.90 [ms]       | 985.29 [ms]       |
| Filter Bar - Small Folder       | 9.72 [ms]        | 10.08 [ms]       | 9.34 [ms]         | 9.05 [ms]         |
| Filter Bar - Large Folder       | 332.28 [ms]      | 328.40 [ms]      | 329.17 [ms]       | 330.71 [ms]       |
| Fuzzy Find - Small Folder       | 4.67 [ms]        | 4.82 [ms]        | 4.60 [ms]         | 4.66 [ms]         |
| Fuzzy Find - Large Folder       | 350.86 [ms]      | 349.39 [ms]      | 425.89 [ms]       | 463.02 [ms]       |
| Fuzzy Find (Recursive)          | 89.82 [ms]       | 89.72 [ms]       | 90.21 [ms]        | 90.15 [ms]        |
| QuickView Images - Small Folder | 109.73 [ms]      | 111.81 [ms]      | 118.97 [ms]       | 121.36 [ms]       |
| QuickView Images - Large Folder | 118.74 [ms]      | 115.70 [ms]      | 120.15 [ms]       | 120.92 [ms]       |
| QuickView Text - Small Folder   | -                | -                | -                 | 128.44 [ms]       |
| QuickView Text - Large Folder   | -                | -                | -                 | 128.44 [ms]       |
| Selections - Small Folder       | -                | -                | 15.12 [ms]        | 15.73 [ms]        |
| Selections - Large Folder       | -                | -                | 97.87 [ms]        | 86.39 [ms]        |
| Selections Readback             | ~2481.61 [ms]    | ~2481.61 [ms]    | 2481.61 [ms]      | 67.65 [ms]        |
| Navigation                      | 6.79 [ms]        | 6.80 [ms]        | 6.86 [ms]         | 7.40 [ms]         |
| Refresh / Selection             | 482.95 [ms]      | 471.10 [ms]      | 739.78 [ms]       | 733.36 [ms]       |

Versions `0.10.1` and earlier use the unoptimized readback implementation.
`~` marks estimates based on the `0.10.1` baseline, not measured results;
`-` marks unavailable results. Benchmark definitions and fixtures changed between
runs, limiting direct comparisons.
See [measurement details](Done/CodeReview006.md#expanded-regular-report-and-grouping-2026-10-02).

### Changed

- Reduced Qt overhead when retrieving selected file lists, preserving selection
  membership and ordering without changing selection commands.
  A same-environment, same-harness comparison reduced readback of 200,000 selected
  files from **2,481.61 ms to 67.65 ms** (97.3% less time, about **36x** faster).
  Both medians use three samples. See [readback results](Done/CodeReview006.md).

- Simplified clipboard, Explorer and Recycle Bin command handling without changing
  their existing behavior.

### Fixed

- QuickView's Find field now forwards modified Enter shortcuts such as Alt+Enter
  (Properties) to the source pane, while preserving local Find and text editing.
- Compare directories now reports selected visible differences, distinguishes
  unselectable differences from matching names, and keeps exact-name comparison.
- Packing multiple entries at a drive root suggests `C.zip` instead of `C:.zip`;
  nameless roots use `archive.zip`, and trailing separators preserve folder names.
- Delete continuation prompts now use the task dialog, preventing automatic
  progress popups over the question and setting an explicit Yes default.

## [0.10.1] - 2026-10-01

This version focuses on code cleanup, removing unused features inherited from
`fman` and remaining non Windows support. The codebase is focused and easier 
to understand and maintain.

### Removed

- Removed unused macOS/Linux runtime branches and bundled settings; the application
  remains Windows-only, with archive URLs and network-drive support preserved.
- Removed the GitHub plug-in installer and installation-revision hints. Existing
  plug-ins still load; manual installation uses `UserSettings/Plugins/Third-party/<PluginName>/`.
- Removed telemetry/event history. Retained tours use bounded, session-only state.
- Removed legacy Column `get_str`/`get_sort_value` methods and the bundled columns'
  filesystem constructor arguments. Plug-ins must implement snapshot `text` and
  `keys`; there is no compatibility shim. See [Column migration](PlugIn.md#columns).

### Changed

- Renamed **Show processes** to **Show OS' processes** in Command Center;
  the `show_processes` command ID is unchanged.
- Reduced unknown-identity checking overhead when reconciling changed directory
  listings.
- Arrow-key suggestions now offer local bindings for parent navigation, opening
  files/directories, and pane switching. Removed the unused "Other" feedback field.
- Drive-label lookup now belongs to the filesystem scanner instead of the
  column. Removed the obsolete update statement from Zen.
- Optional date edits commit on Enter, focus loss or a panel action, allowing
  minimum-boundary dates regardless of today's date and preventing stale Search
  values. Valid pending bounds update Search availability before commit.
  Form labels realign when their font changes.

### Documentation

- Documented manual plug-in installation and the snapshot Column migration;
  corrected F2/F12 shortcut notes and the portable Core location.

## [0.10.0] - 2026-09-26

This release focuses on extending the QuickView mode to support text based files.

### Added

- QuickView now previews plain text, Markdown and common source-code languages
  in one read-only text widget, with syntax highlighting, Markdown Source mode,
  selection/copy and local Find. Text reads are bounded to 2 MiB and formatting
  to 512 KiB; larger content remains plain with explicit limits and encoding warnings.
  Markdown resources and automatic link navigation are blocked. Existing image
  preview and source-pane commands are preserved; no new settings or helper process.

## [0.9.3] - 2026-09-25

This release focuses on targeted optimizations that reduce redundant work and temporary memory use.

### Changed

- Reduced redundant pane column sizing, icon-key calculation and status
  completeness checks.
- Find reuses identical name/path normalization and streams ranked candidates
  into bounded top-result selection without changing results or highlights.
- Command Center avoids repeated lowercase conversions while keeping command
  visibility, aliases and shortcuts live on each suggestion pass.

#### Performance Report

Local before/after component probes for the responsiveness changes, not a rerun
of the full performance suite:

| Measurement                                    | Before   | After    | Change                  |
| ---------------------------------------------- | -------: | -------: | ----------------------- |
| Find preparation, 20,000 entries               | 44.53 ms | 24.91 ms | 44.1% less time         |
| Ordinary ranked query, 20,000 entries          | 36.98 ms | 36.70 ms | Essentially unchanged   |
| Extended ranked query, 20,000 entries          | 47.79 ms | 47.71 ms | Essentially unchanged   |
| Peak ordinary-query allocation, 20,000 entries | 2.745 MB | 26 KB    | 99.1% less              |
| No-match query, 20,000 entries                 | 15.13 ms | 15.36 ms | 0.23 ms slower          |
| Native resize/paint cycle, three window sizes  | 33.34 ms | 33.42 ms | No measured improvement |

Matcher timings are medians from nine batches of three calls, alternating
before/after order; memory is peak traced allocation. The native cycle measures
warm resizing/painting with cached icon fallbacks. Small, 100-entry ranked
searches added approximately 0.02 ms and 10 KB of overhead. These results do not
establish faster overall folder loading or directory-size sorting.
See [measurement details](Done/CodeReview004.md#baseline-and-cost-probes).

## [0.9.2] - 2026-09-25

This release is mainly focused on solving edge cases, improve data safety and optimize performance.

### Fixed

- File operations no longer traverse junction targets during deletion or merge
  through source or destination directory links in Copy and Move.
  Same-file/hardlink copies are refused before writing,
  and failed deletes no longer emit success notifications.
- Regular copies stage output before publication. Windows overwrites preserve
  destination DACLs and named streams, retain recovery data on partial replacement
  failure, support read-only sources and missing identity metadata, and refuse
  linked or known-hardlinked overwrite targets. Compact, extended Windows staging
  paths avoid adding legacy path-length restrictions to deep destinations. Local-to-archive
  Move is disabled; use Copy, verify the archive, then delete originals explicitly.
- Session/dialog saves publish atomically and refuse linked settings files.
  Failed session saves report once instead of silently losing state.
  Temporary command targets are isolated between threads and restored after errors;
  file comparison captures context-menu targets before dispatching to Qt.
- Worker/process startup failures release capacity and clean up launched children;
  queued jobs report startup failure once. Icon and preference workers can retry
  on a later request. Skipped merges remain
  cancellable, and unreadable status totals are marked incomplete.
- Expected folder-access failures recover through normal navigation, including
  QuickView refreshes. UTF-8/BOM configuration works across settings, plug-in
  components and the shortcut list.
- Natural sorting handles long numeric runs and Unicode decimal digits. Go To
  retains offline history without background existence probes, and failed directory
  comparisons leave both selections unchanged.

### Changed

- Resource cache hits avoid allocation; status snapshots join each URL once;
  unchanged sort preferences no longer trigger disk writes.
- Replaced the stale public `FMAN_VERSION` compatibility value with
  `APP_VERSION`, backed by the RoyiFileManager product version. Session state
  now writes `app_version` while migrating the legacy `fman_version` key.
- The About dialog now shows the product version, a provisional plug-in API
  version of `0.0.0` and clickable project and documentation links.
- Removed obsolete pre new architecture snapshot row loading, unused internal helpers and
  unreachable shortcut suggestion branches, preserving current plug-in contracts.
- Application identity, build/release names, screenshot discovery and generated
  documentation now derive from `app_name` in `src/build/settings/base.json`.
  Custom names are validated; portable settings and compatibility identifiers
  remain unchanged. The packaging specification is now `application.spec`.

### Documentation

- Added documentation to more tools: Favorites, Directory Size, File Hash and
  Process Pane, each with a generated screenshot.
- Added an Archives page covering browsing, Pack, Unpack and archive transfers.
- Renamed the **Main Tools** page to **Tools**.
- Completed the keyboard shortcut reference with find/search, clipboard,
  Go To and drive-root shortcuts, using Command Center names.
- The plug-in UI guide links now point to the
  [UI extension reference](PlugIn.md#ui-extension) instead of a pending plan.
- Added a Troubleshooting section to [DEVELOPMENT.md](DEVELOPMENT.md) and
  removed its broken `UPSTREAM.md` link.

#### Performance Report

The new architecture is the baseline for the performance suite.

| Test                      	| Run Time (ms) 	|
|---------------------------	|---------------	|
| Pane Load - Small Folder  	| 42.37          	|
| Pane Load - Large Folder  	| 983.77         	|
| Filter Bar - Small Folder 	| 10.08          	|
| Filter Bar - Large Folder 	| 328.40         	|
| Fuzzy Find - Small Folder 	| 4.82           	|
| Fuzzy Find - Large Folder 	| 349.39         	|
| Fuzzy Find (Recursive)     	| 89.72          	|
| QuickView - Small Folder  	| 111.81         	|
| QuickView - Large Folder  	| 115.70         	|
| Navigation                	| 6.80           	|
| Refresh / Selection       	| 471.10         	|

The results were measured on the main development PC:
 - CPU: AMD64 Family 26 Model 68 Stepping 0, AuthenticAMD.
 - Memory (RAM): 93.60 [GiB].
 - OS: Windows-11-10.0.26200-SP0.
 - Machine ID: `352fff5e51b22dfd`.
 - Python: 3.14.7 | Packaged by conda-forge | (main, Sep 2 2026, 21:12:42) [MSC v.1944 64 bit (AMD64)].
 - Qt / PyQt: 5.15.15 / 5.15.11.
 - Viewport: 1280 x 800 / 1x DPI.

## [0.9.1] - 2026-09-22

### Added

- QuickView's **Copy Image** button copies the loaded full-resolution still image
  to the clipboard without changing normal file-copy shortcuts.

## [0.9.0] - 2026-09-22

Probably the biggest change since the project started.  
The whole architecture of the _File Manager_ is replaced with the _Snapshot Architecture_.  
The new architecture make the application far more responsive and being able to handle large folders with ease.  
Internal testing on folders with more than 200,000 files showed almost instant rendering.
Performance should be on par with high performance _File Managers_ (Total Commander / RF Commander / Double Commander).

### API Compatibility

The current version breaks the `fman 1.7.5` filesystem, column and pane filter
extension contracts. Providers must implement `scan(path, check_canceled)`;
columns must implement `text(listing, index)` and `keys(listing, ascending)`;
custom pane filters must capture a snapshot predicate.  
Commands, URL-based file operations, settings and Task signatures
remain unchanged. See [migration contracts](PlugIn.md#filesystems-and-columns).

Later version will have dedicated guide for 3rd party Plug In's.

### Added

- Dedicated, demand-only performance tests with a commented YAML catalog,
  stable test/query IDs and immutable per-run JSON records attributed to the
  application version, source, harness, dependencies and machine configuration.
  New records retain per-metric statistics and sample counts instead of raw
  observations, without reducing repetitions. Older records remain readable.
  Comparisons reject incompatible fixtures, definitions and environments.
  Run them with `python build.py measure`, separately from `python build.py test`;
  the full suite updates its `X.Y.Z` or `Unreleased` result and opens an offline
  HTML report. History survives `clean`, and failed runs preserve successful
  version results. Eleven overview rows include aggregated Navigation and
  Refresh / Selection latency;
  previous-version comparisons, charts and detailed timings expose regressions.
- Reproducible synthetic 256-file and 200,000-file folders and a 50,000-file
  recursive tree replace the private CelebA dependency for new benchmarks.
  Fixtures include challenging names, valid PNG/JPEG/BMP images, fixed metadata
  and content-hash validation. Historical CelebA timings remain historical.
- Native Filter Bar, Fuzzy Find, recursive Find and small/large-folder QuickView
  workloads record runtime, completed paints, active event-loop stalls and
  memory. QuickView checks pixels, rapid navigation, controls, error states and
  cleanup. Page Up/Down, Home/End and simulated wheel scrolling have separate
  movement/paint latency measurements with QuickView off and on. Heavy speed
  tests are outside regular correctness verification; CPU profiles run separately.

### Changed

- Replaced per-row incremental pane loading with immutable snapshots and one
  virtual model for all bundled providers. Local NTFS/ReFS enumeration captures
  full 128-bit identities and display metadata in bulk; provider-specific scans
  support archives, drives, network roots and processes. Refresh rejects stale
  results and keeps operation-time metadata checks separate from display data.
  Unreadable link targets retain their own entry metadata. Traversal clients use
  lightweight name enumeration without populating a redundant attributes cache.
  Unchanged refreshes with verified identities avoid a full identity-remapping
  dictionary. Windows no-op OS watching skips Qt dispatch while retaining
  application notifications and scan-to-watch handoff.
- Filter Bar projections run off the Qt thread with existing substring/glob
  semantics. `Ctrl+F` retains the Quicksearch dialog and fuzzy/`fzf` matching,
  using the current pane snapshot for indexing when possible. Enter accepts a
  result; Escape cancels without changing the pane's filter, marks or columns.
- Icons and formatted cell text load lazily through bounded caches. Marked
  selection no longer makes the unhighlighted header inspect every selected cell
  during painting. External metadata delivery repaints without resetting the pane
  when the active sort depends only on the snapshot.

#### Performance Report

The new architecture is the baseline for the performance suite.

| Test                      	| Run Time (ms) 	|
|---------------------------	|---------------	|
| Pane Load - Small Folder  	| 44.14         	|
| Pane Load - Large Folder  	| 1030.26       	|
| Filter Bar - Small Folder 	| 9.72          	|
| Filter Bar - Large Folder 	| 332.28        	|
| Fuzzy Find - Small Folder 	| 4.67          	|
| Fuzzy Find - Large Folder 	| 350.86        	|
| Fuzzy Find (Recursive)     	| 89.82         	|
| QuickView - Small Folder  	| 109.73        	|
| QuickView - Large Folder  	| 118.74        	|
| Navigation                	| 6.79          	|
| Refresh / Selection       	| 482.95        	|

The results were measured on the main development PC:
 - CPU: AMD64 Family 26 Model 68 Stepping 0, AuthenticAMD.
 - Memory (RAM): 93.60.
 - OS: Windows-11-10.0.26200-SP0.
 - Machine ID: `352fff5e51b22dfd`.
 - Python: 3.14.7 | Packaged by conda-forge | (main, Sep 2 2026, 21:12:42) [MSC v.1944 64 bit (AMD64)].
 - Qt / PyQt: 5.15.15 / 5.15.11.
 - Viewport: 1280 x 800 / 1x DPI.

Earlier `Unreleased` snapshot, measured on 2026-09-21 with `python build.py measure`.
Windows/NTFS, warm caches, three fresh-process runs per test. Small folders contain
256 files; large folders contain 200,000 files; recursive search uses 50,000 files.

Pane Load and QuickView report median time to first populated paint and first
preview paint, respectively. Search rows report the slowest query's median time
to paint. Navigation is the mean of 28 action medians covering Page Up/Down,
Home/End and wheel scrolling across both folder sizes, with QuickView off/on.
These are observed interaction timings, not total benchmark execution times.

Refresh / Selection is the mean of 16 unchanged-refresh case medians: eight
selection patterns in both folder sizes, three fresh-process repetitions each.
Patterns cover no marks, first/middle/last single marks, a 10% middle block,
100 scattered marks, all except the cursor, and all entries. Timing starts after
selection setup and ends after the new snapshot paints; snapshot data, row order,
marks, cursor and scroll must be preserved. Its value uses the extended-suite run;
the other rows retain their earlier same-day measurements. Detailed timings and
cumulative process peak memory are available in the HTML report.
The Fuzzy Find rows predate restoration of the Quicksearch dialog and do not
measure its current performance.

#### Performance Compared With 0.8.1

Three alternating fresh-process pairs per folder on Windows, warm OS caches,
hidden filtering enabled, QuickView and extended status disabled. Baseline:
the pre-change application from commit `56e840a`, extracted only by the benchmark.
All 24 runs passed ordered row/text parity and settings-isolation checks.

**CelebA Folder - 202,603 Entries**

| Measurement                     	| Version `0.8.1` 	| Snapshot Architecture   	| Time Reduction 	|
|---------------------------------	|-----------------	|-------------------------	|----------------	|
| First Populated Pane Paint      	| 5.663 s         	| 0.583 s                 	| 89.7%          	|
| Metadata Loading Complete       	| 11.498 s        	| 0.571 s                 	| 95.0%          	|
| Total Post Paint Qt Commit Work 	| 1.511 s         	| 0 s                     	| 100%           	|

Metadata is ready before first paint, with no loading tail. Settled working set
fell from **771.3 MiB to 165.6 MiB** (78.5%). System32 first paint fell from
219 ms to 54 ms; WinSxS (24,315 entries) from 863 ms to 219 ms; C: root from
86 ms to 32 ms. These are directory-loading measurements, not application-startup
or cold-storage guarantees.

Heavy interaction remains a performance limitation: a separate 202,603-entry
full-candidate Find/sort/refresh run peaked at 285 MiB, and selected-all sorting
had 36 ms arrow-to-paint p95. Initial loading gains do not establish uniformly
frame-budget interaction. Reproduction and known limits are recorded in
[FSPaneArch001](Done/FSPaneArch001.md); further investigations are tracked in
[FSPaneArch002](Done/FSPaneArch002.md).

### Fixed

- Closing the Search files or Find files with fd panel with Escape returns
  keyboard focus to the last active pane after panel cleanup.
- Archive panes include deeply implied directories even when the archive has
  no explicit parent-directory records.

## [0.8.1] - 2026-09-21

API compatibility: Preserves the public `fman` plug-in API signatures from fman
1.7.5. `load_json` and `save_json` now merge nested dictionaries to preserve
inherited settings; override individual entries rather than relying on `{}` or
omitted nested keys to clear defaults. Deleting inherited nested keys on save
raises `ValueError`.

### Changed

- Reuse ordinary Windows directory entries' hidden attributes to reduce repeated
  pane visibility checks, with parent-node reuse to avoid repeated full-path cache
  traversal. Roots, UNC paths and reparse entries retain Qt fallback;
  full file metadata and operation semantics are unchanged. Refresh with `Ctrl+R`
  after external hidden-attribute changes.

#### Performance Compared With 0.8.0

Windows reference folder with 202,603 entries; medians of three alternating
fresh-process pairs, warm OS caches, hidden filtering enabled, QuickView and
extended status disabled. The benchmark reconstructs the 0.8.0 listing path;
these are folder-loading measurements, not packaged-application startup times.

**CelebA Folder - ~200,000 Files**

| Measurement                     	| Version `0.8.0` 	| This Version 	| Time Reduction 	|
|---------------------------------	|-----------------	|--------------	|----------------	|
| First Populated Pane Paint      	| 8.949 s         	| 5.823 s      	| 34.9%          	|
| Metadata Loading Complete       	| 17.786 s        	| 11.873 s     	| 33.2%          	|
| Total Post Paint Qt Commit Work 	| 2.765 s         	| 1.282 s      	| 53.7%          	|

This adds to previous improvements over the original code.  
In future version whole architecture is to be replaced to bring even greater gains.

### Fixed

- Ported upstream [f3e48d2](https://github.com/mherrmann/fman/commit/f3e48d23308689c4d3ffc90753a73bf6bb24a55b):
  nested plug-in settings merge recursively, so added archive handlers retain
  built-in formats; saves write only changed nested keys.

## [0.8.0] - 2026-09-21

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Windows image **QuickView** (`Ctrl+Q`): cursor-following JPEG/PNG/BMP preview
  over the opposite pane, without replacing its layout or directory state.
  Tab focuses the preview; Fit, physical-pixel 100%, zoom, pan, EXIF orientation
  and transparency are supported. Loading is bounded and asynchronous, with
  stale-result rejection, inline errors and limits of 128 MP / 65,536 pixels per
  edge / 64 MiB encoded. Starts off and remembers explicit Fit/100% preferences.

### Changed

- Replaced the unmaintained `tinycss` theme parser with `tinycss2`, removing its
  Python 3.14 syntax warning while preserving application styling. Invalid
  themes retain file/line/column diagnostics with updated parser reason text.

### Fixed

- Avoid recalculating every file-list row height on metadata updates in large
  folders, preventing repeated UI stalls and delayed image previews. Uniform
  row heights still follow font and theme changes.
- Qt tests now use a nonblocking completion notification to avoid a deadlock when 
  the event loop exits before worker cleanup.

## [0.7.1] - 2026-09-20

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Independent **Set file comparator** / **Set folder comparator** wizards with
  [Meld](https://meldmerge.org), [Beyond Compare](https://www.scootersoftware.com), [WinMerge](https://github.com/winmerge/winmerge), [SmartSynchronize](https://www.syntevo.com/smartsynchronize) and manual configuration.
  **Compare files** uses an active-pane marked pair or one file per pane;
  **Compare folders** uses the two current folders. Launches are fire-and-forget,
  with no default shortcuts, shell, automatic merge or synchronization.

### Fixed

- Find Files cancellation reports **Stopped**, not **Error**, when terminating fd
  leaves a partial output record. Completed matches remain available.
- Find Files result counts use **entries** rather than **files**, including for
  folder and link results.

## [0.7.0] - 2026-09-20

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- **Find files with fd** (`Shift+F7`): compact docked name search with case,
  extension, exclusion, date, exact size, type and traversal controls, grouped
  with dividers and equal-height inputs. Blank optional bounds are inactive;
  subfolder search uses a single recursive toggle. Optional
  search limits are independent of bounded result storage; searches are
  uncapped by default and count every match. Results support filtering, Go To
  and Copy Path.
- Additive provisional `fman.ui` dropdown, clearable date/integer Panel fields, section dividers,
  mixed file/folder Table paths and customizable filtered count text.
- [EmEditor](https://www.emeditor.com) preset in **Set text editor** and **Set text viewer**, using
  `-nr -sp` for editing and `-nr -sp -r` for viewing.

### Changed

- Named `Ctrl+F` and `Ctrl+Shift+F` **Find files in current folder** and
  **Find files recursively**, with **Toggle find result metadata** for their
  optional details. The fd panel remains **Find files with fd**; only the
  ripgrep panel is **Search files**. Shortcuts, command IDs and settings are unchanged.
- Enforced a 960 x 600 logical-pixel minimum application window size. The
  default size remains 1280 x 800.
- Renamed the Favorites command to **Open favorites manager**, retaining
  **Favorites Manager**, **Favorites**, and **Show favorites** as search aliases.
  `Ctrl+B` and the `show_favorites` command identifier are unchanged.
- Standardized Command Center capitalization for **Sync pane location** and
  **Reset window geometry**; command identifiers and behavior are unchanged.
- Removed the trailing ellipsis from **Calculate file hash by** in the Command Center.
- Renamed **Search File Content** to **Search files** (`Alt+F7`), including the
  results title, `SearchFiles` plug-in, `search_files` command and settings file.
  Existing `search_file_content` bindings and preferences remain supported;
  filename and content matching behavior is unchanged.
- File creation commands are now named **New file** (`Ctrl+N`, create only)
  and **Edit new file** (`Shift+F4`, create and open in the editor).
  Command identifiers and shortcut behavior are unchanged.

## [0.6.4] - 2026-09-19

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Changed

- [CudaText](https://github.com/Alexey-T/CudaText) presets now use `-n -ns -nh` for editing and `-r -n -ns -nh` for
  viewing. Select the preset again in **Set text editor** or **Set text viewer**
  to update an existing configuration.

## [0.6.3] - 2026-09-18

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Changed

- Added [Notepad 4](https://github.com/zufuliu/notepad4) built in preset in **Set text editor** and **Set text viewer**, using `-ns`
  for editing and `-ro -ns` for viewing.
- [Notepad++](https://github.com/notepad-plus-plus/notepad-plus-plus) presets now use `-multiInst -nosession -notabbar` for editing and
  `-multiInst -nosession -notabbar -ro` for viewing. Select the preset again in
  **Set text editor** or **Set text viewer** to update an existing configuration.

## [0.6.2] - 2026-09-18

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Notepad 4 preset in **Set text editor** and **Set text viewer**, using `-ns`
  for editing and `-ro -ns` for viewing.

## [0.6.1] - 2026-09-18

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Optional modified date and size beneath fuzzy file-search results. Use
  **Toggle search result metadata** in the Command Center to save the preference,
  or override it per search with `metadata`. Empty files display `0 B`; missing
  metadata retains a blank second line. Metadata indexing supports cancellation
  and discards results after pane navigation or closure.

## [0.6.0] - 2026-09-18

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- ProcessPane plug-in: a flat Windows process list with Name/PID columns,
  filtering, manual refresh and single-process F8 termination after a default-No
  confirmation. Uses current Windows permissions, validates process identity,
  refuses critical/self targets, and leaves ordinary file deletion unchanged.
- Fuzzy file search (`Ctrl+F` / `Ctrl+Shift+F`) supports `fzf` extended query
  operators: exact terms, path anchors, negation, inverse fuzzy matching,
  word boundaries, adjacent-term OR and escaped spaces. Matching text is
  highlighted, including Unicode filenames. Ordinary fuzzy ranking and
  regular mode are preserved; `fzf` is not a runtime dependency.

## [0.5.1] - 2026-09-17

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Support for setting external text viewer editor.  
  Using <kbd>F3</kbd> for viewing the current file and <kbd>F4</kbd> for editing.
- Added 2 wizards in Command Center: **Set text viewer** / **Set text editor** to set user defined viewer / editor.
  The wizard allows setting command line parameters to launch the viewer / editor.  
  Built in settings for Read Only mode for [`CudaText`](https://github.com/Alexey-T/CudaText) and [Notepad++`](https://github.com/notepad-plus-plus/notepad-plus-plus).

### Fixed

- `About` shows the RoyiFileManager product version from
  `src/build/settings/base.json` instead of the fman plug-in API level, which it
  now lists separately. Removed an unused hard-coded version copy from
  `fbs_runtime`.

## [0.5.0] - 2026-09-17

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Pane filters (Files Filter) support `?`, bracket classes, leading `^` / trailing `$`
  anchors, leading `!` negation and backslash escapes, while retaining
  case-insensitive substring matching. Bounded segment matching avoids
  exponential wildcard backtracking; queries are limited to 255 characters.
  The active pane shows live matched/total counts in the existing status bar,
  including after loading, file changes and navigation. Space remains selection.
- Search File Content lists files by name when Content Pattern is empty, using
  Glob, Literal or RegEx with the existing recursion, limits and Stop controls.
  Binary and empty files are included without content reads; results and progress
  report files, with empty snippets and path-only details.

### Fixed

- Content Glob matches anywhere in a line and highlights the matched text;
  outer stars no longer widen the highlight. Wildcard-only patterns still match
  whole lines, including blank lines.
- Closing a Table after successful navigation leaves the target file current in
  the focused pane. Ordinary close restores panel focus after its callback
  re-enables controls, without targeting disposed or replaced panels/Tables.
- TextField labels show their input tooltips, and Search File Content's field
  and mode tooltips explain the matching rules.

## [0.4.4] - 2026-09-17

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Optional directory totals in Core's existing `Size` column in both local
  panes, with incremental background calculation and unchanged file sizes.
  Toggle through the Command Center or `Ctrl+Shift+D`, with a persisted
  setting and brief On/Off notification. `Ctrl+F4` sorts by directory size;
  `Ctrl+Shift+Enter` calculates chosen directories independently, showing a
  calculating message and then the result in the status bar without a dialog.
  A newer request cancels and replaces the previous one.
  Scans skip links/junctions, mark partial totals and recompute without a
  cross-location cache; navigation and toggle-off do not wait for recursive work.
  The configurable limit defaults to 10,000,000 files per directory root, with
  `0` allowing unlimited progressive calculation; directories do not consume it.

### Fixed

- Restore non-stretching column widths by name across optional-column changes
  and restarts, while retaining compatibility with legacy session widths.
- Ignore queued pane-reload results after model shutdown, preventing updates
  to a deleted Qt model during teardown.

## [0.4.3] - 2026-09-16

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- `Unpack archive` extracts one local archive into a new suffix-free folder in
  the invoking pane, with existing progress/Cancel and no destination chooser.
  Existing or late-created output is never replaced. Exact-source and filename
  checks reject misidentified archives and colliding or rewritten names without
  modifying the source. Extraction reads the source directly, with no snapshot
  copy or post-extraction tree scan; temporary space holds extracted contents only.

## [0.4.2] - 2026-09-16

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Changed

- Archive extraction reports 7-Zip progress, supports cancellation during quiet
  process phases, and cleans staged output after process teardown.
- Moving out of or between archives verifies copied contents before source
  deletion. Cross-archive Move verifies by re-extracting the destination;
  additional hashing and I/O prioritize correctness over speed. Cancellation
  waits for active archive updates to finish.

### Fixed

- Failed, canceled, or warning-producing extraction cannot trigger dependent
  source deletion. Source-update failure retains copied output and stops the
  operation, including after a prior Continue-all choice.
- Archive-to-archive Move no longer deletes the source before destination
  packing succeeds. Detected source changes and same-file archive aliases stop
  the transfer before deletion.
- Windows directory publication refuses late destination conflicts and emits
  filesystem notifications only after success.
- Builds retry transient HTTP failures when downloading the pinned 7-Zip
  tools, with bounded backoff and unchanged SHA-256 verification.

## [0.4.1] - 2026-09-16

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- The Command Palette pins its three most recent matching commands, marked
  `Recent` beside their shortcuts. Palette only history is shared across panes
  and saved on exit, retaining unsaved entries through plug-in reloads.
- Added opt-in `load_json(..., preserve_on_reload=True)` for session-owned JSON
  data. Existing calls and ordinary settings reload behavior remain unchanged.

### Changed

- Search File Content uses scalable half filled square pane indicators matching
  the original StatusBarExtended symbols.

## [0.4.0] - 2026-09-14

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Added Search File Content on <kbd>Alt</kbd>+<kbd>F7</kbd>, based on [`ripgrep`](https://github.com/burntsushi/ripgrep).  
  File name and content patterns support Literal, Glob and RegEx modes.
- Added a table UI component (`fman.ui.show_table`).  
  Displays multi column data with optional file path and folder path actions.
- Added a docked panel UI component (`fman.ui.show_panel`) for plug in forms,
  with text fields, icon controls and status feedback.
- Added disposable `DirectoryPane.on_path_changed` subscriptions for pane bound
  tools, delivered on the UI thread without polling.

### Changed

- Shared fuzzy matching now prefers contiguous matches, so a query such as
  `cmd` highlights the whole extension in `CudaText.cmd` instead of an earlier `C`.

### Fixed

- Fixed a test suite timing issue that could produce a misleading
  permission error traceback during successful test runs.

## [0.3.1] - 2026-09-13

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Added Calculate File Hash on `Ctrl+H` and an algorithm picker command, with
  cancellable local file hashing and concurrent-change detection. Both show
  centered results with the file path as the window title and the hash algorithm
  beside Copy. Calculate File Hash By selects the algorithm in QuickSearch;
  neither command opens a docked Panel.
- Added public `fman.ui.OutputTextBox`: selectable read only output with a
  top left copy icon, optional adjacent title, Return / Enter copy all and normal
  selected text copying.

### Fixed

- Startup status messages now use the application version from the build
  settings instead of the upstream fman API version.

## [0.3.0] - 2026-09-13

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Added a vector `SVG` icon matching the current bitmap icon.
- Added reusable `fman.ui` components: an embeddable QuickList, a compact bottom
  panel, icon toggles, text buttons, drop-downs and asynchronous JSON settings
  bindings. Controls preserve unrelated settings and synchronize committed state.
- Added public host-owned UI construction, pane tool windows, resource transactions,
  shared matchers, theme hooks and cancellable tracked navigation. Favorites now
  demonstrates these exported services without internal host or Core imports.
- Added a persistent Favorites Manager on `Ctrl+B`, with Name/Path fuzzy
  filtering, Recent/Name/Path sorting, multi-selection, immediate bookmark-only
  deletion, rename and tracked Go To navigation. Open managers synchronize saved
  changes and close safely on plug-in unload; legacy command IDs remain callable.

## [0.2.2] - 2026-09-13

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Fixed

- Extended Status Bar summaries now display directory, file, size, and
  selected-item details correctly on 64-bit builds in both display modes.
- Active Extended Status Bar panes now use one continuous background instead
  of drawing separate background rectangles behind each text field.
- In Per pane mode, only the active pane's Extended Status Bar footer now
  displays the `Active` marker.

## [0.2.1] - 2026-09-13

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Fixed

- ZIP filesystem tests now generate their fixture in clean checkouts and
  accept fractional timestamps emitted by 7-Zip 26.03.
- Windows archive operations now decode Unicode 7-Zip output consistently,
  including on Python installations running in UTF-8 mode.
- Release builds now materialize the Git LFS-managed application icon and
  reject missing or invalid icon payloads before starting the build.

## [0.2.0] - 2026-09-13

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Added the bundled `SearchFileFuzzy` plug-in with configurable fuzzy or regular
  current-folder and recursive file search.
- Added an optional extended status bar for the active pane or both panes,
  toggled with `Ctrl+S`.
- Added a `Sync Pane Location` Command Center command that navigates the
  inactive pane to the active pane's current folder.
- Added a bundled Favorites plug-in with `Ctrl+B` search plus commands to add,
  remove, and rename saved folder locations.
- Added `Ctrl+N` to create an empty file without opening an editor; existing
  paths are left unchanged, unsupported locations hide the command, and
  filesystem errors are reported without a traceback.

### Changed

- Condensed the README feature overview into one-line descriptions of
  significant user-facing additions.
- Task provenance records now distinguish the acting agent from the underlying
  model, with each acting contributor supplying its own metadata.
- Reserved `Ctrl+B` for Favorites and made focused task-related tests the
  default validation policy instead of an automatic full-suite run.
- Hardened `Sync Pane Location` for single-pane, empty-location, and
  already-synchronized states without changing focus.
- Hardened Favorites validation, matching, concurrent updates, and inaccessible
  location handling, with clearer settings documentation.
- Hardened release builds with SHA-256-verified 7-Zip 26.03 downloads,
  immutable GitHub Action revisions, annotated SemVer tag enforcement,
  committed-lock-only CI builds, least-privilege publication, and refusal to
  create missing tags or replace existing releases.

## [0.1.0] - 2026-09-12

`RoyiFileManager` is based on [fman `1.7.5`](https://github.com/mherrmann/fman).

API compatibility: Preserves the public `fman` plug-in API from fman 1.7.5.

### Added

- Windows only portable distribution with settings stored in `UserSettings`
  beside the executable.
- Conda environment and lock file workflow for reproducible builds.
- PyInstaller based portable ZIP packaging.
- Automatic retrieval of the official 7-Zip command line executable required
  for archive operations.
- Windows compatible tests that do not require symbolic link privileges.

### Changed

- Rebranded the application as `RoyiFileManager` while preserving the public
  `fman` plug-in API.
- Replaced the external fbs runtime dependency with a local compatibility
  implementation.
- Improved responsiveness when sorting large directories and resizing panes.
- Improved natural name sorting performance.
- Improved local file copy throughput with a larger transfer buffer.
- Improved Windows startup by skipping unused Gnome icon provider detection.
- `F1` now opens a searchable keyboard shortcut guide with dedicated built in
  and plug-in sections.
- New sessions start in a 1280x800 window; subsequent sessions restore the
  previous window geometry and state.
- Added a `Reset Window Geometry` command that immediately restores the default
  window size and clears saved geometry for the next launch.

### Removed

- Non Windows packaging and platform resources.
- Legacy installers, signing assets, telemetry, licensing and online service
  integrations.

### Fixed

- Frozen Qt dependency collection for conda environments.
- Application context lifetime handling that caused native Qt startup crashes.
- `Worker`, `file-watcher` and `QApplication` shutdown races in the test suite.
- The application icon is now used in the window title bar and Windows taskbar.
- `freeze` now detects a locked previous build before PyInstaller starts and
  reports how to release the output directory.
- File list painting failed silently after the resize optimisation because the
  view iterated a boolean; visible rows are again loaded on demand.
- `Worker.submit` now forwards keyword arguments instead of unpacking their
  keys as positional arguments.
- `WorkItem.__eq__` compared tuples incorrectly and always evaluated as true.
- Changing the sort column and then relaxing a filter (for example showing
  hidden files) raised `Sort value is not loaded`; sort values are now loaded
  for filtered-out files as well, and files that vanished meanwhile are dropped.
- Moving a file over an existing one in the same directory duplicated its name
  in the cached directory listing, leaving the pane empty on the next visit.
- Duplicate additions to lazy plug-in directory listings could leave stale
  entries after the file was removed.