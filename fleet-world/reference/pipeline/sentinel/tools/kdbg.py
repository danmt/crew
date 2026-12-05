import sys
sys.argv = [sys.argv[0], "--", "/tmp/x"]
exec(open("/home/claude/droids/sentinel/anims/kclips.py").read().split('if __name__ == "__main__":')[0])
n, fn, c = Idle(); reset()
for i in range(n): fn(i)
for i in (0, 30, 60, 90):
    p = fn(i)
    for wh in WH:
        pts, Ds = wh.fk(p, wh.x); print("K", i, wh.k, wh.front, [round(q.z, 2) for q in pts], [round(q.y, 2) for q in pts])
