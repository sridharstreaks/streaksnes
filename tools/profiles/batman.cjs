'use strict';

const X = 0xd4, PAGE = 0xd3, HEALTH = 0xb7, LIVES = 0xbe, STAGE = 0xe8;
const RELAY = 0x100;
const horizontal = ram => ram[PAGE] * 256 + ram[X];
const proof = ram => [[PAGE, ram[PAGE]], [X, ram[X]], [HEALTH, ram[HEALTH]], [STAGE, ram[STAGE]]];

const rhythms = [[48, 20, 0, 10], [48, 20, 13, 10], [48, 20, 27, 10], [40, 18, 0, 8],
  [42, 20, 11, 8], [56, 22, 0, 7], [34, 16, 12, 8], [55, 18, 22, 6]];

const streetPolicy = ([cycle, hold, phase, attacks]) => (ram, time) =>
  128 | ((time + phase) % cycle < hold ? 1 : 0) | (time % attacks < 3 ? 2 : 0);

function shaftPolicy(pace, hop) {
  return (ram, time) => {
    const offset = time - pace;
    if (offset < 0) return 129;
    if (offset < 2) return 128;
    if (offset < 2 + hop) return 129;
    if (offset < 4 + hop) return 64;
    if (offset < 20 + hop) return 65;
    return 128 | (time % 28 < 12 ? 1 : 0);
  };
}

function relayProfile(entry, generated) {
  const entrance = entry.checks[0];
  const profile = {
    entry: {...entry, label: entrance.label,
      reached: ram => entrance.memory.every(([address, value]) => ram[address] === value),
      memory: () => entrance.memory},
    checkpoints: [{
      label: generated ? 'New area cleared and original campaign resumed' : 'Switchyard Relay cleared and original campaign resumed',
      reached: ram => ram[RELAY] === 0 && ram[STAGE] === 2 && ram[0xd0] === 4 && ram[LIVES] === 2 && ram[HEALTH] > 0,
      memory: ram => [...proof(ram), [RELAY, ram[RELAY]], [0xd0, ram[0xd0]], [LIVES, ram[LIVES]]],
      progress: ram => ({score: horizontal(ram), section: 'Switchyard Relay',
        screen: ram[PAGE] + 1, world_x: horizontal(ram), lives: ram[LIVES]}),
      reject: (ram, start) => ram[LIVES] < start.lives,
      frames: 4550,
      idleFrames: 420,
      policies: rhythms.map(rhythm => () => streetPolicy(rhythm)),
    }],
  };
  if (generated) {
    const finish = profile.checkpoints[0];
    profile.checkpoints.unshift({
      ...finish, label: 'Alternating wall jumps cleared the shaft', frames: 190, idleFrames: 0,
      reached: ram => ram[RELAY] === 0x80 && horizontal(ram) >= 255 && ram[0xd1] <= 104,
      memory: ram => [...proof(ram), [0xd1, ram[0xd1]], [RELAY, ram[RELAY]]],
      policies: [24, 28, 32, 36].flatMap(pace => [8, 12, 16].map(hop => () => shaftPolicy(pace, hop))),
      controls: [{label: 'Hold Right', policy: () => 128, frames: 230},
        {label: 'Repeat the old run, jump and attack rhythm', policy: streetPolicy(rhythms[0]), frames: 300}],
    });
  }
  return profile;
}

module.exports = ({entry, relay, generated}) => relay ? relayProfile(entry, generated) : ({
  entry: {
    ...entry, label: 'Opening street loaded',
    reached: ram => ram[0xd0] === 1 && ram[PAGE] === 0 && ram[STAGE] === 0 && ram[HEALTH] > 0,
    memory: proof,
  },
  checkpoints: [{
    label: 'Street route crossed',
    reached: ram => horizontal(ram) >= 0x120 && ram[STAGE] === 0 && ram[HEALTH] > 0,
    memory: proof,
    progress: ram => ({score: horizontal(ram), section: 'Opening street',
      screen: ram[PAGE] + 1, world_x: horizontal(ram), lives: ram[LIVES]}),
    reject: (ram, start) => ram[LIVES] < start.lives,
    frames: 1000,
    idleFrames: 180,
    policies: [0, 8, 16, 24, 32, 40].map(phase => () => (ram, time) =>
      128 | ((time + phase) % 48 < 20 ? 1 : 0) | (time % 10 < 4 ? 2 : 0)),
  }],
});
