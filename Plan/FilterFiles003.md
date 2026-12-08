# Filter Files 003

## Task

Add **Multiple terms (AND)** to the pane filter: `rep 2024` requires every
space-separated term to match the basename, in any order. This is the optional
feature extracted from [FilterFiles001](../Done/FilterFiles001.md).

Status: deferred. 001 is complete; obtain explicit user confirmation
before implementation. Creating this task is not approval to change Space.
Scope widened (operator, 2026-12-05): this task becomes the Filter Bar's
extension: multiple terms, column terms on the table's fields and an extended
mode that is opened on purpose rather than by typing. It follows
[FilterFiles002](../Done/FilterFiles002.md) and comes after P6, P7 and P8 of
[FSPaneArch007](../Done/FSPaneArch007.md); its design below needs a revision then,
on FilterFiles002's kernel. Direction (operator, 2026-12-06): two modes, a
simple one as today and an advanced one with column filtering; see
[Operator Direction](#operator-direction-2026-12-06).

## Operator Direction (2026-12-06)

> My main idea is to separate 2 modes: Simple syntax as now, just start writing
> and advanced mode with column filtering syntax.

- **Simple mode**: the Filter Bar as it is today. Typing in the pane opens it,
  with today's syntax ([Filter Files 001](../Done/FilterFiles001.md), matched
  natively since [Filter Files 002](../Done/FilterFiles002.md)), unchanged.
- **Advanced mode**: opened on purpose, not by typing, with a syntax that
  filters by the pane's columns (for example size, dates or a plug-in's column)
  on the table's fields.
- **For the revision** (after P6, P7 and P8):
  - Multiple terms: the design below adds them to the typed bar, where Space
    then joins terms instead of toggling the selection. "Simple syntax as now"
    points to the advanced mode for them, where column terms need them anyway.
  - In that case Neon's findings 3 (the cursor row with several terms) and 6
    (Space while filtering) concern the advanced mode only.
  - Open: how the advanced mode opens (command and shortcut), how it shows that
    it is active, and its column syntax.

## Scope

- Match all terms against the same basename, case-insensitively, in any order.
- A leading unescaped `!` negates the whole expression; `^` and `$` apply per
  term. Terms retain the glob and escape syntax defined by 001.
- Ignore consecutive and trailing separator spaces.
- Route unmodified Space into the filter while its bar is visible. With the
  bar hidden, retain the existing `toggle_selection` binding. Other shortcuts
  and modifiers are unchanged.
- Reuse 001's status-bar count, input-length bound and filter lifecycle.

Excluded: OR expressions, regular-expression mode, fuzzy matching, metadata
queries, sorting changes, persistence, new settings and public API changes.

Compatibility: preserves the public `fman` plug-in API from fman 1.7.5.
This deliberately changes literal-space matching and Space-as-selection while
filtering; these changes require explicit approval. `rep*2024` continues to
require ordered matches and remains available if this task is declined.

## Design

### Ownership And Data Flow

- Extend 001's existing Qt-free `compile_filter`/`FilterMatcher` rather than
  creating a second wildcard engine. Parse the expression once per edit and
  hold one immutable segment tuple per term.
- Scan each term's fixed-length segments left to right. Each term starts its
  own search at position zero; matches in different terms may overlap.
  The result is `all(term_matches) != negate`.
- Add the Space branch beside Backspace in `DirectoryPaneWidget._on_key_pressed`
  in [widgets.py](../src/main/python/fman/impl/widgets.py). Gate it on a visible
  bar and no modifiers before normal command routing, then use the existing
  filter input handler. Closing the bar restores selection routing immediately.
- Keep active-pane ownership, counts, clearing and prefix cursor selection
  as defined by 001. No extra model or status-bar signal is needed.

### Decisions Before Implementation

Define literal-space input, including `rep\ 2024` and `[ ]`, without splitting
inside escapes or character classes. Confirm leading spaces, spaces-only input,
`!` followed only by spaces, and per-term standalone anchors. Quotes are not
part of the extracted design; do not add a quoting language implicitly.
Record these choices with approval before implementation.

### Threading, Persistence And Failure

Compilation and in-memory matching stay on the Qt thread. No I/O, worker,
timer, background scan or persisted state is added. Malformed input follows
001's literal-fallback rules and must never raise from a key handler. Reuse
the existing pane-owned lifetime and signal teardown; no new subscriptions.

## Alternatives

- Keep `rep*2024`: already expresses ordered matching without any Space-key
  change, but cannot express unordered terms. Retain if this task is declined.
- Change the global Space binding: breaks selection outside filtering. Reject;
  intercept only while the filter is visible.
- Build one regex using lookaheads or variable-length wildcards: reintroduces
  backtracking risks and a second matching design. Reject; reuse 001's bounded
  segment matching, with short-circuit evaluation between terms.
