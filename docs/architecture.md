# Architecture

{{ app_name }} keeps the Qt user interface thin and reactive by moving scanning,
sorting, filtering and heavy previews off the UI thread.

## Snapshot Pane Pipeline

Each file pane displays an immutable snapshot (`fman.listing.Listing`) backed
by a native item table, instead of querying files one by one on the UI thread.

```mermaid
flowchart LR
    FS["NTFS / ReFS Volume"] -->|"GetFileInformationByHandleEx"| Rust["Rust items scan<br/>(Native Threads)"]
    Other["Archives / Drives /<br/>Network / Plug-ins"] -->|"FileSystem.scan()<br/>Listing.create()"| Table
    Rust -->|"Decode, Key & Sort<br/>(Reuse Unchanged)"| Table["Native Item Table<br/>(One Copy, Name Order)"]
    Table --> Listing["Immutable Listing<br/>(View of the Table)"]
    Listing --> Proj["Cooperative Worker<br/>(Native Sort, Filter, Reconcile)"]
    Proj -->|"Queued Signal"| Qt["ListingModel &<br/>FileListView (Qt Thread)"]
```

- **Native Item Tables (`_items`)**: On local NTFS and ReFS folders, native
  threads overlap Windows kernel directory calls with UTF-16 decoding and
  natural-order sorting. Every other provider's columns are validated and
  stored in the same table. Unchanged refreshes reuse the displayed snapshot
  without rebuilding the table or resetting the view.
- **Immutable Snapshots**: A `Listing` is a view of its table: entries are
  stored once, natively, and Python objects are created only for what is read.
  Its column attributes (`names`, `is_dir`, `sizes`, `mtimes_ns`, `attributes`,
  `created_ns`, 128-bit `identities`) are built on first read. No Qt objects
  cross thread boundaries.
- **Native Sorting**: Name, Size and Modified, and typed plug-in columns, sort
  natively on every source, in a few milliseconds at 200,000 entries.
- **Native Filter Bar**: the Filter Bar pattern compiles to a small program the
  item table runs over its names, with the GIL released and the same case rules
  as Python's `re`. The cursor row is found natively too. A newer keystroke
  cancels a running query within about 10 ms.
- **Cooperative Projections**: Filtering, sorting and selection reconciliation
  run on worker threads that yield once per frame so keyboard input stays
  responsive even in folders with 200,000+ entries.
- **Change Journal**: every change the application makes is reported once, to
  one journal that numbers it and wakes only the panes it concerns. A pane still
  rescans; the journal tells which names the application changed, so a refresh
  keeps marks on the others even in folders without file IDs (network shares,
  FAT drives).
- **Virtual Viewport**: Qt reads cell text and icons lazily for visible rows
  only, backed by small bounded caches.

See [Performance](performance.md) for measured timings across versions.

## Isolated QuickView Helpers

Heavy document engines run outside the main application process so crashes,
memory spikes or slow parses never block the panes.

```mermaid
flowchart LR
    Pane["Active Pane Cursor"] -->|"Toggle QuickView"| Host["QuickView Overlay<br/>(Qt Thread)"]
    Host -->|"Images / Text /<br/>Markdown"| Worker["Background Thread<br/>(Qt Codecs / Pygments)"]
    Host -->|"Framed Binary Pipe"| PDF["PDF Helper Process<br/>(pypdfium2)"]
    Host -->|"Framed Binary Pipe"| CSV["CSV/TSV Helper Process<br/>(DuckDB)"]
```

- **Cancellation & Stale Rejection**: Moving the cursor cancels pending loads
  and drops outdated frames by generation ID.
- **Windows Job Objects**: Helper processes are assigned to a kill-on-close job
  so they never linger if the application closes.
- **Zero Idle Cost**: When QuickView, Directory Size or Extended Status are off,
  they run no background scans, timers or helper processes.

## Plug-in Host and Layered Settings

Built-in features (`Core`, `SearchFiles`, `FindFiles`, `Everything`, `Favorites`,
`ChecksumFiles`, `ProcessPane`, `Robocopy`, `BatchFileRenamer`,
`FileAttributesEditor`) run on the same plug-in host as third-party extensions.

```mermaid
flowchart LR
    Bundled["Bundled Plug-ins<br/>(Defaults)"] --> ThirdParty["UserSettings/Plugins/<br/>Third-party"]
    ThirdParty --> User["UserSettings/Plugins/<br/>User/Settings"]
    User --> Effective["Effective Config,<br/>Bindings & Theme"]
```

- **Portable State**: All mutable configuration, caches and session state stay
  under `UserSettings` beside the executable. The application never intentionally
  writes to the Windows Registry.
- **Comment-Preserving YAML**: User configuration files override bundled
  defaults differentially while preserving comments.

Start extending the application with [Your First Plug-in](plugins/index.md) or
browse the [API Overview](api/index.md).
