// node pack.mjs ship.json workdir out.json droidname mats.json
// Rebuilds a shipped {gltf, bin64} bundle with the baked primitives from workdir/out:
// every untouched bufferView keeps its compressed meshopt bytes verbatim; replaced attribute views and the
// shared index view are re-encoded (meshopt, no filter: lossless on the already-quantized data).
// Adds TEXCOORD_0 + basecolor/mr webp textures (external uris <droid>_basecolor.webp / <droid>_mr.webp).
// mats.json: { materialName: {textured:true} | {color:[r,g,b,a] (linear), metal, rough} } applied after.
import fs from 'fs';
import path from 'path';
import { createRequire } from 'module';
const require = createRequire(path.resolve('/home/claude/droids/nodetest/package.json'));
const { MeshoptDecoder, MeshoptEncoder } = await import(require.resolve('meshoptimizer'));
await MeshoptDecoder.ready; await MeshoptEncoder.ready;
const [, , shipPath, wd, outPath, droid, matsPath] = process.argv;
const ship = JSON.parse(fs.readFileSync(shipPath, 'utf8'));
const g = JSON.parse(JSON.stringify(ship.gltf));
const bin0 = Buffer.from(ship.bin64, 'base64');
const meta = JSON.parse(fs.readFileSync(path.join(wd, 'meta.json'), 'utf8'));
const matCfg = JSON.parse(fs.readFileSync(matsPath, 'utf8'));
const views = g.bufferViews.map((v) => {
  const x = v.extensions && v.extensions.EXT_meshopt_compression;
  if (!x) return { raw: bin0.subarray(v.byteOffset || 0, (v.byteOffset || 0) + v.byteLength), plain: true };
  return { comp: bin0.subarray(x.byteOffset || 0, (x.byteOffset || 0) + x.byteLength) };
});
function decodeView(i) {
  const v = g.bufferViews[i], x = v.extensions.EXT_meshopt_compression;
  const out = new Uint8Array(x.count * x.byteStride);
  MeshoptDecoder.decodeGltfBuffer(out, x.count, x.byteStride, views[i].comp, x.mode, x.filter);
  return out;
}
const useCount = {};
g.accessors.forEach((a) => { useCount[a.bufferView] = (useCount[a.bufferView] || 0) + 1; });
const meshIdx = g.nodes.find((n) => n.skin !== undefined && n.mesh !== undefined).mesh;
const STRIDE = { POSITION: 8, NORMAL: 4, JOINTS_0: 4, WEIGHTS_0: 4, TEXCOORD_0: 4 };
const ELEM = { POSITION: [3, 2], NORMAL: [3, 1], JOINTS_0: [4, 1], WEIGHTS_0: [4, 1], TEXCOORD_0: [2, 2] }; // [components, bytes]
function strided(sem, buf) {
  const [nc, nb] = ELEM[sem], es = nc * nb, n = buf.length / es, st = STRIDE[sem], out = new Uint8Array(n * st);
  for (let i = 0; i < n; i++) out.set(buf.subarray(i * es, i * es + es), i * st);
  return [out, n];
}
function setView(i, data, count, stride, mode) {
  const enc = MeshoptEncoder.encodeGltfBuffer(data, count, stride, mode);
  const v = g.bufferViews[i]; const x = v.extensions.EXT_meshopt_compression;
  delete x.filter; x.mode = mode; x.byteStride = stride; x.count = count;
  v.byteLength = data.length; if (mode === 'ATTRIBUTES') v.byteStride = stride;
  views[i] = { comp: Buffer.from(enc) };
}
function newView(data, count, stride, mode, target) {
  g.bufferViews.push({ buffer: 1, byteOffset: 0, byteLength: data.length, target, ...(mode === 'ATTRIBUTES' ? { byteStride: stride } : {}),
    extensions: { EXT_meshopt_compression: { buffer: 0, byteOffset: 0, byteLength: 0, mode, byteStride: stride, count } } });
  views.push({ comp: Buffer.from(MeshoptEncoder.encodeGltfBuffer(data, count, stride, mode)) });
  return g.bufferViews.length - 1;
}
const newIdx = {}; // accessor index -> Uint16Array
for (const e of meta.prims) {
  const jp = g.meshes[meshIdx].primitives[e.pi];
  const rd = (n) => new Uint8Array(fs.readFileSync(path.join(wd, 'out', `p${e.pi}_${n}.bin`)));
  const ix = new Uint32Array(rd('indices').slice().buffer);
  const nv = ix.reduce((m, x) => Math.max(m, x), 0) + 1;
  const [remap] = MeshoptEncoder.reorderMesh(ix, true, false);   // indices remapped in place
  const reord = (sem, buf) => { const es = ELEM[sem][0] * ELEM[sem][1], o = new Uint8Array(buf.length); for (let i = 0; i < nv; i++) o.set(buf.subarray(i * es, i * es + es), remap[i] * es); return o; };
  for (const sem of ['POSITION', 'NORMAL', 'JOINTS_0', 'WEIGHTS_0', 'TEXCOORD_0']) {
    const buf = reord(sem, rd(sem));
    if (sem === 'TEXCOORD_0') {
      const [uvd, un] = strided(sem, buf); const bv = newView(uvd, un, 4, 'ATTRIBUTES', 34962);
      g.accessors.push({ bufferView: bv, byteOffset: 0, componentType: 5123, normalized: true, count: un, type: 'VEC2' });
      jp.attributes.TEXCOORD_0 = g.accessors.length - 1; continue;
    }
    const ai = jp.attributes[sem], a = g.accessors[ai];
    if (useCount[a.bufferView] !== 1 || a.byteOffset) throw new Error('shared attribute view ' + sem);
    if (sem === 'NORMAL') {   // re-apply the octahedral filter (idempotent on already-filtered int8 normals)
      const i8 = new Int8Array(buf.buffer), n = i8.length / 3, f = new Float32Array(n * 4);
      for (let i = 0; i < n; i++) { const x = i8[i * 3] / 127, y = i8[i * 3 + 1] / 127, z = i8[i * 3 + 2] / 127, l = Math.hypot(x, y, z) || 1; f[i * 4] = x / l; f[i * 4 + 1] = y / l; f[i * 4 + 2] = z / l; }
      const filt = MeshoptEncoder.encodeFilterOct(f, n, 4, 8);
      setView(a.bufferView, filt, n, 4, 'ATTRIBUTES'); g.bufferViews[a.bufferView].extensions.EXT_meshopt_compression.filter = 'OCTAHEDRAL'; a.count = n; continue;
    }
    const [data, n] = strided(sem, buf);
    setView(a.bufferView, data, n, STRIDE[sem], 'ATTRIBUTES'); a.count = n;
  }
  newIdx[jp.indices] = Uint16Array.from(ix);
}
// rebuild index views that hold replaced accessors
const idxViews = new Set(Object.keys(newIdx).map((ai) => g.accessors[ai].bufferView));
for (const vi of idxViews) {
  const raw = decodeView(vi);
  const accs = g.accessors.map((a, i) => [a, i]).filter(([a]) => a.bufferView === vi).sort((p, q) => (p[0].byteOffset || 0) - (q[0].byteOffset || 0));
  const parts = []; let off = 0;
  for (const [a, i] of accs) {
    if (a.componentType !== 5123) throw new Error('index type');
    let arr = newIdx[i] || new Uint16Array(raw.buffer.slice((a.byteOffset || 0), (a.byteOffset || 0) + a.count * 2));
    a.byteOffset = off; a.count = arr.length; parts.push(arr); off += arr.length * 2;
  }
  const all = new Uint8Array(off); let o = 0; for (const p of parts) { all.set(new Uint8Array(p.buffer, p.byteOffset, p.byteLength), o); o += p.byteLength; }
  setView(vi, all, off / 2, 2, 'TRIANGLES');
}
// textures
g.images = g.images || []; g.textures = g.textures || []; g.samplers = g.samplers || [];
g.samplers.push({ magFilter: 9729, minFilter: 9987, wrapS: 33071, wrapT: 33071 }); const smp = g.samplers.length - 1;
function addTex(name, uri) { g.images.push({ name, mimeType: 'image/webp', uri }); g.textures.push({ sampler: smp, extensions: { EXT_texture_webp: { source: g.images.length - 1 } } }); return g.textures.length - 1; }
const tB = addTex(droid + 'Paint', `${droid}_basecolor.webp`), tM = addTex(droid + 'PaintMR', `${droid}_mr.webp`);
for (const mt of g.materials) {
  const c = matCfg[mt.name]; if (!c) continue;
  const p = mt.pbrMetallicRoughness = mt.pbrMetallicRoughness || {};
  if (c.textured) { p.baseColorTexture = { index: tB }; p.metallicRoughnessTexture = { index: tM }; p.baseColorFactor = c.factor || [1, 1, 1, 1]; p.metallicFactor = 1; p.roughnessFactor = 1; }
  else { if (c.hex) c.color = [1, 3, 5].map((i) => { const x = parseInt(c.hex.slice(i, i + 2), 16) / 255; return +(x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4).toFixed(4); }).concat([1]); if (c.color) p.baseColorFactor = c.color; if (c.metal !== undefined) p.metallicFactor = c.metal; if (c.rough !== undefined) p.roughnessFactor = c.rough; }
}
// lay out buffers
const chunks = []; let o0 = 0, o1 = 0;
g.bufferViews.forEach((v, i) => {
  const x = v.extensions && v.extensions.EXT_meshopt_compression;
  const b = views[i].comp || views[i].raw;
  const pad = (4 - (o0 % 4)) % 4; if (pad) { chunks.push(Buffer.alloc(pad)); o0 += pad; }
  if (x) { x.byteOffset = o0; x.byteLength = b.length; x.buffer = 0; v.buffer = 1; v.byteOffset = o1; o1 += v.byteLength + ((4 - v.byteLength % 4) % 4); }
  else { v.buffer = 0; v.byteOffset = o0; }
  chunks.push(b); o0 += b.length;
});
const bin = Buffer.concat(chunks);
g.buffers = [{ byteLength: bin.length }, { byteLength: o1, extensions: { EXT_meshopt_compression: { fallback: true } } }];
const out = JSON.stringify({ gltf: g, bin64: bin.toString('base64') });
fs.writeFileSync(outPath, out);
const before = fs.statSync(shipPath).size;
console.log(droid, 'json', before, '->', out.length, `(${((out.length - before) / 1024).toFixed(1)} KB)`);
