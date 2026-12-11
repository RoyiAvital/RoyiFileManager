# QuickView 006: Videos (Windows Media Foundation)

QuickView plays local video files with a minimal set of controls, now, on Qt 5.
Qt 5's multimedia module decodes through Windows Media Foundation, so the codecs
are those Windows provides; nothing is bundled. Before the application renames,
moves, overwrites or deletes the shown video or a folder above it, QuickView
releases the file, so the operation proceeds. This is the interim solution:
[QuickView 008](../Plan/QuickView008.md) moves the same preview to Qt 6's FFmpeg backend
after the [PyQt6 Migration](../Plan/PyQt6Migration.md).

Status: Completed (2026-12-11): implemented, reviewed, the review's changes
applied and the portable build verified. A
prototype of the Initial Design ran inside the application. Until 2026-12-11
this document held the Qt 6 design, split from
[QuickView002](../Done/QuickView002.md) on 2026-10-27; that design and its
reviewer record moved to [QuickView 008](../Plan/QuickView008.md) (created as
QuickView 007; renumbered when 007 became audio files).

## Task & Guidelines

- **Goal**: operator, 2026-12-11: "The feature I miss the most is Video support
  in QuickView. See `Plan\QuickView006.md`. Yet I don't want to wait to the
  migration to `PyQT 6`. I think I am OK with interim solution based on what
  Windows provides." Preview the video under the cursor as QuickView previews
  images, PDFs and tables.
- **Operator Decisions** (2026-12-11, on the first draft):
  - Test videos: "Do not add videos in project commit. Just a recipe to download
    and test. Make sure not to add teh tests to the GitHub action but only
    dedicated for video features."
  - Rotation: "If you can read the metdata for rotation, great. Otherwise, I'd
    not bother. This is an interim solution." It can: see Evidence.
  - File operations: "Make sure the video play does not block file operations."
  - The frame rate: "Ad the FPS as well."
- **Operator Decisions** (2026-12-11, on the review):
  - Rotation controls: "Also, add buttons to rotate the video by 90 [Deg] clock
    wise and counter clock wise." With keys `R` and `L` as well, chosen from a
    proposal.
  - File access: Media Foundation opens the file and the application releases
    it before its own changes, chosen over the shared handle and reader thread.
    Other programs cannot rename or delete the shown video meanwhile.
- **Operator Decision** (2026-12-11, during implementation): opening a video
  blocks the Qt thread for 70–170 ms inside Qt 5's Media Foundation backend; a
  player thread would avoid it. "I want the simpler solution. 160 ms is almost
  instant." The player stays on the Qt thread.
- **Scope**:
  - **Included**:
    - Local and accessible UNC regular files, under QuickView's existing
      local-file policy.
    - Suffixes `.mp4`, `.m4v`, `.mov`, `.3gp`, `.mkv`, `.webm`, `.avi`, `.wmv`,
      `.asf`, `.ts`, `.m2ts`, `.mts`, `.mpg` and `.mpeg`. What plays depends on
      the codecs Windows has, not on the suffix.
    - Controls: Play/Pause, Mute, Rotate Left, Rotate Right and a seek slider
      with elapsed and total time. Keys while QuickView has focus: `Space`
      (Play/Pause), `M` (Mute), `R` (90° clockwise) and `L` (90°
      counterclockwise). The aspect ratio is kept, letterboxed. Rotation turns
      the view only; the file is never written.
    - An information line: the container, the frame size, the frame rate and
      the rotation shown, when not zero (`MP4  1280 x 720  |  29.97 fps`).
    - Rotated videos, such as a phone's, shown upright.
    - A file starts paused on its first frame, muted. Play is explicit.
    - Previewing never blocks a file operation of the application: Rename,
      Move, Copy, Recycle Bin and permanent Delete of the shown video, and of its
      folder or a folder above it, work while it is shown or plays. A change to
      the video or its folders stops its playback. Other programs cannot rename,
      move or delete them until QuickView shows another file or closes, as with
      File Explorer's preview pane.
  - **Excluded**: autoplay, a volume slider, extra seek keys, playlists, streams
    and URLs, subtitles, fullscreen, audio-only files, external players,
    settings and persistence. Bundling decoders: codecs Windows lacks are
    installed by the user ([QuickView 008](../Plan/QuickView008.md) bundles FFmpeg's).
    Committed test videos and video tests in GitHub Actions.
  - **Compatibility**: the public `fman` plug-in APIs and QuickView's image,
    text, PDF and table previews are unchanged. Windows 10 and 11, x64.
- **Acceptance Criteria**:
  - An H.264/AAC MP4 plays visibly in source and portable builds. Play is
    explicit, audio starts muted and Mute toggles it.
  - Seeking, Pause and the end of a file work; Play after the end restarts from
    zero.
  - While the video is shown or plays, Rename, Move, Copy, Recycle Bin and
    permanent Delete of it succeed, and so do Rename, Move, Recycle Bin and
    Delete of its folder. Copying another file into its folder or creating a
    folder there does not stop playback. Switching files or closing QuickView
    releases the player and the file.
  - A rotated phone video shows upright; the information line shows the frame
    rate Windows reports.
  - Rotate Right and `R` turn the view 90° clockwise, Rotate Left and `L` 90°
    counterclockwise; the information line shows the rotation. The file's bytes
    and modification time are unchanged.
  - A codec Windows lacks, a file without a video stream Windows can decode, a
    damaged file or a missing Media Foundation shows an inline message naming
    the reason. Selecting another file recovers; images,
    text, PDFs and tables are unaffected.
  - The Qt thread's longest pause stays at most 17 ms while the recipe's 1080p60
    clip plays. Opening a video blocks it once, for at most about 170 ms, and
    leaving one for about 20 ms (operator decision above). That clip's first
    frame paints within 500 ms after QuickView's 100 ms selection debounce
    (recorded).
  - With QuickView off, or no video selected since start, the multimedia module
    is not imported and no thread or player exists.
  - The dedicated video suite (`python build.py test-video`) passes on a machine
    with the Store's video extensions; `python build.py test` and the GitHub
    workflows neither download videos nor run it.

## Design Review

### Initial Design - Claude Opus 5.5

- Date: 2026_12_11
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: Extra High
- Context Window: 1M

- **Revision**: revised the same day, before any review, for the Operator
  Decisions above: the file-operation guarantee, rotation, the frame rate and
  downloaded test videos.
- **Evidence**: probes in a disposable folder, 2026-12-11. Windows 11 build
  26300, Qt 5.15.15 and PyQt 5.15.11 from conda-forge, with the Store's HEVC,
  VP9 (Web Media), AV1 and MPEG-2 video extensions installed. Test files were
  made with `ffmpeg` for the probe only.
  - The environment's PyQt5 already ships `QtMultimedia` with two Windows
    backends: `wmfengine` (Media Foundation) and `dsengine` (DirectShow). Qt
    picks DirectShow unless `QT_MULTIMEDIA_PREFERRED_PLUGINS` names
    `windowsmediafoundation` and the player is created without the
    `VideoSurface` flag: that flag selects DirectShow, the only backend that
    advertises it. Qt reads the variable once, at the first player.
  - Playback of 3-second files into a custom surface, muted:

    | Test file (3 s, 320x240)        | Media Foundation         | DirectShow (Qt 5 default) |
    | ------------------------------- | ------------------------ | ------------------------- |
    | H.264/AAC in MP4, MOV and MKV   | Plays                    | Fails to load             |
    | H.264 MP4 without audio         | Plays                    | Fails to load             |
    | HEVC/AAC MP4 (Store extension)  | Plays                    | Fails to load             |
    | VP9/Opus WebM (Store extension) | Plays                    | Fails to load             |
    | AV1 MP4 (Store extension)       | Plays                    | Fails to load             |
    | MPEG-2/MP2 TS (Store extension) | Plays                    | Fails to load             |
    | MJPEG/PCM AVI                   | Plays                    | Plays                     |
    | WMV2/WMA WMV                    | Plays                    | Plays                     |
    | Truncated MP4                   | `Failed to load source.` | Fails to load             |

  - Seeking worked on every playable file. Opened by URL, the first frame came
    after 74–360 ms; the first file of a process includes Media Foundation's start.
  - Opened by URL, Media Foundation locks the file while it is shown: Rename
    fails. `stop()` with empty media does not release it, even after 3 s.
    Deleting the player does: within 16 ms with `deleteLater`, or at once with a
    synchronous delete, which costs 8–16 ms on the Qt thread.
  - Opened through a `QFile` on a handle with `FILE_SHARE_DELETE` and passed as
    the player's stream, the file was renamed, then deleted (permanently and to
    the Recycle Bin) while it played; playback and seeking went on. Five frames
    took 460–536 ms, on the Qt thread's stream or on a reader thread's.
  - `pause()` on a loaded file shows no frame. Playing muted and pausing on the
    first frame shows it. Calling `pause()` from inside the surface's
    `present()` made the process fail fast (`0xC0000409`) when the player was
    later deleted, for H.264; a pause queued with `QTimer.singleShot(0, ...)`
    did not.
  - A surface freed before its player crashed the process (access violation).
  - `QVideoWidget` becomes a native child window (`WA_NativeWindow`) with this
    backend.
  - `present()` runs on the Qt thread at the full frame rate. Mapping a frame and
    copying it into a `QImage` costs a median 1.7 ms (p95 4.9 ms) at 1080p and
    6.0 ms (p95 10.8 ms, maximum 13 ms) at 2160p. A smooth letterboxed paint
    costs 0.6–2.4 ms.
  - The frozen build would gain about 2.1 MB: `Qt5Multimedia`, `wmfengine`, two
    audio plug-ins and `QtMultimedia.pyd`. These are Qt's glue to Windows, not
    decoders: no codec can be bundled this way.
  - File operations on a playing video, run with the application's own code
    (`LocalFileSystem`, `CopyFile`, Move by copying), each on a fresh copy of
    `bear-1280x720.mp4`:

    | Operation, by the application's own code | Shared handle (the design)   | Opened by URL |
    | ---------------------------------------- | ---------------------------- | ------------- |
    | Rename (F2)                              | Works                        | Refused       |
    | Move in the volume (F6)                  | Works                        | Refused       |
    | Move by copying (another volume)         | Works                        | Refused       |
    | Copy (F5)                                | Works                        | Works         |
    | Copy over it (overwrite)                 | Works                        | Refused       |
    | Permanent Delete                         | Works                        | Refused       |
    | Recycle Bin                              | Works                        | Not tested    |
    | Attributes (read-only, hidden)           | Works                        | Works         |
    | Permanent Delete of its folder           | Works                        | Refused       |
    | Rename its folder                        | Refused; works after release | Refused       |
    | Move its folder in the volume            | Refused; works after release | Refused       |

    Playback went on through every operation that worked. Windows refuses to
    rename a folder holding an open file, even one opened for sharing delete;
    deleting the player and closing the stream first took 16–17 ms, and the
    folder was then renamed and moved.
  - Rotation: Media Foundation does not rotate frames; a clip rotated by 90°
    still arrives as 1280x720. Windows' property system reports it:
    `System.Video.Orientation` is 90 for that clip and 0 for the others.
  - The frame rate: `System.Video.FrameRate` (frames per 1,000 seconds) gave
    29970 and 30000 for the clips; `ffprobe` agrees (30000/1001 and 30).
  - A prototype of this design ran inside the application (a script patching
    QuickView in-process, not repository code): the H.264, rotated and AVI
    clips of the recipe, paused, played, upright, with the frame rate and with
    the codec message. Its captures were shown to the operator; PNG files are
    not committed. Destroying the overlay with the reader thread still running
    ended the process (`0xC0000409`); ending the thread in the overlay's
    `dispose()` fixed it.
  - The recipe's 1080p60 clip plays, as 1920x1080 frames.
