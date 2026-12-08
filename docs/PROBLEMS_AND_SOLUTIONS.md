# Problems Encountered & How We Solved Them

A complete log of the real-world issues hit while building and using **Minecraft Server Master (MCSM)** and the **`mcsm-link`** Flashback companion mod for multi-version year-in-review montages (`1.21.5`, `1.21.10`, `1.21.11`, `26.1.2`, `26.2`, `26.3`), along with root causes and exact fixes so they never come back.

---

## 1. Flashback Add-on (`mcsm-link`) & Multi-Version Minecraft

### 1.1 Only Minecraft `26.1+` worked — older `1.21.5` / `1.21.10` / `1.21.11` recordings couldn't use `mcsm-link`
- **Problem:** The server spanned `1.21.5`, `1.21.10`, `1.21.11`, `26.1.2`, `26.2`, and `26.3`. `mcsm-link` only targeted unobfuscated `26.1+` (Java 25), so older Flashback instances couldn't load the mod.
- **Root cause:** Minecraft `1.21.5`–`1.21.11` require Intermediary-remapped Fabric jars (`net.fabricmc.fabric-loom-remap`, Java 21 bytecode), while `26.1+` uses unobfuscated jars (`net.fabricmc.fabric-loom`, Java 25). In addition, `DisplayAccessor` had a `Vector3f` vs `Vector3fc` type mismatch, `1.21.5` used `WorldVersion.getName()` (vs `name()`), and `Screenshot.takeScreenshot` took 2 args on `1.21.5` vs 3 args on `1.21.10+`.
- **Solution (`0.7.0`, commit `e644e4d`):**
  - Parameterized `companion/build.gradle` with `-Pmc_target=1.21.5|1.21.10|1.21.11|26.1.2` to build all 4 targets from one codebase.
  - Used raw `EntityDataAccessor` in `DisplayAccessor`, `FabricLoader` for MC version lookup, and parameter-type reflection for `Screenshot.takeScreenshot`.
  - Updated `mcsm/flashlink.py`, the desktop multi-select installer (`Install add-on…`), and `.github/workflows/build-installer.yml` to build, bundle, and auto-match all 4 jars.

### 1.2 "Move with Mouse" teleported 3D captions when the cursor entered the viewport
- **Problem:** Clicking `Move with Mouse` immediately jumped the 3D text to wherever the mouse cursor happened to sit on the edge of the panel.
- **Root cause:** Hover raycasting overwrote the caption's world coordinates on the very first frame before any click/drag occurred.
- **Solution (`0.6.3`):** Made `Move with Mouse` completely non-teleporting: the text stays put until you **Left-Click & Drag** (relative `dragOffset` sliding), **Shift + Click** snaps onto a block face/top, **Scroll** moves closer/further in place, **Ctrl+Scroll** resizes, **Alt+Scroll** rotates yaw, **Right-Click** finishes, and **Revert** cancels.

### 1.3 Chained follow-up 3D captions took too many clicks to time
- **Problem:** Timing sequential captions (e.g., dialogue lines or title sequences) required manually typing start/end ticks for every line.
- **Solution (`0.6.2`–`0.6.3`):** Added `+ Cut here & next`, `Appear Here (Now)`, `End Here (Now)`, `Until End`, quick `Gap:` (`-0.3s`..`+1s`) and `Lasts:` (`2s`..`6s`) pills, `Go Start` / `Go End`, and collapsible **Caption Groups** (`Intro`, `Meeting`, `Fighting`, `Outro`, plus custom groups and `Lyrics`).

### 1.4 Audio inside Flashback was way too loud and the slider didn't seem to adjust volume until "Apply"
- **Problem:** Songs added inside Flashback blasted at full volume; dragging the volume slider barely changed loudness near the bottom and did nothing until manually clicking `Apply all audio edits to timeline track`.
- **Root cause:**
  1. The volume slider was linear `0–250%`, so the entire comfortable background music range (`-24 dB` to `-10 dB`, linear `0.06`–`0.30`) was squished into the leftmost ~3 pixels of the bar.
  2. Default volume on song import was `100%` (`1.0` linear gain).
  3. Changing the slider only updated sidecar state and did not re-render/refresh Flashback's timeline `AudioKeyframe` or invalidate Flashback's cached audio buffers until clicking Apply.
