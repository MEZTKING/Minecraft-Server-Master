# Viewer parity log

The round-by-round notes of making the history viewer match the game and Flashback (moved here from
`PROJECT_STATUS.md` section 0zh, unchanged, to keep that file short). Add new rounds above the newest
("**Round N ..." paragraphs, newest first).

**Owner, 2026-11-30 (4):** "fade the ui completely if not touching it for a while when playing": the panels go
from see-through (35%) to gone after 3 s with no mouse, key, wheel or touch while it plays, back at once on any.
"cant hear creeper sounds": creepers have no calls of their own in the game; their sound is the hiss as they start to
swell (Creeper.tick: entity.creeper.primed, 1, pitch 0.5: random/fuse), now from the recorded swelling ("cs").
Checked: the fade (35%, then 0 after 3 s, back on a move, normal paused); the hiss loaded and played at 1x.

**Owner's report, 2026-11-30 (3):** "player is still shown after death". After the death's tilt (1 s) the figure
stood again where they died until they moved. Now (LivingEntity.tickDeath) the body is gone after 20 ticks, with 20
poofs, and their name too, until they're seen somewhere else (respawned: over 1.5 blocks from where they died).
Not seen here (the recordings' detail for that day was being read again).

**Owner, 2026-12-07 (6):** "why is it so white sometimes" (a washed-out first-person Spectate screenshot, cherry
grove, day). Found: `fpCamera`'s water, lava, powder snow (0.623, 0.734, 0.785, 0 to 2 blocks), blindness and
darkness fogs write into the scene's own fog and nothing put it back when they ended; it stayed until `applySky`
next ran. Now `FPFX.fogged` notes a special fog and the sky's own is made again as soon as none applies (and when
first person ends). Not reproduced here (no recording of that day on this PC); checked otherwise: Fancy with either
tone in daylight is not washed out (mean brightness 89-119, saturation 0.38-0.42), the lightning flash is at most
0.18 and only while a bolt shows, the vignette darkens (inverted, multiplied).

**Owner, 2026-12-07 (5):** Fable's seventh audit (f833d83 correct; the GUI, the CLI, the exports, map3d.js,
live.html); fixed:
1. `gui._poll`: an exception in a job's callback skipped the re-arm, so no log, progress or "done" was handled again
   (the app stayed busy): the re-arm in `finally`, the callback's error logged.
2. A time zone like "-05:00" passed as two arguments made argparse exit, and Tk ended the app: `--tz=VALUE` from the
   GUI, and `--tz` accepts a negative value in the CLI too.
3. Loading another server closed the extraction the running history viewer reads from: the viewer is stopped first.
4. map3d.js `loadBlocks` read the 20-byte face records as 14 bytes, so most "covered" chunks were wrong and the
   smooth ground had square holes (timelapse view, video editor): read at 20 bytes.
5. A failed or cancelled Flashback copy left its .zip.part (GBs); `put_back` too: removed on failure. A damaged
   recording no longer stops a highlights export.
6. `world-text -o` replaced any existing file: only its own text copies. The "never overwrite the original" checks
   compared paths by spelling: by `samefile` / case-folded real paths (`flashback._same_file`).
7. The HUD's redraw key lacked the game mode and the mount (round 6's change didn't show until something else
   changed): added.
8. The recording's version string went into a folder name unchecked: made safe.
9. Round 6's bad parts were kept for the session even for passing errors (a locked file): tried again after 5 minutes.
10. A Ledger log being written was reopened on every change, leaking connections: at most once a minute, the old
    connections closed (`Ledger.close`).
11. Animated block atlases stayed in the animation list after their world was cleared: let go.
12. The Flashback registry written by several threads through one part file: `safeio.write_new`.

**Owner, 2026-12-07 (4):** Fable's sixth audit (42c4003; the Ledger, search, maps, heads, effects, the jar
readers); fixed:
1. `recording_state` and `world_at` didn't use round 5's bad-part memo (a bad part failed every moment piece at that
   time, re-read each time): one `moment._part` for all three readers; a failing recording skipped in `world_at`.
2. zlib errors still escaped in the search index, map updates and skins scans: caught (map updates keep what was
   read before the damage).
3. Effects and mob animations were read from the jar with the newest file date (an older game installed later would
   win, giving none): the newest readable game's (`history._game_jar`, as the mob models).
4. The search index's shared part file: each writer's own.
5. A Ledger that failed to open was never tried again, and a replaced file kept its old ids: keyed by size and time,
   a failure retried after 5 minutes, any error caught.
6. The GET catch-all could write a 500 into an answer already begun: only the connection closed then; a short file
   read closes it too.
7. The HUD: no experience bar or level in creative or spectator, no hotbar in spectator.
8. The mob model reader: an unknown instruction in a newer game keeps what was built; read once (locked); written
   safely.
9. The map palette's "no readable game" remembered 5 minutes (it opened every jar on every map request).
10. One writer for cache files (`mcsm/safeio.write_new`: a part file per thread) for map pictures, mob textures, the
    font and the models.
Not changed: Ledger queries over the whole time range for `momentchanges` (no database here to time; a time index
check is in the backlog).

**Owner, 2026-12-07 (3):** Fable's fifth audit (95f91c4's wrap and checks confirmed; players, mobs, HUD, skins,
routes); fixed:
1. A refused POST (403) or a bad one (400) left its body unread on the kept-alive connection, so a body crafted as
   a request ran as one with headers of its choosing: those answers close the connection (checked with a raw socket:
   one 403, nothing more).
2. Round 4's empty stand-in for a bad part, kept in `_PARTS`, made `recording_state` fail ("proto") for that
   recording's moment pieces: bad parts kept apart (`_BAD_PARTS`), a passing error tried again.
3. Any error in a GET route dropped the connection: answered with a 500.
4. Skins: two requests for one skin raced on the same part file (Windows: 16 of 20 failed): each its own part file;
   a cut connection caught; a failed texture not waited on again for 5 minutes (checked: 0 of 80 failed).
5. `scoreboardAt` replayed all scoreboard events for every name plate every frame: once per moment and player.
6. `setFigure` kept the old spectator state (a spectator's whole body showing after their skin came) and never freed
   the old figure: reset and freed.
7. The HUD drew hearts, food, armour, air and experience in creative and spectator: not (Gui).
8. Counted NBT loops over fixed-size types could spin on a damaged count: past the end is an error.
9. A corrupt exact cache (zlib) is worked out again instead of skipped forever.
10. Smaller: an evicted mob's name label removed; one damaged recording no longer empties the change list (the
    others' and the Ledger's kept); the same warning once.

**Owner, 2026-12-07 (2):** (keep auditing) Fable's fourth audit (062c6f0, the local server's security, decoder
robustness); fixed:
1. Regression from 2026-12-06 (ebcfba7): the damage_event branch assigned the damage-type registry to `types`, the
   decoder's entity-type table, so every entity added after the first hit was typed from damage types (dropped or
   mis-typed). Renamed `dmg_types`; `EXACT_SUFFIX` `.exact56`. Checked on the 2026-11-20 recording: 7 mobs had been
   "minecraft:fall", "stalagmite", "falling_anvil"...; now 10 pigs (was 4) and 6 cows (was 4).
2. The local server answered any Host (DNS rebinding) and blind cross-site GETs: only 127.0.0.1 / localhost / [::1] on
   its own port, not `Sec-Fetch-Site: cross-site` (`live._local_ok`, GET and POST); POST lengths below 0 or over the
   limit refused (413) and the connection closed.
3. A damaged recording (zlib.error, EOFError...) killed the background reading thread: any error is that
   recording's warning; parts and caches with those errors read as nothing.
4. Each game packet in `decode_entities` parsed in its own try: one unreadable packet is skipped, not the recording.
5. Negative NBT array or list lengths looped forever (`terrain._skip`): ValueError; text components bounded.
6. Carried rows (round 3) brought back mobs gone (died, despawned, picked up) just before the window: not carried.
7. `/api/momentchanges` answers whatever fails; a damaged part is remembered as empty.
8. A recording that failed to read is retried after 10 minutes (not only when its file changes) and noted in the
   warnings.
9. Moment pieces used again are touched, so the cache trim keeps them.
Not changed: a door placed where the recording saw no earlier edit (the common case) still sounds used (the
backup's block there isn't looked up yet).

**Owner, 2026-12-07:** "retry" (audit round 3 fixes). Fable's third audit (8cbe195 correct; Relive and exact
playback, terrain building, live chunks); fixed:
1. Still players and mobs write a row only every 15 s but the window starts 10 s back: `exact()` carries each one's
   last row from up to 16 s before (checked on the 2026-10-24 recording: both players and 92 of 225 mobs carried).
2. Live chunks no longer in the change list (another dimension, a seek, aged out) were never let go: dropped.
3. Changes fetched from the pieces' own moment (the 2-minute mark), not only 10 s back, so fresh blocks don't vanish
   on a window reload.
4. `moment.edits_between` read through `recording_state`, which forgets edits before a respawn: each part's own
   edits now.
5. Events at different places in one tick (a 2 x 2 piston door, dispensers, chests) overwrote each other: kept 1 ms
   apart (`SPREAD_KINDS`).
6. A moment job or a recording read failing on an unexpected error stayed pending forever: any error answered,
   `finally` frees the job; an unreadable recording is remembered (by its modification time), not retried every poll.
7. One build of a piece at a time (a lock per piece) so its blocks and looks can't come from two builds; the LRU
   caches locked.
8. Doors, trapdoors, gates, levers and buttons: the server says whether the change was a placing (something else
   there before, from the recording's edits up to 20 minutes back or the Ledger's old state) or a use (7th field);
   checked on the owner's recordings: hundreds of door uses an hour (villagers), all marked used.
9. Placed blocks' sounds scanned the whole change list each frame: this frame's span only.
10. Relive's wait timer afresh each Relive; Spectate or the free camera given back after Relive; a material freed.

