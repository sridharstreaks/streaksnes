#!/usr/bin/env node
'use strict';

const {readFileSync} = require('node:fs');
const assert = require('node:assert/strict');
const {NES, Controller} = require('../web/vendor/jsnes.js');
const {emulatorROM, frameHash} = require('./replay.cjs');

const buttons = ['A', 'B', 'SELECT', 'START', 'UP', 'DOWN', 'LEFT', 'RIGHT'];
const integer = (value, min, max) => Number.isInteger(value) && value >= min && value <= max;
const MAX_FRAMES = 100000;

function validateStep(step) {
  assert.ok(step && typeof step === 'object' && !Array.isArray(step), 'Each step must be an object.');
  const keys = Object.keys(step);
  const [key] = keys;
  const one = keys.length === 1;
  if (key === 'frames') {
    assert.ok(one && integer(step.frames, 0, MAX_FRAMES), 'frames needs one count of 0-' + MAX_FRAMES + '.');
  } else if (key === 'tap') {
    assert.ok(buttons.includes(step.tap), 'Use an NES controller button.');
    assert.ok(keys.every(name => name === 'tap' || name === 'held' || name === 'released'),
      'tap accepts held and released counts.');
    assert.ok(integer(step.held ?? 1, 1, 600) && integer(step.released ?? 2, 1, 600),
      'tap counts are 1-600 frames.');
  } else if (key === 'hold' || key === 'release') {
    assert.ok(one && buttons.includes(step[key]), key + ' takes one NES controller button.');
  } else if (key === 'ram') {
    assert.ok(one && step.ram && typeof step.ram === 'object' && Object.keys(step.ram).length,
      'ram maps addresses to bytes.');
    for (const [address, value] of Object.entries(step.ram)) {
      const parsed = Number(address);
      assert.ok(integer(parsed, 0, 0x7ff) || integer(parsed, 0x6000, 0x7fff),
        'RAM addresses are 0-$7FF or $6000-$7FFF.');
      assert.ok(integer(value, 0, 0xff), 'RAM expectations are bytes.');
    }
  } else if (key === 'pixels') {
    assert.ok(one && integer(step.pixels, 1, 64), 'pixels needs a distinct-color minimum of 1-64.');
  } else if (key === 'frame_sha256') {
    assert.ok(one && /^[a-f0-9]{64}$/.test(step.frame_sha256), 'Use a lowercase SHA-256 frame hash.');
  } else {
    assert.fail('Unknown step ' + key + '.');
  }
}

function validate(script) {
  assert.ok(script && Array.isArray(script.tests) && script.tests.length >= 1 && script.tests.length <= 64,
    'Provide 1-64 tests.');
  for (const test of script.tests) {
    assert.ok(test && typeof test.name === 'string' && test.name.trim() && test.name.length <= 120,
      'Each test needs a name of up to 120 characters.');
    assert.ok(Array.isArray(test.steps) && test.steps.length >= 1 && test.steps.length <= 512,
      'Each test needs 1-512 steps.');
    for (const step of test.steps) validateStep(step);
  }
}

function play(rom, test) {
  let lastFrame;
  const nes = new NES({emulateSound: false, onFrame: pixels => { lastFrame = pixels; }});
  nes.loadROM(emulatorROM(rom));
  let frame = 0;
  const advance = count => {
    assert.ok(frame + count <= MAX_FRAMES, 'A test may run at most ' + MAX_FRAMES + ' frames.');
    for (let index = 0; index < count; index++) nes.frame();
    frame += count;
  };
  for (const step of test.steps) {
    if (step.frames !== undefined) {
      advance(step.frames);
    } else if (step.tap !== undefined) {
      const button = Controller['BUTTON_' + step.tap];
      nes.buttonDown(1, button);
      advance(step.held ?? 1);
      nes.buttonUp(1, button);
      advance(step.released ?? 2);
    } else if (step.hold !== undefined) {
      nes.buttonDown(1, Controller['BUTTON_' + step.hold]);
    } else if (step.release !== undefined) {
      nes.buttonUp(1, Controller['BUTTON_' + step.release]);
    } else if (step.ram !== undefined) {
      for (const [address, value] of Object.entries(step.ram)) {
        assert.equal(nes.cpu.mem[Number(address)], value,
          'RAM $' + Number(address).toString(16).toUpperCase() + ' at frame ' + frame);
      }
    } else if (step.pixels !== undefined) {
      assert.ok(new Set(lastFrame).size >= step.pixels, 'Rendered pixels at frame ' + frame);
    } else if (step.frame_sha256 !== undefined) {
      assert.equal(frameHash(lastFrame), step.frame_sha256, 'Frame hash at frame ' + frame);
    }
  }
  return frame;
}

function run(rom, script) {
  validate(script);
  const tests = script.tests.map(test => {
    try {
      const frames = play(rom, test);
      return {name: test.name, result: 'pass', frames};
    } catch (error) {
      return {name: test.name, result: 'fail', error: error.message};
    }
  });
  const failed = tests.filter(test => test.result !== 'pass').length;
  return {result: failed ? 'fail' : 'pass', tests_run: tests.length, failed, tests};
}

if (require.main === module) {
  const [, , romFile, scriptFile] = process.argv;
  if (!romFile || !scriptFile) {
    console.error('Usage: node tools/test-game.cjs GAME.nes TESTS.json');
    process.exitCode = 2;
  } else {
    try {
      const report = run(readFileSync(romFile), JSON.parse(readFileSync(scriptFile, 'utf8')));
      console.log(JSON.stringify(report, null, 2));
      process.exitCode = report.result === 'pass' ? 0 : 1;
    } catch (error) {
      console.error(error.message);
      process.exitCode = 1;
    }
  }
}

module.exports = {run, validate};
