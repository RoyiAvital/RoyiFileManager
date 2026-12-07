# Generated Views 001: Streaming Without Stalls

Status: Completed (2026-12-07); every gate met in the `view.fd.large` and `view.fd.tree` suite workloads (see Final Implementation). Superseded statuses (2026-12-07): Implemented, awaiting implementation review; Initial Design, reviewed by Neon and Astra.

A search result ([FSPaneArch005](FSPaneArch005.md)) of 200,000 files now completes in 0.65–0.72 s, well within its 1 s gate. But the pane stalls for 43–62 ms while results stream and while their metadata settles; the gate is 17 ms. The stalls come from Python work on the search's background threads, which competes with the UI thread for the GIL. This document states the issue with every measurement and approach tried so far. It proposes native ingestion as a first candidate and asks the reviewers to think it over and propose other approaches.

## Task & Guidelines

- **Goal**: results stream into the pane without visible stalls. Operator, 2026-12-07: "Write the issue for the reviewers, ask them to come up with other approaches to have better performance." Smooth and fast is the operator's priority for search results.
- **Scope**:
  - Names (`fd`) and Files (`rg --files-with-matches`) rows of generated views: reading the tool's output, metadata and publication.
  - Included: how the pane takes a publication, if a reviewer finds cost there.
  - Excluded: line rows (`rg --json`), which arrive at a lower rate (measure them first); a process-wide switch interval (rejected below); changes to the public plug-in API (the generator contract stays internal).
- **Acceptance Criteria**, on `flat-large-v1` in a real window at the default 5 ms switch interval:
  - The pane's longest heartbeat gap is ≤ 17 ms from the start of a search until the view is complete, metadata included.
  - Still met: complete ≤ 1 s for 200,000 rows, first rows ≤ 100 ms after `fd`'s first output and Stop ≤ 100 ms.
  - A `view.fd.large` workload in the performance suite records these; the other suite workloads are unchanged.

## Design Review

### Initial Design - Claude Opus 5.5

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **The Issue**:
  - Painting the pane is cheap. A full repaint of the 1280×800 window takes about 8 ms; a model reset and its paint take 7–9 ms when idle.
  - But every Qt event the UI thread dispatches enters Python many times: the delegate's `paint`, the model's `data`, `flags`, `rowCount` and `columnCount`, and event filters. A paint makes several hundred such calls.
  - The event loop runs without the GIL, so each call takes the GIL back. While another thread runs Python, each take waits until that thread reaches a bytecode boundary after the 5 ms switch interval, or until its current C call ends.
  - So a stall is roughly the Python CPU work the other threads do during the UI's event. A search does a lot of it:
    - parsing `fd`'s output in bulk string calls;
    - copying the snapshot's columns to tuples and `Listing.create`, which is native but reads Python objects with the GIL, handing it over every 4 ms;
    - `os.stat` in Python, and the folder scan's name join (about 80 ms of Python for 200,000 rows);
    - garbage collections of 10–12 ms during the join.
- **Method**: a scratch harness, outside the repository; step 1 below makes it a suite workload.
  - The main window with Core's columns and `ViewFileSystem` in a real window (`QT_QPA_PLATFORM=windows`, 1280×800, Windows fonts).
  - A 1 ms `QTimer` heartbeat with `timeBeginPeriod(1)`; the gate is the longest gap between beats from `Registry.create` until the pane shows the complete listing.
  - `QApplication.notify` is overridden to log events over 8 ms, so every event enters Python, as the app's event filters make it.
  - A Names search with an empty pattern (`type:f`) on `flat-large-v1`: 200,000 files in one folder. The default gitignore hides 50,005 of them, so the strip's defaults give 150,000 rows.
  - Three runs per process. The third often fell into a throttled state (15.6 ms timer ticks, every step slower) and is excluded.
  - Machine: Ryzen 9 9950X (16 cores), Windows 11 Pro for Workstations, Balanced power plan, Python 3.14, the bundled `fd` 10.5.0.
- **Results So Far**: ranges of the first two runs of three processes, or of one process for the prototypes.

  | Variant                                                                          | 200k: complete | 200k: stall | 150k: complete | 150k: stall  |
  | -------------------------------------------------------------------------------- | -------------- | ----------- | -------------- | ------------ |
  | A. Before this round: `os.stat` on 4 threads beside `fd`, publish rows once read | 1.19–1.38 s    | 42–57 ms    | 1.04 s         | 35 ms        |
  | B. A with a native, GIL-free per-path read (`GetFileAttributesExW`), reverted    | not run        | not run     | 1.02–1.10 s    | 25–32 ms     |
  | C. Prototype: metadata only after `fd` ends                                      | 1.15–1.17 s    | 25–38 ms    | not run        | not run      |
  | D. Prototype: C without the `target` column                                      | 1.03–1.04 s    | 23–33 ms    | not run        | not run      |
  | E. Prototype: A, workers paused while the Qt thread is awake                     | 1.17–1.29 s    | 32–33 ms    | not run        | not run      |
  | F. Prototype: D and E                                                            | 1.04 s         | 22–31 ms    | not run        | not run      |
  | G. Current: one `os.stat` chunk at a time, folder scan after, no `target`        | 0.65–0.69 s    | 49–62 ms    | 0.71–0.72 s    | 43–44 ms     |
  | H. G with a 0.5 ms switch interval (rejected, see below)                         | 0.67–0.68 s    | 17–20 ms    | 0.71–0.72 s    | 17.6–17.7 ms |

  In G the first rows paint 24–32 ms after `fd`'s first output (133 ms) and Stop takes 4–5 ms. Its stalls (200k) fall in two phases: the first three publications (28–43 ms: the reader, one `os.stat` chunk and the snapshot builds) and the settling of metadata (40–55 ms: the name join and garbage collection).
