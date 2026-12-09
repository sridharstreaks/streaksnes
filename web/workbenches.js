'use strict';

const codeBench = {listing: null, input: null, cdl: null, plan: null};
const diskBench = {data: null, name: '', image: null};
const terrainBench = {revision: 0, trace: null, report: null, busy: false};
let hostRevision = 0;
let hostReport = null;
let qualityRevision = 0;
let qualityAudit = null;
const hex = (n, width = 4) => n === null ? '—' : '$' + n.toString(16).toUpperCase().padStart(width, '0');
const stem = name => filename(name.replace(/\.[^.]+$/, ''));

function parseHex(value, label) {
  const clean = value.trim().replace(/^(\$|0x)/i, '');
  if (!/^[0-9a-f]{1,6}$/i.test(clean)) throw new Error(label + ' must be hexadecimal.');
  return parseInt(clean, 16);
}

function note(id, message, error = false) {
  const node = $(id);
  node.textContent = message;
  node.classList.toggle('bench-error', error);
}

function benchTask(id, callback) {
  return async (...args) => {
    try {
      await callback(...args);
    } catch (error) {
      note(id, error.message || String(error), true);
    }
  };
}

function benchFile(id, noteId, callback) {
  $(id).addEventListener('change', benchTask(noteId, async event => {
    const file = event.target.files[0];
    event.target.value = '';
    if (file) await callback(file);
  }));
}

function actionButton(text, action) {
  const button = make('button', text);
  button.type = 'button';
  button.addEventListener('click', action);
  return button;
}

function editExports(id, result, name, kind, preview) {
  const pane = $(id);
  if (!result) {
    pane.hidden = true;
    pane.replaceChildren();
    return;
  }
  const options = [
    actionButton('Export BPS', () => download(name + '.bps', result.patch, true)),
    actionButton('Export IPS', () => download(name + '.ips', result.ips, true)),
    actionButton(kind === 'rom' ? 'Export ROM' : 'Export image', () => {
      download(name + (kind === 'rom' ? '.nes' : '.fds'), result[kind], true);
    }),
  ];
  if (preview) options.unshift(actionButton('Play edited ROM', () => labPreview(result.rom, preview)));
  pane.replaceChildren(...options);
  pane.hidden = false;
}

function resetCodeBench() {
  codeBench.listing = null;
  codeBench.cdl = null;
  codeBench.input = null;
  $('prg-offset').value = '0000';
  $('prg-origin').value = '';
  $('clear-cdl').hidden = true;
  $('export-prg').disabled = true;
  $('next-prg').disabled = true;
  $('explain-prg').disabled = true;
  $('prg-rows').replaceChildren();
  $('prg-vectors').replaceChildren();
  $('prg-explanation').hidden = true;
  clearPrgEdits();
  editExports('chr-exports');
  note('chr-note', 'CHR imports begin at the selected tile. RGB palettes affect the tile preview.');
}

function linearInput(cdl = codeBench.cdl) {
  const origin = $('prg-origin').value.trim();
  return {offset: parseHex($('prg-offset').value, 'PRG offset'),
    origin: origin ? parseHex(origin, 'CPU origin') : null, cdl};
}

async function readCode(query, desiredCdl = codeBench.cdl) {
  if (!state.rom) return;
  const base = state.rom;
  const revision = (codeBench.revision || 0) + 1;
  codeBench.revision = revision;
  note('prg-status', 'Reading PRG-ROM…');
  const listing = await api('prg', {rom: base, ...query});
  if (base !== state.rom || codeBench.revision !== revision) return;
  codeBench.listing = listing;
  codeBench.input = query;
  codeBench.cdl = desiredCdl;
  renderCode();
}

