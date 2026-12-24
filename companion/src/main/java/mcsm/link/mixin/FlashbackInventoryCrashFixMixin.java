package mcsm.link.mixin;

import net.minecraft.network.protocol.game.ClientboundContainerSetSlotPacket;
import net.minecraft.network.protocol.game.ClientboundSetPlayerInventoryPacket;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Fixes an ArrayIndexOutOfBoundsException crash inside Flashback's ReplayGamePacketHandler when
 * spectating a recorded player in first-person:
 * <ul>
 *   <li>{@code handleSetPlayerInventory} checks {@code slot < 0 || slot > 9} instead of {@code slot >= 9},
 *       allowing {@code slot == 9} to index {@code ReplayPlayer.lastFirstPersonHotbarItems[9]} (length 9).</li>
 *   <li>{@code handleContainerSetSlot} indexes {@code lastFirstPersonHotbarItems[slot]} for
 *       {@code containerId == 0} without checking {@code slot >= 9}.</li>
 * </ul>
 * Marked {@code @Pseudo} with {@code require = 0} so Minecraft starts cleanly with or without Flashback.
 */
@Pseudo
@Mixin(targets = "com.moulberry.flashback.playback.ReplayGamePacketHandler", remap = false)
public class FlashbackInventoryCrashFixMixin {

    // MC 1.21.5 / 1.21.10 / 1.21.11 (Intermediary-mapped Flashback 0.39.x)
    @Inject(method = "method_61188(Lnet/minecraft/class_9835;)V", at = @At("HEAD"), cancellable = true, require = 0)
    private void mcsm$guardSetPlayerInventoryIntermediary(ClientboundSetPlayerInventoryPacket pkt, CallbackInfo ci) {
        if (pkt != null && pkt.slot() == 9) {
            ci.cancel();
        }
    }

    // MC 26.1+ (unobfuscated Flashback 0.40+ / 0.43+)
    @Inject(method = "handleSetPlayerInventory(Lnet/minecraft/network/protocol/game/ClientboundSetPlayerInventoryPacket;)V", at = @At("HEAD"), cancellable = true, require = 0)
    private void mcsm$guardSetPlayerInventoryOfficial(ClientboundSetPlayerInventoryPacket pkt, CallbackInfo ci) {
        if (pkt != null && pkt.slot() == 9) {
            ci.cancel();
        }
    }

    // MC 1.21.5 / 1.21.10 / 1.21.11 (Intermediary-mapped Flashback 0.39.x)
    @Inject(method = "method_11109(Lnet/minecraft/class_2653;)V", at = @At("HEAD"), cancellable = true, require = 0)
    private void mcsm$guardContainerSetSlotIntermediary(ClientboundContainerSetSlotPacket pkt, CallbackInfo ci) {
        if (pkt != null && pkt.getContainerId() == 0 && (pkt.getSlot() < 0 || pkt.getSlot() >= 9)) {
            ci.cancel();
        }
    }

    // MC 26.1+ (unobfuscated Flashback 0.40+ / 0.43+)
    @Inject(method = "handleContainerSetSlot(Lnet/minecraft/network/protocol/game/ClientboundContainerSetSlotPacket;)V", at = @At("HEAD"), cancellable = true, require = 0)
    private void mcsm$guardContainerSetSlotOfficial(ClientboundContainerSetSlotPacket pkt, CallbackInfo ci) {
        if (pkt != null && pkt.getContainerId() == 0 && (pkt.getSlot() < 0 || pkt.getSlot() >= 9)) {
            ci.cancel();
        }
    }
}
