package mcsm.link;

import mcsm.link.mixin.DisplayAccessor;
import mcsm.link.mixin.TextDisplayAccessor;
import net.minecraft.client.Minecraft;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.network.chat.Style;
import net.minecraft.network.chat.TextColor;
import net.minecraft.util.Brightness;
import net.minecraft.world.entity.Display;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;
import org.joml.Quaternionf;
import org.joml.Vector3f;
import org.joml.Vector3fc;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;

/**
 * Manages the active replay's sidecar ({@code flashback/mcsm/<uuid>.json}), undo/redo history,
 * real-time paused editing preview, and rich client-side {@link Display.TextDisplay} entities
 * (gradients, bold/italic/underline/strike, 3D extruded depth, outline border, glow halo, and
 * kinetic entrance/idle/exit animations) in both Flashback preview and video export.
 */
public final class WorldCaptionManager {
    private static final int BASE_ENTITY_ID = -910000;
    private static final int MAX_CAPTIONS = 256;
    private static final int STRIDE = 16;          // up to 16 sub-entities per caption (main + border + 3D depth + halo)
    private static final int MAX_UNDO = 60;

    private static String activeReplayUuid = null;
    private static SidecarData.PanelDoc activeDoc = new SidecarData.PanelDoc();
    private static boolean activeIsCopy = false;
    private static long lastFileCheckMs = 0L;
    private static long lastLoadedMtime = -1L;
    private static boolean dirty = false;
    private static long dirtySinceMs = 0L;
    private static String lastSaveError = "";

    // True Undo / Redo snapshot stacks (full PanelDoc JSON + exact Flashback timeline audio tracks!)
    private static final class UndoEntry {
        final String label;
        final String docJson;
        final java.util.Map<String, java.util.Map<Integer, String>> audioTracks;

        UndoEntry(String label, String docJson, java.util.Map<String, java.util.Map<Integer, String>> audioTracks) {
            this.label = label == null ? "" : label;
            this.docJson = docJson;
            this.audioTracks = audioTracks;
        }
    }

    private static final Deque<UndoEntry> undoStack = new ArrayDeque<>();
    private static final Deque<UndoEntry> redoStack = new ArrayDeque<>();
    private static long lastUndoPushMs = 0L;
    private static String lastUndoTag = "";
    private static String lastHistoryMsg = "";

    // Live editing state: selected caption stays visible in real time while paused!
    private static volatile String selectedCaptionId = "";
    private static volatile String animPreviewCaptionId = "";
    private static volatile String chainPreviewRootId = "";
    private static volatile long animPreviewStartNanos = 0L;

    // Interactive 3D mouse-drag placement state (non-teleporting!)
    private static volatile boolean mouseMoveActive = false;
    private static volatile boolean mouseSnapBlocks = false; // OFF by default: Left-Drag slides smoothly from current spot; Shift+Click or checkbox snaps onto blocks
    private static volatile boolean mouseAlignWall = false;  // OFF by default so direction never spins unexpectedly
    private static volatile boolean mouseDragging = false;
    private static volatile double mouseDragDist = 12.0;
    private static volatile Vec3 mouseDragOffset = Vec3.ZERO;
    private static volatile long mouseMoveStartedMs = 0L;
    private static volatile String mouseMoveHint = "";

    private static final Set<Integer> spawnedIds = new HashSet<>();
    private static ClientLevel lastLevel = null;
    private static volatile boolean showCaptions = true;
    private static volatile boolean hideBakedDisplays = false;
    private static final java.util.Map<Integer, Vector3f> savedBakedScales = new java.util.HashMap<>();

    private WorldCaptionManager() {}

    public static SidecarData.PanelDoc getDoc() {
        ensureReplayLoaded();
        return activeDoc;
    }

    public static String getActiveReplayUuid() { return activeReplayUuid; }
    public static boolean isActiveCopy() { return activeIsCopy; }
    public static boolean isShowCaptions() { return showCaptions; }
    public static void setShowCaptions(boolean show) { showCaptions = show; }
    public static boolean isHideBakedDisplays() { return hideBakedDisplays; }
    public static void setHideBakedDisplays(boolean hide) { hideBakedDisplays = hide; }
    public static boolean isDirty() { return dirty; }
    public static String getLastSaveError() { return lastSaveError; }

    public static void setSelectedCaptionId(String id) {
        selectedCaptionId = id == null ? "" : id;
    }

    public static boolean isMouseMoveActive() { return mouseMoveActive; }
    public static boolean isMouseSnapBlocks() { return mouseSnapBlocks; }
    public static void setMouseSnapBlocks(boolean v) { mouseSnapBlocks = v; }
    public static boolean isMouseAlignWall() { return mouseAlignWall; }
    public static void setMouseAlignWall(boolean v) { mouseAlignWall = v; }
    public static String getMouseMoveHint() { return mouseMoveHint; }

    public static void startMouseMove(SidecarData.CaptionItem cap) {
        if (cap == null) return;
        pushUndo("mouse_move");
        selectedCaptionId = cap.id;
        mouseMoveActive = true;
        mouseDragging = false;
        mouseDragOffset = Vec3.ZERO;
        mouseMoveStartedMs = System.currentTimeMillis();
        Minecraft mc = Minecraft.getInstance();
        Entity cam = mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player;
        if (cam != null) {
            double d = cam.getEyePosition(1.0f).distanceTo(new Vec3(cap.x, cap.y, cap.z));
            mouseDragDist = Math.max(1.2, Math.min(140.0, d));
        } else {
            mouseDragDist = 12.0;
        }
        mouseMoveHint = "Left-Drag=slide from here | Shift+Click=snap to block | Scroll=closer/further | Ctrl+Scroll=size | Alt+Scroll=rotate | Right-Click=done";
    }

    public static void stopMouseMove(boolean save) {
        if (!mouseMoveActive) return;
        mouseMoveActive = false;
        mouseDragging = false;
        mouseDragOffset = Vec3.ZERO;
        mouseMoveHint = "";
        if (save) saveNow();
    }

    public static void revertMouseMove() {
        if (!mouseMoveActive) return;
        mouseMoveActive = false;
        mouseDragging = false;
        mouseDragOffset = Vec3.ZERO;
        mouseMoveHint = "";
        undo();
    }

    /** Moves caption closer (negative delta) or further (positive delta) along the camera-to-caption vector. */
    public static void nudgeCaptionDistance(SidecarData.CaptionItem cap, double deltaBlocks) {
        if (cap == null) return;
        pushUndo("dist");
        Minecraft mc = Minecraft.getInstance();
        Entity cam = mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player;
        if (cam == null) return;
        Vec3 eye = cam.getEyePosition(1.0f);
        Vec3 pos = new Vec3(cap.x, cap.y, cap.z);
        Vec3 diff = pos.subtract(eye);
        double curDist = diff.length();
        Vec3 dir = curDist > 0.01 ? diff.scale(1.0 / curDist) : cam.getViewVector(1.0f).normalize();
        double nextDist = Math.max(1.0, Math.min(140.0, curDist + deltaBlocks));
        Vec3 next = eye.add(dir.scale(nextDist));
        cap.x = Math.round(next.x * 100.0) / 100.0;
        cap.y = Math.round(next.y * 100.0) / 100.0;
        cap.z = Math.round(next.z * 100.0) / 100.0;
        markDirty();
    }

    /** Drops a caption straight down onto the top surface of the block directly underneath it. */
    public static boolean sitOnBlockBelow(SidecarData.CaptionItem cap) {
        if (cap == null) return false;
        Minecraft mc = Minecraft.getInstance();
        ClientLevel level = mc.level;
        Entity cam = mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player;
        if (level == null || cam == null) return false;
        Vec3 from = new Vec3(cap.x, cap.y + 0.5, cap.z);
        Vec3 to = new Vec3(cap.x, cap.y - 64.0, cap.z);
        HitResult hit = level.clip(new ClipContext(from, to, ClipContext.Block.OUTLINE, ClipContext.Fluid.NONE, cam));
        if (hit instanceof BlockHitResult bhr && bhr.getType() == HitResult.Type.BLOCK) {
            pushUndo("sit_block");
            cap.y = Math.round((bhr.getLocation().y + 0.02) * 100.0) / 100.0;
            markDirty();
            return true;
        }
        return false;
    }

