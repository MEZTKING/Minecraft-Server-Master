package mcsm.link.mixin;

import mcsm.link.ReplaySoundSync;
import net.minecraft.client.sounds.SoundManager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyVariable;

/**
 * Forces {@code SoundManager.tick(boolean paused)} to see {@code paused = true} while Flashback is
 * paused and {@code Jukebox Sync} is active — matching vanilla Minecraft's Esc pause menu so
 * {@code SoundEngine.tickNonPaused()} never prunes paused jukebox discs or ambient sounds before
 * the user resumes playback.
 */
@Mixin(SoundManager.class)
public class SoundManagerTickMixin {
    @ModifyVariable(method = "tick(Z)V", at = @At("HEAD"), argsOnly = true, require = 0)
    private boolean mcsm$freezeSoundTickWhileReplayPaused(boolean paused) {
        return paused || ReplaySoundSync.isWorldSoundPaused();
    }
}
