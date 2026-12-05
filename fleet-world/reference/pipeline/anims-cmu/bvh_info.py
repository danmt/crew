# plain-python BVH analyser: python3 -I bvh_info.py file.bvh [step] -> per-step table of hips pos, foot heights, wrist heights
import sys, math
def mm(a,b): return [[sum(a[i][k]*b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
def rot(ax,deg):
    c,s=math.cos(math.radians(deg)),math.sin(math.radians(deg))
    return {"X":[[1,0,0],[0,c,-s],[0,s,c]],"Y":[[c,0,s],[0,1,0],[-s,0,c]],"Z":[[c,-s,0],[s,c,0],[0,0,1]]}[ax]
def mv(m,v): return [sum(m[i][k]*v[k] for k in range(3)) for i in range(3)]
txt=open(sys.argv[1]).read(); head,motion=txt.split("MOTION")
toks=head.replace("{"," { ").replace("}"," } ").split(); J=[];st=[];i=0
while i<len(toks):
    t=toks[i]
    if t in("ROOT","JOINT"): J.append(dict(n=toks[i+1],p=st[-1] if st else None,o=[0,0,0],c=[])); st.append(len(J)-1); i+=2
    elif t=="End": st.append(None); i+=2
    elif t=="OFFSET":
        if st[-1] is not None: J[st[-1]]["o"]=[float(x) for x in toks[i+1:i+4]]
        i+=4
    elif t=="CHANNELS": n=int(toks[i+1]); J[st[-1]]["c"]=toks[i+2:i+2+n]; i+=2+n
    elif t=="}": st.pop(); i+=1
    else: i+=1
L=motion.strip().split("\n"); nf=int(L[0].split()[1]); D=[list(map(float,l.split())) for l in L[2:2+nf]]
step=int(sys.argv[2]) if len(sys.argv)>2 else 8
names={j["n"]:k for k,j in enumerate(J)}
def fk(row):
    c=0;W=[None]*len(J);P=[None]*len(J)
    for k,j in enumerate(J):
        R=[[1,0,0],[0,1,0],[0,0,1]];p=[0,0,0]
        for ch in j["c"]:
            v=row[c];c+=1
            if ch.endswith("position"): p["XYZ".index(ch[0])]=v
            else: R=mm(R,rot(ch[0],v))
        if j["p"] is None: W[k]=R;P[k]=p
        else:
            pw=W[j["p"]]; W[k]=mm(pw,R); o=mv(pw,j["o"]); P[k]=[P[j["p"]][a]+o[a] for a in range(3)]
            # note: offset applies in parent frame: position = parent_pos + parent_world*offset
    return W,P
import os
REACH=os.environ.get("REACH")
print("frame  hips(x,y,z)  Lfoot y  Rfoot y  Lhand y Rhand y  Lhand z Rhand z  fwd-x/z")
for f in range(0,nf,step):
    W,P=fk(D[f]); g=lambda n:P[names[n]]
    fw=mv(W[0],[0,0,1])
    print(f"{f:5d} ({P[0][0]:6.1f},{P[0][1]:5.1f},{P[0][2]:6.1f}) {g('LeftFoot')[1]:5.1f} {g('RightFoot')[1]:5.1f}  {g('LeftHand')[1]:5.1f} {g('RightHand')[1]:5.1f} {g('LeftHand')[2]:6.1f} {g('RightHand')[2]:6.1f}  {fw[0]:.2f},{fw[2]:.2f}")

if REACH:
    print("REACH: frame, Lreach, Rreach (horizontal dist hand-hips, units), hipsY")
    for f in range(0,nf,step):
        W,P=fk(D[f]); h=P[0]
        r=lambda n:math.hypot(P[names[n]][0]-h[0],P[names[n]][2]-h[2])
        print(f, round(r("LeftHand"),1), round(r("RightHand"),1), round(h[1],1), "#"*int(r("LeftHand")*2), "|", "*"*int(r("RightHand")*2))
