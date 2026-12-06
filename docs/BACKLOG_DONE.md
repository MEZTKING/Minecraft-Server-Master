# Built backlog items: the original requests, designs and results

Moved here from `PROJECT_STATUS.md` (2026-12-06), unchanged, to keep that file short. Each section is the
text as it stood when the item was built: read the one you need (`grep -n "^### "`), not the whole file.
Statements such as "not yet", "not done" or "not worth it" were true when written; later work replaced many
of them (for example the viewer now has sounds, particles, signs' text and item frames' maps). The current
state is in `PROJECT_STATUS.md`, `docs/CHANGELOG.md` and `docs/PARITY_LOG.md`. When an item in the
`PROJECT_STATUS.md` backlog is built, move its long text here under the same heading.

### 0. Real-server findings (owner's report, 2026-11-19) — fix first

The owner ran the report on their real server (**Minecraft 26.1.2, Fabric, ServerReplay 3.4.1,
11 players, 266 logs, 762 Flashback replays, 14.7 GB world**). Logs parsed well (7,595 events).
Problems found:

1. ✅ *Fixed (needs owner re-check)* — **Stats, advancements and playerdata all empty.** Minecraft 26.1 moved these out of
   `<world>/stats|advancements|playerdata` (dimensions also moved to
   `<world>/dimensions/minecraft/<dim>/region`). Fix: auto-discover these folders anywhere in the
   world (uuid-named files), so future layout changes keep working. Same for terrain region dirs.
2. ✅ *Fixed via 1 (needs owner re-check)* — **Time zone unknown** (follows from 1: offsets come from advancement files). Also consider
   other offset sources.
3. 🟡 *Partly fixed* — **All Flashback replays: duration 50 ms, start only from the file name, no markers.**
   Research: ServerReplay writes Flashback via the arcade library (CasualChampionships/arcade
   `io/writer/flashback`). It writes **no real-time clock**, but adds `arcade_replay_meta.json`
   with `epoch_time_ms` (save time) and `accumulated_paused_time`. Now:
   start = save − length − paused (`start_source: save-time`). If the length is implausible
   (≤ 1 tick), the start comes from the file name and the length is estimated as save − start.
   The arcade source looks correct, so **why** the length is 1 tick is still unknown: a sample
   is needed.
   ServerReplay 3.4.1's Flashback output differs from what Flashback master writes. Needs a sample
   replay (`metadata.json` + `c0.flashback`) from the owner → fix the reader.
   **2026-11-21, checked on the real backup:** all 216 replays there come from ServerReplay
   **3.5.2+26.2 (40) and 3.6.0+26.3 (176)** and are healthy: `total_ticks` = sum of chunk
   durations = number of `next_tick` actions, no 1-tick lengths, and start (save − length −
   paused) lands 3–17 s after the file-name time (the file name is UTC on this server). So the
   50 ms problem belonged to **3.4.1** recordings (the old report); newer ServerReplay versions
   don't have it.
   **Root cause found (2026-11-21, `May19_2026` backup, 762 replays from 3.4.0+26.1 / 3.4.1+26.1):**
   every file has `total_ticks` 1 and one chunk. Its `c0.flashback` holds only `game_packet` (and
   `create_local_player`) actions: **no `next_tick`, no `move_entities`, an empty snapshot, no
   chunk cache**. ServerReplay 3.4.x never wrote the timeline, so the data can't be recovered:
   these recordings have no timing and won't play properly in Flashback. All 762 total 39 MB (a
   10-minute recording is 36 KiB; a 7-minute 3.6.0 one is 45 MB). mcsm's estimate (save − file
   name) is the best available and matches the server log exactly (e.g. 10:25 for
   `2026-05-19--09-57-42`). `mcsm flashback` / `timelapse` now warn when given such a recording.
   ✅ Closed.
4. ✅ *Fixed* — Player folders are named `Recordings for_ NAME (uuid)` (custom `player_recording_name`):
   extract the uuid/name.
5. ✅ *Mostly fixed* — `level.dat` in 26.1: spawn (`spawn.pos`), difficulty (`difficulty_settings`),
   seed/game rules/weather (`data/minecraft/*.dat`) now read. Day time's new location is not
   verified (left unknown).
6. ✅ *Fixed (2026-11-21, checked on the owner's real backup)*: the two players without uuid
   (`5ou1s`, `InsidiousCrow`) were **old names** of Vakirath and Crow_Shroom. The logs'
   `UUID of player NAME is …` lines prove it. Each person was split in two: stats under the new name,
   the old name's sessions/chat under a second row with 0:00 play time. Fix: join events carry
   the uuid; every logged name maps to the uuid's current name (usercache, else newest name
   seen; `formerly known as` also links names). Multi-backup merges also follow a uuid to its
   newer name. Result on the real backup: Vakirath 289 → 407 sessions, Crow_Shroom 134 → 156.
7. ✅ *Fixed* — Whole-zip extraction does not scale (14.7 GB world): zips are now read selectively
   (no region files; replays as metadata stubs, full replay extracted on demand).
8. Owner asked about versions ("I have multiple server jars"): the logs show **1.21.5 (Apr–Nov
   2025) → 1.21.10 → 1.21.11 → 26.1.2 (Apr 2026)**. `level.dat` only has the last one. The report
   now shows a **Server versions** table from the logs, and both folder layouts are read.

### 0b. Unified multi-backup archive + recordings map (requested 2026-11-19)

**The ask (owner's words):** "make a system so that i can see and combine multiple minecraft
backups with different version with their recording to make one unified glorious section where
i can easily view edit and anaylze anything. also how are you meant to view recordings etc, and
make a live map using the recording files, to do the same thing as above so i can see everything
in my backup file as if its one recording"

**Proposed design:**
- ✅ **Phase 1 done** (`mcsm/archive.py`, docs/BACKUPS.md): pass several backups to any command or
  select several in the app; Backups tab with progress per player. Original design notes:
- **Phase 1: merge backups into one dataset/report** (`mcsm report BACKUP1 BACKUP2 ...`, and an
  app list of backups):
  - read each backup (zip or folder, any version) *selectively*: logs, player files, level.dat,
    replay metadata only; never unpack region files;
  - logs: union, de-duplicated by (time, type, player, text), since the same archive appears in
    several backups and an old `latest.log` reappears later as a dated archive;
  - per-player stats/advancements/inventory: newest backup wins, and **each backup is kept as a
    snapshot**, giving progress over time (play time, blocks mined… per backup date);
  - replays: union, de-duplicated by replay uuid / file name;
  - a **Backups tab**: timeline of backups with game version, world size, seed and level name (a
    new world = new section), plus version changes.
- **Research for Phase 2 (2026-11-19):** Flashback chunk files have a version-independent
  `flashback:action/move_entities` action (per dimension: entity id, x/y/z doubles, yaw/pitch/
  head-yaw floats, on-ground; only *changed* entities per tick, so carry values forward).
  ServerReplay's writer (arcade `FlashbackWriter`) emits `create_local_player` (uuid, x/y/z,
  rotation, velocity, game profile, game mode: no entity id) and move_entities, but **no
  real-time clock**. Mapping entity id → player needs either the version-specific add-entity
  game packet, or a heuristic (the local player is the entity whose first position equals the
  create_local_player position). The arcade `ExactEntityPosition.write` layout is not yet
  verified. **A real replay sample from the owner is needed** to confirm before building.