- **Approaches Tried and Findings**:
  1. **The GIL, not the paint.** A finished 200,000-row view, repainted under one background load at a time. A repaint called from Python keeps the GIL throughout. A commit and its paint go through the event loop, as in the app (that column includes a second, Python-held repaint of about 8 ms):

     | Background load (other thread or process)               | Repaint | Commit and paint |
     | ------------------------------------------------------- | ------- | ---------------- |
     | None                                                    | 7.7 ms  | 15.1 ms          |
     | Python CPU loop, 1 thread                               | 8.8 ms  | 2,468 ms         |
     | `os.stat` loop, 4 Python threads                        | 8.9 ms  | 22.6 ms          |
     | `os.stat` loop, 4 threads in another process            | 8.7 ms  | 18.0 ms          |
     | `fd` walking the folder, another process                | 8.1 ms  | 15.7 ms          |
     | `fd` output parsing (bulk string calls), 1 thread       | 8.6 ms  | 3,227 ms         |
     | Snapshot and `Listing.create` of 200,000 rows, 1 thread | 9.1 ms  | 38.1 ms          |

     `os.stat` threads release the GIL at every system call, so they cost the UI little. Long C calls and bytecode loops cost it the most.
  2. **Per-path metadata is bound by the kernel** (variant B). Python 3.14's `os.stat` uses Windows 11's `GetFileInformationByName`. That call takes about 7 µs per file and scales only about 2.5 times with threads; `GetFileAttributesExW` is 2.5 times slower. A native per-path read was built in `_items`, measured and reverted.

     | Per-path query, 200,000 files                     | 1 thread | 4 threads | 8 threads | 4 threads beside `fd` |
     | ------------------------------------------------- | -------- | --------- | --------- | --------------------- |
     | `GetFileInformationByName` (ctypes, GIL released) | 1,375 ms | 594 ms    | 540 ms    | 705 ms                |
     | `GetFileAttributesExW` (ctypes, GIL released)     | 3,109 ms | 1,505 ms  | 1,402 ms  | 1,602 ms              |
     | `os.stat` (Python 3.14)                           | 1,699 ms | 695 ms    | 470 ms    | 625 ms                |

  3. **A dense folder is read in one scan** (kept, `DENSE_ROWS` = 1,024). The rows of a folder holding at least 1,024 of them are read with Core's native folder scan, then joined by name in Python:

     | Step of the folder scan and name join, 200,000 rows | Time     |
     | --------------------------------------------------- | -------- |
     | `_items.scan` of the folder (GIL released)          | 36 ms    |
     | Five column tuples (`names`, `is_dir`, ...)         | 14–16 ms |
     | Name dictionary                                     | 15–17 ms |
     | Lookups, one per row                                | 13–17 ms |
     | Gather four metadata columns                        | 11–12 ms |
     | Total, against ~600 ms of `os.stat` on 4 threads    | 92–95 ms |

     The join is Python and costs the stalls of the settling phase.
  4. **Metadata beside the walk.** Reading metadata while `fd` walks the same folder barely slows the kernel call (625 against 695 ms on 4 threads). What hurts is the GIL: the reader and the `os.stat` threads compete. Reading metadata only after `fd` ends (C) cut the stalls from 42–57 to 25–38 ms. G reads one chunk at a time while the tool runs, so a long walk shows sizes as it goes; that costs early stalls (28–43 ms in G, 22–25 ms in D).
  5. **No `target` column** (D, kept). It cost a 200,000-step Python loop per snapshot and about 20 MB per view. A row's target is now the view's root, which never changes, joined to its label.
  6. **Pausing workers while the Qt thread is awake** (E, not kept). Workers waited on an event cleared by `QAbstractEventDispatcher.awake` and set by `aboutToBlock`. The gain was small: a worker in a long C call or a `Listing.create` slice still holds the GIL when the UI asks, and the UI's first take after waking waits for the switch interval.
  7. **Yielding in the reader.** A `sleep(0)` after each batch cut the worst stall from about 90 to about 50 ms before the other changes (kept). A 1 ms sleep per block made the run three times slower.
  8. **The switch interval** (H, rejected for app-wide use by the operator). Below 1 ms, Windows truncates the GIL's timed wait to 0 ms, so a waiting thread asks the holder to drop the GIL at once. The stalls fall to 17–20 ms. But the hand-off is immediate both ways: workers also interrupt the UI's own Python work, competing CPU-bound Python threads run about 45% slower and waiting threads spin.

     | Switch interval | 1 thread | 2 threads | 4 threads | Longest GIL wait beside 1 / 2 busy threads |
     | --------------- | -------- | --------- | --------- | ------------------------------------------ |
     | 5 ms (default)  | 52 ms    | 104 ms    | 221 ms    | 19 / 67 ms                                 |
     | 1 ms            | 54 ms    | 107 ms    | 225 ms    | 17 / 83 ms                                 |
     | 0.5 ms          | 56 ms    | 184 ms    | 383 ms    | 0.02 / 0.06 ms                             |

     The performance suite, 5 ms against 0.5 ms app-wide, two rounds: of 737 metrics, the ones below changed by 15% or more; only the first two repeat.

     | Suite metric (5 ms → 0.5 ms)                                 | Round 1        | Round 2        |
     | ------------------------------------------------------------ | -------------- | -------------- |
     | `filter.large` literal-brackets, longest heartbeat gap       | 9.8 → 14.7 ms  | 8.6 → 13.6 ms  |
     | `recursive.tree` branch-prefix, paint                        | 12.6 → 15.1 ms | 12.6 → 15.1 ms |
     | `quickview.large` disabled-navigation, longest heartbeat gap | 8.4 → 14.4 ms  | 8.0 → 9.1 ms   |
     | `fuzzy.small` unicode-fold, paint                            | 4.5 → 7.7 ms   | 4.4 → 4.3 ms   |

  9. **Other measurements.** `fd --threads=4` completed 150,000 rows in 0.87 s against 1.0 s in A (not adopted: deep trees unmeasured). `fd` at below-normal priority and a 1 ms switch interval changed nothing.
