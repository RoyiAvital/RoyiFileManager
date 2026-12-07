# Find Files

**Shift+F7** (**Find files (fd)**) opens the Search Strip's Names in the active pane (the
`search_names` package, [Find Files (fd)](../../../../../../docs/search.md#find-files-fd)):
`fd` results stream into the pane as a search result. It reuses this plug-in's
engine through host internals; **Flat view** lists every file below a folder.

The form below, an example of the UI Elements on the public API, runs from
**Find files with fd (UI Demo)** in Command Center and has no default key. The dock
follows its invoking pane; navigation, panel close and plug-in unload cancel
the current search and reject stale results. Search starts only on request.

## Filters

- **Name Pattern:** Glob (default, whole name), Literal (substring), or Regex
  (fd/Rust syntax). Empty matches all eligible entries. Case is Smart by default:
  uppercase pattern characters make it sensitive. Sensitive and Insensitive
  are explicit alternatives. Full path matches the absolute path.
- **Extensions:** semicolon-separated alternatives, e.g. `txt;tar.gz`; a leading
  dot is optional. **Exclude:** semicolon-separated globs; `\;` means a literal
  semicolon. Exclusions are independent of the main pattern mode.
- **Modification Date:** optional Start and End local calendar days, both inclusive.
  Typed dates commit on Enter, when leaving the field, or when clicking Search.
  Search availability follows the typed bounds without leaving the field.
  Leave either field blank to omit that bound. Unsupported, ambiguous or
  nonexistent boundary times are rejected.
- **File Size:** optional exact integer Min/Max bounds, inclusive; blank means no
  bound, while zero is an active value. Bytes/Kilo Bytes/Mega Bytes/Giga Bytes
  mean 1/1,000/1,000,000/1,000,000,000 bytes. Changing units reinterprets the number.
- **Type:** files by default; folders, links, executables, empty files/folders
  and special types are available. Some types have no native Windows matches.
- **Recursive:** on searches all subfolders; off searches direct children.
  There is no separate Max depth control.
- **Hidden:** independent of ignore rules. **Honor .gitignore:** the Git-branch
  icon, on by default, also outside Git worktrees. Off bypasses VCS rules;
  `.ignore`, `.fdignore` and fd's global ignore rules are always honored.
  **Follow links:** off by default; on can search
  targets outside the root. Returned aliases are preserved.

## Results and Limits

**Max Results**, on the second row, defaults to blank (`None`): count all
matches. Enter a positive number to limit the search. Search limits and table
capacity are separate: the table retains at most 10,000 rows
and 16 MiB text/payload; excess paths are counted without querying their metadata.
For an uncapped 20,000-match run the summary above the results and the Panel
status read:

`Showing 10,000 / 20,000 entries (Maximum table size reached)`

Counts use **entries** for every Type, including files, folders and links.
The summary keeps the run's totals; the table footer counts visible rows as
you filter. Reaching an enabled
search limit, stopping, or encountering traversal errors marks the total incomplete.
Any fd traversal warning, even one inaccessible folder with a successful exit,
marks the result **Incomplete** because matches may be missing. The status shows
the error count and the first message. Successfully
collected entries remain available; no approximate full-tree total is invented.
Uncapped searches continue traversing after the table fills. Stop stays enabled
and red, matching Search Files; it cancels an active search and does nothing while
idle. Cancellation reports **Stopped** even if terminating fd cuts off a record.

Results show Path, Size and Modified (ISO 8601, local time). Directory sizes and
unavailable metadata stay blank; they never remove matches. Size and Modified sort
by value and filter from their header funnel or Alt+Down. Ctrl+Enter/double-click a Path
or use **Go To** to highlight a file or enter a folder. **Copy Path** copies its
absolute path. Results are modal: a successful Go To closes them and focuses the
pane; Enter or Escape closes them and returns to the Panel.
Empty searches report their count in the Panel status.

Only mode, case, type, toggles and size units persist in `FindFiles.yaml`.
Patterns, bounds and Max Results are session-only. Section dividers separate
contexts; controls share a 28-pixel height and align along each line's bottom.
At the default 1280-pixel window width this three-band dock matches Search
Files' height; it wraps at the enforced 960 x 600 logical-pixel minimum.
The root indicator stays on the left; traversal and Search/Stop controls align
right. Tab and Shift+Tab visit controls in row order, skipping disabled fields.

Source runs use the active environment's `bin/fd.exe`; packaged runs use the
bundled executable, never PATH lookup. See [fd notices](licenses/README.md).