function renderCode() {
  const {listing, input} = codeBench;
  const shown = listing.instructions;
  $('walk-prg').disabled = listing.mapping !== 'NROM';
  $('next-prg').disabled = listing.next_offset == null;
  $('clear-cdl').hidden = !codeBench.cdl;
  $('export-prg').disabled = false;
  $('explain-prg').disabled = !state.ai || !shown.length;
  $('prg-explanation').hidden = true;
  const log = listing.cdl ? ' · FCEUX CDL loaded. Match the log to this ROM revision.' : '';
  const mode = input.mode === 'trace'
    ? ' · Static paths from vectors' + (listing.truncated ? ' · Limit reached' : '') +
        ' · ' + Object.keys(listing.unresolved).length + ' unresolved stops'
    : log || ' · Linear decoding can include data';
  note('prg-status', listing.mapping + ' · ' + shown.length + ' rows' + mode);
  $('prg-vectors').replaceChildren(...listing.vectors.map(vector => {
    const name = vector.name + ' ' + hex(vector.cpu_address);
    if (vector.prg_offset === null) return make('span', name, 'pill');
    return actionButton(name, benchTask('prg-status', async () => {
      $('prg-offset').value = hex(vector.prg_offset);
      $('prg-origin').value = hex(vector.cpu_address);
      await readCode(linearInput());
    }));
  }));
  $('prg-rows').replaceChildren(...shown.map(insn => {
    const row = make('tr');
    const address = make('td');
    const select = actionButton(hex(insn.prg_offset), () => {
      $('edit-offset').value = hex(insn.prg_offset);
      $('edit-before').value = insn.bytes;
      $('edit-after').value = insn.bytes;
      $('prg-edit-panel').open = true;
      $('edit-after').focus();
    });
    select.classList.add('offset-link');
    select.title = 'Select original bytes at file offset ' + hex(insn.file_offset);
    address.append(select);
    const instruction = make('td', insn.mnemonic + (insn.operand ? ' ' + insn.operand : ''));
    if (insn.note) instruction.append(make('small', insn.note));
    row.append(address, make('td', hex(insn.cpu_address)), make('td', insn.bytes),
      instruction, make('td', insn.evidence));
    return row;
  }));
}

document.addEventListener('forge-cartridge-loaded', benchTask('prg-status', async () => {
  $('prg-panel').hidden = false;
  resetCodeBench();
  await readCode(linearInput());
}));
document.addEventListener('forge-provider-loaded', () => {
  $('explain-prg').disabled = !state.ai || !codeBench.listing?.instructions.length;
});
$('prg-controls').addEventListener('submit', benchTask('prg-status', async event => {
  event.preventDefault();
  await readCode(linearInput());
}));
let mesenReport, mesenSettings = {}, mesenRun = 0;
function showMesenWrites(capture) {
  const results = $('mesen-writes');
  results.replaceChildren();
  if (!capture) return;
  const readsLabel = capture.reads ? ' · expand a write for preceding PRG reads' : '';
  results.append(make('p', capture.events.length + ' of ' + capture.total + ' RAM changes recorded' + readsLabel + '.'));
  for (const event of capture.events) {
    const details = make('details');
    const writer = event.pc_prg_offset === null ? '' : ' · PRG ' + hex(event.pc_prg_offset);
    details.append(make('summary', 'Frame ' + event.frame + ' · RAM ' + hex(event.cpu_address) + ' · ' +
      hex(event.old_value, 2) + ' → ' + hex(event.value, 2) + ' · PC ' + hex(event.cpu_pc) + writer));
    const lines = event.preceding_reads.map(read => 'Frame ' + read.frame + ' · PRG ' + hex(read.prg_offset) +
      ' · file ' + hex(read.file_offset) + ' · ' + hex(read.value, 2) + ' · PC ' + hex(read.cpu_pc));
    details.append(make('p', lines.length ? lines.join('\n') : 'No preceding PRG reads captured.'));
    details.lastElementChild.style.whiteSpace = 'pre-line';
    results.append(details);
  }
}

