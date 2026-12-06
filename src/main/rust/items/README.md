# `_items`: Native Item Tables

`_items.pyd` holds the item table behind every `fman.listing.Listing`
([Done/FSPaneArch003.md](../../../../Done/FSPaneArch003.md)). Core's local file
system fills tables by scanning NTFS and ReFS folders
([Done/DirectoryEnumerator001.md](../../../../Done/DirectoryEnumerator001.md));
every other provider builds one from Python columns through `Listing.create`.
A table stores the entries once, with their Name order; Python objects are
created only for what is read. The host loads the module
(`fman.impl.native`); Core and the listing import it from there.

- Rust, no crate dependencies. The CPython limited API (abi3, Python 3.12+)
  and kernel32 are declared by hand and imported with `raw-dylib`.
- The module imports only `python3.dll`, `kernel32.dll`, `ntdll.dll`,
  `msvcrt.dll` and `api-ms-win-core-synch-l1-2-0.dll`. The Rust standard
  library and the MinGW-w64 runtime are linked statically; their notices are in
  [licenses](../../resources/base/licenses/README.md).
- The committed binary is paired with its sources by SHA-256 in
  `items.sha256` and stored with Git LFS.

## Layout

| File                            | Role                                                                                    |
| ------------------------------- | --------------------------------------------------------------------------------------- |
| `src/segment.rs`                | The table: 4096-entry segments, texts, values and the lazy name index                   |
| `src/table.rs`                  | Queries: Name order of a built table, sort by any field, filters, equality, reconcile   |
| `src/pipeline.rs`               | Scans: opening, scope, the reader and decoder threads (E), the key builders and sort    |
| `src/python.rs`                 | The module: the scan's calling thread, the GIL hand-over and the test hooks             |
| `src/python_table.rs`           | Building a table from Python columns, with the value rules, and reading it back         |
| `src/record.rs`                 | Record validation, as `records()` in `listing.py`                                       |
| `src/keys.rs`, `src/unicode.rs` | Natural keys, as `fman.impl.util.natural.natural_key`                                   |
| `src/sort.rs`                   | The Name order: directories first, keys, then entry order                               |
| `src/filter.rs`                 | The Filter Bar: pattern atoms with `re`'s case rule, segments and the cursor rule       |
| `generate_unicode.py`           | Writes `src/unicode.rs` from the running Python's Unicode database and `re` case tables |

A folder of up to four kernel batches (60 KiB each) is read, keyed and sorted
on the calling thread. Larger folders use a reader thread, a decoder thread,
two key builders and, for the final sort, up to eight threads; all are joined
before `scan` returns. A table built from Python columns builds its keys on up
to eight threads. The sort splits a bucket of keys that holds more than one
thread's share again, after the bytes its keys share, so a folder of one stem
(`IMG_2024...`) still sorts on every thread. Column tuples hold only `str`,
`int`, `float`, `bool` and None, so they are not tracked by Python's garbage
collector, which would otherwise visit every item once after a read.

Values: sizes, dates (Unix nanoseconds), attributes and integer extras are
64-bit integers; a missing size or date is `i64::MIN`. Texts are Latin-1 when
every UTF-16 unit is below 256, else UTF-16LE, so equal texts have equal bytes.
The rules for Python values are at the top of `python_table.rs`.

Kernel calls use a buffer below 64 KiB on purpose. While a folder's files have
recently been created, read or opened, a call with 64 KiB or more on NTFS is
1.4 to 2.4 times slower per record and a smaller call is not; ReFS has no such
step. `BUFFER_BYTES` in `pipeline.rs` has the measurements. Compare builds on
the same folder in the same state, alternating.

## Toolchain

- Rust `1.99.1` (`stable-x86_64-pc-windows-gnu`, host and target
  `x86_64-pc-windows-gnu`), with its `rust-mingw` component.
