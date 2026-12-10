'use strict';

const $ = id => document.getElementById(id);
const make = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
};
const click = (id, action) => $(id).addEventListener('click', action);
const tiles = {
  '.': ['Floor', '·'], '#': ['Wall', ''], S: ['Spawn', '●'],
  '*': ['Core', '◆'], D: ['Exit', '▣'], X: ['Hazard', '×'], E: ['Enemy', '☠'],
};
const state = {project: null, selected: 0, brush: '#', base: null, build: null, review: null,
  tab: 'project', cartridge: null, rom: null, romName: '', start: 0, page: [], tile: 0, ink: 3, edits: new Map()};
const defaultPixelColors = ['#171825', '#5a5270', '#b07d97', '#ffbb9c'];
let pixelColors = defaultPixelColors;

async function api(path, data) {
  const response = await fetch('/api/' + path, data === undefined ? undefined : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Request failed.');
  return result;
}

function status(where, message = '', error = false) {
  const node = $(where + '-status');
  node.textContent = message;
  node.classList.toggle('error', error);
}

function task(where, callback) {
  return async (...args) => {
    try {
      await callback(...args);
    } catch (error) {
      status(where, error.message || String(error), true);
    }
  };
}

function onFile(id, where, callback) {
  $(id).addEventListener('change', task(where, async event => {
    const file = event.target.files[0];
    event.target.value = '';
    if (file) await callback(file);
  }));
}

async function binary(file) {
  if (file.size > 16 * 1024 * 1024) throw new Error('This file is larger than 16 MiB.');
  const bytes = new Uint8Array(await file.arrayBuffer());
  const blocks = [];
  for (let i = 0; i < bytes.length; i += 8192) blocks.push(String.fromCharCode(...bytes.subarray(i, i + 8192)));
  return btoa(blocks.join(''));
}

async function fileJSON(file, maxBytes = 256 * 1024) {
  if (file.size > maxBytes) throw new Error('This JSON file is larger than ' + maxBytes / 1024 + ' KiB.');
  return JSON.parse(await file.text());
}

function download(name, value, isBinary = false) {
  const content = isBinary ? Uint8Array.from(atob(value), c => c.charCodeAt(0)) : JSON.stringify(value, null, 2) + '\n';
  const url = URL.createObjectURL(new Blob([content], {type: isBinary ? 'application/octet-stream' : 'application/json'}));
  const link = make('a');
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}

function filename(text) {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'streaksnes';
}

class Playtest {
  constructor(slot, onState) {
    this.node = $('game-player').content.firstElementChild.cloneNode(true);
    $(slot).append(this.node);
    this.ctx = this.node.querySelector('canvas').getContext('2d', {alpha: false});
    this.buffer = this.ctx.createImageData(256, 240);
    this.held = new Map();
    this.pointers = new Map();
    this.paused = false;
    this.visible = false;
    this.onState = onState;
    this.controls = {};
    for (const control of this.node.querySelectorAll('[data-control]')) this.controls[control.dataset.control] = control;
    this.controls.pause.addEventListener('click', () => {
      if (!this.nes) return;
      this.paused = !this.paused;
      this.controls.pause.textContent = this.paused ? 'Resume' : 'Pause';
      this.onState(this.paused ? 'Paused' : 'Running');
    });
    this.controls.reset.addEventListener('click', () => this.load(this.rom));
    this.controls.sound.addEventListener('click', () => this.toggleSound());
    for (const pad of this.node.querySelectorAll('[data-pad]')) {
      pad.addEventListener('pointerdown', event => {
        if (event.button !== 0) return;
        event.preventDefault();
        pad.setPointerCapture(event.pointerId);
        const source = Symbol('touch button');
        this.pointers.set(event.pointerId, {source, at: performance.now()});
        this.press(pad.dataset.pad, source, true);
      });
      for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
        pad.addEventListener(type, event => {
          const saved = this.pointers.get(event.pointerId);
          if (!saved) return;
          this.pointers.delete(event.pointerId);
          const delay = type === 'pointerup' ? Math.max(0, 92 - (performance.now() - saved.at)) : 0;
          setTimeout(() => this.press(pad.dataset.pad, saved.source, false), delay);
        });
      }
      pad.addEventListener('click', event => {
        if (event.detail) return;
        this.press(pad.dataset.pad, 'focus-' + pad.dataset.pad, true);
        setTimeout(() => this.press(pad.dataset.pad, 'focus-' + pad.dataset.pad, false), 140);
      });
    }
    this.ready(false);
  }

  ready(enabled) {
    for (const button of this.node.querySelectorAll('button')) button.disabled = !enabled;
  }

  clear() {
    this.release();
    this.nes = null;
    this.rom = null;
    this.ready(false);
    this.ctx.clearRect(0, 0, 256, 240);
  }

  load(data, snapshot = null) {
    if (!data) return;
    this.clear();
    this.rom = data;
    this.paused = false;
    this.controls.pause.textContent = 'Pause';
    try {
      this.nes = new jsnes.NES({
        onFrame: rgb => this.draw(rgb),
        onAudioSample: (left, right) => this.sample(left, right),
        emulateSound: true,
        sampleRate: this.audio?.sampleRate || 44100,
      });
      this.nes.loadROM(atob(data));
      if (snapshot) this.nes.fromJSON(snapshot);
      this.ready(true);
      this.onState('Running');
    } catch (error) {
      this.nes = null;
      this.ready(false);
      this.onState('Preview unavailable', error);
    }
  }

  draw(rgb) {
    const data = this.buffer.data;
    for (let i = 0, offset = 0; i < rgb.length; i++, offset += 4) {
      const color = rgb[i];
      data[offset] = color & 255;
      data[offset + 1] = color >>> 8 & 255;
      data[offset + 2] = color >>> 16 & 255;
      data[offset + 3] = 255;
    }
    this.ctx.putImageData(this.buffer, 0, 0);
  }

  press(button, source, down) {
    if (!this.nes) return;
    const sources = this.held.get(button) || new Set();
    const wasDown = sources.size > 0;
    if (down) sources.add(source);
    else sources.delete(source);
    this.held.set(button, sources);
    const isDown = sources.size > 0;
    if (!isDown) this.held.delete(button);
    if (wasDown !== isDown) {
      const index = jsnes.Controller['BUTTON_' + button];
      this.nes[isDown ? 'buttonDown' : 'buttonUp'](1, index);
      this.node.querySelector('[data-pad="' + button + '"]').classList.toggle('pressed', isDown);
    }
  }

  release() {
    this.pointers.clear();
    for (const [button, sources] of this.held) {
      for (const source of sources) this.press(button, source, false);
    }
  }

  tick(now) {
    if (!this.nes || !this.visible || this.paused || document.hidden) {
      this.next = now;
      return;
    }
    if (this.next > now + 1) return;
    this.next = Math.max(now - 35, this.next || now);
    try {
      while (this.next <= now + 1) {
        this.onStep?.(this.nes, this.held);
        this.nes.frame();
        this.next += 1000 / 60;
      }
      this.flushAudio();
    } catch (error) {
      this.nes = null;
      this.ready(false);
      this.onState('Preview unavailable', error);
    }
  }

  async toggleSound() {
    try {
      if (!this.audio) {
        this.audio = new AudioContext({sampleRate: 44100});
        this.samples = [[], []];
      }
      this.sound = !this.sound;
      if (this.sound) await this.audio.resume();
      else {
        await this.audio.suspend();
        this.samples = [[], []];
        this.audioAt = 0;
      }
      this.controls.sound.textContent = this.sound ? 'Sound on' : 'Sound off';
    } catch {
      this.sound = false;
      this.controls.sound.textContent = 'Sound unavailable';
    }
  }

  sample(left, right) {
    if (!this.sound) return;
    this.samples[0].push(left);
    this.samples[1].push(right);
  }

  flushAudio() {
    if (!this.sound || this.samples[0].length < 1200) return;
    const rate = this.audio.sampleRate;
    const buffer = this.audio.createBuffer(2, this.samples[0].length, rate);
    this.samples.forEach((channel, i) => buffer.copyToChannel(Float32Array.from(channel), i));
    this.samples = [[], []];
    const source = this.audio.createBufferSource();
    source.buffer = buffer;
    source.connect(this.audio.destination);
    this.audioAt = Math.max(this.audio.currentTime + .015, this.audioAt || 0);
    source.start(this.audioAt);
    this.audioAt += buffer.duration;
  }
}

