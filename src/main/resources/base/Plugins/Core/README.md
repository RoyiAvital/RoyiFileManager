# Core
The Core plugin implements most RoyiFileManager features, including copying
files and navigating to folders. Its providers and columns use the snapshot
contract; command and file-operation signatures remain unchanged.

## Pane Filter

Start typing in a pane to filter file and folder names in place. Matching is
case-insensitive and searches anywhere in the name unless anchored.

| Input                    | Matches                                                    |
| ------------------------ | ---------------------------------------------------------- |
| `rep`                    | Names containing `rep`, including `Annual Report.pdf`      |
| `rep*2024`               | `rep` followed anywhere by `2024`                          |
| `r?p`                    | `r`, one character, then `p`                               |
| `[abc]`, `[a-z]`, `[!x]` | One character in the set/range, or anything except `x`     |
| `^rep`, `.py$`           | Names starting with `rep`, or ending in `.py` (not `.pyc`) |
| `!tmp`                   | Names that do not contain `tmp`                            |
| `\$`, `\[`, `\!`         | Literal `$`, `[` or `!`                                    |

`*` still means any sequence: `*.py` can match `.pyc`; add `$` for an exact
ending. Only leading `!`/`^` and trailing `$` are operators; `!`, `^`, `$`
and `^$` alone are literal. `\` escapes the next character, and a trailing
lone `\` is ignored. `[$]` also matches a literal dollar sign. An unfinished
`[` is literal; invalid ranges fall back to the whole query as literal text.
Queries are limited to 255 characters, including escapes.

The active pane reports `Filter "<text>": <matched> of <total> items` in the
existing status bar. Counts refresh after edits, reloads and file changes.
Other command messages can replace the count until the next update.
`Backspace` edits; deleting the final character, pressing `Escape`, or
navigating clears the filter and resets its status message to `Ready.`.
`Space` still toggles selection, even while filtering. Multiple-term AND
matching is not implemented; spaces supplied as filter text remain literal.
Printable keypad keys edit an open Filter Bar before shortcuts are considered.
Empty-text NumLock-off navigation keys and Insert retain their normal actions.
Keypad `*` starts Invert selection only when the bar is closed, not a new filter.

## Pattern Selection

With the Filter Bar closed, keypad `+` / `-` open **Select by pattern** / **Deselect by pattern** (aliases
**Select group** / **Deselect group**) in the inline Filter Bar. The current
filter stays applied; typing previews marks without changing committed selection.
The initial pattern uses the highlighted file's escaped final extension, anchored
with `$`, or `*`. Empty input previews the original marks.
With an existing filter open, invoke either command from Command Center; keypad
`+` / `-` edit that filter instead.

Enter commits the latest completed query; Esc cancels. Space, keypad punctuation
and editing shortcuts edit the pattern. Other commands dismiss it and use the
committed marks. Navigation, refresh, sort/filter/selection changes and closure
cancel the preview. Matching uses visible display names and the Filter Bar syntax.

With the Filter Bar closed, keypad `*` inverts visible marks. **Select same extension** immediately selects
visible files with the cursor file's final extension, case-insensitively. Both
preserve normal filtering; neither scans the filesystem. No default shortcut is
assigned to same-extension selection.

## Hidden Files

Windows local panes reuse ordinary entries' own hidden attributes from directory
enumeration. After another application changes these attributes, press `Ctrl+R`
to refresh; toggling hidden-file visibility alone need not rescan the directory.
Links and other reparse entries carry their own hidden attributes. Local
NTFS/ReFS scans use bulk native records; other local paths use provider-owned
enumeration. Display snapshots never replace authoritative file-operation
metadata or identity checks.

## Clipboard Text

**Copy item(s) name** copies all chosen basenames, one per line. With no marks it
uses the cursor item; with no chosen item it leaves the clipboard unchanged.
**Copy item(s) path** copies all chosen paths, one per line, or the current
directory when no item is chosen. Both appear in Command Center and, as
**Copy name** and **Copy path**, in the file context menu. The menu, Command Center
and shortcuts use the same implementations for single or multiple items.
Right-clicking an unmarked row targets that row; right-clicking a marked row
preserves the marked group.

`Shift+F11` copies names, including file extensions. Copy item(s) path copies
the full Windows path, including UNC paths; nonlocal providers retain their URL.
Both copy plain text without quotes or file-transfer clipboard data.

The menu and Command Center show the current bindings for these same commands:
`F11` for paths and `Shift+F11` for names by default.

`F11` still copies all chosen paths, one per line, or the current directory when
no item is chosen. `Ctrl+C` still copies items for file transfer.

The old `copy_paths_to_clipboard` command was removed. Update custom bindings,
plug-in calls and command listeners to `copy_file_path`; there is no compatibility alias.

## Navigation Commands

`Ctrl+U` / **Swap pane locations** exchanges the two locations, not pane objects,
selections or histories. Focus stays on the same side. Equal locations are a no-op;
uninitialized locations are refused.

**Go to clipboard path** (alias **Open clipboard location**) accepts one absolute
drive/UNC path, one quoted Explorer path, or an unescaped application URL. Relative,
multi-line and standard percent-encoded file URIs are refused. Literal percent
sequences in application URLs are preserved. Paste is unchanged.
Native paths and `file://` path portions normalize separators and dot components
before navigation. Backslash file URLs become canonical forward-slash application
URLs. Other provider URLs are passed through unchanged; normalization does no I/O.

**Go to link target** (alias **Reveal link target**) checks only the highlighted
filesystem entry, on invocation. It resolves symlinks/junctions and chains. Ordinary
items show a status message. A vanished highlighted item reports that it no longer
exists; a missing target reports Broken link. Cycles, access failures and other
filesystem errors show their reason without navigating.
Retained `\\?\`
namespaces are refused. `.lnk` shortcuts and hard-link aliases are outside its scope.
Both navigation commands reuse Open Directory: folders open; files are highlighted
in their parent folder. No default shortcut or new context-menu entry is added.

**Show pane history** (alias **Recent locations**, `Ctrl+Alt+P`) lists the active
pane's visited locations in reverse chronological order inside QuickSearch, with
the previous location preselected. Each pane maintains up to 100 deduplicated entries
in memory during navigation (zero disk I/O) and persists them in `Session.json` on exit.

### Entry Badges and Link Targets

The Name column paints a clean trailing indicator at the right edge of rows for
symbolic links, directory junctions, broken links, cloud-only placeholders
(OneDrive/offline recall attributes) and local sparse files, leaving file icons
clean without adding a column, mutating display names or hydrating cloud files.
Set `distinct_entry_badges: false` in `AppSettings.yaml` to draw the same curved
link arrow for symbolic links and junctions. Resting the cursor on a symbolic link
or junction shows its kind and target path in the status bar.

**Bookmarks**, **Extract archive** and **Preview** are additional Command Center
aliases for Favorites, Unpack archive and Toggle QuickView.

Extended status (`Ctrl+S`) shows local NTFS/ReFS free space via the existing status
worker. Unknown/network scopes are skipped; disabling extended status performs no
free-space queries. Mounted folders report the volume containing that folder.

## QuickView

On Windows, `Ctrl+Q` / **Toggle QuickView** previews the file under the source
cursor over the other pane, including its address bar. Marked files do not choose
the preview. Images, PDFs, CSV/TSV tables, videos, plain text, Markdown and source
code are supported; loading errors appear inline. QuickView starts off at every launch and does no preview
work while off.

| Control                                | Action                                                    |
| -------------------------------------- | --------------------------------------------------------- |
| Source `Tab`                           | Focus QuickView instead of the covered file list          |
| QuickView `Tab`, `Shift+Tab`, `Escape` | Return to source without closing                          |
| `Ctrl+Q` or close icon                 | Close QuickView                                           |
| Fit / `F`                              | Fit without enlarging small images                        |
| 100% / `1`                             | One image pixel per physical screen pixel                 |
| `+`, `-`, zoom buttons, `Ctrl+wheel`   | Zoom between 5% and 800%; Fit can be smaller              |
| Arrows / `Shift+arrows`                | Pan 32 / 128 logical pixels                               |
| Drag, wheel / `Shift+wheel`            | Pan with mouse, vertically / horizontally                 |
| Copy Image button                      | Copy the loaded image to the clipboard at full resolution |
| Play/Pause button / `Space`            | Pause or resume an animation (shown only for animations)  |
| Video Play/Pause / `Space`             | Play or pause a video; it opens paused and muted          |
| Video Mute / `M`                       | Mute or unmute the video                                  |
| Video ↻ / `R`, ↺ / `L`                 | Rotate the view 90° clockwise / counterclockwise          |

Videos are decoded by Windows Media Foundation, so the codecs are those Windows has;
nothing is bundled. Before the application renames, moves, overwrites or deletes the
shown video or a folder above it, QuickView closes the file.

Copy Image copies decoded pixels, not the file or zoomed viewport. For an
animation it copies the frame on screen. It replaces
the clipboard without changing `Ctrl+C`; copying large images can increase memory
use. The button is disabled until an image is ready.

Image keys apply only while QuickView has focus. Other keys first focus the
source and use its existing shortcut dispatch, including Command Center.
An unbound key is consumed, not typed into the source filter. Custom source Tab
bindings retain their normal precedence. File operations still use the actual
covered directory as their opposite-pane destination; QuickView does not block
operations or restore old directory state when closed.

Command Center also offers **QuickView fit**, **QuickView 100%**, **QuickView zoom in**,
**QuickView zoom out** and **QuickView pan** (category **View**) when an image is ready. Their command IDs are `quick_view_fit`,
`quick_view_actual_size`, `quick_view_zoom_in`, `quick_view_zoom_out` and
`quick_view_pan`; Pan accepts `direction` (`left`, `right`, `up`, `down`, default
`down`) and `large` (default `false`). These commands have no additional default
bindings. Only explicit Fit/100% preferences are saved to `QuickView.yaml` under
UserSettings, using `image_mode` values `fit` and `actual_size`.

Images support local and accessible UNC regular files, including resolved local
symlinks. Image limits are 64 MiB encoded, 128 million pixels and 65,536 pixels per edge.
The normalized image can use about 488 MiB; temporary decoding/conversion buffers
can exceed that substantially. Animated GIF and WebP play through Qt's `QMovie`;
APNG, which Qt 5 cannot animate, is played by a small reader that hands each
frame to Qt's PNG decoder. Animations start when shown, follow the file's loop
count, pause while QuickView is hidden and keep one decoded frame at a time.
Frames over 16 MP show the first frame only. No archive
extraction, SVG rasterization, video, prefetch or image
cache is included. Cancellation discards stale results; it cannot interrupt a
blocked native read, but disabling QuickView and exiting do not wait for it.

### PDF

Local and accessible UNC `.pdf` files open read-only at page 1 in Fit Page mode.
PDFium, accessed through `pypdfium2`, renders in a separate helper process. The
portable application bundles this backend; no external PDF reader is needed.

| Focused PDF preview                  | Action                                                        |
| ------------------------------------ | ------------------------------------------------------------- |
| Wheel / scrollbar                    | Scroll continuously across pages                              |
| Previous / Next buttons              | Align the preceding/following page to the top                 |
| Page number + Enter                  | Go to a valid page; invalid input restores the current number |
| Fit Page / `F`                       | Fit each page within the viewport                             |
| Fit Width / `W`                      | Fit each page to the viewport width                           |
| `+`, `-`, zoom buttons, `Ctrl+wheel` | Manual zoom from 25% to 400%                                  |
| Arrows, Page Up/Down, Home/End       | Scroll or move to document ends                               |
| Tab / Shift+Tab / Escape             | Return to the source pane                                     |

The page indicator follows the page with the largest visible area. Fit modes
handle mixed page sizes independently. Resize and zoom preserve the reading
position. In the page-number field, Escape restores the number and focuses the
PDF canvas. Other application shortcuts go to the source pane once. PDF zoom
is not persisted and does not change image preferences.

Limits are 64 MiB per file and 2,000 pages, with each raster limited to 8 million
pixels and 8,192 pixels per edge. The page cache holds at most six pages / 64 MiB;
native renderer memory and temporary copies are additional. Larger logical zoom
uses a scaled bounded raster. The file handle is released after loading a snapshot.

Missing backend, malformed/password-required PDFs, crashes and timeouts appear
inline. Startup, open and page-render deadlines are 5, 15 and 5 seconds. Change
selection or toggle QuickView off/on to retry; there is no automatic reader
fallback. Text selection/search, password entry, forms, annotations, link actions
and printing are not included. The helper contains native crashes/hangs but is
not a security sandbox.

### CSV and TSV Tables

Local and accessible UNC `.csv` / `.tsv` files open in a read-only **Table View**.
A DuckDB helper process (one per window) checks the whole file strictly and keeps a
disposable cache under `UserSettings\Cache\QuickViewCsv`. The first 200 records
appear while it validates; filtering, sorting and Find then cover the whole file.
Values stay strings: leading zeros and empty fields are preserved.

| Focused table                         | Action                                                       |
| ------------------------------------- | ------------------------------------------------------------ |
| Header click                          | Sort ascending, descending, then restore file order          |
| Header funnel / Alt+Down              | Fuzzy or Contains column filter, combined with AND           |
| Ctrl+F                                | Focus **Filter all columns** (Contains, 200 ms delay)        |
| F3 / Shift+F3                         | Open Find, then next/previous match                          |
| Ctrl+C / Ctrl+Shift+C                 | Copy the selection as TSV, without/with headers (8 MiB cap)  |
| Right-click cell / header             | Copy rows, select column, freeze column, hide/show columns   |
| Tab / Shift+Tab / Escape              | Return to the source pane                                    |

Faults are never repaired: ragged records, bad quotes, NUL bytes, invalid
encoding, more than 256 columns or fields over 1,048,576 characters reject the
table. Files up to 2 MiB then switch to **Text View** with the reason; larger
files stay in Table View with the reason, parsing options and **Retry**. Only
files up to 2 MiB offer the Text View / Table View toggle. Table encodings are
UTF-8, UTF-16 LE with a byte order mark, and Latin-1; Latin-1 bytes 0x80-0x9F
(Windows-1252 quotes and currency signs) are refused.

**Set QuickView table limit** (`set_quick_view_table_limit`) chooses the largest
table file: 512, 1,024 or 2,048 MB (default), with 192, 384 or 768 MiB of engine
memory. It is stored as `quickview_table_max_file_mb` in `AppSettings.yaml`.
The cache quota is twice the file size, at least 16 MiB and at most 8 GiB.

### Text, Markdown and Code

Text previews are read-only. Markdown opens rendered, with **Rendered / Source**
controls; source code uses dark syntax highlighting for common languages selected
by filename. Unknown readable files use plain text; HTML/XML/SVG are shown as
source, never as web pages. Images and external resources in Markdown are blocked.
For ambiguous extensions, `.m` uses MATLAB (not Objective-C) and `.ts` uses
TypeScript; binary MPEG-TS files are rejected by the content probe.

| Focused text preview           | Action                                           |
| ------------------------------ | ------------------------------------------------ |
| Arrows, Page Up/Down, Home/End | Move or scroll within the preview                |
| Ctrl+Home/End                  | Start/end of loaded text                         |
| Ctrl+A / Ctrl+C                | Select/copy displayed text                       |
| Ctrl+F                         | Open local Find                                  |
| F3 / Shift+F3                  | Next/previous literal match                      |
| Enter / Shift+Enter in Find    | Next literal match, including keypad Enter       |
| Escape                         | Close Find first, then return to the source pane |
| Tab / Shift+Tab                | Return to the source pane                        |

These local keys take precedence over user bindings only while the preview or
its Find field is focused. Other commands, including Ctrl+Q and Alt+Enter
(Properties), go to the source pane once, including from Find.
External View/Find/Select All bindings remain unchanged in the file list.
Copy uses displayed text and normalized line endings, not original file bytes.
Plain text, code and Markdown Source use four-space tab stops.

Read limits are 2 MiB, with Markdown/highlighting limited to complete files up to
512 KiB. Larger/truncated files remain plain text with an indicator, and Markdown's
**Rendered** button is disabled for those inputs. Unknown
files first receive an 8 KiB probe; common binaries are excluded. BOM-based
UTF-8/16/32 and UTF-8 text are supported, with a labeled Windows ANSI fallback.
Sparse damage in otherwise valid Unicode text keeps UTF-8 with replacement
characters instead of reinterpreting the whole file as ANSI.
Encoding and formatting failures stay readable with warnings. Mode switches
reuse loaded text; no preview preference, whole-file cache or helper process is added.

## Directory Sizes

- `Ctrl+Shift+D`: toggle automatic recursive totals for all directories listed
	in both panes (folders and search results), inside the existing `Size` column. Alternatively, press
	`Ctrl+Shift+P` and run `Toggle directory
	sizes`. Starts Off and persists across restarts; successful toggles show an
	On/Off notification for five seconds. No column is added or removed.
- `Ctrl+F4` / `Sort by directory size`: sort by `Size` while directory totals
	are enabled; repeat to reverse direction. `Ctrl+F2` remains normal Size sorting.
- `Recalculate directory sizes`: clear current results and walk both panes' folders again.
- `Ctrl+Shift+Enter` / `Show directory size`: calculate only the selected
	directories, or the directory under the cursor when nothing is selected.
	Shows `Calculating <path> size...` in the status bar, then a five-second result.
	Multiple selections show the directory count, then a combined total.
	No progress dialog opens. A new request replaces and cancels the previous
	one; closing the application also cancels it. Does not enable automatic
	totals or update column values, and works while automatic totals are Off.

File sizes are unchanged in both states. Enabled directory cells show `...`
while pending, a subtotal followed by `...` while running, and a plain size when
complete. `+` marks the configured file cap: `11.4 GiB+` means at least 11.4 GiB,
not a complete total. `?` marks an error or an unavailable total.
Linked directories are skipped. Off restores blank directory cells and Core's
normal directory-name ordering; it keeps the current sort column/direction,
location, filter, cursor, selection and widths.

Calculations are metadata-only and run off the UI/model threads. Results arrive
incrementally. A total stays while a pane shows its folder, so navigating walks
only the folders without one: the entered folder's subfolders go first, and the
other pane keeps its totals. A folder inside another listed folder is totaled by
the outer folder's walk. Enabling and Recalculate show `...` at once and walk every
folder again; external changes are not watched. Navigation and Off never wait for
a recursive walk, although an in-flight OS call must return before its canceled
worker can exit.

Local `file://` folders and the folder rows of a finished search result are
totaled. Root and descendant symlinks and
junctions are not followed. Totals are logical bytes, not allocated disk space
or a snapshot of concurrently changing files. Explicit totals retain cap/error
warnings; cancellation does not report an unfinished total as complete.

Core owns this feature, including its background service and commands. No
separate DirectorySize plug-in, column override or plug-in-to-Core hook is used.
Restart the updated application to discard a previously loaded standalone column.
Defaults are in [DirectorySize.yaml](DirectorySize.yaml); overrides go in
`UserSettings/Plugins/User/Settings/DirectorySize.yaml`.

```yaml
enabled: false
max_files: 10000000  # 0 means unlimited
```

The default limit is 10,000,000 regular files per directory root, for both
automatic and one-time calculations. Directories do not consume the file limit.
Set `max_files` to `0` for unlimited progressive calculation, or a positive integer
for a custom cap. Invalid values use the default; restart after external settings
edits. Legacy `max_entries` is ignored so the former 200,000-entry default cannot
cap new scans. Legacy `show_file_sizes` is also ignored: ordinary file sizes are
always shown. Units follow
`size_divisor` in `Status Bar.yaml`. Existing custom command IDs remain valid:
`toggle_directory_size_column`, `sort_by_directory_size`,
`recalculate_directory_sizes` and `show_directory_size`.

## Local Transfers

F5 Copy and F6 Move show cancellable preparation for large selections. Overwrite
decisions are collected before transfers begin; cancelling preparation does not
create the destination or transfer files. Overwrite checks inspect only entries
already in the destination: if one Copy, Move, Paste or Drop batch contains
same-named files from different folders (for example from Explorer search
results) targeting one folder, later files overwrite earlier ones without a
prompt and only the last file survives (for Move, earlier sources are removed).
Once copying/moving starts, completed items remain completed after cancellation
or an error.
The whole selected/discovered batch is prepared before the first transfer, using
ordinary provider metadata and directory traversal.

Copy and Move can create missing destination folders, including nested folders.
Creation waits until preparation succeeds, so cancelling preparation creates nothing.
If destination creation fails, the batch stops with one error. Continue remains
available for independent file failures, not this prerequisite failure.
After **Yes to all**, later errors are skipped without prompts. One summary lists
the first ten when the operation ends, is refused or is canceled, including during
preparation. If preparation leaves nothing to transfer, for example because every
source is missing, no destination folder is created. A folder created before
later transfers fail is kept.
Cancellation retains completed items; it does not produce a completion summary
or roll back changes already made.

Regular-file copies write to a sibling temporary file before publishing output.
Allow free space for the complete new file in addition to an existing destination.
Cancellation or a data-copy error before publication leaves the source and
previous destination intact. Read-only sources can overwrite writable files;
their read-only mode is restored after publication. If restoring that mode fails,
the error states that content was published; the source is retained.
Windows overwrite publication preserves the destination DACL and named streams;
staging uses the destination DACL before writing data. Source named streams are
not copied. Final inherited ACL flags may be normalized by Windows.

An owned `.fb-*` directory protects the original during Windows
replacement. A partial failure restores the original name when possible; otherwise
the error reports the retained recovery file. Do not remove that file until the
destination has been checked. Crash/power-loss recovery is not automatic.

Copies onto the same file or a hardlink alias are refused. Existing linked,
non-regular or known-multiply-linked destinations are not overwritten. When file
identity is unavailable, resolved paths provide the alias check; this cannot
detect every alias on a filesystem that withholds identity. A zero link count is
treated as unknown, not as proof of a hardlink. Access-time-only changes do not
prevent publication; identity, size and nanosecond modification-time changes do.
Symlink overwrite attempts report an explicit refusal. Both Copy and Move refuse
merges through source or destination directory links, including nested links.
Copy/delete move fallbacks for links are refused; same-volume Move can still
relocate a link object. Rename refuses symbolic links, junctions and files with
multiple hard links; select actual files instead. Sparse files and cloud
placeholders remain supported. Deleting a junction removes the junction, not
its target. Metadata-preserving overwrite is supported on Windows only.

Temporary `.fc-*` and `.fb-*` entries may appear during a refresh.
They are not hidden with extra per-file attribute operations; do not edit them.
Windows staging uses extended-path syntax, including UNC shares, so staging does
not depend on the system long-path opt-in. This does not extend every operation's
path support or change the Windows Registry.

Avoid changing transfer sources or destinations concurrently. These checks do not
provide a filesystem transaction or protection against hostile path replacement.

### Live Refresh During File Operations

**Toggle live refresh during file operations** switches the application setting
`live_refresh_during_file_operations` in `AppSettings.yaml` (default `true`). When it is off, panes skip
the rescans a Copy, Move, Delete, Rename, Pack or Unpack task requests and refresh
once when the task ends, including on error or cancel. Ctrl+R, navigation and
other commands still refresh immediately. Missing or invalid values keep live
refresh on. The setting is read when each task starts.

## Duplicate a File

Run **Duplicate item** (alias **Copy file here**) from the Command Center,
or **Duplicate...** from the file context menu. It uses the existing Copy command
with the active pane's folder as the default destination. Select files/folders, or leave selection empty
to use the item under the cursor. Edit the filename or destination in the normal
Copy prompt. Selection, provider support, overwrite handling and cancellation
are unchanged. The command ID is `duplicate_file`; no default shortcut is assigned.

One chosen item suggests its first available ` Copy N` name. Files keep recognized
compound extensions: `backup.tar.gz` becomes `backup Copy 1.tar.gz`. Folders append
the suffix to the whole name. Existing ` Copy N` names continue from N + 1, and
numbering gaps are reused. Hidden entries, folders and dangling local links occupy
names. Nothing is reserved or created before confirmation; a later collision uses
ordinary Copy conflict handling. Multiple selections keep the folder prompt.

## Pack Archives

Select entries and run **Pack** to choose an archive destination. Multiple entries
use the current folder name; a drive root such as `C:\` suggests `C.zip`, and a
nameless root suggests `archive.zip`. A single entry uses its name without the
extension. The suggested destination is in the opposite pane.

**Pack here** (alias **Compress here**) instead suggests the current folder.
Use it from the Command Center or file context menu. It uses the same Pack prompt
and operation for selected files/folders, or the item under the cursor when
nothing is selected. Only the default destination changes; the name, destination
and format remain editable. The command ID is `pack_here`; no default shortcut
is assigned.

The name's `archive_handlers` entry picks the format: `zip://`, `7z://` or `tar://`.
Pack creates a new archive in one 7-Zip run, with progress and Cancel. 7-Zip writes
a temporary file beside the destination, which is renamed to the archive name only
after success; a failure or Cancel removes it. The temporary folder is excluded
from the archive, also when the destination lies inside a chosen folder. Pack
refuses an existing archive name, a missing destination folder, items that are
not local, compressed tar names, and two chosen items with the same name (7-Zip's
"Duplicate filename"; the message names the item). Nothing is written in these cases.

## Archive Transfers

Archives are read-only. Core's archive file systems (`zip://`, `7z://`, `tar://`
and `ctar://` for compressed tars) set `read_only_message`, so the host refuses
every change before any provider runs: copy or move into an archive, move out of
or within it, Rename, Delete (Recycle Bin or permanent), New file and New folder.
The message is "Archives are read-only. Unpack the archive, change the files and
pack them again." New folder and New file are hidden inside archives.

