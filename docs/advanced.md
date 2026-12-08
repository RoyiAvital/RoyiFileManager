# Advanced Notes

These notes cover behavior that matters during unusual or failed operations,
and search pipelines typed as text.

## File Transfers

Local Copy (`F5`) and Move (`F6`) prepare the whole transfer and ask about known
filename conflicts before changing files. Large selections can take time to
prepare; you can cancel while waiting.

After preparation, items are processed in order. Cancelling before transfers
start leaves files unchanged. Cancelling later does not undo completed copies
or moves.
Missing destination folders are created only after preparation succeeds.

If an item fails, choose **Yes** to skip it, **Yes to all** to skip later
errors without asking, or **Abort**. After **Yes to all**, one summary lists the
skipped errors at the end.

### Same-Named Files in One Batch

Overwrite prompts check only files already in the destination folder.
When one Copy, Move, Paste or Drop batch brings files with the same name from
different folders into one folder — for example from Windows Explorer search
results — later files overwrite earlier ones without a prompt. Only the last
file survives.

| Batch (from Explorer search)         | Destination (`C:\Dest`)     |
| ------------------------------------ | --------------------------- |
| `C:\A\report.txt`, `C:\B\report.txt` | Only `C:\B\report.txt` kept |

For Move, earlier files are also removed from their original folders.

Copy (++f5++) and Move (++f6++) from a [search result](search.md#changing-files-in-a-result)
refuse such a batch before anything is written and list the names. Files from several folders
always land directly in the destination, whatever their order; a file inside a
chosen folder is copied or moved once, with its folder.

### Local Copies

- A copy is completed in temporary space beside the destination before it is
  published. Keep enough free space for the new file.
- Overwriting links and merging folders through directory links are refused.
- If a Windows replacement error reports a recovery file, keep it until you
  have checked the destination.

### Local Moves

- Within the same drive, Move normally changes the item's location without
  copying its contents.
- Between drives, each file is copied successfully before its original is
  deleted. If copying fails, that original stays in place.

### Archives

- Archives are read-only. To change one, unpack it, change the files and pack
  them into a new archive.
- A copy out of an archive extracts all chosen items in one 7-Zip run into
  temporary space beside the destination, then moves them into place. Keep
  enough free space for the extracted items. A failed or canceled run copies
  nothing; Cancel while items are moved into place keeps those already moved.
  An item that cannot be moved into place is skipped and named at the end.
- Unpack and Pack only create. An existing destination is refused.

See the [archive guide](archives.md), [file-system link behavior](file-system-operations.md)
and the Core plug-in's detailed
[local transfer](https://github.com/RoyiAvital/RoyiFileManager/blob/main/src/main/resources/base/Plugins/Core/README.md#local-transfers)
and [archive transfer](https://github.com/RoyiAvital/RoyiFileManager/blob/main/src/main/resources/base/Plugins/Core/README.md#archive-transfers)
documentation.

## Search Pipelines by Text

A [search result's address](search.md#addresses) is its pipeline as text: a
folder, then each step. Type an address and the whole pipeline runs, without
opening the Search Strip for each step.

1. Press ++ctrl+p++ (Go To), type or paste the address and press ++enter++. Or
   copy it and run **Go to clipboard path**.
2. The steps run in order; the pane shows the last step's result. ++backspace++
   goes back a step, with the Filter Bar text that step ran on.
3. To change a pipeline, click the location bar of its result: Go To opens with
   its address. Edit a step and press ++enter++.
4. To keep a pipeline, run **Add current folder to favorites** on its result.
   Opening the favorite runs it again.

!!! example "Find, Then Search, in One Line"
    [Find, Then Search](search.md#find-then-search) builds this pipeline in the
    Search Strip, a step at a time. As an address, it is one line:

    ```text
    C:\src > fd module ext:cpp;h > rg TODO
    ```

    Find files (fd) lists the `.cpp` and `.h` files whose name contains
    `module`; Search files (rg) lists their lines with `TODO`.

!!! example "Python Files With a Hard-Coded Timeout"
    The Python files that import `requests`, then their lines that set a
    timeout to a number, in three steps:

    ```text
    C:\src > fd ext:py > rg(rows:files) import requests > rg(mode:regex) timeout\s*=\s*\d+
    ```

    | Part                               | Does                                                       |
    | ---------------------------------- | ---------------------------------------------------------- |
    | `C:\src`                           | The folder the pipeline starts from                        |
    | `fd ext:py`                        | The Python files below it                                  |
    | `rg(rows:files) import requests`   | Those with `import requests`: a row per file, not per line |
    | `rg(mode:regex) timeout\s*=\s*\d+` | Their lines that set `timeout` to a number, as a RegEx     |

    The result lists `requests.get(url, timeout=30)`, not `timeout=None`.

### Writing an Address

```text
source > [filter](hidden) tool(option:value ...) line > ...
```

- **Source**: a folder, such as `C:\src` or `\\server\share\logs`, or
  `My Computer` for the whole Everything database.
- **Tool**: `fd` (Find files), `rg` (Search files) or `es` (Find files
  (Everything)). `fd` and `es` start a pipeline; `rg` may start one or follow
  any step. `My Computer` takes `es` only.
- **Line**: the Search Strip's query line as you type it, tokens included, up
  to the next step. Spaces around an `fd` or `rg` line are dropped, as the
  Search Strip drops them; an `es` line is read as typed. A ` > ` stays in the
  line unless a tool or `[` follows it: `rg a > b` searches for `a > b`.
- **Filter**: `[text]` before a step searches what the Filter Bar text `text`
  shows of the step before it: `C:\src > fd *.cpp > [test] rg TODO`. Before the
  first step, an `rg`, it filters the folder: `C:\logs > [*.log] rg error`. In
  the text, `]]` is a `]`. `(hidden)` right after the first step's brackets says
  the folder showed hidden entries.
- **Options**: the Search Strip's toggles, in parentheses after the tool, in any
  order. Write only those that differ from their defaults; a result's address
  lists them sorted by name.

| Option        | Tool       | Values                              | Default                       | Strip key |
| ------------- | ---------- | ----------------------------------- | ----------------------------- | --------- |
| `mode`        | `fd`, `rg` | `literal`, `glob`, `regex`          | `glob` (fd), `literal` (rg)   | ++alt+r++ |
| `case`        | `fd`, `rg` | `smart`, `sensitive`, `insensitive` | `smart`                       | ++alt+c++ |
| `recursive`   | `fd`, `rg` | `on`, `off`: subfolders             | `on`                          | ++alt+s++ |
| `hidden`      | `fd`       | `on`, `off`: hidden entries         | `off`                         | ++alt+h++ |
| `ignore`      | `fd`       | `on`, `off`: honor ignore files     | `on`                          | ++alt+g++ |
| `links`       | `fd`       | `on`, `off`: follow symbolic links  | `off`                         | ++alt+l++ |
| `rows`        | `rg`       | `lines`, `files`                    | `lines`                       | ++alt+w++ |
| `match_case`  | `es`       | `on`, `off`                         | `off`                         | ++alt+c++ |
| `whole_words` | `es`       | `on`, `off`                         | `off`                         | ++alt+w++ |
| `match_path`  | `es`       | `on`, `off`                         | `off`                         | ++alt+p++ |
| `regex`       | `es`       | `on`, `off`                         | `off`                         | ++alt+r++ |

An address is one line, of at most 8 steps and 2,000 characters. A malformed one
says why, such as `Unknown tool "fx": use fd, rg or es.`, and the pane stays
where it is.
