#!/usr/bin/env node
'use strict';

const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {NES} = require('../web/vendor/jsnes.js');
const {emulatorROM, frameHash, replay, setButtons} = require('./replay.cjs');

const MAX_REPLAY_FRAMES = 36000;

function complete(rom, {entry, checkpoints}, budget) {
  let pixels;
  const nes = new NES({emulateSound: false, onFrame: frame => { pixels = frame; }});
  const image = emulatorROM(rom);
  nes.loadROM(image);
  const inputs = [];
  const checks = [];
  const controls = [];
  let frame = 0;
  let held = 0;
  let spent = 0;

  function step(mask, events) {
    if (mask !== held) {
      setButtons(nes, held, mask);
      events.push([frame, mask]);
      held = mask;
    }
    nes.frame();
    frame++;
    spent++;
  }

  function checkpointCheck(checkpoint) {
    return {frame, label: checkpoint.label, memory: checkpoint.memory(nes.cpu.mem),
      frame_sha256: frameHash(pixels)};
  }

  function stopped(status, checkpoint, best) {
    const {score, ...location} = best ?? {};
    return {status, search_frames: spent, checkpoint: checkpoint.label,
      reached: checks.map(({label, frame}) => ({label, frame})), best: best && location, controls, replay: null};
  }

  let event = 0;
  for (; frame < entry.frames;) {
    if (spent === budget) return stopped('budget-exhausted', entry);
    const mask = entry.inputs[event]?.[0] === frame ? entry.inputs[event++][1] : held;
    step(mask, inputs);
  }
  if (!entry.reached(nes.cpu.mem)) return stopped('entry-not-reached', entry);
  checks.push(checkpointCheck(entry));

  const attempts = [];
  for (const checkpoint of checkpoints) {
    if (checkpoint.reached(nes.cpu.mem)) {
      checks.push(checkpointCheck(checkpoint));
      continue;
    }
    const startFrame = frame;
    const startMask = held;
    const {cpu, mmap, ppu} = nes.toJSON();
    const snapshot = JSON.stringify({cpu, mmap, ppu});
    function restore() {
      nes.fromJSON({...JSON.parse(snapshot), romData: image});
      setButtons(nes, 255, 0);
      setButtons(nes, 0, startMask);
      held = startMask;
      frame = startFrame;
    }
    const origin = checkpoint.progress(nes.cpu.mem, 0);
    let best = origin;
    let passed = false;
    for (const control of checkpoint.controls ?? []) {
      const discardedInputs = [];
      let bypassed = false;
      for (let time = 0; time < control.frames; time++) {
        if (spent === budget || frame === MAX_REPLAY_FRAMES) return stopped('budget-exhausted', checkpoint, best);
        step(control.policy(nes.cpu.mem, time), discardedInputs);
        if (checkpoint.reached(nes.cpu.mem)) {
          bypassed = true;
          break;
        }
        if (checkpoint.reject?.(nes.cpu.mem, origin)) break;
      }
      controls.push({checkpoint: checkpoint.label, label: control.label,
        outcome: bypassed ? 'bypassed' : 'blocked', frames: frame - startFrame});
      if (bypassed) return stopped('challenge-bypassed', checkpoint, best);
      restore();
    }
    for (const [index, createPolicy] of checkpoint.policies.entries()) {
      if (index) restore();
      const policy = createPolicy(nes.cpu.mem);
      const branch = [];
      let lastProgress = frame;
      let furthest = origin.score;
      while (frame - startFrame < checkpoint.frames && frame < MAX_REPLAY_FRAMES) {
        if (spent === budget) return stopped('budget-exhausted', checkpoint, best);
        step(policy(nes.cpu.mem, frame - startFrame), branch);
        const memory = nes.cpu.mem;
        const progress = checkpoint.progress(memory, frame - startFrame);
        if (progress.score > best.score) best = progress;
        if (checkpoint.reached(memory)) {
          inputs.push(...branch);
          checks.push(checkpointCheck(checkpoint));
          attempts.push({checkpoint: checkpoint.label, policies_tried: index + 1});
          passed = true;
          break;
        }
        if (progress.score > furthest) {
          furthest = progress.score;
          lastProgress = frame;
        }
        if (checkpoint.reject?.(memory, origin) ||
            (checkpoint.idleFrames && frame - lastProgress >= checkpoint.idleFrames)) break;
      }
      if (passed) break;
    }
    if (!passed) return stopped('no-route-found', checkpoint, best);
  }

  const trace = {version: 2, rom_sha256: createHash('sha256').update(rom).digest('hex'),
    frames: frame, inputs, checks};
  try {
    replay(rom, trace);
  } catch (error) {
    if (error.code !== 'ERR_ASSERTION') throw error;
    return {...stopped('verification-failed', checkpoints.at(-1)), detail: error.message};
  }
  return {status: 'verified', search_frames: spent, verification_frames: frame,
    attempts, reached: checks.map(({label, frame}) => ({label, frame})), controls, replay: trace};
}

if (require.main === module) {
  try {
    const [, , romFile, name, configFile, limit] = process.argv;
    const budget = Number(limit);
    if (!Number.isInteger(budget) || budget < 1000 || budget > 48000) {
      throw new Error('Choose a completion budget between 1,000 and 48,000 frames.');
    }
    const profiles = {mitsume: './profiles/mitsume.cjs', signal: './profiles/signal.cjs',
      batman: './profiles/batman.cjs'};
    if (!Object.hasOwn(profiles, name)) throw new Error('Unknown completion profile.');
    const profile = require(profiles[name])(JSON.parse(readFileSync(configFile, 'utf8')));
    console.log(JSON.stringify(complete(readFileSync(romFile), profile, budget)));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}

module.exports = {complete};