**Member list.** One 7-Zip listing (`7za l -slt`) per archive version is kept in
memory and answers browsing, `is_dir`, `exists`, `resolve`, sizes and dates. Lists
are keyed by the archive's path, volume, file ID, size and modification time; a
changed archive is listed again. Lists holding more than 1,000,000 members
together are dropped, least recently used first; the newest list always stays.
A pane scan and tasks can cancel a listing; other reads cannot, but run off the
Qt thread. A leading `./` in names is removed and the `.` entry is skipped;
extraction uses the stored names. An archive with absolute or `..` paths is
refused with one message. A listing that fails refuses the archive with 7-Zip's
reason, for example "Cannot read logs.zip: Unexpected end of archive". Enter
shows it in one alert (`OpenDirectory`'s `onerror`) and the pane stays; the same
applies to a local folder that cannot be listed.

**Copy out.** Enter an archive, select items, then use Copy (F5), Paste or drop.
Gathering is answered from the member list and starts no 7-Zip process. All
chosen items of one archive share one `Extract` task and one 7-Zip run:

1. The chosen member names go into a quoted UTF-8 list file (`-i@`), matched
   case-sensitively (`-ssc`). A folder whose entries were all chosen stands for
   them; for the root, no list is passed. 7-Zip takes `./docs` and `docs` for
   different names, so in an archive that stores both forms only files are passed
   and a chosen folder is refused.
2. 7-Zip extracts with `-snl-` into a temporary folder beside the first destination.
3. After exit code 0, each item is moved into place with one rename. A rename never
   replaces, except for an ordinary file the user agreed to overwrite; a folder,
   a link, a junction or a file with several hard links is never replaced. Each
   destination folder is announced once.

A failed or canceled run publishes nothing and removes the stage. An item whose
rename fails is skipped and the others are still moved; then one error gives the
count and the first three names, for example "1 of 5 items was not copied:
f3.txt: Access is denied". Cancel during the renames stops between items. The
items already moved stay, each complete, and their folders are refreshed.
Progress follows 7-Zip's percentage, then the renames.

7-Zip compares each chosen name with the entries of its own folder. Large partial
choices from one very large folder therefore cost more: 1,000 of the 202,600 files
in the root of one archive took 1.8 s, 20,000 took 43 s.

**Compressed tars.** `.tar.gz`, `.tgz`, `.tar.bz2`, `.tbz2`, `.tbz`, `.tar.xz`,
`.txz`, `.tar.zst` and `.tzst` map to `ctar://`. 7-Zip reads the inner tar
through a pipe of two processes (`7za x -so` into `7za l -si -ttar` or
`7za x -si -ttar`); no temporary tar is written. A tar has no index, so each
listing and each extraction decompresses the archive once. A file is accepted
only if 7-Zip reports gzip, bzip2, xz or zstd, both processes exit with 0, and an
empty listing has a `.` entry or starts with a 512-byte zero block. Otherwise:
"Not a compressed tar archive". The type check reads only the archive's
properties, not its entry list. Outside a task, the status bar shows "Reading
*name*: N%" at most four times a second and clears it afterwards.

**Symbolic links** are never created: every extraction uses `-snl-`. The task
reports once how many links it skipped. Hard links extract as ordinary files.
A later entry of the same path replaces a link, as 7-Zip's extraction does.

7-Zip changes names that Windows does not allow when it extracts a folder
(`aux.c` becomes `_aux.c`; of `Makefile` and `makefile` one remains). Copy keeps
this, and a chosen item with such a name is skipped as "*name*: not extracted".
Chosen items whose names differ only by case are all skipped, since they would
become one file. Unpack refuses such an archive.

Items copied or dragged from Explorer's archive view (for example inside
`C:\Data\Reports.zip`) arrive without file paths, only as shell items. The host
asks the shell where each archive ends, maps the members to the archive file
system (`zip://C:/Data/Reports.zip/...`) with `archive_handlers`, and Paste or
drop runs the normal Copy. They are always copied, so the archive is never
changed. If any item cannot be mapped, nothing is copied and an alert explains why.