document.addEventListener('forge-cartridge-loaded', () => {
  mesenRun++;
  mesenReport = null;
  mesenSettings = {};
  $('mesen-panel').hidden = false;
  $('mesen-run').disabled = false;
  $('mesen-export').disabled = true;
  $('mesen-first').value = 1;
  $('mesen-last').value = 300;
  $('mesen-watches').value = '';
  $('mesen-write-addresses').value = '';
  $('mesen-spans').replaceChildren();
  showMesenWrites();
  note('mesen-status', '');
});
benchFile('mesen-spec', 'mesen-status', async file => {
  const spec = await fileJSON(file);
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)) throw new Error('Choose a trace settings JSON object.');
  if (spec.watches !== undefined && (!Array.isArray(spec.watches) ||
      spec.watches.some(address => !Number.isInteger(address)))) {
    throw new Error('Trace watch addresses must be integers.');
  }
  const addresses = spec.ram_writes?.addresses ?? [];
  if (!Array.isArray(addresses) || addresses.some(address => !Number.isInteger(address))) {
    throw new Error('RAM write addresses must be integers.');
  }
  mesenSettings = spec;
  $('mesen-first').value = spec.first_frame ?? 1;
  $('mesen-last').value = spec.frames ?? 300;
  $('mesen-watches').value = (spec.watches ?? []).map(address => hex(address)).join(', ');
  $('mesen-write-addresses').value = addresses.map(address => hex(address)).join(', ');
  note('mesen-status', 'Trace settings loaded.');
});
$('mesen-form').addEventListener('submit', benchTask('mesen-status', async event => {
  event.preventDefault();
  const spec = {...mesenSettings, first_frame: Number($('mesen-first').value),
    frames: Number($('mesen-last').value),
    watches: $('mesen-watches').value.split(',').filter(text => text.trim()).map(text => parseHex(text, 'Watch address'))};
  const addresses = $('mesen-write-addresses').value.split(',').filter(text => text.trim())
    .map(text => parseHex(text, 'RAM write address'));
  if (addresses.length) spec.ram_writes = {...spec.ram_writes, addresses};
  else delete spec.ram_writes;
  const pending = ++mesenRun;
  $('mesen-run').disabled = true;
  $('mesen-export').disabled = true;
  $('mesen-spans').replaceChildren();
  showMesenWrites();
  note('mesen-status', 'Recording runtime access in Mesen…');
  try {
    const report = await api('mesen-trace', {rom: state.rom, spec});
    if (pending !== mesenRun) return;
    mesenReport = report;
    $('mesen-export').disabled = false;
    const spans = report.prg_access.filter(span => span.read);
    const bytes = spans.reduce((sum, span) => sum + span.length, 0);
    const capture = report.prg_reads;
    const hits = capture ? ' · ' + capture.events.length + ' of ' + capture.total + ' PRG reads recorded' : '';
    note('mesen-status', bytes + ' PRG bytes read · ' + report.samples.length + ' RAM samples' + hits + '.');
    showMesenWrites(report.ram_writes);
    $('mesen-spans').replaceChildren(...spans.sort((a, b) => b.length - a.length).slice(0, 6).map(span =>
      actionButton('Read ' + hex(span.prg_offset) + ' · ' + span.length + ' B', benchTask('prg-status', async () => {
        $('prg-offset').value = hex(span.prg_offset);
        $('prg-origin').value = '';
        await readCode(linearInput());
        $('prg-title').scrollIntoView({block: 'nearest'});
      }))));
  } catch (error) {
    if (pending === mesenRun) throw error;
  } finally {
    if (pending === mesenRun) $('mesen-run').disabled = false;
  }
}));
click('mesen-export', () => download(stem(state.romName) + '-mesen.json', mesenReport));

const qualityLabels = {
  peak_sprites_per_scanline: 'Peak sprites per sampled scanline',
  over_budget_frame_share: 'Sprite-enabled frames with more than eight sprites on a scanline',
  solid_cell_share: 'Solid map cells',
  spawns_per_screen_area: 'Spawn markers per screen area',
  peak_spawn_markers_per_viewport: 'Peak spawn markers in a viewport',
};
const qualityValue = (name, value) => value === null ? 'unmeasured'
  : name.endsWith('_share') ? (100 * value).toFixed(1) + '%' : String(value);

function auditMovieFormat(file) {
  return file?.name.match(/\.(bk2|fm2)$/i)?.[1].toLowerCase();
}

$('quality-replay').addEventListener('change', () => {
  const [file] = $('quality-replay').files;
  const checkpoints = $('quality-checkpoints');
  checkpoints.disabled = !auditMovieFormat(file);
  if (checkpoints.disabled) checkpoints.value = '';
});

