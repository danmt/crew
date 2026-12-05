# War-scar loops. Each takes the scarlib.Ctx. Character: Z-up, faces -Y, its LEFT is +X.
import numpy as np, math
from mathutils import Vector


def loop01_grime_and_wear(c):
    """A fleet unit that has worked: darker gunmetal, grime in every cavity, paint gone
    from the edges that get knocked, a haze of dust on what faces up, oil weeping down."""
    body = c.cov & ~c.warm
    B = body[..., None]
    # regrade toward the concept's dark blue-grey gunmetal
    lum = c.col.mean(-1, keepdims=True)
    target = lum * np.array([0.78, 0.84, 0.98], np.float32) * 0.82
    c.col[:] = np.where(B, c.col * 0.35 + target * 0.65, c.col)
    ao = np.clip(c.ao, 0, 1)
    c.darken((1 - (0.30 + 0.70 * ao ** 1.6)) * body, 1.0)
    lo = c.noise(2.5, 11, 2)
    c.col[:] *= (1 + 0.08 * lo[..., None] * B)
    # edge wear: convex edges lose paint -> bare steel, broken up
    pt = c.pt
    thr = np.percentile(pt[body], 85)
    brk = c.noise(90, 3, 2)
    chip = np.clip((pt - thr) / 0.025, 0, 1) * (brk > np.percentile(brk[body], 35)) * body
    c.paint(chip, (0.50, 0.51, 0.52), 0.8)
    # tiny bright nicks: top 1.5% of a high-frequency field
    nf = c.noise(160, 7, 2)
    nick = (nf > np.percentile(nf[body], 99.1)) * body
    c.paint(nick, (0.46, 0.47, 0.48), 0.8)
    c.notes.append(f"chip {chip.sum()/body.sum()*100:.1f}% nick {nick.sum()/body.sum()*100:.1f}%")
    # faint dust haze on up-facing surfaces
    up = c.facing((0, 0, 1), 0.55, 0.95) * body
    c.paint(up, (0.33, 0.30, 0.26), 0.16)
    # oil / grime streaks running down (stretched along z)
    sf = c.noise(45, 21, 2, scale=(1, 1, 0.1))
    streak = np.clip((sf - np.percentile(sf[body], 80)) * 3, 0, 1)
    side = 1 - c.facing((0, 0, 1), 0.3, 0.8)
    c.darken(streak * side * body, 0.5)
    c.closeups.append(((0.0, -0.2, 1.15), -70, 0.15, 0.9))


def loop02_service_patch(c):
    """The armour has a service history: a patch of newer, bluer steel bolted over a scorch
    on the right pec, weld-stitched where it was tacked, square to nothing."""
    hp, n = c.hit((-0.062, -1.0, 1.112), (0, 1, 0))
    p, u, v, n = c.surf_frame(hp, n, spin=math.radians(-7))
    c.scorch(p + u * 0.01 + v * 0.01, 0.075, 1.0)
    new = c.mat("PlateNew", (0.10, 0.13, 0.19), metal=0.8, rough=0.4)
    bolt = c.mat("BoltSteel", (0.42, 0.41, 0.38), metal=0.9, rough=0.35)
    hu, hv = 0.04, 0.024
    c.box("patch_rpec", p, n, hu * 2, hv * 2, 0.012, "Spine2", new, spin=math.radians(-7), sink=0.2)
    c.weld_ring(p, u, v, hu, hv, width=0.005)
    for su, sv in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        q = p + u * su * (hu - 0.009) + v * sv * (hv - 0.008) + n * 0.011
        c.bolt(f"bolt_rpec_{su}_{sv}", q, n, 0.0065, "Spine2", bolt)
    c.closeups.append((tuple(p), -100, 0.1, 0.42))


def loop03_pauldron_gouge(c):
    """One deep gouge raked across the left pauldron: a dark trench with a bright torn lip,
    and the plate actually pushed in along its path."""
    pts = []
    for t in np.linspace(0, 1, 15):
        x = 0.22 + 0.17 * t; y = -0.15 + 0.22 * t
        try:
            hp, n = c.hit((x, y, 2.2), (0, 0, -1))
        except RuntimeError:
            continue
        pts.append(np.array(hp) + np.array(n) * 0.002)
    for q in pts[2:-2:2]:
        c.dent(q, 0.04, 0.018, direction=(0, 0, -1))
    c.trench(pts, 0.012, lip_dir=(0.6, -0.8, 0), jag=0.5, seed=9, lip_col=(0.72, 0.7, 0.64))
    c.closeups.append((tuple(pts[7]), -60, 0.9, 0.42))