    /**
     * Called once per ImGui UI frame from {@link McsmPanel} while Mouse Move Mode is active.
     *
     * <p>Never teleports the caption when entering the viewport:
     * <ul>
     *   <li>Plain Scroll adjusts distance in-place (along camera-to-caption ray); Ctrl+Scroll resizes; Alt+Scroll rotates.</li>
     *   <li>Left-Click + Drag smoothly slides the caption from its exact current spot (zero jump on click).</li>
     *   <li>Shift + Left-Click (or checking "Snap onto block under cursor") snaps onto a block top or wall face.</li>
     *   <li>Right-Click finishes &amp; saves.</li>
     * </ul>
     */
    public static void updateMouseMove(SidecarData.CaptionItem cap) {
        if (!mouseMoveActive) return;
        if (cap == null || !cap.id.equals(selectedCaptionId)) {
            stopMouseMove(false);
            return;
        }
        if (FlashbackBridge.isMovingCamera() || !FlashbackBridge.isViewportHovered()) {
            if (!ImGuiBridge.isMouseDown(0)) {
                mouseDragging = false;
            }
            return; // user is hovering an ImGui panel or flying the camera
        }

        // Wait 200ms after activating so clicking the "Move with Mouse" button never triggers a stray drag
        boolean canInteract = System.currentTimeMillis() - mouseMoveStartedMs > 200L;

        // Right-click exits Mouse Move mode cleanly (keeping current edits)
        if (canInteract && ImGuiBridge.isMouseClicked(1)) {
            stopMouseMove(true);
            return;
        }

        Minecraft mc = Minecraft.getInstance();
        Entity cam = mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player;
        ClientLevel level = mc.level;
        if (cam == null) return;
        Vec3 eye = cam.getEyePosition(1.0f);
        Vec3 curPos = new Vec3(cap.x, cap.y, cap.z);

        // 1) Scroll wheel works anytime in-place (without moving the text sideways!)
        float wheel = ImGuiBridge.getMouseWheel();
        if (Math.abs(wheel) > 0.01f) {
            if (ImGuiBridge.isCtrlDown()) {
                cap.size = Math.max(0.2f, Math.min(20.0f, Math.round((cap.size + wheel * 0.25f) * 100.0f) / 100.0f));
                markDirty();
            } else if (ImGuiBridge.isAltDown()) {
                cap.facing = "fixed";
                cap.yaw = normalizeAngle(cap.yaw + wheel * 5.0f);
                markDirty();
            } else {
                double step = ImGuiBridge.isShiftDown() ? 2.5 : 0.65;
                Vec3 diff = curPos.subtract(eye);
                double curDist = diff.length();
                Vec3 rayDir = curDist > 0.01 ? diff.scale(1.0 / curDist) : cam.getViewVector(1.0f).normalize();
                double nextDist = Math.max(1.2, Math.min(140.0, curDist + wheel * step));
                Vec3 moved = eye.add(rayDir.scale(nextDist));
                cap.x = Math.round(moved.x * 100.0) / 100.0;
                cap.y = Math.round(moved.y * 100.0) / 100.0;
                cap.z = Math.round(moved.z * 100.0) / 100.0;
                mouseDragDist = nextDist;
                curPos = new Vec3(cap.x, cap.y, cap.z);
                if (mouseDragging) {
                    Vec3 dirNow = FlashbackBridge.mouseLookVector();
                    if (dirNow != null && dirNow.lengthSqr() > 1e-6) {
                        mouseDragOffset = curPos.subtract(eye.add(dirNow.normalize().scale(mouseDragDist)));
                    }
                }
                markDirty();
            }
        }

        if (!canInteract) return;

        // 2) Left-Click & Drag moves the caption; releasing drops & saves it right there!
        boolean down = ImGuiBridge.isMouseDown(0);
        if (!down) {
            if (mouseDragging) {
                mouseDragging = false;
                saveNow();
            }
            return;
        }

        Vec3 dir = FlashbackBridge.mouseLookVector();
        if (dir == null || dir.lengthSqr() < 1e-6) return;
        dir = dir.normalize();

        boolean snapToBlockNow = mouseSnapBlocks || ImGuiBridge.isShiftDown();
        if (snapToBlockNow && level != null) {
            mouseDragging = true;
            HitResult hit = level.clip(new ClipContext(eye, eye.add(dir.scale(120.0)),
                    ClipContext.Block.OUTLINE, ClipContext.Fluid.NONE, cam));
            if (hit instanceof BlockHitResult bhr && bhr.getType() == HitResult.Type.BLOCK) {
                Vec3 loc = bhr.getLocation();
                var face = bhr.getDirection();
                mouseDragDist = Math.max(1.2, eye.distanceTo(loc));
                Vec3 placed;
                if (face == net.minecraft.core.Direction.UP) {
                    placed = new Vec3(loc.x, loc.y + 0.03, loc.z);
                } else if (face == net.minecraft.core.Direction.DOWN) {
                    placed = new Vec3(loc.x, loc.y - 0.25, loc.z);
                } else {
                    placed = loc.add(face.getStepX() * 0.10, face.getStepY() * 0.10, face.getStepZ() * 0.10);
                    if (mouseAlignWall && "fixed".equals(cap.facing)) {
                        cap.yaw = switch (face) {
                            case NORTH -> 180.0f;
                            case SOUTH -> 0.0f;
                            case EAST -> -90.0f;
                            case WEST -> 90.0f;
                            default -> cap.yaw;
                        };
                        cap.pitch = 0.0f;
                    }
                }
                cap.x = Math.round(placed.x * 100.0) / 100.0;
                cap.y = Math.round(placed.y * 100.0) / 100.0;
                cap.z = Math.round(placed.z * 100.0) / 100.0;
                mouseDragOffset = placed.subtract(eye.add(dir.scale(mouseDragDist)));
                markDirty();
            }
            return;
        }

        // Smooth relative drag: on the first frame pressed, lock dragOffset so there is ZERO jump!
        if (!mouseDragging) {
            mouseDragging = true;
            mouseDragDist = Math.max(1.2, Math.min(140.0, eye.distanceTo(curPos)));
            mouseDragOffset = curPos.subtract(eye.add(dir.scale(mouseDragDist)));
            return;
        }

        Vec3 placed = eye.add(dir.scale(mouseDragDist)).add(mouseDragOffset);
        cap.x = Math.round(placed.x * 100.0) / 100.0;
        cap.y = Math.round(placed.y * 100.0) / 100.0;
        cap.z = Math.round(placed.z * 100.0) / 100.0;
        markDirty();
    }

    /** Triggers a real-time wall-clock playback of a single caption's entrance/idle/exit animation while paused. */
    public static void triggerAnimPreview(String captionId) {
        chainPreviewRootId = "";
        animPreviewCaptionId = captionId == null ? "" : captionId;
        animPreviewStartNanos = System.nanoTime();
    }

    /** Plays the ENTIRE linked caption chain (from its root caption) in real time while paused! */
    public static void triggerChainPreview(String anyCaptionInChainId) {
        if (activeDoc == null || anyCaptionInChainId == null || anyCaptionInChainId.isEmpty()) return;
        SidecarData.resolveCaptionLinks(activeDoc.captions);
        animPreviewCaptionId = "";
        chainPreviewRootId = SidecarData.chainRootId(activeDoc.captions, anyCaptionInChainId);
        animPreviewStartNanos = System.nanoTime();
    }

    // --- True Undo / Redo (captions, groups, lyrics, Now Playing HUD, AND Flashback audio tracks!) ---
    /** Records an undo checkpoint before a mutation. Coalesces rapid slider drags with the same {@code tag}. */
    public static void pushUndo(String tag) {
        if (activeDoc == null) return;
        long now = System.currentTimeMillis();
        if (tag != null && !tag.isEmpty() && tag.equals(lastUndoTag) && now - lastUndoPushMs < 700L) {
            return;
        }
        String snap = SidecarData.toJson(activeDoc);
        java.util.Map<String, java.util.Map<Integer, String>> tracks = FlashbackBridge.snapshotMcsmAudioTracks();
        if (!undoStack.isEmpty()) {
            UndoEntry top = undoStack.peek();
            if (top.docJson.equals(snap) && top.audioTracks.equals(tracks)) return;
        }
        undoStack.push(new UndoEntry(humanizeTag(tag), snap, tracks));
        while (undoStack.size() > MAX_UNDO) undoStack.removeLast();
        redoStack.clear();
        lastUndoTag = tag == null ? "" : tag;
        lastUndoPushMs = now;
    }

    public static boolean canUndo() { return !undoStack.isEmpty(); }
    public static boolean canRedo() { return !redoStack.isEmpty(); }
    public static int undoCount() { return undoStack.size(); }
    public static int redoCount() { return redoStack.size(); }
    public static String peekUndoLabel() { return undoStack.isEmpty() ? "" : undoStack.peek().label; }
    public static String peekRedoLabel() { return redoStack.isEmpty() ? "" : redoStack.peek().label; }
    public static String lastHistoryMessage() { return lastHistoryMsg; }

