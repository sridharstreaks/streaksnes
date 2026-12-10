# streaksnes Studio v0.5.1

streaksnes is a local studio and command-line toolkit for building original NES room games, inspecting existing cartridges, and working with Famicom Disk System files. It builds runnable cartridges, plays compatible cartridges in an integrated emulator, and exports BPS and IPS patches. The included original game, **Signal Below**, starts with two rooms. The example extension adds **Root Relay**.

## Launch Studio

Requirements are Python 3.10 or later and a modern web browser. streaksnes bundles the emulator and uses the Python standard library. Node.js 18 or later enables controller replays and the Chase stage picker. Chase builds need the [cc65 toolchain](examples/chase/README.md#build-from-source).

Open a terminal in the extracted streaksnes folder or repository checkout and run:

```sh
python3 -m forge serve --open
```

On Windows, use `py -3` in place of `python3`. The studio opens at [127.0.0.1:8765](http://127.0.0.1:8765/). If the port is busy, pass `--port 8770`.

| Workflow | In the studio |
| --- | --- |
| Create an original game | Choose **New project**. Name it, paint a room, add rooms, then select **Build & play**. Export source JSON to keep the editable project. |
| Extend Signal Below | Choose **Try an extension** in the AI workshop, review **Root Relay**, and select **Apply & build**. Use **ROM** to export the expanded game or **BPS** to patch the original. |
| Extend a streaksnes cartridge from binary | Open its `.nes` from **Open project or ROM**. streaksnes recovers the embedded editable project after a byte-for-byte rebuild check. Add or modify rooms, rebuild, and export a BPS patch against the imported ROM. |
| Inspect or edit cartridge code | In **ROM Lab**, select **Program ROM**. Disassemble a PRG offset, jump to an interrupt vector, trace static NROM paths, or import a FCEUX CDL. Select an offset to stage a byte edit and play the result. |
| Extend Chase and verify it | Open **Adapters**. Edit or import a stage manifest, then validate, build and export the ROM and BPS patch. Pick a stage from either shipped cartridge, or run the shipped proof and compare the replay reports. |
| Modify cartridge graphics | Select a CHR tile and paint its palette indices. Import or export raw `.chr` under **Raw CHR and RGB palette**. Load a 192-byte or 1,536-byte RGB `.pal` and choose four color indices for tile previews. |
| Inspect or edit disk files | In **Disk Lab**, open a headered or headerless fwNES `.fds`. Browse each side, extract a file, or replace its payload with an equal-size file. Use **Open sample disk** to try the synthetic two-sided fixture. |
| Apply or share a patch | ROM Lab and Disk Lab accept BPS and classic IPS. Use the matching base image for either format. BPS verifies source and target checksums. IPS stores offsets and replacement bytes without checksums. |

Press Enter or tap **Start** to play. Move with the arrow keys or on-screen D-pad. Recover every relay core before entering the exit. Hazards restart the current room. The project is held in memory during the session. Export source JSON before leaving a draft.

## Extract cartridge banks

The optional [cartridge extractor](third_party/nes-forge-extractor/README.md) from the-pepsi-kid's NES Forge exports raw PRG and CHR banks, grayscale tile contact sheets, and JSON with physical file offsets and SHA-256 hashes. It runs locally with Node.js.

```sh
node third_party/nes-forge-extractor/extract-cartridge.cjs examples/cartridges/signal-below.nes /tmp/streaksnes-extraction
```

## Extend an external game

streaksnes adds **Cobalt Circuit**, an original sixth stage for Shiru's public-domain NES game *Chase*. The stage follows the game's visual style and gameplay rules. The streaksnes adapter builds the base game from its independent cc65 source tree, compiles the added stage and art, and produces a verified BPS patch. The packaged [proof and rebuild instructions](examples/chase/README.md) include both cartridges, the patch, and controller replays from the title screen. Open **Games → More game tools → Choose a starting stage** and choose an original stage or **Stage 6 Cobalt Circuit**. Stage selection starts a Studio playtest from a checked controller replay and preserves the exported ROM’s original title screen. For an edited layout, select **Build extension → Play extension**. Clear the maze, wait for **WELL DONE**, then use **Verify replay → Export replay JSON**. Also export the extended ROM, since the replay is tied to its exact SHA-256.

```sh
python3 -m forge adapters
python3 -m forge identify-adapter examples/chase/proof/Chase-Base.nes
python3 -m forge verify-adapter chase
python3 -m forge replay examples/chase/proof/Chase-Cobalt-Circuit.nes examples/chase/target-replay.json
```

Replay JSON contains `version`, `rom_sha256`, `frames`, ordered `inputs`, and ordered `checks`. The runner accepts v1 input pairs of `[frame, button]`, where `null` releases the button. Studio exports v2 input pairs of `[frame, mask]`. The mask replaces the held buttons and can encode simultaneous presses. Bits 0–7 map to A, B, Select, Start, Up, Down, Left, and Right, in that order. Each checkpoint has a `frame` and `label`, plus `memory` address/byte pairs, a `nametable_sha256` over the first PPU nametable’s 960 tile bytes, or a `frame_sha256` over the rendered 256 × 240 RGB pixels in row order. A checkpoint can combine these checks. Checkpoints run before the input at that frame. Frame hashes check the render produced by the preceding emulated frame. The runner uses the bundled JSNES emulator for supported iNES cartridges without trainers and binds every run to the original ROM bytes. Browse the [example trace](examples/chase/target-replay.json) for a complete run.

## Discover routes from a ROM

```sh
python3 -m forge discover game.nes route.json --budget 32000 --depth 3600
python3 -m forge replay game.nes route.json
```

Discovery runs locally with the bundled JSNES core and needs only the cartridge. It tries controller actions from saved checkpoints, compares them with idle branches, and verifies its best replayable candidate against a fresh boot. `--budget` caps frames spent searching, including idle branches. `--depth` caps the length of a candidate route. A verified candidate reproduces its recorded screens. The game’s room and stage boundaries still need to be identified from the gameplay evidence. Discovery writes no replay if it finds no verified candidate.

## Generate a completion replay

In a Moonwell Trials build, choose **Test extension** after building. Studio searches with the local emulator, verifies the resulting controller inputs from power-on, and passes the replay to the gameplay shortcut checks. Use **Save replay** to keep the verified inputs.

```sh
python3 -m forge complete-stage out/Mitsume-Extended.nes completion.json --profile mitsume
python3 -m forge complete-stage examples/cartridges/signal-below.nes completion.json --profile signal
```

Completion profiles supply an entry, checkpoint conditions, and controller policies. The shared runner retries candidate policies from a checkpoint, counts all search frames against the budget, and verifies RAM and rendered frames on a fresh boot. The `mitsume` profile detects jump takeoffs from a Trials build’s terrain. The `signal` profile reads the active room grid to route between relay cores and exits in Forge v1 projects.

`--budget` defaults to 24,000 search frames. If the run stops, the JSON report shows the current checkpoint and the best location reached. A replay file is written only for a verified clear. This search tests a bounded set of policies, so a stopped search leaves playability unresolved.

## Extend a ROM without its source

For Mighty Final Fight (USA), the [Breakwater adapter](examples/mighty-final-fight/README.md) builds a native sixth round from the original ROM and an editable stage project. Studio can apply either the campaign patch or the quick-play patch for direct testing.

In **Games**, open the supported Mitsume ga Tooru T-Eng1.01 ROM. Build **Moonwell Passage**, then jump to its opening or export the BPS patch. The extension has three eight-screen sections, a mid-stage air jump, and a courtyard boss with an east ward and a west ward. Studio can review native collision and enemy placement and replay common shortcuts against a tested clear. See the [Mitsume build instructions](examples/mitsume/README.md).

In **Games**, open the exact Stallar 0.1.0 cartridge from the author's release. The mapper 4 adapter reads the packed level columns directly, appends **Ridge Crossing**, and exports a verified BPS patch. See the [Stallar build, replay, and tracing walkthrough](examples/stallar/README.md).

In **Games**, open Batman: The Video Game (USA) and build **Switchyard Relay**. Eight new screens and nine native encounters play between the end of the original street and the next original area. **Play extension** starts at the new area's entrance. **Test extension** searches for a no-death route and replays it from power-on. **Edit stage → Plan with AI** prepares a brief and schema for an optional draft. Studio validates, patches, and tests locally. See the [Switchyard Relay build guide](examples/batman/README.md).

For a custom Batman level, enter one brief and choose **Generate level**. Studio creates terrain, background patterns, and encounters, then verifies a clear and tests the opening wall-jump challenge before offering the BPS patch. The generator can use the configured model for one design call or run entirely locally. For an external assistant, open **Use another AI → Copy design prompt**. Give the prompt to the assistant, paste its JSON design into the same box, and choose **Generate level**. Both planners and directly supplied designs use the same revision-specific validation. The copied prompt contains the brief, supported mechanics, an example, and the schema. ROM bytes stay in Studio.

The loopback `/api/expansion-prompt` route accepts a base64 `rom` and a `brief` and returns the prompt and schema. `/api/generate-expansion` accepts the same `rom` and either a prose brief, JSON text, or a design object as `brief`. Completed builds can export a `.tmj` Tiled map with separate room, decoration, solid-terrain, and enemy-spawn layers. This export shows geometry and pacing as editable annotations for inspection. It does not import edits or contain cartridge graphics.

**ROM Lab → Mesen runtime trace** records CPU RAM samples and bank-resolved PRG access from an installed Mesen 2. Use built-in controls or import a JSON spec. This CLI example drives the controller and captures the new section loader.

```sh
python3 -m forge mesen-trace ROM.nes trace.json --spec examples/stallar/mesen-crossing.json --mesen /path/to/Mesen
```

A trace spec accepts `first_frame`, `frames` (the last frame), `sample_every`, `watches` (internal CPU RAM addresses), and `inputs` (ordered frame/mask pairs in the replay v2 format). Mesen-host frame timing can differ from JSNES. The settings capture evidence in Mesen, while the shipped replay checks are verified in JSNES.

For individual PRG reads, add `"prg_reads": {"offset": 4096, "length": 128, "limit": 256}` to the trace settings. The offset and length select physical PRG bytes. The optional limit caps the number of chronological records saved. Exported JSON includes the frame, value, file and CPU addresses, and the CPU PC at the time of each read. The PC can already point past the instruction's operands. The result gives the total hit count and marks truncated captures.

### Find terrain from a replay

In **ROM Lab → Mesen runtime trace → Find terrain from a replay**, open a version 2 replay for the current ROM. Studio ranks cartridge ranges read near bursts of nametable updates and excludes bytes Mesen's code/data log marks as code. Open a candidate in Program ROM, stage an edit, then use **Test staged edit** to compare nametable tile data during the same controller run. The reports distinguish physical PRG offsets from logical PPU addresses, which can include mirrored locations.

```sh
python3 -m forge discover game.nes route.json
python3 -m forge find-terrain game.nes route.json candidates.json
python3 -m forge verify-terrain game.nes route.json edit-plan.json comparison.json
```

Both terrain commands use Mesen 2 and accept `--mesen`, `--first-frame`, and `--last-frame`. Captures start from power-on and inspect up to 3,600 frames in the selected window. Rankings describe observed reads, including possible menus, graphics tables, and layout data. An edit comparison proves that sampled background tile data changed. Collision, playability, and level format need their own checks. Discovery, ranking, and comparison run locally without model calls.

### Audit levels against the original ROM

Open **ROM Lab → Mesen runtime trace → Audit level quality** with any NES ROM Mesen can run. Select a matching version 2 replay or a supported TAS movie and a gameplay window up to 3,600 frames. Save audits from multiple representative original areas of the same ROM revision. Open the candidate ROM and its own replay, then attach the saved original audits to compare the measured ranges. The audit makes no model calls.

```sh
python3 -m forge audit-replay original.nes original-route.json original-audit.json --first-frame 1000
python3 -m forge audit-replay extension.nes extension-route.json extension-audit.json --first-frame 1200 --map extension.tmj
python3 -m forge compare-audits extension-audit.json comparison.json --baseline original-audit.json
```

TAS import supports power-on NTSC NesHawk `.bk2` movies with a single NES controller and text FCEUX `.fm2` movies with a single active controller. The movie must declare an MD5 or SHA-1 matching the complete ROM or its PRG and CHR bytes. Studio binds the resulting replay to the complete ROM SHA-256. The current limit is 2 MiB and the replay covers up to the first 36,000 frames. Savestate starts, nonstandard input devices, resets, and binary FM2 input are excluded. Mesen must reproduce a gameplay checkpoint before the audit or converted replay is offered.

Studio can recognize the first progression in the supported USA revisions of Street Fighter 2010 and Batman. Include that transition in the replay window by choosing an endpoint beyond it. For other revisions or earlier routes, provide independently observed RAM checkpoints as a JSON array through **Movie RAM checkpoints** or `--checkpoints`. For example, the format is `[{"frame": 2548, "label": "First arena completed", "memory": [[171, 1]]}]`. Addresses are decimal internal RAM offsets. Mesen checks each value at the specified frame. A mismatching movie does not produce an audit.

```sh
python3 -m forge audit-replay original.nes route.bk2 original-audit.json --first-frame 875 --last-frame 2780
python3 -m forge audit-replay original.nes route.fm2 original-audit.json --checkpoints expected.json
```

An optional finite orthogonal Tiled map supplies static metrics. Mark solid terrain with the Studio export's **Solid terrain** layer or an uncompressed tile layer of that name. Use **Enemy spawns** for object placements. The report measures solid coverage, spawn density, and the maximum spawn markers in any 256 × 240 window. Add original maps with the same layer conventions to compare these metrics. Treat them as layout observations because activation and engine slot limits depend on the game.

Runtime measurements sample primary OAM in Mesen and track mid-frame changes to sprite enable and sprite size at scanline boundaries. They report the maximum projected sprites per scanline, the proportion of sprite-enabled frames above eight sprites on a scanline, and the first 24 affected frames. The estimate does not measure pixel visibility or track changes to OAM within an enabled scanline. Select similar gameplay windows and prefer several reference areas. A difference is a review finding, and a result within the sampled range neither proves parity nor rules out softlocks. Damage timing and collision reachability require game-specific evidence.

To see what led to a RAM change, enter **RAM write addresses** in Studio or add `"ram_writes": {"addresses": [125, 1533], "limit": 32, "reads": 12, "lookback_frames": 2}` to a trace spec. Addresses in JSON are decimal and the three other fields are optional. The report includes changes to the selected RAM bytes, the old and new values, the last executed instruction's CPU and physical PRG addresses, and the most recent PRG reads preceding each write. Studio displays these reads under the corresponding write. The report counts all matching changes within the selected window and records up to `limit`. Reads provide context for investigating where a value came from. Use a focused frame window and verify the candidate data by replaying a controlled edit.

In **ROM Lab → CHR tile editor → Import PNG as CHR**, select the destination tile and enter four NES color indices. Studio previews the source and quantized image, checks available CHR space, and exports raw 2bpp tiles or stages a replacement for BPS, IPS, and ROM export. PNG dimensions must be multiples of eight. Pixels below 50% alpha become slot 0. You can load a custom RGB `.pal` in **Raw CHR and RGB palette**. CHR changes affect pattern bytes. For sprite placement and in-game palettes, use the target game's own data.

## Enable live AI

Set `OPENAI_API_KEY` and `STREAKSNES_MODEL` before launching. Existing configurations can still use `TILEHARBOR_MODEL` or `NES_FORGE_MODEL`. Use a model available to your API project that supports Chat Completions JSON mode. These shell commands read the key without echoing it:

```sh
read -rs -p "OpenAI API key: " OPENAI_API_KEY
echo
export OPENAI_API_KEY
export STREAKSNES_MODEL="gpt-4.1-mini"
python3 -m forge serve --open
```

The key stays in the local server process. **Generate plan** sends your brief and editable project JSON to OpenAI. **Generate tile** sends the selected tile's 8 × 8 palette-index grid, tile index, and brief. **Explain listing** sends up to 64 decoded PRG rows, including their opcode bytes, offsets, evidence labels and mapper context. AI observations must cite an offset present in those rows. You review the result and apply any edits separately. Offline mode includes manual tools, plan import and the bundled examples.

## Command-line workflow for agents

Run `python3 -m pip install .` to install the `streaksnes` command, including Studio and the sample assets. Node.js is used for JSNES replays. Install Mesen 2 separately for headless tracing.

```sh
python3 -m forge build examples/signal-below.json signal.nes
python3 -m forge reopen signal.nes recovered.json
python3 -m forge apply-plan recovered.json examples/extend-signal.json extended.json
python3 -m forge build extended.json extended.nes
node tools/playtest.cjs extended.nes extended.json
python3 -m forge make-patch signal.nes extended.nes extension.bps
python3 -m forge apply-patch signal.nes extension.bps patched.nes
```

`python3 -m forge --help` lists the complete interface, including `propose`, `propose-tile`, `inspect`, `read-tiles`, and `edit-tiles`. Use `node tools/playtest.cjs` for a JSON report from a controller-driven run that visits every room, collects cores, reaches the win screen, and restarts.

The ZIP includes the built base cartridge and extension patch under `examples/cartridges`. Open `signal-below.nes` in ROM Lab, then apply `root-relay.bps` to play or download the three-room build.

### Embedded-stage prototype

`python3 -m forge prove-embedded output --mesen /path/to/Mesen` builds a playable original cartridge and BPS patch that inserts **Relay Switchroom** and **Cooling Annex**. Use `--mapper 1` or `--mapper 4` for the MMC1 or MMC3 proof. The demo includes dialogue, a patrol, and a scrolling 24-column map. The command verifies each room and return to the host from cold boot in JSNES and Mesen. **Find stage transitions** in ROM Lab collects the runtime evidence for reviewing another host. See the [build guide and host requirements](examples/embedded/README.md).

Use `prove-interlude` for the independent story demo with A/B route choices, and `verify-corpus` for replay-bound compatibility testing. See the [compatibility matrix](examples/embedded/compatibility.md). The Mesen CI job uses a checksummed Mesen Community Edition 2.2.1 Linux release.

### Edit an existing build

Open the included `signal-below.nes` in ROM Lab. In **Program ROM**, disassemble PRG offset `00CF` to find `LDA #$07`. Under **Byte edits and patch export**, import `examples/quick-step-prg.json` and select **Play edited ROM**. The example changes the movement repeat delay. It produces a binary edit against the packaged base cartridge.

```sh
python3 -m forge disassemble examples/cartridges/signal-below.nes code.json --offset 0xCF
python3 -m forge trace examples/cartridges/signal-below.nes trace.json
python3 -m forge edit-prg examples/cartridges/signal-below.nes examples/quick-step-prg.json quick.nes
python3 -m forge make-patch examples/cartridges/signal-below.nes quick.nes quick.ips --format ips
python3 -m forge inspect-fds examples/cartridges/forge-data-demo.fds
python3 -m forge extract-fds examples/cartridges/forge-data-demo.fds extracted.bin --side 0 --index 0
python3 -m unittest discover -s tests -v
```

PRG plans use `source_sha256` and an `edits` list. Each edit has a zero-based PRG-relative `offset` plus hexadecimal `before` and `after` byte strings of equal length. streaksnes verifies the source hash, expected bytes, range and absence of overlaps before writing. File offsets in the analysis JSON include headers and trainers. CPU addresses are a third coordinate, based on mapped banks.

The linear decoder supports the official 6502 instruction set. Unofficial opcodes appear as raw bytes. Static tracing walks direct jumps, calls and both branch paths from NROM vectors. Indirect jumps and unresolved addresses appear as stops in the JSON. UxROM listings identify the fixed upper bank and display switchable offsets against their usual lower CPU window. Other mappers use file offsets or a manually supplied CPU origin. A FCEUX CDL adds runtime markings to a linear listing. Each log must match its ROM revision, and unlogged bytes remain unclassified.

### Import art and maps from standard tools

Exchange room projects with [Tiled](https://www.mapeditor.org/) as JSON. Export writes one finite orthogonal map with every room in a row; the embedded legend, title, room names and themes make the round trip lossless. Import slices any map whose width is a multiple of 12 and height a multiple of 10 into rooms, row by row, and validates the result like any project.

```sh
python3 -m forge export-tiled examples/signal-below.json map.tmj
python3 -m forge import-tiled map.tmj project.json
python3 -m forge import-tiled edited.tmj project.json --layer Level --theme lunar --title "MY GAME"
```

Without `--legend`, import uses the legend stored in the map. A legend maps Tiled tile IDs to room cells, for example `{"1": ".", "2": "#", "3": "S", "4": "*", "5": "D", "6": "X"}`.

`import-chr` converts a PNG sheet to 2bpp CHR tiles. Width and height must be multiples of 8; each pixel maps to the nearest of four NES colors, and alpha below 50% becomes color 0. This is the same mapping the Studio's PNG import previews.

```sh
python3 -m forge import-chr sheet.png tiles.chr --slots 0x0F 0x21 0x11 0x30
python3 -m forge import-chr sheet.png tiles.chr --slots 0x0F 0x21 0x11 0x30 --palette custom.pal
```

A 192-byte or 1,536-byte RGB `.pal` file overrides the built-in NTSC colors. Stage the result at a tile range with `write-chr`.

### Project format

Each v1 project has `version`, `title`, and a `rooms` array. A room has `name`, `theme`, and `map`. Maps are 12 columns by 10 rows, with a wall border, exactly one spawn and exit, and one to twelve cores. Every core and exit needs a safe route from spawn. The four themes are `tidal`, `foundry`, `canopy`, and `lunar`.

| Character | Meaning |
| --- | --- |
| `.` | Floor |
| `#` | Wall |
| `S` | Player spawn |
| `*` | Core |
| `D` | Exit |
| `X` | Hazard |

A project edit plan has a text `summary` and an `operations` array. Operations run in order and the complete result is validated before writing. Coordinates and room indexes are zero-based.

| Operation | Other fields |
| --- | --- |
| `set_title` | `title` |
| `append_room` | `room` |
| `replace_room` | `index`, `room` |
| `set_theme` | `index`, `theme` |
| `set_cell` | `index`, `x`, `y`, `tile` |

A binary tile edit plan has `source_sha256` from `inspect` and a `tiles` array of objects with `index` and an 8 × 8 integer `pixels` grid. Values 0–3 refer to slots within the palette selected by the running game. For a sprite, slot 0 is transparent. Every occurrence of the edited pattern sees the change. streaksnes verifies the source SHA-256 before applying the edits. BPS separately stores checksums for source, target, and patch.

### Framework boundaries

| Component | v0.5.1 scope |
| --- | --- |
| Builder | Original mapper 0 engine, one fixed ruleset, 64 rooms per project, 32 KiB PRG and 8 KiB CHR. The engine and art live in `forge/runtime.asm` and `forge/graphics.py`. |
| Existing ROM support | Header and bank inspection, PRG listing and fixed-size edits, CHR tile work, and BPS/IPS import/export. Semantic changes to existing levels and enemies require a game-specific adapter. CHR-RAM games keep their tile patterns elsewhere. |
| External game adapters | Exact cartridge identification, stage manifest editing, source-based builds and verified BPS patches for the pinned *Chase* revision. The stage picker covers the shipped cartridges. Edited Chase builds can jump directly to Stage 6, record a clear, and export a fresh replay verified from power-on. Stallar 0.1.0 supports a ROM-only extension to its scrolling opening. |
| FDS | fwNES side and directory inspection, file extraction and equal-length payload replacement. QD, disk rebuilding, file resizing, and FDS emulation are future work. |
| Emulator | Bundled JSNES for supported iNES mappers without trainers. The included tests cover the original NROM engine in emulation. Physical hardware remains untested. |
| Agent integration | JSON plans, annotated PRG and disk exports, and a CLI per workflow. The local HTTP studio uses these same validators and build functions. |

A new engine or authorized existing title can be supported through a game-specific adapter that maps editable data to explicit cartridge addresses or source files, validates changes, and provides controller-driven regression tests. Mapper parsing alone provides the bank layout. Level formats, scripts, compressed graphics, and transition logic are game-specific.

[Tool coverage and integration roadmap](TOOL-COVERAGE.md) maps the researched utilities to streaksnes workflows.

## References and dependencies

- [NESdev iNES format](https://www.nesdev.org/wiki/INES)
- [NESdev NROM cartridge documentation](https://www.nesdev.org/wiki/NROM)
- [BPS format specification](https://floating.muncher.se/byuu/bps/bps_spec.html)
- [JSNES 1.2.1](https://www.npmjs.com/package/jsnes/v/1.2.1), Apache-2.0. Its distribution and license are included under `web/vendor`.

## Browser smoke test

The browser test starts a local Studio instance. It checks the mobile-width Games screen, touch controls, the bundled game's completion test, and the actions shown for a ROM without a game profile. Optionally pass the supported Mitsume T-Eng1.01 ROM to also test extension building, patch download, and the completion review.

Run `node tools/browser-smoke.cjs --host output` with a UxROM proof directory and Mesen on PATH (or `STREAKSNES_MESEN`) to check the transition scanner, report export, and PRG navigation.

```sh
npm install --no-save --no-package-lock playwright
npx playwright install chromium
node tools/browser-smoke.cjs
node tools/browser-smoke.cjs /path/to/mitsume-original.nes
node tools/browser-smoke.cjs --batman /path/to/batman-usa.nes
```
