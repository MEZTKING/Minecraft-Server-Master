package mcsm.link.mixin;

import mcsm.link.McsmPanel;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.renderer.item.properties.select.LocalTime;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.item.ItemDisplayContext;
import net.minecraft.world.item.ItemStack;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Mirrors the MCSM Christmas Chests toggle for held/inventory chest item models (which check
 * {@code LocalTime} formatted as {@code MM-dd} for {@code 12-24}..{@code 12-26}).
 */
@Mixin(LocalTime.class)
public class LocalTimeChristmasMixin {

    @Inject(
            method = "get(Lnet/minecraft/world/item/ItemStack;Lnet/minecraft/client/multiplayer/ClientLevel;Lnet/minecraft/world/entity/LivingEntity;ILnet/minecraft/world/item/ItemDisplayContext;)Ljava/lang/String;",
            at = @At("RETURN"),
            cancellable = true,
            require = 0
    )
    private void mcsm$overrideChristmasItemDate(ItemStack stack, ClientLevel level, LivingEntity entity,
                                                int seed, ItemDisplayContext ctx,
                                                CallbackInfoReturnable<String> cir) {
        String res = cir.getReturnValue();
        if (res == null || res.length() != 5 || res.charAt(2) != '-') return;
        String mode = McsmPanel.christmasChestsMode();
        if ("off".equals(mode)) {
            if ("12-24".equals(res) || "12-25".equals(res) || "12-26".equals(res)) {
                cir.setReturnValue("06-15");
            }
        } else if ("on".equals(mode)) {
            if (Character.isDigit(res.charAt(0)) && Character.isDigit(res.charAt(1))
                    && Character.isDigit(res.charAt(3)) && Character.isDigit(res.charAt(4))) {
                cir.setReturnValue("12-25");
            }
        }
    }
}
