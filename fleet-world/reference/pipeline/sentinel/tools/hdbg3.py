import sys
sys.argv = [sys.argv[0], "--", "/tmp/x"]
exec(open("/home/claude/droids/sentinel/anims/hclips.py").read().split('if __name__ == "__main__":')[0])
n, fn, c = Working(); reset()
for i in range(0, 150, 10):
    p = fn(i)
    for wh in (ARML, ARMR):
        pts, Ds = wh.fk(p, wh.x); cl = wh.tipclaw(pts, Ds); tg = p.wp[wh.k][3]
        print("W", i, wh.k, [round(v, 2) for v in cl], "tgt", tg and [round(v, 2) for v in tg], "root", [round(v, 2) for v in pts[0]])
