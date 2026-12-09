# NES Forge cartridge extractor

This optional, standalone Node.js tool is from [the-pepsi-kid/Nes-Forge](https://github.com/the-pepsi-kid/Nes-Forge/blob/d82fef6e0b00dec4a3701b6f55b25c17be3f9f03/tools/extract-cartridge.cjs), at commit `d82fef6e0b00dec4a3701b6f55b25c17be3f9f03`. The source is vendored unchanged under Apache-2.0. See the accompanying [LICENSE](LICENSE) and [NOTICE](NOTICE).

From the streaksnes repository root:

```sh
node third_party/nes-forge-extractor/extract-cartridge.cjs examples/cartridges/signal-below.nes /tmp/streaksnes-extraction
node third_party/nes-forge-extractor/extract-cartridge.cjs --self-test
```

Use a fresh local output directory. Open `manifest.json` for the ROM identity, file offsets, and report index. PRG and CHR bank images are saved as raw bytes, and CHR-ROM banks also get grayscale contact sheets. The exported JSON carries physical file offsets. Runtime mapping and game-specific structures such as collision, enemies, and level formats require further investigation.

The extractor keeps its upstream manifest format. Its outputs are standalone inspection files.
