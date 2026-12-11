# QuickView 007: Audio Files

QuickView plays local audio files with the controls it has for videos:
Play/Pause, a seek slider and Mute. Windows Media Foundation decodes them through
Qt 5, as for the videos of [QuickView 006](../Done/QuickView006.md), so the
formats are those Windows provides. The view shows the file's cover and tags,
and the application's file operations release the file first, as for videos.

Status: Draft (2026-12-11): Task & Guidelines and Initial Design, from probes,
with the operator's decisions; ready for the design review.

## Task & Guidelines

- **Goal**: operator, 2026-12-11: "By the way, do we also support Audio files in
  QuickView?", then: "Rename `Plan\QuickView007.md` into `Plan\QuickView008.md`
  and create `Plan\QuickView007.md` for Audio support." Preview the audio file
  under the cursor as QuickView previews videos.
- **Operator Decisions** (2026-12-11, chosen from proposals):
  1. Sound: Play is audible, and each audio file starts unmuted.
  2. Autoplay: none; Play is explicit, as for videos.
  3. Hiding QuickView pauses, as for videos.
  4. Formats Windows cannot play on this machine (Ogg, Opus, AIFF, ALAC, AC-3)
     are routed: they play where Windows can and show the reason elsewhere.
  5. Tests: the suite covers audio too and is renamed: `python build.py
     test-video` becomes `python build.py test-media`.
- **Scope**:
  - **Included**:
    - Local and accessible UNC regular files, under QuickView's local-file
      policy.
    - Suffixes `.mp3`, `.m4a`, `.m4b`, `.aac`, `.wav`, `.flac`, `.wma`, `.ogg`,
      `.oga`, `.opus`, `.aif`, `.aiff`, `.ac3` and `.mka`. What plays depends on
      the decoders Windows has, not on the suffix.
    - Controls: Play/Pause, Mute and the seek slider with elapsed and total
      time. Keys while QuickView has focus: `Space` (Play/Pause) and `M` (Mute).
    - The cover embedded in the file, letterboxed, with the title, the artist
      and the album beneath it; a note glyph when the file has no cover.
    - An information line: the container, the sample rate, the channels and the
      bit rate (`MP3  44.1 kHz  |  stereo  |  128 kbps`).
    - A video file whose video Windows cannot decode but whose audio it can,
      such as an audio-only `.mp4`, plays as audio with a note saying so,
      instead of the "No video stream" message.
    - File operations: as for videos, the application's changes to the file or
      to a folder above it release it first.
  - **Excluded**: autoplay, a volume slider, playlists and playing through a
    folder, waveforms and spectra, editing tags, lyrics and playing after
    QuickView closes. Rotation does not apply. Decoders Windows lacks:
    [QuickView 008](QuickView008.md) brings FFmpeg's on Qt 6.
  - **Compatibility**: the plug-in APIs and the other previews are unchanged.
    Videos are unchanged, except the audio-only case above.
- **Acceptance Criteria**:
  - An MP3, an AAC (`.m4a` and `.aac`), a WAV and a FLAC file open stopped at
    0:00. Play plays them audibly; Pause, seeking, Mute and Play after the end
    work.
  - A file with tags shows its title, artist and album. One with a cover shows
    the cover; one without shows the glyph.
  - The information line shows the sample rate, channels and bit rate.
  - An audio-only `.mp4` plays as audio, with its note.
  - A format or codec Windows lacks and a damaged file show an inline message
    naming the reason. Selecting another file recovers.
  - Renaming, moving, overwriting, deleting or recycling a playing audio file,
    and renaming, moving or deleting its folder, succeed. Switching files or
    closing QuickView releases the file.
  - Opening, playing and switching audio files never pause the Qt thread more
    than 17 ms. Decoding a large cover is recorded.
  - With QuickView off, or no media shown since start, nothing multimedia is
    imported or created.
  - The media suite (`python build.py test-media`) passes; `python build.py
    test` and the GitHub workflows still neither download clips nor run it.

## Design Review

### Initial Design - Claude Opus 5.5

- Date: 2026_12_11
- Agent: GitHub Copilot
- Model: Claude Opus 5.5
- Effort: Extra High
- Context Window: 1M