const projectPlayer = new Playtest('project-player', (label, error) => {
  $('play-state').textContent = label;
  if (error) status('project', 'Emulator: ' + error.message, true);
});
const romPlayer = new Playtest('rom-player', (label, error) => {
  if (error) status('rom', 'Cartridge loaded. Emulator: ' + error.message, true);
});
const players = {project: projectPlayer, rom: romPlayer};

function frame(now) {
  for (const player of Object.values(players)) player.tick(now);
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);

const bindings = {ArrowUp: 'UP', ArrowDown: 'DOWN', ArrowLeft: 'LEFT', ArrowRight: 'RIGHT',
  Enter: 'START', Shift: 'SELECT', KeyZ: 'B', KeyX: 'A'};
function keyboard(event) {
  const key = event.key.startsWith('Arrow') || ['Enter', 'Shift'].includes(event.key) ? event.key : event.code;
  const button = bindings[key];
  if (!button) return;
  const player = players[state.tab];
  if (!player) return;
  if (event.type === 'keyup') {
    player.press(button, key, false);
    return;
  }
  if (!player.nes || event.ctrlKey || event.metaKey || event.altKey ||
      event.target.closest('input, textarea, select, button, summary')) return;
  event.preventDefault();
  player.press(button, key, true);
}
document.addEventListener('keydown', keyboard);
document.addEventListener('keyup', keyboard);
window.addEventListener('blur', () => players[state.tab]?.release());