    public static boolean undo() {
        if (undoStack.isEmpty()) return false;
        UndoEntry prev = undoStack.pop();
        redoStack.push(new UndoEntry(prev.label, SidecarData.toJson(activeDoc), FlashbackBridge.snapshotMcsmAudioTracks()));
        SidecarData.PanelDoc restored = SidecarData.fromJson(prev.docJson);
        if (restored != null) {
            activeDoc = restored;
            clearAllEntities(lastLevel);
            FlashbackBridge.restoreMcsmAudioTracks(prev.audioTracks);
            saveNow();
            lastUndoTag = "";
            lastHistoryMsg = "Undid: " + (prev.label.isEmpty() ? "last edit" : prev.label);
            return true;
        }
        return false;
    }

    public static boolean redo() {
        if (redoStack.isEmpty()) return false;
        UndoEntry next = redoStack.pop();
        undoStack.push(new UndoEntry(next.label, SidecarData.toJson(activeDoc), FlashbackBridge.snapshotMcsmAudioTracks()));
        SidecarData.PanelDoc restored = SidecarData.fromJson(next.docJson);
        if (restored != null) {
            activeDoc = restored;
            clearAllEntities(lastLevel);
            FlashbackBridge.restoreMcsmAudioTracks(next.audioTracks);
            saveNow();
            lastUndoTag = "";
            lastHistoryMsg = "Redid: " + (next.label.isEmpty() ? "last edit" : next.label);
            return true;
        }
        return false;
    }

    private static String humanizeTag(String tag) {
        if (tag == null || tag.isBlank()) return "edit";
        return tag.replace('_', ' ');
    }

    public static void markDirty() {
        dirty = true;
        dirtySinceMs = System.currentTimeMillis();
    }

    public static void forceReload() {
        lastLoadedMtime = -1L;
        lastFileCheckMs = 0L;
        ensureReplayLoaded();
    }

    public static void saveNow() {
        if (activeReplayUuid == null || activeReplayUuid.isEmpty()) return;
        try {
            Path p = FlashbackBridge.sidecarPath(activeReplayUuid);
            SidecarData.saveAtomic(p, activeDoc);
            FlashbackBridge.syncReplayMarkers(activeReplayUuid, activeDoc.markers);
            lastLoadedMtime = Files.exists(p) ? Files.getLastModifiedTime(p).toMillis() : -1L;
            dirty = false;
            lastSaveError = "";
        } catch (Throwable t) {
            lastSaveError = String.valueOf(t.getMessage());
        }
    }

    public static void flushIfNeeded() {
        if (dirty && System.currentTimeMillis() - dirtySinceMs >= 500L) {
            saveNow();
        }
    }

    public static boolean deleteCaption(String captionId) {
        if (captionId == null || captionId.isEmpty() || activeDoc == null) return false;
        pushUndo("delete");
        boolean removed = activeDoc.captions.removeIf(c -> captionId.equals(c.id));
        if (removed) {
            clearAllEntities(lastLevel);
            saveNow();
        }
        return removed;
    }

    public static void clearAllCaptions() {
        if (activeDoc == null || activeDoc.captions.isEmpty()) return;
        pushUndo("clear_all");
        activeDoc.captions.clear();
        clearAllEntities(lastLevel);
        saveNow();
    }

    public static SidecarData.CaptionItem duplicateCaption(SidecarData.CaptionItem src, boolean asFollowUp) {
        return createLinkedCaption(src, asFollowUp ? "end" : null);
    }

    /**
     * Creates a new caption from {@code src}:
     * <ul>
     *   <li>{@code linkMode == null}: independent duplicate, nudged slightly up.</li>
     *   <li>{@code linkMode == "end"}: chained right after {@code src} ends (sequential story titles).</li>
     *   <li>{@code linkMode == "start"}: stacked right beneath {@code src} in 3D space, staggered +0.4s after {@code src} starts.</li>
     * </ul>
     */
    public static SidecarData.CaptionItem createLinkedCaption(SidecarData.CaptionItem src, String linkMode) {
        if (src == null || activeDoc == null) return null;
        pushUndo("dup");
        SidecarData.CaptionItem copy = src.deepCopy(UUID.randomUUID().toString().substring(0, 8));
        if ("end".equals(linkMode)) {
            copy.after_id = src.id;
            copy.after_mode = "end";
            copy.after_gap = 0.0f;
            copy.anim = "none";
            copy.exit = "none";
            copy.anim_sec = 0.0f;
            copy.fade_out_sec = 0.0f;
            copy.duration_sec = src.duration_sec > 0.01f ? src.duration_sec
                    : (src.end_tick > src.start_tick ? (src.end_tick - src.start_tick) / 20.0f : 4.0f);
            copy.text = "Next line...";
        } else if ("start".equals(linkMode)) {
            copy.after_id = src.id;
            copy.after_mode = "start";
            copy.after_gap = 0.4f;
            copy.anim = "none";
            copy.exit = "none";
            copy.anim_sec = 0.0f;
            copy.fade_out_sec = 0.0f;
            if (src.screen_mode) {
                copy.screen_y = Math.min(0.95f, Math.round((src.screen_y + 0.09f) * 100.0f) / 100.0f);
            } else {
                // Place cleanly below parent in 3D space (1.25 * line height * scale)
                copy.y = Math.round((src.y - Math.max(0.35, src.size * 0.34)) * 100.0) / 100.0;
            }
            copy.duration_sec = src.duration_sec > 0.01f ? src.duration_sec
                    : (src.end_tick > src.start_tick ? (src.end_tick - src.start_tick) / 20.0f : 5.0f);
            copy.text = "Subtitle line...";
        } else {
            copy.after_id = "";
            if (src.screen_mode) {
                copy.screen_y = Math.max(0.05f, Math.round((src.screen_y - 0.08f) * 100.0f) / 100.0f);
            } else {
                copy.y = Math.round((src.y + 1.0) * 100.0) / 100.0;
            }
        }
        activeDoc.captions.add(copy);
        SidecarData.resolveCaptionLinks(activeDoc.captions);
        selectedCaptionId = copy.id;
        saveNow();
        return copy;
    }

    /**
     * One-click rapid sequencing: ends {@code src} at the current playhead tick, creates the next
     * caption chained right after it (gap = 0.0s), and selects the new caption immediately.
     */
    public static SidecarData.CaptionItem cutHereAndChainNext(SidecarData.CaptionItem src) {
        if (src == null || activeDoc == null) return null;
        pushUndo("cut_chain");
        int now = FlashbackBridge.currentTick();
        if (now > src.start_tick + 1) {
            src.end_tick = now;
            src.duration_sec = Math.round(((now - src.start_tick) / 20.0f) * 10.0f) / 10.0f;
        }
        // Snappy cut by default (no fade unless user opts in!)
        src.exit = "none";
        src.fade_out_sec = 0.0f;
        SidecarData.CaptionItem copy = src.deepCopy(UUID.randomUUID().toString().substring(0, 8));
        copy.after_id = src.id;
        copy.after_mode = "end";
        copy.after_gap = 0.0f;
        copy.anim = "none";
        copy.exit = "none";
        copy.anim_sec = 0.0f;
        copy.fade_out_sec = 0.0f;
        copy.duration_sec = 3.0f;
        copy.text = "Next line...";
        activeDoc.captions.add(copy);
        SidecarData.resolveCaptionLinks(activeDoc.captions);
        selectedCaptionId = copy.id;
        saveNow();
        return copy;
    }

    /** Creates a new crisp 2D screen-locked caption (renders directly on screen, never clipped by blocks). */
    public static SidecarData.CaptionItem placeOnScreenCaption(String text, String group) {
        ensureReplayLoaded();
        pushUndo("place_screen_text");
        SidecarData.CaptionItem c = new SidecarData.CaptionItem();
        c.id = UUID.randomUUID().toString().substring(0, 8);
        c.group = group == null ? "" : group.trim();
        c.text = (text == null || text.isEmpty()) ? "New text" : text;
        c.screen_mode = true;
        c.screen_x = 0.5f;
        c.screen_y = 0.5f;
        c.size = 2.0f;
        c.shadow = true;
        c.glow = true;
        c.start_tick = FlashbackBridge.currentTick();
        c.end_tick = -1;
        c.anim = "none";
        c.exit = "none";
        c.anim_sec = 0.0f;
        c.fade_out_sec = 0.0f;
        if (!c.group.isEmpty()) {
            boolean exists = false;
            for (String g : activeDoc.groups) {
                if (g.equalsIgnoreCase(c.group)) { exists = true; break; }
            }
            if (!exists) activeDoc.groups.add(c.group);
        }
        activeDoc.captions.add(c);
        selectedCaptionId = c.id;
        saveNow();
        return c;
    }

    public static String getSelectedCaptionId() { return selectedCaptionId; }
    public static String getAnimPreviewCaptionId() { return animPreviewCaptionId; }
    public static String getChainPreviewRootId() { return chainPreviewRootId; }
    public static long getAnimPreviewStartNanos() { return animPreviewStartNanos; }

