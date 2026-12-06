# Embedded hook compatibility

This matrix reports bounded controller replays with Mesen Community Edition 2.2.1. The released-ROM rows use exact ROM revisions. Their boot or transition replays cover the stated frames. The generated fixtures exercise both story choices and return to the original host.

| Released ROM | Mapper | Frames | Outcome |
| --- | --- | --- | --- |
| Contra (USA), `26541a55` | UxROM (2) | 411–446 | Strict no-op parity at the stage entrance. 1 scene entry and 12,507 matching video writes. |
| Raven's Gate, `5bdbd947` | MMC1 (1) | 274–338 | Strict no-op parity. 33 scene entries and 18,029 matching video writes. |
| Batman, `b309ba13` | MMC3 (4) | 3686–3720 | Rejected. The reviewed site had multiple observed MMC3 selector values. |
| Mitsume ga Tooru translation, `1ae2fbf0` | MMC3 (4) | 100–334 | Rejected. Two reviewed candidates differed in video-register writes at frame 135 with both expansion and in-bank placement. |
| Street Fighter 2010, `c95149c3` | MMC3 (4) | 100–334 | Scan completed. No eligible fixed-window candidate was observed in this boot replay. |

A rejection applies to the attempted site and replay. The 10-ROM-per-mapper target and a real MMC3 hook pass remain open.

| Generated fixture | Mappers | Evidence |
| --- | --- | --- |
| Signal Depot interlude | 1, 2, 3, 4, 7 | Both choices cold-booted in JSNES and Mesen. The host consumed two distinct result bytes and rendered two distinct destination screens. |
| Signal Depot scrolling level | 1, 2, 4 | The room replay traversed the wide map, advanced dialogue and returned to the host. A UxROM variant exercised the level-completion stage ID. |
| Transfer and mapper-state fixtures | 1, 2, 4 | No-op parity covers JSR plus direct JMP, indirect JMP and padded stack-based RTS on UxROM. A partial MMC1 latch or varying resume state blocks qualification. |

## Running a corpus

```sh
python3 -m forge verify-corpus manifest.json report.json --mesen /path/to/Mesen
```

Give each case a name, its source type, paths relative to the manifest, a replay window, and a reviewed profile. A null profile records a scan-only row. Keep legally obtained ROMs and integration profiles local.

```json
{"version":1,"cases":[{"name":"My cartridge","kind":"released","rom":"game.nes","replay":"replay.json","profile":null,"first_frame":300,"last_frame":650,"watches":[]}]}
```

For a no-op experiment, replace `null` with a profile object as described in the [integration guide](README.md). Reports group released cartridges and fixtures separately and preserve explicit rejection and missing-input results.
