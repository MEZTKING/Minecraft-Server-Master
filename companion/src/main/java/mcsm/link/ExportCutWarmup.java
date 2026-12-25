package mcsm.link;

import net.minecraft.client.Minecraft;
import net.minecraft.client.PrioritizeChunkUpdates;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.phys.Vec3;
import org.lwjgl.glfw.GLFW;
import org.lwjgl.glfw.GLFWVidMode;

import java.lang.reflect.Method;

/**
 * Automates gap-free chunk rendering during Flashback video exports:
 * <ol>
 *   <li>Temporarily switches Minecraft's {@code PrioritizeChunkUpdates} to {@code NEARBY} (Fully Blocking)
 *       and disables chunk fade-in animation (MC 26.1+) for the duration of the export, restoring both cleanly on finish.</li>
 *   <li>Watches every exported frame right after {@code EditorState.applyKeyframes(...)}; whenever the camera
 *       teleports (&gt; 8 blocks), snaps rotation (&gt; 35&deg;), or jumps across a timelapse (&gt; 25 ticks),
 *       injects extra warmup dummy frames ONLY on that cut frame so occlusion culling, chunks, lighting, and shaders
 *       load completely with zero visible world gaps and zero slowdown on smooth frames.</li>
 * </ol>
 */
public final class ExportCutWarmup {
    private static boolean hasPrev = false;
    private static double prevX, prevY, prevZ;
    private static float prevYaw, prevPitch;
    private static double prevTick = -1.0;

    private static boolean activeAntiGap = true;
    private static int activeCutWarmup = 10;
    private static int activeBaseDummy = 0;

    private static PrioritizeChunkUpdates savedPrioritize = null;
    private static Object savedFadeOpt = null;
    private static Double savedFadeVal = null;

    private static volatile int[] cachedNativeRes = null;

    private ExportCutWarmup() {}

    /** Detects the user's primary display native resolution (e.g. 2560x1440, 3440x1440, 3840x2160). */
    public static int[] detectNativeResolution() {
        int[] c = cachedNativeRes;
        if (c != null) return c;
        int w = 0, h = 0;
        try {
            long mon = GLFW.glfwGetPrimaryMonitor();
            if (mon != 0L) {
                GLFWVidMode vm = GLFW.glfwGetVideoMode(mon);
                if (vm != null && vm.width() >= 640 && vm.height() >= 360) {
                    w = vm.width();
                    h = vm.height();
                }
            }
        } catch (Throwable ignored) {}
        if (w <= 0 || h <= 0) {
            try {
                Minecraft mc = Minecraft.getInstance();
                if (mc != null && mc.getWindow() != null) {
                    w = mc.getWindow().getScreenWidth();
                    h = mc.getWindow().getScreenHeight();
                }
            } catch (Throwable ignored) {}
        }
        if (w < 640 || h < 360) {
            w = 1920;
            h = 1080;
        }
        // Ensure even dimensions for H.264 yuv420p compatibility
        w = (w / 2) * 2;
        h = (h / 2) * 2;
        int[] res = new int[]{w, h};
        cachedNativeRes = res;
        return res;
    }

    /** Recommends a crisp H.264 bitrate (Mbps) matched to pixel count for Minecraft + shaders. */
    public static int recommendedBitrateFor(int width, int height) {
        long px = (long) Math.max(1, width) * (long) Math.max(1, height);
        if (px <= 1920L * 1080L + 100_000L) return 45;
        if (px <= 2560L * 1440L + 200_000L) return 65;
        if (px <= 3440L * 1440L + 300_000L) return 75;
        return 90;
    }

