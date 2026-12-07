# File System and Pane Architecture 006: Actions in Generated Views

Status: Planned (2026-12-07): Task & Guidelines only. The Initial Design follows [FSPaneArch005](../Done/FSPaneArch005.md)'s Final Design, whose rows, targets and `view://` locations it uses. The second slice of P6 of [FSPaneArch007](FSPaneArch007.md), the grand plan.

[FSPaneArch005](../Done/FSPaneArch005.md) shows `fd` and `rg` results as views in the pane, opens their files and copies them. This task adds the commands that change files: Move (F6), Rename (Shift+F6) and Delete (F8, Delete, Shift+Delete) act on a view's files, and the view follows those changes without rerunning the search. Drag and drop out of a view works as from a folder. The application targets one computer and one user, so a command acts on the path and reports a file that is gone; the one new check is that two files with the same name never meet in one destination.

## Task & Guidelines

- **Goal**: Operator direction (2026-12-07): "Limit `Plan\FSPaneArch005.md` to presenting results. Create `Plan\FSPaneArch006.md` for the additional operations." A search result is acted on where it is shown, as a file in a folder is.
  - **Operator decisions (2026-12-07)**, recorded in the grand plan:
    - "We aim for single computer single user use case." Verifying that a file is the exact same one (by file ID) matters only when several programs change the files at once, which is not a goal. This settles [FSPaneArch007](FSPaneArch007.md#data-safety) F02 without a file-ID check.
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
    - Which other Core commands work in a view, and which refuse. Commands that assume one folder (Pack, Batch File Renamer, Checksum, Compare) refuse files from several folders unless they are adapted and tested ([FSPaneArch007](FSPaneArch007.md#data-safety) F01).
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
  - [FSPaneArch007](FSPaneArch007.md) F01 (commands that assume one folder), F03 (what a command acts on) and F22 (pane interactions).

## Design Review

Not started: the Initial Design follows [FSPaneArch005](../Done/FSPaneArch005.md)'s Final Design.
