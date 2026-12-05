# Filter Files 002: Native Filter Bar

Status: the first filtering step of [FSPaneArch005](FSPaneArch005.md) P5 (operator, 2026-12-05): the native Filter Bar on the display name, as today; column filtering comes later as typed terms in the same bar. Its condition is met: since v0.23.0 every source has a native table ([FSPaneArch003](../Done/FSPaneArch003.md)). The design below predates v0.23.0 and needs a revision before review: one path over the table (D2 is gone), the module `_items` and the filter spec model. D1 (host-owned loader) is done. Superseded status (2026-12-05, earlier): deferred until the native item table served every source.

The Filter Bar keeps its syntax, its matches and its cursor rule, but matching moves from Python `re`, one call per row, into the `_fsenum` Rust module. On a local NTFS/ReFS folder the kernel reads names straight from the folder's native table, without the GIL; other listings pass their names in slices. The slowest 200,000-entry query (260.8 ms today) should fall below the ≤ 100 ms target of [FSPaneArch005](FSPaneArch005.md). This is the second module of that plan, after [Directory Enumerator 001](../Done/DirectoryEnumerator001.md) and [002](../Done/DirectoryEnumerator002.md), and its first query kernel.

## Task & Guidelines

- **Goal**: Operator direction (2026-12-04): the current Filter Bar features and behavior on the new Rust architecture. Today [filter_pattern.py](../src/main/python/fman/impl/filter_pattern.py) compiles the text into `re` segments and [project](../src/main/python/fman/impl/model/listing.py) calls them for every row in Python. It then lowercases names one by one, again in Python, to find the cursor row. Directory Enumerator 001 named this task as the next one on its table ("Path to the Remaining Targets"). `filter.large` on the reference machine, version 0.22.0 (run `32b4c4d8`), median of three fresh processes:

  | Catalog query            | Text                | Paint, 0.22.0 |
  | ------------------------ | ------------------- | ------------: |
  | `substring-report`       | `report`            |      103.1 ms |
  | `prefix-common`          | `^common`           |       61.9 ms |
  | `suffix-txt`             | `.txt$`             |       72.8 ms |
  | `negative-tmp`           | `!tmp`              |      130.1 ms |
  | `repeated-wildcard-miss` | `?*?*?*?*?*?*?*?Z`  |      260.8 ms |
  | `repeated-star-miss`     | `a*a*a*a*a*a*a*a*Z` |      213.6 ms |
  | `literal-brackets`       | `\[draft\]`         |       56.1 ms |
  | `unicode-fold`           | `strasse`           |      123.0 ms |

- **Scope**:
  - **Included**:
    - A name-matching kernel in `src/main/rust/fsenum`: the Filter Bar pattern and the cursor prefix rule, over a native table or a tuple of names.
    - `compile_filter` also emits the parsed pattern as plain data for the kernel. `FilterMatcher` stays as the reference implementation, as `records()` did for the scanner.
    - Three callers move to the kernel: the Filter Bar predicate, the cursor row in `project()` and the select-by-pattern preview (`selection_preview`).
    - The `_fsenum` loader moves from Core to the host, because the Filter Bar is host code (decision D1).
    - Case tables generated from the shipped Python, Rust and parity tests, a rebuilt hash-verified binary, a kernel gauge and documentation.
  - **Excluded**:
    - Multiple terms ([FilterFiles003](FilterFiles003.md)), fuzzy Find, QuickTable and CSV filters and column filters (FSPaneArch005 P5).
    - The row map, the Qt commit, model-owned marks (F13) and the item store (P2).
    - New syntax, smart case or full case folding: `strasse` still does not match `straße`.
    - Filters added by plug-ins through `add_filter` keep the Python path.
  - **Compatibility**:
    - The same rows, in the same order, the same cursor row and the same status-bar count for every query and listing.
    - The `fman` plug-in API and [PlugIn.md](../PlugIn.md) are unchanged.
    - No production fallback from the kernel to the Python matcher, as the scanner has none.
- **Acceptance Criteria**:
  - **Speed**: every `filter.large` catalog query paints in ≤ 100 ms (median, three fresh processes). `filter.small` stays within 10 % of 8.31 ms.
  - **Kernel**: each catalog query over the 200,000-entry native table takes ≤ 10 ms in the gauge.
  - **Responsiveness**: the worst Qt heartbeat gap while filtering is no worse than 0.22.0 (17.8 ms). A GIL-held native slice takes ≤ 5 ms. A newer keystroke still replaces a running query (latest-wins).
  - **Parity**: the kernel equals `FilterMatcher` (entries and order) and the Python cursor rule on the catalog queries, the existing unit-test queries and a seeded random corpus. The corpus covers every syntax element, every `re` case-equivalence group, astral characters, lone surrogates and line breaks, on native tables and on tuples.
  - **Memory**: no state is kept per listing. An empty filter does no native work.
  - **Packaging**: one rebuilt `_fsenum.pyd`, hash-verified, with no new crates and the same imports (`python3.dll`, `KERNEL32.dll`, `api-ms-win-crt-*`). The frozen build loads it from its host location.

