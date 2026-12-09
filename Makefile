PYTHON ?= python3
ASM6F ?= asm6f
MESEN ?= Mesen

.PHONY: all verify clean
all: build/Tidebreak-Station.nes

build/assets.inc build/game.chr &: tools/assets.py levels/tidebreak.tmj art/background.png art/sprites.png art/palettes.json
	$(PYTHON) tools/assets.py

build/Tidebreak-Station.nes: src/game.asm build/assets.inc build/game.chr tools/verify.py
	$(ASM6F) -q src/game.asm $@
	$(PYTHON) tools/verify.py cartridge $@

verify: build/Tidebreak-Station.nes
	$(PYTHON) tools/verify.py replay "$(MESEN)" build/Tidebreak-Station.nes

clean:
	rm -rf build
