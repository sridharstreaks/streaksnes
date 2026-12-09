'use strict';

const adapterState = {catalog: [], selected: null, baseROM: null, replayROM: null, trace: null,
  checking: false, previewing: false, stageRevision: null, stageDesign: null, review: null, game: null};
const editorControls = ['adapter-select', 'adapter-title', 'adapter-map', 'adapter-import',
  'adapter-export', 'adapter-reset', 'adapter-validate', 'adapter-build', 'adapter-recheck-compiler', 'adapter-rom',
  'adapter-map-review', 'adapter-brief', 'adapter-copy-prompt', 'adapter-draft', 'adapter-generate', 'adapter-generate-brief',
  'adapter-copy-design',
  'game-demo', 'game-play', 'game-project', 'game-tools'];
const replayControls = ['adapter-proof', 'replay-rom', 'replay-trace', 'replay-run'];

function setDisabled(ids, value) {
  for (const id of ids) $(id).disabled = value;
}

function option(value, label) {
  const node = make('option', label);
  node.value = value;
  return node;
}

function stages() {
  const {variants} = adapterState.selected;
  const {stages: labels} = variants[$('adapter-variant').value];
  $('adapter-start').replaceChildren(...labels.map((label, index) => option(index + 1, label)));
}

function readStage() {
  const stage = {title: $('adapter-title').value, map: $('adapter-map').value.trimEnd().split(/\r?\n/)};
  if (adapterState.stageRevision !== null) stage.revision = adapterState.stageRevision;
  if (adapterState.stageDesign !== null) stage.design = adapterState.stageDesign;
  return stage;
}

function writeStage(stage) {
  adapterState.stageRevision = stage.revision ?? null;
  adapterState.stageDesign = stage.design ?? null;
  $('adapter-title').value = stage.title;
  const map = $('adapter-map');
  map.value = stage.map.join('\n');
  map.rows = Math.min(18, stage.map.length);
  map.maxLength = stage.map.length > 9 && map.value.length > 650 ? 5500 : 650;
  $('adapter-downloads').hidden = true;
  $('game-build-tools').hidden = true;
  showReview(null);
}

function canBuildStage() {
  const {selected, baseROM} = adapterState;
  return Boolean(selected && (!selected.rom_required || baseROM)
    && adapterState.game?.match.variant === 'base');
}

function enableEditor() {
  setDisabled(editorControls, false);
  const {selected, baseROM} = adapterState;
  const build = $('adapter-build');
  const setup = $('adapter-build-setup');
  const allowed = canBuildStage();
  build.hidden = !allowed;
  $('adapter-generate-form').hidden = !allowed || !selected?.generation_brief;
  $('adapter-edit-options').hidden = !allowed;
  $('adapter-plan').hidden = !selected?.planning_brief;
  $('adapter-draft').hidden = !state.ai;
  build.textContent = selected?.build_available ? 'Build extension' : 'Set up build tools';
  $('adapter-map-review').hidden = !selected?.stage_review;
  $('adapter-map-review').disabled = !baseROM;
  if (!allowed || selected.build_available) {
    setup.hidden = true;
    build.removeAttribute('aria-controls');
    build.removeAttribute('aria-expanded');
  }
}

function playAdapterROM(rom, snapshot = null) {
  $('game-preview').hidden = false;
  adapterPlayer.load(rom, snapshot);
  if (adapterPlayer.nes && state.tab === 'adapter') {
    $('game-preview').scrollIntoView({block: 'nearest'});
    adapterPlayer.node.querySelector('canvas').focus({preventScroll: true});
  }
}

function updateReplayInputs() {
  const {selected, replayROM, trace, checking, baseROM} = adapterState;
  const available = adapterState.catalog.some(adapter => adapter.replay_available);
  setDisabled(replayControls, checking || !available);
  $('replay-run').disabled = checking || !available || !replayROM || !trace;
  $('adapter-proof').hidden = !selected || (selected.rom_required && !baseROM);
  $('replay-inputs').textContent = available
    ? (replayROM?.name || 'No ROM selected') + ' · ' + (trace?.name || 'No replay selected')
    : 'Install Node.js 18 or later to check replays.';
}

