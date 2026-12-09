#!/usr/bin/env node
'use strict';

const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {NES} = require('../web/vendor/jsnes.js');
const {emulatorROM, frameHash, replay, setButtons} = require('./replay.cjs');

const A = 1, B = 2, START = 8, UP = 16, DOWN = 32, LEFT = 64, RIGHT = 128;
const STEP = 96;
const MAX_ARCHIVE = 32;
const jump = direction => [[0, direction | A | B], [24, direction | B],
  [48, direction | A | B], [72, direction | B]];
const actions = [jump(RIGHT), [[0, RIGHT | B]], jump(LEFT), [[0, LEFT | B]],
  [[0, UP | B]], [[0, DOWN | B]], jump(0), [[0, RIGHT]], [[0, LEFT]], [[0, 0]]]
  .map(inputs => ({frames: STEP, inputs}));
const menuActions = [START, A].map(button => ({frames: 4 * STEP, inputs: [[0, button], [12, 0]]}));
// Some cartridges accept Start once to leave a splash and again to enter the game.
menuActions.push({frames: 6 * STEP,
  inputs: Array.from({length: 6}, (_, index) => [[index * STEP, START], [index * STEP + 12, 0]]).flat()});

function screen(pixels) {
  const result = new Uint8Array(16 * 15);
  for (let row = 0; row < 15; row++) {
    for (let column = 0; column < 16; column++) {
      let light = 0;
      for (let y = 2; y < 16; y += 4) {
        for (let x = 2; x < 16; x += 4) {
          const color = pixels[(row * 16 + y) * 256 + column * 16 + x];
          light += 77 * (color & 255) + 150 * ((color >>> 8) & 255) + 29 * ((color >>> 16) & 255);
        }
      }
      result[row * 16 + column] = light >>> 16;
    }
  }
  return result;
}

function distance(a, b) {
  let difference = 0;
  for (let i = 0; i < a.length; i++) difference += Math.abs(a[i] - b[i]);
  return difference / a.length;
}

function ramDifference(current, idle) {
  let changed = 0;
  for (let i = 0; i < idle.length; i++) changed += current[i] !== idle[i];
  return changed;
}

function inputEvents(checkpoint) {
  const path = [];
  for (let state = checkpoint; state.parent; state = state.parent) path.push(state);
  let last = 0;
  return path.reverse().flatMap(({parent, action}) => action.flatMap(([offset, mask]) => {
    if (mask === last) return [];
    last = mask;
    return [[parent.frame + offset, mask]];
  }));
}

