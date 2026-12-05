// node make_ship.mjs in.glb label outdir texSize(0=keep)
// Produces the shippable asset: quantized + meshopt geometry, resampled animation, WebP textures.
// Writes <label>.glb (for byte measurement) and a web bundle: <label>.json {gltf, bin64} + <label>_tex*.webp
import fs from 'fs';
import zlib from 'zlib';
import path from 'path';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { quantize, meshopt, textureCompress, prune, dedup, resample } from '@gltf-transform/functions';
import { MeshoptEncoder, MeshoptDecoder } from 'meshoptimizer';
import sharp from 'sharp';

const [, , inPath, label, outDir, texArg] = process.argv;
const tex = parseInt(texArg || '0', 10);
fs.mkdirSync(outDir, { recursive: true });
await MeshoptEncoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({ 'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder });
const doc = await io.read(inPath);
// TINT=rrggbb: crew-slot glow. Every emissive texture becomes a grey intensity map (max channel, normalised) and the
// material's emissiveFactor carries the slot color, so one color value per instance recolors the droid in any engine.
if (process.env.TINT) {
  const hex = process.env.TINT, col = [0, 2, 4].map((i) => Math.pow(parseInt(hex.slice(i, i + 2), 16) / 255, 2.2));
  const done = new Set();
  for (const m of doc.getRoot().listMaterials()) {
    const t = m.getEmissiveTexture(); if (!t) continue;
    if (!done.has(t)) {
      done.add(t);
      const { data, info } = await sharp(Buffer.from(t.getImage())).removeAlpha().raw().toBuffer({ resolveWithObject: true });
      const n = info.width * info.height, g = Buffer.alloc(n * 3); let mx = 1;
      for (let i = 0; i < n; i++) mx = Math.max(mx, data[3 * i], data[3 * i + 1], data[3 * i + 2]);
      for (let i = 0; i < n; i++) { const v = Math.round(255 * Math.max(data[3 * i], data[3 * i + 1], data[3 * i + 2]) / mx); g[3 * i] = g[3 * i + 1] = g[3 * i + 2] = v; }
      t.setImage(await sharp(g, { raw: { width: info.width, height: info.height, channels: 3 } }).png().toBuffer()).setMimeType('image/png');
    }
    m.setEmissiveFactor(col).setBaseColorFactor([0.02, 0.02, 0.022, 1]).setExtras({ ...m.getExtras(), slotTint: true });
  }
}
if (process.env.RSONLY) { await doc.transform(resample({ tolerance: +(process.env.RTOL || 1e-4) })); fs.writeFileSync(path.join(outDir, `${label}.glb`), await io.writeBinary(doc)); console.log('RS', label); process.exit(0); }
if (process.env.RAW) { fs.writeFileSync(path.join(outDir, `${label}.glb`), await io.writeBinary(doc)); console.log('RAW', label); process.exit(0); }
const tc = { encoder: sharp, targetFormat: 'webp', quality: 88 };
if (tex) tc.resize = [tex, tex];
await doc.transform(dedup(), resample({ tolerance: +(process.env.RTOL || 1e-4) }), prune(), quantize(),
  meshopt({ encoder: MeshoptEncoder, level: 'high' }), textureCompress(tc));
const glb = await io.writeBinary(doc);
fs.writeFileSync(path.join(outDir, `${label}.glb`), glb);
// web bundle
const { json, resources } = await io.writeJSON(doc, { format: 'json', basename: label });
let bin = null;
for (const [uri, data] of Object.entries(resources)) {
  if (uri.endsWith('.bin')) { bin = data; continue; }
  const nu = `${label}_${uri}`;
  fs.writeFileSync(path.join(outDir, nu), data);
  for (const im of json.images || []) if (im.uri === uri) im.uri = nu;
}
for (const b of json.buffers || []) { if (b.uri && b.uri.endsWith('.bin')) delete b.uri; }
fs.writeFileSync(path.join(outDir, `${label}.json`), JSON.stringify({ gltf: json, bin64: Buffer.from(bin).toString('base64') }));
let animBytes = 0;
const br = (b) => zlib.brotliCompressSync(b, { params: { [zlib.constants.BROTLI_PARAM_QUALITY]: 11 } }).length;
console.log(JSON.stringify({ label, glb: glb.length, glb_br: br(glb), gzip: zlib.gzipSync(glb, { level: 9 }).length,
  images: (json.images || []).map((i) => i.uri), buffers: (json.buffers || []).length }));
