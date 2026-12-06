// demesh.cjs <in.glb> <out.glb>: decode EXT_meshopt_compression buffer views into plain bytes, so the page needs no
// WASM decoder (the world page's CSP has no 'wasm-unsafe-eval'). Needs the meshoptimizer npm package (0.18):
//   npm i --no-save meshoptimizer@0.18 && for f in fleet-floor/assets/*.glb; do node fleet-floor/dev/world/demesh.cjs $f $f; done
// Run after vendor-assets.py. Deterministic: the same input gives the same bytes.
const fs = require('fs'); const { MeshoptDecoder } = require('meshoptimizer');
(async () => {
  await MeshoptDecoder.ready;
  const [inp, out] = process.argv.slice(2); const b = fs.readFileSync(inp);
  const jl = b.readUInt32LE(12); const g = JSON.parse(b.slice(20, 20 + jl).toString());
  let bin = Buffer.alloc(0); const o2 = 20 + jl; if (o2 < b.length) { const bl = b.readUInt32LE(o2); bin = b.slice(o2 + 8, o2 + 8 + bl); }
  const parts = []; let off = 0; const pad = n => (4 - n % 4) % 4;
  const fallback = new Set();
  g.bufferViews.forEach((bv, i) => { const e = bv.extensions && bv.extensions.EXT_meshopt_compression; if (e) fallback.add(bv.buffer); });
  g.bufferViews.forEach((bv) => {
    const e = bv.extensions && bv.extensions.EXT_meshopt_compression; let data;
    if (e) { const src = bin.slice(e.byteOffset || 0, (e.byteOffset || 0) + e.byteLength); const dst = new Uint8Array(e.count * e.byteStride);
      MeshoptDecoder.decodeGltfBuffer(dst, e.count, e.byteStride, new Uint8Array(src), e.mode, e.filter || 'NONE'); data = Buffer.from(dst);
      delete bv.extensions.EXT_meshopt_compression; if (!Object.keys(bv.extensions).length) delete bv.extensions; bv.byteStride = e.mode === 'ATTRIBUTES' ? e.byteStride : bv.byteStride; if (e.mode !== 'ATTRIBUTES') delete bv.byteStride; }
    else if (bv.buffer === 0 && !fallback.has(0)) data = bin.slice(bv.byteOffset || 0, (bv.byteOffset || 0) + bv.byteLength);
    else data = bin.slice(bv.byteOffset || 0, (bv.byteOffset || 0) + bv.byteLength);
    bv.buffer = 0; bv.byteOffset = off; bv.byteLength = data.length; parts.push(data); off += data.length; const p = pad(off); if (p) { parts.push(Buffer.alloc(p)); off += p; }
  });
  g.buffers = [{ byteLength: off }];
  ['extensionsUsed', 'extensionsRequired'].forEach(k => { if (g[k]) { g[k] = g[k].filter(x => x !== 'EXT_meshopt_compression'); if (!g[k].length) delete g[k]; } });
  let js = Buffer.from(JSON.stringify(g)); js = Buffer.concat([js, Buffer.alloc(pad(js.length), 0x20)]);
  const nb = Buffer.concat(parts);
  const h = Buffer.alloc(12); h.write('glTF', 0); h.writeUInt32LE(2, 4); h.writeUInt32LE(12 + 8 + js.length + 8 + nb.length, 8);
  const c1 = Buffer.alloc(8); c1.writeUInt32LE(js.length, 0); c1.write('JSON', 4); const c2 = Buffer.alloc(8); c2.writeUInt32LE(nb.length, 0); c2.writeUInt32LE(0x004E4942, 4);
  fs.writeFileSync(out, Buffer.concat([h, c1, js, c2, nb]));
})();
