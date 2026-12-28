package mcsm.link.mixin;

import it.unimi.dsi.fastutil.longs.Long2ObjectMap;
import it.unimi.dsi.fastutil.objects.ObjectSet;
import net.minecraft.core.SectionPos;
import net.minecraft.server.level.DistanceManager;
import net.minecraft.server.level.ServerPlayer;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Prevents a Flashback ReplayServer crash in {@code DistanceManager.removePlayer} when a
 * {@code FlashbackFakePlayer} is discarded at snapshot transitions ({@code handleLogin}) or
 * mid-replay player respawns ({@code spawnPlayer}): Vanilla assumes
 * {@code playersPerChunk.get(chunkPosLong)} is always non-null and immediately calls
 * {@code .remove(player)}, throwing {@code NullPointerException} when Flashback never
 * registered or moved the fake player in {@code DistanceManager}.
 */
@Mixin(DistanceManager.class)
public class DistanceManagerCrashFixMixin {

    @Shadow @Final
    private Long2ObjectMap<ObjectSet<ServerPlayer>> playersPerChunk;

    @Inject(method = "removePlayer", at = @At("HEAD"), cancellable = true, require = 0)
    private void mcsm$guardNullPlayersPerChunk(SectionPos sectionPos, ServerPlayer player, CallbackInfo ci) {
        if (sectionPos == null || this.playersPerChunk == null) {
            ci.cancel();
            return;
        }
        long key = ((long) sectionPos.x() & 0xFFFFFFFFL) | (((long) sectionPos.z() & 0xFFFFFFFFL) << 32);
        ObjectSet<ServerPlayer> set = this.playersPerChunk.get(key);
        if (set == null) {
            ci.cancel();
        }
    }
}