- **Architecture & Data Flow**:
  - **Routing**: `load_preview` in
    [quick_view_images.py](../src/main/python/fman/impl/quick_view_images.py)
    returns `kind='video'` with the native path for the suffixes above, after
    the same local-file checks as PDF. On the loader's thread it also reads
    `System.Video.Orientation` and `System.Video.FrameRate` from Windows'
    property system (`pywin32`, already a dependency; COM initialized on that
    thread) and returns them with the path; a missing property is no rotation
    and no frame rate. Workers create no multimedia objects.
  - **Backend**: a new `fman.impl.quick_view_video` module, imported with the
    first video. Before the first player it sets
    `QT_MULTIMEDIA_PREFERRED_PLUGINS=windowsmediafoundation`, creates the player
    without flags and removes the variable again, so programs QuickView's host
    launches do not inherit it. A player whose service is not Media
    Foundation's (`MFPlayerService`) is refused with "Video playback needs
    Windows Media Foundation": DirectShow cannot open MP4.
  - **Reading**: one reader `QThread` per QuickView session, started with the
    first video. On it, the file is opened with `CreateFileW` (read access;
    sharing read, write and delete) and wrapped in a `QFile` that owns the
    handle, so a slow share never blocks the Qt thread. The player gets the file
    as its stream, with the file's URL as the type hint. Qt's stream adapter
    works on its stream's thread, so reads stay off the Qt thread too (to
    verify, see Planned Tests). A stale open is closed on the reader thread.
  - **Frames**: a `QAbstractVideoSurface` (RGB32 and ARGB32, no handle types)
    owned by the video view, so it outlives every player. `present()` keeps the
    latest valid frame without copying it, schedules a repaint and returns; it
    never calls the player. Invalid frames, such as the flush at Stop, are
    ignored. `paintEvent` maps the frame, wraps its bits in a `QImage`, paints it
    letterboxed, smoothly scaled and turned by the file's rotation, then unmaps
    it. Frames that arrive between paints are dropped.
  - **View and controls**: a `VideoPreview` widget in the overlay's stacked
    content, created lazily like the PDF and table views
    ([quick_view.py](../src/main/python/fman/impl/quick_view.py)). Like the PDF
    view it has its own control row, and the overlay's image controls are
    hidden. The slider seeks once on release and is disabled when the media is
    not seekable. The end of media stops; Play restarts from zero. Hiding
    QuickView pauses playback, as for animations. Errors are centered on the
    canvas, as other previews show theirs, and the controls are disabled. As
    the prototype drew it:

    ```text
    Bear 1280x720 (H.264).mp4                                            [x]
    +--------------------------------------------------------------------+
    |                       (letterboxed, upright)                       |
    +--------------------------------------------------------------------+
    [>]  ======o--------------  0:01 / 0:02  [mute]  MP4  1280 x 720  |  29.97 fps
    ```
  - **Start**: a new file plays muted until its first frame; a pause queued
    from that frame leaves it paused at zero, its frame shown.
  - **Lifetime**: one player per accepted file. On a file switch, closing
    QuickView, closing the window or teardown: disconnect, stop and delete the
    player, then close the stream on the reader thread once the player is gone,
    since Qt's stream adapter reads it until then. Signal handlers check the
    session generation and ignore a retired player. The overlay's `dispose()`
    ends the reader thread (quit, then wait) before the overlay is destroyed: a
    `QThread` destroyed while running ends the process.
  - **File operations**: two layers keep QuickView from blocking them.
    - The shared handle lets every change to the video itself proceed while it
      plays: Rename, Move, Copy over it, Recycle Bin and Delete.
    - A folder holding an open file cannot be renamed or moved, so QuickView
      releases the video before such a change. While a player is open, the
      session registers its file with `MotherFileSystem`. Its `_writable()`,
      which every change of the application passes before any provider runs,
      compares each changed URL with that file: for the file's folder or a
      folder above it, it asks QuickView to release first (one string compare;
      nothing otherwise). The release runs on the Qt thread: the current frame
      is copied once, the player deleted and the stream closed on the reader
      thread, while the operation's thread waits (16–17 ms measured). The view
      keeps the frame, paused; Play reopens the file at the same position, if
      it is still there.
    - Programs outside the application, such as File Explorer, cannot rename the
      video's folder while it is shown, as with Explorer's own preview pane.
  - **Errors**: shown inline, as other previews show theirs: a missing backend,
    an unsupported codec (naming the Store extensions), a damaged file or a read
    error. Selecting another file recovers.
  - **Threading and failure**: Media Foundation decodes and plays audio on its
    own threads; the Qt thread receives frames and paints. Playback is
    in-process: a decoder crash or a hung teardown can affect the application.
    No sandbox or hard cancellation is claimed.
