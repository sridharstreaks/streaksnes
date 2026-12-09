# Batman Switchyard Relay

## Generate a level from a brief

Open the original USA ROM and enter a brief in **Describe your new level**. Choose **Generate level**. Studio plans a themed area, authors its terrain and encounters, draws new background patterns, builds the ROM, and searches for a route from power-on. The same playtest checks that holding Right and the previous run-and-jump routine both fail at the shaft. Successful builds show **Play extension**, **Download patch**, and **Save replay**.

The Batman generator supports cistern, foundry, substation, and rooftop themes. Each layout combines a wall-jump shaft with a trench, catwalk, and terrace arranged for that brief. Every design uses each room focus once. Precision places two enemies and leaves more room for traversal, combat distributes four enemies across the terrain, and recovery leaves the end of its room clear. Enemy encounters use native behaviors and weapons. Studio can use its configured AI model to choose the theme, title, room order, and focus in one bounded request. The local planner can build straight from the brief. The same prompt and JSON design work with an external assistant. The ROM, patching, and emulator playtest stay on the machine running Studio.

## Build the original example

Open the original Batman: The Video Game (USA) ROM in **Games** and click **Build extension**. Use **Play extension** to start at the new area, **Test extension** to verify a clear, or **Download patch** to play from the title screen. Playing from the title takes you through the original street before Switchyard Relay. At the new area's exit, the game resumes its original campaign.

```sh
python3 -m forge extend-batman batman-usa.nes out
python3 -m forge complete-stage out/Batman-Extended.nes out/relay-replay.json --profile batman
python3 -m forge replay out/Batman-Extended.nes out/relay-replay.json
```

The manifest is 15 rows of 64 metatiles, viewed as eight screens of eight columns. `#` is a walkway, `P` is a platform top, `=` is support, and `.` is open. The remaining symbols place decorative tiles. Native encounters are positioned separately and follow the local floor height. Start and exit heights are checked when building. The completion replay checks the new entry and a living return to the campaign with no lives lost.

`switchyard-relay.asm` is the original transition and pointer-routing code for this extension. `switchyard-relay.hex` contains the assembled bytes used by the normal build. Maintain them together by assembling with `asm6f switchyard-relay.asm relay.bin` and exporting the bytes from `relay.bin` as hexadecimal. The cartridge supplies its own art and game engine at build time. The older `switchyard-landing.json` remains usable as a single-screen edit.