- A MinGW-w64 GCC on `PATH` (the C environment of the operator's setup), for
  its `dlltool` and `as`: `raw-dylib` imports need them to make import
  libraries, and the toolchain's self-contained folder has no assembler. With
  them, a clean build reproduces the recorded binary byte for byte.
- `build_items.py` refuses another `rustc` release. It links with the
  toolchain's own self-contained MinGW-w64 (`-C link-self-contained=yes`), so
  the MinGW on `PATH` never links the module.
- Build output goes to `target/items`.

## Build, Test and Record

From the repository root, in the `RoyiFileManager` environment:

```powershell
python src\main\rust\items\build_items.py --test
python src\main\rust\items\check_hashes.py
```

`--test` runs `cargo test` first. The build checks the module's DLL imports
(`python3.dll`, `kernel32.dll`, `msvcrt.dll`, `ntdll.dll` and
`api-ms-win-core-synch-l1-2-0.dll` only), copies it to `_items.pyd` and writes
`items.sha256`. `std::collections::HashMap` with its default hasher imports
`bcryptprimitives.dll` for its random seed, so the crate uses sorted vectors
instead. `--no-record` builds without touching either. The linker writes no build time
(`--no-insert-timestamp`), and the standard library's source paths are named
`/rustc/<commit>` whether or not the `rust-src` component is installed. So
rebuilding unchanged sources gives the recorded binary byte for byte, on any
machine, from any folder, with CRLF or LF line endings. The source digest covers
`Cargo.toml`, `Cargo.lock`, `build_items.py`, `generate_unicode.py` and
`src/*.rs`, with CRLF normalized to LF. `check_hashes.py` reports a Git LFS
pointer as such. `build.py` checks the pairing in `test`, `freeze` and
`package`, and that the frozen copy is identical.

## Change Rule

`listing.py` trusts the scanned tables without re-validation, so every change
to the sources needs, before the binary is recorded:

```powershell
python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'core.tests.fs.test_items', 'core.tests.fs.test_columns', 'fman_unittest.test_listing', 'fman_unittest.impl.test_filter_pattern'], env=build._test_environment()).returncode)"
python src\misc\benchmark_items.py "<large folder>" C:\Windows\System32 C:\Users
python src\misc\benchmark_listing.py
```

`benchmark_items.py` compares the scan with a pure-Python reference (kernel
batches, `records()`, `os.stat` for links, `sorted()` over `natural_key`) and
prints the timings. `benchmark_listing.py` measures what a `Listing` holds and
costs: scan, `Listing.create`, the sort of each Core column and the Python
memory a listing keeps, on a local folder and an archive root; it runs on older
builds too. Benchmarks in `cargo test` are ignored by default:

```powershell
$env:ITEMS_BENCH = '<large folder>'
cargo test --release --manifest-path src\main\rust\items\Cargo.toml bench -- --ignored --nocapture --test-threads=1
```

Run `cargo` directly with the environment `build_items.py` sets
(`CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER`, `RUSTFLAGS`, `CARGO_TARGET_DIR`).

When the shipped Python's Unicode database or `re` module changes, run
`python src\main\rust\items\generate_unicode.py` (`--check` reports whether
`src/unicode.rs` is current); `core.tests.fs.test_items` compares
`UNICODE_VERSION` with `unicodedata.unidata_version`. The script also writes
`re`'s case tables (`RE_FOLD`, `RE_EXTRA_CASES`, `RE_UPPER`) and fails if they
lose a property the Filter Bar relies on.

## Module

`fman.listing` is the module's only Python client besides Core's scanner.
Tables are capsules; entry orders are `bytes` of native-endian `uint32` entry
indices. Fields are the module constants `NAMES`, `DISPLAY_NAMES`, `IS_DIR`,
`SIZES`, `MTIMES_NS`, `ATTRIBUTES`, `CREATED_NS`, `IDENTITIES`, `LABELS` and
`EXTRA + i` for provider column `i`.

| Function                                                                  | Use                                                                                    |
| ------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| `scan(path, join_prefix, link_tags, check_canceled, previous)`            | `(scope, table)` of a folder; `None` outside the native scope; `previous` if unchanged |
| `build(names, is_dir, sizes, mtimes_ns, attributes, created_ns, ...)`     | A table from Python columns, validated; also takes `identities`, `labels`, `extras`    |
| `count(table)`                                                            | The number of entries                                                                  |
| `column(table, field)`                                                    | A whole column: a tuple, `bytes` for `IDENTITIES`, None for missing `LABELS`           |
| `get(table, field, index)`                                                | One value                                                                              |
| `sort(table, field, ascending, overlay)`                                  | Every entry in display order; for `SIZES`, folders sort by `overlay`                   |
| `filter(table, order, (field, operator, operand)[, check[, positions]])`  | The entries of `order` that pass, or their positions in `order`; operators below       |
| `first(table, order, (field, operator, operand)[, check])`                | The position in `order` of the first entry that passes, or -1                          |
| `folders(table)`                                                          | The folder entries, in Name order                                                      |
| `find(table, name)`                                                       | The entry named `name`, or -1; the first call builds the name index                    |
| `equal(table, other)`                                                     | Whether two tables hold the same entries, labels and extras                            |
| `reconcile(previous, current[, touched])`                                 | `fman.listing.reconcile` on tables; `touched`: the names changed since `previous`      |
| `natural_keys(names, is_dir, ascending)`                                  | Name sort keys (tests: the reference check over every code point)                      |
| `parse_batches(batches, link_tags)`                                       | Decoding on given buffers, read back through a table (tests)                           |

Filter specs (`first` takes only `'lower_prefix'`; `filter` takes the others):

| Spec                                      | Passes when                                                                     |
| ----------------------------------------- | ------------------------------------------------------------------------------- |
| `(ATTRIBUTES, 'none_of', mask)`           | The entry has none of the bits of `mask`                                        |
| `(DISPLAY_NAMES, 'pattern', program)`     | The display name matches a Filter Bar program, as `re` with `IGNORECASE`        |
| `(DISPLAY_NAMES, 'lower_prefix', prefix)` | `display_name.lower().startswith(prefix)`: the Filter Bar's cursor row          |

A program is `(negate, start, end, segments)`, built by
`fman.impl.filter_pattern.compile_filter`: `start` and `end` anchor the first
and last segment, and each segment is a tuple of atoms, matched in order with
any text between segments. An atom is a code point (a literal), None (`?`: any
code point but a line feed) or a class `(negated, ((first, last), ...))`.
Malformed specs, and programs of more than 4,096 atoms and class ranges, raise
`ValueError`.

`order` is a buffer of `uint32` entry indices (`bytes` or `array('I')`).
Matching runs without the GIL and counts its work in code points and atom
tests. When `check` is given, it is called with the GIL about every 10 ms, also
inside a long name; an exception it raises ends the call, so a newer keystroke
cancels a slow query. With `positions` true, `filter` returns positions in
`order` instead of entry indices.
