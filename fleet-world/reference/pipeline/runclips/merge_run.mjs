// node merge_run.mjs shipped.json exported.glb out.json [CheckClip]
// Appends the "Run" animation from exported.glb (Blender export of the same rig) to a shipped {gltf, bin64} bundle.
// Everything already in the bundle is kept as is: the JSON is only extended (new bufferView/accessors/animation) and
// buffer 0 only grows at its end, so the mesh, skin, materials, textures and every other clip stay byte-identical.
// Checks: node rest TRS must match by name; if CheckClip is given, that clip in the export must match the shipped one.
// Run is written with times starting at 0 (seamless loop), rotations as normalized int16, constant channels as 1 key.
import fs from 'fs';
import path from 'path';
import { createRequire } from 'module';
const require = createRequire(path.resolve('/home/claude/droids/nodetest/package.json'));
const { NodeIO } = await import(require.resolve('@gltf-transform/core'));
const { ALL_EXTENSIONS } = await import(require.resolve('@gltf-transform/extensions'));
const { MeshoptDecoder } = await import(require.resolve('meshoptimizer'));

const [, , shipPath, expPath, outPath, checkClip] = process.argv;
await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder });

const ship = JSON.parse(fs.readFileSync(shipPath, 'utf8'));
const bin0 = Buffer.from(ship.bin64, 'base64');
function glbOf(json, bin) {
  const js = Buffer.from(JSON.stringify(json)); const jl = js.length + ((4 - js.length % 4) % 4); const bl = bin.length + ((4 - bin.length % 4) % 4);
  const out = Buffer.alloc(28 + jl + bl, 0); out.writeUInt32LE(0x46546C67, 0); out.writeUInt32LE(2, 4); out.writeUInt32LE(out.length, 8);
  out.writeUInt32LE(jl, 12); out.writeUInt32LE(0x4E4F534A, 16); js.copy(out, 20); out.fill(0x20, 20 + js.length, 20 + jl);
  out.writeUInt32LE(bl, 20 + jl); out.writeUInt32LE(0x004E4942, 24 + jl); bin.copy(out, 28 + jl); return out;
}
const rj = JSON.parse(JSON.stringify(ship.gltf));
for (const im of rj.images || []) if (im.uri && !im.uri.startsWith('data:')) im.uri = 'data:image/webp;base64,' + fs.readFileSync(path.join(path.dirname(shipPath), im.uri)).toString('base64');
const shipDoc = await io.readBinary(glbOf(rj, bin0));
const expDoc = await io.read(expPath);

const byName = (doc) => Object.fromEntries(doc.getRoot().listNodes().map((n) => [n.getName(), n]));
const SN = byName(shipDoc), EN = byName(expDoc);
let restErr = 0;
for (const [name, n] of Object.entries(SN)) {
  const e = EN[name]; if (!e) { if (n.getSkin && n.getMesh()) continue; console.log('MISSING in export', name); continue; }
  for (const k of ['getTranslation', 'getRotation', 'getScale']) {
    const a = n[k](), b = e[k](); let d = 0; for (let i = 0; i < a.length; i++) d = Math.max(d, Math.abs(a[i] - b[i]));
    if (k === 'getRotation') { let d2 = 0; for (let i = 0; i < 4; i++) d2 = Math.max(d2, Math.abs(a[i] + b[i])); d = Math.min(d, d2); }
    restErr = Math.max(restErr, d);
  }
}
console.log('REST max |diff| over nodes', restErr.toExponential(2));
if (restErr > 1e-4) throw new Error('rest pose of the export does not match the shipped nodes');

function sample(ch, t) {
  const s = ch.getSampler(), ti = s.getInput().getArray(), o = s.getOutput(), n = o.getElementSize(), arr = o.getArray();
  const norm = o.getNormalized(); const sc = norm ? (arr instanceof Int16Array ? 1 / 32767 : arr instanceof Int8Array ? 1 / 127 : arr instanceof Uint16Array ? 1 / 65535 : 1 / 255) : 1;
  const get = (i) => Array.from(arr.slice(i * n, i * n + n), (v) => (norm ? Math.max(v * sc, -1) : v));
  if (t <= ti[0]) return get(0); if (t >= ti[ti.length - 1]) return get(ti.length - 1);
  let i = 0; while (ti[i + 1] < t) i++;
  if (s.getInterpolation() === 'STEP') return get(i);
  const u = (t - ti[i]) / (ti[i + 1] - ti[i]), a = get(i), b = get(i + 1);
  if (n === 4 && a.reduce((x, v, j) => x + v * b[j], 0) < 0) for (let j = 0; j < 4; j++) b[j] = -b[j];
  const r = a.map((v, j) => v + (b[j] - v) * u);
  if (n === 4) { const l = Math.hypot(...r); return r.map((v) => v / l); }
  return r;
}
const anim = (doc, nm) => doc.getRoot().listAnimations().find((a) => a.getName() === nm);
if (checkClip) {
  const A = anim(shipDoc, checkClip), B = anim(expDoc, checkClip);
  let worst = 0, where = '';
  for (const cb of B.listChannels()) {
    const tn = cb.getTargetNode().getName(), p = cb.getTargetPath();
    const ca = A.listChannels().find((c) => c.getTargetNode().getName() === tn && c.getTargetPath() === p);
    const ti = cb.getSampler().getInput().getArray();
    for (const t of ti) {
      const va = ca ? sample(ca, t) : (p === 'rotation' ? SN[tn].getRotation() : p === 'translation' ? SN[tn].getTranslation() : SN[tn].getScale());
      const vb = sample(cb, t); let d = 0;
      if (p === 'rotation') { const dot = Math.abs(va.reduce((x, v, j) => x + v * vb[j], 0)); d = 2 * Math.acos(Math.min(1, dot)) * 180 / Math.PI; }
      else d = Math.max(...va.map((v, j) => Math.abs(v - vb[j]))) * (p === 'translation' ? 1000 : 1);
      if (d > worst) { worst = d; where = `${tn}.${p}@${t.toFixed(3)}`; }
    }
  }
  console.log(`CHECK ${checkClip}: export vs shipped max diff ${worst.toFixed(3)} (deg for rotation, mm for translation) at ${where}`);
}

