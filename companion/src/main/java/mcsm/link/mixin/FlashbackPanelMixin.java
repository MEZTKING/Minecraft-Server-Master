package mcsm.link.mixin;

import mcsm.link.McsmPanel;
import mcsm.link.PlayerPathOverlay;
import mcsm.link.TimelineMusicOverlay;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Fail-safe hook at the end of Flashback's ImGui windows pass.
 * Marked {@code @Pseudo} with {@code require = 0} so Minecraft starts cleanly even without Flashback.
 */
@Pseudo
@Mixin(targets = "com.moulberry.flashback.editor.ui.windows.WindowType", remap = false)
public class FlashbackPanelMixin {
    @Inject(method = "renderAll()V", at = @At("TAIL"), require = 0)
    private static void mcsm$renderPanel(CallbackInfo ci) {
        McsmPanel.renderSafely();
        PlayerPathOverlay.render();
        TimelineMusicOverlay.refreshSnapshot();
    }
}