function tab(name) {
  state.tab = name;
  for (const id of ['project', 'rom', 'disk']) {
    const active = name === id;
    $(id + '-workspace').hidden = !active;
    $('show-' + id).classList.toggle('active', active);
    $('show-' + id).setAttribute('aria-pressed', active);
  }
  for (const [id, player] of Object.entries(players)) {
    player.release();
    player.visible = name === id;
  }
}
click('show-project', () => {
  tab('project');
  if (state.project && !state.build) task('project', buildProject)();
});
click('show-rom', () => tab('rom'));
click('show-disk', () => tab('disk'));

function room() { return state.project.rooms[state.selected]; }

function heading() {
  const name = state.project.title.toLowerCase().replace(/(^|\s)\S/g, c => c.toUpperCase());
  $('project-heading').textContent = name || 'Untitled';
  const count = state.project.rooms.length;
  $('project-meta').textContent = count + (count === 1 ? ' room' : ' rooms') + ' · NROM · 256 × 240';
  $('add-room').disabled = count >= 64;
}

function roomList() {
  $('room-list').replaceChildren(...state.project.rooms.map((item, index) => {
    const button = make('button');
    button.type = 'button';
    button.setAttribute('aria-current', index === state.selected);
    button.append(make('span', String(index + 1).padStart(2, '0'), 'room-index'), make('span', item.name || 'Untitled'));
    button.addEventListener('click', () => {
      state.selected = index;
      loadEditor();
      $('room-list').children[index].focus();
    });
    return button;
  }));
}

function renderCell(button, value, x, y) {
  const [name, icon] = tiles[value];
  button.dataset.tile = value;
  button.textContent = icon;
  button.title = name + ' (' + (x + 1) + ', ' + (y + 1) + ')';
  button.setAttribute('aria-label', button.title);
}

function paint(x, y) {
  const item = room();
  const value = state.brush;
  const width = item.map[0].length;
  if (item.map[y][x] === value) return;
  const set = (xx, yy, next) => {
    item.map[yy] = item.map[yy].slice(0, xx) + next + item.map[yy].slice(xx + 1);
    renderCell($('map').children[yy * width + xx], next, xx, yy);
  };
  if (value === 'S' || value === 'D') {
    const previous = item.map.join('').indexOf(value);
    if (previous >= 0) set(previous % width, Math.floor(previous / width), '.');
  }
  set(x, y, value);
  dirty();
}

function loadEditor() {
  roomList();
  $('room-name').value = room().name;
  $('theme').value = room().theme;
  $('map').dataset.theme = room().theme;
  $('map').style.gridTemplateColumns = 'repeat(' + room().map[0].length + ', minmax(0, 1fr))';
  $('map').replaceChildren(...room().map.flatMap((row, y) => Array.from(row, (tile, x) => {
    const button = make('button');
    button.type = 'button';
    button.disabled = x === 0 || y === 0 || x === row.length - 1 || y === room().map.length - 1;
    renderCell(button, tile, x, y);
    button.addEventListener('click', () => paint(x, y));
    return button;
  })));
}

function dirty() {
  state.revision = (state.revision || 0) + 1;
  state.review = null;
  $('review').hidden = true;
  $('download-rom').disabled = true;
  $('download-patch').disabled = true;
  $('use-built-rom').disabled = true;
  status('project', 'Project changed. Build to update the playtest.');
}