// ---------- extract Run from the export
const R = anim(expDoc, 'Run'); if (!R) throw new Error('no Run in export');
const nodeIdx = Object.fromEntries(ship.gltf.nodes.map((n, i) => [n.name, i]));
let t0 = Infinity, t1 = -Infinity;
for (const c of R.listChannels()) { const ti = c.getSampler().getInput().getArray(); t0 = Math.min(t0, ti[0]); t1 = Math.max(t1, ti[ti.length - 1]); }
const nK = Math.round((t1 - t0) * 30) + 1;
const times = Float32Array.from({ length: nK }, (_, i) => i / 30);
const chans = [];
for (const c of R.listChannels()) {
  const tn = c.getTargetNode().getName(), p = c.getTargetPath();
  if (!(tn in nodeIdx)) throw new Error('Run targets unknown node ' + tn);
  const vals = []; for (let i = 0; i < nK; i++) vals.push(sample(c, t0 + i / 30));
  if (p === 'rotation') for (let i = 1; i < nK; i++) if (vals[i].reduce((x, v, j) => x + v * vals[i - 1][j], 0) < 0) vals[i] = vals[i].map((v) => -v);
  const konst = vals.every((v) => v.every((x, j) => Math.abs(x - vals[0][j]) < 2e-6));
  if (konst) {           // a constant channel equal to the rest value is dropped: three.js restores the bind value itself
    const rest = p === 'rotation' ? SN[tn].getRotation() : p === 'translation' ? SN[tn].getTranslation() : SN[tn].getScale();
    let d = Math.max(...rest.map((x, j) => Math.abs(x - vals[0][j])));
    if (p === 'rotation') d = Math.min(d, Math.max(...rest.map((x, j) => Math.abs(x + vals[0][j]))));
    if (d < 1e-5) continue;
  }
  chans.push({ node: nodeIdx[tn], path: p, vals: konst ? [vals[0]] : vals });
}
const order = { translation: 0, rotation: 1, scale: 2 };
chans.sort((a, b) => (a.node - b.node) || (order[a.path] - order[b.path]));

// ---------- append binary data to buffer 0
const g = ship.gltf; const parts = []; let off = 0;
const push = (buf) => { const pad = (4 - (off % 4)) % 4; if (pad) { parts.push(Buffer.alloc(pad)); off += pad; } const o = off; parts.push(buf); off += buf.length; return o; };
const base = bin0.length + ((4 - bin0.length % 4) % 4);
const bvIndex = g.bufferViews.length; const accs = [];
const addAcc = (buf, acc) => { acc.byteOffset = push(buf); acc.bufferView = bvIndex; accs.push(acc); return g.accessors.length + accs.length - 1; };
const tFull = addAcc(Buffer.from(times.buffer), { componentType: 5126, count: nK, type: 'SCALAR', min: [0], max: [times[nK - 1]] });
const tOne = addAcc(Buffer.from(new Float32Array([0]).buffer), { componentType: 5126, count: 1, type: 'SCALAR', min: [0], max: [0] });
const samplers = [], channels = [];
for (const c of chans) {
  let out;
  if (c.path === 'rotation') {
    const a = new Int16Array(c.vals.length * 4); c.vals.forEach((v, i) => v.forEach((x, j) => { a[i * 4 + j] = Math.round(Math.max(-1, Math.min(1, x)) * 32767); }));
    out = addAcc(Buffer.from(a.buffer), { componentType: 5122, normalized: true, count: c.vals.length, type: 'VEC4' });
  } else {
    const a = new Float32Array(c.vals.flat());
    out = addAcc(Buffer.from(a.buffer), { componentType: 5126, count: c.vals.length, type: 'VEC3' });
  }
  samplers.push({ input: c.vals.length === 1 ? tOne : tFull, output: out, interpolation: 'LINEAR' });
  channels.push({ sampler: samplers.length - 1, target: { node: c.node, path: c.path } });
}
const add = Buffer.concat(parts);
const padBase = Buffer.alloc(base - bin0.length);
const newBin = Buffer.concat([bin0, padBase, add]);
g.bufferViews.push({ buffer: 0, byteOffset: base, byteLength: add.length });
g.accessors.push(...accs);
g.buffers[0].byteLength = newBin.length;
g.animations.push({ name: 'Run', channels, samplers });
const outObj = { gltf: g, bin64: newBin.toString('base64') };
fs.writeFileSync(outPath, JSON.stringify(outObj));
const before = fs.statSync(shipPath).size, after = fs.statSync(outPath).size;
const animated = chans.filter((c) => c.vals.length > 1).length;
console.log(`MERGED Run: ${nK} keys (${(times[nK - 1]).toFixed(4)} s), ${chans.length} channels (${animated} animated), +${add.length} B binary; json ${before} -> ${after} (+${after - before} B)`);