- Add quotes or a new mode control: more syntax or UI than the extracted task
  requires. Defer pending a separate user request.

## Runtime Effects

- Startup: no worker, I/O or recurring work; only the existing matcher setup.
- Per keystroke: one bounded tokenization/compilation pass. For N rows, name
  length L and total query length P, matching remains O(N * L * P), summed
  across terms. Several terms add Python dispatch and regex searches per row;
  this is not a promise of identical latency to one substring search.
- Memory: O(P) matcher data plus existing per-pane filter state; no per-file
  cache. Reuse count reads; no extra pass over rows for status reporting.
- Cancellation/processes: not applicable to bounded synchronous matching.
  Measure complete Qt filter updates on large row sets before acceptance.
- Disabled/no-op: hidden-bar Space routing and an empty filter retain their
  normal behavior, with no feature-specific background work.

## Tests

Extend the unit module and `FilterBarIT` implemented by 001; do not create parallel
test helpers. Run these focused commands:

```powershell
python -c "import build, subprocess, sys; sys.exit(subprocess.call([sys.executable, '-m', 'unittest', 'fman_unittest.impl.test_filter_pattern', '-v'], env=build._environment()))"
python -c "import build, os, subprocess, sys; sys.exit(subprocess.call([sys.executable, '-m', 'unittest', 'fman_integrationtest.test_qt.FilterBarIT', '-v'], env=dict(build._environment(), QT_QPA_PLATFORM='offscreen', QT_QPA_FONTDIR=os.path.join(os.environ['WINDIR'], 'Fonts'))))"
```

- Unit: `rep 2024` in either order; rejection when a term is absent; `!a b`
  negates the whole conjunction; `^a b$` anchors per term; repeated/trailing
  spaces; overlapping hits; single-term equivalence with 001.
- Unit: literal spaces, escapes, brackets and empty/negated-empty expressions
  according to the explicitly approved rules above; every typed prefix compiles.
- Qt: Space edits a visible filter without toggling selection; hidden-bar Space
  toggles selection; modified/custom shortcuts stay unchanged. Escape and
  navigation restore normal routing. Counts and active-pane ownership remain
  correct with multiple terms and after nonmatching source-file changes.
- Performance: adversarial nonmatches and many small terms at the input limit;
  compare single-term 001 and multiple-term matching on 1,000 and 10,000 rows,
  then measure the full Qt key-to-update path. Reuse 001's calibrated gates.
- Manual: type `rep 2024`, verify both orderings match and Space returns to
  selection after closing the filter. Packaging: not applicable; no assets,
  dependencies or delivery changes.

## Implementation Steps

1. Confirm 001 is implemented; record explicit user approval and resolve the
   whitespace/escape questions. Re-review the final semantics and test gates.
2. Extend the existing parser/matcher and focused unit tests; verify bounded
   matching, single-term compatibility and literal-space handling.
3. Add visible-bar Space routing and real Qt regression tests, without changing
   the global binding. Verify counts and cleanup with two panes.
4. Run focused behavior and performance checks; document measured effects.
5. Update usage and changelog only after application behavior is implemented.

## Acceptance Criteria

- User approval and whitespace/escape rules are recorded before implementation.
- Every term must match, in any order; whole-expression negation and per-term
  anchors work as specified, without catastrophic backtracking.
- Literal spaces remain expressible by the approved syntax.
- Space changes only while the filter is visible; closing it restores selection.
- Single-term matching, counts, pane lifecycle and public APIs remain compatible.
- Focused unit/Qt tests and calibrated performance gates pass; no new background
  activity, model scans for counts, I/O or persisted state is introduced.

## Reviewers

### 2026_09_17 - GitHub Copilot

- Role: Reviewer
- Activity: Design
- Agent: GitHub Copilot
- Model: GPT-6 Astra
- Effort: Medium
- Context Window: Not exposed by host
- Outcome: Extracted the optional AND feature from 001 into an independent
  deferred task, retaining its design, tests and explicit approval gate.
  Historical design/review provenance stays in 001. Flagged literal-space and
  whitespace-only semantics for resolution before implementation.

### 2026_12_04 - GitHub Copilot

- Date: 2026_12_04
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M
- Role: Reviewer
- Activity: Rename
- Outcome: Renamed from Filter Files 002 at the operator's request, to match
  the order of implementation: [Filter Files 002: Native Filter Bar](../Done/FilterFiles002.md)
  comes first. This design predates it. After 002, `compile_filter` still
  parses in Python, but matching runs in `_fsenum`, so terms become one more
  level of the compiled pattern instead of more Python `re` searches per row.
  Revise Ownership And Data Flow, Threading and Runtime Effects against 002
  before implementation. No other text changed.

### Review - Gemini 4 Neon