- **Evidence**: probes, 2026-12-11, on QuickView 006's machine and environment
  (Windows 11 build 26300, Qt 5.15.15, PyQt 5.15.11, the Store's video
  extensions and Web Media Extensions), through QuickView 006's
  `create_player`:

  | Test file (4 s, made with ffmpeg)    | Media Foundation through Qt 5            |
  | ------------------------------------ | ---------------------------------------- |
  | MP3 with ID3 tags and a PNG cover    | Plays; tags and the 300x300 cover        |
  | AAC in `.m4a` with tags and a cover  | Plays; tags and the cover                |
  | Raw AAC (ADTS), PCM WAV              | Plays                                    |
  | FLAC with tags                       | Plays; tags; codec named "Unknown codec" |
  | WMA with tags                        | Plays; tags                              |
  | AAC-only `.mp4`                      | Plays; `isVideoAvailable()` False        |
  | ALAC in `.m4a`, AC-3                 | "Unsupported media, a codec is missing." |
  | Vorbis in Ogg, Opus in `.opus`, AIFF | "Unsupported media type."                |
  | A truncated `.m4a`                   | "Failed to load source."                 |

  - **Start**: `pause()` before any `play()` leaves a loaded audio file stopped
    at 0, and Play then plays it from 0. Audio needs no first-frame start.
  - **Metadata**: at `LoadedMedia`, Qt's `metaData()` gives the title, the
    artist (`ContributingArtist`, `Author`), the album, the year, the track,
    the genre, the sample rate, the channels, the bit rate, the duration and
    the codec name. The embedded cover comes as `ThumbnailImage`, a `QImage`.
    Windows' property system has the same tags, without the cover.
  - **Covers**: PNG covers in an MP3 and an `.m4a` decoded (300x300 and
    240x180). Chromium's `id3_png_test.mp3` has its tags read but its cover
    decodes as an empty image: an empty image must count as no cover.
  - **Loading**: without a video output, opening and switching audio files took
    at most 2.6 ms on the Qt thread, and the longest wait for the Qt thread
    while loading was 2.2 ms. Videos take 70–170 ms there, in Qt's video
    renderer.
  - pywin32 has no `IShellItemImageFactory`, so the shell's thumbnail cannot
    supply covers.
  - An ID3v2.3 tag written in Python (a title, an artist, an album and a PNG
    cover drawn with `QImage`) before a Chromium MP3 reads back in full: the
    tags and the 240x180 cover. The suite can make its cover fixture itself.
- **Architecture & Data Flow**:
  - **Routing**: `load_preview` sends the audio suffixes through `load_video`'s
    file checks and returns `kind='audio'` with the native path and the
    container label. No property read: Qt's metadata covers it.
  - **View**: `VideoPreview` gains an audio mode, so audio shares its player
    lifetime, controls, keys, release and messages.
    - The player gets no video output: no renderer, so no 70–170 ms stall.
    - No first-frame start: the file loads stopped at 0, and Play calls
      `play()` unmuted (operator decision 1).
    - The rotation buttons are hidden; `R` and `L` do nothing.
    - At `LoadedMedia` the view reads Qt's metadata once, for the information
      line, the tags and the cover.
    - The canvas paints the cover letterboxed in its upper part and the tags
      beneath it, or the glyph ♪ above the tags.
  - **Audio-only videos**: at `LoadedMedia`, a video file with audio but no
    decodable video switches to the audio presentation. Its muted first-frame
    start is replaced by a pause and a seek to 0, and the note "No video stream
    Windows can decode: playing its audio" shows with its tags. A file with
    neither keeps today's message.
  - **Errors**: Qt's "Unsupported media, a codec is missing." becomes "Windows
    lacks a decoder for this audio."; any other error shows "Cannot play audio:"
    and Qt's text, such as "Unsupported media type." for Ogg and AIFF here.
  - **Unchanged from QuickView 006**: the release slot and the release (the
    cover stays shown, as the frame does for videos), the pause when QuickView
    hides, `clear()` on leaving and focus and key handling.
  - **Threading**: Media Foundation decodes and plays the audio on its own
    threads; the Qt thread handles signals and paints a still cover.
- **Alternatives Considered**:
  - **A separate audio view class**: rejected; it would duplicate the player's
    lifetime, release, controls and messages.
  - **Windows' property system for tags**: rejected; Qt's metadata has the same
    tags and the cover, without another read.
  - **The shell's thumbnail for the cover**: not reachable through pywin32.
  - **`QSoundEffect`**: rejected; WAV only, without seeking.
  - **A waveform**: excluded; it needs the whole file decoded.
  - **Renaming `VideoPreview` and `quick_view_video` for media**: rejected;
    churn without behavior.