document.addEventListener('forge-cartridge-loaded', () => {
  qualityRevision++;
  qualityAudit = null;
  $('quality-form').reset();
  $('quality-checkpoints').disabled = true;
  $('quality-run').disabled = false;
  $('quality-save').disabled = true;
  $('quality-save-replay').hidden = true;
  $('quality-metrics').hidden = true;
  note('quality-status', '');
});

$('quality-form').addEventListener('submit', benchTask('quality-status', async event => {
  event.preventDefault();
  const revision = ++qualityRevision;
  const rom = state.rom;
  const [traceFile] = $('quality-replay').files;
  const [checkpointsFile] = $('quality-checkpoints').files;
  const format = auditMovieFormat(traceFile);
  const [mapFile] = $('quality-map').files;
  const baselineFiles = [...$('quality-baselines').files];
  if (baselineFiles.length > 8) throw new Error('Choose up to eight original-stage audits.');
  const first = Number($('quality-first').value);
  const last = Number($('quality-last').value) || null;
  const metrics = $('quality-metrics');
  qualityAudit = null;
  $('quality-run').disabled = true;
  $('quality-save').disabled = true;
  $('quality-save-replay').hidden = true;
  metrics.hidden = true;
  note('quality-status', 'Measuring sprite pressure in Mesen…');
  try {
    const maxAuditFile = 2 * 1024 * 1024;
    if (format && traceFile.size > maxAuditFile) throw new Error('This movie is larger than 2 MiB.');
    const [input, checkpoints, map, baselines] = await Promise.all([
      format ? binary(traceFile) : fileJSON(traceFile, maxAuditFile), checkpointsFile ? fileJSON(checkpointsFile) : null,
      mapFile ? fileJSON(mapFile) : null, Promise.all(baselineFiles.map(file => fileJSON(file, maxAuditFile))),
    ]);
    if (revision !== qualityRevision) return;
    const source = format ? {movie: input, movie_format: format, checkpoints} : {trace: input};
    const audit = await api('audit-replay', {rom, ...source, map, first_frame: first, last_frame: last});
    if (revision !== qualityRevision) return;
    qualityAudit = audit;
    $('quality-save').disabled = false;
    $('quality-save-replay').hidden = !audit.replay;
    const values = {...audit.runtime, ...audit.map};
    const check = audit.verification?.checks.at(-1);
    const verified = check ? `Verified in Mesen at frame ${check.frame}. ${check.label}. ` : '';
    const summary = verified + `Audited frames ${audit.first_frame}–${audit.last_frame}. ` +
      `${audit.runtime.sprite_enabled_frames} frames sampled with sprites enabled.`;
    const rows = Object.entries(qualityLabels).filter(([key]) => key in values).map(([metric, label]) =>
      make('li', label + ' · ' + qualityValue(metric, values[metric])));
    metrics.replaceChildren(...rows);
    metrics.hidden = false;
    note('quality-status', summary);
    if (!baselines.length) return;
    const comparison = await api('compare-audits', {candidate: audit, baselines});
    if (revision !== qualityRevision) return;
    audit.comparison = comparison;
    metrics.replaceChildren(...comparison.metrics.map(row => {
      const value = qualityValue(row.metric, row.candidate);
      const reference = row.reference_count ? qualityValue(row.metric, row.reference_min) + '–' +
        qualityValue(row.metric, row.reference_max) + ' across ' + row.reference_count + ' reference audits'
        : 'reference unmeasured';
      return make('li', qualityLabels[row.metric] + ' · ' + value + ' · ' + reference);
    }));
  } catch (error) {
    if (revision === qualityRevision) throw error;
  } finally {
    if (revision === qualityRevision) $('quality-run').disabled = false;
  }
}));
click('quality-save', () => download(stem(state.romName) + '-quality.json', qualityAudit));
click('quality-save-replay', () => download(stem(state.romName) + '-mesen-replay.json', qualityAudit.replay));

function terrainControls() {
  $('terrain-verify').disabled = !terrainBench.report || !codeBench.plan || terrainBench.busy;
  $('terrain-export').disabled = !terrainBench.report || terrainBench.busy;
}