function selectGame(game, adapter = null) {
  adapterState.game = game;
  adapterState.selected = adapter;
  adapterState.baseROM = game?.match.variant === 'base' ? game.rom : null;
  adapterState.replayROM = game ? {data: game.rom, name: game.name} : null;
  $('adapter-select').value = adapter?.id ?? '';
  $('adapter-edit-options').open = false;
  $('adapter-build-setup').hidden = true;
  $('adapter-build').removeAttribute('aria-expanded');
  $('adapter-build').removeAttribute('aria-controls');
  $('adapter-downloads').hidden = true;
  $('game-build-tools').hidden = true;
  if (adapter) writeStage(adapter.manifest);
  else showReview(null);
  stopRecording();
  adapterPlayer.clear();
  $('adapter-recording').hidden = true;
  $('game-preview').hidden = true;
  $('adapter-legend').textContent = adapter?.legend ?? '';
  $('adapter-brief').value = adapter?.planning_brief ?? '';
  $('adapter-generate-brief').value = adapter?.generation_brief ?? '';
  $('adapter-external-design').open = false;
  $('adapter-plan').open = false;
  $('adapter-map').classList.toggle('adapter-map-wide', Boolean(adapter?.manifest.map.some(row => row.length > 32)));
  const link = $('adapter-rom-link');
  link.hidden = !adapter?.rom_url || Boolean(game);
  if (adapter?.rom_url) link.href = adapter.rom_url;

  const variants = Object.entries(adapter?.variants ?? {}).map(([key, variant]) =>
    option(key, (key === 'base' ? 'Original' : 'Extended') + ' · ' + variant.stages.length + ' stages'));
  $('adapter-variant').replaceChildren(...variants);
  $('adapter-stage-options').hidden = !variants.length || !adapter.replay_available;
  if (variants.length) {
    $('adapter-variant').value = 'target';
    stages();
    $('adapter-start').value = String(adapter.variants.target.stages.length);
  }
  setDisabled(['adapter-variant', 'adapter-start', 'adapter-preview'], !variants.length || !adapter?.replay_available);

  const playable = game && !game.cartridge.has_trainer && game.cartridge.format !== 'NES 2.0';
  $('game-actions').hidden = !game;
  $('game-play').hidden = !playable;
  $('game-test').hidden = !game?.project || !adapterState.catalog.some(item => item.replay_available);
  $('game-project').hidden = !game?.project;
  $('game-tools').hidden = !game;
  $('adapter-rom-label').textContent = game ? 'Open another ROM' : 'Open NES ROM';
  $('game-heading').textContent = game?.title || adapter?.name || 'Open an NES game';
  $('game-summary').textContent = !game
    ? (adapter ? 'Open the original ROM for this game to get started.' : 'Play a ROM or build an extension for a supported game.')
    : game.project ? 'Play, test or edit this project.'
    : !playable ? 'Open ROM tools to inspect this cartridge.'
    : canBuildStage() ? 'Play the game or build a stage extension.'
    : 'Play or inspect this ROM. Stage editing requires a supported original ROM.';
  enableEditor();
  updateReplayInputs();
}

let catalogRequest;
function loadGameCatalog() {
  catalogRequest ??= api('adapters').then(({adapters}) => {
    adapterState.catalog = adapters;
    $('adapter-select').replaceChildren(option('', 'Choose a game'), ...adapters.map(adapter => option(adapter.id, adapter.name)));
    $('adapter-select').disabled = false;
    updateReplayInputs();
  }).catch(error => {
    catalogRequest = null;
    throw error;
  });
  return catalogRequest;
}

async function openGame(rom, name) {
  const [{cartridge, match, project}] = await Promise.all([api('open-game', {rom}), loadGameCatalog()]);
  const adapter = adapterState.catalog.find(item => item.id === match.adapter);
  const title = match.game || project?.title || name.replace(/\.nes$/i, '');
  const game = {rom, name: name || filename(title) + '.nes', title, cartridge, match, project};
  selectGame(game, adapter);
  status('adapter');
}

