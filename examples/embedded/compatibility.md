# Embedded hook compatibility

This matrix reports bounded controller replays with Mesen Community Edition 2.2.1. The released-ROM rows use exact ROM revisions. Their boot or transition replays cover the stated frames. The generated fixtures exercise both story choices and return to the original host.

| Released ROM | Mapper | Frames | Outcome |
| --- | --- | --- | --- |
| Contra (USA), `26541a55` | UxROM (2) | 411–446 | Strict no-op parity at the stage entrance. 1 scene entry and 12,507 matching video writes. |
| Raven's Gate, `5bdbd947` | MMC1 (1) | 274–338 | Strict no-op parity. 33 scene entries and 18,029 matching video writes. |
| Batman, `b309ba13` | MMC3 (4) | 3686–3720 | Strict in-bank no-op parity. 35 scene entries and 9,544 matching video writes. The earlier bank-switching profile was rejected because the site saw two selector values. |
| Mitsume ga Tooru translation, `1ae2fbf0` | MMC3 (4) | 100–334 | Rejected. Two reviewed candidates differed in video-register writes at frame 135 with both expansion and in-bank placement. |
| Street Fighter 2010, `c95149c3` | MMC3 (4) | 100–334 | Scan completed. No eligible fixed-window candidate was observed in this boot replay. |

A rejection applies to the attempted site and replay. The corpus covers five released revisions with three strict parity passes.

| Mapper | Released revisions | Strict parity passes | Remaining to ten |
| --- | ---: | ---: | ---: |
| MMC1 (1) | 1 | 1 | 9 |
| UxROM (2) | 1 | 1 | 9 |
| CNROM (3) | 0 | 0 | 10 |
| MMC3 (4) | 3 | 1 | 7 |
| AxROM (7) | 0 | 0 | 10 |

Contra also has a separate cold-boot story proof at the game's initial stage entrance. The two choices write native level IDs 0 and 1 to `$30`. Mesen confirmed that the game then loaded Jungle and Base 1 and reached active gameplay in both runs.

The native Contra adapter verified a separate bank-set variant. Mesen read the authored Jungle terrain and enemies from physical bank 10. The tested intro frame matched the original, two Jungle gameplay frames differed, and the independently probed Base 1 frame still matched the original. This variant uses the existing Jungle stage ID.

| Generated fixture | Mappers | Evidence |
| --- | --- | --- |
| Signal Depot interlude | 1, 2, 3, 4, 7 | Both choices cold-booted in JSNES and Mesen. The host consumed two distinct result bytes and rendered two distinct destination screens. |
| Signal Depot scrolling level | 1, 2, 4 | The room replay traversed the wide map, advanced dialogue and returned to the host. A UxROM variant exercised the level-completion stage ID. |
| Signal Depot resident-art level | 2 | A new scrolling room used the host's resident tiles and palette, displayed dialogue, and returned stage ID 2. The proof ran in JSNES and Mesen. |
| Transfer and mapper-state fixtures | 1, 2, 4 | No-op parity covers JSR plus direct JMP, indirect JMP and padded stack-based RTS on UxROM. The RTS proof checks the displaced bytes in Mesen's code/data log. A partial MMC1 latch or varying resume state blocks bank-switching hooks. |

## Running a corpus

```sh
python3 -m forge verify-corpus manifest.json report.json --mesen /path/to/Mesen
```

Give each case a name, its source type, paths relative to the manifest folder, a replay window, and a reviewed profile. Keep ROM and replay files inside that folder or its subfolders. A null profile records a scan-only row. Keep legally obtained ROMs and integration profiles local.

```json
{"version":1,"cases":[{"name":"My cartridge","kind":"released","rom":"game.nes","replay":"replay.json","profile":null,"first_frame":300,"last_frame":650,"watches":[]}]}
```

For a no-op experiment, replace `null` with a profile object as described in the [integration guide](README.md). Reports group released cartridges and fixtures separately and preserve explicit rejection and missing-input results.

## Failure taxonomy

The JSON report lists blockers by reason and counts unique SHA-256 revisions for each mapper. A second profile for the same revision adds an experiment without inflating coverage.

| Where the experiment stopped | Report reasons |
| --- | --- |
| Inputs and replay | `rom-input-unavailable`, `rom-input-rejected`, `replay-input-unavailable`, `replay-input-rejected` |
| Scan and review | `scan-rejected`, `scan-capped`, `no-stable-site`, `profile-required` |
| Installation | `profile-install-rejected` |
| Replay hook evidence | `unstable-or-unobserved-transfer`, `target-mismatch`, `resume-state-mismatch`, `rts-padding-used` |
| Differential replay | `hit-count-mismatch`, `runtime-trace-mismatch`, `pixel-mismatch`, `verification-rejected` |

The corpus records the observed failures for the attempted sites. Batman's bank-switching profile encountered varying selector values. Mitsume's attempted hooks changed video-register writes. The Street Fighter 2010 boot window did not produce a stable candidate.
