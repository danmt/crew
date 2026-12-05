# Helpers for the war-scar loops: texel-space painting (via baked position/normal maps)
# and kit-bash geometry rigidly skinned to one bone.
import bpy, bmesh, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

P = "mixamorig:"

class Ctx:
    def __init__(self, obj, arm, maps, R):
        self.obj, self.arm, self.R = obj, arm, R
        self.P = maps["pos"][..., :3]
        self.N = maps["nrm"][..., :3] * 2 - 1
        self.ao = maps["ao"][..., 0]
        self.pt = maps["point"][..., 0]
        self.cov = maps["cover"][..., 0] > 0.5
        self.parts = []
        self.closeups = []
        self.notes = []
        self._mats = {}
        self.rebuild_bvh()

    # ---------- surface queries
    def rebuild_bvh(self):
        bm = bmesh.new(); bm.from_mesh(self.obj.data)
        self.bvh = BVHTree.FromBMesh(bm); bm.free()

    def hit(self, origin, direction, maxd=5.0):
        loc, nrm, idx, d = self.bvh.ray_cast(Vector(origin), Vector(direction).normalized(), maxd)
        if loc is None:
            raise RuntimeError(f"ray missed: {origin} {direction}")
        return loc, nrm

    def surf_frame(self, hitp, nrm, up=(0, 0, 1), spin=0.0):
        n = Vector(nrm).normalized(); M = self.frame(n, up) @ Matrix.Rotation(spin, 3, "Z")
        return Vector(hitp), M.col[0].copy(), M.col[1].copy(), n

    def weld_ring(self, center, u, v, hu, hv, width=0.006, color=(0.12, 0.10, 0.09), bead=(0.55, 0.45, 0.32)):
        """dashed weld bead around a rectangle on the surface"""
        c = np.array(center); u = np.array(u); v = np.array(v); rel = self.P - c
        a = rel @ u; b = rel @ v; n = np.cross(u, v)
        near = np.abs(rel @ n) < 0.018
        d = np.maximum(np.abs(a) - hu, np.abs(b) - hv)
        band = (d > -0.001) & (d < width) & near & self.cov
        ticks = (np.sin((a + b) * 700) > 0.3)
        self.paint(band, color, 0.9); self.paint(band & ticks, bead, 0.8)

    def stitches(self, pts, length=0.012, every=0.014, width=0.0022, color=(0.62, 0.52, 0.36)):
        """weld stitch ticks crossing a polyline (perpendicular in the surface)"""
        total = np.zeros(self.P.shape[:2], bool)
        for a, b in zip(pts[:-1], pts[1:]):
            a = np.array(a); b = np.array(b); d = b - a; L = np.linalg.norm(d); d = d / L
            k = int(L / every)
            for i in range(1, k + 1):
                m = a + d * (i * every)
                nrm = self.N.reshape(-1, 3)[0] * 0  # placeholder
                # perpendicular in-plane: use cross with local normal estimate (towards viewer -Y fallback)
                perp = np.cross(d, np.array([0, -1, 0])); perp /= (np.linalg.norm(perp) + 1e-9)
                dd, _ = self.seg_dist(m - perp * length / 2, m + perp * length / 2)
                total |= (dd < width) & self.cov
        self.paint(total, color, 0.9)

    def decal(self, img, center, u, v, width, height, depth=0.03, min_facing=0.4):
        """project a binary image onto the surface around center (u right, v up)"""
        c = np.array(center); u = np.array(u); v = np.array(v); n = np.cross(u, v)
        rel = self.P - c; a = rel @ u; b = rel @ v; dz = rel @ n
        H, W = img.shape
        px = ((a / width + 0.5) * W).astype(int); py = ((0.5 - b / height) * H).astype(int)
        inside = (px >= 0) & (px < W) & (py >= 0) & (py < H) & (np.abs(dz) < depth) & ((self.N @ n) > min_facing) & self.cov
        m = np.zeros(self.P.shape[:2], bool)
        m[inside] = img[py[inside], px[inside]] > 0
        return m

    def decal_geo(self, name, img, center, u, v, n, width, height, bone, material, gw=72, lift=0.0015, keep=None):
        """paint layer as geometry: one surface-hugging quad per 'on' cell of img"""
        import bmesh as _bm
        H, W = img.shape
        cw, ch = width / gw, width / gw
        gh = int(round(height / ch))
        bm = _bm.new(); vcache = {}
        c = Vector(center); u = Vector(u); v = Vector(v); n = Vector(n)
        def corner(i, j):
            if (i, j) in vcache: return vcache[(i, j)]
            q = c + u * (-width / 2 + i * cw) + v * (height / 2 - j * ch)
            loc, nr, idx, d = self.bvh.ray_cast(q + n * 0.08, -n, 0.2)
            if loc is None: loc, nr = q, n
            vert = bm.verts.new(loc + nr * lift); vcache[(i, j)] = vert; return vert
        cnt = 0
        for j in range(gh):
            for i in range(gw):
                sx = int((i + 0.5) / gw * W); sy = int((j + 0.5) / gh * H)
                if img[min(sy, H - 1), min(sx, W - 1)] and (keep is None or keep(i, j)):
                    bm.faces.new((corner(i, j + 1), corner(i + 1, j + 1), corner(i + 1, j), corner(i, j))); cnt += 1
        self.part(name, bm, bone, material); return cnt

    def scorch(self, center, r, strength=1.0, seed=4):
        m = self.sphere(center, r, soft=0.9) * np.clip(0.75 + 0.5 * self.noise(35, seed, 2), 0, 1.2)
        self.darken(m * strength, 0.85)
        ring = self.sphere(center, r * 1.35, soft=0.5) * (1 - self.sphere(center, r * 0.9, soft=0.5))
        self.paint(ring * strength, (0.22, 0.13, 0.07), 0.35)   # heat tint
        return m

    # ---------- texel masks (all return float arrays RxR)
    def noise(self, freq=8.0, seed=0, octaves=3, scale=(1, 1, 1)):
        rng = np.random.default_rng(seed); out = np.zeros(self.P.shape[:2], np.float32); amp = 1.0; tot = 0
        Pp = self.P * np.array(scale, np.float32)
        for o in range(octaves):
            for _ in range(6):
                k = rng.normal(size=3); k = k / np.linalg.norm(k) * freq * (2 ** o)
                out += amp * np.sin(Pp @ k + rng.uniform(0, 6.283)) / 6
            tot += amp; amp *= 0.5
        return out / tot * 2.2  # roughly -1..1

    def sphere(self, c, r, soft=0.3):
        d = np.linalg.norm(self.P - np.array(c), axis=-1)
        return np.clip((r - d) / max(r * soft, 1e-4), 0, 1) * self.cov

    def facing(self, direction, lo=0.2, hi=0.6):
        d = np.array(direction) / np.linalg.norm(direction)
        return np.clip(((self.N @ d) - lo) / (hi - lo), 0, 1)

    def seg_dist(self, a, b):
        a = np.array(a); b = np.array(b); ab = b - a
        t = np.clip(((self.P - a) @ ab) / (ab @ ab), 0, 1)
        return np.linalg.norm(self.P - (a + t[..., None] * ab), axis=-1), t

    def polyline_dist(self, pts):
        best = np.full(self.P.shape[:2], 9.0, np.float32)
        for a, b in zip(pts[:-1], pts[1:]):
            d, _ = self.seg_dist(a, b); best = np.minimum(best, d)
        return best

    def box2d(self, center, u, v, half_u, half_v, depth=0.05):
        """mask of texels inside a rectangle on a surface (u, v in-plane axes)"""
        c = np.array(center); u = np.array(u) / np.linalg.norm(u); v = np.array(v) / np.linalg.norm(v)
        n = np.cross(u, v); rel = self.P - c
        return ((np.abs(rel @ u) <= half_u) & (np.abs(rel @ v) <= half_v) & (np.abs(rel @ n) <= depth) & self.cov).astype(np.float32)

    # ---------- painting
    def paint(self, mask, color, amount=1.0):
        m = np.clip(mask * amount, 0, 1)[..., None]
        self.col[:] = self.col * (1 - m) + np.array(color, np.float32) * m

    def darken(self, mask, k):
        m = np.clip(mask, 0, 1)[..., None]
        self.col[:] = self.col * (1 - m * k)

    def trench(self, pts, width, lip_dir=None, depth_col=(0.035, 0.03, 0.03), lip_col=(0.62, 0.6, 0.55), jag=0.0, seed=1):
        d = self.polyline_dist(pts)
        if jag:
            d = d + self.noise(60, seed, 1) * jag * width
        core = np.clip(1 - d / width, 0, 1) * self.cov
        lip = np.clip(1 - np.abs(d - width * 1.25) / (width * 0.45), 0, 1) * self.cov
        if lip_dir is not None:
            lip *= (self.P - np.array(pts[0])) @ np.array(lip_dir) > 0
        self.paint(lip, lip_col, 0.85)
        self.paint(core > 0.15, depth_col, 1.0)
        return core

    # ---------- geometry kit-bash
    def mat(self, name, color, metal=0.6, rough=0.5, emit=None, strength=0.0):
        if name in self._mats: return self._mats[name]
        m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*color, 1)
        b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
        if emit:
            b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = strength
        self._mats[name] = m; return m

    def part(self, name, bm, bone, material):
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for p in me.polygons: p.use_smooth = False
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        me.materials.append(material)
        vg = o.vertex_groups.new(name=P + bone); vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
        o.parent = self.arm
        mod = o.modifiers.new("Armature", "ARMATURE"); mod.object = self.arm
        self.parts.append(o); return o

    @staticmethod
    def frame(normal, up=(0, 0, 1)):
        n = Vector(normal).normalized(); u = Vector(up)
        x = u.cross(n)
        if x.length < 1e-4: x = Vector((1, 0, 0)).cross(n)
        x.normalize(); y = n.cross(x).normalized()
        return Matrix((x, y, n)).transposed()  # columns x,y,n

    def box(self, name, center, normal, w, h, t, bone, material, up=(0, 0, 1), spin=0.0, sink=0.35, taper=1.0):
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x *= w; v.co.y *= h; v.co.z *= t
            if v.co.z > 0 and taper != 1.0: v.co.x *= taper; v.co.y *= taper
        M = self.frame(normal, up) @ Matrix.Rotation(spin, 3, "Z")
        c = Vector(center) + Vector(normal).normalized() * t * (0.5 - sink)
        for v in bm.verts: v.co = M @ v.co + c
        return self.part(name, bm, bone, material)

    def bolt(self, name, center, normal, r, bone, material, h=None, sides=6):
        h = h or r * 0.9
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=sides, radius1=r, radius2=r * 0.8, depth=h)
        M = self.frame(normal)
        c = Vector(center) + Vector(normal).normalized() * h * 0.3
        for v in bm.verts: v.co = M @ v.co + c
        return self.part(name, bm, bone, material)

    def tube(self, name, pts, r, bone, material, sides=6):
        """polyline tube"""
        bm = bmesh.new(); rings = []
        pts = [Vector(p) for p in pts]
        for i, p in enumerate(pts):
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            M = self.frame(d, (0, 0, 1) if abs(d.z) < 0.9 else (1, 0, 0))
            ring = [bm.verts.new(M @ Vector((math.cos(a) * r, math.sin(a) * r, 0)) + p)
                    for a in np.linspace(0, 2 * math.pi, sides, endpoint=False)]
            rings.append(ring)
        for a, b in zip(rings[:-1], rings[1:]):
            for k in range(sides):
                bm.faces.new((a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k]))
        bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
        return self.part(name, bm, bone, material)

    def torus(self, name, center, axis, R, r, bone, material, seg=12, sides=5):
        bm = bmesh.new(); M = self.frame(axis); rings = []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            cdir = Vector((math.cos(a), math.sin(a), 0))
            ring = []
            for k in range(sides):
                b = 2 * math.pi * k / sides
                p = cdir * (R + r * math.cos(b)) + Vector((0, 0, r * math.sin(b)))
                ring.append(bm.verts.new(M @ p + Vector(center)))
            rings.append(ring)
        for i in range(seg):
            a, b = rings[i], rings[(i + 1) % seg]
            for k in range(sides):
                bm.faces.new((a[k], b[k], b[(k + 1) % sides], a[(k + 1) % sides]))
        return self.part(name, bm, bone, material)

    def dent(self, center, radius, depth, direction=None):
        me = self.obj.data; c = Vector(center)
        dvec = Vector(direction).normalized() if direction else None
        moved = 0
        for v in me.vertices:
            d = (v.co - c).length
            if d < radius:
                f = (1 - d / radius) ** 2
                v.co += (dvec if dvec else -v.normal) * depth * f; moved += 1
        me.update(); self.rebuild_bvh(); return moved

    def bite(self, center, radius, bone, material, jag=0.35, seed=3):
        """tear a chunk out of the main mesh: delete faces inside a jagged sphere, cap the
        wound with a concave fan to the bite centre (reads as a torn scoop)."""
        me = self.obj.data
        if material.name not in [m.name for m in me.materials]: me.materials.append(material)
        mi = [m.name for m in me.materials].index(material.name)
        gi = self.obj.vertex_groups[P + bone].index
        bm = bmesh.new(); bm.from_mesh(me)
        dl = bm.verts.layers.deform.verify()
        c = Vector(center); rng = np.random.default_rng(seed)
        dirs = [Vector(d).normalized() for d in rng.normal(size=(9, 3))]
        amps = rng.uniform(-jag, jag, 9)
        def rad(p):
            d = (p - c).normalized() if (p - c).length > 1e-6 else Vector((0, 0, 1))
            return radius * (1 + sum(a * max(0, d.dot(e)) ** 3 for a, e in zip(amps, dirs)))
        kill = [f for f in bm.faces if (f.calc_center_median() - c).length < rad(f.calc_center_median())]
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bnd = [e for e in bm.edges if e.is_boundary and min((v.co - c).length for v in e.verts) < radius * 1.6]
        used = set(); caps = 0
        for e0 in bnd:
            if e0 in used: continue
            loop = []; e = e0; v = e0.verts[0]
            while e is not None and e not in used:
                used.add(e); loop.append(v); v = e.other_vert(v)
                nxt = [x for x in v.link_edges if x.is_boundary and x not in used and x in bnd]
                e = nxt[0] if nxt else None
            if len(loop) < 3: continue
            g = e0.link_faces[0]
            fwd = any(l.vert is loop[0] and l.link_loop_next.vert is loop[1] for l in g.loops)
            if fwd: loop = loop[::-1]
            ctr = sum((x.co for x in loop), Vector()) / len(loop)
            cv = bm.verts.new(ctr.lerp(c, 0.55)); cv[dl][gi] = 1.0
            for i in range(len(loop)):
                a, b = loop[i], loop[(i + 1) % len(loop)]
                try:
                    f = bm.faces.new((a, b, cv)); f.material_index = mi; f.smooth = False; caps += 1
                except ValueError:
                    pass
        bm.to_mesh(me); bm.free(); me.update(); self.rebuild_bvh()
        return len(kill), caps

    def bite_bool(self, center, radius, bone, material, seed=3, rough=0.35, stretch=(1, 1, 1)):
        """boolean a jagged low-poly rock out of ONE rigid part (faces fully on `bone`), so the
        exact solver can't weld seams between parts; wound faces get `material`."""
        src = self.obj; me = src.data
        gi = src.vertex_groups[P + bone].index
        def on_bone(v):
            return any(g.group == gi and g.weight > 0.99 for g in v.groups)
        # split the part out into its own object
        bpy.ops.object.select_all(action="DESELECT")
        bpy.context.view_layer.objects.active = src; src.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="DESELECT")
        bpy.ops.object.mode_set(mode="OBJECT")
        for p in me.polygons:
            p.select = all(on_bone(me.vertices[i]) for i in p.vertices)
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.separate(type="SELECTED")
        bpy.ops.object.mode_set(mode="OBJECT")
        part = [o for o in bpy.context.selected_objects if o is not src][0]
        if material.name not in [m.name for m in part.data.materials]: part.data.materials.append(material)
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=radius)
        rng = np.random.default_rng(seed)
        for v in bm.verts:
            v.co *= 1 + rng.uniform(-rough, rough)
            v.co.x *= stretch[0]; v.co.y *= stretch[1]; v.co.z *= stretch[2]
            v.co += Vector(center)
        cm = bpy.data.meshes.new("cutter"); bm.to_mesh(cm); bm.free(); cm.materials.append(material)
        cut = bpy.data.objects.new("cutter", cm); bpy.context.scene.collection.objects.link(cut)
        for m in list(part.modifiers): part.modifiers.remove(m)
        mod = part.modifiers.new("bite", "BOOLEAN"); mod.operation = "DIFFERENCE"; mod.object = cut
        mod.solver = "EXACT"; mod.material_mode = "TRANSFER"
        bpy.context.view_layer.objects.active = part
        nv0 = len(part.data.vertices)
        bpy.ops.object.modifier_apply(modifier="bite")
        bpy.data.objects.remove(cut); bpy.data.meshes.remove(cm)
        part.vertex_groups.clear(); g = part.vertex_groups.new(name=P + bone)
        g.add(list(range(len(part.data.vertices))), 1.0, "REPLACE")
        for p in part.data.polygons: p.use_smooth = False
        nv1 = len(part.data.vertices)
        # join back into the main mesh
        bpy.ops.object.select_all(action="DESELECT")
        part.select_set(True); src.select_set(True); bpy.context.view_layer.objects.active = src
        bpy.ops.object.join()
        self.obj = src; self.rebuild_bvh()
        return nv1 - nv0, nv1

    def join_parts(self):
        if not self.parts: return
        for o in bpy.context.scene.objects: o.select_set(False)
        for o in self.parts: o.select_set(True)
        self.obj.select_set(True); bpy.context.view_layer.objects.active = self.obj
        bpy.ops.object.join(); self.parts = []