**Owner, 2026-12-06 (11):** "repeat this process until we have everything working covered and bug free". Fable's
second audit (47fc834, the whole sound system, live block changes, the decoder's mob and event branches): no
crashes or decode failures; its findings, fixed (8cbe195):
1. Jukebox songs and 2. mobs' voices ("js", "sv") weren't carried from before the playback window, so a song stopped
   when the window moved (~40 s) and a voice fell back to the plain one: carried now (a song per jukebox).
3. Change stand-ins came back over real blocks after each 2-minute piece rebuild: skipped once the piece has it.
4. A door shut with nothing earlier in reach sounded "placed": taken as used unless something else was there.
5. A change seen twice (two recordings, a recording and the Ledger) within 2 s: once (`moment_changes`).
6. Rain stayed silent after rewinding (and lids could be missed): reset on a jump.
7. `EXACT_SUFFIX` `.exact55` (the 1.21 wolf fix changed the output).
8. Registries were one dict shared by the three decoding threads: one per thread, cleared per recording.
9. The recorded player's damage type could be overwritten by hurt_animation's plain 1 in the same tick: kept.
10. Jukebox discs decoded even out of hearing and again after every pause: not loaded past 64 blocks; the last disc
    kept through a pause.
11. Smaller: a failed changes fetch retried every frame (now after 5 s); another dimension's changes kept while
    the new ones loaded (cleared); stand-ins' materials disposed; ender chests and shulker boxes' lids their own
    sounds ("ce" carries the block's name).
Documents audited by Fable too: PROJECT_STATUS 168 KB to 83 KB (built backlog items moved verbatim to
`docs/BACKLOG_DONE.md`; the test list and decisions log unchanged, checked byte for byte), CLAUDE.md pointing
at PROJECT_STATUS first, HANDOFF.md's stale parts removed, wrong statements fixed (Flashback and timelapse now
confirmed by the owner).

**Owner, 2026-12-06 (10):** "keep going and use fable to audit everything". Fable audited fb3d55d..e1fbc37 (read
only); its ten findings, all fixed:
1. Ambience and mobs' idle calls rounded each frame's time to whole ticks: at 60 fps 0 a frame, so cave mood never
   built and additions and mob calls never rolled. The fraction is carried now; checked: 600 frames at 60 fps give
   exactly 200 ticks of mood (0.0333).
2. A door seen by two recordings (or a neighbour's update) played "open" and then "placed": the same state again is
   now silent.
3. 26.x sound slots were used for 1.21.x recordings too (a 1.21 wolf's voice read as its look): 26.x slots only for
   26.x (the same in 26.1.2, 26.2 and 26.3, read from each jar); 1.21 wolves 22 / 23; otherwise by order.
4. Music and ambience read the eyes only in first person: now sampled in any view while watching as a player.
5. Sounds heard once weren't heard again after rewinding (and a firework's launch never again): forgotten on a jump
   back or a seek.
6. Jukeboxes were at Sound x Sound (the master already has it) and kept their nodes: once now, with the entry's
   volume, nodes and the decoded disc let go when it stops.
7. Cave mood and additions counted on while paused: only while it plays now (music runs on, as the game's does).
8. Every level event was scanned every frame: only this frame's span (binary search).
9. Automatic's lowered settings could be saved with the next manual change: the person's own values are kept apart
   and saved instead.
10. A swamp's first grass sample ignored the noise: by place from the first.
Also: decorated pots with the game's neck (an 8 x 3 x 8 rim over a 6 x 1 x 6 collar) and their top and bottom as
the base picture's 14 x 14 squares (they stretched the whole 32 x 32), `blockmesh.VERSION` 21.

**Owner, 2026-12-06 (9):** (keep going)
- Shulker boxes (ShulkerBoxRenderer): the shulker model's base (texOffs 0, 28; 16 x 8 x 16) and lid (texOffs 0, 0;
  16 x 12 x 16 from 4 up), shut, in entity/shulker/shulker[_colour], the lid turned to the facing (`Look._shulker_quads`,
  `blockmesh.VERSION` 20); was a cube in the particle texture. The "still approximate" list in PROJECT_STATUS
  brought up to date (chests, beds, signs, banners, heads, dragon heads, statues were done since).

**Owner, 2026-12-06 (8):** (keep going)
- Sound variants (26.x): wolves, cats, cows, pigs and chickens' voices, their registries from the recording, their
  entity data slots read from the game's own classes (DATA_VARIANT_ID / DATA_SOUND_VARIANT_ID: cow 18 / 19, pig
  19 / 20, chicken 18 / 19, wolf 23 / 24, cat 20 / 24) since only values off their defaults are sent ("sv",
  `EXACT_SUFFIX` `.exact54`). Their ambient, hurt, death and step sounds from the variant where it has them
  (`mobEv`). Found by it: a default-looking animal with a non-default voice had its voice read as its look (two
  "mini" pigs drawn as warm pigs in the 2026-11-20 recording); now right.

**Owner, 2026-12-06 (7):** (keep going)
- What hurt them: the damage_event's damage type (its registry read from the recording's configuration, like
  jukebox songs: 51 types) kept as the "hurt" value (`EXACT_SUFFIX` `.exact53`). A player's hurt sound by its
  effects (DamageEffects): burning (in_fire, on_fire, lava, hot_floor, campfire, fireballs) hurt_on_fire, drown
  hurt_drown, freeze hurt_freeze, sweet_berry_bush hurt_sweet_berry_bush, thorns enchant.thorns.hit; a fall that
  hurt also its big_fall thud (the game's, played as they land). Checked on two of the owner's recordings (2026-10-21
  and 10-24, 900 MB each): 321 and 367 hurts named, mostly fall, hot_floor, drown, lava, on_fire, mob_attack.

**Owner, 2026-12-06 (6):** (keep going) Three of the "still approximate" items, each checked against the game's own
code run from the 26.3 jar (Java 25 on this PC):
- Weighted block models (grass, dirt, sand, stone, netherrack... turned or varied): picked per block as the game
  does: Mth.getSeed(x, y, z), a LegacyRandomSource seeded with it, WeightedList's nextInt(total weight)
  (`blockmesh.variant_pick`; each variant its own look, "state#vN"). Same picks as Java at six places for 3, 4 and
  13 models. `blockmesh.VERSION` 19 (terrain built again once).
- Swamp grass (GrassColorModifier.SWAMP): 0x4C763C where Biome.BIOME_INFO_NOISE (SimplexNoise from
  WorldgenRandom(LegacyRandomSource(2345))) at x, z x 0.0225 is under -0.1, else 0x6A7039; sampled at each tint
  cell's nine points (`blockmesh.swamp_grass`). Same values as the game's class at six places.
- Default skins (DefaultPlayerSkin.get): the 18 (slim alex..zuri, then wide) by floorMod(uuid.hashCode(), 18), slim
  arms for the slim ones; same as Java for three UUIDs. By name only without a UUID.
- Texture animation once a game tick (it ran every frame for the same picture): about 0.7 ms a frame less.

**Owner, 2026-12-06 (5):** "keep going", "dont ever stop keep going".
- Ambience while watching as a player (BiomeAmbientSoundsHandler, UnderwaterAmbientSoundHandler): the biome's
  mood (overworld: ambient.cave; Nether biomes their own .mood) building up a tick by (1 - block light) / 6000 with
  no sky light and down by sky light / 15 x 0.001 with it, played near them at 1 (the game samples a random block
  within 8; here the light at the eyes stands in for it); the Nether biomes' loops faded in and out over 40 ticks
  and their additions at 0.0111 a tick; under water the loop, additions (0.01 / rare 0.001 / ultra rare 0.0001 a
  tick), ambient.underwater.enter and exit. Checked with a made-up ocean and a dark cave at the eyes: the loop faded
  in and out, the exit sound and a cave sound played.
- The dragon fight's music (music.dragon, replacing) while its boss bar shows in the End.

**Owner, 2026-12-06 (4):** "Kee goin".
- The game's music (Minecraft.getSituationalMusic, MusicManager) while watching as a player: the End's (replacing
  what plays), the Nether biome's, music.under_water with the eyes in water in an ocean or river, creative's
  (game mode 1), the overworld biome's own (music.overworld.*: badlands, jungles, cherry grove, deep dark, desert,
  dripstone and lush caves, flower forest, forest (birch, old growth birch, dark forest too), peaks, grove, meadow,
  old growth taigas, snowy slopes, swamps, sulfur caves) or music.game. First song 100 ticks in, then the gap
  (game, biomes, under water 12000-24000 ticks; creative and Nether 1200-3600; End 6000-24000). Streamed by an
  audio element (not decoded whole: a song decoded is ~80 MB). Biome from the backup at the eyes. Checked: "Shores"
  started 5 s in and stopped when watching ended. The dragon fight's music isn't chosen (the End's plays).
- Change stand-ins (`livePreviewStep`): not for doors / levers switching (the flagged changes) nor for blocks that
  aren't whole cubes (`PART_BLOCK`: doors, slabs, stairs, fences, torches, plants, glass, leaves...); those show when
  their chunk is rebuilt, rather than flashing as a cube.

**Owner, 2026-12-06 (3):** "keep going". Sounds the game's client makes itself from events the recordings keep:
- Fireworks (FireworkParticles.Starter): the burst's blast or large blast (3+ explosions or a large ball), "_far"
  past 16 blocks, at 20 (heard 320 blocks), pitch 0.95-1.05; the twinkle (an explosion with twinkle) after
  (explosions x 2 - 1) ticks; the launch (3) at its first moment.
- Bells ("bl") rung at 2; pistons ("pi") pushing (0.5, pitch 0.6-0.85) and pulling (0.5, 0.6-0.75); a totem of
  undying (item.totem.use); entity event 4 (an attack landing) for iron golems, ravagers, hoglins, zoglins, wardens
  (10) and evoker fangs; 8 for a wolf shaking itself dry (0.4).
- Checked with made-up events while playing: the bell, the piston, a firework's blast and twinkle.

**Owner, 2026-12-06 (2):** "keep going".
- Level events that are only a sound (LevelEventHandler.levelEvent, 26.3, read with javap): kept by the decoder
  (`paths.LEVEL_SOUNDS`, `EXACT_SUFFIX` `.exact52`) and played as the game does (`LE_SOUND`: dispensers 1 / 1.2,
  crafters, anvils and smithing table at pitch 0.9-1.0, zombies at doors / blazes / withers / conversions at 2,
  ghasts and the dragon's shot at 10, the dragon's growl at 64, fire, lava and redstone torches hissing, composter
  fill or success, trial spawners and vaults, dripstone landing and dripping into cauldrons). Not the portal
  travel sound (the game plays it only for the one travelling, on their screen).
- Jukeboxes ("js"): the disc's music (music_disc.<song>) at volume 4 (64 blocks), started from the song's place at
  that moment, stopped when the disc is taken out, when play pauses or jumps. Checked: the cat disc (185 s) from
  30 s in, an anvil's use heard, the music stopped once its event was gone.

**Owner, 2026-12-06:** "lets keep going and fully improve it". Read from the game's own code (26.3 client jar, the
JDK's javap; nothing downloaded):
- Doors, trapdoors, fence gates, levers, buttons: the block changes sent to the page dropped the block's properties,
  so a door opening looked like a door placed (and sounded like one). Each change of these now carries its `open` /
  `powered` flag (`history.change_row`); the same block at the same place with the flag changed plays the game's
  sound by material (BlockSetType / WoodType: iron, copper, bamboo, cherry, nether woods, else wooden; stone and
  polished blackstone buttons stone; the lever's click at 0.3, pitch 0.6 on / 0.5 off), a door's two halves once.
  Checked with made-up changes: placed (place sound), opened, its upper half (not twice), shut, a lever switched.
- Baby cats and wolves sitting (they kept standing): BabyFelineModel.setupAnim's sitting moves (body down 1.25 and
  tipped 25 degrees forward, head 0.75 forward, tail up 4 and turned, hind legs 0.9 back) and
  WolfModel.setSittingPose at the baby's age scale 0.5 then BabyWolfModel's body turned back 90 degrees.
- Shelves (ShelfRenderer): items a quarter block, 0.3125 apart, 0.25 in from the middle; centred at half height, or
  standing 0.25 lower when aligned to the bottom (was 0.3 size and depth, 0.3 high).
- Decorated pots: their wobble (block event 1) was read as a chest opening ("ce"); now "pw" [x, y, z, style]
  (`EXACT_SUFFIX` `.exact51`). The wobble itself isn't drawn (the pot is part of the block mesh).

**Owner, 2026-11-30 (6):** "anything else missing lets add it and optimise everything so anyone can run it".
- Automatic quality (Rendering > Automatic, on): 3 s under ~25 fps (or 80% of the FPS cap), the page visible and past
  its first 15 s, takes one step: resolution 75%, Ultra to Fancy, shadows off, Fancy to Fast, resolution 50%, block
  distance nearer, glow off; at most one step each 8 s; not saved. First visit with a software renderer
  (SwiftShader, llvmpipe, Microsoft Basic Render) starts light; with 4 GB or less of memory, block distance Near.
- Stairs outlined in their shape (StairBlock: slab + step; outer corners a quarter, inner a half and a quarter), the
  joined shape's outer edges only (`outlineEdges`), as the game draws it.
- Still missing (unchanged): doors, trapdoors, levers and buttons opening (the block changes don't say), baby pets
  sitting, pots wobbling, the shelf's exact placing; display entities, sounds and scoreboards from recordings that
  don't hold them (this server's ServerReplay ones).

**Owner's report, 2026-11-30 (5):** "it seems the sound can be delayed sometimes or overidden and isnt accurate".
Each sound file was fetched and decoded the first time it was wanted, so it started late (or was dropped after 0.4 s);
and past 48 sounds at once every new one was dropped, footsteps or not. Fixed:
- Loaded ahead: the common block and player sounds as soon as the sound table arrives (117 files here), each mob
  kind's calls, hurt, death and steps on first sight, and the break / place sounds of what happens in the next 3 s.
- Not heard late: a sound not ready within 0.15 s of its moment is dropped rather than played late.
- Priority: footsteps and mobs' calls give way past 24 at once; hurt, breaking, explosions and the rest up to 64.

**Owner's reports, 2026-11-30 (2):** "an arrow shows up in the face here"; "water doesnt get placed by the bucket
here"; "performance has taken a hit so far and is quite hard to run". Fixed:
- Changes at once (`livePreviewStep`): a change shows as a stand-in block (water and lava see-through in their colour,
  others in their picture) until its chunk has been built again; the bucket's water was there 0.15 s (a clutch),
  gone before the chunk was rebuilt. Checked: the water shown in its 0.15 s and gone after.
- Through a player's eyes (Relive, Spectate), what they just shot isn't drawn within 2.5 blocks of the camera (it
  starts at their eyes).
- Lighter: moment pieces rebuilt every 2 minutes (was 30 s; the changes between are shown as they happen), the ring
  round the view built ahead one piece at a time (was 2), anisotropy 8 (16 made no difference to the eye). Measured
  here: the GPU's time a frame 1.6 ms at 1600 x 900 with Fancy and 2.5 million faces, the page's own work ~5 ms a
  frame; so the hit was likely the building (the server's processes and the meshes) competing with the page.

**Owner's check, 2026-11-30:** "Sound is working" (confirmed; off the test list). Reported: "pixels in the distance
are difficult to look at as its not smooth"; "sometimes i have to press play twice"; "a lot of flashing chunks in the
background". Fixed:
- Distance: the block atlas's far-off texels blended (trilinear: LinearMipmapLinear; close up still crisp), anisotropy
  16; each face's clamp in its atlas cell steps in by the texel size drawn (fwidth), so neighbours don't bleed.
- Play: time moved on by each frame's length x the speed; the first frame after Play (recordings and blocks loading)
  could last seconds, jumping past a highlight's end so it stopped at once. At most 0.1 s a frame now.
- The loading grid (pieces waiting for their blocks): only within 200 blocks of where you look (far ones, round other
  players, keep the plain map), and its moving scan removed (it flickered far off). Checked over 25 s of play: no
  pieces dropped and rebuilt.

**Round 61 (2026-11-30, owner: "Loose ends").**
- The block outline in the block's shape: its model's box (`BackupWorld.block_box`, `/api/blockbox/...`; a slab
  half, a carpet thin, a door thin, a torch small); the game's outline is the block's outline shape (stairs: two boxes
  where ours is one).
- The attack indicator (Gui.renderCrosshair): under the crosshair, filling as the attack recharges (20 / the item's
  attack speed ticks); reset by a swing that isn't mining (no crack from them within 0.4 s) and by a new item.
- Sounds: eating (from 7 ticks in, every 4: entity.generic.eat), drinking (potions, milk, honey), the burp after a
  meal; a bow's or crossbow's shot and things thrown (snowballs, eggs, pearls, potions, bottles, wind charges,
  tridents) at their first moment; an arrow or trident landing.
- Not done (not knowable or not yet read): doors, trapdoors, levers and buttons (the block changes don't say open or
  shut), baby pets sitting, pots wobbling, the shelf's exact placing; display entities (none in this server's
  recordings: 12 read).

**Round 60 (2026-11-30, owner: "Yes, build it": sound).** `mcsm/sounds.py`: the launcher's newest asset index with
`minecraft/sounds.json` (Prism, MultiMC, the official launcher): `/api/sounds` (events to their variants: file,
weight, volume, pitch; another event's sounds followed), `/sound/<file>.ogg` from its objects. A block's sound group
(SoundType is set in code, not data): its own `block.<name>.*` group, else its family (wood species, planks and logs:
wood; deepslate; dirt and gravel: gravel; plants: grass; sand, wool, glass, snow, metal...), else stone (an
approximation). The page (`sndPlay`, `soundStep`): Web Audio, started by a click (Play, Relive), the Sound slider;
each sound at its place, SoundEngine's linear fall-off to 16 x max(volume, 1) blocks, its pitch as the playback
rate, panned by where it is; only while time moves forward at up to 4x. Made as the client makes them: footsteps
(a step every 1 / 0.6 blocks on the ground; the block's step at 0.15, a mob's own step sound where it has one;
none sneaking), blocks broken ("bb": the group's break, pitch 0.8) and placed (a change with someone within 6
blocks: the place sound), hurt and death (the entity's own, else generic), mobs' calls (Mob.baseTick's counter:
a chance of n in 1000 a tick, back to -80 after a call), chests' lids ("ce": open / close at 0.5), pick-ups, explosions
(4, pitch 0.7), lightning (thunder everywhere, the impact near), rain on the open tops near you, and any sounds a
recording kept ("snd", "snde"). One sound when several recordings saw the same thing. Checked: the table (1,984
sounds, 116 groups), files decoded and played, a wood block breaking and a chest opening and shutting at 1x from
test events. Not seen: footsteps and mobs' calls (need a recording loaded). Not done: doors, buttons and levers (the
changes don't say opened or shut), eating, bows, splashes, music and the ambient cave sounds.

**Round 59 (2026-11-30, owner: "Scoreboards and teams"; gap audit 2: 5).** `protocol.PACKETS` has set_objective,
set_score, reset_score, set_display_objective and set_player_team (ids from the game's reports for 1.21.10-26.3; the
bundled ids checked equal). `paths.scoreboard_packet` reads them (1.21.5+ layouts) into the recorded player's events
("sbo", "sbs", "sbr", "sbd", "team"; `EXACT_SUFFIX` 49). The page: `scoreboardAt` replays them to T; reliving, the
sidebar (Gui.displayScoreboardSidebar: slot 1, or their team colour's slot first; the 15 highest, names with their
team's prefix, colour and suffix, scores in red unless the number format is blank or fixed) and the game's name
plates with team prefixes and colours. Checked: a synthetic recording read back (an objective, the sidebar slot, a
score, a team); the sidebar from test events (sorted, prefixed). This server's recordings have none (15 read). Not
done: below-name scores (slot 2), the tab list.

**Round 58 (2026-11-30, owner: "Shelves and campfires"; gap audit 2: 10).** `heads.displays_in_tile` reads the
backup's campfires (Items, 4 slots), shelves (Items, 3 slots, align_items_to_bottom) and decorated pots (sherds: by
side since 1.20.5, a list before), with their block's facing; `/api/displays/<layer>/<dim>/<tx>/<tz>`. The page
(`displaysStep`, `displayMesh`): CampfireRenderer's food flat at a corner each (slot + facing, 0.375 big, 0.449 up,
0.3125 out), DecoratedPotRenderer's patterns on the pot's back / left / right / front (`<sherd>_pattern`), a
shelf's items in a row along its front (approximate: the game's exact shelf placing not yet read). Items are their
flat pictures. Checked: 52 pots with sherds found in the November backup; a test campfire, pot and shelf drawn.

**Round 57 (2026-11-30, owner: "do next"; gap audit 2: 9).** The block outline through a player's eyes (Relive,
first-person Spectate): LevelRenderer.renderHitOutline's black lines at 40% round the block they look at within
reach (4.5 blocks, 5 in creative; fluids not), found by a ray from their eyes through the real blocks, moment
chunks and caves shown (`outlineStep`). Checked: looking down from the eyes, the grass block in front outlined.
Not done: each block's own outline shape (a full block's for all), the attack indicator under the crosshair.

**Round 56 (2026-11-30, owner: "go ahead"; gap audit 2: 6 and 12).**
- Tropical fish: `paths` reads TropicalFish's variant (entity data 17: shape | pattern << 8 | body dye << 16 | pattern
  dye << 24, "variant"; `EXACT_SUFFIX` 48); the page draws the small or large model (tropical_a / tropical_b), the
  body in its dye and the pattern layer (TROPICAL_FISH_*_PATTERN, pattern 1-6) in the other, as TropicalFishRenderer.
  Without the variant (older readings) a colour per fish, as before.
- Name plates through a player's eyes (Relive, first-person Spectate): EntityRenderer.renderNameTag's plate instead
  of the page's labels: the game's lettering, 0.025 of a block a pixel, a 25% black plate, 0.5 above their box,
  within 64 blocks; seen through walls with the text at 1/8; sneaking, only where in sight and faint (`namePlate`).
Checked: a large orange fish with a blue pattern and a small yellow one with red; a plate over a player.

### 0zh. Parity check against a recording (2026-11-24, owner: "do a 1/1 parity check")

Every packet in Vakirath's recording of 24 May 2026 14:24 (26.1.2, 4,940 ticks = 4 min 7 s), counted, and what the
viewer does with it. Recording actions: next_tick 4,940, move_entities 4,926 (positions: used), level_chunk_cached
961 (blocks at the moment: used), configuration 30 (biome names: used), create_local_player 1 (used).

