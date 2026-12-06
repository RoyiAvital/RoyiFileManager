# File System and Pane Architecture 003: Item Table and Listing

Status: Done (2026-12-05), released in v0.23.0. Both implementation reviews are addressed (Final Implementation); the Text extra sort moved to P5. `freeze` and `package` are left to the v0.23.0 release workflow (operator, 2026-12-05).

Every pane location becomes one native item table, held in Rust, and `Listing` becomes its Python view. Column data is stored once: Python objects are created only for what is read. Every column has a value type, so every column sorts natively on every source, and the table is ready for QuickTable-style sorting and filtering per column. This is module 3 of [FSPaneArch005](../Plan/FSPaneArch005.md) (its P1), after [Directory Enumerator 001](../Done/DirectoryEnumerator001.md) and [002](../Done/DirectoryEnumerator002.md). [Filter Files 002](../Done/FilterFiles002.md) and the pane's column filters build on it.

## Task & Guidelines

- **Goal**: Operator direction (2026-12-05): stabilize the table before adding native kernels, and design the listing for sorting and filtering per column, as in QuickTable. Today local NTFS/ReFS folders hold two copies (the Python columns and the native table). Every other source (archives, FAT/exFAT and network folders, drives, plug-ins) holds only Python columns, so it sorts and filters in Python.
- **Baselines and Targets**: reference machine, 0.22.0 code.
  - **Local folder**: `flat-large-v1`, 200,000 entries with 77-character names.
  - **Archive**: the CelebA aligned zip, 202,600 entries with 10-character names at its root, member list already cached.
  - In-process stages are medians of three runs; suite rows come from `build.py measure` run `32b4c4d8` (three fresh processes).
  - The native table of a local folder takes ≤ 64 B/entry plus the names (Directory Enumerator 001) and stays.

  | Measurement                                                 | Baseline, 0.22.0                      | Target                |
  | ----------------------------------------------------------- | ------------------------------------- | --------------------- |
  | Python objects held by a local `Listing`                    | 36.4 MiB (191 B/entry)                | ≤ 1 MiB               |
  | Python objects held by an archive `Listing`                 | 17.8 MiB                              | ≤ 1 MiB               |
  | Python objects held at 1,000,000 local entries              | ~182 MiB (derived from 191 B/entry)   | ≤ 1 MiB               |
  | Working set, `pane.load.large`                              | 155.2 MiB                             | ≤ 125 MiB             |
  | First paint, `pane.load.large`                              | 57.78 ms                              | ≤ 57.78 ms            |
  | First paint, `pane.load.small`                              | 33.98 ms                              | ≤ 35.7 ms (+5 %)      |
  | `refresh.selection`                                         | 24.29 ms                              | ≤ 24.29 ms            |
  | Sort by Name: local                                         | < 0.1 ms (order from the scan)        | Unchanged             |
  | `Listing.create` plus Name sort: archive                    | 85.8 ms (61.1 + 24.7)                 | ≤ 40 ms               |
  | `Listing.create` plus Name sort: 77-character names         | 145.2 ms (49.0 + 96.2)                | ≤ 75 ms               |
  | Sort by Size: local; archive                                | 22.9 ms; 78.4 ms                      | ≤ 10 ms               |
  | Sort by Modified: local; archive                            | 54.1 ms; 57.4 ms                      | ≤ 10 ms               |
  | Archive root load: scan plus Name sort, without Qt          | 177 ms (152 + 25)                     | ≤ 135 ms              |
  | `filter.large`, first query of a listing (`report`)         | 103.1 ms                              | ≤ baseline + 20 ms    |
  | `filter.large`, other catalog queries                       | 56.1-260.8 ms                         | ≤ baseline + 5 %      |

- **Scope**:
  - **Included**:
    - One native item table per `Listing`, for every source. The scanner fills it directly; Python producers (`Listing.create`, `Listing(...)`) hand their columns over once.
    - Typed fields: the built-in fields and provider extras, each with one value type and a missing value.
    - `Listing` as the table's view: column attributes are built on first read; host and bundled code read single entries.
    - Native sort for every typed column on every source, with one rule set aligned with QuickTable. Every table gets its Name order when it is built.
    - Two stateless engine functions, sort and filter, that later filters extend without reshaping. The first filter is the hidden-file filter, native for every source.
    - Native equality, `reconcile` and name lookup.
    - The host owns the native module ([FilterFiles002](../Done/FilterFiles002.md) D1, decided).
    - Tests, gauges, packaging and documentation.
  - **Excluded**:
    - Column filter UI and its operators (header funnel, numeric, date and text filters): FSPaneArch005 P5, proposed as the next module (D5). This task fixes their semantics and the entry point they use.
    - The Filter Bar kernel ([FilterFiles002](../Done/FilterFiles002.md)), the item store and change sets (P2), virtual folders (P6) and the plug-in API replacement (P7).
    - New columns (Created, Attributes, Type) and multi-column sort.
  - **Compatibility**:
    - `Listing(...)`, `Listing.create(...)`, attribute names and value types are unchanged. Column attributes are still tuples, built on first read; a plug-in that reads a whole column pays that once per listing.
    - New at the provider boundary (FSPaneArch005 allows replacing the plug-in API): each extra column holds one type (`int`, `float`, `bool` or `str`); integers fit 64 bits; text must survive UTF-16 unchanged; a date outside 64-bit nanoseconds reads back as unknown. No bundled provider is affected.
    - `Column.text`, `keys` and `order` keep working; the typed declaration is optional (D4).
    - The per-folder sort memory (`Sort Settings.json`) is unchanged. Sort order changes only where D1 decides.
- **Acceptance Criteria**: every target in the table above, measured the same way, plus:
  - **Memory**: Python objects counted with `tracemalloc`, in two stages: after construction and before any column read (Step 2), then for a listing that is shown and sorted (Step 5). The archive's process peak and settled memory are also reported on both builds with the same warm member cache, because its member index stays. Peak and settled working set at 1,000,000 entries reported against 0.22.0, on the 1,000,100-entry folder generated as in [Directory Enumerator 002](../Done/DirectoryEnumerator002.md) (C1).
  - **Sort**: by any column other than Name, ≤ 10 ms of GIL-free work on any source; the Name order is built with the table.
  - **Filter Bar**: the first query of a listing builds its names tuple once, in slices that hold the GIL ≤ 5 ms (14.7 ms measured for 200,000 names of 77 characters); later queries read it. This lasts until FilterFiles002.
  - **Parity**: every column read through the view equals the producer's input in value and type, except a date outside 64-bit nanoseconds, which reads back as unknown. Equality and `reconcile` equal their Python references; the sort equals a Python reference of the D1 rule. Existing listing, model, plug-in and Qt tests pass.
  - **Responsiveness**: each GIL-held native step ≤ 5 ms; the worst Qt heartbeat gap during load, refresh and sort is no worse than 0.22.0.
  - **Packaging**: one rebuilt, hash-verified module whose imports stay within the allowlist in [build_items.py](../src/main/rust/items/build_items.py) (`python3.dll`, `kernel32.dll`, `msvcrt.dll`, `ntdll.dll` and `api-ms-win-core-synch-l1-2-0.dll`). The frozen build loads it from its host location.

## Design Review

### Initial Design - Claude Opus 5.5

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Architecture & Data Flow**:
  - **The table** (Rust): an immutable typed column store, published whole and shared by reference.
    - Fields: name, optional label, `is_dir`, size, modified, created, attributes, identity, extras and the folder scope.
    - Storage follows Directory Enumerator 001's segments: names as Latin-1 or UTF-16 bytes, fixed-width values, plus a validity bit per entry where a value can be missing (`None`). Dates are Unix nanoseconds.
    - Orders are computed on demand per field and direction and kept with the table.
  - **Building it**:
    - **Local NTFS/ReFS**: the scanner pipeline fills the table as today and stops creating Python columns. Unchanged-folder detection and the reuse of unchanged leading entries work on the native segments.
    - **Every other producer**: `Listing.create` and `Listing(...)` pass their sequences to a native builder, on the scan worker. It validates with today's rules and messages (the Python checks become the test reference), copies the values once and holds the GIL in slices of ≤ 5 ms. The Python sequences are then dropped.
    - **Extras**: one type per column, inferred at build: integers and floats are numbers, strings are text, booleans are booleans and bytes are opaque (D3 for mixed types).
  - **`Listing` as the view**:
    - Same constructor, `create`, attributes and value types.
    - Column attributes (`names`, `is_dir`, `sizes`, `mtimes_ns`, `attributes`, `created_ns`, `identities`, `labels`, `extra` and `column(name)`) become read-only properties. Each builds its tuple from the table on first read and keeps it. Building is idempotent, so two threads may race safely.
    - Host and bundled code read single entries through internal accessors (`name(i)`, `display_name(i)`, `is_dir(i)`, `size(i)`, ...), and `len(listing)` gives the entry count. A listing that is only shown and sorted never builds a column.
    - Equality compares the location, the scope and the tables natively, as the dataclass compares the tuples today.
  - **Typed fields and per-column behavior**:

    | Column (field)             | Value type      | Missing | Sort (D1)             | Filters, built in P5 (QuickTable)              |
    | -------------------------- | --------------- | ------- | --------------------- | ---------------------------------------------- |
    | Name (display name)        | Text, natural   | Never   | Natural               | Fuzzy, Contains; Filter Bar glob               |
    | Size (size, folder sizes)  | Bytes           | `None`  | Numeric               | `=` `<` `≤` `>` `≥` Between Missing; B to GiB  |
    | Modified (modified)        | Date            | `None`  | Chronological         | On, Before, After, Between, Missing            |
    | Extra, text                | Text            | `None`  | Case-insensitive      | Fuzzy, Contains                                |
    | Extra, integer or float    | Number          | `None`  | Numeric               | `=` `<` `≤` `>` `≥` Between Missing            |
    | `is_dir`, attributes       | Boolean, flags  | Never   | Folders first         | Hidden-file filter (attribute mask)            |

  - **Sort rule**, one for every typed column:
    - Folders first in both directions, as today.
    - Then the column's values in the chosen direction. Missing values go last in both directions, as in QuickTable.
    - Ties by natural name, then by entry index, so the order is total (FSPaneArch005 F07).
    - Folder sizes come later, from the Directory Size service. The Size column passes the known ones as a sparse overlay (folder entry to bytes), captured with the projection; the engine lists the folder entries. This holds until the item store owns computed columns (P2).
  - **Typed column declaration** (D4): `Column.field` names a table field: `'name'`, `'size'`, `'modified'` or an extra by its key.
    - A declared column sorts, and later filters, natively; `text()` stays its display.
    - Columns without it keep `keys()` or `order()` and the Python sort.
    - Bundled declarations: Name, Size, Modified, Process Pane's Pid and Everything's folder path.
  - **Query entry point**: `query(table, sort, filters, check) -> uint32 buffer`.
    - `sort` is `(field, ascending, overlay)`, or `None` for the table's own order.
    - `filters` are plain-data specs `(field, operator, operands)`, combined with AND. This task implements `('attributes', 'none_of', mask)`, the hidden-file filter.
    - P5 adds the numeric, date and text operators to the same entry point. Python first converts units (KiB) and local days into exact bounds, as QuickTable's `compile_filter` does today.
    - Unknown fields or operators raise `ValueError`.
    - `project()` calls it for declared columns, then applies Python predicates (the Filter Bar, plug-in filters) to its result, as today.
  - **Consumers**: every reader of `Listing` columns in the host and the bundled plug-ins, from a search of `src/main` (tests excluded). "Whole" columns are built once per listing on first read.

    | Consumer                                | Reads today                            | After this task                                  |
    | --------------------------------------- | -------------------------------------- | ------------------------------------------------ |
    | `project()` sort, `model/listing.py`    | `len(names)`; `keys()`, Python sort    | `len(listing)`; `query` for declared columns     |
    | `project()` cursor prefix               | `display_names` of visible rows        | Whole `display_names`, only while filtering      |
    | Model `flags`, `url`, `urls_for_rows`   | Single `names` and `is_dir` entries    | Single entries                                   |
    | Model `get_rows`                        | `len(names)`                           | `len(listing)`                                   |
    | Model `find(url)`                       | Dictionary of visible names            | Native name index                                |
    | Model status entries                    | `names`, `is_dir` of visible rows      | Whole columns, only with the extended status bar |
    | `listing_icons.py`                      | One entry: name, flags, identity, time | Single entries                                   |
    | `view/__init__.py` cursor restore       | One display name                       | Single entry                                     |
    | `widgets.py` Filter Bar predicate       | `display_names` per row                | Whole `display_names`, only while filtering      |
    | `widgets.py` select-by-pattern          | Single entries                         | Single entries                                   |
    | `filter_pattern.py` `selection_preview` | `display_names` of visible rows        | Whole `display_names`, only while previewing     |
    | `location_info.py`, `free_space_path`   | `scope`                                | Unchanged                                        |
    | `quick_view.py`                         | One entry: scope, identity, size, time | Single entry                                     |
    | `plugins/builtin.py` `NullColumn.keys`  | `len(names)`                           | `len(listing)`                                   |
    | `fman.listing` `reconcile`, equality    | Whole columns                          | Native                                           |
    | `DirectoryPane.get_listing()`, plug-ins | Whole columns                          | Whole columns, built on first read               |
    | Core Name, Size, Modified `text()`      | Single entries                         | Single entries                                   |
    | Core Name, Size, Modified sort          | Whole columns; native order for Name   | `query` through `Column.field`                   |
    | Core hidden-file filter                 | `attributes`; native for local tables  | `query` attribute mask, every source             |
    | Core **Select same extension**          | `names.index`, `names`, `is_dir`       | Name index; whole columns per run                |
    | Core `DriveName` (drives)               | `display_names`, `names`               | Unchanged; a few entries                         |
    | Everything `IndexedFolderPath`          | `column('path')`                       | `Column.field` on the extra                      |
    | Process Pane `Pid`                      | `column('pid')`                        | `Column.field` on the extra                      |
    | Search File Fuzzy indexer               | Whole columns of each folder           | Whole columns, built on read                     |

    Producers: `_fsenum.scan` fills the table directly. The `os.scandir` fallback, zip/7z/tar/ctar, drives, network, Everything, Process Pane and the null location go through the builder. The three "only while" rows stay until [FilterFiles002](../Done/FilterFiles002.md) moves them to `query`.
  - **Native module**: the loader moves to the host (FilterFiles002 D1). `fman.listing` builds tables with it and Core imports it from the host. The crate now holds the table engine as well as the scanner (D2).
  - **Threading and failure**: tables are immutable and built on scan workers; table-only work releases the GIL. A builder error raises today's `ValueError` text, an allocation failure `MemoryError` and a panic `RuntimeError`, as in Directory Enumerator 001.