- **Alternatives Considered**:
  - **Wait for Qt 6** ([QuickView 008](../Plan/QuickView008.md)): rejected by the
    operator for now; it follows.
  - **Qt 5's default DirectShow backend**: rejected; it opens no MP4, MKV, WebM
    or TS here.
  - **Opening by URL**: rejected; the file stays locked while shown, so
    QuickView would block Rename, Move and Delete, against its documented
    behavior ("QuickView does not block operations").
  - **`QVideoWidget`**: rejected; a native child window inside the overlay,
    with its own z-order, focus and transparency issues.
  - **Media Foundation directly** (`IMFMediaEngine` or the source reader)
    through `ctypes`: rejected; a large COM surface in Python and audio on a
    separate path, for what Qt already wraps.
  - **Windows Media Player's ActiveX control** (`QAxWidget`): rejected; an
    optional Windows feature and a native window with its own interface and
    focus.
  - **A helper process**, as for PDFs: rejected for now; 1080p30 frames are about
    250 MB/s over a pipe, and audio would need its own path.
  - **A poster frame from the shell's thumbnail**: no playback; a possible later
    fallback.
  - **Releasing before every `File` command**, or before every command:
    rejected. Categories do not follow what changes files (Batch File Renamer is
    `Tools`, Open is `File`), and releasing on every command would stop playback
    for unrelated ones. The change boundary above is exact.
  - **Documenting the folder limitation instead**: rejected by the operator's
    decision; the release costs one comparison per change.
  - **Reading rotation from the MP4 header**: unnecessary; Windows' property
    system covers MP4, MOV and the other containers it indexes.
- **Runtime Effects**:
  - **Off, or no video yet**: nothing imported, started or opened; no
    environment change.
  - **First video**: `QtMultimedia` is imported, the reader thread starts and one
    player is created; Media Foundation starts its work queues, a decoder and
    the audio renderer.
  - **Each video**: the loader's thread reads two properties through Windows'
    property handler for the file (to measure on a slow share).
  - **Playing**: the Qt thread's work per frame is one repaint (0.6–2.4 ms of
    painting measured; the copy is avoided). Memory: Media Foundation's sample
    pool and one retained frame (8 MB at 1080p, 33 MB at 2160p).
  - **Switching**: deleting the player costs 8–16 ms on the Qt thread
    (measured); the file is released at once. The worst case of Qt's wait for
    Media Foundation's session to close is to be measured.
  - **File operations**: a change whose URL is the video's folder or a folder
    above it waits 16–17 ms for the release (measured); any other change costs
    one string comparison, and none while no video is open.
  - **Codecs**: nothing is bundled. Windows includes H.264, AAC, MP3, WMV, WMA
    and MJPEG and the MP4, MOV, MKV, AVI and ASF containers (N editions need the
    Media Feature Pack). HEVC, VP9 with WebM, AV1 and MPEG-2 need Microsoft
    Store extensions; HEVC's has a small fee. The user documentation says so.
  - **Settings and persistence**: none. **Packaging**: about 2.1 MB.
- **Planned Tests**: all in a dedicated suite, `src/videotest/python`, run by
  `python build.py test-video`. `python build.py test` discovers only its own
  three folders, and the GitHub workflows run `test`, `test-docs`, `freeze`,
  `smoke-everything` and `package`, so neither downloads a video nor runs these
  tests (operator decision).
  - **The download recipe**: `test-video` first fetches the clips below into
    `target/video-fixtures` (ignored by Git), verifies each by SHA-256 and reuses
    verified files offline, as `build.py` does for `7za.exe`. Nothing is
    committed; about 3.2 MB in all. Two sources:
    - The bear clips: Chromium's media test data at commit
      `d91e900f5d57d3b2b2e4b18ad1e1b1b70b54cf13`, under Chromium's BSD license,
      with their provenance in its `media/test/data/README.md`:
      `https://raw.githubusercontent.com/chromium/chromium/<commit>/media/test/data/<clip>`.
    - Big Buck Bunny (Blender Foundation, CC BY 3.0), as encoded by
      test-videos.co.uk:
      `https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/1080/Big_Buck_Bunny_1080_10s_1MB.mp4`.
      A website, not a pinned commit: its SHA-256 refuses a changed file.

    | Clip                              | Covers                                            | Bytes     | SHA-256                                                            |
    | --------------------------------- | ------------------------------------------------- | --------- | ------------------------------------------------------------------ |
    | `bear-1280x720.mp4`               | H.264 and AAC in MP4: Windows' own codecs         | 715,963   | `bcb75d3db0a1a5056f4cd5c770ceccdb4cae920f21abb8139b29cd9ad39e3857` |
    | `bear_silent.mp4`                 | H.264 without audio                               | 30,451    | `b481b7037c446f6bebfba392963e401c1cf6ef7847ee50b3bcf7c0a502505c2a` |
    | `bear-1280x720.ts`                | H.264 and AAC in an MPEG transport stream         | 780,012   | `9a9ea4fd30e520f7a3ae55511985920f85ba4f04f56f9c7bde0ad2978bed26b7` |
    | `bear_rotate_90.mp4`              | Rotation 90° and 30 fps                           | 63,080    | `433e32570d5b2960a2045924c0fa8f54bd479461c0881cdac65379aed3f42060` |
    | `bear-1280x720-hevc.mp4`          | HEVC (Store extension)                            | 354,518   | `7420b22867567661cc1e76223d45453825c3ae787fbda615d85ae69dd3138226` |
    | `bear-vp9-opus.webm`              | VP9 and Opus in WebM (Store extensions)           | 101,414   | `c7fd18fbb644ca6f49c56cf386e679c0290e79cd50234ddfed9945f71bf07deb` |
    | `bear-av1.mp4`                    | AV1 (Store extension)                             | 24,355    | `2081972026e679775013102a63280331d8fae236dc8efef4ce4878a822cf4501` |
    | `bear.avi`                        | MPEG-4 part 2 and AC-3: the missing-codec message | 103,714   | `3a2a06920897a72324a6d4f2b4770219870bb9b6b8ac201fb24846024e396239` |
    | `Big_Buck_Bunny_1080_10s_1MB.mp4` | H.264 1920x1080 at 60 fps, 10 s: responsiveness   | 1,046,987 | `38d763af0161e28145e6300d9a5b3b1e4a387ed8f6c4ba7ac1a5f2948d8fac51` |

    The suite makes a truncated copy of `bear-1280x720.mp4` (its first 2 KB) for
    the damaged-file case. Cases needing a Store extension skip, naming it, when
    its decoder is missing; a skip is not a pass for a release.
  - **Unit** (a fake player and surface): suffix routing and the local-file
    policy; the rotation and frame-rate properties, missing ones included;
    lazy import and creation; the muted, paused start through a queued pause;
    stale signals ignored after a switch; one seek on slider release; disposal
    order (player before stream; surface outlives player; reader thread ended
    in `dispose()`); pause when hidden; refusal when the service is not Media
    Foundation's; the release asked only for the playing file's folder or a
    folder above it.
  - **Qt integration**: painted frames change after Play and stop on Pause;
    seek; the end of media; Mute; the rotated clip painted upright; the
    information line with its frame rate; the AVI's missing-codec message and
    the truncated file's error, centered; an image and a PDF preview correctly
    after a video.
  - **File operations**: the Evidence table as tests, with the application's
    own operations on a playing video: each succeeds, including Rename and Move
    of its folder through `MotherFileSystem`, and the video's bytes reach the
    destination unchanged. The Recycle Bin case runs only with an explicit
    option, since it fills the user's Recycle Bin.
  - **Threading**: a test device that records its reading thread and sleeps on
    each read: reads never run on the Qt thread, and the Qt thread's heartbeat
    stays at most 17 ms.
  - **Responsiveness** (recorded): the heartbeat while the 1080p60 clip plays and
    while the cursor moves through the recipe's clips; the first frame of the
    1080p60 clip.
  - **Soak**: 200 open-and-switch cycles; handles and working set stay bounded.
  - **Packaging**: `package` checks that the frozen build holds
    `QtMultimedia.pyd`, `wmfengine.dll` and the audio plug-ins. It plays
    nothing and needs no video. A manual portable smoke plays the MP4.
