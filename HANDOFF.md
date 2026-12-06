# Hand-off notes: the owner, their server, file-format research, pitfalls

Reference material written 2026-11-20 at the end of the first session and shortened 2026-12-06 (the
parts that had gone out of date were removed: old state, old next steps, the starter prompt). The
live state is in `PROJECT_STATUS.md`; the standing rules are in `CLAUDE.md`. Read a section here
when you need it. Section numbers are the original ones.

## 1. Moving to another session or account

Give the new GitHub account write access to `MEZTKING/Minecraft-Server-Master` (or transfer / fork it,
then update the URLs in `README.md`, `docs/INSTALLER.md` and `PROJECT_STATUS.md`), connect GitHub in
claude.ai, and start from the branch `claude/exciting-cannon-d0r8dm` (the only branch; there is no
`main`). The owner's files (backups, recordings, videos) are not in the repository. When the owner
asks for "the link", give the newest installer (the `latest-build` pre-release, or the release page
once a release exists).

## 5. The owner: context and preferences

- Plays and edits videos on **Windows**. Hosts on **PebbleHost**. Fabric server. Downloads
  backups as zips (about 15 GB each, mostly region files).
- Records with **ServerReplay** (server-side mod) in **Flashback** format, and **likes Flashback's
  in-game editor** → features should target Flashback first (decided 2026-11-19).
- Timelapse: a fixed camera over an area that only plays while someone is there; **3 minutes as
  the default target, with fixed speed as an option** (done).
