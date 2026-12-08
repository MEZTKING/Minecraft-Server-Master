package mcsm.link.mixin;

import mcsm.link.ReplayDetailsOverlay;
import net.minecraft.network.chat.Component;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Enriches Flashback's {@code SelectReplayScreen} rows and hover tooltips with live MCSM edit
 * details (status, keyframes, export range, song + exact part / continuation, and notes) without
 * modifying any replay file or name.
 */
@Pseudo
@Mixin(targets = "com.moulberry.flashback.screen.ReplaySummary", remap = false)
public class ReplaySummaryMixin {
    @Inject(method = "getInfo", at = @At("RETURN"), cancellable = true, remap = false, require = 0)
    private void mcsm$decorateInfo(CallbackInfoReturnable<Component> cir) {
        Component base = cir.getReturnValue();
        Component decorated = ReplayDetailsOverlay.decorateInfoLine(this, base);
        if (decorated != base) {
            cir.setReturnValue(decorated);
        }
    }

    @Inject(method = "getHoverInfo", at = @At("RETURN"), cancellable = true, remap = false, require = 0)
    private void mcsm$decorateHoverInfo(CallbackInfoReturnable<Component> cir) {
        Component base = cir.getReturnValue();
        Component decorated = ReplayDetailsOverlay.decorateHoverInfo(this, base);
        if (decorated != base) {
            cir.setReturnValue(decorated);
        }
    }
}
