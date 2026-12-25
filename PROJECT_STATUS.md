# Project status and roadmap

**This is the hand-off document.** Any session (human or Claude) picking up this project
should read it first and must **update it after every completed change** (see
`CLAUDE.md`). Last updated: 2026-12-25 (Hide Music Categories in Floating Window (`mcsm-link 0.8.30`: right-click any `Cat:` pill or use **`Hide Cats`** checkboxes in Flashback's floating Music Library to persistently hide categories like `Mainstream` via `hidden_categories` in `music_prefs.json`); Full-Song Streaming Preview (`mcsm-link 0.8.29` + `mcsm/music_match.py` + `mcsm/gui.py`: Flashback's floating Music Library now streams the full song via zero-latency `SourceDataLine` with live seek bar & `-15s`/`+15s` buttons instead of stopping at 18s, and Desktop Suggest Music previews also play full tracks instead of 15s); Timeline Markers System (`mcsm-link 0.8.28` + `mcsm/fbpanel.py` + `mcsm/flashlink.py` + `mcsm/gui.py`: press `M` or `+ Marker (M)` in Flashback to drop 8-category colour-coded markers synced live onto Flashback's timeline ruler via `FlashbackMeta.replayMarkers`, plus a dedicated organized **`Markers`** tab in MCSM Desktop grouped By Recording / By Category / Chronological with Year/Category/Recording/Search filters, 1-click `▶ Open in Flashback @ Marker` exact tick jump, add/edit/delete, `+ Send to Master Plan`, and `.md`/`.csv` export); Live Christmas Chests Toggle (`mcsm-link 0.8.27` for MC `1.21.5`, `1.21.10`, `1.21.11`, `26.1+`: `ChestChristmasMixin` + `LocalTimeChristmasMixin` + `Xmas Chests: OFF / AUTO / ON` live header & Export toggle defaulting to `OFF` so Dec 24–26 present chests never spoil normal replays or exports); Auto-Enable Music Timelines on Export (`mcsm-link 0.8.26` for MC `1.21.5`, `1.21.10`, `1.21.11`, `26.1+`: `auto_enable_music_tracks=true` default + `FlashbackBridge.setAllAudioTracksEnabled(true)` + `FlashbackExportAudioMixin` on `StartExportWindow.open()` automatically turn ON any muted/hidden music timelines across MCSM Export, Queue, native `File -> Export to video`, and Desktop remote exports unless explicitly unchecked); Soft Timelapse Start & End + Fixed Flashback Multi-Timelapse Gap Timing Bug (`mcsm-link 0.8.25` for MC `1.21.5`, `1.21.10`, `1.21.11`, `26.1+`: `FlashbackRealTimeMappingFixMixin` fixes Flashback's `EditorState.calculateRealtimeMappings()` bug where normal-speed sequences between two timelapses stayed stuck at Timelapse #1's speed so zero fake 1x filler timelapses are ever needed again; added smooth cubic `EASE_IN_OUT` Soft Start & Soft End ramping with exact closed-form target output duration, `Make Soft`/`Make Instant` 1-click conversion, near-boundary auto-snap, live `modCount` refresh & auto-enable of `Preview 1x Music`); Live `Preview 1x Music` & Song-End Locator for Timelapses (`mcsm-link 0.8.24` for MC `1.21.5`, `1.21.10`, `1.21.11`, `26.1+`: `Preview 1x Music` plays your pre-rendered WAV locked to Flashback's real post-timelapse clock while pressing `P` so you hear exact 1.0x export sound before exporting + `Jump to Song End` / `Set Out = Song End` across timelapses); Fixed `+ Add Timelapse` Freeze & Custom Output Length Input (`mcsm-link 0.8.23` for MC `1.21.5`, `1.21.10`, `1.21.11`, `26.1+`: released Flashback's non-reentrant `StampedLock` write lock before `updateRealtimeMappingsIfNeeded()` fixing the instant deadlock, plus custom duration input accepting `12.5`, `1:15`, `90s`, `1m30s`); Multi-Timelapse Studio & Automatic 1.0x Music Lock Export (`mcsm-link 0.8.22` for MC `1.21.5`, `1.21.10`, `1.21.11`, `26.1+`: `Timelapse Studio` in `Music & Beats` for multiple independent timelapses in one video with Start/End/5s–45s presets & real-duration readout + `Lock Music 1x through timelapses` in `Export` tab that auto-mutes MCSM tracks during Flashback render, restores them, and losslessly `-c:v copy` muxes all songs at pure 1.0x speed onto the exported MP4 with configurable Game SFX mix); Fixed In-Game Music Library Preview Playback (`mcsm-link 0.8.21` for MC `1.21.5`, `1.21.10`, `1.21.11`, `26.1+`: `MusicLibrary.java` switched from piped WAV to direct raw PCM `s16le` + `Clip.open(pcm, bytes, ...)` fixing `Preview failed: Audio data < 0`); Live Flashback → Master Plan Music Range & Duration Sync (`mcsm/masterplan.py`, `mcsm/gui.py`: `compute_timeline` live-reads real Flashback `export_sec` & trimmed/split `song_start_sec → song_end_sec`, cascades downstream song splits automatically, fuzzy-links opened Moments, adds `🔄 Sync from Flashback` button & live-rescan on `Refresh` and Master Plan tab switch); Flashback Spectate Slot-9 Crash Fix (`mcsm-link 0.8.20` for MC `1.21.5`, `1.21.10`, `1.21.11`, `26.1+`: `FlashbackInventoryCrashFixMixin` patches Flashback's off-by-one `ArrayIndexOutOfBoundsException: Index 9 out of bounds for length 9` in `ReplayGamePacketHandler.handleSetPlayerInventory` & `handleContainerSetSlot` while spectating); Master Plan `🎥 Real recordings only` Auto-Build toggle (`mcsm/masterplan.py`, `mcsm/gui.py`: `recorded_only=True` excludes unrecorded moments, Discord placeholders & custom cards and defaults to separate 2025/2026 years); App-Wide Undo & Redo (`mcsm/gui.py`: top-bar `↩ Undo` / `↪ Redo` buttons + global `Ctrl+Z` / `Ctrl+Y` / `Ctrl+Shift+Z` shortcuts with 80-step history and text-input focus guard, covering Master Plan edits/Acts/bulk moves/plan deletion restore, Montage edits/deletion restore, Find Moments triage & highlights, and Flashback Studio sequence/notes); Master Plan Bulk Shot Moving & Full Act Manager (`mcsm/masterplan.py`, `mcsm/gui.py`: multi-select `▲`/`▼`/`Set #`/`📁 Move to Act…`/`Toggle Done`/`Remove Shot` on shot blocks, persistent empty Acts in `plan["acts"]`, and `📂 Manage Acts…` dialog for `+ Add Act…`, `✏ Rename Act…`, reorder, `🔀 Merge Into…`, `🎵 Set Act Song…`, `↕ Auto-Number Acts` & safe `🗑 Delete Act…`); Custom User-Picked Song Drops & Built-In Music Cutting/Transitions Guide (`mcsm/music_match.py` `custom_drops` synced across Desktop & `mcsm-link 0.8.19`: seekable `⚡ Pick Drop…` scrubber in Suggest Music, `⚡ Set Drop = Here` in Copyright Test & Flashback Music & Beats, `Start @ Drop (-5s)` & `+Drop` in-game Library attach, plus full Music Cutting, Custom Drops & Smooth Transitions Guide inside both Desktop `Guide & Hotkeys` and Flashback `Keys & Guide`); Master Plan Discord Integration & 3-Way Bulk Song Swapping (`mcsm/masterplan.py`, `mcsm/gui.py`: `extract_discord_highlights` + `discord_day_index` boost Find Moments with Discord activity & auto-insert curated `#block-and-highlights` missing-footage bridges, `+ From Discord…` picker, multi-select shot song assign, right-click Act header `🎵 Pick / Suggest Song for Entire Act…`, right-click `🔄 Replace '<song>' Everywhere in Plan…`, and `🎵 Bulk Songs…` plan-wide song manager with `✨ Auto-Pick Safe Replacement`); In-Game Music Library & Suggest Browser inside Flashback's Floating MCSM Window (`mcsm-link 0.8.18` for MC `1.21.5`, `1.21.10`, `1.21.11`, `26.1+`: `MusicLibrary.java` + `McsmPanel.java` Music & Beats tab — browse all available indexed music with live Search, Auto Scene Vibe + 7 vibe pills, dynamic Category pills, YouTube Safety filters + `[SAFE]`/`[OK]`/`[REG]`/`[BLK]` badges + blocked-country hover tooltips, `Favs`/`Inst`/`Unused` toggles, 7 Sort modes + Asc/Desc, 18s Start/Drop in-game preview with gentle perceptual volume slider, synced favorites, and 1-click `+Add`/`Rep` straight onto Flashback's timeline); Renamable, Organized & Separated Master Plan Drafts & Acts (`mcsm/masterplan.py`, `mcsm/gui.py`: Year filter + `[Year · Group]` dropdown separation, auto-unique `— Draft 2` naming, `✏ Rename / Info…`, `🗂 Manage Plans…` multi-select draft organizer, upgraded `✨ Auto-Build Draft…` with Draft Group & New vs Overwrite option, shaded Act/Chapter separator banner rows + Story Arc Act dividers, `Act:` filter, `✏ Rename Act…`, double-click Act rename, Move Entire Act Up/Down, Move Shot to Act & Split New Act Here); Automated YouTube Studio Claims Importer (`📥 Import YT Claims…` inside `🛡 Copyright Test…` — `mcsm/copyright_test.py`, `mcsm/gui.py`: parses 5-second `Ctrl+A`/`Ctrl+C` paste, `[MCSM]` console logs, and 1-click `📋 Copy Studio Script` JSON with deduplicated rows, `Found in` timestamp wait, 4-layer Shadow-DOM + Polymer `Intl.DisplayNames` + `(i)` tooltip country extraction for exact `🌍 Blocked: <countries>` stamps, Firefox/Chrome-safe floating `📋 Copy Claims for MCSM` button, Unicode accent normalization, claims-first preview table & right-click overrides to apply 100+ verdicts in 1 click); Immediate Cancel Anywhere (`mcsm/progress.py` `run_cancellable` / `Job.track_proc` immediate `ffmpeg`/`yt-dlp` subprocess termination + dedicated `⏹ Cancel` buttons inside `Suggest Music…`, `🛡 Copyright Test…`, `⚡ Smart Batch Test…`, `🌐 Pull Playlist…`, `📁 Folders & Organize…`, and `🎬 Re-create Moment Studio`, plus instant cancel across `.mcpr` → Flashback conversion, Copyright Test video & batch rendering, Re-creation MP4/world staging, YouTube playlist fetch/download, Music Organizer apply, and parallel music scanning); Local Music Folder Ignoring & Safe Music Library Organizer (`mcsm/music_organizer.py` + `📁 Folders & Organize…` in Copyright Test & Suggest Music + right-click `Ignore Entire Folder`: hide any local music folder across Suggest Music, Copyright Test, Smart Batch & Master Plan without touching disk, and safely organize all music by Cinematic Vibe / Category→Artist / YouTube Safety with cross-folder duplicate skipping, 0-space NTFS Hardlink Mirror leaving originals untouched, Copy, or Reversible Move with 1-click Undo); YouTube Music / Playlist Importer & Good-Options Picker (`mcsm/playlist_import.py` + `🌐 Pull Playlist…` in Copyright Test & Suggest Music: pulls any public/unlisted YouTube Music / YouTube / album / SoundCloud playlist via managed `yt-dlp.exe` + HTML fallback, ranks every track by scene-vibe fit, duration & YouTube safety hints, detects already-local songs via `[videoId]`/title, lets you auto-select Good Options or pick tracks yourself, opens tracks in YouTube Music to listen, and downloads selected MP3s into your music library with automatic Audio DNA indexing & 1-click Copyright Test queueing); Smart Batch Copyright Tester (`⚡ Smart Batch Test…` — auto-picks useful untested montage music across all 7 vibes/Master Plans/Game OSTs/Peaceful Outros, splits into 14m/30m/60m YouTube batch MP4s + combined tracklist, and 1-click `✅ Mark Untested Safe`); Full-Track Seekable Audio Player (`music_match.AudioPlayer` — `⏮ -10s`, `▶ Play`/`⏸ Pause`, `■ Stop`, `+10s ⏭`, `⚡ Drop`, full-width live scrubbable timeline slider & live perceptual dB volume) + Right-Click Song Context Menus (`Ignore`/`Un-ignore`, `Add`/`Remove Queue`, verdicts, `Show in Explorer`, recoverable Windows Recycle Bin `Delete`) inside `🛡 Copyright Test…`; Re-create Moment Studio for Moments Without Recordings (`mcsm/recreate.py` + `🎬 Re-create…` in Find Moments & Master Plan: Mode 1 renders instant 1080p Ken Burns Discord-screenshot or stylized dark/gold memory-card `.mp4` clips with Minecraft Advancement/Death toast, live timed chat/event log feed & optional music + auto-add to Montage; Mode 2 safely copies the closest server world backup into the matching MC-version PrismLauncher Flashback `saves/` folder with exact `playerdata` `/tp` coords, `RECREATION_SCRIPT.txt` & 1-click PrismLauncher launch for live filming); Gentle Default Preview Volume (`30% / -29 dB`) & Wide Smooth Perceptual dB Slider across `Suggest Music…` & `Copyright Test`; New `Master Plan` Tab — Ideation, Story Arc & Fixed Sequence Order Maker (`mcsm/masterplan.py`: combines existing Flashback edits, suggested Moments, Discord memories & custom B-roll/Peaceful Stationary Base Pan shots into a lockable `#01..#N` master order with visual Story Arc & Music Strip canvas, `✨ Auto-Build Draft…` templates ending in a Peaceful Outro Showcase, automatic movie runtime + per-song split continuity + YouTube copyright warnings, `🔒 Lock Order`, `📌 Apply Order → Flashback`, `🎞 Sync → Montage`, `🛡 Copyright Test Plan`, and printable `.html`/`.md` Production Shot Sheet export); Upgraded `🛡 Copyright Test…` Dialog with 2-Pane Sorted & Ready-to-Click Music Library Browser & `🌍 Region-Blocked` Territory Verdict (`copyright_test.list_library_tracks`, `pick_untested_batch`, `move_in_queue`, `STATUS_REGION_BLOCKED`: all indexed songs loaded, sorted/filterable/searchable/previewable on the left for double-click queueing, 1-click `+ Batch Untested (<14m)` under YouTube's 15-min limit, `+ From Master Plan`, and dedicated `🌍 Region-Blocked` verdict storing blocked countries like `Japan, Russia` separately from worldwide `🚫 Blocked`); Fixed `.mcpr` → Flashback `1.21.5` `UnsupportedPacketException: move_entity_pos` crash by translating `MoveEntity.{Pos,PosRot,Rot}` (`0x2e`/`0x2f`/`0x31`) into native `flashback:action/move_entities` (live-verified in `Flashback 1.21.5`); Flashback Studio Complete Sort System (16 Sort dropdown options + clickable `▲`/`▼` column headers for `#`/ID, Date, Instance, Type, Status, Replay, Keyframes, Export, Song, Loudness, Notes); Integrated `MEZTKING/copyright-test-video` (`mcsm/copyright_test.py` — 1-click compact title-card MP4 + timestamped YouTube tracklist builder, batch queue, persistent `Safe`/`Claimed`/`Blocked` verdicts & `Hide Blocked`/`Safe only` filters across `Suggest Music…`, Flashback Studio, and Montage); Scene-Aware Soundtrack Recommender (`Suggest Music…` in Flashback Studio, Find Moments & Montage — `mcsm/music_match.py`: local Audio DNA scanner via `ffmpeg` extracting BPM/energy/dynamics/brightness/climax-drop/instrumentalness into `%APPDATA%\mcsm\music_index.json`, 7 cinematic scene vibes from `moods.py`/events, seamless `Continue Current Song` continuity banner, Drop-to-Climax alignment, 15s Start/Drop `winsound` audition preview, unused/instrumental/category/favorite filters & taste learning); Native ReplayMod `.mcpr` → Flashback `1.21.5` Streaming Converter & 1-Click `Split / Trim…` / `Convert .mcpr…` Studio Tools (`mcsm/mcpr_to_flashback.py`, `fbpanel.parse_split_ranges` / `split_replay_at_times` / `split_mcpr_to_flashback_parts`, `moments.watch_mcpr_in_flashback`: converts MC 1.21.5 protocol 770 `.mcpr` directly into native Flashback `1.21.5` `.zip` replays with exact `Flashback 0.39.10` packet filtering, 7-Zip packing, smart end-trim on >20 min recordings, full `mcsm-link` event/music/lyrics/3D captions sync, and 1-click splitting into Part 1/2/3 Safe Copies from Flashback Studio); Visual `Song Parts…` Overview & Workspace Context Memory; Discord Screenshots & Server Visual Timeline (`mcsm/discord_timeline.py` + `Extra / Niche` Card 5 & `Find Moments` `Discord Timeline` button: imports DiscordChatExporter JSON, browser-captured JSON, or dated screenshot folders; downloads/copies all media locally into `<world>/discord/media/` + mirrors to `Originals Vault\05 - Discord Screenshots & Timeline\`; generates an offline-ready interactive HTML timeline synced side-by-side with Minecraft server events, recordings, and missing-footage gap highlights with year/channel/author/gap filters, month minimap & lightbox); Native ReplayMod `.mcpr` Support in `Find Moments` & 1-Click Marked Safe Copy + PrismLauncher Launch (`moments.find_moments` now attaches valid ReplayMod `.mcpr` recordings with `"format": "replaymod"` alongside Flashback `.zip`, unlocking 250 early-2025 `1.21.5` moments directly under `Rec only` with `1.21.5 (RM)` badges; `fbm.replaymod_folders` / `find_replaymod_dir` / `write_replaymod_copy` + `moments.watch_moment_in_replaymod` create a non-destructive `.mcpr` copy with ReplayMod 2.6 `markers.json` timeline markers and launch the matching `ReplayMod 1.21.5` PrismLauncher instance automatically); Dedicated `Extra / Niche` Tab & 1-Click `Make next Part copy (Part 2 / Part 3…)` (`fbpanel.make_next_part_copy` clean-timeline multi-part return copy with auto Part numbering, next `Seq #`, and optional continued song auto-attach; decluttered Flashback Studio, Library & Montage by organizing niche/power buttons—Volume Equaliser, Sync Keyframes to Lyrics, Sequence cleanup, Add-on installer, Vault Tidy, Join Videos & Finished-Video Live Editor/Subtitles—into 4 clean cards under `Extra / Niche` with a synced `Target recording:` selector); Sync Keyframes with Music Lyrics (`mcsm-link 0.8.17` per-lyric `+KF` / `Pull` / `[KF]` badges + `< Prev Lyric` / `Next Lyric >` + `Snap KFs -> Lyrics` + `Match KFs 1:1` + `Undo KF Sync` for Cam/FOV/Shake/Speed/Freeze/Time/All tracks; Desktop Flashback Studio right-click `Sync keyframes to lyrics…` + `fbpanel.sync_keyframes_to_lyrics` with auto editbackup); Volume Equaliser & Live Loudness Meter across Flashback & MCSM (`mcsm-link 0.8.16` live playhead VU bar + `BG -24dB` / `Balanced -18dB` / `Loud -14dB` / `Match -18dB` loudness matching + live auto-apply 3-Band EQ & `Flat EQ` + `Select Replay` loudness readout; Desktop Flashback Studio `Loudness` column + visual `Volume Equaliser…` dialog with horizontal dBFS meter bars, target reference line, per-clip Volume/EQ sliders & 1-click `Equalise all to target` in both Flashback Studio and Montage); Saved Playback Sequence Order across Flashback & MCSM (`seq_order` `#01, #02, …` in-game header `Seq` controls + collapsible `Order (N)` list + `Select Replay` `#NN` badges + Export `#` sync in `mcsm-link 0.8.15`, plus Flashback Studio `#` column, `Sequence order` sort, `In sequence` filter, `Seq #`/`Next #`/`▲`/`▼`/`Clear #`, right-click `Sequence order (#)` submenu, sequence-ordered batch export, and Montage 1-click `Sync Sequence` / `Send sequence → Montage`); Automatic Originals Vault Organizer (`Originals vault:` + `Auto-organize originals` + 1-click `Sort dropped backups` + `mcsm library intake` + automatic `YYYY-MM-DD [MC ver] Note` filing, duplicate routing, undo logging & live `README - Backup Index & Notes.txt` refresh); `mcsm-link 0.8.17` built for MC `1.21.5`, `1.21.10`, `1.21.11`, and `26.1+`
with `Same track` toggle for `Re-attach rest` (keeps same timeline audio element by default; untick for separate track), 3D text horizontal `Stretch X` (`0.2x..25x`) & `Spacing` (`0..12`) for long wall/hallway text, crash-safe `Pick a match` lyric selection & `try/finally` ImGui window/tab stack protection, numeric mod version sorting in `mcsm/flashlink.py` + stale jar cleanup in `installer/mcsm.iss` + pinned Lyrics controls & version titlebar, LRCLIB consensus lyric ranking + `(duration, 1st mm:ss)` match labels + 1-click per-line `Sync` to playhead + real-time cut/split math & automatic 3D lyric re-sync, Desktop Dark Mode (`🌙 Dark mode` / `☀ Light mode` + Windows dark titlebars), Advanced Flashback Export directly inside Desktop Flashback Studio (`Export…` dialog + `POST /export-replay` + `auto_export.json` batch runner + live frame progress in `GET /status` + full container/codec/bitrate/FPS/range controls), live MCSM Edit Details inside Flashback's `Select Replay` screen (inline Line-3 coloured badges, hover tooltip breakdown, and right-side details card), Song Part & Continued-Clip lineage in Flashback Studio (`0:00→0:30.1` / `↪ 0:30.1→0:44.2 (from ...)` + prev/next clip jump) + Year Separation & Find-Moments-style filters (`Sync year`), fixed export rendering for 3D/2D captions & Now Playing HUD (`startTick + currentTickDouble` + MC 26.1+ `extract` hook + `F1` Hide-HUD guard), Flawless 1-Click Montage Export Helper (`Export` tab: live preflight double-check, auto-numbered clips into one organized folder, direct `ExportJob`/`ExportJobQueue` launch across Flashback `0.39.x`/`0.40.x`/`0.43.x`, auto song handoff, post-export verification & sidecar linking), live 3D & On-Screen 2D captions with `In front of blocks` & zero-fade chaining, hover tooltips on every in-game button & toggle, True End-to-End Undo/Redo (`Alt+Z`/`Alt+Y` covering captions, lyrics, Now Playing HUD, AND
Flashback timeline audio cuts/splits/volume/fades/EQ), rich styles/animations, follow-up linking & `+ Cut here & next`,
caption groups, non-teleporting Mouse Move, multi-song Flashback timeline editing with perceptual 0–100% live-applied
volume, timeline right-click Audio Cut/Trim/Split/Add-Back/Fade/Duck tools & cross-replay Song Continuation
(`Split -> next clip` / `+ Continue @ mm:ss.s`), optional "Now Playing" side-of-screen HUD overlay (live preview &
export), automatic duration-matched 3D in-world synced lyrics, 1-click auto-open into
Flashback via `POST /open-replay` & `auto_open.json`, 1-key hotkeys for all 9 Flashback keyframe types (`K/R/E/H/V/G/L/T/F`)
across all MC versions, per-replay Notes/Status display & preservation, and in-game `Keys & Guide` tab; native
zero-browser Find Moments Studio; Montage Project tab & multi-song stitcher + DaVinci Resolve `.fcpxml` export;
Flashback Studio `▶ Open in Flashback`, keyframe breakdown & export-range inspector, editable Status & Notes,
multi-select `Delete copy`, right-click `Open in folder`, and `Guide & Hotkeys`). Everything
earlier: `docs/CHANGELOG.md`; full troubleshooting & fix log: `docs/PROBLEMS_AND_SOLUTIONS.md`.