- **Request to Reviewers**: please think it over before you review the proposal below, and propose other approaches.
  - Challenge the root cause. Is the GIL take per Qt callback the dominant cost? What would you measure to confirm or refute it (for example, the GIL takes per paint)?
  - Propose other approaches, each with its expected gain and cost. For example, on the pane's side: fewer Python calls per paint, appending rows instead of a model reset, or fewer publications. On the workers' side: less Python per row, or isolation in a process or a subinterpreter. In scheduling: a switch interval scoped to a running search, or `gc.freeze` while ingesting.
  - Is the gate right? A 1 ms heartbeat with every event entering Python may overstate what a user feels. Propose a better proxy, for example input to paint while scrolling during a search.
  - Rows now show before their size and date, which fill in after. Is that acceptable, or should a publication wait for them?
  - The proposal below: its API, threading and risks, and whether `rg`'s Files rows and line rows belong in it.
- **Architecture & Data Flow** (the proposal: native ingestion):
  - A native row builder in `_items`, owned by the sink:
    - `rows_new(root, follow)` and `rows_feed(rows, data)`: the tool's NUL-separated records, parsed without the GIL. UTF-8 to stored texts, the path checks `_relatives` does now, folders by the trailing separator, names with U+FFFD counted, deduplication, keys and identities.
    - Metadata on the crate's threads, without the GIL. Rows are grouped by folder; a folder holding at least `DENSE_ROWS` rows is read with the existing pipeline scan and joined by name natively, the others with `GetFileInformationByName` (looked up at run time, with `GetFileAttributesExW` as the fallback) and `os.stat`'s link rules.
    - `rows_table(rows)`: the rows so far as a table, built natively with its Name order from shared immutable segments, for `Listing._from_table`. No Python object per row.
  - Python keeps the run, the processes and the reader loop: each pipe read goes to `rows_feed` as bytes, and the ticker publishes `rows_table`. `Sink.add_paths` stays for other generators.
  - Background Python per 200,000 rows falls from about 0.5 s of CPU to a few milliseconds of calls, so the pane competes only with its own work.
  - Risks: a larger native surface (parity with `_relatives` and with `os.stat`), a rebuilt `_items.pyd`, and the crate's rule against `std::collections::HashMap` (its default hasher imports `bcryptprimitives.dll`), which deduplication must respect.
- **Alternatives Considered**:
  - A switch interval below 1 ms: measured above; rejected app-wide. Scoping it to a running search is open to the reviewers.
  - Pausing workers while the UI is awake (E) and reading metadata only after the tool (C, D): measured above; neither meets the stall gate, and C or D alone misses completion.
  - A worker process: its results must cross to the UI process and a table be built from them there, which holds the GIL again. A process started per search pays Python's start-up within the first-rows budget; a resident one adds a process to the application.
  - Subinterpreters (Python 3.14 has one GIL per interpreter): `_items` uses single-phase initialization and cannot load there, and data crosses interpreters as copies.
  - Free-threaded Python: PyQt5 does not support it; see [PyQt6 Migration](../Plan/PyQt6Migration.md).
- **Runtime Effects**:
  - Start-up and an idle application: none; the builder exists only while a search runs.
  - While a search runs: the same work on the crate's threads without the GIL, and less memory, as no Python string or tuple is kept per row.
  - Cancellation: `rows_feed` and the metadata threads check a cancel flag; Stop stays a process kill and run rejection.
- **Planned Tests**:
  1. The harness as `view.fd.large` (and `view.fd.tree` on `recursive-v1`) in the performance suite: first rows, complete, longest heartbeat gap, Stop and peak working set.
  2. Rust unit tests: record parsing against `_relatives` (folders, `..`, drive letters, U+FFFD), deduplication, metadata against `os.stat` (files, folders, missing files, links with and without following) and table equality with `Listing.create` of the same rows.
  3. Python: `fman_unittest.test_views`, `NamesGeneratorTest`, `ContentsGeneratorTest` and the Qt `SearchStripIT`.

### Review - Gemini 4 Neon

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Approved with changes and additional approaches. The root-cause diagnosis is right and our measurements sharpen it dramatically. Native ingestion in `_items` is the strongest primary fix for `fd` / `rg -l`, **and** pairing it with two small Qt-side and streaming-cadence changes cuts stalls across the entire application (including `rg --json` line streaming, icon loading and plug-in workers).

#### Challenging and Sharpening the Root Cause

Two concrete measurements explain the 43–62 ms stalls completely:

