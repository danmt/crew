import sys, math; sys.path.insert(0, "/home/claude/droids/sentinel/anims")
import sclips as C, numpy as np
p = C.Pose()
for L in C.LEGS[:2]:
    h = p.head(L.b[0]); t = L.foot(L.foot0); d = t - h; u = C.V((d.x, d.y, 0)).normalized()
    r = L.resid(L.phr.copy(), np.array([math.hypot(d.x, d.y), d.z]), h, u, p, 0.0)[7:] / C.PW
    pts, _ = L.chain2d(L.phr)
    print("R", L.k, np.round(r, 3), [(round(h.dot(L.rad) + q[0], 3), round(h.z + q[1], 3)) for q in pts])