## What this project is

`mcsm` (Minecraft Server Master) is a desktop app plus command-line tool for the owner of a
small Minecraft server for friends, hosted on PebbleHost. It:

1. parses a downloaded server (folder or `.zip`) into statistics and an event timeline;
2. syncs those events with replay videos (ServerReplay / ReplayMod / Flashback) as markers
   and subtitles for video editing, including syncing music to the beat;
3. shows a live 3D map of players in real time.

The owner edits videos (DaVinci Resolve etc.) on **Windows** and wants an easy installer.
More features "like these" are planned, listed under **Backlog** below.

## Downloads

- **Latest release (installer):** https://github.com/MEZTKING/Minecraft-Server-Master/releases/latest
  — **no release published yet.** Claude sessions can push only the working branch (tag pushes
  are rejected), so the owner publishes releases on GitHub: *Releases → Draft a new release →
  tag `v0.2.0` (create on publish), target `claude/exciting-cannon-d0r8dm` → Publish*. The
  workflow then builds the installer and attaches it (check the Actions tab).
- **Latest test build (no sign-in):** the public pre-release `latest-build`, updated by every successful
  build of the working branch; the in-app updater uses it.
- Every push also builds an installer artifact under Actions → Build installer (sign-in required,
  kept 90 days).

## How to work on it

- Branch: `claude/exciting-cannon-d0r8dm` (push here; no PRs unless asked).
- Tests: `python -m pytest tests`. GUI tests need tkinter and a display:
  `xvfb-run -a python3 -m unittest tests.test_mcsm`.
- Python 3.10+, **standard library only** at runtime. three.js is vendored in
  `mcsm/assets/web/vendor/`.