    /** Computes the exact parent anchor tick of a linked caption so "Appear Here (Now)" sets its gap accurately. */
    public static int parentAnchorTick(SidecarData.PanelDoc doc, SidecarData.CaptionItem c) {
        if (doc == null || c == null || c.after_id == null || c.after_id.isEmpty()) return c == null ? 0 : c.start_tick;
        for (SidecarData.CaptionItem p : doc.captions) {
            if (c.after_id.equals(p.id)) {
                if ("start".equals(c.after_mode)) return p.start_tick;
                return p.end_tick >= 0 ? p.end_tick : (p.start_tick + 100);
            }
        }
        return c.start_tick;
    }

    public static void ensureReplayLoaded() {
        String uid = FlashbackBridge.currentReplayUuid();
        if (uid == null || uid.isEmpty()) {
            if (activeReplayUuid != null) {
                flushIfNeeded();
                clearAllEntities(lastLevel);
                MusicPlayer.stopAndUnload();
                activeReplayUuid = null;
                activeDoc = new SidecarData.PanelDoc();
                activeIsCopy = false;
                lastLoadedMtime = -1L;
                undoStack.clear();
                redoStack.clear();
            }
            return;
        }
        if (!uid.equals(activeReplayUuid)) {
            if (activeReplayUuid != null) flushIfNeeded();
            clearAllEntities(lastLevel);
            MusicPlayer.stopAndUnload();
            undoStack.clear();
            redoStack.clear();
            activeReplayUuid = uid;
            activeIsCopy = FlashbackBridge.isRegisteredCopy(uid);
            Path p = FlashbackBridge.sidecarPath(uid);
            activeDoc = SidecarData.load(p, uid, FlashbackBridge.currentReplayName());
            FlashbackBridge.syncReplayMarkers(uid, activeDoc.markers);
            lastLoadedMtime = mtime(p);
            lastFileCheckMs = System.currentTimeMillis();
            dirty = false;
            return;
        }

        long now = System.currentTimeMillis();
        if (!dirty && now - lastFileCheckMs >= 500L) {
            lastFileCheckMs = now;
            Path p = FlashbackBridge.sidecarPath(uid);
            long mt = mtime(p);
            if (mt != lastLoadedMtime) {
                activeDoc = SidecarData.load(p, uid, FlashbackBridge.currentReplayName());
                activeIsCopy = FlashbackBridge.isRegisteredCopy(uid);
                FlashbackBridge.syncReplayMarkers(uid, activeDoc.markers);
                lastLoadedMtime = mt;
            }
        }
    }

    private static long mtime(Path p) {
        try {
            return Files.isRegularFile(p) ? Files.getLastModifiedTime(p).toMillis() : -1L;
        } catch (Throwable ignored) {
            return -1L;
        }
    }

    public static SidecarData.CaptionItem placeCaptionAtLookTarget(String text, boolean raycast) {
        return placeCaptionAtLookTarget(text, raycast, "");
    }

    public static SidecarData.CaptionItem placeCaptionAtLookTarget(String text, boolean raycast, String group) {
        ensureReplayLoaded();
        pushUndo("place");
        Minecraft mc = Minecraft.getInstance();
        Entity cam = mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player;
        ClientLevel level = mc.level;

        double x = 0, y = 70, z = 0;
        float camYaw = 0f;
        double dist = 12.0;

        if (cam != null) {
            Vec3 eye = cam.getEyePosition(1.0f);
            Vec3 look = cam.getViewVector(1.0f).normalize();
            camYaw = cam.getYRot();
            Vec3 target = eye.add(look.scale(12.0));

            if (raycast && level != null) {
                Vec3 far = eye.add(look.scale(120.0));
                HitResult hit = level.clip(new ClipContext(eye, far, ClipContext.Block.OUTLINE, ClipContext.Fluid.NONE, cam));
                if (hit != null && hit.getType() != HitResult.Type.MISS) {
                    Vec3 loc = hit.getLocation();
                    dist = Math.max(1.5, eye.distanceTo(loc));
                    target = loc.subtract(look.scale(Math.min(0.85, dist * 0.25)));
                }
            }
            x = Math.round(target.x * 100.0) / 100.0;
            y = Math.round(target.y * 100.0) / 100.0;
            z = Math.round(target.z * 100.0) / 100.0;
        }

        SidecarData.CaptionItem cap = new SidecarData.CaptionItem();
        cap.id = UUID.randomUUID().toString().substring(0, 8);
        cap.group = group == null ? "" : group.trim();
        cap.text = (text == null || text.isEmpty()) ? "New in-world caption" : text;
        cap.x = x;
        cap.y = y;
        cap.z = z;
        cap.yaw = normalizeAngle(camYaw + 180.0f);
        cap.pitch = 0.0f;
        cap.roll = 0.0f;
        cap.facing = "fixed";
        cap.size = (float) Math.max(1.0, Math.min(10.0, Math.round(dist * 0.14 * 10.0) / 10.0));
        cap.start_tick = FlashbackBridge.currentTick();
        cap.end_tick = Math.min(Math.max(cap.start_tick + 100, FlashbackBridge.totalTicks()),
                cap.start_tick + 20 * 6);
        cap.anim = "fade";
        cap.anim_sec = 0.5f;
        cap.fade_out_sec = 0.4f;
        cap.normalize();

        activeDoc.captions.add(cap);
        if (!cap.group.isEmpty()) ensureGroupExists(cap.group);
        selectedCaptionId = cap.id;
        saveNow();
        return cap;
    }

    private static void ensureGroupExists(String name) {
        if (activeDoc == null || name == null) return;
        String clean = name.trim();
        if (clean.isEmpty()) return;
        for (String existing : activeDoc.groups) {
            if (existing.equalsIgnoreCase(clean)) return;
        }
        activeDoc.groups.add(clean);
    }

    public static String addGroup(String name) {
        ensureReplayLoaded();
        if (activeDoc == null || name == null) return "";
        String clean = name.trim();
        if (clean.isEmpty()) return "";
        for (String existing : activeDoc.groups) {
            if (existing.equalsIgnoreCase(clean)) return existing;
        }
        pushUndo("group_add");
        activeDoc.groups.add(clean);
        saveNow();
        return clean;
    }

    public static void deleteGroup(String name) {
        ensureReplayLoaded();
        if (activeDoc == null || name == null || name.isEmpty()) return;
        pushUndo("group_del");
        activeDoc.groups.removeIf(g -> g.equalsIgnoreCase(name));
        for (SidecarData.CaptionItem c : activeDoc.captions) {
            if (name.equalsIgnoreCase(c.group)) {
                c.group = "";
            }
        }
        saveNow();
    }

    public static void setCaptionGroup(SidecarData.CaptionItem cap, String group) {
        if (cap == null || activeDoc == null) return;
        String clean = group == null ? "" : group.trim();
        if (clean.equals(cap.group)) return;
        pushUndo("group_set");
        cap.group = clean;
        if (!clean.isEmpty()) ensureGroupExists(clean);
        saveNow();
    }

    public static int groupFirstTick(SidecarData.PanelDoc doc, String group) {
        if (doc == null) return 0;
        int best = Integer.MAX_VALUE;
        for (SidecarData.CaptionItem c : doc.captions) {
            boolean match = (group == null || group.isEmpty())
                    ? (c.group == null || c.group.isEmpty())
                    : group.equalsIgnoreCase(c.group);
            if (match && c.start_tick < best) best = c.start_tick;
        }
        return best == Integer.MAX_VALUE ? FlashbackBridge.currentTick() : best;
    }

    // --- 3D In-World Song Lyrics ---------------------------------------------------------------------

    /** Maps a song timestamp (seconds from original audio start) to its exact Flashback replay tick. */
    public static int lyricTickForSongSec(SidecarData.MusicConfig song, int songStartTick, double songSec) {
        double speed = Math.max(0.5, Math.min(2.0, song.speed));
        double elapsedClipSec = (songSec - song.offset + song.lyric_offset) / speed;
        int[] range = FlashbackBridge.exportRange();
        if (songStartTick >= range[0] && elapsedClipSec >= 0.0) {
            double startVidSec = FlashbackBridge.videoSecondsAt(songStartTick);
            double targetVidSec = startVidSec + elapsedClipSec;
            double maxVidSec = FlashbackBridge.videoSecondsAt(range[1]);
            if (targetVidSec <= maxVidSec + 0.05) {
                return FlashbackBridge.tickForVideoSeconds(targetVidSec);
            }
        }
        return Math.max(0, songStartTick + (int) Math.round(elapsedClipSec * 20.0));
    }

