# File System and Pane Architecture 007: Item Tables

Status: Completed (2026-12-08): the concluding iteration is implemented, reviewed
and fixed; see [Final Implementation](#final-implementation). The grand plan is
closed. Superseded statuses: Implemented (2026-12-08), ready for the
implementation review; Concluding iteration ready for review (2026-12-08). Modules 1 to 8 are
done, and the operator is closing the plan ("We're now iterating in order to
close the whole grand plan and make it done."). The rest is designed in
[Task & Guidelines](#task--guidelines) and [Design Review](#design-review); the
decisions are under [Operator Decisions, 2026-12-08](#operator-decisions-2026-12-08-closing-the-plan).
Superseded status: Design draft, 2026-10-26. Open for review; no implementation authorized.
Renamed from FSPaneArch003 on 2026-12-05 (operator request): this document is
the whole plan, and each module is planned and closed in its own document.
Renamed again from FSPaneArch004 the same day (operator request), when P2 was
planned on its own as [FSPaneArch004: Change Journal](../Done/FSPaneArch004.md).
Renamed a third time, from FSPaneArch005, on 2026-12-07 (operator request), when
the first slice of P6 was planned on its own as
[FSPaneArch005: Generated Views](../Done/FSPaneArch005.md).
Renamed a fourth time, from FSPaneArch006, later on 2026-12-07 (operator
request), when that slice was split: FSPaneArch005 presents results and copies
them, and [FSPaneArch006: Actions in Generated Views](../Done/FSPaneArch006.md) adds
Move, Rename and Delete.
The public `fman` plug-in API may be replaced (user decision, 2026-10-26).
Pipelines and a Rust engine were added in the second pass the same day; the
third pass reframed pipelines as virtual folders driven from the UI.
Reviewed 2026-11-15: needs revision before P0; see the last reviewer record.

## Modules

In order of implementation:

1. [Directory Enumerator 001: Native Folder Table](../Done/DirectoryEnumerator001.md): done; settles decision 1.
2. [Directory Enumerator 002: Release Gates and Follow-ups](../Done/DirectoryEnumerator002.md): done.
3. [FSPaneArch003: Item Table and Listing](../Done/FSPaneArch003.md): done (v0.23.0); P1, with the table designed for per-column sort and filter.
4. [FSPaneArch004: Change Journal](../Done/FSPaneArch004.md): done, released in 0.24.0; replaces P2's item store and change sets, makes the journal the one path for change notifications and designs virtual folders' updates for P6.
5. [Filter Files 002: Native Filter Bar](../Done/FilterFiles002.md): done, released in 0.25.0; the first step of P5. The same Filter Bar, matched natively on the display names in the table.
6. [FSPaneArch005: Generated Views](../Done/FSPaneArch005.md): the first slice of P6. The Search Strip searches names (`fd`) and contents (`rg`) from the location bar and shows the results as views in the pane; contents search runs on a view's shown or selected items. Opening, viewing and Copy work on the results. Designed 2026-12-07 ([mockup](../Done/FSPaneArch005_001.html)), reviewed; scope narrowed the same day to presenting results.
7. [FSPaneArch006: Actions in Generated Views](../Done/FSPaneArch006.md): done (2026-12-08); the second slice of P6. Move, Rename and Delete from a view, a Copy-only drag, and views following those changes through the journal.
8. [Find Files 003: Find Files (Everything)](../Done/FindFiles003.md): done (2026-12-08); the third slice of P6 (operator, 2026-12-08). Everything as a third mode of the Search Strip: its own syntax, an options sheet that writes it, and its results as views.
9. The concluding iteration (operator, 2026-12-08: close the plan), designed in [Task & Guidelines](#task--guidelines) and [Design Review](#design-review); done (2026-12-08), see [Implementation](#implementation) and [Final Implementation](#final-implementation):
   - **Navigation from the requested folder** (P4, a bug: [CodeReview008](../Done/CodeReview008.md) F15, [TODO](../TODO.md)).
   - **Flat view lists every file** (F21).
   - **Virtual folder addresses** (P6, F10): visiting an address runs its search; a readable address is the typed chain (decision 6).
   - **Rows act as their files**: icons, Enter on an archive, the commands of one row and folder sizes.
   - **`Ctrl+F` and `Ctrl+Shift+F` in results** ([TODO](../TODO.md)).
   - **P8 identity**: closed without code.
   - [Filter Files 003](../Plan/FilterFiles003.md), the rest of P5's filtering, comes after these.
   - P7, the plug-in API, moved to [Roadmap 002](../Plan/Roadmap002.md) (2026-12-08).

Operator decisions, 2026-12-05:

- **Change tracking (P2)**: rescans stay the single source of truth, since a
  folder of 200,000 entries rescans in about 40 ms. Instead of an item store
  with versions and deltas, a journal records the application's own changes
  per location, so marks survive a refresh where file IDs are unknown and
  virtual folders can follow their own operations. Planned as a modular base
  that later uses can grow on ([FSPaneArch004](../Done/FSPaneArch004.md)).
- **Filtering (P5)**: the Filter Bar works on the display name, a contract by
  construction: every item has a name, and its label replaces it when the
  source gives one. Column filtering is syntax-based, as typed terms in the
  Filter Bar, to keep the application keyboard focused; the pane gets no
  header filter menus. The steps: the native Filter Bar on the display name
  ([Filter Files 002](../Done/FilterFiles002.md)); later, after P6, P7 and P8,
  [Filter Files 003](../Plan/FilterFiles003.md): two Filter Bar modes (operator,
  2026-12-06). The simple one, opened by typing, keeps today's syntax; the
  advanced one, opened on purpose, filters by columns.
  [Find Files 003](../Done/FindFiles003.md) is no longer the grammar source: it
  predates the Everything integration, and the operator expects to revise it
  as a new UI and UX for Everything.

## Operator Decisions, 2026-12-08: Closing the Plan

From the review of what is left after [Find Files 003](../Done/FindFiles003.md):

- **The plug-in API leaves this plan** (P7): "Design the API and the surface of
  the _Virtual Folder_ should go in the API effort in `Plan\Roadmap002.md`."
  [Roadmap 002](../Plan/Roadmap002.md), priority 5, takes: the generator, shaper and
  action contract below; the lifecycle of computed columns (F23); the
  read-only capability and the reuse of archive member lists (F21); column and
  command names kept stable (decision 5).
- **The old API stays**: "We keep the old ones for UI Demo of the UI elements
  available for 3rd party." This replaces "the old API is removed, not shimmed"
  (Plug-in API), "Third-party plug-ins break by design" (Scope) and the last
  acceptance criterion.
- **Speed from here**: "Faster performance should come either from Python
  3.15 / 3.16 with No GIL or moving more tasks to low level Rust." P3's
  incremental view and P5's faster Text sort are no longer steps of this plan.
  Free-threaded Python needs native modules built for its stable ABI (`abi3t`,
  Python 3.15, PEP 803; the free-threaded 3.14 loads no `abi3` module) and a
  PyQt that supports it.
- **Navigation is a bug** (P4, CodeReview008 F15): Backspace or Enter while a
  folder loads starts from the folder still shown. Fixed in this plan.
- **Large marked selections** (F13, F20): a pause, not a bug: 61-88 ms when a
  search result with 199,000 marked rows changes
  ([FSPaneArch006](../Done/FSPaneArch006.md)). A known limit, revisited with the
  speed work.
- **Virtual folder addresses** (F10): "I don't mean saved as a static
  serialization. I meant going back to the virtual folder address will
  generate the same search." The address describes the search; visiting it
  runs the search. Designed and done in this plan.
- **F21**, recommendations accepted: link metadata is done in the Rust scan; a
  link to an offline share may hold up its folder's listing, left as is.
  Folders follow `Ctrl+.`, a search result its own Hidden toggle; Flat view
  takes the pane's `Ctrl+.` state (to do). The read-only capability and the
  archive member-list cache go to the API effort.
- **F23**: its rules for computed columns go to the API effort. Directory Size
  already meets them (no work when off, recalculation on request, cursor and
  marks kept while sizes arrive). Its conflicting P0 decisions are settled:
  the parser moved to Rust; `fd` and `rg` stay external; P1 was
  [FSPaneArch003](../Done/FSPaneArch003.md).
- **Open decisions** (below): 2 closed: a click sorts by one column and ties
  sort by Name; filter modes are [Filter Files 003](../Plan/FilterFiles003.md). 4
  closed: the CSV Table View stays as it is. 5 closed: nothing migrates while
  column and command names stay stable. 6 answered by the addresses: a readable
  address typed in the location bar is the typed chain; an address never holds
  an action. 7 closed: the fuzzy matcher's speed is fair.

Later the same day, on the answers to the follow-up questions:

- **Addresses** (F10): accepted as proposed. Back within the session shows the
  rows a result kept; Favorites, a restart and a typed address run the search;
  a step on selected items has no address and lives for the session.
- **Results behave like folders**: "Virtual Folder should behave just like a
  regular folder as far as we can." Folder sizes in a result are to work fully.
- **Settings**: "I am OK with no persistent settings for virtual folders."
- **A typed command language** (decision 6): solved by the addresses.
- **`Ctrl+F` and `Ctrl+Shift+F`** in a result: "Fix those to work correctly."
- **The concluding iteration**: the remaining items are designed in this
  document and reviewed as one iteration that closes the plan.

## Task & Guidelines

The concluding iteration (2026-12-08). It designs what is left of this plan
after [Find Files 003](../Done/FindFiles003.md), so the plan closes in one
reviewed iteration. From [The Grand Plan](#the-grand-plan-2026-10-26-to-2026-12-08)
on, the sections are the plan's record; where they differ from this iteration,
this iteration holds. Reviewers: add your review under [Design Review](#design-review).

- **Goal**: close the grand plan. A search result behaves like a folder as far
  as it can ("Virtual Folder should behave just like a regular folder as far as
  we can."); its search has an address that runs it again; navigation starts
  from the folder asked for, not the one still shown.
- **Scope**, in implementation order:
  1. **Navigation from the requested folder** (P4, CodeReview008 F15).
  2. **Flat view lists every file** (F21): hidden files as the pane shows them
     and the files `.gitignore` excludes.
  3. **Addresses** (P6, F10, decision 6): the chain of a result as text;
     visiting it runs the search.
  4. **Rows act as their files**: icons, Enter on an archive and the commands
     of one row.
  5. **Folder sizes in results** (Directory Size).
  6. **`Ctrl+F` and `Ctrl+Shift+F` in results**.
  7. **Closing**: P8 closed without code (proposed); [Flat View](FlatView.md)
     and this plan move to Done.
- **Excluded**:
  - The plug-in API (P7): [Roadmap 002](../Plan/Roadmap002.md), priority 5.
  - Speed (P3, P5's Text sort, F13): free-threaded Python or Rust, later.
  - Settings kept across sessions for results: sort and column widths stay
    with a result for the session (operator, 2026-12-08).
  - Commands that need a folder of their own (New folder, New file, Paste, Cut,
    Duplicate, Pack, Unpack, Symlink) or files of one folder (Batch File
    Renamer, File Attributes Editor, Checksum, Robocopy, Compare): they keep
    refusing, as [FSPaneArch006](../Done/FSPaneArch006.md) decided.
  - [Filter Files 003](../Plan/FilterFiles003.md): after this iteration.
- **Compatibility**: the plug-in API is unchanged, and `pane.get_path()` still
  returns the location shown. `search://` is a new location: a plug-in may
  navigate to an address, and the pane then shows a `view://` result, as
  today. Session files and Favorites may hold an address.
- **Acceptance Criteria**:
  - Two quick Backspaces during a slow load go up two levels. Enter on a
    folder, then Backspace before it loads, returns to the folder you were in.
    Navigation keys take effect in the order pressed. A failed or superseded
    navigation leaves the next Backspace starting from the folder shown.
  - Flat view lists every file below the folder, those `.gitignore` excludes
    too. It lists hidden files exactly when the pane shows them.
  - Every result without a step on selected items has an address. Visiting it
    from Go To, Favorites, the clipboard or after a restart runs its chain and
    shows the last step; Backspace walks the chain. Back to an expired result
    runs it again. A result on selected items restores its folder after a
    restart, as today.
  - The address reader and writer round-trip every chain, with quotes,
    brackets, `>`, `›`, spaces and backslashes in lines and filters. A
    malformed address refuses with its reason and the pane stays.
  - Result rows show their files' icons; Enter on an archive row browses it;
    the commands in the table of [part 4](#4-rows-act-as-their-files) work on
    the rows' files. A test lists each command that reads `file://` from a pane,
    with its behavior in a result.
  - With Directory Size on, a result's folder rows show their sizes and sort by
    them; Show directory size works on them; nested folder rows read each file
    once. With it off, nothing runs.
  - `Ctrl+F` in a result lists all its file rows by their labels;
    `Ctrl+Shift+F` adds the files inside its folder rows. In a folder, both
    behave as today.
  - The focused tests pass; docs and CHANGELOG describe the changes.

## Design Review

### Initial Design - Claude Opus 5.5

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

Seven parts, each small and testable on its own; the addresses are the
largest. No part changes files beyond what the user's commands already change:
they order navigations, run searches and read sizes.

#### 1. Navigation From the Requested Folder

Today each command runs on a thread of its own and reads `pane.get_path()`, the
location shown. It changes when the new folder's scan commits
(`SortedFileSystemModel._set_location_main`). So two quick Backspaces reach the
same parent, and Enter on a folder followed by Backspace goes to the old
folder's parent. A later key can also overtake an earlier one: Open checks the
row (`is_dir`) before it starts its navigation, and a Backspace pressed
meanwhile starts first.

- **Target location**: the model records the URL of its newest navigation when
  that navigation is resolved and its scan queued (`_prepare_snapshot_navigation`,
  on Qt). It forgets it when the navigation shows, fails or a newer one begins
  (`_begin_navigation`). `get_target_location()` returns it, else the location
  shown. `pane.get_path()` is unchanged: commands that act on rows or on the
  folder (Copy's destination, New folder) act on what the user sees.
- **One navigation at a time per pane**: Go Up, Open, Open Directory, Back and
  Forward run under a per-pane lock, from reading where they start to queuing
  their navigation (`set_path` returns then). A key pressed meanwhile waits, so
  keys take effect in the order pressed. Commands run on their own threads,
  never on Qt, so the lock never holds the UI. History guards its list with a
  small lock of its own, which `on_path_changed` also takes.
- **Go Up starts from the target**: `go_up`, and `_leave_view` in a result,
  start from `get_target_location()`; the cursor goes to the folder it came
  from, as today.
- **Back and Forward are unchanged**: the history position already moves at
  the key press, so two quick Alt+Left go back two entries. A folder still
  loading is not in history yet: Back goes back from the folder shown, and its
  navigation replaces the load.
- **Absolute navigation takes no lock**: Go To, Favorites, an address and the
  other pane never wait for a slow folder.
- **Known limit**: a folder that does not answer (an offline share) holds the
  next Backspace until Open's check answers or fails, as it holds Enter today.
- P4's cursor restore by item key needs nothing more: the application's own
  renames already keep marks and the cursor
  ([FSPaneArch004](../Done/FSPaneArch004.md), [FSPaneArch006](../Done/FSPaneArch006.md)).

#### 2. Flat View Lists Every File

Today `FlatView` runs `fd` with `FLAT_OPTIONS`: no `hidden`, so `fd` skips
hidden entries whatever the pane shows, and no `ignore`, so the generator
honors `.gitignore`. [Flat View](FlatView.md) asked for every file below the
folder, with hidden files following the pane.

- **One step builder**: the Search Strip's options (`SearchStrip.options` and
  the options of `_everything_plan`) move to a pure function,
  `search_query.step_options(kind, line, state, folder, columns)`. The strip,
  Flat view and the address reader (part 3) build their steps with it, so a
  step is the same however it was made.
- **Flat view** is a Names step with an empty line and this state: `hidden` as
  the pane shows hidden files when it opens, `ignore` off, the other toggles at
  their defaults. Its address is `C:\src > fd(ignore:off)`, or
  `C:\src > fd(hidden:on ignore:off)`.
- `Ctrl+.` in the result changes nothing, as in any result: its rows are those
  its run listed. Flat view again, from the result too, takes the new state.
- [search.md](../docs/search.md) says an empty Names line lists every file "as
  Flat view does". The line follows the strip's own Hidden and `.gitignore`
  toggles instead; the docs say so.

#### 3. Addresses

Today a result is `view://<n>`, numbered for the session. History holds it, and
Back shows the rows it kept until `RETAINED_ROWS` evicts them ("Expired: Ctrl+R
reruns"). A restart opens the folder its search started from
(`views.root_folder`). Added to Favorites, a result is stored as `view://<n>`,
which no longer exists after a restart. Go To and the clipboard take folders
only.

Each view already keeps its chain as plain data: `Step` (the tool, the query
line, the strip's toggles and the generator's options) and `Input` (the root,
the location searched and, for shown items, its Filter Bar text and hidden
setting). Ctrl+R reruns a whole chain from it (`Registry.rerun`, `_recapture`).
Missing are a text form, a way in and the places that keep locations.

**The address** is the chain as text, readable and typed as it is:

| Address                                | Runs                                                        |
| -------------------------------------- | ----------------------------------------------------------- |
| `C:\src > fd *.cpp`                    | Find files `*.cpp` in `C:\src`                              |
| `C:\src > fd *.cpp > rg TODO`          | Then contents `TODO` in the files it found                  |
| `C:\src > fd *.cpp > [test] rg TODO`   | The same, in those the Filter Bar text `test` showed        |
| `C:\logs > [*.log] rg error`           | Contents `error` in the files the folder shows with `*.log` |
| `C:\src > rg(mode:regex) ^\s*#include` | A toggle that differs from its default                      |
| `My Computer > es(regex:on) ^IMG_\d+`  | Everything, in its whole database                           |
| `C:\src > fd(ignore:off)`              | Flat view of `C:\src`                                       |
| `C:\src > rg "a > b"`                  | A line that holds `>` between spaces is quoted              |

```text
address = source " > " step *(" > " step)
source  = an absolute folder (C:\src, \\server\share\docs) / "My Computer"
step    = [shown " "] tool [options] [" " line]
shown   = "[" filter "]" ["(hidden)"]
tool    = "fd" / "rg" / "es"
options = "(" key ":" value *(" " key ":" value) ")"
line    = bare / quoted
```

- **Source**: `>` is not allowed in Windows names, so a folder never holds one.
  The reader also takes `›`, the breadcrumbs' sign, for `>`.
- **Shown items**: `[filter]` runs the step on the items the location before it
  shows with that Filter Bar text (`]]` writes a `]`); `(hidden)` says that
  folder showed hidden entries. Without brackets, a step after a step runs on
  all the rows before it, and the first step searches the folder's tree.
- **Options**: the step's toggles that differ from their built-in defaults
  (the strip's `DEFAULTS`), by their state names: `mode`, `case`, `recursive`,
  `hidden`, `ignore`, `links` and `rows`; Everything's `match_case`,
  `whole_words`, `match_path` and `regex`. A value is `on`, `off` or the
  choice. The defaults become part of the format: changing one later needs a
  migration note.
- **Line**: the query line as typed, tokens included. It is bare unless it
  starts with `"`, has a space at either end (Everything keeps them) or holds
  a `>` or `›` between spaces; then it is quoted, with `\"` and `\\` as in the
  strip.
- `es` starts a chain, as it does in the strip; `fd` and `rg` need a folder or
  rows before them, not `My Computer` alone.
- **No address**: a chain with a step on selected items. Its rows are a choice
  of the session (operator, 2026-12-08); its breadcrumb reads
  `[3 selected] rg TODO`.

One writer and one reader, `address.format` and `address.parse`, in a new pure
module, `fman/impl/address.py`; `parse(format(chain)) == chain` for every
chain. Places that keep a location store its URL: `search://` and the address.

**Visiting an address**: `search://` is a location only on the way in, as the
`zip://` URL of a plain folder becomes `file://`.

- `SortedFileSystemModel._set_location` turns an address into the chain's
  views (`views.open_address`): one view per step, each the parent of the next,
  with the Filter Bar text as its origin, so Backspace restores it. It shows
  the last one, `view://<n>`. Each visit makes new views: an address runs its
  search.
- **A view runs when a pane first shows it** (`Registry.watch`), as Ctrl+R
  runs it: the steps before it first (`_rerun_chain`). A navigation superseded
  before it shows starts no search. A result whose rows expired runs the same
  way when Back shows it again.
- **Checking costs nothing**: `SearchFileSystem`, registered beside
  `ViewFileSystem`, only reads. `exists` and `is_dir` parse the address, so
  Favorites, Go To and session restore check it as they check a folder;
  `resolve` returns it unchanged. Remember Sort Settings skips it, as it skips
  a result.
- **A malformed address** refuses with its reason (`Unknown tool "fx"`,
  `Quote not closed`, `Find files (fd) needs a folder`), and the pane stays.

| Place                       | Today                                    | With addresses                                                |
| --------------------------- | ---------------------------------------- | ------------------------------------------------------------- |
| Back and Forward            | Kept rows, else "Expired: Ctrl+R reruns" | Kept rows; an expired result runs again                       |
| Restart                     | The folder the search started from       | The address runs; with a step on selected items, the folder   |
| Favorites                   | `view://<n>`, gone after a restart       | The address, also its name until renamed                      |
| Location bar                | Breadcrumbs and status                   | The address with `›`, then the status; a click opens Go To    |
| Go To, Go To Clipboard Path | Folders                                  | Also addresses: a `>` between spaces marks one                |
| Sort, column widths         | The result's own, for the session        | Unchanged                                                     |

- **Threads**: parsing is pure and fast; `open_address` creates views under
  the registry's lock on the navigating command thread; runs keep their
  threads. Qt gains no work.
- **Risk**: low to medium. An address only runs searches, never an action: the
  commands on its rows read their files again, as in any result
  ([FSPaneArch006](../Done/FSPaneArch006.md)). The reader is the part to get
  right, hence one reader, one writer and round-trip tests. A restart into a
  large search runs it; leaving the result stops it, and `MAX_ROWS` bounds it.

#### 4. Rows Act as Their Files

Today result rows show generic file and folder icons, and several commands
refuse them because they check for `file://`, although every row has a file,
its target (`views.target`). These commands map rows to their targets where
they read them, as Copy and Delete do (`_files_of_rows`):

| Command or feature           | In a result today                 | Change                                                  |
| ---------------------------- | --------------------------------- | ------------------------------------------------------- |
| Icons                        | Generic file and folder icons     | The file's icon, cached by extension as in a folder     |
| Enter on an archive          | Opens it in its program           | Browses it, as in a folder (`ArchiveOpenListener`)      |
| Calculate file hash          | "Only local files"                | The cursor row's file                                   |
| Open with                    | Not offered                       | The chosen rows' files                                  |
| Properties                   | "Not yet supported"               | The chosen rows' files of one folder, else the cursor's |
| Find blocking processes      | Not offered                       | The chosen row's file or folder                         |
| Go to link target            | "Highlight a link"                | The cursor row's link                                   |
| Open Explorer                | "Cannot open Explorer in view://" | The cursor row's folder                                 |
| Show and sort by folder size | Not offered                       | [Part 5](#5-folder-sizes-in-results)                    |

- Icons keep a folder's guards: links, cloud placeholders and offline files get
  the generic icon without asking the shell.
- An inventory test lists each command of Core and the bundled plug-ins that
  reads `file://` from a pane, with its behavior in a result: a new one is a
  decision, as FSPaneArch006's refusals are.

#### 5. Folder Sizes in Results

Today Directory Size works on `file://` only: the Size column
(`core.Size.text`, `overlay`), the service's scans (`restart`: each pane's
folder) and its commands. A result's folder rows show no size.

- **Values**: the Size column reads a result's folder row by its target (the
  root joined to the label, string work only), as it reads a folder's child.
  Sorting by Size uses the values (`overlay`).
- **What is read**: for a pane that shows a result, its folder rows' targets,
  once its run has finished; when its rows change (a followed change, Ctrl+R),
  only the targets without a value. Values are kept by path, so a folder shown
  in a folder pane and in a result shares one value.
- **Each file once**: `calculator.scan_folders` walks each outermost folder row
  once and reports every folder row inside it. Nested rows (`fd type:d`,
  Everything's `folder:`) then do not read a tree once per level. Measured
  before merging: a `type:d` result of `C:\Windows`, one walk per row against
  one per outermost row.
- **Updates**: the result repaints as values arrive, and re-sorts when sorted
  by Size, at most every 0.2 s, as a folder pane does.
- Show directory size and Sort by directory size take result rows.
- Off: nothing runs, as today; Recalculate walks again.

#### 6. `Ctrl+F` and `Ctrl+Shift+F` in Results

Today `search_file_fuzzy._search` indexes the shown listing by display names,
unless a row is a link (attribute `0x400`): then it falls back to
`build_index`, whose `_build_fman_index` lists a result by its row keys
(`src|a.cpp`). `Ctrl+Shift+F` always takes that path, and its folder rows fail
to list (`NotADirectoryError`), silently. Both drop rows by the pane's
`Ctrl+.`, which a result does not follow.

In a result, the keys keep what they mean in a folder:

- **`Ctrl+F`** lists the result's file rows by their labels, as it lists a
  folder's files: link rows too, every row the result holds (its run decided
  the hidden ones) and a file with several line rows once, at its first row.
  Enter puts the cursor on that row.
- **`Ctrl+Shift+F`** adds the files inside each folder row, from its real
  folder and subfolders, as it adds a folder's subfolders. They are listed as
  `label\sub\file.txt`, their hidden entries following `Ctrl+.` as in a folder.
  Enter on one opens its folder with the cursor on it.
- The entry limit (`max_recursive_entries`) and the metadata option apply as in
  a folder. Folders behave as today.

#### 7. Closing

- **P8, identity: closed without code** (proposed). The operator decided on
  2026-12-07 that a command acts on the path: one user on one computer. Paths
  compare as Windows compares names (`ntpath.normcase`), which already fixed
  Favorites ([CodeReview008](../Done/CodeReview008.md) F04, `FavoritesStore.key`)
  and keeps `D:\Maße` apart from `D:\Masse`. The journal follows the
  application's own renames. Compare keeps refusing sources without an
  identity ([CodeReview099](../Plan/CodeReview099.md) C08 stays there).
- [Flat View](FlatView.md) moves to Done: [FSPaneArch005](../Done/FSPaneArch005.md)
  made it a result, and part 2 completes its behavior.
- Docs: [search.md](../docs/search.md) (Search Results: addresses, expired
  results, restart, Favorites, folder sizes, row commands; Find by Name; Flat
  view) and [PlugIn.md](../PlugIn.md) (`search://` addresses). CHANGELOG
  entries for each part.
- This plan moves to Done with its Final Implementation, and
  [Plan.md](../Plan.md) lists it as completed.

#### Alternatives Considered

- **`get_path()` returns the target**: rejected. Copy's destination, New folder
  and the status bar would act on a folder not yet shown.
- **A lock on every navigation**: rejected. An offline share would hold Go To
  and Favorites too; absolute navigation needs no order.
- **History records requests** (Back during a load returns to the folder
  shown): rejected. Failed navigations would need removing from history; Back
  from the folder shown is what the user sees.
- **A URL with a query string** (`rg://C:/src?text=TODO`): rejected by F10.
  Application URLs are not percent-encoded, and `&`, `=`, `#` and `%` are legal
  in names and patterns.
- **JSON in the session and in Favorites**: exact, but neither readable nor
  typed; decision 6 asks for the typed chain.
- **The toggles as tokens in the line** (`hidden:on`): the pattern mode and
  Everything's four buttons have no token, and Edit search would show another
  line than the one typed.
- **Reusing a result equal to the address**: an address runs its search, and
  Back already shows kept rows; matching chains adds rules for nothing.
- **Running the search when the address resolves**: checks (Favorites and Go To
  call `exists`) and superseded navigations would start searches.
- **One walk per folder row**: nested rows read a tree once per level; a
  `folder:` result over a drive would read the drive many times.
- **Sizes of the visible rows only**: sorting by Size needs every row.
- **`Ctrl+Shift+F` lists the result's rows only**: simpler, but in a folder it
  reaches the subfolders' files, and a result's folder rows are its
  subfolders.
- **Flat view follows `Ctrl+.` live** (F21's inherited-hidden bit): `fd`
  prunes hidden folders, so showing them needs a new run anyway; a toggle that
  reruns a search would be a special case.

#### Runtime Effects

- **Startup**: unchanged, except that a restart into a result runs its search,
  as its address says.
- **Qt thread**: no new work. Navigation's lock lives on command threads;
  addresses parse in microseconds; runs, walks and indexing keep their threads.
- **I/O**: an address reads nothing until its result shows. Directory Size
  reads only while on, after a result's run, each file once. Icons ask the
  shell as in folders (at most 128 pending).
- **Memory**: addresses are short strings; size values stay per folder path,
  as today.
- **Cancellation**: superseded navigations as today; a result's run stops when
  no pane shows it (`LEAVE_GRACE`); size walks stop with their generation.
- **Disabled paths**: Directory Size off reads nothing; Flat view, `Ctrl+F`
  and addresses run only when used.

#### Planned Tests

- **Unit**:
  - `address`: the round trip over generated chains (quotes, `]`, `>`, `›`,
    spaces at the ends, backslashes); the examples above; each error; defaults
    left out.
  - `views`: `open_address` builds parents, origins and inputs; a new view runs
    when first watched, an expired one again; a chain with selected items has
    no address; the breadcrumbs show the address.
  - `search_query.step_options`: equal to the strip's options in each mode;
    Flat view's step reads `hidden` and has `ignore` off.
  - Session: a result saves its address and restores it; with selected items,
    its folder.
  - Favorites: adding a result stores its address as written (no `normalize`);
    Go To opens it.
  - Core: Go Up from the target; keys in order under the lock; Go To and the
    clipboard read a `>` between spaces as an address; the inventory of
    `file://` commands in a result.
  - Directory Size: the Size text and overlay of a result's folder rows; nested
    rows read each file once (counted `scandir` calls) with the totals of
    `walk_directory`; nothing runs while off.
  - Fuzzy find: a result by labels, with link and hidden rows, a file of several
    lines once; `Ctrl+Shift+F` adds a folder row's files under its label; a
    folder unchanged.
- **Qt** (`SearchStripIT` and the model tests):
  - A held scan: two Backspaces end two levels up; Enter then Backspace ends
    in the starting folder; a failed navigation leaves Backspace from the
    folder shown.
  - An address from Go To runs its chain; Backspace walks it with the filter
    restored; Back to an evicted result runs it again.
  - A `type:d` result with Directory Size on shows and sorts sizes.
  - Enter on an archive row browses it.
- **Manual**: a slow network folder for navigation; Directory Size on an
  Everything `folder:` result; typing an address in Go To.

#### Implementation Order

| Part                            | Size   | Needs  |
| ------------------------------- | ------ | ------ |
| 1. Navigation                   | Small  |        |
| 2. Flat view and `step_options` | Small  |        |
| 3. Addresses                    | Medium | 2      |
| 4. Rows act as their files      | Small  |        |
| 5. Folder sizes in results      | Medium | 4      |
| 6. `Ctrl+F` in results          | Small  |        |
| 7. Closing                      | Small  | 1 to 6 |

#### For the Operator to Decide

1. The address syntax: `>` between steps, `[filter]` for shown items,
   `(key:value)` for toggles and quotes for unusual lines.
2. Flat view lists the files `.gitignore` excludes ([Flat View](FlatView.md)
   asked for every file).
3. Back while a folder loads goes back from the folder shown (unchanged).
4. Open Explorer in a result opens the cursor row's folder.
5. P8 closes without code.

### Review - Gemini 4 Neon

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested
- **Findings**:
  1. **Part 1 (Navigation): per-pane lock deadlocks, blocks absolute navigation, does not preserve key order and desyncs `HistoryListener._navigate_to` (High)**.
     - *Deadlock*: `CommandRegistry._run_outside_main_thread` ([command_registry.py](../src/main/python/fman/impl/plugins/command_registry.py#L12)) runs nested `run_command` calls synchronously on the calling worker thread. Locking both `Open` and `OpenDirectory` (and `GoBack`/`GoForward` → `go_up`) with a non-reentrant lock deadlocks immediately; even with an `RLock`, holding it across `show_alert` or `open_file` stalls subsequent keys.
     - *Blocks absolute navigation*: `GoTo`, `GoToClipboardPath`, `GoToLinkTarget`, `OpenInLeftPane`/`OpenInRightPane` and `SearchFileFuzzy` all navigate by calling `run_command('open_directory', {'url': url})`. Locking `OpenDirectory` directly contradicts "Absolute navigation takes no lock: Go To, Favorites, an address and the other pane never wait for a slow folder".
     - *Key order*: `CommandRegistry` spawns a new daemon thread per key press. Fresh threads racing for a lock are not FIFO, so a later key can still overtake an earlier one before acquiring the lock.
     - *History desync*: `HistoryListener._navigate_to` ([core/commands/__init__.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L1844)) calls `go_up(self.pane)` whenever `path == dirname(self.pane.get_path())`. During a slow `Enter` into `Sub` (target `Sub`, shown `Current`), pressing `Alt+Left` moves history to `dirname(Current)` and calls `go_up`, which reads target `Sub` and navigates back to `Current`, leaving history and the pane out of sync. Separately, `History._ignore_next_path_change` is a single boolean that stays `True` if a Back/Forward navigation fails, swallowing the next normal navigation.
  2. **Part 3 (Addresses): data-flow chain vs `view.parent`, `fd`/`es` step limits, `›` in Windows paths and `open_address` lifecycle (High)**.
     - *Wrong root for `scope == 'other'` and `scope == 'folder'`*: `view.parent` is where Backspace goes, not what the search ran on. When the strip ran `fd` in the other pane (`D:\B`) from `C:\A`, or ran `rg` on `Folder` while standing in an `fd` result, walking `view.parent` formats the wrong source or turns a 1-step folder search into a 2-step chain.
     - *`fd` cannot follow a step or take `[filter]`*: `NamesGenerator.run` ([search_names/generator.py](../src/main/resources/base/Plugins/FindFiles/search_names/generator.py#L16)) ignores `request.items` and always walks `request.root`. Only `rg` accepts shown items; `fd` and `es` must both be rejected after another step or with `[filter]`.
     - *Empty filter on step 1*: `C:\logs > rg error` searches the folder tree (`items=None`), whereas `scope='shown'` on `C:\logs` with an empty Filter Bar captures only top-level visible entries (respecting `hidden_shown`). Step 1 needs `[]` / `[](hidden)` when `searches_items` is true with an empty filter.
     - *`›` (`U+203A`) is legal in Windows folder names*: a real folder `C:\a › b` or filter `[a › b]` would break if ` › ` is split unconditionally.
     - *`ScanObservation` and `open_address` leak*: `SortedFileSystemModel._prepare_snapshot_navigation` calls `fs.watch(url)` on the scan worker inside `ScanObservation` before `_set_location_main` commits. Creating `kept=True` views in `_set_location` and starting runs inside `watch()` can both start runs for superseded navigations and leak unused `kept=True` views in `REGISTRY._views`. Also guard `watch()` when `view.run is not None` so Backspace to a still-running parent in a chain does not restart it.
  3. **Part 3 (Addresses): existing URL call sites mangle or swallow `search://` addresses (High)**.
     - `GoTo` ([goto.py](../src/main/resources/base/Plugins/Core/core/commands/goto.py#L20)): swallows malformed addresses silently (`if exists(url): ... else: _remove_from_visited_paths`), strips trailing spaces (`query.rstrip()`), lets `suggested_dir` override typed `query` and runs disk `SuggestLocations` probes on the address string.
     - `GoToClipboardPath` ([core/commands/__init__.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L1303)): strips matching outer `"` and rejects any `"` in the path, breaking quoted addresses such as `C:\src > rg "a > b"`.
     - `Favorites` ([store.py](../src/main/resources/base/Plugins/Favorites/favorites/store.py#L217), [favorites/__init__.py](../src/main/resources/base/Plugins/Favorites/favorites/__init__.py#L72)): `_default_name` calls `basename(url)`, splitting on `/` inside queries (`rg name:/^test/`), and `AddCurrentFolderToFavorites` / `RemoveFromFavorites` read `pane.get_path()` (`view://<n>`) instead of the view's `search://` address.
     - `SessionManager._init_pane` ([session.py](../src/main/python/fman/impl/session.py#L114)): on a missing/unparseable `search://` URL, `get_existing_pardir` loops `dirname(url)`, chopping on `/` inside the query string.
     - `fman.url.as_human_readable` and `LocationBarListener.on_location_bar_clicked`: need explicit `search://` / `view://` handling (including views with selected items that have no address).
  4. **Part 5 (Folder sizes in results): view lifecycle triggers, `refresh_files` filtering, cache wipes and nested-walk edge cases (High)**.
     - *No trigger on completion or followed changes*: `DirectorySizeService._attach` ([directory_size/__init__.py](../src/main/resources/base/Plugins/Core/core/directory_size/__init__.py#L140)) subscribes only to `pane.on_path_changed`, which fires once when the `RUNNING` view opens (0 rows) and never when the run completes or when followed changes / Ctrl+R update rows. `set_enabled(False)` ([directory_size/__init__.py](../src/main/resources/base/Plugins/Core/core/directory_size/__init__.py#L169)) also reloads `file://` panes only, leaving stale folder sizes on `view://` panes.
     - *Cache wipe and `refresh_files` drop*: `restart()` clears all of `self._results` on every navigation, breaking incremental followed-change scans and cross-pane sharing. `DirectoryPaneWidget.refresh_files(urls)` ([widgets.py](../src/main/python/fman/impl/widgets.py#L374)) filters `urls` by `dirname(url) == location`, dropping every `file://` URL when `location` is `view://<n>`.
     - *`core.Size` on discarded views*: `Size.text` (Qt thread) and `Size.overlay` (projection worker) resolving `view://` targets via `REGISTRY.get` must tolerate a removed/discarded view without raising `FileNotFoundError`.
     - *`scan_folders` link and cap hazards*: walking an outermost folder row `A` once for `A` and descendant row `A\B` must not leave `A\B` stuck on `'...'` when `A` is skipped as a symlink/junction (`skipped_link=True`) or when `A` stops early at `max_files` (`capped=True`).
  5. **Part 4 (Rows act as their files): `ListingIcons` key/streaming-guard gaps and plug-in boundary (Medium)**.
     - `ListingIcons.key` ([listing_icons.py](../src/main/python/fman/impl/model/listing_icons.py#L72)) uses `listing.name_at(index)`, which is `sub|a.cpp:42` in a Lines view (suffix `.cpp:42`, not `.cpp`), and constructs disk paths from `listing.location[7:]`. It must read `display_name_at(index)` and the view's root prefix.
     - While `fd` streams rows before `settle()`, `attributes_at(index)` is `0` and `mtime_ns_at(index)` is `None`. Extracting individual shell icons (`SHGetFileInfoW`) before metadata arrives bypasses the link/cloud/offline guard (`0x400 | 0x1000 | 0x400000`).
     - `CalculateFileHash` and `ProcessPane` (`FindLockingProcesses`) are bundled plug-ins; using public `fman.fs.resolve(url)` (already implemented by `ViewFileSystem.resolve`) avoids adding new `fman.impl.views` host-internal dependencies (`PlugIn.md`).
     - Pin down `OpenNativeFileManager` on an empty view (0 rows) and on a folder row, keep `ShowExplorerProperties.is_visible()` purely in-memory on the Qt thread (no `os.stat`) and deduplicate multiple line rows in `OpenWith` via `_files_of_rows`.
  6. **Part 6 (`Ctrl+F` and `Ctrl+Shift+F` in results): duplicate hits on nested/already-listed rows and directory-link loops (Medium)**.
     - When a result holds both folder `C:\Docs`, nested folder `C:\Docs\Sub` and file `C:\Docs\a.txt` (typical in Everything results), walking every folder row in `Ctrl+Shift+F` emits `a.txt` and `Sub\*` multiple times.
     - Walking folder rows in `Ctrl+Shift+F` must skip folder symlinks/junctions (`attributes & 0x400`) to prevent symlink cycles, while `Ctrl+F` includes file symlink rows (`not is_dir_at(index)`).
  7. **Part 7 (Closing): `TODO.md` tracking (Low, non-blocking)**.
     - Check off the two open `TODO.md` bug items referencing `Plan/FSPaneArch007.md` ([TODO.md](../TODO.md#L125), [TODO.md](../TODO.md#L130)) when closing the plan.
- **Recommendations**:
  1. **Part 1**: Serialize only relative navigation (`GoUp`, `Open`, `GoBack`, `GoForward`) through a per-pane single-worker FIFO queue (or Qt-assigned ticket), leaving `OpenDirectory` unlocked so `GoTo`, `GoToClipboardPath`, `OpenInOtherPane` and `SearchFileFuzzy` never wait on a slow folder; release before `show_alert` and `open_file`. Update `HistoryListener._navigate_to` to call `set_path(path, callback)` directly instead of `go_up(self.pane)`, and clear `History._ignore_next_path_change` if Back/Forward fails.
  2. **Part 3**:
     - Build `address.format` from the data-flow chain (`input.source` when `searches_items`, terminating at `input.root` or `My Computer`/`folder` for `es`), never `view.parent`.
     - Reject `[filter]` and chained steps for both `fd` and `es`; emit `[]` / `[](hidden)` on step 1 when a folder's shown items have an empty filter.
     - Use a single left-to-right lexer that respects quotes and `[...]` brackets, always writes ` > ` and only falls back to ` › ` when the input contains no unquoted ` > `.
     - Create `open_address` views without starting runs until the navigation commits (or discard unwatched views on cancel/failure), and guard `watch()` when `view.run is not None`.
     - Specify explicit `search://` handling in `GoTo` (show parse error on malformed address, skip disk suggestions and `rstrip` quoting pitfalls), `GoToClipboardPath`, `FavoritesStore._default_name` / `AddCurrentFolderToFavorites` / `RemoveFromFavorites`, `SessionManager._init_pane` fallback and `as_human_readable` / `LocationBarListener`.
  3. **Part 4**: Read `display_name_at` + view root in `ListingIcons` and defer individual disk icon extraction until metadata (`mtime_ns`) is known; use public `fman.fs.resolve` in `CalculateFileHash` and `ProcessPane`; specify `OpenNativeFileManager` on 0-row/folder rows, in-memory `ShowExplorerProperties.is_visible` and deduplicated `OpenWith`.
  4. **Part 5**: Observe view completion and row updates (`all_rows_loaded` / `files_changed` when `view.run is None`), refresh `view://` panes in `set_enabled(False)`, retain cached sizes across incremental view updates, track per-view target key sets so `_receive` refreshes only affected view panes without `dirname(url) == location` filtering, handle removed views safely in `core.Size` and handle skipped-link and `max_files`-capped ancestors in `scan_folders` so descendants never remain stuck on `'...'`.
  5. **Part 6**: Deduplicate `Ctrl+Shift+F` targets by normalized path (walking outermost non-link folder rows only and preferring existing `view://` rows over `file://` duplicates), and skip directory reparse points while keeping file symlinks in `Ctrl+F`.

### Review - GPT-6.2 Astra

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested before implementing the closing iteration. Keep the operator's split: session history keeps results, a durable address describes a search, P7 belongs to [Roadmap 002](../Plan/Roadmap002.md) and P8 need not introduce file IDs. The main risks are replaying the wrong input, acting on a different file than the one shown and letting an older command win. The following probes used 0.28.0, not a prototype address parser.
- **Findings and required changes**:
  1. **High — order navigation intent before the first blocking check, not just before the scan.** In a real pane I held [Open](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L292) at its directory check, navigated to `elsewhere` and waited for that absolute navigation to commit. Releasing the *older* Open then took the pane to `sub`. A relative FIFO alone still allows this: the model generation is currently assigned only when [set_location](../src/main/python/fman/impl/model/__init__.py#L61) starts. Assign relative intents their order on the Qt command-dispatch path; let an absolute navigation retire older pending relative intents without waiting for them. Recheck ownership before a late navigation, external open or cursor callback. Keep row operations anchored to the displayed listing, not a pending target. Test the held **pre-scan** case as well as a held scan, and confirm the other pane remains independent.
  2. **High — address replay needs explicit upstream outcomes and bounded ownership.** Reusing [the current rerun path](../src/main/python/fman/impl/views.py#L1394) is not sufficient. In a two-step probe a parent emitted `visible.txt` then failed with `page two failed`; the child consumed that row and reported **complete** with no notice. A successful empty parent instead produced a child **error** (`No items to search`). With a scaled-down retention budget occupied by another watched listing, an intermediate result was evicted between its completion and consumption; the child again reported “No items to search.” A 12-step probe counted **12 simultaneous run threads** at the first generator, not one worker for the chain. For a fresh address, validate the entire recipe first, execute stages in order with one replay owner and hold each intermediate until its consumer has captured it. A successful empty stage yields a successful empty leaf; a failed, stopped or stale stage must not produce an apparently complete leaf. Keep an upstream limit/partial status visible if continuing is allowed. Set a documented bound on address length and stage count **before** creating views. Run only after a navigation commits, not on `exists`, resolve or the scan's provisional watch. Regression gates: those three outcomes, leaving during replay and two panes visiting the same recipe independently.
  3. **High — map row commands from the listing the user saw.** Part 4 cites `_files_of_rows` as the model, but it does not take that listing. I held a real `fd` listing showing `before.zip`, followed its move to `after.txt` in the registry and recreated the old path. The displayed-listing check returned `before.zip`; both [the proposed helper](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L1359) and `ViewFileSystem.resolve` returned **`after.txt`** for the same key. Archive dispatch, Open With and Properties can therefore operate on a different item from the one selected. Capture chosen rows, listing and root together and resolve once before invoking an action; use that same target for the archive decision and the handoff. No plug-in API redesign is needed. Separately, a real Flat View `twins.txt.` row resolved through that helper to `twins.txt`, not the distinct dotted file. Do not extend shell-backed actions to paths Core cannot address exactly; use the [tracked path-spelling issue](../TODO.md) as a prerequisite for those paths or explicitly refuse them. This is not a same-name replacement or an identity dispute.
  4. **High — distinguish a persistent recipe from a numeric view and from display text.** The plan says an old favorite `view://<n>` no longer exists after restart. Worse: I saved `view://1`, loaded the unmodified [Favorites store](../src/main/resources/base/Plugins/Favorites/favorites/store.py) against a new registry and it identified an **unrelated** `rg` view as a valid folder. Never open a persisted legacy number by looking it up in the current registry. Retain the favorite with an “add this search again” explanation; its original recipe cannot be recovered from the number. For selected-item ancestry, keep history session-local and refuse adding a durable search favorite rather than silently saving the root as the search. Specify a small recipe value (source, ordered steps, scopes, filters and effective search settings); round-trip that, not a live `Input`, captured listing, pane number or navigation origin. Freeze the persistent format's defaults or version them. `C:\a › fd draft` can be a real Windows folder *or* a displayed chain: “try `›` if no `>`” cannot disambiguate it. Recommend ASCII ` > ` for unprefixed typed input, a canonical copyable address without status text and `›` for display. If `›` must also be accepted as syntax, require an explicit address form with an escaped source.
  5. **Medium — `ignore:off` plus the pane's hidden flag does not produce Flat View parity.** On bundled `fd`, [the proposed options](../src/main/resources/base/Plugins/FindFiles/search_names/generator.py#L99) included a `.gitignore`-excluded file but still omitted files excluded by `.ignore` and `.fdignore`, **even with hidden entries on**. `--no-ignore` restored both. With hidden entries off, `fd` still dropped a normal `.normal-dotfile` and everything below `.dot-folder`; the [folder pane](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L1563) showed both because neither had the Windows Hidden attribute. Use all-ignore-files-off for Flat View without silently redefining the existing Names toggle. Define hidden parity over the file **and its ancestor folders**, test a dotted non-hidden folder and a Windows-hidden folder, and make the address reproduce the chosen policy. A recipe that serializes two different policies as the same `fd(ignore:off)` is not replayable.
  6. **Medium — Directory Size needs separate row totals, selection totals and cache lifetime.** On `A` with a 10-byte file and `A\B` with a 20-byte file, the correct row cells are **30 B** and **20 B**. [The current multi-selection summary](../src/main/resources/base/Plugins/Core/core/directory_size/__init__.py#L362) for selecting both was **50 B (3 files)** for a 30-byte, two-file tree. Walking once does not fix a sum that counts a child subtotal twice. Recommend each cell report its subtree and the explicit combined selection report the union (30 B here). Preserve the per-requested-folder cap and partial/error/link markers; exhausting a parent's budget must not falsely complete its child. Share results only for targets still wanted by a pane; release old paths when no pane needs them. On Recalculate, disable or supersession, discard late deliveries. Keep explicit Show directory size distinct from automatic work when off. Check capped, overlapping roots across two panes and count actual directory reads in a disposable tree; a timing on `C:\Windows` alone proves neither totals nor single traversal.
  7. **Medium — fuzzy Find cannot place the cursor on a filtered-out row.** The plan promises every file row and Enter placing the cursor on the chosen row. With a kept three-file result filtered to `a.cpp`, requesting `b.cpp` through [the existing cursor path](../src/main/python/fman/impl/view/__init__.py#L194) settled on **`a.cpp`** after the reload. Keep the all-rows search if desired: on explicit acceptance reveal the chosen row (clear the filter only when necessary), wait for the corresponding projection and place the cursor. If the row disappeared or the user already left, report/cancel instead of appearing to select a different row. Guard recursive indexing and acceptance against leaving or closing the pane **also when metadata is off**; [the existing fuzzy search](../src/main/resources/base/Plugins/SearchFileFuzzy/search_file_fuzzy/__init__.py#L83) subscribes only when metadata is on.
- **Answers to the five decisions**: (1) Yes to readable recipes with the disambiguation and replay rules above. (2) Yes to all files, subject to the pane's Windows hidden policy, link policy and reported limits. (3) Yes to Back from the displayed history entry during a load; newer intent wins. (4) Yes to Explorer opening the cursor target's containing directory; distinguish the folder row from its parent and give an explicit no-item response on an empty result. (5) Yes to closing P8 without code for persistent object identity; exact target spelling and displayed-listing capture remain requirements. Do not turn the exclusions list into a new blanket refusal: [Compare Files](../src/main/resources/base/Plugins/Core/core/comparator.py#L122) already resolves local operands from view rows.
- **Validation**: The session probe `closing_design_review.py` exercised the bundled `fd`, real NTFS names, the registry, the size calculator and two offscreen Qt scenarios in disposable folders. The focused baseline ran 111 tests, OK (1 skipped). Commands from the repository root (`$p` denotes the session probe):

  ```powershell
  python -B $p
  python -B $p qt
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_find_files.FlatViewTest','fman_unittest.test_directory_size','fman_unittest.test_favorites','core.tests.commands.test___init__.GoUpTest','core.tests.commands.test___init__.HistoryTest'],env=build._test_environment()))"
  git --no-pager diff --check -- Plan\FSPaneArch007.md
  ```

  No production code was changed. The address parser and the proposed one-pass size walker do not exist yet; their gates are recommendations, not claimed test passes.

### Review - Claude Fable 5.2

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Fable 5.2
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested. The split is right: session history keeps rows, an address describes a search, the API goes to [Roadmap 002](../Plan/Roadmap002.md) and P8 closes without code. The earlier reviews hold wherever I checked them; I name them instead of repeating them. This review adds measurements and four simplifications: an ordered queue instead of the navigation lock, what `fd` really lists for Flat view, an address line taken as typed instead of quoted, and one place where a visited search starts. Probes ran on 0.28.0 in real panes, with the bundled `fd` and the real registry.
- **Findings**:
  1. **Part 1, navigation: the lock gives no order; a queue does; the target alone does not (High)**.
     - Confirmed by reading (Gemini 1): a command called by another command runs on the caller's thread (`_run_outside_main_thread`). Open holding the pane's lock and calling `open_directory`, which takes it too, waits for itself. Each key is a new thread, and waiting threads get a lock in no fixed order. Go To, Favorites, the clipboard path, the link target and fuzzy Find all navigate through `open_directory`, so locking it holds the navigations the design promises not to hold.
     - Measured in a real pane (the `SearchStripIT` fixture), each variant patched into the probe, 8 runs each: the folder scans are held, the keys pressed, the scans released, the folder shown read.

       | Keys during the held load                                  | Today  | Go Up from the target | And a queue per pane | And stale keys dropped |
       | ---------------------------------------------------------- | ------ | --------------------- | -------------------- | ---------------------- |
       | Backspace, Backspace, both already waiting                 | 0 of 8 | 3 of 8                | 8 of 8               | 8 of 8                 |
       | Backspace, Backspace, 40 ms apart                          | 0 of 8 | 8 of 8                | 8 of 8               | 8 of 8                 |
       | Three Backspaces, all waiting                              | 0 of 8 | 0 of 8                | 8 of 8               | 8 of 8                 |
       | Enter on a folder, then Backspace                          | 0 of 8 | 0 of 8                | 8 of 8               | 8 of 8                 |
       | Enter held 0.6 s by its folder check, then Go To elsewhere | 0 of 8 | 0 of 8                | 0 of 8               | 8 of 8                 |

       "Go Up from the target" is the design's first bullet alone. "A queue per pane": the pane's Go Up and Open run one at a time, in the order Qt dispatched them, on one worker; no lock, and a command called by a command still runs inline. "Stale keys dropped" is recommendation 3, checked here where the key navigates.
     - Why the target alone fails: keys that waited behind a busy Qt thread start together, and both read the target before either sets it. With Enter it always fails: Open first checks that the row is a folder, a real read (`os.stat`), so Backspace overtakes it on the slow drives this fix is for.
     - The last row is Astra 1, reproduced: an Enter held by its folder check navigates after a later Go To has shown its folder. The queue alone does not stop it.
     - The target is recorded too late. The design records it when the scan is queued; `resolve` runs before that and reads the disk. Go To a slow share, then Backspace, would go up from the old folder.
     - History: `HistoryListener._navigate_to` calls `go_up(pane)`, so with Go Up from the target, Back during a load goes to the wrong folder (Gemini 1, confirmed). And a defect of today, measured: history holds `C:\A` and `C:\A\B`; Back asks for `C:\A`; before it shows, the pane goes to `D:\X`. `D:\X` is never recorded (`_ignore_next_path_change` swallows it), and Back from it does nothing.
  2. **Part 2, Flat view: `ignore:off` with the pane's hidden state does not list every file (Medium)**. The bundled `fd` 10.5.0 on a tree of 13 files, against what a folder pane shows walking the same tree:

     | `fd` runs with                                                     | Lists | The pane shows | Missing                                                                   |
     | ------------------------------------------------------------------ | ----: | -------------: | ------------------------------------------------------------------------- |
     | Today: `--no-hidden --ignore-vcs`                                  |     2 |             11 | Nine files                                                                |
     | The design, pane hides hidden files: `--no-hidden --no-ignore-vcs` |     4 |             11 | What `.ignore` and `.fdignore` exclude; every name that starts with a dot |
     | The design, pane shows hidden files: `--hidden --no-ignore-vcs`    |    11 |             13 | What `.ignore` and `.fdignore` exclude                                    |
     | `--no-hidden --no-ignore`                                          |     6 |             11 | `.dotfile`, `.dotfolder\in-dot.txt` and the three ignore files            |
     | `--hidden --no-ignore`                                             |    13 |             13 | Nothing                                                                   |

     - `--no-ignore-vcs` turns off `.gitignore` only (Astra 5, confirmed). The strip's toggle is lopsided the same way today: on honors three kinds of ignore file, off still honors two.
     - `fd` hides Windows-hidden entries and every name that starts with a dot; the pane hides only the first. `.github`, `.vscode` and `.gitignore` are the everyday cases.
     - Exact parity is not cheap: a run only adds rows (`Sink`), and whether a file or one of its folders is hidden is known only after their attributes are read. Leaving such rows out costs a read per file before it is listed; removing them afterwards is new machinery.
  3. **Part 3, addresses (High)**:
     - **The chain is not `view.parent`** (Gemini 2, confirmed and measured). `parent` is where Backspace goes. Today a search of `D:\B`, started from a pane that shows `C:\A`, reads `C:\A › fd foo` in the location bar. `rg` on a folder, started while standing in an `fd` result, reads `C:\src › fd x › rg TODO` although it never read the `fd` rows. The address must come from each step's input: its root for a folder, its source and filter for shown items. Only `rg` takes rows, so `fd` and `es` can only be the first step.
     - **A quoted line is not the line typed** (new). The strip's lines already use `"`: in `fd` and `rg` a quoted word keeps its spaces and colons, in Everything it is a phrase. The design adds a second layer with the same character: a line that starts with `"` is a quoted line. Typed as in the strip, `My Computer > es "annual report"` is read as the two words, not the phrase, and `C:\src > rg "name: value" ext:md` does not read at all. The phrase would have to be written `es "\"annual report\""`. Decision 6 asks for the typed chain.
     - **`›` cannot be read** (Gemini 2, Astra 4, agreed): it is legal in a folder name.
     - **The rerun reports the wrong outcome** (Astra 2, reproduced on `Registry.rerun`, which Ctrl+R uses today and a visited address would use):

       | The input's search                                        | The input ends as | The step on its rows ends as         |
       | --------------------------------------------------------- | ----------------- | ------------------------------------ |
       | Finds two files                                           | complete          | complete, both searched              |
       | Fails after its first file                                | error             | complete, one file searched, no note |
       | Stops at a limit after its first file                     | limited           | complete, one file searched, no note |
       | Finds nothing                                             | complete          | error, "No items to search"          |
       | Finds two files while the kept rows are over their budget | expired           | error, "No items to search"          |

       The location bar marks the input (`fd x (error) › rg TODO`); the result itself says complete.
     - **`watch` is too early to start a search** (Gemini 2, confirmed): a navigation takes the provider's watch before its scan (`ScanObservation`), so a navigation that is superseded afterwards has already called `Registry.watch`.
     - **URL helpers change an address** (measured). `normalize` turns `search://C:\src > rg(mode:regex) https?://x` into `…https?:/x`, another search that still reads, and `…rg a/../b` into `search://b`. Favorites normalizes a URL when it adds it and each time it loads its file. `dirname` and `basename` cut at any `/` in a line.
  4. **Part 4, rows as files (Medium)**: Astra 3 and Gemini 5 hold. `_files_of_rows` resolves rows in the registry's latest listing; `_chosen` already returns the listing the pane shows, which Copy and Delete resolve in. One difference from Astra 3: names that end with a dot or a space need no rule of their own here. A folder pane has the same defect, and the [TODO](../TODO.md) item fixes it at one boundary for every pane; refusing them in results alone would make a result behave unlike a folder.
  5. **Part 5, folder sizes (High)**: Gemini 4 and Astra 6 hold. `restart()` runs on every path change of either pane, clears every value and walks again: with a result of 10,000 folder rows, moving the other pane would read them all again. One correction to Gemini 4: the `dirname(url) == location` filter in `DirectoryPaneWidget.refresh_files` loses nothing, since `ListingModel.refresh_files` ignores the URLs and repaints or sorts again.
  6. **Part 6, `Ctrl+F` (Medium)**: Gemini 6 and Astra 7 hold. By reading, Astra 7 is true of folders today as well: the index covers the whole listing whatever the Filter Bar shows, and when the chosen file is filtered out, `open_directory` swallows the `ValueError` and the cursor stays where it was.
- **Recommendations**:
  1. **Part 1, a queue instead of the lock**: Go Up, Open, Back and Forward, when Qt dispatches them (a key or a double-click), run one at a time in that order on the pane's own worker. A command called by a command runs inline, as today. No other command is queued, `open_directory` included, so Go To and Favorites never wait.
  2. **The target**: set when a navigation takes its generation (`_begin_navigation`), replaced by the URL `_prepare_snapshot_navigation` navigates to, cleared when it shows, fails or is superseded. `go_up(pane, start=None)`: the Go Up command passes the target; History passes nothing and keeps starting from the folder shown.
  3. **One rule for stale keys**: a queued key is dropped, when its turn comes and again when it navigates, if a navigation from outside the queue began after the key was pressed. The model keeps the generation of the last such navigation; a key keeps the generation it was pressed at. This covers Astra 1 without tickets for every command.
  4. **History**: clear `_ignore_next_path_change` when a navigation that Back or Forward did not start begins (`before_location_change`). The path that equals the current entry is already no new entry.
  5. **Tests for part 1**: the five rows of the table, the first and third with the keys dispatched in one Qt turn; the other pane stays free meanwhile.
  6. **Part 2**: `ignore:off` passes `--no-ignore`, for Names and for Flat view: no `.gitignore`, `.ignore` or `.fdignore` applies. One meaning and one address form, `fd(ignore:off)`; [search.md](../docs/search.md) says so. Hidden entries are decision 6 below.
  7. **Part 3, the chain**: build the address from the inputs, never from `view.parent`: `fd` and `es` only first, `rg` after rows, `[]` for the shown items of an unfiltered folder (Gemini 2). The location bar shows the same chain. Backspace keeps going to where the search started, which is the same place unless another scope was chosen.
  8. **The syntax**: the line as typed in the strip, to the end of its step, with no quotes and no escapes. A step begins at ` > ` followed by `fd`, `rg`, `es` or `[`. The reader takes `>` only; the location bar shows `›`. The writer reads its own text back: a chain that does not come back the same has no address, as a step on selected items has none. A line with a space at an end has none either (only Everything keeps them, and Go To and the clipboard trim what they take). A prototype with 200,000 generated chains full of `>`, quotes, brackets and tool names: none read back as another chain, and 0.05% got no address (a line that itself holds ` > rg ` and the like).
  9. **The format's defaults** live in the address module, frozen, not in the strip's `DEFAULTS` (Astra 4). An address is bounded before any view is made, for example 8 steps and 2,000 characters.
  10. **Where a visited search starts**: when its navigation commits (the callback `_set_location` hands the model), by one rule for both cases: a view that never ran, or whose rows expired, runs when a pane shows it. Not on `watch`, `exists` or `resolve`.
  11. **The rerun**, fixed once in `_recapture`, for Ctrl+R too: an input that failed or was stopped ends the step as an error that names it; a limited input adds a note; an input that found nothing gives an empty complete result; the input is held (`watch`, `unwatch`) until its rows are captured.
  12. **Places that keep a location**:
      - **Session**: keep `location` as today, the folder, and add the address beside it. Restore visits the address when it reads, its searches are installed and its folder exists; else the folder, as today. An older version reads the same file, and nothing takes `dirname` of an address.
      - **Favorites**: never `normalize` a `search://` URL; its default name is the address. A result on selected items is refused with its reason, and a stored `view://<n>` counts as an invalid entry (Astra 4). Test it with `rg(mode:regex) https?://x`.
      - **Go To and the clipboard**: text with ` > ` is an address: no folder suggestions and no existence check; `open_directory` shows the reader's reason (Gemini 3).
  13. **The plug-in guide**: document addresses in [search.md](../docs/search.md) only. Publishing the grammar in [PlugIn.md](../PlugIn.md) makes it API, which [Roadmap 002](../Plan/Roadmap002.md) owns.
  14. **Part 4**: resolve rows in the listing the pane shows, through `_chosen`; bundled plug-ins use the public `fman.fs.resolve` (Gemini 5). Icons take the extension from the label and ask for a file's own icon only once its metadata is read (Gemini 5). The inventory test walks the registered command classes, not the source text: each is listed as working on rows or as refusing with its message, and a new command fails until listed. [search.md](../docs/search.md) says that Enter on a folder or an archive row leaves the result: Backspace then goes to the real parent folder, and Alt+Left returns.
  15. **Part 5, one rule for both kinds of pane**: the service asks each pane for the folders it shows (a folder's subfolders, a finished result's folder rows), keeps a value per path while some pane shows that folder, walks only folders without a value and refreshes every pane that shows one. It reads a result when the pane commits a listing of a finished run, not on the path change alone (Gemini 4). One walk per outermost row gathers the totals of the rows inside it; a walk cut short by the file limit, a link or an error marks the rows it did not finish the same way (Gemini 4, Astra 6). A total of several chosen rows counts each file once, by the rule Copy uses (`_without_descendants`).
  16. **Part 6**: `Ctrl+Shift+F` walks outermost folder rows that are no links and lists a file once (Gemini 6). Enter on a found file that the Filter Bar text hides clears that text, then places the cursor, in a folder too (Astra 7).
  17. **Part 7**: closing checks off the two [TODO](../TODO.md) bugs this plan fixes (Gemini 7); the bug of names that end with a dot or a space stays open there, outside this plan.
  18. **Order**: parts 1, 2, 4 and 6 first: small, independent and each releasable on its own. Then part 3, then part 5, which hold the larger changes.
- **Decisions for the Operator**: the design's five, then one new.
  1. The address syntax: yes, as recommendation 8 changes it.
  2. Flat view lists what `.gitignore` excludes: yes, and what `.ignore` and `.fdignore` exclude.
  3. Back during a load starts from the folder shown: yes.
  4. Open Explorer in a result: the folder that holds the cursor's row, for a folder row too, as it opens the pane's folder in a folder. An empty result opens its own folder, or says it has none below My Computer.
  5. P8 closes without code: yes.
  6. **New: hidden entries in Flat view while the pane hides hidden files.**
     - **`fd`'s rule (recommended)**: hidden files and folders are left out, and so are names that start with a dot. Fast, since `fd` skips those folders, and the same as the strip's Hidden toggle. The docs and the acceptance criterion say it; `Ctrl+.`, then Flat view, lists them.
     - **Always list hidden entries**: every file, whatever `Ctrl+.` says. The simplest, but the contents of `.git` are always in the list, and it drops the decision that Flat view takes the pane's state.
     - **Exactly what the pane shows**: a read per file before it is listed, or removing rows after their attributes are read.
- **Validation**: four session probes, outside the repository, on disposable folders; no application file was changed, so no test suite was run. `$p` is the session's `files` folder.

  ```powershell
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_navigation.py'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_fd.py'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_chain.py'],env=build._test_environment()))"
  python $p\fa007_address.py
  git --no-pager diff --check -- Plan\FSPaneArch007.md
  ```

  - `fa007_navigation.py`: the table of finding 1, in the `SearchStripIT` fixture with held scans and a slowed folder check; every variant is patched in the probe.
  - `fa007_fd.py`: the table of finding 2, with `.gitignore`, `.ignore`, `.fdignore`, dot names and Windows-hidden entries.
  - `fa007_chain.py`: the rerun outcomes, the two location bar texts and the History case.
  - `fa007_address.py`: a reader and writer of recommendation 8 with its round trip; 100,000 random texts raised nothing but its own refusal.
  - Not built: the queue, the address module and the size walker are recommendations, not code. The folder size and `Ctrl+F` findings rest on reading the code and on the earlier reviews' probes.
- **Responsiveness** (added later on 2026_12_08, on the operator's question after this review: where can the application respond faster): measured on 0.28.0 in the application window with isolated settings; a range is five runs after a warm-up. Two changes are worth making, both small and independent of the seven parts. The rest was checked and left.
  1. **Typing in the Search Strip waits more than it works (recommended)**. A typed line waits 150 ms for the next key (`DELAYS`). A search's first rows then wait until 50 ms after its start (`FIRST_PUBLISH`), even when a screen of rows is already in. From the key to the first rows on screen:

     | Typed once                                           |      Today |  50 ms delay | 50 ms delay, first rows when ready |
     | ---------------------------------------------------- | ---------: | -----------: | ---------------------------------: |
     | Everything, 10,000 results (a stand-in, 2 ms a page) | 217-238 ms |   126-151 ms |                          77-101 ms |
     | `fd`, `py` in this repository, 337 results           | 186-198 ms | Not measured |                         105-117 ms |
     | `fd`, `build` in this repository, 3 results          | 176-197 ms | Not measured |                           90-97 ms |
     | `fd`, `dll` in `C:\Windows`, 49,334 results          | 213-244 ms | Not measured |                         102-121 ms |

     - Everything with no delay at all: 24-27 ms. About 200 of today's 230 ms are the two waits.
     - The first-rows change alone does nothing for a search that ends within 50 ms, since its rows show at its end already (`fd` `py`: 190-204 ms). It helps a search that fills a screen early and goes on: Everything's first page, or `fd` on a large tree, which has 512 results 23-29 ms after it starts.
     - A typed burst, a letter every 90 ms: the longest pause of the Qt thread is 10-15 ms in every setting measured (Everything at 150, 50 and 0 ms; `fd` `dll` in `C:\Windows` at 150 and 50 ms). At 50 ms `fd` starts three searches instead of one. Each superseded one is killed, and the last completes as today (1.9-2.1 s).
     - **Recommendation 19**: Names and Everything wait 50 ms. Contents keeps 400 ms, since `rg` reads files. A run's first publication is due when `FIRST_ROWS` rows are in, or after `FIRST_PUBLISH` as today.
       - Not as soon as any row is in: the next publication is a second later (`PUBLISH_INTERVAL`), so three early rows would stand alone for a second.
       - Not without a delay: the stand-in returns 10,000 results, and one letter against a real database returns up to the row limit on every key. Not measured.
       - The gates: the `view.everything` and `view.fd.*` workloads keep their heartbeat limit, with the typed burst added to them.
  2. **Directory Size on: every navigation walks both panes again (recommended)**. Navigating in one pane while the other pane stands still:

     | The other pane shows           | Entered folder shown | Its sizes complete | Folder scans started |
     | ------------------------------ | -------------------: | -----------------: | -------------------: |
     | An empty folder                |               3-4 ms |           33-35 ms |                    3 |
     | This repository, 962,367 files |               3-4 ms |     1,228-1,325 ms |                    3 |

     - `restart()` runs on the path change. It clears every value, reloads both panes (the entered folder is scanned twice, the other pane's once) and walks the other pane's folders before the entered one's, on its single worker.
     - **Recommendation 20**, an addition to recommendation 15: a navigation walks only the folders without a value, which are the entered folder's. The other pane keeps its values. A pane is repainted (`refresh_files`), not reloaded; the reload stays for the one case `_receive` has, a folder that cannot be read. Recalculation on request is unchanged.
     - The walk itself is at Python's floor: 964,895 entries in 1.1-1.8 s, 1.2-1.9 microseconds an entry, the same as a bare `os.scandir` loop (1.0-1.6 s). The native scan lists 200,000 entries in about 40 ms (operator decisions, 2026-12-05), which gives about 0.2 s for this tree: an estimate, not a measurement. A candidate for the Rust items of the [TODO](../TODO.md), after recommendation 20, which removes most walks.
  3. **Checked, nothing to gain**:
     - Entering a local folder: 3-4 ms from the request to the folder shown. Open's folder check and `resolve` before the scan are reads that count on slow drives only, and there they already run off the Qt thread.
     - `views.is_shown` comparing two equal listings on the Qt thread: 0.8 ms at 200,000 rows, 4.8-5.2 ms at 1,000,000.
     - `fd` holding its first results back to sort them: its first output comes after 25-29 ms, or 16-18 ms with `--max-buffer-time=0`; 512 results after 26-29 ms against 23-26 ms (`*.dll` in `C:\Windows`, 37,007 results). Not worth a hidden flag.
     - Esc on a running Everything search: 49-50 ms, the cancel poll of `IpcClient.query` (measured for 0.28.0). An event would make it immediate; a small gain.
  4. **Known and unchanged**, not measured again: the native follow of a Delete (166-199 ms), the native metadata join and the batch delete of the [TODO](../TODO.md); the pause of large marked selections (61-88 ms), a known limit.
  5. **Validation**: five more session probes; no application file was changed, so no test suite was run. `$p` is the session's `files` folder. The three application probes ran once per setting, with the settings in environment variables.

     ```powershell
     python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_typing.py'],env=build._environment()))"
     python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_fdtyping.py'],env=build._environment()))"
     python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_dirsize.py'],env=build._environment()))"
     python $p\fa007_equal.py
     python $p\fa007_fdbuffer.py C:\Windows .
     git --no-pager diff --check -- Plan\FSPaneArch007.md
     ```

     - `fa007_typing.py` (Everything, a stand-in client): `FF_DELAY` and `FF_FIRST` as 150 and 0.05, 50 and 0.05, 50 and 0, 0 and 0. A first publication after 0 s equals the proposed rule here, since the first page holds 1,000 rows.
     - `fa007_fdtyping.py` (the bundled `fd`, read only): `FF_ROOT` the repository with `FF_QUERY` `py` and `build`, then `C:\Windows` with `dll`; `FF_DELAY` 150 or 50; `FF_RULE=1` patches the proposed rule into the probe.
     - `fa007_dirsize.py`: `FA_LEFT` empty, then the repository; Directory Size turned on in the probe.
     - `fa007_equal.py`: the comparison of two equal listings. `fa007_fdbuffer.py`: `fd`'s first output, and the size walk against a bare loop.

### Final Design - Claude Opus 5.5

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

The Initial Design with the three reviews. The operator accepted every
recommendation of the summary on 2026-12-08 ("Agree to all."): Fable's 20
recommendations, the additions from Gemini and Astra and the four decisions
below. Where this section and the Initial Design differ, this section holds.

#### Consolidated Design

**Decisions (operator, 2026-12-08)**

| Question                                    | Decision                                                                                   |
| ------------------------------------------- | ------------------------------------------------------------------------------------------ |
| Flat view while the pane hides hidden files | `fd`'s rule: hidden entries and names that start with a dot are left out                   |
| `ignore:off`                                | No ignore file applies (`--no-ignore`): `.gitignore`, `.ignore` and `.fdignore`            |
| Speed wins                                  | In this iteration: a 50 ms typing wait, first rows when a screen of them is in             |
| Open Explorer in a result                   | The folder holding the cursor's row; an empty result opens its folder or says it has none  |
| The address syntax                          | Fable's recommendation 8: the line as typed, no quotes; `>` read, `›` shown                |
| Back while a folder loads                   | Starts from the folder shown, as today                                                     |
| P8                                          | Closed without code                                                                        |

**1. Navigation**

- **Ordered keys**: Go Up, Open, Back and Forward, when the Qt thread dispatches
  them (a key, a double-click), run one at a time per pane, in dispatch order,
  on the pane's own worker thread. A command called by a command runs inline,
  as today; every other command keeps its thread, `open_directory` included,
  so Go To, Favorites, the clipboard path and fuzzy Find never wait. Commands
  opt in with a host-private class attribute, `_ordered = True`.
- **Stale keys**: the model counts the navigations that no ordered key starts
  (Go To, Favorites, the other pane, the Search Strip, a folder that is gone).
  A key keeps the count at its dispatch. It is dropped when its turn comes, and
  again when it navigates (`_begin_navigation`), if the count changed since.
- **The target**: set when a navigation takes its generation
  (`_begin_navigation`), replaced by the URL `_prepare_snapshot_navigation`
  navigates to, cleared when the navigation shows, fails or a newer one takes
  over. `DirectoryPane._target_location()` (host-private) returns it, else the
  location shown. `pane.get_path()` is unchanged.
- **Go Up**: `go_up(pane, start=None)`; the Go Up command passes the target,
  History passes nothing and starts from the folder shown.
- **History**: a navigation that Back or Forward did not start clears
  `_ignore_next_path_change` (`before_location_change`, with a per-thread mark
  for History's own navigations).

**2. Flat View**

- **One step builder**: `search_query.step_options(kind, line, state, folder,
  columns)` (pure) and `views.build_step(kind, line, scope, state, ...)`. The
  strip, Flat view and the address reader build their steps with them.
- **`ignore:off`** passes `--no-ignore`, for Names and Flat view. The toggle
  reads **Honor ignore files**.
- **Flat view**: a Names step with an empty line, `ignore` off and `hidden` as
  the pane shows hidden files when it opens: `C:\src > fd(ignore:off)`, or
  `C:\src > fd(hidden:on ignore:off)`. `fd` leaves out names that start with a
  dot unless hidden entries are on; the docs say so.

**3. Addresses**

- **The chain comes from the inputs**, never from `view.parent`: a step on shown
  items continues at its input's source; a folder step ends at its root; an
  Everything step at its `folder` option, or My Computer. `fd` and `es` are
  first steps only; `rg` is a first step (the folder's tree, or `[filter]`: the
  folder's shown items) or follows a step (its rows, with an optional
  `[filter]`). The location bar shows the same chain with ` › ` and the status;
  a step on selected items reads `[3 selected] rg TODO`. Backspace still goes
  to where the search started.
- **Syntax**: `source > [filter](hidden) tool(key:value ...) line > ...`.
  - The source is an absolute drive or UNC folder, or `My Computer` (`es` only).
  - A step begins at ` > ` followed by `fd`, `rg` or `es` (then a space, `(` or
    the end) or by `[`. The line is the strip's line as typed, to the end of its
    step: no quotes and no escapes.
  - In `[filter]`, `]]` is a `]`. `(hidden)` follows the brackets of a folder's
    shown items when that folder showed hidden entries.
  - The options are the toggles that differ from the format's defaults, frozen
    in `fman/impl/address.py`: `fd` `mode:glob case:smart recursive:on
    hidden:off ignore:on links:off`, `rg` `mode:literal case:smart
    recursive:on rows:lines`, `es` `match_case:off whole_words:off
    match_path:off regex:off`.
  - The reader takes `>` only. At most 8 steps and 2,000 characters, checked
    before any view is made.
- **A result has an address** when its chain reads back the same: format, parse
  and rebuild each step, then compare kind, line, options (but Everything's
  `columns`) and rows. No address for a step on selected items, a line with a
  space at an end, or a line that holds ` > fd` and the like.
- **Visiting** `search://<address>`: `SortedFileSystemModel._set_location`
  turns it into views (`views.open_address`): one per step, each the parent of
  the next with the filter as its origin, kept and **pending**. The pane shows
  the last. `SearchFileSystem`, registered beside `ViewFileSystem`, only reads:
  `exists` and `is_dir` parse, `resolve` returns the URL unchanged.
- **Where a search starts**: a view that is pending, or whose rows expired, runs
  when a pane shows it (`_set_location_main` calls `REGISTRY.shown`); not on
  `watch`, `exists` or `resolve`.
- **The rerun** (`_recapture`, for Ctrl+R too):
  - the input is held (`View.held`, which eviction skips) until its rows are
    captured;
  - an input that failed or was stopped ends the step as an error that names it;
  - a limited input adds a note;
  - an input that found nothing gives an empty, complete result;
  - a stopped step stops its input only when no pane shows that input.
- **Places that keep a location**:

  | Place                     | Behavior                                                                                        |
  | ------------------------- | ----------------------------------------------------------------------------------------------- |
  | Session                   | `address` is saved beside the folder (`location`) and visited when it reads, else the folder    |
  | Favorites                 | The address, never `normalize`d; its name is the address; a stored `view://<n>` is invalid      |
  | Add to Favorites          | Refused in a result without an address, with the reason                                         |
  | Go To, Go To clipboard    | Text with ` > ` is an address: no suggestions and no existence check                            |
  | Open Directory            | A malformed address shows the reader's reason; the pane stays                                   |
  | Location bar click        | Go To with the result's address                                                                 |
  | Remember Sort Settings    | Skips addresses, as it skips results                                                            |

- Addresses are documented in [search.md](../docs/search.md) only, not in
  [PlugIn.md](../PlugIn.md): the grammar is not API ([Roadmap 002](../Plan/Roadmap002.md)).

**4. Rows Act as Their Files**

- Core commands resolve rows in the listing the pane shows (`_chosen`, then
  `views.targets(urls, listing)`); the bundled plug-ins use the public
  `fman.fs.resolve`.
- **Open** resolves the row first: a folder or an archive row leaves the result
  for the real folder or the archive; Backspace then goes to the real parent
  folder and Alt+Left returns.
- **Icons**: the extension from the label; a file's own icon (folders, `.exe`,
  `.lnk`) only once its row's metadata is read; links, cloud placeholders and
  offline files keep the generic icon.
- **Commands**: Calculate file hash, Open with (each file once), Properties
  (rows of one folder, else the cursor's), Find blocking processes, Go to link
  target, Open Explorer (the folder that holds the cursor's row; an empty
  result opens its folder, or says it has none below My Computer), Show and
  Sort by directory size. Compare already works.
- **Inventory**: a test walks every pane command Core and the bundled plug-ins
  register; each is listed as working on rows, refusing with its message or
  not about rows. A new command fails the test until listed.

**5. Folder Sizes**

- **One rule for both kinds of pane**: the service asks each pane for the
  folders it shows: a folder's folder rows, or a finished result's folder rows
  in the listing shown. It reads them on its worker from the immutable
  listings.
- **Values per path**, kept while some pane shows the folder; only folders
  without a complete value are walked. Navigating walks the entered folder's
  folders; the other pane keeps its values. Recalculate walks all again.
- **Triggers**: a pane's path change, and a pane that commits a listing of a
  finished result (a host-private `rows_loaded` signal of the pane widget).
- **Repaint, not reload**: panes that show a changed value are refreshed
  (`refresh_files`); turning the feature off refreshes every pane.
- **One walk per outermost row** (`calculator.scan_folders`): the totals of the
  rows inside it come from the same walk. A walk cut short by the file limit
  marks those rows capped; an error marks the rows whose subtree had it; an
  outermost row that is a link or cannot be read leaves its inner rows to their
  own walks.
- **The Size column** reads a result's folder rows by their targets, for text
  and sorting; a result that no longer exists has none.
- **Show directory size** takes rows; a chosen folder inside another chosen
  folder is left out, so each file counts once. **Sort by directory size**
  works in results.

**6. `Ctrl+F` and `Ctrl+Shift+F`**

- **In a result**, `Ctrl+F` indexes the listing shown: its file rows by their
  labels, links included, every row it holds, each label once.
- **`Ctrl+Shift+F`** adds the files inside its outermost folder rows that are no
  links, as `label\sub\file.txt`, their hidden entries following `Ctrl+.`; a
  file listed as a row is not listed again.
- **Acceptance**, in folders too: a chosen file that the Filter Bar text hides
  clears the text, then takes the cursor. Leaving or closing the pane cancels
  indexing and acceptance, with or without metadata.

**7. Closing**

- P8 closes without code; [Flat View](FlatView.md) and this plan move to Done.
- The two [TODO](../TODO.md) bugs this plan fixes are checked off; the bug of
  names that end with a dot or a space stays open there.
- Docs: [search.md](../docs/search.md) (addresses, Flat view, `ignore:off`,
  Search Results, Find by Name, folder sizes and row commands). CHANGELOG.

**8. Typing Speed**

- Names and Everything wait 50 ms after a key (`DELAYS`); Contents keeps 400 ms.
- A run's first publication is due when `FIRST_ROWS` rows are in, or after
  `FIRST_PUBLISH` as today.

#### Review Decisions

- Accepted: Fable's recommendations 1 to 20; Gemini's additions (refresh result
  panes when Directory Size turns off, a Size column that tolerates a removed
  result, Open with each file once, icons from labels after metadata, outermost
  non-link folder rows in `Ctrl+Shift+F`); Astra's (an old favorite of a
  numbered result is invalid, displayed-listing targets, reveal a filtered
  row, union totals, bounds before views, Compare already works).
- Changed from the Initial Design: the lock becomes an ordered queue; the target
  is set earlier; the chain comes from inputs; quotes and `›` leave the syntax;
  searches start when shown; PlugIn.md gets no grammar.
- Rejected: Astra's refusal of names that end with a dot or a space in results
  only. A folder pane has the same defect; the [TODO](../TODO.md) item fixes it
  for every pane at one boundary (Fable 4).
- Rejected: a typed burst added to the `view.everything` and `view.fd.*`
  workloads. It changes the workloads' definitions and their history; Fable
  measured the burst (10-15 ms longest pause). The workloads are run again
  instead, and a Qt test pins that a burst keeps one search.
- Not taken: one worker for a whole chain (Astra 2). Each step's run still waits
  for its input's run, bounded by the 8-step limit; the outcomes and the hold
  are fixed.

#### Implementation Steps

1. Part 8: `DELAYS`, the first publication; the burst test.
2. Part 1: the ordered queue, stale keys, the target, `go_up`, History.
3. Part 2: `step_options`, `build_step`, `--no-ignore`, Flat view.
4. Part 4: row targets in Core and the plug-ins, Open, icons, the inventory.
5. Part 6: fuzzy Find in results, revealing a filtered row, the stale guard.
6. Part 3: `address.py`; the chain walk and `describe`; `open_address`,
   `SearchFileSystem`, `shown`; the rerun outcomes; session, Favorites, Go To,
   the clipboard, the location bar.
7. Part 5: `scan_folders`, the service, the Size column, the commands.
8. Part 7: docs, CHANGELOG, TODO, Final Implementation; Flat View and this plan
   to Done.

#### Validation Plan

- Unit, through `build._test_environment()`: `fman_unittest.test_address` (new),
  `test_views`, `test_search_query`, `test_find_files`, `test_directory_size`,
  `test_search_file_fuzzy`, `test_favorites`, `impl.test_session`,
  `impl.plugins.test_command_registry` where it exists, and
  `core.tests.commands.test___init__`, `core.tests.commands.test_goto`.
- Qt (`qt_runner`): `SearchStripIT` and the model tests for navigation,
  addresses, folder sizes, archive rows and the burst.
- `python build.py doc`; `git --no-pager diff --check`.
- Performance: `view.everything` and `view.fd.large`, against 0.28.0.

## Implementation

### Implementer - Claude Opus 5.5

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Changes**, by part of the [Final Design](#final-design---claude-opus-55):
  1. **Navigation**:
     - [navigation.py](../src/main/python/fman/impl/navigation.py): `ordered_stamp()` and the
       `ordered(stamp)` context.
     - [command_registry.py](../src/main/python/fman/impl/plugins/command_registry.py): a command
       with `_ordered` dispatched on the Qt thread joins its pane's `_Ordered` queue (one worker
       thread per pane, held weakly); a stale key is dropped at its turn.
     - [model](../src/main/python/fman/impl/model/__init__.py): the target, a (generation, URL)
       pair, is set in `_begin_navigation`, replaced in `_prepare_snapshot_navigation` and settled
       when the navigation shows, fails or is superseded. `outside_navigations` counts the
       navigations without a stamp; a stale stamp makes `_begin_navigation` return None.
     - `DirectoryPane._target_location()` and `_navigation_stamp()` (host-private), with the
       widget's `get_target_location()` and `navigation_stamp()`.
     - Core: `_ordered = True` on Go Up, Open, Back and Forward; `go_up(pane, start=None)`;
       History marks its own navigations per thread, and any other navigation clears
       `_ignore_next_path_change` (`History.navigation_began`).
  2. **Flat view**: `search_query.step_options` and `views.build_step` build every step; the
     strip's own `options()` is gone. `ignore` off passes `--no-ignore`; the toggle reads **Honor
     ignore files**. Flat view is `flat_step(hidden)`, built from the address defaults;
     `FLAT_OPTIONS` is gone.
  3. **Addresses**:
     - New [address.py](../src/main/python/fman/impl/address.py): the grammar, the frozen
       `DEFAULTS`, `Stage` and `Address`, one writer (`write`) and one reader (`parse`) that
       raises with the reason; 8 steps and 2,000 characters at most.
     - [views.py](../src/main/python/fman/impl/views.py): `PENDING`, `View.held` (eviction skips
       it), `Registry.shown`, the rerun outcomes (`_rerun_chain` and `_recapture` return the
       input, a failure and notes), `describe` and `_chain` from the inputs, `address_of` (write,
       read back and rebuild), `check_address`, `open_address`, the read-only `SearchFileSystem`
       and `NO_ADDRESS`.
     - The model turns `search://` into views and has a shown view run (`REGISTRY.shown`).
     - Core: Open Directory refuses a malformed address with its reason; Go To and Go to
       clipboard path take text with ` > `; a click on a result's location bar opens Go To with
       its address; Remember Sort Settings skips addresses.
     - [session.py](../src/main/python/fman/impl/session.py) saves `address` beside `location`
       and visits it when it reads, its searches are installed and its folder exists.
     - Favorites keep an address as written, refuse a stored `view://` and name it by its text;
       Add refuses a result without an address with `NO_ADDRESS`.
  4. **Rows act as their files**: `views.targets(urls, listing)` and `views.folder_targets`. Core
     resolves rows (`_files_of_rows`, `_row_target`); Open resolves a row first; Open with, View,
     Edit, Go to link target, Open in Explorer (`_result_folder`), Go to root of current drive,
     Properties (`_result_action`), Calculate file hash and Find blocking processes work on rows.
     Icons read a result's labels (`ListingIcons._place`); a row's own icon waits for its
     metadata. `ResultCommandsTest` lists all 113 pane commands with their behavior in a result.
  5. **Folder sizes**: [calculator.py](../src/main/resources/base/Plugins/Core/core/directory_size/calculator.py)
     has `scan_folders`, `outermost` and `walk_folders`; `scan_parents` is gone. The
     [service](../src/main/resources/base/Plugins/Core/core/directory_size/__init__.py) asks each
     pane for its shown folders (`shown_folders`), keeps values per path while shown, walks only
     the missing ones, refreshes only the panes a delivery changes and refreshes every pane when
     turned off. The widget's `rows_loaded` signal starts a job when a pane's listing changed. The
     Size column, Show directory size and Sort by directory size read rows by their targets.
  6. **`Ctrl+F` and `Ctrl+Shift+F`**: `indexer.index_result` lists a result's file rows by label,
     each once, and the files inside its outermost folder rows. `_reveal` clears the Filter Bar
     text that hides a chosen file. The stale guard is always on.
  7. **Closing**: [search.md](../docs/search.md) (an Addresses section, Search Results, Flat view,
     ignore files, Find by Name), [tools.md](../docs/tools.md), CHANGELOG and the two
     [TODO](../TODO.md) bugs checked off. The move to Done waits for the implementation review.
  8. **Typing speed**: `DELAYS` is 50 ms for Names and Everything (150 ms before); the first
     publication is due at `FIRST_ROWS` (512) rows or after `FIRST_PUBLISH`.
- **Tests added or changed**: `test_address` (new: examples, defaults, every error, 5,000 random
  round trips); `test_views` (first rows, addresses, rerun outcomes, `ResultCommandsTest`);
  `test_command_registry.OrderedKeysTest`; Core `HistoryTest`, `GoUpTest`, `ViewTargetsTest` and
  `GoToClipboardPathTest`; `test_goto.GoToAddressTest`; `test_search_query.StepOptionsTest`;
  `test_find_files.FlatViewTest`; `test_session`; `test_favorites`;
  `test_search_file_fuzzy.ResultIndexTest`; `test_directory_size`; Qt `SearchStripIT` (three
  navigation tests, the typed burst, an address, folder sizes in a result, a hidden found file)
  and `DirectorySizeIT`.
- **Deviations**:
  - Order: addresses (part 3) came before rows (part 4), whose commands use the chain helpers.
  - The writer is `address.write`; the Initial Design called it `format`.
  - Enter on an archive row has a unit test, not a Qt test: `ViewTargetsTest` checks that Open
    opens the row's file and that the archive listener browses it.
  - `_reveal` and the stale guard also run with metadata off. An in-memory index (a folder's
    listing or a result) no longer runs as a Task: it reads no disk.
  - Directory Size: a folder's read error no longer marks its rows (the `scan_parents` fallback);
    each row has its own result. `rows_loaded` starts a job only when the pane's listing object
    changed, so a repaint of the same listing walks nothing.
  - Icons keep the place of the last listing only, not one per location: found in validation, a
    per-location cache grew with every folder of a session.
  - Two test stubs gained the methods the new code calls: `PaneWidget.get_filter_text`
    (`SearchFileMetadataIT`) and `_place` (`test_listing`).
- **Acceptance Criteria**:

  | Criterion                                             | Met by                                                               |
  | ----------------------------------------------------- | -------------------------------------------------------------------- |
  | Navigation keys during a slow load                    | `SearchStripIT`: three navigation tests; `OrderedKeysTest`           |
  | Flat view lists every file, hidden as the pane shows  | `FlatViewTest`; `StepOptionsTest`                                    |
  | Addresses from Go To, Favorites, clipboard, restart   | `GoToAddressTest`, `test_favorites`, `test_session`, `SearchStripIT` |
  | Back to an expired result runs it again               | `test_views`                                                         |
  | Reader and writer round-trip; malformed refuses       | `test_address`; `GoToClipboardPathTest`                              |
  | Rows: icons, archive, commands, inventory             | `ViewTargetsTest`; `ResultCommandsTest`                              |
  | Folder sizes in results; nothing runs when off        | `test_directory_size`; `DirectorySizeIT`; `SearchStripIT`            |
  | `Ctrl+F` and `Ctrl+Shift+F` in results                | `ResultIndexTest`; `SearchStripIT`                                   |
  | Focused tests pass; docs and CHANGELOG                | Below                                                                |

- **Validation Results**, all through `build._test_environment()`:
  - Unit, 16 modules: 705 tests, OK (3 skipped, as before).

    ```powershell
    python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_address','fman_unittest.test_search_query','fman_unittest.test_find_files','fman_unittest.test_everything','fman_unittest.test_search_files','fman_unittest.test_directory_size','fman_unittest.test_search_file_fuzzy','fman_unittest.test_favorites','fman_unittest.test_calculate_file_hash','fman_unittest.test_listing','fman_unittest.test_process_pane','fman_unittest.impl.test_session','fman_unittest.impl.plugins.test_command_registry','core.tests.commands.test___init__','core.tests.commands.test_goto'],env=build._test_environment()))"
    ```

  - Qt, 12 classes: 175 tests, OK (1 skipped). `SearchFileMetadataIT`, `SearchFileSyntaxIT` and
    `SearchStripIT` twice more: 41 tests, OK both times.

    ```powershell
    python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner','fman_integrationtest.test_qt.SortedFileSystemModelIT','fman_integrationtest.test_qt.DirectorySizeIT','fman_integrationtest.test_qt.EverythingFoldersIT','fman_integrationtest.test_qt.EverythingIT','fman_integrationtest.test_qt.FavoritesManagerIT','fman_integrationtest.test_qt.MainWindowIT','fman_integrationtest.test_qt.ProcessPaneIT','fman_integrationtest.test_qt.RoadmapCommandsIT','fman_integrationtest.test_qt.SearchFileMetadataIT','fman_integrationtest.test_qt.SearchFileSyntaxIT','fman_integrationtest.test_qt.SearchStripIT','fman_integrationtest.test_qt.SnapshotFilterBarIT'],env=build._test_environment()))"
    ```

  - Plug-in integration, 4 modules (`test_calculate_file_hash_plugin`,
    `test_checksum_files_plugin`, `test_favorites_plugin`, `test_plugin`): 19 tests, OK
    (1 skipped).
  - `python build.py doc`: built. `git --no-pager diff --check`: clean.
  - Performance: `python src/performancetest/run.py suite --full --test view.fd.large --test
    view.everything`, three fresh processes each, against their last records (0.25.0 and
    0.27.0), medians:

    | Measure                                     | Before   | Now      |
    | ------------------------------------------- | -------- | -------- |
    | `view.everything` first rows paint          | 63.5 ms  | 29.8 ms  |
    | `view.everything` Enter to first rows       | 73.7 ms  | 39.1 ms  |
    | `view.everything` Enter to all 10,000 rows  | 86.3 ms  | 89.3 ms  |
    | `view.fd.large` first rows paint            | 26.9 ms  | 13.0 ms  |
    | `view.fd.large` Enter to first rows         | 169.6 ms | 162.5 ms |
    | `view.fd.large` Enter to all 200,000 rows   | 670.3 ms | 652.5 ms |
    | `view.fd.large` longest UI pause            | 11.2 ms  | 12.1 ms  |

    The rest of both workloads is unchanged within noise.
  - Not run: the full `python build.py test` suite (not requested).

### Implementation Review - Gemini 4 Neon

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested
- **Findings**:
  1. **`CalculateFileHashBy` fails in search results despite being visible and listed under `ROWS` (High)**. `CalculateFileHash.__call__` resolves search-result rows with `url = _file_of(url)`, and `CalculateFileHashBy` inherits `is_visible()` (returning `True` in `view://`) and is listed under `ROWS` in [ResultCommandsTest](../src/unittest/python/fman_unittest/test_views.py), but `CalculateFileHashBy.__call__` ([calculate_file_hash/__init__.py](../src/main/resources/base/Plugins/CalculateFileHash/calculate_file_hash/__init__.py)) omits `_file_of(url)`. Verified in a probe: invoking **Calculate file hash by** on a result row fails with `'Hashing is available only for local files.'`.
  2. **`Ctrl+Shift+F` (`index_result`) aborts the entire search when one folder row is missing or unreadable (High)**. `index_result` ([search_file_fuzzy/indexer.py](../src/main/resources/base/Plugins/SearchFileFuzzy/search_file_fuzzy/indexer.py)) calls `_build_local_index` for each outermost folder row without catching `OSError`. Because `_build_local_index` re-raises root `OSError`, one deleted or permission-denied folder row (such as `System Volume Information` in an Everything result) aborts the entire `Ctrl+Shift+F` run and discards all other file and folder rows. Verified in a probe.
  3. **`OpenInRightPane` / `OpenInLeftPane` does not open archive rows or reveal file rows in the other pane (Medium)**. [ResultCommandsTest](../src/unittest/python/fman_unittest/test_views.py) lists `open_in_left_pane` and `open_in_right_pane` under `ROWS`, and `_OpenInPaneCommand` ([core/commands/__init__.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py)) passes the raw `view://<n>/<key>` cursor URL to `open_directory`. Verified in Qt: on a folder row it opens the real folder, but on an archive row (`pack.zip`) `ArchiveOpenListener` skips `view://` and opens `view://<n>` instead of `zip://...`, and on a file row (`sub\d.cpp`) it opens `view://<n>` instead of revealing `d.cpp` in `file://.../sub`.
  4. **Directory Size does not repaint to `'...'` when toggled on or recalculated (Medium)**. `set_enabled(False)` refreshes every pane (`pane._widget.refresh_files(())`), but `set_enabled(True)` and `update(recalculate=True)` ([core/directory_size/__init__.py](../src/main/resources/base/Plugins/Core/core/directory_size/__init__.py)) do not. Verified in Qt: while a scan is in progress or blocked, `_text_cache` stays `''` on enable and keeps old sizes on Recalculate until a scan publishes.
  5. **Minor `address.parse` input and error-message edges (Low)**. In [address.py](../src/main/python/fman/impl/address.py):
     - `_TOOL` uses `re.S` and `parse` does not reject `\r`, `\n` or `\0`, allowing multi-line addresses.
     - Malformed options such as `C:\src > fd(hidden:on)foo` or `C:\src > fd(hidden:on` backtrack past the optional group and report `Unknown tool "fd": use fd, rg or es.` instead of an options-syntax error.
     - Double spaces after a tool (`C:\src > fd  *.cpp`) produce `step.query == ' *.cpp'`, which makes `address_of` return `None` on the resulting view.
  6. **Line endings (Low, non-blocking)**. `git diff --check` warns that [explorer_properties.py](../src/main/resources/base/Plugins/Core/core/commands/explorer_properties.py) has LF line endings where CRLF is expected.
  - **What verified cleanly**: all 705 unit tests, 175 Qt integration tests, 19 plug-in integration tests and `python build.py doc` pass. Ordered per-pane navigation (`_Ordered`, `_target_location`, stale-key stamps and History), `FlatView` address round-trips (`C:\src`, `C:\`, `\\server\share\docs`), `_reveal` under a 50 ms slow projection (`_pending_cursor` handles the async clear cleanly), `ListingIcons` streaming metadata guard, `calculator._outermost` and nested folder walks, and the `docs/search.md` / `docs/advanced.md` / `CHANGELOG.md` updates all verified cleanly.
- **Big-Picture Assessment (Closing the Grand Plan, Modules 1–9)**:
  - **Architecture achieved**: across Modules 1–9 (`DirectoryEnumerator001` through `FSPaneArch007`), every pane surface—local folders, archives, drives, processes, `fd`, `rg` and Everything—now runs on one immutable columnar `Listing` table with native Rust scan/sort/filter, one Change Journal with incremental `follow()`, one Search Strip and one reproducible text address grammar. Generators, shapers and actions stay cleanly separated, Qt stays off the disk, and first-paint latency for generated views dropped by half.
  - **Clean scope boundaries**: deferring the public Virtual Folder plug-in API to [Roadmap 002](../Plan/Roadmap002.md) (preserving 1.7.5 compatibility for UI Demos and third-party plug-ins), parking deeper throughput work for free-threaded Python or Rust and closing P8 without speculative file-ID machinery kept the implementation simple and maintainable.
  - **Carry-forward debts (non-blocking for closing)**:
    - [views.py](../src/main/python/fman/impl/views.py) (~2,320 lines) is cohesive today, but when [Roadmap 002](../Plan/Roadmap002.md) designs the public Virtual Folder API, splitting it along its natural seams (`sink`/`run`, `follow`, `registry`/`fs`, `columns`) will make the public boundary cleaner.
    - Host-private hooks used by Core and bundled plug-ins (`_ordered`, `_target_location`, `_navigation_stamp`, `rows_loaded`, `fman.impl.views`, `fman.impl.address`) remain intentionally internal until Roadmap 002 priority 5.
    - Remaining known limits (trailing-dot/space Windows paths, 199k-mark pause and Rust offloading for metadata join and Delete compaction) are transparently tracked in [TODO.md](../TODO.md).
    - When moving this plan and [Flat View](FlatView.md) to `Done/` after fixing the items below, also update the links in [Plan.md](../Plan.md), [TODO.md](../TODO.md) and [Roadmap 002](../Plan/Roadmap002.md) from `Plan/FSPaneArch007.md` to `Done/FSPaneArch007.md`.
- **Required Changes**:
  1. Resolve `url = _file_of(url)` in `CalculateFileHashBy.__call__` ([calculate_file_hash/__init__.py](../src/main/resources/base/Plugins/CalculateFileHash/calculate_file_hash/__init__.py)) with a unit test in `test_calculate_file_hash`.
  2. Skip unreadable or missing folder rows (`except OSError: continue`) in `index_result` ([search_file_fuzzy/indexer.py](../src/main/resources/base/Plugins/SearchFileFuzzy/search_file_fuzzy/indexer.py)) so one bad folder row does not abort `Ctrl+Shift+F`, with a unit test in `test_search_file_fuzzy`.
  3. Resolve cursor row targets (`_row_target`) in `_OpenInPaneCommand.__call__` ([core/commands/__init__.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py)) when `source_pane is self.pane` so `Ctrl+Left` / `Ctrl+Right` on an archive row browses the archive and on a file row reveals it in its folder in the other pane, with a unit test in `core.tests.commands.test___init__`.
  4. Refresh live panes (`pane._widget.refresh_files(())`) when `DirectorySizeService.set_enabled(True)` or `update(recalculate=True)` clears/starts folder size scans ([core/directory_size/__init__.py](../src/main/resources/base/Plugins/Core/core/directory_size/__init__.py)), with a focused test in `test_directory_size` or `DirectorySizeIT`.
  5. Reject `\r`, `\n` and `\0` in `address.parse` and give a clear error for unclosed or trailing-text option parentheses (`fd(hidden:on`, `fd(hidden:on)foo`) in [address.py](../src/main/python/fman/impl/address.py), with unit tests in `test_address`.
- **Validation Run**:
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_address','fman_unittest.test_search_query','fman_unittest.test_find_files','fman_unittest.test_everything','fman_unittest.test_search_files','fman_unittest.test_directory_size','fman_unittest.test_search_file_fuzzy','fman_unittest.test_favorites','fman_unittest.test_calculate_file_hash','fman_unittest.test_listing','fman_unittest.test_process_pane','fman_unittest.impl.test_session','fman_unittest.impl.plugins.test_command_registry','core.tests.commands.test___init__','core.tests.commands.test_goto'],env=build._test_environment()))"`: 705 tests, OK (3 skipped).
  - `python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'SortedFileSystemModelIT',q+'DirectorySizeIT',q+'EverythingFoldersIT',q+'EverythingIT',q+'FavoritesManagerIT',q+'MainWindowIT',q+'ProcessPaneIT',q+'RoadmapCommandsIT',q+'SearchFileMetadataIT',q+'SearchFileSyntaxIT',q+'SearchStripIT',q+'SnapshotFilterBarIT'],env=build._test_environment()))"`: 175 tests, OK (1 skipped).
  - `python -c "import build,subprocess,sys; p='fman_integrationtest.impl.plugins.'; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q',p+'test_calculate_file_hash_plugin',p+'test_checksum_files_plugin',p+'test_favorites_plugin',p+'test_plugin'],env=build._test_environment()))"`: 19 tests, OK (1 skipped).
  - `python build.py doc`: OK (exit 0).
  - `git --no-pager diff --check`: clean (LF/CRLF notice on `explorer_properties.py`).
  - Targeted Python and Qt probes reproducing Findings 1–5 and verifying `FlatView` address round-trips, `_reveal` under a 50 ms projection, `ListingIcons` streaming guard and `calculator._outermost`.

### Implementation Review - Claude Fable 5.2

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Fable 5.2
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested, all small. The implementation does what the Final Design says, and the cases I measured in the design review now hold. I found three new defects (findings 1 to 3) and confirm Gemini's. None can damage files: everything this iteration adds reads, navigates or launches. Probes ran on the working tree in real panes (the `SearchStripIT` fixture) and in the application window.
- **Findings**:
  1. **A tracked navigation that ends without showing keeps its target (Medium)**. It breaks the acceptance criterion "a failed or superseded navigation leaves the next Backspace starting from the folder shown".
     - Navigations from Favorites and the other windows (`fman.impl.ui.session.navigate`) carry a request. It fails after 30 s, and it is cancelled when its window closes. The model then drops the navigation but not its target: the exits that test `request.active` (`set_location`, `_finish_snapshot_navigation`, `_set_location_main`) and a scan refused by `begin_initialization` do not settle it. The test of a failed navigation covers the untracked one only.
     - Measured: the pane shows `x`; a tracked navigation to `x\slow` is held in its scan, then its request ends.

       | The request ends by           | Folder shown | Target afterwards | After one Backspace | Expected          |
       | ----------------------------- | ------------ | ----------------- | ------------------- | ----------------- |
       | Failing (the 30 s timeout)    | `x`          | `x\slow`          | `x`                 | The parent of `x` |
       | Cancelled (its window closed) | `x`          | `x\slow`          | `x`                 | The parent of `x` |

     - For the user: after a favorite on an unreachable share times out, Backspace goes to that share's parent folder, another wait, not to the parent of the folder on screen.
  2. **Enter on a file holds the pane's next keys until the file has launched (Low)**. Open is ordered as a whole, so a launch (`ShellExecute`, or reading a shortcut's target) keeps the pane's queue. Measured with a launch that takes 1.0 s: Enter on the file, then Backspace, goes up after 1.01 s. In 0.28.0 each key had its own thread and Backspace went up at once. A shortcut to an offline share or a program slow to start are the real cases. Only Open's folder check and navigation need the order.
  3. **Directory Size: a navigation waits for the other pane's walk (Low)**. Sizes of the entered folder, after a navigation in one pane while the other shows this repository (962,367 files):

     | The other pane's sizes |         0.28.0 |            Now |
     | ---------------------- | -------------: | -------------: |
     | Complete               | 1,230-1,325 ms |       33-35 ms |
     | Still being walked     | 1,230-1,325 ms | 1,294-1,306 ms |

     - No regression, and the first row is the gain recommendation 20 asked for. The second row is what is left: a job walks the panes in their fixed order, and the pane that navigated is often not in that job at all. Its listing commits after the path change, so its folders come with `rows_loaded`, queued behind the other pane's walk.
  4. **The address reader keeps a line it should trim, and a line break (Low)**. Gemini 5, confirmed by running the reader, with one addition.
     - `C:\src > fd  *.cpp` (two spaces) and `C:\src > fd *.cpp ` (a space at the end) read with the space in the line. The search runs, but its result has no address: it cannot be a favorite and a restart opens its folder. The strip trims the lines of `fd` and `rg`; the reader should too. Everything's line stays as typed.
     - `C:\src > fd a` followed by a line break and `b` reads as one line. `fd(hidden:on` and `fd(hidden:on)foo` say `Unknown tool "fd"`.
  5. **The inventory is a list, not a check (Low)**. `ResultCommandsTest` proves that every command is listed, not that its entry is true.
     - Two of its 30 "rows" entries do not work on rows: Gemini 1 (**Calculate file hash by**) and Gemini 3 (**Open in left pane**, **Open in right pane**), both confirmed by reading.
     - `select_same_extension` is listed as not about rows, but it reads the rows' keys. In a result of names it selects 3 of 3 `.cpp` rows. In a result of lines (`a.cpp:1`, `sub|d.cpp:2`) it selects 1 of 2: the extension it compares is `.cpp:1`. In results since 0.26.0, and one line to fix: take the extension from the label.
  6. **Documentation (Low)**.
     - The Core plug-in's [README](../src/main/resources/base/Plugins/Core/README.md#directory-sizes), which [tools.md](../docs/tools.md) links, still says "Enabling, navigating or running Recalculate starts a fresh scan", "without a cross-location cache" and "Only local `file://` directories are scanned". Navigation now keeps the sizes still shown, and results have sizes.
     - The Find Files panel form still passes `--no-ignore-vcs` for its **Honor .gitignore** switch (`find_files/engine.py`), and its README says so. The Search Strip's toggle now passes `--no-ignore`. Two switches that look alike in one plug-in now differ. Correct as documented; a decision for later (below).
  7. **Tests (Low)**. No test asks a result made in the Search Strip for its address: every address test builds its steps from the address module's defaults. The probe shows they have one (`<root> > fd cpp`, `<root> > fd cpp > [d] rg TODO`). It matters because `options_of` refuses a toggle the format does not know: a toggle added to the strip later would silently leave every result without an address.
- **Checked and Found Right**:
  - **Tests**: 705 unit tests OK (3 skipped) and 175 Qt tests OK (1 skipped), with the Implementer's two commands.
  - **Navigation**: the three `SearchStripIT` navigation tests pass, and they are the rows of my design review's table. The queue, the stamp and History's own-navigation mark read as designed.
  - **The rerun** (`fa007_chain.py`, run again), the table of my design review as it is now:

    | The input's search                                        | The input ends as | The step on its rows ends as                               |
    | --------------------------------------------------------- | ----------------- | ---------------------------------------------------------- |
    | Finds two files                                           | complete          | complete, both searched                                    |
    | Fails after its first file                                | error             | error, "Its input failed: fd x", nothing searched          |
    | Stops at a limit after its first file                     | limited           | complete, one file searched, "Its input was limited: fd x" |
    | Finds nothing                                             | complete          | complete, "No items to search"                             |
    | Finds two files while the kept rows are over their budget | expired once read | Both files searched: the input's rows are held             |

  - **Addresses**:
    - Lines with `/`: `rg(mode:regex) TODO|https?://x`, `rg(mode:regex) TODO|a//b` and `rg TODO a/../b`, opened through `open_directory`, run as written, and their results give back the same address.
    - The real reader and writer on 200,000 generated chains: 197,458 read back the same; the other 2,542 read as another chain or not at all, which `address_of` turns into no address. On 200,000 random texts: 197,770 are refused with a reason, 2,230 read, and every one of those reads the same after it is written again. Nothing raised but `ValueError`.
    - The nine examples of [search.md](../docs/search.md) and [advanced.md](../docs/advanced.md) read back as written.
    - **Edit search** on a result made from an address opens with its line, scope and toggles. Flat view gives `<root> > fd(ignore:off)`, and `fd(hidden:on ignore:off)` when the pane shows hidden files.
  - **Rows**: on the row `sub\d.cpp`, F4 and F3 get the file, **Open selected files** gets `<root>\sub\d.cpp`, and **Open in Explorer** opens `<root>\sub`.
  - **Speed**, in the application window, five runs after a warm-up, against my records of 0.28.0 above:

    | Measure                                                                           |         0.28.0 |          Now |
    | --------------------------------------------------------------------------------- | -------------: | -----------: |
    | Everything, a key to the first rows (10,000 results, a stand-in)                  |     217-238 ms |     80-92 ms |
    | `fd`, a key to the first rows, `py` in this repository                            |     186-198 ms |    97-112 ms |
    | `fd`, a key to the first rows, `dll` in `C:\Windows`                              |     213-244 ms |   102-118 ms |
    | Longest pause of the Qt thread in a typed burst, Everything                       |     10.5-15 ms | 12.0-12.3 ms |
    | Longest pause of the Qt thread in a typed burst, `fd` `dll`                       |       10-15 ms | 13.8-18.5 ms |
    | Directory Size on: sizes of the entered folder, the other pane on this repository | 1,230-1,325 ms |     34-35 ms |
    | Directory Size on: folder scans started by a navigation                           |              3 |            1 |

    The `fd` burst pause is three bursts; its highest, 18.5 ms, is above one frame. Worth a look in the next run of the performance suite, not a change now.
  - **Gemini's findings**: 1, 3, 5 and 6 confirmed (by reading, and 5 by running the reader). 2 and 4 agree with the code as I read it; I did not run them again.
  - **Left as it is**:
    - An address visited again makes new views: five visits of a two-step address left 10 views, and their rows are kept five times until the retention budget expires the oldest. Simple, and bounded by that budget.
    - By reading, not reproduced: if a navigation from outside begins in the instant between a Back key's turn and its own navigation, History has already moved its position. A window of microseconds.
- **The Grand Plan as It Closes**:
  - **Delivered**: one immutable table behind every pane (folders, archives, drives, processes and results). The scan and the Filter Bar are native. The journal is the one path of changes. Three generators (`fd`, `rg`, Everything) give results that chain, follow the application's own changes, take Copy, Move, Rename and Delete with a check of every target, have an address that runs them again and now behave as folders for navigation, icons, sizes and Find by Name.
  - **Data safety held**: this iteration adds no path that changes files, and an address holds no action. The commands that change files still resolve rows in the listing the pane shows and check each target first.
  - **Closed by decision, not by code**: the incremental view (P3), the plug-in API (P7), identity (P8), column filtering ([Filter Files 003](../Plan/FilterFiles003.md)) and further speed (free-threaded Python or Rust).
  - **What the next efforts inherit** ([Roadmap 002](../Plan/Roadmap002.md); nothing to change now):
    1. **The API's real inventory is larger than P7's list**. Outside their tests, the bundled plug-ins import 19 host-internal modules (50 imports) and reach `pane._widget` 24 times. This iteration added `fman.impl.address`, the ordered-key mark (`_ordered`), `_target_location`, `rows_loaded` and `_hidden_files_shown`. That list is what a third-party plug-in cannot do today.
    2. **Rows and files**. Each command has to remember to turn rows into files, and six places work out "root plus label" on their own (`_target_url`, `folder_targets`, `ListingIcons._place`, `directory_size.shown_folders`, `index_result`, `items_of`). Two commands were missed in this iteration (finding 5). The API should hand a command its files, with the rows beside them, so a new command cannot forget.
    3. **`views.py` holds seven concerns in 2,412 lines** (rows and runs, following changes, the registry, targets, addresses, the two file systems, columns). Split it when the API draws its boundary, as Gemini says.
    4. **Two search UIs**: the panel forms (Find files, Search files) and the Search Strip, which now differ in what the ignore switch means (finding 6). Retire the forms or align them.
    5. **Speed**: the three native items of the [TODO](../TODO.md) and the Directory Size walk (964,895 entries in 1.1-1.8 s, at Python's floor) are the candidates for Rust.
- **Required Changes**:
  1. **The target** (finding 1): a target counts only while its navigation is alive. The simplest is one rule where it is read: `get_target_location` ignores the target when the newest navigation's request is no longer active. Test both ends of the table.
  2. **Gemini's required changes 1 to 3** (hash by, a missing folder row in `Ctrl+Shift+F`, open in the other pane): they are the entries of the inventory that are wrong, or lose a whole search.
- **Recommended, Each Small**:
  3. **Open** (finding 2): keep Open's place in the queue for its folder check and its navigation; hand a file to `open_file` on a thread of its own, as before. Test: Enter on a file whose launch is held, then Backspace goes up meanwhile.
  4. **Directory Size** (finding 3): a job lists the folders of the pane that asked first. Test: with the other pane's walk held, the entered folder's sizes arrive.
  5. **The reader** (finding 4, with Gemini's required change 5): trim the lines of `fd` and `rg`; refuse line breaks; say what is wrong with unclosed options.
  6. **`select_same_extension`** (finding 5): the extension of the row's label. Gemini's required change 4 (repaint when sizes turn on or are recalculated) belongs here too.
  7. **One assertion** (finding 7): `test_contents_searches_the_shown_items_of_a_view` also asks both results for their addresses.
  8. **The Core README** (finding 6): its Directory Sizes section as the feature now works.
  9. **Closing**, as Gemini lists: the links in [Plan.md](../Plan.md), [TODO](../TODO.md) and [Roadmap 002](../Plan/Roadmap002.md) when this plan and [Flat View](FlatView.md) move to Done; and the inherited items 1, 2 and 4 above as notes in [Roadmap 002](../Plan/Roadmap002.md), if the operator wants them kept.
- **Validation**: no application file was changed. `$p` is the session's `files` folder; the probes are disposable and outside the repository.

  ```powershell
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_address','fman_unittest.test_search_query','fman_unittest.test_find_files','fman_unittest.test_everything','fman_unittest.test_search_files','fman_unittest.test_directory_size','fman_unittest.test_search_file_fuzzy','fman_unittest.test_favorites','fman_unittest.test_calculate_file_hash','fman_unittest.test_listing','fman_unittest.test_process_pane','fman_unittest.impl.test_session','fman_unittest.impl.plugins.test_command_registry','core.tests.commands.test___init__','core.tests.commands.test_goto'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'SortedFileSystemModelIT',q+'DirectorySizeIT',q+'EverythingFoldersIT',q+'EverythingIT',q+'FavoritesManagerIT',q+'MainWindowIT',q+'ProcessPaneIT',q+'RoadmapCommandsIT',q+'SearchFileMetadataIT',q+'SearchFileSyntaxIT',q+'SearchStripIT',q+'SnapshotFilterBarIT'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_impl_probe.py'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_chain.py'],env=build._test_environment()))"
  python $p\fa007_impl_address.py
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_dirsize.py'],env=build._environment()))"
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_typing.py'],env=build._environment()))"
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_fdtyping.py'],env=build._environment()))"
  git --no-pager diff --check
  ```

  - Unit: 705 tests, OK (3 skipped). Qt: 175 tests, OK (1 skipped).
  - `fa007_impl_probe.py`: six checks in the `SearchStripIT` fixture: findings 1, 2 and 5, addresses with `/`, the row commands, five visits of one address, results made in the strip, **Edit search** and Flat view. Its 37 inherited tests passed too.
  - `fa007_impl_address.py`: the reader and writer, and finding 4. `fa007_chain.py`: the rerun table.
  - `fa007_dirsize.py` with `FA_LEFT` empty, then the repository: finding 3 and the Directory Size rows. `fa007_typing.py` with `FF_DELAY=50` and `FF_FIRST=0.05`; `fa007_fdtyping.py` with `FF_DELAY=50`, `FF_RULE=0` and `FF_ROOT`, `FF_QUERY` as the repository with `py`, then `C:\Windows` with `dll`.
  - `git --no-pager diff --check`: clean, with Gemini's line-ending notice on `explorer_properties.py`.
  - Not run: the full `python build.py test` suite, `python build.py doc` (I changed no docs; the Implementer and Gemini built them) and the performance suite.

### Implementation Review - GPT-6.2 Astra

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict: hold closure.** Keep the immutable listing, the journal and the separation between a session result (`view://`) and a replayable search (`search://`). Ordinary address replay, folder navigation and first paint work. The remaining release risks are at the boundaries between those parts: a child can publish old rows as a fresh success, a partial search can lose its warning and a row command can address or launch something other than the file the user intended. These are observable product defects, not requests for a new architecture.
- **Findings** (additional to the two implementation reviews above):
  1. **High — a replay can consume a different generation of its parent.** In [the input handoff](../src/main/python/fman/impl/views.py#L1434), the worker waits for its own `inner.finished` but then reads the mutable `parent_view.status` and the registry's latest listing. I seeded a parent with `old.txt`, started Ctrl+R on its child, held the child's parent scan and invoked Ctrl+R independently on the parent. The retired scan exited; the new parent was **running**, yet the child finished **complete**, without a warning, on `old.txt`. The parent then finished with `replacement.txt`; the child stayed on `old.txt`. Holding a view against eviction does not identify a publication. Hand the child the terminal status, listing, searched scope and notes of the **specific run** it awaited. If that run was superseded, stop or supersede the dependent replay; never substitute the last displayed snapshot. Guard the child's `view.input` assignment against supersession as well. Add a two-pane/barrier regression with no timing assumptions.
  2. **High — completeness is lost after the second stage.** Two real text files both contained `WORD`. With bundled tools, `fd(ignore:off) *.txt max:1 > rg(rows:files) WORD > rg WORD` produced one row. The first stage was limited, the second recorded `Its input was limited` and the third said only `1 lines`, with `status=complete` and no notes. The last stage checks the immediate parent's status but not its inherited partial outcome. Carry partial provenance through every descendant, including a successful empty stage. Preserve the difference between “searched all inputs; one match” and “searched the one supplied input; the source was capped.” A three-stage replay test is needed in addition to the passing two-stage test.
  3. **High — the retention budget does not bound what repeated address visits retain.** With `RETAINED_ROWS=200`, twelve visits to a two-stage address producing 200 rows each left exactly **200 listing rows but 2,400 expanded `(path, kind, size)` records** in twelve distinct `view.input.items` tuples. They survive expiration: [eviction](../src/main/python/fman/impl/views.py#L1747) counts listings, not these tuples. Separately, a real pane with its scan held received five two-step address navigations, each superseded by a return to the original folder. It ran no generators, correctly, but [address construction](../src/main/python/fman/impl/views.py#L2167) left **ten kept pending views**, unwatched and unreachable from committed history. Keep the replay recipe, not its expanded input, once a run finishes; materialize items on the run that needs them (including Edit). Allocate a provisional chain for navigation and release it on failure or supersession. Tests should assert retained input and registry counts, not only the number of live listing rows.
  4. **High — row and navigation checks still admit unintended actions.**
     - With a displayed `a.txt` row, a journal-retargeted registry row `renamed.txt` and an actual file again present at `a.txt`, the normal [Calculate file hash command](../src/main/resources/base/Plugins/CalculateFileHash/calculate_file_hash/__init__.py#L98) dispatched `renamed.txt` for hashing. Core's displayed-listing resolver returned `a.txt` for the same selection. This is separate from the missing **Hash by** conversion. A single bundled row-action adapter should take the captured listing and key; a key-only public `resolve` cannot recover what a particular pane showed. Use that boundary also for the other newly enabled commands.
     - The underlying trailing-dot/space issue is already [tracked](../TODO.md), but the new **Open** path accepts it too. Real Flat View listed distinct `paired.txt` and `paired.txt.` files. Selecting only the dotted row dispatched `open_file` with a path that Windows resolved to the **undotted neighbour**, not the selected object. The probe intercepted dispatch; no file was launched. Until all consumers support exact paths, refuse ambiguous components at the new action boundary. This does not require file IDs or a global path-system rewrite.
     - [Ordered Open](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L302) checks its stamp for navigation but not for file launch. In a real pane, I held the file-kind check, committed an absolute navigation elsewhere, then released the older Enter. Its `open_file` command still dispatched for the old pane's file (intercepted; no external program ran). Recheck the intent immediately before handing off to an external action. Merely moving launches off the ordered worker fixes the wait, not this stale dispatch.
  5. **Medium — recursive Find can walk a junction outside the selected tree.** [The result indexer](../src/main/resources/base/Plugins/SearchFileFuzzy/search_file_fuzzy/indexer.py#L33) rejects folder rows marked as links in their snapshot, but `_build_local_index` calls `scandir` on the chosen root without checking its current kind. In a disposable tree I replaced a listed ordinary folder with a junction to a sibling directory. `Ctrl+Shift+F` indexing returned `folder\outside-only.txt`, verified to be the sibling's file. Keep published results static; freshly check traversal roots for directory/reparse status before descending, skip/report changed roots and keep unrelated hits. Directory Size already checks the walk root; checking child entries alone is insufficient.
  6. **Medium — saving a session depends on live plug-in display settings.** [Session close](../src/main/python/fman/impl/session.py#L199) calls `address_of`, which [rebuilds the step](../src/main/python/fman/impl/views.py#L2149) by calling the Everything generator's `columns()` even though columns are explicitly excluded from recipe equality. A previously valid Everything result plus a settings read raising `ValueError` made `on_close` raise before the settings flush (zero flush calls). Make **formatting** a pure operation on the captured recipe; read optional display settings only when **visiting**. Check that bad plug-in settings after a search cannot prevent saving either pane. No catch-all is needed.
  7. **Medium — Properties visibility stalls Qt with many marks.** In a real pane with 50,000 marked result rows, [the visibility predicate](../src/main/resources/base/Plugins/Core/core/commands/explorer_properties.py#L80) took **212–223 ms** on the Qt thread across three calls. Merely deciding whether to show the menu entry constructs all selected URLs, resolves them and groups parent directories. The streaming heartbeat benchmark does not exercise this path. Use a cheap in-memory availability check; collect targets and choose same-folder versus cursor properties only on invocation. Measure menu visibility separately from executing Properties.
- **Big-picture close-out**: The grand plan has delivered a usable table pipeline. The native table handles presentation; a journal updates static results; the strip composes real tools without a second matcher; readable recipes replay without serializing filesystem authority. The passing normal-path tests and latency measurements support keeping that design. Before declaring it done, require three invariants in regression tests: **a step consumes its own upstream generation and inherits its completeness; keeping a recipe does not keep its execution data alive indefinitely; an action operates on the displayed target and still-current intent.** Fix the concrete regressions above and the outstanding functional items in the preceding reviews. Keep P7/public API, further Rust work and column filtering in their assigned follow-ups; none is a prerequisite for these fixes. P8 can remain closed by decision.
- **Independent validation**: 353 focused unit tests ran, OK (3 skipped); 121 Qt integration tests passed; the docs built. The session probe used disposable files and a disposable junction, with external launches intercepted. Its three Qt diagnostics observed the stale launch, orphaned pending chains and Properties latency. No production code was changed. The full suite, freeze and packaged smoke were not run.
- **Performance**: three fresh processes per workload, run `841a9bab`. For the real 200,000-file `fd` fixture, median Enter-to-first-paint was **163.74 ms**, Enter-to-completion **680.41 ms** and the worst heartbeat across runs **11.75 ms**. For 10,000 Everything rows with stand-in IPC, median first-reply-to-paint was **28.25 ms**, Enter-to-completion **88.81 ms** and the worst heartbeat **13.87 ms**. Both streaming workloads stayed under 17 ms here; these are neither filesystem-operation throughput nor a bound on all Qt interactions.

  Commands from the repository root (`$p` denotes the accompanying `closing_impl_review.py` session probe):

  ```powershell
  python -B $p
  python -B $p qt
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_address','fman_unittest.test_search_query','fman_unittest.test_find_files','fman_unittest.test_search_files','fman_unittest.test_directory_size','fman_unittest.test_search_file_fuzzy','fman_unittest.test_favorites','fman_unittest.test_calculate_file_hash','fman_unittest.impl.test_session','fman_unittest.impl.plugins.test_command_registry','core.tests.commands.test___init__.ViewTargetsTest','core.tests.commands.test___init__.HistoryTest','core.tests.commands.test_goto'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'SearchStripIT',q+'DirectorySizeIT',q+'FavoritesManagerIT',q+'SearchFileMetadataIT',q+'SnapshotFilterBarIT'],env=build._test_environment()))"
  python src\performancetest\run.py suite --test view.fd.large --test view.everything --repeat 3 --results target\performance\runs --note 'Astra grand-plan implementation review'
  python build.py doc
  git --no-pager diff --check -- Plan\FSPaneArch007.md
  ```

### Implementation Review, Second Pass - Claude Fable 5.2

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Fable 5.2
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested; my list of required changes grows from two to six. No application file changed since my review above, so this pass checks the one new input, Astra's implementation review, on the code. Its findings 1, 2, 3, 5, 6 and 7 reproduce. Two of them correct what I wrote above. Still nothing here can damage files: the defects are a result that says more than it knows, memory that grows and a session that may not be saved.
- **Corrections to My Review Above**:
  1. "An address visited again makes new views ... bounded by that budget" is wrong. The budget bounds the rows of listings. It does not count the items a rerun expands and stores in the step's input (`view.input.items`), and expiry does not free them. Astra 3 is right.
  2. My rerun table holds for what it ran: two steps, and nobody else running the input meanwhile. Astra 1 and 2 are the cases beyond it.
- **Findings**, Astra's and one of Gemini's, as I checked them:

  | Finding                                                | Checked                             | Result                                                                                                   | For closing    |
  | ------------------------------------------------------ | ----------------------------------- | -------------------------------------------------------------------------------------------------------- | -------------- |
  | Astra 1: a rerun reads another run of its input        | Reproduced                          | The step ends `complete` on `old.txt` while its input still runs; the input then shows `replacement.txt` | Required       |
  | Astra 2: a limit is forgotten at the third step        | Reproduced                          | `limited`; `complete` with "Its input was limited"; `complete` with no note                              | Required       |
  | Astra 3: visits of one address keep their items        | Reproduced                          | Five visits: 1,000,000 item records, about 245 MiB, with 9 of the 10 views expired                       | Required       |
  | Astra 3: superseded navigations leave views            | Reproduced                          | Five navigations: 10 pending views, without rows                                                         | Recommended    |
  | Astra 4: a plug-in command reads the registry's rows   | By reading                          | True; the Final Design chose the public `resolve`                                                        | The API effort |
  | Astra 4: Open on a name that ends with a dot           | By reading                          | True; the same in folders and before this iteration                                                      | The TODO bug   |
  | Astra 4: a stale Enter still launches its file         | By reading                          | True; the same in 0.28.0                                                                                 | Recommended    |
  | Astra 5: a folder row that became a junction is walked | Reproduced                          | `Ctrl+Shift+F` lists `swapped\outside-only.txt`                                                          | Recommended    |
  | Astra 6: an address needs the plug-in's settings       | Reproduced                          | `address_of` raises `ValueError`                                                                         | Required       |
  | Astra 7: Properties' visibility with many marks        | Reproduced, without the pane's part | 213-250 ms for 50,000 chosen rows                                                                        | Recommended    |
  | Gemini 2: a folder row that is gone                    | Reproduced                          | The whole index fails with `FileNotFoundError`                                                           | Required       |

  - **Astra 1**. It needs a second actor: Ctrl+R or **Edit search** on the input, in another pane, while a step on its rows reruns. The step waits for the run it started (`inner.finished`), then reads the view, which by then belongs to the newer run: status `running`, the rows of the run before. Rare, but the step then says `complete` on rows nobody asked for.
  - **Astra 2**. `_recapture` reads its input's status. A second step whose input was limited ends `complete` with a note, so the third step sees nothing. The same for any longer chain.
  - **Astra 3**, measured with a first step of 200,000 files, a second step that finds one line and the budget set to 200,000 rows. After five visits one row is kept in listings, and the five second steps still hold 200,000 item records each. About 49 MiB a visit that nothing frees until the application closes. With a favorite on a large tree, each visit costs that.
    - Why here and not before: Ctrl+R stores the items too, but in the same view, one copy. An address makes new views on every visit. A step made in the Search Strip keeps a capture (its input's listing and row numbers), which the budget counts, and drops the expanded items when the strip closes (`Capture.release`).
    - A second step that finds nothing is never expired at all: eviction skips a view without rows.
  - **Astra 4**. I take its three parts apart:
    - **A plug-in command reads the registry's rows**. True, and it is the Final Design's choice, on my own recommendation 14. It matters only between a followed change and the pane's next paint, and Calculate file hash reads. It is the strongest case for item 2 of what the next efforts inherit above: the API hands a command its files.
    - **A name that ends with a dot**. The [TODO](../TODO.md) bug, in every pane. The Final Design rejected a rule for results alone; that stands.
    - **A stale Enter**. Not new, but one rule covers it: a key older than another navigation does nothing, a launch included.
  - **Astra 5 and Gemini 2** are one place: `index_result` walks each folder row without looking at it now. The row is skipped when it is gone, cannot be read or has become a link; the other rows stay.
  - **Astra 6**. `address_of` rebuilds each step to compare it, and the rebuild of an Everything step reads the plug-in's settings for its columns, which the comparison then leaves out. `Settings.load` raises `ValueError` for a bad `Everything.json`. By reading: at exit `on_close` then raises before it writes, so neither pane's location nor the window's place is saved. A click on the location bar and **Add current folder to favorites** fail the same way.
  - **Astra 7**. Resolving 50,000 chosen rows and grouping their folders takes 213-250 ms, on the Qt thread each time the context menu opens. By the same rate about 0.9 s at 199,000 marks, where the known limit of marked rows is 61-88 ms.
- **On Severity**: Astra rates four findings High. I order them by what the user loses: memory that grows with every visit (Astra 3), a session that is not saved (Astra 6), then a result that says `complete` when it is not (Astra 1 and 2). All four fixes are small.
- **Required Changes**, the whole list for closing, across the three implementation reviews:
  1. **The target** (Fable 1): `get_target_location` ignores a target whose navigation's request is no longer active.
  2. **The inventory's wrong entries** (Gemini 1 and 3): **Calculate file hash by**, **Open in left pane** and **Open in right pane** on rows.
  3. **`Ctrl+Shift+F`** (Gemini 2, with Astra 5 in the same loop): a folder row that is gone, unreadable or now a link is skipped.
  4. **The rerun** (Astra 1 and 2): a step takes the status, rows, notes and searched folders of the run it waited for, kept on that run when it ends. A run that was replaced counts as stopped: "Its input stopped". The notes a run got from its own input pass on (`input_notes`). Tests: the two-actor case with events, not sleeps; three steps with the first limited.
  5. **Expanded items** (Astra 3): what a rerun expands is not kept past the budget. Either the budget counts the items and expiry frees them, for a view without rows too; or a finished rerun keeps what recomputes them (source, filter, keys), as a capture does. **Edit search** reads `view.input` (`fixed_input`): it must still search the same items. Test: five visits of one address with a budget of one result keep the items of one visit at most.
  6. **`address_of`** (Astra 6): compare without reading settings. Only `open_address`, which makes the views, reads the columns. Test: the session saves, and a favorite is added, while `columns()` raises.
- **Recommended, Each Small**: my items 3 to 9 above, and:
  10. **A stale Enter** (Astra 4), with my item 3: before Open hands a file to `open_file`, it checks its stamp as its navigation does.
  11. **Properties** (Astra 7): in a result, visible when a row is chosen; the rows resolve when the command runs.
  12. **Pending views** (Astra 3): a navigation to an address that fails or is superseded removes the views it made.
- **The Three Invariants** Astra names for the close are right, and I adopt them as the tests of items 4 to 6 and 10: a step consumes the run it waited for and inherits its completeness; keeping a recipe does not keep its expanded data; an action works on the row shown and on an intent that still holds.
- **Validation**: no application file was changed. One new session probe, disposable, with fake generators on a registry of its own, a temporary folder and one junction made and removed there; it reads the repository for 200,000 file names. `$p` is the session's `files` folder.

  ```powershell
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,r'$p\fa007_impl_second.py'],env=build._test_environment()))"
  git --no-pager status --short
  git --no-pager diff --check -- Plan\FSPaneArch007.md
  ```

  - `fa007_impl_second.py`: Astra 1, 2, 3, 5, 6 and 7 and Gemini 2, as in the table. Astra 7 is timed without a pane: `views.targets` and the grouping only.
  - Not reproduced, read only: the three parts of Astra 4, and `on_close` not writing.
  - Tests not run again: the tree is the one my review above ran (705 unit tests and 175 Qt tests, OK); its newest application file is from 16:47.

## Final Implementation

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Final Summary**: every required change and every recommendation of the three
  implementation reviews is applied. The operator's decisions (2026-12-08): Edit
  search on a rerun result reads its input again, as Ctrl+R does; the Find files with
  fd (UI Demo) panel keeps `--no-ignore-vcs`; the carry-forward items go to
  [Roadmap 002](../Plan/Roadmap002.md), priority 5.

  | Finding                                            | Fix                                                                                                                  |
  | -------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
  | Fable 1: a dead navigation keeps its target        | `get_target_location` ignores the target once the newest navigation's request is no longer active                    |
  | Gemini 1, 3: hash by, open in the other pane       | `CalculateFileHashBy` resolves the row; `_OpenInPaneCommand` opens the cursor row's file (an archive is browsed)     |
  | Fable 5: `select_same_extension` on lines          | Compares the labels in a result; moved to the rows of `RESULT_COMMANDS`                                              |
  | Gemini 2, Astra 5: bad folder rows in Ctrl+Shift+F | `index_result` checks each folder row now: one gone, unreadable or now a link is skipped, and the status counts it   |
  | Astra 1: a rerun reads a newer run of its input    | A run records its `Outcome` in `_finish`; a step reads the run it waited for; a replaced one is "Its input stopped"  |
  | Astra 2: a limit forgotten at the third step       | `_input_notes`: limited and incomplete inputs pass down every later step                                             |
  | Astra 3: visits keep their expanded items          | A finished rerun keeps `items=()` with its source, filter and keys; `Registry.start` reads such an input again       |
  | Astra 3: superseded visits leave pending views     | The model removes the views of an address a navigation made and did not show (`discard_unshown`)                     |
  | Astra 6: an address reads plug-in settings         | `address_of` rebuilds steps without columns; only `open_address` reads them                                          |
  | Fable 2, Astra 4: Open and a stale Enter           | An ordered Open drops a stale key, keeps an archive in the queue and launches other files on a thread of its own     |
  | Fable 3, Gemini 4: Directory Size                  | A navigated pane's first listing stops the walk under way and goes first; enabling or Recalculate shows `...`        |
  | Gemini 5, Fable 4: the reader                      | One line only; `fd` and `rg` lines trimmed; unclosed or unspaced options say so                                      |
  | Astra 7: Properties' visibility                    | In a result, visible when a row is under the cursor; rows resolve when it runs                                       |
  | Fable 6, 7: docs and a test                        | The Core README's Directory Sizes; results made in the strip assert their addresses                                  |

  - Not changed, by decision: a plug-in command reads rows through `fman.fs.resolve`
    (the API effort, [Roadmap 002](../Plan/Roadmap002.md)); names that end with a dot or
    a space (the open [TODO](../TODO.md) bug, every pane); Gemini 6, line endings (the
    index and the working tree are both LF: the note comes from `core.autocrlf`).
  - Watch in the next performance run: Fable's 18.5 ms longest pause of an `fd` typed
    burst.
  - Docs: [search.md](../docs/search.md) (Find by Name, Addresses),
    [advanced.md](../docs/advanced.md) (Search Pipelines by Text, with two examples),
    [tools.md](../docs/tools.md), the Core [README](../src/main/resources/base/Plugins/Core/README.md#directory-sizes),
    CHANGELOG and [TODO](../TODO.md). This plan and [Flat View](FlatView.md) moved to Done.
- **Validation Results**, through `build._test_environment()`:
  - Unit, the Implementer's 16 modules: 715 tests, OK (3 skipped).
  - Qt, the Implementer's 12 classes: 177 tests, OK (1 skipped). `SearchStripIT` alone
    three more times: 39 tests, OK each time.
  - Plug-in integration, the 4 modules: 19 tests, OK (1 skipped).
  - `python build.py doc`: built. `git --no-pager diff --check`: clean.
  - Performance, `python src/performancetest/run.py suite --full --test view.fd.large
    --test view.everything` (run `2301ba76`), medians against the Implementer's run:
    `view.fd.large` first rows 18.5 ms (13.0), Enter to all rows 679.8 ms (652.5),
    longest pause 13.0 ms (12.1); `view.everything` first rows 28.0 ms (29.8), Enter to
    all rows 91.4 ms (89.3). Within the runs' spread, and as Astra measured (680.4 ms).
  - Not run: the full `python build.py test` suite.

## The Grand Plan (2026-10-26 to 2026-12-08)

The sections below are the plan as designed from 2026-10-26 and reviewed until
2026-12-08, kept as its record. The decisions above and the concluding
iteration hold where they differ.

## Generators, Shapers and Actions (Operator, 2026-12-07)

A pane shows a list of items with typed columns, like objects in a PowerShell
pipeline. Some commands create the list, some change how it is seen and some
act on its items. A command declares which kind it is; for plug-ins this is the
contract P7 publishes. The first slice, [FSPaneArch005](../Done/FSPaneArch005.md),
uses it internally for `fd` and `rg`.

| PowerShell                             | Here                         | Kind      |
| -------------------------------------- | ---------------------------- | --------- |
| `Get-ChildItem C:\src`                 | Open `C:\src`                | Generator |
| `Get-ChildItem -Recurse -Filter *.cpp` | `fd *.cpp`                   | Generator |
| `Select-String TODO`                   | `rg TODO` on the shown items | Generator |
| `Where-Object` / `Sort-Object`         | Filter Bar / sort            | Shaper    |
| `Copy-Item` / `Remove-Item`            | F5 / Delete                  | Action    |

| Kind          | Changes                         | Lives in                                        | Declares (the plug-in contract)                                              |
| ------------- | ------------------------------- | ----------------------------------------------- | ---------------------------------------------------------------------------- |
| **Generator** | Which items there are           | A view: history, breadcrumbs, rerun by Ctrl+R   | Its input (none, a folder or items), its columns, whether its rows are files |
| **Shaper**    | How the items are seen          | The view's state, restored with the view        | The columns it reads and the columns it adds                                 |
| **Action**    | Files, the clipboard, processes | Nothing; its changes return through the journal | The items it accepts                                                         |

- **The rule**: a generator decides which items there are and may read
  anything: subfolders, file contents, an index, an external tool. A shaper
  reads only the view's own columns, so it is cheap and is recomputed as you
  type and after each refresh. A per-item column such as a folder size or a
  hash is a shaper too, computed lazily for the rows that show it. An action
  produces no view: its changes come back through the
  [journal](../Done/FSPaneArch004.md) and update the views.
- **Inputs of a generator**: none (a folder, an archive, Everything), a folder,
  the shown items of the current view or its selected items.
- **A shaper in a chain**: it is never a step and never a history entry. It
  becomes visible only as the input of the next generator:
  `C:\src › fd *.cpp [test] › rg "TODO"` means `rg` ran on the items
  `fd *.cpp` showed with the Filter Bar text `test`.

| Kind      | Today and planned                                                                                                                                                       |
| --------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Generator | Folder, archive, drives, network, processes, Find Files (`fd`), Search Files (`rg`), flat view, Everything; later folder compare, duplicates and failed-operation lists |
| Shaper    | Filter Bar (simple and advanced), sort, hidden files, the columns shown, per-item columns (folder size, hash), select by pattern                                        |
| Action    | Copy, Move, Delete, Rename, Pack, Unpack, Open, Edit, end a process                                                                                                     |

Mockup, the operator's use case: `fd` finds files, then `rg` searches their
contents. Step 2's form became the Search Strip the same day; see
[FSPaneArch005_001.html](../Done/FSPaneArch005_001.html).

```text
1. In C:\src, Shift+F7 (fd), pattern *.cpp, Search; then type "test" in the Filter Bar

┌──────────────────────────────────────────────────────────────────────────────────┐
│ C:\src  ›  fd *.cpp                                                              │
├──────────────────────────────────────────────────┬───────────┬───────────────────┤
│ Path                                             │      Size │ Modified          │
├──────────────────────────────────────────────────┼───────────┼───────────────────┤
│ tests\lexer_test.cpp                             │    12 KiB │ 2026-11-30 14:02  │
│ tests\parser_test.cpp                            │     9 KiB │ 2026-12-02 17:40  │
│ ui\view_test.cpp                                 │     4 KiB │ 2026-12-03 08:11  │
│ …                                                │           │                   │
├──────────────────────────────────────────────────┴───────────┴───────────────────┤
│ Filter: test▏                                                  87 of 1,234       │
└──────────────────────────────────────────────────────────────────────────────────┘
 fd *.cpp in C:\src · 1,234 files · 0.3 s

2. Alt+F7 (rg): the form offers what to search in

┌──────────────────────────────────────────────────────────────────────────────────┐
│ Search Files                                                                     │
├──────────────────────────────────────────────────────────────────────────────────┤
│ Search in   (•) Shown items: 87 (fd *.cpp, filter "test")                        │
│             ( ) Selected items: 3                                                │
│             ( ) Folder: C:\src                                                   │
│ Content     [TODO                    ]  Literal ▾     Rows  (•) Lines  ( ) Files │
│                                                                 [ Search ]       │
└──────────────────────────────────────────────────────────────────────────────────┘

3. Search: a new view in the same pane; Backspace returns to step 1 as you left it

┌──────────────────────────────────────────────────────────────────────────────────┐
│ C:\src  ›  fd *.cpp [test]  ›  rg "TODO"                                         │
├──────────────────────────────┬────────┬──────────────────────────────────────────┤
│ Path                         │   Line │ Text                                     │
├──────────────────────────────┼────────┼──────────────────────────────────────────┤
│ tests\lexer_test.cpp         │     42 │ // TODO: cover CRLF                      │
│ tests\parser_test.cpp        │      7 │ // TODO: flaky on Windows                │
│ tests\parser_test.cpp        │    118 │ // TODO: Unicode identifiers             │
└──────────────────────────────┴────────┴──────────────────────────────────────────┘
 rg "TODO" in 87 items · 3 lines in 2 files · 0.1 s
```

| Key in a view        | Effect                                                                   |
| -------------------- | ------------------------------------------------------------------------ |
| Backspace, Alt+Up    | Back to the view it was generated from, with its filter, sort and cursor |
| Alt+Left / Alt+Right | History, across views and folders                                        |
| Click a breadcrumb   | That view                                                                |
| Ctrl+R               | Rerun the chain                                                          |
| Enter, F3, F4        | Open, view or edit the row's file                                        |
| F5, F6, Delete       | The marked rows' files, each file once                                   |
| Filter Bar, sort     | Shape this view only                                                     |

Operator decisions, 2026-12-07 (accepted as proposed):

- The Filter Bar and column filters are shapers. This replaces their listing as
  steps in Scope, Concepts and Virtual Folders below.
- "Shown items" records the shapers' state (the Filter Bar text and the
  hidden-files setting), reapplied when the chain reruns. "Selected items"
  records the selected rows.
- Ctrl+R in a view reruns the whole chain, each step on its recorded input.
- Superseded the same day: "The `fd` and `rg` results tables retire." The old
  Find Files and Search Files forms and their results tables stay unchanged, as
  examples of the UI Elements.
- The Search Strip (accepted the same day): Shift+F7 (names, `fd`) and Alt+F7
  (contents, `rg`) turn the location bar into a query line whose results are a
  view in the pane. Every option is a toggle, a typed token or a field of an
  options sheet, all three editing the same query. Design and mockup:
  [FSPaneArch005](../Done/FSPaneArch005.md), [FSPaneArch005_001.html](../Done/FSPaneArch005_001.html).
- Copy and Move from a view refuse same-name files before starting and list
  them, so a Move from several folders never overwrites.
- Later the same day, after the FSPaneArch005 reviews: the application targets
  one computer and one user. Verifying that a file is "the exact same one"
  (by file ID) matters only when several programs or users change the files at
  once, which is out of scope. A command acts on the path; a file that is gone
  is reported, as the commands already do. This settles F02's open decision
  and drops its file-ID check.
- The slice splits: [FSPaneArch005](../Done/FSPaneArch005.md) presents results, with
  opening, viewing, editing and Copy; Copy gets only the same-name check.
  [FSPaneArch006](../Done/FSPaneArch006.md) adds Move, Rename and Delete.

## Summary by Operator (Royi)

### 1. Objective

Turn the pane into a single, general-purpose **Item Table**, and generate and query that table as fast as possible.

Every view in the application — a real folder, an archive, a flat/recursive tree, `fd` / `ripgrep` / `Everything` results, OS processes, Favorites, or a batch-rename / operation-result view — is just a table of typed rows shown in the same pane, rather than separate special-purpose dialogs (`QuickTable`, `QuickList`, `QuickBoard`).

### 2. Motivation

Two closely linked goals:

1. **Composability and modularity (PowerShell-like pipelines in the UI)**:
   - Sources, columns, filters, tools, and file actions all meet at **one table contract**.
   - Any tool can take the pane's current rows (or selection) as its input and output a new table — so you can chain operations naturally (e.g., open a folder → filter → search contents with `ripgrep` → sort → select → Copy or Delete), with the exact same keyboard workflow, QuickView, and Back/Forward history everywhere.
   - Adding a new source, column, or tool plugs into the table without changing the pane.
2. **Performance and reactivity**:
   - Because display, refresh, sort, filter, Find, and tools all read from that **one compact, native columnar table**, making the table fast speeds up all of them at once.
   - Moving the columnar storage and sort/filter/find kernels to native code (off the GIL) and applying incremental updates instead of full folder rescans targets ≤ 150 ms for a complete sorted 200k-entry folder, ≤ 100 ms large-folder filtering, sub-10 ms single-file updates, and ≤ 16 ms Qt frame gaps.

### 3. Core Concept

- **Item & Typed Schema**: Every row has a key, a kind, typed column values (`text`, `name`, `path`, `size`, `datetime`, `integer`, etc.), and an optional **target** (the real file/folder it refers to). File actions (`F5`/`F6`/`F8`, Rename, QuickView) act on targets; targetless items (like processes) expose only their source's actions.
- **Native Columnar Engine (Read-Only)**: A compact native table (Rust via PyO3) stores columns and runs sort, per-column filter, and Find with the GIL released. Both built-in and plug-in columns supply typed values in batches (never per-row Python comparators), so every column sorts and filters at native speed. Qt only formats visible cells; the host's existing file-operation layer remains the only code that mutates files.
- **Virtual Folders as Chained Steps**: Every result set is a **virtual folder** recording the chain of steps that produced it (`Source` → `Filter` / `Expand` / `Shape`), shown as breadcrumbs (e.g., `C:\src > Filter *.py > Search "TODO"`). Sorting/filtering operates on the materialized table without rerunning tools; Backspace steps back up the chain.
- **Incremental Updates**: Live folder changes update the table incrementally instead of triggering a full rescan and model reset on every file event.

> [!NOTE]
> 2026-12-07: the Filter Bar and column filters are shapers, not steps (see
> [Generators, Shapers and Actions](#generators-shapers-and-actions-operator-2026-12-07)).
> The breadcrumb above becomes `C:\src › fd *.py › rg "TODO"`, or
> `C:\src › rg "TODO"` run on the items a filter showed.


## Task

Turn the pane into a general **item table** and generate that table as fast as
possible. Every item is a row with an ID and typed columns. Two motivations:

- **Performance**: the table is the single input of display, refresh, sort,
  filter, Find and every tool. Generating it fast, in a compact form those
  operations read directly, lowers the latency of all of them.
- **Composability and modularity**: sources, columns, tools and actions meet
  only at the table. The rows one tool produces are the input of the next, as
  objects flow through a PowerShell pipeline, and a new source or column needs
  no change to the pane.

A pane shows a set of items from any source: a folder, an archive, a recursive
(flat) listing, or the results of `fd`, ripgrep or Everything. Every column can
be sorted, filtered and searched. File actions (Copy, Move, Delete, Rename,
Open, QuickView) apply to any item that refers to a file, wherever it was
listed.

Every result set is a **virtual folder**. Filter the pane, run Search files
(ripgrep) on what remains, select some results and press Delete: each step
works as it does in a real folder. Any generator can take the current pane's
items or selection as its scope and produces a new virtual folder with history,
Back/Forward and refresh; the Filter Bar only shapes a view (2026-12-07).
Internally a virtual folder records the chain of
steps that produced it; no pipeline language is required from the user.

Background:

- Search results live in separate QuickTable windows today and cannot be used
  like a pane (no Copy/Move/QuickView, no keyboard workflow, no history).
- File operations refresh panes by rescanning whole folders per notification
  ([CodeReview007](../Done/CodeReview007.md)); the cost scales with folder size.
- Navigation commands read the committed location, not the requested one
  ([CodeReview008](../Done/CodeReview008.md) F15).
- Item identity is a string URL; aliases and case rules are handled per feature
  (F04, CodeReview099 C08).
- Latency must improve on [FSPaneArch002](../Done/FSPaneArch002.md): the
  remaining large-folder cost is GIL-held key building, sorting and a full Qt
  model reset.
- Working with virtual folders and virtual files in a pipeline like operations.
  It is easy to search with one tool, filter teh results with another, sort 
  the current view and delete some of the files and copy others.
  Think of virtual folder for favorites, results of file operation, renaming
  view (One column is the original files other is the renamed file), etc...

## Scope

Included:

- Item, column and source model; sources for local folders, archives, drives,
  network roots, processes, flat view, `fd`, ripgrep and Everything.
- Per-column sort, filter and Find in the pane, reusing the QuickTable and CSV
  Table View filter UI (header funnel, Fuzzy/Contains, numeric/date operators).
- Versioned snapshots updated by change sets (deltas) instead of rescans.
- Locations that describe a query (`fd://...`, `rg://...`), so results have
  history, Back/Forward and favorites, and can be rerun.
- File actions on any file-backed item; actions declared by sources.
- A new plug-in API replacing the fman 1.7.5 API; bundled plug-ins migrated.
- Virtual folders: every generator (Find files, Search files, Everything, flat
  view) can run on a folder, the current pane's shown items or its selection
  and opens its result as a virtual folder; a pane API exposes the same chain to
  plug-ins. The Filter Bar and column filters shape a view instead (2026-12-07).
- A Rust engine (PyO3 extension) with the `fd` walker and ripgrep searcher
  embedded as in-process stages. 2026-12-07: the first slice
  ([FSPaneArch005](../Done/FSPaneArch005.md)) keeps the bundled `fd.exe` and `rg.exe`
  processes; embedding is decided on a measured need.

Excluded:

- CSV/TSV rows as pane items. The QuickView Table View engine stays separate;
  sharing its query/paging design is a later decision.
- Non-Windows platforms, cloud providers and remote protocols beyond the
  existing network roots.
- Visual redesign beyond what column filtering needs
  ([UIDesign001](../Plan/UIDesign001.md) owns theming).

Compatibility:

- Third-party plug-ins break by design; document migration. Superseded
  (operator, 2026-12-08): the old API stays.
- User settings, sessions and key bindings migrate or reset explicitly; no
  silent loss of favorites or history.
- Subsumes [Flat View](FlatView.md) and the metadata parts of
  [Find Files 003](../Done/FindFiles003.md); both are re-scoped onto this model.
  [CodeReview007](../Done/CodeReview007.md) is the interim setting for rescans during
  file operations; the rescans and [CodeReview008](../Done/CodeReview008.md) F15 are
  resolved here.

## Design

### Concepts

- **Item**: one row. It has a stable key within its source, a kind (`file`,
  `folder`, `link`, `match`, `process`, `drive`, ...) and typed field values.
  An item may have a **target**: the file or folder it refers to. File
  actions work on targets; items without targets (a process) only offer
  their source's actions.
- **Schema**: the source's columns. Each column has a value type (`text`,
  `name`, `path`, `integer`, `size`, `datetime`, `enum`, `boolean`), sort
  semantics (natural, numeric, chronological), filter operators and a
  display formatter. Columns can be hidden, reordered and resized.
- **Column contract** (built-in and plug-in columns alike):
  - A column supplies **values of a native type**, not a comparator. The
    engine sorts, filters and finds on those values natively, so a plug-in
    column sorts as fast as a built-in one once its values exist.
  - Optional **sort key** separate from the displayed text, also of a native
    type (for example a version `1.10.2` as a tuple of integers, or a
    composite key). Arbitrary Python comparison functions are not supported:
    calling Python per comparison would undo the native sort.
  - Optional display formatter, called only for visible cells.
  - Values are produced in **batches** on a worker (Python plug-ins receive
    the item batch as columns and return a value array), never per item on Qt.
  - **Cost class**: `inline` values come with the source (name, size, dates);
    `computed` values (hash, image size, folder size, plug-in metadata) arrive
    later as field change sets. Missing values sort last and filters treat them
    as unknown; the view re-sorts when they arrive, as Size does today with
    folder totals.
  - The 150 ms load target covers built-in inline columns. A pane sorted by a
    computed column is complete only when its values are; the column reports
    progress instead of blocking navigation.
- **Source**: produces items for a **location**. A location is a URL-like
  descriptor: `file://C:/src`, `zip://...`, `flat://C:/src`,
  `fd://C:/src?pattern=*.py`, `rg://C:/src?text=TODO&glob=*.py`,
  `everything://?query=...`, `processes://`. A source declares its
  capabilities: navigable children, file-backed items, live updates
  (change sets), refreshable, rerunnable, streaming.
- **Snapshot**: an immutable, columnar item set with a version number.
  Sources publish batches (streaming) and change sets (live). The engine owns
  snapshots; nothing else mutates them.

### Virtual Folders and Chained Tools

User view:

- Each tool has a **scope**: the current folder (today), the pane's current
  items (after a filter or a search) or the selection. Running a tool opens
  its result as a virtual folder in the pane, or in the other pane.
- Virtual folders behave like folders: sort, column filters, Find, QuickView,
  Copy/Move/Delete/Rename on file items, Enter on folders, Backspace to the
  previous step, refresh to rerun the chain.
- The path bar shows the chain as breadcrumbs, for example
  `C:\src › fd *.py [test] › rg "TODO"` (`[test]`: the Filter Bar text the next
  step ran on); clicking a step returns to it.

Mechanism (internal):

- A **step** maps input items to output items and declares its output columns
  from its input columns:
  - **Source** (no input): folder, archive, drives, processes, Everything.
  - **Expand** (one item to many): flat view/`fd` walk (folders to entries),
    ripgrep in match mode (files to match items with line and snippet).
  - **Filter**: ripgrep files-with-matches, which reads contents. The Filter
    Bar and column filters are shapers, not steps (2026-12-07).
  - **Shape**: sort, unique, computed columns (for example hash or folder size).
- A pane's location is the chain of steps. Plain folders are one-step chains,
  so history, favorites and Back/Forward store chains.
- Header sorting, column filters and Find run on the materialized result, so
  they never rerun `fd` or ripgrep.
- Execution streams in batches with backpressure and runs in parallel where a
  step allows it. One cancellation token covers the chain. The first batch
  reaches the pane early.
- Live updates flow through steps that can apply change sets incrementally
  (filters, ripgrep per changed file). Other steps mark the result stale and
  rerun on refresh or verification. Deleting files from a virtual folder
  removes their rows directly.
- A text form of the chain exists for serialization. Exposing it as a typed
  command language is optional (decision 6).
- Pane API for plug-ins: read the chain, items and selection as typed batches,
  add a step, open a chain in a pane. Python steps receive columnar batches
  on workers, never one call per item.
- **View query**: column filters, a global filter, multi-column sort and Find,
  per pane. The result is a position vector into the snapshot.

### Layers and Ownership

1. **Sources** (worker threads or helper processes) enumerate, stream and
   watch. They never touch Qt. External tools (`fd`, `rg`, Everything) run in
   their existing process/IPC boundaries and stream parsed rows in batches.
2. **Item store** (one per open location, shared by panes showing it): holds
   the current snapshot and applies change sets. Cache invalidation for
   provider metadata stays synchronous and separate from change delivery.
3. **Query engine** (one worker per pane, latest-wins like `LatestJobs`):
   evaluates view queries against a snapshot and returns position vectors.
   Heavy kernels run in native code with the GIL released.
4. **Table view** (Qt thread only): a model over the position vector. It
   formats only visible cells, keeps cursor and selection by item key, and
   applies small changes with row insert/remove signals instead of a reset.
5. **Actions**: commands receive a selection of items. File actions map items
   to distinct targets (several ripgrep matches in one file are one target).

### Change Sets Instead of Rescans

- A change set lists added, removed, changed and renamed items for one
  location, with the field values the producer already knows (an operation
  knows the size and times of a file it just wrote).
- Producers: file operations (exact deltas), a provider's "name changed"
  (the store re-reads that entry) and "location changed" (full rescan).
- The store queues change sets per location; its worker drains everything
  pending in one pass and publishes one new version. Coalescing needs no timers.
- Panes pull by version. A small delta updates the position vector by binary
  insertion/removal using the current sort keys; a large one re-queries.
- Verification: snapshots built from deltas can drift (no OS watching on
  Windows). Rescan to verify on explicit refresh, after a batch operation
  and when a pane regains focus, reusing the unchanged-listing fast path.

### Latency Design

Current baselines (0.13.1, large folder 200k): first paint 262 ms; Filter Bar
slowest query 290 ms; unchanged refresh 68 ms (mean); every change triggers a
full rescan, re-sort and model reset.

#### Preliminary Measurements (2026-10-26)

Same development PC, warm cache, `flat-large-v1` (200,000 empty files with
long names) and `flat-small-v1` (256). Suite rows: three fresh processes,
median (range). Stage rows: one process, five repetitions, median.

| Suite measurement (in app)            | Small (256) | Large (200,000)       |
| ------------------------------------- | ----------: | --------------------: |
| Folder load to first paint            | 33.8 ms     | 253.8 ms (252-256)    |
| Unchanged refresh to paint            |             | 122-181 ms by pattern |
| Navigation key/wheel to paint         | 6.4-7.8 ms  | 6.3-7.6 ms            |
| Filter Bar query to paint             |             | 56-258 ms by query    |
| Worst Qt heartbeat gap while filtering |            | 15-35 ms              |
| Peak working set (refresh workload)   |             | 220 MiB               |

| Stage at 200,000 entries (current code)           | Time     |
| ------------------------------------------------- | -------: |
| Scan: kernel enumeration + native parser + Listing | 121.8 ms |
| Name keys (C natural keys) + sort                 | 72.0 + 33.6 ms |
| Size / Modified keys + sort                       | 14.2 + 6.5 / 48.2 + 7.5 ms |
| Projection, Name sort, no filter                  | 109.7 ms |
| Filter, Python predicate: `report` / `strasse`    | 81.5 / 105.4 ms |
| Filter: `.txt$` / `?*?*?*?*?*?*?*?Z`              | 46.2 / 229.8 ms |
| Plain `QTableView` model reset + repaint          | 6.9 ms   |
| Plain `QTableView` insert + remove one row, two repaints | 11.9 ms |

Std-only Rust probe on the same names (single thread, no crates):

| Rust stage                                  | Time     |
| ------------------------------------------- | -------: |
| Lowercase keys (Unicode)                    | 19.5 ms  |
| Natural sort, comparator parses each compare | 107.5 ms |
| Substring filter `report` / `strasse`       | 2.8 / 2.5 ms |

Std-only Rust load probe (single thread, `read_dir` with find-data metadata,
one allocation per name and per key):

| Rust load stage                                | Time     |
| ---------------------------------------------- | -------: |
| First 2,000 entries available                  | 1.0 ms   |
| Enumerate 200,000 entries with size            | 106 ms   |
| Compact natural keys (allocating)              | 59 ms    |
| Sort on precomputed keys (`sort_unstable`)      | 20 ms    |
| Total                                          | 185 ms   |

Findings:

- Load is scan (~120 ms) + projection (~110 ms) + Qt (~20 ms). An unchanged
  refresh costs about one scan. Change sets avoid both scan and projection.
- Qt is not the bottleneck: a 200k-row reset and repaint takes ~7 ms, and a
  single insert/remove costs about as much as a reset. Row insert/remove
  signals are for keeping cursor, selection and scroll, not for speed.
- Native filtering is 30-40x faster than the Python predicate (2.5 ms versus
  81-105 ms for substring).
- Sorting is not faster in naive Rust. Gains need precomputed compact keys
  (as the C natural keys already do), unstable sort and parallelism; unmeasured.
- A naive native load (185 ms) is not below 150 ms. Enumeration is the floor:
  FSPaneArch002 estimated ~55 ms kernel time for this fixture, and the current
  C parser adds ~22 ms. Reaching < 150 ms needs NT enumeration with large
  buffers, allocation-free keys built in parallel while batches arrive, and a
  parallel sort: estimated 110-140 ms with ~20 ms of Qt, not yet demonstrated.
- First rows are available in ~1 ms, but a sorted view is only correct after
  the whole folder is read. Folders render once, complete and sorted (user
  decision, 2026-10-26); there is no progressive rendering.
- Not measured yet: the share of rescans in copy time
  ([CodeReview007](../Done/CodeReview007.md) now measures it), glob/fuzzy in
  Rust, a PyO3 round trip, and memory of a native columnar store.

Design levers:

- **Native columnar core**: a Rust engine (see below) holds columns as native
  arrays and packed strings; natural keys, sort, substring/glob/fuzzy filters
  and Find run natively with the GIL released. Python objects are created only
  for visible cells.
- **Incremental sort maintenance**: keep sort keys per snapshot; insert and
  remove by binary search for deltas.
- **Row insert/remove for small deltas**: keeps cursor, selection and scroll;
  reset only for a new location or a re-query (measured cost is similar).
- **Keys during enumeration**: build sort keys per batch while later batches
  are still being read, then sort once the folder is complete.
- **No snapshot cache**: a folder is enumerated every time it is entered; there
  is no history cache and no provisional rendering (user decision, 2026-10-26).
- **Bounded Qt work**: every Qt-thread step is bounded per frame (16 ms);
  formatting and icons stay lazy and cached.

### Native Engine: Rust

Rust is chosen because it makes this engine easier to develop, not for its own
sake (user condition, 2026-10-26):

- The walker and searcher already exist as libraries: `ignore` (fd's parallel,
  gitignore-aware walker), `grep-searcher`/`grep-regex` (ripgrep), `globset`,
  `regex` and a fuzzy matcher such as `nucleo-matcher`. In C each would be
  written or wrapped by hand.
- Embedding them makes `fd` and `rg` first-class stages: no process spawn, no
  JSON parsing, typed items, direct cancellation and shared batches.
- A multi-threaded streaming engine is safer to write in Rust (ownership,
  `Send`/`Sync`, `rayon`); native crashes have already cost time in this project.
- PyO3 builds an abi3 `.pyd`, maps errors to Python exceptions and releases the
  GIL around native work.

Costs: a Rust toolchain in development and CI (installed by the user; the
GitHub Windows runner has one), compile time, a few MB of binary, crate license
notices (MIT/Unlicense/Apache-2.0) in the package, and parity work with Python's
`casefold` and `natural_key`. The existing C `_fsparser` stays until a port is
measured and justified. External `fd.exe`/`rg.exe` remain an optional stage for
flags the libraries do not expose.

### Navigation

- Each pane has a **target location** (requested) and a **shown location**
  (committed). Relative navigation (Backspace, Enter on a child, Back/Forward)
  starts from the target. Superseded requests are canceled as today.
- Query locations enter history like folders. Backspace from a result set
  returns to the location it was started from.
- Cursor restoration uses item keys, including across renames and case-only
  changes.

### Identity

- Local items carry volume serial and file ID; other sources supply their own
  stable keys. Same-file checks, favorites deduplication, comparison and
  rename tracking compare identities, not normalized strings.
- Items without a native identity fall back to the source key and are marked
  as such, so features that need identity can refuse explicitly.

### Plug-in API (replacement)

- `Source` (enumerate, stream, watch, capabilities), `Schema`/`Column`,
  `ItemBatch`, `ChangeSet`, `Action(selection)`, and the location registry.
- Commands receive item selections and targets, not raw URL lists.
- Bundled plug-ins (Core, Everything, FindFiles, SearchFiles, ProcessPane,
  Favorites, Robocopy, checksum and hash tools) are migrated in the same
  release; the old API is removed, not shimmed.
- Superseded (operator, 2026-12-08): the API moves to [Roadmap 002](../Plan/Roadmap002.md)
  priority 5, and the old API stays for third parties, as the UI Demo of the UI
  elements.

### Persistence

- The sort order stays remembered per folder, as today (`Sort Settings.json`).
- Column layout and visible columns are saved per source type.
- History and favorites store locations, including query locations.
- Snapshots are never persisted.

### Failure Behavior

- A failing source keeps the last snapshot and shows the error inline; partial
  streams are marked incomplete.
- Cancellation stops sources, engine work and helper processes; stale versions
  and stale query results are rejected by version and query revision.
- Deltas that cannot be applied (unknown key, schema mismatch) trigger a
  verification rescan instead of an error.

### Open Decisions

1. Port `_fsparser` into the Rust engine, or keep it in C. Settled: ported, and `_fsparser` is retired
   ([Directory Enumerator 001](../Done/DirectoryEnumerator001.md)).
2. Multi-column sort and global filter defaults per source. Closed (2026-12-08): a click sorts by one column, ties sort by Name; filter modes are [Filter Files 003](../Plan/FilterFiles003.md).
3. Whether QuickTable windows remain for plug-ins or are replaced entirely. Settled (2026-12-07, 2026-12-08): they remain, with the old API, as the UI Demo of the UI elements.
4. Whether CSV Table View later shares the item engine or stays DuckDB-backed. Closed (2026-12-08): it stays as it is.
5. Settings migration strategy for column layouts and key bindings. Closed (2026-12-08): nothing migrates while column and command names stay stable.
6. Whether to expose the chain as a typed command language, and its syntax. Answered (2026-12-08) by virtual folder addresses: a readable address typed in the location bar is the chain; it never holds an action.
7. Fuzzy matcher: port the current scoring or adopt `nucleo-matcher` ranking. Closed (2026-12-08): its speed is fair.

## Alternatives

- **Incremental fixes on the current model** (CodeReview007 deferred refresh,
  CodeReview008 F15 target location): low risk, but keeps rescans, string
  identity and separate search windows. Kept as a fallback if P0 fails.
- **DuckDB in-process for all item sets**: queries release the GIL, but
  ingesting a folder from Python without Arrow/NumPy costs more than today's
  whole load. Rejected for folders; remains the CSV engine.
- **SQLite in memory**: same ingestion cost; weaker natural sort support.
- **A separate engine process for panes**: isolation, but IPC and duplicated
  memory add latency to every navigation and keystroke. Rejected for folders.
- **`QSortFilterProxyModel`**: sorting and filtering on the Qt thread; the
  stalls FSPaneArch001/002 removed would return. Rejected.
- **NumPy/Arrow columnar core in Python**: excluded from the build today, and
  natural sort and fuzzy matching still need custom kernels.
- **C for the new engine**: no new toolchain, but the walker, regex search,
  glob, fuzzy matching and thread-safe streaming would be hand-written or
  wrapped. More code and more crash risk than Rust with existing crates.
- **`fd`/`rg` as external processes only**: works today, but every stage pays
  process start, text parsing and coarse cancellation, and stages cannot share
  batches. Kept as an optional fallback stage.
- **Embedding Nushell or PowerShell**: large runtimes with their own type
  systems; the pane needs a small, typed, file-focused stage set.
- **Rust application with a Python plug-in API (dropping PyQt)**: smaller
  memory, faster start, no GIL in the UI and a single executable. But the data
  path is already native or moves to the Rust engine here, and the rewrite
  would replace Qt widgets, shell integration (icons, context menus, drag and
  drop), QuickView, all plug-ins and the Python test suite. Reconsider only if
  profiles after P3 show Python/Qt as the remaining bottleneck.

## Runtime Effects

- Startup: one Rust extension module loads with the existing C module. No
  helper process for local folders, `fd` or `rg`.
- Build: Rust toolchain and PyO3 build step in `build.py` and CI; freeze
  collects the `.pyd` like `_fsparser`.
- Memory: native columns and packed strings replace per-entry Python tuples; the
  expected footprint per item is lower. Measure at 200k and 1M items.
- CPU: deltas replace rescans; batch operations no longer rescan large
  folders. Native kernels release the GIL, so the Qt thread stays responsive.
- I/O: verification rescans only at defined points; no new polling.
- Threads/processes: one query worker per pane, one store worker per open
  location, existing tool processes for `fd`, `rg` and Everything.
- Cancellation and disabled paths: closed locations release their store;
  sources without live updates add no watchers.

## Tests

- Engine unit tests: sort parity with `natural_key`, filter parity with the
  QuickTable predicates, Find, multi-column sort, Unicode and case rules.
- Plug-in columns: batch value production, separate sort keys, computed values
  arriving late (missing sorts last, re-sort on arrival), and rejection of
  values outside the declared type.
- Chain tests: column propagation, chained tools (filter, then Search files,
  then Delete), Backspace between steps, cancellation from any step,
  first-batch latency, and parity of the embedded
  walker and searcher with `fd`/`rg` CLI output on fixtures.
- Delta oracle tests: random change sets applied to a snapshot equal a rescan
  of the same folder; position vectors equal a fresh query.
- Qt integration: insert/remove rows keep cursor, selection and scroll; no
  reset for small deltas; deleting a pane's location navigates away.
- Sources: streaming, cancellation and error handling for folder, flat, `fd`,
  `rg`, Everything, archive and process sources.
- Actions: Copy/Move/Delete/Open/QuickView on search results; target
  deduplication; refusal for items without targets.
- Performance suite gates: `pane.load.*`, `filter.*`, `refresh.*`,
  `selection.*`, `copy.*`, plus new delta and search-result workloads.
- Manual: keyboard workflow on search results, history and Back/Forward,
  network folders, DPI and theme.

## Implementation Steps

1. **P0 spike and gates**: build a PyO3 module through `build.py` and freeze;
   prototype native sort/filter with the GIL released, an embedded
   walk-and-search chain, and a delta-applied Qt model on the 200k fixture.
   Stop if the targets below are not reachable.
2. **P1 item model**: Item, Schema, Source and Snapshot types; adapt the local
   folder source and current columns behind them with no behavior change.
   Done in [FSPaneArch003](../Done/FSPaneArch003.md) (v0.23.0).
3. **P2 item store and change sets**: per-location store, change journal,
   cache-invalidation split, file operations emitting deltas; panes pull by
   version (replaces the CodeReview007 deferred refresh).
   Replaced (operator, 2026-12-05) by [FSPaneArch004: Change Journal](../Done/FSPaneArch004.md):
   rescans stay the truth; no store, versions or deltas.
4. **P3 native core and incremental view**: Rust kernels, binary-insertion
   updates, row insert/remove signals.
   The incremental view served P2's deltas; revisit after FSPaneArch004, on a
   measured need. Closed (operator, 2026-12-08): speed comes from free-threaded
   Python or more work in Rust, not from this step.
5. **P4 navigation**: target/shown locations, query locations in history
   (resolves CodeReview008 F15). Open (2026-12-08): a bug, fixed in the
   concluding iteration, part 1; views are in history since FSPaneArch005.
6. **P5 pane column filters and Find**: header funnel, operators per type.
   Changed (operator, 2026-12-05): filters are typed terms in the Filter Bar,
   not header menus, starting with the native Filter Bar on the display name
   (Filter Files 002); multiple terms, column terms and an extended mode
   follow in Filter Files 003, after P6, P7 and P8. See the decisions under
   Modules.
   Also the Text extra sort, deferred from FSPaneArch003 (operator,
   2026-12-05): 32-34 ms at 200,000 entries today; adapt the parallel Name
   sorter (ties in Name order, unknown values last, NUL) for about 10-15 ms,
   measured on a real Path column such as search results. Closed (operator,
   2026-12-08), as P3: speed comes from free-threaded Python or Rust.
7. **P6 virtual folders and search steps**: step model and chains, tool
   scopes (folder, current items, selection), embedded `fd`/`rg` steps,
   Everything and flat view as sources, breadcrumbs and "open in other pane";
   retire the separate result windows. First slice:
   [FSPaneArch005: Generated Views](../Done/FSPaneArch005.md) (`fd` and `rg`).
8. **P7 plug-in API**: publish the new API, migrate bundled plug-ins, remove
   the old API, document migration. Moved (operator, 2026-12-08) to
   [Roadmap 002](../Plan/Roadmap002.md) priority 5; the old API stays.
9. **P8 identity**: identity-based comparisons (F04, C08) and rename tracking.
   Proposed (2026-12-08): closed without code, in the concluding iteration,
   part 7.

## Acceptance Criteria

State on 2026-12-08 in brackets. The open ones close with the
[concluding iteration](#task--guidelines), whose criteria they became.

- `pane.load.large` first paint ≤ 150 ms (today 254 ms), sorted and complete,
  with built-in columns. No caching or provisional rendering. [Met: 59.7 ms,
  [Directory Enumerator 002](../Done/DirectoryEnumerator002.md).]
- Filter Bar slowest large-folder query ≤ 100 ms (today 290 ms). [Met: 18.7 ms,
  0.25.0.]
- A single added/removed file in a 200k-item folder repaints within 10 ms of
  its change set, without a model reset or rescan. [Superseded: rescans stay
  the truth (2026-12-05).]
- Copying 10,000 files into a 200k-item folder performs no full rescan until
  the batch's verification rescan. [Superseded, as above.]
- Worst Qt heartbeat gap ≤ 16 ms during load, filter, sort and deltas. [Met,
  but for the known limit of very large marked selections (F13, 2026-12-08).]
- `fd`, ripgrep and Everything results open in a pane with sort, filter,
  Find, QuickView and file actions; first rows paint before the tool finishes.
  [Met: FSPaneArch005, FSPaneArch006 and Find Files 003; column filters are
  Filter Files 003.]
- Filter a folder, run Search files on the remaining items, select results and
  Delete: the files are deleted, their rows disappear without a rescan, and
  Backspace returns to the filtered folder. Column filters on the results do
  not rerun ripgrep. [Met: FSPaneArch006.]
- Repeated Backspace and Enter navigate relative to the requested location.
  [Open: part 1.]
- All bundled plug-ins work on the new API; the old API is removed and its
  migration documented. [Moved to Roadmap 002; the old API stays (2026-12-08).]
- Visiting a virtual folder's address runs its search; typing a readable
  address runs its chain. [Open: part 3, added 2026-12-08.]
- Flat view follows the pane's `Ctrl+.`; `Ctrl+F` and `Ctrl+Shift+F` in a
  search result list its rows as shown. [Open: parts 2 and 6, added
  2026-12-08.]

## Reviewers

### 2026_10_26 - GitHub Copilot

- Role: Reviewer
- Activity: Design
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 872K
- Outcome: Initial design from the user's direction to rethink the pane as an
  item table over pluggable sources, with change sets, native kernels and a new
  plug-in API. Latency targets and the P0 gate are proposals, not measurements.
  Awaiting review and decisions 1-5.

### 2026_10_26 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 872K
- Outcome: Added pipelines (typed stages, pipeline locations, pane API) and
  chose Rust for the engine because the `ignore`/ripgrep crates and safe
  concurrency make it easier to develop than C; the P0 gate now includes the
  Rust build. Open decisions extended to 1-7.

### 2026_10_26 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 872K
- Outcome: Reframed pipelines per the user's clarification: result sets are
  virtual folders, tools take the pane's items or selection as scope, and the
  chain is shown as breadcrumbs. A command language is optional (decision 6).
  A Rust UI rewrite was discussed and not adopted.

### 2026_10_26 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 872K
- Outcome: Added preliminary measurements (suite, stage breakdown, std-only Rust
  probes). Per user decisions: no snapshot cache, no progressive rendering,
  target 150 ms for a complete sorted 200k folder. Specified the column
  contract: typed values and optional sort keys from plug-ins, batch
  production, computed columns arriving as change sets; no Python comparators.

### 2026_11_15 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Claude Fable 5.2
- Effort: Extra High
- Context Window: 1M
- Outcome: Needs revision before P0. The direction holds: enumeration is the
  measured floor and change sets are the largest win. Four findings block
  approval: F01 and F02 (operations on multi-folder and stale rows), F06 (one
  update path) and F15 (split into independent tasks). F12 corrects one speed
  lever. Fixed two dead CodeReview008 links and added the status line; the
  design text is otherwise unchanged. No application code changed.

Requested focus: speed, fewer edge cases, data safety. Priorities are High,
Medium and Low, to avoid the P0-P8 phase names.

#### Data Safety

**F01 - High: batches from several folders can overwrite themselves.**
Virtual folders make multi-folder selections the normal input, but
[FileTreeOperation](../src/main/resources/base/Plugins/Core/core/fileoperations.py)
assumes one parent: the layout comes from `dirname(files[0])` and destinations
are checked only against the disk, before anything runs. Probe: moving
`a\x.txt` and `b\x.txt` into an empty folder left one `x.txt` (from `b`), with
no prompt and both sources gone. Copy silently kept the second. With three
items, one order flattened them and another failed on a missing subfolder.
Paste and drop pass external multi-folder lists to the same class today.
Required: map every source to its destination during preparation and refuse
the batch before any mutation when two map to one name, ignoring case. Define
one layout for multi-folder batches. Drop a selected item that lies inside a
selected folder. Commands that assume one folder (Pack, Batch File Renamer,
Checksum, Robocopy, Compare) refuse multi-folder selections unless they opt in
with tests. Fix the existing overwrite in its own task first.

**F02 - High: result rows describe the past; destructive commands must check
them.** A folder pane rescans on activation. A result set can be minutes old,
spans many folders, and Delete acts on the path. Required: each file-backed row
keeps what was listed (volume and file ID, else type, size and modification
time). Delete, Move and Rename from a virtual folder re-read each target
without following links during preparation and put mismatches in the existing
skipped-errors summary. Rows from `fd`, ripgrep and Everything get the ID from
one stat per returned row (10 µs measured). Decision for the user: whether
ordinary folders adopt this check or keep name-based behavior.

**F03 - Medium: define what a command acts on.** Marks are a subset of the
visible rows today: [the view](../src/main/python/fman/impl/view/__init__.py)
drops marks whose rows a filter hides. Selection "by item key", column filters
and streaming can break that silently. Required: targets are the marked and
visible rows at command capture, else the cursor row. Rows arriving later never
join a running command. Several match rows of one file are one target, and the
confirmation counts targets.

**F04 - Medium: the engine is read-only and the operation layer stays.** State
in Scope that the Rust engine has no filesystem mutation entry points and that
item selection is an adapter in front of the existing `fman.fs` operations.
Snapshot values and change-set fields never parameterize a mutation, as
[PlugIn.md](../PlugIn.md) already requires for listing identities.

**F05 - Medium: contain the walker and searcher.** In-process, a native fault
or a failed allocation (Rust aborts) ends the application during a running
transfer, and a blocked network read cannot be canceled. PDF and CSV previews
use helper processes for this reason. FO01, an undiagnosed native crash during
pane refresh, and CS05 are still open in [CodeReview099](../Plan/CodeReview099.md).
Required: P0 compares one persistent helper process for walking and searching
(ending it is a hard cancel) with in-process hosting, against a stated
throughput budget. Memory-only kernels (keys, sort, filter, find) stay
in-process. In both cases: row and byte caps per result set with the
"incomplete" marker, unwinding panics and no memory maps.

#### Fewer Edge Cases

**F06 - High: one update path: a hint, then an authoritative re-read.** Drop
"exact deltas" with producer-supplied values. The local filesystem and the
host already emit `notify_file_added/changed/removed(url)` after each mutation.
The store turns each into a re-read of that one entry and derives the change
itself. Probe: `NtQueryDirectoryFile` with the entry name returns the record
the scanner parses. 10,000 of 10,000 single-entry reads equaled the scan
through the same `_fsparser`, at 12 µs each. A missing name returns no record;
the filesystem resolves case and returns the on-disk name. This removes wrong
producer values, name matching, link-metadata rules and identity capture as
separate concerns. It needs no new producer API and is the input a directory
watcher ([Roadmap002](../Plan/Roadmap002.md) priority 3) would use. 10,000 copied
files cost about 0.12 s of re-reads, against 34-61 s of rescans today
([CodeReview007](../Done/CodeReview007.md)). Keep a coalesced rescan outside
the native scanner's scope (UNC, FAT), when the hint names the location
itself, when the returned name is not the requested one ignoring case
(wildcard or short-name match), and at task end.

**F07 - Medium: a total order, then one merge.** Sorting is stable over
enumeration order, so ties follow scan order. Appended and streamed rows arrive
in another order, so "position vectors equal a fresh query" cannot hold.
Required: every sort ends with a tie-break on the row key. Then replace "binary
insertion for small deltas, re-query for large" with one path: sort the changed
rows and merge them into the retained order. Probe at 200k in Python, an upper
bound for native code: insertion 2.2 ms, re-sorting the previous order 12.8 ms,
same result. Retained keys live along one store lineage and are dropped when a
rescan differs; state this against the R08 refusal in
[FSPaneArch002](../Done/FSPaneArch002.md).

**F08 - Medium: row key, target and identity are three things.** A file ID
cannot be the row key: hard links share it, a match row is a file plus a line,
and one file can appear twice. Define the row key (unique per snapshot), the
target (the URL acted on) and the identity (the check token for F02, marks and
rename tracking). Favorites and history stay lexical: identity needs I/O, fails
offline, and two paths to one folder are different favorites.

**F09 - Medium: result sets are static in the first version.** Remove "live
updates flow through steps" and reruns on verification: regaining focus would
rerun a search. Rows change through the application's own operations on their
targets (the F06 re-read, per target) or an explicit refresh. While a tool
streams, rows append in arrival order and are sorted once on completion, so
rows do not move under the cursor. Back to a result set shows retained rows
under a count and byte cap, or "expired, press Ctrl+R". History and session
restore never start a search.

**F10 - Medium: locations are structured values, not parsed strings.**
`rg://C:/src?text=TODO&glob=*.py` cannot be parsed reliably: application URLs
are not percent-encoded, and `&`, `=`, `#` and `%` are legal in names and
patterns. The archive path parser had this class of bug (fixed in 0.20.4).
Keep chains as typed steps with one serializer for persistence; `fman.url`
functions apply to real locations only. Steps scoped to a selection hold
explicit target lists and are session-only. Decision 6: no command language.

**F11 - Medium: `pane.get_path()` in a virtual folder is undefined.** Copy and
Move default to the opposite pane's path; New folder, Paste, Pack here and the
terminal use the active pane's. These are the [FlatView](FlatView.md) blockers
this plan inherits. Proposal, consistent with the 2026_09_17 approval there: a
chain with one real root returns it and prompts show it; rootless sources
(Everything, processes) have no path and those commands refuse. Carry
FlatView's parity matrix into Tests.

#### Speed

**F12 - Medium: where the 150 ms goes.** Measured at 200k entries (see Review
Validation): kernel enumeration 77-100 ms, C parse 52 ms, Name keys 81 ms, sort
30 ms. Enumeration is the floor and takes half to two-thirds of the budget.

- Large buffers are not a lever. NTFS returned about 64 KiB per call (733
  calls) for 64 KiB, 1 MiB and larger buffers, through both
  `GetFileInformationByHandleEx` and `NtQueryDirectoryFile`; larger buffers
  were slower. The current information class is the cheap one
  (`FileIdBothDirectoryInfo` took twice as long). Remove this lever from
  Findings.
- Overlap is the lever, and it needs enumeration off the GIL: a second Python
  thread recovered 22 ms (195 to 173 ms). The target holds only if parsing and
  key building finish inside the enumeration time on native threads, and
  nothing serial but the sort follows. Gate P0 on that pipeline. Decision 1:
  keep `_fsparser` until the pipeline beats it; F06 reuses it unchanged.

**F13 - Medium: marks on the Qt thread break the 16 ms criterion.** Marks live
in `QItemSelectionModel` and are remapped on Qt at every commit: about 30 ms at
200k marked rows, before Qt's own selection update. Moving a large selection
gives the source pane continuous removals with everything marked. Required:
marks are an engine-side set remapped on the worker and painted from the model,
as the pattern-selection preview already is. Commits are coalesced to one per
frame, and wait while an inline editor or a drag is active (a model reset
closes the editor; probed).

**F14 - Low: two specifications to add.**

- Snapshot representation. Copying immutable columns per delta is O(n): 8 ms
  for the tuple columns at 200k, which cannot meet 10 ms at 1M items. Specify
  append-only columns with per-row validity by version (or chunked columns),
  the compaction rule and the memory while two versions are alive.
- Case folding and natural keys with parity by construction: ASCII in native
  code, other names through Python's own `str.lower` and `casefold`, as
  `natural_keys` does today. Build the folded column at the first filter, not
  at load. Decision 7: port the current fuzzy scoring with the Python matcher
  as the oracle.

#### Scope and Sequence

**F15 - High: this is nine tasks.** [AGENTS.md](../AGENTS.md) asks for
independently planned and completed tasks, and the Rust gate in P0 blocks work
that needs no Rust. Suggested order, each with its own document and gate:

1. The existing overwrite in F01.
2. Target and shown location (CodeReview008 F15).
3. Store, hints and re-read on the current `Listing` model, replacing the
   CodeReview007 setting. Gate: `copy.flat.large` within 15 % of
   `copy.flat.large.deferred`.
4. Row key, total order and model-owned marks (F07, F08, F13).
5. Native kernels behind the same interface; the Rust P0 belongs here, with the
   toolchain target, locked crates, license notices and a frozen-build load as
   exit criteria. Gates: `pane.load.large` and `filter.large`.
6. Results in panes from the existing `fd.exe`, `rg.exe` and Everything, with
   F01-F03 and F11.
7. Column filters and Find.
8. A hosted walker and searcher where a measurement asks for it (F05).
9. The plug-in API last and once ([Roadmap002](../Plan/Roadmap002.md) wants it stable
   through 1.x): add `Source` beside `FileSystem.scan`, whose result is already
   an item batch, and remove the old API in a later release.

Acceptance criteria to add: no mutation when two sources share a destination;
a replaced target is refused; hidden rows are never acted on; ending the search
helper during a Copy leaves the Copy unaffected; the heartbeat criterion names
its mark counts (none, 1,000, all).

#### Review Validation

Disposable probes through `build._environment()` in temporary folders, removed
afterwards. No application tests, suite, build or performance catalog were run.
The suite fixtures are not on this machine: timings come from a generated
folder of 200,000 empty files with 73-character names, warm, medians of five.

| Measurement                                                     | Result              |
| --------------------------------------------------------------- | ------------------: |
| `scan()`, current code                                          | 173.5 ms            |
| Kernel enumeration only, two folder instances                   | 77-100 ms           |
| `_fsparser` parse and `finish`                                  | 52.4 ms             |
| Name keys / sort                                                | 81.4 / 30.4 ms      |
| Enumerate, parse and keys per batch: one thread / reader thread | 195.0 / 173.3 ms    |
| One added entry: insertion / re-sort / copy of tuple columns    | 2.2 / 12.8 / 8.0 ms |
| Single-entry `NtQueryDirectoryFile`: reused / new handle        | 12.4 / 60.4 µs      |
| Mark capture / restore, 200,000 marked rows                     | 3.3 / 26.0 ms       |

Not verified: anything in Rust, the suite fixtures, network and non-NTFS
volumes, end-to-end timings for F06, and F01 through the Paste and drop
commands themselves (reproduced on `MoveFiles` and `CopyFiles` directly).

### 2026_11_15 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Claude Fable 5.2
- Effort: Extra High
- Context Window: 1M
- Outcome: At the user's request, restated the Task with its two motivations:
  fast generation of the item table, for performance and for composability
  and modularity. Renamed the former Motivation list to Background. User
  clarifications: the native engine is a tool, not the goal, and file
  operations stay outside it, so F04 stands. The load target is judged
  feasible as Windows enumeration time plus 30-40 ms; this is an estimate
  from measured parts, not a demonstration. The F12 note on decision 1 and the
  F15 order are under discussion and not yet revised. No other design text or
  application code changed.

### 2026_11_15 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Claude Fable 5.2
- Effort: Extra High
- Context Window: 1M
- Outcome: User decision: the existing per-folder sort memory stays as is.
  Persistence now says so; the draft had moved the sort to per source type.
  The order proposed in F15 is withdrawn: the plan's own sequence stands.
  Three changes remain proposed and undecided: the spike generates the table
  from a folder, P1 and P3 merge so the table is native before the store is
  built, and decision 1 is settled with enumeration inside the engine.

### 2026_11_15 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Not exposed by host
- Effort: High
- Context Window: Not exposed by host
- Outcome: Independent design review; needs revision. Added F16-F18 on scan/
  change-set ordering, shared-source cancellation ownership and exact chained-
  tool scope. Earlier F01-F14 concerns are not independently reproduced here;
  the later withdrawal of F15's proposed order is respected. The plan's phase
  sequence, per-folder sort memory and approved API-replacement scope are not
  changed. No application edits, tests, probes or benchmarks were performed.

#### F16 - High: Publication Versions Do Not Define Scan/Delta Ordering

- Evidence: Change Sets queues updates on a store worker and Failure Behavior
  rejects stale versions, but neither defines a full scan's relationship to
  changes accepted while it runs. A version assigned when work finishes is not
  evidence that its input is newer.
- Failure sequence: a verification scan reads a folder before a new file is
  added; the add hint is applied and published; the scan then finishes and
  replaces that snapshot without the new file. A late field-computation result
  can similarly overwrite values after its source item changed. Rejecting old
  pane query revisions does not protect the shared store from these cases.
- Required: define the store's location epoch, scan base/event boundary and
  publication order. Serialize publication and reconcile hints received during
  enumeration before exposing the verified snapshot, or use another explicit
  rule that prevents accepted changes being lost. Field updates must identify
  the input row revision they computed, not merely receive a new version on
  completion. Late callbacks from a closed/reopened location must be rejected.
  This complements F06's authoritative re-read; it does not require trusting
  producer-supplied metadata or rescanning for every hint.
- Checks: deterministically interleave scan, add/remove/rename hints, a late
  computed-column result and location close/reopen. Once a change is accepted,
  an older scan/job must not roll it back. The final store must equal an
  authoritative rescan after all inputs settle.

#### F17 - Medium: Shared Stores Need a Separate Cancellation Lifetime

- Evidence: Layers and Ownership shares one store per open location between
  panes, while Virtual Folders gives a chain one cancellation token and Failure
  Behavior says cancellation stops sources. The owner of a shared source and
  the meaning of its last consumer disappearing are not specified.
- Failure sequence: panes A and B share a folder source; A navigates away or
  cancels its chain. Cancelling that source with A stops B's input. Conversely,
  retaining every source to protect B can leave jobs or watchers running after
  both panes close. Per-pane latest-wins query jobs alone do not decide this.
- Required: distinguish per-pane query/chain cancellation from shared-store
  source ownership. Specify acquisition/release, the final-consumer stop path,
  cancellation of unshared downstream stages and stale-callback rejection on
  reopening. One pane must not cancel work still required by another; no
  consumer must mean no source-specific recurring work.
- Checks: two panes sharing a source while one filters, cancels, navigates or
  closes; close the final pane during enumeration; reopen before an old callback
  arrives. Assert the surviving pane still completes and final release stops
  workers/watchers without blocking Qt.

#### F18 - High: Tool Adapters Must Preserve the Captured Input Scope

- Evidence: tools can take a folder, current pane items or selection, but the
  chain contract does not define an immutable scope capture or how library/CLI
  stages distinguish these inputs. F03 defines action selection and F10 defines
  serialized locations; neither specifies this tool-adapter boundary.
- Failure sequence: Filter `*.py` then Search files is implemented by passing
  the folder root to the searcher, which also searches excluded files. Treating
  an explicitly empty item/selection scope as an omitted scope can expand it to
  the whole folder. The resulting rows then become apparently valid input to
  Copy/Delete even though the user never included those files.
- Required: distinguish folder scope, a captured view result and an explicit
  selection, including empty scope versus no scope. Bind item/selection scope
  to its snapshot/query revision so later arrivals or UI edits cannot enlarge a
  running tool. Specify when folder rows expand into descendants rather than
  leaving that to each adapter. Embedded and external stages must honor the
  same contract; unsupported provider targets must fail explicitly instead of
  falling back to a real root or URL interpreted as a native path.
- Checks: filtered and empty panes, an empty explicit selection, new rows while
  the tool runs, folder rows, and unsupported archive/provider targets. Record
  exactly which files the searcher opens; excluded/outside-scope sentinels must
  never be searched or become targets of the downstream operation.

#### Review Validation

- Read the complete current plan, including the latest reviewer clarifications.
  F16-F18 are contract/counterexample findings, not new runtime reproductions or
  independent confirmation of the older native timings and mutation probes.
- Validation is document-only: required sections, unique finding IDs, existing
  relative link targets, Pending index placement, whitespace and preservation
  of the complete pre-review document as an unchanged prefix.
- No application source changes, tests, native probes, performance catalog,
  toolchain changes or build/freeze were run. Implementation remains unauthorized.

### 2026_11_25 - GitHub Copilot

- Date: 2026_11_25
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M
- Role: Reviewer
- Activity: Review
- Verdict: Changes requested
- Outcome: Code-grounded design review against the current 0.21.0 codebase and
  recent repository decisions. Added F19-F23 covering F01's interaction with
  the 2026-11-25 same-name policy in `TODO.md`, Qt coupling blocked by F13's
  model-owned marks, hidden-file/link/read-only source parity, virtual-folder
  pane interactions, computed-column lifecycle and conflicting unresolved P0
  decisions. Prior F01-F18 records are preserved verbatim; no application code
  changed and implementation remains unauthorized.

#### F19 - High: Reconcile F01 With the `TODO.md` Same-Name Policy and Separate the `_src_dir` Layout Bug

- Evidence: F01 blocks P0 on fixing the Paste/Drop same-name overwrite first
  and refusing any multi-folder batch where two sources map to one name. On
  2026-11-25 the user closed that Paste/Drop item in [TODO.md](../TODO.md),
  accepting "last file survives" and documenting it in
  [docs/advanced.md](../docs/advanced.md). Meanwhile,
  [FileTreeOperation._get_dest_url](../src/main/resources/base/Plugins/Core/core/fileoperations.py)
  still sets `self._src_dir = dirname(files[0])`.
- Failure sequence: two independent issues are tangled in F01:
  1. **Collision policy**: keeping "last file survives" in virtual folders
     where multi-folder `F6` Move is routine still permanently deletes earlier
     same-named sources without a prompt.
  2. **Order-dependent path layout** (a bug regardless of collision policy):
     selecting `[C:\root\a.txt, C:\root\sub\b.txt]` derives
     `_src_dir = C:\root`, maps `b.txt` to `dest\sub\b.txt` and fails when
     `dest\sub` does not exist; reversing the order sets
     `_src_dir = C:\root\sub` and flattens both into `dest\`. Selecting a
     folder together with a descendant file queues redundant or conflicting
     transfers.
- Required: record an explicit user decision on whether virtual-folder
  Copy/Move refuses same-name collisions or shares the documented Paste/Drop
  rule, and decouple the `_src_dir` layout bug: specify one deterministic
  multi-folder destination layout and ancestor-subsumes-descendant pruning
  before P6 virtual-folder actions ship.

#### F20 - High: F13's Model-Owned Marks Require Redesigning Four Active `QItemSelectionModel` Consumers

- Evidence: F13 requires moving marks out of `QItemSelectionModel` into an
  engine-side set painted from the model to satisfy the 16 ms Qt heartbeat
  target at 200k marked rows. Four existing Qt integrations assume
  `QItemSelectionModel` holds marks:
  1. [FileListView.contextMenuEvent](../src/main/python/fman/impl/view/__init__.py)
     checks `selectionModel().isSelected(index)` and transiently calls
     `ClearAndSelect | Rows` / `clearSelection()` for right-click on an
     unmarked row.
  2. [DragAndDrop.mimeData](../src/main/python/fman/impl/model/drag_and_drop.py)
     relies on `QAbstractItemView::startDrag` passing
     `selectionModel()->selectedIndexes()`; moving marks off
     `QItemSelectionModel` causes drags to carry only the clicked/cursor row.
  3. [widgets.py](../src/main/python/fman/impl/widgets.py) connects
     `view.selectionModel().selectionChanged` to refresh extended status totals.
  4. Pattern-selection preview (`_delegate.preview_rows` in
     [view/__init__.py](../src/main/python/fman/impl/view/__init__.py))
     overlays a preview set on top of `QItemSelectionModel`.
- Required: specify the complete model-owned mark integration with F13:
  explicit `startDrag`/`mimeData` reading marked keys (with target
  deduplication and skipping targetless rows), transient right-click target
  override without touching `QItemSelectionModel`, a dedicated `marks_changed`
  signal for status bar and plug-in consumers, and unified preview-overlay
  painting.

#### F21 - High: Specify Windows Link-Target Metadata, Hidden-File Ownership and Read-Only Source Capabilities

- Evidence:
  1. [windows/listing.py](../src/main/resources/base/Plugins/Core/core/fs/local/windows/listing.py)
     follows `_LINK_TAGS = (0xA0000003, 0xA000000C)` via `os.stat()` for
     `is_dir`, `size` and `mtime`, while preserving the **link's own**
     `attributes` (including `FILE_ATTRIBUTE_HIDDEN`, see
     [PaneRendering001](../Done/PaneRendering001.md)) and **link's own**
     128-bit identity.
  2. Real folders keep hidden entries in the snapshot so `Ctrl+.` toggles them
     without rescanning. By contrast, `ignore`/`fd` and `ripgrep` prune hidden
     directories during traversal by default, whereas an explicit `fd` search
     with `hidden=true` would be silently hidden by a pane whose `show_hidden`
     is off. In a flat/recursive view, a non-hidden file under a hidden folder
     (`.git\config`) has `FILE_ATTRIBUTE_HIDDEN == 0` on itself
     ([FlatView](FlatView.md) requires treating it as hidden).
  3. `0.21.0` ([Archives001](../Done/Archives001.md),
     [zip.py](../src/main/resources/base/Plugins/Core/core/fs/zip.py)) added
     `FileSystem.read_only_message` and an in-memory archive member-list cache
     covering `.zip`, `.7z`, `.tar` and compressed tars. The `Source`
     capabilities list omits read-only refusal messages and archive member-list
     reuse.
- Required:
  - If native NTFS enumeration moves into Rust, preserve the target-vs-link
    metadata split and define cancellation/fallback when a symlink points to an
    offline UNC share or unresponsive volume so one dead link cannot stall a
    200k scan past 150 ms.
  - Define hidden-visibility ownership per source: view-filtered (carrying an
    inherited-hidden bit for flat views) for folder/flat sources, versus
    query-owned for `fd`/`rg`/`Everything` where `Ctrl+.` either does not apply
    or states that a rerun is required.
  - Add `read_only_message` (or write-refusal capability) to `Source` and state
    that archive sources retain cached member lists across subfolder navigation
    instead of re-running 7-Zip.

#### F22 - Medium: Specify Virtual-Folder Pane Interactions (Inline Rename, Drop Targets, Icons, Status Totals and QuickView)

- Evidence: F11 defines `pane.get_path()`, but five pane interactions assume
  one directory root and one row per file:
  - **Inline rename (`Shift+F6` / `F2`)**: [edit_name](../src/main/python/fman/impl/view/__init__.py)
    edits column 0 in place. When column 0 shows a relative/full path or one of
    several `rg` match rows for the same file, editing the cell text directly
    is ambiguous (typing `\` to move vs basename rename; updating sibling match
    rows).
  - **Drag-and-drop**: [DragAndDrop._get_drop_dest](../src/main/python/fman/impl/model/drag_and_drop.py)
    drops onto the hovered row or `get_location()`. Dropping onto a folder row
    in a virtual folder should target that folder's real `target` (when
    writable), whereas dropping onto a file row or empty space in a chained or
    rootless view must follow an explicit rule. Dragging out must deduplicate
    targets and skip/refuse targetless rows.
  - **Shell icons**: [ListingIcons](../src/main/python/fman/impl/model/listing_icons.py)
    skips icons whenever `not listing.location.startswith('file://')` and builds
    paths from `location + '/' + name`. Virtual folders need icon resolution
    keyed on each row's `target` and `attributes`, preserving cloud/reparse/UNC
    guards.
  - **Extended status bar**: [StatusEntries](../src/main/python/fman/impl/status_bar.py)
    builds URLs via `join(location, name)` and computes free space from
    `native_local_scope(location, listing)`. In `rg` match results, summing raw
    row sizes would multiply one file's size by its match count; specify
    whether totals deduplicate by target and when free space is shown.
  - **QuickView**: specify target resolution on match rows (optional scroll to
    match line) and avoiding reload churn when moving between matches of the
    same file.

#### F23 - Medium: Specify Computed-Column Lifecycle and Consolidate Conflicting P0 Decisions

- Evidence:
  1. **Computed columns** (for example [Directory Size](../src/main/resources/base/Plugins/Core/core/directory_size/calculator.py)):
     the design states that computed values arrive as field change sets and the
     view re-sorts on arrival, and F16 requires row-revision tagging. Neither
     specifies (a) that computed columns must never run when hidden/disabled
     (repository disabled-feature rule), (b) how a column declares which inline
     fields invalidate it (hash on size/mtime vs folder size on explicit
     refresh), or (c) how progressive updates avoid moving rows under the
     cursor or in/out of active column filters while the user navigates or
     presses Delete.
  2. **Unresolved conflicts before P0**: the design body, F05, F12 and the
     third `2026_11_15` record disagree on Decision 1 (keep `_fsparser` in C vs
     move NTFS enumeration into Rust), whether P1 and P3 merge, and whether
     `fd`/`rg` run in-process (Scope) or in a persistent helper process (F05).
     Also note coordination with the deferred [PyQt6Migration](../Plan/PyQt6Migration.md):
     avoid introducing new PyQt5-only idioms (such as `sip.transferto` in
     [drag_and_drop.py](../src/main/python/fman/impl/model/drag_and_drop.py))
     in the rewritten table/drag layer.
- Required: before authorizing P0, consolidate one revised design that settles
  Decision 1, the P1+P3 merge question, the F05 helper-process vs in-process
  benchmark gate, the F01 virtual-folder collision policy, and exact P0
  exit criteria (including PyO3 `abi3` build and freeze in `build.py` /
  `application.spec` and memory at 200k/1M items).

#### Review Validation

- Read [Plan/FSPaneArch003.md](FSPaneArch007.md) in full and cross-checked
  referenced host/Core implementations (`fileoperations.py`, `listing.py`,
  `windows/listing.py`, `view/__init__.py`, `drag_and_drop.py`,
  `listing_icons.py`, `status_bar.py`, `widgets.py`, `zip.py`,
  `directory_size/calculator.py`), [TODO.md](../TODO.md),
  [FlatView.md](FlatView.md) and [PyQt6Migration.md](../Plan/PyQt6Migration.md).
- Appended this review record without modifying any prior text or application
  source code; verified all added relative links resolve to existing files.
- No tests, probes, builds or benchmarks were run; implementation remains
  unauthorized.

### 2026_12_05 - GitHub Copilot

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M
- Role: Reviewer
- Activity: Rename
- Outcome: At the operator's request, moved this plan from `Plan/FSPaneArch003.md`
  to `Plan/FSPaneArch004.md` and added the Modules list. `FSPaneArch003.md` is
  now the focused plan for P1, the item table and the `Listing`. Links in other
  documents that mean this plan now point here. Operator decision of the same
  day: the Filter Bar stays in Python until module 3 is done. No other text
  changed.

