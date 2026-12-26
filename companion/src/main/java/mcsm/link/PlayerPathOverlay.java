package mcsm.link;

import net.minecraft.client.Camera;
import net.minecraft.client.Minecraft;
import net.minecraft.world.phys.Vec3;

import java.lang.reflect.Method;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Real-world 3D Player Path Tracing &amp; Area Timelapse Boundary Ring overlay.
 *
 * <p><b>100% Preview-Only (NEVER visible in exported MP4s):</b>
 * <ol>
 *   <li>Explicitly returns immediately whenever {@link FlashbackBridge#isExporting()} is true.</li>
 *   <li>Draws onto ImGui's background draw list ({@code ImGui.getBackgroundDrawList()}), which
 *       Flashback's video exporter never captures!</li>
 * </ol>
 *
 * <p>Shows every player's <b>FUTURE path</b> (bright glowing color-coded line + directional dots
 * every 5s + player name tip badge) and softer <b>PAST trail</b> in real 3D perspective across
 * MC 1.21.5 – 26.1+.
 */
public final class PlayerPathOverlay {
    private static volatile boolean enabled = false;
    private static volatile boolean radarEnabled = false;
    private static volatile int futureSec = 30;  // 15, 30, 60, 120, 600
    private static volatile int pastSec = 10;    // 0, 10, 30
    private static final Set<String> hiddenPlayers = ConcurrentHashMap.newKeySet();

    // Optional 3D Area Timelapse boundary ring preview
    private static volatile boolean showAreaRing = false;
    private static volatile double areaX = 0.0, areaY = 70.0, areaZ = 0.0, areaRadius = 55.0;

    // Shaded ImDrawList reflection cache
    private static volatile boolean reflInit = false;
    private static Method mAddLine;
    private static Method mAddCircleFilled;
    private static Method mAddRectFilled;
    private static Method mAddText;

    // Cross-version Camera reflection cache (MC 1.21.5-1.21.11 getPosition/getYRot/getXRot vs MC 26.1+ position/yRot/xRot)
    private static volatile boolean camReflInit = false;
    private static Method mCamPos;
    private static Method mCamYRot;
    private static Method mCamXRot;

    // Distinct bright ABGR colors (0xAABBGGRR) per player
    private static final int[] PLAYER_COLS = {
            0xFFFFFF44, // bright cyan
            0xFF33CCFF, // bright gold
            0xFF6666FF, // coral-red
            0xFF66FF66, // bright lime
            0xFFFF77CC, // violet-pink
            0xFFFFAA44, // sky-blue
            0xFF44AAFF, // warm orange
    };

    private PlayerPathOverlay() {}

    public static boolean isEnabled() { return enabled; }
    public static void setEnabled(boolean on) { enabled = on; }
    public static boolean isRadarEnabled() { return radarEnabled; }
    public static void setRadarEnabled(boolean on) { radarEnabled = on; }
    public static int getFutureSec() { return futureSec; }
    public static void setFutureSec(int s) { futureSec = Math.max(5, s); }
    public static int getPastSec() { return pastSec; }
    public static void setPastSec(int s) { pastSec = Math.max(0, s); }
    public static boolean isPlayerHidden(String name) { return name != null && hiddenPlayers.contains(name); }
    public static void togglePlayerHidden(String name) {
        if (name == null) return;
        if (!hiddenPlayers.remove(name)) hiddenPlayers.add(name);
    }

    public static void setAreaRing(boolean show, double x, double y, double z, double radius) {
        showAreaRing = show;
        areaX = x; areaY = y; areaZ = z; areaRadius = Math.max(4.0, radius);
    }

    public static boolean isAreaRingShown() { return showAreaRing; }