- **Solution (`0.7.1`, commit `5aa06fd`):**
  - Replaced the linear `0–250%` slider with a **perceptual logarithmic `0–100%` bar** (`gain = (pct / 100)^2.5`) showing both `%` and `dB`, so the entire bar feels smooth and usable.
  - Set default volume on import to a comfortable **`55%`** (`~0.22` gain / `-13 dB`) and rendered it immediately on import.
  - Added automatic live apply (~450ms debounce after slider release, instant on `Mute`/`20%`/`35%`/`50%`/`75%`/`100%` and presets) plus `FlashbackBridge.invalidateFlashbackAudioBuffers()` so Flashback's waveform & playback update immediately.

### 1.5 Desktop "Remove song" button didn't clear songs from Flashback Studio
- **Problem:** Clicking `Remove song` in MCSM's Flashback Studio left the song listed in the table and on Flashback's timeline.
- **Root cause:** `fbpanel.set_music(..., None)` only cleared legacy `doc["music"]` and left `doc["songs"]` intact, and only removed `"mcsm music"` from `editor_states` instead of all `"mcsm: ..."` tracks.
- **Solution (`mcsm/fbpanel.py`, `mcsm/videomusic.py`):** Cleared both `doc["music"]` and `doc["songs"]`, and removed all `mcsm*` audio tracks from `editor_states`, verified with a regression test.

### 1.6 No fast keyboard shortcuts to add Keyframes (especially on `1.21.5`–`1.21.11`)
- **Problem:** Trying to bind `Add Camera Keyframe` under `Preferences` showed only Export Filename / Interpolation / Advanced settings; older Flashback `0.39.10` (`1.21.5`–`1.21.11`) didn't even have a `Keybinds` menu at all, and on `0.40+` (`26.1+`) `Keybinds` is its own top-bar menu item where only Camera had a bindable slot.
- **Solution (`0.7.4`–`0.7.5`):**
  - Built native **1-key hotkeys for all 9 Flashback keyframe types** (excluding Audio Track) directly into `mcsm-link` (`FlashbackBridge.triggerKeyframeAtPlayhead()` + `McsmPanel` floating popup renderer): `K` (Camera), `R` (Camera Orbit), `E` (Track Entity), `H` (Camera Shake), `V` (FOV), `G` (Speed), `L` (Timelapse), `T` (Time of day), and `F` (Freeze).
  - Works identically on **all** MC versions (`1.21.5`, `1.21.10`, `1.21.11`, `26.1.2`, `26.2`), auto-creates tracks if needed, integrates with Flashback's native `Ctrl+Z`/`Ctrl+Y` Undo/Redo, and ignores keystrokes while typing in text fields.

### 1.7 Missing custom item texture (`hsj:queens_eye`) in Flashback `26.1.2` and `26.2`
- **Problem:** Custom Hero's Journey items showed missing pink/black textures when playing back server replays in Flashback.
- **Root cause:** The server used the **Hero's Journey** datapack/resource pack (`hsj:*`), which was not installed or enabled in the local PrismLauncher Flashback instances.
- **Solution:** Installed `HerosJourney-v2.0.2-Data-Resource-Pack.zip` (pack format `[84, 0]`) into `Flashback 26.1.2` and `HerosJourney-v2.0.3-Data-Resource-Pack.zip` (pack format `[88, 0]`) into `Flashback 26.2`, and enabled them in `options.txt` alongside `"vanilla"`.