## Design Review

### Initial Design - Claude Opus 5.5

- Date: 2026_12_04
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Architecture & Data Flow**:
  - **Today, per keystroke**:
    1. Qt thread: `FilterBar._on_text_changed` calls `compile_filter(text)`, then the model's `update()`.
    2. View worker (`LatestJobs`), in `project()`: the Name order comes from the native table as an `array('I')`. The hidden-file filter is native (`_fsenum.without_attributes`). Then two Python loops run: the Filter Bar predicate per row, and the cursor search `display_names[entry].lower().startswith(prefix)`. The second loop reads every visible row when nothing matches, for example with `!tmp`. Then the row map is built and committed on Qt.
    3. Select-by-pattern runs `selection_preview` on its own worker, with the same per-row loop.
  - **After this task**: the two loops in step 2 and the loop in step 3 become kernel calls. Everything else stays: compilation on Qt, `LatestJobs`, the row map and the commit.
  - **Compile once, in Python**:
    - `compile_filter` keeps its tokenizer, anchors, negation, star rules and the literal fallback for an invalid range (decided by `re.error`, as today).
    - `FilterMatcher` gains one field, `program`, built from the same tokens as the `re` segments: `(negate, anchored_start, anchored_end, segments)`. Each segment is a tuple of atoms: an `int` code point (literal), `None` (`?`) or `(negated, members)` for a bracket class. `members` are the class members `_read_class` already collects, each marked as a member or as a range hyphen.
    - The kernel resolves ranges left to right, as `re` reads the generated class text: `[a-c-e]` is `a`–`c`, `-` and `e`.
    - `program` is plain tuples, so the kernel holds no Python object while the GIL is released.
  - **Kernel** (new `src/main/rust/fsenum/src/filter.rs`):
    - **Compile per call**: the program becomes segments of atoms. Each class becomes a set of folded code points. A range may span all of Unicode; the 255-character input limit bounds the work.
    - **Match one name**: segments left to right, each a leftmost search starting where the previous one ended, as `FilterMatcher.matches` does. Segments have a fixed length, so a name costs O(L × P), with no backtracking.
    - **Case rule (equal to `re.I`)**:
      - `fold(c)` is `_sre.unicode_tolower(c)`, a one-to-one map.
      - Two code points match when their folds are equal or share a group in `re._casefix` (50 entries in Python 3.14: `ı`, `İ` and `i`; `ſ` and `s`; `ς` and `σ`; ...).
      - A class matches when `fold(c)` is in its set; a negated class inverts that.
      - `?` matches any code point except `\n`.
      - `generate_unicode.py` writes these tables from the shipped Python, as it does for natural keys. Latin-1 names use a 256-entry fold table.
    - **Names in place**: Latin-1 bytes or UTF-16 units straight from the table's segments ([segment.rs](../src/main/rust/fsenum/src/segment.rs)). A surrogate pair is one code point; a lone surrogate is itself, as in Python's `surrogatepass` strings.
    - **No folded copy**: F14 asked for a folded name column built at the first filter. Folding is one table lookup per character, so no column is built or kept. Add one only if the gauge misses its bound.
    - **Cursor rule**: the first visible entry whose `str.lower()` starts with `text.lower()`. It uses the crate's existing `str.lower()` tables, including the final-sigma context.
  - **Entry points** ([python.rs](../src/main/rust/fsenum/src/python.rs)), shaped like `without_attributes`:
    - `match_names(source, order, program, rows, check) -> bytes`: the entries of `order` (a uint32 buffer) that match, in order. With `rows` true, their positions in `order` instead (for the preview).
    - `prefix_row(source, order, prefix, check) -> int | None`: the position in `order` of the cursor row.
    - `source` is a native table capsule or a tuple of `str`:
      - **Table**: the GIL is released for the whole call, which is bounded (≤ 10 ms).
      - **Tuple**: names are read in slices of 4,096 with the GIL held, and `check` is called between slices. Core's `Name.keys` slices `natural_keys` the same way today.
    - A malformed program or an entry out of range raises `ValueError`.
  - **Host wiring**:
    - **`FilterBar.snapshot_filter`**: the active predicate gains `filter_indices(listing, order, check)`, as the hidden-file filter has. It passes `listing._native` when it exists and `listing.labels` is None, else `listing.display_names`. A tuple order (non-native sort columns) becomes `array('I')` first.
    - **`project()`**: the cursor search calls `prefix_row`.
    - **`selection_preview`**: calls `match_names(..., rows=True)`. The selection session keeps `visible` as an `array('I')`.
    - **Inactive filter**: keeps `accept_all` and makes no native call.
  - **Module location (D1)**:
    - Today Core loads `_fsenum` ([windows/listing.py](../src/main/resources/base/Plugins/Core/core/fs/local/windows/listing.py)), and only Core imports it.
    - The loader moves to a small host module, `fman.impl.native`, with the same candidates: the frozen copy next to the module, then `src/main/rust/fsenum/_fsenum.pyd` in a checkout. Core imports `_fsenum` from there.
    - The frozen copy moves from `resources/Plugins/Core/core/fs/local/windows` to the host module's folder. `application.spec`, the `build.py package` check, the crate README and [DEVELOPMENT.md](../DEVELOPMENT.md) follow. The repository location of the binary is unchanged.