    /**
     * Renders real-time 3D player future/past trajectories + optional area ring onto ImGui's
     * background draw list. Safe to call every UI frame; NEVER draws during video export!
     */
    public static void render() {
        if ((!enabled && !showAreaRing && !radarEnabled) || FlashbackBridge.isExporting() || !FlashbackBridge.isReplayOpen()) {
            return;
        }
        try {
            Object dl = ImGuiBridge.getBackgroundDrawList();
            if (dl == null || !ensureRefl(dl)) return;

            Minecraft mc = Minecraft.getInstance();
            if (mc == null || mc.gameRenderer == null || mc.options == null) return;
            Camera cam = mc.gameRenderer.getMainCamera();
            if (cam == null) return;

            float W = ImGuiBridge.getDisplayWidth();
            float H = ImGuiBridge.getDisplayHeight();
            if (W < 64f || H < 64f) {
                if (mc.getWindow() != null) {
                    W = mc.getWindow().getScreenWidth();
                    H = mc.getWindow().getScreenHeight();
                }
            }
            if (W < 64f || H < 64f) return;

            double[] pose = readCameraPose(mc);
            if (pose == null) return;
            double cx = pose[0], cy = pose[1], cz = pose[2];
            double yawRad = Math.toRadians(pose[3]);
            double pitchRad = Math.toRadians(pose[4]);
            double sinY = Math.sin(yawRad), cosY = Math.cos(yawRad);
            double sinP = Math.sin(pitchRad), cosP = Math.cos(pitchRad);

            // Exact Minecraft right-handed camera basis vectors
            double fx = -sinY * cosP, fy = -sinP, fz = cosY * cosP;
            double rx = -cosY,        ry = 0.0,   rz = -sinY;
            double ux = -sinY * sinP, uy = cosP,  uz = cosY * sinP;

            double fovDeg = 70.0;
            try {
                Integer optFov = mc.options.fov().get();
                if (optFov != null && optFov >= 30 && optFov <= 120) fovDeg = optFov;
            } catch (Throwable ignored) {}
            double focalY = (H * 0.5) / Math.tan(Math.toRadians(fovDeg) * 0.5);

            // 1) Optional 3D Area Timelapse boundary circle
            if (showAreaRing) {
                int segs = 48;
                double prevX = areaX + areaRadius, prevZ = areaZ;
                for (int i = 1; i <= segs; i++) {
                    double ang = (Math.PI * 2.0 * i) / segs;
                    double nx = areaX + Math.cos(ang) * areaRadius;
                    double nz = areaZ + Math.sin(ang) * areaRadius;
                    drawSegment3D(dl, prevX, areaY + 0.4, prevZ, nx, areaY + 0.4, nz,
                            cx, cy, cz, rx, ry, rz, ux, uy, uz, fx, fy, fz, W, H, focalY,
                            0xCCFFFF44, 2.5f);
                    prevX = nx; prevZ = nz;
                }
                float[] cScr = projectPoint(areaX, areaY + 2.0, areaZ,
                        cx, cy, cz, rx, ry, rz, ux, uy, uz, fx, fy, fz, W, H, focalY);
                if (cScr != null) {
                    String lbl = String.format(Locale.ROOT, "AREA CENTER (r=%.0f)", areaRadius);
                    mAddRectFilled.invoke(dl, cScr[0] - 4f, cScr[1] - 2f, cScr[0] + lbl.length() * 6.4f + 6f, cScr[1] + 15f, 0xCC121620);
                    mAddText.invoke(dl, cScr[0], cScr[1], 0xFFFFFF44, lbl);
                }
            }

            // 1b) Preview-only Live Multi-Player Radar + 3D/Off-Screen Player Pointers (NEVER exported!)
            if (radarEnabled && mc.level != null) {
                renderMultiPlayerRadarAndPointers(dl, mc, cx, cy, cz, pose[3], rx, ry, rz, ux, uy, uz, fx, fy, fz, W, H, focalY);
            }

            if (!enabled) return;

            String curUid = FlashbackBridge.currentReplayUuid();
            SidecarData.PanelDoc doc = WorldCaptionManager.getDoc();
            ReplayPathScanner.ensureScannedAsync(curUid, doc != null ? doc.file : "");

            List<ReplayPathScanner.PlayerTrack> tracks = ReplayPathScanner.getTracks();
            if (tracks.isEmpty()) return;

            int curTick = FlashbackBridge.currentTick();
            int minPastTick = Math.max(0, curTick - pastSec * 20);
            int maxFutureTick = curTick + futureSec * 20;

            for (int ti = 0; ti < tracks.size(); ti++) {
                ReplayPathScanner.PlayerTrack tr = tracks.get(ti);
                if (tr.size() < 2 || hiddenPlayers.contains(tr.name)) continue;

                int baseCol = PLAYER_COLS[ti % PLAYER_COLS.length];
                int pastCol = (baseCol & 0x00FFFFFF) | 0x68000000;
                int outlineCol = 0xAA080C12;

                // 2a) Past trail (softer translucent line)
                if (pastSec > 0) {
                    int pStart = tr.lowerBound(minPastTick);
                    int pEnd = Math.min(tr.size() - 1, tr.lowerBound(curTick));
                    for (int i = pStart; i < pEnd; i++) {
                        if (tr.ticks[i + 1] - tr.ticks[i] > 200) continue; // skip teleport / respawn gap
                        drawSegment3D(dl,
                                tr.xs[i], tr.ys[i] + 0.35, tr.zs[i],
                                tr.xs[i + 1], tr.ys[i + 1] + 0.35, tr.zs[i + 1],
                                cx, cy, cz, rx, ry, rz, ux, uy, uz, fx, fy, fz, W, H, focalY,
                                pastCol, 1.8f);
                    }
                }

                // 2b) FUTURE path (solid glowing line + 5s time dots + future tip badge!)
                int fStart = Math.max(0, tr.lowerBound(curTick) - 1);
                int fEnd = Math.min(tr.size() - 1, tr.lowerBound(maxFutureTick));
                int lastDotTick = curTick;
                float[] tipScreen = null;
                int tipAheadSec = 0;

                for (int i = fStart; i < fEnd; i++) {
                    if (tr.ticks[i + 1] - tr.ticks[i] > 200) continue;
                    double x1 = tr.xs[i], y1 = tr.ys[i] + 0.45, z1 = tr.zs[i];
                    double x2 = tr.xs[i + 1], y2 = tr.ys[i + 1] + 0.45, z2 = tr.zs[i + 1];
                    // Dark subtle under-stroke + vivid future path stroke
                    drawSegment3D(dl, x1, y1, z1, x2, y2, z2,
                            cx, cy, cz, rx, ry, rz, ux, uy, uz, fx, fy, fz, W, H, focalY,
                            outlineCol, 4.6f);
                    drawSegment3D(dl, x1, y1, z1, x2, y2, z2,
                            cx, cy, cz, rx, ry, rz, ux, uy, uz, fx, fy, fz, W, H, focalY,
                            baseCol, 2.6f);

                    int tNxt = tr.ticks[i + 1];
                    if (tNxt - lastDotTick >= 100) { // every 5s mark a crisp future waypoint dot!
                        lastDotTick = tNxt;
                        float[] pt = projectPoint(x2, y2, z2,
                                cx, cy, cz, rx, ry, rz, ux, uy, uz, fx, fy, fz, W, H, focalY);
                        if (pt != null && pt[0] >= 0 && pt[0] <= W && pt[1] >= 0 && pt[1] <= H) {
                            mAddCircleFilled.invoke(dl, pt[0], pt[1], 4.2f, outlineCol);
                            mAddCircleFilled.invoke(dl, pt[0], pt[1], 2.8f, baseCol);
                            int ahead = Math.max(1, (tNxt - curTick) / 20);
                            if (ahead == 5 || ahead == 10 || ahead == 20 || ahead == 30 || ahead == 60) {
                                mAddText.invoke(dl, pt[0] + 5f, pt[1] - 7f, baseCol, "+" + ahead + "s");
                            }
                        }
                    }
                }
                if (fEnd > fStart && fEnd < tr.size()) {
                    tipAheadSec = Math.max(0, (tr.ticks[fEnd] - curTick) / 20);
                    tipScreen = projectPoint(tr.xs[fEnd], tr.ys[fEnd] + 1.2, tr.zs[fEnd],
                            cx, cy, cz, rx, ry, rz, ux, uy, uz, fx, fy, fz, W, H, focalY);
                }
                if (tipScreen != null && tipAheadSec >= 2
                        && tipScreen[0] >= 4 && tipScreen[0] <= W - 40
                        && tipScreen[1] >= 4 && tipScreen[1] <= H - 20) {
                    String badge = tr.name + " (+" + tipAheadSec + "s)";
                    float bw = badge.length() * 6.4f + 10f;
                    mAddRectFilled.invoke(dl, tipScreen[0] - 4f, tipScreen[1] - 2f, tipScreen[0] + bw, tipScreen[1] + 15f, 0xD010141C);
                    mAddCircleFilled.invoke(dl, tipScreen[0] - 8f, tipScreen[1] + 6f, 4.5f, baseCol);
                    mAddText.invoke(dl, tipScreen[0] + 1f, tipScreen[1], baseCol, badge);
                }
            }
        } catch (Throwable ignored) {}
    }

