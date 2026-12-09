# Signal Depot and Relay Switchroom

The original Signal Depot cartridge opens the depot when you press Start. Apply the BPS patch to visit Relay Switchroom and the Cooling Annex first. Press A to advance the dialogue. Collect each room's relay core and reach its exit. The Cooling Annex scrolls as you explore beyond the first screen. A hazard or contact with the patrol drone sends you back to that room's entrance. The last exit resumes the original depot sequence.

```sh
python3 -m forge prove-embedded output --mapper 2 --mesen /path/to/Mesen
python3 -m forge apply-patch output/Signal-Depot.nes output/Relay-Switchroom.bps output/Applied.nes
```

Use mapper 1 for MMC1, 2 for UxROM, or 4 for MMC3. The command requires Python, Node.js 18 or later, and Mesen 2. Open either generated ROM in Studio's ROM Lab or an emulator. The proof checks each room from cold boot in JSNES and Mesen, compares full Mesen frames during the inserted rooms and around the return, and verifies that the BPS patch reproduces the target.

To author a different route, edit a copy of [the room project](relay-switchroom.json) and use `--stage`. Each 12×10 or 24×10 room has a single core, an optional on-screen `message`, and an optional horizontal `patrol` on floor cells. A `dialogue` array can include up to six `{speaker, line}` pages. Put the spawn of a wide room in columns 0–5 so the opening is visible. Wide rooms use two adjacent nametables and a horizontal camera. The project needs a completion route outside the patrol lane so the generated replay can clear it with any patrol timing. All rooms fit in one PRG bank. Their structure, route, and cartridge are checked locally with zero AI calls.

## Story interlude

```sh
python3 -m forge prove-interlude interlude-proof --mapper 2 --mesen /path/to/Mesen
python3 -m forge assemble-interlude examples/embedded/interlude-example.json story.bin --origin 0x8000
```

The proof uses A to advance dialogue and A or B to choose a route on the last page. The scene writes a stage ID into the host's reserved RAM byte. The original host reads it after the detour and displays the chosen route. The proof exercises both outcomes on MMC1, UxROM, CNROM, MMC3 and AxROM.

For another game, supply the host's resident font tile IDs, four palette indices, three consecutive zero-page scratch bytes, and the host-owned stage-result byte. The interlude saves and restores its scratch bytes. Set `pattern_table` to 1 when the host font uses background table 1. If the host uses a reviewed CPU RAM shadow of `$2000`, set `restore_ppuctrl` to its address. The host still owns the screen redraw after return. A scrolling room project can also set `next_stage` with `address` and `id` to return a stage ID when the level is cleared. Signal Depot's demonstration accepts IDs 1 and 2 at address 1872 ($0750).

### Finding the stage counter

Use `find-level-counter` to compare RAM at two stage checkpoints. Give each checkpoint two or more consecutive frames from a hash-bound replay. Use two or three transitions to reduce ties. The finder includes stable non-sequential IDs and favors consecutive binary or BCD increments. Use `--allow-partial` to include bytes that change on only some transitions, such as the world byte in a world-and-stage pair. Use `--cartridge-ram` to sample mapped work and save RAM at `$6000`–`$7FFF`.

```json
[{"before":{"replay":"play.json","first_frame":300,"last_frame":307},"after":{"replay":"play.json","first_frame":450,"last_frame":457}}]
```

```sh
python3 -m forge find-level-counter original.nes comparisons.json candidates.json --mesen /path/to/Mesen
```

### Verifying stage IDs

`verify-level-counter` cold-boots a baseline and one run per candidate/value pair. Use `scan-host` to get the CPU address, physical PRG offset and replay frame for the transfer. Supply independent checkpoints for the loaded stage and active gameplay at a later frame. The probe accepts one- or two-byte candidates and uses the emulator's mapped RAM. It writes only in the temporary emulator run.

```json
{
  "source_sha256": "26541a5550ee22deeb3d5484e4a96130219b58cff74d068fb1eb6567fa5e5519",
  "site": 52814,
  "prg_offset": 118350,
  "trigger_frame": 421,
  "observe_frame": 740,
  "candidates": [[48], [49]],
  "trials": [{"value": [0], "expect": [[44, 4], [64, 0]]},
             {"value": [1], "expect": [[44, 4], [64, 1]]}]
}
```