- Wants "one unified glorious section" to view, edit and analyse everything across all backups
  and recordings "as if it's one recording" (backlog #0b: built as the library + history viewer).
- Short messages; often adds requests mid-task. Recap decisions back. Ask only for decisions
  that are genuinely theirs.

## 6. The owner's real server (from their report, 2026-11-19; aggregates only)

The owner uploaded `Main_world_report.html` (made with an older build). It is **not** in the
repo (private data). Ask them to upload it or a new one again if needed. Facts:

- World folder `Main_world`. `level.dat` says **26.1.2** (data version 4790), but the logs show the
  server ran **1.21.5 (2025-04-16 → 2025-11-04, 40 starts) → 1.21.10 (→ 2026-02-12, 32) →
  1.21.11 (2026-02-16 → 2026-04-14, 5) → 26.1.2 (2026-04-20 → 2026-05-18, 16)**. So backups before
  2026-04-20 use the **old** folder layout. Both are supported now.
- 11 players, 266 log files, 7,595 events (2,627 joins, 1,286 chat, 279 advancements, 242
  commands, 177 deaths, 93 starts, 13 crashes), 762 Flashback replays, 12 mods (Distant Horizons,
  Geyser-Fabric, **Server Replay 3.4.1+26.1**, C2ME, Fabric API, Fabric Language Kotlin,
  FerriteCore, Krypton, **Ledger**, Lithium, Sodium, spark), world 14.7 GB (1,158 overworld,
  351 nether and 16 end region files).
- ServerReplay player folders are named `Recordings for_ NAME (uuid)` (custom
  `player_recording_name`; the colon becomes `_` on Windows). All recordings are under
  `recordings/players/`.
- Two players had no uuid in usercache: `5ou1s` and `InsidiousCrow` are old names of Vakirath and
  Crow_Shroom (found 2026-11-21 from `UUID of player` log lines; now merged).
- **Ledger** (block-logging mod) is installed; its database `Main_world/ledger.sqlite` is read by
  `mcsm/ledger.py` (see `PROJECT_STATUS.md` backlog 0zd).
- Later checks on the real backups (15 backups, about 600 GB) are recorded per item in
  `docs/BACKLOG_DONE.md` and `docs/CHANGELOG.md`.

The problems found in that report are all fixed or closed (`docs/BACKLOG_DONE.md` section 0).

## 8. Research findings (verified from source; do not redo)

### Flashback (github.com/Moulberry/Flashback, master, Nov 2026)
- A replay is a `.zip` in `<.minecraft>/flashback/replays/` holding `metadata.json`,
  `c0.flashback`, `c1.flashback`, …, optionally `icon.png` and `level_chunk_caches/`.
  `metadata.json`: `uuid`, `name`, `version_string`, `world_name`, `data_version`,
  `protocol_version`, `total_ticks`, `markers {"<tick>": {colour 0xRRGGBB, position?
  {position [x,y,z], dimension}, description?}}`, `chunks {"cN.flashback": {duration ticks,
  forcePlaySnapshot}}`. **No start time.**
- Chunk binary (big-endian): `u32 magic 0xD780E884`, `VarInt N` + N identifiers (VarInt length +
  UTF-8; the i-th has id i), `u32 snapshot_size` + snapshot, then records `VarInt id, u32 size,
  payload` until EOF.
- Actions: `flashback:action/next_tick` (one per tick), `…/real_time_clock_optional`
  (payload `0x00` + i64 epoch ms; non-zero first byte = delta form), `…/move_entities`,
  `…/create_local_player`, `…/game_packet` (version-specific), `…/configuration_packet`,
  `…/level_chunk_cached`, `…/accurate_player_position_optional`.
- `move_entities` payload: `VarInt levelCount`; per level: `ResourceKey dimension`,
  `VarInt count`; per entity: `VarInt id, f64 x, f64 y, f64 z, f32 yaw, f32 pitch, f32 headYaw,
  bool onGround`. Only **changed** entities are written each tick, so carry values forward.
- Editor timeline: `<.minecraft>/flashback/editor_states/<replay uuid>.json`. The exact minimal
  valid format, and why each field is required, is in `docs/FLASHBACK.md`. Key points: write
  `enabled: true`, explicit export ticks, and `history: {"entries": [], "position": 0}`; track ids
  are `CAMERA` / `TIMELAPSE`; interpolation is the enum name (`HOLD`). A file that fails to load
  is deleted by Flashback.

### ServerReplay 3.4.1 → arcade library (github.com/CasualChampionships/arcade, branch 26.3, module arcade-replay)
- Flashback writer: `io/writer/flashback/FlashbackWriter.kt`, `FlashbackChunkedWriter.kt`;
  `util/flashback/FlashbackMeta.kt`, `FlashbackAction.kt`.
- Writes the same `metadata.json` keys (`name` stays "Unnamed"; `world_name` from settings).
  `total_ticks` is absolute and `duration` per chunk is a delta (the 1-tick lengths in
  real files: ServerReplay 3.4.0 / 3.4.1 never wrote `next_tick` or `move_entities`; 3.5.2+ is correct).
- Also writes **`arcade_replay_meta.json`**: `name` (player), `location`, `epoch_time_ms` (**save
  time**, not start), `accumulated_paused_time` (`HH:MM:SS`), `mods`, `settings`.
- Actions (**id = enum ordinal**, header lists them in this order): `action/level_chunk_cached`,
  `configuration_packet`, `create_local_player`, `game_packet`, `move_entities`, `next_tick`,
  `simple_voice_chat_sound_optional`, `encoded_simple_voice_chat_sound_optional`. **No
  real_time_clock, no accurate_player_position.** Namespace prefix unverified (probably
  `flashback:`). Snapshot size is written directly (no placeholder). 6000-tick chunks.
- `create_local_player` payload: `UUID, f64 x, f64 y, f64 z, f32 yaw, f32 pitch, f32 headYaw,
  Vec3 velocity, GameProfile, VarInt gamemode`. **No entity id.** The recorded player's
  entity id appears only in `move_entities`. Heuristic: the id whose first position equals
  this position. The `ExactEntityPosition.write` layout used in its `move_entities` is **not
  verified** against Flashback's reader layout above: check it with a real file.
- **Verified 2026-11-21 on real ServerReplay 3.5.2/3.6.0 files:** namespaces are
  `flashback:action/…` for all but the last (`arcade-replay:action/encoded_simple_voice_chat_sound_optional`);
  `next_tick` count per chunk = `chunks.*.duration`; `move_entities` parses with Flashback's
  layout above (f64 x,y,z, f32 yaw,pitch,headYaw, bool) and gives sensible coordinates, so it is
  the same as Flashback's. File-name times are UTC on the owner's server (start from save time
  is 3–17 s after the file-name time). These versions write correct `total_ticks`.
- Output: `<recordings>/<player folder>/<date>/` raw folder → `<date>.zip`. Date pattern
  and time zone come from `DateTimeUtils.getFormattedDate` (arcade-utils), **not verified**
  (README example `2024-05-11--19-19-55`; treated as server local time).

### ReplayMod (.mcpr)
- Zip with `metaData.json` (`date` = start epoch ms, `duration` ms, `serverName`,
  `mcversion`, `players` uuids, `generator`), `markers.json` (`realTimestamp` ms),
  `recording.tmcpr`. Unfinished recordings: `<name>.mcpr.tmp/` folders.

### Minecraft 26.1 world layout (minecraft.wiki "Java Edition level format", history 26.1 snap6)
- `players/stats`, `players/advancements`, `players/data` (were `stats`, `advancements`,
  `playerdata`). Dimensions: `dimensions/minecraft/{overworld,the_nether,the_end}/{region,
  entities,poi}`.
- `level.dat`: `spawn {dimension, pos [x,y,z], yaw, pitch}`; `difficulty_settings {difficulty
  "hard", locked}`; game rules → `data/minecraft/game_rules.dat`; world-gen settings and seed →
  `data/minecraft/world_gen_settings.dat`; weather → `data/minecraft/weather.dat`. Day time's
  new location: unknown.

## 10. Environment notes and pitfalls learned

The first four notes are about Claude cloud (Linux) sessions; work is now also done on the owner's
Windows PC.

- **Tags can't be pushed** from Claude cloud sessions → releases go through the GitHub UI.
- **tkinter**: the default `python3` (3.13) lacks it. Use `/usr/bin/python3.12` (python3-tk) with
  `xvfb-run -a` for GUI tests and screenshots (`import -window root file.png`).
- **Playwright/Chromium** is preinstalled. WebGL screenshots need
  `--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader`.
- three.js r160 was vendored with `npm pack three@0.160.0` (MIT licence in
  `mcsm/assets/web/vendor/`).
- PyInstaller builds on Linux for checking the spec (`installer/mcsm.spec`). The real Windows
  build is CI only (`installer/build_windows.ps1`).
- Research subagents (web fetch) worked well for reading mod source on GitHub. Ask for verbatim
  quotes and "not found" instead of guesses.
- Pitfalls already fixed (don't reintroduce them):
  - argparse treats `--area -100,…` as an option → `cli.normalise_argv`;
  - Tk objects garbage-collected on a worker thread stall tests → `gc.collect()` after destroying a root;
  - re-rendering list rows with innerHTML every update loses clicks → update rows in place;
  - temp extraction contexts must stay open while replays are used (`cli._OPEN`, GUI
    `server_stack`);
  - Flashback copies need a new uuid; never overwrite `editor_states` files;
  - selective extraction must count skipped region files from the zip listing.