async function editStage(action) {
  setDisabled(editorControls, true);
  try {
    return await action();
  } finally {
    enableEditor();
  }
}

function showBuild(build) {
  const title = build.report.title;
  const name = filename(adapterState.selected.name + ' ' + title);
  const box = $('adapter-downloads');
  const test = $('adapter-review-find');
  const play = actionButton('Play extension', task('adapter', async () => {
    if (build.recording && adapterState.selected.replay_available) {
      await startRecording(build, name);
      return;
    }
    const selected = adapterState.selected;
    play.disabled = true;
    try {
      let snapshot = null;
      if (build.preview && selected.replay_available) {
        status('adapter', 'Opening the extension…');
        ({snapshot} = await api('replay-preview', {rom: build.rom, trace: build.preview}));
        if (selected !== adapterState.selected || box.hidden) return;
      }
      stopRecording();
      $('adapter-recording').hidden = true;
      $('adapter-preview-status').textContent = title;
      playAdapterROM(build.rom, snapshot);
      status('adapter');
    } finally {
      play.disabled = false;
    }
  }));
  play.id = build.recording ? 'record-build' : 'play-build-title';
  box.replaceChildren(play, test, actionButton('Download patch', () => download(name + '.bps', build.patch, true)));
  if (build.tiled_map) {
    box.append(actionButton('Download Tiled map', () => download(name + '.tmj', build.tiled_map)));
  }
  play.classList.add('primary');

  const tools = $('game-build-tools');
  tools.replaceChildren(
    actionButton('Play from title', () => {
      stopRecording();
      $('adapter-recording').hidden = true;
      $('adapter-preview-status').textContent = title;
      playAdapterROM(build.rom);
    }),
    actionButton('Use extension for replay', () => {
      if (!adapterState.selected.replay_available || adapterState.checking) return;
      adapterState.replayROM = {data: build.rom, name: name + '.nes'};
      updateReplayInputs();
      $('game-options').open = true;
      $('game-replays').open = true;
      $('replay-trace').focus();
    }),
    actionButton('Download original ROM', () => download(filename(adapterState.selected.name + ' base') + '.nes', build.base, true)),
    actionButton('Download extended ROM', () => download(name + '.nes', build.rom, true)),
    actionButton('Download build details', () => download(name + '-build.json', build.report)),
  );
  tools.hidden = false;
  box.hidden = false;
  showReview(build.review ?? (build.completion_available ? {sections: []} : null), build.rom);
  const currentReview = adapterState.review;
  if (currentReview) {
    currentReview.shortcutReview = Boolean(build.review);
    currentReview.referenceAvailable = build.review_replay_available;
    currentReview.completionScope = build.report.completion_scope;
    $('adapter-review-run').disabled = !build.review_replay_available;
    if (build.verification) showVerifiedCompletion(currentReview, build.verification);
  }
  test.hidden = !adapterState.selected.replay_available ||
    !(build.completion_available || build.review_replay_available || build.preview);
  test.onclick = build.completion_available ? () => runCompletion() : build.review_replay_available
    ? () => runReview() : () => verifyBuildPreview(build);
  updateRecordingControls();
}

async function verifyBuildPreview(build) {
  const button = $('adapter-review-find');
  const action = button.onclick;
  button.disabled = true;
  status('adapter', 'Checking the extension’s entry point…');
  try {
    await api('replay-preview', {rom: build.rom, trace: build.preview});
    if (!$('adapter-downloads').hidden && button.onclick === action) {
      status('adapter', 'Extension entry verified.');
    }
  } catch (error) {
    if (!$('adapter-downloads').hidden && button.onclick === action) status('adapter', error.message, true);
  } finally {
    if (button.onclick === action) button.disabled = false;
  }

}

