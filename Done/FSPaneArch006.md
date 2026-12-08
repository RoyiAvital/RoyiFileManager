# File System and Pane Architecture 006: Actions in Generated Views

Status: Completed (2026-12-08): implemented, reviewed and fixed. Superseded statuses: Implemented (2026-12-08), ready for the implementation review; Final Design (2026-12-08), after the reviews of Neon and Astra and the operator's decisions; Initial Design, ready for review (2026-12-08); Planned (2026-12-07), Task & Guidelines only. It builds on [FSPaneArch005](../Done/FSPaneArch005.md)'s rows, targets and `view://` locations, and on [FSPaneArch004](../Done/FSPaneArch004.md)'s journal and rules. The second slice of P6 of [FSPaneArch007](../Plan/FSPaneArch007.md), the grand plan.

[FSPaneArch005](../Done/FSPaneArch005.md) shows `fd` and `rg` results as views in the pane, opens their files and copies them. This task adds the commands that change files: Move (F6), Rename (Shift+F6) and Delete (F8, Delete, Shift+Delete) act on a view's files, and the view follows those changes without rerunning the search. Drag and drop out of a view works as from a folder. The application targets one computer and one user, so a command acts on the path and reports a file that is gone; the one new check is that two files with the same name never meet in one destination.

## Task & Guidelines