- **Alternatives Considered**:
  - **Keep both copies, add native sort only**: the least work, but 36.4 MiB per 200,000 entries stays and every later kernel needs two inputs. Rejected: the operator wants one copy.
  - **Column views instead of tuples**: a sequence over the table would avoid building columns even for plug-ins. It breaks `type is tuple` checks, tuple concatenation and the documented "immutable tuples". Revisit with the plug-in API replacement (P7).
  - **Build the table at the first sort, not at creation**: every shown listing is sorted at once, so nothing is saved, and it adds a lifetime to manage.
  - **Python objects inside the table**: no memory gain, and every kernel would need the GIL.
  - **Arrow or NumPy columns**: excluded from the build and without natural sort, as in FSPaneArch005.
  - **Column filters in this task**: one large task across the UI, the model and the engine. Proposed as the next module instead (D5).
- **Runtime Effects**: expected values; the targets in Task & Guidelines are the gates.
  - **Startup**: unchanged.
  - **Memory, the main gain**: one copy. About 36 MiB less per 200,000-entry local folder, about 18 MiB less per 200,000-entry archive and about 180 MiB less at 1,000,000 entries. A plug-in that reads a whole column builds it once for that listing.
  - **Sort**: by Size or Modified, 23-78 ms becomes ≤ 10 ms on any source. A folder remembered as sorted by Size or Modified opens that much sooner, because its first projection includes the sort.
  - **Archives, network folders and plug-in locations**: the native build replaces 49-61 ms of validation, and the Name sort drops from 25-96 ms to ≤ 10 ms. The CelebA archive root should go from 177 ms to about 125 ms before Qt.
  - **Local folders sorted by Name, the common case**: a few milliseconds at most. Directory Enumerator 001 already creates the Python objects while the kernel reads the folder, so removing them mostly saves CPU (it estimated about 50 ms) and GIL time, not latency.
  - **Refresh**: `reconcile` becomes native, which helps a changed large folder with marks; an unchanged refresh is already reused.
  - **Filter Bar**: no gain. The first query of a listing builds its names tuple once: 7.2 ms for the archive root, measured with a Python stand-in (one buffer split into strings).
  - **Not addressed** by this task:
    - The fixed ~34 ms of a Qt model reset and paint, which a 256-entry folder also pays.
    - The first 7-Zip member listing of an archive (1.8 s for the CelebA zip).
    - The archive provider's own Python work (about 91 ms at the CelebA root), which could later fill the builder directly.
    - The Filter Bar's ≤ 100 ms target (FilterFiles002).
  - **Disabled paths**: no new threads, timers or I/O.
- **Planned Tests**:
  - **Rust**: builder validation, types, missing values, the sort rule, query filters and accessors.
  - **Parity**: for the native scan, the `os.scandir` fallback and `Listing.create` with labels and extras, every column read through the view equals the input. Equality, `reconcile` and the sort equal today's Python code, kept as references, with the D1 cases tested explicitly.
  - **Memory**: `tracemalloc` per listing at 200,000 entries (local and archive) and at 1,000,000; working set from `build.py measure`.
  - **Existing suites**: `fman_unittest.test_listing`, the model tests, `core.tests.fs.test_fsenum`, `core.tests.fs.test_zip`, the Everything and Process Pane tests, `SortedFileSystemModelIT`, `FilterBarIT`, `SnapshotFilterBarIT` and `PatternSelectionIT`.
  - **Performance**: `python build.py measure` (load, refresh and filter), and gauges in [benchmark_fsenum.py](../src/misc/benchmark_items.py) (now `benchmark_items.py`, with the listing gauges in `benchmark_listing.py`) for the rows of the baseline table: a sort per column on a local and a Python-built listing, `Listing.create`, and the archive root load (provider scan plus Name sort). The gauges measure the 0.22.0 baselines and the new code the same way.
  - **Packaging**: the hash check, `freeze`, `package` and a frozen-build load.
- **Open Decisions** (operator):
  - **D1, sort rules**: align the pane with QuickTable (recommended).
    - Modified by instant. Today it sorts by local wall time, which can reorder files modified within a daylight-saving fall-back hour.
    - Missing values last in both directions. Today a missing Modified sorts first when ascending, and a missing Size counts as 0.
    - Ties by name. Today ties keep scan order, which on NTFS is already name order.
  - **D2, module name**: keep `_fsenum`, or rename it (for example `_items`) now that it holds the table engine. Recommended: rename once, together with the move to the host, since both touch the same files.
  - **D3, mixed-type extras**: today an extra column may mix strings and numbers. Either reject such a column at creation (a plug-in API change), or keep it untyped: Python sort, not filterable. Recommended: untyped.
  - **D4, typed declaration**: public and optional now, so plug-in columns sort and filter natively, or bundled-only until P7. Recommended: public.
  - **D5, column filters**: the next module (recommended, to keep this one focused), or part of this one.
- **Proposed Steps**, each with its own gate:
  1. **Host module** (with D2): no behavior change. Gate: the existing tests pass and the frozen build loads it. The gauges are added and record the 0.22.0 baselines.
  2. **Builder and view**: every `Listing` holds a table; columns are built on read; native validation and equality. Gate: the parity suites; `Listing.create` ≤ 25 ms; archive Python objects ≤ 1 MiB.
  3. **Consumers**: accessors, `len(listing)`, `reconcile`, the name index and the hidden-file filter through `query`. Gate: the model and Qt tests.
  4. **Scanner without Python columns**. Gate: `core.tests.fs.test_fsenum`; local Python objects ≤ 1 MiB; `build.py measure`: first paint ≤ 57.78 ms and working set ≤ 125 MiB for `pane.load.large`, `refresh.selection` ≤ 24.29 ms.
  5. **Typed columns and native sort** (D1, D4). Gate: sort parity; ≤ 10 ms per column on both sources; archive root load ≤ 130 ms.
  6. **Measure and package**: every target in the table, `filter.large` within 10 ms per query, the 1,000,000-entry working set, `freeze`, `package`, [PlugIn.md](../PlugIn.md) (the cost of reading a whole column, `Column.field`) and CHANGELOG.
- **Baseline Validation**:
  - Disposable in-process probes through `build._environment()`, on the reference machine with 0.22.0 code and warm caches:
    - `core.fs.local.windows.listing.scan` on `flat-large-v1` with `tracemalloc`;
    - Core's `ZipFileSystem.scan` on the CelebA aligned zip, after one cold member listing;
    - each Core column's `keys()` plus Python's `sorted`;
    - `Listing.create` on the scanned columns.
  - Suite rows are from `build.py measure` run `32b4c4d8`.
  - No application code was changed; the probes were removed.