function setProject(project, base = null) {
  state.project = project;
  state.selected = 0;
  state.base = base;
  state.build = null;
  $('game-title').value = project.title;
  heading();
  loadEditor();
  dirty();
}

function newRoom(name = 'RELAY ENTRY') {
  const width = state.project?.room_width || 12;
  const height = state.project?.room_height || 10;
  const rows = ['#'.repeat(width), ...Array(height - 2).fill('#' + '.'.repeat(width - 2) + '#'), '#'.repeat(width)];
  rows[1] = '#S' + '.'.repeat(width - 3) + '#';
  rows[height - 2] = '#' + '.'.repeat(width - 3) + 'D#';
  const middle = Math.floor(height / 2);
  rows[middle] = '#' + '.'.repeat(Math.floor(width / 2)) + '*' + '.'.repeat(width - Math.floor(width / 2) - 2) + '#';
  return {name, theme: 'tidal', map: rows};
}

async function buildProject() {
  const project = state.project;
  const revision = state.revision;
  $('build').disabled = true;
  status('project', 'Building cartridge…');
  try {
    const input = {project};
    if (state.base) input.base = state.base;
    const result = await api('build', input);
    if (revision !== state.revision) return;
    if (!state.base) state.base = result.rom;
    state.build = result;
    $('download-rom').disabled = false;
    $('download-patch').disabled = !result.patch || result.rom === state.base;
    $('use-built-rom').disabled = false;
    $('project-cart').textContent = 'Mapper ' + result.cartridge.mapper + ' · ' + ((result.cartridge.prg_bytes + result.cartridge.chr_bytes) / 1024) + ' KiB';
    status('project', 'Cartridge built. Press Start to play.');
    projectPlayer.load(result.rom);
    projectPlayer.node.querySelector('canvas').focus({preventScroll: true});
  } finally {
    $('build').disabled = false;
  }
}

$('game-title').addEventListener('input', event => {
  state.project.title = event.target.value.toUpperCase();
  heading();
  dirty();
});
$('room-name').addEventListener('input', event => {
  room().name = event.target.value.toUpperCase();
  roomList();
  dirty();
});
$('theme').addEventListener('change', event => {
  room().theme = event.target.value;
  $('map').dataset.theme = room().theme;
  dirty();
});
click('build', task('project', buildProject));
click('new-project', task('project', async () => {
  if (state.project?.title !== 'SIGNAL BELOW' || state.revision !== 1) {
    if (!confirm('Start a new project? Export the current source JSON first if you want to keep it.')) return;
  }
  setProject({version: 1, title: 'NEW GAME', rooms: [newRoom()]});
  await buildProject();
}));
click('add-room', () => {
  state.project.rooms.push(newRoom('RELAY ' + (state.project.rooms.length + 1)));
  state.selected = state.project.rooms.length - 1;
  heading();
  loadEditor();
  dirty();
});
onFile('open-project', 'project', async file => {
  const isRom = file.name.toLowerCase().endsWith('.nes');
  const source = isRom ? await binary(file) : null;
  const project = isRom ? (await api('reopen', {rom: source})).project : await fileJSON(file);
  if (!isRom) await api('build', {project});
  setProject(project, source);
  await buildProject();
});
click('download-project', () => download(filename(state.project.title) + '.json', state.project));
click('download-rom', () => download(filename(state.project.title) + '.nes', state.build.rom, true));
click('download-patch', () => download(filename(state.project.title) + '.bps', state.build.patch, true));
onFile('import-tiled', 'project', async file => {
  const result = await api('import-tiled', {map: await fileJSON(file)});
  setProject(result.project);
  await buildProject();
  $('tiled-status').textContent = 'Imported ' + result.project.rooms.length + (result.project.rooms.length === 1 ? ' room' : ' rooms') + ' from Tiled.';
});
click('export-tiled', task('project', async () => {
  const result = await api('export-tiled', {project: state.project});
  download(filename(state.project.title) + '.tmj', result.map);
  $('tiled-status').textContent = 'Exported a ' + result.map.width + ' × ' + result.map.height + ' tile map for Tiled.';
}));

let graphicsPixels = Array.from({length: 8}, () => Array(8).fill(0));