- **Goal**: Operator direction (2026-12-07): "Limit `Plan\FSPaneArch005.md` to presenting results. Create `Plan\FSPaneArch006.md` for the additional operations." A search result is acted on where it is shown, as a file in a folder is.
  - **Operator decisions (2026-12-07)**, recorded in the grand plan:
    - "We aim for single computer single user use case." Verifying that a file is the exact same one (by file ID) matters only when several programs change the files at once, which is not a goal. This settles [FSPaneArch007](../Plan/FSPaneArch007.md#data-safety) F02 without a file-ID check.
    - Copy and Move from a view refuse same-name files before starting and list them.
    - From the operator clarification in [FSPaneArch005](../Done/FSPaneArch005.md): displayed files are static, and browsing does not poll them. A command captures the distinct target paths of the chosen rows and, before acting, checks only those: each is still at its path and of the same kind (file or folder). The command's existing confirmations and safety checks stay.
  - **Operator direction (2026-12-07): smooth and fast.** "What I care is to keep things smooth and fast. Also for copy / move / delete file operations."
    - The target check reuses the metadata read each command already makes (Move and permanent Delete read each item's type); Delete to the Recycle Bin, which reads none today, adds one read per file, small next to the shell operation.
    - A view follows Move, Rename and Delete natively, off the Qt thread: rows leave or change without rerunning the search and without resetting the pane's model.
    - Delete to the Recycle Bin is slow per file today: Core calls `send2trash` once per file, one shell operation each, although the bundled `send2trash` takes a list in one operation. Tracked on its own in [TODO.md](../TODO.md) (operator, 2026-12-07); this task uses Delete as it is then.
- **Scope**:
  - **Included**:
    - Move (F6) from a view, as Copy from a view in FSPaneArch005: the files go directly into the destination, and two files with the same name, ignoring case, refuse the Move before anything moves.
    - Delete from a view, to the Recycle Bin (F8, Delete) or permanently (Shift+Delete): the rows' files, each once. The confirmation counts files, not rows.
    - Rename (Shift+F6) in a view: the file name only, not its relative path. On a matching-line row it renames the line's file.
    - Drag and drop out of a view, to the other pane or another program, as Copy or Move of the targets. A drop onto a view is refused.
    - The target check above. A target that is gone or has changed kind is reported in the command's skipped-errors summary and not acted on.
    - Views follow the application's own changes through the journal, with [FSPaneArch004](../Done/FSPaneArch004.md)'s pure function and rules: removed rows leave, a verified move retargets its rows and a changed file is read again. An ambiguous case or an overflow marks the view stale ("Ctrl+R to update") and never retargets.
    - Which other Core commands work in a view, and which refuse. Commands that assume one folder (Pack, Batch File Renamer, Checksum, Compare) refuse files from several folders unless they are adapted and tested ([FSPaneArch007](../Plan/FSPaneArch007.md#data-safety) F01).
    - [search.md](../docs/search.md), [advanced.md](../docs/advanced.md#same-named-files-in-one-batch) and CHANGELOG.
  - **Excluded**:
    - File-ID checks and following changes by other programs while a view is open: Ctrl+R updates a view.
    - Paste into a view and New folder in a view: a view has no folder of its own.
    - Plug-in commands written for folders, and a plug-in API for views (P7).
  - **Compatibility**:
    - The `fman` plug-in API is unchanged.
    - Commands in folders are unchanged. Paste and drop into a folder keep "only the last file survives" ([advanced.md](../docs/advanced.md#same-named-files-in-one-batch)).
- **Acceptance Criteria**:
  - Move, Rename and Delete from a view act on present targets as in a folder. A target that is gone or has changed kind is reported and not acted on. Several matching lines of one file are one target.
  - Move from a view with two same-named files refuses before anything moves and lists the names; all sources and the destination are untouched.
  - Delete and Rename update the view's rows without rerunning `fd` or `rg`. A move the view cannot verify marks it stale; it never retargets a row.
  - A result that arrives after a Move, from a view still running, never brings the moved row back.
  - **Speed**: Move, Rename and Delete from a view prepare and run as fast as the same files from their folders (within 5 %), and the view's update keeps the pane's heartbeat ≤ 17 ms at 200,000 rows.
  - No view open: no journal subscriber is added.
- **Inputs From the FSPaneArch005 Reviews**: findings that belong to these commands, for the Initial Design.
  - Neon 2: Rename edits only the file name (`FileListView.edit_name` and `RenameListener` refuse path separators). Drag and drop needs the target URLs. Status totals count each target once.
  - Astra 2: capture the marked visible rows, and the cursor only when there are no marks. Several matches at one path are one target; distinct hard-link names stay distinct. If every target is rejected, do nothing and never fall back to the cursor. Its file-ID evidence is dropped by the single-user decision.
  - Astra 5: a batch read before a move must not bring the moved row back. One publisher per run orders result batches and journal records.
  - Astra, Copy and Move: map every source to its destination before writing; a refusal leaves everything untouched. Test reordered inputs and a folder selected with a file inside it.
  - [FSPaneArch007](../Plan/FSPaneArch007.md) F01 (commands that assume one folder), F03 (what a command acts on) and F22 (pane interactions).

## Design Review

### Initial Design - Claude Opus 5.5

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Architecture & Data Flow**:
  - **Where things stand** (code read for this design):
    - The journal ([journal.py](../src/main/python/fman/impl/journal.py)) records every change the application makes: `removed`, `moved` (one record per same-volume rename) and `changed`. A move across volumes is a copy and a delete, so it reports `added` and `removed`. Trash and permanent Delete report `removed` per item; no-replace Rename reports `moved`.
    - A pane showing `view://n` already reloads through the journal: the registry publishes `changed view://n` after each publication ([views.py](../src/main/python/fman/impl/views.py) `Registry._notify`), and the pane's `FileWatcher` reloads it.
    - A row has a slash-free key, a label (its path relative to the view's root) and a target: the root joined to the label (`_target`). `targets(urls)` gives each target once.
    - Copy from a view uses `_view_targets` ([commands](../src/main/resources/base/Plugins/Core/core/commands/__init__.py)): each target once, without those inside a chosen folder, and a refusal when two share a name, ignoring case. `SearchResultListener` refuses Move, Rename and Delete in a view (`_VIEW_REFUSED`), and the model gives view rows neither the edit nor the drag flag ([listing.py](../src/main/python/fman/impl/model/listing.py) `flags`).
  - **Following changes: the views' follower** (new, in `views.py`).
    - **Subscription**: the registry subscribes one function to the journal when it holds its first view, and unsubscribes when it holds none. With no view, no subscriber: as the Task requires.
    - **On the publishing thread** the function only filters and posts, as FSPaneArch004 requires: it skips `view://` records (the registry's own), and keeps a record when its path or its destination is a view's root, under it, or above it, or a target retargeted outside the root (below). It adds the view to a dirty set and wakes the follower's worker; one wakeup is outstanding at most.
    - **The worker** (one thread, started on the first wakeup, ended after 5 s idle) drains the dirty set. For each view it reads `journal.records(view.sequence)` from one read, turns the records into **edits** and appends them to the view. Each view reads the journal's sequence when its run starts (`Registry.start`), as a scan does.
  - **Edits, applied by whoever publishes** (Astra 5: one publisher orders result batches and journal records).
    - An edit is path-level: `remove P` or `move P to Q`, with P the old path, compared case-insensitively on `file://` (Windows), Q kept as reported. Edits are kept per view, in order.
    - `follow(listing, root, edits)`, a pure function, returns the listing with the edits applied, the count of rows removed, and the stale reason if any. It is applied:
      - by the run's publisher to each snapshot of a running view (`Registry._publish` and `_finish`), so a row a batch read before a Delete never comes back;
      - by the follower's worker to a finished view's listing, which it then stores and notifies as a publication does.
    - Under the registry's lock, the worker publishes only when the view has no run; otherwise the run's next publication applies the new edits. A run that starts (Ctrl+R) clears the edits and takes a new sequence.
  - **Rules** (FSPaneArch004's table, with Astra 7's identity findings):

    | Record                | Rows it concerns     | Effect                                                                                              |
    | --------------------- | -------------------- | --------------------------------------------------------------------------------------------------- |
    | `removed` X           | Target X, or under X | The row leaves, with its mark                                                                       |
    | `moved` X to Y        | Target Y, or under Y | The row leaves first: Y was replaced                                                                |
    | `moved` X to Y        | Target X, or under X | The target becomes Y with the rest of its path; the row keeps its key and its mark                  |
    | `changed` X           | Target X             | Size and time are read again (one `stat`); in a result of lines, the view notes that a file changed |
    | `changed` X (folder)  | Targets under X      | Each is checked (one `stat`); a row whose target is gone leaves                                     |
    | `added` X             | None                 | None: a result is a fixed set; Ctrl+R reruns it                                                     |
    | Records out of window | All                  | The view is stale ("Changed since the search: Ctrl+R updates"); it stops following, never retargets |

    - **Out of window** means the view's sequence left the journal's window (16,384 records): stale at any size, as FSPaneArch004 decided.
    - **A retargeted row's label** is its new path relative to the root, or its absolute path when the target left the root. `os.path.join` ignores the root for an absolute path, so `_target` needs no change. The display shows where the file went.
    - **Lines of one file** share its target: they leave or retarget together.
    - **Moves across volumes** are `removed` and `added`: their rows leave, as in a folder. Pairing the two records to retarget is path replay, not evidence (Astra 7).
    - **Changes by other programs** are not in the journal: Ctrl+R updates the view (single user, operator 2026-12-07).
  - **The pane** takes a followed listing as any publication: a refresh of the same location; rows keep their keys, so marks, the cursor and the Filter Bar stay. The new listing is built off the Qt thread (`Listing.create`, native); the pane's commit resets the model, as each publication does today (see the review questions).
  - **Commands** (Core):
    - **Capture** (F03, Astra 2): the marked visible rows, or the cursor row when none is marked. `views.targets(urls, kinds=True)` gives each target once, with the kind the row listed (file or folder). Several lines of one file are one target; distinct hard-link names stay distinct. When every target is rejected, nothing runs; the command never falls back to the cursor.
    - **`_view_targets(urls, verb, distinct_names)`**: drops targets inside a chosen folder (they move or go with it). With `distinct_names`, two names equal ignoring case refuse the command before anything changes, and the alert names the verb ("Nothing was moved").
    - **The target check** (operator, 2026-12-07): each target is still at its path and of the listed kind. It reuses each command's own read:
      - Move: `FileTreeOperation._gather_files` already reads `is_dir(src)`. It compares the kind, and a gone or changed target goes into the existing skipped-errors summary, without a prompt.
      - Delete: `_Delete` reads each target's kind (`os.lstat`, one call) before preparing it; permanent Delete already reads it in `prepare_delete`. A gone or changed target is counted and reported once, at the end.
    - **Move (F6)**: `Move._takes_views`, with `distinct_names`. The destination is a folder: a view is refused, as for Copy.
    - **Delete (F8, Delete, Shift+Delete)**: the confirmation counts targets ("these 3 files"), not rows. No name check: two `readme.md` in different folders delete fine.
    - **Rename (Shift+F6)**: the file name only. In a view the editor shows the target's name (the model's `EditRole` gives the label's last part) and column 0 is editable. `RenameListener` maps the row to its target, refuses separators as today, renames in the target's folder and puts the cursor back on the row's URL: the row keeps its key.
    - **Drag out of a view**: rows are draggable. The drag carries each target once (`setUrls`), for Explorer and other programs, and the row URLs in a private format. A drop on the other pane reads the row URLs, so Copy and Move from a drag pass `_view_targets` and its name check. A drop on a view stays refused.
    - **Other commands**: `_VIEW_REFUSED` keeps Cut (a later Paste could not check names), Paste, New file and folder, Duplicate, Pack, Unpack and Symlink. Plug-in commands that assume one folder (Batch File Renamer, Checksum, Compare, Robocopy, Edit attributes) refuse targets from several folders; the implementation inventories each with a test (F01).
  - **Docs**: [search.md](../docs/search.md) (Search Results: what works, what refuses, how a view follows), [advanced.md](../docs/advanced.md#same-named-files-in-one-batch) (Move from a view), CHANGELOG.

- **Alternatives Considered**:
  - **Rerunning the search after each operation**: slow for large searches, and the result changes under the user (FSPaneArch004).
  - **Checking every target after each operation**: one `stat` per row per operation. The journal makes the cost follow the changes.
  - **Key-level edits in the run's sink**: a record would have to be matched against rows not yet read. Path-level edits applied at publication need no coordination with the generator.
  - **Pairing `removed` and `added` records into a move across volumes**: path replay is not evidence of identity (Astra 7). Rows leave instead.
  - **Row removal in the Qt model (`beginRemoveRows`) instead of a new listing and a reset**: a new model path for each kind of edit. A publication of 200,000 rows already keeps the heartbeat at 11 ms (GeneratedViews001); measured first, adopted only if the gate needs it.
  - **File-ID checks**: dropped by the single-user decision.
  - **Cut from a view**: a later Paste gets plain files and keeps "the last file survives" ([advanced.md](../docs/advanced.md#same-named-files-in-one-batch)); refused until Paste can check names.

- **Runtime Effects**:
  - **No view**: no subscriber, no thread; unchanged.
  - **Views open, no change concerns them**: per record, a prefix check against each view's root and its few outside targets, on the publishing thread.
  - **A change concerns a view**: the worker reads the records once, applies them in one pass over the rows (Python, a piece at a time, handing the GIL over as the sink does) and builds a new listing natively. Delete of 1,000 files from a 200,000-row view: one pass and one listing, not one per file.
  - **Commands**: Move adds one comparison per target to its existing read. Delete to the Recycle Bin adds one `lstat` per target, small next to the shell operation (each file is still its own `send2trash` call: [TODO.md](../TODO.md)).
  - **Memory**: the edits of a view (a few per operation), freed with the view.
  - **Cancellation and stale results**: a run that starts clears the edits; a view removed or expired drops its edits; the worker checks that a view's listing is the one it read before storing its result.

- **Planned Tests**:
  - **Unit, `follow`** (pure): a file and a folder removed; a move inside and outside the root (labels relative, then absolute); a move onto a target (that row leaves); a case-only rename; `changed` on a file and on a folder; `added` ignored; lines of one file together; edits applied in order and idempotently; out of window marks stale and never retargets.
  - **Unit, the registry**: subscribed with the first view and unsubscribed with the last; a running view's next snapshot keeps a removed row out (Astra 5); Ctrl+R clears the edits.
  - **Unit, Core commands**: Move from a view refuses same names and changes nothing (reordered inputs, a folder chosen with a file inside it); Delete counts targets and takes two same names; gone and changed-kind targets are reported, not acted on; Rename edits the file name only and keeps the cursor on the row.
  - **Qt (`SearchStripIT`)**: Delete from a view removes its rows without a new `fd` run; Move retargets rows and keeps their marks; Rename updates every line row of the file; the drag carries each target once; a drop on a view is refused.
  - **Performance suite**: `view.fd.follow`: Delete of 1,000 files from a 200,000-row view; the pane's heartbeat ≤ 17 ms, and the time from the last record to the paint. Move and Delete of the same files from a view and from their folders, within 5 %.

- **Questions for the Reviewers**:
  1. A followed listing resets the pane's model as each publication does. Is the measured 11 ms at 200,000 rows enough, or should the first version remove rows in place?
  2. Retargeted rows show absolute labels when the file left the root. Is that clear enough, or should they also carry a mark?
  3. The worker is one thread for all views, ended when idle. Is a per-view publisher (the run's ticker kept alive) simpler?

### Review - Gemini 4 Neon

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested before implementation. The architecture — path-level edits through a pure `follow()` function, reusing `_view_targets` and `FileTreeOperation`, keeping `Shift+F6` inline rename on the filename only, and refusing unadapted folder-bound commands — fits [FSPaneArch005](../Done/FSPaneArch005.md) and [FSPaneArch004](../Done/FSPaneArch004.md) cleanly. The concrete conflicts below with chained `rg` searches, `DragAndDropListener`, `Rename` selection offsets and the follower lifecycle should be settled in the Final Design.
- **Findings**: Independently audited the Initial Design against [views.py](../src/main/python/fman/impl/views.py), [search_contents/generator.py](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py), [core/commands/\_\_init\_\_.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py), [fileoperations.py](../src/main/resources/base/Plugins/Core/core/fileoperations.py), [drag_and_drop.py](../src/main/python/fman/impl/model/drag_and_drop.py), [model/listing.py](../src/main/python/fman/impl/model/listing.py), [status_bar.py](../src/main/python/fman/impl/status_bar.py), [PlugIn.md](../PlugIn.md) and bundled plug-ins (`BatchFileRenamer`, `FileAttributesEditor`, `ChecksumFiles`, `Robocopy`, `comparator.py`, `explorer_properties.py`).
  1. **High - Retargeting a row outside `view.input.root` breaks chained `rg` searches and creates a volume-dependent inconsistency**:
     - If a same-volume Move (`C:\src\a.cpp` → `C:\dest\a.cpp`) keeps the row with absolute label `C:\dest\a.cpp`, [items_of](../src/main/python/fman/impl/views.py) passes that label to [search_contents/generator.py](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py), where both `make_hit` (`commonpath`) and `_relative` (`splitdrive`) immediately raise `ValueError('Search result is outside the captured root.')` (and when `prefix` is non-empty, `prefix + label` produces malformed paths).
     - Keeping same-volume moves out of `root` while cross-volume moves (`C:\src` → `D:\dest`) and `Ctrl+R` remove them also creates a volume-dependent UX inconsistency and forces the subscriber to track arbitrary outside-root targets per view.
  2. **High - `DragAndDropListener._get_command` silently turns Drag-to-Move from a view into Copy**:
     - In [core/commands/\_\_init\_\_.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py), `DragAndDropListener._get_command` forces `is_copy_not_move = True` whenever `src_scheme != dest_scheme`. Reproduced: `_get_command(['view://1/a.txt'], 'file://C:/dest', False)` returns `'copy'`, so emitting private `view://` row URLs in `dropMimeData` breaks Drag-to-Move onto a local folder pane.
     - `DragAndDrop.canDropMimeData` checks `dirname(url) == dest_dir`; it must evaluate `file://` target URLs (so dropping a file onto its own folder is disabled) while rejecting drops onto a `view://` pane, and `mimeData` must deduplicate selected columns/targets (especially for multiple matching lines of one file).
  3. **High - `Rename` (`Shift+F6`) has selection-range, `EditRole` cache and stale-target bugs**:
     - [Rename.__call__](../src/main/resources/base/Plugins/Core/core/commands/__init__.py) computes `selection_end = _find_extension_start(basename(file_under_cursor))`. On `view://1/sub|foo.txt:42`, `basename` is `'sub|foo.txt:42'` (index 7 instead of 3), selecting all of `'foo.txt'` including its extension when the editor opens with `'foo.txt'`. Compute `file_name` from `basename(views.target(file_under_cursor))`.
     - In [ListingModel.data](../src/main/python/fman/impl/model/listing.py), return `text.rsplit('\\', 1)[-1]` for `EditRole` on column 0 of `view://` without overwriting `_text_cache[key]` (shared with `DisplayRole` and `ToolTipRole`).
     - In `RenameListener.on_name_edited`, validate target existence and kind before calling `exists(new_url)` / `samefile(new_url, target_url)` (so a gone target never raises an uncaught `FileNotFoundError`), and pass the row URL as the cursor URL to `_Rename`.
  4. **High - Follower lifecycle bugs: `changed(folder)` stat storm, running→finished edit handoff, flat-view `labels` and subscriber lifetime**:
     - **`changed X (folder)` stat storm**: Calling `os.stat` on every target under `X` on the shared follower thread after a single bulk `notify_file_changed(folder)` (e.g., >1,024 files in File Attributes Editor or archive unpack into a 200,000-row view) triggers 200,000 serial `os.stat` calls (~1.5 s local, minutes on UNC), starving all other views. Cap per-folder re-stats (e.g., ≤ 256 targets under `X`; mark the view stale above that), and remember that in [PlugIn.md](../PlugIn.md) `notify_file_changed(folder)` reports direct children of `folder`.
     - **Running→finished edit handoff**: Specify that a running view keeps cumulative edits from its run's start sequence (re-applied to each fresh `Sink.snapshot`), whereas a finished view applies only newly drained incremental edits to `view.listing`. At `_finish`, apply cumulative edits, clear `view.edits` once `view.run = None`, and re-check `journal.sequence() > view.sequence` so records arriving during `_finish` are neither double-applied nor dropped.
     - **Flat views (`labels is None`)**: When `follow()` retargets any row in a flat view ([GeneratedViews001](../Done/GeneratedViews001.md) omits `labels`), it must materialize `labels` while preserving `names` (original row keys), `identities`, `created_ns=(1,)*n`, `scope` and line `extra` columns so `reconcile` keeps marks and cursor.
     - **Subscriber lifetime**: Because kept and expired views remain in `Registry._views` for the entire session, subscribing while `self._views` is non-empty never unsubscribes once a single search runs, and wastes CPU/memory rebuilding 200k-row views sitting unseen in history. Subscribe only while at least one view is active (`watched > 0` or `run is not None`), and catch up from `journal.records(view.sequence)` on demand when `watch()` re-enters a historical view.
  5. **Medium - Target check details in `_TreeCommand`, `FileTreeOperation`, `_Delete` and link semantics**:
     - `_TreeCommand._confirm_tree_operation` reads `fs.is_dir(file_)` for a single file before showing the Move prompt; checking the expected kind there avoids prompting on an already-gone or kind-changed single target.
     - Preserve existing interactive error prompts in `FileTreeOperation._gather_files` for ordinary folders; suppress prompts into `_record_skipped` only for view target-check failures, and add an end-of-task skipped-targets summary to `_Delete` (today `_Delete` has none and silently ignores `FileNotFoundError`). Route Delete through `_view_targets(..., distinct_names=False)` so `without_descendants` runs before the confirmation count.
     - Align the kind check with `view.step.options['links']`: `LocalFileSystem.is_dir` follows links (raising `FileNotFoundError` on dangling junctions, verified), whereas `os.lstat` and `views._metadata(follow=False)` do not.
  6. **Low - `StatusEntries` scope clarity**:
     - `BatchFileRenamer`, `FileAttributesEditor`, `ChecksumFiles`, `Robocopy`, `comparator.py` and `ShowExplorerProperties` already gate on `file://` or `get_path()`, so they refuse `view://` views by default (pin with the F01 inventory test). State explicitly whether `StatusEntries` (`status_bar.py`, mentioned in Inputs) stays count-only (`size_supported = False`) in this slice or is adapted to deduplicate target sizes.
- **Recommendations**:
  - **Answers to the three questions**:
    1. **Model reset vs `beginRemoveRows`**: Keep immutable `Listing` + reset first. At 200k rows a publication already stays within 11–14 ms (`GeneratedViews001`) and keeps one code path; add `beginRemoveRows` only if `view.fd.follow` misses the 17 ms gate.
    2. **Retargeted rows leaving the root**: Recommend **removing** rows whose destination leaves `view.input.root` (matching cross-volume Move, `Ctrl+R`, folder views and `rg`'s root containment without outside-root tracking or absolute labels). Only if the operator explicitly wants moved-out rows to stay should absolute labels be kept, in which case `items_of` and `search_contents` must handle outside-root paths safely.
    3. **One idle-timeout follower thread vs per-view ticker**: One shared idle-timeout follower thread is simpler and avoids keeping threads alive per open view — especially paired with active-only journal subscription (`watched > 0` or `run is not None`).
- **Validation**:
  - Audited referenced host, Core and plug-in source files.
  - One read-only probe confirming `DragAndDropListener._get_command(['view://1/a.txt'], 'file://C:/dest', False)` returns `'copy'` and `os.lstat` vs `os.stat` on valid and dangling Windows junctions.
  - `git --no-pager diff --check -- Plan\FSPaneArch006.md`.

### Review - GPT-6.2 Astra

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested before implementation. Keep the single-user, path-based action policy, the existing Core operations and one journal. No per-file identity checks or polling are needed. The design must distinguish **the path the user chose**, **what the operation actually committed** and **what a later view publication may safely display**. A sequence number or a stable row key cannot stand in for all three.

#### Actions Must Use the Displayed Target

1. **High - Capture the target from the displayed listing, not the latest registry listing.** In 0.26.0 [the model](../src/main/python/fman/impl/model/listing.py) gives a selected row its `view://` URL from `_displayed`, but [targets](../src/main/python/fman/impl/views.py) resolves that key from the registry's latest publication. These can differ before Qt commits a refresh. This is especially important *because* a rename preserves the row key: with key `old.txt`, the pane can show `renamed.txt` while the latest rerun maps the key back to `old.txt`. The current resolver returned `old.txt` in that setup. Both files could exist and have the expected kind. A later kind check cannot correct a wrong initial choice. Capture the immutable **shown** listing, selection/cursor and root together on Qt; resolve the captured entries on the worker. Carry those exact paths and listed kinds through the prompt, inline editor or drag. Never look them up again by key at acceptance. If a target is rejected, report it; don't fall back to another row. Test with a publication deliberately held between registry update and Qt commit.
2. **High - The existing kind read is not necessarily fresh.** [LocalFileSystem.is_dir](../src/main/resources/base/Plugins/Core/core/fs/local/__init__.py) uses cached `stat`. After warming it for a file and replacing that path with a directory, it still returned `False`; an uncached read found the directory. Reusing that answer for F6 would admit the wrong kind. At the operation boundary, use one **fresh** read for the chosen path and pass its result into preparation, with an explicit link/junction policy consistent with the displayed kind. Never let a former file enter recursive Delete as a folder. A `changed` notification must not silently promote an old file or match-line row into an actionable directory. Report missing, inaccessible and kind-changed targets distinctly. A same-kind replacement at the captured path remains eligible by operator decision. The confirmation should say when a chosen **folder and its contents** will be affected, even if its children are hidden by the view's filter. Test both replacement directions, a missing target during a batch and cancellation after the first commit.

#### Following Reports Without Inventing Moves

3. **High - “Verified move” needs an implementable definition.** I paused the first [Core move](../src/main/resources/base/Plugins/Core/core/fs/local/__init__.py) after the filesystem rename but before notification. A second Core call moved `B` to `C`; both succeeded. Actual order: `A → B → C`. [Journal order](../src/main/python/fman/impl/journal.py): `B → C`, then `A → B`. Forward path replay left the row pointing to `B`; the file was at `C`. This needs neither a second user nor an external program. Also, the proposed destination-removal rule is **not idempotent**: applying `A → B` twice removes the surviving row on the second application. A case-only rename matches both sides under the proposed lowercase rule and can drop its own row on the *first* application.

   **Required:** For an unambiguous committed move, classify source rows and displaced destination rows against the **same before-state**; preserve the former keys and remove only the latter. Apply each journal interval exactly once to a particular base. Do not equate replaying an edit on its output with replaying it on a fresh raw generator snapshot. Use exact path components for state-changing matches; folded comparisons may wake a view or conservatively refuse a collision, but must not establish ownership. On this NTFS volume, `K` and `K` were distinct directories; the current [descendant helper](../src/main/resources/base/Plugins/Core/core/fileoperations.py) pruned `K\only.txt` when `K` was selected. If spelling, path reuse or report ordering leaves two possible outcomes, mark the affected result stale rather than guessing. Specify whether unresolved rows can be acted on; don't silently perform a pending action on a newly inferred path.
   **Simpler first version:** let an operation initiated from a view associate its captured row keys and expected before/after paths with its actual committed `moved` report. Retarget those rows when the base is still valid and the endpoints are uncontested. For other reports, remove unambiguous deletions and invalidate uncertain moves until refresh. If broader automatic move following is required, define its evidence and tests first. This adds neither a second notification path nor filesystem identity I/O.
4. **High - Give publication one owner and a commit boundary.** Use the journal's existing `(through, records)` read. Bind a candidate publication to its run generation, base listing/publication and sequence through which its edits were applied. Build outside the registry lock; under the lock replace the listing **and** advance its sequence only if the expected base/generation is still current. Notify outside the lock. A lost comparison leaves the interval pending; a failed metadata read must not advance past unapplied edits. Track a new run for **all** entry points, including the parent run started by [chain recapture](../src/main/python/fman/impl/views.py), not just `Registry.start`. Separate worker I/O from the pure row transform. One publisher per view means one publication rule, not one persistent thread per view.

   Gate the difficult cases with barriers: a pre-delete batch arrives late; a move is reported during `_finish`; Ctrl+R replaces a run during the follower's read; a fresh hit for a reused source spelling arrives *after* the move. A cumulative rewrite of all raw hits cannot distinguish that last hit from an old buffered one. If the run cannot prove which it saw, suppress the ambiguous retarget and expose staleness. On overflow, discard unusable edits, retain the last coherent table and require explicit refresh. Bound pending edit memory even when a long-running search drains the ring frequently.
5. **Medium - Dragging outside the application has a different contract.** An internal drop can use a process-local drag token bound to the captured targets/kinds and run Core's collision checks. Bare `view://1/key` values are session-local and can mean something else after a rerun or in a second application instance. Treat unknown tokens as external data, not as instructions to resolve local row keys. Explorer receives ordinary file URLs; this application does not control its overwrite prompts, get per-file commit results or get a Core journal report when Explorer performs the move. A returned `MoveAction` is not proof every file moved. Either offer external Copy only in this slice or explicitly document receiver-owned Move semantics: do not promise the internal collision policy or synthesize successful removals; mark the source view potentially stale and let Ctrl+R refresh it. Keep the two cases separate in tests.

#### Performance and Reviewer Decisions

- **Q1 - Start with immutable listings, but don't infer the 17 ms gate from the streaming benchmark.** I published a 199,000-row listing in place of a 200,000-row synthetic view in the real offscreen pane, removing the first 1,000 entries and preserving identities. Across three trials per case the synchronous Qt `_commit` took **2.1–2.5 ms** with no marks, **2.3–2.7 ms** with the removed 1,000 marked and **33.1–33.6 ms** with all 200,000 marked. All 199,000 surviving marks were restored in the last case. That commit alone exceeds 17 ms, *before paint*. Constructing the next native listing took **35.2–38.9 ms** off Qt, excluding edit evaluation. This is a baseline probe, not a follower benchmark. Resolve the plan's conflicting “without resetting” and “commit resets” requirements. Keep one immutable update path initially; test removals under a large surviving selection, sorted/filtered renames and an active editor/drag. First try preparing selection ranges on the worker against a captured selection revision, or a narrow contiguous-remove path where ordering provably does not change. A Rust rebuild alone cannot remove synchronous [Qt selection restoration](../src/main/python/fman/impl/view/__init__.py).
- **Q2 - Rows that leave the root should leave this result.** This is simpler and consistent with chaining, cross-volume Move and Ctrl+R. For an in-root rename, preserve the key and change the relative label. If the root itself moved, mark the recipe stale rather than silently searching a different location. If keeping out-of-root targets is required, separate target from label and approve the changed search-scope contract first; a badge does not fix that ambiguity.
- **Q3 - One lazy shared coordinator, active views only.** Keep subscriber callbacks short on the reporting thread. Catch up an inactive retained view on re-entry; don't scan history for each file operation. `dirty` coalesces wakeups, **not** all 1,000 notifications of a slow batch. Respect [operation-local deferred refresh](../src/main/python/fman/impl/model/file_watcher.py): record every successful mutation immediately, but flush one view update at the outer boundary when live refresh is off; when on, allow bounded intermediate publications plus a guaranteed final drain. Test partial cross-volume moves (destination copied, source deletion failed), cancellation and two affected panes. Budget work per view: a bulk folder hint or one offline metadata request must not block local views indefinitely. Distinguish access denied from missing, reuse a single metadata read for duplicate target rows and avoid an O(rows × reports) replay. Measure operation wall time, post-operation settle-to-paint and worst heartbeat separately; don't shift work beyond the timer to meet the 5% goal.
- **Validation**: Four `python -B -` probes tested actual same-volume report reordering with barriers, cached kind versus disk, selection/target publication drift, case-only rename and distinct Unicode directories, full-reset Qt commit costs and the proposed rule's replay behavior. Filesystem probes used disposable fixtures. Baseline: 40 unit tests ran successfully (one skipped) and three offscreen Qt tests passed. No feature implementation or `view.fd.follow` benchmark exists yet. Exact commands:

  ```powershell
  python -B -
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_journal','core.tests.commands.test___init__.ViewTargetsTest','core.tests.commands.test___init__.DeleteTaskTest','core.tests.fs.test_local.NoReplaceRenameTest','core.tests.fs.test_local.WatchTest'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.SearchStripIT.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'test_commands_that_change_files_refuse_in_a_view',q+'test_copy_from_lines_copies_each_file_once_and_refuses_same_names',q+'test_lines_of_one_file_show_its_path_once'],env=build._test_environment()))"
  git --no-pager diff --check -- Plan\FSPaneArch006.md
  ```

### Final Design - Claude Opus 5.5

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Consolidated Design**:
  - **Operator decisions on the reviews (2026-12-08)**:
    - **A drag out of a view offers Copy only.** Explorer would perform a Move itself, with its own prompts and no journal record. Qt fixes a drag's allowed actions when it starts, for every receiver, so a drag to the other pane copies too. F6 moves.
    - **Speed gate**: the pane's heartbeat stays ≤ 17 ms while a view of 200,000 rows follows a Delete, with up to 1,000 rows marked. The case of all rows marked (33 ms in Astra's probe, spent restoring Qt's selection) is measured and recorded, not optimized in this slice.
    - **Reports out of order** (Astra 3): "the simplest and robust solution". A move that retargets rows is verified once: its final destination must exist, or the view is stale (below).
  - **What a view follows**: the application's own changes, through the journal. Rows stay inside the view's root.
    - **A row whose file leaves the root leaves the result** (Neon 1, both reviewers' Q2): a move out of the root acts as a removal, as a move across volumes and Ctrl+R do. Labels stay relative to the root, so a chained Search files (`rg`) keeps working and `_target` is unchanged. The Initial Design's absolute labels are dropped.
    - **The root itself**: removing it, or a folder above it, removes every row; moving it makes the view stale, since its recipe would search another folder.
  - **Rules**, applied by `follow` (pure):

    | Record                             | Rows it concerns      | Effect                                                                                                                  |
    | ---------------------------------- | --------------------- | ----------------------------------------------------------------------------------------------------------------------- |
    | `removed` X                        | Target X, or under X  | The rows leave, with their marks                                                                                        |
    | `moved` X to Y, Y in the root      | Target X, or under X  | The target becomes Y with the rest of its path; key and mark stay. A row already at that target leaves: it was replaced |
    | `moved` X to Y, Y outside the root | Target X, or under X  | The rows leave, as for `removed`                                                                                        |
    | `removed` the root, or above it    | All                   | Every row leaves                                                                                                        |
    | `moved` the root, or above it      | All                   | Stale: the recipe would search another folder                                                                           |
    | `changed` X (a file)               | Target X              | One `stat` reads size and time; a result of lines notes that the file changed                                           |
    | `changed` X (a folder)             | Targets directly in X | One `stat` each, up to 256 (more: stale); a row whose target is gone leaves                                             |
    | `added` X                          | None                  | None: Ctrl+R reruns the search                                                                                          |
    | A match only ignoring case         | Any                   | Stale: never removes or retargets                                                                                       |
    | Records out of the window          | All                   | Stale                                                                                                                   |

    - **One before-state per record** (Astra 3): a move first collects the rows it retargets, then retargets them, then removes the other rows whose target equals a new one. A case-only rename (`a.txt` to `A.txt`) retargets its own row and removes nothing. The rule holds on a raw snapshot whichever side of the move a hit was read on: a hit at Y alone stays; a hit at X becomes Y and replaces a hit at Y.
    - **Exact matching** (Astra 3): a record changes a row only when the paths are equal exactly. A path that matches only ignoring case makes the view stale. The subscriber's wake-up filter compares ignoring case, as the journal does: waking costs nothing.
    - **Each record applies once to a base** (Astra 3): a running view applies its run's edits to each raw snapshot of the sink, never to a followed listing; a finished view applies only the records after its sequence to its listing.
    - **Verified moves** (operator decision): the thread that converts records carries each move's destination through the later moves of the same batch, then reads each final destination once (`os.lstat`). A missing destination means the reports arrived out of order: the view becomes stale. One read per move that retargets rows, never one per row.
    - **Stale**: the status says "Changed since the search: Ctrl+R updates". The view keeps its rows and stops following. Its commands still act on the targets it shows, through the target check.
  - **Owners and publication** (Astra 4, Neon 4):
    - **A run** reads the journal's sequence when it is created (`Run.__init__`). This covers `start`, `rerun` and the parent runs of chain recapture. Its publisher converts the records since that sequence into the run's edits and applies all of them to each snapshot (`_publish`, `_finish`). The edits live on the run: a new run starts with none, and a stopped run drops them.
    - **A finished view** keeps its listing and the sequence the listing reflects. The follower reads both under the registry's lock, converts and applies the newer records outside it, and stores the result only if the view's listing is still the one it read and the view has no run. Otherwise it starts again from the stored listing. It notifies outside the lock.
    - `_finish` stores the final listing with its run's sequence under the same lock; later records are the follower's.
    - **Flat views** (no `labels`, [GeneratedViews001](../Done/GeneratedViews001.md)): the first retarget builds labels from the names and keeps names, identities, creation stamps, scope and line columns, so the pane's reconcile keeps marks and the cursor (Neon 4).
    - Pending edits are bounded by the journal's window: beyond it, the view is stale.
  - **Subscription** (Neon 4, Astra Q3): the registry subscribes one function while a view is **watched or running**, not while views are only kept in history.
    - On the reporting thread the function only filters (the roots of those views, ignoring case; `view://` records skipped), adds the view to a dirty set and wakes the follower.
    - With live refresh off, inside an operation's `deferred_refresh`, the wake-up waits for the operation's end, as pane reloads do ([file_watcher.py](../src/main/python/fman/impl/model/file_watcher.py)).
    - A view watched again (history, Back) catches up from its sequence on the follower. Beyond the window it is stale.
  - **The follower**: one thread, started on the first wake-up and ended after 5 s idle. It publishes a view at most once per `PUBLISH_INTERVAL` while records keep arriving, and once after the last. A running view is left to its run's publisher, which reads the records at its next tick.
  - **The pane** takes a followed listing as any publication (both reviewers' Q1): the model resets, and the kept keys keep marks, the cursor and the Filter Bar. This is what the Task's "without resetting the pane's model" becomes, held to the speed gate.
  - **Commands** (Core):
    - **Capture** (Astra 1): one call on the Qt thread returns the chosen rows (the marked visible rows, or the cursor row when none is marked) with the listing the pane shows. `views.targets(urls, listing, kinds=True)` resolves the keys in that listing, never in the registry's latest, and gives each target once with the kind it was listed with. Lines of one file are one target. When every target is rejected, nothing runs; the command never falls back to the cursor.
    - **`_view_targets(targets, verb, distinct_names)`**: leaves out targets inside a chosen folder (compared exactly, see Paths), then, with `distinct_names`, refuses two names equal ignoring case before anything changes. A refusal by folding is safe. The alert names the verb ("Nothing was moved").
    - **The target check** (Astra 2, Neon 5): one fresh read per target, never the cached `is_dir`, with the link rule the view listed with (`os.stat` when the step followed links, `os.lstat` otherwise). It runs before the confirmation:
      - a target that is gone, or now of another kind, is left out, and the confirmation says so ("1 file is no longer there and is skipped"); access denied is reported as such;
      - when every target is rejected, an alert, and nothing runs;
      - a former file never enters a recursive Delete as a folder;
      - only targets from a view are read: commands in folders are unchanged.
    - **Move (F6)**: `Move._takes_views`, with `distinct_names`. A view as the destination is refused, as for Copy.
    - **Delete (F8, Delete, Shift+Delete)**: through `_view_targets(..., distinct_names=False)`, so targets inside a chosen folder are left out before counting. The confirmation counts targets and names folders ("3 files and 1 folder with its contents"). Two `readme.md` in different folders delete fine. `_Delete` reports its failed targets once, at the end (Neon 5).
    - **Rename (Shift+F6)** (Neon 3, Astra 1):
      - in a view, column 0 is editable and its `EditRole` is the label's last part, without writing the text cache;
      - the selection's end comes from `basename(target)`, not from the row key;
      - the command captures the row's target and kind when it opens the editor; `RenameListener` uses that target, checks it (a fresh read) before `exists` and `samefile`, renames in the target's folder and puts the cursor back on the row URL;
      - separators are refused, as today.
    - **Drag out of a view** (operator decision; Neon 2, Astra 5):
      - rows are draggable, and the drag offers Copy only;
      - it carries each target once, as file URLs (`setUrls`); no row key leaves the process;
      - the host keeps a process-local record of the current drag from a view (its targets and kinds), set when it starts and cleared when it ends. Copy recognizes a drop of exactly those URLs and runs the checks of `_view_targets` on them, so two same names refuse the drop;
      - any other drop (Explorer, another instance) is an ordinary drop of files;
      - a drop onto a view stays refused;
      - with file URLs, `DragAndDropListener._get_command` and `canDropMimeData` work unchanged.
    - **Other commands**: `_VIEW_REFUSED` keeps Cut, Paste, New file, New folder, Duplicate, Pack, Unpack and Symlink. The one-folder plug-ins (Batch File Renamer, File Attributes Editor, Checksum, Robocopy, Compare, Explorer properties) already refuse `view://`; an inventory test pins each (F01, Neon 6).
    - **Status bar**: views stay count-only (`size_supported = False`) in this slice (Neon 6).
  - **Paths** (Astra 3): `without_descendants` compares exactly instead of with `.lower()`. NTFS tells `K` (the Kelvin sign) from `K`; `.lower()` does not, and silently left `K\only.txt` out of a Copy. The targets of one search spell their shared folders alike, so exact comparison leaves out what it should; a different spelling at worst copies a file twice or reports a moved one as gone. This also fixes Copy from a view (0.26.0).
  - **Docs**: [search.md](../docs/search.md) (Search Results: the commands, following and stale views), [advanced.md](../docs/advanced.md#same-named-files-in-one-batch) (Move from a view), CHANGELOG.

- **Review Decisions**:
  - **Accepted**:
    - Neon: 1 (rows leave the root), 2 (solved by file URLs and Copy only), 3, 4 (all four), 5 and 6.
    - Astra: 1 (capture the shown listing), 2 (fresh read), 3 (one before-state, exact matching, once per base, the Kelvin pruning), 4 (one owner, stored only on an unchanged base, all run entry points), 5 (Copy only), Q1 (measured gate), Q3 (active views only, deferred wake-up, bounded publications).
  - **Simplified or not adopted**:
    - Astra 3's first version (link each operation to its view's row keys): one general rule with the verified move covers operations from any pane, with no path from commands to views.
    - Astra 4's generation token: the run object is the generation, and the identity of the stored listing is the commit boundary.
    - Astra 5's drag token: no row keys are dragged; the process-local record holds targets.
    - Astra Q1's selection prepared on a worker: not in this slice (operator gate).
    - Barrier tests: three (a batch read before a Delete and published after it; a move reported during `_finish`; reports out of order).
    - Neon 5's prompt in `_confirm_tree_operation`: the target check runs before the confirmation, so a gone target never reaches it.
  - **Task wording this design changes**: "without resetting the pane's model" becomes a reset that keeps marks, cursor and filter, within the gate; "reported in the command's skipped-errors summary" becomes reported in the confirmation, before acting; "as Copy or Move of the targets" for drag becomes Copy only.

- **Implementation Steps**:
  1. **Paths**: `without_descendants` compares exactly. Unit test with the Kelvin sign.
  2. **`follow`** (pure, [views.py](../src/main/python/fman/impl/views.py)): the rules, one before-state per record, exact matching, stale, labels for flat views. Unit tests.
  3. **Runs and the follower**: the sequence in `Run.__init__`; edits on the run, applied by `_publish` and `_finish`; the move check; the follower with its stored-only-if-unchanged commit; subscription for watched or running views; catch-up; the deferred wake-up; at most one publication per `PUBLISH_INTERVAL`. Unit and barrier tests.
  4. **Capture and target check**: the Qt call returning rows with the shown listing; `views.targets(urls, listing, kinds=True)`; `_view_targets(targets, verb, distinct_names)`; the fresh read. Move and Delete leave `_VIEW_REFUSED`; their confirmations; the summary of `_Delete`.
  5. **Rename**: flags, `EditRole`, the selection's end, the captured target, `RenameListener`.
  6. **Drag**: flags, targets once, Copy only, the process-local record, Copy recognizing the drop.
  7. **Inventory test** of the one-folder plug-ins.
  8. **Qt tests** in `SearchStripIT`, and the performance workload `view.fd.follow`.
  9. **Docs** and CHANGELOG.

- **Validation Plan**:
  - Unit (views, journal, Core commands and file operations):

    ```powershell
    python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_journal','fman_unittest.test_listing','core.tests.commands.test___init__','core.tests.test_fileoperations','core.tests.fs.test_local'],env=build._test_environment()))"
    ```

  - Qt (`SearchStripIT`): Delete from a view removes its rows without a new `fd` run; Move retargets rows inside the root and removes those leaving it, keeping marks; Rename updates every line row of its file; a drag carries each target once and offers Copy only; a drop of same names and a drop on a view are refused:

    ```powershell
    python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner','fman_integrationtest.test_qt.SearchStripIT'],env=build._test_environment()))"
    ```

  - Performance: `view.fd.follow` (Delete of 1,000 files from a 200,000-row view, with none, 1,000 and all rows marked): the worst heartbeat, the operation's time and the time from its end to the paint, each measured on its own. Move and Delete of the same files from a view and from their folders, within 5 %:

    ```powershell
    python src/performancetest/run.py suite --test "view.fd.*"
    ```

  - Docs: `python build.py doc`. Whitespace: `git --no-pager diff --check`.

## Implementation

### Implementer - Claude Opus 5.5

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Changes**:
  - **Following** ([views.py](../src/main/python/fman/impl/views.py)):
    - `convert(records, root)` turns journal records into ops on labels (root, above, outside, only ignoring case) and verifies each move: its destination, carried through the later moves of the batch, must exist (`os.path.lexists`).
    - `_Edits` indexes the ops by label and spelling; `walk` follows a row through them in order and raises `_Unsure` on a match only ignoring case.
    - `follow` applies them: one before-state per record, moved rows keep keys and marks, a row at a move's destination leaves when another row takes it. It rebuilds the listing a piece at a time with `Pace` (`_rebuilt`).
    - `Run` keeps its sequence, ops and stale flag; `_publish` and `_finish` apply them to each raw snapshot (`_follow_run`).
    - The registry subscribes while a view is watched or running (`_update_subscription`); `_on_record` only marks runs dirty or wakes the follower; `_follow_view` stores only on an unchanged base.
    - `View.through` and `View.stale`; the status shows `STALE`.
  - **Deferred wake-up**: `defer_call` in [file_watcher.py](../src/main/python/fman/impl/model/file_watcher.py) runs a call once at the end of the thread's `deferred_refresh` scope.
  - **Capture**:
    - `DirectoryPane._get_rows` and `DirectoryPaneWidget.get_chosen_rows` read marks, cursor and the shown listing in one Qt call.
    - `views.check_targets(urls, listing)` resolves rows in that listing and reads each target now (`_stat`, the view's link rule); `views.targets` keeps its contract.
  - **Core** ([commands](../src/main/resources/base/Plugins/Core/core/commands/__init__.py)):
    - `_chosen`, `_view_targets(urls, listing, verb, distinct_names)`, `_skipped_note` and `_describe_targets`;
    - Copy and Move (`_takes_views`) pass the note to the prompt;
    - MoveToTrash and DeletePermanently share `_chosen_for_delete`;
    - Rename captures the shown listing per row URL (`_VIEW_RENAMES`); `RenameListener` resolves the row in it, reads it again and puts the cursor back on the row (`_Rename(cursor_url)`);
    - `_VIEW_REFUSED` no longer holds Move, Delete and Rename; `READ_ONLY` says the command works in a folder.
  - **Paths**: `without_descendants` compares exactly ([fileoperations.py](../src/main/resources/base/Plugins/Core/core/fileoperations.py)).
  - **Model and drag**:
    - in a view, column 0 is editable and draggable, and `EditRole` gives the file name;
    - `mimeData` carries each target once (`views.drag_targets`) and `supportedDragActions` is Copy;
    - `canDropMimeData` refuses a view;
    - `_drop_action` copies when the drag allows no move;
    - Copy recognizes a drop of the latest view drag (`views.dragged`).
  - **Tests**:
    - [test_views.py](../src/unittest/python/fman_unittest/test_views.py): `FollowTest` with nine rule cases; registry cases for subscription and catch-up, a batch read before a Delete, a record during a publication, the deferred wake-up and stale; the shown-listing check; `OneFolderPlugInsTest`;
    - Core: `ViewTargetsTest` and `WithoutDescendantsTest`;
    - `SearchStripIT`: five Qt cases; `WindowsCleanupIT`'s drop mocks allow Copy and Move.
  - **Performance**: `view.fd.follow` (workload `view-follow`, `full_tests`) in [generated_views.py](../src/performancetest/python/fman_performancetest/generated_views.py); suite dispatch, catalog, records, historical, report headline and name, harness tests and README.
  - **Docs**: [search.md](../docs/search.md#changing-files-in-a-result), [advanced.md](../docs/advanced.md#same-named-files-in-one-batch), CHANGELOG `[Unreleased]`.
- **Deviations**:
  - **No end summary for Delete** (Neon 5): the check before the confirmation reports gone files; a file that disappears during the Delete is gone as asked, as in a folder.
  - **One-folder plug-ins**: each already takes only `file://` URLs at its own boundary, and the inventory test pins that; `_VIEW_REFUSED` does not list plug-in commands. Compare resolves rows to their files and only reads them, so it works in a result.
  - **Rename** keeps the listing shown when the editor opened, not the target: the edit resolves the row in it, so the file is the one the row showed, and reads it again.
  - **Workload**: between cases the rows come back by restoring the listing, not by Ctrl+R. After an `fd` run, Windows stopped honouring the 1 ms timer: every heartbeat gap became a 15.6 ms tick, idle moments included (`removed` read 29.5 ms). The window is kept on top during the cases, and a case whose median gap exceeds 2 ms fails.
  - **`follow` builds a piece at a time** (`Pace`): built in one pass, its loops held the GIL long enough to stall the pane.
  - **`view.fd.follow` is in `full_tests`**: the regular 19-row report is unchanged; full reports have 31 rows.
- **Validation Results**:
  - Unit, 495 tests OK (9 skipped):

    ```powershell
    python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_journal','fman_unittest.test_listing','fman_unittest.test_file_attributes_editor','fman_unittest.test_batch_file_renamer','core.tests.commands.test___init__','core.tests.test_fileoperations','core.tests.fs.test_local'],env=build._test_environment()))"
    ```

  - Qt, 84 tests OK:

    ```powershell
    python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner']+[q+name for name in ('SearchStripIT','WindowsCleanupIT','SnapshotFilterBarIT','EverythingFoldersIT','ProcessPaneIT')],env=build._test_environment()))"
    ```

  - Harness, 83 tests OK:

    ```powershell
    python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-c','import sys; sys.path.insert(0, r\'src/performancetest/python\'); import unittest; unittest.main(module=\'fman_performancetest.test_filter_find_benchmark\', argv=[\'x\', \'-q\'])'],env=build._test_environment()))"
    ```

  - Performance, `python src/performancetest/run.py suite --test "view.fd.follow"`, three fresh processes (run `726e3c2a`):

    | Case                       | Longest UI pause | Records to paint |
    | -------------------------- | ---------------- | ---------------- |
    | No marks                   | 8.4–8.9 ms       | 258–266 ms       |
    | The 1,000 removed marked   | 7.9–11.4 ms      | 261–272 ms       |
    | Every row marked (199,000) | 61–88 ms         | 329–361 ms       |

    The gate (≤ 17 ms with up to 1,000 marks) holds; every row marked is recorded, as decided. The 1,000-target check took 27–29 ms.
  - Within 5 %: the check against Core's own operations on 1,000 files in a fresh folder, without panes (a session probe): Move +2.3–2.7 %, permanent Delete +5.7–6.5 %. To the Recycle Bin the share is far smaller (one shell operation per file). The check reads at the operating system's floor (`os.stat` 2.6–4.0 ms per 1,000 files, `GetFileAttributesW` 2.2–2.8 ms), so only folding it into Delete's own read would close the 0.7–1.5 points.
  - `python build.py doc`: OK. `git --no-pager diff --check`: clean.

### Implementation Review - Gemini 4 Neon

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested. The core following architecture (`convert`, `_Edits`, `follow`, paced `_rebuilt`, run-vs-follower handoff, active-only subscription, `defer_call`, shown-listing capture, Copy-only drag and `without_descendants` exact comparison) is clean, well tested (495 unit tests OK) and meets the 200k-row heartbeat gate (7.9–11.4 ms). The five bugs below (all reproduced) should be fixed before finalizing.
- **Findings**: Independently audited [views.py](../src/main/python/fman/impl/views.py), [core/commands/\_\_init\_\_.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py), [fileoperations.py](../src/main/resources/base/Plugins/Core/core/fileoperations.py), [model/drag_and_drop.py](../src/main/python/fman/impl/model/drag_and_drop.py), [view/drag_and_drop.py](../src/main/python/fman/impl/view/drag_and_drop.py), [model/listing.py](../src/main/python/fman/impl/model/listing.py), [file_watcher.py](../src/main/python/fman/impl/model/file_watcher.py), [widgets.py](../src/main/python/fman/impl/widgets.py), [fman/\_\_init\_\_.py](../src/main/python/fman/__init__.py), [generated_views.py](../src/performancetest/python/fman_performancetest/generated_views.py), tests and docs.
  1. **High - `_dragged` is never cleared and `drag_targets` resolves against the registry instead of the displayed listing**:
     - In [views.py](../src/main/python/fman/impl/views.py), `_dragged` is filled in `drag_targets` and never cleared when a drag finishes or is cancelled. Reproduced: dragging `a.txt` out of a view, leaving the view, replacing `a.txt` with a folder in its real folder and dragging it from that normal folder pane triggers `views.dragged(files) == True`, and `check_targets` refuses the normal folder Move with `a.txt is now a folder`. Any subsequent normal drag or Explorer drop with the same URLs inherits stale view kind/collision checks.
     - [DragAndDrop.mimeData](../src/main/python/fman/impl/model/drag_and_drop.py) calls `drag_targets(urls)` without passing `self._displayed`, so keys resolve against `REGISTRY`'s latest listing instead of the pane's displayed listing (Astra 1).
  2. **High - Moves overwriting a shown file from outside the root, or from an unlisted in-root source, are silently ignored**:
     - **Outside-root overwrite** (reproduced): in `convert()`, `MOVED` with `source is None` (`C:\other\x.txt` → `C:\r\a.txt`) checks only `destination == '' or destination is _ABOVE` and skips both files inside `root` and `destination is _FOLDED`, yielding `ops = []`, `stale = False`. A shown file overwritten from outside `root` keeps stale size/mtime and stale `rg` line snippets.
     - **Unlisted in-root source** (reproduced): if a view shows `b.txt` (e.g., `rg TODO` where `a.txt` did not match) and `a.txt` is moved over `b.txt`, `retargeting` is empty so `not retargeting.isdisjoint(displaced)` is `False` — `b.txt` is neither removed, re-statted nor marked stale, keeping `'OLD TODO'`.
  3. **High - `_Edits.walk` checks `self.changes` without ordering against `after`, falsely marking moved files stale**:
     - In [views.py](../src/main/python/fman/impl/views.py), `if self.changes and (label in self.changes or label.rpartition('\\')[0] in self.changes): changed = True` ignores op indices. Reproduced: `MOVED a.txt → b.txt` (op 0) followed by `CHANGED a.txt` (op 1, a new file created at `a.txt`) flags `b.txt` as `changed` and marks a `rg` lines view stale even though `b.txt` was untouched.
  4. **Medium - Shared `PUBLISH_INTERVAL` (1 s) stalls consecutive single-file operations, and `watch()`/`_finish()` eagerly spawn the follower thread**:
     - Reproduced: deleting `a.txt` updates the view in **5.1 ms**; immediately deleting or renaming `b.txt` waits **996.2 ms** because `_follow_loop` enforces a 1.0 s cooldown after the last publication across all views and separate user actions.
     - `Registry.watch()` and `Registry._finish()` call `self._wake()` unconditionally even when `view.run is not None`, `not view.watched` or `view.through == self._sequence()`, starting an idle 5 s `view-follower` thread on every search with no file operations.
  5. **Medium - `_VIEW_RENAMES` leaks full `Listing` objects on cancelled rename (`Esc`), and `_describe_targets` omits folder contents for a single folder**:
     - In [core/commands/\_\_init\_\_.py](../src/main/resources/base/Plugins/Core/core/commands/__init__.py), `_VIEW_RENAMES[file_under_cursor] = listing` keeps a strong reference to a full `Listing` (up to 1,000,000 rows) in a module-global dict; pressing `Esc` never calls `on_name_edited`, leaking it for the session and leaving stale entries.
     - `_describe_targets` returns only `basename(files[0])` when `len(files) == 1` even if `kinds[files[0]]` is `True` (a folder), omitting "with its contents" in the Delete confirmation of a single folder in a filtered view.
  6. **Low - Minor doc nit**:
     - [CHANGELOG.md](../CHANGELOG.md) writes literal ASCII `` `K` `` twice (`"`K` (the Kelvin sign) and `K`") instead of U+212A `K`.
- **Required Changes**:
  - **Fix 1**: Pass `getattr(self, '_displayed', None)` from `DragAndDrop.mimeData` to `drag_targets(urls, listing)`, and clear `_dragged` when the drag finishes (e.g., `try/finally` around `startDrag` in `FileListView` and on drop consumption). Add a regression test confirming a cancelled view drag does not affect a subsequent normal folder drag.
  - **Fix 2**: In `convert()`, when `source is None` on `MOVED`, return stale on `destination is _FOLDED` and emit `(CHANGED, destination, None)` when `destination` is a label inside `root`. In `follow()`, treat non-retargeted `displaced` rows as `changed` (re-stat in Names/Files views, stale in Lines views). Add unit tests for both.
  - **Fix 3**: In `_Edits.walk`, set `changed = True` only when a change index for `label` or its parent lies strictly between `after` and `nearest` (or `len(self.ops)` when `nearest is None`). Add a unit test for `MOVED a → b` followed by `CHANGED a`.
  - **Fix 4**: Keep immediate response for separate single-file operations (throttle only within an active burst when a view is still/re-dirtied right after publishing, not after idle wait) and call `_wake()` in `watch()`/`_finish()` only when `view.watched and view.run is None and not view.stale and view.through < self._sequence()`.
  - **Fix 5**: Bound `_VIEW_RENAMES` (single active entry or cleared when the inline editor closes) so `Esc` never leaks a `Listing`; in `_describe_targets`, include "with its contents" for a single folder (`'%s (folder with its contents)'`). Fix the Kelvin sign glyph in `CHANGELOG.md`.
- **Validation Results**:
  - Focused unit suite (`build._test_environment()`): `fman_unittest.test_views`, `fman_unittest.test_journal`, `fman_unittest.test_listing`, `fman_unittest.test_file_attributes_editor`, `fman_unittest.test_batch_file_renamer`, `core.tests.commands.test___init__`, `core.tests.test_fileoperations` and `core.tests.fs.test_local`: **495 tests OK (9 skipped)**.
  - Qt suite (`SearchStripIT` and `WindowsCleanupIT`, 28 tests): 27 OK; 1 pre-existing timing flake in `SearchStripIT.test_items_of_a_running_result_are_searched_once_it_has_finished` (`settled_view(count=3)` matched the finished 3-row parent view before async navigation to the new `contents` view completed; passed alone in 0.676 s). All 5 new `FSPaneArch006` Qt tests passed.
  - `python build.py doc`: OK (0.45 s).
  - Read-only Python probes reproducing findings 1–4 (`_dragged` hijacking a normal folder drag, outside-root overwrite ignored, unlisted in-root move leaving stale `'OLD TODO'`, `MOVED a→b` + `CHANGED a` falsely marking `b` stale, second single-file delete waiting 996.2 ms) and verifying the `CHANGELOG.md` ASCII `K` nit.

### Implementation Review - GPT-6.2 Astra

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested. Keep the immutable listing, one journal follower and path-and-kind policy. The 17 ms heartbeat gate held in the cases tested, including 1,000 *surviving* marks. The full permanent Delete command did not meet the 5% overhead target. More importantly, confirming a file can authorize recursive deletion of a replacement folder.
- **Findings** (in addition to the preceding review):
  1. **High — permanent Delete loses the confirmed kind.** [The command](../src/main/resources/base/Plugins/Core/core/commands/__init__.py#L117) has the fresh kinds before confirmation but passes only URLs to the task. [Local preparation](../src/main/resources/base/Plugins/Core/core/fs/local/__init__.py#L263) can then enumerate a directory. In a private scratch folder, the confirmation callback replaced the selected file `a` with a folder `a` containing `unselected.txt`. The real command and provider prepared `Deleting unselected.txt` followed by `Deleting a`. Neither task was executed. Carry the expected kind to the destructive boundary: a confirmed file must use a non-recursive removal path, never a fallback that visits children. Check the same boundary for Recycle Bin and Move; do not introduce file IDs or claim to prevent same-kind replacement. Add the confirmation-interleaving test.
  2. **High — a running view can republish rows it already removed.** With a four-record journal, publish raw `[a, b]` after `removed a`: the shown rows are `[b]`. Overflow the journal before the next publication of the same raw input: [the run](../src/main/python/fman/impl/views.py#L1199) now publishes **`[a, b]`, stale**. A stale badge is not a reason to undo a known removal or rename, particularly since commands still act on displayed paths. On the first ambiguous batch, retain the last safely published listing and update the status; do not replace it with raw rows at the next tick or at finish. Specify the first-publication case separately.
  3. **Medium — access denied is reported as a removal.** On `changed b`, both a `PermissionError` and a `FileNotFoundError` from the row stat produced `[a]`, **not stale**. [The metadata reader](../src/main/python/fman/impl/views.py#L252) collapses every `OSError` to `None`, which [the follower](../src/main/python/fman/impl/views.py#L942) interprets as gone. Distinguish a missing target from an unreadable one on the follower path. Keep the previous rows and mark stale on an indeterminate read; initial search metadata need not change.
  4. **Medium — the journal is bounded but a run's replay is not.** With the same four-record window, eight fully consumed batches of four left **32 ops** on the run with `stale=False`. Each relevant batch rebuilds an index of all previous ops and each raw snapshot replays them. Independently, [move conversion](../src/main/python/fman/impl/views.py#L800) walked every suffix of a rename chain: 250/500/1,000 moves took **9.7/38.3/154.1 ms** with an in-memory existence callback. The 1,000-move chain checked the **same final path 1,000 times**. Cap cumulative replay before extending it and use the last-safe-listing rule above. Memoize verified final paths per batch; cache resolved suffixes or cap work as well, since deduplicating stats alone leaves quadratic CPU work. Keep exact-spelling and out-of-order checks. An unseen row in a running search can still arrive later.

- **Performance Evidence**:
  - **Production baseline**: stock `view.fd.follow`, run `508b207e`, three fresh processes on 200,000 rows. From the last of 1,000 synthetic removal reports to completed paint: **246–278 ms** unmarked, **265–273 ms** with the removed rows marked and **321–347 ms** with all marked. Worst heartbeat across the three processes: **8.81 / 8.77 / 60.46 ms** respectively. Checking the 1,000 targets took **31.9–32.7 ms**. The fixture files stay on disk; these paint times are not Delete throughput. The stock workload also waits out the follower cooldown between cases.
  - **Two small Python prototypes, same real window**: first change only the removal-only [listing rebuild](../src/main/python/fman/impl/views.py#L957). Derive surviving spans from the removed row indices, slice the existing columns and copy packed identities 16 bytes per row in spans. Do not construct 199,000 survivor indices, slice each identity separately or gather labels that the new flat listing will discard. Keep the original row matching, native table construction, projection and reconciliation. The second prototype also changes [Qt selection capture/restore](../src/main/python/fman/impl/view/__init__.py#L250) **only** when one selection covered the entire old table and the producer proves the new listing is a removal-only child of that exact base. Then all visible survivors can be reselected in one range. Do not infer this from row counts or select newly added or previously hidden rows.

  | Marks During Removal  | Current Paint | Span Copy | Span Copy + Range | Current Max Gap | Combined Max Gap |
  | --------------------- | ------------: | --------: | ----------------: | --------------: | ---------------: |
  | None                  |        253 ms |    159 ms |            152 ms |         9.15 ms |          7.16 ms |
  | 1,000 removed rows    |        270 ms |    164 ms |            169 ms |         8.55 ms |          8.85 ms |
  | 1,000 surviving marks |        304 ms |    188 ms |            183 ms |        14.04 ms |         12.79 ms |
  | All rows              |        338 ms |    237 ms |            169 ms |        65.92 ms |          8.73 ms |

  - Paint is the median of three fresh processes per variant; gaps are the worst tick across the three. The additional case checked the **exact 1,000 surviving keys** dispersed through the listing. Span copy alone still had a **60.90 ms** worst all-marked gap: changing the worker does not fix a Qt-thread stall. The official workload removes the first 1,000 table entries. In a separate one-process-per-variant check removing **every 200th entry**, unmarked paint still improved from **270 to 206 ms**. All 64 removal masks on a six-row labelled table matched production for keys, labels, provider columns, metadata, scope and packed identities.
  - **Real operation throughput**: two series of six balanced folder/current/prototype orderings; 1,000 newly created local files per operation, actual Core commands and provider, immediate confirmation, no panes or human wait. Checked that every requested file was deleted or arrived at the destination. For permanent Delete, current median paired overhead over folder Delete was **+31.7% / +28.8%**, not the cost of a stat alone. Median time before confirmation was **20.7–21.1 ms**. The prototype prepared the canonical root URL prefix once and skipped descendant pruning **only for a batch known to contain exclusively files**. It still resolved the shown keys and freshly statted all 1,000 targets. Pre-confirmation fell to **5.3 ms** and paired overhead to **+4.2% / +3.2%**. This does not include the new execution-boundary fix in finding 1; remeasure after it. Keep the ordinary path for folders or unknown kinds and test drive roots, UNC roots and nested labels before shipping the URL shortcut.
  - For same-volume Move, the same shortcut cut median pre-confirmation from **22 ms to 6 ms**. Total Move times were too noisy for a 5% verdict: current median paired overhead was **+7.2% / −1.6%**, prototype **+61.6% / +2.4%**, with an individual prototype run over 1 s. Do not claim a Move throughput win. No Recycle Bin timing was attempted.
- **Required Changes and Order**: Fix the command/follower correctness findings and the earlier displayed-target drag issue first. Add the surviving-marks case and measure the *whole* command separately from report-to-paint and back-to-back notification latency. Take the span-copy and all-file preflight improvements before considering new Rust code. The all-marked range optimization is optional under the operator's gate. If sparse rebuilds still miss a product latency target, the narrow native candidate is a GIL-released retain/gather on the existing item table; keep journal decisions, command policy and Qt selection in their present layers.
- **Validation Results**: 48 focused unit tests and all 23 `SearchStripIT` cases passed. Commands from the repository root (`$p` denotes the accompanying `follow_review.py` session probe). No production files or fixture contents were changed by this review.

  ```powershell
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_journal','core.tests.commands.test___init__.ViewTargetsTest','core.tests.commands.test___init__.DeleteTaskTest','core.tests.test_fileoperations.WithoutDescendantsTest'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner','fman_integrationtest.test_qt.SearchStripIT'],env=build._test_environment()))"
  python src\performancetest\run.py suite --test view.fd.follow --repeat 3 --results target\performance\runs --note 'Astra FSPaneArch006 implementation review'
  python -B $p rules
  python -B $p check
  python -B $p window baseline 3
  python -B $p window spans 3
  python -B $p window spans-range 3
  python -B $p window baseline-scattered 1
  python -B $p window spans-scattered 1
  python -B $p delete
  python -B $p move
  git --no-pager diff --check -- Plan\FSPaneArch006.md
  ```

#### Rust Follow-Up: Removal Matching and Table Compaction

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Evidence**: In the real window, removing the first 1,000 entries from a flat 200,000-row result with no marks took **154.54 ms** from the last report to paint with Python span copying. A simpler flat-name matcher reduced that to **139.94 ms**. Keeping the original matcher but supplying a prebuilt, parity-checked result took **95.61 ms**; supplying it without scanning the rows took **29.20 ms**. These are medians of three fresh processes per case. The last two numbers are timing bounds, **not Rust measurements**. Copying alone leaves roughly 96 ms on this workload.
- **Recommendation**: After fixing the confirmed-file Delete and stale-publication issues, prototype one removal-only operation on the [native table](../src/main/rust/items/src/table.rs). Pass the immutable table and a batch of removed paths once. Match displayed paths and their descendants on component boundaries, not row keys. An exact removal drops all matching rows, including repeated line hits; a case-only ambiguity returns stale without changing the table. Return the original table on no match. Otherwise compact all columns together, preserving keys, identities, metadata and provider values. Filter and remap the [existing Name order](../src/main/rust/items/src/sort.rs) rather than rebuilding sort keys; preserve ties in both directions. Run off the Qt thread with the GIL released and allow cancellation. Keep journal ordering, move verification, fresh action checks and Qt selection in their present layers.
- **Decision gate**: Compare against the Python span-copy version, not just production. Aim for **under 100 ms** median report-to-paint unmarked and **at most 17 ms** worst UI pause with 1,000 surviving marks. Test contiguous and scattered removals, nested paths, repeated line hits and case-only ambiguity. If the narrow operation meets the targets, stop there; it does not justify porting the whole follower.
- **Validation**: `python -B $p 3` (`$p` is the session's `follow_budget.py` probe): 12 fresh processes; all cases painted 199,000 rows. No new Rust binary was built or timed.

## Final Implementation

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Final Summary**: every finding of both implementation reviews is fixed, with the operator's decisions (2026-12-08): a running result that cannot follow surely freezes and stops; the Rust removal operation is deferred and recorded as an opportunity in [TODO.md](../TODO.md) ("In future we'll move many operations to Rust and leave only the upper surface in Python"); the all-marked range reselection is skipped, as gated.
  - **Delete and Move at the boundary** (Astra 1): `_view_targets` returns each target's `views.Kind` (listed kind and link rule). `_Delete(kinds=)` reads each target again just before preparing it (`views.changed`), and a file whose preparation yields more than one task (it became a folder since) is skipped: nothing is deleted from what a confirmed file's path now holds. Changed targets are listed at the end ("Skipped, changed since you confirmed"); gone ones are gone as asked. `FileTreeOperation(kinds=)` reads each search-result target again instead of the provider's cached `is_dir`, skipping and reporting those that changed; Copy and Move pass the kinds.
  - **A running view that cannot follow** (Astra 2): `_follow_run` returns no listing once stale; `_publish` marks the view stale, keeps its last publication and stops the run; `_finish` never stores raw rows of a stale run. A new run clears the mark. The status reads "stopped · Changed since the search: Ctrl+R updates".
  - **Rules**: a move from outside the root onto a path in it is a change there (Neon 2), and a row at a move's destination that no row replaces is read again; a lines result goes stale (Neon 2). Changes are matched in order between the moves (`_Edits._changed`, Neon 3). A re-read that fails other than "not found" makes the view stale (`_reread`, `_UNREADABLE`, Astra 3). A run's ops are capped at the journal's window; move verification walks each chain once (`_Edits.final` with a step memo) and reads each final path once (Astra 4).
  - **Drag** (Neon 1): `drag_targets(urls, listing)` resolves in the shown listing; `FileListView.startDrag` forgets the drag when it ends (`views.forget_drag`); a drop's command runs synchronously inside the drag.
  - **Follower timing** (Neon 4): the first changes after a pause publish at once; only changes arriving during a publication wait for `PUBLISH_INTERVAL`. `watch` and `_finish` wake the follower only when a file record (not a view's own publication) arrived since the view's position (`_behind`).
  - **Rename and wording** (Neon 5, 6): one pending rename, holding its listing weakly; a single folder reads "src and its contents"; the Kelvin sign is named in words (the edit tool cannot write U+212A).
  - **Preflight** (Astra): the root URL is built once per view (`_target_url`, parity-tested on drive roots, UNC, nested, `.` and absolute labels; an absolute label, which [Find Files 003](../Plan/FindFiles003.md) plans for My Computer, takes the full path), and the descendant walk is skipped when every target is a file, in `_view_targets` and in `FileTreeOperation`. 1,000 targets: 23.6 → 4.6 ms, of which 3.3 ms is the fresh read.
  - **Rebuild** (Astra): `_rebuilt` copies the surviving rows in spans of at most `COPY_ROWS`, and a flat result gathers no labels.
  - **Workload**: `view.fd.follow` revision 2 adds 1,000 surviving marks spread through the result, now the report's headline, and no longer waits out the old throttle between cases.
  - **Tests**: follow rules (overwrite from outside and from an unlisted source, ordered changes, unreadable, one read per chain end), a running view that freezes and stops, separate changes followed at once with no idle follower, the drag record, target URL parity, the confirmed file that became a folder for permanent Delete (before and after the check), Recycle Bin and Move, `Kind` in the Core cases, and the drag's end in `SearchStripIT`.
  - **Not met**: permanent Delete from a result costs +10.7 % (about 7 ms per 1,000 files) over the same files from their folder, against the 5 % criterion: two fresh reads per file, one before the confirmation (operator decision) and one before acting (Astra 1), each at the operating system's floor. Dropping the second read for files would rely on the one-task rule alone, which still lets an empty folder that replaced a confirmed file be removed; kept for safety. Move is 12.5 % faster than from a folder.
  - **Pre-existing**: Neon's timing flake in `SearchStripIT.test_items_of_a_running_result_are_searched_once_it_has_finished` is unrelated to this task; it did not recur in these runs.
- **Validation Results**:
  - Unit, 503 tests OK (9 skipped), run three times for the views and Core subset (388 OK each):

    ```powershell
    python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_journal','fman_unittest.test_listing','fman_unittest.test_file_attributes_editor','fman_unittest.test_batch_file_renamer','core.tests.commands.test___init__','core.tests.test_fileoperations','core.tests.fs.test_local'],env=build._test_environment()))"
    ```

  - Qt, 84 tests OK:

    ```powershell
    python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner']+[q+name for name in ('SearchStripIT','WindowsCleanupIT','SnapshotFilterBarIT','EverythingFoldersIT','ProcessPaneIT')],env=build._test_environment()))"
    ```

  - Harness, 83 tests OK (the command in the Implementer section).
  - Performance, `python src/performancetest/run.py suite --test "view.fd.follow"`, three fresh processes (run `6dabc490`):

    | Marks                   | Longest UI pause | Records to paint |
    | ----------------------- | ---------------- | ---------------- |
    | None                    | 7.3–8.6 ms       | 173–181 ms       |
    | The 1,000 removed       | 6.9–8.6 ms       | 166–180 ms       |
    | 1,000 surviving, spread | 11.7–15.7 ms     | 181–199 ms       |
    | Every row (199,000)     | 60.6–66.9 ms     | 233–259 ms       |

  - Whole commands, a session probe of real Core commands and provider on 1,000 new files, a search result against the same files' folder, 12 alternating pairs: permanent Delete +10.7 %, Move −12.5 % (medians).
  - `python build.py doc`: OK. `git --no-pager diff --check`: clean.