- ✅ **Phase 2a done (2026-11-21)**: `mcsm history` / app History tab (docs/HISTORY.md).
  Recorded player's path decoded from every Flashback recording (`move_entities`; entity found
  by matching `create_local_player`), cached as `.jsonl` in the live-map track format; time
  slider + playback (skip quiet time, prev/next log-in); markers solid when recorded, faded at
  last known position (path or log-in) while online; trails; event pins at the player's
  position; "Recordings at this moment" with the offset to seek to in Flashback; timeline with
  online/recording rows, deaths, backups. Terrain from the newest backup, built near spawn and
  log-in spots first. On the real backup: 216 recordings in a few minutes, ~100k points.
  **Phase 2b, other players: done 2026-11-21.** Players in view of each recording are
  tracked via the add-entity game packet (id 1 in 26.2/26.3; matched by player UUID, so no
  entity-type table) incl. the chunk snapshot, and remove-entities (77 in 26.2, 78 in 26.3;
  unknown versions: stop 1 min after the last move). On the real backup: ~50,000 extra points
  for 6 players across 216 recordings (3.5 min); vs. the same players' own recordings at
  47,626 moments the median gap is 1.2 blocks, 99.9% within 20 (rest = teleports).
  **Terrain per backup: done 2026-11-22** (one terrain layer per backup; see changelog).
  **Still to do (older list):** terrain per backup (see the world change); terrain speed
  for big worlds (1,569 regions take well over an hour; cache tiles or a faster reader);
  "edit" (the owner's open question); open Flashback at the moment directly; Nether surface.
  (Terrain speed: done 2026-11-21, 1,569 regions in ~30 s, ~4 s cached.)
- **Phase 2: "everything as one recording" 3D time-machine viewer**: a time slider across
  the whole history. Player paths, events pinned in 3D, sessions, replays as coverage bars. Click
  to open or sync the replay at that moment. Terrain from the nearest backup (switching backups
  shows the world changing). Position sources, in order:
  - live-map track recordings (exact, exists);
  - **positions decoded from the replay recordings** (needs packet decoding; per-protocol,
    research);
  - coarse points from logs (join positions, death locations) and playerdata per backup.
- **How to view recordings** (answer given): the replays themselves play inside Flashback /
  ReplayMod in game; `mcsm` lines them up with logs, adds markers, and (Phase 2) shows where and
  when they happened on the map.
- Open questions: what "edit" should mean in the unified view (notes and annotations? marking
  highlights for video? merging/renaming players?); how many backups and what size.

### 0c. Highlights for videos in the history viewer (requested 2026-11-21)

**The ask:** the owner's answer to "what should *edit* mean in the unified view": **"Highlights
for videos"**.

**Design:**
- In the history viewer: **Mark start** / **Mark end** (keys `I` / `O`, as in video editors)
  at the current time, a title, **Save**. The players online in that span are filled in. Saved
  highlights are listed (jump to, play just that span, rename, delete) and drawn as bands on
  the timeline.
- Stored as JSON per world in `Documents\mcsm-highlights\<world>.json` (`--highlights FILE`),
  so they survive restarts, can be backed up, and don't depend on which backups are loaded.
- **Export to Flashback:** for every Flashback recording that covers a highlight (one per
  player's point of view), one copy of the replay (new uuid, `… (highlights)`) with a green start
  and a red end marker per highlight, plus an editor timeline with **one scene per highlight
  whose export range is that highlight**. In Flashback: open the copy, pick the scene, Export.
  Installed into Flashback's `replays/` and `editor_states/` when the folder is found;
  otherwise written to the highlights folder.
- Also a clip list (`<world> highlights.csv`): title, local start/end, length, players, and
  each covering recording with the in/out offsets. Works with any editor or a ReplayMod workflow.
- Safety: the page can only change highlights through POST requests that carry a custom
  header (so other websites can't); originals are never modified; editor states are never
  overwritten.

✅ **Done 2026-11-21** as designed (`mcsm/highlights.py`, viewer panel, `--highlights`,
`--flashback-dir`). Tried on the real backup: a 3-minute highlight at the base on 18 Nov
listed its 5 players and 5 recordings; export wrote 5 valid replay copies (same entries and
data, start/end markers 3,600 ticks apart, one scene with that export range each) and the clip
list. Writing it also uncovered the 26.3 `System chat:` log prefix (see changelog).

**Open questions:** does Flashback accept a scene with no keyframe tracks (only an export
range)? (Source suggests yes; to be confirmed in-game.) Should highlights also become markers
in `mcsm sync` video exports (SRT/EDL)?

### 0d. One library for all saves and recordings (requested 2026-11-22)

**The ask:** "i have other saves too and more recordings, they should be saved in one place to
make it more organized".

**Design:**
- A **library folder** (default `Documents\mcsm-library`, `--library DIR`), one folder per world
  (level name + seed), each backup in its own dated folder, every recording stored **once**:
  ```
  mcsm-library/
    <World>/
      world.json
      backups/2026-05-19 21-04/   server files (without recordings) + mcsm-backup.json
      recordings/recordings/players/<uuid>/<date>.zip   union of all backups' recordings
      recordings/imported/…       loose recordings added by hand (e.g. Flashback client replays)
      highlights.json
  ```
- `mcsm library import SOURCE…` takes a folder, `.zip` or **PebbleHost `.tgz`**. Archives are
  unpacked once, straight into the library. Modes: **link** (default on the same drive:
  hard links, so it's instant and uses no extra space, and the originals can be deleted
  afterwards), **copy**, **move**. A file identical to one in another backup of the same world
  is hard-linked, not stored twice (May and November shared 595 region files). Importing the
  same backup again is skipped.
- `mcsm library add-recordings FILE_OR_DIR… --world NAME`, `mcsm library list`.
- Every command accepts a library world folder as SERVER: it loads all of that world's
  backups plus its recordings. Highlights default to `<World>/highlights.json`.
- App: a **Library** tab (folder, import buttons, mode, list of worlds and backups, **Load this
  world**).

✅ **Done 2026-11-22** as designed. Checked on the owner's backups: May (14.5 GB) and November
(39.2 GB) folders imported in 15 s with no extra space (link mode), 978 recordings in one place,
2,847 files shared; loading the library world gives the same history as both originals
(10,583 events, 978 replays), and the history viewer reuses the path cache. The real May `.tgz`
(13.7 GB) imports directly in about 40 s with the same 762 recordings and logs as the owner's
unpacked folder (see changelog for the `Recordings for:` colon fix).

**Open questions:** do "other saves" include singleplayer worlds (`.minecraft/saves`)? They
have no logs, so they would only add terrain. Should Flashback's own replay folder be imported
automatically?

### 0e. Import a whole folder of backups, from any host (requested 2026-11-22)

**The ask:** "You should make a feature so importing it like this so other users can do the same,
i dont know if you need to consider taking a backup from which hosting company".

**Design:**
- `mcsm library scan FOLDER` shows a plan without changing anything; `mcsm library import-all
  FOLDER` runs it; app: **Import a whole folder…** (scan, show the plan, ask, import).
- Found by **content, not host name**: a server root (`server.properties`, `logs/`, …), a
  world-only folder (`level.dat` + `region/`: Aternos/Realms downloads, singleplayer saves), and
  archives (`.zip` listed cheaply; `.tgz`/`.tar.gz`/`.tar` by name, checked when unpacked).
- **One copy per backup:** an unpacked folder next to (or around) its archive, a `.tar` next to
  its `.tgz`, and identical archives (same size + same first/last MiB) are one backup; the fastest
  copy is used (folder, then `.tar`, then compressed). Importing still skips a backup whose time
  is already in the library, as a safety net.
- Recording folders that aren't inside a backup are added as recordings; videos, mods and other
  files are ignored and counted; `.7z`/`.rar` are listed as "unpack first".
- World-only backups go into `backups/<date>/<world>/` with a generated `server.properties`
  (`level-name`) so every tool works on them.

✅ **Done 2026-11-22** as designed. On the owner's `F:\Game Backup\Minecraft Divers` (about
600 GB) the scan found 15 backups, skipped 5 copies (3 archives next to their unpacked folder,
June 9's `.tar` next to its `.tgz`, and an identical July 4 `.tgz` in a second folder), found
1,980 loose recordings, ignored 4 videos + 4 `.jar` (35 GB), and flagged the `.7z`.

### 0f. Minecraft versions, mods and datapacks over time (raised 2026-11-22)

**The ask:** "remember that a few different versions of Minecraft was used aswell as a few
different mods and some datapacks, each were removed updated changed at random times, so these
can affect our work".

**How it affects the tools:**
- File layouts moved between versions (26.1 moved players and dimensions): the parsers handle
  every layout; each backup is read on its own.
- ServerReplay versions differ: 3.4.0/3.4.1 recorded no movement (no paths for those weeks).
- Flashback can only open a recording in the Minecraft version it was made with, so a
  highlight from May needs that version's Minecraft + Flashback.
- Mods change log lines (26.3 `System chat:`), add blocks the terrain colours don't know (drawn
  grey) and add stats; datapacks add advancements and death messages.

**Design:**
- Keep each backup's mod list (id, name, version, loader) and datapacks (enabled list from
  `level.dat` plus the `datapacks/` folder) in `ServerData.backups`.
- `archive.changes()`: compare backups in order and list what changed between each pair:
  Minecraft version, loader, mods added/removed/updated, datapacks added/removed. A change is
  dated "between backup A and backup B" (the exact day is not in the files).
- Show it: a "What changed" table in the report's Backups tab, `mcsm changes SERVER…` in the
  terminal, and in the history viewer the change list at each backup line plus the Minecraft
  version of each recording.

✅ **Done 2026-11-22** as designed. May → November on the owner's server: Minecraft 26.1.2 → 26.3,
ServerReplay 3.4.1 → 3.6.0 (explains May's recordings without movement), 9 mods removed, 3 added,
4 updated, one datapack swapped.

### 0g. Optional tidy of the original backup folder (requested 2026-11-22)

**The ask:** "With an option to fix the messy files first with a warning but mainly we dont want
to touch original files".

**Design:**
- Off by default. `mcsm library tidy FOLDER` shows the plan; `--apply` carries it out after a
  warning; the app asks with a warning dialog (No is the default).
- It never deletes: copies of a backup that the scan skipped (archive next to its unpacked
  folder, `.tar` next to `.tgz`, identical files) are **moved** into
  `FOLDER\_duplicates (check, then delete)\…` keeping their paths. Same drive: instant.
- Optional `--rename`: backup folders get a sortable date in front
  (`2026-06-09 June09_2026_PostEXP2`).
- Every move is written to `FOLDER\mcsm-tidy-undo.json`; `mcsm library tidy FOLDER --undo`
  (app: *Undo tidy*) puts everything back.

✅ **Done 2026-11-22** as designed (tested: tidy + undo restores the folder exactly). Not run on the
owner's folder: their originals stay untouched unless they choose to.

### 0h. Video projects and Flashback in launcher instances (requested 2026-11-22)

**The ask:** "edits are made on them so its nearly a finished project to upload, im trying to make
a system where i can easily make those, while having the history of the entire server all at one
place" and "the Edited Files used for videos was just an easy way to find where the original
recordings were taken from, since i used flashback editor and its per person recording".

**Found on the owner's PC:** Flashback runs in PrismLauncher instances (`Flashback 26.1.2`,
`Main Minecraft Multiplayer`), not in `%APPDATA%\.minecraft`; edits are Flashback editor states
(`flashback/editor_states/<replay uuid>.json`), separate from the recordings. mcsm only looked in
`.minecraft`, so highlight exports would have gone to the wrong place.

**Design:**
- Find Flashback in launcher instances (PrismLauncher, MultiMC, Modrinth App, CurseForge, plus
  `.minecraft`), with each instance's Minecraft version; when exporting a recording, use the
  instance whose version matches the recording (Flashback only opens a recording in its version).
- `mcsm library add-projects FOLDER`: each subfolder is a video project; its recordings are added
  (de-duplicated), and each recording's editor state is copied (read-only snapshot) from whichever
  Flashback folder has it into `<World>/projects/<project>/editor_states/`. `project.json` records
  the project, its recordings, whose perspective (sub-folder name, e.g. `Daragh`, `Me`) and where
  the edit came from. Launcher files are never changed.
- Later: list projects in the history viewer (their spans on the timeline), "open in Flashback"
  (copy recording + editor state into the right instance, never overwriting), notes/upload status.

✅ **Done 2026-11-22** (first part): launcher instances are found with their Minecraft version and
highlight exports / `--install` go to the matching instance; `mcsm library add-projects` /
`projects` and the app's *Add video projects…*. Checked on the owner's PC: both PrismLauncher
instances found (26.1.2 and 26.3), and all three recordings in `Edited Files used for videos` have
their Flashback edits found in `Flashback 26.1.2`. The later part (projects on the timeline, open in
Flashback, status) is still to do.

### 0k. Text on finished videos without editing skills (requested 2026-11-22)

**The ask:** "what about the cinematics which are the finished raw version, the only thing to add
to that is some ingame texts which needed powerfull editing skills through something like
davinci, which i dont know how to do, can we make a system for that if possible".

**What we know:** the owner's cinematics are Flashback exports (`F:\...\Cinematics\*.mp4`, up to
30 GB). Each comes from a scene in a Flashback editor state, which stores the export range
(replay ticks) and TIMELAPSE keyframes (speed-ups). With the recording's start time, every second
of the video can be mapped to a real moment on the server, so the server's history can supply the
text. ffmpeg is already installed on the owner's PC (`C:\Users\Rakib\ffmpeg`).