    private static void renderMultiPlayerRadarAndPointers(
            Object dl, Minecraft mc,
            double cx, double cy, double cz, double camYawDeg,
            double rx, double ry, double rz,
            double ux, double uy, double uz,
            double fx, double fy, double fz,
            float W, float H, double focalY) throws Exception {
        java.util.List<? extends net.minecraft.world.entity.player.Player> loaded = mc.level.players();
        if (loaded == null || loaded.isEmpty()) return;

        // Collect all real spawned players (excluding the local free-cam spectator entity)
        java.util.List<net.minecraft.world.entity.player.Player> others = new java.util.ArrayList<>();
        for (net.minecraft.world.entity.player.Player p : loaded) {
            if (p == null || p == mc.player) continue;
            others.add(p);
        }

        // Top-right compact circular radar (rotated with camera yaw so UP = forward!)
        float rad = 68f;
        float rCx = W - rad - 22f;
        float rCy = rad + 42f;
        double maxRange = 96.0;
        mAddCircleFilled.invoke(dl, rCx, rCy, rad + 2f, 0xD80A0E16);
        // Range rings at 32m, 64m, 96m via crisp 32-gon lines
        drawRing2D(dl, rCx, rCy, rad, 0xCC4B6088, 1.5f);
        drawRing2D(dl, rCx, rCy, rad * (64f / 96f), 0x554B6088, 1.0f);
        drawRing2D(dl, rCx, rCy, rad * (32f / 96f), 0x554B6088, 1.0f);
        // Camera forward FOV cone lines + center dot
        mAddLine.invoke(dl, rCx, rCy, rCx - rad * 0.45f, rCy - rad * 0.82f, 0x5577CCFF, 1.2f);
        mAddLine.invoke(dl, rCx, rCy, rCx + rad * 0.45f, rCy - rad * 0.82f, 0x5577CCFF, 1.2f);
        mAddCircleFilled.invoke(dl, rCx, rCy, 3.5f, 0xFFFFFFFF);
        String hdr = "NEARBY (" + others.size() + ")";
        mAddRectFilled.invoke(dl, rCx - 38f, rCy - rad - 18f, rCx + 38f, rCy - rad - 3f, 0xD00B101A);
        mAddText.invoke(dl, rCx - 32f, rCy - rad - 17f, others.size() >= 2 ? 0xFF66FF88 : 0xFFCCCCCC, hdr);

        double yawRad = Math.toRadians(camYawDeg);
        double sinY = Math.sin(yawRad), cosY = Math.cos(yawRad);

        for (int i = 0; i < others.size(); i++) {
            net.minecraft.world.entity.player.Player p = others.get(i);
            String name = p.getName() != null ? p.getName().getString() : ("Player" + i);
            int col = PLAYER_COLS[i % PLAYER_COLS.length];
            double px = p.getX(), py = p.getY(), pz = p.getZ();
            double dx = px - cx, dy = py - cy, dz = pz - cz;
            double dist3 = Math.sqrt(dx * dx + dy * dy + dz * dz);

            // 1) Radar dot (camera-relative forward/right projection)
            double fwd = dx * (-sinY) + dz * cosY;
            double right = dx * (-cosY) + dz * (-sinY);
            double horiz = Math.hypot(fwd, right);
            double clamped = Math.min(maxRange, horiz);
            double scale = horiz > 0.001 ? (clamped / maxRange) * (rad - 6f) / horiz : 0.0;
            float dotX = rCx + (float) (right * scale);
            float dotY = rCy - (float) (fwd * scale);
            mAddCircleFilled.invoke(dl, dotX, dotY, 4.5f, 0xDD080B12);
            mAddCircleFilled.invoke(dl, dotX, dotY, 3.2f, col);
            String shortNm = name.length() > 10 ? name.substring(0, 10) : name;
            mAddText.invoke(dl, dotX + 5f, dotY - 6f, col, shortNm);

            // 2) On-screen floating tag OR screen-edge directional pointer pill!
            double zCam = dx * fx + (py + 2.2 - cy) * fy + dz * fz;
            double xCam = dx * rx + (py + 2.2 - cy) * ry + dz * rz;
            double yCam = dx * ux + (py + 2.2 - cy) * uy + dz * uz;
            String tag = String.format(Locale.ROOT, "%s (%.0fm)", name, dist3);
            if (zCam >= 0.4) {
                float sx = (float) (W * 0.5 + (xCam / zCam) * focalY);
                float sy = (float) (H * 0.5 - (yCam / zCam) * focalY);
                if (sx >= 24f && sx <= W - 24f && sy >= 24f && sy <= H - 24f) {
                    float tw = tag.length() * 6.3f + 10f;
                    mAddRectFilled.invoke(dl, sx - tw * 0.5f, sy - 16f, sx + tw * 0.5f, sy, 0xCC0D121B);
                    mAddText.invoke(dl, sx - tw * 0.5f + 5f, sy - 15f, col, tag);
                    continue;
                }
            }
            // Off-screen or behind camera -> clamp clean directional arrow pill to viewport edge!
            double ex = xCam;
            double ey = -yCam;
            if (zCam < 0.4) {
                ex = -ex;
                ey = Math.abs(ey) < 0.2 ? 1.0 : ey;
            }
            double mag = Math.hypot(ex, ey);
            if (mag < 1e-4) { ex = 1.0; ey = 0.0; mag = 1.0; }
            double ux2 = ex / mag, uy2 = ey / mag;
            float padX = 88f, padY = 42f;
            float halfW = Math.max(40f, W * 0.5f - padX);
            float halfH = Math.max(40f, H * 0.5f - padY);
            float tEdge = Math.min(
                    Math.abs(ux2) > 1e-4 ? (float) (halfW / Math.abs(ux2)) : Float.MAX_VALUE,
                    Math.abs(uy2) > 1e-4 ? (float) (halfH / Math.abs(uy2)) : Float.MAX_VALUE);
            float pxScr = W * 0.5f + (float) (ux2 * tEdge);
            float pyScr = H * 0.5f + (float) (uy2 * tEdge);
            String arrow = Math.abs(ux2) > Math.abs(uy2)
                    ? (ux2 < 0 ? "< " + tag : tag + " >")
                    : (uy2 < 0 ? "^ " + tag : "v " + tag);
            float aw = arrow.length() * 6.3f + 12f;
            float bx0 = Math.max(8f, Math.min(W - aw - 8f, pxScr - aw * 0.5f));
            float by0 = Math.max(28f, Math.min(H - 26f, pyScr - 9f));
            mAddRectFilled.invoke(dl, bx0, by0, bx0 + aw, by0 + 18f, 0xD8121824);
            mAddText.invoke(dl, bx0 + 6f, by0 + 2f, col, arrow);
        }
    }