    /**
     * Calibrates {@code song.lyric_offset} so the lyric line at {@code lineSongSec} starts at the exact
     * Flashback playhead {@code targetTick}, then re-syncs all already-placed 3D lyric captions for this song!
     * Returns the new {@code lyric_offset} in seconds.
     */
    public static double syncLyricLineToTick(SidecarData.MusicConfig song, int songStartTick,
                                             double lineSongSec, int targetTick) {
        if (song == null) return 0.0;
        pushUndo("lyrics_sync_line");
        double speed = Math.max(0.5, Math.min(2.0, song.speed));
        double actualElapsedSec = FlashbackBridge.realSecondsBetween(songStartTick, targetTick);
        double newOffset = actualElapsedSec * speed - (lineSongSec - song.offset);
        newOffset = Math.max(-120.0, Math.min(120.0, Math.round(newOffset * 20.0) / 20.0));
        song.lyric_offset = newOffset;
        resyncSongLyricsInternal(song, songStartTick, false);
        saveNow();
        return newOffset;
    }

    /** Counts how many 3D captions currently belong to {@code songId}. */
    public static int countSongLyrics(SidecarData.PanelDoc doc, String songId) {
        if (doc == null || songId == null || songId.isEmpty()) return 0;
        int n = 0;
        for (SidecarData.CaptionItem c : doc.captions) {
            if (songId.equals(c.song_id)) n++;
        }
        return n;
    }

    /** Removes all 3D lyric captions generated by {@code songId} (leaves all your other captions untouched). */
    public static int clearSongLyrics(String songId) {
        if (activeDoc == null || songId == null || songId.isEmpty()) return 0;
        int before = activeDoc.captions.size();
        boolean any = activeDoc.captions.stream().anyMatch(c -> songId.equals(c.song_id));
        if (!any) return 0;
        pushUndo("lyrics_clear");
        activeDoc.captions.removeIf(c -> songId.equals(c.song_id));
        clearAllEntities(lastLevel);
        saveNow();
        return before - activeDoc.captions.size();
    }

    /**
     * Re-times every existing 3D lyric caption for {@code song} to match the song's current timeline
     * start tick, trim offset, clip length, speed, and {@code lyric_offset} — preserving all custom 3D positions & styles!
     */
    public static int resyncSongLyrics(SidecarData.MusicConfig song, int songStartTick) {
        int n = resyncSongLyricsInternal(song, songStartTick, true);
        if (n > 0) saveNow();
        return n;
    }

    private static int resyncSongLyricsInternal(SidecarData.MusicConfig song, int songStartTick, boolean recordUndo) {
        if (activeDoc == null || song == null || song.id == null || song.id.isEmpty()) return 0;
        double speed = Math.max(0.5, Math.min(2.0, song.speed));
        double clipMaxSongSec = song.clip_length > 0.05
                ? (song.offset + song.clip_length * speed)
                : Double.POSITIVE_INFINITY;
        int[] range = FlashbackBridge.exportRange();
        int maxTick = Math.max(range[1], FlashbackBridge.totalTicks());
        int updated = 0;
        for (SidecarData.CaptionItem c : activeDoc.captions) {
            if (!song.id.equals(c.song_id) || c.song_sec < 0.0) continue;
            if (updated == 0 && recordUndo) pushUndo("lyrics_resync");
            double endSongSec = c.song_end_sec > c.song_sec ? c.song_end_sec : (c.song_sec + 3.5);
            double minAllowed = song.offset - song.lyric_offset;
            double maxAllowed = Double.isFinite(clipMaxSongSec) ? (clipMaxSongSec - song.lyric_offset) : Double.POSITIVE_INFINITY;
            double clampedStart = Math.max(minAllowed, c.song_sec);
            double clampedEnd = Math.min(maxAllowed, endSongSec);
            if (clampedEnd <= clampedStart + 0.05) {
                // Line is outside this trimmed clip window; keep its natural timing so user can still see or re-spawn
                clampedStart = c.song_sec;
                clampedEnd = endSongSec;
            }
            int st = lyricTickForSongSec(song, songStartTick, clampedStart);
            int et = Math.max(st + 6, lyricTickForSongSec(song, songStartTick, clampedEnd));
            if (et > maxTick && st <= maxTick) et = maxTick;
            c.start_tick = st;
            c.end_tick = et;
            c.duration_sec = Math.round(((et - st) / 20.0f) * 20.0f) / 20.0f;
            updated++;
        }
        return updated;
    }

    /**
     * Spawns synced lyrics for {@code song} as real editable 3D {@code TextDisplay} captions in a
     * dedicated {@code Lyrics} group.
     *
     * @param mode        {@code "camera_path"} (anchors each line ahead of Flashback's camera flight at that timestamp)
     *                    or {@code "spot"} (places all lines at your current look target / in front of camera).
     * @param stylePreset {@code "Clean"}, {@code "Outline"}, {@code "Gold 3D"}, {@code "Sunset"}, or {@code "Glitch"}.
     */
    public static int spawnLyricsInWorld(SidecarData.MusicConfig song, int songStartTick,
                                         String mode, String stylePreset, float distBlocks, float size) {
        ensureReplayLoaded();
        if (activeDoc == null || song == null || song.lyrics == null || song.lyrics.isEmpty()) return 0;
        pushUndo("lyrics_spawn");

        // Replace any previously generated lyrics for this song cleanly
        activeDoc.captions.removeIf(c -> song.id.equals(c.song_id));

        String groupName = activeDoc.songs.size() > 1
                ? ("Lyrics: " + shortSongLabel(song.name))
                : "Lyrics";
        ensureGroupExists(groupName);

        // Fallback / "spot" anchor = where the user is currently looking (or in front of camera)
        Minecraft mc = Minecraft.getInstance();
        Entity cam = mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player;
        ClientLevel level = mc.level;
        double spotX = 0, spotY = 70, spotZ = 0;
        float spotYaw = 0f;
        if (cam != null) {
            Vec3 eye = cam.getEyePosition(1.0f);
            Vec3 look = cam.getViewVector(1.0f).normalize();
            spotYaw = normalizeAngle(cam.getYRot() + 180.0f);
            Vec3 target = eye.add(look.scale(distBlocks));
            if ("spot".equals(mode) && level != null) {
                HitResult hit = level.clip(new ClipContext(eye, eye.add(look.scale(100.0)),
                        ClipContext.Block.OUTLINE, ClipContext.Fluid.NONE, cam));
                if (hit != null && hit.getType() != HitResult.Type.MISS) {
                    Vec3 loc = hit.getLocation();
                    double d = Math.max(1.5, eye.distanceTo(loc));
                    target = loc.subtract(look.scale(Math.min(0.85, d * 0.25)));
                }
            }
            spotX = target.x;
            spotY = target.y;
            spotZ = target.z;
        }

        int[] range = FlashbackBridge.exportRange();
        int maxTick = Math.max(range[1], FlashbackBridge.totalTicks());
        double speed = Math.max(0.5, Math.min(2.0, song.speed));
        double clipMaxSongSec = song.clip_length > 0.05
                ? (song.offset + song.clip_length * speed)
                : Double.POSITIVE_INFINITY;
        int placed = 0;

        for (SidecarData.LyricLine ll : song.lyrics) {
            if (ll == null || ll.text == null || ll.text.isBlank()) continue;
            double endSongSec = ll.end_sec > ll.start_sec ? ll.end_sec : (ll.start_sec + 3.5);
            if (endSongSec + song.lyric_offset <= song.offset + 0.05) continue;
            if (ll.start_sec + song.lyric_offset >= clipMaxSongSec - 0.05) continue;

            double clampedStart = Math.max(song.offset - song.lyric_offset, ll.start_sec);
            double clampedEnd = Double.isFinite(clipMaxSongSec)
                    ? Math.min(clipMaxSongSec - song.lyric_offset, endSongSec)
                    : endSongSec;
            if (clampedEnd <= clampedStart + 0.05) continue;
            int st = lyricTickForSongSec(song, songStartTick, clampedStart);
            int et = Math.max(st + 6, lyricTickForSongSec(song, songStartTick, clampedEnd));
            if (st > maxTick) continue;
            if (et > maxTick) et = maxTick;

            double x = spotX, y = spotY, z = spotZ;
            float yaw = spotYaw;
            if ("camera_path".equals(mode)) {
                double[] pose = FlashbackBridge.sampleCameraAtTick(st);
                if (pose != null) {
                    double yawRad = Math.toRadians(pose[3]);
                    double pitchRad = Math.toRadians(pose[4]);
                    double lx = -Math.sin(yawRad) * Math.cos(pitchRad);
                    double ly = -Math.sin(pitchRad);
                    double lz = Math.cos(yawRad) * Math.cos(pitchRad);
                    x = pose[0] + lx * distBlocks;
                    y = pose[1] + ly * distBlocks - 0.35;
                    z = pose[2] + lz * distBlocks;
                    yaw = normalizeAngle((float) pose[3] + 180.0f);
                }
            }

            SidecarData.CaptionItem cap = new SidecarData.CaptionItem();
            cap.id = UUID.randomUUID().toString().substring(0, 8);
            cap.group = groupName;
            cap.song_id = song.id;
            cap.song_sec = ll.start_sec;
            cap.song_end_sec = endSongSec;
            cap.text = ll.text.trim();
            cap.x = Math.round(x * 100.0) / 100.0;
            cap.y = Math.round(y * 100.0) / 100.0;
            cap.z = Math.round(z * 100.0) / 100.0;
            cap.yaw = yaw;
            cap.pitch = 0.0f;
            cap.roll = 0.0f;
            cap.facing = "fixed";
            cap.size = Math.max(0.4f, Math.min(12.0f, size));
            cap.start_tick = st;
            cap.end_tick = et;
            cap.duration_sec = Math.round(((et - st) / 20.0f) * 20.0f) / 20.0f;
            applyLyricStyle(cap, stylePreset);
            cap.normalize();
            activeDoc.captions.add(cap);
            placed++;
        }

        clearAllEntities(lastLevel);
        saveNow();
        return placed;
    }

