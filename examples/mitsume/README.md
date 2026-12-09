# Moonwell Passage

Moonwell Passage is a 24-screen extension for the English T-Eng1.01 revision of Mitsume ga Tooru. It joins the opening of Stage 1 to the original second section through the Hillside Outskirts, Reservoir Tunnels, and Warden Courtyard. The Trials revision uses the cartridge’s terrain and enemy graphics with newly arranged maps, a shielded sentry, and an original boss sprite.

## Play

Apply the BPS patch to the original T-Eng1.01 .nes. At the title screen press Start, then hold Select during the fade to begin at the hillside. A normal Start begins the original opening. Moonstep becomes available in the reservoir. Tap A again in the air for one additional jump per landing.

Use the mid-stage terraces and the spillway to change height. The bronze sentry in the courtyard guards the approach from the west. Clear its position from above or attack from behind. The Gate Warden opens with arcing shots. When its first ward appears, use Moonstep on the east side of the arena. For the next ward, return west and use Moonstep again. Defeating it opens the campaign exit.

## Build and review in StreaksNES

In **Games**, open the original ROM. Studio recognizes the supported version automatically. **Build extension** adds the default stage or the layout under **Edit stage**. Use **Play extension** to jump into the new section or **Download patch** to save the BPS. **Test extension** tries jump timing variants, verifies a clear from power-on, and checks gameplay shortcuts on Trials builds. Expand **Stage map** for native tiles, collision, and spawns, or **Use a recorded replay** to check your own run.

```sh
python -m forge extend-mitsume game.nes out
python -m forge verify-adapter mitsume --rom game.nes
python -m forge complete-stage out/Mitsume-Extended.nes out/completion.json --profile mitsume
python -m forge review-adapter mitsume --rom game.nes --target out/Mitsume-Extended.nes --replay out/completion.json
```

The review command emits concise JSON for automation. Omit `--target` for map findings only. Use `--stage` with an edited manifest and `--replay` with the matching completion trace. A gameplay check replays the original controller inputs up to the encounter and then changes the input strategy. A shortcut that clears its test condition is flagged for review. A reference replay that ends early is marked incomplete.

The manifest contains three groups of nine rows. Each starts with eight terrain rows of 64 space-separated hexadecimal metatile IDs. Keep the eighth terrain row all `00` for the HUD. The ninth row uses `.` for empty, `t` for crawler, `s` for spider, `j` for hopper, `w` for totem, `g` for shielded sentry, and `b` for the Warden. Put a single Warden on the last courtyard screen.

The `revision` field selects the engine. The earlier Moonwell Passage, Moonwell Gardens, and Lantern Lane manifests still build with their original settings. Rebuild the Trials engine after an assembly change with `asm6f trials-engine.asm trials-engine.bin`. To regenerate `warden.chr`, run `python warden_art.py` with Pillow. A normal Studio build uses both compiled assets.