**Design:**
- **Match the video:** pick a video and its project scene (suggested from the video length and
  the project's export ranges, or chosen by hand). Map video time -> replay tick -> real time,
  including timelapse sections (exact Flashback rule being researched from its source).
- **Suggested texts** from the history in that span: chat messages (Minecraft chat look,
  bottom-left, fading like the real chat), joins/leaves, deaths, advancements ("X has made the
  advancement …"), date and time stamps, player name cards when someone first appears, area names,
  plus the owner's own titles and subtitles.
- **A simple editor page** (like the history viewer): the video plays with the texts drawn over it
  live; a timeline shows each text as a block; tick on/off, edit the words, drag to move or
  stretch, pick a style (chat, title, subtitle, name card, date). Nothing to learn beyond that.
- **Outputs:** (1) a finished MP4 with the text burned in, made with ffmpeg (found on the PC, never
  bundled without asking), keeping the original untouched; (2) an `.ass` subtitle file with the
  same styles (VLC, mpv, ffmpeg); (3) `.srt` for YouTube captions; (4) a DaVinci Resolve-ready file
  (subtitle track + markers) for anyone who does want to edit further.
✅ **Phase 1 done 2026-11-22:** `mcsm video-text` (scene found by length, exact time mapping,
suggested texts, `.ass`/`.srt`/`.texts.json`). Checked on the owner's intro video: scene "Meeting
Room" found (337.6 s vs 337.57 s), date + 3 chat lines + an advancement placed; the advancement
("Is It a Bird?") appears exactly while the player is among birds. Phase 2: the editor page and
one-button burn-in.

- **Open questions for the owner:** OK to use the ffmpeg already on the PC for burning in? Which
  texts matter most (chat, titles, names, dates)? A Minecraft-style font (a free one such as
  Monocraft would be bundled) or a normal font?

### 0l. In-app updater (requested 2026-11-22, for later)

**The ask:** "make an in app updater later on which checks at startup and also add versioning".

**Versioning (done 2026-11-22):** `MAJOR.MINOR.PATCH` in `mcsm/__init__.py` (single source: the
installer, `pyproject.toml` and the .exe version resource follow it; a test keeps them equal).
Every installer build is stamped with its build number, commit and date (`mcsm/_build.py`, written
by `installer/build_windows.ps1`); the app title and `mcsm --version` show e.g.
`0.2.0 (build 57, 3913aae, 2026-11-22)`. Raise MINOR for new features, PATCH for fixes; publish a
GitHub Release (tag `vX.Y.Z`) to ship one.

**Updater design:**
- At startup, in the background, the app asks GitHub for the latest release of this (public)
  repository (`api.github.com/repos/MEZTKING/Minecraft-Server-Master/releases/latest`; no personal
  data, a plain `mcsm/<version>` user agent; at most once a day; off with a setting).
- If it is newer than the running version: a small bar "Version X.Y.Z is available — What's new /
  Update / Later". *What's new* shows the release notes.
- *Update* downloads the release's `MinecraftServerMaster-Setup-X.Y.Z.exe` into a temporary folder,
  checks its size and SHA-256 against the release's published digest, then (after the user confirms)
  closes the app and runs the installer, which reopens the app. Nothing is installed without a click.
- Never interrupts running work: the update waits until no import/export is running.
- Needs published releases: until the first one (v0.2.0) exists, there is nothing to update to.
- **Open questions:** also offer the latest *test* build (from GitHub Actions, needs sign-in), or only
  releases?

✅ **Done 2026-11-22** (owner asked for it now): `mcsm/updater.py` + *Updates* line in the app (channel
test/stable/off, Check now, What's new / Update / Later). Test builds: the workflow's new `latest-build`
job uploads `MinecraftServerMaster-Setup-latest.exe` + `build.json` (version, build number, commit,
SHA-256, size, last 8 commit messages) to the public pre-release `latest-build`, so no sign-in is needed.
The installer reopens the app after a silent update (`/relaunch=1`). Not yet tried end to end on the
owner's PC (needs two published builds).

### 0m. Animated text (requested 2026-11-22)

**The ask:** "add an option to animate the text and also make the words appear one by one fading /
instant with enthusiasm. All these should be available options as well as the necessary all needed
to make a good high quality in app text."

**Design:**
- Animations, in the world and on the video: **none**, **fade in**, **pop** (springs from nothing to a
  little too big and settles: "enthusiasm"), and **word by word** (instant / fading / popping, with a
  gap between words); optional **fade out** at the end.
- In the world: display entities interpolate scale changes smoothly (data 8 = start delay,
  9 = duration, 12 = scale), so a pop is a few packets; opacity (data 26) is stepped every tick for
  fades. Word by word = one text display per word, placed along the camera's right using Minecraft's
  font widths so the line keeps its layout.
- Look options: colour, border on/off + colour + thickness, shadow, glow (always bright) or lit by
  the world, background box (colour + opacity), letter size, distance, height.
- On the video (.ass): fade = alpha animation, pop = scale animation, word by word = per-word alpha
  animation inside one line (layout stays fixed).

✅ **Done 2026-11-22** as designed (Videos tab "Animation" row + look options; animation packets checked
byte for byte against Minecraft 26.1.2's codec). Demos made on the owner's welcome clip. Not yet seen
in Flashback: the in-world animations.

### 0o. Full editor controls and Flashback-native editing (requested 2026-11-22)

**The ask:** "add a opacity option for the texts, also the size of text in follow player can be huge.
not option to rotate, or any advanced options similar. no option to make it 3d. add everything you can
find. add options for follow up chained texts that appears one after another with any amount of seconds
etc. add options for all non texts like images too. i would like to remove the options for adding text
through there app since now we have a live editor." And: "is there a way to have it done through
flashback itself so i have the option to use the flashback editor and do everything at once, including
later on the music, which is an option already for flashback but there is not customising and its just
a drag and drop i believe. what can we do, if anything."

✅ **Editor part done 2026-11-22:** opacity; size down to 0.02 (follow-player starts at 0.12); rotate
(display left-rotation quaternion, data 13, serializer 40 in 26.1.x/26.2/26.3, about the middle of the
whole text); facing camera / upright / fixed like a sign with turn and tilt; 3D depth (darker layers
behind); italic and underline; rise and slam animations; chained follow-ups (gap after start or end,
chains of any length, moving the first moves the chain) and "lasts N seconds"; pictures on the video
(ffmpeg overlay with opacity, rotate, fade/rise, fade out); the app's Videos tab only picks the video.

**Doing it inside Flashback (researched in Flashback's source, master, 2026-11-22):**
- Flashback has **no add-on API**: no entrypoint or API package for other mods, the editor windows are a
  closed list, and its keyframe file format is hard-coded (an unknown keyframe type can't be saved or
  loaded). A companion mod adding a "Text" track inside Flashback's editor would have to patch Flashback
  internally (mixins), break with Flashback updates, and needs Java mod work: possible, but a big,
  fragile project.
- What works today: in-world texts are already *in* the replay copy, so after "Put world texts in
  Flashback" the owner keeps editing the camera, timing and speed in Flashback with the texts visible.
- **Music in Flashback (proposed next):** Flashback's AUDIO track stores only a file path per keyframe
  (`{"path": "...", "type": "audio"}`; the clip starts at that tick; fixed volume; pitch follows the
  replay speed), and Export records the game's sound, so the music ends up in the exported video. The
  app can write the song onto the AUDIO track of the replay copy's edit at the right tick, and add **beat
  markers** (the replay's `markers`, drawn as dots on Flashback's timeline; clicking one jumps there) from
  the beat detection, so camera moves can be lined up with the beat in Flashback itself. Open questions:
  which song file and where it starts; markers on every beat or every bar; with timelapse parts the
  song's pitch changes in Flashback, so the beat-synced setup is meant for normal-speed edits.
  ✅ **Done 2026-11-22** (owner: "Yes, build it"): song + start + "from song" + tempo (detected or typed)
  + markers every beat / every bar / none; the page plays it along and shows beats on the timeline; also
  mixable into the made video.

### 0p. Flashback editing inside the editor (raised 2026-11-22)

**The ask:** "or you can just make the flashback also part of the editor" (after the music question:
do everything in one place instead of export → editor → Flashback → export).

**What's possible:** the app can't draw Minecraft frames itself (only Minecraft/Flashback can), so the
editor's picture of the scene comes from either an exported video or the app's own 3D map (terrain from
the library backups, player paths from the recordings, as in the history viewer). The edit itself
(camera keyframes, speed/timelapse, audio, markers, export range) is plain JSON the app already reads
and writes.

**Proposed design:**
- **Open the editor on a Flashback edit, no export needed:** the page shows the 3D map with the camera
  path of the edit (its keyframes as points along a line, the view cone at the playhead) and the
  players' paths; texts, song and beats are placed on the same timeline in replay time. A low-quality
  "map preview" plays the camera through the map so timing can be judged before any export.
- **Edit the camera there:** add / move / delete camera keyframes on the map and the timeline, snap them
  to beats, set speed-ups; write them into the app's copy of the edit. Flashback still renders: open
  the copy, check, Export. After an export the editor switches to the real video picture again.
- **Phase 1** (smaller): open from an edit, map + camera path + timeline, texts/song/beats, write to
  Flashback. **Phase 2:** camera keyframe editing and snapping to beats.
✅ **Phase 1 done 2026-11-22** (owner: "Yes, start phase 1"): `--edit` / *Open a Flashback edit…*,
Camera view and Map view (camera path, camera marker, players), texts/song/beats on the edit's timeline,
the copy goes into the edit's own Flashback folder.
✅ **Phase 2 done 2026-11-22** (owner: "Yes, phase 2"): camera keyframes on the timeline, fly camera,
add/move/delete/type, snap to beats, Flashback's own interpolation for the preview and for text
placement; the camera goes into the app's copy of the edit only.
**Owner's question (2026-11-22):** "why are we not getting the true minecraft view but instead a map
view". Only Minecraft can draw the real picture (textures, lighting, shaders, entities). Options: (a) a
truer picture in the page: every block near the camera as a cube with Minecraft's own textures from the
installed game (no shaders or animated entities); (b) the real view from Flashback itself through a
companion mod that lets the editor drive a running Flashback (camera and time) — the true picture, but
Java mod work and patching Flashback internals; (c) export a quick low-quality preview in Flashback and
open it in the editor (works today).
**Owner chose (2026-11-22):** "Flashback mod", then "do both". ✅ (b) built: `companion/` mod
`mcsm-link` + editor view "Flashback (real)". ✅ (a) textured blocks done the same day.
- **Open questions for the owner:** is the map preview (blocky terrain, no textures) enough to judge
  camera moves, or is the goal only to avoid the round trip for texts and music? Which Flashback
  features matter most to have in the editor (camera keyframes, timelapse, orbit/follow cameras)?

**Fable's advice (2026-11-22) on 0q-0s:** order **0r → 0s (small) → 0q in stages**. 0r is the owner's actual
goal, pure Python on data already loaded, and lands in Flashback natively through 0c (copy with markers + one
scene per event), with no version risk. 0s mostly exists (needs its own entry, the whole library, play-through
with quiet-time skipping, "next important event" from 0r). 0q is the only part that can break with a Flashback
update: keep it thin (v1 a read-only Events window: list, filter, jump, "set export range to this event"; v2
live texts as client-side text displays re-added each tick; v3 snap keyframes to beat markers; never custom
keyframe types), with a sidecar `<replay uuid>.mcsm.json`, an allow-list of tested Flashback versions, a
`@Pseudo` mixin with `require = 0` and a try/finally around the ImGui window. Retire the real-view bridge
(stream, path/play, the 4 ms pump); freeze browser camera keyframing and the block view; keep the browser
editor for finished videos plus song/beat detection. Postpone block-diff "big builds" in 0r.
0r scoring: cluster events < 3 min apart into moments; weights killed by a player 6, other death 3,
advancement 1/share-of-holders (max 8), first-ever join 5, chat 0.3 per message (max 4); × (1 + 0.5 × extra
players in view, max 3); × coverage (no recording = greyed); pad 30 s before, 15 s after; weights in one dict
with tests. Presented as a ranked list by day in the history viewer (chips: kind, player, has recording;
score breakdown on hover); ticking turns a moment into a highlight → existing Flashback export.

### 0r. Find the important events in all recordings (raised 2026-11-22)

✅ **First version done 2026-11-22** (owner: "Yes, event finder"), with Fable's weights; repeats of the same
player's same kind in one moment count half each time (a player dying 13 times to skeletons topped the
first run). "Together" uses players online (not yet who was in view); big builds from block changes postponed.

**The ask:** "is there a way to use the recordings to make any use of it. i want to edit all important
events, so organising that files so far were important."

**Proposed design:** an **event finder** over the whole library (3,177 recordings, 15 backups, the logs):
- Candidates, each with a time span and the players involved: deaths and what killed them, first joins
  and new players, advancements (rare ones ranked higher), boss fights, many players together in one
  place, long chat conversations, big builds appearing between two backups (block changes), first
  visits to the Nether/End, sessions with the most activity.
- Each event gets a score; the owner sees a ranked list with filters (player, kind, date) and ticks the
  ones to keep: they become **highlights** (0c), so they get Flashback copies with markers and one ready
  scene per event in every recording that covers it (each player's point of view).
- Organised in the library: `Events/<date> <title>/` with the clip list and links to the recordings.
- **Open questions:** which kinds matter most? How long before/after each event? One video per event or
  a compilation per day/week?

### 0s. The whole server history, start to finish (raised 2026-11-22)

✅ **Done 2026-11-22** (owner: "History viewer next") as Fable designed it: a story mode in the existing viewer,
not a second viewer.

**The ask:** "as the live map stands i guess you can make that a seperate thing where you can see
everything that happens sequentuilly form the beginning until the end".

**What exists:** the history viewer (*Open history viewer*) already shows all loaded backups as one
timeline with player paths, events and highlights, and each backup's world at its time.

**Proposed design:** make it its own window/entry ("Server history"), separate from the live map, that
loads the whole library by itself and can **play from the very beginning to the end**: speed control
(1 minute per day, skip quiet hours), an event feed alongside, follow a player, jump to the next important
event (0r), mark highlights while watching.
- **Open questions:** in the app window or the browser page as now? Should quiet times be skipped
  automatically?

### 0x. More kinds of moments: celebrations, sad moments… (raised 2026-11-23)

Owner, 2026-11-23: "also add player find certain biomes for the first time etc". ✅ Built the same day: `moods.biome_events`
(server firsts per biome, not in the first 3 days unless rare; personal firsts for rare biomes), from the
per-biome dates of Adventuring Time / Hot Tourist Destinations. On the owner's library: 185 finds, 38 server firsts.

✅ **Built 2026-11-23** (owner: "Yes, build them", "add more too", "even getting pets too"), Fable's design: `mcsm/moods.py`
(tags on deaths/advancements with bonus points and a mood; derived farewells and anniversaries; between-backup
records, firsts and binges from new per-backup statistics; chat mood words only as a lift), `mood`/`tags` on every
moment, filter and badges in the history viewer, story mode skips between-backup moments. On the owner's library:
103 celebrations, 91 sad moments (no farewells: every regular still plays). Left for later: griefing (needs build
ownership), gatherings from positions.

**The ask:** "for history also add any celebrations, sad moments etc find as much as you can using even player
statistics data to in parallel etc".

**Proposed design (to review with Fable before building):** new moment kinds found from the logs, the recordings'
positions and the statistics between backups (`player_history`):
- **Celebrations:** milestones (first diamonds, first Nether/End visit, killing the dragon or the wither, a full set
  of armour, an advancement many players get the same evening), birthdays of the server (first day, 100 days),
  a player's 100th hour, big group gatherings (many players in one place), "gg"/"lets go"/"yay" chat bursts.
- **Sad moments:** deaths that lost a lot (long time since the last death, deaths in lava/void where items are
  gone), a player's last session before leaving for good, many deaths in a row, griefed/destroyed builds (big "dug
  out" changes between backups next to someone else's build), "rip"/"noo" chat bursts.
- **From statistics (in parallel, per backup interval):** records broken (most blocks mined, furthest flown, most
  mobs killed in a stretch), sudden changes (play time jumps), the first time a statistic appears (first trade,
  first enchant, first elytra flight).
- **In the history:** a kind filter ("celebrations", "sad"), icons on the timeline, and the story mode picks them up.
- **Open questions:** which kinds matter most; is chat-based mood detection welcome (privacy)?

### 0y. Versions on the history timeline (Fable, 2026-11-23)

✅ **Version band built 2026-11-23** (owner: "Yes, version band"): `history.version_segments` (backups + recordings, the
app's copies and single stray recordings ignored), a band above the players (striped: no Flashback of that version),
hover = dates and Flashback, click = moments of that version. On the owner's library: 1.21.5, 1.21.10, 1.21.11, 26.1.2,
26.2, 26.3. Still open: the editor's warnings for recordings without a Flashback / in-world text support.

A version band on the timeline (1.21.5 | 1.21.10 | 1.21.11 | 26.1.2 | 26.2 | 26.3, from the backups and the
recordings), each part showing whether a Flashback of that version is on this PC; the version filter extended from
moments to recordings and highlights; warnings in the video editor when a recording's version has no Flashback or
no in-world-text support (only 26.1–26.3). One timeline (one world, one story), not separate views per version.
Still to check: decoding positions per protocol and terrain/changes across the 1.21 → 26 boundary (block renames
could look like changes).

### 0zf. Relive a moment, a loading effect, inventories (raised 2026-11-24; all ✅ built the same day)

The owner's asks: "make a system where you can replay the moment as if you were there again like a memory
scene"; "make the loading of terrain very cool instead of showing polygons, maybe like a vertices matrix";
"would it be possible to see what anyone has in their inventory/hotbar". Designs reviewed with Fable.

1. ✅ **Relive** (memory scene). A state machine in `history.html` (`relive`, `reliveTick`, `reliveStep`,
   `reliveExit`):
   - load: white, with the caption, until the exact recording and blocks are ready (at most 15 s);
   - in: fade from white;
   - play: 1x, a third of the speed within 1.8 s of the key event;
   - out: a freeze that fades to white with the caption, then everything is put back.
   - Camera: a 4 s push-in from 9 blocks behind and 4.5 above to over the shoulder (or the eyes), smoothed with a
     0.38 s time constant, slight sway, pitch softened.
   - Look: CSS letterbox, vignette and canvas filter (no post-processing pass); fog pulled to 26-90 blocks in warm
     white; trails, pins, rings, outlines and heat hidden; chat as subtitles; names only within 16 blocks.
   - Buttons: on moments with a recording (the key event: the first death, advancement or first, else the
     first event; 12 s before it to 20-60 s after), and **Relive** by Spectate (the next minute).
   - Fable's advice taken: over the shoulder reads more like a memory than the eyes (the recorded head turns are
     jittery), so *Behind* is offered; preload before fading in; restore everything on exit.
2. ✅ **Build-in effect** (`map3d.js` `revealIn`, the overview's `uLoad` rectangles):
   - each new real-block piece rises from its lowest block to its highest in 1.5 s, column by column (a hash per
     column), its edge a cyan block grid (`fwidth` lines);
   - the smooth map inside wanted-but-not-loaded pieces is drawn as a grid (every block, brighter every 8, dots
     at crossings) with a scan ripple; `LIGHT.uClock` runs always. Moment rebuilds and Relive don't animate.
   - Not done: the shadow pass doesn't follow the rise (shadows appear at once; 1.5 s).
3. ✅ **Inventories.**
   - **Checked first, on the owner's 24 May recording** (ServerReplay): the recordings keep
     `set_player_inventory` for the hotbar (all 9 slots at the start, then each change: 9 slots over 68 min) and
     `set_held_slot` (206 switches); no container contents. (Fable remembered Flashback's own
     `flashback:remote_*` payloads; these server-side recordings have none.)
   - `paths`: `"hb"` events `[slot, item, model, dye, count]` and `"hs"` (selected slot), recorded player only;
     `history.exact` turns them into `hb:<slot>` / `hs` states like `eq:`. The two packet ids were added to the
     bundled tables (`PACKETS`). The packet filter now admits 2-byte packets (set_held_slot is 2 bytes).
   - `/api/inventory/<name>/<t>`: the library backup at or before t (else the first), its playerdata read with
     `_inventory_of` (slots 0-35; armour and off hand from 1.21.5+ `equipment` or the old 100-103 / -106; ender
     chest; selected slot, health, food, level).
   - The page: a hotbar strip while spectating or reliving; the panel (**Inventory** / E) with armour, main,
     hotbar and an ender chest tab, each part saying where it's from. Other players: only held items and armour
     exist in any recording.

### 0zg. Better recordings and data from the server (raised 2026-11-24, advice)

The owner: "for the future is there a better way to record the players and the event, is there anything i can do
to improve on my side on the server so mapping data and more information is easier". Advice given (nothing built):
- Keep ServerReplay recording everyone all the time (it is what gives exact playback, hotbars, mobs and blocks at
  the moment); recordings only exist for players while they're recorded.
- Keep Ledger with no purge, and log item pick-ups and drops and container use if its config allows.
- Backups more often (e.g. every few hours while people play): inventories, stats and the map are only as fresh
  as the last backup.
- Keep `logs/` with every dated `.log.gz` (chat, deaths, advancements, joins).
- Keep the server clock right and in one time zone.
- Optional: a lightweight player-position logger (a datapack or plugin writing positions every few seconds) for
  times nobody's recording; a live map (BlueMap / squaremap) for a public view.

**The owner's setup (2026-11-24, their words, then checked in the 20 Nov backup's configs):**
1. "server replay is currently set to record people, whenever they join and stops recording when they leave".
   `config/server-replay/config.json`: `automatically_record: true`, `player_predicate: all`, Flashback format,
   `record_hotbar: true`, no size or length limit, never deletes (`delete_replays_after_duration: 0s`), chat and
   custom payloads kept, sounds, light updates and scoreboards left out; no chunk (area) recordings.
2. "ledger is also always storing any changes": `config/ledger.toml`: `autoPurgeDays = -1` (never purged), nothing
   blacklisted (all action types, worlds, objects, sources).
3. "i mostly make backups after an important event or after a month which comes first."
4. "logs is never touched."
5. "player are nearly always recorded unless i havent added the sever replay mod at that moment, it should be
   mentiond in the timeline." The timeline shows it: online rows without a recording row.

**Verdict: nothing needs changing for what the viewer uses.** Updated 2026-11-24 (owner: "do i need to turn on any
setting for server replay, such as light packets and sound packets"):
- **`optimize_explosion_packets: false`** (recommended): the recordings then keep each explosion as it happened
  (centre, size), for Flashback's own videos too; the viewer shows blasts from Ledger either way.
- **`ignore_sound_packets: false`** (recommended if you film in Flashback): Flashback's video exports can then
  carry the game's sounds (footsteps, blasts, music discs); the viewer itself plays no sound. Files get somewhat
  bigger.
- `ignore_light_packets`: leave it on; Flashback and the viewer work light out from the blocks.
- `include_resource_packs: true`: the Hero's Journey items' own looks in Flashback.

Optional extras, in order of value:
- **A daily copy of `Main_world/players/` only** (stats, advancements, playerdata: a few MB). Inventories,
  armour, ender chests and statistics are only as fresh as the last backup (the 24 May inventory came from a
  5-day-old backup); a daily copy makes them exact to the day. A full backup monthly stays as it is.
- **A chunk (area) recording of spawn or the main base** (`/replay chunks start ...`): records that area whatever
  the players' view, for filming builds from any side. Bigger files.
- `record_voice_chat: true` (Simple Voice Chat is installed): voices in the recordings, only with everyone's
  agreement; the viewer doesn't play them yet.
- Keep `ignore_light_packets` and `ignore_sound_packets` as they are (the viewer takes light from the blocks and
  plays no sound).

**Found in the backups, not used yet (ideas):** ~~457 maps~~ (✅ shown in the viewer since 2026-11-24; not yet in
the year in review);
`Main_world/data/DistantHorizons.sqlite` (5 GB, last written April 2026: far terrain in detail);
`scoreboard.dat`.

### 0zj. Sound (owner: "Sound", 2026-11-30; then "Yes, build it": built, see docs/PARITY_LOG.md round 60)

Finding: this server's recordings (ServerReplay) hold **no sound packets** (a 55 MB recording counted: none of the
sound ids). Sound packets are now decoded where a recording has them (`paths.sound_packet`: "snd", "snde"; the sound
registry and packet ids for 1.21.10-26.3 in `assets/protocols.json`), e.g. recordings made by the Flashback mod in the
player's own game. For this server, sound would have to be made as the game's client makes it, from what is recorded:
footsteps (movement over the block beneath: its sound type), blocks broken and placed, hurt and death sounds, mob
calls (each mob's ambient interval), chests and doors opening, explosions, level events (1000s: doors, dispensers,
portals...), rain and thunder, items picked up, fireworks, bells. Then the files: the launcher's assets (newest index
with `minecraft/sounds.json`: events to their variants, weights, volume, pitch), served to the page; the page plays
them with Web Audio where they happen (linear fall-off over 16 x volume blocks, pitch as playback rate), only while
playing forward near 1x, with a volume setting. Proposed order: footsteps, blocks, hurt / death, mobs, the rest.

### 0zh. Parity check against a recording (2026-11-24, owner: "do a 1/1 parity check")

The full round-by-round log (rounds 1-55, gap audits 1 and 2, what each checked and left undone) is in
`docs/PARITY_LOG.md`; add new rounds at the top of its log.

### 0zd. Use the Ledger database (raised 2026-11-23)

**The ask:** "if you can use ledger to your advantage too and let me know when to test something".

**What there is.** The server runs the Ledger mod (`mods/ledger-*.jar`, `config/ledger.toml`). Every backup
since 2025-11-24 has `Main_world/ledger.sqlite`; the newest is 525 MB with 2,110,010 actions from
2025-11-14 to 2026-11-20. Its times appear to be UTC: the last action is at 02:03:13 on 20 November, when the
logs end.
- **Actions:** block-break 847k, block-place 564k, item-pick-up 326k, block-change 225k, entity-kill 62k,
  item-insert/remove 55k, item-drop 14k, entity-change 6k, mount/dismount 10k.
- **Each action has:** time, x/y/z, world, object (block/item/entity) and old object, block states, source
  (player, creeper, fire, gravity, decay...), player and extra data.
- **Per player:** Vakirath 406k, D_HumanCrafter 267k, Crow_Shroom 90k, FirstMirror7097 78k, Estproguy 62k,
  MEZTKING 57k, vegitogod22 39k, XDistroyelx 33k.

**What it unlocks.**
1. **Blocks at any moment, everywhere.** The backup after T, with Ledger's changes between T and that backup
   undone (old block states), gives the world at T even where no recording had the chunks. This works for
   every hour since November 2025, not only recorded stretches. It fills the gaps of `mcsm/moment.py`.
2. **Who built what, exactly.** Builds and map art come from each player's placed blocks (no more "near
   where you played"), for timelapse orders, the year in review (v3 card 9) and moments ("X finished the
   castle").
3. **Year in review, exact.** Blocks placed and broken per player per day (not only between backups), mobs
   killed with times, chests opened, and "played with" from building side by side.
4. **Griefing and accident finder.** Explosions (creeper), fire and lava damage near builds, with the blocks
   that went: moments and a "what happened here" panel in the viewer.
5. **A live heatmap.** Where activity happened on the map, by day.

**Design notes.**
- Read-only (`mode=ro&immutable=1`), never in place.
- The newest backup's database holds everything (it's cumulative); older ones only matter if it was ever
  reset.
- Index on time and position (a compact per-chunk change list in the cache) so "chunk X at time T" is fast.
- `rolled_back` rows (undone with /ledger rollback) must be honoured.

**Open:** which use first (proposed: 1, then 2).

✅ **Use 1 built 2026-11-23** (owner: "Blocks at any moment"). `mcsm/ledger.py`:
- `Ledger.changes()` (by world, box and time; block actions only; rolled-back rows left out).
- `Ledger.patches(dim, chunks, at, base)`: undo back to *at* from a backup saved at *base* (the first change
  after *at* gives the old block), or replay forward when the backup is older.
- `state()` turns Ledger's `{facing:"east"}` into `[facing=east]`.
- Ledger's times are UTC: checked where a recording and Ledger saw the same change (within a second).
- `blockmesh.PatchedChunk` puts the blocks over a backup chunk (tops follow; light estimated).
  `build(patches=...)`.
- Moment tiles and chunks: recordings first, Ledger for the other chunks, the backup's piece when nothing
  differs; the signature includes a hash of the patches.
- `/api/momentchanges` adds Ledger's changes (live updates for anyone's building); `/api/ledger` tells the
  page its span. The page uses moment tiles whenever Ledger covers the time, not only in exact playback.
- At most 8 moment builds queue (a dragged slider asks again).
- A whole-window query takes about 0.6 s, and a piece's patches about 0.6 s.
- Checked: Vakirath's ship at 3,886, 266 on 7 November 21:00 UTC (no recording near), with 2,806 blocks set
  back. Only the bottom of the hull shows, against the finished ship in the 20 November backup.

✅ **Use 2 built 2026-11-23** (owner: "Yes, who built what").
- `ledger.find_builds()` takes each player's block-place/break rows (in order, per world).
  - A build grows while placements stay within 32 blocks of its area (at most 192 wide) and less than
    10 minutes apart; 200 or more placed blocks over 10 or more minutes counts.
  - Map art: 64 or more wide, with 70% of the blocks within 3 heights.
  - Not building: crops, saplings, fluids, fire (`FARMED`).
  - About 4 s for 1.4 M rows; kept in `ledger/builds.json`.
- `moments.find_moments(builds=...)` replaces the movement-guessed building/map art with these (exact
  players, "placed N blocks (mostly ...)"). Timelapse orders follow moments.
- `review.projects()` groups builds by place into projects (overlapping areas, any players, any days).
  Server card **Biggest builds**; player card **Builds** (blocks in builds, their projects, with whom).
- On the owner's server: 166 builds by 8 players; 164 building moments. The biggest project is Vakirath's base
  at 4,732, 341 (23,005 blocks in 37 sessions, February–November). The top moment is D_HumanCrafter and
  Estproguy building at 1,270, -1,826.

✅ **Use 4 built 2026-11-23** (owner: "Griefing finder").
- `ledger.find_incidents()` goes through every block action in time order, remembering who placed each block
  (not crops). Placed blocks later removed by an explosion source (creeper, TNT, explosion, fireball,
  wither...), fire, a fluid or another player are damage.
  - Grouped by cause and place: explosions within 20 s and 24 blocks (at least 5 blocks); fire and fluids
    within 3 min and 48 blocks (10); another player within 10 min and 48 blocks (30).
  - Ledger's `player_id` on creeper rows is who the creeper chased; on TNT, who lit it.
  - About 3 s; kept in `ledger/incidents.json`. `/api/incidents`.
- Moments (`_damage_moments`, weight `damage` x log2(1 + blocks)): explosions, fire and lava are sad moments;
  another player's take-downs are worded neutrally (often agreed).
- The year in review has a **Disasters** card.
- On the owner's server: 13 incidents, 457 blocks. The worst was a fire that burned 145 blocks of
  Crow_Shroom's oak house at -2,007, 1,838 on 10 April (4 recordings running); creepers repeatedly hit
  Crow_Shroom's hut at -5,499, 3,116.

✅ **Use 5 built 2026-11-23** (owner: "Yes, the heatmap").
- `ledger.heat(dim, from, to, kind)` counts players' actions per 16 x 16 square (`x >> 4`) with their mean
  height. Kinds: all, building, mining, fighting, storage. About 0.9 s for the whole log, 0.2 s for a day.
- `/api/heatmap/<dim>/<from>/<to>/<kind>` (kept for 40 queries).
- The page's **Activity heatmap** box (shown only with a Ledger log) draws an instanced mesh of flat squares
  above the ground. Colour goes from yellow to red on a log scale; no depth test, no fog. The span (day, week,
  month, all) is around the time slider, in this PC's time zone.
- On the owner's server the busiest square of all is Vakirath's base at 4,744, 376 (20,954 actions); a far mob
  farm leads fighting.

### 0z. Recordings played back exactly, all at once (raised 2026-11-23)

Owner: "are player movements accurate?" then "make sure everything is exactly like the recordings, so everything can
be played at once accurately".

Design by Fable, 2026-11-23:

1. ✅ **World clock.** The set-time game packet's i64 game time is shared by all recordings. Its packet id is found
   by behaviour (111 / 113 / 115 in the owner's 773 / 775 / 777 recordings). Per recording, `[tick, gameTime]`
   breakpoints, with pauses as jumps. `paths.world_offsets` gives one offset per stretch of overlapping play,
   from the save times; ServerReplay 3.4.x recordings without the clock keep the old estimate.
2. ✅ **Exact playback.** `paths.exact_rows` holds every movement and turn of a recording (`.exact.json.gz`, built
   on first view) and `/api/exact/<from>/<to>` serves it. The page uses it zoomed in at 1x or 10x: position,
   body yaw, head yaw and pitch, with each player's own recording first.
3. ✅ **Built 2026-11-23** (owner: "Yes, build it").
   - `mcsm/protocol.py`: per-version packet ids and entity types from the game's own `--reports`, run from the
     client jar and Prism's libraries and Java on this PC. Bundled as `assets/protocols.json` for 773-777; other
     versions are generated on first use.
   - Player flags (sneaking, sprinting, swimming, elytra) from set-entity-data index 0, and arm swings from
     `animate`.
   - Mobs from add-entity types: within 48 blocks of the recorded player, every 10 ticks, when moved 0.3 blocks.
   - Shown in exact playback (`exact2` cache).
4. **Deferred.** Held items and armour (the item codec changes every version; built since: parity step 4), mob metadata, and block changes from
   recordings (the terrain stays the backup).

Measured before the change: computed starts were typically 1.5–3 s after the file-name time, 90% within 7 s,
independent of length.

Checked on the owner's library after the change: 1,632 of 1,643 recordings carry the clock, 2 have pauses, and
they form 717 stretches of play. Where one player appears in two recordings at the same moment (8,353 pairs),
the positions agree: median 0.00 blocks, 90% 0.00, 99% 0.24. With the old timing the median was 0.69 blocks,
90% 2.54 and 99% 40.

### 0za. Recording like Flashback, in the history viewer (raised 2026-11-23)

Owner: "add free roaming for the camera i guess, and all the feature to record like flashback", then "add player
spectate/first person mode view", "add a dev mode that makes your life easier to navigate and troubleshoot", and
"add the ability to manually record a moments if not already existed".

- ✅ **Built 2026-11-23:**
  - free camera (WASD, Space/Shift, drag to look, scroll speed);
  - spectate (first person from the recorded look, or behind);
  - dev mode (live state, block under the mouse via `/api/blockat`, view links, copy debug info, go to,
    reloads);
  - Show panel.
- **Manual moments** already exist as *Highlights for videos*: Start (I), End (O), a title and Save, then Export
  to Flashback. Open question: also list them among the moments?
- ✅ **Decided 2026-11-23:** plan in the viewer, render in Flashback (owner: "Yes, that plan").
  - Flashback is the real game: every block change, item, particle, resource pack and shader. The viewer is a
    reconstruction.
  - Built: `mcsm/shot.py` with the Shot panel (keyframes, preview, best recording by player distance, Send to
    Flashback through the world clock) and *Prepare ahead*, which estimates time and disk first; the owner
    asked for "give a warning or make it adjustable".
  - The estimates on the owner's library: a day is about 3 min and 120 MB; everything is about 3.6 h and
    8.3 GB.
  - `docs/WORKFLOW.md` written: the owner asked for "a short guide on how to approach everything the most
    optimal way and find ways to reduce it".
- **The earlier proposal for recording in the viewer itself** (kept for quick overview clips):
  - camera keyframes on a timeline in the viewer: position, look and FOV at a time, smooth or linear between
    them, as Flashback does; free-camera views or spectate can be saved as keyframes;
  - a preview of the path;
  - export as a video from the browser (canvas capture at a fixed frame rate, played frame by frame at exact
    times, so the result doesn't depend on the PC's speed; WebM, then ffmpeg to MP4 as the joins already do);
  - optionally, the same keyframes written into the Flashback copies of the recordings.

  Open questions: resolution and frame rate (1080p60?), and whether to add text and music from the video
  editor.

### 0zc. Shader-like looks in the history viewer (raised 2026-11-23)

✅ **Built 2026-11-23** (owner: "Shader-like looks"): *Graphics* Off / Fancy / Ultra in Light.

- In Fancy and Ultra, the blocks use a lit material (`MeshLambertMaterial`) with sun shadow maps that follow
  the focus: 2048 px over ±90 blocks, or 4096 px over ±150 in Ultra.
  - Our faces wind clockwise, so the normal isn't flipped per side, and the shadow map draws the engine's
    front (inner) side.
  - Plants and slanted quads are lit as if facing up.
  - The brightness gain (1.6) is measured so Fancy averages the same as Off at the village.
- Also built:
  - a sky dome shader (sun, moon, stars, sunrise and sunset glow, rain);
  - distance fog;
  - ACES tone mapping;
  - additive glow sprites at light sources (built with each block piece);
  - water with fresnel sky reflection, a sun glint and waves.
- Not done: screen-space AO, bloom (both need post-processing passes that aren't vendored), and reflections of
  the world itself.

Owner: "would it be possible to have shader support or anything for the history viewing".

Real shader packs (Iris and OptiFine) are written for the game's own renderer and can't run in a browser.
**Proposal:** a *Graphics* setting with effects that give much of that look:

- sun shadows (shadow maps over the real blocks);
- soft ambient occlusion on top of the game's corner shading;
- bloom on torches and lava;
- distance fog and an atmospheric sky with a sun and moon;
- water with reflections and moving waves;
- filmic colour.

Quality levels: Off, Fancy and Ultra (slower). For final videos, Flashback runs inside the real game, so a
shader mod in that instance applies (to check: Iris with Flashback).

### 0zb. Viewer parity with the recordings (Fable's plan, 2026-11-23)

Owner: "i assume you should finish the parity for the viewer first, im not sure ask fable".

Fable's order, most visible per effort first:

1. ✅ **Entity data.** Built 2026-11-23 (owner: "Parity, Fable's order").
   - `paths.entity_data` walks entries by index, with the stable low serializer ids (byte, varint, varlong,
     float, bool, optional block pos); index 6 is always the pose.
   - From the owner's 24 May recording: 169 mob deaths, 597 hurts, 96 player pose changes and 690 hand uses.

   Fable's original plan for this step: a generic entity-data reader (skip by serializer, learn serializer ids
   from the recording: the one at index 6 is Pose, etc.). Then:
   - pose: sleeping, dying;
   - hand use: eating, bow, shield;
   - hurt flash (`hurt_animation` / `damage_event`) and death fall-over (`entity_event` 3);
   - flags and pose for mobs too.
2. ✅ **Time and weather from the recording.** Built 2026-11-23.
   - 1.21.x: dayTime is the second i64 of `set_time`.
   - 26.1+: the packet carries a list of world clocks. Clock 0 is the overworld (VarInt id, VarLong ticks, f32
     partial, f32 rate); it jumps to a whole day when someone sleeps.
   - Rain and thunder come from `game_event` 1, 2, 7 and 8. Thunder counts as rain.
   - On 24 May the owner's recordings show a midday thunderstorm around 21:18 real time.
3. ✅ **Riding.** Built 2026-11-23.
   - `set_passengers` gives `"r"` events (the vehicle's type, or empty when getting off; also when the vehicle is
     removed). Riders are players only.
   - Every entity's type is remembered, so the sit datapack's armour-stand seats count too.
   - In the owner's recordings: 63 armour-stand seats, 80 boats, 16 horses/mules and 2 nautili.
   - The page shows a sitting pose.
   - States (flags, pose, hand use, riding) now come with their last value before the window, however long
     ago (`EXACT_SUFFIX` `.exact4`).
4. ✅ **Held items and armour.** Built 2026-11-23.
   - `protocol.TABLE_VERSION` 2: tables also list `items` and `components` (from the reports' registries);
     an older cached table is made again.
   - `paths.equipment()` reads `set_equipment` (slot byte with 0x80 = more; item stack; components skipped by
     name). At a component it can't read it keeps what came before (the main hand is first).
   - `"eq"` events for the recorded player and other players; `history.exact()` turns them into one state per
     slot (`eq:mainhand`, `eq:head`, ...) with the value from before the window, or (when none) the first one
     after it. `EXACT_SUFFIX` `.exact5`.
   - The page draws armour from `entity/equipment/humanoid[_leggings]/<material>` on enlarged player boxes
     (leather tinted by its dye) and a held icon at the fist, slightly self-lit.
   - Seen in the owner's recordings on 1.21.10 to 26.3: diamond armour and tools, bows, shields, leads,
     fishing rods, and `hsj:` item models (shown as their base item: the server resource pack isn't on the PC).
   - Not drawn: armour trims, enchantment glint. Elytra (folded wings) and mobs' held items and armour were added
     2026-11-24 (mobs' `set_equipment` is now read too; `EXACT_SUFFIX` `.exact7`).
5. ✅ **Textured mobs.** Built 2026-11-23.
   - The models aren't hand-made. `mcsm/mobmodels.py` runs the game's own model code
     (`LayerDefinitions.createRoots()`), from the newest readable client jar (26.1 and later aren't
     obfuscated). It is a small JVM bytecode interpreter that knows the model builder classes (CubeListBuilder,
     PartPose, PartDefinition, MeshDefinition, LayerDefinition, CubeDeformation, MeshTransformer), string joins
     (`"tentacle" + i`) and static tables, and treats everything else as unknown.
   - On 26.3 it reads 262 layers in under a second; they are cached per jar as JSON (`mobs/` cache).
   - Guardian spikes are placed as the game's animation leaves them at rest.
   - Nothing of the game is bundled: models and textures (`/mobtex/`) come from the jar on the PC.
   - The page builds each mob from its layer:
     - shared geometry per cube and shared materials per texture (normal, hurt, burning);
     - variants picked per mob;
     - extra layers: sheep wool, drowned, stray and bogged outer layers, slime's see-through outside;
     - size scales for wither skeletons, ghasts, elder guardians and others.
   - Walk cycles from the speed, zombie arms, fish tails, squid tentacles, bat wings and spider legs.
   - Yaw now turns the short way between rows.
   - Dev: `__history.mobGallery()` lines up one of each kind in the sky.
   - Not done: babies (no flag recorded), variants from entity data, chests on chest minecarts, bats hanging.
6. ✅ **Blocks as they were at that moment** (first version, built 2026-11-23). `mcsm/moment.py`.
   - **Where the data is.** Flashback keeps chunk packets in `level_chunk_caches/<n>` (10,000 per member; a
     u32 length, then the packet), referred to by `level_chunk_cached` actions. Each `c<n>.flashback` part (5 min,
     length in `metadata.json` `chunks`) starts with a snapshot loading every chunk then loaded, so the world a
     recording saw at tick t = its part's snapshot + the stream to t. No light updates or chunk unloads are kept.
   - **Decoding.** `level_chunk_with_light` sections are paletted containers with global state ids (26.x: block
     and fluid counts; 1.21.x: one count). Light masks are longs or bytes, depending on the version: the
     decoder takes whichever reads to the packet's end. `block_update`, `section_blocks_update` and
     `respawn` are applied as well. Biome names come from the recording's own configuration packets.
   - **Block state names.** The protocol tables (`TABLE_VERSION` 3) carry every block with its properties. A
     block's states are every combination of its properties, sorted by name, the last changing fastest; this is
     checked against every id when the table is made.
   - **Where chunks are found.** `CacheIndex` notes where each chunk sits inside a recording's caches (once,
     ~1 s per member; `moment/*.chunkidx.json`).
   - **Merging recordings.** `world_at()` uses every recording running then: the most recently loaded copy of a
     chunk is the base, and all recordings' later changes are applied in world-clock order.
   - **Showing it.** `RecChunk` has `Chunk`'s interface, so `blockmesh.build(overrides=...)` meshes it.
     `world3d.moment_tile()` keeps the last 400 in `tiles-moment/`; `/api/momenttile/<layer>/<dim>/<tx>/<tz>/<t>`
     is built in the background (2 at a time, `pending` until ready); `/api/momentrecs/<t>` is for dev.
   - The page: during exact playback the 9 nearest pieces use moment tiles at T rounded to 30 s, swapped in
     when ready. Switch **As at that moment**.
   - Checked on the owner's 10 April build at 379, -2296: the village matches the backup and the
     not-yet-built parts differ (92 changes in the main piece).
   - ✅ **Live changes** (v2, built 2026-11-23). Between the 30 s steps every chunk with a change since the
     piece's moment is rebuilt alone, as it was a second after its latest change, and drawn over the piece.
     - `blockMeshes` groups faces by chunk; `userData.chunks` holds each chunk's index range, and the page
       hides a chunk by blanking its indices (kept to put back).
     - `/api/momentchanges/<dim>/<from>/<to>` lists every change in the exact window;
       `/api/momentchunk/<layer>/<dim>/<cx>/<cz>/<t>` builds one chunk.
     - Two at a time; about 0.8 s each once warm. Speed-ups that made it possible:
       - each recording part is read once (`_read_part`, then filtered by tick);
       - the chunk-cache index records each packet's chunk, so only wanted packets are read;
       - `build()` skips backup reads when the recordings cover every chunk it needs.
   - **Not yet:** light updates from neighbours only; block entities (sign text, banner patterns) not drawn;
     a change on a chunk's edge doesn't rebuild the neighbouring chunk (a face can show or hide a moment late).
7. ✅ **Dropped items.** Built 2026-11-23.
   - `item` entities are followed like mobs. `paths.dropped_item()` reads the stack from their entity data
     (index 8, serializer 7, with optional components (serializer 6) skipped before it); it shares
     `paths.item_stack()` with the equipment reader.
   - New events: `"it"` (which item; a state, so known from before the window) and `"gone"`
     (remove_entities: picked up, killed, despawned or out of view). Mobs use `"gone"` too and vanish at once
     instead of 16 s later. `EXACT_SUFFIX` `.exact6`.
   - The page draws an icon (`itemTexture`), turning and bobbing.
   - In the owner's 10 April recording: 572 items, mostly wheat, seeds, glow ink sacs and eggs.
8. ✅ **Chat bubbles** from the server log. Built 2026-11-23: the history's chat events per player
   (`chatBy`), an HTML bubble above the name tag; shown 4 s + 60 ms a character (at most 12 s), two messages at
   most; switch **Chat** in Show. The log's times are whole seconds.

**Not worth it:** particles, sounds, explosions beyond a flash, item-frame contents and maps, the block-break
crack animation.

The latent bug Fable found (packet ids of 128 and up) is fixed.

### 0w. End-of-year review for everyone and for each player (raised 2026-11-23, for the future)

**The ask:** "for future plans, i want to add a end of year progress for everyone, one that shows everyones
stuff and one for each individual player for more personal details. add this for the future."

**Design (reviewed with Fable 2026-11-23; not started).**

**Shape.** One builder, two outputs:
- `mcsm/review.py` makes one `review.json` per range: a server block plus one block per player. It is cached
  by range and a fingerprint of the library.
- **Live pages** for the owner: `/review/<year>` and `/review/<year>/<player>`, served by the history server
  with their own `review.html` (not inside history.html).
- **Export** for sharing: the same page with the JSON, skins and map images inlined. There is one file for the
  overview and one per player, and a player's file holds only their own block plus the server totals.
- **Share a card as a picture:** each card is drawn on a 1080 x 1350 canvas by its own draw function, then
  saved as a PNG (no DOM screenshots). Skins must come from the same origin or be inlined, or the canvas can't
  be saved.

**Cards.** "Log" = from the server logs (missing days lower it); "backup" = from Minecraft's statistics at
backup times (the card says "stats from <first backup> to <last backup>").

Server's year:
1. The year in numbers: days the server ran, players, total hours (sessions; log).
2. Players per month, new and returning (first join per player; log).
3. Busiest days and hours, a heatmap of session minutes in server-local time (log).
4. Top 5 moments (the moments finder's scores).
5. The world changed: 2 or 3 before/after map pairs where the surface changed most between the first and
   last backup in range (backup).
6. Deaths by cause: the top 5 and the oddest one (death events; log).
7. Records: longest session; furthest travelled, most mined, most placed (statistics deltas; backup).
8. Advancements: how many, the rarest, who got each first (dated in the advancement files).
9. Versions and mods over the year (changes between backups).
10. Month by month: hours and the top moment of each month.
11. Chat: how many lines, the busiest chat day, top words. No quotes unless switched on.

Each player:
1. Headline: hours, days played, rank ("2nd of 9"; sessions). The statistics' play time is a check: more than
   15% apart says "logs incomplete" and uses the statistics.
2. Hours by month, favourite hour and weekday.
3. Firsts in range: first join, advancement, death.
4. Travel: walked, sprinted, flown, by boat and horse (`*_one_cm` deltas; backup).
5. Blocks mined and placed (placed = `used` of block items), the top 3 each (backup).
6. Mobs killed (top 3) and what killed them most (backup).
7. Deaths: how many, the top cause, the worst day (log).
8. Advancements earned in range, and the rarest.
9. Builds and map art near where they played: the area on a map and a timelapse link ("near where you
   played": who built what isn't certain).
10. Played with most: minutes online together, top 3 (only on their own page).
11. Their best 3 moments.
12. Compared with everyone: ranks on 3 statistics (ranks, not percentiles, for a small server).

**Year boundary.**
- Default: the calendar year in the server's time zone. Options: the last 12 months, or a custom range.
- Statistics are never interpolated. Each boundary uses the nearest backup at or before it, and the card
  says which.
- No backup before the range: the baseline is zero only if the player first joined within the range;
  otherwise the card is marked "partial".
- A statistic that went down (a reset) is clamped to 0 and flagged.

**Privacy.**
- The owner's live view shows everything. Exports are filtered:
  - chat: totals only, no quotes;
  - "played with": only on that player's own page;
  - deaths: on (they are public in the game), with a per-player switch to hide them.
- An "exclude from the review" switch per player (reusing the ignore list).
- No IP addresses; UUIDs only for skins.

**Visuals.**
- 2D: SVG/canvas charts and top-down map pictures made on the server from the sampled surface.
- No embedded 3D: it would break the one-file export and can't go on a share card. Each build card instead
  gets an "open in the 3D viewer" link.
- A path heatmap over the map is a cheap later addition.

**Build order.**
1. ✅ `review.py` and the JSON; server cards 1, 2, 3, 6, 7, 8; player cards 1 to 8; live pages; boundary
   labels. Logs, statistics and advancements only: no recordings. **Built 2026-11-23** (owner: "Yes, build v1"
   with the suggested defaults).
   - `mcsm/review.py` `build()` makes the cards' JSON.
   - Each backup's snapshot in `player_history` now keeps the statistic groups (custom travel and counts,
     mined, used, killed, killed_by); `loadcache.CACHE_VERSION` is 3.
   - Placed = `used` of items that are blocks (the newest protocol table's block list).
   - Sessions with no end stop at the next server start or the last log line.
   - Pages: `/review[/<year>[/<player>]]` (`review.html`) and `/api/review/<year>` or `<from>_<to>`.
     There's a **Year in review** button in the viewer.
   - Checked on the library: 2026 has 7 players, 1,022 h, 186 days and 276 deaths. D_HumanCrafter's hours
     from the logs (481.2) match the game's own play time (481.2).
2. ✅ Share pictures (canvas) and the filtered export. **Built 2026-11-23** (owner: "Yes, version 2").
   - `review.html` describes each card once as data. The same data draws the HTML card and a 1080 x 1350
     canvas picture (no DOM screenshots); faces are drawn from the skins as 8 x 8 data URLs.
   - **Export…** fetches the page itself and adds `window.REVIEW_DATA` (filtered) and the faces, then saves one
     file. A player's file has only that player plus the server's block; the overview's has everyone's hours
     only. **Include deaths** (on by default) can drop the deaths cards and first deaths.
   - Checked: Vakirath's file is 28 KB and works offline. Pictures were checked for the headline, travel and
     blocks cards.
3. Moments, before/after maps, builds, played-with.
4. Heatmaps from recordings; a video version.

**Traps.**
- Merge renamed players by UUID before counting (show the latest name).
- Leave ignored players out before ranking.
- Bedrock players have no Mojang skin: use a default.
- Hour cards use one stated server time zone (summer time included).
- Split sessions at midnight and at the range's edges. A session with no leave (a crash) ends at the next
  server start.
- Never open recordings while building the review: use the cached indexes.

**Open questions for the owner.**
- Calendar year as the default (a December ritual), or the last 12 months?
- Are the privacy defaults right (no chat quotes in exports; "played with" only on a player's own page;
  deaths shown)?
- Which players get a page: everyone who played in the range, or a chosen list?
- A video version later (cards and music) for the server's channel?

### 0v. YouTube-style transitions and title animations (raised 2026-11-23)

**The ask:** "can we add animation for this just like on popular youtube videos etc.
https://www.youtube.com/watch?v=SAOm9_hY39I . Such as the foreground sweep, match cut, perspective shift,
momentum cut, and more" (video: "No One Will Teach You These Minecraft Transitions"; the screenshots show
big blocky 3D titles in the world, glowing, one colour each).

**Design (Fable, 2026-11-23).** A = camera keyframes the app writes into the Flashback edit (real in-game),
B = an ffmpeg effect where exported clips are joined, C = guidance only.

| Transition | How | Needs |
|---|---|---|
| Foreground sweep | A (+B) | a solid block 1-3 blocks from the camera path (real blocks from the backup): shot 1 ends with it filling the frame, shot 2 starts behind another; cut on the covered frame. No block: a wipe |
| Match cut | C + A | two shots with the same composition: onion-skin of shot 1's last frame over shot 2's first in the 3D view, "align camera" button; hard cut |
| Perspective shift | A | one shot: orbit/crane around a player or text (SMOOTH keys, maybe FOV) |
| Momentum cut | A (+B) | shot 1 ends and shot 2 starts moving the same way at the same speed (no stop at the cut) |
| Whip pan | A + B | fast turn over 4-6 ticks at the cut, optional directional blur |
| Zoom-through | A | push into a doorway/block/text, cut on the dark frame, pull out |
| Fade, dip to black/white, wipes, pixel "block wipe" | B | ffmpeg `xfade` |
| Speed ramp | A | TIMELAPSE keys around the cut |

- **Shots:** one shot = one scene's export range; a small "sequence" file beside the edit lists shots
  (edit, scene, range) and a transition per cut; "Split here" makes two scenes with adjacent ranges; the
  owner exports each scene; the join step joins them in order with the transitions.
- **Title animations missing:** per-letter animation (drop-in, wave, typewriter), swing/flip-in (rotation),
  bounce/overshoot and shake, exit animations, colour gradients/pulse, a glow halo (text displays have no
  bloom: bigger faint copies behind, or a bloom pass on the clip), later truly blocky letters from
  block_display entities.
- **Build order:** 1. transitions at the join (fade/dip/wipe/block wipe/whip blur, chosen per cut) ->
  2. per-letter animations + rotation + gradient + glow halo -> 3. sequence/shots with "Split here" ->
  4. camera recipes (whip, momentum, orbit, speed ramp, then foreground sweep and zoom-through) ->
  5. match-cut onion-skin -> 6. block letters.
- **Pitfalls:** `xfade` re-encodes and overlaps clips (shorter total, music beats shift; hard cuts don't);
  SMOOTH keys overshoot at abrupt moves (use LINEAR/guard keys for whips); under a timelapse a 5-tick whip
  can be one frame (work in video time); backup blocks may be stale (check in the real view); per-letter x
  3D layers x halo multiplies entities (cap it).
- ✅ **Step 1 done 2026-11-23** (owner: "Join transitions first"): `videojoin.TRANSITIONS` (13: cut,
  cross-fade, dip to black/white, whip blur, block wipe, wipes, slides, zoom, circle, dissolve) per cut,
  ffmpeg `xfade` chain with the sound cross-fading, lengths capped to the clips; the app's **Join videos…**
  window (order, every cut / each cut, length, song); `--transition(s)`, `--transition-length`.
- ✅ **Step 2 done 2026-11-23** (owner: "Yes, title animations"): letters one by one (typewriter, fade, pop,
  drop with bounce), bounce, flip-up, shake; leaving by fading, shrinking, falling or rising; colour gradient
  (per-letter colours in one text component in the world, per-letter `\1c` on the video); glow halo (faint
  bigger copies in the world, a blurred layer on the video); in the world, in the editor's preview and on the
  video (where per-letter movement shows as popping). Letter texts get at most 4 3D layers (entity count).
  Not yet seen in the real game (in-world packets checked by tests only). Next: step 3, shots and "Split here".

### 0u. Timelapse parts, own camera, ignored players (raised 2026-11-22)

✅ **Done 2026-11-22.** The ask, after the owner's first timelapse ("it worked so far, although i don't
understand why it makes 9 timelapses"): "fix it all, and also i want to manually be able to look around in
the world and show a timelapse as well as an option", then "also add the option to ignore permanently some
players, as they were not supposed to join ever".

Design (Fable reviewed): parts under 2 s of video are left out and the speed worked out again so it still
fits 3 minutes; a join step (ffmpeg concat, copy when the parts match, else re-encode; music replaces the
sound, loops, fades out); the Timelapse button opens a 3D view of the build (terrain + real blocks from the
backup after the build, the editor's MAP3D moved to a shared `map3d.js`) with a preview (player boxes at
timelapse speed) and three cameras: automatic, own views (one = fixed; more = linear glide spread over the
whole timelapse, across parts), or none ("I'll set it in Flashback"). Ignored players: one list for all
servers (name + UUID + other names), applied right after loading (players, events, sessions, recordings they
made, other recordings' player lists, positions in the history viewer).

Open: Flashback's FOV isn't set (the preview uses 70, Minecraft's default); whether Flashback exports a
moving camera smoothly with LINEAR keyframes in a timelapse is untested in the real game.

### 0t. Quiet but busy: building, map art, searching (raised 2026-11-22)

✅ **Steps 1-3 done 2026-11-22** (owner: "Yes, build it"): movement stretches (`mcsm/activity.py`) as moments in
the list, the story and on the map (area outlined), stats between backups in their description, Keep = best
3 minutes. ✅ Step 4 (owner: "Timelapse of builds"): the Timelapse button on building/map-art moments (Fable's
design). ✅ Step 3/5 (owner: "Backup changes on map"): the surface comparison between backups
(`mcsm/changes.py`, Fable reviewed) on the history map (Changes toggle + list) and as moments; it also confirms
building moments. 0t is complete.

**The ask:** "sometimes players can spend long hours looking like their doing nothing but they have lots
going on. like making a massive map on the ground or looking for something" (the moments finder only sees
log events).

**Design (Fable, 2026-11-22):** a new kind of moment, `work`, found from data the app already has:
1. **Movement from the recordings** (cheap, minute-precise; build first): per player, 1-minute cells of
   the decoded paths (own recording preferred). *Building/working* = 45 min or more (gaps under 10 min merged)
   within ~48 blocks, with real motion inside (path length well above net displacement); near-zero motion or a
   perfectly regular loop = AFK/farm, dropped. *Exploring/searching* = 30 min or more visiting many new
   64-block cells (zig-zag = searching, straight = journey). *Map art/terraform hint* = a large flat area
   (100+ blocks, height constant, rows back and forth). Only players seen in some recording are found.
2. **Stats between backups** (cheap, coarse): blocks placed/mined, walked/flown per player per backup
   interval (`player_history`), to title and boost the stretches ("placed 41k blocks, mostly concrete" = map
   art; "elytra 300 km" = exploring), or as a moment without a recording.
3. **Surface change between backups** (moderate, cached; confirmation): for the areas of long stays only,
   compare the surface tiles before/after (heights, colours): proof that something big appeared and its
   area. Colour change on flat ground = map art; height change = build/terraform.
- **Score** grows slowly with time (`w * log2(1 + hours)`, x stats/diff boost, x players, x points of view),
  so a 3-hour confirmed build ranks like a PvP fight; no 10-minute cap for this kind; its own filter.
- **Keep** offers a **timelapse** of the area and span (the existing timelapse planner, one per covering
  recording; default for building/map art) or the **best 2-5 minutes** (densest stretch or the final reveal;
  default for exploring).
- Build order: `mcsm/activity.py` with tests (incl. AFK) → into the moments list and the map (area drawn) →
  stats titles → Keep → timelapse → surface diff.

### 1. Activity-aware timelapse of an area (requested 2026-11-19)

**The ask:** keep a fixed camera on an area (a base or town) and make a timelapse that shows
buildings going up. Players aren't always there, so the timelapse should automatically
**play only when someone is in the area** and skip the empty time. It should show the real
date/time, or ideally show the build **block by block**. The result should give easy,
structured timestamps.

**Proposed design, in phases (each phase is useful on its own):**

- **Phase A: smart cut list for a fixed-camera render (recommended first).**
  1. The owner defines an *area* once: a name, a dimension, and a box (x1,z1 to x2,z2, optional
     y range). Add an "areas" config (`mcsm-areas.json` next to the download, or entered in the
     app). Ideally pick the box by dragging on the 3D live map.
  2. Work out the *activity windows*: when was at least one player inside the area? Sources,
     best first:
     - live-map track recordings (`--record`, 1 position per second): exact;
     - (later) player positions decoded from the replay itself (Phase C);
     - logs only: joins/leaves give "someone was online", too coarse alone, but useful
       to rule out empty time.
     Merge windows closer than N minutes and pad each by a few seconds.
  3. The owner renders the area once with a fixed camera from a **ServerReplay chunk
     recording** (`recordings/chunks/<area>/`, which records an area continuously whether or not
     players are near), or from any replay covering it.
  4. `mcsm timelapse` outputs, for that render:
     - an **EDL cut list** that keeps only the active windows (DaVinci Resolve can import an
       EDL as a timeline, giving the cuts automatically), each speed-ramped to fit a target
       length;
     - an **SRT timestamp overlay** (e.g. "Day 12 · Sat 4 May · 20:31"), plus title-card markers
       at gaps ("3 days later");
     - **chapter/structured timestamps**: one per session in the area, labelled with who was
       there.
  - Reuses: `sync.VideoTimeline`, `exporters/markers.py`, the live track `.jsonl` format.
  - Open question for the owner: target video length, or a fixed speed (e.g. 60×)?
- **Phase B: build progress from world snapshots (true "block by block" at snapshot level).**
  Compare the area's blocks between successive world downloads or host backups (PebbleHost
  makes backups) using `mcsm/terrain.py`'s region reader extended to full block decoding. Then
  render the build growing in the 3D viewer: added blocks appear in order of snapshot, and
  within a snapshot by height (bottom-up), so it reads like a build animation. Export it as
  a browser-rendered video (MediaRecorder) or an image sequence. Accuracy is limited to the
  snapshot interval (e.g. daily).
- **Phase C (research): real block-by-block order from replays.** Decode block-change packets
  (and player positions) from `recording.tmcpr` / `cN.flashback`. This gives the exact time
  every block was placed, so the timelapse can play per block and Phase A no longer needs
  live tracks. Risk: the packet format changes with every Minecraft protocol version, so it
  needs per-version packet ID tables. Start with the server's current version only.

**Recommendation given to the owner:** start with Phase A (reliable, works with tools you
already use, low risk), then Phase B for the block-by-block look. Treat Phase C as
research. **Waiting for the owner to confirm** the order and answer the open question.

**Owner decisions 2026-11-19:** go **Flashback-first**; target length **3 minutes as an option**
(fixed speed also offered). **Phase A is done** (see `docs/TIMELAPSE.md`): areas, activity windows
from live-map tracks (fallback: log sessions), target-length/fixed-speed plan, Flashback copy with
activity markers + editor timeline (camera HOLD keyframe + TIMELAPSE track, export range), real
date/time SRT and chapters. Next: owner tests in Flashback; then Phase B.

**Update 2026-11-19: the owner likes Flashback's in-game editor.** They asked whether the
tool uses it. Answer given: not yet. `mcsm` only *reads* Flashback replays and writes files for
external editors (SRT/EDL/CSV). Revised recommendation: make the timelapse **Flashback-first**
(Phase A output goes into Flashback), keeping the Resolve EDL as a fallback. See backlog #2.

### 2. Flashback editor integration (raised 2026-11-19)

**The ask (owner's words):** "I know that Flashback, you can edit stuff in Flashback, and I
really like that editor. Is it using that method?"

**Proposed design:**
**Status:** 2a ✅ done (`mcsm flashback`); 2b ✅ done as part of the timelapse (editor-state
format fully researched; see `docs/FLASHBACK.md`). Both await a real-Flashback test by the owner.

- **2a. Write markers into a copy of a Flashback replay.** The `metadata.json`
  marker format is known (see `mcsm/replays.py` docstring): `"markers": {"<tick>": {"colour":
  int RGB, "position": {"position": [x,y,z], "dimension": "minecraft:..."}, "description": str}}`,
  with tick = (event time - replay start) / 50 ms. Add e.g. `mcsm sync --flashback-markers OUT.zip`,
  which copies the replay zip with merged markers (deaths, chat, advancements, joins, and later
  "entered area X" / activity start/end). **Never modify the original file.** Colour per event
  type, matching `sync.TYPE_COLOURS`. Verify that Flashback opens the copy and shows the markers
  (owner test).
- **2b. Generate a Flashback editor timelapse setup.** A fixed camera keyframe
  over the area, plus speed/time keyframes that skip idle periods and slow down during activity.
  **Unknown:** how and where Flashback stores editor state (keyframes, tracks). Next step: read
  the Flashback source (editor state / keyframe classes and serialization) before promising it.
- Open questions for the owner: Flashback and Minecraft versions in use (formats verified against
  Flashback master, Nov 2026); a test replay to confirm the markers/timeline load.