    public static void onExportStart() {
        hasPrev = false;
        prevTick = -1.0;
        savedPrioritize = null;
        savedFadeOpt = null;
        savedFadeVal = null;

        ExportHelper.Config cfg = ExportHelper.loadConfig();
        activeAntiGap = cfg.anti_gap_cuts;
        activeCutWarmup = Math.max(0, Math.min(30, cfg.cut_warmup_frames));
        activeBaseDummy = Math.max(0, Math.min(12, cfg.export_dummy_frames));

        if (!activeAntiGap) return;

        try {
            Minecraft mc = Minecraft.getInstance();
            if (mc != null && mc.options != null) {
                savedPrioritize = mc.options.prioritizeChunkUpdates().get();
                if (savedPrioritize != PrioritizeChunkUpdates.NEARBY) {
                    mc.options.prioritizeChunkUpdates().set(PrioritizeChunkUpdates.NEARBY);
                }
                // MC 26.1+: disable chunk fade-in transition during export so newly loaded chunks appear solid immediately
                try {
                    Method mFade = mc.options.getClass().getMethod("chunkSectionFadeInTime");
                    Object opt = mFade.invoke(mc.options);
                    if (opt != null) {
                        Method mGet = opt.getClass().getMethod("get");
                        Method mSet = opt.getClass().getMethod("set", Object.class);
                        Object cur = mGet.invoke(opt);
                        if (cur instanceof Double d && d > 0.0) {
                            savedFadeOpt = opt;
                            savedFadeVal = d;
                            mSet.invoke(opt, 0.0d);
                        }
                    }
                } catch (Throwable ignored) {}
            }
        } catch (Throwable ignored) {}
    }

    public static void onExportEnd() {
        hasPrev = false;
        prevTick = -1.0;
        try {
            Minecraft mc = Minecraft.getInstance();
            if (mc != null && mc.options != null && savedPrioritize != null) {
                mc.options.prioritizeChunkUpdates().set(savedPrioritize);
            }
        } catch (Throwable ignored) {}
        savedPrioritize = null;
        if (savedFadeOpt != null && savedFadeVal != null) {
            try {
                Method mSet = savedFadeOpt.getClass().getMethod("set", Object.class);
                mSet.invoke(savedFadeOpt, savedFadeVal);
            } catch (Throwable ignored) {}
        }
        savedFadeOpt = null;
        savedFadeVal = null;
    }

    /**
     * Called right after Flashback applies keyframes for the current export frame and immediately
     * before Flashback reads {@code extraDummyFrames} to run warmup passes.
     */
    public static int computeDummyFramesForCurrentFrame(double tickDouble) {
        if (!activeAntiGap) {
            return activeBaseDummy;
        }
        boolean isCut = false;
        try {
            Minecraft mc = Minecraft.getInstance();
            Entity cam = (mc != null)
                    ? (mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player)
                    : null;
            if (cam != null) {
                Vec3 pos = cam.position();
                float yaw = cam.getYRot();
                float pitch = cam.getXRot();
                if (!hasPrev) {
                    hasPrev = true;
                    isCut = true;
                } else {
                    double dx = pos.x - prevX;
                    double dy = pos.y - prevY;
                    double dz = pos.z - prevZ;
                    double distSq = dx * dx + dy * dy + dz * dz;
                    float dyaw = Math.abs(wrapDegrees(yaw - prevYaw));
                    float dpitch = Math.abs(pitch - prevPitch);
                    double dtick = prevTick >= 0.0 ? Math.abs(tickDouble - prevTick) : 0.0;
                    if (distSq > 64.0 /* > 8 blocks */ || dyaw > 35.0f || dpitch > 30.0f || dtick > 25.0) {
                        isCut = true;
                    }
                }
                prevX = pos.x;
                prevY = pos.y;
                prevZ = pos.z;
                prevYaw = yaw;
                prevPitch = pitch;
            }
        } catch (Throwable ignored) {}
        prevTick = tickDouble;

        if (isCut && activeCutWarmup > 0) {
            return Math.max(activeBaseDummy, activeCutWarmup);
        }
        return activeBaseDummy;
    }

    private static float wrapDegrees(float deg) {
        float d = deg % 360.0f;
        if (d >= 180.0f) d -= 360.0f;
        if (d < -180.0f) d += 360.0f;
        return d;
    }
}