document.addEventListener('forge-cartridge-loaded', () => {
  terrainBench.revision++;
  terrainBench.trace = terrainBench.report = null;
  terrainBench.busy = false;
  $('terrain-candidates').replaceChildren();
  note('terrain-status', '');
  terrainControls();
});

benchFile('terrain-replay', 'terrain-status', async file => {
  const revision = ++terrainBench.revision;
  terrainBench.trace = terrainBench.report = null;
  terrainBench.busy = true;
  terrainControls();
  $('terrain-candidates').replaceChildren();
  note('terrain-status', 'Looking for terrain data in Mesen…');
  try {
    const trace = await fileJSON(file);
    if (revision !== terrainBench.revision) return;
    const report = await api('find-terrain', {rom: state.rom, trace});
    if (revision !== terrainBench.revision) return;
    terrainBench.trace = trace;
    terrainBench.report = report;
    const count = report.candidates.length;
    note('terrain-status', (count ? count + ' candidate ranges from frames ' + report.first_frame + '–' + report.last_frame + '.'
      : 'No candidate ranges found. Try a replay with more gameplay.') + (report.capture_capped ? ' Capture limit reached.' : ''));
    $('terrain-candidates').replaceChildren(...report.candidates.slice(0, 8).map(candidate => {
      const row = make('li');
      const label = 'PRG ' + hex(candidate.prg_offset) + ' · ' + candidate.length + ' bytes';
      row.append(actionButton(label, benchTask('terrain-status', async () => {
        $('prg-offset').value = hex(candidate.prg_offset);
        $('prg-origin').value = '';
        await readCode(linearInput());
        $('prg-title').scrollIntoView({block: 'nearest'});
      })), ' Reader ' + hex(candidate.reader_prg_offset));
      return row;
    }));
  } catch (error) {
    if (revision === terrainBench.revision) throw error;
  } finally {
    if (revision === terrainBench.revision) {
      terrainBench.busy = false;
      terrainControls();
    }
  }
});

click('terrain-verify', benchTask('terrain-status', async () => {
  const revision = terrainBench.revision;
  const plan = codeBench.plan;
  terrainBench.busy = true;
  terrainControls();
  note('terrain-status', 'Replaying the original and edited ROMs…');
  try {
    const result = await api('verify-terrain', {rom: state.rom, trace: terrainBench.trace, plan});
    if (revision !== terrainBench.revision) return;
    terrainBench.report.verification = result;
    note('terrain-status', result.first_difference
      ? 'Background tile data changed at frame ' + result.first_difference.frame + ' in the edit test.'
      : 'No background changes seen in the sampled frames.');
  } catch (error) {
    if (revision === terrainBench.revision) throw error;
  } finally {
    if (revision === terrainBench.revision) {
      terrainBench.busy = false;
      terrainControls();
    }
  }
}));
click('terrain-export', () => download(stem(state.romName) + '-terrain.json', terrainBench.report));

document.addEventListener('forge-cartridge-loaded', () => {
  hostRevision++;
  hostReport = null;
  $('host-first').value = 1;
  $('host-last').value = '';
  $('host-watches').value = '';
  $('host-export').disabled = true;
  $('host-calls').replaceChildren();
  note('host-status', '');
});

