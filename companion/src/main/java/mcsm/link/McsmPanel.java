package mcsm.link;

import java.util.List;
import java.util.Locale;

/**
 * Native ImGui window drawn directly inside Flashback's editor UI.
 *
 * <p>Fail-safe: any unexpected error disables the panel cleanly instead of crashing Flashback.
 * Provides three focused tabs:
 * <ol>
 *   <li><b>Captions (In-World)</b>: place, inspect and animate real 3D world-anchored TextDisplays live.</li>
 *   <li><b>Events &amp; Moments</b>: browse server history for the open replay and click to jump.</li>
 *   <li><b>Music &amp; Beats</b>: export-time synced music playback (un-warped during timelapses) + clickable beats.</li>
 * </ol>
 */
public final class McsmPanel {
    private static boolean disabled = false;
    private static boolean panelOpen = true;
    private static int selectedCaptionIdx = -1;
    private static String selectedCaptionId = "";
    private static String selectedSongId = "";

    private static String eventFilter = "markers"; // markers, moments, all, death, advancement, chat, join
    private static Object searchImStr = null;
    private static Object captionTextImStr = null;
    private static String captionTextSyncedId = "";
    private static String captionTextSyncedVal = "";

    // Caption group UI state
    private static String activeGroupFilter = ""; // "" = All, "__ungrouped__" = Ungrouped, else group name
    private static boolean showNewGroupBar = false;
    private static Object newGroupImStr = null;
    private static final java.util.Set<String> collapsedGroups = new java.util.HashSet<>();
    private static final String[] QUICK_GROUPS = {"Intro", "Meeting", "Fighting", "Outro"};

    private static boolean showBeatsOptional = false;
    private static boolean showLyricsOptional = false;
    private static boolean showMusicLibrary = false;
    private static Object libSearchImStr = null;
    private static String libVibeMode = "auto";          // "auto", "all", or epic/hype/emotional/adventure/tense/chill/chaotic
    private static String libCategory = "All";
    private static boolean showHideCats = false;
    private static String libYtFilter = "hide_blocked";  // "hide_blocked", "safe_only", "safe_claimed", "all"
    private static boolean libFavOnly = false;
    private static boolean libInstOnly = false;
    private static boolean libUnusedOnly = false;
    private static String libSortMode = "match";         // "match", "title", "vibe", "youtube", "bpm", "length", "category"
    private static boolean libSortAsc = false;
    private static int libPage = 0;
    private static final int LIB_PAGE_SIZE = 80;
    private static String libCacheKey = "";
    private static List<MusicLibrary.Track> libFiltered = java.util.Collections.emptyList();
    private static boolean reattachSameTrack = true;
    private static boolean showNowPlayingOpts = false;
    private static boolean showNowPlayingAdvanced = false;
    private static boolean showUncommonGuide = false;

    // Export Helper tab state
    private static Object exportNameImStr = null;
    private static String exportSyncedReplayUuid = "";
    private static int exportClipNumber = 1;
    private static boolean exportAllowOverwrite = false;
    private static boolean showExportAdvanced = false;
    private static boolean showExportFolderClips = true;
    private static boolean showSeqList = false;
    private static volatile String exportStatusMsg = "";
    private static volatile boolean exportStatusIsError = false;
    private static java.nio.file.Path pendingExportPath = null;
    private static boolean pendingExportMarkSidecar = true;
    private static boolean sawExportRunning = false;
    private static java.util.List<String> pendingMutedAudioTracks = java.util.Collections.emptyList();
    private static java.util.List<AudioProcessor.RealTimeTrack> pendingRealTimeTracks = java.util.Collections.emptyList();
    private static float pendingTimelapseGameVol = 0.0f;
    private static volatile boolean postExportMuxing = false;
    private static final java.util.concurrent.ExecutorService POST_MUX_EXECUTOR =
            java.util.concurrent.Executors.newSingleThreadExecutor(r -> {
                Thread t = new Thread(r, "mcsm-postmux");
                t.setDaemon(true);
                return t;
            });

    // Multi-Timelapse Studio state (allows multiple independent timelapses in one video!)
    private static boolean showTimelapseStudio = false;
    private static int tlStartTick = -1;
    private static int tlEndTick = -1;
    private static double tlTargetSec = 15.0;
    private static int editingTlTrackIdx = -1;
    private static int editingTlStartTick = -1;
    private static int editingTlEndTick = -1;
    private static double editingTlOutputSec = 15.0;
    private static Object editingTlLenImStr = null;
    private static double tlSoftRampSec = 1.5;
    private static boolean tlSoftStart = true;
    private static boolean tlSoftEnd = true;
    private static Object tlTargetImStr = null;
    private static String tlStatusMsg = "";
    private static boolean tlStatusIsError = false;
    private static boolean live1xPreviewOn = false;
    private static java.util.List<String> live1xMutedTracks = java.util.Collections.emptyList();
    private static java.util.Map<String, Double> live1xSongStartVidSec = new java.util.LinkedHashMap<>();
    private static String live1xReplayUuid = "";
    private static int live1xLastModCount = Integer.MIN_VALUE;
    private static String auto1xHandledUuid = "";
    private static String preloadedWavsUuid = "";
    private static long lastBgTickNanos = 0L;

    // True MCSM Cut List state (zero extra Flashback tracks; X = Cut Start, C = Cut End)
    private static boolean showCutStudio = false;
    private static int cutInTick = -1;
    private static int cutOutTick = -1;
    private static String editingCutId = "";
    private static String cutStatusMsg = "";
    private static boolean cutStatusIsError = false;

    // 3D Player Path Tracing & In-Game Smart Area Timelapse state
    private static boolean showPathTraceOpts = false;
    private static boolean areaSet = false;
    private static double areaCx = 0.0, areaCy = 70.0, areaCz = 0.0;
    private static double areaRadius = 55.0;
    private static double areaSpeed = 15.0;
    private static double areaMinGapSec = 10.0;
    private static String areaPlayerFilter = "Any";
    private static String areaAutoAppliedUuid = "";
    private static Object npTitleImStr = null;
    private static Object npArtistImStr = null;
    private static Object npHeaderImStr = null;
    private static String npSyncedReplay = "";
    private static boolean onlyBars = false;
    private static Object lyricSearchImStr = null;
    private static String lyricSearchSyncedSongId = "";
    private static volatile boolean lyricSearching = false;
    private static volatile String lyricStatusMsg = "";
    private static volatile java.util.List<LyricsService.Candidate> lyricCandidates = java.util.Collections.emptyList();
    private static final java.util.Set<String> autoLyricAttemptedIds = java.util.Collections.newSetFromMap(new java.util.concurrent.ConcurrentHashMap<>());
    private static String lyricPlaceMode = "camera_path"; // "camera_path" or "spot"
    private static String lyricStylePreset = "Clean";     // Clean, Outline, Gold 3D, Sunset, Glitch
    private static float lyricDistBlocks = 10.0f;
    private static float lyricSize = 1.8f;
    private static final String[] LYRIC_STYLES = {"Clean", "Outline", "Gold 3D", "Sunset", "Glitch"};
    private static String lyricKfType = "camera"; // "all", "camera", "fov", "camera_shake", "speed", "freeze", "time_of_day"
    private static boolean showLyricKfBar = true;
    private static boolean allowEditOriginal = false;
    private static String lastGuardUuid = "";
    private static volatile String timelineAudioMsg = "";
    private static volatile boolean audioRendering = false;
    private static String pendingAutoApplySongId = "";
    private static long pendingAutoApplyAtMs = 0L;
    private static String camKeyToast = "";
    private static long camKeyToastUntilMs = 0L;

    // Timeline Markers state (synced live to Flashback's timeline ruler + organized in MCSM Desktop!)
    private static boolean showQuickMarkerBar = false;
    private static boolean showDayHudOpts = false;
    private static boolean showReplaySwitcher = false;
    private static Object dayPrefixImStr = null;
    private static int quickMarkerTick = -1;
    private static Object quickMarkerTitleImStr = null;
    private static Object quickMarkerNoteImStr = null;
    private static String quickMarkerCat = "Highlight";
    private static String markerCatFilter = "All";
    private static String editingMarkerId = "";
    private static Object editMarkerTitleImStr = null;
    private static Object editMarkerNoteImStr = null;
    private static String editMarkerCat = "Highlight";

    // Active Flashback native keyframe creation popup (for Orbit, Track Entity, Shake, FOV, Speed, Timelapse, Time of Day, Freeze)
    private static Object activeKfPopup = null;
    private static String activeKfLabel = "";
    private static String activeKfTypeSimple = "";
    private static int activeKfTick = 0;

    private record KfShortcut(String keyLabel, int glfwKey, String label, String typeSimpleName, String desc) {}
    private static final KfShortcut[] KF_SHORTCUTS = {
            new KfShortcut("K", 75, "Camera", "CameraKeyframeType", "Drop Camera keyframe here"),
            new KfShortcut("R", 82, "Camera Orbit", "CameraOrbitKeyframeType", "Add Camera Orbit keyframe"),
            new KfShortcut("E", 69, "Track Entity", "TrackEntityKeyframeType", "Add Track Entity keyframe"),
            new KfShortcut("H", 72, "Camera Shake", "CameraShakeKeyframeType", "Add Camera Shake keyframe"),
            new KfShortcut("V", 86, "FOV", "FOVKeyframeType", "Add FOV keyframe"),
            new KfShortcut("G", 71, "Speed", "SpeedKeyframeType", "Add Speed keyframe"),
            new KfShortcut("L", 76, "Timelapse", "TimelapseKeyframeType", "Add Timelapse keyframe"),
            new KfShortcut("T", 84, "Time of day", "TimeOfDayKeyframeType", "Add Time of Day keyframe"),
            new KfShortcut("F", 70, "Freeze", "FreezeKeyframeType", "Add Freeze keyframe"),
    };
    private static final java.util.concurrent.ExecutorService AUDIO_WORKER =
            java.util.concurrent.Executors.newSingleThreadExecutor(r -> {
                Thread t = new Thread(r, "mcsm-audio-dsp");
                t.setDaemon(true);
                return t;
            });

    private static final String[] ANIMS_ROW1 = {"none", "fade", "pop", "rise", "drop"};
    private static final String[] ANIMS_ROW2 = {"slide-left", "slide-right", "slam", "bounce", "flip"};
    private static final String[] ANIMS_ROW3 = {"spin-in", "zoom", "typewriter", "words", "letters-fade", "glitch-in"};
    private static final String[] IDLES = {"none", "float", "pulse", "sway", "shake", "rainbow"};
    private static final String[] EXITS_ROW1 = {"none", "fade", "shrink", "drop", "rise"};
    private static final String[] EXITS_ROW2 = {"slide-left", "slide-right", "flip-out", "glitch-out"};

    private McsmPanel() {}

    public static void renderMenuSafely() {
        if (disabled) return;
        try {
            if (!ImGuiBridge.ensureInit()) return;
            if (ImGuiBridge.beginMenu("MCSM")) {
                if (ImGuiBridge.menuItem(panelOpen ? "Hide MCSM Panel" : "Show MCSM Panel")) {
                    panelOpen = !panelOpen;
                }
                if (FlashbackBridge.isReplayOpen()) {
                    ImGuiBridge.separator();
                    if (ImGuiBridge.beginMenu("+ Add Keyframe")) {
                        for (KfShortcut s : KF_SHORTCUTS) {
                            if (ImGuiBridge.menuItem(s.label + "  (" + s.keyLabel + ")")) {
                                triggerKeyframeShortcut(s);
                            }
                        }
                        ImGuiBridge.endMenu();
                    }
                    if (ImGuiBridge.menuItem("+ Place In-World Caption Where Looking")) {
                        SidecarData.CaptionItem c = WorldCaptionManager.placeCaptionAtLookTarget("New caption", true);
                        selectedCaptionId = c.id;
                        panelOpen = true;
                    }
                    if (ImGuiBridge.menuItem(WorldCaptionManager.isShowCaptions() ? "Hide In-World Captions" : "Show In-World Captions")) {
                        WorldCaptionManager.setShowCaptions(!WorldCaptionManager.isShowCaptions());
                    }
                    if (ImGuiBridge.menuItem(MusicPlayer.isEnabled() ? "Mute MCSM Music" : "Unmute MCSM Music")) {
                        MusicPlayer.setEnabled(!MusicPlayer.isEnabled());
                    }
                    ImGuiBridge.separator();
                    if (ImGuiBridge.menuItem("Reload Sidecar JSON")) {
                        WorldCaptionManager.forceReload();
                    }
                }
                ImGuiBridge.endMenu();
            }
        } catch (Throwable t) {
            System.err.println("[mcsm-link] Menu hook disabled after error: " + t);
            disabled = true;
        }
    }

    /**
     * Runs every rendered world frame from {@code GameRendererMixin} (and as a fallback from
     * {@link #renderSafely()}) WITHOUT touching ImGui, so 1x Preview music, background WAV preloading,
     * Jukebox Play/Pause sync, and Live Chunk Pre-Warm keep working smoothly even in <b>F1 (Hide UI) mode</b>!
     */
    public static void tickBackgroundServices() {
        try {
            long now = System.nanoTime();
            if (now - lastBgTickNanos < 4_000_000L) return;
            lastBgTickNanos = now;

            if (!FlashbackBridge.isReplayOpen()) {
                stopLive1xPreview();
                MusicPlayer.stopAndUnload();
                auto1xHandledUuid = "";
                preloadedWavsUuid = "";
                cutInTick = -1;
                cutOutTick = -1;
                areaAutoAppliedUuid = "";
                ReplayPathScanner.clear();
                PlayerPathOverlay.setAreaRing(false, 0, 70, 0, 55);
                autoFollowGroup = false;
                proxCachedUuid = "";
                ExportCutWarmup.tickLiveChunkPrewarm(false);
                ReplaySoundSync.tick(false);
                return;
            }
            WorldCaptionManager.ensureReplayLoaded();
            WorldCaptionManager.flushIfNeeded();

            SidecarData.PanelDoc doc = WorldCaptionManager.getDoc();
            String curUid = FlashbackBridge.currentReplayUuid();
            if (curUid == null) curUid = "";
            if (live1xPreviewOn && !curUid.equals(live1xReplayUuid)) {
                stopLive1xPreview();
                cutInTick = -1;
                cutOutTick = -1;
            }

            // Smart Multi-Segment Export state machine + Live Auto-Skip over enabled Cuts (works in F1 mode!)
            CutManager.pollSmartExport();
            CutManager.tickLiveAutoSkip(doc);
            if (autoFollowGroup && !FlashbackBridge.isExporting() && !CutManager.isSmartExportActive()) {
                tickAutoFollowGroupCamera();
            }

            // Live editor Chunk Pre-Warm + Minecraft Jukebox Play/Pause/Scrub Sync
            ExportHelper.Config liveCfg = ExportHelper.loadConfig();
            ExportCutWarmup.tickLiveChunkPrewarm(liveCfg.prewarm_chunks_live);
            ReplaySoundSync.tick(liveCfg.sync_jukebox);

            boolean exportingNow = FlashbackBridge.isExporting() || CutManager.isSmartExportActive();
            // 1) Immediately pre-decode all songs in this replay into RAM in the background (0ms transition delay!)
            if (!curUid.isEmpty() && !curUid.equals(preloadedWavsUuid)
                    && doc != null && doc.songs != null && !doc.songs.isEmpty()) {
                preloadedWavsUuid = curUid;
                MusicPlayer.warmCacheBackground(collectSongWavs(doc));
            }
            // 2) Auto-enable 1x Preview by default when opening a replay that has timelapses/cuts + songs
            if (!curUid.isEmpty() && !curUid.equals(auto1xHandledUuid) && !exportingNow) {
                auto1xHandledUuid = curUid;
                if (doc != null && doc.songs != null && !doc.songs.isEmpty()
                        && !live1xPreviewOn
                        && (FlashbackBridge.hasTimelapseOrSpeedKeyframes() || CutManager.hasActiveCuts(doc))) {
                    startLive1xPreview(doc);
                    camKeyToast = "Auto-enabled 1x Export Music Preview (timelapses/cuts detected)";
                    camKeyToastUntilMs = System.currentTimeMillis() + 3600L;
                }
            }

            // 3) Auto-apply Desktop Smart Area Timelapse plan on first open (timelapses + overhead camera!)
            if (!curUid.isEmpty() && !curUid.equals(areaAutoAppliedUuid) && !exportingNow
                    && doc != null && doc.pending_area_timelapse != null) {
                areaAutoAppliedUuid = curUid;
                applyPendingAreaTimelapse(doc);
            }

            double tick = FlashbackBridge.partialTick();
            double videoSec = CutManager.cutAdjustedVideoSeconds(doc != null ? doc.cuts : null, tick);
            if (live1xPreviewOn && !exportingNow) {
                tickLive1xPreview(doc, FlashbackBridge.isPaused(), videoSec);
            } else {
                // If Flashback's own timeline has an enabled AUDIO track, mute MCSM's separate player to avoid double audio
                boolean fbHasAudio = FlashbackBridge.hasTimelineAudio();
                MusicPlayer.update(fbHasAudio ? null : doc.music, FlashbackBridge.isPaused(), exportingNow, videoSec);
            }
            pollPendingExportStatus(doc, exportingNow);
        } catch (Throwable ignored) {}
    }

    public static void renderSafely() {
        if (disabled) return;
        try {
            tickBackgroundServices();
            if (!ImGuiBridge.ensureInit()) return;
            if (!FlashbackBridge.isReplayOpen()) {
                return;
            }
            SidecarData.PanelDoc doc = WorldCaptionManager.getDoc();
            double tick = FlashbackBridge.partialTick();
            double videoSec = CutManager.cutAdjustedVideoSeconds(doc != null ? doc.cuts : null, tick);

            // Global True MCSM Undo / Redo hotkeys: Alt+Z (Undo), Alt+Y or Alt+Shift+Z (Redo)
            if (activeKfPopup == null && !ImGuiBridge.wantTextInput()
                    && ImGuiBridge.isAltDown() && !ImGuiBridge.isCtrlDown()) {
                if (ImGuiBridge.isKeyPressed(90 /* GLFW_KEY_Z */)) {
                    if (ImGuiBridge.isShiftDown()) triggerMcsmRedo();
                    else triggerMcsmUndo();
                } else if (ImGuiBridge.isKeyPressed(89 /* GLFW_KEY_Y */)) {
                    triggerMcsmRedo();
                }
            }

            // Global 1-key keyframe hotkeys (works on ALL MC versions 1.21.5–26.2; ignores typing & modifiers)
            if (activeKfPopup == null
                    && !ImGuiBridge.wantTextInput()
                    && !ImGuiBridge.isCtrlDown() && !ImGuiBridge.isAltDown() && !ImGuiBridge.isShiftDown()) {
                if (ImGuiBridge.isKeyPressed(77 /* GLFW_KEY_M */)) {
                    openQuickMarkerAtPlayhead();
                } else if (ImGuiBridge.isKeyPressed(88 /* GLFW_KEY_X */)) {
                    markCutInAtPlayhead();
                } else if (ImGuiBridge.isKeyPressed(67 /* GLFW_KEY_C */)) {
                    markCutOutAtPlayhead(doc);
                } else if (ImGuiBridge.isKeyPressed(91 /* GLFW_KEY_LEFT_BRACKET */)) {
                    jumpToAdjacentMarker(doc, -1);
                } else if (ImGuiBridge.isKeyPressed(93 /* GLFW_KEY_RIGHT_BRACKET */)) {
                    jumpToAdjacentMarker(doc, +1);
                } else {
                    for (KfShortcut s : KF_SHORTCUTS) {
                        if (ImGuiBridge.isKeyPressed(s.glfwKey)) {
                            triggerKeyframeShortcut(s);
                            break;
                        }
                    }
                }
            }

            // Render active Flashback keyframe creation popup (if any) even if main MCSM panel is closed
            renderActiveKeyframePopup();

            if (!panelOpen) return;

            ImGuiBridge.setNextWindowSizeFirstUse(430f, 560f);
            boolean beganWindow = false;
            try {
                boolean openWin = ImGuiBridge.begin("MCSM - Server Master  v" + McsmLink.VERSION + "###mcsm_panel");
                beganWindow = true;
                if (openWin) {
                    drawHeader(doc, tick, videoSec);
                    ImGuiBridge.separator();
                    if (ImGuiBridge.beginTabBar("mcsm_tabs")) {
                        try {
                            if (ImGuiBridge.beginTabItem("In-World Captions")) {
                                try { drawCaptionsTab(doc); } finally { ImGuiBridge.endTabItem(); }
                            }
                            if (ImGuiBridge.beginTabItem("Markers & Events")) {
                                try { drawEventsTab(doc); } finally { ImGuiBridge.endTabItem(); }
                            }
                            if (ImGuiBridge.beginTabItem("Music & Beats")) {
                                try { drawMusicTab(doc, videoSec); } finally { ImGuiBridge.endTabItem(); }
                            }
                            if (ImGuiBridge.beginTabItem("Export")) {
                                try { drawExportTab(doc); } finally { ImGuiBridge.endTabItem(); }
                            }
                            if (ImGuiBridge.beginTabItem("Keys & Guide")) {
                                try { drawGuideTab(); } finally { ImGuiBridge.endTabItem(); }
                            }
                        } finally {
                            ImGuiBridge.endTabBar();
                        }
                    }
                }
            } finally {
                if (beganWindow) ImGuiBridge.end();
            }
        } catch (Throwable t) {
            System.err.println("[mcsm-link] Panel disabled after error: " + t);
            disabled = true;
        }
    }

    private static void drawHeader(SidecarData.PanelDoc doc, double tick, double videoSec) {
        String name = (doc.name != null && !doc.name.isEmpty()) ? doc.name : FlashbackBridge.currentReplayName();
        ImGuiBridge.text("Replay: " + (name.isEmpty() ? "(unnamed)" : name));

        if (WorldCaptionManager.isActiveCopy()) {
            ImGuiBridge.textColored(0.45f, 0.90f, 0.55f, 1.0f, "SAFE COPY  |  Original recording is untouched");
        } else {
            ImGuiBridge.textColored(1.0f, 0.55f, 0.35f, 1.0f, "ORIGINAL REPLAY (READ-ONLY) - make a safe copy in MCSM first");
        }
        String st = doc.status == null ? "" : doc.status.trim();
        String nt = doc.note == null ? "" : doc.note.trim().replace('\n', ' ');
        if (!st.isEmpty() || !nt.isEmpty()) {
            String noteLine = (!st.isEmpty() ? ("[" + st + "] ") : "") + nt;
            if (noteLine.length() > 90) noteLine = noteLine.substring(0, 89) + "...";
            ImGuiBridge.textColored(1.0f, 0.88f, 0.45f, 1.0f, "Note: " + noteLine);
        }

        // Saved playback sequence slot (#01, #02, ...) — synced with Export tab & MCSM Flashback Studio
        if (doc.seq_order > 0) {
            ImGuiBridge.textColored(1.0f, 0.88f, 0.40f, 1.0f,
                    String.format(Locale.ROOT, "Seq: #%02d", doc.seq_order));
        } else {
            ImGuiBridge.textColored(0.65f, 0.70f, 0.78f, 1.0f, "Seq: not set");
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("-##seq_dec")) {
            int nv = Math.max(0, doc.seq_order - 1);
            applyReplaySequenceOrder(doc, nv);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+##seq_inc")) {
            int nv = Math.min(999, doc.seq_order + 1);
            applyReplaySequenceOrder(doc, nv);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Next # ##seq_next")) {
            ExportHelper.invalidateSequenceCache();
            ExportHelper.Config ecfg = ExportHelper.loadConfig();
            int nv = ExportHelper.nextFreeSequenceNumber(FlashbackBridge.flashbackDataDir(), ecfg.active_folder);
            applyReplaySequenceOrder(doc, nv);
        }
        if (doc.seq_order > 0) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Clear##seq_clr")) {
                applyReplaySequenceOrder(doc, 0);
            }
        }
        List<ExportHelper.SequencedReplay> seqItems = ExportHelper.listSequencedReplays(FlashbackBridge.flashbackDataDir());
        ImGuiBridge.sameLine();
        String ordLbl = (showSeqList ? "[Order (" + seqItems.size() + ")]" : "Order (" + seqItems.size() + ")") + "##seq_list_btn";
        if (ImGuiBridge.smallButton(ordLbl)) {
            showSeqList = !showSeqList;
            if (showSeqList) ExportHelper.invalidateSequenceCache();
        }
        if (showSeqList) {
            String curUid = WorldCaptionManager.getActiveReplayUuid();
            if (seqItems.isEmpty()) {
                ImGuiBridge.textColored(0.68f, 0.72f, 0.78f, 1.0f, "  (No clips numbered yet — click 'Next #' on each clip in order!)");
            } else {
                for (ExportHelper.SequencedReplay sr : seqItems) {
                    boolean isThis = curUid != null && curUid.equals(sr.uuid);
                    String cleanNm = sr.name.length() > 46 ? sr.name.substring(0, 45) + "..." : sr.name;
                    String line = String.format(Locale.ROOT, "  #%02d  %s%s",
                            sr.seqOrder, cleanNm, isThis ? "  <-- THIS" : "");
                    if (isThis) {
                        ImGuiBridge.textColored(0.45f, 0.95f, 0.55f, 1.0f, line);
                    } else {
                        ImGuiBridge.textColored(0.84f, 0.88f, 0.94f, 1.0f, line);
                    }
                }
            }
        }

        FlashbackBridge.MinecraftDayInfo dayInfo = FlashbackBridge.currentMinecraftDayInfo();
        String dayInline = "";
        if (dayInfo != null) {
            long shownDay = Math.max(0L, dayInfo.day + (doc.day_counter != null ? doc.day_counter.day_offset : 0));
            dayInline = String.format(Locale.ROOT, "  |  MC Day %d (%02d:%02d %s)",
                    shownDay, dayInfo.hour, dayInfo.minute, dayInfo.phase);
        }
        ImGuiBridge.text(String.format(Locale.ROOT, "Tick %d / %d  |  Video %.2fs%s",
                (int) Math.round(tick), FlashbackBridge.totalTicks(), videoSec, dayInline));
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton(WorldCaptionManager.canUndo() ? ("Undo (" + WorldCaptionManager.undoCount() + ")") : "Undo")) {
            triggerMcsmUndo();
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton(WorldCaptionManager.canRedo() ? ("Redo (" + WorldCaptionManager.redoCount() + ")") : "Redo")) {
            triggerMcsmRedo();
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+ Cam Key (K)")) {
            triggerAddCameraKeyframe();
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+ Marker (M)")) {
            if (showQuickMarkerBar) showQuickMarkerBar = false;
            else openQuickMarkerAtPlayhead();
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("< Mk##hdr_prev_mk")) {
            jumpToAdjacentMarker(doc, -1);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Mk >##hdr_next_mk")) {
            jumpToAdjacentMarker(doc, +1);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Reload")) {
            WorldCaptionManager.forceReload();
            captionTextSyncedId = "";
        }
        ImGuiBridge.sameLine();
        String xMode = christmasChestsMode();
        String xBtnLbl = "Xmas Chests: " + xMode.toUpperCase(Locale.ROOT) + "##hdr_xmas";
        if (ImGuiBridge.smallButton(xBtnLbl)) {
            ExportHelper.Config ecfg = ExportHelper.loadConfig();
            ecfg.christmas_chests = "off".equals(xMode) ? "auto" : ("auto".equals(xMode) ? "on" : "off");
            ExportHelper.saveConfig(ecfg);
            camKeyToast = switch (ecfg.christmas_chests) {
                case "off" -> "Christmas Chests: OFF (normal wood chests)";
                case "on" -> "Christmas Chests: ON (forced holiday chests)";
                default -> "Christmas Chests: AUTO (vanilla Dec 24-26)";
            };
            camKeyToastUntilMs = System.currentTimeMillis() + 2600L;
        }
        // Visual Minecraft Day HUD & Timeline Real-Music Bar toggles
        boolean dayHudOn = doc.day_counter != null && doc.day_counter.enabled;
        if (ImGuiBridge.smallButton((dayHudOn ? "[Day HUD: ON]" : "Day HUD: OFF") + "##hdr_day_hud")) {
            if (doc.day_counter == null) doc.day_counter = new SidecarData.DayCounterConfig();
            WorldCaptionManager.pushUndo("Toggle Minecraft Day HUD");
            doc.day_counter.enabled = !doc.day_counter.enabled;
            if (doc.day_counter.enabled) showDayHudOpts = true;
            WorldCaptionManager.markDirty();
            camKeyToast = doc.day_counter.enabled
                    ? "Minecraft Day HUD ON (visible in preview" + (doc.day_counter.preview_only ? " only)" : " & export!)")
                    : "Minecraft Day HUD OFF";
            camKeyToastUntilMs = System.currentTimeMillis() + 2600L;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton((showDayHudOpts ? "[Day Opts]" : "Day Opts") + "##hdr_day_opts")) {
            showDayHudOpts = !showDayHudOpts;
        }
        ImGuiBridge.sameLine();
        boolean tlBarOn = TimelineMusicOverlay.isEnabled();
        if (ImGuiBridge.smallButton((tlBarOn ? "[TL Music: ON]" : "TL Music: OFF") + "##hdr_tl_mus")) {
            TimelineMusicOverlay.setEnabled(!tlBarOn);
            camKeyToast = TimelineMusicOverlay.isEnabled()
                    ? "Timeline Real-Music Bar ON (shows exact 1.0x song span & drop on timeline)"
                    : "Timeline Real-Music Bar OFF";
            camKeyToastUntilMs = System.currentTimeMillis() + 2600L;
        }
        // Live Chunk Pre-Warm + Jukebox Sync toggles
        ExportHelper.Config hdrCfg = ExportHelper.loadConfig();
        if (ImGuiBridge.smallButton((hdrCfg.prewarm_chunks_live ? "[Pre-Warm Chunks: ON]" : "Pre-Warm Chunks: OFF") + "##hdr_pw_chk")) {
            hdrCfg.prewarm_chunks_live = !hdrCfg.prewarm_chunks_live;
            ExportHelper.saveConfig(hdrCfg);
            ExportCutWarmup.tickLiveChunkPrewarm(hdrCfg.prewarm_chunks_live);
            camKeyToast = hdrCfg.prewarm_chunks_live
                    ? "Live Chunk Pre-Warm ON (instant chunk builds + no fade-in gaps on jumps)"
                    : "Live Chunk Pre-Warm OFF (restored normal Minecraft chunk settings)";
            camKeyToastUntilMs = System.currentTimeMillis() + 2800L;
        }
        ImGuiBridge.tooltip("Keeps nearby chunks blocking-compiled and flushes chunk uploads on scrubs/cuts so world gaps never pop in.");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Warm Now##hdr_warm_now")) {
            ExportCutWarmup.warmChunksNow();
            camKeyToast = "Flushed & pre-warmed pending world chunks around camera!";
            camKeyToastUntilMs = System.currentTimeMillis() + 2200L;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton((hdrCfg.sync_jukebox ? "[Jukebox Sync: ON]" : "Jukebox Sync: OFF") + "##hdr_jb_sync")) {
            hdrCfg.sync_jukebox = !hdrCfg.sync_jukebox;
            ExportHelper.saveConfig(hdrCfg);
            ReplaySoundSync.tick(hdrCfg.sync_jukebox);
            camKeyToast = hdrCfg.sync_jukebox
                    ? "Jukebox & World Sound Sync ON (pauses/resumes discs with Flashback & clears on scrub)"
                    : "Jukebox & World Sound Sync OFF";
            camKeyToastUntilMs = System.currentTimeMillis() + 2800L;
        }
        ImGuiBridge.tooltip("Pauses & resumes Minecraft jukebox discs with Flashback Play/Pause and stops stale discs when scrubbing.");

        // True MCSM Cut List quick controls (X = Cut Start, C = Cut End; zero extra Flashback tracks!)
        int activeCutCount = (doc != null && doc.cuts != null)
                ? (int) doc.cuts.stream().filter(c -> c != null && c.enabled).count() : 0;
        int totalCutCount = (doc != null && doc.cuts != null) ? doc.cuts.size() : 0;
        if (ImGuiBridge.smallButton((cutInTick >= 0 ? ("Cut In: " + fmtTick(cutInTick)) : "Cut In (X)") + "##hdr_cut_in")) {
            markCutInAtPlayhead();
        }
        ImGuiBridge.tooltip("Press X at the start of a boring section to mark Cut Start.");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Cut Out (C)##hdr_cut_out")) {
            markCutOutAtPlayhead(doc);
        }
        ImGuiBridge.tooltip("Press C at the end of the boring section to immediately cut it out (zero extra timeline tracks!).");
        ImGuiBridge.sameLine();
        String cutsBtnLbl = (showCutStudio ? "[Cuts (" + activeCutCount + ")]" : "Cuts (" + activeCutCount + (totalCutCount > activeCutCount ? "/" + totalCutCount : "") + ")") + "##hdr_cuts";
        if (ImGuiBridge.smallButton(cutsBtnLbl)) {
            showCutStudio = !showCutStudio;
        }
        if (activeCutCount > 0) {
            ImGuiBridge.sameLine();
            double remSec = CutManager.totalRemovedSec(doc.cuts, 0, Math.max(1, FlashbackBridge.totalTicks()));
            ImGuiBridge.textColored(1.0f, 0.55f, 0.55f, 1.0f, "-" + fmtSec(remSec));
        }

        // Real-world 3D Player Path Tracing toggle (preview-only; NEVER visible in exported video!)
        ImGuiBridge.sameLine();
        boolean ptOn = PlayerPathOverlay.isEnabled();
        if (ImGuiBridge.smallButton((ptOn ? "[Path Trace: ON]" : "Path Trace: OFF") + "##hdr_pt")) {
            PlayerPathOverlay.setEnabled(!ptOn);
            if (PlayerPathOverlay.isEnabled()) {
                ReplayPathScanner.ensureScannedAsync(FlashbackBridge.currentReplayUuid(), doc != null ? doc.file : "");
            }
            camKeyToast = PlayerPathOverlay.isEnabled()
                    ? "3D Player Path Tracing ON (preview-only — NEVER visible in exported video!)"
                    : "3D Player Path Tracing OFF";
            camKeyToastUntilMs = System.currentTimeMillis() + 2800L;
        }
        ImGuiBridge.tooltip("Shows every player's real-time FUTURE & PAST 3D paths in the world so you know where they're about to go. Preview-only (never exported!).");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton((showPathTraceOpts ? "[Paths]" : "Paths") + "##hdr_pt_opts")) {
            showPathTraceOpts = !showPathTraceOpts;
            if (showPathTraceOpts) {
                ReplayPathScanner.ensureScannedAsync(FlashbackBridge.currentReplayUuid(), doc != null ? doc.file : "");
            }
        }

        // Live Nearby Players, Proximity Windows & Multi-Player Group Framing Camera
        int liveNearbyCnt = countLoadedOtherPlayers();
        ImGuiBridge.sameLine();
        String proxLbl = (showProximityPanel
                ? "[Nearby: " + liveNearbyCnt + " | Group Cam]"
                : "Nearby: " + liveNearbyCnt + " | Group Cam") + "##hdr_prox";
        if (ImGuiBridge.smallButton(proxLbl)) {
            showProximityPanel = !showProximityPanel;
            if (showProximityPanel) {
                ReplayPathScanner.ensureScannedAsync(FlashbackBridge.currentReplayUuid(), doc != null ? doc.file : "");
            }
        }
        ImGuiBridge.tooltip("See who is ACTUALLY spawned nearby (not just Tab List), jump to when players meet, and frame multiple players at once!");

        drawReplaySwitcherRow();
        if (showProximityPanel) {
            drawProximityAndGroupPanel(doc);
        }
        if (showPathTraceOpts) {
            drawPathTraceOptions(doc);
        }
        if (showCutStudio) {
            drawCutStudio(doc);
        }
        if (showDayHudOpts) {
            drawDayHudOptions(doc);
        }
        if (showQuickMarkerBar) {
            drawQuickMarkerBar(doc);
        }
        if (!camKeyToast.isEmpty() && System.currentTimeMillis() < camKeyToastUntilMs) {
            ImGuiBridge.textColored(0.45f, 0.95f, 0.55f, 1.0f, camKeyToast);
        }
        if (WorldCaptionManager.isDirty()) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Save")) {
                WorldCaptionManager.saveNow();
            }
        }
        String err = WorldCaptionManager.getLastSaveError();
        if (err != null && !err.isEmpty()) {
            ImGuiBridge.textColored(1.0f, 0.4f, 0.4f, 1.0f, "Save error: " + err);
        }
        ImGuiBridge.textColored(0.62f, 0.68f, 0.75f, 1.0f, FlashbackBridge.capabilitiesSummary());
    }

    private static boolean isEditLocked() {
        String uid = WorldCaptionManager.getActiveReplayUuid();
        if (uid != null && !uid.equals(lastGuardUuid)) {
            lastGuardUuid = uid;
            allowEditOriginal = false; // always re-lock when switching replays
        }
        return !WorldCaptionManager.isActiveCopy() && !allowEditOriginal;
    }

    private static boolean drawReadOnlyGuard() {
        if (!isEditLocked()) return false;
        ImGuiBridge.textColored(1.0f, 0.65f, 0.30f, 1.0f, "Editing locked on Original Replay!");
        ImGuiBridge.textWrapped("To protect your original files, open MCSM -> Videos tab -> select this replay -> click 'Make safe copy', then open that copy in Flashback.");
        ImGuiBridge.separator();
        if (ImGuiBridge.checkbox("Unlock editing on this original anyway (not recommended)", allowEditOriginal)) {
            allowEditOriginal = !allowEditOriginal;
        }
        return true;
    }

    // --- Tab 1: In-World Captions --------------------------------------------------------------------
    private static void drawCaptionsTab(SidecarData.PanelDoc doc) {
        if (drawReadOnlyGuard()) return;
        String defaultGrp = (!activeGroupFilter.isEmpty() && !"__ungrouped__".equals(activeGroupFilter))
                ? activeGroupFilter : "";
        if (ImGuiBridge.button("+ Place where I'm looking")) {
            SidecarData.CaptionItem c = WorldCaptionManager.placeCaptionAtLookTarget("New caption", true, defaultGrp);
            selectedCaptionId = c.id;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.button("+ In front of camera")) {
            SidecarData.CaptionItem c = WorldCaptionManager.placeCaptionAtLookTarget("New caption", false, defaultGrp);
            selectedCaptionId = c.id;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.button("+ On-screen (2D)")) {
            SidecarData.CaptionItem c = WorldCaptionManager.placeOnScreenCaption("New text", defaultGrp);
            selectedCaptionId = c.id;
        }
        boolean show = WorldCaptionManager.isShowCaptions();
        if (ImGuiBridge.checkbox("Show MCSM live captions", show)) {
            WorldCaptionManager.setShowCaptions(!show);
        }
        ImGuiBridge.sameLine();
        boolean hideBaked = WorldCaptionManager.isHideBakedDisplays();
        if (ImGuiBridge.checkbox("Hide baked replay text", hideBaked)) {
            WorldCaptionManager.setHideBakedDisplays(!hideBaked);
        }

        List<SidecarData.CaptionItem> caps = doc.captions;

        // --- Caption Groups Filter & Creator Bar ---
        int ungroupedCount = 0;
        for (SidecarData.CaptionItem c : caps) {
            if (c.group == null || c.group.isEmpty()) ungroupedCount++;
        }
        if (modeBtn("All (" + caps.size() + ")", activeGroupFilter.isEmpty())) {
            activeGroupFilter = "";
        }
        int pillsOnRow = 1;
        for (String g : doc.groups) {
            int cnt = 0;
            for (SidecarData.CaptionItem c : caps) {
                if (g.equalsIgnoreCase(c.group)) cnt++;
            }
            if (pillsOnRow < 4) ImGuiBridge.sameLine();
            else pillsOnRow = 0;
            if (modeBtn(g + " (" + cnt + ")", g.equalsIgnoreCase(activeGroupFilter))) {
                activeGroupFilter = g;
            }
            pillsOnRow++;
        }
        if (!doc.groups.isEmpty() && ungroupedCount > 0) {
            if (pillsOnRow < 4) ImGuiBridge.sameLine();
            else pillsOnRow = 0;
            if (modeBtn("Ungrouped (" + ungroupedCount + ")", "__ungrouped__".equals(activeGroupFilter))) {
                activeGroupFilter = "__ungrouped__";
            }
            pillsOnRow++;
        }
        if (pillsOnRow < 4) ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton(showNewGroupBar ? "Close groups" : "+ Group")) {
            showNewGroupBar = !showNewGroupBar;
        }

        if (showNewGroupBar) {
            if (newGroupImStr == null) newGroupImStr = ImGuiBridge.newImString(48, "");
            ImGuiBridge.text("Quick:");
            for (String qg : QUICK_GROUPS) {
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("+ " + qg)) {
                    String added = WorldCaptionManager.addGroup(qg);
                    if (!added.isEmpty()) activeGroupFilter = added;
                }
            }
            ImGuiBridge.setNextItemWidth(170f);
            ImGuiBridge.inputText("##new_group", newGroupImStr);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Create")) {
                String gname = ImGuiBridge.getImString(newGroupImStr).trim();
                if (!gname.isEmpty()) {
                    String added = WorldCaptionManager.addGroup(gname);
                    if (!added.isEmpty()) activeGroupFilter = added;
                    ImGuiBridge.setImString(newGroupImStr, "");
                }
            }
            if (!activeGroupFilter.isEmpty() && !"__ungrouped__".equals(activeGroupFilter)) {
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Del '" + activeGroupFilter + "'")) {
                    WorldCaptionManager.deleteGroup(activeGroupFilter);
                    activeGroupFilter = "";
                }
            }
        }

        // Keep filter valid if group was deleted / undone
        if (!activeGroupFilter.isEmpty() && !"__ungrouped__".equals(activeGroupFilter)) {
            boolean exists = false;
            for (String g : doc.groups) {
                if (g.equalsIgnoreCase(activeGroupFilter)) { exists = true; break; }
            }
            if (!exists) activeGroupFilter = "";
        }

        ImGuiBridge.beginChild("mcsm_cap_list", 0f, 145f, true);
        if (caps.isEmpty()) {
            ImGuiBridge.textWrapped("No MCSM live captions yet. Look at a building or spot and click '+ Place where I'm looking'. (Use '+ Group' above to organize texts into Intro, Meeting, Fighting, Outro, etc.)");
        } else {
            String[] deleteIdHolder = {null};
            if (activeGroupFilter.isEmpty() && !doc.groups.isEmpty()) {
                int sectionId = 1000;
                for (String g : doc.groups) {
                    List<SidecarData.CaptionItem> inGrp = new java.util.ArrayList<>();
                    for (SidecarData.CaptionItem c : caps) {
                        if (g.equalsIgnoreCase(c.group)) inGrp.add(c);
                    }
                    drawCaptionGroupSection(doc, g, g, inGrp, sectionId++, deleteIdHolder);
                }
                List<SidecarData.CaptionItem> ungrouped = new java.util.ArrayList<>();
                for (SidecarData.CaptionItem c : caps) {
                    if (c.group == null || c.group.isEmpty()) ungrouped.add(c);
                }
                if (!ungrouped.isEmpty()) {
                    drawCaptionGroupSection(doc, "__ungrouped__", "Ungrouped", ungrouped, sectionId++, deleteIdHolder);
                }
            } else {
                int shown = 0;
                for (int i = 0; i < caps.size(); i++) {
                    SidecarData.CaptionItem c = caps.get(i);
                    boolean match = activeGroupFilter.isEmpty()
                            || ("__ungrouped__".equals(activeGroupFilter) && (c.group == null || c.group.isEmpty()))
                            || (!"__ungrouped__".equals(activeGroupFilter) && activeGroupFilter.equalsIgnoreCase(c.group));
                    if (!match) continue;
                    drawCaptionRow(c, i, deleteIdHolder);
                    shown++;
                }
                if (shown == 0) {
                    ImGuiBridge.textWrapped("No captions in '" + activeGroupFilter + "' yet. Click '+ Place where I'm looking' above to add one straight into this group.");
                }
            }
            if (deleteIdHolder[0] != null) {
                WorldCaptionManager.deleteCaption(deleteIdHolder[0]);
                if (deleteIdHolder[0].equals(selectedCaptionId)) selectedCaptionId = "";
            }
        }
        ImGuiBridge.endChild();

        SidecarData.CaptionItem sel = findSelectedCaption(caps);
        WorldCaptionManager.setSelectedCaptionId(sel != null ? sel.id : "");
        if (sel == null) {
            WorldCaptionManager.stopMouseMove(false);
            return;
        }
        WorldCaptionManager.updateMouseMove(sel);

        // Prominent Mouse 3D Placement bar (non-teleporting!)
        boolean moving = WorldCaptionManager.isMouseMoveActive();
        if (ImGuiBridge.button(moving ? "Done Mouse Move (or Right-Click)" : "Move with Mouse (drag / scroll / snap)")) {
            if (moving) WorldCaptionManager.stopMouseMove(true);
            else WorldCaptionManager.startMouseMove(sel);
        }
        if (moving) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.button("Revert")) {
                WorldCaptionManager.revertMouseMove();
            }
            ImGuiBridge.textColored(0.45f, 0.95f, 0.55f, 1.0f, WorldCaptionManager.getMouseMoveHint());
            boolean snap = WorldCaptionManager.isMouseSnapBlocks();
            if (ImGuiBridge.checkbox("Snap to block under cursor (or hold Shift)", snap)) WorldCaptionManager.setMouseSnapBlocks(!snap);
            ImGuiBridge.sameLine();
            boolean align = WorldCaptionManager.isMouseAlignWall();
            if (ImGuiBridge.checkbox("Align flat on walls", align)) WorldCaptionManager.setMouseAlignWall(!align);
        }

        if (ImGuiBridge.smallButton("Preview anim")) {
            WorldCaptionManager.triggerAnimPreview(sel.id);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Preview chain")) {
            WorldCaptionManager.triggerChainPreview(sel.id);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+ Chain next")) {
            SidecarData.CaptionItem nxt = WorldCaptionManager.createLinkedCaption(sel, "end");
            if (nxt != null) selectedCaptionId = nxt.id;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+ Cut here & next")) {
            SidecarData.CaptionItem nxt = WorldCaptionManager.cutHereAndChainNext(sel);
            if (nxt != null) selectedCaptionId = nxt.id;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+ Stack below")) {
            SidecarData.CaptionItem sub = WorldCaptionManager.createLinkedCaption(sel, "start");
            if (sub != null) selectedCaptionId = sub.id;
        }

        if (ImGuiBridge.smallButton("Duplicate")) {
            SidecarData.CaptionItem dup = WorldCaptionManager.createLinkedCaption(sel, null);
            if (dup != null) selectedCaptionId = dup.id;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Delete")) {
            String idToDel = sel.id;
            WorldCaptionManager.deleteCaption(idToDel);
            selectedCaptionId = "";
            return;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Delete ALL")) {
            WorldCaptionManager.clearAllCaptions();
            selectedCaptionId = "";
            return;
        }

        ImGuiBridge.separator();
        drawCaptionInspector(doc, sel);
    }

    private static void drawCaptionGroupSection(SidecarData.PanelDoc doc, String key, String title,
                                                List<SidecarData.CaptionItem> items, int pushId,
                                                String[] deleteIdHolder) {
        ImGuiBridge.pushID(pushId);
        boolean collapsed = collapsedGroups.contains(key);
        if (ImGuiBridge.smallButton(collapsed ? "+" : "-")) {
            if (collapsed) collapsedGroups.remove(key);
            else collapsedGroups.add(key);
        }
        ImGuiBridge.sameLine();
        if (!items.isEmpty()) {
            if (ImGuiBridge.smallButton("Go")) {
                FlashbackBridge.goToTick(WorldCaptionManager.groupFirstTick(doc, "__ungrouped__".equals(key) ? "" : key));
            }
            ImGuiBridge.sameLine();
        }
        ImGuiBridge.textColored(0.95f, 0.82f, 0.35f, 1.0f, title + " (" + items.size() + ")");
        ImGuiBridge.popID();
        if (!collapsed) {
            for (int i = 0; i < items.size(); i++) {
                drawCaptionRow(items.get(i), pushId * 100 + i, deleteIdHolder);
            }
        }
    }

    private static void drawCaptionRow(SidecarData.CaptionItem c, int pushId, String[] deleteIdHolder) {
        ImGuiBridge.pushID(pushId);
        // Put Del & Go buttons BEFORE selectable so selectable's full-row width never pushes them off-screen!
        if (ImGuiBridge.smallButton("Del")) {
            deleteIdHolder[0] = c.id;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Go")) {
            FlashbackBridge.goToTick(c.start_tick);
        }
        ImGuiBridge.sameLine();
        boolean sel = c.id.equals(selectedCaptionId);
        String preview = c.text.replace('\n', ' ');
        if (preview.length() > 24) preview = preview.substring(0, 24) + "...";
        boolean linked = c.after_id != null && !c.after_id.isEmpty();
        String prefix = linked ? ("start".equals(c.after_mode) ? "  + " : "  -> ") : "";
        String label = String.format(Locale.ROOT, "%s%s [%s] (%s)",
                prefix, preview.isEmpty() ? "(empty)" : preview, c.facing, fmtTick(c.start_tick));
        if (ImGuiBridge.selectable(label, sel)) {
            selectedCaptionId = c.id;
        }
        ImGuiBridge.popID();
    }

    private static SidecarData.CaptionItem findSelectedCaption(List<SidecarData.CaptionItem> caps) {
        if (caps.isEmpty()) {
            selectedCaptionIdx = -1;
            selectedCaptionId = "";
            return null;
        }
        for (int i = 0; i < caps.size(); i++) {
            if (caps.get(i).id.equals(selectedCaptionId)) {
                selectedCaptionIdx = i;
                return caps.get(i);
            }
        }
        selectedCaptionIdx = 0;
        selectedCaptionId = caps.get(0).id;
        return caps.get(0);
    }

    private static void applyCaptionPreset(SidecarData.CaptionItem c, String col1, String col2,
                                           boolean bold, boolean italic, boolean outline, String outCol,
                                           float depth, boolean halo, String anim, String idle, String exit) {
        WorldCaptionManager.pushUndo("preset");
        c.colour = col1; c.colour2 = col2; c.bold = bold; c.italic = italic;
        c.outline = outline; c.outline_colour = outCol; c.depth = depth; c.halo = halo;
        c.anim = anim; c.idle = idle; c.exit = exit; c.shadow = !outline;
        WorldCaptionManager.markDirty();
    }

    private static void drawCaptionInspector(SidecarData.PanelDoc doc, SidecarData.CaptionItem c) {
        if (captionTextImStr == null) captionTextImStr = ImGuiBridge.newImString(512, c.text);
        if (!c.id.equals(captionTextSyncedId) || !c.text.equals(captionTextSyncedVal)) {
            ImGuiBridge.setImString(captionTextImStr, c.text);
            captionTextSyncedId = c.id;
            captionTextSyncedVal = c.text;
        }

        ImGuiBridge.beginChild("mcsm_cap_edit", 0f, 0f, false);

        // Assign caption to a group (Intro, Meeting, Fighting, Outro, or any custom group)
        ImGuiBridge.text("Group:");
        ImGuiBridge.sameLine();
        if (modeBtn("None", c.group == null || c.group.isEmpty())) {
            WorldCaptionManager.setCaptionGroup(c, "");
        }
        List<String> groupChoices = doc.groups.isEmpty()
                ? java.util.Arrays.asList(QUICK_GROUPS)
                : doc.groups;
        int gpCount = 1;
        for (String g : groupChoices) {
            if (gpCount < 4) ImGuiBridge.sameLine();
            else gpCount = 0;
            if (modeBtn(g, g.equalsIgnoreCase(c.group))) {
                WorldCaptionManager.setCaptionGroup(c, g);
            }
            gpCount++;
        }

        // Quick Style Presets
        ImGuiBridge.text("Presets:");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Gold 3D")) applyCaptionPreset(c, "#FFD700", "#FF8C00", true, false, true, "#1A0A00", 0.16f, true, "slam", "float", "fade");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Outline")) applyCaptionPreset(c, "#FFFFFF", "", true, false, true, "#000000", 0.0f, false, "pop", "none", "fade");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Sunset")) applyCaptionPreset(c, "#FF6B6B", "#FFD93D", true, false, false, "#000000", 0.10f, true, "rise", "float", "fade");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Glitch")) applyCaptionPreset(c, "#55FFFF", "#FF55FF", true, false, true, "#000000", 0.0f, false, "glitch-in", "shake", "glitch-out");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Clean")) applyCaptionPreset(c, "#FFFFFF", "", false, false, false, "#000000", 0.0f, false, "typewriter", "none", "fade");

        ImGuiBridge.text("Text (updates live in 3D!):");
        if (ImGuiBridge.inputTextMultiline("##cap_text", captionTextImStr, -1f, 48f)) {
            WorldCaptionManager.pushUndo("text");
            c.text = ImGuiBridge.getImString(captionTextImStr);
            captionTextSyncedVal = c.text;
            WorldCaptionManager.markDirty();
        }

        // Formatting row: Bold / Italic / Underline / Strike / Align
        if (ImGuiBridge.checkbox("Bold", c.bold)) { WorldCaptionManager.pushUndo("fmt"); c.bold = !c.bold; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Italic", c.italic)) { WorldCaptionManager.pushUndo("fmt"); c.italic = !c.italic; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Under", c.underline)) { WorldCaptionManager.pushUndo("fmt"); c.underline = !c.underline; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Strike", c.strikethrough)) { WorldCaptionManager.pushUndo("fmt"); c.strikethrough = !c.strikethrough; WorldCaptionManager.markDirty(); }

        ImGuiBridge.text("Align:");
        ImGuiBridge.sameLine();
        if (modeBtn("Left", "left".equals(c.align))) { WorldCaptionManager.pushUndo("align"); c.align = "left"; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (modeBtn("Center", "center".equals(c.align))) { WorldCaptionManager.pushUndo("align"); c.align = "center"; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (modeBtn("Right", "right".equals(c.align))) { WorldCaptionManager.pushUndo("align"); c.align = "right"; WorldCaptionManager.markDirty(); }

        // Facing / Position
        ImGuiBridge.separator();
        ImGuiBridge.text("Anchor:");
        ImGuiBridge.sameLine();
        if (modeBtn("Fixed in world", "fixed".equals(c.facing))) { WorldCaptionManager.pushUndo("face"); c.facing = "fixed"; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (modeBtn("Upright", "vertical".equals(c.facing))) { WorldCaptionManager.pushUndo("face"); c.facing = "vertical"; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (modeBtn("Follow cam", "center".equals(c.facing))) { WorldCaptionManager.pushUndo("face"); c.facing = "center"; WorldCaptionManager.markDirty(); }

        // Display Mode: 3D World (with optional In Front of Blocks!) vs On Screen (2D)
        ImGuiBridge.text("Display:");
        ImGuiBridge.sameLine();
        if (modeBtn("3D World", !c.screen_mode)) {
            WorldCaptionManager.pushUndo("Switch caption to 3D World");
            c.screen_mode = false;
            WorldCaptionManager.markDirty();
        }
        ImGuiBridge.sameLine();
        if (modeBtn("On Screen (2D)", c.screen_mode)) {
            WorldCaptionManager.pushUndo("Switch caption to On Screen 2D");
            WorldCaptionManager.stopMouseMove(false);
            c.screen_mode = true;
            if (c.size > 4.0f) c.size = 2.0f;
            WorldCaptionManager.markDirty();
        }
        if (!c.screen_mode) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.checkbox("In front of blocks", c.see_through)) {
                WorldCaptionManager.pushUndo("Toggle In front of blocks");
                c.see_through = !c.see_through;
                WorldCaptionManager.markDirty();
            }
        }

        if (c.screen_mode) {
            // Crisp 2D Screen Position controls
            ImGuiBridge.text("Screen Pos:");
            String[] sLbl = {"Top-L", "Top", "Top-R", "Mid-L", "Center", "Mid-R", "Bot-L", "Bot", "Bot-R"};
            float[] sXs = {0.15f, 0.50f, 0.85f, 0.15f, 0.50f, 0.85f, 0.15f, 0.50f, 0.85f};
            float[] sYs = {0.12f, 0.12f, 0.12f, 0.50f, 0.50f, 0.50f, 0.86f, 0.86f, 0.86f};
            for (int i = 0; i < sLbl.length; i++) {
                if (i % 3 != 0) ImGuiBridge.sameLine();
                boolean near = Math.abs(c.screen_x - sXs[i]) < 0.04f && Math.abs(c.screen_y - sYs[i]) < 0.04f;
                if (modeBtn(sLbl[i], near)) {
                    WorldCaptionManager.pushUndo("Move 2D text");
                    c.screen_x = sXs[i];
                    c.screen_y = sYs[i];
                    WorldCaptionManager.markDirty();
                }
            }
            float[] sxPct = {c.screen_x * 100.0f};
            ImGuiBridge.setNextItemWidth(120f);
            if (ImGuiBridge.sliderFloat("Screen X %", sxPct, 2.0f, 98.0f)) {
                WorldCaptionManager.pushUndo("Move 2D text");
                c.screen_x = Math.round(sxPct[0]) / 100.0f;
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            float[] syPct = {c.screen_y * 100.0f};
            ImGuiBridge.setNextItemWidth(120f);
            if (ImGuiBridge.sliderFloat("Screen Y %", syPct, 2.0f, 98.0f)) {
                WorldCaptionManager.pushUndo("Move 2D text");
                c.screen_y = Math.round(syPct[0]) / 100.0f;
                WorldCaptionManager.markDirty();
            }
        } else {
            if (ImGuiBridge.smallButton("Move to look target")) {
                WorldCaptionManager.moveCaptionToLookTarget(c);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Sit on block below")) {
                WorldCaptionManager.sitOnBlockBelow(c);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Face me once")) {
                c.facing = "fixed";
                WorldCaptionManager.faceCameraOnce(c);
            }

            if (ImGuiBridge.smallButton("Closer -2")) WorldCaptionManager.nudgeCaptionDistance(c, -2.0);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("-0.5")) WorldCaptionManager.nudgeCaptionDistance(c, -0.5);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+0.5")) WorldCaptionManager.nudgeCaptionDistance(c, 0.5);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Further +2")) WorldCaptionManager.nudgeCaptionDistance(c, 2.0);

            float[] fx = {(float) c.x};
            ImGuiBridge.setNextItemWidth(92f);
            if (ImGuiBridge.dragFloat("X", fx, 0.1f)) { WorldCaptionManager.pushUndo("pos"); c.x = Math.round(fx[0] * 100.0) / 100.0; WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            float[] fy = {(float) c.y};
            ImGuiBridge.setNextItemWidth(92f);
            if (ImGuiBridge.dragFloat("Y", fy, 0.1f)) { WorldCaptionManager.pushUndo("pos"); c.y = Math.round(fy[0] * 100.0) / 100.0; WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            float[] fz = {(float) c.z};
            ImGuiBridge.setNextItemWidth(92f);
            if (ImGuiBridge.dragFloat("Z", fz, 0.1f)) { WorldCaptionManager.pushUndo("pos"); c.z = Math.round(fz[0] * 100.0) / 100.0; WorldCaptionManager.markDirty(); }

            if ("fixed".equals(c.facing)) {
                float[] fyaw = {c.yaw};
                ImGuiBridge.setNextItemWidth(92f);
                if (ImGuiBridge.dragFloat("Yaw", fyaw, 0.5f)) { WorldCaptionManager.pushUndo("rot"); c.yaw = fyaw[0]; WorldCaptionManager.markDirty(); }
                ImGuiBridge.sameLine();
                float[] fpitch = {c.pitch};
                ImGuiBridge.setNextItemWidth(92f);
                if (ImGuiBridge.dragFloat("Pitch", fpitch, 0.5f)) { WorldCaptionManager.pushUndo("rot"); c.pitch = Math.max(-90f, Math.min(90f, fpitch[0])); WorldCaptionManager.markDirty(); }
                ImGuiBridge.sameLine();
                float[] froll = {c.roll};
                ImGuiBridge.setNextItemWidth(92f);
                if (ImGuiBridge.dragFloat("Roll", froll, 0.5f)) { WorldCaptionManager.pushUndo("rot"); c.roll = froll[0]; WorldCaptionManager.markDirty(); }
            }
        }

        // Look: Size, 3D Depth, Stretch X, Letter Spacing, Colours, Gradient, Outline, Glow Halo
        ImGuiBridge.separator();
        float[] fsize = {c.size};
        ImGuiBridge.setNextItemWidth(135f);
        if (ImGuiBridge.sliderFloat("Size", fsize, 0.2f, 15.0f)) { WorldCaptionManager.pushUndo("size"); c.size = fsize[0]; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        float[] fdep = {c.depth};
        ImGuiBridge.setNextItemWidth(135f);
        if (ImGuiBridge.sliderFloat("3D Depth", fdep, 0.0f, 0.40f)) { WorldCaptionManager.pushUndo("depth"); c.depth = Math.round(fdep[0] * 100.0f) / 100.0f; WorldCaptionManager.markDirty(); }

        if (!c.screen_mode) {
            float[] fsx = {c.scale_x <= 0.01f ? 1.0f : c.scale_x};
            ImGuiBridge.setNextItemWidth(105f);
            if (ImGuiBridge.dragFloat("Stretch X", fsx, 0.05f)) {
                WorldCaptionManager.pushUndo("stretch_x");
                c.scale_x = Math.max(0.2f, Math.min(25.0f, Math.round(fsx[0] * 20.0f) / 20.0f));
                WorldCaptionManager.markDirty();
            }
            if (Math.abs(c.scale_x - 1.0f) > 0.01f) {
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("1x")) {
                    WorldCaptionManager.pushUndo("stretch_x");
                    c.scale_x = 1.0f;
                    WorldCaptionManager.markDirty();
                }
            }
            ImGuiBridge.sameLine();
            float[] fls = {(float) c.letter_spacing};
            ImGuiBridge.setNextItemWidth(95f);
            if (ImGuiBridge.sliderFloat("Spacing", fls, 0.0f, 10.0f)) {
                WorldCaptionManager.pushUndo("letter_spacing");
                c.letter_spacing = Math.max(0, Math.min(12, Math.round(fls[0])));
                WorldCaptionManager.markDirty();
            }
        }

        float[] rgb = c.rgbFloats();
        if (ImGuiBridge.colorEdit3("Colour", rgb)) { WorldCaptionManager.pushUndo("col"); c.setRgbFloats(rgb); WorldCaptionManager.markDirty(); }

        boolean hasGrad = c.colour2 != null && !c.colour2.isBlank();
        if (ImGuiBridge.checkbox("Gradient", hasGrad)) {
            WorldCaptionManager.pushUndo("grad");
            c.colour2 = hasGrad ? "" : "#55FFFF";
            WorldCaptionManager.markDirty();
        }
        if (c.colour2 != null && !c.colour2.isBlank()) {
            ImGuiBridge.sameLine();
            float[] rgb2 = c.rgb2Floats();
            ImGuiBridge.setNextItemWidth(180f);
            if (ImGuiBridge.colorEdit3("To##col2", rgb2)) { WorldCaptionManager.pushUndo("col2"); c.setRgb2Floats(rgb2); WorldCaptionManager.markDirty(); }
        }

        if (ImGuiBridge.checkbox("Outline", c.outline)) { WorldCaptionManager.pushUndo("out"); c.outline = !c.outline; WorldCaptionManager.markDirty(); }
        if (c.outline) {
            ImGuiBridge.sameLine();
            float[] orgb = c.outlineRgbFloats();
            ImGuiBridge.setNextItemWidth(180f);
            if (ImGuiBridge.colorEdit3("Border##ocol", orgb)) { WorldCaptionManager.pushUndo("ocol"); c.setOutlineRgbFloats(orgb); WorldCaptionManager.markDirty(); }
        }

        float[] fop = {c.opacity};
        if (ImGuiBridge.sliderFloat("Opacity", fop, 0.1f, 1.0f)) { WorldCaptionManager.pushUndo("op"); c.opacity = fop[0]; WorldCaptionManager.markDirty(); }

        if (ImGuiBridge.checkbox("Shadow", c.shadow)) { WorldCaptionManager.pushUndo("look"); c.shadow = !c.shadow; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Full bright", c.glow)) { WorldCaptionManager.pushUndo("look"); c.glow = !c.glow; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Glow halo", c.halo)) { WorldCaptionManager.pushUndo("look"); c.halo = !c.halo; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        boolean hasBox = c.background != 0;
        if (ImGuiBridge.checkbox("Dark box", hasBox)) {
            WorldCaptionManager.pushUndo("look");
            c.background = hasBox ? 0 : 0x70000000;
            WorldCaptionManager.markDirty();
        }

        // Timing, Linking / Chaining & Fancy Entrance / Idle / Exit Animations
        ImGuiBridge.separator();
        double sVid = FlashbackBridge.videoSecondsAt(c.start_tick);
        double eVid = c.end_tick >= 0 ? FlashbackBridge.videoSecondsAt(c.end_tick) : -1.0;
        String durStr = c.end_tick >= 0 ? String.format(Locale.ROOT, "%.1fs", Math.max(0.0, (c.end_tick - c.start_tick) / 20.0)) : "until end";
        ImGuiBridge.text(String.format(Locale.ROOT, "Timing: %s -> %s  (Video %.1fs%s, %s)",
                fmtTick(c.start_tick), c.end_tick < 0 ? "End" : fmtTick(c.end_tick),
                sVid, eVid >= 0 ? String.format(Locale.ROOT, "->%.1fs", eVid) : "", durStr));
        if (ImGuiBridge.smallButton("Go Start")) FlashbackBridge.goToTick(c.start_tick);
        if (c.end_tick >= 0) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Go End")) FlashbackBridge.goToTick(c.end_tick);
        }

        // Link / Chain controls: link ANY caption to follow ANY other caption!
        String parentLabel = "None (own time)";
        int curParentIdx = -1;
        java.util.List<SidecarData.CaptionItem> others = new java.util.ArrayList<>();
        for (SidecarData.CaptionItem o : doc.captions) {
            if (o.id.equals(c.id)) continue;
            if (o.id.equals(c.after_id)) {
                curParentIdx = others.size();
                String pt = o.text.replace('\n', ' ');
                parentLabel = pt.length() > 20 ? pt.substring(0, 20) + "..." : (pt.isEmpty() ? "(empty)" : pt);
            }
            others.add(o);
        }
        ImGuiBridge.text("Follows: " + parentLabel);
        if (!others.isEmpty()) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Pick next")) {
                WorldCaptionManager.pushUndo("link");
                int nextIdx = curParentIdx + 1;
                if (nextIdx >= others.size()) {
                    c.after_id = "";
                } else {
                    c.after_id = others.get(nextIdx).id;
                }
                SidecarData.resolveCaptionLinks(doc.captions);
                WorldCaptionManager.markDirty();
            }
        }
        if (c.after_id != null && !c.after_id.isEmpty()) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Unlink")) {
                WorldCaptionManager.pushUndo("link");
                c.after_id = "";
                WorldCaptionManager.markDirty();
            }

            // One-click playhead timing for follow-up texts (auto-calculates Gap & Lasts!)
            if (ImGuiBridge.smallButton("Appear Here (Now)")) {
                WorldCaptionManager.pushUndo("gap");
                int anchor = WorldCaptionManager.parentAnchorTick(doc, c);
                c.after_gap = Math.round(((FlashbackBridge.currentTick() - anchor) / 20.0f) * 20.0f) / 20.0f;
                SidecarData.resolveCaptionLinks(doc.captions);
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("End Here (Now)")) {
                WorldCaptionManager.pushUndo("dur");
                int nowT = FlashbackBridge.currentTick();
                if (nowT > c.start_tick + 1) {
                    c.duration_sec = Math.round(((nowT - c.start_tick) / 20.0f) * 20.0f) / 20.0f;
                    SidecarData.resolveCaptionLinks(doc.captions);
                    WorldCaptionManager.markDirty();
                }
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Until End")) {
                WorldCaptionManager.pushUndo("dur");
                c.duration_sec = 0.0f;
                c.end_tick = -1;
                SidecarData.resolveCaptionLinks(doc.captions);
                WorldCaptionManager.markDirty();
            }

            ImGuiBridge.text("When:");
            ImGuiBridge.sameLine();
            if (modeBtn("After it ends", "end".equals(c.after_mode))) {
                WorldCaptionManager.pushUndo("link");
                c.after_mode = "end";
                SidecarData.resolveCaptionLinks(doc.captions);
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            if (modeBtn("After it starts", "start".equals(c.after_mode))) {
                WorldCaptionManager.pushUndo("link");
                c.after_mode = "start";
                SidecarData.resolveCaptionLinks(doc.captions);
                WorldCaptionManager.markDirty();
            }

            // Quick Gap presets + drag
            ImGuiBridge.text("Gap:");
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("-0.3s")) { WorldCaptionManager.pushUndo("gap"); c.after_gap = -0.3f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("0s")) { WorldCaptionManager.pushUndo("gap"); c.after_gap = 0.0f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+0.3s")) { WorldCaptionManager.pushUndo("gap"); c.after_gap = 0.3f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+0.5s")) { WorldCaptionManager.pushUndo("gap"); c.after_gap = 0.5f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+1s")) { WorldCaptionManager.pushUndo("gap"); c.after_gap = 1.0f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }

            // Quick Lasts presets + drag
            ImGuiBridge.text("Lasts:");
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("2s")) { WorldCaptionManager.pushUndo("dur"); c.duration_sec = 2.0f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("3s")) { WorldCaptionManager.pushUndo("dur"); c.duration_sec = 3.0f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("4s")) { WorldCaptionManager.pushUndo("dur"); c.duration_sec = 4.0f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("6s")) { WorldCaptionManager.pushUndo("dur"); c.duration_sec = 6.0f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }

            float[] fgap = {c.after_gap};
            ImGuiBridge.setNextItemWidth(115f);
            if (ImGuiBridge.dragFloat("Gap (s)", fgap, 0.05f)) {
                WorldCaptionManager.pushUndo("gap");
                c.after_gap = Math.max(-10.0f, Math.min(60.0f, Math.round(fgap[0] * 20.0f) / 20.0f));
                SidecarData.resolveCaptionLinks(doc.captions);
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            float[] flast = {c.duration_sec};
            ImGuiBridge.setNextItemWidth(115f);
            if (ImGuiBridge.dragFloat("Lasts (s)", flast, 0.1f)) {
                WorldCaptionManager.pushUndo("dur");
                c.duration_sec = Math.max(0.0f, Math.min(120.0f, Math.round(flast[0] * 10.0f) / 10.0f));
                SidecarData.resolveCaptionLinks(doc.captions);
                WorldCaptionManager.markDirty();
            }
        } else {
            if (ImGuiBridge.smallButton("Start=Now")) {
                WorldCaptionManager.pushUndo("time");
                c.start_tick = FlashbackBridge.currentTick();
                if (c.end_tick >= 0 && c.end_tick < c.start_tick) c.end_tick = c.start_tick + 100;
                SidecarData.resolveCaptionLinks(doc.captions);
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("End=Now")) {
                WorldCaptionManager.pushUndo("time");
                c.end_tick = Math.max(c.start_tick + 1, FlashbackBridge.currentTick());
                c.duration_sec = 0.0f;
                SidecarData.resolveCaptionLinks(doc.captions);
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+2s")) { WorldCaptionManager.pushUndo("time"); c.duration_sec = 2.0f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+3s")) { WorldCaptionManager.pushUndo("time"); c.duration_sec = 3.0f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+5s")) { WorldCaptionManager.pushUndo("time"); c.duration_sec = 5.0f; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Until End")) { WorldCaptionManager.pushUndo("time"); c.duration_sec = 0.0f; c.end_tick = -1; SidecarData.resolveCaptionLinks(doc.captions); WorldCaptionManager.markDirty(); }
        }

        if (ImGuiBridge.smallButton("No fade (snap)")) {
            WorldCaptionManager.pushUndo("Remove caption fade");
            c.anim = "none";
            c.exit = "none";
            c.anim_sec = 0.0f;
            c.fade_out_sec = 0.0f;
            WorldCaptionManager.markDirty();
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+ Add fade (0.35s)")) {
            WorldCaptionManager.pushUndo("Add caption fade");
            c.anim = "fade";
            c.exit = "fade";
            c.anim_sec = 0.35f;
            c.fade_out_sec = 0.35f;
            WorldCaptionManager.markDirty();
            WorldCaptionManager.triggerAnimPreview(c.id);
        }

        ImGuiBridge.text("Enter:");
        drawAnimRow(ANIMS_ROW1, c.anim, v -> { WorldCaptionManager.pushUndo("anim"); c.anim = v; WorldCaptionManager.markDirty(); WorldCaptionManager.triggerAnimPreview(c.id); });
        drawAnimRow(ANIMS_ROW2, c.anim, v -> { WorldCaptionManager.pushUndo("anim"); c.anim = v; WorldCaptionManager.markDirty(); WorldCaptionManager.triggerAnimPreview(c.id); });
        drawAnimRow(ANIMS_ROW3, c.anim, v -> { WorldCaptionManager.pushUndo("anim"); c.anim = v; WorldCaptionManager.markDirty(); WorldCaptionManager.triggerAnimPreview(c.id); });

        ImGuiBridge.text("Idle motion:");
        drawAnimRow(IDLES, c.idle, v -> { WorldCaptionManager.pushUndo("idle"); c.idle = v; WorldCaptionManager.markDirty(); });

        ImGuiBridge.text("Exit:");
        drawAnimRow(EXITS_ROW1, c.exit, v -> { WorldCaptionManager.pushUndo("exit"); c.exit = v; WorldCaptionManager.markDirty(); WorldCaptionManager.triggerAnimPreview(c.id); });
        drawAnimRow(EXITS_ROW2, c.exit, v -> { WorldCaptionManager.pushUndo("exit"); c.exit = v; WorldCaptionManager.markDirty(); WorldCaptionManager.triggerAnimPreview(c.id); });

        float[] fin = {c.anim_sec};
        ImGuiBridge.setNextItemWidth(125f);
        if (ImGuiBridge.sliderFloat("In (s)", fin, 0.0f, 2.5f)) { WorldCaptionManager.pushUndo("dur"); c.anim_sec = fin[0]; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        float[] fout = {c.fade_out_sec};
        ImGuiBridge.setNextItemWidth(125f);
        if (ImGuiBridge.sliderFloat("Out (s)", fout, 0.0f, 2.5f)) { WorldCaptionManager.pushUndo("dur"); c.fade_out_sec = fout[0]; WorldCaptionManager.markDirty(); }

        ImGuiBridge.endChild();
    }

    private static void drawAnimRow(String[] opts, String current, java.util.function.Consumer<String> onPick) {
        for (int i = 0; i < opts.length; i++) {
            if (i > 0) ImGuiBridge.sameLine();
            if (modeBtn(opts[i], opts[i].equals(current))) onPick.accept(opts[i]);
        }
    }

    private static boolean modeBtn(String label, boolean active) {
        return ImGuiBridge.smallButton(active ? ("[" + label + "]") : label);
    }

    // --- Tab 2: Markers, Moments & Server Events -----------------------------------------------------
    private static void openQuickMarkerAtPlayhead() {
        panelOpen = true;
        showQuickMarkerBar = true;
        quickMarkerTick = Math.max(0, FlashbackBridge.currentTick());
        if (quickMarkerTitleImStr == null) quickMarkerTitleImStr = ImGuiBridge.newImString(160, "");
        if (quickMarkerNoteImStr == null) quickMarkerNoteImStr = ImGuiBridge.newImString(240, "");
        ImGuiBridge.setImString(quickMarkerTitleImStr, "");
        ImGuiBridge.setImString(quickMarkerNoteImStr, "");
    }

    private static void addTimelineMarker(SidecarData.PanelDoc doc, int tick, String title, String category, String note) {
        if (doc == null) return;
        doc.normalize();
        WorldCaptionManager.pushUndo("add_marker");
        SidecarData.MarkerItem mk = new SidecarData.MarkerItem();
        mk.id = java.util.UUID.randomUUID().toString().substring(0, 8);
        mk.tick = Math.max(0, tick);
        String cleanTitle = title == null ? "" : title.trim();
        mk.category = (category == null || category.isBlank()) ? "Highlight" : category.trim();
        mk.title = cleanTitle.isEmpty() ? (mk.category + " @ " + fmtTick(mk.tick)) : cleanTitle;
        mk.colour = SidecarData.markerColourForCategory(mk.category);
        mk.note = note == null ? "" : note.trim();
        mk.created = java.time.LocalDateTime.now().format(java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm"));
        try {
            net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
            net.minecraft.world.entity.Entity cam = mc != null ? (mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player) : null;
            if (cam != null) {
                mk.x = Math.round(cam.getX() * 10.0) / 10.0;
                mk.y = Math.round(cam.getY() * 10.0) / 10.0;
                mk.z = Math.round(cam.getZ() * 10.0) / 10.0;
                mk.has_pos = true;
            }
        } catch (Throwable ignored) {}
        doc.markers.add(mk);
        doc.markers.sort(java.util.Comparator.comparingInt(m -> m.tick));
        WorldCaptionManager.saveNow();
        camKeyToast = "Added [" + mk.category + "] marker '" + mk.title + "' @ " + fmtTick(mk.tick) + " (on timeline & MCSM!)";
        camKeyToastUntilMs = System.currentTimeMillis() + 3400L;
    }

    private static void jumpToAdjacentMarker(SidecarData.PanelDoc doc, int dir) {
        if (doc == null) return;
        doc.normalize();
        int cur = Math.max(0, FlashbackBridge.currentTick());

        // Build sorted jump targets from MCSM markers (or fall back to detected moments if no markers yet)
        List<int[]> ticks = new java.util.ArrayList<>();
        List<String> labels = new java.util.ArrayList<>();
        if (!doc.markers.isEmpty()) {
            List<SidecarData.MarkerItem> sorted = new java.util.ArrayList<>(doc.markers);
            sorted.sort(java.util.Comparator.comparingInt(m -> m.tick));
            for (SidecarData.MarkerItem m : sorted) {
                ticks.add(new int[]{ m.tick });
                labels.add("[" + m.category + "] " + m.title);
            }
        } else if (!doc.moments.isEmpty()) {
            List<SidecarData.MomentItem> sorted = new java.util.ArrayList<>(doc.moments);
            sorted.sort(java.util.Comparator.comparingInt(m -> m.tick));
            for (SidecarData.MomentItem m : sorted) {
                ticks.add(new int[]{ m.tick });
                labels.add("[Moment] " + m.title);
            }
        }
        if (ticks.isEmpty()) {
            camKeyToast = "No timeline markers yet — press M to add one or click 'Import Events -> Markers'!";
            camKeyToastUntilMs = System.currentTimeMillis() + 2800L;
            return;
        }

        int chosen = -1;
        if (dir < 0) {
            for (int i = ticks.size() - 1; i >= 0; i--) {
                if (ticks.get(i)[0] < cur - 4) {
                    chosen = i;
                    break;
                }
            }
            if (chosen < 0) chosen = ticks.size() - 1; // wrap to last marker
        } else {
            for (int i = 0; i < ticks.size(); i++) {
                if (ticks.get(i)[0] > cur + 4) {
                    chosen = i;
                    break;
                }
            }
            if (chosen < 0) chosen = 0; // wrap to first marker
        }

        int targetTick = ticks.get(chosen)[0];
        FlashbackBridge.goToTick(targetTick);
        camKeyToast = (dir < 0 ? "< Prev Marker (" : "Next Marker > (")
                + (chosen + 1) + "/" + ticks.size() + ") @ " + fmtTick(targetTick) + ": " + labels.get(chosen);
        camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
    }

    private static int importEventsAsMarkers(SidecarData.PanelDoc doc) {
        if (doc == null) return 0;
        doc.normalize();
        int added = 0;
        boolean pushedUndo = false;
        String nowStr = java.time.LocalDateTime.now().format(java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm"));

        // Clean out any legacy bogus 0:00 imported stat milestones (e.g. "first villager trade" clamped to tick 0)
        doc.markers.removeIf(ex -> ex.tick <= 0 && ex.note != null
                && ex.note.equalsIgnoreCase("Imported moment (celebration)"));

        // 1. Import detected Moments as Highlight markers
        for (SidecarData.MomentItem mo : doc.moments) {
            int t = Math.max(0, mo.tick);
            // Skip imprecise backup-diff stat milestones that span the whole replay from 0:00
            if (t == 0 && (mo.end_tick - t) > 12000) continue;
            boolean dup = false;
            for (SidecarData.MarkerItem ex : doc.markers) {
                if (Math.abs(ex.tick - t) <= 20 && ex.title.equalsIgnoreCase(mo.title)) {
                    dup = true;
                    break;
                }
            }
            if (dup) continue;
            if (!pushedUndo) {
                WorldCaptionManager.pushUndo("import_events_markers");
                pushedUndo = true;
            }
            SidecarData.MarkerItem mk = new SidecarData.MarkerItem();
            mk.id = java.util.UUID.randomUUID().toString().substring(0, 8);
            mk.tick = t;
            mk.category = "Highlight";
            mk.colour = SidecarData.markerColourForCategory(mk.category);
            mk.title = (mo.title == null || mo.title.isBlank()) ? ("Moment @ " + fmtTick(t)) : mo.title.trim();
            mk.note = mo.mood != null && !mo.mood.isBlank() ? ("Imported moment (" + mo.mood + ")") : "Imported from MCSM moments";
            mk.created = nowStr;
            doc.markers.add(mk);
            added++;
        }

        // 2. Import notable server Events (deaths & advancements)
        for (SidecarData.EventItem ev : doc.events) {
            String k = ev.kind == null ? "" : ev.kind.trim().toLowerCase(Locale.ROOT);
            if (!k.equals("death") && !k.equals("advancement")) continue;
            int t = Math.max(0, ev.tick);
            String title = (ev.text != null && !ev.text.isBlank()) ? ev.text.trim()
                    : ((ev.player != null ? ev.player + " " : "") + k);
            boolean dup = false;
            for (SidecarData.MarkerItem ex : doc.markers) {
                if (Math.abs(ex.tick - t) <= 20 && ex.title.equalsIgnoreCase(title)) {
                    dup = true;
                    break;
                }
            }
            if (dup) continue;
            if (!pushedUndo) {
                WorldCaptionManager.pushUndo("import_events_markers");
                pushedUndo = true;
            }
            SidecarData.MarkerItem mk = new SidecarData.MarkerItem();
            mk.id = java.util.UUID.randomUUID().toString().substring(0, 8);
            mk.tick = t;
            mk.category = k.equals("death") ? "Fight" : "Story";
            mk.colour = SidecarData.markerColourForCategory(mk.category);
            mk.title = title;
            mk.note = "Imported from server log (" + k + ")";
            mk.created = nowStr;
            doc.markers.add(mk);
            added++;
        }

        if (added > 0) {
            doc.markers.sort(java.util.Comparator.comparingInt(m -> m.tick));
            WorldCaptionManager.saveNow();
            camKeyToast = "Imported " + added + " server event(s) as timeline markers!";
        } else {
            camKeyToast = (doc.events.isEmpty() && doc.moments.isEmpty())
                    ? "No server events in this sidecar yet — import via MCSM Desktop -> Markers tab!"
                    : "All server events & moments are already pinned as timeline markers.";
        }
        camKeyToastUntilMs = System.currentTimeMillis() + 3400L;
        return added;
    }

    private static float[] markerRgb(String hex) {
        if (hex == null) return new float[]{1.0f, 0.80f, 0.20f};
        String s = hex.trim();
        if (s.startsWith("#")) s = s.substring(1);
        try {
            if (s.length() == 6) {
                int v = Integer.parseInt(s, 16);
                return new float[]{((v >> 16) & 0xFF) / 255f, ((v >> 8) & 0xFF) / 255f, (v & 0xFF) / 255f};
            }
        } catch (Throwable ignored) {}
        return new float[]{1.0f, 0.80f, 0.20f};
    }

    private static void drawQuickMarkerBar(SidecarData.PanelDoc doc) {
        if (quickMarkerTitleImStr == null) quickMarkerTitleImStr = ImGuiBridge.newImString(160, "");
        if (quickMarkerNoteImStr == null) quickMarkerNoteImStr = ImGuiBridge.newImString(240, "");
        int t = quickMarkerTick >= 0 ? quickMarkerTick : FlashbackBridge.currentTick();
        ImGuiBridge.separator();
        ImGuiBridge.textColored(1.0f, 0.86f, 0.35f, 1.0f, "QUICK TIMELINE MARKER @ " + fmtTick(t) + " (shows on Flashback timeline & MCSM app)");
        for (int ci = 0; ci < SidecarData.MARKER_CATEGORIES.length; ci++) {
            String cat = SidecarData.MARKER_CATEGORIES[ci];
            if (ci > 0 && ci != 4) ImGuiBridge.sameLine();
            if (modeBtn(cat + "##qmk_c_" + ci, cat.equalsIgnoreCase(quickMarkerCat))) {
                quickMarkerCat = cat;
            }
        }
        ImGuiBridge.setNextItemWidth(250f);
        ImGuiBridge.inputText("What happened##qmk_title", quickMarkerTitleImStr);
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Use Now##qmk_now")) {
            quickMarkerTick = Math.max(0, FlashbackBridge.currentTick());
        }
        ImGuiBridge.setNextItemWidth(250f);
        ImGuiBridge.inputText("Note (optional)##qmk_note", quickMarkerNoteImStr);
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+ Save Marker##qmk_save")) {
            addTimelineMarker(doc, t,
                    ImGuiBridge.getImString(quickMarkerTitleImStr),
                    quickMarkerCat,
                    ImGuiBridge.getImString(quickMarkerNoteImStr));
            ImGuiBridge.setImString(quickMarkerTitleImStr, "");
            ImGuiBridge.setImString(quickMarkerNoteImStr, "");
            showQuickMarkerBar = false;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Cancel##qmk_cancel")) {
            showQuickMarkerBar = false;
        }
        ImGuiBridge.separator();
    }

    private static void drawReplaySwitcherRow() {
        List<ReplaySwitcher.ReplayEntry> all = ReplaySwitcher.all();
        if (all.size() < 2) return;
        ReplaySwitcher.ReplayEntry prev = ReplaySwitcher.adjacent(-1);
        ReplaySwitcher.ReplayEntry next = ReplaySwitcher.adjacent(+1);
        int curTick = Math.max(0, FlashbackBridge.currentTick());
        List<ReplaySwitcher.PovMatch> povs = ReplaySwitcher.overlappingPovs(curTick);

        if (prev != null) {
            if (ImGuiBridge.smallButton("< Prev Rec##hdr_prev_rec")) {
                camKeyToast = "Switching to previous recording: " + ReplaySwitcher.shortLabel(prev.name, 42);
                camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
                ReplaySwitcher.switchTo(prev, -1);
            }
            ImGuiBridge.sameLine();
        }
        if (next != null) {
            if (ImGuiBridge.smallButton("Next Rec >##hdr_next_rec")) {
                camKeyToast = "Switching to next recording: " + ReplaySwitcher.shortLabel(next.name, 42);
                camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
                ReplaySwitcher.switchTo(next, -1);
            }
            ImGuiBridge.sameLine();
        }
        if (ImGuiBridge.smallButton((showReplaySwitcher ? "[Switch Rec (" + all.size() + ")]" : "Switch Rec (" + all.size() + ")") + "##hdr_sw_rec")) {
            showReplaySwitcher = !showReplaySwitcher;
            if (showReplaySwitcher) ReplaySwitcher.ensureIndexed(true);
        }
        for (int pi = 0; pi < Math.min(3, povs.size()); pi++) {
            ReplaySwitcher.PovMatch pm = povs.get(pi);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("POV: " + pm.label + " @ " + fmtTick(pm.targetTick) + "##hdr_pov_" + pi)) {
                camKeyToast = "Switching to " + pm.label + "'s POV @ " + fmtTick(pm.targetTick) + "!";
                camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
                ReplaySwitcher.switchTo(pm.entry, pm.targetTick);
            }
        }
        if (showReplaySwitcher) {
            ImGuiBridge.separator();
            ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f, "SWITCH RECORDING IN THIS INSTANCE (saves current edits automatically):");
            ImGuiBridge.beginChild("mcsm_sw_rec_list", 0f, 115f, true);
            ReplaySwitcher.ReplayEntry cur = ReplaySwitcher.currentEntry();
            for (int i = 0; i < all.size(); i++) {
                ReplaySwitcher.ReplayEntry e = all.get(i);
                boolean isCur = cur != null && cur.path.equals(e.path);
                ImGuiBridge.pushID(42000 + i);
                if (isCur) {
                    ImGuiBridge.textColored(0.45f, 0.95f, 0.55f, 1.0f, "[OPEN] " + e.name + " (" + fmtTick(e.totalTicks) + ")");
                } else {
                    if (ImGuiBridge.smallButton("Open##sw_o")) {
                        showReplaySwitcher = false;
                        ReplaySwitcher.switchTo(e, -1);
                    }
                    ImGuiBridge.sameLine();
                    ImGuiBridge.text(ReplaySwitcher.shortLabel(e.name, 56) + "  (" + fmtTick(e.totalTicks) + ")");
                }
                ImGuiBridge.popID();
            }
            ImGuiBridge.endChild();
            ImGuiBridge.separator();
        }
    }

    private static void drawEventsTab(SidecarData.PanelDoc doc) {
        if (searchImStr == null) searchImStr = ImGuiBridge.newImString(128, "");
        if (quickMarkerTitleImStr == null) quickMarkerTitleImStr = ImGuiBridge.newImString(160, "");
        if (quickMarkerNoteImStr == null) quickMarkerNoteImStr = ImGuiBridge.newImString(240, "");
        doc.normalize();

        if (modeBtn("Markers (" + doc.markers.size() + ")", "markers".equals(eventFilter))) eventFilter = "markers";
        ImGuiBridge.sameLine();
        if (modeBtn("Moments (" + doc.moments.size() + ")", "moments".equals(eventFilter))) eventFilter = "moments";
        ImGuiBridge.sameLine();
        if (modeBtn("All (" + doc.events.size() + ")", "all".equals(eventFilter))) eventFilter = "all";
        ImGuiBridge.sameLine();
        if (modeBtn("Deaths", "death".equals(eventFilter))) eventFilter = "death";
        ImGuiBridge.sameLine();
        if (modeBtn("Adv", "advancement".equals(eventFilter))) eventFilter = "advancement";
        ImGuiBridge.sameLine();
        if (modeBtn("Chat", "chat".equals(eventFilter))) eventFilter = "chat";

        if ("markers".equals(eventFilter)) {
            int curT = FlashbackBridge.currentTick();
            ImGuiBridge.separator();
            if (ImGuiBridge.smallButton("< Prev Marker ([)##mk_prev")) {
                jumpToAdjacentMarker(doc, -1);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Next Marker (]) >##mk_next")) {
                jumpToAdjacentMarker(doc, +1);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Import Events -> Markers##mk_imp_ev")) {
                importEventsAsMarkers(doc);
            }
            ImGuiBridge.separator();
            ImGuiBridge.textColored(1.0f, 0.86f, 0.35f, 1.0f,
                    "ADD TIMELINE MARKER @ " + fmtTick(curT) + " (Shortcut: M)");
            for (int ci = 0; ci < SidecarData.MARKER_CATEGORIES.length; ci++) {
                String cat = SidecarData.MARKER_CATEGORIES[ci];
                if (ci > 0 && ci != 4) ImGuiBridge.sameLine();
                if (modeBtn(cat + "##mk_add_c_" + ci, cat.equalsIgnoreCase(quickMarkerCat))) {
                    quickMarkerCat = cat;
                }
            }
            ImGuiBridge.setNextItemWidth(240f);
            ImGuiBridge.inputText("What happened##mk_add_t", quickMarkerTitleImStr);
            ImGuiBridge.setNextItemWidth(240f);
            ImGuiBridge.inputText("Details / note##mk_add_n", quickMarkerNoteImStr);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.button("+ Add Marker Here##mk_add_btn")) {
                addTimelineMarker(doc, curT,
                        ImGuiBridge.getImString(quickMarkerTitleImStr),
                        quickMarkerCat,
                        ImGuiBridge.getImString(quickMarkerNoteImStr));
                ImGuiBridge.setImString(quickMarkerTitleImStr, "");
                ImGuiBridge.setImString(quickMarkerNoteImStr, "");
            }

            // Filter by category + search
            ImGuiBridge.separator();
            if (modeBtn("All##mk_f_all", "All".equals(markerCatFilter))) markerCatFilter = "All";
            for (int ci = 0; ci < SidecarData.MARKER_CATEGORIES.length; ci++) {
                String cat = SidecarData.MARKER_CATEGORIES[ci];
                if (ci != 4) ImGuiBridge.sameLine();
                if (modeBtn(cat + "##mk_f_" + ci, cat.equalsIgnoreCase(markerCatFilter))) {
                    markerCatFilter = cat;
                }
            }
            ImGuiBridge.setNextItemWidth(-1f);
            ImGuiBridge.inputText("##ev_search", searchImStr);
            String q = ImGuiBridge.getImString(searchImStr).trim().toLowerCase(Locale.ROOT);

            ImGuiBridge.beginChild("mcsm_ev_list", 0f, 0f, true);
            if (doc.markers.isEmpty()) {
                ImGuiBridge.textWrapped("No timeline markers yet! Press M anytime (or type above and click '+ Add Marker Here') to pin coloured dots right onto Flashback's timeline — they also appear organized in MCSM's Markers tab!");
            } else {
                String deleteId = null;
                for (int i = 0; i < doc.markers.size(); i++) {
                    SidecarData.MarkerItem mk = doc.markers.get(i);
                    if (!"All".equals(markerCatFilter) && !markerCatFilter.equalsIgnoreCase(mk.category)) continue;
                    if (!q.isEmpty()
                            && !mk.title.toLowerCase(Locale.ROOT).contains(q)
                            && !mk.note.toLowerCase(Locale.ROOT).contains(q)
                            && !mk.category.toLowerCase(Locale.ROOT).contains(q)) continue;
                    ImGuiBridge.pushID(30000 + i);
                    float[] rgb = markerRgb(mk.colour);
                    if (ImGuiBridge.smallButton("Go##mk_go")) {
                        FlashbackBridge.goToTick(mk.tick);
                    }
                    ImGuiBridge.sameLine();
                    ImGuiBridge.textColored(rgb[0], rgb[1], rgb[2], 1.0f,
                            String.format(Locale.ROOT, "[%s] [%s]", fmtTick(mk.tick), mk.category));
                    ImGuiBridge.sameLine();
                    ImGuiBridge.text(mk.title);
                    ImGuiBridge.sameLine();
                    boolean isEd = mk.id.equals(editingMarkerId);
                    if (ImGuiBridge.smallButton(isEd ? "Done##mk_ed" : "Edit##mk_ed")) {
                        if (isEd) {
                            editingMarkerId = "";
                        } else {
                            editingMarkerId = mk.id;
                            editMarkerTitleImStr = ImGuiBridge.newImString(160, mk.title);
                            editMarkerNoteImStr = ImGuiBridge.newImString(240, mk.note);
                            editMarkerCat = mk.category;
                        }
                    }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("Here##mk_here")) {
                        WorldCaptionManager.pushUndo("move_marker");
                        mk.tick = Math.max(0, FlashbackBridge.currentTick());
                        doc.markers.sort(java.util.Comparator.comparingInt(m -> m.tick));
                        WorldCaptionManager.saveNow();
                    }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("Del##mk_del")) {
                        deleteId = mk.id;
                    }
                    if (!mk.note.isEmpty() && !isEd) {
                        ImGuiBridge.textColored(0.72f, 0.76f, 0.84f, 1.0f, "    " + mk.note);
                    }
                    if (isEd) {
                        for (int ci = 0; ci < SidecarData.MARKER_CATEGORIES.length; ci++) {
                            String cat = SidecarData.MARKER_CATEGORIES[ci];
                            if (ci > 0 && ci != 4) ImGuiBridge.sameLine();
                            if (modeBtn(cat + "##mk_ec_" + ci, cat.equalsIgnoreCase(editMarkerCat))) {
                                editMarkerCat = cat;
                            }
                        }
                        ImGuiBridge.setNextItemWidth(230f);
                        ImGuiBridge.inputText("Title##mk_et", editMarkerTitleImStr);
                        ImGuiBridge.setNextItemWidth(230f);
                        ImGuiBridge.inputText("Note##mk_en", editMarkerNoteImStr);
                        if (ImGuiBridge.smallButton("Save Changes##mk_esave")) {
                            WorldCaptionManager.pushUndo("edit_marker");
                            String nt = ImGuiBridge.getImString(editMarkerTitleImStr).trim();
                            mk.title = nt.isEmpty() ? mk.title : nt;
                            mk.note = ImGuiBridge.getImString(editMarkerNoteImStr).trim();
                            mk.category = editMarkerCat;
                            mk.colour = SidecarData.markerColourForCategory(mk.category);
                            WorldCaptionManager.saveNow();
                            editingMarkerId = "";
                        }
                        ImGuiBridge.separator();
                    }
                    ImGuiBridge.popID();
                }
                if (deleteId != null) {
                    final String rem = deleteId;
                    WorldCaptionManager.pushUndo("del_marker");
                    doc.markers.removeIf(mk -> rem.equals(mk.id));
                    if (rem.equals(editingMarkerId)) editingMarkerId = "";
                    WorldCaptionManager.saveNow();
                }
            }
            ImGuiBridge.endChild();
            return;
        }

        ImGuiBridge.setNextItemWidth(-1f);
        ImGuiBridge.inputText("##ev_search", searchImStr);
        String q = ImGuiBridge.getImString(searchImStr).trim().toLowerCase(Locale.ROOT);

        ImGuiBridge.beginChild("mcsm_ev_list", 0f, 0f, true);
        if ("moments".equals(eventFilter)) {
            if (doc.moments.isEmpty()) {
                ImGuiBridge.textWrapped("No moments loaded for this replay yet. Run 'Flashback panel -> Write events' in the MCSM app (or `mcsm flashback-panel write SERVER`) to populate events & moments.");
            } else {
                for (int i = 0; i < doc.moments.size(); i++) {
                    SidecarData.MomentItem m = doc.moments.get(i);
                    if (m.tick <= 0 && (m.end_tick - m.tick) > 12000) continue;
                    if (!q.isEmpty() && !m.title.toLowerCase(Locale.ROOT).contains(q)) continue;
                    ImGuiBridge.pushID(10000 + i);
                    String line = String.format(Locale.ROOT, "[%s] %.1f  %s", fmtTick(m.tick), m.score, m.title);
                    if (ImGuiBridge.selectable(line, false)) {
                        FlashbackBridge.goToTick(m.tick);
                    }
                    ImGuiBridge.popID();
                }
            }
        } else {
            if (doc.events.isEmpty()) {
                ImGuiBridge.textWrapped("No server events in this replay sidecar yet. Write sidecars from MCSM (`mcsm flashback-panel write SERVER`).");
            } else {
                for (int i = 0; i < doc.events.size(); i++) {
                    SidecarData.EventItem e = doc.events.get(i);
                    if (!"all".equals(eventFilter) && !eventFilter.equals(e.kind)) continue;
                    String text = (e.player.isEmpty() ? "" : e.player + ": ") + e.text;
                    if (!q.isEmpty() && !text.toLowerCase(Locale.ROOT).contains(q)) continue;
                    ImGuiBridge.pushID(20000 + i);
                    String line = String.format(Locale.ROOT, "[%s] (%s) %s", fmtTick(e.tick), e.kind, text);
                    if (ImGuiBridge.selectable(line, false)) {
                        FlashbackBridge.goToTick(e.tick);
                    }
                    ImGuiBridge.popID();
                }
            }
        }
        ImGuiBridge.endChild();
    }

    // --- Tab 3: Music & Audio (multi-song support: each song gets its own Flashback AUDIO track!) ---
    private static void drawMusicTab(SidecarData.PanelDoc doc, double videoSec) {
        if (drawReadOnlyGuard()) return;
        doc.normalize();
        List<SidecarData.MusicConfig> songs = doc.songs;

        if (ImGuiBridge.button(audioRendering ? "Loading song..." : "+ Add song...")) {
            if (!audioRendering) chooseSongInApp(doc, null);
        }
        MusicLibrary.ensureLoadedAsync();
        ImGuiBridge.sameLine();
        int libTot = MusicLibrary.getTotalCount();
        String libBtnLbl = showMusicLibrary
                ? "Hide Library"
                : (libTot > 0 ? ("Music Library (" + libTot + ")") : "Music Library");
        if (ImGuiBridge.button(libBtnLbl)) {
            showMusicLibrary = !showMusicLibrary;
            if (!showMusicLibrary) MusicLibrary.stopPreview();
        }
        ImGuiBridge.sameLine();
        java.util.List<FlashbackBridge.TimelapseSpan> tlNow = FlashbackBridge.listTimelapses();
        String tlBtnLbl = showTimelapseStudio
                ? "Hide Timelapses"
                : (tlNow.isEmpty() ? "Timelapse Studio" : ("Timelapse Studio (" + tlNow.size() + ")"));
        if (ImGuiBridge.button(tlBtnLbl)) {
            showTimelapseStudio = !showTimelapseStudio;
        }
        if (!songs.isEmpty() && (!tlNow.isEmpty() || live1xPreviewOn)) {
            ImGuiBridge.sameLine();
            String pvLbl = live1xPreviewOn ? "[Stop 1x Preview]" : "Preview 1x Music";
            if (ImGuiBridge.button(pvLbl)) {
                if (live1xPreviewOn) stopLive1xPreview();
                else startLive1xPreview(doc);
            }
        }
        MusicHandoff.Payload handoff = MusicHandoff.loadCached();
        if (handoff != null) {
            ImGuiBridge.sameLine();
            String shortSong = handoff.name.replaceAll("\\.[^.]+$", "");
            if (shortSong.length() > 18) shortSong = shortSong.substring(0, 17) + "...";
            String cLabel = String.format(Locale.ROOT, "+ Continue '%s' @ %s", shortSong, fmtSecDec(handoff.next_offset_sec));
            if (ImGuiBridge.button(cLabel)) {
                if (!audioRendering) continueSongFromHandoff(doc, handoff);
            }
        }
        SidecarData.MusicConfig m = findSelectedSong(songs);
        if (m != null) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.button("Change file...")) {
                if (!audioRendering) chooseSongInApp(doc, m);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.button("Remove song")) {
                WorldCaptionManager.pushUndo("del_song");
                MusicPlayer.setEnabled(false);
                MusicPlayer.stopAndUnload();
                FlashbackBridge.stopFlashbackAudio();
                FlashbackBridge.removeAudioTrack(m.track_name);
                final String removedId = m.id;
                doc.captions.removeIf(c -> removedId.equals(c.song_id));
                songs.remove(m);
                doc.music = songs.isEmpty() ? null : songs.get(0);
                selectedSongId = songs.isEmpty() ? "" : songs.get(0).id;
                WorldCaptionManager.saveNow();
                timelineAudioMsg = "Removed '" + m.name + "' from replay & timeline";
                return;
            }
        }

        // Show Multi-Timelapse Studio whenever toggled open
        if (showTimelapseStudio) {
            drawTimelapseStudio(doc);
        }

        // Show full Music Library & Suggest browser whenever toggled open OR when no song is attached yet!
        if (showMusicLibrary || songs.isEmpty()) {
            drawMusicLibrarySection(doc, m, songs.isEmpty());
        }

        if (songs.isEmpty()) {
            if (!timelineAudioMsg.isEmpty()) {
                ImGuiBridge.textColored(0.55f, 0.90f, 0.65f, 1.0f, timelineAudioMsg);
            }
            return;
        }

        // Song list (supports multiple songs in the same recording, each with its own Flashback AUDIO track!)
        ImGuiBridge.beginChild("mcsm_song_list", 0f, Math.min(92f, 26f + songs.size() * 22f), true);
        String delSongId = null;
        for (int i = 0; i < songs.size(); i++) {
            SidecarData.MusicConfig s = songs.get(i);
            ImGuiBridge.pushID(50000 + i);
            if (ImGuiBridge.smallButton("Del")) delSongId = s.id;
            ImGuiBridge.sameLine();
            int[] stks = FlashbackBridge.getAudioTicksForTrack(s.track_name);
            if (stks.length > 0) {
                if (ImGuiBridge.smallButton("Go")) FlashbackBridge.goToTick(stks[0]);
                ImGuiBridge.sameLine();
            }
            boolean isSel = s.id.equals(selectedSongId);
            String loc = stks.length > 0 ? ("@" + fmtTick(stks[0])) : "not on track";
            String rowLabel = String.format(Locale.ROOT, "%d. %s  [%s]", i + 1, s.name, loc);
            if (ImGuiBridge.selectable(rowLabel, isSel)) {
                selectedSongId = s.id;
                m = s;
            }
            ImGuiBridge.popID();
        }
        if (delSongId != null) {
            final String targetId = delSongId;
            SidecarData.MusicConfig toDel = songs.stream().filter(s -> targetId.equals(s.id)).findFirst().orElse(null);
            if (toDel != null) {
                WorldCaptionManager.pushUndo("del_song");
                FlashbackBridge.stopFlashbackAudio();
                FlashbackBridge.removeAudioTrack(toDel.track_name);
                doc.captions.removeIf(c -> toDel.id.equals(c.song_id));
                songs.remove(toDel);
                doc.music = songs.isEmpty() ? null : songs.get(0);
                WorldCaptionManager.saveNow();
                m = findSelectedSong(songs);
            }
        }
        ImGuiBridge.endChild();
        if (m == null) return;

        m.normalizeFields();
        String track = m.track_name;
        ImGuiBridge.text("Editing: " + m.name + "  (" + track + ")");
        if (m.continued_from != null && !m.continued_from.isBlank()) {
            ImGuiBridge.textColored(0.55f, 0.88f, 1.0f, 1.0f,
                    "Continued from: " + m.continued_from + "  (@ " + fmtSecDec(m.offset) + ")");
        }

        boolean onTimeline = FlashbackBridge.hasAudioTrack(track);
        int[] clipTicks = FlashbackBridge.getAudioTicksForTrack(track);
        int primaryTick = clipTicks.length > 0 ? clipTicks[0] : FlashbackBridge.tickForVideoSeconds(m.start);
        int curTick = FlashbackBridge.currentTick();
        double clipRelSec = Math.max(0.0, FlashbackBridge.realSecondsBetween(primaryTick, curTick));

        if (FlashbackBridge.isTimelineAudioSupported()) {
            if (ImGuiBridge.button(audioRendering ? "Working..." : "+ Put at export start")) {
                if (!audioRendering) renderAndPlaceOnTimeline(doc, m, FlashbackBridge.tickForVideoSeconds(m.start), true, false);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.button("+ At playhead")) {
                if (!audioRendering) renderAndPlaceOnTimeline(doc, m, curTick, !onTimeline, false);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.button("Split at playhead")) {
                if (!audioRendering) splitAtPlayhead(doc, m, primaryTick, curTick);
            }
            if (onTimeline) {
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Hide track")) {
                    WorldCaptionManager.pushUndo("Hide audio track");
                    FlashbackBridge.stopFlashbackAudio();
                    FlashbackBridge.removeAudioTrack(track);
                    timelineAudioMsg = "Removed '" + track + "' from timeline (song kept in list; Alt+Z to undo)";
                }
            }
            if (ImGuiBridge.smallButton("Split -> next clip")) {
                if (!audioRendering) splitAndSendToNextClip(doc, m, primaryTick, curTick);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Send rest -> next clip")) {
                sendRestToNextClip(doc, m, primaryTick, curTick);
            }
            // Nudge clip position on this song's timeline track
            if (onTimeline) {
                int beatTicks = Math.max(1, (int) Math.round((60.0 / Math.max(20.0, m.bpm)) * 20.0));
                ImGuiBridge.text("Nudge:");
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("-1s")) { WorldCaptionManager.pushUndo("Nudge audio -1s"); nudgeMsg(FlashbackBridge.nudgeAudioTrack(track, -20), "-1s"); autoResyncSongLyrics(doc, m); }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("-beat")) { WorldCaptionManager.pushUndo("Nudge audio -1 beat"); nudgeMsg(FlashbackBridge.nudgeAudioTrack(track, -beatTicks), "-1 beat"); autoResyncSongLyrics(doc, m); }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("+beat")) { WorldCaptionManager.pushUndo("Nudge audio +1 beat"); nudgeMsg(FlashbackBridge.nudgeAudioTrack(track, beatTicks), "+1 beat"); autoResyncSongLyrics(doc, m); }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("+1s")) { WorldCaptionManager.pushUndo("Nudge audio +1s"); nudgeMsg(FlashbackBridge.nudgeAudioTrack(track, 20), "+1s"); autoResyncSongLyrics(doc, m); }
            }
            if (!timelineAudioMsg.isEmpty()) {
                ImGuiBridge.textColored(0.55f, 0.90f, 0.65f, 1.0f, timelineAudioMsg);
            }
            ImGuiBridge.separator();
        }

        // Scrollable controls pane so every audio feature fits neatly above Lyrics & Beats
        ImGuiBridge.beginChild("mcsm_audio_ctrl", 0f, showLyricsOptional ? 210f : 275f, true);

        // One-click presets (auto-apply straight to Flashback timeline!)
        ImGuiBridge.text("Presets:");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Normal")) { applyPreset(doc, m, onTimeline, primaryTick, 0.45, 0, 0, 0, 0, 0, 1.0, "off", 0.0, false); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("BG Quiet")) { applyPreset(doc, m, onTimeline, primaryTick, 0.09, 1.0, 1.5, 0, -2, 0, 1.0, "off", 0.0, false); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Epic")) { applyPreset(doc, m, onTimeline, primaryTick, 0.55, 0.5, 1.0, 4.0, 0.5, 2.5, 1.0, "off", 0.15, true); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Muffled")) { applyPreset(doc, m, onTimeline, primaryTick, 0.28, 0.5, 0.5, 2.0, -3.0, -6.0, 1.0, "heavy", 0.25, false); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Slow+Reverb")) { applyPreset(doc, m, onTimeline, primaryTick, 0.35, 1.0, 1.5, 2.0, 0, -1.0, 0.85, "off", 0.55, false); }

        // Trim & Length (non-destructive: full original song is always kept!)
        ImGuiBridge.separator();
        ImGuiBridge.text("Trim, Split & Add Back (full song always preserved):");
        float[] off = {(float) m.offset};
        ImGuiBridge.setNextItemWidth(115f);
        if (ImGuiBridge.dragFloat("Skip Intro (s)", off, 0.1f)) { WorldCaptionManager.pushUndo("Change Skip Intro"); m.offset = Math.max(0.0, Math.round(off[0] * 10.0) / 10.0); WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        float[] clen = {(float) m.clip_length};
        ImGuiBridge.setNextItemWidth(115f);
        if (ImGuiBridge.dragFloat("Length (0=full)", clen, 0.2f)) { WorldCaptionManager.pushUndo("Change clip length"); m.clip_length = Math.max(0.0, Math.round(clen[0] * 10.0) / 10.0); WorldCaptionManager.markDirty(); }

        if (ImGuiBridge.smallButton("Cut BEFORE playhead")) {
            if (!audioRendering) cutBeforePlayhead(doc, m, primaryTick, curTick);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Cut AFTER playhead")) {
            if (!audioRendering) cutAfterPlayhead(doc, m, primaryTick, curTick);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Fit to export (In->Out)")) {
            if (!audioRendering) fitClipToExport(doc, m, primaryTick);
        }
        if (ImGuiBridge.smallButton("Uncut full")) {
            if (!audioRendering) uncutFullSong(doc, m, onTimeline, primaryTick);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Loop", m.loop)) { WorldCaptionManager.pushUndo("Toggle Loop"); m.loop = !m.loop; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Set Drop = Here")) {
            double songNow = Math.max(0.0, m.offset + clipRelSec * Math.max(0.5, m.speed));
            MusicLibrary.setCustomDrop(m.file, songNow);
            timelineAudioMsg = "Saved custom Drop @ " + fmtSecDec(songNow) + " for '" + m.name + "' (synced to MCSM!)";
        }
        double knownDrop = MusicLibrary.getDropSec(m.file);
        if (knownDrop > 2.0) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Start @ Drop (-5s)")) {
                if (!audioRendering) {
                    WorldCaptionManager.pushUndo("Start @ Drop (-5s)");
                    m.offset = Math.max(0.0, Math.round((knownDrop - 5.0) * 10.0) / 10.0);
                    WorldCaptionManager.markDirty();
                    timelineAudioMsg = "Set Skip Intro to " + fmtSecDec(m.offset) + " (5s before Drop @ " + fmtSecDec(knownDrop) + ")!";
                    renderAndPlaceOnTimeline(doc, m, primaryTick, true, onTimeline);
                }
            }
        }

        // Non-destructive Add-Back & Re-Attach row (works from untouched full song!)
        boolean hasCutStart = m.offset > 0.05;
        boolean hasCutEnd = m.clip_length > 0.05;
        boolean hasSplit = m.last_split_sec > 0.05 || hasCutEnd;
        if (hasCutStart || hasCutEnd || hasSplit) {
            if (hasCutStart) {
                if (ImGuiBridge.smallButton("+5s start")) { if (!audioRendering) addBackStart(doc, m, primaryTick, 5.0); }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("+ Add back start")) { if (!audioRendering) addBackStart(doc, m, primaryTick, -1.0); }
                if (hasCutEnd || hasSplit) ImGuiBridge.sameLine();
            }
            if (hasCutEnd) {
                if (ImGuiBridge.smallButton("+5s end")) { if (!audioRendering) addBackEnd(doc, m, primaryTick, 5.0); }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("+ Add back end")) { if (!audioRendering) addBackEnd(doc, m, primaryTick, -1.0); }
                if (hasSplit) ImGuiBridge.sameLine();
            }
            if (hasSplit) {
                double reSec = rememberedSplitSec(m);
                if (ImGuiBridge.smallButton("Re-attach rest @ " + fmtSecDec(reSec))) {
                    if (!audioRendering) reattachRestHere(doc, m, curTick, reSec, reattachSameTrack);
                }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.checkbox("Same track", reattachSameTrack)) {
                    reattachSameTrack = !reattachSameTrack;
                }
            }
        }

        // Continuous montage & cut status line
        double effectiveLen = m.clip_length > 0.01 ? m.clip_length
                : (m.duration != null && m.duration > 0 ? Math.max(0.0, (m.duration - m.offset) / Math.max(0.5, m.speed)) : 0.0);
        if (effectiveLen > 0.01) {
            double songEnd = m.offset + effectiveLen * Math.max(0.5, m.speed);
            String splitTag = m.last_split_sec > 0.05 ? ("  |  Last split: " + fmtSecDec(m.last_split_sec)) : "";
            ImGuiBridge.textColored(0.65f, 0.85f, 1.0f, 1.0f,
                    String.format(Locale.ROOT, "Using: %s -> %s%s", fmtSecDec(m.offset), fmtSecDec(songEnd), splitTag));
        }

        // Volume, Pan & Fades — perceptual audio taper (0-100% across the whole bar, auto-applies live!)
        ImGuiBridge.separator();
        float curPct = gainToSliderPct(m.volume);
        String dbTxt = m.volume <= 0.0005 ? "Mute" : String.format(Locale.ROOT, "%.0f dB", 20.0 * Math.log10(m.volume));
        ImGuiBridge.text(String.format(Locale.ROOT, "Volume: %.0f%% (%s)  [auto-updates timeline]", curPct, dbTxt));
        float[] volPct = {curPct};
        if (ImGuiBridge.sliderFloat("##vol_pct", volPct, 0.0f, 100.0f)) {
            WorldCaptionManager.pushUndo("Change volume");
            m.volume = sliderPctToGain(volPct[0]);
            WorldCaptionManager.markDirty();
            scheduleAutoApply(m.id);
        }
        if (ImGuiBridge.smallButton("Mute")) { setVolumeNow(doc, m, onTimeline, primaryTick, 0.0f); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("20%")) { setVolumeNow(doc, m, onTimeline, primaryTick, 20.0f); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("35%")) { setVolumeNow(doc, m, onTimeline, primaryTick, 35.0f); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("50%")) { setVolumeNow(doc, m, onTimeline, primaryTick, 50.0f); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("75%")) { setVolumeNow(doc, m, onTimeline, primaryTick, 75.0f); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("100%")) { setVolumeNow(doc, m, onTimeline, primaryTick, 100.0f); }

        // Live Loudness Meter (VU bar) & 1-click Loudness Equaliser
        AudioProcessor.LoudnessProfile lp = AudioProcessor.getOrMeasureLoudnessAsync(m);
        if (lp != null) {
            double[] ld = AudioProcessor.effectiveLoudness(lp, m, clipRelSec);
            double liveDb = ld[0], avgDb = ld[1], peakDb = ld[2];
            double showDb = liveDb > -79.0 ? liveDb : avgDb;
            float frac = m.volume <= 0.0005 ? 0.0f : (float) Math.max(0.0, Math.min(1.0, (showDb + 48.0) / 48.0));
            float mr, mg, mb;
            if (m.volume <= 0.0005) { mr = 0.50f; mg = 0.55f; mb = 0.62f; }
            else if (peakDb > -1.0 || avgDb > -11.0) { mr = 0.95f; mg = 0.35f; mb = 0.30f; }
            else if (avgDb > -14.5) { mr = 0.96f; mg = 0.78f; mb = 0.28f; }
            else if (avgDb < -25.0) { mr = 0.40f; mg = 0.72f; mb = 0.96f; }
            else { mr = 0.35f; mg = 0.85f; mb = 0.48f; }
            String meterOverlay = m.volume <= 0.0005
                    ? "Muted"
                    : String.format(Locale.ROOT, "Now %.1f dB | Avg %.1f dB | Peak %.1f dB",
                            liveDb > -79.0 ? liveDb : avgDb, avgDb, peakDb);
            ImGuiBridge.progressBar(frac, -1.0f, 16.0f, meterOverlay, mr, mg, mb);
            ImGuiBridge.text("Equalise:");
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("BG -24dB")) {
                equaliseVolumeToTarget(doc, m, lp, onTimeline, primaryTick, -24.0);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Balanced -18dB")) {
                equaliseVolumeToTarget(doc, m, lp, onTimeline, primaryTick, -18.0);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Loud -14dB")) {
                equaliseVolumeToTarget(doc, m, lp, onTimeline, primaryTick, -14.0);
            }
            ExportHelper.Config eqCfg = ExportHelper.loadConfig();
            if (doc.songs != null && doc.songs.size() > 1) {
                ImGuiBridge.text("Match ALL (" + doc.songs.size() + "):");
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("All -24dB##eq_all_24")) {
                    equaliseAllSongsToTarget(doc, -24.0);
                }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("All -18dB##eq_all_18")) {
                    equaliseAllSongsToTarget(doc, -18.0);
                }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("All -14dB##eq_all_14")) {
                    equaliseAllSongsToTarget(doc, -14.0);
                }
            }
            if (ImGuiBridge.checkbox(String.format(Locale.ROOT, "Auto-level new songs to %.0fdB##eq_auto_new", eqCfg.auto_level_target_db), eqCfg.auto_level_new_songs)) {
                eqCfg.auto_level_new_songs = !eqCfg.auto_level_new_songs;
                ExportHelper.saveConfig(eqCfg);
            }
            ImGuiBridge.tooltip("Automatically matches every newly added song to the same loudness level so songs never jump in volume.");
        } else {
            ImGuiBridge.textColored(0.65f, 0.70f, 0.78f, 1.0f, "Loudness meter: analyzing audio...");
        }

        float[] pan = {(float) m.pan};
        if (ImGuiBridge.sliderFloat("Pan (L -1 .. +1 R)", pan, -1.0f, 1.0f)) {
            WorldCaptionManager.pushUndo("Change pan");
            m.pan = Math.round(pan[0] * 20.0) / 20.0;
            WorldCaptionManager.markDirty();
            scheduleAutoApply(m.id);
        }

        float[] fin = {(float) m.fade_in};
        ImGuiBridge.setNextItemWidth(115f);
        if (ImGuiBridge.sliderFloat("Fade In", fin, 0.0f, 15.0f)) { WorldCaptionManager.pushUndo("Change Fade In"); m.fade_in = Math.round(fin[0] * 10.0) / 10.0; WorldCaptionManager.markDirty(); scheduleAutoApply(m.id); }
        ImGuiBridge.sameLine();
        float[] fout = {(float) m.fade_out};
        ImGuiBridge.setNextItemWidth(115f);
        if (ImGuiBridge.sliderFloat("Fade Out", fout, 0.0f, 15.0f)) { WorldCaptionManager.pushUndo("Change Fade Out"); m.fade_out = Math.round(fout[0] * 10.0) / 10.0; WorldCaptionManager.markDirty(); scheduleAutoApply(m.id); }

        ImGuiBridge.text("Fade curve:");
        ImGuiBridge.sameLine();
        if (modeBtn("Smooth", "smooth".equals(m.fade_curve))) { WorldCaptionManager.pushUndo("Fade curve Smooth"); m.fade_curve = "smooth"; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (modeBtn("Linear", "linear".equals(m.fade_curve))) { WorldCaptionManager.pushUndo("Fade curve Linear"); m.fade_curve = "linear"; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (modeBtn("Exp", "exp".equals(m.fade_curve))) { WorldCaptionManager.pushUndo("Fade curve Exp"); m.fade_curve = "exp"; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Normalize", m.normalize)) { WorldCaptionManager.pushUndo("Toggle Normalize"); m.normalize = !m.normalize; WorldCaptionManager.markDirty(); scheduleAutoApply(m.id); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Smooth Dynamics", m.smooth_dynamics)) { WorldCaptionManager.pushUndo("Toggle Smooth Dynamics"); m.smooth_dynamics = !m.smooth_dynamics; WorldCaptionManager.markDirty(); scheduleAutoApply(m.id); }
        ImGuiBridge.tooltip("Gentle 2.5:1 leveller: lifts whisper-quiet intros & tames huge loud spikes. Use ON for orchestral/cinematic tracks with big volume swings; leave OFF for rock/pop/already-even songs.");

        // Volume Ducking (dip music during talking / dramatic moments)
        ImGuiBridge.separator();
        ImGuiBridge.text("Volume Ducking (dip volume in segments):");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+ Duck 4s here")) {
            WorldCaptionManager.pushUndo("Add volume duck");
            SidecarData.DuckRegion dr = new SidecarData.DuckRegion();
            dr.start_sec = Math.round(clipRelSec * 10.0) / 10.0;
            dr.end_sec = Math.round((clipRelSec + 4.0) * 10.0) / 10.0;
            dr.volume = 0.25;
            dr.ramp_sec = 0.4;
            m.ducks.add(dr);
            WorldCaptionManager.markDirty();
        }
        int delDuck = -1;
        for (int i = 0; i < m.ducks.size(); i++) {
            SidecarData.DuckRegion dr = m.ducks.get(i);
            ImGuiBridge.pushID(40000 + i);
            float[] ds = {(float) dr.start_sec}, de = {(float) dr.end_sec}, dv = {(float) dr.volume};
            ImGuiBridge.setNextItemWidth(64f);
            if (ImGuiBridge.dragFloat("##ds", ds, 0.1f)) { WorldCaptionManager.pushUndo("Edit duck"); dr.start_sec = Math.max(0, Math.round(ds[0] * 10.0) / 10.0); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            ImGuiBridge.setNextItemWidth(64f);
            if (ImGuiBridge.dragFloat("##de", de, 0.1f)) { WorldCaptionManager.pushUndo("Edit duck"); dr.end_sec = Math.max(dr.start_sec + 0.2, Math.round(de[0] * 10.0) / 10.0); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            ImGuiBridge.setNextItemWidth(76f);
            if (ImGuiBridge.sliderFloat("##dv", dv, 0.0f, 1.0f)) { WorldCaptionManager.pushUndo("Edit duck"); dr.volume = Math.round(dv[0] * 20.0) / 20.0; WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("End=Now") && clipRelSec > dr.start_sec + 0.2) { WorldCaptionManager.pushUndo("Edit duck"); dr.end_sec = Math.round(clipRelSec * 10.0) / 10.0; WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("X")) delDuck = i;
            ImGuiBridge.popID();
        }
        if (delDuck >= 0) { WorldCaptionManager.pushUndo("Remove duck"); m.ducks.remove(delDuck); WorldCaptionManager.markDirty(); }

        // EQ, Speed & FX
        ImGuiBridge.separator();
        ImGuiBridge.text("3-Band Tone EQ, Speed & Effects:");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Flat EQ")) {
            WorldCaptionManager.pushUndo("Reset EQ");
            m.bass = 0.0; m.mid = 0.0; m.treble = 0.0;
            WorldCaptionManager.markDirty();
            scheduleAutoApply(m.id);
        }
        float[] bass = {(float) m.bass};
        ImGuiBridge.setNextItemWidth(85f);
        if (ImGuiBridge.sliderFloat("Bass", bass, -12.0f, 12.0f)) { WorldCaptionManager.pushUndo("Change EQ"); m.bass = Math.round(bass[0] * 2.0) / 2.0; WorldCaptionManager.markDirty(); scheduleAutoApply(m.id); }
        ImGuiBridge.sameLine();
        float[] mid = {(float) m.mid};
        ImGuiBridge.setNextItemWidth(85f);
        if (ImGuiBridge.sliderFloat("Mid", mid, -12.0f, 12.0f)) { WorldCaptionManager.pushUndo("Change EQ"); m.mid = Math.round(mid[0] * 2.0) / 2.0; WorldCaptionManager.markDirty(); scheduleAutoApply(m.id); }
        ImGuiBridge.sameLine();
        float[] treble = {(float) m.treble};
        ImGuiBridge.setNextItemWidth(85f);
        if (ImGuiBridge.sliderFloat("Treble", treble, -12.0f, 12.0f)) { WorldCaptionManager.pushUndo("Change EQ"); m.treble = Math.round(treble[0] * 2.0) / 2.0; WorldCaptionManager.markDirty(); scheduleAutoApply(m.id); }

        float[] spd = {(float) m.speed};
        ImGuiBridge.setNextItemWidth(120f);
        if (ImGuiBridge.sliderFloat("Speed", spd, 0.5f, 2.0f)) { WorldCaptionManager.pushUndo("Change audio speed"); m.speed = Math.round(spd[0] * 20.0) / 20.0; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        float[] rev = {(float) m.reverb};
        ImGuiBridge.setNextItemWidth(120f);
        if (ImGuiBridge.sliderFloat("Reverb", rev, 0.0f, 1.0f)) { WorldCaptionManager.pushUndo("Change reverb"); m.reverb = Math.round(rev[0] * 20.0) / 20.0; WorldCaptionManager.markDirty(); }

        ImGuiBridge.text("Muffle:");
        ImGuiBridge.sameLine();
        if (modeBtn("Off", "off".equals(m.muffle))) { WorldCaptionManager.pushUndo("Muffle Off"); m.muffle = "off"; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (modeBtn("Light", "light".equals(m.muffle))) { WorldCaptionManager.pushUndo("Muffle Light"); m.muffle = "light"; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (modeBtn("Heavy", "heavy".equals(m.muffle))) { WorldCaptionManager.pushUndo("Muffle Heavy"); m.muffle = "heavy"; WorldCaptionManager.markDirty(); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Reverse", m.reverse)) { WorldCaptionManager.pushUndo("Toggle Reverse"); m.reverse = !m.reverse; WorldCaptionManager.markDirty(); }

        ImGuiBridge.endChild();

        // Fire debounced auto-apply ~450ms after releasing Volume/Pan/Fade sliders!
        if (!audioRendering && pendingAutoApplyAtMs > 0L && m.id.equals(pendingAutoApplySongId)
                && System.currentTimeMillis() >= pendingAutoApplyAtMs && !ImGuiBridge.isMouseDown(0)) {
            pendingAutoApplyAtMs = 0L;
            if (onTimeline) {
                renderAndPlaceOnTimeline(doc, m, 0, true, true);
            } else {
                renderAndPlaceOnTimeline(doc, m, primaryTick, true, false);
            }
        }

        // Big Apply button right outside scroll pane so it is always 1 click away!
        if (FlashbackBridge.isTimelineAudioSupported()) {
            if (ImGuiBridge.button(audioRendering ? "Updating audio..." : "Apply all audio edits to timeline track")) {
                if (!audioRendering) {
                    pendingAutoApplyAtMs = 0L;
                    if (onTimeline) {
                        renderAndPlaceOnTimeline(doc, m, 0, true, true);
                    } else {
                        renderAndPlaceOnTimeline(doc, m, FlashbackBridge.tickForVideoSeconds(m.start), true, false);
                    }
                }
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Reset all")) {
                m.offset = 0.0; m.clip_length = 0.0; m.pan = 0.0; m.reverse = false; m.loop = false;
                m.fade_curve = "smooth"; m.ducks.clear();
                applyPreset(doc, m, onTimeline, primaryTick, 0.22, 0, 0, 0, 0, 0, 1.0, "off", 0.0, false);
            }
        }

        ImGuiBridge.separator();
        if (ImGuiBridge.checkbox("Now Playing HUD", doc.now_playing.enabled)) {
            WorldCaptionManager.pushUndo("Toggle Now Playing HUD");
            doc.now_playing.enabled = !doc.now_playing.enabled;
            if (doc.now_playing.enabled) showNowPlayingOpts = true;
            WorldCaptionManager.saveNow();
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton(showNowPlayingOpts ? "Hide HUD opts" : "HUD opts")) {
            showNowPlayingOpts = !showNowPlayingOpts;
        }
        ImGuiBridge.sameLine();
        int inWorldLyrics = WorldCaptionManager.countSongLyrics(doc, m.id);
        String lyrLabel = m.lyrics.isEmpty()
                ? "Lyrics"
                : ("Lyrics (" + m.lyrics.size()
                   + (inWorldLyrics > 0 ? (" | " + inWorldLyrics + " 3D") : "") + ")");
        if (ImGuiBridge.checkbox(lyrLabel, showLyricsOptional)) {
            showLyricsOptional = !showLyricsOptional;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Beats", showBeatsOptional)) {
            showBeatsOptional = !showBeatsOptional;
        }

        if (showNowPlayingOpts) {
            drawNowPlayingSection(doc);
        }

        if (showLyricsOptional) {
            drawLyricsSection(doc, m, primaryTick, curTick, inWorldLyrics);
        }

        if (!showBeatsOptional) return;

        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Snap to beat")) {
            jumpToNearestBeat(m, videoSec);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Bars only", onlyBars)) {
            onlyBars = !onlyBars;
        }

        ImGuiBridge.beginChild("mcsm_beats", 0f, 0f, true);
        if (m.beats.isEmpty()) {
            ImGuiBridge.text("No beat markers in sidecar.");
        } else {
            for (int i = 0; i < m.beats.size(); i++) {
                SidecarData.BeatItem b = m.beats.get(i);
                if (onlyBars && !b.is_bar) continue;
                ImGuiBridge.pushID(30000 + i);
                boolean near = Math.abs(b.sec - videoSec) < 0.12;
                String tag = b.is_bar ? String.format(Locale.ROOT, "BAR %d", b.bar) : String.format(Locale.ROOT, "  beat %d", b.beat);
                String line = String.format(Locale.ROOT, "%s   (%.2fs)", tag, b.sec);
                if (ImGuiBridge.selectable(line, near)) {
                    FlashbackBridge.goToTick(FlashbackBridge.tickForVideoSeconds(b.sec));
                }
                ImGuiBridge.popID();
            }
        }
        ImGuiBridge.endChild();
    }

    private static void drawNowPlayingSection(SidecarData.PanelDoc doc) {
        SidecarData.NowPlayingConfig np = doc.now_playing;
        np.normalize();
        if (npTitleImStr == null) npTitleImStr = ImGuiBridge.newImString(128, "");
        if (npArtistImStr == null) npArtistImStr = ImGuiBridge.newImString(128, "");
        if (npHeaderImStr == null) npHeaderImStr = ImGuiBridge.newImString(64, "NOW PLAYING");
        if (!doc.replay.equals(npSyncedReplay)) {
            npSyncedReplay = doc.replay;
            ImGuiBridge.setImString(npTitleImStr, np.custom_title);
            ImGuiBridge.setImString(npArtistImStr, np.custom_artist);
            ImGuiBridge.setImString(npHeaderImStr, np.header_text);
        }

        ImGuiBridge.beginChild("mcsm_np_box", 0f, showNowPlayingAdvanced ? 265f : 152f, true);
        ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f, "NOW PLAYING SIDE OVERLAY (renders in preview & export!)");

        ImGuiBridge.text("Side:");
        String[] posKeys = {"left", "right", "top-left", "top-right", "bottom-left", "bottom-right"};
        String[] posLabels = {"Left", "Right", "Top-L", "Top-R", "Bot-L", "Bot-R"};
        for (int i = 0; i < posKeys.length; i++) {
            ImGuiBridge.sameLine();
            if (modeBtn(posLabels[i], posKeys[i].equals(np.position))) {
                WorldCaptionManager.pushUndo("Move Now Playing side");
                np.position = posKeys[i];
                WorldCaptionManager.saveNow();
            }
        }

        ImGuiBridge.text("Style:");
        ImGuiBridge.sameLine();
        if (modeBtn("Glass Card", "card".equals(np.style))) { WorldCaptionManager.pushUndo("HUD style"); np.style = "card"; WorldCaptionManager.saveNow(); }
        ImGuiBridge.sameLine();
        if (modeBtn("Minimal", "minimal".equals(np.style))) { WorldCaptionManager.pushUndo("HUD style"); np.style = "minimal"; WorldCaptionManager.saveNow(); }
        ImGuiBridge.sameLine();
        if (modeBtn("Neon", "neon".equals(np.style))) { WorldCaptionManager.pushUndo("HUD style"); np.style = "neon"; WorldCaptionManager.saveNow(); }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("EQ Bars", np.show_eq)) { WorldCaptionManager.pushUndo("Toggle EQ Bars"); np.show_eq = !np.show_eq; WorldCaptionManager.saveNow(); }

        ImGuiBridge.text("Show:");
        ImGuiBridge.sameLine();
        if (modeBtn("Always", np.duration_sec <= 0.05)) { WorldCaptionManager.pushUndo("HUD duration"); np.duration_sec = 0.0; WorldCaptionManager.saveNow(); }
        ImGuiBridge.sameLine();
        if (modeBtn("5s", Math.abs(np.duration_sec - 5.0) < 0.2)) { WorldCaptionManager.pushUndo("HUD duration"); np.duration_sec = 5.0; WorldCaptionManager.saveNow(); }
        ImGuiBridge.sameLine();
        if (modeBtn("8s", Math.abs(np.duration_sec - 8.0) < 0.2)) { WorldCaptionManager.pushUndo("HUD duration"); np.duration_sec = 8.0; WorldCaptionManager.saveNow(); }
        ImGuiBridge.sameLine();
        if (modeBtn("12s", Math.abs(np.duration_sec - 12.0) < 0.2)) { WorldCaptionManager.pushUndo("HUD duration"); np.duration_sec = 12.0; WorldCaptionManager.saveNow(); }
        ImGuiBridge.sameLine();
        float[] rgb = hexToRgb(np.accent_colour);
        ImGuiBridge.setNextItemWidth(70f);
        if (ImGuiBridge.colorEdit3("Accent", rgb)) {
            WorldCaptionManager.pushUndo("HUD accent colour");
            np.accent_colour = rgbToHex(rgb);
            WorldCaptionManager.markDirty();
        }

        if (ImGuiBridge.checkbox("More adjustments", showNowPlayingAdvanced)) {
            showNowPlayingAdvanced = !showNowPlayingAdvanced;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Reset HUD")) {
            WorldCaptionManager.pushUndo("Reset Now Playing HUD");
            np.resetDefaults();
            ImGuiBridge.setImString(npTitleImStr, "");
            ImGuiBridge.setImString(npArtistImStr, "");
            ImGuiBridge.setImString(npHeaderImStr, np.header_text);
            WorldCaptionManager.saveNow();
        }

        if (showNowPlayingAdvanced) {
            ImGuiBridge.separator();
            // Size & Fine Position
            float[] sc = {(float) np.scale};
            ImGuiBridge.setNextItemWidth(110f);
            if (ImGuiBridge.sliderFloat("Scale", sc, 0.5f, 2.0f)) {
                WorldCaptionManager.pushUndo("HUD scale");
                np.scale = Math.round(sc[0] * 20.0) / 20.0;
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            float[] op = {(float) (np.bg_opacity * 100.0)};
            ImGuiBridge.setNextItemWidth(110f);
            if (ImGuiBridge.sliderFloat("Box Opacity %", op, 0.0f, 100.0f)) {
                WorldCaptionManager.pushUndo("HUD opacity");
                np.bg_opacity = Math.round(op[0]) / 100.0;
                WorldCaptionManager.markDirty();
            }

            float[] ox = {(float) np.offset_x};
            ImGuiBridge.setNextItemWidth(95f);
            if (ImGuiBridge.dragFloat("Offset X", ox, 1.0f)) {
                WorldCaptionManager.pushUndo("HUD offset");
                np.offset_x = Math.max(-300, Math.min(300, Math.round(ox[0])));
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            float[] oy = {(float) np.offset_y};
            ImGuiBridge.setNextItemWidth(95f);
            if (ImGuiBridge.dragFloat("Offset Y", oy, 1.0f)) {
                WorldCaptionManager.pushUndo("HUD offset");
                np.offset_y = Math.max(-300, Math.min(300, Math.round(oy[0])));
                WorldCaptionManager.markDirty();
            }

            float[] pad = {(float) np.padding};
            ImGuiBridge.setNextItemWidth(95f);
            if (ImGuiBridge.sliderFloat("Padding", pad, 4.0f, 20.0f)) {
                WorldCaptionManager.pushUndo("HUD padding");
                np.padding = Math.round(pad[0]);
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            float[] sw = {(float) np.stripe_width};
            ImGuiBridge.setNextItemWidth(95f);
            if (ImGuiBridge.sliderFloat("Stripe px", sw, 0.0f, 8.0f)) {
                WorldCaptionManager.pushUndo("HUD stripe");
                np.stripe_width = Math.round(sw[0]);
                WorldCaptionManager.markDirty();
            }

            // Colours
            float[] bgRgb = hexToRgb(np.bg_colour);
            ImGuiBridge.setNextItemWidth(65f);
            if (ImGuiBridge.colorEdit3("Box##npbg", bgRgb)) { WorldCaptionManager.pushUndo("HUD colours"); np.bg_colour = rgbToHex(bgRgb); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            float[] tiRgb = hexToRgb(np.title_colour);
            ImGuiBridge.setNextItemWidth(65f);
            if (ImGuiBridge.colorEdit3("Title##npti", tiRgb)) { WorldCaptionManager.pushUndo("HUD colours"); np.title_colour = rgbToHex(tiRgb); WorldCaptionManager.markDirty(); }
            ImGuiBridge.sameLine();
            float[] arRgb = hexToRgb(np.artist_colour);
            ImGuiBridge.setNextItemWidth(65f);
            if (ImGuiBridge.colorEdit3("Artist##npar", arRgb)) { WorldCaptionManager.pushUndo("HUD colours"); np.artist_colour = rgbToHex(arRgb); WorldCaptionManager.markDirty(); }

            // Layout toggles
            if (ImGuiBridge.checkbox("Show Artist", np.show_artist)) { WorldCaptionManager.pushUndo("HUD artist"); np.show_artist = !np.show_artist; WorldCaptionManager.saveNow(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.checkbox("Progress Bar", np.show_progress)) { WorldCaptionManager.pushUndo("HUD progress"); np.show_progress = !np.show_progress; WorldCaptionManager.saveNow(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.checkbox("Bold Title", np.bold_title)) { WorldCaptionManager.pushUndo("HUD bold"); np.bold_title = !np.bold_title; WorldCaptionManager.saveNow(); }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.checkbox("HUD Shadow", np.text_shadow)) { WorldCaptionManager.pushUndo("HUD shadow"); np.text_shadow = !np.text_shadow; WorldCaptionManager.saveNow(); }

            // Timing & Animation
            ImGuiBridge.text("Anim:");
            ImGuiBridge.sameLine();
            if (modeBtn("Slide", "slide".equals(np.anim_style))) { WorldCaptionManager.pushUndo("HUD anim"); np.anim_style = "slide"; WorldCaptionManager.saveNow(); }
            ImGuiBridge.sameLine();
            if (modeBtn("Fade", "fade".equals(np.anim_style))) { WorldCaptionManager.pushUndo("HUD anim"); np.anim_style = "fade"; WorldCaptionManager.saveNow(); }
            ImGuiBridge.sameLine();
            if (modeBtn("Instant", "none".equals(np.anim_style))) { WorldCaptionManager.pushUndo("HUD anim"); np.anim_style = "none"; WorldCaptionManager.saveNow(); }

            float[] dur = {(float) np.duration_sec};
            ImGuiBridge.setNextItemWidth(95f);
            if (ImGuiBridge.dragFloat("Stay (0=all)", dur, 0.2f)) {
                WorldCaptionManager.pushUndo("HUD duration");
                np.duration_sec = Math.max(0.0, Math.min(120.0, Math.round(dur[0] * 10.0) / 10.0));
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            float[] del = {(float) np.start_delay_sec};
            ImGuiBridge.setNextItemWidth(95f);
            if (ImGuiBridge.dragFloat("Delay (s)", del, 0.2f)) {
                WorldCaptionManager.pushUndo("HUD delay");
                np.start_delay_sec = Math.max(0.0, Math.min(60.0, Math.round(del[0] * 10.0) / 10.0));
                WorldCaptionManager.markDirty();
            }

            float[] ain = {(float) np.anim_in_sec};
            ImGuiBridge.setNextItemWidth(95f);
            if (ImGuiBridge.sliderFloat("In (s)", ain, 0.1f, 2.5f)) {
                WorldCaptionManager.pushUndo("HUD anim speed");
                np.anim_in_sec = Math.round(ain[0] * 20.0) / 20.0;
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.sameLine();
            float[] aout = {(float) np.anim_out_sec};
            ImGuiBridge.setNextItemWidth(95f);
            if (ImGuiBridge.sliderFloat("Out (s)", aout, 0.1f, 2.5f)) {
                WorldCaptionManager.pushUndo("HUD anim speed");
                np.anim_out_sec = Math.round(aout[0] * 20.0) / 20.0;
                WorldCaptionManager.markDirty();
            }

            // Custom Text Overrides
            ImGuiBridge.setNextItemWidth(145f);
            if (ImGuiBridge.inputText("Header (blank=hide)", npHeaderImStr)) {
                np.header_text = ImGuiBridge.getImString(npHeaderImStr);
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.setNextItemWidth(145f);
            if (ImGuiBridge.inputText("Title (blank=auto)", npTitleImStr)) {
                np.custom_title = ImGuiBridge.getImString(npTitleImStr).trim();
                WorldCaptionManager.markDirty();
            }
            ImGuiBridge.setNextItemWidth(145f);
            if (ImGuiBridge.inputText("Artist (blank=auto)", npArtistImStr)) {
                np.custom_artist = ImGuiBridge.getImString(npArtistImStr).trim();
                WorldCaptionManager.markDirty();
            }
        }
        ImGuiBridge.endChild();
    }

    private static float[] hexToRgb(String hex) {
        int v = 0xFFCC44;
        if (hex != null) {
            String s = hex.trim();
            if (s.startsWith("#")) s = s.substring(1);
            try { v = Integer.parseInt(s, 16) & 0xFFFFFF; } catch (NumberFormatException ignored) {}
        }
        return new float[]{((v >> 16) & 0xFF) / 255f, ((v >> 8) & 0xFF) / 255f, (v & 0xFF) / 255f};
    }

    private static String rgbToHex(float[] rgb) {
        int r = Math.max(0, Math.min(255, Math.round(rgb[0] * 255f)));
        int g = Math.max(0, Math.min(255, Math.round(rgb[1] * 255f)));
        int b = Math.max(0, Math.min(255, Math.round(rgb[2] * 255f)));
        return String.format(Locale.ROOT, "#%02X%02X%02X", r, g, b);
    }

    private static void drawLyricsSection(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                          int songStartTick, int curTick, int inWorldCount) {
        if (lyricSearchImStr == null) lyricSearchImStr = ImGuiBridge.newImString(128, "");
        if (!m.id.equals(lyricSearchSyncedSongId)) {
            lyricSearchSyncedSongId = m.id;
            ImGuiBridge.setImString(lyricSearchImStr, LyricsService.cleanSongQuery(m.name));
            lyricCandidates = java.util.Collections.emptyList();
            lyricStatusMsg = "";
            if (m.lyrics.isEmpty() && autoLyricAttemptedIds.add(m.id)) {
                autoFetchLyricsForSong(m, LyricsService.cleanSongQuery(m.name), true);
            }
        }

        // 1) Pinned Fetch / Load / Placement controls (stay visible while scrolling the lyrics list below!)
        ImGuiBridge.setNextItemWidth(175f);
        ImGuiBridge.inputText("##lyr_q", lyricSearchImStr);
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton(lyricSearching ? "Searching..." : "Auto-find synced")) {
            if (!lyricSearching) {
                String q = ImGuiBridge.getImString(lyricSearchImStr).trim();
                if (!q.isEmpty()) autoFetchLyricsForSong(m, q, true);
            }
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Load .lrc/.srt...")) {
            loadLyricsFileInApp(m);
        }

        if (!lyricStatusMsg.isEmpty()) {
            ImGuiBridge.textColored(0.55f, 0.90f, 0.65f, 1.0f, lyricStatusMsg);
        } else if (!m.lyric_source.isEmpty()) {
            ImGuiBridge.textColored(0.75f, 0.85f, 1.0f, 1.0f, "Loaded: " + m.lyric_source);
        }

        // LRCLIB search results (click any match to load!)
        List<LyricsService.Candidate> cands = lyricCandidates;
        if (cands != null && !cands.isEmpty()) {
            ImGuiBridge.text("Pick a match (duration + 1st lyric time):");
            int shown = Math.min(8, cands.size());
            for (int i = 0; i < shown; i++) {
                LyricsService.Candidate cand = cands.get(i);
                boolean picked = false;
                ImGuiBridge.pushID(61000 + i);
                if (ImGuiBridge.selectable(cand.displayLabel(), false)) {
                    List<SidecarData.LyricLine> parsed = cand.hasSynced()
                            ? LyricsService.parseLrc(cand.syncedLyrics)
                            : LyricsService.parsePlainTextEvenly(cand.plainLyrics, m.duration != null ? m.duration : cand.duration);
                    if (!parsed.isEmpty()) {
                        WorldCaptionManager.pushUndo("lyrics_load");
                        m.lyrics = parsed;
                        m.lyric_offset = 0.0;
                        m.lyric_source = cand.trackName + (cand.artistName.isEmpty() ? "" : (" - " + cand.artistName))
                                + (cand.hasSynced() ? " (synced)" : " (estimated)");
                        lyricCandidates = java.util.Collections.emptyList();
                        lyricStatusMsg = "Loaded " + parsed.size() + " lines! Click 'Put lyrics in 3D world' below.";
                        WorldCaptionManager.saveNow();
                        picked = true;
                    } else {
                        lyricStatusMsg = "That result had no usable lyrics.";
                    }
                }
                ImGuiBridge.popID();
                if (picked) break;
            }
        }

        // 2) Placement & Style options (pinned above scrollable lyrics list)
        if (!m.lyrics.isEmpty()) {
            ImGuiBridge.separator();
            ImGuiBridge.text("Place:");
            ImGuiBridge.sameLine();
            if (modeBtn("Along camera path", "camera_path".equals(lyricPlaceMode))) lyricPlaceMode = "camera_path";
            ImGuiBridge.sameLine();
            if (modeBtn("Where I'm looking", "spot".equals(lyricPlaceMode))) lyricPlaceMode = "spot";

            ImGuiBridge.text("Style:");
            for (int i = 0; i < LYRIC_STYLES.length; i++) {
                ImGuiBridge.sameLine();
                if (modeBtn(LYRIC_STYLES[i], LYRIC_STYLES[i].equals(lyricStylePreset))) lyricStylePreset = LYRIC_STYLES[i];
            }

            float[] fd = {lyricDistBlocks};
            ImGuiBridge.setNextItemWidth(74f);
            if (ImGuiBridge.sliderFloat("Dist", fd, 4.0f, 24.0f)) lyricDistBlocks = Math.round(fd[0] * 2.0f) / 2.0f;
            ImGuiBridge.sameLine();
            float[] fs = {lyricSize};
            ImGuiBridge.setNextItemWidth(74f);
            if (ImGuiBridge.sliderFloat("Size", fs, 0.6f, 4.5f)) lyricSize = Math.round(fs[0] * 10.0f) / 10.0f;
            ImGuiBridge.sameLine();
            float[] loff = {(float) m.lyric_offset};
            ImGuiBridge.setNextItemWidth(78f);
            if (ImGuiBridge.dragFloat("Sync(s)", loff, 0.05f)) {
                m.lyric_offset = Math.max(-120.0, Math.min(120.0, Math.round(loff[0] * 20.0) / 20.0));
                if (inWorldCount > 0) WorldCaptionManager.resyncSongLyrics(m, songStartTick);
                else WorldCaptionManager.markDirty();
            }
            if (Math.abs(m.lyric_offset) > 0.01) {
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Reset 0s")) {
                    WorldCaptionManager.pushUndo("lyrics_reset_sync");
                    m.lyric_offset = 0.0;
                    if (inWorldCount > 0) WorldCaptionManager.resyncSongLyrics(m, songStartTick);
                    WorldCaptionManager.saveNow();
                    lyricStatusMsg = "Reset lyric sync offset to 0.0s.";
                }
            }

            if (ImGuiBridge.button("Put lyrics in 3D world")) {
                int n = WorldCaptionManager.spawnLyricsInWorld(m, songStartTick, lyricPlaceMode, lyricStylePreset, lyricDistBlocks, lyricSize);
                lyricStatusMsg = n > 0
                        ? ("Placed " + n + " 3D lyric captions in the 'Lyrics' group! You can also edit or Mouse-Move any line in the Captions tab.")
                        : "No lyrics fell inside this clip's time range (check Start/Trim/Sync).";
            }
            if (inWorldCount > 0) {
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Re-sync timing")) {
                    int n = WorldCaptionManager.resyncSongLyrics(m, songStartTick);
                    lyricStatusMsg = "Re-synced timing on " + n + " placed lyric captions (positions kept!).";
                }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Remove from world")) {
                    int n = WorldCaptionManager.clearSongLyrics(m.id);
                    lyricStatusMsg = "Removed " + n + " lyric captions from world.";
                }
            }

            // 2b) Sync Flashback Keyframes with Lyrics bar
            double spdKf = Math.max(0.5, Math.min(2.0, m.speed));
            double clipEndKf = m.clip_length > 0.05 ? (m.offset + m.clip_length * spdKf) : Double.POSITIVE_INFINITY;
            java.util.List<Integer> inClipLyricTicks = new java.util.ArrayList<>();
            for (SidecarData.LyricLine ll : m.lyrics) {
                double endS = ll.end_sec > ll.start_sec ? ll.end_sec : (ll.start_sec + 3.5);
                double effS = ll.start_sec + m.lyric_offset;
                double effE = endS + m.lyric_offset;
                if (effE > m.offset + 0.05 && effS < clipEndKf - 0.05) {
                    inClipLyricTicks.add(WorldCaptionManager.lyricTickForSongSec(m, songStartTick, ll.start_sec));
                }
            }
            int[] lyricTickArr = inClipLyricTicks.stream().mapToInt(Integer::intValue).toArray();
            int[] existingKfTicks = FlashbackBridge.getKeyframeTicksForType(lyricKfType);

            ImGuiBridge.separator();
            if (ImGuiBridge.checkbox("Sync Keyframes to Lyrics##lyr_kf_bar", showLyricKfBar)) {
                showLyricKfBar = !showLyricKfBar;
            }
            if (showLyricKfBar) {
                ImGuiBridge.text("Key:");
                String[][] kfOpts = {
                        {"camera", "Cam"}, {"fov", "FOV"}, {"camera_shake", "Shake"},
                        {"speed", "Speed"}, {"freeze", "Freeze"}, {"time_of_day", "Time"}, {"all", "All"}
                };
                for (String[] opt : kfOpts) {
                    ImGuiBridge.sameLine();
                    if (modeBtn(opt[1] + "##lkf_" + opt[0], opt[0].equals(lyricKfType))) {
                        lyricKfType = opt[0];
                    }
                }

                if (ImGuiBridge.smallButton("< Prev Lyric")) {
                    int prev = -1;
                    for (int t : lyricTickArr) {
                        if (t < curTick - 2) prev = t;
                    }
                    if (prev >= 0) FlashbackBridge.goToTick(prev);
                    else lyricStatusMsg = "Already at or before the first lyric in this clip.";
                }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Next Lyric >")) {
                    int next = -1;
                    for (int t : lyricTickArr) {
                        if (t > curTick + 2) { next = t; break; }
                    }
                    if (next >= 0) FlashbackBridge.goToTick(next);
                    else lyricStatusMsg = "No later lyric lines in this clip.";
                }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Snap KFs -> Lyrics")) {
                    FlashbackBridge.KeyframeSyncResult r = FlashbackBridge.snapKeyframesToTicks(lyricKfType, lyricTickArr, 50);
                    lyricStatusMsg = r.message;
                }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Match KFs 1:1")) {
                    FlashbackBridge.KeyframeSyncResult r = FlashbackBridge.matchKeyframesOneToOne(lyricKfType, lyricTickArr);
                    lyricStatusMsg = r.message;
                }
                if (FlashbackBridge.hasKeyframeSyncUndo()) {
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("Undo KF Sync")) {
                        String err = FlashbackBridge.undoLastKeyframeSync();
                        lyricStatusMsg = err.isEmpty() ? "Undid last keyframe-to-lyric sync!" : err;
                    }
                }
            }

            // 3) Live synced preview list inside its own scroll pane so the controls above never scroll out of view!
            ImGuiBridge.beginChild("mcsm_lyrics_list", 0f, showBeatsOptional ? 130f : 0f, true);
            double spd = Math.max(0.5, Math.min(2.0, m.speed));
            double curElapsed = FlashbackBridge.realSecondsBetween(songStartTick, curTick);
            double curSongSec = m.offset + curElapsed * spd;
            double clipEndSongSec = m.clip_length > 0.05 ? (m.offset + m.clip_length * spd) : Double.POSITIVE_INFINITY;
            String clipSpanTxt = Double.isFinite(clipEndSongSec)
                    ? String.format(Locale.ROOT, "Clip %s->%s", fmtSecDec(m.offset), fmtSecDec(clipEndSongSec))
                    : String.format(Locale.ROOT, "Clip %s->end", fmtSecDec(m.offset));
            ImGuiBridge.textColored(0.70f, 0.86f, 1.0f, 1.0f,
                    String.format(Locale.ROOT, "Song @ %s  (%s) - click line to jump, '+KF' drops key, 'Pull' snaps nearest:",
                            curElapsed >= -0.05 ? fmtSecDec(Math.max(0.0, curSongSec)) : "before clip",
                            clipSpanTxt));
            for (int i = 0; i < m.lyrics.size(); i++) {
                SidecarData.LyricLine ll = m.lyrics.get(i);
                int lt = WorldCaptionManager.lyricTickForSongSec(m, songStartTick, ll.start_sec);
                double endSec = ll.end_sec > ll.start_sec ? ll.end_sec : (ll.start_sec + 3.5);
                int et = WorldCaptionManager.lyricTickForSongSec(m, songStartTick, endSec);
                boolean activeNow = curTick >= lt && curTick <= et;
                double effStart = ll.start_sec + m.lyric_offset;
                double effEnd = endSec + m.lyric_offset;
                boolean inClip = effEnd > m.offset + 0.05 && effStart < clipEndSongSec - 0.05;
                boolean hasSyncedKf = false;
                for (int kt : existingKfTicks) {
                    if (Math.abs(kt - lt) <= 1) { hasSyncedKf = true; break; }
                }
                ImGuiBridge.pushID(62000 + i);
                if (ImGuiBridge.smallButton("Sync")) {
                    double prevOff = m.lyric_offset;
                    double newOff = WorldCaptionManager.syncLyricLineToTick(m, songStartTick, ll.start_sec, curTick);
                    // Also keep continuation handoff in sync if it points to this song
                    MusicHandoff.Payload hNow = MusicHandoff.loadCached();
                    if (hNow != null && m.file != null && m.file.equalsIgnoreCase(hNow.file)) {
                        MusicHandoff.save(m, hNow.next_offset_sec, hNow.from_replay, hNow.from_replay_uuid);
                    }
                    boolean bigShift = Math.abs(newOff - prevOff) > 1.5 && inWorldCount > 0;
                    lyricStatusMsg = String.format(Locale.ROOT,
                            "Synced '%s' to playhead (Sync = %+.2fs)%s",
                            ll.text.length() > 26 ? ll.text.substring(0, 26) + "..." : ll.text,
                            newOff,
                            bigShift ? " — click 'Put lyrics in 3D world' to refresh lines in this clip!" : "!");
                }
                if (inClip) {
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("+KF")) {
                        triggerKeyframeAtLyricTick(lyricKfType, lt, ll.text);
                    }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("Pull")) {
                        FlashbackBridge.KeyframeSyncResult r = FlashbackBridge.pullNearestKeyframeToTick(lyricKfType, lt);
                        lyricStatusMsg = r.message;
                    }
                }
                if (hasSyncedKf) {
                    ImGuiBridge.sameLine();
                    ImGuiBridge.textColored(0.45f, 0.95f, 0.58f, 1.0f, "[KF]");
                }
                ImGuiBridge.sameLine();
                String row = String.format(Locale.ROOT, "[%s] %s", fmtSec(Math.max(0.0, effStart)), ll.text);
                if (activeNow) {
                    ImGuiBridge.textColored(1.0f, 0.88f, 0.30f, 1.0f, "> " + row);
                } else if (!inClip) {
                    ImGuiBridge.textColored(0.50f, 0.52f, 0.56f, 1.0f, row);
                } else if (ImGuiBridge.selectable(row, false)) {
                    FlashbackBridge.goToTick(lt);
                }
                ImGuiBridge.popID();
            }
            ImGuiBridge.endChild();
        } else {
            ImGuiBridge.textWrapped("Click 'Auto-find synced' to fetch synced lyrics automatically, or 'Load .lrc/.srt...' to pick a local lyrics file. Then place them directly in the 3D world along your camera path or at one spot!");
        }
    }

    private static void autoFetchLyricsForSong(SidecarData.MusicConfig m, String query, boolean autoLoadBest) {
        if (m == null) return;
        lyricSearching = true;
        final String cleanQ = (query == null || query.isBlank()) ? LyricsService.cleanSongQuery(m.name) : query.trim();
        final double durSec = m.duration != null ? m.duration : 0.0;
        lyricStatusMsg = "Auto-finding synced lyrics for '" + cleanQ + "'...";
        lyricCandidates = java.util.Collections.emptyList();
        AUDIO_WORKER.submit(() -> {
            try {
                // 1) Check for adjacent <song>.lrc / .srt right beside the audio file
                java.nio.file.Path adj = LyricsService.findAdjacentLyricsFile(m.file);
                if (adj != null) {
                    List<SidecarData.LyricLine> parsed = LyricsService.loadLocalFile(adj, durSec > 0 ? durSec : 180.0);
                    if (!parsed.isEmpty()) {
                        net.minecraft.client.Minecraft.getInstance().execute(() -> {
                            m.lyrics = parsed;
                            m.lyric_source = adj.getFileName().toString() + " (local)";
                            lyricStatusMsg = "Auto-loaded " + parsed.size() + " lines from " + adj.getFileName() + "!";
                            WorldCaptionManager.saveNow();
                        });
                        return;
                    }
                }
                // 2) Smart multi-strategy LRCLIB search (strips track numbers, tries artist+track, ranks by duration!)
                List<LyricsService.Candidate> found = LyricsService.smartSearch(cleanQ, durSec);
                lyricCandidates = found;
                if (found.isEmpty()) {
                    lyricStatusMsg = "No lyrics found for '" + cleanQ + "'. Try typing just the song title or load a .lrc/.srt file.";
                    return;
                }
                if (autoLoadBest) {
                    LyricsService.Candidate best = found.get(0);
                    List<SidecarData.LyricLine> parsed = best.hasSynced()
                            ? LyricsService.parseLrc(best.syncedLyrics)
                            : LyricsService.parsePlainTextEvenly(best.plainLyrics, durSec > 0 ? durSec : best.duration);
                    if (!parsed.isEmpty()) {
                        final String srcLabel = best.trackName
                                + (best.artistName.isEmpty() ? "" : (" - " + best.artistName))
                                + (best.hasSynced() ? " (synced)" : " (estimated)");
                        net.minecraft.client.Minecraft.getInstance().execute(() -> {
                            m.lyrics = parsed;
                            m.lyric_offset = 0.0;
                            m.lyric_source = srcLabel;
                            lyricStatusMsg = "Auto-loaded " + parsed.size() + " "
                                    + (best.hasSynced() ? "synced" : "estimated")
                                    + " lines (" + best.trackName + ")! Other matches below:";
                            WorldCaptionManager.saveNow();
                        });
                        return;
                    }
                }
                lyricStatusMsg = "Found " + found.size() + " match(es) — click one below:";
            } catch (Throwable t) {
                lyricStatusMsg = "Lyrics search failed: " + t.getMessage();
            } finally {
                lyricSearching = false;
            }
        });
    }

    private static void searchLyricsAsync(String query) {
        SidecarData.PanelDoc doc = WorldCaptionManager.getDoc();
        doc.normalize();
        autoFetchLyricsForSong(findSelectedSong(doc.songs), query, true);
    }

    private static void loadLyricsFileInApp(SidecarData.MusicConfig m) {
        lyricStatusMsg = "Choose a .lrc, .srt, or .txt lyrics file...";
        String initDir = (m.file != null && !m.file.isEmpty())
                ? java.nio.file.Path.of(m.file).getParent().toString()
                : System.getProperty("user.home", "");
        FlashbackBridge.openLyricsFileDialog(initDir).thenAccept(chosen -> {
            if (chosen == null || chosen.isBlank()) {
                lyricStatusMsg = "";
                return;
            }
            AUDIO_WORKER.submit(() -> {
                try {
                    java.nio.file.Path p = java.nio.file.Path.of(chosen);
                    List<SidecarData.LyricLine> parsed = LyricsService.loadLocalFile(p, m.duration != null ? m.duration : 180.0);
                    if (parsed.isEmpty()) {
                        lyricStatusMsg = "No lyric lines found in " + p.getFileName();
                    } else {
                        WorldCaptionManager.pushUndo("lyrics_load");
                        m.lyrics = parsed;
                        m.lyric_source = p.getFileName().toString();
                        lyricCandidates = java.util.Collections.emptyList();
                        lyricStatusMsg = "Loaded " + parsed.size() + " lines from " + p.getFileName();
                        WorldCaptionManager.saveNow();
                    }
                } catch (Throwable t) {
                    lyricStatusMsg = "Could not read lyrics file: " + t.getMessage();
                }
            });
        });
    }

    private static String fmtSec(double sec) {
        int s = Math.max(0, (int) Math.floor(sec));
        return String.format(Locale.ROOT, "%d:%02d", s / 60, s % 60);
    }

    private static String fmtSecDec(double sec) {
        double clamped = Math.max(0.0, sec);
        int mins = (int) (clamped / 60.0);
        double rem = clamped - mins * 60.0;
        return String.format(Locale.ROOT, "%d:%04.1f", mins, rem);
    }

    private static SidecarData.MusicConfig findSelectedSong(List<SidecarData.MusicConfig> songs) {
        if (songs == null || songs.isEmpty()) {
            selectedSongId = "";
            return null;
        }
        for (SidecarData.MusicConfig s : songs) {
            if (s.id.equals(selectedSongId)) return s;
        }
        selectedSongId = songs.get(0).id;
        return songs.get(0);
    }

    /** Full Pick & Suggest Music Library browser directly inside Flashback's floating MCSM window. */
    private static void drawMusicLibrarySection(SidecarData.PanelDoc doc, SidecarData.MusicConfig selectedSong, boolean expandedHeight) {
        ImGuiBridge.separator();
        if (libSearchImStr == null) libSearchImStr = ImGuiBridge.newImString(128, "");

        String autoVibe = MusicLibrary.detectSceneVibe(doc);
        String effVibe = "auto".equals(libVibeMode) ? autoVibe : libVibeMode;
        String qText = ImGuiBridge.getImString(libSearchImStr).trim();

        // Row 1: Search + Clear + Refresh + Status
        ImGuiBridge.text("Search:");
        ImGuiBridge.sameLine();
        ImGuiBridge.setNextItemWidth(185f);
        ImGuiBridge.inputText("##mcsm_lib_search", libSearchImStr);
        if (!qText.isEmpty()) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Clr")) {
                ImGuiBridge.setImString(libSearchImStr, "");
                qText = "";
                libPage = 0;
            }
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton(MusicLibrary.isLoading() ? "Loading..." : "Refresh Lib")) {
            MusicLibrary.reloadAsync();
        }
        if (MusicLibrary.isPreviewPlaying()) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Stop Prev")) MusicLibrary.stopPreview();
        }
        ImGuiBridge.sameLine();
        float[] pvol = {MusicLibrary.getPreviewVolumePct()};
        ImGuiBridge.setNextItemWidth(76f);
        if (ImGuiBridge.sliderFloat("Prev Vol##lib_pvol", pvol, 0.0f, 100.0f)) {
            MusicLibrary.setPreviewVolumePct(pvol[0]);
        }

        // Row 2: Scene Vibe pills (Auto-detected + All + 7 cinematic vibes — matches Desktop Pick / Suggest!)
        ImGuiBridge.text("Vibe:");
        ImGuiBridge.sameLine();
        if (modeBtn("Auto (" + MusicLibrary.vibeDisplayName(autoVibe) + ")", "auto".equals(libVibeMode))) {
            libVibeMode = "auto"; libPage = 0;
        }
        ImGuiBridge.sameLine();
        if (modeBtn("All", "all".equals(libVibeMode))) { libVibeMode = "all"; libPage = 0; }
        for (int i = 0; i < MusicLibrary.VIBE_IDS.length; i++) {
            ImGuiBridge.sameLine();
            String vid = MusicLibrary.VIBE_IDS[i];
            if (modeBtn(MusicLibrary.VIBE_LABELS[i], vid.equals(libVibeMode))) {
                libVibeMode = vid; libPage = 0;
            }
        }

        // Row 3: Category pills (left-click = filter, right-click = hide/unhide!) + Hide Cats drawer
        List<String> cats = MusicLibrary.getCategories();
        ImGuiBridge.text("Cat:");
        for (int i = 0; i < Math.min(cats.size(), 9); i++) {
            ImGuiBridge.sameLine();
            String cat = cats.get(i);
            boolean isAll = "All".equalsIgnoreCase(cat);
            boolean isHid = !isAll && MusicLibrary.isCategoryHidden(cat);
            String pillLbl = isHid ? ("~" + cat + " (off)") : cat;
            if (modeBtn(pillLbl + "##lib_cat_" + i, cat.equalsIgnoreCase(libCategory))) {
                libCategory = cat; libPage = 0;
            }
            if (!isAll && ImGuiBridge.isItemHovered() && ImGuiBridge.isMouseClicked(1)) {
                MusicLibrary.toggleCategoryHidden(cat);
                if (cat.equalsIgnoreCase(libCategory) && MusicLibrary.isCategoryHidden(cat)) {
                    libCategory = "All";
                }
                libPage = 0;
            }
            if (!isAll) {
                ImGuiBridge.tooltip(isHid
                        ? (cat + " is HIDDEN from 'All'. Left-click to peek, or Right-click to show again.")
                        : ("Left-click to filter to " + cat + " · Right-click to HIDE " + cat + " from 'All'."));
            }
        }
        int hidCnt = MusicLibrary.getHiddenCategoryCount();
        ImGuiBridge.sameLine();
        String hcLbl = (showHideCats ? "[Hide Cats]" : (hidCnt > 0 ? ("Hide (" + hidCnt + ")") : "Hide Cats")) + "##lib_hc_btn";
        if (ImGuiBridge.smallButton(hcLbl)) {
            showHideCats = !showHideCats;
        }
        if (showHideCats) {
            ImGuiBridge.textColored(0.95f, 0.78f, 0.40f, 1.0f, "Hide from All:");
            for (int i = 0; i < Math.min(cats.size(), 9); i++) {
                String cat = cats.get(i);
                if ("All".equalsIgnoreCase(cat)) continue;
                ImGuiBridge.sameLine();
                boolean isHid = MusicLibrary.isCategoryHidden(cat);
                if (ImGuiBridge.checkbox(cat + "##lib_hchk_" + i, isHid)) {
                    MusicLibrary.toggleCategoryHidden(cat);
                    if (cat.equalsIgnoreCase(libCategory) && MusicLibrary.isCategoryHidden(cat)) {
                        libCategory = "All";
                    }
                    libPage = 0;
                }
            }
            if (hidCnt > 0) {
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Show All##lib_hc_clr")) {
                    MusicLibrary.clearHiddenCategories();
                    libPage = 0;
                }
            }
        }
        ImGuiBridge.text("YouTube:");
        ImGuiBridge.sameLine();
        if (modeBtn("Hide Blocked", "hide_blocked".equals(libYtFilter))) { libYtFilter = "hide_blocked"; libPage = 0; }
        ImGuiBridge.sameLine();
        if (modeBtn("Safe Only", "safe_only".equals(libYtFilter))) { libYtFilter = "safe_only"; libPage = 0; }
        ImGuiBridge.sameLine();
        if (modeBtn("Safe+Claimed", "safe_claimed".equals(libYtFilter))) { libYtFilter = "safe_claimed"; libPage = 0; }
        ImGuiBridge.sameLine();
        if (modeBtn("All YT", "all".equals(libYtFilter))) { libYtFilter = "all"; libPage = 0; }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Favs", libFavOnly)) { libFavOnly = !libFavOnly; libPage = 0; }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Inst", libInstOnly)) { libInstOnly = !libInstOnly; libPage = 0; }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Unused", libUnusedOnly)) { libUnusedOnly = !libUnusedOnly; libPage = 0; }

        // Row 4: Sort pills + Asc/Desc flip
        ImGuiBridge.text("Sort:");
        String[][] sorts = {
                {"match", "Best Match"}, {"title", "Title"}, {"youtube", "YouTube"},
                {"vibe", "Vibe"}, {"bpm", "BPM"}, {"length", "Len"}, {"category", "Category"}
        };
        for (String[] s : sorts) {
            ImGuiBridge.sameLine();
            if (modeBtn(s[1], s[0].equals(libSortMode))) {
                if (s[0].equals(libSortMode)) libSortAsc = !libSortAsc;
                else {
                    libSortMode = s[0];
                    libSortAsc = !("match".equals(s[0]) || "bpm".equals(s[0]) || "length".equals(s[0]));
                }
                libPage = 0;
            }
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton(libSortAsc ? "Asc" : "Desc")) {
            libSortAsc = !libSortAsc;
            libPage = 0;
        }

        // Recompute filtered + sorted list only when a filter/sort/index changes (0 per-frame GC!)
        java.util.Set<String> usedInReplay = new java.util.HashSet<>();
        for (SidecarData.MusicConfig s : doc.songs) {
            if (s.file != null && !s.file.isEmpty()) {
                usedInReplay.add(s.file.replace('/', '\\').toLowerCase(Locale.ROOT));
                usedInReplay.add(java.nio.file.Path.of(s.file).getFileName().toString().toLowerCase(Locale.ROOT));
            }
        }
        String nextKey = MusicLibrary.getRevision() + "|" + qText + "|" + libVibeMode + "|" + autoVibe + "|"
                + libCategory + "|" + libYtFilter + "|" + libFavOnly + "|" + libInstOnly + "|" + libUnusedOnly + "|"
                + usedInReplay.size() + "|" + libSortMode + "|" + libSortAsc;
        if (!nextKey.equals(libCacheKey)) {
            libCacheKey = nextKey;
            libFiltered = MusicLibrary.query(
                    qText, libVibeMode, autoVibe, libCategory, libYtFilter,
                    libFavOnly, libInstOnly, libUnusedOnly, usedInReplay, libSortMode, libSortAsc);
            int maxPage = Math.max(0, (libFiltered.size() - 1) / LIB_PAGE_SIZE);
            if (libPage > maxPage) libPage = maxPage;
        }

        // Summary + Pagination row
        int totalMatch = libFiltered.size();
        int totalPages = Math.max(1, (totalMatch + LIB_PAGE_SIZE - 1) / LIB_PAGE_SIZE);
        int startIdx = Math.min(totalMatch, libPage * LIB_PAGE_SIZE);
        int endIdx = Math.min(totalMatch, startIdx + LIB_PAGE_SIZE);
        ImGuiBridge.textColored(0.72f, 0.82f, 0.95f, 1.0f,
                String.format(Locale.ROOT, "Showing %d-%d of %d matching (%d indexed)",
                        totalMatch == 0 ? 0 : startIdx + 1, endIdx, totalMatch, MusicLibrary.getTotalCount()));
        if (totalPages > 1) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("< Prev") && libPage > 0) libPage--;
            ImGuiBridge.sameLine();
            ImGuiBridge.text(String.format(Locale.ROOT, "%d/%d", libPage + 1, totalPages));
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Next >") && libPage + 1 < totalPages) libPage++;
        }
        String pStat = MusicLibrary.getPreviewStatus();
        if (!pStat.isEmpty()) {
            ImGuiBridge.sameLine();
            ImGuiBridge.textColored(0.45f, 0.92f, 0.62f, 1.0f, "| " + pStat);
        }
        if (MusicLibrary.isPreviewPlaying()) {
            double pPos = MusicLibrary.getPreviewPositionSec();
            double pDur = MusicLibrary.getPreviewDurationSec();
            if (ImGuiBridge.smallButton("-15s##lib_sk_m")) {
                MusicLibrary.seekPreview(Math.max(0.0, pPos - 15.0));
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+15s##lib_sk_p")) {
                MusicLibrary.seekPreview(pPos + 15.0);
            }
            if (pDur > 1.0) {
                ImGuiBridge.sameLine();
                float[] seekArr = {(float) pPos};
                ImGuiBridge.setNextItemWidth(160f);
                if (ImGuiBridge.sliderFloat(
                        String.format(Locale.ROOT, "%s / %s##lib_seek", fmtSecDec(pPos), fmtSecDec(pDur)),
                        seekArr, 0.0f, (float) pDur)
                        && Math.abs(seekArr[0] - pPos) >= 0.75) {
                    MusicLibrary.seekPreview(seekArr[0]);
                }
            } else {
                ImGuiBridge.sameLine();
                ImGuiBridge.text(fmtSecDec(pPos));
            }
        }

        // Scrollable song list
        float listH = expandedHeight ? 320f : 230f;
        ImGuiBridge.beginChild("mcsm_music_library_list", 0f, listH, true);
        try {
            if (MusicLibrary.isLoading() && totalMatch == 0) {
                ImGuiBridge.text("Loading music library from %APPDATA%\\mcsm\\music_index.json...");
            } else if (MusicLibrary.getTotalCount() == 0) {
                ImGuiBridge.textWrapped(MusicLibrary.getStatusMsg().isEmpty()
                        ? "No indexed music found yet. Open MCSM Desktop -> Suggest Music or Copyright Test once to scan your music folder, then click 'Refresh Lib'."
                        : MusicLibrary.getStatusMsg());
            } else if (totalMatch == 0) {
                ImGuiBridge.textWrapped("No songs match these filters. Try clearing Search or switching Vibe / Category / YouTube filter.");
            } else {
                String curPrev = MusicLibrary.getPreviewTrackPath();
                for (int i = startIdx; i < endIdx; i++) {
                    MusicLibrary.Track tr = libFiltered.get(i);
                    ImGuiBridge.pushID(70000 + i);

                    if (ImGuiBridge.smallButton("+Add")) {
                        if (!audioRendering) {
                            MusicLibrary.stopPreview();
                            importSongFromPath(doc, java.nio.file.Path.of(tr.path), null, 0.0);
                        }
                    }
                    ImGuiBridge.sameLine();
                    if (tr.dropSec > 4.0) {
                        if (ImGuiBridge.smallButton("+Drop")) {
                            if (!audioRendering) {
                                MusicLibrary.stopPreview();
                                importSongFromPath(doc, java.nio.file.Path.of(tr.path), null, Math.max(0.0, tr.dropSec - 5.0));
                            }
                        }
                        ImGuiBridge.sameLine();
                    }
                    if (selectedSong != null) {
                        if (ImGuiBridge.smallButton("Rep")) {
                            if (!audioRendering) {
                                MusicLibrary.stopPreview();
                                importSongFromPath(doc, java.nio.file.Path.of(tr.path), selectedSong, 0.0);
                            }
                        }
                        ImGuiBridge.sameLine();
                    }
                    boolean isPrevThis = tr.path.equals(curPrev) && MusicLibrary.isPreviewPlaying();
                    if (ImGuiBridge.smallButton(isPrevThis ? "Stop" : "Play")) {
                        if (isPrevThis) MusicLibrary.stopPreview();
                        else MusicLibrary.previewTrack(tr, false);
                    }
                    ImGuiBridge.sameLine();
                    if (tr.dropSec > 4.0) {
                        if (ImGuiBridge.smallButton("Drop")) {
                            MusicLibrary.previewTrack(tr, true);
                        }
                        ImGuiBridge.sameLine();
                    }
                    if (ImGuiBridge.smallButton(tr.favorite ? "*" : ".")) {
                        MusicLibrary.toggleFavorite(tr);
                    }
                    ImGuiBridge.sameLine();

                    // Colored YouTube Safety tag
                    float yr = 0.62f, yg = 0.66f, yb = 0.72f;
                    if ("safe".equals(tr.ytStatus)) { yr = 0.35f; yg = 0.90f; yb = 0.50f; }
                    else if ("claimed".equals(tr.ytStatus)) { yr = 0.96f; yg = 0.80f; yb = 0.30f; }
                    else if ("region_blocked".equals(tr.ytStatus)) { yr = 0.98f; yg = 0.58f; yb = 0.24f; }
                    else if ("blocked".equals(tr.ytStatus)) { yr = 0.96f; yg = 0.34f; yb = 0.34f; }
                    ImGuiBridge.textColored(yr, yg, yb, 1.0f, tr.ytShortTag());
                    ImGuiBridge.sameLine();

                    String titleCut = tr.title.length() > 34 ? tr.title.substring(0, 33) + "..." : tr.title;
                    String matchBit = !"all".equals(effVibe)
                            ? String.format(Locale.ROOT, "%2.0f%% ", tr.matchScore(effVibe)) : "";
                    String meta = String.format(Locale.ROOT, "%s%s  [%s | %s | %.0f BPM | %s]",
                            matchBit,
                            titleCut,
                            tr.category,
                            MusicLibrary.vibeDisplayName(tr.topVibe),
                            tr.bpm,
                            fmtSec(tr.durationSec));
                    if (ImGuiBridge.selectable(meta, isPrevThis)) {
                        if (isPrevThis) MusicLibrary.stopPreview();
                        else MusicLibrary.previewTrack(tr, false);
                    }
                    // Detailed hover tooltip with artist, folder, drop timestamp & exact region-blocked countries!
                    String ytFull = switch (tr.ytStatus) {
                        case "safe" -> "Safe on YouTube";
                        case "claimed" -> "Claimed (OK to use)" + (tr.ytNote.isEmpty() ? "" : " - " + tr.ytNote);
                        case "region_blocked" -> "Region-Blocked: " + (tr.ytNote.isEmpty() ? "Some territories" : tr.ytNote);
                        case "blocked" -> "BLOCKED worldwide on YouTube";
                        default -> "Untested on YouTube";
                    };
                    String tip = tr.title
                            + (tr.artist.isEmpty() ? "" : ("\nArtist: " + tr.artist))
                            + "\nCategory: " + tr.category + (tr.folder.isEmpty() ? "" : (" (" + tr.folder + ")"))
                            + String.format(Locale.ROOT, "\nVibe: %s (%.0f%% match) | %.0f BPM | %s%s",
                                    MusicLibrary.vibeDisplayName(tr.topVibe), tr.matchScore(effVibe), tr.bpm, fmtSec(tr.durationSec),
                                    tr.dropSec > 2.0 ? (" | Drop @ " + (tr.customDrop ? "*" : "") + fmtSec(tr.dropSec)) : "")
                            + "\nYouTube: " + ytFull
                            + "\nClick row to preview · Click +Add to attach directly to Flashback timeline";
                    ImGuiBridge.tooltip(tip);

                    ImGuiBridge.popID();
                }
            }
        } finally {
            ImGuiBridge.endChild();
        }
        ImGuiBridge.separator();
    }

    private static void chooseSongInApp(SidecarData.PanelDoc doc, SidecarData.MusicConfig replaceTarget) {
        timelineAudioMsg = "Choose a song file in the dialog...";
        String initDir = (replaceTarget != null && replaceTarget.file != null && !replaceTarget.file.isEmpty())
                ? java.nio.file.Path.of(replaceTarget.file).getParent().toString()
                : (doc.music != null && doc.music.file != null && !doc.music.file.isEmpty()
                   ? java.nio.file.Path.of(doc.music.file).getParent().toString()
                   : System.getProperty("user.home", ""));
        FlashbackBridge.openAudioFileDialog(initDir).thenAccept(picked -> {
            if (picked == null || picked.isBlank()) {
                timelineAudioMsg = "";
                return;
            }
            importSongFromPath(doc, java.nio.file.Path.of(picked), replaceTarget, 0.0);
        });
    }

    private static void importSongFromPath(SidecarData.PanelDoc doc, java.nio.file.Path srcPath,
                                           SidecarData.MusicConfig replaceTarget, double initialOffsetSec) {
        audioRendering = true;
        timelineAudioMsg = "Importing " + srcPath.getFileName() + "...";
        final java.nio.file.Path audioDir = FlashbackBridge.mcsmDir().resolve("audio");
        AUDIO_WORKER.execute(() -> {
            try {
                SidecarData.MusicConfig cfg = AudioProcessor.importSongFile(srcPath, audioDir);
                if (initialOffsetSec > 0.05) {
                    cfg.offset = Math.round(initialOffsetSec * 10.0) / 10.0;
                }
                // Auto-level newly imported songs so every track starts at one consistent loudness!
                ExportHelper.Config ecfg = ExportHelper.loadConfig();
                if (ecfg != null && ecfg.auto_level_new_songs) {
                    AudioProcessor.LoudnessProfile lp = AudioProcessor.measureLoudnessSync(cfg);
                    if (lp != null) {
                        cfg.measured_rms_db = lp.srcRmsDb;
                        cfg.measured_peak_db = lp.srcPeakDb;
                        AudioProcessor.enableAutoNormalizeIfNeeded(lp, cfg, ecfg.auto_level_target_db);
                        cfg.volume = AudioProcessor.recommendedGainForTarget(lp, cfg, ecfg.auto_level_target_db);
                    }
                }
                net.minecraft.client.Minecraft.getInstance().execute(() -> {
                    WorldCaptionManager.pushUndo("add_song");
                    if (replaceTarget != null) {
                        cfg.id = replaceTarget.id;
                        cfg.track_name = replaceTarget.track_name;
                        int idx = doc.songs.indexOf(replaceTarget);
                        if (idx >= 0) doc.songs.set(idx, cfg);
                        else doc.songs.add(cfg);
                    } else {
                        cfg.id = java.util.UUID.randomUUID().toString().substring(0, 8);
                        String baseTrack = doc.songs.isEmpty()
                                ? "mcsm music"
                                : SidecarData.PanelDoc.makeTrackName(cfg.name, cfg.id);
                        String uniqueTrack = baseTrack;
                        int n = 2;
                        while (trackNameInUse(doc.songs, uniqueTrack)) {
                            uniqueTrack = baseTrack + " #" + (n++);
                        }
                        cfg.track_name = uniqueTrack;
                        doc.songs.add(cfg);
                    }
                    doc.music = doc.songs.isEmpty() ? null : doc.songs.get(0);
                    selectedSongId = cfg.id;
                    WorldCaptionManager.saveNow();

                    int tick = (replaceTarget == null && doc.songs.size() > 1)
                            ? FlashbackBridge.currentTick()
                            : FlashbackBridge.tickForVideoSeconds(0.0);
                    renderAndPlaceOnTimeline(doc, cfg, tick, true, false);
                    autoLyricAttemptedIds.add(cfg.id);
                    autoFetchLyricsForSong(cfg, LyricsService.cleanSongQuery(cfg.name), true);
                });
            } catch (Throwable t) {
                timelineAudioMsg = "Could not load song: " + t.getMessage();
                audioRendering = false;
            }
        });
    }

    private static boolean trackNameInUse(List<SidecarData.MusicConfig> songs, String name) {
        for (SidecarData.MusicConfig s : songs) {
            if (name.equals(s.track_name)) return true;
        }
        return false;
    }

    private static void nudgeMsg(String err, String okLabel) {
        timelineAudioMsg = err.isEmpty() ? ("Nudged: " + okLabel) : err;
    }

    /** Perceptual audio taper: maps linear gain [0..1] <-> smooth slider [0..100%] (gain = (pct/100)^2.5). */
    private static float gainToSliderPct(double gain) {
        double g = Math.max(0.0, Math.min(1.0, gain));
        return (float) (Math.round(Math.pow(g, 1.0 / 2.5) * 100.0 * 2.0) / 2.0);
    }

    private static double sliderPctToGain(float pct) {
        double p = Math.max(0.0, Math.min(100.0, pct)) / 100.0;
        if (p <= 0.001) return 0.0;
        return Math.round(Math.pow(p, 2.5) * 10000.0) / 10000.0;
    }

    private static void scheduleAutoApply(String songId) {
        pendingAutoApplySongId = songId;
        pendingAutoApplyAtMs = System.currentTimeMillis() + 450L;
    }

    private static void setVolumeNow(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                     boolean onTimeline, int primaryTick, float pct) {
        WorldCaptionManager.pushUndo("Set volume " + Math.round(pct) + "%");
        m.volume = sliderPctToGain(pct);
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        if (!audioRendering && FlashbackBridge.isTimelineAudioSupported()) {
            if (onTimeline) renderAndPlaceOnTimeline(doc, m, 0, true, true);
            else renderAndPlaceOnTimeline(doc, m, primaryTick, true, false);
        }
    }

    private static void equaliseVolumeToTarget(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                               AudioProcessor.LoudnessProfile lp,
                                               boolean onTimeline, int primaryTick, double targetDb) {
        if (lp == null) return;
        WorldCaptionManager.pushUndo(String.format(Locale.ROOT, "Equalise to %.0f dB", targetDb));
        m.measured_rms_db = lp.srcRmsDb;
        m.measured_peak_db = lp.srcPeakDb;
        AudioProcessor.enableAutoNormalizeIfNeeded(lp, m, targetDb);
        m.volume = AudioProcessor.recommendedGainForTarget(lp, m, targetDb);
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        timelineAudioMsg = String.format(Locale.ROOT, "Equalised to %.0f dB (Vol %.0f%%)", targetDb, gainToSliderPct(m.volume));
        if (!audioRendering && FlashbackBridge.isTimelineAudioSupported()) {
            if (onTimeline) renderAndPlaceOnTimeline(doc, m, 0, true, true);
            else renderAndPlaceOnTimeline(doc, m, primaryTick, true, false);
        }
    }

    /** Measures & gain-matches EVERY song in the current replay to {@code targetDb} in 1 click! */
    private static void equaliseAllSongsToTarget(SidecarData.PanelDoc doc, double targetDb) {
        if (doc == null || doc.songs == null || doc.songs.isEmpty() || audioRendering) return;
        ExportHelper.Config ecfg = ExportHelper.loadConfig();
        ecfg.auto_level_target_db = targetDb;
        ExportHelper.saveConfig(ecfg);

        audioRendering = true;
        timelineAudioMsg = String.format(Locale.ROOT, "Matching all %d songs to %.0f dB...", doc.songs.size(), targetDb);
        WorldCaptionManager.pushUndo(String.format(Locale.ROOT, "Equalise all songs to %.0f dB", targetDb));
        final java.util.List<SidecarData.MusicConfig> snapshot = new java.util.ArrayList<>(doc.songs);
        final java.nio.file.Path audioDir = FlashbackBridge.mcsmDir().resolve("audio");
        AUDIO_WORKER.execute(() -> {
            int done = 0;
            java.util.List<String> errs = new java.util.ArrayList<>();
            java.util.List<java.nio.file.Path> renderedPaths = new java.util.ArrayList<>();
            java.util.List<SidecarData.MusicConfig> updatedSongs = new java.util.ArrayList<>();
            for (SidecarData.MusicConfig s : snapshot) {
                if (s == null) continue;
                try {
                    AudioProcessor.LoudnessProfile lp = AudioProcessor.measureLoudnessSync(s);
                    if (lp != null) {
                        s.measured_rms_db = lp.srcRmsDb;
                        s.measured_peak_db = lp.srcPeakDb;
                        AudioProcessor.enableAutoNormalizeIfNeeded(lp, s, targetDb);
                        s.volume = AudioProcessor.recommendedGainForTarget(lp, s, targetDb);
                    }
                    java.nio.file.Path outWav = AudioProcessor.renderProcessedWav(s, audioDir, doc.replay + "-" + s.id);
                    s.timeline_file = outWav.toAbsolutePath().toString();
                    renderedPaths.add(outWav);
                    updatedSongs.add(s);
                    done++;
                } catch (Throwable t) {
                    errs.add((s.name != null ? s.name : s.id) + ": " + t.getMessage());
                }
            }
            final int fDone = done;
            net.minecraft.client.Minecraft.getInstance().execute(() -> {
                try {
                    for (int i = 0; i < updatedSongs.size(); i++) {
                        SidecarData.MusicConfig s = updatedSongs.get(i);
                        String pathStr = renderedPaths.get(i).toAbsolutePath().toString();
                        String tr = (s.track_name == null || s.track_name.isEmpty()) ? "mcsm music" : s.track_name;
                        if (FlashbackBridge.isTimelineAudioSupported()) {
                            FlashbackBridge.updateAudioPathOnTrack(tr, pathStr);
                        }
                        TimelineMusicOverlay.invalidateDurationCache(pathStr);
                        MusicPlayer.invalidateCachedFile(pathStr);
                    }
                    WorldCaptionManager.saveNow();
                    if (live1xPreviewOn) {
                        ensureLive1xTracksMuted(doc);
                        MusicPlayer.preloadAll(collectSongWavs(doc));
                    } else {
                        MusicPlayer.warmCacheBackground(collectSongWavs(doc));
                    }
                    timelineAudioMsg = errs.isEmpty()
                            ? String.format(Locale.ROOT, "Matched all %d songs to %.0f dB!", fDone, targetDb)
                            : ("Matched " + fDone + " songs (" + errs.size() + " warning: " + errs.get(0) + ")");
                    camKeyToast = timelineAudioMsg;
                    camKeyToastUntilMs = System.currentTimeMillis() + 3200L;
                } finally {
                    audioRendering = false;
                }
            });
        });
    }

    private static void applyPreset(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                    boolean onTimeline, int primaryTick,
                                    double vol, double fin, double fout,
                                    double bass, double mid, double treble, double speed,
                                    String muffle, double reverb, boolean norm) {
        WorldCaptionManager.pushUndo("Apply audio preset");
        m.volume = vol; m.fade_in = fin; m.fade_out = fout;
        m.bass = bass; m.mid = mid; m.treble = treble;
        m.speed = speed; m.muffle = muffle; m.reverb = reverb; m.normalize = norm;
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        if (!audioRendering && FlashbackBridge.isTimelineAudioSupported()) {
            if (onTimeline) renderAndPlaceOnTimeline(doc, m, 0, true, true);
            else renderAndPlaceOnTimeline(doc, m, primaryTick, true, false);
        }
    }

    /**
     * Drawn right inside Flashback's native AudioKeyframe right-click popup (via {@code FlashbackAudioPopupMixin}),
     * giving instant 1-click Cut Before/After Playhead, Split, Fit to Export, Move, Volume, Fades, and Ducking!
     */
    public static void renderAudioPopupExtrasSafely(Object audioKeyframe) {
        if (disabled) return;
        try {
            if (!ImGuiBridge.ensureInit() || !FlashbackBridge.isReplayOpen()) return;
            WorldCaptionManager.ensureReplayLoaded();
            SidecarData.PanelDoc doc = WorldCaptionManager.getDoc();
            doc.normalize();
            List<SidecarData.MusicConfig> songs = doc.songs;

            FlashbackBridge.AudioClipInfo info = FlashbackBridge.findAudioClipInfo(audioKeyframe);
            if (info == null) return;
            int curTick = FlashbackBridge.currentTick();
            int clipStartTick = info.startTick;

            SidecarData.MusicConfig matched = matchSongForAudioClip(songs, info);

            ImGuiBridge.separator();
            ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f,
                    "MCSM Audio Tools  (Playhead: " + fmtTick(curTick) + ")");

            if (matched == null) {
                ImGuiBridge.textColored(0.80f, 0.80f, 0.85f, 1.0f, "Added outside MCSM — adopt to unlock Cut / Fade / Vol:");
                if (ImGuiBridge.smallButton("Adopt into MCSM")) {
                    if (!info.path.isEmpty() && java.nio.file.Files.isRegularFile(java.nio.file.Path.of(info.path))) {
                        SidecarData.MusicConfig nm = new SidecarData.MusicConfig();
                        nm.id = java.util.UUID.randomUUID().toString().replace("-", "").substring(0, 8);
                        nm.file = info.path;
                        nm.wav = info.path;
                        nm.timeline_file = info.path;
                        nm.name = java.nio.file.Path.of(info.path).getFileName().toString();
                        String baseTr = !info.trackName.isEmpty() ? info.trackName : SidecarData.PanelDoc.makeTrackName(nm.name, nm.id);
                        String uniqTr = baseTr;
                        int n = 2;
                        while (trackNameInUse(songs, uniqTr)) uniqTr = baseTr + " #" + (n++);
                        nm.track_name = uniqTr;
                        nm.volume = 0.22;
                        nm.normalizeFields();
                        songs.add(nm);
                        if (doc.music == null) doc.music = nm;
                        selectedSongId = nm.id;
                        WorldCaptionManager.saveNow();
                        timelineAudioMsg = "Adopted '" + nm.name + "' into MCSM!";
                    }
                }
                return;
            }

            matched.normalizeFields();
            final SidecarData.MusicConfig m = matched;
            final String track = m.track_name;
            final double clipRelSec = Math.max(0.0, FlashbackBridge.realSecondsBetween(clipStartTick, curTick));

            ImGuiBridge.text("Song: " + m.name);

            // 1) Cut & Trim (all auto-apply immediately!)
            ImGuiBridge.textColored(1.0f, 0.86f, 0.40f, 1.0f, "Cut & Trim:");
            if (ImGuiBridge.smallButton(audioRendering ? "Working..." : "Cut BEFORE playhead")) {
                if (!audioRendering) cutBeforePlayhead(doc, m, clipStartTick, curTick);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Cut AFTER playhead")) {
                if (!audioRendering) cutAfterPlayhead(doc, m, clipStartTick, curTick);
            }
            if (ImGuiBridge.smallButton("Split in 2 at playhead")) {
                if (!audioRendering) splitAtPlayhead(doc, m, clipStartTick, curTick);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Split -> next clip")) {
                if (!audioRendering) splitAndSendToNextClip(doc, m, clipStartTick, curTick);
            }
            if (ImGuiBridge.smallButton("Fit Export (In->Out)")) {
                if (!audioRendering) fitClipToExport(doc, m, clipStartTick);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Send rest -> next clip")) {
                sendRestToNextClip(doc, m, clipStartTick, curTick);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Uncut full")) {
                if (!audioRendering) uncutFullSong(doc, m, true, clipStartTick);
            }
            if (m.offset > 0.05 || m.clip_length > 0.05 || m.last_split_sec > 0.05) {
                ImGuiBridge.textColored(0.65f, 0.85f, 1.0f, 1.0f, "Add Back / Re-attach (from full audio):");
                boolean prevBtn = false;
                if (m.offset > 0.05) {
                    if (ImGuiBridge.smallButton("+5s start")) { if (!audioRendering) addBackStart(doc, m, clipStartTick, 5.0); }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("+ Add back start")) { if (!audioRendering) addBackStart(doc, m, clipStartTick, -1.0); }
                    prevBtn = true;
                }
                if (m.clip_length > 0.05) {
                    if (prevBtn) ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("+5s end")) { if (!audioRendering) addBackEnd(doc, m, clipStartTick, 5.0); }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("+ Add back end")) { if (!audioRendering) addBackEnd(doc, m, clipStartTick, -1.0); }
                }
                double reSec = rememberedSplitSec(m);
                if (reSec > 0.05) {
                    if (ImGuiBridge.smallButton("Re-attach rest @ " + fmtSecDec(reSec) + " here")) {
                        if (!audioRendering) reattachRestHere(doc, m, curTick, reSec, reattachSameTrack);
                    }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.checkbox("Same track", reattachSameTrack)) {
                        reattachSameTrack = !reattachSameTrack;
                    }
                }
            }

            // 2) Move clip position
            ImGuiBridge.textColored(1.0f, 0.86f, 0.40f, 1.0f, "Move Start:");
            if (ImGuiBridge.smallButton("-> Playhead")) {
                WorldCaptionManager.pushUndo("Move audio to playhead");
                nudgeMsg(FlashbackBridge.moveAudioTrackToTick(track, curTick), "moved to playhead");
                autoResyncSongLyrics(doc, m);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("-> Export In")) {
                WorldCaptionManager.pushUndo("Move audio to Export In");
                int[] exp = FlashbackBridge.exportRange();
                nudgeMsg(FlashbackBridge.moveAudioTrackToTick(track, exp[0]), "moved to Export In");
                autoResyncSongLyrics(doc, m);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("-1s")) {
                WorldCaptionManager.pushUndo("Nudge audio -1s");
                nudgeMsg(FlashbackBridge.nudgeAudioTrack(track, -20), "-1s");
                autoResyncSongLyrics(doc, m);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+1s")) {
                WorldCaptionManager.pushUndo("Nudge audio +1s");
                nudgeMsg(FlashbackBridge.nudgeAudioTrack(track, 20), "+1s");
                autoResyncSongLyrics(doc, m);
            }

            // 3) Quick Volume (perceptual 0-100%, auto-applies live)
            float curPct = gainToSliderPct(m.volume);
            String dbTxt = m.volume <= 0.0005 ? "Mute" : String.format(Locale.ROOT, "%.0f dB", 20.0 * Math.log10(m.volume));
            ImGuiBridge.textColored(1.0f, 0.86f, 0.40f, 1.0f, String.format(Locale.ROOT, "Volume (%.0f%% / %s):", curPct, dbTxt));
            if (ImGuiBridge.smallButton("Mute")) setVolumeNow(doc, m, true, clipStartTick, 0f);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("25%")) setVolumeNow(doc, m, true, clipStartTick, 25f);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("50%")) setVolumeNow(doc, m, true, clipStartTick, 50f);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("75%")) setVolumeNow(doc, m, true, clipStartTick, 75f);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("100%")) setVolumeNow(doc, m, true, clipStartTick, 100f);
            AudioProcessor.LoudnessProfile popLp = AudioProcessor.getOrMeasureLoudnessAsync(m);
            if (popLp != null) {
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Match -18dB")) {
                    equaliseVolumeToTarget(doc, m, popLp, true, clipStartTick, -18.0);
                }
            }

            // 4) Quick Fades & Ducking (auto-applies live)
            ImGuiBridge.textColored(1.0f, 0.86f, 0.40f, 1.0f, String.format(Locale.ROOT, "Fades (In %.1fs / Out %.1fs):", m.fade_in, m.fade_out));
            if (ImGuiBridge.smallButton("Fade In 1.5s")) setFadesNow(doc, m, true, clipStartTick, 1.5, m.fade_out);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Fade Out 2s")) setFadesNow(doc, m, true, clipStartTick, m.fade_in, 2.0);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("No Fades")) setFadesNow(doc, m, true, clipStartTick, 0.0, 0.0);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Duck 4s here")) addDuckHereNow(doc, m, true, clipStartTick, clipRelSec);

            ImGuiBridge.separator();
            if (ImGuiBridge.smallButton("Open full Audio / EQ / Lyrics panel")) {
                selectedSongId = m.id;
                panelOpen = true;
            }
            if (!timelineAudioMsg.isEmpty()) {
                ImGuiBridge.textColored(0.55f, 0.90f, 0.65f, 1.0f, timelineAudioMsg);
            }
        } catch (Throwable ignored) {}
    }

    private static SidecarData.MusicConfig matchSongForAudioClip(List<SidecarData.MusicConfig> songs,
                                                                 FlashbackBridge.AudioClipInfo info) {
        if (songs == null || songs.isEmpty() || info == null) return null;
        if (!info.trackName.isEmpty()) {
            for (SidecarData.MusicConfig s : songs) {
                s.normalizeFields();
                if (info.trackName.equals(s.track_name)) return s;
            }
        }
        if (!info.path.isEmpty()) {
            String norm = info.path.replace('\\', '/').toLowerCase(Locale.ROOT);
            for (SidecarData.MusicConfig s : songs) {
                s.normalizeFields();
                for (String cand : new String[]{s.timeline_file, s.wav, s.file}) {
                    if (cand != null && !cand.isEmpty() && norm.equals(cand.replace('\\', '/').toLowerCase(Locale.ROOT))) {
                        return s;
                    }
                }
                if (s.id != null && !s.id.isEmpty() && norm.contains("-" + s.id.toLowerCase(Locale.ROOT))) {
                    return s;
                }
            }
        }
        return songs.size() == 1 ? songs.get(0) : null;
    }

    private static double rememberedSplitSec(SidecarData.MusicConfig m) {
        if (m.last_split_sec > 0.05) return m.last_split_sec;
        if (m.clip_length > 0.05) return m.offset + m.clip_length * Math.max(0.5, m.speed);
        return -1.0;
    }

    private static void cutBeforePlayhead(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                          int clipStartTick, int playheadTick) {
        double cutSec = FlashbackBridge.realSecondsBetween(clipStartTick, playheadTick);
        if (cutSec <= 0.1) {
            timelineAudioMsg = "Move playhead AFTER clip start to cut before it";
            return;
        }
        WorldCaptionManager.pushUndo("Cut audio before playhead");
        double spd = Math.max(0.5, m.speed);
        m.offset = Math.round((m.offset + cutSec * spd) * 10.0) / 10.0;
        if (m.clip_length > 0.01) {
            m.clip_length = Math.max(0.5, Math.round((m.clip_length - cutSec) * 10.0) / 10.0);
        }
        m.last_split_sec = m.offset;
        m.last_split_tick = playheadTick;
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        renderAndPlaceOnTimeline(doc, m, playheadTick, true, false);
        timelineAudioMsg = String.format(Locale.ROOT, "Cut %.1fs off start -> now starts at %s! (Alt+Z or '+ Add back start' to restore)", cutSec, fmtTick(playheadTick));
    }

    private static void cutAfterPlayhead(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                         int clipStartTick, int playheadTick) {
        double keepSec = FlashbackBridge.realSecondsBetween(clipStartTick, playheadTick);
        if (keepSec <= 0.2) {
            timelineAudioMsg = "Move playhead AFTER clip start to cut after it";
            return;
        }
        WorldCaptionManager.pushUndo("Cut audio after playhead");
        m.clip_length = Math.round(keepSec * 10.0) / 10.0;
        double nextOff = m.offset + m.clip_length * Math.max(0.5, m.speed);
        m.last_split_sec = Math.round(nextOff * 100.0) / 100.0;
        m.last_split_tick = playheadTick;
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        MusicHandoff.save(m, nextOff, doc.name);
        renderAndPlaceOnTimeline(doc, m, clipStartTick, true, true);
        timelineAudioMsg = String.format(Locale.ROOT, "Cut at %s (len %.1fs) — next clip ready @ %s!",
                fmtTick(playheadTick), m.clip_length, fmtSecDec(nextOff));
    }

    private static void splitAndSendToNextClip(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                               int clipStartTick, int playheadTick) {
        double keepSec = FlashbackBridge.realSecondsBetween(clipStartTick, playheadTick);
        if (keepSec <= 0.2) {
            timelineAudioMsg = "Move playhead AFTER clip start to split & send 2nd half";
            return;
        }
        WorldCaptionManager.pushUndo("Split & send 2nd half to next clip");
        m.clip_length = Math.round(keepSec * 10.0) / 10.0;
        double nextOff = m.offset + m.clip_length * Math.max(0.5, m.speed);
        m.last_split_sec = Math.round(nextOff * 100.0) / 100.0;
        m.last_split_tick = playheadTick;
        MusicHandoff.save(m, nextOff, doc.name);
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        renderAndPlaceOnTimeline(doc, m, clipStartTick, true, true);
        timelineAudioMsg = String.format(Locale.ROOT,
                "Clip 1 ends at %s! Open next Flashback replay & click '+ Continue @ %s'!",
                fmtTick(playheadTick), fmtSecDec(nextOff));
    }

    private static void addBackStart(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                     int clipStartTick, double restoreSec) {
        if (m.offset <= 0.05) return;
        WorldCaptionManager.pushUndo(restoreSec < 0 ? "Add back cut start" : "Add back 5s start");
        double spd = Math.max(0.5, m.speed);
        double songDelta = restoreSec < 0 ? m.offset : Math.min(m.offset, restoreSec * spd);
        double clipDelta = songDelta / spd;
        m.offset = Math.max(0.0, Math.round((m.offset - songDelta) * 10.0) / 10.0);
        if (m.clip_length > 0.01) {
            m.clip_length = Math.round((m.clip_length + clipDelta) * 10.0) / 10.0;
        }
        int newTick = Math.max(0, clipStartTick - (int) Math.round(clipDelta * 20.0));
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        renderAndPlaceOnTimeline(doc, m, newTick, true, false);
        timelineAudioMsg = String.format(Locale.ROOT, "Added back %.1fs at start (Skip Intro now %s)!", clipDelta, fmtSecDec(m.offset));
    }

    private static void addBackEnd(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                   int clipStartTick, double restoreSec) {
        if (m.clip_length <= 0.05) return;
        WorldCaptionManager.pushUndo(restoreSec < 0 ? "Add back cut end" : "Add back 5s end");
        if (restoreSec < 0) {
            m.clip_length = 0.0;
        } else {
            m.clip_length = Math.round((m.clip_length + restoreSec) * 10.0) / 10.0;
        }
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        renderAndPlaceOnTimeline(doc, m, clipStartTick, true, true);
        timelineAudioMsg = restoreSec < 0
                ? "Added back full remainder of '" + m.name + "'!"
                : String.format(Locale.ROOT, "Extended end by +%.0fs (length %.1fs)!", restoreSec, m.clip_length);
    }

    private static void reattachRestHere(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                         int targetTick, double startOffsetSec, boolean sameTrack) {
        if (startOffsetSec <= 0.05) return;
        WorldCaptionManager.pushUndo(sameTrack ? "Re-attach split rest (same track)" : "Re-attach split rest (new track)");
        doc.normalize();
        SidecarData.MusicConfig rest = new SidecarData.MusicConfig();
        rest.id = java.util.UUID.randomUUID().toString().substring(0, 8);
        rest.file = m.file;
        rest.wav = m.wav;
        rest.name = m.name;
        rest.bpm = m.bpm;
        rest.first_beat = m.first_beat;
        rest.beats_per_bar = m.beats_per_bar;
        rest.duration = m.duration;
        rest.offset = Math.round(startOffsetSec * 100.0) / 100.0;
        rest.clip_length = 0.0;
        rest.volume = m.volume;
        rest.speed = m.speed;
        rest.pan = m.pan;
        rest.bass = m.bass;
        rest.mid = m.mid;
        rest.treble = m.treble;
        rest.reverb = m.reverb;
        rest.muffle = m.muffle;
        rest.normalize = m.normalize;
        rest.fade_curve = m.fade_curve;
        rest.fade_in = 0.0;
        rest.fade_out = 0.0;
        rest.lyrics = new java.util.ArrayList<>(m.lyrics);
        rest.lyric_source = m.lyric_source;
        rest.lyric_offset = m.lyric_offset;

        if (sameTrack) {
            final String track = (m.track_name == null || m.track_name.isEmpty()) ? "mcsm music" : m.track_name;
            final String uid = doc.replay + "-" + m.id + "-re" + rest.id;
            final java.nio.file.Path audioDir = FlashbackBridge.mcsmDir().resolve("audio");
            audioRendering = true;
            timelineAudioMsg = String.format(Locale.ROOT, "Re-attaching rest @ %s onto '%s'...",
                    fmtSecDec(rest.offset), track);
            MusicPlayer.setEnabled(false);
            MusicPlayer.stopAndUnload();
            AUDIO_WORKER.execute(() -> {
                try {
                    java.nio.file.Path wav = AudioProcessor.renderProcessedWav(rest, audioDir, uid);
                    String pathStr = wav.toAbsolutePath().toString();
                    net.minecraft.client.Minecraft.getInstance().execute(() -> {
                        String err = FlashbackBridge.putAudioOnTrack(track, pathStr, targetTick, false);
                        if (err.isEmpty() && live1xPreviewOn) {
                            ensureLive1xTracksMuted(doc);
                            MusicPlayer.invalidateCachedFile(pathStr);
                            MusicPlayer.preloadAll(collectSongWavs(doc));
                        }
                        timelineAudioMsg = err.isEmpty()
                                ? String.format(Locale.ROOT, "Re-attached rest @ %s on SAME track '%s' at %s!",
                                        fmtSecDec(rest.offset), track, fmtTick(targetTick))
                                : err;
                        audioRendering = false;
                    });
                } catch (Throwable t) {
                    timelineAudioMsg = "Re-attach failed: " + t.getMessage();
                    audioRendering = false;
                }
            });
            return;
        }

        String baseTrack = SidecarData.PanelDoc.makeTrackName(m.name, rest.id);
        String uniqueTrack = baseTrack;
        int n = 2;
        while (trackNameInUse(doc.songs, uniqueTrack)) uniqueTrack = baseTrack + " #" + (n++);
        rest.track_name = uniqueTrack;
        doc.songs.add(rest);
        selectedSongId = rest.id;
        WorldCaptionManager.saveNow();
        renderAndPlaceOnTimeline(doc, rest, targetTick, true, false);
        timelineAudioMsg = String.format(Locale.ROOT, "Re-attached rest of '%s' @ %s on new track '%s' at %s!",
                m.name, fmtSecDec(rest.offset), uniqueTrack, fmtTick(targetTick));
    }

    private static void sendRestToNextClip(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                           int clipStartTick, int playheadTick) {
        int[] exp = FlashbackBridge.exportRange();
        double spd = Math.max(0.5, m.speed);
        double playedSec;
        if (m.clip_length > 0.01) {
            playedSec = m.clip_length;
        } else if (exp[1] > clipStartTick) {
            playedSec = FlashbackBridge.realSecondsBetween(clipStartTick, exp[1]);
        } else if (playheadTick > clipStartTick) {
            playedSec = FlashbackBridge.realSecondsBetween(clipStartTick, playheadTick);
        } else {
            timelineAudioMsg = "Set Export Out (O) or move playhead past clip start first";
            return;
        }
        double nextOff = m.offset + playedSec * spd;
        MusicHandoff.save(m, nextOff, doc.name);
        timelineAudioMsg = String.format(Locale.ROOT,
                "Saved '%s' continuation @ %s — click '+ Continue' in your next recording!",
                m.name, fmtSecDec(nextOff));
    }

    private static void continueSongFromHandoff(SidecarData.PanelDoc doc, MusicHandoff.Payload h) {
        if (h == null || h.file == null || h.file.isBlank()) return;
        java.nio.file.Path src = java.nio.file.Path.of(h.file);
        if (!java.nio.file.Files.isRegularFile(src)) {
            timelineAudioMsg = "Original song file not found: " + h.file;
            return;
        }
        audioRendering = true;
        timelineAudioMsg = String.format(Locale.ROOT, "Continuing '%s' from %s...", h.name, fmtSecDec(h.next_offset_sec));
        AUDIO_WORKER.submit(() -> {
            try {
                java.nio.file.Path wavDir = FlashbackBridge.mcsmDir().resolve("audio");
                SidecarData.MusicConfig cfg = AudioProcessor.importSongFile(src, wavDir);
                net.minecraft.client.Minecraft.getInstance().execute(() -> {
                    WorldCaptionManager.pushUndo("continue_song");
                    doc.normalize();
                    cfg.id = java.util.UUID.randomUUID().toString().substring(0, 8);
                    cfg.name = h.name != null && !h.name.isEmpty() ? h.name : cfg.name;
                    if (h.bpm > 0) cfg.bpm = h.bpm;
                    cfg.first_beat = h.first_beat;
                    if (h.beats_per_bar > 0) cfg.beats_per_bar = h.beats_per_bar;
                    if ((cfg.duration == null || cfg.duration <= 0) && h.duration != null) cfg.duration = h.duration;
                    cfg.offset = Math.max(0.0, h.next_offset_sec);
                    cfg.clip_length = 0.0;
                    cfg.volume = h.volume;
                    cfg.speed = h.speed > 0 ? h.speed : 1.0;
                    cfg.pan = h.pan;
                    cfg.bass = h.bass;
                    cfg.mid = h.mid;
                    cfg.treble = h.treble;
                    cfg.reverb = h.reverb;
                    cfg.muffle = h.muffle != null ? h.muffle : "off";
                    cfg.normalize = h.normalize;
                    cfg.fade_curve = h.fade_curve != null ? h.fade_curve : "smooth";
                    cfg.fade_in = 0.0; // seamless continuation!
                    cfg.fade_out = 0.0;
                    cfg.continued_from = h.from_replay != null ? h.from_replay : "";
                    cfg.continued_from_uuid = h.from_replay_uuid != null ? h.from_replay_uuid : "";
                    if (h.lyrics != null && !h.lyrics.isEmpty()) {
                        cfg.lyrics = new java.util.ArrayList<>(h.lyrics);
                        cfg.lyric_source = h.lyric_source != null ? h.lyric_source : "";
                        cfg.lyric_offset = h.lyric_offset;
                    }
                    String baseTrack = doc.songs.isEmpty()
                            ? "mcsm music"
                            : SidecarData.PanelDoc.makeTrackName(cfg.name, cfg.id);
                    String uniqueTrack = baseTrack;
                    int n = 2;
                    while (trackNameInUse(doc.songs, uniqueTrack)) uniqueTrack = baseTrack + " #" + (n++);
                    cfg.track_name = uniqueTrack;
                    doc.songs.add(cfg);
                    doc.music = doc.songs.get(0);
                    selectedSongId = cfg.id;
                    WorldCaptionManager.saveNow();

                    int startTick = FlashbackBridge.tickForVideoSeconds(0.0);
                    renderAndPlaceOnTimeline(doc, cfg, startTick, true, false);
                    if (cfg.lyrics.isEmpty() && autoLyricAttemptedIds.add(cfg.id)) {
                        autoFetchLyricsForSong(cfg, LyricsService.cleanSongQuery(cfg.name), true);
                    }
                });
            } catch (Throwable t) {
                timelineAudioMsg = "Continue failed: " + t.getMessage();
                audioRendering = false;
            }
        });
    }

    private static void fitClipToExport(SidecarData.PanelDoc doc, SidecarData.MusicConfig m, int clipStartTick) {
        WorldCaptionManager.pushUndo("Fit audio to Export range");
        int[] exp = FlashbackBridge.exportRange();
        int startTick = (clipStartTick >= exp[0] && clipStartTick < exp[1]) ? clipStartTick : exp[0];
        double len = Math.max(0.5, FlashbackBridge.realSecondsBetween(startTick, exp[1]));
        m.clip_length = Math.round(len * 10.0) / 10.0;
        double nextOff = m.offset + m.clip_length * Math.max(0.5, m.speed);
        m.last_split_sec = Math.round(nextOff * 100.0) / 100.0;
        m.last_split_tick = exp[1];
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        MusicHandoff.save(m, nextOff, doc.name);
        renderAndPlaceOnTimeline(doc, m, startTick, true, false);
        timelineAudioMsg = String.format(Locale.ROOT, "Fit '%s' to Export (%s -> %s, %.1fs; next clip @ %s)!",
                m.name, fmtTick(startTick), fmtTick(exp[1]), m.clip_length, fmtSecDec(nextOff));
    }

    private static void uncutFullSong(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                      boolean onTimeline, int clipStartTick) {
        WorldCaptionManager.pushUndo("Restore full uncut song");
        m.offset = 0.0;
        m.clip_length = 0.0;
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        renderAndPlaceOnTimeline(doc, m, clipStartTick, true, onTimeline);
        timelineAudioMsg = "Restored full uncut song '" + m.name + "'!";
    }

    private static void setFadesNow(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                    boolean onTimeline, int primaryTick, double fadeIn, double fadeOut) {
        WorldCaptionManager.pushUndo("Change audio fades");
        m.fade_in = Math.max(0.0, fadeIn);
        m.fade_out = Math.max(0.0, fadeOut);
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        if (!audioRendering && FlashbackBridge.isTimelineAudioSupported()) {
            renderAndPlaceOnTimeline(doc, m, primaryTick, true, onTimeline);
        }
    }

    private static void addDuckHereNow(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                       boolean onTimeline, int primaryTick, double clipRelSec) {
        WorldCaptionManager.pushUndo("Duck volume 4s");
        SidecarData.DuckRegion dr = new SidecarData.DuckRegion();
        dr.start_sec = Math.round(clipRelSec * 10.0) / 10.0;
        dr.end_sec = Math.round((clipRelSec + 4.0) * 10.0) / 10.0;
        dr.volume = 0.25;
        dr.ramp_sec = 0.4;
        m.ducks.add(dr);
        WorldCaptionManager.markDirty();
        pendingAutoApplyAtMs = 0L;
        if (!audioRendering && FlashbackBridge.isTimelineAudioSupported()) {
            renderAndPlaceOnTimeline(doc, m, primaryTick, true, onTimeline);
        }
        timelineAudioMsg = String.format(Locale.ROOT, "Ducked volume to 25%% from +%.1fs to +%.1fs!", dr.start_sec, dr.end_sec);
    }

    private static void splitAtPlayhead(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                        int clipStartTick, int playheadTick) {
        double splitSec = FlashbackBridge.realSecondsBetween(clipStartTick, playheadTick);
        if (splitSec <= 0.1) {
            timelineAudioMsg = "Move playhead inside the clip to split it";
            return;
        }
        WorldCaptionManager.pushUndo("Split audio at " + fmtTick(playheadTick));
        double nextOff = m.offset + splitSec * Math.max(0.5, m.speed);
        m.last_split_sec = Math.round(nextOff * 100.0) / 100.0;
        m.last_split_tick = playheadTick;
        WorldCaptionManager.markDirty();
        audioRendering = true;
        timelineAudioMsg = String.format(Locale.ROOT, "Splitting clip at +%.1fs...", splitSec);
        MusicPlayer.setEnabled(false);
        MusicPlayer.stopAndUnload();
        final String uid = doc.replay + "-" + m.id;
        final String track = m.track_name;
        final java.nio.file.Path audioDir = FlashbackBridge.mcsmDir().resolve("audio");
        AUDIO_WORKER.execute(() -> {
            try {
                java.nio.file.Path[] parts = AudioProcessor.renderSplitWavs(m, audioDir, uid, splitSec);
                java.util.Map<Integer, String> clips = new java.util.TreeMap<>();
                clips.put(clipStartTick, parts[0].toAbsolutePath().toString());
                clips.put(playheadTick, parts[1].toAbsolutePath().toString());
                net.minecraft.client.Minecraft.getInstance().execute(() -> {
                    MusicHandoff.save(m, nextOff, doc.name);
                    String err = FlashbackBridge.replaceTrackClips(track, clips);
                    timelineAudioMsg = err.isEmpty()
                            ? String.format(Locale.ROOT, "Split '%s' at %s (exact split @ %s saved — Alt+Z to undo)!",
                                    m.name, fmtTick(playheadTick), fmtSecDec(nextOff))
                            : err;
                    audioRendering = false;
                });
            } catch (Throwable t) {
                timelineAudioMsg = "Split failed: " + t.getMessage();
                audioRendering = false;
            }
        });
    }

    private static void renderAndPlaceOnTimeline(SidecarData.PanelDoc doc, SidecarData.MusicConfig m,
                                                 int tick, boolean replaceMcsm, boolean keepExistingTicks) {
        audioRendering = true;
        timelineAudioMsg = "Applying edits to '" + m.name + "'...";
        MusicPlayer.setEnabled(false);
        MusicPlayer.stopAndUnload();
        final String uid = doc.replay + "-" + m.id;
        final String track = m.track_name;
        final java.nio.file.Path audioDir = FlashbackBridge.mcsmDir().resolve("audio");
        AUDIO_WORKER.execute(() -> {
            try {
                java.nio.file.Path wav = AudioProcessor.renderProcessedWav(m, audioDir, uid);
                String pathStr = wav.toAbsolutePath().toString();
                net.minecraft.client.Minecraft.getInstance().execute(() -> {
                    m.timeline_file = pathStr;
                    TimelineMusicOverlay.invalidateDurationCache(pathStr);
                    MusicPlayer.invalidateCachedFile(pathStr);
                    WorldCaptionManager.saveNow();
                    String err = keepExistingTicks
                            ? FlashbackBridge.updateAudioPathOnTrack(track, pathStr)
                            : FlashbackBridge.putAudioOnTrack(track, pathStr, tick, replaceMcsm);
                    if (err.isEmpty()) {
                        autoResyncSongLyrics(doc, m);
                        if (live1xPreviewOn) {
                            // CRITICAL: Immediately mute the newly added/updated Flashback audio track
                            // so Flashback + 1x Preview NEVER play double audio!
                            ensureLive1xTracksMuted(doc);
                            live1xLastModCount = Integer.MIN_VALUE;
                            MusicPlayer.preloadAll(collectSongWavs(doc));
                        }
                    }
                    timelineAudioMsg = err.isEmpty()
                            ? (keepExistingTicks ? "Updated '" + track + "' (waveform & export updated!)" : ("Placed '" + track + "' at tick " + tick))
                            : err;
                    audioRendering = false;
                });
            } catch (Throwable t) {
                timelineAudioMsg = "Audio processing failed: " + t.getMessage();
                audioRendering = false;
            }
        });
    }

    private static void autoResyncSongLyrics(SidecarData.PanelDoc doc, SidecarData.MusicConfig m) {
        if (doc == null || m == null || WorldCaptionManager.countSongLyrics(doc, m.id) <= 0) return;
        int[] ticks = FlashbackBridge.getAudioTicksForTrack(m.track_name);
        int startTick = ticks.length > 0 ? ticks[0] : FlashbackBridge.tickForVideoSeconds(m.start);
        WorldCaptionManager.resyncSongLyrics(m, startTick);
    }

    private static void jumpToNearestBeat(SidecarData.MusicConfig m, double videoSec) {
        if (m == null || m.beats == null || m.beats.isEmpty()) return;
        SidecarData.BeatItem best = null;
        double bestDist = Double.POSITIVE_INFINITY;
        for (SidecarData.BeatItem b : m.beats) {
            if (onlyBars && !b.is_bar) continue;
            double d = Math.abs(b.sec - videoSec);
            if (d < bestDist) {
                bestDist = d;
                best = b;
            }
        }
        if (best != null) {
            FlashbackBridge.goToTick(FlashbackBridge.tickForVideoSeconds(best.sec));
        }
    }

    private static void drawGuideTab() {
        if (!ImGuiBridge.beginChild("mcsm_guide_scroll", 0f, 0f, false)) {
            ImGuiBridge.endChild();
            return;
        }
        // 1) COMMON CONTROLS (every single clip)
        ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f, "COMMON CONTROLS (EVERY CLIP)");
        drawKeyRow("Hold LMB + Mouse", "Look around in 3D view");
        drawKeyRow("WASD / Space / Shift", "Fly  (Scroll = fly speed)");
        drawKeyRow("Right-Click player", "Spectate / follow them");
        drawKeyRow("K  (MCSM)", "Drop Camera Keyframe here (all MC vers!)");
        drawKeyRow("P", "Play / Pause replay");
        drawKeyRow("I  /  O", "Mark Export Start (In) / End (Out)");
        drawKeyRow("X  /  C  (MCSM)", "Cut Start / Cut End (True Cut List, skips cut footage on export!)");
        drawKeyRow("Ctrl + Scrub", "Preview camera live while scrubbing");
        drawKeyRow("= / -  (Scroll)", "Zoom timeline  |  Ctrl+Scroll = pan");
        drawKeyRow("Ctrl+Z / Ctrl+Y", "Undo / Redo Flashback keyframes");
        drawKeyRow("Alt+Z  / Alt+Y", "True MCSM Undo/Redo (audio, text, HUD!)");

        // 2) DON'T GET CAUGHT BY THESE! (confusing gotchas)
        ImGuiBridge.separator();
        ImGuiBridge.textColored(1.0f, 0.68f, 0.35f, 1.0f, "IMPORTANT GOTCHAS & EXPORT CHECKLIST");
        ImGuiBridge.textWrapped("• Easiest Export: use the MCSM 'Export' tab! It double-checks Export In/Out, Audio, No GUI, and quality, auto-numbers clips (01_, 02_, ...), saves into one organized folder, and exports in 1 click.");
        ImGuiBridge.textWrapped("• Manual Export (File -> Export Video): ALWAYS tick 'Record Audio' (otherwise silent!) and LEAVE 'No GUI' UNCHECKED (so Now Playing & 2D texts render!). Best: 1920x1080, 60 FPS, MP4, H264, 30m, SSAA off.");
        ImGuiBridge.textWrapped("• 2 Undos: Ctrl+Z = Flashback keyframes; Alt+Z = MCSM audio cuts, splits, volume, captions & HUD.");
        ImGuiBridge.textWrapped("• Text clipped by walls? Tick 'In front of blocks' or switch to 'On Screen (2D)'.");
        ImGuiBridge.textWrapped("• Continue song on Clip 2: click 'Split -> next clip' or 'Send rest -> next clip', then click '+ Continue' in your next recording! Full audio is never lost (use '+ Add back').");
        ImGuiBridge.textWrapped("• Audio waveform right-click: right-click any audio clip on Flashback's timeline for 1-click Cut, Split, Add Back, Volume, Fades & Duck!");
        ImGuiBridge.textWrapped("• Hover over ANY button in MCSM for a tooltip explaining what it does.");

        // 2b) MUSIC CUTTING, CUSTOM DROPS & SMOOTH TRANSITIONS GUIDE
        ImGuiBridge.separator();
        ImGuiBridge.textColored(0.45f, 0.92f, 0.65f, 1.0f, "MUSIC CUTTING, CUSTOM DROPS & SMOOTH TRANSITIONS");
        ImGuiBridge.textWrapped("• Partial songs beat full songs: use 30-90s per song (1 strong buildup + drop/chorus across 2-5 clips in the same Act), then switch songs cleanly at the next Act.");
        ImGuiBridge.textWrapped("• Pick your OWN Drop: scrub to the exact beat drop on any song and click 'Set Drop = Here' (in Music & Beats here, or in Desktop Suggest Music / Copyright Test). Then click 'Start @ Drop (-5s)' or '+Drop' in Music Library to build straight into your drop!");
        ImGuiBridge.textWrapped("• Cut on Bar lines (never mid-lyric): tick 'Beats' + 'Bars only', click 'Snap to beat', then click 'Cut AFTER playhead' right on a Bar line.");
        ImGuiBridge.textWrapped("• Match exits to energy: Action -> Action = cut on a beat or SFX with 0.5-1.0s Smooth Fade Out; Climax -> Peaceful Outro = 2.5-3.5s Fade Out + 0.5-1s quiet ambience before fading in the peaceful track; Mid-song echo = 1.5-2.5s Fade Out + Reverb ~0.30.");
        ImGuiBridge.textWrapped("• Equalise loudness: click 'Match ALL -18dB' (or leave 'Auto-level new songs' ON) so quiet & loud songs play at the exact same level. Ultra-quiet tracks auto-enable Normalize for extra clean boost.");
        ImGuiBridge.textWrapped("• When to tick 'Smooth Dynamics' (per song): turn ON for cinematic/orchestral tracks (Skyrim, Baldur's Gate, Attack on Titan) whose quiet intros are hard to hear or whose sudden drops blast too loud. Leave OFF for rock, pop, electronic, or hype songs that are already loud & even (use 0.5-1.5s Fade In instead if a song slams in at 0:00).");
        ImGuiBridge.textWrapped("• YouTube Master Lock (-14 LUFS): keep ON in the Export tab alongside 'Normalize Minecraft SFX' (65%) so every exported clip hits YouTube's exact -14 LUFS / -1.5 dBTP standard with zero pumping.");

        // 3) UNCOMMON / ADVANCED CONTROLS (collapsible so the everyday guide stays clean!)
        ImGuiBridge.separator();
        if (ImGuiBridge.checkbox("Show uncommon / advanced controls", showUncommonGuide)) {
            showUncommonGuide = !showUncommonGuide;
        }
        if (showUncommonGuide) {
            ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f, "EXTRA 1-KEY KEYFRAMES (ALL MC VERSIONS)");
            for (int i = 0; i < KF_SHORTCUTS.length; i++) {
                KfShortcut s = KF_SHORTCUTS[i];
                ImGuiBridge.pushID(9100 + i);
                if (ImGuiBridge.smallButton(s.keyLabel)) {
                    triggerKeyframeShortcut(s);
                }
                ImGuiBridge.sameLine();
                ImGuiBridge.textColored(1.0f, 0.86f, 0.40f, 1.0f, String.format(Locale.ROOT, "%-14s", s.label));
                ImGuiBridge.sameLine();
                ImGuiBridge.textWrapped(s.desc);
                ImGuiBridge.popID();
            }

            ImGuiBridge.separator();
            ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f, "FINE TIMELINE EDITING");
            drawKeyRow("Left / Right", "Step 1 tick (Ctrl = 5 ticks)");
            drawKeyRow("Up / Down", "Jump to next / prev keyframe");
            drawKeyRow("Shift + Drag", "Snap playhead or keyframe");
            drawKeyRow("Ctrl+I / Ctrl+O", "Clear Export In / Export Out");
            drawKeyRow("Ctrl+C / Ctrl+V", "Copy / Paste selected keyframes");
            drawKeyRow("Del / Backspace", "Delete selected keyframe(s)");
            drawKeyRow("F1", "Hide / Show Flashback UI overlays");

            ImGuiBridge.separator();
            ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f, "MCSM 3D TEXT (MOVE WITH MOUSE)");
            drawKeyRow("LMB Drag", "Slide smoothly from current spot");
            drawKeyRow("Shift + Click", "Snap onto block top or wall");
            drawKeyRow("Scroll", "Pull closer / push further");
            drawKeyRow("Ctrl / Alt + Scroll", "Resize  /  Rotate yaw");
            drawKeyRow("Right-Click", "Finish & save (Revert = undo)");
        }

        ImGuiBridge.endChild();
    }

    private static void drawKeyRow(String key, String desc) {
        ImGuiBridge.textColored(1.0f, 0.86f, 0.40f, 1.0f, String.format(Locale.ROOT, "%-18s", key));
        ImGuiBridge.sameLine();
        ImGuiBridge.textWrapped(desc);
    }

    private static void applyReplaySequenceOrder(SidecarData.PanelDoc doc, int newOrder) {
        if (doc == null) return;
        int clamped = Math.max(0, Math.min(999, newOrder));
        doc.seq_order = clamped;
        WorldCaptionManager.saveNow();
        ExportHelper.invalidateSequenceCache();
        if (clamped > 0) {
            exportClipNumber = clamped;
            exportAllowOverwrite = false;
            camKeyToast = String.format(Locale.ROOT, "Saved playback sequence: #%02d", clamped);
        } else {
            camKeyToast = "Cleared saved sequence #";
        }
        camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
    }

    // --- Tab 4: Flawless Montage Export Helper --------------------------------------------------------

    private static void syncExportInputsForReplay(SidecarData.PanelDoc doc, ExportHelper.Config cfg) {
        if (exportNameImStr == null) exportNameImStr = ImGuiBridge.newImString(128, "");
        String uid = WorldCaptionManager.getActiveReplayUuid();
        if (uid == null) uid = "";
        if (!uid.equals(exportSyncedReplayUuid)) {
            exportSyncedReplayUuid = uid;
            exportAllowOverwrite = false;
            exportClipNumber = (doc != null && doc.seq_order > 0)
                    ? doc.seq_order
                    : ExportHelper.nextFreeNumber(cfg.active_folder);
            String suggested = ExportHelper.suggestClipSlug(doc, FlashbackBridge.currentReplayName());
            ImGuiBridge.setImString(exportNameImStr, suggested);
        }
    }

    private static void drawTimelapseStudio(SidecarData.PanelDoc doc) {
        ImGuiBridge.separator();
        ImGuiBridge.textColored(0.55f, 0.88f, 1.0f, 1.0f,
                "TIMELAPSE STUDIO — MULTIPLE TIMELAPSES + 1.0x UNTOUCHED MUSIC");
        int curTick = FlashbackBridge.currentTick();
        int[] expRange = FlashbackBridge.exportRange();
        double realExpSec = Math.max(0.0, FlashbackBridge.videoSecondsAt(expRange[1]) - FlashbackBridge.videoSecondsAt(expRange[0]));
        double rawExpSec = Math.max(0.0, (expRange[1] - expRange[0]) / 20.0);

        if (ImGuiBridge.smallButton("Set TL Start")) {
            tlStartTick = curTick;
            if (tlEndTick >= 0 && tlEndTick <= tlStartTick) tlEndTick = -1;
            tlStatusIsError = false;
            tlStatusMsg = "Timelapse Start set to " + fmtTick(tlStartTick);
        }
        ImGuiBridge.sameLine();
        ImGuiBridge.textColored(0.95f, 0.90f, 0.55f, 1.0f, tlStartTick >= 0 ? fmtTick(tlStartTick) : "(unset)");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Set TL End")) {
            tlEndTick = curTick;
            tlStatusIsError = false;
            tlStatusMsg = "Timelapse End set to " + fmtTick(tlEndTick);
        }
        ImGuiBridge.sameLine();
        ImGuiBridge.textColored(0.95f, 0.90f, 0.55f, 1.0f, tlEndTick >= 0 ? fmtTick(tlEndTick) : "(unset)");

        if (tlStartTick >= 0 && tlEndTick > tlStartTick + 10) {
            double replaySpan = (tlEndTick - tlStartTick) / 20.0;
            double spd = tlTargetSec > 0.1 ? (replaySpan / tlTargetSec) : 1.0;
            ImGuiBridge.sameLine();
            ImGuiBridge.textColored(0.50f, 0.95f, 0.65f, 1.0f,
                    String.format(Locale.ROOT, "-> %.1fs replay => %.0fs video (%.1fx)", replaySpan, tlTargetSec, spd));
        }

        if (tlTargetImStr == null) {
            tlTargetImStr = ImGuiBridge.newImString(32, formatTlTarget(tlTargetSec));
        }
        ImGuiBridge.text("Output length:");
        double[] presets = {5.0, 10.0, 15.0, 20.0, 30.0, 45.0};
        for (double ps : presets) {
            ImGuiBridge.sameLine();
            boolean sel = Math.abs(tlTargetSec - ps) < 0.25;
            String lbl = (sel ? "[" + (int) ps + "s]" : ((int) ps + "s")) + "##tl_p_" + (int) ps;
            if (ImGuiBridge.smallButton(lbl)) {
                tlTargetSec = ps;
                ImGuiBridge.setImString(tlTargetImStr, formatTlTarget(tlTargetSec));
            }
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("-1s##tl_dec")) {
            tlTargetSec = Math.max(0.5, Math.round((tlTargetSec - 1.0) * 10.0) / 10.0);
            ImGuiBridge.setImString(tlTargetImStr, formatTlTarget(tlTargetSec));
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+1s##tl_inc")) {
            tlTargetSec = Math.min(3600.0, Math.round((tlTargetSec + 1.0) * 10.0) / 10.0);
            ImGuiBridge.setImString(tlTargetImStr, formatTlTarget(tlTargetSec));
        }

        // Soft Start / Soft End smooth cubic ramp controls (1.0x -> peak -> 1.0x)
        ImGuiBridge.text("Soft ramp:");
        double[] softPresets = {0.0, 0.8, 1.5, 2.5};
        String[] softLabels = {"Off", "0.8s", "1.5s", "2.5s"};
        for (int si = 0; si < softPresets.length; si++) {
            ImGuiBridge.sameLine();
            double sv = softPresets[si];
            boolean sel = (sv == 0.0) ? (!tlSoftStart && !tlSoftEnd)
                    : ((tlSoftStart || tlSoftEnd) && Math.abs(tlSoftRampSec - sv) < 0.1);
            String slbl = (sel ? "[" + softLabels[si] + "]" : softLabels[si]) + "##tl_sr_" + si;
            if (ImGuiBridge.smallButton(slbl)) {
                if (sv == 0.0) {
                    tlSoftStart = false;
                    tlSoftEnd = false;
                } else {
                    tlSoftRampSec = sv;
                    if (!tlSoftStart && !tlSoftEnd) {
                        tlSoftStart = true;
                        tlSoftEnd = true;
                    }
                }
            }
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Soft Start##tl_ss", tlSoftStart)) {
            tlSoftStart = !tlSoftStart;
            if (tlSoftStart && tlSoftRampSec < 0.2) tlSoftRampSec = 1.5;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Soft End##tl_se", tlSoftEnd)) {
            tlSoftEnd = !tlSoftEnd;
            if (tlSoftEnd && tlSoftRampSec < 0.2) tlSoftRampSec = 1.5;
        }

        // Custom user-typed output length (accepts e.g. "12", "7.5", "1:15", "90s", "1m30s")
        ImGuiBridge.setNextItemWidth(105f);
        if (ImGuiBridge.inputText("Custom length (e.g. 12.5 or 1:15)##tl_custom", tlTargetImStr)) {
            double parsed = parseCustomDurationSec(ImGuiBridge.getImString(tlTargetImStr));
            if (parsed >= 0.5 && parsed <= 3600.0) {
                tlTargetSec = parsed;
            }
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.button("+ Add Timelapse")) {
            double typed = parseCustomDurationSec(ImGuiBridge.getImString(tlTargetImStr));
            if (typed >= 0.5 && typed <= 3600.0) {
                tlTargetSec = typed;
            }
            if (tlStartTick < 0 || tlEndTick < 0) {
                tlStatusIsError = true;
                tlStatusMsg = "Scrub to start -> click 'Set TL Start', scrub to end -> click 'Set TL End' first!";
            } else {
                double sIn = tlSoftStart ? tlSoftRampSec : 0.0;
                double sOut = tlSoftEnd ? tlSoftRampSec : 0.0;
                String err = FlashbackBridge.addTimelapseSpan(tlStartTick, tlEndTick, tlTargetSec, sIn, sOut);
                if (!err.isEmpty()) {
                    tlStatusIsError = true;
                    tlStatusMsg = err;
                } else {
                    boolean hasAnySong = doc != null && doc.songs != null && !doc.songs.isEmpty();
                    if (hasAnySong && !live1xPreviewOn) {
                        startLive1xPreview(doc);
                    } else if (live1xPreviewOn) {
                        live1xLastModCount = Integer.MIN_VALUE;
                    }
                    String softDesc = (sIn > 0.05 || sOut > 0.05) ? " (Soft Start/End)" : "";
                    tlStatusIsError = false;
                    tlStatusMsg = String.format(Locale.ROOT, "Added %s%s timelapse (%s -> %s)! Normal 1x resumes automatically.",
                            formatTlTarget(tlTargetSec), softDesc, fmtTick(tlStartTick), fmtTick(tlEndTick));
                    camKeyToast = tlStatusMsg;
                    camKeyToastUntilMs = System.currentTimeMillis() + 3500L;
                    tlStartTick = -1;
                    tlEndTick = -1;
                }
            }
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.button("Cut / Skip Section (No Blur)##tl_skip")) {
            if (tlStartTick < 0 || tlEndTick < 0) {
                tlStatusIsError = true;
                tlStatusMsg = "Scrub to start -> click 'Set TL Start', scrub to end -> click 'Set TL End' first!";
            } else {
                String serr = FlashbackBridge.addSkipCutSpan(tlStartTick, tlEndTick);
                if (!serr.isEmpty()) {
                    tlStatusIsError = true;
                    tlStatusMsg = serr;
                } else {
                    boolean hasAnySong = doc != null && doc.songs != null && !doc.songs.isEmpty();
                    if (hasAnySong && !live1xPreviewOn) {
                        startLive1xPreview(doc);
                    } else if (live1xPreviewOn) {
                        live1xLastModCount = Integer.MIN_VALUE;
                    }
                    tlStatusIsError = false;
                    tlStatusMsg = String.format(Locale.ROOT, "Added instant Skip / Cut (%s -> %s)! Skips section cleanly with 1.0x music intact.",
                            fmtTick(tlStartTick), fmtTick(tlEndTick));
                    camKeyToast = tlStatusMsg;
                    camKeyToastUntilMs = System.currentTimeMillis() + 3500L;
                    tlStartTick = -1;
                    tlEndTick = -1;
                }
            }
        }

        java.util.List<FlashbackBridge.TimelapseSpan> spans = FlashbackBridge.listTimelapses();
        if (!spans.isEmpty()) {
            ImGuiBridge.textColored(0.45f, 0.95f, 0.60f, 1.0f,
                    String.format(Locale.ROOT, "Active timelapses (%d)  |  Real export length: %s (from %s replay)",
                            spans.size(), fmtSecDec(realExpSec), fmtSecDec(rawExpSec)));
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Clear all TLs")) {
                int n = FlashbackBridge.clearAllTimelapses();
                live1xLastModCount = Integer.MIN_VALUE;
                tlStatusIsError = false;
                tlStatusMsg = "Cleared " + n + " timelapse track(s).";
            }
            for (int i = 0; i < spans.size(); i++) {
                FlashbackBridge.TimelapseSpan sp = spans.get(i);
                boolean isSkip = !sp.isSoft && sp.outputTicks <= 2;
                boolean isFake1x = !isSkip && !sp.isSoft && sp.speedFactor >= 0.95 && sp.speedFactor <= 1.05;
                String spdInfo = isSkip
                        ? "SKIP / JUMP CUT"
                        : (sp.isSoft
                            ? String.format(Locale.ROOT, "%.1fx peak | %s", sp.peakSpeedFactor, sp.styleNote)
                            : String.format(Locale.ROOT, "%.1fx", sp.speedFactor));
                ImGuiBridge.text(String.format(Locale.ROOT,
                        isSkip ? "  #%d  %s -> %s  [SKIP %.1fs | instant cut]"
                               : "  #%d  %s -> %s  (%.1fs => %.1fs | %s)",
                        i + 1, fmtTick(sp.startTick), fmtTick(sp.endTick), sp.replaySec, sp.outputSec, spdInfo));
                if (isFake1x) {
                    ImGuiBridge.sameLine();
                    ImGuiBridge.textColored(1.0f, 0.82f, 0.35f, 1.0f, "(1x filler - no longer needed!)");
                }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Go##tl_go_" + i)) {
                    FlashbackBridge.goToTick(sp.startTick);
                }
                if (!isFake1x) {
                    ImGuiBridge.sameLine();
                    boolean isEdTl = (editingTlTrackIdx == sp.trackIndex);
                    if (ImGuiBridge.smallButton((isEdTl ? "[Editing]" : "Edit Len") + "##tl_edit_" + i)) {
                        if (isEdTl) {
                            editingTlTrackIdx = -1;
                        } else {
                            editingTlTrackIdx = sp.trackIndex;
                            editingTlStartTick = sp.startTick;
                            editingTlEndTick = sp.endTick;
                            editingTlOutputSec = Math.max(0.5, Math.round(sp.outputSec * 10.0) / 10.0);
                            editingTlLenImStr = ImGuiBridge.newImString(24, formatTlTarget(editingTlOutputSec));
                        }
                    }
                    ImGuiBridge.sameLine();
                    String convLbl = (sp.isSoft ? "Make Instant" : "Make Soft") + "##tl_conv_" + i;
                    if (ImGuiBridge.smallButton(convLbl)) {
                        double rampBase = Math.max(0.5, tlSoftRampSec);
                        boolean useS = tlSoftStart || !tlSoftEnd;
                        boolean useE = tlSoftEnd || !tlSoftStart;
                        double cIn = sp.isSoft ? 0.0 : (useS ? rampBase : 0.0);
                        double cOut = sp.isSoft ? 0.0 : (useE ? rampBase : 0.0);
                        String cerr = FlashbackBridge.convertTimelapseSoftness(sp, cIn, cOut);
                        live1xLastModCount = Integer.MIN_VALUE;
                        tlStatusIsError = !cerr.isEmpty();
                        tlStatusMsg = cerr.isEmpty()
                                ? ("Converted timelapse #" + (i + 1) + (sp.isSoft ? " to Instant linear" : " to Soft Start/End!"))
                                : cerr;
                        break;
                    }
                }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Del##tl_del_" + i)) {
                    if (editingTlTrackIdx == sp.trackIndex) editingTlTrackIdx = -1;
                    FlashbackBridge.removeTimelapseTrack(sp.trackIndex);
                    live1xLastModCount = Integer.MIN_VALUE;
                    tlStatusIsError = false;
                    tlStatusMsg = "Removed timelapse #" + (i + 1);
                    break;
                }
                if (editingTlTrackIdx == sp.trackIndex) {
                    if (editingTlLenImStr == null) {
                        editingTlLenImStr = ImGuiBridge.newImString(24, formatTlTarget(editingTlOutputSec));
                    }
                    double editReplaySec = Math.max(0.5, (editingTlEndTick - editingTlStartTick) / 20.0);
                    double editSpd = editReplaySec / Math.max(0.5, editingTlOutputSec);
                    ImGuiBridge.textColored(0.95f, 0.85f, 0.35f, 1.0f,
                            String.format(Locale.ROOT, "    Edit #%d: %s -> %s (%.1fs replay => %.1fs output | %.1fx)",
                                    i + 1, fmtTick(editingTlStartTick), fmtTick(editingTlEndTick), editReplaySec, editingTlOutputSec, editSpd));
                    // Quick length presets
                    double[] editPresets = {5.0, 10.0, 15.0, 20.0, 30.0, 45.0, 60.0, 90.0};
                    for (int pi = 0; pi < editPresets.length; pi++) {
                        if (pi > 0) ImGuiBridge.sameLine();
                        double pv = editPresets[pi];
                        String pl = (Math.abs(editingTlOutputSec - pv) < 0.2 ? "[" + (int) pv + "s]" : ((int) pv + "s")) + "##tle_p_" + i + "_" + pi;
                        if (ImGuiBridge.smallButton(pl)) {
                            editingTlOutputSec = pv;
                            ImGuiBridge.setImString(editingTlLenImStr, formatTlTarget(editingTlOutputSec));
                        }
                    }
                    // Fine nudge + custom input (supports seconds or M:SS!)
                    double[] nudges = {-5.0, -1.0, 1.0, 5.0};
                    String[] nLbls = {"-5s", "-1s", "+1s", "+5s"};
                    for (int ni = 0; ni < nudges.length; ni++) {
                        if (ni > 0) ImGuiBridge.sameLine();
                        if (ImGuiBridge.smallButton(nLbls[ni] + "##tle_n_" + i + "_" + ni)) {
                            editingTlOutputSec = Math.max(0.5, Math.min(3600.0, Math.round((editingTlOutputSec + nudges[ni]) * 10.0) / 10.0));
                            ImGuiBridge.setImString(editingTlLenImStr, formatTlTarget(editingTlOutputSec));
                        }
                    }
                    ImGuiBridge.sameLine();
                    ImGuiBridge.setNextItemWidth(74f);
                    if (ImGuiBridge.inputText("Len (s or M:SS)##tle_in_" + i, editingTlLenImStr)) {
                        double parsed = parseCustomDurationSec(ImGuiBridge.getImString(editingTlLenImStr));
                        if (parsed >= 0.5 && parsed <= 3600.0) {
                            editingTlOutputSec = parsed;
                        }
                    }
                    // Also allow moving Start/End ticks to current playhead anytime!
                    if (ImGuiBridge.smallButton("Start = Here (" + fmtTick(FlashbackBridge.currentTick()) + ")##tle_sh_" + i)) {
                        int ct = Math.max(0, FlashbackBridge.currentTick());
                        if (ct < editingTlEndTick - 10) editingTlStartTick = ct;
                    }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("End = Here (" + fmtTick(FlashbackBridge.currentTick()) + ")##tle_eh_" + i)) {
                        int ct = Math.max(0, FlashbackBridge.currentTick());
                        if (ct > editingTlStartTick + 10) editingTlEndTick = ct;
                    }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("Apply Changes##tle_ok_" + i)) {
                        double parsed = parseCustomDurationSec(ImGuiBridge.getImString(editingTlLenImStr));
                        if (parsed >= 0.5 && parsed <= 3600.0) editingTlOutputSec = parsed;
                        double sIn = 0.0, sOut = 0.0;
                        if (sp.isSoft) {
                            double ramp = Math.max(0.5, tlSoftRampSec);
                            String sn = sp.styleNote == null ? "" : sp.styleNote.toLowerCase(Locale.ROOT);
                            boolean hasS = sn.contains("start") || sn.contains("soft");
                            boolean hasE = sn.contains("end") || sn.contains("soft");
                            if (sn.contains("start only")) hasE = false;
                            if (sn.contains("end only")) hasS = false;
                            sIn = hasS ? ramp : 0.0;
                            sOut = hasE ? ramp : 0.0;
                        }
                        String uerr = FlashbackBridge.updateTimelapseSpan(sp, editingTlStartTick, editingTlEndTick, editingTlOutputSec, sIn, sOut);
                        live1xLastModCount = Integer.MIN_VALUE;
                        tlStatusIsError = !uerr.isEmpty();
                        if (uerr.isEmpty()) {
                            tlStatusMsg = String.format(Locale.ROOT, "Updated timelapse #%d -> %s (%s -> %s)!",
                                    i + 1, formatTlTarget(editingTlOutputSec), fmtTick(editingTlStartTick), fmtTick(editingTlEndTick));
                            camKeyToast = tlStatusMsg;
                            camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
                            editingTlTrackIdx = -1;
                            break;
                        } else {
                            tlStatusMsg = uerr;
                        }
                    }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("Cancel##tle_c_" + i)) {
                        editingTlTrackIdx = -1;
                    }
                }
            }
        } else {
            ImGuiBridge.textColored(0.74f, 0.78f, 0.84f, 1.0f,
                    "No timelapses yet — mark Start & End anywhere to add 1 or multiple timelapses in this clip!");
        }

        // --- SMART BUILDING / AREA TIMELAPSE (AUTO-SKIP BREAKS) ---
        drawInGameAreaTimelapseSection(doc);

        ExportHelper.Config ecfg = ExportHelper.loadConfig();
        // Live 1.0x Export Preview toggle + exact Song-End tick locator across all timelapses!
        boolean hasSongs = doc != null && doc.songs != null && !doc.songs.isEmpty();
        if (hasSongs) {
            if (ImGuiBridge.button(live1xPreviewOn ? "[Stop 1x Preview]##tl_pv" : "Preview 1x Music (Exact Export Sound)##tl_pv")) {
                if (live1xPreviewOn) stopLive1xPreview();
                else startLive1xPreview(doc);
            }
            if (live1xPreviewOn) {
                ImGuiBridge.sameLine();
                String engTxt = MusicPlayer.getEngineSummary(doc.songs.size());
                boolean engOk = MusicPlayer.isEngineWarm();
                ImGuiBridge.textColored(engOk ? 0.45f : 1.0f, engOk ? 0.95f : 0.82f, engOk ? 0.60f : 0.35f, 1.0f,
                        engTxt + " (" + MusicPlayer.getStatusText() + ")");
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Reload Sound##tl_reload_snd")) {
                    ensureLive1xTracksMuted(doc);
                    MusicPlayer.resetAndReload(collectSongWavs(doc));
                    camKeyToast = "Sound Engine reloaded & primed all " + doc.songs.size() + " track(s) into RAM!";
                    camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
                }
            }
            SidecarData.MusicConfig selSong = findSelectedSong(doc.songs);
            if (selSong != null) {
                String trName = (selSong.track_name == null || selSong.track_name.isEmpty()) ? "mcsm music" : selSong.track_name;
                int[] sTicks = FlashbackBridge.getAudioTicksForTrack(trName);
                int sStartTick = (sTicks != null && sTicks.length > 0) ? sTicks[0] : expRange[0];
                double sStartVid = live1xPreviewOn && live1xSongStartVidSec.containsKey(selSong.id)
                        ? live1xSongStartVidSec.get(selSong.id)
                        : FlashbackBridge.videoSecondsAt(sStartTick);
                double songDur = (selSong.clip_length > 0.1)
                        ? selSong.clip_length
                        : (selSong.duration != null && selSong.duration > 0.1
                            ? Math.max(0.1, selSong.duration - selSong.offset) : 0.0);
                if (songDur > 0.1) {
                    int endTick = FlashbackBridge.tickAtVideoSeconds(sStartVid + songDur);
                    ImGuiBridge.textColored(0.85f, 0.90f, 1.0f, 1.0f,
                            String.format(Locale.ROOT, "Song '%s' (%s real) ends at replay tick %s",
                                    selSong.name.length() > 26 ? selSong.name.substring(0, 25) + "..." : selSong.name,
                                    fmtSecDec(songDur), fmtTick(endTick)));
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("Jump to Song End##tl_jend")) {
                        FlashbackBridge.goToTick(endTick);
                    }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("Set Out = Song End##tl_oend")) {
                        FlashbackBridge.setExportRange(-1, endTick);
                        tlStatusIsError = false;
                        tlStatusMsg = "Set Export Out (O) to exact Song End @ " + fmtTick(endTick) + "!";
                    }
                }
            }
        }
        ImGuiBridge.textColored(0.55f, 0.90f, 1.0f, 1.0f,
                ecfg.timelapse_safe_music
                        ? "1x Music Lock: ON — exporting from the Export tab mixes your songs at pure 1.0x speed through all timelapses!"
                        : "1x Music Lock: OFF — enable it in the Export tab to prevent music speeding up during timelapses.");
        if (!tlStatusMsg.isEmpty()) {
            if (tlStatusIsError) ImGuiBridge.textColored(1.0f, 0.45f, 0.35f, 1.0f, tlStatusMsg);
            else ImGuiBridge.textColored(0.45f, 0.95f, 0.55f, 1.0f, tlStatusMsg);
        }
        ImGuiBridge.separator();
    }

    private static String formatTlTarget(double sec) {
        if (sec >= 60.0) {
            int mins = (int) (sec / 60.0);
            double rem = sec - mins * 60.0;
            if (Math.abs(rem - Math.rint(rem)) < 0.05) {
                return String.format(Locale.ROOT, "%d:%02d", mins, (int) Math.rint(rem));
            }
            return String.format(Locale.ROOT, "%d:%04.1f", mins, rem);
        }
        if (Math.abs(sec - Math.rint(sec)) < 0.05) {
            return String.format(Locale.ROOT, "%.0fs", sec);
        }
        return String.format(Locale.ROOT, "%.1fs", sec);
    }

    /** Parses flexible durations like "12", "7.5", "45s", "1:15", "1:05.5", "2m", "1m30s". Returns -1 on invalid. */
    private static double parseCustomDurationSec(String raw) {
        if (raw == null) return -1.0;
        String s = raw.trim().toLowerCase(Locale.ROOT);
        if (s.isEmpty()) return -1.0;
        try {
            if (s.contains(":")) {
                String[] parts = s.split(":");
                double total = 0.0;
                for (String p : parts) {
                    total = total * 60.0 + Double.parseDouble(p.trim());
                }
                return total;
            }
            if (s.contains("m")) {
                int mi = s.indexOf('m');
                double mins = Double.parseDouble(s.substring(0, mi).trim());
                String rest = s.substring(mi + 1).replace("s", "").trim();
                double secs = rest.isEmpty() ? 0.0 : Double.parseDouble(rest);
                return mins * 60.0 + secs;
            }
            if (s.endsWith("s")) s = s.substring(0, s.length() - 1).trim();
            return Double.parseDouble(s);
        } catch (Throwable ignored) {
            return -1.0;
        }
    }

    private static void pollPendingExportStatus(SidecarData.PanelDoc doc, boolean exportingNow) {
        if (pendingExportPath == null) return;
        if (exportingNow) {
            sawExportRunning = true;
            return;
        }
        if (!sawExportRunning) return;
        java.nio.file.Path donePath = pendingExportPath;
        boolean shouldMark = pendingExportMarkSidecar;
        java.util.List<String> restoreTracks = pendingMutedAudioTracks;
        java.util.List<AudioProcessor.RealTimeTrack> rtTracks = pendingRealTimeTracks;
        float gameVol = pendingTimelapseGameVol;
        pendingExportPath = null;
        sawExportRunning = false;
        pendingMutedAudioTracks = java.util.Collections.emptyList();
        pendingRealTimeTracks = java.util.Collections.emptyList();

        // Always restore any MCSM timeline audio tracks we temporarily muted for Timelapse-Safe 1x export
        if (restoreTracks != null && !restoreTracks.isEmpty()) {
            FlashbackBridge.setAudioTracksEnabled(restoreTracks, true);
        }

        ExportHelper.invalidateFolderCache();
        try {
            if (java.nio.file.Files.isRegularFile(donePath) && java.nio.file.Files.size(donePath) > 4096L) {
                if (rtTracks != null && !rtTracks.isEmpty()) {
                    postExportMuxing = true;
                    exportStatusIsError = false;
                    exportStatusMsg = "Mixing 1.0x real-time music onto " + donePath.getFileName() + " (lossless)...";
                    camKeyToast = exportStatusMsg;
                    camKeyToastUntilMs = System.currentTimeMillis() + 6000L;
                    final SidecarData.PanelDoc finalDoc = doc;
                    POST_MUX_EXECUTOR.submit(() -> {
                        String muxErr = AudioProcessor.muxRealTimeMusicOntoMp4(donePath, rtTracks, gameVol);
                        long finalSz = 0L;
                        try { finalSz = java.nio.file.Files.size(donePath); } catch (Throwable ignored) {}
                        final long szCopy = finalSz;
                        net.minecraft.client.Minecraft.getInstance().execute(() -> {
                            postExportMuxing = false;
                            ExportHelper.invalidateFolderCache();
                            if (!muxErr.isEmpty()) {
                                exportStatusIsError = true;
                                exportStatusMsg = "Video exported, but " + muxErr;
                                camKeyToast = exportStatusMsg;
                                camKeyToastUntilMs = System.currentTimeMillis() + 7000L;
                                return;
                            }
                            finalizeExportedClip(finalDoc, donePath, szCopy, shouldMark, true);
                        });
                    });
                    return;
                }
                long sz = java.nio.file.Files.size(donePath);
                finalizeExportedClip(doc, donePath, sz, shouldMark, false);
            } else {
                exportStatusIsError = true;
                exportStatusMsg = "Export did not finish (cancelled or empty file) — replay status unchanged.";
            }
        } catch (Throwable t) {
            exportStatusIsError = true;
            exportStatusMsg = "Could not verify exported file: " + t.getMessage();
        }
    }

    private static void finalizeExportedClip(SidecarData.PanelDoc doc, java.nio.file.Path donePath,
                                             long sz, boolean shouldMark, boolean muxed1x) {
        if (shouldMark && doc != null) {
            doc.status = "Exported";
            doc.exported_file = donePath.toAbsolutePath().toString();
            if (doc.seq_order <= 0) {
                int parsed = ExportHelper.parseLeadingNumber(donePath.getFileName().toString());
                if (parsed > 0) doc.seq_order = Math.min(999, parsed);
            }
            WorldCaptionManager.saveNow();
            ExportHelper.invalidateSequenceCache();
        }
        ExportHelper.Config cfg = ExportHelper.loadConfig();
        exportClipNumber = ExportHelper.nextFreeNumber(cfg.active_folder);
        exportAllowOverwrite = false;
        exportStatusIsError = false;
        String suffix = muxed1x ? " (1x music locked!)" : "";
        exportStatusMsg = "Exported OK" + suffix + ": " + donePath.getFileName() + " (" + ExportHelper.formatBytes(sz) + ")!";
        camKeyToast = exportStatusMsg;
        camKeyToastUntilMs = System.currentTimeMillis() + 6500L;
    }

    private static double[] computeSongHandoffAtTick(SidecarData.PanelDoc doc, int exportStartTick, int exportEndTick,
                                                     SidecarData.MusicConfig[] outSong) {
        if (doc == null || doc.songs == null || doc.songs.isEmpty()) return null;
        double endVidSec = CutManager.cutAdjustedVideoSeconds(doc.cuts, exportEndTick);
        SidecarData.MusicConfig best = null;
        double bestNextOff = -1.0;
        int bestStartTick = -1;
        for (SidecarData.MusicConfig m : doc.songs) {
            if (m == null || m.file == null || m.file.isBlank()) continue;
            String tr = (m.track_name == null || m.track_name.isEmpty()) ? "mcsm music" : m.track_name;
            int[] ticks = FlashbackBridge.getAudioTicksForTrack(tr);
            int startTick = (ticks != null && ticks.length > 0) ? ticks[0] : exportStartTick;
            if (startTick >= exportEndTick) continue;
            double startVidSec = CutManager.cutAdjustedVideoSeconds(doc.cuts, startTick);
            double playedSec = Math.max(0.0, endVidSec - startVidSec);
            if (m.clip_length > 0.05 && playedSec > m.clip_length) playedSec = m.clip_length;
            double nextOff = m.offset + playedSec * Math.max(0.5, m.speed);
            if (m.duration != null && m.duration > 1.0 && nextOff >= m.duration - 1.0) continue;
            if (best == null || startTick >= bestStartTick) {
                best = m;
                bestNextOff = Math.round(nextOff * 100.0) / 100.0;
                bestStartTick = startTick;
            }
        }
        if (best == null) return null;
        if (outSong != null && outSong.length > 0) outSong[0] = best;
        return new double[]{bestNextOff, (double) bestStartTick};
    }

    private static void drawExportTab(SidecarData.PanelDoc doc) {
        ExportHelper.Config cfg = ExportHelper.loadConfig();
        syncExportInputsForReplay(doc, cfg);
        doc.normalize();

        ImGuiBridge.beginChild("export_scroll", 0f, 0f, false);

        // --- 1. ORGANIZED CLIPS FOLDER ----------------------------------------------------------
        ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f, "1. ORGANIZED CLIPS FOLDER (ONE PLACE FOR ALL CLIPS)");
        ImGuiBridge.textColored(0.95f, 0.92f, 0.72f, 1.0f, "Folder: " + cfg.active_folder);

        List<ExportHelper.FolderPreset> presets = ExportHelper.folderPresets(cfg);
        int perRow = 0;
        for (int i = 0; i < presets.size() && i < 6; i++) {
            ExportHelper.FolderPreset fp = presets.get(i);
            boolean active = fp.folderPath.equalsIgnoreCase(cfg.active_folder);
            if (perRow > 0) ImGuiBridge.sameLine();
            String lbl = (active ? "[" + fp.label + "]" : fp.label) + "##exp_preset_" + i;
            if (ImGuiBridge.smallButton(lbl)) {
                ExportHelper.setActiveFolder(cfg, fp.folderPath, fp.label);
                exportClipNumber = ExportHelper.nextFreeNumber(cfg.active_folder);
                exportAllowOverwrite = false;
                exportStatusIsError = false;
                exportStatusMsg = "Switched clips folder to " + fp.label;
            }
            perRow++;
            if (perRow >= 2) perRow = 0;
        }

        if (ImGuiBridge.smallButton("Browse folder...")) {
            FlashbackBridge.openFolderDialog(cfg.active_folder).thenAccept(picked -> {
                if (picked != null && !picked.isBlank()) {
                    net.minecraft.client.Minecraft.getInstance().execute(() -> {
                        ExportHelper.setActiveFolder(cfg, picked, "");
                        exportClipNumber = ExportHelper.nextFreeNumber(cfg.active_folder);
                        exportAllowOverwrite = false;
                        exportStatusIsError = false;
                        exportStatusMsg = "Set clips folder: " + picked;
                    });
                }
            });
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Open clips folder")) {
            String err = ExportHelper.openFolderInExplorer(cfg.active_folder);
            if (!err.isEmpty()) {
                exportStatusIsError = true;
                exportStatusMsg = err;
            }
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Refresh clips")) {
            ExportHelper.invalidateFolderCache();
            exportClipNumber = ExportHelper.nextFreeNumber(cfg.active_folder);
        }

        // --- 2. AUTO-NUMBERED FILENAME ----------------------------------------------------------
        ImGuiBridge.separator();
        ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f, "2. CLIP NUMBER & FILENAME");
        if (ImGuiBridge.checkbox("Auto-number (01_, 02_, ...)", cfg.auto_number)) {
            cfg.auto_number = !cfg.auto_number;
            ExportHelper.saveConfig(cfg);
            exportAllowOverwrite = false;
        }
        if (cfg.auto_number) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("-##exp_num_dec")) {
                exportClipNumber = Math.max(1, exportClipNumber - 1);
                exportAllowOverwrite = false;
            }
            ImGuiBridge.sameLine();
            ImGuiBridge.textColored(1.0f, 0.88f, 0.45f, 1.0f, String.format(Locale.ROOT, "#%02d", exportClipNumber));
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+##exp_num_inc")) {
                exportClipNumber = Math.min(999, exportClipNumber + 1);
                exportAllowOverwrite = false;
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Next free #")) {
                ExportHelper.invalidateFolderCache();
                exportClipNumber = ExportHelper.nextFreeNumber(cfg.active_folder);
                exportAllowOverwrite = false;
            }
            if (doc.seq_order > 0 && doc.seq_order == exportClipNumber) {
                ImGuiBridge.sameLine();
                ImGuiBridge.textColored(0.45f, 0.92f, 0.55f, 1.0f, "(saved Seq)");
            } else if (exportClipNumber > 0) {
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Save as Seq #")) {
                    applyReplaySequenceOrder(doc, exportClipNumber);
                }
            }
        }

        ImGuiBridge.setNextItemWidth(240f);
        if (ImGuiBridge.inputText("Clip name##exp_slug", exportNameImStr)) {
            exportAllowOverwrite = false;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Auto name")) {
            ImGuiBridge.setImString(exportNameImStr, ExportHelper.suggestClipSlug(doc, FlashbackBridge.currentReplayName()));
            exportAllowOverwrite = false;
        }

        String rawSlug = ImGuiBridge.getImString(exportNameImStr);
        java.nio.file.Path outPath = ExportHelper.buildOutputPath(cfg, exportClipNumber, rawSlug);
        boolean fileExists = java.nio.file.Files.exists(outPath);
        ImGuiBridge.textColored(0.75f, 0.95f, 0.80f, 1.0f, "Save as: " + outPath.getFileName());
        if (fileExists) {
            ImGuiBridge.textColored(1.0f, 0.45f, 0.35f, 1.0f, "WARNING: That file already exists in this folder!");
            if (ImGuiBridge.checkbox("Allow overwrite existing clip", exportAllowOverwrite)) {
                exportAllowOverwrite = !exportAllowOverwrite;
            }
        }

        // --- 3. AUTOMATIC PREFLIGHT DOUBLE-CHECK ------------------------------------------------
        ImGuiBridge.separator();
        ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f, "3. DOUBLE-CHECK BEFORE EXPORTING");

        int[] range = FlashbackBridge.exportRange();
        int curTick = FlashbackBridge.currentTick();
        int totalTicks = Math.max(1, FlashbackBridge.totalTicks());
        boolean hasRange = FlashbackBridge.hasExplicitExportRange();
        double clipDurSec = Math.max(0.0, FlashbackBridge.videoSecondsAt(range[1]) - FlashbackBridge.videoSecondsAt(range[0]));
        FlashbackBridge.SceneStats stats = FlashbackBridge.inspectSceneStats();

        // Check 1: Export In / Out range
        if (hasRange) {
            ImGuiBridge.textColored(0.45f, 0.92f, 0.55f, 1.0f,
                    String.format(Locale.ROOT, "[OK] Range: %s -> %s (%.1fs, ticks %d..%d)",
                            fmtTick(range[0]), fmtTick(range[1]), clipDurSec, range[0], range[1]));
        } else {
            ImGuiBridge.textColored(1.0f, 0.75f, 0.30f, 1.0f,
                    String.format(Locale.ROOT, "[!] Export In/Out not set (would export whole %s!)",
                            fmtTick(totalTicks)));
        }
        if (ImGuiBridge.smallButton("Set In here")) {
            FlashbackBridge.setExportRange(curTick, -1);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Set Out here")) {
            FlashbackBridge.setExportRange(-1, curTick);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Fit keyframes")) {
            int[] bounds = FlashbackBridge.keyframeTickBounds();
            if (bounds != null) {
                FlashbackBridge.setExportRange(bounds[0], bounds[1]);
            } else {
                exportStatusIsError = true;
                exportStatusMsg = "No keyframes found to fit Export In/Out to.";
            }
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Full replay")) {
            FlashbackBridge.setExportRange(0, totalTicks);
        }

        // Check 2: Camera keyframes
        if (stats.cameraKeyframes >= 2) {
            ImGuiBridge.textColored(0.45f, 0.92f, 0.55f, 1.0f,
                    "[OK] Camera path: " + stats.cameraKeyframes + " camera keyframes");
        } else if (stats.cameraKeyframes == 1) {
            ImGuiBridge.textColored(1.0f, 0.80f, 0.35f, 1.0f,
                    "[!] Only 1 camera keyframe (camera stays in one spot)");
        } else {
            ImGuiBridge.textColored(1.0f, 0.75f, 0.30f, 1.0f,
                    "[!] 0 camera keyframes (records static/current camera view)");
        }

        // Check 3: Audio & songs
        boolean hasMcsmSongs = doc.songs != null && !doc.songs.isEmpty();
        boolean hasAnyAudio = hasMcsmSongs || stats.enabledAudioTracks > 0;
        boolean songMissingFromTimeline = false;
        boolean allSongsMuted = hasMcsmSongs;
        if (hasMcsmSongs) {
            for (SidecarData.MusicConfig s : doc.songs) {
                if (s == null) continue;
                if (s.volume > 0.001) allSongsMuted = false;
                String tr = (s.track_name == null || s.track_name.isEmpty()) ? "mcsm music" : s.track_name;
                int[] tks = FlashbackBridge.getAudioTicksForTrack(tr);
                if (tks == null || tks.length == 0) songMissingFromTimeline = true;
            }
        }

        if (!cfg.record_audio && hasAnyAudio) {
            ImGuiBridge.textColored(1.0f, 0.40f, 0.35f, 1.0f,
                    "[FIX] Record Audio is OFF — your clip would be SILENT!");
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Turn Audio ON")) {
                cfg.record_audio = true;
                cfg.stereo_audio = true;
                ExportHelper.saveConfig(cfg);
            }
        } else if (songMissingFromTimeline) {
            ImGuiBridge.textColored(1.0f, 0.75f, 0.30f, 1.0f,
                    "[!] MCSM song attached, but not placed on Flashback timeline yet!");
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Put song on timeline")) {
                SidecarData.MusicConfig s = doc.songs.get(0);
                if (!audioRendering && s != null) {
                    renderAndPlaceOnTimeline(doc, s, range[0], true, false);
                }
            }
        } else if (allSongsMuted && hasMcsmSongs) {
            ImGuiBridge.textColored(1.0f, 0.75f, 0.30f, 1.0f,
                    "[!] MCSM song volume is 0% (muted) — check Music & Beats tab");
        } else if (stats.disabledAudioTracks > 0 && stats.enabledAudioTracks == 0) {
            if (cfg.record_audio && cfg.auto_enable_music_tracks) {
                ImGuiBridge.textColored(0.45f, 0.92f, 0.55f, 1.0f,
                        "[OK] Audio: ON · " + (cfg.stereo_audio ? "Stereo" : "Mono") + " AAC ("
                                + stats.disabledAudioTracks + " muted music track(s) will auto-enable on export)");
            } else {
                ImGuiBridge.textColored(1.0f, 0.75f, 0.30f, 1.0f,
                        "[!] " + stats.disabledAudioTracks + " timeline audio track(s) hidden/disabled (auto-enable is OFF)");
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Enable now##exp_ena_aud")) {
                stopLive1xPreview();
                FlashbackBridge.setAllAudioTracksEnabled(true);
            }
        } else if (cfg.record_audio) {
            String audioInfo = stats.enabledAudioTracks > 0
                    ? (stats.enabledAudioTracks + " timeline track(s) + game sound")
                    : "game sound";
            if (stats.disabledAudioTracks > 0 && cfg.auto_enable_music_tracks) {
                audioInfo += " (+" + stats.disabledAudioTracks + " muted auto-ON)";
            }
            ImGuiBridge.textColored(0.45f, 0.92f, 0.55f, 1.0f,
                    "[OK] Audio: ON · " + (cfg.stereo_audio ? "Stereo" : "Mono") + " AAC (" + audioInfo + ")");
        } else {
            ImGuiBridge.textColored(0.80f, 0.82f, 0.86f, 1.0f, "[OK] Audio: OFF (silent clip)");
        }

        // Check 4: HUD / 2D screen captions vs No GUI
        boolean hasNowPlaying = doc.now_playing != null && doc.now_playing.enabled;
        boolean hasDayHud = doc.day_counter != null && doc.day_counter.enabled && !doc.day_counter.preview_only;
        int screen2dCount = 0;
        if (doc.captions != null) {
            for (SidecarData.CaptionItem c : doc.captions) {
                if (c != null && c.screen_mode) screen2dCount++;
            }
        }
        boolean needsGui = hasNowPlaying || hasDayHud || screen2dCount > 0;
        boolean mcHideGui = net.minecraft.client.Minecraft.getInstance() != null
                && net.minecraft.client.Minecraft.getInstance().options != null
                && net.minecraft.client.Minecraft.getInstance().options.hideGui;
        if (cfg.no_gui && needsGui) {
            ImGuiBridge.textColored(1.0f, 0.40f, 0.35f, 1.0f,
                    "[FIX] No GUI is ON — this HIDES Day HUD / Now Playing / 2D texts!");
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Turn No GUI OFF")) {
                cfg.no_gui = false;
                ExportHelper.saveConfig(cfg);
            }
        } else if (mcHideGui && needsGui) {
            ImGuiBridge.textColored(1.0f, 0.40f, 0.35f, 1.0f,
                    "[FIX] Hide HUD (F1) is ON — this HIDES Day HUD / Now Playing / 2D texts!");
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Unhide HUD (F1)")) {
                net.minecraft.client.Minecraft.getInstance().options.hideGui = false;
            }
        } else {
            StringBuilder ov = new StringBuilder();
            if (hasNowPlaying) ov.append("Now Playing");
            if (hasDayHud) { if (ov.length() > 0) ov.append(" + "); ov.append("Day HUD"); }
            if (screen2dCount > 0) { if (ov.length() > 0) ov.append(" + "); ov.append(screen2dCount).append(" 2D text(s)"); }
            String overlayDesc = needsGui
                    ? (ov + " will render")
                    : "No GUI = " + (cfg.no_gui ? "ON" : "OFF");
            ImGuiBridge.textColored(0.45f, 0.92f, 0.55f, 1.0f, "[OK] Overlays: " + overlayDesc);
        }

        // Check 5: Video quality & format consistency
        ImGuiBridge.textColored(0.45f, 0.92f, 0.55f, 1.0f,
                String.format(Locale.ROOT, "[OK] Video: %dx%d · %d FPS · MP4 · H264 · %dm · SSAA %s",
                        cfg.width, cfg.height, cfg.fps, cfg.bitrate_mbps, cfg.ssaa ? "ON" : "OFF"));

        int[] natRes = ExportCutWarmup.detectNativeResolution();
        int natBr = ExportCutWarmup.recommendedBitrateFor(natRes[0], natRes[1]);
        boolean isNative = (cfg.width == natRes[0] && cfg.height == natRes[1]);
        String natLbl = (isNative ? "[" : "") + "Native " + natRes[0] + "x" + natRes[1] + " (" + natBr + "m)" + (isNative ? "]" : "") + "##exp_nat";
        if (ImGuiBridge.smallButton(natLbl)) {
            cfg.width = natRes[0]; cfg.height = natRes[1]; cfg.fps = 60; cfg.bitrate_mbps = natBr; cfg.ssaa = false;
            ExportHelper.saveConfig(cfg);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton(cfg.width == 1920 && cfg.height == 1080 ? "[1080p60 (45m)]" : "1080p60 (45m)")) {
            cfg.width = 1920; cfg.height = 1080; cfg.fps = 60; cfg.bitrate_mbps = 45; cfg.ssaa = false;
            ExportHelper.saveConfig(cfg);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton(cfg.width == 2560 && cfg.height == 1440 ? "[1440p60 (65m)]" : "1440p60 (65m)")) {
            cfg.width = 2560; cfg.height = 1440; cfg.fps = 60; cfg.bitrate_mbps = 65; cfg.ssaa = false;
            ExportHelper.saveConfig(cfg);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton(cfg.width == 3840 && cfg.height == 2160 ? "[4K60 (90m)]" : "4K60 (90m)")) {
            cfg.width = 3840; cfg.height = 2160; cfg.fps = 60; cfg.bitrate_mbps = 90; cfg.ssaa = false;
            ExportHelper.saveConfig(cfg);
        }

        // Check 6: Anti-Gap World Pre-Render on Camera Cuts / Timelapses
        if (cfg.anti_gap_cuts) {
            ImGuiBridge.textColored(0.45f, 0.92f, 0.55f, 1.0f,
                    String.format(Locale.ROOT, "[OK] Anti-Gap Cuts: ON (%d warmup frames on jumps + Fully Blocking chunks)",
                            cfg.cut_warmup_frames));
        } else {
            ImGuiBridge.textColored(0.95f, 0.78f, 0.35f, 1.0f, "[Note] Anti-Gap Cuts: OFF (camera jumps may show brief chunk gaps)");
        }
        if (ImGuiBridge.checkbox("Auto pre-render world on cuts & jumps (no chunk gaps)##exp_antigap", cfg.anti_gap_cuts)) {
            cfg.anti_gap_cuts = !cfg.anti_gap_cuts;
            ExportHelper.saveConfig(cfg);
        }

        if (ImGuiBridge.checkbox("More export options", showExportAdvanced)) {
            showExportAdvanced = !showExportAdvanced;
        }
        if (showExportAdvanced) {
            ImGuiBridge.text("Cut warmup frames:");
            int[] cwOpts = {6, 10, 16, 24};
            for (int cw : cwOpts) {
                ImGuiBridge.sameLine();
                String cl = (cfg.cut_warmup_frames == cw ? "[" + cw + "]" : String.valueOf(cw)) + "##exp_cw_" + cw;
                if (ImGuiBridge.smallButton(cl)) { cfg.cut_warmup_frames = cw; ExportHelper.saveConfig(cfg); }
            }
            ImGuiBridge.text("Every-frame dummy:");
            int[] dfOpts = {0, 1, 2, 4};
            for (int df : dfOpts) {
                ImGuiBridge.sameLine();
                String dl = (cfg.export_dummy_frames == df ? "[" + df + "]" : String.valueOf(df)) + "##exp_df_" + df;
                if (ImGuiBridge.smallButton(dl)) { cfg.export_dummy_frames = df; ExportHelper.saveConfig(cfg); }
            }
            ImGuiBridge.text("Bitrate:");
            int[] brOpts = {30, 45, 65, 90, 120};
            for (int b : brOpts) {
                ImGuiBridge.sameLine();
                String bl = (cfg.bitrate_mbps == b ? "[" + b + "m]" : (b + "m")) + "##exp_br_" + b;
                if (ImGuiBridge.smallButton(bl)) { cfg.bitrate_mbps = b; ExportHelper.saveConfig(cfg); }
            }
            ImGuiBridge.text("FPS:");
            int[] fpsOpts = {30, 60, 120};
            for (int f : fpsOpts) {
                ImGuiBridge.sameLine();
                String fl = (cfg.fps == f ? "[" + f + "]" : String.valueOf(f)) + "##exp_fps_" + f;
                if (ImGuiBridge.smallButton(fl)) { cfg.fps = f; ExportHelper.saveConfig(cfg); }
            }
            if (ImGuiBridge.checkbox("Record Audio (MP4 AAC)", cfg.record_audio)) {
                cfg.record_audio = !cfg.record_audio; ExportHelper.saveConfig(cfg);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.checkbox("Stereo (2ch)", cfg.stereo_audio)) {
                cfg.stereo_audio = !cfg.stereo_audio; ExportHelper.saveConfig(cfg);
            }
            if (ImGuiBridge.checkbox("No GUI", cfg.no_gui)) {
                cfg.no_gui = !cfg.no_gui; ExportHelper.saveConfig(cfg);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.checkbox("SSAA (slow)", cfg.ssaa)) {
                cfg.ssaa = !cfg.ssaa; ExportHelper.saveConfig(cfg);
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.checkbox("Reset RNG", cfg.reset_rng)) {
                cfg.reset_rng = !cfg.reset_rng; ExportHelper.saveConfig(cfg);
            }
            ImGuiBridge.text("Christmas Chests:");
            String[] xOpts = {"off", "auto", "on"};
            String[] xLbls = {"Off (Normal)", "Auto (Dec 24-26)", "Force On"};
            for (int xi = 0; xi < xOpts.length; xi++) {
                ImGuiBridge.sameLine();
                boolean xsel = xOpts[xi].equals(cfg.christmas_chests);
                String xl = (xsel ? "[" + xLbls[xi] + "]" : xLbls[xi]) + "##exp_xmas_" + xi;
                if (ImGuiBridge.smallButton(xl)) {
                    cfg.christmas_chests = xOpts[xi];
                    ExportHelper.saveConfig(cfg);
                }
            }
        }

        // --- 4. AUTO-CONTINUITY & 1-CLICK EXPORT ACTIONS ----------------------------------------
        ImGuiBridge.separator();
        ImGuiBridge.textColored(0.55f, 0.85f, 1.0f, 1.0f, "4. EXPORT CLIP");

        if (ImGuiBridge.checkbox("Auto-enable music timelines on export##exp_auto_ena_aud", cfg.auto_enable_music_tracks)) {
            cfg.auto_enable_music_tracks = !cfg.auto_enable_music_tracks;
            ExportHelper.saveConfig(cfg);
        }

        if (cfg.record_audio) {
            if (ImGuiBridge.checkbox("Normalize Minecraft SFX (balance footsteps/jukebox/explosions)##exp_norm_sfx", cfg.normalize_game_sfx)) {
                cfg.normalize_game_sfx = !cfg.normalize_game_sfx;
                ExportHelper.saveConfig(cfg);
            }
            ImGuiBridge.tooltip("Runs smooth dynamic normalization (high-pass + dynaudnorm, silence-safe) on Minecraft's game audio independently of your music so footsteps & jukeboxes are clear and explosions never clip.");
            if (cfg.normalize_game_sfx) {
                ImGuiBridge.textColored(0.75f, 0.88f, 1.0f, 1.0f, "  Normal Game SFX level:");
                float[] ngOpts = {0.0f, 0.35f, 0.65f, 1.0f};
                String[] ngLbls = {"Mute 0%", "35%", "65%", "100%"};
                for (int ni = 0; ni < ngOpts.length; ni++) {
                    ImGuiBridge.sameLine();
                    boolean nsel = Math.abs(cfg.normal_game_vol - ngOpts[ni]) < 0.06f;
                    String nl = (nsel ? "[" + ngLbls[ni] + "]" : ngLbls[ni]) + "##exp_ngv_" + ni;
                    if (ImGuiBridge.smallButton(nl)) {
                        cfg.normal_game_vol = ngOpts[ni];
                        ExportHelper.saveConfig(cfg);
                    }
                }
            }
            if (ImGuiBridge.checkbox("YouTube Master Lock (-14 LUFS / -1.5 dBTP, 2-pass linear)##exp_yt_lufs", cfg.youtube_master_lufs)) {
                cfg.youtube_master_lufs = !cfg.youtube_master_lufs;
                ExportHelper.saveConfig(cfg);
            }
            ImGuiBridge.tooltip("Locks every exported clip to YouTube's exact -14 LUFS integrated loudness target (linear 2-pass = zero pumping!) so all clips in your montage match volume.");
        }

        boolean hasTimeWarp = FlashbackBridge.hasTimelapseOrSpeedKeyframes();
        java.util.List<FlashbackBridge.TimelapseSpan> expTimelapses = FlashbackBridge.listTimelapses();
        if (hasMcsmSongs || hasTimeWarp) {
            String tlLockLbl = hasTimeWarp
                    ? String.format(Locale.ROOT, "Lock Music 1x through timelapses (lossless post-mux) [%d TL detected]", expTimelapses.size())
                    : "Lock Music 1x through timelapses (lossless post-mux)";
            if (ImGuiBridge.checkbox(tlLockLbl + "##exp_tl_lock", cfg.timelapse_safe_music)) {
                cfg.timelapse_safe_music = !cfg.timelapse_safe_music;
                ExportHelper.saveConfig(cfg);
            }
            if (hasTimeWarp && hasMcsmSongs && cfg.timelapse_safe_music) {
                ImGuiBridge.textColored(0.45f, 0.95f, 0.60f, 1.0f,
                        "  [OK] Music stays pure 1.0x speed across all timelapses!  Game SFX:");
                float[] gvOpts = {0.0f, 0.25f, 0.50f, 1.0f};
                String[] gvLbls = {"Mute 0%", "25%", "50%", "100%"};
                for (int gi = 0; gi < gvOpts.length; gi++) {
                    ImGuiBridge.sameLine();
                    boolean gsel = Math.abs(cfg.timelapse_game_vol - gvOpts[gi]) < 0.05f;
                    String gl = (gsel ? "[" + gvLbls[gi] + "]" : gvLbls[gi]) + "##exp_gv_" + gi;
                    if (ImGuiBridge.smallButton(gl)) {
                        cfg.timelapse_game_vol = gvOpts[gi];
                        ExportHelper.saveConfig(cfg);
                    }
                }
            }
        }

        SidecarData.MusicConfig[] handoffSong = new SidecarData.MusicConfig[1];
        double[] handoffInfo = computeSongHandoffAtTick(doc, range[0], range[1], handoffSong);
        String handoffLabel = (handoffInfo != null && handoffSong[0] != null)
                ? String.format(Locale.ROOT, "Save song continuation @ %s for next clip", fmtSecDec(handoffInfo[0]))
                : "Auto-save song continuation for next clip";
        if (ImGuiBridge.checkbox(handoffLabel + "##exp_handoff", cfg.auto_handoff_song)) {
            cfg.auto_handoff_song = !cfg.auto_handoff_song;
            ExportHelper.saveConfig(cfg);
        }
        if (ImGuiBridge.checkbox("Mark replay Exported & link clip in MCSM", cfg.auto_mark_exported)) {
            cfg.auto_mark_exported = !cfg.auto_mark_exported;
            ExportHelper.saveConfig(cfg);
        }

        boolean hasActiveCutsInExp = CutManager.hasActiveCutsInRange(doc, range[0], range[1]);
        java.util.List<int[]> keptSegs = CutManager.keptSegments(doc.cuts, range[0], range[1]);
        double rawSpanSec = Math.max(0.0, (range[1] - range[0]) / 20.0);
        double tlSpanSec = Math.max(0.0,
                FlashbackBridge.videoSecondsAt(range[1]) - FlashbackBridge.videoSecondsAt(range[0]));
        double cutRemSec = CutManager.totalRemovedSec(doc.cuts, range[0], range[1]);
        double finalOutSec = Math.max(0.0,
                CutManager.cutAdjustedVideoSeconds(doc.cuts, range[1])
                - CutManager.cutAdjustedVideoSeconds(doc.cuts, range[0]));
        long totalOutFrames = Math.max(1L, Math.round(finalOutSec * cfg.fps));

        // --- PRE-EXPORT ESTIMATE CARD (Length, File Size, Disk Space, Render ETA & Mix Summary) ---
        ImGuiBridge.separator();
        ImGuiBridge.textColored(0.55f, 0.90f, 1.0f, 1.0f, "PRE-EXPORT ESTIMATE");
        StringBuilder spanBreakdown = new StringBuilder();
        if (Math.abs(rawSpanSec - finalOutSec) > 1.0) {
            spanBreakdown.append("from ").append(fmtSec(rawSpanSec)).append(" replay");
            if (expTimelapses.size() > 0) spanBreakdown.append(", ").append(expTimelapses.size()).append(" TL");
            if (hasActiveCutsInExp) spanBreakdown.append(", -").append(fmtSec(cutRemSec)).append(" cut");
        } else {
            spanBreakdown.append("1:1 realtime");
        }
        ImGuiBridge.textColored(0.92f, 0.96f, 1.0f, 1.0f, String.format(Locale.ROOT,
                "  Final Video:  %s  (%,d frames @ %d FPS)  [%s]",
                fmtSec(finalOutSec), totalOutFrames, cfg.fps, spanBreakdown));

        // Estimated MP4 size: (video Mbps + 0.32 Mbps AAC) * sec / 8  (typical VBR lands ~80%-100% of cap)
        double totalMbps = cfg.bitrate_mbps + (cfg.record_audio ? 0.32 : 0.0);
        long estMaxBytes = Math.max(65536L, Math.round((totalMbps * 1_000_000.0 / 8.0) * finalOutSec));
        long estLowBytes = Math.round(estMaxBytes * 0.78);
        long freeBytes = ExportHelper.cachedFreeSpaceBytes(cfg.active_folder);
        String driveTag = (cfg.active_folder != null && cfg.active_folder.length() >= 2 && cfg.active_folder.charAt(1) == ':')
                ? cfg.active_folder.substring(0, 2).toUpperCase(Locale.ROOT)
                : "drive";
        boolean lowDisk = freeBytes >= 0L && freeBytes < Math.max(estMaxBytes * 2L, 512L * 1024L * 1024L);
        String sizeLine = String.format(Locale.ROOT,
                "  Est. Size:    ~%s - %s  (%dm H264%s)  |  Free on %s %s",
                ExportHelper.formatBytes(estLowBytes), ExportHelper.formatBytes(estMaxBytes),
                cfg.bitrate_mbps, cfg.record_audio ? "+320k AAC" : "",
                driveTag, ExportHelper.formatBytes(freeBytes));
        if (lowDisk) {
            ImGuiBridge.textColored(1.0f, 0.42f, 0.35f, 1.0f, sizeLine + "  [LOW DISK!]");
        } else {
            ImGuiBridge.textColored(0.84f, 0.90f, 0.96f, 1.0f, sizeLine);
        }

        // Estimated export render time (self-calibrated from previous real exports, or derived from live MC FPS)
        boolean isCalibrated = cfg.measured_export_fps_1080p > 1.0;
        double base1080Fps;
        if (isCalibrated) {
            base1080Fps = cfg.measured_export_fps_1080p;
        } else {
            int liveFps = 60;
            try {
                net.minecraft.client.Minecraft mcInst = net.minecraft.client.Minecraft.getInstance();
                if (mcInst != null && mcInst.getFps() > 5) liveFps = mcInst.getFps();
            } catch (Throwable ignored) {}
            // Offline frame readback + H264 encode typically runs ~45%-65% of live viewport FPS
            base1080Fps = Math.max(18.0, Math.min(140.0, liveFps * 0.55));
        }
        double pxScale = ((double) cfg.width * (double) cfg.height) / (1920.0 * 1080.0);
        double ssaaScale = cfg.ssaa ? 3.2 : 1.0;
        double dummyScale = 1.0 + Math.max(0, cfg.export_dummy_frames);
        double effRenderFps = Math.max(2.0, base1080Fps / (Math.pow(Math.max(0.25, pxScale), 0.72) * ssaaScale * dummyScale));
        // Estimate warmup frames on cuts/timelapses + tick-stepping overhead during fast timelapses
        int estCutWarmupTotal = cfg.anti_gap_cuts
                ? (Math.max(1, keptSegs.size()) + Math.min(20, stats.cameraKeyframes / 3)) * Math.max(0, cfg.cut_warmup_frames)
                : 0;
        double tlExtraTicks = Math.max(0.0, (rawSpanSec - cutRemSec - finalOutSec) * 20.0);
        double tlTickOverheadSec = tlExtraTicks / 1800.0; // ~1800 replay ticks/sec headless stepping
        double postMuxSec = (hasActiveCutsInExp || hasMcsmSongs || cfg.normalize_game_sfx)
                ? Math.max(2.0, finalOutSec * 0.025) : 0.0;
        double estSecMid = ((totalOutFrames + estCutWarmupTotal) / effRenderFps) + tlTickOverheadSec + postMuxSec;
        double estSecFast = Math.max(1.0, estSecMid * (isCalibrated ? 0.85 : 0.72));
        double estSecSlow = Math.max(2.0, estSecMid * (isCalibrated ? 1.18 : 1.38));
        ImGuiBridge.textColored(0.75f, 0.94f, 0.78f, 1.0f, String.format(Locale.ROOT,
                "  Est. Time:    ~%s - %s  (@ ~%.0f render fps · %s%s)",
                fmtSec(estSecFast), fmtSec(estSecSlow), effRenderFps,
                isCalibrated ? "calibrated to your PC" : "est. from live FPS",
                cfg.ssaa ? " · SSAA slow!" : ""));

        // Count songs active inside [range[0]..range[1]]
        int songsInRange = 0;
        if (hasMcsmSongs) {
            double rStartPost = CutManager.cutAdjustedVideoSeconds(doc.cuts, range[0]);
            double rEndPost = CutManager.cutAdjustedVideoSeconds(doc.cuts, range[1]);
            for (SidecarData.MusicConfig s : doc.songs) {
                if (s == null) continue;
                String tr = (s.track_name == null || s.track_name.isEmpty()) ? "mcsm music" : s.track_name;
                int[] tks = FlashbackBridge.getAudioTicksForTrack(tr);
                int sTick = (tks != null && tks.length > 0) ? tks[0] : range[0];
                double sPost = CutManager.cutAdjustedVideoSeconds(doc.cuts, sTick);
                double sDur = (s.clip_length > 0.1) ? (s.clip_length / Math.max(0.5, s.speed))
                        : ((s.duration != null && s.duration > 0.1) ? Math.max(0.5, (s.duration - Math.max(0.0, s.offset)) / Math.max(0.5, s.speed)) : 120.0);
                if (sPost < rEndPost - 0.05 && (sPost + sDur) > rStartPost + 0.05) songsInRange++;
            }
        }
        String sfxSummary = !cfg.record_audio ? "Audio OFF"
                : String.format(Locale.ROOT, "%d song(s) in range · MC SFX %s @ %d%%%s",
                songsInRange,
                cfg.normalize_game_sfx ? "Norm" : "Raw",
                Math.round((hasTimeWarp ? cfg.timelapse_game_vol : cfg.normal_game_vol) * 100.0f),
                cfg.youtube_master_lufs ? " · YT -14 LUFS" : "");
        ImGuiBridge.textColored(0.76f, 0.82f, 0.90f, 1.0f, "  Audio Mix:    " + sfxSummary);

        if (hasActiveCutsInExp) {
            ImGuiBridge.textColored(1.0f, 0.58f, 0.58f, 1.0f, String.format(Locale.ROOT,
                    "  [SMART CUT]   Skips -%s completely -> renders ONLY %d kept segment(s) (0 flash frames!)",
                    fmtSec(cutRemSec), keptSegs.size()));
        }
        if (CutManager.isSmartExportActive()) {
            ImGuiBridge.textColored(0.55f, 0.90f, 1.0f, 1.0f, CutManager.getSmartExportStatus());
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Cancel Smart Cut##exp_cancel_cut")) {
                CutManager.cancelSmartExport();
            }
        }

        boolean blockedByOverwrite = fileExists && !exportAllowOverwrite;
        boolean busy = FlashbackBridge.isExporting() || CutManager.isSmartExportActive() || audioRendering || postExportMuxing;
        if (ImGuiBridge.button("Export Clip Now (" + outPath.getFileName() + ")##exp_now")) {
            if (busy) {
                exportStatusIsError = true;
                exportStatusMsg = "Wait until the current audio render / export finishes.";
            } else if (blockedByOverwrite) {
                exportStatusIsError = true;
                exportStatusMsg = "File already exists! Click 'Next free #' or tick 'Allow overwrite'.";
            } else {
                triggerManagedExport(doc, cfg, outPath, range[0], range[1], handoffSong[0], handoffInfo, false);
            }
        }
        ImGuiBridge.sameLine();
        int qCount = FlashbackBridge.exportQueueCount();
        String qLbl = qCount > 0 ? ("+ Add to Queue (" + qCount + ")") : "+ Add to Queue";
        if (ImGuiBridge.button(qLbl + "##exp_queue")) {
            if (busy) {
                exportStatusIsError = true;
                exportStatusMsg = "Wait until audio rendering finishes.";
            } else if (blockedByOverwrite) {
                exportStatusIsError = true;
                exportStatusMsg = "File already exists! Click 'Next free #' or tick 'Allow overwrite'.";
            } else {
                triggerManagedExport(doc, cfg, outPath, range[0], range[1], handoffSong[0], handoffInfo, true);
            }
        }
        if (ImGuiBridge.smallButton("Sync & Open Flashback Export Dialog")) {
            prepareMusicTracksForExport(cfg.record_audio, cfg.auto_enable_music_tracks);
            FlashbackBridge.syncFlashbackExportDefaults(
                    cfg.width, cfg.height, cfg.fps, cfg.bitrate_mbps,
                    cfg.record_audio, cfg.stereo_audio, cfg.no_gui, cfg.ssaa, cfg.reset_rng,
                    cfg.active_folder, range[0], range[1]);
            if (FlashbackBridge.openNativeExportWindow()) {
                exportStatusIsError = false;
                exportStatusMsg = "Synced all settings & folder into Flashback's Export dialog!";
            } else {
                exportStatusIsError = true;
                exportStatusMsg = "Could not open Flashback's Export dialog (use File -> Export to video).";
            }
        }

        if (!exportStatusMsg.isEmpty()) {
            if (exportStatusIsError) {
                ImGuiBridge.textColored(1.0f, 0.45f, 0.35f, 1.0f, exportStatusMsg);
            } else {
                ImGuiBridge.textColored(0.45f, 0.95f, 0.55f, 1.0f, exportStatusMsg);
            }
        }

        // --- 5. CLIPS ALREADY IN THIS FOLDER ----------------------------------------------------
        ImGuiBridge.separator();
        List<ExportHelper.ClipFile> existingClips = ExportHelper.listClipsInFolder(cfg.active_folder);
        if (ImGuiBridge.checkbox("Clips in this folder (" + existingClips.size() + ")##exp_show_clips", showExportFolderClips)) {
            showExportFolderClips = !showExportFolderClips;
        }
        if (showExportFolderClips) {
            if (existingClips.isEmpty()) {
                ImGuiBridge.textColored(0.72f, 0.76f, 0.82f, 1.0f, "  (No clips yet — your first export will create this folder!)");
            } else {
                for (ExportHelper.ClipFile cf : existingClips) {
                    ImGuiBridge.text("  " + cf.name + "  (" + ExportHelper.formatBytes(cf.sizeBytes) + ")");
                }
            }
        }

        ImGuiBridge.endChild();
    }

    private static void refreshLive1xSongStarts(SidecarData.PanelDoc doc) {
        if (doc == null || doc.songs == null) return;
        int[] expRange = FlashbackBridge.exportRange();
        live1xSongStartVidSec.clear();
        for (SidecarData.MusicConfig s : doc.songs) {
            if (s == null) continue;
            String tr = (s.track_name == null || s.track_name.isEmpty()) ? "mcsm music" : s.track_name;
            int[] ticks = FlashbackBridge.getAudioTicksForTrack(tr);
            int sTick = (ticks != null && ticks.length > 0) ? ticks[0] : expRange[0];
            live1xSongStartVidSec.put(s.id, CutManager.cutAdjustedVideoSeconds(doc.cuts, sTick));
        }
        live1xLastModCount = FlashbackBridge.editorModCount();
    }

    public static int getPendingCutInTick() {
        return cutInTick;
    }

    private static boolean showProximityPanel = false;
    private static double proxRadius = 32.0;
    private static final java.util.Set<String> groupCamExcluded = new java.util.HashSet<>();
    private static boolean autoFollowGroup = false;
    private static float groupCamPitchDeg = 32f;
    private static float groupCamYawDeg = 45f;
    private static float groupCamMargin = 1.25f;
    private static String proxCachedUuid = "";
    private static double proxCachedRad = -1.0;
    private static int proxCachedTrackHash = -1;
    private static java.util.List<ReplayPathScanner.ProximityWindow> proxCachedWindows = java.util.Collections.emptyList();

    private static java.util.List<net.minecraft.world.entity.player.Player> getLoadedOtherPlayers() {
        net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
        java.util.List<net.minecraft.world.entity.player.Player> out = new java.util.ArrayList<>();
        if (mc == null || mc.level == null) return out;
        try {
            for (net.minecraft.world.entity.player.Player p : mc.level.players()) {
                if (p == null || p == mc.player) continue;
                out.add(p);
            }
            out.sort(java.util.Comparator.comparing(p -> p.getName() != null ? p.getName().getString().toLowerCase(Locale.ROOT) : ""));
        } catch (Throwable ignored) {}
        return out;
    }

    private static int countLoadedOtherPlayers() {
        return getLoadedOtherPlayers().size();
    }

    private static java.util.List<String> getTabOnlyOnlineNames(java.util.Set<String> loadedLower) {
        java.util.List<String> out = new java.util.ArrayList<>();
        net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
        if (mc == null || mc.getConnection() == null) return out;
        try {
            for (Object info : mc.getConnection().getOnlinePlayers()) {
                if (info == null) continue;
                String nm = null;
                try {
                    Object prof = info.getClass().getMethod("getProfile").invoke(info);
                    if (prof != null) {
                        try { nm = (String) prof.getClass().getMethod("name").invoke(prof); }
                        catch (NoSuchMethodException e) { nm = (String) prof.getClass().getMethod("getName").invoke(prof); }
                    }
                } catch (Throwable ignored) {}
                if (nm == null || nm.isBlank()) continue;
                if (!loadedLower.contains(nm.toLowerCase(Locale.ROOT))) {
                    out.add(nm);
                }
            }
            out.sort(String.CASE_INSENSITIVE_ORDER);
        } catch (Throwable ignored) {}
        return out;
    }

    private static void sendReplayCommandSafe(String cmd) {
        net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
        if (mc == null || cmd == null || cmd.isBlank()) return;
        mc.execute(() -> {
            try {
                if (mc.getConnection() != null) {
                    mc.getConnection().sendCommand(cmd);
                }
            } catch (Throwable ignored) {}
        });
    }

    private static void moveFreeCamera(double x, double y, double z, float yaw, float pitch) {
        moveFreeCamera(x, y, z, yaw, pitch, false);
    }

    private static void moveFreeCamera(double x, double y, double z, float yaw, float pitch, boolean syncServerTp) {
        net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
        if (mc == null) return;
        mc.execute(() -> {
            try {
                if (mc.player == null) return;
                if (mc.getCameraEntity() != null && mc.getCameraEntity() != mc.player) {
                    if (mc.getConnection() != null) {
                        mc.getConnection().sendCommand("spectate");
                    }
                    mc.setCameraEntity(mc.player);
                }
                mc.player.setPos(x, y, z);
                mc.player.xo = x; mc.player.yo = y; mc.player.zo = z;
                mc.player.setYRot(yaw);
                mc.player.setXRot(pitch);
                mc.player.setYHeadRot(yaw);
                mc.player.yRotO = yaw;
                mc.player.xRotO = pitch;
                if (syncServerTp && mc.getConnection() != null) {
                    mc.getConnection().sendCommand(String.format(Locale.ROOT,
                            "tp @s %.2f %.2f %.2f %.1f %.1f", x, y, z, yaw, pitch));
                }
            } catch (Throwable ignored) {}
        });
    }

    /** Computes [camX, camY, camZ, yawDeg, pitchDeg] that comfortably frames ALL points at once. */
    private static double[] computeGroupFramingCamera(java.util.List<double[]> pts) {
        if (pts == null || pts.isEmpty()) return null;
        double minX = Double.MAX_VALUE, maxX = -Double.MAX_VALUE;
        double minY = Double.MAX_VALUE, maxY = -Double.MAX_VALUE;
        double minZ = Double.MAX_VALUE, maxZ = -Double.MAX_VALUE;
        for (double[] p : pts) {
            if (p[0] < minX) minX = p[0];
            if (p[0] > maxX) maxX = p[0];
            if (p[1] < minY) minY = p[1];
            if (p[1] > maxY) maxY = p[1];
            if (p[2] < minZ) minZ = p[2];
            if (p[2] > maxZ) maxZ = p[2];
        }
        double midX = (minX + maxX) * 0.5;
        double midY = (minY + maxY) * 0.5 + 1.1;
        double midZ = (minZ + maxZ) * 0.5;
        double span = Math.sqrt((maxX - minX) * (maxX - minX) + (maxY - minY) * (maxY - minY) + (maxZ - minZ) * (maxZ - minZ));
        double halfR = Math.max(3.5, span * 0.5 + 2.2);

        double fovDeg = 70.0;
        try {
            net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
            if (mc != null && mc.options != null) {
                Integer fv = mc.options.fov().get();
                if (fv != null && fv >= 30 && fv <= 120) fovDeg = fv;
            }
        } catch (Throwable ignored) {}
        double dist = Math.max(8.5, (halfR / Math.tan(Math.toRadians(fovDeg * 0.48))) * groupCamMargin);
        dist = Math.min(115.0, dist);

        double azRad = Math.toRadians(groupCamYawDeg);
        double elRad = Math.toRadians(groupCamPitchDeg);
        double horiz = dist * Math.cos(elRad);
        double camX = midX + Math.sin(azRad) * horiz;
        double camY = midY + Math.sin(elRad) * dist;
        double camZ = midZ + Math.cos(azRad) * horiz;

        double dx = midX - camX;
        double dy = midY - camY;
        double dz = midZ - camZ;
        double hDist = Math.max(1e-4, Math.hypot(dx, dz));
        float yaw = (float) Math.toDegrees(Math.atan2(-dx, dz));
        float pitch = (float) -Math.toDegrees(Math.atan2(dy, hDist));
        return new double[]{camX, camY, camZ, yaw, pitch};
    }

    private static java.util.List<double[]> getSelectedGroupPositions() {
        java.util.List<net.minecraft.world.entity.player.Player> loaded = getLoadedOtherPlayers();
        java.util.List<double[]> pts = new java.util.ArrayList<>();
        for (net.minecraft.world.entity.player.Player p : loaded) {
            String nm = p.getName() != null ? p.getName().getString() : "";
            if (!groupCamExcluded.contains(nm)) {
                pts.add(new double[]{p.getX(), p.getY(), p.getZ()});
            }
        }
        return pts;
    }

    private static void frameSelectedGroupNow(boolean dropKeyframe) {
        java.util.List<double[]> pts = getSelectedGroupPositions();
        if (pts.isEmpty()) {
            camKeyToast = "No loaded players selected right now (jump to a Proximity Meetup below!).";
            camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
            return;
        }
        double[] cam = computeGroupFramingCamera(pts);
        if (cam == null) return;
        moveFreeCamera(cam[0], cam[1], cam[2], (float) cam[3], (float) cam[4], true);
        if (dropKeyframe) {
            int tick = FlashbackBridge.currentTick();
            String err = FlashbackBridge.insertCameraKeyframeAt(tick, cam[0], cam[1], cam[2], (float) cam[3], (float) cam[4]);
            camKeyToast = err.isEmpty()
                    ? String.format(Locale.ROOT, "Added Group Camera Keyframe framing %d player(s) @ %s!", pts.size(), fmtTick(tick))
                    : err;
        } else {
            camKeyToast = String.format(Locale.ROOT, "Framed %d player(s) in one shot! (Drag or use Orbit/Angle, then press K to keyframe)", pts.size());
        }
        camKeyToastUntilMs = System.currentTimeMillis() + 3200L;
    }

    private static void tickAutoFollowGroupCamera() {
        if (FlashbackBridge.isMovingCamera()) return;
        java.util.List<double[]> pts = getSelectedGroupPositions();
        if (pts.isEmpty()) return;
        double[] target = computeGroupFramingCamera(pts);
        if (target == null) return;
        net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
        if (mc == null || mc.player == null) return;
        // Smooth damping so camera glides nicely as players walk around together
        double alpha = 0.14;
        double nx = mc.player.getX() + (target[0] - mc.player.getX()) * alpha;
        double ny = mc.player.getY() + (target[1] - mc.player.getY()) * alpha;
        double nz = mc.player.getZ() + (target[2] - mc.player.getZ()) * alpha;
        float dyaw = wrapDeg((float) target[3] - mc.player.getYRot());
        float dpitch = (float) target[4] - mc.player.getXRot();
        moveFreeCamera(nx, ny, nz, mc.player.getYRot() + dyaw * (float) alpha, mc.player.getXRot() + dpitch * (float) alpha);
    }

    private static float wrapDeg(float deg) {
        while (deg > 180f) deg -= 360f;
        while (deg < -180f) deg += 360f;
        return deg;
    }

    private static void autoKeyframeProximityMeetup(ReplayPathScanner.ProximityWindow w) {
        if (w == null) return;
        java.util.List<ReplayPathScanner.PlayerTrack> trs = ReplayPathScanner.getTracks();
        java.util.Set<String> want = new java.util.HashSet<>(w.players);
        int step = 60; // every 3.0s drop a smooth group-framing Camera keyframe
        int added = 0;
        for (int t = w.startTick; t <= w.endTick; t += step) {
            java.util.List<double[]> pts = new java.util.ArrayList<>();
            for (ReplayPathScanner.PlayerTrack tr : trs) {
                if (!want.contains(tr.name)) continue;
                float[] p = ReplayPathScanner.sampleAt(tr, t);
                if (p != null) pts.add(new double[]{p[0], p[1], p[2]});
            }
            if (pts.size() >= 2) {
                double[] cam = computeGroupFramingCamera(pts);
                if (cam != null) {
                    String err = FlashbackBridge.insertCameraKeyframeAt(t, cam[0], cam[1], cam[2], (float) cam[3], (float) cam[4]);
                    if (err.isEmpty()) added++;
                }
            }
        }
        FlashbackBridge.goToTick(w.startTick);
        camKeyToast = added > 0
                ? String.format(Locale.ROOT, "Placed %d Group Camera keyframes covering %s (%s - %s)!",
                added, String.join(" + ", w.players), fmtTick(w.startTick), fmtTick(w.endTick))
                : "Could not place group keyframes for this window.";
        camKeyToastUntilMs = System.currentTimeMillis() + 4500L;
    }

    private static void drawProximityAndGroupPanel(SidecarData.PanelDoc doc) {
        ImGuiBridge.separator();
        ImGuiBridge.textColored(0.45f, 0.96f, 0.65f, 1.0f,
                "NEARBY PLAYERS, PROXIMITY & SEE MULTIPLE PEOPLE AT ONCE");

        net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
        double[] camPose = PlayerPathOverlay.readCameraPose(mc);
        java.util.List<net.minecraft.world.entity.player.Player> loaded = getLoadedOtherPlayers();
        java.util.Set<String> loadedLower = new java.util.HashSet<>();
        for (net.minecraft.world.entity.player.Player p : loaded) {
            if (p.getName() != null) loadedLower.add(p.getName().getString().toLowerCase(Locale.ROOT));
        }

        // 1) LIVE LOADED RIGHT NOW (actual world entities, NOT Tab List!)
        if (loaded.isEmpty()) {
            ImGuiBridge.textColored(0.95f, 0.72f, 0.35f, 1.0f, "  Loaded in world right now: 0 other players (scrub or pick a Meetup below)");
        } else {
            // Compute closest pairwise distance among currently loaded players
            double closestPair = Double.MAX_VALUE;
            for (int i = 0; i < loaded.size(); i++) {
                for (int j = i + 1; j < loaded.size(); j++) {
                    double d = loaded.get(i).position().distanceTo(loaded.get(j).position());
                    if (d < closestPair) closestPair = d;
                }
            }
            String pairInfo = (loaded.size() >= 2 && closestPair < Double.MAX_VALUE)
                    ? String.format(Locale.ROOT, "  |  Closest pair: %.0fm apart", closestPair)
                    : "  |  Solo in render distance";
            ImGuiBridge.textColored(0.60f, 0.95f, 0.72f, 1.0f,
                    "Loaded in world right now (" + loaded.size() + ")" + pairInfo);

            boolean isSpec = mc != null && mc.player != null && mc.getCameraEntity() != null && mc.getCameraEntity() != mc.player;
            if (isSpec) {
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Exit Spectate##prx_exit_spec")) {
                    sendReplayCommandSafe("spectate");
                    if (mc != null && mc.player != null) {
                        mc.execute(() -> {
                            try { if (mc.player != null) mc.setCameraEntity(mc.player); } catch (Throwable ignored) {}
                        });
                    }
                }
            }

            for (int i = 0; i < loaded.size(); i++) {
                net.minecraft.world.entity.player.Player p = loaded.get(i);
                String nm = p.getName() != null ? p.getName().getString() : ("Player" + i);
                boolean inc = !groupCamExcluded.contains(nm);
                if (ImGuiBridge.smallButton((inc ? "[x] " : "[ ] ") + nm + "##prx_inc_" + i)) {
                    if (inc) groupCamExcluded.add(nm); else groupCamExcluded.remove(nm);
                }
                ImGuiBridge.sameLine();
                double dCam = camPose != null
                        ? Math.sqrt(Math.pow(p.getX() - camPose[0], 2) + Math.pow(p.getY() - camPose[1], 2) + Math.pow(p.getZ() - camPose[2], 2))
                        : 0.0;
                ImGuiBridge.textColored(0.80f, 0.85f, 0.92f, 1.0f, String.format(Locale.ROOT, "%.0fm", dCam));
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("TP##prx_tp_" + i)) {
                    autoFollowGroup = false;
                    java.util.List<double[]> one = java.util.Collections.singletonList(new double[]{p.getX(), p.getY(), p.getZ()});
                    double[] c = computeGroupFramingCamera(one);
                    if (c != null) moveFreeCamera(c[0], c[1], c[2], (float) c[3], (float) c[4], true);
                }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Spectate##prx_sp_" + i)) {
                    autoFollowGroup = false;
                    sendReplayCommandSafe("spectate " + p.getUUID());
                }
            }
        }

        // Clearly separate Tab-List-only players (online elsewhere on server, NOT in this replay's render range right now)
        java.util.List<String> tabOnly = getTabOnlyOnlineNames(loadedLower);
        if (!tabOnly.isEmpty()) {
            ImGuiBridge.textColored(0.62f, 0.66f, 0.74f, 1.0f,
                    "Online elsewhere / NOT in range now (" + tabOnly.size() + "): " + String.join(", ", tabOnly));
        }

        // 2) SEE MULTIPLE PEOPLE AT ONCE — Group Framing Camera & Preview-Only Radar
        if (ImGuiBridge.smallButton("Frame All Selected Now##grp_frame_now")) {
            frameSelectedGroupNow(false);
        }
        ImGuiBridge.tooltip("Positions your camera so ALL checked loaded players fit comfortably inside one frame at once.");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton((autoFollowGroup ? "[Auto-Follow Group: ON]" : "Auto-Follow Group: OFF") + "##grp_auto")) {
            autoFollowGroup = !autoFollowGroup;
            camKeyToast = autoFollowGroup
                    ? "Auto-Follow Group ON — camera automatically keeps all selected players in frame!"
                    : "Auto-Follow Group OFF";
            camKeyToastUntilMs = System.currentTimeMillis() + 2600L;
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("+ Keyframe Group View##grp_kf")) {
            frameSelectedGroupNow(true);
        }
        ImGuiBridge.sameLine();
        boolean radOn = PlayerPathOverlay.isRadarEnabled();
        if (ImGuiBridge.smallButton((radOn ? "[Radar & Pointers: ON]" : "Radar & Pointers: OFF") + "##grp_rad")) {
            PlayerPathOverlay.setRadarEnabled(!radOn);
            camKeyToast = PlayerPathOverlay.isRadarEnabled()
                    ? "Live Multi-Player Radar & Edge Pointers ON (preview-only — NEVER exported!)"
                    : "Live Multi-Player Radar & Edge Pointers OFF";
            camKeyToastUntilMs = System.currentTimeMillis() + 2600L;
        }

        // Quick camera angle / orbit / zoom presets for Group Framing
        ImGuiBridge.text("Angle:");
        float[] pitches = {18f, 32f, 48f, 65f};
        String[] pLabels = {"Low", "Mid", "High", "Top"};
        for (int i = 0; i < pitches.length; i++) {
            ImGuiBridge.sameLine();
            boolean sel = Math.abs(groupCamPitchDeg - pitches[i]) < 2f;
            if (ImGuiBridge.smallButton((sel ? "[" + pLabels[i] + "]" : pLabels[i]) + "##grp_p_" + i)) {
                groupCamPitchDeg = pitches[i];
                frameSelectedGroupNow(false);
            }
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Orbit -45##grp_ol")) {
            groupCamYawDeg = wrapDeg(groupCamYawDeg - 45f);
            frameSelectedGroupNow(false);
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Orbit +45##grp_or")) {
            groupCamYawDeg = wrapDeg(groupCamYawDeg + 45f);
            frameSelectedGroupNow(false);
        }
        ImGuiBridge.sameLine();
        float[] margins = {1.0f, 1.25f, 1.65f};
        String[] mLabels = {"Tight", "Balanced", "Wide"};
        for (int i = 0; i < margins.length; i++) {
            ImGuiBridge.sameLine();
            boolean sel = Math.abs(groupCamMargin - margins[i]) < 0.05f;
            if (ImGuiBridge.smallButton((sel ? "[" + mLabels[i] + "]" : mLabels[i]) + "##grp_m_" + i)) {
                groupCamMargin = margins[i];
                frameSelectedGroupNow(false);
            }
        }

        // 3) WHOLE-REPLAY PROXIMITY WINDOWS (when 2+ players actually enter proximity in this file)
        String curUid = FlashbackBridge.currentReplayUuid();
        ReplayPathScanner.ensureScannedAsync(curUid, doc != null ? doc.file : "");
        java.util.List<ReplayPathScanner.PlayerTrack> trs = ReplayPathScanner.getTracks();
        ImGuiBridge.text("Meetup radius:");
        double[] rOpts = {16.0, 32.0, 64.0, 160.0};
        String[] rLbls = {"16m (Close)", "32m (Area)", "64m (Nearby)", "160m (Loaded)"};
        for (int i = 0; i < rOpts.length; i++) {
            ImGuiBridge.sameLine();
            boolean sel = Math.abs(proxRadius - rOpts[i]) < 0.5;
            if (ImGuiBridge.smallButton((sel ? "[" + rLbls[i] + "]" : rLbls[i]) + "##prx_r_" + i)) {
                proxRadius = rOpts[i];
            }
        }
        if (ReplayPathScanner.isScanning()) {
            ImGuiBridge.textColored(0.95f, 0.85f, 0.45f, 1.0f, "  " + ReplayPathScanner.getStatusText());
        } else if (!trs.isEmpty()) {
            int th = trs.size() * 31 + (trs.isEmpty() ? 0 : trs.get(0).size());
            if (!curUid.equals(proxCachedUuid) || Math.abs(proxCachedRad - proxRadius) > 0.5 || proxCachedTrackHash != th) {
                proxCachedUuid = curUid;
                proxCachedRad = proxRadius;
                proxCachedTrackHash = th;
                proxCachedWindows = ReplayPathScanner.computeProximityWindows(proxRadius, 2, 2.0);
            }
            if (proxCachedWindows.isEmpty()) {
                ImGuiBridge.textColored(0.75f, 0.78f, 0.84f, 1.0f,
                        "  No 2+ players within " + (int) proxRadius + "m in this recording (" + trs.size() + " player track(s) found).");
            } else {
                ImGuiBridge.textColored(0.55f, 0.90f, 1.0f, 1.0f,
                        "  Together windows (" + proxCachedWindows.size() + ") — click Go or Auto-Cam:");
                int showMax = Math.min(8, proxCachedWindows.size());
                for (int i = 0; i < showMax; i++) {
                    ReplayPathScanner.ProximityWindow w = proxCachedWindows.get(i);
                    String whoStr = String.join(" + ", w.players);
                    if (ImGuiBridge.smallButton("Go##prx_go_" + i)) {
                        FlashbackBridge.goToTick(w.startTick);
                    }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("Go + Frame##prx_gf_" + i)) {
                        FlashbackBridge.goToTick(w.startTick);
                        groupCamExcluded.clear();
                        autoFollowGroup = true;
                        camKeyToast = "Jumped to " + fmtTick(w.startTick) + " & enabled Auto-Follow Group for " + whoStr + "!";
                        camKeyToastUntilMs = System.currentTimeMillis() + 3200L;
                    }
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton("+ Auto-Cam##prx_ac_" + i)) {
                        autoKeyframeProximityMeetup(w);
                    }
                    ImGuiBridge.sameLine();
                    ImGuiBridge.text(String.format(Locale.ROOT, "[%s-%s] %s (min %.0fm)",
                            fmtTick(w.startTick), fmtTick(w.endTick), whoStr, w.minDist));
                }
            }
            // Show exact time span each player actually exists in this replay file
            StringBuilder spans = new StringBuilder("Present in this file: ");
            for (int i = 0; i < trs.size(); i++) {
                ReplayPathScanner.PlayerTrack tr = trs.get(i);
                if (i > 0) spans.append(" | ");
                spans.append(tr.name).append(" (")
                        .append(fmtTick(tr.ticks[0])).append("-").append(fmtTick(tr.ticks[tr.ticks.length - 1])).append(")");
            }
            ImGuiBridge.textColored(0.65f, 0.74f, 0.86f, 1.0f, spans.toString());
        }
        ImGuiBridge.separator();
    }

    private static void drawPathTraceOptions(SidecarData.PanelDoc doc) {
        ImGuiBridge.separator();
        ImGuiBridge.textColored(0.35f, 0.95f, 1.0f, 1.0f,
                "3D PLAYER PATH TRACING (PREVIEW-ONLY · NEVER EXPORTED)");
        String st = ReplayPathScanner.getStatusText();
        if (!st.isEmpty()) {
            ImGuiBridge.sameLine();
            ImGuiBridge.textColored(0.70f, 0.80f, 0.90f, 1.0f, "  [" + st + "]");
        }
        ImGuiBridge.text("Future lookahead:");
        int[] fOpts = {15, 30, 60, 120, 600};
        String[] fLbls = {"15s", "30s", "60s", "2m", "10m"};
        for (int i = 0; i < fOpts.length; i++) {
            ImGuiBridge.sameLine();
            boolean sel = PlayerPathOverlay.getFutureSec() == fOpts[i];
            if (ImGuiBridge.smallButton((sel ? "[" + fLbls[i] + "]" : fLbls[i]) + "##pt_fut_" + i)) {
                PlayerPathOverlay.setFutureSec(fOpts[i]);
            }
        }
        ImGuiBridge.text("Past trail:");
        int[] pOpts = {0, 10, 30};
        String[] pLbls = {"Off", "10s", "30s"};
        for (int i = 0; i < pOpts.length; i++) {
            ImGuiBridge.sameLine();
            boolean sel = PlayerPathOverlay.getPastSec() == pOpts[i];
            if (ImGuiBridge.smallButton((sel ? "[" + pLbls[i] + "]" : pLbls[i]) + "##pt_past_" + i)) {
                PlayerPathOverlay.setPastSec(pOpts[i]);
            }
        }
        java.util.List<ReplayPathScanner.PlayerTrack> trs = ReplayPathScanner.getTracks();
        if (!trs.isEmpty()) {
            ImGuiBridge.text("Players:");
            for (int i = 0; i < trs.size(); i++) {
                ReplayPathScanner.PlayerTrack tr = trs.get(i);
                ImGuiBridge.sameLine();
                boolean shown = !PlayerPathOverlay.isPlayerHidden(tr.name);
                if (ImGuiBridge.smallButton((shown ? "[" + tr.name + "]" : tr.name) + "##pt_pl_" + i)) {
                    PlayerPathOverlay.togglePlayerHidden(tr.name);
                }
            }
        }
        ImGuiBridge.separator();
    }

    private static void drawInGameAreaTimelapseSection(SidecarData.PanelDoc doc) {
        ImGuiBridge.separator();
        ImGuiBridge.textColored(0.45f, 0.92f, 1.0f, 1.0f, "SMART AREA TIMELAPSE (AUTO-SKIP BREAKS)");
        if (ImGuiBridge.smallButton("Set Area = Here##at_here")) {
            double[] pose = PlayerPathOverlay.readCameraPose(net.minecraft.client.Minecraft.getInstance());
            if (pose != null) {
                areaCx = Math.round(pose[0] * 10.0) / 10.0;
                areaCy = Math.round(pose[1] * 10.0) / 10.0;
                areaCz = Math.round(pose[2] * 10.0) / 10.0;
                areaSet = true;
                PlayerPathOverlay.setAreaRing(true, areaCx, areaCy, areaCz, areaRadius);
                ReplayPathScanner.ensureScannedAsync(FlashbackBridge.currentReplayUuid(), doc != null ? doc.file : "");
                tlStatusIsError = false;
                tlStatusMsg = String.format(Locale.ROOT, "Area center set @ (%.0f, %.0f, %.0f) r=%.0f — scanning player paths!",
                        areaCx, areaCy, areaCz, areaRadius);
            }
        }
        ImGuiBridge.sameLine();
        if (areaSet) {
            ImGuiBridge.text(String.format(Locale.ROOT, "(%.0f, %.0f, %.0f)", areaCx, areaCy, areaCz));
            ImGuiBridge.sameLine();
            boolean ringOn = PlayerPathOverlay.isAreaRingShown();
            if (ImGuiBridge.smallButton((ringOn ? "[Hide 3D Ring]" : "Show 3D Ring") + "##at_ring")) {
                PlayerPathOverlay.setAreaRing(!ringOn, areaCx, areaCy, areaCz, areaRadius);
            }
        } else {
            ImGuiBridge.textColored(0.68f, 0.72f, 0.78f, 1.0f, "Fly to a build & click 'Set Area = Here'");
        }
        if (areaSet) {
            ImGuiBridge.text("Radius:");
            double[] rOpts = {32.0, 55.0, 80.0, 120.0};
            for (int i = 0; i < rOpts.length; i++) {
                ImGuiBridge.sameLine();
                boolean sel = Math.abs(areaRadius - rOpts[i]) < 1.0;
                if (ImGuiBridge.smallButton((sel ? "[" + (int) rOpts[i] + "b]" : ((int) rOpts[i] + "b")) + "##at_r_" + i)) {
                    areaRadius = rOpts[i];
                    if (PlayerPathOverlay.isAreaRingShown()) {
                        PlayerPathOverlay.setAreaRing(true, areaCx, areaCy, areaCz, areaRadius);
                    }
                }
            }
            ImGuiBridge.sameLine();
            ImGuiBridge.text(" Speed:");
            double[] sOpts = {8.0, 15.0, 25.0, 40.0};
            for (int i = 0; i < sOpts.length; i++) {
                ImGuiBridge.sameLine();
                boolean sel = Math.abs(areaSpeed - sOpts[i]) < 0.5;
                if (ImGuiBridge.smallButton((sel ? "[" + (int) sOpts[i] + "x]" : ((int) sOpts[i] + "x")) + "##at_s_" + i)) {
                    areaSpeed = sOpts[i];
                }
            }
            java.util.List<ReplayPathScanner.PlayerTrack> trs = ReplayPathScanner.getTracks();
            if (!trs.isEmpty()) {
                ImGuiBridge.text("Builder:");
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton(("Any".equals(areaPlayerFilter) ? "[Any]" : "Any") + "##at_p_any")) {
                    areaPlayerFilter = "Any";
                }
                for (int i = 0; i < trs.size(); i++) {
                    String pn = trs.get(i).name;
                    ImGuiBridge.sameLine();
                    if (ImGuiBridge.smallButton((pn.equals(areaPlayerFilter) ? "[" + pn + "]" : pn) + "##at_p_" + i)) {
                        areaPlayerFilter = pn;
                    }
                }
            } else {
                ImGuiBridge.textColored(0.95f, 0.85f, 0.45f, 1.0f, "  " + ReplayPathScanner.getStatusText());
            }
            if (ImGuiBridge.button("Build Area Timelapse (Auto-Skip Breaks)##at_build")) {
                if (trs.isEmpty()) {
                    ReplayPathScanner.ensureScannedAsync(FlashbackBridge.currentReplayUuid(), doc != null ? doc.file : "");
                    tlStatusIsError = true;
                    tlStatusMsg = "Still scanning player paths — click again in a second once Ready!";
                } else {
                    java.util.List<int[]> wins = ReplayPathScanner.computeAreaWindows(
                            areaCx, areaCz, areaRadius, areaPlayerFilter, areaMinGapSec);
                    if (wins.isEmpty()) {
                        tlStatusIsError = true;
                        tlStatusMsg = String.format(Locale.ROOT, "No player entered radius %.0fb of (%.0f, %.0f)!", areaRadius, areaCx, areaCz);
                    } else {
                        WorldCaptionManager.pushUndo("Build Smart Area Timelapse");
                        if (doc.cuts == null) doc.cuts = new java.util.ArrayList<>();
                        doc.cuts.clear();
                        int totT = Math.max(1, FlashbackBridge.totalTicks());
                        int cursor = 0;
                        for (int[] w : wins) {
                            if (w[0] - cursor >= 20) {
                                SidecarData.CutSpan cs = new SidecarData.CutSpan();
                                cs.start_tick = cursor; cs.end_tick = w[0]; cs.enabled = true; cs.label = "Away break";
                                cs.normalize();
                                doc.cuts.add(cs);
                            }
                            cursor = Math.max(cursor, w[1]);
                        }
                        if (totT - cursor >= 20) {
                            SidecarData.CutSpan cs = new SidecarData.CutSpan();
                            cs.start_tick = cursor; cs.end_tick = totT; cs.enabled = true; cs.label = "Away tail";
                            cs.normalize();
                            doc.cuts.add(cs);
                        }
                        int addedTl = 0;
                        double totOut = 0.0;
                        for (int[] w : wins) {
                            double spanSec = Math.max(1.0, (w[1] - w[0]) / 20.0);
                            double outSec = Math.max(1.0, Math.round((spanSec / areaSpeed) * 10.0) / 10.0);
                            double soft = (tlSoftRampSec > 0.05 && outSec >= 5.0) ? tlSoftRampSec : 0.0;
                            String err = FlashbackBridge.addTimelapseSpan(w[0], w[1], outSec,
                                    tlSoftStart ? soft : 0.0, tlSoftEnd ? soft : 0.0);
                            if (err.isEmpty()) { addedTl++; totOut += outSec; }
                        }
                        WorldCaptionManager.saveNow();
                        TimelineMusicOverlay.invalidateDurationCache(null);
                        live1xLastModCount = Integer.MIN_VALUE;
                        tlStatusIsError = false;
                        tlStatusMsg = String.format(Locale.ROOT,
                                "Area Timelapse ready! %d build window(s) @ %.0fx (~%.0fs output), %d away break(s) auto-cut!",
                                addedTl, areaSpeed, totOut, doc.cuts.size());
                        camKeyToast = tlStatusMsg;
                        camKeyToastUntilMs = System.currentTimeMillis() + 4000L;
                    }
                }
            }
        }
    }

    private static void applyPendingAreaTimelapse(SidecarData.PanelDoc doc) {
        SidecarData.PendingAreaTimelapse plan = doc.pending_area_timelapse;
        if (plan == null) return;
        int addedTl = 0;
        if (plan.spans != null) {
            for (SidecarData.AreaTimelapseSpan sp : plan.spans) {
                if (sp == null || sp.end_tick <= sp.start_tick + 10) continue;
                String err = FlashbackBridge.addTimelapseSpan(
                        sp.start_tick, sp.end_tick, Math.max(1.0, sp.output_sec), sp.soft_sec, sp.soft_sec);
                if (err.isEmpty()) addedTl++;
            }
        }
        // Optional fixed / pan / orbit / zoom_in / pull_back / crane_rise / top_down camera keyframes!
        if (!"none".equalsIgnoreCase(plan.cam_mode) && plan.spans != null && !plan.spans.isEmpty()) {
            int firstTick = plan.spans.get(0).start_tick;
            int lastTick = plan.spans.get(plan.spans.size() - 1).end_tick;
            String mode = plan.cam_mode != null ? plan.cam_mode.trim().toLowerCase(Locale.ROOT) : "fixed";
            double baseDist = Math.max(12.0, plan.cam_dist);
            double baseDy = Math.max(5.0, plan.cam_height);
            double baseAzRad = Math.toRadians(plan.cam_azimuth_deg);

            double x1, y1, z1;
            float yaw1, pitch1;
            if (plan.use_exact_cam) {
                x1 = plan.cam_x;
                y1 = plan.cam_y;
                z1 = plan.cam_z;
                yaw1 = plan.cam_yaw;
                pitch1 = plan.cam_pitch;
                baseDist = Math.max(12.0, Math.hypot(x1 - plan.center_x, z1 - plan.center_z));
                baseDy = Math.max(5.0, y1 - plan.center_y);
                baseAzRad = Math.atan2(x1 - plan.center_x, z1 - plan.center_z);
            } else if ("top_down".equals(mode)) {
                double tdH = Math.max(38.0, baseDy * 1.45);
                x1 = plan.center_x + Math.sin(baseAzRad) * 2.5;
                y1 = plan.center_y + tdH;
                z1 = plan.center_z + Math.cos(baseAzRad) * 2.5;
                float[] yp1 = lookAtYawPitch(x1, y1, z1, plan.center_x, plan.center_y + 1.0, plan.center_z);
                yaw1 = yp1[0];
                pitch1 = yp1[1];
            } else {
                x1 = plan.center_x + Math.sin(baseAzRad) * baseDist;
                y1 = plan.center_y + baseDy;
                z1 = plan.center_z + Math.cos(baseAzRad) * baseDist;
                float[] yp1 = lookAtYawPitch(x1, y1, z1, plan.center_x, plan.center_y + 2.0, plan.center_z);
                yaw1 = yp1[0];
                pitch1 = yp1[1];
            }

            if (("pan".equals(mode) || "orbit".equals(mode)) && lastTick > firstTick + 20) {
                double arcDeg = plan.pan_arc_deg != 0.0 ? plan.pan_arc_deg : ("orbit".equals(mode) ? 180.0 : 35.0);
                int steps = Math.max(2, Math.min(13, (int) Math.ceil(Math.abs(arcDeg) / 30.0) + 1));
                for (int si = 0; si < steps; si++) {
                    double frac = (double) si / (double) (steps - 1);
                    int tk = firstTick + (int) Math.round(frac * (lastTick - firstTick));
                    double az = baseAzRad + Math.toRadians(arcDeg * frac);
                    double kx = plan.center_x + Math.sin(az) * baseDist;
                    double kz = plan.center_z + Math.cos(az) * baseDist;
                    float[] kyp = lookAtYawPitch(kx, y1, kz, plan.center_x, plan.center_y + 2.0, plan.center_z);
                    FlashbackBridge.insertCameraKeyframeAt(tk, kx, y1, kz, kyp[0], kyp[1]);
                }
            } else if ("zoom_in".equals(mode) && lastTick > firstTick + 20) {
                double dStart = Math.min(180.0, baseDist * 1.65);
                double yStart = plan.center_y + baseDy * 1.32;
                double sx = plan.center_x + Math.sin(baseAzRad) * dStart;
                double sz = plan.center_z + Math.cos(baseAzRad) * dStart;
                float[] syp = lookAtYawPitch(sx, yStart, sz, plan.center_x, plan.center_y + 2.0, plan.center_z);
                FlashbackBridge.insertCameraKeyframeAt(firstTick, sx, yStart, sz, syp[0], syp[1]);
                FlashbackBridge.insertCameraKeyframeAt(lastTick, x1, y1, z1, yaw1, pitch1);
                x1 = sx; y1 = yStart; z1 = sz; yaw1 = syp[0]; pitch1 = syp[1];
            } else if ("pull_back".equals(mode) && lastTick > firstTick + 20) {
                double dStart = Math.max(14.0, baseDist * 0.55);
                double yStart = plan.center_y + Math.max(6.0, baseDy * 0.65);
                double sx = plan.center_x + Math.sin(baseAzRad) * dStart;
                double sz = plan.center_z + Math.cos(baseAzRad) * dStart;
                float[] syp = lookAtYawPitch(sx, yStart, sz, plan.center_x, plan.center_y + 2.0, plan.center_z);
                double dEnd = Math.min(180.0, baseDist * 1.45);
                double yEnd = plan.center_y + baseDy * 1.28;
                double ex = plan.center_x + Math.sin(baseAzRad) * dEnd;
                double ez = plan.center_z + Math.cos(baseAzRad) * dEnd;
                float[] eyp = lookAtYawPitch(ex, yEnd, ez, plan.center_x, plan.center_y + 2.0, plan.center_z);
                FlashbackBridge.insertCameraKeyframeAt(firstTick, sx, yStart, sz, syp[0], syp[1]);
                FlashbackBridge.insertCameraKeyframeAt(lastTick, ex, yEnd, ez, eyp[0], eyp[1]);
                x1 = sx; y1 = yStart; z1 = sz; yaw1 = syp[0]; pitch1 = syp[1];
            } else if ("crane_rise".equals(mode) && lastTick > firstTick + 20) {
                double yLow = plan.center_y + Math.max(5.0, Math.min(11.0, baseDy * 0.25));
                double dLow = Math.max(14.0, baseDist * 0.82);
                double sx = plan.center_x + Math.sin(baseAzRad) * dLow;
                double sz = plan.center_z + Math.cos(baseAzRad) * dLow;
                float[] syp = lookAtYawPitch(sx, yLow, sz, plan.center_x, plan.center_y + 3.0, plan.center_z);
                double yHigh = plan.center_y + Math.max(baseDy * 1.25, baseDy + 16.0);
                double ex = plan.center_x + Math.sin(baseAzRad) * (baseDist * 1.12);
                double ez = plan.center_z + Math.cos(baseAzRad) * (baseDist * 1.12);
                float[] eyp = lookAtYawPitch(ex, yHigh, ez, plan.center_x, plan.center_y + 2.0, plan.center_z);
                FlashbackBridge.insertCameraKeyframeAt(firstTick, sx, yLow, sz, syp[0], syp[1]);
                FlashbackBridge.insertCameraKeyframeAt(lastTick, ex, yHigh, ez, eyp[0], eyp[1]);
                x1 = sx; y1 = yLow; z1 = sz; yaw1 = syp[0]; pitch1 = syp[1];
            } else if ("top_down".equals(mode) && lastTick > firstTick + 20) {
                FlashbackBridge.insertCameraKeyframeAt(firstTick, x1, y1, z1, yaw1, pitch1);
                double y2 = y1 + 14.0;
                float[] yp2 = lookAtYawPitch(x1, y2, z1, plan.center_x, plan.center_y + 1.0, plan.center_z);
                FlashbackBridge.insertCameraKeyframeAt(lastTick, x1, y2, z1, yp2[0], yp2[1]);
            } else {
                FlashbackBridge.insertCameraKeyframeAt(firstTick, x1, y1, z1, yaw1, pitch1);
                if (lastTick > firstTick + 20) {
                    // Lock fixed camera cleanly at both start and end so it never drifts!
                    FlashbackBridge.insertCameraKeyframeAt(lastTick, x1, y1, z1, yaw1, pitch1);
                }
            }
            // Also move the live free-cam straight to the starting camera spot so you immediately see the framing!
            moveFreeCamera(x1, y1, z1, yaw1, pitch1, true);
        }
        areaCx = plan.center_x; areaCy = plan.center_y; areaCz = plan.center_z;
        areaRadius = plan.radius; areaSet = true;
        doc.pending_area_timelapse = null;
        WorldCaptionManager.saveNow();
        TimelineMusicOverlay.invalidateDurationCache(null);
        camKeyToast = String.format(Locale.ROOT,
                "Auto-applied Smart Area Timelapse: %d build window(s) + %d away break(s) cut!",
                addedTl, doc.cuts != null ? doc.cuts.size() : 0);
        camKeyToastUntilMs = System.currentTimeMillis() + 5000L;
    }

    private static float[] lookAtYawPitch(double fx, double fy, double fz, double tx, double ty, double tz) {
        double dx = tx - fx, dy = ty - fy, dz = tz - fz;
        double horiz = Math.sqrt(dx * dx + dz * dz);
        float yaw = (float) Math.toDegrees(Math.atan2(-dx, dz));
        float pitch = (float) Math.toDegrees(-Math.atan2(dy, Math.max(1e-5, horiz)));
        return new float[]{yaw, pitch};
    }

    private static void markCutInAtPlayhead() {
        cutInTick = Math.max(0, FlashbackBridge.currentTick());
        cutStatusIsError = false;
        cutStatusMsg = "Cut Start set @ " + fmtTick(cutInTick) + " — scrub to end & press C (or click Cut Out)!";
        camKeyToast = cutStatusMsg;
        camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
        TimelineMusicOverlay.invalidateDurationCache(null);
    }

    private static void markCutOutAtPlayhead(SidecarData.PanelDoc doc) {
        int cur = Math.max(0, FlashbackBridge.currentTick());
        cutOutTick = cur;
        if (cutInTick < 0) {
            cutStatusIsError = false;
            cutStatusMsg = "Cut End set @ " + fmtTick(cur) + " — scrub to start & press X, then click + Add Cut.";
            camKeyToast = cutStatusMsg;
            camKeyToastUntilMs = System.currentTimeMillis() + 2800L;
            return;
        }
        int s = Math.min(cutInTick, cur);
        int e = Math.max(cutInTick, cur);
        addCutSpanToDoc(doc, s, e, "");
    }

    private static void addCutSpanToDoc(SidecarData.PanelDoc doc, int startTick, int endTick, String label) {
        if (doc == null) return;
        if (endTick <= startTick + 5) {
            cutStatusIsError = true;
            cutStatusMsg = "Cut must be at least 0.25s long (mark Cut Start and Cut End at different ticks).";
            camKeyToast = cutStatusMsg;
            camKeyToastUntilMs = System.currentTimeMillis() + 2600L;
            return;
        }
        if (doc.cuts == null) doc.cuts = new java.util.ArrayList<>();
        WorldCaptionManager.pushUndo("Add Cut " + fmtTick(startTick) + "->" + fmtTick(endTick));
        SidecarData.CutSpan cs = new SidecarData.CutSpan();
        cs.start_tick = startTick;
        cs.end_tick = endTick;
        cs.enabled = true;
        cs.label = label == null ? "" : label;
        cs.normalize();
        doc.cuts.add(cs);
        doc.cuts.sort(java.util.Comparator.comparingInt(c -> c.start_tick));
        WorldCaptionManager.markDirty();
        cutInTick = -1;
        cutOutTick = -1;
        TimelineMusicOverlay.invalidateDurationCache(null);
        live1xLastModCount = Integer.MIN_VALUE;
        if (doc.songs != null && !doc.songs.isEmpty() && !live1xPreviewOn) {
            startLive1xPreview(doc);
        }
        double remSec = Math.max(0.0, FlashbackBridge.videoSecondsAt(endTick) - FlashbackBridge.videoSecondsAt(startTick));
        cutStatusIsError = false;
        cutStatusMsg = String.format(Locale.ROOT,
                "Cut #%d added (%s -> %s, -%s) — auto-skips on play & skipped on export! (Alt+Z to undo)",
                doc.cuts.size(), fmtTick(startTick), fmtTick(endTick), fmtSec(remSec));
        camKeyToast = cutStatusMsg;
        camKeyToastUntilMs = System.currentTimeMillis() + 3400L;
    }

    private static void drawCutStudio(SidecarData.PanelDoc doc) {
        if (doc == null) return;
        if (doc.cuts == null) doc.cuts = new java.util.ArrayList<>();
        ImGuiBridge.separator();
        ImGuiBridge.textColored(1.0f, 0.52f, 0.52f, 1.0f, "TRUE CUT LIST  |  ZERO EXTRA TIMELINE TRACKS");

        if (ImGuiBridge.smallButton("Set Cut In (X)##cs_in")) {
            markCutInAtPlayhead();
        }
        ImGuiBridge.sameLine();
        ImGuiBridge.text(cutInTick >= 0 ? fmtTick(cutInTick) : "(unset)");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Set Cut Out (C)##cs_out")) {
            markCutOutAtPlayhead(doc);
        }
        ImGuiBridge.sameLine();
        ImGuiBridge.text(cutOutTick >= 0 ? fmtTick(cutOutTick) : "(unset)");
        if (cutInTick >= 0 && cutOutTick > cutInTick + 5) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("+ Add Cut##cs_add")) {
                addCutSpanToDoc(doc, cutInTick, cutOutTick, "");
            }
        }
        if (cutInTick >= 0 || cutOutTick >= 0) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Reset In/Out##cs_rst")) {
                cutInTick = -1;
                cutOutTick = -1;
                TimelineMusicOverlay.invalidateDurationCache(null);
            }
        }

        // 1-click migration for any old 1-tick Skip #N Flashback tracks!
        java.util.List<FlashbackBridge.TimelapseSpan> existingT = FlashbackBridge.listTimelapses();
        java.util.List<FlashbackBridge.TimelapseSpan> legacySkips = new java.util.ArrayList<>();
        for (FlashbackBridge.TimelapseSpan ts : existingT) {
            if (ts != null && ts.outputTicks <= 2) legacySkips.add(ts);
        }
        if (!legacySkips.isEmpty()) {
            if (ImGuiBridge.smallButton("Convert " + legacySkips.size() + " Skip Track(s) -> Clean Cut List##cs_mig")) {
                WorldCaptionManager.pushUndo("Convert Skip Tracks to Cuts");
                for (int i = legacySkips.size() - 1; i >= 0; i--) {
                    FlashbackBridge.TimelapseSpan ts = legacySkips.get(i);
                    SidecarData.CutSpan cs = new SidecarData.CutSpan();
                    cs.start_tick = ts.startTick;
                    cs.end_tick = ts.endTick;
                    cs.enabled = true;
                    cs.normalize();
                    doc.cuts.add(cs);
                    FlashbackBridge.removeTimelapseTrack(ts.trackIndex);
                }
                doc.cuts.sort(java.util.Comparator.comparingInt(c -> c.start_tick));
                WorldCaptionManager.markDirty();
                TimelineMusicOverlay.invalidateDurationCache(null);
                live1xLastModCount = Integer.MIN_VALUE;
                cutStatusIsError = false;
                cutStatusMsg = "Converted " + legacySkips.size() + " Skip track(s) into zero-track Cut List!";
            }
        }

        int totalT = Math.max(1, FlashbackBridge.totalTicks());
        double rawDur = FlashbackBridge.videoSecondsAt(totalT);
        double remSec = CutManager.totalRemovedSec(doc.cuts, 0, totalT);
        double finalDur = Math.max(0.0, rawDur - remSec);
        ImGuiBridge.textColored(0.75f, 0.85f, 0.95f, 1.0f, String.format(Locale.ROOT,
                "Cuts: %d  |  Removed: -%s  |  Final video: %s (from %s)",
                doc.cuts.size(), fmtSec(remSec), fmtSec(finalDur), fmtSec(rawDur)));
        if (!doc.cuts.isEmpty()) {
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Clear All##cs_clr")) {
                WorldCaptionManager.pushUndo("Clear all cuts");
                doc.cuts.clear();
                editingCutId = "";
                WorldCaptionManager.markDirty();
                TimelineMusicOverlay.invalidateDurationCache(null);
                live1xLastModCount = Integer.MIN_VALUE;
            }
        }

        for (int i = 0; i < doc.cuts.size(); i++) {
            SidecarData.CutSpan cs = doc.cuts.get(i);
            if (cs == null) continue;
            double cRem = Math.max(0.0, FlashbackBridge.videoSecondsAt(cs.end_tick) - FlashbackBridge.videoSecondsAt(cs.start_tick));
            if (ImGuiBridge.smallButton((cs.enabled ? "[ON]" : "OFF") + "##cs_en_" + i)) {
                WorldCaptionManager.pushUndo("Toggle Cut #" + (i + 1));
                cs.enabled = !cs.enabled;
                WorldCaptionManager.markDirty();
                TimelineMusicOverlay.invalidateDurationCache(null);
                live1xLastModCount = Integer.MIN_VALUE;
            }
            ImGuiBridge.sameLine();
            String rowTxt = String.format(Locale.ROOT, "#%d  %s -> %s  (-%s)",
                    i + 1, fmtTick(cs.start_tick), fmtTick(cs.end_tick), fmtSec(cRem));
            if (cs.enabled) ImGuiBridge.textColored(1.0f, 0.72f, 0.72f, 1.0f, rowTxt);
            else ImGuiBridge.textColored(0.58f, 0.62f, 0.68f, 1.0f, rowTxt);
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("In##cs_gi_" + i)) {
                FlashbackBridge.goToTick(Math.max(0, cs.start_tick - 20));
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Out##cs_go_" + i)) {
                FlashbackBridge.goToTick(cs.end_tick);
            }
            ImGuiBridge.sameLine();
            boolean isEd = cs.id.equals(editingCutId);
            if (ImGuiBridge.smallButton((isEd ? "[Done]" : "Edit") + "##cs_ed_" + i)) {
                editingCutId = isEd ? "" : cs.id;
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("To TL##cs_tl_" + i)) {
                String terr = FlashbackBridge.addTimelapseSpan(cs.start_tick, cs.end_tick, 15.0, 1.5, 1.5);
                if (terr.isEmpty()) {
                    WorldCaptionManager.pushUndo("Convert Cut to Timelapse");
                    doc.cuts.remove(i);
                    WorldCaptionManager.markDirty();
                    TimelineMusicOverlay.invalidateDurationCache(null);
                    live1xLastModCount = Integer.MIN_VALUE;
                    cutStatusIsError = false;
                    cutStatusMsg = "Converted cut into a 15s soft timelapse!";
                    break;
                } else {
                    cutStatusIsError = true;
                    cutStatusMsg = terr;
                }
            }
            ImGuiBridge.sameLine();
            if (ImGuiBridge.smallButton("Del##cs_dl_" + i)) {
                WorldCaptionManager.pushUndo("Delete Cut #" + (i + 1));
                doc.cuts.remove(i);
                if (isEd) editingCutId = "";
                WorldCaptionManager.markDirty();
                TimelineMusicOverlay.invalidateDurationCache(null);
                live1xLastModCount = Integer.MIN_VALUE;
                break;
            }

            if (isEd) {
                ImGuiBridge.text("   Start:");
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("-5s##cs_sm5_" + i)) { cs.start_tick = Math.max(0, cs.start_tick - 100); WorldCaptionManager.markDirty(); TimelineMusicOverlay.invalidateDurationCache(null); live1xLastModCount = Integer.MIN_VALUE; }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("-1s##cs_sm1_" + i)) { cs.start_tick = Math.max(0, cs.start_tick - 20); WorldCaptionManager.markDirty(); TimelineMusicOverlay.invalidateDurationCache(null); live1xLastModCount = Integer.MIN_VALUE; }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("+1s##cs_sp1_" + i)) { cs.start_tick = Math.min(cs.end_tick - 10, cs.start_tick + 20); WorldCaptionManager.markDirty(); TimelineMusicOverlay.invalidateDurationCache(null); live1xLastModCount = Integer.MIN_VALUE; }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("+5s##cs_sp5_" + i)) { cs.start_tick = Math.min(cs.end_tick - 10, cs.start_tick + 100); WorldCaptionManager.markDirty(); TimelineMusicOverlay.invalidateDurationCache(null); live1xLastModCount = Integer.MIN_VALUE; }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Here##cs_sh_" + i)) {
                    int ct = FlashbackBridge.currentTick();
                    if (ct < cs.end_tick - 5) { cs.start_tick = ct; WorldCaptionManager.markDirty(); TimelineMusicOverlay.invalidateDurationCache(null); live1xLastModCount = Integer.MIN_VALUE; }
                }

                ImGuiBridge.text("   End:  ");
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("-5s##cs_em5_" + i)) { cs.end_tick = Math.max(cs.start_tick + 10, cs.end_tick - 100); WorldCaptionManager.markDirty(); TimelineMusicOverlay.invalidateDurationCache(null); live1xLastModCount = Integer.MIN_VALUE; }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("-1s##cs_em1_" + i)) { cs.end_tick = Math.max(cs.start_tick + 10, cs.end_tick - 20); WorldCaptionManager.markDirty(); TimelineMusicOverlay.invalidateDurationCache(null); live1xLastModCount = Integer.MIN_VALUE; }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("+1s##cs_ep1_" + i)) { cs.end_tick = Math.min(totalT, cs.end_tick + 20); WorldCaptionManager.markDirty(); TimelineMusicOverlay.invalidateDurationCache(null); live1xLastModCount = Integer.MIN_VALUE; }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("+5s##cs_ep5_" + i)) { cs.end_tick = Math.min(totalT, cs.end_tick + 100); WorldCaptionManager.markDirty(); TimelineMusicOverlay.invalidateDurationCache(null); live1xLastModCount = Integer.MIN_VALUE; }
                ImGuiBridge.sameLine();
                if (ImGuiBridge.smallButton("Here##cs_eh_" + i)) {
                    int ct = FlashbackBridge.currentTick();
                    if (ct > cs.start_tick + 5) { cs.end_tick = ct; WorldCaptionManager.markDirty(); TimelineMusicOverlay.invalidateDurationCache(null); live1xLastModCount = Integer.MIN_VALUE; }
                }
            }
        }

        if (!cutStatusMsg.isEmpty()) {
            if (cutStatusIsError) ImGuiBridge.textColored(1.0f, 0.45f, 0.35f, 1.0f, cutStatusMsg);
            else ImGuiBridge.textColored(0.45f, 0.95f, 0.55f, 1.0f, cutStatusMsg);
        }
        ImGuiBridge.separator();
    }

    public static boolean isLive1xPreviewOn() {
        return live1xPreviewOn;
    }

    private static void drawDayHudOptions(SidecarData.PanelDoc doc) {
        if (doc == null) return;
        if (doc.day_counter == null) doc.day_counter = new SidecarData.DayCounterConfig();
        SidecarData.DayCounterConfig dc = doc.day_counter;
        dc.normalize();

        ImGuiBridge.separator();
        ImGuiBridge.textColored(1.0f, 0.86f, 0.35f, 1.0f, "MINECRAFT DAY HUD OPTIONS");

        if (ImGuiBridge.checkbox("Show Day HUD on screen##day_ena", dc.enabled)) {
            WorldCaptionManager.pushUndo("Toggle Day HUD");
            dc.enabled = !dc.enabled;
            WorldCaptionManager.markDirty();
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Show Time & Phase##day_time", dc.show_time)) {
            WorldCaptionManager.pushUndo("Toggle Day HUD time");
            dc.show_time = !dc.show_time;
            WorldCaptionManager.markDirty();
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.checkbox("Sun/Moon Icon##day_ico", dc.show_icon)) {
            WorldCaptionManager.pushUndo("Toggle Day HUD icon");
            dc.show_icon = !dc.show_icon;
            WorldCaptionManager.markDirty();
        }
        if (ImGuiBridge.checkbox("Preview only (hide in exported MP4)##day_pvonly", dc.preview_only)) {
            WorldCaptionManager.pushUndo("Toggle Day HUD preview-only");
            dc.preview_only = !dc.preview_only;
            WorldCaptionManager.markDirty();
        }

        ImGuiBridge.text("Pos:");
        String[] posIds = {"top-left", "top-center", "top-right", "bottom-left", "bottom-right"};
        String[] posLbls = {"Top-L", "Top-C", "Top-R", "Bot-L", "Bot-R"};
        for (int i = 0; i < posIds.length; i++) {
            ImGuiBridge.sameLine();
            boolean sel = posIds[i].equals(dc.position);
            if (ImGuiBridge.smallButton((sel ? "[" + posLbls[i] + "]" : posLbls[i]) + "##day_pos_" + i)) {
                WorldCaptionManager.pushUndo("Move Day HUD");
                dc.position = posIds[i];
                WorldCaptionManager.markDirty();
            }
        }

        ImGuiBridge.text("Style:");
        String[] stIds = {"card", "minimal", "cinematic"};
        String[] stLbls = {"Card", "Minimal", "Cinematic"};
        for (int i = 0; i < stIds.length; i++) {
            ImGuiBridge.sameLine();
            boolean sel = stIds[i].equals(dc.style);
            if (ImGuiBridge.smallButton((sel ? "[" + stLbls[i] + "]" : stLbls[i]) + "##day_st_" + i)) {
                WorldCaptionManager.pushUndo("Style Day HUD");
                dc.style = stIds[i];
                WorldCaptionManager.markDirty();
            }
        }
        ImGuiBridge.sameLine();
        ImGuiBridge.text("  Day #:");
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton((dc.day_offset == 0 ? "[Day 0=First]" : "Day 0=First") + "##day_off0")) {
            dc.day_offset = 0; WorldCaptionManager.markDirty();
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton((dc.day_offset == 1 ? "[Day 1=First]" : "Day 1=First") + "##day_off1")) {
            dc.day_offset = 1; WorldCaptionManager.markDirty();
        }

        float[] scArr = {(float) dc.scale};
        ImGuiBridge.setNextItemWidth(140f);
        if (ImGuiBridge.sliderFloat("Scale##day_sc", scArr, 0.5f, 2.2f)) {
            dc.scale = Math.round(scArr[0] * 20.0) / 20.0;
            WorldCaptionManager.markDirty();
        }
        ImGuiBridge.sameLine();
        if (dayPrefixImStr == null) dayPrefixImStr = ImGuiBridge.newImString(32, dc.prefix);
        if (!dc.prefix.equals(ImGuiBridge.getImString(dayPrefixImStr))) {
            ImGuiBridge.setImString(dayPrefixImStr, dc.prefix);
        }
        ImGuiBridge.setNextItemWidth(95f);
        if (ImGuiBridge.inputText("Prefix##day_pfx", dayPrefixImStr)) {
            dc.prefix = ImGuiBridge.getImString(dayPrefixImStr);
            WorldCaptionManager.markDirty();
        }
        ImGuiBridge.sameLine();
        if (ImGuiBridge.smallButton("Reset##day_rst")) {
            WorldCaptionManager.pushUndo("Reset Day HUD");
            dc.resetDefaults();
            ImGuiBridge.setImString(dayPrefixImStr, dc.prefix);
            WorldCaptionManager.markDirty();
        }
        ImGuiBridge.separator();
    }

    private static java.util.List<String> collectSongWavs(SidecarData.PanelDoc doc) {
        java.util.List<String> out = new java.util.ArrayList<>();
        if (doc == null || doc.songs == null) return out;
        for (SidecarData.MusicConfig s : doc.songs) {
            if (s == null) continue;
            String wav = (s.timeline_file != null && !s.timeline_file.isBlank()) ? s.timeline_file
                    : ((s.wav != null && !s.wav.isBlank()) ? s.wav : s.file);
            if (wav != null && !wav.isBlank()) out.add(wav);
        }
        return out;
    }

    private static void ensureLive1xTracksMuted(SidecarData.PanelDoc doc) {
        if (doc == null || doc.songs == null || doc.songs.isEmpty()) return;
        java.util.List<String> trackNames = new java.util.ArrayList<>();
        for (SidecarData.MusicConfig s : doc.songs) {
            if (s == null) continue;
            String tr = (s.track_name == null || s.track_name.isEmpty()) ? "mcsm music" : s.track_name;
            trackNames.add(tr);
        }
        java.util.List<String> newlyMuted = FlashbackBridge.setAudioTracksEnabled(trackNames, false);
        if (!newlyMuted.isEmpty()) {
            java.util.Set<String> merged = new java.util.LinkedHashSet<>(live1xMutedTracks);
            merged.addAll(newlyMuted);
            live1xMutedTracks = new java.util.ArrayList<>(merged);
            FlashbackBridge.stopFlashbackAudio();
        }
    }

    private static void startLive1xPreview(SidecarData.PanelDoc doc) {
        if (doc == null || doc.songs == null || doc.songs.isEmpty()) return;
        refreshLive1xSongStarts(doc);
        live1xMutedTracks = new java.util.ArrayList<>();
        ensureLive1xTracksMuted(doc);
        FlashbackBridge.stopFlashbackAudio();
        live1xReplayUuid = FlashbackBridge.currentReplayUuid() != null ? FlashbackBridge.currentReplayUuid() : "";
        live1xPreviewOn = true;
        live1xLastModCount = FlashbackBridge.editorModCount();
        // Preload ALL songs in this replay into RAM so Song 1 -> Song 2 transitions have 0ms gap!
        MusicPlayer.preloadAll(collectSongWavs(doc));
        tlStatusIsError = false;
        tlStatusMsg = "1x Export Preview ON — all Flashback music tracks muted & preloaded into RAM!";
        camKeyToast = "1x Export Music Preview ON — press P to play!";
        camKeyToastUntilMs = System.currentTimeMillis() + 3500L;
    }

    private static void stopLive1xPreview() {
        if (!live1xPreviewOn && live1xMutedTracks.isEmpty()) return;
        live1xPreviewOn = false;
        MusicPlayer.setEnabled(false);
        MusicPlayer.stopAndUnload();
        if (!live1xMutedTracks.isEmpty()) {
            FlashbackBridge.setAudioTracksEnabled(live1xMutedTracks, true);
            live1xMutedTracks = java.util.Collections.emptyList();
        }
        live1xSongStartVidSec.clear();
        live1xReplayUuid = "";
        live1xLastModCount = Integer.MIN_VALUE;
    }

    private static void tickLive1xPreview(SidecarData.PanelDoc doc, boolean paused, double videoSec) {
        if (doc == null || doc.songs == null || doc.songs.isEmpty()) {
            MusicPlayer.stopAndUnload();
            return;
        }
        int curMod = FlashbackBridge.editorModCount();
        if (curMod != live1xLastModCount) {
            refreshLive1xSongStarts(doc);
            // Guarantee no newly added/re-enabled Flashback music track can ever double-play during 1x preview!
            ensureLive1xTracksMuted(doc);
        }
        // Pick the song active at the current real output video second
        SidecarData.MusicConfig active = null;
        double activeStart = 0.0;
        for (SidecarData.MusicConfig s : doc.songs) {
            if (s == null) continue;
            double st = live1xSongStartVidSec.getOrDefault(s.id, 0.0);
            if (videoSec >= st - 0.02 && (active == null || st >= activeStart)) {
                active = s;
                activeStart = st;
            }
        }
        if (active == null) {
            active = doc.songs.get(0);
            activeStart = live1xSongStartVidSec.getOrDefault(active.id, 0.0);
        }
        String wav = (active.timeline_file != null && !active.timeline_file.isBlank()) ? active.timeline_file
                : ((active.wav != null && !active.wav.isBlank()) ? active.wav : active.file);
        MusicPlayer.updateRealTimePreview(wav, activeStart, paused, false, videoSec);
    }

    /** Current Christmas Chests mode ("off", "auto", or "on") from shared MCSM config. */
    public static String christmasChestsMode() {
        try {
            ExportHelper.Config cfg = ExportHelper.loadConfig();
            if (cfg != null && cfg.christmas_chests != null) {
                return cfg.christmas_chests;
            }
        } catch (Throwable ignored) {}
        return "off";
    }

    /** Live per-frame check used by {@code ChestChristmasMixin} across MC 1.21.5–26.1+. */
    public static boolean effectiveChristmasChests() {
        String mode = christmasChestsMode();
        if ("off".equals(mode)) return false;
        if ("on".equals(mode)) return true;
        java.time.LocalDate today = java.time.LocalDate.now();
        return today.getMonthValue() == 12 && today.getDayOfMonth() >= 24 && today.getDayOfMonth() <= 26;
    }

    /**
     * Stops live 1x preview and automatically turns ON all disabled/muted Flashback AUDIO timeline
     * tracks before exporting (unless {@code autoEnableMusicTracks} or {@code recordAudio} is OFF).
     */
    public static void prepareMusicTracksForExport(boolean recordAudio, boolean autoEnableMusicTracks) {
        stopLive1xPreview();
        if (recordAudio && autoEnableMusicTracks) {
            int enabled = FlashbackBridge.setAllAudioTracksEnabled(true);
            if (enabled > 0) {
                camKeyToast = "Auto-enabled " + enabled + " music timeline track(s) for export";
                camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
            }
        }
    }

    /** Called by {@code FlashbackExportAudioMixin} whenever Flashback's native Export dialog opens. */
    public static void onBeforeNativeExportDialog() {
        ExportHelper.Config cfg = ExportHelper.loadConfig();
        prepareMusicTracksForExport(cfg.record_audio, cfg.auto_enable_music_tracks);
    }

    private static void triggerManagedExport(SidecarData.PanelDoc doc, ExportHelper.Config cfg,
                                             java.nio.file.Path outPath, int startTick, int endTick,
                                             SidecarData.MusicConfig handoffSong, double[] handoffInfo,
                                             boolean queueOnly) {
        // Automatically turn ON all muted/disabled music timeline tracks unless user explicitly opted out
        prepareMusicTracksForExport(cfg.record_audio, cfg.auto_enable_music_tracks);
        // Save any unsaved caption/music/HUD edits before exporting
        WorldCaptionManager.saveNow();

        // Optional seamless song continuation handoff for the next clip
        if (cfg.auto_handoff_song && handoffSong != null && handoffInfo != null) {
            MusicHandoff.save(handoffSong, handoffInfo[0], doc.name);
        }

        // Smart Multi-Segment Export: when active MCSM Cuts exist inside [startTick, endTick], render
        // ONLY the kept segments (never wasting GPU time on cut footage!) and losslessly concat + 1x mux!
        if (!queueOnly && CutManager.hasActiveCutsInRange(doc, startTick, endTick)) {
            String cerr = CutManager.startSmartExport(doc, cfg, outPath, startTick, endTick, cfg.auto_mark_exported);
            if (!cerr.isEmpty()) {
                exportStatusIsError = true;
                exportStatusMsg = cerr;
            } else {
                exportStatusIsError = false;
                exportStatusMsg = CutManager.getSmartExportStatus();
            }
            return;
        }

        // Timelapse-Safe 1.0x Music Export is now handled universally inside ExportJob.run()
        // via FlashbackExportCutWarmupMixin + ExportCutWarmup (covers Export Now, Queue, Native Dialog, & Desktop!).
        boolean willMux1x = cfg.timelapse_safe_music && cfg.record_audio
                && doc != null && doc.songs != null && !doc.songs.isEmpty()
                && FlashbackBridge.hasTimelapseOrSpeedKeyframes();

        String jobName = outPath.getFileName().toString().replaceAll("\\.mp4$", "");
        String err = queueOnly
                ? FlashbackBridge.enqueueDirectExport(jobName, outPath,
                        cfg.width, cfg.height, startTick, endTick,
                        cfg.fps, cfg.bitrate_mbps,
                        cfg.record_audio, cfg.stereo_audio,
                        cfg.no_gui, cfg.ssaa, cfg.reset_rng)
                : FlashbackBridge.startDirectExport(jobName, outPath,
                        cfg.width, cfg.height, startTick, endTick,
                        cfg.fps, cfg.bitrate_mbps,
                        cfg.record_audio, cfg.stereo_audio,
                        cfg.no_gui, cfg.ssaa, cfg.reset_rng);

        if (!err.isEmpty()) {
            exportStatusIsError = true;
            exportStatusMsg = err;
            return;
        }
        exportStatusIsError = false;
        if (queueOnly) {
            exportClipNumber = Math.min(999, exportClipNumber + 1);
            exportAllowOverwrite = false;
            exportStatusMsg = "Added to Flashback Export Queue: " + outPath.getFileName()
                    + (willMux1x ? " (1x music auto-mux enabled)" : "");
        } else {
            pendingExportPath = outPath;
            pendingExportMarkSidecar = cfg.auto_mark_exported;
            pendingMutedAudioTracks = java.util.Collections.emptyList();
            pendingRealTimeTracks = java.util.Collections.emptyList();
            pendingTimelapseGameVol = cfg.timelapse_game_vol;
            sawExportRunning = false;
            exportStatusMsg = willMux1x
                    ? ("Exporting " + outPath.getFileName() + " (1x music will auto-mux on finish)...")
                    : ("Exporting " + outPath.getFileName() + " into " + cfg.active_project + "...");
        }
    }

    /** Shows a live toast & export status message from background post-export hooks (e.g. 1x music mux). */
    public static void postExportToast(String msg, boolean isError) {
        if (msg == null || msg.isEmpty()) return;
        exportStatusIsError = isError;
        exportStatusMsg = msg;
        camKeyToast = msg;
        camKeyToastUntilMs = System.currentTimeMillis() + 4500L;
    }

    /** Called by {@link McsmLink} when an export is triggered remotely from MCSM Desktop's Flashback Studio. */
    static void registerExternalPendingExport(SidecarData.PanelDoc doc, java.nio.file.Path outPath,
                                              int startTick, int endTick,
                                              boolean autoHandoff, boolean autoMark) {
        if (autoHandoff && doc != null) {
            SidecarData.MusicConfig[] songOut = new SidecarData.MusicConfig[1];
            double[] hInfo = computeSongHandoffAtTick(doc, startTick, endTick, songOut);
            if (songOut[0] != null && hInfo != null) {
                MusicHandoff.save(songOut[0], hInfo[0], doc.name);
            }
        }
        pendingExportPath = outPath;
        pendingExportMarkSidecar = autoMark;
        sawExportRunning = false;
        exportStatusIsError = false;
        exportStatusMsg = "Exporting " + outPath.getFileName() + " (launched from MCSM Studio)...";
    }

    private static void triggerMcsmUndo() {
        if (WorldCaptionManager.undo()) {
            captionTextSyncedId = "";
            npSyncedReplay = "";
            camKeyToast = WorldCaptionManager.lastHistoryMessage();
            timelineAudioMsg = camKeyToast;
            camKeyToastUntilMs = System.currentTimeMillis() + 2800L;
        } else {
            camKeyToast = "Nothing to undo";
            camKeyToastUntilMs = System.currentTimeMillis() + 1800L;
        }
    }

    private static void triggerMcsmRedo() {
        if (WorldCaptionManager.redo()) {
            captionTextSyncedId = "";
            npSyncedReplay = "";
            camKeyToast = WorldCaptionManager.lastHistoryMessage();
            timelineAudioMsg = camKeyToast;
            camKeyToastUntilMs = System.currentTimeMillis() + 2800L;
        } else {
            camKeyToast = "Nothing to redo";
            camKeyToastUntilMs = System.currentTimeMillis() + 1800L;
        }
    }

    private static void triggerAddCameraKeyframe() {
        triggerKeyframeShortcut(KF_SHORTCUTS[0]);
    }

    private static void triggerKeyframeAtLyricTick(String keyChoice, int tick, String lyricText) {
        String typeSimple = switch (keyChoice == null ? "camera" : keyChoice) {
            case "fov" -> "FOVKeyframeType";
            case "camera_shake" -> "CameraShakeKeyframeType";
            case "speed" -> "SpeedKeyframeType";
            case "freeze" -> "FreezeKeyframeType";
            case "time_of_day" -> "TimeOfDayKeyframeType";
            default -> "CameraKeyframeType";
        };
        String label = switch (keyChoice == null ? "camera" : keyChoice) {
            case "fov" -> "FOV";
            case "camera_shake" -> "Camera Shake";
            case "speed" -> "Speed";
            case "freeze" -> "Freeze";
            case "time_of_day" -> "Time of Day";
            default -> "Camera";
        };
        FlashbackBridge.KeyframeTriggerResult res = FlashbackBridge.triggerKeyframeAtTick(typeSimple, tick);
        if (!res.error.isEmpty()) {
            lyricStatusMsg = res.error;
            camKeyToast = res.error;
            camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
            return;
        }
        String shortLyr = lyricText == null ? "" : (lyricText.length() > 24 ? lyricText.substring(0, 24) + "..." : lyricText);
        if (res.inserted) {
            lyricStatusMsg = "Dropped " + label + " keyframe on '" + shortLyr + "' (" + fmtTick(res.tick) + ")!";
            camKeyToast = lyricStatusMsg;
            camKeyToastUntilMs = System.currentTimeMillis() + 2800L;
            return;
        }
        if (res.popup != null) {
            activeKfPopup = res.popup;
            activeKfLabel = label + " @ " + shortLyr;
            activeKfTypeSimple = typeSimple;
            activeKfTick = res.tick;
            lyricStatusMsg = "Opening " + label + " keyframe popup at lyric '" + shortLyr + "' (" + fmtTick(res.tick) + ")...";
        }
    }

    private static void triggerKeyframeShortcut(KfShortcut s) {
        FlashbackBridge.KeyframeTriggerResult res = FlashbackBridge.triggerKeyframeAtPlayhead(s.typeSimpleName);
        if (!res.error.isEmpty()) {
            camKeyToast = res.error;
            camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
            return;
        }
        if (res.inserted) {
            camKeyToast = "Added " + s.label + " keyframe at tick " + res.tick + " (" + fmtTick(res.tick) + ")";
            camKeyToastUntilMs = System.currentTimeMillis() + 2600L;
            return;
        }
        if (res.popup != null) {
            activeKfPopup = res.popup;
            activeKfLabel = s.label;
            activeKfTypeSimple = s.typeSimpleName;
            activeKfTick = res.tick;
        }
    }

    private static void renderActiveKeyframePopup() {
        if (activeKfPopup == null) return;
        if (ImGuiBridge.isKeyPressed(256 /* GLFW_KEY_ESCAPE */)) {
            activeKfPopup = null;
            return;
        }
        ImGuiBridge.setNextWindowSizeFirstUse(310f, 220f);
        if (ImGuiBridge.begin("Add " + activeKfLabel + " Keyframe (" + fmtTick(activeKfTick) + ")###mcsm_kf_popup")) {
            try {
                Object created = activeKfPopup.getClass().getMethod("render").invoke(activeKfPopup);
                if (created != null) {
                    String err = FlashbackBridge.insertKeyframeOnTrack(activeKfTypeSimple, activeKfTick, created);
                    camKeyToast = err.isEmpty()
                            ? ("Added " + activeKfLabel + " keyframe at tick " + activeKfTick + " (" + fmtTick(activeKfTick) + ")")
                            : err;
                    camKeyToastUntilMs = System.currentTimeMillis() + 2800L;
                    activeKfPopup = null;
                }
            } catch (Throwable t) {
                Throwable c = t.getCause() != null ? t.getCause() : t;
                camKeyToast = "Popup error: " + c.getMessage();
                camKeyToastUntilMs = System.currentTimeMillis() + 3000L;
                activeKfPopup = null;
            }
            ImGuiBridge.separator();
            if (ImGuiBridge.smallButton("Cancel (Esc)")) {
                activeKfPopup = null;
            }
        }
        ImGuiBridge.end();
    }

    private static String fmtTick(int tick) {
        int totalSec = Math.max(0, tick / 20);
        int mins = totalSec / 60;
        int secs = totalSec % 60;
        return String.format(Locale.ROOT, "%d:%02d", mins, secs);
    }
}
