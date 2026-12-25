package mcsm.link;

import java.util.HashMap;
import java.util.Map;

/**
 * Plain-English hover tooltips for every button, toggle, preset and dynamic label in MCSM's in-game
 * Flashback panel and timeline audio right-click popup.
 */
public final class UiTooltips {
    private static final Map<String, String> EXACT = new HashMap<>();

    static {
        // Header
        EXACT.put("Undo", "True MCSM Undo (Alt+Z): undoes your last caption, audio cut/split, volume, lyric, or HUD edit.");
        EXACT.put("Redo", "True MCSM Redo (Alt+Y): reapplies the edit you just undid.");
        EXACT.put("+ Cam Key (K)", "Drop a Flashback Camera Keyframe at the current playhead using your exact camera angle (shortcut: K). Auto-creates a Camera track if needed.");
        EXACT.put("Reload", "Reload this replay's MCSM sidecar JSON from disk (pulls in any changes made in the MCSM desktop app).");
        EXACT.put("Save", "Save all unsaved MCSM caption, music, lyric, and HUD changes to disk right now.");
        EXACT.put("Next #", "Assign and save the next unused playback sequence number (#01, #02, ...) to this recording (synced with Export & MCSM Flashback Studio).");
        EXACT.put("Clear", "Clear the saved playback sequence number from this recording.");
        EXACT.put("Save as Seq #", "Save this clip number as this recording's playback sequence order in MCSM Flashback Studio & Montage.");

        // Music & Beats — Song list & timeline placement
        EXACT.put("+ Add song...", "Pick an MP3, WAV, OGG, FLAC or M4A song via file browser to add to its own Flashback timeline audio track.");
        EXACT.put("Music Library", "Open your full indexed MCSM Music Library right here inside Flashback — sorted and filtered by Scene Vibe, Category, YouTube Safety, BPM, Favorites & Search!");
        EXACT.put("Hide Library", "Collapse the in-game Music Library browser and stop any preview playback.");
        EXACT.put("Refresh Lib", "Reload your music index, favorites, ignored folders, and latest YouTube Copyright Test verdicts from MCSM Desktop.");
        EXACT.put("Clr", "Clear the music library search box.");
        EXACT.put("Stop Prev", "Stop the currently playing song audition preview.");
        EXACT.put("+Add", "Attach this song directly onto its own Flashback timeline audio track (and auto-fetch synced 3D lyrics!).");
        EXACT.put("+Drop", "Attach this song starting 5 seconds BEFORE its beat drop (uses your custom picked drop if you set one!).");
        EXACT.put("Set Drop = Here", "Save the current song timestamp at the playhead as YOUR custom beat drop (synced to Music Library, Suggest Music & Copyright Test!).");
        EXACT.put("Start @ Drop (-5s)", "Set Skip Intro to 5 seconds before this song's drop and update Flashback's timeline so the buildup lands cleanly on the drop!");
        EXACT.put("Rep", "Replace the currently selected song track in this replay with this song.");
        EXACT.put("Play", "Play the full song right inside Flashback (instant streaming with live seek & volume!).");
        EXACT.put("Drop", "Play the full song starting right at its detected/custom beat drop inside Flashback!");
        EXACT.put("-15s", "Jump the song preview back 15 seconds.");
        EXACT.put("+15s", "Jump the song preview forward 15 seconds.");
        EXACT.put("*", "Unstar this song (synced with MCSM Desktop favorites).");
        EXACT.put(".", "Star this song as a Favorite (boosts it in Best Match & syncs with MCSM Desktop).");
        EXACT.put("Hide Blocked", "Hide songs marked Blocked worldwide on YouTube (recommended).");
        EXACT.put("Safe Only", "Show only songs verified as Safe on YouTube.");
        EXACT.put("Safe+Claimed", "Show songs verified as Safe or Claimed (OK for Unlisted/Public).");
        EXACT.put("All YT", "Show every song regardless of YouTube copyright status (including Blocked).");
        EXACT.put("Favs", "Show only your starred favorite songs.");
        EXACT.put("Inst", "Show only mostly-instrumental tracks (great under voice/chat).");
        EXACT.put("Unused", "Hide songs already attached to this replay.");
        EXACT.put("Best Match", "Sort songs by best fit for the selected Scene Vibe (boosting Favorites & YouTube Safe songs).");
        EXACT.put("Title", "Sort songs alphabetically by title.");
        EXACT.put("YouTube", "Sort songs by YouTube safety (Safe -> Claimed -> Region-Blocked -> Untested -> Blocked).");
        EXACT.put("Vibe", "Sort songs by primary cinematic vibe.");
        EXACT.put("BPM", "Sort songs by detected tempo (BPM).");
        EXACT.put("Len", "Sort songs by duration.");
        EXACT.put("Category", "Sort songs by folder/genre category.");
        EXACT.put("Hide Cats", "Tick categories (like Mainstream, Movie, or Other) to hide them from the Music Library list — saved automatically! You can also right-click any category pill.");
        EXACT.put("[Hide Cats]", "Collapse the Hide Categories toggles.");
        EXACT.put("Show All", "Unhide every hidden music category.");
        EXACT.put("Asc", "Ascending sort order (click to flip to Descending).");
        EXACT.put("Desc", "Descending sort order (click to flip to Ascending).");
        EXACT.put("< Prev", "Previous page of matching songs.");
        EXACT.put("Next >", "Next page of matching songs.");
        EXACT.put("Change file...", "Replace the selected song with a different audio file while keeping its track slot.");
        EXACT.put("Remove song", "Remove the selected song from this replay, its Flashback timeline audio track, and any 3D lyrics linked to it.");
        EXACT.put("Timelapse Studio", "Create one or multiple independent timelapses inside the same video (with automatic 1.0x normal-speed music on export!).");
        EXACT.put("+ Marker (M)", "Drop a coloured timeline marker right at the current playhead (shortcut: M) — appears on Flashback's timeline ruler AND organized in MCSM's Markers tab!");
        EXACT.put("+ Add Marker Here", "Pin this coloured marker right onto Flashback's timeline at the current playhead and save it to MCSM's Markers organizer.");
        EXACT.put("+ Save Marker", "Save this timeline marker onto Flashback's timeline ruler and MCSM's Markers tab.");
        EXACT.put("Use Now", "Update the marker timestamp to the current playhead tick.");
        EXACT.put("Here", "Move this timeline marker to the current playhead tick.");
        EXACT.put("Edit", "Edit this timeline marker's title, category/colour, or notes.");
        EXACT.put("Save Changes", "Save edits to this timeline marker and update its dot on Flashback's timeline.");
        EXACT.put("Xmas Chests: OFF", "Christmas Chests are OFF — chests always render as normal wood even on Dec 24-26. Click to cycle OFF -> AUTO -> ON live!");
        EXACT.put("Xmas Chests: AUTO", "Christmas Chests are AUTO (vanilla Minecraft Dec 24-26 behavior). Click to cycle OFF -> AUTO -> ON live!");
        EXACT.put("Xmas Chests: ON", "Christmas Chests are FORCED ON (holiday present textures anytime). Click to cycle OFF -> AUTO -> ON live!");
        EXACT.put("Off (Normal)", "Always show normal wooden chest textures in replays & exports, even on Dec 24-26.");
        EXACT.put("Auto (Dec 24-26)", "Use vanilla Minecraft behavior (Christmas present chests on Dec 24-26 based on PC date).");
        EXACT.put("Force On", "Force Christmas present chest textures on any date (great for holiday replays!).");
        EXACT.put("Hide Timelapses", "Collapse the Timelapse Studio builder.");
        EXACT.put("Set TL Start", "Mark the current playhead position as the start of your new timelapse.");
        EXACT.put("Set TL End", "Mark the current playhead position as the end of your new timelapse.");
        EXACT.put("+ Add Timelapse", "Create a clean independent Flashback Timelapse track for Start -> End at your chosen output length (with optional Soft Start/End ramp — normal 1x speed resumes automatically in any gap!).");
        EXACT.put("Soft Start", "Smoothly accelerate from 1.0x up to timelapse speed using a cubic ease-in-out curve instead of an abrupt jump.");
        EXACT.put("Soft End", "Smoothly decelerate from timelapse speed back down to 1.0x at the end instead of an abrupt stop.");
        EXACT.put("Make Soft", "Convert this instant timelapse in-place into a smooth Soft Start / Soft End speed ramp with the same exact output length!");
        EXACT.put("Make Instant", "Convert this Soft Start/End timelapse back into a constant-speed linear Flashback Timelapse track.");
        EXACT.put("Clear all TLs", "Remove all Timelapse tracks from this replay.");
        EXACT.put("Preview 1x Music", "Hear your song at exact 1.0x exported pitch & tempo straight through all timelapses while pressing P in Flashback (temporarily mutes Flashback's sped-up audio track).");
        EXACT.put("Preview 1x Music (Exact Export Sound)", "Hear your song at exact 1.0x exported pitch & tempo straight through all timelapses while pressing P in Flashback (temporarily mutes Flashback's sped-up audio track).");
        EXACT.put("[Stop 1x Preview]", "Stop 1x live preview and restore Flashback's timeline audio track.");
        EXACT.put("Jump to Song End", "Jump the playhead to the exact replay tick where this song finishes after accounting for all timelapses!");
        EXACT.put("Set Out = Song End", "Set Flashback's Export Out (O) marker to the exact replay tick where this song finishes (accounting for all timelapses!).");
        EXACT.put("Auto-enable music timelines on export", "ON by default: automatically turns ON any hidden/muted Flashback music timeline tracks before exporting (including via File -> Export to video). Uncheck only if you want muted music tracks to stay silent in the export.");
        EXACT.put("Enable now", "Re-enable all hidden/muted Flashback timeline audio tracks right now.");
        EXACT.put("Lock Music 1x through timelapses (lossless post-mux)", "Recommended whenever you have timelapses/speedups: Flashback exports clean video without speeding up your music, then MCSM losslessly mixes your songs at pure 1.0x speed straight onto the MP4!");
        EXACT.put("Del", "Delete this song or caption item (Alt+Z to undo).");
        EXACT.put("Go", "Jump the Flashback playhead directly to where this item starts.");
        EXACT.put("+ Put at export start", "Render this song with your current edits and place its start at Flashback's blue Export Start (I) mark.");
        EXACT.put("+ At playhead", "Render this song with your current edits and place its start right at the white playhead line.");
        EXACT.put("Split at playhead", "Split this audio clip into 2 independent draggable clips right at the white playhead line (and remember the split point).");
        EXACT.put("Split in 2 at playhead", "Split this waveform into 2 independent draggable clips right at the playhead (remembers exact split point; Alt+Z to undo).");
        EXACT.put("Hide track", "Remove this song's audio track from Flashback's timeline while keeping the song saved in MCSM's list (Alt+Z to undo).");
        EXACT.put("Split -> next clip", "Cut this clip cleanly at the playhead AND save the exact 2nd half timestamp so your next Flashback recording can click '+ Continue' to pick up right where it ended.");
        EXACT.put("Send rest -> next clip", "Keep this clip as-is and save its exact ending timestamp so your next Flashback recording can continue the song seamlessly.");
        EXACT.put("-1s", "Nudge this audio track 1 second earlier on Flashback's timeline.");
        EXACT.put("+1s", "Nudge this audio track 1 second later on Flashback's timeline.");
        EXACT.put("-beat", "Nudge this audio track 1 detected beat earlier on Flashback's timeline.");
        EXACT.put("+beat", "Nudge this audio track 1 detected beat later on Flashback's timeline.");
        EXACT.put("-> Playhead", "Move the start of this audio clip directly to the current white playhead line.");
        EXACT.put("-> Export In", "Move the start of this audio clip directly to Flashback's blue Export Start (I) mark.");

        // Music Presets
        EXACT.put("Normal", "Reset EQ/FX to clean balanced audio at moderate level and update the timeline immediately.");
        EXACT.put("BG Quiet", "Soft background music preset (-21 dB with smooth 1s fade-in and 1.5s fade-out) so voices/game audio stand out.");
        EXACT.put("Epic", "Punchy cinematic preset with boosted bass & sparkle, subtle reverb, and normalization.");
        EXACT.put("Muffled", "Heavy underwater / behind-a-wall muffled filter with reverb — great for flashbacks or intros.");
        EXACT.put("Slow+Reverb", "Dreamy 0.85x slowed-down speed with lush reverb.");

        // Trim, Cut & Non-destructive Add-Back
        EXACT.put("Cut BEFORE playhead", "Trim everything before the white playhead off the start of this song (advances Skip Intro; full original song is preserved so you can always add it back!).");
        EXACT.put("Cut AFTER playhead", "End this audio clip cleanly at the white playhead line (also saves the continuation point for your next Flashback recording).");
        EXACT.put("Fit to export (In->Out)", "Trim this song so it starts at Export In (I) and ends cleanly at Export Out (O).");
        EXACT.put("Fit Export (In->Out)", "Trim this song so it matches your blue Export In (I) -> Export Out (O) range.");
        EXACT.put("Uncut full", "Restore the entire untouched original song (Skip Intro = 0, full length).");
        EXACT.put("Loop", "Repeat this song continuously to fill your clip length.");
        EXACT.put("+5s start", "Pull back 5 seconds of audio you previously cut off the start (from the untouched full song).");
        EXACT.put("+ Add back start", "Restore everything you previously cut off the start of this song, keeping the end aligned.");
        EXACT.put("+5s end", "Extend the end of this clip by 5 more seconds from the untouched full song.");
        EXACT.put("+ Add back end", "Restore the entire rest of the song after your cut/split.");
        EXACT.put("Same track", "When ticked, 'Re-attach rest' appends the rest onto this SAME timeline audio track instead of creating a second track element. Untick to open a separate track with independent volume/EQ.");

        // Volume, Fades, Ducking, EQ & FX
        EXACT.put("Mute", "Set song volume to 0% (silent) and update the timeline immediately.");
        EXACT.put("20%", "Set song volume to 20% (very quiet background) and update the timeline immediately.");
        EXACT.put("25%", "Set song volume to 25% (quiet background) and update the timeline immediately.");
        EXACT.put("35%", "Set song volume to 35% (soft background) and update the timeline immediately.");
        EXACT.put("50%", "Set song volume to 50% (comfortable montage level) and update the timeline immediately.");
        EXACT.put("75%", "Set song volume to 75% (prominent music) and update the timeline immediately.");
        EXACT.put("100%", "Set song volume to 100% (full original loudness) and update the timeline immediately.");
        EXACT.put("BG -24dB", "Auto-match this song's actual loudness to -24 dB (soft background music level across clips) without clipping.");
        EXACT.put("Balanced -18dB", "Auto-match this song's actual loudness to -18 dB (recommended consistent montage music level across all clips) without clipping.");
        EXACT.put("Loud -14dB", "Auto-match this song's actual loudness to -14 dB (punchy hype/action loudness) without clipping.");
        EXACT.put("Match -18dB", "Auto-match this song's actual loudness to -18 dB (consistent balanced loudness across clips) and update timeline immediately.");
        EXACT.put("Flat EQ", "Reset Bass, Mid, and Treble 3-band EQ sliders back to 0.0 dB and update the timeline.");
        EXACT.put("Smooth", "Use an S-curve cosine fade for the smoothest volume fade-in/out.");
        EXACT.put("Linear", "Use a straight-line linear volume fade-in/out.");
        EXACT.put("Exp", "Use an exponential fade curve (stays louder longer, then drops quickly).");
        EXACT.put("Normalize", "Auto-level peak loudness before applying your volume slider.");
        EXACT.put("+ Duck 4s here", "Add a 4-second volume dip (to 25%) starting at the current playhead — great when someone talks or a big sound happens.");
        EXACT.put("Duck 4s here", "Dip song volume to 25% for 4 seconds starting right at the playhead and update the timeline immediately.");
        EXACT.put("Fade In 1.5s", "Add a smooth 1.5-second fade-in at the start of this clip and update the timeline immediately.");
        EXACT.put("Fade Out 2s", "Add a smooth 2-second fade-out at the end of this clip and update the timeline immediately.");
        EXACT.put("No Fades", "Clear both Fade In and Fade Out and update the timeline immediately.");
        EXACT.put("Off", "Turn off the low-pass muffle filter (full clarity).");
        EXACT.put("Light", "Apply a gentle low-pass muffle filter.");
        EXACT.put("Heavy", "Apply a strong muffled / behind-the-wall low-pass filter.");
        EXACT.put("Reverse", "Play this audio clip backwards.");
        EXACT.put("Apply all audio edits to timeline track", "Re-render this song with all current EQ, ducking, speed, reverb, fade & trim edits and update Flashback's timeline track.");
        EXACT.put("Reset all", "Reset volume, trim, fades, EQ, speed, reverb, muffle and ducks back to clean defaults.");
        EXACT.put("Adopt into MCSM", "Import this manually added Flashback audio clip into MCSM so you can Cut, Split, Fade, Duck, and adjust its Volume live.");
        EXACT.put("Open full Audio / EQ / Lyrics panel", "Open the MCSM panel focused on this song for full EQ, speed, lyrics, and Now Playing HUD controls.");

        // Now Playing HUD
        EXACT.put("Now Playing HUD", "Show a sleek 'Now Playing' song title & artist card on the side of the screen (renders in both live preview AND exported .mp4 videos!).");
        EXACT.put("HUD opts", "Show customization options for the Now Playing side overlay (side, style, duration, EQ bars, colour & custom text).");
        EXACT.put("Hide HUD opts", "Collapse the Now Playing overlay options.");
        EXACT.put("Left", "Place the Now Playing card on the middle-left edge of the screen.");
        EXACT.put("Right", "Place the Now Playing card on the middle-right edge of the screen.");
        EXACT.put("Top-L", "Place the Now Playing card in the top-left corner.");
        EXACT.put("Top-R", "Place the Now Playing card in the top-right corner.");
        EXACT.put("Bot-L", "Place the Now Playing card in the bottom-left corner.");
        EXACT.put("Bot-R", "Place the Now Playing card in the bottom-right corner.");
        EXACT.put("Glass Card", "Dark frosted glass card with coloured side accent stripe.");
        EXACT.put("Minimal", "Clean lightweight translucent bar with accent stripe.");
        EXACT.put("Neon", "Dark card with a glowing coloured outline border.");
        EXACT.put("EQ Bars", "Show animated equalizer bars synced smoothly to the video clock.");
        EXACT.put("Always", "Keep the Now Playing overlay visible the entire time a song is playing.");
        EXACT.put("5s", "Slide the Now Playing card in when a song starts and fade it out after 5 seconds.");
        EXACT.put("8s", "Slide the Now Playing card in when a song starts and fade it out after 8 seconds.");
        EXACT.put("12s", "Slide the Now Playing card in when a song starts and fade it out after 12 seconds.");
        EXACT.put("More adjustments", "Expand extra Now Playing HUD controls: Scale, Offset X/Y, Box Opacity, Padding, Stripe Width, custom colours, Progress Bar, Bold Title, Animation Style, Delay, and custom Header/Title/Artist.");
        EXACT.put("Reset HUD", "Reset all Now Playing HUD settings (size, position, colours, timing) back to clean defaults.");
        EXACT.put("Show Artist", "Show or hide the artist name line underneath the song title.");
        EXACT.put("Progress Bar", "Show a sleek thin progress bar along the bottom of the Now Playing card.");
        EXACT.put("Bold Title", "Render the song title in bold text.");
        EXACT.put("HUD Shadow", "Toggle drop shadow behind the Now Playing text.");
        EXACT.put("Slide", "Slide the Now Playing card smoothly in from the screen edge and slide back out.");
        EXACT.put("Fade", "Fade the Now Playing card smoothly in and out in place (no sliding).");
        EXACT.put("Instant", "Show and hide the Now Playing card immediately with no fade or slide.");

        // Lyrics & Beats
        EXACT.put("Lyrics", "Open the optional 3D In-World Synced Lyrics panel (auto-finds synced lyrics for your song!).");
        EXACT.put("Auto-find synced", "Automatically search LRCLIB for duration-matched synced lyrics and load the best match.");
        EXACT.put("Load .lrc/.srt...", "Pick a local .lrc, .srt, or plain-text lyrics file from your PC.");
        EXACT.put("Along camera path", "Place each lyric line in 3D space ahead of your Flashback camera path at the exact moment it plays.");
        EXACT.put("Where I'm looking", "Place all synced lyric lines at the single 3D spot you are currently looking at.");
        EXACT.put("Put lyrics in 3D world", "Spawn all loaded synced lyric lines as 3D in-world captions in their own 'Lyrics' group.");
        EXACT.put("Re-sync timing", "Update all spawned 3D lyric captions to match your current song start, Skip Intro, speed & Sync offset.");
        EXACT.put("Remove from world", "Delete all spawned 3D lyric captions for this song from the world (keeps lyrics loaded).");
        EXACT.put("Sync", "Pause right when you hear this lyric line begin singing, then click Sync to snap ALL lyrics & 3D captions into exact sync with the playhead!");
        EXACT.put("Reset 0s", "Reset the manual lyric sync offset back to 0.0s.");
        EXACT.put("Sync Keyframes to Lyrics", "Show controls to drop, pull, snap, or 1:1 match Flashback keyframes (Camera, FOV, Shake, Speed, Freeze, Time) onto your synced music lyrics.");
        EXACT.put("Cam", "Target Camera keyframes when using +KF, Pull, Snap KFs -> Lyrics, or Match KFs 1:1.");
        EXACT.put("FOV", "Target FOV keyframes when using +KF, Pull, Snap KFs -> Lyrics, or Match KFs 1:1.");
        EXACT.put("Shake", "Target Camera Shake keyframes when using +KF, Pull, Snap KFs -> Lyrics, or Match KFs 1:1.");
        EXACT.put("Speed", "Target Speed keyframes when using +KF, Pull, Snap KFs -> Lyrics, or Match KFs 1:1.");
        EXACT.put("Freeze", "Target Freeze keyframes when using +KF, Pull, Snap KFs -> Lyrics, or Match KFs 1:1.");
        EXACT.put("Time", "Target Time of Day keyframes when using +KF, Pull, Snap KFs -> Lyrics, or Match KFs 1:1.");
        EXACT.put("All", "Target ALL non-audio keyframe tracks when using Snap KFs -> Lyrics, Match KFs 1:1, or Pull (+KF drops Camera).");
        EXACT.put("< Prev Lyric", "Jump the Flashback playhead to the previous in-clip lyric line's start tick.");
        EXACT.put("Next Lyric >", "Jump the Flashback playhead to the next in-clip lyric line's start tick so you can frame your shot and drop a keyframe right on the lyric.");
        EXACT.put("Snap KFs -> Lyrics", "Snap every existing keyframe on the selected track(s) that is within ±2.5s of a lyric line onto that exact lyric start tick (undoable via 'Undo KF Sync').");
        EXACT.put("Match KFs 1:1", "Align your existing keyframes on the selected track 1-to-1 onto the in-clip lyrics in chronological order (KF #1 -> Lyric #1, KF #2 -> Lyric #2, ...; undoable via 'Undo KF Sync').");
        EXACT.put("Undo KF Sync", "Restore every keyframe back to its exact tick from before your last lyric-sync action.");
        EXACT.put("+KF", "Jump straight to this lyric's exact start tick and drop the selected keyframe type (Cam drops instantly; FOV/Shake/Speed/Freeze/Time opens Flashback's popup right on this tick!).");
        EXACT.put("Pull", "Move the closest existing keyframe on the selected track directly onto this exact lyric line's start tick (undoable via 'Undo KF Sync').");
        EXACT.put("Clean", "Crisp white bold 3D lyrics with drop shadow.");
        EXACT.put("Outline", "Bold white 3D lyrics with a dark outline border.");
        EXACT.put("Gold 3D", "Extruded gold-to-orange 3D depth lyric style.");
        EXACT.put("Sunset", "Warm coral-to-gold gradient lyric style.");
        EXACT.put("Glitch", "High-contrast cyan/magenta glitch entrance lyric style.");
        EXACT.put("Beats", "Toggle the optional clickable beat & bar marker list for this song.");
        EXACT.put("Snap to beat", "Jump the Flashback playhead to the closest detected musical beat.");
        EXACT.put("Bars only", "Show only bar downbeats (every 4 beats) instead of every single beat.");

        // In-World 3D Captions
        EXACT.put("+ Place where I'm looking", "Spawn a world-anchored 3D text right where your crosshair is aiming.");
        EXACT.put("+ In front of camera", "Spawn a world-anchored 3D text floating 6 blocks straight ahead of the camera.");
        EXACT.put("+ On-screen (2D)", "Spawn a crisp 2D screen-locked text overlay directly on screen (never clipped by blocks; renders in preview & export!).");
        EXACT.put("3D World", "Place this text as a real 3D entity inside the Minecraft world.");
        EXACT.put("On Screen (2D)", "Render this text directly on the 2D screen overlay so blocks can never clip or cover it.");
        EXACT.put("In front of blocks", "Render this 3D text in front of ALL blocks (Minecraft see-through flag) so cave walls or pillars never cut it off.");
        EXACT.put("Top", "Snap 2D text to the top-center of the screen.");
        EXACT.put("Mid-L", "Snap 2D text to the middle-left of the screen.");
        EXACT.put("Mid-R", "Snap 2D text to the middle-right of the screen.");
        EXACT.put("Bot", "Snap 2D text to the bottom-center of the screen.");
        EXACT.put("No fade (snap)", "Remove entrance & exit fade so this text appears and disappears with an instant crisp cut.");
        EXACT.put("+ Add fade (0.35s)", "Add a smooth 0.35s fade-in and fade-out to this text.");
        EXACT.put("Show MCSM live captions", "Toggle visibility of all MCSM 3D in-world captions in preview & export.");
        EXACT.put("Hide baked replay text", "Temporarily hide older pre-baked text display entities inside this replay.");
        EXACT.put("Delete ALL", "Remove every 3D caption in this replay (Alt+Z to undo).");
        EXACT.put("Create", "Create a new custom caption group.");
        EXACT.put("None", "Remove group assignment (moves caption to Ungrouped).");
        EXACT.put("Duplicate", "Make an exact copy of this 3D caption.");
        EXACT.put("Delete", "Delete the selected 3D caption (Alt+Z to undo).");
        EXACT.put("+ Chain next", "Create a follow-up caption linked to appear right after this one.");
        EXACT.put("+ Cut here & next", "End this caption at the current playhead tick and immediately create the next follow-up caption starting right here.");
        EXACT.put("+ Stack below", "Create a second caption positioned cleanly underneath this one (great for subtitles!).");
        EXACT.put("Move with Mouse", "Enter non-teleporting Mouse Move mode: Left-Drag to slide, Shift+Click to snap onto blocks, Scroll distance, Ctrl+Scroll size, Alt+Scroll yaw, Right-Click to finish.");
        EXACT.put("Done Moving", "Exit Mouse Move mode and keep the caption's new 3D position.");
        EXACT.put("Revert", "Cancel Mouse Move and put the caption back where it started.");
        EXACT.put("Snap to block under cursor (or hold Shift)", "When ticked, clicking in the viewport snaps the text straight onto the block face under your cursor.");
        EXACT.put("Align flat on walls", "Automatically rotate the text to lie flush against the wall or floor you click.");
        EXACT.put("Move to look target", "Teleport this caption straight to where the camera is currently aiming.");
        EXACT.put("Face me once", "Rotate this caption once so it faces directly toward your current camera angle.");
        EXACT.put("Sit on block below", "Drop this caption straight down so it rests cleanly on top of the block underneath it.");
        EXACT.put("Closer -2", "Pull this caption 2 blocks closer to the camera.");
        EXACT.put("Further +2", "Push this caption 2 blocks further from the camera.");
        EXACT.put("Fixed in world", "Anchor this text in 3D space like a sign (does not rotate with the camera).");
        EXACT.put("Upright", "Turn left/right to face the camera while staying vertically upright.");
        EXACT.put("Follow cam", "Always billboard directly toward the camera on all axes.");
        EXACT.put("Bold", "Make caption text bold.");
        EXACT.put("Italic", "Make caption text italic.");
        EXACT.put("Under", "Add underline to caption text.");
        EXACT.put("Strike", "Add strikethrough to caption text.");
        EXACT.put("Shadow", "Add Minecraft drop shadow behind text.");
        EXACT.put("Full bright", "Keep caption glowing at full brightness even in dark caves or at night.");
        EXACT.put("Dark box", "Show a semi-transparent dark backdrop box behind the caption.");
        EXACT.put("Gradient", "Blend smoothly from Colour 1 to Colour 2 across the text.");
        EXACT.put("Outline", "Add a crisp coloured outline border around the 3D text.");
        EXACT.put("Glow halo", "Add a soft glowing aura behind the 3D text.");
        EXACT.put("Appear Here (Now)", "Set this caption's start timing (or chain gap) so it appears right at the current playhead.");
        EXACT.put("End Here (Now)", "Set this caption's end time right at the current playhead.");
        EXACT.put("Until End", "Keep this caption visible all the way to the end of the recording.");
        EXACT.put("Start=Now", "Set start tick to the current Flashback playhead.");
        EXACT.put("End=Now", "Set end tick/time to the current Flashback playhead.");
        EXACT.put("Go Start", "Jump the Flashback playhead to where this caption appears.");
        EXACT.put("Go End", "Jump the Flashback playhead to where this caption disappears.");
        EXACT.put("After it ends", "Link this follow-up caption to appear after the previous caption finishes.");
        EXACT.put("After it starts", "Link this follow-up caption relative to when the previous caption starts.");
        EXACT.put("Pick next", "Cycle which caption this follow-up is linked to.");
        EXACT.put("Unlink", "Detach this caption from its follow-up chain so it uses independent timestamps.");
        EXACT.put("Preview anim", "Play this caption's entrance/idle/exit animation live right now.");
        EXACT.put("Preview chain", "Play the entire linked follow-up caption sequence from start to finish.");
        EXACT.put("-0.3s", "Overlap 0.3s before the previous caption ends.");
        EXACT.put("0s", "Start immediately with zero gap.");
        EXACT.put("+0.3s", "Wait 0.3s after the previous caption.");
        EXACT.put("+0.5s", "Wait 0.5s after the previous caption.");
        EXACT.put("2s", "Set caption duration to 2 seconds.");
        EXACT.put("3s", "Set caption duration to 3 seconds.");
        EXACT.put("4s", "Set caption duration to 4 seconds.");
        EXACT.put("6s", "Set caption duration to 6 seconds.");
        EXACT.put("+2s", "Extend duration by +2 seconds.");
        EXACT.put("+3s", "Extend duration by +3 seconds.");
        EXACT.put("+5s", "Extend duration by +5 seconds.");
        EXACT.put("-0.5", "Decrease value by 0.5.");
        EXACT.put("+0.5", "Increase value by 0.5.");
        EXACT.put("Center", "Center-align text lines.");
        EXACT.put("1x", "Reset horizontal Stretch X back to normal 1.0x proportions.");

        // Events & Moments filters
        EXACT.put("Deaths", "Filter server log events to player deaths only.");
        EXACT.put("Adv", "Filter server log events to advancements only.");
        EXACT.put("Chat", "Filter server log events to chat messages only.");
        EXACT.put("X", "Remove this item.");
        EXACT.put("Cancel (Esc)", "Close this popup without adding a keyframe (or press Esc).");
        EXACT.put("Show uncommon / advanced controls", "Expand less-common shortcuts: extra keyframe hotkeys (R/E/H/V/G/L/T/F), tick stepping, snap-dragging, copy/paste keyframes & Mouse Move extras.");
        EXACT.put("Unlock editing on this original anyway (not recommended)", "Bypass the read-only guard on an Original replay (making a Safe Copy in MCSM is safer!).");

        // Keyframe 1-key shortcut buttons inside Keys & Guide
        EXACT.put("K", "Drop a Camera Keyframe immediately at your current angle (shortcut: K).");
        EXACT.put("R", "Open Flashback's Camera Orbit keyframe popup (shortcut: R).");
        EXACT.put("E", "Open Flashback's Track Entity picker (shortcut: E).");
        EXACT.put("H", "Open Flashback's Camera Shake keyframe popup (shortcut: H).");
        EXACT.put("V", "Open Flashback's FOV keyframe popup (shortcut: V).");
        EXACT.put("G", "Open Flashback's Speed keyframe popup (shortcut: G).");
        EXACT.put("L", "Add a Timelapse keyframe (1st press drops tick 0; 2nd opens popup; shortcut: L).");
        EXACT.put("T", "Open Flashback's Time of Day keyframe popup (shortcut: T).");
        EXACT.put("F", "Open Flashback's Freeze keyframe popup (shortcut: F).");

        // Export Helper tab
        EXACT.put("Browse folder...", "Pick any folder on your PC where all exported clips for this montage will be saved together.");
        EXACT.put("Open clips folder", "Open your active montage clips folder straight in Windows Explorer (creates it if needed).");
        EXACT.put("Refresh clips", "Rescan the active clips folder and recalculate the next free clip number.");
        EXACT.put("Auto-number (01_, 02_, ...)", "Automatically prefix clips with 01_, 02_, 03_ so Windows & MCSM Montage keep them in exact order.");
        EXACT.put("-", "Decrease the clip number by 1.");
        EXACT.put("+", "Increase the clip number by 1.");
        EXACT.put("Next free #", "Jump straight to the next unused sequential clip number in this folder.");
        EXACT.put("Auto name", "Fill in a clean filename automatically from this replay's note or title.");
        EXACT.put("Allow overwrite existing clip", "Tick this ONLY if you intentionally want to replace an existing .mp4 with the same name.");
        EXACT.put("Set In here", "Set Flashback's Export Start (In) marker right at the current playhead.");
        EXACT.put("Set Out here", "Set Flashback's Export End (Out) marker right at the current playhead.");
        EXACT.put("Fit keyframes", "Set Export In/Out automatically to match your first and last keyframes.");
        EXACT.put("Full replay", "Set Export In/Out to cover the entire recording from start to finish.");
        EXACT.put("Turn Audio ON", "Enable Record Audio + Stereo AAC so your music and game sound are included in the exported .mp4.");
        EXACT.put("Put song on timeline", "Render and place your attached MCSM song directly onto Flashback's audio timeline so it exports.");
        EXACT.put("Turn No GUI OFF", "Turn OFF 'No GUI' so your Now Playing HUD and On-Screen (2D) texts render cleanly in the exported video.");
        EXACT.put("Unhide HUD (F1)", "Turn OFF Minecraft's F1 Hide-HUD toggle so your Now Playing card and On-Screen (2D) texts appear in the export.");
        EXACT.put("1080p60 (45m)", "Recommended YouTube/Montage preset: 1920x1080, 60 FPS, MP4, H264 (AVC), 45m crisp bitrate, SSAA off.");
        EXACT.put("1440p60 (65m)", "High-resolution 2K preset: 2560x1440, 60 FPS, MP4, H264 (AVC), 65m crisp bitrate, SSAA off.");
        EXACT.put("4K60 (90m)", "Ultra-HD 4K preset: 3840x2160, 60 FPS, MP4, H264 (AVC), 90m bitrate, SSAA off (slower render).");
        EXACT.put("More export options", "Expand extra video & audio export settings (bitrate, FPS, Record Audio, Stereo, No GUI, SSAA, Reset RNG).");
        EXACT.put("30m", "Set H.264 bitrate to 30 Mbps (smaller file, good for 1080p60).");
        EXACT.put("45m", "Set H.264 bitrate to 45 Mbps (recommended crisp default for 1080p60 Minecraft & shaders).");
        EXACT.put("65m", "Set H.264 bitrate to 65 Mbps (recommended crisp default for 1440p60 Minecraft & timelapses).");
        EXACT.put("90m", "Set H.264 bitrate to 90 Mbps (near-lossless quality for 4K60 or heavy shader foliage).");
        EXACT.put("120m", "Set H.264 bitrate to 120 Mbps (ultra-high master bitrate, larger files).");
        EXACT.put("Day HUD: OFF", "Display the current Minecraft Day & time visually on screen (works in live preview and optionally in exported video).");
        EXACT.put("[Day HUD: ON]", "Hide the on-screen Minecraft Day counter overlay.");
        EXACT.put("Day Opts", "Customize Minecraft Day HUD position, style (Card / Minimal / Cinematic), Day 0 vs Day 1, scale, and Preview-Only mode.");
        EXACT.put("[TL Music: ON]", "Hide the real 1.0x music span bar & drop marker drawn on Flashback's timeline.");
        EXACT.put("TL Music: OFF", "Show the real 1.0x exported music span bar, beat drop marker, and live MC Day badge directly on Flashback's timeline.");
        EXACT.put("30", "Set export frame rate to 30 FPS.");
        EXACT.put("60", "Set export frame rate to 60 FPS (recommended smooth montage standard).");
        EXACT.put("120", "Set export frame rate to 120 FPS (for ultra-smooth slow-mo in external editors; 2x render time).");
        EXACT.put("Record Audio (MP4 AAC)", "Include Flashback's timeline music + Minecraft game audio in the exported .mp4.");
        EXACT.put("Stereo (2ch)", "Export full 2-channel stereo audio (recommended for music).");
        EXACT.put("No GUI", "Hide all 2D HUD overlays during export. WARNING: leave OFF if using Now Playing HUD or On-Screen (2D) text!");
        EXACT.put("SSAA (slow)", "Supersampling anti-aliasing (renders at 4x pixels — very slow; leave OFF for fast crisp exports).");
        EXACT.put("Reset RNG", "Reset particle/animation random seeds before exporting so re-renders look identical.");
        EXACT.put("Auto-save song continuation for next clip", "Automatically save the exact song timestamp at Export Out so your next recording shows '+ Continue @ mm:ss.s'.");
        EXACT.put("Mark replay Exported & link clip in MCSM", "Once the .mp4 finishes and is verified on disk, mark this replay 'Exported' and link the file in Flashback Studio.");
        EXACT.put("+ Add to Queue", "Add this clip to Flashback's Export Queue with all verified settings & exact organized path.");
        EXACT.put("Sync & Open Flashback Export Dialog", "Pre-fill Flashback's built-in 'Export to video' window with all these verified settings & your clips folder, then open it.");

        // Caption animation & idle presets
        EXACT.put("none", "No animation (appears/stays static).");
        EXACT.put("fade", "Smooth opacity fade.");
        EXACT.put("pop", "Snappy scale pop-in.");
        EXACT.put("rise", "Slide gently upward while fading.");
        EXACT.put("drop", "Drop gently downward while fading.");
        EXACT.put("slide-left", "Slide smoothly in/out from the left.");
        EXACT.put("slide-right", "Slide smoothly in/out from the right.");
        EXACT.put("slam", "Dramatic big-to-normal impact slam.");
        EXACT.put("bounce", "Elastic overshoot bounce entrance.");
        EXACT.put("flip", "3D horizontal flip-in.");
        EXACT.put("spin-in", "Spin & zoom into place.");
        EXACT.put("zoom", "Zoom smoothly from far away.");
        EXACT.put("typewriter", "Reveal characters one by one like a typewriter.");
        EXACT.put("words", "Reveal one word at a time.");
        EXACT.put("letters-fade", "Cascade letters fading in left-to-right.");
        EXACT.put("glitch-in", "Digital glitch jitter entrance.");
        EXACT.put("float", "Gentle vertical bobbing while visible.");
        EXACT.put("pulse", "Soft breathing scale pulse while visible.");
        EXACT.put("sway", "Gentle pendulum tilt while visible.");
        EXACT.put("shake", "Energetic camera-style jitter while visible.");
        EXACT.put("rainbow", "Smoothly cycle rainbow colours while visible.");
        EXACT.put("shrink", "Shrink smoothly down to zero on exit.");
        EXACT.put("flip-out", "3D flip away on exit.");
        EXACT.put("glitch-out", "Glitch-out exit animation.");
    }