benchFile('host-replay', 'host-status', async file => {
  const revision = ++hostRevision;
  hostReport = null;
  $('host-export').disabled = true;
  $('host-calls').replaceChildren();
  note('host-status', 'Looking for stage transitions in Mesen…');
  try {
    const watches = $('host-watches').value.split(',').filter(text => text.trim())
      .map(text => parseHex(text, 'Stage RAM address'));
    const trace = await fileJSON(file);
    if (revision !== hostRevision) return;
    const report = await api('scan-host', {rom: state.rom, trace, watches,
      first_frame: Number($('host-first').value), last_frame: Number($('host-last').value) || null});
    if (revision !== hostRevision) return;
    hostReport = report;
    $('host-export').disabled = false;
    const count = report.candidates.length;
    const message = count ? count + ' calls to review.' : 'No transition calls found in this replay window.';
    note('host-status', message + ' ' + report.ram_bytes_observed + ' RAM bytes used in the replay window.' +
      (report.capture_capped ? ' The capture limit was reached.' : ''));
    $('host-calls').replaceChildren(...report.candidates.slice(0, 6).map(call => {
      const row = make('li');
      const action = actionButton(hex(call.cpu_address) + ' → ' + hex(call.target_cpu_address),
        benchTask('host-status', async () => {
          $('prg-offset').value = hex(call.prg_offset);
          $('prg-origin').value = hex(call.cpu_address);
          await readCode(linearInput());
          $('prg-title').scrollIntoView({block: 'nearest'});
        }));
      const state = call.entry_states?.[0];
      const bank = call.stable_resume_state ? ' · Bank ' + state.resume_bank
        : ' · ' + (call.resume_blocker || 'Bank state needs review');
      row.append(action, ' Frame ' + call.first_call_frame + bank + ' · ' + call.peak_ppu_data_writes +
        ' PPU writes · ' + call.peak_watched_changes + ' watched RAM changes');
      return row;
    }));
  } catch (error) {
    if (revision === hostRevision) throw error;
  }
});

click('host-export', () => download(stem(state.romName) + '-transitions.json', hostReport));

click('walk-prg', benchTask('prg-status', () => readCode({mode: 'trace', count: 512})));
click('next-prg', benchTask('prg-status', async () => {
  const next = codeBench.listing.next_offset;
  if (next === null) return;
  const input = codeBench.input;
  $('prg-offset').value = hex(next);
  $('prg-origin').value = input.origin == null ? '' : hex((input.origin + next - input.offset) & 0xFFFF);
  await readCode(linearInput());
}));
benchFile('open-cdl', 'prg-status', async file => {
  const cdl = await binary(file);
  await readCode(linearInput(cdl), cdl);
});
click('clear-cdl', benchTask('prg-status', () => readCode(linearInput(null), null)));
click('export-prg', () => download(stem(state.romName) + '-prg.json', codeBench.listing));

function clearPrgEdits() {
  codeBench.editRevision = (codeBench.editRevision || 0) + 1;
  codeBench.plan = null;
  terrainControls();
  $('edit-offset').value = '';
  $('edit-before').value = '';
  $('edit-after').value = '';
  $('save-prg-plan').disabled = true;
  $('clear-prg-edits').disabled = true;
  editExports('prg-exports');
  note('prg-edit-summary', 'Select a PRG offset in the listing to fill the edit form.');
}

async function stagePrg(plan) {
  const rom = state.rom;
  const revision = (codeBench.editRevision || 0) + 1;
  codeBench.editRevision = revision;
  const result = await api('edit-prg', {rom, plan});
  if (rom !== state.rom || revision !== codeBench.editRevision) return;
  codeBench.plan = plan;
  terrainControls();
  $('save-prg-plan').disabled = false;
  $('clear-prg-edits').disabled = false;
  note('prg-edit-summary', 'Staged ' + plan.edits.length + (plan.edits.length === 1 ? ' edit. ' : ' edits. ') +
    plan.edits.map(edit => hex(edit.offset) + ' · ' + edit.before + ' → ' + edit.after).slice(0, 6).join('  |  '));
  editExports('prg-exports', result, stem(state.romName) + '-prg', 'rom', 'Previewing PRG edits.');
}
$('prg-edit-form').addEventListener('submit', benchTask('prg-edit-summary', async event => {
  event.preventDefault();
  const before = $('edit-before').value.trim();
  const after = $('edit-after').value.trim();
  const offset = parseHex($('edit-offset').value, 'PRG offset');
  const existing = codeBench.plan?.edits || [];
  const edits = existing.filter(item => item.offset !== offset);
  edits.push({offset, before, after});
  await stagePrg({source_sha256: state.cartridge.sha256, edits});
}));
benchFile('import-prg-plan', 'prg-edit-summary', async file => stagePrg(await fileJSON(file)));
click('clear-prg-edits', () => {
  clearPrgEdits();
  labPreview(state.rom, 'PRG edits cleared.');
});
click('save-prg-plan', () => download(stem(state.romName) + '-prg-plan.json', codeBench.plan));
$('prg-ai').addEventListener('submit', benchTask('prg-status', async event => {
  event.preventDefault();
  const listing = codeBench.listing;
  $('prg-explanation').hidden = true;
  $('explain-prg').disabled = true;
  note('prg-status', 'Analyzing up to 64 rows…');
  try {
    const {explanation} = await api('explain-prg', {rom: state.rom, ...codeBench.input, brief: $('prg-brief').value});
    if (listing !== codeBench.listing) return;
    const observations = make('ul');
    for (const {offset, text} of explanation.observations) {
      const item = make('li');
      item.append(make('code', hex(offset)), document.createTextNode(' ' + text));
      observations.append(item);
    }
    $('prg-explanation').replaceChildren(make('p', 'AI INTERPRETATION', 'eyebrow'), make('p', explanation.summary), observations);
    $('prg-explanation').hidden = false;
    note('prg-status', 'AI interpretation available. Evidence is labeled on each listing row.');
  } finally {
    $('explain-prg').disabled = !state.ai || !codeBench.listing?.instructions.length;
  }
}));

