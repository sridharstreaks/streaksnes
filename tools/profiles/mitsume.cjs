'use strict';

// Moonwell Trials signals. The runner owns the frame budget, branching, and replay.
const A = 1, B = 2, LEFT = 64, RIGHT = 128;
const MAP = [
  {scene: 0x39, next: 0x3a, label: 'Hillside Outskirts'},
  {scene: 0x3a, next: 0x3b, label: 'Reservoir Tunnels'},
  {scene: 0x3b, next: 1, label: 'Warden Courtyard'},
];
const scene = ram => ram[0x41];
const x = ram => ram[0x64];
const pulse = (time, period, on, button) => time % period < on ? button : 0;

function bossHealth(ram) {
  for (let slot = 0x10; slot < 0x20; slot++) {
    if (ram[0x500 + slot] === 79 && ram[0x6d8 + slot] & 0x80) return ram[0x658 + slot];
  }
  return 255;
}

function wardenPolicy(ram, time, step, recovery, options) {
  const at = x(ram);
  const hp = bossHealth(ram);
  const ward = ram[0x9e] & 3;
  const shoot = pulse(step, 9, 4, B);
  if (ram[0x9f] === 1) return RIGHT | pulse(step, 42, 20, A);
  if (hp >= 7) return at < 0x83 ? RIGHT : shoot | pulse(step, 52, 21, A);
  if (hp >= 4) {
    if (at < 0x89) return RIGHT | pulse(step, options.wardPeriod, 10, A);
    if (!(ward & 1)) return pulse(step, 20, 9, A);
    return shoot | pulse(step, 50, 19, A) | (at >= 0x89 ? pulse(step, 28, 5, LEFT) : 0);
  }
  if (!(ward & 2)) return (at >= 0x84 ? LEFT : 0) | pulse(step, 20, 9, A);
  const elapsed = time - recovery;
  if (elapsed < 26) return 0;
  if (elapsed < 39) return RIGHT;
  if (elapsed < 130) return shoot;
  return shoot | pulse(elapsed, 61, 14, A) | (at < 0x84 && ram[0x61] === 0 ? RIGHT : 0);
}

function createPolicy(section, takeoff, {cadence, delay, boost, wardPeriod}) {
  let launch = -1000;
  let wardRecovery;
  return (ram, time) => {
    const at = x(ram);
    // Later scenes begin while the level loader is still fading in.
    const step = time - (section === 0 ? 0 : 350);
    const fire = pulse(step, 10, 5, B);
    let mask = RIGHT | fire | pulse(step, cadence, 24, A);
    if (takeoff !== null && at >= takeoff - 2 && at < takeoff) mask &= ~A;
    if (takeoff !== null && at >= takeoff && at < takeoff + 12) {
      if (ram[0x61] === 0 && time - launch > 36) launch = time;
      const airborne = time - launch;
      mask = RIGHT | fire | (airborne < 25 || (airborne >= boost && airborne < 54) ? A : 0);
    }
    if (section !== 2) return mask;
    if (at >= 0x81 || ram[0x9f] === 1) {
      if ((ram[0x9e] & 2) && wardRecovery === undefined) wardRecovery = time;
      return wardenPolicy(ram, time, step + delay, wardRecovery, {wardPeriod});
    }
    if (at >= 0x5a && at < 0x61) {
      return RIGHT | pulse(step, 8, 4, B) | (step % 53 < 11 || (step % 53 >= 18 && step % 53 < 25) ? A : 0);
    }
    return mask;
  };
}

const timings = [
  {lead: 0, cadence: 48, boost: 26, delay: 0, wardPeriod: 22},
  {lead: 1, cadence: 48, boost: 22, delay: 0, wardPeriod: 22},
  {lead: -1, cadence: 48, boost: 21, delay: 7, wardPeriod: 24},
  {lead: 0, cadence: 52, boost: 19, delay: 13, wardPeriod: 20},
  {lead: 2, cadence: 48, boost: 29, delay: 17, wardPeriod: 18},
  {lead: -2, cadence: 43, boost: 24, delay: 19, wardPeriod: 28},
];

module.exports = ({entry, takeoffs}) => ({
  entry: {
    ...entry, label: 'Moonwell entry',
    reached: ram => scene(ram) === MAP[0].scene && x(ram) === 0x12,
    memory: ram => [[0x41, scene(ram)], [0x64, x(ram)]],
  },
  checkpoints: MAP.map(({scene: current, next, label}, section) => ({
    label: section < 2 ? label + ' cleared' : 'Warden defeated and courtyard cleared',
    reached: ram => scene(ram) === next && (section !== 2 || ram[0x9f] === 1),
    memory: ram => [[0x41, scene(ram)], [0x64, x(ram)], ...(section === 2 ? [[0x9f, 1]] : [])],
    progress: (ram, elapsed) => {
      const at = section > 0 && elapsed < 350 ? 0x10 : Math.min(0x8e, x(ram));
      const hp = bossHealth(ram);
      const damage = hp <= 10 ? 10 - hp : 0;
      const score = at + (section === 2 ? (ram[0x9e] & 3) * 256 + damage * 16 + ram[0x9f] * 1024 : 0);
      return {score, section: label, screen: Math.max(1, Math.min(8, 1 + ((at - 0x10) >> 4))),
        world_x: at, lives: ram[0x7b]};
    },
    reject: (ram, initial) => scene(ram) !== current || ram[0x7b] < initial.lives,
    frames: section === 2 ? 4200 : 3000,
    idleFrames: section === 2 ? 760 : 500,
    policies: timings.map(timing => () => createPolicy(section,
      takeoffs[section] === null ? null : takeoffs[section] + timing.lead, timing)),
  })).concat({
    label: 'Original second section loaded',
    reached: ram => scene(ram) === 1 && ram[0x9f] === 1 && ram[0x44] === 0x34 && ram[0x45] === 0x8f && x(ram) <= 0x16,
    memory: ram => [[0x41, scene(ram)], [0x44, ram[0x44]], [0x45, ram[0x45]], [0x9f, 1]],
    progress: () => ({score: 0, section: 'Campaign transition'}),
    frames: 400,
    policies: [() => () => 0],
  }),
});