### Review - Gemini 4 Neon

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Approved with changes.
- **Findings**: The single-copy Rust table with lazy Python column views is the right foundation for P1, `FilterFiles002` and P5 column filters. Six concrete design gaps should be resolved before implementation:
  1. **Timestamp, integer and string bounds in Rust storage (High — Parity/Correctness)**:
     - **Timestamps**: Windows `FILETIME == 0` converts to `-11,644,473,600,000,000,000` ns, which overflows signed `i64` (`i64::MIN` is `-9.22e18` ns, year 1677). Today [python.rs](../src/main/rust/items/src/python.rs) handles this via `i128` (`filetime_ns`) while [segment.rs](../src/main/rust/items/src/segment.rs) stores raw `i64` FILETIME ticks. Storing `modified`/`created` as `i64` Unix nanoseconds cannot represent `FILETIME == 0` or pre-1677/post-2262 timestamps. Use `i128` (or `i64` fast-path plus overflow table, or keep FILETIME `i64` for native scans with an explicit representation for Python-built tables).
     - **Numeric bounds & floats**: `Listing.__post_init__` accepts arbitrary Python `int` (`sizes`, `mtimes_ns`, `created_ns`, `attributes`, `scope[0]`, `extra`) and `float` (`NaN`, `±inf`, mixed `int`/`float`). Specify exact Rust widths (`u64` size, `u32` attributes, `i64`/`f64` extras), overflow behavior (reject or fall back to untyped/side storage) and `NaN` ordering (e.g. last with missing, matching QuickTable).
     - **String lengths**: `segment.rs` packs name length into `u16` with bit 15 as `UTF16` (max 32,767 UTF-16 units). Python `Listing.create` and `extra` text strings (including astral characters taking 2 UTF-16 units) can exceed this; validate bounds or use `u32` lengths for `extra` text so nothing truncates silently.
  2. **`Listing` view compatibility (`dataclasses.replace`, `FrozenInstanceError`, `weakref`) (High — Compatibility)**:
     - [test_listing.py](../src/unittest/python/fman_unittest/test_listing.py) calls `dataclasses.replace(listing, ...)` and asserts `FrozenInstanceError` on attribute assignment; `LocalFileSystem._native_listings` (`WeakValueDictionary`) requires weakref support (`weakref_slot=True`).
     - Replacing dataclass fields with `@property` accessors breaks `dataclasses.replace` and `FrozenInstanceError` unless preserved intentionally (or explicitly scoped as an internal test update while keeping `weakref` support). Also specify equality semantics on `extra` (`1 == 1.0`, `NaN`).
  3. **Keep `Table` truly immutable instead of caching arbitrary sorts on it (Medium — Concurrency/Memory)**:
     - The design calls `Table` *"immutable ... shared by reference"* yet states *"Orders are computed on demand per field and direction and kept with the table."* That requires interior locks (`Mutex`/`RwLock`), retains 0.8–4 MB per cached sort, and **must never cache `Size` sorts built with a transient Directory Size overlay**.
     - `ListingModel._order_cache` already caches the single active `(listing, column, ascending, order)`. Keep only the scan's precomputed Name order on `Table` (zero locks, truly immutable) and let `ListingModel._order_cache` hold the active non-Name sort.
  4. **Clarify `Size` overlay, `labels` vs. `names`, and native filter protocols (Medium — Architecture)**:
     - **Size overlay**: `Column.field = 'size'` alone does not supply the sparse folder-size overlay or the disabled no-op path. Specify the hook (e.g. `overlay(listing)` returning `None` with zero folder iteration when Directory Size is off), preserve `keys_depend_on_external_data = True`, distinguish `None` (calculating/`?`/link -> sorts last) from `0 B`, and state whether name tie-breaks stay ascending in both directions (as `Size` does today for unsized folders) or follow `ascending`.
     - **Labels**: `ProcessPane` and `EverythingFolders` store keys/hashes in `names` and visible text in `labels`. Specify explicitly that native `'name'` sorting and name tie-breaks read `display_name` (`label` if present, else `name`), while `find(url)` looks up raw `name`.
     - **Native filter protocol**: Specify how `_hidden_file_filter` passes `('attributes', 'none_of', 2)` to `project()` and how it remains native when the active sort column does not declare `Column.field` (e.g. `DriveName` or a plug-in column using `keys()`).
  5. **`find(url)` returns visible row index, not raw entry index (Medium — Correctness/Memory)**:
     - A native name hash index on `Table` resolves `name -> entry_index`, whereas `ListingModel.find(url)` returns the row in `self._visible`. Mapping `entry_index -> row` through a partial `Projection.row_of` falls back to Python `visible.index(entry)` on Qt.
     - Build the `Table` name index **lazily** on first lookup (0 ms / 0 B during normal loads) and provide a small native `find_row(table, visible, name)` over the `u32` buffer (< 0.1 ms at 200k rows) so no visible-row Python dict is needed.
  6. **Lazy materialization GIL budget, `previous_of` refresh trap & `StatusEntries` (Medium — Performance/Memory)**:
     - Materializing 200,000 `PyUnicode` strings on first `listing.display_names` read (first Filter Bar keystroke before `FilterFiles002`) should yield the GIL in ≤ 5 ms slices (like `release_sliced`), and the `filter.large` target should be checked on 77-char `flat-large-v1` names (not only 10-char CelebA names).
     - In Step 4, update `previous_of` in `python.rs` to inspect `listing._native` only; reading `listing.names`..`created_ns` via `PyObject_GetAttrString` would defeat the design by materializing all 6 Python tuples on every refresh.
     - Update `StatusEntries` ([status_bar.py](../src/main/python/fman/impl/status_bar.py)) to use single-entry accessors rather than whole `names`/`is_dir` tuples so enabling Extended Status (`Ctrl+S`) preserves the ~36 MiB memory reduction.
- **Recommendations** (including Open Decisions):
  - **D1**: Approve QuickTable alignment; clarify tie-break direction for unsized folders under `Size`.
  - **D2**: Approve renaming the native module once during the host move (`fman.impl.native` / `_items`).
  - **D3**: Approve keeping mixed-type extras untyped; define `int`+`float` columns explicitly (promote to `f64` if exact, or untyped when ints exceed 2^53).
  - **D4**: Approve public optional `Column.field`; keep `Size`'s dynamic overlay hook internal until P2.
  - **D5**: Approve keeping column filter UI/operators in the next module (P5).
  - Resolve findings 1–6 in Final Design before starting Step 1.
- **P5 Filter-Readiness Addendum (2026-12-05 — Operator D5 Confirmed)**:
  Operator confirmed deferring column filters to P5 while ensuring this design
  accommodates them cleanly without reshaping `Table` or `query()`:
  1. **Top-level `overlays` on `query()`**: Pass sparse computed overlays (such
     as folder sizes) at the `query(table, sort, filters, overlays, check)`
     level rather than nested inside `sort`, so P5 can filter `Size` while the
     pane is sorted by `Name`.
  2. **Pre-sorted `order` input on `query()`**: Allow `query()` to filter a
     cached `uint32` `order` buffer without re-sorting 200,000 rows on every
     filter edit, and to serve native filters when the active sort column does
     not declare `Column.field`.
  3. **Physical table types vs. semantic column types**: Keep `Table` storage
     physical (`Text`, `Int`, `Float`, `Bool`, `Bytes`) and let `Column` carry
     semantic filter kind/unit (`bytes`, `date`, `natural`) so P5 can
     distinguish `PID` from byte sizes or epoch-nanosecond dates without
     changing `Table`'s binary layout. Keep `Decimal` unit conversion and local
     day-boundary math in Python ([table_filters.py](../src/main/python/fman/impl/ui/table_filters.py),
     [table_dates.py](../src/main/python/fman/impl/ui/table_dates.py)) and let
     `query()`'s filter tuple format accommodate closed `[low, high]`,
     half-open `[low, high)` and `'missing'` bounds.

