# UI Demos

**Find files with fd (UI Demo)** and **Search files (UI Demo)** are the search
forms of earlier versions. They stay as working examples of the
[UI Elements](ui-elements.md) on the public API: a [Panel](ui-elements.md#panel)
holds the form, and a [QuickTable](ui-elements.md#quicktable) shows the results.
**Find files (Everything) (UI Demo)** is the dialog of earlier versions, a
[QuickSearch](ui-elements.md#quicksearch).

For everyday search, use [Find files (fd)](../search.md#find-files-fd),
[Search files (rg)](../search.md#search-files-rg) and
[Find files (Everything)](../search.md#find-files-everything) in the Search Strip.

| Demo                              | Command                          | UI Elements       | Source                                                                                                                             |
| --------------------------------- | -------------------------------- | ----------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Find files with fd (UI Demo)      | `find_files`                     | Panel, QuickTable | [FindFiles/find_files](https://github.com/RoyiAvital/RoyiFileManager/tree/main/src/main/resources/base/Plugins/FindFiles)          |
| Search files (UI Demo)            | `search_files`                   | Panel, QuickTable | [SearchFiles/search_files](https://github.com/RoyiAvital/RoyiFileManager/tree/main/src/main/resources/base/Plugins/SearchFiles)    |
| Find files (Everything) (UI Demo) | `search_file_by_everything_demo` | QuickSearch       | [Everything/everything_search](https://github.com/RoyiAvital/RoyiFileManager/tree/main/src/main/resources/base/Plugins/Everything) |

Run them from Command Center (++ctrl+shift+p++). They have no default key: bind
`find_files`, `search_files` or `search_file_by_everything_demo` in
[Key Bindings](../configuration.md#keyboard-shortcuts) to keep one.

## Find Files with `fd` (UI Demo)

Filter by name, extension, date, size or type with [`fd`](https://github.com/sharkdp/fd).

<figure class="product-shot" markdown>
  ![Find Files panel configured to locate Notepad executables](../assets/royifilemanager-find-files-fd.png)
  <figcaption>Find Notepad executables under C:\Windows.</figcaption>
</figure>

!!! example "Find Notepad Executables"
    Set **Name Pattern** to `notepad*` and keep **Pattern Mode** set to Glob.

    Set **Extensions** to `exe`, enable **Recursive** and set **Max Results** to `25`.

    Press **Search**.

- Filter by name, extension, exclusion, date, size or type.
- Choose Glob, Literal or RegEx matching.
- Control hidden files, ignore rules and symbolic links.
- The dock follows its pane. Navigation, closing the panel and unloading the
  plug-in cancel the search.

Results open in a [results table](#results-table) with **Path**, **Size** and
**Modified** columns. Size and Modified sort and filter by value.

<figure class="product-shot" markdown>
  ![Find Files results sorted by size](../assets/royifilemanager-find-files-fd-results.png)
  <figcaption>Executables in C:\Windows, sorted by size.</figcaption>
</figure>

## Search Files (UI Demo)

Search file names, file contents or both with
[`ripgrep`](https://github.com/burntsushi/ripgrep).

<figure class="product-shot" markdown>
  ![Search Files panel with name and content patterns](../assets/royifilemanager-search-files.png)
  <figcaption>Search INI files containing “fonts” under C:\Windows.</figcaption>
</figure>

!!! example "Find INI Files That Mention Fonts"
    Set **File Name Pattern** to `*.ini` and keep its mode set to Glob.

    Set **Content Pattern** to `fonts` and keep its mode set to Literal.

    Enable **Recursive** then press **Search**.

- Choose _Literal_, _Glob_ or _RegEx_ for each field.
- Leave Content Pattern empty for a name only search.
- Include subfolders with Recursive.
- Search runs in the background. **Stop** keeps the results collected so far.

Results open in a [results table](#results-table) with **File Path** and
**Snippet** columns: one row per matching line, or per file in a name-only search.

Turn on **Extended** to add **Size** and **Date Modified** columns. Click a
column's funnel icon, or press ++alt+down++, to filter by size or date. Words in
the filter box must all appear; use `"quotes"` for a phrase.

<figure class="product-shot" markdown>
  ![Search Files results in Extended mode sorted by size](../assets/royifilemanager-search-files-results.png)
  <figcaption>Extended results for “Copyright” in C:\Windows\System32\drivers\etc, sorted by size.</figcaption>
</figure>

## Find Files (Everything) (UI Demo)

Type an [Everything query](../search.md#the-everything-line) in a QuickSearch
dialog over the window: one request of 100 rows by default, with match
highlights, modification date and size.

- ++enter++ enters a result folder, or opens a file's folder and highlights the
  file. ++esc++ cancels.
- A count row after the results reports truncation.
- While the database starts, wait for the ready status and edit the query: the
  dialog does not refresh while its text stays the same.

## Results Table

The fd and rg demos show their results in a QuickTable.
The table holds the results of one run. Narrow it down, then jump to a file.
It never reruns the search: close it to change the form and search again.

Filtered table rows are not marks in a file pane. They do not become a group
for F5, F6 or Delete. Use Go To for one result, then choose targets in the pane.
See [which items will change](../workflows.md#which-items-will-change).

| Key                                 | Effect                                      |
| ----------------------------------- | ------------------------------------------- |
| Typing in the filter box            | Keep the rows that match                    |
| ++ctrl+f++                          | Focus the filter box                        |
| ++up++ / ++down++ in the filter box | Move to the rows                            |
| ++ctrl+enter++, double-click        | Go To the file or folder of a path cell     |
| ++alt+down++                        | Filter menu of the current column           |
| ++enter++, ++esc++                  | Close the results and return to the Panel   |
| Right-click                         | Copy, Go To and filter commands of the cell |

**Go To** opens the folder of a file and highlights it, or enters a folder. It
closes the results and focuses the pane. ++enter++ does nothing while no row is
visible.

**Sort:** click a header to cycle ascending, descending and the original order.
An arrow marks the sorted column.

**Filter box:** a fuzzy match over the text columns; `rpt pdf` finds
`annual report.pdf`. In Search Files **Extended** mode, every word must appear
instead, and `"quotes"` keep a phrase together.

**Column filters:** click a header's funnel, or press ++alt+down++. The funnel
is highlighted while its filter is active.

| Column                  | Filters                                                       |
| ----------------------- | ------------------------------------------------------------- |
| Path, Snippet           | Fuzzy or Contains text                                        |
| Size                    | `=`, `<`, `≤`, `>`, `≥`, Between, Missing; B, KiB, MiB or GiB |
| Modified, Date Modified | On, Before, After, Between, Missing; `YYYY-MM-DD`             |

A row is shown when it passes the filter box and every column filter.
**Clear All Filters** in the menu resets them. Missing sizes and dates sort
last and match only Missing.

The line above the table repeats the search folder and summary. The count
below the table shows visible and total rows; `truncated` follows it when a
limit or **Stop** left rows out.

## Settings

Each demo saves its last choices in the user Settings folder. Restart
{{ app_name }} after external edits.

### Find Files with `fd` (UI Demo)

Use `FindFiles.yaml` or change these options in the panel.

| Parameter                        | Default | Effect                                              |
| -------------------------------- | ------: | --------------------------------------------------- |
| `pattern_mode`                   | `glob`  | Name matching: `literal`, `glob` or `regex`.        |
| `case_mode`                      | `smart` | Use `smart`, `sensitive` or `insensitive` matching. |
| `type`                           | `f`     | Search for files by default.                        |
| `full_path`                      | `false` | Match the absolute path instead of only the name.   |
| `recursive`                      | `true`  | Include subfolders.                                 |
| `hidden`                         | `false` | Include hidden entries.                             |
| `honor_gitignore`                | `true`  | Honor `.gitignore` rules.                           |
| `follow_symlinks`                | `false` | Follow symbolic links.                              |
| `min_size_unit`, `max_size_unit` | `b`     | Default size units for panel bounds.                |

**Max Results** is a per-search field. Leave it blank to count all matches, or enter a positive integer.

The results table retains at most 10,000 rows or 16 MiB. An uncapped search can continue counting after the table is full.

### Search Files (UI Demo)

Use `SearchFiles.yaml`.

| Parameter        | Default   | Effect                                              |
| ---------------- | --------: | --------------------------------------------------- |
| `name_mode`      | `glob`    | Filename matching: `literal`, `glob` or `regex`.    |
| `content_mode`   | `literal` | Content matching: `literal`, `glob` or `regex`.     |
| `recursive`      | `true`    | Include subfolders.                                 |
| `extended`       | `false`   | Add Size and Date Modified columns (Extended mode). |
| `encoding`       | `auto`    | Use `auto` or `windows-1252`.                       |
| `max_rows`       | 10,000    | Maximum result rows retained.                       |
| `max_text_bytes` | 16 MiB    | Maximum retained result text and payload.           |
| `max_file_lines` | 200       | Maximum matching lines retained per file.           |
| `max_file_bytes` | 50 MiB    | Largest file eligible for content search.           |

Numeric limits must be positive. They can be lowered, but not raised above their defaults.

### Find Files (Everything) (UI Demo)

Use `Everything.json`. These keys shape the dialog only.

| Key                | Default  | Effect                                                            |
| ------------------ | -------: | ----------------------------------------------------------------- |
| `max_results`      | 100      | Result limit, 1 to 1,000.                                         |
| `sort`             | `"name"` | `name` or `path` ascending; `date_modified` or `size` descending. |
| `show_metadata`    | `true`   | Show modification date and file size.                             |
| `query_timeout_ms` | 50       | Deadline of a query, 1 to 500 ms.                                 |