function discover(rom, budget, depth) {
  const digest = createHash('sha256').update(rom).digest('hex');
  let pixels;
  const nes = new NES({emulateSound: false, onFrame: frame => { pixels = frame; }});
  const data = emulatorROM(rom);
  nes.loadROM(data);
  let used = 0;
  let held = 0;

  function advance(frames, action) {
    let event = 0;
    for (let frame = 0; frame < frames; frame++) {
      if (action[event]?.[0] === frame) {
        const next = action[event++][1];
        setButtons(nes, held, next);
        held = next;
      }
      nes.frame();
    }
    used += frames;
  }

  function save(state) {
    // The emulator already owns this cartridge. Keep only mutable state in the archive.
    const {cpu, mmap, ppu} = nes.toJSON();
    state.snapshot = JSON.stringify({cpu, mmap, ppu});
    state.held = held;
    state.hash = frameHash(pixels);
    state.visits = 0;
    return state;
  }

  function restore(state) {
    nes.fromJSON({...JSON.parse(state.snapshot), romData: data});
    setButtons(nes, 255, 0);
    setButtons(nes, 0, state.held);
    held = state.held;
  }

  const archive = [];
  const scenes = [];
  for (const frame of [120, 312]) {
    const previous = archive.at(-1);
    advance(frame - (previous?.frame ?? 0), [[0, 0]]);
    const image = screen(pixels);
    archive.push(save({frame, image, score: 0}));
    scenes.push(image);
  }

  const results = [];
  while (used + 2 * STEP <= budget) {
    const pending = archive.filter(state => state.visits < actions.length + menuActions.length &&
      state.frame + STEP <= depth);
    if (!pending.length) break;
    pending.sort((a, b) => (b.score - 2 * b.visits) - (a.score - 2 * a.visits));
    const parent = pending[0];

    const options = parent.responded ? [...actions, ...menuActions] : [...menuActions, ...actions];
    const {frames, inputs: action} = options[parent.visits++];
    if (parent.frame + frames > depth) continue;
    if (!parent.idle) parent.idle = new Map();
    const cached = parent.idle.get(frames);
    if (used + frames * (cached ? 1 : 2) > budget) continue;
    if (!cached) {
      restore(parent);
      advance(frames, [[0, 0]]);
      parent.idle.set(frames, {image: screen(pixels), ram: nes.cpu.mem.slice(0, 2048)});
    }
    const idle = parent.idle.get(frames);
    restore(parent);
    advance(frames, action);
    const image = screen(pixels);
    const response = distance(image, idle.image);
    const ram = ramDifference(nes.cpu.mem, idle.ram);
    const reacted = action[0][1] !== 0 && (response >= 0.16 || ram >= 8);
    const novelty = scenes.reduce((nearest, previous) => Math.min(nearest, distance(image, previous)), Infinity);
    if (novelty < 0.28 || (action[0][1] !== 0 && !reacted)) continue;

    const travel = distance(image, parent.image);
    const score = parent.score * 0.88 + Math.min(novelty * 2, 2) + Math.min(response, 1) +
      Math.min(travel, 1) + Math.min(ram / 100, 0.4);
    const responded = parent.responded || reacted;
    const directional = parent.directional || Boolean(reacted && (action[0][1] & (UP | DOWN | LEFT | RIGHT)));
    const state = save({parent, action, frame: parent.frame + frames, image, responded, directional, score});
    archive.push(state);
    scenes.push(image);
    if (responded) results.push(state);
    if (archive.length > MAX_ARCHIVE) {
      const evict = archive.filter(candidate => candidate.parent).reduce((worst, candidate) =>
        candidate.score - candidate.visits < worst.score - worst.visits ? candidate : worst);
      archive.splice(archive.indexOf(evict), 1);
      delete evict.snapshot;
    }
  }

  results.sort((a, b) => Number(b.directional) - Number(a.directional) || b.score - a.score);
  let replayMismatches = 0;
  let verificationFrames = 0;
  for (const state of results.slice(0, 12)) {
    const path = [];
    for (let visit = state; visit.parent; visit = visit.parent) path.push(visit);
    const stride = Math.max(1, Math.ceil(path.length / 6));
    const checks = path.filter((_, index) => index % stride === 0).reverse().map(candidate => ({
      frame: candidate.frame,
      label: candidate === state ? (state.directional ? 'Directional response' : 'Input-driven transition') : 'Exploration checkpoint',
      frame_sha256: candidate.hash,
    }));
    const trace = {version: 2, rom_sha256: digest, frames: state.frame, inputs: inputEvents(state), checks};
    verificationFrames += state.frame;
    try {
      replay(rom, trace);
    } catch (error) {
      if (error.code !== 'ERR_ASSERTION') throw error;
      replayMismatches++;
      continue;
    }
    return {status: 'replay-verified-candidate', input_response: state.directional ? 'directional' : 'transition',
      search_frames: used, verification_frames: verificationFrames,
      candidates: results.length,
      replay_mismatches: replayMismatches, replay: trace};
  }
  return {status: 'no-verified-candidate', search_frames: used, verification_frames: verificationFrames,
    candidates: results.length,
    replay_mismatches: replayMismatches, replay: null};
}

try {
  const [budget, depth] = process.argv.slice(2).map(Number);
  if (!Number.isInteger(budget) || budget < 1000 || budget > 120000 ||
      !Number.isInteger(depth) || depth < 500 || depth > 36000) {
    throw new Error('Choose a search budget of 1,000–120,000 frames and route depth of 500–36,000 frames.');
  }
  console.log(JSON.stringify(discover(readFileSync(0), budget, depth)));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
