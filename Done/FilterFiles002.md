# Filter Files 002: Native Filter Bar

Status: Done (2026-12-06), released in 0.25.0. Superseded status (2026-12-06): Implementation reviews addressed: every finding fixed, with its test; see the [Final Implementation](#final-implementation). Awaiting the operator's approval to close. Superseded status (2026-12-05): Implemented, awaiting implementation review; see the [Implementer](#implementer---claude-opus-55) record. Superseded status (2026-12-05): Final Design consolidates both design reviews; awaiting the operator's approval to implement. The [Final Design](#final-design---claude-opus-55) supersedes the Revised Design, which replaced the Initial Design. Operator direction (2026-12-05): the same Filter Bar, only faster and adapted to the new foundation, compared with 0.22.1 and 0.24.0. It is the first filtering step of [FSPaneArch007](../Done/FSPaneArch007.md) P5. Since v0.23.0 every listing has a native table ([FSPaneArch003](../Done/FSPaneArch003.md)): D1 (host-owned loader) is done and D2 is gone. Superseded status (2026-12-05, earlier): deferred until the native item table served every source.

The Filter Bar keeps its syntax, its matches, its cursor rule and its count; only the matching moves. Today `project()` calls a Python `re` predicate for every row and lowercases names one by one to find the cursor row. After this task both are calls into `_items` over the display names stored in the listing's native table, without the GIL and without building a tuple of names. One path serves every location: local folders, archives, network shares and plug-in locations. The slowest 200,000-entry query paints in 258.0 ms on 0.24.0 (262.5 ms on 0.22.1); the target is ≤ 40 ms. This is the first query kernel of [FSPaneArch007](../Done/FSPaneArch007.md), after [Directory Enumerator 001](../Done/DirectoryEnumerator001.md) and [002](../Done/DirectoryEnumerator002.md).

## Task & Guidelines

- **Goal**: Operator direction (2026-12-04, revised 2026-12-05): "the same UX with just being faster and adapted to the new foundation". Typing in a pane filters it as today, in every location. Today [filter_pattern.py](../src/main/python/fman/impl/filter_pattern.py) compiles the text into `re` segments and [project](../src/main/python/fman/impl/model/listing.py) calls them for every row in Python. It then lowercases names one by one, again in Python, to find the cursor row. The comparison is with 0.22.1, the last release before the item tables, and 0.24.0, the current code.
  - **Baseline** (cold, filter tests revision 2): `filter.large` (200,000 entries, 77 characters on average, 12.5 % stored as UTF-16), paint median of three fresh processes. Both versions were measured in one session on 2026-12-05 with the same corrected harness, in worktrees of their tags (runs `36b16419` and `5885ad2c`). The first query is the first to read the names. It replaces the warm revision 1 baseline (runs `bb45ed51` and `600dc111`), whose figures were within 5 ms of these except 0.24.0's first query (99.9 ms warm).

  | Catalog query            | Text                |   0.22.1 |   0.24.0 |
  | ------------------------ | ------------------- | -------: | -------: |
  | `substring-report`       | `report`            | 102.7 ms | 112.7 ms |
  | `prefix-common`          | `^common`           |  63.4 ms |  58.7 ms |
  | `suffix-txt`             | `.txt$`             |  72.7 ms |  69.2 ms |
  | `negative-tmp`           | `!tmp`              | 130.3 ms | 126.8 ms |
  | `repeated-wildcard-miss` | `?*?*?*?*?*?*?*?Z`  | 263.0 ms | 261.9 ms |
  | `repeated-star-miss`     | `a*a*a*a*a*a*a*a*Z` | 210.2 ms | 213.7 ms |
  | `literal-brackets`       | `\[draft\]`         |  56.7 ms |  53.6 ms |
  | `unicode-fold`           | `strasse`           | 122.5 ms | 119.5 ms |

  | Measurement                                    |    0.22.1 |    0.24.0 |
  | ---------------------------------------------- | --------: | --------: |
  | Slowest `filter.medium` query (50,000 entries) |   66.6 ms |   64.9 ms |
  | Slowest `filter.small` query (256 entries)     |    9.2 ms |   13.5 ms |
  | Worst heartbeat gap after the first query      |   17.6 ms |   18.1 ms |
  | Peak working set, `filter.large`               | 181.1 MiB | 154.7 MiB |

  - **The first query's pause** (cold): two alternating runs of five fresh processes per version, `filter.large`. On 0.22.1 the medians were 34.7 and 34.4 ms: at least 8 of 10 processes paused two frames. On 0.24.0 they were 17.4 and 28.9 ms: one run stayed within a frame and at least 3 processes of the other paused 28.9-34.1 ms. The first query of 0.24.0 also builds the `display_names` tuple (9.2 ms, below).
  - **`filter.small`** is bimodal, about 6 or 13 ms per process for the same query, in both versions; three processes are too few to compare it. Over two alternating runs of five, 0.24.0's medians were 6.6 (`report`), 9.0-13.1 (`^common`), 8.7-8.9 (`.txt$`), 8.9-9.0 (`!tmp`), 1.8, 1.6, 6.3-6.8 (`\[draft\]`) and 1.3-1.4 ms.
  - **Where the time goes** (0.24.0, `project()` on the same 200,000-entry listing in one process, medians of five). The two Python loops are the whole cost; the Qt commit and paint add 8-16 ms per query. The first query of a listing also builds its `display_names` tuple (9.2 ms).

  | Query               | Predicate loop | Cursor loop | `project()` | Visible rows |
  | ------------------- | -------------: | ----------: | ----------: | -----------: |
  | `report`            |        82.1 ms |      1.6 ms |     83.9 ms |       24,999 |
  | `^common`           |        41.7 ms |      1.9 ms |     42.0 ms |       24,999 |
  | `.txt$`             |        47.0 ms |      4.8 ms |     53.6 ms |       49,995 |
  | `!tmp`              |        86.4 ms |     17.9 ms |    108.4 ms |      175,001 |
  | `?*?*?*?*?*?*?*?Z`  |       244.4 ms |      0.0 ms |    245.4 ms |            0 |
  | `a*a*a*a*a*a*a*a*Z` |       197.9 ms |      0.0 ms |    197.1 ms |            0 |
  | `\[draft\]`         |        41.6 ms |      1.6 ms |     44.6 ms |       24,999 |
  | `strasse`           |       112.9 ms |      0.0 ms |    112.9 ms |            0 |

- **Scope**:
  - **Included**:
    - Two text operators for the table's existing filter specs, on `DISPLAY_NAMES`: `'pattern'` (the Filter Bar text, matched as Python `re` matches it with `IGNORECASE`) and `'lower_prefix'` (the cursor rule). A new entry point, `first`, for the cursor row.
    - `compile_filter` also returns the parsed pattern as plain data (`FilterMatcher.program`). `FilterMatcher.matches` stays as the reference for parity tests, as `records()` did for the scanner.
    - Three callers move to the kernel: the Filter Bar predicate, the cursor row in `project()` and the select-by-pattern preview (`selection_preview`).
    - Case tables generated from the shipped Python, Rust and parity tests, a rebuilt hash-verified `_items.pyd`, a kernel gauge and documentation.
  - **Excluded**:
    - Multiple terms, column terms and an extended Filter Bar mode: [FilterFiles003](../Plan/FilterFiles003.md), after P6, P7 and P8 (operator, 2026-12-05). Fuzzy Find, QuickTable and CSV filters.
    - The Qt commit and paint, the row map and model-owned marks (F13).
    - New syntax, smart case or full case folding: `strasse` still does not match `straße`.
    - Filters added by plug-ins through `add_filter` keep their Python predicates.
  - **Compatibility**:
    - The same rows, in the same order, the same cursor row, the same status-bar count and the same select-by-pattern marks for every query and every listing.
    - The `fman` plug-in API and [PlugIn.md](../PlugIn.md) are unchanged.
    - No production fallback from the kernel to the Python matcher, as the scanner has none.
- **Acceptance Criteria** (updated by the Final Design):
  - **Speed**: in the suite with the corrected harness (paint median of three fresh processes), every `filter.large` query ≤ 40 ms and every `filter.medium` query ≤ 25 ms. Each `filter.small` query ≤ its 0.24.0 median plus the larger of 1 ms and 10 %. Measured with 0.22.1 and 0.24.0 in the same session, with the same corrected harness.
  - **Kernel**: in the gauge, on a cold 200,000-entry listing of the fixture, each catalog query ≤ 10 ms and each cursor call ≤ 5 ms (`!tmp` included), with hidden files shown and hidden.
  - **Responsiveness**:
    - After the first query, the worst heartbeat gap in `filter.large` is no worse than 0.22.1's (18.4 ms).
    - The cold first query: over ten processes per version (two alternating rounds of five), its median heartbeat gap is no worse than 0.22.1's, and no more processes pause longer than one frame (20 ms).
    - The GIL is held only to copy operands in and the result out, and to call `check`.
    - A slow query followed by a cheap edit: the cheap one starts within 15 ms of the edit.
  - **Parity**: the kernel equals the reference matcher (entries and order) and the Python cursor rule on:
    - the catalog queries and the existing unit-test queries;
    - a seeded random corpus covering every syntax element, every `re` case-equivalence group, astral characters, lone surrogates, line breaks, Latin-1 and UTF-16 storage and labels;
    - every bracket class of length 1 to 5 over a mixed alphabet;
    - each kind of atom against `re` on every code point.
  - **Memory**: filtering, the cursor and the preview build no `names`, `display_names` or `labels` tuple, and keep no state per listing. Matching builds no Python object per entry; the preview turns its matching rows into sets, as today. The `filter.large` peak working set is below 0.24.0's. An empty filter does no native work.
  - **Packaging**: one rebuilt `_items.pyd`, hash-verified, with no new crates and the same imports.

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
  - **Threads in the kernel**: the crate's workers could split the order. An FSPaneArch007 probe measured a native substring filter at 2.5-2.8 ms for 200,000 names. Single-threaded first; add threads only if the gauge asks for them.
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
  - **D3, note only**: [FilterFiles003](../Plan/FilterFiles003.md) makes `rep 2024` show names that contain both words, in any order. When approved, it extends `program` and the kernel with terms instead of matching in Python. This task's kernel takes one expression.
- **Proposed Steps**, each with its own gate:
  1. **Kernel and tables** (Rust only): `filter.rs`, the case tables, Rust tests. Gate: Rust tests pass; the kernel gauge meets ≤ 10 ms per query on a native table.
  2. **Program and entry points**: `FilterMatcher.program`, `match_names`, `prefix_row`. Gate: parity suites pass.
  3. **Loader to the host** (D1). Gate: `core.tests.fs.test_fsenum` and the frozen-build load.
  4. **Wiring**: Filter Bar, `project()` and the preview. Gate: the Qt tests above pass.
  5. **Measure and package**: `filter.large` ≤ 100 ms, `freeze` and `package`, documentation and CHANGELOG.

### Revised Design - Claude Opus 5.5

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

Replaces the Initial Design. The UX is the same; the kernel is rebased on the item tables of v0.23.0 and v0.24.0.

- **What Changed Since the Initial Design**:
  - **Every listing has a native table** ([FSPaneArch003](../Done/FSPaneArch003.md)): local folders, archives, network shares, drives and plug-in locations. D2 is gone; the tuple path, its slices and its GIL budget are dropped. The kernel reads display names in place: `Table::display_name` gives the label when the source has one, else the name.
  - **The module is `_items`**, loaded by the host (`fman.impl.native`): D1 is done. No loader or packaging move remains.
  - **The table already filters by plain-data specs**: `filter(table, order, (field, operator, operand))`, used by the hidden-file filter. The Filter Bar becomes one more operator on it instead of new `match_names` and `prefix_row` functions. Column terms ([FilterFiles003](../Plan/FilterFiles003.md)) will add operators and fields to the same entry point.
  - **The program comes from `re`'s own parser** instead of a second reading of the class syntax.
- **Architecture & Data Flow**:
  - **Per keystroke, after this task**:
    1. Qt thread, unchanged: `FilterBar._on_text_changed` compiles the text (`compile_filter`, now with `program`) and calls the model's `update()`.
    2. View worker (`LatestJobs`), in `project()`:
       - The Name order comes from the table (cached); the hidden-file filter is native, as today.
       - The Filter Bar predicate's `filter_indices(listing, order, check)` calls `listing._matching(order, program, check)` and gets an `array('I')`.
       - The cursor row is `listing._first_with_prefix(visible, prefix, check)`, a row or None.
       - The row map and the commit on Qt are unchanged.
    3. Select-by-pattern: `selection_preview` calls `listing._matching(visible, program, check, positions=True)` and gets the matching rows.
  - **Program** (Python, plain data, built once per keystroke):
    - `FilterMatcher` gains `program = (negate, anchored_start, anchored_end, segments)`, with the anchors exactly where `compile_filter` adds `\A` and `\Z` today.
    - A segment is a tuple of atoms: an `int` (a literal code point), `None` (`?`: any code point except a line break) or `(negated, ((first, last), ...))` (a bracket class; a single member is `(c, c)`).
    - Each segment comes from the regular expression text `compile_filter` already builds and compiles, read by `re._parser.parse(text, re.IGNORECASE)`. So ranges, hyphens and escapes mean exactly what they mean to `re`: `[a-c-e]` is `a`–`c`, `-` and `e`.
    - When `re.compile` fails (an invalid range such as `[z-a]`), the program is the literal fallback as today: the whole text as one literal segment.
    - Example: `^rep*[0-9]?.pdf$` gives `(False, True, True, ((114, 101, 112), ((False, ((48, 57),)), None, 46, 112, 100, 102)))`.
    - The program holds only tuples, `int`, `bool` and None, so the kernel holds no Python object while the GIL is released.
  - **Kernel** (`src/main/rust/items/src/filter.rs`, new):
    - **Compile per call**: at most 255 atoms. Each atom becomes a test on one code point, plus a 256-entry table for Latin-1 names.
    - **Case rule**: `re`'s `IGNORECASE` as its compiler emits it for these atoms. `fold(c)` is `_sre.unicode_tolower(c)`, a one-to-one map.
      - A cased literal `c` matches `x` when `fold(x)` is `fold(c)` or in its `re._casefix` group (50 entries in Python 3.14). An uncased literal matches only itself.
      - A class with a cased member matches `x` when `fold(x)` is the fold of a member: each range keeps its code points, plus the folds of its cased members and their groups. A class without a cased member tests `x` itself. Negation inverts.
      - `?` matches any code point except `\n`.
    - **The same matches as today**:

      | Pattern | Matches            | Does not match |
      | ------- | ------------------ | -------------- |
      | `i`     | `I`, `İ`, `ı`      |                |
      | `s`     | `S`, `ſ`           |                |
      | `σ`     | `Σ`, `ς`           |                |
      | `µ`     | `μ`                |                |
      | `[a-z]` | U+212A Kelvin sign | `é`            |
      | `?`     | Any one character  | A line break   |
      | `ss`    | `SS`               | `ß`            |

    - **Tables**: `generate_unicode.py` also writes the simple lowercase map (`_sre.unicode_tolower`, where it differs), the cased ranges (`_sre.unicode_iscased`) and the `re._casefix` groups, from the shipped Python. `--check` covers them, as it covers the natural-key tables.
    - **Match one name**: segments left to right, each the leftmost match from where the previous one ended, as `FilterMatcher.matches` does. Segments have a fixed length, so a name costs O(L × P) with no backtracking. The first segment is tried only at 0 when anchored; the last only at the end.
    - **Names in place**: Latin-1 bytes or UTF-16 units from the table's segments. A surrogate pair is one code point; a lone surrogate is itself, as in Python strings. Latin-1 names use the 256-entry tables only.
    - **Cursor rule** (`'lower_prefix'`): `str.lower()` of the display name starts with the typed text lowered by Python (`snapshot_prefix`, as today). It reuses the crate's `str.lower()` tables of the natural keys, final sigma included. A name is lowered only as far as the prefix needs, with the look-ahead final sigma needs; its first code point rejects most names. `İstanbul` lowers to `i̇stanbul` (one more code point) and `ΟΔΟΣ` to `οδος`, as in Python.
  - **Entry points** ([python_table.rs](../src/main/rust/items/src/python_table.rs)):
    - `filter(table, order, spec, check, positions) -> bytes`: the entries of `order` that pass, in that order; with `positions` true, their positions in `order` (the preview). Specs: `(ATTRIBUTES, 'none_of', mask)` as today and `(DISPLAY_NAMES, 'pattern', program)`.
    - `first(table, order, spec, check) -> int`: the position in `order` of the first entry that passes, or -1. Spec: `(DISPLAY_NAMES, 'lower_prefix', text)`.
    - **GIL**: released while matching. Taken back to call `check` only when WAKE (10 ms) has passed, as the scan does, so a slow pattern stays cancelable. A catalog query never calls it. Copying `order` in and the result out holds it, about 0.2 ms at 200,000 entries.
    - A malformed spec or program raises `ValueError` (unsupported filter); an entry out of range raises as today.
  - **Host wiring**:
    - [fman/listing.py](../src/main/python/fman/listing.py): `Listing._matching(order, program, check, positions=False)` and `Listing._first_with_prefix(order, prefix, check)`, host-private like `_without_attributes`, which passes the new arguments. A tuple order (a column sorted by `keys()`) becomes an `array('I')` first, as the hidden-file filter does.
    - [widgets.py](../src/main/python/fman/impl/widgets.py): the active `snapshot_filter` predicate gains `filter_indices`. An inactive filter keeps `accept_all` and makes no native call. `begin_selection` keeps `visible` as an `array('I')` copy instead of a tuple.
    - [model/listing.py](../src/main/python/fman/impl/model/listing.py): the cursor search in `project()` calls `_first_with_prefix`.
    - [filter_pattern.py](../src/main/python/fman/impl/filter_pattern.py): `selection_preview` calls `_matching(..., positions=True)`. `FilterMatcher.matches` has no production caller left and stays as the reference of the parity tests.
    - After this task no host code reads a whole `display_names` column while filtering: the three "only while" rows of FSPaneArch003's consumer table are closed.
  - **Threads**: one thread. If the gauge misses 10 ms, split `order` across the crate's threads, as `name_order` does.
- **Alternatives Considered**:
  - **Read the class syntax ourselves** (the Initial Design: members and the hyphen rule of `_read_class`): a second reading of `re` syntax that must agree with `re`. Rejected. `re._parser` is private, so a Python upgrade may change it; a unit test pins the opcodes the program uses (`LITERAL`, `ANY`, `IN` with `LITERAL`, `RANGE` and `NEGATE`), as `generate_unicode.py --check` pins the tables.
  - **Run `re`'s compiled code** (`re._compiler._code`) in Rust: exact by construction, but it ties the kernel to the numbering of `re`'s opcodes and is harder to read. Rejected.
  - **New functions per use** (`match_names`, `prefix_row`, the Initial Design): the table's spec model already exists, and column terms extend it. Rejected.
  - **Cancel by calling the kernel on chunks from Python**: positions would need their offsets fixed in a Python loop over the result. Rejected for `check` inside the call, as the scan does.
  - **A folded name column per table** (F14): memory per listing and a lifetime to manage; folding is one lookup per character. Kept as a lever if the gauge misses.
  - **The `regex` crate**: a dependency with its own case tables, so parity would rest on two Unicode sources. Rejected.
- **Runtime Effects**:
  - **Startup**: unchanged; the module loads already.
  - **Per keystroke**: compilation as today plus the program (well under 1 ms). Two native calls replace two Python loops. Expected `filter.large` paint: about 20-30 ms (8-16 ms of Qt, ≤ 10 ms of matching, ≤ 5 ms for the cursor).
  - **Memory**: no `display_names` tuple is built (200,000 strings of 77 characters, about 26 MiB). The result holds 4 bytes per visible entry and lives with the projection, as the order does.
  - **GIL**: released while matching; today the Python loops hold it, handing it over only at Python's switch interval.
  - **Cancellation**: latest-wins, as today; a slow pattern checks every WAKE.
  - **Disabled path**: an empty filter makes no native call. No threads, timers or I/O are added.
- **Planned Tests**:
  - **Rust** (`python src\main\rust\items\build_items.py --test`):
    - Atoms, classes (ranges, negation, hyphens), anchors, negation, star-only and empty programs, a malformed program.
    - Every case group, `?` against `\n`, surrogates, Latin-1 against UTF-16 names, labels.
    - The cursor rule: final sigma, `İ`, a prefix longer than the name.
  - **Parity** (`fman_unittest.impl.test_filter_pattern`):
    - The kernel against `FilterMatcher` and the Python cursor rule: the catalog queries, the existing unit-test queries and a seeded corpus, as listings with and without labels.
    - Each kind of atom against `re` on every code point whose case matters (those `fold` or `str.lower()` changes, their images and the `_casefix` members) plus U+0000-U+02FF, as a listing of one-character names.
    - The program's opcodes (the `re._parser` pin) and the literal fallback.
  - **Tables**: `core.tests.fs.test_items` (`UNICODE_VERSION` and `generate_unicode.py --check`).
  - **Qt** (`build._test_environment()`): `FilterBarIT`, `SnapshotFilterBarIT` and `PatternSelectionIT` pass unchanged, since the behavior does not change.
  - **Performance**:
    - `python src\performancetest\run.py suite --test "filter.*"` on this tree, 0.22.1 and 0.24.0, in one session.
    - A gauge in [benchmark_listing.py](../src/misc/benchmark_listing.py): each catalog query and its cursor call on the 200,000-entry fixture, with a heartbeat thread.
  - **Packaging**: `python src\main\rust\items\check_hashes.py`; `python build.py freeze` and `package` with operator approval.
- **Decisions** (operator):
  - **D1, done**: the host owns the module loader (FSPaneArch003).
  - **D2, gone**: every listing has a native table.
  - **D3, superseded** (operator, 2026-12-05): [FilterFiles003](../Plan/FilterFiles003.md) holds multiple terms, column terms and an extended Filter Bar mode that is opened on purpose rather than by typing. It comes after P6, P7 and P8 and extends `program` there.
  - **D4, proposed**: the acceptance targets above (≤ 40 ms and ≤ 25 ms), set from the measured split, instead of the plan-wide ≤ 100 ms.
- **Implementation**: one step (operator preference, FSPaneArch004), in this order, with one review at the end:
  1. Tables and kernel: `generate_unicode.py`, `filter.rs`, the spec operators and `first`, Rust tests.
  2. Program and host wiring: `FilterMatcher.program`, the `Listing` methods, the Filter Bar, `project()` and the preview; parity tests.
  3. Measure, record the binary and document: the suite with 0.22.1 and 0.24.0, the gauge, the crate [README](../src/main/rust/items/README.md) (module table), [docs/architecture.md](../docs/architecture.md) and CHANGELOG (Performance, against 0.22.1 and 0.24.0).
- **Validation Plan**:

  ```powershell
  python src\main\rust\items\generate_unicode.py --check
  python src\main\rust\items\build_items.py --test
  python src\main\rust\items\check_hashes.py
  python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.impl.test_filter_pattern', 'fman_unittest.test_listing', 'core.tests.fs.test_items'], env=build._test_environment()).returncode)"
  python -c "import build, subprocess, sys; q = 'fman_integrationtest.test_qt.'; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', q + 'FilterBarIT', q + 'SnapshotFilterBarIT', q + 'PatternSelectionIT'], env=build._test_environment()).returncode)"
  python src\performancetest\run.py suite --test "filter.*"
  python src\misc\benchmark_listing.py
  ```

### Review - GPT-6.2 Astra

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested before implementation. The revised placement is right: match the table's **display names**, preserve the supplied order and return indices to the existing projection. Keep the full sort order reusable, the matcher stateless and the journal outside the kernel. No second scanner, per-listing folded-name cache or FilterFiles003 syntax is needed. The issues below affect whether the speed and compatibility gates actually test the new path.

1. **High - The UI benchmark warms the column whose removal is being measured.** Before posting the first key, [search_ui.py](../src/performancetest/python/fman_performancetest/search_ui.py) reads `len(gui(widget.get_listing).names)`. On 0.24.0 this builds and retains all names; an unlabelled listing's `display_names` then reuses that tuple. On a fresh synthetic 200,000-row listing, `len(listing)` made zero materializations; the harness expression made one and took 12.24 ms. The reported paint times are useful **warm-name** baselines, not evidence about a user's cold first keystroke or the memory saved by the new path. Use `len(listing)` where supported, with `len(listing.names)` only on the old release, as the [pane harness](../src/performancetest/python/fman_performancetest/pane_rendering_benchmark.py) already does. Rerun with the same corrected harness on all three builds; separate first-key paint/heartbeat/peak memory from later queries. Independently guard against whole names **and labels** being read in the new filter/preview path. Do not rule out a cause of a cold pause from a prewarmed run.

2. **High - The proposed parser opcode list rejects ordinary valid input.** On the project's Python 3.14.7, `[!x]` parses as `NOT_LITERAL`, not `IN` with `NEGATE`; `^x$` contains `AT_BEGINNING_STRING` and `AT_END_STRING` operands of `AT`. Normalize the singleton negative literal and the *effective* anchors (or strip those anchors before parsing). Apply the existing whole-text literal fallback only for invalid user syntax; an unsupported internal opcode must fail a compatibility test, not silently change the user's matches. Pin `[!s]` against `s`, long s and a newline; `^*x*$` (neither anchor effective); and `!^*[z-a]$` (literal including `!`). For the Unicode oracle use safe unique raw keys and candidate characters as labels; test NUL directly in the pure kernel, not as a listing label. The proposed single-character **names** fixture cannot be built for NUL, `/`, `\` or `.`.

3. **High - Budget compilation and cancellation, not just scanning.** The input-length cap bounds the number of atoms, not the cardinality of a range or the work within one long UTF-16 label. Seven cold compilations of a legal 41-character query (eight `[A-\uffff]` classes plus one literal) took 19.94-20.16 ms **before visiting any row** in today's [compiler](../src/main/python/fman/impl/filter_pattern.py). This is existing Qt-thread work: adding a second parser pass does not give a sub-millisecond bound. Use the Python parser as the single syntax source; keep the compiled `re.Pattern` oracle out of the synchronous path if not needed in production. Keep wide classes as intervals plus generated case exceptions rather than expanding every code point per edit. Copy/validate Python operands under the GIL and do costly native preparation outside it. Check cancellation during preparation and long inner searches as well as between rows. Gate a slow valid edit immediately followed by a cheap one: the latest result must **start and paint promptly**, not merely discard the old result eventually. [LatestJobs](../src/main/python/fman/impl/model/listing.py) has one active view slot. If parallelism is later justified, preserve position order and have only the owning worker call the Python cancellation callback.

4. **High - Define the index units and the buffer boundary.** A plug-in can supply an order sequence, not necessarily a tuple or a native-width array. Passing `array('H', [1, 0])` directly to today's [native filter](../src/main/rust/items/src/python_table.rs) with a zero mask returned `[1]`; passing `array('I', [1, 0])` returned `[1, 0]`. The low-level function reads bytes as `uint32`; normalize foreign sequences **by value** at the host boundary for both operators. Preserve the hidden filter and arbitrary plug-in filters in registration order. Run `first` on the **final** visible vector: a hit at row `0` is valid, a miss `-1` becomes `None` before indexing and the entry to restore is `visible[row]`. A nonidentity fixture produced visible entries `[3, 0]`, preferred **entry 3 at row 0**. Test this with labels, a subsequent plug-in filter that removes the earlier hit and a miss. Do not merge the regex predicate with cursor-prefix matching: `i` matches `ıdata` under `re.I` but is not a lowercase prefix of it. Even the lowered prefix may exceed 255 code points (`İ` expands).

5. **Medium - The preview has a different result and memory contract from the pane filter.** [selection_preview](../src/main/python/fman/impl/filter_pattern.py) returns matching **visible row positions** and the resulting marks relative to the captured baseline. Empty input means **no preview matches, baseline unchanged**; `*` means all visible rows. For entries `[3, 0, 1]` and matching entries `3` and `1`, the positions are `[0, 2]`. Specify how the native buffer supplies both outputs and fast membership for the paint delegate; substituting an array for a set makes each paint membership test linear. Conversely, boxing 200,000 native positions into the two frozen sets for an empty baseline took 4.52 ms median and 22.09 MiB peak traced memory in a stand-alone conversion. The unchanged [row map and mark capture](../src/main/python/fman/impl/model/listing.py) can also allocate per row. Scope “no Python object per entry” to the matching path, or budget the additional work explicitly; don't silently expand the task to redesign marks. Add a dense-preview memory/input-latency check, separate from ordinary filtering.

6. **Medium - Pin the 0.24.0 journal handoff in the feature gate.** A filter edit is a projection, not a scan or an acknowledgement of file changes. Leave `Projection.order` complete, set only `visible` from matches and preserve the existing `recheck`, remap and sequence decisions. Extend the [pending-projection test](../src/integrationtest/python/fman_integrationtest/test_qt.py) with an actual filter edit: pause matching, report a same-name replacement on a weak-ID listing, supersede the query and settle. The replacement must not retain its mark, an untouched visible mark must survive and clearing the filter must recover the full order without a new scan merely for the filter. A pending preview Enter must not commit positions from the retired view. The existing tests exercise the pieces separately; a row-count assertion alone cannot detect a wrong selection.

- **Recommendation on D4**: Keep 40 ms large and 25 ms medium as proposed **paint** gates, not as demonstrated outcomes or guarantees for arbitrary patterns. Include a hidden-files-on/off control (the catalog UI run shows hidden files), an explicit small-query tolerance such as `baseline + max(1 ms, 10% of baseline)` and a specified statistic for comparing the ten cold first-key runs. Measure order conversion, native preparation, matching and cursor lookup separately before adding worker threads.
- **Validation Results**: Reviewed the 0.24.0 sources and revised plan. Seven reference-matcher tests and four focused offscreen Qt tests passed. The suite selector includes small, medium and large. Three read-only stdin probes checked parser output, lazy materialization, provider order width, cursor/preview parity and the local timings above. No new kernel exists yet; no release benchmark, Rust rebuild or packaging command was run. Exact commands:

  ```powershell
  python -B -
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.impl.test_filter_pattern'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'SnapshotFilterBarIT.test_keyboard_prefix_space_and_plain_status',q+'SnapshotFilterBarIT.test_a_report_while_a_projection_is_pending_still_drops_its_mark',q+'PatternSelectionIT.test_pending_enter_commits_exact_revision_and_deleted_pane_rejects_result',q+'PatternSelectionIT.test_live_preview_commits_only_on_enter_and_preserves_filter'],env=build._test_environment()))"
  python src\performancetest\run.py suite --test 'filter.*' --list
  git --no-pager diff --check -- Plan\FilterFiles002.md
  ```

### Review - Gemini 4 Neon

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested before implementation. Rebasing the Filter Bar and cursor search onto `_items` over `Table::display_name` with plain-data filter specs is clean, eliminates the 26 MiB `display_names` materialization and keeps the FilterFiles003 path open. The issues below simplify the parser and Unicode tables while closing edge cases in `'lower_prefix'`, `_items.filter` and cancellation.
- **Findings**: Independently audited the Revised Design against [filter_pattern.py](../src/main/python/fman/impl/filter_pattern.py), [widgets.py](../src/main/python/fman/impl/widgets.py), [model/listing.py](../src/main/python/fman/impl/model/listing.py), [listing.py](../src/main/python/fman/listing.py), [python_table.rs](../src/main/rust/items/src/python_table.rs), [keys.rs](../src/main/rust/items/src/keys.rs), [generate_unicode.py](../src/main/rust/items/generate_unicode.py), [search_ui.py](../src/performancetest/python/fman_performancetest/search_ui.py) and [benchmark_listing.py](../src/misc/benchmark_listing.py).
  - **Endorsed from GPT-6.2 Astra's review**: All six findings hold on inspection — in particular `search_ui.py` warming `listing.names` before the first key, `re._parser` emitting `NOT_LITERAL` and `AT`, the 20 ms `re.compile` stall on Qt for wide classes, `array('H')` slipping past `entries_of`, `selection_preview`'s frozenset/position contract and pinning the 0.24.0 journal handoff under filter edits.
  - **Additional findings**:
    1. **High - Drop `re._parser` and eager `re.compile` on the Qt thread**:
       `_read_class` in [filter_pattern.py](../src/main/python/fman/impl/filter_pattern.py) already extracts `negate` and `members` (`(char, escaped)`). Calling private `re._parser.parse` after `re.compile` couples the hot path to a CPython internal module, breaks on `NOT_LITERAL`/`AT` and keeps `re.compile`'s 20 ms stall for wide classes on the Qt thread. Probing a direct ~15-line left-to-right range pass over `_read_class`'s `members` (raising on `lo > hi` to trigger the existing literal fallback) matched `re._parser` across all **19,606** length 1–5 bracket combinations with **0 semantic mismatches**. Preserve two subtle edge cases from `compile_filter`: a trailing lone `\` is dropped during normal tokenization (`abc\` → `abc`, `\` → empty/match-all, `!\` → literal `!`) but kept by the literal fallback (`[z-a]\` matches `[z-a]\`); and empty `segments == ()` (`*`, `!*`, `^*$`) matches everything when `negate=False` and nothing when `negate=True`.
    2. **Medium - `_sre.unicode_iscased` is redundant, and class compilation is O(1,460) worst case**:
       Exhaustively verified across all 1,114,112 code points of Python 3.14.7: `_sre.unicode_tolower` is strictly idempotent (0 exceptions), differs from `c` for only **1,460** code points, and every folded target `fold(c)` with `fold(c) != c` is cased (`unicode_iscased(fold(c)) == True`, 0 exceptions). All 50 `re._casefix._EXTRA_CASES` keys and values are BMP, cased and fixed points of `fold`; across all 2,940 multi-case code points, `fold(x) in {fold(c)} ∪ _EXTRA_CASES[fold(c)]` matched `re.compile(..., re.I)` with **0 mismatches**. Therefore no `_sre.unicode_iscased` table or cased/uncased split is needed in `unicode.rs` or `filter.rs`: keeping raw class ranges as intervals and binary-searching the 1,460-entry `RE_FOLD` table plus 50-entry `_EXTRA_CASES` compiles even `[0-\U0010FFFF]` in microseconds. (Note also that `re._casefix` is a module whose mapping is `re._casefix._EXTRA_CASES`.)
    3. **Medium - Specify `'lower_prefix'` (`first`) streaming and Unicode boundary semantics**:
       Four edge cases must be specified and tested for `'lower_prefix'`:
       - **Prefix ending mid-expansion**: `'İ'` (U+0130) lowers to `[0x0069, 0x0307]`, so `'İ'.lower().startswith('i')` is `True`. Matching must advance code-point by code-point into `prefix` and succeed immediately once `prefix` is exhausted, even mid-expansion.
       - **Arbitrary `CASE_IGNORABLE` runs around `Σ` (U+03A3)**: track look-behind in O(1) (`preceded_by_cased: bool`, updated on every non-`CASE_IGNORABLE` code point) and scan forward past *all* consecutive `CASE_IGNORABLE` code points after `Σ` (not a 1-char peek).
       - **Surrogate pairs vs lone surrogates**: UTF-16 names must decode valid surrogate pairs to astral code points while preserving lone surrogates, so `'\U00010000'` does not match prefix `'\ud800'`.
       - **Empty and unlowered prefixes**: state explicitly that `'lower_prefix'` matches `name.lower().startswith(prefix)` verbatim (empty `prefix` returns `0` for non-empty `order`, `-1` for empty; uppercase ASCII never matches).
    4. **Medium - Keep `_items.filter` backward-compatible on optional arguments and specify `?` and GIL re-entry for `check`**:
       - Make `check` (default `None`) and `positions` (default `False`) optional in `_items.filter(table, order, spec[, check, positions])` (matching `_items.reconcile`), validate `PyCallable_Check` before releasing the GIL, and specify that re-acquiring the GIL every `WAKE` (10 ms) drops `Released`, calls `check()` with owned `Arc<Table>` / `Vec<u32>` only (never borrowed Python pointers), checks `PyErr_Occurred()` and re-releases.
       - Specify `?` unambiguously as "any code point except `\n` (`U+000A`)" everywhere — Python `re`'s `.` matches `\r`, `\x85`, `\u2028` and `\u2029` (verified), so phrasing it as "a line break" risks over-excluding them.
    5. **Low - Cold-listing gauge check in `benchmark_listing.py` and direct `predicate(listing, index)` calls**:
       - [benchmark_listing.py](../src/misc/benchmark_listing.py) also touches `scan().names`; the new filter gauge should run on a cold listing and verify that `names` / `display_names` slots remain unpopulated after filtering and cursor lookup.
       - Keep the active `FilterBar.snapshot_filter()` callable working if invoked directly as `predicate(listing, index)` (for unit tests or non-`filter_indices` callers).
- **Recommendations**:
  - Build `FilterMatcher.program` directly from `_tokenize` / `_read_class` without `re._parser`, and compile `FilterMatcher.segments` (`re.Pattern`) lazily on first `.matches()` call so production keystrokes never run `re.compile` on the Qt thread.
  - Omit `_sre.unicode_iscased` from `generate_unicode.py`; emit only the 1,460-entry `RE_FOLD` table and 50-entry `RE_EXTRA_CASES` table, and compile wide bracket classes as merged intervals via binary search over `RE_FOLD`.
  - Pin the four `'lower_prefix'` edge cases, `?` vs `\r`/`\u2028`/`\u2029`, trailing `\` normal vs fallback, and optional `(check=None, positions=False)` in the Final Design and parity tests.
  - **On D4**: Agree with Astra — keep ≤ 40 ms (`filter.large`) and ≤ 25 ms (`filter.medium`) as proposed paint gates on the corrected cold harness, with an explicit small-query tolerance (`baseline + max(1 ms, 10%)`) and hidden-files-on/off control.
- **Validation**:
  - Audited all referenced Python, Rust and benchmark files; ran four read-only Python 3.14.7 probes confirming: (1) `re._parser` opcodes (`NOT_LITERAL`, `AT`) and trailing-`\` fallback rules; (2) 0 semantic mismatches across 19,606 bracket classes between direct range parsing and `re._parser`; (3) `fold` idempotence, 1,460 diff entries, 0 uncased fold targets and 0 mismatches against `re.I` across all 2,940 multi-case code points; (4) `re` `.` excluding only `\n` (`U+000A`).
  - `git --no-pager diff --check -- Plan\FilterFiles002.md`.

### Final Design - Claude Opus 5.5

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Consolidated Design**: the Revised Design, with the changes below; the UX is unchanged. Review labels: A for GPT-6.2 Astra, G for Gemini 4 Neon.
  - **Program, from our own tokenizer** (G1, A2, A3):
    - `_tokenize` and `_read_class` yield structured atoms beside the regular-expression text they build today: a literal code point, `?` (any code point except U+000A) or a class `(negated, ((first, last), ...))`.
    - Class ranges are read left to right as `re` reads the generated text. A range hyphen, by `_read_class`'s existing rule, joins the members on either side unless the member before it already ended a range; then it is a literal `-`. `[a-c-e]` is `a`–`c`, `-` and `e`.
    - A range whose first member is above its last (`[z-a]`) selects today's literal fallback: the whole text, including any `!`, `^`, `$` and trailing `\`, as one literal segment. No other input fails: the generated text escapes everything else.
    - The rest is as today: a trailing lone `\` is dropped (`abc\` is `abc`; `\` alone matches every name). `*`, `^*$` and an empty program match every name; `!*` matches none.
    - `FilterMatcher` holds `program` and the regular-expression texts; `matches()` compiles the texts on its first call. No keystroke runs `re.compile`, so a wide class no longer stalls Qt (19.9-20.2 ms today for eight `[A-\uffff]` classes). `re` stays the independent reference of the parity tests, and `re._parser` is not used.
    - This reverses the Revised Design's rejection of reading classes ourselves. The class syntax is the Filter Bar's own; only the range rule is `re`'s, and the parity tests check it on every class up to length 5 (Gemini found 0 differences in 19,606).
  - **Case rule and tables** (G2, A3):
    - `fold` is `_sre.unicode_tolower`: it changes 1,460 code points and is idempotent. `re._casefix._EXTRA_CASES` links 50 folds (`i` and `ı`, `s` and `ſ`, `σ` and `ς`, ...).
    - A literal `c` matches `x` when `fold(x)` is `fold(c)` or one of its extra cases.
    - A class over ranges R matches `x` when `fold(x)` is in R, is the fold of a member of R that `fold` changes, or is an extra case of either; negation inverts. Ranges stay ranges: the folds of changed members come from a binary search of the 1,460-entry table, so even `[0-\U0010FFFF]` compiles in microseconds.
    - Verified against `re.IGNORECASE` on all 1,114,112 code points for 22 literals and 24 classes (both sigmas, `İ`, `ı`, `ſ`, the Kelvin sign, `µ`, `ß`, astral ranges, negated classes): 0 mismatches.
    - `generate_unicode.py` writes `RE_FOLD` (code point, fold) and `RE_EXTRA_CASES` from the shipped Python. It asserts what the kernel relies on (idempotence; extra cases are fixed points of `fold`), so a Python upgrade that breaks either fails generation. These private names are read only when generating, never at run time.
    - Per call, each atom becomes a 256-entry table for Latin-1 code points, plus its ranges and exceptions for the rest.
  - **Matching**: segments left to right, as `FilterMatcher.matches` does. Each segment scans for its most selective atom (a literal before `?`) and checks the others around it; anchored segments are tried only at the start or the end. UTF-16 names are decoded to code points in a reused buffer: pairs combined, lone surrogates kept.
  - **Cursor rule** (G3, A4):
    - `'lower_prefix'` is `display_name.lower().startswith(prefix)`, with `prefix` lowered by Python as today. It may exceed 255 code points (`İ` lowers to two).
    - The name is lowered on the fly with the crate's `str.lower()` tables. A match succeeds once `prefix` is used up, even inside an expansion (`İ` matches the prefix `i`).
    - Final sigma looks back through a flag and forward past every case-ignorable code point.
    - A surrogate pair is one code point, so `\U00010000` never matches the prefix `\ud800`. An uppercase prefix never matches, as in Python. An empty prefix makes no call (`project()` skips it).
  - **Entry points** (G4, A3):
    - `filter(table, order, spec[, check[, positions]])`, with `check` None and `positions` false by default, so today's calls are unchanged; `check` must be callable or None. New spec: `(DISPLAY_NAMES, 'pattern', program)`.
    - `first(table, order, spec[, check])`: the position of the first entry that passes, or -1. Spec: `(DISPLAY_NAMES, 'lower_prefix', prefix)`.
    - Under the GIL: `order` is copied and the program or prefix is read into Rust values and validated (`ValueError` when malformed).
    - Without the GIL: the atom tables are built and the names matched, holding only an `Arc` of the table and Rust buffers. Work is counted in code units; the clock is read about every 64 K units. Every WAKE (10 ms) the GIL is taken back to call `check`, whose exception ends the call, so a slow query gives way to the next edit within about 10 ms.
  - **Host boundary** (A4, A6, G5):
    - `Listing._entries(order)` turns any order, such as an `array('H')` or a tuple from a plug-in's `order()`, into an `array('I')` by value. `_without_attributes`, `_matching` and `_first_with_prefix` use it; Core's hidden-file filter drops its own conversion.
    - `project()` runs the filters in registration order (hidden files, the Filter Bar, plug-ins), then the cursor call on the final `visible`. A hit at row 0 counts, -1 becomes None and the preferred entry is `visible[row]`.
    - `Projection.order` stays the full sort order. A filter edit sets `visible` only and changes no `recheck`, remap or sequence decision.
    - The active Filter Bar predicate gains `filter_indices`; calling it per row still works through `matches()`.
  - **Preview** (A5):
    - `selection_preview` keeps its contract: empty text matches nothing and keeps the baseline; `*` matches every visible row.
    - With text, it calls `_matching(visible, program, check, positions=True)` and turns the positions into today's two sets (matching rows, new marks), so the paint delegate's lookup stays constant-time. `begin_selection` keeps `visible` as an `array('I')`.
    - At 200,000 matching rows the sets cost about 4.5 ms and 22 MiB; the gauge reports it. Marks are not redesigned.
  - **Benchmark harness** (A1, G5):
    - [search_ui.py](../src/performancetest/python/fman_performancetest/search_ui.py) counts entries with `len(listing)`, and with `len(listing.names)` only where a listing has no length (0.22.1), as the pane harness does. It records the working set and its peak right after the first query, which is the cold one.
    - The catalog's filter tests move to revision 2 (a changed measurement boundary); earlier filter results are not compared with the new ones.
    - The three builds run the same corrected harness in one session: this tree, plus temporary worktrees of v0.22.1 and v0.24.0 with the same harness change applied.
    - The gauge in [benchmark_listing.py](../src/misc/benchmark_listing.py) uses a fresh listing and checks that no column slot is set afterwards. It reports, per catalog query, the order conversion, the atom preparation, the matching and the cursor, with hidden files shown and hidden. It also reports a dense `*` preview and the time from a cancelling `check` to the return.
- **Review Decisions**:

  | Finding                                  | Decision                                                                                 |
  | ---------------------------------------- | ---------------------------------------------------------------------------------------- |
  | A1 The benchmark warms the names         | Accepted: cold first query, filter tests revision 2, three builds rerun with one harness |
  | A2 `re._parser` opcodes                  | Accepted; resolved by G1: no `re._parser`                                                |
  | A3 Compile cost and cancellation         | Accepted: no `re.compile` per key, ranges kept as ranges, `check` every WAKE             |
  | A4 Index units and the cursor row        | Accepted: orders converted by value; `first` on the final rows; -1 is None               |
  | A5 The preview contract                  | Accepted: positions become today's sets; the object rule covers matching only            |
  | A6 The journal handoff                   | Accepted: a Qt test with a paused filter edit                                            |
  | G1 Our tokenizer, lazy `re`              | Accepted                                                                                 |
  | G2 Fold and extra-case tables only       | Accepted; verified on every code point (0 mismatches)                                    |
  | G3 Cursor edge cases                     | Accepted; pinned in Rust and parity tests                                                |
  | G4 Optional arguments, `?`, GIL re-entry | Accepted                                                                                 |
  | G5 Cold gauge, direct predicate calls    | Accepted                                                                                 |
  | D4 Targets                               | Accepted with the small-folder tolerance and the first-key statistic                     |
  | Hidden files shown and hidden            | In the gauge, not a new suite test                                                       |
  | Threads in the kernel                    | Deferred: only if the gauge misses 10 ms                                                 |

- **Implementation Steps**: one step (as FSPaneArch004), in this order:
  1. Tables: `generate_unicode.py` (`RE_FOLD`, `RE_EXTRA_CASES`, the assertions) and the regenerated `unicode.rs`.
  2. Kernel: `filter.rs` (program, atoms, segments, `lower_prefix`) and its Rust tests, NUL and malformed programs included.
  3. Bindings: the `'pattern'` operator, the optional `check` and `positions`, and `first`.
  4. Python:
     - structured tokens, `program` and lazy `re`;
     - `Listing._entries`, `_matching` and `_first_with_prefix`;
     - the Filter Bar, `project()`, the preview and Core's hidden-file filter.
  5. Tests (below).
  6. Harness and gauge; measurements; the recorded binary.
  7. Documentation:
     - the crate [README](../src/main/rust/items/README.md) (module table, spec operators), [docs/architecture.md](../docs/architecture.md) and the performance README (filter revision 2);
     - CHANGELOG (Performance, against 0.22.1 and 0.24.0);
     - this plan's baseline, replaced by the cold measurements.
- **Validation Plan**:
  - **Parity** (`fman_unittest.impl.test_filter_pattern`):
    - The catalog and unit-test queries; the seeded corpus on listings with and without labels.
    - Every class of length 1 to 5 over `a`, `z`, `0`, `-`, `]`, `\`, `!`, `^` and an astral character.
    - Each kind of atom against `re` on every code point, as labels of a listing with safe raw names; NUL only in the Rust tests.
    - Pinned:
      - `[!s]` against `s`, `ſ` and a line break; `^*x*$`; `!^*[z-a]$`;
      - `abc\`, `\`, `!\` and `[z-a]\`; `*`, `!*` and `^*$`;
      - `?` against `\r`, `\x85`, `\u2028` and `\n`.
    - The cursor:
      - `İ` with the prefixes `i` and `i̇`; final sigma with case-ignorable runs; an astral character against a lone surrogate; uppercase;
      - a hit at row 0; a miss; a plug-in filter that removes the first hit.
    - An `array('H')` order and a tuple order. No column slot set after filtering, the cursor or the preview.
  - **Qt** (`SnapshotFilterBarIT`, `PatternSelectionIT`):
    - **Filter edit during a reported replacement**, on a listing without file IDs: a filter edit is paused in matching, a same-name replacement is reported and the edit is superseded. Then:
      - the replaced file loses its mark;
      - an untouched visible mark stays;
      - clearing the filter restores the full order without a scan.
    - A pending preview Enter never commits positions from a retired view.
    - A slow query, then a cheap edit: the cheap result commits.
  - **Commands**:

    ```powershell
    python src\main\rust\items\generate_unicode.py --check
    python src\main\rust\items\build_items.py --test
    python src\main\rust\items\check_hashes.py
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.impl.test_filter_pattern', 'fman_unittest.test_listing', 'core.tests.fs.test_items'], env=build._test_environment()).returncode)"
    python -c "import build, subprocess, sys; q = 'fman_integrationtest.test_qt.'; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', q + 'SnapshotFilterBarIT', q + 'PatternSelectionIT'], env=build._test_environment()).returncode)"
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/performancetest/python', '-p', 'test_*.py'], env=build._test_environment()).returncode)"
    python src\misc\benchmark_listing.py
    python src\performancetest\run.py suite --test "filter.*" --fixtures target\performance\fixtures --results <directory>
    python src\performancetest\run.py suite --test "filter.large" --repeat 5 --fixtures target\performance\fixtures --results <directory>
    ```

    The suite commands run on this tree and on the two worktrees in one session; the `--repeat 5` run twice per build, alternating, for the first-query statistic.

## Implementation

### Implementer - Claude Opus 5.5

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Changes**:
  - **Tables**: [generate_unicode.py](../src/main/rust/items/generate_unicode.py) writes `RE_FOLD` (1,460 pairs, from `_sre.unicode_tolower`) and `RE_EXTRA_CASES` (56 pairs, from `re._casefix._EXTRA_CASES`) and asserts fold idempotence and that extra cases are fixed points. [unicode.rs](../src/main/rust/items/src/unicode.rs) only gains the two tables.
  - **Kernel**: new [filter.rs](../src/main/rust/items/src/filter.rs):
    - `Atom` and `Program` mirror the plain-data program.
    - `Test` is an atom's 256-entry Latin-1 table plus its ranges and the sorted folds of changed members and extra cases.
    - `Units` matches Latin-1 (`[u8]`) and decoded UTF-16 (`[u32]`) names with one code path.
    - Each `Segment` scans for its anchor atom, the one that passes the fewest Latin-1 code points, with a slice scan, then checks the others around it.
    - `Matcher` runs the segments left to right, with the anchors and negation. `Prefix` is the cursor rule, with a Latin-1 fast path, reusing `keys::lower_into` and `keys::final_sigma` (now `pub(crate)`).
  - **Bindings** ([python_table.rs](../src/main/rust/items/src/python_table.rs), [python.rs](../src/main/rust/items/src/python.rs)):
    - Specs `(DISPLAY_NAMES, 'pattern', program)` for `filter` and `(DISPLAY_NAMES, 'lower_prefix', prefix)` for the new `first`; optional `check` and `positions`.
    - One `sweep` loop serves `filter` and `first`: it runs without the GIL, counts work in code units, reads the clock every 64 K units and takes the GIL back every 10 ms to call `check`.
    - A malformed spec raises `ValueError` (at most 4,096 atoms or class ranges); a `check` that is not callable raises `TypeError`. The unused `Table::without_attributes` is removed.
  - **Python**:
    - [filter_pattern.py](../src/main/python/fman/impl/filter_pattern.py): `_tokenize` yields `(kind, text, atom)`; `_read_class` also returns `(negated, ranges)`, with ranges read left to right by `_ranges`. `compile_filter` builds `program` beside the regular-expression texts, and `FilterMatcher` compiles them only when `matches()` is first called. An inverted range gives the literal-fallback program. `selection_preview` calls `_matching(..., positions=True)`.
    - [listing.py](../src/main/python/fman/listing.py): `_entries` converts any order to `array('I')` by value; `_matching` and `_first_with_prefix` (None when nothing matches) join `_without_attributes`.
    - [model/listing.py](../src/main/python/fman/impl/model/listing.py): `project()` finds the cursor row with `_first_with_prefix` on the final rows.
    - [widgets.py](../src/main/python/fman/impl/widgets.py): the Filter Bar predicate gains `filter_indices`, and its per-row path reads `display_name_at`. `begin_selection` keeps `visible` as an `array('I')`.
    - Core's hidden-file filter calls `_without_attributes` directly.
  - **Tests**:
    - [test_filter_pattern.py](../src/unittest/python/fman_unittest/impl/test_filter_pattern.py): new `NativeFilterTest`, 8 tests, covering the parity list of the Validation Plan:
      - the catalog and unit-test queries; a seeded corpus, with and without labels;
      - all 19,607 classes of 1 to 5 characters over `a`, `Z`, `-`, `]`, `\`, `!` and an astral character;
      - each kind of atom on every code point (a 1,114,111-entry label listing);
      - the pinned syntax; the cursor against `str.lower`, and after every filter, a plug-in filter included;
      - `array('H')` and tuple orders, with no column built;
      - cancellation and malformed specs.
    - Mutation checks: reading every hyphen as a literal, or dropping the start anchor, fails the tests. Four Rust tests cover segments, anchors and negation; the case rule; surrogates and NUL; and the cursor rule (`İ`, final sigma, a lone surrogate).
    - [test_qt.py](../src/integrationtest/python/fman_integrationtest/test_qt.py), `SnapshotFilterBarIT`:
      - `test_a_filter_edit_during_a_reported_replacement_keeps_the_right_marks`;
      - `test_a_slow_filter_query_gives_way_to_the_next_edit`.
    - The retired-view Enter case was already covered by `PatternSelectionIT` (`test_pending_enter_commits_exact_revision_and_deleted_pane_rejects_result`, `test_pending_enter_corrections_failures_and_late_results`), which pass unchanged.
  - **Harness and gauge**:
    - [search_ui.py](../src/performancetest/python/fman_performancetest/search_ui.py) counts with `len(listing)` and records the working set after each query's paint.
    - [catalog.yaml](../src/performancetest/catalog.yaml): filter tests at revision 2, catalog revision 17.
    - [benchmark_listing.py](../src/misc/benchmark_listing.py): `filter_gauge`.
  - **Documentation**:
    - the crate [README](../src/main/rust/items/README.md): Layout, Module, filter specs, program format, Change Rule command;
    - [docs/architecture.md](../docs/architecture.md); the [performance README](../src/performancetest/README.md) (filter revision 2);
    - [CHANGELOG.md](../CHANGELOG.md) (Changed, Performance).
  - **Binary**: `_items.pyd` rebuilt (654,848 bytes), recorded in `items.sha256`; same imports, no new crates.
- **Deviations**:
  - Final sigma reuses `keys::final_sigma`, which looks back over the name, instead of a look-back flag. Same results with one shared implementation; it runs only when a `Σ` is lowered.
  - The harness records the working set after every query, not only the first; this is more data at no cost to the measurement.
  - No new Qt test for the retired-view Enter: existing tests cover it (above).
  - The class test uses 7 characters, not the plan's 9. `z`, `0` and `^` are escaped like `a` in the generated class (`re.escape`), so they add no case; the seeded corpus still mixes them into classes. With 9, the test would take about 3.4 times as long.
- **Validation Results** (2026-12-05):
  - **Results** against the acceptance criteria. Suite runs: `36b16419` (0.22.1), `5885ad2c` (0.24.0) and `2f0fd3a7` (this tree), one session, the same harness. `filter.large` paint medians, in ms:

    | Query               | 0.22.1 | 0.24.0 | This tree |
    | ------------------- | -----: | -----: | --------: |
    | `report`            |  102.7 |  112.7 |      14.7 |
    | `^common`           |   63.4 |   58.7 |      12.7 |
    | `.txt$`             |   72.7 |   69.2 |      14.4 |
    | `!tmp`              |  130.3 |  126.8 |      18.7 |
    | `?*?*?*?*?*?*?*?Z`  |  263.0 |  261.9 |      10.6 |
    | `a*a*a*a*a*a*a*a*Z` |  210.2 |  213.7 |      11.0 |
    | `\[draft\]`         |   56.7 |   53.6 |      14.6 |
    | `strasse`           |  122.5 |  119.5 |       7.6 |

    | Criterion                                           | Target                        | Result                                                   |
    | --------------------------------------------------- | ----------------------------- | -------------------------------------------------------- |
    | Every `filter.large` query                          | ≤ 40 ms                       | 7.6-18.7 ms                                              |
    | Every `filter.medium` query                         | ≤ 25 ms                       | 2.9-10.7 ms (0.24.0: 17.0-64.9 ms)                       |
    | Every `filter.small` query, 10 processes            | 0.24.0 + max(1 ms, 10 %)      | Never above 0.24.0's median of the same round            |
    | Kernel matching, hidden files shown or hidden       | ≤ 10 ms                       | 2.94-9.28 ms; hidden within 0.1 ms; preparing < 0.01 ms  |
    | Cursor call                                         | ≤ 5 ms                        | ≤ 1.98 ms                                                |
    | Worst heartbeat gap after the first query           | ≤ 0.22.1's (17.6 ms)          | 14.5 ms                                                  |
    | First query: medians of two runs of five            | ≤ 0.22.1's (34.7, 34.4 ms)    | 10.8, 9.3 ms (0.24.0: 17.4, 28.9 ms)                     |
    | First query: processes above 20 ms                  | ≤ 0.22.1's (at least 8 of 10) | 0 of 10 (longest 13.7 ms)                                |
    | Peak working set, `filter.large`                    | < 0.24.0's (154.7 MiB)        | 136.7 MiB                                                |
    | Slow query cancelled                                | within about 15 ms            | the native call returns 10.8 ms after it starts (gauge)  |
    | Whole columns built by filtering, cursor or preview | none                          | none                                                     |

  - **Notes**:
    - `filter.small` in the three-process suite run was above the tolerance for three queries (`report` 12.6 against 6.6 ms). The query is bimodal (about 6 or 13 ms per process) in both versions, so it was rerun with two alternating runs of five per version. Every median of this tree was at or below 0.24.0's of the same round (for example `report` 6.4 and 6.6 against 6.6 and 6.6 ms).
    - The design's 18.4 ms responsiveness reference came from the warm revision 1 baseline. With the corrected harness 0.22.1 measures 17.6 ms, and this tree meets either.
    - Gauge on `flat-large-v1` (200,000 entries, `--repeat 7`):
      - The heartbeat gap while matching was at most 1.72 ms.
      - A dense `*` preview took 6.64 ms, with a 22.1 MiB traced peak.
      - A synthetic slow query takes 49.5 ms in full and is cancelled after 10.8 ms.
  - **Commands** (all passed; PowerShell reports exit code 1 for stderr output from passing runs):

    ```powershell
    python src\main\rust\items\generate_unicode.py --check
    . <session>\build_env.ps1; python src\main\rust\items\build_items.py --test        # 29 Rust tests
    python src\main\rust\items\check_hashes.py
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.impl.test_filter_pattern', 'fman_unittest.test_listing', 'core.tests.fs.test_items'], env=build._test_environment()).returncode)"
    python -c "import build, subprocess, sys; q = 'fman_integrationtest.test_qt.'; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', q + 'SnapshotFilterBarIT', q + 'PatternSelectionIT', q + 'SortedFileSystemModelIT'], env=build._test_environment()).returncode)"   # 87 tests
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt'], env=build._test_environment()).returncode)"   # 330 tests, 2 skipped
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/unittest/python', '-p', 'test*.py'], env=build._test_environment()).returncode)"   # 975 tests, 4 skipped
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/main/resources/base/Plugins/Core', '-p', 'test*.py'], env=build._test_environment()).returncode)"   # 589 tests, 8 skipped
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_integrationtest.impl.plugins.test_plugin', 'fman_integrationtest.impl.model.test___init__'], env=build._test_environment()).returncode)"   # 13 tests
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/performancetest/python', '-p', 'test_*.py'], env=build._test_environment()).returncode)"   # 135 tests, 1 skipped
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, r'src\misc\benchmark_listing.py', '--repeat', '7', '--local', r'target\performance\fixtures\flat-large-v1\data'], env=build._test_environment()).returncode)"
    python src\performancetest\run.py suite --test "filter.*" --fixtures target\performance\fixtures --results <directory>                    # each build
    python src\performancetest\run.py suite --test "filter.large" --repeat 5 --fixtures target\performance\fixtures --results <directory>   # twice per build, alternating
    python src\performancetest\run.py suite --test "filter.small" --repeat 5 --fixtures target\performance\fixtures --results <directory>   # twice, 0.24.0 and this tree, alternating
    python build.py doc
    ```

  - Not run: the full `python build.py test`, `freeze` and `package` (not requested).

### Implementation Review - Gemini 4 Neon

- Date: 2026_12_06
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Approved. The implementation matches the Final Design cleanly, addresses every design-review finding (direct tokenizer with lazy `re`, compact `RE_FOLD`/`RE_EXTRA_CASES` tables, GIL-released `sweep` with 10 ms cancellation, value-normalized `_entries`, cold benchmark harness and the 0.24.0 journal handoff test) and meets all acceptance criteria with wide headroom.
- **Findings**: Independently audited [filter.rs](../src/main/rust/items/src/filter.rs), [python_table.rs](../src/main/rust/items/src/python_table.rs), [python.rs](../src/main/rust/items/src/python.rs), [generate_unicode.py](../src/main/rust/items/generate_unicode.py), [filter_pattern.py](../src/main/python/fman/impl/filter_pattern.py), [listing.py](../src/main/python/fman/listing.py), [model/listing.py](../src/main/python/fman/impl/model/listing.py), [widgets.py](../src/main/python/fman/impl/widgets.py), [search_ui.py](../src/performancetest/python/fman_performancetest/search_ui.py), [benchmark_listing.py](../src/misc/benchmark_listing.py), tests and documentation. No correctness, memory-safety or GIL-safety bugs found; three minor non-blocking items noted:
  1. **Low - `Test::new` scans `RE_FOLD` per raw range before coalescing**: In [filter.rs](../src/main/rust/items/src/filter.rs), `Test::new` iterates over raw `ranges` without merging overlaps first. Real Filter Bar queries (`MAX_FILTER_LENGTH = 255`) are unaffected (51 wide classes took 0.92 ms; 1 class with 84 wide ranges took 0.81 ms), whereas a crafted `_items.filter` spec within `MAX_ATOMS` (100 atoms × 1,000 duplicate `(0, 0x10FFFF)` ranges) took 875.6 ms in `Matcher::new` without hitting `check`. Sorting and merging `ranges` before scanning `RE_FOLD` is a small future hardening that caps work at ≤ 1,460 entries per atom.
  2. **Low - Empty-segment decoding in `Matcher::matches`**: For `*`, `!*` or `^*$` (`segments.is_empty()`), `Matcher::matches` decodes UTF-16 names into `self.points` before `run()` returns `!self.negate`. An early `if self.segments.is_empty() { return !self.negate; }` avoids the unnecessary decode.
  3. **Low - Minor documentation nits**:
     - Final Design step 7 noted replacing the revision-1 baseline table in `## Task & Guidelines` with the cold revision-2 baseline, whereas the top table still shows the warm revision-1 figures and the cold comparison lives in `## Implementation -> Validation Results`.
     - [FSPaneArch007.md](../Done/FSPaneArch007.md) still marks `FSPaneArch004` as `done (unreleased)` even though it shipped in `0.24.0`, and the crate [README](../src/main/rust/items/README.md) still omits the optional `touched` argument on `reconcile` (pre-existing).
