# loop 11 edits: keeled face, scalp-rooted ribbed dreads, smaller pauldrons, triangle diet
p = 'gbuild.py'; s = open(p).read()
def R(a, b, cnt=1):
    global s
    assert s.count(a) == cnt, (s.count(a), a[:80]); s = s.replace(a, b)

# ---------------- FACE: keeled muzzle instead of a flat plate
R('# ================================================================= HEAD (machined mask)\n',
'''# ================================================================= HEAD (machined mask)
def _sm(t): t = min(max(t, 0.0), 1.0); return t * t * (3 - 2 * t)
def face_dy(x, z):
    """forward push of the face surface: a centre keel plus a projecting muzzle low on the face."""
    keel = 0.03 * (1 - min(abs(x) / 0.115, 1.0))
    muz = 0.026 * _sm((1.635 - z) / 0.085) * (1 - min(abs(x) / 0.072, 1.0)) ** 0.8
    brow = 0.008 * _sm((z - 1.66) / 0.03) * (1 - min(abs(x) / 0.115, 1.0))
    return -(keel + muz + brow)
def FACE(bm):
    for co, no in (((0, 0, 0), (1, 0, 0)), ((0.04, 0, 0), (1, 0, 0)), ((-0.04, 0, 0), (1, 0, 0)), ((0.075, 0, 0), (1, 0, 0)), ((-0.075, 0, 0), (1, 0, 0)),
                   ((0, 0, 1.56), (0, 0, 1)), ((0, 0, 1.6), (0, 0, 1)), ((0, 0, 1.645), (0, 0, 1)), ((0, 0, 1.69), (0, 0, 1))):
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no)
    for v in bm.verts:
        w = _sm((-0.03 - v.co.y) / 0.06)
        v.co.y += w * face_dy(v.co.x, v.co.z)
    return bm
''')
R('mask = part("mask", bm_prism(F_FRONT, mask_p, [(x * 0.86, z) for x, z in mask_p], -0.128, -0.03, 0.014), "Body", "Head", 0.004, 1)',
  'mask = part("mask", FACE(bm_prism(F_FRONT, mask_p, [(x * 0.86, z) for x, z in mask_p], -0.128, -0.03, 0.014)), "Body", "Head", 0.004, 1)')
R('part(f"cheek_{sx}", bm_prism(F_FRONT, ck, ck, -0.134, -0.07, 0.004), "BodyLight", "Head", 0.003, 1)',
  'part(f"cheek_{sx}", FACE(bm_prism(F_FRONT, ck, ck, -0.136, -0.07, 0.004)), "BodyLight", "Head", 0.003, 1)')
R('part("jaw", bm_prism(F_FRONT, rect(-0.036, 0.036, 1.488, 1.52), rect(-0.03, 0.03, 1.488, 1.516), -0.118, -0.03, 0.006), "Dark", "Head", 0.003, 1)',
  'part("jaw", FACE(bm_prism(F_FRONT, rect(-0.04, 0.04, 1.484, 1.522), rect(-0.03, 0.03, 1.484, 1.516), -0.124, -0.03, 0.006)), "Dark", "Head", 0.003, 1)')
R('part("nose_ridge", bm_prism(F_FRONT, nose, nose, -0.142, -0.11, 0.004), "BodyLight", "Head", 0.003, 1)',
  'part("nose_ridge", FACE(bm_prism(F_FRONT, nose, nose, -0.138, -0.11, 0.004)), "BodyLight", "Head", 0.003, 1)')
R('cut(mask, bm_prism(F_FRONT, EYE, EYE, -0.17, -0.114), "Dark")\ncut(mask, bm_prism(F_FRONT, [(-x, z) for x, z in EYE], [(-x, z) for x, z in EYE], -0.17, -0.114), "Dark")',
  'cut(mask, FACE(bm_prism(F_FRONT, EYE, EYE, -0.26, -0.124)), "Dark")\ncut(mask, FACE(bm_prism(F_FRONT, [(-x, z) for x, z in EYE], [(-x, z) for x, z in EYE], -0.26, -0.124)), "Dark")')
R('''    glow_strip(f"eye_{sx}", (e[0][0], -0.1165, e[0][1] + ins), (e[1][0], -0.1165, e[1][1] + ins),
               (e[2][0], -0.1165, e[2][1] - ins), (e[3][0], -0.1165, e[3][1] - ins), "Head", 4, (0.0, 0.5) if sx > 0 else (0.5, -0.5))''',
'''    ey = lambda x, z: -0.1255 + face_dy(x, z)
    glow_strip(f"eye_{sx}", (e[0][0], ey(e[0][0], e[0][1]), e[0][1] + ins), (e[1][0], ey(e[1][0], e[1][1]), e[1][1] + ins),
               (e[2][0], ey(e[2][0], e[2][1]), e[2][1] - ins), (e[3][0], ey(e[3][0], e[3][1]), e[3][1] - ins), "Head", 4, (0.0, 0.5) if sx > 0 else (0.5, -0.5))''')
