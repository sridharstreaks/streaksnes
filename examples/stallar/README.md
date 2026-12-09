# Stallar binary ROM proof

Stallar is a scrolling MMC3 platformer by Wendel Scardua. Use the author's **0.1.0** release. [Download the original Stallar ROM](https://github.com/wendelscardua/stallar/releases/tag/0.1.0)

Studio matches the following SHA-256.

```text
b5584e142db178fc356b70d635cb290f250a85569461b5915969617740c551f0
```

## Build and play in Studio

1. Choose **Adapters → Stallar** and open the original ROM.
2. Edit the 15-row **Ridge Crossing** section or leave the example layout in place. Keep the connecting columns flat and use 8–32 columns.
3. Select **Build extension**. Export the built ROM, BPS patch, or build receipt. **Jump to Ridge Crossing** starts the example build at the verified replay checkpoint. **Play from title** works with edited layouts.
4. Select **Verify shipped proof** to replay the original ROM and the Ridge Crossing example. Node.js is required for the jump and replays.

The base and extended replays verify identical opening-screen checks before the extension. The target replay verifies the new section, the player crossing its gap, and resumption of the original course. The proof ends in the resumed course. Arbitrary map edits require their own replay.

```sh
python3 -m forge identify-adapter stallar.nes
python3 -m forge extend-stallar stallar.nes build/stallar
python3 -m forge verify-adapter stallar --rom stallar.nes
```

## Trace the loader in Mesen

Set `STREAKSNES_MESEN` to the [Mesen 2 executable](https://github.com/SourMesen/Mesen2/releases), put it on PATH, or pass `--mesen` on the command line. The bundled Lua script is tested with Mesen 2.1.1 on Linux.

```sh
python3 -m forge mesen-trace stallar.nes build/stallar/base-trace.json --spec examples/stallar/mesen-crossing.json
python3 -m forge mesen-trace build/stallar/Stallar-Extended.nes build/stallar/target-trace.json --spec examples/stallar/mesen-crossing.json
```

The same settings can be imported in **ROM Lab → Mesen runtime trace**. Mesen starts from power-on, drives the specified controller masks, clears its access counters at the trace window, and samples internal CPU RAM. The trace reports physical PRG offsets and file offsets so reads stay attributable to the correct bank.

The opening pointer at PRG offset `$1363` selects `$866A` in the original. The adapter relocates the opening to `$9600` in the same bank and appends the authored columns, retaining all 60 original columns and object records. The new section occupies PRG offsets `$19DF–$1AE0`. With the example trace settings, Mesen reports reads of all 258 bytes in that span on the extended ROM and none on the original. The original section loader resumes after the added columns.

The repository ships the original Ridge Crossing manifest, replay settings, and proof traces. Build and replay verification consume the release cartridge bytes directly.

[Upstream game and credits](https://github.com/wendelscardua/stallar) · [Upstream license](https://github.com/wendelscardua/stallar/blob/main/LICENSE)
