package mcsm.link.mixin;

import mcsm.link.McsmPanel;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Adds an "MCSM" menu to Flashback's top menu bar.
 * Fail-safe ({@code @Pseudo}, {@code require = 0}).
 */
@Pseudo
@Mixin(targets = "com.moulberry.flashback.editor.ui.windows.MainMenuBar", remap = false)
public class FlashbackMenuMixin {
    @Inject(method = "renderInner()V", at = @At("TAIL"), require = 0)
    private static void mcsm$renderMenu(CallbackInfo ci) {
        McsmPanel.renderMenuSafely();
    }
}
