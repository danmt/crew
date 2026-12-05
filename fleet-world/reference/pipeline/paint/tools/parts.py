import json,sys,numpy as np
wd=sys.argv[1]; joints=sys.argv[2].split(','); m=json.load(open(wd+'/meta.json')); B=np.array(m['bind0']).reshape(4,4).T; jn=m['jointNames']
for e in m['prims']:
    pos=np.fromfile(f"{wd}/p{e['pi']}_POSITION.bin",dtype=np.int16).reshape(-1,3)/32767.0
    pos=(B@np.c_[pos,np.ones(len(pos))].T).T[:,:3]
    J=np.fromfile(f"{wd}/p{e['pi']}_JOINTS_0.bin",dtype=np.uint8).reshape(-1,4); W=np.fromfile(f"{wd}/p{e['pi']}_WEIGHTS_0.bin",dtype=np.uint8).reshape(-1,4)
    F=np.fromfile(f"{wd}/p{e['pi']}_indices.bin",dtype=np.uint32).reshape(-1,3)
    key=np.round(pos/2e-4).astype(np.int64); _,wl=np.unique(key,axis=0,return_inverse=True); wl=wl.ravel()
    par=np.arange(wl.max()+1)
    def f(x):
        while par[x]!=x: par[x]=par[par[x]]; x=par[x]
        return x
    for a,b,c in wl[F]: par[f(b)]=f(a); par[f(c)]=f(a)
    pid=np.array([f(x) for x in wl[F[:,0]]])
    fj=np.array(jn)[J[F[:,0],np.argmax(W[F[:,0]],1)]]
    for p in np.unique(pid):
        s=pid==p; j=fj[s][0]
        if not any(x in j for x in joints): continue
        v=pos[F[s].ravel()]
        print(e['material'],p,j,s.sum(),'y %.2f-%.2f'%(v[:,1].min(),v[:,1].max()),'dims',np.round(v.max(0)-v.min(0),2))
