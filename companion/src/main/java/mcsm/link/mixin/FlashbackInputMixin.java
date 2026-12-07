package mcsm.link.mixin;

import mcsm.link.WorldCaptionManager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Prevents Flashback's viewport click handler from grabbing the mouse to rotate the camera (or opening
 * the entity popup) while MCSM's interactive Mouse Move Mode is active, so Left-Click cleanly drops the
 * caption in place and Right-Click cleanly cancels.
 */
@Pseudo
@Mixin(targets = "com.moulberry.flashback.editor.ui.ReplayUI", remap = false)
public class FlashbackInputMixin {
    @Inject(method = "handleBasicInputs()V", at = @At("HEAD"), cancellable = true, require = 0)
    private static void mcsm$blockCameraGrabDuringMouseMove(CallbackInfo ci) {
        if (WorldCaptionManager.isMouseMoveActive()) {
            ci.cancel();
        }
    }
}