def loop04_split_pec_strapped(c):
    """Battle one: the split pec, strapped. A jagged rewelded crack across the left chest with
    stitch ticks, and a strap of newer steel bolted ACROSS it."""
    raw = [(0.03, 1.402), (0.05, 1.385), (0.045, 1.37), (0.075, 1.356), (0.1, 1.348), (0.108, 1.31), (0.102, 1.27), (0.112, 1.22), (0.106, 1.17), (0.114, 1.12)]
    pts = []
    for x, z in raw:
        hp, n = c.hit((x, -1.0, z), (0, 1, 0)); pts.append(np.array(hp) + np.array(n) * 0.001)
    c.trench(pts, 0.0042, depth_col=(0.02, 0.018, 0.018), lip_col=(0.5, 0.48, 0.45), jag=0.3, seed=13)
    c.stitches(pts, length=0.016, every=0.016, width=0.0024)
    # strap bolted across the crack
    hp, n = c.hit((0.062, -1.0, 1.372), (0, 1, 0))
    p, u, v, n = c.surf_frame(hp, n, spin=math.radians(-24))
    strap = c.mat("PlateNew", (0.10, 0.13, 0.19), metal=0.8, rough=0.4)
    bolt = c.mat("BoltSteel", (0.42, 0.41, 0.38), metal=0.9, rough=0.35)
    c.box("strap_lpec", p, n, 0.085, 0.02, 0.008, "Spine2", strap, spin=math.radians(-24), sink=0.1)
    for s_ in (-1, 1):
        q = p + u * s_ * 0.033 + n * 0.008
        c.bolt(f"bolt_strap_{s_}", q, n, 0.0062, "Spine2", bolt)
    c.closeups.append(((0, -0.2, 1.27), -90, 0.05, 0.42))


def loop05_burned_shoulder_overplated(c):
    """Battle two: blast scorch on the left pauldron, answered with a cruder, heavier plate
    welded over the burn - square-cut, three fat bolts, no chamfer - half-burying the gouge.
    The asymmetry is the record."""
    hp, n = c.hit((0.335, -0.075, 2.2), (0, 0, -1))
    c.scorch(np.array(hp) + np.array((0.02, -0.07, -0.02)), 0.17, 1.0, seed=17)
    hf, nf = c.hit((0.33, -1.0, 1.36), (0, 1, 0))     # pauldron front face, scorched too
    c.scorch(np.array(hf), 0.07, 0.8, seed=18)
    crude = c.mat("PlateCrude", (0.038, 0.036, 0.035), metal=0.5, rough=0.85)
    bolt = c.mat("BoltFat", (0.30, 0.28, 0.25), metal=0.85, rough=0.5)
    sp = math.radians(11)
    p, u, v, n = c.surf_frame(hp, n, up=(0, 1, 0), spin=sp)
    c.box("overplate_lpaul", p, n, 0.15, 0.12, 0.024, "LeftShoulder", crude, up=(0, 1, 0), spin=sp, sink=0.45)
    c.weld_ring(p, u, v, 0.075, 0.06, width=0.007)
    for k, (a, b) in enumerate(((-0.05, -0.04), (0.05, -0.035), (0.0, 0.042))):
        q = p + u * a + v * b + n * 0.016
        c.bolt(f"fatbolt_{k}", q, n, 0.012, "LeftShoulder", bolt, h=0.014)
    c.closeups.append((tuple(p), -55, 0.8, 0.45))


def loop06_rake_and_dent(c):
    """Battle three: three parallel claw rakes down the right thigh, and a belt chamfer that
    folded under a hit and stays folded."""
    for k, off in enumerate((-0.03, 0.0, 0.03)):
        pts = []
        for t in np.linspace(0, 1, 9):
            x = -0.165 + off + 0.07 * t; z = 0.78 - 0.24 * t
            try:
                hp, n = c.hit((x, -1.0, z), (0, 1, 0))
            except RuntimeError:
                continue
            pts.append(np.array(hp) + np.array(n) * 0.001)
        for q in pts[2:-1:3]:
            c.dent(q, 0.022, 0.006, direction=(0, 1, 0))
        c.trench(pts, 0.0065, lip_dir=(-1, 0, 0.3), jag=0.4, seed=30 + k, lip_col=(0.66, 0.64, 0.6))
    # folded belt: push the front belt lip in on the right side
    hb, nb = c.hit((-0.075, -1.0, 0.93), (0, 1, 0))
    c.dent(hb, 0.05, 0.022, direction=(0.25, 1, 0.35))
    c.darken(c.sphere(hb, 0.04, 0.8), 0.5)
    c.closeups.append(((-0.12, -0.15, 0.7), -105, 0.1, 0.5))


