# 2026 & 2025 Montage Workflow & Product Roadmap (`v1.0`)

Written 2026-12-07 based on the core goal of **Minecraft Server Master (`mcsm`)**: turning a full year of
multi-version ServerReplay / Flashback recordings (`1.21.5`, `1.21.10`, `1.21.11`, `26.1.2`, `26.2`, `26.3`)
into seamless year-in-review montages — always editing on safe copies, never touching original recordings.

---

## The Recommended Seamless Montage Workflow

> **Key rule:** Avoid baking one full song independently into every short clip if multiple clips share a
> chapter song — otherwise the audio restarts or clashes at every cut. Either film clips with music as a
> timing guide and lay continuous chapter songs during assembly, or use MCSM's **Song span (`Skip Intro`)**
> handoff so Clip 2 continues at the exact second Clip 1 ended.

### Phase 1 — Discover & Shortlist the Whole Year First (History Viewer)
1. Open MCSM → **History** tab → **Moments** panel.
2. Filter by **unreviewed** (plus **gatherings (3+ players)**, **deaths**, **building**, **celebrations**, **damage**).
3. Triage quickly: **Keep** (creates a highlight), **Skip** (hides from queue), **Maybe** (review later).
4. Click **Export highlights to Flashback** — MCSM creates **short safe copies** (only the 1–5 min window around
   each moment) routed automatically to the matching PrismLauncher Minecraft version (`Flashback 1.21.11`,
   `Flashback 26.1.2`, etc.) and syncs their server events.

### Phase 2 — Film Cameras & In-World 3D Captions in Flashback (Safe Copies Only)
1. Always open a **Safe Copy** (never an Original — `mcsm-link` locks Originals read-only by default, and
   MCSM's Videos tab has a 1-click **Make safe copy** button).
2. Jump straight to the action via **MCSM → Events & Moments** and animate your Flashback camera keyframes.
3. Add **live 3D in-world captions** via **MCSM → In-World Captions** (`+ Place where I'm looking`, fixed in
   3D world space with real shaders, lighting, and occlusion behind blocks/players).
4. Optional audio in Flashback: add/trim/fade/split/EQ/duck directly on Flashback's `mcsm music` timeline track.
   - For multi-clip continuous music chapters: either mute `mcsm music` before exporting (add continuous master
     song in Phase 3), or copy the **Song span end time** into the next clip's **Skip Intro (s)**.
5. Export each clip from Flashback numbered in story order (`01_Welcome.mp4`, `02_PvP_War.mp4`, …).

### Phase 3 — Seamless Final Assembly
- **In MCSM:** Use the upcoming **Montage Project / Multi-Song Joiner** to combine clips in order with smooth
  transitions and continuous chapter songs (or export an EDL/timeline to **DaVinci Resolve** for fine-tuning).
- Mixes `1.21.5`, `1.21.11`, `26.1.2`, and `26.2` clips together seamlessly with zero version friction.

---

## The 5 Product Changes to Reach a Finished `v1.0`

### 1. Montage Project Tab & Multi-Song Stitcher — DONE
Tie the entire pipeline together in one screen (`2026 Montage`, `2025 Montage`):
- Implemented in `mcsm/montage.py`, `mcsm/videojoin.py` (`render_montage`), `mcsm/cli.py` (`mcsm montage`), and the **Montage** tab in `mcsm/gui.py`.
- Reorderable clip list imported directly from Kept Highlights, Flashback Safe Copies, or an exported `.mp4` folder.
- Per-clip status pipeline: `Shortlisted` -> `Safe Copy (MC version)` -> `Exported (.mp4)` -> `Done`.
- Continuous multi-song chapters spanning arbitrary clip ranges, per-clip trims/game volume/transitions, cross-version resolution/fps normalization, MP4 rendering, and **DaVinci Resolve `.fcpxml`** timeline export.

### 2. Multi-Version `mcsm-link` (`1.21.11`, `1.21.10`, `1.21.5` + `26.1+`) — DONE
- Parameterized `companion/build.gradle` + `fabric.mod.json` builds unobfuscated `26.1+` and Intermediary-remapped `1.21.5`, `1.21.10`, `1.21.11` jars (`mcsm-link 0.7.0`) from one shared codebase.
- `mcsm/flashlink.py`, `mcsm flashback-link install --instance all`, the desktop **Install into ALL** dialog, and `.github/workflows/build-installer.yml` match and bundle all 4 versions automatically.

### 3. Flashback Panel Polish — DONE
- Beats UI collapsed behind an optional toggle.
- Added **Undo / Redo**, **real-time paused editing preview**, rich styling/3D depth/outlines/gradients/animations, follow-up linking & `+ Cut here & next` / `Appear Here (Now)`, **Caption Groups**, **non-teleporting 3D Mouse Move**, multi-song Flashback timeline editing & DSP, and **optional 3D In-World Synced Song Lyrics** (`LyricsService`).
- Auto-syncs sidecars (`flashback/mcsm/<uuid>.json`) whenever highlights are exported or safe copies are created.

### 4. Streamline Desktop App UI Around the 4 Core Steps — DONE
Reorganized `mcsm/gui.py` into 5 clean tabs with hover tooltips on every button:
1. **Library** (backups & recordings)
2. **Find Moments** (History viewer + Gatherings + Keep/Skip triage)
3. **Flashback Studio** (Safe copies, multi-version add-on install, replay/song overview)
4. **Montage** (Clip pipeline, multi-song chapters, transitions, MP4 render & Resolve XML)
5. **Tools** *(Statistics report, Live map, Export data, Flashback markers & timelapse, Video & music sync)*

### 5. End-to-End Verification & `v1.0.0` Release — READY FOR OWNER RELEASE
- Full Python test suite passing (302 tests, 0 non-`tzdata` failures) + all 4 `mcsm-link 0.7.0` builds verified + GitHub Actions `Build installer` updated for all 4 MC versions.
- Owner can publish a GitHub Release (`v1.0.0` targeting `claude/exciting-cannon-d0r8dm`) whenever ready so the Start Menu app updates cleanly via the built-in updater.