click('export-chr', benchTask('chr-note', async () => {
  const base = state.rom;
  const start = state.start;
  const count = state.page.length;
  const edited = state.edits.size ? (await buildTileEdits()).rom : base;
  const {chr} = await api('read-chr', {rom: edited, start, count});
  if (state.rom !== base) return;
  download(stem(state.romName) + '-tiles-' + start + '.chr', chr, true);
}));
benchFile('open-chr', 'chr-note', async file => {
  const rom = state.rom;
  const start = state.tile;
  const sha = state.cartridge.sha256;
  const chr = await binary(file);
  const result = await api('write-chr', {rom, start, chr, source_sha256: sha});
  if (rom !== state.rom) return;
  const count = file.size / 16;
  note('chr-note', 'Staged raw CHR for tiles ' + start + '–' + (start + count - 1) + ' on the current cartridge.');
  editExports('chr-exports', result, stem(state.romName) + '-chr', 'rom', 'Previewing imported CHR.');
});

let paletteBytes = null;
function usePalette(colors) {
  pixelColors = colors;
  colors.forEach((color, slot) => $('tile-panel').style.setProperty('--chr-' + slot, color));
  if (state.page.length) drawTiles();
}
function applyPalette() {
  const slots = $('palette-slots').value.trim().split(/\s+/);
  if (slots.length !== 4 || slots.some(value => !/^[0-3]?[0-9A-F]$/i.test(value))) {
    throw new Error('Enter four color indices between 00 and 3F.');
  }
  usePalette(slots.map(slot => {
    const at = parseInt(slot, 16) * 3;
    return '#' + Array.from(paletteBytes.slice(at, at + 3), b => b.toString(16).padStart(2, '0')).join('');
  }));
}
benchFile('open-pal', 'chr-note', async file => {
  if (![192, 1536].includes(file.size)) throw new Error('Expected a 192-byte or 1,536-byte NES RGB palette.');
  paletteBytes = new Uint8Array(await file.arrayBuffer());
  $('palette-form').hidden = false;
  $('clear-pal').hidden = false;
  applyPalette();
  note('chr-note', 'Loaded ' + file.name + ' for the tile preview.' + (file.size === 1536 ? ' Showing the base 64 colors.' : ''));
});
$('palette-form').addEventListener('submit', benchTask('chr-note', async event => {
  event.preventDefault();
  applyPalette();
  note('chr-note', 'Tile preview colors updated.');
}));
click('clear-pal', () => {
  paletteBytes = null;
  $('palette-form').hidden = true;
  $('clear-pal').hidden = true;
  usePalette(defaultPixelColors);
  note('chr-note', 'Tile preview colors reset.');
});

