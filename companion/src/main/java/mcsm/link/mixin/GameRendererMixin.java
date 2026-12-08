package mcsm.link.mixin;

import mcsm.link.WorldCaptionManager;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.renderer.GameRenderer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Syncs client-side in-world captions before every rendered world frame.
 * Runs during both live Flashback editing and Flashback video export on
 * MC 1.21.5–1.21.11 ({@code renderLevel}) and MC 26.1+ ({@code extract}).
 */
@Mixin(GameRenderer.class)
public class GameRendererMixin {
    @Inject(method = "renderLevel", at = @At("HEAD"), require = 0)
    private void mcsm$beforeRenderLevel(DeltaTracker deltaTracker, CallbackInfo ci) {
        WorldCaptionManager.onRenderFrame();
    }

    @Inject(method = "extract", at = @At("HEAD"), require = 0)
    private void mcsm$beforeExtract(DeltaTracker deltaTracker, boolean renderLevel, CallbackInfo ci) {
        if (renderLevel) {
            WorldCaptionManager.onRenderFrame();
        }
    }
}
