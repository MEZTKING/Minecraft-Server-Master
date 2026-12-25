# Changelog

Every completed change, newest first (moved here from `PROJECT_STATUS.md`, unchanged). Add new entries
at the top.

## 2026-12-07 — Montage Roadmap (`mcsm-link 0.7.0` multi-version, Montage Project & multi-song stitcher, 3D lyrics)

- **Multi-version `mcsm-link 0.7.0` (`1.21.5`, `1.21.10`, `1.21.11`, `26.1+`)**: parameterized Gradle/Fabric Loom build
  producing both unobfuscated `26.1+` and Intermediary-remapped `1.21.5` / `1.21.10` / `1.21.11` jars from one
  codebase. `mcsm/flashlink.py`, `mcsm flashback-link install --instance all`, the desktop installer dialog
  (*Install into ALL*), and GitHub Actions CI (`build-installer.yml`) automatically match and bundle all 4 versions.
- **Full Flashback 3D studio inside `mcsm-link 0.7.0`**:
  - 60-step **Undo / Redo**, real-time paused editing preview, 16 entrance / 6 idle / 8 exit animations, bold/italic/
    underline/strikethrough, 2-colour gradients, outlines, 3D extruded depth, glow halo, and style presets.
  - **Follow-up text linking & rapid timing**: `+ Chain next`, `+ Cut here & next`, `+ Stack below`, `Appear Here (Now)`,
    `End Here (Now)`, `Gap` & `Lasts` quick pills, and `Preview chain`.
  - **Caption Groups**: organize captions into custom sections (`Intro`, `Meeting`, `Fighting`, `Outro`, etc.) with
    collapsible headers, filter pills, and jump-to-section.
  - **Non-teleporting 3D Mouse Move**: Left-Drag slides smoothly from the current position (zero jump), Shift+Click
    snaps onto blocks/walls, Scroll adjusts distance in-place, Ctrl+Scroll resizes, Alt+Scroll rotates, Right-Click
    finishes, and `Revert` restores.
  - **Multi-song Flashback timeline editing & DSP (`0.7.1`)**: add multiple songs on independent named Flashback `AUDIO`
    tracks with trim, loop, split at playhead, perceptual logarithmic volume bar (0–100% across the whole bar with live
    dB readout, comfortable 55% / -13 dB default on import, and automatic live timeline updates on drag/presets), pan,
    fade curves, ducking zones, 3-band EQ, speed, reverb, muffle, and reverse; beats UI collapsed as optional.
  - **Optional 3D In-World Synced Song Lyrics (`LyricsService`)**: auto-fetch synced lyrics from LRCLIB or load local
    `.lrc`/`.srt` files, place along Flashback's `CAMERA` path or at a fixed spot in their own `Lyrics` group (caption
    cap raised to 256), with live preview, `Re-sync timing`, and 1-click removal.
  - **Hide Music Categories in Floating Window (`mcsm-link 0.8.30` — `MusicLibrary.java`, `McsmPanel.java`, `ImGuiBridge.java`)**:
    - Added persistent **`Hide Cats`** checkboxes (and instant **Right-click on any `Cat:` pill** like `Mainstream`, `Movie`, `Other`) inside Flashback's floating Music Library to hide unwanted categories from `All` — persisted in `%APPDATA%\mcsm\music_prefs.json` (`hidden_categories`) across restarts, with a 1-click **`Show All`** reset.
  - **Full-Song Streaming Preview in Floating Window & Desktop (`mcsm-link 0.8.29` — `MusicLibrary.java`, `McsmPanel.java`, `mcsm/music_match.py`, `mcsm/gui.py`)**:
    - Replaced the 18-second `Clip` buffer in Flashback's floating Music Library with a zero-latency streaming **`SourceDataLine`** player that starts in `< 100ms`, plays the **entire song** to the very end (from start or beat drop), uses minimal RAM, and adds a live **seek slider + `-15s` / `+15s` buttons + `MM:SS / MM:SS` progress readout** right in the floating window!
    - Also removed the 15-second preview cap in MCSM Desktop's `Suggest Music…` and `Pull Playlist…` previews so they play the full song too.
  - **Timeline Markers System — Flashback Timeline Dots + Organized MCSM `Markers` Tab (`mcsm-link 0.8.28`, `mcsm/fbpanel.py`, `mcsm/flashlink.py`, `mcsm/gui.py`)**:
    - **In-Game Flashback (`mcsm-link 0.8.28`)**: Press **`M`** anywhere (or click **`+ Marker (M)`** in the MCSM header, or use **`Markers & Events → Markers`**) to drop colour-coded timeline markers (`Highlight`, `Funny`, `Build`, `Fight`, `Story`, `Music`, `Cut / Skip`, `Note`) with title, optional details, and camera coords. Markers sync live onto **Flashback's own timeline ruler** (`FlashbackMeta.replayMarkers`) as clickable coloured dots with hover tooltips while preserving any original native zip markers, support inline edit / `Here` / `Del` / `Alt+Z` Undo, and support exact tick-seeking via `/open-replay` & `auto_open.json`.
    - **Organized MCSM Desktop `Markers` Tab**: dedicated top-level **`Markers`** tab (plus **`📍 View Markers`** shortcut in Flashback Studio) grouping every marker across all recordings & instances **`By Recording`**, **`By Category`**, or **`Chronological (All)`** with Year/Category/Recording/Search filters, double-click **`▶ Open in Flashback @ Marker`** (opens the replay & jumps straight to that exact tick!), Desktop `+ Add` / `✏ Edit` / `🗑 Delete` (hot-reloading live onto Flashback's timeline!), **`+ Send to Master Plan`**, and **`.md`/`.csv`** export.
  - **Live Christmas Chests Toggle (`Off / Auto / On`) (`mcsm-link 0.8.27` — `ChestChristmasMixin.java`, `LocalTimeChristmasMixin.java`, `ExportHelper.java`, `McsmPanel.java`)**:
    - Added a live, zero-restart **`Xmas Chests: OFF / AUTO / ON`** toggle in the MCSM panel header (and **`Export → More export options`**), defaulting to **`OFF`** so chests in replays and exports always render as normal wood even on Dec 24–26 — without changing your Windows clock. Overrides both world block-entity chests (`ChestRenderer`) and held/inventory chest items (`LocalTime`) across MC `1.21.5`, `1.21.10`, `1.21.11`, and `26.1+`.
  - **Auto-Enable Music Timelines on Export (`mcsm-link 0.8.26` — `FlashbackExportAudioMixin.java`, `FlashbackBridge.java`, `ExportHelper.java`, `McsmPanel.java`, `McsmLink.java`)**:
    - Added **`Auto-enable music timelines on export`** (ON by default in `ExportHelper.Config` & the in-game `Export` tab): automatically stops `Preview 1x Music` and turns ON every hidden/muted Flashback `AUDIO` timeline track across **all** export paths — `Export Clip Now`, `+ Add to Queue`, `Sync & Open Flashback Export Dialog`, Flashback's native `File -> Export to video` (`FlashbackExportAudioMixin`), and Desktop MCSM remote/batch exports — unless you explicitly uncheck it (or disable `Record Audio`). Also added a 1-click `Enable now` button in Preflight Check 3.
  - **Soft Timelapse Start & End + Fixed Flashback Multi-Timelapse Gap Timing Bug (`mcsm-link 0.8.25` — `FlashbackRealTimeMappingFixMixin.java`, `FlashbackBridge.java`, `McsmPanel.java`)**:
    - **Fixed Flashback's gap timing bug globally (`FlashbackRealTimeMappingFixMixin`)**: Flashback's `EditorState.calculateRealtimeMappings()` previously forgot to reset the speed factor back to `1.0x` in normal-speed gaps between two `TIMELAPSE` tracks, causing `RealTimeMapping` to stay stuck at Timelapse #1's speed across the entire normal sequence until Timelapse #2 started (which broke 1x music preview, export audio sync, and real-time camera curves unless you manually created a fake 1x timelapse in between). Now fixed permanently across all 4 MC versions (`1.21.5`, `1.21.10`, `1.21.11`, `26.1+`), with multi-pass fixed-point convergence for smooth speed ramps.
    - **Soft Timelapse Start & End (`EASE_IN_OUT` cubic speed ramping)**: `Timelapse Studio` now includes **`Soft ramp:`** presets (`Off` / `0.8s` / `1.5s` / `2.5s`) + independent **`Soft Start`** & **`Soft End`** toggles. Uses closed-form peak speed calibration on a native Flashback `SPEED` track so speed smoothly eases `1.0x → peak → 1.0x` while still hitting your exact target output length!
    - **1-click `[Make Soft]` / `[Make Instant]`** on existing timelapses, automatic **`(1x filler - no longer needed!)`** tag on old workaround tracks, smart 0.5s boundary auto-snap for back-to-back timelapses, automatic live `modCount`-driven refresh of `Preview 1x Music` on any timelapse edit, and auto-enabling `Preview 1x Music` when adding a timelapse with music attached.
  - **Live `Preview 1x Music (Exact Export Sound)` & Song-End Locator for Timelapses (`mcsm-link 0.8.24` — `MusicPlayer.java`, `FlashbackBridge.java`, `McsmPanel.java`)**:
    - Added 1-click **`Preview 1x Music`** right in `Timelapse Studio` and `Music & Beats`: temporarily mutes Flashback's sped-up timeline audio track and plays your exact pre-rendered MCSM song WAV locked to Flashback's real post-timelapse output-video clock (`videoSecondsAt`), so pressing **`P`** lets you hear 100% what your exported MP4 will sound like through every timelapse before exporting!
    - Added live **`Song '<name>' ends at replay tick MM:SS`** readout with **`Jump to Song End`** and **`Set Out = Song End`** (`tickAtVideoSeconds` binary search across Flashback's `RealTimeMapping`) so you know exactly where your music finishes across all timelapses.
  - **Fixed `+ Add Timelapse` Freeze & Added Custom Output Length Input (`mcsm-link 0.8.23` — `FlashbackBridge.java`, `McsmPanel.java`)**:
    - Fixed the `StampedLock` re-entrancy deadlock when calling `updateRealtimeMappingsIfNeeded()` while holding `EditorState.acquireWrite()` in `addTimelapseSpan`, `removeTimelapseTrack`, and `clearAllTimelapses` — adding/deleting timelapses is now instant (< 1 ms, zero freeze).
    - Added a **`Custom length`** text input box in `Timelapse Studio` accepting any custom duration (`12`, `7.5`, `45s`, `1:15`, `1m30s`) synced live with the presets and `-1s`/`+1s` nudges.
  - **Multi-Timelapse Studio & Automatic 1.0x Music Lock Export (`mcsm-link 0.8.22` — `FlashbackBridge.java`, `AudioProcessor.java`, `ExportHelper.java`, `McsmPanel.java`)**:
    - Added **`Timelapse Studio`** right inside Flashback's floating `Music & Beats` tab: mark **`Set TL Start`** & **`Set TL End`**, pick target real-time output length (`5s`/`10s`/`15s`/`20s`/`30s`/`45s` or `-1s`/`+1s`), and click **`+ Add Timelapse`** to create independent named Flashback `TIMELAPSE` tracks — allowing **multiple timelapses in the same video** with automatic normal 1x speed in between, live real-export duration calculation, `[Go]` jump & `[Del]` controls.
    - Added **`Lock Music 1x through timelapses (lossless post-mux)`** (ON by default in the `Export` tab) with selectable **Game SFX** level (`Mute 0%`, `25%`, `50%`, `100%`): automatically mutes MCSM timeline tracks during Flashback rendering, restores them immediately after, and losslessly muxes (`-c:v copy`) all MCSM songs at **pure 1.0x pitch & tempo** onto the finished `.mp4` at exact real-video timestamps — plus exact real-time `+ Continue song` handoff for the next clip!
  - **Fixed In-Game Music Library Preview Playback (`mcsm-link 0.8.21` — `MusicLibrary.java`)**:
    - Fixed `Preview failed: Audio data < 0` when clicking `Play` / `Drop` inside Flashback's floating Music Library (piped `ffmpeg -f wav` wrote an unseekable `0xFFFFFFFF` chunk header that Java's `AudioSystem` rejected). Switched to direct raw signed 16-bit PCM (`-f s16le` → `Clip.open(pcm, bytes, 0, len)`) with stderr discarded and automatic `Clip.close()` on stop.
  - **Live Flashback → Master Plan Music Range & Duration Sync (`mcsm/masterplan.py`, `mcsm/gui.py`)**:
    - `compute_timeline` now automatically resolves linked Flashback edits (by UUID, exact title, or date + fuzzy title for newly opened Moments) and pulls real Flashback cut durations (`export_sec` or actual Flashback audio cut `song_end_sec - song_start_sec`) and exact edited song ranges (`⚡ 0:00→2:02`), automatically cascading all downstream song splits (`↪ 2:02→2:24`, …) across the Act.
    - Added **`🔄 Sync from Flashback`** on the Master Plan footer to persist real Flashback durations, cut ranges, songs, links, and export status back into the plan JSON, and upgraded **`Refresh`** and switching onto the Master Plan tab to live-rescan Flashback Studio from disk automatically.
  - **Flashback Spectate Slot-9 Crash Fix (`mcsm-link 0.8.20` — `FlashbackInventoryCrashFixMixin`)**:
    - Fixed an off-by-one `ArrayIndexOutOfBoundsException: Index 9 out of bounds for length 9` crash inside Flashback's `ReplayGamePacketHandler` (`handleSetPlayerInventory` checked `slot > 9` instead of `slot >= 9`, and `handleContainerSetSlot` lacked a `slot >= 9` guard for `containerId == 0`) that crashed Flashback whenever spectating a player who picked up/moved an item into inventory slot 9. Patched universally across MC `1.21.5`, `1.21.10`, `1.21.11`, and `26.1+` (`26.2`/`26.3`).
  - **Master Plan `🎥 Real recordings only` Auto-Build Mode (`mcsm/masterplan.py`, `mcsm/gui.py`)**:
    - Added `recorded_only: bool = False` to `auto_build_plan` and a **`🎥 Real recordings only`** toggle (enabled by default, with Year defaulting to separate `2025` or `2026`) in `✨ Auto-Build Draft…` so generated montage plans strictly include only real Minecraft recordings (`existing_edit` + recorded `moment`) and exclude unrecorded moments, Discord collages, and custom placeholders.
  - **App-Wide Undo & Redo (`mcsm/gui.py`)**:
    - Added top-bar **`↩ Undo`** and **`↪ Redo`** buttons (next to `🌙 Dark mode` and `Guide & Hotkeys`) plus global **`Ctrl+Z`** (Undo) and **`Ctrl+Y` / `Ctrl+Shift+Z`** (Redo) shortcuts (80-step history, automatically ignored while typing inside text/entry fields so native text undo is preserved).
    - Covers **Master Plan** (every shot edit, bulk move/reorder, Act add/rename/merge/reorder/delete/auto-number, song swaps, lock toggle, plan rename, overwrite auto-build, and restoring deleted plans), **Montage** (clip/song edits, default transition, and restoring deleted projects), **Find Moments** (`Keep`/`Maybe`/`Skip` triage + highlights sync), and **Flashback Studio** (sequence numbers, replay status & notes).
  - **Bulk Shot Moving & Full Act / Chapter Manager in Master Plan (`mcsm/masterplan.py`, `mcsm/gui.py`)**:
    - **Bulk Multi-Select Shot Controls**: select multiple shots (`Ctrl`/`Shift`-click) and press **`▲`**, **`▼`**, **`Set #`**, **`📁 Move to Act…`**, **`Toggle Done`**, or **`Remove Shot`** to move, re-chapter, mark, or remove the entire block together while keeping all of them selected! (Clicking an Act header + `▲`/`▼` also moves the whole Act.)
    - **Dedicated `📂 Manage Acts…` Dialog (`add_act`, `delete_act`, `merge_acts`, `autonumber_acts`)**: create brand-new empty Acts (`+ Add Act…` — immediately shown as a header banner in the table), rename, reorder entire Acts up/down, merge two Acts (`🔀 Merge Into…`), pick an Act's song (`🎵 Set Act Song…`), auto-number Roman prefixes (`↕ Auto-Number Acts` → `Act I:`, `Act II:`, …), or safely delete Acts (choosing whether to keep & reassign shots or remove them).
  - **Custom User-Picked Song Drops & Built-In Music Cutting / Transition Guide (`mcsm/music_match.py`, `mcsm/gui.py`, `mcsm-link 0.8.19`)**:
    - **Pick Your Own Beat Drop Everywhere (`custom_drops` in `%APPDATA%\mcsm\music_prefs.json`)**:
      - **Desktop `Suggest Music…`**: click **`⚡ Pick Drop…`** to open a seekable full-track scrubber (`⏮ -5s`, `▶ Play`/`⏸ Pause`, `+5s ⏭`, `⚡ Preview Drop`, **`⚡ Set Drop = Here`**, manual `mm:ss` input, `Reset Auto Drop`) — custom drops display with `★` and automatically drive `Align song drop to scene climax`.
      - **Desktop `🛡 Copyright Test…`**: click **`⚡ Set Drop = Here`** right on the player bar (or right-click any song → **`⚡ Pick / Set Custom Drop…`**).
      - **Flashback Floating Window (`mcsm-link 0.8.19` — `MusicLibrary.java`, `McsmPanel.java`)**: click **`Set Drop = Here`** at the playhead while editing any song, click **`Start @ Drop (-5s)`** to set `Skip Intro` 5s before your drop, or click **`+Drop`** right in the in-game Music Library to attach any track starting 5s before its drop!
    - **Built-In Music Cutting & Smooth Transitions Guide**: added Section 4 (*Music Cutting, Picking Your Own Drop & Smooth Transitions*) directly inside Desktop MCSM's **`Guide & Hotkeys`** AND inside Flashback's in-game **`Keys & Guide`** tab.
    - **Discord Integration & Bulk Song Replacement in Master Plan (`mcsm/masterplan.py`, `mcsm/gui.py`)**:
      - **Discord Archive Integration**: `auto_build_plan` now reads `<world>/discord/messages.json` (`extract_discord_highlights` / `discord_day_index`) to boost Find Moments that also blew up in Discord AND automatically insert top curated `#block-and-highlights` screenshot/caption days (`📸 Discord`) to bridge missing-footage gaps; plus a **`+ From Discord…`** picker button right on the Master Plan toolbar.
      - **3-Way Bulk Music Swapping**: multi-select (`Ctrl`/`Shift`-click) shots in the Master Plan table to assign/clear songs in bulk; right-click any **Act header row** → **`🎵 Pick / Suggest Song for Entire Act…`** or **`🗑 Clear Song from Entire Act`**; right-click any shot → **`🔄 Replace '<song>' Everywhere in Plan…`**; or open **`🎵 Bulk Songs…`** to see every unique song in the plan with 1-click **Swap**, **Auto-Pick Safe Replacement**, and **Clear**.
  - **In-Game Music Library & Suggest Browser inside Flashback's Floating MCSM Window (`mcsm-link 0.8.18` — `MusicLibrary.java`, `McsmPanel.java`, `UiTooltips.java`)**:
    - Under **Music & Beats**, click **`Music Library (N)`** (also shown automatically whenever a replay has no song attached yet) to browse **all available local music** indexed by MCSM Desktop (`%APPDATA%\mcsm\music_index.json`, `music_copyright.json`, `music_prefs.json` — respecting ignored songs & ignored folders automatically, working even when Desktop MCSM is closed).
    - Full **Pick & Suggest** sorting and filtering right inside Minecraft Flashback: live **Search**, **Auto Scene Vibe** detection (from replay name/moments/events) + all 7 cinematic vibe pills (`Epic`, `Hype`, `Emotional`, `Adventure`, `Tense`, `Chill`, `Chaotic`), dynamic **Category** pills, **YouTube Safety** filters (`Hide Blocked`, `Safe Only`, `Safe+Claimed`, `All YT`) with color-coded `[SAFE]`/`[OK]`/`[REG]`/`[BLK]` tags + hover tooltips showing exact blocked countries, `Favs` / `Inst` / `Unused` toggles, 7 **Sort** modes (`Best Match`, `Title`, `YouTube`, `Vibe`, `BPM`, `Len`, `Category` + `Asc`/`Desc`), **18s Start / Drop in-game audition preview** with gentle perceptual volume slider, synced **`★` Favorite** toggling, and 1-click **`+Add`** / **`Rep`** directly onto Flashback's timeline (with automatic synced 3D lyrics!).
    - Built & remapped for all 4 MC versions (`1.21.5`, `1.21.10`, `1.21.11`, `26.1+`) and bundled into `mcsm/assets/mod/`.
  - **Renamable, Organized & Visually Separated Master Plan Drafts & Acts (`mcsm/masterplan.py`, `mcsm/gui.py`)**:
    - **Cleanly Separated & Renamable Drafts**: added **Year filter** (`All years` / `2025` / `2026`), **Draft Groups** (`Active / Main`, `Draft`, `Idea`, `Final`, `Archived`, or custom), automatic unique draft numbering (`— Draft 2`, never duplicate dropdown names), **`✏ Rename / Info…`** (rename plan, change Year, Group, and Notes in 1 click), **`🗂 Manage Plans…`** (full organizer table with multi-select delete, duplicate, rename, and group organization), and upgraded **`✨ Auto-Build Draft…`** (auto-updating unique name on Year/Template change + choice to *Save as new separate draft* vs *Overwrite current plan*).
    - **Visually Separated & Editable Acts / Chapters**: inserted shaded **Act / Chapter separator banner rows** (`━━ Act I: … ━━` showing shot count, chapter runtime, movie span & songs) in the sequence table plus vertical Act divider lines on the Story Arc strip, **`Act:` filter** + **`✏ Rename Act…`** button (or double-click any Act header), and full Act right-click tools (**Rename Act**, **Move Entire Act Up/Down**, **Move Shot to Act…**, **Split New Act Here…**, **Remove All Shots in Act…**).
  - **Automated YouTube Studio Claims Importer (`📥 Import YT Claims…` — `mcsm/copyright_test.py`, `mcsm/gui.py`)**:
    - Accessible right inside **`🛡 Copyright Test…`**: auto-loads your latest Copyright Test tracklist (`.json` manifest or legacy `- Tracklist.txt`), parses **5-second `Ctrl+A` / `Ctrl+C` pasted text**, **`[MCSM]` console log output**, OR **exact JSON** from the built-in 1-click **`📋 Copy Studio Script`** console extractor (deduplicated per claim row, waits for `Found in` timestamps, uses 4-layer Shadow-DOM + Polymer ISO country code + `(i)` tooltip extraction to grab exact blocked country lists like `Japan, Russia` / `Belarus, Russia`, preserves existing country notes on re-import, and shows an on-page green **`📋 Copy Claims for MCSM`** button for 100% reliable clipboard copy in Firefox, Chrome & Edge).
    - Matches every claim to your local song by exact timestamp or smart title/artist matching (with Unicode accent normalization, truncated YouTube titles & Japanese titles), sorts Blocked/Region-Blocked/Claimed to the top of the preview table, automatically marks remaining unclaimed tracks **`✅ Safe`**, guards against accidental JS-paste, and saves all 100+ verdicts in 1 click.
  - **Immediate Cancel Anywhere (`mcsm/progress.py`, `mcsm/gui.py`, and all long-running workers)**:
    - **Instant Subprocess Termination (`progress.Job.track_proc`, `progress.run_cancellable`, `progress.check`)**: pressing **Cancel** now terminates active child processes (`ffmpeg`, `yt-dlp`, etc.) immediately instead of waiting for the current video encode, audio scan, or playlist download to finish, cleaning up partial `.part` / temp files safely.
    - **Wired Across Every Long-Running Operation & Modal Dialog**: added dedicated **`⏹ Cancel`** buttons right inside **`Suggest Music…`**, **`🛡 Copyright Test…`**, **`⚡ Smart Batch Test…`**, **`🌐 Pull Playlist…`**, **`📁 Folders & Organize…`**, and **`🎬 Re-create Moment Studio`** (plus automatic cancellation on closing `🌐 Pull Playlist…` / `📁 Folders & Organize…`), alongside immediate cancellation in the main bottom progress bar (`_cancel_job`), `.mcpr` → Flashback conversion, Copyright Test rendering, Re-creation MP4 / world staging, YouTube playlist fetching & downloading, Music Organizer apply, and parallel Music Library scanning.
  - **Local Music Folder Ignoring & Safe Music Library Organizer (`📁 Folders & Organize…` — `mcsm/music_organizer.py`, `mcsm/music_match.py`, `mcsm/gui.py`)**:
    - **Ignore Any Local Music Folder (`music_match.set_folder_ignored`, `is_folder_ignored`)**: accessible via **`📁 Folders & Organize…`** (in both `🛡 Copyright Test…` and `Suggest Music…`) or right-clicking any song in Copyright Test → **`📁 Ignore Entire Folder`**. Persistently hides ignored folders (and nested subfolders) across Suggest Music, Copyright Test, Smart Batch Test, and Master Plan without deleting or moving a single file on disk; restore anytime in 1 click.
    - **Safe Music Organizer (`mcsm/music_organizer.py`)**: preview-first organizer with 3 schemes (**By Cinematic Vibe**, **By Category → Artist**, **By YouTube Copyright Status**), cross-folder duplicate detection (preferring lossless `.flac`/`.wav` over `.mp3`), and 3 execution modes: **Smart Mirror via NTFS Hardlinks** (default — 0 extra disk space, originals & Flashback links completely untouched, automatically excluded from double-scanning), **Copy**, or **Move In-Place** with automatic MCSM index re-linking & **1-click `↩ Undo Last Move`** + generated `README - Music Index.txt`.
  - **YouTube Music / Playlist Importer & Smart "Good Options" Picker (`🌐 Pull Playlist…` — `mcsm/playlist_import.py`, `mcsm/gui.py`)**:
    - Accessible right inside **`🛡 Copyright Test…`** and **`Suggest Music…`**: paste any public or unlisted **YouTube Music**, **YouTube**, album (`OLAK5uy_…`), SoundCloud, or Bandcamp playlist URL (with **Recent Playlists** memory) to pull all tracks cleanly via managed standalone `yt-dlp.exe` (auto-installed once into `%LOCALAPPDATA%\mcsm\tools\yt-dlp.exe`) with pure-Python HTML fallback.
    - **Smart "Find Good Options" Ranker (`rank_playlist_tracks`)**: scores every track `0–99%` for your chosen target scene vibe (*All Vibes* or any of the 7 cinematic vibes), detects songs you **already own locally** (`💾 Already on PC` via `[videoId]` or title match, reusing real Audio DNA & YouTube copyright verdicts), flags likely-safe Game/OST tracks vs. label/Topic tracks to test, demotes long mixes/non-songs, and lets you either **`⭐ Select Good Options`** in 1 click or pick any tracks yourself (`🌐 Open in Browser` to listen first).
    - **Selective Download + Auto Audio DNA + 1-Click Copyright Queue**: **`⬇ Download Selected → Library`** or **`⬇ Download + Copyright Test`** downloads only the tracks you pick as clean MP3s into `F:\Rakib\Music\YouTube Imports\<Playlist>\` (never re-downloading local songs), automatically analyzes Audio DNA into `music_index.json`, and drops them right into your Copyright Test Queue or Suggest Music list.
  - **Re-create Moment Studio for Missing-Footage Moments (`mcsm/recreate.py`, `mcsm/gui.py`)**:
    - **Accessible Everywhere**: added **`🎬 Re-create…`** to **Find Moments** (toolbar, right-click menu, and automatic fallback when clicking **`▶ Watch in Flashback`** on any moment without a recording) plus **Master Plan** (for moments or custom shots without Flashback footage).
    - **Tab 1 — Instant Cinematic Re-creation Clip (`.mp4`)**: renders a 1080p H.264 + AAC `.mp4` via `ffmpeg` combining auto-matched nearby **Discord screenshots** (±3 days from `<world>/discord/media/`) or custom images with smooth **Ken Burns zoom/pan**, or stylized **Cinematic Dark / Archival Gold** memory cards, layered with a `RE-CREATION` badge, date stamp, animated Minecraft **Advancement / Death toast**, live timed **Minecraft chat/event log feed**, optional soundtrack (`Pick Song…` / `Suggest Music…`), and 1-click auto-add into your active **Montage** project.
    - **Tab 2 — Stage World Backup in Flashback (Film Live)**: automatically finds the closest server world backup (`mcsm-backup.json`) and matching PrismLauncher Flashback instance, extracts exact player `(X, Y, Z)` + dimension `/tp` commands from `playerdata/<uuid>.dat`, safely copies the world into `saves/MCSM Re-create ...` (originals untouched) with a chronological `RECREATION_SCRIPT.txt`, copies `/tp` to clipboard, and launches PrismLauncher so you can record a live re-enactment or stationary pan in Flashback.
  - **Master Plan (Ideation, Story Arc & Fixed Sequence Order Maker) & Sorted Music Library Browser inside Copyright Test (`mcsm/masterplan.py`, `mcsm/copyright_test.py`, `mcsm/gui.py`)**:
    - **New `Master Plan` Tab (`mcsm/masterplan.py`)**: dedicated storyboard & fixed sequence planner combining everything you have already edited in Flashback Studio, top suggested Moments from Find Moments, Discord memories, and custom B-roll / stationary pan shots (including built-in presets like **Peaceful Stationary Pan — Main Base & Buildings**, **Slow Aerial Glide Over Finished Builds**, **Outro Credits**, **Opening Title Card**, and **Discord Collage**).
    - **Visual Story Arc & Music Strip + Automatic Continuity**: renders an interactive energy/vibe curve across your entire movie timeline alongside continuous music spans, automatically calculating cumulative movie timestamps (`0:00–0:40`), per-song continuation splits (`↪ 0:40→0:56`), YouTube copyright badges, and Flashback sync warnings.
    - **`✨ Auto-Build Draft…` & `🔒 Lock Order`**: generates complete multi-act drafts (*Classic Movie Arc with Peaceful Outro*, *Chronological Year-in-Review*, *Hype Highlight Reel*, or *Existing Flashback Edits Only*) with non-blocked song suggestions per Act (reserving the best peaceful/chill instrumental track for the Outro), plus **🔒 Lock Order** protection so you never accidentally mess up the sequence, **`📌 Apply Order → Flashback`** to stamp exact `#01..#N` sequence numbers onto every linked Flashback Studio clip, **`🎞 Sync → Montage`** to push both clip order and continuous chapter songs, and **`📄 Export Shot Sheet…`** (`.html` / `.md`).
    - **Smart Batch Copyright Tester (`⚡ Smart Batch Test…` & `✅ Mark Untested Safe` — `copyright_test.suggest_useful_tracks_for_batch`, `plan_copyright_batches`, `build_copyright_test_batches`, `mark_untested_in_paths_safe`)**: automatically picks your highest-value untested montage songs (*Most Useful for Montage across all 7 vibes + Master Plans*, *Game & Instrumental OSTs*, *Peaceful & Outro*, *Epic/Hype*, or *Current Filtered View*), splits them cleanly into YouTube-sized MP4 batches (`14 min` unverified-safe / `30 min` / `60 min`, `60s` / `90s` / `Full` per song), renders all numbered batch MP4s + `ALL_BATCHES_TRACKLIST.txt`, and adds 1-click **`✅ Mark Untested Safe`** to approve all clean songs in a batch after marking any claims.
    - **Full-Track Seekable Music Player & Right-Click Song Menu inside `🛡 Copyright Test…` (`music_match.AudioPlayer`, `copyright_test.set_ignored`, `delete_music_file`)**: added a dedicated player bar with **`⏮ -10s`**, **`▶ Play` / `⏸ Pause`** (Spacebar shortcut), **`■ Stop`**, **`+10s ⏭`**, **`⚡ Drop`**, a full-width live-ticking **scrubbable seek/timeline slider** (`00:00` → full song length), and a smooth perceptual dB volume slider that adjusts volume live at the current playhead without restarting. Right-clicking any song in the Music Library or Queue now opens a full menu for Play / Drop / Add or Remove Queue / YouTube Verdicts / **`🙈 Ignore` (or `👁 Un-ignore` via the `🙈 Ignored` filter)** / **`📂 Show File in Explorer`** / **`🗑 Move File to Recycle Bin…`** (recoverable Windows Recycle Bin with confirmation).
    - **Gentle Default Preview Volume & Wide Smooth dB Slider (`music_match.preview_volume_gain`, `DEFAULT_PREVIEW_VOLUME_PCT = 30%`)**: audio previews in **`Suggest Music…`** and **`🛡 Copyright Test…`** now default to a quiet, comfortable **30% (`-29 dB`)** instead of full blast, paired with a wide perceptual dB slider (`-42 dB → 0 dB`, even `+4.2 dB` per 10% step with zero low-end spike) persisted in `music_prefs.json` and re-applied live on slider release.
    - **Sorted, Ready-to-Click Music Library Browser & `🌍 Region-Blocked` Verdict inside `🛡 Copyright Test…` (`copyright_test.list_library_tracks`, `pick_untested_batch`, `move_in_queue`, `STATUS_REGION_BLOCKED`)**: upgraded the Copyright Test dialog into a 2-pane workspace with your full music library loaded, sorted (`Category → Title`, `Title`, `Artist`, `Folder`, `Vibe`, `Verdict`, `Length`, `BPM` + clickable column headers), searchable, filterable, and previewable (`▶ Preview` / `■ Stop`) on the left — double-click any song to add it to the test queue, click **`+ Batch Untested (<14m)`** to queue a YouTube-safe batch under 15 minutes, pull songs via **`+ From Master Plan`** / **`+ From Flashback`** / **`+ From Montage`**, and tag territory-only blocks via **`🌍 Region-Blocked`** (saving blocked countries like `Japan, Russia` so they stay usable outside those countries while worldwide `🚫 Blocked` songs stay hidden).
  - **Flashback Studio Complete Sort System, Copyright Test Video Maker (`MEZTKING/copyright-test-video`) Integration & ReplayMod `.mcpr` → Flashback `1.21.5` `ActionMoveEntities` Crash Fix (`mcsm/mcpr_to_flashback.py`, `mcsm/copyright_test.py`, `mcsm/music_match.py`, `mcsm/gui.py`)**:
    - **Fixed `.mcpr` → Flashback `1.21.5` `UnsupportedPacketException` Crash**: Flashback `0.39.10` rejects `ClientboundMoveEntityPacket` inner subclasses (`0x2e` Pos, `0x2f` PosRot, `0x31` Rot). `mcpr_to_flashback.py` now tracks entity positions/rotations/dimensions across `AddEntity`, `EntityPositionSync`, `MoveEntity.*`, `RotateHead`, `RemoveEntities`, and `Respawn` and emits native `flashback:action/move_entities` actions — verified live in real `Flashback 1.21.5` with zero crashes.
    - **Flashback Studio Complete Sort System & Clickable Column Headers**: expanded the Sort dropdown to 16 options (`ID / Seq # (1 → 99)`, `ID / Seq # (99 → 1)`, `Type (Safe Copies / Originals first)`, `Status (Workflow order / Unmarked first)`, `Instance / MC Version`, `Oldest/Newest`, `Name A–Z / Z–A`, `Keyframes`, `Export length`, `Song A–Z`, `Loudness`) and made every column header clickable to toggle ascending (`▲`) / descending (`▼`) sort.
    - **YouTube Copyright Test Video Maker & Claim Tracker (`mcsm/copyright_test.py`)**: natively integrated [MEZTKING/copyright-test-video](https://github.com/MEZTKING/copyright-test-video) directly into **`Suggest Music…`**, **Flashback Studio**, and **Montage** — batch-queue candidate songs, encode one tiny 720p 1-fps title-card MP4 + YouTube timestamped tracklist (`00:00 Song 1`, …) in seconds, track **`✅ Safe`** / **`⚠ Claimed (OK)`** / **`🚫 Blocked`** status persistently in `%APPDATA%\mcsm\music_copyright.json`, and auto-hide Blocked songs in `Suggest Music…`.
  - **Scene-Aware Soundtrack Recommender (`Suggest Music…` — `mcsm/music_match.py`, `mcsm/gui.py`)**:
    - **Local Audio DNA Analyzer & Cache**: scans your local music folders (defaulting to `F:\Rakib\Music` when present) in parallel via `ffmpeg`, extracting BPM, energy, dynamic range, brightness, climax/drop timestamp (`Drop @ mm:ss`), instrumentalness, and folder/tag category into `%APPDATA%\mcsm\music_index.json` (instant load after first scan).
    - **7 Cinematic Scene Vibes (`detect_scene_vibe`)**: auto-detects `Epic / Boss / Action`, `Hype / Triumph / Pop-Off`, `Emotional / Sad / Farewell`, `Adventure / Discovery / Timelapse`, `Tense / Suspense / Mystery`, `Chill / Cozy / Slice-of-Life`, and `Chaotic / Funny / Meme` from server events, mood tags, chat, notes, and clip duration (with 1-click manual override).
    - **Montage-Smart Matching & Instant Audition**: checks `Continue song` handoff for seamless continuity suggestions, tracks already-used vs. unused songs, computes exact **Drop-to-Climax alignment** (`Align drop to climax -> start song @ mm:ss`), plays zero-dependency 15s **Start** or **Drop** previews via `ffmpeg` + `winsound`, and learns from favourites (`★`), custom vibe tags, demotions (`👎`), and attached picks.
    - **Integrated Everywhere**: accessible via **`Suggest Music…`** right in **Flashback Studio** (1-click `Attach to Clip`), **Find Moments** (`Open in Flashback + Attach`), and **Montage** (`Add as Chapter Song`).
  - **Native ReplayMod (`.mcpr`) → Flashback `1.21.5` Converter & 1-Click `Split / Trim…` Studio Tools (`mcsm/mcpr_to_flashback.py`, `mcsm/fbpanel.py`, `mcsm/moments.py`, `mcsm/discord_timeline.py`, `mcsm/gui.py`)**:
    - **Streaming `.mcpr` → Flashback `1.21.5` Converter (`mcsm/mcpr_to_flashback.py`)**: repackages MC `1.21.5` (Protocol `770`, Data Version `4325`) ReplayMod `.mcpr` recordings directly into native Flashback `1.21.5` `.zip` replays (`c0.flashback` + `metadata.json` + timeline markers + preserved `server_replay_meta.json`) in ~0.5–1.5 seconds using exact `Flashback-0.39.10` unsupported packet filtering and 7-Zip compression — giving all 731 early-2025 `.mcpr` recordings full Flashback camera timelines, `mcsm-link 0.8.17` in-game music/lyrics/3D captions/Now Playing HUD, and Flashback Studio `Song Parts…` / `Continue song` support!
    - **Automatic 1-Click Conversion in `Find Moments` & `Discord Timeline`**: clicking **`▶ Watch in Flashback`** (or opening a `1.21.5` recording from Discord Timeline) now automatically converts `.mcpr` → Flashback `1.21.5` Safe Copy (smart-trimming huge >20 min recordings 3 min past the moment for instant opening, with right-click options for **Watch FULL `.mcpr`** or **Open raw in ReplayMod**), syncs all server events into `mcsm-link`, and launches `Flashback 1.21.5`.
    - **1-Click `Split / Trim…` & `Convert .mcpr…` on the Flashback Studio Toolbar**: split any Flashback or `.mcpr` recording into clean pre-marked Part 1 / Part 2 / Part 3 Safe Copies at specific cut times, ranges, equal 5/10-min intervals, or a quick Part 2 copy (with automatic end-trimming on `.mcpr` splits and chunk-trimming on Flashback splits).
  - **Visual `Song Parts…` Overview, Workspace Context Memory, `Clear status`, Flashback/ReplayMod Sort & 7-Zip Support (`mcsm/fbpanel.py`, `mcsm/gui.py`, `mcsm/ziputil.py`)**:
    - **`Song Parts…` Dialog (`fbpanel.song_parts_overview`, `fbpanel.set_handoff_from_clip`, `_vid_song_parts_dialog`)**: added a visual horizontal song timeline bar & chronological parts table in **Flashback Studio** showing every split of every song (`0:00 → end`), automatically flagging **overlaps** (red) and **gaps**, displaying the active **`Continue song` handoff** as a cyan dashed line, and offering 1-click **`↪ Set 'Continue song' from end of selected`** and **`▶ Open in Flashback`**.
    - **Workspace Context Memory (`remember_context` / `workspace_context` in `settings.json`)**: saves your selected Year, `Sync year`, Find Moments format/sort/filters, Flashback Studio filters, and active tab across restarts and app updates (toggleable + `Reset saved view` in **Extra / Niche → Card 4**).
    - **Find Moments Polish**: added `Flashback only` / `ReplayMod only` format filter, `Flashback first` / `ReplayMod first` sort options, and `Clear status` button + hotkeys (`C`/`Backspace`/`Delete`) + Keep toggle-off.
    - **7-Zip Archive Helpers (`mcsm/ziputil.py`)**: prefers installed `7z.exe` for archive create/update/extract with automatic ZIP64 (`force_zip64=True`) fallback for multi-hour `4+ GB` `.mcpr` recordings.
  - **Discord Screenshots & Server Visual Timeline (`mcsm/discord_timeline.py`, `mcsm/gui.py`)**:
    - Added `mcsm/discord_timeline.py` storing imported Discord messages & locally downloaded screenshots/clips permanently inside `<world>/discord/` (plus mirroring into `Originals Vault\05 - Discord Screenshots & Timeline\`) so expired Discord CDN links never break your archive.
    - Supports importing **DiscordChatExporter JSON**, **MCSM browser-captured Discord JSON**, and **dated screenshot folders**, deduplicating cleanly on re-import.
    - Generates a standalone offline-ready **Interactive Visual Timeline** (`timeline.html`, opened in MCSM's Edge/Chrome app window from **`Extra / Niche → Open Discord Timeline`** or **`Find Moments → Discord Timeline`**) syncing Discord screenshots & messages side-by-side with Minecraft server deaths, advancements, recordings, and **Missing-Footage Gap** badges, complete with smart auto-categorisation (`Curated (No Memes/GIFs)` default, `Minecraft & Highlights`, `Clips & Videos`, `General Images`, `Memes & GIFs`), `Near server event` filter, year/channel/author/gap/screenshot filters, search, month minimap, Dark/Light mode, full-screen lightbox, and `organize_vault_folders()` NTFS-hardlinked browsable vault categories (`01 - Block & Highlights`, `02 - General - Minecraft Screenshots`, `03 - Missing-Footage Gap Rescues`, `04 - General - Other Images & Videos`, `05 - General - Memes & GIFs`).
  - **Native ReplayMod (`.mcpr`) Integration in `Find Moments` & 1-Click Safe Copy + Launch (`mcsm/moments.py`, `mcsm/flashback.py`, `mcsm/highlights.py`, `mcsm/gui.py`)**:
    - **`Find Moments` now includes valid ReplayMod `.mcpr` recordings** alongside Flashback `.zip` recordings (unlocking 250 early-2025 `MC 1.21.5` moments directly under `Rec only`), displaying `1.21.5 (RM)` in the `MC Ver` column and format badges (`ReplayMod .mcpr` / `Flashback`) in the details header.
    - **1-Click Marked ReplayMod Safe Copy & Launch (`fbm.replaymod_folders`, `fbm.find_replaymod_dir`, `fbm.write_replaymod_copy`, `moments.watch_moment_in_replaymod`)**: double-clicking or clicking **`▶ Watch in Flashback`** on any ReplayMod moment automatically copies the `.mcpr` (streaming copy, never modifying the original) into the matching ReplayMod Prism Launcher instance (`<instance>/minecraft/replay_recordings/`), injects bytecode-verified ReplayMod 2.6 `markers.json` timeline markers (`▶ Title`, `■ End: Title`, plus nearby server events), launches that exact Prism Launcher instance, and reports the exact `HH:MM:SS` jump timestamp.
  - **Dedicated `Extra / Niche` Tab & 1-Click `Make next Part copy (Part 2 / Part 3…)` (`mcsm/fbpanel.py`, `mcsm/gui.py`)**:
    - Added a clean top-level **`Extra / Niche`** tab (with a synced `Target recording:` dropdown) housing specialized/power buttons so **Flashback Studio**, **Library**, and **Montage** stay uncluttered:
      - **Multi-Part Return Copies (`fbpanel.make_next_part_copy`)**: 1-click **`Make next Part copy (Part 2 / Part 3…)`** traces back to the clean Original recording, starts with a blank Flashback timeline (no leftover Part 1 keyframes/lyrics), auto-increments `Part 2` → `Part 3` → `Part 4`, optionally assigns the next free **`Seq #`**, and optionally auto-attaches the saved continued song.
      - Grouped **`Continue saved song`**, **`Remove song`**, **`Sync events`**, **`Install add-on…`**, **`Volume Equaliser (Flashback / Montage)…`**, **`Sync keyframes to lyrics…`**, **`Auto-number selected`**, **`Compact sequence (1, 2, 3…)`**, **`Clear sequence #`**, **`Tidy / Undo tidy…`**, **`Join videos…`**, and the standalone **Finished video Live Editor / Subtitles** controls neatly into 4 cards inside **`Extra / Niche`**.
  - **Sync Flashback Keyframes with Music Lyrics (`mcsm-link 0.8.17` + `mcsm/fbpanel.py` + `mcsm/gui.py`)**:
    - **In-game (`mcsm-link 0.8.17`)**: added a **Sync Keyframes to Lyrics** bar inside **Music & Beats -> Lyrics** (`FlashbackBridge`, `McsmPanel`, `UiTooltips`) supporting `Cam`, `FOV`, `Shake`, `Speed`, `Freeze`, `Time`, or `All` tracks:
      - Per-lyric **`+KF`** (jumps straight to the lyric's exact start tick and drops a Camera keyframe or opens Flashback's native keyframe popup right on that tick) and **`Pull`** (moves the closest existing keyframe right onto that lyric tick), plus a live green **`[KF]`** badge on every lyric line that already has a keyframe synced.
      - **`< Prev Lyric`** / **`Next Lyric >`** steppers, **`Snap KFs -> Lyrics`** (collision-free snap of existing keyframes within `±2.5s` onto nearest lyrics), **`Match KFs 1:1`** (maps posed keyframes 1-to-1 in chronological order onto in-clip lyrics: KF #1 → Lyric #1, KF #2 → Lyric #2, …), and 1-click **`Undo KF Sync`**.
    - **Desktop Flashback Studio (`mcsm/fbpanel.py`, `mcsm/gui.py`)**: added `lyric_ticks_for_song` / `sync_keyframes_to_lyrics` (with automatic `editbackup.snapshot` before editing) and right-click **`Sync keyframes to lyrics…`** dialog in Flashback Studio.
  - **Volume Equaliser & Live Loudness Meter Across Clips & In-Game Flashback (`mcsm-link 0.8.16` + `mcsm/fbpanel.py` + `mcsm/gui.py`)**:
    - **In-game (`mcsm-link 0.8.16`)**: added a real-time **Live Loudness VU Meter** (`Now dB | Avg dB | Peak dB`, colour-coded green/blue/yellow/red) right under the Volume slider in **Music & Beats** (computed asynchronously from PCM audio with zero ImGui lag, reflecting volume, peak normalize, fades, and ducking zones), plus 1-click loudness equalisation targets (**`BG -24dB`**, **`Balanced -18dB`**, **`Loud -14dB`**, and **`Match -18dB`** in the timeline right-click menu) with `-1 dBFS` peak headroom protection, auto-applying **3-Band Tone EQ** (`Bass`/`Mid`/`Treble` + **`Flat EQ`** reset), and loudness readouts in Flashback's **Select Replay** details card.
    - **Desktop Flashback Studio & Montage**: added a **`Loudness`** column (`-18.0 dB (55%)`) in Flashback Studio, loudness & EQ details in the Selected Replay card, and a dedicated visual **`Volume Equaliser…`** window (in both **Flashback Studio** and **Montage**) displaying colour-coded horizontal `-40..0 dB` meter bars + target dB reference line across every recording/clip in saved sequence order, per-clip Volume & 3-band EQ sliders, and 1-click **`Equalise selected`** / **`Equalise all to target`**.
  - **Saved Playback Sequence Order Across Flashback & MCSM (`mcsm-link 0.8.15` + `mcsm/fbpanel.py` + `mcsm/montage.py` + `mcsm/gui.py`)**:
    - Added persistent per-recording **`seq_order`** (`#01`, `#02`, `#03`, …) saved in `<flashback>/mcsm/<uuid>.json` so you can assign and reorder the exact playback order of every Flashback recording while editing.
    - **In-game (`mcsm-link 0.8.15`)**: added **`Seq: #NN  [-] [+] [Next #] [Clear]  [Order (N)]`** directly in the top header of the MCSM panel (plus collapsible in-game playlist showing all numbered recordings in order), auto-syncing with the **Export** tab's clip number (`Save as Seq #` + auto-remembering leading number on export), and displaying **`#NN`** badges on Flashback's **Select Replay** screen (inline Line 3, hover tooltip, and MCSM Edit Details card).
    - **Desktop Flashback Studio & Montage**: added the **`#`** sequence column, **`Sequence order`** sort, **`In sequence`** filter, inline **`Seq #` / `Next #` / `▲` / `▼` / `Clear #`** controls, right-click **`Sequence order (#)`** submenu (`Auto-number selected`, `Compact all`, `Send sequence → Montage`), sequence-aware **Advanced Export** numbering & batch ordering, and 1-click **`Sync Sequence`** in the **Montage** tab (preserving custom transitions/trims/songs and auto-linking exported `.mp4` files). Also fixed a column-count bug in `_vid_save_note` via a unified `_vid_row_values` helper.
  - **Automatic Originals Vault Organizer & 1-Click `Sort dropped backups` (`mcsm/library.py`, `mcsm/gui.py`, `mcsm/cli.py`)**:
    - Added an **`Originals vault:`** field (auto-detects `Minecraft Divers` beside `mcsm-library`, persisted in settings)
      and **`Auto-organize originals`** checkbox in the **Library** tab, plus a 1-click **`Sort dropped backups`** button
      (and `mcsm library intake <vault> [--note "..."]` CLI command).
    - Dropping any new PebbleHost `.tgz`/`.zip`/server backup (or loose recording) at the top of your originals folder
      and clicking **`Sort dropped backups`** (or importing with **`Auto-organize originals`** enabled) automatically
      imports only new changes/recordings into `mcsm-library`, files the original into
      `01/02 - Server Backups (YYYY)\YYYY-MM-DD [MC ver] Note\` (or `_duplicates (check, then delete)\` if identical),
      logs every move in `mcsm-tidy-undo.json` (100% undoable, never deletes), updates `mcsm-backup.json`'s source path,
      and refreshes `README - Backup Index & Notes.txt` automatically.
  - **`Same track` Option When Re-Attaching Split Audio (`mcsm-link 0.8.14`)**:
    - Added a **`Same track`** checkbox (enabled by default) right beside **`Re-attach rest @ ...`** in both **Music &
      Beats** and Flashback's timeline right-click **MCSM Audio Tools** popup (`McsmPanel`, `UiTooltips`). When ticked,
      re-attaching appends the rest right onto the same Flashback `AUDIO` track element (with a distinct WAV id so the
      first half is untouched); untick it to open a separate second audio track with independent volume/EQ.
  - **3D Text Horizontal `Stretch X` & `Spacing` (`mcsm-link 0.8.13`)**:
    - Added **`Stretch X`** (`scale_x`, `0.2x..25.0x` with 1-click **`1x`** reset) and **`Spacing`** (`letter_spacing`,
      `0..12` spaces between characters) right under `Size` in the **In-World Captions** tab (`SidecarData`,
      `WorldCaptionManager`, `McsmPanel`, `UiTooltips`) so 3D wall/hallway captions can stretch cleanly across an entire
      corridor without increasing vertical height.
  - **Fixed `Pick a match` Lyrics Crash & ImGui Stack Safety (`mcsm-link 0.8.12`)**:
    - Fixed an `IndexOutOfBoundsException` when clicking a result under `Pick a match` (clearing `lyricCandidates`
      mid-loop without `break`, which skipped `ImGui.end()` and triggered a native ImGui crash); now snapshots the
      candidate list and breaks cleanly after `popID()`.
    - Wrapped `ImGuiBridge.begin` / `beginTabBar` / `beginTabItem` in `try/finally` blocks so the ImGui stack can never
      be left unclosed, and replaced em-dash with ASCII `-` in the Lyrics preview header.
  - **Mod Installer Numeric Version Sort + Pinned Lyrics Controls (`mcsm-link 0.8.11` + `mcsm/flashlink.py` + `installer/mcsm.iss`)**:
    - Fixed a critical lexicographic sort bug in `mcsm/flashlink.py` (`"0.8.9" > "0.8.10"`) that caused `Install add-on…`
      to pick `0.8.9` over `0.8.10` when older jars remained in `_internal\mcsm\assets\mod\`; now sorts by numeric version
      tuple (`_jar_mod_version`), cleans old `mcsm-link-*.jar` files on Windows installer upgrades (`[InstallDelete]` in
      `installer/mcsm.iss`), and shows `v0.8.11` in the in-game `MCSM - Server Master` panel title bar.
    - Pinned `Auto-find synced`, `Load .lrc/.srt...`, `Sync(s)`, and `Put lyrics in 3D world` above the scrollable
      `Lyrics preview` list so scrolling lyrics never hides the fetch/sync buttons.
  - **Synced Lyrics & Split-Clip Sync Overhaul (`mcsm-link 0.8.10`)**:
    - **Smart LRCLIB consensus ranking & deduplication (`LyricsService`)**: detects and rejects mis-tagged LRCLIB uploads
      whose duration matches while timestamps come from a shorter edit (e.g., `Blow Me Away` `205s` Halo 2 track with
      `0:27.6` vocal start vs mis-tagged `205s` upload using `0:11.7` radio-edit timestamps — 16s off!). Counts timing
      consensus across matching-duration synced candidates, penalizes early-ending outliers, deduplicates identical
      timings, and displays `(3:25, 1st 0:28)` right in the match picker.
    - **1-click `Sync` button per lyric line + `Reset 0s` (`McsmPanel`, `WorldCaptionManager`)**: pause right when you
      hear a lyric line begin singing and click **`Sync`** next to that line to snap ALL lyrics, placed 3D captions,
      and `MusicHandoff` into exact tick sync; live `Song @ mm:ss.s (Clip start->end)` readout and dimmed out-of-clip
      lines for split/continued songs.
    - **Split/cut/timelapse & auto-resync fixes**: clamped `resyncSongLyrics` & `spawnLyricsInWorld` accurately with
      `lyric_offset` and `speed`; switched `cutBeforePlayhead`, `cutAfterPlayhead`, `splitAndSendToNextClip`,
      `sendRestToNextClip`, `splitAtPlayhead`, and `fitClipToExport` from raw replay ticks to
      `FlashbackBridge.realSecondsBetween(...)`; and auto-resynced placed 3D lyrics whenever you adjust `Sync(s)`, cut,
      trim, fit, nudge, or move the audio track.
  - **Desktop Dark Mode (`mcsm/gui.py`)**: added a persistent **`🌙 Dark mode` / `☀ Light mode`** toggle next to
    **Guide & Hotkeys** (saved via `updater.save_settings()`), styling all `ttk` widgets (`clam` dark palette),
    `tk.Text`, `tk.Listbox`, `tk.Menu`, Combobox dropdowns, tooltips, year-header rows, popup dialogs (`Toplevel`), and
    native Windows 10/11 dark titlebars (`DwmSetWindowAttribute`).
  - **Advanced Flashback Export Directly From Flashback Studio (`mcsm-link 0.8.9` + Desktop)**:
    - Added **`Export…`** button on the **Flashback Studio** toolbar and right-click **`Export clip(s)… (Advanced)`**
      supporting single or multi-selected recordings (`mcsm/gui.py`, `mcsm/fbpanel.py`, `mcsm/flashlink.py`).
    - Full advanced dialog: live preflight double-check (Export In/Out range + custom Start/End tick override,
      keyframes, Record Audio / Song check, Now Playing HUD / 2D text vs `No GUI` warning), organized folder presets
      (`2025 Montage Clips`, `2026 Montage Clips`, `Browse…`) synced with `%LOCALAPPDATA%\mcsm\export_config.json`,
      auto-numbered filenames with overwrite protection, quality presets (`1080p60 (30m)`, `1440p60 (45m)`,
      `4K60 (60m)`), custom Width×Height, FPS (`30`/`60`/`120`), Bitrate + `Max bitrate`, Container
      (`MP4`/`MOV`/`MKV`/`WEBM`), Video Codec (`H264`/`H265`/`AV1`/`VP9`/`PRO_RES`), Audio Codec
      (`AAC`/`MP3`/`OPUS`/`VORBIS`), `Record Audio`, `Stereo`, `No GUI`, `SSAA`, `Reset RNG`, plus auto song handoff
      and automatic `Exported` status linking.
    - Works seamlessly whether Minecraft is already running (`POST /export-replay` on `mcsm-link 0.8.9`, switching
      replays & exporting automatically, even across multi-clip batches) OR closed (writes `auto_export.json` and
      auto-launches the matching PrismLauncher instance!). Live frame progress (`Exporting 02_Fight.mp4… 45%
      (1080/2400 frames)`) streams into Flashback Studio via `GET /status` and auto-refreshes the table on completion.
  - **Live MCSM Edit Details Inside Flashback's `Select Replay` Screen (`mcsm-link 0.8.8`)**:
    - Added `ReplayDetailsOverlay.java`, `ReplaySummaryMixin.java`, and `SelectReplayScreenMixin.java` across all MC
      versions (`1.21.5`, `1.21.10`, `1.21.11`, `26.1.2`, `26.2`) so Flashback's own **Select Replay** screen shows
      your live MCSM edit details without renaming any `.zip` file:
      - Coloured inline summary appended onto Line 3 of every row (`Duration: 10m | [Exported] · 12 Cam · Exp 00:40 ·
        Blow Me Away [0:00->0:30.1] · "done intro"`).
      - Multi-line MCSM breakdown appended to the thumbnail hover tooltip (`getHoverInfo()`).
      - Translucent right-side **MCSM Edit Details** card for the highlighted replay when open screen space permits
        (showing Safe Copy / Original badge, Status, Keyframes, Export span, Song & exact part / continuation source,
        Captions, Events, Exported `.mp4`, and Note).
  - **Song Part & Continued-Clip Lineage in Flashback Studio (`mcsm-link 0.8.7` + Desktop)**:
    - Added a dedicated **`Song Part / Continued From`** column in **Flashback Studio** (`mcsm/fbpanel.py`,
      `mcsm/gui.py`) showing the exact segment of each song played by every recording (e.g. `0:00→0:30.1` vs
      `↪ 0:30.1→0:44.2 (from FirstMirror7097…)`).
    - Persists `continued_from` + `continued_from_uuid` in both Java (`SidecarData.java`, `MusicHandoff.java`,
      `McsmPanel.java`) and Python (`fbpanel.attach_handoff_to_copy`), AND automatically detects continuation chains on
      existing recordings by matching song identity + timestamp (`±2.0s`).
    - **Selected Replay Details** shows the full song segment (`[0:30.1 → 0:44.2 of 3:25.3]`) plus both
      `continued from '...'` and `continues in → '...'`; right-click menu adds 1-click **`↩ Jump to previous clip`** and
      **`↪ Jump to next clip`**; Status filter adds **`Continued clips`**.
  - **Flashback Studio Year Separation & Find-Moments-Style Filters (`mcsm/fbpanel.py`, `mcsm/gui.py`)**:
    - `fbpanel.list_panels()` now extracts each replay's exact `year` (`2025`, `2026`, ...), `date_label`
      (`2025-11-14 20:40`), and `sort_ts` (from filename/title date, matched server archive timestamp, or zip metadata
      timestamp).
    - Added a matching **Filter & Search Bar** to **Flashback Studio** (`Year`, `Type`, `Status`, `MC Ver`, `Sort`,
      live `Search`, **`Sync year`** toggle synced two-way with **Find Moments**, and per-year count badge) plus a
      **`Date`** column and shaded **year section divider rows** (`━━ 2025 ━━`, `━━ 2026 ━━`) when viewing `All years`.
  - **Fixed 3D Captions, 2D Screen Text & Now Playing HUD Missing in Video Exports (`0.8.6`)**:
    - **Root cause:** Flashback's `ExportJob.getCurrentTickDouble()` returns ticks *relative* to
      `ExportSettings.startTick()` (e.g. `0..809`), NOT absolute replay ticks (`6091..6900`). Whenever a clip started
      after tick `0`, `FlashbackBridge.activeTickDouble()` returned `0..809` during export, causing all 3D/2D captions
      and the Now Playing HUD (which use absolute replay ticks) to think they hadn't started yet.
    - **Fix:** `FlashbackBridge.activeTickDouble()` now returns `job.getSettings().startTick() + job.getCurrentTickDouble()`
      (matching Flashback's own `ExportJob.doExport` `applyKeyframes` calculation on `0.39.x`, `0.40.x`, and `0.43.x`).
    - Also added `@Inject(method = "extract", at = @At("HEAD"), require = 0)` to `GameRendererMixin` so MC `26.1+`/`26.2`
      sync 3D captions before entity extraction during export, switched `NowPlayingOverlay` elapsed time to
      `FlashbackBridge.realSecondsBetween(...)` (accurate during timelapses/speed keyframes), and added an `F1` Hide-HUD
      preflight guard + automatic unhide when exporting with `No GUI = OFF`.
  - **Flawless 1-Click Montage Export Helper (`0.8.5`)**:
    - Added a dedicated in-game **`Export`** tab (`ExportHelper.java`, `McsmPanel.java`, `FlashbackBridge.java`) shared
      via `%LOCALAPPDATA%\mcsm\export_config.json` across ALL Minecraft versions (`1.21.5`, `1.21.10`, `1.21.11`,
      `26.1.2`, `26.2`) using dynamic `RecordComponent[]` construction for Flashback's `ExportSettings` (verified 100%
      against Flashback `0.39.10`, `0.40.0`, and `0.43.6`).
    - **One organized folder per montage**: 1-click folder presets (`2025 Montage Clips`, `2026 Montage Clips`, plus any
      MCSM Montage project), native `Browse folder...` picker, `Open clips folder`, and live list of already-exported
      `.mp4` clips in the folder.
    - **Auto-numbered clean filenames & overwrite guard**: automatically detects the next free `01_`, `02_`, ... prefix
      (e.g. sees `01_Intro.mp4` -> suggests `02_<clip>.mp4`), sanitizes filenames, and refuses silent overwrites unless
      `Allow overwrite existing clip` is explicitly checked.
    - **Live preflight double-check**: checks Export In/Out range (with 1-click `Set In here`, `Set Out here`,
      `Fit keyframes`, `Full replay`), camera keyframes, `Record Audio = ON` + `Stereo AAC` + timeline audio track
      presence (1-click `Turn Audio ON` / `Put song on timeline`), `No GUI = OFF` when `Now Playing HUD` or 2D texts are
      active (1-click `Turn No GUI OFF`), and consistent quality presets (`1080p60 (30m)` default, `1440p60 (45m)`,
      `4K60 (60m)`).
    - **1-Click Export + post-export verification**: `Export Clip Now` and `+ Add to Queue` launch Flashback's native
      `ExportJob` / `ExportJobQueue` straight into the organized path (skipping Windows' messy Save As dialog),
      optionally auto-save `MusicHandoff` at Export Out for the next clip, verify the finished `.mp4` is non-empty on
      disk, and auto-mark the replay `Exported` with `exported_file` linked in sidecar JSON. Also syncs defaults into
      Flashback's own `File -> Export to video` dialog (`Sync & Open Flashback Export Dialog`).
    - **Desktop integration**: Flashback Studio now shows the linked exported `.mp4`, adds **`Clips folder`** toolbar
      button and right-click **`Open exported clip in folder`**; Montage tab adds 1-click **`Sync clips folder`** and
      **`Open clips folder`**, defaults file dialogs to the active montage folder, and preserves 100% audio volume
      (`game_volume=1.0`) when importing pre-mixed Flashback clips without separate Montage chapter songs.
  - **Reorganized Guides: Common vs Uncommon Controls + Confusing Gotchas (`0.8.4`)**: updated both the desktop
    **Guide & Hotkeys** (`mcsm/gui.py`) and in-game **`Keys & Guide`** tab (`McsmPanel.java`) to front-load the most
    confusing pitfalls (tick `Record Audio`, leave `No GUI` unchecked, `Ctrl+Z` vs `Alt+Z` Undo, continuing songs across
    clips, text clipping fixes, when to use Montage) and cleanly separate everyday **Common Controls** from collapsible
    **Uncommon / Advanced Controls**.
  - **In-Front-of-Blocks 3D Text, On-Screen (2D) Text Mode & Zero-Fade Chaining (`0.8.3`)**:
    - Added **`In front of blocks`** toggle (`see_through` / `FLAG_SEE_THROUGH`) on every 3D caption so cave walls or
      terrain never clip through text.
    - Added **`On Screen (2D)`** mode (plus **`+ On-screen (2D)`** button) so any caption can render cleanly on the 2D
      screen overlay (with 9 snap presets + `Screen X/Y %` sliders, full animations/chaining/styles, live preview &
      Flashback video export across MC `1.21.5`–`26.2`).
    - **`+ Chain next` / `+ Cut here & next` / `+ Stack below`** now default to **zero fade** (`anim="none"`,
      `exit="none"`, `0s` gap/fade) for crisp snappy transitions, with 1-click **`No fade (snap)`** and
      **`+ Add fade (0.35s)`** buttons whenever you want fade.
  - **Now Playing HUD "More adjustments" Drawer (`0.8.2`)**: added collapsible **`More adjustments`** panel inside
    `HUD opts` with live Scale (`0.5x`–`2.0x`, works across MC `1.21.5`–`26.2`), Offset X/Y, Box Opacity, Padding,
    Accent Stripe width, separate Box/Title/Artist/Accent colour pickers, Progress Bar, Show Artist, Bold Title,
    HUD Shadow, Animation style (`Slide`/`Fade`/`Instant`), custom Stay Duration, Start Delay, In/Out animation speed,
    custom Header text (blank to hide), and `Reset HUD`.
  - **Hover Tooltips on Every In-Game Button & UI Polish (`0.8.1`)**: added [UiTooltips.java] + automatic wrapped
    ImGui hover tooltips inside `ImGuiBridge` for every button, checkbox, preset, dynamic label (`Undo: <action>`,
    `Redo: <action>`, `+ Continue`, `Re-attach rest`), and timeline audio right-click option; also switched
    `ImGuiBridge.text` to `textUnformatted` (fixing `%` signs in `Volume: 28% (-28 dB)`) and wrapped `Uncut full` /
    `Loop` onto their own row so nothing clips at the right edge.
  - **True End-to-End Undo/Redo & Non-Destructive Audio Split/Add-Back (`0.8.0`)**:
    - **True Undo / Redo (`Alt+Z` / `Alt+Y` or header `Undo`/`Redo` buttons):** snapshots BOTH the full MCSM sidecar
      (captions, groups, songs, lyrics, Now Playing HUD) AND Flashback's actual timeline `AUDIO` tracks & WAV files
      (AudioProcessor retains the newest 16 mixes per clip so undoing/redoing cuts, splits, nudges, volume, fades,
      ducks, EQ, presets, or track hides restores the exact previous waveform instantly with action feedback).
    - **Non-destructive Split Memory & Add-Back:** remembers exact split/cut points (`last_split_sec`, `last_split_tick`)
      on every song while keeping the untouched original full audio; added 1-click **`+5s start`**, **`+ Add back start`**,
      **`+5s end`**, **`+ Add back end`**, and **`Re-attach rest @ mm:ss.s`** in both `Music & Beats` and Flashback's
      timeline audio right-click popup.
  - **Optional "Now Playing" Side-of-Screen Music Overlay (`0.7.9`)**: tick **`Now Playing HUD`** in
    `MCSM -> Music & Beats` to display the active song's title & artist smoothly on the side of the screen (renders in
    both live Flashback preview and exported `.mp4` videos across all MC versions `1.21.5`–`26.2` via `GuiHudMixin`).
    Configurable side (`Left`, `Right`, `Top-L`, `Top-R`, `Bot-L`, `Bot-R`), style (`Glass Card`, `Minimal`, `Neon`),
    animated equalizer bars, custom accent colour, duration (`Always`, `5s`, `8s`, `12s` with slide-in/fade-out), and
    optional custom Title/Artist override — automatically switches songs on multi-song timelines.
  - **100% Automatic Smart Synced Lyrics & Cross-Replay Song Continuation (`0.7.8`)**:
    - `LyricsService.smartSearch` strips leading track numbers (`02 `, `43 `, `1-04 `), tries structured
      `artist_name` + `track_name` queries & title-only fallbacks on LRCLIB, ranks synced results by closest duration
      to the actual audio file, and **auto-runs & auto-loads the best synced match** in the background whenever you
      add a song or open Lyrics (with alternate matches still clickable below).
    - **Cross-replay Song Continuation (`MusicHandoff`)**: splitting or cutting a song (`Split -> next clip`,
      `Send rest -> next clip`, `Split at playhead`, `Cut AFTER playhead`, `Fit Export`) saves the exact song
      continuation timestamp, volume, EQ, speed, and lyrics into `%LOCALAPPDATA%\mcsm\music_handoff.json`. In ANY next
      Flashback recording (any MC version `1.21.5`–`26.2`), click **`+ Continue '<song>' @ mm:ss.s`** in `Music & Beats`
      (or right-click a replay in Desktop **Flashback Studio**) to pick up seamlessly at the exact point where Clip 1
      ended.
  - **Flashback Studio Keyframe Breakdown, Export Span, Status & Notes (`0.7.7`)**: Flashback Studio now inspects
    each replay's `editor_states/<uuid>.json` to display total keyframes & per-type breakdown (e.g.
    `56 (Cam 40, FOV 11, Timelapse 4, Audio 1)`), Export In→Out span & clip duration, scene count, and full song list;
    added editable per-replay **Status** (`Planned`, `Editing`, `Nearly Done`, `Exported`, `Done`) and **Notes** stored
    safely in the MCSM sidecar JSON (preserved by `mcsm-link 0.7.7`, which also displays your note in-game in the MCSM
    panel header).
  - **Audio Track Right-Click Cut, Trim & FX Tools (`0.7.6`)**: right-clicking any Audio waveform directly on
    Flashback's timeline (and in `MCSM -> Music & Beats`) now adds live-applying **Cut BEFORE playhead**,
    **Cut AFTER playhead**, **Split in 2 at playhead**, **Fit Export (In->Out)**, **Uncut full**, **Move Start**
    (`-> Playhead`, `-> Export In`, `-1s`/`+1s`), **Quick Volume** (`Mute`/`25%`/`50%`/`75%`/`100%`), **Quick Fades**
    (`Fade In 1.5s`, `Fade Out 2s`, `No Fades`), **Duck 4s here**, and 1-click **Adopt into MCSM** for non-MCSM clips.
  - **1-key Keyframe Hotkeys for ALL elements (`0.7.5`, all MC versions `1.21.5`–`26.2`)**: press `K` (Camera),
    `R` (Camera Orbit), `E` (Track Entity), `H` (Camera Shake), `V` (FOV), `G` (Speed), `L` (Timelapse), `T`
    (Time of day), or `F` (Freeze) anywhere in Flashback (or click them in `Keys & Guide` / `MCSM -> + Add Keyframe`).
    Direct types drop immediately; interactive types open Flashback's native value popup, auto-create the track,
    integrate with Flashback Undo/Redo, and ignore typing in text fields (Audio Track intentionally skipped).
  - **1-key `K` Camera Keyframe shortcut (`0.7.4`)**: press `K` anywhere in Flashback (or click `+ Cam Key (K)` in the
    MCSM header/menu) to drop a native Flashback Camera Keyframe at the playhead — auto-creates the Camera track if
    needed, integrates with Flashback Undo/Redo, ignores typing in text fields, and works across ALL MC versions
    (`1.21.5`, `1.21.10`, `1.21.11`, `26.1.2`, `26.2`).
  - **1-click Auto-Open in Flashback (`0.7.3`)**: clicking **`▶ Open in Flashback`** (or Double-Click / Enter /
    right-click) in **Flashback Studio** — or **`▶ Watch in Flashback`** in **Find Moments** — automatically launches
    the matching Prism Launcher Minecraft version and opens that exact replay straight inside Flashback (or switches
    straight into it via `POST /open-replay` if that Minecraft instance is already running, never disconnecting from
    multiplayer servers).
  - **In-game `Keys & Guide` tab (`0.7.2`)**: compact cheat-sheet tab inside Flashback's `MCSM` panel covering all
    Flashback playback/timeline/camera shortcuts, 4-step camera path setup, and MCSM 3D Text mouse-move controls.
  - **Safe-copy protection & Flashback Studio QoL**: originals are locked read-only by default inside Flashback;
    desktop `Remove song` clears both `music` and `songs[]` plus all `mcsm` timeline audio tracks; added multi-select
    `Delete copy` (strictly refuses originals), right-click context menu (`Open replay in folder`, `Open Flashback
    folder`, `Open exported videos folder`), built-in `Guide & Hotkeys` cheat-sheet dialog, and removed unused
    `Open a Flashback edit…` button; sidecars auto-sync when exporting highlights or creating safe copies.
- **Montage Project manager & Multi-Song Stitcher (`mcsm/montage.py`, `mcsm/videojoin.py`, `mcsm montage`)**:
  - Track multi-version year-in-review montages (`2026 Montage`, `2025 Montage`) with per-clip pipeline status
    (`Shortlisted` → `Safe Copy` → `Exported (.mp4)` → `Done`), highlight/folder/safe-copy import, reordering,
    per-clip trim/transition/game-volume, continuous multi-song chapters, seamless cross-version MP4 rendering, and
    **DaVinci Resolve Final Cut Pro XML (`.fcpxml`)** timeline export.
- **Native Find Moments & Timeline Studio (`mcsm/gui.py`, `mcsm/moments.py`)**: zero-browser interactive timeline
  strip (`tk.Canvas`), instant Moments table with Year/Kind/Triage/Player/MC Version/Sort/Search filters, live
  chat/event preview, keyboard triaging (`K` Keep / `M` Maybe / `S` Skip / `Enter` Watch), `+ Send to Montage`,
  `Export Kept to Flashback`, and 1-click **`▶ Watch in Flashback`** (`moments.watch_moment_in_flashback`) that cuts
  a fast trimmed safe copy, auto-syncs events, and launches the matching PrismLauncher Minecraft version natively.
- **Streamlined 5-tab Desktop UI (`mcsm/gui.py`)**: reorganized into **Library**, **Find Moments**, **Flashback Studio**,
  **Montage**, and **Tools** (grouping Statistics report, Live map, Export data, legacy Flashback markers/timelapse, and
  Video & music sync) with hover tooltips for every button; multi-select checkboxes (`Flashback only` / `Select all` /
  `Install checked`) in the Flashback add-on installer dialog.
- **History Viewer polish (`history.html`)**: left sidebar dynamically stops cleanly above the bottom timeline bar
  (`ResizeObserver` on `#timeline`) so bottom text is never covered; added **Year filter (`all years` / `2026` / `2025`)**,
  **oldest first / newest first** sorting, and a sticky **Now Playing / Active moment** banner (`Show card`,
  `Next moment ▶`), highlighted active card (`▶ playing` / `● reliving`), card numbering (`#1`, `#2`, …), and `seen`
  badges in the **Important moments** panel; fixed spectate camera switching (`First person` <-> `Behind`) stopping
  in-game background music; fixed first-join Relive hanging on "Finding them…" (advances to first real spawn position
  and falls back cleanly to recorder POV if out of range), auto-switches dimension (`#dim`) for Nether/End moments in
  Play & Relive, preserves `#mPlayer` filter on reload, refreshes Relive caption once loaded, and clears stale
  `playUntil`.

## 2026-12-07 — Native Flashback add-on (`mcsm-link 0.3.0`), fixed in-world captions, gatherings & triage

- **Native Flashback ImGui add-on (`mcsm-link 0.3.0`, backlog `0q`)**: fail-safe ImGui panel (`McsmPanel`,
  `ImGuiBridge`, `FlashbackBridge`) hooked into Flashback's `WindowType.renderAll()` and `MainMenuBar.renderInner()`
  with zero compile-time dependency on Flashback's jar (auto-discovers Flashback's shaded ImGui package at runtime).
- **Live world-anchored 3D captions (`WorldCaptionManager`, `SidecarData`, `GameRendererMixin`)**: client-side
  `Display.TextDisplay` entities synced before `GameRenderer.renderLevel` (visible in both live preview and
  Flashback video export), defaulting to `fixed` world anchoring (no longer glued to the camera), with
  "+ Place where I'm looking" block raycast placement, live X/Y/Z/Yaw/Pitch/Roll/Colour/Size/Timing/Animation
  controls, and export-time animation clock (`EditorState.realTimeMapping`) so timelapses don't speed them up.
- **Fixed in-world caption default everywhere**: `videotext.py` and `videotext.html` now default in-world titles to
  `facing = "fixed"` instead of `"auto"` (which previously billboarding-followed the camera).
- **Export-time music & beats inside Flashback (`MusicPlayer`, `fbpanel.py` v2)**: plays the sidecar song synced
  to export video seconds (never warped by timelapses), with clickable bars/beats and "Snap playhead to nearest beat".
  `fbpanel.write_all` now preserves existing `captions` and `music`, and new CLI/GUI commands (`mcsm flashback-panel
  write|music|caption`, Videos tab buttons) manage sidecars cleanly.
- **High-signal event discovery & triage**: added version-independent 3+ player physical gathering detection
  (`activity.find_gatherings` → `moments.py`) and per-world moment triage (`TriageStore`, `/api/triage`, Keep/Maybe/Skip
  controls + gathering filter in `history.html`).

## What the "Last updated" line listed (every piece of work, newest first, up to 2026-11-30)

- inventory icons of blocks and beds in 3D
- Fancy graphics no longer dark
- water and glass no longer drawn over the hand
- heads turned as the game's
- caves for the player watched
- mobs lit by where they are
- watching through a player to the server's render distance
- panels see-through while playing
- falling rain and snow, lava / powder snow / blindness / darkness fog, night vision, the hand with the attack cooldown
- the view's angle from Speed and Slowness, rabbits' hop dust, the chat open in bed
- skins: arms as the picture is drawn
- glowing eyes, the creaking's hits and crumbling, armadillos peeking
- mounts' hearts and the jump bar, end gateways' beams, nausea fading
- the world border from recordings, moving
- blue wither skulls
- the portal's wobble
- wither skulls, lingering clouds, end crystals' beams
- heads in all 16 turns, dragon heads, trial spawners' flames, the conduit's wind
- end portals and gateways, conduits, spawners' flames
- chests from the game's chest model
- coordinates, Go to and F3
- the ring round the view built ahead
- beds: real models, and no stray bed halves at a moment
- one texture atlas a backup
- any world: hardcore and the world border from each backup's own settings
- parity round 46: star and creeper fireworks, evoker fangs, shulker bullets, llama spit
- parity round 45: durability bars, absorption hearts, spawners' mobs, the nether portal's overlay
- Relive played like a video
- the game's lettering on screen
- signs in the game's own font
- the sky in every graphics mode
- parity round 44: bats resting, rabbits hopping, copper golems' animations, nautiluses, creakings, idle animations
- parity round 43: the game's keyframed mob animations from the jar
- parity round 42: parrots on shoulders and in their colours, armadillos rolling up, sniffers digging, horses' hind legs
- parity round 41: the game's stars, the End sky, guardian beams, the golem's poppy
- speed 2: pieces built in workers and server processes, moving textures uploaded in squares
- speed: real blocks built 3.5x faster, frame timer
- parity round 40: sprint dust, eating crumbs, crits, death and sleep screens, advancement toasts
- parity round 39: books, bells, beacon beams, banners swaying
- parity round 38: lightning, fireworks, fishing lines, end crystals
- parity round 37: player poses
- parity round 36: slimes, bees, phantoms, shulkers
- parity round 35: mob moves
- parity round 34: the HUD
- parity round 33: first-person camera and screen effects
- grey blocks fixed
- parity round 32: moving textures, clouds
- parity round 31: the off hand in first person
- gap audit
- parity round 30: shields, using items, spears, sheep eating, glow squids
- parity round 29: tridents, spyglasses, use poses, villager hats, bees, jukebox
- parity round 28: boss bars, angry wolves, first-person motion, dev search
- parity round 27: action bar, titles, server messages, mob and biome particles
- parity round 26: potion swirls
- parity round 25: particles the game makes up
- parity round 24: the hand in first person, glint masked
- parity round 23: maps as they were at the time
- parity round 22: particles the server sent
- parity round 21: spectators, sizes from the scale attribute
- parity round 20: enchantment glint, armour trims
- parity round 19: picking up, experience orbs, falling blocks, lit TNT, totems
- parity round 18: blocks sliding with pistons
- parity round 17: boats placed and turned as the game does, paddles rowing
- parity round 16: copper golems' weathering and their statues
- parity round 15: saddles, horse armour, carpets, harnesses
- pistons
- parity round 14: particles from level events
- parity round 13: mining cracks, blocks breaking into bits
- parity round 12: capes, invisibility, fire on burning entities
- parity round 11: paintings and item frames from the recordings
- parity round 10: leads, sign text written during recordings
- parity round 9: shulker boxes opening, paintings, item frames with their items
- parity round 8: chests opening
- parity round 7: light removed with its block, sitting pets, player heads in their skin
- parity round 6: sign text, signs shaped as the game's, collars on tamed cats and wolves
- parity round 5: smooth lighting, light from blocks placed since the backup
- parity round 4: mob variants, villager outfits, armour stands, arrow model, arrows stuck in players
- parity round 3: babies, sheep wool, horse coats, slime sizes, name tags, the game's death, item arm poses, body turning, moon phases
- parity round 2: items held as the game holds them, bow drawing, water shapes, see-through glass, the game's light map, 26.3 swings, mob head turns, illager arms, shield textures
- 3D held and dropped items, shields, thrown things
- Watch in Flashback
- explosions from Ledger
- game HUD in Relive
- F1 hide UI and F2 pictures
- mipmaps
- Relive loading bar and real blocks only
- Play follows the moment's player
- cherry leaves
- fine scrubbing
- export progress, short named copies, Open Flashback
- rendering settings and FPS cap
- patterned shields and held banners
- banners with their patterns
- containers in Relive
- parity check
- under water
- held blocks
- health and food
- maps and map art in the viewer
- Relive a moment
- build-in effect
- inventory and hotbar
- mob gear and elytra
- no light lines between blocks
- caves underground
- deeper Fancy water
- still figures when paused
- go to a day and time
- activity heatmap from Ledger
- griefing and accident finder from Ledger
- who built what from Ledger
- blocks at any moment from Ledger
- water colour fix
- Ledger and one-recording ideas
- flaky test fix
- year in review v2: pictures and export
- year in review v1
- year-in-review design
- chat bubbles
- dropped items
- live block changes
- blocks at the moment
- textured mobs
- held items and armour
- real blocks with real shapes, insides and Minecraft light
- Light panel
- player figures
- biome finds.

## Entries

- **2026-12-07:** First person: water, lava, snow, blindness and darkness fogs end when the player is out of
  them (the view stayed white or short).

- **2026-12-07:** Audit round 7: the desktop app keeps working after a job's error and with negative time zones,
  the viewer stopped before another server loads, no holes in the timelapse ground, no leftover Flashback part files,
  originals guarded by any spelling, `world-text -o` safe.

- **2026-12-07:** Audit round 6: moment pieces survive damaged recordings, cache files written safely, effects and
  animations from the newest game, the Ledger reopened when it changes, HUD by game mode completed.

- **2026-12-07:** Audit round 5: refused requests close their connection, bad parts no longer break moment pieces,
  skins downloaded safely, the scoreboard worked out once a frame, spectators' figures, HUD by game mode.

- **2026-12-07:** Audit round 4: mobs after a hit typed right again (regression since 2026-12-06), local server only
  for this PC's pages, damaged recordings and packets skipped, no endless loop on bad NBT, gone mobs not brought back.

- **2026-12-07:** Audit round 3: no blinking still players and mobs, live blocks kept and let go correctly, block
  changes before deaths and portals, same-tick events kept, doors placed or used told apart, stuck jobs freed, one
  build of a piece at a time.

- **2026-12-06:** Audit round 2: jukebox songs to their end, voices kept, no stand-in cubes after rebuilds, doors
  shut, rain after rewinding, own lid sounds for ender chests and shulker boxes, registries per decoding thread.
  Documents audited and shortened (PROJECT_STATUS halved; built backlog in `docs/BACKLOG_DONE.md`).

- **2026-12-06:** Fable's audit fixed: cave sounds and mob calls at 60 fps, doors, rewinding, jukebox loudness, third
  person ambience, Automatic's saving, 1.21 wolves; decorated pots' neck.

- **2026-12-06:** Shulker boxes drawn from the game's shulker model.

- **2026-12-06:** Mobs' own voices (wolves, pigs, cows, chickens, cats); animals' looks no longer mixed up with
  their voices.

- **2026-12-06:** Hurt sounds by what hurt them (burning, drowning, freezing, berry bushes, thorns), a bad fall's thud.

- **2026-12-06:** Blocks with several models varied per block as the game does; swamp grass in two greens; default
  skins by UUID; texture animation once a tick.

- **2026-12-06:** Ambience while watching as a player: cave sounds, Nether loops and additions, under water's
  sounds; the dragon fight's music.

- **2026-12-06:** The game's music while watching as a player (by biome, Nether, End, under water, creative), with
  a Music slider; no cube flashes when doors open or torches and slabs are placed.

- **2026-12-06:** Firework, bell, piston and totem sounds; golems', ravagers' and wardens' blows; wolves shaking dry.

- **2026-12-06:** Jukebox music; sounds of dispensers, anvils, brewing stands, grindstones, zombies at doors, ghasts,
  blazes and the game's other level events.

- **2026-12-06:** Door, trapdoor, gate, lever and button sounds (not "placed"); baby cats and wolves sitting; shelf
  items placed as the game does; pots hit no longer read as chests opening.

- **2026-11-30:** Automatic quality for slower computers (Rendering > Automatic) and a light start without a graphics
  card; stairs outlined in their shape.

- **2026-11-30:** Sounds loaded ahead (on time) and prioritised (important ones not drowned out by footsteps).

- **2026-11-30:** The panels fade away when untouched while playing; creepers hiss.

- **2026-11-30:** Dead players vanish after their death (a puff) until they respawn.

- **2026-11-30:** Block changes shown at once (a bucket's water too), no arrow in your face through a player's eyes,
  less building at once (smoother).

- **2026-11-30:** Owner confirmed sound. Smooth distant textures, Play works on the first press, no flashing loading
  grid in the distance.

- **2026-11-30:** The outline in each block's shape, the attack indicator, eating / drinking / burping, bow and throw
  sounds, arrows landing.

- **2026-11-30:** Sound: the game's own sounds, made from what the recordings saw (footsteps, blocks, hurt and death,
  mobs, chests, pick-ups, explosions, thunder, rain), with a Sound slider.

- **2026-11-30:** The scoreboard sidebar and team colours in Relive (from recordings that have them). Recordings read
  again (49).

- **2026-11-30:** Campfires' food, shelves' items and decorated pots' sherds shown.

- **2026-11-30:** The block outline through a player's eyes.

- **2026-11-30:** Tropical fish in their colours and patterns; the game's name plates through a player's eyes.
  Recordings read again (48).

- **2026-11-30:** Swimming as the game's (body centred, swim stroke, eyes 0.4 up), the first-person hand when
  spectating, arrows flown from their last synced position.

- **2026-11-30:** Relive plays on past the end while the player is still recorded. Owner: unconfirmed checks count
  as not done.


- **2026-11-30:** Inventory icons: blocks and beds in 3D as the game draws them. Test: `test_item_models_in_the_inventory`.

- **2026-11-30:** Fancy graphics as bright as Off (walls lit as the game's); water and glass no longer over the hand.
  Test: `test_fancy_light_and_hand_pass`.

- **2026-11-30:** Round 55: heads turned as the game's, caves for the player watched, mobs and players lit by where
  they are, watching through a player limited to the server's render distance, panels see-through while playing.
  Test: `test_heads_caves_light_view_distance`.

- **2026-11-30:** Gap audit 2 (Fable). Round 54: falling rain and snow, the fogs of lava, powder snow, blindness and
  darkness, night vision, the hand rising with the attack cooldown. Test: `test_weather_fogs_night_vision`.

- **2026-11-30:** Round 53: the first-person view's angle from Speed and Slowness, rabbits' hop dust, the chat open
  in bed. Test: `test_fov_rabbit_dust_bed_chat`.

- **2026-11-30:** Skins: arms follow the picture (a skin drawn for wide arms gets them even when the account says
  slim); the first-person arm now matches. Test: `test_skins_follow_the_picture`.

- **2026-11-30:** Round 52: glowing eyes (spiders, endermen, phantoms, breezes, active creakings), the creaking's
  flinch and crumbling, armadillos peeking. Recordings read again (`EXACT_SUFFIX` 47). Test:
  `test_creaking_states_and_eyes`.

- **2026-11-30:** Round 51: mounts' hearts and the jump bar on the HUD, end gateways' beams, nausea fading out.
  Recordings read again (`EXACT_SUFFIX` 46). Test: `test_mount_health_and_gateways`.

- **2026-11-30:** Round 50: the world border from recordings (moving, green / red), blue wither skulls, the portal's
  and nausea's wobble. Recordings read again (`EXACT_SUFFIX` 45). Test: `test_world_border_from_recording`.

- **2026-11-30:** Round 49: wither skulls in flight, lingering potion and dragon's breath clouds, end crystals' beams.
  Recordings read again (`EXACT_SUFFIX` 44). Test: `test_cloud_and_crystal_beam_data`.

- **2026-11-30:** Round 48: heads in all 16 turns, dragon heads, trial spawners' particles, the conduit's wind and
  closed eye. Test: `test_heads_turns_dragon_heads_trial_spawners`.

- **2026-11-30:** Round 47: end portals and gateways (the game's starfield shader), conduits (shell; cage and eye
  when active), spawners' flames and smoke. Test: `test_end_portals_conduits_spawners`.

- **2026-11-29:** Owner: chests wrong, no coordinates, nearby pieces not ready. Chests from the game's chest model;
  the position in the panel, Go to, F3; the pieces round the view built ahead. Test: `test_chests_from_chest_model`.

- **2026-11-29:** Owner: the white and blue squares on the grass. They were beds: now drawn with the game's bed
  model (or its exact faces from older versions' bed pictures), and bed halves no longer reappear where a bed was
  only put down after the moment shown. Tests: `test_beds_any_version`, `test_moment_two_part_blocks`.

- **2026-11-29:** One texture atlas shared by all the pieces of a backup (no atlas built for each piece: smoother
  loading, a fraction of the graphics memory).

- **2026-11-27:** Owner: any imported world should run without gaps. Hardcore worlds (hearts, the "Game Over!"
  death screen) and world borders (the forcefield wall) from each backup's own settings. Tests:
  `test_world_settings`.

- **2026-11-26:** Owner: "Keep going". Parity round 46: star and creeper fireworks, evoker fangs, shulker bullets
  and llama spit with their models. Tests: fangs' search line.

- **2026-11-26:** Owner: "Keep going". Parity round 45: durability bars, absorption hearts, the mob turning in
  spawners, the nether portal's overlay. Tests: `test_item_wear`; the hotbar test with wear.

- **2026-11-26:** Owner: Relive should pause and go back and on like a video. Video controls for memories (bar and
  keys). The game's own lettering as a font for its text on screen (`mcsm/mcfont.py`, `/gamefont.ttf`). Tests:
  `test_game_font`.

- **2026-11-26:** Owner: "signboards are wierd". Sign text drawn with the game's own font picture at the game's
  size (a "Minecraft" font installed on the PC drew it in big capitals before).

- **2026-11-26:** Owner: the sky was missing (Graphics Off, dark theme). The Overworld's sky, sun, moon and stars
  are drawn in every graphics mode, whatever the page's theme.

- **2026-11-26:** Owner: "Keep going". Parity round 44: bats resting, rabbits hopping, copper golems walking and
  working chests, nautiluses swimming, creakings, idle animations; fixed hearts appearing round mobs that attacked
  or shook themselves. Tests: bats' and copper golems' data in `test_armadillo_sniffer_parrot_data`.

- **2026-11-26:** Owner: "Keep going". Parity round 43: the game's keyframed mob animations read from the jar
  (`mcsm/mobanims.py`, `/api/mobanims`) and played for sniffers, armadillos, camels, breezes, wardens, frogs and
  bats. Tests: `test_mob_animations_from_the_jar`.

- **2026-11-26:** Owner: "Do the leftovers". Parity round 42: parrots on shoulders and in their own colours,
  armadillos rolling up (and no longer a ball drawn through each one), sniffers' moves, horses' hind legs rearing.
  Tests: `test_armadillo_sniffer_parrot_data`, shoulders in the exact-playback test.

- **2026-11-26:** Owner: "Keep going". Parity round 41 (backlog 0zh, the audit's last batch): the game's own
  stars, the End sky, guardian beams, the iron golem's poppy. Tests: guardian targets in the exact-playback test.

- **2026-11-26:** Owner: "continue" (speed). Pieces' meshes built in background workers, moving textures uploaded
  square by square instead of whole atlases every tick, pieces asked for 3 at a time and built by the server in
  worker processes (5x the throughput). Tests: `test_pieces_built_in_processes`.

- **2026-11-25:** Owner: "the fps is not great and the building generating is slow". Real blocks' meshes built
  about 3.5x faster (same output); a frame timer for finding slow steps. Next: building in a worker (paused).

- **2026-11-25:** Owner: "Keep going". Parity round 40 (backlog 0zh): sprint dust, eating crumbs, critical-hit stars,
  the death screen, the bed's darkness, advancement toasts. Tests: `test_advancements_from_the_jar`, crits in the
  exact-playback test.

- **2026-11-25:** Owner: "Keep going". Parity round 39 (backlog 0zh): enchanting table and lectern books, bells
  swinging when rung (bell rings were misread as chests opening), beacon beams with their glass colours, banners
  swaying. Tests: `test_block_entities`.

- **2026-11-25:** Owner: "Keep going". Parity round 38 (backlog 0zh): lightning bolts and the sky flash, firework
  bursts in their colours, fishing lines, end crystals. Tests: `test_firework_component`.

- **2026-11-25:** Owner: "Keep going". Parity round 37 (backlog 0zh): elytra flight as the game poses it (pitch,
  bank, spread wings), the riptide spin, swimming along the look, the glowing outline.

- **2026-11-25:** Owner: "Keep going". Parity round 36 (backlog 0zh): slimes and magma cubes squashing, bees' and
  phantoms' wings, shulkers (facing, colour, peeking). Tests: `test_mob_anim`.

- **2026-11-25:** Owner: "Keep going". Parity round 35 (backlog 0zh): mobs' own moves (creepers, endermen, iron
  golems, wolves, horses, ghasts) from their recorded data and events. Tests: `test_mob_anim`.

- **2026-11-25:** Owner: "Keep going". Parity round 34 (backlog 0zh): the HUD while reliving: effect icons, the hearts'
  kinds, blink, shake and hop, air bubbles, the item's name, the experience bar when recorded; effects read from the
  game (`mcsm/effects.py`). Tests: `test_effects_from_the_jar`.

- **2026-11-25:** Owner: "Keep going". Parity round 33 (backlog 0zh): through their eyes, the view's angle (sprint,
  bow, water), the hurt and death roll, and the game's screen overlays (fire, water, pumpkin, frost, vignette). Fixed
  round 32's grey blocks (only moving textures were drawn).

- **2026-11-25:** Owner: "Keep going". Parity round 32 (backlog 0zh): moving block textures (the game's animation
  timing) and the game's clouds; a fix for grey blocks when many pieces load their textures at once.

- **2026-11-25:** Owner: "Keep going", "how much batch is left now". Parity round 31 (backlog 0zh): the off hand in
  first person (its item mirrored by its own values, swings, a raised shield, one-handed maps). A gap audit (Fable)
  lists what still differs, in 0zh, for the next batches. Tests: `test_held_item_models`.

- **2026-11-25:** Owner: "Keep going". Parity round 30 (backlog 0zh): the shield as the game's model; items held the
  game's way while used (shield raised, trident drawn back); spears' in-hand picture; sheep eating grass; mob layers
  following the body's pose; glow squids' particles. Tests: `test_held_item_models`, `test_text_components`.

- **2026-11-25:** Owner: "Keep going". Parity round 29 (backlog 0zh): tridents and spyglasses as their 3D models (held
  and thrown); first-person bow, crossbow and trident poses and the spyglass scope; villagers' hats layered as the
  game does; bees' looks and nectar; the jukebox's "Now Playing". Tests: `test_held_item_models`.

- **2026-11-25:** Owner: "Keep going", then "add a dev tool so i can search by anything that happens by text also".
  Parity round 28 (backlog 0zh): boss bars from the recordings; angry wolves; view bobbing, the hand's lag, the
  equip rise and eating in first person; the bare arm the right way up. Dev mode: search everything that happened
  (logs, recordings, Ledger) by text. Tests: `test_boss_bars`, `test_search`.

- **2026-11-25:** Owner: "Keep going". Parity round 27 (backlog 0zh): the action bar, titles and server messages from
  the recordings on the reliving player's screen; mobs' particles (death poofs, hearts, villagers, blazes, endermen);
  the nether's ash and spores. Protocol tables: text packets for 1.21.10 to 26.3. Tests: `test_text_components`.

- **2026-11-25:** Owner: "Keep going", "make sure to document everything". Parity round 26 (backlog 0zh): potion swirls
  round players and mobs from the recorded effect particles; the "Still different" list brought up to date. Tests:
  `test_effect_particles_in_entity_data`.

- **2026-11-25:** Owner: particles never recorded can still be made up. Parity round 25 (backlog 0zh): the particles a
  player's own game makes up from the blocks round it (torches, candles, campfires, furnaces, fire, lava, drips,
  portals, end rods, falling leaves, rain splashes). Tests: `test_particle_sources`.

- **2026-11-25:** Owner: "Keep going". Parity round 24 (backlog 0zh): the hand and held item in Relive's eyes view as
  the game draws them (and a held map's picture); the enchantment glint masked to the item's own shape.

- **2026-11-25:** Owner: "Keep going". Parity round 23 (backlog 0zh): framed maps as they were at the time, from the
  recordings' map updates. Tests: `test_map_updates`.

- **2026-11-25:** Owner: "Keep going". Parity round 22 (backlog 0zh): a count of every packet in 30 recordings;
  particles the server sent (fishing, sweeps, damage hearts, block dust...) drawn as the game does.

- **2026-11-25:** Owner: "Keep going". Parity round 21 (backlog 0zh): spectators shown as the game shows them, and
  players and mobs at their size from the scale attribute. Tests: `test_game_modes_and_scale`.

- **2026-11-25:** Owner: "Keep going". Parity round 20 (backlog 0zh): the enchantment glint on enchanted armour and
  items, and armour trims in their pattern and material. Tests: `test_item_glint_and_trim`.

- **2026-11-25:** Owner: "keep going". Parity round 19 (backlog 0zh): items and orbs flying into whoever picks them
  up, experience orbs, falling blocks, lit TNT, totems of undying.

- **2026-11-25:** Owner: "Do pushed blocks too". Parity round 18 (backlog 0zh): blocks pushed or pulled by pistons
  slide with the head; the live block changes now carry each block's name.

- **2026-11-25:** Owner: "Yes, next batch"; "how many batches left". Parity round 17 (backlog 0zh): boats placed and
  turned as the game does (they were too high and sideways), paddles rowing. The parity list is done apart from
  pushed blocks sliding and particles the recordings don't keep.

- **2026-11-25:** Owner: "Yes, next batch". Parity round 16 (backlog 0zh): copper golems in their copper's age with
  glowing eyes, and copper golem statues in their poses.

- **2026-11-25:** Owner: "Yes, next batch". Parity round 15 (backlog 0zh): saddles, horse armour, llama carpets,
  wolf armour and happy ghast harnesses; pistons pushing out and back.

- **2026-11-25:** Owner: "Yes, next batch"; "let me know if i need to enable any of these" (ServerReplay config).
  Parity round 14 (backlog 0zh): the particles of level events the recordings keep (composters, bone meal, potions,
  smoke, wax). No ServerReplay setting needs changing.

- **2026-11-25:** Owner: "Yes, next batch". Parity round 13 (backlog 0zh): mining cracks and blocks breaking into
  bits, from the recordings.

- **2026-11-25:** Owner: "Yes, next batch". Parity round 12 (backlog 0zh): players' capes from their recordings,
  invisible players and mobs, the game's fire on burning ones.

- **2026-11-25:** Owner: "go". Parity round 11 (backlog 0zh): paintings and item frames as the recordings saw them
  (put up, taken down, changed), over the backup's. Tests: `test_frame_item_in_entity_data`.

- **2026-11-24:** Owner: "Yes, next batch". Parity round 10 (backlog 0zh): leads drawn from the recordings, and sign
  text written during a recording. Tests: `test_sign_written_packet`.

- **2026-11-24:** Owner: "Yes, next batch". Parity round 9 (backlog 0zh): shulker boxes opening, paintings and item
  frames with their items from the backups. Tests: `test_hanging`.

- **2026-11-24:** Owner: "Yes, next batch". Parity round 8 (backlog 0zh): chests open and shut as recorded, with the
  game's chest model and lid easing.

- **2026-11-24:** Owner: "Yes, next batch". Parity round 7 (backlog 0zh): darkness where a light block was taken
  away, sitting cats and wolves, player heads in their owner's skin. Tests: `test_removed_light_goes_dark`,
  `test_head_skin_hash`.

- **2026-11-24:** Owner: "Yes, next batch". Parity round 6 (backlog 0zh): sign text from the backups, signs shaped as
  the game's, collars on tamed cats and wolves and the tamed wolf's look. Tests: `test_sign_text`,
  `test_tamed_collars`.

- **2026-11-24:** Owner: "continue". Parity round 5 (backlog 0zh): the game's smooth lighting per face corner, and
  light from torches and other light blocks placed after the backup (recordings, Ledger), spread as the game does.
  Tests: `test_placed_light_and_smooth_corners`.

- **2026-11-24:** Owner: "Yes, next batch". Parity round 4 (backlog 0zh): mob variants from the recording's own
  registries (cats, wolves, cows, pigs, chickens, frogs; cold/warm models), villagers' outfits, jobs and level
  badges, armour stands with their poses, the game's arrow model in flight and stuck in the ground, arrows stuck in
  players. Tests: `test_mob_variants_villagers_stands`.

- **2026-11-24:** Owner: "Yes, next batch". Parity round 3 (backlog 0zh): mobs' looks from the recordings (babies
  with the game's baby models, sheep wool and shearing, horse coat and markings, slime size, name tags), the game's
  death animation, arm poses per item, the body turning after the head, moon phases. Tests: `test_mob_details`.

- **2026-11-24:** Owner: "bow model is backwards and not drawn, just copy the flashback recordings, sent some sub
  agents and find a few random clips and fix everything you can find", "rendering of water physics is not fully
  finished, glass panes show glitching, indoor lighting is poor". Parity round 2 (see backlog 0zh): held items by
  the game's display transforms (Fable's review), bow pulling, water shapes (`blockmesh.VERSION` 9), translucent
  glass, the game's light map, 26.3 swings, named mobs' data, eggs aren't deaths, mob head turns, illager arms,
  shield textures for 26.x and a shield icon (`EXACT_SUFFIX` `.exact11`). Tests: `test_water_shape`,
  `test_entity_data_reads_past_a_name`.

- **2026-11-24:** Owner: "sheild arent rendered properly, neither are spyglasses ... its supposed to be 3d check
  everything, when vegitogod throws eggs, it doesnt show up"; "dropped items should be 3d models". Held items are
  extruded from their pictures like the game's item models (front, back and an edge per border pixel); dropped
  items are small blocks or the same solids; the shield faces forward on the forearm. Thrown things: projectiles
  were skipped; they're now followed every tick and their launch speed read (`paths.lp_vec3`, the 1.21.9+ compact
  vector: eggs and pearls 1.5 blocks a tick, full bow arrows 3.0) and flown with the game's gravity and drag
  (`EXACT_SUFFIX` `.exact10`).

- **2026-11-24:** Owner: "you should be able to press a single button in the history tab to the exact recording in
  that time automatically". **Watch in Flashback** (`/api/flashback/watch`, `HistoryMap.watch_in_flashback`): the
  followed (or nearest) player's recording covering T, trimmed to a minute before and two after, marker and scene at
  T, into its version's Flashback, then that Prism instance is started; progress on the status line. Flashback can't
  be asked to open a replay from outside, so choosing it in Flashback's list stays a click.

- **2026-11-24:** Owner: "are explosion not accurate ... is this due to the serverreplay optmising such packets"; "in
  the relive, try to show the ui just like how minecraft does it. also that hot bar seems to burn over ever ui of ours";
  "add an option to hide our own ui and take pictures". Explosions: the recordings have no explosion packets
  (`optimize_explosion_packets: true`), so blasts come from Ledger (`ledger.explosions`, `/api/explosions`: one
  cause's breaks within a second and 8 blocks; 14 Nov 23:04:04 creeper, 74 blocks) drawn as a flash (over the
  blocks round it), light and smoke, with a shake in Relive. Relive HUD from the game's `gui/sprites/hud` pictures
  (GUI scale 2). The spectate hotbar now sits under the panels. F1 hides the UI, F2 saves a PNG
  (`preserveDrawingBuffer`). The FPS counter moved out of the panel (it was held there by the panel's blur).

- **2026-11-24:** Owner: "a glitching effect on the textures"; "show a loading bar when recreating a relive moment";
  "the view from a player in a relive should always be the actuall blocks"; "when pressing play a moment it should
  automatically select whatever player its about". Block textures get mipmaps (nearest within a level, linear
  between) and anisotropic filtering; the atlas is a power-of-two number of cells a row so every level stays inside
  each cell. Relive: a loading bar (recording read, then the 3 x 3 pieces round the player; at most 2 minutes), 5 x 5
  pieces round the player loaded first, the loading grid off, and a distance haze (at most 110-230 blocks) so only
  real blocks show. Play on a moment spectates its player (`momentPlayer`: named first in the title, else the
  recording's). Checked in the browser: a 3-recording first read shows its progress; MEZTKING's memory opens on the
  pink cherry trees Flashback showed.

- **2026-11-24:** Owner, after comparing with Flashback: "you should be able to fine drag on the graph"; "show a
  loading bar so i know how long is left for exporting"; "it made 5 parts, how am i supposed to access these. make it
  easy to access ... name them ... combine with another replay"; "add an option to open in flashback"; "i planted
  these by hand so there actually the pink trees"; the time of day. Done: cherry, azalea and pale oak leaves keep
  their own colours (only oak, jungle, acacia, dark oak leaves and vines take the biome's; `blockmesh.VERSION` 7).
  Fine scrubbing (Shift/Ctrl-drag 20x slower; , and . one tick). Highlights export: in the background with a progress
  bar (`/api/highlights/export/job`); copies keep only the 5-minute parts around their highlights and the chunk
  cache files those parts read (`flashback.write_replay_copy(trim=...)`; 424 MB -> 67 MB, 45 s -> 10 s on
  vegitogod22's 2-hour recording), named "<highlight> – <player>", listed with **Open Flashback**
  (`/api/flashback/open`: `prismlauncher --launch <instance>`). Combining is Flashback's own (documented).
  Time of day: checked against the recording: the 26.1 overworld clock (id 0 in the recording's `world_clock`
  registry, continuing the 1.21.11 day time) and the game's `day` timeline (0 = wake-up/sunrise) give morning at
  19:22 UTC on 24 May, just after a sleep; Flashback showed night there. Not explained yet (owner: admins use /day
  and the like, which the viewer follows as sent).

- **2026-11-24:** Owner: "Yes, shields too"; "im not sure if the tree rendering here is the right colour. also add an
  fps cap adjustable etc and othe rendering settings while in history". Shields' and banners' looks in item stacks
  (`base_color`, `banner_patterns` named from the recording's own `banner_pattern` registry; `paths.registry_names`,
  shared with the biome names; `EXACT_SUFFIX` `.exact9`): patterned shields, small flags held, banners on heads. The
  trees: the spot is badlands, whose foliage colour (9E814D) is orange-brown in the game too; Fancy's filmic tone
  mapping made it stronger, so Colours is now a setting, "As in the game" by default. **Rendering** settings: FPS cap
  (checked: 29 fps at a cap of 30, 144 uncapped), FPS counter, resolution, block distance, field of view, haze
  distance, colours, shadows, mobs, light glow.

- **2026-11-24:** Banners with their patterns (owner: "can we get banners to work throughout"): `mcsm/banners.py`
  reads every banner block entity of a real-block piece (1.20.5+ `patterns`, or the older `Patterns` codes) with its
  block (base colour, wall facing or standing rotation); `/api/banners/<layer>/<dim>/<tx>/<tz>`. The page paints each
  flag from `entity/banner/<pattern>.png` tinted with the dye colours and hangs it at its exact angle (16 steps); the
  block builder now draws only the pole and bar (`blockmesh.VERSION` 6). On the 20 Nov backup: 34 at Vakirath's base,
  ominous banners at outposts. Not yet: patterns on shields and on banners held or worn.

- **2026-11-24:** Owner: "when a player opens a chest or furnace etc in the relive moment it should show what they
  were seeing exactly"; "prioritze generating aruond the player when reliving"; "underwater seems empty and players
  holding some blocks are 2d / flat". Containers: `mcsm/containers.py` (the backup's block entity + Ledger's item
  moves up to T; double chests; `/api/container`, `/api/containeruse`), chest openings from the recordings
  (`block_event` -> `"ce"`), a game-like container screen. Relive loads the player's pieces first. Under water:
  water no longer stops what can be seen (and the search starts down every water column), so sea floors are drawn
  (`blockmesh.VERSION` 5). Held blocks as small 3D blocks and shields as shields (`Look.item_icon`,
  `/api/itemicon`). Health and food from the recordings (`set_health` -> `"hp"`). `EXACT_SUFFIX` `.exact8`;
  `block_event` and `set_health` added to the bundled packet tables. A parity check against a recording
  (backlog 0zh).

- **2026-11-24:** Maps in the history viewer (owner: "yes show the map art in the viewer"): `mcsm/mapart.py` reads
  a backup's maps (`data/minecraft/maps/<id>.dat` or `data/map_<id>.dat`), colours them with the game's map colours
  (read from `MapColor`'s static initialiser in the installed 26.x jar: 62 colours x 4 shades) and finds maps in
  item frames in every entities region (26.x components or the older tag). `/api/maps/<layer>` (worked out in the
  background, kept per backup), `/maptex/<layer>/<id>.png`. The page draws framed maps on their walls where real
  blocks are shown, and a **Maps** gallery (walls put together as they hang; every map). On the 8 June backup: 203
  maps, 39 framed in 4 walls; on 20 Nov: 456 maps, 192 framed. There are no locked maps, so "map art" can't be told
  apart from explored maps: all are shown.

- **2026-11-24:** Relive, after the owner's first look ("how to switch perspective in memory ... camera angle is a
  bit off aswell as some inventory items and even what hes holding ... play more like a video then a
  reconstruction"; "make the memory effect fade after a few seconds"): a camera rig that smooths the eyes and look
  and places the camera by distance and angle (it swings round, never through the player); **V** / **F5** views
  (eyes, over the shoulder, facing); the camera stops at walls (a ray through the real blocks); the memory look
  fades between 3 and 6 s and comes back for the end; Relive waits until the blocks around the player are loaded;
  no loading grid in a memory; caves only with the free camera (a player under a tree was taken as underground).
  Held item = the selected hotbar slot when the hotbar is recorded. Item icons from the game's item models
  (`Look.item_texture`, `/itemtex/<layer>/<item>.png`). A moment piece that fails is asked again after 20 s and
  shows the backup's blocks meanwhile (it used to stay missing).

- **2026-11-24:** Relive a moment as a memory (owner: "replay the moment as if you were there again like a memory
  scene"); the build-in effect for real blocks and the loading grid (owner: "make the loading of terrain very cool
  instead of showing polygons, maybe like a vertices matrix"); inventory and hotbar (owner: "would it be possible to
  see what anyone has in their inventory/hotbar"): the recorded player's hotbar exactly from the recordings, the rest
  and the ender chest from the backups (`/api/inventory`). Parity: mobs' held items and armour, elytra. Fix: thin
  light lines between blocks (owner: "there is a white line between blocks"): antialiasing sampled just outside each
  face's texture in the atlas; the lookup is now clamped to the face's own cell.

- **2026-11-24:** Owner's three viewer issues: (1) "terrain underground is not generated": caves now load when
  the free camera goes under the ground (`blockmesh.build(slab=...)`, `world3d.cave_tile`,
  `/api/cavetile/<layer>/<dim>/<tx>/<tz>/<band>`, 3 x 3 pieces in 32-block bands, cave light 6); (2) "water is
  bright blue": Fancy water is a little deeper, with less sky reflection; (3) "players keep running in same
  position when paused": figures stand still when the time doesn't move.

- **2026-11-24:** Go to a day and time in the history viewer (owner: "you should be able to search by day and
  exact time etc"): a **Go to** box with flexible dates (day first, month names, ISO, a time alone, today,
  yesterday), a calendar picker, a day alone jumps to its first activity, and places (x y z).

- **2026-11-23:** Activity heatmap from the Ledger log (`ledger.heat`, `/api/heatmap`): where players built,
  mined, fought or used chests, by day, week, month or all.

- **2026-11-23:** Griefing and accident finder from the Ledger log (`ledger.find_incidents`): placed blocks lost to
  explosions, fire, lava or another player, as moments and a year-in-review **Disasters** card.

- **2026-11-23:** Who built what, from the Ledger log: builds per player (`ledger.find_builds`), building moments
  with exact builders and blocks, year-in-review **Biggest builds** and **Builds** cards.

- **2026-11-23:** Blocks at any moment from the server's Ledger log (`mcsm/ledger.py`): the backup with the
  logged changes undone or replayed, wherever no recording had the chunks; live changes include Ledger's.

- **2026-11-23:** Water in Fancy/Ultra no longer washed out (it took the lit blocks' brightness match and too
  much sky). Backlog: 0zd Ledger (2.1 million logged actions found in the backups), 0ze one combined
  recording; a "Ready for the owner to test" list.

- **2026-11-23:** Fixed a flaky library test on CI: test archives were stamped with the time they
  were built, so two test servers built a moment apart differed. They now use a fixed time.

- **2026-11-23:** Year in review v2: each card saved as a 1080 x 1350 picture; pages exported as one file
  (only that player's year, no chat quotes, deaths optional).

- **2026-11-23:** Year in review v1: the server's year and each player's as cards (`mcsm/review.py`,
  `/review`), statistics compared between backups, a **Year in review** button in the history viewer.

- **2026-11-23:** Year-in-review design written (backlog 0w, reviewed with Fable): cards, boundaries,
  privacy, build order and open questions.

- **2026-11-23:** Chat bubbles over players in the history viewer (parity step 8), switch **Chat** in Show.

- **2026-11-23:** Dropped items in exact playback (parity step 7): item icons from the recordings' entity
  data; entities vanish when removed (`"gone"`).

- **2026-11-23:** Live block changes in exact playback: changed chunks rebuilt on their own between the 30 s
  moment steps; `/api/momentchanges`, `/api/momentchunk`; faster moment reads.

- **2026-11-23:** Blocks as they were at the moment (parity step 6, first version): `mcsm/moment.py` decodes
  Flashback's chunk caches and block changes; protocol tables carry block states (`TABLE_VERSION` 3);
  moment tiles near you during exact playback; switch **As at that moment**.

- **2026-11-23:** Textured mobs (parity step 5): `mcsm/mobmodels.py` reads every mob model from the installed
  game's own code; `/api/mobmodels`, `/mobtex/`; animated models in exact playback, boxes as the fallback.

- **2026-11-23:** Held items and armour in exact playback (parity step 4): `set_equipment` decoding,
  per-version item and component lists in the protocol tables, armour shells and held icons on the figures.

- **2026-11-23:** Riding in exact playback (parity step 3): sitting players in boats, on horses and on the sit
  datapack's seats; states known from any time before; `paths.EXACT_SUFFIX`.

- **2026-11-23:** Graphics Off / Fancy / Ultra in the history viewer (0zc): shadows, sky, haze, glow, water,
  film colour; `map3d.setGraphics` / `applyGraphics`.

- **2026-11-23:** Plan in the viewer, render in Flashback.
  - `mcsm/shot.py`: picks the recording, converts real time to ticks through the world clock (pauses included),
    and writes a copy with camera keyframes (eye minus 1.62), the export range and a marker.
  - `/api/shot/check` and `/api/shot/send`, and the Shot panel (K, preview, recording choice).
  - Prepare ahead: `/api/prepare/estimate`, `start` and `cancel`; recordings read in full, three at a time,
    then real blocks along player paths; estimates measured on the owner's library.
  - `BuildWorld.tile_ready`.
  - `docs/WORKFLOW.md`.
  - Backlog 0zc (shader-like looks).

- **2026-11-23:** Viewer parity, steps 1 and 2 (Fable's plan).
  - Pose, hand use, hurt, death and burning for players and mobs.
  - The recording's time of day (both formats) and weather drive the light, with rain around the camera.
  - New packet ids in `protocols.json`: hurt_animation, damage_event, game_event.
  - The `exact3` cache.
  - Recordings for exact playback are read in the background (three at a time); the API returns `pending` and
    keeps the last 12 in memory.

- **2026-11-23:** History viewer, after the owner's test at spawn on 24 May.
  - New: Show panel, free camera, spectate (first person / behind), dev mode (`/api/blockat`, view links).
  - Exact playback now glides between recorded positions (no snapping on steps) and takes leg speed from the
    recording.
  - The game's sneaking pose.
  - Chest lids and bottoms use the right texture regions; double chests use the game's `_left` / `_right`
    textures (`blockmesh` v4).
  - Packet ids of 128 and up are read correctly.
  - Backlog 0za and 0zb added.

- **2026-11-23:** Poses, arm swings and mobs in exact playback (0z step 3).
  - `mcsm/protocol.py` and `assets/protocols.json`, generated from the game's reports on the owner's PC.
  - `paths.decode_entities(extras=...)`.
  - `/api/exact` returns flags, swings and mobs.
  - The page shows poses, swings and mob boxes; the player ring stays on the ground.

- **2026-11-23:** Exact playback (0z steps 1-2, Fable's design).
  - The world clock in every recording (`paths` `CACHE_VERSION` 3: rows keep their tick and the file ends with
    the clock; all paths are decoded again once, about 15 minutes for the owner's 2,446 recordings).
  - `world_offsets`.
  - Exact rows per recording and `/api/exact`.
  - The page plays them zoomed in at 1x and 10x, with body, head and look.

- **2026-11-23:** Real blocks rebuilt after the owner's screenshots (gaps, flat lighting, box players, empty
  interiors).
  - `blockmesh` v2:
    - reads block states and light;
    - follows open space from the sky to find every visible block;
    - turns every model element into quads with variant and element rotations, and multipart;
    - adds stand-ins for chests, beds, signs, banners and shulker boxes;
    - stores sky and block light plus corner shading per face, in 12-byte records.
  - The page lights blocks with Minecraft's light curve; the new Light panel sets time of day, brightness, torch
    light, exposure, sun shading and soft shadows.
  - Players are skinned figures that walk.
  - Real-block pieces now also load around every player.
  - Biome finds added as moments.
  - Players' skins as recorded, after the owner said "please use whatever the recording had": `skins.timeline`
    reads the profile textures from each recording's first 256 KB (2,446 recordings in about 3 s, then cached);
    at a time T the figure wears the skin from the player's last recording before T.
  - Players' real skins from Mojang, after the owner said "Yes, real skins": `mcsm/skins.py`, kept in
    `%LOCALAPPDATA%\mcsm\skins`, refreshed weekly, with slim arms, the outer layer and old 64x32 skins handled,
    and a *Real skins* switch.
  - A death that outweighs a celebration makes the moment neutral.
  - On the owner's world: a 128 x 128 piece builds in about 1.1 s, about 77,000 faces.
  - Then, blockmesh v3:
    - biome colours: biome palettes read from the chunks; colours from the jar's biome files and colour maps, with
      a stdlib PNG reader; blended over 3 x 3 biome cells; per face as RGB565 in a 14-byte record; grass block
      sides tint only the overlay;
    - water in waterlogged blocks;
    - uvlock;
    - double chests joined;
    - skulls, heads and decorated pots.

- **2026-11-23:** Owner's PC set up (not code): Prism instances "Flashback 1.21.5" and "Flashback 1.21.10" created
  (Fabric loader 0.20.1, Prism picks Java), and Flashback + Fabric API added to them and to "Flashback 26.2"
  (Flashback 0.39.10 / 0.39.10 / 0.43.6 from Modrinth, sha512 checked). Each counts for `version_targets` once it
  has its Flashback jar: `flashback_folders` now also counts an instance whose `mods` has `Flashback-*.jar` (Flashback
  makes its `flashback` folder only on the first recording), so every version on the band has a Flashback.

- **2026-11-23:** History timeline: Minecraft version band (0y), click to filter moments by version.

- **2026-11-23:** Celebrations and sad moments (0x): `mcsm/moods.py`, moments' `mood` and `tags`, per-backup statistics
  extended (dragons, withers, diamonds, trades, enchanting, fish, breeding, raids, player kills, sleep, damage, time
  since death, totems, elytra; `loadcache` version 2 so saved loads are read again), history filter/badges.

- **2026-11-23:** History viewer: **real blocks close up** (owner: "render a real world texture behaviour lighting etc
  … so it doesnt look like a rough sample always at least for the history"): `world3d.block_tile` builds 128 x 128-block
  pieces of the backup shown (`blockmesh.build(only=...)` reads the chunks around a piece so pieces fit), cached on
  disk; the page loads them around the camera target (up to 2 pieces out, nearest first), lit (Lambert, normals; shared
  `map3d.blockMeshes`/`buildAtlas`), and cuts the smooth map away under them (a shader clip list). Versions (Fable's
  review, owner: "the history should be separated by version"): exports were already per version (each recording to the
  Flashback of its version); the History tab's status line and the export button/confirm now list it per version
  (`flashback.version_targets`); real blocks use each backup's own version (client jar, `/blocktex/<layer>/`) and say when
  that version's game isn't installed; `--flashback-dir` warns that it overrides the per-version choice. On the
  owner's library: backups 1.21.5 to 26.3, Flashbacks for 1.21.11, 26.1.2, 26.3.

- **2026-11-23:** Add-on stage 1, app side (owner: "Stage 1", then "for now i want to be able to edit and fully finish
  off what i have stored so far": the in-Flashback panel is postponed; Flashback Extras exists, an "ultra" add-on is
  for later): `mcsm/editbackup.py` versioned backups of every Flashback edit (at app start, before the app writes an
  edit; last 30 + one a day; restore saves the current first), "Earlier versions of this edit…" in the edit picker,
  `mcsm flashback-edits`; `flashback.registry`/`register_copy`/`register_existing` (app copies, also by file name as
  Flashback drops the app's mark when a recording is renamed); `mcsm/fbpanel.py` (per-recording events file for the
  future panel, not used yet). On the owner's PC: 32 edits saved, 13 copies registered, no originals.

- **2026-11-23:** Checked the owner's report "Thank you for playing … its in both meeting room recordings": the text
  is not in either original (library or Flashback copy, searched byte for byte); only in the app's "(text)" copy,
  made 22 Nov 08:57 and not remade since (so it doesn't have the new letter-drop title yet). Backlog 0q: native
  add-on design by Fable, with the licence finding (Flashback is All Rights Reserved: no fork).

- **2026-11-23:** "Open a Flashback edit": recordings not in that Flashback's replays folder are marked "not in
  Flashback" (by recording id, `flashback.replay_ids`), and right-click → "Put the recording back in Flashback" copies
  them there (`flashback.put_back`: checked zip and id, a different recording with the same name gets " (2)", the
  original stays). Owner: "Yes, add it".

- **2026-11-23:** Owner: "wheres my original edits". Their edits were intact in Flashback 26.1.2's editor_states,
  but the recordings were only in the library, so Flashback didn't list them. Copied (owner: "Yes, copy them") the
  four with camera keyframes back into its replays folder (Meeting Room 2026-05-24--18-49-45, Fishinand chasing
  2026-05-24--19-45-40, the welcome intro 2026-06-06--19-55-14, D_HumanCrafter 2026-05-24--15-25-52; ~1.5 GB),
  checked (size, zip, uuid = edit). Library copies unchanged. Idea: a right-click "Put the recording back in
  Flashback" in the edit picker.

- **2026-11-23:** Copies get a findable name in Flashback's list (owner: "i cant find the meeting room recording in
  flashback"): a recording that never got a name was listed as "Unnamed (text)"; now `flashback.copy_name` uses the
  recording's file name (its date) and, for text copies, the scene's name: "Meeting Room – 2026-05-24--18-49-45 (text)".

- **2026-11-23:** "Install the Flashback link" window: instances older than Minecraft 26.1 are shown greyed out
  (the mod needs 26.1+; the owner's list offered 1.21.11 first), and each says if the mod is installed already
  (and which version); the first one still needing it is chosen.

- **2026-11-23:** Pages in their own window (owner: "or is it better as a stand alone app"; answer: keep the web
  pages, open them in an app window): `mcsm/appwindow.py` uses Edge/Chrome `--app` with a separate profile, or
  Firefox (the owner's browser; no Edge on their PC) with a separate profile whose userChrome.css hides tabs and
  toolbars; setting `app_window` (Videos tab checkbox); falls back to the default browser. Tried on the owner's PC:
  the window opens without tabs or toolbars; Firefox shows its terms-of-use screen once for the new profile
  (left to the owner to accept; the app doesn't bypass it).

- **2026-11-23:** Owner (after trying the title animations in Flashback: "its working"): "automatically line up
  texts with keyframes", "a zoom in for the keyframes tab", "no option for music such as volume adjuster,
  equaliser". Editor: texts snap to keyframes/beats/playhead/other texts and move with the keyframe they sit on
  (`start_key`/`end_key`), "Fit to this camera move"; timeline zoom (scroll, Shift+scroll, − Fit +, follows the
  playhead); song: stops at, volume to 2x, fade in/out, bass/middle/treble, even loudness (loudnorm), game sound
  level in the made video; previewed with Web Audio, baked into Flashback's song copy (`videomusic.song_filters`).

- **2026-11-23:** Title animations (0v step 2): letters one by one (typewriter, fading, popping, dropping in), bounce,
  flip up, shake, ways of leaving (fade, shrink, fall, rise), colour gradient, glow halo; in the world, the editor
  preview and on the video; saved with default looks too.

- **2026-11-23:** Ctrl + mouse wheel over a slider or number box moves it one step (Ctrl+Shift: ten) in the
  editor and the history viewer (owner: "make it work with the scroll if you hold control … fine tuning them is a
  pain").

- **2026-11-23:** Transitions when joining videos (0v step 1, owner: "Join transitions first"): 13 transitions per
  cut with ffmpeg `xfade` (sound cross-fades, lengths capped to the clips), the app's **Join videos…** window
  (order Up/Down, every cut or each cut, length, song from any second), CLI `--transition`, `--transitions`,
  `--transition-length`. Backlog 0w: end-of-year review for everyone and for each player (owner's future plan).

- **2026-11-23:** Default looks for new texts (owner: "make some settings the default so im not changing the text
  style constantly, maybe with the option per video"): per kind of text (the four + buttons), for this video
  (in its project file) or all videos (`%LOCALAPPDATA%/mcsm/text-styles.json`); "Use on all like it"; GET/POST
  `/api/styles`. Docs say where the editor saves things.

- **2026-11-23:** Owner: "a proper loading bar so i know its working", "a cancel job option", "save state of the
  app between opening and closing unless something has changed", "right click … show the source in folders",
  "i cant find where i kept my timelapses". `mcsm/progress.py` (jobs report progress; Cancel raises
  `Cancelled`, a BaseException, at the next report or printed line, between files); the app's loading bar with
  Cancel; the library list is read in the background at start (it opened all 2,446 recordings before the
  window showed); `mcsm/loadcache.py` saves the loaded data (pickle, keyed by a fingerprint of the files loading
  reads, the options and the app version; folders only) and the app reopens the last server at start
  (owner's world: 15 s first time, 1.1 s after); the history page's loading card; right-click in "Open a
  Flashback edit" shows the recording, timeline file, replays folder and Flashback's export folder
  (`flashback.export_folder` from its own settings); Join timelapse parts opens in that export folder. Fixed:
  a worker thread read tkinter values (crashed loading), and error message boxes lost their text.

- **2026-11-22:** Changes between backups (0t step 3, owner: "Backup changes on map"; Fable reviewed):
  `mcsm/changes.py` compares each pair of consecutive backups (coarse map tiles first, then every 4 blocks; natural
  changes such as trees, water/ice, snow and the End's island ignored; areas of 250+ blocks² close together;
  man-made blocks on newly explored land), cached per pair. History viewer: Changes toggle (outlines + list,
  who was there), up to 5 change moments per interval, building moments confirmed. On the owner's library: 14
  intervals in a few minutes, 26 change moments, 86 builds confirmed.

- **2026-11-22:** The video editor's 3D map now uses `mcsm/world3d.py` too (one copy of the terrain-tile, block and
  texture code; its cache moved to `%LOCALAPPDATA%/mcsm/build-view/`), checked on the owner's "Meeting Room"
  edit (325k block faces). The editor's player boxes and "who's in view" leave out ignored players.

- **2026-11-22:** The timelapse view's "Leave out parts shorter than … s of video" (owner: "make the cutoff
  adjustable"): 0-30 s, default 2, remembered in the browser; re-plans at once (`plan_moment(min_part_s=)`,
  `min_part_s` in /api/timelapse/plan|export).

- **2026-11-22:** Timelapse follow-up (owner: "why it makes 9 timelapses", "fix it all", "look around in the world
  and show a timelapse", "ignore permanently some players"): parts under 2 s left out and the length shared out
  again; the timelapse view in the history viewer (real world in 3D, look around, preview, camera automatic /
  own views gliding / set in Flashback); `mcsm timelapse-join` + Videos tab "Join timelapse parts…" (ffmpeg, with
  music); ignored players (`mcsm ignore`, "Ignored players…", `--show-ignored`). The editor's 3D map moved to
  `assets/web/map3d.js`, shared by both pages. Fable reviewed the design.

- **2026-11-22:** Moved the owner's 11 timelapse copies (1.21.11; two builds) and their timelines out of the 26.1.2
  Flashback into `F:\Game Backup\mcsm-library\Main_world\Flashback for Minecraft 1.21.11` (owner: "Yes, move them").

- **2026-11-22:** Owner's first timelapse: the 1.21.11 copies landed in the 26.1.2 Flashback, which can't open them
  ("make it sorted by version"). Now highlights/timelapse copies only go into a Flashback of exactly the
  recording's version (`find_flashback_dir(..., exact=True)`, `flashback.export_target`), else into
  "Flashback for Minecraft <version>" next to the highlights file with instructions; world-text copies refuse with
  a clear message; moments show their version and can be filtered by it; the timelapse summary warns first.

- **2026-11-22:** Build timelapse after Fable's review: the point of view is whoever was near the build (not the
  longest file), the app's own copies and duplicate files are left out, renamed players' positions found, the plan
  reads nothing (recorded sizes), free space checked per target folder, the export runs in the background with
  progress and removes half-made copies on failure. AFK (owner: "sometimes people will go afk"): idle minutes at
  a build's start/end are cut, builds score by active time, timelapses fast-forward AFK minutes. All 120 build
  moments on the owner's library can be planned.

- **2026-11-22:** **Timelapse of a build** (Fable's design): `timelapse.plan_moment` / `export_moment` film a building
  or map-art moment from the builder's own recordings (the point of view with the most activity), with activity
  windows from the positions read from the recordings (`samples_from_tracks`), one speed across all files
  (about 3 minutes in all), the same fixed camera (map art from above), one Flashback copy per file
  "(timelapse n of N)" with one scene, and an order list. History viewer: Timelapse button (plan with size and
  free space, then export). Owner's library: D_HumanCrafter's 4 h 11 min build = 9 parts, 81x, 2:56, 1.1 GB.

- **2026-11-22:** Quiet but busy, tuned on the owner's library (1.5 M positions from 8 players, read once in ~20 min,
  then cached): "exploring" now needs ground the player had never been to (running around the base all evening
  was 239 false "searching" stretches); after Fable's review: trips away of up to 10 min don't end a build, the
  area grows with the work (whole map arts), map art judged on the usual ground level, work found once in the
  background after all positions are read, travel grouped only when near, tools left out of "mostly", stable ids.
  Result: 109 builds, 14 map arts, 50 explorations/journeys; e.g. D_HumanCrafter building 4 h 11 min (35k items).

- **2026-11-22:** **Quiet but busy** (0t, Fable's design): `activity.find_stretches` finds building, map art
  and exploring/searching/journeys from the players' paths (1-minute cells; AFK ignored); `find_moments`
  turns them into moments (players in the same area together; score 4 x log2(1 + hours) x players x points
  of view; statistics between backups: items used/placed with the main one, mined, flown). The history
  viewer recomputes the moments once the positions are read, outlines the area, plays a stretch in ~30 s in
  the story, and Keep takes the best 3 minutes. Backups now also keep items used and elytra distance.

- **2026-11-22:** Backlog 0t: quiet but busy stretches (building, map art, searching), designed by Fable.

- **2026-11-22:** Story mode after Fable's review: a running viewer for another world is replaced; ▶ Play on one
  moment/highlight plays just that with Story on; single-backup worlds aren't reloaded; no lost clicks while busy;
  clearer message while the moments are still loading; the feed's current mark clears after a moment ends.

- **2026-11-22:** **The server story** (0s): `mcsm story` and the Library tab's *Watch the server story* load
  the whole world and open the history viewer at the beginning with Story on; Play goes through the
  important moments in order (10× during a moment, a 2 s title card, a jump to the next), with ⏮ Beginning,
  ◀ Moment / Moment ▶, "Day N of M" and a "Story so far" feed. The app's `_load` can chain the viewer.

- **2026-11-22:** Moments, after Fable's review: at most 10 minutes long; PvP from the log parser's killer
  (not a name inside the text, e.g. an item); rarity among regular players (1 h+), cap 5; no "first join" on
  the logs' first day or for renamed players; the app's replay copies left out; recordings counted per
  point of view; Keep remembers the moment (no duplicates); overlaps by bisect (2.7 s → 0.04 s).

- **2026-11-22:** **Important moments** (event finder, 0r): `moments.find_moments` groups the history's
  events into moments and scores them (weights in one dict, advised by Fable); the history viewer lists
  them with filters (kind, player, with a recording, best first / by date), ▶ Play and Keep (makes a
  highlight, so the existing Flashback export applies). Owner's library: 827 moments, 272 with recordings.

- **2026-11-22:** Owner tried the real view (link 0.2): "its not great". Logged their direction in the
  backlog: a native Flashback add-on instead of the bridge (0q), an event finder over all recordings
  (0r), the whole server history from start to finish as its own viewer (0s).

- **2026-11-22:** Edit picker: the scene selected inside an edit is marked "(current scene)" only when the
  edit has several scenes ("open in Flashback" was read as the replay open right now).

- **2026-11-22:** **Flashback link 0.2** (owner: real view "runs extremely slow frames"; advice from Fable): the
  mod streams the game picture as MJPEG (captured every 1/fps s on the game side, JPEG via LWJGL stb on a
  worker thread, newest frame only, one-time tickets), Flashback plays the replay itself while the mod
  moves the camera along the editor's path each frame, `/clock` keeps the editor's playhead with the game,
  and the mod keeps Minecraft from throttling while streaming. Test game: ~26 frames/s at 854 px. The
  editor sends a view only when the playhead or camera changes.

- **2026-11-22:** **Edit picker** (owner: "Yes, add it"): *Open a Flashback edit…* lists every scene of every
  Flashback edit (scene name, recording name and file, export length, camera keyframes, saved, which
  Flashback; app copies marked, also when Flashback dropped the mark) instead of a file dialog of ids;
  `mcsm video-editor --list-edits`; `videotext.list_edits`.

- **2026-11-22:** Flashback link, first owner test: connected, but the owner's Flashback had only the app's
  text copy of the welcome recording (its `original_uuid_mcsm` led to an older copy that's gone). The
  editor now also accepts a copy of the same recording by content (same length and chunk files).

- **2026-11-22:** Editor map: **real blocks with Minecraft's textures** near the camera path
  (`blockmesh.build`: reads the chunks, keeps visible faces, block looks from the client jar's
  blockstates/models with parents, `{"sprite": ...}` texture refs of 26.x, flat-plane models as plants;
  the page builds a texture atlas with tints and one mesh, and leaves the smooth terrain out under the
  blocks). **Fix: the camera is at eye height** (1.62 above Flashback's keyframe position) for text
  placement, spot picking, the preview, new keyframes (stored back at feet height) and the link mod.

- **2026-11-22:** **Flashback companion mod `mcsm-link`** (`companion/`, Fabric, Java 25, Minecraft 26.1.2,
  Loom 1.19.4): a link server in the game on 127.0.0.1 (port from 8796, token in
  `config/mcsm-link.json`) with `/status`, `/view` (pause, seek, camera like Flashback's keyframes, FOV,
  roll) and `/frame` (PNG of the game picture). The app finds it (`flashlink.find_link`), the editor's new
  view **Flashback (real)** drives it and shows the real picture with texts on top, and the Videos tab /
  `mcsm flashback-link install` copies the jar into an instance's mods folder (CI builds it and bundles it
  in the installer). Smoke-tested in a test Minecraft: link server up, token enforced, frame captured.

- **2026-11-22:** **Camera keyframes in the editor** (0p phase 2): `worldtext.camera_at` now moves the
  camera like Flashback (SMOOTH spline through the neighbouring keyframes, HOLD, LINEAR, eases; a segment
  uses its first keyframe's right side and the next one's left side), which also makes text placement
  follow curved camera moves. In an edit opened without a video: keyframe row on the timeline (drag,
  snap to beats), fly camera (drag to look, WASD/E/Q), add/delete/type keyframes, undo/redo, back to the
  edit's camera. Changes live in the project (`camera`) and as `camera_override` on the match
  (`scene_for_match` applies it), and are written only into the app's copy of the edit.

- **2026-11-22:** **Editor on a Flashback edit before exporting** (backlog 0p phase 1): `analyse_edit`
  uses the scene's export range as the timeline; the page plays a clock instead of a video and shows the
  app's 3D map (three.js, the history viewer's terrain tiles, stretched to close the seams between
  regions) through the edit's camera, with players as boxes and names; Map view shows the camera path.
  Texts, the song and beats work as with a video; the copy goes into the edit's Flashback folder, one per
  edit and scene (`copy_key`). `mcsm video-editor --edit/--scene`, Videos tab *Open a Flashback edit…*.

- **2026-11-22:** Editor **music**: choose a song (kept as a copy), it plays along in the page; tempo and
  first beat detected (`music.detect_beats`) or typed; bars/beats drawn on the timeline. "Put world texts
  & song in Flashback" puts the song on an AUDIO track named `mcsm music` in the copy's edit
  (`videomusic.set_audio_track`, only the app's track is replaced) and replay markers on every beat or
  bar, lined up through the edit's time mapping (`videomusic.plan`), with a warning for sped-up parts.
  "Make the video" can mix the song in (`videomusic.audio_args`, `amix`, never longer than the video).
  A copy can now be made with only a song (no texts). Owner's new idea logged as backlog 0p.

- **2026-11-22:** Editor: **opacity, rotate, facing, 3D letters, italic/underline, rise and slam,
  chained follow-ups, "lasts", pictures**. World: display translation + left-rotation quaternion about
  the text's middle, fixed facing (entity yaw = camera yaw + 180 + turn, pitch = tilt) with parts placed
  in the display's own space, 3D as darker copies behind, rise via interpolated translation. Video:
  `\alpha`, `\frz/\frx/\fry` about the group's middle, `\move` for rise, depth layers for any colour,
  pictures with ffmpeg overlay (scale, opacity, rotate, fade, rising y). `resolve_times` turns chains
  and "lasts" into real times (loops and missing items fall back safely). Pictures are copied into
  `%LOCALAPPDATA%\mcsm\video-text\images`. The Videos tab only picks the video now; the editor gets the
  library world (spot picking from the app works). Fixed: duplicating a text gave it no id.
  Flashback source research: AUDIO keyframes and markers documented (backlog 0o).

- **2026-11-22:** The owner's library is built (`F:\Game Backup\mcsm-library`, world `Main_world`):
  15 backups (April 2025 1.21.5 to November 2026 26.3, incl. January 2026 unpacked from the `.7z`),
  3,177 recordings stored once, 2 video projects with 3 Flashback edits copied. 301 GB on disk against
  ~650 GB of original folders (copy mode: originals only read). The import itself found and drove the
  library fixes listed below (review fixes, re-scan index, Windows names).
- **2026-11-22:** Editor: **text that follows a player**: the text displays ride the player
  (`set_passengers`, 107 in 26.1.2/26.2, 109 in 26.3, from the game's data reports), stacked and bordered
  with the display translation (camera-facing space); the player's entity id at that moment comes from
  the recording (`paths.players_in_view`); preview follows the decoded track. Owner's idea: words
  reacting with the game, not leaving the screen when the camera moves.
- **2026-11-22:** Editor: **text at a spot in the world**: click on the video and the camera ray is
  followed through the terrain of the backup saved right after the recording (`mcsm/worldpick.py`,
  every block's surface from the region files) to stand the text there (upright, facing the camera).
  The still ending is found from the edit alone; the app remembers the library folder (settings), and
  the tests keep out of the real app settings.
- **2026-11-22:** **Full text editor** (owner: "more texts at different times or throughout the video",
  "any other feature to make it a full usable editor"): any number of texts per video, each in the world
  or on the video with its own lines, timing, animation, look and place; timeline with draggable bars;
  drag texts on the video to move them (world texts in blocks); presets (title, subtitle, corner label);
  duplicate/delete, undo/redo, keyboard shortcuts; fonts for on-screen text; projects saved per video
  (`%LOCALAPPDATA%\mcsmideo-text`); one Flashback copy / one video for all texts.
- **2026-11-22:** **In-app updater**: Updates line in the app (test builds / stable releases / off),
  startup check once a day, What's new / Update / Later; SHA-256-verified download; the installer
  reopens the app after a silent update. CI publishes every successful build of the working branch to
  the public pre-release `latest-build`.
- **2026-11-22:** **Live text editor** (owner's request): `mcsm video-editor` / Videos tab *Open live
  editor*: the video plays in the browser with the text drawn live (in the world: projected with the
  edit's camera path; on the video: the title layout) while text, timing, animation, look and place
  change; make buttons on the page. The shared web server now streams files with HTTP Range (seeking).
  Fix: lines of in-world text overlapped (each line now stands its own height below the previous one),
  seen in the owner's Flashback screenshot and the editor.
- **2026-11-22:** "Put it in the world" again for the same video **replaces** its copy (same name and
  id, edit kept) instead of adding another ~1 GB copy; copies remember their video (`mcsm_video`).
  Fix: a camera that is still from 0 s was treated as "not found".
- **2026-11-22:** **Choosing where in-world text goes:** Videos tab "Place in the world" (right, up,
  distance, size) and **Preview world position**: the in-world text is projected into a frame of the
  video using the edit's camera and FOV keyframes (matched the owner's Flashback screenshot within ~1.5%
  of the picture height). Fix: the still-ending time was only worked out for one edit.
- **2026-11-22:** Fix (found by the owner in Flashback): an in-world text copy could be made **from an
  earlier text copy**, so the old text stayed in the world. The app's own copies are now recognised by
  their recording (`original_uuid_mcsm` / `mcsm_world_text` in its metadata; a mark in the edit file is
  lost when Flashback re-saves it) and the original recording is always used; adding text to a copy
  is refused; every copy gets its own entity ids.
- **2026-11-22:** **Animated text** in the world and on the video: fades in, pops in (springs out and
  settles), words one by one (instant / fading / popping) and fade out, with speed and word-gap
  settings; plus border colour, shadow, always-bright and a background box. Backlog: music beats over
  the landscape (#0n).
- **2026-11-22:** In-world text **tried in the owner's Flashback: it works** (real text in the world,
  hidden by a player walking in front). New: it can **appear and disappear at chosen moments**: added
  at that tick of the recording (into the right chunk file, after the right number of tick markers)
  and removed with a remove-entities packet; later chunk files get it in their snapshot. App Videos
  tab: "When" sets when it appears (default: when the camera stops), new "until" field;
  `world-text --appear-at/--until/--border`. Known: the black border is built for one viewing
  direction.
- **2026-11-22:** Every button in the app shows a short description when the mouse rests on it
  (`gui.BUTTON_TIPS`; a test fails if a new button has none). Owner's request.
- **2026-11-22: version 0.2.0** (first version bump; everything since 0.1.0 in the entries below:
  multi-backup history viewer, library, highlights, video text, in-world text, ...). Builds now carry
  a build stamp shown in the app title and `mcsm --version`.
- **2026-11-22:** **Videos tab (text on finished videos for everyone):** pick a video; the app finds
  its Flashback edit (also when changed after exporting), the recording (by its id, indexed once
  in the library) and the still ending; puts a big + small title in the world (Flashback copy with
  the edit, black border) or on a new copy of the video (Minecraft Ten font, border or 3D; NVIDIA/
  AMD/Intel encoder only when it really works). Made for the owner's welcome clip: in-world copy
  "(welcome text)" in their Flashback 26.1.2 instance, and the on-screen version.
- **2026-11-22:** **Real in-world text:** `mcsm world-text` adds a Minecraft text display to a copy
  of a Flashback recording (at X,Y,Z or in front of the edit's camera at a video second); the copy
  gets the original edit. Packet data for 26.1.2/26.2/26.3 from the game's own data reports and
  codecs, verified byte for byte in tests. Owner's note: Prism Flashback shows harmless warnings at
  start, likely from the HerosJourney datapack.
- **2026-11-22:** **Text on finished videos, phase 1:** `mcsm video-text` lines a Flashback export up
  with the server's history and writes styled `.ass` (Minecraft-like chat, date, titles) and `.srt`
  captions. Fix: recordings on a different drive than the server folder couldn't be read
  (`--replay F:\...` with a server on D:).
- **2026-11-22:** **Flashback in launcher instances; video projects; future backups.** Flashback
  folders are found in PrismLauncher/MultiMC/Modrinth/CurseForge instances (before: only
  `.minecraft`, so the owner's Prism setup was missed) and the instance matching a recording's
  Minecraft version is used for highlight exports, `flashback --install` and timelapses.
  `mcsm library add-projects` / `projects` and *Add video projects…* keep video projects (their
  recordings + a copy of the Flashback edits). Re-scans list backups already imported and don't
  unpack them again. Recordings in project folders are recognised by content.
- **2026-11-22:** **Library fixes from an independent code review** (no path could change the
  originals; these were about the library's own correctness): the app's *Import a whole folder*
  always copies (it used the Move/Link choice); recordings added by hand copy by default;
  interrupted imports leave no half backup (built in `.partial-*`, `*.part` files, stale leftovers
  cleaned); unreadable folders and paths over 260 characters no longer drop files silently; a
  grown unfinished recording is kept whole as `name (2)` (files were mixed into one folder) and a
  changed recording is stored once (was once per backup); a more complete copy of the same backup
  is no longer skipped; the scan no longer trusts an incomplete unpacked folder over its archive,
  treats any `logs` folder or game launcher folder as a server, or pairs `world.tar` with a
  different `world.zip`; tar hard links are kept; name collisions on Windows are kept as
  `(2)`; a library inside the source (or vice versa) is refused; two players' recordings with the
  same file name and start are both kept; faster world lookups and de-duplication index.
- **2026-11-22:** **Versions, mods and datapacks over time.** `mcsm changes`, a "What changed
  between backups" table in the report, *Show changes* in the app, and "Server at this moment" in
  the history viewer; each recording shows its Minecraft version.
- **2026-11-22:** **Optional tidy of the original folder** (`mcsm library tidy`, app *Tidy the
  original folder…* / *Undo tidy…*): duplicate copies moved aside, optional dated folder names,
  never deletes, fully undoable.
- **2026-11-22:** **Import a whole folder of backups, from any host.** `mcsm library scan FOLDER`
  (plan only) and `import-all`, app *Import a whole folder of backups…* (plan, ask, import; always
  copies). Detects server folders, world-only folders (Aternos/Realms/singleplayer, imported
  with a generated `server.properties`), `.zip`/`.tgz`/`.tar` archives and loose recordings;
  skips copies of the same backup; lists `.7z`/`.rar` and ignores other files. Fixes: a `.tar`
  ending in a recording was taken for a `.zip`; recording folders already in the library were
  added again; backups with neither LastPlayed nor logs are dated by `level.dat`. Tests: Tk
  windows are created with retries (intermittent init.tcl errors on the Windows CI runner).
- **2026-11-22:** Library: recordings are de-duplicated by file name + content anywhere in the
  world (ServerReplay renamed its player folders between versions); `add-recordings` keeps the
  folder layout (`players/<uuid>/` still names the player); docs recommend copy mode to leave
  originals untouched and a library on the backups' drive.
- **2026-11-22:** **Library: all backups and recordings in one place.** `mcsm library import`
  (folders, `.zip`, PebbleHost `.tgz` unpacked once), `add-recordings`, `list`; one folder per
  world, a dated folder per backup, recordings stored once, unchanged files hard-linked between
  backups, re-imports skipped. Every command and the app's Load accept a library world folder
  (all its backups + recordings); highlights live in the world folder. New app **Library** tab
  (import, *Add my Flashback replays*, world list, *Load this world*). Archive names with `:`
  (ServerReplay `Recordings for: NAME`) are unpacked as `_` on Windows. Merged backups now also
  read `--replay` extra files (were ignored when several backups were given).
- **2026-11-22:** **History viewer: terrain from every backup.** Each loaded backup becomes a
  terrain layer; the map follows the time slider (the first backup saved at or after that time)
  or a backup chosen in the new **Terrain** menu. Regions unchanged between backups are read
  once, and switching only re-downloads changed regions (seams rebuilt around them). New
  `--terrain all|newest` option and app checkbox. Tested on the owner's May and November
  backups: both layers built in 35 s from an empty cache. 454 of May's regions differ from
  November; in May the far north-west is still unexplored. `/api/terrain/<dim>?layer=N`.

- **2026-11-21:** **Highlights for videos** in the history viewer (Start/End with `I`/`O`, list,
  play, edit, delete; timeline bands) and **Export to Flashback** (replay copies with
  start/end markers and one export-range scene per highlight, plus a CSV clip list).
  **Log fix:** Minecraft 26.3 logs system messages as `System chat: …`, so since late October
  2026 every join, leave, death, advancement and command on the owner's server was missed
  (269 joins, 24 deaths, 6 advancements, 36 commands; sessions and last-seen were wrong). The
  prefix is now removed. Duplicate "Stopping (the) server" lines count as one shutdown (103
  double-counted since 2025).

- **2026-11-21:** History viewer shows **other players** seen in each recording ("seen by
  NAME"), not just the recorder: add/remove-entity packets matched by player UUID, read from
  the chunk snapshot too. Track files gain `recorded_by`/`seen` (also used by the timelapse's
  area detection). Path cache version 2 (re-decoded once).

- **2026-11-21:** The owner tried the installed app: the History tab works and terrain loads in
  parallel (worker processes OK in the frozen build). Fixed the dark grid lines between
  regions: the pages now stitch neighbouring regions' edges and corners (live map and history
  viewer). The local web server keeps connections open (HTTP/1.1); 1,000+ tile requests had
  run out of Windows sockets (`ERR_NO_BUFFER_SPACE`), and failed tiles are now retried.

- **2026-11-21:** Terrain speed: the owner's 1,569-region world went from 12+ minutes (over an
  hour while recordings were decoding) to ~33 s, and ~4 s on later runs (tile cache). Partial NBT
  scanner (2.5× per region, identical output), process pool, tile cache, 8 parallel tile
  downloads in the pages. Fixed 26.3 mixed palettes (`{"": name}` / `{id, properties}`) being
  read as air. History viewer opens on the nearest recorded spot when nobody is online.
  `python -m mcsm` and the installer launchers are now safe to re-import (worker processes).

- **2026-11-21:** History viewer (`mcsm history`, app History tab, docs/HISTORY.md): the whole
  history on a 3D map with a time slider; player paths decoded from Flashback recordings
  (`mcsm/paths.py`, cached). Terrain: 26.3 chunks (palette entries as plain strings) no longer
  crash the terrain builder (live map too); one bad region is skipped; regions near spawn and
  log-ins are built first. Local web servers no longer share a busy port on Windows.

- **2026-11-21:** First run against the owner's real backup (local, 26.3, 438 logs, 10,109
  events, 216 replays): stats, advancements and time zone now load (backlog #0.1/#0.2 confirmed).
  Renamed players are merged into one (`5ou1s` → Vakirath, `InsidiousCrow` → Crow_Shroom); join
  events gain `uuid`. Test `TestRenamedPlayer`. Real replays (ServerReplay 3.5.2/3.6.0) checked:
  lengths, starts and the Flashback chunk layout (action names, `next_tick` counts,
  `move_entities`) are as the reader expects. The 50 ms lengths were a 3.4.x problem: those
  files contain no ticks at all (checked on 762 real files), so their lengths stay estimated.
  `mcsm flashback` and `mcsm timelapse` now warn when given such a recording.

- **2026-11-20:** `HANDOFF.md` written: the work moves to a new session/account. Ledger idea added
  to the backlog.
- **2026-11-20:** Merge several backups into one history (`mcsm report A.zip B.zip …`, app
  *+ Add backup*), Backups tab with per-player progress, Server versions table, selective zip
  reading (sizes from the zip listing), lenient world identity.
- **2026-11-19:** Minecraft 26.1 world layout (players/, dimensions/minecraft/, new level.dat and
  data/minecraft/*.dat); ServerReplay Flashback replays: start from arcade save time, length
  estimate, "Recordings for_ NAME (uuid)" folders.
- **2026-11-19:** Release workflow now triggers on *publishing* a GitHub Release (tag pushes are
  blocked for Claude sessions). v0.1.0 ready to publish.
- **2026-11-19:** `mcsm flashback` (markers into a Flashback replay copy) and `mcsm timelapse`
  (activity-aware area timelapse set up in Flashback's editor; 3:00 target or fixed speed; date/time
  overlay; chapters); app Flashback tab; negative-value option fix; docs FLASHBACK.md, TIMELAPSE.md.
- **2026-11-19:** Backlog: Flashback editor integration (#2); timelapse revised to Flashback-first.
- **2026-11-19:** Live 3D map (`mcsm live`, app tab, demo mode, track recording); Flashback
  replays; unfinished ReplayMod/Flashback recordings; UUID-named ServerReplay folders show
  player names; this status document and `CLAUDE.md`.
- **2026-11-18:** Desktop app and Windows installer with CI; initial release: parsers, HTML
  report, exports, video sync, music sync.