- Releases: bump `__version__` (`mcsm/__init__.py`) and `version` (`pyproject.toml`), add the
  entry to `docs/CHANGELOG.md`, push; then the owner publishes a GitHub Release (see Downloads) and the
  workflow attaches the installer. Released so far: none. Current version: **0.2.0** (2026-11-22);
  builds are stamped `0.2.0 (build N, commit, date)` (see backlog #0l).
- Windows installer: built by GitHub Actions on every push (`.github/workflows/build-installer.yml`,
  see `docs/INSTALLER.md`). Check the run after pushing.
- Docs live in `README.md` and `docs/`. Code layout: `docs/ARCHITECTURE.md`. Problems & fixes log: `docs/PROBLEMS_AND_SOLUTIONS.md`.

## Feature status

| Feature | Status | Where | Docs |
|---|---|---|---|
| Log parsing (Vanilla/Fabric/Paper/Forge), sessions, deaths, chat, advancements | ✅ Done | `mcsm/logs.py` | `docs/LOG_FORMAT.md` |
| Stats, advancements, playerdata/level.dat NBT, mods, world size | ✅ Done | `mcsm/players.py`, `world.py`, `nbt.py` | `docs/DATA_MODEL.md` |
| Time-zone detection from advancement files | ✅ Done | `mcsm/timeutil.py` | README "Time zones" |
| HTML statistics dashboard | ✅ Done | `mcsm/exporters/report.py` | README |
| JSON / SQLite / CSV export | ✅ Done | `mcsm/exporters/data.py` | `docs/DATA_MODEL.md` |
| Replay ↔ log sync: SRT, Resolve EDL, CSV, Audacity, YouTube chapters | ✅ Done | `mcsm/sync.py`, `exporters/markers.py` | `docs/VIDEO_SYNC.md` |
| ReplayMod `.mcpr` (+ unfinished `.tmp` folders) | ✅ Done | `mcsm/replays.py` | `docs/VIDEO_SYNC.md` |
| Flashback `.zip` (+ unfinished folders), start time from the real-time-clock action | ✅ Done | `mcsm/replays.py` | `docs/VIDEO_SYNC.md` |
| Music sync: beat detection, beat grid, alignment, snapping | ✅ Done | `mcsm/music.py` | `docs/MUSIC_SYNC.md` |
| Desktop app (tkinter) | ✅ Done | `mcsm/gui.py` | `docs/INSTALLER.md` |
| Windows installer (PyInstaller + Inno Setup, CI build + install test) | ✅ Done | `installer/`, `.github/workflows/` | `docs/INSTALLER.md` |
| Live 3D map over RCON (terrain from download, trails, follow, demo mode, track recording) | ✅ Done, not yet tried on a real server | `mcsm/live.py`, `rcon.py`, `terrain.py`, `assets/web/live.html` | `docs/LIVE_MAP.md` |
| Flashback markers: replay copy with server events in its timeline | ✅ Done, not yet tried in a real Flashback | `mcsm/flashback.py`, `mcsm flashback`, app Flashback tab | `docs/FLASHBACK.md` |
| Activity-aware area timelapse in Flashback (Phase A): fixed camera + timelapse keyframes, 3:00 target or fixed speed, date/time SRT, chapters | ✅ Done; the owner's first timelapse worked (2026-11-22; its many short parts fixed since) | `mcsm/timelapse.py`, `mcsm timelapse`, app Flashback tab | `docs/TIMELAPSE.md` |
| Merge many backups (any versions) into one history; Backups tab with progress over time; server-version timeline | ✅ Done, not yet tried on the owner's backups | `mcsm/archive.py`, all commands, app *+ Add backup* | `docs/BACKUPS.md` |
| Selective zip reading (no region unpacking; replay stubs) | ✅ Done | `mcsm/source.py` | `docs/BACKUPS.md` |
| "Everything as one recording" 3D time-machine map (Phase 2a): time slider, recorded player's path from Flashback recordings (cached), log-in positions, events pinned in 3D, sessions + replay coverage timeline, playback, app History tab | ✅ Done, checked on the owner's real backup (216 recordings) | `mcsm/paths.py`, `history.py`, `assets/web/history.html`, `mcsm history`, app History tab | `docs/HISTORY.md` |
| History viewer terrain per backup: the map shows the world as it was at the time on the slider (next backup saved at or after it), or one pinned backup; unchanged regions shared | ✅ Done, checked on the owner's May + November backups | `mcsm/live.py` (`TerrainServer` layers), `history.py`, `assets/web/history.html`, `--terrain`, app checkbox | `docs/HISTORY.md` |
| Highlights for videos: mark spans in the history viewer; export Flashback copies with start/end markers + one export-range scene per highlight, and a CSV clip list | ✅ Done, not yet tried in a real Flashback | `mcsm/highlights.py`, `history.py`, `assets/web/history.html` | `docs/HISTORY.md` |
| Library: one folder per world for all backups (folders, .zip, PebbleHost .tgz) and recordings (each stored once); link/copy/move; unchanged files hard-linked; a world folder works as SERVER everywhere; app Library tab | ✅ Done, checked on the owner's May + November backups and the May .tgz | `mcsm/library.py`, `archive.py` (recordings), `mcsm library`, app Library tab | `docs/LIBRARY.md` |
| Import a whole folder of backups from any host: scan + plan (one copy per backup, recordings, ignored/unsupported files), world-only backups (Aternos/Realms/singleplayer) | ✅ Done, scan checked on the owner's 600 GB backup folder | `mcsm/library.py` (`scan`, `import_all`), `mcsm library scan/import-all`, app *Import a whole folder…* | `docs/LIBRARY.md` |
| Minecraft versions, mods, plugins and datapacks over time: what changed between backups (`mcsm changes`, report Backups tab, app button, history viewer "Server at this moment"); each recording's Minecraft version | ✅ Done, checked on the owner's May + November backups | `mcsm/archive.py` (`changes`), `cli.py`, `report.py`, `history.html` | `docs/BACKUPS.md`, `docs/HISTORY.md` |
| Optional tidy of the original backup folder: duplicates moved aside (never deleted), optional dated names, undo | ✅ Done (tested on fixtures; not run on the owner's folder) | `mcsm/library.py` (`tidy_*`), `mcsm library tidy`, app *Tidy the original folder…* | `docs/LIBRARY.md` |
| Flashback in launcher instances (PrismLauncher, MultiMC, Modrinth App, CurseForge) with version matching; video projects in the library (recordings + a copy of the Flashback edits) | ✅ Done, detection checked on the owner's PC | `mcsm/flashback.py`, `mcsm/library.py` (`add_projects`), `mcsm library add-projects/projects`, app *Add video projects…* | `docs/LIBRARY.md`, `docs/FLASHBACK.md`, `docs/HISTORY.md` |
| Text on finished videos (Phase 1): Flashback scene found from the video length, video time -> server time (timelapse included), suggested texts, styled .ass + .srt | ✅ Done, checked on the owner's "Thanks for playing" intro (length match 0.03 s; advancement timing confirmed on screen) | `mcsm/videotext.py`, `mcsm video-text` | `docs/VIDEO_TEXT.md` |
| Real in-world text in a copy of a Flashback recording (text display entities in every chunk snapshot; place at X,Y,Z or in front of the edit's camera); on-screen 3D titles shown as examples | ✅ Done, packets byte-identical to the game's own (26.1.2/26.2/26.3); works in the owner's Flashback 26.1.2 (in the world, hidden by players walking past) | `mcsm/worldtext.py`, `mcsm world-text` | `docs/VIDEO_TEXT.md` |
| App Videos tab: pick a finished video -> edit (also when changed after export) + recording + still ending found; big/small title in the world (Flashback copy + edit with the video's export range) or burned onto a copy (Minecraft Ten font, black border or 3D; hardware encoder when it really works); preview | ✅ Done; checked on the owner's welcome clip (edit found 0.2 s, camera still from 57.65 s) | `mcsm/videotext.py` (`analyse_video`, `make_in_world`, `make_on_screen`), `worldtext.py` (border), `library.recording_uuids`, `gui.py` | `docs/VIDEO_TEXT.md` |
| Animated text: fade, pop, words one by one (instant/fade/pop), fade out; border colour, shadow, glow, background box; in the world and on the video | ✅ Done; on-screen demos on the owner's clip; in-world animations not yet seen in Flashback | `mcsm/worldtext.py`, `videotext.py`, Videos tab | `docs/VIDEO_TEXT.md` |
| Live text editor page for finished videos (play, scrub, change text/timing/animation/look/place live; make from the page) | ✅ Done, tried on the owner's welcome clip | `mcsm/videoeditor.py`, `assets/web/videotext.html`, `mcsm video-editor`, Videos tab | `docs/VIDEO_TEXT.md` |
| Editor on a Flashback edit before exporting (0p phase 1): the app's 3D map through the edit's camera (terrain from the backup after the recording, players as boxes), Camera/Map view, texts/song/beats, copy into the edit's Flashback folder | ✅ Done; tried on the owner's welcome-clip edit (composition matches the real export at 30 s) | `videotext.analyse_edit`, `videoeditor.py` (`tiles`, `tile_file`, `tracks_all`, `copy_key`), `videotext.html` (Clock, MAP3D), `mcsm video-editor --edit`, Videos tab | `docs/VIDEO_TEXT.md` |
| Server story (0s): Library tab "Watch the server story" / `mcsm story` loads the whole world and opens the history viewer at the beginning in story mode (moments in order at 10×, title cards, jump between moments, Day N of M, story feed, Beginning / Moment buttons) | ✅ Done (Fable's design); on the owner's library: 16 Apr 2025, 256 days, 121 good moments, played through the first ones | `history.html`, `cli.py` (`cmd_story`), `gui.py` (`_lib_story`) | `docs/HISTORY.md` |
| Important moments (0r): events of the whole history grouped into moments, scored (deaths, PvP, rare advancements, first joins, chat, markers; x players online; x recordings), ranked list in the history viewer with filters, ▶ Play, Keep → highlight → Flashback export | ✅ Done; on the owner's library 827 moments in 2.7 s, 272 with recordings; top: the PvP fight of 24 May with 5 recordings | `mcsm/moments.py`, `history.py` (`/api/moments`), `history.html` | `docs/HISTORY.md` |
| Real blocks in the editor's map (textured from the installed client jar): visible faces within ~80 blocks of the camera path, block outline boxes from the game's models, crossed plants, tints; smooth terrain beyond | ✅ Done; on the owner's edit 178 chunks, 89k faces in 1.1 s; camera view at 30 s matches the real export (blocks, torch, spire, build, player) | `mcsm/blockmesh.py`, `videoeditor.py` (`/api/blocks`, `/blocktex`), `videotext.html` (`loadBlocks`, atlas) | `docs/VIDEO_TEXT.md` |
| Flashback companion mod `mcsm-link` (Fabric, MC `1.21.5`, `1.21.10`, `1.21.11`, `26.1+`): native fail-safe MCSM ImGui panel inside Flashback (live world-anchored 3D `TextDisplay` captions with Undo/Redo, gradients/3D depth/outlines/animations, follow-up linking, caption groups, non-teleporting mouse drag/block snap, multi-song timeline audio DSP with perceptual 0–100% live volume, optional 3D in-world synced lyrics, 1-click auto-open replay, 1-key `K` Camera Keyframe shortcut across all MC versions, `Keys & Guide` tab, events/moments jumping, read-only guard on originals) | ✅ Done (`0.7.4`, built & remapped for all 4 MC versions; installed across all 5 Flashback instances) | `companion/`, `mcsm/fbpanel.py`, `mcsm/flashlink.py`, `mcsm/cli.py`, `mcsm/gui.py` | `companion/README.md`, `docs/MONTAGE_ROADMAP.md`, `docs/PROBLEMS_AND_SOLUTIONS.md` |
| Montage Project manager & Multi-Song Stitcher + Native Find Moments Studio: named projects (`2026 Montage`, `2025 Montage`), clip pipeline (`Shortlisted` → `Safe Copy` → `Exported (.mp4)` → `Done`), continuous multi-song chapters, cross-version normalization & transitions, DaVinci Resolve `.fcpxml` timeline export, streamlined 5-tab desktop app with native zero-browser timeline & 1-click `Watch in Flashback` | ✅ Done (`mcsm montage` + Find Moments & Montage tabs; ffmpeg render, Resolve XML & GUI tested) | `mcsm/montage.py`, `mcsm/moments.py`, `mcsm/videojoin.py`, `mcsm/cli.py`, `mcsm/gui.py` | `docs/MONTAGE_ROADMAP.md` |
| Camera keyframes in the editor (0p phase 2): Flashback's interpolation (centripetal Catmull-Rom SMOOTH, eases, HOLD), keyframe row on the timeline, fly camera, add/move/delete/type keyframes, snap to beats, undo; written into the copy's edit only | ✅ Done; tried on the owner's edit (13 keyframes, added one by flying, undo/reset, original file untouched) | `worldtext.camera_at`/`apply_camera`/`set_camera_track`, `videotext.scene_for_match` (`camera_override`), `videoeditor.py` (`/api/camera` with keyframes), `videotext.html` | `docs/VIDEO_TEXT.md` |
| Music in the editor: song plays along, tempo detected, beats on the timeline; song on Flashback's AUDIO track of the copy's edit + a marker per beat/bar; mixed into the made video | ✅ Done; checked in the page on the owner's clip (song in sync) and in tests; not yet opened in Flashback | `mcsm/videomusic.py`, `videotext.py` (`make_items_in_world`, `burn_in`), `videoeditor.py` (`/api/music`, `/api/beats`), `videotext.html` | `docs/VIDEO_TEXT.md` |
| Editor extras: opacity, rotate, facing (camera / upright / fixed like a sign, turn, tilt), 3D depth, italic, underline, rise and slam animations, chained follow-ups with any gap, "lasts" seconds, pictures on the video (opacity, rotate, fade/rise); app Videos tab now only picks the video | ✅ Done; on-screen results checked frame by frame with ffmpeg; in-world rotation/facing/3D/rise not yet seen in Flashback | `worldtext.py` (`translation_of`, `quaternion_of`, `with_depth`, `transform_packet`), `videotext.py` (`resolve_times`, `image_filters`), `videoeditor.py` (`/api/image`), `videotext.html`, `gui.py` | `docs/VIDEO_TEXT.md` |
| In-app updater: test builds (public `latest-build` pre-release) or stable releases; startup check once a day; SHA-256-verified download; silent install that reopens the app | ✅ Done; first end-to-end update not yet tried | `mcsm/updater.py`, `gui.py`, `.github/workflows/build-installer.yml`, `installer/mcsm.iss` | `docs/INSTALLER.md` |
| Build timelapse view: the build's real world in 3D, look around, preview, camera automatic / own views (gliding) / set in Flashback; parts under 2 s left out; join exported parts with music | ✅ Done, the view and join not yet tried by the owner | `mcsm/world3d.py`, `mcsm/assets/web/map3d.js`, `mcsm/timelapse.py`, `mcsm/videojoin.py`, history viewer, `mcsm timelapse-join`, Videos tab | `docs/HISTORY.md` |
| Changes between backups: builds, map art, digging found by comparing each backup's ground with the one before; Changes toggle on the history map, change moments, building moments confirmed | ✅ Done, checked on the owner's 15 backups (26 change moments, 86 builds confirmed) | `mcsm/changes.py`, history viewer | `docs/HISTORY.md` |
| Loading bar with Cancel; loaded server/world remembered between runs and reopened at start; history page loading card | ✅ Done | `mcsm/progress.py`, `mcsm/loadcache.py`, app, history page | README |
| Ignored players (never supposed to join), left out everywhere | ✅ Done | `mcsm/ignore.py`, `mcsm ignore`, Ignored players… | README |
| Exact playback of all recordings on one world clock (movement, looks, mobs, items, blocks as they were at that moment), free camera, spectate, Relive, inventories, dev mode | ✅ Done; many details wait for the owner's look (see *Ready for the owner to test*) | `mcsm/paths.py`, `protocol.py`, `moment.py`, `history.py`, `assets/web/history.html` | `docs/HISTORY.md`, `docs/PARITY_LOG.md` |
| Viewer parity with the game (mob models and animations from the client jar, block entities, particles, HUD, weather, graphics levels) and the game's sounds, music and ambience | ✅ Ongoing, round by round | `mcsm/mobmodels.py`, `mobanims.py`, `blockmesh.py`, `sounds.py`, `history.html`, `map3d.js` | `docs/PARITY_LOG.md` |
| Ledger database: blocks at any moment, who built what, griefing and accident finder, activity heatmap | ✅ Done; heatmap confirmed by the owner | `mcsm/ledger.py` | `docs/HISTORY.md` |
| Moods and more moment kinds (celebrations, sad moments, biome firsts); version band on the timeline | ✅ Done | `mcsm/moods.py`, `history.py` | `docs/HISTORY.md` |
| Year in review (server and player pages, share pictures, filtered export) | ✅ Versions 1-2 done | `mcsm/review.py`, `assets/web/review.html` | `docs/HISTORY.md` |
| Shot for Flashback (plan a camera shot in the viewer, send it to the best recording), Prepare ahead, Watch in Flashback | ✅ Done, not yet confirmed by the owner | `mcsm/shot.py` | `docs/HISTORY.md`, `docs/WORKFLOW.md` |
| Join videos with transitions and music; title animations | ✅ Done; in-world title animations not yet seen in the game | `mcsm/videojoin.py`, `worldtext.py` | `docs/VIDEO_TEXT.md` |
| Timelapse Phase B (block-by-block from world snapshots) / Phase C (from replay packets) | 📝 Designed | n/a | Backlog #1 |

## Backlog (feature requests and ideas)

New requests go here in full (the owner's words, a design, open questions). Once an item is built, its
long text moves, unchanged, to `docs/BACKLOG_DONE.md` under the same heading, and a short entry stays
here (what was asked, status, what is still open). Item ids (0b, 0zd...) are kept: other documents use them.

### Open or partly open (in priority order)

#### 0zi. Owner's reports, 2026-11-30 (open, next)

- "when swimming the first person and third person is not accurate": built (not yet confirmed by the owner): the
  water over the shield (the hand pass); swimmers' eyes 0.4 up in first person (Relive and Spectate); third person:
  the body moved a block back along itself (PlayerRenderer's translate(0, -1, 0.3)), HumanoidModel's swim stroke
  (arms round in 26 steps of the walk cycle, legs fluttering 0.3 cos(walk / 3), the head -45 degrees), easing in
  0.09 a tick.
- "bow holding is wrong in first person, arrows dont move correctly after being launched": built (not yet confirmed):
  spectating in first person showed no hand (the player's own body was hidden or, without their detail, seen from
  inside); now Spectate's first person draws their first-person hand as Relive does (`SPECFP`). Arrows were flown
  from their launch with the newest velocity; now from the last position the server sent, the velocity replaced at
  each update, as the game's client.
- "is relive a reconstruction of the chosen player, is it possible to extend relive moments": answered (yes, rebuilt
  from the recording and the backups). Owner chose "play on past the end": built (`reliveGoesOn`: at the end, another
  30 s while the player is recorded, their detail or their recorded path; waits up to 10 s for the next stretch to
  load; ends as before when they're gone). Checked: the decision in each case; not yet on a real memory (the
  recordings' detail was being read again).

#### 0q. A native Flashback add-on instead of the bridge (raised 2026-11-22)

**Raised again 2026-11-23** after the owner tried *Flashback (real)*: "it just doesnt look great, its got some
syncing issue anyways, so lets just modify the flashback mod so we get everything we want, of course also add
backups for my original files / or dont work on the orignals just make a copy".

**Licence (checked 2026-11-23):** Flashback is "All rights reserved. Do not redistribute" (custom licence, no
API, no outside contributions). So **no fork or changed Flashback**: only our own separate mod, our code only,
working with Flashback while the game runs (as mcsm-link does now). Fine for the owner's own use; sharing such an
add-on publicly would be a grey area (not legal advice).

**Design (Fable, 2026-11-23)** (Flashback's class/method names to be checked against its jar first):
- **One mod**: mcsm-link grows into the add-on. One fail-safe hook (a Mixin at the end of Flashback's per-frame
  editor-UI drawing, `require=0`, errors disable the panel) draws an **"MCSM" ImGui panel inside Flashback's
  editor**; everything else by reflection, checked once at start into a capability list shown in the panel
  ("texts: ok, markers: unavailable"). Built against the owner's Flashback jar, never bundling it.
- **Data**: files are the truth: the app writes `flashback/mcsm/<replay-uuid>.json` (texts, music, beats, events,
  camera recipes); the add-on watches it and writes back atomically. The local HTTP stays for status/nudges; the
  picture stream is retired as the main view.
- **Live texts**: client-only text displays in the replay's world, placed every frame from the replay tick (seeks
  wipe entities), all our animations ported from `worldtext.py` (tested against shared example values); they show
  in the real picture and (to be checked) in Flashback's export. Baking into a copy stays as the way without the
  add-on.
- **Safety: never the originals.** "Edit a copy" makes "<name> (mcsm)" (new id, copied edit); a registry
  (`flashback/mcsm/registry.json`) lists the app's copies and the add-on only writes to those (read-only banner
  otherwise); versioned backups of every edit (`editor_states`) before any write (last 30 + one a day), with
  restore when the replay is closed; recordings are never changed in place, and the library copy is checked
  before making a working copy. Flashback rewrites an open edit from memory: never write an edit while it's open.
- **Order**: 1. events/moments list in the panel, click to jump, beat/event marks; 2. live texts with all
  animations; 3. snapping to beats/keyframes; 4. music (the app still writes the audio track and baked sound);
  5. camera recipes for transitions (orbit, whip, momentum, then foreground sweep), written into the copy's edit
  while the replay is closed.
- **Pitfalls**: Flashback updates (pin tested versions; unknown version = self-test, read-only), performance (no
  reflection lookups or file I/O per frame, cap text entities), testing without the game (animation/schedule
  code free of Minecraft classes, unit-tested; a self-test command logs which hooks work).
- **Recommended first stage**: app: copy registry, versioned edit backups + restore, the per-recording file; add-on:
  the fail-safe panel with the events/beats list, click to jump, and the read-only banner.

**The ask (after trying the real view):** "tried it its not great, lets just make a mod for flashback so"
… "instead of using a bridge for flashback is it possible to make it all native or what do you think."

**Why:** the browser editor + link mod streams pictures between two programs; the owner finds it
clunky and it costs resources. Inside Flashback everything is already there: the real picture, real
playback, its own camera tools and export.

**Proposed design:** the companion mod grows into a **Flashback add-on**: an extra "Minecraft Server
Master" window inside Flashback's own editor (Flashback draws its editor with ImGui; the add-on adds a
window in the same frame through a small mixin, since Flashback has no plug-in API).
- **Events**: the server's history for the open recording (chat, joins, deaths, advancements, the
  "important events" of 0r) as a list and as marks on Flashback's timeline; click = jump there.
- **Texts in the world, live**: add / move / edit the same texts as the app's editor (lines, size,
  colour, border, animation, place, follow a player) and see them in the real picture immediately (the
  mod spawns the text displays in the replay's world on the client); "Save" writes them into the
  recording copy the same way the app does now, so exports include them.
- **Music**: choose the song, see beats on Flashback's timeline (markers), snap camera keyframes to beats.
- The app keeps the library, the history, the event finder and the project files; the add-on reads a
  small per-recording file the app writes next to the replay (events, texts, song), so no live bridge.
- **Risks:** Flashback internals change between versions (the add-on must be checked against each
  Flashback update; it fails safe and only disables its window); ImGui-in-Flashback work is Java.
- **Open questions:** which first inside Flashback: events, texts or music? Keep the browser editor for
  on-screen texts/pictures on finished videos (it works without Minecraft)?

#### 0zh / 0zb. Viewer parity with the recordings (ongoing)

Owner: "do a 1/1 parity check" (2026-11-24). Fable's first plan (0zb, steps 1-8: entity data, time and
weather, riding, held items and armour, textured mobs, blocks as they were at that moment with live changes,
dropped items, chat bubbles) is built. Every round since is in `docs/PARITY_LOG.md` (newest first; add new
rounds at its top). What is still approximate: see *Known gaps* below.

#### 1. Activity-aware timelapse of an area (requested 2026-11-19): Phase A built, B and C not

- ✅ Phase A (`mcsm timelapse`, `docs/TIMELAPSE.md`): areas, activity windows, 3:00 target or fixed speed,
  Flashback copy with markers + editor timeline, date/time SRT, chapters. Owner's decisions: Flashback-first;
  3 minutes as an option. The owner's first timelapse worked (2026-11-22; see 0u).
- 📝 Phase B (designed): the build growing from world snapshots: compare the area's blocks between
  successive backups (full block decoding), show added blocks by snapshot and bottom-up within one, export a
  browser-rendered video or image sequence. Accuracy = the time between backups.
- 📝 Phase C (research): the exact order from the recordings' block-change packets. Much of what it
  needs exists now: blocks at a moment from recordings (`mcsm/moment.py`) and from Ledger (`mcsm/ledger.py`,
  every change with player and time).

#### 0h. Video projects and Flashback in launcher instances (2026-11-22): first part built

Built: launcher instances found with their Minecraft version; exports go to the matching instance;
`mcsm library add-projects` / `projects`. **Still to do:** projects on the history timeline, "open in
Flashback" (copy recording + editor state into the right instance, never overwriting), notes / upload status.

#### 0v. YouTube-style transitions and title animations (2026-11-23): steps 1-2 built

Built: join transitions (`videojoin.TRANSITIONS`, 13 kinds) and title animations (letters one by one, bounce,
flip, shake, gradient, halo). **Next: step 3, shots and "Split here".** In-world title animations not yet seen
in the real game.

#### 0w. End-of-year review (2026-11-23): versions 1-2 built

Built: `mcsm/review.py`, server and player cards, share pictures, filtered export; from Ledger: Biggest
builds, Builds and Disasters cards. **Still to do:** step 3 (moments, before/after maps, played-with), step 4
(heatmaps from recordings; a video version); maps aren't in the review yet. **Open questions for the owner:**
calendar year or the last 12 months as the default; are the privacy defaults right (no chat quotes in
exports, "played with" only on a player's own page, deaths shown); which players get a page; a video version
for the server's channel?

#### 0zd. Use the Ledger database (2026-11-23): uses 1, 2, 4, 5 built

Built (`mcsm/ledger.py`): blocks at any moment, who built what, griefing and accident finder, activity
heatmap. **Not built: use 3**, the year in review made exact from Ledger (blocks placed and broken per player
per day, mobs killed with times, chests opened, "played with" from building side by side).

#### 0y. Versions on the history timeline (2026-11-23): version band built

**Still open:** the video editor's warnings for recordings whose version has no Flashback on this PC or no
in-world-text support (only 26.1-26.3). Still to check: positions per protocol and terrain / changes across
the 1.21 → 26 boundary (block renames could look like changes).

#### 0za. Recording like Flashback, in the history viewer (2026-11-23): built as "plan here, render in Flashback"

Built: free camera, spectate, dev mode, Show panel, Shot for Flashback (`mcsm/shot.py`), Prepare ahead,
`docs/WORKFLOW.md`. **Kept as a proposal:** recording in the viewer itself (camera keyframes, frame-by-frame
canvas capture to WebM, then ffmpeg). Open questions: resolution and frame rate (1080p60?); text and music
from the video editor; should highlights also be listed among the moments?

#### 0ze. One combined recording of everyone (raised 2026-11-23)

**The ask:** "is it not possible to just combine all the recordings as one and play that".

**Answer.** In the history viewer, that is what exact playback already does: every recording running at a
moment, on one world clock, everyone at once. A combined **Flashback** replay (so the game itself films
anywhere) is possible in principle:
- All recordings come from the same server, so entity ids, chunk data and block changes agree.
- With the world clock they line up.
- A merged replay would take one recording as the base and add the others' chunk loads, entities, block
  changes and players.
- Each recorded player is the "local player" in their own file, so in the merged one they become ordinary
  player entities.

**Hard parts:**
- rewriting packets per protocol version;
- duplicates (the same entity or chunk from two recordings);
- size (several recordings' chunk caches);
- the base player's inventory and HUD;
- Flashback's own render distance.

About one to two weeks with research into the replay format. Until then, Shot for Flashback picks the best
recording for a shot automatically.

#### 0i. Discord chat on the timeline (raised 2026-11-22, for later)

**The ask:** "later on we can add a discord integration so we can line up what happens just like
using the chat system".

**Proposed design:**
- Read a Discord channel export (DiscordChatExporter JSON/CSV, no token needed) first; a bot that
  reads chosen channels can come later (needs a bot token, kept out of files and exports).
- Each message becomes an event (`discord`, with author, channel, time, text; attachments as links)
  on the same timeline as in-game chat: report, history viewer pins/"Happening now", video
  markers/subtitles. Discord names are mapped to Minecraft names (a small editable table; linked
  accounts like DiscordSRV when present).
- Privacy: only channels the owner picks; no user IDs or avatars stored; easy to exclude people.
- **Open questions:** which channels; a bot or exports; is DiscordSRV (or similar) on the server.

#### 0j. Server management log and guide (requested 2026-11-22)

**The ask:** "when managing servers there should be a history or guide so its easy to manage
everyone, add/remove mods or datapacks and understand what to do or when".

**Proposed design (in this app: it already has the whole history):**
- **Server log:** the changes between backups (`mcsm changes`) as a log, with the owner's own notes
  per change ("why Distant Horizons was removed"), stored in the library world (`server-log.json`),
  shown in the report and the history viewer. Planned changes can be added before they happen.
- **Checks on the newest backup:** mods built for a different Minecraft version than the server
  (version strings such as `+26.1.2` on a 26.3 server), two versions of the same mod, enabled
  datapacks whose file is missing, ServerReplay versions known to record no movement (3.4.0/3.4.1),
  very large mod data folders (Distant Horizons), client-only mods on the server.
- **Guides** with the server's own data filled in: updating Minecraft (back up, check each mod's
  version, ServerReplay/Flashback versions, test), adding or removing a mod or datapack (what
  happens to its blocks/items/data), and a "what changed since the last backup" summary to share
  with the players.
- Note from the owner: Flashback (Prism) shows warnings at start, likely from the HerosJourney
  datapack, that don't affect anything; a check could recognise datapack/mod warnings like this.
- **Open questions:** is a shared view for the other admins needed (a page in the library, or a
  Discord post together with 0i)?

#### 0n. Music beats over the landscape (requested 2026-11-22, for later)

**The ask:** "a music beats system that can hover over the mountains etc and is in sync with the
beats of whatever music i add".

**Proposed design:** use the existing beat detection (`mcsm/music.py`, beat grid of a song) to put
in-world elements over the landscape (text, glowing block/item displays, shapes) that pulse on each
beat: scale up and back (display interpolation), flash brightness, or appear in a rhythm. The beat
times are mapped to replay ticks through the edit's time mapping (timelapse included), so after
exporting in Flashback the pulses fall exactly on the beats; the app then adds the song to the video
with ffmpeg at the matching offset. Options: which song, where (in front of the camera / over a spot
on the map), what pulses, how strong, every beat or every bar.

#### 3. Other ideas (not yet requested in detail; confirm before building)

- **Ledger as a build-history source** (spotted 2026-11-20): the owner's server runs the Ledger
  block-logging mod, whose database records block changes with player and time. That would give
  true block-by-block timelapses (backlog #1 Phase B/C) and "who built/broke what" analysis
  without decoding replay packets. Needs the database file from the owner; note that selective zip
  reading skips `*.sqlite` today.

- Play back recorded tracks in the 3D viewer (time slider, speed control), e.g. "show
  last Saturday's session".
- Heatmaps: where people spend time (from tracks) and where they die (death messages + the
  `LastDeathLocation` in playerdata), overlaid on the 3D map and the HTML report.
- "Entered area X" events from tracks, as extra video markers in `mcsm sync`.
- Share the live map with friends on the same network (`--share`, bind to the LAN) or via a
  tunnel. Needs a security review first.
- More editor formats: Premiere Pro / Final Cut XML markers; DaVinci Resolve subtitle
  styling.
- macOS app bundle; code signing for the Windows installer (removes the SmartScreen warning).

### Built (short entries; the full request, design and results are in `docs/BACKLOG_DONE.md`)

Smaller things left open are noted per item. "Not yet seen / tried" items are also in *Ready for the owner
to test* or *Known gaps*.

- **0. Real-server findings** (owner's report, 2026-11-19): all eight fixed or closed. ServerReplay
  3.4.0 / 3.4.1 recordings hold no timeline (can't be recovered; lengths are estimated and the tools warn).
  Left: day time's new place in 26.1's `level.dat` not verified.
- **0b. Unified multi-backup archive + recordings map** (2026-11-19, "one unified glorious section"):
  backup merge, history viewer, other players' paths, terrain per backup all built. Left: the Nether's surface.
- **0c. Highlights for videos** (2026-11-21): built. Open questions: does Flashback accept a scene with only
  an export range (source suggests yes); should highlights also become markers in `mcsm sync` exports?
- **0d. One library for all saves and recordings** (2026-11-22): built. Open question: import Flashback's own
  replay folder automatically?
- **0e. Import a whole folder of backups, from any host** (2026-11-22): built.
- **0f. Minecraft versions, mods and datapacks over time** (2026-11-22): built (`mcsm changes`).
- **0g. Optional tidy of the original backup folder** (2026-11-22): built; not run on the owner's folder.
- **0k. Text on finished videos** (2026-11-22): `mcsm video-text`, then the live text editor and burn-in
  (see the feature table).
- **0l. In-app updater and versioning** (2026-11-22): built; not yet tried end to end (needs two published
  builds).
- **0m. Animated text** (2026-11-22): built; in-world animations not yet seen in Flashback.
- **0o. Full editor controls, music in Flashback** (2026-11-22): built (opacity, rotate, facing, 3D, chains,
  pictures; song on Flashback's AUDIO track + beat markers). Flashback has no add-on API (see 0q).
- **0p. Flashback editing inside the editor** (2026-11-22): phases 1-2 built, plus real blocks and the
  `mcsm-link` real view. Fable's advice (kept in the archive): retire the real-view bridge, freeze browser
  camera keyframing, keep the browser editor for finished videos; see 0q.
- **0r. Find the important events** (2026-11-22): moments finder built. Left: "together" counts players
  online, not who was in view. Open questions: which kinds matter most; how long before / after; one video per
  event or a compilation?
- **0s. The whole server history, start to finish** (2026-11-22): built as story mode.
- **0t. Quiet but busy: building, map art, searching** (2026-11-22): complete.
- **0u. Timelapse parts, own camera, ignored players** (2026-11-22): built. Open: Flashback's FOV isn't set
  (the preview uses 70); a moving camera with LINEAR keyframes in a timelapse is untested in the real game.
- **0x. More kinds of moments** (2026-11-23): celebrations, sad moments, biome firsts built (`mcsm/moods.py`).
  Left: gatherings from positions. Open question: is chat-based mood detection welcome (privacy)?
- **0z. Recordings played back exactly, all at once** (2026-11-23): world clock and exact playback built.
- **0zc. Shader-like looks** (2026-11-23): Graphics Off / Fancy / Ultra built. Not done: screen-space AO,
  bloom, reflections of the world itself.
- **0zf. Relive a moment, a loading effect, inventories** (2026-11-24): all built. Not done: the shadow pass
  doesn't follow the build-in rise.
- **0zg. Better recordings and data from the server** (2026-11-24, advice, nothing to build): the owner's
  setup is fine. Recommended in ServerReplay's config: `optimize_explosion_packets: false`,
  `ignore_sound_packets: false`, `include_resource_packs: true`; leave `ignore_light_packets` on. Optional: a
  daily copy of `Main_world/players/`, a chunk recording of the main base. Found in the backups, not used yet:
  `DistantHorizons.sqlite` (far terrain), `scoreboard.dat`.
- **0zj. Sound** (2026-11-30): built (`docs/PARITY_LOG.md` round 60 and later). This server's recordings hold
  no sound packets, so sounds are made as the game's client makes them, from what was recorded.
- **2. Flashback editor integration** (2026-11-19): markers (`mcsm flashback`) and editor timelines built.

## Decisions log

| Date | Decision | Why |
|---|---|---|
| 2026-11-18 | Python stdlib only, no runtime dependencies | Runs anywhere; easy to bundle into an installer |
| 2026-11-18 | All times stored as UTC; log local time converted via offsets learned from advancement files | Log lines have no time zone; advancement timestamps do |
| 2026-11-18 | HTML report is one self-contained file | Works offline and can be shared by sending one file |
| 2026-11-18 | "Music sync" interpreted as beat grid + alignment + snapping | Owner's message was brief; confirm if they meant something else |
| 2026-11-18 | Windows-first installer (Inno Setup), built in CI | Owner is on Windows; no Windows machine in the dev container |
| 2026-11-19 | Live map uses RCON + downloaded terrain instead of a server plugin | No mods needed; fits the app. BlueMap documented as the polished alternative |
| 2026-11-19 | Flashback start time decoded from the first `real_time_clock_optional` action | Flashback `metadata.json` has no start time |
| 2026-11-19 | Timelapse targets Flashback's editor first (owner confirmed) | Owner prefers editing in Flashback |
| 2026-11-19 | Flashback outputs are always a *copy* with a new replay uuid; never overwrite an editor_states file | Protects the owner's original replay and existing edits |
| 2026-11-19 | Timelapse default: fit 3:00, each idle gap 0.5 s, never slower than real time | Owner asked for "3 minutes as an option" |
| 2026-11-20 | Several backups → one history: events de-duplicated by (time, type, player, text); newest backup's stats; every backup kept as a snapshot | Owner's backups overlap and span versions |
| 2026-11-20 | Zip backups are read selectively; replays become metadata stubs until needed | Real backups are 15+ GB, mostly region files |
| 2026-11-19 | Player/dimension folders are found by known paths first, then by searching the world folder | Survives future layout changes (26.1 moved everything) |
| 2026-11-19 | Releases are published from GitHub's web UI (`release: published` trigger) | Session git access can't push tags |
| 2026-11-21 | History viewer positions come from Flashback's version-independent `move_entities` action, not version-specific game packets; only the recorded player is tracked for now | Works for every Minecraft version without packet decoding; identifying other entities needs per-protocol work |
| 2026-11-21 | Decoded paths are cached as `.jsonl` in the live-map track format (`%LOCALAPPDATA%\mcsm\paths`, keyed by file name + size + mtime) | Instant later runs; the same files feed `mcsm timelapse --tracks` |
| 2026-11-21 | Terrain: partial NBT scanner + process pool (≤ 8 workers) + per-region tile cache in `%LOCALAPPDATA%\mcsm\terrain` | Full decoding was ~90% of the time; 16 cores were idle; repeat runs should be instant. Output verified identical to the full decoder on real regions |
| 2026-11-21 | "Edit" in the unified view = highlights for videos (owner's choice); export = per-recording Flashback copies with markers + one export-range scene per highlight, plus a CSV clip list | Flashback-first (owner's editor); every point of view is offered; the CSV covers other editors |
| 2026-11-21 | Highlights live in `Documents\mcsm-highlights\<world>.json`, not in a cache | They are the owner's work: visible, backed up, independent of loaded backups |
| 2026-11-21 | The local server accepts POSTs only with an `X-MCSM` header and a same-origin (or no) Origin | Stops other websites from changing highlights through the browser |
| 2026-11-21 | Strip the `System chat: ` prefix (26.3) before classifying log lines | One change fixes joins, deaths, advancements and commands |
| 2026-11-21 | Other players in recordings are recognised by UUID in the add-entity packet, with per-protocol packet ids found in real files | Only two version-specific numbers instead of a full packet decoder; a wrong guess can't mislabel anyone because the UUID must match |
| 2026-11-21 | A player's own recording wins over "seen in someone else's" within 2 s | Their own is exact; mixing both made trails zigzag |
| 2026-11-21 | Region seams are stitched in the browser, not by resampling on the server | Tiles stay independent and cacheable per region; the page joins neighbours as they arrive |
| 2026-11-21 | Web servers don't set SO_REUSEADDR on Windows | There it lets a second server silently take a busy port |
| 2026-11-21 | Players are one person per uuid: old names (from `UUID of player` log lines / `formerly known as`) fold into the current name; `names_seen` keeps the old ones | A renamed player showed up twice on the real server |
| 2026-11-22 | Terrain per backup: "follow the time slider" shows the first backup saved **at or after** the slider time (after the last: the newest) | It contains everything built up to that moment; "the last backup before" showed the May world for almost all of May–November on the owner's server |
| 2026-11-22 | Terrain layers share tiles by key (file name + size + mtime + step); older backups are built after the newest, one at a time | Unchanged regions are read once (595 of May's 1,158 on the real backups); zip backups are unpacked one at a time to limit disk use |
| 2026-11-22 | Library import defaults to hard links on the same drive (else copy); recordings move out of the backup folders into one per-world `recordings` folder | No extra space and instant; the originals stay intact and can be deleted later; each recording stored once |
| 2026-11-22 | Library backups are named and de-duplicated by snapshot time (last-played / latest.log); worlds matched by level name + seed | Importing the same download twice does nothing; a reset world gets its own folder |
| 2026-11-22 | Archive member names are made Windows-safe (`:` → `_`) when unpacking `.tgz`/`.zip` | ServerReplay's `Recordings for: NAME` folders can't be created on Windows |
| 2026-11-22 | Backups are recognised by content, not by hosting company | Hosts change formats and many share the same panel; what matters is server root vs world-only vs archive |
| 2026-11-22 | Two backups within 2 s of each other count as the same | `.zip` stores times to 2 seconds; a zip and a folder of the same world differed by 0.3 s |
| 2026-11-22 | Library safety rules after an independent review: backups are built in `.partial-*` and renamed when complete; copies go through `*.part`; walks raise on unreadable folders; long-path prefixes on Windows; a same-time copy is skipped only if the stored one is at least as complete | A failed or partial import must never look like a finished backup, and nothing may be silently left out of 600 GB |
| 2026-11-22 | "Import a whole folder" and added recordings always copy (Move only when chosen and confirmed for recordings) | The owner's originals must never change; Flashback's live replay folder shouldn't share data with the library |
| 2026-11-22 | Tidy never deletes: duplicates are moved aside on the same drive with an undo log | The owner wants originals untouched by default; deleting stays a human decision |
| 2026-11-22 | Mod changes are matched by mod id (else file name without version); dated "between backup A and B" | The files don't record the day a mod changed |
| 2026-11-22 | The Flashback folder for a recording is the launcher instance with the recording's Minecraft version (else the most recently used) | Flashback opens a recording only in its own version; the owner keeps one instance per version |
| 2026-11-22 | The library remembers each imported archive's path, size and date | Re-scanning a 600 GB folder must not unpack everything again to find the one new backup |
| 2026-11-22 | A finished video is matched to its Flashback scene by length; time mapping follows Flashback's TIMELAPSE rule from its source (pairs with rising `ticks` only, else normal speed) | Matched the owner's two exported videos to 0.05 s; no need to ask which edit made which video |
| 2026-11-22 | In-world text = Minecraft text display entities written into the snapshot of every chunk file of a replay copy; ids/layouts taken from the version's own server jar (data reports + the game's packet codecs) | Real 3D text with lighting and occlusion; byte-exact with the game, no guessing per version |
| 2026-11-22 | A video's edit may have changed after exporting: edits saved after the video whose export start fits are offered as "probable", with the range that gives the video's length | The owner lengthened the welcome clip's edit after exporting it |
| 2026-11-22 | Text borders in the world are black text displays just behind the text | Text displays have only a drop shadow; the owner wanted white blocky text with black borders |
| 2026-11-22 | Test builds for the updater go to a public pre-release `latest-build` (fixed file name + build.json with SHA-256) | Actions artifacts need a GitHub sign-in to download; the app must update without one |
| 2026-11-22 | The real view is a live MJPEG stream from the mod, and playing is done by Flashback with the mod following the editor's camera path; scrubbing sends one view per change | Fable's advice after the owner found per-frame request/PNG round trips "extremely slow" (3-4 game frames per editor frame, PNG encode, a seek per frame) |
| 2026-11-22 | The camera is seen from 1.62 blocks above a CAMERA keyframe's position (`worldtext.eye_at`); keyframes stay as Flashback stores them | Flashback puts the spectator player at the keyframe (player.snapTo), so the picture is from its eyes; found when the block preview put the camera inside the ground |
| 2026-11-22 | Block textures are read from the Minecraft client jar installed on the PC, never bundled or downloaded | Mojang's assets can't be redistributed; every owner has the game |
| 2026-11-22 | The companion mod uses Flashback only through reflection and has no build dependency on it | Flashback has no API; this keeps CI building without Flashback's jar and survives Flashback updates that keep the names |
| 2026-11-22 | The mod's link server listens on 127.0.0.1 with a random token in the instance's config folder; the app proxies frames so the page never sees the token | Other programs/websites on the PC can't drive the game or read the screen |
| 2026-11-22 | The song goes on Flashback's AUDIO track as a copy kept in the app's folder (cut/converted to .ogg with ffmpeg when it should start part-way); beat markers are replay markers named "♪ …" | Flashback stores only a file path per audio keyframe; a copy keeps the edit working when the original song moves |
| 2026-11-22 | All text controls live in the live editor; the app's Videos tab only picks the video | Owner: "remove the options for adding text through the app since now we have a live editor" |
| 2026-11-22 | Turned texts in the world turn about the middle of the whole text: translation = P - R(P) + R(offset) | The display's own pivot is the text's foot; a multi-line title must turn as one |
| 2026-11-22 | No companion mod inside Flashback for now; music via Flashback's own AUDIO track + beat markers proposed instead | Flashback has no add-on API and a hard-coded keyframe format (from its source) |
| 2026-11-19 | Options that take negative values (`--area`, `--camera`, `--music-start`...) are rewritten to `--opt=value` before argparse | `--area -100,...` was mistaken for an option |
| 2026-11-23 | Mob models are read from the installed client jar's model code by a bytecode interpreter, not hand-made or bundled | Exact for every mob and version, no Mojang code or assets shipped; 26.1+ jars aren't obfuscated |
| 2026-11-23 | Blocks at a moment come from each recording part's own snapshot plus its stream, merged across recordings by world clock; backup elsewhere | Flashback re-snapshots every 5-minute part, so no year-long tracking is needed; an old snapshot is worse than the backup |

## Ready for the owner to test

Things built and checked here that need a look in the real game or by eye (newest first). **Owner, 2026-11-30: "if
theres anything you told me to check and i havent answered consider it not done"**: nothing on this list counts as
done until the owner confirms it; say so when reporting, and keep each item here until then.
- **Native Flashback MCSM add-on (`mcsm-link 0.3.0`, 2026-12-07):** install into `Flashback 26.1.2` (or `26.2`),
  sync events (`mcsm flashback-panel write` or Videos tab → *Sync events to Flashback*) and optionally attach a song
  (*Attach music to replay…*). Open a replay in Flashback: check the **MCSM** menu & panel, click **+ Place where I'm
  looking** (verify the caption stays planted in 3D space as you fly around it and appears in a short test export),
  click events/moments to jump, and verify music plays in sync with export time even over timelapse stretches.
- **Physical gatherings & moments triage (2026-12-07):** in the History viewer's Moments tab, try the *gatherings
  (3+ players)* filter and the *Keep / Maybe / Skip* triage buttons + triage filter.
- **Loose ends:** the block outline fitting slabs, carpets, doors, torches; the attack indicator under the
  crosshair after hitting or switching items; eating, drinking and burping, bows and throws, arrows landing.
- **Idle fade, creepers:** while playing, leave the mouse still for 3 s: the panels disappear (any movement brings
  them back); creepers hiss when they start to swell.
- **Death:** a player who dies tips over, then vanishes in a puff (name too) until they respawn.
- **White view (owner: "why is it so white sometimes"):** after the player you watch through went under water,
  into powder snow or lava, or had blindness or darkness, that fog stayed (pale or short) until the sky next
  changed; it now goes the moment they're out. Tell me if it still happens, and when (Relive or Spectate, Fancy or
  not, after water or snow, daytime in the open).
- **After the seventh audit:** the app keeps working after something goes wrong when a job finishes (it used to
  stay busy); a time zone like -05:00 works in Report, Export and the History viewer (it closed the app); loading
  another server stops the history viewer first (it lost its files); no square holes in the timelapse view's and
  the video editor's 3D ground; a failed or cancelled Flashback copy leaves no big part file; `world-text -o` never
  replaces a file that isn't its own copy.
- **After the sixth audit:** in creative no experience bar or level, in spectator no hotbar (as the game); a damaged
  recording no longer stops the blocks at a moment showing (the other recordings and the backup serve); effects
  and mob animations always from your newest game, not an older one installed later; a Ledger log copied while it
  was being written is read again later instead of never.
- **After the fifth audit:** a player's own skin always shows (two downloads at once no longer fail); spectators
  stay see-through after their skin arrives; in creative or spectator the HUD has no hearts, food, armour, air or
  experience (as the game); the viewer stays smooth with many name plates and a busy scoreboard.
- **After the fourth audit:** mobs seen after someone was hurt in a recording are the right mobs again (since
  2026-12-06 some were dropped or named after damage types: in one recording 6 pigs and 2 cows came back); a damaged
  recording no longer stops the others being read; mobs that died just before you jump in no longer reappear for a
  few seconds; the viewer refuses requests from other websites.
- **After the third audit:** players and mobs standing still no longer blink out (and first person no longer
  snaps) every ~40 s; another dimension's freshly changed blocks no longer stay on screen; blocks placed just before
  a window reload don't vanish; block changes before a death or a portal trip are shown; a 2 x 2 piston door's four
  pistons all heard; a door placed sounds placed, a door used sounds opened or shut (villagers' doors too);
  Relive gives back Spectate or the free camera when it ends.
- **After the second audit:** a jukebox's song plays to its end (it stopped after ~40 s) and is heard when you
  arrive mid-song; mobs keep their own voice the whole time; no white cubes over fresh blocks after each 2-minute
  rebuild; a door shut sounds shut (not "placed"); rain heard again after rewinding; ender chests and shulker boxes
  with their own lid sounds; a block placed sounds once even when two recordings saw it.
- **After the audit:** cave sounds, the Nether's and under water's odd sounds and mobs' idle calls now happen at
  60 fps (they never did); a door seen by two recordings no longer also sounds "placed"; sounds heard again after
  rewinding; jukeboxes at the same loudness as other sounds; music and ambience follow the player in third person
  too; Automatic never saves its lowered settings. Decorated pots with their neck.
- **Shulker boxes:** drawn as the game draws them (the shulker's base and lid, in each colour's own texture, the lid
  turned the way the box faces) instead of a plain cube. Terrain is built again once (block version 20).
- **Mobs' voices:** wolves (puglin, big, cute, grumpy, sad, angry), pigs (big, mini), cows (moody), chickens
  (picky) and royal cats sound as their own voice; and a pig, cow or chicken with a non-default voice but the default
  look is drawn with its right look (it was read as a warm one).
- **Hurt sounds by cause:** at 1x, a player burning (fire, lava, magma), drowning, freezing, in a berry bush or hit
  by thorns sounds as in the game; a fall that hurts also lands with its thud.
- **Blocks and skins as the game picks them:** grass, dirt, sand, stone, netherrack and other blocks with several
  models turned or varied per block exactly as the game does (no more uniform fields); swamp grass in the game's two
  greens in patches; players without their own skin in the same default skin (and arm width) the game gives them.
  Terrain is built again once (block version 19).
- **Ambience:** Relive or Spectate someone: cave sounds after a few minutes in the dark, the Nether biomes'
  background loops and odd sounds, under water's hum and its going-under / coming-up sounds; the dragon's own music
  in the fight.
- **Music:** Relive or Spectate someone and the game's music starts about 5 s in, chosen by where they are (biome,
  Nether, End, under water, creative); the Music slider by Sound. It stops when you stop watching as them.
- **No cube flashes:** a door opening, a torch, slab, fence or flower placed no longer shows a whole cube for a moment
  before its chunk is redrawn.
- **More sounds:** at 1x, fireworks launching, bursting (far-off ones' own echo) and twinkling; bells rung;
  pistons pushing and pulling; a totem of undying going off; iron golems', ravagers', hoglins' and wardens' blows,
  evoker fangs snapping; wolves shaking themselves dry.
- **Jukeboxes and event sounds:** at 1x, a jukebox playing its disc (picked up mid-song if you jump in, stopped when
  the disc comes out or you pause); dispensers, crafters, anvils, smithing tables, grindstones, brewing stands,
  composters, zombies banging on doors, ghasts, blazes, withers, mobs converting, trial spawners, vaults, dripstone.
- **Doors, levers, pets, shelves:** at 1x, doors, trapdoors and gates opening and shutting (wood, iron, copper,
  bamboo, cherry, nether wood sounds), levers and buttons clicking, instead of a "block placed" sound; baby cats and
  wolves sitting in the game's baby pose; items on shelves at the game's size and place.
- **Automatic (slower computers):** Rendering > Automatic (on by default): if playing stays under about 25 fps it
  lowers resolution, graphics, shadows and block distance a step at a time, saying so at the bottom; your saved
  settings unchanged. A first visit on a computer without a graphics card starts at 50% resolution, Near, no shadows.
- **Stairs outline:** looking at stairs through a player's eyes, the outline follows the step (corners too).
- **Sounds on time:** at 1x, sounds heard as things happen (not a moment later), and hurt, breaking and explosions
  not lost when many footsteps and mob calls play at once.
- **Changes, arrows, speed:** a bucket's water (and any change) showing the moment it happens; no arrow in the
  face when watching through someone who shoots; the viewer running more smoothly while it plays.
- **Distance, Play, background:** distant blocks smooth (not crawling pixels); a highlight's Play working on the first
  press; no flashing grids in the distance while pieces load.
- **Scoreboard, teams:** only in a world whose server uses them (none in 15 of this server's recordings read):
  reliving someone, the sidebar on the right and team colours / prefixes on names.
- **Campfires, shelves, pots:** food cooking on campfires (a corner each), items on shelves, decorated pots with
  their sherds' pictures (52 in the November backup's trial chambers).
- **Block outline:** reliving or spectating in first person, the block they look at within reach outlined in thin
  black lines.
- **Fish, name plates:** tropical fish in their own shapes, colours and patterns (in a recording read again);
  reliving or spectating in first person: other players' names over their heads in the game's lettering.
- **Swimming, spectating, arrows:** someone swimming seen from outside (lying centred on where they are, arms
  stroking, legs fluttering, head looking ahead); reliving or spectating a swimmer in first person (eyes 0.4 up);
  spectating someone in first person drawing a bow (their first-person hand and bow, not their body from inside);
  arrows flying along their real path.
- **Relive plays on:** a memory goes on past its end while the player is still recorded (another half minute at a
  time; the bar and time grow), and ends as before when they log off or leave what was recorded.
- **Heads, render distance, caves, light:** players looking down with their head turned (no sideways tilt);
  Spectate / Relive showing only real blocks to the server's render distance (Prepare ahead once more first); following
  someone into a cave; mobs dark in caves and at night, lit by torches; the panels faint while playing.
- **Weather, fogs, night vision:** rain falling (and snow in cold biomes or high up) in a recording where it rained;
  reliving someone in lava, powder snow, blinded, in darkness (near a warden) or with night vision at night.
- **View angle, bed chat:** reliving in first person under Speed (wider) or Slowness (narrower); sleeping: the chat
  open with its box beside Leave Bed; rabbits' hops kicking up dust.
- **Skins:** MEZTKING with wide arms; players with thin-armed skins (Vakirath, D_HumanCrafter...) still thin; in
  first person (Relive), a thin-armed player's own arm thin.
- **Eyes, creakings, armadillos:** spiders', endermen's and phantoms' eyes glowing at night; a creaking's eyes lit
  while it's active, flinching when hit, crumbling when its heart is broken; a scared armadillo peeking out.
- **Riding, gateways:** reliving someone on a horse: its hearts where the food was, the jump bar where the
  experience bar was; an end gateway flashing its purple beam when someone goes through.
- **World border, wobble:** a recording where the border was moved (`/worldborder set` with a time): green or red walls
  moving; reliving in first person through a nether portal or with nausea: the view wobbling as in the game.
- **Wither skulls, clouds, crystal beams** (in a recording with them): a wither's skulls flying, a lingering potion's
  cloud and a dragon's breath, the End's crystals beaming at the dragon while it heals.
- **Heads, dragon heads, trial spawners:** skulls and heads on the floor at slanted angles; dragon heads (floor and
  wall) facing as in the game; trial spawners' flames and smoke in each state; a conduit's wind.
- **End portals, gateways, conduits, spawners:** a stronghold's portal (lit) and the End's exit portal and gateways
  show the starfield as in the game; a conduit in its prismarine frame under water shows its cage and eye; spawners
  give off smoke and flames when a player is near.
- **Chests:** single and double chests (latch in the middle), trapped and ender chests, facing every way, as the
  game draws them. **Coordinates:** the panel's position line, "Go to" (`x y z` / `x z`), F3. **Ring:** walking or
  flying a little way, the next pieces are already there.
- **Beds:** beds in houses look like the game's (pillow, blanket, legs) in older and newer versions' backups; no
  stray beds in fields when looking at a moment from before people travelled with beds.
- **Any world:** a hardcore world's backup (hearts, "Game Over!"); a world with a small world border (its wall
  when you get near).
- **Parity round 45:** worn tools and armour in the hotbar (their bars), golden absorption hearts (a golden apple),
  spawners in caves and dungeons (the little mob turning when someone's near), walking into a nether portal in
  first person (the purple swirl over the screen).
- **Relive like a video:** pause a memory, skip back and on (buttons and keys), drag the seek bar, change speed.
- **The game's lettering:** chat, titles, the action bar and the death screen in Minecraft's own letters in Relive.
- **Parity round 44:** bats in caves (hanging upside down at rest, flapping in flight); rabbits hopping; copper
  golems sorting items into chests; nautiluses swimming; no stray hearts round iron golems, wolves or rabbits.
- **Parity round 43:** sniffers digging and sniffing, a camel sitting down and standing up, armadillos rolling up
  and out, frogs croaking and jumping, bats flying, and (if recorded) wardens and breezes: all with the game's own
  animations.
- **Parity round 42:** someone with a parrot on their shoulder; parrots in their colours; armadillos rolling up
  when scared (and normal ones without a ball through them); sniffers digging and sniffing; a horse rearing.
- **Parity round 41:** the night sky in Fancy (the same stars as the game, turning through the night, fading at
  dawn); any moment in the End (its sky); an ocean monument with guardians attacking (their beams); an iron golem
  holding out a poppy to a villager.
- **Speed (both rounds):** the cherry grove on 24 May 2026 at 20:22 in the app's window while the real blocks load:
  the fps badge should stay much higher than the 6 fps seen before, pieces should arrive several at a time, and
  water, lava and fire should still move; blocks should look exactly as before.
- **Parity round 40:** relive Vakirath on 1 November 2026 at 18:14 (the "Eye Spy" toast top right); relive someone
  dying (the death screen, then gone when they respawn) and sleeping (the screen darkening, Leave Bed); players
  sprinting on grass (dirt bits at their feet), eating (crumbs), landing critical hits (stars).
- **Parity round 39:** an enchanting table (the floating book, opening as a player walks up), a lectern with a
  book, a bell being rung in a recording (it should swing away from the side hit), Crow_Shroom's beacon beam from
  near and far (and its colour through any stained glass), banners swaying.
- **Parity round 38** (not looked at on screen here): lightning in a storm (the bolt and the sky flash); fireworks
  (their colours and shapes); someone fishing (the line from their rod); end crystals on the End's pillars.
- **Parity round 37**: someone gliding with an elytra (leaning in, banking, wings spread), using a riptide trident
  (spinning along the dash), swimming (along their look), glowing (a white outline).
- **Parity round 36**: slimes squashing as they hop; bees' wings; phantoms flapping; shulkers in an end city (their
  colour, on walls and ceilings, peeking).
- **Parity round 35**: creepers about to explode (swelling, flashing), charged creepers; endermen carrying blocks
  and screaming; iron golems attacking; wolves shaking dry, tilting their heads; horses eating and rearing; ghasts
  shooting.
- **Parity round 34**: relive someone: effect icons at the top right after a potion or a beacon; hearts blinking
  when hit, green when poisoned; air bubbles under water; the item's name when they switch slots.
- **Parity round 33**: relive through their eyes: the view widening when they sprint, rolling when hit; flames on
  screen when they burn, the underwater tint, a pumpkin on their head, freezing in powder snow; the darkened edges
  at night or in caves. And the real blocks' textures again (round 32 had made them grey: fixed).
- **Parity round 32**: close up, water, lava, fire and nether portals should move as in the game; clouds drifting
  over the overworld at height 192 (white by day, dark at night, grey in rain).
- **Parity round 31**: relive someone through their eyes (V) holding something in their off hand (a shield, a torch,
  a totem): it shows at the bottom left, swings with that hand, a shield raised while blocking; a map with something
  in the other hand: held low in one hand.
- **Parity round 30**: shields held (now the game's model) and raised to block; a trident drawn back to throw (third
  person); spears in a hand; sheep eating grass (head down, wool with it); glow squids' glowing specks.
- **Parity round 29**: someone holding or throwing a trident; a spyglass in a hand, and reliving someone through
  their eyes while they look through it (the scope); drawing a bow or crossbow, raising a trident, in their eyes;
  snowy or desert villagers with a farmer's, fisherman's, fletcher's, librarian's or shepherd's hat; bees angry or
  carrying nectar (and dripping it); a jukebox started near someone ("Now Playing" in rainbow colours).
- **Parity round 28**: dev mode (the ` key) → "Search what happened": try a block, a player, "died", "angry",
  "Sleeping"; click a line. Relive someone through their eyes while they walk (the view bobs), eat, or switch items;
  an empty hand (their arm from the right). A wild wolf attacking (its angry face). A boss bar if a recording has
  the dragon, the wither or a raid.
- **Parity round 27**: relive someone: the action bar above their hotbar ("You can sleep only at night"...),
  titles in the middle, and the server's messages (deaths, joins, "Respawn point set", command replies) in the
  chat, in their colours. Mobs: the puff when a killed mob vanishes, hearts when breeding or taming, villagers'
  particles, blaze smoke and enderman specks. In the nether: ash and spores in the air. (Recordings are read once
  more the first time.)
- **Parity round 26**: a player or mob under a potion effect (or near a beacon) should give off swirls in the
  effect's colour, starting and stopping with the effect; Hard difficulty spiders with effects near you too.
  (Recordings are read once more the first time: a short wait.)
- **Parity round 25**: play a recording near torches, candles, campfires, furnaces, lava, a nether portal, cherry
  trees, or in the rain: the flames, smoke, pops, drips, falling leaves and splashes the game makes up should be
  there, about as often as in the game. (Tiles are built once more the first time: a short wait.)
- **Parity round 24**: Relive someone through their eyes (V): their held item at the bottom right (and swinging),
  their bare arm when their hand is empty, a map held up in both hands.
- **Parity round 23**: map art and framed maps during playback should show as they were then (e.g. a map being
  filled in by someone walking with it, then framed).
- **Parity round 22**: fishing (splashes, the bobber's wake), sword sweeps and the hearts when someone hits a mob.
- **Parity round 21**: an admin in spectator mode (just a see-through head); anyone resized with /attribute.
- **Parity round 20**: enchanted armour and tools shimmering (players' and mobs'); armour trims if anyone wears them.
- **Parity round 19**: items flying into players as they pick them up; experience orbs; sand or gravel falling; lit
  TNT flashing; a totem of undying going off.
- **Parity round 18**: a piston pushing blocks (they should slide with the head), e.g. a door, a flying machine, a
  farm that pushes blocks. Vakirath's pumpkin farm (2 June 21:06 UTC near 4734, 64, 337) shows the heads.
- **Parity round 17**: boats: someone in a boat should sit in it on the water, paddles rowing when they row (e.g.
  Vakirath, 21 March 21:13 UTC).
- **Parity round 16**: copper golems near MEZTKING's base (around 228, 179, -798; one exposed, turning green) on 18
  November 18:10 UTC; the copper golem statues near 112, 97, -656 and 228-261, 119-147, -595 to -632.
- **Parity round 15**: horses in armour with saddles (D_HumanCrafter, 12 November 22:08 UTC), happy ghasts in
  harnesses, llamas with carpets; pistons (Vakirath's recording of 2 June around 21:05 UTC near 4733, 64, 336).
- **Parity round 14**: composters filling and bone meal (green sparkles, e.g. the farmers' composters near 344, 86,
  -2297 on 10 April 18:13 UTC), potions splashing, wax on copper.
- **Parity round 13**: someone mining (cracks on the block) and blocks breaking into bits, e.g. D_HumanCrafter's
  crafting table at 447, 97, -2853 on 26 May 19:41:00 UTC.
- **Parity round 12**: capes on MEZTKING, vegitogod22 and Vakirath (Relive one of them, press V for the view from
  behind); someone burning (fire round them); someone invisible (only armour and held items).
- **Parity round 11**: a painting or item frame put up, taken down or changed during a recording should change at
  that moment in close-up playback.
- **Parity round 10**: leads (e.g. the happy ghast tied at 4764, 96, 411 on 17 March 01:21 UTC; wandering traders'
  llamas on 4 July around 20:12 with MEZTKING); a sign written during a recording.
- **Parity round 9**: paintings and item frames (e.g. near 186, 170, -771: "Prairie Ride", "Sunset", a framed
  clock; the glow frame with "The goon stew"); a shulker box opening during a recording.
- **Parity round 8**: chests opening and shutting during playback, e.g. D_HumanCrafter's double chest at 455, 88,
  -2857 on 26 May 19:41:23 (UTC).
- **Parity round 7**: Felix sitting on 26 May 19:41; any player heads you've placed (they should wear the player's
  skin); a torch or lantern broken during a recording (the spot should go dark). The real blocks are built again
  once.
- **Parity round 6**: signs with their text (the "Room 1", "Room 2", "Room 3" signs and "cute golem," near
  300, -2363; the hanging "Bread" sign at 354, 82, -2246); Felix the all-black cat with a light blue collar on 26 May
  19:41. The real blocks are built again once (the signs' new shape).
- **Parity round 5**: rooms lit by torches and lanterns (e.g. the village houses near D_HumanCrafter, 26 May
  19:53): light should fade smoothly across floors and walls as in the game, and a torch someone put up during a
  recording should light the blocks around it. The real blocks are built again once for this (a few minutes).
- **Parity round 4**: 26 May 19:53 in the village near D_HumanCrafter: villagers in their job outfits (the farmer's
  straw hat, librarians, clerics) with level badges; cold cows and chickens around 19:46; cats in their real
  colours. Please also look out for arrows (they should point along their flight and stay stuck where they land)
  and armour stands; none were near a recorded player in the recordings I sampled.
- **Parity round 3**: 26 May 19:40-19:50 near D_HumanCrafter: sheep in their colours (black, grey, brown, light
  grey), Stella the chestnut horse with white dots and her name, Felix the cat's name, baby zombies small with big
  heads; someone holding a shield up, looking through a spyglass; a player's body turning after their head; at
  night the moon's phase.
- **Parity round 2**: 24 May 20:26, Relive FirstMirror7097 (front view, F5 twice): the yellow shield with the red
  stripe on the left arm; drawing a bow shows the pulling bow with both arms up; water near rivers slopes and flows;
  a torch-lit room indoors is as bright as in the game; mobs turn their heads; pillagers have two arms, not four.
- **Held and dropped items, shields, eggs**: 24 May around 20:22-20:26: shields on the forearm facing forward,
  spyglasses and tools solid, dropped items 3D, vegitogod22's eggs flying.
- **Watch in Flashback**: go to a moment (e.g. follow vegitogod22 on 24 May 20:22), press **Watch in Flashback**:
  Minecraft starts; in Flashback → Replays the newest copy ("vegitogod22 at 24 May 20.22.xx") opens at the green
  marker. Please check that the short copy opens.
- **Explosions**: 14 Nov 23:04:04 UTC at Vakirath's chests (4768, 102, 381): a creeper's flash and smoke.
- **Relive HUD**: the game's hotbar, hearts, food, armour, experience bar, crosshair (eyes view), chat bottom left.
- **F1 / F2**: hide the UI; save a picture.
- **Textures**: distant grass and leaves should no longer shimmer or stripe while moving.
- **Relive loading**: a bar with what it's waiting for; then only real blocks to the haze.
- **Play on a moment**: it should follow the player it's about.
- **Export again** (your "jamie burns to death"): watch the progress bar; the copies should be named after the
  highlight and the player, a few minutes long each; **Open Flashback** on one; then try **Edit → Combine With Other
  Replay** in Flashback. Please tell me if a short copy fails to open in Flashback (it keeps only the chunk data its
  parts use).
- **Cherry trees**: your planted cherry trees near spawn should be pink again.
- **Fine scrubbing**: Shift-drag on the timeline; , and . for one tick.
- **Rendering settings**: open **Rendering** under Light: try an FPS cap, Colours "As in the game" vs "Film-like"
  (the badlands trees near 300, 140, -600), Block distance Far.
- **Shields and held banners**: a patterned shield in someone's hand; a pillager captain's banner on its head.
- **Banners**: any banner close up should show its real pattern (e.g. the 34 at Vakirath's base around
  4733, 128, 345); standing ones at their exact angle.
- **Containers in Relive**: relive Vakirath on 24 May at 14:26:50 UTC (15:26 your time): his large chest opens
  with its contents and his hotbar under it. Do the contents look right?
- **Under water**: look into a lake or the sea: the floor should be there now.
- **Held blocks**: someone holding cobblestone or logs: a small block in the hand, not a flat picture.
- **Hearts and food** above the hotbar while reliving.
- **Maps**: the **Maps** button: the walls of framed maps (e.g. the 3 x 3 at Vakirath's base, 4730, 118, 356)
  and every map; click a wall to go there; framed maps on the walls in the world. Note: the 5 x 5 map floor at
  258, 69, -2505 is covered by blocks in the 8 June backup (is it under a floor on purpose?).
- **Relive** (reworked 2026-11-24): **Relive** on a moment, or the **Relive** button by Spectate (e.g. Vakirath,
  24 May 16:02). Press **V** (or F5) to switch views; the memory look should fade after a few seconds; the camera
  shouldn't go through him or into walls; the hotbar and what he holds should match.
- **Build-in effect**: zoom in somewhere new and watch the grid, then the blocks rising.
- **Inventory**: spectate someone and press **E** (or **Inventory**); the hotbar above the timeline. Try the
  ender chest tab. Do they match what you remember having?
- **White lines between blocks**: should be gone (in Firefox, the screenshot you sent).
- **Mobs' gear and elytra**: zombies and skeletons holding things and wearing armour; elytra on backs.
- **Caves underground**: **Free cam** (F), fly down under the ground (Shift) and wait a few seconds: the caves
  around you load. Also: pause during exact playback and the players should stand still; water in Fancy should
  be a little deeper blue.
- **Go to a day and time**: the **Go to** box in the bottom bar (try `24 May 2026 8:31pm`, `yesterday 9pm`, a day
  alone, or `x y z`), and the calendar button next to it.
- **Griefing and accidents (Ledger)**: the moments list has the damage moments (e.g. the fire at Crow_Shroom's
  house, 10 April); the year in review has **Disasters**. Are the "took down" ones agreed work or not?
- **Who built what (Ledger)**: the moments list's building moments now name exact builders and blocks; the
  year in review has **Biggest builds** and a **Builds** card per player. Do they match what you remember?
- **Blocks at any moment (Ledger)**: drag the time slider back to any day since 14 November 2025 and zoom in on a
  build; it should look as it was then (e.g. Vakirath's ship at 3886, 266 on 7 November 2026, 21:00 UTC: only
  the bottom of the hull).
- **Water in Fancy and Ultra** (fixed 2026-11-23): it should look like the game's water, not pale.
- **Year in review**: the **Year in review** button; your player page; **Picture** on a card; **Export…**
  then open the file.
- **Blocks as at that moment and live changes**: play a recording near a build (e.g. D_HumanCrafter, 10 April
  2026, 17:18 UTC at 379, -2296) and watch blocks appear.
- **Shot for Flashback**: plan a shot in the viewer, send it, render it in Flashback.
- **Title animations in the world** (backlog 0v step 2): not yet seen in the real game.

Confirmed by the owner:
- **Activity heatmap (Ledger)**: "looking goood" (2026-11-23, in Firefox, whole log, everything).

## Known gaps and unverified assumptions

- **New in-world title animations not yet seen in Minecraft**: the gradient's text component (``extra`` list),
  the flip's rotation interpolation and the halo copies are written as the game's network format says, checked
  by tests, not yet watched in Flashback.

- **Saved load results are pickles** of the app's own data in `%LOCALAPPDATA%\mcsm\loaded` (only ever read
  by the app that wrote them; a new app version reads everything again). Zips aren't remembered (they're
  unpacked to a temporary folder each time). The history viewer's own steps (positions, terrain, changes)
  have their own caches; building/exploring moments are still worked out each time (about a minute).

- **Changes between backups are estimates** from the map's top-down surface sampled every 4 blocks: work under
  a roof or underground is invisible, builds on newly explored land are guessed from man-made block colours
  (game villages look the same), and the "confirmed" note counts every changed cell in a building moment's
  area (permissive: 86 of the owner's ~105 builds). Who did it comes only from recorded positions.

- **Timelapse view and join not yet tried by the owner.** Camera views assume the owner's Flashback FOV is
  near 70.

- **Library link mode shares data with the original folder.** Running a server from the
  original afterwards would change the library's copy too (documented). Explorer shows every
  backup at full size although shared files are stored once.
- **Copies of one backup are only recognised by name** (archive next to a folder named like it,
  `.tar` next to `.tgz`) or by identical bytes; other copies are unpacked and then skipped by
  snapshot time, which costs time but loses nothing.
- **Identical events in the same second count once when backups are merged** (also when one
  library backup is loaded): the May backup has one chat message sent twice in one second.

- **Flashback files only partly seen in the real game.** In-world text copies and the owner's first
  timelapse opened in their Flashback 26.1.2; event markers, highlight scenes, song / beat markers and
  shots aren't confirmed yet. The formats come from Flashback's source (master, Nov 2026). If a
  timeline doesn't load, Flashback logs `Error loading editor state`.
- Terrain per backup is coarse (one height/colour sample every 8–16 blocks on big worlds), so
  single new blocks don't show; whole builds, cleared land and newly explored areas do. With
  backups far apart, the world jumps at each backup rather than changing gradually.
- Timelapse over many days fast-forwards idle time at very high tick rates; Flashback export of
  such spans may be slow (not measured).
- Timelapse needs a Flashback replay; ReplayMod timelapses not supported yet.
- Terrain at automatic detail samples every 16 blocks on worlds this size, so hills look
  blocky and path lines can dip under the surface.
- History viewer: path time = recording start + ticks × 50 ms, so server lag (slow ticks) and
  paused time inside a recording shift later points slightly. ReplayMod `.mcpr` recordings
  give no paths yet. Other players need a known UUID (usercache/player files) and, for a
  future Minecraft version, the add/remove packet ids in `paths.ADD_ENTITY` /
  `REMOVE_ENTITIES` (find them as described in `paths.py`).

- **Real blocks: what's still approximate:**
  - Block entities are drawn from the game's own models (chests, beds, signs with their text, banners with their
    patterns, heads in their owner's skin, dragon heads, copper golem statues, shulker boxes); still approximate:
    shulker boxes in the terrain always drawn shut (their lid sounds play), decorated pots never wobbling.
  - Caves are followed only to 40 blocks below the surface.
  - Players' real skins come from Mojang (`mcsm/skins.py`; only UUIDs are sent). Without one, the game's default
    skin for their UUID.
  - The world shown is the backup saved after that time.
- **Flashback link not yet tried with a replay open.** Status/seek/camera use Flashback's names (checked in
  its 0.40 jar and source); the captured picture is the game's main framebuffer, which per Flashback's
  source holds the game only (its windows are drawn on a separate layer), at the size of Flashback's game
  area. Jumping backwards in a replay is slow in Flashback itself.
- **Camera interpolation:** SMOOTH follows Flashback's centripetal Catmull-Rom; its extra rescaling of
  tangents by the time gaps (factors clamped 0.4-2.5) isn't copied, so a smooth curve between unevenly
  spaced keyframes can differ slightly from Flashback's. Angles use a uniform spline on unwrapped degrees.
- **Map preview of an edit is approximate:** terrain is the surface every 2 blocks (4 further away) from
  the backup saved after the recording (builds made later show, blocks broken during the recording
  don't), and players' positions come about once a second. Only CAMERA keyframes are followed (orbit and
  entity-tracking cameras aren't), as for texts.
- **The owner has no Flashback for Minecraft 1.21.11** (recordings from Feb-Apr 2026 are 1.21.x): those can only be
  opened after adding such an instance (Prism: "Flashback 26.2" exists without a flashback folder yet).
- **Song and beat markers not yet opened in Flashback.** The AUDIO keyframe and marker formats come from
  Flashback's source (adapters quoted) and the owner's own edit files; detection on a click track gives
  119.45 BPM for 120 (good enough to line up; type the BPM if it drifts over a long song).
- **In-world rotation, "one way, like a sign", 3D depth, rise/slam not yet watched in Flashback.** Built
  from the game's data formats (indices and serializers from its jars) and the renderer's maths; the
  direction of Rotate and the side a fixed sign faces are the parts most likely to need a sign flip.
  The editor page approximates fixed signs and Turn/Tilt as a squash.
- **Not yet tested by the owner:** the installer's GUI wizard on a real Windows desktop (not confirmed
  here), the live map against the real server (PebbleHost may need an extra port allocated for RCON),
  the updater end to end.
- Flashback: the meaning of the delta form of the real-time-clock action wasn't verified
  (only the first full value is used). Paused client recordings shift later markers.
- ServerReplay's exact date-time file-name pattern and time zone are inferred from its README
  example (`2024-05-11--19-19-55`), not from source.
- Terrain: Minecraft 1.16+ chunk formats only; LZ4-compressed chunks (an optional 1.20.5+
  setting) and the Nether surface aren't drawn.
- Log times have 1-second resolution.

## Changelog

Moved to `docs/CHANGELOG.md` (newest first; add new entries there).