| Packet | Count | In the viewer |
| --- | --- | --- |
| set_entity_motion | 127,921 | not used (positions come from move_entities; same result) |
| rotate_head | 80,338 | used (head turn) |
| entity_position_sync | 6,219 | not needed (move_entities has the same positions) |
| set_entity_data | 5,651 | used: pose, flags, hand use, dropped items' item, health flash; not: baby, variants, names |
| update_attributes | 1,867 | **not used**: size (scale), speed |
| add_entity / remove_entities | 1,425 / 1,426 | used |
| block_destruction | 1,160 | **not used**: the crack while mining a block |
| block_update / section_blocks_update | 1,137 / 309 | used (live block changes) |
| entity_event | 952 | used: deaths; not: other effects (totems, eating particles) |
| map_item_data | 891 | **not used**: maps being drawn as players explore (the backup's maps are shown) |
| set_equipment | 691 | used (players' and mobs' gear) |
| set_player_inventory | 496 | used (hotbar) |
| animate | 443 | used (swings) |
| level_event | 381 | **not used**: block-break particles, door and chest sounds, ... |
| take_item_entity | 336 | partly: the item vanishes; the fly-into-the-player isn't drawn |
| block_event | 308 | used: chests opening (container screen); not: chest lids moving, pistons, bells, note blocks |
| set_time | 249 | used |
| block_entity_data | 58 | **not used**: sign text, banners, heads updated live (the backup's are drawn) |
| set_held_slot | 35 | used |
| player_info_update | 11 | not needed (names, skins come from elsewhere) |
| set_health | 3 | used (hearts and food) |
| set_passengers | 2 | used (riding) |
| system_chat | 2 | not used (chat comes from the server log) |
| damage_event, game_event, set_entity_link, login, ... | 1 each | damage and weather used; leads not drawn |

Not in the recordings at all (ServerReplay leaves them out): sounds, light updates, particles, scoreboards,
container screens (rebuilt from backups + Ledger), other players' hotbars.

**The same as the recording:** every position, head turn and body turn (tick-exact); poses, sneaking, sprinting,
swimming, elytra flight, sleeping, riding; arm swings, hurt flashes, deaths; held items and armour (players and
mobs); the recorded player's hotbar, selected slot, health and food; mobs and their models; dropped items and when
they vanish; time of day and weather; blocks as they were (chunk snapshots + every block change); biomes.

**Different from the recording (worst first):**
1. Containers: contents rebuilt from backup + Ledger (slots guessed; furnaces' smelting not logged).
2. Text on signs, banners (patterns now drawn, 2026-11-24), map pictures: as in the backup, not as at the moment.
3. No mining cracks, particles, sounds, chest lids, pistons moving.
4. Mobs: babies drawn adult-sized, variants (cat, horse colours) picked, not read; mob names not shown.
5. Light: from the backup's light, not updated as torches are placed during the recording.
6. Size changes (the scale attribute) not applied.
7. Armour trims and the enchantment glint aren't drawn.

**Round 2 (2026-11-24, owner: "bow model is backwards and not drawn, just copy the flashback recordings, sent some
sub agents ... fix everything you can find").** Three audits (building, combat, everyday) and Fable compared the
viewer with the game's code and recordings. Fixed:
- Held items placed by the game's own third-person transform (ItemInHandLayer + each model's
  `thirdperson_righthand` / `_lefthand` display values; pivot difference for wide/slim arms and skeletons); bow and
  crossbow pulling pictures (0.65 / 0.9 of 20 ticks; 0.58 / 1.0 of 25) and both arms up while drawing; shield arm.
- Shields: 26.x texture names (`entity/shield/shield_base`, `shield_base_nopattern`; 1.21: `entity/shield_base*`),
  the plate's face at (1, 1) of the texture; a shield icon in the hotbar and inventory.
- Water shaped by level (`Look.fluid_info`, the game's corner averaging), flowing texture; stained glass, ice,
  slime and honey translucent; glass drawn without depth writes; alpha-to-coverage for cut-out blocks.
- The game's light map: each level through l/(4-3l), sky and block light added, block light's warm tint; Fancy:
  torch light not shadowed by the sun. Thunder only with rain.
- 26.3 `swing_animation` (id 123) read as arm swings (most 26.3 swings were lost).
- `entity_data` reads past strings, text components, a mob's optional name (index 2), rotations and block
  positions, so named mobs keep pose / hand use / health.
- Status 3 from a thrown egg or snowball (breaking) no longer counts as a death.
- Mobs' head yaw and pitch kept and drawn; a mob turning more than 15 degrees writes a row.
- Illagers: crossed arms only when empty-handed.

**Round 3 (2026-11-24, owner: "Yes, next batch").** Checked against the owner's recordings (1.21.11 and 26.1.2;
indices confirmed by a probe over every set_entity_data): babies (index 16, a boolean, for ageable mobs and the
zombie family; drawn with the jar's `*_BABY` layers and `_baby` textures), sheep wool (17; 26.x 18: colour + 0x10
sheared), horse coat + markings (18; 26.x 19), slime size (16), name tags (index 2, a text component:
`paths._text_of`), kept from when a mob was first seen (history.py states). The game's death (sqrt(ticks / 20 x 1.6)
of 90 degrees, red, gone at 20 ticks). HumanoidModel arm poses (ITEM, BLOCK, SPYGLASS, TOOT_HORN, THROW_SPEAR,
BRUSH). The body's turn worked out as LivingEntity.tickHeadTurn (30% a tick towards the walk, 75 degrees at most
from the head). The moon's phase from the day number with the game's phase pictures (`EXACT_SUFFIX` `.exact12`).

**Round 4 (2026-11-24, owner: "Yes, next batch").** Variants are registry entries: the recording's configuration
packets carry every `*_variant` registry (kept in `paths.REGISTRIES` and `extras["registries"]`), and a mob's
first registry-kind entry from index 17 on is its variant (cat 19 / 26.x 20, cow and chicken 18 on 26.x; missing =
the default). Checked on the owner's 1.21.11 and 26.1.2 recordings: siamese / red / all-black cats, cold cows and
chickens. The entity-data reader now also reads directions, block states, optional UUIDs (owners), villager data
(type, profession, level: built-in registries in the game's order) and rotations (armour stand poses). Cold and warm
cows, cold pigs and chickens use their own models. Villagers: type, profession and level-badge textures over the
model (`villager/type`, `profession`, `profession_level`; babies `villager/baby/<type>`). Armour stands are followed
now (flags 15: small, arms, no base plate; poses 16-21). Arrows: the jar's ARROW model, turned along the simulated
flight, in the ground (`in_ground`, index 10) at the recorded spot; arrows in players (index 12) on random points of
body, head and arms (`EXACT_SUFFIX` `.exact13`). Not seen in the sampled recordings (unchecked by eye): arrows in
flight, arrows in bodies, armour stands.

**Round 5 (2026-11-24, owner: "continue").** Smooth lighting: each face record carries its 4 corners' light
(`blockmesh.RECORD` now 20 bytes: 12 bits a corner, sky and block light each the sum of the 4 cells the game's
AmbientOcclusionFace averages; dark solid cells count as the face's own cell; the diagonal only past an open side).
Light from blocks placed since the backup: every edited block that gives off light (`blockmesh.emission`, the game's
values; lit-only blocks only when lit, candles 3 each) spreads through the chunks being built, a level less a step,
not through solid blocks (`blockmesh.VERSION` 10). Not yet: darkness where a light block was removed.

**Round 6 (2026-11-24, owner: "Yes, next batch").** Sign text from the backup's block entities (`mcsm/signs.py`,
`/api/signs/<layer>/<dim>/<tx>/<tz>`): 1.20+ `front_text` / `back_text` (lines as JSON text or, from 1.21.5, NBT
components), old `Text1-4`; drawn where the game's SignRenderer / HangingSignRenderer put it (1/96 block a font
pixel, 0.9/64 hanging; lines 10 / 9 apart), in the dye's text colour darkened to 0.4 unless glowing. The sign
stand-ins now have the game's sizes (standing board above the block on its stick, wall board 1 px off the wall;
`blockmesh.VERSION` 11), which also stopped the board covering the text. Checked on the owner's signs ("Room 1",
"cute golem,", the hanging "Bread"). Tamed cats and wolves: flags (26.x index 18) and collar dye (cat 23, wolf 21;
1.21 one less; red when not sent), the collar layer in its dye and the tamed wolf texture; the entity-data reader
reads past registry entries for these mobs (`holders`). Checked: Felix is an all-black cat with a light blue collar
(`EXACT_SUFFIX` `.exact14`).

**Round 7 (2026-11-24, owner: "Yes, next batch").** A light block taken away (recording or Ledger change: the
chunk's `original_state` gave off more light than its new block): the spaces whose stored block light falls off
from it go dark, then light flows back in from the spaces round them (`blockmesh.VERSION` 12). Sitting cats and
wolves (tame flags 0x01): the game's FelineModel / WolfModel sitting pose (parts moved and turned; parts now keep
their model place). Player heads in their owner's skin (`mcsm/heads.py`, `/api/heads/...`: the profile's or
SkullOwner's texture hash, drawn with the jar's PLAYER_HEAD model over the plain head, at its exact turn). Checked:
Felix sitting. Not seen (no player heads near the village in the backup): heads, and light going dark (a test).

**Round 8 (2026-11-24, owner: "Yes, next batch").** Chests opening: the recordings' block events ("ce") for every
chest in view; while a lid isn't shut, the chest's own faces in its block piece are blanked (map3d keeps each
chest's index ranges, `userData.blocks`) and the jar's CHEST / DOUBLE_CHEST_LEFT / RIGHT model is drawn there in its
texture (normal, trapped, ender, copper stages; `_left` / `_right`), turned by its facing (from `/api/blockat`), the
lid at (1 - (1 - o)^3) x 90 degrees with o moving 0.1 a tick (the game's ChestLidController). Checked: D_HumanCrafter's
double chest at 455, 88, -2857 on 26 May 19:41:23 opens with the lid on its back hinge and shuts again.

**Round 9 (2026-11-24, owner: "Yes, next batch").** Shulker boxes open with the chests' events: the jar's
SHULKER_BOX model in its colour's texture, turned by its facing (Direction.getRotation), the lid half a block up
and 270 degrees round as it opens. Paintings and item frames from the backup's entity files (`mcsm/hanging.py`,
`/api/hanging/...`; centre and facing from the entity; a painting's size from its picture; frames: birch border,
the leather back's middle 10 x 10, the item's picture turned in eighths; map frames left to the maps code).
Checked: the "Prairie Ride" and "Sunset" paintings and the framed clock near 186, 170, -771. Not seen: a shulker
box opening.

**Round 10 (2026-11-24, owner: "Yes, next batch").** Leads from `set_entity_link` (protocol ids added for 1.21.10
to 26.3: 98 / 100 / 102): the tied mob and its holder (the recorded player, another player, a leash knot with its
place from add_entity, or a mob: trader llamas and their wandering trader), as a "lead" state; drawn as the game's
LeashRenderer curve (24 pieces, sag y = dy f^2 up / dy - dy (1 - f)^2 down) with the knot. Sign text written during a
recording from `block_entity_data` (`paths.sign_written`: network NBT, the same reader as the backups') replaces the
backup's text from then on (`EXACT_SUFFIX` `.exact15`). Checked: a happy ghast tied to a fence knot (17 March 01:21,
Vakirath). Probed 14 recordings: many leads, no sign edits (a test covers those).

**Round 11 (2026-11-25, owner: "go").** Paintings and item frames from the recordings: add_entity gives the kind,
the block they hang on and the facing (the data field); 26.x entity data has the facing at 8, then a painting's
picture (a holder written out in full or by id + 1) or a frame's item (an item stack) and its turn. Events "hg"
(put up / in view), "hgx" (taken down / out of view), "hv" (picture), "hi" (item, turn), kept as states
(`EXACT_SUFFIX` `.exact16`). The viewer works out a painting's centre from its block and size as the game does,
draws them while in view, and hides the backup's where the recording has one or a recorded player is within 40
blocks and the recording has none. Checked: MEZTKING's 18 November 18:10 recording near 186, 170, -771: the same
paintings and frames as the backup (Prairie Ride, Sunset, Graham; the clock, the stew), centres exact. Copper golems
weren't near any of the ten recordings tried (left).

**Round 12 (2026-11-25, owner: "Yes, next batch").** Capes: the recordings' player profiles carry the cape's
texture (`skins.recording_skins` "cape"; the skin timeline's entries are now [t, hash, slim, cape]; the kept
`recordings.json` entries are read again once, key "v2|"); the game's cape (10 x 16 x 1, the picture's outside
facing back) hangs from the shoulders and swings out with speed, hidden under an elytra. Invisible (flag 0x20):
players' and mobs' own models aren't drawn, armour and held items are. Burning (flag 0x01): the game's animated
fire (block/fire_0) round players and mobs. The missing file seen last time was a skin or cape the test server
couldn't download (it has no internet); in the app they come from Mojang's texture server. Found capes:
MEZTKING, vegitogod22, Vakirath (not seen drawn here for that reason).

**Round 13 (2026-11-25, owner: "Yes, next batch").** `block_destruction` (id 5) and `level_event` (45-47)
added to the protocol tables. Mining cracks ("mc" [x, y, z, stage, -1 stopped]): the game's destroy_stage_N picture
over the block with the crumbling blend (2 x under x crack). Blocks broken (level event 2001, its state id named
from the version's block list: "bb" [x, y, z, block]): the game's 4 x 4 x 4 burst of the block's picture, flown with
TerrainParticle's physics (gravity 0.04, drag 0.98, 4-20 ticks), once per break even when several recordings saw
it (`EXACT_SUFFIX` `.exact17`). Checked: D_HumanCrafter mining and breaking a crafting table at 447, 97, -2853 on 26
May 19:41:00 UTC. These are the only particles the recordings keep (ServerReplay leaves the particle packets out).

**Round 14 (2026-11-25, owner: "Yes, next batch").** Level events with particles ("le" [x, y, z, event, data],
`paths.LEVEL_FX`): composter 1500, bone meal 1505, fire out 1009, lava fizz 1501, torch burnt out 1502, smoke
2000 / 2010, steam 2009, spawner 2004, potion splash 2002 / 2007 (data: colour), dragon's breath 2006, ender eye
2003, wax on / off 3003 / 3004, scrape 3005; drawn as sprites with the picture the jar's particles/<name>.json names
(glint, generic_*, effect_*, flame, glow) (`EXACT_SUFFIX` `.exact18`). Counted over 10 recordings: 2019 (64), 1025
(45, a bat taking off: sound only), 1500 (23), 2020 (16), 1009 (1); 2019 / 2020 happen in open air on 26.3 and
aren't in the known 1.21 list: left out. Checked: a farmer's composter filling at 344, 86, -2297 on 10 April
18:13:54 UTC (green sparkles).

ServerReplay settings (owner asked): nothing needs turning on for what's built. Particles: the ones the server
sends are recorded (`level_particles`; corrected in round 22: an earlier sample had none); the ones a player's own
game makes up (campfire smoke, rain splashes, potion swirls) never reach the server; sounds (`ignore_sound_packets`) and light updates
(`ignore_light_packets`) are left out by choice: the viewer works light out itself, and plays no sound.

**Round 15 (2026-11-25, owner: "Yes, next batch").** The saddle and body slots (already in "eq") drawn with the
game's equipment layers (`mobEquipment`: <KIND>_SADDLE + equipment/<kind>_saddle/saddle; HORSE_ARMOR /
UNDEAD_HORSE_ARMOR + horse_body/<material> (leather dyed); LLAMA_DECOR + llama_body/<colour>; WOLF_ARMOR;
HAPPY_GHAST_HARNESS; NAUTILUS_ARMOR), their cubes added to the mob's own parts of the same names so they move with
it. Pistons: block events for piston / sticky_piston (block id now read: their action 1 was being taken for a
chest's) as "pi" [x, y, z, out / back, direction, sticky]; the head slides a block over 100 ms (`EXACT_SUFFIX`
`.exact19`). Checked: D_HumanCrafter's horse in diamond armour on 12 November 22:08:34 UTC. Seen in 10 recordings:
horses in diamond, iron and copper armour, saddled horses, donkeys and mules, happy ghasts in black and white
harnesses, 32 piston moves (Vakirath, 2 June). Boat paddles: no paddle data in 8 recordings (left).

**Round 16 (2026-11-25, owner: "Yes, next batch").** Copper golems: their weathering is entity data index 16 on
26.x (a registry kind read as one VarInt: 0 new .. 3 oxidized; 17 is their activity), as "weather"; drawn with
copper_golem[_exposed / _weathered / _oxidized] and the glowing eyes layer (`EXACT_SUFFIX` `.exact20`). Found 13
golems in the latest backup, 7 in MEZTKING's 18 November recording. Statues: `heads.statues_in_tile` (block
entities `copper_golem_statue`: pose standing / sitting / running / star, facing, weathering from the block's name)
with the heads at `/api/heads/...`; drawn with COPPER_GOLEM / _SITTING / _RUNNING / _STAR. Checked: the oxidized
statue in its star pose at 112, 97, -656. Blocks pushed by pistons still jump (sliding needs the moving blocks'
states from the block changes; left).