    private static void drawRing2D(Object dl, float cx, float cy, float r, int col, float thick) throws Exception {
        int segs = 32;
        float px = cx + r, py = cy;
        for (int i = 1; i <= segs; i++) {
            double a = (Math.PI * 2.0 * i) / segs;
            float nx = cx + (float) (Math.cos(a) * r);
            float ny = cy + (float) (Math.sin(a) * r);
            mAddLine.invoke(dl, px, py, nx, ny, col, thick);
            px = nx; py = ny;
        }
    }

    private static float[] projectPoint(double wx, double wy, double wz,
                                        double cx, double cy, double cz,
                                        double rx, double ry, double rz,
                                        double ux, double uy, double uz,
                                        double fx, double fy, double fz,
                                        float W, float H, double focalY) {
        double dx = wx - cx, dy = wy - cy, dz = wz - cz;
        double zCam = dx * fx + dy * fy + dz * fz;
        if (zCam < 0.25) return null;
        double xCam = dx * rx + dy * ry + dz * rz;
        double yCam = dx * ux + dy * uy + dz * uz;
        float sx = (float) (W * 0.5 + (xCam / zCam) * focalY);
        float sy = (float) (H * 0.5 - (yCam / zCam) * focalY);
        return new float[]{sx, sy};
    }

