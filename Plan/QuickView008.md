# QuickView 008: Videos and Audio on Qt 6 (FFmpeg)

After the [PyQt6 Migration](PyQt6Migration.md), QuickView's video and audio
previews move from Qt 5 and Windows Media Foundation
([QuickView 006](../Done/QuickView006.md), [QuickView 007](QuickView007.md)) to
Qt 6 Multimedia, whose FFmpeg backend brings its own decoders: what plays no
longer depends on the codecs installed on the machine. The user keeps the same
previews, controls and behavior with files; more audio formats play.

Status: Waiting for the [PyQt6 Migration](PyQt6Migration.md) and
[QuickView 007](QuickView007.md); [QuickView 006](../Done/QuickView006.md) is
completed. Not started. Until 2026-12-11 the Qt 6 design
below, under [Earlier Design](#earlier-design-superseded), was QuickView006; it
moved here with its reviewer record when QuickView006 became the Windows-based
interim (operator, 2026-12-11). Created as QuickView 007; renumbered 008 the
same day, when [QuickView 007](QuickView007.md) became audio files (operator).
The quotes below keep the original name.

## Task & Guidelines

- **Goal**: operator, 2026-12-11: "Can we create `Plan\QuickView007.md` focused
  for the `PyQT 6` case and use `Plan\QuickView006.md` for a plan based on
  Windows?" The migration removes the Qt 5 multimedia API QuickView006 uses;
  this task replaces it, and FFmpeg's decoders make the formats that play
  independent of Microsoft Store codec extensions.
- **Operator Decision** (2026-12-11, on audio): "Add to 008 that it should also
  extend the audio files supported. As I guess FFMPEG bakend will allow."
  FFmpeg has native decoders for the audio formats Media Foundation does not
  play here; which ones the bundled build enables is to verify.
- **Scope**:
  - **Included**:
    - QuickView006's preview on Qt 6: the same files, suffixes, controls, keys,
      start state, lifetime and errors.
    - QuickView007's audio preview on Qt 6, the same way: suffixes, controls,
      cover, tags, information line and the audio-only video case.
    - More audio formats, through FFmpeg:
      - Those QuickView007 routes but Media Foundation does not play here: Ogg
        Vorbis and Opus (`.ogg`, `.oga`, `.opus`), AIFF (`.aif`, `.aiff`), ALAC
        (`.m4a`) and AC-3 (`.ac3`).
      - New suffixes FFmpeg decodes, each kept if the bundled build plays it:
        Monkey's Audio (`.ape`), WavPack (`.wv`), Musepack (`.mpc`), DSD
        (`.dsf`, `.dff`), Core Audio (`.caf`), AMR (`.amr`) and Sun Audio
        (`.au`).
    - The guarantee that previewing never blocks Rename, Move or Delete of the
      shown file.
    - FFmpeg's decoders, with hardware decoding where Qt uses it.
    - The packaging of Qt's FFmpeg plug-in and libraries, with their license
      notices.
    - If QuickView006 or QuickView007 has not shipped when the migration lands,
      this task delivers its whole Task & Guidelines on Qt 6.
  - **Excluded**: QuickView006's and QuickView007's exclusions; no new
    controls, and no new video formats beyond what FFmpeg plays under the same
    suffixes.
  - **Compatibility**: the result kind, the view and the user documentation
    stay. The Qt 5 code is deleted, not kept beside the Qt 6 code: one backend.
- **Acceptance Criteria**:
  - Every acceptance criterion of QuickView006 and QuickView007 holds on Qt 6,
    including Rename, Move, Recycle Bin and permanent Delete of the playing
    file.
  - HEVC, VP9 and AV1 files play on a machine without the Store's video
    extensions.
  - Ogg Vorbis, Opus, AIFF, ALAC and AC-3 files play, with their tags and
    information line; each new suffix kept in the routing plays.
  - The portable build bundles the FFmpeg plug-in and libraries with their
    notices; nothing else needs installing.
  - No Qt 5 multimedia code, backend variable or Media Foundation message
    remains.

## Design Review

### Initial Design - Claude Opus 5.5

- Date: 2026_12_11
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: Extra High
- Context Window: 1M

- **Revision**: 2026-12-11, before any review: follows QuickView006's Final
  Design, which opens the file by URL with a release before the application's
  changes, drops the reader thread and adds rotation buttons and keys. Revised
  again the same day for QuickView007's audio and the operator's decision to
  extend the audio formats.
- **Architecture & Data Flow** (QuickView006's design, ported):
  - **Player**: Qt 6's `QMediaPlayer` with a `QAudioOutput`, muted at start,
    and a `QVideoSink` in place of QuickView006's `QAbstractVideoSurface`. The
    sink's `videoFrameChanged` keeps the latest frame; the view paints it as
    before. FFmpeg's frames may be YUV, so the paint maps RGB frames directly and
    converts others with `QVideoFrame.toImage()`; its cost on the Qt thread is
    measured before choosing.
  - **Reading**: by URL, as QuickView006, with `QMediaPlayer.setSource`. To
    verify: FFmpeg's share mode on Windows. The release before the
    application's changes stays either way; if FFmpeg shares delete, other
    programs can then rename and delete the shown video.
  - **Backend**: FFmpeg is Qt 6's default backend on Windows; `QT_MEDIA_BACKEND`
    stays unset. QuickView006's backend variable, service check and Media
    Foundation messages are deleted.
  - **Unchanged**: the `kind='video'` and `kind='audio'` routing, controls and
    keys (rotation included), the starts (a video plays muted to its first
    frame, then a queued pause; audio loads stopped), one player per file, the
    disposal order, stale-signal rejection, inline errors, the no-video message
    and the release before the application changes the file or a folder above
    it.
  - **Audio** (QuickView007's design, ported): the player gets a `QAudioOutput`
    and no `QVideoSink`, as QuickView007 gives no video output. Tags and the
    cover come from Qt 6's `QMediaMetaData` (`Title`, `ContributingArtist`,
    `AlbumTitle`, `CoverArtImage` or `ThumbnailImage`), which FFmpeg fills; to
    verify per format. The audio suffixes gain the new ones above;
    QuickView007's "Windows lacks a decoder" message becomes FFmpeg's error.
  - **Rotation and frame rate**: Windows' properties stay valid; Qt 6's
    `QMediaMetaData.Orientation` and `VideoFrameRate` may replace them, if
    FFmpeg reports them for the recipe's clips.
- **Alternatives Considered**:
  - **Qt 6's Windows backend** (`QT_MEDIA_BACKEND=windows`, Media Foundation):
    keeps QuickView006's codec reach. Rejected as the default, since bundled
    decoders are the reason to move; the fallback if FFmpeg's packaging or
    license fails review.
  - **Keeping Qt 5 multimedia beside PyQt6**: impossible; one Qt per process.
  - **`QVideoWidget`**: Qt 6 renders it with shaders, which would move the YUV
    conversion off the CPU, but it may still be a native child window. To
    evaluate only if `toImage()` misses the 17 ms budget.
  - **libmpv, a helper process or an external player**: rejected, as in
    [QuickView002](../Done/QuickView002.md)'s history.
- **Runtime Effects**:
  - As QuickView006 and QuickView007: nothing until the first video or audio
    file; one player while one is shown; nothing persisted.
  - Decoding runs on FFmpeg's threads, with hardware decoding (D3D11VA) where
    available.
  - **Packaging**: Qt's FFmpeg plug-in and FFmpeg's shared libraries; the size
    is to be measured. The bundled FFmpeg must be an LGPL build, with its
    notices beside those of ripgrep and fd; check the conda-forge variant. Its
    enabled decoders and demuxers decide which of the audio formats above are
    kept: list them from the build (`ffmpeg -decoders`, `-demuxers` or the
    library's configuration) before routing a suffix.
- **Planned Tests**:
  - The media suite (`python build.py test-media`, QuickView007) and its
    download recipe, ported, without the Media Foundation skips; still outside
    `python build.py test` and the GitHub workflows.
  - The recipe's HEVC, VP9 and AV1 clips play on a machine without Store
    extensions, such as a clean virtual machine.
  - The recipe's `bear-opus.ogg` plays instead of showing QuickView007's
    message. Added to the recipe from the same Chromium commit: `bear.aiff`
    (182,582 bytes, SHA-256
    `ba13fda1a284103ef380ed83f4a197e4e28cb43a0aa823adb14b8e90e14b88c5`) and an
    ALAC, an AC-3 and one clip per kept new suffix, with a source and license
    each, pinned by SHA-256.
  - Portable smoke: the MP4, the MP4 without audio and an Ogg file play in a
    frozen build; the FFmpeg libraries and notices are present.
  - Recorded: the cost of `toImage()` per frame at 1080p and 2160p.

## Earlier Design (Superseded)

The sections below are QuickView006 as it stood from 2026-10-27 to 2026-12-11:
the Qt 6 design this task starts from. They are kept as the record the revision
drew on.

### Task

Play local video files in the QuickView viewport, with minimal controls. Split
from [QuickView002](../Done/QuickView002.md) on 2026_10_27, which now covers animated
images only.

Status: Waiting for [PyQt6 Migration](PyQt6Migration.md). Not started.
Qt 5 plays video on Windows through DirectShow or Media Foundation, whose codec
support depends on the machine; Qt 6 Multimedia uses FFmpeg. Video written for
the Qt 5 API would also need a rewrite during the migration. Start this task
only after the migration is delivered, as its first QuickView feature.

### Scope

- Local and UNC regular files under the existing QuickView local-file policy.
- Candidate suffixes: MP4/MOV, MKV/WebM, AVI, MPEG/TS, WMV/ASF. What plays depends
  on the Qt 6 FFmpeg backend, not the suffix.
- Controls: Play/Pause, seek slider with elapsed/total time, Mute. Aspect ratio is
  kept with letterboxing.
- Excluded: autoplay, volume slider, extra seek shortcuts, playlists, streaming
  URLs, subtitles, fullscreen, audio-only files, external players, persistence.
- Public `fman` plug-in APIs and image preferences stay unchanged.

### Design

- Qt 6 `QMediaPlayer` with `QAudioOutput` and `QVideoWidget`, created lazily on
  the Qt thread in a new `fman.impl.quick_view_videos` module and shown in the
  overlay's existing stacked content area. Image controls are hidden for video.
- The existing debounced loader resolves the selection off Qt and returns a plain
  `kind='video'` result (path, fingerprint). Workers never create multimedia objects.
- Each file starts paused at zero and muted; Play is explicit. Space toggles
  Play/Pause, `M` toggles Mute. The slider seeks once on release and is disabled
  when the media is not seekable. End of media stops; Play restarts from zero.
- One player per accepted file. On selection change, close or window teardown:
  stop, disconnect, clear the source and delete the player, so the file is
  released. Signal handlers check the request generation and ignore retired players.
- Errors (missing backend, unsupported codec, read error) show inline; selecting
  another file recovers. Image preview keeps working.
- In-process playback: a backend crash or blocking teardown can affect the
  application. No sandbox or hard cancellation is claimed.

### Alternatives

- **Qt 5 QMediaPlayer now:** rejected; machine-dependent codecs and an API that
  changes in Qt 6.
- **libmpv, helper process or external player:** rejected; extra runtime, IPC and
  native window handling.
- **Full control set (volume, 30 s jumps, timeout state):** deferred; not needed for
  a preview.

### Runtime Effects

- No multimedia import, player or audio device until the first video is selected.
- While a video is shown: one player, Qt-owned decoding/audio threads and buffers.
- Nothing is preloaded or persisted; switching files releases the player and file.

### Tests

- Unit (fake player): lazy creation, no autoplay, muted start, stale-signal
  rejection after replacement, single seek on slider release, disposal order.
- Qt integration with generated MP4 fixtures (moving colors, with and without
  sound): frames change after Play, Pause/seek/EOF, Mute, file unlock after
  switch and close, inline error for a corrupt file, image preview unaffected.
- Portable smoke: MP4 and silent MP4 playback in a frozen build without extra codecs.

### Implementation Steps

1. Wait for the PyQt6 migration; confirm FFmpeg-backed playback of a generated MP4.
2. Add the video result kind and player view with unit tests.
3. Wire the view into the session; add Qt integration tests.
4. Verify PyInstaller collects the multimedia plug-ins; run the portable smoke.
5. Update docs and CHANGELOG.

### Acceptance Criteria

- MP4 plays visibly in source and portable builds; Play is explicit and audio
  starts muted.
- Switching files or closing QuickView releases the player and the file lock.
- Unsupported media fails inline; images, text, PDF and tables are unaffected.

### Reviewers

#### 2026_10_27 - GitHub Copilot

- Role: Reviewer
- Activity: Design
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: High
- Context Window: 872K
- Outcome: Split video from QuickView002 by user request with a reduced control
  set (Play/Pause, seek, Mute). Blocked on the PyQt6 migration because Qt 5
  Windows video depends on machine codecs and a different API. Earlier Qt 5
  and libmpv designs remain in QuickView002's reviewer history.
