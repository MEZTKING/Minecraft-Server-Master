package mcsm.link.mixin;

import mcsm.link.ReplayDetailsOverlay;
import net.minecraft.client.gui.screens.Screen;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Coerce;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Draws the right-side MCSM Edit Details card on Flashback's {@code SelectReplayScreen} across
 * MC 1.21.5–1.21.11 ({@code Screen.render}) and MC 26.1+ ({@code Screen.extractRenderState}).
 */
@Mixin(Screen.class)
public class SelectReplayScreenMixin {
    @Inject(method = "render", at = @At("TAIL"), require = 0)
    private void mcsm$renderSelectReplayLegacy(@Coerce Object guiGraphics, int mouseX, int mouseY, float partialTick, CallbackInfo ci) {
        ReplayDetailsOverlay.renderSelectReplayCard(this, guiGraphics);
    }

    @Inject(method = "extractRenderState", at = @At("TAIL"), require = 0)
    private void mcsm$renderSelectReplayModern(@Coerce Object guiGraphics, int mouseX, int mouseY, float partialTick, CallbackInfo ci) {
        ReplayDetailsOverlay.renderSelectReplayCard(this, guiGraphics);
    }
}