### Review - GPT-6.2 Astra

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested before implementation. One native table behind the existing `Listing` is the right next step. P1 can deliver storage and queries for today's providers without implementing P2's store, P5's filter UI or P6's actions. The following contracts matter now because later phases cannot recover information lost by the table.
- **Findings**:
  1. **High: An entry index is not a stable sort tie-break.** The proposed rule gives a total order *within one snapshot*, not the order across scans required by [F07 and F08](../Plan/FSPaneArch005.md#fewer-edge-cases). Two processes can have the same display name; even different names such as `file2` and `file02` have the same natural key. Reversing two equally labelled rows reversed their key order in the current projection. Finish ties with the exact, unique provider row key (`names[i]` today), not the label, file ID or entry index. Use that rule in both the [scanner's precomputed Name order](../src/main/rust/items/src/sort.rs) and the Python-built table. Gate D1 on identical **ordered keys** for opposite input permutations in both sort directions. This changes today's scan-order ties and needs explicit approval.
  2. **High: Extending the Windows name representation to all providers can merge distinct keys.** Today's [Listing](../src/main/python/fman/listing.py) accepts `'\U0001f600'` and `'\ud83d\ude00'` as two distinct names in the same listing. Both produce identical UTF-16 bytes with `surrogatepass`. Widening the length field in the [native segment](../src/main/rust/items/src/segment.rs) does not fix that. Keep the compact Windows path, but specify a lossless representation for Python-supplied strings. Gate on round-trip, uniqueness validation and exact name lookup returning the correct index for **both** keys. Raw keys identify rows; display labels and future file-operation targets must not substitute for them.
  3. **High: A filtered result must never be cached as the full sort order.** The proposed query returns one vector. Today's [projection and model cache](../src/main/python/fman/impl/model/listing.py) distinguish `order` (all entries) from `visible` (the subset). On the first sort with hidden files suppressed, caching only the result loses the hidden rows: clearing the filter cannot bring them back. Keep a full order and derive visibility from it, or recompute the full order on a cache miss. Only reuse an order for the same snapshot, sort and relevant overlay revision; a different snapshot of the same length is not interchangeable. Gate: sort with a filter already active, clear it without rescanning and recover every row in order; repeat after a same-length replacement. This also gives P5 a safe input when widening a filter.
  4. **Medium: A bare field name and value inference do not define a source schema.** A valid listing can have built-in sizes `(1, 2)` and an extra called `'size'` containing `(None, None)`. `Column.field = 'size'` cannot identify both; an empty or all-missing PID column has no observable numeric type. Distinguish built-in fields from provider extras and let a declaration identify the semantic type independently of this scan's values. Test that both `size` fields remain separately addressable and an empty-to-populated refresh preserves numeric sort/filter semantics. For D3/D4, keep legal undeclared or mixed extras on the legacy path. Prefer bundled-only declarations until field resolution and precedence over an existing `order()` or `keys()` are specified; P7 need not ship in P1.
  5. **Medium: The memory gates currently measure different things.** Step 2 asks for a shown-and-sorted archive under 1 MiB before its sort consumer migrates: today's Python-built Name path reads all display names. Gate Step 2 on construction *before any column read*; apply the shown-and-sorted gate after consumer and typed-sort migration. Also measure **process** peak and settled memory for the archive with the same warm member cache on both builds. The [archive index](../src/main/resources/base/Plugins/Core/core/fs/zip.py) retains names and metadata independently. Removing 17.8 MiB from the Python listing does not establish an 18 MiB process saving once the new Rust table exists. Include one retained old listing during refresh, as a plug-in is entitled to hold it; confirm its values are unchanged and memory is reclaimable on release.
  6. **Medium: The packaging gate rejects the shipping binary before the host move.** Its PE imports are `python3.dll`, `kernel32.dll`, `ntdll.dll`, `msvcrt.dll` and `api-ms-win-core-synch-l1-2-0.dll`, matching the [build allowlist](../src/main/rust/items/build_items.py), not the proposed `api-ms-win-crt-*` rule. Use the existing allowlist as the no-new-imports gate and verify frozen loading from the new host location. Changing the runtime or tightening the allowlist is a separate toolchain decision, not a prerequisite for P1.
- **Recommendations**: Retain the prior review's compatibility, overlay and Qt-thread requirements. Treat D5 as settled **only** on scope: P5 supplies column filters; that does not reorder the [module list](../Plan/FSPaneArch005.md#modules) or bring the deferred Filter Bar kernel into P1. Keep the engine read-only. P1 row keys and snapshot-local positions are not authority to act on a file.
- **Validation**: Read both designs and checked the current scanner, provider, projection and packaging paths. `python -B -` ran an in-memory probe through `build._environment()` with offscreen Qt: reversing provider input reversed equally labelled keys; a two-entry full order remained separate from a one-entry visible subset; two valid Python row keys produced one UTF-16 encoding; a provider extra named `size` coexisted with built-in sizes. `python -B -c "import pefile; print(sorted(i.dll.decode().lower() for i in pefile.PE(r'src\main\rust\fsenum\_fsenum.pyd').DIRECTORY_ENTRY_IMPORT))"` read the five imports above. Document check: `git --no-pager diff --check -- Plan\FSPaneArch003.md`. No application tests, performance benchmarks or builds were run; proposed behavior and performance targets are not claimed as verified.

### Final Design - Claude Opus 5.5

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Consolidated Design**: the Initial Design with the changes below. Where they differ, this section wins. D5 is decided (column filters in P5); D1-D4 are recommendations awaiting the operator.
  - **`Listing` class** (Gemini 2):
    - A plain immutable class with `__slots__` and a `__weakref__` slot, no longer a dataclass. `Listing(...)`, `create`, attribute names, value types and validation messages are unchanged. [PlugIn.md](../PlugIn.md) promises "immutable", never a dataclass.
    - Assignment and deletion raise `dataclasses.FrozenInstanceError`, as today.
    - `copy.replace(listing, **changes)` (the Python 3.13 `__replace__` protocol) builds a new listing. Tests and two benchmark scripts move from `dataclasses.replace`; production code does not use it.
    - Equality compares the location, the scope and the tables natively. A float NaN never equals, so a listing holding one counts as changed on rescan; that is safe (a normal commit). `__hash__` uses the location and the length.
  - **Storage** (Gemini 1, GPT 2):
    - **Names, lossless**: Latin-1; UTF-16 for the scanner only, where a surrogate pair is one character, as decoded today; UCS-2 and UCS-4 for Python producers, one unit per code point, read with `PyUnicode_AsUCS4`. `'\U0001f600'` and `'\ud83d\ude00'` stay two names. Lengths are `u32` outside the scanner's segments. Uniqueness and equality compare code points.
    - **Dates**: `i64` Unix nanoseconds, plus a sparse exact `i128` overflow for values outside that range, such as `FILETIME` 0 (-1.16e19 ns).
    - **Other fields**: sizes `u64`, attributes `u32`. Extras: `i64`, `f64` (NaN sorts with missing values), booleans, text and bytes.
    - **One fallback rule**: a column whose values do not fit its native type, or mix types (D3), stays a Python tuple in the listing. It sorts through `keys()` and is not filterable. Nothing new is rejected, so validation and the plug-in API are unchanged.
  - **Queries** (Gemini 3, 4 and addendum; GPT 3): two entry points replace `query`:
    - `order(table, field, ascending, overlay, check) -> uint32`: the full order of every entry.
    - `select(table, order, filters, overlay, check) -> uint32`: the entries of any order that pass the filters, in that order. It also serves orders from `keys()`, so the native hidden-file filter does not depend on the sort column.
    - The table keeps only the scan's precomputed Name order: no other cache and no locks. The model's `_order_cache` holds the full order of the active sort, keyed by the table object, field, direction and overlay revision. A filtered result is never cached as an order.
    - Filter specs are plain tuples with closed, half-open and missing bounds, ready for P5; storage types are physical and the column declaration carries the meaning (bytes, date). P1 implements the attribute mask only.
  - **Sort rule** (D1; GPT 1; Gemini 4):
    - Folders first; then values in the chosen direction; missing values last in both directions.
    - Ties: natural display name, then the raw name by code point, both ascending in both directions. The order depends only on the snapshot's content, not on scan or provider order. Today's ties follow scan order, which on NTFS is already name order, and today's Size already keeps unsized folders in ascending name order.
    - Name sorts read the display name (the label, if any); `find(url)` and the final tie-break read the raw name.
  - **Size overlay** (Gemini 4): an internal `Size.overlay(listing)` returns the known folder sizes as `{entry: bytes}`, or `None` without touching the listing when Directory Size is off. Unknown (calculating, links) is missing, distinct from 0 B. `keys_depend_on_external_data` stays `True`.
  - **Column declaration** (D4; GPT 4): internal in this task.
    - Built-in fields and extras have separate names (`'size'` versus `('extra', 'size')`).
    - A declaration states the semantic type (`natural`, `bytes`, `date`, `integer`), so an empty or all-missing column keeps its type.
    - Precedence: the declaration, then `order()`, then `keys()`.
    - Declared: Name, Size, Modified, Process Pane's Pid and Everything's folder path. Published with P7.
  - **Consumers** (Gemini 5, 6):
    - `previous_of` reads `_native` only.
    - A lazy native name index; `find_row(table, visible, name)` finds the row in the visible buffer, without a Python dictionary.
    - `StatusEntries` reads single entries.
    - Whole columns are built in slices that hold the GIL ≤ 5 ms.
  - **Module**: the host owns the loader (decided in FilterFiles002), renamed once (D2).
  - **Packaging** (GPT 6): no imports beyond the existing allowlist, as in Acceptance Criteria.
- **Review Decisions**:
  - Accepted: all twelve findings and Gemini's three P5-readiness items, as above.
  - Changed from the reviewers' proposals:
    - Gemini 1: values outside a native type keep their column on the Python path instead of being rejected, so validation is unchanged.
    - Gemini 3 and GPT 3: one design answers both: full orders live in the model, and `select` works on any order.
    - D4: GPT's "bundled only" over Gemini's "public", because field resolution and precedence are new. Publishing waits for P7.
  - Task & Guidelines corrected:
    - Packaging: the real allowlist.
    - Filter Bar: the first query of a listing may cost up to 20 ms more (14.7 ms measured at 77 characters); later queries are within 5 %.
    - Memory: gated by stage.
  - Recommended operator decisions:
    - **D1**: the sort rule above, including the tie rule that replaces today's scan-order ties.
    - **D2**: rename the module (for example `_items`) together with the move to the host.
    - **D3**: mixed-type extras stay on the Python path.
    - **D4**: the declaration stays internal until P7.
- **Implementation Steps**:
  1. **Host module and gauges**: the move, the rename (D2) and the gauges, which record the 0.22.0 baselines. Gate: the existing tests; the import allowlist; the frozen build loads the module from the host location.
  2. **Builder and `Listing` class**: storage, the fallback rule, native validation and equality, `copy.replace`. Gate:
     - round trips of both surrogate spellings, `FILETIME` 0, NaN and an out-of-range column;
     - duplicate and invalid input raises today's messages;
     - `Listing.create` ≤ 25 ms;
     - Python objects after construction, before any column read, ≤ 1 MiB for the local folder and the archive.
  3. **Consumers**: accessors, `len`, `previous_of`, native `reconcile`, the name index and `find_row`, `StatusEntries`, sliced column builds. Gate: the model and Qt tests; a retained old listing keeps its values across a refresh and is freed on release.
  4. **Scanner without Python columns**. Gate: `core.tests.fs.test_fsenum`; `pane.load.large` first paint ≤ 57.78 ms and working set ≤ 125 MiB; `refresh.selection` ≤ 24.29 ms.
  5. **Typed sort**: `order`, `select`, the sort rule, the overlay and the declarations. Gate:
     - opposite input permutations give identical ordered raw names, in both directions;
     - with the hidden-file filter active, sorting and then clearing the filter without a rescan recovers every row in order; a same-length replacement listing does not reuse the cached order;
     - a provider extra named `size` and the built-in sizes sort separately; an empty-then-populated Pid column keeps its type;
     - ≤ 10 ms per column on both sources; the archive root load ≤ 130 ms; Python objects of a shown and sorted listing ≤ 1 MiB.
  6. **Measure and package**: every target in Task & Guidelines; the archive's process memory on both builds; the 1,000,000-entry working set; `freeze` and `package`; [PlugIn.md](../PlugIn.md) (`copy.replace`, the cost of reading a whole column); CHANGELOG.
- **Validation Plan**, run with `build._environment()` and `QT_QPA_PLATFORM=offscreen`:
  - Every step: `python src\main\rust\fsenum\build_fsenum.py --test` (or the renamed script) and the focused modules `fman_unittest.test_listing`, the `fman_unittest.impl.model` modules, `core.tests.fs.test_fsenum`, `core.tests.fs.test_zip`, `fman_unittest.test_everything` and `fman_unittest.test_process_pane`.
  - Steps 3-5: the Qt classes `SortedFileSystemModelIT`, `FilterBarIT`, `SnapshotFilterBarIT` and `PatternSelectionIT`.
  - Steps 4-6: `python build.py measure` and the gauges.
  - Step 6: `python build.py freeze` and `python build.py package`, with operator approval.

### Final Design - Claude Opus 5.5 (Revision 2)

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Consolidated Design**: the operator decided D1-D4 on 2026-12-05 and asked for speed, simplicity and data integrity. The table serves files: names with simple metadata, possibly piped through operations. QuickTable stays the tool for general data. This revision supersedes the first Final Design where they differ; the rest of it stands.
  - **Value types**: four, each with `None` as the missing value.

    | Type  | Python value | Native storage    | Fields                                                             |
    | ----- | ------------ | ----------------- | ------------------------------------------------------------------ |
    | Int   | `int`        | 64-bit signed     | `sizes`, `mtimes_ns`, `created_ns`, `attributes` (32 bits), extras |
    | Float | `float`      | 64-bit float      | Extras                                                             |
    | Bool  | `bool`       | 1 bit             | `is_dir`, extras                                                   |
    | Text  | `str`        | Latin-1 or UTF-16 | `names`, `labels`, extras                                          |

    - Sizes and dates are Int. "Bytes" and "date" describe how a column shows and filters its values (P5), not how it stores them.
    - The identity (16 bytes per entry) is an internal field, not a column. `location` and `scope` stay plain attributes of the listing.
    - Python `bytes` extras are dropped. No bundled producer uses them: Everything's `path` is Text and Process Pane's `pid` is Int.
  - **Value rules**, enforced by the builder with today's messages:
    - **Integers** fit 64 bits and attributes fit 32 bits. No real file exceeds that (8 EiB).
    - **Dates** are Unix nanoseconds, which cover 1677-2262. A date outside that range is unknown: `mtimes_ns` reads back `None` and `created_ns` reads back 0. The real case is `FILETIME` 0 (1601), which means "not set"; Modified already shows it blank today. No 128-bit storage.
    - **Floats**: NaN is rejected; `None` is the unknown value. A NaN never equals itself, so a listing holding one would count as changed on every refresh.
    - **Text**: at most 32,767 UTF-16 units, the Windows limit for paths and command lines, and it must survive UTF-16 unchanged. The only string that does not is a surrogate pair written as two code points, such as `'\ud83d\ude00'`, which is the same file name as `'\U0001f600'` on Windows. No producer creates it: the scanner decodes a pair into one character.
    - **Extras**: one type per column, with `None` anywhere. A column mixing types (including `int` with `float` or `bool`) raises "Invalid provider column". An all-`None` column has no type; every entry is missing.
  - **Storage**: the scanner's segment layout for every source. Python producers fill it through the builder. There are no UCS-4 names, no overflow table and no columns left as Python tuples.
  - **Sort rule** (D1), one for every typed column, as in QuickTable:
    - Folders first in both directions, as today.
    - Then values in the chosen direction: numbers by value, `False` before `True`, dates by instant and text in natural order (the Name order). Text extras sort naturally too, as QuickTable's path columns do.
    - Missing values last in both directions.
    - **Ties**: one stable sort that starts from the table's Name order, so equal values stay in ascending Name order in both directions; equal names keep source order. Today's Size already keeps unsized folders that way, and on NTFS the source order is already name order.
    - **Changes from today**: Modified by instant instead of local wall time (they differ only within a daylight-saving fall-back hour); a missing date or file size sorts last (today a missing date sorts first when ascending and a missing size counts as 0 B); ties in archives and plug-in locations follow Name order instead of the provider's order; Everything's folder path sorts naturally instead of case-folded.
  - **Engine**: stateless, with no new caches.
    - Every table gets its Name order when it is built: from the scan for local folders and from the builder for every other source. The builder sorts without the GIL.
    - `sort(table, field, ascending, overlay) -> uint32`: the full order of every entry. Name returns the built order, reversed by today's rule when descending.
    - `filter(table, order, spec) -> uint32`: the entries of any order that pass, in that order, so it also serves orders from `keys()`. P1 implements the attribute mask (the hidden-file filter); P5 adds typed specs over the same fields.
    - The model's `_order_cache` keeps the full order of the active sort for the listing object, as today. A filtered result is never stored as an order.
  - **Column declaration** (D4): internal until P7.
    - `Column.field` is `'name'`, `'size'`, `'modified'` or `('extra', key)`, so an extra named `size` stays separate.
    - Precedence: `field`, then `order()`, then `keys()`.
    - P5 adds the filter meaning (bytes, date) to the declaration.
    - Declared: Name, Size, Modified, Process Pane's Pid and Everything's folder path.
  - **Module** (D2): `_fsenum` becomes `_items`, renamed together with the move to the host: crate folder `src/main/rust/items` and build script `build_items.py`. `.gitattributes` already covers `*.pyd`; the binary still needs `git add -f`.
  - **Kept from the first Final Design**: the `Listing` class (immutable, `__slots__` with `__weakref__`, `FrozenInstanceError`, `copy.replace` on Python 3.14), equality and hash, the Size overlay hook, the consumer changes (`previous_of` reads `_native` only, the name index with `find_row`, `StatusEntries` and sliced column builds) and the packaging gate.
- **Review Decisions**:
  - Operator decisions (2026-12-05):
    - **D1**: any typed column sorts natively and filters later on the same fields; ties take the simplest rule.
    - **D2**: any sensible name: `_items`.
    - **D3**: one type per column; mixed types are rejected.
    - **D4**: internal until P7.
    - Only Int, Float, Bool and Text; no 128-bit values for edge cases; speed over caching.
  - Withdrawn from the first Final Design: UCS-2/UCS-4 names with `u32` lengths, the `i128` date overflow, bytes extras, the Python-tuple fallback for values that do not fit, the semantic type in the declaration (moved to P5) and the tie-break by natural then raw name.
  - Reviewer findings answered differently:
    - Gemini 1: out-of-range integers and NaN are rejected, out-of-range dates read back as unknown and text is limited to 32,767 units.
    - GPT 1: ties follow Name order, then source order. The order is the same across scans except among names with equal natural keys, which is accepted.
    - GPT 2: the split surrogate pair is rejected instead of stored losslessly.
    - GPT 4: separate field names stand; mixed extras are rejected instead of staying on the Python path; the semantic type waits for P5.
  - Targets revised in Task & Guidelines from a probe of the native `name_order` on Python names (copy, natural keys and sort): 21.5 ms at the archive root and 57.3 ms for 200,000 names of 77 characters. A Python-built table cannot sort by Name in ≤ 10 ms, so the Name sort is gated together with `Listing.create`: ≤ 40 ms (archive) and ≤ 75 ms (77 characters). The archive root load target becomes ≤ 135 ms. Size and Modified ≤ 10 ms remain estimates until Step 5.
  - Noted, out of scope: Modified shows pre-1970 dates blank, because `datetime.fromtimestamp` fails before 1970 on Windows.
- **Implementation Steps**:
  1. **Host module and gauges**: the move, the rename (D2) and the gauges, which record the 0.22.0 baselines. Gate: the existing tests; the import allowlist; the frozen build loads the module from the host location.
  2. **Builder and `Listing` class**: value types and rules, native validation and equality, the Name order and `copy.replace`. Gate:
     - each rule raises today's message: an integer over 64 bits, attributes over 32 bits, NaN, a mixed extra, text over 32,767 units and a split surrogate pair;
     - a `FILETIME` 0 date reads back unknown; every other value reads back equal in value and type;
     - `Listing.create` plus the Name sort ≤ 40 ms (archive) and ≤ 75 ms (77 characters);
     - Python objects after construction, before any column read, ≤ 1 MiB for the local folder and the archive.
  3. **Consumers**: accessors, `len`, `previous_of`, native `reconcile`, the name index and `find_row`, `StatusEntries` and sliced column builds. Gate: the model and Qt tests; a retained old listing keeps its values across a refresh and is freed on release.
  4. **Scanner without Python columns**. Gate: `core.tests.fs.test_fsenum`; `pane.load.large` first paint ≤ 57.78 ms and working set ≤ 125 MiB; `refresh.selection` ≤ 24.29 ms.
  5. **Typed sort**: `sort`, `filter`, the sort rule, the Size overlay and the declarations. Gate:
     - each sort equals a Python reference of the rule, on a local and a Python-built listing, in both directions, with missing values and ties;
     - with the hidden-file filter active, sorting and then clearing the filter without a rescan recovers every row in order;
     - an extra named `size` and the built-in sizes sort separately;
     - Size, Modified and extras ≤ 10 ms on both sources; the archive root load ≤ 135 ms; Python objects of a shown and sorted listing ≤ 1 MiB.
  6. **Measure and package**: every target in Task & Guidelines; the archive's process memory on both builds; the 1,000,000-entry working set; `freeze` and `package`; [PlugIn.md](../PlugIn.md) (the value rules, `copy.replace` and the cost of reading a whole column); CHANGELOG (the value rules and the sort changes).
- **Validation Plan**: as in the first Final Design, with the renamed build script `python src\main\rust\items\build_items.py --test` from Step 1 on.

## Implementation

### Implementer - Claude Opus 5.5

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Changes**: Steps 1-6 of Revision 2, except `freeze` and `package`, which wait for the operator.
  - **Step 1, host module**:
    - `src/main/rust/fsenum` moved to [src/main/rust/items](../src/main/rust/items/README.md): crate `items`, module `_items`, `build_items.py`, `items_hashes.py` and `items.sha256`.
    - The host loads it through [native.py](../src/main/python/fman/impl/native.py): `sys._MEIPASS\_items.pyd` when frozen, `src/main/rust/items/_items.pyd` in a checkout.
    - `application.spec`, `build.py` (`_verify_native_items`, and `_verify_native_items_packaged` on `_internal\_items.pyd`), `release.yml` and the tests follow. The notices moved from `Plugins/Core/licenses` to `src/main/resources/base/licenses`.
    - Gauges: `src/misc/benchmark_items.py` (renamed) and the new `src/misc/benchmark_listing.py`, which runs on 0.22.x and on this build.
  - **Steps 2-3, builder and view**:
    - Rust: `segment.rs` holds the table (texts in Latin-1 or UTF-16, values in nanoseconds with a missing marker, labels, extras and a lazy name index). New `table.rs`: typed extras, the Name order, the stable sort by value, `without_attributes`, `find`, `same` and `reconcile`. New `python_table.rs`: the builder with today's messages, readers, `sort`, `filter`, `folders`, `find`, `equal` and `reconcile`.
    - [listing.py](../src/main/python/fman/listing.py): `Listing` keeps `location`, `scope` and the table. Column attributes are unset slots that `__getattr__` fills on first read with an untracked tuple, handing the GIL to Qt about every 4 ms. Host and bundled code read single entries (`name_at`, `display_name_at`, `is_dir_at`, `size_at`, `mtime_ns_at`, `attributes_at`, `column_at`, `identity`, `index_of`). Equality, `reconcile` and `index_of` are native; `copy.replace` works through `__replace__`.
    - Consumers: the model (`sort_order`, `project`, `find`, `url`, `flags`, status entries), `StatusEntries`, icons, QuickView, the view, widgets, `NullColumn`, Core commands (the hidden-file filter is native; Select same extension uses `index_of`), Everything and Process Pane.
  - **Step 4, scanner**: the scan returns `(scope, table)` and `core.fs.local.windows.listing` wraps it with `Listing._from_table`. `previous_of` reads the table only. The Python column materialization, the `order` and `name_order` exports and Core's key slicing are removed.
  - **Step 5, typed sort**: `Column.field` on Name, Size (with `Size.overlay` for Directory Size), Modified, Process Pane's Pid (`('extra', 'pid')`) and Everything's folder path (`('extra', 'path')`). `sort_order` uses `field`, then `order()`, then `keys()`.
  - **Step 6, documentation**: the crate README, `DEVELOPMENT.md` (build check, gauges, troubleshooting), [Architecture](../docs/architecture.md), [PlugIn.md](../PlugIn.md) (Snapshot Migration and the Columns `order` row) and CHANGELOG.
  - **Harness**: [pane_rendering_benchmark.py](../src/performancetest/python/fman_performancetest/pane_rendering_benchmark.py) counted entries with `len(result.names)` inside the timed load. On this build that read built the 200,000-name tuple the pane never reads: about 8.5 ms on the critical path and 15 MiB of working set. It now uses `len(result)` when the listing has one, and `names` on older builds. Both builds were measured with it.
- **Deviations**:
  - No `find_row(table, visible, name)`: `index_of(name)` finds the entry through the lazy native index, and the projection's `row_of` finds its row, as before.
  - The Size overlay applies to folders only. A folder without an overlay value is unknown and sorts last; files sort by size.
  - The Name order builds its keys on parallel threads: 32 ms to 14.5 ms for 200,000 Python-built names.
  - The name index and `reconcile` use sorted vectors instead of `HashMap`, whose `RandomState` imports `bcryptprimitives.dll`, outside the allowlist.
  - Column attributes are slots filled by `__getattr__` instead of descriptors. A descriptor call on every `display_names` read made each Filter Bar query 35-40 ms slower at 200,000 entries.
  - Toolchain: `raw-dylib` needs MinGW's `dlltool` and `as`; the crate README records it. HEAD's binary rebuilt byte for byte in that environment.
- **Validation Results**:
  - `python src\main\rust\items\build_items.py --test`: the Rust tests pass. `python src\main\rust\items\check_hashes.py`: `_items.pyd matches its sources (items.sha256)`.
  - Focused unit tests, with `build._environment()` and `QT_QPA_PLATFORM=offscreen`: `python -m unittest core.tests.fs.test_items core.tests.fs.test_columns core.tests.fs.test_drives core.tests.fs.test_local core.tests.fs.test_zip core.tests.commands.test___init__ fman_unittest.test_listing fman_unittest.test_process_pane fman_unittest.test_everything fman_unittest.test_search_file_fuzzy fman_unittest.test_directory_size fman_unittest.test_app_name fman_unittest.test_quick_view fman_unittest.impl.test_status_bar fman_unittest.impl.test_filter_pattern`: 699 tests OK, 8 skipped.
  - Qt, the same environment: the `fman_integrationtest.test_qt` classes `SortedFileSystemModelIT`, `FilterBarIT`, `SnapshotFilterBarIT`, `PatternSelectionIT`, `RoadmapCommandsIT`, `DirectorySizeIT`, `ProcessPaneIT` and `EverythingFoldersIT`: 106 tests, 1 skipped, 1 failure. `PatternSelectionIT.test_preview_paint_changes_not_selection_cursor_scroll_or_geometry` fails the same way on HEAD `b87203b`.
  - Plug-in integration: `fman_integrationtest.impl.plugins.test_plugin`, `fman_integrationtest.impl.plugins.test_favorites_plugin`, `fman_integrationtest.plugin_tests.test_directory_pane_listener`, `fman_integrationtest.plugin_tests.test_key_bindings` and `fman_integrationtest.plugin_tests.test_load_save_json`: 23 tests, 4 failures in `BatchFileRenamerPluginIT` (`109 not less than 61`, a column width off-screen), identical on HEAD.
  - Harness: `python -m unittest fman_performancetest.test_pane_rendering_benchmark`: 19 tests OK.
  - Targets: HEAD `b87203b` (0.22.1) from a worktree on the same day; suite rows are medians of three fresh processes (`python src\performancetest\run.py suite --test ... --fixtures target\performance\fixtures`); gauge rows are `python src\misc\benchmark_listing.py --repeat 5`.

    | Measurement                                         | Target             | 0.22.1                  | This build              | Met |
    | --------------------------------------------------- | ------------------ | ----------------------- | ----------------------- | --- |
    | Python objects, local `Listing`                     | ≤ 1 MiB            | 36.45 MiB               | 0.00 MiB; 0.13 shown    | Yes |
    | Python objects, archive `Listing`                   | ≤ 1 MiB            | 17.78 MiB               | 0.00 MiB; 0.13 shown    | Yes |
    | Python objects, 1,000,100 local entries             | ≤ 1 MiB            | ~182 MiB (derived)      | 0.00 MiB; 0.13 shown    | Yes |
    | Working set, `pane.load.large`                      | ≤ 125 MiB          | 155.0 MiB               | 117.3 MiB               | Yes |
    | First paint, `pane.load.large`                      | ≤ 57.78 ms         | 60.5 ms                 | 58.6 ms                 | No  |
    | First paint, `pane.load.small`                      | ≤ 35.7 ms          | 37.7 ms                 | 38.1 ms                 | No  |
    | `refresh.selection`                                 | ≤ 24.29 ms         | 23.66 ms                | 23.69 ms                | Yes |
    | Sort by Name: local                                 | Unchanged          | < 0.1 ms                | 0.1 ms                  | Yes |
    | `Listing.create` plus Name sort: archive            | ≤ 40 ms            | 83.0 ms (58.2 + 24.8)   | 27.6 ms                 | Yes |
    | `Listing.create` plus Name sort: 77 characters      | ≤ 75 ms            | 145.2 ms (plan)         | 48.1 ms                 | Yes |
    | Sort by Size: local; archive                        | ≤ 10 ms            | 21.0 ms; 76.6 ms        | 2.5 ms; 4.1 ms          | Yes |
    | Sort by Modified: local; archive                    | ≤ 10 ms            | 54.9 ms; 56.5 ms        | 0.6 ms; 0.8 ms          | Yes |
    | Archive root load, without Qt                       | ≤ 135 ms           | 184.5 ms                | 141.0-144.0 ms          | No  |
    | `filter.large`, first query (`report`)              | ≤ baseline + 20 ms | 103.5 ms                | 100.2 ms                | Yes |
    | `filter.large`, other catalog queries               | ≤ baseline + 5 %   | 57.0-263.3 ms           | 52.7-262.3 ms           | Yes |

    - The three misses are relative gains: the plan's baselines were measured on another day, and HEAD itself misses the same targets today. `pane.load.large` paints 1.9 ms sooner than HEAD and `pane.load.small` is equal within noise (complete 15.7 ms against 14.9 ms). The archive root loads 40 ms sooner, as the plan expected; what is left is the zip provider's own pass over its members (about 100 ms), which this task does not change.
    - Every `filter.large` query is as fast as on HEAD or faster; the filter's working set is 151.1 MiB against 162.9 MiB and its peak 154.6 MiB against 182.6 MiB.
  - **Archive process memory**, CelebA root with a warm member cache, three fresh processes per build: the loaded listing holds +17 MiB of working set (+18 MiB private) against +25.5 MiB (+29.4 MiB) on HEAD. The transient peak is higher, 169-172 MiB against 145-157 MiB, because the builder holds the provider's Python columns and the native copy together.
  - **1,000,100 entries** (C1 probe from [Directory Enumerator 002](../Done/DirectoryEnumerator002.md), a disposable folder outside the repository, since deleted), second run of each build:

    | 1,000,100 entries       | 0.22.1       | This build        |
    | ----------------------- | ------------ | ----------------- |
    | Load, settled           | 210-235 ms   | 197 ms (266 cold) |
    | Load, largest Qt gap    | 18.4-18.8 ms | 3.6-3.9 ms        |
    | Refresh, settled        | 162-178 ms   | 163-213 ms        |
    | Refresh, largest Qt gap | 10.3-11.6 ms | 10.8-13.1 ms      |
    | Collections over 5 ms   | None         | None              |
    | Peak working set        | 657 MiB      | 381-388 MiB       |
    | Settled working set     | 506 MiB      | 220 MiB           |

    The refresh gaps stay within the range measured for 0.22.0 (10.5-13.6 ms). At this size Size sorts in 5.6 ms and Modified in 22.8 ms, without the GIL.
  - **Not run**: `python build.py freeze` and `python build.py package` (the frozen build loading `_internal\_items.pyd`). The operator scheduled them after the implementation reviews and their fixes.

### Implementation Review - GPT-6.2 Astra

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested. The host-owned table and the separation of full order from visible rows are sound P1 foundations. This review uses Revision 2: source-order ties for equal natural names, the narrower provider types and deferring column filters are **not** defects.
- **Findings and Required Changes**:
  1. **High - A replacement can inherit a mark.** The [builder](../src/main/rust/items/src/python_table.rs) reduces an out-of-range creation time to `0`; [reconcile](../src/main/rust/items/src/table.rs) then treats two such zeros as matching birth times. With the same known scope and ID, rename `first` to `replacement` in the input and change the birth time from `2**64` to `2**65`: HEAD returns `{}`, this build returns `{0: 0}`. These are snapshots of a potentially reused ID, not proof of a rename. Keep the approved public `0` readback, but mark a normalized birth time as unverifiable for reconciliation. Test both renamed and same-name replacements without breaking providers that intentionally use a stable ID. This is the [row identity versus target distinction](../Plan/FSPaneArch005.md#fewer-edge-cases), not a request for P2.
  2. **High - Bulk selection repeatedly scans the pane on Qt.** The [view](../src/main/python/fman/impl/view/__init__.py) calls `find` for every URL. With the normal partial [projection](../src/main/python/fman/impl/model/listing.py), each previously unrequested entry calls `visible.index(entry)`. Looking up 256 distinct entries at the end of 200,000 took **361 ms**, versus **13 ms** including construction of the full reverse map. The real 20,000-file **Select same extension** test passed but took **1.38 s** by Name and **1.41 s** by Modified: it asserts one selection range, not lookup cost. Resolve a batch in one pass or complete the reverse map once for a bulk request. Keep the cheap single-lookup path and test filtered-out URLs as well as visible ones.
  3. **High - A private sort declaration overrides valid third-party columns.** [sort_order](../src/main/python/fman/impl/model/listing.py) treats *any* `column.field` as an opt-in. A public `Column` implementing `keys()` and using `field = 'my_plugin_metric'` raises `KeyError`. With `field = 'size'` it silently sorts by file size instead: `[1, 0]` instead of the plug-in's `[0, 1]` in the probe. Use an explicit host-private opt-in for bundled columns. Do not reserve an undocumented attribute on every plug-in or merely fall back on unknown strings: the collision with a **known** field is the silent case. Test both.
  4. **Medium - Two accepted values fail parity.** The [Name sorter](../src/main/rust/items/src/sort.rs) assumes keys contain no NUL. That holds for filenames, not display labels: `('a\0', 'a')` sorts as `[0, 1]` ascending rather than `[1, 0]`. Distinguish end of key from zero in label sorting and test both directions. Separately, the [missing-time sentinel](../src/main/rust/items/src/segment.rs) makes an in-range provider `mtime_ns` of `-2**63` read as `None` and sort as missing. Preserve the value or explicitly amend the contract; the current test encodes the exception but the public specification does not.
  5. **Medium - Column work is neither fully lazy nor bounded by elapsed time.** [Listing.column](../src/main/python/fman/listing.py) materializes `self.extra`: requesting `pid` also decoded the unrelated `path` column. Materialize just the requested column, including no reads for an unknown key. The [GIL handoff](../src/main/rust/items/src/python.rs) checks the clock only every 4,096 entries. Building 3,072 valid 2,000-character text extras on a worker produced **7.39-7.70 ms** gaps in a 1 ms Python heartbeat, versus **1.48-1.80 ms** without the extra. A short row count need not mean a short native step. Check time or processed bytes often enough to enforce the 5 ms budget.
  6. **Medium - The 10 ms extra-column sort gate is not met by text.** On one Python-built 200,000-row table, five full ascending sorts of a path extra took **29.94 ms median** versus **3.59 ms** for an integer extra. The [text sort](../src/main/rust/items/src/table.rs) regenerates every natural key for each direction; the [gauge](../src/misc/benchmark_listing.py) measures only Name, Size and Modified. Add a representative Text extra to the gauge and either meet the target or obtain an explicit narrower one. Do not count the three absolute first-paint/archive misses in the implementer record as passes because the same-day baseline was slower.
- **Grand-Plan Handoff**: Do not assume changed snapshots share their unchanged prefix. The [decoder](../src/main/rust/items/src/pipeline.rs) compares old entries but appends them to new segments; only a wholly unchanged scan returns the old listing. Implement the promised prefix sharing or record this as a deviation and measure a retained old snapshot on a late change before P2 relies on it. No change-set store, filter UI or new public API is required to fix the issues above.
- **Release Gates**: The working `_items.pyd` matches its sources, but `git ls-files` reports no tracked file at the new path and `git check-ignore` confirms the ignore rule. Include the LFS binary when preparing the change for release. Frozen loading and packaging remain deferred to the operator's scheduled check; neither is implied by a successful source load.
- **Validation Results**: 105 focused tests and three offscreen Qt integration tests passed. The strict documentation build and native hash check passed. Three `python -B -` stdin probes used the repository's `build._environment()` import paths: projection/typed-value timings and examples, a comparison with HEAD's `reconcile` plus extra-column read counts, and the worker heartbeat above. The 200,000-row sort fixture used unique `item{i:06d}` keys and paths `C:\work\group{i%97:02d}\sample{(i*100003)%200000}.txt`; lookup samples used the final 256 keys and a fresh partial projection. Commands:

  ```powershell
  python src\main\rust\items\check_hashes.py
  python -c "import build, subprocess, sys; e=build._environment(); e['QT_QPA_PLATFORM']='offscreen'; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.test_listing','core.tests.fs.test_columns','core.tests.fs.test_items'],env=e))"
  python -c "import build, subprocess, sys; e=build._environment(); e['QT_QPA_PLATFORM']='offscreen'; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'RoadmapCommandsIT.test_same_extension_coalesces_large_selection_in_each_view_order',q+'PatternSelectionIT.test_large_preview_input_and_commit_cost',q+'SnapshotFilterBarIT.test_selection_rename_replacement_hidden_and_scope'],env=e))"
  python -B -
  python build.py doc
  git --no-pager ls-files -- src\main\rust\items\_items.pyd
  git --no-pager check-ignore -v -- src\main\rust\items\_items.pyd
  git --no-pager diff --check -- Plan\FSPaneArch003.md
  ```

### Implementation Review - Gemini 4 Neon

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested.
- **Findings**: Independently audited the Rust crate (`segment.rs`, `table.rs`,
  `python_table.rs`, `python.rs`, `pipeline.rs`, `sort.rs`, `record.rs`),
  Python view/consumers (`listing.py`, `model/listing.py`, `status_bar.py`,
  `core/__init__.py`, `directory_size`, `Everything`, `ProcessPane`), packaging
  and docs, and ran focused unit tests plus targeted probes.
  - **Confirmed from GPT-6.2 Astra's review** (all reproduced):
    1. Out-of-range `created_ns` (`2**64` vs `2**65`) normalizes to `0` and
       falsely reconciles as `{0: 0}`.
    2. Removing `ListingModel._names` turned bulk `find(url)` (such as
       `Select same extension` / `pane.select`) into repeated O(N)
       `visible.index(entry)` scans on Qt.
    3. Bare `getattr(column, 'field', None)` in `sort_order` collides with
       third-party `Column` subclasses defining `.field`.
    4. Embedded NUL in display labels (`'a\x00'`, `'a'`) breaks both ascending
       and descending Name sort (also flagged as tied in `resolve`), and
       `mtime_ns == -2**63` reads back as `None`. (`Extra::Text` handles NUL
       correctly because it compares slices directly, not zero-padded chunks.)
    5. `Listing.column(name)` materializes the entire `self.extra` tuple;
       `Slices::tick` checks time only every 4,096 entries.
    6. Text extra sorting regenerates keys per sort and is omitted from
       `benchmark_listing.py`; `_items.pyd` needs `git add -f` before release.
  - **Additional findings**:
    7. **High - Stale `_order_cache` on unchanged reload when `keys_depend_on_external_data` is true**:
       In [model/listing.py](../src/main/python/fman/impl/model/listing.py),
       when a pane is sorted by `Size` (`keys_depend_on_external_data = True`)
       with Directory Size on (`b_dir=10 < a_dir=100`, displayed as
       `['b_dir', 'a_dir', 'c_file']`) and Directory Size is toggled off (or
       recalculated via `pane.reload()`), the unchanged rescan returns
       `self._listing`. `_receive` takes the `keys_depend_on_external_data`
       branch and calls `self.update()` without clearing `self._order_cache`.
       `update()` matches `cache[0] is listing` and reuses the stale cached
       order (`['b_dir', 'a_dir', 'c_file']` instead of `['a_dir', 'b_dir', 'c_file']`).
       Reproduced directly on `ListingModel`.
    8. **Medium - `_items.filter()` holds the GIL for the entire pass**:
       Unlike `sort`, `find`, `equal` and `reconcile`, [filter](../src/main/rust/items/src/python_table.rs)
       does not clone `Arc<Table>` or release the GIL (`Released::new()`) while
       validating `entries_of(order)` and running `table.without_attributes`.
       This violates the GIL-free query design and sets the wrong pattern before
       P5 adds heavier filters to `filter()`.
    9. **Low - `stored_text` copies arbitrarily large rejected strings before checking `MAX_UNITS`**:
       [stored_text](../src/main/rust/items/src/python_table.rs) calls
       `code_points` (allocating `4 * len` bytes via `PyUnicode_AsUCS4`) before
       checking `MAX_UNITS` (`32,767`). Checking `PyUnicode_GetLength(value) > MAX_UNITS`
       first rejects oversized strings in O(1) without allocation.
- **Required Changes**:
  - Address findings 1–6 from GPT-6.2 Astra's review plus findings 7–8 above:
    - Clear `self._order_cache = None` in `ListingModel._receive` before
      `self.update()` when `self._columns[self._sort_column].keys_depend_on_external_data`
      is true, with a regression test for toggling Directory Size while sorted
      by `Size` on an unchanged folder.
    - Release the GIL in `_items.filter()` around `table.without_attributes`.
    - Optionally guard `PyUnicode_GetLength(value) > MAX_UNITS` early in
      `stored_text`.
- **Validation Results**:
  - `python src\main\rust\items\check_hashes.py`: `_items.pyd matches its sources (items.sha256)`.
  - `python -m unittest -q fman_unittest.test_listing core.tests.fs.test_items core.tests.fs.test_columns fman_unittest.test_directory_size fman_unittest.test_everything fman_unittest.test_process_pane` (with `build._environment()`, `QT_QPA_PLATFORM=offscreen`): 221 tests OK (1 skipped).
  - Two read-only Python probes reproducing finding 7 (`ListingModel` stale `_order_cache` on Directory Size off) and verifying findings 1, 3, 4, 5 and `Extra::Text` / `copy.replace` / `_items.filter` validation edge cases.

## Final Implementation

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Final Summary**: every finding of both implementation reviews is fixed, except the Text extra sort target (Deviations). Each behavior change has a regression test.
  - **1. A replacement inherits a mark** (GPT-6.2 Astra 1, Gemini 4 Neon 1): an unknown creation time (outside 64-bit nanoseconds, or exactly `-2**63`) is stored as a marker. It still reads back as 0, as approved, but [reconcile](../src/main/rust/items/src/table.rs) never pairs on it, by name or by identity; a known 0 still pairs. Trade-off: a local file whose creation time is not set (FILETIME 0) or is after 2262 loses its mark on refresh, where 0.22.1 kept it. Tests: the Rust `reconcile_follows_names_then_unique_identities` and `test_unknown_creation_times_never_carry_state`.
  - **2. Bulk selection scans the pane per URL** (Astra 2, Gemini 2): `ListingModel.find_rows(urls)` finds each name natively, then `Projection.rows_of` locates more than `ROW_MAP_LIMIT` unlocated entries in one pass over the visible rows. The view's select and deselect use it; a single `find` keeps its path. Rows found before a missing URL or a failing iterator still change, as before. Test: `test_find_rows_locates_many_urls_in_one_pass` (visible, filtered-out, other folder and unknown URLs).
  - **3. A plug-in's `field` overrides its sort** (Astra 3, Gemini 3): bundled columns declare `field = TableField(...)`, a host-private type in [model/listing.py](../src/main/python/fman/impl/model/listing.py). Any other `field` value, and then `overlay`, is ignored, so a plug-in column sorts by its own `order()` or `keys()`. Test: `test_plug_in_field_and_overlay_attributes_keep_their_own_sort` (`'size'`, an unknown name and an extra key).
  - **4. Parity** (Astra 4, Gemini 4): a label with NUL raises "Invalid display labels", as a name does. Text extras keep NUL and sort it after the end of a shorter text (tested). An `mtimes_ns` of exactly `-2**63` reads back as unknown; [PlugIn.md](../PlugIn.md), the docstrings and CHANGELOG now say so.
  - **5. Laziness and GIL slices** (Astra 5, Gemini 5): `listing.column(key)` builds and keeps only that column; an unknown key raises `KeyError` before any read, and `extra` reuses the built columns. Test: `test_column_builds_only_the_requested_provider_column`. `Slices` counts work, one unit per entry plus its text's UTF-16 units, and reads the clock every 4,096 units.
  - **6. Text extra sort** (Astra 6, Gemini 6): [benchmark_listing.py](../src/misc/benchmark_listing.py) has Text extra and Int extra rows, sorted through Everything's Path and Process Pane's PID columns on generated values, on both builds. Text extras are not within 10 ms (Deviations).
  - **7. A stale order after an unchanged rescan** (Gemini 7, present on 0.22.1 too): the cached order is dropped when the sort column depends on external data, so turning Directory Size off resorts the folders. Test: `test_unchanged_rescan_drops_the_cached_order_of_an_external_sort`.
  - **8. `filter` holds the GIL** (Gemini 8): it releases it after copying the order. The pass takes 0.4 ms at 200,000 entries.
  - **9. Long rejected texts are copied** (Gemini 9): a text of more than 32,767 code points is rejected before it is copied.
  - **Handoff: prefix sharing** (Astra): not implemented; a deviation, measured below.
  - **Release gate** (Astra): the binary goes through Git LFS (`*.pyd` in `.gitattributes`) and is not ignored (`git check-ignore` reports no rule; `git status` shows it untracked), so a normal `git add` includes it, with `items.sha256` and the deletion of `src/main/rust/fsenum/_fsenum.pyd`. Recorded pairing: source `8d484383c9c5…`, binary `b2af2afd1d67…`.
  - **Found while measuring**: `pane.load.small` reached its first commit later on this build in most suite runs (complete 17.6-29.3 ms against 15.3 ms). Stage times from the harness child, six alternating runs per build: navigation to commit 17.2 ms against 6.7 ms, while the scan is 1.2 ms against 0.4 ms and every native call takes under 0.3 ms. The scan result reaches the Qt thread either before or after a step of the window's startup, and 0.8 ms decides which; first paint is equal there (33.1 ms against 33.7 ms). In a running window, opening the same folder takes 5.6-7.5 ms against 6.7-7.0 ms on 0.22.1, and refreshes are equal (C1 probe, four runs each).
- **Deviations**:
  - **Text extras sort in 32-34 ms at 200,000 entries**, not ≤ 10 ms: 8.5 ms of natural keys and about 22 ms of comparison sort. 0.22.1 sorted the same column in Python in 27.5-33.1 ms, case-folded and holding the GIL; this sort is natural and runs without it. The only bundled Text extra is Everything's Folders pane, with a handful of entries. Proposed target: ≤ 35 ms, revisited in P5 (parallel keys, or the Name sorter with run-based ties). Needs the operator's acceptance.
    - Operator decision (2026-12-05): accepted; the faster sort moves to P5 ([FSPaneArch005](../Plan/FSPaneArch005.md) Implementation Steps). Cause of the late finding: the gauge mirrored the targets table, and Step 5's extras gate was never measured before the reviews.
  - **No prefix sharing**: a changed rescan builds a new table, and a retained old listing keeps its own until released. At 1,000,100 entries (two runs): the listing holds 159-160 MiB of private memory, the old and the new one 313-314 MiB, the new one alone 164-167 MiB after the old one is released. A late change rescans in 267-268 ms (first scan 188 ms; an unchanged rescan returns the same listing in 164 ms). P2 must not assume shared segments.
- **Validation Results**: on the reference machine; 0.22.1 is HEAD `b87203b` from a worktree, run in the same sessions.
  - Native: `. build_env.ps1` (the operator's MinGW and Rust setup), then `python src\main\rust\items\build_items.py --test`: 22 Rust tests passed, no warnings, imports within the allowlist, binary recorded. `python src\main\rust\items\check_hashes.py`: `_items.pyd matches its sources (items.sha256)`.
  - Unit, with `build._environment()` and `QT_QPA_PLATFORM=offscreen`: `python -m unittest core.tests.fs.test_items core.tests.fs.test_columns core.tests.fs.test_drives core.tests.fs.test_local core.tests.fs.test_zip core.tests.commands.test___init__ fman_unittest.test_listing fman_unittest.test_process_pane fman_unittest.test_everything fman_unittest.test_search_file_fuzzy fman_unittest.test_directory_size fman_unittest.test_app_name fman_unittest.test_quick_view fman_unittest.impl.test_status_bar fman_unittest.impl.test_filter_pattern`: 704 tests OK, 8 skipped.
  - Qt, the same environment: `fman_integrationtest.test_qt` classes `SortedFileSystemModelIT`, `FilterBarIT`, `SnapshotFilterBarIT`, `PatternSelectionIT`, `RoadmapCommandsIT`, `DirectorySizeIT`, `ProcessPaneIT` and `EverythingFoldersIT`: 106 tests, 1 skipped, 1 failure, `PatternSelectionIT.test_preview_paint_changes_not_selection_cursor_scroll_or_geometry`, which fails the same way on 0.22.1. `RoadmapCommandsIT.test_same_extension_coalesces_large_selection_in_each_view_order` (20,000 files) runs in 0.57 s, against 0.69 s on 0.22.1 and 1.38 s in the review.
  - Plug-in integration: `fman_integrationtest.impl.plugins.test_plugin`, `fman_integrationtest.impl.plugins.test_favorites_plugin`, `fman_integrationtest.plugin_tests.test_directory_pane_listener`, `fman_integrationtest.plugin_tests.test_key_bindings` and `fman_integrationtest.plugin_tests.test_load_save_json`: 23 tests, 4 failures in `BatchFileRenamerPluginIT` (a column width off-screen), identical on 0.22.1.
  - Look: the documentation gallery (`python src\misc\generate_docs_screenshots.py --mode source`, 42 captures) on both builds: 32 pixel-identical, including the dual-pane view, filtering, selection, Select same extension, Directory Size, free space and the Everything panes. The other 10 differ only in content that changes per run: generated files' minutes, random renamer fields, the work folder path, the live process count, an elapsed time, the text caret and, once each, a hovered or current row that reruns of both builds did not reproduce.
  - Performance: `python src\performancetest\run.py suite --test pane.load.small --test pane.load.large --test refresh.small --test refresh.large --test filter.large --fixtures target\performance\fixtures --results target\performance\fspanearch003-final` passed (run `544571d6`); then `pane.load.*` twice and `refresh.*` once more, with 0.22.1 between them. `python src\misc\benchmark_listing.py --repeat 5` on both builds (0.22.1 with `--local` and `--archive`). Scratch probes in the session folder, not in the repository: the bulk lookup, the GIL heartbeat with long texts, archive memory, the C1 pane probe, the retained listing and the small-load stages. The table repeats the Implementer record's columns and adds the state after the review fixes:

    | Measurement                                       | Target             | 0.22.1                | This build           | After review fixes   | Met |
    | ------------------------------------------------- | ------------------ | --------------------- | -------------------- | -------------------- | --- |
    | Python objects, local `Listing`                   | ≤ 1 MiB            | 36.45 MiB             | 0.00 MiB; 0.13 shown | 0.00 MiB; 0.13 shown | Yes |
    | Python objects, archive `Listing`                 | ≤ 1 MiB            | 17.78 MiB             | 0.00 MiB; 0.13 shown | 0.00 MiB; 0.00 shown | Yes |
    | Python objects, 1,000,100 local entries           | ≤ 1 MiB            | ~182 MiB (derived)    | 0.00 MiB; 0.13 shown | 0.00 MiB; 0.13 shown | Yes |
    | Working set, `pane.load.large`                    | ≤ 125 MiB          | 155.0 MiB             | 117.3 MiB            | 116.9-119.2 MiB      | Yes |
    | First paint, `pane.load.large`                    | ≤ 57.78 ms         | 60.5 ms               | 58.6 ms              | 57.8-62.1 ms         | No  |
    | First paint, `pane.load.small`                    | ≤ 35.7 ms          | 37.7 ms               | 38.1 ms              | 38.7-40.8 ms         | No  |
    | `refresh.selection`                               | ≤ 24.29 ms         | 23.66 ms              | 23.69 ms             | 23.93 ms             | Yes |
    | Sort by Name: local                               | Unchanged          | < 0.1 ms              | 0.1 ms               | 0.1 ms               | Yes |
    | `Listing.create` plus Name sort: archive          | ≤ 40 ms            | 83.0 ms (58.2 + 24.8) | 27.6 ms              | 26.4 ms              | Yes |
    | `Listing.create` plus Name sort: 77 characters    | ≤ 75 ms            | 145.2 ms (plan)       | 48.1 ms              | 46.4 ms              | Yes |
    | Sort by Size: local; archive                      | ≤ 10 ms            | 21.0 ms; 76.6 ms      | 2.5 ms; 4.1 ms       | 2.5 ms; 4.0 ms       | Yes |
    | Sort by Modified: local; archive                  | ≤ 10 ms            | 54.9 ms; 56.5 ms      | 0.6 ms; 0.8 ms       | 0.7 ms; 0.9 ms       | Yes |
    | Sort by a Text extra: local; archive              | ≤ 10 ms            | 27.5 ms; 33.1 ms      | Not gauged           | 33.8 ms; 32.2 ms     | No  |
    | Sort by an Int extra: local; archive              | ≤ 10 ms            | 7.4 ms; 14.2 ms       | Not gauged           | 3.6 ms; 4.2 ms       | Yes |
    | Archive root load, without Qt                     | ≤ 135 ms           | 184.5 ms              | 141.0-144.0 ms       | 145.9 ms             | No  |
    | `filter.large`, first query (`report`)            | ≤ baseline + 20 ms | 103.5 ms              | 100.2 ms             | 98.7 ms              | Yes |
    | `filter.large`, other catalog queries             | ≤ baseline + 5 %   | 57.0-263.3 ms         | 52.7-262.3 ms        | 52.9-260.5 ms        | Yes |
    | Select 256 URLs among 200,000 entries             | One pass (review)  | 35.4 ms               | 340.5 ms             | 6.2 ms               | Yes |
    | Largest GIL hold, 3,072 texts of 2,000 characters | ≤ 5 ms             | Not applicable        | 7.4-7.7 ms (review)  | 4.1-4.7 ms           | Yes |

    - The Text extra and Int extra rows were added after the review; their 0.22.1 values come from the same session.
    - The `pane.load` misses are within the spread of 0.22.1 measured in the same session: first paint 59.0 ms (large) and 37.0 ms (small). The small folder's first paint follows the startup ordering described above; alternating harness children give 33.1 ms against 33.7 ms.
    - `refresh.selection` was 24.48 ms in the first suite run; the rerun gave 23.93 ms against 23.86 ms on 0.22.1. Refreshing the large folder peaks at 143.8 MiB against 181.9 MiB.
    - The archive root loads in 145.9 ms against 178.2 ms on 0.22.1 in the same session. The rest of the time is the zip provider's own pass over its members, which this task does not change.
    - More lookups among 200,000 entries: one URL in 1.3 ms (0.22.1: 35.2 ms, which builds a name dictionary first) and 20,000 URLs in 64.8 ms (88.8 ms).
  - **Archive process memory**, CelebA root with a warm member cache, three fresh processes: the loaded listing holds +16.2 to +18.3 MiB of working set (+17.4 to +19.6 MiB private), against +25.5 MiB (+29.4 MiB) on 0.22.1; the transient peak is 172-173 MiB against 145-157 MiB.
  - **1,000,100 entries**, the C1 probe on a regenerated disposable folder (deleted afterwards), this build twice and 0.22.1 once between them:

    | 1,000,100 entries       | 0.22.1       | This build        | After review fixes                  |
    | ----------------------- | ------------ | ----------------- | ----------------------------------- |
    | Load, settled           | 210-235 ms   | 197 ms (266 cold) | 202-215 ms (0.22.1: 213 ms)         |
    | Load, largest Qt gap    | 18.4-18.8 ms | 3.6-3.9 ms        | 1.8-5.0 ms (0.22.1: 11.9 ms)        |
    | Refresh, settled        | 162-178 ms   | 163-213 ms        | 164-169 ms (0.22.1: 165-171 ms)     |
    | Refresh, largest Qt gap | 10.3-11.6 ms | 10.8-13.1 ms      | 11.8-13.9 ms (0.22.1: 11.1-13.2 ms) |
    | Collections over 5 ms   | None         | None              | None                                |
    | Peak working set        | 657 MiB      | 381-388 MiB       | 374-381 MiB                         |
    | Settled working set     | 506 MiB      | 220 MiB           | 221 MiB                             |

    At this size Size sorts in 5.2 ms, Modified in 21.1 ms, an Int extra in 21.7 ms and a Text extra in 212.3 ms, all without the GIL.
  - **Not run**: `python build.py freeze` and `python build.py package`, the last gate before the task moves to Done.
    - Operator decision (2026-12-05): the task is closed with release v0.23.0 (commit `b4dc555`, annotated tag `v0.23.0`). Its release workflow runs `build.py test`, `freeze`, `smoke-everything` and `package` after checking `_items.pyd` against `items.sha256`. The plan links in the native crate's sources (`lib.rs`, `table.rs`, `python_table.rs`, `python.rs`, `Cargo.toml`) still name `Plan/FSPaneArch003.md`: they are part of the binary's source digest, so they change with the next change to the crate rather than in a rebuild of the released binary.