    private static void applyLyricStyle(SidecarData.CaptionItem c, String preset) {
        String p = preset == null ? "Clean" : preset;
        switch (p) {
            case "Gold 3D" -> {
                c.colour = "#FFD700"; c.colour2 = "#FF8C00"; c.bold = true;
                c.outline = true; c.outline_colour = "#1A0A00"; c.depth = 0.14f; c.halo = true; c.shadow = false;
                c.anim = "rise"; c.idle = "float"; c.exit = "fade"; c.anim_sec = 0.35f; c.fade_out_sec = 0.30f;
            }
            case "Outline" -> {
                c.colour = "#FFFFFF"; c.colour2 = ""; c.bold = true;
                c.outline = true; c.outline_colour = "#000000"; c.depth = 0.0f; c.halo = false; c.shadow = false;
                c.anim = "pop"; c.idle = "none"; c.exit = "fade"; c.anim_sec = 0.30f; c.fade_out_sec = 0.25f;
            }
            case "Sunset" -> {
                c.colour = "#FF6B6B"; c.colour2 = "#FFD93D"; c.bold = true;
                c.outline = false; c.depth = 0.08f; c.halo = true; c.shadow = true;
                c.anim = "rise"; c.idle = "float"; c.exit = "fade"; c.anim_sec = 0.40f; c.fade_out_sec = 0.30f;
            }
            case "Glitch" -> {
                c.colour = "#55FFFF"; c.colour2 = "#FF55FF"; c.bold = true;
                c.outline = true; c.outline_colour = "#000000"; c.depth = 0.0f; c.halo = false; c.shadow = false;
                c.anim = "glitch-in"; c.idle = "none"; c.exit = "glitch-out"; c.anim_sec = 0.35f; c.fade_out_sec = 0.25f;
            }
            default -> { // Clean
                c.colour = "#FFFFFF"; c.colour2 = ""; c.bold = false;
                c.outline = false; c.depth = 0.0f; c.halo = false; c.shadow = true;
                c.anim = "letters-fade"; c.idle = "float"; c.exit = "fade"; c.anim_sec = 0.40f; c.fade_out_sec = 0.30f;
            }
        }
    }

    private static String shortSongLabel(String songName) {
        String s = LyricsService.cleanSongQuery(songName);
        if (s.length() > 16) s = s.substring(0, 16).trim();
        return s.isEmpty() ? "Song" : s;
    }

    public static void moveCaptionToLookTarget(SidecarData.CaptionItem cap) {
        if (cap == null) return;
        pushUndo("move_look");
        Minecraft mc = Minecraft.getInstance();
        Entity cam = mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player;
        ClientLevel level = mc.level;
        if (cam == null) return;

        Vec3 eye = cam.getEyePosition(1.0f);
        Vec3 look = cam.getViewVector(1.0f).normalize();
        Vec3 target = eye.add(look.scale(12.0));
        if (level != null) {
            HitResult hit = level.clip(new ClipContext(eye, eye.add(look.scale(120.0)),
                    ClipContext.Block.OUTLINE, ClipContext.Fluid.NONE, cam));
            if (hit != null && hit.getType() != HitResult.Type.MISS) {
                double dist = Math.max(1.5, eye.distanceTo(hit.getLocation()));
                target = hit.getLocation().subtract(look.scale(Math.min(0.85, dist * 0.25)));
            }
        }
        cap.x = Math.round(target.x * 100.0) / 100.0;
        cap.y = Math.round(target.y * 100.0) / 100.0;
        cap.z = Math.round(target.z * 100.0) / 100.0;
        cap.yaw = normalizeAngle(cam.getYRot() + 180.0f);
        markDirty();
    }

    public static void faceCameraOnce(SidecarData.CaptionItem cap) {
        if (cap == null) return;
        pushUndo("face_cam");
        Minecraft mc = Minecraft.getInstance();
        Entity cam = mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player;
        if (cam == null) return;
        Vec3 eye = cam.getEyePosition(1.0f);
        double dx = eye.x - cap.x;
        double dz = eye.z - cap.z;
        float yaw = (float) Math.toDegrees(Math.atan2(-dx, dz));
        cap.yaw = normalizeAngle(yaw);
        cap.pitch = 0.0f;
        markDirty();
    }

    private static float normalizeAngle(float deg) {
        float a = deg % 360.0f;
        if (a > 180.0f) a -= 360.0f;
        if (a < -180.0f) a += 360.0f;
        return Math.round(a * 10.0f) / 10.0f;
    }

    public static void onRenderFrame() {
        try {
            Minecraft mc = Minecraft.getInstance();
            ClientLevel level = mc.level;
            if (level != lastLevel) {
                spawnedIds.clear();
                savedBakedScales.clear();
                lastLevel = level;
            }
            if (level == null || !FlashbackBridge.isReplayOpen()) return;
            ensureReplayLoaded();
            flushIfNeeded();
            syncBakedDisplays(level);

            if (!showCaptions || activeDoc == null || activeDoc.captions == null || activeDoc.captions.isEmpty()) {
                clearAllEntities(level);
                return;
            }

            boolean exporting = FlashbackBridge.isExporting();
            boolean paused = !exporting && FlashbackBridge.isPaused();
            double tick = FlashbackBridge.activeTickDouble();
            double videoSec = FlashbackBridge.videoSecondsAt(tick);

            List<SidecarData.CaptionItem> caps = activeDoc.captions;
            SidecarData.resolveCaptionLinks(caps);
            int count = Math.min(MAX_CAPTIONS, caps.size());
            Set<Integer> keep = new HashSet<>();

            // Chain preview clock (simulates ticks advancing from the chain's root start_tick while paused!)
            boolean chainPreviewActive = paused && chainPreviewRootId != null && !chainPreviewRootId.isEmpty() && animPreviewStartNanos > 0L;
            double chainVirtualTick = tick;
            double chainVirtualSec = videoSec;
            if (chainPreviewActive) {
                int minT = Integer.MAX_VALUE, maxT = 0;
                for (SidecarData.CaptionItem c0 : caps) {
                    if (SidecarData.inChain(caps, c0.id, chainPreviewRootId)) {
                        if (c0.start_tick < minT) minT = c0.start_tick;
                        int eT = c0.end_tick >= 0 ? c0.end_tick : (c0.start_tick + 100);
                        if (eT > maxT) maxT = eT;
                    }
                }
                double elapsed = (System.nanoTime() - animPreviewStartNanos) / 1_000_000_000.0;
                double chainDur = minT < Integer.MAX_VALUE ? Math.max(2.0, (maxT - minT) / 20.0 + 0.5) : 0.0;
                if (minT == Integer.MAX_VALUE || elapsed > chainDur) {
                    chainPreviewRootId = "";
                    animPreviewStartNanos = 0L;
                    chainPreviewActive = false;
                } else {
                    chainVirtualTick = minT + elapsed * 20.0;
                    chainVirtualSec = elapsed;
                }
            }

            for (int i = 0; i < count; i++) {
                SidecarData.CaptionItem c = caps.get(i);
                if (c.screen_mode) continue; // rendered directly on 2D screen by NowPlayingOverlay
                double startSec = FlashbackBridge.videoSecondsAt(c.start_tick);
                double endSec = c.end_tick >= 0 ? FlashbackBridge.videoSecondsAt(c.end_tick) : Double.POSITIVE_INFINITY;

                // Chain preview mode: evaluate every caption in this chain along the virtual clock!
                if (chainPreviewActive && SidecarData.inChain(caps, c.id, chainPreviewRootId)) {
                    int rootMin = Integer.MAX_VALUE;
                    for (SidecarData.CaptionItem c0 : caps) {
                        if (SidecarData.inChain(caps, c0.id, chainPreviewRootId) && c0.start_tick < rootMin) {
                            rootMin = c0.start_tick;
                        }
                    }
                    double cStartSec = (c.start_tick - rootMin) / 20.0;
                    double cEndSec = c.end_tick >= 0 ? ((c.end_tick - rootMin) / 20.0) : Double.POSITIVE_INFINITY;
                    SidecarData.EvalResult ev = SidecarData.evaluateCaption(
                            c, chainVirtualTick, chainVirtualSec, cStartSec, cEndSec, false, -1.0);
                    if (!ev.visible) continue;
                    renderCaptionLayers(level, BASE_ENTITY_ID - i * STRIDE, c, ev, keep);
                    continue;
                }

                // Single-caption wall-clock animation preview when user clicks "Preview anim" while paused
                double previewElapsed = -1.0;
                if (paused && c.id.equals(animPreviewCaptionId) && animPreviewStartNanos > 0L) {
                    double elapsed = (System.nanoTime() - animPreviewStartNanos) / 1_000_000_000.0;
                    double totalPrev = Math.max(c.anim_sec + c.fade_out_sec + 1.2, 2.2);
                    if (elapsed <= totalPrev) {
                        previewElapsed = elapsed;
                    } else {
                        animPreviewCaptionId = "";
                        animPreviewStartNanos = 0L;
                    }
                }

                // Real-time live preview: selected caption is ALWAYS visible while paused so edits show immediately!
                boolean forceLive = paused && !chainPreviewActive && previewElapsed < 0.0 && c.id.equals(selectedCaptionId);

                SidecarData.EvalResult ev = SidecarData.evaluateCaption(
                        c, tick, videoSec, startSec, endSec, forceLive, previewElapsed);
                if (!ev.visible) continue;

                int slotBase = BASE_ENTITY_ID - i * STRIDE;
                renderCaptionLayers(level, slotBase, c, ev, keep);
            }

            if (!spawnedIds.isEmpty()) {
                Integer[] existing = spawnedIds.toArray(new Integer[0]);
                for (int eid : existing) {
                    if (!keep.contains(eid)) removeEntity(level, eid);
                }
            }
        } catch (Throwable ignored) {}
    }

