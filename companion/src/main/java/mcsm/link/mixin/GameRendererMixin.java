package mcsm.link.mixin;

import mcsm.link.McsmPanel;
import mcsm.link.WorldCaptionManager;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.renderer.GameRenderer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Syncs client-side in-world captions and non-UI replay services (1x music preview, Jukebox sync,
 * live chunk pre-warming) before every rendered world frame — including when Flashback's UI is
 * hidden in <b>F1 mode</b>. Works on MC 1.21.5–1.21.11 ({@code renderLevel}) and MC 26.1+ ({@code extract}).
 */
@Mixin(GameRenderer.class)
public class GameRendererMixin {
    @Inject(method = "renderLevel", at = @At("HEAD"), require = 0)
    private void mcsm$beforeRenderLevel(DeltaTracker deltaTracker, CallbackInfo ci) {
        McsmPanel.tickBackgroundServices();
        WorldCaptionManager.onRenderFrame();
    }

    @Inject(method = "extract", at = @At("HEAD"), require = 0)
    private void mcsm$beforeExtract(DeltaTracker deltaTracker, boolean renderLevel, CallbackInfo ci) {
        if (renderLevel) {
            McsmPanel.tickBackgroundServices();
            WorldCaptionManager.onRenderFrame();
        }
    }
}
