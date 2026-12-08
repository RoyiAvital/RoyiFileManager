# Everything Plug-In 002: Everything 1.5

Status: Planned (2026-12-08): Task & Guidelines. It follows
[Find Files 003](../Done/FindFiles003.md) and waits for the release of Everything 1.5:
on 2026-12-08, 1.5.0.1424b is a beta. It continues
[Everything Plug-In 001](../Done/EverythingPlugIn001.md), which pinned
1.4.1.1032 and left 1.5 to a separate certification.

The bundled Everything moves to 1.5, and Find files (Everything) gains what 1.5
adds: properties such as Tags as columns and functions, duplicates by content,
indexed folders that change without a restart and the means for a live view of
a result, which this task considers as an option.

## Task & Guidelines

- **Goal**: operator, 2026-12-08: "Create `Plan\EverythingPlugIn002.md`. In it
  write the upgrade to 1.5 with the other goodies it brings (See `TODO`, move
  from there). Also consideration of some kind of live view with option for
  timely updates or so."
  - **From TODO** (moved here, 2026-12-08):
    - "Update to Everything 1.5 when released. It supports tags on Windows
      files."
    - "Update to Everything 1.5 when released. It supports searching for
      duplicates."
  - **Where 1.5 stands** (voidtools, 2026-12-08): 1.5.0.1424b Beta, with a
    portable x64 ZIP and a published SHA-256. Its
    [SDK 3](https://github.com/voidtools/everything_sdk3) (MIT license, 3.0.1.12
    of 2026-10-16) talks to Everything over a named pipe per session and
    instance: `\\.\PIPE\Everything IPC Session <session-id> (<instance-name>)`.
    The earlier interfaces, including the plug-in's `WM_COPYDATA` queries, still
    work with 1.5.
  - **What 1.5 brings** ([What's New](https://www.voidtools.com/everything-1.5/)):

    | 1.5 feature            | For RoyiFileManager                                                                                |
    | ---------------------- | -------------------------------------------------------------------------------------------------- |
    | Properties             | Optional columns from the reply (Tags, Length, Dimensions, Title) and their functions in the sheet |
    | Tags (TODO)            | `tags:` and a Tags column; tags are set in Explorer's Details tab                                  |
    | Find duplicates (TODO) | Within the results, by any properties: `dupe:size;sha256` finds equal content                      |
    | Index Journal          | Changes to indexed files, with old and new paths: an input of a live view                          |
    | Result list changes    | A kept connection learns that a result changed: an input of a live view                            |
    | Folders at run time    | `-add-folder` and `-folders`: no new ini and no restart                                            |
    | Natural sort           | Everything's order matches the pane's natural Name order                                           |
    | New match options      | Match prefix, suffix and diacritics; ignore punctuation and white space                            |
    | FAT indexing           | To evaluate: FAT and exFAT removable drives, outside the index today                               |
    | Faster searching       | Faster pages; nothing to do                                                                        |

  - **Duplicates, 1.4 and 1.5**: 1.4 already has `dupe:`, `sizedupe:` and
    `dmdupe:`, found in the whole index. 1.5 finds them within the results, by
    up to 8 properties and by content (`dupe:size;sha256`: the SHA-256 of files
    of equal size, which reads them). It adds `dupe-from:`, `distinct:` and
    `unique:`.
- **Scope**:
  - **Included**:
    - **The engine**: the portable Everything 1.5 x64, pinned by SHA-256 in
      `build.py`, with its license reviewed. The private named instance
      `RoyiFileManager` and its state under `UserSettings`, as today. The
      version check accepts the certified 1.5 build; today it refuses 1.5.
    - **The upgrade**: `Everything.json` and its folders are kept. The first
      start on 1.5 may rebuild the index of those folders; the status bar shows
      it. The 1.4 database and ini are removed once 1.5 runs.
    - **The interface**: Find files (Everything) uses 1.5's named pipe: pages
      through the viewport (`Everything3_SetSearchViewportOffset`), property
      requests and the new search flags. Whether the UI Demo keeps
      `WM_COPYDATA` is for the design.
    - **Indexed folders** change at run time (`-add-folder`, `-folders`)
      instead of a new ini and a restart.
    - **Properties**: Tags first, as an optional column of an Everything
      result, filled from Everything's reply, and `tags:` in the options sheet;
      other properties after it. Indexing a property is an opt-in per property:
      Everything reads the files to gather it.
    - **Duplicates**: the options sheet's Duplicates group gains 1.5's forms
      (`dupe:size;sha256`, `dupe-from:`, `distinct:`, `unique:`). A duplicates
      result shows its groups: sorted by the compared values, with a line
      between groups, as Everything's dupe lines.
    - **The sheet's other 1.5 changes**: the picture filter is `image:` in 1.5
      (`pic:` in 1.4); rows for the new match options.
    - **A live view**: the consideration below, decided in the design.
    - [search.md](../docs/search.md), the plug-in's README, CHANGELOG, tests
      and the live smoke (`build.py smoke-everything`) on 1.5.
  - **Excluded**:
    - Writing tags or other properties to files: a separate task, since it
      changes files.
    - Everything Server, HTTP and ETP; attaching to the user's own Everything
      (as in 001).
    - NTFS and ReFS volume indexing, the Everything service and administrator
      rights (as in 001).
    - Content search: 1.5 still reads file content at search time; Search
      files (`rg`) stays the content tool.
  - **Compatibility**:
    - Find files (Everything) and its UI Demo keep the behaviour of Find Files
      003. Results stay static unless a live view is turned on.
    - No Registry writes, no service and nothing before the first query, as in
      001.
- **Live View (Consideration)**: [Find Files 003](../Done/FindFiles003.md) decided that
  a result is static, as those of `fd` and `rg`: "The concept is the list is
  static unless the application itself does something. We don't count for 3rd
  party changes." This task considers an optional live view on top of it, for
  the user who turns it on.
  - **Mechanisms**:

    | Mechanism          | Needs                  | Catches                                | Cost                                                  |
    | ------------------ | ---------------------- | -------------------------------------- | ----------------------------------------------------- |
    | Timed requery      | 1.4 or 1.5             | Every change, after up to one interval | Up to 10 requests per tick; seconds for `dupe:`       |
    | Result list change | 1.5, a kept connection | What Everything sees, at once          | A waiting thread per live result; a reread per change |
    | Index Journal      | 1.5                    | Creations, deletions, moves and edits  | Cheap, but cannot tell if a new file matches          |

    - **Timed requery** runs the query again every interval and keeps the rows
      by key. It also works on 1.4, so it could come before the upgrade.
    - **Result list change** (`Everything3_WaitForResultListChange`): Everything
      evaluates the query as files change and tells a kept connection; the
      result reads its pages again. SDK 3: "Pipe connections can be kept open
      if you wish to monitor result list changes."
    - **Index Journal** (`Everything3_GetJournalInfo`, `Everything3_ReadJournalW`,
      1.5.0.1397a or later): each change with its old and new path. Removals
      and moves apply to the rows as the application's own changes do
      ([FSPaneArch006](../Done/FSPaneArch006.md)); whether a new file matches
      the query only Everything knows, so the journal pairs with one of the
      other two.
  - **The option for timed updates**: an interval setting (for example 5 s, off
    by default), or a **Live** toggle per result on the strip's second line or
    on a kept result.
  - **Guardrails**, if adopted:
    - Off by default. Off, there is no thread, timer or kept connection.
    - It runs only while the result is shown in a pane, and stops when the
      pane leaves it, the window is minimized or the plug-in closes.
    - It pauses while a command from the result runs or asks for
      confirmation. Move, Rename and Delete still read each target before
      acting (FSPaneArch006).
    - Rows keep their keys, so marks and the cursor stay; a row that leaves
      takes its mark. It publishes at most once a second, and the pane's
      heartbeat stays ≤ 17 ms.
    - The status says it: "live · updated 09:41:07". Ctrl+R still reruns at
      once.
    - A later step, such as Search files (`rg`) on a live result, stays
      static: it searched the items it captured.
  - **Open for the design**: Everything only, or a host feature that reruns any
    result (`fd`, `rg` too) on a timer; events (1.5) or a timer (also 1.4); a
    setting or a toggle per result.
- **Acceptance Criteria**:
  - The bundled Everything is a certified 1.5 build, verified by SHA-256 and
    license, and `build.py smoke-everything` passes on it.
  - Find files (Everything) and its UI Demo pass their tests on 1.5, and every
    form of the options sheet works on 1.5.
  - After the upgrade, the folders of `Everything.json` are searched, and no
    1.4 process or database is left.
  - Adding or removing an indexed folder takes effect without restarting
    Everything.
  - Tags set in Explorer's Details tab show in the Tags column and match
    `tags:`.
  - `dupe:size;sha256` finds the files of equal content in a fixture, and the
    result shows their groups.
  - With a live view off, nothing runs between queries. With it on, a change
    shows within its interval (within 1 s with events), the heartbeat stays
    ≤ 17 ms and marks stay.
- **Dependencies**: Find Files 003 (the strip mode, the generator and My
  Computer); the release of 1.5, unless the operator certifies a beta.
- **Open for the design**:
  - The pipe interface from Python (`ctypes`), the SDK 3 library or Rust
    (operator, 2026-12-08: "In future we'll move many operations to Rust and
    leave only the upper surface in Python.").
  - Which properties to offer as columns, and which to index.
  - The duplicates result's groups in the pane, and marking all but one file
    of each group.
  - FAT indexing for removable drives.

## Design Review

Not started: it follows Find Files 003 and the release of Everything 1.5.