- Date: 2026_12_05
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Changes requested before implementation.
- **Findings**:
  1. **Negation scope (`!a b`) conflicts with Fuzzy Find and Everything**:
     The plan specifies whole-expression negation (`NOT (a AND b)`), so a user
     cannot express `report !tmp` ("contains `report` and does not contain
     `tmp`") or `!tmp !bak` ("excludes both"). Both `SearchFileFuzzy` (`fzf`
     syntax) and `Everything` apply `!` **per term**, which is strictly more
     useful, consistent across the app and 100% compatible with single-term
     `!tmp` from 001.
  2. **Pattern Selection shares `compile_filter` and is unaccounted for**:
     [selection_preview](../src/main/python/fman/impl/filter_pattern.py) calls
     `compile_filter(text)`, and `selection_pattern` does not escape spaces.
     Changing `compile_filter` automatically changes **Select/Deselect by
     pattern** (`Num+`/`Num-`), where Space already edits the input. Clarify
     whether Pattern Selection adopts multi-term AND (recommended) and escape
     spaces in `selection_pattern` if so.
  3. **Cursor prefix jump (`snapshot_prefix`) breaks on multi-term and trailing-space input**:
     [FilterBar.snapshot_prefix](../src/main/python/fman/impl/widgets.py) returns
     `self._input.text().lower()`, which [project](../src/main/python/fman/impl/model/listing.py)
     matches with `startswith(prefix)`. For `rep 2024` or even `rep ` (as soon as
     Space is pressed), `startswith` misses `report_2024.txt` and scans every
     visible row uselessly. Define the rule explicitly (e.g., use the first
     unnegated plain/start-anchored term, or disable prefix jump when multiple or
     negated terms are present).
  4. **Stale architecture, threading and ordering assumptions**:
     - Threading/Cancellation sections still describe pre-snapshot synchronous
       Qt-thread matching; matching now runs off Qt on cooperative `LatestJobs`
       workers (`ListingModel._view_jobs` and `FilterBar._selection_jobs`).
     - The 2026-12-04 note assumed [FilterFiles002](../Done/FilterFiles002.md) would
       come first, but 002 was deferred on 2026-12-05 pending
       [FSPaneArch003](../Done/FSPaneArch003.md). Decide whether 003 implements on the
       current Python `FilterMatcher` now or waits for the native item table.
     - Compatibility still cites `fman 1.7.5` (remove per `AGENTS.md`).
  5. **Unresolved tokenization/edge-case rules**:
     - Confirm tokenization-level splitting so `\ ` (escaped space) and `[ ]`
       (space inside a character class) stay inside a term.
     - Define spaces-only input (e.g., typing `a`, `Space`, `Backspace` leaving
       `' '`): should the bar stay open matching all entries, or close?
     - Define standalone per-term operators (`!`, `^`, `$`, `^$`, `!^`, `!$`,
       `!^$`) as literal within that term, matching 001's `if not tokens:` rule.
     - Clarify whether an invalid range (`[z-a]`) falls back to literal for
       **that term only** (recommended) or the whole expression.
  6. **Space-key UX and stale test/doc targets**:
     - Intercepting unmodified Space while filtering removes Space-to-select on
       filtered panes (users must use `Insert`, `Shift+Down`, `Ctrl+A` or mouse).
       `SnapshotFilterBarIT.test_keyboard_prefix_space_and_plain_status`
       ([test_qt.py](../src/integrationtest/python/fman_integrationtest/test_qt.py))
       explicitly asserts Space toggles selection while filtering and must be
       updated alongside `docs/basics.md`, `docs/search.md`, `docs/shortcuts.md`
       and `Core/README.md`.
     - Replace `FilterBarIT` in the test command with `SnapshotFilterBarIT` and
       `PatternSelectionIT`, and update the 1k/10k benchmark note to reference
       `build.py measure` (`filter.large` at 200,000 entries).
- **Recommendations**:
  - Adopt **per-term `!` negation** (`rep !tmp`, `!tmp !bak`), tokenize before
    splitting on unescaped spaces, fall back per term on `re.error`, include
    Pattern Selection (escaping `' '` in `selection_pattern`), and define
    `snapshot_prefix` for multi-term queries.
  - Refresh the plan into the current `AGENTS.md` structure once the operator
    decides on: (a) per-term vs. whole-expression `!`, (b) Space-while-filtering
    approval, and (c) implementing on Python now vs. waiting for `FSPaneArch003`.

### 2026_12_06 - GitHub Copilot

- Date: 2026_12_06
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 1M
- Role: Developer
- Activity: Direction
- Outcome: Recorded the operator's main idea under
  [Operator Direction](#operator-direction-2026-12-06): a simple mode with
  today's syntax, opened by typing, and an advanced mode with column filtering,
  opened on purpose. Listed what it means for the design below. No design text
  or code changed.