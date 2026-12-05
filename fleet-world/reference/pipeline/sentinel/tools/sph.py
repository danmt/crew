import bmesh
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=5, radius=1)
zs = sorted(bm.verts, key=lambda v: v.co.z); print("SPH", tuple(round(c,3) for c in zs[0].co), tuple(round(c,3) for c in zs[-1].co), len(bm.verts))
