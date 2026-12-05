// node dump.mjs ship.json outdir mat1,mat2,...
// Writes, for each primitive of the skinned mesh whose material is listed: raw decoded attribute arrays
// (POSITION/NORMAL/JOINTS_0/WEIGHTS_0 exactly as stored, quantized), indices (uint32) and meta.json with
// componentTypes, the bind matrix (dequantization -> metres, joint0 world * IBM0) and per-vertex skin data.
import fs from 'fs';
import path from 'path';
import { createRequire } from 'module';
const require = createRequire(path.resolve('/home/claude/droids/nodetest/package.json'));
const { NodeIO } = await import(require.resolve('@gltf-transform/core'));
const { ALL_EXTENSIONS } = await import(require.resolve('@gltf-transform/extensions'));
const { MeshoptDecoder } = await import(require.resolve('meshoptimizer'));
const [, , shipPath, outDir, matList] = process.argv;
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
for (const im of rj.images || []) if (im.uri && !im.uri.startsWith('data:')) im.uri = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==';
const doc = await io.readBinary(glbOf(rj, bin0));
const mats = matList.split(',');
fs.mkdirSync(outDir, { recursive: true });
const root = doc.getRoot();
const meshNode = root.listNodes().find((n) => n.getMesh() && n.getSkin());
const skin = meshNode.getSkin(), joints = skin.listJoints(), ibm = skin.getInverseBindMatrices().getArray();
// bind (rest) transforms: world(joint j) * IBM_j, column-major
function mul(a, b) { const o = new Array(16).fill(0); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; }
const bind = joints.map((j, i) => mul(j.getWorldMatrix(), Array.from(ibm.slice(i * 16, i * 16 + 16))));
const meta = { prims: [], bind0: bind[0], jointNames: joints.map((j) => j.getName()) };
const jsonMesh = ship.gltf.nodes.findIndex((n) => n.skin !== undefined && n.mesh !== undefined);
const mi = ship.gltf.nodes[jsonMesh].mesh;
meshNode.getMesh().listPrimitives().forEach((p, pi) => {
  const mname = p.getMaterial() && p.getMaterial().getName();
  if (!mats.includes(mname)) return;
  const jp = ship.gltf.meshes[mi].primitives[pi];
  if (ship.gltf.materials[jp.material].name !== mname) throw new Error('prim order mismatch');
  const e = { pi, material: mname, attrs: {}, jsonAttrs: jp.attributes, jsonIndices: jp.indices };
  for (const sem of ['POSITION', 'NORMAL', 'JOINTS_0', 'WEIGHTS_0']) {
    const a = p.getAttribute(sem); const arr = a.getArray();
    fs.writeFileSync(path.join(outDir, `p${pi}_${sem}.bin`), Buffer.from(arr.buffer, arr.byteOffset, arr.byteLength));
    e.attrs[sem] = { componentType: a.getComponentType(), normalized: a.getNormalized(), elem: a.getElementSize(), count: a.getCount() };
  }
  const idx = Uint32Array.from(p.getIndices().getArray());
  fs.writeFileSync(path.join(outDir, `p${pi}_indices.bin`), Buffer.from(idx.buffer));
  meta.prims.push(e);
});
fs.writeFileSync(path.join(outDir, 'meta.json'), JSON.stringify(meta, null, 1));
console.log(shipPath, meta.prims.map((e) => `${e.material}:${e.attrs.POSITION.count}v/${fs.statSync(path.join(outDir, `p${e.pi}_indices.bin`)).size / 12}t`).join(' '));