def loop07_designation_and_tally(c):
    """The ledger: unit designation C7 stencilled on the right pauldron in the fleet's worn gold,
    three tally strokes beside it - one per battle walked away from."""
    import os
    img = np.load(os.path.join(os.path.dirname(__file__), "..", "scars", "maps", "stencil.npy"))
    hp, n = c.hit((-0.305, -1.0, 1.362), (0, 1, 0))
    p, u, v, n = c.surf_frame(hp, (0, -1, 0.25))
    gold = c.mat("FleetGold", (0.58, 0.40, 0.10), metal=0.3, rough=0.7)
    rng = np.random.default_rng(5)
    chipped = set(map(tuple, rng.integers(0, 72, size=(160, 2))))
    cells = c.decal_geo("stencil_c7", img, p, u, v, n, 0.13, 0.052, "RightShoulder", gold, gw=56,
                        keep=lambda i, j: (i, j % 72) not in chipped)
    c.notes.append(f"stencil cells {cells}")
    c.closeups.append((tuple(p), -100, 0.05, 0.4))


def loop08_head_mounted_and_hit(c):
    """The head is mounted, not adjacent: a bearing ring at the neck, the antenna on a bolted
    bracket and bent from a hit it took, and a crack across the visor."""
    from mathutils import Matrix
    dark = c.mat("DarkSteel", (0.05, 0.05, 0.055), metal=0.85, rough=0.45)
    bolt = c.mat("BoltSteel", (0.42, 0.41, 0.38), metal=0.9, rough=0.35)
    c.torus("neck_bearing", (0, -0.005, 1.448), (0, 0, 1), 0.074, 0.013, "Neck", dark, seg=14, sides=5)
    # bend the antenna outward from its base
    me = c.obj.data; piv = Vector((0.085, -0.086, 1.752)); R = Matrix.Rotation(math.radians(24), 3, "Y")
    for vtx in me.vertices:
        if vtx.co.z > 1.752 and vtx.co.x > 0.065 and vtx.co.y < -0.05:
            vtx.co = R @ (vtx.co - piv) + piv
    me.update(); c.rebuild_bvh()
    # bolted bracket at the antenna root
    hp, n = c.hit((0.07, -0.085, 2.2), (0, 0, -1))
    c.box("antenna_bracket", hp, n, 0.05, 0.034, 0.012, "Head", dark, up=(0, 1, 0), sink=0.4)
    for s_ in (-1, 1):
        c.bolt(f"bolt_ant_{s_}", Vector(hp) + Vector((s_ * 0.017 - 0.006, 0, 0)) + Vector(n) * 0.009, n, 0.0045, "Head", bolt)
    # visor crack: thin dark tube hugging the glass
    raw = [(-0.062, 1.637), (-0.04, 1.624), (-0.022, 1.629), (-0.002, 1.612), (0.016, 1.618), (0.034, 1.604)]
    pts = []
    for x, z in raw:
        hp2, n2 = c.hit((x, -1.0, z), (0, 1, 0)); pts.append(Vector(hp2) + Vector(n2) * 0.0015)
    c.tube("visor_crack", pts, 0.0022, "Head", c.mat("CrackBlack", (0.01, 0.008, 0.008), metal=0.0, rough=0.9), sides=4)
    c.closeups.append(((0.01, -0.05, 1.62), -70, 0.25, 0.36))


def loop09_the_bite(c):
    """Battle damage a repaint cannot hide: a bite torn out of the right pauldron's outer crown,
    the torn edge charred and the plate around it heat-tinted."""
    hp, n = c.hit((-0.365, -0.02, 2.2), (0, 0, -1))
    ctr = Vector(hp) + Vector((-0.03, -0.01, 0.0))
    torn = c.mat("TornMetal", (0.028, 0.024, 0.022), metal=0.6, rough=0.75)
    killed, caps = c.bite_bool(ctr, 0.08, "RightShoulder", torn, seed=8, rough=0.35, stretch=(1.1, 1.3, 0.95))
    c.scorch(np.array(ctr), 0.085, 0.9, seed=23)
    c.notes.append(f"bite: vert delta {killed}, reweighted {caps}")
    c.closeups.append((tuple(ctr), -140, 0.35, 0.42))
    c.closeups.append((tuple(ctr), -90, 0.05, 0.42))