function chrTilePixels(index) {
  if (!state.build) return null;
  const info = state.build.cartridge;
  if (!Number.isInteger(index) || index < 0 || index >= info.chr_bytes / 16) return null;
  const bytes = Uint8Array.from(atob(state.build.rom), c => c.charCodeAt(0));
  const offset = info.chr_offset + index * 16;
  return Array.from({length: 8}, (_, y) => Array.from({length: 8}, (_, x) =>
    ((bytes[offset + y] >> (7 - x)) & 1) | (((bytes[offset + 8 + y] >> (7 - x)) & 1) << 1)));
}

function renderGraphics() {
  $('graphics-grid').replaceChildren(...graphicsPixels.flatMap((row, y) => row.map((ink, x) => {
    const button = make('button');
    button.type = 'button';
    button.dataset.ink = ink;
    button.title = (x + 1) + ', ' + (y + 1) + ': slot ' + ink;
    button.addEventListener('click', () => {
      graphicsPixels[y][x] = (graphicsPixels[y][x] + 1) % 4;
      renderGraphics();
    });
    return button;
  })));
}

click('graphics-load', () => {
  const index = Number($('graphics-index').value);
  const override = (state.project.tiles || []).find(edit => edit.index === index);
  const pixels = override ? override.pixels : chrTilePixels(index);
  if (!pixels) {
    $('graphics-status').textContent = 'Build the project first, or choose a tile below 512.';
    return;
  }
  graphicsPixels = pixels.map(row => [...row]);
  renderGraphics();
  $('graphics-status').textContent = 'Tile ' + index + (override ? ' loaded from the project edit.' : ' loaded from CHR.');
});
click('graphics-apply', task('project', async () => {
  const index = Number($('graphics-index').value);
  if (!Number.isInteger(index) || index < 0) throw new Error('Choose a tile index from 0 to 511.');
  const tiles = (state.project.tiles || []).filter(edit => edit.index !== index);
  tiles.push({index, pixels: graphicsPixels.map(row => [...row])});
  tiles.sort((a, b) => a.index - b.index);
  state.project.tiles = tiles;
  await buildProject();
  $('graphics-status').textContent = 'Tile ' + index + ' applied and rebuilt.';
}));
click('graphics-reset', task('project', async () => {
  const index = Number($('graphics-index').value);
  state.project.tiles = (state.project.tiles || []).filter(edit => edit.index !== index);
  if (!state.project.tiles.length) delete state.project.tiles;
  await buildProject();
  $('graphics-status').textContent = 'Tile ' + index + ' reset to the built-in graphics.';
}));
renderGraphics();

for (const [value, [name, icon]] of Object.entries(tiles)) {
  const button = make('button');
  button.type = 'button';
  button.dataset.brush = value;
  button.setAttribute('aria-pressed', value === state.brush);
  button.append(make('span', icon || '■', 'brush-icon'), make('span', name));
  button.addEventListener('click', () => {
    state.brush = value;
    for (const key of $('brushes').children) key.setAttribute('aria-pressed', key === button);
  });
  $('brushes').append(button);
}

async function plan(input, source) {
  const revision = state.revision;
  const request = (state.planRequest || 0) + 1;
  state.planRequest = request;
  status('project', source === 'AI' ? 'Generating and validating a proposal…' : 'Validating plan…');
  state.review = null;
  $('review').hidden = true;
  const response = await api('plan', {project: state.project, ...input});
  if (revision !== state.revision || request !== state.planRequest) return;
  state.review = response;
  showReview(response, source);
  status('project', 'Plan validated. Review the proposed changes before applying them.');
}

