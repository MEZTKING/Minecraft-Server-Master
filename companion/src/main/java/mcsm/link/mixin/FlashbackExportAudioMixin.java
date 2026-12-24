package mcsm.link.mixin;

import mcsm.link.McsmPanel;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Ensures Flashback music/audio timeline tracks are automatically re-enabled whenever the user
 * opens Flashback's native {@code File -> Export to video} dialog (unless they explicitly opted
 * out via {@code Auto-enable music timelines on export} in MCSM's Export tab).
 */
@Pseudo
@Mixin(targets = "com.moulberry.flashback.editor.ui.windows.StartExportWindow", remap = false)
public class FlashbackExportAudioMixin {

    @Inject(method = "open()V", at = @At("HEAD"), require = 0)
    private static void mcsm$autoEnableAudioOnExportDialog(CallbackInfo ci) {
        McsmPanel.onBeforeNativeExportDialog();
    }
}