- **Required Changes**: None required before finalizing. Items 1–3 are optional cleanups (items 1–2 can wait for the next `_items` rebuild in FilterFiles003 so `_items.pyd` does not need an extra rebuild now).
- **Validation Results**:
  - `python src\main\rust\items\generate_unicode.py --check`: `unicode.rs matches Unicode 16.0.0`.
  - `python src\main\rust\items\check_hashes.py`: `_items.pyd matches its sources (items.sha256)`.
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', '-q', 'fman_unittest.impl.test_filter_pattern', 'fman_unittest.test_listing', 'core.tests.fs.test_items'], env=build._test_environment()).returncode)"`: **110 tests OK**.
  - `python -c "import build, subprocess, sys; q = 'fman_integrationtest.test_qt.'; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', q + 'SnapshotFilterBarIT', q + 'PatternSelectionIT'], env=build._test_environment()).returncode)"`: **58 tests OK**.
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-q', '-s', 'src/performancetest/python', '-p', 'test_*.py'], env=build._test_environment()).returncode)"`: **135 tests OK (1 skipped)**.
  - `python build.py doc`: Documentation built cleanly in 1.34 s.
  - Two read-only adversarial probes checking: 5,000 random long bracket classes + tricky multi-range/inverted/trailing-`\`/max-length classes (0 mismatches), multi-`CASE_IGNORABLE` final-sigma and 510-code-point cursor prefixes (0 mismatches), lazy `re` (`compile_filter` 0.015 ms avg for eight `[A-\uffff]` classes, `_reference` uncompiled), UTF-16 cancellation (12.3 ms on 32,767-unit labels), cold column slots on direct per-row predicates and malformed spec/argument validation.
  - `git --no-pager diff --check -- Plan\FilterFiles002.md`: clean.

### Implementation Review - GPT-6.2 Astra

- Date: 2026_12_06
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Changes requested. Native filtering on display names, the cold filter benchmark and the journal/selection handoff are worth keeping. The catalog measurements do not establish parity for every bracket range or the 15 ms handoff for all supported labels. The following findings use the source-matched binary.
- **Findings and Required Changes**:
  1. **High - A valid negated range marks an extra file.** With raw names `('\u0149', 'c', '\u02bc', '\U00010000')`, the released 0.24.0 matcher accepts rows `[0, 2, 3]` for `[\u02b0-\U00010000]`. The [native matcher](../src/main/rust/items/src/filter.rs) returns `[2, 3]`. For `[!\u02b0-\U00010000]`, [selection preview](../src/main/python/fman/impl/filter_pattern.py) consequently marks `[0, 1]`, not `[1]`. These escapes denote actual code points in the input; all four are legal filenames. The simple-fold interval rule misses CPython's `RANGE_UNI_IGNORE` behavior for a range crossing into the supplementary planes. Match the shipped interpreter for these ranges without changing BMP-only ranges or literals. Add the positive and negative case to native/reference parity and assert the preview's exact row set, not just its count.
  2. **High - A new edit can wait over 100 ms for cancellation.** [sweep](../src/main/rust/items/src/python_table.rs) charges the length of a name *after* matching it. The [segment search](../src/main/rust/items/src/filter.rs) can test many atoms at each candidate offset without charging that work or checking cancellation. A real `LatestJobs` lane, superseded 2 ms after starting the native call, took **19.7-19.8 ms** to start the cheap job for 1,500 labels of 240 Greek letters. For nine legal 16,000-letter provider labels it took **101.9-104.0 ms**. The patterns were ordinary literals: 115 or 240 repetitions of the label's letter followed by a different letter. The Qt supersession test substitutes a Python loop that calls `check`, so it cannot catch this native delay. Poll on bounded matching work *inside* a costly row and gate edit-to-next-job-start on the real lane. Keep the fast path for catalog inputs; asserting only that the old result was eventually discarded is insufficient.
  3. **Medium - Byte-valued plug-in orders are not converted by value.** The [plug-in contract](../PlugIn.md#columns) permits a sequence of indices. For a four-row column returning `bytes([3, 2, 1, 0])`, the scalar projection returned `[3, 2, 1, 0]`; applying the native `*` predicate raised `ValueError: order entry out of range`. In [the conversion helper](../src/main/python/fman/listing.py), `array('I', bytes_or_bytearray)` treats the input as packed storage, unlike `array('I', iter(order))`. Keep the fast path for a real `uint32` array and convert other index sequences element by element where needed. Test `bytes` and `bytearray` against the same nonidentity tuple for matches, positions and cursor lookup.
  4. **Medium - The filter-only benchmark revision changes the Fuzzy Find baseline too.** [search_ui.py](../src/performancetest/python/fman_performancetest/search_ui.py) now avoids the name read for *all* modes, but only filter workloads were versioned. Current-folder [Fuzzy Find indexing](../src/main/resources/base/Plugins/SearchFileFuzzy/search_file_fuzzy/indexer.py) reads `listing.names` during the separately timed `open`. On a 200,000-row listing, instrumentation recorded one names-column build before timing and zero inside indexing with the old setup; the new setup recorded zero before and one inside. Recursive Find's memory baseline can change even if it never needs those names. Keep the cold setup specific to `filter`, or explicitly revise the affected non-filter workloads before comparing their history.
  5. **Low - The developer gauge cannot finish on small folders.** In [filter_gauge](../src/misc/benchmark_listing.py), a sweep finishing before the heartbeat's second tick makes `max(...)` raise `ValueError`. Reproduced on both zero and three rows with `repeat=1`. Report an insufficient sample instead of a zero-duration gap; stop and join the heartbeat in `finally` so a failed measurement cannot leave its thread running.
- **Validation Results**: 110 focused unit tests and five offscreen Qt tests passed. The native source/binary pairing, generated Unicode tables and strict documentation build passed. Four `python -B -` stdin probes checked index-sequence conversion and the gauge, differential Unicode behavior against the 0.24.0 source, actual latest-job dispatch timing and preview/Fuzzy Find behavior. No application files were changed. The three-version paint suite, Rust rebuild, freeze and packaging were not rerun for this review.

  ```powershell
  python src\main\rust\items\check_hashes.py
  python src\main\rust\items\generate_unicode.py --check
  python -B -
  python -c "import build,subprocess,sys; sys.exit(subprocess.call([sys.executable,'-m','unittest','-q','fman_unittest.impl.test_filter_pattern','fman_unittest.test_listing','core.tests.fs.test_items'],env=build._test_environment()))"
  python -c "import build,subprocess,sys; q='fman_integrationtest.test_qt.'; sys.exit(subprocess.call([sys.executable,'-m','fman_integrationtest.qt_runner',q+'SnapshotFilterBarIT.test_a_filter_edit_during_a_reported_replacement_keeps_the_right_marks',q+'SnapshotFilterBarIT.test_a_slow_filter_query_gives_way_to_the_next_edit',q+'SnapshotFilterBarIT.test_keyboard_prefix_space_and_plain_status',q+'PatternSelectionIT.test_pending_enter_commits_exact_revision_and_deleted_pane_rejects_result',q+'PatternSelectionIT.test_live_preview_commits_only_on_enter_and_preserves_filter'],env=build._test_environment()))"
  python build.py doc
  git --no-pager diff --check -- Plan\FilterFiles002.md
  ```

## Final Implementation

- Date: 2026_12_06
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Final Summary**: every finding of both implementation reviews was checked against the code and the shipped interpreter. All of Astra's held; Neon's were right except one documentation note. Labels: A for GPT-6.2 Astra, N for Gemini 4 Neon.

  | Finding                                       | Checked                                                                                  | Fix                                                                                                                                                   |
  | --------------------------------------------- | ---------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
  | A1 A range past U+FFFF marks an extra file    | Reproduced: native `[2, 3]`, 0.24.0 `[0, 2, 3]`; the negated preview marked `[0, 1]`     | `RE_UPPER`: 98 folds whose `re` upper case does not fold back; a class range reaching past U+FFFF adds those whose upper case it holds                |
  | A2 A slow row delays the next edit            | Reproduced: 22.7 and 108.8 ms (nine labels of 16,000 letters)                            | Work counted in atom tests; a name tells the pacer every 4,096 units, so `check` also runs inside a name: 10.2 and 10.4 ms                            |
  | A3 `bytes` orders read as raw storage         | Reproduced: `ValueError`; 0.24.0's hidden-file filter had the same conversion            | `_entries` converts `bytes` and `bytearray` element by element                                                                                        |
  | A4 The cold setup changed Fuzzy Find's timing | True by the diff                                                                         | The cold count and the per-query memory apply to filter tests only                                                                                    |
  | A5 The gauge fails on small folders           | True by the code                                                                         | No gap is reported without two beats; the heartbeat stops in `finally`                                                                                |
  | N1 A crafted class prepares in 0.9 s          | Reproduced: 926 ms; Filter Bar texts take under 1 ms                                     | Ranges merged before use; at most 4,096 atoms and class ranges per program (`ValueError` above); the worst program under the cap prepares in 0.14 ms  |
  | N2 `*` decodes names                          | True                                                                                     | No decoding without segments                                                                                                                          |
  | N3 Documentation                              | The baseline note was wrong: the cold baseline was in place; the other two held          | [FSPaneArch007](../Done/FSPaneArch007.md) item 4: released in 0.24.0; the crate README lists `reconcile`'s `touched`                                  |

  - **A1 in detail**: for a range whose last code point is above U+FFFF, `re` emits `RANGE_UNI_IGNORE`. It matches `x` when `fold(x)` or `_sre`'s upper case of `fold(x)` (the first code point of `str.upper()`) is in the range. The folds already cover an upper case that folds back to `fold(x)`. The 98 that do not, such as `ŉ` (upper case `ʼ`) and `ﬀ` (`F`), are the new table, and all their upper cases are in the BMP. `generate_unicode.py` asserts that, and that `re`'s folding never crosses U+FFFF. Modelled in Python first, it equalled `re` on every code point for 13 classes; the shipped kernel's test checks every boundary where an upper case does not lower back. My Final Design's check had missed it: no tested range started between such a character and its upper case.
  - **A2 in detail**: `Matcher::matches` returns whether a name matches and the work it has not reported. `Segment::find` adds the atoms of each candidate and reports to the `Pace` once 4,096 units have built up; the sweep reports the rest once per entry. `Pacer` holds the GIL hand-over that `sweep` held before.
  - **A regression found and fixed while measuring**: the first build of these fixes was 18 % slower over the eight catalog queries (51.4 against 41.8 ms, alternating with a pre-fix binary rebuilt from a scratch copy, the same size as the recorded one). Halving the reports to the pacer did not help (49.1 ms). Restoring the linear range search did (43.8 against 42.8 ms): `in_ranges` runs for every non-Latin-1 code point of a UTF-16 name, and a class has one or two ranges. The rest, about 0.5 ms on the two nine-segment queries, is the work accounting that bounds cancellation.
  - **Tests**:
    - `test_a_range_reaching_past_the_bmp_also_matches_by_upper_case`: every boundary where an upper case does not lower back, crossing, negated and BMP-only, against `re`; the preview's exact rows and marks for A1's example.
    - `bytes` and `bytearray` orders in `test_orders_of_any_width_and_no_whole_column`.
    - A native call on nine labels of 16,000 letters stops within 50 ms (0.2 s in full).
    - Programs over the cap raise.
    - Rust: the upper-case rule, merged ranges and `a_pace_stops_matching_inside_a_name` (30 tests).
    - `test_a_slow_filter_query_gives_way_to_the_next_edit` now runs the real native call under the real lane's `check`. It edits right after a call of `check` and requires the next job to start within 50 ms.
    - Run against the unfixed binary first, A1's test, the native cancellation bound (108 ms) and the Qt bound (192 ms) failed.
  - **Documentation**:
    - [CHANGELOG.md](../CHANGELOG.md): `Fixed` for `bytes` orders (released in 0.24.0's hidden-file filter); matching 3 to 10 ms.
    - The crate [README](../src/main/rust/items/README.md): `RE_UPPER`, the cap, cancellation inside a name and `reconcile`'s `touched`.
    - The [performance README](../src/performancetest/README.md): the other search modes keep their setup.
  - **Binary**: `_items.pyd` rebuilt (666,112 bytes), recorded in `items.sha256`; same imports.
- **Validation Results** (2026-12-06):
  - **Gauge** (`flat-large-v1`, `--repeat 7`):
    - Matching: 3.02-9.72 ms with hidden files shown and 2.77-9.74 ms hidden; preparation under 0.01 ms.
    - Cursor ≤ 2.05 ms; worst heartbeat gap 1.57 ms.
    - Dense preview 5.79 ms (22.1 MiB traced).
    - The synthetic slow query: 52.9 ms in full, cancelled after 10.1 ms.
    - No whole column built.
  - **Suite on this tree** (runs `b680b90f`, `ef9fa467`, `e3c68302`), against the Implementer's `2f0fd3a7`:
    - `filter.large` paint 8.2-18.6 ms (before the fixes: 7.6-18.7 ms); `filter.medium` 3.0-10.9 ms; `filter.small` 1.0-9.5 ms.
    - Worst later gap 14.8 ms; peak working set 137.3 MiB.
    - First query: medians 9.7 and 10.4 ms over two runs of five, none above 20 ms (longest 14.5 ms).
    - The 0.22.1 and 0.24.0 comparison in CHANGELOG is unchanged.
  - **Flaky test**: `test_real_file_and_directory_metadata_agree_without_recursion` (directory listing benchmark harness) failed twice in full discovery and passed five times alone. It compares a folder's time from `stat()` with the parent's listing right after writing into the folder, and NTFS updates the parent's copy lazily. Not related to this task; no file of it changed.
  - **Commands** (all passed except that flake; PowerShell reports exit code 1 for stderr output from passing runs):

    ```powershell
    python src\main\rust\items\generate_unicode.py
    python src\main\rust\items\generate_unicode.py --check
    . <session>\build_env.ps1; python src\main\rust\items\build_items.py --test        # 30 Rust tests
    python src\main\rust\items\check_hashes.py
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.impl.test_filter_pattern', 'fman_unittest.test_listing', 'core.tests.fs.test_items', 'core.tests.fs.test_columns'], env=build._test_environment()).returncode)"   # 129 tests
    python -c "import build, subprocess, sys; q = 'fman_integrationtest.test_qt.'; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', q + 'SnapshotFilterBarIT', q + 'PatternSelectionIT', q + 'SortedFileSystemModelIT'], env=build._test_environment()).returncode)"   # 87 tests
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt'], env=build._test_environment()).returncode)"   # 330 tests, 2 skipped
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/unittest/python', '-p', 'test*.py'], env=build._test_environment()).returncode)"   # 976 tests, 4 skipped
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/main/resources/base/Plugins/Core', '-p', 'test*.py'], env=build._test_environment()).returncode)"   # 589 tests, 8 skipped
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_integrationtest.impl.plugins.test_plugin', 'fman_integrationtest.impl.model.test___init__'], env=build._test_environment()).returncode)"   # 13 tests
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/performancetest/python', '-p', 'test_*.py'], env=build._test_environment()).returncode)"   # 135 tests: 135 passed with the first fix build, the flake above twice with the final one
    python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, r'src\misc\benchmark_listing.py', '--repeat', '7', '--local', r'target\performance\fixtures\flat-large-v1\data'], env=build._test_environment()).returncode)"
    python src\performancetest\run.py suite --test "filter.*" --fixtures target\performance\fixtures --results <directory>
    python src\performancetest\run.py suite --test "filter.large" --repeat 5 --fixtures target\performance\fixtures --results <directory>   # twice
    python build.py doc
    ```

  - Not run: the full `python build.py test`, `freeze` and `package` (not requested).