    /** Spawns/updates the main TextDisplay + optional outline, 3D extruded depth layers, and glow halo. */
    private static void renderCaptionLayers(ClientLevel level, int slotBase, SidecarData.CaptionItem c,
                                            SidecarData.EvalResult ev, Set<Integer> keep) {
        int sub = 0;
        float scale = Math.max(0.02f, c.size * ev.scaleMul);
        boolean fixed = "fixed".equals(c.facing);

        // Local right & forward vectors for true 3D depth/border stacking in fixed world space
        double radYaw = Math.toRadians(c.yaw);
        double fx = -Math.sin(radYaw), fz = Math.cos(radYaw); // direction text front faces
        double rx = Math.cos(radYaw), rz = Math.sin(radYaw);  // right along text plane

        // 1) Main front text entity
        Component mainComp = buildStyledComponent(c, ev, false, 0, 1.0f);
        upsertOne(level, slotBase - (sub++), c, ev, mainComp, c.x, c.y, c.z, scale,
                ev.offsetX, ev.offsetY, ev.offsetZ, ev.opacity, c.background, c.shadow, keep);

        // 2) Crisp outline / border (4 offset copies slightly behind text plane)
        if (c.outline) {
            Component borderComp = buildStyledComponent(c, ev, true, c.outlineRgbInt(), 1.0f);
            float bw = Math.max(0.015f, scale * 0.022f);
            double back = Math.max(0.012, scale * 0.010);
            float[][] dirs = {{bw, 0}, {-bw, 0}, {0, bw}, {0, -bw}};
            for (float[] d : dirs) {
                double bx = fixed ? (c.x - fx * back) : c.x;
                double bz = fixed ? (c.z - fz * back) : c.z;
                upsertOne(level, slotBase - (sub++), c, ev, borderComp, bx, c.y, bz, scale,
                        ev.offsetX + d[0], ev.offsetY + d[1], ev.offsetZ - (fixed ? 0f : 0.015f),
                        ev.opacity, 0, false, keep);
            }
        }

        // 3) True 3D extruded depth (up to 5 darkened layers stacked behind the text!)
        if (c.depth > 0.005f) {
            int layers = Math.max(2, Math.min(5, Math.round(c.depth * 18.0f)));
            double totalDepth = c.depth * scale * 0.45;
            for (int l = 1; l <= layers && sub < STRIDE - 1; l++) {
                float frac = l / (float) layers;
                float shade = 0.55f - 0.30f * frac;
                Component depthComp = buildStyledComponent(c, ev, false, 0, shade);
                double dBack = totalDepth * frac;
                double dx = fixed ? (c.x - fx * dBack) : c.x;
                double dz = fixed ? (c.z - fz * dBack) : c.z;
                double dy = c.y - scale * 0.012 * frac;
                upsertOne(level, slotBase - (sub++), c, ev, depthComp, dx, dy, dz, scale,
                        ev.offsetX, ev.offsetY, ev.offsetZ - (fixed ? 0f : (float) dBack),
                        ev.opacity, 0, false, keep);
            }
        }

        // 4) Soft glow halo (enlarged translucent layer behind)
        if (c.halo && sub < STRIDE) {
            Component haloComp = buildStyledComponent(c, ev, false, 0, 1.0f);
            double hBack = Math.max(0.03, scale * 0.035);
            double hx = fixed ? (c.x - fx * hBack) : c.x;
            double hz = fixed ? (c.z - fz * hBack) : c.z;
            upsertOne(level, slotBase - (sub++), c, ev, haloComp, hx, c.y - scale * 0.018, hz, scale * 1.12f,
                    ev.offsetX, ev.offsetY, ev.offsetZ - (fixed ? 0f : 0.04f),
                    ev.opacity * 0.28f, 0, false, keep);
        }
    }

    /** Builds a styled Minecraft Component supporting gradient, rainbow, typewriter, words, letters-fade, and glitch-in. */
    private static Component buildStyledComponent(SidecarData.CaptionItem c, SidecarData.EvalResult ev,
                                                  boolean forceSolidRgb, int solidRgb, float shadeMul) {
        String raw = c.text == null ? "" : c.text;
        int n = raw.length();
        if (n == 0) return Component.empty();

        // Determine how many characters are revealed for kinetic reveals
        int revealedChars = n;
        if ("words".equals(c.anim) && ev.revealProgress < 0.999f) {
            String[] words = raw.split("(?<=\\s)");
            int showW = Math.max(0, (int) Math.ceil(words.length * ev.revealProgress));
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < Math.min(showW, words.length); i++) sb.append(words[i]);
            raw = sb.toString();
            n = raw.length();
            revealedChars = n;
        } else if (("typewriter".equals(c.anim) || "letters-fade".equals(c.anim)) && ev.revealProgress < 0.999f) {
            revealedChars = Math.max(0, Math.min(n, (int) Math.round(n * ev.revealProgress)));
            raw = raw.substring(0, revealedChars);
            n = raw.length();
        } else if (ev.glitchActive) {
            revealedChars = Math.max(0, Math.min(n, (int) Math.floor(n * ev.revealProgress)));
        }

        // Apply optional letter spacing (spreads characters cleanly across long walls/hallways without distorting letters!)
        if (c.letter_spacing > 0 && n > 1) {
            String pad = " ".repeat(c.letter_spacing);
            StringBuilder spaced = new StringBuilder(n * (c.letter_spacing + 1));
            int origRevealed = revealedChars;
            int newRevealed = 0;
            for (int i = 0; i < n; i++) {
                char ch = raw.charAt(i);
                spaced.append(ch);
                if (i < origRevealed) newRevealed = spaced.length();
                if (i + 1 < n && ch != '\n' && raw.charAt(i + 1) != '\n') {
                    spaced.append(pad);
                }
            }
            raw = spaced.toString();
            n = raw.length();
            revealedChars = newRevealed;
        }

        boolean useRainbow = !forceSolidRgb && "rainbow".equals(c.idle);
        boolean useGrad = !forceSolidRgb && !useRainbow && c.colour2 != null && !c.colour2.isBlank();
        int rgb1 = forceSolidRgb ? solidRgb : c.rgbInt();
        int rgb2 = useGrad ? c.rgb2Int() : rgb1;

        if (!useGrad && !useRainbow && !ev.glitchActive) {
            int col = darken(rgb1, shadeMul);
            Style st = baseStyle(c, col, false);
            return Component.literal(raw).setStyle(st);
        }