function showReview(response, source) {
  const {project, plan} = response;
  const review = $('review');
  const details = make('details');
  details.append(make('summary', 'View plan JSON'), make('pre', JSON.stringify(plan, null, 2)));
  const list = make('ul');
  if (state.project.title !== project.title) list.append(make('li', 'Game title → ' + project.title));
  project.rooms.forEach((item, i) => {
    const before = state.project.rooms[i];
    if (!before) {
      const entry = make('li', 'Add room ' + (i + 1) + ' · ' + item.name + ' · ' + item.theme);
      const map = make('details');
      map.append(make('summary', 'View room layout'), make('pre', item.map.join('\n')));
      entry.append(map);
      list.append(entry);
    } else {
      const changes = [];
      if (before.name !== item.name) changes.push('name → ' + item.name);
      if (before.theme !== item.theme) changes.push('theme → ' + item.theme);
      const count = item.map.join('').split('').filter((cell, at) => before.map[Math.floor(at / 12)][at % 12] !== cell).length;
      if (count) changes.push(count + (count === 1 ? ' tile' : ' tiles'));
      if (changes.length) list.append(make('li', 'Room ' + (i + 1) + ' · ' + changes.join(', ')));
    }
  });
  if (!list.childElementCount) list.append(make('li', 'No project changes.'));
  const apply = make('button', 'Apply & build', 'primary');
  apply.type = 'button';
  apply.addEventListener('click', task('project', async () => {
    if (state.review !== response) return;
    const previous = state.project;
    state.project = project;
    const first = project.rooms.findIndex((item, i) => JSON.stringify(item) !== JSON.stringify(previous.rooms[i]));
    if (first >= 0) state.selected = first;
    $('game-title').value = project.title;
    heading();
    loadEditor();
    dirty();
    await buildProject();
  }));
  const dismiss = make('button', 'Dismiss');
  dismiss.type = 'button';
  dismiss.addEventListener('click', () => {
    state.review = null;
    review.hidden = true;
    status('project', 'Plan dismissed.');
  });
  const actions = make('div', undefined, 'actions');
  actions.append(apply, dismiss);
  review.replaceChildren(make('p', source.toUpperCase() + ' PLAN', 'eyebrow'),
    make('p', plan.summary), list, details, actions);
  review.hidden = false;
}

$('prompt-form').addEventListener('submit', task('project', async event => {
  event.preventDefault();
  $('propose').disabled = true;
  try {
    await plan({brief: $('brief').value}, 'AI');
  } finally {
    $('propose').disabled = !state.ai;
  }
}));
onFile('open-plan', 'project', async file => plan({plan: await fileJSON(file)}, 'Imported'));
click('example-plan', task('project', async () => {
  if (state.project.rooms.some(item => item.name === state.example.operations[0].room.name)) {
    status('project', 'The example room is already in this project.');
    return;
  }
  await plan({plan: state.example}, 'Example');
}));

function cartridgeDetails() {
  const c = state.cartridge;
  $('rom-name').textContent = state.romName;
  const list = make('dl');
  const values = {
    Format: c.format, Mapper: c.submapper === null ? c.mapper : c.mapper + ' / submapper ' + c.submapper,
    Mirroring: c.mirroring, 'PRG-ROM': c.prg_bytes / 1024 + ' KiB @ 0x' + c.prg_offset.toString(16).toUpperCase(),
    'CHR-ROM': c.chr_bytes ? c.chr_bytes / 1024 + ' KiB @ 0x' + c.chr_offset.toString(16).toUpperCase() : '0 KiB · no cartridge tile bank',
    Trainer: c.has_trainer ? 'Present' : 'None', Battery: c.battery ? 'Present' : 'None',
    'Trailing bytes': c.trailing_bytes, 'SHA-256': c.sha256,
  };
  for (const [label, value] of Object.entries(values)) list.append(make('dt', label), make('dd', value));
  $('cart-info').replaceChildren(list);
}

async function loadCartridge(rom, name) {
  const token = (state.romLoad || 0) + 1;
  state.romLoad = token;
  const response = await api('inspect', {rom});
  if (state.romLoad !== token) return;
  state.rom = rom;
  state.romName = name;
  state.cartridge = response.cartridge;
  state.page = response.tiles;
  state.tile = 0;
  state.start = 0;
  state.edits.clear();
  $('tile-review').hidden = true;
  cartridgeDetails();
  $('apply-bps').disabled = false;
  $('export-current-rom').disabled = false;
  $('tile-panel').hidden = !state.page.length;
  if (state.page.length) drawTiles();
  labPreview(rom, state.page.length ? 'Cartridge loaded.' : 'Cartridge loaded. This file has no CHR-ROM tiles.');
  document.dispatchEvent(new Event('forge-cartridge-loaded'));
}

function labPreview(rom, message) {
  const {format, has_trainer: trainer, mapper} = state.cartridge;
  if (trainer || format === 'NES 2.0') {
    romPlayer.clear();
    status('rom', message + ' In-browser play is unavailable for ' + (trainer ? 'trainer cartridges.' : 'NES 2.0 headers.'));
    return;
  }
  if (message) status('rom', message);
  romPlayer.load(playableROM(rom, state.cartridge));
}