### 1.8 Flashback's native Audio Track right-click popup only had `Tick` and `Remove`
- **Problem:** Right-clicking an audio waveform on Flashback's timeline gave no way to cut before/after the playhead, split, fit to export range, fade, or adjust volume without switching back to a separate panel.
- **Solution (`0.7.6`):** Added `FlashbackAudioPopupMixin` hooking `AudioKeyframe.renderEditKeyframe` across all MC versions (`1.21.5`–`26.2`), injecting live-applying **Cut BEFORE playhead**, **Cut AFTER playhead**, **Split in 2 at playhead**, **Fit Export (In->Out)**, **Uncut full**, **Move Start**, **Quick Volume**, **Quick Fades**, **Duck 4s here**, and **Open full Audio/EQ/Lyrics panel** directly inside Flashback's timeline right-click menu (and mirrored live-applying cut buttons inside `Music & Beats`).

---

## 2. History Viewer (`history.html`) Bugs & Performance

### 2.1 Left sidebar overlapped the bottom timeline bar
- **Problem:** Moment cards and controls in the left panel extended behind the bottom timeline bar, making lower items unreadable/unclickable.
- **Solution (commit `accd04c`):** Added a `ResizeObserver` on `#timeline` in `mcsm/assets/web/history.html` to dynamically constrain the sidebar's `maxHeight` above the timeline.

### 2.2 Couldn't tell which moment was currently playing or already reviewed
- **Problem:** Clicking through dozens of moments made it hard to see which card was active or which moment the timeline playhead was passing through.
- **Solution (commits `1ec4dd5`, `a8ee27c`):** Added active card highlighting (`▶ PLAYING` / `● RELIVING`), a sticky `Now on` banner (`Show card`, `Next moment ▶`), `SEEN` badges, Year (`2026`/`2025`) & sort filters, and live `syncPlayingMoment()` playhead tracking (`▶ PLAYING NOW` / `● HERE NOW`).

### 2.3 Switching `First person <-> Behind` stopped Minecraft music
- **Problem:** Toggling camera view while spectating/reliving cut off in-game music playback.
- **Root cause:** Music only ticked while `SPECFP` was strictly true in first-person mode.
- **Solution (commit `9afa765`):** Kept music active in both First-person and Behind spectate modes.

### 2.4 First-time player join hung Relive on `"Finding them…"` (plus Nether/End & filter bugs)
- **Problem:** Clicking **Relive** on a player's very first join stuck on `"Finding them…"` because the player hadn't emitted a movement packet before the moment's exact start timestamp; Nether/End moments also didn't switch dimensions automatically, and refreshing cleared the player filter.
- **Root cause:** Relive looked up the player strictly at `moment.start` before their first spawn position existed in the recording track, and didn't fall back to the recorder's POV if out of range.
- **Solution (commit `f549a5e`):** Added `firstPosTime` lookup to jump to the player's first real spawn position (with clean fallback to the recorder's POV if out of range), auto-switched `#dim` on Nether/End moments in Play & Relive, preserved `#mPlayer` across refreshes, refreshed `reliveCaption` on load, and cleared stale `playUntil`.

### 2.5 Browser 3D History Viewer felt heavy for fast browsing & triaging
- **Problem:** Running a full Three.js 3D browser viewer just to skim hundreds of moments, mark Keep/Skip, and open clips in Flashback used unnecessary CPU/RAM and felt slow compared to native Minecraft.
- **Solution (commit `8f29afd`):** Built a **native zero-browser Find Moments Studio** directly in `mcsm/gui.py` (`tk.Canvas` timeline strip + instant filterable Moments table + live chat/event preview + `K`/`M`/`S`/`Enter` keyboard triage + 1-click **`▶ Watch in Flashback`** that cuts a fast trimmed safe copy, syncs events, and launches the matching Minecraft version). Kept the browser 3D map optional at the bottom.

---

## 3. Desktop App Workflow, Safety & Quality-of-Life

