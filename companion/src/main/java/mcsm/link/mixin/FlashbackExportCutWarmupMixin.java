package mcsm.link.mixin;

import mcsm.link.ExportCutWarmup;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Automates gap-free chunk rendering on camera cuts / teleport jumps / timelapse leaps inside
 * Flashback's {@code ExportJob.doExport(...)} without slowing down smooth frames.
 */
@Pseudo
@Mixin(targets = "com.moulberry.flashback.exporting.ExportJob", remap = false)
public class FlashbackExportCutWarmupMixin {

    @Shadow(remap = false)
    private int extraDummyFrames;

    @Shadow(remap = false)
    private double currentTickDouble;

    @Inject(method = "doExport", at = @At("HEAD"), require = 0)
    private void mcsm$onExportStart(CallbackInfo ci) {
        ExportCutWarmup.onExportStart();
    }

    @Inject(
            method = "doExport",
            at = @At(
                    value = "INVOKE",
                    target = "Lcom/moulberry/flashback/state/EditorState;applyKeyframes(Lcom/moulberry/flashback/keyframe/handler/KeyframeHandler;F)V",
                    shift = At.Shift.AFTER
            ),
            require = 0
    )
    private void mcsm$warmupOnCameraCut(CallbackInfo ci) {
        this.extraDummyFrames = ExportCutWarmup.computeDummyFramesForCurrentFrame(this.currentTickDouble);
    }

    @Inject(method = "doExport", at = @At("RETURN"), require = 0)
    private void mcsm$onExportEnd(CallbackInfo ci) {
        ExportCutWarmup.onExportEnd();
    }
}
