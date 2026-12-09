'use strict';

let pngSource = null;
let pngPrepared = null;
let pngRevision = 0;

function invalidatePNG() {
  pngPrepared = null;
  $('png-comparison').hidden = true;
  $('png-download').disabled = true;
  $('png-stage').disabled = true;
  editExports('png-exports');
}

function pngDimensions(data) {
  const signature = [137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82];
  const header = new Uint8Array(data);
  if (header.length !== 24 || signature.some((byte, i) => byte !== header[i])) {
    throw new Error('Choose a PNG image.');
  }
  const view = new DataView(data);
  const width = view.getUint32(16);
  const height = view.getUint32(20);
  if (!width || !height || width % 8 || height % 8) {
    throw new Error('PNG width and height must each be a nonzero multiple of 8.');
  }
  return {width, height};
}

function pngCapacity(width, height, start) {
  const count = width * height / 64;
  const available = state.cartridge.chr_bytes / 16 - start;
  if (count > available) {
    throw new Error('PNG needs ' + count + ' tiles, but only ' + available + ' fit from tile ' + start + '.');
  }
  return count;
}

function pngPalette() {
  const indices = $('png-slots').value.trim().split(/\s+/);
  if (indices.length !== 4 || indices.some(index => !/^[0-3]?[0-9a-f]$/i.test(index))) {
    throw new Error('Enter four NES color indices between 00 and 3F.');
  }
  const builtin = paletteBytes ? null : new jsnes.NES().ppu.palTable.curTable;
  return indices.map(index => {
    const slot = parseInt(index, 16);
    if (paletteBytes) return [...paletteBytes.subarray(slot * 3, slot * 3 + 3)];
    const color = builtin[slot];
    return [color & 255, (color >>> 8) & 255, (color >>> 16) & 255];
  });
}

function pngPreview() {
  const {width, height, data} = pngSource.image;
  const start = state.tile;
  const count = pngCapacity(width, height, start);
  const palette = pngPalette();
  const pixels = new Uint8Array(width * height);
  const canvas = $('png-mapped');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  const preview = ctx.createImageData(width, height);
  for (let i = 0, at = 0; i < pixels.length; i++, at += 4) {
    let index = 0;
    if (data[at + 3] >= 128) {
      let closest = Infinity;
      for (let slot = 0; slot < 4; slot++) {
        const [r, g, b] = palette[slot];
        const distance = (r - data[at]) ** 2 + (g - data[at + 1]) ** 2 + (b - data[at + 2]) ** 2;
        if (distance < closest) {
          closest = distance;
          index = slot;
        }
      }
      preview.data.set([...palette[index], 255], at);
    }
    pixels[i] = index;
  }
  ctx.putImageData(preview, 0, 0);

  // Pattern-table bytes follow the sheet in row-major tile order.
  const chr = new Uint8Array(count * 16);
  let offset = 0;
  for (let tileY = 0; tileY < height; tileY += 8) {
    for (let tileX = 0; tileX < width; tileX += 8) {
      for (let y = 0; y < 8; y++) {
        for (let x = 0; x < 8; x++) {
          const index = pixels[(tileY + y) * width + tileX + x];
          chr[offset + y] |= (index & 1) << (7 - x);
          chr[offset + 8 + y] |= (index >> 1) << (7 - x);
        }
      }
      offset += 16;
    }
  }

  pngPrepared = {rom: state.rom, sha: state.cartridge.sha256, start, count, chr};
  $('png-comparison').hidden = false;
  $('png-download').disabled = false;
  $('png-stage').disabled = false;
  const end = start + count - 1;
  const pageInfo = (start >> 8) !== (end >> 8) ? ' Spans a 4 KiB pattern-table boundary.' : '';
  note('png-status', width + ' × ' + height + ' PNG · ' + count + ' tiles · destination ' + start + '–' + end + '.' + pageInfo);
}

document.addEventListener('forge-cartridge-loaded', () => {
  pngRevision++;
  pngSource = null;
  $('png-preview').disabled = true;
  invalidatePNG();
  note('png-status', 'Use an image sized in multiples of 8 pixels. Transparent pixels use color index 0.');
});
benchFile('png-import', 'png-status', async file => {
  const revision = ++pngRevision;
  invalidatePNG();
  pngSource = null;
  $('png-preview').disabled = true;
  if (file.size > 16 * 1024 * 1024) throw new Error('Use a PNG no larger than 16 MiB.');
  const dimensions = pngDimensions(await file.slice(0, 24).arrayBuffer());
  if (revision !== pngRevision) return;
  pngCapacity(dimensions.width, dimensions.height, state.tile);
  const bitmap = await createImageBitmap(file);
  try {
    if (revision !== pngRevision) return;
    const canvas = $('png-source');
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(bitmap, 0, 0);
    pngSource = {name: file.name, image: ctx.getImageData(0, 0, canvas.width, canvas.height)};
    $('png-preview').disabled = false;
    pngPreview();
  } finally {
    bitmap.close();
  }
});
$('png-slots').addEventListener('input', invalidatePNG);
$('png-form').addEventListener('submit', benchTask('png-status', event => {
  event.preventDefault();
  if (!pngSource) return;
  invalidatePNG();
  pngPreview();
}));
click('png-download', benchTask('png-status', async () => {
  const asset = pngSource;
  const prepared = pngPrepared;
  const encoded = await binary(new Blob([prepared.chr]));
  if (prepared === pngPrepared) download(stem(asset.name) + '.chr', encoded, true);
}));
click('png-stage', benchTask('png-status', async () => {
  const prepared = pngPrepared;
  $('png-stage').disabled = true;
  try {
    const {rom, start, sha, chr} = prepared;
    const result = await api('write-chr', {rom, start, chr: await binary(new Blob([chr])), source_sha256: sha});
    if (prepared !== pngPrepared || rom !== state.rom) return;
    editExports('png-exports', result, stem(state.romName) + '-png-chr', 'rom', 'Previewing imported PNG tiles.');
    note('png-status', 'Staged ' + prepared.count + ' tiles at ' + start + '. BPS, IPS and ROM exports are ready.');
  } finally {
    if (prepared === pngPrepared) $('png-stage').disabled = false;
  }
}));