### 3.1 Workflow confusion: Find Moments vs Flashback Studio vs Montage
- **Problem:** It wasn't clear whether to edit clips inside Flashback first or add them to the Montage tab first, and the unused `Open a Flashback edit…` button added clutter.
- **Solution (commits `f664477`, `b0d3881`, `e8d5a5c`):**
  - Removed the unused `Open a Flashback edit…` button.
  - Added a top-right **`Guide & Hotkeys`** scrollable cheat-sheet window in `mcsm/gui.py` AND an in-game **`Keys & Guide`** tab inside Flashback's `MCSM` panel explaining the exact 4-step workflow:
    1. **Find Moments** → Keep (`K`) & `▶ Watch in Flashback`
    2. **Inside Flashback** → Camera (`K`), 3D Texts/Lyrics, export `.mp4` clips
    3. **Repeat** for each kept moment
    4. **Montage tab (at the end)** → import `.mp4` folder, order clips, attach continuous multi-song chapters, render final `.mp4` (or DaVinci Resolve `.fcpxml`)

### 3.2 Needed to delete old Safe Copies & open replay folders directly from Flashback Studio
- **Problem:** Cleaning up test/watch safe copies or grabbing exported `.mp4` files meant manually hunting through PrismLauncher folders in File Explorer.
- **Solution (commits `fa7446a`, `2b434b7`):**
  - Added multi-select **`Delete copy`** (`fbpanel.delete_safe_copy`), which snapshots editor state before removing the copy/sidecar/registry entry and **strictly refuses to delete Originals**.
  - Added a right-click context menu on Flashback Studio rows: **Open replay in folder**, **Open Flashback folder**, **Open exported videos folder**, plus quick copy/song/delete actions.

### 3.3 Opening a replay still required manually launching the right Minecraft version & picking the replay
- **Problem:** With 5 different Flashback Minecraft versions (`1.21.5`, `1.21.10`, `1.21.11`, `26.1.2`, `26.2`), opening a replay from MCSM meant manually finding the right PrismLauncher instance, booting Minecraft, opening Flashback, and hunting for the right recording.
- **Solution (`0.7.3`, commit `02a368f`):**
  - Added **1-click `▶ Open in Flashback`** (toolbar, Double-Click, Enter, right-click menu on Flashback Studio, and wired into **Find Moments -> `▶ Watch in Flashback`**).
  - If that exact Minecraft instance is **already running**, MCSM calls `POST /open-replay` on `mcsm-link` to switch straight into that replay immediately (refusing safely if connected to a multiplayer server).
  - If **not running yet**, MCSM writes `<flashback>/mcsm/auto_open.json` and launches that exact PrismLauncher instance; as soon as Minecraft reaches the title screen, `mcsm-link` consumes the trigger and calls `Flashback.openReplayWorld(Path)` automatically.

---

### 10. 3D/2D Text & "Now Playing" HUD Showed in Live Preview but Disappeared in Exported `.mp4`
- **Problem:** When exporting a clip whose Export In (`startTick`) was greater than `0` (e.g., `ticks 6091..6900`), Flashback exported the video and music fine, but both in-world 3D captions and the Now Playing music card did not appear in the exported `.mp4`.
- **Root Cause:** Bytecode inspection of `ExportJob.doExport` across Flashback `0.39.10`, `0.40.0`, and `0.43.6` revealed that `ExportJob.getCurrentTickDouble()` returns ticks **relative** to `ExportSettings.startTick()` (`0.0 .. endTick - startTick`), NOT absolute replay ticks — Flashback itself always computes `settings.startTick() + currentTickDouble` when calling `EditorState.applyKeyframes(...)`. Meanwhile `FlashbackBridge.activeTickDouble()` returned raw `getCurrentTickDouble()`, so captions/songs at tick `6160..6900` never triggered during `0..809`. Additionally, on MC `26.1+`/`26.2`, `GameRenderer` runs `extract(...)` before `render(...)`.
- **Solution (`mcsm-link 0.8.6`):**
  - Updated `FlashbackBridge.activeTickDouble()` to return `job.getSettings().startTick() + job.getCurrentTickDouble()` during export.
  - Added `@Inject(method = "extract", at = @At("HEAD"), require = 0)` to `GameRendererMixin` alongside `renderLevel` so MC `26.1+` and `26.2` sync 3D captions before entity extraction.
  - Switched `NowPlayingOverlay` elapsed time to `FlashbackBridge.realSecondsBetween(...)` (timelapse/speed-accurate) and added an `F1` Hide-HUD preflight warning + automatic unhide when exporting with `No GUI = OFF`.

