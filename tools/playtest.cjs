#!/usr/bin/env node
'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const {NES, Controller} = require('../web/vendor/jsnes.js');

const [, , romFile, projectFile] = process.argv;
if (!romFile || !projectFile) {
  console.error('Usage: node tools/playtest.cjs CARTRIDGE.nes PROJECT.json');
  process.exit(2);
}

const project = JSON.parse(fs.readFileSync(projectFile, 'utf8'));
let lastFrame;
const nes = new NES({emulateSound: false, onFrame: frame => { lastFrame = frame; }});
nes.loadROM(fs.readFileSync(romFile).toString('latin1'));

const addresses = {room: 5, mode: 6, player: 7, remaining: 8};
const read = name => nes.cpu.mem[addresses[name]];
const frames = count => {
  for (let i = 0; i < count; i++) nes.frame();
};
const tap = (direction, held = 1, released = 2) => {
  const button = Controller['BUTTON_' + direction];
  nes.buttonDown(1, button);
  frames(held);
  nes.buttonUp(1, button);
  frames(released);
};

// The source map provides a route. Every move is then executed through the
// controller port and checked against the cartridge's live CPU memory.
function route(grid, from, target, width) {
  const steps = [['UP', -width], ['DOWN', width], ['LEFT', -1], ['RIGHT', 1]];
  const visited = new Set([from]);
  const queue = [[from, []]];
  for (const [at, path] of queue) {
    if (at === target) return path;
    for (const [direction, delta] of steps) {
      const next = at + delta;
      if (next < 0 || next >= grid.length || visited.has(next) || '#X'.includes(grid[next])) continue;
      visited.add(next);
      queue.push([next, [...path, [direction, next]]]);
    }
  }
  throw new Error('No route from ' + from + ' to ' + target);
}

frames(85);
assert.equal(read('mode'), 0, 'Title screen');
assert.ok(new Set(lastFrame).size > 1, 'Title renders pixels');
tap('START', 5, 18);
const reports = [];
for (const [index, room] of project.rooms.entries()) {
  assert.equal(read('mode'), 1, 'Room is active');
  assert.equal(read('room'), index, 'Room order');
  const grid = room.map.join('');
  assert.equal(read('player'), grid.indexOf('S'), 'Spawn');
  assert.ok(new Set(lastFrame).size > 3, 'Room renders pixels');
  const cores = [];
  for (let i = 0; i < grid.length; i++) if (grid[i] === '*') cores.push(i);
  assert.equal(read('remaining'), cores.length, 'Initial core count');
  let moves = 0;
  for (const target of [...cores, grid.indexOf('D')]) {
    const path = route(grid, read('player'), target, room.map[0].length);
    for (const [direction, next] of path) {
      tap(direction);
      moves++;
      // The final exit moves the player to a different screen.
      if (target === grid.indexOf('D') && next === target) break;
      assert.equal(read('player'), next, room.name + ' player position after ' + direction);
    }
    if (target !== grid.indexOf('D')) {
      assert.equal(nes.cpu.mem[0x300 + target], 1, 'Core collected by cartridge');
    }
  }
  frames(18);
  reports.push({room: room.name, cores: cores.length, controller_moves: moves});
}
assert.equal(read('mode'), 2, 'Victory screen');
assert.ok(new Set(lastFrame).size > 1, 'Victory screen renders pixels');
tap('START', 5, 18);
assert.equal(read('mode'), 1, 'Restart after victory');
assert.equal(read('room'), 0, 'Restart returns to room 1');
console.log(JSON.stringify({result: 'pass', rooms: reports, victory_screen: true, restart: true}, null, 2));
