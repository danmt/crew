import sys, os
sys.argv = [sys.argv[0], "--", "/tmp/x"]
exec(open("/home/claude/droids/sentinel/anims/qclips.py").read().split('if __name__ == "__main__":')[0])
n, fn, c = Working(); reset()
for i in range(0, 120, 6):
    p = fn(i); wh = WH[0]; pts, Ds = wh.fk(p, wh.x); cl = wh.tipclaw(pts, Ds)
    print("TAP", i, [round(v, 3) for v in cl], "root", [round(v, 3) for v in pts[0]], "tgt", p.wp[0][3] and [round(v, 3) for v in p.wp[0][3]])