### 11. Synced Lyrics Were ~16 Seconds Out of Sync on a Continued / Split Song (`Blow Me Away`)
- **Problem:** On a continued clip (`02 Breaking Benjamin - Blow Me Away.flac`, `205.333s`, offset `0:45.3`), lyrics were ~16 seconds early compared to the music, and `Re-sync timing` moved a clipped line (`Show me the way`) to 22 ticks *before* the clip's audio start.
- **Root Cause:**
  1. On LRCLIB, a mis-tagged upload claimed `duration: 205s` while actually containing the `189s` radio-edit timestamps (`[00:11.74] They fall in line`) instead of the full `205s` Halo 2 timestamps (`[00:27.68] They fall in line`, agreed on by 10 other `205s–206s` candidates). Because `LyricsService.smartSearch` only compared duration and broke ties by API order, it auto-picked the mis-tagged entry.
  2. `WorldCaptionManager.resyncSongLyrics` didn't clamp lines to `[song.offset, song.offset + clip_length * speed]`, and `spawnLyricsInWorld` omitted `lyric_offset` and `speed` when checking `clipMaxSongSec`.
  3. Audio cut/split/continue methods (`cutBeforePlayhead`, `cutAfterPlayhead`, `splitAndSendToNextClip`, `sendRestToNextClip`, `fitClipToExport`) used `(tickDiff)/20.0` instead of `FlashbackBridge.realSecondsBetween(...)` and did not auto-resync placed 3D lyrics.
- **Solution (`mcsm-link 0.8.10`):**
  - Added consensus + end-of-song fit ranking, deduplication, and `(duration, 1st mm:ss)` labels in `LyricsService.smartSearch` (verified live: #1 for `Blow Me Away` `205.333s` is now `1st 0:28` / `27.68s`).
  - Fixed `resyncSongLyrics` & `spawnLyricsInWorld` clamping with `lyric_offset` and `speed`, switched cut/split/continue math to `realSecondsBetween(...)`, and auto-resynced 3D lyrics on every audio move/nudge/cut/sync change.
  - Added a 1-click **`Sync`** button beside every lyric line so pausing when a line starts singing snaps all lyrics, 3D captions, and future continuations into exact tick sync instantly.

### 12. Clicking `Install add-on…` After Updating to `0.8.10` Downgraded Flashback Back to `0.8.9`
- **Problem:** After installing the `0.8.10` MCSM Desktop build and clicking `Install add-on…`, Flashback still loaded `0.8.9` (missing the new lyric ranking & 1-click `Sync` button).
- **Root Cause:** Inno Setup in-place upgrades kept old `mcsm-link-0.8.*.jar` files in `_internal\mcsm\assets\mod\`, and `mcsm/flashlink.py` sorted jars alphabetically (`sorted(glob(...))[-1]`), where `"0.8.9" > "0.8.10"` because `'9' > '1'`.
- **Solution (`mcsm-link 0.8.11`, `mcsm/flashlink.py`, `installer/mcsm.iss`):**
  - Switched `bundled_mods()` and `installed_version()` to numeric tuple sorting via `_jar_mod_version()` (covered by a unit test for `0.8.10 > 0.8.9` and `0.10.0 > 0.9.9`).
  - Added `[InstallDelete]` to `installer/mcsm.iss` to remove stale `mcsm-link-*.jar` files on upgrade.
  - Added `v<VERSION>` to the in-game MCSM panel title bar and pinned Lyrics controls above the scrollable lyrics list.
