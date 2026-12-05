import sys
sys.argv = [sys.argv[0], "--", "/tmp/x"]
exec(open("/home/claude/droids/sentinel/anims/hclips.py").read().split('if __name__ == "__main__":')[0])
n, fn, c = Death(); reset()
for i in range(0, 31): p = fn(i)
for wh in WH:
    pts, Ds = wh.fk(p, wh.x); x, prior, wp, tgt, wt, fl, sk = p.wp[wh.k]
    r = wh.resid(p, x, prior, wp, tgt, wt, fl, sk)
    print("R", wh.k, "pts z", [round(q.z, 2) for q in pts], "prior", np.round(r[:10], 2).tolist(), "rest", np.round(r[10:], 2).tolist())
wh = WH[2]; x, prior, wp, tgt, wt, fl, sk = p.wp[2]
for it in range(5):
    r0 = wh.resid(p, wh.x, prior, wp, tgt, wt, fl, sk); print("IT", it, round(float((r0**2).sum()), 3))
    wh.solve(p, prior, wp, tgt, wt, fl, iters=1, skull=sk)
pts, Ds = wh.fk(p, wh.x); print("Z", [round(q.z, 3) for q in pts])
wh.solve(p, prior, wp, tgt, wt, fl, iters=50, skull=False); pts, Ds = wh.fk(p, wh.x); print("Znoskull", [round(q.z, 3) for q in pts])
