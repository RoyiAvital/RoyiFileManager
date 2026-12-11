# {{ app_name }}

A keyboard-focused dual-pane file manager for Windows.

Minimal interface. Fast navigation. Powerful search. Commands are always close.

<figure class="product-shot" markdown>
  ![{{ app_name }} showing C drive and Windows folder](assets/royifilemanager-dual-pane.png)
  <figcaption>Minimalistic, Keyboard Focused Dual Pane UI</figcaption>
</figure>

!!! info "Fork of `fman`"
    The development began as a fork of [`fman`](https://github.com/mherrmann/fman) by [Michael Herrmann](https://github.com/mherrmann).

!!! hint "Inspiration"
    The workflow is highly inspired by [Sublime Text](https://www.sublimetext.com).

## Features

- **Data Safety** - Careful handling protects files during copies, moves, link operations and archive transfers.
- **Performance** - Architecture based on snapshot file listing, virtual rows and background projections for **responsiveness** and **reactivity**.
- **Fuzzy Find Files** - Search the path hierarchy with [`fzf`](https://github.com/junegunn/fzf) style search syntax.
- **Search Files (`rg`)** - Search file contents with [`ripgrep`](https://github.com/burntsushi/ripgrep): matching lines stream into the pane as a search result. The panel form stays as _Search files (UI Demo)_.
- **Find Files (`fd`)** - Find files by name, extension, date, size and type with [`fd`](https://github.com/sharkdp/fd): results stream into the pane as a search result you open, copy and search again. The panel form stays as _Find files with fd (UI Demo)_.
- **Find Files (Everything)** - Find files by name and path using the _built in_ [Everything](https://www.voidtools.com) search engine with the [everything search syntax](https://www.voidtools.com/support/everything/search_syntax) and a dedicated indexed folder manager: results from any drive stream into the pane as a search result. The dialog form stays as _Find files (Everything) (UI Demo)_.
- **Pane Filter** - Type directly in a pane to filter names with globs, anchors and negation.
- **QuickView Mode** - Preview the selected files over the other pane with ++ctrl+q++.
- **UI Components** - Build richer plug-ins with reusable dialogs, panels and controls.
- **Favorites** - Organize frequently used locations with ++ctrl+b++.
- **Batch File Renamer** - Preview, sort and filter a group before applying a [name template](tools.md#batch-file-renamer).
- **Robocopy** - Use [native Copy/Move commands](tools.md#robocopy) with their own overwrite and skip policies.
- **Text Editor and Viewer** - Connect external programs to ++f4++ and ++f3++ with predefined presets for [CudaText](https://github.com/Alexey-T/CudaText), [EmEditor](https://www.emeditor.com), [Notepad++](https://github.com/notepad-plus-plus/notepad-plus-plus), [Notepad 4](https://github.com/zufuliu/notepad4), [Ecode](https://github.com/SpartanJ/ecode), [Editpad](https://github.com/imluyg/editpad), [FastPad](https://github.com/coccor/Fastpad), [Fulgur](https://github.com/fulgur-app/Fulgur), [Nano Anvil](https://github.com/danpozmanter/lite-anvil), [Royi Text Editor](https://github.com/RoyiAvital/RoyiTextEditor), [Slate](https://github.com/jamesccupps/Slate) and [Token](https://github.com/HelgeSverre/token).
- **File and Folder Comparators** - Configure external comparison tools with predefined presets for [Beyond Compare](https://www.scootersoftware.com), [Meld](https://meldmerge.org), [Royi Text Merger](https://github.com/RoyiAvital/RoyiTextMerger), [SmartSynchronize](https://www.syntevo.com/smartsynchronize) and [WinMerge](https://github.com/winmerge/winmerge).
- **Archive Handling** - Utilizing `7Zip` library for a feature reach and _safe_ experience with archives.

[Learn the basics](basics.md), try [Everyday Workflows](workflows.md), or
[explore every feature and its availability](features.md).

## Development Guidelines

 - **Integrity**: Data safety above all.
 - **Foresighted**: Simple architecture to avoid edge cases.
 - **Focus**: Minimal UI with keyboard based workflow.
 - **Reactivity**: The UI response to user input.
 - **Reachability**: Accessible tools to reach any file / content with ease and speed.
 - **Modularity**: Easy integration of 3rd party tools for synergy.

## Focus in Practice

A file date could be formatted by detecting the OS locale, translating the date, and handling regional edge cases. Date filters and search results instead use ISO dates (`YYYY-MM-DD`): one predictable format with less conversion code. The pane's Modified column still follows the OS locale.

Performance wise, the gain of skipping the locale is small. About 1.97 [µs] per row.  
Still, every microsecond counts. The bigger benefit of ISO dates in filters and search is simpler, predictable behavior.