**Round 17 (2026-11-25, owner: "Yes, next batch").** Boats were drawn like living mobs (the model's y 24 at the
ground, facing its yaw): 1.1 blocks too high and turned a quarter. BoatRenderer puts the model 0.375 up and turns it
90 degrees: fixed for boats and rafts. Paddles: entity data 11 (left) and 12 (right) say each is rowing ("pl", "pr");
the phase moves pi/8 a tick while rowing and the game's angles follow (`EXACT_SUFFIX` `.exact21`). Checked:
Vakirath in an oak boat on 21 March 21:13:31 UTC (paddles rowing, sitting in it). Blocks pushed by pistons: left
jumping; sliding them needs the blocks in front of each piston at that moment, which only the server-side chunk
copies know, for a 0.1 s movement.

**Round 18 (2026-11-25, owner: "Do pushed blocks too").** `/api/momentchanges` now gives each change's block name
(`moment.state_names`: a recording's state ids by its version; Ledger changes their new block). A push's moved blocks
are the blocks that turn up at each place in front of the piston (2 to 13 places on) within 0.4 s of its block
event, each sliding in from the place before over the 2 ticks with the head; a sticky piston pulling back slides
the block in front back one. Checked: Vakirath's pumpkin farm on 2 June 21:06:07 UTC (pistons pushing down into
pumpkins, which break: nothing moves, the head slides); no push of whole blocks was found to look at.

**Round 19 (2026-11-25, owner: "keep going").** Things the recordings keep that were skipped: `take_item_entity`
(ids 124 / 127 added; also `update_attributes` 131 / 134 for later) as "pk" (who picked it up; the recording's own
player named by history.py), drawn as the item or orb flying into them over 3 ticks; experience orbs, falling
blocks and TNT now followed (no longer in SKIP_ENTITIES); a falling block's block from add_entity's data field
("fb"); TNT flashing white every 5 ticks; entity event 35 (a totem of undying) as "totem", drawn as the game's yellow
and green sparkles (`EXACT_SUFFIX` `.exact22`). Checked: D_HumanCrafter picking up his crafting table on 26 May
19:41:01.8 UTC (41 pick-ups in that recording). Not seen here: orbs, falling blocks, TNT, totems.

**Round 20 (2026-11-25, owner: "Keep going").** Items' looks (`paths.item_stack`) now carry `glint` (any
enchantments, or the glint override) and `trim` [material, pattern] (registry holders, id + 1, named from the
recording's `trim_material` / `trim_pattern` registries, now kept too) (`EXACT_SUFFIX` `.exact23`). Drawn: the game's
glint picture (misc/enchanted_glint_armor) scrolling, added over enchanted armour and held items (players and
mobs); trims as the trim pattern's grey picture recoloured from trim_palette's 8 shades to the material's palette
(the "darker" one on armour of the same material), over the armour. Checked: enchanted bows and golden, copper
and leather armour on skeletons and zombies on 26 May (22 glint layers drawn). No trims in 9 recordings tried (a
test covers reading them).

**Round 21 (2026-11-25, owner: "Keep going").** The protocol tables now carry each version's attribute list (from
the game's registries report: scale is 25 on 1.21.11 / 26.1, 30 on 26.2 / 26.3) and `player_info_update` (68 / 70 /
71). Game modes (`paths.game_modes`: the action set, then each player's entries read past) as "gm"; the scale
attribute (`paths.scale_of`: base, then add / add base x / multiply total) as "sc" (`EXACT_SUFFIX` `.exact24`).
Spectators (mode 3) show as just a see-through head (no body, gear or cape); "sc" scales players' figures and mobs.
Checked: game modes read for everyone in 10 recordings (all survival); no spectator, creative or resized player in
26 recordings (tests cover reading both).

**Round 22 (2026-11-25, owner: "Keep going").** A fresh comparison: every packet kind counted in 30 recordings
(script in the session's scratchpad). Not yet used and worth showing: `level_particles` (2,508 in 13 recordings;
fishing wake, splashes, bubbles, block dust, sword sweeps, damage hearts) and `map_item_data` (12,130 in 18: maps
being drawn as players explore). The protocol tables now carry each version's particle list and these ids.
Particles (`paths.particles_sent`: place, spread, speed, count, type; colour for dust / effects; the block for
block dust) as "pt" (`EXACT_SUFFIX` `.exact25`); drawn as the game spawns them (count 0: one along the spread x
speed; else gaussian), with their pictures (`/api/particletex`: particles/<name>.json in the newest jar),
animated ones (sweeps, smoke, explosions) through their frames. Checked: MEZTKING fishing on 24 May 19:42 UTC.

**Round 23 (2026-11-25, owner: "Keep going").** Maps: `moment.map_updates` reads each recording's map_item_data
once (id, scale, locked, icons read past, the rectangle of colours; 0.1 s a recording); in the sampled recordings a
recording sends each map in view in full when it starts, then what's drawn on it. `/api/mapupdates/<from>/<to>`:
the maps the recordings running then had seen by the end, with the seconds they changed;
`/maplive/<layer>/<id>/<ms>.png`: the backup's map with those updates laid over it in order (kept as files). The
viewer gives framed maps (the backup's, and recorded frames now holding a map: the item's `map_id` is in its look)
the picture for the last change before the time shown. Checked: D_HumanCrafter's recording of 17 November 19:40
UTC (49 maps; all 50 framed-map pictures switched to their recorded state).

**Round 24 (2026-11-25, owner: "Keep going").** Relive's eyes view drew no hand. Now the game's ItemInHandRenderer:
the item at (0.56, -0.52, -0.72) with the model's `firstperson_righthand` values (now in `Look.item_icon` as "fp"),
the swing (renderArmWithItem + applyItemArmAttackTransform), the bare arm from the skin (renderPlayerArm) when the
hand is empty, and a map held with the off hand free in both hands (renderTwoHandedMap: tilted with the look, its
picture as it was then, on the map paper). The game draws the hand as if at 70 degrees whatever the view: across
and up are scaled by tan(fov / 2) / tan(35) for the viewer's 55. The glint is now masked by each item's and armour
piece's own see-through parts (it lit the whole quad). Checked: D_HumanCrafter's enchanted diamond axe on 26 May
19:41 UTC (Relive, V). Not seen here: the bare arm, a held map.

**Round 25 (2026-11-25, owner: particles never recorded "you can still assemble it, wherever those take place").**
The viewer now makes them up as the game does. Server: `blockmesh.ambient_code` gives each block look a short code
of its `animateTick` particles (torches with the game's wall offsets, redstone torches, lit candles at the game's
spots, campfires, fire, lit furnaces, nether portals, end rods, leaves); `build` lists each tile's sources (`fx`:
x, y, z, code, extra; `fxk`: the codes) plus lava under air and drips (a full block with water or lava on it and
air under it), with how far a drip or leaf falls and the leaves' tint (`VERSION` 13: tiles are built again). Page:
`ambStep` runs the game's ticks on the time slider (paused: still; a jump: cleared): each tick a source is picked
with the game's odds (667 tries within nextInt(16) - nextInt(16), 667 within 32), then its animateTick; campfires
smoke every tick (their block entity); rain splashes (100 x rain^2 a tick within 10 blocks, on open-sky tops from
the tiles). Each particle flies by its own class (smoke, flame, dust, lava with its smoke trail, portal drawn back
in, campfire smoke, water drop, drip hang/fall/land, falling leaves) and is drawn as one point cloud from an atlas
of the game's particle pictures. Checked by eye at D_HumanCrafter's torches (26 May 19:41 UTC) and test sources
(campfire, candles, soul torch, furnace, portal, lava). Not seen here: rain splashes (no rainy moment tried),
drips, leaves. Test: `test_particle_sources`.

**Round 26 (2026-11-25, owner: "Keep going"; "make sure to document everything").** Potion swirls. A living thing's
entity data index 10 is its list of effect particles (serializer 17 in 26.x, checked in a recording: `SER_PARTICLES`),
index 11 whether they're faint (a beacon's). `paths.entity_data_all(..., parts=names)` now reads the list: each
particle's kind (the version's `particles` table) and, for entity_effect (also flash, tinted_leaves), its ARGB colour;
without the names it stops there as before. `decode_entities` records `"ef" [[[particle, ARGB], ...], faint]` for
players and mobs (an empty list: the effects ended); `history.py` carries "ef" from before the window like other
states; `EXACT_SUFFIX` 27 (recordings are read again once). Page: `ambEffects` (in the particle tick) does
LivingEntity.tickEffects for each player and drawn mob with effects: one in 4 ticks (15 when invisible, flag 0x20;
times 5 when faint), at a random spot in their box (players 0.6 x 1.8, 1.5 sneaking; mobs `MOB_SIZE`), one of their
particles as SpellParticle (`ambEffect`: rising, slowing, the effect_7..0 pictures in its colour and alpha). Survey of
12 recordings: effects on spiders (Hard difficulty spawn effects: Speed, Invisibility, Strength, Regeneration), a
wandering trader (Invisibility) and Crow_Shroom under a beacon (faint, alpha 0x26). Checked: D_HumanCrafter's
recording of 21 October 22:13 UTC, an invisible spider with swirls in Invisibility's grey at the 1-in-15 rate. Not
seen on screen (it was in a cave out of view); faint beacon swirls not seen. Spiders further than the mob range
(`MOB_RADIUS`) aren't drawn, so their swirls aren't either. Test: `test_effect_particles_in_entity_data`.