- **Open for the Review**:
  - The release hook: `MotherFileSystem` learning of QuickView's open file is a
    host-internal coupling. Is it the right boundary, or is a narrower one
    available?
  - The paused frame after a release: copying it once keeps it valid after the
    player is gone; is holding the last `QVideoFrame` instead safe?
  - The property read on a slow share: a time bound, or let the loader's
    existing cancellation discard it?
  - Qt's stream adapter reading on the reader thread: confirmed only by the
    planned threading test.
  - `package`'s presence check of the multimedia files runs in the release
    workflow; it plays no video, but confirm it fits the operator's decision.

### Review - Gemini 4 Neon

- Date: 2026_12_11
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Approved with changes
- **Findings**:
  1. **Release hook in `MotherFileSystem._writable` over-triggers, misses merge-moves and needs normalized path matching (High)**.
     - *Over-triggering*: `MotherFileSystem._writable()` ([mother_fs.py](../src/main/python/fman/impl/plugins/mother_fs.py)) runs on additive and destination calls (`makedirs`, `mkdir`, `touch`, `copy`/`prepare_copy` destination and `move`/`rename_no_replace` destination). Because `FileTreeOperation._gather_files()` ([fileoperations.py](../src/main/resources/base/Plugins/Core/core/fileoperations.py)) runs `makedirs(dest_dir, exist_ok=True)` at the start of every Copy or Move, copying an unrelated file into the video's folder or creating a new subfolder (`F7`) inside it would trigger release and stop playback.
     - *Merge-move and delete-pending gap*: `FileTreeOperation._merge_directory()` moves children one by one (calling `prepare_move` on the video file, not its folder) and then `MoveFiles._do_postprocess_directory()` checks `iterdir(src)` before `delete(src)`. On Windows 10, FAT32/exFAT or SMB, a deleted file held open via `FILE_SHARE_DELETE` remains visible as delete-pending until closed, so `_is_empty(src)` can return `False` and leave the folder behind (and recreating the same filename hits `STATUS_DELETE_PENDING`).
     - *Path comparison*: A raw string compare fails across Windows case differences, trailing slashes, non-segment prefixes (`C:\Vid` matching `C:\Videos\clip.mp4`), mapped drives (`Z:\dir` vs resolved `\\server\share\dir`) and symlink/junction ancestors (since `load_preview` resolves the URL).
     - *Note*: `Robocopy` (`MoveWithRobocopy`) spawns `robocopy.exe` directly without calling `MotherFileSystem`; document it alongside external programs. Also include Recycle Bin of the video's folder in the file-operation coverage.
  2. **Reader `QThread` shutdown/release hang and probed `wmfengine` multi-thread stream access (High)**.
     - *Probed in the active environment* (Qt 5.15.15 / PyQt 5.15.11, `MFPlayerService`, custom `QIODevice` moved to a `QThread`): `readData()` runs on the reader `QThread` (confirming the reader thread is needed; without it, `readData()` runs on the Qt thread). However, `size()` and `seek()` run synchronously on the **Qt main thread** inside `setMedia()`, and **`seek()` and `size()` are also called directly on Media Foundation's worker threads**, not marshaled to the reader `QThread`.
     - *Shutdown/release hang*: Scope includes accessible UNC files. Because the reader `QThread` performs blocking `CreateFileW` and `ReadFile`, calling an unbounded `reader_thread.wait()` in `overlay.dispose()` or blocking Qt on the reader thread during folder release can freeze the UI or block exit on a stalled share.
     - *Ordering hazard*: Queuing a new file's `CreateFileW` on the reader `QThread` before deleting the previous `QMediaPlayer` can stall `delete player` on Qt while `MFStream` waits for the reader thread's event loop.
  3. **`QVideoFrame` teardown safety, bottom-up RGB32 scanlines and rotation format (Medium)**.
     - Retaining a `QVideoFrame` past `delete player` is **not** safe: in `wmfengine`, frames wrap EVR/Media Foundation buffers tied to the session's presenter/allocator. Even during ordinary switches and teardown, the surface's retained `QVideoFrame` must be dropped (`None`) **before** deleting the player.
     - Media Foundation RGB32 frames frequently arrive bottom-up (`QAbstractVideoSurface.surfaceFormat().scanLineDirection() == QVideoSurfaceFormat.BottomToTop`). Wrapping `frame.bits()` in `QImage` without checking `scanLineDirection()` and `bytesPerLine()` will paint affected clips upside-down. Also verify `frame.map()` succeeds, check `mappedBytes() >= bytesPerLine * height`, keep the wrapper `QImage` strictly inside `paintEvent` and unmap in `try...finally`.
     - Handle `0`, `90`, `180` and `270` orientations (ignoring unknown values), swap aspect dimensions for `90`/`270` and specify the exact info-line rotation text and whether dimensions are coded or displayed.
  4. **Missing regular-file check, audio-only/video-less containers and `propsys`/COM hygiene (Medium)**.
     - `load_preview` ([quick_view_images.py](../src/main/python/fman/impl/quick_view_images.py)) skips `os.stat` (`S_ISDIR`/`S_ISREG`) for PDF because the PDF helper checks the file itself. Following "the same local-file checks as PDF" would pass a folder named `clip.mp4` into `CreateFileW` and Windows' property store. Match `load_csv_preview` / `load_image` instead (`S_ISDIR`, `S_ISREG` and zero-byte files).
     - A container with a supported audio codec (e.g. AAC) and an unsupported or absent video codec (e.g. HEVC without the Store extension, or an audio-only `.mp4`) can open and play muted to `EndOfMedia` with zero video frames and no `QMediaPlayer` error. Detect `not isVideoAvailable()` once loaded and `EndOfMedia` with zero frames received, stopping playback and showing an inline message.
     - Probed in this environment: `win32com.propsys.pscon` has `PKEY_Video_FrameRate` but **not** `PKEY_Video_Orientation`; use `propsys.PSGetPropertyKeyFromName('System.Video.Orientation')` (returns `({64440491-4C8B-11D1-8B70-080036B11A03}, 99)`). Because `ImageLoader` creates and exits threads dynamically, pair `CoInitializeEx` with `CoUninitialize` in `try...finally`, explicitly release the `IPropertyStore` (`store = None`) before returning so its file handle closes immediately and check `canceled()` before and after.
  5. **Playback state, focus/keys and overlay integration details (Low–Medium)**.
     - Set `setMuted(True)` **before** `play()` on the initial first-frame probe so no audio blip plays before the queued pause.
     - Ensure Play after `EndOfMedia` and reopen-after-folder-release do not re-trigger the "pause on first frame" logic and preserve the user's current Mute toggle (and re-register the release hook on reopen).
     - On hide/minimize (`visibility_changed(False)`), pause and stay paused when shown again rather than auto-resuming video/audio.
     - Specify `overlay.focus_canvas()` support, `Qt.NoFocus` on Play/Pause, Mute and the seek slider (with `VideoCanvas` holding `Qt.StrongFocus`, overriding `focusNextPrevChild`/`event()` for `Tab`/`Backtab`/`Esc` and forwarding unhandled shortcuts to `self.source._controller.handle_shortcut`), direct track click on the slider and whether `setPosition()` while paused updates the shown frame in `wmfengine`.
  6. **Missing PyInstaller hidden imports (Medium)**.
     - Because `fman.impl.quick_view_video`, `PyQt5.QtMultimedia` and `win32com.propsys.propsys` are imported lazily, all three must be added to `hidden_imports` in [application.spec](../application.spec) (and verify PyInstaller collects `mediaservice/wmfengine.dll` and `audio/qtaudio_wasapi.dll` / `qtaudio_windows.dll`).
