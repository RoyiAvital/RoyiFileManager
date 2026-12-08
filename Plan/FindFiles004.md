# Find Files 004: Natural-Language Search

Status: Concept (2026-12-08): Task & Guidelines only. It waits until the
application embeds a small language model (operator, 2026-12-08). It starts from
the analysis in [Find Files 003](../Done/FindFiles003.md#long-term-path-natural-language-front-end-royi).

You describe what you are looking for in your own words. A small local language
model turns the request into a query of the [Search Strip](../docs/search.md#search-strip)
and writes it into the query line, where you see it, edit it and run it. The
model only writes queries: `fd`, `rg` and Everything stay the engines, and the
query you run is always one you can read.

## Task & Guidelines

- **Goal**: operator, 2026-12-08: "Natural language based search should be
  `FindFiles004.md` when we'll embed a tiny LLM with the application." and
  "Create `Plan\FindFiles004.md` with the concept of NLP based search. Just the
  basic concept." Royi's example request (Find Files 003): *"a file edited last
  week in Word and was pretty heavy with 20 images"*.
- **Concept**:
  - **Flow**: request, then the model, then a structured filter, then a query in
    the mode's syntax, then the query line. The user reviews the query, edits it
    if needed and runs it as any typed query.
  - **Structured output**: the model emits a filter object (JSON: name terms,
    extensions, modified and created dates, sizes, exclusions, pattern mode), not
    query text. Application code renders it into the syntax of the strip's mode:
    Everything's syntax for Find files (Everything), tokens for Find files (`fd`)
    and Search files (`rg`). A schema check drops anything the model invents.
  - **Relative dates**: the filter says "last week", rendered as `dm:lastweek`
    or `mod:<7d`, so the model never needs the current date.
  - **The example**, split by what a query can express:

    | Request part           | Query                              | Note                                |
    | ---------------------- | ---------------------------------- | ----------------------------------- |
    | edited last week       | `dm:lastweek`                      | Everything's syntax                 |
    | in Word                | `ext:docx;doc;docm`                |                                     |
    | pretty heavy           | `size:>5mb`                        | The threshold is the model's guess  |
    | with 20 images         | None                               | Needs a content provider (excluded) |

- **Scope**:
  - **Included**: a request entry in the Search Strip, the model's structured
    filter, its rendering for the three modes, and the query shown and editable
    before it runs.
  - **Excluded**:
    - Content providers, such as counting the images inside a `.docx`: a later
      task, which may add a `meta:` function for them.
    - Training or fine-tuning a model.
    - Online services, unless the operator decides otherwise.
  - **Constraints**:
    - Local, optional and off by default. When disabled: no model loaded, no
      background work, no I/O.
    - The runtime and the weights (hundreds of MB or more) are a packaging and
      licensing decision against the portable ZIP.
    - Inference takes seconds on a CPU: it runs off the Qt thread, can be
      canceled and never blocks typing.
- **Acceptance Criteria** (concept level):
  - A request becomes a visible, editable query in the mode's syntax, and runs
    only when the user runs it.
  - Output the schema rejects never runs; the user sees why.
  - Disabled, the feature loads nothing and starts nothing.
- **Open for the design**: the model and its runtime, bundled or user-provided
  weights, the languages of requests, and how the strip offers the request entry.

## Design Review

Not started: it waits for the decision to embed a model.
