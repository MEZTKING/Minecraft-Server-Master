package mcsm.link.mixin;

import mcsm.link.NowPlayingOverlay;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.gui.Gui;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Coerce;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Draws the optional MCSM "Now Playing" side overlay during both live Flashback preview
 * and Flashback video export on MC 1.21.5–1.21.11 ({@code Gui.render}) and MC 26.1+
 * ({@code Gui.extractRenderState}).
 */
@Mixin(Gui.class)
public class GuiHudMixin {
    @Inject(method = "render", at = @At("TAIL"), require = 0)
    private void mcsm$renderNowPlayingLegacy(@Coerce Object guiGraphics, DeltaTracker deltaTracker, CallbackInfo ci) {
        NowPlayingOverlay.render(guiGraphics);
    }

    @Inject(method = "extractRenderState", at = @At("TAIL"), require = 0)
    private void mcsm$renderNowPlayingModern(@Coerce Object guiGraphics, DeltaTracker deltaTracker, CallbackInfo ci) {
        NowPlayingOverlay.render(guiGraphics);
    }
}