function drawReviewMap() {
  const section = adapterState.review?.sections[Number($('adapter-review-section').value)];
  if (!section) return;
  const map = $('adapter-review-map');
  const figure = make('div');
  figure.className = 'adapter-review-image';
  const image = make('img');
  image.src = 'data:image/png;base64,' + section.image;
  image.alt = section.name + ' native tile layout';
  image.width = section.width;
  image.height = section.height;
  const canvas = make('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  canvas.width = section.width;
  canvas.height = section.height;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#2edaff55';
  if ($('adapter-review-collision').checked) {
    for (const [x, y] of section.collision) ctx.fillRect(x, y, 16, 16);
  }
  ctx.font = '12px monospace';
  ctx.fillStyle = '#fff';
  ctx.strokeStyle = '#ffffff70';
  for (const {screen} of section.screens) {
    const x = (screen - 1) * 256;
    ctx.beginPath();
    ctx.moveTo(x + .5, 0);
    ctx.lineTo(x + .5, canvas.height);
    ctx.stroke();
    ctx.fillText(String(screen), x + 6, 13);
  }
  if ($('adapter-review-spawns').checked) {
    for (const {x, y, marker} of section.actors) {
      ctx.fillStyle = '#271500';
      ctx.fillRect(x - 8, y - 8, 16, 16);
      ctx.fillStyle = '#ffdf78';
      ctx.fillText(marker, x - 3, y + 4);
    }
  }
  figure.append(image, canvas);
  map.replaceChildren(figure);
  $('adapter-review-summary').textContent = section.enemy_roles.join(', ') + ' · ' +
    section.actors.length + ' spawn points · ' + section.longest_flat_px + ' px longest level stretch';
  $('adapter-review-findings').replaceChildren(...section.findings.map(message => make('li', message)));
}

function showReview(review, rom) {
  adapterState.review = review ? {...review, rom, trace: null, generated: null} : null;
  $('adapter-review').hidden = !review;
  if (!review) return;
  const hasMap = Boolean(review.sections.length);
  $('adapter-review-layout').hidden = !hasMap;
  $('adapter-review-layout').open = false;
  $('adapter-review-section').replaceChildren(...review.sections.map((section, index) => option(index, section.name)));
  $('adapter-review-trace').value = '';
  $('adapter-review-trace').disabled = false;
  $('adapter-review-play').hidden = !rom || !adapterState.selected?.replay_available || !hasMap;
  $('adapter-review-find').disabled = false;
  $('adapter-review-save').hidden = true;
  $('adapter-review-search-status').textContent = '';
  $('adapter-review-run').disabled = false;
  $('adapter-review-status').textContent = rom ? '' : 'Build the extension to test it.';
  $('adapter-review-results').replaceChildren();
  if (hasMap) drawReviewMap();
}

for (const id of ['adapter-review-section', 'adapter-review-collision', 'adapter-review-spawns']) {
  $(id).addEventListener('change', drawReviewMap);
}
click('adapter-map-review', task('adapter', async () => editStage(async () => {
  const {review} = await api('adapter-map-review', {
    adapter: adapterState.selected.id, stage: readStage(), rom: adapterState.baseROM,
  });
  showReview(review);
  status('adapter', review ? '' : 'A map preview is unavailable for this layout.');
  if (review) {
    $('adapter-review-layout').open = true;
    $('adapter-review').scrollIntoView({block: 'nearest'});
  }
})));
onFile('adapter-review-trace', 'adapter', async file => {
  const current = adapterState.review;
  const trace = await fileJSON(file);
  if (current === adapterState.review) {
    current.trace = trace;
    $('adapter-review-status').textContent = 'Loaded ' + file.name + '.';
    $('adapter-review-run').disabled = false;
  }
});
async function runReview() {
  const current = adapterState.review;
  const button = $('adapter-review-run');
  const statusLine = $('adapter-review-status');
  button.disabled = true;
  $('adapter-review-find').disabled = true;
  $('adapter-review-trace').disabled = true;
  statusLine.textContent = 'Replaying the clear and checking common shortcuts…';
  $('adapter-review-results').replaceChildren();
  try {
    const result = await api('adapter-play-review', {
      adapter: adapterState.selected.id, rom: current.rom, trace: current.trace,
    });
    if (current !== adapterState.review) return;
    statusLine.textContent = result.completion.result === 'pass'
      ? 'Playthrough passed.' : 'Replay ended before the level was cleared.';
    const messages = {held: 'shortcut stopped', bypassed: 'shortcut cleared', 'not-reached': 'test start not reached'};
    $('adapter-review-results').replaceChildren(...result.probes.map(probe =>
      make('li', probe.label + ' · ' + messages[probe.status])));
  } catch (error) {
    if (current === adapterState.review) statusLine.textContent = error.message;
  } finally {
    if (current === adapterState.review) {
      button.disabled = false;
      $('adapter-review-find').disabled = false;
      $('adapter-review-trace').disabled = false;
    }
  }
}
click('adapter-review-run', runReview);

function showVerifiedCompletion(current, result) {
  current.trace = result.replay;
  current.generated = result.replay;
  $('adapter-review-save').hidden = false;
  const scope = current.completionScope ?? 'clear';
  $('adapter-review-search-status').textContent = 'Verified ' + scope + ' in ' +
    result.verification_frames.toLocaleString() + ' frames.';
  if (result.controls?.length) {
    $('adapter-review-results').replaceChildren(...result.controls.map(control => make('li',
      control.label + ': ' + (control.outcome === 'blocked' ? 'blocked at the shaft' : 'reached the checkpoint'))));
  }
}

async function runCompletion(game = false) {
  const current = adapterState.review;
  const controls = ['adapter-review-find', 'adapter-review-run', 'adapter-review-trace', 'game-test'];
  const searchStatus = $('adapter-review-search-status');
  setDisabled(controls, true);
  searchStatus.textContent = 'Finding a route and testing it from power-on…';
  $('adapter-review').scrollIntoView({block: 'nearest'});
  try {
    const result = await api(game ? 'game-test' : 'adapter-complete', {adapter: adapterState.selected?.id, rom: current.rom});
    if (current !== adapterState.review) return;
    if (result.status === 'verified') {
      showVerifiedCompletion(current, result);
      if (current.shortcutReview) await runReview();
    } else {
      const location = result.best?.screen
        ? result.best.section + ', screen ' + result.best.screen : result.checkpoint;
      const message = {
        'entry-not-reached': 'Search could not enter the stage',
        'no-route-found': 'Search stopped without a verified clear',
        'budget-exhausted': 'Search used its frame budget',
        'challenge-bypassed': 'A shortcut bypassed the required move',
        'verification-failed': 'A candidate clear diverged when replayed from power-on',
      };
      searchStatus.textContent = message[result.status] + ' · ' + location + '.';
    }
  } catch (error) {
    if (current === adapterState.review) searchStatus.textContent = error.message;
  } finally {
    if (current === adapterState.review) {
      setDisabled(controls, false);
      $('adapter-review-run').disabled = !(current.trace || current.referenceAvailable);
    }
  }
}
click('adapter-review-save', () => {
  const trace = adapterState.review?.generated;
  if (trace) download(filename(adapterState.review.sections.length ? $('adapter-title').value : adapterState.game.title) + '-replay.json', trace);
});

function replayReport(label, report) {
  const section = make('details');
  const summary = make('summary', label + ' · ' + report.checks.length + ' checkpoints passed');
  const checks = make('ul');
  for (const check of report.checks) checks.append(make('li', check.label + ' (frame ' + check.frame + ')'));
  section.append(summary, checks);
  return section;
}

async function checkReplay(message, run) {
  adapterState.checking = true;
  updateReplayInputs();
  status('replay', message);
  $('replay-results').replaceChildren();
  try {
    await run();
  } finally {
    adapterState.checking = false;
    updateReplayInputs();
  }
}

$('adapter-select').addEventListener('change', task('adapter', async event => editStage(async () => {
  const adapter = adapterState.catalog.find(item => item.id === event.target.value);
  if (!adapter || adapter.rom_required) {
    selectGame(null, adapter);
    status('adapter');
    return;
  }
  const {rom} = await api('game-example', {adapter: adapter.id});
  await openGame(rom, adapter.name);
})));
$('adapter-variant').addEventListener('change', stages);
$('adapter-editor').addEventListener('input', event => {
  if (event.target.id === 'adapter-brief' || event.target.closest('#adapter-review')) return;
  $('adapter-downloads').hidden = true;
  $('game-build-tools').hidden = true;
  showReview(null);
});
$('adapter-editor').addEventListener('submit', task('adapter', async event => {
  event.preventDefault();
  const stage = readStage();
  await editStage(async () => {
    await api('adapter-stage', {adapter: adapterState.selected.id, stage});
    status('adapter', 'Stage manifest passed validation.');
  });
}));
onFile('adapter-import', 'adapter', file => editStage(async () => {
  const {stage} = await api('adapter-stage', {adapter: adapterState.selected.id, stage: await fileJSON(file)});
  writeStage(stage);
  status('adapter', 'Loaded ' + file.name + '.');
}));
click('adapter-copy-prompt', task('adapter', async () => {
  const {prompt} = await api('adapter-stage-prompt', {
    adapter: adapterState.selected.id, brief: $('adapter-brief').value,
  });
  await navigator.clipboard.writeText(prompt);
  status('adapter', 'Planning prompt copied.');
}));
click('adapter-draft', task('adapter', () => editStage(async () => {
  status('adapter', 'Drafting the stage…');
  const {stage} = await api('adapter-propose-stage', {
    adapter: adapterState.selected.id, brief: $('adapter-brief').value,
  });
  writeStage(stage);
  status('adapter', 'Draft ready. Review the map before building.');
})));
document.addEventListener('forge-provider-loaded', () => { $('adapter-draft').hidden = !state.ai; });
click('adapter-export', task('adapter', async () => {
  const {stage} = await api('adapter-stage', {adapter: adapterState.selected.id, stage: readStage()});
  download(filename(stage.title) + '.json', stage);
}));
click('adapter-reset', () => {
  writeStage(adapterState.selected.manifest);
  status('adapter', 'Restored the default stage.');
});
click('adapter-copy-design', task('adapter', async () => {
  const {prompt} = await api('expansion-prompt', {rom: adapterState.baseROM, brief: $('adapter-generate-brief').value});
  await navigator.clipboard.writeText(prompt);
  status('adapter', 'Design prompt copied.');
}));
$('adapter-generate-form').addEventListener('submit', task('adapter', async event => {
  event.preventDefault();
  const brief = $('adapter-generate-brief').value;
  await editStage(async () => {
    status('adapter', 'Designing the level and verifying a playthrough…');
    const build = await api('generate-expansion', {rom: adapterState.baseROM, brief});
    writeStage(build.stage);
    showBuild(build);
    status('adapter', build.stage.title + ' is ready to play.');
  });
}));
click('adapter-build', task('adapter', async () => {
  if (!adapterState.selected.build_available) {
    const setup = $('adapter-build-setup');
    setup.hidden = !setup.hidden;
    $('adapter-build').setAttribute('aria-expanded', !setup.hidden);
    return;
  }
  const stage = readStage();
  await editStage(async () => {
    $('adapter-downloads').hidden = true;
    $('game-build-tools').hidden = true;
    status('adapter', 'Building the extension…');
    const {selected, baseROM} = adapterState;
    const build = await api('adapter-build', {adapter: selected.id, stage,
      rom: selected.rom_required ? baseROM : undefined});
    showBuild(build);
    const added = build.report.added_screens ? build.report.added_screens + ' screens inserted. '
      : build.report.added_columns ? build.report.added_columns + ' columns appended. ' : '';
    const edited = build.report.edited_screens === 1 ? 'One screen updated.' : '';
    status('adapter', stage.title + ' is ready. ' + added + edited);
  });
}));
onFile('adapter-rom', 'adapter', file => editStage(async () => {
  status('adapter', 'Opening ROM…');
  await openGame(await binary(file), file.name);
}));
click('game-demo', task('adapter', () => editStage(async () => {
  const {rom} = await api('game-demo');
  await openGame(rom, 'Signal Below.nes');
})));
click('game-play', () => {
  const game = adapterState.game;
  stopRecording();
  $('adapter-recording').hidden = true;
  $('adapter-preview-status').textContent = game.title;
  playAdapterROM(playableROM(game.rom, game.cartridge));
});
click('game-project', task('adapter', async () => {
  const {rom, project} = adapterState.game;
  tab('project');
  setProject(project, rom);
  await buildProject();
}));
click('game-tools', task('rom', async () => {
  const {rom, name} = adapterState.game;
  tab('rom');
  await loadCartridge(rom, name);
}));
click('game-test', () => {
  showReview({sections: []}, adapterState.game.rom);
  $('adapter-review-status').textContent = '';
  runCompletion(true);
});
click('adapter-recheck-compiler', benchTask('adapter-compiler-status', async () => {
  note('adapter-compiler-status', 'Checking for cl65…');
  await editStage(async () => {
    const {adapters} = await api('adapters');
    const {build_available: available} = adapters.find(item => item.id === adapterState.selected.id);
    adapterState.selected.build_available = available;
  });
  if (adapterState.selected.build_available) {
    note('adapter-compiler-status', '');
    status('adapter', 'cc65 detected. You can build the extension.');
    $('adapter-build').focus();
  } else {
    note('adapter-compiler-status', 'Studio still cannot find cl65. Restart Studio if you changed Path.', true);
  }
}));
click('adapter-preview', async () => {
  const selected = adapterState.selected;
  adapterState.previewing = true;
  const controls = ['adapter-preview', 'adapter-variant', 'adapter-start'];
  setDisabled(controls, true);
  updateRecordingControls();
  const variant = $('adapter-variant').value;
  const stage = Number($('adapter-start').value);
  const label = $('adapter-start').selectedOptions[0].textContent;
  const note = $('adapter-preview-status');
  note.textContent = 'Replaying to ' + label + '…';
  try {
    const {rom, snapshot} = await api('adapter-preview', {adapter: selected.id, variant, stage});
    if (selected !== adapterState.selected) return;
    note.textContent = label + ' · entry checkpoint verified.';
    playAdapterROM(rom, snapshot);
  } catch (error) {
    note.textContent = error.message;
  } finally {
    adapterState.previewing = false;
    if (selected === adapterState.selected) setDisabled(controls, false);
    updateRecordingControls();
  }
});
onFile('replay-rom', 'replay', async file => {
  const data = await binary(file);
  const match = await api('identify-adapter', {rom: data});
  adapterState.replayROM = {data, name: file.name};
  updateReplayInputs();
  status('replay', match.adapter
    ? 'Matched ' + match.game + ' (' + match.variant + ') by SHA-256.'
    : 'ROM loaded. Supply a replay with the same SHA-256.');
});
onFile('replay-trace', 'replay', async file => {
  adapterState.trace = {data: await fileJSON(file), name: file.name};
  updateReplayInputs();
  status('replay', 'Replay loaded.');
});
click('replay-run', task('replay', () => checkReplay('Running controller replay…', async () => {
  const {replayROM, trace} = adapterState;
  const report = await api('replay', {rom: replayROM.data, trace: trace.data});
  $('replay-results').append(replayReport(replayROM.name, report));
  status('replay', 'Replay passed at ' + report.frames.toLocaleString() + ' frames.');
})));
click('adapter-proof', task('replay', () => checkReplay('Verifying the base and extended playthroughs…', async () => {
  const {selected, baseROM} = adapterState;
  const proof = await api('adapter-verify', {adapter: selected.id, rom: selected.rom_required ? baseROM : undefined});
  if (proof.base) $('replay-results').append(replayReport('Original', proof.base));
  $('replay-results').append(replayReport('Extended', proof.target));
  status('replay', proof.build ? proof.build.title + ' playthrough and BPS patch verified.'
    : selected.rom_required ? 'Two opening screens matched. Ridge Crossing and the BPS patch verified.' :
    proof.shared_checkpoints + ' original checkpoints matched through the Stage 5 clear. ' +
    'Both endings and the BPS patch verified.');
})));

task('adapter', loadGameCatalog)();
click('show-adapter', task('adapter', loadGameCatalog));