```sh
python3 -m forge verify-level-counter original.nes play.json probe.json results.json --mesen /path/to/Mesen
```

This Contra example uses the exact stage-entry replay that reached `$CE4E` at frame 421. `$30 = 1` verified the Base 1 route and `$31 = 1` failed its checkpoint. The ID already present at the hook can be `baseline-confirmed`. A matching baseline signature after a changed ID is `no-distinct-route-evidence`. A checkpoint mismatch or emulator error leaves the ID unverified. Use independently observed stage signatures to qualify individual IDs before wiring them to `stage_result`.

### Proposing a resident scene profile

Run `propose-scene-profile` on a replay with the graphics you want resident. The output maps exact glyph shape matches when available, records the palette and pattern-table selection, lists untouched runs in zero page, and reports RAM bytes observed directly supplying writes to `$2000`. `labels` is an optional list of known on-screen strings with their nametable addresses. Supply `[]` to run automatic matching alone.

```json
{"frame": 395, "labels": [{"address": 8841, "text": "PLAYER"}]}
```

```sh
python3 -m forge propose-scene-profile original.nes play.json capture.json candidates.json --mesen /path/to/Mesen
```

Review the suggestions at the planned hook and across relevant host routes. A zero-page span can remain untouched on one replay and be owned elsewhere by the host. Fonts using a different style may require anchors. Metatile collision and enemy definitions remain adapter inputs.

### Authoring native Contra screens

The Contra adapter compiles up to 13 authored Jungle screens into an alternate PRG bank. It uses the game's original scrolling, collision, graphics and enemy routines. The cartridge selects the alternate data when the native level index at `$30` is 0. Each screen has 56 resident supertile IDs in row order and a list of `[X, enemy type, packed Y/attributes]` entries ordered by X. The adapter validates pointers and the BPS round trip against the exact Contra (USA) base.

```sh
python3 -m forge export-native-stage Contra.nes stage.json --adapter contra --screen 0 --screen 1
# Edit the exported terrain and enemy rows.
python3 -m forge build-native-stage Contra.nes stage.json output --adapter contra
```

The command targets the existing Jungle slot. Later campaign IDs and room-count rules come from the original game. Native bosses, new assets, and other stage formats need additional adapter coverage.

### Compiling a room with resident graphics

Use [the resident-art example](resident-art-example.json) to map the scene's terrain, font, player and patrol to tiles already resident in the host's CHR. The project defines collision and can include a wide scrolling room, patrol, dialogue and a stage result. The profile defines palette quadrants, pattern tables, reviewed scratch RAM and optional `$2000` restoration. Wide rooms require vertical nametable mirroring. The output is a scene binary compiled for the same origin as its install profile.

```sh
python3 -m forge assemble-host-level examples/embedded/resident-art-example.json level.bin --origin 0x8000
```

This uses the embedded room's movement and collision. Authoring through the host's native level engine requires a game-specific adapter.

## Reviewing another ROM

In **ROM Lab → Mesen runtime trace → Find stage transitions**, load a version 2 Studio replay that crosses a stage boundary. Narrow the capture to the transition frames. Add a stage RAM address when you have one. The equivalent command is:

```sh
python3 -m forge scan-host original.nes transition.json report.json --first-frame 300 --last-frame 650
```

The report includes executed JSRs with observed returns, their physical PRG offsets, PPU data writes, optional watched RAM changes, and RAM use. Each candidate includes the mapper state observed at its executions, including the active bank, MMC1 PRG mode and serial latch, or MMC3 bank-select byte. The report includes JMP, indirect JMP and RTS targets. Repeat the scan with `--site` to record mapper state at a specific transfer. MMC1 sites with a partial serial write are marked ineligible during the scan. Use `disassemble --mapping report.json --mapping-index 0` to decode a physical PRG offset in a sampled mapper configuration. These are candidates for review. Confirm storage ownership across the host's broader play and resources, including NMI, IRQ, audio, PPU, OAM, CHR, zero page and the CPU stack. A blank-looking PRG span or a quiet RAM span in one replay needs independent review before reuse.

