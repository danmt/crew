import sys, math; sys.path.insert(0, "/home/claude/droids/sentinel/anims")
import sclips as C, numpy as np
fr, fn, cy = C.Idle(); C.reset_legs()
p = fn(10); L = C.LEGS[5]
h = p.head(L.b[0]); tgt3 = L.foot(L.foot0); d = tgt3 - h
print("root", h, "tgt", tgt3, "dist", d.length, "Lsum", L.L.sum(), "off", L.off, "err", L.err)
pts, eff = L.chain2d(L.phi); print("eff2d", eff, "tgt2d", math.hypot(d.x, d.y), d.z)
