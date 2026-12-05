// node verify.mjs orig.json new.json : per primitive, compare the multiset of triangles (decoded attribute tuples),
// node names, animation sampler data and skin IBMs.
import fs from 'fs'; import path from 'path'; import { createRequire } from 'module';
const require = createRequire(path.resolve('/home/claude/droids/nodetest/package.json'));
const { NodeIO } = await import(require.resolve('@gltf-transform/core'));
const { ALL_EXTENSIONS } = await import(require.resolve('@gltf-transform/extensions'));
const { MeshoptDecoder } = await import(require.resolve('meshoptimizer'));
await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder });
const PNG1 = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==';
async function load(p) { const o = JSON.parse(fs.readFileSync(p, 'utf8')); const j = o.gltf; for (const im of j.images || []) im.uri = PNG1; const bin = Buffer.from(o.bin64, 'base64');
  const js = Buffer.from(JSON.stringify(j)); const jl = js.length + ((4 - js.length % 4) % 4); const bl = bin.length + ((4 - bin.length % 4) % 4);
  const out = Buffer.alloc(28 + jl + bl, 0); out.writeUInt32LE(0x46546C67, 0); out.writeUInt32LE(2, 4); out.writeUInt32LE(out.length, 8); out.writeUInt32LE(jl, 12); out.writeUInt32LE(0x4E4F534A, 16); js.copy(out, 20); out.fill(0x20, 20 + js.length, 20 + jl); out.writeUInt32LE(bl, 20 + jl); out.writeUInt32LE(0x004E4942, 24 + jl); bin.copy(out, 28 + jl);
  return io.readBinary(out); }
const [a, b] = [await load(process.argv[2]), await load(process.argv[3])];
let bad = 0;
const pa = a.getRoot().listMeshes().flatMap((m) => m.listPrimitives()), pb = b.getRoot().listMeshes().flatMap((m) => m.listPrimitives());
pa.forEach((p, i) => { const q = pb[i]; const sig = (pr) => { const ix = pr.getIndices().getArray(), at = (process.env.ATTRS||'POSITION,NORMAL,JOINTS_0,WEIGHTS_0').split(',').map((s) => pr.getAttribute(s)).filter(Boolean); const t = [];
    for (let k = 0; k < ix.length; k += 3) { const v = [0, 1, 2].map((c) => at.map((x) => Array.from(x.getElement(ix[k + c], [])).map((z) => z.toFixed(+(process.env.DIG||3))).join(',')).join('|')); if (v[0] === v[1] || v[1] === v[2] || v[0] === v[2]) continue; const r = v.indexOf([...v].sort()[0]); t.push([v[r], v[(r + 1) % 3], v[(r + 2) % 3]].join('#')); } return t.sort().join('\n'); };
  const same = sig(p) === sig(q); if (!same) { bad++; console.log('prim', i, p.getMaterial().getName(), 'DIFFERS'); } });
const an = (d) => d.getRoot().listAnimations().map((x) => x.getName() + ':' + x.listSamplers().map((s) => s.getInput().getArray().join() + s.getOutput().getArray().join()).join('')).join('\n');
const nn = (d) => d.getRoot().listNodes().map((n) => n.getName() + n.getTranslation() + n.getRotation() + n.getScale()).join();
const ib = (d) => d.getRoot().listSkins().map((s) => s.getInverseBindMatrices().getArray().join()).join();
console.log(path.basename(process.argv[3]), 'prims', pa.length, pb.length, 'triangle sets differ:', bad, 'anims same:', an(a) === an(b), 'nodes same:', nn(a) === nn(b), 'skins same:', ib(a) === ib(b), 'clips', a.getRoot().listAnimations().map((x) => x.getName()).join('/'));
