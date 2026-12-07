# mcsm-link: native Flashback add-on for Minecraft Server Master

Fabric client mod (`v0.7.0`) supporting **Minecraft `1.21.5`, `1.21.10`, `1.21.11`, and `26.1+`**. Adds a native
**MCSM** ImGui panel directly inside Flashback's editor with live world-anchored 3D captions, multi-song timeline audio
editing, optional 3D in-world synced lyrics, server events & moments jumping, and the local `127.0.0.1` link server.

## What it does inside Flashback

- **MCSM menu + fail-safe ImGui panel**: hooks `WindowType.renderAll()`, `MainMenuBar.renderInner()`, and
  `ReplayUI.handleBasicInputs()` (`@Pseudo`, `require = 0`, auto-disables cleanly on error; discovers Flashback's shaded
  ImGui package at runtime from `ReplayUI.font`, so it builds without Flashback's proprietary jar).
- **Safe-copy protection**: Original replays are locked read-only by default (with a clear banner and opt-in unlock);
  safe copies created in MCSM are immediately unlocked for editing.
- **Live world-anchored 3D captions** (`WorldCaptionManager`, `SidecarData`, `GameRendererMixin`):
  - Client-side `Display.TextDisplay` entities (up to 256 captions) rendered in **both live preview and Flashback video
    export**, defaulting to **`fixed`** world anchoring (real parallax, shaders, lighting, and depth occlusion).
  - **60-step Undo / Redo**, real-time paused editing preview, 16 entrance / 6 idle / 8 exit animations, bold/italic/
    underline/strikethrough, 2-colour gradients, outlines, 3D extruded depth, glow halo, and style presets.
  - **Follow-up linking & rapid timing**: `+ Chain next`, `+ Cut here & next`, `+ Stack below`, `Appear Here (Now)`,
    `End Here (Now)`, quick `Gap` & `Lasts` pills, and `Preview chain`.
  - **Caption Groups**: organize texts into custom collapsible sections (`Intro`, `Meeting`, `Fighting`, `Outro`, etc.).
  - **Non-teleporting 3D Mouse Move**: Left-Drag slides smoothly from the current spot (zero jump), Shift+Click snaps to
    blocks/walls, Scroll pulls closer/further in place, Ctrl+Scroll resizes, Alt+Scroll rotates, Right-Click finishes.
- **Multi-song Flashback timeline editing & DSP** (`AudioProcessor`, `FlashbackBridge`):
  - Add multiple MP3/WAV/OGG/FLAC/M4A songs inside Flashback; each song gets its own named Flashback `AUDIO` track.
  - Trim, loop, split at playhead, volume/pan, fade curves, ducking zones, 3-band EQ, speed, reverb, muffle, reverse.
  - Beats list collapsed under an optional toggle.
- **Optional 3D In-World Synced Lyrics** (`LyricsService`):
  - Auto-fetch synced lyrics from LRCLIB or load local `.lrc`/`.srt` files, then place them in their own `Lyrics` group
    either **along your Flashback camera path** or **where you're looking**, with 1-click `Re-sync timing` and removal.
- **Events & Moments tab**: lists server deaths, advancements, chat, joins, and ranked moments (including 3+ player
  physical gatherings) with click-to-jump.

## Build & install

Build with Java 25 and Gradle 9.8.2:
- MC 26.1+: `gradle build` -> `build/libs/mcsm-link-0.7.0+mc26.1.jar`
- MC 1.21.x: `gradle clean build -Pmc_target=1.21.11` (or `1.21.10`, `1.21.5`) -> `build/libs/mcsm-link-0.7.0+mc1.21.11.jar`

CI builds all 4 jars into `mcsm/assets/mod/`. Install into any or all PrismLauncher Flashback instances via
**Flashback Studio -> Install the Flashback add-on…** (or `mcsm flashback-link install --instance all`).
