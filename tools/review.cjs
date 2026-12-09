#!/usr/bin/env node
'use strict';

const {readFileSync} = require('node:fs');
const {NES} = require('../web/vendor/jsnes.js');
const {emulatorROM, replay, setButtons} = require('./replay.cjs');

function matches(memory, predicates) {
  return predicates.every(([address, low, high = low]) =>
    memory[address] >= low && memory[address] <= high);
}

function read(path) {
  return JSON.parse(readFileSync(path, 'utf8'));
}

function review(rom, trace, {cases, exit}) {
  const starts = new Map();
  let cleared = false;
  const reference = replay(rom, trace, {
    onStep(frame, nes) {
      if (matches(nes.cpu.mem, exit)) cleared = true;
      for (const test of cases) {
        if (!starts.has(test.id) && matches(nes.cpu.mem, test.enter) && !matches(nes.cpu.mem, test.goal)) {
          starts.set(test.id, frame);
        }
      }
    },
  });
  const events = new Map();
  for (const [frame, button] of trace.inputs) {
    const mask = trace.version === 2 ? button :
      (button === null ? 0 : 1 << ['A', 'B', 'SELECT', 'START', 'UP', 'DOWN', 'LEFT', 'RIGHT'].indexOf(button));
    events.set(frame, mask);
  }
  const image = emulatorROM(rom);
  const probes = [];
  for (const test of cases) {
    const start = starts.get(test.id);
    if (start === undefined) {
      probes.push({id: test.id, label: test.label, status: 'not-reached'});
      continue;
    }
    const nes = new NES({emulateSound: false});
    nes.loadROM(image);
    let pressed = 0;
    let referenceMask = 0;
    let result = 'held';
    let frame = 0;
    const finish = start + test.frames;
    for (; frame <= finish; frame++) {
      const elapsed = frame - start;
      if (elapsed >= 0 && matches(nes.cpu.mem, test.goal)) {
        result = 'bypassed';
        break;
      }
      if (frame === finish) break;
      referenceMask = events.get(frame) ?? referenceMask;
      let mask = referenceMask;
      if (elapsed >= 0) {
        mask = test.keep !== undefined ? (referenceMask & test.keep) : test.held;
        for (const [button, period, on] of test.pulses ?? []) {
          if (elapsed % period < on) mask |= button;
        }
      }
      setButtons(nes, pressed, mask);
      pressed = mask;
      nes.frame();
    }
    probes.push({id: test.id, label: test.label, status: result, frame, start});
  }
  return {completion: {...reference, result: cleared ? 'pass' : 'incomplete'}, probes};
}

if (require.main === module) {
  try {
    const [, , rom, trace, cases] = process.argv;
    console.log(JSON.stringify(review(readFileSync(rom), read(trace), read(cases))));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}

module.exports = {review};