Still different (list checked against the code this round; collars, signs written during a recording, item frames,
paintings, leads and the server's particles were done in rounds 14 to 22 and are off it): see round 27 below.

**Round 27 (2026-11-25, owner: "Keep going").** Three things.

*Text on the recorded player's screen.* `assets/protocols.json` has the ids of set_action_bar_text, system_chat,
set_title_text, set_subtitle_text, set_titles_animation and clear_titles for 1.21.10 to 26.3 (from each version's
data generator report). `paths.component_at` reads a network-NBT text component whole (`nbt_any`: compounds, lists,
numbers; `_component_clean`: {"": x} list entries unwrapped, style bytes as booleans). `decode_entities` records, for
the recorded player: "ab" (the action bar; also system_chat with its overlay flag), "sm" (other system messages),
"ti" / "st" (title, subtitle), "ta" ([fade in, stay, fade out] ticks), "tc" (cleared; true: times reset). Over 4,000
characters: dropped. `history.py` keeps several "sm" in one tick apart (1 ms each). `/api/lang`: the newest jar's
en_us.json. Page (`screenTextStep`, in `hudStep` while reliving): `mcText` turns a component into spans: the 16
named colours and #rrggbb, each with the game's shadow (a quarter as bright), bold, italic, underlined, struck,
`translate` with its `with` arguments (%s, %1$s, %%), `keybind` (default keys), score, selector, legacy section-sign
codes. The action bar: GUI scale 2, 64 game pixels above the bottom, 3 s, fading over the last 20 ticks (as
Gui.overlayMessageTime). Titles: Gui.setTitle / setSubtitle / setTimes / clear replayed up to the time shown, the title
at 4x and the subtitle at 2x round the middle, alpha as Gui.renderTitle (fade in, stay, fade out). The chat at the
bottom left now also has the system messages of the last 10 s (10 lines). Checked: D_HumanCrafter, 21 October
22:21:05 UTC: "Sleeping through this night" above the armour row and "Respawn point set" in the chat. A real
recording also had command errors in red with a grey hint. Not seen here: titles (none in the recordings looked at).

*Particles from mobs.* Entity events with particles (`paths.ENTITY_FX`: 6 taming failed, 7 tamed, 12 / 13 / 14 a
villager's hearts / anger / happiness, 18 in love, 20 appearing from a spawner, 60 a body vanishing) recorded for
mobs as "ee". The page spawns them when the time slider passes them (`ambEntityEvents`, as handleEntityEvent: 20
poofs, 7 hearts or smokes, 5 villager particles, round the mob's box). Blazes (2 large smokes a tick), endermen and
endermites (2 portal specks a tick) as their client aiStep (`ambMobs`). Checked: a glow squid dying on 26 May
19:45:49 UTC (20 poofs where it was). A mob out of the mob range has no position, so nothing is drawn for it (a
zombie dying the same minute). Blazes and endermen: not seen here.

*Nether biome particles.* `ambBiome` asks the backup for the biome at the camera (`/api/blockat`, every 16 blocks or
1.5 s); each game tick 1,334 picks round the camera (the game's 667 within 16 and 667 within 32), each one making the
biome's particle with its chance (basalt deltas white ash 0.118, crimson forest crimson spores 0.025, warped forest
warped spores 0.0143, soul sand valley ash 0.00625). Picks inside solid blocks aren't skipped (the page doesn't know
the blocks there; they are hidden by them anyway). Not seen here (no nether moment tried). Tests:
`test_text_components`.

**Round 28 (2026-11-25, owner: "Keep going"; mid-round: "add a dev tool so i can search by anything that happens by
text also").**

*Boss bars.* `protocols.json` has boss_event (id 9 in 1.21.10 to 26.3). `paths.boss_event` applies each packet (UUID,
action 0 add: title component, health, colour, notches, flags; 1 remove; 2 health; 3 title; 4 style; 5 flags) to the
bars shown, and `decode_entities` records "bo" with all of them after each change (a state, carried from before the
window). Page: `bossStep` draws them at the top (GUI scale 2, 19 game pixels apart, the boss_bar sprites: colour
background and progress cut to the health, notched_6/10/12/20 over them, the name above). Not seen: no boss bar in 14
recordings looked at; `test_boss_bars`.

*Angry wolves.* A long in entity data is now read signed (`SER_VARLONG`: -1 is none). 26.x wolves: index 22 is the
game time their anger ends (1.21.x: index 21, ticks left). set_time's first number is the game time; `decode_entities`
keeps the last one and records "ang" (ticks left, 0 calm; carried). Page: `mobLook` angry while the time since the
event is under those ticks; WolfRenderer's texture choice (tame, else angry, else wild: `<variant>_angry`). Checked: a
wild woods wolf on 27 May 20:34:44 UTC (its angry face). Wolves chasing something refresh it every tick (many
events; the exact data is a little bigger).

*First-person motion.* `fpBob`: GameRenderer.bobView from the relived player's movement (walkDist 0.6 a block, bob
eased 0.4 a tick to the horizontal speed, at most 0.1, 0 off the ground); applied to the camera (in view space) and to
the hand together, as the game does; the hand's lag (xBob / yBob: half the way each tick, 0.1 of the difference); the
equip rise (applyItemArmTransform's -0.6 x (1 - equipped), 0.4 a tick; only while it plays on, not after a jump);
`fpEat` (applyEatTransform: the bob at the mouth, then the raise; 32 ticks, 16 dried kelp, 40 honey) while they use
food or drink. The fov scale is now part of the hand's matrix. Fixed: the bare arm (renderPlayerArm) was upside down
(its skin's shoulder at the hand end): the game's model space is ours turned half round x. Checked: D_HumanCrafter's
eyes view on 27 May 20:34:49 UTC, walking with an empty hand (arm from the right, bob running). Not compared side by
side with the game; eating not seen.

*Dev search* (`mcsm/search.py`, `/api/search/<words>`, `/api/searchread`; dev mode's "Search what happened").
Lines from: the logs' events; each recording's exact data (`search.index_events`: every event kind as English text
(`event_text`; text components through the game's en_us.json, `component_plain`), noisy kinds left out (`NOISY`:
flags, swings, the held slot, health, hand use, paddles, mining stages, left view), a repeat of the same line by the
same one within 10 s left out, block events with their place); the Ledger (`ledger_search`: each word must match the
action, the new or old block or item, the source or the player; newest first, at most 400). A recording's lines are
kept as `<key>.search3-x<N>.json.gz` (N: the exact-data version it came from; any version is used, newest first, so
recordings read by earlier rounds are searched too). Hits in time order, the newest 400 returned with the total.
`HistoryServer.lang()` is shared with `/api/lang`. Checked: `diamond_ore D_HumanCrafter` (5 recorded breaks and the
same 5 in the Ledger, 24 May; clicking one goes to 20:13:25 UTC with the camera at the block), `angry` (505 lines),
`sleeping`. Times: first search after a start ~20-60 s (reads the 69 read recordings), then a few seconds; the Ledger
part ~15 s (2 million rows). 1,574 recordings have never been read in full: "Read them all" starts that. Tests:
`test_search`.

**Round 29 (2026-11-25, owner: "Keep going").**

*Held items' own models.* `Look.item_icon`: an item definition's special model (a select by display context, then a
condition) now gives its base model (`trident_in_hand`: how it's held) and `special: "trident"`; an in-hand model
made of boxes (no layer0, e.g. `spyglass_in_hand`) is sent as `elements` (from, to, faces with uv and texture paths;
`_hand_elements`). The hotbar picture is unchanged. Page `heldItem`: a trident is the TRIDENT entity model (the
TridentSpecialRenderer: in item space at the corner, turned (x, -y, -z)); boxes are drawn with their face UVs. A
thrown trident flies as its model, prongs along its flight (`tridentModel`, ThrownTridentRenderer). Checked:
Estproguy's enchanted trident in their off hand, 20 November 02:00:53 UTC (prongs forward and up, the shaft back
through the hand, as the game's third person). Spyglass in hand and a thrown trident not seen. Test:
`test_held_item_models`.

*First-person use.* `fpUseStart` (when the main hand's use began: flags 0x01 without 0x02, back to the first);
`fpUseMatrix`: ItemInHandRenderer's BOW, CROSSBOW and SPEAR (trident) poses (their translations and turns, the pull
f = e/20 (bow: (f^2 + 2f)/3), e/25, e/10, the shake, the stretch, -45 degrees), no swing while using; the bow's and
crossbow's pulling pictures in first person too (`pullStage`). A spyglass: no hand, `#mcScope` (misc/spyglass_scope
in the middle, black round it, its size easing from 0.5 to 1.125 of the screen's shorter side) and the view's angle
easing to a tenth (back when they stop). Eating uses the same start. Not seen here (no moment tried).

*Villager hats.* `/api/villagerhats`: each villager texture's `.png.mcmeta` hat flag (full / partial; 14 in 26.3).
`buildMob`: VillagerProfessionLayer's rule: the biome clothes' hat drawn only when the job has no hat, or a partial
one over a biome hat that isn't full (each texture's own flag: zombie villagers' types have none). Checked in the
mob gallery: a snowy zombie fisherman (the straw hat, not the fur hat).

*Bees.* Entity data: flags (0x08 nectar; 1.21.x index 17, 26.x 18) as "bnf" (carried); anger as for wolves
(`ANGER_INDEX`: bees 18, wolves 21; 26.x one on; a long: the game time it ends, or an int: ticks left). Page:
BeeRenderer's texture (bee, _angry, _nectar, _angry_nectar); Bee.tick's falling nectar (5% a tick, one or two drops,
`ambMobs`). Checked in the gallery: an angry bee with nectar (red eyes, pollen). Drips not seen.

*Jukebox.* Level event 1010 (a jukebox starts; data: the song's id in the synced `jukebox_song` registry, now kept)
and 1011 (stops) recorded as "js" [x, y, z, song or None] for the recorded player. Page: the action bar shows
`record.nowPlaying` with `jukebox_song.minecraft.<song>` for 3 s, its colour Mth.hsvToRgb(ticks left / 50, 0.7, 0.6)
(Gui.setNowPlaying). Not seen here (no jukebox found by search). `EXACT_SUFFIX` 30.

**Round 30 (2026-11-25, owner: "Keep going").**

*Items in use.* `Look.item_icon` finds the model an item definition uses while the item is being used (a condition
on `using_item`: its on_true base or model) and sends its display values as `hand_use`, `hand_left_use` and `fp_use`
(shield_blocking, trident_throwing; not the bow's and crossbow's pulling pictures, which are pictures). A held model
with its own picture (a spear's `*_spear_in_hand`, layer0) is sent as `hand_tex`. The shield (no item picture) now
gives `special: "shield"` and its display values. Page: the shield is the SHIELD entity model (ShieldSpecialRenderer,
in item space like the trident; its texture with the banner pattern, as before) held by its model's display values
instead of a hand-placed plate; on the ground it's the model at half size, no hand. `updateGear`: an item being used
in that hand (flags 0x01, 0x02 the off hand) is held by its in-use values. First person: the main hand's in-use
values while using (a shield raised). Checked: FirstMirror7097's yellow shield with red stripes, 26 May 20:36:35 UTC
(the model, rim, handle and pattern; they were riding, arm raised). Not seen: a shield raised, a trident drawn back,
a spear. The other hand in first person isn't drawn (the game draws both). Test: `test_held_item_models`.

*Sheep eating.* Entity event 10 recorded in "ee" (`ENTITY_FX`; `EXACT_SUFFIX` 31; search: "eating grass"). Page
`sheepEat`: Sheep.getHeadEatPositionScale / getHeadEatAngleScale over the 40 ticks after it (the head 9 model pixels
down, turned down and nibbling). The layers over a mob (wool, villager clothes, markings) are models of their own:
`syncExtras` now gives their parts the body's pose each frame, as the game's copyPropertiesTo (before, a sheep's
wool head didn't turn with its head). Checked: sheep near Estproguy, 20 November 01:59:24 UTC (head down to the
grass, the wool head with it).

*Glow squids.* GlowSquid.aiStep's GLOW particle every tick round it (light cyan or dark teal, full bright,
`ambMobs`). Not seen here.

*Spears.* 1.21.11's spears are drawn with their in-hand picture by their in-hand model's values; their use (the
lunge) isn't posed.

**Round 31 (2026-11-25, owner: "Keep going").** The off hand in first person (renderArmWithItem for the off hand).
`Look.item_icon` sends `fp_left` (and `fp_left_use`): the model's firstperson_lefthand values (None: the right
hand's, as the game's ItemTransforms). Page: `FPV.main` and `FPV.off` groups; `fpOffStep` draws the off hand's item
with the right hand's chain mirrored (`fpLeft`: S(-1, 1, 1) M S(-1, 1, 1), which equals the game's mirrored values:
x translations and y / z turns negated), its own swings (`swingHand`: "s" 3 is the off hand), its equip rise, and a
shield raised while used in that hand (flags 0x03). A map in one hand while the other holds something:
renderOneHandedMap (`fpOneMap`, `fpOneMapMatrices`: the arm turned 10 degrees under it, the map at 0.38), in either
hand. The game draws nothing for an empty off hand (only the main hand's bare arm). Checked numerically: Estproguy's
off-hand trident (mostly off screen to the left, as its model's left-hand values put it) and FirstMirror7097's off-hand
shield (reaching about a third up the bottom left). Not seen on screen (the memory ended); not compared with the
game. Test: `test_held_item_models` (fp_left).

**Gap audit (2026-11-25, Fable, read-only, after round 30).** What still visibly differs, most noticed first (each
needs checking before it's built; "unsure" where the code didn't say):
1. Animated block textures are frozen (water, lava, fire, portals, sea lanterns, kelp, magma): the jar's `.png.mcmeta`
   (frametime, frames, interpolate) aren't used for blocks.
2. No clouds (`environment/clouds.png`, CloudRenderer: y 192, drifting 0.03 blocks a tick).
3. First-person camera: no FOV change for sprinting, speed or a bow drawn (getFieldOfViewModifier); no hurt roll
   (bobHurt); no fire, underwater, in-block, pumpkin, powder snow, portal overlays; no vignette.
4. HUD: the experience bar (set_experience not read), air bubbles, effect icons (update_mob_effect), special
   hearts (absorption, poison, wither, frozen) and their blink, mount health and jump bar, item name on slot change,
   durability bars (unsure).
5. Mob animations: creeper swelling and charge, enderman carrying a block and screaming, slime squish, iron golem
   attack, horse rearing, wolf tail and shake, bee and phantom wings, ghast shooting, shulker peeking, guardian beam,
   villager head shake, the keyframed ones (camel, sniffer, armadillo, frog, warden, allay).
6. Player poses: elytra spread and the body pitched while gliding, riptide spin, crawling, parrots on shoulders,
   the glowing outline.
7. Entities not drawn: lightning and its flash, firework bursts, the fishing bobber and line, end crystals, area
   effect clouds, evoker fangs, shulker bullets (display entities: unsure).
8. Block entities: beacon beams, the enchanting table's book, bells, lecterns' books, conduits, end portal and
   gateway surfaces, banners waving, campfires' food, heads animating (beds, pots: unsure).
9. Client particles: sprint and landing dust, eating crumbs, critical-hit stars (animate 4 / 5), swimming bubbles,
   arrows' crit trails.
10. Explosions that break nothing (they come only from the Ledger).
11. The death screen and the sleep fade.
12. Advancement toasts.
13. The sky: the game's fixed stars, the End sky, sunrise glow (unsure), the world border.

Still different (besides the audit): the tab list (only shown while Tab is held in the game); the scoreboard (not
recorded: `ignore_scoreboard_packets`); a spear's lunge.

**Round 32 (2026-11-25, owner: "Keep going"; audit items 1 and 2).**

*Moving block textures.* `/api/texanim/<layer>/<name>`: a texture's `.png.mcmeta` (`World3D.texture_meta`).
`map3d.buildAtlas(..., animUrl)`: a block texture whose picture is a strip (at least twice as tall as wide) gets its
timing (`animation`: frametime, default 1; frames as numbers or {index, time}; interpolate); `animateAtlases(tick)`
(exported; called every frame with the page's clock, 20 ticks a second, like the game's client ticks: it keeps moving
while paused) draws each one's current frame into its atlas cell when it changes, blended into the next frame for
interpolated ones (in eighths); the atlas texture is uploaded again only then. In the owner's world: 9 to 12 moving
textures in each piece's atlas (water 32 frames, lava's back-and-forth, fire, portals...). Seen updating (the atlas
version climbing); not looked at on screen (the browser pane was hidden, so the page stopped drawing).

*Clouds* (`cloudsStep`, overworld). CloudRenderer, Fancy: `environment/clouds.png`, an opaque pixel a cell 12 x 4 x 12
blocks at y 192.33, repeating every 256 cells, drifting 0.03 blocks a tick along +x (the page's clock); 24 cells
round the camera, faces between neighbours left out; shades top 1.0, bottom 0.7, x sides 0.9, z sides 0.8; 80%
opaque; colour as ClientLevel.getCloudColor (the day's light, greyed in rain, darker in thunder); in the haze. Not
looked at on screen (same reason).

*A fix found while checking:* the first time several block pieces of a backup asked for the same textures at once,
the server's texture cache writers shared one part file, and some pictures failed (grey blocks until the page was
loaded again). Each writer now has its own part file (`World3D.texture`).

**Round 32 regression, fixed in round 33:** in `buildAtlas` the animation check went between `if (base)` and its
`else`, so the grey "failed" fill ran for every texture that doesn't move: in round 32 the real blocks were grey
except water, lava and the like. (The grey blocks seen while checking round 32 were this, not the cache race, which
was a real but rarer problem and stays fixed.) Seen fixed: textures back, water moving, clouds over D_HumanCrafter's
base on 26 May.

**Round 33 (2026-11-25, owner: "Keep going"; audit item 3).** Through their eyes:
- *The view's angle* (`fpCamera`): AbstractClientPlayer.getFieldOfViewModifier: sprinting (flag 0x08) x 1.15 (the
  speed the sprint gives: (0.13 / 0.1 + 1) / 2), a bow drawn (1 - g^2 x 0.15, g = ticks / 20), a spyglass 0.1;
  eased half way a tick (GameRenderer.tickFov, 0.1 .. 1.5); x 6/7 with the eyes in water. The spyglass zoom now goes
  through it. Not done: the speed attribute (potions), creative flying (abilities aren't recorded).
- *Hurt and death* (`fpHurtRoll`, GameRenderer.bobHurt): after "hurt" a roll of -sin(f^4 x pi) x 14 degrees over 10
  ticks (the hit's direction isn't kept: no turn towards it); dying (pose 7 after "d"), 40 - 8000 / (t + 200) degrees
  over 20 ticks. Applied before the bob, to the view and the hand alike.
- *The eyes' block and light* (`fpEye`): `/api/blockat` for the eye block every 0.4 s when it changes (the backup's
  block and light, not the moment's).
- *Overlays* (`#mcFx`): fire (flag 0x01: two `block/fire_1` flames, animated, at the bottom, 90%: ScreenEffectRenderer
  .renderFire's quads, placed by eye); underwater (`misc/underwater` 4 x 4 over the screen, shifting by yaw / 64 and
  pitch / 64 of a tile, 10% at the light's brightness; the fog blue and 48 blocks); a carved pumpkin on their head
  (`misc/pumpkinblur`); freezing (`misc/powder_snow_outline` by frozen ticks / 140: entity data 7, recorded now as
  "fz"); the vignette (`misc/vignette`, ZERO / ONE_MINUS_SRC_COLOR as a multiplied inverted picture, eased 1% a
  frame to 1 - brightness, brightness = LightTexture's curve of max(block, sky - darkening)).
- Recorded now for the HUD next: players' air supply (entity data 1, of 300) as "air". `EXACT_SUFFIX` 32.
Checked: D_HumanCrafter, 26 May 19:41 UTC: the view widening to 63 degrees while sprinting and easing back, the
vignette on.

**Round 34 (2026-11-25, owner: "Keep going"; audit item 4, the HUD).** Found: across 6 sampled recordings
ServerReplay kept no set_experience, advancements or container packets (set_health yes); update_mob_effect is kept
when there are effects (Crow_Shroom, 7 April).
- `protocols.json`: set_experience, update_mob_effect, remove_mob_effect for 1.21.10 to 26.3, and each version's
  `mob_effects` registry (from the data generator reports).
- `paths.decode_entities`: "xp" [bar, level, total] (set_experience, when recorded) and "eff" (the recorded player's
  effects after each change: [name, amplifier, duration, flags, from tick]; removed ones dropped); players' "air" and
  "fz" (round 33). `EXACT_SUFFIX` 33. Search lines for "xp" and "eff".
- `mcsm/effects.py` (`/api/effects`): the effects' colours and categories read from the jar's MobEffects class
  (its static initialiser: register(name, new MobEffect(category, colour)); 40 in 26.3, Breath of the Nautilus new).
  Test: `test_effects_from_the_jar` (skipped without a jar).
- Page: `hudEffects` (the "eff" list, else the "ef" swirl colours matched to the effects' colours; a beacon's are
  faint), `hudEffectIcons` (Gui.renderEffects: 25 game pixels apart from the right, beneficial and neutral on the
  top row, harmful 26 lower; effect_background or _ambient, mob_effect/<name> 18 x 18), hearts (poisoned_, withered_,
  frozen_ (fz >= 140), the blink for 20 ticks after a drop (containers and the lost part white, every other 3 ticks),
  shaking at 4 or less, the Regeneration hop), air bubbles (Gui.renderAirBubbles: full, bursting, empty, when air <
  300), the experience bar's progress and level when "xp" is recorded, `hudItemName` (Gui.renderSelectedItemName:
  2 s after "hs" changes, fading over the last 0.5 s; the item's custom name, else its English name).
Checked: Crow_Shroom under water with Breath of the Nautilus on 7 April 20:48 UTC (the icon top right; 8 hearts;
low food). Not seen: the blink, the bubbles (that effect keeps their air), poisoned hearts, the item name. Not done:
absorption hearts (not found in the player data), the mount's health and jump bar, durability bars.

**Round 35 (2026-11-25, owner: "Keep going"; audit item 5, first part).** Indexes read from the owner's recordings
(1.21.x and 26.x): creeper swell 16 (signed VarInt) and powered 17; enderman carried block 16 (optional block state)
and creepy 17; ghast charging 16; wolf interested 19 / 20 (26.x); horses' flags 17 / 18 (0x10 eating, 0x20 standing).
`paths.mob_anim` records "cs", "cp", "eb" (the block's name: the version's block states read when first needed),
"ec", "gc", "wi", "hf"; `ENTITY_FX` adds 4 (attack), 8 (a wolf shaking), 11 / 34 (a golem's poppy). `EXACT_SUFFIX`
34. Page `mobMoves` (called after the head's turn, before the layers copy the pose):
- creeper: swell replayed from "cs" (+1 / -1 a tick, 0 .. 30), CreeperRenderer's scale (f = swell / 28,
  (1 + f^4 x 0.4) x (1 + sin(100 f) f / 100) across, (1 + f^4 x 0.1) / that up) and the white flash on every other
  tenth (a "white" material: emissive); charged: CREEPER_ARMOR with creeper/creeper_armor, additive, drifting.
- enderman: CarriedBlockLayer (in model space: (0, 0.6875, -0.75), 20 and 45 degrees, (0.25, 0.1875, 0.25), scale
  -0.5 / -0.5 / 0.5, 90 degrees) with the block's held model; arms -0.5 forward when carrying; head 5 px up when
  creepy.
- iron golem: the attack's swing (-2 + 1.5 triangleWave(10 - ticks, 10), 10 ticks) and the poppy arm (-0.8 + 0.025
  triangleWave(t, 70), until 34 or 20 s); the poppy itself not drawn.
- wolf: the head roll (interest eased 0.2 a frame, x 0.15 pi), the shake's roll on head, upper body, body and tail
  (getBodyRollAngle with their offsets, 2 s), the tail's height (tamed 0.55 pi at full health, angry 1.5393804).
- horses: eating (the head down to 2.18 rad, nibbling) and rearing (the body -pi/4, the front legs up), eased.
- ghast: ghast_shooting while charging.
Checked in the mob gallery with recorded-style events: the enderman with a grass block, the charged and swelling
creeper flashing white, the horse eating. In recordings: endermen carrying dirt and gravel, 28,870 wolf shakes in
four recordings (rain), horses eating and rearing, a creeper swelling. Not seen in a real moment (those mobs were
out of the mob range). Not done (next): slime squish, horse rearing's hind legs, bee and phantom wings, shulkers,
guardians' beams, the keyframed mobs (camel, sniffer, armadillo, frog, warden, allay), the golem's poppy. Test:
`test_mob_anim`.

**Round 36 (2026-11-25, owner: "Keep going"; audit item 5, second part).**
- Slimes and magma cubes (`mobMoves`): Slime.tick's squish from their recorded height (landing: target -0.5;
  leaving the ground upwards: 1; squish half way a tick, the target x 0.6, magma cubes 0.9), SlimeRenderer's scale
  (across 1 / (squish / (size / 2 + 1) + 1), up the inverse).
- Bees: BeeModel flying: wings cos(age x 120.32 degrees) x 0.15 pi, legs pi/4, the body's bob (not when angry).
- Phantoms: PhantomModel: wing base and tip cos(f) x 16 degrees, f = (id x 3 + age) x 7.448 degrees; the tail.
- Shulkers: entity data 16 attach face, 17 peek (0-100), 18 dye ("sha", "spk", "sco"; `EXACT_SUFFIX` 35);
  ShulkerModel's lid (y 16 + sin((0.5 + peek) pi) x 8, turned when over 0.3 open, twitching wide open; peek eased
  0.05 a tick), the dyed texture, and ShulkerRenderer's turn onto the face it's attached to.
Checked in the mob gallery: a pink shulker on a north wall wide open, the bee's wings, the phantom. Not seen in a
real moment. Found while checking: when the viewer is busy loading in the background (older backups' maps, changes
between backups), the browser's six connections to it can all be waiting, so mob textures (and so mob models)
appear late; they come once the loading settles. Test: `test_mob_anim` (shulker).

**Round 37 (2026-11-25, owner: "Keep going"; audit item 6).** Players (`animateFigure`), from recorded flags:
- Gliding (flag 0x80): PlayerRenderer.setupRotations: the body pitched f2 x (90 + pitch) degrees, f2 =
  clamp(ticks^2 / 100) since the flag came on (`flagSince`), and banked by the angle between where they fly and
  where they look (signed). ElytraModel: wings x 0.349 and z 90 degrees gliding (closing towards folded as they dive:
  1 - (-vy / |v|)^1.5), folded 0.262 / 15 degrees; sneaking 0.698 / 45 degrees, 3 px lower, 5 degrees out. The
  wings are kept per figure (`F.elytra`).
- Riptide (living flags 0x04 in "h"): along their look (90 + pitch) and spinning 75 degrees a tick about their length.
- Swimming in water (pose 3 with flag 0x10): along their look; crawling (pose 3 out of water): flat as before.
- The extra spin or bank is put on after the pose and taken off at the next frame (`m.extraRot`).
- Glowing (flag 0x40), players and mobs (`glowOutline`): a white shell just outside each box, drawn behind it. The
  game's outline shows through walls: here only where the figure can be seen.
Checked: Estproguy's riptide on 20 November 02:00:33 UTC (lying along the dash, spinning, tridents out). Not seen:
an elytra flight (none in the recordings read so far: search "elytra"), glowing, swimming's pitch. Not done: parrots
on shoulders (26.x stores the shoulders differently and the player data couldn't be told apart from mobs' here),
the riptide's swirl.

**Round 38 (2026-11-25, owner: "Keep going"; audit item 7).**
- `paths`: add_entity of a lightning_bolt: "lb" [x, y, z] (any distance); a fishing_bobber's data field (its
  owner): "fo" (the owner's name; the recorded player's filled in by `history.py`); the `fireworks` /
  `firework_explosion` item components read ([shape, colours, fade colours, trail, twinkle]); a firework rocket's
  item (entity data 8): "fwx"; its entity event 17: "fwb" [x, y, z] (where it was, any distance); end crystals no
  longer skipped. `EXACT_SUFFIX` 36. Search lines for strikes and bursts (with their place).
- Page: `boltStep` (LightningBoltRenderer: from the strike's seed, 8 steps of 16 blocks, main path +-5 a step,
  two branches +-15, four layers 0.1 + 0.2 j wide (wider down the main path), additive, colour 0.45 / 0.45 / 0.5 at
  0.3; LightningBolt's life: 2 ticks, then 1-3 one-tick flashes after pauses of up to 10; the sky flash as a screen
  overlay). `fireworkBursts` (in the particle tick, as the time passes "fwb"): FireworkParticles.Starter's
  createParticleBall (small 0.25 / 2, large 0.5 / 4: the shell of a cube of directions) and createParticleBurst (70),
  stars and creeper faces as large balls; SparkParticle (48-60 ticks, friction 0.91, fading to the fade colour after
  half its life, a trail every other tick, twinkling), the OverlayParticle flash. `bobberStep`: the fishing_hook
  picture and the line from FishingHookRenderer's hand position (0.35 to the side, 0.8 ahead, eye height - 0.45) in 16
  pieces, y sagging by (f^2 + f) / 2. End crystal (`mobMoves`): EndCrystalModel's tumble (3 degrees a tick about an
  axis turned 60 degrees, in each nested cube) and bob; scale 2.
Checked: the data (vegitogod22's bobbers and their owner on 21 February). In 10 recordings: 41 fishing lines, no
lightning, fireworks or end crystals. Not seen on screen (the browser pane was hidden, so the page didn't draw):
the bolt, bursts, lines, crystals. Not done: area effect clouds, evoker fangs, shulker bullets, the crystal's beam,
star and creeper firework shapes. Not seen: the hurt roll, fire, water, pumpkin and frost overlays (no moment tried). Not done: the
in-block view (inside a solid block), nausea and the portal overlay.

**Round 39 (2026-11-25, owner: "Keep going"; audit: block entities).**
- `blockmesh` (VERSION 14): `ambient_code` also gives places of block entities the page draws: "be,table"
  (enchanting table), "be,lectern,<facing>" (with a book), "be,bell,<facing>,<attachment>". `beacon_beam` (as
  BeaconBlockEntity's tick: the 3 x 3 layer under it of beacon base blocks, nothing opaque above but bedrock; the
  sections' colours from stained glass and panes, each later glass averaged with the last; `GLASS_DYE` from
  DyeColor) gives "beam,<rrggbb>:<from>,...".
- `paths`: a block event on a bell is a ring, "bl" [x, y, z, direction] (they were read as chests opening, "ce").
  `EXACT_SUFFIX` 37. Search lines for bells rung.
- Page: `blockEntitiesStep` (from each piece's special-block list, the redrawn chunks' lists standing for their
  piece): the BOOK model with `enchantment/enchanting_table_book` (EnchantTableBlockEntity: bobbing, turning 0.02 a
  tick, opening 0.1 a tick towards a marker within 3 blocks; BookModel.setupAnim with the flipping pages),
  LecternRenderer's book (open 1.2 at 67.5 degrees), BELL (`bell/bell_body`; on "bl" BellRenderer's swing,
  sin(t / pi) / (4 + t / 3) for 50 ticks, about x for north / south, z for east / west), `beamMesh` (BeaconRenderer:
  an inner beam 0.2 wide in the section's colour, an outer glow 0.25 at 1/8, the `beacon/beacon_beam` texture
  scrolling, turning; up to 1024 above). Banners: the flag hangs from a pivot at its top and sways as
  BannerRenderer, (-0.0125 + 0.01 cos(2 pi t / 100)) pi with t = x 7 + y 9 + z 13 + game time.
  Debug hooks: `__history.BE`, `beStep()`, `beamMesh()`.
Checked: an enchanting table (1425 58 -1953) and a bell (1468 67 -1993) found and built; the book open with its
pages, the bell's shape, a two-colour beam drawn on their own (the pane was hidden, so not in the world). Not done:
conduits, end gateway beams, decorated pots wobbling, the creaking heart, spawners' spinning mob, the enchanting
book's exact turn rate when several players are near.

**Speed (2026-11-25, owner: "the fps is not great and the building generating is slow, can we speed those up my
frames have gone down alot"; screenshot: 6 fps in Firefox in a cherry grove on 24 May 2026 20:22 while "Building real
blocks 67%").**
- Measured (new frame timer, `__history.prof(true)` then `prof()`: ms a frame per step, and `meshes`: the time
  building pieces): at that place a frame's own work was ~3.5 ms (render 1.8, `animateAtlases` 1.5, the rest ~0) and
  the GPU ~1.5 ms at 700 x 680, but each piece's mesh took 87 ms on average (166 at most) on the page's thread, one
  after another while pieces load: that's the stutter.
- `map3d.blockMeshes` rewritten: typed arrays sized by a counting pass instead of growing arrays, chunks sorted by
  number instead of 75,000 text keys, each block kind's tests (geometry, glowing, chest) worked out once instead of a
  regular expression a face, no small arrays a corner. Same output (checked in Node against the old builder on a
  51,505-face piece: every chunk's triangles, tops, walkable tops equal; only the chunks' order differs). In the
  page at the same place: 25 ms on average, 42 at most; 47 pieces built in 40 s where 13 were before.
- **Next (not done; paused by the owner):** build pieces in a Web Worker (the builder without three.js in its own
  module, shared by `map3d.js` and the worker; the server's static list in `live.py` to serve both files), so
  loading never stalls a frame; then look at `animateAtlases` (1.5 ms a frame) and at Firefox's own speed (the
  owner's 6 fps was in Firefox; checks here were in the app's browser). The server's own building of pieces
  (Python, `blockmesh`) wasn't measured yet.

**Gap audit 2 (2026-11-30, Fable, read-only).** What still visibly differs, most noticed first: (1) caves only in the
free camera (following or reliving a player underground shows no cave faces); (2) mobs and players ignore local light
(dark tunnels); (3) no falling rain or snow; (4) display entities dropped (text / item / block displays); (5) no
scoreboard sidebar, below-name scores or team colours; (6) name plates are page labels, not the game's; (7) the hand's
dip on an item change (already there, see round 54); (8) blindness, darkness, night vision do nothing; (9) no block
outline or attack indicator in Relive; (10) shelves' items, pots' sherds, campfires' food not shown; (11) no lava or
powder snow fog; (12) tropical fish colours made up. Not visual: no sound at all.

**Inventory icons (2026-11-30, owner: "also bed and deepslate ui in inventory is wrong").** Block items were their side
texture, flat; beds had no picture (their name). Now `Look.item_model` gives an item's block-model faces through its
item definition (a model, or a composite: a bed's head and foot, the foot a block on) and its model's "gui" display;
`/api/itemmodel/<layer>/<item>`; the page (`itemModelIcon`) draws it once as ItemRenderer does in the GUI (turned,
moved, scaled over its 16 x 16 slot, the two inventory lights and 0.4 all round), and every slot with that item
takes the picture. A side with an overlay (grass) is drawn as the side, then the overlay in the grass colour.
Checked: cobbled deepslate, white and red beds, oak stairs, grass block, oak log, fence, slab as the game's icons;
a sword and a torch keep their pictures. Not done: other items drawn by the game's code (chests, heads, shields'
patterns are already done).

**Fancy graphics and the hand (2026-11-30, owner: "graphics options are broken"; "im not sure why the water is
going through the shield etc or hand").**
- Fancy / Ultra were half as bright as Off looking at a hillside (average 54 against 113): the lit material's walls
  took their light from the sky light's ground half, dark brown, so a wall got a fifth of a top's light (the game:
  0.6 / 0.8). Now the ground half is the sky's colour at 0.77 and the sun gentler (1.15; the sky light x 1.855): tops
  1 in the sun and 0.65 in shade, walls 0.58-0.68, undersides 0.5; the gain 1.1 (film 1.57). Measured: a hillside 108
  against Off's 113, from above 68 against 88 (the sun's shadows). Mobs and players (always the lit material) shaded
  the same way.
- The hand and what it holds were drawn "on top" with no depth test, but water and glass (drawn after, see-through)
  still went over them. Now `renderFrame` draws the world, clears the depth and draws the hand's layer (2) alone, as
  the game's renderItemInHand; its parts hide each other again, unfogged. Checked: a test box in the hand group over
  water.

**Round 55 (2026-11-30, owner: "go ahead"; then "some head movements are not right", "even after preparing ahead
its still showing me the ungenerated pieces, limit everything when watching through a player by the render distance of
the server", "make the ui transparent when playing and back to normal when paused").**
- Heads: three.js turned the head first and pitched it about the body's axis, so a head looking down while turned
  from the body rolled sideways (34 degrees at 60 turned, 40 down). Now pitch first, then the turn (ModelPart's Z Y X,
  as the arms already were).
- Caves (gap audit 2, 1): also for the player relived or spectated when they're under the ground with little sky
  light at their eyes (7 or less: under a tree or an overhang they still see the sky); the pieces round their eyes.
  Fixed: a new cave piece's build-in line used an undefined name (`old`), so every cave piece was dropped empty.
- Mobs and players lit by where they are (gap audit 2, 2; EntityRenderer.getPackedLightCoords): `/api/lightat`
  (`BackupWorld.lights_at`, chunks read straight from the region file, the last 96 kept) gives the backup's light at
  their eyes, in batches; the page's light map (the block shader's, in JS) relative to the open sky now multiplies
  their colour (mobs: shared materials in steps, finer in the dark; players: their own). With no sky there, the cave
  faces' least light (6), as the walls round them.
- Watching through a player (Spectate, Relive): the server's render distance (server.properties view-distance:
  `world_settings` "view_distance"; 10 where unknown): the real-block pieces within it round them, the fog ending there
  (FogRenderer: from the distance less a tenth, 4 to 64), the low-detail terrain hidden. Relive's fog uses it too.
- The panels see-through (35%) while it plays, normal when paused or under the mouse.
- Why prepared pieces were built again: `blockmesh.VERSION` 17 and 18 (rounds 47 and 48) and `EXACT_SUFFIX` 44-47
  (rounds 49-52) made the prepared pieces and full-detail recordings out of date; Prepare ahead again builds them.
Checked: the render distance read (14 and 12 in the two backups); Spectate at the owner's moment: fog 202 to 224; the
light endpoint (surface 15 / 9, underground 0 / 0); a test zombie bright on the surface, dim and warm underground; the
panels at 35% while playing; the heads' maths. Not seen: the heads in that recording (its full detail was being read
again), caves while reliving.

**Round 54 (2026-11-30, owner: "go"; from gap audit 2: 3, 7, 8, 11).**
- Falling rain and snow (WeatherEffectRenderer): every column within 10 blocks open to the sky (its top from the
  pieces) gets a sheet facing you from its top (or 10 below you) to 10 above, faded towards the edge ((1 - d^2) / 2 +
  1/2 of the rain level); rain sliding fast (`environment/rain`), snow drifting (`environment/snow`). Snow where the
  biome where you are is cold enough (`BIOME_TEMP` < 0.15, 0.05 less a 40 blocks above y 80); none in dry biomes
  (deserts, savannas, badlands). The rain level from the recording, as the splashes.
- Fog (FogRenderer, first person): in lava orange, a block (5 with fire resistance); in powder snow white, 2 blocks;
  blindness black, 5 blocks (opening up in its last second); darkness 15 blocks as it fades in and out (22 ticks).
  `effectNow` gives an effect's level, time since it started and time left (nausea uses it too).
- Night vision: the block shader's light colour scaled towards its brightest channel (LightTexture; `uNight`),
  flickering in its last 10 seconds.
- The hand after an item change rises no faster than the attack strength cubed (20 / the item's attack speed ticks:
  swords 1.6, axes 0.8-1, pickaxes 1.2...), as ItemInHandRenderer.tick.
Checked: rain (365 sheets) and snow round the village, by eye; night vision at night (average brightness 25 to 64,
daylight 61). Not seen: the fogs and the hand (they show while reliving). Not done: the precipitation is the camera's
biome for every column (the game: each column's own).

**Round 53 (2026-11-30, owner: "continue").**
- First person: the view's angle as AbstractClientPlayer.getFieldOfViewModifier: (movement speed / walking speed + 1)
  / 2, the speed with its modifiers from the recorded effects (each multiplying the total): sprinting x 1.3, Speed
  +20% a level, Slowness -15% a level (sprinting alone gives the 1.15 used before; Speed II sprinting 1.48).
- Rabbits' hops (entity event 1) kick up a bit of the block under them (Rabbit.handleEntityEvent:
  spawnSprintParticle); the sprint dust is one function for players and rabbits (`sprintDust`).
- In bed (InBedChatScreen): the chat open beside Leave Bed: older lines too, not fading (the last 20), and the box to
  type in across the bottom with its cursor blinking.
Checked: a rabbit's hop on the ground: its dust. Not seen: the angle and the chat in bed (they show while reliving;
none was loaded). Not done: baby pets sitting (the sitting poses are the grown models'), decorated pots wobbling.

**Skins' arms (2026-11-30, owner: "can you fix the skins too, some people are too skinny, use the correct model";
then "Yes, follow the picture").** The viewer took thin or wide arms from each skin's model flag (Mojang's profile and
the recordings' texture property), as the game does. Checked against every skin picture kept (17): all agree but
MEZTKING's (`bfedb233`, and his current one at Mojang): flagged slim, drawn for wide arms (the game draws him thin,
its sleeves cut to 3 pixels). Owner's choice: follow the picture. `playerFigure` now gives thin arms only when the
picture's right-arm outer columns (x 54-55, y 20-31) are empty (`skinDrawnWide`). Also fixed: the figure didn't keep
which arms it has, so the first-person arm was always wide (`F.slim` now set). Armour stays wide as in the game.
Checked: the page's test of the 17 pictures equals the one done separately; MEZTKING wide (4 pixels), Vakirath and
D_HumanCrafter thin (3) in the viewer.

**Round 52 (2026-11-30, owner: "go ahead").**
- Glowing eyes were missing on spiders and cave spiders, endermen, phantoms and breezes (their EyesLayer): now drawn
  full bright over the model (`MOB_EYES`; before 26.x the spider's and phantom's pictures had no folder: tried too).
- Creakings: their eyes glow only while active (entity data 17: "cac"); hit while their heart protects them (entity
  event 66) they flinch (CREAKING_INVULNERABLE); crumbling away (18: "ctd") they play CREAKING_DEATH.
- Armadillos rolled up and scared peek out (entity event 64: ARMADILLO_PEEK, the baby's too).
- `EXACT_SUFFIX` 47.
Checked: test mobs: a spider's red eyes, an enderman's purple, a phantom's green, an active creaking's orange; the
creaking's data read in a test. Not seen: the creaking's flinch and crumbling, the armadillo's peek (none in the
recordings read).

**Round 51 (2026-11-30, owner: "keep going"; "i will test these later").**
- A mount's hearts (Gui.renderVehicleHealth): riding a living mount, its hearts (`heart/vehicle_*`) in place of food,
  rows of 10 going up, at most 30. `paths` keeps who's ridden ("rv": the mount's label), mounts' health ("mh", their
  entity data 9) and most health ("mmh", the max_health attribute: `attributes_of` reads any attributes, `scale_of`
  is built on it); where not recorded, the kind's usual most health. `MOUNTS` lists the living mounts.
- The jump bar: riding a horse, donkey, mule, skeleton or zombie horse, or camel, the jump bar's background in place
  of the experience bar (Gui's contextual bar; the charge is the rider's key, not recorded, so it's empty).
- End gateways' beams: a gateway's block event 1 (something went through) is kept ("gw" [x, y, z]); for its 40-tick
  cooldown the page draws TheEndGatewayRenderer's beam: purple, 0.15 across (glow 0.175), sin(progress x pi) x 50
  blocks each way, `end_gateway_beam` sliding.
- Nausea's spin now falls in the effect's last 3 seconds (endsWithin(60)): the time it started is the first effects
  event carrying the same start.
- `EXACT_SUFFIX` 46.
Checked: a gateway's beam at its height (50 each way, half way through), the attributes read in a test. Not seen: the
mount's hearts and the jump bar (the HUD shows while reliving a recording; none was loaded in this check). Not done:
decorated pots wobbling when hit (the pot is in the block's mesh).

**Round 50 (2026-11-30, owner: "go").**
- The world border from recordings: `protocol.PACKETS` has initialize_border, set_border_center, set_border_size and
  set_border_lerp_size, their ids taken from the game's own reports for every bundled version (1.21.10 to 26.3; the
  ids already bundled checked equal) into `assets/protocols.json`. `paths` keeps the border in the world rows
  ("border" [x, z, from, to, ticks, dimension]). The size moving is counted in ticks (26.x's MovingBorderExtent has no
  millisecond clock; 1.21.x's jars are obfuscated, taken as the same since 1.21.9). The page (`recordedBorder`) uses
  it in that dimension over the backup's: the size between the two by the ticks gone, the walls green while growing,
  red while shrinking (WorldBorder.Status), else blue. `EXACT_SUFFIX` 45.
- Blue wither skulls: a skull's "dangerous" flag (entity data 8: "wsd") picks `entity/wither/wither_invulnerable`.
- The portal's wobble (first person): GameRenderer's spin, squeezing the view across a slanted axis (0, 0.71, 0.71)
  turning 20 degrees a tick (7 under nausea) by (5 / (s^2 + 5) - s x 0.04)^2; the spin from standing in a portal
  (round 45) and from nausea (+1/150 a tick). Not done: nausea easing off in its last 3 seconds.
Checked: a shrinking border's red walls (size 46.7 of 60 to 20, a third of the way); the border packets read in a test
for 26.3, their ids for all versions. Not seen: the wobble (no first-person moment in a portal or with nausea tried).

**Round 49 (2026-11-30, owner: "continue"; leftovers from recordings).**
- Wither skulls in flight: WitherSkullRenderer's head box (texOffs 0, 35 of the 64 x 64 `entity/wither/wither`),
  sitting on its place and facing its flight (was not drawn). Not done: the blue "dangerous" skull.
- Lingering potions' and dragons' breath clouds (were skipped): `paths` keeps each cloud ("aec" [x, y, z] when it
  appears, "aecr" its radius, "aecw" waiting to start, "aecp" its particle [name, ARGB], "aecx" gone); the entity data
  reader now reads one particle (serializer 16) and optional block positions (packed 26 / 12 / 26 bits).
  `EXACT_SUFFIX` 44. The page (`ambClouds`, AreaEffectCloud.tick): each tick pi r^2 particles (2 while waiting, in 0.2)
  at random in its circle: a potion's swirls in its colour, barely moving; dragon's breath purple, drifting.
- End crystals' beams (healing the dragon): "cbt", the block an end crystal's beam points at (its entity data 8), from
  `mob_anim`; the page (`crystalBeamsStep`, EnderDragonRenderer.renderCrystalBeam) draws the 8-sided tube from that
  block's middle (0.2 of the width, dark) to the crystal's glass (full, bright), `entity/end_crystal/end_crystal_beam`
  along it once per 32 blocks, sliding.
Checked: a red potion cloud (33 particles a tick with a dragon's breath cloud), a beam from a block to a crystal, a
wither skull's face leading its flight; the entity-data reading in a test. None of these are in the owner's 5
recordings read so far. Not done: the gateway's beam, the world border moving, the portal's wobble.

**Round 48 (2026-11-30, owner: "continue"; leftovers).**
- Heads and skulls on the floor were turned to the nearest quarter; the game turns them in 16 steps of 22.5 degrees.
  `turn_quads` turns a model's quads round the block's middle by any angle, as a blockstate's y rotation does
  (checked: at 90 degrees the same quads, corners and pictures, as the jar's own rotation).
- Dragon heads were left out (no block model). "be,dragonhead,<degrees>,<wall facing>,<powered>": the page draws the
  jar's DRAGON_SKULL (0.75 scale) with `entity/enderdragon/dragon` as SkullBlockRenderer places it (on a wall a
  quarter block out and up), the jaw a little open (0.2) and snapping while powered.
- Trial spawners: TrialSpawnerState's particles by state: waiting for players / for its reward / ejecting it, small
  flames (half the ticks); active, smoke and a flame; cooldown, smoke inside and a puff of 20-23 on its top every 20
  ticks; ominous ones soul flames.
- The conduit's wind (two boxes, 16 and 14 pixels, the inner turned over; laid one of three ways, 66 ticks each, the
  second with the upright picture; 22 frames of 3 ticks) and its closed eye (open only while hunting).
- `blockmesh.VERSION` 18.
Checked: dragon heads facing south and west, an active conduit with its wind and closed eye, each trial spawner state's
particles while playing. Not done: wither skulls in flight (no model of their own extracted), the gateway's beam.

**Round 47 (2026-11-30, owner: "continue"; leftovers: blocks drawn as nothing).**
- End portals and end gateways were left out (no block model). `ambient_code` gives "be,endportal" / "be,gateway"
  and `Look.info` keeps them (no quads); the page draws them with the game's rendertype_end_portal shader (the End
  sky's picture times the first colour, then the portal's picture in 15 layers, 16 for a gateway, each turned,
  scaled and sliding with GameTime, through the screen): a portal's top at 0.75 and underside at 0.375, a gateway a
  cube. The picture is `entity/end_portal/end_portal.png` in 26.3, `entity/end_portal.png` before.
- Conduits were left out too. Now the shell (ConduitRenderer's SHELL, 6 pixels, `entity/conduit/base`) is in the
  block's mesh; an active conduit (`conduit_active`, ConduitBlockEntity.updateShape: water in the 3 x 3 x 3 round it
  and at least 16 prismarine / prismarine bricks / dark prismarine / sea lanterns on the three rings) has "be,conduit":
  the page draws its cage (8 pixels, bobbing, turning round the (0.5, 1, 0.5) axis) and its open eye facing you.
- Spawners: smoke and a flame at a random place in the block every tick while a player is within 16 blocks
  (BaseSpawner.clientTick).
- `blockmesh.VERSION` 17.
Checked: a test portal of 3 x 3 (the starfield, teal specks fixed to the screen), a gateway, an active conduit (cage and
eye), a spawner's flame and smoke while playing. None of these are in the owner's backups (the Ledger's two conduits
were items picked up). Not done: the conduit's wind and its closed eye (hunting), the gateway's beam, trial spawners'
flames, the dragon head (no model extracted).

**Chests, coordinates, the ring round the view (2026-11-29, owner: "chunk radius around the viewer shuold be already
made, theres no way to go to cords or see cords, so add that please. chests are wrong.").**
- Chests: our stand-in had its faces' pictures turned the wrong ways. Now `blockmesh._chest_quads` builds them from
  the game's ChestModel boxes (bottom, lid, latch; single, and a double chest's left / right halves with their own
  pictures `entity/chest/<kind>[_left|_right]`, copper's stages too), unwrapped as the game unwraps a box
  (`box_faces`, the same unwrap the viewer's mob models use) and turned to face their way. `blockmesh.VERSION` 16.
- Coordinates: the panel shows where you're looking (or are, in free camera / reliving): block, chunk and facing;
  "Go to" takes `x y z`, or `x z` (onto the ground there); F3 shows the game's coordinates lines (XYZ, Block,
  Chunk, Facing, Dimension) in its lettering.
- The ring round the view: once the pieces in view are built, the pieces round them (the block distance and one
  more) are asked for in the background, two at a time, so moving on finds them built (checked: 68 pieces warmed
  after a jump).

**Beds (2026-11-29, owner: "Yes, look into them": the white and blue squares on the grass near the village).**
- They were beds, two things wrong at once. (1) Drawn as wool boxes: our stand-in for beds was used before the jar's
  own model, and before 26.2 beds have no block model (BedRenderer draws them from `entity/bed/<colour>.png`). Now
  `Look.info` uses the jar's model first (26.2+ has real ones for beds and signs) and our stand-in only where the
  game's model has no shape (chests, banners, heads, older beds...); the stand-in for older beds (`BED_OLD`) has 26.2's
  bed model's shape (bed, two legs a half) with every face cut from the old picture, the regions found by matching
  each face's pixels (checked: the colour at 5 points on all 15 faces of head and foot, two ways round, equal to
  26.3's model). `blockmesh.VERSION` 15 (pieces built again). (2) Beds where there were none: a moment before a
  backup is the backup with the Ledger's later changes undone (the first change after the moment says what was
  there); a bed's placement is logged at one half only, and the other half's first entry is its removal ("was"
  that half), so every bed put down after the moment (spawn points on travels) came back as a stray half.
  `ledger.patches` now pairs two-part blocks (`_partner`: beds' head / foot, doors' and tall plants' upper / lower
  halves): a half whose other half was placed at or before its first entry wasn't there before; replaying forward, a
  placement brings its other half too. The query reaches a block past the chunks (a half over the edge).
Checked: in the November backup's Ledger round the village (50,569 changes, 23,605 blocks restored at 24 May) only 174
blocks differ from before, all bed and door halves that were wrongly restored; the field near the village without
the stray beds; beds drawn as beds.

**One texture atlas a backup (2026-11-29, owner: "continue"; speed).** Every piece used to get its own atlas,
built on the page (30-110 ms each, a long freeze the first time; 27 atlases at the cherry grove). Now `map3d`'s
`sharedAtlas` (32 x 32 cells of 64 pixels: 1024 textures, 2048 pixels) a backup and jar (`pieceAtlas` in the page):
`addToAtlas` draws only the textures a piece brings that aren't there yet (one piece at a time, as pieces load side by
side), then the piece's texture numbers in its block infos are mapped to the shared cells before its faces are built,
so the faces are as before. More than 1024 textures in a backup: that piece gets its own atlas as before. `newAtlas`
and `drawCell` are shared by both kinds; animated textures are added to the shared atlas's list as they come.
Checked at the cherry grove (24 May 2026, 20:22): 26 pieces, one atlas (was one each); 3 long frames in the whole
load (the first the set-up); the same picture with the old per-piece atlases (`window.__mcsmOwnAtlas = true` before
loading, for comparing). Seen while checking, not from this change (the same with the old atlases): small white and
blue squares on the grass near the village.

**Any world: hardcore and the world border (2026-11-27, owner: "have it set up so any world imported can run it
without gaps").**
- `history.world_settings(root, world)`: a backup's hardcore flag and difficulty (26.x: level.dat's
  `difficulty_settings`; before: `Data.hardcore`, `Data.Difficulty`; else `server.properties`) and its world border a
  dimension (26.x: `dimensions/<ns>/<dim>/data/minecraft/world_border.dat`; before: level.dat's `Border*`, the
  Nether's centre at an eighth). `/api/world/<layer>`.
- Page (`worldSet`, per backup shown): hardcore worlds get the game's hardcore hearts (every kind: plain, poisoned,
  withered, frozen, absorbing, their containers and blinking) and the hardcore death screen ("Game Over!", Spectate
  World in place of Respawn). `borderStep` (WorldBorderRenderer): the border's walls with `misc/forcefield`, blue,
  added on, sliding, within 192 blocks, (1 - distance / 192)^4 strong.
Checked: this world's settings (not hardcore, hard, the default border); a test border 10 blocks away (the
forcefield wall); hardcore hearts and the hardcore death screen with the flag set. Not done: a border moving
(growing or shrinking: green / red, its lerp), recordings' own border packets.

