package mcsm.link;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/**
 * Fast background decoder of player 3D trajectories directly from the open Flashback replay
 * {@code .zip} ({@code c0.flashback}, {@code c1.flashback}, ...).
 *
 * <p>Powers BOTH:
 * <ol>
 *   <li><b>Real-World 3D Player Path Tracing</b> ({@link PlayerPathOverlay}): knows every player's
 *       exact past AND <em>future</em> positions in real time across the entire replay!</li>
 *   <li><b>In-Game 1-Click Smart Area Timelapse</b>: instantly computes every active building window
 *       inside {@code (centerX, centerZ, radius)} and auto-cuts away breaks.</li>
 * </ol>
 */
public final class ReplayPathScanner {
    private static final int SAMPLE_STEP_TICKS = 5; // 4 Hz smooth trajectory (~1 MB RAM for 2-hour replay)

    public static final class PlayerTrack {
        public final String name;
        public final int[] ticks;
        public final float[] xs;
        public final float[] ys;
        public final float[] zs;

        PlayerTrack(String name, int[] ticks, float[] xs, float[] ys, float[] zs) {
            this.name = name;
            this.ticks = ticks;
            this.xs = xs;
            this.ys = ys;
            this.zs = zs;
        }

        public int size() { return ticks.length; }

        /** Binary-search first sample index with {@code ticks[i] >= targetTick}. */
        public int lowerBound(int targetTick) {
            int lo = 0, hi = ticks.length;
            while (lo < hi) {
                int mid = (lo + hi) >>> 1;
                if (ticks[mid] < targetTick) lo = mid + 1;
                else hi = mid;
            }
            return lo;
        }
    }

    private static final class TrackBuilder {
        final String name;
        int[] ticks = new int[256];
        float[] xs = new float[256];
        float[] ys = new float[256];
        float[] zs = new float[256];
        int len = 0;

        TrackBuilder(String name) { this.name = name; }

        void add(int tick, float x, float y, float z) {
            if (len > 0 && ticks[len - 1] == tick) {
                xs[len - 1] = x; ys[len - 1] = y; zs[len - 1] = z;
                return;
            }
            if (len >= ticks.length) {
                int nCap = ticks.length * 2;
                ticks = Arrays.copyOf(ticks, nCap);
                xs = Arrays.copyOf(xs, nCap);
                ys = Arrays.copyOf(ys, nCap);
                zs = Arrays.copyOf(zs, nCap);
            }
            ticks[len] = tick;
            xs[len] = x;
            ys[len] = y;
            zs[len] = z;
            len++;
        }

        PlayerTrack build() {
            return new PlayerTrack(name,
                    Arrays.copyOf(ticks, len),
                    Arrays.copyOf(xs, len),
                    Arrays.copyOf(ys, len),
                    Arrays.copyOf(zs, len));
        }
    }

