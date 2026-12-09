'use strict';

const maxReplayFrames = 36000;
let startingRecording = false;
let activeRecording = null;
let finishedRecording = null;

function updateRecordingControls() {
  const busy = startingRecording || Boolean(activeRecording);
  const unavailable = !adapterState.selected?.replay_available;
  const playing = busy || adapterState.previewing;
  $('adapter-preview').disabled = playing || unavailable || Boolean(adapterState.selected?.rom_required);
  if ($('record-build')) $('record-build').disabled = playing || unavailable;
  if ($('play-build-title')) $('play-build-title').disabled = playing;
  if (busy && adapterPlayer.nes) adapterPlayer.controls.reset.disabled = true;
  $('recording-cancel').hidden = !activeRecording;
  $('recording-verify').hidden = busy || !finishedRecording || Boolean(finishedRecording.verified);
  $('recording-export').hidden = busy || !finishedRecording?.verified;
}

function recordingNote(message, error = false) {
  $('adapter-recording').hidden = false;
  note('recording-status', message, error);
}

function stopRecording() {
  activeRecording = null;
  adapterPlayer.onStep = null;
  adapterPlayer.controls.reset.disabled = !adapterPlayer.nes;
  updateRecordingControls();
}

function matchesMemory(nes, memory) {
  return memory.every(([address, byte]) => nes.cpu.mem[address] === byte);
}

class ChaseRecording {
  constructor(build, filename) {
    this.rom = build.rom;
    this.filename = filename;
    this.plan = build.recording;
    this.frame = this.plan.prefix.frames;
    this.mask = this.plan.prefix.inputs.at(-1)?.[1] ?? 0;
    this.inputs = this.plan.prefix.inputs.slice();
    this.clear = null;
    this.digesting = false;
  }

  step(nes, held) {
    const frame = this.frame++;
    if (frame > maxReplayFrames) {
      if (this.digesting) return;
      stopRecording();
      recordingNote('Recording reached its time limit. Play the extension to try again.', true);
      return;
    }
    if (this.clear === null && matchesMemory(nes, this.plan.clear.memory)) {
      this.clear = {...this.plan.clear, frame};
      recordingNote('Stage 6 cleared. Waiting for the original ending…');
    }
    if (!this.clear && nes.cpu.mem[this.plan.lives_address] === 0) {
      stopRecording();
      recordingNote('Out of lives. Play the extension to start another run.', true);
      return;
    }
    if (this.clear && !this.digesting && matchesMemory(nes, this.plan.ending.memory)) {
      const tiles = Uint8Array.from(nes.ppu.nameTable[0].tile.slice(0, 960));
      this.checkEnding(frame, tiles);
    }
    let mask = 0;
    for (const button of held.keys()) mask |= 1 << jsnes.Controller['BUTTON_' + button];
    if (mask !== this.mask && frame < maxReplayFrames) {
      this.inputs.push([frame, mask]);
      this.mask = mask;
    }
  }

  async checkEnding(frame, tiles) {
    this.digesting = true;
    try {
      const digest = await crypto.subtle.digest('SHA-256', tiles);
      if (activeRecording !== this) return;
      const hex = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
      if (hex !== this.plan.ending.nametable_sha256) return;
      this.trace = {
        ...this.plan.prefix,
        frames: frame,
        inputs: this.inputs.filter(([at]) => at < frame),
        checks: [...this.plan.prefix.checks, this.clear, {...this.plan.ending, frame}],
      };
      finishedRecording = this;
      stopRecording();
      recordingNote('Clear and WELL DONE screen captured. Verify the replay before exporting.');
    } catch (error) {
      if (activeRecording !== this) return;
      stopRecording();
      recordingNote('Could not check the ending. ' + error.message, true);
    } finally {
      this.digesting = false;
    }
  }
}

async function startRecording(build, name) {
  if (!build.recording || startingRecording || activeRecording || adapterState.previewing) return;
  startingRecording = true;
  const adapter = adapterState.selected;
  updateRecordingControls();
  $('game-preview').hidden = false;
  $('adapter-preview-status').textContent = 'Opening the extension…';
  $('adapter-preview-heading').scrollIntoView({block: 'nearest'});
  try {
    const {snapshot} = await api('replay-preview', {rom: build.rom, trace: build.recording.prefix});
    if (adapter !== adapterState.selected) return;
    playAdapterROM(build.rom, snapshot);
    if (!adapterPlayer.nes) throw new Error('The emulator could not load the Stage 6 checkpoint.');
    const recording = new ChaseRecording(build, name);
    activeRecording = recording;
    finishedRecording = null;
    adapterPlayer.onStep = (nes, held) => recording.step(nes, held);
    $('adapter-preview-status').textContent = 'Stage 6 · ' + build.report.title + ' · entry verified.';
    recordingNote('Recording from Stage 6. Collect every gem to reach WELL DONE.');
  } catch (error) {
    recordingNote(error.message, true);
  } finally {
    startingRecording = false;
    updateRecordingControls();
  }
}

click('recording-cancel', () => {
  stopRecording();
  recordingNote('Recording discarded. Play the extension to start another run.');
});
click('recording-verify', async () => {
  const recording = finishedRecording;
  const button = $('recording-verify');
  button.disabled = true;
  recordingNote('Verifying the whole run from power-on…');
  try {
    const report = await api('replay', {rom: recording.rom, trace: recording.trace});
    if (finishedRecording !== recording || activeRecording) return;
    recording.verified = true;
    recordingNote('Verified from power-on · ' + report.checks.length + ' checkpoints passed.');
  } catch (error) {
    if (finishedRecording === recording && !activeRecording) recordingNote(error.message, true);
  } finally {
    button.disabled = false;
    updateRecordingControls();
  }
});
click('recording-export', () => {
  const {filename, trace} = finishedRecording;
  download(filename + '-replay.json', trace);
});