- **Recommendations**:
  - **Open Question 1 (Release hook boundary)**: Keep `MotherFileSystem` as the host layer (it already owns `Journal`), but expose a generic `register_path_releaser(callback)` hook rather than coupling it to QuickView. Invoke it only on destructive/source paths (`move` src, `prepare_move` src, `rename_no_replace` src, `delete`, `prepare_delete`, `move_to_trash`, `prepare_trash`), with no lock held. Register both the unresolved `file://` URL and the resolved URL (normalized, case-folded, segment-boundary matched) and release when the mutated URL equals or is an ancestor of the open file; keep `FILE_SHARE_DELETE` as defense-in-depth.
  - **Open Question 2 (Paused frame after release)**: Copy once to a plain `QImage` on release, and drop the retained `QVideoFrame` **before** deleting the player on every teardown/switch/release path.
  - **Open Question 3 (Property read on a slow share)**: Let `ImageLoader`'s existing cancellation discard stale reads (consistent with `load_image` and `load_text`) rather than adding a timer that leaves orphaned COM threads; release `IPropertyStore` explicitly and uninitialize COM per call.
  - **Open Question 4 (Stream adapter thread)**: Verified by probe above (`readData` runs on the reader `QThread`; `size`/`seek` also run on main and MF threads). Enforce the ordering invariant (delete old player before queuing new open), bound waits in `dispose()`/release (retiring a stalled reader `QThread` to an app-level `finished -> deleteLater` list and using `CancelSynchronousIo` on app quit) and include seek-while-playing in the soak test to verify `QFile` safety under cross-thread `size()`/`seek()`.
  - **Open Question 5 (`package` presence check)**: Keep the offline file-presence check in `build.py package` (including `propsys.pyd` alongside `QtMultimedia.pyd`, `wmfengine.dll` and the audio plug-ins); it downloads nothing, runs no video code and guards the frozen build.

### Final Design - Claude Opus 5.5

- Date: 2026_12_11
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: Extra High
- Context Window: 1M