    private static final ExecutorService WORKER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "mcsm-path-scanner");
        t.setDaemon(true);
        return t;
    });

    private static volatile String scannedUuid = "";
    private static volatile String scanningUuid = "";
    private static volatile String statusText = "";
    private static volatile List<PlayerTrack> tracks = Collections.emptyList();

    private ReplayPathScanner() {}

    public static List<PlayerTrack> getTracks() {
        return tracks;
    }

    public static String getStatusText() {
        return statusText;
    }

    public static boolean isReadyFor(String uuid) {
        return uuid != null && !uuid.isEmpty() && uuid.equals(scannedUuid) && !tracks.isEmpty();
    }

    public static boolean isScanning() {
        return !scanningUuid.isEmpty();
    }

    public static void clear() {
        scannedUuid = "";
        scanningUuid = "";
        statusText = "";
        tracks = Collections.emptyList();
    }

    /** Triggers an asynchronous scan of the currently open replay if not already cached. */
    public static void ensureScannedAsync(String uuid, String fileHint) {
        if (uuid == null || uuid.isEmpty()) return;
        if (uuid.equals(scannedUuid) || uuid.equals(scanningUuid)) return;
        scanningUuid = uuid;
        statusText = "Scanning player paths...";
        tracks = Collections.emptyList();

        WORKER.execute(() -> {
            try {
                Path zipPath = FlashbackBridge.findReplayZipForUuid(uuid, fileHint);
                if (zipPath == null || !Files.isRegularFile(zipPath)) {
                    statusText = "Replay .zip not found on disk";
                    return;
                }
                List<PlayerTrack> built = scanZip(zipPath, uuid);
                if (uuid.equals(scanningUuid)) {
                    tracks = built;
                    scannedUuid = uuid;
                    statusText = String.format(Locale.ROOT, "Ready: %d player(s) traced", built.size());
                }
            } catch (Throwable t) {
                statusText = "Path scan error: " + t.getClass().getSimpleName();
            } finally {
                if (uuid.equals(scanningUuid)) scanningUuid = "";
            }
        });
    }

    /** A contiguous time window where 2+ players are physically spawned within a given block radius. */
    public static final class ProximityWindow {
        public final int startTick;
        public final int endTick;
        public final List<String> players;
        public final double minDist;
        public final double cx, cy, cz;

        ProximityWindow(int startTick, int endTick, List<String> players, double minDist,
                        double cx, double cy, double cz) {
            this.startTick = startTick;
            this.endTick = endTick;
            this.players = players;
            this.minDist = minDist;
            this.cx = cx;
            this.cy = cy;
            this.cz = cz;
        }
    }

    /** Samples {@code tr} at {@code tick}, returning {@code [x, y, z]} if present within +/-2s, else {@code null}. */
    public static float[] sampleAt(PlayerTrack tr, int tick) {
        if (tr == null || tr.ticks.length == 0) return null;
        int idx = tr.lowerBound(tick);
        if (idx < tr.ticks.length && tr.ticks[idx] == tick) {
            return new float[]{tr.xs[idx], tr.ys[idx], tr.zs[idx]};
        }
        int prev = idx - 1;
        boolean hasPrev = prev >= 0 && (tick - tr.ticks[prev]) <= 40;
        boolean hasNext = idx < tr.ticks.length && (tr.ticks[idx] - tick) <= 40;
        if (hasPrev && hasNext) {
            int span = Math.max(1, tr.ticks[idx] - tr.ticks[prev]);
            float a = (tick - tr.ticks[prev]) / (float) span;
            return new float[]{
                    tr.xs[prev] + (tr.xs[idx] - tr.xs[prev]) * a,
                    tr.ys[prev] + (tr.ys[idx] - tr.ys[prev]) * a,
                    tr.zs[prev] + (tr.zs[idx] - tr.zs[prev]) * a
            };
        }
        if (hasPrev) return new float[]{tr.xs[prev], tr.ys[prev], tr.zs[prev]};
        if (hasNext) return new float[]{tr.xs[idx], tr.ys[idx], tr.zs[idx]};
        return null;
    }

    /**
     * Scans all decoded tracks across the open replay and returns every time span where at least
     * {@code minPlayers} players are physically spawned and within {@code radiusBlocks} of each other.
     */
    public static List<ProximityWindow> computeProximityWindows(double radiusBlocks, int minPlayers, double minDurSec) {
        List<PlayerTrack> list = tracks;
        if (list.size() < Math.max(2, minPlayers)) return Collections.emptyList();
        int minT = Integer.MAX_VALUE, maxT = Integer.MIN_VALUE;
        for (PlayerTrack tr : list) {
            if (tr.ticks.length == 0) continue;
            if (tr.ticks[0] < minT) minT = tr.ticks[0];
            if (tr.ticks[tr.ticks.length - 1] > maxT) maxT = tr.ticks[tr.ticks.length - 1];
        }
        if (minT >= maxT) return Collections.emptyList();

        double r2 = radiusBlocks * radiusBlocks;
        int step = 10; // 0.5s resolution
        int mergeGapTicks = 100; // merge brief <5s separations
        int minDurTicks = Math.max(10, (int) Math.round(minDurSec * 20.0));

        List<ProximityWindow> out = new ArrayList<>();
        int curStart = -1, curEnd = -1;
        java.util.LinkedHashSet<String> curNames = new java.util.LinkedHashSet<>();
        double curMinDist = Double.MAX_VALUE;
        double sumX = 0, sumY = 0, sumZ = 0;
        int sumN = 0;

        float[][] pos = new float[list.size()][];
        for (int t = minT; t <= maxT; t += step) {
            int presentCount = 0;
            for (int i = 0; i < list.size(); i++) {
                pos[i] = sampleAt(list.get(i), t);
                if (pos[i] != null) presentCount++;
            }
            if (presentCount < minPlayers) continue;

            // Find largest connected proximity cluster at tick t
            boolean[] vis = new boolean[list.size()];
            List<Integer> bestComp = null;
            double bestPairDist2 = Double.MAX_VALUE;
            for (int i = 0; i < list.size(); i++) {
                if (pos[i] == null || vis[i]) continue;
                List<Integer> comp = new ArrayList<>();
                java.util.ArrayDeque<Integer> q = new java.util.ArrayDeque<>();
                vis[i] = true;
                q.add(i);
                double compMinD2 = Double.MAX_VALUE;
                while (!q.isEmpty()) {
                    int u = q.poll();
                    comp.add(u);
                    for (int v = 0; v < list.size(); v++) {
                        if (pos[v] == null || u == v) continue;
                        double dx = pos[u][0] - pos[v][0];
                        double dy = pos[u][1] - pos[v][1];
                        double dz = pos[u][2] - pos[v][2];
                        double d2 = dx * dx + dy * dy + dz * dz;
                        if (d2 <= r2) {
                            if (d2 < compMinD2) compMinD2 = d2;
                            if (!vis[v]) {
                                vis[v] = true;
                                q.add(v);
                            }
                        }
                    }
                }
                if (comp.size() >= minPlayers && (bestComp == null || comp.size() > bestComp.size())) {
                    bestComp = comp;
                    bestPairDist2 = compMinD2;
                }
            }
            if (bestComp == null) continue;

            double cx = 0, cy = 0, cz = 0;
            for (int idx : bestComp) {
                cx += pos[idx][0]; cy += pos[idx][1]; cz += pos[idx][2];
            }
            cx /= bestComp.size(); cy /= bestComp.size(); cz /= bestComp.size();
            double pairDist = bestPairDist2 < Double.MAX_VALUE ? Math.sqrt(bestPairDist2) : 0.0;

            if (curStart < 0) {
                curStart = t;
                curEnd = t;
                curNames.clear();
                for (int idx : bestComp) curNames.add(list.get(idx).name);
                curMinDist = pairDist;
                sumX = cx; sumY = cy; sumZ = cz; sumN = 1;
            } else if (t <= curEnd + mergeGapTicks) {
                curEnd = t;
                for (int idx : bestComp) curNames.add(list.get(idx).name);
                if (pairDist < curMinDist) curMinDist = pairDist;
                sumX += cx; sumY += cy; sumZ += cz; sumN++;
            } else {
                if (curEnd - curStart >= minDurTicks) {
                    out.add(new ProximityWindow(curStart, curEnd, new ArrayList<>(curNames),
                            curMinDist, sumX / sumN, sumY / sumN, sumZ / sumN));
                }
                curStart = t;
                curEnd = t;
                curNames.clear();
                for (int idx : bestComp) curNames.add(list.get(idx).name);
                curMinDist = pairDist;
                sumX = cx; sumY = cy; sumZ = cz; sumN = 1;
            }
        }
        if (curStart >= 0 && curEnd - curStart >= minDurTicks) {
            out.add(new ProximityWindow(curStart, curEnd, new ArrayList<>(curNames),
                    curMinDist, sumX / sumN, sumY / sumN, sumZ / sumN));
        }
        return out;
    }

    /** Computes active {@code [startTick, endTick]} building windows inside {@code (cx, cz, radius)}. */
    public static List<int[]> computeAreaWindows(double cx, double cz, double radius,
                                                 String playerFilter, double minGapSec) {
        List<PlayerTrack> list = tracks;
        if (list.isEmpty()) return Collections.emptyList();
        double r2 = radius * radius;
        String pf = (playerFilter == null || playerFilter.isBlank() || "Any".equalsIgnoreCase(playerFilter))
                ? null : playerFilter.trim();

        // Collect all active ticks sorted
        List<Integer> hitTicks = new ArrayList<>();
        for (PlayerTrack tr : list) {
            if (pf != null && !tr.name.equalsIgnoreCase(pf)) continue;
            for (int i = 0; i < tr.ticks.length; i++) {
                double dx = tr.xs[i] - cx;
                double dz = tr.zs[i] - cz;
                if (dx * dx + dz * dz <= r2) {
                    hitTicks.add(tr.ticks[i]);
                }
            }
        }
        if (hitTicks.isEmpty()) return Collections.emptyList();
        Collections.sort(hitTicks);

        int padTicks = 40; // +/- 2.0s padding
        int gapTicks = Math.max(20, (int) Math.round(minGapSec * 20.0));
        int totalTicks = Math.max(1, FlashbackBridge.totalTicks());
        List<int[]> merged = new ArrayList<>();
        int curA = Math.max(0, hitTicks.get(0) - padTicks);
        int curB = Math.min(totalTicks, hitTicks.get(0) + padTicks);
        for (int i = 1; i < hitTicks.size(); i++) {
            int t = hitTicks.get(i);
            int a = Math.max(0, t - padTicks);
            int b = Math.min(totalTicks, t + padTicks);
            if (a <= curB + gapTicks) {
                curB = Math.max(curB, b);
            } else {
                if (curB - curA >= 30) merged.add(new int[]{curA, curB});
                curA = a;
                curB = b;
            }
        }
        if (curB - curA >= 30) merged.add(new int[]{curA, curB});
        return merged;
    }

    private static List<PlayerTrack> scanZip(Path zipPath, String expectedUuid) throws Exception {
        Map<String, String> uuidToName = new HashMap<>();
        Map<Integer, String> eidToName = new HashMap<>();
        Map<String, float[]> curPos = new LinkedHashMap<>();
        Map<String, TrackBuilder> builders = new LinkedHashMap<>();
        String localName = "LocalPlayer";
        float[] localInit = null;

        try (ZipFile zf = new ZipFile(zipPath.toFile())) {
            List<String> chunkNames = new ArrayList<>();
            ZipEntry metaEntry = zf.getEntry("metadata.json");
            if (metaEntry != null) {
                String metaStr = new String(zf.getInputStream(metaEntry).readAllBytes(), StandardCharsets.UTF_8);
                JsonObject meta = JsonParser.parseString(metaStr).getAsJsonObject();
                if (meta.has("mcsm_source_player") && !meta.get("mcsm_source_player").isJsonNull()) {
                    String sp = meta.get("mcsm_source_player").getAsString().trim();
                    if (!sp.isEmpty()) localName = sp;
                }
                if (meta.has("chunks") && meta.get("chunks").isJsonObject()) {
                    for (Map.Entry<String, JsonElement> e : meta.getAsJsonObject("chunks").entrySet()) {
                        chunkNames.add(e.getKey());
                    }
                }
            }
            if (chunkNames.isEmpty()) {
                var en = zf.entries();
                while (en.hasMoreElements()) {
                    String nm = en.nextElement().getName();
                    if (nm.matches("c\\d+\\.flashback")) chunkNames.add(nm);
                }
                chunkNames.sort(Comparator.comparingInt(s -> Integer.parseInt(s.substring(1, s.indexOf('.')))));
            }

            int tick = 0;
            int nextSampleTick = 0;
            int totalChunks = Math.max(1, chunkNames.size());

            for (int ci = 0; ci < chunkNames.size(); ci++) {
                if (!expectedUuid.equals(scanningUuid)) return Collections.emptyList();
                statusText = String.format(Locale.ROOT, "Scanning paths: chunk %d/%d...", ci + 1, totalChunks);
                ZipEntry ce = zf.getEntry(chunkNames.get(ci));
                if (ce == null) continue;
                byte[] raw = zf.getInputStream(ce).readAllBytes();
                int n = raw.length;
                if (n < 12) continue;

                int[] p = {4}; // skip 4-byte magic
                int nAct = readVarInt(raw, p);
                String[] pal = new String[Math.max(0, nAct)];
                int actNext = -1, actMove = -1, actGame = -1, actLocal = -1;
                for (int i = 0; i < nAct; i++) {
                    int slen = readVarInt(raw, p);
                    if (slen < 0 || p[0] + slen > n) break;
                    String s = new String(raw, p[0], slen, StandardCharsets.UTF_8);
                    p[0] += slen;
                    pal[i] = s;
                    if ("flashback:action/next_tick".equals(s)) actNext = i;
                    else if ("flashback:action/move_entities".equals(s)) actMove = i;
                    else if ("flashback:action/game_packet".equals(s)) actGame = i;
                    else if ("flashback:action/create_local_player".equals(s)) actLocal = i;
                }
                if (p[0] + 4 > n) continue;
                int snapLen = readIntBE(raw, p[0]);
                p[0] += 4;
                int snapEnd = Math.min(n, p[0] + Math.max(0, snapLen));

                // Scan snapshot (tick doesn't advance) then stream (tick advances on next_tick)
                int[][] regions = {{p[0], snapEnd, 1}, {snapEnd, n, 0}};
                for (int[] reg : regions) {
                    int pos = reg[0];
                    int end = reg[1];
                    boolean isSnap = reg[2] == 1;
                    int[] rp = {pos};
                    while (rp[0] + 5 <= end) {
                        int aid = readVarInt(raw, rp);
                        if (rp[0] + 4 > end) break;
                        int alen = readIntBE(raw, rp[0]);
                        rp[0] += 4;
                        int aStart = rp[0];
                        int aEnd = aStart + Math.max(0, alen);
                        if (aEnd > end) break;

                        if (aid == actNext && !isSnap) {
                            tick++;
                            if (tick >= nextSampleTick) {
                                for (Map.Entry<String, float[]> e : curPos.entrySet()) {
                                    float[] xyz = e.getValue();
                                    builders.computeIfAbsent(e.getKey(), TrackBuilder::new)
                                            .add(tick, xyz[0], xyz[1], xyz[2]);
                                }
                                nextSampleTick = tick + SAMPLE_STEP_TICKS;
                            }
                        } else if (aid == actLocal && alen >= 40) {
                            String uHex = hex16(raw, aStart);
                            float x = (float) readDoubleBE(raw, aStart + 16);
                            float y = (float) readDoubleBE(raw, aStart + 24);
                            float z = (float) readDoubleBE(raw, aStart + 32);
                            localInit = new float[]{x, y, z};
                            String nm = uuidToName.getOrDefault(uHex, localName);
                            localName = nm;
                            curPos.put(nm, new float[]{x, y, z});
                        } else if (aid == actMove) {
                            int[] mp = {aStart};
                            try {
                                int lvlCnt = readVarInt(raw, mp);
                                for (int l = 0; l < lvlCnt && mp[0] < aEnd; l++) {
                                    int lLen = readVarInt(raw, mp);
                                    mp[0] += Math.max(0, lLen);
                                    int eCnt = readVarInt(raw, mp);
                                    for (int e = 0; e < eCnt && mp[0] + 37 <= aEnd; e++) {
                                        int eid = readVarInt(raw, mp);
                                        if (mp[0] + 37 > aEnd) break;
                                        float x = (float) readDoubleBE(raw, mp[0]);
                                        float y = (float) readDoubleBE(raw, mp[0] + 8);
                                        float z = (float) readDoubleBE(raw, mp[0] + 16);
                                        mp[0] += 37; // 3*8 (xyz) + 3*4 (yaw/pitch/headYaw) + 1 (onGround)
                                        String nm = eidToName.get(eid);
                                        if (nm == null && localInit != null
                                                && Math.abs(x - localInit[0]) < 1.5f
                                                && Math.abs(z - localInit[2]) < 1.5f) {
                                            nm = localName;
                                            eidToName.put(eid, nm);
                                            localInit = null;
                                        }
                                        if (nm != null) {
                                            curPos.put(nm, new float[]{x, y, z});
                                        }
                                    }
                                }
                            } catch (Throwable ignored) {}
                        } else if (aid == actGame && alen >= 2) {
                            int[] gp = {aStart};
                            try {
                                int pid = readVarInt(raw, gp);
                                if (pid == 0x01 && gp[0] + 44 <= aEnd) { // AddEntity
                                    int eid = readVarInt(raw, gp);
                                    if (gp[0] + 16 <= aEnd) {
                                        String uHex = hex16(raw, gp[0]);
                                        gp[0] += 16;
                                        int etype = readVarInt(raw, gp);
                                        if (gp[0] + 24 <= aEnd) {
                                            float x = (float) readDoubleBE(raw, gp[0]);
                                            float y = (float) readDoubleBE(raw, gp[0] + 8);
                                            float z = (float) readDoubleBE(raw, gp[0] + 16);
                                            String nm = uuidToName.get(uHex);
                                            if (nm != null) {
                                                eidToName.put(eid, nm);
                                                curPos.put(nm, new float[]{x, y, z});
                                            } else if (etype == 148 || etype == 149 || etype == 150 || etype == 151 || etype == 152) {
                                                String fbNm = eidToName.getOrDefault(eid, "Player_" + eid);
                                                eidToName.put(eid, fbNm);
                                                curPos.put(fbNm, new float[]{x, y, z});
                                            }
                                        }
                                    }
                                } else if ((pid == 0x3E || pid == 0x3F || pid == 0x40 || pid == 0x44) && gp[0] + 20 <= aEnd) {
                                    int mask = raw[gp[0]++] & 0xFF;
                                    if ((mask & 0x01) != 0) {
                                        int pcnt = readVarInt(raw, gp);
                                        if (pcnt >= 1 && pcnt <= 64 && gp[0] + 17 <= aEnd) {
                                            String uHex = hex16(raw, gp[0]);
                                            gp[0] += 16;
                                            int nl = readVarInt(raw, gp);
                                            if (nl >= 1 && nl <= 32 && gp[0] + nl <= aEnd) {
                                                String nm = new String(raw, gp[0], nl, StandardCharsets.UTF_8);
                                                if (isAsciiPlayerName(nm)) {
                                                    uuidToName.put(uHex, nm);
                                                }
                                            }
                                        }
                                    }
                                }
                            } catch (Throwable ignored) {}
                        }
                        rp[0] = aEnd;
                    }
                }
            }
        }

        List<PlayerTrack> result = new ArrayList<>();
        for (TrackBuilder tb : builders.values()) {
            if (tb.len >= 2) result.add(tb.build());
        }
        result.sort(Comparator.comparing(t -> t.name.toLowerCase(Locale.ROOT)));
        return result;
    }

    private static boolean isAsciiPlayerName(String s) {
        if (s == null || s.isEmpty()) return false;
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c < 33 || c > 126) return false;
        }
        return true;
    }

    private static int readVarInt(byte[] b, int[] pos) {
        int val = 0, shift = 0;
        while (pos[0] < b.length) {
            int cur = b[pos[0]++] & 0xFF;
            val |= (cur & 0x7F) << shift;
            if ((cur & 0x80) == 0) return val;
            shift += 7;
            if (shift > 35) return 0;
        }
        return val;
    }

    private static int readIntBE(byte[] b, int o) {
        return ((b[o] & 0xFF) << 24) | ((b[o + 1] & 0xFF) << 16) | ((b[o + 2] & 0xFF) << 8) | (b[o + 3] & 0xFF);
    }

    private static double readDoubleBE(byte[] b, int o) {
        long bits = ((long) (b[o] & 0xFF) << 56)
                | ((long) (b[o + 1] & 0xFF) << 48)
                | ((long) (b[o + 2] & 0xFF) << 40)
                | ((long) (b[o + 3] & 0xFF) << 32)
                | ((long) (b[o + 4] & 0xFF) << 24)
                | ((long) (b[o + 5] & 0xFF) << 16)
                | ((long) (b[o + 6] & 0xFF) << 8)
                | ((long) (b[o + 7] & 0xFF));
        return Double.longBitsToDouble(bits);
    }

    private static String hex16(byte[] b, int o) {
        char[] hex = "0123456789abcdef".toCharArray();
        char[] out = new char[32];
        for (int i = 0; i < 16; i++) {
            int v = b[o + i] & 0xFF;
            out[i * 2] = hex[v >>> 4];
            out[i * 2 + 1] = hex[v & 0x0F];
        }
        return new String(out);
    }
}