## Unpack Archive

Choose one local archive (or leave it under the cursor), then run a command from
the file context menu or the Command Center:

| Command (ID)                           | Aliases                             | Destination                                                         |
| -------------------------------------- | ----------------------------------- | ------------------------------------------------------------------- |
| **Unpack here** (`unpack_archive`)     | Unpack archive, Extract archive     | A new folder beside the archive: `Reports.zip` creates `Reports\`   |
| **Unpack to...** (`unpack_archive_to`) | Unpack archive to..., Extract to... | The archive's content in a typed folder; default: other pane folder |

Both only create. Unpack here stops if its folder exists, even an empty one.
Unpack to... stops if any top-level item of the archive exists in the chosen
folder; a missing folder is created, and removed again if Unpack fails. A path
through an existing file is refused before the archive is read. The typed path
must be local; a relative path starts at the current folder. Neither has a
default shortcut. The context menu entries are always shown; on a file that is
not an archive the command explains why.

The member list is built if needed, then Unpack's name rules run on it: names that
Windows or 7-Zip would change and names that collide (case-insensitively) refuse
the archive before 7-Zip starts. One 7-Zip run extracts everything with `-snl-`
into a temporary folder: beside the new folder, or inside the chosen folder. After
success the stage is renamed to the new folder, or each top-level entry is renamed
into the chosen folder. Cancel before publication removes unfinished output; Cancel
while top-level entries are moved keeps those already moved. The source archive
stays unchanged, and a size/mtime comparison detects some concurrent changes.
No password prompt is provided; encrypted entries fail with "The archive needs a
password".

## Text Editor and Viewer

- `F3` / **View**: open the file under the cursor in the configured viewer.
- `F4` / **Edit**: open it in the independently configured editor.
- `Shift+F4` / **Edit new file**: create a file, if missing, then open it in the editor.
- `Ctrl+N` / **New file**: create an empty file without opening the editor.
  Existing files are left unchanged.
- **Edit settings**: open `UserSettings\AppSettings.yaml`
  in the editor. If missing, it is created with every option listed as a comment.
  Without an editor it shows the same alert as `F4`. Restart the application after saving.
- **Update settings file template**: add missing defaults to
	`UserSettings\AppSettings.yaml` as comments, without replacing existing values
	or comments. Existing examples are kept, including nested options. No editor
	is required; an up-to-date template is left unchanged.

Press `Ctrl+Shift+P` and run **Set text editor** or **Set text viewer**.
Choose [CudaText](https://github.com/Alexey-T/CudaText), [Ecode](https://github.com/SpartanJ/ecode), [Editpad](https://github.com/imluyg/editpad), [EmEditor](https://www.emeditor.com), [FastPad](https://github.com/coccor/Fastpad), [Fulgur](https://github.com/fulgur-app/Fulgur), [Nano Anvil](https://github.com/danpozmanter/lite-anvil), [Notepad 4](https://github.com/zufuliu/notepad4), [Notepad++](https://github.com/notepad-plus-plus/notepad-plus-plus), [Royi Text Editor](https://github.com/RoyiAvital/RoyiTextEditor), [Slate](https://github.com/jamesccupps/Slate), [Token](https://github.com/HelgeSverre/token) or **Manual configuration**.
Browse to the program's `.exe`, or type/paste its path in the file picker.
Presets need only the executable; Manual also asks for arguments, which may be
empty. Cancel leaves settings unchanged. If a role is unset, F3/F4 only display
`No text viewer was set. Use "Set text viewer" in Command Center to define a text viewer.`
(or the equivalent editor message); they never open setup automatically.
Only existing local files can be viewed or edited.

The last item in each setup list is **Clear editor** or **Clear viewer**, after
Manual configuration. It immediately clears only that role and shows a brief
confirmation, without asking for an executable or arguments. The other role is
unchanged. No extra Command Center commands are added.

Manual arguments use Windows quoting, for example
`--session "C:\My Files\session.ini"`. Do not include the executable or a file
placeholder: the selected file's full path is appended automatically as one
argument. `""` passes an empty argument. Braces, `%VARIABLE%` and shell operators
are literal; launches do not use a shell.

| Preset                                                              | Editor arguments                  | Viewer arguments                           |
| ------------------------------------------------------------------- | --------------------------------- | ------------------------------------------ |
| [CudaText](https://github.com/Alexey-T/CudaText)                    | `-n -ns -nh`                      | `-r -n -ns -nh`                            |
| [Ecode](https://github.com/SpartanJ/ecode)                          | `--zen-mode`                      | `--zen-mode --read-only`                   |
| [Editpad](https://github.com/imluyg/editpad)                        | `--new-instance --single-file`    | `--new-instance --single-file --read-only` |
| [EmEditor](https://www.emeditor.com)                                | `-nr -sp`                         | `-nr -sp -r`                               |
| [FastPad](https://github.com/coccor/Fastpad)                        | `--new-window`                    | `--new-window --read-only`                 |
| [Fulgur](https://github.com/fulgur-app/Fulgur)                      | None                              | `--read-only`                              |
| [Nano Anvil](https://github.com/danpozmanter/lite-anvil)            | None                              | `--read-only`                              |
| [Notepad 4](https://github.com/zufuliu/notepad4)                    | `-ns`                             | `-ro -ns`                                  |
| [Notepad++](https://github.com/notepad-plus-plus/notepad-plus-plus) | `-multiInst -nosession -notabbar` | `-multiInst -nosession -notabbar -ro`      |
| [Royi Text Editor](https://github.com/RoyiAvital/RoyiTextEditor)    | None                              | `--read-only`                              |
| [Slate](https://github.com/jamesccupps/Slate)                       | None                              | `--read-only`                              |
| [Token](https://github.com/HelgeSverre/token)                       | `--new-window --single-file`      | `--new-window --single-file --read-only`   |

These are convenience defaults, **not a read-only guarantee**.
Minimum versions for these arguments: Editpad 0.1.5, FastPad 0.5.0, Fulgur 0.15.0,
Nano Anvil (Lite Anvil) 2.18.0, Slate 0.13.0 and Token 0.7.1.
The user is responsible for the chosen program's behavior. Use Manual configuration to
customize the arguments for any program. No detection or installation occurs.
Saved configurations are not updated automatically; select the preset again in
**Set text editor** or **Set text viewer** to apply changed defaults.

Each configured role stores only `executable` and an `arguments` list in
`UserSettings/AppSettings.yaml`.
Clearing stores `null` so inherited settings cannot restore the program after a
restart. Clearing an already-unset role does not save again. The roles are
independent.

## File and Folder Comparators

Use **Set file comparator** and **Set folder comparator** in Command Center
(`Ctrl+Shift+P`). Choose [Beyond Compare](https://www.scootersoftware.com), [Meld](https://meldmerge.org), [SmartSynchronize](https://www.syntevo.com/smartsynchronize), [WinMerge](https://github.com/winmerge/winmerge) or
**Manual configuration**, then select the installed `.exe`. The two roles are
independent; no tool is installed or detected automatically. Manual setup also
asks for Windows-quoted arguments. Do not include path placeholders: two absolute
paths are appended as separate arguments, without a shell or variable expansion.

| Preset                                                       | File arguments | Folder arguments | Window behavior                                                   |
| ------------------------------------------------------------ | -------------- | ---------------- | ----------------------------------------------------------------- |
| [Beyond Compare](https://www.scootersoftware.com)            | `/solo`        | `/solo`          | Requests a separate instance.                                     |
| [Meld](https://meldmerge.org)                                | None           | None             | Uses default new-window behavior; no `--newtab`.                  |
| [SmartSynchronize](https://www.syntevo.com/smartsynchronize) | None           | None             | Uses two-path invocation; separate-window behavior is unverified. |
| [WinMerge](https://github.com/winmerge/winmerge)             | `/s- /u`       | `/s- /u /r`      | Requests a separate instance; folders recurse.                    |

**Compare files** chooses operands as follows:

- Exactly two marked entries in the active pane: compare that pair in stable
	filename order, ignoring the other pane. Both must be files.
- Otherwise use one file from each pane: its marked file, or its cursor file
	when nothing is marked. Keep physical left/right pane order, regardless of focus.
- More than two active marks, multiple opposite marks in cross-pane mode, missing
	files or folders selected as files are errors. No same-name guessing or fallback.

**Compare folders** always compares the two panes' current folders, in left/right
order, ignoring marks and cursors. Open child folders in both panes first to compare
them. These commands have no default shortcuts; custom bindings can use
`compare_files` and `compare_folders`. The existing **Compare directories** command
is different: it compares exact names, including hidden and filtered entries,
and marks selectable differences. Its counts describe selected visible entries;
unselectable differences are reported separately, not mistaken for matching names.

Only existing local filesystem paths, including accessible UNC shares and links,
are accepted. Aliases of the same filesystem object are rejected. If a filesystem
or drive provider does not expose a usable file identity (`st_ino` is zero),
comparison stops with "Cannot determine the identity"; path spelling alone cannot
reliably detect aliases. Binary files may be passed through, but available views
and formats depend on the external tool.
Archives and other virtual locations are not extracted or downloaded.

Launches are fire-and-forget: capture the pair once, validate it off the UI thread,
then start the program without waiting for exit or interpreting comparison results.
Later navigation does not retarget or cancel that pair. Slow validation supports
Cancel; a blocked filesystem call must return before cancellation finishes, and
only one validation per window can be pending. After launch, the comparator is
independent. No automatic merge, synchronization, pane refresh or process monitoring
is added; user-directed edits in the external program remain possible.

Canceling setup leaves settings unchanged. **Clear file comparator** or
**Clear folder comparator**, last in the respective setup list, clears only that
role. Unconfigured commands point to setup without opening it automatically.
Settings persist as `file_comparator` / `folder_comparator` objects containing
`executable` and `arguments` in `UserSettings/AppSettings.yaml`. Clearing stores `null`;
other roles and editor/viewer settings are preserved. A concurrent change to the
same role during setup requires retrying. Preset switches follow vendor CLI
documentation; verify behavior with the installed version, especially new windows.

## Examples

* [Key Bindings.yaml](Key%20Bindings.yaml) defines the default key bindings
* [AppSettings.yaml](AppSettings.yaml) lists every application setting with its default
* [Theme.css](Theme.css) defines fman's visual appearance (to [some extent](https://github.com/fman-users/fman/issues/45))
* [commands/](core/commands/__init__.py) implements virtually all commands
* [local/](core/fs/local/__init__.py) lets fman work with the files on your local hard drive
* [zip.py](core/fs/zip.py) adds support for ZIP files

## Portable Installation Location

Bundled Core files are under `resources/Plugins/Core/` in the portable application
folder. Put custom settings in `UserSettings/Plugins/User/Settings/` instead of
editing the bundled files.