R('part("brow_L", bm_prism(F_FRONT, brow, brow, -0.142, -0.08, 0.005), "Body", "Head", 0.004, 1)',
  'part("brow_L", FACE(bm_prism(F_FRONT, brow, brow, -0.14, -0.08, 0.005)), "Body", "Head", 0.004, 1)')
R('''    z = 1.522 + k * 0.018; hw = 0.042 - 0.004 * (3 - k)
    cut(mask, bm_prism(F_FRONT, rect(-hw, hw, z, z + 0.008), rect(-hw, hw, z, z + 0.008), -0.17, -0.11), "Dark")''',
'''    z = 1.52 + k * 0.018; hw = 0.046 - 0.005 * (3 - k)
    cut(mask, FACE(bm_prism(F_FRONT, rect(-hw, hw, z, z + 0.0085), rect(-hw, hw, z, z + 0.0085), -0.26, -0.118)), "Dark")''')
R('''    pts, d0, d1 = slab((0.012 - o_, 1.742), (-0.07 - o_, 1.565), 0.0055, -0.2, -0.117)
    cut(mask, bm_prism(F_FRONT, pts, pts, d0, d1), "Torn")''',
'''    pts, d0, d1 = slab((0.012 - o_, 1.742), (-0.07 - o_, 1.565), 0.0055, -0.26, -0.124)
    cut(mask, FACE(bm_prism(F_FRONT, pts, pts, d0, d1)), "Torn")''')
i = s.index('# crown band + spikes'); j = s.index('part("comm_box"')
s = s[:i] + s[j:]

# ---------------- MANE: rooted across the whole scalp, thick ribbed cables
R('def tube_bm(pts, r0, r1, sides=6, n=4):', 'def tube_bm(pts, r0, r1, sides=6, n=4, rib=0.0):')
R('f = i / (len(c) - 1); r = r0 + (r1 - r0) * f',
  'f = i / (len(c) - 1); r = (r0 + (r1 - r0) * f) * ((1 - rib) if (rib and i % 3 == 2 and 0 < i < len(c) - 2) else 1)')
R('''def cable(name, pts, r, bone="Head", blend=True, res=3, r1=None):
    o = part(name, tube_bm(pts, r, r1 if r1 else r * 0.8, 6, res), "Cable", bone, 0.0)''',
'''def cable(name, pts, r, bone="Head", blend=True, res=3, r1=None, sides=5, rib=0.0):
    o = part(name, tube_bm(pts, r, r1 if r1 else r * 0.8, sides, res, rib), "Cable", bone, 0.0)''')
i = s.index('rng = np.random.default_rng(7)'); j = s.index('# ================================================================= NECK, TRAPS')
s = s[:i] + '''rng = np.random.default_rng(7)
MANE = []
V3 = Vector
# roots in three rows across the scalp (cranium top z ~1.742): front row rides highest, back row lies closest
ROWS = [  # (y, x list, lift, fall y, tag)
    (-0.045, (-0.05, 0.0, 0.05), 0.062, 0.29, "f"),
    (0.015, (-0.074, -0.026, 0.026, 0.074), 0.048, 0.272, "m"),
    (0.07, (-0.07, -0.024, 0.024, 0.07), 0.034, 0.25, "b"),
]
for ry, xs, lift, fy, tag in ROWS:
    for k, x in enumerate(xs):
        sgn = 1 if x > 0 else (-1 if x < 0 else 0)
        side = abs(x) > 0.06                       # outer roots fall behind the pauldrons
        jit = rng.uniform(-0.01, 0.01)
        r0 = V3((x, ry, 1.728))
        top = V3((x * 1.12, ry + 0.035, 1.742 + lift))
        over = V3((x * 1.45 + sgn * (0.036 if side else 0.0), 0.15 + 0.02 * (tag == "f"), 1.735 + lift * 0.6))
        if side:
            pts = [r0, top, over, V3((sgn * 0.2, 0.19, 1.56)), V3((sgn * 0.205, 0.225, 1.4)), V3((sgn * (0.195 + jit), 0.235, 1.24 + jit))]
        else:
            pts = [r0, top, over, V3((x * 1.7, fy - 0.03, 1.57)), V3((x * 1.8 + jit, fy, 1.4)), V3((x * 1.9 + jit, fy - 0.006, 1.2 + 0.05 * (tag == "b") + jit * 2))]
        MANE.append((f"dread_{tag}{k}", pts))
# one forelock per side: from the front corner of the scalp, over the temple and down onto the pec
MANE.append(("dread_fl_L", [V3((0.068, -0.05, 1.725)), V3((0.09, -0.06, 1.77)), V3((0.15, -0.07, 1.7)), V3((0.172, -0.13, 1.55)), V3((0.16, -0.224, 1.43)), V3((0.155, -0.236, 1.32))]))
for nm, p in MANE:
    cable(nm, p, 0.0175, r1=0.0115, rib=0.22)
    d = (p[-1] - p[-2]).normalized()               # dark steel tip cap; the forelocks end lit
    cone("tip_" + nm, p[-1] - d * 0.012, p[-1] + d * 0.03, 0.0125, "Claw", "Spine2", 5)
    if nm.startswith("dread_fl"): glow_ball("dread_fl_lit_L", p[-1] + d * 0.034, 0.0075, "Spine2")

''' + s[j:]

