import os, sys
sys.argv = sys.argv[:sys.argv.index("--") + 1] + ["/tmp/sent_lenstest.blend"]
exec(open("/home/claude/droids/sentinel/build/lib.py").read())
mat("SentinelEye", (1, 0, 0))
def lens_bm(r, us, vs, sc, u0):
    b2 = bm_sphere((0, 0, 0), r, us, vs, sc); uvl = b2.loops.layers.uv.new("UVMap")
    for f in b2.faces:
        for l in f.loops:
            co = l.vert.co; l[uvl].uv = (u0 + 0.235 * co.x / r, 0.5 + 0.47 * co.y / r)
    return b2
b = lens_bm(0.1, 20, 12, (1, 1, 0.62), 0.75)
o = part("x", b, "SentinelEye", "MainEye", 0.0)
me = o.data; uv = me.uv_layers[0].data
for p in me.polygons:
    for li in p.loop_indices:
        v = me.vertices[me.loops[li].vertex_index].co
        if v.z > 0.0619: print("LT", tuple(round(c, 3) for c in v), tuple(round(c, 3) for c in uv[li].uv))
