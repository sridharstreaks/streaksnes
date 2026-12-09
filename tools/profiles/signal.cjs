'use strict';

// The original Forge room engine exposes its active map and player tile in RAM.
const directions = [[128, 1], [64, -1], [16, -12], [32, 12]];
const ROOM = 5, MODE = 6, PLAYER = 7, CORES = 8, MAP = 0x300;
const WALL = 5, HAZARD = 13, CORE = 21, EXIT = 9;

function directionToGoal(ram) {
  const start = ram[PLAYER];
  const goal = ram[CORES] ? CORE : EXIT;
  const visited = new Set([start]);
  const queue = [[start, 0]];
  for (const [tile, first] of queue) {
    if (ram[MAP + tile] === goal) return first;
    for (const [button, delta] of directions) {
      const next = tile + delta;
      if (next < 0 || next >= 120 || visited.has(next)) continue;
      const cell = ram[MAP + next];
      if (cell === WALL || cell === HAZARD) continue;
      visited.add(next);
      queue.push([next, first || button]);
    }
  }
  return 0;
}

module.exports = ({rooms}) => ({
  entry: {
    frames: 108, inputs: [[85, 8], [90, 0]], label: 'First room loaded',
    reached: ram => ram[MODE] === 1 && ram[ROOM] === 0,
    memory: ram => [[MODE, ram[MODE]], [ROOM, ram[ROOM]]],
  },
  checkpoints: rooms.map((name, index) => ({
    label: name + ' cleared',
    reached: ram => ram[ROOM] === index + 1 && (index + 1 < rooms.length || ram[MODE] === 2),
    memory: ram => [[ROOM, ram[ROOM]], [MODE, ram[MODE]]],
    progress: ram => ({score: 12 - ram[CORES], section: name, cores_remaining: ram[CORES]}),
    frames: 3000,
    policies: [() => directionToGoal],
  })),
});
