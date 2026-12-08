# Search and Find

Choose the smallest tool that fits the job.

## Which Search Tool Should I Use?

| Tool                                              | Shortcut                      | Scope                | Contents? | Syntax / Filters                          | Best For                                  |
| ------------------------------------------------- | ----------------------------- | -------------------- | :-------: | ----------------------------------------- | ----------------------------------------- |
| [Pane Filter](#filter-this-pane)                  | Start typing                  | Current pane         | No        | Substring, glob (`*`, `?`), `^`/`$`, `!`  | Narrowing the visible folder in place     |
| [Fuzzy Find](#find-by-name)                       | ++ctrl+f++ / ++ctrl+shift+f++ | Folder or subfolders | No        | `fzf` style fuzzy, `'exact`, `!not`, `\|` | Jumping to a file by partial name or path |
| [Find files (Everything)](#find-files-everything) | ++ctrl+e++                    | Everything database  | No        | Everything syntax (`ext:`, `size:`, `\|`) | Instant results from saved folders        |
| [Find files (fd)](#find-files-fd)                 | ++shift+f7++                  | Folder tree          | No        | Glob, `ext:`, `size:`, `mod:`, `type:`    | Files you open, copy and search again     |
| [Search files (rg)](#search-files-rg)             | ++alt+f7++                    | Folder tree or items | Yes       | Literal / Glob / RegEx, `ext:`, `name:`   | Matching lines, then the file at its line |

_Find_ matches names; _Search_ looks inside files. The panel and dialog forms of
earlier versions are now [UI Demos](plugins/ui-demos.md) for plug-in authors.

## Filter This Pane

Start typing.

This hides non-matching names in the current pane.

| Query     | Meaning                                                      |
| --------- | ------------------------------------------------------------ |
| `report`  | Contains `report`                                            |
| `*.pdf`   | Contains a match for the pattern, including `report.pdf.bak` |
| `*.pdf$`  | Ends in `.pdf`, excluding `report.pdf.bak`                   |
| `^report` | Starts with `report`                                         |
| `.py$`    | Ends with `.py`                                              |
| `!tmp`    | Does not contain `tmp`                                       |

See the [side-by-side extension example](basics.md#match-an-exact-extension).
This is pane-filter syntax; other search tools have their own Glob rules.

Press ++esc++ to clear it.

## Find by Name

Press ++ctrl+f++ for the current folder.

Press ++ctrl+shift+f++ to include subfolders.

Both commands use the active pane's hidden-file visibility when the search starts.

In a [search result](#search-results), ++ctrl+f++ lists its file rows as they
read, each file once, hidden ones too: the search chose them. ++ctrl+shift+f++
adds the files inside its folder rows, as `docs\api\index.md`. A folder row that
is gone, can't be read or is now a link is skipped, and the status bar says how
many.

++enter++ puts the cursor on the file, also when the Filter Bar text hides it:
the text is cleared first.

Results use fuzzy matching. Try `rpt pdf` to find `annual report.pdf`.

| Query        | Meaning            |
| ------------ | ------------------ |
| `'report`    | Exact text         |
| `^src`       | Starts with `src`  |
| `.py$`       | Ends with `.py`    |
| `!tmp`       | Exclude exact text |
| `report pdf` | Match both terms   |

## Search Strip

**Find files (fd)** (++shift+f7++), **Search files (rg)** (++alt+f7++) and
**Find files (Everything)** (++ctrl+e++) share one query line: the **Search
Strip**. It takes the place of the pane's location
bar while you search. Results stream into the pane as a
[search result](#search-results), a table you browse like a folder. ++esc++
brings the location bar back.

<figure class="product-shot" markdown>
  ![The Search Strip over a Find files (fd) result of JPEG images](assets/royifilemanager-find-files-strip.png)
  <figcaption>Find files (fd): <code>img ext:jpg size:>500k</code> in C:\Windows\Web.</figcaption>
</figure>

### Parts of the Strip

| Part         | Looks like                              | What it does                                                                            |
| ------------ | --------------------------------------- | --------------------------------------------------------------------------------------- |
| Mode         | `Names ▾`, `Contents ▾`, `Everything ▾` | Find files (fd), Search files (rg) or [Find files (Everything)](#find-files-everything) |
| Query line   | `img ext:jpg size:>500k`                | The [pattern and tokens](#the-query) of the search                                      |
| Options      | `⋯`                                     | The [options sheet](#options-sheet): every option as a field                            |
| Pattern mode | `*`, a text icon or `.*`                | Glob, Literal or RegEx: how the [pattern matches](#pattern-modes-and-case)              |
| Case         | `Aa smart`, `Aa`, `aA`                  | Smart, sensitive or insensitive                                                         |
| Toggles      | Folder tree, eye, branch, link          | Subfolders; in Find files (fd) also hidden entries, ignore files, links. Lit when on    |
| Rows         | `Lines`, `Files`                        | Search files (rg): a row per matching line, or per file                                 |
| Scope        | `in C:\Windows\Web ▾`                   | Where to search; Search files (rg) also offers items                                    |
| Status       | `26 items`                              | The count and `running`, `stopped` or `limited`; or why a token is red                  |

The pattern mode, case, toggles and rows keep their state, also after a
restart. Tokens change one search only.

Find files (Everything) reads its line with Everything's own syntax and has
four buttons of its own instead: see [The Everything Line](#the-everything-line).

### The Query

In Find files (fd) and Search files (rg), a query is a **pattern** and
**tokens**, in any order:

```text
img ext:jpg size:>500k
--- ------- ----------
 |     |        +-- token: size at least 500 kB
 |     +-- token: the extension jpg
 +-- pattern: names that contain img
```

- **Pattern**: the words that are not tokens, joined by single spaces. Find
  files (fd) matches it against names, Search files (rg) against lines.
- **Token**: `key:value`, a known key in lower case, with no space around the
  colon. It sets one option for this search. The line draws it as a chip: the
  key in blue, the value in yellow.
- A word whose key is unknown stays in the pattern: `TODO:` is text.
- **Quotes** keep spaces and colons in one word: the pattern
  `"name: value"`, or the value `name:"my file*"`. Inside quotes, `\"` is a quote
  and `\\` a backslash.
- **Lists**: `ext:`, `not:` take several values with `;` between: `ext:cpp;h`.
- A token **overrides** its toggle or button for this search: `hidden:on` while
  the Hidden toggle is off. Write a token once: the last one counts.
- A token that can't be read turns **red**, and the status says why:
  `size:>1q — Use a number with b, k, m or g, such as 10k.` The search runs
  without it.

### Pattern Modes and Case

| Mode         | Find files (fd): the name                                                                     | Search files (rg): a line                            |
| ------------ | --------------------------------------------------------------------------------------------- | ---------------------------------------------------- |
| Glob (`*`)   | Default. As the [Pane Filter](#filter-this-pane): `img` contains, `^img` starts, `.jpg$` ends | `*` any text, `?` one character, `[ab]` one of a set |
| Literal      | Contains the text as typed                                                                    | Default. Contains the text as typed                  |
| RegEx (`.*`) | A [Rust regular expression](https://docs.rs/regex/latest/regex/#syntax)                       | A Rust regular expression                            |

++alt+r++ cycles the mode. Case (++alt+c++, or `case:`) is **smart** by default:
the pattern ignores case until it has a capital letter. `report` finds
`Report.pdf`; `Report` doesn't find `report.pdf`. `ext:` and `name:` always
ignore case.

### Keys

| Key                                    | Action                                                     |
| -------------------------------------- | ---------------------------------------------------------- |
| ++enter++ / ++down++                   | Keep the result in the pane, as a step of its history      |
| ++ctrl+enter++                         | Keep the result in the other pane                          |
| ++esc++                                | Stop a running search; again: return to where you were     |
| ++shift+f7++ / ++alt+f7++ / ++ctrl+e++ | Switch to Names / Contents / Everything                    |
| ++alt+r++ / ++alt+c++                  | Pattern mode (Literal, Glob, RegEx) / case (smart, Aa, aA) |
| ++alt+s++ / ++alt+h++                  | Subfolders / hidden entries                                |
| ++alt+g++ / ++alt+l++                  | Honor ignore files / follow symbolic links (Names)         |
| ++alt+w++                              | Rows: one per matching line, or per file (Contents)        |
| ++alt+i++                              | Where to search; then ++1++ to ++4++                       |
| ++ctrl+space++                         | All options, each with its token and help (below)          |
| ++tab++ / ++f1++                       | Complete a token / list all tokens                         |
| ++tab++ / ++shift+tab++                | Otherwise: move through the buttons; ++space++ presses one |
| ++up++ in an empty strip               | The last 20 queries of the mode                            |

In Find files (Everything), ++alt+c++, ++alt+w++, ++alt+p++ and ++alt+r++ press
[its four buttons](#the-everything-line).

On a button, ++enter++ keeps the result and the Alt keys work as in the query;
++esc++ or typing returns to the query.

Tab completion offers the tokens that start with the word before the cursor:
type `si`, then ++tab++, for `size:`. ++f1++ lists every token of the mode with
its meaning and an example.

### Options Sheet

++ctrl+space++, or `⋯`, opens every option of the mode below the strip. A row
has its field, its token and a line of help. The focused field's syntax shows
below the rows: its forms, examples and units.

<figure class="product-shot" markdown>
  ![The options sheet of Find files (fd) with the Size field focused](assets/royifilemanager-search-strip-options.png)
  <figcaption>The options sheet on Size: the token <code>size:>500k</code> is set, and its syntax shows below.</figcaption>
</figure>

- A field writes its token into the query; a drop-down or a check box sets its
  button or toggle.
- A token is grey when it shows the syntax to type, blue when the query sets
  it and red when it can't be read.
- ++tab++ moves between the fields; ++esc++ or ++enter++ returns to the query.

Find files (Everything) has [a sheet of its own](#everything-options-sheet).

The strip saves its state and its last 20 queries of each mode in
`SearchStrip.yaml`, in the user Settings folder.

## Find Files (fd)

Press ++shift+f7++, or run **Find files (fd)** from Command Center. It finds
files by name below the pane's folder with [`fd`](https://github.com/sharkdp/fd),
as you type.

Use it to find files by name, extension, size, date or type, then open, copy or
search them.

!!! example "Find Large Wallpapers"
    Open `C:\Windows\Web` and press ++shift+f7++.

    Type `img ext:jpg size:>500k`: JPEG files whose name contains `img`, of at
    least 500 kB. The rows stream in, as in the [figure above](#search-strip).

    Press ++enter++ to keep the result, then ++ctrl+f2++ to sort it by size.

By default it lists **files** below the folder and its subfolders. It skips
hidden entries, names that start with a dot and what ignore files (`.gitignore`,
`.ignore`, `.fdignore`) exclude, also outside Git repositories, and doesn't
follow symbolic links. The toggles change each of these. ++enter++ on an empty
line lists every file below the folder that the toggles let through.

**Flat view**, in Command Center, lists every file below the folder: what ignore
files exclude too, and hidden entries when the pane shows them (++ctrl+period++).
Its result reads `C:\src > fd(ignore:off)` as an [address](#addresses).

### Names

In Glob mode, the default, the pattern reads as the [Pane Filter](#filter-this-pane):

| Pattern        | Finds names that                                         |
| -------------- | -------------------------------------------------------- |
| `report`       | Contain `report`                                         |
| `*.pdf$`       | End in `.pdf`                                            |
| `^test_`       | Start with `test_`                                       |
| `report*2026`  | Contain `report`, then `2026`                            |
| `img?.jpg`     | Contain `img`, one character, then `.jpg`                |
| `img[0-9].jpg` | Contain `img`, a digit, then `.jpg`                      |
| `!draft`       | Contain `!draft`: `!` is plain here; exclude with `not:` |
| `\[draft\]`    | Contain `[draft]`: `\` makes the next character plain    |

With `path:on`, the pattern matches the full path instead of the name.

### Find Files Tokens

| Token     | Meaning                                                                                               | Example                  |
| --------- | ----------------------------------------------------------------------------------------------------- | ------------------------ |
| `ext:`    | These extensions, without dots, `;` between; case is ignored                                          | `ext:jpg;png`            |
| `not:`    | Skip files and folders whose name or path matches these globs                                         | `not:node_modules;*.tmp` |
| `type:`   | `f` files (default), `d` folders, `l` links, `x` executables, `ef`/`ed` empty files or folders, `all` | `type:d`                 |
| `size:`   | The size, in [bytes, k, m or g](#size-and-date)                                                       | `size:>10k`              |
| `mod:`    | The last change, as a [duration or dates](#size-and-date)                                             | `mod:<7d`                |
| `depth:`  | At most this many folder levels; `1`: the folder's own entries (1 to 1,000)                           | `depth:2`                |
| `path:on` | Match the full path, not only the name                                                                | `path:on spotlight`      |
| `hidden:` | `on` lists hidden entries and dot names too; overrides the Hidden toggle                              | `hidden:on`              |
| `ignore:` | `off` lists what `.gitignore`, `.ignore` and `.fdignore` files exclude too                            | `ignore:off`             |
| `links:`  | `on` walks into linked folders                                                                        | `links:on`               |
| `case:`   | `smart`, `sensitive` or `insensitive`                                                                 | `case:sensitive`         |
| `max:`    | Keep the first rows only (1 to 1,000,000); the result says `limited`                                  | `max:100`                |

`type:` also takes `s`, `p`, `b` and `c`: sockets, named pipes, block and
character devices.

### Size and Date

| `size:`  | Means                |
| -------- | -------------------- |
| `>10k`   | At least 10 kB       |
| `<2g`    | At most 2 GB         |
| `1m..5m` | From 1 MB to 5 MB    |
| `1m..`   | 1 MB or more         |
| `..5m`   | 5 MB or less         |
| `10k`    | Exactly 10,000 bytes |

Units: none or `b` for bytes, `k` for 1,000, `m` for 1,000,000 and `g` for
1,000,000,000. Both bounds are included; `>=` and `<=` read as `>` and `<`.

| `mod:`                   | Means                           |
| ------------------------ | ------------------------------- |
| `<7d`                    | Changed in the last 7 days      |
| `>2w`                    | Changed more than 2 weeks ago   |
| `2026-12-01`             | Changed on that day             |
| `2026-12-01..`           | From that day on                |
| `..2026-12-07`           | Until that day, included        |
| `2026-12-01..2026-12-07` | Between the days, both included |

Durations: `min` minutes, `s` seconds, `h` hours, `d` days, `w` weeks. Dates are
`YYYY-MM-DD`, whole days in local time.

### Find Files Examples

```text
report                        names that contain "report"
*.pdf$ mod:<30d               PDF files changed in the last 30 days
ext:log size:>100m            logs of at least 100 MB
ext:jpg;png not:thumbnails    images, skipping anything named thumbnails
^test_ ext:py not:venv        Python files that start with test_, outside venv
type:ed                       empty folders
type:d depth:1                the folder's subfolders, one level down
mod:2026-12-01..2026-12-07    files changed in that week
path:on spotlight             files whose path contains "spotlight"
desktop.ini hidden:on         every desktop.ini, hidden ones too
```

## Find Files (Everything)

Press ++ctrl+e++, or run **Find files (Everything)** from Command Center. It
finds files and folders by name in the **Everything database**: the folders you
chose for [Everything](https://www.voidtools.com) to index. The answer comes
from the index, not from the disk: at once, from any drive.

<figure class="product-shot" markdown>
  ![The Search Strip over a Find files (Everything) result of large images](assets/royifilemanager-everything-images.png)
  <figcaption>Find files (Everything): <code>ext:jpg;png size:>100kb !img0</code> in a database of C:\Windows\Web and C:\Windows\Fonts.</figcaption>
</figure>

!!! example "Find Large Images"
    Run **Add folder to Everything database** from Command Center, add
    `C:\Windows\Web` and wait for **Everything database is ready**.

    Press ++ctrl+e++ and type `ext:jpg;png size:>100kb !img0`: JPEG or PNG
    files over 100 KB, without `img0` in the name.

    Press ++enter++ to keep the result. Click **Folder** to sort it by folder.

It searches names and paths, not contents, as you type. ++enter++ on an empty
line lists every item of the database. The first search of a session starts
Everything: the status bar says **Starting Everything…**, then the rows show.

### Where It Searches

++alt+i++ opens the scope menu.

| Scope                   | Searches                                             |
| ----------------------- | ---------------------------------------------------- |
| My Computer             | Every folder of the Everything database. The default |
| The folder              | The pane's folder and below                          |
| The other pane's folder | The other pane's folder and below                    |

**My Computer** means the folders of the Everything database here, not every
disk. Its entry in the menu says how many:
`My Computer (3 folders of the Everything database)`. Change them in the
[folder manager](tools.md#folder-manager).

A folder is a scope when the database covers it. A folder outside the database
shows as **(not indexed)**, with two actions: add it to the database, or find in
it with [Find files (fd)](#find-files-fd), which reads the disk.

### The Everything Line

The line is [Everything's search syntax](https://www.voidtools.com/support/everything/searching/),
sent to Everything as typed. It is not the pattern and tokens of the other
modes.

| Line                           | Finds                                                                |
| ------------------------------ | -------------------------------------------------------------------- |
| `report`                       | Names that contain `report`, in any case                             |
| `report 2026`                  | Names with both words                                                |
| `report \| invoice`            | Names with either word                                               |
| `report !draft`                | Names with `report` and without `draft`                              |
| `"annual report"`              | The phrase, with its space                                           |
| `*.pdf`                        | Names that end in `.pdf`: with `*` or `?`, a word is the whole name  |
| `ext:tmp \| ext:bak size:>1kb` | Either extension, over 1 KB: `\|` binds before a space               |
| `\docs\ report`                | `report` below a folder named `docs`: a word with `\` reads the path |

Four buttons set how the whole line matches. They keep their state, also after
a restart, and never change the line.

| Button | Key       | When on                                                         |
| ------ | --------- | --------------------------------------------------------------- |
| `Aa`   | ++alt+c++ | Match case: `report` no longer finds `Report.pdf`               |
| `ww`   | ++alt+w++ | Whole words: `log` finds `log.txt`, not `catalog.txt`           |
| `path` | ++alt+p++ | Match the whole path: `docs` also finds every item below `docs` |
| `.*`   | ++alt+r++ | The line is one regular expression: `^IMG_\d+`                  |

With `.*` on, the whole line is one expression and functions do not apply. For
one word only, leave it off and write `regex:^IMG_\d+`.

### Everything Functions

A `function:value` word narrows the search. The line draws it as a chip.
++tab++ completes a function and ++f1++ lists them with examples. ++enter++
always searches: `file` then ++enter++ searches for `file`, ++tab++ makes it
`file:`. With `.*` on, no function is offered.

| Function                       | Finds                                                                   | Example                 |
| ------------------------------ | ----------------------------------------------------------------------- | ----------------------- |
| `ext:`                         | These extensions, without dots, `;` between                             | `ext:jpg;png`           |
| `size:`                        | Files by their [size](#everything-size-and-dates)                       | `size:>1mb`             |
| `dm:` `dc:` `da:`              | By the [date](#everything-size-and-dates) modified, created or accessed | `dm:lastweek`           |
| `file:` `folder:`              | Files only, or folders only                                             | `folder: report`        |
| `startwith:` `endwith:`        | Names that start or end with the text                                   | `endwith:_old.txt`      |
| `len:`                         | Names by their length                                                   | `len:>60`               |
| `parent:`                      | Items directly in a folder, not in its subfolders                       | `parent:D:\Docs`        |
| `empty:`                       | Empty folders                                                           | `empty:`                |
| `childcount:`                  | Folders by the number of items inside                                   | `childcount:>100`       |
| `attrib:`                      | Attributes: `R` `H` `S` `A`, `D` folder, `L` link                       | `attrib:h`              |
| `dupe:` `sizedupe:` `dmdupe:`  | Items whose name, size or date another item has                         | `size:>100mb sizedupe:` |
| `case:` `ww:` `path:` `regex:` | A button's rule, for one word                                           | `regex:^IMG_\d+`        |

- `!` before a word excludes it: `report !draft`, `!dm:today`.
- The duplicate functions compare with the whole database, not only with the
  rows shown.
- Everything's type words, such as `audio:` and `pic:`, are filters of its own
  window and find nothing here. Use an `ext:` list: **Type** in the options
  sheet writes one.

### Everything Size and Dates

| `size:`      | Means               |
| ------------ | ------------------- |
| `>1mb`       | Larger than 1 MB    |
| `10kb..50kb` | From 10 KB to 50 KB |
| `<=100kb`    | At most 100 KB      |
| `tiny`       | Up to 10 KB         |

Units: `kb`, `mb` and `gb`, in steps of 1,024 (in Find files (fd), `k` is 1,000
bytes). Names: `empty`, `tiny`, `small`, `medium`, `large`, `huge` and
`gigantic`.

| `dm:`                    | Means                                  |
| ------------------------ | -------------------------------------- |
| `today`                  | Since midnight                         |
| `yesterday`              | The day before                         |
| `thisweek`               | This week                              |
| `lastweek`               | The previous week, not the last 7 days |
| `last7days`              | The last 7 days                        |
| `last2weeks`             | The last 14 days                       |
| `2026-12`                | That month                             |
| `2026-01-01..2026-06-30` | Between the days, both included        |
| `<2026`                  | Before 2026                            |
| `>=2026-12-01`           | From that day on                       |

Also `thismonth`, `lastmonth`, `thisyear` and `lastyear`. `dc:` and `da:` read
the same forms. `da:` is slower: Everything reads those dates from the disk.

### Everything Options Sheet

++ctrl+space++, or `⋯`, opens the functions as fields, in groups: **Match**,
**Name**, **Kind**, **Size and Dates**, **Location**, **Attributes** and
**Duplicates**. What a field writes shows beside it. The focused field's forms
show below the groups.

<figure class="product-shot" markdown>
  ![The options sheet of Find files (Everything) with the Size field focused](assets/royifilemanager-everything-options.png)
  <figcaption>The options sheet on Size: the line sets <code>size:>100kb</code>, and its forms show below.</figcaption>
</figure>

- A field writes its function into the line, and shows what the line holds.
- The **Match** boxes are the four buttons of the strip.
- **Type** writes an `ext:` list, which **Extensions** then shows: Picture
  writes `ext:bmp;gif;ico;jpeg;jpg;png;psd;tif;tiff;webp`.
- **Exclude** writes `!word` for each of its words. A quoted one, such as
  `!"my file"`, stays as typed.
- A field never rewrites an expression of your own: a word after `!`, inside
  `< >` or in a line with `|` stays as typed, and the field adds its function.
  As you type in the field, it changes that one function.
- With Regex on, the function fields are disabled.
- A narrow pane hides what the fields write, never the fields.

### Everything Results

The rows make a [search result](#search-results) like any other: open, view,
copy, move, rename and delete the files, or search inside them with
[Search files (rg)](#find-then-search).

- **Name and Folder** are two columns, as the rows may come from any drive.
  Click **Folder** to sort by folder, then by name.
- **Up to 10,000 rows.** Beyond them the status says `limited` and the total,
  as `10,000 of 123,456`: narrow the line.
- **From the index.** Sizes and dates are the index's: nothing is read from the
  disk. ++ctrl+r++ asks Everything again.
- **It follows your changes** as any result does. A file moved out of the
  folders that were searched leaves it, and leaves a later step on its rows,
  such as Search files (rg).
- **Names Windows cannot address** are left out and counted as skipped: a name
  that ends with a dot or a space, such as `paired.txt.`, would reach
  `paired.txt`.
- **No folder**: Flat view and Find files (fd) have no folder to walk here.
- **++backspace++** returns to what was searched: My Computer (the drive list)
  or the scope's folder.
- **Typing** filters the rows by their whole path, the folder included.
- **More columns**: `"columns": ["created", "attributes"]` in
  `Everything.json`, in the user Settings folder, adds **Created** and
  **Attributes** to new results. Created also makes Everything index those
  dates, which makes `dc:` fast.

### Everything Examples

```text
report                           names that contain "report"
*.pdf dm:thisweek                PDF files changed this week
ext:jpg;png size:>100kb !img0    images over 100 KB, without img0 in the name
size:>100mb sizedupe:            large files of the same size as another
empty:                           empty folders
ext:log | ext:tmp dm:<2026       logs or temporary files from before 2026
parent:D:\Docs ext:pdf           PDF files directly in D:\Docs
```

A group, a path and a wildcard in one line:

```text
path:Fonts\ <consola|segoe> ext:ttf !*b.ttf
```

- `path:Fonts\` requires `Fonts\` in the full path.
- `<consola|segoe>` groups an OR: the name contains `consola` or `segoe`.
- `ext:ttf` keeps TrueType files.
- `!*b.ttf` excludes names that end in `b.ttf`.

<figure class="product-shot" markdown>
  ![Find files (Everything) result of Consolas and Segoe fonts](assets/royifilemanager-everything-fonts.png)
  <figcaption>Grouped alternatives with a path, an extension and an excluded wildcard.</figcaption>
</figure>

The dialog of earlier versions is now **Find files (Everything) (UI Demo)**:
see [UI Demos](plugins/ui-demos.md).

## Search Files (rg)

Press ++alt+f7++, or run **Search files (rg)** from Command Center. It searches
inside files with [`ripgrep`](https://github.com/burntsushi/ripgrep). Each
matching line becomes a row: the file, the line number and the text, with the
match marked. The lines of one file show its path once.

<figure class="product-shot" markdown>
  ![Search files (rg) result: matching lines of hosts and networks](assets/royifilemanager-search-files-strip.png)
  <figcaption>Search files (rg): the regular expression <code>localhost|loopback</code> in C:\Windows\System32\drivers\etc.</figcaption>
</figure>

!!! example "Find Where Localhost Is Named"
    Open `C:\Windows\System32\drivers\etc` and press ++alt+f7++.

    Press ++alt+r++ until the mode button shows RegEx (`.*`).

    Type `localhost|loopback` and press ++enter++: on a folder, the search runs
    then.

    Move to a line and press ++ctrl+q++: QuickView shows the file at that line.

On a folder, it runs on ++enter++. On shown or selected items, it runs as you
type. `.gitignore` doesn't apply: it reads ignored files too. It skips hidden
files and folders and files over 50 MB, and keeps at most 200 lines of a file.

### Scope

++alt+i++ opens the scope menu; ++1++ to ++4++ pick a scope.

| Scope                   | Searches                                                       |
| ----------------------- | -------------------------------------------------------------- |
| The folder              | Every file below the pane's folder                             |
| Shown items             | The rows the pane shows: a search result, or a filtered folder |
| Selected items          | The selected rows                                              |
| The other pane's folder | Every file below the other pane's folder                       |

A folder among the items is searched with every file below it. A search result
or a filtered folder starts on its shown items, even when none show: then pick
another scope. A result's items can be searched once it has finished.

### Text Patterns

| Mode    | Pattern             | Finds lines with                                  |
| ------- | ------------------- | ------------------------------------------------- |
| Literal | `todo`              | `todo` in any case: `TODO`, `Todo`                |
| Literal | `TODO`              | `TODO` only: a capital makes smart case sensitive |
| Literal | `connection string` | The phrase `connection string`                    |
| Glob    | `fix*bug`           | `fix`, then `bug` later on the line               |
| Glob    | `v1.?.0`            | `v1.`, one character, then `.0`                   |
| RegEx   | `\bTODO\b\|FIXME`   | The word `TODO`, or `FIXME`                       |

### Search Files Tokens

| Token    | Meaning                                                                            | Example              |
| -------- | ---------------------------------------------------------------------------------- | -------------------- |
| `ext:`   | Only these extensions, without dots, `;` between; case is ignored                  | `ext:py;md`          |
| `not:`   | Skip files and folders whose name or path matches these globs                      | `not:build;*.min.js` |
| `name:`  | Only files whose name matches a glob, or a `/regular expression/`; case is ignored | `name:test_*`        |
| `depth:` | At most this many folder levels; `1` is the folder's own files                     | `depth:1`            |
| `rows:`  | `lines` (default): a row per matching line; `files`: a row per file                | `rows:files`         |
| `enc:`   | `auto` (UTF-8, or UTF-16 with a byte-order mark) or `windows-1252`                 | `enc:windows-1252`   |
| `case:`  | `smart`, `sensitive` or `insensitive`                                              | `case:insensitive`   |
| `max:`   | Keep the first rows only (1 to 1,000,000); the result says `limited`               | `max:500`            |

### Search Files Examples

```text
TODO                          lines with TODO, in capitals
todo ext:py;md                todo in any case, in Python and Markdown files
TODO name:test_* not:venv     only in files named test_*, outside venv
TODO name:/^test_\d+\.py$/    only in files such as test_12.py
TODO rows:files               one row per file that has TODO
TODO depth:1                  the folder's own files only
fix*bug                       Glob: fix, then bug, on one line
\bTODO\b|FIXME                RegEx: the word TODO, or FIXME
```

### Find, Then Search

Search files (rg) on a result's shown items makes a chain: a pipeline of steps.

```text
Shift+F7   module ext:cpp;h     files named *module*.cpp or .h
Enter                           keep the result
Alt+F7     TODO                 lines with TODO in those files (Shown items)
Enter                           the path bar shows  C:\src › fd module ext:cpp;h › rg TODO
```

## Search Results

The path bar shows how the result was made and its count, with `running`,
`stopped` or `limited` while that applies.

| Key                    | Action                                                           |
| ---------------------- | ---------------------------------------------------------------- |
| ++enter++              | Open the file; on a folder or an archive row, browse it          |
| ++f3++ / ++f4++        | View / edit the file                                             |
| ++ctrl+q++             | QuickView: a matching line shows the file at that line           |
| ++f5++                 | Copy the files, each once, directly into the destination         |
| ++f6++                 | Move the files, each once, directly into the destination         |
| ++shift+f6++           | Rename the file of the row: its name, not its folder             |
| ++f8++ / ++delete++    | Move the files to the Recycle Bin; ++shift+delete++ deletes them |
| ++ctrl+c++ / ++f11++   | Copy the files to the clipboard / their paths                    |
| ++backspace++          | Back to where the search ran, with its filter and cursor         |
| ++ctrl+r++             | Run the chain again: each step on its input                      |
| ++ctrl+l++             | Edit this step's query; keeping it makes a new step              |

In QuickView, ++f3++ steps through the matches of a literal search.
Typing filters the rows, as in a folder; sorting works the same.

++enter++ on a folder or an archive row leaves the result for it: ++backspace++
then goes to its real parent folder, and ++alt+left++ returns to the result.

Rows act as their files, with their own icons. Open with, Calculate file hash,
Find blocking processes, Go to link target and Open in Explorer (at the folder
that holds the row) work on them, as in a folder. Properties shows the chosen
rows when their files share a folder, else the row under the cursor.

A result of lines gives its Text the room: Name takes 30% of the pane's width,
Line its digits and Text the rest, also when the pane grows. Widths you drag last
for the result on screen; folders keep their own.

With extended status (++ctrl+s++), the status bar marks the pane as
**Search result: fd \*.md** and totals the shown rows from what the search read:
files and their size, or lines and the files they are in, each file once.

With [directory sizes](tools.md#directory-size) on, a result's folder rows show
the sizes of their folders once its search has finished, and sort by them. A
folder inside another listed folder is read once, by the walk of the outer one.

### Addresses

A result has an address: its searches as text, which run again wherever you go
to it. The location bar shows it with `›`; click it to open Go To with the
address, ready to copy or edit.

| Address                                | Runs                                                        |
| -------------------------------------- | ----------------------------------------------------------- |
| `C:\src > fd *.cpp`                    | Find files `*.cpp` in `C:\src`                              |
| `C:\src > fd *.cpp > rg TODO`          | Then the lines with `TODO` in the files it found            |
| `C:\src > fd *.cpp > [test] rg TODO`   | The same, in those the Filter Bar text `test` showed        |
| `C:\logs > [*.log] rg error`           | `error` in the files the folder shows with `*.log`          |
| `C:\src > rg(mode:regex) ^\s*#include` | A toggle that differs from its default                      |
| `My Computer > es(regex:on) ^IMG_\d+`  | Everything, in its whole database                           |
| `C:\src > fd(ignore:off)`              | Flat view of `C:\src`                                       |

- A step is `fd`, `rg` or `es`, then its query line as you type it in the Search
  Strip. Steps are joined by ` > `. `[text]` before a step is the Filter Bar
  text it ran on; `(hidden)` right after it, as in `[*.log](hidden) rg error`,
  says the folder showed hidden entries.
- `fd` and `es` start a chain; `rg` searches a folder or the rows before it.
- Type an address in Go To (++ctrl+p++) or copy it to the clipboard and run
  **Go to clipboard path**. A malformed address says why. To build a pipeline
  by typing its address, with every option, see
  [Search Pipelines by Text](advanced.md#search-pipelines-by-text).
- **Add current folder to favorites** keeps a result as its address. After a
  restart, a pane that showed a result runs its address.
- A result of selected items, or of a query an address can't hold, has no
  address: after a restart, its pane opens the folder the search started from.

Within a session, ++alt+left++ shows a result's rows as they were; one whose rows
were freed for memory runs its search again.

### Changing Files in a Result

Copy, Move, Rename and Delete act on the files the rows show, as in a folder:

- **Each file once.** The matching lines of one file are one file; a file inside
  a chosen folder goes with its folder. Delete names a folder as **src and its
  contents**.
- **Checked twice.** Before the confirmation, each file is read again: one that
  is gone, or is now a folder instead of a file (or the reverse), is skipped, and
  the confirmation names it. Just before acting it is read once more, as the
  confirmation may have waited: a file that changed meanwhile is skipped and
  listed at the end. A file confirmed as a file is never deleted as a folder:
  what its path now holds stays.
- **Same names refuse.** Copy and Move refuse two files with the same name,
  ignoring case, before anything is written, and list them: both would land in
  one folder. Delete takes them; they stay in their own folders.
- **Drag copies.** Dragging rows to the other pane or to Explorer copies the
  files, each once; move them with ++f6++. A result takes no drop.

The result follows these changes without searching again: deleted files leave,
a renamed file keeps its row (and its mark) with the new name, and a file moved
within the folder the search ran in shows its new path. A file moved out of that
folder leaves the result. Each change shows at once; during one long operation,
the result updates about once a second.

| Change                                 | The result                                   |
| -------------------------------------- | -------------------------------------------- |
| `src\a.txt` deleted                    | Its row leaves                               |
| `src\a.txt` renamed to `b.txt`         | The row shows `src\b.txt`, still marked      |
| `src\a.txt` moved into `lib`           | The row shows `lib\a.txt`                    |
| `src\a.txt` moved to another disk      | Its row leaves                               |
| `src\b.txt` replaced by a moved file   | Its size and date are read again             |
| A file it cannot read now              | **Changed since the search: Ctrl+R updates** |
| A change it cannot follow surely       | **Changed since the search: Ctrl+R updates** |

A result of lines also shows **Changed since the search** when one of its files
changes: its lines may no longer match. A search still running when that happens
stops and keeps the rows it showed.

Changes made by other programs are not followed: ++ctrl+r++ updates the result.
Commands that need a folder of their own (New folder, Paste, Pack and the like)
explain that they work in a folder.
