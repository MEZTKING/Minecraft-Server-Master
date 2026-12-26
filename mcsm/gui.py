"""Desktop window for mcsm (``mcsm-gui``, or the installed "Minecraft Server Master" app).

Built with tkinter, which ships with Python, so the app still has no third-party
dependencies. The window is a thin front-end over the command-line code:

* "Load server" runs :func:`mcsm.analyzer.analyze` once and keeps the result.
* Every button builds the same arguments the command line would get and calls
  the matching ``run_*`` function from :mod:`mcsm.cli` with the loaded data,
  so the GUI and the CLI always behave identically.
* Work runs on a background thread; everything it prints is streamed into
  the log pane at the bottom of the window.

See docs/INSTALLER.md for how this becomes a Windows installer.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import queue
import re
import subprocess
import sys
import threading
import traceback
import webbrowser
from datetime import date

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import progress as jobs
from . import __version__, cli, models as m, version_string
from . import appwindow
from .analyzer import analyze
from .source import open_server
from .sync import DEFAULT_SYNC_TYPES
from .timeutil import format_hms, parse_tz

APP_NAME = "Minecraft Server Master"
SEP = " | "  # separates several backups in the "Download" field

# Short description of every button, shown when the mouse rests on it. Keyed by the button's
# text ("…" and "..." are the same). A test checks that every button has one.
BUTTON_TIPS = {
    "Zip file…": "Choose a downloaded server backup (.zip). Select several to merge them into one history.",
    "Folder…": "Choose an unpacked server folder (or a library world folder) and load it.",
    "+ Add backup…": "Add more backups to the ones already chosen; they are merged into one history.",
    "Load server": "Read the chosen server/backups: logs, players, stats and recordings. Needed by most tabs.",
    "Join videos…": "Pick the videos (a timelapse's parts, exported clips): they are joined in order into one video, "
                    "with a transition at each cut and a song if you like (needs ffmpeg).",
    "Join…": "Choose where to save the joined video and make it.",
    "Up": "Move the selected video earlier.",
    "Down": "Move the selected video later.",
    "Restore this version": "Put the chosen saved version back as the edit (the current one is saved first).",
    "Open the backups folder": "The folder with this edit's saved versions.",
    "Cancel": "Stop the job that is running (it stops after the file it's on; nothing is left half-written).",
    "Ignored players…": "Players who were never supposed to join: leave them out everywhere (reports, moments, "
                        "story, timelapses, maps). Nothing in your backups is changed.",
    "Browse…": "Pick a folder or file for this field.",
    "Open": "Open this folder in Explorer.",
    "Import a whole folder of backups…": "Scan a folder full of backups (any host), show what was found and "
                                          "copy each backup into the library once. Your originals are only read.",
    "Import backup folder…": "Put one unpacked backup folder into the library.",
    "Import backup file (.zip / .tgz)…": "Put one downloaded backup (.zip, .tgz) into the library; it is unpacked once.",
    "Add recordings…": "Add single recordings (.zip/.mcpr) to the selected world in the library (copied).",
    "Add my Flashback replays": "Copy everything in your Flashback replay folder into the selected world.",
    "Add video projects…": "Add a folder of video projects: the recordings each video uses, plus a copy of your "
                           "Flashback edits for them.",
    "Watch the server story": "Load the selected world (every backup and recording) and open the history viewer at "
                              "the very beginning in story mode: press Play and the important moments play in order.",
    "Load this world (all its backups and recordings)": "Load the selected library world: every backup and recording "
                                                        "in it, as one history.",
    "Refresh": "Read the library folder again.",
    "Tidy the original folder…": "Optional: move duplicate copies of backups aside (never deletes) and date folder "
                                 "names. Shows the plan and asks first; can be undone.",
    "Undo tidy…": "Put back everything the last tidy moved.",
    "Auto-organize originals": "After importing any backup file or folder, automatically file the original into "
                               "Originals vault\\02 - Server Backups (YYYY)\\YYYY-MM-DD [MC ver] Note\\, log the move "
                               "for Undo tidy, and update README - Backup Index & Notes.txt.",
    "Sort dropped backups": "Scan your Originals vault folder for any newly dropped .tgz/.zip/server backups (or loose "
                            "recordings), import them into the library, sort originals into dated [MC ver] folders "
                            "(duplicates -> _duplicates), and update README - Backup Index & Notes.txt.",
    "Create report and open it…": "Make the statistics web page (play time, deaths, chat, advancements...) and open it.",
    "Show summary": "Print a quick overview of the loaded server in the log below.",
    "Show changes": "List what changed between backups: Minecraft version, mods, plugins and datapacks.",
    "Other replay…": "Choose a recording that isn't in the loaded backups.",
    "Detect BPM only": "Find the tempo (beats per minute) and first beat of the chosen song.",
    "Create markers": "Write markers/subtitles for the chosen recording (and music beats) for your video editor.",
    "SQLite database…": "Save all data as one SQLite database file.",
    "JSON file…": "Save all data as one JSON file.",
    "CSV files (folder)…": "Save all data as spreadsheet-friendly CSV files in a folder.",
    "Copy replay with markers": "Make a copy of the Flashback replay with the server's events as markers on its "
                                "timeline (the original isn't changed).",
    "Preview plan": "Show what the timelapse would contain, without writing anything.",
    "Create timelapse": "Make a Flashback copy set up as a timelapse of the area, playing only while someone is there.",
    "Start live map": "Connect to the server (RCON) and show where everyone is on a 3D map in your browser.",
    "Try demo": "Show the live map with made-up players, no server needed.",
    "Open map": "Open the running map's page in your browser again.",
    "Stop": "Stop the running map / viewer.",
    "Open history viewer": "Open the 3D time machine: a time slider over the whole history, player paths, events "
                           "and highlights for videos.",
    "Open page": "Open the running viewer's page in your browser again.",
    "Open live editor": "Open a page in your browser where the video plays with your texts and pictures on it, "
                        "and changes (place, size, colour, rotation, animation, timing) show instantly. Make the "
                        "Flashback copy or the new video from there.",
    "Check now": "Ask GitHub whether a newer version of this app exists (nothing personal is sent).",
    "What's new": "Show the changes in the new version.",
    "Update": "Download the new version, check it's genuine (SHA-256), then close, update and reopen the app.",
    "Later": "Hide this version's notice (you'll be told about the next one).",
    "Choose…": "Pick the finished video (exported from Flashback). The app finds its edit and recording.",
    "Open a Flashback edit…": "Choose one of your Flashback edits by scene name and recording (newest first) and open "
                              "the live editor on it before exporting: the picture "
                              "is the app's 3D map seen through your edit's camera, with the players, so you can "
                              "place texts and the song first, then put them in Flashback and export once.",
    "Open": "Open the live editor on the chosen Flashback scene.",
    "Install the Flashback add-on…": "Copy the MCSM add-on mod into a Minecraft instance that has Flashback, "
                                     "adding an in-Flashback panel for world-anchored 3D captions, server events "
                                     "& moments, and export-time music & beats.",
    "Sync events to Flashback": "Write server events and moments into flashback/mcsm/<uuid>.json for every "
                                "recording in your Flashback folders (preserves existing captions and music).",
    "Attach music to replay…": "Detect BPM & beats for a song and attach it to a Flashback replay for "
                               "un-warped export-time playback inside Flashback.",
    "Install": "Copy the companion mod into the chosen instance's mods folder.",
    "Chat & events as subtitles": "Write subtitle files with the chat, joins, deaths and advancements at the right "
                                  "moments of the video.",
    "Subtitles": "Write subtitle files (.srt / .ass) with chat, joins, deaths and advancements synced to the finished video.",
    "▶ Open in Flashback": "Launch the matching Minecraft version in Prism Launcher and open the selected replay straight inside Flashback (or switch straight into it if that Minecraft is already running).",
    "Export…": "Open Advanced Flashback Export for the selected recording(s) — double-check range/audio/HUD, choose resolution/FPS/codec/bitrate & organized folder, and export directly in 1 click (or auto-launch Flashback).",
    "Save note": "Save your custom status tag and notes for the selected replay (stored in MCSM's sidecar JSON; original recordings stay untouched).",
    "Sync events": "Write server events & moments sidecars for every replay in your Flashback folders (preserves existing captions and music).",
    "Install add-on…": "Install or update the mcsm-link companion add-on into your Flashback Minecraft instances.",
    "Make safe copy": "Duplicate the selected Flashback replay into a safe copy with a new UUID (originals stay untouched).",
    "🔗 Combine…": "Merge 2 or more recordings (Flashback .zip and/or ReplayMod .mcpr of the same MC version) into ONE uninterrupted continuous Flashback replay with automatic seam markers.",
    "🏗️ Area Timelapse…": "Build a Smart Building / Area Timelapse across 1 or more recordings (.zip / .mcpr): scans where players are inside an area, auto-cuts every break when nobody is around, merges sessions into one replay, and sets up timelapses + overhead camera automatically.",
    "Make Safe Copy": "Create a safe editable Flashback copy for the selected clip (originals stay untouched).",
    "Attach / change song…": "Attach or replace a song on the selected Flashback replay (offers to make a safe copy first).",
    "Remove song": "Remove the attached song from the selected replay or montage chapter list.",
    "+ New montage…": "Create a new year-in-review montage project (e.g. '2026 Montage' or '2025 Montage').",
    "Delete project": "Delete the current montage project list (your exported videos, songs and replays are untouched).",
    "Import Kept Highlights…": "Import your kept highlights from a History Viewer highlights.json file into this montage.",
    "Import Safe Copies": "Add your existing Flashback safe copies into this montage's clip pipeline.",
    "+ Add exported .mp4(s)…": "Add one or more exported Flashback videos directly into this montage in order.",
    "Import folder…": "Import all exported videos from a folder in natural numbered order (01_..., 02_...).",
    "Link .mp4…": "Attach an exported Flashback .mp4 file to the selected shortlisted clip.",
    "Edit clip…": "Edit the selected clip's title, cut transition, game audio volume, trim range, or Done status.",
    "▲": "Move the selected clip or recording earlier in sequence order.",
    "▼": "Move the selected clip or recording later in sequence order.",
    "Next #": "Assign the next unused sequence number (#01, #02, …) to the selected recording.",
    "Clear #": "Remove the saved sequence number from the selected recording.",
    "Send sequence → Montage": "Send all sequenced Flashback recordings (#01, #02, …) in exact saved order into the active Montage project.",
    "Sync Sequence": "Pull all Flashback recordings with a saved sequence # (#01, #02, …) into this montage in exact playback order, auto-linking any exported .mp4 clips.",
    "Volume Equaliser…": "Open the visual Volume Equaliser & Loudness Matcher to compare how loud the music is across every recording/clip (dBFS meter bars) and equalize them to one balanced level.",
    "Background (-24 dB)": "Set target loudness to -24 dB (soft background music underneath voices and game sounds).",
    "Balanced (-18 dB) ★": "Set target loudness to -18 dB (recommended consistent montage music level across clips).",
    "Loud (-14 dB)": "Set target loudness to -14 dB (punchy, prominent music for hype/action edits).",
    "Equalise all to target": "Automatically adjust every listed clip/recording's volume so they all play at the exact same target loudness (without clipping).",
    "Equalise selected": "Automatically adjust the selected clip/recording's volume so it matches the target loudness (without clipping).",
    "Apply to clip": "Save this clip's new Volume, 3-band EQ (Bass/Mid/Treble), and Normalize settings and update its Flashback timeline audio track.",
    "Reset EQ": "Reset Bass, Mid, and Treble back to flat 0.0 dB for the selected clip.",
    "Re-scan loudness": "Re-measure actual RMS & Peak dBFS from the audio/video files on disk.",
    "Sync keyframes now": "Align the selected Flashback track's keyframes onto your synced music lyric timestamps (saves an automatic edit backup first).",
    "Make next Part copy (Part 2 / Part 3…)": "Create a fresh clean Safe Copy (Part 2, Part 3, Part 4…) from the original recording so you can return to a later part of it with its own Seq # and continued music without overwriting Part 1.",
    "Continue saved song": "Attach your last split/exported song continuation (exact timestamp, volume, EQ & lyrics) onto the selected Flashback Safe Copy.",
    "Volume Equaliser (Flashback)…": "Open the visual Volume Equaliser & Loudness Matcher to compare and balance music loudness across all Flashback recordings.",
    "Volume Equaliser (Montage)…": "Open the visual Volume Equaliser & Loudness Matcher for your active Montage project's exported clips and chapter songs.",
    "Sync keyframes to lyrics…": "Align existing Flashback keyframes (Camera, FOV, Shake, Speed, Freeze, Time) onto synced music lyrics for the selected recording.",
    "Auto-number selected in order": "Assign consecutive sequence numbers (#01, #02, #03…) to the recordings currently selected in Flashback Studio.",
    "Compact sequence (1, 2, 3…)": "Remove any gaps in your saved sequence numbers (e.g. #1, #3, #5 → #1, #2, #3).",
    "Clear sequence #": "Clear the saved playback sequence number on the selected Flashback recording(s).",
    "Close": "Close this dialog.",
    "Remove": "Remove the selected clip from this montage project (the file on disk is untouched).",
    "+ Add chapter song…": "Assign a continuous song to play smoothly across a range of clips with fade-in and fade-out.",
    "Render Final Montage (.mp4)…": "Render all exported clips into one seamless MP4 with transitions and continuous chapter songs.",
    "Export DaVinci Resolve Timeline (.fcpxml)…": "Export this montage's clip sequence and chapter songs as a Final Cut Pro XML timeline for DaVinci Resolve.",
    "Flashback only": "Tick only your Flashback-named Minecraft instances.",
    "Select all": "Tick every supported Minecraft instance.",
    "Clear": "Untick all instances.",
    "Install checked": "Install the version-matched mcsm-link mod into every ticked instance.",
    "▶ Watch in Flashback": "Open this moment in Flashback (auto-converts early-2025 ReplayMod .mcpr files into native Flashback 1.21.5 safe copies with full mcsm-link music/lyrics/events, smart-trimming huge >20 min files; right-click for full conversion or raw ReplayMod).",
    "Keep": "Mark this moment as Kept and save it as a highlight (shared with the History viewer).",
    "Maybe": "Tag this moment as Maybe so you can review it later (nothing is deleted).",
    "Skip": "Hide this moment from the active queue (you can bring it back anytime under the 'Skipped' filter).",
    "Clear status": "Remove Keep, Maybe, or Skip from the selected moment (also removes it from Kept highlights). Shortcut: C, Backspace, or Delete.",
    "+ Send to Montage": "Add this moment straight into your currently selected Montage project.",
    "Export Kept to Flashback": "Batch-export all Kept highlights as version-matched Flashback safe copies with server events synced.",
    "Scan": "Refresh the native Moments & Timeline list from the loaded server.",
    "Delete copy": "Delete the selected Safe Copy (or multiple Shift/Ctrl-selected copies) from Flashback. Original recordings are never deleted.",
    "Clips folder": "Open your organized Montage Clips folder (shared with Flashback's in-game Export tab) straight in Explorer.",
    "Sync clips folder": "Import all numbered .mp4 clips from this montage's organized clips folder (01_, 02_, ...) in 1 click without duplicates.",
    "Open clips folder": "Open this montage's organized clips folder straight in Explorer (creates it if needed).",
    "Guide & Hotkeys": "Open the built-in 4-step Montage Workflow guide, Flashback camera setup steps, and all hotkeys.",
    "↩ Undo": "Undo your last change in Master Plan, Montage, Find Moments, or Flashback Studio (Ctrl+Z).",
    "↪ Redo": "Redo the last undone change (Ctrl+Y or Ctrl+Shift+Z).",
    "🌙 Dark mode": "Switch Minecraft Server Master to Dark Mode (saved automatically for next launch).",
    "☀ Light mode": "Switch Minecraft Server Master back to Light Mode (saved automatically for next launch).",
    "Import Discord JSON…": "Import a DiscordChatExporter or browser-captured Discord .json export and download/save all screenshots locally into this world's Discord timeline archive.",
    "Import screenshot folder…": "Import a folder of Discord exports or dated screenshots/clips into this world's Discord timeline archive.",
    "Open Discord Timeline": "Build and open the interactive Discord + Minecraft Server visual timeline (screenshots & messages synced side-by-side with server deaths, advancements & missing-footage gaps).",
    "Discord Timeline": "Open the interactive Discord Screenshots + Minecraft Server visual timeline in its own window.",
    "Reset saved view": "Clear remembered year, filters, sort order, and active tab back to defaults.",
    "Song Parts…": "Visual timeline of every song and where each split/part is used across your Flashback clips (spot overlaps/gaps & reset 'Continue song' in 1 click).",
    "Split / Trim…": "Split the selected Flashback (or converted .mcpr) replay into clean Part 1 / Part 2 / Part 3 Safe Copies at specific cut times, equal chunks, or a quick Part 2 copy.",
    "Convert .mcpr…": "Convert any early-2025 ReplayMod (.mcpr) recording into a native Flashback 1.21.5 Safe Copy (Full, Trim End, or Split into Parts) so you can use Flashback's timeline and mcsm-link music/lyrics/captions.",
    "Quick Part 2 Copy": "Immediately create a clean Part 2 / Part 3 Safe Copy of this recording (optionally attaching your continued song).",
    "Half (2 parts)": "Fill the split time right at the midpoint of this recording (creates 2 equal halves).",
    "Every 5 min": "Fill split times every 5 minutes across this recording.",
    "Every 10 min": "Fill split times every 10 minutes across this recording.",
    "Create Split Parts": "Create a clean, pre-marked Flashback Safe Copy for each split time range (originals stay untouched).",
    "Browse .mcpr…": "Pick any ReplayMod .mcpr file from disk to convert into a native Flashback 1.21.5 Safe Copy.",
    "Convert to Flashback 1.21.5": "Convert the selected .mcpr recording into native Flashback 1.21.5 Safe Copy file(s) with mcsm-link events synced.",
    "Suggest Music…": "Analyze this scene's mood & climax and recommend the best matching tracks from your local music library (F:\\Rakib\\Music) with instant audio preview, Drop-to-Climax alignment, and 1-click attach.",
    "Scan / Refresh Library": "Scan your local music folders (cached after the first run) to extract BPM, energy, dynamics, climax/drop time, and vibe scores.",
    "Add Folder…": "Add another local music folder to scan and include in recommendations.",
    "↪ Continue Current Song": "Continue your last split/exported song seamlessly onto this Flashback clip at its exact handoff timestamp.",
    "▶ Play Start": "Play a quick 15-second audio preview from the beginning of the selected song.",
    "⚡ Play Drop": "Jump straight to the selected song's detected climax/drop and play a 15-second preview.",
    "■ Stop": "Stop the currently playing audio preview.",
    "★ Favorite": "Star or unstar the selected song (starred tracks get a boost in matching vibes).",
    "+ Tag to Vibe": "Pin or unpin the selected song into the currently selected vibe so it always ranks near the top.",
    "👎 Not for Vibe": "Hide/demote this song for the current vibe (won't affect other vibes).",
    "Attach to Clip": "Attach the selected song onto this Flashback clip (protects Originals, optionally aligns the drop to the clip's climax, and learns your taste).",
    "Open in Flashback + Attach": "Open this moment in Flashback (auto-converting .mcpr if needed) and automatically attach the selected song.",
    "Add as Chapter Song": "Add the selected song as a continuous chapter song in your active Montage project.",
    "🛡 Copyright Test…": "Open the YouTube Copyright Test Video Maker (integrated with MEZTKING/copyright-test-video) — join candidate songs into one tiny title-card MP4 + timestamped tracklist for a 1-pass Private YouTube Content ID check, and track Safe / Claimed / Blocked status.",
    "✅ Mark Safe": "Mark the selected song as YouTube Safe (no copyright claim) — boosts it in Suggest Music.",
    "⚠ Claimed": "Mark the selected song as Claimed (watchable worldwide on YouTube, no strike; monetized by copyright owner).",
    "🌍 Region-Blocked": "Mark the selected song as playable in most countries but blocked in specific territories (e.g. Japan, Russia) — prompts for the blocked countries so you remember.",
    "🚫 Blocked": "Mark the selected song as Blocked worldwide on YouTube (automatically hidden when 'Hide Blocked' is ticked).",
    "+ Queue Test": "Add the selected song to your Copyright Test Video batch queue so you can test multiple songs in one Private YouTube upload.",
    "+ Add Songs…": "Add one or more audio files from disk into the Copyright Test Video list.",
    "+ From Flashback": "Load all songs currently attached to your Flashback Studio clips into the Copyright Test list.",
    "+ From Montage": "Load all chapter songs from your active Montage project into the Copyright Test list.",
    "Remove Selected": "Remove the selected song(s) from the Copyright Test queue (does not delete any audio files).",
    "Clear Queue": "Clear all songs from the Copyright Test queue.",
    "🎬 Build Test Video (.mp4)": "Encode a compact 720p 1-fps MP4 with a title card per song + companion timestamped tracklist ready to upload as Private to YouTube Studio.",
    "Copy Tracklist": "Copy the timestamped YouTube tracklist (00:00 Song 1, …) to your clipboard.",
    "Open YouTube Studio": "Open YouTube Studio in your browser to upload your Copyright Test video as Private.",
    "Open Web Tool": "Open the standalone web version of MEZTKING/copyright-test-video in your browser.",
    "+ Add to Queue": "Add the selected song(s) from the sorted Music Library into the Copyright Test queue.",
    "+ Batch Untested (<14m)": "Automatically add the next batch of untested songs from the current view fitting under YouTube's 15-minute unverified video limit.",
    "▶ Preview": "Play a 15-second audio preview of the selected song.",
    "■ Stop": "Stop the currently playing song preview.",
    "Browse Files…": "Pick additional audio files from anywhere on disk to add to the Copyright Test queue.",
    "Rescan Library": "Rescan your music folders to pick up newly added songs.",
    "+ From Master Plan": "Load all unique songs from your active Master Plan into the Copyright Test queue.",
    "Clear Verdict": "Reset the YouTube copyright verdict of the selected song(s) back to Untested.",
    "Assign to Master Plan": "Assign the selected song to the chosen shot (or whole Act) in your Master Plan.",
    "+ New Plan…": "Create a new empty Master Plan for a year, draft group, or special video.",
    "✨ Auto-Build Draft…": "Generate a thorough Master Plan draft combining your existing Flashback edits, top suggested Moments, a peaceful building-pan outro, and matching non-blocked songs (with unique draft naming & group choice).",
    "✏ Rename / Info…": "Rename the active Master Plan, change its Year (2025/2026) or Draft Group (Active / Main, Draft, Idea, Final, Archived), and edit plan notes.",
    "🗂 Manage Plans…": "Open the Master Plan & Draft Organizer to view all saved drafts grouped by Year & Group, rename, duplicate, switch groups, or delete multiple old drafts cleanly.",
    "✏ Rename Act…": "Rename the selected Act / Chapter across every shot in that section (or double-click any Act header row).",
    "📂 Manage Acts…": "Open the Act & Chapter Manager to add new Acts, rename, reorder, merge, set an Act's song, auto-number (Act I, II, III…), or safely delete Acts!",
    "📁 Move to Act…": "Move all selected shot(s) (Ctrl/Shift-click) cleanly into any existing Act or a brand-new Act in 1 click!",
    "+ Add Act…": "Create a brand-new Act / Chapter in this Master Plan so you can move or add shots into it.",
    "🔀 Merge Into…": "Merge all shots from the selected Act into another Act without losing any shots.",
    "🎵 Set Act Song…": "Pick or suggest a song for every shot in the selected Act.",
    "🗑 Delete Act…": "Delete the selected Act (lets you reassign its shots to another Act so nothing is lost, or remove its shots).",
    "↕ Auto-Number Acts": "Cleanly re-number all Act prefixes (Act I:, Act II:, Act III:…) in their current order.",
    "Open Selected": "Load the selected Master Plan draft in the main Master Plan editor.",
    "Delete Selected": "Delete the selected Master Plan draft file(s) from disk (never touches your replays, videos, or songs).",
    "Save Changes": "Save the updated Master Plan name, year, draft group, and notes.",
    "Duplicate Plan": "Save a copy of this Master Plan so you can experiment with an alternate order safely.",
    "Delete Plan": "Delete the active Master Plan file (never touches your replays, videos, or songs).",
    "+ From Flashback…": "Pick one or more existing Flashback Studio replays / Safe Copies to add into your Master Plan.",
    "+ From Moments…": "Browse scanned Find Moments highlights and insert them into your Master Plan.",
    "+ From Discord…": "Browse curated Discord screenshot & caption highlights from your server archive and insert them into your Master Plan (great for bridging missing-footage days!).",
    "+ Custom Shot / Pan…": "Add a planned custom shot (e.g. Peaceful Stationary Pan of main base, Aerial Glide, Title Card, Credits, or Discord Collage).",
    "Edit Shot…": "Edit the selected shot's Act, title, vibe, target length, song, transition, and camera/pan notes.",
    "🎵 Pick / Suggest Song…": "Open Suggest Music to pick a song for the selected shot(s) — works on multi-selected shots (Ctrl/Shift-click) OR an entire Act header!",
    "Apply Song to Act": "Copy the selected shot's song across every shot in the same Act so one track plays continuously across the whole chapter.",
    "🎵 Bulk Songs…": "View every unique song in this Master Plan and bulk-swap, auto-replace with a YouTube-Safe track, or clear any song everywhere in the plan in 1 click!",
    "🔄 Swap Song…": "Open Suggest Music to replace every occurrence of the selected song across the entire Master Plan in 1 click.",
    "✨ Auto-Pick Safe Replacement": "Automatically swap the selected song everywhere in this Master Plan with a different, YouTube-Safe (or non-blocked) song matching that Act's vibe.",
    "🗑 Clear Song": "Remove the selected song from every shot using it in this Master Plan.",
    "Add Selected to Plan": "Insert all selected items into the current Master Plan.",
    "Add Shot to Plan": "Insert this custom shot into the current Master Plan.",
    "Set #": "Jump the selected shot directly to an exact position number in the Master Plan sequence.",
    "Toggle Done": "Mark or unmark the selected shot as Done.",
    "Remove Shot": "Remove the selected shot from this Master Plan (never deletes any recordings or files).",
    "📌 Apply Order → Flashback": "Stamp the exact #01, #02, #03… Master Plan order onto every linked Flashback Studio clip so Flashback and in-game mcsm-link match 1-to-1.",
    "🔄 Sync from Flashback": "Pull your latest edited clip lengths, cut song ranges, songs & export status straight from Flashback into this Master Plan (and cascade downstream song splits).",
    "🎞 Sync → Montage": "Push this exact Master Plan shot order AND continuous chapter song spans into your Montage project.",
    "🛡 Copyright Test Plan": "Send every unique song in this Master Plan straight into the Copyright Test Video Maker.",
    "📄 Export Shot Sheet…": "Export a clean, printable Production Shot Sheet (.html or .md) with timestamps, song splits, camera directions, and YouTube status.",
    "Generate Master Plan": "Build a complete Master Plan draft right now using the selected story arc and options.",
    "🎬 Re-create…": "Re-create a moment that has no recording — either render an instant 1080p cinematic MP4 (using nearby Discord screenshots + live Minecraft chat/advancement overlay + music) or stage the closest world backup in Flashback to film it live.",
    "+ Add Image(s)…": "Add one or more screenshots or images from disk for the Ken Burns re-creation backdrop.",
    "Remove Image": "Remove the selected screenshot from the re-creation backdrop list.",
    "Clear Images": "Clear all backdrop images (uses a clean stylized Minecraft memory card instead).",
    "Pick Song…": "Choose a background song file from disk for this re-creation clip.",
    "Clear Song": "Remove the background song (renders with a clean silent audio track).",
    "🎬 Render Re-creation Clip (.mp4)": "Render a ready-to-edit 1080p H.264 MP4 re-creation clip with smooth Ken Burns motion, Minecraft event/chat overlay, and optional music.",
    "Copy /tp Command": "Copy the exact Minecraft teleport command (extracted from the closest backup's playerdata) to your clipboard.",
    "📍 View Markers": "Switch to the Markers tab pre-filtered to all timeline markers for the selected Flashback recording.",
    "📊 Project Stats": "Open the Project Stats dashboard showing total keyframes (by type), shots breakdown, recordings, songs, captions, and markers across the entire project.",
    "▶ Open in Flashback @ Marker": "Open this recording directly inside Flashback and jump the playhead straight to this marker's exact timestamp!",
    "+ Add Marker…": "Add a new timeline marker (timestamp, category, title & note) to any Flashback recording — appears live on Flashback's timeline ruler too!",
    "✏ Edit Marker…": "Edit the selected timeline marker's timestamp, category/colour, title, or note.",
    "🗑 Delete Marker": "Delete the selected MCSM timeline marker (never touches your recording file).",
    "+ Send to Master Plan": "Add the selected timeline marker as a linked shot inside your active Master Plan.",
    "📄 Export Markers…": "Export all visible timeline markers into a clean Markdown (.md) or CSV (.csv) index.",
    "📥 Import Server Events": "Automatically create editable timeline markers from your server's deaths, advancements & moments (skips duplicates).",
    "✅ Pre-Flight & YouTube…": "Run a Pre-Flight Check (resolution/FPS/loudness mismatches, missing exports, blocked songs) and generate ready-to-paste YouTube Chapters & Music Credits.",
    "💾 Backups": "View automatic snapshots of your Flashback camera keyframes, sidecars, markers & Master Plans, create a backup now, or restore in 1 click.",
    "Auto-Detect Song Runs": "Scan your linked Flashback replays and automatically build continuous master song spans for consecutive clips sharing the same track.",
    "Save Marker": "Save this timeline marker into the recording's MCSM sidecar (syncs live onto Flashback's timeline ruler).",
    "🌍 Stage World Copy in Flashback": "Safely copy the closest server world backup into your PrismLauncher Flashback instance's saves/ folder (originals untouched) with a filming script + /tp command.",
    "⏮ -10s": "Jump back 10 seconds in the currently loaded song.",
    "▶ Play": "Play or resume the selected song from the current timeline slider position.",
    "⏸ Pause": "Pause playback at the current timestamp so you can resume right here.",
    "+10s ⏭": "Jump forward 10 seconds in the currently loaded song.",
    "⚡ Drop": "Jump straight to this song's climax / beat drop timestamp (uses your custom picked drop if you set one!).",
    "⚡ Set Drop = Here": "Save the current music player timestamp as YOUR custom beat drop for this song (synced everywhere: Suggest Music, Copyright Test, Climax alignment, and Flashback's floating window!).",
    "⚡ Pick Drop…": "Open a seekable audio scrubber to listen to this song and pick your own exact beat drop timestamp (synced with Flashback & Suggest Music!).",
    "Reset Auto Drop": "Clear your custom picked drop for this song and go back to the automatically detected drop timestamp.",
    "⏮ -5s": "Jump back 5 seconds while scrubbing to find the exact beat drop.",
    "+5s ⏭": "Jump forward 5 seconds while scrubbing to find the exact beat drop.",
    "⚡ Preview Drop": "Play starting 2 seconds before the saved drop timestamp to double-check how it hits.",
    "⚡ Smart Batch Test…": "Automatically pick your most useful untested montage songs (Master Plans + top picks across all 7 vibes, Game OSTs, Peaceful Outro, or Epic/Hype) and split them into ready-to-upload YouTube Copyright Test MP4 batches!",
    "✅ Mark Untested Safe": "Mark every remaining Untested song in the current Test Queue as ✅ Safe in 1 click (keeps any Claimed / Region-Blocked / Blocked verdicts untouched).",
    "Load Batch 1 → Queue": "Load Batch 01's songs into the Copyright Test Queue so you can preview or tweak them before rendering.",
    "Load All → Queue": "Load all selected useful songs into the Copyright Test Queue.",
    "🎬 Render All Batch MP4s…": "Render every numbered Copyright Test Batch MP4 + a combined ALL_BATCHES_TRACKLIST.txt into one folder ready to upload to YouTube Studio.",
    "🌐 Pull Playlist…": "Pull songs from any YouTube Music, YouTube, SoundCloud, or Bandcamp playlist URL — automatically ranks which songs are good montage options, lets you pick tracks yourself, downloads them to your library, and optionally queues them for Copyright Testing!",
    "Fetch Playlist": "Fetch all tracks from the pasted YouTube Music / YouTube playlist URL and rank which ones are strong montage options.",
    "⭐ Select Good Options": "Automatically highlight all tracks ranked as strong montage options (skipping blocked tracks and long mixes).",
    "Select All Visible": "Select every track currently shown in the playlist table.",
    "Clear Selection": "Clear the current track selection.",
    "🌐 Open in Browser": "Open the highlighted track directly in YouTube Music / YouTube in your browser so you can listen before downloading.",
    "⬇ Download Selected → Library": "Download the selected playlist tracks as MP3 into your music library and automatically analyze their Audio DNA (skips tracks you already have locally).",
    "⬇ Download + Copyright Test": "Download the selected playlist tracks, index their Audio DNA, and drop them straight into your Copyright Test Queue!",
    "📁 Folders & Organize…": "Choose which local music folders to ignore (e.g. Mainstream Music) and organize your entire music library by Vibe, Category/Artist, or YouTube Safety (with 0-space hardlink mirror, copy, or reversible move)!",
    "🙈 Ignore Folder(s)": "Hide the selected local music folder(s) and all nested subfolders across Suggest Music, Copyright Test, Smart Batch Test, and Master Plan (never deletes any files).",
    "✅ Un-ignore Folder(s)": "Restore the selected ignored folder(s) so their songs show up again everywhere in MCSM.",
    "+ Ignore Any Folder…": "Browse and pick any local folder to ignore from music scanning & recommendations.",
    "+ Add Music Root…": "Add another local music root folder to scan and index into your library.",
    "Preview Organization": "Refresh the dry-run preview showing exactly where every song will go (and any duplicates found) before making any changes.",
    "🗂 Apply Organization": "Execute the previewed music organization (Hardlink Mirror = 0 extra space & untouched originals; Copy = untouched originals; Move = reversible with 1-click Undo).",
    "↩ Undo Last Move": "Revert the most recent in-place Move organization cleanly back to every song's original folder.",
    "📂 Open Organized Folder": "Open the organized music folder in Windows Explorer.",
    "⏹ Cancel": "Immediately cancel the currently running process (stops ffmpeg, yt-dlp, scans, and batch jobs right away and cleans up temporary files).",
    "📥 Import YT Claims…": "Automatically import YouTube Studio's Claim overview results (either plain Ctrl+A/Ctrl+C text or exact 1-click Console Extractor JSON) to mark Safe, Claimed (OK), Region-Blocked, and Blocked for an entire batch in 1 click!",
    "Browse Tracklist…": "Pick a companion Copyright Test '- Tracklist.txt' or '- Tracklist.json' file from disk.",
    "📋 Copy Studio Script": "Copy the 1-click YouTube Studio Extractor script to your clipboard — paste it in YouTube Studio's browser console (F12 -> Console) on Claim overview to auto-grab exact timestamps and blocked countries for every claim!",
    "📋 Paste & Preview": "Paste YouTube Studio claims from your clipboard and immediately match them against your batch tracklist.",
    "🔍 Parse & Preview": "Parse the pasted YouTube Studio text or JSON and preview every matched verdict before saving.",
    "✅ Apply All Verdicts": "Save every checked verdict in the preview table to MCSM's copyright database in 1 click.",
}

_DARK_ACTIVE = False

_DARK = {
    "bg": "#161b22",
    "surface": "#1f2631",
    "field": "#0d1117",
    "hover": "#2b3545",
    "pressed": "#344155",
    "border": "#30363d",
    "fg": "#e6edf3",
    "muted": "#8b949e",
    "accent": "#1f6feb",
    "accent_fg": "#ffffff",
    "year_bg": "#1d2d44",
    "year_fg": "#79c0ff",
    "h1": "#58a6ff",
    "key": "#e3b341",
    "ok": "#3fb950",
    "err": "#f85149",
    "tip_bg": "#21262d",
    "tip_fg": "#e6edf3",
}

_LIGHT = {
    "bg": "#f0f0f0",
    "surface": "#f6f7f9",
    "field": "#ffffff",
    "border": "#d0d7de",
    "fg": "#1f2328",
    "muted": "gray",
    "year_bg": "#e6eef8",
    "year_fg": "#1b3b6f",
    "h1": "#0969da",
    "key": "#9a6700",
    "ok": "#1b6b3a",
    "err": "#b91c1c",
    "tip_bg": "#ffffe0",
    "tip_fg": "#222222",
}


def _set_windows_titlebar_dark(win, dark: bool) -> None:
    """Enable/disable Windows 10/11 native dark title bar on *win* (best-effort, no-op elsewhere)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        val = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 / Win10 20H1+)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


class _Tip:
    """A small yellow box under a widget while the mouse rests on it."""

    def __init__(self, widget, text: str):
        self.widget, self.text, self.win, self.job = widget, text, None, None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _e=None):
        self._cancel()
        self.job = self.widget.after(450, self._show)

    def _cancel(self):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None

    def _show(self):
        if self.win or not self.widget.winfo_exists():
            return
        x = self.widget.winfo_rootx() + 8
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.win = tk.Toplevel(self.widget)
        self.win.wm_overrideredirect(True)
        self.win.wm_geometry(f"+{x}+{y}")
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        tk.Label(self.win, text=self.text, justify="left", wraplength=360,
                 background=pal["tip_bg"], foreground=pal["tip_fg"],
                 relief="solid", borderwidth=1, padx=6, pady=4).pack()

    def _hide(self, _e=None):
        self._cancel()
        if self.win:
            self.win.destroy()
            self.win = None


def _tip_key(text: str) -> str:
    return text.replace("...", "…").strip()


def add_button_tips(root) -> list[str]:
    """Attach :data:`BUTTON_TIPS` to every button under *root*; returns texts that have none."""
    missing = []

    def walk(w):
        for c in w.winfo_children():
            if isinstance(c, ttk.Button):
                tip = BUTTON_TIPS.get(_tip_key(c.cget("text")))
                if tip:
                    _Tip(c, tip)
                elif c.cget("text") not in missing:
                    missing.append(c.cget("text"))
            walk(c)
    walk(root)
    return missing


EVENT_CHOICES = [  # (type, label) in display order
    (m.EV_CHAT, "Chat"), (m.EV_DEATH, "Deaths"), (m.EV_ADVANCEMENT, "Advancements"),
    (m.EV_JOIN, "Joins"), (m.EV_LEAVE, "Leaves"), (m.EV_SERVER_CHAT, "Server messages"),
    (m.EV_ME, "/me"), (m.EV_REPLAY_MARKER, "Replay markers"), (m.EV_COMMAND, "Commands"),
    (m.EV_SERVER_START, "Server start"), (m.EV_SERVER_STOP, "Server stop"), (m.EV_CRASH, "Crashes"),
]


class _QueueWriter(io.TextIOBase):
    """File-like object that forwards writes to the GUI log queue."""

    def __init__(self, q: queue.Queue):
        self.q = q

    def write(self, s: str) -> int:
        if s:
            self.q.put(("log", s))
            jobs.check()              # a cancelled job stops at its next printed line
        return len(s)


def open_path(path: str) -> None:
    """Open a file or folder with the operating system's default program."""
    if sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def show_in_folder(path: str) -> None:
    """Open the folder holding *path* with the file selected (Explorer); a folder is opened itself."""
    path = os.path.normpath(path)
    if sys.platform.startswith("win") and os.path.isfile(path):
        subprocess.Popen(["explorer", "/select,", path])
    elif os.path.isdir(path):
        open_path(path)
    elif os.path.isdir(os.path.dirname(path)):
        open_path(os.path.dirname(path))


def _documents_dir() -> str:
    for cand in (os.path.join(os.path.expanduser("~"), "Documents"), os.path.expanduser("~")):
        if os.path.isdir(cand):
            return cand
    return os.getcwd()


class App(ttk.Frame):
    def __init__(self, root: tk.Tk):
        super().__init__(root, padding=10)
        self.root = root
        self.data: m.ServerData | None = None
        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.action_buttons: list[ttk.Button] = []
        self.live = None                      # running LiveMap, if any
        self.server_stack = contextlib.ExitStack()  # keeps loaded backups extracted
        self.live_stack = contextlib.ExitStack()
        self.live_url: str | None = None
        self.history = None                   # running HistoryMap, if any
        self.history_stack = contextlib.ExitStack()
        self.history_url: str | None = None
        self._undo_stack: list[dict] = []
        self._redo_stack: list[dict] = []
        self._undo_replaying: bool = False
        self._mp_snaps: dict[str, dict] = {}
        self._mon_snaps: dict[str, dict] = {}
        root.title(f"{APP_NAME} {version_string()}")
        sw = max(1024, root.winfo_screenwidth())
        sh = max(720, root.winfo_screenheight())
        w = min(1360, max(960, int(sw * 0.82)))
        h = min(860, max(680, int(sh * 0.82)))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 20)
        root.minsize(920, 620)
        root.geometry(f"{w}x{h}+{x}+{y}")
        self.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)   # tabs get the spare height; the log stays compact
        self._build_source()
        self._build_tabs()
        self._build_log()
        self.missing_tips = add_button_tips(self)          # hover a button to see what it does
        from . import updater as _upd_theme
        self._light_theme = ttk.Style(root).theme_use()
        self.dark_mode = False
        root.bind_class("Toplevel", "<Map>", self._on_toplevel_map, add="+")
        for _seq in ("<Control-z>", "<Control-Z>"):
            root.bind_all(_seq, self._on_key_undo, add="+")
        for _seq in ("<Control-y>", "<Control-Y>", "<Control-Shift-Z>", "<Control-Shift-z>"):
            root.bind_all(_seq, self._on_key_redo, add="+")
        if bool(_upd_theme.load_settings().get("dark_mode", False)):
            self._apply_theme(True, save=False)
        self.after(100, self._poll)
        self.log(f"{APP_NAME} {version_string()}\n"
                 "1. Choose your downloaded server (.zip or folder) and press Load.\n"
                 "2. Use the tabs to make a statistics report, video markers, or exports.\n\n")

    # ------------------------------------------------------------------ layout
    def _build_source(self) -> None:
        box = ttk.LabelFrame(self, text="Server", padding=8)
        box.grid(row=0, column=0, sticky="ew")
        box.columnconfigure(1, weight=1)
        ttk.Label(box, text="Download:").grid(row=0, column=0, sticky="w")
        self.server_var = tk.StringVar()
        ttk.Entry(box, textvariable=self.server_var).grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(box, text="Zip file…", command=self._pick_zip).grid(row=0, column=2)
        ttk.Button(box, text="Folder…", command=self._pick_folder).grid(row=0, column=3, padx=(4, 0))
        ttk.Button(box, text="+ Add backup…", command=self._add_backup).grid(row=0, column=4, padx=(4, 0))

        opts = ttk.Frame(box)
        opts.grid(row=1, column=0, columnspan=5, sticky="ew", pady=(6, 0))
        ttk.Label(opts, text="Server time zone:").pack(side="left")
        self.tz_var = tk.StringVar()
        ttk.Entry(opts, textvariable=self.tz_var, width=18).pack(side="left", padx=4)
        ttk.Label(opts, text="(blank = automatic)", foreground="gray").pack(side="left")
        ttk.Label(opts, text="   latest.log date:").pack(side="left")
        self.latest_var = tk.StringVar()
        ttk.Entry(opts, textvariable=self.latest_var, width=12).pack(side="left", padx=4)
        self.load_btn = ttk.Button(opts, text="Load server", command=self._load)
        self.load_btn.pack(side="right")
        ttk.Button(opts, text="Ignored players…", command=self._ignored_players).pack(side="right", padx=4)
        from . import updater
        self.reopen_var = tk.BooleanVar(value=updater.load_settings().get("reopen_last", True))
        ttk.Checkbutton(opts, text="Open it again next time", variable=self.reopen_var,
                        command=self._save_reopen).pack(side="right", padx=4)
        self.status_var = tk.StringVar(value="No server loaded")
        ttk.Label(box, textvariable=self.status_var, foreground="gray", wraplength=820).grid(row=2, column=0, columnspan=5, sticky="w", pady=(6, 0))
        self._build_updates(box)

    def _backup_edits(self) -> None:
        """At start: save a version of every Flashback edit that changed, and note the app's copies (in the
        background; a line in the log when something was saved)."""
        def work():
            from . import editbackup, flashback as fbm
            try:
                r = editbackup.snapshot_all(why="when the app started")
                for f in fbm.flashback_folders():
                    fbm.register_existing(f["path"])
                if r["saved"]:
                    self.q.put(("log", f"Saved {r['saved']} new version(s) of your Flashback edits "
                                       f"({editbackup.backup_root()}).\n"))
            except Exception as exc:                 # noqa: BLE001 -- a backup problem mustn't stop the app
                self.q.put(("log", f"Couldn't back up the Flashback edits: {exc}\n"))
        threading.Thread(target=work, daemon=True).start()

    def _save_reopen(self) -> None:
        from . import updater
        s = updater.load_settings()
        s["reopen_last"] = bool(self.reopen_var.get())
        updater.save_settings(s)

    def _reopen_last(self) -> None:
        """At start: load the server or world loaded last time (quick when nothing changed)."""
        from . import updater
        last = updater.load_settings().get("last_loaded") or {}
        path = last.get("path") or ""
        parts = [p.strip() for p in path.split(SEP.strip()) if p.strip()]
        if not self.reopen_var.get() or not parts or not all(os.path.exists(p) for p in parts) or self.server_var.get():
            return
        self.server_var.set(path)
        self.tz_var.set(last.get("tz") or "")
        self.latest_var.set(last.get("latest") or "")
        self.log(f"Opening the last server again: {path}\n")
        self._load()

    def _ignored_players(self) -> None:
        """Players left out everywhere: people who were never supposed to join (mcsm.ignore)."""
        from . import ignore
        win = tk.Toplevel(self)
        win.title("Ignored players")
        win.transient(self)
        ttk.Label(win, text="These players are left out everywhere: reports, events, moments, the story, highlights, "
                            "timelapses and the viewers' maps. Your backups and recordings are not changed.",
                  wraplength=460).pack(anchor="w", padx=10, pady=(10, 6))
        lb = tk.Listbox(win, height=8, selectmode="extended")
        lb.pack(fill="both", expand=True, padx=10)

        def refresh():
            lb.delete(0, "end")
            for i in ignore.load():
                lb.insert("end", i["name"])
        refresh()
        row = ttk.Frame(win)
        row.pack(fill="x", padx=10, pady=6)
        known = sorted((p.name for p in self.data.players.values()), key=str.lower) if self.data else []
        name_var = tk.StringVar()
        ttk.Combobox(row, textvariable=name_var, values=known, width=24).pack(side="left")
        note = tk.StringVar()

        def add():
            n = name_var.get().strip()
            if not n:
                return
            ignore.add([n], self.data)
            name_var.set("")
            refresh()
            if self.data:
                gone = ignore.apply(self.data)
                note.set(f"Left out of the loaded server: {', '.join(gone)}. Pages that are already open "
                         "(history viewer, live editor) show it after they are started again." if gone else
                         f"{n} isn't in the loaded server (they will be left out wherever they turn up).")

        def remove():
            names = [lb.get(i) for i in lb.curselection()]
            if names:
                ignore.remove(names)
                refresh()
                note.set("Taken off the list: they come back the next time you load the server.")
        ttk.Button(row, text="Ignore", command=add).pack(side="left", padx=4)
        ttk.Button(row, text="Stop ignoring", command=remove).pack(side="left")
        ttk.Button(row, text="Close", command=win.destroy).pack(side="right")
        ttk.Label(win, textvariable=note, foreground="gray", wraplength=460).pack(anchor="w", padx=10, pady=(0, 10))

    # ------------------------------------------------------------------ updates
    UPDATE_CHANNELS = [("test", "every new test build"), ("stable", "stable releases only"), ("off", "off")]

    def _build_updates(self, box) -> None:
        """'Updates: <channel> [Check now]' and, when there is one, the new version with its buttons."""
        from . import updater
        row = ttk.Frame(box)
        row.grid(row=3, column=0, columnspan=5, sticky="ew", pady=(6, 0))
        ttk.Label(row, text="Updates:").pack(side="left")
        settings = updater.load_settings()
        self.upd_channel_var = tk.StringVar(value=dict(self.UPDATE_CHANNELS)[updater.channel(settings)])
        combo = ttk.Combobox(row, textvariable=self.upd_channel_var, width=20, state="readonly",
                             values=[label for _k, label in self.UPDATE_CHANNELS])
        combo.pack(side="left", padx=4)
        combo.bind("<<ComboboxSelected>>", lambda _e: self._upd_set_channel())
        ttk.Button(row, text="Check now", command=lambda: self._upd_check(manual=True)).pack(side="left")
        self.upd_msg_var = tk.StringVar(value="")
        ttk.Label(row, textvariable=self.upd_msg_var, foreground="gray").pack(side="left", padx=8)
        self.upd_buttons = ttk.Frame(row)
        ttk.Button(self.upd_buttons, text="What's new", command=self._upd_notes).pack(side="left")
        ttk.Button(self.upd_buttons, text="Update", command=self._upd_install).pack(side="left", padx=4)
        ttk.Button(self.upd_buttons, text="Later", command=self._upd_later).pack(side="left")
        ttk.Button(row, text="Guide & Hotkeys", command=self._show_guide).pack(side="right")
        ttk.Button(row, text="💾 Backups", command=self._show_backups_dialog).pack(side="right", padx=(0, 6))
        self.theme_btn = ttk.Button(row, text="🌙 Dark mode", command=self._toggle_dark_mode)
        self.theme_btn.pack(side="right", padx=(0, 6))
        self.redo_btn = ttk.Button(row, text="↪ Redo", command=self._app_redo, state="disabled")
        self.redo_btn.pack(side="right", padx=(0, 4))
        self.undo_btn = ttk.Button(row, text="↩ Undo", command=self._app_undo, state="disabled")
        self.undo_btn.pack(side="right", padx=(0, 4))
        self.upd_available = None
        if updater.current()["installed"] and updater.check_due(settings):
            self.after(3000, lambda: self._upd_check(manual=False))
        self.after(2500, self._bg_auto_backup)

    # ------------------------------------------------------------------ app-wide undo / redo
    def _is_text_focus(self, widget) -> bool:
        if widget is None:
            return False
        try:
            cls = widget.winfo_class()
        except Exception:
            return False
        if cls in ("Entry", "TEntry", "Text", "Spinbox", "TSpinbox"):
            return True
        if cls in ("TCombobox", "Combobox"):
            try:
                st = str(widget.cget("state"))
                if "readonly" not in st:
                    return True
            except Exception:
                return True
        return False

    def _on_key_undo(self, ev=None):
        w = getattr(ev, "widget", None) or self.root.focus_get()
        if w is not None:
            try:
                if w.winfo_toplevel() is not self.root:
                    return None
            except Exception:
                pass
            if self._is_text_focus(w):
                return None
        if self._undo_stack:
            self._app_undo()
            return "break"
        return None

    def _on_key_redo(self, ev=None):
        w = getattr(ev, "widget", None) or self.root.focus_get()
        if w is not None:
            try:
                if w.winfo_toplevel() is not self.root:
                    return None
            except Exception:
                pass
            if self._is_text_focus(w):
                return None
        if self._redo_stack:
            self._app_redo()
            return "break"
        return None

    def _refresh_undo_buttons(self) -> None:
        ub = getattr(self, "undo_btn", None)
        rb = getattr(self, "redo_btn", None)
        if ub is not None and ub.winfo_exists():
            ub.configure(state="normal" if self._undo_stack else "disabled")
        if rb is not None and rb.winfo_exists():
            rb.configure(state="normal" if self._redo_stack else "disabled")

    def _push_undo(self, entry: dict) -> None:
        if self._undo_replaying:
            return
        self._undo_stack.append(entry)
        if len(self._undo_stack) > 80:
            self._undo_stack = self._undo_stack[-80:]
        self._redo_stack.clear()
        self._refresh_undo_buttons()

    def _set_undo_feedback(self, kind: str, msg: str) -> None:
        if kind.startswith("mp_") and hasattr(self, "mp_status_var"):
            self.mp_status_var.set(msg)
        elif kind.startswith("mon_") and hasattr(self, "mon_status_var"):
            self.mon_status_var.set(msg)
        elif kind.startswith("vid_") and hasattr(self, "vid_status_var"):
            self.vid_status_var.set(msg)
        if hasattr(self, "upd_msg_var") and not getattr(self, "upd_available", None):
            self.upd_msg_var.set(msg)

    @staticmethod
    def _snap_sig(obj: dict) -> str:
        clean = {k: v for k, v in obj.items() if k != "updated_at"}
        return json.dumps(clean, sort_keys=True, ensure_ascii=False, default=str)

    def _mp_sync_undo_snapshot(self, label: str = "Master Plan edit") -> None:
        import copy as _copy
        plan = getattr(self, "mp_current", None)
        if not plan or not plan.get("id"):
            return
        pid = plan["id"]
        if self._undo_replaying:
            self._mp_snaps[pid] = _copy.deepcopy(plan)
            return
        prev = self._mp_snaps.get(pid)
        if prev is None:
            self._mp_snaps[pid] = _copy.deepcopy(plan)
            return
        if self._snap_sig(prev) != self._snap_sig(plan):
            cur_copy = _copy.deepcopy(plan)
            # Build a helpful human-readable summary of what changed
            if prev.get("name") != plan.get("name"):
                desc = f"Rename plan → '{plan.get('name')}'"
            elif bool(prev.get("locked")) != bool(plan.get("locked")):
                desc = "Lock Order" if plan.get("locked") else "Unlock Order"
            elif len(prev.get("items") or []) != len(plan.get("items") or []):
                desc = f"Master Plan shots ({len(prev.get('items') or [])} → {len(plan.get('items') or [])})"
            elif (prev.get("acts") or []) != (plan.get("acts") or []):
                desc = f"Manage Acts ({len(plan.get('acts') or [])} custom)"
            else:
                desc = label or "Master Plan edit"
            self._push_undo({
                "kind": "mp_plan",
                "label": desc[:72],
                "plan_id": pid,
                "before": prev,
                "after": cur_copy,
            })
            self._mp_snaps[pid] = cur_copy

    def _mon_sync_undo_snapshot(self, label: str = "Montage edit") -> None:
        import copy as _copy
        proj = getattr(self, "mon_current", None)
        if not proj or not proj.get("id"):
            return
        pid = proj["id"]
        if self._undo_replaying:
            self._mon_snaps[pid] = _copy.deepcopy(proj)
            return
        prev = self._mon_snaps.get(pid)
        if prev is None:
            self._mon_snaps[pid] = _copy.deepcopy(proj)
            return
        if self._snap_sig(prev) != self._snap_sig(proj):
            cur_copy = _copy.deepcopy(proj)
            self._push_undo({
                "kind": "mon_proj",
                "label": (label or "Montage edit")[:72],
                "proj_id": pid,
                "before": prev,
                "after": cur_copy,
            })
            self._mon_snaps[pid] = cur_copy

    def _apply_undo_entry(self, entry: dict, *, direction: str) -> None:
        import copy as _copy
        kind = entry.get("kind", "")
        self._undo_replaying = True
        try:
            if kind == "mp_plan":
                from . import masterplan as mp_mod
                state = _copy.deepcopy(entry["before"] if direction == "undo" else entry["after"])
                mp_mod.save_plan(state)
                self._mp_snaps[state["id"]] = _copy.deepcopy(state)
                self.mp_current = state
                self._mp_refresh_list(select_id=state["id"])
            elif kind == "mp_delete":
                from . import masterplan as mp_mod
                plans = entry.get("plans") or []
                if direction == "undo":
                    for p in plans:
                        p_copy = _copy.deepcopy(p)
                        mp_mod.save_plan(p_copy)
                        self._mp_snaps[p_copy["id"]] = _copy.deepcopy(p_copy)
                    first_id = plans[0]["id"] if plans else None
                    self._mp_refresh_list(select_id=first_id)
                else:
                    cur_id = self.mp_current["id"] if self.mp_current else ""
                    del_ids = {p["id"] for p in plans}
                    for p in plans:
                        mp_mod.delete_plan(p["id"])
                        self._mp_snaps.pop(p["id"], None)
                    if cur_id in del_ids:
                        self.mp_current = None
                    self._mp_refresh_list()
            elif kind == "mon_proj":
                from . import montage as mo
                state = _copy.deepcopy(entry["before"] if direction == "undo" else entry["after"])
                mo.save_project(state)
                self._mon_snaps[state["id"]] = _copy.deepcopy(state)
                self.mon_current = state
                self._mon_refresh_list(select_id=state["id"])
            elif kind == "mon_delete":
                from . import montage as mo
                proj = entry.get("proj")
                if proj:
                    if direction == "undo":
                        p_copy = _copy.deepcopy(proj)
                        mo.save_project(p_copy)
                        self._mon_snaps[p_copy["id"]] = _copy.deepcopy(p_copy)
                        self._mon_refresh_list(select_id=p_copy["id"])
                    else:
                        if self.mon_current and self.mon_current.get("id") == proj["id"]:
                            self.mon_current = None
                        mo.delete_project(proj["id"])
                        self._mon_snaps.pop(proj["id"], None)
                        self._mon_refresh_list()
            elif kind == "fm_triage":
                if self.data is not None:
                    from . import moments as mo
                    hl_store, tri_store = mo.world_stores(self.data)
                    mid = entry["moment_id"]
                    target = entry["before"] if direction == "undo" else entry["after"]
                    self.fm_triage_map = tri_store.set(mid, target)
                    if target == "keep":
                        span = entry.get("span")
                        if span and mid not in self.fm_kept_ids:
                            try:
                                hl_store.put(
                                    {"title": entry.get("title") or mid, "start": span[0], "end": span[1], "moment": mid},
                                    players=entry.get("players"),
                                )
                                self.fm_kept_ids.add(mid)
                            except ValueError:
                                pass
                    else:
                        if mid in self.fm_kept_ids:
                            for h in hl_store.list():
                                if h.get("moment") == mid:
                                    hl_store.delete(h["id"])
                            self.fm_kept_ids.discard(mid)
                    self._fm_apply_filter()
                    if hasattr(self, "fm_tree") and self.fm_tree.exists(mid):
                        self.fm_tree.selection_set(mid)
                        self.fm_tree.see(mid)
                        self._fm_on_select()
            elif kind == "vid_seq":
                from . import fbpanel
                val = int(entry["before"] if direction == "undo" else entry["after"])
                res = fbpanel.set_sequence_order(
                    entry["flashback"], entry["uuid"], val,
                    name=entry.get("name", ""), file=entry.get("file", ""), copy=entry.get("copy", ""),
                )
                key = f"{entry['flashback']}|{entry['uuid']}"
                pick = next((r for r in getattr(self, "fb_panel_rows", []) if f"{r['flashback']}|{r['uuid']}" == key), None)
                if pick is not None:
                    pick["seq_order"] = res["seq_order"]
                    pick["seq_label"] = res["seq_label"]
                    if hasattr(self, "vid_seq_var"):
                        self.vid_seq_var.set(str(res["seq_order"]))
                    if hasattr(self, "fb_panel_tree") and self.fb_panel_tree.exists(key):
                        self.fb_panel_tree.item(key, values=self._vid_row_values(pick))
            elif kind == "vid_note":
                from . import fbpanel
                st_obj = entry["before"] if direction == "undo" else entry["after"]
                fbpanel.set_note(
                    entry["flashback"], entry["uuid"],
                    note=st_obj.get("note", ""), status=st_obj.get("status", ""),
                    name=entry.get("name", ""), file=entry.get("file", ""), copy=entry.get("copy", ""),
                )
                key = f"{entry['flashback']}|{entry['uuid']}"
                pick = next((r for r in getattr(self, "fb_panel_rows", []) if f"{r['flashback']}|{r['uuid']}" == key), None)
                if pick is not None:
                    pick["note"] = st_obj.get("note", "")
                    pick["status"] = st_obj.get("status", "")
                    if getattr(self, "_vid_active_key", None) == key and hasattr(self, "vid_note_txt"):
                        self.vid_note_txt.delete("1.0", "end")
                        if pick["note"]:
                            self.vid_note_txt.insert("1.0", pick["note"])
                        if hasattr(self, "vid_note_status_var"):
                            self.vid_note_status_var.set(pick["status"])
                        self._vid_note_dirty = False
                        if hasattr(self, "vid_note_saved_var"):
                            self.vid_note_saved_var.set("Saved ✓")
                    if hasattr(self, "fb_panel_tree") and self.fb_panel_tree.exists(key):
                        self.fb_panel_tree.item(key, values=self._vid_row_values(pick))
        finally:
            self._undo_replaying = False

    def _app_undo(self) -> None:
        if not self._undo_stack:
            return
        entry = self._undo_stack.pop()
        try:
            self._apply_undo_entry(entry, direction="undo")
        except Exception as exc:
            self._undo_stack.append(entry)
            messagebox.showerror(APP_NAME, f"Undo failed: {exc}")
            self._refresh_undo_buttons()
            return
        self._redo_stack.append(entry)
        self._refresh_undo_buttons()
        self._set_undo_feedback(entry.get("kind", ""), f"↩ Undid: {entry.get('label') or 'last change'}")

    def _app_redo(self) -> None:
        if not self._redo_stack:
            return
        entry = self._redo_stack.pop()
        try:
            self._apply_undo_entry(entry, direction="redo")
        except Exception as exc:
            self._redo_stack.append(entry)
            messagebox.showerror(APP_NAME, f"Redo failed: {exc}")
            self._refresh_undo_buttons()
            return
        self._undo_stack.append(entry)
        self._refresh_undo_buttons()
        self._set_undo_feedback(entry.get("kind", ""), f"↪ Redid: {entry.get('label') or 'change'}")

    def _on_toplevel_map(self, ev) -> None:
        w = getattr(ev, "widget", None)
        if w is not None and isinstance(w, tk.Toplevel) and not w.overrideredirect():
            if getattr(self, "dark_mode", False) and not getattr(w, "_mcsm_styled_dark", False):
                w._mcsm_styled_dark = True
                self._style_toplevel(w)

    def _toggle_dark_mode(self) -> None:
        self._apply_theme(not getattr(self, "dark_mode", False), save=True)

    def _apply_theme(self, dark: bool, *, save: bool = True) -> None:
        """Apply sleek Dark Mode or restore native Light Mode across all ttk & tk widgets."""
        global _DARK_ACTIVE
        self.dark_mode = bool(dark)
        _DARK_ACTIVE = self.dark_mode
        style = ttk.Style(self.root)
        pal = _DARK if self.dark_mode else _LIGHT

        if self.dark_mode:
            try:
                style.theme_use("clam")
            except tk.TclError:
                pass
            bg, surf, fld = _DARK["bg"], _DARK["surface"], _DARK["field"]
            hov, prs, brd = _DARK["hover"], _DARK["pressed"], _DARK["border"]
            fg, mut, acc, acc_fg = _DARK["fg"], _DARK["muted"], _DARK["accent"], _DARK["accent_fg"]

            style.configure(".", background=bg, foreground=fg, fieldbackground=fld,
                            bordercolor=brd, darkcolor=brd, lightcolor=surf, troughcolor=fld,
                            selectbackground=acc, selectforeground=acc_fg, insertcolor=fg)
            style.configure("TFrame", background=bg)
            style.configure("TLabelframe", background=bg, bordercolor=brd, relief="solid")
            style.configure("TLabelframe.Label", background=bg, foreground="#79c0ff")
            style.configure("TLabel", background=bg, foreground=fg)
            style.configure("TButton", background=surf, foreground=fg, bordercolor=brd, padding=(7, 3))
            style.map("TButton",
                      background=[("pressed", prs), ("active", hov), ("disabled", bg)],
                      foreground=[("disabled", mut)])
            style.configure("TCheckbutton", background=bg, foreground=fg, indicatorcolor=fld,
                            indicatorbackground=fld, indicatorforeground=acc_fg)
            style.map("TCheckbutton",
                      background=[("active", bg)],
                      indicatorcolor=[("selected", acc), ("active", hov)])
            style.configure("TRadiobutton", background=bg, foreground=fg, indicatorcolor=fld)
            style.map("TRadiobutton",
                      background=[("active", bg)],
                      indicatorcolor=[("selected", acc), ("active", hov)])
            style.configure("TEntry", fieldbackground=fld, foreground=fg, insertcolor=fg, bordercolor=brd)
            style.map("TEntry", fieldbackground=[("disabled", surf)], foreground=[("disabled", mut)])
            style.configure("TSpinbox", fieldbackground=fld, foreground=fg, background=surf,
                            arrowcolor=fg, bordercolor=brd)
            style.configure("TCombobox", fieldbackground=fld, foreground=fg, background=surf,
                            arrowcolor=fg, bordercolor=brd)
            style.map("TCombobox",
                      fieldbackground=[("readonly", fld), ("disabled", surf)],
                      foreground=[("readonly", fg), ("disabled", mut)],
                      background=[("active", hov)])
            style.configure("TNotebook", background=bg, bordercolor=brd)
            style.configure("TNotebook.Tab", background=surf, foreground=mut, bordercolor=brd, padding=(10, 4))
            style.map("TNotebook.Tab",
                      background=[("selected", bg), ("active", hov)],
                      foreground=[("selected", fg), ("active", fg)])
            style.configure("Treeview", background=fld, fieldbackground=fld, foreground=fg,
                            bordercolor=brd, rowheight=22)
            style.map("Treeview", background=[("selected", acc)], foreground=[("selected", acc_fg)])
            style.configure("Treeview.Heading", background=surf, foreground=fg, bordercolor=brd, relief="flat")
            style.map("Treeview.Heading", background=[("active", hov)])
            style.configure("TScrollbar", background=surf, troughcolor=fld, bordercolor=brd, arrowcolor=fg)
            style.map("TScrollbar", background=[("active", hov)])
            style.configure("TSeparator", background=brd)
            style.configure("TProgressbar", background=acc, troughcolor=fld, bordercolor=brd)

            self.root.option_add("*TCombobox*Listbox.background", fld)
            self.root.option_add("*TCombobox*Listbox.foreground", fg)
            self.root.option_add("*TCombobox*Listbox.selectBackground", acc)
            self.root.option_add("*TCombobox*Listbox.selectForeground", acc_fg)
            self.root.option_add("*Menu.background", surf)
            self.root.option_add("*Menu.foreground", fg)
            self.root.option_add("*Menu.activeBackground", acc)
            self.root.option_add("*Menu.activeForeground", acc_fg)
        else:
            try:
                style.theme_use(getattr(self, "_light_theme", "vista"))
            except tk.TclError:
                pass
            self.root.option_add("*TCombobox*Listbox.background", "#ffffff")
            self.root.option_add("*TCombobox*Listbox.foreground", "#000000")
            self.root.option_add("*TCombobox*Listbox.selectBackground", "#0078d7")
            self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
            self.root.option_add("*Menu.background", "#f0f0f0")
            self.root.option_add("*Menu.foreground", "#000000")
            self.root.option_add("*Menu.activeBackground", "#0078d7")
            self.root.option_add("*Menu.activeForeground", "#ffffff")

        self._style_toplevel(self.root)
        for child in self.root.winfo_children():
            if isinstance(child, tk.Toplevel):
                self._style_toplevel(child)

        if hasattr(self, "mk_tree"):
            self._mk_apply_tree_tags()
        if hasattr(self, "fb_panel_tree"):
            self.fb_panel_tree.tag_configure(
                "year_hdr", background=pal["year_bg"], foreground=pal["year_fg"], font=("Segoe UI", 9, "bold")
            )
        if hasattr(self, "theme_btn"):
            self.theme_btn.configure(text="☀ Light mode" if self.dark_mode else "🌙 Dark mode")

        if save:
            from . import updater
            s = updater.load_settings()
            s["dark_mode"] = self.dark_mode
            updater.save_settings(s)

    def _style_toplevel(self, win) -> None:
        """Apply current Dark/Light styling recursively to a root or Toplevel window & its raw tk widgets."""
        dark = getattr(self, "dark_mode", False)
        pal = _DARK if dark else _LIGHT
        try:
            win.configure(background=pal["bg"])
        except tk.TclError:
            pass
        _set_windows_titlebar_dark(win, dark)

        def walk(w):
            for c in w.winfo_children():
                if isinstance(c, tk.Text):
                    bg_c = _DARK["field"] if dark else ("#f6f7f9" if str(c.cget("state")) == "disabled" and c is not getattr(self, "log_text", None) else "#ffffff")
                    fg_c = _DARK["fg"] if dark else "#1f2328"
                    try:
                        c.configure(
                            background=bg_c, foreground=fg_c, insertbackground=fg_c,
                            selectbackground=_DARK["accent"] if dark else "#0078d7",
                            selectforeground="#ffffff",
                            highlightbackground=_DARK["border"] if dark else "#d0d7de",
                        )
                    except tk.TclError:
                        pass
                elif isinstance(c, tk.Listbox):
                    try:
                        c.configure(
                            background=_DARK["field"] if dark else "#ffffff",
                            foreground=_DARK["fg"] if dark else "#1f2328",
                            selectbackground=_DARK["accent"] if dark else "#0078d7",
                            selectforeground="#ffffff",
                        )
                    except tk.TclError:
                        pass
                elif isinstance(c, tk.Canvas) and c not in (
                    getattr(self, "fm_canvas", None),
                    getattr(self, "mp_arc_canvas", None),
                    getattr(self, "mp_rec_canvas", None),
                    getattr(self, "vid_rec_canvas", None),
                ):
                    try:
                        c.configure(background=pal["bg"])
                    except tk.TclError:
                        pass
                elif isinstance(c, ttk.Label):
                    fg_now = str(c.cget("foreground") or "")
                    if dark and fg_now in ("gray", "#4a5568", "#57606a"):
                        c.configure(foreground=_DARK["muted"])
                    elif not dark and fg_now == _DARK["muted"]:
                        c.configure(foreground="gray")
                walk(c)

        walk(win)

    def _show_guide(self) -> None:
        """Open a clean, scrollable Workflow & Hotkeys cheat-sheet window."""
        win = tk.Toplevel(self.root)
        win.title("MCSM — Montage Workflow, Flashback Camera & Hotkeys Guide")
        win.geometry("840x700")
        win.transient(self.root)
        pal = _DARK if getattr(self, "dark_mode", False) else _LIGHT

        wrap = ttk.Frame(win, padding=10)
        wrap.pack(fill="both", expand=True)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        txt = tk.Text(wrap, wrap="word", font=("Segoe UI", 10), padx=12, pady=10,
                      background=pal["field"], foreground=pal["fg"], relief="solid", borderwidth=1)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")

        txt.tag_configure("h1", font=("Segoe UI", 13, "bold"), foreground=pal["h1"], spacing1=8, spacing3=4)
        txt.tag_configure("h2", font=("Segoe UI", 11, "bold"), foreground=pal["fg"], spacing1=10, spacing3=3)
        txt.tag_configure("key", font=("Consolas", 10, "bold"), foreground=pal["key"])
        txt.tag_configure("tip", font=("Segoe UI", 9, "italic"), foreground=pal["muted"], spacing1=2, spacing3=6)
        self._style_toplevel(win)

        sections = [
            ("h1", "1. COMMON GOTCHAS (DON'T GET CAUGHT BY THESE!)\n"),
            ("h2", "Exporting Video in Flashback (File -> Export Video):\n"),
            ("",   "  • ✅ TICK 'Record Audio' — without it, your exported .mp4 will be completely silent!\n"
                   "  • ⬜ LEAVE 'No GUI' UNCHECKED — Flashback hides vanilla hotbar/chat automatically,\n"
                   "  • Easiest way: use the in-game MCSM -> 'Export' tab! It double-checks Export In/Out,\n"
                   "    Audio, No GUI, and quality, auto-numbers clips (01_, 02_, ...), saves into one\n"
                   "    organized folder (e.g. Videos\\2025 Montage Clips), and exports in 1 click.\n"
                   "  • Manual settings (if using File -> Export to video): ALWAYS tick 'Record Audio'\n"
                   "    and LEAVE 'No GUI' UNCHECKED (so Now Playing & 2D texts render!).\n"
                   "      1920 x 1080  |  60 FPS  |  MP4  |  H264 (AVC)  |  Bitrate 45m  |  Stereo AAC  |  SSAA off\n"),
            ("h2", "Why are there TWO Undo / Redo shortcuts?\n"),
            ("key", "  Desktop App Ctrl+Z / Ctrl+Y"), ("", "  Undoes/redoes MCSM edits (Master Plan, Acts, Montage, Triage, Sequence & Notes!)\n"),
            ("key", "  Flashback Ctrl+Z / Ctrl+Y  "), ("", "  Undoes/redoes FLASHBACK keyframes (Camera, FOV, Speed, etc.)\n"),
            ("key", "  Flashback Alt+Z  / Alt+Y   "), ("", "  True in-game MCSM Undo/Redo (audio cuts, splits, volume, 3D/2D texts, HUD!)\n"),
            ("h2", "Text cut off by cave walls or blocks?\n"),
            ("",   "  • Tick 'In front of blocks' (keeps 3D text in world, renders over all blocks!)\n"
                   "  • OR click '+ On-screen (2D)' / switch Display to 'On Screen (2D)' for crisp screen text.\n"),
            ("h2", "Continuing ONE song seamlessly across Clip 1 -> Clip 2:\n"),
            ("",   "  • On Clip 1: click 'Split -> next clip' or 'Send rest -> next clip' (in Music & Beats\n"
                   "    or by right-clicking the audio waveform on Flashback's timeline).\n"
                   "  • On Clip 2 (even a different MC version!): click '+ Continue <song> @ mm:ss.s'.\n"
                   "  • Full original audio is NEVER lost — use '+ Add back start/end', '+5s', or 'Uncut full'.\n\n"),

            ("h1", "2. SIMPLE 4-STEP MONTAGE WORKFLOW\n"),
            ("",   "Step 1 — Find Moments (MCSM -> Find Moments tab)\n"
                   "  • Filter by Year (2025 or 2026), Kind, Player, or Search.\n"
                   "  • Press K (Keep), M (Maybe), S (Skip). Click '▶ Watch in Flashback' (or Enter) —\n"
                   "    MCSM cuts a fast Safe Copy and opens it straight in the matching Minecraft version.\n\n"
                   "Step 2 — Edit & Export That Clip (Inside Flashback in Minecraft)\n"
                   "  • Film your camera path (press K to drop keyframes), add 3D/2D texts & music.\n"
                   "  • Press I (Export Start) & O (Export End), then open MCSM -> 'Export' tab.\n"
                   "  • Review the green checklist and click 'Export Clip Now' — saves 01_Intro.mp4, 02_..., etc.\n"
                   "    straight into one organized folder, auto-saves song continuation, and marks it Exported!\n\n"
                   "Step 3 — Repeat for each Kept clip.\n\n"
                   "Step 4 — Stitch Together AT THE END (MCSM -> Montage tab)\n"
                   "  • Click 'Sync clips folder' to pull in all your numbered .mp4 clips in order.\n"
                   "  • If songs are already baked into your Flashback exports, use 'Hard cut' between clips\n"
                   "    that continue the same song (and skip adding extra Montage songs over those clips).\n"
                   "  • Click 'Render Final Montage (.mp4)…' (or export DaVinci Resolve .fcpxml).\n"),
            ("tip", "Tip: Open MCSM.bat runs live changes immediately; your installed .exe updates via 'Check now -> Update'. Both share 100% of your data.\n"),

            ("h1", "3. COMMON CONTROLS (YOU WILL USE THESE EVERY CLIP)\n"),
            ("h2", "Camera, Flying & Playback (Inside Flashback):\n"),
            ("key", "  Hold LMB + Mouse"), ("", "    Look around in 3D view\n"),
            ("key", "  W A S D / Space / Shift"), ("", " Fly horizontally / up / down  (Scroll = fly speed)\n"),
            ("key", "  Right-Click player"), ("", "  Spectate / follow them (no camera keyframes needed!)\n"),
            ("key", "  K  (MCSM)"), ("", "           Drop a Camera Keyframe right here (ALL MC versions!)\n"),
            ("key", "  P"), ("", "                   Play / Pause replay\n"),
            ("key", "  I  /  O"), ("", "             Mark Export Start (In)  /  Export End (Out)\n"),
            ("key", "  Ctrl + Scrub"), ("", "        Hold Ctrl while dragging playhead to preview camera live\n"),
            ("key", "  =  /  -  (Scroll)"), ("", "   Zoom timeline in / out   |   Ctrl + Scroll = scroll timeline\n"),
            ("key", "  Ctrl + Z / Ctrl + Y"), ("", " Undo / Redo Flashback keyframes\n"),
            ("key", "  Alt + Z  / Alt + Y "), ("", " True MCSM Undo / Redo (audio cuts, splits, volume, texts, HUD)\n"),
            ("h2", "Quick Audio & 3D Text Controls:\n"),
            ("",   "  • Right-click ANY audio waveform on Flashback's timeline -> Cut BEFORE/AFTER playhead,\n"
                   "    Split -> next clip, Add back cut audio, Move, Volume, Fades, or Duck 4s.\n"
                   "  • 'Move with Mouse' on a 3D caption: LMB Drag = slide smoothly (zero teleport!), Shift+Click\n"
                   "    = snap to block, Scroll = closer/further, Right-Click = finish & save.\n"
                   "  • Hover over ANY button in MCSM (desktop or in-game) for an instant tooltip!\n\n"),

            ("h1", "4. MUSIC CUTTING, PICKING YOUR OWN DROP & SMOOTH TRANSITIONS\n"),
            ("h2", "Do you need to play a full 3–6 minute song?\n"),
            ("",   "  • No! Most great montages use 30–90 seconds per song (one strong buildup + chorus/drop across\n"
                   "    2–5 clips in the same Act), then switch to a fresh song when the next Act changes energy.\n"),
            ("h2", "How to pick YOUR OWN custom Beat Drop (synced everywhere!):\n"),
            ("",   "  • In Desktop MCSM -> Suggest Music: select any song -> click '⚡ Pick Drop…' -> scrub to the\n"
                   "    exact moment the beat drops -> click '⚡ Set Drop = Here' (or type mm:ss).\n"
                   "  • In Desktop MCSM -> Copyright Test: scrub the full-track player bar -> click '⚡ Set Drop = Here'.\n"
                   "  • Inside Flashback (mcsm-link -> Music & Beats): scrub to the drop -> click 'Set Drop = Here',\n"
                   "    then click 'Start @ Drop (-5s)' (or '+Drop' in Music Library) to jump straight into a 5s buildup!\n"
                   "  • Your picked drop (marked ★) syncs across Suggest Music, Climax Alignment, Copyright Test & Flashback.\n"),
            ("h2", "5 Pro Tricks to Make Partial Song Cuts Sound Seamless:\n"),
            ("",   "  1. Start 4–8s before the Drop: set Skip Intro (or click 'Start @ Drop (-5s)') so the buildup\n"
                   "     lands right on the kill, death, or big reveal.\n"
                   "  2. Cut on a Bar / Phrase Ending (never mid-word): in Flashback Music & Beats tick 'Beats' +\n"
                   "     'Bars only', click 'Snap to beat', then click 'Cut AFTER playhead' on a Bar line.\n"
                   "  3. Match the Exit Transition to the Energy:\n"
                   "     • Action -> Action: cut cleanly on a beat drop or in-game SFX (explosion/death/portal) with\n"
                   "       a short 0.5–1.0s Smooth Fade Out.\n"
                   "     • Climax -> Peaceful Outro: use a 2.5–3.5s Smooth Fade Out, leave 0.5–1s of quiet Minecraft\n"
                   "       ambience as the sunset pan begins, then gently fade the peaceful track in (1.5–2.5s Fade In).\n"
                   "     • Mid-song 'Echo Out': add 1.5–2.5s Smooth Fade Out + subtle Reverb (0.25–0.40) so the cut\n"
                   "       naturally echoes into silence.\n"
                   "  4. Equalise Loudness Across Songs: click 'Balanced -18dB' (or 'Loud -14dB' / 'BG -24dB') in\n"
                   "     Music & Beats — or use Extra / Niche -> Volume Equaliser — so cuts never jump in volume.\n"
                   "  5. Bridge 3–5 Clips per Song: use 'Split -> next clip' -> '+ Continue' across clips in the same\n"
                   "     Act (~60–100s total), then switch songs cleanly at the start of the next Act.\n\n"),

            ("h1", "5. UNCOMMON / ADVANCED CONTROLS (ONLY WHEN YOU NEED THEM)\n"),
            ("h2", "Extra 1-Key Flashback Keyframes (ALL MC versions via MCSM — ignored while typing):\n"),
            ("key", "  R"), ("", "   Camera Orbit       "), ("key", "E"), ("", "   Track Entity       "), ("key", "H"), ("", "   Camera Shake\n"),
            ("key", "  V"), ("", "   FOV                "), ("key", "G"), ("", "   Speed              "), ("key", "L"), ("", "   Timelapse (1st = instant)\n"),
            ("key", "  T"), ("", "   Time of Day        "), ("key", "F"), ("", "   Freeze\n"),
            ("h2", "Fine Timeline Editing:\n"),
            ("key", "  Left / Right Arrow"), ("", "  Step 1 tick back / forward (hold Ctrl for 5 ticks)\n"),
            ("key", "  Up / Down Arrow"), ("", "     Jump to next / previous keyframe or In/Out mark\n"),
            ("key", "  Shift + Drag"), ("", "        Snap playhead or keyframe onto other keyframes\n"),
            ("key", "  Ctrl + I / Ctrl + O"), ("", " Clear Export In / Export Out\n"),
            ("key", "  Ctrl + C / Ctrl + V"), ("", " Copy / Paste selected keyframes\n"),
            ("key", "  Del / Backspace"), ("", "     Delete selected keyframe(s)\n"),
            ("key", "  F1"), ("", "                  Hide / Show Flashback UI overlays\n"),
            ("h2", "3D Text Extras & Desktop App Shortcuts:\n"),
            ("key", "  Mouse Move extras:"), ("", "  Ctrl + Scroll = resize  |  Alt + Scroll = rotate yaw  |  Revert = cancel\n"),
            ("key", "  Find Moments tab:"), ("", "   K = Keep  |  M = Maybe  |  S = Skip  |  Enter/Dbl-Click = Watch in Flashback\n"),
            ("key", "  Flashback Studio:"), ("", "   Enter/Dbl-Click = Open in Flashback  |  Right-Click = Folder/Note/Continue  |  Del = Delete Safe Copy\n"),
        ]
        for tag, content in sections:
            if tag:
                txt.insert("end", content, tag)
            else:
                txt.insert("end", content)
        txt.configure(state="disabled")

        bot = ttk.Frame(win, padding=(10, 0, 10, 10))
        bot.pack(fill="x")
        ttk.Button(bot, text="Close", command=win.destroy).pack(side="right")

    def _upd_set_channel(self) -> None:
        from . import updater
        key = next(k for k, label in self.UPDATE_CHANNELS if label == self.upd_channel_var.get())
        s = updater.load_settings()
        s["update_channel"] = key
        updater.save_settings(s)
        if key != "off":
            self._upd_check(manual=True)
        else:
            self._upd_later()

    def _upd_check(self, manual: bool) -> None:
        """Ask GitHub in the background (no personal data); show the result in the Updates line."""
        import threading
        from . import updater
        cur = updater.current()
        if not cur["installed"]:
            if manual:
                self.upd_msg_var.set("Running from source: update with git instead.")
            return
        self.upd_msg_var.set("Checking…")

        def work():
            try:
                found = updater.check()
                err = None
            except Exception as exc:  # noqa: BLE001 -- offline etc.: just say so
                found, err = None, exc
            self.q.put(("done", lambda: self._upd_result(found, err, manual)))
        threading.Thread(target=work, daemon=True).start()

    def _upd_result(self, found, err, manual: bool) -> None:
        import time as _time
        from . import updater
        s = updater.load_settings()
        s["last_check"] = _time.time()
        updater.save_settings(s)
        if err is not None:
            self.upd_msg_var.set("Couldn't check for updates (offline?)" if manual else "")
            return
        if found and updater.is_newer(found) and str(found.get("number")) != str(s.get("skipped", "")):
            self.upd_available = found
            label = f"{found['version']}" + (f" (build {found['number']})" if found.get("number") else "")
            self.upd_msg_var.set(f"New version available: {label}")
            self.upd_buttons.pack(side="left")
        else:
            self.upd_available = None
            self.upd_buttons.pack_forget()
            self.upd_msg_var.set("You have the newest version." if manual else "")

    def _upd_notes(self) -> None:
        f = self.upd_available or {}
        messagebox.showinfo(APP_NAME, f"What's new in {f.get('version', '')}"
                            + (f" (build {f['number']})" if f.get("number") else "") + ":\n\n"
                            + (f.get("notes") or "No notes.")[:3000])

    def _upd_later(self) -> None:
        from . import updater
        if self.upd_available:
            s = updater.load_settings()
            s["skipped"] = str(self.upd_available.get("number") or self.upd_available.get("version"))
            updater.save_settings(s)
        self.upd_available = None
        self.upd_buttons.pack_forget()
        self.upd_msg_var.set("")

    def _upd_install(self) -> None:
        """Download, verify, then close the app and let the installer update and reopen it."""
        from . import updater
        f = self.upd_available
        if not f:
            return
        if self.busy or getattr(self, "history", None) or getattr(self, "live", None):
            messagebox.showinfo(APP_NAME, "Finish or stop what's running first (imports, exports, the history "
                                          "viewer or live map); then press Update again.")
            return
        if not messagebox.askyesno(APP_NAME, f"Download and install {f['version']}"
                                   + (f" (build {f['number']})" if f.get("number") else "")
                                   + "?\n\nThe app closes, updates and opens again. Your library, highlights "
                                     "and settings are kept."):
            return

        def work(_):
            print("Downloading the update…")
            path = updater.download(f, progress=lambda pct: print(f"  {pct}%"))
            print("Downloaded and checked (SHA-256 matches). Installing…")
            return path

        def after(path):
            self._save_workspace_context()
            updater.run_installer(path)
            self.root.after(500, self.root.event_generate, "<<mcsm-quit>>")

        self._run("Updating", work, after)

    def _build_tabs(self) -> None:
        self._ctx_loading = True
        self._saved_ctx: dict = {}
        nb = ttk.Notebook(self)
        nb.grid(row=1, column=0, sticky="nsew", pady=8)
        self.nb = nb
        nb.add(self._tab_library(nb), text="Library")
        nb.add(self._tab_history(nb), text="Find Moments")
        nb.add(self._tab_videos(nb), text="Flashback Studio")
        nb.add(self._tab_markers(nb), text="Markers")
        nb.add(self._tab_master_plan(nb), text="Master Plan")
        nb.add(self._tab_montage(nb), text="Montage")
        nb.add(self._tab_tools(nb), text="Tools")
        nb.add(self._tab_extra_niche(nb), text="Extra / Niche")
        self._apply_workspace_context()
        self._ctx_loading = False
        nb.bind("<<NotebookTabChanged>>", self._on_tab_changed)

    def _on_tab_changed(self, _ev=None) -> None:
        self._save_workspace_context()
        try:
            nb = getattr(self, "nb", None) or getattr(self, "notebook", None)
            if nb is not None:
                tab_name = nb.tab(nb.select(), "text")
                if tab_name == "Master Plan":
                    self._mp_refresh_live(quiet=True)
                elif tab_name == "Markers":
                    self._mk_refresh()
        except Exception:
            pass

    def _apply_workspace_context(self) -> None:
        """Restore remembered year, filters, sort order, and active tab from settings.json (if enabled)."""
        from . import updater
        s = updater.load_settings()
        remember = bool(s.get("remember_context", True))
        if hasattr(self, "remember_ctx_var"):
            self.remember_ctx_var.set(remember)
        ctx = s.get("workspace_context") if isinstance(s.get("workspace_context"), dict) else {}
        self._saved_ctx = dict(ctx) if remember else {}
        if not remember or not ctx:
            return
        if "vid_sync_year" in ctx and hasattr(self, "vid_sync_year_var"):
            self.vid_sync_year_var.set(bool(ctx["vid_sync_year"]))
        for key, attr in (
            ("fm_year", "fm_year_var"),
            ("fm_kind", "fm_kind_var"),
            ("fm_tri", "fm_tri_var"),
            ("fm_who", "fm_who_var"),
            ("fm_ver", "fm_ver_var"),
            ("fm_fmt", "fm_fmt_var"),
            ("fm_ord", "fm_ord_var"),
            ("vid_year", "vid_year_var"),
            ("vid_type", "vid_type_var"),
            ("vid_status", "vid_status_flt_var"),
            ("vid_ver", "vid_ver_var"),
            ("vid_sort", "vid_sort_var"),
        ):
            val = ctx.get(key)
            if isinstance(val, str) and val and hasattr(self, attr):
                getattr(self, attr).set(val)
        if "fm_rec" in ctx and hasattr(self, "fm_rec_var"):
            self.fm_rec_var.set(bool(ctx["fm_rec"]))
        tab_idx = ctx.get("active_tab")
        if isinstance(tab_idx, int) and hasattr(self, "nb") and 0 <= tab_idx < len(self.nb.tabs()):
            try:
                self.nb.select(tab_idx)
            except Exception:
                pass

    def _save_workspace_context(self) -> None:
        """Persist current year, filters, sort order & active tab so they survive restarts & app updates."""
        if getattr(self, "_ctx_loading", False):
            return
        if not (hasattr(self, "remember_ctx_var") and self.remember_ctx_var.get()):
            return
        try:
            active_tab = self.nb.index(self.nb.select()) if hasattr(self, "nb") and self.nb.select() else 0
        except Exception:
            active_tab = 0
        ctx = {
            "fm_year": self.fm_year_var.get() if hasattr(self, "fm_year_var") else "All years",
            "fm_kind": self.fm_kind_var.get() if hasattr(self, "fm_kind_var") else "All kinds",
            "fm_tri": self.fm_tri_var.get() if hasattr(self, "fm_tri_var") else "Active (no skip)",
            "fm_who": self.fm_who_var.get() if hasattr(self, "fm_who_var") else "Everyone",
            "fm_ver": self.fm_ver_var.get() if hasattr(self, "fm_ver_var") else "Any MC",
            "fm_fmt": self.fm_fmt_var.get() if hasattr(self, "fm_fmt_var") else "All formats",
            "fm_ord": self.fm_ord_var.get() if hasattr(self, "fm_ord_var") else "Oldest first",
            "fm_rec": bool(self.fm_rec_var.get()) if hasattr(self, "fm_rec_var") else True,
            "vid_year": self.vid_year_var.get() if hasattr(self, "vid_year_var") else "All years",
            "vid_type": self.vid_type_var.get() if hasattr(self, "vid_type_var") else "All types",
            "vid_status": self.vid_status_flt_var.get() if hasattr(self, "vid_status_flt_var") else "All statuses",
            "vid_ver": self.vid_ver_var.get() if hasattr(self, "vid_ver_var") else "Any MC",
            "vid_sort": self.vid_sort_var.get() if hasattr(self, "vid_sort_var") else "Recently edited",
            "vid_sync_year": bool(self.vid_sync_year_var.get()) if hasattr(self, "vid_sync_year_var") else True,
            "active_tab": active_tab,
        }
        self._saved_ctx = dict(ctx)
        try:
            from . import updater
            s = updater.load_settings()
            s["remember_context"] = True
            s["workspace_context"] = ctx
            updater.save_settings(s)
        except OSError:
            pass

    def _on_toggle_remember_context(self) -> None:
        from . import updater
        on = bool(self.remember_ctx_var.get())
        try:
            s = updater.load_settings()
            s["remember_context"] = on
            if not on:
                s.pop("workspace_context", None)
                self._saved_ctx = {}
            updater.save_settings(s)
        except OSError:
            pass
        if on:
            self._save_workspace_context()
        if hasattr(self, "niche_status_var"):
            self.niche_status_var.set(
                "Workspace memory ON — your selected year, filters, sort & active tab are saved across restarts and updates."
                if on else "Workspace memory OFF — MCSM will start with default filters next time."
            )

    def _reset_workspace_context(self) -> None:
        from . import updater
        self._ctx_loading = True
        try:
            self._saved_ctx = {}
            for attr, val in (
                ("fm_year_var", "All years"), ("fm_kind_var", "All kinds"), ("fm_tri_var", "Active (no skip)"),
                ("fm_who_var", "Everyone"), ("fm_ver_var", "Any MC"), ("fm_fmt_var", "All formats"),
                ("fm_ord_var", "Oldest first"), ("vid_year_var", "All years"), ("vid_type_var", "All types"),
                ("vid_status_flt_var", "All statuses"), ("vid_ver_var", "Any MC"), ("vid_sort_var", "Recently edited"),
            ):
                if hasattr(self, attr):
                    getattr(self, attr).set(val)
            if hasattr(self, "fm_rec_var"):
                self.fm_rec_var.set(True)
            if hasattr(self, "vid_sync_year_var"):
                self.vid_sync_year_var.set(True)
            try:
                s = updater.load_settings()
                s.pop("workspace_context", None)
                updater.save_settings(s)
            except OSError:
                pass
        finally:
            self._ctx_loading = False
        self._fm_apply_filter()
        self._vid_apply_filter()
        if hasattr(self, "niche_status_var"):
            self.niche_status_var.set("Cleared saved view — all year, format, and sort filters reset to defaults.")

    def _tab_tools(self, nb) -> ttk.Frame:
        """Secondary utilities grouped cleanly under one Tools tab so the main workflow stays 4 steps."""
        outer = ttk.Frame(nb, padding=6)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(0, weight=1)
        sub = ttk.Notebook(outer)
        sub.grid(row=0, column=0, sticky="nsew")
        self.tools_nb = sub
        sub.add(self._tab_report(sub), text="Statistics report")
        sub.add(self._tab_live(sub), text="Live map")
        sub.add(self._tab_export(sub), text="Export data")
        sub.add(self._tab_flashback(sub), text="Flashback markers & timelapse")
        sub.add(self._tab_sync(sub), text="Video & music sync")
        return outer

    def _button(self, parent, text, command, **grid) -> ttk.Button:
        b = ttk.Button(parent, text=text, command=command, state="disabled")
        self.action_buttons.append(b)
        if grid:
            b.grid(**grid)
        return b

    def _tab_library(self, nb) -> ttk.Frame:
        from . import library as lib
        f = ttk.Frame(nb, padding=12)
        f.columnconfigure(1, weight=1)
        f.rowconfigure(5, weight=1)
        ttk.Label(f, text="Keep all your backups and recordings in one place: one folder per world, each backup "
                          "in a dated folder, every recording stored once. Files that didn't change between "
                          "backups are stored once too. Then load a whole world with one click. "
                          "See docs/LIBRARY.md.", wraplength=660, justify="left").grid(
            row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="Library folder:").grid(row=1, column=0, sticky="w", pady=(8, 3))
        self.lib_dir_var = tk.StringVar(value=lib.default_library_dir())
        self.lib_dir_var.trace_add("write", lambda *_: lib.is_library(self.lib_dir_var.get())
                                   and lib.remember_library(self.lib_dir_var.get()))
        ttk.Entry(f, textvariable=self.lib_dir_var).grid(row=1, column=1, sticky="ew", padx=4, pady=(8, 3))
        lb = ttk.Frame(f)
        lb.grid(row=1, column=2, sticky="w", pady=(8, 3))
        ttk.Button(lb, text="Browse…", command=lambda: (self._pick_dir(self.lib_dir_var), self._lib_refresh())).pack(side="left")
        ttk.Button(lb, text="Open", command=lambda: os.path.isdir(self.lib_dir_var.get()) and open_path(self.lib_dir_var.get())).pack(side="left", padx=(4, 0))

        ttk.Label(f, text="Originals vault:").grid(row=2, column=0, sticky="w", pady=(2, 3))
        self.lib_vault_var = tk.StringVar(value=lib.default_originals_dir(self.lib_dir_var.get()))
        self.lib_vault_var.trace_add("write", lambda *_: os.path.isdir(self.lib_vault_var.get())
                                     and lib.remember_originals_dir(self.lib_vault_var.get()))
        ttk.Entry(f, textvariable=self.lib_vault_var).grid(row=2, column=1, sticky="ew", padx=4, pady=(2, 3))
        vb = ttk.Frame(f)
        vb.grid(row=2, column=2, sticky="w", pady=(2, 3))
        ttk.Button(vb, text="Browse…", command=lambda: self._pick_dir(self.lib_vault_var)).pack(side="left")
        ttk.Button(vb, text="Open", command=lambda: os.path.isdir(self.lib_vault_var.get()) and open_path(self.lib_vault_var.get())).pack(side="left", padx=(4, 0))
        self.lib_auto_org_var = tk.BooleanVar(value=lib.auto_organize_enabled())
        ttk.Checkbutton(vb, text="Auto-organize originals", variable=self.lib_auto_org_var,
                        command=lambda: lib.remember_auto_organize(self.lib_auto_org_var.get())).pack(side="left", padx=(8, 0))

        modes = ttk.Frame(f)
        modes.grid(row=3, column=0, columnspan=3, sticky="w", pady=3)
        ttk.Label(modes, text="Adding files:").pack(side="left")
        self.lib_mode_var = tk.StringVar(value="auto")
        for value, text in (("auto", "Link (no extra space; copy if on another drive)"), ("copy", "Copy"),
                            ("move", "Move (originals go into the library)")):
            ttk.Radiobutton(modes, text=text, value=value, variable=self.lib_mode_var).pack(side="left", padx=(6, 0))
        btns = ttk.Frame(f)
        btns.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 6))
        ttk.Button(btns, text="Sort dropped backups", command=self._lib_intake_vault).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Import a whole folder of backups…", command=self._lib_import_all).pack(side="left", padx=(0, 4))
        ttk.Button(btns, text="Import backup folder…", command=lambda: self._lib_import(folder=True)).pack(side="left")
        ttk.Button(btns, text="Import backup file (.zip / .tgz)…", command=lambda: self._lib_import(folder=False)).pack(side="left", padx=4)
        ttk.Button(btns, text="Add recordings…", command=self._lib_add_recordings).pack(side="left")
        ttk.Button(btns, text="Add my Flashback replays", command=lambda: self._lib_add_recordings(flashback=True)).pack(side="left", padx=4)
        ttk.Button(btns, text="Add video projects…", command=self._lib_add_projects).pack(side="left")
        cols = ("version", "files", "size", "source")
        tree = ttk.Treeview(f, columns=cols, height=8)
        tree.heading("#0", text="World / backup")
        for c, w, t in (("version", 80, "Version"), ("files", 80, "Files"), ("size", 80, "Size"), ("source", 260, "Imported from")):
            tree.heading(c, text=t)
            tree.column(c, width=w, anchor="w")
        tree.column("#0", width=220)
        tree.grid(row=5, column=0, columnspan=3, sticky="nsew")
        tree.bind("<Double-1>", lambda _e: self._lib_load())
        self.lib_tree = tree
        bottom = ttk.Frame(f)
        bottom.grid(row=6, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Button(bottom, text="Load this world (all its backups and recordings)", command=self._lib_load).pack(side="left")
        ttk.Button(bottom, text="Watch the server story", command=self._lib_story).pack(side="left", padx=4)
        ttk.Button(bottom, text="Refresh", command=self._lib_refresh).pack(side="left", padx=4)
        self.after(50, self._lib_refresh)               # after the window is up
        return f

    def _lib_selected_world(self) -> str | None:
        from . import library as lib
        sel = self.lib_tree.selection()
        if sel:
            item = sel[0]
            parent = self.lib_tree.parent(item)
            return None if item == "__empty" else (parent or item)
        worlds = lib.list_worlds(self.lib_dir_var.get())
        return worlds[0]["path"] if len(worlds) == 1 else None

    def _lib_refresh(self) -> None:
        """Read the library in the background (with the loading bar) and fill the list."""
        from . import library as lib
        folder = self.lib_dir_var.get()
        self.lib_loading = True
        tree = self.lib_tree
        tree.delete(*tree.get_children())
        tree.insert("", "end", iid="__loading", text="(reading your library…)")

        def work(_d):
            try:
                return lib.list_worlds(folder)
            except OSError:
                return []
        self._run("Reading your library", work, self._lib_fill, quiet=True, exclusive=False,
                  cancelled=lambda: self._lib_fill(None))

    def _lib_fill(self, worlds) -> None:
        from . import library as lib
        self.lib_loading = False
        tree = self.lib_tree
        tree.delete(*tree.get_children())
        if worlds is None:
            tree.insert("", "end", iid="__cancelled", text="(not read: press Refresh)")
            return
        for w in worlds:
            bs = w["backups"]
            tree.insert("", "end", iid=w["path"], open=True,
                        text=f"{w['name']}  ({len(bs)} backups, {w['recordings']} recordings)",
                        values=(bs[-1].get("version") or "" if bs else "", "", "", ""))
            for b in bs:
                tree.insert(w["path"], "end", iid=b["path"], text=b["name"],
                            values=(b.get("version") or "?", f"{b.get('files', 0):,}", lib.human_bytes(b.get("bytes")),
                                    b.get("source", "")))
        if not worlds:
            tree.insert("", "end", iid="__empty", text="(empty: import a backup)")

    def _lib_import_all(self) -> None:
        """Scan a folder full of backups, show the plan, and import it after a yes."""
        from . import library as lib
        top = filedialog.askdirectory(title="Choose the folder that holds your backups (any host)")
        if not top:
            return
        library = self.lib_dir_var.get()
        mode = "copy"      # a whole folder is always copied: the originals are only read

        def scan(_):
            plan = lib.scan(top, library)
            print(lib.describe_plan(plan))
            return plan

        def confirm(plan):
            if not plan["backups"] and not plan["recordings"]:
                messagebox.showinfo(APP_NAME, "No backups or recordings found in that folder.")
                return
            words = "copied (the originals are only read, never changed)"
            if not messagebox.askyesno(APP_NAME, f"Import {len(plan['backups'])} backups and "
                                                 f"{sum(r['count'] for r in plan['recordings'])} loose recordings "
                                                 f"into {library}?\n\n{len(plan['same'])} duplicate copies are skipped. "
                                                 f"Files are {words}. The full plan is in the log below. "
                                                 "Big backups can take a long time."):
                return

            def work(_):
                r = lib.import_all(plan, library, mode, None, print)
                print(f"Done: {len(r['imported'])} imported, {len(r['skipped'])} already there, "
                      f"{len(r['failed'])} failed")

            self._run("Importing the folder", work, lambda _r: self._lib_refresh())

        self._run("Scanning for backups", scan, confirm)

    def _lib_intake_vault(self) -> None:
        """Scan Originals vault for newly dropped server backups/recordings, import & auto-organize them."""
        from tkinter import simpledialog
        from . import library as lib
        vault = self.lib_vault_var.get().strip()
        if not vault or not os.path.isdir(vault):
            vault = filedialog.askdirectory(title="Choose your Originals vault folder (e.g. Minecraft Divers)")
            if not vault:
                return
            self.lib_vault_var.set(vault)
            lib.remember_originals_dir(vault)
        library = self.lib_dir_var.get()
        dropped = lib.find_dropped_items(vault)
        nb, nr = len(dropped["backups"]), len(dropped["recordings"])
        if not nb and not nr:
            messagebox.showinfo(
                APP_NAME,
                f"No new dropped backups or recordings found at the top level of:\n{vault}\n\n"
                "Drop any new PebbleHost .tgz / .zip / server folder right into that folder, "
                "then click 'Sort dropped backups' again!")
            return
        preview = "\n".join(f"  • {os.path.basename(p)}" for p in (dropped["backups"] + dropped["recordings"])[:12])
        if nb + nr > 12:
            preview += f"\n  … and {nb + nr - 12} more"
        if not messagebox.askyesno(
            APP_NAME,
            f"Found {nb} dropped backup(s) and {nr} loose recording(s) in:\n{vault}\n\n"
            f"{preview}\n\n"
            "MCSM will:\n"
            "  1. Import them into your library (deduplicated, nothing deleted)\n"
            "  2. Sort each original into 01/02 - Server Backups (YYYY)\\YYYY-MM-DD [MC ver] Note\\\n"
            "     (exact duplicates go to _duplicates)\n"
            "  3. Update README - Backup Index & Notes.txt & mcsm-tidy-undo.json\n\n"
            "Proceed now?"):
            return
        note = ""
        if nb == 1:
            asked = simpledialog.askstring(
                APP_NAME,
                f"Optional short note/label for {os.path.basename(dropped['backups'][0])}\n"
                "(e.g. Post_EXP3 or Pre_Update — leave blank to auto-name from date):",
                parent=self.root)
            if asked is None:
                return
            note = asked.strip()

        def work(_):
            r = lib.intake_vault(vault, library, note=note, progress=print)
            print(f"Sort dropped complete: {len(r['organized'])} backup(s) organized, "
                  f"{len(r['recordings'])} recording(s) sorted, {len(r['failed'])} failed.")

        self._run("Importing & organizing dropped backups", work, lambda _r: self._lib_refresh())

    def _lib_tidy(self) -> None:
        """Optional: move duplicate copies aside (and date folder names) in the ORIGINAL folder."""
        from . import library as lib
        init_dir = self.lib_vault_var.get().strip()
        top = filedialog.askdirectory(
            title="Choose the folder that holds your original backups",
            initialdir=init_dir if init_dir and os.path.isdir(init_dir) else None)
        if not top:
            return
        rename = messagebox.askyesno(APP_NAME, "Also put the date in front of backup folder names "
                                               "(e.g. '2026-06-09 June09_2026_PostEXP2') so they sort by date?",
                                     default="no")

        library = self.lib_dir_var.get()

        def scan(_):
            plan = lib.scan(top, library)
            moves = lib.tidy_plan(plan, rename=rename)
            print(lib.describe_tidy(plan, moves))
            return plan, moves

        def confirm(result):
            plan, moves = result
            if not moves:
                messagebox.showinfo(APP_NAME, "Nothing to tidy: no duplicate copies found.")
                return
            if not messagebox.askyesno(
                    APP_NAME, f"WARNING: this changes your ORIGINAL folder.\n\n{len(moves)} items will be MOVED "
                              f"(not deleted): duplicate copies go into '{lib.DUPLICATES_DIR}'"
                              f"{', and folders get their date in front' if rename else ''}. The list is in the "
                              "log below.\n\nImport into the library first. You can put everything back with "
                              "'Undo tidy…'.\n\nMove them now?", icon="warning", default="no"):
                return
            self._run("Tidying the original folder",
                      lambda _d: print(f"{lib.tidy_apply(plan, moves, print)['moved']} moved; undo with 'Undo tidy…'"))

        self._run("Planning the tidy", scan, confirm)

    def _lib_tidy_undo(self) -> None:
        from . import library as lib
        init_dir = self.lib_vault_var.get().strip()
        top = filedialog.askdirectory(
            title="Choose the folder you tidied",
            initialdir=init_dir if init_dir and os.path.isdir(init_dir) else None)
        if not top:
            return
        if not messagebox.askyesno(APP_NAME, "Put back everything the last tidy moved in this folder?"):
            return
        self._run("Undoing the tidy", lambda _d: print(f"{lib.tidy_undo(top, print)['put_back']} items put back"))

    def _lib_import(self, folder: bool) -> None:
        from tkinter import simpledialog
        from . import library as lib
        if folder:
            p = filedialog.askdirectory(title="Choose a backup folder to import")
            paths = [p] if p else []
        else:
            paths = list(filedialog.askopenfilenames(
                title="Choose backup file(s) to import",
                filetypes=[("Backups", "*.zip *.tgz *.tar.gz *.tar"), ("All files", "*.*")]))
        if not paths:
            return
        library, mode = self.lib_dir_var.get(), self.lib_mode_var.get()
        vault = self.lib_vault_var.get().strip()
        do_org = bool(self.lib_auto_org_var.get() and vault and os.path.isdir(vault) and mode != "move")
        note = ""
        if do_org and len(paths) == 1:
            asked = simpledialog.askstring(
                APP_NAME,
                f"Optional short note for {os.path.basename(paths[0])}\n"
                "(used in the dated vault folder name, e.g. Post_EXP3 — leave blank for auto-date):",
                parent=self.root)
            if asked is None:
                return
            note = asked.strip()
        if mode == "move" and not messagebox.askyesno(
                APP_NAME, "Move the backup's files into the library? They will no longer be in their "
                          "current folder.", default="no"):
            return

        def work(_):
            for p in paths:
                r = lib.import_backup(p, library, mode if folder else "auto", None, print)
                if not r.get("skipped"):
                    print(f"Imported into {r['backup']}: {r['files']:,} files, {lib.human_bytes(r['bytes'])}; "
                          f"{r['deduplicated']:,} shared with other backups; recordings: {r['recordings_new']} "
                          f"new, {r['recordings_known']} already there")
                if do_org:
                    lib.organize_original(p, vault, r, note=note, library_dir=library, progress=print)

        self._run("Importing into the library", work, lambda _r: self._lib_refresh())

    def _lib_add_recordings(self, flashback: bool = False) -> None:
        from . import library as lib
        w = self._lib_selected_world()
        if not w:
            messagebox.showinfo(APP_NAME, "Select the world the recordings belong to (import a backup first).")
            return
        if flashback:
            from .flashback import find_flashback_dir
            fb = find_flashback_dir(None)
            paths = [os.path.join(fb, "replays")] if fb and os.path.isdir(os.path.join(fb, "replays")) else []
            if not paths:
                messagebox.showinfo(APP_NAME, "Flashback's replay folder wasn't found; use Add recordings… instead.")
                return
        else:
            paths = list(filedialog.askopenfilenames(
                title="Choose recordings (.zip / .mcpr)", filetypes=[("Recordings", "*.zip *.mcpr"), ("All files", "*.*")]))
        if not paths:
            return
        # Recordings are copied unless Move is chosen (and confirmed): they often live in a game
        # folder (Flashback's replays) that shouldn't share data with the library.
        mode = "move" if self.lib_mode_var.get() == "move" and not flashback else "copy"
        if mode == "move" and not messagebox.askyesno(
                APP_NAME, "Move these recordings into the library? They will no longer be in their "
                          "current folder.", default="no"):
            return

        def work(_):
            r = lib.add_recordings(paths, w, mode, print)
            print(f"{r['added']} recordings added, {r['known']} already in the library")

        self._run("Adding recordings", work, lambda _r: self._lib_refresh())

    def _lib_add_projects(self) -> None:
        """A folder whose subfolders are video projects: their recordings + a copy of the Flashback edits."""
        from . import library as lib
        w = self._lib_selected_world()
        if not w:
            messagebox.showinfo(APP_NAME, "Select the world the projects belong to (import a backup first).")
            return
        folder = filedialog.askdirectory(title="Choose the folder whose subfolders are your video projects")
        if not folder:
            return

        def work(_):
            r = lib.add_projects(folder, w, print)
            print(f"{len(r['projects'])} projects, {r['editor_states']} Flashback edits copied (your launcher "
                  f"files are not changed), {r['recordings_added']} recordings new to the library")

        self._run("Adding video projects", work, lambda _r: self._lib_refresh())

    def _lib_load(self) -> None:
        w = self._lib_selected_world()
        if not w or w == "__empty":
            messagebox.showinfo(APP_NAME, "Import a backup first, then select its world.")
            return
        self.server_var.set(w)
        self._load()

    def _lib_story(self) -> None:
        """Load the selected library world (if it isn't loaded yet) and open its story in the history viewer."""
        if self.busy:
            messagebox.showinfo(APP_NAME, "Wait for the current task to finish, then try again.")
            return
        w = self._lib_selected_world()
        if not w or w == "__empty":
            messagebox.showinfo(APP_NAME, "Import a backup first, then select its world.")
            return
        if self.data is not None and os.path.normcase(str(self.data.library_world or "")) == os.path.normcase(w):
            self._history_start(story=True)
            return
        self.server_var.set(w)
        self.log("Loading the whole world for its story (every backup and recording; about a minute)…\n")

        def then():
            if self.history is not None:          # a viewer for the previously loaded server: replace it
                self._history_stop()
            self._history_start(story=True)
        self._load(then=then)

    def _tab_report(self, nb) -> ttk.Frame:
        f = ttk.Frame(nb, padding=12)
        ttk.Label(f, text="A single web page with everything that happened on the server: play time, "
                          "activity charts, deaths, chat, advancements, inventories and every log event.",
                  wraplength=640, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="Title (optional):").grid(row=1, column=0, sticky="w", pady=10)
        self.title_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.title_var, width=40).grid(row=1, column=1, sticky="w", padx=4)
        self._button(f, "Create report and open it…", self._report, row=2, column=0, columnspan=2, sticky="w")
        ttk.Separator(f).grid(row=3, column=0, columnspan=3, sticky="ew", pady=14)
        ttk.Label(f, text="Quick summary of the loaded server:").grid(row=4, column=0, sticky="w")
        self._button(f, "Show summary", lambda: self._run("Summary", lambda d: cli.run_summary(d)),
                     row=4, column=1, sticky="w", padx=4)
        ttk.Label(f, text="Minecraft version, mods and datapacks changed between backups:").grid(row=5, column=0, sticky="w", pady=(8, 0))
        self._button(f, "Show changes", lambda: self._run("Changes between backups", lambda d: cli.run_changes(d)),
                     row=5, column=1, sticky="w", padx=4, pady=(8, 0))
        return f

    def _scrollable(self, nb) -> tuple[ttk.Frame, ttk.Frame]:
        """A tab whose content scrolls vertically when the window is too short."""
        holder = ttk.Frame(nb)
        holder.columnconfigure(0, weight=1)
        holder.rowconfigure(0, weight=1)
        canvas = tk.Canvas(holder, highlightthickness=0, borderwidth=0)
        bar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, padding=(12, 8))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        canvas.grid(row=0, column=0, sticky="nsew")

        def on_inner(_e=None):
            canvas.configure(scrollregion=canvas.bbox("all"))
            need = inner.winfo_reqheight() > canvas.winfo_height()
            if need:
                bar.grid(row=0, column=1, sticky="ns")
            else:
                bar.grid_remove()
                canvas.yview_moveto(0)

        def on_canvas(e):
            canvas.itemconfigure(win, width=e.width)
            on_inner()

        inner.bind("<Configure>", on_inner)
        canvas.bind("<Configure>", on_canvas)

        def wheel(e):
            if inner.winfo_reqheight() <= canvas.winfo_height():
                return
            step = -1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1
            canvas.yview_scroll(step * (1 if sys.platform == "darwin" else 3), "units")

        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            holder.bind_all(seq, lambda e: wheel(e) if str(e.widget).startswith(str(holder)) else None, add="+")
        bg = ttk.Style().lookup("TFrame", "background")
        if bg:
            canvas.configure(background=bg)
        return holder, inner

    def _tab_sync(self, nb) -> ttk.Frame:
        holder, outer = self._scrollable(nb)
        outer.columnconfigure(0, weight=1)

        # -- which video
        vid = ttk.LabelFrame(outer, text="Which video", padding=8)
        vid.grid(row=0, column=0, sticky="ew")
        vid.columnconfigure(1, weight=1)
        self.mode_var = tk.StringVar(value="replay")
        ttk.Radiobutton(vid, text="Rendered from replay:", variable=self.mode_var, value="replay").grid(row=0, column=0, sticky="w")
        self.replay_combo = ttk.Combobox(vid, state="readonly")
        self.replay_combo.grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(vid, text="Other replay…", command=self._pick_replay).grid(row=0, column=2)
        ttk.Radiobutton(vid, text="Other footage, starting at:", variable=self.mode_var, value="manual").grid(row=1, column=0, sticky="w")
        self.video_start_var = tk.StringVar()
        ttk.Entry(vid, textvariable=self.video_start_var).grid(row=1, column=1, sticky="ew", padx=4)
        ttk.Label(vid, text="YYYY-MM-DD HH:MM:SS", foreground="gray").grid(row=1, column=2, sticky="w")

        row = ttk.Frame(vid)
        row.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.render_start_var, self.length_var = tk.StringVar(value="0:00"), tk.StringVar()
        self.speed_var, self.fps_var = tk.StringVar(value="1"), tk.StringVar(value="60")
        for label, var, w in (("Render starts at", self.render_start_var, 8), ("Length", self.length_var, 8),
                              ("Speed ×", self.speed_var, 5), ("FPS", self.fps_var, 6)):
            ttk.Label(row, text=label).pack(side="left", padx=(0, 4))
            ttk.Entry(row, textvariable=var, width=w).pack(side="left", padx=(0, 14))
        ttk.Label(vid, text="Times like 12:30 or 1:02:03. Leave Length empty to use the rest of the replay.",
                  foreground="gray").grid(row=3, column=0, columnspan=3, sticky="w")

        # -- events
        ev = ttk.LabelFrame(outer, text="Events to mark", padding=8)
        ev.grid(row=1, column=0, sticky="ew", pady=6)
        self.type_vars = {}
        for i, (t, label) in enumerate(EVENT_CHOICES):
            var = tk.BooleanVar(value=t in DEFAULT_SYNC_TYPES)
            self.type_vars[t] = var
            ttk.Checkbutton(ev, text=label, variable=var).grid(row=i // 6, column=i % 6, sticky="w", padx=(0, 10))
        ttk.Label(ev, text="Only players (comma separated, blank = all):").grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.players_var = tk.StringVar()
        ttk.Entry(ev, textvariable=self.players_var).grid(row=2, column=3, columnspan=3, sticky="ew", pady=(6, 0))

        # -- music
        mu = ttk.LabelFrame(outer, text="Music (optional)", padding=8)
        mu.grid(row=2, column=0, sticky="ew")
        mu.columnconfigure(1, weight=1)
        ttk.Label(mu, text="Song file:").grid(row=0, column=0, sticky="w")
        self.music_var = tk.StringVar()
        ttk.Entry(mu, textvariable=self.music_var).grid(row=0, column=1, columnspan=3, sticky="ew", padx=4)
        ttk.Button(mu, text="Browse…", command=self._pick_music).grid(row=0, column=4)
        r1 = ttk.Frame(mu)
        r1.grid(row=1, column=0, columnspan=5, sticky="w", pady=(6, 0))
        self.bpm_var, self.offset_var = tk.StringVar(), tk.StringVar()
        self.align_song_var, self.align_target_var = tk.StringVar(), tk.StringVar()
        for label, var, w in (("BPM (blank = detect)", self.bpm_var, 7), ("First beat at", self.offset_var, 7),
                              ("Song time", self.align_song_var, 7), ("lands on (#marker or video time)", self.align_target_var, 7)):
            ttk.Label(r1, text=label).pack(side="left", padx=(0, 4))
            ttk.Entry(r1, textvariable=var, width=w).pack(side="left", padx=(0, 12))
        r2 = ttk.Frame(mu)
        r2.grid(row=2, column=0, columnspan=5, sticky="w", pady=(6, 0))
        ttk.Label(r2, text="Snap event markers to:").pack(side="left")
        self.snap_var = tk.StringVar(value="none")
        ttk.Combobox(r2, textvariable=self.snap_var, values=["none", "beat", "bar"], width=6, state="readonly").pack(side="left", padx=(4, 16))
        ttk.Label(r2, text="Beat markers:").pack(side="left")
        self.beatmk_var = tk.StringVar(value="bar")
        ttk.Combobox(r2, textvariable=self.beatmk_var, values=["bar", "beat", "none"], width=6, state="readonly").pack(side="left", padx=4)
        self._button(r2, "Detect BPM only", self._detect_bpm).pack(side="left", padx=(16, 0))
        self.action_buttons[-1].configure(state="normal")  # works without a loaded server

        # -- output
        out = ttk.Frame(outer)
        out.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        out.columnconfigure(1, weight=1)
        ttk.Label(out, text="Save to folder:").grid(row=0, column=0, sticky="w")
        self.outdir_var = tk.StringVar(value=os.path.join(_documents_dir(), "mcsm-markers"))
        ttk.Entry(out, textvariable=self.outdir_var).grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(out, text="Browse…", command=lambda: self._pick_dir(self.outdir_var)).grid(row=0, column=2)
        self._button(out, "Create markers", self._sync, row=0, column=3, padx=(8, 0))
        return holder

    def _tab_flashback(self, nb) -> ttk.Frame:
        from .flashback import find_flashback_dir
        holder, f = self._scrollable(nb)
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text="Work in Flashback's own editor. The app makes a COPY of a Flashback replay (your original is "
                          "never changed) with server events as markers, or with a ready-made fixed-camera timelapse "
                          "of an area. Details: docs/FLASHBACK.md and docs/TIMELAPSE.md.",
                  wraplength=660, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="Flashback replay:").grid(row=1, column=0, sticky="w", pady=(8, 2))
        self.fb_combo = ttk.Combobox(f, state="readonly")
        self.fb_combo.grid(row=1, column=1, columnspan=2, sticky="ew", padx=4, pady=(8, 2))
        ttk.Label(f, text="Flashback folder:").grid(row=2, column=0, sticky="w")
        self.fb_dir_var = tk.StringVar(value=find_flashback_dir() or "")
        ttk.Entry(f, textvariable=self.fb_dir_var).grid(row=2, column=1, sticky="ew", padx=4)
        ttk.Button(f, text="Browse…", command=lambda: self._pick_dir(self.fb_dir_var)).grid(row=2, column=2)
        ttk.Label(f, text="<.minecraft>/flashback – for Prism/Modrinth/CurseForge pick the instance's .minecraft/flashback",
                  foreground="gray").grid(row=3, column=1, columnspan=2, sticky="w")
        self.fb_install_var = tk.BooleanVar(value=bool(self.fb_dir_var.get()))
        ttk.Checkbutton(f, text="Install the copy into Flashback (otherwise saved to Documents/mcsm-flashback)",
                        variable=self.fb_install_var).grid(row=4, column=0, columnspan=3, sticky="w", pady=(2, 6))

        mk = ttk.LabelFrame(f, text="1. Markers", padding=8)
        mk.grid(row=5, column=0, columnspan=3, sticky="ew", pady=4)
        ttk.Label(mk, text="Uses the event types and players ticked on the 'Video & music sync' tab.",
                  foreground="gray").pack(side="left")
        self._button(mk, "Copy replay with markers", self._fb_markers).pack(side="right")

        tl = ttk.LabelFrame(f, text="2. Timelapse of an area (plays only while someone is there)", padding=8)
        tl.grid(row=6, column=0, columnspan=3, sticky="ew", pady=4)
        tl.columnconfigure(1, weight=1)
        self.tl_name_var, self.tl_area_var = tk.StringVar(value="Base"), tk.StringVar()
        self.tl_dim_var = tk.StringVar(value="minecraft:overworld")
        self.tl_tracks_var = tk.StringVar(value=os.path.join(_documents_dir(), "mcsm-live-tracks"))
        self.tl_mode_var, self.tl_length_var, self.tl_speed_var = tk.StringVar(value="length"), tk.StringVar(value="3:00"), tk.StringVar(value="60")
        self.tl_camera_var = tk.StringVar()
        r = 0
        for label, var, hint in (("Area name", self.tl_name_var, ""),
                                 ("Area box", self.tl_area_var, "x1,z1,x2,z2  (optional ,y1,y2) – F3 coordinates of two opposite corners")):
            ttk.Label(tl, text=label + ":").grid(row=r, column=0, sticky="w", pady=2)
            ttk.Entry(tl, textvariable=var).grid(row=r, column=1, sticky="ew", padx=4)
            ttk.Label(tl, text=hint, foreground="gray").grid(row=r, column=2, sticky="w")
            r += 1
        ttk.Label(tl, text="Dimension:").grid(row=r, column=0, sticky="w", pady=2)
        ttk.Combobox(tl, textvariable=self.tl_dim_var, state="readonly", width=22,
                     values=["minecraft:overworld", "minecraft:the_nether", "minecraft:the_end"]).grid(row=r, column=1, sticky="w", padx=4)
        r += 1
        ttk.Label(tl, text="Position recordings:").grid(row=r, column=0, sticky="w", pady=2)
        ttk.Entry(tl, textvariable=self.tl_tracks_var).grid(row=r, column=1, sticky="ew", padx=4)
        ttk.Button(tl, text="Browse…", command=lambda: self._pick_dir(self.tl_tracks_var)).grid(row=r, column=2, sticky="w")
        r += 1
        ttk.Label(tl, text="Made by Live map → 'Save positions'. Empty/missing: uses log sessions (anyone online, coarse).",
                  foreground="gray", wraplength=520).grid(row=r, column=1, columnspan=2, sticky="w")
        r += 1
        lenrow = ttk.Frame(tl)
        lenrow.grid(row=r, column=0, columnspan=3, sticky="w", pady=4)
        ttk.Radiobutton(lenrow, text="Fit into", variable=self.tl_mode_var, value="length").pack(side="left")
        ttk.Entry(lenrow, textvariable=self.tl_length_var, width=7).pack(side="left", padx=(4, 16))
        ttk.Radiobutton(lenrow, text="Fixed speed ×", variable=self.tl_mode_var, value="speed").pack(side="left")
        ttk.Entry(lenrow, textvariable=self.tl_speed_var, width=6).pack(side="left", padx=4)
        r += 1
        ttk.Label(tl, text="Camera (optional):").grid(row=r, column=0, sticky="w", pady=2)
        ttk.Entry(tl, textvariable=self.tl_camera_var).grid(row=r, column=1, sticky="ew", padx=4)
        ttk.Label(tl, text="x,y,z,yaw,pitch – blank = automatic", foreground="gray").grid(row=r, column=2, sticky="w")
        r += 1
        brow = ttk.Frame(tl)
        brow.grid(row=r, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self._button(brow, "Preview plan", lambda: self._fb_timelapse(dry=True)).pack(side="left")
        self._button(brow, "Create timelapse", lambda: self._fb_timelapse(dry=False)).pack(side="left", padx=6)
        return holder

    def _fb_common(self, cmd: str) -> list[str] | None:
        idx = self.fb_combo.current()
        reps = getattr(self, "_fb_replays", [])
        if idx < 0 or idx >= len(reps):
            messagebox.showinfo(APP_NAME, "Load a server whose download contains Flashback replays, then pick one.")
            return None
        argv = [cmd, *self._common_argv(), "--replay", str(self.data.replays.index(reps[idx]) + 1)]
        fb_dir = self.fb_dir_var.get().strip()
        if fb_dir:
            argv += ["--flashback-dir", fb_dir]
        if self.fb_install_var.get():
            if not fb_dir:
                messagebox.showinfo(APP_NAME, "Choose the Flashback folder to install into, or untick 'Install'.")
                return None
            argv.append("--install")
        else:
            out_dir = os.path.join(_documents_dir(), "mcsm-flashback")
            os.makedirs(out_dir, exist_ok=True)
            suffix = " (mcsm)" if cmd == "flashback" else " (timelapse)"
            stem = os.path.splitext(os.path.basename(reps[idx].path.rstrip("/")))[0]
            out = os.path.join(out_dir, cli._safe_name(stem + suffix) + ".zip")
            n = 2
            while os.path.exists(out):
                out = os.path.join(out_dir, cli._safe_name(f"{stem}{suffix} {n}") + ".zip")
                n += 1
            argv += ["-o", out]
        return argv

    def _parse(self, argv: list[str]):
        """Parse like the command line; on a bad value show argparse's own message."""
        buf = io.StringIO()
        try:
            with contextlib.redirect_stderr(buf):
                return cli.parse_args(argv)
        except SystemExit:
            msg = buf.getvalue().strip().splitlines()
            messagebox.showerror(APP_NAME, (msg[-1] if msg else "Invalid value").split("error: ")[-1])
            return None

    def _fb_markers(self):
        argv = self._fb_common("flashback")
        if argv is None:
            return
        types = [t for t, v in self.type_vars.items() if v.get()]
        if types:
            argv += ["--types", ",".join(types)]
        if self.players_var.get().strip():
            argv += ["--players", self.players_var.get().strip()]
        args = self._parse(argv)
        if args is None:
            return
        self._run("Flashback markers", lambda d: cli.run_flashback(d, args))

    def _fb_timelapse(self, dry: bool):
        argv = self._fb_common("timelapse")
        if argv is None:
            return
        if not self.tl_area_var.get().strip():
            messagebox.showinfo(APP_NAME, "Type the area box: x1,z1,x2,z2 (two opposite corners, from F3).")
            return
        argv += ["--area", self.tl_area_var.get().strip(), "--area-name", self.tl_name_var.get().strip() or "Base",
                 "--dimension", self.tl_dim_var.get(),
                 "--extras-dir", os.path.join(_documents_dir(), "mcsm-flashback")]
        tracks = self.tl_tracks_var.get().strip()
        if tracks and os.path.exists(tracks):
            argv += ["--tracks", tracks]
        if self.tl_mode_var.get() == "speed":
            argv += ["--speed", self.tl_speed_var.get().strip() or "60"]
        else:
            argv += ["--length", self.tl_length_var.get().strip() or "3:00"]
        if self.tl_camera_var.get().strip():
            argv += ["--camera", self.tl_camera_var.get().strip()]
        if dry:
            argv.append("--dry-run")
        args = self._parse(argv)
        if args is None:
            return
        self._run("Timelapse plan" if dry else "Flashback timelapse", lambda d: cli.run_timelapse(d, args))

    def _tab_live(self, nb) -> ttk.Frame:
        f = ttk.Frame(nb, padding=12)
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text="See where everyone is right now on a 3D map in your browser. Player positions come "
                          "live from the server over RCON; the landscape comes from the world in your download. "
                          "Setup: docs/LIVE_MAP.md.", wraplength=660, justify="left").grid(row=0, column=0, columnspan=4, sticky="w")
        self.live_host_var, self.live_port_var = tk.StringVar(), tk.StringVar(value="25575")
        self.live_pw_var, self.live_interval_var = tk.StringVar(), tk.StringVar(value="1")
        rows = (("Server address", self.live_host_var, "e.g. 123.45.67.89 or play.myserver.net (no port)"),
                ("RCON port", self.live_port_var, "rcon.port in server.properties"),
                ("RCON password", self.live_pw_var, "rcon.password (filled in from your download if present)"),
                ("Update every", self.live_interval_var, "seconds"))
        for i, (label, var, hint) in enumerate(rows, start=1):
            ttk.Label(f, text=label + ":").grid(row=i, column=0, sticky="w", pady=3)
            ttk.Entry(f, textvariable=var, show="•" if "password" in label else "").grid(row=i, column=1, sticky="ew", padx=4)
            ttk.Label(f, text=hint, foreground="gray").grid(row=i, column=2, sticky="w")
        self.live_record_var = tk.BooleanVar(value=False)
        self.live_record_dir = tk.StringVar(value=os.path.join(_documents_dir(), "mcsm-live-tracks"))
        ttk.Checkbutton(f, text="Save positions to:", variable=self.live_record_var).grid(row=5, column=0, sticky="w", pady=3)
        ttk.Entry(f, textvariable=self.live_record_dir).grid(row=5, column=1, sticky="ew", padx=4)
        ttk.Button(f, text="Browse…", command=lambda: self._pick_dir(self.live_record_dir)).grid(row=5, column=2, sticky="w")
        btns = ttk.Frame(f)
        btns.grid(row=6, column=0, columnspan=3, sticky="w", pady=(10, 0))
        self.live_start_btn = ttk.Button(btns, text="Start live map", command=lambda: self._live_start(demo=False))
        self.live_start_btn.pack(side="left")
        self.live_demo_btn = ttk.Button(btns, text="Try demo", command=lambda: self._live_start(demo=True))
        self.live_demo_btn.pack(side="left", padx=6)
        self.live_open_btn = ttk.Button(btns, text="Open map", command=lambda: self.live_url and appwindow.open_page(self.live_url),
                                        state="disabled")
        self.live_open_btn.pack(side="left")
        self.live_stop_btn = ttk.Button(btns, text="Stop", command=self._live_stop, state="disabled")
        self.live_stop_btn.pack(side="left", padx=6)
        self.live_status_var = tk.StringVar(value="Not running.")
        ttk.Label(f, textvariable=self.live_status_var, foreground="gray", wraplength=660).grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(f, text="RCON is unencrypted and gives full control of the server: use a long random password "
                          "and don't share it.", foreground="gray", wraplength=660).grid(row=8, column=0, columnspan=3, sticky="w", pady=(4, 0))
        return f

    def _live_start(self, demo: bool) -> None:
        if self.live is not None or self.busy:
            return
        argv = ["live", "--no-browser", "--interval", self.live_interval_var.get().strip() or "1"]
        if demo:
            argv.append("--demo")
        else:
            host = self.live_host_var.get().strip()
            if not host:
                messagebox.showinfo(APP_NAME, "Type your server's address (the IP or hostname you join with, without the port).")
                return
            if ":" in host and host.count(":") == 1:  # "1.2.3.4:25565" -> drop the game port
                host = host.split(":")[0]
            argv += ["--host", host]
            if self.live_port_var.get().strip():
                argv += ["--rcon-port", self.live_port_var.get().strip()]
        if self.live_record_var.get():
            argv += ["--record", self.live_record_dir.get().strip()]
        try:
            args = cli.parse_args(argv)
        except SystemExit:
            messagebox.showerror(APP_NAME, "Check the RCON port and update interval are numbers.")
            return
        # Terrain comes from the newest (last) backup in the list.
        server_path = [p for p in self.server_var.get().split(SEP.strip()) if p.strip()][-1:] or [""]
        server_path = server_path[0].strip()
        password = self.live_pw_var.get()
        stack = contextlib.ExitStack()

        def work(_):
            try:
                root = stack.enter_context(open_server(server_path, include_regions=True)) if server_path else None
                if not demo and not password and not cli.live_settings(root).get("password"):
                    raise ValueError("Type the RCON password (rcon.password in server.properties).")
                print("Connecting…" if not demo else "Starting demo…")
                return cli.start_live(args, root, password or None)
            except BaseException:
                stack.close()  # remove any extracted temp copy if starting failed
                raise

        def after(result):
            live, url = result
            self.live, self.live_url, self.live_stack = live, url, stack
            self.live_status_var.set(f"Running at {url}  –  {'demo players' if demo else 'live from ' + args.host}. "
                                     "Keep this window open while you watch.")
            self.live_start_btn.configure(state="disabled")
            self.live_demo_btn.configure(state="disabled")
            self.live_stop_btn.configure(state="normal")
            self.live_open_btn.configure(state="normal")
            self.log(f"Live map running at {url}\n")
            appwindow.open_page(url)

        self._run("Live map", work, after)

    def _live_stop(self) -> None:
        if self.live is not None:
            self.live.stop()
            self.live = None
        self.live_stack.close()
        self.live_url = None
        self.live_status_var.set("Stopped.")
        self.live_start_btn.configure(state="normal")
        self.live_demo_btn.configure(state="normal")
        self.live_stop_btn.configure(state="disabled")
        self.live_open_btn.configure(state="disabled")

    # ------------------------------------------------------------------ videos
    def _tab_videos(self, nb) -> ttk.Frame:
        """Flashback Studio (safe copies, music & in-world captions) plus joining & finished-video tools."""
        f = ttk.Frame(nb, padding=10)
        f.columnconfigure(1, weight=1)

        # Top section: Flashback Replays & Music overview table (front and center, never squished)
        ttk.Label(f, text="Flashback Replays & Music (always work on a Safe Copy; originals stay untouched):",
                  font=("Segoe UI", 9, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 4))
        fb_btns = ttk.Frame(f)
        fb_btns.grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 4))
        ttk.Button(fb_btns, text="▶ Open in Flashback", command=self._vid_open_flashback).pack(side="left", padx=(0, 6))
        ttk.Button(fb_btns, text="Export…", command=self._vid_export_dialog).pack(side="left", padx=(0, 6))
        ttk.Button(fb_btns, text="Make safe copy", command=self._vid_make_copy).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="Split / Trim…", command=self._vid_split_trim_dialog).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="🔗 Combine…", command=self._vid_combine_replays_dialog).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="🏗️ Area Timelapse…", command=self._vid_area_timelapse_dialog).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="Convert .mcpr…", command=self._vid_convert_mcpr_dialog).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="Delete copy", command=self._vid_delete_copy).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="Attach / change song…", command=self._vid_panel_music).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="Suggest Music…", command=self._vid_suggest_music).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="🛡 Copyright Test…", command=lambda: self._open_copyright_test_dialog(source="flashback")).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="Song Parts…", command=self._vid_song_parts_dialog).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="Clips folder", command=self._vid_open_clips_folder).pack(side="left", padx=(0, 4))
        ttk.Button(fb_btns, text="Refresh", command=self._vid_refresh_panels).pack(side="left")

        # Filter & Search Bar (matches Find Moments so Year / MC Ver stay aligned!)
        vflt = ttk.Frame(f)
        vflt.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(0, 4))
        self.vid_year_var = tk.StringVar(value="All years")
        self.vid_type_var = tk.StringVar(value="All types")
        self.vid_status_flt_var = tk.StringVar(value="All statuses")
        self.vid_ver_var = tk.StringVar(value="Any MC")
        self.vid_sort_var = tk.StringVar(value="Recently edited")
        self.vid_search_var = tk.StringVar()
        self.vid_sync_year_var = tk.BooleanVar(value=True)
        self.vid_count_var = tk.StringVar(value="")

        self.vid_year_cb = ttk.Combobox(vflt, textvariable=self.vid_year_var, state="readonly", width=9, values=["All years"])
        self.vid_year_cb.pack(side="left", padx=(0, 3))
        self.vid_type_cb = ttk.Combobox(vflt, textvariable=self.vid_type_var, state="readonly", width=11,
                                        values=["All types", "Safe Copies", "Originals"])
        self.vid_type_cb.pack(side="left", padx=(0, 3))
        self.vid_status_flt_cb = ttk.Combobox(
            vflt, textvariable=self.vid_status_flt_var, state="readonly", width=15,
            values=["All statuses", "In sequence", "Active (not Done)", "Has Song / Edits", "Continued clips", "Exported", "Done",
                    "Planned", "Editing", "Nearly Done", "Unmarked"],
        )
        self.vid_status_flt_cb.pack(side="left", padx=(0, 3))
        self.vid_ver_cb = ttk.Combobox(vflt, textvariable=self.vid_ver_var, state="readonly", width=9, values=["Any MC"])
        self.vid_ver_cb.pack(side="left", padx=(0, 3))
        self.vid_sort_cb = ttk.Combobox(
            vflt, textvariable=self.vid_sort_var, state="readonly", width=20,
            values=[
                "ID / Seq # (1 → 99)",
                "ID / Seq # (99 → 1)",
                "Recently edited",
                "Oldest first",
                "Newest first",
                "Type (Safe Copies first)",
                "Type (Originals first)",
                "Status (Workflow order)",
                "Status (Unmarked first)",
                "Instance / MC Version",
                "Name A–Z",
                "Name Z–A",
                "Keyframes (Most first)",
                "Export length (Longest first)",
                "Song A–Z",
                "Loudness (Loudest first)",
            ],
        )
        self.vid_sort_cb.pack(side="left", padx=(0, 3))
        ttk.Entry(vflt, textvariable=self.vid_search_var, width=16).pack(side="left", padx=(0, 6), fill="x", expand=True)
        ttk.Checkbutton(vflt, text="Sync year", variable=self.vid_sync_year_var,
                        command=self._vid_on_sync_toggle).pack(side="left", padx=(0, 6))
        ttk.Label(vflt, textvariable=self.vid_count_var, foreground="#4a5568", font=("Segoe UI", 8)).pack(side="left")

        self.vid_year_cb.bind("<<ComboboxSelected>>", lambda _e: self._vid_on_year_changed())
        for cb in (self.vid_type_cb, self.vid_status_flt_cb, self.vid_ver_cb):
            cb.bind("<<ComboboxSelected>>", lambda _e: (self._vid_apply_filter(), self._save_workspace_context()))
        self.vid_sort_cb.bind("<<ComboboxSelected>>", lambda _e: self._vid_on_sort_combo())
        self.vid_search_var.trace_add("write", lambda *_: self._vid_apply_filter())

        tbl_frame = ttk.Frame(f)
        tbl_frame.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=(2, 6))
        tbl_frame.columnconfigure(0, weight=1)
        tbl_frame.rowconfigure(0, weight=1)
        cols = ("seq", "date", "instance", "type", "progress", "replay", "keyframes", "export", "song", "loudness", "song_part", "counts", "note")
        self._vid_col_headings: dict[str, str] = {
            "seq": "#",
            "date": "Date",
            "instance": "Instance",
            "type": "Type",
            "progress": "Status",
            "replay": "Replay",
            "keyframes": "Keyframes",
            "export": "Export",
            "song": "Song",
            "loudness": "Loudness",
            "song_part": "Song Part / Continued From",
            "counts": "Caps/Evs",
            "note": "Notes",
        }
        self._vid_col_sort: tuple[str, bool] | None = None  # (col_id, descending)
        self.fb_panel_tree = ttk.Treeview(tbl_frame, columns=cols, show="headings", height=7, selectmode="extended")
        for cid, heading, width, anc in (
            ("seq", "#", 44, "center"),
            ("date", "Date", 108, "w"),
            ("instance", "Instance", 90, "w"),
            ("type", "Type", 62, "w"),
            ("progress", "Status", 64, "w"),
            ("replay", "Replay", 205, "w"),
            ("keyframes", "Keyframes", 120, "w"),
            ("export", "Export", 50, "e"),
            ("song", "Song", 130, "w"),
            ("loudness", "Loudness", 92, "e"),
            ("song_part", "Song Part / Continued From", 190, "w"),
            ("counts", "Caps/Evs", 54, "e"),
            ("note", "Notes", 105, "w"),
        ):
            self.fb_panel_tree.heading(cid, text=heading, command=lambda c=cid: self._vid_sort_by_column(c))
            self.fb_panel_tree.column(cid, width=width, anchor=anc, stretch=(cid in ("replay", "song", "song_part", "note")))
        self.fb_panel_tree.tag_configure("year_hdr", background="#e6eef8", foreground="#1b3b6f", font=("Segoe UI", 9, "bold"))
        sb = ttk.Scrollbar(tbl_frame, orient="vertical", command=self.fb_panel_tree.yview)
        self.fb_panel_tree.configure(yscrollcommand=sb.set)
        self.fb_panel_tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.fb_panel_tree.bind("<<TreeviewSelect>>", lambda _e: self._vid_on_select())
        self.fb_panel_tree.bind("<Double-1>", lambda _e: self._vid_open_flashback())
        self.fb_panel_tree.bind("<Return>", lambda _e: self._vid_open_flashback())
        self.fb_panel_tree.bind("<Delete>", lambda _e: self._vid_delete_copy())
        self.fb_panel_tree.bind("<Button-3>", self._vid_panel_menu)
        self.fb_panel_rows: list[dict] = []
        self._vid_active_key: str | None = None
        self._vid_note_dirty: bool = False
        f.rowconfigure(3, weight=1, minsize=140)
        self.after(300, self._vid_refresh_panels)

        # Selected Replay Details + Editable Status & Notes card
        det = ttk.LabelFrame(f, text="Selected Replay Details & Notes", padding=(8, 4))
        det.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(0, 4))
        det.columnconfigure(1, weight=1)
        self.vid_detail_txt = tk.Text(det, height=3, wrap="word", state="disabled",
                                      background="#f6f7f9", foreground="#1f2328",
                                      relief="solid", borderwidth=1, font=("Segoe UI", 9))
        self.vid_detail_txt.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 4))

        # Visual Inside-Recording Multi-Track Timeline (Music, Timelapses, Keyframes, Markers & Captions)
        self.vid_rec_hdr_var = tk.StringVar(value="Recording Timeline — select a replay above to inspect all songs, timelapses, keyframes & markers without opening Flashback")
        ttk.Label(det, textvariable=self.vid_rec_hdr_var, foreground="gray", font=("Segoe UI", 8)).grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(0, 2)
        )
        self.vid_rec_canvas = tk.Canvas(
            det, height=84, bg="#111622", highlightthickness=1, highlightbackground="#30363d", cursor="crosshair",
        )
        self.vid_rec_canvas.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(0, 5))
        self._vid_rec_tl_data: dict | None = None
        self.vid_rec_canvas.bind("<Configure>", lambda _e: self._draw_recording_timeline(
            self.vid_rec_canvas, self._vid_rec_tl_data, self.vid_rec_hdr_var))
        self.vid_rec_canvas.bind("<Motion>", lambda ev: self._recording_timeline_hover(
            self.vid_rec_canvas, self._vid_rec_tl_data, self.vid_rec_hdr_var, ev.x))

        from . import fbpanel as _fbp
        nrow = ttk.Frame(det)
        nrow.grid(row=3, column=0, columnspan=3, sticky="ew")
        nrow.columnconfigure(5, weight=1)
        ttk.Label(nrow, text="Seq #:").grid(row=0, column=0, sticky="w", padx=(0, 4))
        seq_bar = ttk.Frame(nrow)
        seq_bar.grid(row=0, column=1, sticky="w", padx=(0, 10))
        self.vid_seq_var = tk.StringVar(value="0")
        self.vid_seq_sb = ttk.Spinbox(seq_bar, from_=0, to=999, textvariable=self.vid_seq_var, width=4,
                                      command=self._vid_apply_seq_spin)
        self.vid_seq_sb.pack(side="left", padx=(0, 3))
        self.vid_seq_sb.bind("<Return>", lambda _e: self._vid_apply_seq_spin())
        self.vid_seq_sb.bind("<FocusOut>", lambda _e: self._vid_apply_seq_spin())
        ttk.Button(seq_bar, text="Next #", command=self._vid_next_seq).pack(side="left", padx=(0, 2))
        ttk.Button(seq_bar, text="▲", width=2, command=lambda: self._vid_move_seq(-1)).pack(side="left", padx=(0, 2))
        ttk.Button(seq_bar, text="▼", width=2, command=lambda: self._vid_move_seq(1)).pack(side="left", padx=(0, 2))
        ttk.Button(seq_bar, text="Clear #", command=self._vid_clear_seq).pack(side="left")

        ttk.Label(nrow, text="Status:").grid(row=0, column=2, sticky="w", padx=(0, 4))
        self.vid_note_status_var = tk.StringVar(value="")
        self.vid_note_status_cb = ttk.Combobox(
            nrow, textvariable=self.vid_note_status_var, values=list(_fbp.STATUS_OPTIONS),
            state="readonly", width=11,
        )
        self.vid_note_status_cb.grid(row=0, column=3, sticky="w", padx=(0, 10))
        self.vid_note_status_cb.bind("<<ComboboxSelected>>", lambda _e: self._vid_save_note(quiet=True))
        ttk.Label(nrow, text="Notes:").grid(row=0, column=4, sticky="nw", padx=(0, 4), pady=2)
        self.vid_note_txt = tk.Text(nrow, height=2, wrap="word", font=("Segoe UI", 9),
                                    relief="solid", borderwidth=1)
        self.vid_note_txt.grid(row=0, column=5, sticky="ew", padx=(0, 6))
        self.vid_note_txt.bind("<KeyRelease>", lambda _e: self._vid_mark_note_dirty())
        self.vid_note_txt.bind("<Control-s>", lambda _e: (self._vid_save_note(), "break")[1])
        self.vid_note_txt.bind("<Control-S>", lambda _e: (self._vid_save_note(), "break")[1])
        nbtns = ttk.Frame(nrow)
        nbtns.grid(row=0, column=6, sticky="ns")
        ttk.Button(nbtns, text="Save note", command=self._vid_save_note).pack(side="top", anchor="e")
        self.vid_note_saved_var = tk.StringVar(value="")
        ttk.Label(nbtns, textvariable=self.vid_note_saved_var, foreground="gray", font=("Segoe UI", 8)).pack(side="top", anchor="e", pady=(2, 0))

        self.vid_status_var = tk.StringVar(value="Select a replay and click '▶ Open in Flashback' (or Double-Click) to launch the right Minecraft version straight into it.")
        ttk.Label(f, textvariable=self.vid_status_var, foreground="gray", wraplength=740, justify="left").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(0, 4))

        ttk.Separator(f, orient="horizontal").grid(row=6, column=0, columnspan=3, sticky="ew", pady=(2, 4))

        # Compact bottom action: Send ordered sequence straight to Montage + jump to Markers
        tools = ttk.Frame(f)
        tools.grid(row=7, column=0, columnspan=3, sticky="w", pady=(0, 2))
        ttk.Button(tools, text="Send sequence → Montage", command=self._vid_send_seq_to_montage).pack(side="left", padx=(0, 8))
        ttk.Button(tools, text="📍 View Markers", command=self._vid_open_markers_tab).pack(side="left", padx=(0, 6))
        ttk.Button(tools, text="📊 Project Stats", command=self._show_project_stats_dialog).pack(side="left", padx=(0, 10))
        ttk.Label(tools, text="Need Part 2/3 copies, Volume Equaliser, Lyric-Keyframe Sync, Add-on install or Join/Live Editor? See the 'Extra / Niche' tab.",
                  foreground="gray", font=("Segoe UI", 8)).pack(side="left")
        self.vid_info = None
        return f

    def _tab_extra_niche(self, nb) -> ttk.Frame:
        """Extra / Niche tab: multi-part copies (Part 2/3/...), Volume Equaliser, Lyric-Keyframe Sync,
        sequence cleanup, add-on installer, vault tidy, and standalone finished-video tools."""
        f = ttk.Frame(nb, padding=10)
        f.columnconfigure(0, weight=1)

        # Top target recording selector (synced automatically with Flashback Studio selection!)
        sel_row = ttk.Frame(f)
        sel_row.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        sel_row.columnconfigure(1, weight=1)
        ttk.Label(sel_row, text="Target recording:", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.niche_target_var = tk.StringVar(value="(select a recording in Flashback Studio)")
        self.niche_target_cb = ttk.Combobox(sel_row, textvariable=self.niche_target_var, state="readonly", width=62)
        self.niche_target_cb.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self.niche_target_cb.bind("<<ComboboxSelected>>", lambda _e: self._niche_on_target_pick())
        ttk.Button(sel_row, text="Refresh", command=self._vid_refresh_panels).grid(row=0, column=2)
        self._niche_target_keys: list[str] = []

        # Card 1: Multi-Part Copies & Recording Helpers
        c1 = ttk.LabelFrame(f, text="1. Multi-Part Return Copies (Part 2 / Part 3…) & Recording Utilities", padding=(10, 8))
        c1.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        r1a = ttk.Frame(c1)
        r1a.pack(fill="x", pady=(0, 6))
        ttk.Button(r1a, text="Make next Part copy (Part 2 / Part 3…)", command=self._niche_make_part_copy).pack(side="left", padx=(0, 10))
        self.niche_part_seq_var = tk.BooleanVar(value=True)
        self.niche_part_cont_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(r1a, text="Assign next Seq #", variable=self.niche_part_seq_var).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(r1a, text="Auto-attach continued song (if saved)", variable=self.niche_part_cont_var).pack(side="left")

        r1b = ttk.Frame(c1)
        r1b.pack(fill="x")
        ttk.Button(r1b, text="Continue saved song", command=self._vid_continue_handoff).pack(side="left", padx=(0, 6))
        ttk.Button(r1b, text="Remove song", command=self._vid_panel_clear_music).pack(side="left", padx=(0, 6))
        ttk.Button(r1b, text="Sync events", command=self._vid_sync_panel).pack(side="left", padx=(0, 6))
        ttk.Button(r1b, text="Install add-on…", command=self._vid_install_link).pack(side="left")

        # Card 2: Audio Equaliser & Keyframe-to-Lyric Sync
        c2 = ttk.LabelFrame(f, text="2. Volume Equaliser & Keyframe-to-Lyric Sync", padding=(10, 8))
        c2.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        r2 = ttk.Frame(c2)
        r2.pack(fill="x")
        ttk.Button(r2, text="Volume Equaliser (Flashback)…", command=self._vid_equaliser_dialog).pack(side="left", padx=(0, 6))
        ttk.Button(r2, text="Volume Equaliser (Montage)…", command=self._mon_equaliser_dialog).pack(side="left", padx=(0, 6))
        ttk.Button(r2, text="Sync keyframes to lyrics…", command=self._niche_sync_kf_lyrics).pack(side="left")

        # Card 3: Sequence Maintenance & Backup Folder Tidy
        c3 = ttk.LabelFrame(f, text="3. Sequence Cleanup & Originals Vault Tidy", padding=(10, 8))
        c3.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        r3 = ttk.Frame(c3)
        r3.pack(fill="x")
        ttk.Button(r3, text="Auto-number selected in order", command=self._vid_autonumber_selected).pack(side="left", padx=(0, 6))
        ttk.Button(r3, text="Compact sequence (1, 2, 3…)", command=self._vid_compact_seq).pack(side="left", padx=(0, 6))
        ttk.Button(r3, text="Clear sequence #", command=self._vid_clear_seq).pack(side="left", padx=(0, 14))
        ttk.Button(r3, text="Tidy the original folder…", command=self._lib_tidy).pack(side="left", padx=(0, 6))
        ttk.Button(r3, text="Undo tidy…", command=self._lib_tidy_undo).pack(side="left")

        # Card 4: Standalone Video Tools (Join / Finished-video Live Editor / Subtitles)
        c4 = ttk.LabelFrame(f, text="4. Standalone Video Joiner, Finished-Video Live Editor & Subtitles", padding=(10, 8))
        c4.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        r4a = ttk.Frame(c4)
        r4a.pack(fill="x", pady=(0, 6))
        ttk.Button(r4a, text="Join videos…", command=self._vid_join).pack(side="left", padx=(0, 12))
        ttk.Label(r4a, text="Finished video:").pack(side="left", padx=(0, 4))
        self.vid_var = tk.StringVar()
        ttk.Entry(r4a, textvariable=self.vid_var, width=32).pack(side="left", padx=(0, 4), fill="x", expand=True)
        ttk.Button(r4a, text="Choose…", command=self._vid_pick).pack(side="left", padx=(0, 6))
        ttk.Button(r4a, text="Open live editor", command=self._vid_live).pack(side="left", padx=(0, 6))
        ttk.Button(r4a, text="Subtitles", command=self._vid_subtitles).pack(side="left")

        self.app_window_var = tk.BooleanVar(value=appwindow.enabled())
        ttk.Checkbutton(
            c4,
            text="Open the editor, history viewer and live map in their own window (Edge/Chrome app window); off = browser tab",
            variable=self.app_window_var,
            command=lambda: appwindow.set_enabled(self.app_window_var.get()),
        ).pack(anchor="w")

        from . import updater
        ctx_row = ttk.Frame(c4)
        ctx_row.pack(fill="x", pady=(4, 0))
        self.remember_ctx_var = tk.BooleanVar(value=bool(updater.load_settings().get("remember_context", True)))
        ttk.Checkbutton(
            ctx_row,
            text="Remember workspace context (selected year, filters, sort & active tab) across restarts & app updates",
            variable=self.remember_ctx_var,
            command=self._on_toggle_remember_context,
        ).pack(side="left", padx=(0, 10))
        ttk.Button(ctx_row, text="Reset saved view", command=self._reset_workspace_context).pack(side="left")

        # Card 5: Discord Screenshots & Server Timeline
        c5 = ttk.LabelFrame(f, text="5. Discord Screenshots & Server Timeline (bridges missing-footage gaps)", padding=(10, 8))
        c5.grid(row=5, column=0, sticky="ew", pady=(0, 8))
        r5 = ttk.Frame(c5)
        r5.pack(fill="x")
        ttk.Button(r5, text="Import Discord JSON…", command=self._discord_import_json).pack(side="left", padx=(0, 6))
        ttk.Button(r5, text="Import screenshot folder…", command=self._discord_import_folder).pack(side="left", padx=(0, 6))
        ttk.Button(r5, text="Open Discord Timeline", command=self._discord_open_timeline).pack(side="left", padx=(0, 6))
        ttk.Button(r5, text="🎬 Discord Timeline Picker…", command=self._open_credits_montage_studio).pack(side="left", padx=(0, 12))
        self.discord_summary_var = tk.StringVar(value="No Discord messages imported yet.")
        ttk.Label(r5, textvariable=self.discord_summary_var, foreground="gray").pack(side="left", fill="x", expand=True)

        self.niche_status_var = tk.StringVar(
            value="Tip: Pick a recording in Flashback Studio (or above) — then create Part 2/3 copies, equalise volume, sync keyframes, or open your Discord Timeline."
        )
        ttk.Label(f, textvariable=self.niche_status_var, foreground="gray", wraplength=780, justify="left").grid(
            row=6, column=0, sticky="w", pady=(4, 0)
        )
        self.root.after(200, self._discord_refresh_summary)
        return f

    def _niche_sync_target_dropdown(self) -> None:
        """Keep the Extra / Niche tab's target recording combobox in sync with Flashback Studio."""
        cb = getattr(self, "niche_target_cb", None)
        if cb is None:
            return
        rows = list(getattr(self, "fb_panel_rows", None) or [])
        labels: list[str] = []
        keys: list[str] = []
        for r in rows:
            seq_s = f"{r['seq_label']} " if int(r.get("seq_order") or 0) > 0 else ""
            kind = "Copy" if r.get("copy") else "Orig"
            labels.append(f"{seq_s}[{kind} · {r['instance']}] {r['name']}")
            keys.append(f"{r['flashback']}|{r['uuid']}")
        self._niche_target_keys = keys
        cb.configure(values=labels)
        cur = self._vid_selected_panel()
        if cur:
            cur_k = f"{cur['flashback']}|{cur['uuid']}"
            if cur_k in keys:
                idx = keys.index(cur_k)
                self.niche_target_var.set(labels[idx])
                return
        if labels:
            self.niche_target_var.set(labels[0])
        else:
            self.niche_target_var.set("(no Flashback recordings found)")

    def _niche_on_target_pick(self) -> None:
        cb = getattr(self, "niche_target_cb", None)
        if cb is None:
            return
        idx = cb.current()
        if 0 <= idx < len(self._niche_target_keys):
            self._vid_select_by_key(self._niche_target_keys[idx])

    def _niche_make_part_copy(self) -> None:
        """Create a fresh clean Part 2 / Part 3 / ... Safe Copy for returning to a later part of a recording."""
        from . import fbpanel
        pick = self._vid_selected_panel()
        if not pick:
            messagebox.showinfo(APP_NAME, "Select a recording in Flashback Studio (or Target recording above) first.")
            return
        yr = self.vid_year_var.get() if hasattr(self, "vid_year_var") else ""
        if yr == "All years":
            yr = pick.get("year") or ""
        seq_n = fbpanel.next_free_seq_order(self.fb_panel_rows, year=yr) if self.niche_part_seq_var.get() else 0
        want_cont = bool(self.niche_part_cont_var.get())
        try:
            res = fbpanel.make_next_part_copy(
                pick["flashback"], pick["uuid"],
                seq_order=seq_n,
                attach_handoff=want_cont,
                data=getattr(self, "data", None),
            )
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Could not create Part copy: {exc}")
            return
        self._vid_refresh_panels()
        new_key = f"{res['flashback']}|{res['uuid']}"
        self._vid_select_by_key(new_key)
        parts_msg = [f"Created clean Part {res['part_num']} Safe Copy: '{res['name']}'"]
        if res.get("seq_order"):
            parts_msg.append(f"Seq #{res['seq_order']:02d}")
        if res.get("continued_song"):
            parts_msg.append(f"continued song '{res['continued_song']}' attached")
        msg = "  •  ".join(parts_msg) + "!"
        self.vid_status_var.set(msg)
        if hasattr(self, "niche_status_var"):
            self.niche_status_var.set(msg)
        if messagebox.askyesno(
            APP_NAME,
            f"Created clean Part {res['part_num']} Safe Copy:\n{res['name']}\n"
            + (f"Assigned Sequence: #{res['seq_order']:02d}\n" if res.get("seq_order") else "")
            + (f"Attached continued song: {res['continued_song']}\n" if res.get("continued_song") else "")
            + "\nOpen it straight in Flashback now?",
        ):
            self._vid_open_flashback()

    def _niche_sync_kf_lyrics(self) -> None:
        pick = self._vid_selected_panel()
        if not pick:
            messagebox.showinfo(APP_NAME, "Select a recording in Flashback Studio (or Target recording above) first.")
            return
        if not pick.get("lyrics_count"):
            messagebox.showinfo(
                APP_NAME,
                f"'{pick['name']}' has no synced lyrics loaded yet.\n\n"
                "Open it in Flashback -> MCSM -> Music & Beats -> Lyrics -> 'Auto-find synced' first.",
            )
            return
        if not pick.get("keyframes_total"):
            messagebox.showinfo(
                APP_NAME,
                f"'{pick['name']}' has no Flashback keyframes yet.\n\n"
                "Drop keyframes inside Flashback (or use the in-game '+KF' button beside each lyric line!).",
            )
            return
        self._vid_sync_kf_lyrics_dialog(pick)

    def _discord_world_dir(self) -> str | None:
        from . import discord_timeline as dt_mod
        p = self.server_var.get().strip() if hasattr(self, "server_var") else ""
        if p and os.path.isdir(p):
            return dt_mod.resolve_world_dir(p)
        if getattr(self, "data", None) is not None and getattr(self.data, "root", None):
            if os.path.isdir(self.data.root):
                return dt_mod.resolve_world_dir(self.data.root)
        try:
            from . import library
            worlds = library.list_worlds(self.lib_dir_var.get().strip() or library.default_library_dir())
            if worlds:
                return dt_mod.resolve_world_dir(worlds[0]["path"])
        except Exception:
            pass
        return None

    def _discord_vault_dir(self) -> str | None:
        try:
            orig = self.lib_orig_var.get().strip() if hasattr(self, "lib_orig_var") else ""
            if orig and os.path.isdir(orig):
                return os.path.join(orig, "05 - Discord Screenshots & Timeline")
        except Exception:
            pass
        return None

    def _discord_refresh_summary(self) -> None:
        if not hasattr(self, "discord_summary_var"):
            return
        wdir = self._discord_world_dir()
        if not wdir:
            self.discord_summary_var.set("Load a library world to view or import Discord screenshots.")
            return
        from . import discord_timeline as dt_mod
        s = dt_mod.summary(wdir)
        if s["messages"] == 0:
            self.discord_summary_var.set("No Discord messages imported yet for this world.")
        else:
            ch = f" across {len(s['channels'])} channel(s)" if s["channels"] else ""
            parts = [f"{s['messages']} message(s)"]
            if s.get("text_only"):
                parts.append(f"{s['text_only']} text chat")
            parts.append(f"{s['images']} screenshot(s)")
            if s["videos"]:
                parts.append(f"{s['videos']} clip(s)")
            self.discord_summary_var.set(" · ".join(parts) + ch)

    def _discord_import_json(self) -> None:
        wdir = self._discord_world_dir()
        if not wdir:
            messagebox.showinfo(APP_NAME, "Load your library world first (Library tab -> Load this world).")
            return
        paths = filedialog.askopenfilenames(
            title="Choose Discord export JSON file(s) (DiscordChatExporter or MCSM capture)",
            filetypes=[("Discord JSON", "*.json"), ("All files", "*.*")],
        )
        if not paths:
            return
        from . import discord_timeline as dt_mod
        vdir = self._discord_vault_dir()

        def work(data):
            added, media_n, total = 0, 0, 0
            for jp in paths:
                res = dt_mod.import_discord_json(wdir, jp, download_remote=True, vault_backup_dir=vdir)
                added += res["added"]
                media_n += res["media_saved"]
                total = res["total"]
            if vdir:
                dt_mod.organize_vault_folders(wdir, vdir, data=data)
            return {"added": added, "media": media_n, "total": total}

        def after(res):
            self._discord_refresh_summary()
            msg = f"Imported {res['added']} new Discord message(s) ({res['media']} local media file(s); {res['total']} total)."
            if hasattr(self, "niche_status_var"):
                self.niche_status_var.set(msg)
            self.log(msg + "\n")
            if messagebox.askyesno(APP_NAME, msg + "\n\nOpen the interactive Discord & Server Timeline now?"):
                self._discord_open_timeline()

        self._run("Importing Discord messages & saving screenshots locally…", work, after)

    def _discord_import_folder(self) -> None:
        wdir = self._discord_world_dir()
        if not wdir:
            messagebox.showinfo(APP_NAME, "Load your library world first (Library tab -> Load this world).")
            return
        folder = filedialog.askdirectory(title="Choose folder of Discord JSON exports or dated screenshots")
        if not folder:
            return
        from . import discord_timeline as dt_mod
        vdir = self._discord_vault_dir()

        def work(data):
            res = dt_mod.import_screenshot_folder(wdir, folder, vault_backup_dir=vdir)
            if vdir:
                dt_mod.organize_vault_folders(wdir, vdir, data=data)
            return res

        def after(res):
            self._discord_refresh_summary()
            msg = f"Imported {res['added']} new item(s) ({res['media_saved']} local media file(s); {res['total']} total)."
            if hasattr(self, "niche_status_var"):
                self.niche_status_var.set(msg)
            self.log(msg + "\n")
            if messagebox.askyesno(APP_NAME, msg + "\n\nOpen the interactive Discord & Server Timeline now?"):
                self._discord_open_timeline()

        self._run("Importing screenshots & Discord exports…", work, after)

    def _discord_open_timeline(self) -> None:
        if getattr(self, "busy", False) or getattr(self, "lib_loading", False):
            messagebox.showinfo(
                APP_NAME,
                "MCSM is still reading your server files & recordings.\n\n"
                "Please wait until loading finishes before opening the Discord Timeline so all recordings & No-Recording badges are 100% accurate!",
            )
            return
        cur_data = getattr(self, "data", None)
        if cur_data is None:
            messagebox.showinfo(
                APP_NAME,
                "Load your server first before opening the Discord Timeline!\n\n"
                "Click 'Load server' (or double-click your world in the Library tab) and wait for all files & recordings to finish reading.",
            )
            return
        wdir = self._discord_world_dir()
        if not wdir:
            messagebox.showinfo(APP_NAME, "Load your library world first (Library tab -> Load this world).")
            return
        import webbrowser
        from . import discord_timeline as dt_mod
        vdir = self._discord_vault_dir()
        try:
            srv = getattr(self, "_discord_server", None)
            if srv is not None and os.path.normcase(srv.world_dir) != os.path.normcase(dt_mod.resolve_world_dir(wdir)):
                srv.stop()
                srv = None
            if srv is None:
                srv = dt_mod.DiscordTimelineServer(
                    wdir, cur_data, vault_backup_dir=vdir,
                    on_open_credits=lambda: self.root.after(0, self._open_credits_montage_studio),
                )
                self._discord_server = srv
            else:
                srv.data = cur_data
                srv.vault_backup_dir = vdir
                srv.on_open_credits = lambda: self.root.after(0, self._open_credits_montage_studio)
            url = srv.start()
            if appwindow.find_browser():
                appwindow.open_page(url)
            else:
                webbrowser.open(url)
            self._discord_refresh_summary()
            msg = f"Opened live Discord & Server Timeline ({url}) — 1-click Flashback/ReplayMod launch active!"
            if hasattr(self, "niche_status_var"):
                self.niche_status_var.set(msg)
            self.log(msg + "\n")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Could not build Discord Timeline: {exc}")

    def _open_credits_montage_studio(self) -> None:
        """Open the customizable End-Credits Discord Screenshot Montage Studio."""
        wdir = self._discord_world_dir()
        if not wdir:
            messagebox.showinfo(APP_NAME, "Load your library world first (Library tab -> Load this world).")
            return

        from . import credits_montage as cm_mod
        import time
        from tkinter import colorchooser, simpledialog

        existing = getattr(self, "_credits_studio_win", None)
        if existing is not None and existing.winfo_exists():
            try:
                existing.lift()
                existing.focus_force()
                if hasattr(existing, "_reload_from_disk"):
                    existing._reload_from_disk()
                return
            except tk.TclError:
                pass

        wname = os.path.basename(wdir) or "Main_world"
        doc = cm_mod.load_picks(wdir, world_name=wname)
        items: list[dict] = list(doc.get("items") or [])
        cfg: dict = dict(doc.get("settings") or cm_mod.default_settings(wname))
        # Auto-sync accurate No-Recording flags from loaded/cached server recordings
        _sync_data = getattr(self, "data", None) or getattr(getattr(self, "_discord_server", None), "data", None)
        if _sync_data is not None and cm_mod.refresh_picks_recording_status(wdir, items, _sync_data) > 0:
            cm_mod.save_picks(wdir, items, cfg)

        win = tk.Toplevel(self.root)
        self._credits_studio_win = win
        win.title(f"Discord Timeline Picker & End Credits Studio — {wname}")
        sw = max(1280, win.winfo_screenwidth())
        sh = max(800, win.winfo_screenheight())
        win_w = min(1480, sw - 40)
        win_h = min(900, sh - 70)
        win.geometry(f"{win_w}x{win_h}")
        win.minsize(1220, 720)
        try:
            self._apply_theme_to_toplevel(win)
        except Exception:
            pass

        # Chained songs list (loaded from cfg["songs"] or legacy cfg["song_path"])
        songs_chain: list[dict] = list(cfg.get("songs") or [])
        if not songs_chain and str(cfg.get("song_path") or "").strip():
            sp0 = str(cfg.get("song_path") or "").strip()
            songs_chain.append({
                "path": sp0,
                "title": os.path.splitext(os.path.basename(sp0))[0],
                "start_sec": float(cfg.get("song_start_sec") or 0.0),
                "duration_sec": 0.0,
            })

        # Top action & summary bar
        top = ttk.Frame(win, padding=(10, 8, 10, 2))
        top.pack(fill="x")
        summary_var = tk.StringVar(value="")
        ttk.Label(top, textvariable=summary_var, font=("Segoe UI", 10, "bold")).pack(side="left", fill="x", expand=True)
        ttk.Button(top, text="📸 Open Discord Timeline (Pick Visually)", command=self._discord_open_timeline).pack(side="right", padx=(6, 0))
        ttk.Button(top, text="↻ Reload Picks", command=lambda: reload_from_disk()).pack(side="right", padx=(6, 0))

        autofill_btn = ttk.Menubutton(top, text="⚡ Auto-Fill from Discord")
        autofill_menu = tk.Menu(autofill_btn, tearoff=False)
        autofill_btn["menu"] = autofill_menu
        autofill_btn.pack(side="right")

        # Interactive 2-Lane Visual Master Timeline (Slides track + Chained Songs track)
        tl_frm = ttk.LabelFrame(win, text="Master Timeline — Slides & Chained Songs (click any slide block to select & preview)", padding=(6, 3))
        tl_frm.pack(fill="x", padx=10, pady=(2, 4))
        tl_hover_var = tk.StringVar(value="Hover over any slide or song bar for exact timing · Click a slide block to jump straight to it.")
        ttk.Label(tl_frm, textvariable=tl_hover_var, foreground="gray", font=("Segoe UI", 8)).pack(anchor="w")
        tl_canvas = tk.Canvas(tl_frm, height=68, bg="#0d1118", highlightthickness=1, highlightbackground="#2a3448", cursor="hand2")
        tl_canvas.pack(fill="x", pady=(2, 1))
        tl_hitboxes: list[tuple[float, float, float, float, dict]] = []  # (x0, y0, x1, y1, info)

        # Main split: Left = item list + live slide preview, Right = customization controls
        paned = ttk.Panedwindow(win, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=10, pady=(2, 8))

        left = ttk.Frame(paned)
        right_outer = ttk.Frame(paned)
        paned.add(left, weight=3)
        paned.add(right_outer, weight=2)
        try:
            paned.pane(left, minsize=680)
            paned.pane(right_outer, minsize=450)
        except Exception:
            pass

        # Left top: Picked screenshots & cards Treeview (with inline row thumbnails!)
        list_frm = ttk.LabelFrame(left, text="Picked Screenshots & Section Cards (exact credits order)", padding=(6, 6))
        list_frm.pack(fill="both", expand=True)

        tv_style = ttk.Style(win)
        tv_style.configure("CreditsThumbs.Treeview", rowheight=36)

        cols = ("num", "layout", "rec", "day", "author", "caption", "comment")
        tree = ttk.Treeview(
            list_frm, columns=cols, show="tree headings", selectmode="extended",
            height=10, style="CreditsThumbs.Treeview",
        )
        tree.heading("#0", text="Preview")
        tree.column("#0", width=72, minwidth=64, stretch=False)
        for cid, hdr, w_col in (
            ("num", "#", 36),
            ("layout", "Slide / Layout", 118),
            ("rec", "Recording", 84),
            ("day", "Date", 82),
            ("author", "Author", 94),
            ("caption", "Caption / Title", 175),
            ("comment", "My Comment", 155),
        ):
            tree.heading(cid, text=hdr)
            tree.column(cid, width=w_col, stretch=(cid in ("caption", "comment")))
        is_dark_ui = bool(getattr(self, "dark_var", None) and self.dark_var.get())
        tree.tag_configure("same_batch", background="#22324d" if is_dark_ui else "#dceaff")
        ysb = ttk.Scrollbar(list_frm, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=ysb.set)
        tree.pack(side="left", fill="both", expand=True)
        ysb.pack(side="right", fill="y")

        thumb_cache: dict[str, object] = {}

        def _get_row_thumb(it: dict):
            try:
                from PIL import Image, ImageDraw, ImageOps, ImageTk
            except Exception:
                return ""
            kind = str(it.get("kind") or "image")
            if kind == "card":
                acc = str(it.get("accent") or "sec")
                key = f"__card_{acc}"
                if key not in thumb_cache:
                    if acc == "year":
                        bg_c, out_c = (46, 36, 14), (230, 180, 80)
                    elif acc == "norec":
                        bg_c, out_c = (42, 28, 12), (240, 173, 78)
                    else:
                        bg_c, out_c = (30, 38, 62), (114, 137, 218)
                    im = Image.new("RGB", (56, 30), bg_c)
                    dr = ImageDraw.Draw(im)
                    dr.rectangle([0, 0, 55, 29], outline=out_c, width=1)
                    if acc == "year":
                        dr.line([8, 10, 48, 10], fill=out_c, width=1)
                        dr.line([14, 20, 42, 20], fill=out_c, width=1)
                    else:
                        dr.line([12, 15, 44, 15], fill=(220, 228, 244), width=2)
                    thumb_cache[key] = ImageTk.PhotoImage(im)
                return thumb_cache[key]
            fp = cm_mod.resolve_item_image_path(wdir, it)
            if not fp:
                return ""
            if kind == "video":
                vkey = f"__vid_{fp}_{float(it.get('clip_start_sec') or 0.0):.1f}"
                if vkey not in thumb_cache:
                    poster = cm_mod.extract_video_poster(fp, float(it.get("clip_start_sec") or 0.0), world_dir=wdir)
                    bg = Image.new("RGB", (56, 30), (18, 24, 38))
                    if poster and os.path.isfile(poster):
                        try:
                            with Image.open(poster) as im:
                                im = ImageOps.exif_transpose(im).convert("RGB")
                                im.thumbnail((56, 30), Image.Resampling.BILINEAR)
                                bg.paste(im, ((56 - im.width) // 2, (30 - im.height) // 2))
                        except Exception:
                            pass
                    dr = ImageDraw.Draw(bg)
                    dr.rectangle([0, 0, 55, 29], outline=(163, 113, 247), width=1)
                    dr.polygon([(23, 8), (23, 22), (35, 15)], fill=(240, 245, 255))
                    thumb_cache[vkey] = ImageTk.PhotoImage(bg)
                return thumb_cache[vkey]
            if fp not in thumb_cache:
                try:
                    with Image.open(fp) as im:
                        im.seek(0)
                        im = ImageOps.exif_transpose(im).convert("RGB")
                        im.thumbnail((56, 30), Image.Resampling.BILINEAR)
                        bg = Image.new("RGB", (56, 30), (16, 19, 27))
                        ox = (56 - im.width) // 2
                        oy = (30 - im.height) // 2
                        bg.paste(im, (ox, oy))
                        thumb_cache[fp] = ImageTk.PhotoImage(bg)
                except Exception:
                    thumb_cache[fp] = ""
            return thumb_cache[fp]

        # Left list action buttons (Solo / Custom Batch Grouping / Reorder / Cards / Year Split)
        lbtn1 = ttk.Frame(left, padding=(0, 5, 0, 2))
        lbtn1.pack(fill="x")
        ttk.Button(lbtn1, text="★ Solo (Alone)", command=lambda: set_layout_solo()).pack(side="left", padx=(0, 3))
        ttk.Button(lbtn1, text="⊞ Group Together", command=lambda: group_selected_batch()).pack(side="left", padx=(0, 3))
        ttk.Button(lbtn1, text="↺ Auto-Grid", command=lambda: set_layout_auto_grid()).pack(side="left", padx=(0, 6))
        ttk.Button(lbtn1, text="▲", width=3, command=lambda: move_selected(-1)).pack(side="left", padx=(0, 2))
        ttk.Button(lbtn1, text="▼", width=3, command=lambda: move_selected(1)).pack(side="left", padx=(0, 6))
        ttk.Button(lbtn1, text="📅 Split 2025/2026", command=lambda: open_year_separator_dialog()).pack(side="left", padx=(0, 3))
        ttk.Button(lbtn1, text="+ Section Card…", command=lambda: add_section_card()).pack(side="left", padx=(0, 3))
        ttk.Button(lbtn1, text="+ Image…", command=lambda: add_local_images()).pack(side="left", padx=(0, 3))
        ttk.Button(lbtn1, text="+ Video…", command=lambda: add_local_videos()).pack(side="left", padx=(0, 3))
        ttk.Button(lbtn1, text="Trim Clip…", command=lambda: edit_video_trim()).pack(side="left", padx=(0, 3))
        ttk.Button(lbtn1, text="Edit Caption", command=lambda: edit_selected_caption()).pack(side="left", padx=(0, 3))
        ttk.Button(lbtn1, text="Remove", command=lambda: remove_selected()).pack(side="right", padx=(4, 0))
        ttk.Button(lbtn1, text="Clear All", command=lambda: clear_all()).pack(side="right")

        # Inline Comment & Per-Image Fit/Size Editor for the selected image or section card
        comm_frm = ttk.LabelFrame(left, text="Selected Image / Section — Comment & Framing Adjustment", padding=(6, 4))
        comm_frm.pack(fill="x", pady=(4, 0))
        comm_top = ttk.Frame(comm_frm)
        comm_top.pack(fill="x")
        comm_target_var = tk.StringVar(value="Select an image or section card above to write a comment or adjust fit…")
        ttk.Label(comm_top, textvariable=comm_target_var, foreground="gray").pack(side="left", fill="x", expand=True)
        item_fit_lbl_to_val = {lbl: val for val, lbl in cm_mod.ITEM_FIT_OPTIONS}
        item_fit_val_to_lbl = {val: lbl for val, lbl in cm_mod.ITEM_FIT_OPTIONS}
        item_frame_lbl_to_val = {lbl: val for val, lbl in cm_mod.ITEM_FRAME_OPTIONS}
        item_frame_val_to_lbl = {val: lbl for val, lbl in cm_mod.ITEM_FRAME_OPTIONS}
        v_item_fit = tk.StringVar(value=item_fit_val_to_lbl["auto"])
        v_item_scale = tk.StringVar(value="100%")
        v_item_frame = tk.StringVar(value=item_frame_val_to_lbl["auto"])
        ttk.Label(comm_top, text="Fit:").pack(side="left", padx=(6, 2))
        cb_item_fit = ttk.Combobox(comm_top, textvariable=v_item_fit, values=list(item_fit_lbl_to_val.keys()), state="readonly", width=11)
        cb_item_fit.pack(side="left", padx=(0, 5))
        ttk.Label(comm_top, text="Size:").pack(side="left", padx=(0, 2))
        cb_item_scale = ttk.Combobox(comm_top, textvariable=v_item_scale, values=["50%", "65%", "75%", "85%", "95%", "100%"], state="readonly", width=5)
        cb_item_scale.pack(side="left", padx=(0, 5))
        ttk.Label(comm_top, text="Frame:").pack(side="left", padx=(0, 2))
        cb_item_frame = ttk.Combobox(comm_top, textvariable=v_item_frame, values=list(item_frame_lbl_to_val.keys()), state="readonly", width=12)
        cb_item_frame.pack(side="left", padx=(0, 6))
        v_item_show_comm = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            comm_top, text="Show on video", variable=v_item_show_comm,
            command=lambda: apply_inline_comment(save_disk=True),
        ).pack(side="right", padx=(6, 4))
        ttk.Button(comm_top, text="Save Comment", command=lambda: apply_inline_comment(save_disk=True)).pack(side="right", padx=(4, 0))
        ttk.Button(comm_top, text="Clear", width=6, command=lambda: clear_inline_comment()).pack(side="right")
        comm_txt = tk.Text(comm_frm, height=2, wrap="word", font=("Segoe UI", 9))
        comm_txt.pack(fill="x", pady=(3, 0))
        active_comm_idx: list[int | None] = [None]

        # Left bottom: Live Slide Preview + Live Audio/Slide Playback Controls + Current Batch Contents
        prev_frm = ttk.LabelFrame(left, text="Live Slide Preview (pure phase-in / phase-out — no effects)", padding=(6, 4))
        prev_frm.pack(fill="x", pady=(4, 0))
        prev_hdr = ttk.Frame(prev_frm)
        prev_hdr.pack(fill="x")
        prev_lbl_var = tk.StringVar(value="Select an item above (or add screenshots) to preview its exact batch slide.")
        ttk.Label(prev_hdr, textvariable=prev_lbl_var, foreground="gray").pack(side="left", fill="x", expand=True)
        play_btn_var = tk.StringVar(value="▶ Play Live Preview")
        ttk.Button(prev_hdr, textvariable=play_btn_var, command=lambda: toggle_live_playback()).pack(side="right", padx=(6, 0))
        batch_contents_var = tk.StringVar(value="")
        ttk.Label(prev_frm, textvariable=batch_contents_var, font=("Segoe UI", 8, "bold"), foreground="#5885d8").pack(anchor="w")
        prev_img_lbl = ttk.Label(prev_frm, anchor="center")
        prev_img_lbl.pack(fill="x", pady=(3, 2))
        prev_photo_ref: list = [None]

        # Live Audio + Slide Playback state
        live_pb: dict = {
            "playing": False,
            "after_id": None,
            "start_wall": 0.0,
            "base_t": 0.0,
            "slides": [],
            "slide_imgs": {},
            "bg_img": None,
            "wav_path": "",
            "cur_t": -1.0,
            "est": None,
        }

        # Right pane: scrollable customization panel
        rcanvas = tk.Canvas(right_outer, highlightthickness=0)
        rsb = ttk.Scrollbar(right_outer, orient="vertical", command=rcanvas.yview)
        rinner = ttk.Frame(rcanvas, padding=(6, 2, 10, 8))
        rinner.bind("<Configure>", lambda _e: rcanvas.configure(scrollregion=rcanvas.bbox("all")))
        rwin_id = rcanvas.create_window((0, 0), window=rinner, anchor="nw")
        rcanvas.bind("<Configure>", lambda e: rcanvas.itemconfigure(rwin_id, width=e.width))
        rcanvas.configure(yscrollcommand=rsb.set)
        rcanvas.pack(side="left", fill="both", expand=True)
        rsb.pack(side="right", fill="y")

        # Settings Tk vars
        grid_lbl_to_val = {lbl: val for val, lbl in cm_mod.GRID_SIZE_OPTIONS}
        grid_val_to_lbl = {val: lbl for val, lbl in cm_mod.GRID_SIZE_OPTIONS}
        norec_lbl_to_val = {lbl: val for val, lbl in cm_mod.NOREC_MODE_OPTIONS}
        norec_val_to_lbl = {val: lbl for val, lbl in cm_mod.NOREC_MODE_OPTIONS}
        aspect_lbl_to_val = {lbl: val for val, lbl in cm_mod.ASPECT_MODE_OPTIONS}
        aspect_val_to_lbl = {val: lbl for val, lbl in cm_mod.ASPECT_MODE_OPTIONS}
        bg_lbl_to_val = {lbl: val for val, lbl in cm_mod.BG_STYLE_OPTIONS}
        bg_val_to_lbl = {val: lbl for val, lbl in cm_mod.BG_STYLE_OPTIONS}
        frame_lbl_to_val = {lbl: val for val, lbl in cm_mod.FRAME_STYLE_OPTIONS}
        frame_val_to_lbl = {val: lbl for val, lbl in cm_mod.FRAME_STYLE_OPTIONS}
        fthick_lbl_to_val = {lbl: val for val, lbl in cm_mod.FRAME_THICKNESS_OPTIONS}
        fthick_val_to_lbl = {val: lbl for val, lbl in cm_mod.FRAME_THICKNESS_OPTIONS}

        v_grid = tk.StringVar(value=grid_val_to_lbl.get(int(cfg.get("grid_size") or 4), grid_val_to_lbl[4]))
        v_grid_hold = tk.StringVar(value=str(cfg.get("grid_hold_sec", 6.5)))
        v_solo_hold = tk.StringVar(value=str(cfg.get("solo_hold_sec", 4.2)))
        v_fade = tk.StringVar(value=str(cfg.get("fade_sec", 0.8)))
        v_gap = tk.StringVar(value=str(cfg.get("gap_black_sec", 0.25)))
        v_aspect = tk.StringVar(value=aspect_val_to_lbl.get(str(cfg.get("aspect_mode") or "smart"), aspect_val_to_lbl["smart"]))
        v_bg = tk.StringVar(value=bg_val_to_lbl.get(str(cfg.get("bg_style") or "cinema"), bg_val_to_lbl["cinema"]))
        v_frame_style = tk.StringVar(value=frame_val_to_lbl.get(str(cfg.get("frame_style") or "subtle"), frame_val_to_lbl["subtle"]))
        v_frame_thick = tk.StringVar(value=fthick_val_to_lbl.get(int(cfg.get("frame_thickness") or 2), fthick_val_to_lbl[2]))
        v_frame_color = tk.StringVar(value=str(cfg.get("frame_color") or ""))

        v_norec_mode = tk.StringVar(value=norec_val_to_lbl.get(str(cfg.get("norec_mode") or "minimal"), norec_val_to_lbl["minimal"]))
        v_norec_lbl = tk.StringVar(value=str(cfg.get("norec_label", "No recording")))
        v_group_norec = tk.BooleanVar(value=bool(cfg.get("group_norec_section", False)))

        v_show_meta = tk.BooleanVar(value=bool(cfg.get("show_date_author", True)))
        v_show_cap = tk.BooleanVar(value=bool(cfg.get("show_caption", True)))
        v_show_comm = tk.BooleanVar(value=bool(cfg.get("show_comments", True)))
        v_show_cnt = tk.BooleanVar(value=bool(cfg.get("show_slide_counter", False)))
        v_header = tk.StringVar(value=str(cfg.get("credits_header", "")))
        v_intro_en = tk.BooleanVar(value=bool(cfg.get("intro_enabled", True)))
        v_outro_en = tk.BooleanVar(value=bool(cfg.get("outro_enabled", True)))
        v_intro_t = tk.StringVar(value=str(cfg.get("intro_title", f"{wname} — Server Scrapbook")))
        v_intro_sub = tk.StringVar(value=str(cfg.get("intro_subtitle", "Memories & Screenshots from Discord")))
        v_outro_t = tk.StringVar(value=str(cfg.get("outro_title", "Thanks for Playing")))

        v_xfade = tk.StringVar(value=str(cfg.get("song_crossfade_sec", 2.5)))
        v_fit_song = tk.BooleanVar(value=bool(cfg.get("fit_to_song", False)))
        v_norm_aud = tk.BooleanVar(value=bool(cfg.get("normalize_audio", True)))
        v_use_cache = tk.BooleanVar(value=bool(cfg.get("use_slide_cache", True)))
        preview_override_id: list[str | None] = [None]  # "__intro__" or "__outro__" when previewing them directly

        res_str = "2560x1440 (1440p)" if int(cfg.get("height") or 1080) >= 1440 else "1920x1080 (1080p)"
        v_res = tk.StringVar(value=res_str)
        v_fps = tk.StringVar(value=str(int(cfg.get("fps") or 30)))
        default_out = os.path.join(
            os.path.expanduser("~"), "Videos", "2025 Montage Clips",
            f"End Credits - {wname} Discord Scrapbook.mp4",
        )
        v_out = tk.StringVar(value=default_out)

        # Section 1: Batch Layout & Phase Timing
        s1 = ttk.LabelFrame(rinner, text="1. Batch Grid & Phase-In / Phase-Out Timing", padding=(8, 6))
        s1.pack(fill="x", pady=(0, 6))
        r1a = ttk.Frame(s1); r1a.pack(fill="x", pady=2)
        ttk.Label(r1a, text="Grid Batch:").pack(side="left")
        cb_grid = ttk.Combobox(r1a, textvariable=v_grid, values=list(grid_lbl_to_val.keys()), state="readonly", width=26)
        cb_grid.pack(side="right", fill="x", expand=True, padx=(6, 0))

        r1b = ttk.Frame(s1); r1b.pack(fill="x", pady=2)
        ttk.Label(r1b, text="Grid Hold (s):").pack(side="left")
        ttk.Entry(r1b, textvariable=v_grid_hold, width=6).pack(side="left", padx=(4, 10))
        ttk.Label(r1b, text="Solo Hold (s):").pack(side="left")
        ttk.Entry(r1b, textvariable=v_solo_hold, width=6).pack(side="left", padx=(4, 0))

        r1c = ttk.Frame(s1); r1c.pack(fill="x", pady=2)
        ttk.Label(r1c, text="Fade In/Out (s):").pack(side="left")
        ttk.Entry(r1c, textvariable=v_fade, width=6).pack(side="left", padx=(4, 10))
        ttk.Label(r1c, text="Dark Gap (s):").pack(side="left")
        ttk.Entry(r1c, textvariable=v_gap, width=6).pack(side="left", padx=(4, 0))

        r1d = ttk.Frame(s1); r1d.pack(fill="x", pady=2)
        ttk.Label(r1d, text="Framing:").pack(side="left")
        cb_aspect = ttk.Combobox(r1d, textvariable=v_aspect, values=list(aspect_lbl_to_val.keys()), state="readonly", width=26)
        cb_aspect.pack(side="right", fill="x", expand=True, padx=(6, 0))

        r1e = ttk.Frame(s1); r1e.pack(fill="x", pady=2)
        ttk.Label(r1e, text="Background:").pack(side="left")
        cb_bg = ttk.Combobox(r1e, textvariable=v_bg, values=list(bg_lbl_to_val.keys()), state="readonly", width=26)
        cb_bg.pack(side="right", fill="x", expand=True, padx=(6, 0))

        r1f = ttk.Frame(s1); r1f.pack(fill="x", pady=2)
        ttk.Label(r1f, text="Frame Style:").pack(side="left")
        cb_frame = ttk.Combobox(r1f, textvariable=v_frame_style, values=list(frame_lbl_to_val.keys()), state="readonly", width=26)
        cb_frame.pack(side="right", fill="x", expand=True, padx=(6, 0))

        r1g = ttk.Frame(s1); r1g.pack(fill="x", pady=2)
        ttk.Label(r1g, text="Border:").pack(side="left")
        cb_fthick = ttk.Combobox(r1g, textvariable=v_frame_thick, values=list(fthick_lbl_to_val.keys()), state="readonly", width=9)
        cb_fthick.pack(side="left", padx=(6, 10))
        ttk.Label(r1g, text="Color:").pack(side="left")
        btn_fcol = tk.Button(r1g, text="Auto", width=9, relief="solid", bd=1)
        btn_fcol.pack(side="left", padx=(4, 4))
        def _sync_frame_color_btn():
            hx = v_frame_color.get().strip()
            if hx.startswith("#") and len(hx) == 7:
                try:
                    fg = "#ffffff" if int(hx[1:3], 16) < 128 else "#111111"
                    btn_fcol.configure(bg=hx, activebackground=hx, fg=fg, text=hx)
                    return
                except Exception:
                    pass
            btn_fcol.configure(bg="#2b3242", activebackground="#394358", fg="#dce4f2", text="Auto")
        def _pick_frame_color():
            res = colorchooser.askcolor(color=v_frame_color.get().strip() or "#d4af6a", title="Choose Frame Color", parent=win)
            if res and res[1]:
                v_frame_color.set(res[1])
                _sync_frame_color_btn()
                save_now()
                refresh_summary_and_preview()
        def _reset_frame_color():
            v_frame_color.set("")
            _sync_frame_color_btn()
            save_now()
            refresh_summary_and_preview()
        btn_fcol.configure(command=_pick_frame_color)
        _sync_frame_color_btn()
        ttk.Button(r1g, text="↺ Auto", width=7, command=_reset_frame_color).pack(side="left")

        # Section 2: No-Recording Display
        s2 = ttk.LabelFrame(rinner, text="2. No-Recording Indicator", padding=(8, 6))
        s2.pack(fill="x", pady=(0, 6))
        r2a = ttk.Frame(s2); r2a.pack(fill="x", pady=2)
        ttk.Label(r2a, text="Display:").pack(side="left")
        cb_norec = ttk.Combobox(r2a, textvariable=v_norec_mode, values=list(norec_lbl_to_val.keys()), state="readonly", width=26)
        cb_norec.pack(side="right", fill="x", expand=True, padx=(6, 0))

        r2b = ttk.Frame(s2); r2b.pack(fill="x", pady=2)
        ttk.Label(r2b, text="Label Text:").pack(side="left")
        cb_norec_lbl = ttk.Combobox(r2b, textvariable=v_norec_lbl, values=list(cm_mod.NOREC_LABEL_PRESETS), width=22)
        cb_norec_lbl.pack(side="right", fill="x", expand=True, padx=(6, 0))

        ttk.Checkbutton(
            s2, text="Auto-group No-Recording shots into their own opening section",
            variable=v_group_norec, command=lambda: refresh_summary_and_preview(),
        ).pack(anchor="w", pady=(3, 0))

        # Section 3: Captions & Credits Cards (Intro / Outro / Year Separator Designer)
        s3 = ttk.LabelFrame(rinner, text="3. Labels, Intro / Outro & Year Cards", padding=(8, 6))
        s3.pack(fill="x", pady=(0, 6))
        r3a = ttk.Frame(s3); r3a.pack(fill="x", pady=1)
        ttk.Checkbutton(r3a, text="Date & Author", variable=v_show_meta, command=lambda: refresh_summary_and_preview()).pack(side="left", padx=(0, 6))
        ttk.Checkbutton(r3a, text="Caption", variable=v_show_cap, command=lambda: refresh_summary_and_preview()).pack(side="left", padx=(0, 6))
        ttk.Checkbutton(r3a, text="My Comments", variable=v_show_comm, command=lambda: refresh_summary_and_preview()).pack(side="left", padx=(0, 6))
        ttk.Checkbutton(r3a, text="Slide #", variable=v_show_cnt, command=lambda: refresh_summary_and_preview()).pack(side="left")

        r3_en = ttk.Frame(s3); r3_en.pack(fill="x", pady=(3, 2))
        ttk.Checkbutton(r3_en, text="Include Intro", variable=v_intro_en, command=lambda: (save_now(), refresh_summary_and_preview())).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(r3_en, text="Include Outro", variable=v_outro_en, command=lambda: (save_now(), refresh_summary_and_preview())).pack(side="left")

        r3_btn = ttk.Frame(s3); r3_btn.pack(fill="x", pady=(2, 4))
        ttk.Button(r3_btn, text="👁 Preview Intro", command=lambda: preview_special_card("__intro__")).pack(side="left", padx=(0, 4))
        ttk.Button(r3_btn, text="👁 Preview Outro", command=lambda: preview_special_card("__outro__")).pack(side="left", padx=(0, 4))
        ttk.Button(r3_btn, text="🎨 Customize Intro / Outro…", command=lambda: open_card_designer("intro")).pack(side="right")

        for lbl_t, var_t in (
            ("Header:", v_header),
            ("Intro Title:", v_intro_t),
            ("Intro Sub:", v_intro_sub),
            ("Outro Title:", v_outro_t),
        ):
            rr = ttk.Frame(s3); rr.pack(fill="x", pady=2)
            ttk.Label(rr, text=lbl_t, width=10).pack(side="left")
            ttk.Entry(rr, textvariable=var_t).pack(side="right", fill="x", expand=True)

        ttk.Label(s3, text="Outro Credits Lines (players / thanks, one per line):").pack(anchor="w", pady=(4, 1))
        outro_txt = tk.Text(s3, height=3, wrap="word", font=("Segoe UI", 9))
        outro_txt.pack(fill="x")
        if cfg.get("outro_lines"):
            outro_txt.insert("1.0", str(cfg.get("outro_lines")))

        # Section 4: Chained Music Playlist & Export
        s4 = ttk.LabelFrame(rinner, text="4. Chained Music Playlist & Output MP4", padding=(8, 6))
        s4.pack(fill="x", pady=(0, 6))
        song_tree = ttk.Treeview(s4, columns=("num", "title", "span"), show="headings", height=4, selectmode="browse")
        song_tree.heading("num", text="#"); song_tree.column("num", width=28, stretch=False)
        song_tree.heading("title", text="Chained Song"); song_tree.column("title", width=200, stretch=True)
        song_tree.heading("span", text="Plays @"); song_tree.column("span", width=110, stretch=False)
        song_tree.pack(fill="x", pady=(0, 4))

        r4a = ttk.Frame(s4); r4a.pack(fill="x", pady=2)
        ttk.Button(r4a, text="+ Library…", command=lambda: pick_library_song()).pack(side="left", padx=(0, 3))
        ttk.Button(r4a, text="+ File…", command=lambda: pick_song_file()).pack(side="left", padx=(0, 3))
        ttk.Button(r4a, text="▲", width=3, command=lambda: move_song(-1)).pack(side="left", padx=(0, 2))
        ttk.Button(r4a, text="▼", width=3, command=lambda: move_song(1)).pack(side="left", padx=(0, 3))
        ttk.Button(r4a, text="Trim…", width=6, command=lambda: edit_song_trim()).pack(side="left", padx=(0, 3))
        ttk.Button(r4a, text="Remove", command=lambda: remove_song()).pack(side="right")

        r4b = ttk.Frame(s4); r4b.pack(fill="x", pady=2)
        ttk.Label(r4b, text="Crossfade (s):").pack(side="left")
        ttk.Entry(r4b, textvariable=v_xfade, width=4).pack(side="left", padx=(4, 8))
        ttk.Checkbutton(r4b, text="Fit to Music", variable=v_fit_song, command=lambda: refresh_summary_and_preview()).pack(side="left", padx=(0, 8))
        ttk.Checkbutton(r4b, text="-14 LUFS", variable=v_norm_aud).pack(side="left")

        r4c = ttk.Frame(s4); r4c.pack(fill="x", pady=2)
        ttk.Label(r4c, text="Res:").pack(side="left")
        ttk.Combobox(r4c, textvariable=v_res, values=["1920x1080 (1080p)", "2560x1440 (1440p)"], state="readonly", width=18).pack(side="left", padx=(4, 10))
        ttk.Label(r4c, text="FPS:").pack(side="left")
        ttk.Combobox(r4c, textvariable=v_fps, values=["30", "60"], state="readonly", width=5).pack(side="left", padx=(4, 0))

        r4_cache = ttk.Frame(s4); r4_cache.pack(fill="x", pady=2)
        ttk.Checkbutton(
            r4_cache, text="⚡ Smart Slide Cache (only re-render edited slides)",
            variable=v_use_cache, command=lambda: save_now(),
        ).pack(side="left")
        ttk.Button(
            r4_cache, text="Clear Cache", width=11,
            command=lambda: messagebox.showinfo(APP_NAME, f"Cleared {cm_mod.clear_slide_cache(wdir)} cached slide segment(s).", parent=win),
        ).pack(side="right")

        r4d = ttk.Frame(s4); r4d.pack(fill="x", pady=2)
        ttk.Entry(r4d, textvariable=v_out).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(r4d, text="Save As…", width=9, command=lambda: pick_output_mp4()).pack(side="left")

        # Bottom render bar
        bot = ttk.Frame(win, padding=(10, 4, 10, 10))
        bot.pack(fill="x")
        ttk.Button(bot, text="💾 Save Picks & Settings", command=lambda: save_now(toast=True)).pack(side="left")
        ttk.Button(bot, text="↻ Refresh Preview", command=lambda: refresh_summary_and_preview()).pack(side="left", padx=(6, 0))
        ttk.Button(bot, text="+ Add to Master Plan Outro", command=lambda: add_to_master_plan()).pack(side="right", padx=(6, 0))
        ttk.Button(bot, text="🎬 Render Full MP4", command=lambda: start_render()).pack(side="right", padx=(6, 0))
        ttk.Button(bot, text="✂ Export Part / Range…", command=lambda: open_partial_export_dialog()).pack(side="right")

        def collect_settings() -> dict:
            def _flt(var, fallback):
                try:
                    return float(var.get().strip())
                except Exception:
                    return fallback
            is_1440 = "1440" in v_res.get()
            return {
                **cfg,
                "grid_size": grid_lbl_to_val.get(v_grid.get(), 4),
                "grid_hold_sec": max(0.8, _flt(v_grid_hold, 6.5)),
                "solo_hold_sec": max(0.8, _flt(v_solo_hold, 4.2)),
                "fade_sec": max(0.1, min(2.5, _flt(v_fade, 0.8))),
                "gap_black_sec": max(0.0, min(2.0, _flt(v_gap, 0.25))),
                "aspect_mode": aspect_lbl_to_val.get(v_aspect.get(), "fit"),
                "bg_style": bg_lbl_to_val.get(v_bg.get(), "cinema"),
                "frame_style": frame_lbl_to_val.get(v_frame_style.get(), "subtle"),
                "frame_thickness": fthick_lbl_to_val.get(v_frame_thick.get(), 2),
                "frame_color": v_frame_color.get().strip(),
                "norec_mode": norec_lbl_to_val.get(v_norec_mode.get(), "minimal"),
                "norec_label": v_norec_lbl.get().strip() or "No recording",
                "group_norec_section": bool(v_group_norec.get()),
                "show_date_author": bool(v_show_meta.get()),
                "show_caption": bool(v_show_cap.get()),
                "show_comments": bool(v_show_comm.get()),
                "show_slide_counter": bool(v_show_cnt.get()),
                "credits_header": v_header.get().strip(),
                "intro_enabled": bool(v_intro_en.get()),
                "intro_title": v_intro_t.get().strip(),
                "intro_subtitle": v_intro_sub.get().strip(),
                "outro_enabled": bool(v_outro_en.get()),
                "outro_title": v_outro_t.get().strip(),
                "outro_lines": outro_txt.get("1.0", "end").strip(),
                "songs": [dict(x) for x in songs_chain],
                "song_path": str(songs_chain[0]["path"]) if songs_chain else "",
                "song_start_sec": float(songs_chain[0].get("start_sec") or 0.0) if songs_chain else 0.0,
                "song_crossfade_sec": max(0.0, min(8.0, _flt(v_xfade, 2.5))),
                "fit_to_song": bool(v_fit_song.get()),
                "normalize_audio": bool(v_norm_aud.get()),
                "use_slide_cache": bool(v_use_cache.get()),
                "width": 2560 if is_1440 else 1920,
                "height": 1440 if is_1440 else 1080,
                "fps": 60 if v_fps.get().strip() == "60" else 30,
            }

        def save_now(toast: bool = False) -> None:
            cm_mod.save_picks(wdir, items, collect_settings())
            if toast:
                messagebox.showinfo(APP_NAME, f"Saved {len(items)} End Credits pick(s) & settings!", parent=win)

        def rebuild_tree(keep_indices: list[int] | None = None) -> None:
            tree.delete(*tree.get_children())
            gs = grid_lbl_to_val.get(v_grid.get(), 4)
            # Map each item id -> its exact planned slide & slot so every 4-Grid shows what is in it!
            cur_plan = cm_mod.plan_slides(items, collect_settings())
            item_slot_map: dict[str, tuple[int, int, int, str]] = {}  # id -> (slide_num, slot_1based, slot_total, stype)
            for sl in cur_plan:
                sl_its = sl.get("items") or []
                for s_pos, sit in enumerate(sl_its, 1):
                    sid = str(sit.get("id") or "")
                    if sid:
                        item_slot_map[sid] = (int(sl["index"]), s_pos, len(sl_its), str(sl["type"]))

            # Count members per custom batch_id so we can label "⊞ Batch #1 (3)" clearly
            batch_order: dict[str, int] = {}
            batch_counts: dict[str, int] = {}
            for x in items:
                bid = str(x.get("batch_id") or "").strip()
                if bid and x.get("layout", "grid") != "solo" and x.get("kind", "image") == "image":
                    if bid not in batch_order:
                        batch_order[bid] = len(batch_order) + 1
                    batch_counts[bid] = batch_counts.get(bid, 0) + 1
            for idx, it in enumerate(items):
                kind = str(it.get("kind") or "image")
                raw_c = str(it.get("comment") or "").strip().replace("\n", " ")
                if raw_c and not bool(it.get("show_comment_on_video", True)):
                    comm_s = f"[Note] {raw_c}"
                else:
                    comm_s = raw_c
                slot_info = item_slot_map.get(str(it.get("id") or ""))
                if kind == "card":
                    sl_num = next((int(sl["index"]) for sl in cur_plan if sl["type"] == "card" and ((it.get("id") and sl.get("id") == it.get("id")) or sl.get("title") == it.get("title"))), 0)
                    s_sfx = f" (S{sl_num})" if sl_num else ""
                    lay = f"📅 Year Split{s_sfx}" if it.get("accent") == "year" else f"Section Card{s_sfx}"
                    rec_s = "Chapter" if it.get("accent") == "year" else "—"
                    day_s = str(it.get("year") or "")
                    auth_s = ""
                    cap_s = str(it.get("title") or "Section") + (f" — {it.get('subtitle')}" if it.get("subtitle") else "")
                elif kind == "video":
                    vd = float(it.get("clip_duration_sec") or 8.0)
                    s_tag = f" (S{slot_info[0]})" if slot_info else ""
                    lay = f"🎬 Video {vd:.1f}s{s_tag}"
                    rec_s = "🎬 Recorded" if it.get("has_rec") else "🩹 No Rec"
                    day_s = str(it.get("day") or "")
                    auth_s = str(it.get("author") or "")
                    cap_s = str(it.get("caption") or os.path.basename(str(it.get("file") or it.get("abs_path") or "")))
                else:
                    bid = str(it.get("batch_id") or "").strip()
                    if it.get("layout") == "solo":
                        lay = f"★ Solo (S{slot_info[0]})" if slot_info else "★ Solo"
                    elif bid and bid in batch_order:
                        s_tag = f" [{slot_info[1]}/{slot_info[2]}]" if slot_info else f" ({batch_counts[bid]})"
                        lay = f"⊞ Batch #{batch_order[bid]}{s_tag}"
                    elif gs == 1:
                        lay = "Grid (1-up)"
                    else:
                        s_tag = f" · S{slot_info[0]} [{slot_info[1]}/{slot_info[2]}]" if slot_info else ""
                        lay = f"{gs}-Grid{s_tag}"
                    rec_s = "🎬 Recorded" if it.get("has_rec") else "🩹 No Rec"
                    day_s = str(it.get("day") or "")
                    auth_s = str(it.get("author") or "")
                    cap_s = str(it.get("caption") or os.path.basename(str(it.get("file") or it.get("abs_path") or "")))
                th = _get_row_thumb(it)
                kw = {"image": th} if th else {}
                tree.insert("", "end", iid=str(idx), text="", values=(f"#{idx + 1}", lay, rec_s, day_s, auth_s, cap_s, comm_s), **kw)
            if keep_indices:
                valid = [str(i) for i in keep_indices if 0 <= i < len(items)]
                if valid:
                    tree.selection_set(valid)
                    tree.see(valid[0])
            load_inline_comment()
            refresh_summary_and_preview()

        def load_inline_comment() -> None:
            idxs = selected_indices()
            if not idxs or idxs[0] >= len(items):
                active_comm_idx[0] = None
                comm_target_var.set("Select an image or section card above to write a comment…")
                comm_txt.delete("1.0", "end")
                return
            i = idxs[0]
            active_comm_idx[0] = i
            it = items[i]
            lbl = (
                f"Section Card #{i + 1}: {it.get('title') or 'Untitled'}"
                if it.get("kind") == "card"
                else f"Image #{i + 1}: {it.get('day') or ''} · {it.get('author') or 'Discord'}"
            )
            comm_target_var.set(f"{lbl}  (Ctrl+Enter to save)")
            v_item_show_comm.set(bool(it.get("show_comment_on_video", True)))
            v_item_fit.set(item_fit_val_to_lbl.get(str(it.get("fit_mode") or "auto"), item_fit_val_to_lbl["auto"]))
            v_item_scale.set(f"{int(it.get('scale_pct') or 100)}%")
            v_item_frame.set(item_frame_val_to_lbl.get(str(it.get("frame_style") or "auto"), item_frame_val_to_lbl["auto"]))
            comm_txt.delete("1.0", "end")
            if it.get("comment"):
                comm_txt.insert("1.0", str(it.get("comment")))

        def apply_item_fit_scale(*_a) -> None:
            idxs = selected_indices()
            if not idxs:
                return
            f_val = item_fit_lbl_to_val.get(v_item_fit.get(), "auto")
            fr_val = item_frame_lbl_to_val.get(v_item_frame.get(), "auto")
            try:
                sc_val = max(40, min(100, int(v_item_scale.get().replace("%", "").strip() or 100)))
            except ValueError:
                sc_val = 100
            changed = False
            for i in idxs:
                if items[i].get("kind", "image") == "image":
                    items[i]["fit_mode"] = f_val
                    items[i]["scale_pct"] = sc_val
                    items[i]["frame_style"] = fr_val
                    changed = True
            if changed:
                save_now()
                refresh_summary_and_preview()

        def apply_inline_comment(save_disk: bool = True) -> None:
            i = active_comm_idx[0]
            if i is None or not (0 <= i < len(items)):
                return
            new_c = comm_txt.get("1.0", "end").strip()
            new_show = bool(v_item_show_comm.get())
            changed = (str(items[i].get("comment") or "").strip() != new_c) or (
                bool(items[i].get("show_comment_on_video", True)) != new_show
            )
            items[i]["comment"] = new_c
            items[i]["show_comment_on_video"] = new_show
            if changed:
                # Update just that row's My Comment column cleanly without resetting selection
                vals = list(tree.item(str(i), "values"))
                if len(vals) >= 7:
                    vals[6] = (f"[Note] {new_c}" if (new_c and not new_show) else new_c).replace("\n", " ")
                    tree.item(str(i), values=vals)
                if save_disk:
                    save_now()
                refresh_summary_and_preview()

        def clear_inline_comment() -> None:
            comm_txt.delete("1.0", "end")
            apply_inline_comment(save_disk=True)

        def on_tree_select(_e=None) -> None:
            # Auto-save any typed comment for the previously active row before switching
            preview_override_id[0] = None
            apply_inline_comment(save_disk=True)
            load_inline_comment()
            refresh_summary_and_preview()

        def preview_special_card(card_id: str) -> None:
            preview_override_id[0] = card_id
            refresh_summary_and_preview()

        def _fmt_mmss_local(sec_f: float) -> str:
            s_i = max(0, int(round(sec_f)))
            return f"{s_i // 60}:{s_i % 60:02d}"

        def rebuild_song_tree(est: dict) -> None:
            sel_s = song_tree.selection()
            sel_idx = int(sel_s[0]) if (sel_s and str(sel_s[0]).isdigit()) else -1
            song_tree.delete(*song_tree.get_children())
            spans = est.get("song_spans") or []
            for idx_s, tr in enumerate(songs_chain):
                title = str(tr.get("title") or os.path.basename(str(tr.get("path") or "")))
                if idx_s < len(spans):
                    sp = spans[idx_s]
                    span_s = f"{_fmt_mmss_local(sp['timeline_start'])}–{_fmt_mmss_local(sp['timeline_end'])}"
                else:
                    span_s = "missing file"
                st_s = float(tr.get("start_sec") or 0.0)
                if st_s > 0.5:
                    title += f" (@{_fmt_mmss_local(st_s)})"
                song_tree.insert("", "end", iid=str(idx_s), values=(f"#{idx_s + 1}", title, span_s))
            if 0 <= sel_idx < len(songs_chain):
                song_tree.selection_set(str(sel_idx))

        def draw_master_timeline(est: dict, active_slide_idx: int) -> None:
            tl_canvas.delete("all")
            tl_hitboxes.clear()
            cw = max(320, tl_canvas.winfo_width() or 1100)
            ch = max(64, tl_canvas.winfo_height() or 68)
            slides = est.get("slides") or []
            song_spans = est.get("song_spans") or []
            vid_tot = float(est.get("total_sec") or 0.0)
            mus_tot = float(est.get("music_sec") or 0.0)
            max_t = max(1.0, vid_tot, mus_tot)
            pad_l, pad_r = 52, 10
            avail_w = max(100, cw - pad_l - pad_r)

            # Lane labels
            tl_canvas.create_text(pad_l - 6, 18, text="SLIDES", anchor="e", fill="#8ea1c0", font=("Segoe UI", 7, "bold"))
            tl_canvas.create_text(pad_l - 6, 49, text="MUSIC", anchor="e", fill="#76d69a", font=("Segoe UI", 7, "bold"))
            tl_canvas.create_line(pad_l, 34, cw - pad_r, 34, fill="#1f2838")

            # Lane 1: Slides
            for sl in slides:
                x0 = pad_l + (float(sl["start_sec"]) / max_t) * avail_w
                x1 = max(x0 + 3, pad_l + (float(sl["end_sec"]) / max_t) * avail_w)
                stype = sl["type"]
                sl_items = sl.get("items") or []
                has_nr = any(not x.get("has_rec", True) for x in sl_items)
                if stype == "card":
                    acc_c = str(sl.get("accent") or "")
                    if acc_c == "year":
                        fill = "#b38226"
                        short = str(sl.get("year") or sl.get("title") or "Year")[:8]
                    elif acc_c == "norec":
                        fill = "#8c5b1a"
                        short = (sl.get("title") or "No-Rec")[:12]
                    elif acc_c == "intro":
                        fill = "#4f5fd1"
                        short = "Intro"
                    elif acc_c == "outro":
                        fill = "#4f5fd1"
                        short = "Outro"
                    else:
                        fill = "#3e4c7a"
                        short = (sl.get("title") or "Card")[:14]
                elif stype == "video":
                    fill = "#7c3aed"
                    short = "▶ Clip"
                elif stype == "solo":
                    fill = "#c97e1c"
                    short = "★ Solo"
                elif sl.get("custom_batch"):
                    fill = "#1f7a7a"
                    short = f"⊞ {len(sl_items)}-up"
                else:
                    fill = "#2d5ca8"
                    short = f"{len(sl_items)}-up"
                is_act = (sl["index"] == active_slide_idx)
                out_c = "#ffffff" if is_act else ("#f0ad4e" if has_nr else "#0d1118")
                tl_canvas.create_rectangle(x0, 5, x1 - 1, 31, fill=fill, outline=out_c, width=(2 if is_act else 1))
                if (x1 - x0) >= 34:
                    tl_canvas.create_text((x0 + x1) / 2, 18, text=short, fill="#f2f6ff", font=("Segoe UI", 7, "bold"))
                tl_hitboxes.append((x0, 5, x1, 31, {"kind": "slide", "slide": sl}))

            # Lane 2: Chained Songs
            song_cols = ("#256e4b", "#24597a", "#5f3e82", "#7a4d24")
            if not song_spans:
                tl_canvas.create_text(pad_l + 8, 49, text="No music chained yet — click '+ Library…' in Section 4 to chain songs!", anchor="w", fill="#66748c", font=("Segoe UI", 8))
            else:
                for idx_s, sp in enumerate(song_spans):
                    x0 = pad_l + (float(sp["timeline_start"]) / max_t) * avail_w
                    x1 = max(x0 + 4, pad_l + (float(sp["timeline_end"]) / max_t) * avail_w)
                    fill = song_cols[idx_s % len(song_cols)]
                    tl_canvas.create_rectangle(x0, 38, x1 - 1, 62, fill=fill, outline="#0d1118", width=1)
                    if (x1 - x0) >= 48:
                        lbl_s = f"♪ {sp['title']}"
                        max_ch = max(4, int((x1 - x0) / 6.5))
                        if len(lbl_s) > max_ch:
                            lbl_s = lbl_s[:max_ch - 1] + "…"
                        tl_canvas.create_text(x0 + 6, 50, text=lbl_s, anchor="w", fill="#e9fff2", font=("Segoe UI", 8, "bold"))
                    tl_hitboxes.append((x0, 38, x1, 62, {"kind": "song", "index": idx_s, "song": sp}))

            # Video end marker line if music extends beyond slides (or vice versa)
            if vid_tot > 0 and mus_tot > 0 and abs(vid_tot - mus_tot) > 1.5:
                vx = pad_l + (vid_tot / max_t) * avail_w
                tl_canvas.create_line(vx, 3, vx, 65, fill="#ff7070", dash=(3, 2), width=1.5)

            # Live red playhead indicator during Live Audio + Slide Playback Preview!
            if live_pb.get("playing") and float(live_pb.get("cur_t", -1.0)) >= 0.0:
                px = pad_l + (min(max_t, float(live_pb["cur_t"])) / max_t) * avail_w
                tl_canvas.create_line(px, 2, px, 66, fill="#ff4455", width=2.5, tags="playhead")

        def on_tl_motion(ev) -> None:
            for x0, y0, x1, y1, info in tl_hitboxes:
                if x0 <= ev.x <= x1 and y0 <= ev.y <= y1:
                    if info["kind"] == "slide":
                        sl = info["slide"]
                        t_rng = f"{_fmt_mmss_local(sl['start_sec'])}–{_fmt_mmss_local(sl['end_sec'])}"
                        if sl["type"] == "card":
                            tl_hover_var.set(f"Slide #{sl['index']} (Section Card) · {t_rng} ({sl['duration_sec']:.1f}s) · {sl.get('title') or ''}")
                        else:
                            cnt = len(sl.get("items") or [])
                            nr = sum(1 for x in (sl.get("items") or []) if not x.get("has_rec", True))
                            tag = "★ Solo Highlight" if sl["type"] == "solo" else (f"⊞ Custom Batch ({cnt})" if sl.get("custom_batch") else f"{cnt}-up Auto Grid")
                            tl_hover_var.set(f"Slide #{sl['index']} ({tag}) · {t_rng} ({sl['duration_sec']:.1f}s) · {nr} No-Rec")
                    else:
                        sp = info["song"]
                        tl_hover_var.set(
                            f"Song #{info['index'] + 1}: {sp['title']} · {_fmt_mmss_local(sp['timeline_start'])}–{_fmt_mmss_local(sp['timeline_end'])} "
                            f"(length {_fmt_mmss_local(sp['play_sec'])}, crossfade in {sp['overlap_in']:.1f}s)"
                        )
                    return

        def on_tl_click(ev) -> None:
            for x0, y0, x1, y1, info in tl_hitboxes:
                if x0 <= ev.x <= x1 and y0 <= ev.y <= y1:
                    if info["kind"] == "slide":
                        sl = info["slide"]
                        match_iids = []
                        if sl["type"] == "card":
                            for idx_i, it in enumerate(items):
                                if it.get("kind") == "card" and ((sl.get("id") and it.get("id") == sl.get("id")) or it.get("title") == sl.get("title")):
                                    match_iids.append(str(idx_i))
                                    break
                        else:
                            sl_ids = {x.get("id") for x in (sl.get("items") or [])}
                            for idx_i, it in enumerate(items):
                                if it.get("id") in sl_ids:
                                    match_iids.append(str(idx_i))
                        if match_iids:
                            preview_override_id[0] = None
                            tree.selection_set(match_iids)
                            tree.see(match_iids[0])
                            on_tree_select()
                        else:
                            # Auto-generated Intro/Outro/No-Rec card: preview directly!
                            preview_override_id[0] = str(sl.get("id") or "")
                            refresh_summary_and_preview()
                    elif info["kind"] == "song":
                        song_tree.selection_set(str(info["index"]))
                        song_tree.see(str(info["index"]))
                    return

        def refresh_summary_and_preview(*_args) -> None:
            cur_s = collect_settings()
            est = cm_mod.estimate_summary(items, cur_s)
            tot = int(round(est["total_sec"]))
            mm, ss = divmod(tot, 60)
            mus_s = f" | Music: {_fmt_mmss_local(est['music_sec'])} ({len(est['song_spans'])} song{'s' if len(est['song_spans'])!=1 else ''})" if est["song_spans"] else ""
            summary_var.set(
                f"{est['image_count']} shot(s) ({est['norec_count']} No-Rec) → "
                f"{est['slide_count']} slide(s) [{est['grid_slides']} grid · {est['solo_slides']} solo · {est['card_slides']} card] · "
                f"Video {mm}:{ss:02d}{mus_s}"
            )
            rebuild_song_tree(est)
            slides = est["slides"]
            if not slides:
                draw_master_timeline(est, -1)
                prev_lbl_var.set("No slides yet — pick screenshots in Discord Timeline or click 'Auto-Fill from Discord'.")
                prev_img_lbl.configure(image="")
                return
            # Find slide containing first selected item (or explicit Intro/Outro preview override)
            sel = tree.selection()
            target_slide = slides[0]
            if preview_override_id[0]:
                ov_match = next((sl for sl in slides if str(sl.get("id") or "") == preview_override_id[0]), None)
                if ov_match is not None:
                    target_slide = ov_match
                else:
                    preview_override_id[0] = None
            if not preview_override_id[0] and sel:
                try:
                    sel_idx = int(sel[0])
                    sel_it = items[sel_idx]
                    sel_id = sel_it.get("id")
                    for sl in slides:
                        if sl["type"] == "card" and sel_it.get("kind") == "card" and (
                            (sel_id and sl.get("id") == sel_id) or sl.get("title") == sel_it.get("title")
                        ):
                            target_slide = sl
                            break
                        if any(x.get("id") == sel_id for x in (sl.get("items") or [])):
                            target_slide = sl
                            break
                except Exception:
                    pass
            elif not preview_override_id[0] and len(slides) > 1 and slides[0]["type"] == "card":
                target_slide = slides[1]

            # Highlight all sibling rows in the same grid batch & list exact contents right above preview!
            sl_ids_active = {str(x.get("id") or "") for x in (target_slide.get("items") or [])}
            for row_i in range(len(items)):
                rid = str(row_i)
                if tree.exists(rid):
                    in_batch = (len(sl_ids_active) > 1 and str(items[row_i].get("id") or "") in sl_ids_active)
                    tree.item(rid, tags=("same_batch",) if in_batch else ())
            if target_slide["type"] == "grid" and (target_slide.get("items") or []):
                parts_b = []
                for b_it in target_slide["items"]:
                    bid_m = str(b_it.get("id") or "")
                    row_num = next((k + 1 for k, z in enumerate(items) if str(z.get("id") or "") == bid_m), 0)
                    parts_b.append(f"#{row_num} ({b_it.get('day') or ''} {b_it.get('author') or ''})".strip())
                batch_contents_var.set(f"In this {len(parts_b)}-Grid slide:  " + "  ·  ".join(parts_b))
            elif target_slide["type"] == "solo" and (target_slide.get("items") or []):
                b_it = target_slide["items"][0]
                batch_contents_var.set(f"★ Solo Highlight: {b_it.get('day') or ''} · {b_it.get('author') or ''} — {str(b_it.get('caption') or '')[:60]}")
            else:
                batch_contents_var.set(f"Section / Title Card: {target_slide.get('title') or ''}")

            draw_master_timeline(est, int(target_slide.get("index") or 1))
            try:
                from PIL import ImageTk
                im = cm_mod.compose_slide_image(target_slide, cur_s, wdir, width=540, height=304)
                tk_im = ImageTk.PhotoImage(im)
                prev_photo_ref[0] = tk_im
                prev_img_lbl.configure(image=tk_im)
                prev_lbl_var.set(
                    f"Slide {target_slide['index']}/{target_slide['total']} ({target_slide['type'].upper()}) · "
                    f"{_fmt_mmss_local(target_slide['start_sec'])}–{_fmt_mmss_local(target_slide['end_sec'])} · "
                    f"Fade {target_slide['fade_sec']:.2f}s → Hold {target_slide['hold_sec']:.2f}s → Fade {target_slide['fade_sec']:.2f}s"
                )
            except Exception as exc:
                prev_lbl_var.set(f"Preview unavailable ({exc})")

        def selected_indices() -> list[int]:
            return sorted(int(i) for i in tree.selection() if str(i).isdigit())

        def toggle_solo() -> None:
            idxs = selected_indices()
            if not idxs:
                return
            for i in idxs:
                if items[i].get("kind", "image") == "image":
                    if items[i].get("layout") == "solo":
                        items[i]["layout"] = "grid"
                    else:
                        items[i]["layout"] = "solo"
                        items[i].pop("batch_id", None)
            save_now()
            rebuild_tree(idxs)

        def set_layout_solo() -> None:
            idxs = selected_indices()
            if not idxs:
                return
            for i in idxs:
                if items[i].get("kind", "image") == "image":
                    items[i]["layout"] = "solo"
                    items[i].pop("batch_id", None)
            save_now()
            rebuild_tree(idxs)

        def set_layout_auto_grid() -> None:
            idxs = selected_indices()
            if not idxs:
                return
            for i in idxs:
                if items[i].get("kind", "image") == "image":
                    items[i]["layout"] = "grid"
                    items[i].pop("batch_id", None)
            save_now()
            rebuild_tree(idxs)

        def group_selected_batch() -> None:
            idxs = [i for i in selected_indices() if items[i].get("kind", "image") == "image"]
            if len(idxs) < 2:
                messagebox.showinfo(APP_NAME, "Ctrl/Shift-select 2 to 6 images to group them together onto one slide!", parent=win)
                return
            if len(idxs) > 6:
                messagebox.showinfo(APP_NAME, "Select at most 6 images per custom slide batch.", parent=win)
                return
            bid = f"grp_{int(time.time() * 1000)}"
            # Pull selected images together at the first selected position so they render on one locked slide
            first_pos = idxs[0]
            chosen = [items[i] for i in idxs]
            for it in chosen:
                it["layout"] = "grid"
                it["batch_id"] = bid
            idx_set = set(idxs)
            remaining = [it for k, it in enumerate(items) if k not in idx_set]
            ins_at = sum(1 for k in range(first_pos) if k not in idx_set)
            items[:] = remaining[:ins_at] + chosen + remaining[ins_at:]
            save_now()
            rebuild_tree(list(range(ins_at, ins_at + len(chosen))))

        def move_selected(delta: int) -> None:
            idxs = selected_indices()
            if not idxs:
                return
            new_idxs = list(idxs)
            if delta < 0 and idxs[0] > 0:
                for i in idxs:
                    items[i - 1], items[i] = items[i], items[i - 1]
                new_idxs = [i - 1 for i in idxs]
            elif delta > 0 and idxs[-1] < len(items) - 1:
                for i in reversed(idxs):
                    items[i + 1], items[i] = items[i], items[i + 1]
                new_idxs = [i + 1 for i in idxs]
            save_now()
            rebuild_tree(new_idxs)

        def open_year_separator_dialog() -> None:
            dlg = tk.Toplevel(win)
            dlg.title("Separate 2025 & 2026 in One Video")
            dlg.transient(win)
            dlg.grab_set()
            v_mode = tk.StringVar(value="all_years")
            v_t25 = tk.StringVar(value="2025")
            v_s25 = tk.StringVar(value="Year One · Server Memories")
            v_t26 = tk.StringVar(value="2026")
            v_s26 = tk.StringVar(value="Year Two · Continuing the Story")
            f0 = ttk.Frame(dlg, padding=14); f0.pack(fill="both", expand=True)
            ttk.Label(
                f0,
                text="Keep 2025 and 2026 in ONE continuous video & music chain, with clean chapter divider slides between years\n(2025 and 2026 screenshots will never mix on the same 4-Grid slide).",
                justify="left",
            ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
            ttk.Radiobutton(f0, text="Insert BOTH '2025' (at start) and '2026' (at transition) divider cards", variable=v_mode, value="all_years").grid(row=1, column=0, columnspan=2, sticky="w", pady=2)
            ttk.Radiobutton(f0, text="Insert ONLY the '2026' transition card right between 2025 & 2026", variable=v_mode, value="transition_only").grid(row=2, column=0, columnspan=2, sticky="w", pady=(2, 8))
            for r_i, (lb, var) in enumerate((
                ("2025 Card Title:", v_t25),
                ("2025 Subtitle:", v_s25),
                ("2026 Card Title:", v_t26),
                ("2026 Subtitle:", v_s26),
            ), start=3):
                ttk.Label(f0, text=lb).grid(row=r_i, column=0, sticky="w", pady=3)
                ttk.Entry(f0, textvariable=var, width=42).grid(row=r_i, column=1, sticky="ew", padx=(8, 0), pady=3)
            bf = ttk.Frame(f0); bf.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(10, 0))
            def apply_split(open_style: bool = False):
                new_items, yrs = cm_mod.insert_year_separators(
                    items,
                    mode=v_mode.get(),
                    titles={"2025": v_t25.get().strip() or "2025", "2026": v_t26.get().strip() or "2026"},
                    subtitles={"2025": v_s25.get().strip(), "2026": v_s26.get().strip()},
                )
                if not yrs:
                    messagebox.showinfo(APP_NAME, "No matching year transitions found in your picked screenshots yet.", parent=dlg)
                    return
                items[:] = new_items
                dlg.destroy()
                save_now()
                first_card = next((i for i, x in enumerate(items) if x.get("kind") == "card" and x.get("accent") == "year"), 0)
                rebuild_tree([first_card])
                if open_style:
                    open_card_designer("year")
                else:
                    messagebox.showinfo(
                        APP_NAME,
                        f"Inserted Year Separator card(s): {', '.join(yrs)}!\n"
                        "2025 and 2026 are now cleanly separated in one video. Click '🎨 Customize Intro / Outro…' anytime to style them by hand.",
                        parent=win,
                    )
            ttk.Button(bf, text="🎨 Insert & Customize Look…", command=lambda: apply_split(open_style=True)).pack(side="left")
            ttk.Button(bf, text="Cancel", command=dlg.destroy).pack(side="right", padx=(6, 0))
            ttk.Button(bf, text="Insert Year Separators", command=lambda: apply_split(open_style=False)).pack(side="right")

        def open_card_designer(initial_target: str = "intro") -> None:
            """Interactive Intro / Outro / Year / Section Card Designer with live drag-to-position preview."""
            des = tk.Toplevel(win)
            des.title("Customize Intro, Outro & Chapter Cards — Live Hand Editor")
            des.geometry("1220x740")
            des.minsize(1060, 650)
            des.transient(win)
            try:
                self._apply_theme_to_toplevel(des)
            except Exception:
                pass

            # Working copies so Cancel doesn't mutate until Apply/Save
            work_styles = {
                "intro": {**cm_mod.default_card_style("intro"), **(cfg.get("intro_style") or {})},
                "outro": {**cm_mod.default_card_style("outro"), **(cfg.get("outro_style") or {})},
                "year": {**cm_mod.default_card_style("year"), **(cfg.get("year_style") or {})},
                "section": {**cm_mod.default_card_style("section"), **(cfg.get("section_style") or {})},
            }
            sel_card_idx = next((i for i in selected_indices() if items[i].get("kind") == "card"), None)
            if sel_card_idx is not None:
                sc_item = items[sel_card_idx]
                base_r = "year" if sc_item.get("accent") == "year" else "section"
                work_styles["selected"] = {**work_styles[base_r], **(sc_item.get("style") or {})}

            cur_target = tk.StringVar(value=initial_target if initial_target in work_styles else "intro")
            align_lbl_to_val = {lbl: val for val, lbl in cm_mod.CARD_ALIGN_OPTIONS}
            align_val_to_lbl = {val: lbl for val, lbl in cm_mod.CARD_ALIGN_OPTIONS}
            decor_lbl_to_val = {lbl: val for val, lbl in cm_mod.CARD_DECOR_OPTIONS}
            decor_val_to_lbl = {val: lbl for val, lbl in cm_mod.CARD_DECOR_OPTIONS}

            # Top target bar
            tbar = ttk.Frame(des, padding=(10, 8, 10, 4))
            tbar.pack(fill="x")
            ttk.Label(tbar, text="Editing Card:", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 8))
            targets_meta = [
                ("intro", "🎬 Intro Card"),
                ("outro", "🏁 Outro Card"),
                ("year", "📅 Year Separators (2025 / 2026)"),
                ("section", "📑 Section Cards"),
            ]
            if sel_card_idx is not None:
                targets_meta.append(("selected", f"★ Selected Card (#{sel_card_idx + 1})"))
            for key_t, lbl_t in targets_meta:
                ttk.Radiobutton(tbar, text=lbl_t, variable=cur_target, value=key_t, command=lambda: load_target_into_ui()).pack(side="left", padx=(0, 10))

            body = ttk.Panedwindow(des, orient="horizontal")
            body.pack(fill="both", expand=True, padx=10, pady=(2, 8))
            d_left = ttk.Frame(body)
            d_right_outer = ttk.Frame(body)
            body.add(d_left, weight=3)
            body.add(d_right_outer, weight=2)

            # Left: Interactive 16:9 Live Preview Canvas (drag with mouse to nudge text!) + Presets
            pv_frm = ttk.LabelFrame(d_left, text="Live 16:9 Card Preview — Drag anywhere on preview to move text by hand!", padding=6)
            pv_frm.pack(fill="both", expand=True)
            PV_W, PV_H = 680, 382
            pv_canvas = tk.Canvas(pv_frm, width=PV_W, height=PV_H, bg="#0b0d12", highlightthickness=1, highlightbackground="#33405a", cursor="fleur")
            pv_canvas.pack(anchor="center", pady=(4, 6))
            pv_img_ref: list = [None]
            pv_img_item = pv_canvas.create_image(0, 0, anchor="nw")
            pv_hint_var = tk.StringVar(value="Tip: Click & drag on the preview to position text freely · Pick a preset below or tweak every detail on the right.")
            ttk.Label(pv_frm, textvariable=pv_hint_var, foreground="gray", font=("Segoe UI", 8)).pack(anchor="w")

            pre_frm = ttk.LabelFrame(d_left, text="Quick Starting Presets (then tweak by hand)", padding=(6, 4))
            pre_frm.pack(fill="x", pady=(6, 0))
            pre_row = ttk.Frame(pre_frm); pre_row.pack(fill="x")
            for p_name in cm_mod.CARD_STYLE_PRESETS.keys():
                ttk.Button(pre_row, text=p_name, command=lambda pn=p_name: apply_preset(pn)).pack(side="left", padx=(0, 4), pady=2)

            # Right: Scrollable hand-customization controls
            drc = tk.Canvas(d_right_outer, highlightthickness=0)
            drsb = ttk.Scrollbar(d_right_outer, orient="vertical", command=drc.yview)
            drin = ttk.Frame(drc, padding=(6, 2, 10, 8))
            drin.bind("<Configure>", lambda _e: drc.configure(scrollregion=drc.bbox("all")))
            drw = drc.create_window((0, 0), window=drin, anchor="nw")
            drc.bind("<Configure>", lambda e: drc.itemconfigure(drw, width=e.width))
            drc.configure(yscrollcommand=drsb.set)
            drc.pack(side="left", fill="both", expand=True)
            drsb.pack(side="right", fill="y")

            # Designer control variables
            v_d_en = tk.BooleanVar(value=True)
            v_d_kicker = tk.StringVar()
            v_d_title = tk.StringVar()
            v_d_sub = tk.StringVar()
            v_d_font = tk.StringVar(value="Segoe UI")
            v_d_align = tk.StringVar(value=align_val_to_lbl["center"])
            v_d_decor = tk.StringVar(value=decor_val_to_lbl["bar"])
            v_d_tscale = tk.IntVar(value=100)
            v_d_sscale = tk.IntVar(value=100)
            v_d_track = tk.IntVar(value=1)
            v_d_ox = tk.IntVar(value=0)
            v_d_oy = tk.IntVar(value=0)
            v_d_grad = tk.BooleanVar(value=True)
            v_d_bgimg = tk.StringVar(value="")
            v_d_dim = tk.IntVar(value=68)
            v_d_blur = tk.IntVar(value=8)
            v_d_hold = tk.StringVar(value="0")

            # Text group
            g_txt = ttk.LabelFrame(drin, text="Text Content", padding=6)
            g_txt.pack(fill="x", pady=(0, 6))
            chk_en = ttk.Checkbutton(g_txt, text="Enable this card in video", variable=v_d_en, command=lambda: schedule_preview())
            chk_en.pack(anchor="w", pady=(0, 3))
            for lb_t, vr_t in (("Eyebrow / Kicker:", v_d_kicker), ("Title:", v_d_title), ("Subtitle:", v_d_sub)):
                r0 = ttk.Frame(g_txt); r0.pack(fill="x", pady=2)
                ttk.Label(r0, text=lb_t, width=15).pack(side="left")
                e0 = ttk.Entry(r0, textvariable=vr_t); e0.pack(side="right", fill="x", expand=True)
                e0.bind("<KeyRelease>", lambda _e: schedule_preview())
            ttk.Label(g_txt, text="Body / Credits Lines (Outro or Notes):").pack(anchor="w", pady=(3, 1))
            d_lines_txt = tk.Text(g_txt, height=3, wrap="word", font=("Segoe UI", 9))
            d_lines_txt.pack(fill="x")
            d_lines_txt.bind("<KeyRelease>", lambda _e: schedule_preview())

            # Typography & Layout group
            g_typ = ttk.LabelFrame(drin, text="Font, Layout & Hand Positioning", padding=6)
            g_typ.pack(fill="x", pady=(0, 6))
            rt1 = ttk.Frame(g_typ); rt1.pack(fill="x", pady=2)
            ttk.Label(rt1, text="Font:", width=11).pack(side="left")
            cb_dfont = ttk.Combobox(rt1, textvariable=v_d_font, values=list(cm_mod.CARD_FONT_OPTIONS), state="readonly", width=18)
            cb_dfont.pack(side="left", fill="x", expand=True, padx=(4, 0))
            rt2 = ttk.Frame(g_typ); rt2.pack(fill="x", pady=2)
            ttk.Label(rt2, text="Alignment:", width=11).pack(side="left")
            cb_dalign = ttk.Combobox(rt2, textvariable=v_d_align, values=list(align_lbl_to_val.keys()), state="readonly", width=18)
            cb_dalign.pack(side="left", fill="x", expand=True, padx=(4, 0))
            rt3 = ttk.Frame(g_typ); rt3.pack(fill="x", pady=2)
            ttk.Label(rt3, text="Decoration:", width=11).pack(side="left")
            cb_ddecor = ttk.Combobox(rt3, textvariable=v_d_decor, values=list(decor_lbl_to_val.keys()), state="readonly", width=18)
            cb_ddecor.pack(side="left", fill="x", expand=True, padx=(4, 0))

            for sl_lbl, sl_var, lo_v, hi_v in (
                ("Title Size %", v_d_tscale, 55, 200),
                ("Sub/Body %", v_d_sscale, 60, 170),
                ("Letter Space", v_d_track, 0, 20),
                ("Move X %", v_d_ox, -40, 40),
                ("Move Y %", v_d_oy, -40, 40),
            ):
                rs = ttk.Frame(g_typ); rs.pack(fill="x", pady=1)
                ttk.Label(rs, text=sl_lbl, width=11).pack(side="left")
                ttk.Scale(rs, from_=lo_v, to=hi_v, variable=sl_var, orient="horizontal", command=lambda _v, sv=sl_var: (sv.set(int(round(float(_v)))), schedule_preview())).pack(side="left", fill="x", expand=True, padx=4)
                ttk.Label(rs, textvariable=sl_var, width=4, anchor="e").pack(side="right")

            rt_pos = ttk.Frame(g_typ); rt_pos.pack(fill="x", pady=(3, 0))
            ttk.Label(rt_pos, text="Hold (s, 0=auto):").pack(side="left")
            e_hold = ttk.Entry(rt_pos, textvariable=v_d_hold, width=6); e_hold.pack(side="left", padx=(4, 10))
            e_hold.bind("<KeyRelease>", lambda _e: schedule_preview())
            ttk.Button(rt_pos, text="Center Position (0, 0)", command=lambda: (v_d_ox.set(0), v_d_oy.set(0), schedule_preview())).pack(side="right")

            # Colors & Backdrop group
            g_col = ttk.LabelFrame(drin, text="Colors & Custom Background Image", padding=6)
            g_col.pack(fill="x", pady=(0, 6))
            col_swatches: dict[str, tk.Button] = {}
            rc1 = ttk.Frame(g_col); rc1.pack(fill="x", pady=2)
            for ck, clbl in (("bg_color", "Background"), ("title_color", "Title"), ("sub_color", "Subtitle"), ("accent_color", "Accent")):
                cf = ttk.Frame(rc1); cf.pack(side="left", expand=True, fill="x", padx=2)
                ttk.Label(cf, text=clbl, font=("Segoe UI", 8)).pack()
                btn_c = tk.Button(cf, text="", height=1, relief="solid", bd=1, command=lambda k=ck: pick_card_color(k))
                btn_c.pack(fill="x", padx=2)
                col_swatches[ck] = btn_c
            ttk.Checkbutton(g_col, text="Subtle cinema ambient glow & vignette", variable=v_d_grad, command=lambda: schedule_preview()).pack(anchor="w", pady=(4, 2))

            rbg1 = ttk.Frame(g_col); rbg1.pack(fill="x", pady=2)
            ttk.Label(rbg1, text="Backdrop:").pack(side="left")
            ttk.Entry(rbg1, textvariable=v_d_bgimg).pack(side="left", fill="x", expand=True, padx=4)
            rbg2 = ttk.Frame(g_col); rbg2.pack(fill="x", pady=2)
            ttk.Button(rbg2, text="Browse Image…", command=lambda: pick_bg_file()).pack(side="left", padx=(0, 4))
            ttk.Button(rbg2, text="Use Selected Screenshot", command=lambda: pick_bg_from_selected()).pack(side="left", padx=(0, 4))
            ttk.Button(rbg2, text="Clear", width=6, command=lambda: (v_d_bgimg.set(""), schedule_preview())).pack(side="right")

            for sl_lbl, sl_var, lo_v, hi_v in (("Image Dim %", v_d_dim, 0, 95), ("Image Blur", v_d_blur, 0, 24)):
                rs = ttk.Frame(g_col); rs.pack(fill="x", pady=1)
                ttk.Label(rs, text=sl_lbl, width=11).pack(side="left")
                ttk.Scale(rs, from_=lo_v, to=hi_v, variable=sl_var, orient="horizontal", command=lambda _v, sv=sl_var: (sv.set(int(round(float(_v)))), schedule_preview())).pack(side="left", fill="x", expand=True, padx=4)
                ttk.Label(rs, textvariable=sl_var, width=4, anchor="e").pack(side="right")

            # Working text holders for targets
            work_texts = {
                "intro": {"title": v_intro_t.get(), "subtitle": v_intro_sub.get(), "lines": "", "enabled": bool(v_intro_en.get())},
                "outro": {"title": v_outro_t.get(), "subtitle": "", "lines": outro_txt.get("1.0", "end").strip(), "enabled": bool(v_outro_en.get())},
                "year": {"title": "2026", "subtitle": "Year Two · Continuing the Story", "lines": "", "enabled": True},
                "section": {"title": "Section Title", "subtitle": "Section subtitle preview", "lines": "", "enabled": True},
            }
            if sel_card_idx is not None:
                sc_it = items[sel_card_idx]
                work_texts["selected"] = {
                    "title": str(sc_it.get("title") or ""),
                    "subtitle": str(sc_it.get("subtitle") or ""),
                    "lines": str(sc_it.get("lines") or ""),
                    "enabled": True,
                }
            prev_target_key = [cur_target.get()]
            pending_prev = [None]
            loading_ui = [False]

            def save_ui_into_work(tkey: str) -> None:
                if tkey not in work_styles:
                    return
                st = work_styles[tkey]
                st["kicker"] = v_d_kicker.get().strip()
                st["font_family"] = v_d_font.get()
                st["align"] = align_lbl_to_val.get(v_d_align.get(), "center")
                st["decor"] = decor_lbl_to_val.get(v_d_decor.get(), "bar")
                st["title_scale"] = int(v_d_tscale.get())
                st["sub_scale"] = int(v_d_sscale.get())
                st["body_scale"] = int(v_d_sscale.get())
                st["letter_spacing"] = int(v_d_track.get())
                st["offset_x_pct"] = int(v_d_ox.get())
                st["offset_y_pct"] = int(v_d_oy.get())
                st["bg_gradient"] = bool(v_d_grad.get())
                st["bg_image"] = v_d_bgimg.get().strip()
                st["bg_dim_pct"] = int(v_d_dim.get())
                st["bg_blur"] = int(v_d_blur.get())
                try:
                    st["hold_sec"] = max(0.0, float(v_d_hold.get().strip() or 0))
                except ValueError:
                    st["hold_sec"] = 0.0
                if tkey in work_texts:
                    work_texts[tkey]["title"] = v_d_title.get()
                    work_texts[tkey]["subtitle"] = v_d_sub.get()
                    work_texts[tkey]["lines"] = d_lines_txt.get("1.0", "end").strip()
                    work_texts[tkey]["enabled"] = bool(v_d_en.get())

            def update_swatches(st: dict) -> None:
                for ck, btn in col_swatches.items():
                    hx = str(st.get(ck) or "#222222")
                    try:
                        btn.configure(bg=hx, activebackground=hx, text=hx, fg="#ffffff" if int(hx[1:3], 16) < 128 else "#111111")
                    except Exception:
                        pass

            def load_target_into_ui() -> None:
                if prev_target_key[0] != cur_target.get():
                    save_ui_into_work(prev_target_key[0])
                tkey = cur_target.get()
                prev_target_key[0] = tkey
                loading_ui[0] = True
                try:
                    st = work_styles[tkey]
                    tx = work_texts[tkey]
                    v_d_en.set(bool(tx.get("enabled", True)))
                    chk_en.configure(state=("normal" if tkey in ("intro", "outro") else "disabled"))
                    v_d_kicker.set(str(st.get("kicker") or ""))
                    v_d_title.set(str(tx.get("title") or ""))
                    v_d_sub.set(str(tx.get("subtitle") or ""))
                    d_lines_txt.delete("1.0", "end")
                    if tx.get("lines"):
                        d_lines_txt.insert("1.0", str(tx["lines"]))
                    v_d_font.set(str(st.get("font_family") or "Segoe UI"))
                    v_d_align.set(align_val_to_lbl.get(str(st.get("align") or "center"), align_val_to_lbl["center"]))
                    v_d_decor.set(decor_val_to_lbl.get(str(st.get("decor") or "bar"), decor_val_to_lbl["bar"]))
                    v_d_tscale.set(int(st.get("title_scale") or 100))
                    v_d_sscale.set(int(st.get("sub_scale") or 100))
                    v_d_track.set(int(st.get("letter_spacing") or 0))
                    v_d_ox.set(int(st.get("offset_x_pct") or 0))
                    v_d_oy.set(int(st.get("offset_y_pct") or 0))
                    v_d_grad.set(bool(st.get("bg_gradient", True)))
                    v_d_bgimg.set(str(st.get("bg_image") or ""))
                    v_d_dim.set(int(st.get("bg_dim_pct", 68)))
                    v_d_blur.set(int(st.get("bg_blur", 8)))
                    v_d_hold.set(str(st.get("hold_sec", 0) or 0))
                    update_swatches(st)
                finally:
                    loading_ui[0] = False
                render_designer_preview()

            def apply_preset(pname: str) -> None:
                tkey = cur_target.get()
                save_ui_into_work(tkey)
                work_styles[tkey].update(cm_mod.CARD_STYLE_PRESETS[pname])
                load_target_into_ui()

            def pick_card_color(ck: str) -> None:
                tkey = cur_target.get()
                cur_hx = str(work_styles[tkey].get(ck) or "#ffffff")
                res = colorchooser.askcolor(color=cur_hx, title=f"Choose {ck.replace('_', ' ').title()}", parent=des)
                if res and res[1]:
                    work_styles[tkey][ck] = res[1]
                    update_swatches(work_styles[tkey])
                    schedule_preview()

            def pick_bg_file() -> None:
                fp = filedialog.askopenfilename(
                    parent=des, title="Choose Background Image for Card",
                    filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All files", "*.*")],
                )
                if fp:
                    v_d_bgimg.set(fp)
                    schedule_preview()

            def pick_bg_from_selected() -> None:
                idxs = selected_indices()
                cand_it = None
                for i in idxs:
                    if items[i].get("kind", "image") == "image":
                        cand_it = items[i]
                        break
                if cand_it is None:
                    cand_it = next((x for x in items if x.get("kind", "image") == "image"), None)
                if cand_it is None:
                    messagebox.showinfo(APP_NAME, "Pick at least one screenshot first.", parent=des)
                    return
                fp = cm_mod.resolve_item_image_path(wdir, cand_it)
                if fp:
                    v_d_bgimg.set(fp)
                    schedule_preview()

            def render_designer_preview() -> None:
                pending_prev[0] = None
                tkey = cur_target.get()
                save_ui_into_work(tkey)
                st = work_styles[tkey]
                tx = work_texts[tkey]
                accent_role = tkey if tkey in ("intro", "outro", "year") else "section"
                demo_slide = {
                    "type": "card",
                    "title": tx["title"],
                    "subtitle": tx["subtitle"],
                    "lines": tx["lines"],
                    "comment": (items[sel_card_idx].get("comment", "") if (tkey == "selected" and sel_card_idx is not None) else ""),
                    "show_comment_on_video": True,
                    "accent": accent_role,
                    "style": dict(st),
                    "index": 1,
                    "total": 1,
                }
                try:
                    from PIL import ImageTk
                    im = cm_mod.compose_slide_image(demo_slide, collect_settings(), wdir, width=PV_W, height=PV_H)
                    tk_im = ImageTk.PhotoImage(im)
                    pv_img_ref[0] = tk_im
                    pv_canvas.itemconfigure(pv_img_item, image=tk_im)
                except Exception as exc:
                    pv_hint_var.set(f"Preview error: {exc}")

            def schedule_preview(*_a) -> None:
                if loading_ui[0]:
                    return
                if pending_prev[0] is not None:
                    try:
                        des.after_cancel(pending_prev[0])
                    except Exception:
                        pass
                pending_prev[0] = des.after(55, render_designer_preview)

            # Interactive mouse drag directly on the 16:9 preview to move text by hand!
            drag_st = {"x0": 0, "y0": 0, "ox0": 0, "oy0": 0, "active": False}
            def on_pv_down(ev):
                drag_st.update({"x0": ev.x, "y0": ev.y, "ox0": v_d_ox.get(), "oy0": v_d_oy.get(), "active": True})
            def on_pv_drag(ev):
                if not drag_st["active"]:
                    return
                dx_pct = int(round(((ev.x - drag_st["x0"]) / float(PV_W)) * 100.0))
                dy_pct = int(round(((ev.y - drag_st["y0"]) / float(PV_H)) * 100.0))
                v_d_ox.set(max(-40, min(40, drag_st["ox0"] + dx_pct)))
                v_d_oy.set(max(-40, min(40, drag_st["oy0"] + dy_pct)))
                schedule_preview()
            def on_pv_up(_ev):
                drag_st["active"] = False
            pv_canvas.bind("<ButtonPress-1>", on_pv_down)
            pv_canvas.bind("<B1-Motion>", on_pv_drag)
            pv_canvas.bind("<ButtonRelease-1>", on_pv_up)

            for cbw in (cb_dfont, cb_dalign, cb_ddecor):
                cbw.bind("<<ComboboxSelected>>", schedule_preview)

            # Bottom Save / Cancel bar
            dbf = ttk.Frame(des, padding=(10, 4, 10, 10))
            dbf.pack(fill="x")
            def apply_and_close():
                save_ui_into_work(cur_target.get())
                cfg["intro_style"] = dict(work_styles["intro"])
                cfg["outro_style"] = dict(work_styles["outro"])
                cfg["year_style"] = dict(work_styles["year"])
                cfg["section_style"] = dict(work_styles["section"])
                v_intro_en.set(bool(work_texts["intro"]["enabled"]))
                v_intro_t.set(work_texts["intro"]["title"])
                v_intro_sub.set(work_texts["intro"]["subtitle"])
                v_outro_en.set(bool(work_texts["outro"]["enabled"]))
                v_outro_t.set(work_texts["outro"]["title"])
                outro_txt.delete("1.0", "end")
                if work_texts["outro"]["lines"]:
                    outro_txt.insert("1.0", work_texts["outro"]["lines"])
                if sel_card_idx is not None and "selected" in work_styles:
                    items[sel_card_idx]["style"] = dict(work_styles["selected"])
                    items[sel_card_idx]["title"] = work_texts["selected"]["title"]
                    items[sel_card_idx]["subtitle"] = work_texts["selected"]["subtitle"]
                    items[sel_card_idx]["lines"] = work_texts["selected"]["lines"]
                save_now()
                if cur_target.get() == "intro":
                    preview_override_id[0] = "__intro__"
                elif cur_target.get() == "outro":
                    preview_override_id[0] = "__outro__"
                des.destroy()
                rebuild_tree(selected_indices())

            ttk.Button(dbf, text="Cancel", command=des.destroy).pack(side="right", padx=(6, 0))
            ttk.Button(dbf, text="💾 Apply & Save Card Styles", command=apply_and_close).pack(side="right")
            load_target_into_ui()

        def add_section_card() -> None:
            dlg = tk.Toplevel(win)
            dlg.title("Add Section / Divider Card")
            dlg.transient(win)
            dlg.grab_set()
            vt = tk.StringVar(value="Moments Only Saved in Discord")
            vs = tk.StringVar(value="No recording — preserved by server screenshots")
            va = tk.BooleanVar(value=True)
            vshow = tk.BooleanVar(value=True)
            f0 = ttk.Frame(dlg, padding=12); f0.pack(fill="both", expand=True)
            ttk.Label(f0, text="Card Title:").grid(row=0, column=0, sticky="w", pady=3)
            ttk.Entry(f0, textvariable=vt, width=46).grid(row=0, column=1, sticky="ew", padx=(6, 0), pady=3)
            ttk.Label(f0, text="Subtitle:").grid(row=1, column=0, sticky="w", pady=3)
            ttk.Entry(f0, textvariable=vs, width=46).grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=3)
            ttk.Label(f0, text="Comment / Note:").grid(row=2, column=0, sticky="nw", pady=3)
            ct = tk.Text(f0, height=3, width=46, wrap="word", font=("Segoe UI", 9))
            ct.grid(row=2, column=1, sticky="ew", padx=(6, 0), pady=3)
            ttk.Checkbutton(f0, text="Show comment on section card in video", variable=vshow).grid(row=3, column=0, columnspan=2, sticky="w", pady=(2, 2))
            ttk.Checkbutton(f0, text="Amber 'NO RECORDING' highlight badge on card", variable=va).grid(row=4, column=0, columnspan=2, sticky="w", pady=(2, 6))
            bf = ttk.Frame(f0); bf.grid(row=5, column=0, columnspan=2, sticky="e", pady=(6, 0))
            def ok():
                t = vt.get().strip()
                if not t:
                    return
                idxs = selected_indices()
                pos = idxs[0] if idxs else len(items)
                items.insert(pos, {
                    "id": f"card_{int(time.time() * 1000)}",
                    "kind": "card",
                    "title": t,
                    "subtitle": vs.get().strip(),
                    "comment": ct.get("1.0", "end").strip(),
                    "show_comment_on_video": bool(vshow.get()),
                    "accent": "norec" if va.get() else "section",
                })
                dlg.destroy()
                save_now()
                rebuild_tree([pos])
            ttk.Button(bf, text="Cancel", command=dlg.destroy).pack(side="right", padx=(6, 0))
            ttk.Button(bf, text="Insert Card", command=ok).pack(side="right")

        def stop_live_playback() -> None:
            live_pb["playing"] = False
            if live_pb.get("after_id") is not None:
                try:
                    win.after_cancel(live_pb["after_id"])
                except Exception:
                    pass
                live_pb["after_id"] = None
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
            wp = str(live_pb.get("wav_path") or "")
            if wp and os.path.isfile(wp):
                try:
                    os.remove(wp)
                except OSError:
                    pass
            live_pb["wav_path"] = ""
            live_pb["slide_imgs"] = {}
            live_pb["cur_t"] = -1.0
            play_btn_var.set("▶ Play Live Preview")
            try:
                tl_canvas.delete("playhead")
            except Exception:
                pass

        def toggle_live_playback() -> None:
            if live_pb["playing"]:
                stop_live_playback()
                refresh_summary_and_preview()
                return
            import tempfile
            import threading
            cur_s = collect_settings()
            est = cm_mod.estimate_summary(items, cur_s)
            slides_pb = est.get("slides") or []
            if not slides_pb:
                return
            # Start from currently selected slide (or slide 1)
            start_sl = slides_pb[0]
            if preview_override_id[0]:
                ov_m = next((sl for sl in slides_pb if str(sl.get("id") or "") == preview_override_id[0]), None)
                if ov_m is not None:
                    start_sl = ov_m
            else:
                sel = tree.selection()
                if sel:
                    try:
                        sel_it = items[int(sel[0])]
                        sid = sel_it.get("id")
                        for sl in slides_pb:
                            if sl["type"] == "card" and sel_it.get("kind") == "card" and (
                                (sid and sl.get("id") == sid) or sl.get("title") == sel_it.get("title")
                            ):
                                start_sl = sl
                                break
                            if any(x.get("id") == sid for x in (sl.get("items") or [])):
                                start_sl = sl
                                break
                    except Exception:
                        pass

            base_t = float(start_sl.get("start_sec") or 0.0)
            tot_t = float(est.get("total_sec") or 0.0)
            pb_len = min(90.0, max(3.0, tot_t - base_t))
            live_pb["playing"] = True
            live_pb["slides"] = slides_pb
            live_pb["est"] = est
            live_pb["base_t"] = base_t
            live_pb["cur_t"] = base_t
            live_pb["slide_imgs"] = {}
            play_btn_var.set("⏳ Preparing audio…")
            prev_lbl_var.set(f"Mixing chained music preview @ {_fmt_mmss_local(base_t)}…")

            def _prep():
                from PIL import Image
                bg_rgb = cm_mod._bg_rgb(str(cur_s.get("bg_style") or "cinema"))
                bg_im = Image.new("RGB", (540, 304), bg_rgb)
                # Pre-render the first 4 slides from start_sl so playback starts silky-smooth
                start_i = max(0, int(start_sl.get("index") or 1) - 1)
                pre_imgs: dict[int, object] = {}
                for k in range(start_i, min(len(slides_pb), start_i + 5)):
                    try:
                        pre_imgs[k] = cm_mod.compose_slide_image(slides_pb[k], cur_s, wdir, width=540, height=304)
                    except Exception:
                        pass
                wav_p = os.path.join(tempfile.gettempdir(), f"mcsm_pb_{int(time.time()*1000)}.wav")
                ok_aud = cm_mod.build_preview_audio_wav(cur_s, base_t, pb_len, wav_p)
                if not ok_aud:
                    wav_p = ""

                def _begin():
                    if not live_pb["playing"] or not win.winfo_exists():
                        if wav_p and os.path.isfile(wav_p):
                            try: os.remove(wav_p)
                            except OSError: pass
                        return
                    live_pb["bg_img"] = bg_im
                    live_pb["slide_imgs"] = pre_imgs
                    live_pb["wav_path"] = wav_p
                    live_pb["start_wall"] = time.perf_counter()
                    play_btn_var.set("■ Stop Preview")
                    if wav_p and os.path.isfile(wav_p):
                        try:
                            import winsound
                            winsound.PlaySound(wav_p, winsound.SND_FILENAME | winsound.SND_ASYNC)
                        except Exception:
                            pass
                    _tick_playback(cur_s, pb_len)

                win.after(0, _begin)

            threading.Thread(target=_prep, daemon=True).start()

        def _tick_playback(cur_s: dict, pb_len: float) -> None:
            if not live_pb["playing"] or not win.winfo_exists():
                return
            from PIL import Image, ImageTk
            elapsed = time.perf_counter() - float(live_pb["start_wall"])
            cur_t = float(live_pb["base_t"]) + elapsed
            slides_pb = live_pb["slides"]
            tot_t = float((live_pb.get("est") or {}).get("total_sec") or 0.0)
            if elapsed >= pb_len or cur_t >= tot_t:
                stop_live_playback()
                refresh_summary_and_preview()
                return
            live_pb["cur_t"] = cur_t

            # Find active slide at cur_t
            act_k = 0
            for k, sl in enumerate(slides_pb):
                if float(sl["start_sec"]) <= cur_t < float(sl["end_sec"]):
                    act_k = k
                    break
            sl = slides_pb[act_k]
            if act_k not in live_pb["slide_imgs"]:
                try:
                    live_pb["slide_imgs"][act_k] = cm_mod.compose_slide_image(sl, cur_s, wdir, width=540, height=304)
                except Exception:
                    pass
            # Opportunistically cache next slide
            if act_k + 1 < len(slides_pb) and (act_k + 1) not in live_pb["slide_imgs"]:
                try:
                    live_pb["slide_imgs"][act_k + 1] = cm_mod.compose_slide_image(slides_pb[act_k + 1], cur_s, wdir, width=540, height=304)
                except Exception:
                    pass

            im_base = live_pb["slide_imgs"].get(act_k)
            bg_im = live_pb.get("bg_img")
            if im_base is not None and bg_im is not None:
                local_t = max(0.0, cur_t - float(sl["start_sec"]))
                fade = max(0.05, float(sl["fade_sec"]))
                hold = float(sl["hold_sec"])
                if local_t < fade:
                    alpha = local_t / fade
                elif local_t < fade + hold:
                    alpha = 1.0
                elif local_t < fade + hold + fade:
                    alpha = max(0.0, 1.0 - (local_t - fade - hold) / fade)
                else:
                    alpha = 0.0
                shown_im = im_base if alpha >= 0.99 else (bg_im if alpha <= 0.01 else Image.blend(bg_im, im_base, alpha))
                tk_im = ImageTk.PhotoImage(shown_im)
                prev_photo_ref[0] = tk_im
                prev_img_lbl.configure(image=tk_im)

            prev_lbl_var.set(
                f"▶ PLAYING · {_fmt_mmss_local(cur_t)} / {_fmt_mmss_local(tot_t)} · Slide {sl['index']}/{sl['total']} ({sl['type'].upper()})"
            )
            # Update red playhead bar on Master Timeline without full redraw flicker
            try:
                est = live_pb.get("est") or {}
                cw = max(320, tl_canvas.winfo_width() or 1100)
                max_t = max(1.0, float(est.get("total_sec") or 0.0), float(est.get("music_sec") or 0.0))
                px = 52 + (min(max_t, cur_t) / max_t) * max(100, cw - 62)
                tl_canvas.delete("playhead")
                tl_canvas.create_line(px, 2, px, 66, fill="#ff4455", width=2.5, tags="playhead")
            except Exception:
                pass
            live_pb["after_id"] = win.after(66, lambda: _tick_playback(cur_s, pb_len))

        win.protocol("WM_DELETE_WINDOW", lambda: (stop_live_playback(), win.destroy()))

        def add_local_videos() -> None:
            paths = filedialog.askopenfilenames(
                parent=win,
                title="Add Video Clip(s) to End Credits",
                filetypes=[("Videos", "*.mp4 *.mov *.webm *.mkv"), ("All files", "*.*")],
            )
            if not paths:
                return
            for fp in paths:
                items.append({
                    "id": fp,
                    "kind": "video",
                    "file": "",
                    "abs_path": fp,
                    "day": datetime.fromtimestamp(os.path.getmtime(fp)).strftime("%Y-%m-%d"),
                    "author": "",
                    "caption": os.path.splitext(os.path.basename(fp))[0],
                    "has_rec": False,
                    "layout": "solo",
                    "clip_start_sec": 0.0,
                    "clip_duration_sec": 8.0,
                    "clip_audio": "mute",
                })
            save_now()
            rebuild_tree([len(items) - 1])

        def edit_video_trim() -> None:
            idxs = selected_indices()
            if not idxs:
                return
            it = items[idxs[0]]
            if str(it.get("kind") or "image") != "video":
                messagebox.showinfo(APP_NAME, "Select a video clip row (🎬 Video) to trim its start & length.", parent=win)
                return
            dlg = tk.Toplevel(win)
            dlg.title(f"Trim Video Clip — {it.get('caption') or ''}")
            dlg.transient(win); dlg.grab_set()
            vs = tk.StringVar(value=str(it.get("clip_start_sec", 0.0)))
            vd = tk.StringVar(value=str(it.get("clip_duration_sec", 8.0)))
            f0 = ttk.Frame(dlg, padding=12); f0.pack(fill="both", expand=True)
            ttk.Label(f0, text="Clip start offset (seconds):").grid(row=0, column=0, sticky="w", pady=3)
            ttk.Entry(f0, textvariable=vs, width=10).grid(row=0, column=1, sticky="w", padx=(8, 0), pady=3)
            ttk.Label(f0, text="Clip play length (seconds, 2–60):").grid(row=1, column=0, sticky="w", pady=3)
            ttk.Entry(f0, textvariable=vd, width=10).grid(row=1, column=1, sticky="w", padx=(8, 0), pady=3)
            bf = ttk.Frame(f0); bf.grid(row=2, column=0, columnspan=2, sticky="e", pady=(8, 0))
            def ok():
                try:
                    it["clip_start_sec"] = max(0.0, float(vs.get().strip() or 0))
                    it["clip_duration_sec"] = max(2.0, min(60.0, float(vd.get().strip() or 8)))
                except ValueError:
                    return
                dlg.destroy()
                save_now()
                rebuild_tree([idxs[0]])
            ttk.Button(bf, text="Cancel", command=dlg.destroy).pack(side="right", padx=(6, 0))
            ttk.Button(bf, text="Save Trim", command=ok).pack(side="right")

        def add_local_images() -> None:
            paths = filedialog.askopenfilenames(
                parent=win,
                title="Add Screenshot / Image File(s) to End Credits",
                filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"), ("All files", "*.*")],
            )
            if not paths:
                return
            for fp in paths:
                items.append({
                    "id": fp,
                    "kind": "image",
                    "file": "",
                    "abs_path": fp,
                    "day": datetime.fromtimestamp(os.path.getmtime(fp)).strftime("%Y-%m-%d"),
                    "author": "",
                    "caption": os.path.splitext(os.path.basename(fp))[0],
                    "has_rec": False,
                    "layout": "grid",
                })
            save_now()
            rebuild_tree([len(items) - 1])

        def edit_selected_caption() -> None:
            idxs = selected_indices()
            if not idxs:
                return
            it = items[idxs[0]]
            key = "title" if it.get("kind") == "card" else "caption"
            cur_v = str(it.get(key) or "")
            new_v = simpledialog.askstring(APP_NAME, f"Edit {'Card Title' if key == 'title' else 'Caption'}:", initialvalue=cur_v, parent=win)
            if new_v is None:
                return
            it[key] = new_v.strip()
            save_now()
            rebuild_tree([idxs[0]])

        def remove_selected() -> None:
            idxs = selected_indices()
            if not idxs:
                return
            for i in reversed(idxs):
                items.pop(i)
            save_now()
            rebuild_tree()

        def clear_all() -> None:
            if not items or not messagebox.askyesno(APP_NAME, "Clear all picked screenshots from End Credits?", parent=win):
                return
            items.clear()
            save_now()
            rebuild_tree()

        def do_autofill(mode: str, max_n: int) -> None:
            if items and not messagebox.askyesno(
                APP_NAME, "Replace current picks with auto-filled Discord screenshots?\n(Click No to cancel.)", parent=win
            ):
                return
            picked = cm_mod.build_auto_picks(wdir, data=getattr(self, "data", None), mode=mode, max_items=max_n)
            if not picked:
                messagebox.showinfo(APP_NAME, "No matching local Discord screenshots found for that preset.", parent=win)
                return
            items[:] = picked
            save_now()
            rebuild_tree([0])

        autofill_menu.add_command(label="No-Recording + Top Highlights (48 shots)", command=lambda: do_autofill("norec_highlights", 48))
        autofill_menu.add_command(label="No-Recording Only (All missing-footage shots, up to 80)", command=lambda: do_autofill("norec_only", 80))
        autofill_menu.add_command(label="#block-and-highlights Chronological (64 shots)", command=lambda: do_autofill("block_highlights", 64))
        autofill_menu.add_command(label="All Curated Screenshots (100 shots)", command=lambda: do_autofill("all_curated", 100))

        def reload_from_disk() -> None:
            fresh = cm_mod.load_picks(wdir, world_name=wname)
            items[:] = list(fresh.get("items") or [])
            _sd = getattr(self, "data", None) or getattr(getattr(self, "_discord_server", None), "data", None)
            if _sd is not None and cm_mod.refresh_picks_recording_status(wdir, items, _sd) > 0:
                cm_mod.save_picks(wdir, items)
            rebuild_tree([0] if items else None)

        win._reload_from_disk = reload_from_disk  # type: ignore[attr-defined]

        def pick_song_file() -> None:
            fps = filedialog.askopenfilenames(
                parent=win, title="Add Music Track(s) to Chained Playlist",
                filetypes=[("Audio", "*.flac *.wav *.mp3 *.m4a *.ogg *.opus"), ("All files", "*.*")],
            )
            if fps:
                for fp in fps:
                    songs_chain.append({
                        "path": fp,
                        "title": os.path.splitext(os.path.basename(fp))[0],
                        "start_sec": 0.0,
                        "duration_sec": 0.0,
                    })
                save_now()
                refresh_summary_and_preview()

        def move_song(delta: int) -> None:
            s = song_tree.selection()
            if not s or not str(s[0]).isdigit():
                return
            i = int(s[0])
            j = i + delta
            if 0 <= j < len(songs_chain):
                songs_chain[i], songs_chain[j] = songs_chain[j], songs_chain[i]
                save_now()
                refresh_summary_and_preview()
                song_tree.selection_set(str(j))

        def remove_song() -> None:
            s = song_tree.selection()
            if not s or not str(s[0]).isdigit():
                return
            songs_chain.pop(int(s[0]))
            save_now()
            refresh_summary_and_preview()

        def edit_song_trim() -> None:
            s = song_tree.selection()
            if not s or not str(s[0]).isdigit():
                return
            idx_s = int(s[0])
            tr = songs_chain[idx_s]
            dlg = tk.Toplevel(win)
            dlg.title(f"Trim Chained Song — {tr.get('title') or ''}")
            dlg.transient(win)
            dlg.grab_set()
            vs = tk.StringVar(value=str(tr.get("start_sec", 0.0)))
            vd = tk.StringVar(value=str(tr.get("duration_sec", 0.0)))
            f0 = ttk.Frame(dlg, padding=12); f0.pack(fill="both", expand=True)
            ttk.Label(f0, text="Start offset (seconds):").grid(row=0, column=0, sticky="w", pady=3)
            ttk.Entry(f0, textvariable=vs, width=12).grid(row=0, column=1, sticky="w", padx=(8, 0), pady=3)
            ttk.Label(f0, text="Max length (seconds, 0 = full song):").grid(row=1, column=0, sticky="w", pady=3)
            ttk.Entry(f0, textvariable=vd, width=12).grid(row=1, column=1, sticky="w", padx=(8, 0), pady=3)
            bf = ttk.Frame(f0); bf.grid(row=2, column=0, columnspan=2, sticky="e", pady=(8, 0))
            def ok():
                try:
                    tr["start_sec"] = max(0.0, float(vs.get().strip() or 0))
                    tr["duration_sec"] = max(0.0, float(vd.get().strip() or 0))
                except ValueError:
                    return
                dlg.destroy()
                save_now()
                refresh_summary_and_preview()
            ttk.Button(bf, text="Cancel", command=dlg.destroy).pack(side="right", padx=(6, 0))
            ttk.Button(bf, text="Save Trim", command=ok).pack(side="right")

        def pick_library_song() -> None:
            try:
                from . import music_match as mm_mod
                from . import copyright_test as cpy_mod
                idx = mm_mod.load_index()
                raw_tr = idx.get("tracks") if isinstance(idx, dict) else []
                tracks = list(raw_tr.values()) if isinstance(raw_tr, dict) else list(raw_tr or [])
            except Exception:
                tracks = []
                cpy_mod = None
            if not tracks:
                pick_song_file()
                return
            pool = []
            for tr in tracks:
                if not isinstance(tr, dict):
                    continue
                p_tr = str(tr.get("path") or "")
                if not p_tr or not os.path.isfile(p_tr):
                    continue
                st = cpy_mod.get_status(p_tr) if cpy_mod else {}
                st_code = str(st.get("status") or "untested").lower()
                if st_code in ("blocked", "global_block", "region_blocked"):
                    continue
                pool.append({
                    "path": p_tr,
                    "title": str(tr.get("title") or os.path.basename(p_tr)),
                    "artist": str(tr.get("artist") or ""),
                    "vibe": str(tr.get("top_vibe") or ""),
                    "yt": str(st.get("label") or st_code),
                    "yt_rank": 0 if st_code == "safe" else (1 if st_code == "claimed_ok" else 2),
                    "duration": int(round(float(tr.get("duration_sec") or 0))),
                })
            pool.sort(key=lambda x: (x["yt_rank"], x["title"].lower()))
            dlg = tk.Toplevel(win)
            dlg.title("Chain Song(s) from Library (Ctrl/Shift-click to chain multiple!)")
            dlg.geometry("820x480")
            dlg.transient(win)
            dlg.grab_set()
            qvar = tk.StringVar()
            top_f = ttk.Frame(dlg, padding=8); top_f.pack(fill="x")
            ttk.Label(top_f, text="Search:").pack(side="left")
            qe = ttk.Entry(top_f, textvariable=qvar); qe.pack(side="left", fill="x", expand=True, padx=6)
            lb = ttk.Treeview(dlg, columns=("title", "vibe", "yt", "dur"), show="headings", selectmode="extended")
            for c0, h0, w0 in (("title", "Song", 410), ("vibe", "Vibe", 95), ("yt", "YouTube", 145), ("dur", "Length", 70)):
                lb.heading(c0, text=h0); lb.column(c0, width=w0, stretch=(c0 == "title"))
            lb.pack(fill="both", expand=True, padx=8, pady=(0, 8))
            shown_tracks: dict[str, dict] = {}
            def fill_lb(*_a):
                lb.delete(*lb.get_children()); shown_tracks.clear()
                q = qvar.get().strip().lower()
                for idx_t, tr in enumerate(pool):
                    title = tr["title"] + (f" — {tr['artist']}" if tr["artist"] else "")
                    vibe = tr["vibe"]
                    yt = tr["yt"]
                    dur = tr["duration"]
                    if q and q not in f"{title} {vibe} {yt}".lower():
                        continue
                    iid = str(idx_t)
                    shown_tracks[iid] = tr
                    lb.insert("", "end", iid=iid, values=(title, vibe, yt, f"{dur // 60}:{dur % 60:02d}" if dur else ""))
            qvar.trace_add("write", fill_lb)
            fill_lb()
            def choose(*_e):
                sel_s = lb.selection()
                if not sel_s:
                    return
                for iid in sel_s:
                    tr = shown_tracks.get(iid)
                    if tr:
                        songs_chain.append({
                            "path": tr["path"],
                            "title": tr["title"],
                            "start_sec": 0.0,
                            "duration_sec": 0.0,
                        })
                dlg.destroy()
                save_now()
                refresh_summary_and_preview()
            lb.bind("<Double-1>", choose)
            bf = ttk.Frame(dlg, padding=(8, 0, 8, 8)); bf.pack(fill="x")
            ttk.Button(bf, text="Add Selected to Song Chain", command=choose).pack(side="right")
            ttk.Button(bf, text="Cancel", command=dlg.destroy).pack(side="right", padx=(0, 6))
            qe.focus_set()

        def pick_output_mp4() -> None:
            fp = filedialog.asksaveasfilename(
                parent=win, title="Save End Credits Montage MP4",
                defaultextension=".mp4", initialfile=os.path.basename(v_out.get() or "End Credits.mp4"),
                filetypes=[("MP4 Video", "*.mp4")],
            )
            if fp:
                v_out.set(fp)

        def add_to_master_plan() -> None:
            if not getattr(self, "mp_current", None):
                messagebox.showinfo(APP_NAME, "Open or create a Master Plan in the Master Plan tab first.", parent=win)
                return
            from . import masterplan as mp_mod
            cur_s = collect_settings()
            est = cm_mod.estimate_summary(items, cur_s)
            acts = mp_mod.list_acts(self.mp_current)
            tgt_act = acts[-1] if acts else "Outro"
            out_p = v_out.get().strip()
            self.mp_current["items"].append(mp_mod.new_item(
                act=tgt_act,
                title=f"End Credits — Discord Scrapbook ({est['image_count']} shots, {est['norec_count']} No-Rec)",
                duration_sec=float(max(10, int(round(est["total_sec"])))),
                kind=mp_mod.KIND_DISCORD,
                vibe="Peaceful",
                transition="Fade to black",
                camera_notes=(
                    f"Custom End Credits Montage ({est['grid_slides']} grid batches of {cur_s['grid_size']}, "
                    f"{est['solo_slides']} solo highlights, {est['norec_count']} No-Recording shots). "
                    + (f"Output: {out_p}" if out_p else "")
                ),
            ))
            mp_mod.save_plan(self.mp_current)
            if hasattr(self, "_mp_render"):
                self._mp_render()
            messagebox.showinfo(APP_NAME, f"Added End Credits Montage to '{tgt_act}' in your Master Plan!", parent=win)

        def start_render(
            slide_range: tuple[int, int] | None = None,
            out_override: str | None = None,
            audio_mode: str = "timeline_slice",
        ) -> None:
            apply_inline_comment(save_disk=False)
            cur_s = collect_settings()
            save_now()
            out_p = (out_override or v_out.get()).strip()
            if not out_p:
                messagebox.showinfo(APP_NAME, "Choose an Output MP4 path first.", parent=win)
                return
            slides = cm_mod.plan_slides(items, cur_s)
            if not slides:
                messagebox.showinfo(APP_NAME, "Pick at least one screenshot (or add a title card) first.", parent=win)
                return
            items_snap = [dict(x) for x in items]
            label_rng = f"Slides {slide_range[0]}–{slide_range[1]}" if slide_range else f"Full {len(slides)} slides"

            def work(_data):
                return cm_mod.render_credits_montage(
                    wdir, items_snap, cur_s, out_p,
                    slide_range=slide_range,
                    audio_mode=audio_mode,
                    use_cache=bool(cur_s.get("use_slide_cache", True)),
                    say=lambda m: self.root.after(0, lambda msg=m: self.log(msg + "\n")),
                )

            def after(res):
                part_hdr = (
                    f"Partial Clip Rendered (Slides {res['slide_range'][0]}–{res['slide_range'][1]} of {res['total_slides']})!"
                    if res.get("is_partial") else "End Credits Montage Rendered!"
                )
                cache_note = f" · Cache: {res.get('cache_hits', 0)} reused, {res.get('encoded_new', 0)} newly encoded"
                msg = (
                    f"{part_hdr}\n\n"
                    f"File: {res['out_path']}\n"
                    f"Slides: {res['slides']} · Duration: {res['duration_sec']:.1f}s · Size: {res['size_mb']:.1f} MB{cache_note}"
                )
                self.log(msg.replace("\n\n", " | ") + "\n")
                if messagebox.askyesno(APP_NAME, msg + "\n\nOpen the rendered video now?"):
                    try:
                        os.startfile(res["out_path"])
                    except Exception:
                        pass

            self._run(f"Rendering End Credits ({label_rng})…", work, after)

        def open_partial_export_dialog() -> None:
            """Export just a single tweaked slide, custom slide range, Intro/Outro, or 2025/2026 part."""
            apply_inline_comment(save_disk=False)
            cur_s = collect_settings()
            all_sl = cm_mod.plan_slides(items, cur_s)
            if not all_sl:
                messagebox.showinfo(APP_NAME, "Pick at least one screenshot first.", parent=win)
                return

            # Detect slide range covering currently selected Treeview row(s)
            sel_sl_idxs: list[int] = []
            for r_i in selected_indices():
                it = items[r_i]
                it_id = str(it.get("id") or "")
                for sl in all_sl:
                    if sl["type"] == "card" and it.get("kind") == "card" and ((it_id and sl.get("id") == it_id) or sl.get("title") == it.get("title")):
                        sel_sl_idxs.append(int(sl["index"]))
                        break
                    if any(str(x.get("id") or "") == it_id for x in (sl.get("items") or [])):
                        sel_sl_idxs.append(int(sl["index"]))
                        break
            if preview_override_id[0]:
                ov_m = next((int(sl["index"]) for sl in all_sl if str(sl.get("id") or "") == preview_override_id[0]), None)
                if ov_m is not None:
                    sel_sl_idxs = [ov_m]
            def_lo = min(sel_sl_idxs) if sel_sl_idxs else 1
            def_hi = max(sel_sl_idxs) if sel_sl_idxs else 1
            yr_ranges = cm_mod.year_slide_ranges(all_sl)
            intro_idx = next((int(sl["index"]) for sl in all_sl if sl.get("id") == "__intro__"), None)
            outro_idx = next((int(sl["index"]) for sl in all_sl if sl.get("id") == "__outro__"), None)

            dlg = tk.Toplevel(win)
            dlg.title("Export Part / Single Slide (Fast Fine-Tuning)")
            dlg.transient(win)
            dlg.grab_set()
            f0 = ttk.Frame(dlg, padding=14); f0.pack(fill="both", expand=True)
            ttk.Label(
                f0,
                text="Export just 1 slide, a few slides, Intro/Outro, or 2025/2026 to check fine edits in seconds.\n"
                     "Tip: With Smart Slide Cache ON, clicking 'Render Full MP4' after editing 1 image ALSO skips every unchanged slide!",
                foreground="gray", justify="left",
            ).pack(anchor="w", pady=(0, 8))

            v_scope = tk.StringVar(value="selected")
            v_lo = tk.StringVar(value=str(def_lo))
            v_hi = tk.StringVar(value=str(def_hi))
            v_aud = tk.StringVar(value="timeline_slice")
            base_out = v_out.get().strip() or default_out
            b_root, b_ext = os.path.splitext(base_out)
            v_pout = tk.StringVar(value=f"{b_root} [Slides {def_lo}-{def_hi}]{b_ext or '.mp4'}")
            v_info = tk.StringVar(value="")

            def _apply_scope(*_a):
                sc = v_scope.get()
                tag = ""
                if sc == "selected":
                    v_lo.set(str(def_lo)); v_hi.set(str(def_hi))
                    tag = f"Slide {def_lo}" if def_lo == def_hi else f"Slides {def_lo}-{def_hi}"
                elif sc == "intro" and intro_idx:
                    v_lo.set(str(intro_idx)); v_hi.set(str(intro_idx)); tag = "Intro"
                elif sc == "outro" and outro_idx:
                    v_lo.set(str(outro_idx)); v_hi.set(str(outro_idx)); tag = "Outro"
                elif sc.startswith("year_"):
                    yr_k = sc.split("_", 1)[1]
                    if yr_k in yr_ranges:
                        v_lo.set(str(yr_ranges[yr_k][0])); v_hi.set(str(yr_ranges[yr_k][1])); tag = yr_k
                _update_info(tag)

            def _update_info(tag: str = ""):
                try:
                    lo = max(1, min(len(all_sl), int(v_lo.get().strip())))
                    hi = max(lo, min(len(all_sl), int(v_hi.get().strip())))
                except ValueError:
                    v_info.set("Enter valid slide numbers.")
                    return
                sub = all_sl[lo - 1 : hi]
                dur = sum(float(x["duration_sec"]) for x in sub)
                t0 = _fmt_mmss_local(sub[0]["start_sec"])
                t1 = _fmt_mmss_local(sub[-1]["end_sec"])
                v_info.set(f"Will export {len(sub)} slide(s) (#{lo}–#{hi} of {len(all_sl)}) · Timeline {t0}–{t1} · Clip length {dur:.1f}s")
                if tag:
                    v_pout.set(f"{b_root} [{tag}]{b_ext or '.mp4'}")

            sf = ttk.LabelFrame(f0, text="1. What Part to Export", padding=8)
            sf.pack(fill="x", pady=(0, 6))
            ttk.Radiobutton(sf, text=f"Selected Slide(s) (#{def_lo}" + (f"–#{def_hi})" if def_hi != def_lo else " only)"), variable=v_scope, value="selected", command=_apply_scope).pack(anchor="w")
            if intro_idx is not None:
                ttk.Radiobutton(sf, text=f"Intro Card Only (Slide #{intro_idx})", variable=v_scope, value="intro", command=_apply_scope).pack(anchor="w")
            if outro_idx is not None:
                ttk.Radiobutton(sf, text=f"Outro Card Only (Slide #{outro_idx})", variable=v_scope, value="outro", command=_apply_scope).pack(anchor="w")
            for yr_k in sorted(yr_ranges.keys()):
                a_y, b_y = yr_ranges[yr_k]
                ttk.Radiobutton(sf, text=f"{yr_k} Part Only (Slides #{a_y}–#{b_y})", variable=v_scope, value=f"year_{yr_k}", command=_apply_scope).pack(anchor="w")
            rr_c = ttk.Frame(sf); rr_c.pack(fill="x", pady=(4, 0))
            ttk.Radiobutton(rr_c, text="Custom Slide Range:", variable=v_scope, value="custom", command=_apply_scope).pack(side="left")
            e_lo = ttk.Entry(rr_c, textvariable=v_lo, width=5); e_lo.pack(side="left", padx=(6, 4))
            ttk.Label(rr_c, text="to").pack(side="left")
            e_hi = ttk.Entry(rr_c, textvariable=v_hi, width=5); e_hi.pack(side="left", padx=(4, 6))
            ttk.Label(rr_c, text=f"(1–{len(all_sl)})", foreground="gray").pack(side="left")
            e_lo.bind("<KeyRelease>", lambda _e: (v_scope.set("custom"), _update_info(f"Slides {v_lo.get()}-{v_hi.get()}")))
            e_hi.bind("<KeyRelease>", lambda _e: (v_scope.set("custom"), _update_info(f"Slides {v_lo.get()}-{v_hi.get()}")))
            ttk.Label(sf, textvariable=v_info, font=("Segoe UI", 9, "bold"), foreground="#5885d8").pack(anchor="w", pady=(6, 0))

            af = ttk.LabelFrame(f0, text="2. Audio for This Clip", padding=8)
            af.pack(fill="x", pady=(0, 6))
            ttk.Radiobutton(af, text="Exact synced music slice from Master Timeline (matches full video timing)", variable=v_aud, value="timeline_slice").pack(anchor="w")
            ttk.Radiobutton(af, text="Start chained music from 0:00", variable=v_aud, value="from_start").pack(anchor="w")
            ttk.Radiobutton(af, text="Silent (video only — fastest check)", variable=v_aud, value="none").pack(anchor="w")

            of = ttk.Frame(f0); of.pack(fill="x", pady=(4, 8))
            ttk.Label(of, text="Output:").pack(side="left")
            ttk.Entry(of, textvariable=v_pout, width=52).pack(side="left", fill="x", expand=True, padx=6)
            def _pick_pout():
                fp = filedialog.asksaveasfilename(
                    parent=dlg, title="Save Partial Clip MP4", defaultextension=".mp4",
                    initialfile=os.path.basename(v_pout.get()), filetypes=[("MP4 Video", "*.mp4")],
                )
                if fp:
                    v_pout.set(fp)
            ttk.Button(of, text="Save As…", command=_pick_pout).pack(side="right")

            bf = ttk.Frame(f0); bf.pack(fill="x")
            def _go_part():
                try:
                    lo = max(1, min(len(all_sl), int(v_lo.get().strip())))
                    hi = max(lo, min(len(all_sl), int(v_hi.get().strip())))
                except ValueError:
                    messagebox.showinfo(APP_NAME, "Enter valid start and end slide numbers.", parent=dlg)
                    return
                out_f = v_pout.get().strip()
                aud_m = v_aud.get()
                dlg.destroy()
                start_render(slide_range=(lo, hi), out_override=out_f, audio_mode=aud_m)
            ttk.Button(bf, text="Cancel", command=dlg.destroy).pack(side="right", padx=(6, 0))
            ttk.Button(bf, text="✂ Export This Part Now", command=_go_part).pack(side="right")
            _apply_scope()

        for cb_w in (cb_grid, cb_aspect, cb_bg, cb_frame, cb_fthick, cb_norec, cb_norec_lbl):
            cb_w.bind("<<ComboboxSelected>>", lambda _e: (save_now(), rebuild_tree(selected_indices())))
        cb_item_fit.bind("<<ComboboxSelected>>", apply_item_fit_scale)
        cb_item_scale.bind("<<ComboboxSelected>>", apply_item_fit_scale)
        cb_item_frame.bind("<<ComboboxSelected>>", apply_item_fit_scale)
        tl_canvas.bind("<Motion>", on_tl_motion)
        tl_canvas.bind("<Button-1>", on_tl_click)
        tl_canvas.bind("<Configure>", lambda _e: refresh_summary_and_preview())
        song_tree.bind("<Double-1>", lambda _e: edit_song_trim())
        tree.bind("<<TreeviewSelect>>", on_tree_select)
        tree.bind("<Double-1>", lambda _e: toggle_solo())
        comm_txt.bind("<Control-Return>", lambda _e: (apply_inline_comment(save_disk=True), "break")[1])
        comm_txt.bind("<FocusOut>", lambda _e: apply_inline_comment(save_disk=True))

        rebuild_tree([0] if items else None)

    def _vid_join(self) -> None:
        """Join videos (a timelapse's parts, highlight clips) into one, with a transition at each cut and a song
        (mcsm timelapse-join)."""
        from . import videojoin
        from . import flashback as fbm
        outs = fbm.export_folders()                      # where Flashback saves exported videos (newest first)
        start = outs[0]["path"] if outs else os.path.join(os.path.expanduser("~"), "Videos")
        vids = filedialog.askopenfilenames(title="The videos to join (Flashback names exports by date and time: "
                                                 "export them in order)",
                                           initialdir=start if os.path.isdir(start) else _documents_dir(),
                                           filetypes=[("Videos", "*.mp4 *.mov *.mkv *.webm"), ("All files", "*.*")])
        if not vids:
            return
        order = videojoin.ordered(sorted(vids, key=lambda p: os.path.basename(p).lower()))
        labels = dict(videojoin.transition_names())
        names_by_label = {v: k for k, v in labels.items()}
        win = tk.Toplevel(self.root)
        win.title("Join videos")
        win.transient(self.root)
        ttk.Label(win, text="The videos are joined in this order (Up / Down to change it), with a transition at "
                            "each cut. A transition overlaps the two clips a little, so the video gets that much "
                            "shorter.", wraplength=560, justify="left").pack(padx=10, pady=(10, 6), anchor="w")
        top = ttk.Frame(win)
        top.pack(fill="x", padx=10)
        lb = tk.Listbox(top, height=min(10, max(3, len(order))), width=70, exportselection=False)
        lb.pack(side="left", fill="x", expand=True)
        updown = ttk.Frame(top)
        updown.pack(side="left", padx=6)
        every = ttk.Frame(win)
        every.pack(fill="x", padx=10, pady=(8, 0))
        ttk.Label(every, text="Every cut:").pack(side="left")
        all_var = tk.StringVar(value=labels["cut"])
        all_box = ttk.Combobox(every, textvariable=all_var, values=list(labels.values()), state="readonly", width=32)
        all_box.pack(side="left", padx=4)
        ttk.Label(every, text="Length (s):").pack(side="left", padx=(10, 0))
        len_var = tk.StringVar(value=str(videojoin.DEFAULT_LENGTH))
        ttk.Spinbox(every, from_=0.1, to=3.0, increment=0.1, textvariable=len_var, width=5).pack(side="left", padx=4)
        cuts_frame = ttk.Frame(win)
        cuts_frame.pack(fill="x", padx=10, pady=(6, 0))
        cut_vars: list[tk.StringVar] = []

        def show():
            sel = lb.curselection()
            lb.delete(0, "end")
            for i, v in enumerate(order, 1):
                lb.insert("end", f"{i}. {os.path.basename(v)}")
            if sel:
                lb.selection_set(sel[0])
            for w in cuts_frame.winfo_children():
                w.destroy()
            old = [v.get() for v in cut_vars]
            cut_vars.clear()
            for i in range(len(order) - 1):
                var = tk.StringVar(value=old[i] if i < len(old) else all_var.get())
                cut_vars.append(var)
                row_ = ttk.Frame(cuts_frame)
                row_.pack(fill="x", pady=1)
                ttk.Label(row_, text=f"Between {i + 1} and {i + 2}:", width=16).pack(side="left")
                ttk.Combobox(row_, textvariable=var, values=list(labels.values()), state="readonly", width=32).pack(side="left")

        def move(d):
            sel = lb.curselection()
            if not sel:
                return
            i, j = sel[0], sel[0] + d
            if 0 <= j < len(order):
                order[i], order[j] = order[j], order[i]
                lb.selection_clear(0, "end")
                lb.selection_set(j)
                show()
                lb.selection_set(j)
        ttk.Button(updown, text="Up", command=lambda: move(-1)).pack(fill="x")
        ttk.Button(updown, text="Down", command=lambda: move(1)).pack(fill="x", pady=2)

        def set_all(_e=None):
            for v in cut_vars:
                v.set(all_var.get())
        all_box.bind("<<ComboboxSelected>>", set_all)
        show()
        mus = ttk.Frame(win)
        mus.pack(fill="x", padx=10, pady=(10, 0))
        ttk.Label(mus, text="Song (optional):").pack(side="left")
        music_var = tk.StringVar()
        ttk.Entry(mus, textvariable=music_var, width=40).pack(side="left", padx=4, fill="x", expand=True)
        ttk.Button(mus, text="Choose…", command=lambda: music_var.set(filedialog.askopenfilename(
            parent=win, title="Song", filetypes=[("Music", "*.mp3 *.ogg *.wav *.m4a *.flac"), ("All files", "*.*")])
            or music_var.get())).pack(side="left")
        ttk.Label(mus, text="from (s):").pack(side="left", padx=(8, 0))
        mstart_var = tk.StringVar(value="0")
        ttk.Entry(mus, textvariable=mstart_var, width=5).pack(side="left", padx=4)
        ttk.Label(win, text="A song replaces the videos' own sound, loops if it's shorter and fades out at the end.",
                  foreground="gray").pack(padx=10, anchor="w")

        def go():
            first = os.path.basename(order[0])
            name = videojoin._PART.sub("", os.path.splitext(first)[0]).strip() or "joined"
            out = filedialog.asksaveasfilename(parent=win, title="Save the joined video as", defaultextension=".mp4",
                                               initialdir=os.path.dirname(order[0]), initialfile=f"{name} joined.mp4",
                                               filetypes=[("MP4 video", "*.mp4")])
            if not out:
                return
            trans = ",".join(names_by_label.get(v.get(), "cut") for v in cut_vars) or "cut"
            argv = ["timelapse-join", *order, "-o", out, "--transitions", trans, "--transition-length", len_var.get() or "0.6"]
            if music_var.get().strip():
                argv += ["--music", music_var.get().strip(), "--music-start", mstart_var.get().strip() or "0"]
            args = self._parse(argv)
            if args is None:
                return
            win.destroy()
            self.vid_status_var.set("Joining the videos… (see the log)")
            self._run("Join videos", lambda _d: cli.cmd_timelapse_join(args),
                      after=lambda rc: self.vid_status_var.set(f"Joined: {out}" if rc == 0 else "Joining failed (see the log)."))
        btns = ttk.Frame(win)
        btns.pack(fill="x", padx=10, pady=10)
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right")
        ttk.Button(btns, text="Join…", command=go).pack(side="right", padx=6)

    def _vid_live(self) -> None:
        """The live editor page: the video plays with the text drawn on it while you change it."""
        from .videoeditor import VideoEditor
        if not self.vid_info:
            messagebox.showinfo(APP_NAME, "Choose a video first.")
            return
        if getattr(self, "vid_editor", None):
            self.vid_editor.stop()
        self.vid_editor = VideoEditor(self.vid_info["video"], world_dir=self._vid_world_dir(), info=self.vid_info)
        url = self.vid_editor.start()
        self.vid_status_var.set(f"Live editor open in your browser: {url}")
        appwindow.open_page(url)

    def _vid_edit(self) -> None:
        """Choose a Flashback edit by its scene name and recording, then open the live editor on it."""
        from . import videotext as vt
        world = self._vid_world_dir()
        self._run("Reading your Flashback edits", lambda _: vt.list_edits(world), lambda edits: self._vid_edit_pick(edits))

    def _vid_edit_pick(self, edits: list[dict]) -> None:
        from . import flashback as fbm
        if not edits:
            messagebox.showinfo(APP_NAME, "No Flashback edits were found (Flashback keeps them in "
                                          "flashback/editor_states of the Minecraft instance).")
            return
        win = tk.Toplevel(self.root)
        win.title("Open a Flashback edit")
        win.transient(self.root)
        win.geometry("900x460")
        ttk.Label(win, text="Your Flashback edits, newest first. Choose a scene and press Open (or double-click). "
                            "'copy' = a copy the app made (with text).", wraplength=860, justify="left").pack(
            padx=10, pady=(10, 4), anchor="w")
        cols = ("scene", "recording", "length", "keys", "saved", "where")
        tree = ttk.Treeview(win, columns=cols, show="headings", selectmode="browse")
        for c, label, w in (("scene", "Scene", 170), ("recording", "Recording", 300), ("length", "Length", 70),
                            ("keys", "Camera keyframes", 110), ("saved", "Saved", 120), ("where", "Flashback", 120)):
            tree.heading(c, text=label)
            tree.column(c, width=w, anchor="w")
        tree.pack(fill="both", expand=True, padx=10)
        show_empty = tk.BooleanVar(value=False)
        rows: dict[str, dict] = {}
        ids: dict[str, set] = {}                             # recordings (by id) each Flashback lists

        def not_in_flashback(e) -> bool:
            """The edit's recording isn't in its Flashback's replays folder (e.g. only in the library)."""
            fb = os.path.dirname(os.path.dirname(e["state"]))
            if fb not in ids:
                ids[fb] = fbm.replay_ids(fb)
            return bool(e.get("recording")) and e.get("uuid") not in ids[fb] and not fbm.in_replays(e["recording"], fb)

        def fill():
            tree.delete(*tree.get_children())
            rows.clear()
            for e in edits:
                if not show_empty.get() and not e["keyframes"] and e["length"] is None:
                    continue
                length = f"{int(e['length'] // 60)}:{e['length'] % 60:04.1f}" if e["length"] is not None else "no export range"
                several = sum(1 for o in edits if o["state"] == e["state"]) > 1
                name = e["scene_name"] + (" (current scene)" if e["current"] and several else "") + (" · copy" if e["copy"] else "")
                away = not_in_flashback(e)
                iid = tree.insert("", "end", values=(name, e["recording_name"] + ("  · not in Flashback" if away else ""),
                                                     length, e["keyframes"], e["saved_text"], e["instance"]))
                rows[iid] = e
            kids = tree.get_children()
            if kids:
                tree.selection_set(kids[0])
        fill()
        row = ttk.Frame(win)
        row.pack(fill="x", padx=10, pady=8)
        ttk.Checkbutton(row, text="Show empty edits (no camera keyframes, no export range)", variable=show_empty,
                        command=fill).pack(side="left")

        def go(_event=None):
            sel = tree.selection()
            if not sel:
                return
            e = rows[sel[0]]
            if e["length"] is None:
                messagebox.showinfo(APP_NAME, "This scene has no export range yet: set the export start and end in "
                                              "Flashback first.", parent=win)
                return
            win.destroy()
            self._vid_edit_open(e["state"], e["scene"])
        tree.bind("<Double-1>", go)

        def menu(event):
            """Right-click: where this edit's files are (Flashback has no "show in folder")."""
            from . import flashback as fbm
            iid = tree.identify_row(event.y)
            if not iid:
                return
            tree.selection_set(iid)
            e = rows[iid]
            fb = os.path.dirname(os.path.dirname(e["state"]))          # .../flashback/editor_states/x.json
            m = tk.Menu(win, tearoff=0)
            rec = e.get("recording")
            m.add_command(label="Show the recording in its folder", state="normal" if rec and os.path.exists(rec) else "disabled",
                          command=lambda: show_in_folder(rec))
            m.add_command(label="Show the edit's timeline file (editor state)", command=lambda: show_in_folder(e["state"]))
            m.add_command(label="Earlier versions of this edit…", command=lambda: self._edit_versions(e, win))
            m.add_command(label="Open this Flashback's replays folder",
                          command=lambda: show_in_folder(os.path.join(fb, "replays")))
            out = fbm.export_folder(fb)
            m.add_command(label=f"Open the folder Flashback saves videos to{'' if out else ' (none set yet)'}",
                          state="normal" if out else "disabled", command=lambda: show_in_folder(out))
            if rec and os.path.isfile(rec) and not_in_flashback(e):
                def done(dst):
                    ids.setdefault(fb, set()).add(e.get("uuid"))
                    fill()
                m.add_separator()
                m.add_command(label=f"Put the recording back in Flashback ({e['instance']})",
                              command=lambda: self._vid_put_back(rec, fb, e["instance"], win, done))
            m.tk_popup(event.x_root, event.y_root)
        tree.bind("<Button-3>", menu)
        ttk.Label(win, text="Right-click an edit to find its recording, its timeline file or the exported videos.",
                  foreground="gray").pack(padx=10, anchor="w")
        ttk.Button(row, text="Cancel", command=win.destroy).pack(side="right")
        ttk.Button(row, text="Open", command=go).pack(side="right", padx=6)

    def _edit_versions(self, e: dict, parent) -> None:
        """The saved versions of one Flashback edit, to restore one (the current one is saved first)."""
        import time as time_mod
        from . import editbackup
        editbackup.snapshot(e["state"], "before looking at versions")
        vs = editbackup.versions(e["state"])
        win = tk.Toplevel(parent)
        win.title("Earlier versions of this edit")
        win.transient(parent)
        ttk.Label(win, text="Saved versions of this Flashback edit, newest first (the app saves one whenever the edit "
                            "changed, when the app starts and before it changes an edit). Restoring saves the current "
                            "edit first, so it can be undone. Close this recording in Flashback before restoring.",
                  wraplength=600, justify="left").pack(padx=10, pady=(10, 6), anchor="w")
        cols = ("when", "keys", "scenes", "why")
        tree = ttk.Treeview(win, columns=cols, show="headings", height=min(14, max(3, len(vs))), selectmode="browse")
        for c, label, w in (("when", "Saved", 150), ("keys", "Camera keyframes", 110), ("scenes", "Scenes", 180),
                            ("why", "Why", 200)):
            tree.heading(c, text=label)
            tree.column(c, width=w, anchor="w")
        for i, v in enumerate(vs):
            tree.insert("", "end", iid=str(i), values=(time_mod.strftime("%Y-%m-%d %H:%M", time_mod.localtime(v["time"])),
                                                       v["keyframes"] if v["keyframes"] is not None else "?",
                                                       ", ".join(v["scenes"]), v["why"]))
        tree.pack(fill="both", expand=True, padx=10)

        def go():
            sel = tree.selection()
            if not sel:
                return
            v = vs[int(sel[0])]
            if not messagebox.askyesno(APP_NAME, "Put this version back as the edit?\n\nIs the recording closed in "
                                                 "Flashback? (If it's open, Flashback writes its own copy back.)",
                                       parent=win):
                return
            try:
                editbackup.restore(e["state"], v["path"])
            except (OSError, ValueError) as exc:
                messagebox.showerror(APP_NAME, str(exc), parent=win)
                return
            messagebox.showinfo(APP_NAME, "Restored. Open the recording in Flashback to see it.", parent=win)
            win.destroy()
        row = ttk.Frame(win)
        row.pack(fill="x", padx=10, pady=8)
        ttk.Button(row, text="Close", command=win.destroy).pack(side="right")
        ttk.Button(row, text="Restore this version", command=go).pack(side="right", padx=6)
        ttk.Button(row, text="Open the backups folder",
                   command=lambda: show_in_folder(editbackup.versions_dir(e["state"]))).pack(side="left")

    def _vid_put_back(self, rec: str, fb: str, instance: str, parent, done=None) -> None:
        """Copy an edit's recording (e.g. from the library) into its Flashback's replays folder."""
        from . import flashback as fbm
        size = os.path.getsize(rec) / 1e6
        if not messagebox.askyesno(APP_NAME, f"Copy\n{rec}\n({size:,.0f} MB) into\n{os.path.join(fb, 'replays')}?\n\n"
                                             f"Flashback ({instance}) then lists it again and opens it with this edit. "
                                             "The recording where it is now isn't changed.", parent=parent):
            return
        self._run("Putting the recording back in Flashback", lambda _d: fbm.put_back(rec, fb),
                  after=lambda dst: (done and done(dst), messagebox.showinfo(
                      APP_NAME, f"Copied to\n{dst}\n\nIn Flashback, go Back and open Select Replay again to see it.",
                      parent=parent)))

    def _vid_edit_open(self, p: str, scene: int | None = None) -> None:
        from .videoeditor import VideoEditor
        world = self._vid_world_dir()

        def work(_):
            print("Reading the edit and finding its recording…")
            ed = VideoEditor(None, world, edit=p, scene=scene)
            return ed, ed.start()

        def after(r):
            ed, url = r
            if getattr(self, "vid_editor", None):
                self.vid_editor.stop()
            self.vid_editor = ed
            m = ed.vinfo["matches"][0]
            self.vid_status_var.set(f"Live editor for '{m['name']}' ({ed.vinfo['duration']:.1f} s) open in your browser: {url}")
            appwindow.open_page(url)

        self._run("Opening the Flashback edit", work, after)

    def _vid_refresh_panels(self) -> None:
        """Scan Flashback replays & refresh the Year / MC filter choices and table."""
        from . import fbpanel
        try:
            rows = fbpanel.list_panels(data=getattr(self, "data", None))
        except Exception:
            return
        self.fb_panel_rows = rows

        # Populate Year and MC Version filter dropdowns dynamically (matching Find Moments!)
        years = sorted({r["year"] for r in rows if r.get("year")}, reverse=True)
        if hasattr(self, "vid_year_cb"):
            self.vid_year_cb.configure(values=["All years", *years])
            want_yr = self.vid_year_var.get()
            saved_yr = (getattr(self, "_saved_ctx", None) or {}).get("vid_year")
            if want_yr not in ["All years", *years]:
                want_yr = saved_yr if saved_yr in ["All years", *years] else "All years"
                self.vid_year_var.set(want_yr)
            elif want_yr == "All years" and saved_yr in years and getattr(self, "_ctx_loading", False):
                self.vid_year_var.set(saved_yr)
        vers = sorted({(r.get("mc") or r["instance"]) for r in rows if (r.get("mc") or r.get("instance"))}, reverse=True)
        if hasattr(self, "vid_ver_cb"):
            self.vid_ver_cb.configure(values=["Any MC", *vers])
            if self.vid_ver_var.get() not in ["Any MC", *vers]:
                self.vid_ver_var.set("Any MC")
        self._vid_apply_filter()

    def _vid_on_sync_toggle(self) -> None:
        if self.vid_sync_year_var.get() and hasattr(self, "fm_year_var"):
            fm_yr = self.fm_year_var.get()
            vals = list(self.vid_year_cb.cget("values")) if hasattr(self, "vid_year_cb") else []
            if fm_yr in vals and fm_yr != self.vid_year_var.get():
                self.vid_year_var.set(fm_yr)
                self._vid_apply_filter()
        self._save_workspace_context()

    def _vid_on_year_changed(self) -> None:
        self._vid_apply_filter()
        if getattr(self, "vid_sync_year_var", None) and self.vid_sync_year_var.get() and hasattr(self, "fm_year_cb"):
            yr = self.vid_year_var.get()
            fm_vals = list(self.fm_year_cb.cget("values"))
            if yr in fm_vals and self.fm_year_var.get() != yr:
                self.fm_year_var.set(yr)
                self._fm_apply_filter()
        self._save_workspace_context()

    def _vid_update_col_headers(self) -> None:
        tree = getattr(self, "fb_panel_tree", None)
        headings = getattr(self, "_vid_col_headings", None)
        if tree is None or not headings:
            return
        cur = getattr(self, "_vid_col_sort", None)
        for cid, base in headings.items():
            if cur and cur[0] == cid:
                arrow = " ▼" if cur[1] else " ▲"
                tree.heading(cid, text=base + arrow)
            else:
                tree.heading(cid, text=base)

    def _vid_on_sort_combo(self) -> None:
        self._vid_col_sort = None
        self._vid_update_col_headers()
        self._vid_apply_filter()
        self._save_workspace_context()

    def _vid_sort_by_column(self, col_id: str) -> None:
        """Click any Flashback Studio column header to sort ascending / descending."""
        cur = getattr(self, "_vid_col_sort", None)
        if cur and cur[0] == col_id:
            desc = not cur[1]
        else:
            desc = col_id in ("date", "keyframes", "export", "loudness", "counts")
        self._vid_col_sort = (col_id, desc)
        # Keep the Sort combobox label in sync for the most common sorts
        sync_map = {
            ("seq", False): "ID / Seq # (1 → 99)",
            ("seq", True): "ID / Seq # (99 → 1)",
            ("date", False): "Oldest first",
            ("date", True): "Newest first",
            ("type", False): "Type (Safe Copies first)",
            ("type", True): "Type (Originals first)",
            ("progress", False): "Status (Workflow order)",
            ("progress", True): "Status (Unmarked first)",
            ("instance", False): "Instance / MC Version",
            ("replay", False): "Name A–Z",
            ("replay", True): "Name Z–A",
            ("keyframes", True): "Keyframes (Most first)",
            ("export", True): "Export length (Longest first)",
            ("song", False): "Song A–Z",
            ("loudness", True): "Loudness (Loudest first)",
        }
        if (col_id, desc) in sync_map and hasattr(self, "vid_sort_var"):
            self.vid_sort_var.set(sync_map[(col_id, desc)])
        self._vid_update_col_headers()
        self._vid_apply_filter()
        self._save_workspace_context()

    def _vid_apply_filter(self) -> None:
        """Filter, sort, and group Flashback Studio rows by Year / Type / Status / MC Ver / Search."""
        tree = getattr(self, "fb_panel_tree", None)
        if tree is None:
            return
        rows = list(self.fb_panel_rows)
        yr = self.vid_year_var.get() if hasattr(self, "vid_year_var") else "All years"
        tp = self.vid_type_var.get() if hasattr(self, "vid_type_var") else "All types"
        st_flt = self.vid_status_flt_var.get() if hasattr(self, "vid_status_flt_var") else "All statuses"
        ver = self.vid_ver_var.get() if hasattr(self, "vid_ver_var") else "Any MC"
        sort_by = self.vid_sort_var.get() if hasattr(self, "vid_sort_var") else "Recently edited"
        q = self.vid_search_var.get().strip().lower() if hasattr(self, "vid_search_var") else ""

        filtered: list[dict] = []
        for r in rows:
            if yr != "All years" and (r.get("year") or "") != yr:
                continue
            if tp == "Safe Copies" and not r.get("copy"):
                continue
            if tp == "Originals" and r.get("copy"):
                continue
            r_ver = r.get("mc") or r.get("instance") or ""
            if ver != "Any MC" and r_ver != ver and r.get("instance") != ver:
                continue
            rst = (r.get("status") or "").strip()
            if st_flt == "In sequence" and int(r.get("seq_order") or 0) <= 0:
                continue
            elif st_flt == "Active (not Done)" and rst == "Done":
                continue
            elif st_flt == "Has Song / Edits" and not (r.get("has_music") or r.get("captions") or r.get("keyframes_total")):
                continue
            elif st_flt == "Continued clips" and not r.get("is_continued"):
                continue
            elif st_flt == "Unmarked" and rst != "":
                continue
            elif st_flt not in ("All statuses", "In sequence", "Active (not Done)", "Has Song / Edits", "Continued clips", "Unmarked") and rst != st_flt:
                continue
            if q:
                hay = " ".join((
                    r.get("seq_label") or "",
                    r.get("date_label") or "", r.get("year") or "", r.get("instance") or "",
                    r.get("mc") or "", r.get("name") or "", r.get("music_name") or "",
                    r.get("song_part_label") or "", r.get("continued_from") or "",
                    r.get("note") or "", rst,
                )).lower()
                if q not in hay:
                    continue
            filtered.append(r)

        _st_rank = {"Done": 0, "Exported": 1, "Nearly Done": 2, "Editing": 3, "Planned": 4, "": 5}

        def _num_export(r: dict) -> float:
            es = r.get("export_sec")
            if es is not None:
                return float(es)
            return float((r.get("total_ticks") or 0) / 20.0)

        def _num_loud(r: dict) -> float:
            v = r.get("effective_db")
            return float(v) if v is not None else -999.0

        col_sort = getattr(self, "_vid_col_sort", None)
        if col_sort is not None:
            cid, desc = col_sort
            if cid == "seq":
                if not desc:
                    filtered.sort(key=lambda r: (0 if int(r.get("seq_order") or 0) > 0 else 1, int(r.get("seq_order") or 0), r.get("sort_ts") or 0.0, (r.get("name") or "").lower()))
                else:
                    filtered.sort(key=lambda r: (0 if int(r.get("seq_order") or 0) > 0 else 1, -int(r.get("seq_order") or 0), -(r.get("sort_ts") or 0.0), (r.get("name") or "").lower()))
            elif cid == "date":
                filtered.sort(key=lambda r: (r.get("sort_ts") or 0.0, (r.get("name") or "").lower()), reverse=desc)
            elif cid == "instance":
                filtered.sort(key=lambda r: ((r.get("instance") or "").lower(), (r.get("mc") or "").lower(), (r.get("name") or "").lower()), reverse=desc)
            elif cid == "type":
                filtered.sort(key=lambda r: (0 if r.get("copy") else 1, r.get("sort_ts") or 0.0, (r.get("name") or "").lower()), reverse=desc)
            elif cid == "progress":
                filtered.sort(key=lambda r: (_st_rank.get((r.get("status") or "").strip(), 5), int(r.get("seq_order") or 9999), (r.get("name") or "").lower()), reverse=desc)
            elif cid == "replay":
                filtered.sort(key=lambda r: (r.get("name") or "").lower(), reverse=desc)
            elif cid == "keyframes":
                filtered.sort(key=lambda r: (int(r.get("keyframes_total") or 0), (r.get("name") or "").lower()), reverse=desc)
            elif cid == "export":
                filtered.sort(key=lambda r: (_num_export(r), (r.get("name") or "").lower()), reverse=desc)
            elif cid == "song":
                filtered.sort(key=lambda r: (0 if r.get("has_music") else 1, (r.get("music_name") or "~~~").lower(), (r.get("name") or "").lower()), reverse=desc)
            elif cid == "loudness":
                filtered.sort(key=lambda r: (_num_loud(r), (r.get("name") or "").lower()), reverse=desc)
            elif cid == "song_part":
                filtered.sort(key=lambda r: (0 if r.get("has_music") else 1, float(r.get("song_start_sec") or 99999.0), (r.get("name") or "").lower()), reverse=desc)
            elif cid == "counts":
                filtered.sort(key=lambda r: (int(r.get("captions") or 0) + int(r.get("events") or 0), (r.get("name") or "").lower()), reverse=desc)
            elif cid == "note":
                filtered.sort(key=lambda r: (0 if (r.get("note") or "").strip() else 1, (r.get("note") or "~~~").lower(), (r.get("name") or "").lower()), reverse=desc)
        elif sort_by in ("Sequence order", "ID / Seq # (1 → 99)"):
            filtered.sort(key=lambda r: (
                0 if int(r.get("seq_order") or 0) > 0 else 1,
                int(r.get("seq_order") or 0),
                r.get("sort_ts") or 0.0,
                (r.get("name") or "").lower(),
            ))
        elif sort_by == "ID / Seq # (99 → 1)":
            filtered.sort(key=lambda r: (
                0 if int(r.get("seq_order") or 0) > 0 else 1,
                -int(r.get("seq_order") or 0),
                -(r.get("sort_ts") or 0.0),
                (r.get("name") or "").lower(),
            ))
        elif sort_by == "Oldest first":
            filtered.sort(key=lambda r: (r.get("sort_ts") or 0.0, (r.get("name") or "").lower()))
        elif sort_by == "Newest first":
            filtered.sort(key=lambda r: (-(r.get("sort_ts") or 0.0), (r.get("name") or "").lower()))
        elif sort_by == "Type (Safe Copies first)":
            filtered.sort(key=lambda r: (0 if r.get("copy") else 1, -(r.get("sort_ts") or 0.0), (r.get("name") or "").lower()))
        elif sort_by == "Type (Originals first)":
            filtered.sort(key=lambda r: (1 if r.get("copy") else 0, -(r.get("sort_ts") or 0.0), (r.get("name") or "").lower()))
        elif sort_by == "Status (Workflow order)":
            filtered.sort(key=lambda r: (_st_rank.get((r.get("status") or "").strip(), 5), 0 if int(r.get("seq_order") or 0) > 0 else 1, int(r.get("seq_order") or 0), (r.get("name") or "").lower()))
        elif sort_by == "Status (Unmarked first)":
            filtered.sort(key=lambda r: (0 if not (r.get("status") or "").strip() else 1, _st_rank.get((r.get("status") or "").strip(), 5), (r.get("name") or "").lower()))
        elif sort_by == "Instance / MC Version":
            filtered.sort(key=lambda r: ((r.get("instance") or "").lower(), (r.get("mc") or "").lower(), -(r.get("sort_ts") or 0.0)))
        elif sort_by == "Name A–Z":
            filtered.sort(key=lambda r: (r.get("name") or "").lower())
        elif sort_by == "Name Z–A":
            filtered.sort(key=lambda r: (r.get("name") or "").lower(), reverse=True)
        elif sort_by == "Keyframes (Most first)":
            filtered.sort(key=lambda r: (-int(r.get("keyframes_total") or 0), (r.get("name") or "").lower()))
        elif sort_by == "Export length (Longest first)":
            filtered.sort(key=lambda r: (-_num_export(r), (r.get("name") or "").lower()))
        elif sort_by == "Song A–Z":
            filtered.sort(key=lambda r: (0 if r.get("has_music") else 1, (r.get("music_name") or "~~~").lower(), float(r.get("song_start_sec") or 0.0)))
        elif sort_by == "Loudness (Loudest first)":
            filtered.sort(key=lambda r: (-_num_loud(r), (r.get("name") or "").lower()))

        sel = tree.selection()
        keep_uid = sel[0] if sel and not sel[0].startswith("__year__|") else None
        tree.delete(*tree.get_children())

        def _insert_row(r: dict) -> str:
            iid = f"{r['flashback']}|{r['uuid']}"
            tree.insert("", "end", iid=iid, values=self._vid_row_values(r))
            return iid

        first_real_iid: str | None = None
        # When showing "All years" and multiple years exist, visually separate them into year sections!
        distinct_years = sorted({r.get("year") or "Other" for r in filtered},
                                key=lambda y: (0 if y.isdigit() else 1, -int(y) if y.isdigit() else 0))
        if yr == "All years" and len(distinct_years) > 1:
            if sort_by == "Oldest first":
                distinct_years = sorted(distinct_years, key=lambda y: (0 if y.isdigit() else 1, int(y) if y.isdigit() else 9999))
            for y_grp in distinct_years:
                grp_rows = [r for r in filtered if (r.get("year") or "Other") == y_grp]
                copies_n = sum(1 for r in grp_rows if r.get("copy"))
                seq_n = sum(1 for r in grp_rows if int(r.get("seq_order") or 0) > 0)
                seq_s = f", {seq_n} in sequence" if seq_n else ""
                hdr_txt = f"━━ {y_grp}  ({len(grp_rows)} replay{'s' if len(grp_rows) != 1 else ''}, {copies_n} safe cop{'ies' if copies_n != 1 else 'y'}{seq_s}) ━━"
                tree.insert("", "end", iid=f"__year__|{y_grp}",
                            values=("", f"▸ {y_grp}", "", "", "", hdr_txt, "", "", "", "", "", "", ""),
                            tags=("year_hdr",))
                for r in grp_rows:
                    iid = _insert_row(r)
                    if first_real_iid is None:
                        first_real_iid = iid
        else:
            for r in filtered:
                iid = _insert_row(r)
                if first_real_iid is None:
                    first_real_iid = iid

        if hasattr(self, "vid_count_var"):
            by_yr: dict[str, int] = {}
            for r in rows:
                yk = r.get("year") or "?"
                by_yr[yk] = by_yr.get(yk, 0) + 1
            yr_summary = ", ".join(f"{k}: {by_yr[k]}" for k in sorted(by_yr.keys()))
            tot_kf = sum(int(r.get("keyframes_total") or 0) for r in filtered)
            tot_songs = sum(int(r.get("song_count") or (1 if r.get("has_music") else 0)) for r in filtered)
            tot_caps = sum(int(r.get("captions") or 0) for r in filtered)
            tot_mks = sum(int(r.get("markers") or 0) for r in filtered)
            self.vid_count_var.set(
                f"{len(filtered)}/{len(rows)} shown"
                + (f" ({yr_summary})" if yr_summary else "")
                + f"  ·  🎬 {tot_kf:,} kf  ·  ♪ {tot_songs} song(s)"
                + (f"  ·  💬 {tot_caps} cap(s)" if tot_caps else "")
                + (f"  ·  📍 {tot_mks} marker(s)" if tot_mks else "")
            )

        if keep_uid and tree.exists(keep_uid):
            tree.selection_set(keep_uid)
        elif first_real_iid and tree.exists(first_real_iid):
            tree.selection_set(first_real_iid)
        self._vid_on_select(auto_save_prev=False)
        self._niche_sync_target_dropdown()

    @staticmethod
    def _vid_row_values(r: dict) -> tuple:
        note_one_line = (r.get("note") or "").replace("\r", " ").replace("\n", " ").strip()
        return (
            r.get("seq_label") or "—",
            r.get("date_label") or "—",
            r["instance"],
            "Safe Copy" if r["copy"] else "Original",
            r.get("status") or "—",
            r["name"],
            r.get("keyframes_short") or "—",
            r.get("export_label") or "—",
            r["music_name"] or "—",
            r.get("loudness_label") or "—",
            r.get("song_part_label") or "—",
            f"{r['captions']}/{r['events']}",
            note_one_line or "—",
        )

    def _vid_apply_seq_spin(self) -> None:
        pick = self._vid_selected_panel()
        if not pick or not hasattr(self, "vid_seq_var"):
            return
        raw = self.vid_seq_var.get().strip()
        try:
            val = max(0, min(999, int(raw or "0")))
        except ValueError:
            self.vid_seq_var.set(str(int(pick.get("seq_order") or 0)))
            return
        if val == int(pick.get("seq_order") or 0):
            return
        self._vid_set_seq(pick, val)

    def _vid_set_seq(self, pick: dict, val: int, *, quiet: bool = False) -> None:
        from . import fbpanel
        old_val = int(pick.get("seq_order") or 0)
        val = max(0, min(999, int(val or 0)))
        try:
            res = fbpanel.set_sequence_order(
                pick["flashback"], pick["uuid"], val,
                name=pick["name"], file=pick["file"], copy=pick["copy"],
            )
        except Exception as exc:
            if not quiet:
                messagebox.showerror(APP_NAME, f"Could not save sequence number: {exc}")
            return
        if old_val != res["seq_order"]:
            self._push_undo({
                "kind": "vid_seq",
                "label": f"Sequence #{old_val} → #{res['seq_order']} ({pick['name'][:28]})",
                "flashback": pick["flashback"],
                "uuid": pick["uuid"],
                "name": pick["name"],
                "file": pick["file"],
                "copy": pick["copy"],
                "before": old_val,
                "after": res["seq_order"],
            })
        pick["seq_order"] = res["seq_order"]
        pick["seq_label"] = res["seq_label"]
        if hasattr(self, "vid_seq_var"):
            self.vid_seq_var.set(str(res["seq_order"]))
        if self.vid_sort_var.get() == "Sequence order" or self.vid_status_flt_var.get() == "In sequence":
            self._vid_apply_filter()
        else:
            key = f"{pick['flashback']}|{pick['uuid']}"
            if self.fb_panel_tree.exists(key):
                self.fb_panel_tree.item(key, values=self._vid_row_values(pick))
            self._vid_on_select(auto_save_prev=False)
        if not quiet:
            lbl = res["seq_label"] if res["seq_order"] > 0 else "unassigned"
            self.vid_status_var.set(f"Saved sequence order {lbl} for '{pick['name']}'.")

    def _vid_next_seq(self) -> None:
        from . import fbpanel
        pick = self._vid_selected_panel()
        if not pick:
            messagebox.showinfo(APP_NAME, "Select a recording in Flashback Studio first.")
            return
        yr = self.vid_year_var.get() if hasattr(self, "vid_year_var") else ""
        if yr == "All years":
            yr = pick.get("year") or ""
        nxt = fbpanel.next_free_seq_order(self.fb_panel_rows, year=yr)
        self._vid_set_seq(pick, nxt)

    def _vid_clear_seq(self) -> None:
        picks = self._vid_selected_panels()
        if not picks:
            return
        for p in picks:
            self._vid_set_seq(p, 0, quiet=(len(picks) > 1))
        if len(picks) > 1:
            self._vid_apply_filter()
            self.vid_status_var.set(f"Cleared sequence numbers on {len(picks)} recordings.")

    def _vid_move_seq(self, delta: int) -> None:
        from . import fbpanel
        pick = self._vid_selected_panel()
        if not pick:
            return
        yr = self.vid_year_var.get() if hasattr(self, "vid_year_var") else "All years"
        scope = [
            r for r in self.fb_panel_rows
            if int(r.get("seq_order") or 0) > 0
            and (yr == "All years" or (r.get("year") or "") == yr)
        ]
        scope.sort(key=lambda r: (int(r.get("seq_order") or 0), r.get("sort_ts") or 0.0, (r.get("name") or "").lower()))
        cur_ord = int(pick.get("seq_order") or 0)
        if cur_ord <= 0:
            # If unsequenced, assign it the next free slot first!
            nxt = fbpanel.next_free_seq_order(self.fb_panel_rows, year="" if yr == "All years" else yr)
            self._vid_set_seq(pick, nxt)
            return
        idx = next((i for i, r in enumerate(scope) if r["uuid"] == pick["uuid"] and r["flashback"] == pick["flashback"]), -1)
        if idx < 0:
            return
        tgt = idx + delta
        if 0 <= tgt < len(scope):
            other = scope[tgt]
            new_a, _new_b = fbpanel.swap_sequence_order(pick, other)
            self._vid_apply_filter()
            key = f"{pick['flashback']}|{pick['uuid']}"
            if self.fb_panel_tree.exists(key):
                self.fb_panel_tree.selection_set(key)
                self.fb_panel_tree.see(key)
                self._vid_on_select(auto_save_prev=False)
            self.vid_status_var.set(f"Moved '{pick['name']}' to sequence #{new_a:02d}.")
        elif delta < 0 and cur_ord > 1:
            self._vid_set_seq(pick, cur_ord - 1)
        elif delta > 0 and cur_ord < 999:
            self._vid_set_seq(pick, cur_ord + 1)

    def _vid_autonumber_selected(self) -> None:
        from . import fbpanel
        picks = self._vid_selected_panels()
        if not picks:
            return
        yr = self.vid_year_var.get() if hasattr(self, "vid_year_var") else ""
        if yr == "All years":
            yr = picks[0].get("year") or ""
        # Start after existing sequenced rows NOT in this selection
        sel_keys = {(p["flashback"], p["uuid"]) for p in picks}
        others = [r for r in self.fb_panel_rows if (r["flashback"], r["uuid"]) not in sel_keys]
        start_n = fbpanel.next_free_seq_order(others, year=yr)
        fbpanel.renumber_sequence(picks, start=start_n)
        self._vid_apply_filter()
        self.vid_status_var.set(
            f"Numbered {len(picks)} recording(s) in order: #{start_n:02d} → #{start_n + len(picks) - 1:02d}."
        )

    def _vid_compact_seq(self) -> None:
        from . import fbpanel
        yr = self.vid_year_var.get() if hasattr(self, "vid_year_var") else "All years"
        seq_rows = [
            r for r in self.fb_panel_rows
            if int(r.get("seq_order") or 0) > 0
            and (yr == "All years" or (r.get("year") or "") == yr)
        ]
        if not seq_rows:
            messagebox.showinfo(APP_NAME, "No recordings have a sequence # assigned yet.")
            return
        seq_rows.sort(key=lambda r: (int(r.get("seq_order") or 0), r.get("sort_ts") or 0.0, (r.get("name") or "").lower()))
        fbpanel.renumber_sequence(seq_rows, start=1)
        self._vid_apply_filter()
        self.vid_status_var.set(f"Compacted sequence numbers cleanly to #01 → #{len(seq_rows):02d}.")

    def _vid_send_seq_to_montage(self) -> None:
        from . import montage as mo
        if not getattr(self, "mon_current", None):
            self._mon_refresh_list()
        if not getattr(self, "mon_current", None):
            messagebox.showinfo(APP_NAME, "Create a Montage project in the Montage tab first.")
            return
        yr = self.vid_year_var.get() if hasattr(self, "vid_year_var") else "All years"
        yr_arg = yr if (yr and yr.isdigit()) else ""
        res = mo.sync_flashback_sequence(self.mon_current, panels=self.fb_panel_rows, year_filter=yr_arg)
        if res["total_sequenced"] == 0:
            messagebox.showinfo(
                APP_NAME,
                "No recordings have a saved sequence # yet.\n\n"
                "Set Seq # (1, 2, 3…) on your recordings here or in-game in Flashback, then click this again!",
            )
            return
        self._mon_render_tables()
        self.vid_status_var.set(
            f"Synced {res['total_sequenced']} sequenced clip(s) into Montage '{self.mon_current['name']}' "
            f"(+{res['added']} new, {res['updated']} updated in order)."
        )
        # Switch to Montage tab so user immediately sees their ordered playlist!
        try:
            for tid in self.nb.tabs():
                if self.nb.tab(tid, "text") == "Montage":
                    self.nb.select(tid)
                    break
        except Exception:
            pass

    def _vid_mark_note_dirty(self) -> None:
        self._vid_note_dirty = True
        if hasattr(self, "vid_note_saved_var"):
            self.vid_note_saved_var.set("Unsaved (Ctrl+S)")

    def _vid_save_note(self, *, quiet: bool = False, key_override: str | None = None) -> None:
        """Persist the Status & Notes box into the selected replay's MCSM sidecar JSON."""
        from . import fbpanel
        key = key_override or getattr(self, "_vid_active_key", None)
        if not key:
            pick = self._vid_selected_panel()
            if not pick:
                if not quiet:
                    messagebox.showinfo(APP_NAME, "Select a replay in the table first.")
                return
            key = f"{pick['flashback']}|{pick['uuid']}"
        pick = next((r for r in self.fb_panel_rows if f"{r['flashback']}|{r['uuid']}" == key), None)
        if not pick or not hasattr(self, "vid_note_txt"):
            return
        old_note = pick.get("note") or ""
        old_status = pick.get("status") or ""
        note_val = self.vid_note_txt.get("1.0", "end-1c").strip()
        status_val = self.vid_note_status_var.get().strip()
        try:
            fbpanel.set_note(
                pick["flashback"], pick["uuid"],
                note=note_val, status=status_val,
                name=pick["name"], file=pick["file"], copy=pick["copy"],
            )
        except Exception as exc:
            if not quiet:
                messagebox.showerror(APP_NAME, f"Could not save note: {exc}")
            return
        if old_note != note_val or old_status != status_val:
            self._push_undo({
                "kind": "vid_note",
                "label": f"Replay note/status ({pick['name'][:28]})",
                "flashback": pick["flashback"],
                "uuid": pick["uuid"],
                "name": pick["name"],
                "file": pick["file"],
                "copy": pick["copy"],
                "before": {"note": old_note, "status": old_status},
                "after": {"note": note_val, "status": status_val},
            })
        pick["note"] = note_val
        pick["status"] = status_val
        self._vid_note_dirty = False
        self.vid_note_saved_var.set("Saved ✓")
        tree = getattr(self, "fb_panel_tree", None)
        if tree is not None and tree.exists(key):
            tree.item(key, values=self._vid_row_values(pick))
        if not quiet:
            self.vid_status_var.set(f"Saved note for '{pick['name']}'.")

    def _vid_on_select(self, *, auto_save_prev: bool = True) -> None:
        """Update the Selected Replay Details & Notes box when the table selection changes."""
        if auto_save_prev and getattr(self, "_vid_note_dirty", False) and getattr(self, "_vid_active_key", None):
            self._vid_save_note(quiet=True, key_override=self._vid_active_key)
        pick = self._vid_selected_panel()
        dbox = getattr(self, "vid_detail_txt", None)
        nbox = getattr(self, "vid_note_txt", None)
        if dbox is None or nbox is None:
            return
        if not pick:
            self._vid_active_key = None
            self._vid_note_dirty = False
            dbox.configure(state="normal")
            dbox.delete("1.0", "end")
            dbox.insert("1.0", "Select a replay above to inspect its keyframes, export span, songs, captions & notes.")
            dbox.configure(state="disabled")
            self.vid_note_status_var.set("")
            if hasattr(self, "vid_seq_var"):
                self.vid_seq_var.set("0")
            nbox.delete("1.0", "end")
            self.vid_note_saved_var.set("")
            self._vid_rec_tl_data = None
            if hasattr(self, "vid_rec_canvas"):
                self._draw_recording_timeline(self.vid_rec_canvas, None, self.vid_rec_hdr_var)
            return
        self._vid_active_key = f"{pick['flashback']}|{pick['uuid']}"
        kind = "Safe Copy" if pick["copy"] else "Original (protected)"
        seq_txt = f"Seq #{int(pick['seq_order']):02d}  •  " if int(pick.get("seq_order") or 0) > 0 else ""
        scenes_txt = (f"Scene: {pick.get('scene_name') or 'Main'}"
                      + (f" ({pick.get('scenes')} scenes)" if (pick.get("scenes") or 0) > 1 else ""))
        line1 = (f"{seq_txt}{pick['name']}  •  {pick['instance']}  •  {kind}  •  "
                 f"Length: {pick.get('duration_label') or '—'}  •  Export: {pick.get('export_range_label') or 'Not set'}  •  {scenes_txt}")
        kf_tot = pick.get("keyframes_total") or 0
        kf_det = pick.get("keyframes_detail") or "No keyframes yet"
        caps_txt = f"{pick['captions']} 3D caption(s)" + (f" in {pick.get('groups')} group(s)" if pick.get("groups") else "")
        line2 = f"Keyframes ({kf_tot}): {kf_det}   |   {caps_txt}   |   {pick['events']} server events"
        slist = pick.get("song_list") or []
        if slist:
            prefix = "↪ " if pick.get("is_continued") else ""
            line3 = f"Songs ({len(slist)}): {prefix}" + "  •  ".join(slist)
            loud_lbl = pick.get("loudness_label") or ""
            if loud_lbl and loud_lbl != "—":
                pk_s = f", Peak {pick['out_peak_db']:.1f} dB" if pick.get("out_peak_db") is not None else ""
                eq_b, eq_m, eq_t = pick.get("eq_bass", 0.0), pick.get("eq_mid", 0.0), pick.get("eq_treble", 0.0)
                eq_s = f" | EQ B{eq_b:+.0f}/M{eq_m:+.0f}/T{eq_t:+.0f}" if any(abs(x) > 0.05 for x in (eq_b, eq_m, eq_t)) else ""
                line3 += f"   |   Level: {loud_lbl}{pk_s}{eq_s}"
            if pick.get("continued_from"):
                line3 += f"  •  continued from '{pick['continued_from']}'"
            elif pick.get("is_continued"):
                line3 += "  •  continued clip"
            if pick.get("continued_in"):
                line3 += f"  •  continues in → '{pick['continued_in']}'"
        else:
            line3 = "Songs: none attached yet (attach here or inside Flashback -> MCSM -> Music & Beats)"
        exp_f = pick.get("exported_file") or ""
        if exp_f:
            exp_ok = os.path.isfile(exp_f)
            line3 += f"   |   Exported: {os.path.basename(exp_f)}" + ("" if exp_ok else " (moved/missing)")
        dbox.configure(state="normal")
        dbox.delete("1.0", "end")
        dbox.insert("1.0", f"{line1}\n{line2}\n{line3}")
        dbox.configure(state="disabled")

        self.vid_note_status_var.set(pick.get("status") or "")
        if hasattr(self, "vid_seq_var"):
            self.vid_seq_var.set(str(int(pick.get("seq_order") or 0)))
        nbox.delete("1.0", "end")
        if pick.get("note"):
            nbox.insert("1.0", pick["note"])
        self._vid_note_dirty = False
        self.vid_note_saved_var.set("Saved ✓" if (pick.get("note") or pick.get("status")) else "")
        if hasattr(self, "vid_rec_canvas"):
            try:
                from . import fbpanel as _fbp
                self._vid_rec_tl_data = _fbp.recording_timeline_data(
                    pick["flashback"], pick["uuid"], total_ticks=int(pick.get("total_ticks") or 0),
                )
            except Exception:
                self._vid_rec_tl_data = None
            self._draw_recording_timeline(self.vid_rec_canvas, self._vid_rec_tl_data, self.vid_rec_hdr_var)
        self._niche_sync_target_dropdown()

    def _vid_selected_panel(self) -> dict | None:
        tree = getattr(self, "fb_panel_tree", None)
        if tree is None:
            return None
        sel = tree.selection()
        if not sel:
            return None
        key = sel[0]
        for r in self.fb_panel_rows:
            if f"{r['flashback']}|{r['uuid']}" == key:
                return r
        return None

    def _vid_panel_menu(self, ev) -> None:
        """Right-click menu on Flashback Studio rows: open replay/exports in Explorer, copy, music, delete."""
        tree = self.fb_panel_tree
        iid = tree.identify_row(ev.y)
        if not iid:
            return
        if iid not in tree.selection():
            tree.selection_set(iid)
        pick = next((r for r in self.fb_panel_rows if f"{r['flashback']}|{r['uuid']}" == iid), None)
        if not pick:
            return
        replay_zip = os.path.join(pick["flashback"], "replays", pick["file"])
        exports_dir = os.path.join(pick["flashback"], "exports")
        menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label="▶ Open in Flashback", command=self._vid_open_flashback)
        menu.add_command(label="Export clip(s)… (Advanced)", command=self._vid_export_dialog)
        menu.add_command(label="Edit note / status", command=lambda: self.vid_note_txt.focus_set())

        seq_menu = tk.Menu(menu, tearoff=False)
        from . import fbpanel as _fbp_seq
        _yr_s = self.vid_year_var.get() if hasattr(self, "vid_year_var") else ""
        _nxt_s = _fbp_seq.next_free_seq_order(
            self.fb_panel_rows, year=(pick.get("year") or "") if _yr_s == "All years" else _yr_s,
        )
        seq_menu.add_command(label=f"Assign next sequence # (#{_nxt_s:02d})", command=self._vid_next_seq)
        seq_menu.add_command(label="Move up in sequence (▲)", command=lambda: self._vid_move_seq(-1))
        seq_menu.add_command(label="Move down in sequence (▼)", command=lambda: self._vid_move_seq(1))
        seq_menu.add_separator()
        seq_menu.add_command(label="Auto-number selected in order (1, 2, 3…)", command=self._vid_autonumber_selected)
        seq_menu.add_command(label="Compact all sequence numbers (1, 2, 3…)", command=self._vid_compact_seq)
        seq_menu.add_command(label="Clear sequence #", command=self._vid_clear_seq)
        seq_menu.add_separator()
        seq_menu.add_command(label="Send sequence → Montage", command=self._vid_send_seq_to_montage)
        menu.add_cascade(label="Sequence order (#)", menu=seq_menu)
        if pick.get("continued_from_key"):
            cf_lbl = pick.get("continued_from") or "previous clip"
            if len(cf_lbl) > 36:
                cf_lbl = cf_lbl[:35] + "…"
            menu.add_command(
                label=f"↩ Jump to previous clip ({cf_lbl})",
                command=lambda k=pick["continued_from_key"]: self._vid_select_by_key(k),
            )
        if pick.get("continued_in_key"):
            ci_lbl = pick.get("continued_in") or "next clip"
            if len(ci_lbl) > 36:
                ci_lbl = ci_lbl[:35] + "…"
            menu.add_command(
                label=f"↪ Jump to next clip ({ci_lbl})",
                command=lambda k=pick["continued_in_key"]: self._vid_select_by_key(k),
            )
        menu.add_separator()
        menu.add_command(
            label="Open replay in folder",
            command=lambda: show_in_folder(replay_zip if os.path.isfile(replay_zip) else os.path.join(pick["flashback"], "replays")),
        )
        menu.add_command(
            label="Open Flashback folder",
            command=lambda: open_path(pick["flashback"]),
        )
        if os.path.isdir(exports_dir):
            menu.add_command(label="Open Flashback exports folder", command=lambda: open_path(exports_dir))
        exp_file = pick.get("exported_file") or ""
        if exp_file and os.path.isfile(exp_file):
            menu.add_command(label="Open exported clip in folder", command=lambda p=exp_file: show_in_folder(p))
        menu.add_command(label="Open organized Montage Clips folder", command=self._vid_open_clips_folder)
        menu.add_separator()
        menu.add_command(label="Make safe copy", command=self._vid_make_copy)
        menu.add_command(label="Split / Trim into parts…", command=self._vid_split_trim_dialog)
        menu.add_command(label="🔗 Combine / Stitch recordings into 1 replay…", command=self._vid_combine_replays_dialog)
        menu.add_command(label="Convert .mcpr → Flashback 1.21.5…", command=self._vid_convert_mcpr_dialog)
        menu.add_command(label="Make next Part copy (Part 2 / Part 3…)", command=self._niche_make_part_copy)
        menu.add_command(label="Attach / change song…", command=self._vid_panel_music)
        menu.add_command(label="Suggest Music for this scene…", command=self._vid_suggest_music)
        menu.add_command(label="🛡 Copyright Test songs…", command=lambda: self._open_copyright_test_dialog(source="flashback"))
        menu.add_command(label="View all Song Parts…", command=self._vid_song_parts_dialog)
        menu.add_command(label="Volume Equaliser…", command=self._vid_equaliser_dialog)
        menu.add_command(
            label="Sync keyframes to lyrics…",
            command=lambda p=pick: self._vid_sync_kf_lyrics_dialog(p),
            state="normal" if (pick.get("lyrics_count") and pick.get("keyframes_total")) else "disabled",
        )
        from . import fbpanel as _fbp_h
        handoff = _fbp_h.read_music_handoff()
        if handoff:
            h_name = (handoff.get("name") or "song")
            if len(h_name) > 26:
                h_name = h_name[:25] + "…"
            h_sec = float(handoff.get("next_offset_sec") or 0.0)
            h_lbl = f"Continue '{h_name}' (@ {int(h_sec // 60)}:{h_sec % 60:04.1f})"
            menu.add_command(label=h_lbl, command=self._vid_continue_handoff)
        menu.add_command(
            label="Remove song",
            command=self._vid_panel_clear_music,
            state="normal" if pick.get("has_music") else "disabled",
        )
        menu.add_separator()
        menu.add_command(
            label="Delete safe copy",
            command=self._vid_delete_copy,
            state="normal" if pick.get("copy") else "disabled",
        )
        try:
            menu.tk_popup(ev.x_root, ev.y_root)
        finally:
            menu.grab_release()

    def _vid_select_by_key(self, key: str) -> None:
        tree = getattr(self, "fb_panel_tree", None)
        if tree is None or not key:
            return
        if not tree.exists(key):
            # If hidden by filters, switch Year/Status back to All and re-select
            if hasattr(self, "vid_year_var"):
                self.vid_year_var.set("All years")
            if hasattr(self, "vid_status_flt_var"):
                self.vid_status_flt_var.set("All statuses")
            self._vid_apply_filter()
        if tree.exists(key):
            tree.selection_set(key)
            tree.see(key)
            self._vid_on_select()

    def _vid_open_clips_folder(self) -> None:
        from . import montage as mo
        cfg = mo.load_export_config()
        folder = cfg.get("active_folder") or os.path.join(mo.default_videos_dir(), "2025 Montage Clips")
        os.makedirs(folder, exist_ok=True)
        open_path(folder)

    def _vid_song_parts_dialog(self) -> None:
        """Visual overview of all songs and every split/part across Flashback clips, with 1-click handoff reset."""
        from . import fbpanel

        rows = list(getattr(self, "fb_panel_rows", None) or [])
        if not rows:
            self._vid_refresh_panels()
            rows = list(getattr(self, "fb_panel_rows", None) or [])
        if not any(r.get("has_music") for r in rows):
            messagebox.showinfo(APP_NAME, "No Flashback recordings have a song attached yet.")
            return

        win = tk.Toplevel(self.root)
        win.title("Song Parts & Splits Overview")
        win.geometry("1020x580")
        win.minsize(820, 460)
        win.transient(self.root)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(2, weight=1)

        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(background=pal["bg"])
        _set_windows_titlebar_dark(win, _DARK_ACTIVE)

        # Row 0: Song selector + Year filter + Current Continue Split badge
        top = ttk.Frame(win, padding=(12, 10, 12, 6))
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)

        ttk.Label(top, text="Song:", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w", padx=(0, 6))
        song_var = tk.StringVar()
        song_cb = ttk.Combobox(top, textvariable=song_var, state="readonly", width=46)
        song_cb.grid(row=0, column=1, sticky="ew", padx=(0, 10))

        ttk.Label(top, text="Year:").grid(row=0, column=2, sticky="w", padx=(0, 4))
        years_avail = sorted({r["year"] for r in rows if r.get("has_music") and r.get("year")}, reverse=True)
        init_yr = self.vid_year_var.get() if hasattr(self, "vid_year_var") else "All years"
        if init_yr not in ["All years", *years_avail]:
            init_yr = "All years"
        yr_var = tk.StringVar(value=init_yr)
        yr_cb = ttk.Combobox(top, textvariable=yr_var, state="readonly", width=10, values=["All years", *years_avail])
        yr_cb.grid(row=0, column=3, sticky="w", padx=(0, 10))

        handoff_lbl_var = tk.StringVar(value="")
        ttk.Label(top, textvariable=handoff_lbl_var, foreground=pal["h1"], font=("Segoe UI", 9)).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(6, 0)
        )

        # Row 1: Visual Horizontal Song Timeline Bar (Canvas)
        cv_bg = "#131720" if _DARK_ACTIVE else "#f4f6fa"
        cv_border = pal.get("border", "#30363d" if _DARK_ACTIVE else "#d0d7de")
        cv = tk.Canvas(win, height=112, bg=cv_bg, highlightthickness=1, highlightbackground=cv_border, cursor="hand2")
        cv.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))

        # Row 2: Chronological Song Parts Table
        twrap = ttk.Frame(win, padding=(12, 0, 12, 6))
        twrap.grid(row=2, column=0, sticky="nsew")
        twrap.columnconfigure(0, weight=1)
        twrap.rowconfigure(0, weight=1)

        cols = ("seq", "year", "range", "len", "check", "status", "replay", "from", "note")
        tree = ttk.Treeview(twrap, columns=cols, show="headings", selectmode="browse")
        for cid, htxt, w, anc in (
            ("seq", "#", 44, "center"),
            ("year", "Year", 52, "center"),
            ("range", "Song Range", 122, "w"),
            ("len", "Len", 58, "center"),
            ("check", "Check", 135, "w"),
            ("status", "Status", 72, "center"),
            ("replay", "Replay", 255, "w"),
            ("from", "Continued From", 145, "w"),
            ("note", "Notes", 95, "w"),
        ):
            tree.heading(cid, text=htxt)
            tree.column(cid, width=w, anchor=anc, stretch=(cid == "replay"))
        tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(twrap, orient="vertical", command=tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=sb.set)

        # Row 3: 1-Click Actions
        bot = ttk.Frame(win, padding=(12, 6, 12, 10))
        bot.grid(row=3, column=0, sticky="ew")
        status_var = tk.StringVar(value="Click any coloured block on the song bar or row below; double-click to open in Flashback.")

        state_box: dict = {"groups": [], "cur_group": None, "bar_rects": []}
        sel_pick = self._vid_selected_panel()
        init_song_key = sel_pick.get("song_key") if sel_pick and sel_pick.get("has_music") else None

        def _fmt_s(sec: float) -> str:
            s = max(0.0, float(sec))
            return f"{int(s // 60)}:{s % 60:04.1f}"

        def _selected_part() -> dict | None:
            g = state_box["cur_group"]
            sel = tree.selection()
            if not g or not sel:
                return None
            idx = int(sel[0])
            return g["parts"][idx] if 0 <= idx < len(g["parts"]) else None

        def _refresh_handoff_banner() -> None:
            h = fbpanel.read_music_handoff()
            if not h:
                handoff_lbl_var.set("Saved 'Continue song' split: (none saved yet)")
            else:
                off = float(h.get("next_offset_sec") or 0.0)
                nm = h.get("name") or os.path.basename(h.get("file") or "")
                frm = h.get("from_replay") or ""
                handoff_lbl_var.set(f"Active 'Continue song' split (cyan line): {nm} @ {_fmt_s(off)}" + (f"  (from {frm})" if frm else ""))

        def _draw_bar() -> None:
            cv.delete("all")
            state_box["bar_rects"] = []
            g = state_box["cur_group"]
            w = max(400, cv.winfo_width())
            h = max(90, cv.winfo_height())
            if not g or not g["parts"]:
                cv.create_text(w // 2, h // 2, text="No clips use this song in the selected year.", fill=pal["muted"])
                return
            dur = max(1.0, float(g["duration_sec"] or 0.0), max(p["end_sec"] for p in g["parts"]))
            pad_l, pad_r = 18, 18
            span_w = max(60, w - pad_l - pad_r)

            def x_of(sec: float) -> float:
                return pad_l + (max(0.0, min(dur, sec)) / dur) * span_w

            # Axis & 30s ticks
            axis_y = h - 20
            cv.create_line(pad_l, axis_y, w - pad_r, axis_y, fill=cv_border, width=2)
            step = 30 if dur <= 360 else 60
            t = 0
            while t <= dur + 0.1:
                x = x_of(t)
                cv.create_line(x, axis_y - 4, x, axis_y + 4, fill=pal["muted"])
                cv.create_text(x, axis_y + 11, text=f"{int(t // 60)}:{int(t % 60):02d}", fill=pal["muted"], font=("Segoe UI", 8))
                t += step

            # Assign non-overlapping horizontal lanes so overlapping parts stack cleanly
            lanes: list[float] = []
            sel_i = int(tree.selection()[0]) if tree.selection() else -1
            colours = ["#2f81f7", "#3fb950", "#a371f7", "#d29922", "#39c5cf", "#db61a2"]
            part_lanes = []
            for p in g["parts"]:
                lane = 0
                while lane < len(lanes) and lanes[lane] > p["start_sec"] + 0.35:
                    lane += 1
                if lane == len(lanes):
                    lanes.append(p["end_sec"])
                else:
                    lanes[lane] = p["end_sec"]
                part_lanes.append(lane)
            n_lanes = max(1, len(lanes))
            top_pad = 10
            lane_h = max(16, min(28, (axis_y - top_pad - 8) // n_lanes))

            for idx, (p, lane) in enumerate(zip(g["parts"], part_lanes)):
                x0, x1 = x_of(p["start_sec"]), max(x_of(p["start_sec"]) + 8, x_of(p["end_sec"]))
                y0 = top_pad + lane * (lane_h + 3)
                y1 = min(axis_y - 4, y0 + lane_h)
                is_overlap = "Overlaps" in p["note_flag"]
                fill = "#d24c4c" if is_overlap else colours[idx % len(colours)]
                outline = "#ffffff" if idx == sel_i else ("#ffaa00" if is_overlap else "#0f1219")
                bw = 2 if idx == sel_i else 1
                cv.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline, width=bw)
                lbl = f"{p['row'].get('seq_label', '')} {_fmt_s(p['start_sec'])}–{_fmt_s(p['end_sec'])}".strip()
                if x1 - x0 >= 48:
                    cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=lbl, fill="#ffffff", font=("Segoe UI", 8, "bold"))
                state_box["bar_rects"].append((x0, y0, x1, y1, idx))

            # Draw current saved music_handoff.json marker (cyan vertical dashed line!)
            ho = fbpanel.read_music_handoff()
            if ho and fbpanel._song_identity(ho) == g["song_key"]:
                hx = x_of(float(ho.get("next_offset_sec") or 0.0))
                cv.create_line(hx, 4, hx, axis_y, fill="#39c5cf", width=2, dash=(4, 3))
                cv.create_polygon(hx - 5, 2, hx + 5, 2, hx, 9, fill="#39c5cf", outline="#ffffff")

        def _populate_table() -> None:
            tree.delete(*tree.get_children())
            g = state_box["cur_group"]
            if not g:
                _draw_bar()
                return
            for idx, p in enumerate(g["parts"]):
                r = p["row"]
                tree.insert("", "end", iid=str(idx), values=(
                    r.get("seq_label") or "—",
                    r.get("year") or "—",
                    p["range_label"],
                    f"{p['len_sec']:.1f}s",
                    p["note_flag"],
                    r.get("status") or "—",
                    r.get("name") or "",
                    r.get("continued_from") or "—",
                    r.get("note") or "—",
                ))
            if g["parts"]:
                tree.selection_set("0")
            _refresh_handoff_banner()
            _draw_bar()

        def _rebuild_groups(keep_song_key: str | None = None) -> None:
            grps = fbpanel.song_parts_overview(rows, year=yr_var.get())
            state_box["groups"] = grps
            labels = [f"{g['song_name']}  ({len(g['parts'])} clip{'s' if len(g['parts']) != 1 else ''}, {_fmt_s(g['duration_sec'])})" for g in grps]
            song_cb.configure(values=labels)
            if not grps:
                song_var.set("(no songs in this year)")
                state_box["cur_group"] = None
                _populate_table()
                return
            pick_idx = 0
            if keep_song_key:
                for i, g in enumerate(grps):
                    if g["song_key"] == keep_song_key:
                        pick_idx = i
                        break
            song_cb.current(pick_idx)
            state_box["cur_group"] = grps[pick_idx]
            _populate_table()

        def _on_song_pick(_e=None) -> None:
            idx = song_cb.current()
            grps = state_box["groups"]
            if 0 <= idx < len(grps):
                state_box["cur_group"] = grps[idx]
                _populate_table()

        def _on_bar_click(ev) -> None:
            for x0, y0, x1, y1, idx in reversed(state_box["bar_rects"]):
                if x0 <= ev.x <= x1 and y0 <= ev.y <= y1:
                    if tree.exists(str(idx)):
                        tree.selection_set(str(idx))
                        tree.see(str(idx))
                        _draw_bar()
                    break

        def _set_continue_from_sel() -> None:
            p = _selected_part()
            if not p:
                return
            r = p["row"]
            try:
                h = fbpanel.set_handoff_from_clip(r["flashback"], r["uuid"], offset_sec=p["end_sec"])
            except Exception as exc:
                messagebox.showerror(APP_NAME, f"Could not update saved song continuation: {exc}", parent=win)
                return
            _refresh_handoff_banner()
            _draw_bar()
            msg = f"Updated 'Continue song' split -> {h['name']} @ {_fmt_s(h['next_offset_sec'])} (from {r['name']})!"
            status_var.set(msg)
            self.vid_status_var.set(msg)

        def _open_sel() -> None:
            p = _selected_part()
            if not p:
                return
            r = p["row"]
            self._vid_select_by_key(f"{r['flashback']}|{r['uuid']}")
            self._vid_open_flashback()

        def _select_in_studio() -> None:
            p = _selected_part()
            if not p:
                return
            r = p["row"]
            self._vid_select_by_key(f"{r['flashback']}|{r['uuid']}")
            win.destroy()

        ttk.Button(bot, text="↪ Set 'Continue song' from end of selected", command=_set_continue_from_sel).pack(side="left", padx=(0, 6))
        ttk.Button(bot, text="▶ Open in Flashback", command=_open_sel).pack(side="left", padx=(0, 6))
        ttk.Button(bot, text="Select in Flashback Studio", command=_select_in_studio).pack(side="left", padx=(0, 6))
        ttk.Button(bot, text="Close", command=win.destroy).pack(side="right")
        ttk.Label(win, textvariable=status_var, foreground=pal["muted"], padding=(12, 0, 12, 8)).grid(row=4, column=0, sticky="w")

        song_cb.bind("<<ComboboxSelected>>", _on_song_pick)
        yr_cb.bind("<<ComboboxSelected>>", lambda _e: _rebuild_groups(state_box["cur_group"]["song_key"] if state_box["cur_group"] else None))
        tree.bind("<<TreeviewSelect>>", lambda _e: _draw_bar())
        tree.bind("<Double-1>", lambda _e: _open_sel())
        cv.bind("<Configure>", lambda _e: _draw_bar())
        cv.bind("<Button-1>", _on_bar_click)

        _rebuild_groups(init_song_key)

    def _vid_split_trim_dialog(self) -> None:
        """Simple 1-stop dialog to split or trim any Flashback (or converted .mcpr) replay into clean Safe Copy parts."""
        from . import fbpanel
        pick = self._vid_selected_panel()
        if not pick:
            messagebox.showinfo(
                APP_NAME,
                "Select a Flashback recording in the table first — or click 'Convert .mcpr…' to convert & split a ReplayMod (.mcpr) recording.",
            )
            return

        total_ticks = int(pick.get("total_ticks") or 0)
        total_sec = total_ticks / 20.0 if total_ticks > 0 else 0.0

        def _fmt_dur(sec: float) -> str:
            s = max(0, int(round(sec)))
            h, rem = divmod(s, 3600)
            m_, sc = divmod(rem, 60)
            return f"{h}:{m_:02d}:{sc:02d}" if h else f"{m_}:{sc:02d}"

        win = tk.Toplevel(self.root)
        win.title("Split / Trim Replay into Parts")
        win.transient(self.root)
        win.geometry("620x420")
        win.minsize(560, 380)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        outer = ttk.Frame(win, padding=12)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)

        ttk.Label(
            outer,
            text=f"Replay: {pick.get('name') or pick.get('file')}   ({pick.get('instance') or 'Flashback'} · Length: {_fmt_dur(total_sec)})",
            font=("Segoe UI", 9, "bold"),
            wraplength=580,
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        # Section 1: Quick Part 2 / Part 3 copy
        qbox = ttk.LabelFrame(outer, text="1. Quick Part 2 / Part 3 Copy (same recording, clean timeline)", padding=8)
        qbox.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        attach_var = tk.BooleanVar(value=bool(fbpanel.read_music_handoff()))
        handoff = fbpanel.read_music_handoff()
        h_txt = (f"Attach continued song ('{(handoff.get('name') or 'song')[:28]}' @ {_fmt_dur(float(handoff.get('next_offset_sec') or 0))})"
                 if handoff else "Attach continued song (none saved yet)")
        ttk.Checkbutton(qbox, text=h_txt, variable=attach_var,
                        state="normal" if handoff else "disabled").pack(side="left", fill="x", expand=True)

        def _do_quick_part() -> None:
            win.destroy()
            def work(_data):
                return fbpanel.make_next_part_copy(
                    pick["flashback"], pick["uuid"],
                    attach_handoff=bool(attach_var.get() and handoff),
                    data=self.data,
                )
            def after(res):
                self._vid_refresh_panels()
                self.log(f"Created clean Part {res['part_num']} safe copy: {res['name']}\n")
                messagebox.showinfo(APP_NAME, f"Created Part {res['part_num']} Safe Copy:\n{res['name']}")
            self._run("Creating Part copy…", work, after)

        ttk.Button(qbox, text="Quick Part 2 Copy", command=_do_quick_part).pack(side="right", padx=(8, 0))

        # Section 2: Split by Cut Times or Time Ranges
        sbox = ttk.LabelFrame(outer, text="2. Split at Cut Times or Specific Ranges (pre-trims & marks each part)", padding=8)
        sbox.grid(row=2, column=0, sticky="nsew", pady=(0, 8))
        sbox.columnconfigure(0, weight=1)
        ttk.Label(
            sbox,
            text="Enter cut points (e.g.  5:00  or  3:30, 8:15)  OR  explicit ranges (e.g.  0:00-4:30, 7:00-11:00):",
            wraplength=560,
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))
        spec_var = tk.StringVar(value=_fmt_dur(total_sec / 2.0) if total_sec >= 60 else "")
        ttk.Entry(sbox, textvariable=spec_var).grid(row=1, column=0, sticky="ew", pady=(0, 6))

        presets = ttk.Frame(sbox)
        presets.grid(row=2, column=0, sticky="w", pady=(0, 6))
        ttk.Label(presets, text="Quick presets:").pack(side="left", padx=(0, 6))

        def _fill_half() -> None:
            if total_sec >= 10:
                spec_var.set(_fmt_dur(total_sec / 2.0))

        def _fill_every(mins: int) -> None:
            step = mins * 60
            if total_sec <= step + 5:
                spec_var.set(_fmt_dur(total_sec / 2.0) if total_sec >= 10 else "")
                return
            cuts = [_fmt_dur(t) for t in range(step, int(total_sec) - 5, step)]
            spec_var.set(", ".join(cuts[:12]))

        ttk.Button(presets, text="Half (2 parts)", command=_fill_half).pack(side="left", padx=(0, 4))
        ttk.Button(presets, text="Every 5 min", command=lambda: _fill_every(5)).pack(side="left", padx=(0, 4))
        ttk.Button(presets, text="Every 10 min", command=lambda: _fill_every(10)).pack(side="left")

        preview_var = tk.StringVar(value="")
        ttk.Label(sbox, textvariable=preview_var, foreground=pal.get("muted", "#5b687c"),
                  wraplength=560).grid(row=3, column=0, sticky="w", pady=(2, 6))

        seq_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(sbox, text="Auto-assign consecutive Sequence # (after current highest #)",
                        variable=seq_var).grid(row=4, column=0, sticky="w")

        def _update_preview(*_a) -> None:
            raw = spec_var.get().strip()
            if not raw:
                preview_var.set("Preview: enter cut time(s) or click a preset above.")
                return
            try:
                rngs = fbpanel.parse_split_ranges(raw, total_sec)
                lbls = [f"Part {i}: {_fmt_dur(a)}–{_fmt_dur(b)}" for i, (a, b) in enumerate(rngs, 1)]
                preview_var.set(f"Will create {len(rngs)} Safe Copies: " + "  |  ".join(lbls[:6]) + (" …" if len(lbls) > 6 else ""))
            except ValueError as exc:
                preview_var.set(f"Note: {exc}")

        spec_var.trace_add("write", _update_preview)
        _update_preview()

        brow = ttk.Frame(outer)
        brow.grid(row=3, column=0, sticky="ew")

        def _do_split() -> None:
            try:
                rngs = fbpanel.parse_split_ranges(spec_var.get(), total_sec)
            except ValueError as exc:
                messagebox.showerror(APP_NAME, str(exc), parent=win)
                return
            base_seq = 0
            if seq_var.get():
                used = [int(r.get("seq_order") or 0) for r in self.fb_panel_rows if int(r.get("seq_order") or 0) > 0]
                base_seq = (max(used) + 1) if used else 1
            win.destroy()

            def work(_data):
                return fbpanel.split_replay_at_times(
                    pick["flashback"], pick["uuid"], rngs,
                    data=self.data, base_seq=base_seq, say=print,
                )

            def after(created):
                self._vid_refresh_panels()
                summary = "\n".join(f"• {c['name']}" for c in created[:8])
                self.log(f"Split into {len(created)} Flashback Safe Copies!\n")
                messagebox.showinfo(
                    APP_NAME,
                    f"Created {len(created)} pre-marked Safe Cop{'y' if len(created) == 1 else 'ies'}:\n\n{summary}\n\n"
                    "Each part has its Export Start/End pre-set and appears in Flashback Studio!",
                )

            self._run(f"Splitting into {len(rngs)} parts…", work, after)

        ttk.Button(brow, text="Create Split Parts", command=_do_split).pack(side="left")
        ttk.Button(brow, text="Close", command=win.destroy).pack(side="right")

    def _vid_combine_replays_dialog(self) -> None:
        """Merge 2+ consecutive Flashback .zip and/or ReplayMod .mcpr recordings into ONE uninterrupted replay."""
        import zipfile as _zf
        from . import flashback as fbm, mcpr_to_flashback as m2f

        fb_folders = fbm.flashback_folders()
        if not fb_folders:
            messagebox.showwarning(APP_NAME, "No Flashback Minecraft instances were found on this PC.")
            return

        items: list[dict] = []

        def _inspect_source(path: str) -> dict | None:
            if not path or not os.path.isfile(path):
                return None
            low = path.lower()
            base = os.path.basename(path)
            if low.endswith(".mcpr"):
                ok, why, md = m2f.can_convert_mcpr(path)
                if not ok:
                    messagebox.showwarning(APP_NAME, f"Cannot add {base}:\n{why}")
                    return None
                dur_s = round(float(md.get("duration") or 0) / 1000.0, 1)
                return {
                    "path": os.path.abspath(path),
                    "label": os.path.splitext(base)[0],
                    "mc": str(md.get("mcversion") or "1.21.5"),
                    "dur_s": dur_s,
                    "kind": "ReplayMod .mcpr",
                }
            try:
                with _zf.ZipFile(path, "r") as z:
                    md = json.loads(z.read("metadata.json").decode("utf-8", "replace"))
                dur_s = round(float(md.get("total_ticks") or 0) / 20.0, 1)
                return {
                    "path": os.path.abspath(path),
                    "label": str(md.get("name") or os.path.splitext(base)[0]),
                    "mc": str(md.get("version_string") or ""),
                    "dur_s": dur_s,
                    "kind": "Flashback .zip",
                }
            except Exception as exc:
                messagebox.showwarning(APP_NAME, f"Could not read {base}:\n{exc}")
                return None

        sel_iids = list(self.vid_tree.selection()) if hasattr(self, "vid_tree") else []
        by_iid = getattr(self, "vid_panel_by_iid", {}) or {}
        for iid in sel_iids:
            p = by_iid.get(iid)
            if not p:
                continue
            zpath = os.path.join(p.get("flashback") or "", "replays", p.get("file") or "")
            info = _inspect_source(zpath)
            if info:
                items.append(info)

        win = tk.Toplevel(self)
        win.title("🔗 Combine Recordings into One Uninterrupted Flashback Replay")
        win.geometry("820x520")
        win.transient(self.winfo_toplevel())

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(2, weight=1)

        ttk.Label(
            frm,
            text="Combine consecutive Flashback .zip and/or ReplayMod .mcpr recordings (same MC version) into ONE seamless timeline.\n"
                 "Originals stay 100% untouched. Flashback cleanly resets world/entities at each join via forcePlaySnapshot.",
            foreground="gray",
            justify="left",
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        add_bar = ttk.Frame(frm)
        add_bar.grid(row=1, column=0, sticky="ew", pady=(0, 6))

        wrap = ttk.Frame(frm)
        wrap.grid(row=2, column=0, sticky="nsew", pady=(0, 8))
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        tree = ttk.Treeview(wrap, columns=("ord", "name", "kind", "mc", "dur"), show="headings", selectmode="extended")
        for cid, hd, w in (
            ("ord", "#", 36),
            ("name", "Recording", 370),
            ("kind", "Format", 115),
            ("mc", "MC Ver", 70),
            ("dur", "Length", 75),
        ):
            tree.heading(cid, text=hd)
            tree.column(cid, width=w, stretch=(cid == "name"))
        tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=sb.set)

        name_var = tk.StringVar(value="")
        inst_labels = [f"{fb['name']} ({fb.get('mc') or '?'})" for fb in fb_folders]
        inst_var = tk.StringVar(value=inst_labels[0])
        seam_var = tk.BooleanVar(value=True)
        summary_var = tk.StringVar(value="")

        def _fmt_dur(sec: float) -> str:
            s = max(0, int(round(sec)))
            h, rem = divmod(s, 3600)
            m_, ss = divmod(rem, 60)
            return f"{h}:{m_:02d}:{ss:02d}" if h else f"{m_}:{ss:02d}"

        def _render():
            tree.delete(*tree.get_children())
            tot_s = 0.0
            for idx, it in enumerate(items, 1):
                tot_s += it["dur_s"]
                tree.insert("", "end", iid=str(idx - 1), values=(
                    f"#{idx}", it["label"], it["kind"], it["mc"] or "?", _fmt_dur(it["dur_s"]),
                ))
            summary_var.set(f"{len(items)} recording(s) · {_fmt_dur(tot_s)} total combined length")
            if items and not name_var.get().strip():
                name_var.set(f"Combined ({len(items)} parts) — {items[0]['label'][:50]}")
            if items and items[0].get("mc"):
                mc0 = items[0]["mc"]
                for i_fb, fb in enumerate(fb_folders):
                    if str(fb.get("mc") or "") == mc0:
                        inst_var.set(inst_labels[i_fb])
                        break

        def _add_files(is_mcpr: bool):
            init_dir = ""
            if is_mcpr and self.data is not None and getattr(self.data, "root", None):
                cand = os.path.join(self.data.root, "recordings")
                if os.path.isdir(cand):
                    init_dir = cand
            elif not is_mcpr and fb_folders:
                cand = os.path.join(fb_folders[0]["path"], "replays")
                if os.path.isdir(cand):
                    init_dir = cand
            paths = filedialog.askopenfilenames(
                title="Select ReplayMod .mcpr files to combine" if is_mcpr else "Select Flashback .zip replays to combine",
                initialdir=init_dir or None,
                filetypes=(
                    [("ReplayMod Recordings", "*.mcpr"), ("All files", "*.*")]
                    if is_mcpr
                    else [("Flashback Replays", "*.zip"), ("ReplayMod Recordings", "*.mcpr"), ("All files", "*.*")]
                ),
                parent=win,
            )
            seen = {os.path.normcase(x["path"]) for x in items}
            for p in sorted(paths):
                if os.path.normcase(os.path.abspath(p)) in seen:
                    continue
                info = _inspect_source(p)
                if info:
                    items.append(info)
                    seen.add(os.path.normcase(info["path"]))
            _render()

        def _move(delta: int):
            sel = sorted(int(x) for x in tree.selection())
            if not sel:
                return
            if delta < 0 and sel[0] > 0:
                for i in sel:
                    items[i - 1], items[i] = items[i], items[i - 1]
                new_sel = [str(i - 1) for i in sel]
            elif delta > 0 and sel[-1] < len(items) - 1:
                for i in reversed(sel):
                    items[i + 1], items[i] = items[i], items[i + 1]
                new_sel = [str(i + 1) for i in sel]
            else:
                return
            _render()
            tree.selection_set(new_sel)

        def _remove():
            sel = sorted((int(x) for x in tree.selection()), reverse=True)
            for i in sel:
                items.pop(i)
            _render()

        def _sort_chrono():
            items.sort(key=lambda x: os.path.basename(x["path"]).lower())
            _render()

        ttk.Button(add_bar, text="+ Add Flashback .zip(s)…", command=lambda: _add_files(False)).pack(side="left", padx=(0, 5))
        ttk.Button(add_bar, text="+ Add ReplayMod .mcpr(s)…", command=lambda: _add_files(True)).pack(side="left", padx=(0, 8))
        ttk.Button(add_bar, text="▲ Up", command=lambda: _move(-1)).pack(side="left", padx=(0, 3))
        ttk.Button(add_bar, text="▼ Down", command=lambda: _move(1)).pack(side="left", padx=(0, 5))
        ttk.Button(add_bar, text="Sort by Name/Time", command=_sort_chrono).pack(side="left", padx=(0, 5))
        ttk.Button(add_bar, text="Remove", command=_remove).pack(side="left")
        ttk.Label(add_bar, textvariable=summary_var, foreground="gray").pack(side="right")

        opt = ttk.Frame(frm)
        opt.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        opt.columnconfigure(1, weight=1)
        ttk.Label(opt, text="Combined Name:").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=3)
        ttk.Entry(opt, textvariable=name_var).grid(row=0, column=1, sticky="ew", pady=3)
        ttk.Label(opt, text="Target Instance:").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=3)
        ttk.Combobox(opt, textvariable=inst_var, values=inst_labels, state="readonly", width=36).grid(row=1, column=1, sticky="w", pady=3)
        ttk.Checkbutton(opt, text="Drop timeline markers at every recording join seam", variable=seam_var).grid(row=2, column=1, sticky="w", pady=(3, 0))

        bot = ttk.Frame(frm)
        bot.grid(row=4, column=0, sticky="ew")

        def _go():
            if len(items) < 2:
                messagebox.showinfo(APP_NAME, "Add at least 2 recordings to combine.", parent=win)
                return
            mcs = {x["mc"] for x in items if x.get("mc")}
            if len(mcs) > 1:
                messagebox.showerror(
                    APP_NAME,
                    f"Minecraft version mismatch ({', '.join(sorted(mcs))}).\n\n"
                    "Only recordings from the same Minecraft version can be combined into one Flashback replay.",
                    parent=win,
                )
                return
            idx_fb = inst_labels.index(inst_var.get()) if inst_var.get() in inst_labels else 0
            target_fb = fb_folders[idx_fb]["path"]
            disp = name_var.get().strip() or f"Combined ({len(items)} parts)"
            safe_fn = re.sub(r'[<>:"/\\|?*]+', "_", disp).strip(" .")[:110] + ".zip"
            dst_zip = os.path.join(target_fb, "replays", safe_fn)
            if os.path.exists(dst_zip):
                stem, ext = os.path.splitext(dst_zip)
                k = 2
                while os.path.exists(f"{stem} ({k}){ext}"):
                    k += 1
                dst_zip = f"{stem} ({k}){ext}"
            src_paths = [x["path"] for x in items]
            add_seams = bool(seam_var.get())
            win.destroy()

            def job(_data):
                return m2f.merge_replays_to_flashback(
                    src_paths,
                    dst_zip,
                    display_name=disp,
                    add_seam_markers=add_seams,
                    register_copy=True,
                )

            def done(res):
                self._vid_refresh_panels()
                self.log(
                    f"Combined {res['parts']} recordings -> {os.path.basename(res['file'])} "
                    f"({res['chunk_count']} chunks, {_fmt_dur(res['duration_sec'])})\n"
                )
                messagebox.showinfo(
                    APP_NAME,
                    f"Combined {res['parts']} recordings into one uninterrupted Flashback replay!\n\n"
                    f"Name: {res['name']}\n"
                    f"Chunks: {res['chunk_count']}  ·  Total Length: {_fmt_dur(res['duration_sec'])}\n\n"
                    "You can now select it in Flashback Studio and click '▶ Open in Flashback'.",
                )

            self._run(f"Combining {len(src_paths)} recordings…", job, done)

        ttk.Button(bot, text="🔗 Combine into 1 Continuous Replay", command=_go).pack(side="left", padx=(0, 8))
        ttk.Button(bot, text="Cancel", command=win.destroy).pack(side="right")

        self._style_toplevel(win)
        _render()

    def _vid_area_timelapse_dialog(self) -> None:
        """Build a Smart Building / Area Timelapse across 1+ recordings (.zip / .mcpr), auto-skipping all breaks."""
        from . import areatimelapse, flashback as fbm, mcpr_to_flashback as m2f

        fb_folders = fbm.flashback_folders()
        if not fb_folders:
            messagebox.showwarning(APP_NAME, "No Flashback Minecraft instances were found on this PC.")
            return

        win = tk.Toplevel(self)
        win.title("Smart Building / Area Timelapse (Auto-Skip Breaks)")
        win.geometry("760x640")
        win.minsize(640, 520)
        win.transient(self)

        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(2, weight=1)

        ttk.Label(
            body,
            text="Add 1 or more recordings (.zip / .mcpr of the same MC version). MCSM scans when players are inside "
                 "your chosen build area, auto-cuts every break/offline gap via the True Cut List, merges active "
                 "sessions into ONE replay, and configures timelapses + overhead camera automatically!",
            wraplength=710, foreground="#555555",
        ).grid(row=0, column=0, sticky="ew", pady=(0, 8))

        items: list[dict] = []
        inst_labels = [f"{fb.get('name') or os.path.basename(fb['path'])} ({fb.get('mc') or '?'})" for fb in fb_folders]
        inst_var = tk.StringVar(value=inst_labels[0])

        def _sync_inst(mc_ver: str) -> None:
            for idx, fb in enumerate(fb_folders):
                if str(fb.get("mc") or "") == str(mc_ver):
                    inst_var.set(inst_labels[idx])
                    return

        def _inspect_add(paths: list[str]) -> None:
            import zipfile as _zf
            seen = {os.path.normcase(x["path"]) for x in items}
            for p in paths:
                np = os.path.normcase(p)
                if np in seen or not os.path.isfile(p):
                    continue
                if p.lower().endswith(".mcpr"):
                    ok, _why, md = m2f.can_convert_mcpr(p)
                    if not ok:
                        continue
                    mc = str(md.get("mcversion") or "1.21.5")
                    dur = float(md.get("duration") or 0) / 1000.0
                    items.append({"path": p, "name": os.path.basename(p), "mc": mc, "dur": dur, "fmt": "RM .mcpr"})
                else:
                    try:
                        with _zf.ZipFile(p, "r") as zf:
                            meta = json.loads(zf.read("metadata.json"))
                        mc = str(meta.get("version_string") or "?")
                        dur = float(meta.get("total_ticks") or 0) / 20.0
                        items.append({"path": p, "name": meta.get("name") or os.path.basename(p), "mc": mc, "dur": dur, "fmt": "Flashback"})
                    except Exception:
                        continue
                seen.add(np)
            items.sort(key=lambda x: os.path.basename(x["path"]))
            if items:
                _sync_inst(items[0]["mc"])
            _refresh_tree()

        cur_p = self._vid_selected_panel() if hasattr(self, "_vid_selected_panel") else None
        if cur_p:
            zp = os.path.join(cur_p["flashback"], "replays", cur_p["file"])
            if os.path.isfile(zp):
                _inspect_add([zp])

        sbar = ttk.Frame(body)
        sbar.grid(row=1, column=0, sticky="ew", pady=(0, 6))

        def _add_files(is_mcpr: bool) -> None:
            paths = filedialog.askopenfilenames(
                title="Select ReplayMod .mcpr recordings" if is_mcpr else "Select Flashback .zip replays",
                filetypes=[("ReplayMod Recordings", "*.mcpr")] if is_mcpr else [("Flashback Replays", "*.zip")],
                parent=win,
            )
            if paths:
                _inspect_add(list(paths))

        def _add_from_lib() -> None:
            if not self.data or not getattr(self.data, "replays", None):
                messagebox.showinfo(APP_NAME, "Load your library world at the top first.", parent=win)
                return
            mc_vers = sorted({str(r.mc_version or "") for r in self.data.replays if getattr(r, "mc_version", None)})
            pick_w = tk.Toplevel(win)
            pick_w.title("Add Recordings from Library")
            pick_w.geometry("560x420")
            pick_w.transient(win)
            pf = ttk.Frame(pick_w, padding=10)
            pf.pack(fill="both", expand=True)
            pf.columnconfigure(0, weight=1)
            pf.rowconfigure(1, weight=1)
            flt_r = ttk.Frame(pf)
            flt_r.grid(row=0, column=0, sticky="ew", pady=(0, 6))
            mc_v = tk.StringVar(value=items[0]["mc"] if items else (mc_vers[0] if mc_vers else ""))
            q_v = tk.StringVar(value="")
            ttk.Label(flt_r, text="MC:").pack(side="left", padx=(0, 4))
            ttk.Combobox(flt_r, textvariable=mc_v, values=mc_vers, state="readonly", width=10).pack(side="left", padx=(0, 8))
            ttk.Label(flt_r, text="Date / Player filter:").pack(side="left", padx=(0, 4))
            ttk.Entry(flt_r, textvariable=q_v, width=22).pack(side="left", fill="x", expand=True)
            lb = tk.Listbox(pf, selectmode="extended")
            lb.grid(row=1, column=0, sticky="nsew")
            shown_paths: list[str] = []

            def _ref(*_):
                lb.delete(0, "end")
                shown_paths.clear()
                mv = mc_v.get().strip()
                qv = q_v.get().strip().lower()
                for r in sorted(self.data.replays, key=lambda x: x.start or 0):
                    if mv and str(r.mc_version or "") != mv:
                        continue
                    bn = os.path.basename(r.path)
                    pl = str(getattr(r, "player", "") or "")
                    if qv and qv not in bn.lower() and qv not in pl.lower():
                        continue
                    dur = max(0, int(((r.end or 0) - (r.start or 0)) / 1000))
                    lb.insert("end", f"{bn}  |  {pl}  |  {dur // 60}:{dur % 60:02d}")
                    shown_paths.append(r.path)

            mc_v.trace_add("write", _ref)
            q_v.trace_add("write", _ref)
            _ref()

            def _ok_add():
                sel = [shown_paths[i] for i in lb.curselection()]
                if not sel:
                    sel = list(shown_paths[:20])
                _inspect_add(sel)
                pick_w.destroy()

            br = ttk.Frame(pf)
            br.grid(row=2, column=0, sticky="ew", pady=(6, 0))
            ttk.Button(br, text="Select All", command=lambda: lb.selection_set(0, "end")).pack(side="left")
            ttk.Button(br, text="Add Selected", command=_ok_add).pack(side="right")
            ttk.Button(br, text="Cancel", command=pick_w.destroy).pack(side="right", padx=(0, 6))
            self._style_toplevel(pick_w)

        ttk.Button(sbar, text="+ Add Flashback .zip…", command=lambda: _add_files(False)).pack(side="left", padx=(0, 4))
        ttk.Button(sbar, text="+ Add ReplayMod .mcpr…", command=lambda: _add_files(True)).pack(side="left", padx=(0, 4))
        ttk.Button(sbar, text="+ From Library…", command=_add_from_lib).pack(side="left", padx=(0, 4))

        def _remove_sel() -> None:
            for iid in list(rtree.selection()):
                idx = int(iid)
                if 0 <= idx < len(items):
                    items[idx] = None  # type: ignore[assignment]
            items[:] = [x for x in items if x is not None]
            _refresh_tree()

        ttk.Button(sbar, text="Remove", command=_remove_sel).pack(side="left", padx=(0, 4))

        tw = ttk.Frame(body)
        tw.grid(row=2, column=0, sticky="nsew", pady=(0, 8))
        tw.columnconfigure(0, weight=1)
        tw.rowconfigure(0, weight=1)
        rtree = ttk.Treeview(tw, columns=("idx", "fmt", "mc", "dur", "name"), show="headings", height=6)
        for c, h, w, st in (("idx", "#", 30, False), ("fmt", "Format", 78, False), ("mc", "MC", 60, False),
                            ("dur", "Len", 62, False), ("name", "Recording", 380, True)):
            rtree.heading(c, text=h)
            rtree.column(c, width=w, stretch=st)
        rtree.grid(row=0, column=0, sticky="nsew")
        rsb = ttk.Scrollbar(tw, orient="vertical", command=rtree.yview)
        rsb.grid(row=0, column=1, sticky="ns")
        rtree.configure(yscrollcommand=rsb.set)

        def _refresh_tree() -> None:
            rtree.delete(*rtree.get_children())
            for i, it in enumerate(items):
                d = int(round(it["dur"]))
                rtree.insert("", "end", iid=str(i), values=(
                    str(i + 1), it["fmt"], it["mc"], f"{d // 60}:{d % 60:02d}", it["name"]
                ))

        _refresh_tree()

        cfg_f = ttk.LabelFrame(body, text="Build Area & Timelapse Settings", padding=8)
        cfg_f.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        for col_i in (1, 3, 5):
            cfg_f.columnconfigure(col_i, weight=1)

        cx_var = tk.StringVar(value="0")
        cy_var = tk.StringVar(value="70")
        cz_var = tk.StringVar(value="0")
        rad_var = tk.StringVar(value="55")
        gap_var = tk.StringVar(value="10")
        spd_var = tk.StringVar(value="15")
        outlen_var = tk.StringVar(value="")
        player_var = tk.StringVar(value="")
        cam_var = tk.StringVar(value="fixed")
        soft_var = tk.BooleanVar(value=True)
        name_var = tk.StringVar(value="Smart Area Timelapse")

        ttk.Label(cfg_f, text="Center X:").grid(row=0, column=0, sticky="w", padx=(0, 4), pady=2)
        ttk.Entry(cfg_f, textvariable=cx_var, width=10).grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=2)
        ttk.Label(cfg_f, text="Y:").grid(row=0, column=2, sticky="w", padx=(0, 4), pady=2)
        ttk.Entry(cfg_f, textvariable=cy_var, width=8).grid(row=0, column=3, sticky="ew", padx=(0, 8), pady=2)
        ttk.Label(cfg_f, text="Z:").grid(row=0, column=4, sticky="w", padx=(0, 4), pady=2)
        ttk.Entry(cfg_f, textvariable=cz_var, width=10).grid(row=0, column=5, sticky="ew", pady=2)

        def _detect_spots() -> None:
            if not items:
                messagebox.showinfo(APP_NAME, "Add 1 or more recordings above first.", parent=win)
                return
            paths = [x["path"] for x in items]

            def job(_data):
                return areatimelapse.detect_busy_build_spots(paths)

            def after(spots):
                if not spots:
                    messagebox.showinfo(APP_NAME, "No player coordinates found in the selected recordings.", parent=win)
                    return
                sw = tk.Toplevel(win)
                sw.title("Detected Busy Build Areas (Double-Click to Pick)")
                sw.geometry("540x280")
                sw.transient(win)
                lb = tk.Listbox(sw)
                lb.pack(fill="both", expand=True, padx=10, pady=10)
                for sp in spots:
                    lb.insert("end", f"X={sp['x']:.0f}, Y={sp['y']:.0f}, Z={sp['z']:.0f}  |  {sp['minutes']:.1f} min  |  "
                                     f"{sp['files_count']} file(s)  |  {', '.join(sp['players'][:4])}")

                def _pick(_e=None):
                    sel = lb.curselection()
                    if not sel:
                        return
                    sp = spots[sel[0]]
                    cx_var.set(str(int(round(sp["x"]))))
                    cy_var.set(str(int(round(sp["y"]))))
                    cz_var.set(str(int(round(sp["z"]))))
                    name_var.set(f"Base Timelapse ({int(round(sp['x']))}, {int(round(sp['z']))})")
                    sw.destroy()

                lb.bind("<Double-1>", _pick)
                ttk.Button(sw, text="Use Selected Area", command=_pick).pack(pady=(0, 8))
                self._style_toplevel(sw)

            self._run("Detecting busy build areas…", job, after)

        ttk.Button(cfg_f, text="🔍 Auto-Detect Busy Build Spots", command=_detect_spots).grid(
            row=1, column=0, columnspan=6, sticky="w", pady=(4, 6))

        ttk.Label(cfg_f, text="Radius (blocks):").grid(row=2, column=0, sticky="w", padx=(0, 4), pady=2)
        ttk.Entry(cfg_f, textvariable=rad_var, width=8).grid(row=2, column=1, sticky="ew", padx=(0, 8), pady=2)
        ttk.Label(cfg_f, text="Skip break > (s):").grid(row=2, column=2, sticky="w", padx=(0, 4), pady=2)
        ttk.Entry(cfg_f, textvariable=gap_var, width=8).grid(row=2, column=3, sticky="ew", padx=(0, 8), pady=2)
        ttk.Label(cfg_f, text="Player (blank=any):").grid(row=2, column=4, sticky="w", padx=(0, 4), pady=2)
        ttk.Entry(cfg_f, textvariable=player_var, width=14).grid(row=2, column=5, sticky="ew", pady=2)

        ttk.Label(cfg_f, text="Speed (e.g. 15x):").grid(row=3, column=0, sticky="w", padx=(0, 4), pady=2)
        ttk.Entry(cfg_f, textvariable=spd_var, width=8).grid(row=3, column=1, sticky="ew", padx=(0, 8), pady=2)
        ttk.Label(cfg_f, text="OR Total Len (s):").grid(row=3, column=2, sticky="w", padx=(0, 4), pady=2)
        ttk.Entry(cfg_f, textvariable=outlen_var, width=8).grid(row=3, column=3, sticky="ew", padx=(0, 8), pady=2)
        ttk.Label(cfg_f, text="Auto Camera:").grid(row=3, column=4, sticky="w", padx=(0, 4), pady=2)
        ttk.Combobox(cfg_f, textvariable=cam_var, values=["fixed", "pan", "none"], state="readonly", width=12).grid(
            row=3, column=5, sticky="ew", pady=2)

        ttk.Label(cfg_f, text="Replay Name:").grid(row=4, column=0, sticky="w", padx=(0, 4), pady=2)
        ttk.Entry(cfg_f, textvariable=name_var).grid(row=4, column=1, columnspan=3, sticky="ew", padx=(0, 8), pady=2)
        ttk.Checkbutton(cfg_f, text="Soft start/end ramp", variable=soft_var).grid(row=4, column=4, columnspan=2, sticky="w")

        ttk.Label(cfg_f, text="Target Instance:").grid(row=5, column=0, sticky="w", padx=(0, 4), pady=2)
        ttk.Combobox(cfg_f, textvariable=inst_var, values=inst_labels, state="readonly", width=36).grid(
            row=5, column=1, columnspan=5, sticky="w", pady=2)

        def _build():
            if not items:
                messagebox.showinfo(APP_NAME, "Add at least 1 recording first.", parent=win)
                return
            mcs = {x["mc"] for x in items if x.get("mc") and x["mc"] != "?"}
            if len(mcs) > 1:
                messagebox.showerror(APP_NAME, f"MC version mismatch ({', '.join(sorted(mcs))}). Use recordings from one MC version.", parent=win)
                return
            try:
                cx = float(cx_var.get().strip())
                cy = float(cy_var.get().strip())
                cz = float(cz_var.get().strip())
                rad = max(8.0, float(rad_var.get().strip()))
                gap = max(2.0, float(gap_var.get().strip()))
                spd = max(1.0, float(spd_var.get().strip().rstrip("xX") or "15"))
                out_s = float(outlen_var.get().strip()) if outlen_var.get().strip() else None
            except ValueError:
                messagebox.showerror(APP_NAME, "Please enter valid numbers for X, Y, Z, Radius, Break Gap, and Speed.", parent=win)
                return
            pl_txt = player_var.get().strip()
            pl_set = {p.strip() for p in pl_txt.split(",") if p.strip()} if pl_txt else None
            idx_fb = inst_labels.index(inst_var.get()) if inst_var.get() in inst_labels else 0
            target_fb = fb_folders[idx_fb]["path"]
            paths = [x["path"] for x in items]
            disp = name_var.get().strip() or f"Area Timelapse ({int(round(cx))}, {int(round(cz))})"
            win.destroy()

            def job(_data):
                return areatimelapse.build_multi_recording_area_timelapse(
                    paths, target_fb, cx, cy, cz, rad,
                    display_name=disp,
                    target_speed=spd,
                    target_output_sec=out_s,
                    players=pl_set,
                    min_gap_sec=gap,
                    cam_mode=cam_var.get(),
                    soft_ramp=soft_var.get(),
                    say=print,
                )

            def done(res):
                self._vid_refresh_panels()
                messagebox.showinfo(
                    APP_NAME,
                    f"Smart Area Timelapse created!\n\n"
                    f"Replay: {res['name']}\n"
                    f"Active recordings used: {res['recordings_used']} (skipped {res['recordings_skipped']} empty)\n"
                    f"Active build windows: {res['active_windows']}  ·  Away breaks auto-cut: {res['breaks_cut']}\n"
                    f"Active build time: {res['active_sec'] / 60:.1f}m -> ~{res['est_output_sec']:.0f}s @ {res['effective_speed']:.1f}x\n\n"
                    f"Open it in Flashback Studio — mcsm-link will automatically apply the timelapses, cuts & overhead camera!",
                )

            self._run(f"Building Smart Area Timelapse ({len(paths)} rec)…", job, done)

        brow = ttk.Frame(body)
        brow.grid(row=4, column=0, sticky="ew")
        ttk.Button(brow, text="🏗️ Build Smart Area Timelapse", command=_build).pack(side="right")
        ttk.Button(brow, text="Cancel", command=win.destroy).pack(side="right", padx=(0, 6))
        self._style_toplevel(win)

    def _vid_convert_mcpr_dialog(self) -> None:
        """Convert (and optionally trim or split) any 1.21.5 ReplayMod .mcpr into native Flashback 1.21.5 Safe Copies."""
        from . import fbpanel, flashback as fbm, mcpr_to_flashback as m2f

        fb_1215 = fbm.find_flashback_dir(None, "1.21.5", exact=True)
        if not fb_1215:
            messagebox.showwarning(
                APP_NAME,
                "No 'Flashback 1.21.5' PrismLauncher instance was found.\n\n"
                "Create a Fabric 1.21.5 instance with Flashback 0.39.10 + mcsm-link, then click 'Convert .mcpr…' again.",
            )
            return

        mcpr_rows: list[dict] = []
        if self.data is not None:
            for r in getattr(self.data, "replays", None) or ():
                if (getattr(r, "format", "") == "replaymod" or str(r.path).lower().endswith(".mcpr")) and not getattr(r, "broken", False):
                    try:
                        full_p = cli._replay_file(self.data, r)
                    except Exception:
                        continue
                    if not os.path.isfile(full_p):
                        continue
                    dt = r.start.strftime("%Y-%m-%d %H:%M") if r.start else "—"
                    dur_s = int(round((r.duration_ms or 0) / 1000))
                    h, rem = divmod(dur_s, 3600)
                    m_, sc = divmod(rem, 60)
                    dur_lbl = f"{h}:{m_:02d}:{sc:02d}" if h else f"{m_}:{sc:02d}"
                    sz_mb = os.path.getsize(full_p) / 1e6
                    mcpr_rows.append({
                        "path": full_p,
                        "date": dt,
                        "player": r.recorded_player or "—",
                        "dur_sec": float(dur_s),
                        "dur_lbl": dur_lbl,
                        "size_lbl": f"{sz_mb:.1f} MB",
                        "file": os.path.basename(full_p),
                        "search": f"{dt} {r.recorded_player or ''} {os.path.basename(full_p)}".lower(),
                    })
        mcpr_rows.sort(key=lambda x: (x["date"], x["player"], x["file"]))

        win = tk.Toplevel(self.root)
        win.title("Convert / Split ReplayMod (.mcpr) → Flashback 1.21.5")
        win.transient(self.root)
        win.geometry("760x540")
        win.minsize(640, 460)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        outer = ttk.Frame(win, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)

        ttk.Label(
            outer,
            text="Convert early-2025 ReplayMod (.mcpr) files into native Flashback 1.21.5 replays — "
                 "so you get Flashback's timeline, mcsm-link music/lyrics/3D captions, Song Splitting & Part 2 copies!",
            wraplength=720,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        top = ttk.Frame(outer)
        top.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Search library .mcpr:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        q_var = tk.StringVar()
        ttk.Entry(top, textvariable=q_var).grid(row=0, column=1, sticky="ew", padx=(0, 8))
        chosen_path = tk.StringVar(value="")
        chosen_player = tk.StringVar(value="")
        chosen_dur = {"sec": 0.0}

        def _browse() -> None:
            p = filedialog.askopenfilename(
                parent=win, title="Pick a 1.21.5 ReplayMod .mcpr file",
                filetypes=[("ReplayMod recordings", "*.mcpr"), ("All files", "*.*")],
            )
            if not p:
                return
            ok, why, md = m2f.can_convert_mcpr(p)
            if not ok:
                messagebox.showerror(APP_NAME, why, parent=win)
                return
            chosen_path.set(p)
            chosen_player.set("")
            chosen_dur["sec"] = float(md.get("duration") or 0) / 1000.0
            sel_var.set(f"Selected file: {os.path.basename(p)}  ({int(chosen_dur['sec'] // 60)}m {int(chosen_dur['sec'] % 60):02d}s)")

        ttk.Button(top, text="Browse .mcpr…", command=_browse).grid(row=0, column=2)

        twrap = ttk.Frame(outer)
        twrap.grid(row=2, column=0, sticky="nsew", pady=(0, 6))
        twrap.columnconfigure(0, weight=1)
        twrap.rowconfigure(0, weight=1)
        tree = ttk.Treeview(twrap, columns=("date", "player", "dur", "size", "file"), show="headings", height=10)
        for cid, hd, w in (("date", "Date & Time", 128), ("player", "Player", 130), ("dur", "Length", 72), ("size", "Size", 76), ("file", "Filename", 240)):
            tree.heading(cid, text=hd)
            tree.column(cid, width=w, stretch=(cid == "file"), anchor="e" if cid in ("dur", "size") else "w")
        tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(twrap, orient="vertical", command=tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=sb.set)

        shown_rows: list[dict] = []

        def _populate(*_a) -> None:
            q = q_var.get().strip().lower()
            tree.delete(*tree.get_children())
            shown_rows.clear()
            for r in mcpr_rows:
                if q and q not in r["search"]:
                    continue
                idx = len(shown_rows)
                shown_rows.append(r)
                tree.insert("", "end", iid=str(idx), values=(r["date"], r["player"], r["dur_lbl"], r["size_lbl"], r["file"]))
                if idx >= 400:
                    break

        q_var.trace_add("write", _populate)
        _populate()

        sel_var = tk.StringVar(value=f"{len(mcpr_rows)} playable 1.21.5 .mcpr recordings found in library — pick one above or Browse.")
        ttk.Label(outer, textvariable=sel_var, font=("Segoe UI", 9, "bold")).grid(row=3, column=0, sticky="w", pady=(0, 6))

        def _on_sel(_e=None) -> None:
            s = tree.selection()
            if not s:
                return
            r = shown_rows[int(s[0])]
            chosen_path.set(r["path"])
            chosen_player.set(r["player"] if r["player"] != "—" else "")
            chosen_dur["sec"] = r["dur_sec"]
            sel_var.set(f"Selected: {r['date']} · {r['player']} · {r['dur_lbl']} ({r['size_lbl']})")

        tree.bind("<<TreeviewSelect>>", _on_sel)

        opts = ttk.LabelFrame(outer, text="Conversion & Splitting Mode", padding=8)
        opts.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        opts.columnconfigure(1, weight=1)
        mode_var = tk.StringVar(value="full")
        trim_var = tk.StringVar(value="10:00")
        split_var = tk.StringVar(value="5:00, 10:00")

        ttk.Radiobutton(opts, text="Convert full recording (1 Flashback replay)", variable=mode_var, value="full").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(opts, text="Trim end at (fast for 3h clips!):", variable=mode_var, value="trim").grid(row=1, column=0, sticky="w", pady=(3, 0))
        ttk.Entry(opts, textvariable=trim_var, width=16).grid(row=1, column=1, sticky="w", padx=(6, 0), pady=(3, 0))
        ttk.Radiobutton(opts, text="Split at times / ranges:", variable=mode_var, value="split").grid(row=2, column=0, sticky="w", pady=(3, 0))
        ttk.Entry(opts, textvariable=split_var).grid(row=2, column=1, sticky="ew", padx=(6, 0), pady=(3, 0))
        open_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="Open first created replay in Flashback 1.21.5 when done", variable=open_var).grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))

        brow = ttk.Frame(outer)
        brow.grid(row=5, column=0, sticky="ew")

        def _do_convert() -> None:
            p = chosen_path.get().strip()
            if not p or not os.path.isfile(p):
                messagebox.showinfo(APP_NAME, "Select a .mcpr recording from the list or click 'Browse .mcpr…' first.", parent=win)
                return
            md_mode = mode_var.get()
            dur_s = chosen_dur["sec"]
            ranges_sec = None
            try:
                if md_mode == "trim":
                    end_s = fbpanel.parse_timestamp_sec(trim_var.get())
                    if end_s < 1.0:
                        raise ValueError("Trim end time must be at least 1 second.")
                    ranges_sec = [(0.0, end_s)]
                elif md_mode == "split":
                    ranges_sec = fbpanel.parse_split_ranges(split_var.get(), dur_s)
            except ValueError as exc:
                messagebox.showerror(APP_NAME, str(exc), parent=win)
                return

            pl = chosen_player.get().strip()
            stem = os.path.splitext(os.path.basename(p))[0]
            disp = f"{stem} ({pl})" if pl else stem
            do_open = bool(open_var.get())
            win.destroy()

            def work(_data):
                created = fbpanel.split_mcpr_to_flashback_parts(
                    p, fb_1215, ranges_sec,
                    display_base=disp,
                    source_player=pl,
                    data=self.data,
                    say=print,
                )
                started = None
                if do_open and created:
                    pick_fb = next((f for f in fbm.flashback_folders() if os.path.abspath(f["path"]) == os.path.abspath(fb_1215)), None)
                    inst = pick_fb.get("name") if pick_fb else "Flashback 1.21.5"
                    try:
                        ores = fbpanel.open_in_flashback(fb_1215, created[0]["file"], instance_name=inst)
                        started = ores.get("message")
                    except Exception as exc:
                        started = str(exc)
                return {"created": created, "started": started}

            def after(res):
                created = res["created"]
                self._vid_refresh_panels()
                names = "\n".join(f"• {c['name']}" for c in created[:8])
                self.log(f"Converted .mcpr → {len(created)} Flashback 1.21.5 Safe Cop{'y' if len(created) == 1 else 'ies'}!\n")
                extra = f"\n\n{res['started']}" if res.get("started") else ""
                messagebox.showinfo(
                    APP_NAME,
                    f"Ready in Flashback 1.21.5 ({len(created)} Safe Cop{'y' if len(created) == 1 else 'ies'}):\n\n{names}{extra}",
                )

            self._run("Converting .mcpr → Flashback 1.21.5…", work, after)

        ttk.Button(brow, text="Convert to Flashback 1.21.5", command=_do_convert).pack(side="left")
        ttk.Button(brow, text="Close", command=win.destroy).pack(side="right")

    def _vid_suggest_music(self) -> None:
        """Open the Scene-Aware Soundtrack Recommender for the selected Flashback Studio clip."""
        from . import fbpanel, music_match as mm
        pick = self._vid_selected_panel()
        if not pick:
            messagebox.showinfo(APP_NAME, "Select a Flashback recording in the table first.")
            return
        doc = fbpanel.read_panel(pick["flashback"], pick["uuid"])
        ed = fbpanel.editor_state_summary(pick["flashback"], pick["uuid"])
        exp_start = int(ed.get("export_start") or 0)
        exp_end = int(ed.get("export_end") or 0)
        clip_dur = max(0.0, (exp_end - exp_start) / 20.0) if (exp_end > exp_start) else float((pick.get("total_ticks") or 0) / 20.0)
        events = list(doc.get("events") or [])
        moments_in = list(doc.get("moments") or [])
        climax_sec = None
        if moments_in:
            best_m = max(moments_in, key=lambda x: float(x.get("score") or 0.0))
            mt = int(best_m.get("tick") or 0)
            if exp_end > exp_start and exp_start <= mt <= exp_end:
                climax_sec = max(0.0, (mt - exp_start) / 20.0)
            elif mt > 0:
                climax_sec = mt / 20.0
        elif events:
            key_ev = next((e for e in events if e.get("kind") in ("death", "advancement")), events[0])
            et = int(key_ev.get("tick") or 0)
            if exp_end > exp_start and exp_start <= et <= exp_end:
                climax_sec = max(0.0, (et - exp_start) / 20.0)

        scene = mm.detect_scene_vibe(
            title=pick.get("name") or pick.get("file") or "",
            events=events + moments_in,
            note=pick.get("note") or "",
            clip_duration_sec=clip_dur,
            climax_in_clip_sec=climax_sec,
        )
        self._open_music_recommender(mode="flashback", scene=scene, scene_title=pick.get("name") or pick.get("file") or "Replay", target=pick)

    def _fm_suggest_music(self) -> None:
        """Open the Scene-Aware Soundtrack Recommender for the selected Find Moments entry."""
        from . import music_match as mm
        m = self._fm_selected()
        if m is None:
            messagebox.showinfo(APP_NAME, "Select a moment in the list first.")
            return
        start_ms = int(m.get("start") or 0)
        end_ms = int(m.get("end") or start_ms)
        dur_s = max(15.0, (end_ms - start_ms) / 1000.0)
        evs = list(m.get("events") or [])
        climax_s = None
        if evs:
            top_ev = max(evs, key=lambda x: float(x.get("points") or 0.0))
            climax_s = max(0.0, (int(top_ev.get("t") or start_ms) - start_ms) / 1000.0)
        scene = mm.detect_scene_vibe(
            title=m.get("title") or "",
            tags=m.get("tags") or [],
            mood=m.get("mood"),
            events=evs,
            clip_duration_sec=dur_s,
            climax_in_clip_sec=climax_s if (climax_s is not None and climax_s > 1.0) else min(dur_s * 0.45, 25.0),
        )
        self._open_music_recommender(mode="moment", scene=scene, scene_title=m.get("title") or "Moment", target=m)

    def _mon_suggest_music(self) -> None:
        """Open the Scene-Aware Soundtrack Recommender for the active Montage project."""
        from . import music_match as mm
        if not self.mon_current:
            messagebox.showinfo(APP_NAME, "Create or pick a Montage project first.")
            return
        clips = list(self.mon_current.get("clips") or [])
        sel_idxs = []
        if hasattr(self, "mon_tree"):
            sel_idxs = [int(i) for i in self.mon_tree.selection() if str(i).isdigit()]
        focus_clips = [clips[i] for i in sel_idxs if 0 <= i < len(clips)] if sel_idxs else clips
        titles = " ".join(str(c.get("title") or "") for c in focus_clips[:20])
        scene = mm.detect_scene_vibe(
            title=f"{self.mon_current.get('name', 'Montage')} {titles}",
            events=[{"text": str(c.get("title") or "")} for c in focus_clips[:30]],
            clip_duration_sec=max(60.0, len(focus_clips) * 25.0),
        )
        span_info = (min(sel_idxs), max(sel_idxs)) if sel_idxs else (0, max(0, len(clips) - 1))
        self._open_music_recommender(
            mode="montage", scene=scene,
            scene_title=f"Montage: {self.mon_current.get('name', 'Project')} (clips #{span_info[0] + 1}–#{span_info[1] + 1})",
            target={"span": span_info},
        )

    def _open_music_recommender(self, *, mode: str, scene: dict, scene_title: str, target) -> None:
        """Unified Scene-Aware Soundtrack Recommender dialog (Flashback Studio, Find Moments, and Montage)."""
        from . import fbpanel, montage as mo_proj, music_match as mm

        win = tk.Toplevel(self.root)
        win.title("Suggest Music — Scene Soundtrack Matcher")
        win.transient(self.root)
        win.geometry("980x650")
        win.minsize(820, 540)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        cancel_scan = threading.Event()

        def _on_close() -> None:
            cancel_scan.set()
            mm.stop_preview()
            try:
                win.destroy()
            except Exception:
                pass

        win.protocol("WM_DELETE_WINDOW", _on_close)

        outer = ttk.Frame(win, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(4, weight=1)

        # Row 0: Scene detection summary + Vibe override
        hdr = ttk.Frame(outer)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        hdr.columnconfigure(0, weight=1)
        ttk.Label(hdr, text=f"Scene: {scene_title}", font=("Segoe UI", 10, "bold"),
                  wraplength=650).grid(row=0, column=0, sticky="w")
        ttk.Label(hdr, text=scene.get("reason") or "", foreground=pal.get("muted", "#5b687c"),
                  wraplength=650).grid(row=1, column=0, sticky="w")

        vibe_box = ttk.Frame(hdr)
        vibe_box.grid(row=0, column=1, rowspan=2, sticky="e", padx=(10, 0))
        ttk.Label(vibe_box, text="Vibe:").pack(side="left", padx=(0, 4))
        vibe_labels = ["Auto (Detected)"] + [v["label"] for v in mm.VIBES]
        vibe_ids = [""] + [v["id"] for v in mm.VIBES]
        vibe_var = tk.StringVar(value="Auto (Detected)")
        vibe_cb = ttk.Combobox(vibe_box, textvariable=vibe_var, state="readonly", width=28, values=vibe_labels)
        vibe_cb.pack(side="left")

        # Row 1: Music Library status + Scan / Add Folder
        libbar = ttk.Frame(outer)
        libbar.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        libbar.columnconfigure(0, weight=1)
        lib_status_var = tk.StringVar(value="Loading music index…")
        ttk.Label(libbar, textvariable=lib_status_var, foreground=pal.get("muted", "#5b687c")).grid(row=0, column=0, sticky="w")
        scan_btn = ttk.Button(libbar, text="Scan / Refresh Library")
        scan_btn.grid(row=0, column=1, padx=(8, 4))
        cancel_scan_btn = ttk.Button(libbar, text="⏹ Cancel", state="disabled", command=lambda: (cancel_scan.set(), lib_status_var.set("Cancelling scan…")))
        cancel_scan_btn.grid(row=0, column=2, padx=(0, 4))
        add_folder_btn = ttk.Button(libbar, text="Add Folder…")
        add_folder_btn.grid(row=0, column=3, padx=(0, 4))
        pull_pl_btn = ttk.Button(
            libbar, text="🌐 Pull Playlist…",
            command=lambda: self._open_playlist_import_dialog(
                parent=win,
                target_vibe=state.get("vibe_id") or "auto",
                on_imported=lambda _res: (state.__setitem__("index", mm.load_index()), _refresh_list()),
            ),
        )
        pull_pl_btn.grid(row=0, column=4, padx=(0, 4))
        org_btn = ttk.Button(
            libbar, text="📁 Folders & Organize…",
            command=lambda: self._open_music_folders_organize_dialog(
                parent=win,
                on_changed=lambda: (state.__setitem__("index", mm.load_index()), _refresh_list()),
            ),
        )
        org_btn.grid(row=0, column=5)

        # Row 2: Optional Continue Current Song banner (Flashback Studio mode)
        cont_frame = ttk.LabelFrame(outer, text="Seamless Continuity Suggestion", padding=6)
        cont_var = tk.StringVar(value="")
        cont_lbl = ttk.Label(cont_frame, textvariable=cont_var, wraplength=740)
        cont_lbl.pack(side="left", fill="x", expand=True)
        cont_btn = ttk.Button(cont_frame, text="↪ Continue Current Song")
        cont_btn.pack(side="right", padx=(8, 0))

        # Row 3: Filters
        flt = ttk.Frame(outer)
        flt.grid(row=3, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(flt, text="Category:").pack(side="left", padx=(0, 4))
        cat_var = tk.StringVar(value="All")
        cat_cb = ttk.Combobox(flt, textvariable=cat_var, state="readonly", width=14,
                              values=["All", "Anime", "Game", "Movie", "Mainstream", "Rock / Hi-Fi", "Other"])
        cat_cb.pack(side="left", padx=(0, 10))
        unused_var = tk.BooleanVar(value=False)
        instr_var = tk.BooleanVar(value=False)
        fav_var = tk.BooleanVar(value=False)
        hide_blk_var = tk.BooleanVar(value=True)
        safe_only_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(flt, text="Unused only", variable=unused_var).pack(side="left", padx=(0, 6))
        ttk.Checkbutton(flt, text="Instrumental", variable=instr_var).pack(side="left", padx=(0, 6))
        ttk.Checkbutton(flt, text="★ Favorites", variable=fav_var).pack(side="left", padx=(0, 6))
        ttk.Checkbutton(flt, text="Hide Blocked", variable=hide_blk_var).pack(side="left", padx=(0, 6))
        ttk.Checkbutton(flt, text="✅ Safe only", variable=safe_only_var).pack(side="left", padx=(0, 8))
        q_var = tk.StringVar(value="")
        ttk.Entry(flt, textvariable=q_var, width=20).pack(side="left", fill="x", expand=True)

        # Row 4: Ranked recommendations table
        twrap = ttk.Frame(outer)
        twrap.grid(row=4, column=0, sticky="nsew", pady=(0, 6))
        twrap.columnconfigure(0, weight=1)
        twrap.rowconfigure(0, weight=1)
        cols = ("match", "cpy", "title", "artist", "cat", "bpm", "dur", "drop", "why")
        tree = ttk.Treeview(twrap, columns=cols, show="headings", height=12, selectmode="browse")
        for cid, hd, w, anc, st in (
            ("match", "Match", 52, "center", False),
            ("cpy", "YouTube", 92, "center", False),
            ("title", "Track Title", 210, "w", True),
            ("artist", "Artist / Folder", 135, "w", False),
            ("cat", "Category", 80, "w", False),
            ("bpm", "BPM", 48, "e", False),
            ("dur", "Len", 48, "e", False),
            ("drop", "Drop @", 54, "e", False),
            ("why", "Audio DNA & Status", 220, "w", True),
        ):
            tree.heading(cid, text=hd)
            tree.column(cid, width=w, anchor=anc, stretch=st)
        tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(twrap, orient="vertical", command=tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=sb.set)

        # Row 5: Audition, Taste & Copyright Controls
        aud = ttk.Frame(outer)
        aud.grid(row=5, column=0, sticky="ew", pady=(0, 4))
        play_status_var = tk.StringVar(value="Tip: Double-click any track to audition its Climax / Drop immediately!")
        ttk.Button(aud, text="▶ Play Start", command=lambda: _audition(False)).pack(side="left", padx=(0, 4))
        ttk.Button(aud, text="⚡ Play Drop", command=lambda: _audition(True)).pack(side="left", padx=(0, 4))
        ttk.Button(aud, text="⚡ Pick Drop…", command=lambda: _pick_drop_for_rec()).pack(side="left", padx=(0, 4))
        ttk.Button(aud, text="■ Stop", command=lambda: (mm.stop_preview(), play_status_var.set("Stopped."))).pack(side="left", padx=(0, 8))
        ttk.Label(aud, text="Vol:").pack(side="left", padx=(0, 3))
        rec_vol_var = tk.DoubleVar(value=mm.get_preview_volume_pct())
        rec_vol_lbl_var = tk.StringVar(value="")

        def _fmt_pvol(pct_v: float) -> str:
            g, db = mm.preview_volume_gain(pct_v)
            return "Muted" if g <= 0.0 else f"{pct_v:.0f}% ({db:.0f} dB)"

        rec_vol_lbl_var.set(_fmt_pvol(rec_vol_var.get()))

        def _on_rec_vol_drag(val=None) -> None:
            p = max(0.0, min(100.0, float(rec_vol_var.get())))
            rec_vol_lbl_var.set(_fmt_pvol(p))

        def _on_rec_vol_release(_e=None) -> None:
            p = mm.set_preview_volume_pct(rec_vol_var.get())
            rec_vol_lbl_var.set(_fmt_pvol(p))
            if mm.is_preview_playing() and state.get("last_aud"):
                tr_p, st_s = state["last_aud"]
                threading.Thread(
                    target=lambda: mm.preview_track(tr_p, start_sec=st_s, duration_sec=None, volume_pct=p),
                    daemon=True,
                ).start()

        rec_vol_scale = ttk.Scale(aud, from_=0.0, to=100.0, length=210, variable=rec_vol_var, command=_on_rec_vol_drag)
        rec_vol_scale.pack(side="left", padx=(0, 4))
        rec_vol_scale.bind("<ButtonRelease-1>", _on_rec_vol_release)
        ttk.Label(aud, textvariable=rec_vol_lbl_var, width=13).pack(side="left", padx=(0, 8))
        ttk.Button(aud, text="★ Favorite", command=lambda: _taste("fav")).pack(side="left", padx=(0, 4))
        ttk.Button(aud, text="+ Tag to Vibe", command=lambda: _taste("tag")).pack(side="left", padx=(0, 4))
        ttk.Button(aud, text="👎 Not for Vibe", command=lambda: _taste("dislike")).pack(side="left", padx=(0, 8))
        ttk.Label(aud, textvariable=play_status_var, foreground=pal.get("muted", "#5b687c")).pack(side="left", fill="x", expand=True)

        # Row 6: Copyright Verdict & Batch Test Bar (MEZTKING/copyright-test-video integration)
        cpybar = ttk.Frame(outer)
        cpybar.grid(row=6, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(cpybar, text="YouTube Copyright:").pack(side="left", padx=(0, 6))
        ttk.Button(cpybar, text="✅ Mark Safe", command=lambda: _set_cpy("safe")).pack(side="left", padx=(0, 4))
        ttk.Button(cpybar, text="⚠ Claimed", command=lambda: _set_cpy("claimed")).pack(side="left", padx=(0, 4))
        ttk.Button(cpybar, text="🌍 Region-Blocked", command=lambda: _set_cpy("region_blocked")).pack(side="left", padx=(0, 4))
        ttk.Button(cpybar, text="🚫 Blocked", command=lambda: _set_cpy("blocked")).pack(side="left", padx=(0, 10))
        ttk.Button(cpybar, text="+ Queue Test", command=lambda: _queue_cpy()).pack(side="left", padx=(0, 4))
        ttk.Button(cpybar, text="🛡 Copyright Test…", command=lambda: _open_cpy_from_rec()).pack(side="left", padx=(0, 8))
        cpy_q_var = tk.StringVar(value="")
        ttk.Label(cpybar, textvariable=cpy_q_var, foreground=pal.get("muted", "#5b687c")).pack(side="left")

        # Row 7: Primary action footer
        foot = ttk.Frame(outer)
        foot.grid(row=7, column=0, sticky="ew")
        align_var = tk.BooleanVar(value=bool(scene.get("climax_in_clip_sec")))
        align_lbl_var = tk.StringVar(value="Align song drop to scene climax")
        if mode in ("flashback", "moment"):
            ttk.Checkbutton(foot, textvariable=align_lbl_var, variable=align_var).pack(side="left", padx=(0, 12))

        primary_lbl = {
            "flashback": "Attach to Clip",
            "moment": "Open in Flashback + Attach",
            "montage": "Add as Chapter Song",
            "masterplan": "Assign to Master Plan",
        }[mode]
        ttk.Button(foot, text=primary_lbl, command=lambda: _apply_selected()).pack(side="left")
        ttk.Button(foot, text="Close", command=_on_close).pack(side="right")

        state = {"index": mm.load_index(), "recs": [], "vibe_id": scene.get("primary", "adventure"), "cont": None, "scanning": False}

        def _fmt_t(sec: float) -> str:
            s = max(0, int(round(sec)))
            return f"{s // 60}:{s % 60:02d}"

        def _selected_rec() -> dict | None:
            sel = tree.selection()
            if not sel:
                return None
            idx_i = int(sel[0])
            return state["recs"][idx_i] if 0 <= idx_i < len(state["recs"]) else None

        def _update_align_label(_e=None) -> None:
            rec = _selected_rec()
            if rec and rec.get("align_offset_sec", 0.0) > 0.5:
                align_lbl_var.set(f"Align drop ({_fmt_t(rec['drop_sec'])}) to climax -> start song @ {_fmt_t(rec['align_offset_sec'])}")
            else:
                align_lbl_var.set("Align song drop to scene climax (starts @ 0:00)")

        def _refresh_list(*_a) -> None:
            vi = vibe_cb.current()
            v_over = vibe_ids[vi] if 0 <= vi < len(vibe_ids) else ""
            yr = self.vid_year_var.get() if hasattr(self, "vid_year_var") else "All years"
            res = mm.recommend_music(
                scene,
                vibe_override=v_over or None,
                category_filter=cat_var.get(),
                unused_only=bool(unused_var.get()),
                instrumental_only=bool(instr_var.get()),
                favorites_only=bool(fav_var.get()),
                hide_blocked=bool(hide_blk_var.get()),
                safe_only=bool(safe_only_var.get()),
                search=q_var.get(),
                panel_rows=self.fb_panel_rows,
                year=yr,
                limit=60,
                index=state["index"],
            )
            state["recs"] = res["recommendations"]
            state["vibe_id"] = res["vibe_id"]
            state["cont"] = res.get("continue_suggestion")

            from . import copyright_test as cpy
            q_cnt = len(cpy.get_queue())
            cpy_q_var.set(f"Test queue: {q_cnt} song{'s' if q_cnt != 1 else ''}" if q_cnt else "Queue candidate songs to batch-test on YouTube!")

            prefs = mm.load_prefs()
            f_list = ", ".join(prefs.get("folders") or [])
            if not state["scanning"]:
                lib_status_var.set(f"Library: {res['total_indexed']} tracks indexed ({f_list}) · Showing top {len(state['recs'])} for {res['vibe_label']}")

            if mode == "flashback" and state["cont"]:
                cont_var.set(state["cont"]["summary"])
                cont_frame.grid(row=2, column=0, sticky="ew", pady=(0, 6))
            else:
                cont_frame.grid_forget()

            # Update category filter dropdown with discovered categories
            cats = sorted({(t.get("category") or "Other") for t in (state["index"].get("tracks") or {}).values()})
            if cats:
                cat_cb.configure(values=["All", *cats])

            tree.delete(*tree.get_children())
            for i, rec in enumerate(state["recs"]):
                tr = rec["track"]
                star = "★ " if rec["favorite"] else ""
                drop_s = float(rec.get("drop_sec") or 0)
                drop_disp = ("★" if rec.get("drop_is_custom") else "") + (_fmt_t(drop_s) if drop_s > 0.1 else "—")
                tree.insert("", "end", iid=str(i), values=(
                    f"{int(round(rec['score']))}%",
                    rec.get("copyright_label") or "Untested",
                    star + (tr.get("title") or tr.get("name") or ""),
                    tr.get("artist") or "—",
                    tr.get("category") or "Other",
                    f"{int(round(float(tr.get('bpm', 0))))}",
                    _fmt_t(float(tr.get("duration_sec") or 0)),
                    drop_disp,
                    rec["reasons"],
                ))
            if state["recs"]:
                tree.selection_set("0")
                _update_align_label()

        def _pick_drop_for_rec() -> None:
            rec = _selected_rec()
            if not rec:
                messagebox.showinfo(APP_NAME, "Select a song in the list first.", parent=win)
                return
            mm.stop_preview()
            tr = rec["track"]
            self._open_pick_drop_dialog(
                tr["path"],
                parent=win,
                title=tr.get("title") or tr.get("name") or "",
                duration_sec=float(tr.get("duration_sec") or 0.0),
                on_saved=lambda d_val: (
                    _refresh_list(),
                    play_status_var.set(
                        f"Saved custom Drop @ {_fmt_t(d_val)} for '{(tr.get('title') or '')[:30]}'!"
                        if d_val is not None else
                        f"Reset '{(tr.get('title') or '')[:30]}' back to auto-detected drop."
                    ),
                ),
            )

        def _set_cpy(st: str) -> None:
            rec = _selected_rec()
            if not rec:
                return
            from tkinter import simpledialog
            from . import copyright_test as cpy
            note = ""
            if st == cpy.STATUS_REGION_BLOCKED:
                ans = simpledialog.askstring(
                    APP_NAME,
                    f"Which countries/territories is '{rec['track']['title'][:40]}' blocked in?\n(e.g. Japan, Russia — leave blank if unknown)",
                    initialvalue="Japan, Russia",
                    parent=win,
                )
                if ans is None:
                    return
                note = ans.strip()
            info = cpy.set_status(rec["track"]["path"], st, note=note)
            play_status_var.set(f"Marked '{rec['track']['title'][:32]}' as {info['label']}.")
            _refresh_list()

        def _queue_cpy() -> None:
            rec = _selected_rec()
            if not rec:
                return
            from . import copyright_test as cpy
            q = cpy.add_to_queue([rec["track"]["path"]])
            cpy_q_var.set(f"Test queue: {len(q)} song{'s' if len(q) != 1 else ''}")
            play_status_var.set(f"Added '{rec['track']['title'][:32]}' to Copyright Test queue ({len(q)} total).")

        def _open_cpy_from_rec() -> None:
            from . import copyright_test as cpy
            if not cpy.get_queue() and state["recs"]:
                # Pre-populate queue with top 5 visible recommendations if queue is empty
                cpy.add_to_queue([r["track"]["path"] for r in state["recs"][:5]])
            self._open_copyright_test_dialog(source="queue", on_status_change=_refresh_list)

        def _audition(at_drop: bool) -> None:
            rec = _selected_rec()
            if not rec:
                return
            tr = rec["track"]
            st = max(0.0, float(rec.get("drop_sec") or 0.0) - 2.0) if at_drop else 0.0
            pvol = mm.set_preview_volume_pct(rec_vol_var.get())
            state["last_aud"] = (tr["path"], st)
            play_status_var.set(f"Decoding preview for '{tr['title'][:36]}' @ {_fmt_t(st)}…")

            def _bg():
                try:
                    mm.preview_track(tr["path"], start_sec=st, duration_sec=None, volume_pct=pvol)
                    win.after(0, lambda: play_status_var.set(f"Playing '{tr['title'][:36]}' @ {_fmt_t(st)} ({_fmt_pvol(pvol)})"))
                except Exception as exc:
                    win.after(0, lambda e=str(exc): play_status_var.set(f"Preview failed: {e}"))

            threading.Thread(target=_bg, daemon=True).start()

        def _taste(kind: str) -> None:
            rec = _selected_rec()
            if not rec:
                return
            fp = rec["track"]["path"]
            vid = state["vibe_id"]
            if kind == "fav":
                st = mm.toggle_favorite(fp)
                play_status_var.set(f"{'Starred' if st else 'Unstarred'} '{rec['track']['title'][:32]}'.")
            elif kind == "tag":
                st = mm.toggle_custom_vibe(fp, vid)
                play_status_var.set(f"{'Pinned to' if st else 'Removed from'} {mm.VIBE_BY_ID[vid]['short']}.")
            elif kind == "dislike":
                mm.mark_disliked(fp, vid)
                play_status_var.set(f"Demoted '{rec['track']['title'][:32]}' for {mm.VIBE_BY_ID[vid]['short']}.")
            _refresh_list()

        def _run_scan(force: bool = False) -> None:
            if state["scanning"]:
                return
            cancel_scan.clear()
            state["scanning"] = True
            scan_btn.configure(state="disabled")
            cancel_scan_btn.configure(state="normal")
            lib_status_var.set("Scanning music library (first scan takes ~25s for 1,100 tracks; instant afterwards)…")

            def _prog(done, total, msg):
                def _u(d=done, t=total, m_=msg):
                    if win.winfo_exists():
                        lib_status_var.set(f"Scanning {d}/{t} ({int(100 * d / max(1, t))}%) — {m_[:55]}")
                self.root.after(0, _u)

            def _bg():
                try:
                    res = mm.scan_music_folders(force_rescan=force, workers=8, progress=_prog, cancel_event=cancel_scan)
                    def _done():
                        state["scanning"] = False
                        state["index"] = res["index"]
                        if win.winfo_exists():
                            scan_btn.configure(state="normal")
                            cancel_scan_btn.configure(state="disabled")
                            was_c = cancel_scan.is_set()
                            lib_status_var.set(
                                f"Scan cancelled ({res['total']} tracks cached so far)."
                                if was_c else
                                f"Indexed {res['total']} tracks ({res['scanned']} new, {res['cached']} cached)."
                            )
                            _refresh_list()
                    self.root.after(0, _done)
                except Exception as exc:
                    def _err(e=str(exc)):
                        state["scanning"] = False
                        if win.winfo_exists():
                            scan_btn.configure(state="normal")
                            cancel_scan_btn.configure(state="disabled")
                            lib_status_var.set(f"Scan error: {e}")
                    self.root.after(0, _err)

            threading.Thread(target=_bg, daemon=True).start()

        def _add_folder() -> None:
            d = filedialog.askdirectory(parent=win, title="Choose a music folder to add")
            if not d:
                return
            prefs = mm.load_prefs()
            folders = list(prefs.get("folders") or [])
            if all(os.path.normcase(x) != os.path.normcase(d) for x in folders):
                folders.append(d)
                prefs["folders"] = folders
                mm.save_prefs(prefs)
            _run_scan(force=False)

        def _do_continue() -> None:
            if mode != "flashback" or not target:
                return
            _on_close()
            self._vid_continue_handoff()

        def _apply_selected() -> None:
            rec = _selected_rec()
            if not rec:
                messagebox.showinfo(APP_NAME, "Select a track from the list first.", parent=win)
                return
            tr = rec["track"]
            song_path = tr["path"]
            offset_s = float(rec.get("align_offset_sec") or 0.0) if align_var.get() else 0.0
            mm.record_user_pick(song_path, state["vibe_id"])
            _on_close()

            if mode == "flashback":
                pick = target
                make_copy = False
                if not pick.get("copy"):
                    ans = messagebox.askyesnocancel(
                        APP_NAME,
                        f"'{pick['name']}' is an ORIGINAL replay.\n\n"
                        "Make a safe copy first and attach the song to the copy instead? (Recommended)\n\n"
                        "Yes = Make safe copy & attach song\nNo = Attach to this replay anyway\nCancel = Do nothing",
                    )
                    if ans is None:
                        return
                    make_copy = bool(ans)

                def work(_data):
                    fb, uid, rname = pick["flashback"], pick["uuid"], pick["name"]
                    if make_copy:
                        cp = fbpanel.make_safe_copy(fb, uid, label="music", data=self.data)
                        uid, rname = cp["uuid"], cp["name"]
                    mus = fbpanel.set_music(fb, uid, song_path, start=0.0, offset=offset_s, volume=0.55)
                    return {"name": rname, "music": mus}

                def after(res):
                    self._vid_refresh_panels()
                    self.log(f"Attached recommended song '{tr['title']}' @ {_fmt_t(offset_s)} to {res['name']}\n")
                    messagebox.showinfo(APP_NAME, f"Attached '{tr['title']}' (@ {_fmt_t(offset_s)}) to:\n{res['name']}")

                self._run(f"Attaching '{tr['title'][:28]}'…", work, after)
                return

            if mode == "moment":
                m_obj = target
                from . import moments as mo

                def work(data):
                    res = mo.watch_moment_in_flashback(data, m_obj, launch=False, say=print)
                    if res.get("format") == "flashback" and res.get("uuid") and res.get("flashback"):
                        fbpanel.set_music(res["flashback"], res["uuid"], song_path, start=0.0, offset=offset_s, volume=0.55)
                        if res.get("installed") and res.get("instance"):
                            try:
                                ores = fbpanel.open_in_flashback(res["flashback"], res["file"], instance_name=res["instance"])
                                res["started"] = ores.get("message")
                            except Exception as exc:
                                res["started"] = str(exc)
                    return res

                def after(res):
                    self._vid_refresh_panels()
                    msg = f"Opened '{res['name']}' in {res.get('instance') or 'Flashback'} with '{tr['title']}' attached (@ {_fmt_t(offset_s)})!"
                    self.hist_status_var.set(msg)
                    self.log(msg + "\n")

                self._run(f"Opening moment with '{tr['title'][:24]}'…", work, after)
                return

            if mode == "montage" and self.mon_current:
                s_idx, e_idx = target.get("span") or (0, max(0, len(self.mon_current.get("clips") or []) - 1))
                self.mon_current["songs"].append(mo_proj.new_song(
                    song_path, start_clip=s_idx, end_clip=e_idx, offset=offset_s, volume=0.9, fade_in=1.0, fade_out=2.0,
                ))
                mo_proj.save_project(self.mon_current)
                self._mon_render_tables()
                self.log(f"Added chapter song '{tr['title']}' to '{self.mon_current['name']}'.\n")
                return

            if mode == "masterplan" and isinstance(target, dict) and callable(target.get("on_pick")):
                target["on_pick"](song_path, tr["title"], offset_s)

        scan_btn.configure(command=lambda: _run_scan(force=False))
        add_folder_btn.configure(command=_add_folder)
        cont_btn.configure(command=_do_continue)
        vibe_cb.bind("<<ComboboxSelected>>", _refresh_list)
        cat_cb.bind("<<ComboboxSelected>>", _refresh_list)
        for v_bool in (unused_var, instr_var, fav_var, hide_blk_var, safe_only_var):
            v_bool.trace_add("write", _refresh_list)
        q_var.trace_add("write", _refresh_list)
        tree.bind("<<TreeviewSelect>>", _update_align_label)
        tree.bind("<Double-1>", lambda _e: _audition(True))

        _refresh_list()
        # Automatically trigger initial background scan if index is empty
        if not (state["index"].get("tracks") or {}):
            _run_scan(force=False)

    def _open_pick_drop_dialog(self, track_path: str, *, parent=None, title: str = "", duration_sec: float = 0.0, on_saved=None) -> None:
        """Seekable audio scrubber popup so the user can pick their own exact beat drop timestamp."""
        import threading
        from . import copyright_test as cpy, music_match as mm

        if not track_path or not os.path.isfile(track_path):
            messagebox.showinfo(APP_NAME, "Song file not found on disk.", parent=parent or self.root)
            return
        idx = mm.load_index()
        nk = os.path.normcase(os.path.abspath(track_path))
        tr = (idx.get("tracks") or {}).get(nk) if isinstance(idx.get("tracks"), dict) else None
        song_title = title or (tr.get("title") if isinstance(tr, dict) else "") or cpy.clean_song_title(track_path)
        dur_s = float(duration_sec or (tr.get("duration_sec") if isinstance(tr, dict) else 0.0) or cpy.probe_duration_sec(track_path) or 180.0)
        cur_drop, is_custom = mm.effective_drop_sec(track_path, tr if isinstance(tr, dict) else None)

        par = parent if (parent is not None and parent.winfo_exists()) else self.root
        dwin = tk.Toplevel(par)
        dwin.title(f"Pick Song Drop — {song_title[:48]}")
        dwin.transient(par)
        dwin.geometry("680x270")
        dwin.minsize(580, 240)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        dwin.configure(bg=pal["bg"])

        player = mm.AudioPlayer()
        player.load(track_path, title=song_title, duration_sec=dur_s, drop_sec=cur_drop)
        st_d = {"dragging": False, "tick": None, "drop_sec": cur_drop, "is_custom": is_custom}

        def _close() -> None:
            if st_d.get("tick"):
                try:
                    dwin.after_cancel(st_d["tick"])
                except Exception:
                    pass
            try:
                player.stop()
            except Exception:
                pass
            if dwin.winfo_exists():
                dwin.destroy()

        dwin.protocol("WM_DELETE_WINDOW", _close)

        frm = ttk.Frame(dwin, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)

        ttk.Label(frm, text=f"♪ {song_title}", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w", pady=(0, 3))
        drop_info_var = tk.StringVar(
            value=f"Current Drop: {'★ Custom ' if is_custom else 'Auto '}{cpy.format_yt_timestamp(cur_drop)}  — scrub the slider below and click '⚡ Set Drop = Here' right when the drop hits!"
        )
        ttk.Label(frm, textvariable=drop_info_var, foreground=pal.get("muted", "#5b687c"), wraplength=640).grid(row=1, column=0, sticky="w", pady=(0, 8))

        # Seek bar
        srow = ttk.Frame(frm)
        srow.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        srow.columnconfigure(1, weight=1)
        pos_v = tk.StringVar(value="00:00")
        dur_v = tk.StringVar(value=cpy.format_yt_timestamp(dur_s))
        seek_v = tk.DoubleVar(value=max(0.0, cur_drop - 3.0) if cur_drop > 3.0 else 0.0)
        ttk.Label(srow, textvariable=pos_v, font=("Consolas", 9), width=6).grid(row=0, column=0, padx=(0, 6))
        sc = ttk.Scale(srow, from_=0.0, to=max(1.0, dur_s), variable=seek_v)
        sc.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        ttk.Label(srow, textvariable=dur_v, font=("Consolas", 9), width=6).grid(row=0, column=2)

        # Transport + Volume
        trow = ttk.Frame(frm)
        trow.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        play_btn = ttk.Button(trow, text="▶ Play", width=9)

        def _sync() -> None:
            if not dwin.winfo_exists():
                return
            pos = player.current_position()
            if not st_d["dragging"]:
                seek_v.set(min(max(1.0, dur_s), pos))
                pos_v.set(cpy.format_yt_timestamp(pos))
            play_btn.configure(text="⏸ Pause" if player.playing else "▶ Play")

        def _tick() -> None:
            if st_d.get("tick"):
                try:
                    dwin.after_cancel(st_d["tick"])
                except Exception:
                    pass
                st_d["tick"] = None
            if dwin.winfo_exists() and player.playing:
                _sync()
                st_d["tick"] = dwin.after(150, _tick)
            elif dwin.winfo_exists():
                _sync()

        def _play_at(sec: float | None) -> None:
            player.volume_pct = mm.set_preview_volume_pct(vol_v.get())
            def _bg():
                try:
                    player.play(start_sec=sec)
                    self.root.after(0, _tick)
                except Exception:
                    self.root.after(0, _sync)
            threading.Thread(target=_bg, daemon=True).start()

        def _toggle() -> None:
            if player.playing:
                player.pause()
                _sync()
            else:
                _play_at(float(seek_v.get()))

        def _skip(delta: float) -> None:
            tgt = max(0.0, min(dur_s - 0.5, player.current_position() + delta))
            if player.playing:
                _play_at(tgt)
            else:
                player.seek(tgt)
                seek_v.set(tgt)
                pos_v.set(cpy.format_yt_timestamp(tgt))

        play_btn.configure(command=_toggle)
        ttk.Button(trow, text="⏮ -5s", width=7, command=lambda: _skip(-5.0)).pack(side="left", padx=(0, 3))
        play_btn.pack(side="left", padx=(0, 3))
        ttk.Button(trow, text="■ Stop", width=7, command=lambda: (player.stop(), _sync())).pack(side="left", padx=(0, 3))
        ttk.Button(trow, text="+5s ⏭", width=7, command=lambda: _skip(5.0)).pack(side="left", padx=(0, 6))
        ttk.Button(trow, text="⚡ Preview Drop", command=lambda: _play_at(max(0.0, st_d["drop_sec"] - 2.0))).pack(side="left", padx=(0, 12))

        ttk.Label(trow, text="Vol:").pack(side="left", padx=(0, 3))
        vol_v = tk.DoubleVar(value=mm.get_preview_volume_pct())
        vsc = ttk.Scale(trow, from_=0.0, to=100.0, length=120, variable=vol_v)
        vsc.pack(side="left")
        vsc.bind("<ButtonRelease-1>", lambda _e: (mm.set_preview_volume_pct(vol_v.get()), _play_at(player.current_position()) if player.playing else None))

        sc.bind("<ButtonPress-1>", lambda _e: st_d.__setitem__("dragging", True))
        sc.configure(command=lambda _v=None: pos_v.set(cpy.format_yt_timestamp(float(seek_v.get()))) if st_d["dragging"] else None)

        def _on_rel(_e=None) -> None:
            st_d["dragging"] = False
            tgt = float(seek_v.get())
            if player.playing:
                _play_at(tgt)
            else:
                player.seek(tgt)
                pos_v.set(cpy.format_yt_timestamp(tgt))

        sc.bind("<ButtonRelease-1>", _on_rel)

        # Pick / Manual Save row
        brow = ttk.Frame(frm)
        brow.grid(row=4, column=0, sticky="ew")
        manual_v = tk.StringVar(value=cpy.format_yt_timestamp(cur_drop))

        def _save_drop(val_sec: float | None) -> None:
            saved = mm.set_custom_drop(track_path, val_sec)
            eff, is_c = mm.effective_drop_sec(track_path, tr if isinstance(tr, dict) else None)
            st_d["drop_sec"] = eff
            st_d["is_custom"] = is_c
            player.drop_sec = eff
            manual_v.set(cpy.format_yt_timestamp(eff))
            drop_info_var.set(
                f"Saved Custom Drop: ★{cpy.format_yt_timestamp(eff)}! (Synced to Suggest Music, Copyright Test & Flashback.)"
                if is_c else
                f"Reset to Auto-detected Drop: {cpy.format_yt_timestamp(eff)}."
            )
            if on_saved:
                try:
                    on_saved(saved)
                except Exception:
                    pass

        def _set_here() -> None:
            pos = player.current_position() if player.playing else float(seek_v.get())
            _save_drop(pos)

        def _save_manual() -> None:
            parsed = mm.parse_time_to_sec(manual_v.get())
            if parsed is None:
                messagebox.showinfo(APP_NAME, "Enter a timestamp like 1:24 or 84.5.", parent=dwin)
                return
            _save_drop(min(dur_s, parsed))

        ttk.Button(brow, text="⚡ Set Drop = Here", command=_set_here).pack(side="left", padx=(0, 8))
        ttk.Label(brow, text="or mm:ss:").pack(side="left", padx=(0, 4))
        ttk.Entry(brow, textvariable=manual_v, width=9).pack(side="left", padx=(0, 4))
        ttk.Button(brow, text="Save", command=_save_manual).pack(side="left", padx=(0, 8))
        ttk.Button(brow, text="Reset Auto Drop", command=lambda: _save_drop(None)).pack(side="left")
        ttk.Button(brow, text="Close", command=_close).pack(side="right")

        player.seek(float(seek_v.get()))
        pos_v.set(cpy.format_yt_timestamp(float(seek_v.get())))
        add_button_tips(dwin)

    def _open_copyright_test_dialog(self, *, source: str = "queue", on_status_change=None) -> None:
        """Native Copyright Test Video Maker & Sorted Music Library Browser (integrated with MEZTKING/copyright-test-video)."""
        import webbrowser
        from . import copyright_test as cpy, fbpanel, masterplan as mp_mod, music_match as mm

        if source == "flashback" and not cpy.get_queue():
            fb_songs = []
            for r in self.fb_panel_rows:
                doc = fbpanel.read_panel(r["flashback"], r["uuid"])
                for s in (doc.get("songs") or []) + ([doc.get("music")] if isinstance(doc.get("music"), dict) else []):
                    fp = (s or {}).get("file") if isinstance(s, dict) else ""
                    if fp and os.path.isfile(fp):
                        fb_songs.append(fp)
            if fb_songs:
                cpy.add_to_queue(fb_songs)
        elif source == "montage" and self.mon_current and not cpy.get_queue():
            m_songs = [s.get("file") for s in (self.mon_current.get("songs") or []) if isinstance(s, dict) and s.get("file") and os.path.isfile(s["file"])]
            if m_songs:
                cpy.add_to_queue(m_songs)
        elif source == "masterplan" and getattr(self, "mp_current", None):
            p_songs = mp_mod.collect_plan_songs(self.mp_current)
            if p_songs:
                cpy.add_to_queue(p_songs)

        win = tk.Toplevel(self.root)
        win.title("Copyright Test Video Maker — Music Library & YouTube Content ID Checker")
        win.transient(self.root)
        win.geometry("1240x760")
        win.minsize(980, 600)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        def _on_close() -> None:
            try:
                if q_state.get("tick_job"):
                    win.after_cancel(q_state["tick_job"])
                    q_state["tick_job"] = None
            except Exception:
                pass
            try:
                player.stop()
            except Exception:
                try:
                    mm.stop_preview()
                except Exception:
                    pass
            if win.winfo_exists():
                win.destroy()

        win.protocol("WM_DELETE_WINDOW", _on_close)

        outer = ttk.Frame(win, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        ttk.Label(
            outer,
            text="All your music is sorted & ready to click on the left — double-click any song (or click '+ Add to Queue' / '+ Batch Untested (<14m)') "
                 "to load it into your YouTube Private Content ID test video, then mark verdicts Safe / Claimed / Blocked here.",
            wraplength=1180,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        pane = ttk.PanedWindow(outer, orient="horizontal")
        pane.grid(row=1, column=0, sticky="nsew", pady=(0, 6))

        # ── LEFT PANE: Sorted & Searchable Music Library (ready to click!) ──
        lib_box = ttk.LabelFrame(pane, text="Music Library — Sorted & Ready to Click (Double-click to add)", padding=6)
        lib_box.columnconfigure(0, weight=1)
        lib_box.rowconfigure(2, weight=1)
        pane.add(lib_box, weight=3)

        lflt = ttk.Frame(lib_box)
        lflt.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        ttk.Label(lflt, text="Search:").pack(side="left", padx=(0, 4))
        lib_q_var = tk.StringVar()
        ttk.Entry(lflt, textvariable=lib_q_var, width=22).pack(side="left", padx=(0, 6), fill="x", expand=True)
        lib_cat_var = tk.StringVar(value="All categories")
        lib_cat_cb = ttk.Combobox(lflt, textvariable=lib_cat_var, state="readonly", width=15)
        lib_cat_cb.pack(side="left", padx=(0, 4))
        lib_vibe_var = tk.StringVar(value="All vibes")
        lib_vibe_cb = ttk.Combobox(
            lflt, textvariable=lib_vibe_var, state="readonly", width=12,
            values=["All vibes"] + [v["id"].title() for v in mm.VIBES],
        )
        lib_vibe_cb.pack(side="left", padx=(0, 4))

        lflt2 = ttk.Frame(lib_box)
        lflt2.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        ttk.Label(lflt2, text="Verdict:").pack(side="left", padx=(0, 4))
        lib_st_var = tk.StringVar(value="All statuses")
        lib_st_cb = ttk.Combobox(
            lflt2, textvariable=lib_st_var, state="readonly", width=16,
            values=["All statuses", "Untested only", "✅ Safe", "⚠ Claimed", "🌍 Region-Blocked", "🚫 Blocked", "🙈 Ignored"],
        )
        lib_st_cb.pack(side="left", padx=(0, 8))
        ttk.Label(lflt2, text="Sort:").pack(side="left", padx=(0, 4))
        _SORT_MODES = [
            ("Category → Title", "cat_title"),
            ("Title A–Z", "title"),
            ("Artist A–Z", "artist"),
            ("Folder A–Z", "folder"),
            ("Vibe", "vibe"),
            ("Verdict (Untested first)", "verdict"),
            ("Length", "duration"),
            ("BPM", "bpm"),
        ]
        lib_sort_var = tk.StringVar(value=_SORT_MODES[0][0])
        lib_sort_cb = ttk.Combobox(
            lflt2, textvariable=lib_sort_var, state="readonly", width=22,
            values=[lbl for lbl, _ in _SORT_MODES],
        )
        lib_sort_cb.pack(side="left", padx=(0, 6))
        lib_cnt_var = tk.StringVar(value="")
        ttk.Label(lflt2, textvariable=lib_cnt_var, foreground=pal.get("muted", "#5b687c")).pack(side="right")

        ltwrap = ttk.Frame(lib_box)
        ltwrap.grid(row=2, column=0, sticky="nsew", pady=(0, 5))
        ltwrap.columnconfigure(0, weight=1)
        ltwrap.rowconfigure(0, weight=1)
        lib_tree = ttk.Treeview(
            ltwrap,
            columns=("title", "cat", "vibe", "dur", "status", "q"),
            show="headings", height=16, selectmode="extended",
        )
        _LIB_COL_SORT = {"title": "title", "cat": "cat_title", "vibe": "vibe", "dur": "duration", "status": "verdict"}
        for cid, hd, w, anc, st in (
            ("title", "Song Title / Artist", 230, "w", True),
            ("cat", "Category / Folder", 125, "w", False),
            ("vibe", "Vibe", 72, "center", False),
            ("dur", "Len", 48, "e", False),
            ("status", "YouTube", 95, "center", False),
            ("q", "In Q", 36, "center", False),
        ):
            if cid in _LIB_COL_SORT:
                lib_tree.heading(cid, text=hd, command=lambda c=cid: _sort_lib_col(c))
            else:
                lib_tree.heading(cid, text=hd)
            lib_tree.column(cid, width=w, anchor=anc, stretch=st)
        lib_tree.grid(row=0, column=0, sticky="nsew")
        lsb = ttk.Scrollbar(ltwrap, orient="vertical", command=lib_tree.yview)
        lsb.grid(row=0, column=1, sticky="ns")
        lib_tree.configure(yscrollcommand=lsb.set)

        lbtns = ttk.Frame(lib_box)
        lbtns.grid(row=3, column=0, sticky="ew")
        ttk.Button(lbtns, text="+ Add to Queue", command=lambda: _add_lib_sel()).pack(side="left", padx=(0, 4))
        ttk.Button(lbtns, text="⚡ Smart Batch Test…", command=lambda: _open_smart_batch()).pack(side="left", padx=(0, 4))
        ttk.Button(
            lbtns, text="🌐 Pull Playlist…",
            command=lambda: self._open_playlist_import_dialog(
                parent=win,
                target_vibe="auto",
                on_imported=lambda _res: (q_state.__setitem__("index", mm.load_index()), _refresh_cats(), _refresh_all()),
            ),
        ).pack(side="left", padx=(0, 4))
        ttk.Button(
            lbtns, text="📁 Folders & Organize…",
            command=lambda: self._open_music_folders_organize_dialog(
                parent=win,
                on_changed=lambda: (q_state.__setitem__("index", mm.load_index()), _refresh_cats(), _refresh_all()),
            ),
        ).pack(side="left", padx=(0, 4))
        ttk.Button(lbtns, text="+ Batch Untested (<14m)", command=lambda: _add_untested_batch()).pack(side="left", padx=(0, 4))
        ttk.Button(lbtns, text="Browse Files…", command=lambda: _add_files()).pack(side="left", padx=(0, 4))
        ttk.Button(lbtns, text="Rescan Library", command=lambda: _rescan_lib()).pack(side="right")

        # ── RIGHT PANE: Test Queue, Verdict Controls, Video Builder & Tracklist ──
        q_box = ttk.LabelFrame(pane, text="YouTube Test Video Queue & Tracklist", padding=6)
        q_box.columnconfigure(0, weight=1)
        q_box.rowconfigure(1, weight=1)
        pane.add(q_box, weight=2)

        top_btns = ttk.Frame(q_box)
        top_btns.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        ttk.Button(top_btns, text="+ From Flashback", command=lambda: _load_from_fb()).pack(side="left", padx=(0, 3))
        ttk.Button(top_btns, text="+ From Master Plan", command=lambda: _load_from_mp()).pack(side="left", padx=(0, 3))
        ttk.Button(top_btns, text="+ From Montage", command=lambda: _load_from_mon()).pack(side="left", padx=(0, 6))
        ttk.Button(top_btns, text="▲", width=3, command=lambda: _move_q(-1)).pack(side="left", padx=(0, 2))
        ttk.Button(top_btns, text="▼", width=3, command=lambda: _move_q(1)).pack(side="left", padx=(0, 4))
        ttk.Button(top_btns, text="Remove Selected", command=lambda: _remove_sel()).pack(side="left", padx=(0, 3))
        ttk.Button(top_btns, text="Clear Queue", command=lambda: (cpy.clear_queue(), _refresh_all())).pack(side="left")

        twrap = ttk.Frame(q_box)
        twrap.grid(row=1, column=0, sticky="nsew", pady=(0, 5))
        twrap.columnconfigure(0, weight=1)
        twrap.rowconfigure(0, weight=1)
        tree = ttk.Treeview(twrap, columns=("num", "ts", "title", "dur", "status"), show="headings", height=9, selectmode="extended")
        for cid, hd, w, anc, st in (
            ("num", "#", 30, "center", False),
            ("ts", "Starts @", 62, "center", False),
            ("title", "Queued Song", 200, "w", True),
            ("dur", "Clip Len", 56, "e", False),
            ("status", "YouTube Verdict", 102, "center", False),
        ):
            tree.heading(cid, text=hd)
            tree.column(cid, width=w, anchor=anc, stretch=st)
        tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(twrap, orient="vertical", command=tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=sb.set)

        # Verdict buttons (work on Queue OR Library selection!)
        vrow = ttk.Frame(q_box)
        vrow.grid(row=2, column=0, sticky="ew", pady=(0, 5))
        ttk.Label(vrow, text="Mark:").pack(side="left", padx=(0, 4))
        ttk.Button(vrow, text="✅ Mark Safe", command=lambda: _mark("safe")).pack(side="left", padx=(0, 3))
        ttk.Button(vrow, text="⚠ Claimed", command=lambda: _mark("claimed")).pack(side="left", padx=(0, 3))
        ttk.Button(vrow, text="🌍 Region-Blocked", command=lambda: _mark("region_blocked")).pack(side="left", padx=(0, 3))
        ttk.Button(vrow, text="🚫 Blocked", command=lambda: _mark("blocked")).pack(side="left", padx=(0, 3))
        ttk.Button(vrow, text="Clear Verdict", command=lambda: _mark("")).pack(side="left", padx=(0, 6))
        ttk.Button(vrow, text="✅ Mark Untested Safe", command=lambda: _mark_rest_safe()).pack(side="right")

        total_var = tk.StringVar(value="")
        ttk.Label(q_box, textvariable=total_var, font=("Segoe UI", 9, "bold")).grid(row=3, column=0, sticky="w", pady=(0, 5))

        # Build options
        opt = ttk.LabelFrame(q_box, text="Build Copyright Test Video (.mp4)", padding=6)
        opt.grid(row=4, column=0, sticky="ew", pady=(0, 5))
        opt.columnconfigure(0, weight=1)
        clip_mode_var = tk.StringVar(value="Full songs (exact Content ID check)")
        clip_cb = ttk.Combobox(
            opt, textvariable=clip_mode_var, state="readonly", width=32,
            values=["Full songs (exact Content ID check)", "First 90s per song (compact)", "First 60s per song (fast batch)"],
        )
        clip_cb.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(opt, text="🎬 Build Test Video (.mp4)", command=lambda: _build_video()).grid(row=0, column=1)

        # Result tracklist box
        tl_box = ttk.LabelFrame(q_box, text="Timestamped Tracklist (compare against YouTube Studio Checks)", padding=5)
        tl_box.grid(row=5, column=0, sticky="ew")
        tl_box.columnconfigure(0, weight=1)
        tl_txt = tk.Text(tl_box, height=5, wrap="none", font=("Consolas", 9),
                         bg=pal.get("field", "#ffffff"), fg=pal.get("fg", "#1f2328"))
        tl_txt.grid(row=0, column=0, sticky="ew")

        # ── AUDIO PLAYER BAR (Full-Track Scrubbable Timeline + Transport + Smooth Perceptual dB Volume) ──
        player = mm.AudioPlayer()
        p_box = ttk.LabelFrame(outer, text="Music Player (Scrub anywhere · Right-click any song for Ignore / Add / Delete)", padding=(8, 5))
        p_box.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        p_box.columnconfigure(0, weight=1)

        p_top = ttk.Frame(p_box)
        p_top.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        ttk.Button(p_top, text="⏮ -10s", width=7, command=lambda: _player_skip(-10.0)).pack(side="left", padx=(0, 3))
        play_btn = ttk.Button(p_top, text="▶ Play", width=9, command=lambda: _player_toggle())
        play_btn.pack(side="left", padx=(0, 3))
        ttk.Button(p_top, text="■ Stop", width=7, command=lambda: _player_stop()).pack(side="left", padx=(0, 3))
        ttk.Button(p_top, text="+10s ⏭", width=7, command=lambda: _player_skip(10.0)).pack(side="left", padx=(0, 3))
        ttk.Button(p_top, text="⚡ Drop", width=7, command=lambda: _player_jump_drop()).pack(side="left", padx=(0, 3))
        ttk.Button(p_top, text="⚡ Set Drop = Here", command=lambda: _player_set_drop_here()).pack(side="left", padx=(0, 10))
        now_lbl_var = tk.StringVar(value="Select a song and press ▶ Play (or Space) — drag the slider below to scrub anywhere.")
        ttk.Label(p_top, textvariable=now_lbl_var, font=("Segoe UI", 9, "bold")).pack(side="left", fill="x", expand=True, padx=(0, 10))

        ttk.Label(p_top, text="Vol:").pack(side="left", padx=(0, 4))
        cpy_vol_var = tk.DoubleVar(value=mm.get_preview_volume_pct())
        cpy_vol_lbl_var = tk.StringVar(value="")

        def _fmt_cvol(pct_v: float) -> str:
            g, db = mm.preview_volume_gain(pct_v)
            return "Muted" if g <= 0.0 else f"{pct_v:.0f}% ({db:.0f} dB)"

        cpy_vol_lbl_var.set(_fmt_cvol(cpy_vol_var.get()))
        cpy_vol_scale = ttk.Scale(p_top, from_=0.0, to=100.0, length=180, variable=cpy_vol_var,
                                  command=lambda _v=None: cpy_vol_lbl_var.set(_fmt_cvol(float(cpy_vol_var.get()))))
        cpy_vol_scale.pack(side="left", padx=(0, 5))
        ttk.Label(p_top, textvariable=cpy_vol_lbl_var, width=13).pack(side="left")

        p_seek_row = ttk.Frame(p_box)
        p_seek_row.grid(row=1, column=0, sticky="ew")
        p_seek_row.columnconfigure(1, weight=1)
        pos_lbl_var = tk.StringVar(value="00:00")
        dur_lbl_var = tk.StringVar(value="00:00")
        seek_var = tk.DoubleVar(value=0.0)
        ttk.Label(p_seek_row, textvariable=pos_lbl_var, font=("Consolas", 9), width=6).grid(row=0, column=0, sticky="w", padx=(0, 6))
        seek_scale = ttk.Scale(p_seek_row, from_=0.0, to=180.0, variable=seek_var)
        seek_scale.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        ttk.Label(p_seek_row, textvariable=dur_lbl_var, font=("Consolas", 9), width=6).grid(row=0, column=2, sticky="e")

        foot = ttk.Frame(outer)
        foot.grid(row=3, column=0, sticky="ew")
        ttk.Button(foot, text="Copy Tracklist", command=lambda: _copy_tl()).pack(side="left", padx=(0, 5))
        ttk.Button(foot, text="Open YouTube Studio", command=lambda: webbrowser.open(cpy.YOUTUBE_UPLOAD_URL)).pack(side="left", padx=(0, 5))
        ttk.Button(
            foot, text="📥 Import YT Claims…",
            command=lambda: self._open_import_claims_dialog(
                parent=win,
                on_applied=lambda _cnt: (_refresh_all(), on_status_change() if on_status_change else None),
            ),
        ).pack(side="left", padx=(0, 5))
        ttk.Button(foot, text="Open Web Tool", command=lambda: webbrowser.open(cpy.WEB_TOOL_URL)).pack(side="left", padx=(0, 10))
        status_var = tk.StringVar(value="")
        ttk.Label(foot, textvariable=status_var, foreground=pal.get("muted", "#5b687c")).pack(side="left", fill="x", expand=True)
        cpy_cancel_btn = ttk.Button(foot, text="⏹ Cancel", state="disabled", command=lambda: (self._cancel_job(), status_var.set("Cancelling…")))
        cpy_cancel_btn.pack(side="right", padx=(6, 6))
        ttk.Button(foot, text="Close", command=_on_close).pack(side="right")

        q_state = {
            "paths": [],
            "durs": {},
            "index": mm.load_index(),
            "lib_rows": [],
            "lib_rev": False,
            "last_focus": "lib",
            "dragging_seek": False,
            "tick_job": None,
        }

        def _cap_sec() -> float | None:
            v = clip_mode_var.get()
            if "60s" in v:
                return 60.0
            if "90s" in v:
                return 90.0
            return None

        def _refresh_cats() -> None:
            cats = sorted({
                str(t.get("category") or os.path.basename(os.path.dirname(t.get("path") or "")) or "Other").strip()
                for t in (q_state["index"].get("tracks") or {}).values()
                if t.get("path")
            }, key=str.lower)
            lib_cat_cb.configure(values=["All categories", *cats])

        def _sort_key_from_combo() -> str:
            lbl = lib_sort_var.get()
            for l, k in _SORT_MODES:
                if l == lbl:
                    return k
            return "cat_title"

        def _sort_lib_col(cid: str) -> None:
            sk = _LIB_COL_SORT.get(cid, "cat_title")
            if _sort_key_from_combo() == sk:
                q_state["lib_rev"] = not q_state["lib_rev"]
            else:
                q_state["lib_rev"] = False
                for l, k in _SORT_MODES:
                    if k == sk:
                        lib_sort_var.set(l)
                        break
            _refresh_lib()

        def _refresh_lib(*_a) -> None:
            st_map = {
                "All statuses": "all",
                "Untested only": "untested",
                "✅ Safe": cpy.STATUS_SAFE,
                "⚠ Claimed": cpy.STATUS_CLAIMED,
                "🌍 Region-Blocked": cpy.STATUS_REGION_BLOCKED,
                "🚫 Blocked": cpy.STATUS_BLOCKED,
                "🙈 Ignored": "ignored",
            }
            v_val = lib_vibe_var.get()
            rows = cpy.list_library_tracks(
                music_index=q_state["index"],
                query=lib_q_var.get(),
                category="" if lib_cat_var.get() == "All categories" else lib_cat_var.get(),
                vibe="" if v_val == "All vibes" else v_val.lower(),
                status_filter=st_map.get(lib_st_var.get(), "all"),
                sort_by=_sort_key_from_combo(),
                reverse=q_state["lib_rev"],
            )
            q_state["lib_rows"] = rows
            lib_tree.delete(*lib_tree.get_children())
            for i, r in enumerate(rows):
                disp_title = f"{r['title']} — {r['artist']}" if r["artist"] else r["title"]
                cat_f = f"{r['category']} / {r['folder']}" if (r["folder"] and r["folder"].lower() != r["category"].lower()) else (r["category"] or r["folder"])
                dur_s = cpy.format_yt_timestamp(r["duration_sec"]) if r["duration_sec"] > 0 else "—"
                lib_tree.insert("", "end", iid=str(i), values=(
                    disp_title, cat_f, (r["top_vibe"] or "—").title(), dur_s, r["status_label"], "✓" if r["in_queue"] else "",
                ))
            tot_idx = len((q_state["index"].get("tracks") or {}))
            lib_cnt_var.set(f"{len(rows)} / {tot_idx or len(rows)} songs")

        def _refresh_queue(*_a) -> None:
            paths = cpy.get_queue()
            q_state["paths"] = paths
            db = cpy.load_db()
            cap = _cap_sec()
            # Pre-seed durations from music_index so refreshing the queue is instant
            for tr in (q_state["index"].get("tracks") or {}).values():
                tp = tr.get("path")
                td = float(tr.get("duration_sec") or 0.0)
                if tp and td > 0:
                    q_state["durs"].setdefault(os.path.abspath(tp), td)
            tree.delete(*tree.get_children())
            cursor = 0.0
            tl_lines = []
            for idx_i, p in enumerate(paths):
                ap = os.path.abspath(p)
                if ap not in q_state["durs"]:
                    q_state["durs"][ap] = cpy.probe_duration_sec(ap) or 180.0
                d_full = q_state["durs"][ap]
                d_play = min(d_full, cap) if cap else d_full
                ts_s = cpy.format_yt_timestamp(cursor)
                st_info = cpy.get_status(ap, db)
                title = cpy.clean_song_title(ap)
                folder = os.path.basename(os.path.dirname(ap))
                tree.insert("", "end", iid=str(idx_i), values=(
                    f"{idx_i + 1}", ts_s, title, cpy.format_yt_timestamp(d_play), st_info["label"],
                ))
                tl_lines.append(f"{ts_s}  {title}  ({folder})")
                cursor += d_play + (1.0 if idx_i < len(paths) - 1 else 0.0)
            warn = "  ⚠ Over 15 min (needs verified YouTube account)" if cursor > 15 * 60 else ""
            total_var.set(f"Queue: {len(paths)} song{'s' if len(paths) != 1 else ''} · Total: {cpy.format_yt_timestamp(cursor)}{warn}")
            tl_txt.delete("1.0", "end")
            tl_txt.insert("1.0", "\n".join(tl_lines))

        def _refresh_all(*_a) -> None:
            _refresh_queue()
            _refresh_lib()

        def _selected_lib_paths() -> list[str]:
            return [
                q_state["lib_rows"][int(i)]["path"]
                for i in lib_tree.selection()
                if str(i).isdigit() and int(i) < len(q_state["lib_rows"])
            ]

        def _selected_q_paths() -> list[str]:
            return [
                q_state["paths"][int(i)]
                for i in tree.selection()
                if str(i).isdigit() and int(i) < len(q_state["paths"])
            ]

        def _add_lib_sel(_e=None) -> None:
            sels = _selected_lib_paths()
            if not sels:
                status_var.set("Click one or more songs in the Music Library first.")
                return
            cpy.add_to_queue(sels)
            _refresh_all()
            status_var.set(f"Added {len(sels)} song(s) to the Copyright Test queue.")

        def _add_untested_batch() -> None:
            cap = _cap_sec()
            picked = cpy.pick_untested_batch(q_state["lib_rows"], max_total_sec=14.0 * 60.0, cap_sec=cap)
            if not picked:
                messagebox.showinfo(APP_NAME, "No remaining untested songs in the current library view.", parent=win)
                return
            cpy.add_to_queue(picked)
            _refresh_all()
            status_var.set(f"Queued {len(picked)} untested song(s) fitting neatly under 14 minutes!")

        def _track_meta(path: str) -> tuple[str, float, float]:
            ap = os.path.abspath(path)
            nk = os.path.normcase(ap)
            tr = (q_state["index"].get("tracks") or {}).get(nk)
            drop, _is_c = mm.effective_drop_sec(ap, tr if isinstance(tr, dict) else None)
            if isinstance(tr, dict):
                title = str(tr.get("title") or cpy.clean_song_title(ap))
                dur = float(tr.get("duration_sec") or 0.0) or float(q_state["durs"].get(ap) or 0.0)
                return title, dur, drop
            return cpy.clean_song_title(ap), float(q_state["durs"].get(ap) or 0.0), drop

        def _active_selected_path() -> str:
            sels = _selected_q_paths() if q_state["last_focus"] == "q" else _selected_lib_paths()
            if not sels:
                sels = _selected_lib_paths() or _selected_q_paths()
            return sels[0] if sels else ""

        def _sync_player_ui() -> None:
            if not win.winfo_exists():
                return
            pos = player.current_position()
            dur = max(1.0, float(player.duration_sec or 1.0))
            if not q_state["dragging_seek"]:
                seek_scale.configure(to=dur)
                seek_var.set(min(dur, pos))
                pos_lbl_var.set(cpy.format_yt_timestamp(pos))
            dur_lbl_var.set(cpy.format_yt_timestamp(player.duration_sec or 0.0))
            play_btn.configure(text="⏸ Pause" if player.playing else "▶ Play")

        def _schedule_tick() -> None:
            if q_state.get("tick_job"):
                try:
                    win.after_cancel(q_state["tick_job"])
                except Exception:
                    pass
                q_state["tick_job"] = None
            if win.winfo_exists() and player.playing:
                _sync_player_ui()
                q_state["tick_job"] = win.after(200, _schedule_tick)
            elif win.winfo_exists():
                _sync_player_ui()

        def _play_path(path: str, *, start_sec: float | None = 0.0) -> None:
            if not path or not os.path.isfile(path):
                status_var.set("Select a song first to play it.")
                return
            title, dur, drop = _track_meta(path)
            player.load(path, title=title, duration_sec=dur, drop_sec=drop)
            pvol = mm.set_preview_volume_pct(cpy_vol_var.get())
            player.volume_pct = pvol
            now_lbl_var.set(f"Loading: {player.title[:48]}…")

            def _bg():
                try:
                    pos = player.play(start_sec=start_sec)
                    def _ok():
                        if win.winfo_exists():
                            now_lbl_var.set(f"♪ {player.title[:54]}")
                            status_var.set(f"Playing '{player.title[:36]}' @ {cpy.format_yt_timestamp(pos)} ({_fmt_cvol(pvol)})")
                            _schedule_tick()
                    self.root.after(0, _ok)
                except Exception as exc:
                    def _err(e=str(exc)):
                        if win.winfo_exists():
                            now_lbl_var.set("Playback error")
                            status_var.set(f"Preview error: {e}")
                            _sync_player_ui()
                    self.root.after(0, _err)

            threading.Thread(target=_bg, daemon=True).start()

        def _player_toggle(_e=None) -> None:
            sel_p = _active_selected_path()
            if player.playing:
                if sel_p and os.path.abspath(sel_p) != player.track_path:
                    _play_path(sel_p, start_sec=0.0)
                else:
                    pos = player.pause()
                    _sync_player_ui()
                    status_var.set(f"Paused '{player.title[:36]}' @ {cpy.format_yt_timestamp(pos)}")
                return
            if sel_p and os.path.abspath(sel_p) != player.track_path:
                _play_path(sel_p, start_sec=0.0)
            elif player.track_path and os.path.isfile(player.track_path):
                _play_path(player.track_path, start_sec=None)
            elif sel_p:
                _play_path(sel_p, start_sec=0.0)
            else:
                status_var.set("Click any song in the Library or Queue first.")

        def _player_stop() -> None:
            player.stop()
            _sync_player_ui()
            status_var.set("Stopped.")

        def _player_skip(delta: float) -> None:
            if not player.track_path:
                sel_p = _active_selected_path()
                if not sel_p:
                    return
                title, dur, drop = _track_meta(sel_p)
                player.load(sel_p, title=title, duration_sec=dur, drop_sec=drop)
            target = max(0.0, min(max(0.0, (player.duration_sec or 0.0) - 0.5), player.current_position() + delta))
            if player.playing:
                _play_path(player.track_path, start_sec=target)
            else:
                player.seek(target)
                _sync_player_ui()

        def _player_jump_drop() -> None:
            sel_p = _active_selected_path() or player.track_path
            if not sel_p:
                status_var.set("Select a song first to jump to its drop.")
                return
            title, dur, drop = _track_meta(sel_p)
            start_d = max(0.0, drop - 2.0) if drop > 2.0 else max(0.0, (dur or 60.0) * 0.35)
            _play_path(sel_p, start_sec=start_d)

        def _player_set_drop_here() -> None:
            target_p = player.track_path or _active_selected_path()
            if not target_p or not os.path.isfile(target_p):
                status_var.set("Load or play a song first, scrub to the beat drop, then click '⚡ Set Drop = Here'.")
                return
            pos = player.current_position() if player.track_path else float(seek_var.get() or 0.0)
            saved = mm.set_custom_drop(target_p, pos)
            player.drop_sec = saved or 0.0
            status_var.set(f"Saved custom Drop @ ★{cpy.format_yt_timestamp(saved or 0.0)} for '{cpy.clean_song_title(target_p)[:34]}'!")

        def _on_seek_press(_e=None) -> None:
            q_state["dragging_seek"] = True

        def _on_seek_drag(_v=None) -> None:
            if q_state["dragging_seek"]:
                pos_lbl_var.set(cpy.format_yt_timestamp(float(seek_var.get())))

        def _on_seek_release(_e=None) -> None:
            q_state["dragging_seek"] = False
            target = float(seek_var.get())
            if not player.track_path:
                sel_p = _active_selected_path()
                if not sel_p:
                    return
                title, dur, drop = _track_meta(sel_p)
                player.load(sel_p, title=title, duration_sec=dur, drop_sec=drop)
            if player.playing:
                _play_path(player.track_path, start_sec=target)
            else:
                player.seek(target)
                _sync_player_ui()

        def _on_cpy_vol_release(_e=None) -> None:
            p = mm.set_preview_volume_pct(cpy_vol_var.get())
            cpy_vol_lbl_var.set(_fmt_cvol(p))
            player.volume_pct = p
            if player.playing and player.track_path:
                cur_pos = player.current_position()
                _play_path(player.track_path, start_sec=cur_pos)

        seek_scale.configure(command=_on_seek_drag)
        seek_scale.bind("<ButtonPress-1>", _on_seek_press)
        seek_scale.bind("<ButtonRelease-1>", _on_seek_release)
        cpy_vol_scale.bind("<ButtonRelease-1>", _on_cpy_vol_release)

        def _ignore_paths(paths_in: list[str], ignore_flag: bool = True) -> None:
            if not paths_in:
                return
            cpy.set_ignored(paths_in, ignored=ignore_flag)
            _refresh_all()
            verb = "Ignored (hidden from library)" if ignore_flag else "Restored to library"
            status_var.set(f"{verb}: {len(paths_in)} song(s). Use Verdict -> '🙈 Ignored' to view/restore anytime.")

        def _delete_paths(paths_in: list[str]) -> None:
            if not paths_in:
                return
            preview_names = "\n".join(f"• {os.path.basename(p)}" for p in paths_in[:8])
            if len(paths_in) > 8:
                preview_names += f"\n…and {len(paths_in) - 8} more"
            if not messagebox.askyesno(
                APP_NAME,
                f"Move {len(paths_in)} audio file(s) to the Windows Recycle Bin?\n\n"
                f"{preview_names}\n\n"
                "(You can restore deleted files from your Recycle Bin if needed; use 'Ignore' instead if you only want to hide them inside MCSM.)",
                parent=win,
            ):
                return
            deleted_n = 0
            errs: list[str] = []
            for p in paths_in:
                if player.track_path and os.path.normcase(os.path.abspath(p)) == os.path.normcase(player.track_path):
                    _player_stop()
                try:
                    cpy.delete_music_file(p)
                    deleted_n += 1
                except Exception as exc:
                    errs.append(f"{os.path.basename(p)}: {exc}")
            q_state["index"] = mm.load_index()
            _refresh_cats()
            _refresh_all()
            if errs:
                messagebox.showwarning(APP_NAME, "Some files could not be moved to Recycle Bin:\n" + "\n".join(errs[:5]), parent=win)
            if deleted_n:
                status_var.set(f"Moved {deleted_n} song file(s) to Recycle Bin.")

        def _show_context_menu(ev, which: str) -> None:
            tv = lib_tree if which == "lib" else tree
            iid = tv.identify_row(ev.y)
            if iid and iid not in tv.selection():
                tv.selection_set(iid)
            q_state["last_focus"] = which
            sels = _selected_lib_paths() if which == "lib" else _selected_q_paths()
            if not sels:
                return
            first = sels[0]
            cdb = cpy.load_db()
            q_set = {os.path.normcase(os.path.abspath(x)) for x in (cdb.get("queue") or [])}
            in_q = os.path.normcase(os.path.abspath(first)) in q_set
            is_ign = cpy.is_ignored(first, cdb)
            menu = tk.Menu(win, tearoff=0)
            menu.add_command(label="▶ Play from Start", command=lambda: _play_path(first, start_sec=0.0))
            menu.add_command(label="⚡ Play from Drop", command=lambda: _player_jump_drop())
            menu.add_command(
                label="⚡ Pick / Set Custom Drop…",
                command=lambda p=first: (
                    _player_stop(),
                    self._open_pick_drop_dialog(
                        p, parent=win,
                        on_saved=lambda d_val: status_var.set(
                            f"Saved custom Drop @ ★{cpy.format_yt_timestamp(d_val)}!" if d_val is not None else "Reset to auto-detected drop."
                        ),
                    ),
                ),
            )
            menu.add_separator()
            if which == "lib":
                if in_q:
                    menu.add_command(label="➖ Remove from Test Queue", command=lambda: (cpy.remove_from_queue(sels), _refresh_all()))
                else:
                    menu.add_command(label="➕ Add to Test Queue", command=lambda: _add_lib_sel())
            else:
                menu.add_command(label="▲ Move Up in Queue", command=lambda: _move_q(-1))
                menu.add_command(label="▼ Move Down in Queue", command=lambda: _move_q(1))
                menu.add_command(label="➖ Remove from Test Queue", command=lambda: _remove_sel())
            menu.add_separator()
            menu.add_command(label="✅ Mark Safe", command=lambda: _mark("safe"))
            menu.add_command(label="⚠ Mark Claimed (OK)", command=lambda: _mark("claimed"))
            menu.add_command(label="🌍 Mark Region-Blocked…", command=lambda: _mark("region_blocked"))
            menu.add_command(label="🚫 Mark Blocked (Worldwide)", command=lambda: _mark("blocked"))
            menu.add_command(label="Clear Verdict", command=lambda: _mark(""))
            menu.add_separator()
            if is_ign:
                menu.add_command(label="👁 Un-ignore (Show in Library)", command=lambda: _ignore_paths(sels, False))
            else:
                menu.add_command(label="🙈 Ignore (Hide from Library & Suggest)", command=lambda: _ignore_paths(sels, True))
            f_dir = os.path.dirname(first)
            f_name = os.path.basename(f_dir) or f_dir
            if mm.is_folder_ignored(f_dir):
                menu.add_command(label=f"✅ Un-ignore Folder ({f_name[:28]})", command=lambda d=f_dir: (mm.set_folder_ignored([d], False), _refresh_all(), status_var.set(f"Restored folder: {f_name}")))
            else:
                menu.add_command(label=f"📁 Ignore Entire Folder ({f_name[:28]})", command=lambda d=f_dir: (mm.set_folder_ignored([d], True), _refresh_all(), status_var.set(f"Ignored folder: {f_name} (manage in '📁 Folders & Organize…')")))
            menu.add_command(label="📂 Show File in Explorer", command=lambda: show_in_folder(first))
            menu.add_command(label="🗑 Delete File (Move to Recycle Bin)…", command=lambda: _delete_paths(sels))
            try:
                menu.tk_popup(ev.x_root, ev.y_root)
            finally:
                menu.grab_release()

        def _rescan_lib() -> None:
            status_var.set("Scanning music folders…")

            def work(_data):
                return mm.scan_music_folders(force=False)

            def after(res):
                q_state["index"] = res["index"]
                _refresh_cats()
                _refresh_all()
                status_var.set(f"Library ready: {res['total']} tracks ({res['scanned']} new).")

            self._run("Scanning music library…", work, after, quiet=True)

        def _add_files() -> None:
            fs = filedialog.askopenfilenames(
                parent=win, title="Choose songs to test on YouTube Content ID",
                filetypes=[("Audio", "*.mp3 *.flac *.wav *.ogg *.m4a *.opus *.aac"), ("All files", "*.*")],
            )
            if fs:
                cpy.add_to_queue(list(fs))
                _refresh_all()

        def _load_from_fb() -> None:
            fb_songs = []
            for r in self.fb_panel_rows:
                doc = fbpanel.read_panel(r["flashback"], r["uuid"])
                for s in (doc.get("songs") or []) + ([doc.get("music")] if isinstance(doc.get("music"), dict) else []):
                    fp = (s or {}).get("file") if isinstance(s, dict) else ""
                    if fp and os.path.isfile(fp):
                        fb_songs.append(fp)
            if not fb_songs:
                messagebox.showinfo(APP_NAME, "No songs are currently attached to Flashback Studio clips.", parent=win)
                return
            cpy.add_to_queue(fb_songs)
            _refresh_all()
            status_var.set(f"Loaded {len(fb_songs)} Flashback song(s) into the queue.")

        def _load_from_mp() -> None:
            plan = getattr(self, "mp_current", None)
            if not plan:
                plans = mp_mod.list_plans()
                plan = plans[0] if plans else None
            if not plan:
                messagebox.showinfo(APP_NAME, "No Master Plan found yet — create or auto-build one in the Master Plan tab.", parent=win)
                return
            ps = mp_mod.collect_plan_songs(plan)
            if not ps:
                messagebox.showinfo(APP_NAME, f"No song files assigned yet in '{plan.get('name')}'.", parent=win)
                return
            cpy.add_to_queue(ps)
            _refresh_all()
            status_var.set(f"Loaded {len(ps)} song(s) from Master Plan '{plan.get('name')}'.")

        def _load_from_mon() -> None:
            if not self.mon_current:
                messagebox.showinfo(APP_NAME, "No active Montage project.", parent=win)
                return
            ms = [s.get("file") for s in (self.mon_current.get("songs") or []) if isinstance(s, dict) and s.get("file") and os.path.isfile(s["file"])]
            if not ms:
                messagebox.showinfo(APP_NAME, "No chapter songs in the active Montage project.", parent=win)
                return
            cpy.add_to_queue(ms)
            _refresh_all()

        def _move_q(delta: int) -> None:
            sels = _selected_q_paths()
            if not sels:
                return
            cpy.move_in_queue(sels[0], delta)
            _refresh_queue()

        def _remove_sel() -> None:
            sels = _selected_q_paths()
            if sels:
                cpy.remove_from_queue(sels)
                _refresh_all()

        def _mark(verdict: str) -> None:
            from tkinter import simpledialog
            sels = _selected_q_paths() if q_state["last_focus"] == "q" else _selected_lib_paths()
            if not sels:
                sels = _selected_q_paths() or _selected_lib_paths()
            if not sels:
                messagebox.showinfo(APP_NAME, "Select one or more songs in the Library or Queue first.", parent=win)
                return
            note = ""
            if verdict == cpy.STATUS_REGION_BLOCKED:
                ans = simpledialog.askstring(
                    APP_NAME,
                    "Which countries/territories is this blocked in?\n(e.g. Japan, Russia — leave blank if unknown)",
                    initialvalue="Japan, Russia",
                    parent=win,
                )
                if ans is None:
                    return
                note = ans.strip()
            last_lbl = cpy.STATUS_LABELS[verdict]
            for p in sels:
                info = cpy.set_status(p, verdict, note=note)
                last_lbl = info["label"]
            _refresh_all()
            if on_status_change:
                try:
                    on_status_change()
                except Exception:
                    pass
            if hasattr(self, "_mp_render"):
                try:
                    self._mp_render()
                except Exception:
                    pass
            status_var.set(f"Marked {len(sels)} song(s) as {last_lbl}.")

        def _mark_rest_safe() -> None:
            paths = list(q_state["paths"])
            if not paths:
                messagebox.showinfo(APP_NAME, "Your Test Queue is empty.", parent=win)
                return
            n = cpy.mark_untested_in_paths_safe(paths)
            _refresh_all()
            if on_status_change:
                try:
                    on_status_change()
                except Exception:
                    pass
            if hasattr(self, "_mp_render"):
                try:
                    self._mp_render()
                except Exception:
                    pass
            status_var.set(f"Marked {n} untested song(s) in the queue as ✅ Safe!" if n else "All songs in the queue already have a verdict.")

        def _open_smart_batch() -> None:
            bwin = tk.Toplevel(win)
            bwin.title("Smart Batch Test — Pick Useful Montage Music & Auto-Split YouTube Batches")
            bwin.transient(win)
            bwin.geometry("920x600")
            bwin.minsize(780, 500)
            bwin.configure(bg=pal["bg"])

            bfrm = ttk.Frame(bwin, padding=10)
            bfrm.pack(fill="both", expand=True)
            bfrm.columnconfigure(0, weight=1)
            bfrm.rowconfigure(2, weight=1)

            ttk.Label(
                bfrm,
                text="Automatically selects the most useful untested songs for your montages (Master Plans + top picks across all 7 vibes, Game OSTs, "
                     "Peaceful Outros, or Epic/Hype) and splits them cleanly into YouTube-sized MP4 batch videos.",
                wraplength=880,
            ).grid(row=0, column=0, sticky="w", pady=(0, 6))

            ctrl = ttk.Frame(bfrm)
            ctrl.grid(row=1, column=0, sticky="ew", pady=(0, 6))
            ttk.Label(ctrl, text="Preset:").grid(row=0, column=0, sticky="w", padx=(0, 4))
            pr_labels = [lbl for _, lbl in cpy.BATCH_PRESETS]
            pr_ids = [pid for pid, _ in cpy.BATCH_PRESETS]
            pr_var = tk.StringVar(value=pr_labels[0])
            pr_cb = ttk.Combobox(ctrl, textvariable=pr_var, state="readonly", width=52, values=pr_labels)
            pr_cb.grid(row=0, column=1, columnspan=3, sticky="ew", padx=(0, 8), pady=(0, 4))
            ctrl.columnconfigure(1, weight=1)

            ttk.Label(ctrl, text="Max songs:").grid(row=1, column=0, sticky="w", padx=(0, 4))
            lim_var = tk.IntVar(value=36)
            lim_sp = ttk.Spinbox(ctrl, from_=5, to=150, width=6, textvariable=lim_var)
            lim_sp.grid(row=1, column=1, sticky="w", padx=(0, 12))

            c_row2 = ttk.Frame(ctrl)
            c_row2.grid(row=1, column=1, columnspan=3, sticky="e")
            ttk.Label(c_row2, text="Per song:").pack(side="left", padx=(0, 4))
            b_clip_var = tk.StringVar(value="First 60s (fast batch)")
            b_clip_cb = ttk.Combobox(
                c_row2, textvariable=b_clip_var, state="readonly", width=22,
                values=["First 60s (fast batch)", "First 90s (balanced)", "Full songs (exact)"],
            )
            b_clip_cb.pack(side="left", padx=(0, 10))
            ttk.Label(c_row2, text="Max per MP4:").pack(side="left", padx=(0, 4))
            b_max_var = tk.StringVar(value="14 min (Unverified YT safe)")
            b_max_cb = ttk.Combobox(
                c_row2, textvariable=b_max_var, state="readonly", width=25,
                values=["14 min (Unverified YT safe)", "30 min (Verified YT)", "60 min (Verified YT)"],
            )
            b_max_cb.pack(side="left")

            btwrap = ttk.Frame(bfrm)
            btwrap.grid(row=2, column=0, sticky="nsew", pady=(0, 6))
            btwrap.columnconfigure(0, weight=1)
            btwrap.rowconfigure(0, weight=1)
            btree = ttk.Treeview(
                btwrap, columns=("batch", "ts", "title", "cat", "vibe", "why"),
                show="headings", height=14, selectmode="browse",
            )
            for cid, hd, w, anc, st in (
                ("batch", "Batch", 62, "center", False),
                ("ts", "Starts @", 64, "center", False),
                ("title", "Song Title", 270, "w", True),
                ("cat", "Category", 110, "w", False),
                ("vibe", "Vibe", 80, "center", False),
                ("why", "Why Useful", 190, "w", True),
            ):
                btree.heading(cid, text=hd)
                btree.column(cid, width=w, anchor=anc, stretch=st)
            btree.grid(row=0, column=0, sticky="nsew")
            bsb = ttk.Scrollbar(btwrap, orient="vertical", command=btree.yview)
            bsb.grid(row=0, column=1, sticky="ns")
            btree.configure(yscrollcommand=bsb.set)

            b_sum_var = tk.StringVar(value="")
            ttk.Label(bfrm, textvariable=b_sum_var, font=("Segoe UI", 9, "bold")).grid(row=3, column=0, sticky="w", pady=(0, 6))

            bfoot = ttk.Frame(bfrm)
            bfoot.grid(row=4, column=0, sticky="ew")
            bstate = {"tracks": [], "batches": []}

            def _b_cap() -> float | None:
                v = b_clip_var.get()
                if "60s" in v:
                    return 60.0
                if "90s" in v:
                    return 90.0
                return None

            def _b_max_sec() -> float:
                v = b_max_var.get()
                if "60 min" in v:
                    return 59.0 * 60.0
                if "30 min" in v:
                    return 29.0 * 60.0
                return 14.0 * 60.0

            def _replan(*_a) -> None:
                pi = pr_cb.current()
                pid = pr_ids[pi] if 0 <= pi < len(pr_ids) else "montage_useful"
                try:
                    lim_n = max(1, int(lim_var.get() or 36))
                except Exception:
                    lim_n = 36
                fb_prio = []
                for r in self.fb_panel_rows:
                    doc = fbpanel.read_panel(r["flashback"], r["uuid"])
                    for s in (doc.get("songs") or []) + ([doc.get("music")] if isinstance(doc.get("music"), dict) else []):
                        fp = (s or {}).get("file") if isinstance(s, dict) else ""
                        if fp and os.path.isfile(fp):
                            fb_prio.append(fp)
                tracks = cpy.suggest_useful_tracks_for_batch(
                    pid,
                    limit=lim_n,
                    music_index=q_state["index"],
                    visible_rows=q_state["lib_rows"],
                    priority_paths=fb_prio,
                )
                batches = cpy.plan_copyright_batches(tracks, max_batch_sec=_b_max_sec(), cap_sec=_b_cap())
                bstate["tracks"] = tracks
                bstate["batches"] = batches
                btree.delete(*btree.get_children())
                for b in batches:
                    for it in b["items"]:
                        btree.insert("", "end", values=(
                            f"Batch {b['batch_num']:02d}",
                            it["start_label"],
                            it["title"],
                            it["category"],
                            it["vibe"].title(),
                            it["reason"],
                        ))
                if batches:
                    b_desc = ", ".join(f"B{b['batch_num']:02d}: {len(b['paths'])} ({b['total_label']})" for b in batches[:5])
                    if len(batches) > 5:
                        b_desc += f", +{len(batches) - 5} more"
                    b_sum_var.set(f"{len(tracks)} useful untested song(s) → {len(batches)} MP4 batch video(s)   [{b_desc}]")
                else:
                    b_sum_var.set("No remaining untested songs match this preset!")

            def _load_b1() -> None:
                if not bstate["batches"]:
                    return
                cpy.clear_queue()
                cpy.add_to_queue(bstate["batches"][0]["paths"])
                clip_mode_var.set(
                    "First 60s per song (fast batch)" if _b_cap() == 60.0
                    else ("First 90s per song (compact)" if _b_cap() == 90.0 else "Full songs (exact Content ID check)")
                )
                bwin.destroy()
                _refresh_all()
                status_var.set(f"Loaded Smart Batch 01 ({len(bstate['batches'][0]['paths'])} songs) into the queue!")

            def _load_all() -> None:
                if not bstate["tracks"]:
                    return
                cpy.add_to_queue([t["path"] for t in bstate["tracks"]])
                bwin.destroy()
                _refresh_all()
                status_var.set(f"Added {len(bstate['tracks'])} useful song(s) to the queue.")

            def _render_batches() -> None:
                if not bstate["tracks"]:
                    messagebox.showinfo(APP_NAME, "No untested songs selected.", parent=bwin)
                    return
                from datetime import datetime as _dt
                base_out = os.path.join(_documents_dir(), "mcsm-copyright-tests", f"Batch-{_dt.now().strftime('%Y-%m-%d_%H%M')}")
                out_dir = filedialog.askdirectory(parent=bwin, title="Choose folder to save Copyright Test Batch MP4s", initialdir=os.path.dirname(base_out))
                if not out_dir:
                    return
                target_dir = os.path.join(out_dir, f"Copyright-Batches-{_dt.now().strftime('%Y-%m-%d_%H%M')}")
                cap_v = _b_cap()
                max_v = _b_max_sec()
                tracks_snap = list(bstate["tracks"])
                cpy.clear_queue()
                cpy.add_to_queue([t["path"] for t in tracks_snap])
                _refresh_all()
                b_cancel_btn.configure(state="normal")
                if win.winfo_exists():
                    cpy_cancel_btn.configure(state="normal")

                def _bprog(done, tot, msg):
                    def _u(m_=msg):
                        if bwin.winfo_exists():
                            b_sum_var.set(m_)
                        if win.winfo_exists():
                            status_var.set(m_)
                    self.root.after(0, _u)

                def work(_d):
                    return cpy.build_copyright_test_batches(
                        tracks_snap, target_dir, max_batch_sec=max_v, cap_sec=cap_v, progress=_bprog,
                    )

                def after(res):
                    if bwin.winfo_exists():
                        b_cancel_btn.configure(state="disabled")
                    if win.winfo_exists():
                        cpy_cancel_btn.configure(state="disabled")
                        tl_txt.delete("1.0", "end")
                        tl_txt.insert("1.0", res["master_tracklist_text"])
                        status_var.set(f"Built {res['batch_count']} batch MP4(s) ({res['total_songs']} songs)!")
                    self.root.clipboard_clear()
                    self.root.clipboard_append(res["master_tracklist_text"])
                    self.log(f"Built {res['batch_count']} Copyright Test Batch MP4s in {res['out_dir']}\n")
                    par = bwin if bwin.winfo_exists() else (win if win.winfo_exists() else self.root)
                    if messagebox.askyesno(
                        APP_NAME,
                        f"Smart Batch Copyright Test ready!\n\n"
                        f"Rendered {res['batch_count']} MP4 batch video(s) covering {res['total_songs']} useful songs.\n"
                        f"Folder: {res['out_dir']}\n"
                        f"Combined Tracklist: ALL_BATCHES_TRACKLIST.txt (also copied to clipboard!)\n\n"
                        "Tip: Upload each MP4 as PRIVATE to YouTube Studio. Once a batch clears, mark any claimed/blocked songs "
                        "and click '✅ Mark Untested Safe' to approve all clean songs in 1 click!\n\n"
                        "Open the output folder now?",
                        parent=par,
                    ):
                        show_in_folder(res["master_tracklist_file"])

                def on_cancel():
                    if bwin.winfo_exists():
                        b_cancel_btn.configure(state="disabled")
                        b_sum_var.set("Batch render cancelled.")
                    if win.winfo_exists():
                        cpy_cancel_btn.configure(state="disabled")
                        status_var.set("Batch render cancelled.")

                self._run(f"Rendering {len(bstate['batches'])} Copyright Test Batch MP4(s)…", work, after, cancelled=on_cancel)

            ttk.Button(bfoot, text="Load Batch 1 → Queue", command=_load_b1).pack(side="left", padx=(0, 5))
            ttk.Button(bfoot, text="Load All → Queue", command=_load_all).pack(side="left", padx=(0, 5))
            ttk.Button(bfoot, text="🎬 Render All Batch MP4s…", command=_render_batches).pack(side="left", padx=(0, 8))
            b_cancel_btn = ttk.Button(bfoot, text="⏹ Cancel", state="disabled", command=lambda: (self._cancel_job(), b_sum_var.set("Cancelling batch render…")))
            b_cancel_btn.pack(side="right", padx=(6, 6))
            ttk.Button(bfoot, text="Close", command=bwin.destroy).pack(side="right")

            for cb in (pr_cb, b_clip_cb, b_max_cb):
                cb.bind("<<ComboboxSelected>>", _replan)
            lim_sp.configure(command=_replan)
            lim_var.trace_add("write", _replan)
            _replan()
            add_button_tips(bwin)

        def _copy_tl() -> None:
            txt = tl_txt.get("1.0", "end").strip()
            if txt:
                win.clipboard_clear()
                win.clipboard_append(txt)
                status_var.set("Copied timestamped tracklist to clipboard!")

        def _build_video() -> None:
            paths = list(q_state["paths"])
            if not paths:
                messagebox.showinfo(APP_NAME, "Add at least one song first.", parent=win)
                return
            from datetime import datetime as _dt
            def_name = f"Copyright-Test-{_dt.now().strftime('%Y-%m-%d_%H%M')}.mp4"
            out_dir = os.path.join(_documents_dir(), "mcsm-copyright-tests")
            os.makedirs(out_dir, exist_ok=True)
            out_p = filedialog.asksaveasfilename(
                parent=win, title="Save Copyright Test Video (.mp4)",
                initialdir=out_dir, initialfile=def_name,
                defaultextension=".mp4", filetypes=[("MP4 video", "*.mp4")],
            )
            if not out_p:
                return
            cap = _cap_sec()
            cpy_cancel_btn.configure(state="normal")

            def _prog(i, n, msg):
                def _u(m_=msg):
                    if win.winfo_exists():
                        status_var.set(m_)
                self.root.after(0, _u)

            def work(_data):
                return cpy.build_copyright_test_video(paths, out_p, max_clip_sec=cap, progress=_prog)

            def after(res):
                if win.winfo_exists():
                    cpy_cancel_btn.configure(state="disabled")
                    tl_txt.delete("1.0", "end")
                    tl_txt.insert("1.0", res["tracklist_text"])
                    status_var.set(f"Saved {os.path.basename(res['video'])} ({res['size_mb']} MB) — tracklist copied!")
                self.root.clipboard_clear()
                self.root.clipboard_append(res["tracklist_text"])
                self.log(f"Built Copyright Test Video: {res['video']} ({res['size_mb']} MB)\n")
                par = win if win.winfo_exists() else self.root
                open_yt = messagebox.askyesno(
                    APP_NAME,
                    f"Copyright Test Video ready!\n\n"
                    f"Video: {res['video']} ({res['size_mb']} MB, {cpy.format_yt_timestamp(res['total_sec'])})\n"
                    f"Tracklist: {res['tracklist_file']} (also copied to clipboard!)\n\n"
                    "Upload to YouTube Studio as PRIVATE, wait for Checks -> See details, "
                    "then mark Safe / Claimed / Blocked here.\n\n"
                    "Open the folder in Explorer now?",
                    parent=par,
                )
                if open_yt:
                    show_in_folder(res["video"])

            def on_cancel():
                if win.winfo_exists():
                    cpy_cancel_btn.configure(state="disabled")
                    status_var.set("Copyright Test video build cancelled.")

            self._run(f"Building Copyright Test Video ({len(paths)} songs)…", work, after, cancelled=on_cancel)

        def _on_select_song(which: str) -> None:
            q_state["last_focus"] = which
            sel_p = _active_selected_path()
            if sel_p and not player.playing:
                title, dur, drop = _track_meta(sel_p)
                player.load(sel_p, title=title, duration_sec=dur, drop_sec=drop)
                now_lbl_var.set(f"Ready: {player.title[:54]}")
                _sync_player_ui()

        lib_tree.bind("<Double-1>", _add_lib_sel)
        lib_tree.bind("<Button-3>", lambda e: _show_context_menu(e, "lib"))
        tree.bind("<Button-3>", lambda e: _show_context_menu(e, "q"))
        tree.bind("<Double-1>", lambda _e: _play_path(_active_selected_path(), start_sec=0.0))
        lib_tree.bind("<<TreeviewSelect>>", lambda _e: _on_select_song("lib"))
        tree.bind("<<TreeviewSelect>>", lambda _e: _on_select_song("q"))
        lib_tree.bind("<space>", lambda _e: (_player_toggle(), "break")[1])
        tree.bind("<space>", lambda _e: (_player_toggle(), "break")[1])
        lib_q_var.trace_add("write", _refresh_lib)
        for cb in (lib_cat_cb, lib_vibe_cb, lib_st_cb, lib_sort_cb):
            cb.bind("<<ComboboxSelected>>", _refresh_lib)
        clip_cb.bind("<<ComboboxSelected>>", _refresh_queue)

        _refresh_cats()
        _refresh_all()
        add_button_tips(win)

    def _open_import_claims_dialog(self, *, parent=None, on_applied=None) -> None:
        """Automatically import YouTube Studio Claim overview / Extractor JSON verdicts for an entire batch."""
        from . import copyright_test as cpy, music_match as mm

        par = parent or self.root
        iwin = tk.Toplevel(par)
        iwin.title("Import YouTube Studio Claims — Auto-Mark Entire Batch")
        iwin.geometry("1100x740")
        iwin.minsize(920, 620)
        iwin.transient(par)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        iwin.configure(bg=pal["bg"])

        outer = ttk.Frame(iwin, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)

        # ── Step 1: Companion Tracklist picker ──
        s1 = ttk.LabelFrame(outer, text="1. Copyright Test Tracklist (auto-loads your latest test video)", padding=8)
        s1.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        s1.columnconfigure(1, weight=1)

        tl_path_var = tk.StringVar(value=cpy.find_latest_tracklist_file())
        tl_info_var = tk.StringVar(value="")
        ttk.Label(s1, text="Tracklist file:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Entry(s1, textvariable=tl_path_var).grid(row=0, column=1, sticky="ew", padx=(0, 6))

        state: dict = {"index": mm.load_index(), "tracklist": [], "rows": [], "unmatched": []}

        def _load_tl() -> None:
            p = tl_path_var.get().strip()
            tl = cpy.parse_tracklist_file(p, music_index=state["index"]) if p else []
            state["tracklist"] = tl
            resolved = sum(1 for e in tl if e.get("path"))
            if tl:
                tl_info_var.set(f"Loaded {len(tl)} songs from tracklist ({resolved}/{len(tl)} matched to local files).")
            elif p:
                tl_info_var.set("No tracklist entries found in that file — pick a MCSM '- Tracklist.txt' or '- Tracklist.json'.")
            else:
                tl_info_var.set("No tracklist found yet — click 'Browse Tracklist…' to pick one.")

        def _browse_tl() -> None:
            init_d = os.path.join(_documents_dir(), "mcsm-copyright-tests")
            if not os.path.isdir(init_d):
                init_d = _documents_dir()
            fp = filedialog.askopenfilename(
                parent=iwin,
                title="Select Copyright Test Tracklist",
                initialdir=init_d,
                filetypes=[("Tracklist files", "*.json;*.txt"), ("All files", "*.*")],
            )
            if fp:
                tl_path_var.set(fp)
                _load_tl()
                if raw_txt.get("1.0", "end").strip():
                    _parse_preview()

        ttk.Button(s1, text="Browse Tracklist…", command=_browse_tl).grid(row=0, column=2)
        ttk.Label(s1, textvariable=tl_info_var, foreground=pal.get("muted", "#5b687c")).grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(4, 0)
        )

        # ── Step 2: Paste YouTube Studio output (Fast Ctrl+A/Ctrl+C OR Exact Studio Extractor Script) ──
        s2 = ttk.LabelFrame(
            outer,
            text="2. Paste YouTube Studio Claim Overview (Fast: Ctrl+A -> Ctrl+C on Claim overview  |  Exact + Countries: Copy Studio Script -> F12 Console -> Enter)",
            padding=8,
        )
        s2.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        s2.columnconfigure(0, weight=1)

        s2_bar = ttk.Frame(s2)
        s2_bar.grid(row=0, column=0, sticky="ew", pady=(0, 5))

        mark_safe_var = tk.BooleanVar(value=True)
        only_untested_var = tk.BooleanVar(value=False)

        def _copy_studio_script() -> None:
            iwin.clipboard_clear()
            iwin.clipboard_append(cpy.YOUTUBE_STUDIO_EXTRACTOR_JS)
            sum_var.set(
                "Copied Studio Script! In YouTube Studio -> Claim overview, press F12 -> Console, paste & press Enter. "
                "When done, click the green '📋 Copy Claims for MCSM' button at the top-right of YouTube Studio, then click '📋 Paste & Preview'!"
            )

        def _paste_and_preview() -> None:
            try:
                clip = iwin.clipboard_get()
            except Exception:
                clip = ""
            if not clip.strip():
                messagebox.showinfo(APP_NAME, "Your clipboard is empty. Copy YouTube Studio's Claim overview (or run the Studio Script) first.", parent=iwin)
                return
            raw_txt.delete("1.0", "end")
            raw_txt.insert("1.0", clip)
            _parse_preview()

        ttk.Button(s2_bar, text="📋 Copy Studio Script", command=_copy_studio_script).pack(side="left", padx=(0, 5))
        ttk.Button(s2_bar, text="📋 Paste & Preview", command=_paste_and_preview).pack(side="left", padx=(0, 5))
        ttk.Button(s2_bar, text="🔍 Parse & Preview", command=lambda: _parse_preview()).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(s2_bar, text="Mark remaining unclaimed songs as ✅ Safe", variable=mark_safe_var, command=lambda: _parse_preview() if state["rows"] else None).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(s2_bar, text="Only update Untested songs", variable=only_untested_var, command=lambda: _parse_preview() if state["rows"] else None).pack(side="left")

        raw_txt = tk.Text(
            s2, height=6, wrap="word", font=("Consolas", 9),
            bg=pal.get("field", "#ffffff"), fg=pal.get("fg", "#1f2328"),
            insertbackground=pal.get("fg", "#1f2328"),
        )
        raw_txt.grid(row=1, column=0, sticky="ew")

        # ── Step 3: Match Preview Table ──
        s3 = ttk.LabelFrame(
            outer,
            text="3. Preview Matched Verdicts (Double-click row to toggle Apply · Right-click row to override verdict)",
            padding=6,
        )
        s3.grid(row=2, column=0, sticky="nsew", pady=(0, 6))
        s3.columnconfigure(0, weight=1)
        s3.rowconfigure(0, weight=1)

        ptree = ttk.Treeview(
            s3,
            columns=("apply", "num", "ts", "local", "claim", "old", "new", "note", "how"),
            show="headings",
            selectmode="extended",
        )
        for cid, hd, w, anc, st in (
            ("apply", "Apply", 46, "center", False),
            ("num", "#", 34, "center", False),
            ("ts", "Time", 66, "center", False),
            ("local", "Local Song", 240, "w", True),
            ("claim", "Matched YouTube Claim", 180, "w", True),
            ("old", "Old Verdict", 95, "center", False),
            ("new", "New Verdict", 125, "center", False),
            ("note", "Note / Countries", 125, "w", False),
            ("how", "Match Method", 120, "w", False),
        ):
            ptree.heading(cid, text=hd)
            ptree.column(cid, width=w, anchor=anc, stretch=st)
        ptree.grid(row=0, column=0, sticky="nsew")
        psb = ttk.Scrollbar(s3, orient="vertical", command=ptree.yview)
        psb.grid(row=0, column=1, sticky="ns")
        ptree.configure(yscrollcommand=psb.set)

        if _DARK_ACTIVE:
            ptree.tag_configure("st_blocked", foreground="#f87171")
            ptree.tag_configure("st_region_blocked", foreground="#fb923c")
            ptree.tag_configure("st_claimed", foreground="#facc15")
            ptree.tag_configure("st_safe", foreground="#4ade80")
            ptree.tag_configure("st_skip", foreground="#64748b")
        else:
            ptree.tag_configure("st_blocked", foreground="#b91c1c")
            ptree.tag_configure("st_region_blocked", foreground="#c2410c")
            ptree.tag_configure("st_claimed", foreground="#92400e")
            ptree.tag_configure("st_safe", foreground="#15803d")
            ptree.tag_configure("st_skip", foreground="#6b7280")

        unmatched_var = tk.StringVar(value="")
        ttk.Label(s3, textvariable=unmatched_var, foreground=pal.get("accent", "#b45309")).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(4, 0)
        )

        # ── Footer ──
        ifoot = ttk.Frame(outer)
        ifoot.grid(row=3, column=0, sticky="ew")
        sum_var = tk.StringVar(value="Paste YouTube Studio claims above (or click '📋 Copy Studio Script') then click '🔍 Parse & Preview'.")
        ttk.Label(ifoot, textvariable=sum_var, font=("Segoe UI", 9, "bold")).pack(side="left", fill="x", expand=True, padx=(0, 8))
        apply_btn = ttk.Button(ifoot, text="✅ Apply All Verdicts", state="disabled", command=lambda: _apply_all())
        apply_btn.pack(side="right", padx=(6, 0))
        ttk.Button(ifoot, text="Close", command=iwin.destroy).pack(side="right")

        def _render_preview_tree() -> None:
            ptree.delete(*ptree.get_children())
            counts = {"safe": 0, "claimed": 0, "region_blocked": 0, "blocked": 0, "skipped": 0}
            _rank = {cpy.STATUS_BLOCKED: 0, cpy.STATUS_REGION_BLOCKED: 1, cpy.STATUS_CLAIMED: 2, cpy.STATUS_SAFE: 3, "": 4}
            order = sorted(range(len(state["rows"])), key=lambda idx: (_rank.get(state["rows"][idx].get("new_status") or "", 4), idx))
            for i in order:
                r = state["rows"][i]
                st = r.get("new_status") or ""
                lbl = cpy.STATUS_LABELS.get(st, "Untested")
                if st == cpy.STATUS_REGION_BLOCKED and r.get("note"):
                    lbl = f"🌍 Blocked: {r['note'][:18]}"
                tag = f"st_{st}" if (r.get("apply") and st) else "st_skip"
                ptree.insert(
                    "", "end", iid=str(i), tags=(tag,),
                    values=(
                        "☑" if r.get("apply") else "☐",
                        r["index"],
                        r["start_label"],
                        r["title"],
                        r.get("claim_title") or "—",
                        r.get("old_label") or "Untested",
                        lbl,
                        r.get("note") or "",
                        r.get("match_source") or "",
                    ),
                )
                if r.get("apply") and st in counts:
                    counts[st] += 1
                else:
                    counts["skipped"] += 1
            total_apply = counts["safe"] + counts["claimed"] + counts["region_blocked"] + counts["blocked"]
            sum_var.set(
                f"Ready to apply {total_apply}:  "
                f"{counts['safe']} ✅ Safe  ·  {counts['claimed']} ⚠ Claimed (OK)  ·  "
                f"{counts['region_blocked']} 🌍 Region-Blocked  ·  {counts['blocked']} 🚫 Blocked"
                + (f"  ({counts['skipped']} skipped)" if counts["skipped"] else "")
            )
            apply_btn.configure(state="normal" if total_apply > 0 else "disabled")
            unm = state.get("unmatched") or []
            if unm:
                preview_u = ", ".join(f"{c.get('title') or '?'} [{cpy.STATUS_LABELS.get(c.get('status') or '', '')}]" for c in unm[:5])
                more = f" (+{len(unm) - 5} more)" if len(unm) > 5 else ""
                unmatched_var.set(
                    f"⚠ {len(unm)} claim(s) didn't match by title alone (use '📋 Copy Studio Script' for 100% timestamp matching): {preview_u}{more}"
                )
            else:
                unmatched_var.set("")

        def _parse_preview() -> None:
            if not state["tracklist"]:
                _load_tl()
            if not state["tracklist"]:
                messagebox.showinfo(APP_NAME, "Load a Copyright Test Tracklist first (Step 1).", parent=iwin)
                return
            raw = raw_txt.get("1.0", "end").strip()
            if raw and "document.querySelectorAll" in raw and "mcsm_yt_claims" in raw and "[MCSM] " not in raw:
                messagebox.showinfo(
                    APP_NAME,
                    "Looks like your clipboard still holds the Studio Script itself!\n\n"
                    "1. Run the script in YouTube Studio's Console (F12 -> Console -> Enter).\n"
                    "2. When it finishes, click the green '📋 Copy Claims for MCSM' button that pops up at the top-right of YouTube Studio.\n"
                    "3. Then come back here and click '📋 Paste & Preview'!",
                    parent=iwin,
                )
                return
            claims = cpy.parse_youtube_claims_input(raw) if raw else []
            if not raw and not messagebox.askyesno(
                APP_NAME,
                "No claims pasted — did YouTube Studio show 'No issues found' for this entire video?\n\n"
                "Click Yes to preview marking all songs in this tracklist as ✅ Safe.",
                parent=iwin,
            ):
                return
            res = cpy.match_claims_to_tracklist(
                claims,
                state["tracklist"],
                mark_unclaimed_safe=bool(mark_safe_var.get()),
                only_untested=bool(only_untested_var.get()),
            )
            state["rows"] = res["rows"]
            state["unmatched"] = res["unmatched_claims"]
            _render_preview_tree()

        def _toggle_row(_ev=None) -> None:
            for iid in ptree.selection():
                idx = int(iid)
                if 0 <= idx < len(state["rows"]):
                    state["rows"][idx]["apply"] = not state["rows"][idx]["apply"]
            _render_preview_tree()

        def _override_sel(new_st: str, skip: bool = False) -> None:
            sel = ptree.selection()
            if not sel:
                return
            note_val = None
            if new_st == cpy.STATUS_REGION_BLOCKED and not skip:
                note_val = simpledialog.askstring(
                    APP_NAME, "Blocked countries / territories (e.g. Japan, Russia):",
                    initialvalue=state["rows"][int(sel[0])].get("note") or "",
                    parent=iwin,
                )
                if note_val is None:
                    return
            for iid in sel:
                idx = int(iid)
                if 0 <= idx < len(state["rows"]):
                    if skip:
                        state["rows"][idx]["apply"] = False
                    else:
                        state["rows"][idx]["apply"] = True
                        state["rows"][idx]["new_status"] = new_st
                        if note_val is not None:
                            state["rows"][idx]["note"] = note_val.strip()
                        state["rows"][idx]["match_source"] = "Manual override"
            _render_preview_tree()

        def _show_pmenu(ev) -> None:
            iid = ptree.identify_row(ev.y)
            if iid and iid not in ptree.selection():
                ptree.selection_set(iid)
            if not ptree.selection():
                return
            m = tk.Menu(iwin, tearoff=0)
            m.add_command(label="✅ Set Safe", command=lambda: _override_sel(cpy.STATUS_SAFE))
            m.add_command(label="⚠ Set Claimed (OK)", command=lambda: _override_sel(cpy.STATUS_CLAIMED))
            m.add_command(label="🌍 Set Region-Blocked…", command=lambda: _override_sel(cpy.STATUS_REGION_BLOCKED))
            m.add_command(label="🚫 Set Blocked", command=lambda: _override_sel(cpy.STATUS_BLOCKED))
            m.add_separator()
            m.add_command(label="☐ Skip / Don't Change", command=lambda: _override_sel("", skip=True))
            try:
                m.tk_popup(ev.x_root, ev.y_root)
            finally:
                m.grab_release()

        def _apply_all() -> None:
            if not state["rows"]:
                return
            cnt = cpy.apply_imported_verdicts(state["rows"])
            if on_applied:
                try:
                    on_applied(cnt)
                except Exception:
                    pass
            messagebox.showinfo(
                APP_NAME,
                f"Saved {cnt['applied']} song verdict(s)!\n\n"
                f"• ✅ Safe: {cnt['safe']}\n"
                f"• ⚠ Claimed (OK): {cnt['claimed']}\n"
                f"• 🌍 Region-Blocked: {cnt['region_blocked']}\n"
                f"• 🚫 Blocked: {cnt['blocked']}\n"
                + (f"• Skipped: {cnt['skipped']}\n" if cnt["skipped"] else ""),
                parent=iwin,
            )
            iwin.destroy()

        ptree.bind("<Double-1>", _toggle_row)
        ptree.bind("<Button-3>", _show_pmenu)
        _load_tl()
        add_button_tips(iwin)

    def _open_playlist_import_dialog(self, *, parent=None, target_vibe: str = "auto", on_imported=None) -> None:
        """Pull a YouTube Music / YouTube playlist, find which songs are good montage options, and let the user pick & download."""
        import webbrowser
        from . import copyright_test as cpy, music_match as mm, playlist_import as pli

        owner = parent if (parent is not None and parent.winfo_exists()) else self.root
        win = tk.Toplevel(owner)
        win.title("Pull Playlist — YouTube Music / Playlist Good-Options Picker")
        win.transient(owner)
        win.geometry("1120x680")
        win.minsize(900, 560)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        outer = ttk.Frame(win, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(3, weight=1)

        ttk.Label(
            outer,
            text="Paste any public or unlisted YouTube Music / YouTube playlist URL (music.youtube.com/playlist?list=…, youtube.com/playlist?list=…, or album link). "
                 "MCSM ranks which tracks are good montage options for your vibe — and you can pick any songs yourself to download, index, and Copyright-Test!",
            wraplength=1080,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        # Row 1: URL bar + Recent playlists + Fetch button
        ubar = ttk.Frame(outer)
        ubar.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        ubar.columnconfigure(1, weight=1)
        ttk.Label(ubar, text="Playlist URL:").grid(row=0, column=0, sticky="w", padx=(0, 5))
        url_var = tk.StringVar()
        url_ent = ttk.Entry(ubar, textvariable=url_var)
        url_ent.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        fetch_btn = ttk.Button(ubar, text="Fetch Playlist")
        fetch_btn.grid(row=0, column=2, padx=(0, 8))

        hist = pli.load_playlist_history()
        rec_labels = [f"{h['title'][:36]} ({h.get('count', '?')})" for h in hist]
        rec_var = tk.StringVar(value="Recent playlists…" if hist else "No recent playlists")
        rec_cb = ttk.Combobox(ubar, textvariable=rec_var, state="readonly", width=30, values=rec_labels)
        rec_cb.grid(row=0, column=3)

        # Row 2: Vibe ranker + Search + Filters + Quick Pick buttons
        fbar = ttk.Frame(outer)
        fbar.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(fbar, text="Find good options for:").pack(side="left", padx=(0, 4))
        v_choices = [("All Vibes (Best Montage Picks)", "auto")] + [(v["label"], v["id"]) for v in mm.VIBES]
        init_v_lbl = next((lbl for lbl, vid in v_choices if vid == (target_vibe or "auto").lower()), v_choices[0][0])
        vibe_var = tk.StringVar(value=init_v_lbl)
        vibe_cb = ttk.Combobox(fbar, textvariable=vibe_var, state="readonly", width=28, values=[lbl for lbl, _ in v_choices])
        vibe_cb.pack(side="left", padx=(0, 8))

        ttk.Label(fbar, text="Search:").pack(side="left", padx=(0, 4))
        q_var = tk.StringVar()
        ttk.Entry(fbar, textvariable=q_var, width=18).pack(side="left", padx=(0, 8))

        good_only_var = tk.BooleanVar(value=False)
        hide_local_var = tk.BooleanVar(value=False)
        hide_mix_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(fbar, text="Good options only", variable=good_only_var).pack(side="left", padx=(0, 6))
        ttk.Checkbutton(fbar, text="Hide already on PC", variable=hide_local_var).pack(side="left", padx=(0, 6))
        ttk.Checkbutton(fbar, text="Hide mixes (>10m)", variable=hide_mix_var).pack(side="left", padx=(0, 8))

        # Row 3: Ranked playlist table
        twrap = ttk.Frame(outer)
        twrap.grid(row=3, column=0, sticky="nsew", pady=(0, 6))
        twrap.columnconfigure(0, weight=1)
        twrap.rowconfigure(0, weight=1)
        cols = ("num", "fit", "title", "artist", "dur", "vibe", "safety", "local", "why")
        ptree = ttk.Treeview(twrap, columns=cols, show="headings", height=16, selectmode="extended")
        for cid, hd, w, anc, st in (
            ("num", "#", 34, "center", False),
            ("fit", "Fit", 52, "center", False),
            ("title", "Song Title", 250, "w", True),
            ("artist", "Artist / Channel", 150, "w", False),
            ("dur", "Len", 52, "e", False),
            ("vibe", "Vibe", 78, "center", False),
            ("safety", "YouTube / Hint", 122, "center", False),
            ("local", "On PC", 54, "center", False),
            ("why", "Why Good Option", 220, "w", True),
        ):
            ptree.heading(cid, text=hd, command=lambda c=cid: _sort_col(c))
            ptree.column(cid, width=w, anchor=anc, stretch=st)
        ptree.grid(row=0, column=0, sticky="nsew")
        psb = ttk.Scrollbar(twrap, orient="vertical", command=ptree.yview)
        psb.grid(row=0, column=1, sticky="ns")
        ptree.configure(yscrollcommand=psb.set)

        # Row 4: Selection controls + Destination folder
        sbar = ttk.Frame(outer)
        sbar.grid(row=4, column=0, sticky="ew", pady=(0, 6))
        ttk.Button(sbar, text="⭐ Select Good Options", command=lambda: _sel_good()).pack(side="left", padx=(0, 4))
        ttk.Button(sbar, text="Select All Visible", command=lambda: _sel_all()).pack(side="left", padx=(0, 4))
        ttk.Button(sbar, text="Clear Selection", command=lambda: ptree.selection_remove(ptree.selection())).pack(side="left", padx=(0, 12))
        ttk.Button(sbar, text="🌐 Open in Browser", command=lambda: _open_browser()).pack(side="left", padx=(0, 12))
        ttk.Label(sbar, text="Save to:").pack(side="left", padx=(0, 4))
        dest_var = tk.StringVar(value=pli.default_import_folder())
        ttk.Entry(sbar, textvariable=dest_var, width=38).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(sbar, text="Browse…", command=lambda: _pick_dest()).pack(side="left")

        # Row 5: Download & Import Footer
        pl_cancel_ev = threading.Event()
        foot = ttk.Frame(outer)
        foot.grid(row=5, column=0, sticky="ew")
        dl_lib_btn = ttk.Button(foot, text="⬇ Download Selected → Library", command=lambda: _download_sel(add_to_cpy=False))
        dl_lib_btn.pack(side="left", padx=(0, 5))
        dl_cpy_btn = ttk.Button(foot, text="⬇ Download + Copyright Test", command=lambda: _download_sel(add_to_cpy=True))
        dl_cpy_btn.pack(side="left", padx=(0, 10))
        pl_status_var = tk.StringVar(value="Paste a YouTube Music / YouTube playlist link above and click 'Fetch Playlist'.")
        ttk.Label(foot, textvariable=pl_status_var, foreground=pal.get("muted", "#5b687c")).pack(side="left", fill="x", expand=True)
        pl_cancel_btn = ttk.Button(foot, text="⏹ Cancel", state="disabled", command=lambda: (pl_cancel_ev.set(), pl_status_var.set("Cancelling…")))
        pl_cancel_btn.pack(side="right", padx=(6, 6))
        ttk.Button(foot, text="Close", command=lambda: (pl_cancel_ev.set(), win.destroy())).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", lambda: (pl_cancel_ev.set(), win.destroy()))

        pstate = {
            "playlist_title": "",
            "raw_tracks": [],
            "ranked": [],
            "shown": [],
            "sort_col": "fit",
            "sort_rev": True,
            "hist": hist,
        }

        def _vibe_id() -> str:
            lbl = vibe_var.get()
            for l, vid in v_choices:
                if l == lbl:
                    return vid
            return "auto"

        def _sort_col(cid: str) -> None:
            if pstate["sort_col"] == cid:
                pstate["sort_rev"] = not pstate["sort_rev"]
            else:
                pstate["sort_col"] = cid
                pstate["sort_rev"] = cid in ("fit", "dur")
            _refresh_table()

        def _rerank_and_show(*_a) -> None:
            if not pstate["raw_tracks"]:
                return
            pstate["ranked"] = pli.rank_playlist_tracks(pstate["raw_tracks"], target_vibe=_vibe_id())
            _refresh_table()

        def _refresh_table(*_a) -> None:
            ql = q_var.get().strip().lower()
            rows = []
            for r in pstate["ranked"]:
                if good_only_var.get() and not r.get("is_good"):
                    continue
                if hide_local_var.get() and r.get("already_local"):
                    continue
                if hide_mix_var.get() and float(r.get("duration_sec") or 0.0) > 600.0:
                    continue
                if ql and ql not in f"{r['title']} {r['artist']} {r['best_vibe']} {r['reasons']}".lower():
                    continue
                rows.append(r)

            sc = pstate["sort_col"]
            key_map = {
                "num": lambda x: int(x.get("playlist_idx") or 0),
                "fit": lambda x: (float(x.get("good_score") or 0.0), -int(x.get("playlist_idx") or 0)),
                "title": lambda x: (x.get("title") or "").lower(),
                "artist": lambda x: (x.get("artist") or "").lower(),
                "dur": lambda x: float(x.get("duration_sec") or 0.0),
                "vibe": lambda x: (x.get("best_vibe") or ""),
                "safety": lambda x: (x.get("safety_label") or ""),
                "local": lambda x: (1 if x.get("already_local") else 0),
                "why": lambda x: (x.get("reasons") or "").lower(),
            }
            rows.sort(key=key_map.get(sc, key_map["fit"]), reverse=bool(pstate["sort_rev"]))
            pstate["shown"] = rows

            ptree.delete(*ptree.get_children())
            ptree.tag_configure("good", foreground="#3fb950" if _DARK_ACTIVE else "#1b6b3a")
            ptree.tag_configure("blocked", foreground="#f85149" if _DARK_ACTIVE else "#b91c1c")
            ptree.tag_configure("local", foreground="#58a6ff" if _DARK_ACTIVE else "#0969da")
            good_n = sum(1 for r in rows if r.get("is_good"))
            loc_n = sum(1 for r in rows if r.get("already_local"))
            for i, r in enumerate(rows):
                dur_s = cpy.format_yt_timestamp(r["duration_sec"]) if float(r.get("duration_sec") or 0) > 0 else "—"
                tags = ()
                if r.get("copyright_status") == cpy.STATUS_BLOCKED:
                    tags = ("blocked",)
                elif r.get("already_local"):
                    tags = ("local",)
                elif r.get("is_good"):
                    tags = ("good",)
                ptree.insert("", "end", iid=str(i), values=(
                    f"{r['playlist_idx']}",
                    f"{int(round(r['good_score']))}%",
                    r["title"],
                    r["artist"] or "—",
                    dur_s,
                    r["best_vibe"].title(),
                    r["safety_label"],
                    "💾 Yes" if r.get("already_local") else "—",
                    r["reasons"],
                ), tags=tags)
            if pstate["playlist_title"]:
                pl_status_var.set(
                    f"'{pstate['playlist_title']}': showing {len(rows)} / {len(pstate['raw_tracks'])} tracks · "
                    f"{good_n} good option(s) · {loc_n} already on your PC."
                )

        def _selected_tracks() -> list[dict]:
            return [
                pstate["shown"][int(i)]
                for i in ptree.selection()
                if str(i).isdigit() and int(i) < len(pstate["shown"])
            ]

        def _sel_good() -> None:
            ids = [str(i) for i, r in enumerate(pstate["shown"]) if r.get("is_good") and not r.get("already_local")]
            if not ids:
                ids = [str(i) for i, r in enumerate(pstate["shown"]) if r.get("is_good")]
            ptree.selection_set(ids)
            pl_status_var.set(f"Selected {len(ids)} recommended good option(s) — adjust freely or click Download!")

        def _sel_all() -> None:
            ids = list(ptree.get_children())
            ptree.selection_set(ids)
            pl_status_var.set(f"Selected all {len(ids)} visible track(s).")

        def _open_browser() -> None:
            sels = _selected_tracks()
            if not sels:
                pl_status_var.set("Select a track first to open it in YouTube Music.")
                return
            webbrowser.open(sels[0].get("music_url") or sels[0].get("url"))

        def _pick_dest() -> None:
            d = filedialog.askdirectory(parent=win, title="Choose folder to save downloaded playlist tracks", initialdir=dest_var.get() or None)
            if d:
                dest_var.set(d)

        def _do_fetch(_e=None) -> None:
            raw_u = url_var.get().strip()
            if not raw_u:
                messagebox.showinfo(APP_NAME, "Paste a YouTube Music or YouTube playlist URL first.", parent=win)
                return
            fetch_btn.configure(state="disabled")
            pl_status_var.set("Fetching playlist tracks…")

            def _prog(msg: str) -> None:
                def _u(m_=msg):
                    if win.winfo_exists():
                        pl_status_var.set(m_)
                self.root.after(0, _u)

            pl_cancel_ev.clear()
            pl_cancel_btn.configure(state="normal")

            def work(_d):
                return pli.fetch_playlist(raw_u, auto_install_ytdlp=True, progress=_prog, cancel_event=pl_cancel_ev)

            def after(res):
                if not win.winfo_exists():
                    return
                fetch_btn.configure(state="normal")
                pl_cancel_btn.configure(state="disabled")
                pstate["playlist_title"] = res["title"]
                pstate["raw_tracks"] = res["tracks"]
                dest_var.set(pli.default_import_folder(res["title"]))
                pstate["hist"] = pli.load_playlist_history()
                rec_cb.configure(values=[f"{h['title'][:36]} ({h.get('count', '?')})" for h in pstate["hist"]])
                _rerank_and_show()
                _sel_good()

            def _run_fetch():
                try:
                    res = work(None)
                    self.root.after(0, lambda r_=res: after(r_))
                except jobs.Cancelled:
                    def _c():
                        if win.winfo_exists():
                            fetch_btn.configure(state="normal")
                            pl_cancel_btn.configure(state="disabled")
                            pl_status_var.set("Playlist fetch cancelled.")
                    self.root.after(0, _c)
                except Exception as exc:
                    def _err(e=str(exc)):
                        if win.winfo_exists():
                            fetch_btn.configure(state="normal")
                            pl_cancel_btn.configure(state="disabled")
                            pl_status_var.set(f"Fetch failed: {e}")
                            messagebox.showerror(APP_NAME, e, parent=win)
                    self.root.after(0, _err)

            threading.Thread(target=_run_fetch, daemon=True).start()

        def _download_sel(*, add_to_cpy: bool) -> None:
            sels = _selected_tracks()
            if not sels:
                messagebox.showinfo(APP_NAME, "Select one or more tracks in the playlist table first (or click '⭐ Select Good Options').", parent=win)
                return
            dest = dest_var.get().strip() or pli.default_import_folder(pstate["playlist_title"])
            pl_cancel_ev.clear()
            dl_lib_btn.configure(state="disabled")
            dl_cpy_btn.configure(state="disabled")
            pl_cancel_btn.configure(state="normal")

            def _prog(done, tot, msg):
                def _u(m_=msg):
                    if win.winfo_exists():
                        pl_status_var.set(m_)
                self.root.after(0, _u)

            def _bg():
                try:
                    res = pli.download_playlist_tracks(
                        sels, dest, add_to_copyright_queue=add_to_cpy, index_audio_dna=True, progress=_prog, cancel_event=pl_cancel_ev,
                    )
                    def _done():
                        if win.winfo_exists():
                            dl_lib_btn.configure(state="normal")
                            dl_cpy_btn.configure(state="normal")
                            pl_cancel_btn.configure(state="disabled")
                            _rerank_and_show()
                            msg = (
                                f"Done! Downloaded {len(res['downloaded'])} new track(s)"
                                + (f", reused {len(res['reused_local'])} already on PC" if res["reused_local"] else "")
                                + (" & added to Copyright Test Queue!" if add_to_cpy else " & indexed Audio DNA!")
                            )
                            pl_status_var.set(msg)
                        if on_imported:
                            try:
                                on_imported(res)
                            except Exception:
                                pass
                        self.log(f"Playlist import: {len(res['downloaded'])} downloaded, {len(res['reused_local'])} local -> {res['dest_dir']}\n")
                        par = win if win.winfo_exists() else self.root
                        err_note = f"\n\nSkipped/errors ({len(res['errors'])}):\n" + "\n".join(res["errors"][:5]) if res["errors"] else ""
                        messagebox.showinfo(
                            APP_NAME,
                            f"Imported {len(res['all_ready'])} song(s)!\n\n"
                            f"Downloaded: {len(res['downloaded'])}\n"
                            f"Already on PC (reused): {len(res['reused_local'])}\n"
                            f"Folder: {res['dest_dir']}"
                            + ("\n\nAll selected tracks have been added to your Copyright Test Queue!" if add_to_cpy else "")
                            + err_note,
                            parent=par,
                        )
                    self.root.after(0, _done)
                except jobs.Cancelled:
                    def _c():
                        if win.winfo_exists():
                            dl_lib_btn.configure(state="normal")
                            dl_cpy_btn.configure(state="normal")
                            pl_cancel_btn.configure(state="disabled")
                            pl_status_var.set("Download cancelled.")
                    self.root.after(0, _c)
                except Exception as exc:
                    def _err(e=str(exc)):
                        if win.winfo_exists():
                            dl_lib_btn.configure(state="normal")
                            dl_cpy_btn.configure(state="normal")
                            pl_cancel_btn.configure(state="disabled")
                            pl_status_var.set(f"Download error: {e}")
                        messagebox.showerror(APP_NAME, e, parent=win if win.winfo_exists() else self.root)
                    self.root.after(0, _err)

            threading.Thread(target=_bg, daemon=True).start()

        def _pl_context_menu(ev) -> None:
            iid = ptree.identify_row(ev.y)
            if iid and iid not in ptree.selection():
                ptree.selection_set(iid)
            sels = _selected_tracks()
            if not sels:
                return
            first = sels[0]
            menu = tk.Menu(win, tearoff=0)
            menu.add_command(label="🌐 Open in YouTube Music (Listen)", command=_open_browser)
            menu.add_separator()
            menu.add_command(label=f"⬇ Download Selected ({len(sels)}) → Library", command=lambda: _download_sel(add_to_cpy=False))
            menu.add_command(label=f"⬇ Download Selected ({len(sels)}) + Add to Copyright Test", command=lambda: _download_sel(add_to_cpy=True))
            if first.get("already_local") and first.get("local_path"):
                menu.add_separator()
                menu.add_command(label="▶ Play Local Copy (Full)", command=lambda: mm.preview_track(first["local_path"], start_sec=0.0, duration_sec=None))
                menu.add_command(label="➕ Add Local Copy to Copyright Queue", command=lambda: (cpy.add_to_queue([first["local_path"]]), on_imported and on_imported({})))
            try:
                menu.tk_popup(ev.x_root, ev.y_root)
            finally:
                menu.grab_release()

        def _on_pick_recent(_e=None) -> None:
            i = rec_cb.current()
            if 0 <= i < len(pstate["hist"]):
                url_var.set(pstate["hist"][i]["url"])
                _do_fetch()

        fetch_btn.configure(command=_do_fetch)
        url_ent.bind("<Return>", _do_fetch)
        rec_cb.bind("<<ComboboxSelected>>", _on_pick_recent)
        vibe_cb.bind("<<ComboboxSelected>>", _rerank_and_show)
        q_var.trace_add("write", _refresh_table)
        for bv in (good_only_var, hide_local_var, hide_mix_var):
            bv.trace_add("write", _refresh_table)
        ptree.bind("<Double-1>", lambda _e: _open_browser())
        ptree.bind("<Button-3>", _pl_context_menu)
        add_button_tips(win)

    def _open_music_folders_organize_dialog(self, *, parent=None, on_changed=None) -> None:
        """Manage ignored local music folders and safely organize the music library (Hardlink Mirror / Copy / Reversible Move)."""
        from . import music_match as mm, music_organizer as morg

        owner = parent if (parent is not None and parent.winfo_exists()) else self.root
        win = tk.Toplevel(owner)
        win.title("Music Folders & Library Organizer")
        win.transient(owner)
        win.geometry("1040x670")
        win.minsize(860, 560)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        outer = ttk.Frame(win, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(0, weight=1)

        nb = ttk.Notebook(outer)
        nb.grid(row=0, column=0, sticky="nsew", pady=(0, 6))

        # ── TAB 1: Local Music Folders & Ignored Folders ──
        t_fld = ttk.Frame(nb, padding=10)
        t_fld.columnconfigure(0, weight=1)
        t_fld.rowconfigure(1, weight=1)
        nb.add(t_fld, text="📁 Local Music Folders & Ignored Folders")

        ttk.Label(
            t_fld,
            text="Ignore any local music folder (e.g. Mainstream Music, a game OST, or a Soulseek dump) to hide its songs across "
                 "Suggest Music, Copyright Test, Smart Batch Test, and Master Plan — without deleting or moving a single file on disk!",
            wraplength=980,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        ftwrap = ttk.Frame(t_fld)
        ftwrap.grid(row=1, column=0, sticky="nsew", pady=(0, 6))
        ftwrap.columnconfigure(0, weight=1)
        ftwrap.rowconfigure(0, weight=1)
        ftree = ttk.Treeview(ftwrap, columns=("folder", "tracks", "status", "path"), show="headings", height=16, selectmode="extended")
        for cid, hd, w, anc, st in (
            ("folder", "Music Folder", 330, "w", True),
            ("tracks", "Songs", 64, "e", False),
            ("status", "Status", 130, "center", False),
            ("path", "Full Path", 340, "w", True),
        ):
            ftree.heading(cid, text=hd)
            ftree.column(cid, width=w, anchor=anc, stretch=st)
        ftree.grid(row=0, column=0, sticky="nsew")
        fsb = ttk.Scrollbar(ftwrap, orient="vertical", command=ftree.yview)
        fsb.grid(row=0, column=1, sticky="ns")
        ftree.configure(yscrollcommand=fsb.set)

        fstate = {"rows": []}

        def _refresh_folders() -> None:
            rows = morg.list_music_folders_tree()
            fstate["rows"] = rows
            ftree.delete(*ftree.get_children())
            ftree.tag_configure("ign", foreground="#f85149" if _DARK_ACTIVE else "#b91c1c")
            ftree.tag_configure("act", foreground="#3fb950" if _DARK_ACTIVE else "#1b6b3a")
            for i, r in enumerate(rows):
                tags = ("ign",) if r["ignored"] else ("act",)
                ftree.insert("", "end", iid=str(i), values=(
                    r["display"], str(r["total_tracks"]), r["status_label"], r["path"],
                ), tags=tags)
            n_ign = sum(1 for r in rows if r["ignored_direct"])
            f_status_var.set(f"{len(rows)} folder(s) listed · {n_ign} folder(s) directly ignored.")

        def _sel_folder_paths() -> list[str]:
            return [
                fstate["rows"][int(i)]["path"]
                for i in ftree.selection()
                if str(i).isdigit() and int(i) < len(fstate["rows"])
            ]

        def _toggle_ign_sel(ignore_flag: bool) -> None:
            sels = _sel_folder_paths()
            if not sels:
                messagebox.showinfo(APP_NAME, "Select one or more folders in the list first.", parent=win)
                return
            mm.set_folder_ignored(sels, ignored=ignore_flag)
            _refresh_folders()
            _refresh_org_preview()
            if on_changed:
                try:
                    on_changed()
                except Exception:
                    pass
            f_status_var.set(f"{'Ignored' if ignore_flag else 'Restored'} {len(sels)} folder(s)!")

        def _add_ign_custom() -> None:
            d = filedialog.askdirectory(parent=win, title="Choose a local music folder to ignore")
            if not d:
                return
            mm.set_folder_ignored([d], ignored=True)
            _refresh_folders()
            _refresh_org_preview()
            if on_changed:
                try:
                    on_changed()
                except Exception:
                    pass

        def _add_music_root() -> None:
            d = filedialog.askdirectory(parent=win, title="Choose a music root folder to add")
            if not d:
                return
            prefs = mm.load_prefs()
            roots = list(prefs.get("folders") or mm.default_music_folders())
            if all(os.path.normcase(os.path.abspath(x)) != os.path.normcase(os.path.abspath(d)) for x in roots):
                roots.append(os.path.abspath(d))
                prefs["folders"] = roots
                mm.save_prefs(prefs)
            _refresh_folders()

        fbtns = ttk.Frame(t_fld)
        fbtns.grid(row=2, column=0, sticky="ew")
        ttk.Button(fbtns, text="🙈 Ignore Folder(s)", command=lambda: _toggle_ign_sel(True)).pack(side="left", padx=(0, 4))
        ttk.Button(fbtns, text="✅ Un-ignore Folder(s)", command=lambda: _toggle_ign_sel(False)).pack(side="left", padx=(0, 8))
        ttk.Button(fbtns, text="+ Ignore Any Folder…", command=_add_ign_custom).pack(side="left", padx=(0, 4))
        ttk.Button(fbtns, text="+ Add Music Root…", command=_add_music_root).pack(side="left", padx=(0, 8))
        f_status_var = tk.StringVar(value="")
        ttk.Label(fbtns, textvariable=f_status_var, foreground=pal.get("muted", "#5b687c")).pack(side="right")
        ftree.bind("<Double-1>", lambda _e: _toggle_ign_sel(not (fstate["rows"][int(ftree.selection()[0])]["ignored_direct"] if ftree.selection() else False)))

        # ── TAB 2: Organize Music Library ──
        t_org = ttk.Frame(nb, padding=10)
        t_org.columnconfigure(0, weight=1)
        t_org.rowconfigure(2, weight=1)
        nb.add(t_org, text="🗂 Organize All Music")

        ocfg = ttk.LabelFrame(t_org, text="Organization Options (Preview first — 100% safe)", padding=8)
        ocfg.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ocfg.columnconfigure(1, weight=1)

        ttk.Label(ocfg, text="Organize by:").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=3)
        sch_labels = [lbl for _, lbl in morg.ORGANIZE_SCHEMES]
        sch_ids = [sid for sid, _ in morg.ORGANIZE_SCHEMES]
        sch_var = tk.StringVar(value=sch_labels[0])
        sch_cb = ttk.Combobox(ocfg, textvariable=sch_var, state="readonly", values=sch_labels)
        sch_cb.grid(row=0, column=1, columnspan=2, sticky="ew", pady=3)

        ttk.Label(ocfg, text="File mode:").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=3)
        mode_labels = [lbl for _, lbl in morg.ORGANIZE_MODES]
        mode_ids = [mid for mid, _ in morg.ORGANIZE_MODES]
        mode_var = tk.StringVar(value=mode_labels[0])
        mode_cb = ttk.Combobox(ocfg, textvariable=mode_var, state="readonly", values=mode_labels)
        mode_cb.grid(row=1, column=1, columnspan=2, sticky="ew", pady=3)

        ttk.Label(ocfg, text="Output folder:").grid(row=2, column=0, sticky="w", padx=(0, 6), pady=3)
        out_var = tk.StringVar(value=morg.default_organized_dir("vibe"))
        ttk.Entry(ocfg, textvariable=out_var).grid(row=2, column=1, sticky="ew", padx=(0, 6), pady=3)
        ttk.Button(ocfg, text="Browse…", command=lambda: _pick_out_dir()).grid(row=2, column=2, pady=3)

        ochk = ttk.Frame(ocfg)
        ochk.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        skip_ign_var = tk.BooleanVar(value=True)
        dedupe_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(ochk, text="Skip ignored folders & ignored songs", variable=skip_ign_var).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(ochk, text="Skip duplicate songs (keeps highest-quality FLAC/WAV copy)", variable=dedupe_var).pack(side="left", padx=(0, 12))
        ttk.Button(ochk, text="Preview Organization", command=lambda: _refresh_org_preview()).pack(side="right")

        org_sum_var = tk.StringVar(value="")
        ttk.Label(t_org, textvariable=org_sum_var, font=("Segoe UI", 9, "bold")).grid(row=1, column=0, sticky="w", pady=(0, 4))

        otwrap = ttk.Frame(t_org)
        otwrap.grid(row=2, column=0, sticky="nsew", pady=(0, 6))
        otwrap.columnconfigure(0, weight=1)
        otwrap.rowconfigure(0, weight=1)
        otree = ttk.Treeview(otwrap, columns=("title", "from_f", "to_f", "vibe", "yt", "action"), show="headings", height=13)
        for cid, hd, w, anc, st in (
            ("title", "Song Title", 220, "w", True),
            ("from_f", "Current Folder", 150, "w", False),
            ("to_f", "→ Organized Folder", 220, "w", True),
            ("vibe", "Vibe", 74, "center", False),
            ("yt", "YouTube", 96, "center", False),
            ("action", "Action", 110, "center", False),
        ):
            otree.heading(cid, text=hd)
            otree.column(cid, width=w, anchor=anc, stretch=st)
        otree.grid(row=0, column=0, sticky="nsew")
        osb = ttk.Scrollbar(otwrap, orient="vertical", command=otree.yview)
        osb.grid(row=0, column=1, sticky="ns")
        otree.configure(yscrollcommand=osb.set)

        ostate = {"plan": None}

        def _scheme_id() -> str:
            i = sch_cb.current()
            return sch_ids[i] if 0 <= i < len(sch_ids) else "vibe"

        def _mode_id() -> str:
            i = mode_cb.current()
            return mode_ids[i] if 0 <= i < len(mode_ids) else "hardlink"

        def _pick_out_dir() -> None:
            d = filedialog.askdirectory(parent=win, title="Choose destination folder for organized music", initialdir=out_var.get() or None)
            if d:
                out_var.set(d)
                _refresh_org_preview()

        def _on_scheme_change(*_a) -> None:
            out_var.set(morg.default_organized_dir(_scheme_id()))
            _refresh_org_preview()

        def _refresh_org_preview(*_a) -> None:
            plan = morg.plan_music_organization(
                scheme=_scheme_id(),
                mode=_mode_id(),
                target_dir=out_var.get().strip(),
                skip_ignored=bool(skip_ign_var.get()),
                dedupe=bool(dedupe_var.get()),
            )
            ostate["plan"] = plan
            otree.delete(*otree.get_children())
            otree.tag_configure("dup", foreground="#f59e0b" if _DARK_ACTIVE else "#9a6700")
            for idx_i, it in enumerate(plan["items"][:500]):
                act_lbl = {
                    "hardlink": "🔗 Hardlink",
                    "copy": "📋 Copy",
                    "move": "🚚 Move",
                    "skip_duplicate": "⏭ Skip Dup",
                    "already_there": "✓ In place",
                }.get(it["action"], it["action"])
                tags = ("dup",) if it["action"] == "skip_duplicate" else ()
                otree.insert("", "end", iid=str(idx_i), values=(
                    it["title"], it["note"], it["rel_folder"], it["vibe"].title(), it["copyright_label"], act_lbl,
                ), tags=tags)
            extra = f" (showing first 500 of {len(plan['items'])})" if len(plan["items"]) > 500 else ""
            org_sum_var.set(
                f"Ready: {plan['active_count']} track(s) → {len(plan['folder_counts'])} organized folder(s)  ·  "
                f"{plan['duplicate_count']} duplicate(s) skipped  ·  {plan['ignored_count']} ignored{extra}"
            )

        def _apply_org() -> None:
            plan = ostate.get("plan")
            if not plan or plan["active_count"] == 0:
                messagebox.showinfo(APP_NAME, "No tracks to organize in the current preview.", parent=win)
                return
            m_id = plan["mode"]
            if m_id == "move":
                if not messagebox.askyesno(
                    APP_NAME,
                    f"Move {plan['active_count']} music file(s) into:\n{plan['target_dir']}?\n\n"
                    "MCSM will automatically update its music index & copyright verdicts and save a 1-click Undo manifest. "
                    "(Tip: choose 'Smart Mirror via Hardlinks' instead if you want to leave original paths untouched for MusicBee/Flashback.)",
                    parent=win,
                ):
                    return

            org_cancel_ev.clear()
            org_cancel_btn.configure(state="normal")

            def _prog(done, tot, msg):
                def _u(m_=msg):
                    if win.winfo_exists():
                        org_sum_var.set(m_)
                self.root.after(0, _u)

            def _bg():
                try:
                    res = morg.apply_music_organization(plan, progress=_prog, cancel_event=org_cancel_ev)
                    def _ok():
                        if win.winfo_exists():
                            org_cancel_btn.configure(state="disabled")
                            _refresh_folders()
                            _refresh_org_preview()
                            if res.get("cancelled"):
                                org_sum_var.set(f"Cancelled after {res['done']} track(s).")
                                return
                            org_sum_var.set(
                                f"Done! Organized {res['done']} track(s) ({res['linked']} hardlinked, {res['copied']} copied, {res['moved']} moved)."
                            )
                        if on_changed:
                            try:
                                on_changed()
                            except Exception:
                                pass
                        self.log(f"Organized {res['done']} music tracks into {res['target_dir']}\n")
                        par = win if win.winfo_exists() else self.root
                        if messagebox.askyesno(
                            APP_NAME,
                            f"Music library organized!\n\n"
                            f"Folder: {res['target_dir']}\n"
                            f"Processed: {res['done']} track(s) ({res['linked']} hardlinks, {res['copied']} copies, {res['moved']} moves)\n"
                            f"Duplicates skipped: {res['duplicates_skipped']}\n"
                            f"Index guide written: README - Music Index.txt\n\n"
                            "Open the organized folder in Explorer now?",
                            parent=par,
                        ):
                            show_in_folder(res["readme"])
                    self.root.after(0, _ok)
                except Exception as exc:
                    def _er(e=str(exc)):
                        if win.winfo_exists():
                            org_cancel_btn.configure(state="disabled")
                        messagebox.showerror(APP_NAME, e, parent=win if win.winfo_exists() else self.root)
                    self.root.after(0, _er)

            threading.Thread(target=_bg, daemon=True).start()

        def _do_undo() -> None:
            if not os.path.isfile(morg.undo_manifest_path()):
                messagebox.showinfo(APP_NAME, "No previous in-place Move organization found to undo.", parent=win)
                return
            if not messagebox.askyesno(APP_NAME, "Restore all files from your last in-place Move back to their original folders?", parent=win):
                return
            try:
                res = morg.undo_last_move()
                _refresh_folders()
                _refresh_org_preview()
                if on_changed:
                    on_changed()
                messagebox.showinfo(APP_NAME, f"Restored {res['restored']} file(s) back to their original locations!", parent=win)
            except Exception as exc:
                messagebox.showerror(APP_NAME, str(exc), parent=win)

        org_cancel_ev = threading.Event()
        obtn = ttk.Frame(t_org)
        obtn.grid(row=3, column=0, sticky="ew")
        ttk.Button(obtn, text="🗂 Apply Organization", command=_apply_org).pack(side="left", padx=(0, 6))
        ttk.Button(obtn, text="↩ Undo Last Move", command=_do_undo).pack(side="left", padx=(0, 6))
        ttk.Button(obtn, text="📂 Open Organized Folder", command=lambda: os.path.isdir(out_var.get()) and show_in_folder(out_var.get())).pack(side="left")

        foot = ttk.Frame(outer)
        foot.grid(row=1, column=0, sticky="ew")
        org_cancel_btn = ttk.Button(foot, text="⏹ Cancel", state="disabled", command=lambda: (org_cancel_ev.set(), org_sum_var.set("Cancelling…")))
        org_cancel_btn.pack(side="right", padx=(6, 6))
        ttk.Button(foot, text="Close", command=lambda: (org_cancel_ev.set(), win.destroy())).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", lambda: (org_cancel_ev.set(), win.destroy()))

        sch_cb.bind("<<ComboboxSelected>>", _on_scheme_change)
        mode_cb.bind("<<ComboboxSelected>>", _refresh_org_preview)
        skip_ign_var.trace_add("write", _refresh_org_preview)
        dedupe_var.trace_add("write", _refresh_org_preview)

        _refresh_folders()
        _refresh_org_preview()
        add_button_tips(win)

    def _vid_equaliser_dialog(self) -> None:
        """Visual Cross-Clip Volume Equaliser & Loudness Matcher for Flashback Studio recordings."""
        from . import fbpanel
        yr = self.vid_year_var.get() if hasattr(self, "vid_year_var") else "All years"
        rows = [
            r for r in self.fb_panel_rows
            if r.get("has_music") and (yr == "All years" or (r.get("year") or "") == yr)
        ]
        if not rows:
            rows = [r for r in self.fb_panel_rows if r.get("has_music")]
        if not rows:
            messagebox.showinfo(
                APP_NAME,
                "No Flashback recordings have music attached yet.\n\n"
                "Attach a song in Flashback Studio (or inside Flashback -> MCSM -> Music & Beats), "
                "then open Volume Equaliser to compare & balance loudness across clips!",
            )
            return

        rows.sort(key=lambda r: (
            0 if int(r.get("seq_order") or 0) > 0 else 1,
            int(r.get("seq_order") or 0),
            r.get("sort_ts") or 0.0,
            (r.get("name") or "").lower(),
        ))

        # Ensure every song has measured source RMS/Peak dB (ffmpeg fallback if WAV missing)
        items: list[dict] = []
        for r in rows:
            doc = fbpanel.read_panel(r["flashback"], r["uuid"])
            songs = [s for s in (doc.get("songs") or []) if isinstance(s, dict)]
            mus = songs[0] if songs else (doc.get("music") if isinstance(doc.get("music"), dict) else None)
            info = fbpanel.song_loudness_info(mus, allow_ffmpeg=True)
            items.append({"row": r, "info": info})

        win = tk.Toplevel(self.root)
        win.title("Volume Equaliser & Loudness Matcher — Flashback Recordings")
        win.transient(self.root)
        win.minsize(820, 560)
        win.geometry("920x620")
        self._style_toplevel(win)

        pal = _DARK if getattr(self, "dark_mode", False) else _LIGHT
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(1, weight=1)

        # Row 0: Target loudness bar
        top = ttk.LabelFrame(body, text="Target Loudness (compare & match music volume across all clips)", padding=(8, 6))
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        target_var = tk.DoubleVar(value=-18.0)

        def _set_target(val: float):
            target_var.set(round(val, 1))
            _redraw_meters()

        ttk.Button(top, text="Background (-24 dB)", command=lambda: _set_target(-24.0)).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="Balanced (-18 dB) ★", command=lambda: _set_target(-18.0)).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="Loud (-14 dB)", command=lambda: _set_target(-14.0)).pack(side="left", padx=(0, 10))
        ttk.Label(top, text="Target dB:").pack(side="left", padx=(0, 4))
        tsb = ttk.Spinbox(top, from_=-32.0, to=-8.0, increment=1.0, textvariable=target_var, width=6,
                          command=lambda: _redraw_meters())
        tsb.pack(side="left", padx=(0, 10))
        tsb.bind("<Return>", lambda _e: _redraw_meters())
        ttk.Button(top, text="Equalise selected", command=lambda: _equalise_items([sel_idx[0]])).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="Equalise all to target", command=lambda: _equalise_items(list(range(len(items))))).pack(side="left")

        # Row 1: Scrollable Visual Loudness Meter Canvas
        mframe = ttk.LabelFrame(body, text="Music Loudness Across Clips (click a clip row to edit its Volume & 3-Band EQ)", padding=(6, 4))
        mframe.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        mframe.columnconfigure(0, weight=1)
        mframe.rowconfigure(0, weight=1)

        canvas = tk.Canvas(mframe, background=pal["field"], highlightthickness=1,
                           highlightbackground=pal["border"], height=260)
        csb = ttk.Scrollbar(mframe, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=csb.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        csb.grid(row=0, column=1, sticky="ns")

        # Row 2: Selected clip Volume & 3-Band EQ controls
        ed = ttk.LabelFrame(body, text="Selected Clip Volume & 3-Band Tone Equaliser", padding=(8, 6))
        ed.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        ed.columnconfigure(1, weight=1)

        sel_idx = [0]
        cur_pick = self._vid_selected_panel()
        if cur_pick:
            for idx_i, it in enumerate(items):
                if it["row"]["uuid"] == cur_pick["uuid"] and it["row"]["flashback"] == cur_pick["flashback"]:
                    sel_idx[0] = idx_i
                    break

        sel_lbl_var = tk.StringVar(value="")
        ttk.Label(ed, textvariable=sel_lbl_var, font=("Segoe UI", 9, "bold")).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))

        vol_pct_var = tk.DoubleVar(value=55.0)
        bass_var = tk.DoubleVar(value=0.0)
        mid_var = tk.DoubleVar(value=0.0)
        treble_var = tk.DoubleVar(value=0.0)
        norm_var = tk.BooleanVar(value=False)
        vol_readout_var = tk.StringVar(value="")

        def _preview_selected(*_args):
            if not (0 <= sel_idx[0] < len(items)):
                return
            it = items[sel_idx[0]]
            info = it["info"]
            pct = max(0.0, min(100.0, float(vol_pct_var.get())))
            gain = fbpanel.slider_pct_to_gain(pct)
            norm = bool(norm_var.get())
            src_rms = info.get("src_rms_db")
            src_pk = info.get("src_peak_db")
            if gain <= 0.0005:
                out_rms = out_pk = None
                vol_readout_var.set("0% (Muted)")
            elif src_rms is not None and src_pk is not None:
                import math as _m
                ndb = min(12.0, (20.0 * _m.log10(0.92)) - src_pk) if (norm and src_pk > -60.0) else 0.0
                vdb = 20.0 * _m.log10(gain)
                out_rms = round(src_rms + ndb + vdb, 1)
                out_pk = round(min(0.0, src_pk + ndb + vdb), 1)
                vol_readout_var.set(f"{pct:.0f}%  →  Avg {out_rms:.1f} dB | Peak {out_pk:.1f} dB")
            else:
                import math as _m
                out_rms = out_pk = None
                vol_readout_var.set(f"{pct:.0f}% ({20.0 * _m.log10(gain):+.0f} dB)")
            info["vol_pct"] = pct
            info["volume"] = gain
            info["out_rms_db"] = out_rms
            info["out_peak_db"] = out_pk
            info["normalize"] = norm
            info["eq_bass"] = round(float(bass_var.get()), 1)
            info["eq_mid"] = round(float(mid_var.get()), 1)
            info["eq_treble"] = round(float(treble_var.get()), 1)
            _redraw_meters()

        ttk.Label(ed, text="Volume (%):").grid(row=1, column=0, sticky="w", padx=(0, 6))
        ttk.Scale(ed, from_=0.0, to=100.0, variable=vol_pct_var, command=_preview_selected).grid(row=1, column=1, sticky="ew", padx=(0, 8))
        ttk.Label(ed, textvariable=vol_readout_var, width=32).grid(row=1, column=2, sticky="w", padx=(0, 8))
        ttk.Checkbutton(ed, text="Normalize peaks", variable=norm_var, command=_preview_selected).grid(row=1, column=3, sticky="w")

        eq_row = ttk.Frame(ed)
        eq_row.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(6, 4))
        for ei, (elbl, evar) in enumerate((("Bass (dB):", bass_var), ("Mid (dB):", mid_var), ("Treble (dB):", treble_var))):
            ttk.Label(eq_row, text=elbl).pack(side="left", padx=(0 if ei == 0 else 10, 4))
            ttk.Spinbox(eq_row, from_=-12.0, to=12.0, increment=0.5, textvariable=evar, width=5,
                        command=_preview_selected).pack(side="left")
        ttk.Button(eq_row, text="Reset EQ", command=lambda: (bass_var.set(0.0), mid_var.set(0.0), treble_var.set(0.0), _preview_selected())).pack(side="left", padx=(12, 6))
        ttk.Button(eq_row, text="Apply to clip", command=lambda: _apply_selected()).pack(side="left")

        status_var = tk.StringVar(value="Green = matched to target (±2.5 dB)  |  Blue = quieter than target  |  Orange/Red = louder or near clipping")
        bot = ttk.Frame(body)
        bot.grid(row=3, column=0, sticky="ew")
        ttk.Label(bot, textvariable=status_var, foreground=pal["muted"]).pack(side="left", fill="x", expand=True)
        ttk.Button(bot, text="Close", command=win.destroy).pack(side="right")

        ROW_H = 34
        TOP_PAD = 24

        def _load_editor_for(idx: int):
            if not (0 <= idx < len(items)):
                return
            sel_idx[0] = idx
            r = items[idx]["row"]
            info = items[idx]["info"]
            seq_s = f"{r['seq_label']}  " if int(r.get("seq_order") or 0) > 0 else ""
            sel_lbl_var.set(f"{seq_s}{r['name']}   —   {r.get('music_name') or 'Song'}")
            vol_pct_var.set(float(info.get("vol_pct") or 0.0))
            bass_var.set(float(info.get("eq_bass") or 0.0))
            mid_var.set(float(info.get("eq_mid") or 0.0))
            treble_var.set(float(info.get("eq_treble") or 0.0))
            norm_var.set(bool(info.get("normalize", False)))
            _preview_selected()

        def _db_to_x(db: float, x0: float, x1: float) -> float:
            frac = max(0.0, min(1.0, (db - (-48.0)) / 48.0))
            return x0 + frac * (x1 - x0)

        def _redraw_meters(*_args):
            canvas.delete("all")
            w = max(760, canvas.winfo_width() or 860)
            total_h = TOP_PAD + len(items) * ROW_H + 12
            canvas.configure(scrollregion=(0, 0, w, total_h))

            x_lbl = 10
            x_bar0 = 290
            x_bar1 = max(x_bar0 + 220, w - 210)
            x_val = x_bar1 + 10
            tgt = float(target_var.get())

            # Scale header (-48 dB .. 0 dB)
            for db_tick in (-48, -36, -24, -18, -14, -6, 0):
                xt = _db_to_x(db_tick, x_bar0, x_bar1)
                canvas.create_text(xt, 11, text=f"{db_tick}", fill=pal["muted"], font=("Segoe UI", 8))
                canvas.create_line(xt, TOP_PAD - 2, xt, total_h - 6, fill=pal["border"], dash=(2, 3))

            for idx, it in enumerate(items):
                r = it["row"]
                info = it["info"]
                y0 = TOP_PAD + idx * ROW_H
                y1 = y0 + ROW_H - 2
                ym = (y0 + y1) / 2.0
                if idx == sel_idx[0]:
                    canvas.create_rectangle(2, y0, w - 4, y1, fill=pal["hover"], outline=pal["accent"], width=1)
                seq_s = f"{r['seq_label']} " if int(r.get("seq_order") or 0) > 0 else "   "
                title = (r.get("name") or "")[:32]
                song_s = (r.get("music_name") or "")[:22]
                canvas.create_text(x_lbl, y0 + 10, text=f"{seq_s}{title}", anchor="w",
                                   fill=pal["fg"], font=("Segoe UI", 8, "bold"))
                canvas.create_text(x_lbl + 22, y0 + 23, text=song_s, anchor="w",
                                   fill=pal["muted"], font=("Segoe UI", 7))

                # Bar track background
                canvas.create_rectangle(x_bar0, y0 + 7, x_bar1, y1 - 7, fill=pal["surface"], outline=pal["border"])
                out_rms = info.get("out_rms_db")
                out_pk = info.get("out_peak_db")
                pct = float(info.get("vol_pct") or 0.0)
                if out_rms is not None:
                    diff = out_rms - tgt
                    if (out_pk is not None and out_pk > -1.0) or diff > 3.0:
                        col = pal["err"]
                        tag = f"+{diff:.1f} dB loud" if diff > 0 else "CLIP"
                    elif diff < -3.0:
                        col = pal["accent"]
                        tag = f"{diff:.1f} dB quiet"
                    else:
                        col = pal["ok"]
                        tag = "Balanced ✓"
                    bx = _db_to_x(out_rms, x_bar0, x_bar1)
                    canvas.create_rectangle(x_bar0 + 1, y0 + 8, max(x_bar0 + 3, bx), y1 - 8, fill=col, outline="")
                    if out_pk is not None:
                        px = _db_to_x(out_pk, x_bar0, x_bar1)
                        canvas.create_line(px, y0 + 5, px, y1 - 5, fill="#ffcc44", width=2)
                    canvas.create_text(x_val, ym, text=f"{out_rms:.1f} dB ({pct:.0f}%)  {tag}",
                                       anchor="w", fill=col, font=("Segoe UI", 8, "bold"))
                else:
                    lbl_m = "Muted (0%)" if pct <= 0.5 else f"{pct:.0f}% (no PCM)"
                    canvas.create_text(x_val, ym, text=lbl_m, anchor="w", fill=pal["muted"], font=("Segoe UI", 8))

            # Target vertical dashed line across all rows
            xtgt = _db_to_x(tgt, x_bar0, x_bar1)
            canvas.create_line(xtgt, TOP_PAD - 4, xtgt, total_h - 4, fill="#ffcc44", width=2, dash=(4, 2))
            canvas.create_text(xtgt, 11, text=f"Target {tgt:.0f}", fill="#ffcc44", font=("Segoe UI", 8, "bold"))

        def _on_canvas_click(ev):
            cy = canvas.canvasy(ev.y)
            idx = int((cy - TOP_PAD) // ROW_H)
            if 0 <= idx < len(items):
                _load_editor_for(idx)

        canvas.bind("<Button-1>", _on_canvas_click)
        canvas.bind("<Configure>", _redraw_meters)

        def _apply_selected():
            if not (0 <= sel_idx[0] < len(items)):
                return
            it = items[sel_idx[0]]
            r = it["row"]
            gain = fbpanel.slider_pct_to_gain(vol_pct_var.get())
            try:
                updated = fbpanel.apply_song_equalizer(
                    r["flashback"], r["uuid"],
                    volume=gain,
                    bass=float(bass_var.get()),
                    mid=float(mid_var.get()),
                    treble=float(treble_var.get()),
                    normalize=bool(norm_var.get()),
                )
            except Exception as exc:
                messagebox.showerror(APP_NAME, str(exc), parent=win)
                return
            it["info"] = updated
            self._vid_refresh_panels()
            _redraw_meters()
            status_var.set(f"Applied Volume & EQ to '{r['name']}' → {updated['loudness_label']}.")

        def _equalise_items(indices: list[int]):
            tgt = float(target_var.get())
            ok_n = 0
            skip_n = 0
            for idx in indices:
                if not (0 <= idx < len(items)):
                    continue
                it = items[idx]
                r = it["row"]
                try:
                    updated = fbpanel.apply_song_equalizer(r["flashback"], r["uuid"], target_db=tgt)
                    it["info"] = updated
                    ok_n += 1
                except Exception:
                    skip_n += 1
            self._vid_refresh_panels()
            _load_editor_for(sel_idx[0])
            msg = f"Equalised {ok_n} recording(s) to {tgt:.1f} dB!"
            if skip_n:
                msg += f" ({skip_n} could not be measured)"
            status_var.set(msg)

        _load_editor_for(sel_idx[0])

    def _vid_sync_kf_lyrics_dialog(self, pick: dict) -> None:
        """Align a replay's Flashback keyframes onto its synced music lyrics (auto-backs up edit first)."""
        from . import fbpanel
        win = tk.Toplevel(self.root)
        win.title(f"Sync Keyframes to Lyrics — {pick['name'][:40]}")
        win.transient(self.root)
        win.grab_set()
        self._style_toplevel(win)

        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(
            body,
            text=f"{pick['name']}\nLyrics loaded: {pick.get('lyrics_count', 0)} lines   |   Keyframes: {pick.get('keyframes_detail')}",
            font=("Segoe UI", 9, "bold"), justify="left",
        ).pack(anchor="w", pady=(0, 8))
        ttk.Label(
            body,
            text="Note: Close this replay in Flashback first (or use in-game Flashback -> MCSM -> Music & Beats -> Lyrics -> Sync Keyframes to Lyrics for live syncing with 1-click Undo).",
            foreground="gray", wraplength=440, justify="left",
        ).pack(anchor="w", pady=(0, 10))

        trow = ttk.Frame(body)
        trow.pack(fill="x", pady=(0, 6))
        ttk.Label(trow, text="Keyframe track:").pack(side="left", padx=(0, 6))
        tvar = tk.StringVar(value="CAMERA")
        ttk.Combobox(trow, textvariable=tvar, state="readonly", width=16,
                     values=["CAMERA", "FOV", "CAMERA_SHAKE", "SPEED", "FREEZE", "TIME_OF_DAY", "ALL"]).pack(side="left")

        mrow = ttk.Frame(body)
        mrow.pack(fill="x", pady=(0, 10))
        ttk.Label(mrow, text="Sync mode:").pack(side="left", padx=(0, 6))
        mvar = tk.StringVar(value="snap")
        ttk.Radiobutton(mrow, text="Snap nearest (±2.5s)", variable=mvar, value="snap").pack(side="left", padx=(0, 10))
        ttk.Radiobutton(mrow, text="Match 1:1 in order (KF #1 → Lyric #1)", variable=mvar, value="match").pack(side="left")

        def _go():
            try:
                res = fbpanel.sync_keyframes_to_lyrics(
                    pick["flashback"], pick["uuid"],
                    track_type=tvar.get(), mode=mvar.get(),
                )
            except Exception as exc:
                messagebox.showerror(APP_NAME, str(exc), parent=win)
                return
            win.destroy()
            self._vid_refresh_panels()
            self.vid_status_var.set(
                f"Synced {res['moved']} keyframe(s) across {res['tracks']} track(s) onto {res['lyric_count']} lyric lines!"
            )
            messagebox.showinfo(
                APP_NAME,
                f"Moved {res['moved']} keyframe(s) across {res['tracks']} track(s) onto your synced lyrics.\n\n"
                "(An automatic backup of the previous edit was saved first.)",
            )

        btns = ttk.Frame(body)
        btns.pack(fill="x")
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right")
        ttk.Button(btns, text="Sync keyframes now", command=_go).pack(side="right", padx=(0, 6))

    def _vid_selected_panels(self) -> list[dict]:
        tree = getattr(self, "fb_panel_tree", None)
        if tree is None:
            return []
        sel = [k for k in tree.selection() if not k.startswith("__year__|")]
        by_key = {f"{r['flashback']}|{r['uuid']}": r for r in self.fb_panel_rows}
        return [by_key[k] for k in sel if k in by_key]

    def _vid_export_dialog(self) -> None:
        """Advanced Flashback Export dialog directly from Flashback Studio (single or multi-clip)."""
        from . import fbpanel, montage as mo
        picks = self._vid_selected_panels()
        if not picks:
            messagebox.showinfo(APP_NAME, "Select one or more recordings in Flashback Studio first.")
            return

        # Group check: batch export supports one Flashback instance per launch cleanly
        inst_dirs = {os.path.abspath(p["flashback"]) for p in picks}
        if len(inst_dirs) > 1:
            messagebox.showinfo(
                APP_NAME,
                "Please select recordings from the SAME Minecraft instance to batch-export together "
                "(or export one instance at a time).",
            )
            return

        # Sort multi-selected recordings by saved sequence order so batch exports follow your exact playback order!
        picks.sort(key=lambda r: (
            0 if int(r.get("seq_order") or 0) > 0 else 1,
            int(r.get("seq_order") or 0),
            r.get("sort_ts") or 0.0,
            (r.get("name") or "").lower(),
        ))
        single = len(picks) == 1
        first = picks[0]
        cfg = mo.load_export_config()

        # Default folder matches the replay's year if a year folder exists/makes sense
        yr = (first.get("year") or "").strip()
        vids_root = mo.default_videos_dir()
        default_folder = cfg.get("active_folder") or os.path.join(vids_root, "2025 Montage Clips")
        if yr in ("2025", "2026"):
            yr_dir = os.path.join(vids_root, f"{yr} Montage Clips")
            if os.path.isdir(yr_dir) or yr not in os.path.basename(default_folder):
                default_folder = yr_dir

        win = tk.Toplevel(self.root)
        win.title(f"Advanced Flashback Export — {first['name'][:44]}" if single
                  else f"Advanced Flashback Batch Export ({len(picks)} clips)")
        win.transient(self.root)
        win.grab_set()
        win.minsize(640, 560)
        self._style_toplevel(win)

        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)

        # --- 1. Selected Recording(s) & Live Preflight ---
        pf_box = ttk.LabelFrame(body, text="1. Recording & Double-Check Preflight", padding=(8, 6))
        pf_box.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        pf_box.columnconfigure(0, weight=1)
        if single:
            ttk.Label(pf_box, text=f"{first['name']}   ({first['instance']})",
                      font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
        else:
            ttk.Label(pf_box, text=f"Batch exporting {len(picks)} recordings from {first['instance']}:",
                      font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
        pf_lbl = ttk.Label(pf_box, text="", justify="left", wraplength=600)
        pf_lbl.grid(row=1, column=0, sticky="w", pady=(3, 0))

        # --- 2. Organized Output Folder & Naming ---
        out_box = ttk.LabelFrame(body, text="2. Organized Output Folder & Clip Naming", padding=(8, 6))
        out_box.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        out_box.columnconfigure(1, weight=1)

        folder_var = tk.StringVar(value=default_folder)
        ttk.Label(out_box, text="Clips folder:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Entry(out_box, textvariable=folder_var, width=48).grid(row=0, column=1, sticky="ew", padx=(0, 4))

        def _pick_folder():
            d = filedialog.askdirectory(
                parent=win,
                title="Choose organized Montage Clips folder",
                initialdir=folder_var.get() if os.path.isdir(folder_var.get()) else vids_root,
            )
            if d:
                folder_var.set(d)
                num_var.set(str(fbpanel.next_free_clip_number(d)))
                _refresh_preview()

        ttk.Button(out_box, text="Browse…", command=_pick_folder).grid(row=0, column=2, padx=(0, 4))
        ttk.Button(out_box, text="Open", command=lambda: (os.makedirs(folder_var.get(), exist_ok=True), open_path(folder_var.get()))).grid(row=0, column=3)

        pbar = ttk.Frame(out_box)
        pbar.grid(row=1, column=1, columnspan=3, sticky="w", pady=(4, 4))
        for ylbl in ("2025 Montage Clips", "2026 Montage Clips"):
            ypath = os.path.join(vids_root, ylbl)
            ttk.Button(
                pbar, text=ylbl,
                command=lambda p=ypath: (folder_var.set(p), num_var.set(str(fbpanel.next_free_clip_number(p))), _refresh_preview()),
            ).pack(side="left", padx=(0, 4))

        auto_num_var = tk.BooleanVar(value=bool(cfg.get("auto_number", True)))
        init_num = int(first.get("seq_order") or 0) if int(first.get("seq_order") or 0) > 0 else fbpanel.next_free_clip_number(default_folder)
        num_var = tk.StringVar(value=str(init_num))
        default_slug = fbpanel.sanitize_clip_slug(first.get("note") or first.get("name") or "Clip")
        slug_var = tk.StringVar(value=default_slug)
        overwrite_var = tk.BooleanVar(value=False)

        nrow = ttk.Frame(out_box)
        nrow.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(2, 2))
        ttk.Checkbutton(nrow, text="Auto-number (01_, 02_, …)", variable=auto_num_var,
                        command=lambda: _refresh_preview()).pack(side="left", padx=(0, 6))
        ttk.Label(nrow, text="Start #:").pack(side="left", padx=(0, 3))
        ttk.Spinbox(nrow, from_=1, to=999, textvariable=num_var, width=4,
                    command=lambda: _refresh_preview()).pack(side="left", padx=(0, 4))
        ttk.Button(
            nrow, text="Next free #",
            command=lambda: (num_var.set(str(fbpanel.next_free_clip_number(folder_var.get()))), _refresh_preview()),
        ).pack(side="left", padx=(0, 8))
        if single:
            ttk.Label(nrow, text="Clip name:").pack(side="left", padx=(0, 4))
            ttk.Entry(nrow, textvariable=slug_var, width=22).pack(side="left", fill="x", expand=True)

        preview_var = tk.StringVar(value="")
        preview_lbl = ttk.Label(out_box, textvariable=preview_var, foreground="#1b6b3a", wraplength=590)
        preview_lbl.grid(row=3, column=0, columnspan=4, sticky="w", pady=(3, 0))
        overwrite_chk = ttk.Checkbutton(out_box, text="Allow overwrite existing file(s)", variable=overwrite_var)
        overwrite_chk.grid(row=4, column=0, columnspan=4, sticky="w", pady=(2, 0))

        # --- 3. Advanced Video, Audio & Range Settings ---
        set_box = ttk.LabelFrame(body, text="3. Advanced Video, Audio & Range Settings", padding=(8, 6))
        set_box.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        set_box.columnconfigure(1, weight=1)

        width_var = tk.StringVar(value=str(cfg.get("width", 1920)))
        height_var = tk.StringVar(value=str(cfg.get("height", 1080)))
        fps_var = tk.StringVar(value=str(cfg.get("fps", 60)))
        br_var = tk.StringVar(value=str(cfg.get("bitrate_mbps", 45)))
        max_br_var = tk.BooleanVar(value=False)
        cont_var = tk.StringVar(value=str(cfg.get("container", "MP4")))
        vcodec_var = tk.StringVar(value=str(cfg.get("codec", "H264")))
        acodec_var = tk.StringVar(value=str(cfg.get("audio_codec", "AAC")))
        rec_audio_var = tk.BooleanVar(value=bool(cfg.get("record_audio", True)))
        stereo_var = tk.BooleanVar(value=bool(cfg.get("stereo_audio", True)))
        no_gui_var = tk.BooleanVar(value=bool(cfg.get("no_gui", False)))
        ssaa_var = tk.BooleanVar(value=bool(cfg.get("ssaa", False)))
        rng_var = tk.BooleanVar(value=bool(cfg.get("reset_rng", False)))
        antigap_var = tk.BooleanVar(value=bool(cfg.get("anti_gap_cuts", True)))

        # Detect native display resolution (true physical pixels on Windows)
        nat_w, nat_h = 1920, 1080
        try:
            nat_w = int(self.root.winfo_screenwidth())
            nat_h = int(self.root.winfo_screenheight())
            if os.name == "nt":
                import ctypes as _ct
                try:
                    _ct.windll.shcore.SetProcessDpiAwareness(2)
                except Exception:
                    pass
                sw = int(_ct.windll.user32.GetSystemMetrics(0))
                sh = int(_ct.windll.user32.GetSystemMetrics(1))
                if sw >= 640 and sh >= 360:
                    nat_w, nat_h = sw, sh
        except Exception:
            pass
        nat_w, nat_h = (nat_w // 2) * 2, (nat_h // 2) * 2
        nat_px = nat_w * nat_h
        nat_br = 45 if nat_px <= 1920 * 1080 + 100_000 else (65 if nat_px <= 2560 * 1440 + 200_000 else (75 if nat_px <= 3440 * 1440 + 300_000 else 90))

        # Quality preset pills
        qrow = ttk.Frame(set_box)
        qrow.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))
        ttk.Label(qrow, text="Presets:").pack(side="left", padx=(0, 6))

        def _apply_preset(w, h, f, b):
            width_var.set(str(w)); height_var.set(str(h)); fps_var.set(str(f)); br_var.set(str(b))
            max_br_var.set(False); cont_var.set("MP4"); vcodec_var.set("H264"); ssaa_var.set(False)
            _refresh_preview()

        ttk.Button(qrow, text=f"Native {nat_w}×{nat_h} ({nat_br}m) ★", command=lambda: _apply_preset(nat_w, nat_h, 60, nat_br)).pack(side="left", padx=(0, 4))
        ttk.Button(qrow, text="1080p60 (45m)", command=lambda: _apply_preset(1920, 1080, 60, 45)).pack(side="left", padx=(0, 4))
        ttk.Button(qrow, text="1440p60 (65m)", command=lambda: _apply_preset(2560, 1440, 60, 65)).pack(side="left", padx=(0, 4))
        ttk.Button(qrow, text="4K60 (90m)", command=lambda: _apply_preset(3840, 2160, 60, 90)).pack(side="left", padx=(0, 4))

        # Resolution / FPS / Bitrate row
        vrow1 = ttk.Frame(set_box)
        vrow1.grid(row=1, column=0, columnspan=4, sticky="w", pady=(0, 4))
        ttk.Label(vrow1, text="Resolution:").pack(side="left", padx=(0, 4))
        ttk.Entry(vrow1, textvariable=width_var, width=6).pack(side="left")
        ttk.Label(vrow1, text="×").pack(side="left", padx=2)
        ttk.Entry(vrow1, textvariable=height_var, width=6).pack(side="left", padx=(0, 10))
        ttk.Label(vrow1, text="FPS:").pack(side="left", padx=(0, 4))
        ttk.Combobox(vrow1, textvariable=fps_var, values=["30", "60", "120"], width=5).pack(side="left", padx=(0, 10))
        ttk.Label(vrow1, text="Bitrate (Mbps):").pack(side="left", padx=(0, 4))
        ttk.Combobox(vrow1, textvariable=br_var, values=["30", "45", "65", "90", "120"], width=5).pack(side="left", padx=(0, 8))
        ttk.Checkbutton(vrow1, text="Max bitrate", variable=max_br_var).pack(side="left")

        # Container / Codecs row
        vrow2 = ttk.Frame(set_box)
        vrow2.grid(row=2, column=0, columnspan=4, sticky="w", pady=(0, 4))
        ttk.Label(vrow2, text="Container:").pack(side="left", padx=(0, 4))
        cb_cont = ttk.Combobox(vrow2, textvariable=cont_var, state="readonly",
                               values=["MP4", "MOV", "MKV", "WEBM"], width=7)
        cb_cont.pack(side="left", padx=(0, 10))
        cb_cont.bind("<<ComboboxSelected>>", lambda _e: _refresh_preview())
        ttk.Label(vrow2, text="Video Codec:").pack(side="left", padx=(0, 4))
        ttk.Combobox(vrow2, textvariable=vcodec_var, state="readonly",
                     values=["H264", "H265", "AV1", "VP9", "PRO_RES"], width=9).pack(side="left", padx=(0, 10))
        ttk.Label(vrow2, text="Audio Codec:").pack(side="left", padx=(0, 4))
        ttk.Combobox(vrow2, textvariable=acodec_var, state="readonly",
                     values=["AAC", "MP3", "OPUS", "VORBIS"], width=8).pack(side="left")

        # Audio & Capture flags
        vrow3 = ttk.Frame(set_box)
        vrow3.grid(row=3, column=0, columnspan=4, sticky="w", pady=(0, 4))
        ttk.Checkbutton(vrow3, text="Record Audio", variable=rec_audio_var, command=lambda: _refresh_preview()).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(vrow3, text="Stereo (2ch)", variable=stereo_var).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(vrow3, text="No GUI", variable=no_gui_var, command=lambda: _refresh_preview()).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(vrow3, text="SSAA (slow)", variable=ssaa_var).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(vrow3, text="Reset RNG", variable=rng_var).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(vrow3, text="Anti-Gap Cuts (auto pre-render world)", variable=antigap_var).pack(side="left")

        # Optional Start/End tick override (for single clip)
        start_tick_var = tk.StringVar(value="" if first.get("export_start") is None else str(first["export_start"]))
        end_tick_var = tk.StringVar(value="" if first.get("export_end") is None else str(first["export_end"]))
        if single:
            trow = ttk.Frame(set_box)
            trow.grid(row=4, column=0, columnspan=4, sticky="w", pady=(2, 0))
            ttk.Label(trow, text="Start / End tick:").pack(side="left", padx=(0, 4))
            ttk.Entry(trow, textvariable=start_tick_var, width=8).pack(side="left")
            ttk.Label(trow, text="→").pack(side="left", padx=4)
            ttk.Entry(trow, textvariable=end_tick_var, width=8).pack(side="left", padx=(0, 8))
            ttk.Button(
                trow, text="Use Flashback In/Out",
                command=lambda: (
                    start_tick_var.set("" if first.get("export_start") is None else str(first["export_start"])),
                    end_tick_var.set("" if first.get("export_end") is None else str(first["export_end"])),
                    _refresh_preview(),
                ),
            ).pack(side="left", padx=(0, 4))
            ttk.Button(
                trow, text="Full replay",
                command=lambda: (
                    start_tick_var.set("0"),
                    end_tick_var.set(str(max(1, int(first.get("total_ticks") or 0)))),
                    _refresh_preview(),
                ),
            ).pack(side="left")

        # --- 4. Post-Export Automation ---
        auto_box = ttk.LabelFrame(body, text="4. Automation After Export", padding=(8, 6))
        auto_box.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        handoff_var = tk.BooleanVar(value=bool(cfg.get("auto_handoff_song", True)))
        mark_var = tk.BooleanVar(value=bool(cfg.get("auto_mark_exported", True)))
        ttk.Checkbutton(auto_box, text="Auto-save song continuation at Export Out for the next clip", variable=handoff_var).pack(anchor="w")
        ttk.Checkbutton(auto_box, text="Mark replay 'Exported' & link finished video in Flashback Studio", variable=mark_var).pack(anchor="w")

        def _ext_for_container() -> str:
            return {"MP4": ".mp4", "MOV": ".mov", "MKV": ".mkv", "WEBM": ".webm"}.get(cont_var.get().upper(), ".mp4")

        def _planned_jobs(queue_only: bool = False) -> list[dict]:
            folder = folder_var.get().strip() or default_folder
            ext = _ext_for_container()
            try:
                base_num = max(1, int(num_var.get().strip() or "1"))
            except ValueError:
                base_num = 1
            try:
                w = max(320, int(width_var.get().strip() or "1920"))
                h = max(240, int(height_var.get().strip() or "1080"))
                fps = max(15, int(fps_var.get().strip() or "60"))
                br = max(5, int(br_var.get().strip() or "30"))
            except ValueError:
                w, h, fps, br = 1920, 1080, 60, 30

            jobs = []
            seq_fallback = base_num
            for idx, r in enumerate(picks):
                rp = os.path.join(r["flashback"], "replays", r["file"])
                raw_slug = slug_var.get().strip() if single else (r.get("note") or r.get("name") or f"Clip_{idx + 1}")
                clean = fbpanel.sanitize_clip_slug(raw_slug)
                if auto_num_var.get():
                    r_seq = int(r.get("seq_order") or 0)
                    if single:
                        n = base_num
                    elif r_seq > 0:
                        n = r_seq
                        seq_fallback = max(seq_fallback, r_seq + 1)
                    else:
                        n = seq_fallback
                        seq_fallback += 1
                    fname = f"{clean}{ext}" if re.match(r"^\d{1,3}[_\-]", clean) else f"{n:02d}_{clean}{ext}"
                else:
                    fname = f"{clean}{ext}"
                out_p = os.path.join(folder, fname)
                if single and start_tick_var.get().strip().isdigit() and end_tick_var.get().strip().isdigit():
                    st_t = int(start_tick_var.get().strip())
                    en_t = int(end_tick_var.get().strip())
                else:
                    st_t = int(r["export_start"]) if r.get("export_start") is not None else -1
                    en_t = int(r["export_end"]) if r.get("export_end") is not None else -1
                jobs.append({
                    "replay_path": os.path.abspath(rp),
                    "replay_uuid": r["uuid"],
                    "output_path": os.path.abspath(out_p),
                    "width": w,
                    "height": h,
                    "start_tick": st_t,
                    "end_tick": en_t,
                    "fps": fps,
                    "bitrate_mbps": br,
                    "use_max_bitrate": bool(max_br_var.get()),
                    "container": cont_var.get().upper(),
                    "codec": vcodec_var.get().upper(),
                    "audio_codec": acodec_var.get().upper(),
                    "record_audio": bool(rec_audio_var.get()),
                    "stereo_audio": bool(stereo_var.get()),
                    "no_gui": bool(no_gui_var.get()),
                    "ssaa": bool(ssaa_var.get()),
                    "reset_rng": bool(rng_var.get()),
                    "auto_handoff": bool(handoff_var.get()),
                    "auto_mark_exported": bool(mark_var.get()),
                    "queue_only": bool(queue_only),
                })
            return jobs

        def _refresh_preview(*_args):
            jobs = _planned_jobs()
            existing = [os.path.basename(j["output_path"]) for j in jobs if os.path.exists(j["output_path"])]
            if single:
                p_txt = f"Will save to: {jobs[0]['output_path']}"
            else:
                names = ", ".join(os.path.basename(j["output_path"]) for j in jobs[:4])
                if len(jobs) > 4:
                    names += f", … (+{len(jobs) - 4} more)"
                p_txt = f"Will save {len(jobs)} files into {folder_var.get()}: {names}"
            pal_e = _DARK if getattr(self, "dark_mode", False) else _LIGHT
            if existing:
                p_txt += f"\n⚠ ALREADY EXISTS: {', '.join(existing)} (click 'Next free #' or tick 'Allow overwrite')"
                preview_lbl.configure(foreground=pal_e["err"])
            else:
                preview_lbl.configure(foreground=pal_e["ok"])
            preview_var.set(p_txt)

            # Live preflight double-check lines
            checks: list[str] = []
            has_any_audio = any(p.get("has_music") for p in picks)
            needs_gui = False
            for p in picks:
                doc = fbpanel.read_panel(p["flashback"], p["uuid"])
                if (doc.get("now_playing") or {}).get("enabled") or any(
                    c.get("screen_mode") for c in (doc.get("captions") or []) if isinstance(c, dict)
                ):
                    needs_gui = True
            missing_range = [p["name"] for p in picks if p.get("export_start") is None or p.get("export_end") is None]
            if single and start_tick_var.get().strip().isdigit() and end_tick_var.get().strip().isdigit():
                st_i, en_i = int(start_tick_var.get().strip()), int(end_tick_var.get().strip())
                if en_i > st_i:
                    checks.append(f"✓ Range: ticks {st_i} → {en_i} ({(en_i - st_i) / 20.0:.1f}s)")
                else:
                    checks.append("⚠ End tick must be greater than Start tick!")
            elif not missing_range:
                checks.append(f"✓ Export In/Out set on all {len(picks)} recording(s)" if not single
                              else f"✓ Range: {first.get('export_range_label')}")
            else:
                checks.append(f"⚠ Export In/Out not set on {len(missing_range)} recording(s) (will export full length)")

            if single:
                kf_n = first.get("keyframes_total") or 0
                checks.append(f"✓ Keyframes: {first.get('keyframes_detail')}" if kf_n else "⚠ 0 keyframes (static camera)")
            if not rec_audio_var.get() and has_any_audio:
                checks.append("✗ FIX: Record Audio is OFF — your attached song would be SILENT!")
            elif rec_audio_var.get():
                checks.append(f"✓ Audio: ON ({'Stereo' if stereo_var.get() else 'Mono'} {acodec_var.get()})"
                              + (f" — {first.get('music_name')} [{first.get('song_part_label')}]" if single and first.get("has_music") else ""))
            if no_gui_var.get() and needs_gui:
                checks.append("✗ FIX: 'No GUI' is ON — this will HIDE your Now Playing HUD / On-Screen (2D) texts!")
            elif needs_gui:
                checks.append("✓ Overlays: Now Playing HUD / 2D texts will render cleanly (No GUI = OFF)")
            pf_lbl.configure(text="\n".join(checks))

        for v in (folder_var, num_var, slug_var, start_tick_var, end_tick_var, acodec_var):
            v.trace_add("write", _refresh_preview)
        _refresh_preview()

        # --- Action buttons ---
        btns = ttk.Frame(body)
        btns.grid(row=4, column=0, sticky="ew")

        def _launch(queue_only: bool):
            jobs = _planned_jobs(queue_only=queue_only)
            existing = [os.path.basename(j["output_path"]) for j in jobs if os.path.exists(j["output_path"])]
            if existing and not overwrite_var.get():
                messagebox.showwarning(
                    APP_NAME,
                    f"These files already exist:\n  {', '.join(existing)}\n\n"
                    "Click 'Next free #' to use the next number, or tick 'Allow overwrite existing file(s)'.",
                    parent=win,
                )
                return
            if single and jobs[0]["start_tick"] >= 0 and jobs[0]["end_tick"] >= 0 and jobs[0]["end_tick"] <= jobs[0]["start_tick"]:
                messagebox.showwarning(APP_NAME, "End tick must be greater than Start tick.", parent=win)
                return
            # Persist chosen folder & settings to shared export_config.json (syncs with in-game Export tab!)
            mo.save_export_config({
                "active_folder": os.path.abspath(folder_var.get().strip() or default_folder),
                "active_project": os.path.basename((folder_var.get().strip() or default_folder).rstrip("\\/")),
                "width": jobs[0]["width"],
                "height": jobs[0]["height"],
                "fps": jobs[0]["fps"],
                "bitrate_mbps": jobs[0]["bitrate_mbps"],
                "record_audio": jobs[0]["record_audio"],
                "stereo_audio": jobs[0]["stereo_audio"],
                "no_gui": jobs[0]["no_gui"],
                "ssaa": jobs[0]["ssaa"],
                "reset_rng": jobs[0]["reset_rng"],
                "anti_gap_cuts": bool(antigap_var.get()),
                "auto_number": bool(auto_num_var.get()),
                "auto_handoff_song": jobs[0]["auto_handoff"],
                "auto_mark_exported": jobs[0]["auto_mark_exported"],
            })
            win.destroy()

            def job(_data):
                return fbpanel.trigger_flashback_export(first["flashback"], jobs, instance_name=first["instance"])

            def done(res):
                self.vid_status_var.set(res["message"])
                self.log(res["message"] + "\n")
                self._vid_start_export_watcher(first["flashback"], [j["output_path"] for j in jobs])

            self._run("Starting Flashback export…", job, done, quiet=True)

        ttk.Button(btns, text="▶ Export Now", command=lambda: _launch(False)).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="+ Add to Queue", command=lambda: _launch(True)).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right")

    def _vid_start_export_watcher(self, flashback_dir: str, expected_outputs: list[str]) -> None:
        """Poll the running Flashback instance for live frame progress & refresh the table on completion."""
        self._vid_watch_export = {
            "fb": flashback_dir,
            "outputs": expected_outputs,
            "saw_running": False,
            "ticks": 0,
        }
        self.after(1500, self._vid_poll_export_progress)

    def _vid_poll_export_progress(self) -> None:
        st = getattr(self, "_vid_watch_export", None)
        if not st:
            return
        st["ticks"] += 1
        if st["ticks"] > 600:  # stop polling after ~15 minutes of inactivity
            self._vid_watch_export = None
            return
        from . import flashlink
        link = flashlink.find_link_for_instance(st["fb"], timeout=0.35)
        if link is not None:
            try:
                info = link.status(timeout=0.5)
                exporting = bool(info.get("exporting"))
                pending = int(info.get("pending_exports") or 0)
                prog = info.get("export_progress") or [0, 0]
                out_p = info.get("export_output") or ""
                if exporting:
                    st["saw_running"] = True
                    pct = int(round(100.0 * prog[0] / prog[1])) if len(prog) >= 2 and prog[1] > 0 else 0
                    fn = os.path.basename(out_p) if out_p else "clip"
                    self.vid_status_var.set(f"Exporting {fn}… {pct}% ({prog[0]}/{prog[1]} frames)")
                elif st["saw_running"] and pending == 0:
                    done_ok = [os.path.basename(p) for p in st["outputs"] if os.path.isfile(p) and os.path.getsize(p) > 4096]
                    self._vid_watch_export = None
                    self._vid_refresh_panels()
                    if done_ok:
                        self.vid_status_var.set(f"Export finished: {', '.join(done_ok)} ✓")
                    return
            except OSError:
                pass
        self.after(1500, self._vid_poll_export_progress)

    def _vid_open_flashback(self) -> None:
        """Launch the matching Minecraft version in Prism Launcher and auto-open the selected replay in Flashback."""
        pick = self._vid_selected_panel()
        if not pick:
            messagebox.showinfo(APP_NAME, "Select a replay in the table first.")
            return
        from . import fbpanel

        def job(_data):
            res = fbpanel.open_in_flashback(pick["flashback"], pick["file"], instance_name=pick["instance"])
            print(res["message"])
            return res

        def done(res):
            self.vid_status_var.set(res["message"])

        self._run(f"Opening '{pick['name']}' in {pick['instance']}…", job, done)

    def _vid_continue_handoff(self) -> None:
        """Attach the saved song continuation from the previous clip onto the selected replay (Safe Copy)."""
        pick = self._vid_selected_panel()
        if not pick:
            messagebox.showinfo(APP_NAME, "Select a replay in the table first.")
            return
        from . import fbpanel
        handoff = fbpanel.read_music_handoff()
        if not handoff:
            messagebox.showinfo(APP_NAME, "No saved song continuation found yet.\n\nSplit or cut a song inside Flashback first!")
            return
        fb_dir, uid, label = pick["flashback"], pick["uuid"], pick["name"]
        if not pick["copy"]:
            ans = messagebox.askyesno(
                APP_NAME,
                f"'{label}' is an ORIGINAL replay.\n\n"
                "Make a Safe Copy first and continue the song on that copy?",
            )
            if not ans:
                return

        def job(data):
            nonlocal uid, label
            if not pick["copy"]:
                cp = fbpanel.make_safe_copy(fb_dir, uid, label="edit", data=data)
                uid = cp["uuid"]
                label = cp["name"]
            return fbpanel.attach_handoff_to_copy(fb_dir, uid)

        def done(res):
            sec = float(res["offset"])
            self.vid_status_var.set(
                f"Continued '{res['name']}' @ {int(sec // 60)}:{sec % 60:04.1f} onto '{label}'! Click '▶ Open in Flashback'."
            )
            self._vid_refresh_panels()

        self._run(f"Continuing song onto {label}…", job, done)

    def _vid_sync_panel(self) -> None:
        """Write server events & moments sidecars for every replay in all Flashback folders."""
        if not self.data:
            messagebox.showinfo(APP_NAME, "Load a server or library world first (top bar).")
            return
        from . import fbpanel

        def job(data):
            return fbpanel.write_all(data)

        def done(res):
            self.vid_status_var.set(
                f"Flashback panel updated for {res['written']} replay(s)"
                + (f" ({res['unknown']} not in loaded server)" if res.get("unknown") else "") + ".")
            self._vid_refresh_panels()

        self._run("Syncing events to Flashback…", job, done)

    def _vid_make_copy(self) -> None:
        """Duplicate the selected Flashback replay into a safe MCSM copy (never touching the original)."""
        pick = self._vid_selected_panel()
        if not pick:
            messagebox.showinfo(APP_NAME, "Select a replay in the table first.")
            return
        from . import fbpanel

        def job(data):
            res = fbpanel.make_safe_copy(pick["flashback"], pick["uuid"], label="edit", data=data)
            print(f"Created safe copy '{res['name']}' ({res['file']}) in {pick['instance']}")
            return res

        def done(res):
            self.vid_status_var.set(f"Created safe copy '{res['name']}' in {pick['instance']}. Open this copy in Flashback!")
            self._vid_refresh_panels()

        self._run(f"Making safe copy of {pick['name']}…", job, done)

    def _vid_delete_copy(self) -> None:
        """Delete one or more selected Safe Copies from Flashback (refuses to delete Originals)."""
        tree = getattr(self, "fb_panel_tree", None)
        if tree is None or not tree.selection():
            messagebox.showinfo(APP_NAME, "Select one or more Safe Copies in the table first.")
            return
        sel_keys = set(tree.selection())
        picks = [r for r in self.fb_panel_rows if f"{r['flashback']}|{r['uuid']}" in sel_keys]
        originals = [r for r in picks if not r.get("copy")]
        copies = [r for r in picks if r.get("copy")]
        if not copies:
            messagebox.showinfo(APP_NAME, "Original recordings are protected and cannot be deleted here.\n\n"
                                          "Select a 'Safe Copy' row to delete it.")
            return
        preview = "\n".join(f"  • {r['name']} ({r['instance']})" for r in copies[:10])
        if len(copies) > 10:
            preview += f"\n  … and {len(copies) - 10} more"
        extra = f"\n\n({len(originals)} Original replay(s) in your selection will be left untouched.)" if originals else ""
        if not messagebox.askyesno(APP_NAME, f"Delete {len(copies)} Safe Copy recording(s) from Flashback?\n\n"
                                             f"{preview}{extra}\n\n"
                                             "(Close Minecraft first if any of them is open. Your original recordings stay untouched.)"):
            return
        from . import fbpanel
        deleted, errs = 0, []
        for r in copies:
            try:
                fbpanel.delete_safe_copy(r["flashback"], r["uuid"])
                deleted += 1
            except (OSError, ValueError) as exc:
                errs.append(f"{r['name']}: {exc}")
        msg = f"Deleted {deleted} safe copy(s)." + (" Could not delete: " + "; ".join(errs) if errs else "")
        self.vid_status_var.set(msg)
        self.log(msg + "\n")
        self._vid_refresh_panels()

    def _vid_panel_clear_music(self) -> None:
        """Remove the attached song from the selected Flashback replay in the overview table."""
        pick = self._vid_selected_panel()
        if not pick:
            messagebox.showinfo(APP_NAME, "Select a replay in the table first.")
            return
        if not pick["has_music"]:
            messagebox.showinfo(APP_NAME, f"'{pick['name']}' has no song attached.")
            return
        from . import fbpanel
        fbpanel.set_music(pick["flashback"], pick["uuid"], None)
        msg = f"Removed song from '{pick['name']}' ({pick['instance']})."
        self.vid_status_var.set(msg)
        self.log(msg + "\n")
        self._vid_refresh_panels()

    def _vid_panel_music(self) -> None:
        """Attach a song + beat markers to a Flashback replay's MCSM sidecar for export-time playback."""
        from . import fbpanel
        self._vid_refresh_panels()
        replays = self.fb_panel_rows
        if not replays:
            messagebox.showinfo(APP_NAME, "No Flashback replays were found on this PC.")
            return
        song = filedialog.askopenfilename(
            title="Choose a song for Flashback",
            filetypes=[("Audio", "*.mp3 *.wav *.ogg *.flac *.m4a *.aac *.opus"), ("All files", "*.*")])
        if not song:
            return
        pre = self._vid_selected_panel()
        win = tk.Toplevel(self.root)
        win.title("Attach music to Flashback replay")
        win.transient(self.root)
        ttk.Label(win, text=f"Song: {os.path.basename(song)}\nChoose the replay and optional start / song offset:",
                  justify="left").pack(padx=12, pady=(12, 6), anchor="w")
        lb = tk.Listbox(win, width=72, height=min(14, len(replays)))
        pre_idx = 0
        for idx, r in enumerate(replays):
            cur = f"  [current: {r['music_name']}]" if r["has_music"] else ""
            lb.insert("end", f"{r['name']}  ({r['instance']} — {r['file']}){cur}")
            if pre and r["uuid"] == pre["uuid"] and r["flashback"] == pre["flashback"]:
                pre_idx = idx
        lb.selection_set(pre_idx)
        lb.see(pre_idx)
        lb.pack(padx=12, pady=4, fill="both", expand=True)

        opts = ttk.Frame(win)
        opts.pack(padx=12, pady=4, fill="x")
        ttk.Label(opts, text="Starts at video sec:").pack(side="left")
        start_var = tk.StringVar(value=f"{pre['start']:.1f}" if (pre and pre["start"] is not None) else "0.0")
        ttk.Entry(opts, textvariable=start_var, width=8).pack(side="left", padx=(4, 12))
        ttk.Label(opts, text="Skip song intro (sec):").pack(side="left")
        off_var = tk.StringVar(value=f"{pre['offset']:.1f}" if (pre and pre["offset"] is not None) else "0.0")
        ttk.Entry(opts, textvariable=off_var, width=8).pack(side="left", padx=(4, 0))

        def go():
            sel = lb.curselection()
            if not sel:
                return
            pick = replays[sel[0]]
            try:
                start_s = float(start_var.get().strip() or "0")
                off_s = max(0.0, float(off_var.get().strip() or "0"))
            except ValueError:
                messagebox.showerror(APP_NAME, "Start and offset must be numbers (in seconds).", parent=win)
                return
            win.destroy()

            # Always protect original replays: offer to make a safe copy first!
            if not pick.get("copy"):
                make_copy = messagebox.askyesnocancel(
                    APP_NAME,
                    f"'{pick['name']}' is an ORIGINAL replay.\n\n"
                    "Make a safe copy first and attach the song to the copy instead? (Recommended)\n\n"
                    "Yes = Make safe copy & attach song (original stays untouched)\n"
                    "No = Attach to this replay anyway\n"
                    "Cancel = Do nothing")
                if make_copy is None:
                    return
            else:
                make_copy = False

            def job(data):
                target_uid = pick["uuid"]
                target_name = pick["name"]
                if make_copy:
                    copied = fbpanel.make_safe_copy(pick["flashback"], pick["uuid"], label="edit", data=data)
                    target_uid = copied["uuid"]
                    target_name = copied["name"]
                    print(f"Created safe copy '{target_name}' ({copied['file']}) — original untouched")
                entry = fbpanel.set_music(pick["flashback"], target_uid, song, start=start_s, offset=off_s)
                print(f"Attached '{entry['name']}' ({entry['bpm']} BPM, {len(entry['beats'])} beats, "
                      f"start={entry['start']}s, offset={entry['offset']}s) to {target_name} ({pick['instance']})")
                return entry, target_name

            def done(res):
                entry, target_name = res
                self.vid_status_var.set(
                    f"Attached '{entry['name']}' ({entry['bpm']} BPM, {len(entry['beats'])} beats) to {target_name}.")
                self._vid_refresh_panels()

            self._run("Detecting beats & preparing audio for Flashback…", job, done)

        ttk.Button(win, text="Attach song", command=go).pack(pady=(6, 12))

    def _vid_install_link(self) -> None:
        """Copy the version-matched companion mod into the mods folder of Minecraft instance(s) with Flashback."""
        from . import flashlink
        all_jars = flashlink.bundled_mods()
        if not all_jars:
            messagebox.showinfo(APP_NAME, "This copy of the app doesn't include the companion mod (it comes with the "
                                          "installer from GitHub).")
            return
        insts = [i for i in flashlink.instances() if os.path.isdir(i["minecraft"])]
        if not insts:
            messagebox.showinfo(APP_NAME, "No Minecraft instance with Flashback was found.")
            return
        win = tk.Toplevel(self.root)
        win.title("Install the Flashback add-on (mcsm-link)")
        win.transient(self.root)
        ttk.Label(win, text="Tick one or more Minecraft instances to install into. MCSM automatically picks the "
                            "exact build for 1.21.5, 1.21.10, 1.21.11, and 26.1+.",
                  wraplength=520, justify="left").pack(padx=12, pady=(12, 6), anchor="w")
        usable = [i for i in insts if flashlink.bundled_mod(i.get("mc")) is not None]
        checks: list[tuple[dict, tk.BooleanVar]] = []
        for i in insts:
            jar = flashlink.bundled_mod(i.get("mc"))
            have = flashlink.installed_version(i["mods"])
            bundled = os.path.basename(jar)[len(flashlink.MOD_PREFIX):-4] if jar else None
            note = (" — no build bundled for this Minecraft version" if not jar
                    else f" — up to date ({have})" if have == bundled
                    else f" — has older ({have}) -> {bundled}" if have
                    else f" — ready ({bundled})")
            is_fb = "flashback" in (i["name"] or "").lower()
            default_on = bool(jar) and (have != bundled) and (is_fb or len(usable) == 1)
            var = tk.BooleanVar(value=default_on)
            cb = ttk.Checkbutton(win, text=f"{i['name']} (MC {i.get('mc') or '?'}){note}", variable=var)
            if not jar:
                cb.state(["disabled"])
            else:
                checks.append((i, var))
            cb.pack(padx=18, anchor="w")

        # Quick selection helpers
        qrow = ttk.Frame(win)
        qrow.pack(padx=12, pady=(8, 0), anchor="w")

        def _set_sel(mode: str) -> None:
            for inst, var in checks:
                if mode == "all":
                    var.set(True)
                elif mode == "none":
                    var.set(False)
                elif mode == "fb":
                    var.set("flashback" in (inst["name"] or "").lower())

        ttk.Button(qrow, text="Flashback only", command=lambda: _set_sel("fb")).pack(side="left", padx=(0, 4))
        ttk.Button(qrow, text="Select all", command=lambda: _set_sel("all")).pack(side="left", padx=(0, 4))
        ttk.Button(qrow, text="Clear", command=lambda: _set_sel("none")).pack(side="left")

        def go_checked():
            picked = [inst for inst, var in checks if var.get()]
            if not picked:
                messagebox.showinfo(APP_NAME, "Tick at least one instance first.", parent=win)
                return
            names = "\n".join(f"  • {i['name']} (MC {i.get('mc') or '?'}) -> {os.path.basename(flashlink.bundled_mod(i.get('mc')) or '')}"
                              for i in picked)
            if not messagebox.askyesno(APP_NAME, f"Install the matching mcsm-link build into {len(picked)} instance(s)?\n\n"
                                                 f"{names}\n\nClose Minecraft first.", parent=win):
                return
            ok_n, errs = 0, []
            for inst in picked:
                jar = flashlink.bundled_mod(inst.get("mc"))
                try:
                    flashlink.install_mod(inst["mods"], jar, mc=inst.get("mc"))
                    ok_n += 1
                except (OSError, ValueError) as exc:
                    errs.append(f"{inst['name']}: {exc}")
            win.destroy()
            msg = f"Installed mcsm-link into {ok_n} instance(s). Restart Minecraft to load it."
            if errs:
                msg += " Skipped: " + "; ".join(errs)
            self.vid_status_var.set(msg)
            self.log(msg + "\n")

        row = ttk.Frame(win)
        row.pack(padx=12, pady=12, anchor="e")
        ttk.Button(row, text="Install checked", command=go_checked).pack(side="left", padx=4)
        ttk.Button(row, text="Cancel", command=win.destroy).pack(side="left")

    def _vid_world_dir(self) -> str | None:
        from . import library as lib
        if self.data is not None and self.data.library_world:
            return self.data.library_world
        try:
            worlds = lib.list_worlds(self.lib_dir_var.get(), count_recordings=False)
        except OSError:
            worlds = []
        return worlds[0]["path"] if len(worlds) == 1 else None

    def _vid_pick(self) -> None:
        from . import videotext as vt
        p = filedialog.askopenfilename(title="Choose the finished video",
                                       filetypes=[("Videos", "*.mp4 *.mov *.mkv"), ("All files", "*.*")])
        if not p:
            return
        self.vid_var.set(p)
        world = self._vid_world_dir()

        def work(_):
            print("Finding the Flashback edit and recording (the first time reads every recording's id)…")
            return vt.analyse_video(p, world)

        def after(info):
            self.vid_info = info
            m = info["matches"][0] if info["matches"] else None
            still = m.get("still_from") if m else None
            found = (f"Made from '{m['name']}' of {os.path.basename(m['recording'])}." if m and m.get("recording") else
                     ("Its Flashback edit was found, but not the recording (import it into the library)." if m else
                      "No Flashback edit found: only 'on the video' texts and pictures."))
            self.vid_status_var.set(f"{info['duration']:.1f} s, {info['width']}x{info['height']}. {found} "
                                    + (f"The camera stops at {still:.1f} s. " if still is not None else "")
                                    + "Now open the live editor.")

        self._run("Looking at the video", work, after)

    def _vid_subtitles(self) -> None:
        if self.data is None:
            messagebox.showinfo(APP_NAME, "Load your server (or library world) first: the chat and events come "
                                          "from its logs.")
            return
        if not self.vid_var.get():
            messagebox.showinfo(APP_NAME, "Choose a video first.")
            return
        args = self._parse(["video-text"] + self._common_argv() + ["--video", self.vid_var.get()])
        if args is not None:
            self._run("Chat & events as subtitles", lambda d: cli.run_video_text(d, args))

    def _tab_history(self, nb) -> ttk.Frame:
        f = ttk.Frame(nb, padding=8)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=3, minsize=135)

        # Row 0: Fast Native Filter & Search Bar (no browser required!)
        flt = ttk.Frame(f)
        flt.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self.fm_year_var = tk.StringVar(value="All years")
        self.fm_kind_var = tk.StringVar(value="All kinds")
        self.fm_tri_var = tk.StringVar(value="Active (no skip)")
        self.fm_who_var = tk.StringVar(value="Everyone")
        self.fm_ver_var = tk.StringVar(value="Any MC")
        self.fm_fmt_var = tk.StringVar(value="All formats")
        self.fm_prox_var = tk.StringVar(value="Any group")
        self.fm_ord_var = tk.StringVar(value="Oldest first")
        self.fm_search_var = tk.StringVar()
        self.fm_rec_var = tk.BooleanVar(value=True)

        self.fm_year_cb = ttk.Combobox(flt, textvariable=self.fm_year_var, state="readonly", width=9, values=["All years"])
        self.fm_year_cb.pack(side="left", padx=(0, 3))
        self.fm_kind_cb = ttk.Combobox(flt, textvariable=self.fm_kind_var, state="readonly", width=13,
                                       values=["All kinds", "Deaths", "Advancements", "First joins", "Chat",
                                               "Celebrations", "Gatherings", "Markers", "Sad"])
        self.fm_kind_cb.pack(side="left", padx=(0, 3))
        self.fm_tri_cb = ttk.Combobox(flt, textvariable=self.fm_tri_var, state="readonly", width=16,
                                      values=["Active (no skip)", "Unreviewed", "Kept", "Edited in Flashback", "Maybe", "Skipped"])
        self.fm_tri_cb.pack(side="left", padx=(0, 3))
        self.fm_who_cb = ttk.Combobox(flt, textvariable=self.fm_who_var, state="readonly", width=11, values=["Everyone"])
        self.fm_who_cb.pack(side="left", padx=(0, 3))
        self.fm_ver_cb = ttk.Combobox(flt, textvariable=self.fm_ver_var, state="readonly", width=9, values=["Any MC"])
        self.fm_ver_cb.pack(side="left", padx=(0, 3))
        self.fm_fmt_cb = ttk.Combobox(flt, textvariable=self.fm_fmt_var, state="readonly", width=13,
                                      values=["All formats", "Flashback only", "ReplayMod only"])
        self.fm_fmt_cb.pack(side="left", padx=(0, 3))
        self.fm_prox_cb = ttk.Combobox(flt, textvariable=self.fm_prox_var, state="readonly", width=18,
                                       values=["Any group", "Physically close (<48m)", "2+ online at once", "3+ online at once", "Multi-POV (2+ cams)"])
        self.fm_prox_cb.pack(side="left", padx=(0, 3))
        self.fm_ord_cb = ttk.Combobox(flt, textvariable=self.fm_ord_var, state="readonly", width=19,
                                      values=["Oldest first", "Newest first", "Best score",
                                              "Flashback first (Oldest)", "Flashback first (Newest)",
                                              "ReplayMod first (Oldest)", "ReplayMod first (Newest)"])
        self.fm_ord_cb.pack(side="left", padx=(0, 3))
        s_ent = ttk.Entry(flt, textvariable=self.fm_search_var, width=14)
        s_ent.pack(side="left", padx=(0, 4), fill="x", expand=True)
        ttk.Checkbutton(flt, text="Rec only", variable=self.fm_rec_var,
                        command=lambda: (self._fm_apply_filter(), self._save_workspace_context())).pack(side="left", padx=(0, 4))
        ttk.Button(flt, text="Scan", command=self._fm_scan).pack(side="left")

        self.fm_year_cb.bind("<<ComboboxSelected>>", lambda _e: self._fm_on_year_changed())
        for cb in (self.fm_kind_cb, self.fm_tri_cb, self.fm_who_cb, self.fm_ver_cb, self.fm_fmt_cb, self.fm_prox_cb, self.fm_ord_cb):
            cb.bind("<<ComboboxSelected>>", lambda _e: (self._fm_apply_filter(), self._save_workspace_context()))
        self.fm_search_var.trace_add("write", lambda *_: self._fm_apply_filter())

        # Row 1: Native Interactive Visual Timeline Strip (click anywhere to jump!)
        self.fm_canvas = tk.Canvas(f, height=44, bg="#181c24", highlightthickness=1, highlightbackground="#30363d", cursor="hand2")
        self.fm_canvas.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        self.fm_canvas.bind("<Configure>", lambda _e: self._fm_draw_timeline())
        self.fm_canvas.bind("<Button-1>", self._fm_timeline_click)

        # Row 2: Moments Treeview Table
        twrap = ttk.Frame(f)
        twrap.grid(row=2, column=0, sticky="nsew", pady=(0, 4))
        twrap.columnconfigure(0, weight=1)
        twrap.rowconfigure(0, weight=1)
        cols = ("num", "when", "triage", "score", "dur", "title", "players", "mc", "recs", "edit")
        tree = ttk.Treeview(twrap, columns=cols, show="headings", height=7, selectmode="browse")
        for col, heading, w, stretch in (
            ("num", "#", 34, False),
            ("when", "Date & Time", 118, False),
            ("triage", "Status", 108, False),
            ("score", "Score", 44, False),
            ("dur", "Len", 46, False),
            ("title", "Moment", 240, True),
            ("players", "Players", 108, False),
            ("mc", "MC Ver", 74, False),
            ("recs", "Recs", 38, False),
            ("edit", "Edit / Info", 128, False),
        ):
            tree.heading(col, text=heading)
            tree.column(col, width=w, stretch=stretch, anchor="w")
        tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(twrap, orient="vertical", command=tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=sb.set)
        tree.bind("<<TreeviewSelect>>", lambda _e: self._fm_on_select())
        tree.bind("<Double-1>", lambda _e: self._fm_watch_flashback())
        tree.bind("<Return>", lambda _e: self._fm_watch_flashback())
        tree.bind("k", lambda _e: self._fm_set_triage("keep"))
        tree.bind("m", lambda _e: self._fm_set_triage("maybe"))
        tree.bind("s", lambda _e: self._fm_set_triage("skip"))
        tree.bind("c", lambda _e: self._fm_set_triage(None))
        tree.bind("<BackSpace>", lambda _e: self._fm_set_triage(None))
        tree.bind("<Delete>", lambda _e: self._fm_set_triage(None))
        tree.bind("<Button-3>", self._fm_context_menu)
        self.fm_tree = tree

        # Row 3: Rich Moment, Flashback Edit, POV Recording & Discord Detail Preview
        dwrap = ttk.Frame(f)
        dwrap.grid(row=3, column=0, sticky="ew", pady=(0, 4))
        dwrap.columnconfigure(0, weight=1)
        self.fm_detail = tk.Text(dwrap, height=6, wrap="word", state="disabled",
                                 background="#f6f7f9", relief="solid", borderwidth=1, font=("", 9))
        self.fm_detail.grid(row=0, column=0, sticky="ew")
        dsb = ttk.Scrollbar(dwrap, orient="vertical", command=self.fm_detail.yview)
        dsb.grid(row=0, column=1, sticky="ns")
        self.fm_detail.configure(yscrollcommand=dsb.set)

        # Row 4: Native Actions Bar
        acts = ttk.Frame(f)
        acts.grid(row=4, column=0, sticky="ew", pady=(0, 4))
        ttk.Button(acts, text="▶ Watch in Flashback", command=self._fm_watch_flashback).pack(side="left", padx=(0, 5))
        ttk.Button(acts, text="📍 Check Proximity", command=self._fm_check_proximity).pack(side="left", padx=(0, 5))
        ttk.Button(acts, text="⊞ Split-Screen (Multi-POV)…", command=self._open_split_screen_studio).pack(side="left", padx=(0, 5))
        ttk.Button(acts, text="🎬 Re-create…", command=self._fm_recreate_moment).pack(side="left", padx=(0, 5))
        ttk.Button(acts, text="Suggest Music…", command=self._fm_suggest_music).pack(side="left", padx=(0, 5))
        ttk.Button(acts, text="Keep", command=lambda: self._fm_set_triage("keep")).pack(side="left", padx=(0, 3))
        ttk.Button(acts, text="Maybe", command=lambda: self._fm_set_triage("maybe")).pack(side="left", padx=(0, 3))
        ttk.Button(acts, text="Skip", command=lambda: self._fm_set_triage("skip")).pack(side="left", padx=(0, 3))
        ttk.Button(acts, text="Clear status", command=lambda: self._fm_set_triage(None)).pack(side="left", padx=(0, 6))
        ttk.Button(acts, text="+ Send to Montage", command=self._fm_send_to_montage).pack(side="left", padx=(0, 5))
        ttk.Button(acts, text="Export Kept to Flashback", command=self._fm_export_kept).pack(side="left", padx=(0, 6))
        self.fm_count_var = tk.StringVar(value="Load your library world at the top to see moments instantly.")
        ttk.Label(acts, textvariable=self.fm_count_var, foreground="gray").pack(side="left", fill="x", expand=True)

        # Row 5: Optional Browser 3D Map Viewer (kept compact at the bottom; preserves all hist_* attributes)
        bbar = ttk.Frame(f)
        bbar.grid(row=5, column=0, sticky="ew")
        self.hist_replays_var = tk.BooleanVar(value=True)
        self.hist_tracks_var = tk.BooleanVar(value=False)
        self.hist_tracks_dir = tk.StringVar(value=os.path.join(_documents_dir(), "mcsm-live-tracks"))
        self.hist_all_terrain_var = tk.BooleanVar(value=True)
        ttk.Label(bbar, text="Optional 3D Map (browser):", foreground="gray").pack(side="left", padx=(0, 6))
        self.hist_start_btn = self._button(bbar, "Open history viewer", self._history_start)
        self.hist_start_btn.pack(side="left")
        self.hist_open_btn = ttk.Button(bbar, text="Open page", state="disabled",
                                        command=lambda: self.history_url and appwindow.open_page(self.history_url))
        self.hist_open_btn.pack(side="left", padx=4)
        self.hist_stop_btn = ttk.Button(bbar, text="Stop", command=self._history_stop, state="disabled")
        self.hist_stop_btn.pack(side="left", padx=(0, 8))
        ttk.Button(bbar, text="Discord Timeline", command=self._discord_open_timeline).pack(side="left", padx=(0, 8))
        self.hist_status_var = tk.StringVar(value="Keys in table: K = Keep, M = Maybe, S = Skip, C/Del = Clear status, Enter/Double-Click = Watch in Flashback.")
        ttk.Label(bbar, textvariable=self.hist_status_var, foreground="gray").pack(side="left", fill="x", expand=True)

        self.fm_all_moments: list[dict] = []
        self.fm_filtered: list[dict] = []
        self.fm_triage_map: dict[str, dict] = {}
        self.fm_kept_ids: set[str] = set()
        self.fm_edited_map: dict[str, list[dict]] = {}
        self.fm_discord_msgs: list[dict] = []
        self.fm_tl_span: tuple[int, int] = (0, 1)
        return f

    @staticmethod
    def _fm_match_edited_panels(moms: list[dict], panels: list[dict]) -> dict[str, list[dict]]:
        """Map each moment id -> list of Flashback Studio edits/copies that used one of its recordings."""
        from datetime import datetime
        edited_panels = []
        for p in panels or []:
            is_used = bool(
                p.get("copy")
                or p.get("exported_file")
                or str(p.get("status") or "").lower() == "exported"
                or int(p.get("total_keyframes") or 0) > 0
                or p.get("has_music")
                or int(p.get("captions") or 0) > 0
                or int(p.get("markers") or 0) > 0
                or int(p.get("cuts") or 0) > 0
            )
            if is_used:
                edited_panels.append(p)
        if not edited_panels:
            return {}

        by_path: dict[str, list[dict]] = {}
        by_base: dict[str, list[dict]] = {}
        by_dt: dict[str, list[dict]] = {}
        for p in edited_panels:
            for raw_p in (p.get("matched_replay_path") or "", p.get("source_mcpr") or ""):
                if not raw_p:
                    continue
                np = os.path.normcase(raw_p.replace("\\", "/").rstrip("/"))
                by_path.setdefault(np, []).append(p)
                bn = os.path.normcase(os.path.basename(np))
                if bn:
                    by_base.setdefault(bn, []).append(p)
            nm = str(p.get("name") or "")
            m_dt = re.search(r"(\d{4}-\d{2}-\d{2}[ _]\d{2}[.:]\d{2})", nm)
            if m_dt:
                key = m_dt.group(1).replace(":", ".").replace("_", " ")
                by_dt.setdefault(key, []).append(p)

        out: dict[str, list[dict]] = {}
        for m in moms:
            matched: list[dict] = []
            seen_u: set[str] = set()
            dt_key = datetime.fromtimestamp(m["start"] / 1000).strftime("%Y-%m-%d %H.%M") if m.get("start") else ""
            for p in by_dt.get(dt_key, ()):
                u = str(p.get("uuid") or p.get("file") or "")
                if u not in seen_u:
                    seen_u.add(u)
                    matched.append(p)
            for r in (m.get("recordings") or []):
                rp = str(r.get("path") or r.get("file") or "")
                if not rp:
                    continue
                nrp = os.path.normcase(rp.replace("\\", "/").rstrip("/"))
                rbn = os.path.normcase(os.path.basename(nrp))
                r_start_ms = r.get("start") or 0
                mom_off_sec = ((m.get("start") or 0) - r_start_ms) / 1000.0 if r_start_ms else None
                cands = list(by_path.get(nrp, ())) + list(by_base.get(rbn, ()))
                for p in cands:
                    # Respect end-trimmed .mcpr copies so an earlier-half copy doesn't mark a late-half moment!
                    trim_end = p.get("mcsm_trimmed_end_sec")
                    if trim_end is not None and mom_off_sec is not None and mom_off_sec > float(trim_end) + 60.0:
                        continue
                    u = str(p.get("uuid") or p.get("file") or "")
                    if u not in seen_u:
                        seen_u.add(u)
                        matched.append(p)
            if matched:
                out[m["id"]] = matched
        return out

    def _fm_scan(self) -> None:
        """Load moments + triage + highlights + Flashback edits + Discord messages natively."""
        if self.data is None:
            self.fm_count_var.set("Load a server or library world first (top bar or Library tab).")
            return
        from datetime import datetime
        from . import fbpanel, moments as mo

        def work(data):
            moms = mo.find_moments(data)
            hl_store, tri_store = mo.world_stores(data)
            try:
                panels = fbpanel.list_panels(data=data)
            except Exception:
                panels = []
            edited_map = self._fm_match_edited_panels(moms, panels)
            # Optional Discord archive messages for rich moment context
            d_msgs: list[dict] = []
            try:
                world_dir = getattr(data, "source", None) or ""
                d_json = os.path.join(world_dir, "discord", "messages.json") if world_dir else ""
                if d_json and os.path.isfile(d_json):
                    with open(d_json, encoding="utf-8") as fh:
                        raw_d = json.load(fh)
                    if isinstance(raw_d, list):
                        d_msgs = raw_d
                    elif isinstance(raw_d, dict):
                        d_msgs = raw_d.get("messages") or []
            except Exception:
                pass
            return moms, hl_store.list(), tri_store.all(), edited_map, d_msgs

        def after(res):
            moms, hls, tri, edited_map, d_msgs = res
            self.fm_all_moments = moms
            self.fm_triage_map = tri
            self.fm_kept_ids = {h.get("moment") for h in hls if h.get("moment")}
            self.fm_edited_map = edited_map
            self.fm_discord_msgs = d_msgs
            years = sorted({str(datetime.fromtimestamp(m["start"] / 1000).year) for m in moms if m.get("start")}, reverse=True)
            self.fm_year_cb.configure(values=["All years", *years])
            saved_yr = (getattr(self, "_saved_ctx", None) or {}).get("fm_year")
            if self.fm_year_var.get() not in ["All years", *years]:
                self.fm_year_var.set(saved_yr if saved_yr in ["All years", *years] else "All years")
            players = sorted({p for m in moms for p in (m.get("players") or [])}, key=str.lower)
            self.fm_who_cb.configure(values=["Everyone", *players])
            if self.fm_who_var.get() not in ["Everyone", *players]:
                self.fm_who_var.set("Everyone")
            vers = sorted({m["mc"] for m in moms if m.get("mc")}, reverse=True)
            self.fm_ver_cb.configure(values=["Any MC", *vers])
            if self.fm_ver_var.get() not in ["Any MC", *vers]:
                self.fm_ver_var.set("Any MC")
            self._fm_apply_filter()

        self._run("Scanning moments…", work, after, quiet=True, exclusive=False)

    def _fm_on_year_changed(self) -> None:
        self._fm_apply_filter()
        if getattr(self, "vid_sync_year_var", None) and self.vid_sync_year_var.get() and hasattr(self, "vid_year_cb"):
            yr = self.fm_year_var.get()
            v_vals = list(self.vid_year_cb.cget("values"))
            if yr in v_vals and self.vid_year_var.get() != yr:
                self.vid_year_var.set(yr)
                self._vid_apply_filter()
        self._save_workspace_context()

    def _fm_apply_filter(self) -> None:
        from datetime import datetime
        moms = self.fm_all_moments
        if not moms:
            return
        yr = self.fm_year_var.get()
        kind = self.fm_kind_var.get()
        tri = self.fm_tri_var.get()
        who = self.fm_who_var.get()
        ver = self.fm_ver_var.get()
        fmt_f = self.fm_fmt_var.get() if hasattr(self, "fm_fmt_var") else "All formats"
        prox_f = self.fm_prox_var.get() if hasattr(self, "fm_prox_var") else "Any group"
        ord_v = self.fm_ord_var.get()
        q = self.fm_search_var.get().strip().lower()
        rec_only = self.fm_rec_var.get()

        def _rec_kind(m: dict) -> str:
            recs = m.get("recordings") or []
            if not recs:
                return "none"
            fmts = {r.get("format") or "flashback" for r in recs}
            if "flashback" in fmts:
                return "flashback"
            if "replaymod" in fmts:
                return "replaymod"
            return "flashback"

        kind_key = {
            "Deaths": "death", "Advancements": "advancement", "First joins": "first_join",
            "Chat": "chat", "Celebrations": "celebration", "Gatherings": "gathering",
            "Markers": "marker", "Sad": "sad",
        }.get(kind, "")

        out = []
        for m in moms:
            if rec_only and not m.get("recordings"):
                continue
            rk = _rec_kind(m)
            if fmt_f == "Flashback only" and rk != "flashback":
                continue
            if fmt_f == "ReplayMod only" and rk != "replaymod":
                continue
            if prox_f == "Physically close (<48m)":
                np_l = m.get("nearby_players") or []
                is_g = bool((m.get("kinds") or {}).get("gathering"))
                if len(np_l) < 2 and not is_g:
                    continue
            elif prox_f == "2+ online at once":
                if len(set(m.get("online") or []) | set(m.get("players") or [])) < 2:
                    continue
            elif prox_f == "3+ online at once":
                if len(set(m.get("online") or []) | set(m.get("players") or [])) < 3:
                    continue
            elif prox_f == "Multi-POV (2+ cams)":
                povs = {r.get("player") or r.get("path") for r in (m.get("recordings") or [])}
                if len(povs) < 2:
                    continue
            if yr != "All years" and str(datetime.fromtimestamp(m["start"] / 1000).year) != yr:
                continue
            if ver != "Any MC" and (m.get("mc") or "") != ver:
                continue
            if who != "Everyone" and who not in (m.get("players") or []) and who not in (m.get("online") or []):
                continue
            if kind_key:
                ks = m.get("kinds") or {}
                if not ks.get(kind_key) and m.get("mood") != kind_key:
                    continue
            st = (self.fm_triage_map.get(m["id"]) or {}).get("status", "")
            edits = self.fm_edited_map.get(m["id"]) or []
            if m["id"] in self.fm_kept_ids or (edits and st != "skip"):
                st = "keep"
            if tri == "Active (no skip)" and st == "skip":
                continue
            if tri == "Unreviewed" and st != "":
                continue
            if tri == "Kept" and st != "keep":
                continue
            if tri == "Edited in Flashback" and not edits:
                continue
            if tri == "Maybe" and st != "maybe":
                continue
            if tri == "Skipped" and st != "skip":
                continue
            if q:
                hay = (m.get("title", "") + " " + " ".join(m.get("players") or []) + " "
                       + " ".join(e.get("text", "") for e in (m.get("events") or [])[:8])).lower()
                if q not in hay:
                    continue
            out.append(m)

        if ord_v == "Oldest first":
            out.sort(key=lambda x: x["start"])
        elif ord_v == "Newest first":
            out.sort(key=lambda x: x["start"], reverse=True)
        elif ord_v == "Flashback first (Oldest)":
            out.sort(key=lambda x: ({"flashback": 0, "replaymod": 1, "none": 2}[_rec_kind(x)], x["start"]))
        elif ord_v == "Flashback first (Newest)":
            out.sort(key=lambda x: ({"flashback": 0, "replaymod": 1, "none": 2}[_rec_kind(x)], -x["start"]))
        elif ord_v == "ReplayMod first (Oldest)":
            out.sort(key=lambda x: ({"replaymod": 0, "flashback": 1, "none": 2}[_rec_kind(x)], x["start"]))
        elif ord_v == "ReplayMod first (Newest)":
            out.sort(key=lambda x: ({"replaymod": 0, "flashback": 1, "none": 2}[_rec_kind(x)], -x["start"]))
        else:
            out.sort(key=lambda x: (-float(x.get("score") or 0), x["start"]))

        self.fm_filtered = out
        tree = self.fm_tree
        keep_sel = tree.selection()[0] if tree.selection() else None
        tree.delete(*tree.get_children())
        kept_n = 0
        edited_n = 0
        for i, m in enumerate(out, 1):
            st = (self.fm_triage_map.get(m["id"]) or {}).get("status", "")
            edits = self.fm_edited_map.get(m["id"]) or []
            if m["id"] in self.fm_kept_ids or (edits and st != "skip"):
                st = "keep"
            if st == "keep":
                kept_n += 1
            if edits:
                edited_n += 1
            is_exported = any(p.get("exported_file") or str(p.get("status") or "").lower() == "exported" for p in edits)
            if st == "keep":
                if is_exported:
                    st_lbl = "Kept ✓ (Exported)"
                elif edits:
                    st_lbl = "Kept ✓ (Edited)"
                else:
                    st_lbl = "Kept ✓"
            else:
                st_lbl = {"maybe": "Maybe", "skip": "Skipped"}.get(st, "—")
            dt = datetime.fromtimestamp(m["start"] / 1000).strftime("%Y-%m-%d %H:%M")
            dur_s = max(1, int((m["end"] - m["start"]) / 1000))
            dur_lbl = f"{dur_s // 60}:{dur_s % 60:02d}"
            recs = m.get("recordings") or []
            mc_lbl = m.get("mc") or "—"
            if recs and all(r.get("format") == "replaymod" for r in recs):
                mc_lbl = f"{mc_lbl} (RM)" if mc_lbl != "—" else "ReplayMod"
            edit_bits: list[str] = []
            if edits:
                tot_kf = sum(int(p.get("total_keyframes") or 0) for p in edits)
                tot_songs = sum(int(p.get("song_count") or (1 if p.get("has_music") else 0)) for p in edits)
                tot_cuts = sum(int(p.get("cuts") or 0) for p in edits)
                if tot_kf:
                    edit_bits.append(f"{tot_kf} kf")
                if tot_songs:
                    edit_bits.append(f"{tot_songs}♫")
                if tot_cuts:
                    edit_bits.append(f"{tot_cuts} cut")
                if not edit_bits:
                    edit_bits.append(f"{len(edits)} copy")
            else:
                mood = str(m.get("mood") or "").strip()
                if mood:
                    edit_bits.append(mood.capitalize())
            tree.insert("", "end", iid=m["id"], values=(
                str(i),
                dt,
                st_lbl,
                f"{m.get('score', 0):.1f}",
                dur_lbl,
                m.get("title", ""),
                ", ".join((m.get("players") or [])[:3]),
                mc_lbl,
                str(len(recs)),
                " · ".join(edit_bits) or "—",
            ))
        if keep_sel and tree.exists(keep_sel):
            tree.selection_set(keep_sel)
        elif tree.get_children():
            tree.selection_set(tree.get_children()[0])
        self.fm_count_var.set(f"{len(out)} moment(s) shown ({kept_n} kept, {edited_n} edited) — {len(moms)} total in server.")
        self._fm_on_select()

    def _fm_check_proximity(self) -> None:
        """Scan the selected moment's recording(s) to measure exact 3D distances between online players."""
        m = self._fm_selected()
        if m is None or self.data is None:
            messagebox.showinfo(APP_NAME, "Select a moment with recording(s) first.")
            return
        if not m.get("recordings"):
            messagebox.showinfo(APP_NAME, "This moment has no recordings to check player coordinates from.")
            return
        from . import moments as mo

        def work(data):
            return mo.scan_moment_proximity(data, m, radius=48.0)

        def after(res):
            self._fm_on_select()
            near = res.get("nearby_players") or []
            d = res.get("closest_dist")
            pairs = res.get("pairs") or []
            found = res.get("players_found") or []
            elsewhere = res.get("elsewhere") or []
            if near:
                p_txt = "\n".join(f"  • {a} ↔ {b}: {dist:.0f} blocks apart" for a, b, dist, _s in pairs[:5])
                messagebox.showinfo(
                    APP_NAME,
                    f"Physically Together (< 48 blocks)!\n\n"
                    f"Players nearby ({len(near)}): {', '.join(near)}\n"
                    f"Closest distance: ~{d:.0f} blocks\n"
                    + (f"\nPairs:\n{p_txt}\n" if p_txt else "")
                    + (f"\nOnline elsewhere / not in range: {', '.join(elsewhere)}" if elsewhere else "")
                    + f"\n\n(Scanned {res.get('recs_scanned', 0)} recording file(s))",
                )
            else:
                d_s = f"Closest pair found: ~{d:.0f} blocks apart." if d is not None else "Only 1 player was loaded inside render distance during this moment."
                messagebox.showinfo(
                    APP_NAME,
                    f"Players were NOT physically close (< 48 blocks).\n\n"
                    f"{d_s}\n"
                    f"Players loaded in recording(s): {', '.join(found) or '—'}\n"
                    f"Online elsewhere on server: {', '.join(elsewhere) or '—'}\n"
                    f"(Scanned {res.get('recs_scanned', 0)} recording file(s))",
                )

        self._run("Checking 3D player proximity in recording(s)…", work, after)

    def _open_split_screen_studio(self) -> None:
        """Open the Multi-POV Split-Screen & Picture-in-Picture Builder to see 2–4 players at once."""
        from . import flashback as fbm, splitscreen as ss_mod

        win = tk.Toplevel(self.root)
        win.title("Multi-POV Split-Screen & Picture-in-Picture — See Multiple Players at Once")
        win.geometry("1040x680")
        win.minsize(920, 600)
        try:
            self._apply_theme_to_toplevel(win)
        except Exception:
            pass

        clips: list[dict] = []
        lay_lbl_to_val = {lbl: val for val, lbl in ss_mod.LAYOUT_OPTIONS}
        lay_val_to_lbl = {val: lbl for val, lbl in ss_mod.LAYOUT_OPTIONS}
        aud_lbl_to_val = {lbl: val for val, lbl in ss_mod.AUDIO_MODE_OPTIONS}

        v_layout = tk.StringVar(value=lay_val_to_lbl["side_by_side"])
        v_fit = tk.StringVar(value="Fill (Crop neatly)")
        v_labels = tk.BooleanVar(value=True)
        v_border = tk.StringVar(value="4")
        v_res = tk.StringVar(value="1920x1080 (1080p)")
        v_fps = tk.StringVar(value="60")
        v_dur = tk.StringVar(value="0")
        v_aud = tk.StringVar(value=ss_mod.AUDIO_MODE_OPTIONS[0][1])
        v_music = tk.StringVar(value="")
        v_norm = tk.BooleanVar(value=True)
        default_out = os.path.join(os.path.expanduser("~"), "Videos", "2025 Montage Clips", "Multi-POV Split-Screen.mp4")
        v_out = tk.StringVar(value=default_out)

        top = ttk.Frame(win, padding=(12, 8, 12, 4))
        top.pack(fill="x")
        ttk.Label(
            top,
            text="Combine 2–4 exported player POV clips into ONE synced Side-by-Side, Picture-in-Picture, or 2×2 Split-Screen MP4.",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        paned = ttk.Panedwindow(win, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=12, pady=(2, 8))
        left = ttk.Frame(paned)
        right = ttk.Frame(paned, padding=(8, 0, 0, 0))
        paned.add(left, weight=3)
        paned.add(right, weight=2)

        cf = ttk.LabelFrame(left, text="POV Video Clips (Slot #1 = Main / Left / Top-Left)", padding=6)
        cf.pack(fill="both", expand=True)
        tree = ttk.Treeview(cf, columns=("slot", "label", "offset", "file"), show="headings", height=6, selectmode="browse")
        for c0, h0, w0 in (("slot", "Slot", 46), ("label", "Player Badge", 130), ("offset", "Start (s)", 66), ("file", "Video File", 260)):
            tree.heading(c0, text=h0); tree.column(c0, width=w0, stretch=(c0 == "file"))
        tree.pack(fill="both", expand=True)

        cb_bar = ttk.Frame(left, padding=(0, 5, 0, 4))
        cb_bar.pack(fill="x")

        pf = ttk.LabelFrame(left, text="Live Split-Screen Layout Preview", padding=6)
        pf.pack(fill="x")
        pv_lbl = ttk.Label(pf, anchor="center")
        pv_lbl.pack(fill="x", pady=4)
        pv_ref: list = [None]

        def refresh_ui():
            sel = tree.selection()
            sel_i = int(sel[0]) if (sel and str(sel[0]).isdigit()) else -1
            tree.delete(*tree.get_children())
            for i, c in enumerate(clips):
                tree.insert("", "end", iid=str(i), values=(
                    f"#{i + 1}",
                    c.get("label") or f"Player {i + 1}",
                    f"{float(c.get('start_sec') or 0):.1f}s",
                    os.path.basename(str(c.get("path") or "")),
                ))
            if 0 <= sel_i < len(clips):
                tree.selection_set(str(sel_i))
            try:
                from PIL import ImageTk
                im = ss_mod.compose_layout_preview(
                    clips,
                    layout=lay_lbl_to_val.get(v_layout.get(), "side_by_side"),
                    show_labels=bool(v_labels.get()),
                    width=520, height=292,
                )
                tk_im = ImageTk.PhotoImage(im)
                pv_ref[0] = tk_im
                pv_lbl.configure(image=tk_im)
            except Exception:
                pass

        def add_clips():
            outs = fbm.export_folders()
            init_d = outs[0]["path"] if outs else os.path.join(os.path.expanduser("~"), "Videos")
            fps = filedialog.askopenfilenames(
                parent=win, title="Add Player POV Video Clip(s)",
                initialdir=init_d if os.path.isdir(init_d) else os.path.expanduser("~"),
                filetypes=[("Videos", "*.mp4 *.mov *.mkv *.webm"), ("All files", "*.*")],
            )
            for fp in fps:
                stem = os.path.splitext(os.path.basename(fp))[0]
                clips.append({"path": fp, "label": stem[:24], "start_sec": 0.0})
            if len(clips) == 3 and lay_lbl_to_val.get(v_layout.get()) == "side_by_side":
                v_layout.set(lay_val_to_lbl["grid_3"])
            elif len(clips) >= 4 and lay_lbl_to_val.get(v_layout.get()) in ("side_by_side", "grid_3"):
                v_layout.set(lay_val_to_lbl["grid_2x2"])
            refresh_ui()

        def edit_clip():
            sel = tree.selection()
            if not sel or not str(sel[0]).isdigit():
                return
            i = int(sel[0])
            c = clips[i]
            dlg = tk.Toplevel(win)
            dlg.title(f"Edit Slot #{i + 1} — Player Badge & Sync Offset")
            dlg.transient(win); dlg.grab_set()
            vl = tk.StringVar(value=str(c.get("label") or ""))
            vs = tk.StringVar(value=str(c.get("start_sec") or 0.0))
            f0 = ttk.Frame(dlg, padding=12); f0.pack(fill="both", expand=True)
            ttk.Label(f0, text="Player Name Badge:").grid(row=0, column=0, sticky="w", pady=3)
            ttk.Entry(f0, textvariable=vl, width=28).grid(row=0, column=1, padx=(8, 0), pady=3)
            ttk.Label(f0, text="Start Sync Offset (seconds):").grid(row=1, column=0, sticky="w", pady=3)
            ttk.Entry(f0, textvariable=vs, width=12).grid(row=1, column=1, sticky="w", padx=(8, 0), pady=3)
            bf = ttk.Frame(f0); bf.grid(row=2, column=0, columnspan=2, sticky="e", pady=(8, 0))
            def ok():
                c["label"] = vl.get().strip()
                try:
                    c["start_sec"] = max(0.0, float(vs.get().strip() or 0))
                except ValueError:
                    return
                dlg.destroy(); refresh_ui()
            ttk.Button(bf, text="Cancel", command=dlg.destroy).pack(side="right", padx=(6, 0))
            ttk.Button(bf, text="Save", command=ok).pack(side="right")

        def move_clip(delta: int):
            sel = tree.selection()
            if not sel or not str(sel[0]).isdigit():
                return
            i = int(sel[0]); j = i + delta
            if 0 <= j < len(clips):
                clips[i], clips[j] = clips[j], clips[i]
                refresh_ui()
                tree.selection_set(str(j))

        def remove_clip():
            sel = tree.selection()
            if not sel or not str(sel[0]).isdigit():
                return
            clips.pop(int(sel[0]))
            refresh_ui()

        ttk.Button(cb_bar, text="+ Add POV Clip(s)…", command=add_clips).pack(side="left", padx=(0, 4))
        ttk.Button(cb_bar, text="Edit Label / Sync…", command=edit_clip).pack(side="left", padx=(0, 4))
        ttk.Button(cb_bar, text="▲", width=3, command=lambda: move_clip(-1)).pack(side="left", padx=(0, 2))
        ttk.Button(cb_bar, text="▼", width=3, command=lambda: move_clip(1)).pack(side="left", padx=(0, 4))
        ttk.Button(cb_bar, text="Remove", command=remove_clip).pack(side="right")
        tree.bind("<Double-1>", lambda _e: edit_clip())

        sf = ttk.LabelFrame(right, text="Split-Screen Settings", padding=10)
        sf.pack(fill="x", pady=(0, 8))
        ttk.Label(sf, text="Layout:").pack(anchor="w")
        cb_lay = ttk.Combobox(sf, textvariable=v_layout, values=list(lay_lbl_to_val.keys()), state="readonly")
        cb_lay.pack(fill="x", pady=(2, 6))
        cb_lay.bind("<<ComboboxSelected>>", lambda _e: refresh_ui())

        ttk.Label(sf, text="Framing:").pack(anchor="w")
        ttk.Combobox(sf, textvariable=v_fit, values=["Fill (Crop neatly)", "Fit (Whole frame, no crop)"], state="readonly").pack(fill="x", pady=(2, 6))

        r_b = ttk.Frame(sf); r_b.pack(fill="x", pady=2)
        ttk.Checkbutton(r_b, text="Show player name badges", variable=v_labels, command=refresh_ui).pack(side="left")
        ttk.Label(r_b, text="Gap px:").pack(side="right", padx=(0, 4))
        ttk.Entry(r_b, textvariable=v_border, width=4).pack(side="right")

        r_res = ttk.Frame(sf); r_res.pack(fill="x", pady=(6, 2))
        ttk.Label(r_res, text="Res:").pack(side="left")
        ttk.Combobox(r_res, textvariable=v_res, values=["1920x1080 (1080p)", "2560x1440 (1440p)"], state="readonly", width=18).pack(side="left", padx=(4, 8))
        ttk.Label(r_res, text="FPS:").pack(side="left")
        ttk.Combobox(r_res, textvariable=v_fps, values=["60", "30"], state="readonly", width=5).pack(side="left", padx=(4, 0))

        r_dur = ttk.Frame(sf); r_dur.pack(fill="x", pady=(4, 2))
        ttk.Label(r_dur, text="Max length (s, 0 = shortest clip):").pack(side="left")
        ttk.Entry(r_dur, textvariable=v_dur, width=6).pack(side="right")

        af = ttk.LabelFrame(right, text="Audio & Output MP4", padding=10)
        af.pack(fill="x")
        ttk.Combobox(af, textvariable=v_aud, values=list(aud_lbl_to_val.keys()), state="readonly").pack(fill="x", pady=(0, 4))
        rm = ttk.Frame(af); rm.pack(fill="x", pady=2)
        ttk.Entry(rm, textvariable=v_music).pack(side="left", fill="x", expand=True, padx=(0, 4))
        def pick_mus():
            fp = filedialog.askopenfilename(parent=win, title="Pick Music File", filetypes=[("Audio", "*.flac *.wav *.mp3 *.m4a *.ogg"), ("All", "*.*")])
            if fp:
                v_music.set(fp); v_aud.set(ss_mod.AUDIO_MODE_OPTIONS[2][1])
        ttk.Button(rm, text="Music…", command=pick_mus).pack(side="right")
        ttk.Checkbutton(af, text="Normalize audio to -14 LUFS", variable=v_norm).pack(anchor="w", pady=(4, 6))
        ro = ttk.Frame(af); ro.pack(fill="x", pady=2)
        ttk.Entry(ro, textvariable=v_out).pack(side="left", fill="x", expand=True, padx=(0, 4))
        def pick_out():
            fp = filedialog.asksaveasfilename(parent=win, title="Save Split-Screen MP4", defaultextension=".mp4", initialfile=os.path.basename(v_out.get()), filetypes=[("MP4", "*.mp4")])
            if fp:
                v_out.set(fp)
        ttk.Button(ro, text="Save As…", command=pick_out).pack(side="right")

        def do_render():
            if len(clips) < 2:
                messagebox.showinfo(APP_NAME, "Add at least 2 player POV clips first!", parent=win)
                return
            is_1440 = "1440" in v_res.get()
            try:
                bpx = max(0, min(20, int(v_border.get().strip() or 4)))
            except ValueError:
                bpx = 4
            try:
                mdur = max(0.0, float(v_dur.get().strip() or 0))
            except ValueError:
                mdur = 0.0
            snap = [dict(c) for c in clips]
            out_p = v_out.get().strip() or default_out
            lay_k = lay_lbl_to_val.get(v_layout.get(), "side_by_side")
            aud_k = aud_lbl_to_val.get(v_aud.get(), "clip1")
            fit_k = "fit" if "Fit" in v_fit.get() else "fill"

            def work(_d):
                return ss_mod.render_split_screen(
                    snap, out_p, layout=lay_k, fit_mode=fit_k, show_labels=bool(v_labels.get()),
                    border_px=bpx, width=(2560 if is_1440 else 1920), height=(1440 if is_1440 else 1080),
                    fps=(60 if v_fps.get() == "60" else 30), max_duration_sec=mdur,
                    audio_mode=aud_k, music_path=v_music.get().strip(), normalize_audio=bool(v_norm.get()),
                    say=lambda m: self.root.after(0, lambda msg=m: self.log(msg + "\n")),
                )

            def after(res):
                msg = f"Multi-POV Split-Screen rendered!\n\nFile: {res['out_path']}\nPOVs: {res['povs']} · Duration: {res['duration_sec']:.1f}s · Size: {res['size_mb']:.1f} MB"
                self.log(msg.replace("\n\n", " | ") + "\n")
                if messagebox.askyesno(APP_NAME, msg + "\n\nOpen video now?"):
                    try:
                        os.startfile(res["out_path"])
                    except Exception:
                        pass

            self._run(f"Rendering {len(snap)}-POV Split-Screen…", work, after)

        bot = ttk.Frame(win, padding=(12, 4, 12, 10))
        bot.pack(fill="x")
        ttk.Button(bot, text="🎬 Render Split-Screen MP4", command=do_render).pack(side="right")
        ttk.Button(bot, text="Close", command=win.destroy).pack(side="right", padx=(0, 6))
        refresh_ui()

    def _fm_selected(self) -> dict | None:
        sel = self.fm_tree.selection()
        if not sel:
            return None
        mid = sel[0]
        return next((m for m in self.fm_filtered if m["id"] == mid), None)

    def _fm_on_select(self) -> None:
        from datetime import datetime
        m = self._fm_selected()
        box = self.fm_detail
        box.configure(state="normal")
        box.delete("1.0", "end")
        if m is None:
            box.insert("1.0", "Select a moment to see full details, Flashback Studio edits, POV recordings, events & Discord context. Double-click or press Enter to Watch in Flashback.")
        else:
            recs = m.get("recordings") or []
            edits = self.fm_edited_map.get(m["id"]) or []
            dur_s = max(1, int((m["end"] - m["start"]) / 1000))
            t0_s = datetime.fromtimestamp(m["start"] / 1000).strftime("%Y-%m-%d %H:%M:%S")
            t1_s = datetime.fromtimestamp(m["end"] / 1000).strftime("%H:%M:%S")
            online = m.get("online") or []
            mood = str(m.get("mood") or "—")
            lines = [
                f"📌 {m.get('title', '')}  |  {t0_s} → {t1_s} ({dur_s // 60}:{dur_s % 60:02d})  |  Score {m.get('score', 0):.1f}  |  Mood: {mood}  |  Online ({len(online)}): {', '.join(online[:6]) or '—'}",
                f"   Why scored: {'; '.join((m.get('why') or [])[:6]) or '—'}",
            ]
            # Show verified physical proximity vs merely online elsewhere!
            near_pl = m.get("nearby_players") or []
            closest_d = m.get("closest_dist")
            pairs_l = m.get("proximity_pairs") or []
            if near_pl:
                else_pl = [p for p in online if p not in near_pl]
                dist_s = f" (closest ~{closest_d:.0f}m)" if closest_d is not None else ""
                pair_s = (" · " + ", ".join(f"{a}↔{b} {d:.0f}m" for a, b, d, _s in pairs_l[:3])) if pairs_l else ""
                else_s = f"  |  Online elsewhere: {', '.join(else_pl[:5])}" if else_pl else ""
                lines.append(f"📍 Proximity: PHYSICALLY TOGETHER (<48m): {', '.join(near_pl)}{dist_s}{pair_s}{else_s}")
            elif m.get("proximity_checked") or closest_d is not None:
                d_txt = f" (nearest pair ~{closest_d:.0f}m apart)" if closest_d is not None else " (solo / no other players in render range)"
                lines.append(f"📍 Proximity: Spread apart{d_txt}  |  Online ({len(online)}): {', '.join(online[:6]) or '—'}")
            elif len(online) >= 2 and recs:
                lines.append("📍 Proximity: Click '📍 Check Proximity' below to measure exact block distances between online players from the recording(s).")
            if edits:
                ed_parts = []
                for p in edits[:3]:
                    tag = "EXPORTED" if (p.get("exported_file") or str(p.get("status") or "").lower() == "exported") else "EDITED"
                    seq = p.get("seq_label") if p.get("seq_order") else ""
                    kf = int(p.get("total_keyframes") or 0)
                    sc = int(p.get("song_count") or (1 if p.get("has_music") else 0))
                    cc = int(p.get("cuts") or 0)
                    mc_c = int(p.get("markers") or 0)
                    extra = ", ".join(x for x in (
                        seq,
                        f"{kf} kf" if kf else "",
                        f"{sc} song(s)" if sc else "",
                        f"{cc} cut(s)" if cc else "",
                        f"{mc_c} marker(s)" if mc_c else "",
                        os.path.basename(p["exported_file"]) if p.get("exported_file") else "",
                    ) if x)
                    ed_parts.append(f"[{tag}] {p.get('name', p.get('file', ''))} ({p.get('mc', '?')}{': ' + extra if extra else ''})")
                lines.append("🎬 Flashback Studio (Auto-Kept): " + "  |  ".join(ed_parts))
            if recs:
                rec_parts = []
                for r in recs[:6]:
                    pl = r.get("player") or "?"
                    fmt = "RM .mcpr" if r.get("format") == "replaymod" else "Flashback"
                    r_st = r.get("start") or 0
                    r_en = r.get("end") or 0
                    r_len = max(0, int((r_en - r_st) / 1000)) if r_en > r_st else 0
                    off_s = max(0, int((m["start"] - r_st) / 1000)) if r_st else None
                    off_txt = f" @ {off_s // 60}:{off_s % 60:02d}" if off_s is not None else ""
                    len_txt = f"/{r_len // 60}:{r_len % 60:02d}" if r_len > 0 else ""
                    rec_parts.append(f"{pl} ({fmt}{off_txt}{len_txt})")
                lines.append(f"🎥 Recordings ({len(recs)} POV): " + "  ·  ".join(rec_parts))
            else:
                lines.append("🎥 Recordings: None (use '🎬 Re-create…' to build a Discord/log highlight video)")
            # Matching Discord messages within ±15 min
            if self.fm_discord_msgs:
                m_mid = (m["start"] + m["end"]) / 2.0
                near_d = []
                near_media = 0
                for dm in self.fm_discord_msgs:
                    ts_ms = dm.get("ts_ms") or dm.get("t") or 0
                    if not ts_ms:
                        continue
                    if abs(ts_ms - m_mid) <= 15 * 60 * 1000:
                        atts = dm.get("attachments") or dm.get("media") or []
                        near_media += len(atts)
                        txt = str(dm.get("content") or dm.get("text") or "").strip().replace("\n", " ")
                        if txt:
                            near_d.append(f"{dm.get('author', '?')}: {txt[:80]}")
                if near_d or near_media:
                    d_preview = "  ·  ".join(near_d[:2])
                    lines.append(f"💬 Discord (±15m: {len(near_d)} msg, {near_media} media): {d_preview}")
            ev_lines = []
            for e in (m.get("events") or [])[:8]:
                ts = datetime.fromtimestamp(e["t"] / 1000).strftime("%H:%M:%S")
                ev_lines.append(f"[{ts}] {e.get('text', '')}")
            if ev_lines:
                lines.append("📜 Events: " + "  ·  ".join(ev_lines))
            box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")
        self._fm_draw_timeline()

    def _fm_draw_timeline(self) -> None:
        from datetime import datetime
        cv = self.fm_canvas
        cv.delete("all")
        w = max(200, cv.winfo_width())
        h = max(36, cv.winfo_height())
        moms = self.fm_filtered
        if not moms:
            cv.create_text(w // 2, h // 2, text="Timeline (click any bar to jump to that moment)", fill="#8b949e", font=("", 9))
            return
        t0 = min(m["start"] for m in moms)
        t1 = max(m["end"] for m in moms)
        if t1 <= t0:
            t1 = t0 + 60_000
        self.fm_tl_span = (t0, t1)
        pad = 12
        span = max(1, t1 - t0)
        cv.create_line(pad, h - 16, w - pad, h - 16, fill="#30363d", width=2)
        sel = self._fm_selected()
        sel_id = sel["id"] if sel else None
        for m in moms:
            x = pad + ((m["start"] - t0) / span) * (w - 2 * pad)
            st = (self.fm_triage_map.get(m["id"]) or {}).get("status", "")
            edits = self.fm_edited_map.get(m["id"]) or []
            if m["id"] in self.fm_kept_ids or (edits and st != "skip"):
                st = "keep"
            col = {"keep": "#3fb950", "maybe": "#d29922", "skip": "#6e7681"}.get(st, "#58a6ff")
            bar_h = min(h - 20, max(6, int(float(m.get("score") or 5) * 1.1)))
            cv.create_line(x, h - 16, x, h - 16 - bar_h, fill=col, width=2)
        if sel is not None:
            sx = pad + ((sel["start"] - t0) / span) * (w - 2 * pad)
            cv.create_line(sx, 2, sx, h - 14, fill="#ff9f1c", width=3)
            cv.create_oval(sx - 4, 2, sx + 4, 10, fill="#ff9f1c", outline="#ffffff")
        fmt_d = lambda ms: datetime.fromtimestamp(ms / 1000).strftime("%d %b %Y")
        cv.create_text(pad, h - 7, anchor="w", text=fmt_d(t0), fill="#8b949e", font=("", 8))
        cv.create_text(w // 2, h - 7, anchor="center", text=fmt_d((t0 + t1) // 2), fill="#8b949e", font=("", 8))
        cv.create_text(w - pad, h - 7, anchor="e", text=fmt_d(t1), fill="#8b949e", font=("", 8))

    def _fm_timeline_click(self, ev) -> None:
        moms = self.fm_filtered
        if not moms:
            return
        w = max(200, self.fm_canvas.winfo_width())
        pad = 12
        t0, t1 = self.fm_tl_span
        frac = max(0.0, min(1.0, (ev.x - pad) / max(1, w - 2 * pad)))
        target = t0 + frac * (t1 - t0)
        best = min(moms, key=lambda m: abs(m["start"] - target))
        if self.fm_tree.exists(best["id"]):
            self.fm_tree.selection_set(best["id"])
            self.fm_tree.see(best["id"])
            self._fm_on_select()

    def _fm_set_triage(self, status: str | None) -> None:
        if self.data is None:
            return
        m = self._fm_selected()
        if m is None:
            return
        from . import moments as mo
        hl_store, tri_store = mo.world_stores(self.data)
        cur = (self.fm_triage_map.get(m["id"]) or {}).get("status", "")
        if m["id"] in self.fm_kept_ids and not cur:
            cur = "keep"
        prev_status = cur or None
        nxt = None if (status is None or cur == status) else status
        if prev_status != nxt:
            span = m.get("clip") or [m["start"], m["end"]]
            self._push_undo({
                "kind": "fm_triage",
                "label": f"Mark {nxt or 'Clear'}: {(m.get('title') or m['id'])[:32]}",
                "moment_id": m["id"],
                "title": m.get("title") or m["id"],
                "span": list(span),
                "players": list(m.get("players") or []),
                "before": prev_status,
                "after": nxt,
            })
        self.fm_triage_map = tri_store.set(m["id"], nxt)
        if nxt == "keep":
            span = m.get("clip") or [m["start"], m["end"]]
            try:
                hl_store.put({"title": m["title"], "start": span[0], "end": span[1], "moment": m["id"]},
                             players=m.get("players"))
                self.fm_kept_ids.add(m["id"])
            except ValueError:
                pass
        else:
            # If clearing Keep or switching Keep -> Maybe/Skip, also remove it from saved highlights!
            if m["id"] in self.fm_kept_ids:
                for h in hl_store.list():
                    if h.get("moment") == m["id"]:
                        hl_store.delete(h["id"])
                self.fm_kept_ids.discard(m["id"])
        # Advance selection to the next visible row when skipping so keyboard triaging flies!
        children = list(self.fm_tree.get_children())
        next_iid = None
        if nxt == "skip" and m["id"] in children:
            idx = children.index(m["id"])
            if idx + 1 < len(children):
                next_iid = children[idx + 1]
        self._fm_apply_filter()
        if next_iid and self.fm_tree.exists(next_iid):
            self.fm_tree.selection_set(next_iid)
            self.fm_tree.see(next_iid)
            self._fm_on_select()

    def _fm_context_menu(self, event) -> None:
        iid = self.fm_tree.identify_row(event.y)
        if iid:
            self.fm_tree.selection_set(iid)
            self._fm_on_select()
        m = self._fm_selected()
        if m is None:
            return
        has_rec = bool(m.get("recordings"))
        is_rm = any(r.get("format") == "replaymod" for r in (m.get("recordings") or []))
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(
            label="▶ Watch in Flashback (auto-convert .mcpr)" if is_rm else "▶ Watch in Flashback",
            command=lambda: self._fm_watch_flashback(prefer_flashback=True, trim_mcpr=True),
            state="normal" if has_rec else "disabled",
        )
        if is_rm:
            menu.add_command(
                label="▶ Watch FULL .mcpr in Flashback (no trim)",
                command=lambda: self._fm_watch_flashback(prefer_flashback=True, trim_mcpr=False),
                state="normal" if has_rec else "disabled",
            )
            menu.add_command(
                label="🟣 Open raw in ReplayMod (1.21.5)",
                command=lambda: self._fm_watch_flashback(prefer_flashback=False, trim_mcpr=False),
                state="normal" if has_rec else "disabled",
            )
        menu.add_separator()
        menu.add_command(
            label="🎬 Re-create this moment (MP4 or Flashback World Stage)…" if not has_rec else "🎬 Re-create / Archive Card…",
            command=self._fm_recreate_moment,
        )
        menu.add_command(label="🎵 Suggest Music for this moment…", command=self._fm_suggest_music)
        menu.add_separator()
        menu.add_command(label="Keep (K)", command=lambda: self._fm_set_triage("keep"))
        menu.add_command(label="Maybe (M)", command=lambda: self._fm_set_triage("maybe"))
        menu.add_command(label="Skip (S)", command=lambda: self._fm_set_triage("skip"))
        menu.add_command(label="Clear status (C)", command=lambda: self._fm_set_triage(None))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _fm_watch_flashback(self, *, prefer_flashback: bool = True, trim_mcpr: bool = True) -> None:
        if self.data is None:
            messagebox.showinfo(APP_NAME, "Load your server or library world first.")
            return
        m = self._fm_selected()
        if m is None:
            messagebox.showinfo(APP_NAME, "Select a moment first.")
            return
        if not m.get("recordings"):
            go_rec = messagebox.askyesno(
                APP_NAME,
                f"No Flashback or ReplayMod recording covers:\n'{m.get('title', 'this moment')}'\n\n"
                "Open Re-create Moment Studio to either:\n"
                "• Render an instant 1080p MP4 re-creation (Discord screenshots + live Minecraft event feed + music), OR\n"
                "• Stage the closest world backup in Flashback so you can film it live?",
            )
            if go_rec:
                self._open_recreate_moment_dialog(m)
            return
        from . import moments as mo

        def work(data):
            return mo.watch_moment_in_flashback(
                data, m, launch=True, say=print,
                prefer_flashback=prefer_flashback, trim_mcpr=trim_mcpr,
            )

        def after(res):
            if res.get("format") == "replaymod":
                msg = (f"Ready in {res['instance'] or res['replaymod_dir']} (MC {res['minecraft'] or '?'} ReplayMod): "
                       f"open '{res['name']}' in Replay Viewer — jump to {res.get('offset_hms', '00:00:00')} "
                       f"(timeline marker added!).")
            elif res.get("converted_from_mcpr"):
                t_info = " (smart-trimmed after moment)" if res.get("trimmed") else ""
                msg = (f"Converted .mcpr → {res['instance'] or res['flashback']} (MC {res['minecraft'] or '?'}){t_info}: "
                       f"open '{res['name']}' in Flashback — mcsm-link music/lyrics/events ready!")
            else:
                msg = (f"Ready in {res['instance'] or res['flashback']} (MC {res['minecraft'] or '?'}): "
                       f"open replay '{res['name']}' in Flashback.")
            if res.get("started"):
                msg += f" ({res['started']})"
            self.hist_status_var.set(msg)
            self.log(msg + "\n")
            self._vid_refresh_panels()

        self._run(f"Opening '{m['title'][:30]}'…", work, after)

    def _fm_recreate_moment(self) -> None:
        m = self._fm_selected()
        if m is None:
            messagebox.showinfo(APP_NAME, "Select a moment in the table first (untick 'Rec only' to see moments without recordings).")
            return
        self._open_recreate_moment_dialog(m)

    def _open_recreate_moment_dialog(self, moment: dict, *, plan_item: dict | None = None) -> None:
        """Unified Re-create Moment Studio: Instant 1080p MP4 Re-creation + In-Game Flashback World Stage."""
        from . import copyright_test as cpy, masterplan as mp_mod, montage as mo_proj, music_match as mm, recreate as rc

        world_dir = self._vid_world_dir() or ""
        ctx = rc.gather_moment_context(world_dir, moment, data=self.data)

        win = tk.Toplevel(self.root)
        win.title(f"Re-create Moment Studio — {(moment.get('title') or 'Moment')[:48]}")
        win.transient(self.root)
        win.geometry("900x670")
        win.minsize(760, 560)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        outer = ttk.Frame(win, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        # Header summary
        hdr = ttk.Frame(outer)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        hdr.columnconfigure(0, weight=1)
        ttk.Label(
            hdr,
            text=f"Re-creating: {moment.get('title') or 'Moment'}",
            font=("Segoe UI", 10, "bold"), wraplength=840,
        ).grid(row=0, column=0, sticky="w")
        pls = ", ".join(moment.get("players") or []) or "Server"
        d_cnt = len(ctx["discord_images"])
        bk_txt = f"Closest backup: {ctx['backup']['backup_name']} (MC {ctx['backup']['version'] or '?'})" if ctx["backup"] else "No world backup found"
        ttk.Label(
            hdr,
            text=f"Date: {ctx['date_label'] or '—'}  ·  Players: {pls}  ·  Nearby Discord screenshots: {d_cnt}  ·  {bk_txt}",
            foreground=pal.get("muted", "#5b687c"), wraplength=840,
        ).grid(row=1, column=0, sticky="w")

        nb = ttk.Notebook(outer)
        nb.grid(row=1, column=0, sticky="nsew", pady=(0, 6))

        # ── TAB 1: Instant Cinematic Re-creation Clip (.mp4) ──
        t_mp4 = ttk.Frame(nb, padding=10)
        t_mp4.columnconfigure(1, weight=1)
        t_mp4.rowconfigure(4, weight=1)
        nb.add(t_mp4, text="🎬 Instant Re-creation Clip (.mp4)")

        ttk.Label(t_mp4, text="Visual style:").grid(row=0, column=0, sticky="w", pady=4)
        st_labels = [lbl for _, lbl in rc.STYLE_OPTIONS]
        st_ids = [sid for sid, _ in rc.STYLE_OPTIONS]
        default_st = st_labels[0] if ctx["discord_images"] else st_labels[1]
        style_var = tk.StringVar(value=default_st)
        style_cb = ttk.Combobox(t_mp4, textvariable=style_var, state="readonly", values=st_labels)
        style_cb.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)

        ttk.Label(t_mp4, text="Title text:").grid(row=1, column=0, sticky="w", pady=4)
        title_var = tk.StringVar(value=moment.get("title") or "Server Memory")
        ttk.Entry(t_mp4, textvariable=title_var).grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=4)

        ttk.Label(t_mp4, text="Subtitle / Caption:").grid(row=2, column=0, sticky="w", pady=4)
        sub_var = tk.StringVar(value=f"Players: {pls}" if pls != "Server" else "Main_world Archive")
        ttk.Entry(t_mp4, textvariable=sub_var).grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=4)

        opt_r = ttk.Frame(t_mp4)
        opt_r.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 6))
        ttk.Label(opt_r, text="Duration (s):").pack(side="left", padx=(0, 4))
        dur_var = tk.DoubleVar(value=max(10.0, min(24.0, 12.0 + len(ctx["discord_images"][:4]) * 3.0)))
        ttk.Spinbox(opt_r, from_=5, to=60, width=5, textvariable=dur_var).pack(side="left", padx=(0, 12))
        badge_var = tk.BooleanVar(value=True)
        chat_var = tk.BooleanVar(value=True)
        add_mon_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt_r, text="Show 'RE-CREATION' badge", variable=badge_var).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(opt_r, text="Show live Minecraft chat / event feed", variable=chat_var).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(opt_r, text="Add .mp4 to active Montage", variable=add_mon_var).pack(side="left")

        # Backdrop screenshots list (pre-populated with nearby Discord screenshots!)
        img_box = ttk.LabelFrame(t_mp4, text="Backdrop Screenshots (auto-matched from Discord ±3 days; Ken Burns zoom/pan)", padding=6)
        img_box.grid(row=4, column=0, columnspan=2, sticky="nsew", pady=(0, 6))
        img_box.columnconfigure(0, weight=1)
        img_box.rowconfigure(0, weight=1)

        img_list: list[dict] = list(ctx["discord_images"][:6])
        img_tree = ttk.Treeview(img_box, columns=("name", "when", "author", "delta"), show="headings", height=6, selectmode="extended")
        for cid, hd, w, st in (("name", "Screenshot File", 280, True), ("when", "Date", 120, False), ("author", "Author / Source", 130, False), ("delta", "Time Diff", 90, False)):
            img_tree.heading(cid, text=hd)
            img_tree.column(cid, width=w, stretch=st)
        img_tree.grid(row=0, column=0, sticky="nsew")
        isb = ttk.Scrollbar(img_box, orient="vertical", command=img_tree.yview)
        isb.grid(row=0, column=1, sticky="ns")
        img_tree.configure(yscrollcommand=isb.set)

        def _ref_imgs() -> None:
            img_tree.delete(*img_tree.get_children())
            for i, im in enumerate(img_list):
                dh = im.get("delta_hours")
                d_txt = f"{dh:.1f}h away" if isinstance(dh, (int, float)) else "Custom"
                img_tree.insert("", "end", iid=str(i), values=(im.get("name") or os.path.basename(im["path"]), im.get("date_str") or "—", im.get("author") or "Custom", d_txt))

        def _add_imgs() -> None:
            fs = filedialog.askopenfilenames(
                parent=win, title="Add Screenshot(s) for Re-creation Backdrop",
                filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All files", "*.*")],
            )
            if fs:
                for fp in fs:
                    img_list.append({"path": os.path.abspath(fp), "name": os.path.basename(fp), "author": "Custom", "date_str": "—", "delta_hours": None})
                style_var.set(st_labels[0])
                _ref_imgs()

        def _rem_imgs() -> None:
            drop = {int(i) for i in img_tree.selection() if str(i).isdigit()}
            if drop:
                img_list[:] = [im for idx_i, im in enumerate(img_list) if idx_i not in drop]
                _ref_imgs()

        ib = ttk.Frame(img_box)
        ib.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        ttk.Button(ib, text="+ Add Image(s)…", command=_add_imgs).pack(side="left", padx=(0, 4))
        ttk.Button(ib, text="Remove Image", command=_rem_imgs).pack(side="left", padx=(0, 4))
        ttk.Button(ib, text="Clear Images", command=lambda: (img_list.clear(), _ref_imgs())).pack(side="left")
        _ref_imgs()

        # Optional soundtrack row
        s_box = ttk.LabelFrame(t_mp4, text="Optional Background Music", padding=6)
        s_box.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        s_box.columnconfigure(0, weight=1)
        song_path_var = tk.StringVar(value=(plan_item.get("song_file") or "") if isinstance(plan_item, dict) else "")
        song_disp_var = tk.StringVar(value=cpy.clean_song_title(song_path_var.get()) if song_path_var.get() else "No song (silent AAC — add chapter music in Montage later)")
        song_off_var = tk.DoubleVar(value=float(plan_item.get("song_offset_sec") or 0.0) if isinstance(plan_item, dict) else 0.0)
        ttk.Label(s_box, textvariable=song_disp_var).grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Label(s_box, text="Start @ (s):").grid(row=0, column=1, padx=(0, 3))
        ttk.Spinbox(s_box, from_=0, to=600, width=6, textvariable=song_off_var).grid(row=0, column=2, padx=(0, 6))

        def _pick_song_file() -> None:
            fp = filedialog.askopenfilename(
                parent=win, title="Choose background song for Re-creation Clip",
                filetypes=[("Audio", "*.mp3 *.flac *.wav *.ogg *.m4a *.opus *.aac"), ("All files", "*.*")],
            )
            if fp:
                song_path_var.set(fp)
                song_disp_var.set(cpy.clean_song_title(fp))

        def _suggest_song_for_rec() -> None:
            sc = mm.detect_scene_vibe(
                title=title_var.get(),
                tags=moment.get("tags") or [],
                mood=moment.get("mood"),
                events=moment.get("events") or [],
                clip_duration_sec=float(dur_var.get() or 16.0),
            )

            def _picked(sp: str, stitle: str, off_s: float) -> None:
                song_path_var.set(sp)
                song_disp_var.set(stitle)
                song_off_var.set(round(off_s, 1))

            self._open_music_recommender(mode="masterplan", scene=sc, scene_title=title_var.get(), target={"on_pick": _picked})

        s_btns = ttk.Frame(s_box)
        s_btns.grid(row=0, column=3, sticky="e")
        ttk.Button(s_btns, text="Pick Song…", command=_pick_song_file).pack(side="left", padx=(0, 4))
        ttk.Button(s_btns, text="Suggest Music…", command=_suggest_song_for_rec).pack(side="left", padx=(0, 4))
        ttk.Button(s_btns, text="Clear Song", command=lambda: (song_path_var.set(""), song_disp_var.set("No song (silent AAC)"))).pack(side="left")

        r_bar = ttk.Frame(t_mp4)
        r_bar.grid(row=6, column=0, columnspan=2, sticky="ew")
        mp4_status_var = tk.StringVar(value="Renders 1080p 30fps H.264 + AAC MP4 directly into your Montage Clips folder.")
        ttk.Label(r_bar, textvariable=mp4_status_var, foreground=pal.get("muted", "#5b687c")).pack(side="left", fill="x", expand=True)

        def _do_render_mp4() -> None:
            clips_dir = mo_proj.project_clips_folder(self.mon_current)
            os.makedirs(clips_dir, exist_ok=True)
            dtag = (ctx["date_label"][:10] if ctx["date_label"] else "archive")
            def_name = rc._safe_filename(f"Recreation - {dtag} - {title_var.get()}", max_len=64) + ".mp4"
            out_p = filedialog.asksaveasfilename(
                parent=win, title="Save Re-creation Clip (.mp4)",
                initialdir=clips_dir, initialfile=def_name,
                defaultextension=".mp4", filetypes=[("MP4 video", "*.mp4")],
            )
            if not out_p:
                return
            si = style_cb.current()
            sid = st_ids[si] if 0 <= si < len(st_ids) else "cinematic_dark"
            imgs_p = [im["path"] for im in img_list]
            if sid == "ken_burns" and not imgs_p:
                sid = "cinematic_dark"

            def _prog(msg: str) -> None:
                def _upd(m_=msg):
                    if win.winfo_exists():
                        mp4_status_var.set(m_)
                self.root.after(0, _upd)

            def work(_d):
                return rc.render_recreation_video(
                    moment, out_p,
                    style=sid,
                    images=imgs_p,
                    duration_sec=float(dur_var.get() or 16.0),
                    title_override=title_var.get().strip(),
                    subtitle_override=sub_var.get().strip(),
                    date_label=ctx["date_label"],
                    script_lines=ctx["script"],
                    toast=ctx["toast"],
                    show_badge=bool(badge_var.get()),
                    show_chat_feed=bool(chat_var.get()),
                    song_path=song_path_var.get().strip(),
                    song_offset_sec=float(song_off_var.get() or 0.0),
                    progress=_prog,
                )

            def after(res):
                if win.winfo_exists():
                    mp4_status_var.set(f"Saved {os.path.basename(res['video'])} ({res['size_mb']} MB, {res['duration_sec']}s)!")
                self.log(f"Rendered Re-creation MP4: {res['video']} ({res['size_mb']} MB)\n")
                if add_mon_var.get() and self.mon_current:
                    self.mon_current["clips"].append(mo_proj.new_clip(
                        title=f"[Re-creation] {title_var.get().strip()}",
                        date=ctx["date_label"],
                        video_path=res["video"],
                        notes=f"MCSM Re-creation ({res['used_images']} screenshot(s))",
                        done=True,
                    ))
                    mo_proj.save_project(self.mon_current)
                    self._mon_render_tables()
                if isinstance(plan_item, dict) and getattr(self, "mp_current", None):
                    plan_item["done"] = True
                    plan_item["notes"] = f"Re-created MP4: {os.path.basename(res['video'])}"
                    mp_mod.save_plan(self.mp_current)
                    self._mp_render()
                par = win if win.winfo_exists() else self.root
                if win.winfo_exists():
                    rec_cancel_btn.configure(state="disabled")
                if messagebox.askyesno(
                    APP_NAME,
                    f"Re-creation clip ready!\n\nFile: {res['video']}\nLength: {res['duration_sec']}s ({res['size_mb']} MB)\n\n"
                    "Open in Explorer now?",
                    parent=par,
                ):
                    show_in_folder(res["video"])

            def on_rec_cancel():
                if win.winfo_exists():
                    rec_cancel_btn.configure(state="disabled")
                    mp4_status_var.set("Re-creation render cancelled.")

            rec_cancel_btn.configure(state="normal")
            self._run("Rendering Re-creation MP4…", work, after, cancelled=on_rec_cancel)

        ttk.Button(r_bar, text="🎬 Render Re-creation Clip (.mp4)", command=_do_render_mp4).pack(side="right")

        # ── TAB 2: Stage World Backup in Flashback (Film Live Re-enactment / Pan) ──
        t_stg = ttk.Frame(nb, padding=10)
        t_stg.columnconfigure(1, weight=1)
        t_stg.rowconfigure(3, weight=1)
        nb.add(t_stg, text="🌍 Stage World Backup in Flashback (Film Live)")

        bk = ctx.get("backup")
        ttk.Label(
            t_stg,
            text="Safely copies the closest server world backup into your PrismLauncher Flashback saves/ folder (originals stay untouched), "
                 "extracts exact player coordinates from playerdata, writes a filming script, and launches Flashback so you can record a live re-enactment or pan!",
            wraplength=840,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        ttk.Label(t_stg, text="Closest server backup:").grid(row=1, column=0, sticky="w", pady=4)
        bk_desc = (
            f"{bk['backup_name']}  ·  World: {bk['level_name']}  ·  MC {bk['version'] or '?'}  ({bk['delta_days']:+.1f} days from moment)"
            if bk else "No world backup found in this library."
        )
        ttk.Label(t_stg, text=bk_desc, font=("Segoe UI", 9, "bold")).grid(row=1, column=1, sticky="w", padx=(8, 0), pady=4)

        ttk.Label(t_stg, text="Flashback instance:").grid(row=2, column=0, sticky="w", pady=4)
        all_insts = ctx.get("all_instances") or []
        inst_labels = [f"{fb.get('name') or fb['path']}  (MC {fb.get('mc') or '?'})" for fb in all_insts]
        matched = ctx.get("matched_instance")
        def_i = next((i for i, fb in enumerate(all_insts) if matched and fb["path"] == matched["path"]), 0) if all_insts else -1
        inst_var = tk.StringVar(value=inst_labels[def_i] if def_i >= 0 else "No PrismLauncher Flashback instance found")
        inst_cb = ttk.Combobox(t_stg, textvariable=inst_var, state="readonly", values=inst_labels)
        inst_cb.grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=4)

        # Teleport commands + chronological event script preview
        sc_box = ttk.LabelFrame(t_stg, text="Player Coordinates (/tp Commands) & Exact Moment Script", padding=6)
        sc_box.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(6, 8))
        sc_box.columnconfigure(0, weight=1)
        sc_box.rowconfigure(0, weight=1)
        sc_txt = tk.Text(sc_box, wrap="word", font=("Consolas", 9),
                         bg=pal.get("field", "#ffffff"), fg=pal.get("fg", "#1f2328"))
        sc_txt.grid(row=0, column=0, sticky="nsew")
        sc_sb = ttk.Scrollbar(sc_box, orient="vertical", command=sc_txt.yview)
        sc_sb.grid(row=0, column=1, sticky="ns")
        sc_txt.configure(yscrollcommand=sc_sb.set)

        tp_default = ctx["coords"][0]["tp_cmd"] if ctx["coords"] else "/gamemode spectator"
        preview_lines = ["TELEPORT COMMANDS (from backup playerdata):"]
        if ctx["coords"]:
            for c in ctx["coords"]:
                preview_lines.append(f"  {c['player']:18s} ->  {c['tp_cmd']}")
        else:
            preview_lines.append("  (No playerdata coords found; start at World Spawn)")
        preview_lines += ["", "EXACT SERVER LOG EVENTS TO RE-CREATE:"]
        for ev in ctx["script"]:
            preview_lines.append(f"  +{ev['offset_sec']:5.1f}s  {ev['display']}")
        sc_txt.insert("1.0", "\n".join(preview_lines))

        stg_bar = ttk.Frame(t_stg)
        stg_bar.grid(row=4, column=0, columnspan=2, sticky="ew")
        launch_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(stg_bar, text="Launch PrismLauncher after staging", variable=launch_var).pack(side="left", padx=(0, 8))

        def _copy_tp() -> None:
            win.clipboard_clear()
            win.clipboard_append(tp_default)
            stg_status_var.set(f"Copied: {tp_default}")

        def _do_stage_world() -> None:
            if not bk:
                messagebox.showinfo(APP_NAME, "No world backup is available to stage in this library.", parent=win)
                return
            ii = inst_cb.current()
            if ii < 0 or ii >= len(all_insts):
                messagebox.showinfo(APP_NAME, "No PrismLauncher Flashback instance detected.", parent=win)
                return
            inst = all_insts[ii]

            def _prog(msg: str) -> None:
                def _upd(m_=msg):
                    if win.winfo_exists():
                        stg_status_var.set(m_)
                self.root.after(0, _upd)

            def work(_d):
                return rc.stage_flashback_world(
                    world_dir, moment, instance_info=inst, data=self.data,
                    launch=bool(launch_var.get()), progress=_prog,
                )

            def after(res):
                self.root.clipboard_clear()
                self.root.clipboard_append(res["tp_cmd"])
                msg = f"Staged '{res['save_name']}' in {res['instance']} — /tp command copied to clipboard!"
                if win.winfo_exists():
                    rec_cancel_btn.configure(state="disabled")
                    stg_status_var.set(msg)
                self.log(msg + "\n")
                par = win if win.winfo_exists() else self.root
                messagebox.showinfo(
                    APP_NAME,
                    f"World stage ready in {res['instance']}!\n\n"
                    f"Singleplayer save: {res['save_name']}\n"
                    f"Based on backup: {res['backup_name']} (MC {res['mc_version'] or '?'})\n"
                    f"Teleport command (copied to clipboard!):\n  {res['tp_cmd']}\n\n"
                    "Open Singleplayer -> choose this world -> paste /tp -> hit Flashback Record!",
                    parent=par,
                )

            def on_stg_cancel():
                if win.winfo_exists():
                    rec_cancel_btn.configure(state="disabled")
                    stg_status_var.set("World staging cancelled.")

            rec_cancel_btn.configure(state="normal")
            self._run("Staging world backup copy for Flashback…", work, after, cancelled=on_stg_cancel)

        ttk.Button(stg_bar, text="Copy /tp Command", command=_copy_tp).pack(side="left", padx=(0, 6))
        ttk.Button(stg_bar, text="🌍 Stage World Copy in Flashback", command=_do_stage_world).pack(side="right")

        stg_status_var = tk.StringVar(value="")
        foot = ttk.Frame(outer)
        foot.grid(row=2, column=0, sticky="ew")
        ttk.Label(foot, textvariable=stg_status_var, foreground=pal.get("muted", "#5b687c")).pack(side="left", fill="x", expand=True)
        rec_cancel_btn = ttk.Button(foot, text="⏹ Cancel", state="disabled", command=lambda: (self._cancel_job(), stg_status_var.set("Cancelling…"), mp4_status_var.set("Cancelling…")))
        rec_cancel_btn.pack(side="right", padx=(6, 6))
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")

        add_button_tips(win)

    def _fm_send_to_montage(self) -> None:
        from datetime import datetime
        from . import montage as mo_proj
        m = self._fm_selected()
        if m is None or not self.mon_current:
            messagebox.showinfo(APP_NAME, "Select a moment first.")
            return
        dt = datetime.fromtimestamp(m["start"] / 1000).strftime("%Y-%m-%d %H:%M")
        self.mon_current["clips"].append(mo_proj.new_clip(
            title=m.get("title") or "Moment",
            date=dt,
            mc_version=m.get("mc") or "",
            highlight_id=m["id"],
            transition=self.mon_current.get("default_transition", "fade"),
        ))
        mo_proj.save_project(self.mon_current)
        self._mon_render_tables()
        self.hist_status_var.set(f"Added '{m['title']}' to '{self.mon_current['name']}' (Montage tab).")

    def _fm_export_kept(self) -> None:
        if self.data is None:
            messagebox.showinfo(APP_NAME, "Load your server or library world first.")
            return
        from . import fbpanel, flashback as fbm, highlights as hl, moments as mo

        def work(data):
            hl_store, _tri = mo.world_stores(data)
            items = hl_store.list()
            if not items:
                raise ValueError("No Kept highlights yet — click 'Keep' (or press K) on moments first.")
            out_dir = os.path.dirname(os.path.abspath(hl_store.path))
            res = hl.export(
                data, items, lambda r: cli._replay_file(data, r), out_dir, None,
                data.world.get("level_name") or "world",
                progress=print,
                pick_dir=lambda r: fbm.find_flashback_dir(None, r.mc_version, exact=True),
            )
            fb_dirs = sorted({os.path.dirname(os.path.dirname(c["file"]))
                              for c in (res.get("copies") or []) if c.get("file")})
            if fb_dirs:
                fbpanel.write_all(data, fb_dirs, say=print)
            return res

        def after(res):
            n = len(res.get("copies") or [])
            msg = f"Exported {n} safe copy(s) to their matching Flashback instances (events synced)."
            self.hist_status_var.set(msg)
            self.log(msg + "\n")
            self._vid_refresh_panels()

        self._run("Exporting Kept highlights to Flashback…", work, after)

    def _history_start(self, story: bool = False) -> None:
        if self.history is not None and self.history_url:
            appwindow.open_page(self.history_url + ("?story=1" if story else ""))      # already running
            return
        if self.data is None:
            messagebox.showinfo(APP_NAME, "Load your server or a library world first (Library tab: select the world, "
                                          "then 'Load this world' or 'Watch the server story').")
            return
        if self.busy:
            return
        argv = ["history", *self._common_argv(), "--no-browser"]
        if not self.hist_replays_var.get():
            argv.append("--no-replays")
        if self.hist_tracks_var.get() and self.hist_tracks_dir.get().strip():
            argv += ["--tracks", self.hist_tracks_dir.get().strip()]
        if not self.hist_all_terrain_var.get():
            argv += ["--terrain", "newest"]
        args = cli.parse_args(argv)
        paths = [p.strip() for p in self.server_var.get().split(SEP.strip()) if p.strip()]
        newest = self.data.backups[-1]["path"] if self.data.backups else (paths[-1] if paths else None)
        stack = contextlib.ExitStack()

        def work(data):
            try:
                print("Starting the history viewer…")
                return cli.start_history(args, data, stack, newest)
            except BaseException:
                stack.close()
                raise

        def after(result):
            from . import flashback as fbm
            hm, url = result
            self.history, self.history_url, self.history_stack = hm, url, stack
            self.hist_status_var.set(
                f"Running at {url}. Player paths and terrain keep loading in the background; the page fills "
                f"in as they arrive. Keep this window open.\nHighlights are saved in {hm.highlights.path}; "
                + "copies go into the Flashback of each recording's own Minecraft version (Flashback only opens a "
                  "recording in its version): " + (fbm.describe_targets(hm.export_targets()) or "no recordings")
                + ". Versions without a Flashback here get a 'Flashback for Minecraft <version>' folder next to that "
                  "file; add an instance of that version with Fabric and Flashback to use them.")
            self.hist_start_btn.configure(state="disabled")
            self.hist_stop_btn.configure(state="normal")
            self.hist_open_btn.configure(state="normal")
            self.log(f"History viewer running at {url}\n")
            appwindow.open_page(url + ("?story=1" if story else ""))

        self._run("History viewer", work, after)

    def _history_stop(self) -> None:
        if self.history is not None:
            self.history.stop()
            self.history = None
        self.history_stack.close()
        self.history_url = None
        self.hist_status_var.set("Stopped.")
        self.hist_start_btn.configure(state="normal" if self.data is not None else "disabled")
        self.hist_stop_btn.configure(state="disabled")
        self.hist_open_btn.configure(state="disabled")

    def _tab_export(self, nb) -> ttk.Frame:
        f = ttk.Frame(nb, padding=12)
        ttk.Label(f, text="Raw data for spreadsheets or your own tools (see docs/DATA_MODEL.md).",
                  wraplength=640).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        self._button(f, "SQLite database…", lambda: self._export("sqlite"), row=1, column=0, sticky="w")
        self._button(f, "JSON file…", lambda: self._export("json"), row=1, column=1, sticky="w", padx=6)
        self._button(f, "CSV files (folder)…", lambda: self._export("csv"), row=1, column=2, sticky="w")
        return f

    def _build_log(self) -> None:
        # The loading bar: shown while a job runs, with what it's doing and a Cancel button.
        self.job_frame = ttk.Frame(self)
        self.job_frame.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        self.job_frame.columnconfigure(1, weight=1)
        self.job_text = tk.StringVar()
        ttk.Label(self.job_frame, textvariable=self.job_text, width=46, anchor="w").grid(row=0, column=0, sticky="w")
        self.job_bar = ttk.Progressbar(self.job_frame, mode="indeterminate")
        self.job_bar.grid(row=0, column=1, sticky="ew", padx=6)
        self.job_cancel = ttk.Button(self.job_frame, text="Cancel", command=self._cancel_job)
        self.job_cancel.grid(row=0, column=2)
        self.job_frame.grid_remove()
        self.job: jobs.Job | None = None
        ttk.Label(self, text="Output").grid(row=2, column=0, sticky="w")
        frame = ttk.Frame(self)
        frame.grid(row=3, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.log_text = tk.Text(frame, height=7, wrap="word", state="disabled",
                                font=("Consolas" if sys.platform.startswith("win") else "TkFixedFont", 9))
        self.log_text.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(frame, command=self.log_text.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.log_text["yscrollcommand"] = sb.set

    # ----------------------------------------------------------------- helpers
    def log(self, text: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.load_btn.configure(state="disabled" if busy else "normal")
        for b in self.action_buttons:
            needs_data = b.cget("text") != "Detect BPM only"
            b.configure(state="disabled" if busy or (needs_data and self.data is None) else "normal")
        self.root.configure(cursor="watch" if busy else "")

    def _show_job(self, title: str | None) -> None:
        """Show the loading bar for a job (*title*), or hide it (None)."""
        if title is None:
            self.job_bar.stop()
            self.job_frame.grid_remove()
            return
        self.job_text.set(title + "…")
        self.job_bar.configure(mode="indeterminate", value=0)
        self.job_bar.start(12)
        self.job_cancel.configure(state="normal", text="Cancel")
        self.job_frame.grid()

    def _job_progress(self, done, total, text) -> None:
        if text:
            self.job_text.set(text)
        if total:
            if str(self.job_bar.cget("mode")) != "determinate":
                self.job_bar.stop()
                self.job_bar.configure(mode="determinate")
            self.job_bar.configure(maximum=total, value=min(done or 0, total))
        elif str(self.job_bar.cget("mode")) != "indeterminate":
            self.job_bar.configure(mode="indeterminate", value=0)
            self.job_bar.start(12)

    def _cancel_job(self) -> None:
        if self.job is not None:
            self.job.cancel()
            self.job_text.set("Cancelling… (stopping process immediately)")
            self.job_cancel.configure(state="disabled")

    def _poll(self) -> None:
        try:
            while True:
                item = self.q.get_nowait()
                kind, payload = item[0], item[1]
                if kind == "log":
                    self.log(payload)
                elif kind == "progress":
                    job, args = payload
                    if job is self.job:
                        self._job_progress(*args)
                elif kind == "done":
                    job, exclusive, then = payload if isinstance(payload, tuple) else (None, True, payload)
                    if job is None or job is self.job:
                        self.job = None
                        self._show_job(None)
                    if exclusive:
                        self._set_busy(False)
                    if callable(then):
                        try:
                            then()
                        except Exception as exc:   # (a window closed meanwhile...: noted, the app goes on)
                            import traceback
                            self.log(f"(after a job: {type(exc).__name__}: {exc})")
                            traceback.print_exc()
        except queue.Empty:
            pass
        finally:
            self.after(100, self._poll)

    def _run(self, title: str, work, after=None, cancelled=None, quiet: bool = False,
             exclusive: bool = True) -> None:
        """Run ``work(data)`` on a thread, streaming its printed output to the log, with the loading bar
        (progress from :mod:`mcsm.progress`) and its Cancel button. *cancelled*: called after a cancel.

        *exclusive* jobs are one at a time (the buttons wait); a non-exclusive one (reading the library
        list) runs beside them, doesn't print, and gives the bar up to any exclusive job that starts."""
        if exclusive and self.busy:
            return
        if exclusive:
            self._set_busy(True)
        if not quiet:
            self.log(f"\n--- {title} ---\n")
        writer = _QueueWriter(self.q)
        job = jobs.Job(lambda d, t, txt: self.q.put(("progress", (job, (d, t, txt)))))
        if exclusive or self.job is None:
            self.job = job
            self._show_job(title)

        def done(then):
            self.q.put(("done", (job, exclusive, then)))

        def target():
            jobs.set_job(job)
            try:
                if exclusive:
                    with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
                        result = work(self.data)
                else:
                    result = work(self.data)
                done((lambda: after(result)) if after else None)
            except jobs.Cancelled:
                self.q.put(("log", f"{title}: cancelled.\n"))
                done(cancelled)
            except SystemExit as exc:  # cli helpers use SystemExit for user errors
                self.q.put(("log", f"Error: {exc}\n"))
                done(None)
            except Exception as exc:  # noqa: BLE001 - show anything to the user
                msg = str(exc)
                self.q.put(("log", f"Error: {msg}\n"))
                self.q.put(("log", traceback.format_exc()))
                done(lambda: messagebox.showerror(APP_NAME, msg))
            finally:
                jobs.set_job(None)

        threading.Thread(target=target, daemon=True).start()

    def _common_argv(self) -> list[str]:
        argv = ["server-already-loaded"]
        if self.tz_var.get().strip():
            argv += [f"--tz={self.tz_var.get().strip()}"]  # (one argument: "-05:00" isn't taken for an option)
        return argv

    # ----------------------------------------------------------------- pickers
    def _pick_zip(self):
        ps = filedialog.askopenfilenames(title="Choose the server backup(s) – select several to merge them",
                                         filetypes=[("Zip files", "*.zip"), ("All files", "*.*")])
        if ps:
            self.server_var.set(SEP.join(ps))
            self._load()

    def _add_backup(self):
        ps = filedialog.askopenfilenames(title="Add backup(s) to merge", filetypes=[("Zip files", "*.zip"), ("All files", "*.*")])
        if ps:
            have = [p.strip() for p in self.server_var.get().split(SEP.strip()) if p.strip()]
            self.server_var.set(SEP.join(have + [p for p in ps if p not in have]))
            self._load()

    def _pick_folder(self):
        p = filedialog.askdirectory(title="Choose the server folder")
        if p:
            self.server_var.set(p)
            self._load()

    def _pick_dir(self, var):
        p = filedialog.askdirectory(title="Choose a folder", initialdir=var.get() or _documents_dir())
        if p:
            var.set(p)

    def _pick_music(self):
        p = filedialog.askopenfilename(title="Choose a song", filetypes=[
            ("Audio", "*.wav *.mp3 *.ogg *.flac *.m4a *.aac"), ("All files", "*.*")])
        if p:
            self.music_var.set(p)

    def _pick_replay(self):
        p = filedialog.askopenfilename(title="Choose a replay", filetypes=[
            ("Replays (ReplayMod .mcpr, Flashback .zip)", "*.mcpr *.zip"), ("All files", "*.*")])
        if not p or self.data is None:
            return
        from .replays import read_replay
        try:
            r = read_replay(p, self.data.root, {pl.uuid: pl.name for pl in self.data.players.values() if pl.uuid})
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"Could not read replay (is it a ReplayMod .mcpr or Flashback .zip?): {exc}")
            return
        r.path = os.path.abspath(p)
        self.data.replays.append(r)
        self._fill_replays(select=len(self.data.replays) - 1)

    def _fill_replays(self, select: int = 0):
        items = []
        for i, r in enumerate(self.data.replays if self.data else [], start=1):
            when = r.start.astimezone().strftime("%Y-%m-%d %H:%M") if r.start else "?"
            who = r.recorded_player or ", ".join(r.player_names[:3])
            kind = "Flashback" if r.format == "flashback" else "ReplayMod"
            if r.unfinished:
                kind += ", unfinished"
            items.append(f"{i}. {when}  ({format_hms(r.duration_ms / 1000)})  {who}  –  {kind}  –  "
                         f"{os.path.basename(r.path.rstrip('/'))}")
        self.replay_combo["values"] = items
        self._fb_replays = [r for r in (self.data.replays if self.data else [])
                            if r.format == "flashback" and not r.unfinished]
        fb_items = [items[self.data.replays.index(r)] for r in self._fb_replays]
        self.fb_combo["values"] = fb_items
        if fb_items:
            self.fb_combo.current(0)
        else:
            self.fb_combo.set("No finished Flashback replays in this download")
        if items:
            self.replay_combo.current(min(select, len(items) - 1))
            self.mode_var.set("replay")
        else:
            self.replay_combo.set("No replays found in this server")
            self.mode_var.set("manual")

    # ----------------------------------------------------------------- actions
    def _load(self, then=None):
        path = self.server_var.get().strip()
        if not path:
            messagebox.showinfo(APP_NAME, "Choose your server .zip or folder first.")
            return
        try:
            tz = parse_tz(self.tz_var.get()) if self.tz_var.get().strip() else None
            latest = date.fromisoformat(self.latest_var.get().strip()) if self.latest_var.get().strip() else None
        except ValueError as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return
        self.status_var.set("Loading… (big servers can take a minute)")

        paths = [p.strip() for p in path.split(SEP.strip()) if p.strip()]
        stack = contextlib.ExitStack()
        tz_spec = self.tz_var.get().strip()             # read here: tkinter values only on the main thread

        def work(_):
            # Backups stay (selectively) extracted while loaded: Flashback copies and
            # timelapses read full replays from them later. Closed on the next load / exit.
            try:
                from . import loadcache                       # the saved result when nothing changed
                data = loadcache.load(paths, stack, tz=tz, tz_spec=tz_spec, latest=latest)
                from . import ignore
                left_out = ignore.apply(data)             # players who were never supposed to join
                if left_out:
                    print(f"Ignored players left out: {', '.join(left_out)}")
                return data, cli.live_settings(data.root)
            except BaseException:
                stack.close()
                raise

        def after(result):
            data, live_cfg = result
            if self.history is not None:       # (it reads the old server's extracted files: stopped before they go)
                self._history_stop()
                self.log("The history viewer was stopped: another server was loaded.")
            self.server_stack.close()          # release the previously loaded backup(s)
            self.server_stack = stack
            self.data = data
            # Pre-fill the Live map tab from the download's server.properties.
            if live_cfg.get("port"):
                self.live_port_var.set(str(live_cfg["port"]))
            if live_cfg.get("password") and not self.live_pw_var.get():
                self.live_pw_var.set(live_cfg["password"])
            from . import updater
            s = updater.load_settings()                  # opened again when the app starts
            s["last_loaded"] = {"path": path, "tz": self.tz_var.get().strip(), "latest": self.latest_var.get().strip()}
            updater.save_settings(s)
            merged = f"{len(data.backups)} backups merged, " if data.backups else ""
            self.status_var.set(f"Loaded: {merged}{len(data.players)} players, {len(data.events):,} events, "
                                f"{len(data.replays)} replays.  Time zone: {data.timezone_info}"
                                + ("  (saved result: nothing changed since last time)"
                                   if getattr(data, "loaded_from_cache", False) else ""))
            self._fill_replays()
            self._fm_scan()
            self._set_busy(False)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                cli.run_summary(data)
            self.log(buf.getvalue())
            if then:
                then()

        self._run("Loading server", work, after,
                  cancelled=lambda: self.status_var.set("Loading cancelled." if self.data is None else
                                                        "Loading cancelled: the server loaded before is still loaded."))

    def _report(self):
        name = (self.data.world.get("level_name") or "server") if self.data else "server"
        safe = "".join(c if c.isalnum() or c in "-_ " else "_" for c in str(name)).strip() or "server"
        out = filedialog.asksaveasfilename(title="Save report as", defaultextension=".html",
                                           initialdir=_documents_dir(), initialfile=f"{safe} report.html",
                                           filetypes=[("Web page", "*.html")])
        if not out:
            return
        argv = ["report", *self._common_argv(), "-o", out]
        if self.title_var.get().strip():
            argv += ["--title", self.title_var.get().strip()]
        args = cli.parse_args(argv)
        self._run("Statistics report", lambda d: cli.run_report(d, args),
                  after=lambda _r: webbrowser.open("file:///" + os.path.abspath(out).replace(os.sep, "/").lstrip("/")))

    def _export(self, kind: str):
        if kind == "csv":
            out = filedialog.askdirectory(title="Folder for the CSV files", initialdir=_documents_dir())
        else:
            ext = ".sqlite" if kind == "sqlite" else ".json"
            out = filedialog.asksaveasfilename(title="Save as", defaultextension=ext, initialdir=_documents_dir(),
                                               initialfile="server" + ext)
        if not out:
            return
        args = cli.parse_args(["export", *self._common_argv(), f"--{kind}", out])
        self._run(f"Export {kind}", lambda d: cli.run_export(d, args),
                  after=lambda _r: open_path(out if kind == "csv" else os.path.dirname(out)))

    def _sync(self):
        argv = ["sync", *self._common_argv(), "-o", self.outdir_var.get().strip() or "mcsm-markers"]
        if self.mode_var.get() == "replay":
            idx = self.replay_combo.current()
            if idx < 0 or not self.data or not self.data.replays:
                messagebox.showinfo(APP_NAME, "Pick a replay, or choose 'Other footage' and type its start time.")
                return
            argv += ["--replay", str(idx + 1)]
        else:
            if not self.video_start_var.get().strip():
                messagebox.showinfo(APP_NAME, "Type the real date and time at 0:00 of your video.")
                return
            argv += ["--video-start", self.video_start_var.get().strip()]
        for flag, var in (("--render-start", self.render_start_var), ("--length", self.length_var),
                          ("--speed", self.speed_var), ("--fps", self.fps_var), ("--players", self.players_var),
                          ("--music", self.music_var), ("--bpm", self.bpm_var), ("--beat-offset", self.offset_var)):
            if var.get().strip():
                argv += [flag, var.get().strip()]
        types = [t for t, v in self.type_vars.items() if v.get()]
        if not types:
            messagebox.showinfo(APP_NAME, "Tick at least one kind of event.")
            return
        argv += ["--types", ",".join(types)]
        song, target = self.align_song_var.get().strip(), self.align_target_var.get().strip()
        if song or target:
            if not (song and target):
                messagebox.showinfo(APP_NAME, "For alignment fill in both the song time and where it should land "
                                              "(a marker like #12, or a video time like 3:40).")
                return
            argv += ["--music-align", f"{song}={target}"]
        argv += ["--snap", self.snap_var.get(), "--beat-markers", self.beatmk_var.get()]
        try:
            args = cli.parse_args(argv)
        except SystemExit:
            messagebox.showerror(APP_NAME, "One of the values is not valid (check speed and FPS are numbers).")
            return
        out_dir = args.out
        self._run("Video & music sync", lambda d: cli.run_sync(d, args), after=lambda _r: open_path(out_dir)
                  if os.path.isdir(out_dir) else None)

    def _detect_bpm(self):
        song = self.music_var.get().strip()
        if not song:
            self._pick_music()
            song = self.music_var.get().strip()
            if not song:
                return
        args = cli.parse_args(["music", song])

        self._run("Beat detection", lambda _d: cli.cmd_music(args))

    # --- Master Plan tab (Ideation, Story Arc & Fixed Sequence Order Maker) --------------------------

    def _tab_master_plan(self, nb) -> ttk.Frame:
        f = ttk.Frame(nb, padding=10)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(4, weight=1, minsize=180)

        # Row 0: Year filter, Master Plan selector, Auto-Build Draft, Rename/Organize, Lock Order
        top = ttk.Frame(f)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(top, text="Year:").pack(side="left", padx=(0, 3))
        self.mp_year_filter_var = tk.StringVar(value="All years")
        self.mp_year_filter_cb = ttk.Combobox(
            top, textvariable=self.mp_year_filter_var, state="readonly", width=10,
            values=["All years", "2025", "2026"],
        )
        self.mp_year_filter_cb.pack(side="left", padx=(0, 8))
        self.mp_year_filter_cb.bind("<<ComboboxSelected>>", lambda _e: self._mp_refresh_list())

        ttk.Label(top, text="Master Plan:", font=("", 9, "bold")).pack(side="left", padx=(0, 5))
        self.mp_plan_var = tk.StringVar()
        self.mp_plan_combo = ttk.Combobox(top, textvariable=self.mp_plan_var, state="readonly", width=36)
        self.mp_plan_combo.pack(side="left", padx=(0, 6))
        self.mp_plan_combo.bind("<<ComboboxSelected>>", lambda _e: self._mp_load_selected())
        ttk.Button(top, text="✨ Auto-Build Draft…", command=self._mp_auto_build_dialog).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="✏ Rename / Info…", command=self._mp_rename_plan).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="🗂 Manage Plans…", command=self._mp_manage_plans_dialog).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="+ New Plan…", command=self._mp_new_plan).pack(side="left", padx=(0, 8))
        self.mp_lock_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            top, text="🔒 Lock Order", variable=self.mp_lock_var, command=self._mp_toggle_lock,
        ).pack(side="left", padx=(0, 6))
        self.mp_summary_var = tk.StringVar(value="Build or load a Master Plan to lock in your sequence.")
        ttk.Label(top, textvariable=self.mp_summary_var, foreground="gray").pack(side="right")

        # Row 1: Story Arc & Continuous Music Strip (visual energy curve + song blocks + Act dividers)
        self.mp_arc_canvas = tk.Canvas(
            f, height=66, bg="#141923", highlightthickness=1, highlightbackground="#30363d", cursor="hand2",
        )
        self.mp_arc_canvas.grid(row=1, column=0, sticky="ew", pady=(0, 3))
        self.mp_arc_canvas.bind("<Configure>", lambda _e: self._mp_draw_arc())
        self.mp_arc_canvas.bind("<Button-1>", self._mp_arc_click)

        # Row 1b: Inside-Recording Multi-Track Mini-Timeline (shows ALL songs, timelapses, keyframes, markers & captions of selected shot!)
        rec_box = ttk.Frame(f)
        rec_box.grid(row=2, column=0, sticky="ew", pady=(0, 5))
        rec_box.columnconfigure(0, weight=1)
        self.mp_rec_hdr_var = tk.StringVar(
            value="Selected Recording Timeline — click any shot below to inspect all its songs, timelapses, keyframes, markers & captions"
        )
        ttk.Label(rec_box, textvariable=self.mp_rec_hdr_var, foreground="gray", font=("Segoe UI", 8)).grid(
            row=0, column=0, sticky="w", pady=(0, 2)
        )
        self.mp_rec_canvas = tk.Canvas(
            rec_box, height=84, bg="#111622", highlightthickness=1, highlightbackground="#30363d", cursor="crosshair",
        )
        self.mp_rec_canvas.grid(row=1, column=0, sticky="ew")
        self._mp_rec_tl_data: dict | None = None
        self.mp_rec_canvas.bind("<Configure>", lambda _e: self._draw_recording_timeline(
            self.mp_rec_canvas, self._mp_rec_tl_data, self.mp_rec_hdr_var))
        self.mp_rec_canvas.bind("<Motion>", lambda ev: self._recording_timeline_hover(
            self.mp_rec_canvas, self._mp_rec_tl_data, self.mp_rec_hdr_var, ev.x))

        # Row 3: Ideation, Act Organization & Reordering toolbar
        act = ttk.Frame(f)
        act.grid(row=3, column=0, sticky="ew", pady=(0, 5))
        ttk.Button(act, text="+ From Flashback…", command=self._mp_add_from_flashback).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="+ From Moments…", command=self._mp_add_from_moments).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="+ From Discord…", command=self._mp_add_from_discord).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="🎬 Timeline Picker…", command=self._open_credits_montage_studio).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="+ Custom Shot / Pan…", command=self._mp_add_custom_shot).pack(side="left", padx=(0, 6))
        ttk.Button(act, text="Edit Shot…", command=self._mp_edit_shot).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="🎵 Pick / Suggest Song…", command=self._mp_pick_song).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="Apply Song to Act", command=self._mp_apply_song_to_act).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="🎵 Bulk Songs…", command=self._mp_bulk_songs_dialog).pack(side="left", padx=(0, 6))
        ttk.Button(act, text="▲", width=3, command=lambda: self._mp_move_shot(-1)).pack(side="left", padx=(0, 2))
        ttk.Button(act, text="▼", width=3, command=lambda: self._mp_move_shot(1)).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="Set #", command=self._mp_set_position).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="📁 Move to Act…", command=self._mp_move_shot_to_act).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="Toggle Done", command=self._mp_toggle_done).pack(side="left", padx=(0, 3))
        ttk.Button(act, text="Remove Shot", command=self._mp_remove_shot).pack(side="left", padx=(0, 6))
        ttk.Label(act, text="Act:").pack(side="left", padx=(0, 3))
        self.mp_act_filter_var = tk.StringVar(value="All acts")
        self.mp_act_filter_cb = ttk.Combobox(act, textvariable=self.mp_act_filter_var, state="readonly", width=18, values=["All acts"])
        self.mp_act_filter_cb.pack(side="left", padx=(0, 3))
        self.mp_act_filter_cb.bind("<<ComboboxSelected>>", lambda _e: self._mp_render())
        ttk.Button(act, text="📂 Manage Acts…", command=self._mp_manage_acts_dialog).pack(side="left")

        # Row 4: Fixed Master Sequence table (multi-select enabled for bulk music/act changes!)
        twrap = ttk.Frame(f)
        twrap.grid(row=4, column=0, sticky="nsew", pady=(0, 6))
        twrap.columnconfigure(0, weight=1)
        twrap.rowconfigure(0, weight=1)
        cols = ("num", "act", "kind", "title", "vibe", "len", "movie_at", "song", "yt", "status", "cam")
        tree = ttk.Treeview(twrap, columns=cols, show="headings", height=12, selectmode="extended")
        for cid, hd, w, anc, st in (
            ("num", "#", 38, "center", False),
            ("act", "Act / Chapter", 165, "w", False),
            ("kind", "Type", 96, "w", False),
            ("title", "Shot / Moment", 225, "w", True),
            ("vibe", "Vibe", 86, "center", False),
            ("len", "Len", 48, "e", False),
            ("movie_at", "Movie @", 80, "center", False),
            ("song", "Song & Split", 195, "w", True),
            ("yt", "YouTube", 86, "center", False),
            ("status", "Status", 104, "w", False),
            ("cam", "Camera / Direction", 180, "w", True),
        ):
            tree.heading(cid, text=hd)
            tree.column(cid, width=w, anchor=anc, stretch=st)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb = ttk.Scrollbar(twrap, orient="vertical", command=tree.yview)
        vsb.grid(row=0, column=1, sticky="ns")
        hsb = ttk.Scrollbar(twrap, orient="horizontal", command=tree.xview)
        hsb.grid(row=1, column=0, sticky="ew")
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.bind("<Double-1>", self._mp_on_double_click)
        tree.bind("<<TreeviewSelect>>", lambda _e: self._mp_on_select())
        tree.bind("<Button-3>", self._mp_context_menu)
        self.mp_tree = tree

        # Row 5: Live selected-shot / selected-Act details & warnings
        det = ttk.LabelFrame(f, text="Selected Shot / Act Details & Continuity Check", padding=(8, 4))
        det.grid(row=5, column=0, sticky="ew", pady=(0, 6))
        det.columnconfigure(0, weight=1)
        self.mp_detail_var = tk.StringVar(value="Select any shot or Act header above to see exact movie timestamps, songs used, keyframes, camera notes, and warnings.")
        ttk.Label(det, textvariable=self.mp_detail_var, wraplength=1040, justify="left").grid(row=0, column=0, sticky="w")
        self.mp_act_detail_btn = ttk.Button(det, text="🔍 Full Act Breakdown…", command=self._mp_show_act_details_dialog)
        self.mp_act_detail_btn.grid(row=0, column=1, sticky="ne", padx=(8, 0))

        # Row 6: Fixed-Order Sync & Export Footer
        bot = ttk.Frame(f)
        bot.grid(row=6, column=0, sticky="ew")
        ttk.Button(bot, text="📌 Apply Order → Flashback", command=self._mp_apply_to_flashback).pack(side="left", padx=(0, 5))
        ttk.Button(bot, text="🔄 Sync from Flashback", command=self._mp_sync_from_flashback).pack(side="left", padx=(0, 5))
        ttk.Button(bot, text="🎞 Sync → Montage", command=self._mp_sync_to_montage).pack(side="left", padx=(0, 5))
        ttk.Button(bot, text="🛡 Copyright Test Plan", command=lambda: self._open_copyright_test_dialog(source="masterplan")).pack(side="left", padx=(0, 5))
        ttk.Button(bot, text="▶ Open in Flashback", command=self._mp_open_in_flashback).pack(side="left", padx=(0, 5))
        ttk.Button(bot, text="📄 Export Shot Sheet…", command=self._mp_export_sheet).pack(side="left", padx=(0, 5))
        ttk.Button(bot, text="✅ Pre-Flight & YouTube…", command=self._mp_preflight_youtube_dialog).pack(side="left", padx=(0, 5))
        ttk.Button(bot, text="🎬 Assemble Final Movie & YT Chapters…", command=self._mp_open_movie_assembler).pack(side="left", padx=(0, 5))
        ttk.Button(bot, text="📊 Project Stats", command=self._show_project_stats_dialog).pack(side="left", padx=(0, 5))
        ttk.Button(bot, text="Refresh", command=self._mp_refresh_live).pack(side="left", padx=(0, 10))
        self.mp_status_var = tk.StringVar(value="")
        ttk.Label(bot, textvariable=self.mp_status_var, foreground="gray").pack(side="left", fill="x", expand=True)

        self.mp_plans: list[dict] = []
        self.mp_current: dict | None = None
        self.mp_timeline: dict = {"rows": []}
        self._mp_arc_rects: list[tuple[float, float, str]] = []
        self.after(260, self._mp_refresh_list)
        return f

    def _mp_refresh_list(self, select_id: str | None = None) -> None:
        from . import masterplan as mp_mod
        all_plans = mp_mod.list_plans()
        if not all_plans:
            # First-time bootstrap: build a smart starter 2025 Master Plan from existing Flashback edits + Peaceful Outro!
            try:
                starter = mp_mod.auto_build_plan(
                    name="2025 Master Plan",
                    year="2025",
                    group="Active / Main",
                    template="classic_arc",
                    include_existing=True,
                    include_moments=bool(getattr(self, "fm_all_moments", None)),
                    max_moments=6,
                    include_peaceful_outro=True,
                    auto_pick_songs=True,
                    panels=self.fb_panel_rows or None,
                    moments=getattr(self, "fm_all_moments", None) or None,
                )
                all_plans = [starter]
            except Exception:
                all_plans = [mp_mod.create_plan("2025 Master Plan", year="2025", group="Active / Main")]

        # Refresh Year filter choices dynamically from saved plans
        yrs = sorted({str(p.get("year") or "").strip() for p in all_plans if (p.get("year") or "").strip()})
        for base_y in ("2025", "2026"):
            if base_y not in yrs:
                yrs.append(base_y)
        yrs.sort()
        yr_vals = ["All years", *yrs]
        if any(not (p.get("year") or "").strip() for p in all_plans):
            yr_vals.append("Unassigned")
        if hasattr(self, "mp_year_filter_cb"):
            self.mp_year_filter_cb.configure(values=yr_vals)
            if self.mp_year_filter_var.get() not in yr_vals:
                self.mp_year_filter_var.set("All years")

        yr_filter = self.mp_year_filter_var.get() if hasattr(self, "mp_year_filter_var") else "All years"
        filtered = mp_mod.list_plans(year=yr_filter) if yr_filter != "All years" else all_plans
        if select_id and not any(p["id"] == select_id for p in filtered):
            # If user just created/loaded a plan in a different year, switch filter cleanly so it's visible!
            if hasattr(self, "mp_year_filter_var"):
                self.mp_year_filter_var.set("All years")
            filtered = all_plans
        self.mp_plans = filtered

        if not self.mp_plans:
            self.mp_plan_combo.configure(values=["(No plans in this year)"])
            self.mp_plan_combo.current(0)
            self.mp_current = None
            self.mp_tree.delete(*self.mp_tree.get_children())
            self.mp_summary_var.set(f"No Master Plans for {yr_filter} yet — click '✨ Auto-Build Draft…' or '+ New Plan…'.")
            self._mp_draw_arc()
            return

        # Disambiguate any legacy duplicate display names automatically with their file ID
        name_counts: dict[str, int] = {}
        for p in self.mp_plans:
            k = (p.get("name") or "").strip().lower()
            name_counts[k] = name_counts.get(k, 0) + 1

        labels = []
        for p in self.mp_plans:
            yr_tag = p.get("year") or "All"
            grp_tag = p.get("group") or "Draft"
            lock_ic = "🔒 " if p.get("locked") else ""
            nm = p["name"]
            if name_counts.get(nm.strip().lower(), 0) > 1:
                nm = f"{nm} [{p['id']}]"
            cnt = len(p.get("items") or [])
            labels.append(f"[{yr_tag} · {grp_tag}] {lock_ic}{nm} ({cnt})")

        self.mp_plan_combo.configure(values=labels)
        want = select_id or (self.mp_current["id"] if self.mp_current else self.mp_plans[0]["id"])
        idx = next((i for i, p in enumerate(self.mp_plans) if p["id"] == want), 0)
        self.mp_plan_combo.current(idx)
        self.mp_current = self.mp_plans[idx]
        self.mp_lock_var.set(bool(self.mp_current.get("locked")))
        if hasattr(self, "mp_act_filter_var"):
            self.mp_act_filter_var.set("All acts")
        self._mp_render()

    def _mp_load_selected(self) -> None:
        import copy as _copy
        from . import masterplan as mp_mod
        idx = self.mp_plan_combo.current()
        if 0 <= idx < len(self.mp_plans):
            self.mp_current = mp_mod.load_plan(self.mp_plans[idx]["id"])
            self._mp_snaps[self.mp_current["id"]] = _copy.deepcopy(self.mp_current)
            self.mp_lock_var.set(bool(self.mp_current.get("locked")))
            if hasattr(self, "mp_act_filter_var"):
                self.mp_act_filter_var.set("All acts")
            self._mp_render()

    def _mp_render(self) -> None:
        from . import masterplan as mp_mod
        plan = self.mp_current
        if not plan:
            return
        tl = mp_mod.compute_timeline(plan, panels=self.fb_panel_rows if self.fb_panel_rows else None)
        self.mp_timeline = tl

        # Update Act filter combobox
        acts_list = mp_mod.list_acts(plan)
        if hasattr(self, "mp_act_filter_cb"):
            act_vals = ["All acts", *acts_list]
            self.mp_act_filter_cb.configure(values=act_vals)
            if self.mp_act_filter_var.get() not in act_vals:
                self.mp_act_filter_var.set("All acts")
        act_filter = self.mp_act_filter_var.get() if hasattr(self, "mp_act_filter_var") else "All acts"

        tree = self.mp_tree
        keep_sel = list(tree.selection())
        tree.delete(*tree.get_children())
        tree.tag_configure("warn", foreground="#f59e0b" if _DARK_ACTIVE else "#9a6700")
        tree.tag_configure("blocked", foreground="#f85149" if _DARK_ACTIVE else "#b91c1c")
        tree.tag_configure("done", foreground="#3fb950" if _DARK_ACTIVE else "#1b6b3a")
        tree.tag_configure("outro", foreground="#38bdf8" if _DARK_ACTIVE else "#0369a1")
        tree.tag_configure(
            "act_hdr",
            background="#1e293b" if _DARK_ACTIVE else "#e6eef8",
            foreground="#7cc4fa" if _DARK_ACTIVE else "#1e3a5f",
            font=("Segoe UI", 9, "bold"),
        )

        # Group contiguous rows by Act (+ include any empty user-added Acts so they appear immediately!)
        blocks: list[tuple[str, list[dict]]] = []
        for r in tl["rows"]:
            act_name = (r["item"].get("act") or "").strip() or "Unassigned"
            if act_filter != "All acts" and act_name != act_filter:
                continue
            if blocks and blocks[-1][0] == act_name:
                blocks[-1][1].append(r)
            else:
                blocks.append((act_name, [r]))
        present_acts = {a for a, _br in blocks}
        for pos, a in enumerate(acts_list):
            if a in present_acts:
                continue
            if act_filter != "All acts" and a != act_filter:
                continue
            blocks.insert(min(pos, len(blocks)), (a, []))
            present_acts.add(a)

        for b_idx, (act_name, b_rows) in enumerate(blocks):
            b_dur = sum(float(x.get("effective_dur") or 0.0) for x in b_rows)
            b_range = f"{mp_mod._fmt_mmss(b_rows[0]['movie_start_sec'])}–{mp_mod._fmt_mmss(b_rows[-1]['movie_end_sec'])}" if b_rows else "—"
            b_songs = []
            for x in b_rows:
                multi = x.get("all_songs") or []
                if multi:
                    for asi in multi:
                        sn = asi.get("song_name") or ""
                        if sn and sn not in b_songs:
                            b_songs.append(sn)
                else:
                    sn = x.get("song_name") or ""
                    if sn and sn not in b_songs:
                        b_songs.append(sn)
            song_sum = (", ".join(b_songs[:3]) + (f" (+{len(b_songs) - 3})" if len(b_songs) > 3 else "")) if b_songs else ("Empty Act — move shots here!" if not b_rows else "No song yet")
            hdr_iid = f"__act__::{b_idx}::{act_name}"
            tree.insert("", "end", iid=hdr_iid, values=(
                "━━",
                act_name,
                f"📂 {len(b_rows)} shot{'s' if len(b_rows) != 1 else ''}",
                f"━━  {act_name}  ━━",
                "",
                mp_mod._fmt_mmss(b_dur) if b_rows else "0:00",
                b_range,
                f"♪ {song_sum}" if b_rows else song_sum,
                "",
                "",
                "Double-click to rename Act · Right-click for Act tools",
            ), tags=("act_hdr",))

            for r in b_rows:
                it = r["item"]
                song_disp = r.get("song_col_label") or (f"{r['song_name']}  [{r['song_part_label']}]" if r["song_name"] else "— (pick song)")
                cam_disp = it.get("camera_notes") or it.get("notes") or "—"
                tags: tuple[str, ...] = ()
                if r["copyright_status"] == "blocked":
                    tags = ("blocked",)
                elif r["warnings"]:
                    tags = ("warn",)
                elif r["live_status"].startswith("✅"):
                    tags = ("done",)
                elif it.get("vibe") == "chill" or "outro" in act_name.lower():
                    tags = ("outro",)

                tree.insert("", "end", iid=it["id"], values=(
                    f"#{r['order']:02d}",
                    "  ↳ " + act_name,
                    r["kind_label"],
                    it.get("title") or "",
                    r["vibe_badge"],
                    mp_mod._fmt_mmss(r["effective_dur"]),
                    r["movie_range_label"],
                    song_disp,
                    r["copyright_label"],
                    r["live_status"],
                    cam_disp,
                ), tags=tags)

        valid_keep = [k for k in keep_sel if tree.exists(k)]
        if valid_keep:
            tree.selection_set(valid_keep)
            tree.see(valid_keep[0])
        lock_s = "🔒 LOCKED" if plan.get("locked") else (plan.get("group") or "Draft")
        warn_s = f" · ⚠ {tl['warnings_count']} check(s)" if tl["warnings_count"] else " · ✓ Clean"
        sk = tl.get("shots_by_kind") or {}
        kind_bits = []
        for k_id, k_ic in (("existing_edit", "🎬"), ("moment", "⭐"), ("discord", "📸"), ("custom_shot", "🎥")):
            if sk.get(k_id):
                kind_bits.append(f"{k_ic}{sk[k_id]}")
        kind_s = f" ({' '.join(kind_bits)})" if kind_bits else ""
        kf_tot = int(tl.get("total_keyframes") or 0)
        kf_s = f" · 🎬 {kf_tot:,} kf" if kf_tot else ""
        self.mp_summary_var.set(
            f"{lock_s} · {len(acts_list)} act(s) · {tl['total_shots']} shots{kind_s} ({tl['exported_count']} done) · "
            f"{tl['total_label']}{kf_s} · ♪ {len(tl['unique_songs'])} song(s){warn_s}"
        )
        self._mp_draw_arc()
        self._mp_on_select()
        self._mp_sync_undo_snapshot(f"Master Plan '{plan.get('name') or 'plan'}'")

    def _mp_draw_arc(self) -> None:
        cv = getattr(self, "mp_arc_canvas", None)
        if not cv or not cv.winfo_exists():
            return
        cv.delete("all")
        self._mp_arc_rects = []
        rows = (self.mp_timeline or {}).get("rows") or []
        w = max(260, cv.winfo_width())
        h = max(56, cv.winfo_height())
        if not rows:
            cv.create_text(
                w // 2, h // 2,
                text="Click '✨ Auto-Build Draft…' to generate a complete Master Plan (your edits + suggested moments + peaceful outro pan)!",
                fill="#8b949e", font=("Segoe UI", 9),
            )
            return

        total_sec = max(1.0, float(self.mp_timeline.get("total_sec") or 1.0))
        sel_id = self.mp_tree.selection()[0] if self.mp_tree.selection() else ""
        pad_x = 8
        usable_w = max(120, w - 2 * pad_x)
        bar_bottom = h - 18
        max_bar_h = max(16, bar_bottom - 10)

        # Draw subtle baseline & Act divider lines along the top
        cv.create_line(pad_x, bar_bottom, w - pad_x, bar_bottom, fill="#2d3748")
        song_palette = ("#2563eb", "#7c3aed", "#059669", "#d97706", "#db2777", "#0891b2", "#4f46e5")
        song_color_map: dict[str, str] = {}
        prev_act_label = None

        for r in rows:
            x0 = pad_x + (r["movie_start_sec"] / total_sec) * usable_w
            x1 = pad_x + (r["movie_end_sec"] / total_sec) * usable_w
            if x1 - x0 < 5:
                x1 = x0 + 5
            cur_act_lbl = (r["item"].get("act") or "").strip()
            if cur_act_lbl != prev_act_label:
                if prev_act_label is not None:
                    cv.create_line(x0, 2, x0, bar_bottom, fill="#64748b", dash=(2, 2))
                short_act = cur_act_lbl.split(":", 1)[0][:18]
                cv.create_text(x0 + 3, 7, anchor="w", text=short_act, fill="#94a3b8", font=("Segoe UI", 7, "bold"))
                prev_act_label = cur_act_lbl
            energy = float(r.get("vibe_energy") or 0.5)
            bh = max(8, int(energy * max(14, max_bar_h - 10)))
            y0 = bar_bottom - bh
            is_sel = (r["item"]["id"] == sel_id)
            outline = "#ffffff" if is_sel else "#0d1117"
            lw = 2 if is_sel else 1
            cv.create_rectangle(x0 + 1, y0, x1 - 1, bar_bottom - 1, fill=r["vibe_color"], outline=outline, width=lw)
            if x1 - x0 >= 22:
                cv.create_text(
                    (x0 + x1) / 2, y0 + bh / 2,
                    text=f"#{r['order']}", fill="#ffffff", font=("Segoe UI", 8, "bold"),
                )
            # Bottom continuous music strip (splits into colour-coded segments when a recording has multiple songs!)
            multi_s = r.get("all_songs") or []
            if len(multi_s) > 1:
                n_ms = len(multi_s)
                seg_w = max(2.0, (x1 - x0) / n_ms)
                for si, asi in enumerate(multi_s):
                    sx0 = x0 + si * seg_w
                    sx1 = x0 + (si + 1) * seg_w if si < n_ms - 1 else x1
                    msk = asi.get("song_key") or asi.get("song_name") or str(si)
                    if msk not in song_color_map:
                        song_color_map[msk] = song_palette[len(song_color_map) % len(song_palette)]
                    scol = "#ef4444" if asi.get("copyright_status") == "blocked" else song_color_map[msk]
                    cv.create_rectangle(sx0 + 1, bar_bottom + 3, max(sx0 + 2, sx1 - 1), h - 3, fill=scol, outline="")
                    if sx1 - sx0 >= 38:
                        cv.create_text(
                            sx0 + 3, bar_bottom + 9, anchor="w",
                            text=f"♪ {asi['song_name'][:14]}", fill="#ffffff", font=("Segoe UI", 7),
                        )
            else:
                sk = r.get("song_key") or ""
                if sk:
                    if sk not in song_color_map:
                        song_color_map[sk] = song_palette[len(song_color_map) % len(song_palette)]
                    scol = "#ef4444" if r.get("copyright_status") == "blocked" else song_color_map[sk]
                    cv.create_rectangle(x0 + (0 if r["is_continued"] else 1), bar_bottom + 3, x1 - 1, h - 3, fill=scol, outline="")
                    if not r["is_continued"] and x1 - x0 >= 44:
                        cv.create_text(
                            x0 + 4, bar_bottom + 9, anchor="w",
                            text=f"♪ {r['song_name'][:18]}", fill="#ffffff", font=("Segoe UI", 7),
                        )
            self._mp_arc_rects.append((x0, x1, r["item"]["id"]))

    def _mp_arc_click(self, ev) -> None:
        for x0, x1, iid in self._mp_arc_rects:
            if x0 <= ev.x <= x1:
                if self.mp_tree.exists(iid):
                    self.mp_tree.selection_set(iid)
                    self.mp_tree.see(iid)
                    self._mp_on_select()
                    self._mp_draw_arc()
                break

    def _mp_selected_row(self) -> tuple[int, dict | None]:
        sel = self.mp_tree.selection()
        if not sel or not self.mp_current:
            return -1, None
        iid = sel[0]
        if iid.startswith("__act__::"):
            return -1, None
        for idx, r in enumerate((self.mp_timeline or {}).get("rows") or []):
            if r["item"]["id"] == iid:
                return idx, r
        return -1, None

    def _mp_selected_act(self) -> str:
        sel = self.mp_tree.selection()
        if sel:
            iid = sel[0]
            if iid.startswith("__act__::"):
                parts = iid.split("::", 2)
                return parts[2] if len(parts) >= 3 else ""
            _idx, r = self._mp_selected_row()
            if r is not None:
                return (r["item"].get("act") or "").strip()
        af = self.mp_act_filter_var.get() if hasattr(self, "mp_act_filter_var") else "All acts"
        return "" if af == "All acts" else af

    def _mp_on_double_click(self, _ev=None) -> None:
        sel = self.mp_tree.selection()
        if sel and sel[0].startswith("__act__::"):
            self._mp_rename_act_dialog()
        else:
            self._mp_edit_shot()

    def _mp_on_select(self) -> None:
        sel = self.mp_tree.selection()
        if sel and sel[0].startswith("__act__::"):
            act_nm = self._mp_selected_act()
            from . import masterplan as mp_mod
            info = mp_mod.summarize_act(self.mp_timeline, act_nm)

            # Line 1: Timing, shot range, completion, date span
            hdr_bits = [
                f"📁 {act_nm}",
                f"{info['shot_count']} shot(s) ({info['shots_range_label']})",
                f"Movie @ {info['movie_range_label']} ({info['total_label']} · {info['movie_pct']:.1f}% of movie)",
                f"Progress: {info['done_count']}/{info['shot_count']} done"
                + (f" ({info['editing_count']} editing, {info['planned_count']} planned)" if info["shot_count"] > info["done_count"] else " ✅"),
            ]
            if info["date_range"]:
                hdr_bits.append(f"Dates: {info['date_range']}")

            # Line 2: Every song used in this Act (with spans, shot numbers & YouTube verdicts)
            if info["songs"]:
                song_bits = []
                for si, s in enumerate(info["songs"], 1):
                    sp = f" [{', '.join(s['split_ranges'][:2])}]" if s.get("split_ranges") else ""
                    song_bits.append(f"{si}. {s['song_name']}{sp} ({s['shots_label']} · {s['total_label']} · {s['copyright_label']})")
                song_line = f"♪ Songs Used ({info['song_count']}): " + "  •  ".join(song_bits)
                if info["unassigned_song_shots"]:
                    song_line += f"  •  ⚠ {info['unassigned_song_shots']} shot(s) without music"
            else:
                song_line = "♪ Songs Used: None assigned yet — right-click this Act to pick/suggest a song!"

            # Line 3: Types, keyframes, markers, captions, vibes, instances, warnings
            meta_bits = []
            if info["kinds"]:
                meta_bits.append("Types: " + ", ".join(f"{cnt} {k}" for k, cnt in info["kinds"]))
            if info["total_keyframes"] > 0:
                kf_top = ", ".join(f"{k} {v}" for k, v in sorted(info["keyframes_by_type"].items(), key=lambda kv: -kv[1])[:4])
                meta_bits.append(f"🎬 {info['total_keyframes']} kf" + (f" ({kf_top})" if kf_top else ""))
            if info["total_markers"] or info["total_captions"]:
                meta_bits.append(f"📍 {info['total_markers']} markers · 💬 {info['total_captions']} captions")
            if info["vibes"]:
                meta_bits.append("Vibes: " + ", ".join(f"{v} ({c})" for v, c in info["vibes"][:4]))
            if info["instances"]:
                meta_bits.append("Instances: " + ", ".join(info["instances"]))
            if info["warnings"]:
                meta_bits.append(f"⚠ {len(info['warnings'])} check(s)")
            else:
                meta_bits.append("✅ 0 checks")

            self.mp_detail_var.set("  |  ".join(hdr_bits) + "\n" + song_line + "\n" + "  |  ".join(meta_bits))
            self._mp_draw_arc()
            if hasattr(self, "mp_rec_canvas"):
                self._mp_rec_tl_data = None
                self._draw_act_mini_timeline(self.mp_rec_canvas, info, self.mp_rec_hdr_var)
            return
        idx, r = self._mp_selected_row()
        if r is None:
            self.mp_detail_var.set("Select any shot or Act header above to inspect movie timestamps, song split continuity, camera notes, and warnings.")
            self._mp_rec_tl_data = None
            if hasattr(self, "mp_rec_canvas"):
                self._draw_recording_timeline(self.mp_rec_canvas, None, self.mp_rec_hdr_var)
            return
        it = r["item"]
        parts = [
            f"#{r['order']:02d} [{it.get('act')}]  {it.get('title')}",
            f"Movie @ {r['movie_range_label']} ({r['effective_dur']:.0f}s) · {r['vibe_badge']} · Transition: {it.get('transition') or '—'}",
        ]
        all_s = r.get("all_songs") or []
        if len(all_s) > 1:
            s_lines = [
                f"{i}. {asi['song_name']} [{asi['range_label']}] ({asi['copyright_label']})"
                for i, asi in enumerate(all_s, 1)
            ]
            parts.append(f"Songs in Recording ({len(all_s)}): " + "  •  ".join(s_lines))
        elif r["song_name"]:
            live_tag = " · ⚡ Live from Flashback" if r.get("live_music_from_fb") else ""
            parts.append(f"Song: {r['song_name']}  ({r['song_part_label']}{live_tag}, YouTube: {r['copyright_label']})")
        else:
            parts.append("Song: None assigned yet — click '🎵 Pick / Suggest Song…'")
        if it.get("camera_notes"):
            parts.append(f"Camera / Direction: {it['camera_notes']}")
        if r["warnings"]:
            parts.append("⚠ Checks: " + " | ".join(r["warnings"]))
        self.mp_detail_var.set("   |   ".join(parts[:2]) + "\n" + "   |   ".join(parts[2:]))
        self._mp_draw_arc()

        # Populate the Inside-Recording Multi-Track Timeline for this shot (without opening Flashback!)
        if hasattr(self, "mp_rec_canvas"):
            panel = r.get("panel")
            if panel and panel.get("flashback") and panel.get("uuid"):
                try:
                    from . import fbpanel as _fbp
                    tl_d = _fbp.recording_timeline_data(
                        panel["flashback"], panel["uuid"], total_ticks=int(panel.get("total_ticks") or 0),
                    )
                    tl_d["shot_label"] = f"#{r['order']:02d} {it.get('title') or panel.get('name')}"
                    self._mp_rec_tl_data = tl_d
                except Exception:
                    self._mp_rec_tl_data = None
            else:
                self._mp_rec_tl_data = None
            self._draw_recording_timeline(
                self.mp_rec_canvas,
                self._mp_rec_tl_data,
                self.mp_rec_hdr_var,
                empty_msg=(
                    f"#{r['order']:02d} '{it.get('title')}' is not linked to a Flashback recording yet "
                    "(open in Flashback or link a recording to inspect its internal timeline here)."
                ),
            )

    def _draw_act_mini_timeline(self, cv: tk.Canvas, act_info: dict, hdr_var: tk.StringVar | None = None) -> None:
        """Render a crisp 2-track visual timeline for a selected Act (Track 1: Shots, Track 2: Songs used)."""
        if not cv or not cv.winfo_exists():
            return
        from . import masterplan as mp_mod
        cv.delete("all")
        w = max(320, cv.winfo_width())
        h = max(78, cv.winfo_height())
        rows = act_info.get("rows") or []
        songs = act_info.get("songs") or []
        if not rows:
            if hdr_var is not None:
                hdr_var.set(f"Act Overview: {act_info.get('act_name')} — empty Act (no shots yet)")
            cv.create_text(w // 2, h // 2, text="Empty Act — add shots or drag/move shots into this Act.", fill="#8b949e", font=("Segoe UI", 9))
            return

        if hdr_var is not None:
            hdr_var.set(
                f"Act Timeline: {act_info['act_name']}  |  {act_info['movie_range_label']} ({act_info['total_label']})  ·  "
                f"{act_info['shot_count']} shot(s)  ·  ♪ {act_info['song_count']} song(s)  ·  "
                f"🎬 {act_info['total_keyframes']} kf  ·  📍 {act_info['total_markers']} markers  ·  💬 {act_info['total_captions']} captions"
            )

        left_pad = 78
        right_pad = 10
        usable_w = max(120, w - left_pad - right_pad)
        t_start = float(act_info.get("movie_start_sec") or 0.0)
        t_end = max(t_start + 1.0, float(act_info.get("movie_end_sec") or (t_start + 1.0)))
        span = t_end - t_start

        def sx(sec: float) -> float:
            return left_pad + max(0.0, min(1.0, (sec - t_start) / span)) * usable_w

        bands = [
            ("🎞 Shots", 15, 45, "#161d2c"),
            ("♪ Songs", 46, h - 2, "#121826"),
        ]
        for lbl, y0, y1, bgc in bands:
            cv.create_rectangle(0, y0, w, y1, fill=bgc, outline="")
            cv.create_line(0, y0, w, y0, fill="#243044")
            cv.create_text(6, (y0 + y1) / 2, anchor="w", text=lbl, fill="#94a3b8", font=("Segoe UI", 7, "bold"))
        cv.create_line(left_pad, 0, left_pad, h, fill="#334155")

        for step in range(5):
            sec_v = t_start + span * step / 4.0
            xx = sx(sec_v)
            cv.create_line(xx, 10, xx, h, fill="#1f2937")
            anc = "w" if step == 0 else ("e" if step == 4 else "center")
            cv.create_text(xx, 7, anchor=anc, text=mp_mod._fmt_mmss(sec_v), fill="#64748b", font=("Segoe UI", 7))

        # Track 1: Shots color-coded by vibe
        for r in rows:
            x0 = sx(float(r.get("movie_start_sec") or t_start))
            x1 = sx(float(r.get("movie_end_sec") or t_start))
            if x1 - x0 < 5:
                x1 = min(w - right_pad, x0 + 5)
            col = r.get("vibe_color") or "#3b82f6"
            cv.create_rectangle(x0, 18, x1, 42, fill=col, outline="#0f172a", width=1)
            bw = x1 - x0
            if bw >= 26:
                lbl = f"#{r['order']:02d}" + (f" {(r['item'].get('title') or '')[:int(bw // 7)]}" if bw >= 68 else "")
                cv.create_text(x0 + 4, 30, anchor="w", text=lbl, fill="#ffffff", font=("Segoe UI", 7, "bold"))

        # Track 2: Songs used across this Act
        song_palette = ("#059669", "#2563eb", "#7c3aed", "#d97706", "#db2777", "#0891b2")
        yt_dot_col = {"safe": "#22c55e", "claimed": "#f59e0b", "region_blocked": "#fb923c", "blocked": "#ef4444"}
        if not songs:
            cv.create_text(left_pad + 8, (46 + h) / 2, anchor="w", text="(no songs assigned in this Act yet)", fill="#64748b", font=("Segoe UI", 8, "italic"))
        for idx, s in enumerate(songs):
            x0 = sx(float(s.get("movie_start_sec") or t_start))
            x1 = sx(float(s.get("movie_end_sec") or t_end))
            if x1 - x0 < 10:
                x1 = min(w - right_pad, x0 + 10)
            col = "#dc2626" if s.get("copyright_status") == "blocked" else song_palette[idx % len(song_palette)]
            cv.create_rectangle(x0, 49, x1, h - 5, fill=col, outline="#e2e8f0", width=1)
            dot_c = yt_dot_col.get(s.get("copyright_status") or "", "#94a3b8")
            cy = (49 + h - 5) / 2
            cv.create_oval(x0 + 4, cy - 3, x0 + 10, cy + 3, fill=dot_c, outline="")
            bw = x1 - x0
            if bw >= 42:
                max_ch = max(4, int((bw - 18) // 6))
                cv.create_text(x0 + 14, cy, anchor="w", text=s["song_name"][:max_ch], fill="#ffffff", font=("Segoe UI", 7, "bold"))

    def _mp_show_act_details_dialog(self, act_name: str | None = None) -> None:
        from . import masterplan as mp_mod
        act_nm = (act_name or self._mp_selected_act() or "").strip()
        if not act_nm:
            messagebox.showinfo(APP_NAME, "Select an Act header (or any shot inside an Act) first.")
            return
        info = mp_mod.summarize_act(self.mp_timeline, act_nm)

        win = tk.Toplevel(self)
        win.title(f"Act Breakdown — {act_nm}")
        win.geometry("980x640")
        win.transient(self.winfo_toplevel())

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(2, weight=1)
        frm.rowconfigure(4, weight=2)

        # Summary Card
        top = ttk.LabelFrame(frm, text=f"📁 {act_nm}", padding=(10, 6))
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        kf_detail = ", ".join(f"{k}: {v}" for k, v in sorted(info["keyframes_by_type"].items(), key=lambda kv: -kv[1])) or "None yet"
        vibe_detail = ", ".join(f"{v} ({c})" for v, c in info["vibes"]) or "—"
        kind_detail = ", ".join(f"{c} {k}" for k, c in info["kinds"]) or "—"
        summary_lines = [
            f"Shots: {info['shot_count']} ({info['shots_range_label']})   ·   Movie @ {info['movie_range_label']} ({info['total_label']} — {info['movie_pct']:.1f}% of movie)   ·   Progress: {info['done_count']}/{info['shot_count']} done ({info['exported_count']} exported, {info['editing_count']} editing, {info['planned_count']} planned)",
            f"Dates: {info['date_range'] or 'Undated'}   ·   Instances: {', '.join(info['instances']) or '—'}   ·   Types: {kind_detail}",
            f"Keyframes: {info['total_keyframes']} ({kf_detail})   ·   Markers: {info['total_markers']}   ·   Captions: {info['total_captions']}   ·   Vibes: {vibe_detail}",
        ]
        ttk.Label(top, text="\n".join(summary_lines), justify="left", wraplength=920).pack(anchor="w")

        # Songs Used Section
        ttk.Label(
            frm,
            text=f"🎵 Songs Used in This Act ({info['song_count']} unique"
                 + (f", ⚠ {info['unassigned_song_shots']} shot(s) without music" if info["unassigned_song_shots"] else "")
                 + ")",
            font=("Segoe UI", 9, "bold"),
        ).grid(row=1, column=0, sticky="w", pady=(2, 3))

        swrap = ttk.Frame(frm)
        swrap.grid(row=2, column=0, sticky="nsew", pady=(0, 8))
        swrap.columnconfigure(0, weight=1)
        swrap.rowconfigure(0, weight=1)
        stree = ttk.Treeview(swrap, columns=("song", "shots", "splits", "dur", "movie", "yt", "file"), show="headings", height=5)
        for cid, hd, w in (
            ("song", "Song", 210),
            ("shots", "Shots", 85),
            ("splits", "Song Split(s)", 135),
            ("dur", "Total Len", 68),
            ("movie", "Movie @", 90),
            ("yt", "YouTube", 110),
            ("file", "File Path", 230),
        ):
            stree.heading(cid, text=hd)
            stree.column(cid, width=w, stretch=(cid in ("song", "file")))
        for s in info["songs"]:
            stree.insert("", "end", values=(
                s["song_name"],
                s["shots_label"],
                ", ".join(s["split_ranges"]) or "—",
                s["total_label"],
                s["movie_range_label"],
                s["copyright_label"],
                s["song_file"] or "(not linked on disk)",
            ))
        stree.grid(row=0, column=0, sticky="nsew")
        ssb = ttk.Scrollbar(swrap, orient="vertical", command=stree.yview)
        ssb.grid(row=0, column=1, sticky="ns")
        stree.configure(yscrollcommand=ssb.set)

        # Shots in Act Section
        ttk.Label(frm, text=f"🎞 Shots in This Act ({info['shot_count']})", font=("Segoe UI", 9, "bold")).grid(row=3, column=0, sticky="w", pady=(2, 3))
        rwrap = ttk.Frame(frm)
        rwrap.grid(row=4, column=0, sticky="nsew", pady=(0, 8))
        rwrap.columnconfigure(0, weight=1)
        rwrap.rowconfigure(0, weight=1)
        rtree = ttk.Treeview(rwrap, columns=("num", "movie", "type", "title", "vibe", "len", "song", "kf", "status", "warn"), show="headings", height=8)
        for cid, hd, w in (
            ("num", "#", 40),
            ("movie", "Movie @", 85),
            ("type", "Type", 92),
            ("title", "Shot / Moment", 210),
            ("vibe", "Vibe", 85),
            ("len", "Len", 52),
            ("song", "Song & Split", 170),
            ("kf", "KF", 44),
            ("status", "Status", 95),
            ("warn", "Checks", 110),
        ):
            rtree.heading(cid, text=hd)
            rtree.column(cid, width=w, stretch=(cid in ("title", "song", "warn")))
        for r in info["rows"]:
            it = r["item"]
            panel = r.get("panel") or {}
            rtree.insert("", "end", values=(
                f"#{r['order']:02d}",
                r["movie_range_label"],
                r["kind_label"],
                it.get("title") or "",
                r["vibe_badge"],
                mp_mod._fmt_mmss(r["effective_dur"]),
                r.get("song_col_label") or r.get("song_name") or "—",
                str(panel.get("keyframes_total") or 0) if panel else "—",
                r["live_status"],
                "; ".join(r.get("warnings") or []) or "✅ OK",
            ))
        rtree.grid(row=0, column=0, sticky="nsew")
        rsb = ttk.Scrollbar(rwrap, orient="vertical", command=rtree.yview)
        rsb.grid(row=0, column=1, sticky="ns")
        rtree.configure(yscrollcommand=rsb.set)

        # Bottom Actions
        bot = ttk.Frame(frm)
        bot.grid(row=5, column=0, sticky="ew")

        def _copy_summary():
            lines = [f"=== {act_nm} ==="] + summary_lines + ["", "Songs Used:"]
            for si, s in enumerate(info["songs"], 1):
                lines.append(f"  {si}. {s['song_name']} | Shots {s['shots_label']} | {s['movie_range_label']} ({s['total_label']}) | {s['copyright_label']}")
            lines += ["", "Shots:"]
            for r in info["rows"]:
                lines.append(f"  #{r['order']:02d} [{r['movie_range_label']}] {r['item'].get('title')} — {r.get('song_col_label') or r.get('song_name') or 'No song'}")
            win.clipboard_clear()
            win.clipboard_append("\n".join(lines))

        ttk.Button(bot, text="🎵 Pick / Change Song for Act…", command=lambda: (win.destroy(), self._mp_pick_song(target_act=act_nm))).pack(side="left", padx=(0, 6))
        ttk.Button(bot, text="📋 Copy Act Breakdown", command=_copy_summary).pack(side="left", padx=(0, 6))
        ttk.Button(bot, text="Close", command=win.destroy).pack(side="right")
        self._style_toplevel(win)

    def _draw_recording_timeline(
        self,
        cv: tk.Canvas,
        tl_data: dict | None,
        hdr_var: tk.StringVar | None = None,
        *,
        empty_msg: str = "Select a recording to inspect all its songs, timelapses, keyframes, markers & captions here.",
    ) -> None:
        """Render a crisp 4-track visual mini-timeline of everything inside a single Flashback recording."""
        if not cv or not cv.winfo_exists():
            return
        cv.delete("all")
        w = max(320, cv.winfo_width())
        h = max(78, cv.winfo_height())
        if not tl_data:
            if hdr_var is not None:
                hdr_var.set("Recording Timeline — no Flashback recording selected")
            cv.create_text(w // 2, h // 2, text=empty_msg, fill="#8b949e", font=("Segoe UI", 9))
            return

        songs = tl_data.get("songs") or []
        timelapses = tl_data.get("timelapses") or []
        keyframes = tl_data.get("keyframes") or []
        markers = tl_data.get("markers") or []
        captions = tl_data.get("captions") or []
        events = tl_data.get("events") or []
        total_ticks = max(20, int(tl_data.get("total_ticks") or 20))
        exp_s = tl_data.get("export_start")
        exp_e = tl_data.get("export_end")

        def _fmt_tk(t: int) -> str:
            s = max(0, int(round(t / 20.0)))
            hh, rem = divmod(s, 3600)
            mm_, ss = divmod(rem, 60)
            return f"{hh}:{mm_:02d}:{ss:02d}" if hh else f"{mm_}:{ss:02d}"

        if hdr_var is not None:
            exp_txt = f"Export {_fmt_tk(exp_s)}→{_fmt_tk(exp_e)}" if (exp_s is not None and exp_e is not None) else f"Full {_fmt_tk(total_ticks)}"
            lbl = tl_data.get("shot_label") or tl_data.get("name") or tl_data.get("uid") or "Recording"
            hdr_var.set(
                f"Inside Recording: {lbl}  |  {exp_txt} ({tl_data.get('real_total_sec', 0):.0f}s real)  ·  "
                f"♪ {len(songs)} song(s)  ·  ⏩ {len(timelapses)} timelapse(s)  ·  🎬 {len(keyframes)} kf  ·  "
                f"📍 {len(markers)} marker(s)  ·  💬 {len(captions)} caption(s)  ·  ⚡ {len(events)} event(s)"
            )

        left_pad = 78
        right_pad = 10
        usable_w = max(120, w - left_pad - right_pad)

        def tx(tick: int) -> float:
            frac = max(0.0, min(1.0, float(tick) / float(total_ticks)))
            return left_pad + frac * usable_w

        # Row geometry: Ruler (0..14), Music (15..34), Timelapses (35..51), Keyframes (52..67), Markers/Caps (68..83)
        y_ruler_b = 14
        row_bands = [
            ("♪ Music", 15, 34, "#161d2c"),
            ("⏩ Speed", 35, 50, "#121826"),
            ("🎬 Keys", 51, 66, "#161d2c"),
            ("📍 Marks", 67, h - 2, "#121826"),
        ]
        for lbl, y0, y1, bgc in row_bands:
            cv.create_rectangle(0, y0, w, y1, fill=bgc, outline="")
            cv.create_line(0, y0, w, y0, fill="#243044")
            cv.create_text(6, (y0 + y1) / 2, anchor="w", text=lbl, fill="#94a3b8", font=("Segoe UI", 7, "bold"))
        cv.create_line(left_pad, 0, left_pad, h, fill="#334155")

        # Ruler ticks (5 evenly spaced timestamps)
        for step in range(5):
            tk_val = int(round(total_ticks * step / 4.0))
            xx = tx(tk_val)
            cv.create_line(xx, 10, xx, h, fill="#1f2937")
            anc = "w" if step == 0 else ("e" if step == 4 else "center")
            cv.create_text(xx, 7, anchor=anc, text=_fmt_tk(tk_val), fill="#64748b", font=("Segoe UI", 7))

        # Shaded Export In -> Out band
        if exp_s is not None and exp_e is not None and exp_e > exp_s:
            ex0, ex1 = tx(exp_s), tx(exp_e)
            cv.create_rectangle(ex0, y_ruler_b, ex1, h, fill="", outline="#22c55e", width=1, dash=(3, 2))
            cv.create_line(ex0, 0, ex0, h, fill="#22c55e", width=2)
            cv.create_line(ex1, 0, ex1, h, fill="#22c55e", width=2)

        # Track 1: Music clips (ALL songs in this recording!)
        song_palette = ("#059669", "#2563eb", "#7c3aed", "#d97706", "#db2777", "#0891b2")
        yt_dot_col = {"safe": "#22c55e", "claimed": "#f59e0b", "region_blocked": "#fb923c", "blocked": "#ef4444"}
        if not songs:
            cv.create_text(left_pad + 8, 24, anchor="w", text="(no music in this recording)", fill="#475569", font=("Segoe UI", 7, "italic"))
        for idx, s in enumerate(songs):
            sx0, sx1 = tx(s["start_tick"]), tx(s["end_tick"])
            if sx1 - sx0 < 8:
                sx1 = min(w - right_pad, sx0 + 8)
            col = "#dc2626" if s.get("yt_status") == "blocked" else song_palette[idx % len(song_palette)]
            cv.create_rectangle(sx0, 17, sx1, 32, fill=col, outline="#e2e8f0", width=1)
            dot_c = yt_dot_col.get(s.get("yt_status") or "", "#94a3b8")
            cv.create_oval(sx0 + 3, 22, sx0 + 8, 27, fill=dot_c, outline="")
            avail = sx1 - sx0 - 12
            if avail >= 26:
                txt = f"{s['name']} [{s['range_label']}]"
                max_ch = max(4, int(avail / 5.4))
                cv.create_text(sx0 + 11, 24.5, anchor="w", text=txt[:max_ch], fill="#ffffff", font=("Segoe UI", 7, "bold"))

        # Track 2: Timelapses & Speed ramps
        for tl in timelapses:
            lx0, lx1 = tx(tl["start_tick"]), tx(tl["end_tick"])
            if lx1 - lx0 < 5:
                lx1 = min(w - right_pad, lx0 + 5)
            col = "#ea580c" if tl.get("kind") == "TIMELAPSE" else "#0284c7"
            cv.create_rectangle(lx0, 37, lx1, 48, fill=col, outline="#fed7aa", width=1)
            if lx1 - lx0 >= 30:
                sp_txt = f"{tl.get('speed_x', 1):.1f}× ({tl.get('output_sec', 0):.0f}s)"
                cv.create_text(lx0 + 3, 42.5, anchor="w", text=sp_txt[:max(4, int((lx1 - lx0) / 5.5))], fill="#ffffff", font=("Segoe UI", 7))

        # Track 3: Camera / Orbit / FOV / Shake / Time keyframes
        for kf in keyframes:
            kx = tx(kf["tick"])
            kc = kf.get("color") or "#38bdf8"
            cv.create_polygon(kx, 54, kx + 3, 58.5, kx, 63, kx - 3, 58.5, fill=kc, outline="")

        # Track 4: Captions (spans), MCSM Markers (coloured pins), Server Events (subtle ticks)
        for ev in events:
            ex = tx(ev["tick"])
            cv.create_line(ex, 70, ex, h - 3, fill="#64748b", width=1)
        for cp in captions:
            cx0, cx1 = tx(cp["start_tick"]), tx(cp["end_tick"])
            if cx1 - cx0 < 4:
                cx1 = min(w - right_pad, cx0 + 4)
            cv.create_rectangle(cx0, 74, cx1, h - 4, fill="#4f46e5", outline="#a5b4fc", width=1)
        for mk in markers:
            mx = tx(mk["tick"])
            mc = mk.get("colour") or "#ffcc33"
            cv.create_oval(mx - 3.5, 68, mx + 3.5, 75, fill=mc, outline="#0f172a", width=1)

    def _recording_timeline_hover(self, cv: tk.Canvas, tl_data: dict | None, hdr_var: tk.StringVar, mouse_x: int) -> None:
        """Show exact timestamp, active song, timelapse, nearby markers & captions when hovering the Recording Timeline."""
        if not tl_data or not cv or not cv.winfo_exists():
            return
        w = max(320, cv.winfo_width())
        left_pad, right_pad = 78, 10
        usable_w = max(120, w - left_pad - right_pad)
        if mouse_x < left_pad or mouse_x > w - right_pad:
            return
        total_ticks = max(20, int(tl_data.get("total_ticks") or 20))
        frac = max(0.0, min(1.0, (mouse_x - left_pad) / float(usable_w)))
        tk_now = int(round(frac * total_ticks))
        s_now = tk_now // 20
        ts_str = f"{s_now // 60}:{s_now % 60:02d}"

        bits = [f"@ {ts_str} (tick {tk_now})"]
        active_songs = [s for s in (tl_data.get("songs") or []) if s["start_tick"] <= tk_now <= s["end_tick"]]
        if active_songs:
            bits.append("♪ " + ", ".join(f"{s['name']} [{s['range_label']}]" for s in active_songs[:2]))
        active_tl = [t for t in (tl_data.get("timelapses") or []) if t["start_tick"] <= tk_now <= t["end_tick"]]
        if active_tl:
            bits.append("⏩ " + active_tl[0]["label"])
        tol = max(40, int(total_ticks * 0.02))
        near_mk = [m for m in (tl_data.get("markers") or []) if abs(m["tick"] - tk_now) <= tol]
        if near_mk:
            bits.append("📍 " + near_mk[0]["title"])
        near_cp = [c for c in (tl_data.get("captions") or []) if c["start_tick"] - tol <= tk_now <= c["end_tick"] + tol]
        if near_cp:
            bits.append(f"💬 \"{near_cp[0]['text'][:28]}\"")
        near_kf = sum(1 for k in (tl_data.get("keyframes") or []) if abs(k["tick"] - tk_now) <= tol)
        if near_kf:
            bits.append(f"🎬 {near_kf} kf nearby")
        hdr_var.set("  |  ".join(bits))

    def _show_project_stats_dialog(self) -> None:
        """Display a full project-wide dashboard of total keyframes, shots, songs, captions & markers."""
        from . import fbpanel, masterplan as mp_mod

        panels = list(self.fb_panel_rows) if getattr(self, "fb_panel_rows", None) else fbpanel.list_panels()
        all_plans = mp_mod.list_plans()

        # Aggregate across ALL Flashback recordings on this PC
        all_kf_total = 0
        all_kf_by_type: dict[str, int] = {}
        all_copies = 0
        all_originals = 0
        all_done_fb = 0
        all_caps = 0
        all_mks = 0
        all_song_clips = 0
        all_unique_songs: set[str] = set()
        total_export_sec = 0.0

        for r in panels:
            if r.get("copy"):
                all_copies += 1
            else:
                all_originals += 1
            if str(r.get("status") or "").strip().lower() in ("done", "exported"):
                all_done_fb += 1
            all_kf_total += int(r.get("keyframes_total") or 0)
            for kt, kc in (r.get("keyframes_by_type") or {}).items():
                all_kf_by_type[kt] = all_kf_by_type.get(kt, 0) + int(kc or 0)
            all_caps += int(r.get("captions") or 0)
            all_mks += int(r.get("markers") or 0)
            sd_list = r.get("songs_detail") or []
            if sd_list:
                all_song_clips += len(sd_list)
                for sd in sd_list:
                    sk = (sd.get("file") or sd.get("name") or "").strip().lower()
                    if sk:
                        all_unique_songs.add(sk)
            elif r.get("has_music"):
                all_song_clips += 1
                if r.get("music_name"):
                    all_unique_songs.add(str(r["music_name"]).strip().lower())
            if r.get("export_sec"):
                total_export_sec += float(r["export_sec"])

        # Active Master Plan breakdown
        cur_plan = getattr(self, "mp_current", None)
        cur_tl = getattr(self, "mp_timeline", None) or (mp_mod.compute_timeline(cur_plan, panels=panels) if cur_plan else None)

        win = tk.Toplevel(self.root)
        win.title("Project Stats — Keyframes, Shots & Progress")
        win.transient(self.root)
        win.geometry("640x560")
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(2, weight=1)

        # Headline KPI strip
        kpi = ttk.LabelFrame(frm, text="Entire Project Totals (All Flashback Recordings)", padding=(10, 6))
        kpi.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(
            kpi,
            text=(
                f"🎬 {all_kf_total:,} Total Keyframes   ·   "
                f"🎞 {len(panels)} Recordings ({all_copies} Safe Copies, {all_originals} Originals, {all_done_fb} Done/Exported)\n"
                f"♪ {len(all_unique_songs)} Unique Songs ({all_song_clips} placements)   ·   "
                f"💬 {all_caps} Captions   ·   📍 {all_mks} Timeline Markers   ·   "
                f"⏱ {mp_mod._fmt_mmss(total_export_sec)} set in Export In→Out"
            ),
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")

        # Active Master Plan Shots Breakdown
        mp_box = ttk.LabelFrame(
            frm,
            text=f"Master Plan Shots — {(cur_plan.get('name') if cur_plan else 'None')} ({len(all_plans)} total plans saved)",
            padding=(10, 6),
        )
        mp_box.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        if cur_plan and cur_tl:
            sk = cur_tl.get("shots_by_kind") or {}
            ttk.Label(
                mp_box,
                text=(
                    f"Total Shots: {cur_tl['total_shots']}  ({cur_tl['exported_count']} Done/Exported, "
                    f"{cur_tl['total_shots'] - cur_tl['exported_count']} Remaining)  ·  "
                    f"Runtime: {cur_tl['total_label']}  ·  "
                    f"Keyframes in Plan: {int(cur_tl.get('total_keyframes') or 0):,}\n"
                    f"Breakdown:  🎬 {sk.get('existing_edit', 0)} Flashback Edits   ·   "
                    f"⭐ {sk.get('moment', 0)} Server Moments   ·   "
                    f"📸 {sk.get('discord', 0)} Discord Shots   ·   "
                    f"🎥 {sk.get('custom_shot', 0)} Custom Shots / Pans"
                ),
                font=("Segoe UI", 9),
            ).pack(anchor="w")
        else:
            ttk.Label(mp_box, text="No Master Plan selected yet.").pack(anchor="w")

        # Two side-by-side detail tables: Keyframes by Type + Top Edited Recordings
        mid = ttk.Frame(frm)
        mid.grid(row=2, column=0, sticky="nsew", pady=(0, 8))
        mid.columnconfigure(0, weight=1)
        mid.columnconfigure(1, weight=2)
        mid.rowconfigure(0, weight=1)

        kf_box = ttk.LabelFrame(mid, text="Keyframes by Type", padding=(6, 4))
        kf_box.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        kf_box.columnconfigure(0, weight=1)
        kf_box.rowconfigure(0, weight=1)
        kf_tree = ttk.Treeview(kf_box, columns=("type", "cnt"), show="headings", height=10)
        kf_tree.heading("type", text="Keyframe Type")
        kf_tree.heading("cnt", text="Count")
        kf_tree.column("type", width=130, anchor="w")
        kf_tree.column("cnt", width=65, anchor="e")
        for kt, kc in sorted(all_kf_by_type.items(), key=lambda x: (-x[1], x[0])):
            kf_tree.insert("", "end", values=(kt, f"{kc:,}"))
        kf_tree.grid(row=0, column=0, sticky="nsew")

        top_box = ttk.LabelFrame(mid, text="Most-Edited Recordings (by Keyframes)", padding=(6, 4))
        top_box.grid(row=0, column=1, sticky="nsew")
        top_box.columnconfigure(0, weight=1)
        top_box.rowconfigure(0, weight=1)
        top_tree = ttk.Treeview(top_box, columns=("rec", "kf", "songs", "exp"), show="headings", height=10)
        top_tree.heading("rec", text="Recording")
        top_tree.heading("kf", text="Keyframes")
        top_tree.heading("songs", text="Songs")
        top_tree.heading("exp", text="Export")
        top_tree.column("rec", width=210, anchor="w")
        top_tree.column("kf", width=66, anchor="e")
        top_tree.column("songs", width=48, anchor="center")
        top_tree.column("exp", width=55, anchor="e")
        for r in sorted(panels, key=lambda x: int(x.get("keyframes_total") or 0), reverse=True)[:15]:
            kft = int(r.get("keyframes_total") or 0)
            if kft <= 0:
                continue
            scnt = int(r.get("song_count") or (1 if r.get("has_music") else 0))
            top_tree.insert("", "end", values=(r.get("name") or r.get("uuid"), f"{kft:,}", scnt or "—", r.get("export_label") or "—"))
        top_tree.grid(row=0, column=0, sticky="nsew")

        ttk.Button(frm, text="Close", command=win.destroy).grid(row=3, column=0, sticky="e")
        add_button_tips(win)

    def _mp_check_unlocked(self, action_desc: str = "change the sequence") -> bool:
        if self.mp_current and self.mp_current.get("locked"):
            messagebox.showinfo(
                APP_NAME,
                f"This Master Plan's order is 🔒 LOCKED so you don't accidentally {action_desc}.\n\n"
                "Untick '🔒 Lock Order' at the top if you want to reorder or edit shots.",
            )
            return False
        return True

    def _mp_toggle_lock(self) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current:
            return
        self.mp_current["locked"] = bool(self.mp_lock_var.get())
        mp_mod.save_plan(self.mp_current)
        self._mp_refresh_list(select_id=self.mp_current["id"])
        self.mp_status_var.set("Order LOCKED — sequence is protected." if self.mp_current["locked"] else "Order unlocked for editing.")

    def _mp_new_plan(self) -> None:
        from . import masterplan as mp_mod
        win = tk.Toplevel(self.root)
        win.title("New Master Plan")
        win.transient(self.root)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])
        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text="Plan name:").grid(row=0, column=0, sticky="w", pady=(0, 6))
        nvar = tk.StringVar(value=mp_mod.suggest_unique_name("2026 Master Plan"))
        ttk.Entry(frm, textvariable=nvar, width=34).grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=(0, 6))
        ttk.Label(frm, text="Year scope (blank = All):").grid(row=1, column=0, sticky="w", pady=(0, 6))
        yvar = tk.StringVar(value="2026")
        ttk.Combobox(frm, textvariable=yvar, width=14, values=["2025", "2026", ""]).grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(0, 6))
        ttk.Label(frm, text="Draft group / folder:").grid(row=2, column=0, sticky="w", pady=(0, 6))
        gvar = tk.StringVar(value="Draft")
        ttk.Combobox(frm, textvariable=gvar, width=18, values=list(mp_mod.PLAN_GROUPS)).grid(row=2, column=1, sticky="w", padx=(8, 0), pady=(0, 6))
        ttk.Label(frm, text="Notes (optional):").grid(row=3, column=0, sticky="w", pady=(0, 8))
        note_var = tk.StringVar(value="")
        ttk.Entry(frm, textvariable=note_var, width=34).grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=(0, 8))

        def _ok():
            nm = nvar.get().strip()
            if not nm:
                return
            p = mp_mod.create_plan(nm, year=yvar.get().strip(), group=gvar.get().strip() or "Draft", notes=note_var.get().strip())
            win.destroy()
            self._mp_refresh_list(select_id=p["id"])

        ttk.Button(frm, text="Create", command=_ok).grid(row=4, column=1, sticky="e")
        add_button_tips(win)

    def _mp_rename_plan(self, plan_id: str | None = None, *, on_saved=None) -> None:
        from . import masterplan as mp_mod
        target = mp_mod.load_plan(plan_id) if plan_id else self.mp_current
        if not target:
            messagebox.showinfo(APP_NAME, "No Master Plan selected yet.")
            return
        win = tk.Toplevel(self.root)
        win.title(f"Rename & Organize Plan — {target['name']}")
        win.transient(self.root)
        win.geometry("480x235")
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text="Plan / Draft name:").grid(row=0, column=0, sticky="w", pady=4)
        nvar = tk.StringVar(value=target.get("name") or "")
        nent = ttk.Entry(frm, textvariable=nvar)
        nent.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)

        ttk.Label(frm, text="Year (2025 / 2026 / blank):").grid(row=1, column=0, sticky="w", pady=4)
        yvar = tk.StringVar(value=target.get("year") or "")
        ttk.Combobox(frm, textvariable=yvar, width=16, values=["2025", "2026", ""]).grid(row=1, column=1, sticky="w", padx=(8, 0), pady=4)

        ttk.Label(frm, text="Draft group / category:").grid(row=2, column=0, sticky="w", pady=4)
        gvar = tk.StringVar(value=target.get("group") or "Draft")
        ttk.Combobox(frm, textvariable=gvar, width=22, values=list(mp_mod.PLAN_GROUPS)).grid(row=2, column=1, sticky="w", padx=(8, 0), pady=4)

        ttk.Label(frm, text="Notes:").grid(row=3, column=0, sticky="w", pady=4)
        note_var = tk.StringVar(value=target.get("notes") or "")
        ttk.Entry(frm, textvariable=note_var).grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=4)

        foot = ttk.Frame(frm)
        foot.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")

        def _save(_e=None):
            nm = nvar.get().strip()
            if not nm:
                messagebox.showinfo(APP_NAME, "Enter a plan name.", parent=win)
                return
            updated = mp_mod.rename_plan(
                target["id"],
                name=nm,
                year=yvar.get().strip(),
                group=gvar.get().strip() or "Draft",
                notes=note_var.get().strip(),
            )
            win.destroy()
            self._mp_refresh_list(select_id=updated["id"])
            self.mp_status_var.set(f"Updated plan '{updated['name']}' [{updated.get('year') or 'All'} · {updated.get('group')}].")
            if on_saved:
                on_saved()

        ttk.Button(foot, text="Save Changes", command=_save).pack(side="right", padx=(0, 6))
        nent.bind("<Return>", _save)
        nent.focus_set()
        nent.selection_range(0, "end")
        add_button_tips(win)

    def _mp_manage_plans_dialog(self) -> None:
        """Dedicated Master Plan & Draft Organizer: view, rename, group, duplicate, or clean up drafts."""
        from . import masterplan as mp_mod

        mwin = tk.Toplevel(self.root)
        mwin.title("Manage & Organize Master Plans / Drafts")
        mwin.transient(self.root)
        mwin.geometry("860x480")
        mwin.minsize(720, 380)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        mwin.configure(bg=pal["bg"])

        outer = ttk.Frame(mwin, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        ttk.Label(
            outer,
            text="Organize all your Master Plan drafts cleanly by Year and Group (Active / Main, Draft, Idea, Final, Archived). "
                 "Double-click any plan to open it, or multi-select old drafts to delete them in one click.",
            wraplength=820,
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        tw = ttk.Frame(outer)
        tw.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        tw.columnconfigure(0, weight=1)
        tw.rowconfigure(0, weight=1)

        mtree = ttk.Treeview(
            tw,
            columns=("year", "group", "name", "shots", "acts", "lock", "updated", "notes"),
            show="headings",
            selectmode="extended",
        )
        for cid, hd, w, anc, st in (
            ("year", "Year", 64, "center", False),
            ("group", "Group", 104, "center", False),
            ("name", "Plan / Draft Name", 230, "w", True),
            ("shots", "Shots", 56, "center", False),
            ("acts", "Acts", 50, "center", False),
            ("lock", "Order", 68, "center", False),
            ("updated", "Updated", 125, "center", False),
            ("notes", "Notes", 140, "w", True),
        ):
            mtree.heading(cid, text=hd)
            mtree.column(cid, width=w, anchor=anc, stretch=st)
        mtree.grid(row=0, column=0, sticky="nsew")
        msb = ttk.Scrollbar(tw, orient="vertical", command=mtree.yview)
        msb.grid(row=0, column=1, sticky="ns")
        mtree.configure(yscrollcommand=msb.set)

        m_state: dict = {"plans": []}

        def _reload():
            mtree.delete(*mtree.get_children())
            plans = mp_mod.list_plans()
            m_state["plans"] = plans
            for p in plans:
                upd = (p.get("updated_at") or "").replace("T", " ")[:16]
                mtree.insert("", "end", iid=p["id"], values=(
                    p.get("year") or "All",
                    p.get("group") or "Draft",
                    p["name"],
                    len(p.get("items") or []),
                    len(mp_mod.list_acts(p)),
                    "🔒 Locked" if p.get("locked") else "Unlocked",
                    upd,
                    p.get("notes") or "",
                ))
            if self.mp_current and mtree.exists(self.mp_current["id"]):
                mtree.selection_set(self.mp_current["id"])

        def _open_sel(_e=None):
            sel = mtree.selection()
            if not sel:
                return
            self._mp_refresh_list(select_id=sel[0])
            mwin.destroy()

        def _rename_sel():
            sel = mtree.selection()
            if not sel:
                return
            self._mp_rename_plan(plan_id=sel[0], on_saved=_reload)

        def _dup_sel():
            sel = mtree.selection()
            if not sel:
                return
            src = mp_mod.load_plan(sel[0])
            p = mp_mod.create_plan(
                f"{src['name']} (Copy)",
                year=src.get("year") or "",
                template=src.get("template") or "classic_arc",
                group="Draft",
                notes=src.get("notes") or "",
            )
            p["items"] = [mp_mod.new_item(**{k: v for k, v in it.items() if k != "id"}) for it in (src.get("items") or [])]
            p["locked"] = False
            mp_mod.save_plan(p)
            self._mp_refresh_list(select_id=p["id"])
            _reload()

        def _del_sel():
            import copy as _copy
            sel = list(mtree.selection())
            if not sel:
                return
            if not messagebox.askyesno(
                APP_NAME,
                f"Delete {len(sel)} selected Master Plan draft(s)?\n\n"
                "(Only removes the plan checklist JSON — your Flashback edits, replays, videos & songs are untouched.)",
                parent=mwin,
            ):
                return
            deleted_plans = []
            for pid in sel:
                try:
                    deleted_plans.append(_copy.deepcopy(mp_mod.load_plan(pid)))
                except Exception:
                    pass
            cur_id = self.mp_current["id"] if self.mp_current else ""
            for pid in sel:
                mp_mod.delete_plan(pid)
                self._mp_snaps.pop(pid, None)
            if deleted_plans:
                self._push_undo({
                    "kind": "mp_delete",
                    "label": f"Delete {len(deleted_plans)} Master Plan(s)",
                    "plans": deleted_plans,
                })
            if cur_id in sel:
                self.mp_current = None
            self._mp_refresh_list()
            _reload()

        mtree.bind("<Double-1>", _open_sel)

        foot = ttk.Frame(outer)
        foot.grid(row=2, column=0, sticky="ew")
        ttk.Button(foot, text="Open Selected", command=_open_sel).pack(side="left", padx=(0, 5))
        ttk.Button(foot, text="✏ Rename / Info…", command=_rename_sel).pack(side="left", padx=(0, 5))
        ttk.Button(foot, text="Duplicate Plan", command=_dup_sel).pack(side="left", padx=(0, 5))
        ttk.Button(foot, text="Delete Selected", command=_del_sel).pack(side="left", padx=(0, 8))
        ttk.Button(foot, text="Close", command=mwin.destroy).pack(side="right")

        _reload()
        add_button_tips(mwin)

    def _mp_rename_act_dialog(self, act_name: str | None = None) -> None:
        from tkinter import simpledialog
        from . import masterplan as mp_mod
        if not self.mp_current:
            return
        cur_act = (act_name or self._mp_selected_act() or "").strip()
        if not cur_act:
            acts = mp_mod.list_acts(self.mp_current)
            if not acts:
                messagebox.showinfo(APP_NAME, "This Master Plan has no Acts yet.")
                return
            cur_act = acts[0]
        new_act = simpledialog.askstring(
            APP_NAME,
            f"Rename Act / Chapter across every shot in this section:\n\nCurrent: {cur_act}",
            initialvalue=cur_act,
            parent=self.root,
        )
        if not new_act or not new_act.strip() or new_act.strip() == cur_act:
            return
        n = mp_mod.rename_act(self.mp_current, cur_act, new_act.strip())
        if hasattr(self, "mp_act_filter_var") and self.mp_act_filter_var.get() == cur_act:
            self.mp_act_filter_var.set(new_act.strip())
        self._mp_render()
        self.mp_status_var.set(f"Renamed Act '{cur_act}' → '{new_act.strip()}' ({n} shot(s)).")

    def _mp_move_act(self, delta: int) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("reorder Acts"):
            return
        act_nm = self._mp_selected_act()
        if not act_nm:
            return
        if mp_mod.move_act_block(self.mp_current, act_nm, delta):
            self._mp_render()
            self.mp_status_var.set(f"Moved entire Act '{act_nm}' {'up' if delta < 0 else 'down'}.")

    def _mp_split_act_here(self) -> None:
        from tkinter import simpledialog
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("split into a new Act"):
            return
        idx, r = self._mp_selected_row()
        if r is None:
            return
        acts = mp_mod.list_acts(self.mp_current)
        suggested = f"Act {len(acts) + 1}: New Chapter"
        new_act = simpledialog.askstring(
            APP_NAME,
            f"Start a new separate Act / Chapter from '#{r['order']:02d} {r['item']['title'][:44]}' onward:",
            initialvalue=suggested,
            parent=self.root,
        )
        if not new_act or not new_act.strip():
            return
        n = mp_mod.split_act_at(self.mp_current, r["item"]["id"], new_act.strip())
        self._mp_render()
        self.mp_status_var.set(f"Separated {n} shot(s) into new Act '{new_act.strip()}'.")

    def _mp_move_shot_to_act(self) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("move shots to another Act"):
            return
        shot_ids = [iid for iid in self.mp_tree.selection() if not iid.startswith("__act__::")]
        if not shot_ids:
            messagebox.showinfo(APP_NAME, "Select one or more shots (Ctrl/Shift-click) first.")
            return
        rows_by_id = {r["item"]["id"]: r for r in ((self.mp_timeline or {}).get("rows") or [])}
        first_r = rows_by_id.get(shot_ids[0])
        acts = mp_mod.list_acts(self.mp_current)
        win = tk.Toplevel(self.root)
        win.title(f"Move {len(shot_ids)} Shot(s) to Act / Chapter")
        win.transient(self.root)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])
        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        head_lbl = (
            f"Moving {len(shot_ids)} selected shots together"
            if len(shot_ids) > 1 else
            f"Shot: #{first_r['order']:02d} {first_r['item']['title'][:52]}" if first_r else "Selected shot"
        )
        ttk.Label(frm, text=head_lbl, font=("", 9, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        ttk.Label(frm, text="Target Act (pick or type a new Act name):").grid(row=1, column=0, sticky="w", pady=4)
        cur_a = (first_r["item"].get("act") if first_r else "") or (acts[0] if acts else "Act I: Opening")
        avar = tk.StringVar(value=cur_a)
        acb = ttk.Combobox(frm, textvariable=avar, width=38, values=acts)
        acb.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=4)
        regroup_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(frm, text="Also move shot(s) cleanly into that Act's group", variable=regroup_var).grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 10))

        def _go():
            tgt = avar.get().strip()
            if not tgt:
                return
            n = mp_mod.move_items_to_act(self.mp_current, shot_ids, tgt, regroup=bool(regroup_var.get()))
            win.destroy()
            self._mp_render()
            valid = [sid for sid in shot_ids if self.mp_tree.exists(sid)]
            if valid:
                self.mp_tree.selection_set(valid)
                self.mp_tree.see(valid[0])
            self.mp_status_var.set(f"Moved {n} shot(s) to '{tgt}'.")

        foot = ttk.Frame(frm)
        foot.grid(row=3, column=0, columnspan=2, sticky="ew")
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")
        ttk.Button(foot, text="Save Changes", command=_go).pack(side="right", padx=(0, 6))
        add_button_tips(win)

    def _mp_add_act_dialog(self, *, on_added=None) -> None:
        from tkinter import simpledialog
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("add an Act"):
            return
        acts = mp_mod.list_acts(self.mp_current)
        suggested = f"Act {mp_mod._roman(len(acts) + 1)}: New Chapter"
        nm = simpledialog.askstring(
            APP_NAME,
            "New Act / Chapter name (e.g. 'Act II: Mid-Year Chaos' or 'Bonus: Bloopers'):",
            initialvalue=suggested,
            parent=self.root,
        )
        if not nm or not nm.strip():
            return
        if not mp_mod.add_act(self.mp_current, nm.strip()):
            messagebox.showinfo(APP_NAME, f"An Act named '{nm.strip()}' already exists in this plan.")
            return
        self._mp_render()
        self.mp_status_var.set(f"Added new Act '{nm.strip()}' — select any shots and click '📁 Move to Act…' to populate it!")
        if on_added:
            on_added()

    def _mp_merge_act_dialog(self, src_act: str | None = None, *, on_merged=None) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("merge Acts"):
            return
        acts = mp_mod.list_acts(self.mp_current)
        src = (src_act or self._mp_selected_act() or "").strip()
        others = [a for a in acts if a != src]
        if not src or not others:
            messagebox.showinfo(APP_NAME, "Need at least 2 Acts to merge one into another.")
            return
        win = tk.Toplevel(self.root)
        win.title("Merge Act Into Another Act")
        win.transient(self.root)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])
        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text=f"Merge all shots from '{src}' into:", font=("", 9, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        tvar = tk.StringVar(value=others[0])
        ttk.Combobox(frm, textvariable=tvar, state="readonly", width=40, values=others).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 10))

        def _ok():
            tgt = tvar.get().strip()
            if not tgt:
                return
            n = mp_mod.merge_acts(self.mp_current, src, tgt)
            win.destroy()
            if hasattr(self, "mp_act_filter_var") and self.mp_act_filter_var.get() == src:
                self.mp_act_filter_var.set("All acts")
            self._mp_render()
            self.mp_status_var.set(f"Merged '{src}' ({n} shot(s)) into '{tgt}'.")
            if on_merged:
                on_merged()

        foot = ttk.Frame(frm)
        foot.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")
        ttk.Button(foot, text="Save Changes", command=_ok).pack(side="right", padx=(0, 6))
        add_button_tips(win)

    def _mp_manage_acts_dialog(self) -> None:
        """Full Act & Chapter Manager: Add, Rename, Reorder, Merge, Set Song, Auto-Number, or Delete Acts."""
        from . import masterplan as mp_mod
        if not self.mp_current:
            messagebox.showinfo(APP_NAME, "Load or create a Master Plan first.")
            return

        awin = tk.Toplevel(self.root)
        awin.title(f"Manage Acts & Chapters — {self.mp_current['name']}")
        awin.transient(self.root)
        awin.geometry("860x460")
        awin.minsize(720, 360)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        awin.configure(bg=pal["bg"])

        outer = ttk.Frame(awin, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        ttk.Label(
            outer,
            text="Add new Acts, rename, reorder entire Acts up/down, merge two Acts, pick an Act's song, auto-number "
                 "(Act I, II, III…), or safely delete Acts (reassigning or removing shots).",
            wraplength=820,
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        tw = ttk.Frame(outer)
        tw.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        tw.columnconfigure(0, weight=1)
        tw.rowconfigure(0, weight=1)

        atree = ttk.Treeview(tw, columns=("num", "act", "shots", "len", "songs"), show="headings", selectmode="browse")
        for cid, hd, w, anc, st in (
            ("num", "#", 36, "center", False),
            ("act", "Act / Chapter Name", 300, "w", True),
            ("shots", "Shots", 56, "center", False),
            ("len", "Length", 68, "center", False),
            ("songs", "Assigned Song(s)", 260, "w", True),
        ):
            atree.heading(cid, text=hd)
            atree.column(cid, width=w, anchor=anc, stretch=st)
        atree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(tw, orient="vertical", command=atree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        atree.configure(yscrollcommand=sb.set)

        astate: dict = {"acts": []}

        def _reload(select_act: str | None = None):
            atree.delete(*atree.get_children())
            tl = mp_mod.compute_timeline(self.mp_current, panels=self.fb_panel_rows if self.fb_panel_rows else None)
            acts = mp_mod.list_acts(self.mp_current)
            astate["acts"] = acts
            for idx_i, act_nm in enumerate(acts, 1):
                rows_in = [r for r in tl["rows"] if (r["item"].get("act") or "").strip() == act_nm]
                tot_s = sum(float(r.get("effective_dur") or 0.0) for r in rows_in)
                s_names = []
                for r in rows_in:
                    sn = r.get("song_name") or ""
                    if sn and sn not in s_names:
                        s_names.append(sn)
                atree.insert("", "end", iid=act_nm, values=(
                    idx_i,
                    act_nm,
                    len(rows_in),
                    mp_mod._fmt_mmss(tot_s) if rows_in else "0:00",
                    ", ".join(s_names) if s_names else ("(empty Act)" if not rows_in else "—"),
                ))
            if select_act and atree.exists(select_act):
                atree.selection_set(select_act)
                atree.see(select_act)

        def _sel_act() -> str:
            sel = atree.selection()
            return sel[0] if sel else ""

        def _move(delta: int):
            a = _sel_act()
            if not a or not self._mp_check_unlocked("reorder Acts"):
                return
            if mp_mod.move_act_block(self.mp_current, a, delta):
                self._mp_render()
                _reload(select_act=a)

        def _rename(_e=None):
            a = _sel_act()
            if not a:
                return
            self._mp_rename_act_dialog(act_name=a)
            _reload()

        def _delete():
            a = _sel_act()
            if not a or not self._mp_check_unlocked("delete an Act"):
                return
            cnt = sum(1 for it in (self.mp_current.get("items") or []) if (it.get("act") or "").strip() == a)
            if cnt == 0:
                mp_mod.delete_act(self.mp_current, a)
                self._mp_render()
                _reload()
                return
            others = [x for x in astate["acts"] if x != a]
            if others:
                ans = messagebox.askyesnocancel(
                    APP_NAME,
                    f"Act '{a}' has {cnt} shot(s).\n\n"
                    f"• YES = Keep all {cnt} shots (move them into '{others[0]}') and delete this Act\n"
                    f"• NO  = Delete this Act AND remove its {cnt} shot(s) from the plan\n"
                    f"• CANCEL = Do nothing",
                    parent=awin,
                )
                if ans is None:
                    return
                if ans:
                    mp_mod.delete_act(self.mp_current, a, move_shots_to=others[0])
                else:
                    mp_mod.delete_act(self.mp_current, a, remove_shots=True)
            else:
                if not messagebox.askyesno(APP_NAME, f"Remove all {cnt} shot(s) in '{a}'?", parent=awin):
                    return
                mp_mod.delete_act(self.mp_current, a, remove_shots=True)
            if hasattr(self, "mp_act_filter_var") and self.mp_act_filter_var.get() == a:
                self.mp_act_filter_var.set("All acts")
            self._mp_render()
            _reload()

        def _set_song():
            a = _sel_act()
            if not a:
                return
            self._mp_pick_song(target_act=a)
            awin.after(400, lambda: _reload(select_act=a) if awin.winfo_exists() else None)

        def _autonum():
            if not self._mp_check_unlocked("auto-number Acts"):
                return
            n = mp_mod.autonumber_acts(self.mp_current)
            self._mp_render()
            _reload()
            self.mp_status_var.set(f"Auto-numbered {n} Act(s) cleanly in order (Act I, II, III…).")

        atree.bind("<Double-1>", _rename)

        foot = ttk.Frame(outer)
        foot.grid(row=2, column=0, sticky="ew")
        ttk.Button(foot, text="+ Add Act…", command=lambda: self._mp_add_act_dialog(on_added=_reload)).pack(side="left", padx=(0, 4))
        ttk.Button(foot, text="✏ Rename Act…", command=_rename).pack(side="left", padx=(0, 4))
        ttk.Button(foot, text="▲", width=3, command=lambda: _move(-1)).pack(side="left", padx=(0, 2))
        ttk.Button(foot, text="▼", width=3, command=lambda: _move(1)).pack(side="left", padx=(0, 4))
        ttk.Button(foot, text="🔀 Merge Into…", command=lambda: self._mp_merge_act_dialog(src_act=_sel_act(), on_merged=_reload)).pack(side="left", padx=(0, 4))
        ttk.Button(foot, text="🎵 Set Act Song…", command=_set_song).pack(side="left", padx=(0, 4))
        ttk.Button(foot, text="🗑 Delete Act…", command=_delete).pack(side="left", padx=(0, 6))
        ttk.Button(foot, text="↕ Auto-Number Acts", command=_autonum).pack(side="left")
        ttk.Button(foot, text="Close", command=awin.destroy).pack(side="right")

        _reload()
        add_button_tips(awin)

    def _mp_remove_act(self) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("remove an Act"):
            return
        act_nm = self._mp_selected_act()
        if not act_nm:
            return
        cnt = sum(1 for it in (self.mp_current.get("items") or []) if (it.get("act") or "").strip() == act_nm)
        if cnt == 0:
            mp_mod.delete_act(self.mp_current, act_nm)
            self._mp_render()
            self.mp_status_var.set(f"Deleted empty Act '{act_nm}'.")
            return
        if not messagebox.askyesno(
            APP_NAME,
            f"Remove all {cnt} shot(s) in '{act_nm}' from this Master Plan?\n\n(Your Flashback edits & recordings are untouched; use '📂 Manage Acts…' if you want to merge/reassign shots instead.)",
        ):
            return
        mp_mod.delete_act(self.mp_current, act_nm, remove_shots=True)
        if hasattr(self, "mp_act_filter_var") and self.mp_act_filter_var.get() == act_nm:
            self.mp_act_filter_var.set("All acts")
        self._mp_render()
        self.mp_status_var.set(f"Removed Act '{act_nm}' ({cnt} shot(s)).")

    def _mp_duplicate_plan(self) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current:
            return
        copy_name = f"{self.mp_current['name']} (Copy)"
        p = mp_mod.create_plan(copy_name, year=self.mp_current.get("year") or "", template=self.mp_current.get("template") or "classic_arc", group="Draft")
        p["items"] = [mp_mod.new_item(**{k: v for k, v in it.items() if k != "id"}) for it in (self.mp_current.get("items") or [])]
        p["locked"] = False
        mp_mod.save_plan(p)
        self._mp_refresh_list(select_id=p["id"])
        self.mp_status_var.set(f"Duplicated plan as '{p['name']}'.")

    def _mp_delete_plan(self) -> None:
        import copy as _copy
        from . import masterplan as mp_mod
        if not self.mp_current:
            return
        if not messagebox.askyesno(
            APP_NAME,
            f"Delete Master Plan '{self.mp_current['name']}'?\n\n"
            "(Only deletes the plan checklist file — your Flashback edits, replays, videos & songs are untouched.)",
        ):
            return
        deleted = _copy.deepcopy(self.mp_current)
        mp_mod.delete_plan(deleted["id"])
        self._mp_snaps.pop(deleted["id"], None)
        self._push_undo({
            "kind": "mp_delete",
            "label": f"Delete Master Plan '{deleted['name']}'",
            "plans": [deleted],
        })
        self.mp_current = None
        self._mp_refresh_list()

    def _mp_auto_build_dialog(self) -> None:
        """Smart Master Plan Draft Generator combining existing edits, suggested moments, peaceful outro & music."""
        from . import masterplan as mp_mod

        win = tk.Toplevel(self.root)
        win.title("Auto-Build Master Plan Draft")
        win.transient(self.root)
        win.geometry("660x515")
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        ttk.Label(
            frm,
            text="Automatically combine everything you have made so far + top suggested Moments + matching "
                 "non-blocked songs into one thorough, clearly separated draft (pick 2025 or 2026 to keep years separate):",
            wraplength=620,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

        cur_yr = (
            self.mp_year_filter_var.get()
            if hasattr(self, "mp_year_filter_var") and self.mp_year_filter_var.get().isdigit()
            else (self.vid_year_var.get() if hasattr(self, "vid_year_var") and self.vid_year_var.get() != "All years" else "2025")
        )
        yr_var = tk.StringVar(value=cur_yr if cur_yr.isdigit() else "2025")
        tpl_labels = [t["label"] for t in mp_mod.TEMPLATES]
        tpl_ids = [t["id"] for t in mp_mod.TEMPLATES]
        tpl_short = {"classic_arc": "Movie Arc", "chronological": "Chronological", "hype_reel": "Hype Reel", "existing_only": "Existing Edits"}
        tpl_var = tk.StringVar(value=tpl_labels[0])

        def _default_name() -> str:
            yv = yr_var.get()
            ti = tpl_labels.index(tpl_var.get()) if tpl_var.get() in tpl_labels else 0
            tid = tpl_ids[ti]
            base = f"{yv} Master Plan" if yv.isdigit() else "Full 2025–2026 Master Plan"
            if tid != "classic_arc":
                base = f"{base} ({tpl_short.get(tid, tid)})"
            return mp_mod.suggest_unique_name(base)

        ttk.Label(frm, text="Draft / Plan name:").grid(row=1, column=0, sticky="w", pady=4)
        name_var = tk.StringVar(value=_default_name())
        name_touched = {"v": False}
        name_ent = ttk.Entry(frm, textvariable=name_var)
        name_ent.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=4)
        name_ent.bind("<Key>", lambda _e: name_touched.__setitem__("v", True))

        row_yg = ttk.Frame(frm)
        row_yg.grid(row=2, column=1, sticky="w", padx=(8, 0), pady=4)
        ttk.Label(frm, text="Year & Draft group:").grid(row=2, column=0, sticky="w", pady=4)
        yr_cb = ttk.Combobox(row_yg, textvariable=yr_var, state="readonly", width=13, values=["2025", "2026", "All years"])
        yr_cb.pack(side="left", padx=(0, 8))
        grp_var = tk.StringVar(value="Draft")
        ttk.Label(row_yg, text="Group:").pack(side="left", padx=(0, 4))
        ttk.Combobox(row_yg, textvariable=grp_var, width=16, values=list(mp_mod.PLAN_GROUPS)).pack(side="left")

        ttk.Label(frm, text="Story arc template:").grid(row=3, column=0, sticky="w", pady=4)
        tpl_cb = ttk.Combobox(frm, textvariable=tpl_var, state="readonly", values=tpl_labels)
        tpl_cb.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=4)

        def _sync_suggested_name(_e=None):
            if not name_touched["v"]:
                name_var.set(_default_name())

        yr_cb.bind("<<ComboboxSelected>>", _sync_suggested_name)
        tpl_cb.bind("<<ComboboxSelected>>", _sync_suggested_name)

        dest_var = tk.StringVar(value="new")
        drow = ttk.Frame(frm)
        drow.grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 2))
        ttk.Radiobutton(drow, text="Save as a new separate draft", variable=dest_var, value="new").pack(side="left", padx=(0, 14))
        cur_nm = self.mp_current["name"][:30] if self.mp_current else "none"
        rb_rep = ttk.Radiobutton(drow, text=f"Overwrite current plan ({cur_nm})", variable=dest_var, value="replace")
        rb_rep.pack(side="left")
        if not self.mp_current:
            rb_rep.configure(state="disabled")

        rec_only_var = tk.BooleanVar(value=True)
        inc_existing = tk.BooleanVar(value=True)
        inc_moments = tk.BooleanVar(value=True)
        inc_discord = tk.BooleanVar(value=False)
        inc_outro = tk.BooleanVar(value=False)
        auto_songs = tk.BooleanVar(value=True)

        def _sync_rec_only():
            ro = bool(rec_only_var.get())
            if ro:
                inc_discord.set(False)
                inc_outro.set(False)
            cb_disc.configure(state="disabled" if ro else "normal")
            cb_outro.configure(state="disabled" if ro else "normal")

        ttk.Checkbutton(
            frm,
            text="🎥 Real recordings only (exclude unrecorded moments, Discord collages & custom placeholders)",
            variable=rec_only_var,
            command=_sync_rec_only,
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 2))
        ttk.Checkbutton(frm, text="Include all my existing Flashback Studio edits (keep my saved Seq # & songs)", variable=inc_existing).grid(row=6, column=0, columnspan=2, sticky="w", pady=2)
        mrow = ttk.Frame(frm)
        mrow.grid(row=7, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Checkbutton(mrow, text="Fill acts with top suggested Moments from Find Moments — max:", variable=inc_moments).pack(side="left")
        max_m_var = tk.IntVar(value=10)
        ttk.Spinbox(mrow, from_=2, to=30, width=4, textvariable=max_m_var).pack(side="left", padx=(6, 0))
        d_inc_row = ttk.Frame(frm)
        d_inc_row.grid(row=8, column=0, columnspan=2, sticky="w", pady=2)
        cb_disc = ttk.Checkbutton(d_inc_row, text="Include Discord screenshots & highlights (bridges missing footage) — max:", variable=inc_discord)
        cb_disc.pack(side="left")
        max_d_var = tk.IntVar(value=6)
        ttk.Spinbox(d_inc_row, from_=1, to=20, width=4, textvariable=max_d_var).pack(side="left", padx=(6, 0))
        cb_outro = ttk.Checkbutton(frm, text="End with Peaceful Outro Showcase (Stationary Building Pan + Slow Aerial Glide + Credits)", variable=inc_outro)
        cb_outro.grid(row=9, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Checkbutton(frm, text="Auto-suggest fitting non-blocked songs per Act (peaceful/chill track for the Outro)", variable=auto_songs).grid(row=10, column=0, columnspan=2, sticky="w", pady=2)
        _sync_rec_only()

        foot = ttk.Frame(frm)
        foot.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")

        def _build():
            nm = name_var.get().strip() or "Master Plan"
            yr_val = "" if yr_var.get() == "All years" else yr_var.get().strip()
            ti = tpl_cb.current()
            tid = tpl_ids[ti] if 0 <= ti < len(tpl_ids) else "classic_arc"
            rep_id = (self.mp_current["id"] if (dest_var.get() == "replace" and self.mp_current) else None)
            moms = list(getattr(self, "fm_all_moments", None) or [])
            if inc_moments.get() and not moms and self.data is not None:
                try:
                    from . import moments as mo_scan
                    moms = mo_scan.find_moments(self.data)
                    self.fm_all_moments = moms
                except Exception:
                    moms = []
            wdir = (self.server_var.get() if hasattr(self, "server_var") else "").strip()
            plan = mp_mod.auto_build_plan(
                name=nm,
                year=yr_val,
                group=grp_var.get().strip() or "Draft",
                template=tid,
                replace_plan_id=rep_id,
                include_existing=bool(inc_existing.get()),
                include_moments=bool(inc_moments.get()),
                max_moments=int(max_m_var.get() or 10),
                include_discord=bool(inc_discord.get()),
                max_discord=int(max_d_var.get() or 6),
                world_dir=wdir,
                include_peaceful_outro=bool(inc_outro.get()),
                recorded_only=bool(rec_only_var.get()),
                auto_pick_songs=bool(auto_songs.get()),
                panels=self.fb_panel_rows if self.fb_panel_rows else None,
                moments=moms,
            )
            win.destroy()
            self._mp_refresh_list(select_id=plan["id"])
            self.mp_status_var.set(f"Generated Master Plan '{plan['name']}' with {len(plan['items'])} ordered shots!")
            self.log(f"Auto-built Master Plan '{plan['name']}' ({len(plan['items'])} shots).\n")

        ttk.Button(foot, text="Generate Master Plan", command=_build).pack(side="right", padx=(0, 6))
        add_button_tips(win)

    def _mp_add_from_flashback(self) -> None:
        from . import fbpanel, masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("add shots"):
            return
        panels = self.fb_panel_rows if self.fb_panel_rows else fbpanel.list_panels()
        if not panels:
            messagebox.showinfo(APP_NAME, "No Flashback Studio replays found yet.")
            return

        win = tk.Toplevel(self.root)
        win.title("Add Existing Flashback Replay(s) to Master Plan")
        win.transient(self.root)
        win.geometry("760x440")
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        frm = ttk.Frame(win, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(1, weight=1)

        top = ttk.Frame(frm)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(top, text="Insert into Act:").pack(side="left", padx=(0, 6))
        act_var = tk.StringVar(value="Act II: Core Sequence (Your Existing Edits)")
        ttk.Entry(top, textvariable=act_var, width=42).pack(side="left", fill="x", expand=True)

        tree = ttk.Treeview(frm, columns=("yr", "seq", "name", "song", "st"), show="headings", selectmode="extended")
        for cid, hd, w, st in (("yr", "Year", 50, False), ("seq", "Seq", 46, False), ("name", "Replay", 310, True), ("song", "Song", 190, True), ("st", "Status", 75, False)):
            tree.heading(cid, text=hd)
            tree.column(cid, width=w, stretch=st)
        tree.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        for i, p in enumerate(panels):
            tree.insert("", "end", iid=str(i), values=(
                p.get("year") or "—",
                f"#{p['seq_order']}" if int(p.get("seq_order") or 0) > 0 else "—",
                p.get("name") or p.get("file") or "",
                p.get("music_name") or "—",
                p.get("status") or ("Copy" if p.get("copy") else "Orig"),
            ))

        def _add():
            sels = [panels[int(i)] for i in tree.selection() if str(i).isdigit()]
            if not sels:
                return
            for p in sels:
                sf, sn = mp_mod._panel_song_info(p)
                dur = float(p.get("export_sec") or 0.0) or 28.0
                self.mp_current["items"].append(mp_mod.new_item(
                    title=p.get("name") or p.get("file") or "Flashback Replay",
                    act=act_var.get().strip() or "Act II: Core Sequence",
                    kind=mp_mod.KIND_EXISTING,
                    vibe=mp_mod._guess_vibe_from_text(p.get("name") or ""),
                    duration_sec=dur,
                    song_file=sf,
                    song_name=sn,
                    date=p.get("date_label") or "",
                    mc_version=p.get("mc") or "",
                    flashback_dir=p.get("flashback") or "",
                    replay_uuid=p.get("uuid") or "",
                    camera_notes=f"Existing Flashback edit ({p.get('keyframes_short') or 'ready'})",
                    done=(str(p.get("status") or "").lower() == "exported"),
                ))
            mp_mod.save_plan(self.mp_current)
            win.destroy()
            self._mp_render()
            self.mp_status_var.set(f"Added {len(sels)} Flashback replay(s) to '{self.mp_current['name']}'.")

        foot = ttk.Frame(frm)
        foot.grid(row=2, column=0, sticky="ew")
        ttk.Button(foot, text="Add Selected to Plan", command=_add).pack(side="left")
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")

    def _mp_add_from_moments(self) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("add moments"):
            return
        moms = list(getattr(self, "fm_all_moments", None) or [])
        if not moms and self.data is not None:
            try:
                from . import moments as mo_scan
                moms = mo_scan.find_moments(self.data)
                self.fm_all_moments = moms
            except Exception:
                moms = []
        if not moms:
            messagebox.showinfo(APP_NAME, "Load your server/library world first (or click Scan in Find Moments).")
            return

        win = tk.Toplevel(self.root)
        win.title("Add Highlight Moment(s) to Master Plan")
        win.transient(self.root)
        win.geometry("820x480")
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        frm = ttk.Frame(win, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(1, weight=1)

        flt = ttk.Frame(frm)
        flt.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(flt, text="Search:").pack(side="left", padx=(0, 4))
        qvar = tk.StringVar()
        ttk.Entry(flt, textvariable=qvar, width=24).pack(side="left", padx=(0, 8))
        yr_var = tk.StringVar(value=self.mp_current.get("year") or "All")
        ttk.Combobox(flt, textvariable=yr_var, state="readonly", width=8, values=["All", "2025", "2026"]).pack(side="left", padx=(0, 8))
        ttk.Label(flt, text="Act:").pack(side="left", padx=(0, 4))
        act_var = tk.StringVar(value="Act III: Peak Climax & Chaos")
        ttk.Entry(flt, textvariable=act_var, width=28).pack(side="left", fill="x", expand=True)

        tree = ttk.Treeview(frm, columns=("date", "score", "title", "players", "mc"), show="headings", selectmode="extended")
        for cid, hd, w, st in (("date", "Date", 118, False), ("score", "Score", 50, False), ("title", "Moment", 320, True), ("players", "Players", 140, False), ("mc", "MC", 60, False)):
            tree.heading(cid, text=hd)
            tree.column(cid, width=w, stretch=st)
        tree.grid(row=1, column=0, sticky="nsew", pady=(0, 8))

        shown: list[dict] = []

        def _ref(*_a):
            shown.clear()
            tree.delete(*tree.get_children())
            ql = qvar.get().strip().lower()
            yv = yr_var.get().strip()
            for m in sorted(moms, key=lambda x: float(x.get("score") or 0.0), reverse=True):
                ds = mp_mod._moment_date_str(m)
                if yv and yv != "All" and ds and not ds.startswith(yv):
                    continue
                t = str(m.get("title") or "")
                pls = ", ".join(m.get("players") or [])
                if ql and ql not in f"{t} {pls} {ds}".lower():
                    continue
                idx_i = len(shown)
                shown.append(m)
                tree.insert("", "end", iid=str(idx_i), values=(ds, f"{float(m.get('score') or 0):.1f}", t, pls, m.get("mc") or ""))
                if len(shown) >= 250:
                    break

        qvar.trace_add("write", _ref)
        yr_var.trace_add("write", _ref)
        _ref()

        def _add():
            sels = [shown[int(i)] for i in tree.selection() if str(i).isdigit() and int(i) < len(shown)]
            if not sels:
                return
            for m in sels:
                ds = mp_mod._moment_date_str(m)
                pls = ", ".join(m.get("players") or [])
                self.mp_current["items"].append(mp_mod.new_item(
                    title=str(m.get("title") or "Moment"),
                    act=act_var.get().strip() or "Act III: Peak Climax & Chaos",
                    kind=mp_mod.KIND_MOMENT,
                    vibe=mp_mod._guess_vibe_from_text(str(m.get("title") or ""), m.get("tags") or [], m.get("mood")),
                    duration_sec=25.0,
                    date=ds,
                    mc_version=str(m.get("mc") or ""),
                    moment_id=str(m.get("id") or ""),
                    camera_notes=f"Players: {pls}" if pls else "",
                ))
            mp_mod.save_plan(self.mp_current)
            win.destroy()
            self._mp_render()
            self.mp_status_var.set(f"Added {len(sels)} moment(s) to '{self.mp_current['name']}'.")

        foot = ttk.Frame(frm)
        foot.grid(row=2, column=0, sticky="ew")
        ttk.Button(foot, text="Add Selected to Plan", command=_add).pack(side="left")
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")

    def _mp_add_custom_shot(self) -> None:
        from . import masterplan as mp_mod, music_match as mm
        if not self.mp_current or not self._mp_check_unlocked("add a custom shot"):
            return

        win = tk.Toplevel(self.root)
        win.title("Add Custom Shot / Stationary Pan / Outro Card")
        win.transient(self.root)
        win.geometry("600x360")
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text="Quick preset:").grid(row=0, column=0, sticky="w", pady=4)
        p_labels = [p["label"] for p in mp_mod.CUSTOM_SHOT_PRESETS]
        p_var = tk.StringVar(value=p_labels[0])
        p_cb = ttk.Combobox(frm, textvariable=p_var, state="readonly", values=p_labels)
        p_cb.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)

        ttk.Label(frm, text="Act / Chapter:").grid(row=1, column=0, sticky="w", pady=4)
        act_var = tk.StringVar()
        ttk.Entry(frm, textvariable=act_var).grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=4)

        ttk.Label(frm, text="Shot title:").grid(row=2, column=0, sticky="w", pady=4)
        title_var = tk.StringVar()
        ttk.Entry(frm, textvariable=title_var).grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=4)

        ttk.Label(frm, text="Vibe & Length (s):").grid(row=3, column=0, sticky="w", pady=4)
        vr = ttk.Frame(frm)
        vr.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=4)
        vibe_var = tk.StringVar(value="chill")
        ttk.Combobox(vr, textvariable=vibe_var, state="readonly", width=14, values=[v["id"] for v in mm.VIBES]).pack(side="left", padx=(0, 8))
        dur_var = tk.DoubleVar(value=35.0)
        ttk.Spinbox(vr, from_=3, to=300, width=6, textvariable=dur_var).pack(side="left", padx=(0, 8))
        ttk.Label(vr, text="Transition:").pack(side="left", padx=(0, 4))
        tr_var = tk.StringVar(value="Fade to peaceful outro")
        ttk.Combobox(vr, textvariable=tr_var, state="readonly", width=22, values=list(mp_mod.TRANSITION_OPTIONS)).pack(side="left")

        ttk.Label(frm, text="Camera / Pan notes:").grid(row=4, column=0, sticky="nw", pady=4)
        cam_txt = tk.Text(frm, height=4, wrap="word", font=("Segoe UI", 9),
                          bg=pal.get("field", "#ffffff"), fg=pal.get("fg", "#1f2328"))
        cam_txt.grid(row=4, column=1, sticky="ew", padx=(8, 0), pady=4)

        def _load_preset(*_a):
            i = p_cb.current()
            if 0 <= i < len(mp_mod.CUSTOM_SHOT_PRESETS):
                pr = mp_mod.CUSTOM_SHOT_PRESETS[i]
                act_var.set(pr["act"])
                title_var.set(pr["title"])
                vibe_var.set(pr["vibe"])
                dur_var.set(pr["duration_sec"])
                tr_var.set(pr["transition"])
                cam_txt.delete("1.0", "end")
                cam_txt.insert("1.0", pr["camera_notes"])

        p_cb.bind("<<ComboboxSelected>>", _load_preset)
        _load_preset()

        def _save():
            t = title_var.get().strip()
            if not t:
                return
            self.mp_current["items"].append(mp_mod.new_item(
                title=t,
                act=act_var.get().strip() or "Act V: Peaceful Outro — Base Showcase",
                kind=mp_mod.KIND_CUSTOM,
                vibe=vibe_var.get().strip() or "chill",
                duration_sec=float(dur_var.get() or 25.0),
                transition=tr_var.get().strip() or "Fade to peaceful outro",
                camera_notes=cam_txt.get("1.0", "end").strip(),
            ))
            mp_mod.save_plan(self.mp_current)
            win.destroy()
            self._mp_render()
            self.mp_status_var.set(f"Added custom shot '{t}'.")

        foot = ttk.Frame(frm)
        foot.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(foot, text="Add Shot to Plan", command=_save).pack(side="left")
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")

    def _mp_edit_shot(self) -> None:
        from . import masterplan as mp_mod, music_match as mm
        idx, r = self._mp_selected_row()
        if r is None or not self.mp_current:
            messagebox.showinfo(APP_NAME, "Select a shot in the Master Plan table first.")
            return
        it = r["item"]

        win = tk.Toplevel(self.root)
        win.title(f"Edit Shot #{r['order']:02d} — {it.get('title', '')[:40]}")
        win.transient(self.root)
        win.geometry("620x400")
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text="Act / Chapter:").grid(row=0, column=0, sticky="w", pady=4)
        act_var = tk.StringVar(value=it.get("act") or "")
        ttk.Entry(frm, textvariable=act_var).grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)

        ttk.Label(frm, text="Shot title:").grid(row=1, column=0, sticky="w", pady=4)
        title_var = tk.StringVar(value=it.get("title") or "")
        ttk.Entry(frm, textvariable=title_var).grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=4)

        ttk.Label(frm, text="Vibe / Len (s):").grid(row=2, column=0, sticky="w", pady=4)
        vr = ttk.Frame(frm)
        vr.grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=4)
        vibe_var = tk.StringVar(value=it.get("vibe") or "adventure")
        ttk.Combobox(vr, textvariable=vibe_var, state="readonly", width=13, values=[v["id"] for v in mm.VIBES]).pack(side="left", padx=(0, 8))
        dur_var = tk.DoubleVar(value=float(it.get("duration_sec") or 25.0))
        ttk.Spinbox(vr, from_=2, to=600, width=6, textvariable=dur_var).pack(side="left", padx=(0, 8))
        ttk.Label(vr, text="Transition:").pack(side="left", padx=(0, 4))
        tr_var = tk.StringVar(value=it.get("transition") or "Continue song")
        ttk.Combobox(vr, textvariable=tr_var, state="readonly", width=22, values=list(mp_mod.TRANSITION_OPTIONS)).pack(side="left")

        ttk.Label(frm, text="Assigned song:").grid(row=3, column=0, sticky="w", pady=4)
        srow = ttk.Frame(frm)
        srow.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=4)
        sfile_var = tk.StringVar(value=it.get("song_file") or "")
        sname_var = tk.StringVar(value=it.get("song_name") or r.get("song_name") or "")
        ttk.Entry(srow, textvariable=sname_var).pack(side="left", fill="x", expand=True, padx=(0, 4))

        def _browse_song():
            fp = filedialog.askopenfilename(
                parent=win, title="Pick song for this shot",
                filetypes=[("Audio", "*.mp3 *.flac *.wav *.ogg *.m4a *.opus *.aac"), ("All files", "*.*")],
            )
            if fp:
                from . import copyright_test as cpy
                sfile_var.set(fp)
                sname_var.set(cpy.clean_song_title(fp))

        ttk.Button(srow, text="Browse…", command=_browse_song).pack(side="left", padx=(0, 3))
        ttk.Button(srow, text="Clear", command=lambda: (sfile_var.set(""), sname_var.set(""))).pack(side="left")

        ttk.Label(frm, text="Camera / Pan notes:").grid(row=4, column=0, sticky="nw", pady=4)
        cam_txt = tk.Text(frm, height=4, wrap="word", font=("Segoe UI", 9),
                          bg=pal.get("field", "#ffffff"), fg=pal.get("fg", "#1f2328"))
        cam_txt.grid(row=4, column=1, sticky="ew", padx=(8, 0), pady=4)
        cam_txt.insert("1.0", it.get("camera_notes") or "")

        done_var = tk.BooleanVar(value=bool(it.get("done")))
        ttk.Checkbutton(frm, text="Mark shot as Done", variable=done_var).grid(row=5, column=1, sticky="w", padx=(8, 0), pady=4)

        def _save():
            it["act"] = act_var.get().strip() or it["act"]
            it["title"] = title_var.get().strip() or it["title"]
            it["vibe"] = vibe_var.get().strip() or it["vibe"]
            it["duration_sec"] = max(2.0, float(dur_var.get() or 25.0))
            it["transition"] = tr_var.get().strip() or "Continue song"
            it["song_file"] = sfile_var.get().strip()
            it["song_name"] = sname_var.get().strip()
            it["camera_notes"] = cam_txt.get("1.0", "end").strip()
            it["done"] = bool(done_var.get())
            mp_mod.save_plan(self.mp_current)
            win.destroy()
            self._mp_render()

        foot = ttk.Frame(frm)
        foot.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(foot, text="Save Changes", command=_save).pack(side="left")
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")

    def _mp_add_from_discord(self) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("add Discord highlights"):
            return
        wdir = (self.server_var.get() if hasattr(self, "server_var") else "").strip()
        yr = (self.mp_current.get("year") or "").strip()
        highs = mp_mod.extract_discord_highlights(wdir, year=yr, max_items=80)
        if not highs and yr:
            highs = mp_mod.extract_discord_highlights(wdir, year="", max_items=80)
        if not highs:
            messagebox.showinfo(
                APP_NAME,
                "No Discord timeline archive found for the loaded server yet.\n\n"
                "Import your Discord screenshots first via Extra / Niche -> Discord Timeline.",
            )
            return

        win = tk.Toplevel(self.root)
        win.title("Add Curated Discord Highlights to Master Plan")
        win.transient(self.root)
        win.geometry("820x500")
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        win.configure(bg=pal["bg"])

        frm = ttk.Frame(win, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(1, weight=1)

        top = ttk.Frame(frm)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(top, text="Target Act:").pack(side="left", padx=(0, 5))
        acts = mp_mod.list_acts(self.mp_current) or ["Act II: Rising Action & Highlights"]
        act_var = tk.StringVar(value=self._mp_selected_act() or acts[0])
        ttk.Combobox(top, textvariable=act_var, width=36, values=acts).pack(side="left", padx=(0, 10))
        ttk.Label(top, text="Select one or more Discord highlight days (Ctrl/Shift-click):").pack(side="left")

        tw = ttk.Frame(frm)
        tw.grid(row=1, column=0, sticky="nsew", pady=(0, 6))
        tw.columnconfigure(0, weight=1)
        tw.rowconfigure(0, weight=1)
        lt = ttk.Treeview(tw, columns=("day", "chan", "media", "vibe", "title"), show="headings", selectmode="extended")
        for cid, hd, w, anc, st in (
            ("day", "Date", 88, "center", False),
            ("chan", "Channel", 125, "w", False),
            ("media", "Media", 56, "center", False),
            ("vibe", "Vibe", 86, "center", False),
            ("title", "Top Caption / Highlight", 360, "w", True),
        ):
            lt.heading(cid, text=hd)
            lt.column(cid, width=w, anchor=anc, stretch=st)
        lt.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(tw, orient="vertical", command=lt.yview)
        sb.grid(row=0, column=1, sticky="ns")
        lt.configure(yscrollcommand=sb.set)

        for i, h in enumerate(highs):
            lt.insert("", "end", iid=str(i), values=(
                h["day"], f"#{h['channel']}", h["media_count"],
                mp_mod.VIBE_ENERGY.get(h["vibe"], (0.5, h["vibe"]))[1],
                h["title"],
            ))

        def _add():
            sel = lt.selection()
            if not sel:
                return
            tgt_act = act_var.get().strip() or "Act II: Rising Action & Highlights"
            for iid in sel:
                h = highs[int(iid)]
                self.mp_current["items"].append(mp_mod.new_item(
                    title=f"Discord: {h['title']}",
                    act=tgt_act,
                    kind=mp_mod.KIND_DISCORD,
                    vibe=h["vibe"],
                    duration_sec=18.0,
                    transition="Continue song",
                    camera_notes=f"#{h['channel']} · {h['media_count']} screenshot(s)/clips on {h['day']} — use '🎬 Re-create…' for Ken Burns collage!",
                    date=h["day"],
                ))
            mp_mod.save_plan(self.mp_current)
            win.destroy()
            self._mp_render()
            self.mp_status_var.set(f"Added {len(sel)} Discord highlight(s) to '{tgt_act}'.")

        foot = ttk.Frame(frm)
        foot.grid(row=2, column=0, sticky="ew")
        ttk.Button(foot, text="Add Selected to Plan", command=_add).pack(side="left")
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")
        add_button_tips(win)

    def _mp_pick_song(self, *, target_act: str | None = None, replace_song_key: str | None = None, replace_song_name: str = "") -> None:
        from . import masterplan as mp_mod
        if not self.mp_current:
            messagebox.showinfo(APP_NAME, "Load or create a Master Plan first.")
            return

        sel_iids = list(self.mp_tree.selection())
        shot_ids = [iid for iid in sel_iids if not iid.startswith("__act__::")]
        act_hdr_selected = any(iid.startswith("__act__::") for iid in sel_iids)
        if not replace_song_key and not target_act and act_hdr_selected and not shot_ids:
            target_act = self._mp_selected_act()

        rows_all = (self.mp_timeline or {}).get("rows") or []
        if replace_song_key:
            matching = [r for r in rows_all if r.get("song_key") == replace_song_key]
            ref = matching[0] if matching else None
            vibe = (ref["item"].get("vibe") if ref else "adventure") or "adventure"
            tot_d = sum(float(r.get("effective_dur") or 25.0) for r in matching) or 60.0
            scene = {
                "primary": vibe,
                "secondary": "emotional" if vibe == "chill" else "adventure",
                "reason": f"Bulk replace '{replace_song_name or 'song'}' across {len(matching)} shot(s) in Master Plan",
                "clip_duration_sec": tot_d,
                "climax_in_clip_sec": None,
            }
            scene_title = f"Replace '{replace_song_name or 'song'}' ({len(matching)} shots)"

            def _on_pick(song_path: str, song_title: str, _offset_s: float) -> None:
                n = mp_mod.replace_song_in_plan(self.mp_current, replace_song_key, song_path, song_title)
                self._mp_render()
                self.mp_status_var.set(f"Replaced '{replace_song_name}' → '{song_title}' across all {n} shot(s)!")

        elif target_act:
            act_rows = [r for r in rows_all if (r["item"].get("act") or "").strip() == target_act.strip()]
            ref = act_rows[0] if act_rows else None
            is_outro = "outro" in target_act.lower() or "peaceful" in target_act.lower()
            vibe = "chill" if is_outro else ((ref["item"].get("vibe") if ref else "adventure") or "adventure")
            tot_d = sum(float(r.get("effective_dur") or 25.0) for r in act_rows) or 60.0
            scene = {
                "primary": vibe,
                "secondary": "emotional" if is_outro else "adventure",
                "reason": f"Entire Act: {target_act} ({len(act_rows)} shots)",
                "clip_duration_sec": tot_d,
                "climax_in_clip_sec": None,
            }
            scene_title = f"Act: {target_act} ({len(act_rows)} shots)"

            def _on_pick(song_path: str, song_title: str, _offset_s: float) -> None:
                n = mp_mod.set_song_for_act(self.mp_current, target_act, song_path, song_title)
                self._mp_render()
                self.mp_status_var.set(f"Assigned '{song_title}' to all {n} shot(s) in '{target_act}'!")

        elif len(shot_ids) > 1:
            sel_rows = [r for r in rows_all if r["item"]["id"] in set(shot_ids)]
            ref = sel_rows[0] if sel_rows else None
            vibe = (ref["item"].get("vibe") if ref else "adventure") or "adventure"
            tot_d = sum(float(r.get("effective_dur") or 25.0) for r in sel_rows) or 60.0
            scene = {
                "primary": vibe,
                "secondary": "emotional" if vibe == "chill" else "adventure",
                "reason": f"Bulk assign to {len(shot_ids)} selected shots in Master Plan",
                "clip_duration_sec": tot_d,
                "climax_in_clip_sec": None,
            }
            scene_title = f"{len(shot_ids)} Selected Shots"

            def _on_pick(song_path: str, song_title: str, _offset_s: float) -> None:
                n = mp_mod.set_song_for_items(self.mp_current, shot_ids, song_path, song_title)
                self._mp_render()
                self.mp_status_var.set(f"Assigned '{song_title}' across {n} selected shot(s)!")

        else:
            idx, r = self._mp_selected_row()
            if r is None:
                messagebox.showinfo(APP_NAME, "Select one or more shots (or an Act header row) in the Master Plan first.")
                return
            it = r["item"]
            scene = {
                "primary": it.get("vibe") or "adventure",
                "secondary": "emotional" if it.get("vibe") == "chill" else "adventure",
                "reason": f"Master Plan #{r['order']:02d} · {it.get('act')} · Vibe: {r['vibe_badge']}",
                "clip_duration_sec": float(r.get("effective_dur") or 25.0),
                "climax_in_clip_sec": None,
            }
            scene_title = f"#{r['order']:02d} {it.get('title', '')}"

            def _on_pick(song_path: str, song_title: str, offset_s: float) -> None:
                it["song_file"] = song_path
                it["song_name"] = song_title
                it["song_offset_sec"] = float(offset_s or 0.0)
                mp_mod.save_plan(self.mp_current)
                self._mp_render()
                self.mp_status_var.set(f"Assigned '{song_title}' to shot #{r['order']:02d}. (Click 'Apply Song to Act' to span the whole chapter!)")

        self._open_music_recommender(
            mode="masterplan",
            scene=scene,
            scene_title=scene_title,
            target={"on_pick": _on_pick},
        )

    def _mp_clear_song(self, *, target_act: str | None = None) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current:
            return
        if target_act:
            n = mp_mod.set_song_for_act(self.mp_current, target_act, "", "")
            self._mp_render()
            self.mp_status_var.set(f"Cleared song from {n} shot(s) in '{target_act}'.")
            return
        shot_ids = [iid for iid in self.mp_tree.selection() if not iid.startswith("__act__::")]
        if not shot_ids:
            return
        n = mp_mod.set_song_for_items(self.mp_current, shot_ids, "", "")
        self._mp_render()
        self.mp_status_var.set(f"Cleared song from {n} selected shot(s).")

    def _mp_bulk_songs_dialog(self) -> None:
        """Manage & bulk-swap every unique song used in the current Master Plan from one clean window."""
        from . import copyright_test as cpy, masterplan as mp_mod, music_match as mm
        if not self.mp_current:
            messagebox.showinfo(APP_NAME, "Load or create a Master Plan first.")
            return

        bwin = tk.Toplevel(self.root)
        bwin.title(f"Bulk Music Manager — {self.mp_current['name']}")
        bwin.transient(self.root)
        bwin.geometry("860x440")
        bwin.minsize(720, 340)
        pal = _DARK if _DARK_ACTIVE else _LIGHT
        bwin.configure(bg=pal["bg"])

        outer = ttk.Frame(bwin, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        ttk.Label(
            outer,
            text="Every unique song currently assigned in this Master Plan. Select any song to swap it everywhere in 1 click, "
                 "auto-pick a different YouTube-Safe replacement, or clear it.",
            wraplength=820,
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        tw = ttk.Frame(outer)
        tw.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        tw.columnconfigure(0, weight=1)
        tw.rowconfigure(0, weight=1)

        stree = ttk.Treeview(tw, columns=("song", "shots", "len", "yt", "acts"), show="headings", selectmode="browse")
        for cid, hd, w, anc, st in (
            ("song", "Song in Plan", 250, "w", True),
            ("shots", "Shots", 54, "center", False),
            ("len", "Span", 66, "center", False),
            ("yt", "YouTube Verdict", 125, "center", False),
            ("acts", "Used in Acts", 280, "w", True),
        ):
            stree.heading(cid, text=hd)
            stree.column(cid, width=w, anchor=anc, stretch=st)
        stree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(tw, orient="vertical", command=stree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        stree.configure(yscrollcommand=sb.set)

        bstate: dict = {"songs": []}

        def _reload():
            stree.delete(*stree.get_children())
            tl = mp_mod.compute_timeline(self.mp_current, panels=self.fb_panel_rows if self.fb_panel_rows else None)
            songs = mp_mod.list_plan_songs(self.mp_current, timeline=tl)
            bstate["songs"] = songs
            for i, s in enumerate(songs):
                stree.insert("", "end", iid=str(i), values=(
                    s["song_name"],
                    s["shot_count"],
                    mp_mod._fmt_mmss(s["total_sec"]),
                    s["copyright_label"],
                    ", ".join(s["acts"]),
                ))

        def _sel_song() -> dict | None:
            sel = stree.selection()
            if not sel:
                return None
            idx = int(sel[0])
            return bstate["songs"][idx] if 0 <= idx < len(bstate["songs"]) else None

        def _swap_sel(_e=None):
            s = _sel_song()
            if not s:
                return
            self._mp_pick_song(replace_song_key=s["song_key"], replace_song_name=s["song_name"])
            bwin.after(400, lambda: _reload() if bwin.winfo_exists() else None)

        def _auto_replace_safe():
            s = _sel_song()
            if not s:
                return
            # Exclude all songs currently used in this plan so we pick a genuinely fresh replacement!
            used = {x["song_key"] for x in bstate["songs"]}
            acts_txt = " ".join(s["acts"]).lower()
            is_outro = "outro" in acts_txt or "peaceful" in acts_txt
            vibe = "chill" if is_outro else "adventure"
            for r in (self.mp_timeline or {}).get("rows") or []:
                if r.get("song_key") == s["song_key"]:
                    vibe = "chill" if is_outro else (r["item"].get("vibe") or "adventure")
                    break
            sf, sn = mp_mod._pick_best_song_for_vibe(
                vibe, index=mm.load_index(), cpy_db=cpy.load_db(), exclude_keys=used, prefer_instrumental=is_outro,
            )
            if not sf:
                messagebox.showinfo(APP_NAME, "No alternative non-blocked song found in your index.", parent=bwin)
                return
            n = mp_mod.replace_song_in_plan(self.mp_current, s["song_key"], sf, sn)
            self._mp_render()
            _reload()
            self.mp_status_var.set(f"Auto-swapped '{s['song_name']}' → '{sn}' across {n} shot(s)!")

        def _clear_sel():
            s = _sel_song()
            if not s:
                return
            n = mp_mod.replace_song_in_plan(self.mp_current, s["song_key"], "", "")
            self._mp_render()
            _reload()
            self.mp_status_var.set(f"Cleared '{s['song_name']}' from {n} shot(s).")

        stree.bind("<Double-1>", _swap_sel)

        foot = ttk.Frame(outer)
        foot.grid(row=2, column=0, sticky="ew")
        ttk.Button(foot, text="🔄 Swap Song…", command=_swap_sel).pack(side="left", padx=(0, 5))
        ttk.Button(foot, text="✨ Auto-Pick Safe Replacement", command=_auto_replace_safe).pack(side="left", padx=(0, 5))
        ttk.Button(foot, text="🗑 Clear Song", command=_clear_sel).pack(side="left", padx=(0, 8))
        ttk.Button(foot, text="Refresh", command=_reload).pack(side="left")
        ttk.Button(foot, text="Close", command=bwin.destroy).pack(side="right")

        _reload()
        add_button_tips(bwin)

    def _mp_apply_song_to_act(self) -> None:
        from . import masterplan as mp_mod
        idx, r = self._mp_selected_row()
        if r is None or not self.mp_current:
            messagebox.showinfo(APP_NAME, "Select a shot that has a song assigned first.")
            return
        sf = r.get("song_file") or ""
        sn = r.get("song_name") or ""
        if not sf and not sn:
            messagebox.showinfo(APP_NAME, "Assign a song to this shot first (click '🎵 Pick / Suggest Song…').")
            return
        target_act = r["item"].get("act") or ""
        count = 0
        for it in self.mp_current.get("items") or []:
            if (it.get("act") or "") == target_act:
                it["song_file"] = sf
                it["song_name"] = sn
                count += 1
        mp_mod.save_plan(self.mp_current)
        self._mp_render()
        self.mp_status_var.set(f"Applied '{sn}' across all {count} shot(s) in '{target_act}'.")

    def _mp_move_shot(self, delta: int) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("reorder shots"):
            return
        sel = list(self.mp_tree.selection())
        shot_ids = [iid for iid in sel if not iid.startswith("__act__::")]
        if not shot_ids and any(iid.startswith("__act__::") for iid in sel):
            self._mp_move_act(delta)
            return
        if not shot_ids:
            return
        if mp_mod.move_items_bulk(self.mp_current, shot_ids, delta):
            self._mp_render()
            valid = [sid for sid in shot_ids if self.mp_tree.exists(sid)]
            if valid:
                self.mp_tree.selection_set(valid)
                self.mp_tree.see(valid[0])
            if len(valid) > 1:
                self.mp_status_var.set(f"Moved {len(valid)} selected shots {'up' if delta < 0 else 'down'} together.")

    def _mp_set_position(self) -> None:
        from tkinter import simpledialog
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("move shots"):
            return
        shot_ids = [iid for iid in self.mp_tree.selection() if not iid.startswith("__act__::")]
        if not shot_ids:
            messagebox.showinfo(APP_NAME, "Select one or more shots (Ctrl/Shift-click) first.")
            return
        items = self.mp_current["items"]
        first_idx = next((i for i, it in enumerate(items) if it.get("id") == shot_ids[0]), 0)
        label = (
            f"Move {len(shot_ids)} selected shots together starting at which position (1–{len(items)})?"
            if len(shot_ids) > 1 else
            f"Move '{items[first_idx].get('title', '')[:48]}' to which position (1–{len(items)})?"
        )
        new_pos = simpledialog.askinteger(
            APP_NAME, label,
            initialvalue=first_idx + 1, minvalue=1, maxvalue=len(items), parent=self.root,
        )
        if not new_pos:
            return
        if mp_mod.set_items_position_bulk(self.mp_current, shot_ids, new_pos):
            self._mp_render()
            valid = [sid for sid in shot_ids if self.mp_tree.exists(sid)]
            if valid:
                self.mp_tree.selection_set(valid)
                self.mp_tree.see(valid[0])
            self.mp_status_var.set(f"Moved {len(valid)} shot(s) to position #{new_pos}.")

    def _mp_toggle_done(self) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current:
            return
        shot_ids = [iid for iid in self.mp_tree.selection() if not iid.startswith("__act__::")]
        if not shot_ids:
            return
        n = mp_mod.toggle_done_bulk(self.mp_current, shot_ids)
        self._mp_render()
        if n > 1:
            self.mp_status_var.set(f"Toggled Done on {n} selected shots.")

    def _mp_remove_shot(self) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current or not self._mp_check_unlocked("remove shots"):
            return
        shot_ids = [iid for iid in self.mp_tree.selection() if not iid.startswith("__act__::")]
        if not shot_ids:
            return
        if len(shot_ids) > 1 and not messagebox.askyesno(
            APP_NAME,
            f"Remove {len(shot_ids)} selected shots from this Master Plan?\n\n(Your recordings & Flashback edits stay untouched.)",
        ):
            return
        n = mp_mod.remove_items_bulk(self.mp_current, shot_ids)
        self._mp_render()
        self.mp_status_var.set(f"Removed {n} shot(s) from plan.")

    def _mp_context_menu(self, ev) -> None:
        iid = self.mp_tree.identify_row(ev.y)
        if iid and iid not in self.mp_tree.selection():
            self.mp_tree.selection_set(iid)
            self._mp_on_select()
        menu = tk.Menu(self.root, tearoff=0)
        if iid and iid.startswith("__act__::"):
            act_nm = self._mp_selected_act()
            menu.add_command(label="🔍 Full Act Breakdown (Songs, Shots & Stats)…", command=lambda: self._mp_show_act_details_dialog(act_nm))
            menu.add_separator()
            menu.add_command(label="🎵 Pick / Suggest Song for Entire Act…", command=lambda: self._mp_pick_song(target_act=act_nm))
            menu.add_command(label="🗑 Clear Song from Entire Act", command=lambda: self._mp_clear_song(target_act=act_nm))
            menu.add_separator()
            menu.add_command(label=f"✏ Rename Act '{act_nm[:28]}'…", command=self._mp_rename_act_dialog)
            menu.add_command(label="▲ Move Entire Act Up", command=lambda: self._mp_move_act(-1))
            menu.add_command(label="▼ Move Entire Act Down", command=lambda: self._mp_move_act(1))
            menu.add_command(label="🔀 Merge Act Into Another Act…", command=lambda: self._mp_merge_act_dialog(src_act=act_nm))
            menu.add_separator()
            menu.add_command(label="+ Add New Empty Act…", command=self._mp_add_act_dialog)
            menu.add_command(label="📂 Manage All Acts…", command=self._mp_manage_acts_dialog)
            menu.add_command(label="+ Custom Shot / Pan in This Act…", command=self._mp_add_custom_shot)
            menu.add_command(label="🗑 Remove / Delete This Act…", command=self._mp_remove_act)
        else:
            shot_ids = [x for x in self.mp_tree.selection() if not x.startswith("__act__::")]
            _idx, r = self._mp_selected_row()
            n_sel = len(shot_ids)
            pl = f" ({n_sel} Selected)" if n_sel > 1 else ""
            menu.add_command(label="Edit Shot…", command=self._mp_edit_shot)
            menu.add_command(label=f"🎵 Pick / Suggest Song{pl}…", command=self._mp_pick_song)
            menu.add_command(label="Apply Song to Whole Act", command=self._mp_apply_song_to_act)
            if r is not None and r.get("song_key"):
                sn_short = (r.get("song_name") or "song")[:26]
                menu.add_command(
                    label=f"🔄 Replace '{sn_short}' Everywhere in Plan…",
                    command=lambda sk=r["song_key"], sn=r.get("song_name") or "": self._mp_pick_song(replace_song_key=sk, replace_song_name=sn),
                )
            menu.add_command(label=f"🗑 Clear Song{pl}", command=self._mp_clear_song)
            menu.add_separator()
            menu.add_command(label=f"📁 Move Shot(s) to Act{pl}…", command=self._mp_move_shot_to_act)
            menu.add_command(label="✂ Split New Act Here…", command=self._mp_split_act_here)
            menu.add_command(label="✏ Rename This Act…", command=self._mp_rename_act_dialog)
            menu.add_command(label="📂 Manage All Acts…", command=self._mp_manage_acts_dialog)
            menu.add_separator()
            menu.add_command(label="▶ Open in Flashback", command=self._mp_open_in_flashback)
            menu.add_command(label=f"Toggle Done{pl}", command=self._mp_toggle_done)
            menu.add_separator()
            menu.add_command(label=f"Move Up{pl} (▲)", command=lambda: self._mp_move_shot(-1))
            menu.add_command(label=f"Move Down{pl} (▼)", command=lambda: self._mp_move_shot(1))
            menu.add_command(label=f"Set Order #{pl}…", command=self._mp_set_position)
            menu.add_command(label=f"Remove Shot(s){pl}", command=self._mp_remove_shot)
        menu.tk_popup(ev.x_root, ev.y_root)

    def _mp_refresh_live(self, *, quiet: bool = False) -> None:
        """Re-scan Flashback Studio replays from disk so Master Plan immediately reflects live Flashback edits."""
        from . import fbpanel
        try:
            self.fb_panel_rows = fbpanel.list_panels()
        except Exception:
            pass
        self._mp_render()
        if not quiet and hasattr(self, "mp_status_var"):
            self.mp_status_var.set("Refreshed live durations, song splits & status from Flashback!")

    def _mp_sync_from_flashback(self) -> None:
        from . import fbpanel, masterplan as mp_mod
        if not self.mp_current:
            return
        try:
            self.fb_panel_rows = fbpanel.list_panels()
        except Exception:
            pass
        res = mp_mod.sync_from_flashback(self.mp_current, panels=self.fb_panel_rows if self.fb_panel_rows else None)
        self._mp_render()
        msg = (
            f"Synced {res['updated_shots']} shot(s) from Flashback "
            f"({res['linked_replays']} newly linked, {res['synced_songs']} song(s) updated) — downstream splits updated!"
        )
        self.mp_status_var.set(msg)
        self.log(msg + "\n")

    def _mp_apply_to_flashback(self) -> None:
        from . import masterplan as mp_mod
        if not self.mp_current:
            return
        res = mp_mod.apply_order_to_flashback(self.mp_current, panels=self.fb_panel_rows if self.fb_panel_rows else None)
        self._vid_refresh_panels()
        self._mp_render()
        msg = (
            f"Stamped fixed Master Plan order onto {res['updated']} linked Flashback Studio clip(s)! "
            f"({res['skipped']} planned/custom shot(s) not yet in Flashback)"
        )
        self.mp_status_var.set(msg)
        self.log(msg + "\n")
        messagebox.showinfo(APP_NAME, msg + "\n\nFlashback Studio's '#' column now matches your Master Plan 1-to-1.")

    def _mp_sync_to_montage(self) -> None:
        from . import masterplan as mp_mod, montage as mo_proj
        if not self.mp_current:
            return
        yr = (self.mp_current.get("year") or "").strip()
        target_proj = self.mon_current
        if yr and (not target_proj or (target_proj.get("year") or "") != yr):
            projs = mo_proj.list_projects()
            found = next((p for p in projs if (p.get("year") or "") == yr), None)
            target_proj = found or mo_proj.create_project(f"{yr} Montage", year=yr)
        if not target_proj:
            target_proj = mo_proj.create_project(f"{self.mp_current['name']} Montage", year=yr)
        res = mp_mod.sync_plan_to_montage(self.mp_current, target_proj, panels=self.fb_panel_rows if self.fb_panel_rows else None)
        self._mon_refresh_list(select_id=target_proj["id"])
        msg = (
            f"Synced {res['clips_synced']} ordered shot(s) & {res['songs_synced']} continuous chapter song(s) "
            f"into Montage project '{res['project_name']}'!"
        )
        self.mp_status_var.set(msg)
        self.log(msg + "\n")
        messagebox.showinfo(APP_NAME, msg)

    def _mp_open_in_flashback(self) -> None:
        from . import fbpanel
        idx, r = self._mp_selected_row()
        if r is None:
            messagebox.showinfo(APP_NAME, "Select a shot in the Master Plan first.")
            return
        panel = r.get("panel")
        if panel and panel.get("flashback") and panel.get("file"):
            def work(_d):
                return fbpanel.open_in_flashback(panel["flashback"], panel["file"], instance_name=panel.get("instance"))

            def after(res):
                self.mp_status_var.set(res.get("message") or f"Opening {panel.get('name')}…")
                self.log((res.get("message") or "Opened replay in Flashback") + "\n")

            self._run(f"Opening '{panel.get('name', '')[:30]}' in Flashback…", work, after)
            return

        # Try matching moment in Find Moments if this slot came from Find Moments
        it = r["item"]
        mid = it.get("moment_id") or ""
        moms = list(getattr(self, "fm_all_moments", None) or [])
        m_match = next((m for m in moms if mid and str(m.get("id") or "") == mid), None)
        if m_match is None:
            m_match = next((m for m in moms if (m.get("title") or "").strip().lower() == (it.get("title") or "").strip().lower()), None)
        if m_match is not None and self.data is not None:
            if not m_match.get("recordings"):
                self._open_recreate_moment_dialog(m_match, plan_item=it)
                return
            from . import moments as mo_mod

            def work(data):
                res = mo_mod.watch_moment_in_flashback(data, m_match, launch=True, say=print)
                return res

            def after(res):
                if res.get("uuid") and res.get("flashback"):
                    it["replay_uuid"] = res["uuid"]
                    it["flashback_dir"] = res["flashback"]
                    from . import masterplan as mp_mod
                    mp_mod.save_plan(self.mp_current)
                self._vid_refresh_panels()
                self._mp_render()
                self.mp_status_var.set(res.get("started") or f"Opened '{it['title']}' in Flashback!")

            self._run(f"Opening moment '{it['title'][:28]}' in Flashback…", work, after)
            return

        synth_moment = {
            "id": it.get("id") or "custom",
            "title": it.get("title") or "Custom Shot",
            "players": [],
            "start": 0,
            "events": [{"t": 0, "kind": "moment", "player": "", "text": it.get("camera_notes") or it.get("title") or ""}],
        }
        self._open_recreate_moment_dialog(synth_moment, plan_item=it)

    def _mp_open_movie_assembler(self) -> None:
        """One-Click Final Movie Assembler & Automatic YouTube Chapters Studio for the current Master Plan."""
        if not getattr(self, "mp_current", None):
            messagebox.showinfo(APP_NAME, "Open or create a Master Plan first.")
            return
        from . import flashback as fbm, masterplan as mp_mod, movie_assembler as ma_mod

        plan = self.mp_current
        wdir = self._discord_world_dir() or ""

        win = tk.Toplevel(self.root)
        win.title(f"Final Movie Assembler & YouTube Chapters — {plan.get('name') or 'Master Plan'}")
        win.geometry("1260x760")
        win.minsize(1060, 640)
        try:
            self._apply_theme_to_toplevel(win)
        except Exception:
            pass

        tr_lbl_to_val = {lbl: val for val, lbl in ma_mod.TRANSITION_MODES}
        tr_val_to_lbl = {val: lbl for val, lbl in ma_mod.TRANSITION_MODES}

        v_trans = tk.StringVar(value=tr_val_to_lbl["cut"])
        v_xf = tk.StringVar(value="0.6")
        v_res = tk.StringVar(value="1920x1080 (1080p)")
        v_fps = tk.StringVar(value="60")
        v_lufs = tk.BooleanVar(value=True)
        v_cache = tk.BooleanVar(value=True)
        v_shot_ch = tk.BooleanVar(value=False)
        safe_nm = re.sub(r'[<>:"/\\|?*]+', "_", str(plan.get("name") or "Final Movie")).strip() or "Final Movie"
        default_out = os.path.join(os.path.expanduser("~"), "Videos", "2025 Montage Clips", f"{safe_nm} — FINAL.mp4")
        v_out = tk.StringVar(value=default_out)
        sum_var = tk.StringVar(value="")

        top = ttk.Frame(win, padding=(12, 8, 12, 4))
        top.pack(fill="x")
        ttk.Label(top, textvariable=sum_var, font=("Segoe UI", 10, "bold")).pack(side="left", fill="x", expand=True)
        ttk.Button(top, text="↻ Rescan Clips", command=lambda: reload_clips()).pack(side="right")

        paned = ttk.Panedwindow(win, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=12, pady=(2, 8))
        left = ttk.Frame(paned)
        right = ttk.Frame(paned, padding=(8, 0, 0, 0))
        paned.add(left, weight=3)
        paned.add(right, weight=2)

        # Left: Ordered Master Plan Clips & Linked Export Status
        cf = ttk.LabelFrame(left, text="Master Plan Sequence — Linked Exported Videos (in exact movie order)", padding=6)
        cf.pack(fill="both", expand=True)
        cols = ("num", "act", "title", "status", "dur", "spec", "file")
        tree = ttk.Treeview(cf, columns=cols, show="headings", height=16, selectmode="browse")
        for c0, h0, w0 in (
            ("num", "#", 34), ("act", "Act", 130), ("title", "Shot Title", 190),
            ("status", "Clip Status", 86), ("dur", "Length", 58), ("spec", "Video", 92), ("file", "Linked MP4", 180),
        ):
            tree.heading(c0, text=h0); tree.column(c0, width=w0, stretch=(c0 in ("title", "file")))
        sb = ttk.Scrollbar(cf, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        lbtns = ttk.Frame(left, padding=(0, 6, 0, 0))
        lbtns.pack(fill="x")
        ttk.Button(lbtns, text="📎 Link MP4 to Selected…", command=lambda: link_selected_mp4()).pack(side="left", padx=(0, 4))
        ttk.Button(lbtns, text="⚡ Auto-Link Folder…", command=lambda: auto_link_folder()).pack(side="left", padx=(0, 4))
        ttk.Button(lbtns, text="Unlink", command=lambda: unlink_selected()).pack(side="left")

        # Right top: Final Movie Settings
        sf = ttk.LabelFrame(right, text="1. Final Movie Assembly Settings", padding=8)
        sf.pack(fill="x", pady=(0, 8))
        ttk.Label(sf, text="Transitions:").pack(anchor="w")
        cb_tr = ttk.Combobox(sf, textvariable=v_trans, values=list(tr_lbl_to_val.keys()), state="readonly")
        cb_tr.pack(fill="x", pady=(2, 4))
        r1 = ttk.Frame(sf); r1.pack(fill="x", pady=2)
        ttk.Label(r1, text="Crossfade (s):").pack(side="left")
        ttk.Entry(r1, textvariable=v_xf, width=5).pack(side="left", padx=(4, 10))
        ttk.Label(r1, text="Res:").pack(side="left")
        ttk.Combobox(r1, textvariable=v_res, values=["1920x1080 (1080p)", "2560x1440 (1440p)"], state="readonly", width=16).pack(side="left", padx=(4, 8))
        ttk.Label(r1, text="FPS:").pack(side="left")
        ttk.Combobox(r1, textvariable=v_fps, values=["60", "30"], state="readonly", width=4).pack(side="left", padx=(4, 0))
        ttk.Checkbutton(sf, text="Uniform -14 LUFS loudness across every clip (YouTube standard)", variable=v_lufs).pack(anchor="w", pady=(4, 2))
        rc = ttk.Frame(sf); rc.pack(fill="x", pady=2)
        ttk.Checkbutton(rc, text="⚡ Smart Clip Cache (skip unchanged clips on re-stitch)", variable=v_cache).pack(side="left")
        ttk.Button(
            rc, text="Clear Cache", width=11,
            command=lambda: messagebox.showinfo(APP_NAME, f"Cleared {ma_mod.clear_movie_cache(ma_mod.default_cache_dir(v_out.get().strip() or default_out))} cached clip(s).", parent=win),
        ).pack(side="right")
        ro = ttk.Frame(sf); ro.pack(fill="x", pady=(4, 0))
        ttk.Entry(ro, textvariable=v_out).pack(side="left", fill="x", expand=True, padx=(0, 4))
        def pick_out():
            fp = filedialog.asksaveasfilename(parent=win, title="Save Final Movie MP4", defaultextension=".mp4", initialfile=os.path.basename(v_out.get()), filetypes=[("MP4", "*.mp4")])
            if fp:
                v_out.set(fp)
        ttk.Button(ro, text="Save As…", command=pick_out).pack(side="right")

        # Right bottom: Live Auto-Generated YouTube Chapters & Tracklist
        yf = ttk.LabelFrame(right, text="2. Auto-Generated YouTube Chapters & Music Tracklist", padding=8)
        yf.pack(fill="both", expand=True)
        yr1 = ttk.Frame(yf); yr1.pack(fill="x", pady=(0, 4))
        ttk.Checkbutton(yr1, text="Chapter per clip (instead of per Act)", variable=v_shot_ch, command=lambda: update_chapters_preview()).pack(side="left")
        ttk.Button(yr1, text="📋 Copy for YouTube", command=lambda: copy_yt()).pack(side="right")
        yt_txt = tk.Text(yf, height=12, wrap="word", font=("Consolas", 9))
        yt_txt.pack(fill="both", expand=True)

        resolved_ref: list[list[dict]] = [[]]

        def update_chapters_preview():
            txt = ma_mod.generate_youtube_description(
                plan, resolved_ref[0], include_shot_chapters=bool(v_shot_ch.get()), world_dir=wdir,
            )
            yt_txt.delete("1.0", "end")
            yt_txt.insert("1.0", txt)

        def reload_clips():
            tr_k = tr_lbl_to_val.get(v_trans.get(), "cut")
            try:
                xf_v = float(v_xf.get().strip() or 0.6) if tr_k == "crossfade" else 0.0
            except ValueError:
                xf_v = 0.0
            res = ma_mod.resolve_plan_clips(plan, crossfade_sec=xf_v)
            resolved_ref[0] = res
            tree.delete(*tree.get_children())
            ready_n = 0
            ready_dur = 0.0
            for i, c in enumerate(res):
                if c["exists"]:
                    ready_n += 1
                    ready_dur = max(ready_dur, float(c["movie_end_sec"]))
                st_s = "✅ Ready" if c["exists"] else "⬜ Missing"
                spec_s = f"{c['height']}p {c['fps']:.0f}fps" if (c["exists"] and c["height"]) else "—"
                tree.insert("", "end", iid=str(i), values=(
                    f"#{c['index']}", c["act"][:22], c["title"], st_s,
                    ma_mod.fmt_yt_ts(c["duration_sec"]), spec_s,
                    os.path.basename(c["video_path"]) if c["exists"] else "(click Link MP4…)",
                ))
            sum_var.set(f"{ready_n}/{len(res)} slot(s) have linked MP4s ready · Stitched Movie Runtime: {ma_mod.fmt_yt_ts(ready_dur)}")
            update_chapters_preview()

        def link_selected_mp4():
            sel = tree.selection()
            if not sel or not str(sel[0]).isdigit():
                messagebox.showinfo(APP_NAME, "Select a Master Plan slot first.", parent=win)
                return
            idx_i = int(sel[0])
            outs = fbm.export_folders()
            init_d = outs[0]["path"] if outs else os.path.join(os.path.expanduser("~"), "Videos")
            fp = filedialog.askopenfilename(
                parent=win, title=f"Link Exported MP4 to Slot #{idx_i + 1}",
                initialdir=init_d if os.path.isdir(init_d) else os.path.expanduser("~"),
                filetypes=[("Videos", "*.mp4 *.mov *.mkv *.webm"), ("All files", "*.*")],
            )
            if fp and idx_i < len(plan.get("items") or []):
                plan["items"][idx_i]["clip_path"] = fp
                mp_mod.save_plan(plan)
                reload_clips()
                tree.selection_set(str(idx_i))

        def unlink_selected():
            sel = tree.selection()
            if not sel or not str(sel[0]).isdigit():
                return
            idx_i = int(sel[0])
            if idx_i < len(plan.get("items") or []):
                plan["items"][idx_i]["clip_path"] = ""
                mp_mod.save_plan(plan)
                reload_clips()

        def auto_link_folder():
            folder = filedialog.askdirectory(
                parent=win, title="Choose Folder of Exported Clips to Auto-Match",
                initialdir=os.path.join(os.path.expanduser("~"), "Videos"),
            )
            if not folder or not os.path.isdir(folder):
                return
            vids = [
                os.path.join(folder, fn) for fn in os.listdir(folder)
                if fn.lower().endswith((".mp4", ".mov", ".mkv", ".webm")) and os.path.isfile(os.path.join(folder, fn))
            ]
            linked = 0
            for i, c in enumerate(resolved_ref[0]):
                if c["exists"]:
                    continue
                t_low = re.sub(r"[^a-z0-9]+", " ", str(c["title"] or "").lower()).strip()
                t_words = [w for w in t_low.split() if len(w) >= 4]
                best_p, best_sc = "", 0
                for vp in vids:
                    bn = re.sub(r"[^a-z0-9]+", " ", os.path.splitext(os.path.basename(vp))[0].lower())
                    sc = sum(1 for w in t_words if w in bn)
                    if sc > best_sc:
                        best_sc, best_p = sc, vp
                if best_p and best_sc >= 2:
                    plan["items"][i]["clip_path"] = best_p
                    linked += 1
            if linked:
                mp_mod.save_plan(plan)
                reload_clips()
            messagebox.showinfo(APP_NAME, f"Auto-linked {linked} exported MP4 clip(s) from {os.path.basename(folder)}.", parent=win)

        def copy_yt():
            txt = yt_txt.get("1.0", "end").strip()
            win.clipboard_clear()
            win.clipboard_append(txt)
            messagebox.showinfo(APP_NAME, "Copied YouTube Chapters & Tracklist to clipboard!", parent=win)

        def do_assemble():
            ready_n = sum(1 for c in resolved_ref[0] if c["exists"])
            if ready_n == 0:
                messagebox.showinfo(APP_NAME, "Link at least one exported MP4 clip first!", parent=win)
                return
            out_p = v_out.get().strip() or default_out
            tr_k = tr_lbl_to_val.get(v_trans.get(), "cut")
            try:
                xf_v = float(v_xf.get().strip() or 0.6)
            except ValueError:
                xf_v = 0.6
            is_1440 = "1440" in v_res.get()
            snap_res = [dict(c) for c in resolved_ref[0]]

            def work(_d):
                return ma_mod.assemble_final_movie(
                    plan, snap_res, out_p,
                    width=(2560 if is_1440 else 1920), height=(1440 if is_1440 else 1080),
                    fps=(60 if v_fps.get() == "60" else 30),
                    transition_mode=tr_k, crossfade_sec=xf_v,
                    normalize_lufs=bool(v_lufs.get()), use_cache=bool(v_cache.get()),
                    include_shot_chapters=bool(v_shot_ch.get()), world_dir=wdir,
                    say=lambda m: self.root.after(0, lambda msg=m: self.log(msg + "\n")),
                )

            def after(res):
                msg = (
                    f"Final Movie Assembled!\n\n"
                    f"Movie: {res['out_path']}\n"
                    f"Chapters: {os.path.basename(res['chapters_path'])}\n"
                    f"Clips: {res['clips']} ({res['cache_hits']} cached, {res['encoded_new']} encoded) · "
                    f"Length: {ma_mod.fmt_yt_ts(res['duration_sec'])} · Size: {res['size_mb']:.1f} MB"
                )
                self.log(msg.replace("\n\n", " | ") + "\n")
                if messagebox.askyesno(APP_NAME, msg + "\n\nOpen the final movie now?"):
                    try:
                        os.startfile(res["out_path"])
                    except Exception:
                        pass

            self._run(f"Assembling Final Movie ({ready_n} clips)…", work, after)

        cb_tr.bind("<<ComboboxSelected>>", lambda _e: reload_clips())
        tree.bind("<Double-1>", lambda _e: link_selected_mp4())
        bot = ttk.Frame(win, padding=(12, 4, 12, 10))
        bot.pack(fill="x")
        ttk.Button(bot, text="🎬 Assemble Final Movie MP4", command=do_assemble).pack(side="right")
        ttk.Button(bot, text="Close", command=win.destroy).pack(side="right", padx=(0, 6))
        reload_clips()

    def _mp_export_sheet(self) -> None:
        import webbrowser
        from . import masterplan as mp_mod
        if not self.mp_current:
            return
        safe_nm = re.sub(r'[<>:"/\\|?*]+', "_", self.mp_current.get("name") or "Master-Plan").strip()
        out_p = filedialog.asksaveasfilename(
            title="Export Master Plan Shot Sheet",
            initialdir=_documents_dir(),
            initialfile=f"{safe_nm} - Shot Sheet.html",
            defaultextension=".html",
            filetypes=[("Interactive HTML Shot Sheet", "*.html"), ("Markdown Shot Sheet", "*.md")],
        )
        if not out_p:
            return
        saved = mp_mod.export_shot_sheet(self.mp_current, out_p, panels=self.fb_panel_rows if self.fb_panel_rows else None)
        self.mp_status_var.set(f"Exported Shot Sheet: {os.path.basename(saved)}")
        self.log(f"Exported Master Plan Shot Sheet: {saved}\n")
        if saved.lower().endswith(".html"):
            if messagebox.askyesno(APP_NAME, f"Saved Shot Sheet:\n{saved}\n\nOpen it in your browser now?"):
                webbrowser.open("file:///" + saved.replace("\\", "/"))
        else:
            messagebox.showinfo(APP_NAME, f"Saved Markdown Shot Sheet:\n{saved}")

    # --- Montage Project tab (2026 / 2025 multi-version year-in-review builder) -----------------------

    def _tab_montage(self, nb) -> ttk.Frame:
        from . import videojoin as vj
        f = ttk.Frame(nb, padding=10)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=3, minsize=125)
        f.rowconfigure(5, weight=1, minsize=72)

        # Row 0: Project selector bar
        top = ttk.Frame(f)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(top, text="Montage project:", font=("", 9, "bold")).pack(side="left", padx=(0, 6))
        self.mon_proj_var = tk.StringVar()
        self.mon_proj_combo = ttk.Combobox(top, textvariable=self.mon_proj_var, state="readonly", width=26)
        self.mon_proj_combo.pack(side="left", padx=(0, 6))
        self.mon_proj_combo.bind("<<ComboboxSelected>>", lambda _e: self._mon_load_selected())
        ttk.Button(top, text="+ New montage…", command=self._mon_new_project).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="Delete project", command=self._mon_del_project).pack(side="left", padx=(0, 10))
        ttk.Label(top, text="Default transition:").pack(side="left", padx=(0, 4))
        self.mon_def_trans = tk.StringVar(value="fade")
        tc = ttk.Combobox(top, textvariable=self.mon_def_trans, state="readonly", width=12,
                          values=list(vj.TRANSITIONS.keys()))
        tc.pack(side="left")
        tc.bind("<<ComboboxSelected>>", lambda _e: self._mon_update_defaults())

        # Row 1: Clip actions bar
        cact = ttk.Frame(f)
        cact.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        ttk.Button(cact, text="Sync Sequence", command=self._mon_sync_sequence).pack(side="left", padx=(0, 4))
        ttk.Button(cact, text="Sync clips folder", command=self._mon_sync_clips_folder).pack(side="left", padx=(0, 4))
        ttk.Button(cact, text="Open clips folder", command=self._mon_open_clips_folder).pack(side="left", padx=(0, 8))
        ttk.Button(cact, text="Import Kept Highlights…", command=self._mon_import_highlights).pack(side="left", padx=(0, 4))
        ttk.Button(cact, text="Import Safe Copies", command=self._mon_import_copies).pack(side="left", padx=(0, 4))
        ttk.Button(cact, text="+ Add exported .mp4(s)…", command=self._mon_add_videos).pack(side="left", padx=(0, 4))
        ttk.Button(cact, text="Import folder…", command=self._mon_import_folder).pack(side="left", padx=(0, 8))
        ttk.Button(cact, text="Link .mp4…", command=self._mon_link_video).pack(side="left", padx=(0, 4))
        ttk.Button(cact, text="Make Safe Copy", command=self._mon_make_copy).pack(side="left", padx=(0, 4))
        ttk.Button(cact, text="Edit clip…", command=self._mon_edit_clip).pack(side="left", padx=(0, 4))
        ttk.Button(cact, text="▲", width=3, command=lambda: self._mon_move_clip(-1)).pack(side="left", padx=(4, 2))
        ttk.Button(cact, text="▼", width=3, command=lambda: self._mon_move_clip(1)).pack(side="left", padx=(0, 4))
        ttk.Button(cact, text="Remove", command=self._mon_remove_clip).pack(side="left")

        # Row 2: Clips pipeline table
        cwrap = ttk.Frame(f)
        cwrap.grid(row=2, column=0, sticky="nsew", pady=(0, 6))
        cwrap.columnconfigure(0, weight=1)
        cwrap.rowconfigure(0, weight=1)
        ccols = ("num", "title", "status", "trans", "vol", "file")
        ctree = ttk.Treeview(cwrap, columns=ccols, show="headings", height=6, selectmode="browse")
        for col, heading, w, stretch in (
            ("num", "#", 34, False),
            ("title", "Clip / Moment", 210, True),
            ("status", "Pipeline Status", 135, False),
            ("trans", "Next Cut", 82, False),
            ("vol", "Game Vol", 68, False),
            ("file", "Exported Video", 210, True),
        ):
            ctree.heading(col, text=heading)
            ctree.column(col, width=w, stretch=stretch, anchor="w")
        ctree.grid(row=0, column=0, sticky="nsew")
        csb = ttk.Scrollbar(cwrap, orient="vertical", command=ctree.yview)
        csb.grid(row=0, column=1, sticky="ns")
        ctree.configure(yscrollcommand=csb.set)
        ctree.bind("<Double-1>", lambda _e: self._mon_edit_clip())
        self.mon_clip_tree = ctree

        # Row 3: Songs header + buttons
        sact = ttk.Frame(f)
        sact.grid(row=3, column=0, sticky="ew", pady=(2, 4))
        ttk.Label(sact, text="Continuous Chapter Songs (span across clips seamlessly):",
                  font=("", 9, "bold")).pack(side="left", padx=(0, 8))
        ttk.Button(sact, text="+ Add chapter song…", command=self._mon_add_song).pack(side="left", padx=(0, 4))
        ttk.Button(sact, text="Suggest Music…", command=self._mon_suggest_music).pack(side="left", padx=(0, 4))
        ttk.Button(sact, text="🛡 Copyright Test…", command=lambda: self._open_copyright_test_dialog(source="montage")).pack(side="left", padx=(0, 4))
        ttk.Button(sact, text="Remove song", command=self._mon_remove_song).pack(side="left")

        # Row 5: Chapter songs table
        swrap = ttk.Frame(f)
        swrap.grid(row=5, column=0, sticky="nsew", pady=(0, 6))
        swrap.columnconfigure(0, weight=1)
        swrap.rowconfigure(0, weight=1)
        scols = ("song", "span", "offset", "vol", "fades")
        stree = ttk.Treeview(swrap, columns=scols, show="headings", height=3, selectmode="browse")
        for col, heading, w, stretch in (
            ("song", "Song File", 250, True),
            ("span", "Covers Clips", 110, False),
            ("offset", "Skip Intro", 75, False),
            ("vol", "Volume", 68, False),
            ("fades", "Fade In / Out", 105, False),
        ):
            stree.heading(col, text=heading)
            stree.column(col, width=w, stretch=stretch, anchor="w")
        stree.grid(row=0, column=0, sticky="nsew")
        ssb = ttk.Scrollbar(swrap, orient="vertical", command=stree.yview)
        ssb.grid(row=0, column=1, sticky="ns")
        stree.configure(yscrollcommand=ssb.set)
        self.mon_song_tree = stree

        # Row 6: Render & Export bar
        bot = ttk.Frame(f)
        bot.grid(row=6, column=0, sticky="ew")
        ttk.Button(bot, text="Render Final Montage (.mp4)…", command=self._mon_render).pack(side="left", padx=(0, 6))
        ttk.Button(bot, text="Export DaVinci Resolve Timeline (.fcpxml)…",
                   command=self._mon_export_resolve).pack(side="left", padx=(0, 8))
        self.mon_seamless_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            bot,
            text="Seamless continuous music",
            variable=self.mon_seamless_var,
            command=self._mon_toggle_seamless,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(bot, text="Auto-Detect Song Runs", command=self._mon_autodetect_songs).pack(side="left", padx=(0, 8))
        self.mon_status_var = tk.StringVar(value="Create or pick a montage project above (e.g. '2026 Montage').")
        ttk.Label(bot, textvariable=self.mon_status_var, foreground="gray").pack(side="left", fill="x", expand=True)

        self.mon_projects: list[dict] = []
        self.mon_current: dict | None = None
        self.after(200, self._mon_refresh_list)
        return f

    def _mon_refresh_list(self, select_id: str | None = None) -> None:
        from . import montage as mo
        self.mon_projects = mo.list_projects()
        if not self.mon_projects:
            self.mon_projects = [mo.create_project("2026 Montage", year="2026")]
        labels = [f"{p['name']}" + (f" ({p['year']})" if p.get("year") else "") for p in self.mon_projects]
        self.mon_proj_combo.configure(values=labels)
        want = select_id or (self.mon_current["id"] if self.mon_current else self.mon_projects[0]["id"])
        idx = next((i for i, p in enumerate(self.mon_projects) if p["id"] == want), 0)
        self.mon_proj_combo.current(idx)
        self.mon_current = self.mon_projects[idx]
        self._mon_render_tables()

    def _mon_load_selected(self) -> None:
        import copy as _copy
        from . import montage as mo
        idx = self.mon_proj_combo.current()
        if 0 <= idx < len(self.mon_projects):
            self.mon_current = mo.load_project(self.mon_projects[idx]["id"])
            self._mon_snaps[self.mon_current["id"]] = _copy.deepcopy(self.mon_current)
            self._mon_render_tables()

    def _mon_render_tables(self) -> None:
        from . import montage as mo
        proj = self.mon_current
        if not proj:
            return
        self.mon_def_trans.set(proj.get("default_transition", "fade"))
        if hasattr(self, "mon_seamless_var"):
            self.mon_seamless_var.set(bool(proj.get("seamless_music", True)))
        ct = self.mon_clip_tree
        keep_c = ct.selection()[0] if ct.selection() else None
        ct.delete(*ct.get_children())
        exported_n = 0
        for i, c in enumerate(proj.get("clips") or [], 1):
            st = mo.clip_status(c)
            if st in ("exported", "done"):
                exported_n += 1
            ct.insert("", "end", iid=c["id"], values=(
                str(i),
                c.get("title") or "Clip",
                mo.status_label(c),
                c.get("transition") or "fade",
                f"{int(round(float(c.get('game_volume', 0.4)) * 100))}%",
                os.path.basename(c["video_path"]) if c.get("video_path") else "—",
            ))
        if keep_c and ct.exists(keep_c):
            ct.selection_set(keep_c)

        stree = self.mon_song_tree
        stree.delete(*stree.get_children())
        for s in proj.get("songs") or []:
            sc = int(s.get("start_clip") or 0) + 1
            ec = "end" if s.get("end_clip") is None else str(int(s["end_clip"]) + 1)
            stree.insert("", "end", iid=s["id"], values=(
                s.get("name") or os.path.basename(s.get("file") or ""),
                f"Clips {sc} – {ec}",
                f"{float(s.get('offset') or 0):.1f}s",
                f"{int(round(float(s.get('volume', 0.9)) * 100))}%",
                f"{float(s.get('fade_in', 1.0)):.1f}s / {float(s.get('fade_out', 2.0)):.1f}s",
            ))
        clips_dir = mo.project_clips_folder(proj)
        self.mon_status_var.set(
            f"{proj['name']}: {len(proj['clips'])} clip(s) ({exported_n} exported), {len(proj['songs'])} song(s)  •  Folder: {clips_dir}"
        )
        self._mon_sync_undo_snapshot(f"Montage '{proj.get('name') or 'project'}'")

    def _mon_update_defaults(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        self.mon_current["default_transition"] = self.mon_def_trans.get()
        mo.save_project(self.mon_current)
        self._mon_sync_undo_snapshot(f"Default transition → {self.mon_current['default_transition']}")

    def _mon_new_project(self) -> None:
        from . import montage as mo
        win = tk.Toplevel(self.root)
        win.title("New Montage Project")
        win.transient(self.root)
        ttk.Label(win, text="Project name (e.g. 2025 Montage):").grid(row=0, column=0, padx=10, pady=(10, 4), sticky="w")
        nvar = tk.StringVar(value="2025 Montage")
        ttk.Entry(win, textvariable=nvar, width=28).grid(row=0, column=1, padx=10, pady=(10, 4))
        ttk.Label(win, text="Year filter (optional, e.g. 2025):").grid(row=1, column=0, padx=10, pady=4, sticky="w")
        yvar = tk.StringVar(value="2025")
        ttk.Entry(win, textvariable=yvar, width=12).grid(row=1, column=1, padx=10, pady=4, sticky="w")

        def ok():
            name = nvar.get().strip()
            if not name:
                return
            p = mo.create_project(name, year=yvar.get().strip())
            win.destroy()
            self._mon_refresh_list(select_id=p["id"])

        ttk.Button(win, text="Create", command=ok).grid(row=2, column=1, padx=10, pady=10, sticky="e")

    def _mon_del_project(self) -> None:
        import copy as _copy
        from . import montage as mo
        if not self.mon_current:
            return
        if not messagebox.askyesno(APP_NAME, f"Delete montage project '{self.mon_current['name']}'?\n\n"
                                             "(Only removes the project list — your videos, songs & replays are untouched.)"):
            return
        deleted = _copy.deepcopy(self.mon_current)
        mo.delete_project(deleted["id"])
        self._mon_snaps.pop(deleted["id"], None)
        self._push_undo({
            "kind": "mon_delete",
            "label": f"Delete Montage '{deleted['name']}'",
            "proj": deleted,
        })
        self.mon_current = None
        self._mon_refresh_list()

    def _mon_selected_clip_idx(self) -> int:
        if not self.mon_current:
            return -1
        sel = self.mon_clip_tree.selection()
        if not sel:
            return -1
        cid = sel[0]
        return next((i for i, c in enumerate(self.mon_current["clips"]) if c["id"] == cid), -1)

    def _mon_import_highlights(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        init_dir = self._vid_world_dir() or _documents_dir()
        path = filedialog.askopenfilename(
            title="Choose History Viewer highlights.json",
            initialdir=init_dir,
            filetypes=[("Highlights JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            n = mo.import_highlights(self.mon_current, path)
            self._mon_render_tables()
            self.mon_status_var.set(f"Imported {n} kept highlight(s) into '{self.mon_current['name']}'.")
        except (OSError, ValueError) as exc:
            messagebox.showerror(APP_NAME, str(exc))

    def _mon_import_copies(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        n = mo.import_flashback_copies(self.mon_current, only_copies=True)
        self._mon_render_tables()
        self.mon_status_var.set(f"Imported {n} Flashback safe copy(s) into '{self.mon_current['name']}'.")

    def _mon_sync_sequence(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        res = mo.sync_flashback_sequence(self.mon_current)
        self._mon_render_tables()
        if res["total_sequenced"] == 0:
            self.mon_status_var.set("No Flashback recordings have a saved Seq # yet (set Seq # in Flashback Studio or in-game).")
        else:
            self.mon_status_var.set(
                f"Synced {res['total_sequenced']} sequenced clip(s) in exact saved order "
                f"(+{res['added']} new, {res['updated']} updated)."
            )

    def _mon_open_clips_folder(self) -> None:
        from . import montage as mo
        folder = mo.project_clips_folder(self.mon_current)
        os.makedirs(folder, exist_ok=True)
        open_path(folder)

    def _mon_sync_clips_folder(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        folder = mo.project_clips_folder(self.mon_current)
        os.makedirs(folder, exist_ok=True)
        mo.save_export_config({"active_folder": folder, "active_project": os.path.basename(folder.rstrip("\\/"))})
        n = mo.import_exported_folder(self.mon_current, folder)
        self._mon_render_tables()
        if n:
            self.mon_status_var.set(f"Synced {n} new clip(s) from {folder} (also set as active Flashback export folder!).")
        else:
            self.mon_status_var.set(f"Already up to date with {folder} (active Flashback export folder).")

    def _mon_add_videos(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        init_dir = mo.project_clips_folder(self.mon_current)
        paths = filedialog.askopenfilenames(
            title="Add exported video clips",
            initialdir=init_dir if os.path.isdir(init_dir) else mo.default_videos_dir(),
            filetypes=[("Videos", "*.mp4 *.mov *.mkv *.webm"), ("All files", "*.*")],
        )
        if not paths:
            return
        default_gvol = 1.0 if not self.mon_current.get("songs") else 0.4
        for p in paths:
            self.mon_current["clips"].append(mo.new_clip(
                title=os.path.splitext(os.path.basename(p))[0],
                video_path=os.path.abspath(p),
                game_volume=default_gvol,
                transition=self.mon_current.get("default_transition", "fade"),
            ))
        mo.save_project(self.mon_current)
        self._mon_render_tables()

    def _mon_import_folder(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        init_dir = mo.project_clips_folder(self.mon_current)
        folder = filedialog.askdirectory(
            title="Folder of exported .mp4 clips",
            initialdir=init_dir if os.path.isdir(init_dir) else mo.default_videos_dir(),
        )
        if not folder:
            return
        mo.save_export_config({"active_folder": folder, "active_project": os.path.basename(folder.rstrip("\\/"))})
        n = mo.import_exported_folder(self.mon_current, folder)
        self._mon_render_tables()
        self.mon_status_var.set(f"Imported {n} exported clip(s) from {os.path.basename(folder)}.")

    def _mon_link_video(self) -> None:
        from . import montage as mo
        idx = self._mon_selected_clip_idx()
        if idx < 0 or not self.mon_current:
            messagebox.showinfo(APP_NAME, "Select a clip in the montage list first.")
            return
        init_dir = mo.project_clips_folder(self.mon_current)
        p = filedialog.askopenfilename(
            title="Link exported video for this clip",
            initialdir=init_dir if os.path.isdir(init_dir) else mo.default_videos_dir(),
            filetypes=[("Videos", "*.mp4 *.mov *.mkv *.webm"), ("All files", "*.*")],
        )
        if not p:
            return
        self.mon_current["clips"][idx]["video_path"] = os.path.abspath(p)
        mo.save_project(self.mon_current)
        self._mon_render_tables()

    def _mon_make_copy(self) -> None:
        from . import montage as mo
        idx = self._mon_selected_clip_idx()
        if idx < 0 or not self.mon_current:
            messagebox.showinfo(APP_NAME, "Select a clip first.")
            return
        clip = self.mon_current["clips"][idx]
        try:
            res = mo.make_clip_safe_copy(self.mon_current, clip["id"])
            self._mon_render_tables()
            self._vid_refresh_panels()
            self.mon_status_var.set(f"Created safe copy '{res['name']}' for '{clip['title']}'.")
        except (OSError, ValueError) as exc:
            messagebox.showinfo(APP_NAME, str(exc))

    def _mon_edit_clip(self) -> None:
        from . import montage as mo, videojoin as vj
        idx = self._mon_selected_clip_idx()
        if idx < 0 or not self.mon_current:
            return
        c = self.mon_current["clips"][idx]
        win = tk.Toplevel(self.root)
        win.title(f"Edit Clip: {c['title']}")
        win.transient(self.root)
        tvar = tk.StringVar(value=c.get("title", ""))
        trvar = tk.StringVar(value=c.get("transition", "fade"))
        gvar = tk.StringVar(value=f"{float(c.get('game_volume', 0.4)):.2f}")
        tsvar = tk.StringVar(value=f"{float(c.get('trim_start', 0.0)):.2f}")
        tevar = tk.StringVar(value="" if c.get("trim_end") is None else f"{float(c['trim_end']):.2f}")
        dvar = tk.BooleanVar(value=bool(c.get("done", False)))
        rows = [
            ("Title:", ttk.Entry(win, textvariable=tvar, width=32)),
            ("Transition to next:", ttk.Combobox(win, textvariable=trvar, state="readonly", values=list(vj.TRANSITIONS.keys()), width=16)),
            ("Game audio volume (0–2):", ttk.Entry(win, textvariable=gvar, width=10)),
            ("Trim start (sec):", ttk.Entry(win, textvariable=tsvar, width=10)),
            ("Trim end (sec, blank=full):", ttk.Entry(win, textvariable=tevar, width=10)),
        ]
        for r, (lbl, w) in enumerate(rows):
            ttk.Label(win, text=lbl).grid(row=r, column=0, padx=10, pady=4, sticky="w")
            w.grid(row=r, column=1, padx=10, pady=4, sticky="w")
        ttk.Checkbutton(win, text="Mark clip Done", variable=dvar).grid(row=len(rows), column=1, padx=10, pady=4, sticky="w")

        def save():
            try:
                c["title"] = tvar.get().strip() or c["title"]
                c["transition"] = trvar.get()
                c["game_volume"] = max(0.0, min(2.0, float(gvar.get() or "0.4")))
                c["trim_start"] = max(0.0, float(tsvar.get() or "0"))
                c["trim_end"] = None if not tevar.get().strip() else float(tevar.get().strip())
                c["done"] = bool(dvar.get())
            except ValueError:
                messagebox.showerror(APP_NAME, "Volume and trims must be numbers.", parent=win)
                return
            mo.save_project(self.mon_current)
            win.destroy()
            self._mon_render_tables()

        ttk.Button(win, text="Save", command=save).grid(row=len(rows) + 1, column=1, padx=10, pady=10, sticky="e")

    def _mon_move_clip(self, delta: int) -> None:
        from . import montage as mo
        idx = self._mon_selected_clip_idx()
        if idx < 0 or not self.mon_current:
            return
        clips = self.mon_current["clips"]
        nxt = idx + delta
        if 0 <= nxt < len(clips):
            clips[idx], clips[nxt] = clips[nxt], clips[idx]
            mo.save_project(self.mon_current)
            self._mon_render_tables()
            self.mon_clip_tree.selection_set(clips[nxt]["id"])

    def _mon_remove_clip(self) -> None:
        from . import montage as mo
        idx = self._mon_selected_clip_idx()
        if idx < 0 or not self.mon_current:
            return
        self.mon_current["clips"].pop(idx)
        mo.save_project(self.mon_current)
        self._mon_render_tables()

    def _mon_add_song(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        song = filedialog.askopenfilename(
            title="Choose a chapter song",
            filetypes=[("Audio", "*.mp3 *.wav *.ogg *.flac *.m4a *.aac *.opus"), ("All files", "*.*")],
        )
        if not song:
            return
        n_clips = max(1, len(self.mon_current["clips"]))
        win = tk.Toplevel(self.root)
        win.title("Add Chapter Song")
        win.transient(self.root)
        ttk.Label(win, text=f"Song: {os.path.basename(song)}").grid(row=0, column=0, columnspan=2, padx=10, pady=(10, 6), sticky="w")
        sc_var = tk.StringVar(value="1")
        ec_var = tk.StringVar(value=str(n_clips))
        off_var = tk.StringVar(value="0.0")
        vol_var = tk.StringVar(value="0.9")
        fi_var = tk.StringVar(value="1.0")
        fo_var = tk.StringVar(value="2.0")
        for r, (lbl, var) in enumerate((
            ("Starts on clip #:", sc_var),
            ("Ends on clip # (blank = last):", ec_var),
            ("Skip song intro (sec):", off_var),
            ("Music volume (0–2):", vol_var),
            ("Fade in (sec):", fi_var),
            ("Fade out (sec):", fo_var),
        ), start=1):
            ttk.Label(win, text=lbl).grid(row=r, column=0, padx=10, pady=3, sticky="w")
            ttk.Entry(win, textvariable=var, width=10).grid(row=r, column=1, padx=10, pady=3, sticky="w")

        def ok():
            try:
                sc = max(0, int(sc_var.get().strip() or "1") - 1)
                ec = None if not ec_var.get().strip() else max(sc, int(ec_var.get().strip()) - 1)
                s = mo.new_song(song, sc, ec,
                                offset=float(off_var.get() or "0"),
                                volume=float(vol_var.get() or "0.9"),
                                fade_in=float(fi_var.get() or "1"),
                                fade_out=float(fo_var.get() or "2"))
            except ValueError:
                messagebox.showerror(APP_NAME, "Enter valid numbers for clip range and timings.", parent=win)
                return
            self.mon_current["songs"].append(s)
            mo.save_project(self.mon_current)
            win.destroy()
            self._mon_render_tables()

        ttk.Button(win, text="Add song", command=ok).grid(row=7, column=1, padx=10, pady=10, sticky="e")

    def _mon_remove_song(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        sel = self.mon_song_tree.selection()
        if not sel:
            return
        sid = sel[0]
        self.mon_current["songs"] = [s for s in self.mon_current["songs"] if s["id"] != sid]
        mo.save_project(self.mon_current)
        self._mon_render_tables()

    def _mon_equaliser_dialog(self) -> None:
        """Visual Volume Equaliser & Loudness Matcher for Montage exported clips & chapter songs."""
        from . import fbpanel, montage as mo
        proj = self.mon_current
        if not proj:
            return
        entries: list[dict] = []
        for si, s in enumerate(proj.get("songs") or [], 1):
            fp = s.get("file") or ""
            if fp and os.path.isfile(fp):
                meas = fbpanel.measure_media_loudness(fp, offset=float(s.get("offset") or 0.0))
                entries.append({"kind": "song", "obj": s, "label": f"♪ Song {si}: {s.get('name') or os.path.basename(fp)}",
                                "vol_key": "volume", "meas": meas})
        for ci, c in enumerate(proj.get("clips") or [], 1):
            vp = c.get("video_path") or ""
            if vp and os.path.isfile(vp):
                meas = fbpanel.measure_media_loudness(vp)
                entries.append({"kind": "clip", "obj": c, "label": f"#{ci:02d} {c.get('title') or os.path.basename(vp)}",
                                "vol_key": "game_volume", "meas": meas})
        if not entries:
            messagebox.showinfo(APP_NAME, "Add exported .mp4 clips or chapter songs to this Montage first.")
            return

        win = tk.Toplevel(self.root)
        win.title(f"Volume Equaliser — {proj['name']}")
        win.transient(self.root)
        win.minsize(780, 480)
        win.geometry("860x520")
        self._style_toplevel(win)
        pal = _DARK if getattr(self, "dark_mode", False) else _LIGHT

        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(1, weight=1)

        top = ttk.LabelFrame(body, text="Target Loudness across Montage clips & chapter songs", padding=(8, 6))
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        target_var = tk.DoubleVar(value=-18.0)

        def _set_t(v: float):
            target_var.set(v)
            _draw()

        ttk.Button(top, text="Background (-24 dB)", command=lambda: _set_t(-24.0)).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="Balanced (-18 dB) ★", command=lambda: _set_t(-18.0)).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="Loud (-14 dB)", command=lambda: _set_t(-14.0)).pack(side="left", padx=(0, 10))
        ttk.Label(top, text="Target dB:").pack(side="left", padx=(0, 4))
        ttk.Spinbox(top, from_=-32.0, to=-8.0, increment=1.0, textvariable=target_var, width=6,
                    command=lambda: _draw()).pack(side="left", padx=(0, 10))
        ttk.Button(top, text="Equalise all to target", command=lambda: _equalise_all()).pack(side="left")

        canvas = tk.Canvas(body, background=pal["field"], highlightthickness=1, highlightbackground=pal["border"])
        canvas.grid(row=1, column=0, sticky="nsew", pady=(0, 8))

        status_var = tk.StringVar(value="Comparing measured audio loudness across every clip and chapter song in this montage.")
        bot = ttk.Frame(body)
        bot.grid(row=2, column=0, sticky="ew")
        ttk.Label(bot, textvariable=status_var, foreground=pal["muted"]).pack(side="left", fill="x", expand=True)
        ttk.Button(bot, text="Close", command=win.destroy).pack(side="right")

        def _draw(*_args):
            import math as _m
            canvas.delete("all")
            w = max(740, canvas.winfo_width() or 820)
            row_h, top_p = 32, 24
            x0, x1 = 290, max(510, w - 210)
            tgt = float(target_var.get())
            def _dx(db): return x0 + max(0.0, min(1.0, (db + 48.0) / 48.0)) * (x1 - x0)
            for dt in (-48, -36, -24, -18, -14, -6, 0):
                xt = _dx(dt)
                canvas.create_text(xt, 11, text=str(dt), fill=pal["muted"], font=("Segoe UI", 8))
                canvas.create_line(xt, top_p, xt, top_p + len(entries) * row_h, fill=pal["border"], dash=(2, 3))
            for i, e in enumerate(entries):
                y0 = top_p + i * row_h
                y1 = y0 + row_h - 4
                ym = (y0 + y1) / 2.0
                canvas.create_text(10, ym, text=e["label"][:38], anchor="w", fill=pal["fg"], font=("Segoe UI", 8, "bold"))
                canvas.create_rectangle(x0, y0 + 5, x1, y1 - 5, fill=pal["surface"], outline=pal["border"])
                vol = float(e["obj"].get(e["vol_key"], 1.0))
                meas = e["meas"]
                if meas and vol > 0.001:
                    out_rms = round(meas["rms_db"] + 20.0 * _m.log10(vol), 1)
                    out_pk = round(min(0.0, meas["peak_db"] + 20.0 * _m.log10(vol)), 1)
                    diff = out_rms - tgt
                    col = pal["err"] if (out_pk > -1.0 or diff > 3.0) else (pal["accent"] if diff < -3.0 else pal["ok"])
                    canvas.create_rectangle(x0 + 1, y0 + 6, max(x0 + 3, _dx(out_rms)), y1 - 6, fill=col, outline="")
                    canvas.create_text(x1 + 10, ym, text=f"{out_rms:.1f} dB (vol {int(round(vol * 100))}%)",
                                       anchor="w", fill=col, font=("Segoe UI", 8, "bold"))
                else:
                    canvas.create_text(x1 + 10, ym, text="Muted / silent", anchor="w", fill=pal["muted"], font=("Segoe UI", 8))
            xt = _dx(tgt)
            canvas.create_line(xt, top_p - 4, xt, top_p + len(entries) * row_h + 4, fill="#ffcc44", width=2, dash=(4, 2))

        def _equalise_all():
            tgt = float(target_var.get())
            n = 0
            for e in entries:
                meas = e["meas"]
                if not meas:
                    continue
                gain = fbpanel.recommended_gain_for_target(meas["rms_db"], meas["peak_db"], tgt)
                e["obj"][e["vol_key"]] = round(min(2.0, gain), 3)
                n += 1
            mo.save_project(proj)
            self._mon_render_tables()
            _draw()
            status_var.set(f"Equalised {n} item(s) in '{proj['name']}' to {tgt:.1f} dB!")

        canvas.bind("<Configure>", _draw)
        _draw()

    def _mon_toggle_seamless(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        self.mon_current["seamless_music"] = bool(self.mon_seamless_var.get())
        mo.save_project(self.mon_current)
        if self.mon_current["seamless_music"]:
            self.mon_status_var.set("Seamless continuous music ON: consecutive clips sharing a song use 1 unbroken master track.")
        else:
            self.mon_status_var.set("Seamless continuous music OFF: clips use their own exported audio as-is.")

    def _mon_autodetect_songs(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        runs = mo.detect_continuous_song_runs(self.mon_current)
        if not runs:
            messagebox.showinfo(
                APP_NAME,
                "No linked Flashback song runs were detected on this montage's clips yet.\n\n"
                "Tip: Use 'Sync Sequence' or Master Plan -> 'Sync → Montage' first so clips link to their Flashback replays.",
            )
            return
        self.mon_current["songs"] = runs
        self.mon_current["seamless_music"] = True
        mo.save_project(self.mon_current)
        self._mon_render_tables()
        self.mon_status_var.set(f"Detected {len(runs)} continuous master song run(s) from Flashback sidecars!")

    def _mon_render(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        out = filedialog.asksaveasfilename(
            title="Render Final Montage MP4",
            initialfile=f"{self.mon_current['id']}.mp4",
            defaultextension=".mp4",
            filetypes=[("MP4 Video", "*.mp4")],
        )
        if not out:
            return
        proj = dict(self.mon_current)
        use_seamless = bool(self.mon_seamless_var.get()) if hasattr(self, "mon_seamless_var") else True

        def job(_data):
            return mo.render_project(proj, out, say=print, seamless_music=use_seamless)

        def done(res):
            tag = " [Seamless Music]" if res.get("seamless_music") else ""
            self.mon_status_var.set(
                f"Rendered {res['clips']} clip(s) + {res['songs']} song(s){tag} ({res['seconds']:.1f}s) -> {os.path.basename(res['output'])}"
            )
            open_path(os.path.dirname(res["output"]))

        self._run(f"Rendering {proj['name']}…", job, done)

    def _mon_export_resolve(self) -> None:
        from . import montage as mo
        if not self.mon_current:
            return
        out = filedialog.asksaveasfilename(
            title="Export DaVinci Resolve Timeline (.fcpxml)",
            initialfile=f"{self.mon_current['id']}.fcpxml",
            defaultextension=".fcpxml",
            filetypes=[("Final Cut Pro XML (Resolve)", "*.fcpxml")],
        )
        if not out:
            return
        try:
            saved = mo.export_resolve_fcpxml(self.mon_current, out)
            self.mon_status_var.set(f"Exported DaVinci Resolve timeline -> {os.path.basename(saved)}")
            self.log(f"Exported Resolve FCPXML: {saved}\n")
        except (OSError, ValueError) as exc:
            messagebox.showerror(APP_NAME, str(exc))

    # --- Timeline Markers Organizer Tab (synced live with Flashback ruler markers!) --------------

    def _vid_open_markers_tab(self) -> None:
        """Jump from Flashback Studio to the Markers tab filtered to the selected recording."""
        pick = self._vid_selected_panel() if hasattr(self, "_vid_selected_panel") else None
        if pick and hasattr(self, "mk_rec_var"):
            rname = pick.get("name") or pick.get("file") or ""
            if rname:
                self.mk_rec_var.set(rname)
        nb = getattr(self, "nb", None)
        if nb is not None:
            for tid in nb.tabs():
                if nb.tab(tid, "text") == "Markers":
                    nb.select(tid)
                    break
        self._mk_refresh()

    def _tab_markers(self, nb) -> ttk.Frame:
        """Organized Timeline Markers browser across every Flashback recording & instance."""
        from . import fbpanel as _fbp
        f = ttk.Frame(nb, padding=10)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)

        # Row 0: Filter & Organization controls
        top = ttk.Frame(f)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        top.columnconfigure(9, weight=1)

        ttk.Label(top, text="View:").grid(row=0, column=0, sticky="w", padx=(0, 3))
        self.mk_group_var = tk.StringVar(value="By Recording")
        grp_cb = ttk.Combobox(
            top, textvariable=self.mk_group_var,
            values=["By Recording", "By Category", "Chronological (All)"],
            state="readonly", width=16,
        )
        grp_cb.grid(row=0, column=1, sticky="w", padx=(0, 8))
        grp_cb.bind("<<ComboboxSelected>>", lambda _e: self._mk_render())

        ttk.Label(top, text="Year:").grid(row=0, column=2, sticky="w", padx=(0, 3))
        self.mk_year_var = tk.StringVar(value="All years")
        yr_cb = ttk.Combobox(
            top, textvariable=self.mk_year_var,
            values=["All years", "2025", "2026"],
            state="readonly", width=9,
        )
        yr_cb.grid(row=0, column=3, sticky="w", padx=(0, 8))
        yr_cb.bind("<<ComboboxSelected>>", lambda _e: self._mk_refresh())

        ttk.Label(top, text="Category:").grid(row=0, column=4, sticky="w", padx=(0, 3))
        self.mk_cat_var = tk.StringVar(value="All")
        cat_cb = ttk.Combobox(
            top, textvariable=self.mk_cat_var,
            values=["All", *_fbp.MARKER_CATEGORIES, "Flashback"],
            state="readonly", width=11,
        )
        cat_cb.grid(row=0, column=5, sticky="w", padx=(0, 8))
        cat_cb.bind("<<ComboboxSelected>>", lambda _e: self._mk_render())

        ttk.Label(top, text="Recording:").grid(row=0, column=6, sticky="w", padx=(0, 3))
        self.mk_rec_var = tk.StringVar(value="All recordings")
        self.mk_rec_cb = ttk.Combobox(
            top, textvariable=self.mk_rec_var,
            values=["All recordings"],
            state="readonly", width=26,
        )
        self.mk_rec_cb.grid(row=0, column=7, sticky="w", padx=(0, 8))
        self.mk_rec_cb.bind("<<ComboboxSelected>>", lambda _e: self._mk_render())

        ttk.Label(top, text="Search:").grid(row=0, column=8, sticky="w", padx=(0, 3))
        self.mk_search_var = tk.StringVar(value="")
        mk_ent = ttk.Entry(top, textvariable=self.mk_search_var, width=18)
        mk_ent.grid(row=0, column=9, sticky="ew", padx=(0, 8))
        self.mk_search_var.trace_add("write", lambda *_a: self._mk_render())

        self.mk_native_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            top, text="Native zip markers", variable=self.mk_native_var,
            command=self._mk_refresh,
        ).grid(row=0, column=10, sticky="w", padx=(0, 8))

        ttk.Button(top, text="Refresh", command=self._mk_refresh).grid(row=0, column=11, sticky="e")

        # Row 1: Organized Markers Treeview
        tf = ttk.Frame(f)
        tf.grid(row=1, column=0, sticky="nsew", pady=(0, 6))
        tf.columnconfigure(0, weight=1)
        tf.rowconfigure(0, weight=1)

        cols = ("time", "category", "title", "note", "recording", "date", "instance")
        self.mk_tree = ttk.Treeview(tf, columns=cols, show="headings", selectmode="browse")
        heads = [
            ("time", "Time", 72, "e"),
            ("category", "Category", 96, "w"),
            ("title", "What Happened", 280, "w"),
            ("note", "Notes / Details", 260, "w"),
            ("recording", "Recording", 220, "w"),
            ("date", "Date", 112, "w"),
            ("instance", "Instance", 115, "w"),
        ]
        for cid, htxt, w, anc in heads:
            self.mk_tree.heading(cid, text=htxt)
            self.mk_tree.column(cid, width=w, minwidth=50, anchor=anc)
        vsb = ttk.Scrollbar(tf, orient="vertical", command=self.mk_tree.yview)
        hsb = ttk.Scrollbar(tf, orient="horizontal", command=self.mk_tree.xview)
        self.mk_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.mk_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        self.mk_tree.bind("<<TreeviewSelect>>", lambda _e: self._mk_on_select())
        self.mk_tree.bind("<Double-1>", lambda _e: self._mk_open_in_flashback())
        self.mk_tree.bind("<Delete>", lambda _e: self._mk_delete())
        self.mk_tree.bind("<Button-3>", self._mk_context_menu)

        self._mk_all: list[dict] = []
        self._mk_by_iid: dict[str, dict] = {}

        # Row 2: Selected marker details box
        det = ttk.LabelFrame(f, text="Selected Marker Details", padding=(8, 4))
        det.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        det.columnconfigure(0, weight=1)
        self.mk_detail_var = tk.StringVar(
            value="Tip: Inside Flashback press 'M' (or click '+ Marker (M)') to pin coloured dots right on the timeline — they appear organized here automatically!"
        )
        ttk.Label(det, textvariable=self.mk_detail_var, wraplength=1040, justify="left").grid(row=0, column=0, sticky="w")

        # Row 3: Action toolbar
        bar = ttk.Frame(f)
        bar.grid(row=3, column=0, sticky="ew")
        ttk.Button(bar, text="▶ Open in Flashback @ Marker", command=self._mk_open_in_flashback).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="+ Add Marker…", command=self._mk_add_dialog).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="✏ Edit Marker…", command=self._mk_edit_dialog).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="🗑 Delete Marker", command=self._mk_delete).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="+ Send to Master Plan", command=self._mk_send_to_master_plan).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="📥 Import Server Events", command=self._mk_import_server_events).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="📄 Export Markers…", command=self._mk_export).pack(side="left", padx=(0, 10))
        self.mk_summary_var = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.mk_summary_var, foreground="gray").pack(side="right")

        self.after(600, self._mk_refresh)
        return f

    def _mk_apply_tree_tags(self) -> None:
        if not hasattr(self, "mk_tree"):
            return
        dark = bool(getattr(self, "dark_mode", False))
        self.mk_tree.tag_configure(
            "mk_group",
            background="#222a3a" if dark else "#e6eef8",
            foreground="#8cc4ff" if dark else "#173c6e",
            font=("Segoe UI", 9, "bold"),
        )
        cat_fg = {
            "Highlight": "#ffd859" if dark else "#9a6b00",
            "Funny": "#69f07a" if dark else "#157a29",
            "Build": "#5cd6ff" if dark else "#006b99",
            "Fight": "#ff7070" if dark else "#b81d1d",
            "Story": "#d19cff" if dark else "#6f2dbd",
            "Music": "#ffab5c" if dark else "#b85400",
            "Cut / Skip": "#9aa4b2" if dark else "#5f6875",
            "Note": "#e6ecf5" if dark else "#222933",
            "Flashback": "#90b8e8" if dark else "#2f5d8c",
        }
        for cat, col in cat_fg.items():
            self.mk_tree.tag_configure(f"mk_cat_{cat}", foreground=col)

    def _mk_refresh(self) -> None:
        from . import fbpanel as _fbp
        try:
            yr = self.mk_year_var.get() if hasattr(self, "mk_year_var") else "All years"
            inc_nat = bool(self.mk_native_var.get()) if hasattr(self, "mk_native_var") else True
            self._mk_all = _fbp.scan_all_markers(year=yr, include_native=inc_nat)
            recs = sorted({m.get("replay_name") or m.get("replay_file") or "" for m in self._mk_all if m.get("replay_name") or m.get("replay_file")})
            if hasattr(self, "mk_rec_cb"):
                cur_r = self.mk_rec_var.get()
                vals = ["All recordings", *recs]
                self.mk_rec_cb.configure(values=vals)
                if cur_r not in vals:
                    self.mk_rec_var.set("All recordings")
            self._mk_render()
        except Exception as exc:
            if hasattr(self, "mk_summary_var"):
                self.mk_summary_var.set(f"Error scanning markers: {exc}")

    def _mk_filtered(self) -> list[dict]:
        cat_f = self.mk_cat_var.get() if hasattr(self, "mk_cat_var") else "All"
        rec_f = self.mk_rec_var.get() if hasattr(self, "mk_rec_var") else "All recordings"
        q = (self.mk_search_var.get() if hasattr(self, "mk_search_var") else "").strip().lower()
        out = []
        for mk in getattr(self, "_mk_all", []):
            if cat_f and cat_f != "All" and str(mk.get("category") or "").lower() != cat_f.lower():
                continue
            rname = mk.get("replay_name") or mk.get("replay_file") or ""
            if rec_f and rec_f != "All recordings" and rname != rec_f:
                continue
            if q:
                hay = f"{mk.get('title', '')} {mk.get('note', '')} {mk.get('category', '')} {rname} {mk.get('date', '')} {mk.get('time_str', '')}".lower()
                if q not in hay:
                    continue
            out.append(mk)
        return out

    def _mk_render(self) -> None:
        if not hasattr(self, "mk_tree"):
            return
        self._mk_apply_tree_tags()
        self.mk_tree.delete(*self.mk_tree.get_children())
        self._mk_by_iid.clear()
        items = self._mk_filtered()
        mode = self.mk_group_var.get() if hasattr(self, "mk_group_var") else "By Recording"
        unique_recs = {m.get("replay_name") or m.get("replay_file") or "" for m in items}

        def _insert_row(mk: dict, idx: int) -> None:
            iid = f"mk_{idx}_{mk.get('uid', '')}_{mk.get('id', '')}"
            cat = mk.get("category") or "Highlight"
            src_tag = " [zip]" if mk.get("source") == "Flashback" else ""
            self.mk_tree.insert(
                "", "end", iid=iid,
                values=(
                    mk.get("time_str") or "00:00",
                    f"● {cat}{src_tag}",
                    mk.get("title") or "",
                    mk.get("note") or "",
                    mk.get("replay_name") or mk.get("replay_file") or "",
                    mk.get("date") or "",
                    mk.get("instance") or "",
                ),
                tags=(f"mk_cat_{cat}",),
            )
            self._mk_by_iid[iid] = mk

        if mode == "By Recording":
            groups: dict[str, list[dict]] = {}
            for mk in items:
                k = f"{mk.get('date') or 'Undated'}  |  {mk.get('replay_name') or mk.get('replay_file') or '(unknown)'}"
                groups.setdefault(k, []).append(mk)
            idx = 0
            for gkey, gitems in groups.items():
                gitems.sort(key=lambda x: int(x.get("tick") or 0))
                seq = int(gitems[0].get("seq_order") or 0)
                seq_s = f"  [Seq #{seq:02d}]" if seq > 0 else ""
                self.mk_tree.insert(
                    "", "end",
                    values=(f"({len(gitems)})", "📁 Recording", f"━━ {gkey}{seq_s} ━━", "", "", "", gitems[0].get("instance") or ""),
                    tags=("mk_group",),
                )
                for mk in gitems:
                    _insert_row(mk, idx)
                    idx += 1
        elif mode == "By Category":
            groups_c: dict[str, list[dict]] = {}
            for mk in items:
                groups_c.setdefault(mk.get("category") or "Highlight", []).append(mk)
            idx = 0
            for ckey, citems in groups_c.items():
                self.mk_tree.insert(
                    "", "end",
                    values=(f"({len(citems)})", f"🏷 {ckey}", f"━━ {ckey} ({len(citems)} marker{'s' if len(citems) != 1 else ''}) ━━", "", "", "", ""),
                    tags=("mk_group",),
                )
                for mk in citems:
                    _insert_row(mk, idx)
                    idx += 1
        else:
            for idx, mk in enumerate(items):
                _insert_row(mk, idx)

        self.mk_summary_var.set(
            f"{len(items)} marker{'s' if len(items) != 1 else ''} across {len(unique_recs)} recording{'s' if len(unique_recs) != 1 else ''}"
        )

    def _mk_selected(self) -> dict | None:
        if not hasattr(self, "mk_tree"):
            return None
        sel = self.mk_tree.selection()
        if not sel:
            return None
        return self._mk_by_iid.get(sel[0])

    def _mk_on_select(self) -> None:
        mk = self._mk_selected()
        if not mk:
            return
        pos_s = f"  ·  Coords: ({mk['x']:.1f}, {mk['y']:.1f}, {mk['z']:.1f})" if mk.get("has_pos") else ""
        note_s = f"\nNote: {mk['note']}" if mk.get("note") else ""
        src_s = "Flashback native zip marker" if mk.get("source") == "Flashback" else "MCSM Timeline Marker"
        self.mk_detail_var.set(
            f"[{mk.get('time_str')} · tick {mk.get('tick')}]  [{mk.get('category')}]  {mk.get('title')}\n"
            f"Recording: {mk.get('replay_name')}  ({mk.get('date') or 'Undated'} · {mk.get('instance') or 'Flashback'} · {src_s}){pos_s}{note_s}"
        )

    def _mk_context_menu(self, ev) -> None:
        iid = self.mk_tree.identify_row(ev.y)
        if iid:
            self.mk_tree.selection_set(iid)
        mk = self._mk_selected()
        if not mk:
            return
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label=f"▶ Open in Flashback @ {mk.get('time_str')}", command=self._mk_open_in_flashback)
        menu.add_command(label="✏ Edit Marker…", command=self._mk_edit_dialog)
        menu.add_command(label="+ Send to Master Plan", command=self._mk_send_to_master_plan)
        if mk.get("source") != "Flashback":
            menu.add_separator()
            menu.add_command(label="🗑 Delete Marker", command=self._mk_delete)
        menu.tk_popup(ev.x_root, ev.y_root)

    def _mk_open_in_flashback(self) -> None:
        from . import fbpanel as _fbp
        mk = self._mk_selected()
        if not mk:
            messagebox.showinfo(APP_NAME, "Select a timeline marker first.")
            return
        fb_dir = mk.get("flashback") or ""
        rfile = mk.get("replay_path") or mk.get("replay_file") or ""
        if not fb_dir or not rfile:
            messagebox.showinfo(APP_NAME, "Recording file not found on disk for this marker.")
            return
        try:
            res = _fbp.open_in_flashback(
                fb_dir, rfile,
                instance_name=mk.get("instance") or "",
                tick=int(mk.get("tick") or 0),
            )
            self.mk_detail_var.set(res.get("message") or "Opening replay in Flashback…")
            self.log(f"{res.get('message')}\n")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Could not open in Flashback:\n{exc}")

    def _mk_add_dialog(self) -> None:
        from . import fbpanel as _fbp
        panels = _fbp.list_panels()
        if not panels:
            messagebox.showinfo(APP_NAME, "No Flashback recordings found yet.")
            return
        cur_rec = self.mk_rec_var.get() if hasattr(self, "mk_rec_var") else "All recordings"
        self._mk_open_editor_dialog(panels=panels, existing=None, preselect_rec=cur_rec)

    def _mk_edit_dialog(self) -> None:
        mk = self._mk_selected()
        if not mk:
            messagebox.showinfo(APP_NAME, "Select a marker to edit first.")
            return
        if mk.get("source") == "Flashback":
            if not messagebox.askyesno(
                APP_NAME,
                "This is a native Flashback zip marker (read-only inside the .zip).\n\n"
                "Save an editable MCSM marker at the same timestamp with your custom title, category & notes?",
            ):
                return
        self._mk_open_editor_dialog(panels=None, existing=mk, preselect_rec="")

    def _mk_open_editor_dialog(self, *, panels: list[dict] | None, existing: dict | None, preselect_rec: str) -> None:
        from . import fbpanel as _fbp
        win = tk.Toplevel(self)
        win.title("Edit Timeline Marker" if existing else "Add Timeline Marker")
        win.transient(self.winfo_toplevel())
        win.grab_set()
        frm = ttk.Frame(win, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")
        frm.columnconfigure(1, weight=1)

        rec_map: dict[str, dict] = {}
        rec_var = tk.StringVar(value="")
        row = 0
        if existing is None and panels:
            labels = []
            default_lbl = ""
            for p in panels:
                lbl = f"{p.get('date_label') or p.get('date') or 'Undated'} — {p.get('name') or p.get('file')} ({p.get('instance') or ''})"
                rec_map[lbl] = p
                labels.append(lbl)
                if preselect_rec and preselect_rec != "All recordings" and (p.get("name") == preselect_rec or p.get("file") == preselect_rec):
                    default_lbl = lbl
            rec_var.set(default_lbl or labels[0])
            ttk.Label(frm, text="Recording:").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
            ttk.Combobox(frm, textvariable=rec_var, values=labels, state="readonly", width=54).grid(row=row, column=1, sticky="ew", pady=4)
            row += 1
        elif existing is not None:
            ttk.Label(frm, text="Recording:").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
            ttk.Label(frm, text=f"{existing.get('replay_name')} ({existing.get('instance') or ''})").grid(row=row, column=1, sticky="w", pady=4)
            row += 1

        time_var = tk.StringVar(value=(existing.get("time_str") if existing else "00:00"))
        ttk.Label(frm, text="Timestamp (MM:SS):").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(frm, textvariable=time_var, width=18).grid(row=row, column=1, sticky="w", pady=4)
        row += 1

        cat_default = existing.get("category") if (existing and existing.get("category") in _fbp.MARKER_CATEGORIES) else "Highlight"
        cat_var = tk.StringVar(value=cat_default)
        ttk.Label(frm, text="Category:").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Combobox(frm, textvariable=cat_var, values=list(_fbp.MARKER_CATEGORIES), state="readonly", width=18).grid(row=row, column=1, sticky="w", pady=4)
        row += 1

        title_var = tk.StringVar(value=(existing.get("title") if existing else ""))
        ttk.Label(frm, text="What happened:").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
        t_ent = ttk.Entry(frm, textvariable=title_var, width=52)
        t_ent.grid(row=row, column=1, sticky="ew", pady=4)
        row += 1

        ttk.Label(frm, text="Notes / details:").grid(row=row, column=0, sticky="nw", padx=(0, 8), pady=4)
        note_txt = tk.Text(frm, height=4, width=52, wrap="word", font=("Segoe UI", 9))
        note_txt.grid(row=row, column=1, sticky="ew", pady=4)
        if existing and existing.get("note") and existing.get("source") != "Flashback":
            note_txt.insert("1.0", existing["note"])
        row += 1

        def _save():
            tick = _fbp.parse_marker_time_to_tick(time_var.get())
            if tick is None:
                messagebox.showerror(APP_NAME, "Enter a valid timestamp like 01:25, 1:05:10, or 45s.", parent=win)
                return
            if existing is not None:
                fb_dir = existing.get("flashback") or ""
                uid = existing.get("uid") or ""
                rname = existing.get("replay_name") or ""
                rfile = existing.get("replay_file") or ""
                mid = "" if existing.get("source") == "Flashback" else str(existing.get("id") or "")
            else:
                p = rec_map.get(rec_var.get())
                if not p:
                    return
                fb_dir = p.get("flashback") or ""
                uid = p.get("uuid") or p.get("uid") or ""
                rname = p.get("name") or ""
                rfile = p.get("file") or ""
                mid = ""
            _fbp.upsert_marker(
                fb_dir, uid,
                marker_id=mid,
                tick=tick,
                title=title_var.get().strip(),
                category=cat_var.get().strip() or "Highlight",
                note=note_txt.get("1.0", "end").strip(),
                replay_name=rname,
                replay_file=rfile,
            )
            win.destroy()
            self._mk_refresh()

        btns = ttk.Frame(frm)
        btns.grid(row=row, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(btns, text="Save Marker", command=_save).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="left")
        self._style_toplevel(win)
        t_ent.focus_set()

    def _mk_delete(self) -> None:
        from . import fbpanel as _fbp
        mk = self._mk_selected()
        if not mk:
            messagebox.showinfo(APP_NAME, "Select a marker to delete first.")
            return
        if mk.get("source") == "Flashback":
            messagebox.showinfo(APP_NAME, "Native Flashback zip markers are baked into the original .zip and cannot be deleted from MCSM.")
            return
        if not messagebox.askyesno(APP_NAME, f"Delete timeline marker:\n\n[{mk.get('time_str')}] {mk.get('title')}?"):
            return
        if _fbp.delete_marker(mk.get("flashback") or "", mk.get("uid") or "", mk.get("id") or ""):
            self._mk_refresh()

    def _mk_send_to_master_plan(self) -> None:
        from . import masterplan as mp_mod
        mk = self._mk_selected()
        if not mk:
            messagebox.showinfo(APP_NAME, "Select a marker first.")
            return
        plan = getattr(self, "_mp_plan", None)
        if not isinstance(plan, dict):
            messagebox.showinfo(APP_NAME, "Open or create a Master Plan in the 'Master Plan' tab first.")
            return
        cat_to_vibe = {
            "Highlight": "Epic", "Funny": "Chaotic", "Build": "Peaceful",
            "Fight": "Hype", "Story": "Emotional", "Music": "Adventure",
        }
        if hasattr(self, "_undo_push_mp"):
            self._undo_push_mp("Add marker to Master Plan")
        shot = mp_mod.make_item(
            kind="existing",
            title=f"{mk.get('title')} ({mk.get('time_str')})",
            act=plan["items"][-1].get("act", "Act I: Highlights") if plan.get("items") else "Act I: Highlights",
            vibe=cat_to_vibe.get(mk.get("category") or "", "Adventure"),
            duration_sec=25.0,
            replay_uid=mk.get("uid") or "",
            replay_file=mk.get("replay_file") or "",
            flashback_dir=mk.get("flashback") or "",
            instance=mk.get("instance") or "",
            date=mk.get("date") or "",
            notes=f"Marker @ {mk.get('time_str')} [{mk.get('category')}]: {mk.get('note') or mk.get('title')}",
        )
        plan.setdefault("items", []).append(shot)
        mp_mod.save_plan(plan)
        if hasattr(self, "_mp_refresh_ui"):
            self._mp_refresh_ui()
        self.mk_detail_var.set(f"Added marker '{mk.get('title')}' to Master Plan '{plan.get('name', 'Active Plan')}'!")

    def _mk_export(self) -> None:
        import csv
        from . import fbpanel as _fbp
        items = self._mk_filtered()
        if not items:
            messagebox.showinfo(APP_NAME, "No visible markers to export.")
            return
        out = filedialog.asksaveasfilename(
            title="Export Timeline Markers",
            defaultextension=".md",
            initialfile="Timeline Markers Index.md",
            filetypes=[("Markdown Index", "*.md"), ("CSV Spreadsheet", "*.csv")],
        )
        if not out:
            return
        try:
            if out.lower().endswith(".csv"):
                with open(out, "w", encoding="utf-8-sig", newline="") as fh:
                    w = csv.writer(fh)
                    w.writerow(["Date", "Recording", "Instance", "Time", "Tick", "Category", "What Happened", "Notes", "Source"])
                    for mk in items:
                        w.writerow([
                            mk.get("date", ""), mk.get("replay_name", ""), mk.get("instance", ""),
                            mk.get("time_str", ""), mk.get("tick", 0), mk.get("category", ""),
                            mk.get("title", ""), mk.get("note", ""), mk.get("source", ""),
                        ])
            else:
                _fbp.export_markers_markdown(items, out)
            self.mk_detail_var.set(f"Exported {len(items)} marker(s) to {out}")
            self.log(f"Exported Timeline Markers: {out}\n")
        except OSError as exc:
            messagebox.showerror(APP_NAME, str(exc))

    def _mk_import_server_events(self) -> None:
        from . import fbpanel as _fbp
        try:
            res = _fbp.import_server_events_as_markers(data=getattr(self, "data", None))
            added = int(res.get("added") or 0)
            recs = int(res.get("recordings") or 0)
            self._mk_refresh()
            if added > 0:
                self.mk_detail_var.set(f"Imported {added} server event(s) as timeline markers across {recs} recording(s)!")
                self.log(f"Imported {added} server event(s) as timeline markers across {recs} recording(s).\n")
            else:
                self.mk_detail_var.set(
                    "No new server events to import (load your server world at the top first if you haven't yet, "
                    "or all deaths/advancements are already pinned as markers)."
                )
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Could not import server events:\n{exc}")

    # ------------------------------------------------------------------ Auto-Backup & Restore Dialog
    def _bg_auto_backup(self) -> None:
        def _worker():
            try:
                from . import backup as _bk
                res = _bk.auto_backup_if_needed("startup")
                if not res.get("skipped") and res.get("path"):
                    sz_kb = max(1, int(round(res.get("size_bytes", 0) / 1024)))
                    msg = (
                        f"Auto-backup saved: {os.path.basename(res['path'])} "
                        f"({sz_kb} KB · {res.get('editor_states', 0)} edits, {res.get('total_keyframes', 0)} keyframes)\n"
                    )
                    self.after(0, lambda m=msg: self.log(m))
            except Exception:
                pass
        threading.Thread(target=_worker, daemon=True).start()

    def _show_backups_dialog(self) -> None:
        from . import backup as _bk
        win = tk.Toplevel(self)
        win.title("MCSM Project Backups & 1-Click Restore")
        win.geometry("860x520")
        win.transient(self.winfo_toplevel())

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(2, weight=1)

        cfg = _bk.load_backup_config()
        bdir = _bk.default_backup_dir()

        hdr = ttk.Frame(frm)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(hdr, text="Snapshot Folder:", font=("Segoe UI", 9, "bold")).pack(side="left")
        dir_var = tk.StringVar(value=bdir)
        ttk.Label(hdr, textvariable=dir_var, foreground="gray").pack(side="left", padx=(6, 10))
        auto_var = tk.BooleanVar(value=bool(cfg.get("auto_enabled", True)))

        def _toggle_auto():
            c = _bk.load_backup_config()
            c["auto_enabled"] = bool(auto_var.get())
            _bk.save_backup_config(c)

        ttk.Checkbutton(
            hdr, text="Auto-backup on launch & plan saves", variable=auto_var, command=_toggle_auto
        ).pack(side="right")

        ttk.Label(
            frm,
            text="Protects all Flashback camera keyframes (editor_states), MCSM sidecars (music/lyrics/captions/markers), Master Plans, Montages & YouTube verdicts.",
            foreground="gray",
        ).grid(row=1, column=0, sticky="w", pady=(0, 6))

        wrap = ttk.Frame(frm)
        wrap.grid(row=2, column=0, sticky="nsew")
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        cols = ("created", "reason", "edits", "kf", "sidecars", "plans", "size")
        tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, h, w in (
            ("created", "Created", 150),
            ("reason", "Reason", 135),
            ("edits", "Edits", 65),
            ("kf", "Keyframes", 85),
            ("sidecars", "Sidecars", 75),
            ("plans", "Plans/Mon", 85),
            ("size", "Size", 80),
        ):
            tree.heading(col, text=h)
            tree.column(col, width=w, stretch=(col in ("created", "reason")), anchor="w")
        tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=sb.set)

        by_iid: dict[str, dict] = {}
        status_var = tk.StringVar(value="")

        def _refresh():
            tree.delete(*tree.get_children())
            by_iid.clear()
            rows = _bk.list_backups()
            for i, b in enumerate(rows):
                iid = f"bk_{i}"
                by_iid[iid] = b
                sz_kb = max(1, int(round(b["size_bytes"] / 1024)))
                sz_s = f"{sz_kb / 1024:.2f} MB" if sz_kb >= 1024 else f"{sz_kb} KB"
                tree.insert("", "end", iid=iid, values=(
                    b["created"],
                    b["reason"] or "backup",
                    str(b["editor_states"]),
                    str(b["total_keyframes"]),
                    str(b["sidecars"]),
                    f"{b['master_plans']}/{b['montages']}",
                    sz_s,
                ))
            status_var.set(f"{len(rows)} snapshot(s) in {bdir}")

        opts = ttk.Frame(frm)
        opts.grid(row=3, column=0, sticky="ew", pady=(8, 4))
        ttk.Label(opts, text="Restore categories:").pack(side="left", padx=(0, 8))
        r_ed = tk.BooleanVar(value=True)
        r_sc = tk.BooleanVar(value=True)
        r_pl = tk.BooleanVar(value=True)
        r_cf = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Camera Keyframes (editor_states)", variable=r_ed).pack(side="left", padx=(0, 8))
        ttk.Checkbutton(opts, text="Sidecars & Markers", variable=r_sc).pack(side="left", padx=(0, 8))
        ttk.Checkbutton(opts, text="Master Plans & Montages", variable=r_pl).pack(side="left", padx=(0, 8))
        ttk.Checkbutton(opts, text="Music Verdicts & Prefs", variable=r_cf).pack(side="left")

        bot = ttk.Frame(frm)
        bot.grid(row=4, column=0, sticky="ew", pady=(6, 0))

        def _backup_now():
            try:
                res = _bk.create_backup(reason="manual", skip_if_unchanged=False)
                _refresh()
                sz_kb = max(1, int(round(res["size_bytes"] / 1024)))
                status_var.set(
                    f"Saved {res['filename']} ({sz_kb} KB · {res['file_count']} files · {res['total_keyframes']} keyframes)!"
                )
            except Exception as exc:
                messagebox.showerror(APP_NAME, f"Backup failed:\n{exc}", parent=win)

        def _restore_sel():
            sel = tree.selection()
            if not sel or sel[0] not in by_iid:
                messagebox.showinfo(APP_NAME, "Select a backup snapshot first.", parent=win)
                return
            bk_item = by_iid[sel[0]]
            if not messagebox.askyesno(
                APP_NAME,
                f"Restore selected categories from:\n{bk_item['filename']} ({bk_item['created']})?\n\n"
                "MCSM will automatically save a safety backup of your current files first so nothing can be lost.",
                parent=win,
            ):
                return
            try:
                res = _bk.restore_backup(
                    bk_item["path"],
                    restore_editor_states=bool(r_ed.get()),
                    restore_sidecars=bool(r_sc.get()),
                    restore_plans=bool(r_pl.get()),
                    restore_app_configs=bool(r_cf.get()),
                )
                _refresh()
                if hasattr(self, "_mp_refresh_list"):
                    self._mp_refresh_list()
                if hasattr(self, "_mk_refresh"):
                    self._mk_refresh()
                status_var.set(f"Restored {res['restored']} file(s) (safety backup saved first)!")
                messagebox.showinfo(
                    APP_NAME,
                    f"Restored {res['restored']} file(s) cleanly!\n\n"
                    f"Pre-restore safety backup: {os.path.basename(res.get('safety_backup') or 'saved')}",
                    parent=win,
                )
            except Exception as exc:
                messagebox.showerror(APP_NAME, f"Restore failed:\n{exc}", parent=win)

        def _open_dir():
            os.makedirs(bdir, exist_ok=True)
            open_path(bdir)

        ttk.Button(bot, text="💾 Backup Now", command=_backup_now).pack(side="left", padx=(0, 6))
        ttk.Button(bot, text="♻ Restore Selected…", command=_restore_sel).pack(side="left", padx=(0, 6))
        ttk.Button(bot, text="Open Backup Folder", command=_open_dir).pack(side="left", padx=(0, 10))
        ttk.Label(bot, textvariable=status_var, foreground="gray").pack(side="left", fill="x", expand=True)
        ttk.Button(bot, text="Close", command=win.destroy).pack(side="right")

        self._style_toplevel(win)
        _refresh()

    # ------------------------------------------------------------------ Master Plan Pre-Flight & YouTube Dialog
    def _mp_preflight_youtube_dialog(self) -> None:
        from . import masterplan as mp_mod, fbpanel as _fbp
        plan = getattr(self, "mp_current", None)
        if not isinstance(plan, dict):
            messagebox.showinfo(APP_NAME, "Open or create a Master Plan first.")
            return

        win = tk.Toplevel(self)
        win.title(f"Pre-Flight Check & YouTube Export — {plan.get('name') or 'Master Plan'}")
        win.geometry("960x640")
        win.transient(self.winfo_toplevel())

        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=10, pady=10)

        # ---- Tab 1: Pre-Flight Check ----
        pf_tab = ttk.Frame(nb, padding=10)
        nb.add(pf_tab, text="✅ Pre-Flight Check")
        pf_tab.columnconfigure(0, weight=1)
        pf_tab.rowconfigure(1, weight=1)

        pf_top = ttk.Frame(pf_tab)
        pf_top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        pf_summary = tk.StringVar(value="Running Pre-Flight Check…")
        ttk.Label(pf_top, textvariable=pf_summary, font=("Segoe UI", 10, "bold")).pack(side="left")
        pf_loud_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(pf_top, text="Check audio loudness jumps (slower)", variable=pf_loud_var).pack(side="right", padx=(8, 0))

        pf_wrap = ttk.Frame(pf_tab)
        pf_wrap.grid(row=1, column=0, sticky="nsew")
        pf_wrap.columnconfigure(0, weight=1)
        pf_wrap.rowconfigure(0, weight=1)
        pf_tree = ttk.Treeview(pf_wrap, columns=("sev", "shot", "detail"), show="headings")
        pf_tree.heading("sev", text="Status")
        pf_tree.heading("shot", text="Shot")
        pf_tree.heading("detail", text="Check Details")
        pf_tree.column("sev", width=105, stretch=False)
        pf_tree.column("shot", width=260, stretch=False)
        pf_tree.column("detail", width=520, stretch=True)
        pf_tree.grid(row=0, column=0, sticky="nsew")
        pf_sb = ttk.Scrollbar(pf_wrap, orient="vertical", command=pf_tree.yview)
        pf_sb.grid(row=0, column=1, sticky="ns")
        pf_tree.configure(yscrollcommand=pf_sb.set)

        dark = bool(getattr(self, "dark_mode", False))
        pf_tree.tag_configure("err", foreground="#ff7b7b" if dark else "#b91c1c")
        pf_tree.tag_configure("warn", foreground="#fbbf24" if dark else "#b45309")
        pf_tree.tag_configure("ok", foreground="#4ade80" if dark else "#15803d")

        panels_cache = _fbp.list_panels(data=getattr(self, "data", None))

        def _run_preflight():
            pf_summary.set("Checking exports, resolutions, FPS & YouTube verdicts…")
            pf_tree.delete(*pf_tree.get_children())
            win.update_idletasks()
            res = mp_mod.preflight_check(
                plan,
                panels=panels_cache,
                probe_clips=True,
                probe_loudness=bool(pf_loud_var.get()),
            )
            pf_summary.set(res["summary"])
            for e in res["errors"]:
                pf_tree.insert("", "end", values=("🚫 BLOCKER", f"#{e['order']:02d} {e['title']}", e["message"]), tags=("err",))
            for w in res["warnings"]:
                pf_tree.insert("", "end", values=("⚠ Warning", f"#{w['order']:02d} {w['title']}", w["message"]), tags=("warn",))
            for inf in res["info"]:
                pf_tree.insert("", "end", values=("ℹ Info", inf["title"], inf["message"]), tags=("ok",))
            for pr in res["clip_probes"]:
                if pr["exists"]:
                    spec = f"{pr['width']}x{pr['height']} @ {pr['fps']:.0f}fps · {pr['duration']:.1f}s · {pr['size_mb']:.1f} MB"
                    if pr["mean_volume_db"] is not None:
                        spec += f" · {pr['mean_volume_db']:.1f} dB"
                    pf_tree.insert("", "end", values=("✅ Exported", f"#{pr['order']:02d} {pr['title']}", spec), tags=("ok",))

        ttk.Button(pf_top, text="Re-run Check", command=_run_preflight).pack(side="right")

        # ---- Tab 2: YouTube Chapters & Music Credits ----
        yt_tab = ttk.Frame(nb, padding=10)
        nb.add(yt_tab, text="📺 YouTube Chapters & Credits")
        yt_tab.columnconfigure(0, weight=1)
        yt_tab.rowconfigure(1, weight=1)

        yt_top = ttk.Frame(yt_tab)
        yt_top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(yt_top, text="Chapter detail:").pack(side="left")
        yt_mode_var = tk.StringVar(value="acts_and_shots")
        yt_mode_cb = ttk.Combobox(
            yt_top, textvariable=yt_mode_var, state="readonly", width=16,
            values=("acts_and_shots", "acts", "shots"),
        )
        yt_mode_cb.pack(side="left", padx=(6, 12))
        yt_mk_var = tk.BooleanVar(value=True)
        yt_cr_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(yt_top, text="Include MCSM Markers", variable=yt_mk_var).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(yt_top, text="Include Music Credits", variable=yt_cr_var).pack(side="left", padx=(0, 10))
        yt_info_var = tk.StringVar(value="")
        ttk.Label(yt_top, textvariable=yt_info_var, foreground="gray").pack(side="right")

        yt_txt = tk.Text(yt_tab, wrap="word", font=("Consolas", 10))
        yt_txt.grid(row=1, column=0, sticky="nsew")
        yt_sb = ttk.Scrollbar(yt_tab, orient="vertical", command=yt_txt.yview)
        yt_sb.grid(row=1, column=1, sticky="ns")
        yt_txt.configure(yscrollcommand=yt_sb.set)

        all_markers = _fbp.scan_all_markers(include_native=False)

        def _refresh_yt(*_a):
            out = mp_mod.generate_youtube_description(
                plan,
                panels=panels_cache,
                markers=all_markers,
                mode=yt_mode_var.get(),
                include_markers=bool(yt_mk_var.get()),
                include_music_credits=bool(yt_cr_var.get()),
            )
            yt_txt.delete("1.0", "end")
            yt_txt.insert("1.0", out["text"])
            yt_info_var.set(f"{out['chapter_count']} chapter(s) · {out['song_count']} song credit(s)")

        yt_mode_cb.bind("<<ComboboxSelected>>", _refresh_yt)
        yt_mk_var.trace_add("write", _refresh_yt)
        yt_cr_var.trace_add("write", _refresh_yt)

        yt_bot = ttk.Frame(yt_tab)
        yt_bot.grid(row=2, column=0, sticky="ew", pady=(8, 0))

        def _copy_yt():
            content = yt_txt.get("1.0", "end").strip()
            win.clipboard_clear()
            win.clipboard_append(content)
            yt_info_var.set("Copied YouTube Chapters & Credits to clipboard!")

        def _save_yt():
            out_p = filedialog.asksaveasfilename(
                title="Save YouTube Description",
                initialfile=f"{plan.get('id') or 'movie'} - YouTube Chapters & Credits.txt",
                defaultextension=".txt",
                filetypes=[("Text File", "*.txt"), ("Markdown", "*.md")],
                parent=win,
            )
            if not out_p:
                return
            with open(out_p, "w", encoding="utf-8") as fh:
                fh.write(yt_txt.get("1.0", "end").strip() + "\n")
            yt_info_var.set(f"Saved -> {os.path.basename(out_p)}")

        ttk.Button(yt_bot, text="📋 Copy to Clipboard", command=_copy_yt).pack(side="left", padx=(0, 6))
        ttk.Button(yt_bot, text="💾 Save .txt…", command=_save_yt).pack(side="left", padx=(0, 6))
        ttk.Button(yt_bot, text="Close", command=win.destroy).pack(side="right")

        self._style_toplevel(win)
        _run_preflight()
        _refresh_yt()


def main() -> int:
    if sys.platform.startswith("win"):
        try:  # crisp text on high-DPI screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    root = tk.Tk()
    try:
        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        elif "clam" in style.theme_names():
            style.theme_use("clam")
    except tk.TclError:
        pass
    icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
    if os.path.isfile(icon):
        try:
            root.iconphoto(True, tk.PhotoImage(file=icon))
        except tk.TclError:
            pass
    app = App(root)

    def on_close():
        app._live_stop()  # stop the live map server and remove temp files
        app._history_stop()
        app.server_stack.close()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.bind("<<mcsm-quit>>", lambda _e: on_close())         # the updater closes the app to install
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):  # "Open with…" / drag onto the icon
        app.server_var.set(sys.argv[1])
        app.after(200, app._load)
    else:
        app.after(300, app._reopen_last)                 # the last server, as it was
    app.after(1500, app._backup_edits)                   # versions of your Flashback edits, quietly
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
