import os
for f in ("crig_c07.py","crig.py"):
    exec(open(os.path.join(os.environ["CB_DIR"],f)).read())
    print("==",f)
    for i in range(4):
        pts=fk(i,1,REST_LEG[(i,"L")]); print(i," ".join("(%.2f %.2f %.2f)"%tuple(p) for p in pts[1:]))
