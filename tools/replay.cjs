#!/usr/bin/env node
'use strict';

const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');
const assert = require('node:assert/strict');
const {NES, Controller} = require('../web/vendor/jsnes.js');

const sha256 = data => createHash('sha256').update(data).digest('hex');
const isHash = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
const integer = (value, min, max) => Number.isInteger(value) && value >= min && value <= max;
const buttons = ['A', 'B', 'SELECT', 'START', 'UP', 'DOWN', 'LEFT', 'RIGHT'];

function validateTrace(trace) {
  assert.ok(trace && (trace.version === 1 || trace.version === 2), 'Use a version 1 or 2 replay.');
  assert.ok(isHash(trace.rom_sha256), 'Replay needs a lowercase SHA-256 ROM hash.');
  assert.ok(integer(trace.frames, 1, 36000), 'Replay must contain 1–36,000 frames.');
  assert.ok(Array.isArray(trace.inputs) && Array.isArray(trace.checks) && trace.checks.length,
    'Replay needs input events and at least one checkpoint.');

  let previous = 0;
  for (const event of trace.inputs) {
    assert.ok(Array.isArray(event) && event.length === 2, 'Use [frame, input] for each input event.');
    const [frame, input] = event;
    assert.ok(integer(frame, previous, trace.frames), 'Controller events must be ordered and within the replay.');
    if (trace.version === 1) {
      assert.ok(input === null || buttons.includes(input), 'Use an NES controller button or null.');
    } else {
      assert.ok(integer(input, 0, 255), 'Use an 8-bit controller mask.');
    }
    previous = frame;
  }

  previous = 0;
  for (const check of trace.checks) {
    assert.ok(check && integer(check.frame, previous, trace.frames), 'Checkpoints must be ordered and within the replay.');
    assert.ok(typeof check.label === 'string' && check.label.trim() && check.label.length <= 160,
      'Each checkpoint needs a label of up to 160 characters.');
    const {memory = [], nametable_sha256: nametable, frame_sha256: visual} = check;
    assert.ok(Array.isArray(memory) && (memory.length || isHash(nametable) || isHash(visual)),
      'Each checkpoint needs RAM expectations, a PPU nametable hash or an RGB frame hash.');
    assert.ok(nametable === undefined || isHash(nametable), 'Use a lowercase SHA-256 nametable hash.');
    assert.ok(visual === undefined || (isHash(visual) && check.frame > 0),
      'Use a lowercase SHA-256 frame hash after at least one frame.');
    for (const entry of memory) {
      assert.ok(Array.isArray(entry) && entry.length === 2 && integer(entry[0], 0, 0xffff) &&
        integer(entry[1], 0, 0xff), 'Use [CPU address, byte] pairs for RAM expectations.');
    }
    previous = check.frame;
  }
}

function frameHash(pixels) {
  const rgb = Buffer.alloc(pixels.length * 3);
  for (let pixel = 0, byte = 0; pixel < pixels.length; pixel++, byte += 3) {
    const color = pixels[pixel];
    rgb[byte] = color & 255;
    rgb[byte + 1] = (color >>> 8) & 255;
    rgb[byte + 2] = (color >>> 16) & 255;
  }
  return sha256(rgb);
}

function emulatorROM(rom) {
  assert.ok(rom.length >= 16 && rom.subarray(0, 4).toString('latin1') === 'NES\x1a',
    'Replay requires a headered NES cartridge.');
  assert.ok(!(rom[6] & 4) && (rom[7] & 12) !== 8, 'JSNES replay requires an iNES cartridge without a trainer.');
  assert.ok(rom[4] && 16 + rom[4] * 16384 + rom[5] * 8192 <= rom.length,
    'The cartridge payload does not match the sizes declared in its header.');
  // Match Studio's iNES header normalization while hashing the original bytes.
  const legacy = (rom[7] & 12) !== 0 || rom.subarray(12, 16).some(byte => byte !== 0);
  const highMapper = legacy ? 0 : rom[7] & 0xf0;
  return rom.subarray(0, 7).toString('latin1') + String.fromCharCode(highMapper) +
    '\0'.repeat(8) + rom.subarray(16).toString('latin1');
}