function playableROM(rom, {mapper}) {
  // Normalize the JSNES copy without changing the original export bytes.
  const data = atob(rom);
  const header = data.slice(0, 7) + String.fromCharCode(mapper & 0xF0) + '\0'.repeat(8);
  return btoa(header + data.slice(16));
}

function tilePixels(index) {
  return state.edits.get(index) || state.page[index - state.start];
}

function drawSwatch(canvas, pixels) {
  const ctx = canvas.getContext('2d');
  pixels.forEach((row, y) => row.forEach((color, x) => {
    ctx.fillStyle = pixelColors[color];
    ctx.fillRect(x, y, 1, 1);
  }));
}

function drawTiles() {
  const total = Math.floor(state.cartridge.chr_bytes / 16);
  $('prev-page').disabled = !state.start;
  $('next-page').disabled = state.start + state.page.length >= total;
  $('page-label').textContent = (state.start + 1) + '–' + (state.start + state.page.length) + ' / ' + total;
  $('tile-list').replaceChildren(...state.page.map((_, i) => {
    const index = state.start + i;
    const canvas = make('canvas');
    canvas.width = 8;
    canvas.height = 8;
    drawSwatch(canvas, tilePixels(index));
    const button = make('button');
    button.type = 'button';
    button.title = 'Tile ' + index;
    button.setAttribute('aria-label', button.title);
    button.setAttribute('aria-current', index === state.tile);
    button.append(canvas);
    button.addEventListener('click', () => {
      state.tile = index;
      for (const item of $('tile-list').children) item.setAttribute('aria-current', item === button);
      pixelEditor();
    });
    return button;
  }));
  pixelEditor();
}

function tileButtons() {
  const count = state.edits.size;
  $('edit-count').textContent = count + (count === 1 ? ' edited tile' : ' edited tiles');
  for (const id of ['discard-tiles', 'preview-tiles', 'export-tiles', 'export-tiles-ips', 'export-tile-rom']) $(id).disabled = !count;
}

function stageTile(index, updated) {
  if (JSON.stringify(updated) === JSON.stringify(state.page[index - state.start])) {
    state.edits.delete(index);
  } else {
    if (!state.edits.has(index) && state.edits.size >= 128) {
      status('rom', 'Export or discard the current batch before editing more than 128 tiles.', true);
      return false;
    }
    state.edits.set(index, updated);
  }
  return true;
}

function pixelEditor() {
  $('tile-label').textContent = 'TILE ' + state.tile + ' · CHR INDEX';
  const pixels = tilePixels(state.tile);
  $('pixels').replaceChildren(...pixels.flatMap((row, y) => row.map((color, x) => {
    const button = make('button', undefined, 'pixel-' + color);
    button.type = 'button';
    button.setAttribute('aria-label', 'Pixel ' + (x + 1) + ', ' + (y + 1) + ' · color ' + color);
    button.addEventListener('click', () => {
      const index = state.tile;
      const canvas = $('tile-list').children[index - state.start].firstChild;
      const updated = tilePixels(index).map(row => row.slice());
      updated[y][x] = state.ink;
      if (!stageTile(index, updated)) return;
      button.className = 'pixel-' + state.ink;
      button.setAttribute('aria-label', 'Pixel ' + (x + 1) + ', ' + (y + 1) + ' · color ' + state.ink);
      drawSwatch(canvas, updated);
      tileButtons();
    });
    return button;
  })));
  tileButtons();
}

for (let ink = 0; ink < 4; ink++) {
  const button = make('button', ink, 'pixel-' + ink);
  button.type = 'button';
  button.setAttribute('aria-label', 'Paint color ' + ink);
  button.setAttribute('aria-pressed', ink === state.ink);
  button.addEventListener('click', () => {
    state.ink = ink;
    for (const item of $('ink').children) item.setAttribute('aria-pressed', item === button);
  });
  $('ink').append(button);
}

async function tilePage(start) {
  const rom = state.rom;
  const {tiles} = await api('inspect', {rom, start});
  if (rom !== state.rom) return;
  state.start = start;
  state.tile = start;
  state.page = tiles;
  $('tile-review').hidden = true;
  drawTiles();
}

function swatch(label, pixels) {
  const figure = make('figure');
  const canvas = make('canvas');
  canvas.width = 8;
  canvas.height = 8;
  drawSwatch(canvas, pixels);
  figure.append(canvas, make('figcaption', label));
  return figure;
}

