package mcsm.link.mixin;

import mcsm.link.McsmPanel;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Adds MCSM Cut / Trim / Split / Move / Volume / Fade / Duck controls directly inside
 * Flashback's native right-click popup on Audio Track waveform clips.
 * Marked {@code @Pseudo} with {@code require = 0} so it never breaks without Flashback.
 */
@Pseudo
@Mixin(targets = "com.moulberry.flashback.keyframe.impl.AudioKeyframe", remap = false)
public class FlashbackAudioPopupMixin {
    @Inject(method = "renderEditKeyframe(Ljava/util/function/Consumer;)V", at = @At("TAIL"), require = 0)
    private void mcsm$renderAudioPopupExtras(java.util.function.Consumer<?> updateKeyframe, CallbackInfo ci) {
        McsmPanel.renderAudioPopupExtrasSafely(this);
    }
}
