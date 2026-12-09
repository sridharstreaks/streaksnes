# Tidebreak Station

A native NES platformer about a maintenance engineer crossing a flooded pumping station. Recover three power cells across six continuous scrolling screens, pass the checkpoint, and reach the tide gate to restart the pumps. Keep clear of the patrol drones and the gaps in the causeway.

**Start** begins the course from the title or restarts after a clear. **Left/Right** moves and **A** jumps. The three lights at the upper left show power cells collected. A fall or a collision returns the engineer to the last checkpoint and keeps the recovered cells.

## Build and verify

Install Python 3 with Pillow, GNU Make 4.3 or later, [ASM6f](https://github.com/freem/asm6f), and [Mesen 2](https://github.com/SourMesen/Mesen2). The controller replay was recorded against the game built with ASM6f 1.6 (+ f003), Git blob `993f68310b8fc5dfaa34a0c2782e70d2161ad629`.

```sh
python3 -m pip install -r requirements.txt
make
make verify MESEN=/path/to/Mesen
```

Set `ASM6F=/path/to/asm6f` if the assembler is outside PATH. The cartridge is `build/Tidebreak-Station.nes`, an iNES NROM image with 32 KiB PRG and 8 KiB CHR.

The Mesen test boots the ROM and plays a controller movie through the clear screen. It checks the three pickups and the checkpoint, and compares loaded PPU nametable tiles and palette attributes with the authored map as the camera scrolls. A separate run deliberately falls and checks the respawn.

## Edit the level

Open [levels/tidebreak.tmj](levels/tidebreak.tmj) in [Tiled](https://www.mapeditor.org/). Paint terrain in the **Terrain** layer and place enemies, cells, and markers in **Objects**. The level is 96 × 15 metatiles. Preserve the layer types and the gameplay object's type when moving it. The terrain tiles carry palette and solidity properties.

The editable sprite and background artwork is in [art](art). Keep the PNGs indexed to four colors, with 16-pixel-aligned dimensions. The build converts them to CHR, deduplicates background patterns, and compiles the map into nametable columns, palette attributes, collision, and object positions. ASM6f links the generated data with the original [6502 engine](src/game.asm). The engine plays its own pulse and triangle sequence on the NES APU.

Rebuild after an edit and record new controller inputs before updating the ROM digest in the replay. The committed movie is bound to the exact release cartridge.
