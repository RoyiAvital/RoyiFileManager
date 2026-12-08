# Find Files 003: Find Files (Everything)

Status: Completed (2026-12-08): implemented and reviewed; every finding of the
implementation reviews is fixed. The third slice of P6 of
[FSPaneArch007](../Plan/FSPaneArch007.md), the grand plan, after
[FSPaneArch006](../Done/FSPaneArch006.md). Superseded statuses: Implemented,
ready for implementation review (2026-12-08); Initial Design,
ready for review (2026-12-08); Planned
(2026-12-08), Task & Guidelines of the revision; On hold,
to be revised as a new UI and UX for Everything (operator, 2026-12-05); Design,
grammar decided (Everything syntax on new `Ctrl+Alt+F` commands, fuzzy retained
on `Ctrl+F`). The earlier design is kept below as
[Earlier Design](#earlier-design-superseded). Split from
`ExtendedQuicksearchUI.md`; the fzf operators for the existing fuzzy dialog are
[Find Files 001](../Done/FindFiles001.md). Metadata-view integration builds on the
implemented [Find Files 002](../Done/FindFiles002.md), not a new results widget.

**Find files (Everything)** becomes a third mode of the
[Search Strip](../docs/search.md#search-strip), beside Find files (`fd`) and
Search files (`rg`), with the same experience: results stream into the pane as a
search result you open, copy and search again. Everything stays the engine: the
query is Everything's own syntax, and the options sheet is an assistant that
writes it.

## Operator Direction (2026-12-05)

> Leave `Find Files 003` alone. It was before we had great integration of
> Everything. Now that we can have it even as pipe it is probably should be
> revised to be just a new UI / UX for Everything.

- **Why**: this design predates the Everything integration. The
  [Everything Plug-In](../Done/EverythingPlugIn001.md) (0.11.0, `Ctrl+E`) already
  sends Everything's own syntax to a resident index. In
  [FSPaneArch007](../Plan/FSPaneArch007.md) P6, Everything becomes a step of virtual
  folders: it runs on a pane's items or selection, opens its results in a pane
  and chains with other steps, like a pipe.
- **Direction**: when resumed, revise this task into a new UI and UX for
  Everything instead of a Python parser and matcher of Everything's syntax.
  The revision decides what of the earlier design remains, for example the
  metadata view, the mode hint, the grammar notes and the natural-language front
  end.
- **Open for the revision**: the 2026_09_20 record kept a Python engine because
  Everything's index does not cover removable drives, network shares or archives.
  A UI for Everything must say what it does in those locations.
- **Not the Filter Bar's grammar**: the pane's column terms and its extended
  mode are [Filter Files 003](../Plan/FilterFiles003.md), as decided in FSPaneArch007.
- **Schedule**: on hold until the operator resumes it.

## Task & Guidelines

- **Goal**: resumed by the operator, 2026-12-08: "Let's keep `FindFiles003.md` as
  the Everything plan. It should have the same experience as `Find files (fd)`.
  With this large sub menu which assists to utilize Everything's syntax. Of course
  no need to create the engine ourself. Just utilize it coherently."
  - **Operator decisions (2026-12-08)**:
    - A third mode of the Search Strip; its results are a view, as those of `fd`
      and `rg`.
    - Everything is the engine. The query is Everything's syntax, sent as typed;
      no parser or matcher of that syntax is written here.
    - The options sheet (`Ctrl+Space`) is the assistant: a large sheet that offers
      Everything's functions and writes them into the query, as the sheet of
      [FSPaneArch005](../Done/FSPaneArch005.md) writes tokens.
    - The sheet's layout is **B, two columns, help below**, of
      [FindFiles003.html](FindFiles003.html) (operator, 2026-12-08): every field
      is in view without scrolling, each row holds its field and the function it
      writes, and the footer holds the focused field's help and forms.
    - Command names: _Find_ matches names, _Search_ looks inside files. The
      plug-in searches names and paths, so the mode is **Find files (Everything)**.
    - `Ctrl+E` opens the strip mode, whose canonical name is
      **Find files (Everything)**; every alias of the command, such as
      "Search file by Everything", goes with it. The old dialog runs only from
      Command Center, as **Find files (Everything) (UI Demo)**, without a key. It
      keeps its limit of 1 to 1,000 rows, in one request: its QuickSearch window
      is not as robust as the pane.
    - A **root virtual folder**: the rows come from any indexed folder or drive.
      Its root is **My Computer**, the location above the drives, as `/` is on
      Linux (operator, 2026-12-08); the application already shows it as
      `drives://`. **Name** (the file name) and **Folder** (its absolute
      folder) are separate columns, beside Size and Modified. Created and
      Attributes are optional columns, filled from Everything's reply.
    - Up to **10,000 rows**, in 10 pages of 1,000 through the request's offset.
      Beyond them the result says `limited`, with Everything's total.
    - **Only the first step of a pipeline**: Everything has no list of items to
      search. Its results are the input of later steps, such as Search files
      (`rg`).
    - **A static result**, as those of `fd` and `rg`: "The concept is the list
      is static unless the application itself does something. We don't count
      for 3rd party changes." The result follows the application's own changes
      through the journal; changes by other programs show after Ctrl+R. No
      periodic or on-activation requery.
    - **What a result holds** (decided with the
      [review of Claude Fable 5.2](#review---claude-fable-52)): a row is in the
      result only while its file is inside the folders that were searched: the
      folders of the Everything database, or the chosen folder within them. "if
      I move it outside Everything cached folders, If I run the same search
      again, it won't show up". A file the application moves within them keeps
      its row and shows its new folder; one it moves out of them leaves the
      result, as in a result of `fd`.
    - **The name My Computer stays**, for the scope, the header and Go Up, so
      that Go Up stays coherent: "Keep the "My Computer" naming." The root will
      serve other contexts too. Two texts say what the name covers in this
      mode: the scope menu's entry,
      `My Computer (3 folders of the Everything database)`, and the empty
      line's placeholder, `Find in the Everything database (Enter: every item)`.
    - **The Type row writes `ext:` lists**: Everything's six filter words
      (`audio:`, `zip:`, `doc:`, `exe:`, `pic:` and `video:`) find nothing on
      the private instance, with or without a `Filters.csv` (the reviews of
      Gemini 4 Neon and Claude Fable 5.2).
  - **Smooth and fast** (operator, 2026-12-07) holds as for `fd`: results stream
    without stalls and Stop is immediate.
- **Scope**:
  - **Included**:
    - The mode: `Everything ▾` beside Names and Contents, with its own recent
      queries and state, saved in `SearchStrip.yaml`.
    - The query: the strip draws Everything's functions (`ext:`, `size:`, `dm:`,
      `path:` and the like) as chips. The strip's pattern-mode and case buttons,
      and new toggles for whole word and match path, set Everything's search
      flags (regex, match case, whole word, match path), not the query text.
    - The options sheet: Everything's functions in groups (match, name, kind,
      sizes and dates, location, attributes, duplicates) in two columns, each row
      with its field and the function it writes; the focused field's help, forms
      and units show in the footer, as layout B of
      [FindFiles003.html](FindFiles003.html). Its style is that of layout C of
      [FSPaneArch005_002.html](../Done/FSPaneArch005_002.html). The Initial
      Design lists the functions from the Everything 1.4 syntax.
    - A generator of views: Everything's results stream into the pane. Search
      files (`rg`) runs on their shown or selected items, as on a result of `fd`.
    - Where it searches: the indexed folders, or the pane's folder within them;
      never a list of items. On a search result, it starts a new chain instead of
      adding a step. A location outside the index (removable drives, network
      shares, archives, folders not added) says so and offers to add the folder
      or to use Find files (`fd`).
    - Everything starts as today: lazily, on the first query, as the private
      named instance of the plug-in.
    - [search.md](../docs/search.md): a **Find Files (Everything)** section
      structured as Find Files (fd): parts, syntax, the assistant, worked
      examples and screenshots. CHANGELOG.
  - **Excluded**:
    - A parser or matcher of Everything's syntax in the application.
    - Content search: the plug-in uses Everything 1.4.1, whose `content:` is not
      indexed. Everything 1.5 support is its own task,
      [Everything Plug-In 002](../Plan/EverythingPlugIn002.md).
    - Changes to the Everything database, its folders and the folder manager.
  - **Compatibility**:
    - The Everything plug-in's settings and its private instance are unchanged.
    - No Registry writes, no service, no background job before the first query.
- **From the earlier design** (operator, 2026-12-08):
  - The metadata view (a second line of date and size in the dialog, and a
    creation date for `dc:`) becomes columns: Size and Modified by default,
    Created and Attributes optional.
  - The mode hint (a row explaining the syntax on an empty query, since a
    QuickSearch window cannot hold controls) is dropped: the strip's placeholder,
    completion, `F1` and the options sheet replace it.
  - The natural-language front end becomes
    [Find Files 004](../Plan/FindFiles004.md), when the application embeds a small
    language model. Its analysis stays below, in
    [Long-Term Path](#long-term-path-natural-language-front-end-royi), as that
    task's starting point.
- **For the Initial Design**:
  1. **My Computer as a view's root**: below it, a row's label is its absolute
     path, and its target is that path: `os.path.join` keeps an absolute second
     part (`views._target_url` falls back to it for a label with a drive or a
     UNC prefix). [FSPaneArch006](../Done/FSPaneArch006.md) keeps labels
     relative: a row whose file leaves the view's folder leaves the result, and
     its following (`convert`, `follow`) places records relative to the root; a
     My Computer view needs its own rule there. Search files (`rg`) on such
     items runs with absolute paths instead of paths relative to a folder;
     restoring after a restart and the status bar's free space treat My
     Computer as having no folder.
  2. **The assistant's functions**, from the Everything 1.4 syntax, in groups,
     in layout B of [FindFiles003.html](FindFiles003.html), chosen by the
     operator.
  3. **Paging**: the plug-in accepts 1 to 1,000 rows per request and a reply
     holds at most 8 MiB. The 10 pages publish as they arrive, and Stop ends the
     query between pages.
- **Acceptance Criteria**:
  - `Ctrl+E` and every alias of Find files (Everything) open the strip mode;
    only **Find files (Everything) (UI Demo)** in Command Center opens the dialog.
  - Find files (Everything) results open, view, copy and search again as those
    of Find files (`fd`), and Search files (`rg`) runs on them as a later step.
  - On a search result, Find files (Everything) starts a new chain; it is never
    a later step.
  - Up to 10,000 rows; more say `limited` with Everything's total. The UI Demo
    keeps 1 to 1,000.
  - Every row of the assistant writes syntax that Everything accepts; the
    buttons change Everything's search flags only.
  - A file the application moves out of the searched folders leaves the result;
    one it moves within them keeps its row, with its new folder.
  - The scope menu's entry and the empty line's placeholder name the Everything
    database; the scope, the header and Go Up say My Computer.
  - The first rows paint within 100 ms of Everything's reply, the pane's
    heartbeat stays ≤ 17 ms while rows stream, and Stop ends the query within
    100 ms.
  - No Everything process starts until the mode's first query.

## Design Review

### Initial Design - Claude Opus 5.5

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

Everything becomes a generator of views, kind `everything`, that the Everything
plug-in registers; the Search Strip gains a third mode for it. The line goes to
Everything as typed, with search flags from the strip's buttons. The rows are
absolute paths below a new root, **My Computer**, with the metadata Everything
returns. The rest is the machinery of [FSPaneArch005](../Done/FSPaneArch005.md)
and [FSPaneArch006](../Done/FSPaneArch006.md): streaming, Stop and keeping a
step; Search files (`rg`) on a result; Move, Rename and Delete; following the
application's own changes.

- **Architecture & Data Flow**:
  - **Where things stand** (code read for this design):
    - The plug-in ([everything_search](../src/main/resources/base/Plugins/Everything/everything_search/__init__.py)) runs a private named instance of Everything 1.4.1 that indexes only the folders of `Everything.json`, started on the first query (`EverythingService.ensure`). Its IPC client ([ipc.py](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py)) sends one `QUERY2` at a time from its own thread: offset 0, 1 to 1,000 rows, no search flags; full path, size, date modified, attributes and the highlighted path (`REQUEST_FLAGS = 0x8154`); at most 500 ms. A newer request supersedes the waiting one (`_latest`), which suits the dialog's typing.
    - A view's row is a key, a label (its path relative to the view's root) and a target, the root joined to the label ([views.py](../src/main/python/fman/impl/views.py) `_target`). A generator adds rows to a `Sink` by relative path; the Sink reads their metadata with `os.stat`, or with one native scan of a dense folder.
    - The strip ([search_strip.py](../src/main/python/fman/impl/view/search_strip.py)) knows two kinds, `names` and `contents`. State, toggles, delays, scopes, sheet rows and placeholder are per kind; `search_query.parse` reads the `key:value` tokens of those kinds.
  - **My Computer, a view's root** (Task item 1): the root `''`, named `views.MY_COMPUTER`. A label is the absolute path: `C:\Users\Royi\report.pdf`, `\\server\share\a.txt`.
    - **Targets**: `os.path.join('', label)` is the label, and its URL (`file://C:/Users/Royi/report.pdf`) is `_root_prefix('')`, `file://`, followed by the label with `/`. `_target_url` needs no change: a drive or UNC label already takes the full path.
    - **Following**: `_place(url, 'file://')` gives every file URL's absolute path as its label. Nothing is above My Computer, so no record moves its root. Drive letters are compared upper-cased: Everything stores `C:` where a typed path may hold `c:`, and FSPaneArch006 makes a case-only match stale.     A My Computer view is woken by every file record (its prefix is `file://`); it scans its labels a piece at a time, as FSPaneArch006 does.
        - **Items for a later step**: `items_of` keeps the labels absolute when the root is My Computer (`os.path.relpath` cannot relate a path to `''`).
    - **Search files (`rg`) on My Computer items** ([generator.py](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py)): `rg` runs without a working folder on the absolute paths; a path it reports must be absolute (`_relative` and `make_hit` refuse others); no root folder is checked. Its result keeps the My Computer root.
    - **No folder**: `root_folder` returns `drives://`, the location restored after a restart and Go Up's fallback. The status bar shows no free space. Find files (`fd`), Flat view and the strip's folder scope need a folder: on a My Computer result they are not offered or say so. `describe` names `drives://` "My Computer".
  - **Columns of a My Computer result**: **Name** (the file name), **Folder** (its absolute folder), Size and Modified; a result of lines shows Name, Folder, Line and Text. Created and Attributes are optional (below).
    - **Name** reads a provider column `file_name`, the label's last part. The Sink fills it as it adds rows (for any generator on My Computer), and `_rebuilt` updates it for a retargeted row. It sorts natively in natural order, as a folder's Name. As column 0 it keeps the icon, Rename (whose edit text is already the file name) and the drag.
    - **Folder** shows the label without its last part and sorts by the whole label: the rows of a folder stay together, by name.
    - **The Filter Bar** matches the label, as in every result: here the whole path, so `docs` keeps the rows under a Docs folder. The native filter reads display names only; matching the file name alone would extend it (Questions).
    - The four are host columns in `views.py` (`FileName`, `Folder`, `Created` and `Attributes`), registered beside Line and Text. `ViewFileSystem.get_default_columns` chooses by the view's root.
  - **The generator** (`everything_search/generator.py`, new; kind `everything`), registered by `EverythingService.start` and unregistered by `dispose`.
    - **Request**: the options hold the line as typed (`query`), the four flags (`match_case`, `whole_words`, `match_path` and `regex`) and `folder`, empty for the whole index. The root is always My Computer.
    - **Query text**: the line as typed, with Everything's search flags (MATCHCASE 1, MATCHWHOLEWORD 2, MATCHPATH 4, REGEX 8). A folder scope adds one term before it, `nocase:noww:"D:\Docs\"`: Everything's form for "in this folder and below", kept clear of the flags. The space joins it to the line as AND, which binds looser than `|`. With Regex on, Everything reads the whole line as one expression, so a folder scope sends `nocase:noww:"D:\Docs\" regex:"<line>"` without the REGEX flag, and refuses a line holding `"` ("A regular expression with a folder scope cannot hold `"`; use `\x22`").
    - **Readiness**: `ensure(settings)` starts the private instance, on the Qt thread as today. The run waits for `ready`, checking Stop every 50 ms, and its status says "Starting Everything…" meanwhile. An `error` state ends the run with Everything's message. With no folders: "No folders in the Everything database: Manage Everything database folders adds them."
    - **Paging** (Task item 3): pages of 1,000 at offsets 0, 1,000 … 9,000, sorted by path ascending (unique, so offsets are stable between pages), until Everything's total or 10,000 rows. Each page goes to the Sink at once, so the run publishes as pages arrive; the first publication comes 50 ms after the start, as for `fd`. A page shorter than asked ends the paging: the index changed. A row that a shifted page repeats is dropped by its key; a row it skips is the lag Ctrl+R fixes. More than 10,000 matches end the run `limited`: "10,000 of 52,310", with the total of the last page.
    - **Rows**: `Sink.add_entries(paths, is_dir, sizes, mtimes_ns, attributes, extra)`, new, adds rows with their metadata: no `os.stat`, no native scan. A generator adds rows either by path (the Sink reads them) or with metadata, not both. Each path must be absolute, a drive or UNC path, or the reply is refused (`ProtocolError`). A folder's size is unknown, as in an `fd` result: Everything does not index folder sizes here.
    - **Stop**: the run waits for each reply in slices of 50 ms and abandons it on Stop; the IPC thread drops the request and any late reply. Everything finishes that search on its own, and the next query waits for it (measured in the live run).
  - **IPC changes** ([ipc.py](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py)):
    - `encode_query` takes an offset, search flags and request flags. `parse_reply` checks the reply's offset and flags against the request's and reads the fields the flags ask for, in Everything's order: size, date created, date modified, attributes, highlighted path.
    - A view asks for full path, size, date modified and attributes, plus date created when indexed. No highlighted path: the pane draws none, and it halves the reply.
    - Only the dialog's requests supersede each other (`_latest`, as today). A view's request ends by its reply, its deadline or its run's Stop, so two panes searching at once both complete. Its deadline is 60 s, not the dialog's 500 ms: a `dupe:` over a large index takes seconds, and Stop is the way out.
  - **The strip's third mode** (`search_query.EVERYTHING = 'everything'`):
    - **Opening**: `Ctrl+E` and every alias of Find files (Everything) open the strip in this mode (`open_search_strip('everything', pane)`). In the strip, `Ctrl+E` switches to it, as `Shift+F7` and `Alt+F7` switch to Names and Contents. The kind button reads `Everything ▾`; its menu gains "&Everything    Ctrl+E" while the generator is registered.
    - **Line two**: four toggles replace the pattern-mode and case buttons: **Aa** match case (`Alt+C`), **ww** whole words (`Alt+W`), **path** match path (`Alt+P`) and **.\*** regex (`Alt+R`), then the scope. They set the search flags only. A modifier typed in the line (`case:`) applies to its own term, so no token overrides a button.
    - **State**: the toggles, the line and 20 recent queries, in `SearchStrip.yaml` under `everything`, as for the other modes. Typing runs after 150 ms, as Names does; an empty line runs only on Enter (every indexed entry, `limited`).
    - **Chips**: `search_query.everything_terms(line)` finds the `function:value` terms whose function is in the list below (quoted values included) and the `!` and `|` operators, for drawing only. The line is never rewritten; an unknown function stays plain text, and nothing is an error. With Regex on, the line is one expression: no chips.
    - **Completion and F1**: Tab completes the functions of the list; F1 lists them with meaning and example, as for `fd`.
    - **Scopes** (`Alt+I`): **My Computer**, the whole index (the default, as the dialog today); **The folder** (the pane's folder or a result's folder root) and **The other pane's folder**, each offered inside an indexed folder (`instance.contains`). A local folder outside the index shows greyed, "(not indexed)", with two entries below it: "Add *folder* to the Everything database…" (the existing command, given that folder) and "Find in *folder* with fd (Shift+F7)". Archives, network and other locations offer My Computer only.
    - **A new chain** (Task): a result's parent is what it searched: `drives://` for My Computer, the folder for a folder scope, never a view. Go Up from a result shows My Computer or the folder, and the crumbs read "My Computer › es report". Esc returns to where the strip opened, and Back too. A scope that changes the parent replaces the pending view instead of rerunning it.
    - **Label**: `Step.label` reads `es report`; `es` is Everything's command-line tool, as `fd` and `rg` name theirs. The status bar reads "Search result: es report".
  - **The options sheet** (Task item 2), layout B of [FindFiles003.html](FindFiles003.html): two columns of groups, each row a label, a field and the function it writes. The footer shows the focused field's help and forms (the sheet's `SheetSyntax`, widened). A field writes its term with `search_query.everything_set(line, function, value)`: it replaces the first `function:` term in place (inside `< >` too), appends one or removes it for an empty value; a value holding a space is quoted. Check boxes and choices write terms without a value (`file:`, `dupe:`). With Regex on, the function rows are disabled and the footer says why.

    | Group          | Row            | Field                          | Writes                                        | Footer forms                                                              |
    | -------------- | -------------- | ------------------------------ | --------------------------------------------- | ------------------------------------------------------------------------- |
    | Match          | Match case     | Check (Alt+C)                  | Search flag; `case:` on one term              | `case:Report` matches the case of one term                                |
    | Match          | Whole words    | Check (Alt+W)                  | Search flag; `ww:` on one term                | `ww:log` matches `log.txt`, not `catalog.txt`                             |
    | Match          | Match path     | Check (Alt+P)                  | Search flag; `path:` on one term              | A term holding `\` matches the path anyway: `\docs\`                      |
    | Match          | Regex          | Check (Alt+R)                  | Search flag; `regex:` on one term             | `regex:^IMG_\d+`; with the flag on, the line is one expression            |
    | Name           | Extensions     | Text                           | `ext:pdf;docx`                                | Without dots, `;` between                                                 |
    | Name           | Starts with    | Text                           | `startwith:`                                  | `startwith:draft`: the whole name, extension included                     |
    | Name           | Ends with      | Text                           | `endwith:`                                    | `endwith:_old.txt`                                                        |
    | Name           | Name length    | Text                           | `len:`                                        | `len:>60`, `len:10..20`                                                   |
    | Name           | Exclude        | Text                           | `!word` for each word                         | `!draft !old`; `!` excludes any term: `!attrib:h`                         |
    | Kind           | Files, folders | Choice: both, files or folders | `file:` or `folder:`                          | Files only or folders only                                                |
    | Kind           | Type           | Choice: any, audio … video     | `audio:` `zip:` `doc:` `exe:` `pic:` `video:` | Everything's own lists of extensions                                      |
    | Kind           | Empty folders  | Check                          | `empty:`                                      | Folders with nothing inside                                               |
    | Size and Dates | Size           | Text                           | `size:`                                       | `>1mb`, `10kb..50kb`, `tiny` … `gigantic`; 1 kb is 1,024 bytes            |
    | Size and Dates | Modified       | Text                           | `dm:`                                         | `today`, `thisweek`, `pastweek`, `past2weeks`, `2026-12`, `<2026`, `a..b` |
    | Size and Dates | Created        | Text                           | `dc:`                                         | As Modified; slower unless date created is indexed                        |
    | Size and Dates | Accessed       | Text                           | `da:`                                         | As Modified; slower: read from disk                                       |
    | Location       | In folder      | Text                           | `parent:`                                     | That folder only, not its subfolders                                      |
    | Location       | Items inside   | Text                           | `childcount:`                                 | `childcount:0`, `childcount:>100` (folders)                               |
    | Attributes     | Attributes     | Text                           | `attrib:`                                     | `R` read-only, `H` hidden, `S` system, `A` archive, `L` link              |
    | Duplicates     | Same name      | Check                          | `dupe:`                                       | Found in the whole index, not only the results                            |
    | Duplicates     | Same size      | Check                          | `sizedupe:`                                   | `size:>100mb sizedupe:`                                                   |
    | Duplicates     | Same date      | Check                          | `dmdupe:`                                     | Same date modified                                                        |

    - **Checked against Everything 1.4.1**: every function and form above is in its search syntax (voidtools' syntax page as archived in 2022; the current page describes 1.5). Two corrections to the mockup: 1.4 names pictures `pic:` (1.5 renamed it `image:`), and `last2weeks` is the two calendar weeks before this one, while the last 14 days are `past2weeks` (voidtools forum). The live run checks each form.
    - **Completion only** (typed by hand, not in the sheet): `child:`, `childfilecount:`, `childfoldercount:`, `depth:`, `namepartdupe:`, `dcdupe:`, `attribdupe:`, `count:`, `rc:`, `root:`, `type:`, `wfn:` and the modifiers' `no` forms (`nocase:`, `noww:`, `nopath:`, `noregex:`).
    - **Not offered**: `content:` and its variants (not indexed in 1.4: Everything reads every candidate file, while Search files (`rg`) on the result reads them in parallel); ID3 and image functions (not indexed); those that need Everything's own history or internals (`runcount:`, `dr:`, `fsi:`, `frn:`, `filelist:`, `shell:`). Typed by hand, they still go to Everything as typed.
  - **Optional columns**: `Everything.json` gains `columns`, a list of `created` and `attributes` (empty by default), read when a result is created. `created` also sets `index_date_created` in the private instance's settings, so Everything restarts and reindexes once. Until a host column chooser exists this is the switch (Questions). Created comes from Everything's reply, as a provider column `created`; a row read again after a change keeps it until Ctrl+R. Attributes shows the row's attributes as letters (`RHSA`).
  - **Commands and keys**:
    - `SearchFileByEverything` (command `search_file_by_everything`, `Ctrl+E` in the plug-in's Key Bindings) opens the strip mode and keeps every alias ("Find files (Everything)", "Search file by Everything"), so a user's own binding follows it.
    - The dialog moves to `SearchFileByEverythingDemo` (`search_file_by_everything_demo`), alias **Find files (Everything) (UI Demo)**, without a key. It keeps `max_results` (1 to 1,000) in one request, its 500 ms timeout and the highlighted path.
  - **Data correctness**: the rows are Everything's index. A file another program changed since it was indexed shows the indexed values until Ctrl+R. Move, Rename and Delete read each target again before acting (FSPaneArch006 `check_targets`), so they act only on files still at their path and of the listed kind. The application's own changes follow through the journal.
  - **Threading**: the generator runs on the view's run thread; settings and `ensure` on the Qt thread (`_on_qt`, as today); requests on the plug-in's IPC thread. The Sink and the registry keep their threading. Unloading the plug-in unregisters the generator, and a running view ends with "Everything plug-in is closed."
  - **Documentation**: [search.md](../docs/search.md)'s "Search Indexed Folders with Everything" becomes **Find Files (Everything)**, structured as Find Files (fd): the strip's parts, the syntax and flags, the options sheet, scopes, worked examples and screenshots from the documentation gallery. The plug-in's README, the "Which Search Tool" table and CHANGELOG follow.

- **Alternatives Considered**:
  - **A parser and matcher of Everything's syntax** (the earlier design): rejected by the operator; Everything is the engine.
  - **A folder scope as a folder root with relative labels**, as for `fd`: one generator would make two kinds of labels, and the Folder column already shows where a row is.
  - **The file name as the label, the path in the key**: a key stays fixed when its file moves (FSPaneArch006), so it cannot be the path.
  - **A stored folder column**: a second copy of every path, only to sort `a` before `a b`; sorting by the label keeps a folder's rows together.
  - **One request of 10,000 rows**: the plug-in caps a request at 1,000 rows and 8 MiB, and pages paint the first rows sooner. Each page runs Everything's search again (it keeps no cursor); for indexed properties that takes milliseconds, measured in the live run.
  - **Pages sorted by name**: equal names make offsets ambiguous between pages; paths are unique.
  - **A folder scope filtered in the application**: the 10,000 rows would be spent on other folders.
  - **The `regex:` modifier always, instead of the flag**: the operator chose the flags; the modifier is used only where a folder term must stay outside the expression.
  - **Starting Everything when the strip opens in this mode**: the Task requires no process before the first query.
  - **A live result, requeried while shown** (every few seconds or on activation), as Everything's own window looks: rejected by the operator; a result is static, as those of `fd` and `rg`. Everything 1.4.1 sends no change notifications (its Index Journal needs 1.5), so a live result would mean requerying. An optional live view is considered with the move to 1.5, in [Everything Plug-In 002](../Plan/EverythingPlugIn002.md#task--guidelines).
  - **A Filter Bar on the file name**: a native filter on a provider column; left for later (Questions).

- **Runtime Effects**:
  - **Startup**: registering the generator; no process, thread, timer or I/O. Everything starts on the mode's first query, as today.
  - **A query**: up to 10 IPC requests of 1,000 rows. Parsing a page is a few milliseconds of Python and adding it to the Sink under one (both measured); publications as for `fd`; no `os.stat`.
  - **Memory**: at most 10,000 rows per Everything result, with their `file_name` column (and `created` when chosen).
  - **Following**: a My Computer result is woken by every file record; each wakeup scans its labels a piece at a time, handing the GIL over (FSPaneArch006).
  - **Stop**: within 50 ms; Everything ends the abandoned search on its own.
  - **Disabled**: with the Everything plug-in off there is no generator and no mode, and nothing runs.

- **Planned Tests**:
  - **Unit** (`fman_unittest.test_everything`, `fman_unittest.test_views`):
    - IPC: offset, search flags and request flags encoded; replies parsed with and without date created and highlight; a reply with another offset or flags, or a relative path, refused.
    - The generator, with a fake client: pages at offsets 0, 1,000 and 2,000 for 2,500 matches; 10,000 rows, then `limited` with the total; a short page ends paging; Stop between pages and while waiting; the folder term and the regex form with a folder (`"` refused); waiting for `ready`; no folders.
    - `everything_terms` and `everything_set`: chips for known functions, quoted values and operators; replace, append, remove and quote; terms without a value.
    - My Computer: `_place` and `convert` with absolute labels and a lower-case drive; `follow` of a rename, a move and a delete, with `file_name` updated; `items_of`; `root_folder` (`drives://`); `describe`.
  - **Search files on My Computer items** (SearchFiles tests): absolute items in two folders, as lines and as files; a relative path reported back is refused.
  - **Qt integration** (`SearchStripIT`, fake generator): `Ctrl+E` opens the mode and switches to it from Names; the toggles set the flags, not the line; a result shows Name, Folder, Size and Modified; Go Up shows My Computer; Search files (`rg`) on its shown items; the sheet's layout B, its Tab order, a field writing its term and Regex disabling the function rows; a folder outside the index and its two entries.
  - **Live** (`fman_integrationtest.everything_smoke`, extended, on a fixture folder with set times, sizes and attributes): 2,500 files in three pages with their totals; each flag; the folder term with chained modifiers; each footer form finding the files it should; `pic:` and `doc:` on the private instance; `dc:` with date created indexed; a slow query abandoned for a new one.
  - **Performance** (`view.everything`, a new workload of the generated-views harness, with a fake client returning 10 pages): time to the first publication after the first reply, the heartbeat (≤ 17 ms) while pages arrive and Stop's latency.

- **Questions for the Reviewers**:
  1. **Go Up** from a My Computer result shows My Computer (`drives://`), from a folder result the folder; Esc and Back return to where the strip opened. The right parent for a new chain?
  2. **Optional columns** through `Everything.json` until a host column chooser exists: enough, or should the chooser come first?
  3. **The Filter Bar** on a My Computer result matches the whole path. Acceptable for now, or extend the native filter to `file_name` in this task?
  4. **Paging** runs Everything's search once per page. Acceptable, given the live run measures it?
  5. **The folder term** relies on chained modifiers (`nocase:noww:`) in 1.4.1. If the live run shows otherwise, the fallback is the quoted path alone, with the flags' effect on it documented. A better form?

### Review - Gemini 4 Neon

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested before implementation. Making Everything a third Search Strip mode backed by a `view://` generator with My Computer (`''`) as its root, a two-column syntax assistant (layout B), paging up to 10,000 rows and static journal-followed results is a clean fit on [FSPaneArch005](../Done/FSPaneArch005.md) and [FSPaneArch006](../Done/FSPaneArch006.md). Live probes against the bundled `Everything.exe` (1.4.1) and an audit of the host code surfaced six concrete issues to settle in the Final Design.
- **Findings**: Independently audited the Initial Design against [everything_search/\_\_init\_\_.py](../src/main/resources/base/Plugins/Everything/everything_search/__init__.py), [ipc.py](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py), [instance.py](../src/main/resources/base/Plugins/Everything/everything_search/instance.py), [views.py](../src/main/python/fman/impl/views.py), [search_strip.py](../src/main/python/fman/impl/view/search_strip.py), [search_contents/generator.py](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py), [search_files/engine.py](../src/main/resources/base/Plugins/SearchFiles/search_files/engine.py) and [model/listing.py](../src/main/python/fman/impl/model/listing.py), and ran live probes on the bundled `Everything.exe`.
  1. **High - All six Type macros (`audio:`, `zip:`, `doc:`, `exe:`, `pic:`, `video:`) return zero matches on the private Everything instance**:
     - Verified live against the bundled `Everything.exe` via `ProcessRuntime`: `audio:`, `zip:`, `doc:`, `exe:`, `pic:` and `video:` all returned `[]` on matching `.mp3`, `.zip`, `.docx`, `.exe`, `.jpg` and `.mp4` files.
     - In Everything 1.4.1, these are **filter macros** loaded from `Filters.csv`, not built-in functions. Because `ProcessRuntime` launches Everything in an empty `state_directory` with `app_data=0` and no `Filters.csv`, none of those six macros exist.
     - **Fix**: Write Everything 1.4's standard 6-entry `Filters.csv` alongside `Everything.ini` in `ProcessRuntime.apply` (included in `config_hash`), so both the options sheet and hand-typed `pic:` / `doc:` queries work identically to stock Everything — or have the Type dropdown write `ext:` lists instead.
  2. **High - `My Computer` (`root = ''`) breaks four existing host assumptions (`_place`, `_Edits`, `SearchStrip` and `search_contents`)**:
     - **`_place('file://', 'file://')` returns `''` (root) instead of `None`** (verified): if `file://` is removed or reported changed, `convert()` treats `''` as the view's root and empties or re-stats the whole view. Handle `prefix == 'file://'` explicitly in `_place` (plus case-normalizing the drive letter in both `convert` and `_Edits` so a lower-case `file://c:/...` report does not trip `_FOLDED`/`_Unsure`).
     - **`_Edits._next` breaks on UNC paths** (verified): `'\\\\server\\share\\a.txt'.split('\\')` produces `['', '', 'server', 'share', 'a.txt']`, losing the leading `\\` (`'server\\share'` instead of `'\\\\server\\share'`), so folder removals/moves on UNC shares never match.
     - **`SearchStrip` treats `home.root = ''` as a real folder** (verified): `'' is not None` is `True`, so `Home`, `_default_scope`, `scopes`, `_other_root` and `_input` in [search_strip.py](../src/main/python/fman/impl/view/search_strip.py) would offer `"The folder: "` on a My Computer view and crash in `NamesGenerator` (`os.path.isdir('')` is `False`). Separate `folder_of(url)` (`str | None`, `None` for My Computer) from `view.input.root`.
     - **`rg` on My Computer items**: `subprocess.Popen(..., cwd='')` fails on Windows (`cwd=None` is needed); `search_files/engine.py:make_hit` (`commonpath`/`relpath`) fails when `root == ''`; and `_outermost` in [search_contents/generator.py](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py) runs `folder.rstrip('\\')`, turning a drive root `'C:\\'` into `'C:'` (which on Windows means C's current working directory, not `C:\`).
  3. **High - Folder scope edge case on drive roots and `dm:` date semantics (both verified live on Everything 1.4.1)**:
     - **Good news from live probe**: `nocase:noww:"D:\Docs\"` works in Everything 1.4.1 under `MATCHCASE`, `MATCHWHOLEWORD` and `MATCHPATH`, excludes `D:\Docs` itself, keeps OR (`alpha | other_only`, `alpha txt | outside`) scoped inside `D:\Docs\` and works with `regex:"..."`.
     - **Drive root bug (reproduced live)**: appending `\` to a drive root produces `nocase:noww:"D:\\"`, which returned **0** matches on live Everything 1.4.1, whereas `nocase:noww:"D:\"` returned all **17**. Normalize with `folder.rstrip('\\') + '\\'`.
     - **Date-form correction (reproduced live)**: on 1.4.1, `dm:pastweek` and `dm:lastweek` both returned `[]` for files modified today and 10 days ago (both mean the previous calendar week), while `dm:past2weeks`, `dm:last2weeks` and `dm:past14days` all matched both files (last 14 days). Fix the `dm:` footer examples (use `past7days` / `past2weeks` rather than suggesting `pastweek` is the last 7 days).
  4. **High - `IpcClient` cancellation and concurrent view queries**:
     - [ipc.py](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py) currently checks `copied.tag == self._latest` in `_receive` and `_execute`, caps `timeout_ms` at 500 ms and runs all requests on one serial thread.
     - With a 60 s view deadline, polling `future.result` every 50 ms on the run thread without passing a `cancel: Event` into `_execute` (and signaling `self._wake` when cancelled) leaves the single IPC thread blocked inside `native.pump` for up to 60 s after Stop, starving subsequent searches and the other pane. Give view requests a per-request `cancel: Event` that signals `_wake` and exits `_execute` immediately, keeping `_latest` superseding for the UI Demo dialog only.
     - Note the exact `QUERY2` binary field order when `REQUEST_DATE_CREATED` (`0x0020`) is added (`0x0174`): `size (i64)`, **`date_created (u64)`**, `date_modified (u64)`, `attributes (u32)`.
  5. **Medium - `everything_set` replacing terms inside `< >` / `!` and Exclude round-trip**:
     - Replacing the first `function:` match "inside `< >` too" can corrupt user-authored expressions (turning `!ext:tmp` into `!ext:pdf` or breaking `<ext:pdf | ext:docx>`). Match only top-level unnegated terms outside `< >` when syncing sheet fields, and have the **Exclude** field round-trip only plain `!word` exclusions (never stripping `!attrib:h` or `!folder:`).
  6. **Medium - Drive-root rows, My Computer line grouping and stable view columns**:
     - If Everything returns a drive root (`C:\`), `'C:\\'.rpartition('\\')[2]` is `''` (empty Name). Strip trailing `\` only past the drive anchor (`C:\` → Name `C:\`, Folder `''`), and refuse Rename on a drive root.
     - On a My Computer Lines view (`Name`, `Folder`, `Line`, `Text`), [ListingModel.data](../src/main/python/fman/impl/model/listing.py) currently groups only column 0 with `·`, which would hide the file name on repeated lines while repeating the Folder column; group both columns 0 and 1 (or keep `Name` + `Folder` paired).
     - Store a view's enabled optional columns (`created`, `attributes`) on `Step.options` when created so changing `Everything.json` later does not mismatch an already-created view's `Listing` extras.
- **Recommendations**:
  - **Answers to the five questions**:
    1. **Go Up parent (`drives://` vs folder)**: Yes — `drives://` for My Computer and the folder for a folder scope, with Esc/Back returning to where the strip opened, matches "a new chain" cleanly.
    2. **Optional columns in `Everything.json`**: Fine for this slice; store them on `Step.options` so kept views stay consistent if settings change.
    3. **Filter Bar matching the whole path on My Computer**: Acceptable for now — matching the full path lets the user filter by folder name (`docs`) as well as filename, and avoids a new native filter operator before [Filter Files 003](../Plan/FilterFiles003.md).
    4. **Paging re-running the search per page**: Acceptable for 10 × 1,000 rows on indexed properties; consider stopping early or warning on slow unindexed queries (`da:`, unindexed `dc:`) if page 1 already took several seconds.
    5. **The folder term (`nocase:noww:"D:\Docs\"`)**: Verified working in live Everything 1.4.1 across all flags and `|` precedence — just normalize drive roots (`folder.rstrip('\\') + '\\'`) so `D:\` never becomes `"D:\\"`.
- **Validation**:
  - Audited referenced Everything plug-in and host files.
  - Ran three read-only probes: one on `views.py` (`_place`, `_target_url`, `_Edits` on UNC paths, `root == ''` vs `is not None`) and two live disposable `Everything.exe` 1.4.1 IPC probes verifying `nocase:noww:"..."`, `|` precedence, `regex:"..."`, drive-root `"D:\\"` returning 0 vs `"D:\"` returning 17, all six `Type` macros returning `[]`, `dm:pastweek`/`lastweek`/`past2weeks` behavior and `req_flags` `0x0154`/`0x0174` headers.
  - `git --no-pager diff --check -- Plan\FindFiles003.md`.

### Review - GPT-6.2 Astra

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested before implementation. Keep `Ctrl+E`, the two-column assistant, Everything's own query language and a static pane result. The important boundary is not the widget: a row from a folder-scoped query must actually belong to that folder, retain its exact Windows spelling and remain safe to pass to the next step. The bundled engine exposed two failures that ordinary ASCII fixtures missed.
- **Findings and required changes**:
  1. **High — the proposed folder term returns files from a sibling folder.** On bundled Everything 1.4.1, with distinct `cafe` and `café` folders each containing `one.nqx`, `nocase:noww:"…\cafe\" ext:nqx` returned **both** files. Asking for `café` also returned both. Adding `diacritics:` to the **scope term only** returned exactly the requested folder in both directions. The normal file-kind check would pass for both files; it is not a scope check. Do not fall back to a plain quoted folder. Build the scope term with one trailing separator and a diacritic-sensitive modifier; keep the user's query and flags unchanged. Before admitting a row, check absolute path components against the captured scope with a documented Windows spelling rule. Do not use Python `casefold()` as proof: [the current membership helper](../src/main/resources/base/Plugins/Everything/everything_search/instance.py#L23) says `D:\Masse\file` is inside `D:\Maße`. Do not rely on filtering the first 10,000 broad hits after the fact. Add sibling, drive-root, scoped Regex and `|` cases that assert the exact returned paths.
  2. **High — exact paths exist on the wire but the current decoder loses the entire page.** A real NTFS fixture held three files: an ordinary name, one containing a lone UTF-16 high surrogate and one with a literal U+FFFD. The wide `QUERY2W` reply contained all three **distinct** names; [the existing IPC parser](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py#L76) raised `Malformed Everything reply`. Decode Windows path fields losslessly (`surrogatepass`), keeping offset, length, terminator and NUL checks. Never replacement-decode a path that later becomes an action target. Keep the action/display path separate from what an external tool can represent: [the `rg` argument packer](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py#L247) also raises `UnicodeEncodeError` on that operand. For a tool that cannot report a name unambiguously, skip and count that operand before packing rather than dropping the whole batch. Test one ordinary neighbour through to `rg` and the distinct exact targets through the view.
  3. **High — separate where a row lives from where the query searched.** An absolute label works for both kinds of result; `root = ''` alone is not a sufficient model of scope. Feeding [the existing follower](../src/main/python/fman/impl/views.py#L819) a `D:\docs` listing with the proposed global root kept `D:\elsewhere\a.txt` after an in-app move out of `D:\docs`. An unrelated move `D:\other\u → D:\other\v` whose destination was already gone caused an existence read and marked the *whole listing* stale. Record the optional searched folder independently from the absolute target representation and navigation parent. Recommend the shipped folder rule: moving out of the selected folder removes the row; for a genuine My Computer search, a move across folders can retarget it. For finished views, verify moves relevant to displayed paths, their ancestors or replacements at their destinations, not every move on the computer. Do not use a partial listing to reject edits affecting not-yet-published rows of a running search. This needs neither a rescan of the index nor file-ID checks.
  4. **Medium — define the column schema before any rows exist.** Sorting a newly [created registry view](../src/main/python/fman/impl/views.py) by the proposed `TableField(('extra', 'file_name'))` raised `KeyError('file_name')` on its first, empty listing. Use the same column keys for the initial empty listing, zero matches, stopped/error listings, later publications and chained `rg` results. A separate issue: sorting by full label is **not** sorting by Folder. `D:\docs\a.txt`, `D:\docs\sub\b.txt`, `D:\docs\z.txt` displayed Folder values `docs, docs\sub, docs`. Sort on the actual parent path, with basename as a tie-breaker, within the pane's folders-first rule. At 10,000 rows, prefer a straightforward derived sort key over a native change. Full-path Filter Bar matching is fine if documented; independently, the current [cursor prefix lookup](../src/main/python/fman/listing.py#L148) for `z` returned no row for visible Name `z.txt`.
  5. **Medium — treat paging as one cancellable run, not ten interchangeable replies.** A static live index with 1,001 matches returned `(total, count, offset)` of `(1001, 1000, 0)`, `(1001, 1, 1000)` and, when asked beyond the end, `(1001, 0, 2000)`. A short final page is **normal**, not evidence of index churn. Advance by **raw rows returned**, not deduplicated or admitted rows. Display the actual number shown and Everything's reported total. A changed total, timeout on page two or a restarted instance must not silently turn a partial result into `complete`; do not mix pages from different configuration generations. A packet over 8 MiB is an error, not zero matches. For Stop, waking the receive loop is necessary but does not interrupt the preceding synchronous [`SendMessageTimeoutW` call](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py#L344): bound the send separately from the query deadline. Test a stalled send, Stop during a reply, an immediate replacement query, a second pane and plug-in unload. Measure the first **completed paint**, not just the first publication; measure time until the next search is serviced separately from time until the stopped run exits.
  6. **Medium — a static index size is not a current `rg` operand limit.** [The Contents generator](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py#L114) reads the current size only when the captured size is unknown. With a 32-byte test limit, a file listed as 1 byte that had grown to 280 bytes was searched when passed explicitly; the same bundled `rg` with the same limit skipped it during a folder walk. Keep streaming IPC rows **without** a stat per result. Check eligibility on the worker when consuming an explicit indexed operand, not when displaying it. Also distinguish files from recursive folder operands in the `rg` scope description: 10,000 displayed Everything hits do not bound how many descendants `rg` will walk.
- **Answers to the design questions**: (1) Yes to Go Up to the searched folder or My Computer and Back/Esc to the originating pane. Do not apply the origin's Filter Bar or cursor to a different Go Up destination. (2) Optional columns in settings are enough; capture their schema per view. Do not restart the engine just to toggle a display column unless its indexing setting actually changed. (3) Yes to whole-path filtering; make that visible. (4) Yes to bounded 1,000-row pages with the partial-result and cancellation rules above. (5) Use the diacritic-sensitive scope term verified above and a component check; do not broaden on error. Keep layout B. For sheet edits, append a term rather than rewriting an ambiguous hand-authored expression (including a top-level disjunction); no second query engine or Rust change is needed for this slice.
- **Validation**: The session probe `everything_design_review.py` used the bundled executables, a disposable fixture and a unique private Everything instance; it verified that instance was gone at exit. No operator index or settings were used. The existing Everything and view suites passed **98 tests**. These verify the baseline, not the unimplemented strip or its 100 ms / 17 ms gates.

  ```powershell
  python -B $p
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_everything','fman_unittest.test_views'],env=build._test_environment()))"
  git --no-pager diff --check -- Plan\FindFiles003.md
  ```

  `$p` is the path to the accompanying session probe.

### Review - Claude Fable 5.2

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Fable 5.2
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested before implementation, as in both reviews above; the direction holds. This record re-runs their disputed claims on the bundled Everything 1.4.1 and on the host code, corrects two of them and records the operator's decisions of 2026-12-08 on the points they left open.
- **Findings**:
  1. **Reproduced live**, on a private instance with a unique name, its fixture and state in the system TEMP:
     - **The folder scope crosses accents** (Astra 1). The fixture holds the sibling folders `cafe`, `café`, a decomposed `café` (`e` and U+0301), `cafe2`, `Masse` and `Maße`, each with `one.nqx`:

       | Scope term, before `ext:nqx`       | Folders returned |
       | ---------------------------------- | ---------------- |
       | `nocase:noww:"…\cafe\"`            | `cafe`, `café`   |
       | `nocase:noww:"…\café\"`            | `cafe`, `café`   |
       | `nocase:noww:"…\CAFE\"`            | `cafe`, `café`   |
       | `diacritics:nocase:noww:"…\cafe\"` | `cafe`           |
       | `diacritics:nocase:noww:"…\café\"` | `café`           |
       | `diacritics:nocase:noww:"…\CAFE\"` | `cafe`           |
       | `nocase:noww:"…\Masse\"`           | `Masse`          |

       Gemini's "verified working" (its finding 3) misses accents. Case (`CAFE`) and a longer name (`cafe2`) behaved here as it reports; whole words and `|` were not re-run. The scope `Masse` returned `Masse` alone in both forms.
     - **Date words** (Gemini 3), on Tuesday 2026-12-08, with files modified 0, 1, 2, 6, 8, 13, 20, 40 and 400 days before:

       | Form (`dm:`)                             | Ages returned     | Meaning in 1.4.1            |
       | ---------------------------------------- | ----------------- | --------------------------- |
       | `today`                                  | 0                 | Today                       |
       | `yesterday`                              | 1                 | Yesterday                   |
       | `thisweek`                               | 0, 1, 2           | This calendar week          |
       | `lastweek`, `pastweek`, `prevweek`       | 6, 8              | The previous calendar week  |
       | `last7days`, `past7days`                 | 0, 1, 2, 6        | The last 7 days             |
       | `last2weeks`, `past2weeks`, `last14days` | 0, 1, 2, 6, 8, 13 | The last 14 days            |
       | `thismonth`                              | 0, 1, 2, 6        | This calendar month         |
       | `lastmonth`, `pastmonth`                 | 8, 13, 20         | The previous calendar month |
       | `thisyear`                               | 0 to 40           | This calendar year          |
       | `lastyear`                               | 400               | The previous calendar year  |

       `last`, `past` and `prev` are one word in 1.4.1: before a unit alone it is the previous calendar unit, before a number the running period. The ages fit a week from Sunday on this machine. The Initial Design's note that `last2weeks` is two calendar weeks does not hold on 1.4.1, and its footer example `pastweek` is the previous week, not the last 7 days. The written forms `2026-12`, `2026`, `<2026`, `>=2026-12-01` and `2026-11-01..2026-11-30` returned the files of their periods.
     - **Paging** (Astra 5): 1,001 matches in pages of 1,000 gave (total, count, offset) of (1001, 1000, 0), (1001, 1, 1000) and (1001, 0, 2000). A short last page is normal.
     - **An unpaired surrogate** (Astra 2): the reply held both names, `legal-two.uzq` and one with a lone U+D800; `parse_reply` raised `ProtocolError: Malformed Everything reply.` and returned no row of the page. The application already keeps such names: the folder listing decodes with `surrogatepass` ([listing.py](../src/main/resources/base/Plugins/Core/core/fs/local/windows/listing.py#L33)), and the `fd` and `rg` generators skip and count a name their tool cannot print exactly.
     - **The six filter words** (Gemini 1): `audio:`, `zip:`, `doc:`, `exe:`, `pic:` and `video:` each returned nothing beside `a.mp3`, `a.zip`, `a.docx`, `a.exe`, `a.jpg` and `a.mp4`; `ext:jpg;png` returned `a.jpg`. **A correction to the proposed fix**: a `Filters.csv` defining the six macros changed nothing, neither beside `Everything.ini` nor beside a copy of `Everything.exe`. Whether another format or place would load is not established, so the design cannot rely on it.
  2. **Reproduced on the host**, a view with the root `''` through today's code:
     - `_place('file://', 'file://')` is `''`, the root (Gemini 2). A record with a lower-case drive (`file://c:/…`) places as `c:\…`: the design's upper-cased drive letters are needed.
     - UNC rows stay after the application deletes their file or their folder (Gemini 2).
     - An unrelated move, `D:\other\u` to `D:\other\v`, costs one existence read; when `v` is gone by then, the whole result turns "Changed since the search" (Astra 3).
     - For `rg` (Gemini 2): a process cannot start with `cwd=''` (WinError 123), `_outermost(['C:\\', 'C:\\Users'])` gives `['C:']`, `_relative` refuses an absolute path and `os.path.relpath(r'D:\docs', '')` answers from the current folder.
     - `instance.contains('D:\\Maße', 'D:\\Masse\\file')` is true (Astra 1): a defect of the shipped plug-in, where `normalize_folders` also keeps only one of two such folders (read). With `ntpath.normcase` in place of `casefold` it is false.
     - The cursor's jump by typing matches display names (`Listing._first_with_prefix`, read): on a My Computer result the whole path, so typing `z` does not reach `z.txt` (Astra 4).
  3. **Not re-run**: a drive root as the scope (Gemini 3), the listed size before `rg` (Astra 6) and the sort of an empty listing (Astra 4). Stop in the IPC client (Gemini 4, Astra 5) was read, not run: the loop in `_execute` ends only by its reply, its deadline or a newer request.
  4. **Points of this review**:
     - **My Computer covers only the Everything database here** (the operator's observation). A file moved to a folder outside the database is still on the computer, and no rerun finds it. Astra 3 keeps such a row ("for a genuine My Computer search, a move across folders can retarget it"); that holds only inside the database.
     - **No UNC path can arrive**: `normalize_folder` accepts drive-letter folders only. The UNC support that the Initial Design and Gemini 2 ask of the follower has no source in this task.
     - **A result of `rg` on these items keeps the root and may hold 1,000,000 lines** (`MAX_ROWS`), not 10,000. Astra 4's sort key in Python fits an Everything result, not that one.
     - **Astra 6 is not specific to Everything**: a result of `fd` hands its listed sizes to `rg` the same way today, and `MAX_FILE_BYTES` guards speed, not data.
- **Operator Decisions** (2026-12-08, in the session of this review; also under [Task & Guidelines](#task--guidelines)):
  1. **The Type row writes `ext:` lists** ("Accepted."). The six filter words leave the sheet, completion and F1 while the engine is 1.4. Typed by hand they still go to Everything as typed, and find nothing.
  2. **A row is in the result only while its file is inside the folders that were searched** ("I am also OK with your plan"): the folders of the Everything database, or the chosen folder within them. It is the rule of a result of `fd`, and the result agrees with a rerun about where its files are. With `D:\Docs` and `D:\Projects` in the database and `E:\Backup` outside it:

     | The search covered      | The application moves `report.pdf` to | The row                    |
     | ----------------------- | ------------------------------------- | -------------------------- |
     | The Everything database | `D:\Projects`                         | Stays, shows `D:\Projects` |
     | The Everything database | `E:\Backup`                           | Leaves                     |
     | The folder `D:\Docs`    | `D:\Docs\Old`                         | Stays, shows `D:\Docs\Old` |
     | The folder `D:\Docs`    | `D:\Projects` or `E:\Backup`          | Leaves                     |

     As in a result of `fd`, a renamed file keeps its row even when its new name no longer matches the query; Ctrl+R reruns.
  3. **The name My Computer stays** for the scope, the header and Go Up ("Keep the "My Computer" naming."): Go Up from `My Computer › es report` shows My Computer, and the root will serve other contexts.
  4. **Two texts name the Everything database** ("Great. Implement."): the scope menu's entry, `My Computer (3 folders of the Everything database)`, and the empty line's placeholder, `Find in the Everything database (Enter: every item)`. The result's status carries no such note.
- **Recommendations**, for the Final Design:
  1. **The searched folders** (decision 2): a result keeps the folders its run searched: the database's folders as the run read them, or the one chosen folder. One check, "inside one of them", by whole path parts under `ntpath.normcase`, serves twice: on each row of a reply before it is added (a row outside is dropped and counted, never shown) and on each row the application moved (outside, it leaves). A searched folder that is itself renamed or moved needs no rule of its own: its rows fall outside and leave, as a rerun would show. This replaces Astra 3's separate scope; the root stays My Computer for every result. `instance.contains` takes the same comparison.
  2. **The scope term** (Astra 1, Gemini 3): `diacritics:nocase:noww:"<folder>\"`, with exactly one `\` at its end (`"D:\"` for a drive root), and no fallback to a bare quoted path. Tests assert the exact paths returned for the sibling folders above.
  3. **My Computer in the host** (Gemini 2 and 6, Astra 3):
     - Drive-letter paths only: a UNC path is refused where rows are added, and a path without a name part (a drive root) is not a row. `_Edits` then needs no UNC rule.
     - `_place` answers `None` for a scheme's own URL before anything else; drive letters compare upper-cased.
     - A move is checked on disk only when it concerns a row: its path, a folder above it or its destination. Unrelated moves cost no read and cannot turn the result "Changed since the search".
     - One helper answers "the folder of this location, or none" for the strip, `fd`, Flat view, the restored location and the status bar, in place of tests of `root is not None`.
     - `rg` on absolute items runs without a working folder, and `_outermost` keeps a drive root's `\`.
  4. **Names** (Astra 2): `parse_reply` decodes with `surrogatepass`, keeping its length, terminator and NUL checks. An operand `rg` cannot take is skipped and counted, not a failed batch.
  5. **Requests** (Gemini 4, Astra 5): a view's request carries its own cancel, which wakes the IPC thread; the send is bounded at 500 ms, apart from the 60 s deadline; the dialog alone keeps `_latest`. Paging advances by the rows returned and ends at a count of 0, at the total or at 10,000 rows. A later page that fails ends the run with its rows and its error, never `complete`. For a page the index shifted the Initial Design's rule stays: a repeated row is dropped by its key.
  6. **The sheet** (Gemini 5, Astra): a field changes only a plain term at the top level: not after `!`, not inside `< >` and not in a line with a top-level `|`. Otherwise it appends its term. Exclude owns bare `!word` only.
  7. **The sheet's texts**: the Type row writes `ext:` lists from one table in the plug-in (decision 1). The date footers read `today`, `yesterday`, `thisweek`, `lastweek` (the previous week), `last7days`, `last2weeks` (the last 14 days), `thismonth`, `lastmonth`, `2026-12`, `<2026` and `a..b`, without `pastweek`. The mockup [FindFiles003.html](FindFiles003.html) still shows `doc: pic:` in its Type row.
  8. **Columns** (Astra 4, Gemini 6): the column keys are set when the view is created and are the same on its first, empty listing; the optional columns are kept on the Step. Folder sorts by the folder, then the name, natively: a result of `rg` on these items may hold 1,000,000 lines. The jump by typing reads the Name column on a My Computer result. The Filter Bar's whole path is documented.
  9. **The hint** (decision 4): the two texts, with the count of the database's folders ("1 folder"). The scope button still reads `in My Computer`: its text is cut from the entry's label today (`_scope_text`), so this scope needs its own short text. [search.md](../docs/search.md) says once that My Computer means the folders of the Everything database in this mode, and that a file moved out of them leaves the result.
  10. **Not adopted**: a `Filters.csv` (Gemini 1); reading sizes again before `rg` (Astra 6); a folder as the root of a folder-scoped result, considered in the session and dropped for one root and one look.
  11. **Order**: My Computer in the host first, proven with a fake generator and the follower's tests; then the generator, the strip's mode and the sheet. Most findings of the three reviews are in the first part.
- **Answers to the design questions**: (1) Yes: Go Up shows My Computer or the folder (decision 3). (2) Yes, with the columns kept on the Step. (3) Yes, documented. (4) Yes, with recommendation 5. (5) The `diacritics:` form of recommendation 2.
- **Validation**: Two disposable session probes, `ff003_live.py` and `ff003_host.py`, run with the project's Python and `build._test_environment()`. The live one started the bundled `Everything.exe` three times as private instances with unique names, on a fixture and state in the system TEMP; it checked that each instance was gone and removed the folder. No operator index or settings were used. No application code changed and no unit tests were run.

  ```powershell
  python -B -c "import build, subprocess, sys; env = build._test_environment(); env['PYTHONUTF8'] = '1'; sys.exit(subprocess.call([sys.executable, '-B', '-X', 'utf8', r'$p'], env=env))"
  git --no-pager diff --check -- Plan\FindFiles003.md
  ```

  `$p` is the path to a session probe.

### Final Design - Claude Fable 5.2

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Fable 5.2
- Effort: Extra High
- Context Window: 1M

The operator asked this session to implement ("I meant implement the feature"). This is the Initial Design with the three reviews and the operator's decisions applied; where it is silent, the Initial Design holds.

- **Consolidated Design**:
  - **My Computer, a view's root** (`views.MY_COMPUTER`, `''`):
    - **Rows**: a label is an absolute drive-letter path with an upper-case drive letter. A UNC path or a path without a name part (a drive root) is refused where rows are added.
    - **Targets**: unchanged; a label with a drive already takes the full path.
    - **Following**: `_place` answers `None` for a scheme's own URL first; below My Computer a file URL on a drive is its path, with the drive letter upper-cased, and any other URL is `None`. `convert` checks no move on disk for such a view; `follow` checks the final destination of the moves that moved or displaced one of its rows, so an unrelated move costs no read and cannot make the result stale.
    - **The searched folders**: a run declares them (`Sink.within`): the database's folders as the run read them, or the chosen folder. A row the application moved outside them leaves. The same check admits rows of a reply. Compared by path prefix under `ntpath.normcase`.
    - **Items for a later step**: `items_of` keeps the labels absolute.
    - **No folder**: `root_folder` answers `drives://`, which `describe` names "My Computer"; the status bar shows no free space; Find files (`fd`), Flat view and the strip's folder scope are not offered there.
  - **Columns of file rows below My Computer**: **Name** (`FileName`), **Folder**, Size and Modified, then the optional **Created** and **Attributes**.
    - Name and Folder read the provider columns `file_name` and `folder`, which the Sink fills and `_rebuilt` updates for a retargeted row. Both sort natively as any provider column, in natural order with ties in the label's order: a folder's rows stay together, by name. Created reads the provider column `created`; Attributes reads the listing's attributes and sorts in Python (an Everything result holds at most 10,000 rows).
    - A view's provider columns are set when it is created, so its first, empty listing has them.
    - A result of lines keeps Name (the path), Line and Text, as today: no second copy of each path for up to 1,000,000 lines, and the grouping of a file's lines is unchanged.
    - The cursor's jump by typing reads `file_name` where a listing has it. The Filter Bar matches the whole path.
  - **`Sink.add_entries(paths, is_dir, sizes, mtimes_ns, attributes, created_ns=None)`**: rows with their metadata; no `os.stat` and no scan for them.
  - **The generator** (`everything_search/generator.py`, kind `everything`):
    - **Query**: the line as typed with the four search flags. A folder scope puts `diacritics:nocase:noww:"<folder>\"` before it, with exactly one `\` at its end; with Regex on it sends that term and `regex:"<line>"` without the flag, and refuses a line holding `"`.
    - **Paging**: pages of 1,000, sorted by path, advancing by the rows returned, until a page is empty, the total is reached or 10,000 rows; more say `limited`, "10,000 of 52,310". A page that fails ends the run as an error with the rows it has. A changed instance or configuration between pages is an error.
    - **Rows**: `add_entries`; a folder's size is unknown; a row outside the searched folders is dropped and counted as skipped.
    - **Readiness and Stop**: it waits for `ready` in slices of 50 ms; a request ends by its reply, its 60 s deadline or its run's Stop.
  - **IPC**: `encode_query` takes an offset, search flags and request flags; `parse_reply` checks them and reads the fields the flags ask for, decoding paths with `surrogatepass`. A view's request carries a cancel that wakes the IPC thread and neither supersedes nor is superseded; the send is bounded at 500 ms. The dialog keeps `_latest`, its 500 ms and the highlighted path.
  - **Settings**: `Everything.json` gains `columns`, a list of `created` and `attributes`; `created` sets `index_date_created`, which restarts and reindexes once. `contains` compares under `ntpath.normcase`.
  - **The strip's third mode** (`search_query.EVERYTHING`):
    - `Ctrl+E` and every alias open it; in the strip `Ctrl+E` switches to it. The kind button reads `Everything ▾`.
    - **Line two**: **Aa** (`Alt+C`), **ww** (`Alt+W`), **path** (`Alt+P`) and **.\*** (`Alt+R`), then the scope.
    - **Scopes**: **My Computer** (the default), **The folder** and **The other pane's folder**, the last two inside the database only. The menu's entry reads `My Computer (3 folders of the Everything database)`; the button reads `in My Computer`. A local folder outside the database shows disabled, "(not indexed)", with "Add *folder* to the Everything database…" and "Find in *folder* with fd (Shift+F7)".
    - **Placeholder**: `Find in the Everything database (Enter: every item)`.
    - **A new chain**: a result's parent is `drives://` or the scope's folder, never a view. A scope that changes the parent replaces the pending view.
    - **Chips, completion and F1** from one table of Everything's functions in `search_query`, beside the tokens of the other modes. With Regex on there are no chips.
  - **The options sheet**, layout B: the rows of the Initial Design's table, with these changes:
    - **Type** writes `ext:` lists (operator); it is a preset of Extensions, and shows the type whose list the line holds.
    - A field changes only a plain term at the top level: not after `!`, not inside `< >` and not in a line with a top-level `|`; otherwise it appends its term. Exclude owns bare `!word` only.
    - The date footers follow the review's table: `lastweek` is the previous week, `last7days` and `last2weeks` are running periods.
  - **Search files (`rg`) on My Computer items**: no working folder; a reported path must be absolute; a walk without items is refused. An operand that cannot be passed is skipped and counted.
  - **Commands**: `search_file_by_everything` opens the strip mode with its aliases. `search_file_by_everything_demo`, **Find files (Everything) (UI Demo)**, is the dialog, without a key. `add_folder_to_everything_database` takes an optional folder.
- **Review Decisions**:
  - **Accepted**: every recommendation of [Review - Claude Fable 5.2](#review---claude-fable-52), with the operator's four decisions. From Gemini 4 Neon: 2 (in the form above), 3, 4, 5 and 6 (columns on the Step; Step options hold `columns`). From GPT-6.2 Astra: 1, 2, 3 (as the searched folders), 4 and 5.
  - **Not adopted**: a `Filters.csv` (Gemini 1); UNC support in `_Edits` (Gemini 2: no source); reading sizes again before `rg` (Astra 6); Name and Folder columns for a result of lines (Gemini 6: it keeps today's columns); a drive root as a row (Gemini 6).
  - **Changed here**:
    - Folder sorts by a stored provider column, not a new native key: the existing native sort does it, and no Rust toolchain is on `PATH` (AGENTS.md: ask before using one).
    - The table of Everything's functions and the `ext:` lists live in the host's `search_query`, beside the strip's other syntax, not in the plug-in.
    - No status line "Starting Everything…" in the view: a status bar message says it, as the plug-in's other notices.
- **Implementation Steps**:
  1. The host: My Computer (`views.py`), the columns and their registration, the jump by typing; unit tests with a fake generator.
  2. `rg` on absolute items, with its tests.
  3. IPC and settings, with their tests.
  4. The generator and the commands, with their tests.
  5. The strip's mode, the functions' table and the sheet, with Qt tests on a fake generator.
  6. The documentation, the README and the CHANGELOG.
  7. The live smoke on the bundled Everything, and the performance workload.
- **Validation Plan**: with `build._test_environment()`:
  - `python -m unittest fman_unittest.test_views fman_unittest.test_everything fman_unittest.test_search_query` and the SearchFiles and FindFiles generator tests.
  - `python -m unittest fman_integrationtest.test_qt.SearchStripIT fman_integrationtest.test_qt.EverythingIT`.
  - `python -m fman_integrationtest.everything_smoke` (live, bundled `Everything.exe`).
  - `python build.py doc` for the documentation.

## Implementation

### Implementer - Claude Fable 5.2

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Fable 5.2
- Effort: Extra High
- Context Window: 1M

- **Changes**:
  - **My Computer, a view's root** ([views.py](../src/main/python/fman/impl/views.py)): `MY_COMPUTER` (`''`) and `COMPUTER_URL` (`drives://`); `computer_label` (a drive-letter path with an upper-case drive; UNC paths, relative paths and drive roots are refused); `Sink.add_entries` and `Sink.within`, with the provider columns `file_name`, `folder` and `created`; `searched_prefixes` and `is_inside` (under `ntpath.normcase`; the folder itself counts); `_place`, `convert` and `follow(..., within, exists)` as the Final Design says; `items_of` keeps absolute labels; `root_folder` answers `drives://` and `describe` names it "My Computer"; the columns `FileName`, `Folder`, `Created` and `Attributes`, registered in [builtin.py](../src/main/python/fman/impl/plugins/builtin.py).
  - **The pane**: the cursor's jump by typing reads `file_name` ([listing.py](../src/main/python/fman/impl/model/listing.py)); a result below My Computer gives Name 30% of the pane's width and Folder the room ([resize_cols_to_contents.py](../src/main/python/fman/impl/view/resize_cols_to_contents.py), [widgets.py](../src/main/python/fman/impl/widgets.py)).
  - **Search files (`rg`) on absolute items** ([generator.py](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py)): no working folder, the drive root for a hit, a walk without items refused, an operand that cannot be passed skipped and counted.
  - **IPC and settings** ([ipc.py](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py), [instance.py](../src/main/resources/base/Plugins/Everything/everything_search/instance.py)): the offset, the search flags and the request flags of a request; `surrogatepass`; a view's request with its own cancel, a send bounded at 500 ms and a deadline of 60 s; `Hit.created_ns` and `Hit.attributes`; `Settings.columns`, `index_date_created`; `contains` under `ntpath.normcase`.
  - **The generator** ([generator.py](../src/main/resources/base/Plugins/Everything/everything_search/generator.py), new) and **the commands** ([__init__.py](../src/main/resources/base/Plugins/Everything/everything_search/__init__.py)): `query_text`, pages of 1,000 up to 10,000 rows, the searched folders, readiness in slices of 50 ms; `search_file_by_everything` opens the strip, `search_file_by_everything_demo` is the dialog, `add_folder_to_everything_database` takes a folder.
  - **The strip's third mode and its sheet** ([search_strip.py](../src/main/python/fman/impl/view/search_strip.py), [search_query.py](../src/main/python/fman/impl/search_query.py), [styles.qss](../src/main/resources/base/styles.qss)): the four flag buttons with their Alt keys, the scopes with the hint in the menu's entry, the "(not indexed)" entries, the placeholder, a new chain per result, chips, completion and F1 from `FUNCTIONS`; the sheet of layout B with its footers, `EVERYTHING_TYPES` as `ext:` lists and the rules of `everything_set` for a line the user grouped.
  - **Documentation**: [search.md](../docs/search.md#find-files-everything) (the new section, the strip's parts and keys), [tools.md](../docs/tools.md#everything-search), [ui-demos.md](../docs/plugins/ui-demos.md), [shortcuts.md](../docs/shortcuts.md), [configuration.md](../docs/configuration.md), [features.md](../docs/features.md), [index.md](../docs/index.md), the [plug-in's README](../src/main/resources/base/Plugins/Everything/README.md), [README.md](../README.md), [PlugIn.md](../PlugIn.md) (the bundled-host exception) and [CHANGELOG.md](../CHANGELOG.md). The screenshot script's `everything-search` capture now runs through the strip: the two examples and the options sheet (`royifilemanager-everything-options.png`, new).
  - **Tests**: `test_views` (My Computer, `ComputerFollowTest`), `test_search_files` (absolute items, an operand that cannot be passed), `test_everything` (view requests, settings, `EverythingGeneratorTest`, the commands), `test_search_query` (`EverythingLineTest`), `SearchStripIT` (five Everything tests on a stand-in generator, and the result published whole before its run ended) and the live `everything_smoke` (`view_checks`).
  - **Performance harness** ([generated_views.py](../src/performancetest/python/fman_performancetest/generated_views.py), [catalog.yaml](../src/performancetest/catalog.yaml), suite revision 20): the workload `view.everything`, with its dispatch, its catalog check, its report name and its section in the harness's README.
  - **Found while implementing, and fixed**:
    1. **A finished result refused as "still running"**. A pane keeps the listing it shows when a reload brings an equal one (R03 of [FSPaneArch002](../Done/FSPaneArch002.md)). A run whose last publication already held every row therefore leaves the pane showing another object than the view's final listing, and the strip's `Home.complete` and `_finished_home` compared by identity: Search files (`rg`) on such a result's items was refused as "This search is still running", for good. It could happen to a result of `fd` since 0.26 (its last rows found well before the walk ends); Everything makes it common, as the first search of a session waits for the process and publishes as soon as its rows arrive. `views.is_shown(view, listing)` compares by identity, then by equality, which runs only when the objects differ and the run has ended (about 11 ms for 200,000 rows by R03's measurement, once per strip). The documentation capture hit it first: it timed out on each first run after a pause, 3 of 3, and passes since.
    2. **The flag buttons were outside the strip's Tab round**: added, with a check in the flags test.
    3. **The functions offered**: on the bundled 1.4.1, over its interface, `dcdupe:` and `attribdupe:` find nothing, so they are not offered; `depth:` counts levels below the database folder, `root:` finds the database folders themselves and `rc:` only the changes Everything saw while it ran. Their meanings in `FUNCTIONS` say so. A wildcard makes a word the whole name (`*.pdf` ends in `.pdf`; `report*2026` finds nothing in `report 2026.txt`), which the documentation says.
    4. **An Alt key in a text field of the sheet typed its letter**. Windows delivers Alt+R as the key R with Alt and the text `r` (checked with a window message and the Alt key marked down, not a synthetic Qt event), and a `QLineEdit` types it: in Extensions it wrote `ext:r` instead of switching Regex. The sheet of `fd` and `rg` did the same since 0.26 (Alt+H in Modified wrote `mod:h`). The sheet now takes the strip's Alt keys before its fields (`OptionsSheet.eventFilter`), in both sheets; the two sheet tests press the key at the focused text field and failed before.
- **Deviations**:
  - **The performance workload sits in `full_tests`**, beside `view.fd.follow`: `view.everything` runs with `--full` or `--test view.everything`, not in the regular suite, whose rows and history stay as they are.
  - **A narrow pane**: below 620 px the sheet hides what each field writes (the footer still names it for the focused field); layout B has no narrow form.
  - **Column widths**: a result below My Computer gives Name 30% of the pane and Folder the rest, as a result of lines does for Name and Text. Not in the design.
  - **The documentation's examples** moved from Tools to Search and Find, beside the syntax; Tools keeps the setup and the folder manager.
  - **Fixes outside the plan**: `views.is_shown` and the sheet's Alt keys (above) also change `fd` and `rg`.
- **Validation Results** (each with `build._test_environment()`, as `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q', ...],env=build._test_environment()))"`):
  - `fman_unittest.test_views fman_unittest.test_everything fman_unittest.test_search_query fman_unittest.test_search_files fman_unittest.test_find_files fman_unittest.test_listing fman_unittest.impl.view.test_resize_cols_to_contents`: 282 tests, OK.
  - `fman_integrationtest.test_qt.SearchStripIT fman_integrationtest.test_qt.EverythingIT fman_integrationtest.test_qt.EverythingFoldersIT fman_integrationtest.test_qt.SnapshotFilterBarIT fman_integrationtest.test_qt.UniformRowHeightsIT`: 91 tests, OK. The new `test_a_result_published_whole_before_its_run_ended_is_searched_as_finished` failed before `is_shown`.
  - `core.tests.commands.test___init__ fman_unittest.impl.test_status_bar`: 193 tests, OK.
  - `python -X faulthandler -u -m fman_integrationtest.everything_smoke` (live, the bundled `Everything.exe` as a private instance): three PASS lines, "Warm IPC: 30 queries, median 0.132 ms; a view of 2,500 rows in 16 ms"; no `Everything.exe` left running.
  - `python build.py test-docs`: 8 tests, OK. `python build.py doc`: built, exit 0; the new anchors resolve in the built pages.
  - The `everything-search` capture, run as the script's child into a temporary folder: its three images, on the offscreen and the Windows platform.
  - `git --no-pager diff --check`: clean.
  - **The gates**: `python src/performancetest/run.py suite --test view.everything` (the new workload: the plug-in's generator on a stand-in for Everything, 10,000 rows in pages of 1,000, 2 ms a page; three fresh processes; passed):

    | Gate                                                 | Target   | Measured    |
    | ---------------------------------------------------- | -------- | ----------- |
    | Everything's first reply to the first rows on screen | ≤ 100 ms | 61–64 ms    |
    | Longest UI pause while the pages arrive              | ≤ 17 ms  | 7.6–12.5 ms |
    | Esc to a stopped search, while a page is awaited     | ≤ 100 ms | 49–50 ms    |

    Enter to all 10,000 rows on screen took 73–86 ms. The workload keeps its window in front and fails when its heartbeat's median gap exceeds 2 ms, as `view.fd.follow` does: a session probe without that showed gaps of up to 25.6 ms once Windows had coarsened the timers of its background window, which are the timer's, not pauses.
  - The harness's own checks, as its [README](../src/performancetest/README.md#development-tool-checks) gives them (`python -m unittest discover -s src/performancetest/python -p test_*.py`, offscreen): 138 tests, OK, 1 skipped.
  - **Live checks of the documented lines** (a session probe on a private instance): every line of the tables in [search.md](../docs/search.md#the-everything-line), the four flags and the functions of `FUNCTIONS`.
  - **Not run**: the full `python build.py test`, `freeze` and the frozen `smoke-everything` (not requested).
  - **Not verified**: keys pressed by hand in the real window. The Alt keys of the sheet were checked with a window message that Qt reads as a key press, and by the Qt tests.

### Implementation Review - Gemini 4 Neon

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested
- **Findings**:
  1. **Out-of-range FILETIME crashes Everything searches when `"created"` is enabled (High)**. `_filetime_ns` ([ipc.py](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py)) only filters `0` and `0xffffffffffffffff`, computing `(value - 116444736000000000) * 100`. Unlike `mtimes_ns` (which `_items.build` maps to `None` when outside `i64`), provider extra columns (`created`) require signed 64-bit integers and raise `ValueError: Invalid provider column`. Verified in a probe: a single hit with `FILETIME = 1` (year 1601) or `0x5000000000000000` (year 3000) crashes `Sink.snapshot()` and aborts the search.
  2. **Empty or 0-match `Contents (rg)` Lines views crash when sorted by `Line` or `Text` (High)**. `_empty` and `Sink.snapshot` ([views.py](../src/main/python/fman/impl/views.py)) choose provider columns from `root == MY_COMPUTER` and `self._line_rows` (which stays `False` until `add_line` runs), ignoring `step.rows == LINES`, while `ViewFileSystem.get_default_columns` displays `Name`, `Line` and `Text`. Verified in a probe: an empty, running, errored (`No items to search`) or 0-match Lines view on a My Computer result gets `('file_name', 'folder')` (and on a local folder gets `()`); sorting by `Line` or `Text` raises `KeyError: 'line'` or `KeyError: 'text'`.
  3. **Function completer stays active in Everything mode when Regex is on (Medium)**. `OptionsSheet` disables function fields and `SearchStrip.tokens()` hides chips when `Regex` is enabled, but `_offer_completion()` and `F1` ([search_strip.py](../src/main/python/fman/impl/view/search_strip.py)) do not check `self.state['regex']`. Verified in a Qt probe: with Regex on, typing `ext` (or any function prefix such as `re`, `fi`, `pa`, `dm`, `si`) opens the completer and pressing `Enter` rewrites the query to `'ext:'` instead of running and keeping the search.
  4. **`FlatView` on a My Computer view opens a broken error view instead of alerting (Medium)**. `FindFiles003` changed `views.root_of` to return `MY_COMPUTER` (`''`) rather than raising `ValueError` for My Computer views, but `FlatView.__call__` ([search_names/__init__.py](../src/main/resources/base/Plugins/FindFiles/search_names/__init__.py)) still passes `Input(root)` straight to `open_view()`. Verified in a probe: invoking Flat view from an Everything result shows no alert and navigates into an errored `names` view on `Input('')`.
  5. **Quoted exclusions (`!"my file"`) are split and corrupted when editing Exclude in the Everything sheet (Low)**. `everything_exclusions('!"my file" report')` returns `['my file']` without quotes; editing the Exclude field passes `field.text().split()` to `everything_exclude` ([search_query.py](../src/main/python/fman/impl/search_query.py), [search_strip.py](../src/main/python/fman/impl/view/search_strip.py)), rewriting `!"my file" report` into `'report !my !file !tmp'`.
  6. **Minor hardening (Low, non-blocking)**. `computer_label` ([views.py](../src/main/python/fman/impl/views.py)) accepts `.`/`..` segments (`C:\a\..\b`) and embedded `\0`; rejecting them directly keeps the label invariant self-contained regardless of caller.
  - **What verified cleanly**: the My Computer view pipeline, `follow()` with `within` and `exists`, `is_shown`, `OptionsSheet` layout B and its Alt-key `eventFilter`, `ipc.py` paging/cancellation/`surrogatepass`, live `everything_smoke` against bundled `Everything.exe`, `view.everything` performance harness unit tests and the updated docs (`search.md`, `tools.md`, `shortcuts.md`, `configuration.md`, `PlugIn.md`, `CHANGELOG.md`) all pass cleanly.
- **Required Changes**:
  1. Bound `_filetime_ns` in [ipc.py](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py) to signed 64-bit nanoseconds (`-(1 << 63) <= ns < (1 << 63)`), returning `None` outside that range, with a unit test covering out-of-range `created` FILETIMEs through `Sink.snapshot()`.
  2. Include `rows == LINES` in `provider_columns` / `_empty` and `Sink` ([views.py](../src/main/python/fman/impl/views.py)) so empty and 0-row Lines views (both local and below My Computer) carry `(('line', ()), ('text', ()), ('spans', ()))` and sort cleanly by `Line` and `Text`, with a unit test in `test_views`.
  3. Suppress `_offer_completion()` and `F1` function completion in [search_strip.py](../src/main/python/fman/impl/view/search_strip.py) while `self.kind == EVERYTHING and self.state['regex']`, hide the completer when `regex` is turned on in `set_state()`, and add a Qt regression check in `SearchStripIT`.
  4. Reject `root == MY_COMPUTER` (empty `root`) in `FlatView.__call__` ([search_names/__init__.py](../src/main/resources/base/Plugins/FindFiles/search_names/__init__.py)) with `show_alert` (matching other folder-only commands), with a focused unit test.
  5. Preserve quoted multi-word exclusions in the Everything sheet (either skip space-containing `!` terms in `everything_exclusions`/`everything_exclude` so the sheet leaves them untouched like `< >`/`|`, or preserve quotes when reading and writing the Exclude field), with a unit test in `test_search_query`.
- **Validation Run**:
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_everything','fman_unittest.test_search_query','fman_unittest.test_search_files','fman_unittest.test_find_files','fman_unittest.test_listing','fman_unittest.impl.view.test_resize_cols_to_contents'],env=build._test_environment()))"`: 282 tests, OK.
  - `python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'SearchStripIT',q+'EverythingIT',q+'EverythingFoldersIT'],env=build._test_environment()))"`: 37 tests, OK.
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-X','faulthandler','-u','-m','fman_integrationtest.everything_smoke'],env=build._test_environment()))"`: all 3 PASS lines (2,500 rows in 15 ms; warm IPC median 0.173 ms; clean shutdown).
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','discover','-s','src\\performancetest\\python','-t','src\\performancetest\\python','-q'],env=build._test_environment()))"`: 138 tests, OK (1 skipped).
  - `python build.py doc`: OK (exit 0).
  - `python build.py test-docs`: 8 tests, OK.
  - Targeted Python and Qt probes reproducing Findings 1 through 6 and confirming empty `('line', 'text', 'spans')` listings sort cleanly.

### Implementation Review - GPT-6.2 Astra

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested. The bundled engine passes the live smoke and the strip meets the three measured responsiveness gates. **Do not release the actionable rows yet:** for a real, legal NTFS name the index showed one file but Core prepared permanent Delete against its neighbour. This is a path-spelling issue, not a reason to require file IDs.
- **Findings**, in addition to the preceding implementation review:
  1. **Release blocker — a displayed row can act on a different file without either file changing.** A private NTFS fixture held `paired.txt` (5 bytes) and `paired.txt.` (18 bytes). The live index, [generator](../src/main/resources/base/Plugins/Everything/everything_search/generator.py) and pane listing returned both exact spellings and sizes. Selecting **only the dotted row** passed [the fresh kind check](../src/main/python/fman/impl/views.py#L1842) with no problem. Both that check and the unexecuted [Core Delete task](../src/main/resources/base/Plugins/Core/core/fs/local/__init__.py#L284) addressed the **5-byte file**, not the 18-byte file: ordinary Win32 paths strip the trailing dot. Both files existed throughout; the probe inspected task preparation and did **not** execute Delete. For this release, reject and count paths the host and shell cannot address exactly, including trailing periods or spaces in components, before publishing them as actionable rows; apply the same rule to journal retargets. Supporting such rows instead requires exact paths through *every* consumer, including drag, clipboard and destructive commands, not just an exact preflight stat. Add the paired-name test.
  2. **High — two newly supported database roots still share one manager row key.** Settings correctly retained the distinct siblings `Masse` and `Maße`. [The folder manager](../src/main/resources/base/Plugins/Everything/everything_search/__init__.py#L33) still hashes `casefold()`; enumeration raised `ValueError('Duplicate directory entry name')`. Worse, decoding that same key with `folder_path()` returned the first root, while the Open/Remove row resolver returned the second. Use the same Windows comparison as the settings, with a lossless string encoding, for every producer and consumer of that key. Test listing and resolving **both** rows, not just `contains()`.
  3. **High — the `Everything → rg` chain loses both selected items and the parent's search boundary.** These are two separately reproduced failures:
     - Select the distinct indexed NTFS directories `K` and `K` (U+212A). Each contained `only.qqq`, each file held the same search term and both folder paths reached [the Contents generator](../src/main/resources/base/Plugins/SearchFiles/search_contents/generator.py#L100). Bundled `rg` returned only `K\only.qqq`; the pane said `complete` with no skips. `_outermost` and explicit-file pruning lower-case the paths and discard an operand before `rg` runs. Prune only proven descendants using exact component spelling, as Core does.
     - Search a real indexed file, then search its contents as both Files and Lines. After a successful move and journal report to a folder outside the index, the Everything parent correctly became empty. **Both children retained the outside path** with no stale indication: their `within` was empty. Carry the parent's captured folder limits with the item input on first run and recapture. Apply them when [following a move](../src/main/python/fman/impl/views.py#L1160) without preventing legitimate moves between two covered folders.
  4. **Medium — sheet edits accumulate contradictory terms and cannot be undone through the field.** With the actual focused Extensions field on `alpha | beta`, three keystrokes, `pdf`, produced `alpha | beta ext:p ext:pd ext:pdf`; clearing the field left all three terms. [The editor](../src/main/python/fman/impl/view/search_strip.py#L717) reprocesses its previous output on every keystroke, while [the writer](../src/main/python/fman/impl/search_query.py#L416) intentionally refuses to edit any term in a top-level disjunction. Preserve the user's expression but track the term the sheet itself appended, or commit a field edit atomically. Verify typing, replacing and clearing in a real field; a one-shot `setText('pdf')` misses this bug.
  5. **Medium — the raw query and completion cursor don't round-trip.** [The strip](../src/main/python/fman/impl/view/search_strip.py#L1299) sent the regex ` foo ` as `foo`. The bundled engine matched only `with foo space.xyz` for the former but also `foo.xyz` for the latter. Preserve the raw Everything line in the request, step and history; use a separate predicate for an idle/empty preview. Also, with `😀 ext` and the cursor at the end, Qt reported position 6 for a Python string of length 5 and [completion](../src/main/python/fman/impl/view/search_strip.py#L1694) raised `IndexError`. Convert between Qt UTF-16 offsets and Python string indices for completion, replacement and chip ranges.
  6. **Medium — closing the plug-in strands queued view requests.** With the real [IPC client](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py#L299), one held dispatch and a second pane queued, closing the client ended its worker but left the second future pending. It returned “Everything did not answer in time” about **663 ms** after close with a **650 ms test deadline**; the production view deadline is 60 s. Wake/fail pending requests on close or worker failure and check closure while a caller is waiting. Test both panes without relying on Everything answering first.
  7. **Medium — a plug-in column name now changes generic pane behavior.** [Prefix lookup](../src/main/python/fman/impl/model/listing.py#L298) treats *any* `file_name` provider column as the displayed Name. A valid non-view listing with entry `zipped.txt` and `file_name = None` raised `AttributeError` while looking up `z`; before this change the native lookup used the displayed name. Select the basename rule using the actual host Name column or explicit view schema, not a provider-owned key. Use the same rule when the [Qt commit checks the current cursor](../src/main/python/fman/impl/view/__init__.py#L290).
  8. **Low — the limit note reports wire rows as visible rows.** A two-page fixture with a duplicate and one rejected path produced `1 items · limited · 3 of 4 · 1 items skipped`. Keep advancing by raw hits, but construct the user-facing numerator from accepted unique rows, not [the paging offset](../src/main/resources/base/Plugins/Everything/everything_search/generator.py#L120).
- **Required changes**: Block ambiguous action targets first. Add focused regression cases for the two path comparisons and for the chained follower before signing off on file operations. Fix the query editor, shutdown and provider isolation at their respective boundaries. Keep the approved static-result policy; none of these fixes requires polling, a new parser or a Rust port.
- **Validation results**: 282 focused unit tests and 37 Qt integration tests passed. The repository's live smoke passed with a disposable report directory: 2,500 rows in **16 ms**, warm IPC median **0.141 ms**, private instance shut down cleanly. The separate `view.everything` workload (run `e64626ee`, three fresh processes, stand-in IPC) measured **61.42–62.68 ms** from first reply to first completed paint, **7.48–12.38 ms** worst heartbeat and **43.11–47.62 ms** from Esc to stopped. These pass 100/17/100 ms respectively; they do not measure queued-client shutdown or establish a real-engine worst-case bound.

  Commands from the repository root (`$p` is the accompanying `everything_impl_review.py` session probe):

  ```powershell
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_everything','fman_unittest.test_search_query','fman_unittest.test_search_files','fman_unittest.test_find_files','fman_unittest.test_listing','fman_unittest.impl.view.test_resize_cols_to_contents'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'SearchStripIT',q+'EverythingIT',q+'EverythingFoldersIT'],env=build._test_environment()))"
  python src\performancetest\run.py suite --test view.everything --repeat 3 --results target\performance\runs --note 'Astra FindFiles003 implementation review'
  python -B $p
  python -B $p qt
  python -B $p shutdown
  python -B $p smoke
  git --no-pager diff --check -- Plan\FindFiles003.md
  ```

  No production files were changed. The full suite, freeze and packaged smoke were not run.

## Final Implementation

- Date: 2026_12_08
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Final Summary**: the operator asked to fix every finding of the two implementation reviews ("OK, Fix all."), and one more of this summary's: Enter in this mode. Each fix has a test that fails without it.
  - **Gemini 4 Neon**:
    1. **Creation dates** ([ipc.py](../src/main/resources/base/Plugins/Everything/everything_search/ipc.py) `_filetime_ns`): a FILETIME outside 64-bit nanoseconds (1677 to 2262) is unknown, as a date modified is; such a date no longer fails the search.
    2. **An empty result of lines** ([views.py](../src/main/python/fman/impl/views.py)): a view whose step makes lines has the columns `line`, `text` and `spans` from its first, empty listing on (`provider_columns(root, options, lines)`, `Sink(lines=)`, `Run.generate(..., lines)`), so one that finds nothing sorts by Line and Text. This failed since 0.26 below a folder too.
    3. **Completion with Regex on** ([search_strip.py](../src/main/python/fman/impl/view/search_strip.py)): nothing is offered, F1 lists nothing and switching Regex on hides the list (`_one_expression`).
    4. **Flat view on a My Computer result** ([search_names](../src/main/resources/base/Plugins/FindFiles/search_names/__init__.py)): an alert; it opened an error result.
    5. **Quoted exclusions** ([search_query.py](../src/main/python/fman/impl/search_query.py) `_exclusions`): the Exclude field owns unquoted `!word` terms only; `!"my file"` stays as typed.
    6. **Labels below My Computer** (`computer_label`): a NUL is refused, and so is a `.` or `..` part.
  - **GPT-6.2 Astra**:
    1. **Names Windows cannot address**: a part ending with a dot or a space (`paired.txt.` reaches `paired.txt` through an ordinary path; checked here on NTFS) is refused by `computer_label` and skipped by the generator, counted as skipped; the journal places such a path nowhere (`_place`), so a row moved there leaves. Folder panes and `fd` results have the same flaw since before 0.27.0; it is a [TODO](../TODO.md) entry, not this task's.
    2. **The folder manager's key** ([everything_search](../src/main/resources/base/Plugins/Everything/everything_search/__init__.py) `_folder_key`): `ntpath.normcase`, as the settings compare, encoded with `surrogatepass`: `D:\Masse` and `D:\Maße` are two rows, each listed, opened and removed as itself.
    3. **Contents (`rg`) on Everything rows**:
       - `_outermost` and the explicit files' check compare as spelled, as Core does: `K` and the Kelvin sign are two folders, both searched. This failed since 0.26 on any items.
       - A later step keeps its rows within the folders the parent searched: `Input.within`, taken from the parent (`views.within_of`) by the strip, set on the run at its start and taken again from the rerun parent by `_recapture`.
    4. **A sheet field writes one term** (`OptionsSheet._everything_edited`): while one field changes the line and nothing else does, it writes into the line as it was before its first change. A term appended to a line it may not rewrite is replaced as the field changes, and goes when the field is cleared. Tested with keys typed into the focused field.
    5. **The raw line and UTF-16 positions**: the Everything line goes to the request, the step and the recent queries as typed (`_line`). Qt's positions count a character beyond U+FFFF twice: `QueryEdit.cursor`, `set_text`, the chips and the highlighter convert them (`_units`, `_index`).
    6. **A closed client** (ipc.py): the IPC thread fails the requests still queued when it ends, and a view's caller waiting on its request sees the client close at once; the generator then reports the plug-in closed instead of invalidating Everything.
    7. **Jump by typing** ([listing.py](../src/main/python/fman/impl/model/listing.py) `typed_name_at`): `file_name` counts in a search result's rows only, in the lookup and in the Qt commit's cursor check.
    8. **The limit note** counts the rows shown (`sink.count()`), not the rows returned.
  - **Enter in this mode**: its words are the query, and many are function names (`file`, `size`, `type`, `path`, `parent`). Enter searches the line; Tab completes, as before.
  - **Documentation**: [search.md](../docs/search.md#everything-functions) (Enter and Tab, quoted exclusions, a field's one term, names left out, later steps, no folder for Flat view); CHANGELOG (Added, three Fixed of released features, the Performance table of this run).
- **Validation Results** (each with `build._test_environment()`):
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_views','fman_unittest.test_everything','fman_unittest.test_search_query','fman_unittest.test_search_files','fman_unittest.test_find_files','fman_unittest.test_listing','fman_unittest.impl.view.test_resize_cols_to_contents','core.tests.commands.test___init__','fman_unittest.impl.test_status_bar'],env=build._test_environment()))"`: 484 tests, OK.
  - `python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'SearchStripIT',q+'EverythingIT',q+'EverythingFoldersIT',q+'SnapshotFilterBarIT',q+'UniformRowHeightsIT'],env=build._test_environment()))"`: 92 tests, OK.
  - `python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-X','faulthandler','-u','-m','fman_integrationtest.everything_smoke'],env=build._test_environment()))"` (live, the bundled `Everything.exe`): three PASS lines; warm IPC median 0.137 ms; a view of 2,500 rows in 19 ms; no `Everything.exe` left running.
  - `python src\performancetest\run.py suite --test view.everything --repeat 3` (run `e26cba13`): first reply to the first rows on screen 59.9–65.6 ms (≤ 100), Enter to all 10,000 rows 86.2–89.5 ms, longest UI pause 9.7–12.4 ms (≤ 17), Esc to stopped 47.8–49.2 ms (≤ 100).
  - `python build.py doc`: built, exit 0.
  - `git --no-pager diff --check`: clean.
  - **Not run**: the full `python build.py test`, `freeze`, the frozen `smoke-everything` and `test-docs` (the screenshot script is unchanged).

## Earlier Design (Superseded)

The sections below, up to the reviewers' records, are the design of 2026-09 to
2026-12-06: a Python engine for Everything's syntax in the fuzzy dialog. They
are kept as the record the revision drew on.

## Task

Add a second file-search mode to SearchFileFuzzy whose behaviour is configured
explicitly in the query text: substring, case sensitivity, wildcards, regular
expressions and metadata filters (modification/creation date, size), following
the Everything search syntax. Quicksearch cannot host controls, so the plug-in's
`get_items(query)` parses the grammar from the typed text and dispatches to the
matching matcher. The host is unchanged.

The existing fuzzy search stays as it is, on its existing commands and
shortcuts, because most search surfaces in the application (Command Palette,
Go To, Favorites) are fuzzy and users expect `Ctrl+F` to behave that way. The
Everything-style search is an addition with its own commands and shortcuts, so
each dialog has exactly one matching model and neither grammar leaks into the
other. Both dialogs support the existing optional two-line metadata view: the
same toggle and per-command override show modified date and size beneath paths.
Filtering by metadata is independent of whether that second line is visible.

Motivation: there is no case-sensitive, wildcard, regex or date/size filename
search in the application, and no way to express one while a dialog is open.

## Scope

Included:

- Two new SearchFileFuzzy commands sharing the existing index walk:

  | Command id                                  | Alias                                              | Windows binding    |
  | ------------------------------------------- | -------------------------------------------------- | ------------------ |
  | `search_files_in_current_folder_everything` | Search files in current folder (Everything syntax) | `Ctrl+Alt+F`       |
  | `search_files_recursively_everything`       | Search files recursively (Everything syntax)       | `Ctrl+Alt+Shift+F` |

  `search_files_in_current_folder` (`Ctrl+F`) and `search_files_recursively`
  (`Ctrl+Shift+F`) keep their identifiers, aliases, bindings and fuzzy
  behaviour. Separate commands, not `args`, so the Command Palette shows four
  rows with the correct title and shortcut for each.
- The Everything grammar subset, parsed and matched in plug-in code with the
  standard library only; highlighting; a hint row for invalid or incomplete
  queries; a visible mode indicator in the dialog.
- Reuse indexed size/modification values from Find Files 002 and add local
  creation time for the Everything grammar; collect once before opening the
  dialog, not when typing a filter.
- Reuse `show_metadata`, `Toggle search result metadata`, the `metadata`
  per-command override and the existing date/size formatter in both dialogs.
  Preserve two-line reservation, zero-byte display and partial metadata handling.
- README syntax table naming Everything as the reference; tests.

Excluded:

- Any change to `show_quicksearch`, `QuicksearchItem`, the Quicksearch widget,
  the pane filter bar or other pickers (Command Palette, Go To, Favorites,
  Open With, hash picker).
- fzf syntax, a `fuzzy:` modifier inside the Everything grammar, or any other
  mixing of the two models; bundling or depending on fzf, Everything, `pfzy`,
  `luqum`, `everything-sdk` or any other package.
- Content search (Search Files keeps its Panel controls). No separate
  Extended toggle, Table columns or additional metadata-view setting here.
- Creation time in the displayed second line: `dc:` is a filter only; the line
  stays modified date plus size, as in Find Files 002.

Compatibility: preserves the public `fman` plug-in API from fman 1.7.5. The
existing command identifiers, aliases, bindings and the `mode`/`query`/`metadata`
arguments are unchanged; `mode` gains the value `everything`, and the two new
commands are additive. Existing fuzzy/regular metadata behavior and persisted
preferences remain valid without migration. The extra record-slot cost is
documented under Runtime Effects; disabled metadata is not claimed to be free
of allocation changes.

## Design

### Constraints

- **Dispatch point.** `get_items(query)` runs synchronously on the Qt thread
  for every keystroke ([quicksearch.py](../src/main/python/fman/impl/quicksearch.py#L107)).
  The index is built once before the dialog opens; a keystroke may only parse
  and scan. Budget: about 30 ms for 50,000 entries. Precompute per-entry
  casefolded name and relative path at index time; matchers are single loops
  over tuples; unranked modes stop at `max_results`.
- **No package.** The parser is hand-written (expected 100-250 lines plus
  tests). Only `re`, `fnmatch.translate`, `datetime` and `shlex`-style
  tokenizing from the standard library. Every grammar element needs its own
  unit tests; there is no upstream implementation to lean on.
- **Highlights.** Positions index the displayed title (relative path with
  backslashes). Substring and regex give exact spans; wildcards give spans via
  a translated regex with groups.
- **Errors while typing.** A half-typed `regex:[a` or `dm:2024-` must not
  raise on the Qt thread. Yield one hint item with value `None`; selecting it
  does nothing. Use the display policy below for its title/description so it
  cannot introduce mixed row heights. Never show a traceback dialog for a query.
- **Regex safety.** Python `re` cannot be interrupted; a pathological pattern
  over 50,000 paths of up to 260 characters can freeze the UI for seconds.
  Mitigations: cap pattern length (256), compile once per keystroke, match
  the relative path only, and document the residual risk. No timeout exists
  without a third-party engine.
- **Metadata.** Reuse the collection and file-link semantics of Find Files 002,
  with independent decisions for filter data and display data, detailed below.
  Metadata filters remain local-only: `size:`/`dm:`/`dc:` on other schemes
  produce a hint, even when their provider supplies metadata for display.
- **Ordering.** Unranked results return the first `max_results` in index
  order (breadth-first), as today's `regular` mode does, unless open item 4
  adds a sort.

### Metadata Collection And Lifecycle

Reuse [build_index](../src/main/resources/base/Plugins/SearchFileFuzzy/search_file_fuzzy/indexer.py)
and the existing immutable
[SearchEntry](../src/main/resources/base/Plugins/SearchFileFuzzy/search_file_fuzzy/matcher.py).
It already holds `url`, `name`, `relative_path`, `size_bytes` and `modified_ns`.
Append only `created_ns=None`, retaining both three- and five-argument
construction and existing field meanings. Do not add a second metadata cache or
recollect values for presentation.

Resolve display from the existing strict-boolean `show_metadata` setting and
optional `metadata=True|False` override at invocation. The two new commands
accept `query=''` and `metadata=None`, delegating with `mode='everything'`;
the override does not persist. The existing toggle remains shared by all four
commands, defaults off, and affects the next invocation.

| Search mode/root          | Metadata view | Collect before opening                                                          |
| ------------------------- | ------------- | ------------------------------------------------------------------------------- |
| Fuzzy/regular, any scheme | Off           | No metadata collection; existing path unchanged                                 |
| Fuzzy/regular, any scheme | On            | Existing size/modified collection only                                          |
| Everything, `file://`     | Off or on     | Size, modified and created, needed for later query edits                        |
| Everything, other schemes | Off           | No metadata collection; metadata clauses yield a hint                           |
| Everything, other schemes | On            | Existing best-effort size/modified display; metadata clauses still yield a hint |

Keep `collect_metadata=False` for size/modified and add an optional
`collect_created=False` to the plug-in indexer. Set `collect_metadata` when the
view is enabled OR the mode is Everything on a local root; set `collect_created`
only for Everything on a local root. These are internal plug-in options, not
changes to the public `fman` API. An initial empty/text-only Everything query
still collects local filter data because a later edit may add metadata clauses.
Turning display off suppresses formatting, not data needed by the selected
Everything mode; document this cost explicitly.

- Extend the existing local metadata helper, reusing its selected stat result
  for all requested fields and the hidden-filter stat when suitable. File links
  follow their targets; retain the existing missing-target fallback to link
  metadata. Directory links remain excluded. Do not add an extra stat for `dc:`.
  Use `st_birthtime_ns` for creation when available, with a Windows-only
  `st_ctime_ns` compatibility fallback; never use Unix change time as creation.
  Missing creation time does not discard valid size/modified values.
- Preserve provider size/modified queries independently when display is on;
  caching is provider-specific. Do not add provider creation queries or broaden
  the local-only filtering contract. Unavailable values remain `None`; zero
  size/timestamps are valid. Evaluate metadata predicates on raw values, never
  the formatted/minute-rounded description. A missing property does not satisfy
  its positive predicate; other available properties and text remain usable.
- Generalize the existing `_IndexFiles` task to receive the collection flags
  rather than hard-code `collect_metadata=True`. Use the existing `Task`,
  progress dialog and scoped pane subscriptions whenever metadata is collected,
  including Everything with the view off. Check cancellation between entries
  and provider calls; publish only a complete index. Navigation, pane closure
  and same-root load completion invalidate results; unsubscribe on every exit.
- Preserve `File search canceled.` after indexing-status cleanup for non-stale
  cancellation; stale results remain silent. A blocked filesystem call can delay
  cancellation until it returns. Data is a per-dialog snapshot: no live refresh,
  reindex, filesystem I/O or provider queries during typing. Metadata-off
  fuzzy/regular searches gain no task, lifecycle subscription or polling.

### Metadata View And Hint Rows

Reuse [describe_metadata](../src/main/resources/base/Plugins/SearchFileFuzzy/search_file_fuzzy/__init__.py)
for files in either dialog. Titles stay relative paths with backslashes; existing
UTF-16 title highlights and navigation values are unchanged. The second line
remains local `YYYY-MM-DD HH:MM` plus the pane's configured size units, joined
by `, `. Zero size is `0 B`; omit unavailable parts, and use
`description=describe_metadata(entry) or ' '` when display is on. Creation time
is not added to this line. Format only returned file rows, bounded by
`max_results`, and never format when display is off.

[Quicksearch](../src/main/python/fman/impl/quicksearch.py) uses uniform item sizes
and derives dialog height from the first row. Every emitted row must therefore
follow the same line-count policy, including mode/error hints:

- **View on:** file rows always reserve two lines, including all-missing values.
  Hint rows keep their own concise explanation in `description`, or `' '` if
  empty; never apply the file metadata formatter to a hint.
- **View off:** all file and hint descriptions are `''`. Put a concise hint or
  error reason in the hint's title so an empty-query mode hint can coexist with
  single-line files without clipping or adding a hidden second line.
- Hints have value `None`, do not consume the file-result limit and never open a
  path. Invalid queries yield only the error hint; clearing/fixing the query
  restores the normal mode/file rows. The empty-query mode hint is Everything
  only; no new hints appear in fuzzy/regular searches.

Keep this policy in the plug-in; no Quicksearch renderer or public API changes.
Test transitions between mode hints, valid results, no matches and errors, not
just the initial list. Metadata-only conditions add no title highlight spans.

### Grammar (Subset)

| Term                                                                         | Meaning                                              |
| ---------------------------------------------------------------------------- | ---------------------------------------------------- |
| `report pdf`                                                                 | case-insensitive substring per term, AND, unranked   |
| `a \| b`, `!tmp`, `< >`                                                      | OR, NOT, grouping                                    |
| `"annual report"`                                                            | phrase with spaces                                   |
| `*.py`, `img_??.jpg`                                                         | wildcards; whole-name match when a term contains one |
| `case:Report`, `nocase:`                                                     | per-term case control                                |
| `regex:rep.*\.pdf$`                                                          | regular expression (Python `re` flavour)             |
| `ext:pdf;txt`                                                                | extension list                                       |
| `path:src\core`, `file:`                                                     | scope modifiers (`folder:` moot: files only)         |
| `size:>1mb`, `size:1kb..10mb`, `size:empty`                                  | size filters                                         |
| `dm:today`, `dm:lastweek`, `dm:2024-06`, `dm:>=2024-01-01`, `dm:a..b`, `dc:` | modified / created date filters                      |
| `wholeword:`                                                                 | whole-word match                                     |

Pitfalls:

- **Grammar size.** Dates (`today`, `yesterday`, `thisweek`, `lastmonth`,
  `last3days`, `YYYY`, `YYYY-MM`, `YYYY-MM-DD`, comparisons, ranges) and sizes
  (units, `empty`, ranges) are most of the parser and the test matrix. The
  supported subset must be enumerated; unknown Everything functions
  (`dupe:`, `attrib:`, `content:`, `parent:`) must be rejected with the hint
  row rather than silently matching nothing.
- **Semantic divergences to document.** Everything matches the *filename*
  unless a term contains `\`; our index displays the relative path and
  today's substring mode matches the path. Everything's regex flavour is
  PCRE-like; ours is Python `re`. Everything sorts results by name/path with
  its own index; we return the first `max_results` in walk order unless a
  sort rule is added.
- **Wildcard whole-name default.** `rep*` does not match `Annual Report.pdf`
  in Everything, but `rep*` in the pane filter does. Either follow Everything
  (consistent with the reference) or the pane filter (consistent with the
  app); document the choice.
- **No fuzzy matching.** Camel-case and subsequence matching (`pow sh` ->
  `PowerShell`) disappear unless kept as a non-standard `fuzzy:` modifier,
  which breaks the single-syntax rule. Fuzzy users keep `Ctrl+F`.
- **Marker collisions are minimal.** `:`, `"`, `|`, `<`, `>` cannot appear in
  Windows filenames; only `!` can, and only its leading position matters.
- **Metadata cost.** Size/modified storage and collection already exist in Find
  Files 002. Creation adds a record slot and, when collected, another retained
  value. Ordinary Windows stat often uses listing data, but Python work, links,
  network paths and provider queries are not free. Measure the increment over
  the current implementation, separating collection from description formatting.

### Decision

**Everything syntax**, on dedicated commands. Reasons: `regex:` subsumes every
other matching mode, `dm:`/`dc:`/`size:` add filters fzf cannot express, and
its markers (`:`, `"`, `|`, `<`, `>`) cannot collide with Windows filenames.

Fuzzy matching is neither dropped nor folded into the grammar as a `fuzzy:`
modifier: without ranking a fuzzy term is just a permissive filter, and with
ranking it cannot be mixed cleanly with AND/OR/NOT terms. It stays a separate
mode on the existing commands, extended by [Find Files 001](../Done/FindFiles001.md).
`Ctrl+Alt+F` / `Ctrl+Alt+Shift+F` sit beside the fuzzy `Ctrl+F` / `Ctrl+Shift+F`
and are unbound in every bundled `Key Bindings*.json`. `Alt+F` was rejected
because `Alt+Shift` is Windows' input-language toggle. `Ctrl+E`, originally
planned here, is reserved for the search backed by the real Everything process
([Everything Plug-In](../Done/EverythingPlugIn001.md)); this dialog only borrows the syntax.

Because the two dialogs look identical, the Everything dialog shows its mode:
an empty query yields one leading hint row identifying `Everything syntax` and
its markers (`"phrase"  *.ext  !not  case:  regex:  ext:  size: dm:`). Use the
title for a compact single-line hint when metadata is off, or the description
when it is on, following Metadata View And Hint Rows. Its value is `None` so
selecting it does nothing. The fuzzy dialog is unchanged.

Open items still to settle, each to be recorded here:

1. Wildcard semantics: whole-name (Everything) or substring (pane filter).
2. Default match target: filename (Everything) or relative path (today).
3. The exact date and size subset, and the `regex:` length cap.
4. Result ordering: walk order with `max_results` cut, or a sort by path.

Settled: `mode` keeps `fuzzy` and `regular` and gains `everything`; the JSON
default stays `fuzzy` so the unchanged commands behave as today.

Settled for metadata-view integration: share Find Files 002's toggle and override;
do not force the view on for metadata filters. Collect all local Everything
filter fields before opening, reuse the same snapshot for display, and keep
provider display support separate from local-only metadata filtering.

### Long-Term Path: Natural-Language Front End (Royi)

Royi's long-term direction: a small local language model with structured
output, wrapped so the user describes what they are looking for in free
language and the model emits an Everything-syntax query that this search then
runs. Example request: *"a file edited last week in Word and was pretty heavy
with 20 images"*.

Analysis:

- The formal grammar decided above is what makes this feasible: it is a small,
  enumerated, documented target for the model, and the parser validates every
  generated query (unknown modifier -> hint row, never a crash).
- The wrapper is a thin command: free-text prompt -> model -> Everything string
  -> `_search(pane, recursive, mode='everything', query=<string>)`. The `query`
  argument already seeds the dialog, so the user sees the generated string, can
  edit it and gets live results. No host change.
- The model should emit a **structured filter object** (JSON: name terms,
  extensions, modified/created, size, negations), and plug-in code renders it to
  the grammar. Schema validation removes hallucinated modifiers; the same
  renderer can produce a human-readable explanation. Emit relative dates
  (`dm:lastweek`) so the grammar resolves "now" and the model never needs the
  current date.
- The example splits into two kinds of constraints:

  | Constraint             | Expressible by this task         | Grammar             |
  | ---------------------- | -------------------------------- | ------------------- |
  | edited last week       | yes                              | `dm:lastweek`       |
  | Word document          | yes                              | `ext:docx;doc;docm` |
  | pretty heavy           | yes, with a threshold            | `size:>5mb`         |
  | about 20 images inside | **no**; needs content inspection | future `meta:` hook |

  Counting images means opening each `.docx` (a ZIP) and counting
  `word/media/*`. That is a **content/metadata provider**, not a grammar
  feature: it runs off-thread over candidates already narrowed by the cheap
  filters, with per-format inspectors, caching, cancellation and scope limits.
  It is a separate future task; the grammar may later gain a generic
  `meta:<provider>:<expr>` term for it.
- Constraints: a local model means a runtime (llama.cpp/ONNX bindings) and
  weights of hundreds of MB to GBs, a packaging and licensing decision against
  the portable-ZIP, no-new-packages posture; an opt-in user-run local server
  over HTTP avoids bundling but is a service dependency. Either way it must be
  optional and off by default with no background work when disabled
  ([AGENTS.md](../AGENTS.md)). Inference takes seconds on CPU and runs as bounded
  background work with cancellation, never on the Qt thread. The generated
  query is always shown and editable, for trust and to teach the grammar.

Constraints on this task so the path stays open: keep the grammar subset
formal and enumerated (already true), and have the parser expose its AST so a
renderer can produce grammar text from a structured object. The model, the
content providers and any online service are excluded from this task.

## Alternatives

- **Separate metadata-view toggle or mandatory second line for Everything.**
  Rejected: the existing preference/override works for both dialogs; selecting a
  matching grammar should not change the user's presentation preference.
- **Collect only when the view is on or the initial query uses metadata.**
  Rejected: later `size:`/`dm:`/`dc:` edits would require I/O on Qt or rebuilding
  the index. Everything opts into upfront local collection independently of view.
- **Keep two-line hints beside single-line results.** Rejected: uniform row
  sizing can clip content. Match hint line count to the selected metadata view.
- **Controls row inside Quicksearch** (checkbox/choice descriptors passed to
  a `show_quicksearch_extended` host API). Rejected: [UIElements](../UIElements.md)
  keeps the modal picker free of controls, and the goal is reachable without
  host changes.
- **Panel + Table** like Search Files. Rejected: two surfaces for a
  one-keystroke picker; slower interaction than the modal Quicksearch.
- **fzf syntax for this dialog** (see the comparison in
  [Find Files 001](../Done/FindFiles001.md)): no regex or metadata, and its markers
  (`'`, `^`, `$`, `!`) are legal filename characters. Rejected here; adopted
  for the fuzzy dialog in 001.
- **Mixing fzf and Everything**, or a `fuzzy:` modifier inside the Everything
  grammar. Rejected by the user: one syntax per dialog, one reference to
  point at; fuzzy without ranking adds little and with ranking mixes badly
  with filter terms.
- **Fuzzy in the pane filter bar instead of a command.** Rejected: the inline
  filter cannot rank, so subsequence matching only makes it less selective;
  it is also host code shared by every scheme.
- **`Alt+F` / `Alt+Shift+F` for the second mode.** Rejected: `Alt+Shift` is
  the Windows input-language toggle.
- **Four bindings with `args` on the two existing commands.** Rejected: the
  Command Palette lists commands, so both modes would collapse into one row
  per scope with an ambiguous shortcut hint and no way to pick the mode.
- **Packages** (`iterfzf`/`pyfzf` spawn the fzf binary; `pfzy` is a scorer
  without syntax; `luqum` parses Lucene, not either grammar;
  `everything-sdk` requires a running Everything). Rejected: repository
  policy against new packages, and none implements the needed grammar.

### Evaluated Alternative: voidtools Everything as the Engine (2026_09_20)

Added by review. Everything executes this exact grammar natively over a resident
index, so it was evaluated as a replacement for the Python parser and matcher.
Probes ran on this machine with a portable Everything 1.4.1.1032 using
[src/misc/everything_probe.py](../src/misc/everything_probe.py); Everything 1.5
was tried first and found to have moved the HTTP server into a plugin.

**Facts established**

- Licence: Everything's `License.txt` is the MIT licence (plus a BSD notice for
  PCRE); bundling the executable with its notice is permitted.
- Delivery: the SDK DLL is optional. `Everything.exe` exposes `WM_COPYDATA` IPC
  (documented struct protocol, addressable by instance), a built-in loopback HTTP
  JSON server (1.4 only) and the `es.exe` CLI. The Lite build has none of these.
- Instances: Everything is single-instance per *name*. A named instance
  (`-instance RoyiFileManager -startup -config <ini>`) has its own ini, database,
  tray icon and IPC class `EVERYTHING_TASKBAR_NOTIFICATION_(RoyiFileManager)`.
  With the user's own unnamed instance running (pid 40872), ours (pid 30248) ran
  beside it, answered its own index, and its `-exit` left the user's process,
  window class and `Everything.ini` untouched. The unnamed instance must never be
  started by the application, or the user's later launch is swallowed by it.
- Privileges: `run_as_admin=0` with every `auto_include_*_volumes=0` and a
  `folders=` list gives folder indexing as a standard user with no UAC prompt;
  NTFS/ReFS volume indexing is the part that needs admin or the Everything
  service and was excluded by the user.
- Configuration lives entirely in the `-config` ini and `db_location`; nothing
  is written beside the executable.

**Runtime measurements** (loopback HTTP JSON, 100 results with path, size and
date columns, 30 runs per query, warm)

| Setup                                         | Index            | Build                                            | Working set           | Query median | Query min  |
| --------------------------------------------- | ---------------: | -----------------------------------------------: | --------------------: | -----------: | ---------: |
| Repository + `C:\Windows` folder indexes      | 328,673 entries  | ~10 s                                            | 50 MiB                | 16 ms        | 0.4-0.7 ms |
| Fixed drives C:, D:, E:, F: as folder indexes | 242 MiB database | several minutes (not completed within the probe) | 157 MiB while walking | -            | -          |

Medians were flat at ~16 ms for substring, wildcard, `ext:`/`size:`, `dm:`,
`regex:`, OR and path-scoped queries alike, with minimums under 1 ms: the 16 ms
is Everything's HTTP path waking on the 15.6 ms Windows timer tick, not matching
cost. The `WM_COPYDATA` IPC route avoids the tick and is expected near 1 ms.
Either is faster than the shipped fuzzy `get_items` (19-103 ms per keystroke on
75k entries).

**Comparison with this design's Python engine**

| Stage                         | Python (this design)                                                                                  | Everything (named instance, folder index)                                             |
| ----------------------------- | ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| Opening the dialog            | Walk the pane subtree first: ~90 ms / 50k, ~250 ms / 100k entries, seconds on network shares; 50k cap | None; the index is resident                                                           |
| Keystroke, substring/wildcard | 10-15 ms at 50k, linear                                                                               | <1 ms real work, flat to millions                                                     |
| Keystroke, regex              | Python `re` over all entries, not cancellable on Qt                                                   | C regex in another process                                                            |
| Size/date filters, sorting    | Python over collected metadata                                                                        | Indexed fields                                                                        |
| Scope                         | Pane subtree on any scheme, always current                                                            | Pre-indexed roots only; live while running, stale for offline changes until a rescan  |
| Footprint                     | None                                                                                                  | Second process, 50 MiB (330k) to several hundred MiB (all drives), startup rescan I/O |

**Why it was not adopted for this task**

The scope here is reactivity *at the pane's path*, possibly recursive. A resident
index must know its roots in advance; indexing every fixed drive costs minutes,
hundreds of MiB and a rescan per launch, and still misses removable and network
drives, `zip://` and other schemes (automatic volume inclusion is the admin-only
NTFS path; 1.4 cannot add a folder index at runtime, and 1.5's `-add-folder` walks
the folder exactly as Python would). Covering those cases would require a Python
fallback beside Everything, i.e. two engines and the parser this alternative was
meant to remove. The on-demand Python walk is the correct model for a scoped
search: any drive, share or archive, always fresh, cost proportional to the
folder. The per-keystroke difference between the two is below perception.

Everything remains the right engine for a *different* feature, "find anything on
my indexed drives as you type", where predefined roots are natural; the probe
script and the facts above are the groundwork for such a task.

## Runtime Effects

- Startup: registers two commands; no metadata I/O, scans, timers or workers.
- Per invocation: reuse the bounded index walk. Local Everything collects three
  fields even with the view off; fuzzy/regular collect only the existing two when
  the view is on. Other providers are queried for display only. Reuse stat data
  and the existing worker, but allow I/O costs for links/network paths/providers.
- Memory: adding one trailing `created_ns` slot costs 8 bytes per record on the
  current 64-bit Python, about 0.38 MiB at 50,000 entries even when uncollected;
  verify this during implementation. Collected values add further memory. Measure
  against Find Files 002 rather than counting its two fields as new work.
- Per keystroke on Qt: parse and scan, then format only returned descriptions
  when enabled. No metadata I/O, timers, new processes or workers. Existing
  30-50 ms matching budgets are targets, not measured guarantees; benchmark
  matching and formatting separately at 50,000 entries. Regex retains the
  synchronous-execution risk described above.
- Cancellation: metadata collection uses the existing progress task and scoped
  stale-result guards, including view-off local Everything. Blocked calls must
  return before cancellation finishes. No index is published on cancellation;
  subscriptions are removed on success, errors and abandonment.
- No-op path: unused Everything adds no recurring work. Metadata-off fuzzy/regular
  gains no collection, formatting, task or subscription; metadata-on behavior is
  preserved. Plain Everything text is substring matching, but its index includes
  filter metadata, so total invocation cost is not claimed equal to regular mode.
- Persistence: the existing shared toggle writes the existing setting; queries,
  metadata snapshots and per-command overrides are not persisted.

## Tests

Focused commands:

```powershell
$env:PYTHONPATH="src/main/python;src/unittest/python;src/integrationtest/python;src/main/resources/base/Plugins/Core;src/main/resources/base/Plugins/SearchFileFuzzy"
$env:QT_QPA_PLATFORM="offscreen"
python -m unittest fman_unittest.test_search_file_fuzzy
python -m unittest fman_integrationtest.test_qt.SearchFileMetadataIT fman_integrationtest.test_qt.SearchFileSyntaxIT
```

Extend these existing test modules/classes; repeat the Qt command with
`QT_QPA_PLATFORM=windows`, `QT_AUTO_SCREEN_SCALE_FACTOR=0`,
`QT_ENABLE_HIGHDPI_SCALING=1` and `QT_SCALE_FACTOR=1` / `1.5`.

- Parser: one test per grammar element, escaping, phrases, precedence,
  unknown modifiers, partial input at every prefix of representative queries
  (never raises).
- Matcher: each mode with highlight positions mapped to the backslash title;
  case handling; wildcard whole-name vs substring per decision.
- Metadata: size and date parsing edge cases (`today` across midnight, month
  ends, ranges, comparisons), `file://` only, hint row on other schemes even if
  metadata can be displayed. Raw size/modified values shared by filters and view;
  missing properties, zero bytes, zero timestamps and minute-rounded display.
- Collection matrix: both Everything commands with shared setting on/off and
  `metadata=True|False` overrides. Start with an empty/text query, then add all
  metadata filters with no new stat/provider call. Fuzzy/regular off remains free
  of metadata tasks/subscriptions/I/O; on retains existing size/modified behavior.
- Record/local walk: preserve three- and five-argument `SearchEntry` construction;
  collect creation from the same selected stat with Windows-only fallback and
  missing-value handling. Reuse hidden-filter stats; retain file-link target,
  missing/denied target and directory-link behavior. No provider creation query.
- Cancellation/staleness: reuse the blocked-provider and pane-lifecycle tests;
  cover local Everything with the view off, cancellation before publication,
  navigation away/back, same-root load completion and pane disposal. Confirm
  cleanup and cancellation feedback, with no picker/navigation from partial data.
- Presentation: reuse the formatter/divisor tests, including `0 B`, partial and
  all-missing metadata. In real Qt, verify equal row heights for both mixed-value
  orders, all-missing rows, hints mixed with files and hint-only errors. Exercise
  empty/valid/metadata-only/invalid/no-match/cleared queries, title highlights,
  Return and Escape with the view on and off at 100%/150% scaling. Hints neither
  consume the file limit nor trigger navigation or file metadata formatting.
- Settings: one existing persisted preference across all four commands; explicit
  false overrides true, invalid values use false, overrides do not persist and
  no new toggle/configuration key is introduced. Keep save-error tests green.
- Regex: invalid pattern -> hint row; pattern over the cap -> hint row.
- Performance: synthetic 50,000-entry index; substring, wildcard and simple
  regex each under 50 ms on the development machine. Extend the opt-in
  `SearchMetadataPerformanceTest` with `SEARCH_METADATA_PERFORMANCE_TESTS=1`;
  measure incremental indexing, retained/peak memory, disabled-slot overhead and
  returned-description formatting separately for the collection matrix.
- Existing `SearchCommandTest` with patched `show_quicksearch` proves the
  index is built once and `get_items` never touches the filesystem; the
  fuzzy commands' results are byte-for-byte unchanged.
- Commands: the two new identifiers register, carry the stated aliases and
  `Ctrl+Alt+F`/`Ctrl+Alt+Shift+F` bindings, and the empty-query hint row is present
  only in the Everything dialog.
- Manual: real folder, all documented examples from the README, all four
  palette rows with correct shortcut hints, 100 % and 150 % scaling for
  hint-row rendering.

## Implementation Steps

1. Settle the four remaining Decision items and record them in this document.
2. Reuse Find Files 002's size/modified fields; append defaulted creation time.
  Implement the collection matrix and extend the existing task/guards to accept
  collection flags independently of display. Validate local/provider/off paths.
3. Add `search_file_fuzzy/everything.py`: tokenizer, grammar, validation,
   hint reasons, AST; unit tests first. (Find Files 001's `query.py` holds the
   fzf tokenizer; keep the two grammars in separate modules.)
4. Add the `everything` mode to `_search`/`Matcher`: parse, select matcher,
  compute highlights, reuse `describe_metadata` and emit mode/error hints with
  the shared line-count policy. Keep fuzzy/regular results and metadata behavior
  unchanged; validate real Qt transitions before adding command bindings.
5. Add the two `_everything` commands, aliases and `Ctrl+Alt+F`/`Ctrl+Alt+Shift+F`
  bindings, forwarding `query` and `metadata` without persisting overrides.
6. Docs: README syntax/command tables, shared metadata view, upfront collection
  with the view off, snapshot/cancellation limitations and CHANGELOG entry.
7. Performance test and manual checks.

## Acceptance Criteria

- `Ctrl+F` / `Ctrl+Shift+F` and their palette rows behave exactly as before
  with the implemented Find Files 001 syntax and Find Files 002 metadata view.
- `Ctrl+Alt+F` / `Ctrl+Alt+Shift+F` open the Everything dialog with the mode hint
  row; plain text is an AND of case-insensitive substrings.
- Every grammar element in the README works and has a test.
- Invalid or partial queries never raise; the hint row explains why.
- The Command Palette shows four search rows, each with its own shortcut.
- No file under `src/main/python/fman` changes.
- Substring, wildcard and simple regex queries over 50,000 entries stay under
  50 ms on the development machine.
- Metadata filters are correct for local files and show the hint row elsewhere.
- Both Everything commands honor the existing metadata preference and invocation
  override. Filters work with the view off; enabling it formats the same captured
  size/modified values, including `0 B`, without re-querying or reindexing.
- Enabled file/hint rows reserve two lines; disabled rows are single-line.
  Missing values and transitions through mode/error hints never clip descriptions
  or change title highlights/navigation. Creation remains filter-only.
- Metadata-enabled fuzzy/regular and non-local display retain Find Files 002
  behavior; metadata-off fuzzy/regular gains no metadata work. Existing setting
  persistence/error behavior remains valid with no migration or extra setting.
- Metadata collection supports cancellation and stale rejection independently of
  view state; indexing, memory and formatting costs are recorded separately.

## Reviewers

Records before 2026_09_17 belong to the combined document
`ExtendedQuicksearchUI.md`, from which this task and Find Files 001 were split.

### 2026_09_16 - GitHub Copilot

- Role: Reviewer
- Activity: Design
- Agent: GitHub Copilot
- Model: Claude Fable 5.1
- Effort: High
- Context Window: 1M
- Outcome: Designed explicit text-query configuration for SearchFileFuzzy with
  two candidate grammars, fzf and Everything, each with its table and pitfalls
  (Qt-thread budget, hand-written parser, filename marker collisions, regex
  safety, metadata cost, semantic divergences). Decision pending; user leans
  toward Everything for `regex:` and date/size filters. Six open items listed.

### 2026_09_16 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Claude Fable 5.1
- Effort: High
- Context Window: 1M
- Outcome: User decided: Everything syntax on two new additive commands
  (`..._everything`, `Ctrl+E` / `Ctrl+Shift+E`); fuzzy retained unchanged on
  the existing commands and shortcuts; no `fuzzy:` modifier; no change to the
  pane filter. Recorded the shortcut rationale (`Alt+Shift` layout toggle),
  the palette-row reason for separate commands, and the in-dialog mode hint.
  Four open items remain (wildcards, match target, date/size subset and regex
  cap, ordering).

### 2026_09_17 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Claude Fable 5.1
- Effort: Low
- Context Window: 1M
- Outcome: Split at the user's request. This document (Find Files 003, then
  numbered 002) keeps
  the Everything grammar, its `Ctrl+E` commands, the four open items and the
  natural-language front-end note, unchanged in substance. The fzf operators
  for the existing fuzzy dialog moved to Find Files 001, which is the earlier
  iteration. The fzf comparison table remains in 001; a cross-reference
  replaces it here.

### 2026_09_18 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: GPT-6 Astra
- Effort: Medium
- Context Window: Not exposed by host
- Outcome: Updated the design to support the implemented Find Files 002 metadata
  view in both Everything commands. Reuse the shared preference/override,
  formatter, size/modified snapshot and cancellation lifecycle; collect local
  filter data independently of display. Added uniform file/hint row rules,
  provider-display compatibility, creation-only record extension, cost accounting
  and focused regression requirements. Source inspection confirmed current record,
  task and renderer behavior. The four grammar/ordering decisions remain open;
  this is a design-only revision, not implementation approval or a claim that
  the proposed Everything behavior has passed tests.

### 2026_09_20 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Claude Fable 5.1
- Effort: High
- Context Window: 1M
- Outcome: Evaluated replacing the Python parser/matcher with voidtools
  Everything at the user's request; recorded the findings under Alternatives
  ("Evaluated Alternative: voidtools Everything as the Engine") and added
  `src/misc/everything_probe.py`. Verified with live probes: MIT licence,
  DLL-free access (IPC, 1.4 HTTP JSON, `es.exe`), named-instance isolation
  beside the user's running Everything, standard-privilege folder indexing
  without UAC, ~16 ms HTTP query medians with sub-millisecond minimums on a
  328k-entry index, 50 MiB working set, and a multi-minute/242 MiB build for
  all fixed drives. Conclusion agreed with the user: for path-scoped search the
  resident-index model cannot cover removable drives, shares or archive schemes
  without a Python fallback, so this design keeps its Python engine; Everything
  is reserved for a possible separate machine-wide search feature. Design only;
  no application code changed.

### 2026_09_20 - GitHub Copilot

- Role: Reviewer
- Activity: Review
- Agent: GitHub Copilot
- Model: Claude Fable 5.1
- Effort: Low
- Context Window: 1M
- Outcome: Rebound the two `_everything` commands from `Ctrl+E` / `Ctrl+Shift+E`
  to `Ctrl+Alt+F` / `Ctrl+Alt+Shift+F`, accepted by the user, so `Ctrl+E` goes to
  the Everything-backed [Everything Plug-In](../Done/EverythingPlugIn001.md). Table, Decision
  rationale, Tests, Implementation Steps and Acceptance Criteria updated; no
  other change.

### 2026_12_06 - GitHub Copilot

- Role: Developer
- Activity: Direction
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M
- Outcome: Recorded the operator's direction of 2026-12-05 under
  [Operator Direction](#operator-direction-2026-12-05): this task is on hold and,
  when resumed, is to be revised as a new UI and UX for Everything. The earlier
  design stays as it was, for the revision. No design decision or code changed.
