# Breakwater for Mighty Final Fight

After Belger falls, his remaining crew takes the docks and tries to escape on the last ship. Round 6 sends the player through the loading dock, flood culvert, and departure platform. Breakwater uses the original game’s controls, combat, collision, sprites, and sound. It adds newly drawn backdrops, a story card, and authored enemy and object placements. The final encounters use native boss routines.

## Build and play

Use the Mighty Final Fight (USA) ROM with SHA-256 `c5700955d6fe4a800b04f9ce7ce1973cb19f9649695a53e55214a23e7e7c48fc`.

```sh
python3 -m forge extend-mighty original.nes campaign
python3 -m forge extend-mighty original.nes preview --quick-play
```

Open the campaign build in Studio or Mesen to start at Round 1. The normal campaign enters Breakwater after Round 5. The quick-play build starts Breakwater after character selection and uses the same combat and stage data. Both builds produce a BPS patch against the original. You can also apply either BPS patch in Studio’s ROM Lab.

## Edit the chapter

Copy [the stage project](breakwater.json) and pass it with `--stage`. Each area has four rows of 32-pixel backdrop motifs and a set of native encounter records. The original walking lanes, collision definitions, and encounter triggers stay in place. Encounter records specify the horizontal page, horizontal byte, vertical page, vertical byte, and native actor ID. The compiler checks layout widths, asset capacity, encounter order, required triggers, the exact ROM revision, and the BPS round trip.

## ROM-only workflow evidence

Studio identified the MMC3 cartridge and found a deterministic controller replay from power-on to live combat. The original game reused logical PRG indices above its physical bank count. The native adapter mirrors those original banks in the expanded cartridge and places the new assets in a separate map and CHR bank. Format discovery still needed manual analysis of executed code and corroboration from the CadEditor layout configuration. A controlled round-transition replay exercises the production detour through the same native loader used by the campaign.

- [CadEditor supported games](https://github.com/spiiin/CadEditor/blob/master/CadEditor/cad_editor_supported_games.txt)
- [Mighty Final Fight RAM map](https://datacrystal.tcrf.net/wiki/Mighty_Final_Fight/RAM_map)
