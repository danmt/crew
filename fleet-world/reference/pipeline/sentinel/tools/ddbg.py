import sys
sys.argv = [sys.argv[0], "--", "/tmp/x"]
exec(open("/home/claude/droids/sentinel/anims/qclips.py").read().split('if __name__ == "__main__":')[0])
n, fn, c = Death(); reset()
for i in range(0, 42):
    p = fn(i)
    if i < 30: continue
    for wh in WH:
        pts, Ds = wh.fk(p, wh.x); mz = min(q.z for q in pts[1:])
        if mz < 0.02: print("DD", i, wh.k, [round(q.z, 3) for q in pts], "T", round(p.T.z, 3))
