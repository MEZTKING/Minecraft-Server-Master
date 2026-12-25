package mcsm.link.mixin;

import mcsm.link.McsmPanel;
import net.minecraft.client.renderer.blockentity.ChestRenderer;
import org.objectweb.asm.Opcodes;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Allows toggling Minecraft's Dec 24–26 Christmas present chest textures live inside Flashback
 * replays (Off / Auto / On) without changing the Windows system clock or restarting Minecraft.
 */
@Mixin(ChestRenderer.class)
public class ChestChristmasMixin {

    @Inject(method = "xmasTextures", at = @At("HEAD"), cancellable = true)
    private static void mcsm$overrideXmasTexturesStatic(CallbackInfoReturnable<Boolean> cir) {
        cir.setReturnValue(McsmPanel.effectiveChristmasChests());
    }

    @Redirect(
            method = {"render", "extractRenderState"},
            at = @At(
                    value = "FIELD",
                    target = "Lnet/minecraft/client/renderer/blockentity/ChestRenderer;xmasTextures:Z",
                    opcode = Opcodes.GETFIELD
            ),
            require = 0
    )
    private boolean mcsm$overrideXmasTexturesField(ChestRenderer<?> self) {
        return McsmPanel.effectiveChristmasChests();
    }
}