    private static void drawSegment3D(Object dl,
                                      double x1, double y1, double z1,
                                      double x2, double y2, double z2,
                                      double cx, double cy, double cz,
                                      double rx, double ry, double rz,
                                      double ux, double uy, double uz,
                                      double fx, double fy, double fz,
                                      float W, float H, double focalY,
                                      int col, float thickness) throws Exception {
        double dx1 = x1 - cx, dy1 = y1 - cy, dz1 = z1 - cz;
        double dx2 = x2 - cx, dy2 = y2 - cy, dz2 = z2 - cz;
        double xc1 = dx1 * rx + dy1 * ry + dz1 * rz;
        double yc1 = dx1 * ux + dy1 * uy + dz1 * uz;
        double zc1 = dx1 * fx + dy1 * fy + dz1 * fz;
        double xc2 = dx2 * rx + dy2 * ry + dz2 * rz;
        double yc2 = dx2 * ux + dy2 * uy + dz2 * uz;
        double zc2 = dx2 * fx + dy2 * fy + dz2 * fz;

        final double zNear = 0.25;
        if (zc1 < zNear && zc2 < zNear) return;
        if (zc1 < zNear) {
            double t = (zNear - zc1) / Math.max(1e-6, zc2 - zc1);
            xc1 += t * (xc2 - xc1);
            yc1 += t * (yc2 - yc1);
            zc1 = zNear;
        } else if (zc2 < zNear) {
            double t = (zNear - zc2) / Math.max(1e-6, zc1 - zc2);
            xc2 += t * (xc1 - xc2);
            yc2 += t * (yc1 - yc2);
            zc2 = zNear;
        }

        float sx1 = (float) (W * 0.5 + (xc1 / zc1) * focalY);
        float sy1 = (float) (H * 0.5 - (yc1 / zc1) * focalY);
        float sx2 = (float) (W * 0.5 + (xc2 / zc2) * focalY);
        float sy2 = (float) (H * 0.5 - (yc2 / zc2) * focalY);

        // Quick frustum cull
        if ((sx1 < -200f && sx2 < -200f) || (sx1 > W + 200f && sx2 > W + 200f)
                || (sy1 < -200f && sy2 < -200f) || (sy1 > H + 200f && sy2 > H + 200f)) {
            return;
        }
        mAddLine.invoke(dl, sx1, sy1, sx2, sy2, col, thickness);
    }

