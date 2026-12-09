#!/usr/bin/env node
'use strict';

const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {readFile} = require('node:fs/promises');
const {resolve} = require('node:path');
const {chromium} = require('playwright');

const root = resolve(__dirname, '..');
const [fixtureArg, fixturePath] = process.argv.slice(2);
const batman = fixtureArg === '--batman';
const hostProof = fixtureArg === '--host' ? fixturePath : null;
const romFixture = hostProof ? null : batman ? fixturePath : fixtureArg;

function startStudio() {
  const server = spawn(process.env.PYTHON || 'python3', ['-m', 'forge', 'serve', '--port', '0'], {
    cwd: root,
    stdio: ['ignore', 'pipe', 'inherit'],
  });
  const url = new Promise((ready, fail) => {
    const timer = setTimeout(() => {
      server.kill();
      fail(new Error('Studio did not start.'));
    }, 10000);
    server.stdout.on('data', data => {
      const match = data.toString().match(/http:\/\/127\.0\.0\.1:\d+\//);
      if (match) {
        clearTimeout(timer);
        ready(match[0]);
      }
    });
    server.once('error', error => {
      clearTimeout(timer);
      fail(error);
    });
    server.once('exit', code => {
      clearTimeout(timer);
      fail(new Error('Studio exited with code ' + code));
    });
  });
  return {server, url};
}

async function visible(page, name, timeout = 10000) {
  const item = page.getByRole('button', {name, exact: true});
  await item.waitFor({state: 'visible', timeout});
  return item;
}

async function smoke() {
  const {server, url} = startStudio();
  let browser;
  try {
    const address = await url;
    browser = await chromium.launch();
    const page = await browser.newPage({viewport: {width: 390, height: 844}, hasTouch: true,
      permissions: ['clipboard-read', 'clipboard-write']});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(address);
    await page.getByRole('heading', {name: 'Open an NES game'}).waitFor();
    assert.equal(await page.locator('#game-options').getAttribute('open'), null);
    await (await visible(page, 'Try an example')).click();
    await page.getByRole('heading', {name: 'SIGNAL BELOW', exact: true}).waitFor();
    await (await visible(page, 'Play game')).click();
    const canvas = page.locator('#adapter-player canvas');
    await canvas.waitFor();
    const direction = page.locator('#adapter-player [data-pad="RIGHT"]');
    assert.ok((await direction.boundingBox()).width >= 44, 'Touch controls need a 44px target');
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Mobile layout overflow');
    await page.locator('#adapter-player [data-pad="START"]').tap();
    await (await visible(page, 'Pause')).click();
    await visible(page, 'Resume');
    await (await visible(page, 'Test game')).click();
    await visible(page, 'Save replay', 30000);
    assert.match(await page.locator('#adapter-review-search-status').textContent(), /Verified clear/);

    const cartridge = await readFile(resolve(root, 'examples/cartridges/signal-below.nes'));
    cartridge[cartridge.length - 1] ^= 1;
    await page.locator('#adapter-rom').setInputFiles({name: 'unprofiled.nes', mimeType: 'application/octet-stream',
      buffer: cartridge});
    await page.getByRole('heading', {name: 'unprofiled', exact: true}).waitFor();
    await visible(page, 'Play game');
    await visible(page, 'Inspect ROM');
    assert.equal(await page.locator('#adapter-build').isVisible(), false);
    assert.equal(await page.locator('#adapter-review-save').isVisible(), false);

    if (hostProof) {
      await page.locator('#adapter-rom').setInputFiles(resolve(hostProof, 'Signal-Depot.nes'));
      await page.getByRole('heading', {name: 'Signal-Depot', exact: true}).waitFor();
      await (await visible(page, 'Inspect ROM')).click();
      await page.getByText('Find stage transitions', {exact: true}).click();
      await page.locator('#host-first').fill('100');
      await page.locator('#host-last').fill('170');
      await page.locator('#host-watches').fill('0701');
      await page.locator('#host-replay').setInputFiles(resolve(hostProof, 'original-replay.json'));
      const save = page.getByRole('button', {name: 'Save transition report'});
      await page.waitForFunction(() => !document.querySelector('#host-export').disabled);
      const download = page.waitForEvent('download');
      await save.click();
      const report = JSON.parse(await readFile(await (await download).path(), 'utf8'));
      const transition = report.candidates.find(call => call.peak_watched_changes > 0);
      assert.equal(report.status, 'review-required');
      assert.equal(report.watched_ram_changes[0x701], 1);
      assert.ok(transition);
      await page.locator('#host-calls button').first().click();
      assert.match(await page.locator('#prg-origin').inputValue(), /^\$[A-F0-9]{4}$/);
    }

    if (romFixture) {
      await page.locator('#adapter-rom').setInputFiles(resolve(romFixture));
      const game = batman ? 'Batman: The Video Game' : 'Mitsume ga Tooru';
      await page.getByRole('heading', {name: game, exact: true}).waitFor();
      if (batman) {
        const input = page.getByLabel('Describe your new level');
        const brief = 'Build a rooftop with a quiet catwalk, terrace and trench called "Night Shift"';
        await input.fill(brief);
        await page.getByText('Use another AI', {exact: true}).click();
        await (await visible(page, 'Copy design prompt')).click();
        await page.getByText('Design prompt copied.').waitFor();
        const prompt = await page.evaluate(() => navigator.clipboard.readText());
        assert.match(prompt, /"version":\{"const":1\}/);
        assert.ok(prompt.endsWith(brief));
        await input.fill(JSON.stringify({version: 1, title: 'Night Shift', theme: 'rooftop', rooms: [
          {layout: 'catwalk', focus: 'recovery'}, {layout: 'terrace', focus: 'combat'},
          {layout: 'trench', focus: 'precision'},
        ]}));
        await (await visible(page, 'Generate level')).click();
        await visible(page, 'Save replay', 210000);
        await page.getByText('Hold Right: blocked at the shaft', {exact: true}).waitFor();
        const mapDownload = page.waitForEvent('download');
        await (await visible(page, 'Download Tiled map')).click();
        const map = JSON.parse(await readFile(await (await mapDownload).path(), 'utf8'));
        assert.deepEqual(map.layers.map(layer => layer.name), ['Rooms', 'Decoration', 'Solid terrain', 'Enemy spawns']);
      } else {
        await (await visible(page, 'Build extension')).click();
      }
      await (await visible(page, 'Play extension')).click();
      await page.waitForFunction(() => document.querySelector('#adapter-player [data-pad="START"]')?.disabled === false);
      await (await visible(page, 'Pause')).click();
      const patch = page.waitForEvent('download');
      await (await visible(page, 'Download patch')).click();
      assert.match((await patch).suggestedFilename(), /\.bps$/);
      if (!batman) {
        await (await visible(page, 'Test extension')).click();
        await visible(page, 'Save replay', 210000);
        await page.getByText('Playthrough passed.', {exact: true}).waitFor({timeout: 130000});
      }
    }
    assert.deepEqual(errors, []);
    console.log('Browser smoke passed for the example and unfamiliar ROM' + (romFixture ? ', plus extension build and test.' : '.'));
  } finally {
    await browser?.close();
    server.kill();
  }
}

smoke().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
