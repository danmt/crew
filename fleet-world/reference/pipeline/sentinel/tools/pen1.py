import sys, math; sys.path.insert(0, "/home/claude/droids/sentinel/anims")
import sclips as C, numpy as np
fr, fn, cy = C.Idle(); C.reset_legs(); fn(0)
for i in range(25): p = fn(i)
L = C.LEGS[2]; phi, tgt, u = p.leg[2]; h = p.head(L.b[0])
pts, eff = L.chain2d(phi)
Dinv = p.D["Body"].inverted(); bh = C.HEAD["Body"] + p.T
for nm, p2 in (("root", pts[0]), ("b0end", pts[0]*0.2+pts[1]*0.8), ("j1", pts[1]), ("j2", pts[2])):
    P = h + u * p2[0] + C.ZUP * p2[1]; Pb = Dinv @ (P - bh) + C.HEAD["Body"]
    print("Q", nm, "rho_b %.3f z_b %.3f" % (math.hypot(Pb.x, Pb.y), Pb.z))
print("Q phi-phr", np.round(phi - L.phr, 3), "h", h)
pts, _ = L.chain2d(L.phr)
for nm, p2 in (("b0end", pts[0]*0.2+pts[1]*0.8), ("j1", pts[1])):
    P = C.HEAD[L.b[0]] + L.rad * p2[0] + C.ZUP * p2[1]; print("Q rest", nm, "rho %.3f z %.3f" % (math.hypot(P.x, P.y), P.z))