**Round 46 (2026-11-26, owner: "Keep going"; rare leftovers).**
- Fireworks: star (2) and creeper-face (3) explosions as FireworkParticles.Starter.createParticleShape (the game's
  outlines, 3 copies turned 0.34 pi apart, 0.034 pi for a creeper face, mirrored), not large balls.
- Evoker fangs: `paths` keeps each one appearing ("fang" [x, y, z], in the order made; they're skipped as entities).
  `EXACT_SUFFIX` 43. The page (`fangsStep`): each bites after its warm-up (the n-th made in a tick, n ticks later, as
  the evoker's line), then EvokerFangsRenderer / EvokerFangsModel over 22 ticks (jaws rising and snapping, shrinking
  at the end), with the jar's EVOKER_FANGS model. Search lines for fangs.
- Shulker bullets and llama spit drawn with their own models (SHULKER_BULLET, spinning, half size; LLAMA_SPIT), not
  left out.
- Not done: wither skulls (no model of their own was extracted), lingering potion clouds (skipped as entities; they'd
  need their radius and colour), the end crystal's beam, conduits, end gateways, decorated pots, the creaking heart;
  hardcore's title (this world isn't hardcore). One shared texture atlas: each piece's faces are built for its own
  atlas grid (N), so sharing needs the server to keep one texture list a layer.
