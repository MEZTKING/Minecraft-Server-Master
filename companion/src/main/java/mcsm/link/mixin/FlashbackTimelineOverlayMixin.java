package mcsm.link.mixin;

import mcsm.link.TimelineMusicOverlay;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Coerce;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Draws MCSM's real 1.0x exported music span bar(s), drop marker, and live Minecraft Day badge
 * directly onto Flashback's native {@code TimelineWindow} draw list.
 */
@Pseudo
@Mixin(targets = "com.moulberry.flashback.editor.ui.windows.TimelineWindow", remap = false)
public class FlashbackTimelineOverlayMixin {

    @Inject(method = "renderExportBar", at = @At("TAIL"), require = 0)
    private static void mcsm$renderRealMusicOnTimeline(@Coerce Object drawList, CallbackInfo ci) {
        TimelineMusicOverlay.render(drawList);
    }
}