    private UiTooltips() {}

    /** Returns a clear hover tooltip for any button/checkbox label (handles dynamic suffixes & [bracketed] mode pills). */
    public static String forLabel(String rawLabel) {
        if (rawLabel == null || rawLabel.isBlank()) return "";
        // Strip ImGui hidden ID suffix "##..."
        String clean = rawLabel;
        int hash = clean.indexOf("##");
        if (hash >= 0) clean = clean.substring(0, hash);
        clean = clean.trim();
        if (clean.isEmpty()) return "";

        // Strip active modeBtn brackets: "[Smooth]" -> "Smooth"
        if (clean.startsWith("[") && clean.endsWith("]") && clean.length() > 2) {
            clean = clean.substring(1, clean.length() - 1).trim();
        }

        String exact = EXACT.get(clean);
        if (exact != null) return exact;

        // Dynamic labels
        if (clean.startsWith("Order (")) {
            return "Toggle the saved playback sequence list for this Flashback instance so you can see what plays #01, #02, #03... in order.";
        }
        if (clean.startsWith("Undo (")) {
            String next = WorldCaptionManager.peekUndoLabel();
            return next.isEmpty()
                    ? "True MCSM Undo (Alt+Z): undo your last caption, audio, lyric, or HUD edit."
                    : ("Undo: " + next + "  (shortcut: Alt+Z — restores captions, audio tracks & HUD!)");
        }
        if (clean.startsWith("Redo (")) {
            String next = WorldCaptionManager.peekRedoLabel();
            return next.isEmpty()
                    ? "True MCSM Redo (Alt+Y): redo the last undone MCSM edit."
                    : ("Redo: " + next + "  (shortcut: Alt+Y)");
        }
        if (clean.startsWith("+ Continue '")) {
            return "Import the exact song from your previous Flashback recording starting right where you split/cut it (same volume, EQ, speed & lyrics!).";
        }
        if (clean.startsWith("Re-attach rest @")) {
            return "Drop the remainder of this song starting right at the remembered cut/split point onto a new track at the current playhead (from the full untouched audio).";
        }
        if (clean.startsWith("Lyrics (") || clean.startsWith("In-World Lyrics")) {
            return "Open the 3D Synced Lyrics panel to view, auto-find, sync, or spawn lyric lines along your camera path.";
        }
        if (clean.startsWith("Moments (")) {
            return "Show auto-detected highlight moments for this recording — click any moment to jump straight there.";
        }
        if (clean.startsWith("All (")) {
            return "Show all items across every category/group.";
        }
        if (clean.startsWith("Ungrouped (")) {
            return "Filter to captions that are not assigned to any group.";
        }
        if (clean.startsWith("Export Clip Now")) {
            return "Run final checks, save sidecar & song continuation, and export straight into your organized montage folder (no messy Save As window!).";
        }
        if (clean.startsWith("+ Add to Queue")) {
            return "Add this clip with all verified settings & exact organized path to Flashback's Export Queue.";
        }
        if (clean.startsWith("Save song continuation @")) {
            return "Automatically save this exact song timestamp at Export Out so your next clip picks up seamlessly with '+ Continue'.";
        }
        if (clean.startsWith("Clips in this folder")) {
            return "Show or hide the list of .mp4 clips already exported into your active montage folder.";
        }
        if (clean.endsWith("Montage Clips") || clean.endsWith("Clips")) {
            return "Switch your active export folder to '" + clean + "' so all clips for this montage stay organized together.";
        }
        if (clean.startsWith("+ ")) {
            return "Quickly create or add '" + clean.substring(2) + "'.";
        }
        if (clean.startsWith("Del '")) {
            return "Delete this custom caption group (captions inside become Ungrouped).";
        }
        if (clean.startsWith("Group:")) {
            return "Click to expand or collapse captions inside this group.";
        }
        if (clean.contains("Working") || clean.contains("Loading") || clean.contains("Updating") || clean.contains("Searching")) {
            return "Processing in the background — wait a moment for it to finish.";
        }
        return "";
    }
}