    /** Cross-version live camera pose {@code [x, y, z, yawDeg, pitchDeg]} (works on MC 1.21.5 – 26.1+). */
    public static double[] readCameraPose(Minecraft mc) {
        if (mc == null) return null;
        try {
            if (mc.gameRenderer != null) {
                Camera cam = mc.gameRenderer.getMainCamera();
                if (cam != null) {
                    if (!camReflInit) {
                        camReflInit = true;
                        for (Method m : cam.getClass().getMethods()) {
                            if (m.getParameterCount() != 0) continue;
                            String n = m.getName();
                            if (m.getReturnType() == Vec3.class && (n.equals("position") || n.equals("getPosition") || n.equals("method_19326"))) {
                                mCamPos = m;
                            } else if (m.getReturnType() == float.class && (n.equals("yRot") || n.equals("getYRot") || n.equals("method_19330"))) {
                                mCamYRot = m;
                            } else if (m.getReturnType() == float.class && (n.equals("xRot") || n.equals("getXRot") || n.equals("method_19329"))) {
                                mCamXRot = m;
                            }
                        }
                    }
                    if (mCamPos != null && mCamYRot != null && mCamXRot != null) {
                        Vec3 p = (Vec3) mCamPos.invoke(cam);
                        float yr = (float) mCamYRot.invoke(cam);
                        float xr = (float) mCamXRot.invoke(cam);
                        if (p != null) return new double[]{p.x, p.y, p.z, yr, xr};
                    }
                }
            }
        } catch (Throwable ignored) {}
        try {
            net.minecraft.world.entity.Entity e = mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player;
            if (e != null) {
                Vec3 p = e.getEyePosition(1.0f);
                return new double[]{p.x, p.y, p.z, e.getYRot(), e.getXRot()};
            }
        } catch (Throwable ignored) {}
        return null;
    }

    private static boolean ensureRefl(Object drawList) {
        if (reflInit) return mAddLine != null;
        synchronized (PlayerPathOverlay.class) {
            if (reflInit) return mAddLine != null;
            reflInit = true;
            try {
                Class<?> dl = drawList.getClass();
                mAddLine = dl.getMethod("addLine", float.class, float.class, float.class, float.class, int.class, float.class);
                mAddCircleFilled = dl.getMethod("addCircleFilled", float.class, float.class, float.class, int.class);
                mAddRectFilled = dl.getMethod("addRectFilled", float.class, float.class, float.class, float.class, int.class);
                mAddText = dl.getMethod("addText", float.class, float.class, int.class, String.class);
            } catch (Throwable ignored) {
                mAddLine = null;
            }
            return mAddLine != null;
        }
    }
}
