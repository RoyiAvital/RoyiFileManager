# Find Files 003: Find Files (Everything)

Status: Planned (2026-12-08): Task & Guidelines of the revision. The Initial
Design follows [FSPaneArch006](../Done/FSPaneArch006.md), completed 2026-12-08. The third slice of P6 of
[FSPaneArch007](FSPaneArch007.md), the grand plan. Superseded statuses: On hold,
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
  [Everything Plug-In](../Done/EverythingPlugIn.md) (0.11.0, `Ctrl+E`) already
  sends Everything's own syntax to a resident index. In
  [FSPaneArch007](FSPaneArch007.md) P6, Everything becomes a step of virtual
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
  mode are [Filter Files 003](FilterFiles003.md), as decided in FSPaneArch007.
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
      indexed. Everything 1.5 support is its own task.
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
    [Find Files 004](FindFiles004.md), when the application embeds a small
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
  - The first rows paint within 100 ms of Everything's reply, the pane's
    heartbeat stays ≤ 17 ms while rows stream, and Stop ends the query within
    100 ms.
  - No Everything process starts until the mode's first query.

## Design Review

Not started: the Initial Design follows [FSPaneArch006](../Done/FSPaneArch006.md), now completed.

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
([Everything Plug-In](../Done/EverythingPlugIn.md)); this dialog only borrows the syntax.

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
  the Everything-backed [Everything Plug-In](../Done/EverythingPlugIn.md). Table, Decision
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