Checked: a test line of fangs opening and closing.

**Round 45 (2026-11-26, owner: "Keep going"; the more common of the small leftovers).**
- Durability bars: `paths` keeps items' `damage` / `max_damage` components (in their looks) and the hotbar's
  "hb" events carry [damage, max or None]; the page's hotbar draws ItemStack's bar (13 wide, round(13 - damage x 13
  / max), its colour hsv((max - damage) / max / 3, 1, 1), over a black 13 x 2) under worn items; the maximum from the
  game's defaults where the recording didn't say (`maxDurability`: tools by material, armour by material and piece,
  bows, shields, elytras...). `EXACT_SUFFIX` 42.
- Absorption: the player's data 17 (a float): "abs"; Gui.renderHearts' golden hearts (`heart/absorbing_*`) after
  the ten, rows of ten going up, each row nearer as they stack (max(10 - (rows - 2), 3)); the armour row above them.
- Spawners: `heads.spawners_in_tile` (each mob_spawner's SpawnData.entity.id), `/api/spawners/...`; the page draws
  that mob in the cage as SpawnerRenderer (0.53125 over its largest size when that's over 1, 0.4 up, turned, 0.2
  down, tilted 30 degrees), turning (1000 / (delay + 200) x 10 degrees a tick, the delay taken as 400) while a player
  is within 16 blocks.
- The nether portal's overlay (first person): standing in a portal (the block at their eyes), the spinning effect
  grows 0.0125 a tick and falls 0.05 a tick outside (LocalPlayer); Gui.renderPortalOverlay's picture of the portal
  (moving) over the screen at its alpha (a^4 x 0.8 + 0.2 until full).
Checked: 8 spawners found in the May backup (zombie, skeleton, spider, cave spider); a test zombie spawner (the mob
small, tilted, in the cage); the hotbar with worn items (a bar from the real recording too) and 6 absorption points
(3 golden hearts above, the armour moved up). Not seen: the portal overlay (no first-person moment in a portal
tried). Not done: the portal's view wobble (nausea-like), spawners' flames and smoke, trial spawners.

**Relive like a video (2026-11-26, owner: "also you should be able to pause the relives or go forwards or back like a
video/movie").** A memory played only from start to end. Now a bar in the bottom black band (`#rlCtl`, shown while
the mouse moves or it's paused): play / pause, -5 s / +5 s, a seek bar over the whole memory, the time (elapsed /
length), speed 0.25x-4x. Keys as in video players: Space or K pause, Left / Right 5 s, J / L 10 s, comma / full stop
one tick (pausing), Home / End. `reliveSeek` (seeking from the fade in or out goes straight into the memory),
`relivePause`, `reliveUi`; once the controls are used the memory stops at its end instead of fading out (play
there: from the start again), and the slow-down round the key moment is off. Checked: every control and key (the
time held still while paused, each jump landing where it should).

**The game's lettering on screen (2026-11-26, owner: "Keep going").** `mcsm/mcfont.py` turns the jar's
`textures/font/ascii.png` and its character table (`font/include/default.json`) into a TrueType font (each lit pixel
a square, 128 units a font pixel, advances as the game measures them, ascent 7, lines 9; 1-, 2- and 4-bit PNGs read
too: the font picture is 1-bit with a palette), made once into the cache and served as `/gamefont.ttf`. The page's
game text (chat, action bar, titles, boss bars, item names, the death screen, toasts, its buttons) uses it as
"mcsm game". Checked: the browser takes the font (a malformed one is refused) and draws the game's letters.

**Signs in the game's font (2026-11-26, owner: "signboards are wierd"; screenshot: sign text in big bold capitals,
running over the boards).** The page asked the browser for a font named "Minecraft"; a fan-made one installed on
the owner's PC (capitals only) drew the text, bigger than the game's. Now `signTextMesh` draws with the game's own
lettering (`mcFont`: `textures/font/ascii.png` from the backup's textures, each glyph's advance from its pixels as
the game measures it, a space 4; other characters in a plain font), at the game's size (8 font pixels tall, 1/96
block each on standing and wall signs), lines centred, glowing text with the game's 8-way outline; long lines run
over the board as in the game instead of being squeezed. Checked: three signs side by side (the owner's), each
line on its own board.

**The sky in every graphics mode (2026-11-26, owner: "this is what i see its not bad but the skybox is non not
there", then "nevermind its the theme that affected it": 44-48 fps now in the app's window, was 6).** With Graphics
Off the Overworld showed only the page's background colour, which follows the page's theme (dark: near black by
day). Now `skyStep` shows the sky (its colours, sun, moon, the game's stars) in every graphics mode, following the
camera; the far land's fog takes the sky's horizon colour in every mode. Checked in Off at 13:00, 19:00 and 23:00.

**Round 44 (2026-11-26, owner: "Keep going").**
- From the jar: each keyframed model's walk numbers (applyWalk's max speed and strength, the floats before each call
  in setupAnim): sniffer 9 / 100, armadillo 16.5 / 2.5, camel 2 / 2.5, frog 1.5 / 2.5 (swimming 1 / 2.5), copper
  golem 2 / 2.5, nautilus 2 / 3, creaking 1 / 1, baby axolotl 15 / 30 (round 43's guesses were right); BatRenderer
  picks BAT_RESTING / BAT_FLYING by `isResting`; Rabbit.handleEntityEvent 1 starts its hop; CopperGolem's data: its
  weathering, then CopperGolemState (IDLE, GETTING_ITEM, GETTING_NO_ITEM, DROPPING_ITEM, DROPPING_NO_ITEM).
- `paths`: bats' flags (16, 0x01 resting): "bres"; the copper golem's state (the index after its weathering):
  "cgs"; entity event 1 for rabbits (a hop) kept in "ee". `EXACT_SUFFIX` 41.
- Page (`kfMob`): bats hang upside down with their wings folded when resting (BAT_RESTING flips head and body);
  rabbits hop (HOP, 0.75 s after event 1) and now and then tilt their heads; copper golems walk (with an item:
  WALK_ITEM), work at chests by their state, idle now and then; nautiluses swim as they go; creakings walk and attack
  (event 4); camels' idle. Idle animations the game starts at random play at a steady pace of each mob's own
  (`kfIdle`: camel every 80-120 ticks as the game; copper golem 200-400 and rabbit 160-320 ticks, guessed).
- Fix: entity events that are moves, not particles (attacks 4, a wolf shaking 8, the golem's poppy 11 / 34, hops 1)
  no longer make villager hearts round the mob (`AMB_EE_FX`).
Checked: Vakirath's recording of 1 November: 931 bats settling to rest, 439 taking off, 28 rabbit hops (no copper
golem working a chest in it). On test mobs: a resting bat upside down, a flying one, a rabbit mid-hop, a copper
golem reaching into a chest. Not done: an armadillo peeking out of its shell, baby axolotls and foxes, the
creaking's death and hit animations, the dust a rabbit's hop kicks up.

**Round 43 (2026-11-26, owner: "Keep going").**
- `mcsm/mobanims.py`: the jar's `net/minecraft/client/animation/definitions/*` classes' static set-up run by
  `mobmodels.Interpreter`, taught AnimationDefinition.Builder (withLength, looping, addAnimation), AnimationChannel,
  Keyframe, KeyframeAnimations.degreeVec / posVec / scaleVec and the Interpolations / Targets: every keyframed
  animation (16 classes here: sniffer, armadillo, camel, breeze, warden, frog, bat, creaking, copper golem, rabbit,
  nautilus, babies...; 0.1 s). `/api/mobanims`.
- Page: `kfAdd` / `kfApply` (KeyframeAnimations.animate: the time looping or held, the keyframes either side,
  linear or Catmull-Rom (Mth.catmullrom) by the later keyframe's blending, added to the rest pose; ModelPart's
  offsetRotation / offsetPos / offsetScale), `kfWalk` (applyWalk: the time from the distance walked, the strength
  from the speed), `stateSince`. `kfMob`, as each model's setupAnim: sniffer (walk or sniff-search, dig, happy,
  sniffsniff, longsniff, stand up, from "sst"); armadillo (walk, roll up, roll out from "ast"; in its shell as
  Armadillo.ArmadilloState says: scared, rolling after 5 ticks, unrolling for 26); camel (pose 10: sit 2 s then sit
  pose; stand up 2.6 s after; walk); breeze (idle always; shoot, jump, inhale, slide by pose); warden (emerge, dig,
  roar, sniff by pose; attack (event 4), sonic boom (62); its walk kept); frog (walk; jump, croak, tongue by pose);
  bat (flying). The simplified sniffer moves of round 42 replaced. The head's recorded look kept under them.
Checked: a test sniffer digging, camel sat down, warden roaring, frog croaking, breeze shooting, bat flying,
armadillo rolling up (a moment gives the same pose each time: nothing builds up frame to frame). Not done: idle
animations started at random (camel idle, armadillo peek, rabbit head tilt), the copper golem's and creaking's
(they have their own code here), babies other than armadillos and camels.

**Round 42 (2026-11-26, owner: "Do the leftovers").**
- Parrots on shoulders, worked out from the jar (`Player.<clinit>`: absorption 17, score 18, DATA_SHOULDER_PARROT_LEFT
  19 and RIGHT 20, both OPTIONAL_UNSIGNED_INT; `EntityDataSerializers.<clinit>` registers it 19th, so serializer 19,
  the same since 1.21.9): `paths` "shl" / "shr" (the parrot's colour, -1 none). A player's main hand (index 15,
  serializer 42 = HUMANOID_ARM in 26.x, a VarInt; 42 doesn't exist before) is read past now, which used to stop
  the reading before the shoulders. Page: `shoulderStep` puts the parrot model in its colour on the shoulder
  (ParrotOnShoulderLayer: 0.4 out, legs folded, tail down), on the player's body so it moves with them.
- Parrots' own colours (index 20, 19 before 26.x; `PARROT_VARIANTS`) as "variant"; `VAR_TEX.parrot`.
- Armadillos and sniffers: their state (index 18, 17 before; their own enum serializers, read as their first number):
  "ast" / "sst". Page: an armadillo rolling or scared (1, 2) shows only its ball (ArmadilloModel's "cube", which was
  drawn through every armadillo's body before); a sniffer digging (5), sniffing / scenting (3, 2), searching (4),
  rising (6), happy (1): the head and body moved in simple loops (the game's keyframed animations aren't read).
- Horses rearing: the hind legs splay +-15 degrees too (AbstractEquineModel).
- `EXACT_SUFFIX` 40.
Checked: Vakirath's recording of 1 November: 44 sniffers scenting, armadillos rolled up (scared); no shoulder
parrots in it (the shoulders were checked against test data and a test parrot on D_HumanCrafter's shoulders). Not
done: keyframed animations read from the jar (breeze, camel, sniffer, armadillo exactly), the camel sitting.

**Round 41 (2026-11-26, owner: "Keep going"; the last batch of the gap audit).**
- Page: the game's stars (SkyRenderer: Java's Random with seed 10842 (`javaRandomSource`, checked against Java's
  own values), 1500 tries, squares 0.15-0.25 at 100, Matrix3f.rotateTowards then a random turn) turning with the sun
  (Y -90 degrees, X by the time of day), brightness Level.getStarBrightness (1 - (cos(t) x 2 + 0.25))^2 / 2, none in
  rain; the old made-up stars in the sky shader gone. Shown with the sky (Fancy and Ultra), Overworld only; the
  sky's sun and moon no longer in the Nether and the End. The End's sky (renderEndSky: `environment/end_sky`, 16
  across each side of a box, 40/255) in any graphics mode.
- `paths`: guardians' and elder guardians' entity data 17 (whom their beam is on): "gt" (the recorded player's
  name filled in by `history.py`, "" none). `EXACT_SUFFIX` 39. Search lines for beams.
- Page: `guardianBeamsStep` (GuardianRenderer: from its eye to the target's middle, 0.2 wide, the colour from
  (64, 32, 128) to (255, 223, 64) as the attack goes on over 80 ticks (elder: 60), the `guardian/guardian_beam`
  picture sliding and the beam turning). Iron golems offering a poppy (entity event 11) now hold the poppy
  (IronGolemFlowerLayer), crossed planes of `block/poppy` in the raised hand.
- World border: not drawn: this world's border is the default (59,999,968 across, in each dimension's
  `world_border.dat`), so the game never shows it.
Checked: the stars at midnight (Fancy); the End sky's picture (dark purple, as the game's); a test golem with its
poppy; a test guardian's beam on a test cow. Not seen in real recordings (none here had guardians attacking). Not
done: parrots on shoulders, keyframed mobs (breeze, armadillo, sniffer, camel moves), horses' hind legs rearing.

**Speed 2 (2026-11-26, owner: "continue").**
- Page: `meshcore.js` (the builder without three.js: `buildFaces`, `GLOW`, `AO_LEVEL`) shared by `map3d.js` and
  `meshworker.js`; `map3d.blockMeshesAsync` builds in a pool of module workers (1-3, the arrays sent back without
  copying), falling back to building on the page when workers can't be had; the history page's three builders
  (pieces, live chunks, caves) use it and drop a result no longer wanted. `live.py` serves the two new files. Same
  output as before (checked in Node against the original builder).
- Page: `animateAtlases(tick, renderer)` uploads only the squares that changed (`copyTextureToTexture`, mipmaps made
  once an atlas after the last square) instead of re-uploading every whole atlas (27 of them here, 1024-2048 px,
  mipmaps and all) on every animation step: checked pixel for pixel against a full upload; 1,051 square uploads and
  no whole ones in 5 s.
- Page: up to 3 pieces asked for at once (`REAL.flying`), not one after another.
- Server: `world3d` builds pieces in a process pool (`_build_job`, up to 4 processes, each opening the jar once;
  `BuildWorld.processes`, set by the history viewer only; in-process when the pool fails, `POOL_ERRORS` says why);
  moment pieces 4 at a time (were 2). Measured: 4 pieces one after another 50k faces/s, at once 250k faces/s.
- Measured on this PC: a piece used to block the page 87 ms on average (166 at most); now its arrays are made in a
  worker and only the meshes are made on the page. The GPU draws the whole 3.3 million triangle scene in ~2 ms at
  1880 x 1000. Long pauses seen while the browser pane was hidden were the hidden page's throttling (one frame a
  second doing a second's work), not drawing.
- Not done: one shared atlas for all pieces (each piece's texture list differs, so there's an atlas per piece; one
  would save memory and uploads); measuring in Firefox itself (the app's window), which these checks couldn't.

**Round 40 (2026-11-25, owner: "Keep going"; audit: client particles and screens).**
- `paths`: animate actions 4 / 5 (critical hit, magic critical hit) on any player or mob: "cr" (on whom).
  `EXACT_SUFFIX` 38. Search lines for crits.
- `history`: `/api/advancements` (`read_advancements`: the jar's `data/minecraft/advancement/**.json` displays,
  {title key: [icon item, frame]}).
- `map3d`: each piece keeps `ups` (blocks with a top showing, by column: [y, name, ...]) for what's walked on.
- Page particles (`ambPlayers`, in the particle tick): sprint dust (Entity.spawnSprintParticle: sprinting, not
  swimming, on the block at y - 0.2 with its top showing; TerrainParticle with a quarter-size piece of the block's
  picture, `AMB_PARTICLE_TEX` for blocks whose particle picture is another's (grass -> dirt), colour 0.6, gravity
  0.04); crumbs (LivingEntity.spawnItemParticles while eating: every 4 ticks once 21.875% of the use time is past,
  5 BreakingItemParticles at the mouth, turned by their look; none for drinks); crits (`ambCrits`: "cr" makes a
  3-tick emitter, 16 tries a tick in the unit ball, CritParticle: friction 0.7, gravity 0.5, colour 0.6-0.9;
  enchanted_hit tinted 0.3 / 0.8). `ambPieces` draws 4 random pieces of a block's or an item's picture into the
  particle atlas.
- Page screens (`screensStep`, Relive): `deathAt` (the last "d" until an "hp" over 0; the "sm" death message naming
  them within 2 s) and #mcDeath (DeathScreen's gradient, title at 2x, message, score only with "xp", buttons
  disabled for 20 ticks); `sleepTimer` (pose 2: Player.sleepCounter to 100, then 100-110 waking) and #mcSleep
  (0x101020 at 220/255 x f, the Leave Bed button); #mcToasts (an "sm" chat.type.advancement.* naming them:
  ToastManager timing 600 / 5000 / 600 ms, up to 5, the toast/advancement sprite, header colour 0xFFFF00 or 0xFF88FF
  for challenges, the icon from `/api/advancements`). Debug hooks: `relive()`, `screensStep()`, `groundBlock()`,
  `ambPlayers()`, `ambCrits()`.
Checked: Vakirath's "Eye Spy" on 1 November 2026 18:14 as a toast (icon, yellow header, name); the death screen and
the bed's darkness with test events (texts from the game's language file); 426,000 walkable tops kept in 26 pieces.
No crits in the two recordings read; the dust and crumbs not seen on screen (the pane was mostly hidden). Not done:
the hardcore title, the chat box beside Leave Bed, recipe and tutorial toasts.