1. **1,521 GIL acquisitions per single viewport repaint**: On a 1280×800 `FileListView` (39 visible rows × 3 columns = 117 cells), one `viewport().repaint()` makes **1,521 C++ → Python calls**:
   - `ListingModel.data`: **819** (7 roles per cell: `Display`, `Decoration`, `Font`, `TextAlignment`, `Background`, `Foreground`, `CheckState` — 5 of the 7 always return `None`);
   - `ListingModel.columnCount`: **234**; `ListingModel.rowCount`: **117**; `ListingModel.flags`: **117**;
   - `CompositeItemDelegate.paint`: **117** (newly added in FSPaneArch005 even for non-line panes); `CompositeItemDelegate.initStyleOption`: **117**.
   Under a 100% CPU Python background thread at the default 5 ms switch interval, a normal event-loop paint (`update()` + `processEvents()`, where Qt runs without the GIL and each of the 1,521 callbacks must re-acquire it) took **205.0 ms median** (115.5–348.0 ms), whereas `viewport().repaint()` called while Python holds the GIL took **2.5 ms median** (82× faster).
2. **`sleep(0)` in `Sink.add_paths` does not yield the GIL on Windows CPython 3.14**: Measured with `timeBeginPeriod(1)` and a 1 ms heartbeat thread over 200,000 realistic `fd` paths (64 KiB chunks):
   - Current `sleep(0)` per batch: **87.2 ms** uninterrupted GIL starvation (`total = 87.7 ms`, `max_gap = 87.2 ms`) — identical to what `LatestJobs` already documented in [model/listing.py](../src/main/python/fman/impl/model/listing.py).
   - Adding `sleep(0.001)` every 4 chunks: `max_gap` drops 11× to **7.7 ms** (`total = 142.3 ms`).
   - `Sink.snapshot` (200k rows, via `_items.build`'s 1 ms `hand_over()`): `max_gap = 7.8 ms`.
   - `Sink._scan_dense` + `Sink._store` (200k rows): `max_gap = 17.0–20.9 ms` (unyielded 200k-item `[index.get(label) ...]` comprehension and `self._lock` held across all 200k rows in `_store`).

#### Five Ranked Approaches

| Approach                                                                               | Expected stall    | Expected 200k total | Effort / risk                     | Scope of benefit                                       |
| -------------------------------------------------------------------------------------- | ----------------- | ------------------- | --------------------------------- | ------------------------------------------------------ |
| **1. Native ingestion + dense join + metadata in `_items`** (proposal, refined)        | ≤ 10–12 ms        | ~0.42–0.50 s        | Medium (new Rust module + parity) | `fd`, Flat view, `rg` Files; cuts memory too           |
| **2. Qt paint-side fix**: GIL-coalesced `UpdateRequest` paint + fewer cell calls       | ≤ 5–12 ms         | Unchanged           | Small–medium (pure Python/Qt)     | **Every** pane and **every** background Python worker  |
| **3. Streaming cadence + metadata-only `dataChanged` settle** (skip redundant resets)  | Cuts 7 resets → 2 | -100 to -150 ms     | Small (pure Python)               | All generated views (`fd` and `rg` Lines)              |
| **4. Cooperative Python yielding + chunked `_scan_dense` / `_store` + `gc.disable`**   | ~15–22 ms         | ~0.70–0.75 s        | Tiny (~30 lines Python)           | Immediate baseline test; insufficient alone if < 17 ms |
| **5. Out-of-process worker + binary wire table decoded off-GIL in `_items`**           | ≤ 12 ms           | ~0.55–0.70 s        | High (IPC, helper process)        | Strictly heavier than Approach 1 since `_items` exists |

Details on the top three approaches (recommended combination: **1 + 3**, plus **2b** and optional **2a**):

- **Approach 1 (Primary — Native ingestion in `_items`, refinements to proposal)**:
  - Move `fd` and `rg --files-with-matches` NUL-stream ingestion, path validation, deduplication (using a deterministic non-OS-seeded 64-bit hash such as FNV-1a/FxHash to avoid `bcryptprimitives.dll`), dense-folder `pipeline::enumerate` + native name-join, sparse `GetFileInformationByName` (dynamically resolved via `GetProcAddress`, falling back to `GetFileAttributesExW`) and `Table` construction into `_items`, 100% off-GIL.
  - Reuse immutable full `Arc<Segment>`s across publications so intermediate `rows_table` calls do not recopy earlier strings.
  - Keep `rg --json` (line rows) in Python until measured; its arrival rate is much lower and JSON decoding does not belong in a zero-dependency Rust crate.
- **Approach 2 (Qt/UI side — protects Qt from ALL background Python work, not just `fd`)**:
  - **2a. GIL-coalesced repaint on `UpdateRequest`**: In a read-only probe under a 100% CPU Python thread, an event filter on `FileListView` intercepting `QEvent.UpdateRequest` (never `QEvent.Paint`, which aborts Qt on recursive repaint) and calling `viewport().repaint()` cut repaint time from **205.0 ms → 2.5 ms** and full model reset + paint from **131.5 ms → 35.0 ms**, because PyQt5's `QWidget.repaint()` holds the GIL across the paint (1 GIL acquisition instead of 1,521). Verify scrolling, resize and HiDPI behavior, and note that PyQt6 may change `/ReleaseGIL/` annotations later.
  - **2b. Cut Python callbacks per cell**: Do not override `CompositeItemDelegate.paint` for panes without `_groups_lines` (saves 117 calls/paint immediately on every folder). Optionally draw cells in `FileListView` by populating `QStyleOptionViewItem` once directly from `ListingModel._displayed` instead of calling `QStyledItemDelegate::initStyleOption` (cuts 1,521 → ~120 calls/paint permanently, portable to PyQt6).
- **Approach 3 (Streaming cadence & avoiding unnecessary model resets)**:
  - Currently a 0.65 s search publishes ~6–7 times (50 ms + doubling), each triggering `Listing.create`, `reconcile`, `beginResetModel()` and 1,521 paint callbacks. Publish once quickly (first ~200 rows at ~30–50 ms so the viewport fills immediately), keep updating the strip/location count every 200 ms (1 `QLabel.setText` call), and republish the full table only every **1.0 s** (dropping doubling for sub-second runs) and at completion — cutting 7 resets to 2.
  - **Metadata-only settle without `beginResetModel()`**: When `settle()` finishes populating `sizes`/`mtimes_ns`/`attributes` for the same rows and the pane is sorted by Name (the default), the row order did not change — update `ListingModel._displayed` and emit `dataChanged` on visible rows instead of running a 200k-row `reconcile` and `beginResetModel()`.
  - Optional **3b**: append-only `beginInsertRows` in arrival order while streaming (zero cell repaints once the first screen is full; only the scrollbar updates), sorting once on completion. Best reserved for slow multi-second searches if needed, since sorting at the end shifts visible rows once.

#### Answers to the Remaining Reviewer Questions

- **Is the gate right?** Overriding `QApplication.notify` in Python forces *every* Qt event through the GIL, amplifying contention beyond normal app execution. Keep a clean 1 ms `QTimer` heartbeat *without* a Python `QApplication.notify` override, and pair it with an **interactive input-to-paint latency** check (e.g., posting `Key_Down` or typing in the Filter Bar while `fd` streams) to measure what the user actually feels.
- **Rows before size and date?** Yes — showing filenames in 25–32 ms and filling sizes/dates ~0.4 s later feels instant, especially if metadata settlement updates visible cells via `dataChanged` without resetting the view or moving the cursor.
- **Scoped switch interval?** Avoid even a scoped 0.5 ms switch interval: Approach 1 + 3 (and 2b) fix the root cause cleanly without Windows timer-spin side effects.

- **Validation**:
  - Four read-only probes with `build._test_environment()` and `timeBeginPeriod(1)`: counted exact viewport repaint callbacks (1,521; 819 `ListingModel.data` across 7 roles), measured 200k ingestion GIL gaps (`sleep(0)` 87.2 ms vs `sleep(0.001)` 7.7 ms; `snapshot` 7.8 ms; `_scan_dense` + `_store` 17.0–20.9 ms), and measured event-loop paint (205.0 ms) vs `UpdateRequest` GIL-held `repaint()` (2.5 ms) under a 100% CPU Python thread.

### Review - GPT-6.2 Astra

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: GPT-6.2 Astra
- Effort: Extra High
- Context Window: 1M

- **Verdict**: Test a smaller change before moving ingestion, metadata and publication together into Rust. A Python-only prototype met the 17 ms heartbeat, 100 ms first-output-to-paint and 1 s completion gates in all six final flat-fixture candidate runs. A recursive control did **not** consistently meet 17 ms. This is evidence for an implementation, not a pass for the current product or for every generator.

#### Real-Pane Comparison

The review probe ran the actual Names generator, `fd`, [registry and sink](../src/main/python/fman/impl/views.py), Qt model, delegates and viewport. Two panes, 1280 × 800, Windows platform and fonts, application stylesheet, default GIL interval, warm fixture. A 1 ms precise Qt timer measured gaps; `QApplication.notify` still entered Python. The probe posted three Page Down events to the measured widget, verifying a changed cursor and its subsequent paint. First paint is measured from the first output block seen by the reader; completion is from just before `Registry.start` through the final metadata-complete paint. These are application paints, not compositor presentation.

Final A/B: three fresh processes per variant per configuration, interleaved. Ranges include every run in that comparison; the heartbeat column gives the range of the **per-run maxima**, not an average.

| Rows    | Producer  | First paint (ms) | Complete (ms) | Max heartbeat gap (ms) | Page Down to paint (ms) |
| ------: | --------- | ---------------: | ------------: | ---------------------: | ----------------------: |
| 200,000 | Current   |        42.5–46.5 |   679.1–711.6 |              33.0–44.6 |                7.3–27.0 |
| 200,000 | Prototype |        23.0–31.9 |   637.3–649.1 |              15.0–16.6 |                 6.2–7.7 |
| 149,995 | Current   |        29.5–37.1 |   714.9–748.3 |              29.8–56.4 |                7.8–14.8 |
| 149,995 | Prototype |        24.9–29.7 |   687.0–709.7 |              11.2–15.4 |                 6.3–7.6 |

Both use `type:f`, hidden off; the smaller result honors `.gitignore`. After timing, the probe checked terminal status, the first publication's keys and labels against the final prefix, known sizes for every file and a digest over every key with its size, modification time, attributes and kind in canonical key order. All baseline/candidate digests matched within each configuration. Separate Stop runs confirmed `fd` was still alive at Stop and exited after **8.0–8.2 ms** with the candidate. A further three consecutive runs per configuration kept the third run; this comparison does not rely on discarding it.

#### What Changed and Why It Helps

1. **Bound the first frame's work.** At the existing first publication, build at most 512 accepted rows, with their own keys/identities and whatever metadata is ready. Don't rebuild every time the count doubles on a subsecond search. Publish at most once per second thereafter and always publish the final result. On these runs this meant **two snapshots instead of four or five**. The first cost 0.2–0.3 ms to build. Keep the count of accepted rows distinct from the number currently published; a pending table must never be treated as the entire result for Copy or a chained search.
2. **Remove per-row work rather than adding stat threads.** For direct-child files the slash-free key and display label are the same string. Deduplicate once per block, reuse those strings and omit the extra label column only when the two sequences are identical. The existing native table already falls back to names for display. At 200k rows the final build in the A/B went from roughly **77–80 ms to 54–56 ms**. For dense metadata, keep the existing folder scan. Build a name-to-index dictionary in chunks and gather the four parallel columns by index in 1,024-row pieces. Do not build and subsequently unpack 200,000 GC-tracked metadata tuples. Yield between measured ~1.3 ms worker budgets with a positive 1 ms sleep, outside the sink lock; `sleep(0)` is not the budget. A miss still takes the existing stat path. Keep nested labels, exact-name matching and link/follow behavior; don't infer file metadata from the path.
3. **Give the first paint one bounded head start.** In the prototype the reader parks **outside the lock** after the first snapshot starts, until that generation's first populated paint or a **35 ms timeout**. Qt never waits; this isn't a process-wide GIL change, a forced repaint or a gate on every Qt event. Cancellation and retirement must always release a production waiter, including hidden windows and pane transfers. The no-handshake control already got close: with the capped first snapshot and paced join it reached **17.7 ms** on one default-settings run with keyboard input. Without the cap or handshake the paced control still reached **20.0 ms**. Keep the handshake only if the official workload confirms that smaller changes alone miss.

**Limits and next decision.** A timestamped run of the current code placed the longest gap inside metadata settlement, not inside a paint; after the paced join the longest interval could instead cover the first viewport paint. This argues against optimizing just the delegate or just the syscall. On `recursive-v1` (50,000 rows), a per-parent version of the gather with the same capped first publication took 269–276 ms, first paint 45–94 ms and maximum gaps **14.0, 17.6 and 18.1 ms**. It was slower overall than its 210–262 ms control, with equal row/metadata digest. Do not claim a general fix on the strength of the flat fixture. Promote the comparative workload to the suite; run broad **nonempty** glob, sparse/deep folders, missing/link entries, `rg` Files, two active searches, rapid restarts and actual keyboard/scroll input. If short real pauses persist, port the *measured remaining stage* (for example the indexed dense join) off-GIL first. Keep native ingestion as the fallback; a global switch-interval change, a resident helper or rewriting every pane's paint path isn't justified by this comparison.

- **Validation**: The session attachment `view_speed_review.py` is the diagnostic harness, not a production patch. It uses existing fixtures without modifying them. A repeat-run harness bookkeeping error was fixed before reporting repeated-run results. Key reproductions from the repository root (`$p` is the path to the attached script):

  ```powershell
  $env:REVIEW_STYLE='1'; $env:REVIEW_KEYS='1'
  foreach ($mask in 0,1) { foreach ($v in 'current','framecap','framecap','current','current','framecap') { python -B $p $v 1 $mask } }
  foreach ($mask in 0,1) { foreach ($v in 'current','caponly','framecap') { python -B $p $v 3 $mask } }
  Remove-Item Env:\REVIEW_KEYS; $env:REVIEW_STOP='1'; python -B $p framecap 3 0
  Remove-Item Env:\REVIEW_STOP; $env:REVIEW_FIXTURE='recursive-v1'
  foreach ($v in 'grouped','current','grouped','current','grouped') { python -B $p $v 1 0 }
  ```

### Final Design - Claude Opus 5.5

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Consolidated Design** (operator: "Move one with fixing all as you suggested."): Astra's smaller change, without the first-paint handoff, and Neon's 2b. The proposal (native ingestion) stays in reserve.
  1. **Publication**:
     - The first publication, 50 ms after the run starts, holds at most 512 rows: enough to fill the pane.
     - Then at most one a second, and the final listing.
     - The run counts the rows it has apart from those published, for the status line.
     - Only a finished view's items can be searched: a running view's rows are a prefix.
  2. **Less Python per row**:
     - A direct child's key is its label: flat rows keep one string and no label column.
     - One `dict.fromkeys` per block deduplicates; identities come from `map(hash, ...)`.
  3. **Pacing**: a worker sleeps 1 ms after about 1.3 ms of Python work, outside the sink's lock. It replaces `sleep(0)`, which does not hand over the GIL on Windows (Neon).
  4. **Metadata of a dense folder**:
     - The native folder scan stays.
     - Its name-to-position dictionary is built 1,024 names at a time, then the four metadata columns are gathered by position in 1,024-row pieces. A contiguous range is one slice assignment.
     - No metadata tuple per row; a name the scan lacks goes to `os.stat`.
     - Sparse rows go to the `os.stat` pool in chunks of 2,048, across folders.
  5. **Paint**: no Python `paint` per cell on ordinary panes. Match highlights are a column delegate on the Text column of line views (Neon 2b).
  6. **Gate**: the suite workloads `view.fd.large` and `view.fd.tree`.
     - A 1 ms heartbeat without a Python `QApplication.notify` override (Neon).
     - Page Down to paint while rows stream, as the input proxy both reviewers proposed.
- **Review Decisions**:
  - Accepted:
    - Astra's capped first publication, compact flat rows and paced dense gather (`caponly`);
    - Neon's 2b;
    - Neon's gate method.
  - Not adopted: Astra's first-paint handoff (`framecap`). Astra's harness, reproduced on the current code before this change, 200,000 rows, three fresh processes each:

    | Variant              | Longest heartbeat gap | Complete   | Page Down to paint |
    | -------------------- | --------------------- | ---------- | ------------------ |
    | Current              | 45–49 ms              | 691–726 ms | up to 25 ms        |
    | `caponly`            | 14.2–16.2 ms          | 647–665 ms | 6–7 ms             |
    | `framecap` (handoff) | 14.9–16.0 ms          | 627–663 ms | 6–8 ms             |

    Digests were identical; the handoff adds a waiter to release on every path for no gain.
  - Deferred:
    - Neon 2a (a repaint holding the GIL on `UpdateRequest`): it changes every pane's paint path and depends on PyQt5's GIL annotations;
    - Neon 3 (a metadata-only `dataChanged` settle, appended rows): a search now publishes twice;
    - native ingestion (the proposal, Neon 1): not needed for the gates; first in line if a slower machine or another generator misses them.
  - Rejected:
    - a process-wide or scoped switch interval (operator; Neon agrees);
    - a worker process (Neon 5; Alternatives above).
- **Implementation Steps**:
  1. `Pace` and the flat path of `Sink.add_paths`.
  2. The capped first publication, the publication interval and `Run.accepted`.
  3. The dense gather and the sparse chunks in `Sink.settle`.
  4. The column delegate for match highlights.
  5. The suite workloads.
- **Validation Plan**:
  - `python src\performancetest\run.py suite --test view.fd.large --results <folder>` and the same with `view.fd.tree`: three fresh processes each.
  - The harness tests: `python -c "import build, subprocess, sys, os; env=build._environment(); env['QT_QPA_PLATFORM']='offscreen'; env['QT_QPA_FONTDIR']=os.path.join(os.environ['WINDIR'],'Fonts'); sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/performancetest/python', '-p', 'test_*.py'], env=env).returncode)"`.
  - The application's tests as in [FSPaneArch005](FSPaneArch005.md#implementer-review-fixes---claude-opus-55).

## Implementation

### Implementer - Claude Opus 5.5

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Changes**:
  - [views.py](../src/main/python/fman/impl/views.py):
    - `Pace` (per thread);
    - `Sink.add_paths` with its flat path;
    - `Sink.settle` with `_by_folder` and `_join`;
    - `Sink.snapshot(location, limit)`, labels only for nested or line rows;
    - the publication ticker of `Run.generate`, and `Run.accepted`, shown by `status_text`.
  - [multiple_delegates.py](../src/main/python/fman/impl/view/multiple_delegates.py), [match_highlights.py](../src/main/python/fman/impl/view/match_highlights.py) and [view/\_\_init\_\_.py](../src/main/python/fman/impl/view/__init__.py): the column delegate.
  - The suite:
    - [catalog.yaml](../src/performancetest/catalog.yaml): suite revision 18, `view.fd.large` (`flat-large-v1`) and `view.fd.tree` (`recursive-v1`) in the regular suite;
    - [generated_views.py](../src/performancetest/python/fman_performancetest/generated_views.py): the child; [suite.py](../src/performancetest/python/fman_performancetest/suite.py) dispatches it;
    - historical retests skip the workload;
    - the report headlines the longest stall ([performance_report.py](../src/misc/performance_report.py)).
    - A fresh process:
      - opens the Search Strip with hidden entries and `.gitignore` off, so the count is the fixture's;
      - stops a first search with Esc at `fd`'s first output;
      - then presses Enter on the empty line;
      - posts three Page Down presses 70, 175 and 280 ms after the first rows;
      - checks the row count, status and metadata after timing.
  - Documentation: the [performance README](../src/performancetest/README.md#search-results-workload) and [DEVELOPMENT.md](../DEVELOPMENT.md).
  - Tests:
    - the harness: the catalog's counts, the report's headline and the child's dispatch;
    - the application: as listed in [FSPaneArch005](FSPaneArch005.md#implementer-review-fixes---claude-opus-55).
- **Deviations**: none from the Final Design.
- **Validation Results**: the suite, three fresh processes per workload:

  | Gate                                  | Target   | `view.fd.large` (200,000 files) | `view.fd.tree` (50,000 files) | Result   |
  | ------------------------------------- | -------- | ------------------------------- | ----------------------------- | -------- |
  | Longest heartbeat gap, until complete | ≤ 17 ms  | 10.8–12.3 ms                    | 12.5–13.9 ms                  | Pass     |
  | Complete, metadata included           | ≤ 1 s    | 673–704 ms                      | 270–272 ms                    | Pass     |
  | First rows after `fd`'s first output  | ≤ 100 ms | 24–26 ms                        | 44–45 ms                      | Pass     |
  | Stop ends the run and `fd`            | ≤ 100 ms | 7.9–11.5 ms                     | 3.8–4.4 ms                    | Pass     |
  | Page Down to paint, while streaming   | None     | 6.1–7.7 ms                      | 7.5–14.7 ms                   | Recorded |

  - Also recorded:
    - `fd`'s first output, 144 ms (flat) and 25 ms (tree);
    - CPU, 594–672 ms (flat) and 266–328 ms (tree);
    - peak working set, 257–262 MiB (flat) and 143–144 MiB (tree).
  - On the tree the first rows wait for the first publication tick (50 ms); its third Page Down follows completion.
  - A search of 200,000 files publishes twice: the first 512 rows at 170 ms, then the final listing at 0.7 s.
  - The suite's other workloads are unchanged.
  - Method: the suite's heartbeat has no `QApplication.notify` override, unlike the scratch harness of the Initial Design (43–62 ms). The same-method comparison is the reproduction in the Final Design: 45–49 ms before the change, 14.2–16.2 ms with it.
  - Commands:
    - `python src\performancetest\run.py suite --test view.fd.large --repeat 3 --results <folder>` and the same with `view.fd.tree`: passed. The catalog's three repetitions apply without `--repeat`.
    - The harness tests (the Validation Plan's command): 137 tests, 1 failure, in `test_directory_listing_benchmark`: a folder's timestamp 1 ms apart, a race unrelated to this change. That module then passed twice alone (11 tests, OK, 1 skipped).
    - The application's tests: as in [FSPaneArch005](FSPaneArch005.md#implementer-review-fixes---claude-opus-55).

### Implementation Review - Gemini 4 Neon

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Approved. The smaller Python-only solution (`Pace`, capped `FIRST_ROWS = 512` first publication, 1 s interval, label-free flat rows, piece-wise `_by_folder`/`_join` metadata gather and the column-only `MatchHighlights` delegate) cleanly solves the streaming stall gate without adding native code, keeping native ingestion in reserve.
- **Findings**: Audited [views.py](../src/main/python/fman/impl/views.py), [match_highlights.py](../src/main/python/fman/impl/view/match_highlights.py), [multiple_delegates.py](../src/main/python/fman/impl/view/multiple_delegates.py), [view/\_\_init\_\_.py](../src/main/python/fman/impl/view/__init__.py) and [generated_views.py](../src/performancetest/python/fman_performancetest/generated_views.py).
  - Verified zero `MatchHighlights.paint` callbacks on ordinary and Names panes (`_highlighted_column is None`), 39 callbacks on column 2 only of Lines views (`_highlighted_column == 2`), and clean teardown on navigation back.
  - Verified flat-to-nested `Sink` transition (`labels is None` while flat, populated once a nested path arrives).
  - Verified the new suite workload (`generated_views.py`) drops the artificial `QApplication.notify` override, uses `timeBeginPeriod(1)` with a 1 ms precise timer, validates row counts and metadata after timing, and posts interactive `Page Down` events while streaming.
  - Note: two functional bugs in the sibling [FSPaneArch005](FSPaneArch005.md#implementation-review-2---gemini-4-neon) review fixes (pending-view removal race and stale `Home` capture when opening `Alt+F7` on a running view) are tracked there; nothing blocks GeneratedViews001 itself.
- **Required Changes**: None for GeneratedViews001.
- **Validation Results**:
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-q', '-s', 'src/performancetest/python', '-p', 'test_*.py'], env=build._test_environment()).returncode)"`: **137 tests OK (1 skipped)**.
  - Focused unit tests (348 OK, 2 skipped), read-only delegate/Sink probe and `python build.py doc` (0.45 s) as recorded in [FSPaneArch005](FSPaneArch005.md#implementation-review-2---gemini-4-neon).

## Final Implementation

- Date: 2026_12_07
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M

- **Final Summary** (operator: "Fix accoridng to your recommendations."):
  - Neon approved with no required changes. Astra's second review of [FSPaneArch005](FSPaneArch005.md#implementation-review-2---gpt-62-astra) ran the workloads independently and found every gate met, with one thin margin: first rows on the tree up to 93.9 ms after `fd`'s first output (gate 100 ms).
  - That margin: the publisher checked every 50 ms, so rows that missed the first check at 50 ms waited for the next. It now checks every 10 ms until it first publishes (`FIRST_TICK`, [views.py](../src/main/python/fman/impl/views.py)).
  - A bug the workload exposed: Stop kills `fd`, whose output can then end mid-record. The reader's error made the view **error** instead of **stopped**, about one run in twenty. An error after Stop is now a stop.
  - The suite keeps the end of a failed child's stderr in its record; that is how the Stop bug was found.
  - Follow-up, in [TODO.md](../TODO.md): a native join of the rows with their folder's metadata, Astra's first Rust candidate, adopted only for a measured end-to-end gain. Operator, 2026-12-07: "in the long run we'll move all low level operations to Rust while the top level UI and API will be in Python."
  - The functional fixes of both second reviews are recorded in [FSPaneArch005](FSPaneArch005.md#implementer-review-fixes-2---claude-opus-55).
- **Validation Results**:
  - `python src\performancetest\run.py suite --test view.fd.* --results <folder>`, final run `33dbddc9`: passed, three fresh processes each.

    | Gate                                  | Target   | `view.fd.large` (200,000 files) | `view.fd.tree` (50,000 files) | Result   |
    | ------------------------------------- | -------- | ------------------------------- | ----------------------------- | -------- |
    | Longest heartbeat gap, until complete | ≤ 17 ms  | 11.1 ms                         | 10.7–12.4 ms                  | Pass     |
    | Complete, metadata included           | ≤ 1 s    | 650–677 ms                      | 255–279 ms                    | Pass     |
    | First rows after `fd`'s first output  | ≤ 100 ms | 11–23 ms                        | 44–46 ms                      | Pass     |
    | Stop ends the run and `fd`            | ≤ 100 ms | 6.2–6.5 ms                      | 3.7–4.2 ms                    | Pass     |
    | Page Down to paint, while streaming   | None     | 5.6–8.2 ms                      | 7.4–11.8 ms                   | Recorded |

  - First rows on the tree, every run since the 10 ms check: 43.1–48.4 ms (11 runs in four suite records), against 43.7–93.9 ms before.
  - The Stop bug: before the fix, 2 of 18 repetitions in three suite records failed, one with "Esc did not stop the search" (the other before the suite kept stderr). After it, 25 consecutive `view.fd.tree` children and the final run passed. `test_an_error_after_stop_is_a_stop` in `test_views` covers it.
  - Harness tests: `python -c "import build, subprocess, sys, os; env=build._environment(); env['QT_QPA_PLATFORM']='offscreen'; env['QT_QPA_FONTDIR']=os.path.join(os.environ['WINDIR'],'Fonts'); sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src/performancetest/python', '-p', 'test_*.py'], env=env).returncode)"`: 137 tests, OK (1 skipped).
  - The application's tests: as in [FSPaneArch005](FSPaneArch005.md#implementer-review-fixes-2---claude-opus-55).