# ---------------- shoulders: shrink the pauldron group toward the shoulder (in finish, cuts included)
R('''total_parts = len(PARTS)
def smooth01(t):''', '''total_parts = len(PARTS)
def _paul_M(sx):
    pv = Vector((0.2 * sx, 0.0, 1.43))
    return Matrix.Translation(pv) @ Matrix.Diagonal((0.82, 0.88, 0.82, 1.0)) @ Matrix.Translation(-pv)
for o in PARTS:
    if o.name.startswith(("pauldron", "paul_bolt", "streak_")):
        sx = 1 if o.name.endswith("_L") else -1
        Ms = _paul_M(sx); o.data.transform(Ms)
        for cbm, cm in CUTS.get(o.name, []): bmesh.ops.transform(cbm, matrix=Ms, verts=cbm.verts)
def smooth01(t):''')

# ---------------- triangle diet
for a, b in [('bm_sphere((0.125 * sx, -0.03, 0.845), 0.066, 14, 9)', 'bm_sphere((0.125 * sx, -0.03, 0.845), 0.066, 10, 6)'),
             ('bm_sphere((0.1 * sx, -0.105, 0.905), 0.034, 12, 8)', 'bm_sphere((0.1 * sx, -0.105, 0.905), 0.034, 8, 5)'),
             ('bm_sphere((0.12, -0.06, 0.14), 0.045, 12, 8)', 'bm_sphere((0.12, -0.06, 0.14), 0.045, 10, 6)'),
             ('bm_sphere(J["LeftArm"][0], 0.06, 12, 8)', 'bm_sphere(J["LeftArm"][0], 0.055, 10, 6)'),
             ('bm_sphere(J["LeftForeArm"][0], 0.05, 12, 8)', 'bm_sphere(J["LeftForeArm"][0], 0.05, 10, 6)'),
             ('0.05, 10, 6, scale=(1.0, 0.55, 1.0))', '0.05, 8, 5, scale=(1.0, 0.55, 1.0))'),
             ('bm_sphere(J["LeftHand"][0], 0.036, 10, 7)', 'bm_sphere(J["LeftHand"][0], 0.036, 8, 5)'),
             ('0.0122, 8, 6), "Dark", "LeftHandMiddle1"', '0.0122, 6, 4), "Dark", "LeftHandMiddle1"'),
             ('0.008, -0.168, -0.152, 6), "Bolt", "LeftShoulder", 0.0015, 1)', '0.008, -0.168, -0.152, 6), "Bolt", "LeftShoulder", 0.0, 1)'),
             ('0.0065, -0.22, -0.2, 6), "Bolt", "Spine2", 0.0015, 1)', '0.0065, -0.22, -0.2, 6), "Bolt", "Spine2", 0.0, 1)'),
             ('0.0065, -0.146, -0.134, 6), "Bolt", "Hips", 0.0015, 1)', '0.0065, -0.146, -0.134, 6), "Bolt", "Hips", 0.0, 1)'),
             ('for k in range(5):\n    z = 1.19 + k * 0.045\n    part(f"dorsal_{k}", bm_prism(F_FRONT, rect(-0.015, 0.015, z, z + 0.03), rect(-0.012, 0.012, z, z + 0.03), 0.18, 0.232, 0.006), "Dark", "Spine2", 0.003, 1)',
              'for k in range(4):\n    z = 1.2 + k * 0.055\n    part(f"dorsal_{k}", bm_prism(F_FRONT, rect(-0.015, 0.015, z, z + 0.034), rect(-0.012, 0.012, z, z + 0.034), 0.18, 0.232, 0.006), "Dark", "Spine2", 0.0, 1)'),
             ('part(f"toe_{k}_L", bm_prism(F_SIDE, tp, tp, xc - 0.021, xc + 0.021, 0.006), "Body", "LeftToeBase", 0.004, 1)',
              'part(f"toe_{k}_L", bm_prism(F_SIDE, tp, tp, xc - 0.021, xc + 0.021, 0.006), "Body", "LeftToeBase", 0.0, 1)'),
             ('for k in range(5):                                       # vertebrae discs', 'for k in range(4):                                       # vertebrae discs'),
             ('z = 0.972 + k * 0.04; bone', 'z = 0.975 + k * 0.05; bone'),
             ]:
    R(a, b)
open(p, 'w').write(s)
print("ok")