- **Consolidated Design**: the Initial Design, changed as below. Its routing,
  backend selection, surface, lazy view, start, inline errors and download
  recipe stand unless a bullet here replaces them.
  - **New evidence** (2026-12-11, after the review; same machine, players
    opened by URL):
    - Qt 5.15's `MFPlayerSession::close()` waits at most 100 ms for Media
      Foundation's session to close, then goes on
      ([mfplayersession.cpp](https://github.com/qt/qtmultimedia/blob/5.15/src/plugins/wmf/player/mfplayersession.cpp));
      its timeout message is in the bundled `wmfengine.dll`. Deleting a player
      took 2–22 ms (22 ms at 1080p).
    - Qt's stream adapter
      ([mfstream.cpp](https://github.com/qt/qtmultimedia/blob/5.15/src/plugins/wmf/mfstream.cpp))
      serves synchronous reads, the length and seeks on the caller's thread,
      Media Foundation's or the Qt thread, under one mutex. Only asynchronous
      reads move to the stream's thread. This confirms the review: a stream on a
      stalled share can stall the Qt thread.
    - Frames of 10 playable files in 6 video codecs (H.264, HEVC, VP9, AV1,
      MJPEG and WMV2) arrive as RGB32, `TopToBottom`.
    - For every playable file, `videoAvailableChanged(True)` comes before
      `LoadedMedia`, and the first frame after it. FFV1 in MKV and audio-only
      MP4 and WebM files reach `LoadedMedia` with `isVideoAvailable()` False and
      no error, present no frame and play silently (muted) to the end.
    - ProRes in MOV, the AVI's MPEG-4 part 2 and an H.264 MP4 with AC-3 audio
      fail as a whole: "Unsupported media, a codec is missing." A missing audio
      decoder hides a playable picture too.
    - `setPosition()` while paused presents the frame at the new position.
  - **File access**: the player opens the file by URL, through Media
    Foundation's own file source, asynchronously on its threads (operator
    decision). The reader thread, the `CreateFileW` handle and the `QFile`
    stream are not built. While shown, the file is open for shared reading:
    other programs can read and copy it, not rename, move, overwrite or delete
    it, nor rename or move its folders.
  - **Release before the application's changes**:
    - `MotherFileSystem`
      ([mother_fs.py](../src/main/python/fman/impl/plugins/mother_fs.py)) gains
      one host-internal slot, `set_open_file(url, release)`, cleared by
      `set_open_file(None, None)`. QuickView sets it when a player opens and
      clears it when the player is deleted. It is not a plug-in API.
    - `_writable(url, removes=False)` checks the slot before any provider runs.
      It calls `release` when `url` is the open file, for any change (rename,
      move, delete, Recycle Bin, `touch` and a copy or move onto it), or when
      `removes` is set and `url` is a folder above it. `removes` is set for the
      sources of `move`, `prepare_move` and `rename_no_replace` and for
      `move_to_trash`, `prepare_trash`, `delete` and `prepare_delete`. Additive
      calls on its folder, such as the `makedirs` that starts every Copy and
      Move or a copy into it, do not release.
    - URLs compare case-insensitively, at path-segment boundaries and without a
      trailing slash: `C:/Vid` is not above `C:/Videos/a.mp4`. The slot holds
      the pane URL QuickView was given, as file operations use it. With no
      video open the check is one `None` test; with one, one comparison.
    - `release` runs on the Qt thread through the existing `run_in_main_thread`:
      directly on it, or while the operation's worker waits. `MotherFileSystem`
      holds no lock there.
    - The release copies the shown frame once into a `QImage`, drops the
      retained `QVideoFrame`, clears the slot and deletes the player: 2–22 ms
      measured, at most about 120 ms with Qt's close wait. The view keeps the
      image, paused. Play loads the file again, seeks to the saved position and
      plays with the current Mute and rotation; a missing file shows the inline
      message.
    - Not covered: Windows refuses the change and the operation reports the
      file in use, as for any file a program holds:
      - Another path to the same file, such as a junction or a mapped drive
        standing for a UNC path.
      - Robocopy, which runs `robocopy.exe` outside `MotherFileSystem`: a move
        copies the video, leaves it at the source and names it in its report.
      - A video shown again during a long operation, after its release.
  - **Frames**: the surface drops its retained `QVideoFrame` before every
    player deletion: a switch, a release, closing and teardown. `paintEvent`
    skips a frame whose `map()` fails, wraps its bits with `bytesPerLine()`,
    unmaps in `finally` and keeps the wrapping `QImage` inside the paint.
  - **Rotation**:
    - The angle shown is the file's `System.Video.Orientation` (0, 90, 180 or
      270, clockwise; other values count as 0) plus the user's turns, modulo
      360.
    - Rotate Right (`⟳`) and `R` add 90°; Rotate Left (`⟲`) and `L` subtract
      90°. Each newly shown file starts at its own orientation; the angle
      survives Pause, seeking, the end and a release. Nothing is written.
    - The paint turns the frame about its center; at 90° and 270° the fit swaps
      the frame's width and height.
    - The information line keeps the coded frame size and appends the angle
      shown, when not zero: `MP4  1280 x 720  |  30 fps  |  rotated 90°`.
    - The buttons follow the overlay's: text, a theme icon when one exists
      (`object-rotate-right`, `object-rotate-left`), a tooltip naming the key
      and `Qt.NoFocus`.
  - **No decodable video**: at `LoadedMedia`, a player whose
    `isVideoAvailable()` is False stops, and the view shows "No video stream
    Windows can decode". The codec error reads "Windows lacks a decoder for this
    video or its audio" and names the Store extensions.
  - **Routing and properties**:
    - Video suffixes go to a `load_video` that checks as `load_image` does: the
      resolved local path is `stat`ed; folders, non-regular files and empty
      files are refused inline.
    - Both properties are read by name with `PSGetPropertyKeyFromName`
      (`pscon` lacks the orientation key), between `CoInitializeEx` and a
      `CoUninitialize` in `finally`. The property store is released before
      returning; `canceled()` is checked before and after. A stale result is
      discarded by the loader, as for images; there is no time bound.
  - **Playback state**:
    - The first-frame start calls `setMuted(True)` before `play()`. Only a newly
      loaded file pauses on its first frame; Play after the end (from zero) and
      after a release (from the saved position) do not.
    - Mute starts on for each new file and is kept through a release.
    - Hiding QuickView or minimizing the window pauses; showing it again stays
      paused.
    - A click on the slider's track jumps there; the slider seeks once on
      release, and while paused the new frame shows.
  - **Focus and keys**: as for images. The controls take no focus; the video
    canvas takes it through the overlay's `focus_canvas()`. `Space`, `M`, `R`
    and `L` act on the video; `Tab`, `Shift+Tab`, `Escape` and other keys
    follow QuickView's existing dispatch
    ([Core README](../src/main/resources/base/Plugins/Core/README.md#quickview)).
  - **Runtime**: as in the Initial Design, without the reader thread: the first
    video imports `QtMultimedia` and creates one player, and the application
    starts no thread for it. A file operation matching the open video waits for
    the release; any other costs one comparison.
  - **Packaging**: `application.spec` lists `fman.impl.quick_view_video`,
    `PyQt5.QtMultimedia` and `win32com.propsys.propsys` in `hidden_imports`, as
    it lists the other lazily imported QuickView modules, `PyQt5.QtSvg` and
    `win32com.shell.shell`. `build.py package` checks that `QtMultimedia.pyd`,
    `wmfengine.dll`, the two audio plug-ins and `propsys.pyd` are bundled; it
    plays and downloads nothing.
  - **Recipe**: a tenth clip, `bear-opus.mp4` from the same Chromium commit
    (Opus audio only; 26,200 bytes; SHA-256
    `0785dee6629c9db681867f172f6ab46bd4156d070b4f71b5b52a0969997fa55a`), for
    the no-video message. It skips when Windows lacks an Opus decoder.
  - **Removed from the Initial Design**: the reader `QThread`, the shared
    `CreateFileW` handle and `QFile` stream, ending the thread in `dispose()`
    and the reading-thread test. The Evidence's shared-handle column stays as
    the record of the alternative.
- **Review Decisions**:
  - **Finding 1** (release hook): accepted the source-only rule for folders,
    case-insensitive segment matching, a host-internal slot without QuickView
    in its name, the folder's Recycle Bin case in the tests and Robocopy among
    the limits. Extended to the video itself, since Media Foundation's open
    refuses changes to it. Rejected registering resolved URLs for junctions and
    mapped drives: Windows refuses such a change and nothing is lost. The
    merge-move and delete-pending gaps close with the handle: the merge's move
    of the video releases it first.
  - **Finding 2** (reader thread): confirmed by Qt's source; resolved by the
    operator's decision to open by URL, which removes the thread.
  - **Finding 3** (frames): accepted dropping the frame before every deletion,
    the map check with `finally`, the four orientations, the swapped fit and
    the information line's text. Rejected handling bottom-up frames: every
    frame measured is top-down, and the rotated clip's upright test would catch
    an upturned one. Not added: a `mappedBytes()` check, since a successful map
    covers the frame.
  - **Finding 4**: accepted in full; the no-video case was reproduced with FFV1
    and audio-only files.
  - **Finding 5**: accepted in full; seeking while paused is confirmed by probe.
  - **Finding 6**: accepted, following the spec's listing of lazily imported
    modules.
  - **Open questions**: (1) as Finding 1; (2) copy once and drop the frame
    before deleting; (3) the loader's cancellation; (4) moot; (5) the package
    check stays.
- **Implementation Steps**:
  1. `MotherFileSystem`: `set_open_file`, `_writable(url, removes=False)` and
     `removes=True` at the seven source calls. Verified by the release tests
     and the existing `test_mother_fs`.
  2. [quick_view_images.py](../src/main/python/fman/impl/quick_view_images.py):
     video suffixes to `load_video`, with the file checks and the property
     read. Verified by tests with a fake property reader and the existing
     `test_quick_view_images`.
  3. `fman.impl.quick_view_video` (new): backend selection, the surface,
     `VideoPreview` (canvas, control row, rotation and information line), the
     start, playback state, lifetime and the release. Verified by tests with a
     fake player.
  4. [quick_view.py](../src/main/python/fman/impl/quick_view.py): the lazy
     video view for `kind='video'`, hidden image controls, keys and focus,
     pause when hidden, the slot set and cleared and `dispose()`. Verified by
     the video suite's Qt tests and the existing `QuickView*IT`.
  5. Packaging: `application.spec` and the `build.py package` check.
  6. The video suite: `src/videotest/python` and `build.py test-video`, with
     the recipe fetched through `build.py`'s `_download`, and the file
     operation, responsiveness and soak tests.
  7. Documentation: `docs/tools.md` (QuickView for Videos: formats, codecs and
     Store extensions, controls, the file in use and Robocopy),
     `docs/shortcuts.md`, the Core README's QuickView section, `DEVELOPMENT.md`
     (`build.py test-video` and its recipe) and `CHANGELOG.md`.
- **Validation Plan**:
  - `python build.py test-video`: the Initial Design's Planned Tests, less the
    reading-thread test, plus:
    - The release rule: each source call releases for the file and its
      folders; destinations only for the file; `makedirs`, `mkdir` and a copy
      into the folder never; `C:/Vid` against `C:/Videos`; case.
    - Rotation by buttons and keys, with the file's bytes and modification time
      unchanged.
    - The no-video message for `bear-opus.mp4`; Play after a release resuming
      at the saved position.
  - Existing tests of the changed files:
    `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.impl.plugins.test_mother_fs', 'fman_unittest.test_quick_view', 'fman_unittest.test_quick_view_images'], env=build._test_environment()).returncode)"`
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt.QuickViewIT', 'fman_integrationtest.test_qt.QuickViewImagesIT', 'fman_integrationtest.test_qt.QuickViewPdfIT'], env=build._test_environment()).returncode)"`
  - `python build.py doc`.
  - With the operator's approval: `python build.py freeze`, `python build.py
    package` and a portable smoke playing `bear-1280x720.mp4`.

## Implementation

### Implementer - Claude Opus 5.5

- Date: 2026_12_11
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: Extra High
- Context Window: 1M

- **Changes**:
  - [mother_fs.py](../src/main/python/fman/impl/plugins/mother_fs.py):
    `set_open_file(url, release)` holds one `(lower-cased URL, release)` pair.
    `_writable(url, removes=False)` calls `release()` after the read-only check
    when `url` is the file, or, with `removes`, a folder above it at a `/`
    boundary. `removes=True` is passed at the seven source calls. The module
    stays free of Qt.
  - [quick_view_images.py](../src/main/python/fman/impl/quick_view_images.py):
    `VIDEO_SUFFIXES` route to `load_video`, which resolves the URL, refuses
    folders, non-regular and empty files and reads the two properties.
    `video_properties` pairs `CoInitialize` with `CoUninitialize`, frees the
    property store first and returns `(0, 0.0)` on a COM error. `ImageResult`
    gains `rotation` and `frame_rate`.
  - [quick_view_video.py](../src/main/python/fman/impl/quick_view_video.py)
    (new):
    - `create_player` selects the Media Foundation backend and refuses any
      other.
    - `VideoSurface` hands frames to `VideoCanvas`, which paints letterboxed and
      rotated and handles the keys.
    - `SeekSlider` jumps to a click on its track.
    - `VideoPreview` owns the player: the muted first-frame start, Play after
      the end, Mute, rotation, the information line, the inline messages,
      `close_player` and `release`, which runs on the Qt thread through
      `run_in_main_thread`.
  - [quick_view.py](../src/main/python/fman/impl/quick_view.py):
    - The overlay gains `show_video`, `clear_video`, the video branch of
      `focus_canvas` and the player's close in `dispose`.
    - The session closes the player in `_clear`, so a cursor move releases the
      file before the debounce, and in `show_result` for any other kind.
    - It shows `kind='video'` with the window's `MotherFileSystem` and pauses
      a playing video when QuickView hides.
  - [application.spec](../application.spec): the three hidden imports.
    [build.py](../build.py): `test-video`, `_ensure_video_fixtures` (through
    `_download`) and `_verify_video_packaged` in `package`.
  - Tests:
    [video_fixtures.py](../src/videotest/python/video_fixtures.py) holds the
    recipe. [test_video.py](../src/videotest/python/test_video.py) covers the
    release rule, routing, the view against real clips, file operations through
    `MotherFileSystem` and Core's `LocalFileSystem` from a worker thread, the
    session, responsiveness and the soak.
  - Documentation:
    - [tools.md](../docs/tools.md): the formats table and QuickView for Videos.
    - [shortcuts.md](../docs/shortcuts.md),
      [features.md](../docs/features.md), [README.md](../README.md) and the
      [Core README](../src/main/resources/base/Plugins/Core/README.md).
    - [DEVELOPMENT.md](../DEVELOPMENT.md): `test-video` and its recipe.
    - [CHANGELOG.md](../CHANGELOG.md): Unreleased, Added.
- **Deviations**:
  - **Player deletion**: `deleteLater()`, then `sendPostedEvents(player,
    DeferredDelete)`, not `sip.delete`. Media Foundation's threads call the
    surface's Python `supportedPixelFormats` (6 of 12 calls in a probe), and
    `sip.delete` runs the destructor holding the GIL. The suite hung there
    until the change. A Qt call releases the GIL; the player is still gone
    when the call returns, so the release stays synchronous.
  - **Resume seek**: queued at `BufferedMedia`. Media Foundation ignores a seek
    at `LoadedMedia` and even at the first frame (probed: position 1,261 ms of
    an expected 5,000 after 1.5 s; 4,996 at `BufferedMedia`).
  - **Codec message**: chosen by Qt's own text "Unsupported media, a codec is
    missing." (`QT_CODEC_ERROR`), since `FormatError` also reports a damaged
    MP4. The application installs no Qt translations.
  - **`.ts` and `.mts`**: TypeScript shares them. `is_transport_stream` reads
    389 bytes and finds the 0x47 sync byte in three packets of 188 bytes (or 192
    for M2TS). A file without it goes to `load_text`, unchanged.
  - **Loading stall**: opening a video blocks the Qt thread for 70–170 ms inside
    Qt's backend, on the `windows` platform too. Reusing one player does not
    help; a player thread would (probed). Kept on the Qt thread by the
    operator's decision; acceptance revised, and the test guards switching at
    250 ms.
  - **Responsiveness measure**: the longest wait for a no-op posted to the Qt
    thread every 4 ms, plus the switch call itself. A 4 ms `QTimer` here often
    ticked at Windows' 15.6 ms and reported false pauses.
  - **Rotation glyphs**: ↺ and ↻ (U+21BA, U+21BB) at 1.3 times the font size.
    ⟲ and ⟳ rendered as small circles.
  - **Control row**: slider and information line stretch 2 and 3, so the line
    fits a half-width pane.
  - **Tests**: all new tests, the release rule included, are in the video
    suite, per the operator's decision; the regular suites run unchanged.
- **Validation Results**:
  - `python build.py test-video`: 16 tests passed in 57 s, none skipped (the
    Store extensions are installed). Recorded over three runs:
    - First 1080p60 frame 136–246 ms.
    - Longest Qt pause 3.6–4.3 ms while playing and 129–140 ms while switching
      every 150 ms.
    - After 200 open-and-switch cycles: handles −101 to −259, private memory
      −21 to −75 MB.
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.impl.plugins.test_mother_fs', 'fman_unittest.test_quick_view', 'fman_unittest.test_quick_view_images', 'fman_unittest.test_quick_view_text', 'fman_unittest.test_quick_view_pdf', 'fman_unittest.test_quick_view_animation', 'fman_unittest.impl.test_quick_view_csv'], env=build._test_environment()).returncode)"`:
    103 tests passed.
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt.QuickViewIT', 'fman_integrationtest.test_qt.QuickViewImagesIT', 'fman_integrationtest.test_qt.QuickViewPdfIT', 'fman_integrationtest.test_qt.QuickViewCsvIT', 'fman_integrationtest.test_qt.QuickViewTextIT'], env=build._test_environment()).returncode)"`:
    34 tests passed.
  - `python build.py doc`: built in strict mode.
  - The application itself, driven by a script on the `windows` platform:
    captures of the codec message and of a paused, a played, a rotated and a
    turned video (session files, not committed).
  - Not run: the two Recycle Bin cases (`VIDEO_TEST_RECYCLE_BIN=1`), `python
    build.py freeze` and `package` (not requested) and the full `python
    build.py test`.

### Implementation Review - Gemini 4 Neon

- Date: 2026_12_11
- Agent: GitHub Copilot
- Model: Gemini 4 Neon
- Effort: High
- Context Window: 1M

- **Verdict**: Approved with changes
- **Findings**:
  1. **Synchronous `QMediaPlayer` destruction inside its own signal handlers (`_status` and `_error`) (High)**.
     - In [quick_view_video.py](../src/main/python/fman/impl/quick_view_video.py), both `_status()` (`mediaStatusChanged`) and `_error()` (`error`) call `self.show_message()`, which calls `self.close_player()` and synchronously destroys the emitting `QMediaPlayer` via `player.deleteLater()` followed immediately by `QCoreApplication.sendPostedEvents(player, QEvent.DeferredDelete)`.
     - Running `~QMediaPlayer()` on the C++ call stack while `QMediaPlayer`'s own signal emission has not yet returned is a use-after-free hazard.
  2. **`VideoSurface.present()` can write a dying player's `QVideoFrame` back after `close_player()` (High)**.
     - `close_player()` sets `self.player = None` and `self.canvas.frame = None` before deleting `player`. `player.blockSignals(True)` does not block `VideoSurface.present()` if a frame delivery arrives during `~QMediaPlayer()` or was already queued. Because `present()` unconditionally assigns `self._canvas.set_frame(QVideoFrame(frame))`, a frame backed by the deleted player's session can be stored on `canvas.frame` and mapped by `paintEvent()`.
  3. **Reproduced playback-state bugs in `VideoPreview` (Medium)**.
     - *Play after `release()` at `EndOfMedia` never restarts*: reproduced on `bear_silent.mp4` (`status=EndOfMedia`, `pos=1000`, `dur=1000`). `release()` saves `resume = 1000`; pressing Play reopens and seeks to `1000`, immediately stopping at `EndOfMedia` again instead of restarting from `0`.
     - *First-frame probe misreports state and blanks the canvas on early `Space`*: reproduced on `Big_Buck_Bunny_1080_10s_1MB.mp4`. While `_pause_on_frame` is `True`, `update_controls()` shows `Pause (Space)`, and pressing `Space` calls `player.pause()` before any frame arrives, leaving a blank black canvas (`frame=False, state=PausedState, pos=0`).
     - *Unmuted audio blip on resume after `release()`*: when `self.muted` is `False` and `resume > 0`, `_start()` unmutes the player before `play()`, playing audio from `0:00` until `BufferedMedia` queues the seek to `_pending_position`.
  4. **Stale slider/clock across switches and retained still `QImage` after leaving video preview (Low–Medium)**.
     - Reproduced: `close_player()` does not reset `self.slider` or `self.time` (`max=10000, val=1489, time='0:01 / 0:10'` remained after `close_player()`). Switching directly between videos leaves the previous clip's duration and clock on screen while the new clip loads because `_start()` reassigns `self.player` before `update_controls()`.
     - [QuickViewOverlay.clear_video](../src/main/python/fman/impl/quick_view.py) calls only `close_player()`, leaving `canvas.still` (an 8–33 MB `QImage` after a release), `resume` and `canvas.message` populated while QuickView previews non-video files.
  5. **Minor edge cases and doc/test gaps (Low)**.
     - `create_player()` mutates and deletes `os.environ['QT_MULTIMEDIA_PREFERRED_PLUGINS']` on every video open even though Qt caches the plugin on the first player (verified by probe: a second `QMediaPlayer()` without the variable still uses `MFPlayerService`), and `del os.environ[...]` discards any pre-existing value rather than restoring it.
     - `load_video()` in [quick_view_images.py](../src/main/python/fman/impl/quick_view_images.py) takes `suffix` only from the resolved target path: a symlink `link.mp4 -> blob` (no extension) produces `format=''` (reproduced) and leading spaces in the info line, and `link.ts -> target` bypasses `TRANSPORT_STREAM_SUFFIXES`.
     - `SeekSlider` does not override `wheelEvent`, so scrolling over the slider moves the handle without emitting `seek`.
     - In this document's **Acceptance Criteria**, the switching-pause line still reads "at most 17 ms ... while the cursor moves through the recipe's clips" instead of the revised `< 250 ms` budget noted under **Deviations**.
     - `test_video.py` does not yet cover `release()` at `EndOfMedia`, early `Space` during first-frame loading, slider/clock reset on switch or the lazy-import guarantee (`PyQt5.QtMultimedia` absent before the first video).
- **Required Changes**:
  1. In `VideoPreview._status()` and `_error()`, call `player.blockSignals(True)` and defer `self.show_message(...)` via `QTimer.singleShot(0, lambda: player is self.player and self.show_message(...))` so `QMediaPlayer` is never synchronously deleted inside its own signal emission (leaving `self.player` and the open-file slot active until that callback so a concurrent `release()` still closes it synchronously).
  2. Guard `VideoSurface.present()` with `if frame.isValid() and self._canvas.view.player is not None:` so a frame cannot land on `canvas.frame` after `close_player()`.
  3. Fix the three playback-state issues in `VideoPreview`:
     - In `release()`, save `0` instead of `player.position()` when `player.mediaStatus() == QMediaPlayer.EndOfMedia`.
     - Exclude `_pause_on_frame` from `playing` in `update_controls()`, and in `_toggle_play()` handle `_pause_on_frame` by clearing it, applying `player.setMuted(self.muted)` and updating controls instead of pausing before the first frame.
     - Keep `player.setMuted(True)` in `_start()` while `_pending_position > 0`, and apply `player.setMuted(self.muted)` when the resume seek runs (or if `LoadedMedia` reports not seekable).
  4. Add `VideoPreview.clear()` (calling `close_player()` and clearing `canvas.still`, `resume`, `canvas.message`, `slider` range/value and `time`), call it from `QuickViewOverlay.clear_video()` and `dispose()` and reset `slider` and `time` in `_start()` when `position == 0`.
  5. Set and restore `QT_MULTIMEDIA_PREFERRED_PLUGINS` only on the first `create_player()` call, fall back to `PureWindowsPath(request.url).suffix.lower()` in `load_video()`, ignore `wheelEvent` in `SeekSlider` and add focused tests in `test_video.py` for `release()` at `EndOfMedia`, early `Space` and slider/clock reset (reconcile the Acceptance Criteria wording in `Final Implementation`).
- **Validation Run**:
  - `python build.py test-video`: 16 tests passed in 57.67 s (1080p60 first frame 173 ms; playing pause 3.7 ms; switching 129.6 ms; soak handles −99, private memory −61.0 MB).
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'unittest', 'fman_unittest.impl.plugins.test_mother_fs', 'fman_unittest.test_quick_view', 'fman_unittest.test_quick_view_images'], env=build._test_environment()).returncode)"`: 34 tests passed.
  - `python -c "import build, subprocess, sys; sys.exit(subprocess.run([sys.executable, '-m', 'fman_integrationtest.qt_runner', 'fman_integrationtest.test_qt.QuickViewIT', 'fman_integrationtest.test_qt.QuickViewImagesIT', 'fman_integrationtest.test_qt.QuickViewPdfIT'], env=build._test_environment()).returncode)"`: 18 tests passed.
  - `python build.py doc`: passed in strict mode.
  - Read-only environment probes verifying PyInstaller's `hook-PyQt5.QtMultimedia` and `pre_safe_import_module/hook-win32com` layout (`_verify_video_packaged` matches `_internal/win32com/propsys/propsys.pyd` and `PyQt5/Qt5/plugins/...`), `QT_MULTIMEDIA_PREFERRED_PLUGINS` caching on the second `QMediaPlayer`, and reproducing Findings 3, 4 and 5 (`load_video` symlink suffix).

## Final Implementation

- Date: 2026_12_11
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: Extra High
- Context Window: 1M

- **Final Summary**: the review's required changes are applied, in
  [quick_view_video.py](../src/main/python/fman/impl/quick_view_video.py)
  unless named otherwise.
  - **Finding 1** (confirmed in Qt 5.15's source: `handleStatusChanged` calls
    `refreshState()` after emitting): `_status` and `_error` call `_fail`. It
    blocks the player's signals and shows the message from a zero-delay timer,
    so the player is never deleted inside its own signal. The player stays
    registered until then, so a release in between still closes the file.
  - **Finding 2**: `VideoSurface.present` drops a frame when the view has no
    player.
  - **Finding 3**:
    - A release at the end saves position 0.
    - Play during the muted start to the first frame keeps playing and applies
      Mute; the controls show that start as paused.
    - A reopened player stays muted until `_resume` seeks, then applies Mute.
    - Added: hiding QuickView during that start no longer pauses before a frame
      exists, the same black canvas through `pause()`.
  - **Finding 4**:
    - `VideoPreview.clear()` closes the player and drops the kept frame, the
      position, the message, the slider range and the clock.
    - [quick_view.py](../src/main/python/fman/impl/quick_view.py) calls it from
      `clear_video` and `dispose`.
    - `open` resets the slider and clock, and the clock stays empty until the
      duration is known.
  - **Finding 5**:
    - `create_player` restores the variable's previous value. Setting it for
      every player is kept: it is harmless and needs no module state.
    - [quick_view_images.py](../src/main/python/fman/impl/quick_view_images.py)
      takes the suffix from the pane's URL, as the routing does.
    - `SeekSlider` ignores the wheel.
    - The Acceptance Criteria were already revised during implementation (the
      operator's decision on the loading stall).
  - **Tests**, in [test_video.py](../src/videotest/python/test_video.py):
    - Play after a release at the end starts over.
    - Play before the first frame keeps playing.
    - A new video resets the slider and clock.
    - Routing a video does not import `QtMultimedia`, in a fresh process.
    - The release test also checks that the reopened player is muted until
      its seek and that `clear()` drops the kept frame.
  - The symlink suffix is not tested: creating links needs a privilege.
- **Validation Results**:
  - `python build.py test-video`: 20 tests passed in 64 s, none skipped. First
    1080p60 frame 137 ms; longest Qt pause 3.8 ms while playing and 126.9 ms
    while switching; after 200 cycles handles −101 and private memory −56.5 MB.
  - The Implementer's unit command (seven modules) and Qt command (five
    classes): all passed.
  - `python build.py freeze`, then `python build.py package`: passed,
    including `_verify_video_packaged`. `QtMultimedia.pyd`,
    `Qt5Multimedia_conda.dll`, `wmfengine.dll`, both audio plug-ins and
    `propsys.pyd` are bundled.
  - Portable smoke, operator-approved: `RoyiFileManager.exe` from
    `target\RoyiFileManager`, with `PATH` reduced to Windows' folders and a
    temporary settings folder. A throwaway user plug-in there drove QuickView
    inside the frozen application:
    - `bear-1280x720.mp4` showed paused, with `MP4  1280 x 720  |  29.97 fps`,
      on `MFPlayerService`.
    - The Play button played it: 1,570 ms after 1.5 s, the frame changed.
    - `Tab` from the file list moved the focus to the video canvas (after
      104 ms, as commands run off the Qt thread). `Space` then played it:
      1,499 ms after 1.5 s.
    - Keys and clicks injected through Windows from another process did not
      reach the application; the in-application checks replace them.
  - Not run: the two Recycle Bin cases and the full `python build.py test`.
