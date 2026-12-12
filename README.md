# streaksnes NES Studio

streaksnes is a local NES studio and command-line toolkit for creating, inspecting and editing NES games. It builds playable cartridges from room projects, opens existing cartridges for disassembly, tracing, CHR work and byte-level edits, verifies edits in a bundled emulator, and exchanges BPS, IPS and Tiled assets. Famicom Disk System images are supported for inspection and file-level edits. All of it runs locally with the Python standard library.

Two engine templates ship: a top-down room engine and a side-view platformer, sharing one NES runtime.

## Launch Studio

Requirements are Python 3.10 or later and a modern web browser. streaksnes bundles the emulator and uses the Python standard library. Node.js 18 or later enables controller replays.

Open a terminal in the extracted streaksnes folder or repository checkout and run:

```sh
python3 -m forge serve --open
```

On Windows, use `py -3` in place of `python3`. The studio opens at [127.0.0.1:8765](http://127.0.0.1:8765/). If the port is busy, pass `--port 8770`.

| Workflow | In the studio |
| --- | --- |
| Create an original game | Choose **New project**. Name it, paint a room, add rooms, then select **Build & play**. Export source JSON to keep the editable project, or exchange maps with Tiled under **Map exchange**. |
| Extend a streaksnes cartridge from binary | Open its `.nes` from **Open project or ROM**. streaksnes recovers the embedded editable project after a byte-for-byte rebuild check. Add or modify rooms, rebuild, and export a BPS patch against the imported ROM. |
| Inspect or edit cartridge code | In **ROM Lab**, select **Program ROM**. Disassemble a PRG offset, jump to an interrupt vector, trace static NROM paths, or import a FCEUX CDL. Select an offset to stage a byte edit and play the result. |
| Modify cartridge graphics | Select a CHR tile and paint its palette indices. Import or export raw `.chr` under **Raw CHR and RGB palette**. Load a 192-byte or 1,536-byte RGB `.pal` and choose four color indices for tile previews. In the Create workspace, **Project graphics** repaints the built-in CHR tiles and stores the edits in the project. |
| Inspect or edit disk files | In **Disk Lab**, open a headered or headerless fwNES `.fds`. Browse each side, extract a file, or replace its payload with an equal-size file. Use **Open sample disk** to try the synthetic two-sided fixture. |
| Apply or share a patch | ROM Lab and Disk Lab accept BPS and classic IPS. Use the matching base image for either format. BPS verifies source and target checksums. IPS stores offsets and replacement bytes without checksums. |

Press Enter or tap **Start** to play. Move with the arrow keys or on-screen D-pad. Collect every core before entering the exit. Hazards restart the current room. Each theme has its own two-channel soundtrack, and short jingles mark cores, exits and damage. The project is held in memory during the session. Export source JSON before leaving a draft.

## Extract cartridge banks

The optional [cartridge extractor](third_party/nes-forge-extractor/README.md) from the-pepsi-kid's NES Forge exports raw PRG and CHR banks, grayscale tile contact sheets, and JSON with physical file offsets and SHA-256 hashes. It runs locally with Node.js.

```sh
node third_party/nes-forge-extractor/extract-cartridge.cjs game.nes /tmp/streaksnes-extraction
```

## Replay files

Replay JSON contains `version`, `rom_sha256`, `frames`, ordered `inputs`, and ordered `checks`. The runner accepts v1 input pairs of `[frame, button]`, where `null` releases the button. Studio exports v2 input pairs of `[frame, mask]`. The mask replaces the held buttons and can encode simultaneous presses. Bits 0–7 map to A, B, Select, Start, Up, Down, Left, and Right, in that order. Each checkpoint has a `frame` and `label`, plus `memory` address/byte pairs, a `nametable_sha256` over the first PPU nametable's 960 tile bytes, or a `frame_sha256` over the rendered 256 × 240 RGB pixels in row order. A checkpoint can combine these checks. Checkpoints run before the input at that frame. Frame hashes check the render produced by the preceding emulated frame. The runner uses the bundled JSNES emulator for supported iNES cartridges without trainers and binds every run to the original ROM bytes.

## Discover routes from a ROM

```sh
python3 -m forge discover game.nes route.json --budget 32000 --depth 3600
python3 -m forge replay game.nes route.json
```

Discovery runs locally with the bundled JSNES core and needs only the cartridge. It tries controller actions from saved checkpoints, compares them with idle branches, and verifies its best replayable candidate against a fresh boot. `--budget` caps frames spent searching, including idle branches. `--depth` caps the length of a candidate route. A verified candidate reproduces its recorded screens. The game’s room and stage boundaries still need to be identified from the gameplay evidence. Discovery writes no replay if it finds no verified candidate.

## Generate a completion replay

Studio can search for a completion replay with the local emulator, verify the controller inputs from power-on, and pass the replay to the gameplay shortcut checks. Use **Save replay** to keep the verified inputs.

```sh
python3 -m forge complete-stage game.nes completion.json --profile rooms
```

Completion profiles supply an entry, checkpoint conditions, and controller policies. The shared runner retries candidate policies from a checkpoint, counts all search frames against the budget, and verifies RAM and rendered frames on a fresh boot. The `rooms` profile reads the active room grid to route between cores and exits in Forge v1 projects.

`--budget` defaults to 24,000 search frames. If the run stops, the JSON report shows the current checkpoint and the best location reached. A replay file is written only for a verified clear. This search tests a bounded set of policies, so a stopped search leaves playability unresolved.

## Trace a game at runtime

**ROM Lab → Mesen runtime trace** records CPU RAM samples and bank-resolved PRG access from an installed Mesen 2. Use built-in controls or import a JSON spec. This CLI example drives the controller and captures a section loader.

```sh
python3 -m forge mesen-trace ROM.nes trace.json --spec trace-spec.json --mesen /path/to/Mesen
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
python3 -m forge build examples/starter.json game.nes
python3 -m forge reopen game.nes recovered.json
python3 -m forge apply-plan recovered.json examples/extend-starter.json extended.json
python3 -m forge build extended.json extended.nes
node tools/playtest.cjs extended.nes extended.json
python3 -m forge make-patch game.nes extended.nes extension.bps
python3 -m forge apply-patch game.nes extension.bps patched.nes
```

`python3 -m forge --help` lists the complete interface, including `propose`, `propose-tile`, `inspect`, `read-tiles`, and `edit-tiles`. Use `node tools/playtest.cjs` for a JSON report from a controller-driven run that visits every room, collects cores, reaches the win screen, and restarts.

Use `test-game` for scripted assertions. A JSON script lists named tests of ordered steps: frame counts, controller taps, holds and releases, RAM expectations, a minimum count of distinct rendered pixels, or a 256 × 240 RGB frame hash. Each test boots the cartridge from power-on, and every failing assertion is reported per test.

```sh
python3 -m forge test-game game.nes examples/game-tests.json
```

Use `capture` to look at any cartridge visually. It runs a replay to a chosen frame and writes the rendered screen, a pattern-table sheet and an editable Tiled map with the captured nametable, so a discovered level can be inspected and edited in Tiled.

```sh
python3 -m forge capture game.nes replay.json captured --frame 1200
```

`map-plan` compares an edited Tiled map with that capture. When the original nametable is stored contiguously in the cartridge, it writes a reviewed PRG edit plan for `edit-prg`. Pass `--offset` with a PRG offset you located through Mesen evidence when the nametable is not stored contiguously.

```sh
python3 -m forge map-plan captured/capture.json edited.tmj game.nes plan.json
python3 -m forge edit-prg game.nes plan.json patched.nes
```

`build-c` compiles C and assembly sources with [cc65](https://cc65.github.io/) when `cl65` is installed. It accepts a source file or a directory of `.c`, `.s` and `.asm` files and writes a cartridge.

```sh
python3 -m forge build-c src/ game.nes --include include/
```

### Embedded-stage prototype

`python3 -m forge prove-embedded output --mesen /path/to/Mesen` builds a playable original cartridge and BPS patch that inserts **Switchroom** and **Cooling Annex**. Use `--mapper 1` or `--mapper 4` for the MMC1 or MMC3 proof. The demo includes dialogue, a patrol, and a scrolling 24-column map. The command verifies each room and return to the host from cold boot in JSNES and Mesen. **Find stage transitions** in ROM Lab collects the runtime evidence for reviewing another host. See the [build guide and host requirements](examples/embedded/README.md).

Use `prove-interlude` for the independent story demo with A/B route choices, and `verify-corpus` for replay-bound compatibility testing. See the [compatibility matrix](examples/embedded/compatibility.md). The Mesen CI job uses a checksummed Mesen Community Edition 2.2.1 Linux release.

### Edit an existing build

Build the sample cartridge, then open `signal.nes` in ROM Lab. In **Program ROM**, disassemble PRG offset `0110` to find `LDA #$07`. Under **Byte edits and patch export**, import `examples/quick-step-prg.json` and select **Play edited ROM**. The example changes the movement repeat delay. It produces a binary edit against the built base cartridge.

```sh
python3 -m forge build examples/starter.json game.nes
python3 -m forge disassemble signal.nes code.json --offset 0x110
python3 -m forge trace signal.nes trace.json
python3 -m forge edit-prg signal.nes examples/quick-step-prg.json quick.nes
python3 -m forge make-patch signal.nes quick.nes quick.ips --format ips
python3 -m forge inspect-fds examples/cartridges/forge-data-demo.fds
python3 -m forge extract-fds examples/cartridges/forge-data-demo.fds extracted.bin --side 0 --index 0
python3 -m unittest discover -s tests -v
```

PRG plans use `source_sha256` and an `edits` list. Each edit has a zero-based PRG-relative `offset` plus hexadecimal `before` and `after` byte strings of equal length. streaksnes verifies the source hash, expected bytes, range and absence of overlaps before writing. File offsets in the analysis JSON include headers and trainers. CPU addresses are a third coordinate, based on mapped banks.

The linear decoder supports the official 6502 instruction set. Unofficial opcodes appear as raw bytes. Static tracing walks direct jumps, calls and both branch paths from NROM vectors. Indirect jumps and unresolved addresses appear as stops in the JSON. UxROM listings identify the fixed upper bank and display switchable offsets against their usual lower CPU window. Other mappers use file offsets or a manually supplied CPU origin. A FCEUX CDL adds runtime markings to a linear listing. Each log must match its ROM revision, and unlogged bytes remain unclassified.

### Import art and maps from standard tools

Exchange room projects with [Tiled](https://www.mapeditor.org/) as JSON. Export writes one finite orthogonal map with every room in a row; the embedded legend, title, room names and themes make the round trip lossless. Import slices any map whose width is a multiple of 12 and height a multiple of 10 into rooms, row by row, and validates the result like any project.

```sh
python3 -m forge export-tiled examples/starter.json map.tmj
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

Each v1 project has `version`, `title`, and a `rooms` array, plus optional `room_width` and `room_height`. A project may also carry `tiles`, a list of `{index, pixels}` CHR overrides whose pixels are 8 × 8 rows of values 0–3. A room has `name`, `theme`, and `map`. Maps are `room_width` columns by `room_height` rows, with a wall border, exactly one spawn and exit, and one to twelve cores. Width defaults to 12 (12–24) and height to 10 (10–20); a room scrolls horizontally when wider or vertically when taller, but a cartridge scrolls on one axis only. Every core and exit needs a safe route from spawn. The four themes are `tidal`, `foundry`, `canopy`, and `lunar`, and each supplies four background subpalettes.

| Character | Meaning |
| --- | --- |
| `.` | Floor |
| `#` | Wall |
| `S` | Player spawn |
| `*` | Core |
| `D` | Exit |
| `X` | Hazard |
| `E` | Patrol enemy |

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
| Builder | Engine templates (top-down rooms and side-view platformer) over one shared NES runtime, one fixed ruleset each, 64 rooms per project, rooms 12–24 cells wide or 10–20 rows tall with single-axis scrolling, four theme soundtracks, two-channel music, 32 KiB PRG and 8 KiB CHR. The runtimes live in `forge/engines` with `forge/common.asm`, and the art in `forge/graphics.py`. |
| Existing ROM support | Header and bank inspection, PRG listing and fixed-size edits, CHR tile work, and BPS/IPS import/export. Semantic changes to existing levels and enemies remain game-specific. CHR-RAM games keep their tile patterns elsewhere. |
| FDS | fwNES side and directory inspection, file extraction and equal-length payload replacement. QD, disk rebuilding, file resizing, and FDS emulation are future work. |
| Emulator | Bundled JSNES for supported iNES mappers without trainers. The included tests cover the original NROM engine in emulation. Physical hardware remains untested. |
| Agent integration | JSON plans, annotated PRG and disk exports, and a CLI per workflow. The local HTTP studio uses these same validators and build functions. |

A new engine or authorized existing title needs game-specific work that maps editable data to explicit cartridge addresses or source files, validates changes, and provides controller-driven regression tests. Mapper parsing alone provides the bank layout. Level formats, scripts, compressed graphics, and transition logic are game-specific.

[Tool coverage and integration roadmap](TOOL-COVERAGE.md) maps the researched utilities to streaksnes workflows.

## References and dependencies

- [NESdev iNES format](https://www.nesdev.org/wiki/INES)
- [NESdev NROM cartridge documentation](https://www.nesdev.org/wiki/NROM)
- [BPS format specification](https://floating.muncher.se/byuu/bps/bps_spec.html)
- [JSNES 1.2.1](https://www.npmjs.com/package/jsnes/v/1.2.1), Apache-2.0. Its distribution and license are included under `web/vendor`.