function setButtons(nes, previous, next) {
  for (const [index, button] of buttons.entries()) {
    const bit = 1 << index;
    if ((next ^ previous) & bit) {
      nes[next & bit ? 'buttonDown' : 'buttonUp'](1, Controller['BUTTON_' + button]);
    }
  }
}

function replay(rom, trace, callbacks = {}) {
  validateTrace(trace);
  const digest = sha256(rom);
  assert.equal(digest, trace.rom_sha256, 'Replay cartridge SHA-256 mismatch.');

  const stopAt = callbacks.stopAt;
  const frames = stopAt ?? trace.frames;
  assert.ok(stopAt === undefined || (integer(stopAt, 1, trace.frames) &&
    trace.checks.some(check => check.frame === stopAt)), 'Stop at a checkpoint in this replay.');

  const visualFrames = new Set(trace.checks.filter(check => check.frame_sha256).map(check => check.frame));
  let captureVisual = false;
  let renderedHash;
  const onFrame = visualFrames.size ? pixels => {
    if (captureVisual) renderedHash = frameHash(pixels);
    callbacks.onFrame?.(pixels);
  } : callbacks.onFrame;
  const nes = new NES({
    emulateSound: Boolean(callbacks.onAudioSample),
    sampleRate: 44100,
    onFrame,
    onAudioSample: callbacks.onAudioSample,
  });
  nes.loadROM(emulatorROM(rom));

  const checks = [];
  let input = 0;
  let check = 0;
  let pressed = 0;
  for (let frame = 0; frame <= frames; frame++) {
    callbacks.onStep?.(frame, nes);
    while (trace.checks[check]?.frame === frame) {
      const event = trace.checks[check++];
      for (const [address, expected] of event.memory || []) {
        assert.equal(nes.cpu.mem[address], expected, event.label + ' RAM $' + address.toString(16));
      }
      if (event.nametable_sha256) {
        const visibleTiles = Buffer.from(nes.ppu.nameTable[0].tile.slice(0, 960));
        assert.equal(sha256(visibleTiles), event.nametable_sha256, event.label + ' PPU nametable');
      }
      if (event.frame_sha256) {
        assert.equal(renderedHash, event.frame_sha256, event.label + ' RGB frame');
      }
      checks.push({frame, label: event.label});
    }
    if (frame === stopAt) {
      return {result: 'pass', rom_sha256: digest, frames, checks, snapshot: nes.toJSON()};
    }
    while (trace.inputs[input]?.[0] === frame) {
      const [, value] = trace.inputs[input++];
      const next = trace.version === 2 ? value : (value === null ? 0 : 1 << buttons.indexOf(value));
      setButtons(nes, pressed, next);
      pressed = next;
    }
    if (frame < frames) {
      captureVisual = visualFrames.has(frame + 1);
      if (captureVisual) renderedHash = undefined;
      nes.frame();
    }
  }

  assert.equal(input, trace.inputs.length, 'All controller events consumed');
  assert.equal(check, trace.checks.length, 'All checkpoints visited');
  return {result: 'pass', rom_sha256: digest, frames, checks};
}

if (require.main === module) {
  const [, , rom, trace, option, frame, ...extra] = process.argv;
  if (!rom || !trace || (option !== undefined && (option !== '--until' || !/^\d+$/.test(frame ?? '') || extra.length))) {
    console.error('Usage: node tools/replay.cjs GAME.nes REPLAY.json [--until FRAME]');
    process.exitCode = 2;
  } else {
    try {
      const callbacks = option ? {stopAt: Number(frame)} : {};
      const result = replay(readFileSync(rom), JSON.parse(readFileSync(trace, 'utf8')), callbacks);
      console.log(JSON.stringify(result, null, option ? undefined : 2));
    } catch (error) {
      console.error(error.message);
      process.exitCode = 1;
    }
  }
}

module.exports = {emulatorROM, frameHash, replay, setButtons};
