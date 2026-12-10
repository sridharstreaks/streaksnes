# NES tool coverage

streaksnes connects original game creation, binary inspection, checked edits, emulator playtests, and patch export. External editors and debuggers fit through their file formats or scripting interfaces.

| Utility or reference | How it fits streaksnes |
| --- | --- |
| [Cartridge extractor from the-pepsi-kid’s NES Forge](third_party/nes-forge-extractor/README.md) | Included as a standalone tool for raw PRG and CHR bank dumps, CHR contact sheets, and ROM-relative provenance. |
| [SpriteKiln](https://github.com/brunocpf/spritekiln/tree/864d188071ed45e6f673029d2bc7eb918e17edd7) | Optional ComfyUI authoring tool for pixel sprites, animation frames, and tilesets. Import exported PNGs in ROM Lab, preview four NES palette slots, and convert to 8×8 2bpp CHR. Studio checks the destination span in the loaded cartridge. SpriteKiln code is GPL-3.0 and its model licenses vary. |
| NESExplorer and NESInfo | **In v0.2.** iNES and NES 2.0 metadata, mapper, mirroring, bank locations, hashes, CHR bytes and PRG listings. |
| Tiled | **In v0.5.1.** Export room projects as Tiled JSON maps and import edited maps back, with a tile-ID legend and lossless round trips. |
| NESRevPlus and NESRev Studio | **In v0.2.** Official 6502 decoding, NROM vector traversal and guarded fixed-size PRG edits. Interactive bank switching, symbols and reassemblable source are future work. |
| FDS Explorer | **In v0.2.** Inspect fwNES sides, list file blocks, extract payloads, replace equal-size files and make patches. Repacking, QD and disk playback need separate support. |
| RPC204-0001 and RPC204-0003 | **Format supported in v0.2.** Import standard NES RGB `.pal` data for the CHR preview. Variant files use their base 64 colors. Rendering or patching a game's in-ROM palette is a separate workflow. |
| ZappR Toolkit and ZappR Reference | **Patch workflow covered by BPS and IPS.** ZPR compatibility remains unverified. |
| A/NES PRO | Classic Amiga emulator reference. streaksnes bundles JSNES for playtests. Mesen Community Edition and FCEUX are relevant for tracing and mapper-specific checks. |
| Mos2Mot | 6502-to-68000 source conversion for cross-platform ports. Native NES cartridge work uses 6502 assembly. |
| SNES Game Genie | SNES cheat codes. NES cheat decoding, live cheats and persistent ROM editing are distinct workflows. |

The supplied ROMhacking.net and Goondocks pages were inaccessible during research. The tool mapping uses the supplied catalog descriptions and the public technical references below. None of those legacy binaries is required for streaksnes.

## Where the remaining work belongs

| Layer | Current starting point | Remaining work |
| --- | --- | --- |
| Existing-game analysis | streaksnes PRG views, FCEUX CDL import, and Mesen runtime tracing for physical PRG access and RAM samples | Interactive breakpoints, mapper state, PPU and APU inspection, and symbol import. The Mesen for AI project already exposes stepping, input, debugger and coverage operations. |
| Game-specific extensions | streaksnes room projects, exact-base byte edits, and Studio workbenches for the Chase source adapter and the Stallar ROM adapter | Additional game adapters with revision identification, level codecs, compression, relocation, and bank budgets. |
| Embedded stages | [Reviewed UxROM, MMC1 and MMC3 installation](examples/embedded/README.md), transition and RAM-use scans in Mesen, and an original two-room scene | Independent host coverage, automatic evidence gathering across more routes, device handoff policies, and scrolling engines. |
| Authoring | The streaksnes room engine, tile editor and raw CHR exchange | Scrolling engines, metatiles, nametables, attribute tables, metasprites, asset budgets and project formats for engines such as NESFab or cc65-based games. NEXXT exports raw CHR for the existing tile workflow. |
| Audio and toolchains | Demo engine pulse effects and an assembler for the official 6502 instruction set | Tracker and sound-engine integration such as FamiStudio, plus general ca65/ld65 projects and linker maps. |
| Compatibility and release | Hash-bound JSNES replays, Stage 6 recording for edited Chase builds, and byte-exact BPS proof | Additional mapper tests, Mesen-backed replay, FDS runtime checks, and tests on hardware or flash cartridges. |

Each game adapter should describe the base ROM hash and mapper, the locations and formats of editable data, how much space each bank can use, and the controller sequence that proves a changed level can be entered and cleared. Program ROM offsets in an analysis listing identify file bytes. Gameplay structure requires separate evidence from the game.

Review an appended stage alongside a nearby original stage before release. Compare the art and interface, audio, controls, rules, enemy behavior, and difficulty. Use those references to make the new stage feel like part of the same game.

## References

- [NESRevPlus author announcement and background](https://forums.nesdev.org/viewtopic.php?p=94718)
- [NESdev documented CPU and addressing modes](https://www.nesdev.org/wiki/CPU) and [unofficial opcodes](https://www.nesdev.org/wiki/CPU_unofficial_opcodes)
- [NESdev NROM mapping](https://www.nesdev.org/wiki/NROM) and [UxROM mapping](https://www.nesdev.org/wiki/INES_Mapper_002)
- [FCEUX Code/Data Logger format](https://fceux.com/web/help/CodeDataLogger.html)
- [NESdev fwNES FDS format](https://www.nesdev.org/wiki/FDS_file_format), [FDS disk blocks](https://www.nesdev.org/wiki/FDS_disk_format) and [QD differences](https://www.nesdev.org/wiki/QD)
- [NESdev RGB palette format](https://www.nesdev.org/wiki/.pal)
- [IPS format](https://ipsy.readthedocs.io/en/latest/index.html) and [BPS format](https://floating.muncher.se/byuu/bps/bps_spec.html)
- [Mesen for AI debugger bridge](https://github.com/paulomanrique/mesen-for-ai)
- [Mesen Community Edition](https://github.com/nesdev-org/MesenCE/)
- [NEXXT raw asset exports](https://frankengraphics.itch.io/nexxt/devlog/965603/3rd-party-asset-exporter-tool-for-nexxt)
- [FamiStudio sound-engine integrations](https://famistudio.org/doc/soundengine/index.html)
- [NESFab companion tools](https://pubby.games/nesfab/tools.html)