def loop10_muscle_cables_and_light(c):
    """The arm shows its muscle, the back trails cables, and the light is fixed: emission lives
    only on glow geometry (no more texture leak), and the reactor gets a hot core in an amber ring."""
    dark = c.mat("DarkSteel", (0.05, 0.05, 0.055), metal=0.85, rough=0.45)
    chrome = c.mat("PistonRod", (0.75, 0.74, 0.72), metal=1.0, rough=0.18)
    rubber = c.mat("CableRubber", (0.012, 0.012, 0.013), metal=0.0, rough=0.55)
    # exposed actuators on the outer upper arms (body + rod), riding the Arm bone
    for side, sx in (("Left", 1), ("Right", -1)):
        a0 = Vector((0.27 * sx, -0.02, 1.29)); a1 = Vector((0.395 * sx, -0.02, 1.07))
        d = (a1 - a0).normalized(); out = Vector((d.z * sx * -1, 0, abs(d.x))).normalized()
        out = Vector((0.87 * sx, 0, 0.5)).normalized()
        base = a0 + d * 0.03 + out * 0.055 + Vector((0, 0.035, 0))
        mid = a0 + d * 0.15 + out * 0.055 + Vector((0, 0.035, 0))
        tip = a0 + d * 0.255 + out * 0.045 + Vector((0, 0.03, 0))
        c.tube(f"actuator_body_{side}", [base, mid], 0.014, side + "Arm", dark, sides=6)
        c.tube(f"actuator_rod_{side}", [mid, tip], 0.0065, side + "Arm", chrome, sides=6)
    # power cables looping out of the back into the collar
    for sx in (1, -1):
        for k, dx in enumerate((0.05, 0.095)):
            pts = [Vector((dx * sx, 0.17, 1.30)), Vector((dx * sx * 1.1, 0.235, 1.36)),
                   Vector((dx * sx * 0.95, 0.215, 1.43)), Vector((dx * sx * 0.7, 0.12, 1.455)), Vector((dx * sx * 0.5, 0.04, 1.445))]
            c.tube(f"cable_{sx}_{k}", pts, 0.011 - k * 0.002, "Spine2", rubber, sides=6)
    # --- light: no emissive texture; stray warm texels become dull unlit amber
    w = c.warm[..., None]
    c.col[:] = np.where(w, c.col * 0.25 + np.array([0.20, 0.085, 0.03], np.float32) * 0.75, c.col)
    c.emis[:] = 0
    c.emit_texture = False
    import bpy
    g = bpy.data.materials["Glow"].node_tree.nodes["Principled BSDF"]
    g.inputs["Base Color"].default_value = (0.12, 0.03, 0.005, 1)
    g.inputs["Emission Color"].default_value = (1.0, 0.26, 0.02, 1)
    g.inputs["Emission Strength"].default_value = 0.9
    hot = c.mat("CoreHot", (0.2, 0.08, 0.01), metal=0.0, rough=0.3, emit=(1.0, 0.55, 0.1), strength=2.2)
    me = c.obj.data
    if "CoreHot" not in [m.name for m in me.materials]: me.materials.append(hot)
    gi = [m.name for m in me.materials].index("Glow"); hi = [m.name for m in me.materials].index("CoreHot")
    core_c = Vector((0.0, -0.19, 1.234)); n_hot = 0
    for p in me.polygons:
        if p.material_index == gi and (p.center - core_c).length < 0.052 and p.center.y < -0.15:
            p.material_index = hi; n_hot += 1
    c.notes.append(f"core hot faces {n_hot}")
    c.closeups.append(((0.0, -0.1, 1.25), -90, 0.05, 0.55))
    c.closeups.append(((0.0, 0.1, 1.3), 70, 0.15, 0.7))
    c.closeups.append(((0.33, 0.0, 1.17), 10, 0.1, 0.5))


LOOPS = [loop01_grime_and_wear, loop02_service_patch, loop03_pauldron_gouge, loop04_split_pec_strapped,
         loop05_burned_shoulder_overplated, loop06_rake_and_dent, loop07_designation_and_tally,
         loop08_head_mounted_and_hit, loop09_the_bite, loop10_muscle_cables_and_light]