- **Alternatives Considered**:
  - **Faster Python**:
    - `str.find` on lowered names for plain literals and `endswith` for `.txt$` speed up literal queries, but not globs or classes.
    - They need lowered names: memory, and about 30 ms of `lower()` calls per listing.
    - They keep a second matcher in Python. Rejected.
  - **The `regex` crate**: a new dependency with its own case-folding tables, so parity would rest on two Unicode sources instead of one generated from Python. The segment design already avoids backtracking, and the pattern language is small. Rejected.
  - **Parsing the text in Rust**: duplicates the tokenizer and the literal fallback, which depends on `re.error`. Rejected; Python stays the single parser.
  - **A folded name column per listing (F14)**: about one name's bytes per entry, plus a lifetime to manage. Kept as a lever if the gauge misses its bound.
  - **The Python matcher for listings without a table (D2)**: two production paths. Large archives benefit too (CelebA: 202,604 entries). Rejected.
  - **Core supplies the kernel through a host hook (D1)**: the host would need a fallback when Core is not loaded (host unit tests), which means two paths. Rejected in favor of host ownership.
  - **Threads in the kernel**: the crate's workers could split the order. An FSPaneArch005 probe measured a native substring filter at 2.5-2.8 ms for 200,000 names. Single-threaded first; add threads only if the gauge asks for them.
- **Runtime Effects**:
  - **Startup**: unchanged; the module already loads with Core, and now loads from the host.
  - **Per keystroke**: compilation as today, plus one small tuple. One kernel call replaces each per-row loop.
  - **Memory**: no per-listing state. The output buffer holds 4 bytes per matching entry (0.8 MB at 200,000) and lives with the projection, as the order does.
  - **GIL**: released for the whole call on the table path; held at most 5 ms per slice on the tuple path.
  - **Cancellation**: latest-wins, as today. The table path is bounded; the tuple path checks between slices.
  - **Disabled path**: an empty filter makes no native call. No threads, timers or I/O are added.
- **Planned Tests**:
  - **Rust** (`python src\main\rust\fsenum\build_fsenum.py --test`):
    - Atoms, classes (ranges, negation, hyphen order), anchors, negation, star-only and empty patterns.
    - Every case group, `?` against `\n`, surrogates, and Latin-1 against UTF-16 names.
  - **Parity** (`fman_unittest.impl.test_filter_pattern`, `core.tests.fs.test_fsenum`):
    - The kernel against `FilterMatcher` and the Python cursor rule, on a native table from a temporary folder and on tuples.
    - The seeded corpus, every code point against each case group, and generated class strings against `re`.
  - **Qt**: `FilterBarIT`, `SnapshotFilterBarIT` and `PatternSelectionIT` pass unchanged, since the behavior does not change.
  - **Performance**:
    - `python build.py measure` (`filter.large`, `filter.small`) against 0.22.0.
    - A per-query kernel gauge in [benchmark_fsenum.py](../src/misc/benchmark_fsenum.py) on the 200,000-entry fixture.
  - **Packaging**: the hash check, `python build.py freeze` and `python build.py package` (operator approval). A frozen-build load check.
- **Decisions** (operator):
  - **D1, decided 2026-12-04**: the host owns the `_fsenum` loader ("whatever more modular and faster"). It is the more modular choice: the native engine becomes a host component that Core uses, and the host needs no fallback when Core is absent. Speed is the same either way, since both call the same native code.
  - **D2, open**: the Filter Bar in a pane showing a location without a native table: an archive (`zip://`, `7z://`, `tar://`), a network share or a FAT/exFAT drive (the `os.scandir` fallback), `drives://`, `network://` or a plug-in location (Everything, Process Pane). Either it uses the kernel over the listing's names (recommended: one path, and large archives such as CelebA get faster too), or it keeps the Python matcher there. Filters inside plug-ins and other windows are not affected either way.
  - **D3, note only**: [FilterFiles003](FilterFiles003.md) makes `rep 2024` show names that contain both words, in any order. When approved, it extends `program` and the kernel with terms instead of matching in Python. This task's kernel takes one expression.
- **Proposed Steps**, each with its own gate:
  1. **Kernel and tables** (Rust only): `filter.rs`, the case tables, Rust tests. Gate: Rust tests pass; the kernel gauge meets ≤ 10 ms per query on a native table.
  2. **Program and entry points**: `FilterMatcher.program`, `match_names`, `prefix_row`. Gate: parity suites pass.
  3. **Loader to the host** (D1). Gate: `core.tests.fs.test_fsenum` and the frozen-build load.
  4. **Wiring**: Filter Bar, `project()` and the preview. Gate: the Qt tests above pass.
  5. **Measure and package**: `filter.large` ≤ 100 ms, `freeze` and `package`, documentation and CHANGELOG.
