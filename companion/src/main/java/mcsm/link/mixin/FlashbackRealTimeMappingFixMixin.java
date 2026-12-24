package mcsm.link.mixin;

import mcsm.link.FlashbackBridge;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Fixes a bug in Flashback's {@code EditorState.calculateRealtimeMappings()} where normal-speed
 * gaps between two {@code TIMELAPSE} tracks never reset the speed factor back to {@code 1.0f}.
 *
 * <p>Without this fix, whenever you have two timelapses with normal 1x footage in between,
 * Flashback's {@code RealTimeMapping} stays stuck at Timelapse #1's speed across the entire
 * normal section until Timelapse #2 begins — breaking 1x music preview, export audio sync,
 * camera real-time interpolation, and video length calculation unless you manually create a fake
 * 1x timelapse filling the gap.
 *
 * <p>Also performs multi-pass convergence when smooth {@code SPEED} ramps (Soft Start / Soft End)
 * are present so {@code RealTimeMapping} matches {@code ExportJob} timing to sub-millisecond accuracy.
 */
@Pseudo
@Mixin(targets = "com.moulberry.flashback.state.EditorState", remap = false)
public class FlashbackRealTimeMappingFixMixin {

    @Inject(method = "calculateRealtimeMappings()V", at = @At("HEAD"), cancellable = true, require = 0)
    private void mcsm$fixRealtimeMappingGaps(CallbackInfo ci) {
        if (FlashbackBridge.calculateRealtimeMappingsFixed(this)) {
            ci.cancel();
        }
    }
}