- **Runtime Effects**:
  - **Off, or no media yet**: unchanged; nothing imported or created.
  - **An audio file**: one player without a video renderer; Media Foundation's
    audio renderer while playing.
  - **Cover**: one `QImage` while shown. Qt's backend decodes it on the Qt
    thread; a 3000x3000 cover is 36 MB decoded, and its pause is to measure.
  - **Switching**: deleting an audio player, as for videos; to measure.
  - **Packaging**: nothing new; `QtMultimedia` and its audio plug-ins are
    bundled already.
- **Planned Tests**: QuickView 006's suite, renamed for both media (operator
  decision 5): `src/videotest` becomes `src/mediatest` and `python build.py
  test-video` becomes `python build.py test-media`, with
  [DEVELOPMENT.md](../DEVELOPMENT.md) updated. QuickView 006's record keeps the
  old names.
  - **Recipe additions**, from the same Chromium commit (BSD), about 0.6 MB:

    | Clip                             | Covers                                                   | Bytes   | SHA-256                                                          |
    | -------------------------------- | -------------------------------------------------------- | ------- | ---------------------------------------------------------------- |
    | `bear-audio-10s-CBR-has-TOC.mp3` | MP3, 10 s: play, seek, release; base of the tagged copy  | 160,541 | e3f63b4f855e3be23f5c1715d386078bb1fff68a31d9f656ede8ab994be32110 |
    | `id3_png_test.mp3`               | ID3 tags whose cover Qt cannot decode                    | 180,999 | 42b61dd5ba1ea954d40ca668cb0618bd97cdbe6eae8469d4679e4f1b5fb1c059 |
    | `sfx.m4a`                        | AAC in MP4 (`.m4a`)                                      | 2,254   | 55d22abaade1ba04cc7a5063c4d5ef008be82965b1a1ef6675c3bce6d30acb77 |
    | `bear-audio-lc-aac.aac`          | Raw AAC (ADTS)                                           | 48,780  | 4d820c54c41d850fd72d4b81780fc0e007a938643181e26dacbb5da0f6d569c7 |
    | `bear_pcm.wav`                   | PCM in WAV                                               | 188,460 | 54de9eb5c1e0ea4db7c3c6de7dd2d7b7e7177411315558aa6e99789894e8f835 |
    | `bear.flac`                      | FLAC                                                     | 17,556  | 71433fc931981db5a831694d5a156dd38d798dacbf2f04593ce7ee2371fac864 |
    | `bear-opus.ogg`                  | Opus in Ogg: plays, or the message without an Ogg source | 22,397  | c074407b7126060972b5e9eb4081e04e35c88857d7125151cbb9e5d9a1191dae |

    Made by the suite: the tagged copy of the 10 s MP3 with a PNG cover, a copy
    with a 3000x3000 JPEG cover, random bytes named `.mp3` and a truncated copy
    of `sfx.m4a`. QuickView 006's `bear-opus.mp4` is the audio-only video.
  - **Routing**: the audio suffixes give `kind='audio'`; other previews are
    unchanged.
  - **View**: opens stopped at 0:00; Play is audible (`isMuted()` False) and the
    position advances; Pause, seeking, the end and Play after it; Mute, `Space`
    and `M`; the rotation buttons hidden; the video surface never starts.
  - **Presentation**: the tagged copy shows its 240x180 cover and three tags,
    `id3_png_test.mp3` its tags and the glyph, `bear_pcm.wav` the glyph; the
    information line's text.
  - **Audio-only video**: `bear-opus.mp4` plays as audio, with its note.
  - **Messages**: random bytes, the truncated copy and `bear-opus.ogg` (it
    plays or shows the message).
  - **File operations**: renaming and deleting a playing MP3 and renaming its
    folder release it.
  - **Session**: audio among a video, an image and a PDF; hiding pauses.
  - **Responsiveness**: the Qt thread's longest pause at most 17 ms while
    switching through the audio clips; recorded for the large cover.
  - **Soak**: the 200 cycles alternate a video clip and an audio clip.
- **Open for the Review**:
  - Metadata arrived with `LoadedMedia` in every probe. If it can arrive later,
    the view should also update on `metaDataChanged`.
  - A large cover is decoded on the Qt thread inside Qt's backend. If the
    recorded pause exceeds 17 ms, accept it or read the cover elsewhere?
  - The audio-only switch pauses and seeks after a muted start; confirm that no
    audio plays before Play.
