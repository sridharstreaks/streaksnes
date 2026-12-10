#!/usr/bin/env node
'use strict';

const {readFileSync} = require('node:fs');
const assert = require('node:assert/strict');
const {NES, Controller} = require('../web/vendor/jsnes.js');
const {emulatorROM, setButtons} = require('./replay.cjs');

const buttons = ['A', 'B', 'SELECT', 'START', 'UP', 'DOWN', 'LEFT', 'RIGHT'];

function capture(rom, trace, frame) {
  assert.ok(trace && (trace.version === 1 || trace.version === 2), 'Use a version 1 or 2 replay.');
  assert.ok(Array.isArray(trace.inputs), 'Replay needs input events.');
  assert.ok(Number.isInteger(frame) && frame >= 0 && frame <= 100000, 'Choose a frame between 0 and 100,000.');

  let previous = 0;
  for (const event of trace.inputs) {
    assert.ok(Array.isArray(event) && event.length === 2, 'Use [frame, input] for each input event.');
    const [at, value] = event;
    assert.ok(Number.isInteger(at) && at >= previous && at <= frame, 'Controller events must be ordered and within the capture.');
    if (trace.version === 1) {
      assert.ok(value === null || buttons.includes(value), 'Use an NES controller button or null.');
    } else {
      assert.ok(Number.isInteger(value) && value >= 0 && value <= 255, 'Use an 8-bit controller mask.');
    }
    previous = at;
  }

  const nes = new NES({emulateSound: false});
  nes.loadROM(emulatorROM(rom));
  let input = 0;
  let pressed = 0;
  for (let at = 0; at <= frame; at++) {
    while (trace.inputs[input]?.[0] === at) {
      const [, value] = trace.inputs[input++];
      const next = trace.version === 2 ? value : (value === null ? 0 : 1 << buttons.indexOf(value));
      setButtons(nes, pressed, next);
      pressed = next;
    }
    if (at < frame) nes.frame();
  }

  const ppu = nes.ppu;
  const displayed = ppu.ntable1[ppu.f_nTblAddress & 3];
  const table = ppu.nameTable[displayed];
  const attribAt = (tileRow, tileColumn) => (table.attrib[tileRow * 32 + tileColumn] >> 2) & 3;
  const nametable = [...table.tile.slice(0, 960)];
  for (let row = 0; row < 8; row++) {
    for (let column = 0; column < 8; column++) {
      nametable.push(attribAt(row * 4, column * 4) | attribAt(row * 4, column * 4 + 2) << 2
        | attribAt(row * 4 + 2, column * 4) << 4 | attribAt(row * 4 + 2, column * 4 + 2) << 6);
    }
  }
  const chr = Buffer.from(ppu.vramMem.slice(0, 8192));
  return {
    frame,
    nametable,
    nametable_index: displayed,
    bg_pattern_table: ppu.f_bgPatternTable,
    palette: ppu.vramMem.slice(0x3F00, 0x3F20),
    chr: chr.toString('base64'),
  };
}

if (require.main === module) {
  const [, , romFile, traceFile, frameText] = process.argv;
  if (!romFile || !traceFile || !/^\d+$/.test(frameText ?? '')) {
    console.error('Usage: node tools/capture.cjs GAME.nes REPLAY.json FRAME');
    process.exitCode = 2;
  } else {
    try {
      console.log(JSON.stringify(capture(readFileSync(romFile), JSON.parse(readFileSync(traceFile, 'utf8')),
        Number(frameText))));
    } catch (error) {
      console.error(error.message);
      process.exitCode = 1;
    }
  }
}

module.exports = {capture};