        MutableComponent root = Component.empty();
        int denom = Math.max(1, n - 1);
        for (int i = 0; i < n; i++) {
            char ch = raw.charAt(i);
            boolean obf = ev.glitchActive && i >= revealedChars && !Character.isWhitespace(ch);
            int rgb;
            if (useRainbow) {
                float hue = ((i / (float) Math.max(6, n)) - ev.idleTime * 0.45f) % 1.0f;
                if (hue < 0) hue += 1.0f;
                rgb = hsvToRgb(hue, 0.85f, 1.0f);
            } else if (useGrad) {
                rgb = lerpRgb(rgb1, rgb2, i / (float) denom);
            } else {
                rgb = rgb1;
            }
            rgb = darken(rgb, shadeMul);
            root.append(Component.literal(String.valueOf(ch)).setStyle(baseStyle(c, rgb, obf)));
        }
        return root;
    }

    private static Style baseStyle(SidecarData.CaptionItem c, int rgb, boolean obfuscated) {
        Style st = Style.EMPTY.withColor(TextColor.fromRgb(rgb));
        if (c.bold) st = st.withBold(true);
        if (c.italic) st = st.withItalic(true);
        if (c.underline) st = st.withUnderlined(true);
        if (c.strikethrough) st = st.withStrikethrough(true);
        if (obfuscated) st = st.withObfuscated(true);
        return st;
    }

    private static int darken(int rgb, float mul) {
        if (mul >= 0.999f) return rgb;
        int r = Math.max(0, Math.min(255, Math.round(((rgb >> 16) & 0xFF) * mul)));
        int g = Math.max(0, Math.min(255, Math.round(((rgb >> 8) & 0xFF) * mul)));
        int b = Math.max(0, Math.min(255, Math.round((rgb & 0xFF) * mul)));
        return (r << 16) | (g << 8) | b;
    }

    private static int lerpRgb(int a, int b, float t) {
        int r = Math.round(((a >> 16) & 0xFF) * (1 - t) + ((b >> 16) & 0xFF) * t);
        int g = Math.round(((a >> 8) & 0xFF) * (1 - t) + ((b >> 8) & 0xFF) * t);
        int bl = Math.round((a & 0xFF) * (1 - t) + (b & 0xFF) * t);
        return (r << 16) | (g << 8) | bl;
    }

    private static int hsvToRgb(float h, float s, float v) {
        float c = v * s;
        float x = c * (1 - Math.abs((h * 6f) % 2f - 1));
        float m = v - c;
        float r = 0, g = 0, b = 0;
        int sec = (int) (h * 6f) % 6;
        switch (sec) {
            case 0 -> { r = c; g = x; }
            case 1 -> { r = x; g = c; }
            case 2 -> { g = c; b = x; }
            case 3 -> { g = x; b = c; }
            case 4 -> { r = x; b = c; }
            default -> { r = c; b = x; }
        }
        return (Math.round((r + m) * 255) << 16) | (Math.round((g + m) * 255) << 8) | Math.round((b + m) * 255);
    }

    @SuppressWarnings({"unchecked", "rawtypes"})
    private static void upsertOne(ClientLevel level, int eid, SidecarData.CaptionItem c, SidecarData.EvalResult ev,
                                  Component comp, double x, double y, double z, float scale,
                                  float ox, float oy, float oz, float opacity, int background, boolean shadow,
                                  Set<Integer> keep) {
        keep.add(eid);
        Entity existing = level.getEntity(eid);
        Display.TextDisplay td;
        if (existing instanceof Display.TextDisplay found) {
            td = found;
        } else {
            if (existing != null) level.removeEntity(eid, Entity.RemovalReason.DISCARDED);
            td = new Display.TextDisplay(EntityType.TEXT_DISPLAY, level);
            td.setId(eid);
            td.setPos(x, y, z);
            level.addEntity(td);
            spawnedIds.add(eid);
        }

        td.setPos(x, y, z);
        td.xo = td.xOld = x;
        td.yo = td.yOld = y;
        td.zo = td.zOld = z;
        boolean fixed = "fixed".equals(c.facing);
        float yaw = fixed ? (c.yaw + ev.extraYawDeg) : 0.0f;
        float pitch = fixed ? c.pitch : 0.0f;
        td.setYRot(yaw);
        td.setXRot(pitch);
        td.yRotO = yaw;
        td.xRotO = pitch;

        var data = td.getEntityData();
        byte bb = switch (c.facing) {
            case "vertical" -> (byte) 1;
            case "center" -> (byte) 3;
            default -> (byte) 0;
        };
        data.set(DisplayAccessor.mcsm$billboardId(), bb);
        float sx = Math.max(0.2f, Math.min(25.0f, c.scale_x <= 0.01f ? 1.0f : c.scale_x));
        data.set(DisplayAccessor.mcsm$scaleId(), new Vector3f(scale * sx, scale, scale));
        data.set(DisplayAccessor.mcsm$translationId(), new Vector3f(ox, oy, oz));

        Quaternionf q = new Quaternionf();
        if (Math.abs(ev.extraPitchDeg) > 0.01f) q.rotateX((float) Math.toRadians(ev.extraPitchDeg));
        if (!fixed && Math.abs(ev.extraYawDeg) > 0.01f) q.rotateY((float) Math.toRadians(ev.extraYawDeg));
        float totalRoll = c.roll + ev.extraRollDeg;
        if (Math.abs(totalRoll) > 0.01f) q.rotateZ((float) Math.toRadians(-totalRoll));
        data.set(DisplayAccessor.mcsm$leftRotationId(), q);

        data.set(DisplayAccessor.mcsm$brightnessId(), c.glow ? Brightness.FULL_BRIGHT.pack() : Display.NO_BRIGHTNESS_OVERRIDE);
        data.set(DisplayAccessor.mcsm$viewRangeId(), 16.0f);
        data.set(DisplayAccessor.mcsm$widthId(), 0.0f);
        data.set(DisplayAccessor.mcsm$heightId(), 0.0f);

        data.set(TextDisplayAccessor.mcsm$textId(), comp);
        data.set(TextDisplayAccessor.mcsm$lineWidthId(), 100000);
        data.set(TextDisplayAccessor.mcsm$backgroundId(), background);

        int alphaByte = Math.max(26, Math.min(255, Math.round(opacity * 255.0f)));
        data.set(TextDisplayAccessor.mcsm$opacityId(), (byte) (alphaByte >= 255 ? -1 : alphaByte));

        byte flags = (byte) (shadow ? 1 : 0);
        if (c.see_through) flags |= 2; // FLAG_SEE_THROUGH: render cleanly in front of ALL blocks!
        if ("left".equals(c.align)) flags |= 8;
        else if ("right".equals(c.align)) flags |= 16;
        data.set(TextDisplayAccessor.mcsm$styleFlagsId(), flags);

        td.tick();
    }

    @SuppressWarnings({"unchecked", "rawtypes"})
    private static void syncBakedDisplays(ClientLevel level) {
        if (!hideBakedDisplays && savedBakedScales.isEmpty()) return;
        for (Entity e : level.entitiesForRendering()) {
            if (!(e instanceof Display.TextDisplay td)) continue;
            int id = td.getId();
            if (id <= BASE_ENTITY_ID && id > BASE_ENTITY_ID - MAX_CAPTIONS * STRIDE - 32) continue;
            if (hideBakedDisplays) {
                if (!savedBakedScales.containsKey(id)) {
                    Object curObj = td.getEntityData().get(DisplayAccessor.mcsm$scaleId());
                    if (curObj instanceof Vector3fc cur) {
                        savedBakedScales.put(id, new Vector3f(cur.x(), cur.y(), cur.z()));
                    } else {
                        savedBakedScales.put(id, new Vector3f(1f, 1f, 1f));
                    }
                }
                td.getEntityData().set(DisplayAccessor.mcsm$scaleId(), new Vector3f(0f, 0f, 0f));
                td.tick();
            } else {
                Vector3f orig = savedBakedScales.remove(id);
                if (orig != null) {
                    td.getEntityData().set(DisplayAccessor.mcsm$scaleId(), orig);
                    td.tick();
                }
            }
        }
    }

    private static void removeEntity(ClientLevel level, int eid) {
        if (level != null && level.getEntity(eid) != null) {
            level.removeEntity(eid, Entity.RemovalReason.DISCARDED);
        }
        spawnedIds.remove(eid);
    }

    private static void clearAllEntities(ClientLevel level) {
        if (spawnedIds.isEmpty()) return;
        if (level != null) {
            for (int eid : spawnedIds) {
                if (level.getEntity(eid) != null) {
                    level.removeEntity(eid, Entity.RemovalReason.DISCARDED);
                }
            }
        }
        spawnedIds.clear();
    }
}