$('tile-prompt').addEventListener('submit', task('rom', async event => {
  event.preventDefault();
  const rom = state.rom;
  const index = state.tile;
  const current = state.page[index - state.start];
  $('propose-tile').disabled = true;
  $('tile-review').hidden = true;
  status('rom', 'Generating and validating a tile…');
  try {
    const {plan} = await api('propose-tile', {rom, index, brief: $('tile-brief').value});
    if (rom !== state.rom || index < state.start || index >= state.start + state.page.length) return;
    const {pixels} = plan.tiles[0];
    const panel = $('tile-review');
    const comparison = make('div', undefined, 'tile-comparison');
    comparison.append(swatch('Original', current), swatch('Proposed', pixels));
    const apply = make('button', 'Stage tile edit', 'primary');
    apply.type = 'button';
    apply.addEventListener('click', () => {
      if (rom !== state.rom || index < state.start || index >= state.start + state.page.length) return;
      if (!stageTile(index, pixels)) return;
      state.tile = index;
      drawTiles();
      panel.hidden = true;
      status('rom', 'Tile proposal applied to the current edit batch.');
    });
    const dismiss = make('button', 'Dismiss');
    dismiss.type = 'button';
    dismiss.addEventListener('click', () => { panel.hidden = true; status('rom', 'Tile proposal dismissed.'); });
    const actions = make('div', undefined, 'actions');
    actions.append(apply, dismiss);
    panel.replaceChildren(make('p', 'PROPOSAL FOR TILE ' + index, 'eyebrow'), comparison, actions);
    panel.hidden = false;
    status('rom', 'Tile validated. Review the proposal before staging it.');
  } finally {
    $('propose-tile').disabled = !state.ai;
  }
}));

async function buildTileEdits() {
  return api('tiles', {rom: state.rom, plan: {source_sha256: state.cartridge.sha256,
    tiles: Array.from(state.edits, ([index, pixels]) => ({index, pixels}))}});
}

onFile('open-rom', 'rom', async file => loadCartridge(await binary(file), file.name));
click('use-built-rom', task('rom', async () => loadCartridge(state.build.rom, filename(state.project.title) + '.nes')));
click('export-current-rom', () => download(state.romName, state.rom, true));
onFile('apply-bps', 'rom', async file => {
  const base = state.rom;
  const {rom, format} = await api('patch', {rom: base, patch: await binary(file)});
  if (base !== state.rom) return;
  await loadCartridge(rom, filename(state.romName.replace(/\.nes$/i, '')) + '-patched.nes');
  status('rom', format === 'bps' ? 'BPS patch applied and target checksum verified.'
    : 'IPS patch applied. IPS carries no base or target checksum.');
});
click('prev-page', task('rom', () => tilePage(state.start - 64)));
click('next-page', task('rom', () => tilePage(state.start + 64)));
click('discard-tiles', () => {
  state.edits.clear();
  drawTiles();
  labPreview(state.rom, 'Tile edits discarded.');
});
click('preview-tiles', task('rom', async () => {
  const {rom} = await buildTileEdits();
  labPreview(rom, 'Previewing edited cartridge.');
}));
click('export-tiles', task('rom', async () => {
  const {patch} = await buildTileEdits();
  download(filename(state.romName.replace(/\.nes$/i, '')) + '-tiles.bps', patch, true);
}));
click('export-tiles-ips', task('rom', async () => {
  const {ips} = await buildTileEdits();
  download(filename(state.romName.replace(/\.nes$/i, '')) + '-tiles.ips', ips, true);
}));
click('export-tile-rom', task('rom', async () => {
  const {rom} = await buildTileEdits();
  download(filename(state.romName.replace(/\.nes$/i, '')) + '-tiles.nes', rom, true);
}));

task('project', async () => {
  const {project, plan, ai} = await api('demo');
  state.example = plan;
  state.ai = ai;
  document.dispatchEvent(new Event('forge-provider-loaded'));
  $('provider').textContent = ai ? 'OpenAI configured' : 'AI key needed';
  $('provider').classList.toggle('online', ai);
  $('provider').title = ai ? 'OpenAI proposal generation is configured.' : 'Set OPENAI_API_KEY and STREAKSNES_MODEL. Example and imported plans work offline.';
  $('propose').disabled = !ai;
  $('propose-tile').disabled = !ai;
  if (!state.project) {
    setProject(project);
    if (state.tab === 'project') await buildProject();
  }
})();