Once those checks identify a reviewed call, write the integration profile and assemble the scene for its mapper's entry address:

```sh
python3 -m forge verify-hook original.nes transition.json reviewed.json parity.json --first-frame 300 --last-frame 650
python3 -m forge assemble scene.asm scene.bin --origin 0x8000
python3 -m forge install-scene original.nes scene.bin reviewed.json extension.bps
```

| Mapper | Scene entry and call window | Required mapper state in the profile |
| --- | --- | --- |
| UxROM (2) | Scene at `$8000`. Call and trampoline in the last 16 KiB at `$C000`. | `resume_bank` holds the old bank selected at `$8000`. The installer finds matching ROM bytes for conflict-safe select writes outside the modified spans. |
| MMC1 (1) | Scene at `$8000`. Call and trampoline in the last 16 KiB at `$C000`. | Use the standard 256 KiB-or-smaller PRG layout in mode 3, at a serial transaction boundary. Set `resume_bank` and the original `prg_ram_disabled` boolean. |
| MMC3 (4) | Scene at `$A000`. Call and trampoline in the last 8 KiB at `$E000`. | Set `resume_bank` for R7 and `bank_select` to the last byte written to the bank-select register. The trampoline restores both. |

`verify-hook` runs the original and an RTS-only detour from cold boot. It checks the observed bank and mapper state, then compares rendered frames, ordered PPU and OAM-DMA writes, hook counts, and any `--watch` RAM bytes. A fixed-window in-bank MMC3 hook can qualify with varying selector values when the call and target are consistent and the last 8 KiB stays mapped at `$E000`. Strict pixel comparison is the default. An explicit `--settle-frames 1` allows pixel differences on the hook frame and records them in the report. The replay establishes parity only for the tested window and inputs.

All profiles also contain `source_sha256`, `site`, `original` (the observed target), and `cave` (the start of a reviewed padding span). Addresses are JSON integers. Padding defaults to $FF. Use `"cave_fill": 0` for a reviewed zero-filled span. Standard linear NES 2.0 headers are accepted for MMC1 and MMC3. The installer validates the hash, the reviewed instruction, overlap, available space, and cartridge layout.

Set `hook` to `jsr` (default), `jmp`, `jmp-indirect`, or `rts`. An indirect jump keeps its original pointer operand. An RTS site needs two reviewed contiguous padding bytes and the trampoline performs the original stack-based return. Pass `--replay transition.json` when installing an RTS scene. The installer and verifier check Mesen's original cold-boot code/data log for both bytes. Coverage applies through the tested replay endpoint. The verifier requires a single observed target for the selected replay window.

CNROM and AxROM use a reviewed resident `scene_address` in the same 32 KiB bank and leave PRG size and mapper registers alone. `resume_bank` is zero for CNROM and the observed active bank for AxROM. MMC1 and MMC3 can also use `scene_address` in their fixed terminal window to avoid expanding the cartridge. Omit it to use the expansion layout in the table. The expanded layout preserves original bank indices, fixed banks, and CHR ROM bytes. The scene returns with RTS, after which the trampoline restores CPU registers and the bank state, then resumes the original transfer.

Supply a scene built for the host's graphics and memory. Signal Depot owns a reserved CHR RAM tile set, suspends interrupts throughout the scene, and redraws its original screen after the return. Another host needs its own reviewed RAM and graphics handoff before it can use this installer. Keep interrupts that depend on the replaced PRG window or device state inactive during the detour. Run a cold-boot regression before distributing a patch. Physical cartridge and flash-cart verification are pending.

## References

- [UxROM bank windows](https://www.nesdev.org/wiki/UxROM) and [bus-conflict-safe writes](https://www.nesdev.org/wiki/Bus_conflict)
- [MMC1 PRG control](https://www.nesdev.org/wiki/INES_Mapper_001) and [MMC3 PRG windows](https://www.nesdev.org/wiki/MMC3)
- [Mesen Lua API](https://github.com/SourMesen/Mesen2/blob/master/UI/Debugger/Documentation/LuaDocumentation.json)
