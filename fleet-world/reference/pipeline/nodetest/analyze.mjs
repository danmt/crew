// node analyze.mjs in.glb label outdir  -> prints JSON with size breakdown and compressed variants
import fs from 'fs';
import zlib from 'zlib';
import path from 'path';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { quantize, meshopt, draco, textureCompress, prune, dedup, weld } from '@gltf-transform/functions';
import { MeshoptEncoder, MeshoptDecoder } from 'meshoptimizer';
import draco3d from 'draco3dgltf';
import sharp from 'sharp';

const [, , inPath, label, outDir] = process.argv;
fs.mkdirSync(outDir, { recursive: true });
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder,
  'draco3d.encoder': await draco3d.createEncoderModule(), 'draco3d.decoder': await draco3d.createDecoderModule(),
});
await MeshoptEncoder.ready;

const sizes = (buf) => ({
  raw: buf.length,
  gzip: zlib.gzipSync(buf, { level: 9 }).length,
  brotli: zlib.brotliCompressSync(buf, { params: { [zlib.constants.BROTLI_PARAM_QUALITY]: 11 } }).length,
});

async function load(stripAnims) {
  const doc = await io.read(inPath);
  if (stripAnims) doc.getRoot().listAnimations().forEach((a) => a.dispose());
  await doc.transform(prune());
  return doc;
}

function stats(doc) {
  let verts = 0, tris = 0, geomBytes = 0, skinBytes = 0, animBytes = 0, gpuVert = 0;
  const seen = new Set();
  for (const mesh of doc.getRoot().listMeshes()) for (const prim of mesh.listPrimitives()) {
    const pos = prim.getAttribute('POSITION'); verts += pos.getCount();
    const idx = prim.getIndices(); tris += (idx ? idx.getCount() : pos.getCount()) / 3;
    for (const sem of prim.listSemantics()) {
      const a = prim.getAttribute(sem); if (seen.has(a)) continue; seen.add(a);
      const b = a.getArray().byteLength; gpuVert += b;
      if (sem.startsWith('JOINTS') || sem.startsWith('WEIGHTS')) skinBytes += b; else geomBytes += b;
    }
    if (idx && !seen.has(idx)) { seen.add(idx); geomBytes += idx.getArray().byteLength; gpuVert += idx.getArray().byteLength; }
  }
  for (const anim of doc.getRoot().listAnimations()) for (const s of anim.listSamplers()) {
    for (const a of [s.getInput(), s.getOutput()]) if (a && !seen.has(a)) { seen.add(a); animBytes += a.getArray().byteLength; }
  }
  const textures = doc.getRoot().listTextures().map((t) => {
    const [w, h] = t.getSize() || [0, 0];
    return { name: t.getName(), mime: t.getMimeType(), w, h, bytes: t.getImage().byteLength, gpu: Math.round(w * h * 4 * 4 / 3) };
  });
  return { verts, tris: Math.round(tris), geomBytes, skinBytes, animBytes, textures,
    textureBytes: textures.reduce((s, t) => s + t.bytes, 0),
    gpuBytes: gpuVert + textures.reduce((s, t) => s + t.gpu, 0) };
}

const result = { label, file: inPath };
// 1. as exported (with animations)
{
  const doc = await load(false); const buf = await io.writeBinary(doc);
  result.asExported = { ...sizes(buf), ...stats(doc) };
}
// 2. model only (no animations) and compressed variants
const variants = [
  ['model_only', async (d) => {}],
  ['meshopt_webp2048', async (d) => { await d.transform(dedup(), quantize(), meshopt({ encoder: MeshoptEncoder, level: 'high' }), textureCompress({ encoder: sharp, targetFormat: 'webp', quality: 85 })); }],
  ['draco_webp2048', async (d) => { await d.transform(dedup(), draco({ method: 'edgebreaker' }), textureCompress({ encoder: sharp, targetFormat: 'webp', quality: 85 })); }],
  ['meshopt_webp512', async (d) => { await d.transform(dedup(), quantize(), meshopt({ encoder: MeshoptEncoder, level: 'high' }), textureCompress({ encoder: sharp, targetFormat: 'webp', quality: 85, resize: [512, 512] })); }],
  ['meshopt_webp256', async (d) => { await d.transform(dedup(), quantize(), meshopt({ encoder: MeshoptEncoder, level: 'high' }), textureCompress({ encoder: sharp, targetFormat: 'webp', quality: 85, resize: [256, 256] })); }],
];
result.variants = {};
for (const [name, fn] of variants) {
  const doc = await load(true); await fn(doc);
  const buf = await io.writeBinary(doc);
  fs.writeFileSync(path.join(outDir, `${label}_${name}.glb`), buf);
  const st = stats(doc);
  result.variants[name] = { ...sizes(buf), tris: st.tris, verts: st.verts, textureBytes: st.textureBytes, gpuBytes: st.gpuBytes,
    textures: st.textures.map((t) => `${t.w}x${t.h} ${t.mime} ${t.bytes}`) };
}
console.log(JSON.stringify(result, null, 1));
fs.writeFileSync(path.join(outDir, `${label}.json`), JSON.stringify(result, null, 1));