async function loadDisk(data, name) {
  const revision = (diskBench.revision || 0) + 1;
  diskBench.revision = revision;
  const {image} = await api('inspect-fds', {disk: data});
  if (revision !== diskBench.revision) return;
  Object.assign(diskBench, {data, name, image});
  $('disk-name').textContent = name;
  $('disk-empty').hidden = true;
  $('disk-contents').hidden = false;
  $('download-disk').disabled = false;
  $('disk-patch').disabled = false;
  $('disk-side').replaceChildren(...image.sides.map(side => {
    const option = make('option', 'Side ' + (side.index + 1) + ' · ' + (side.game || 'Unnamed'));
    option.value = side.index;
    return option;
  }));
  renderSide();
  note('disk-status', image.sides.length + (image.sides.length === 1 ? ' side' : ' sides') +
    ' · ' + (image.headered ? 'Headered fwNES' : 'Headerless fwNES'));
}

function currentSide() {
  return diskBench.image.sides[Number($('disk-side').value)];
}
function renderSide() {
  const side = currentSide();
  $('disk-file').replaceChildren(...side.files.map(file => {
    const option = make('option', (file.index + 1) + ' · ' + (file.name || 'Unnamed'));
    option.value = file.index;
    return option;
  }));
  $('disk-file').disabled = !side.files.length;
  $('extract-disk-file').disabled = !side.files.length;
  $('replace-disk-file').disabled = !side.files.length;
  note('disk-metadata', 'Declared files ' + side.declared_count + ' · Parsed files ' + side.files.length +
    ' · Boot file ID ' + hex(side.boot_id, 2) + ' · Revision ' + side.revision +
    (side.trailing_nonzero ? ' · Nonzero bytes after file blocks' : ''));
  $('disk-files').replaceChildren(...side.files.map(file => {
    const row = make('tr');
    const index = make('td');
    const select = actionButton(file.index + 1, () => { $('disk-file').value = file.index; });
    select.classList.add('offset-link');
    index.append(select);
    row.append(index, make('td', file.name || 'Unnamed'), make('td', hex(file.id, 2)),
      make('td', file.kind), make('td', hex(file.address)), make('td', file.size),
      make('td', hex(file.offset, 6)), make('td', file.extra ? 'Beyond declared count' : 'Declared'));
    return row;
  }));
  note('disk-change', '');
  editExports('disk-exports');
}

function diskSelection() {
  const side = currentSide();
  return {side: side.index, index: Number($('disk-file').value)};
}

$('disk-side').addEventListener('change', renderSide);
click('example-disk', benchTask('disk-status', async () => {
  const {disk} = await api('demo-fds');
  await loadDisk(disk, 'forge-data-demo.fds');
}));
benchFile('open-disk', 'disk-status', async file => loadDisk(await binary(file), file.name));
click('download-disk', () => download(diskBench.name, diskBench.data, true));
click('export-disk-info', () => download(stem(diskBench.name) + '-directory.json', diskBench.image));
click('extract-disk-file', benchTask('disk-change', async () => {
  const data = diskBench.data;
  const {side, index} = diskSelection();
  const name = currentSide().files[index].name || 'unnamed';
  const {file} = await api('extract-fds', {disk: data, side, index});
  if (data !== diskBench.data) return;
  download('side-' + (side + 1) + '-' + filename(name) + '.bin', file, true);
}));
benchFile('replace-disk-file', 'disk-change', async file => {
  const data = diskBench.data;
  const selection = diskSelection();
  const sha = diskBench.image.sha256;
  const payload = await binary(file);
  const result = await api('replace-fds', {disk: data, ...selection, file: payload, source_sha256: sha});
  if (data !== diskBench.data || selection.side !== currentSide().index) return;
  note('disk-change', 'Staged a ' + file.size + '-byte replacement for file ' + (selection.index + 1));
  editExports('disk-exports', result, stem(diskBench.name) + '-edited', 'disk');
});
benchFile('disk-patch', 'disk-status', async file => {
  const data = diskBench.data;
  const {disk, format} = await api('patch', {rom: data, patch: await binary(file)});
  if (data !== diskBench.data) return;
  await loadDisk(disk, stem(diskBench.name) + '-patched.fds');
  note('disk-status', format === 'bps' ? 'BPS patch applied and target checksum verified.' :
    'IPS patch applied. IPS carries no base or target checksum.');
});
