import json,sys,numpy as np,xatlas,time
d=sys.argv[1]; m=json.load(open(d+'/meta.json')); B=np.array(m['bind0']).reshape(4,4).T
P=[];F=[];off=0
for e in m['prims']:
    pos=np.fromfile(f"{d}/p{e['pi']}_POSITION.bin",dtype=np.int16).reshape(-1,3)/32767.0
    pos=(B@np.c_[pos,np.ones(len(pos))].T).T[:,:3]
    idx=np.fromfile(f"{d}/p{e['pi']}_indices.bin",dtype=np.uint32).reshape(-1,3)
    P.append(pos);F.append(idx+off);off+=len(pos)
P=np.vstack(P).astype(np.float32);F=np.vstack(F).astype(np.uint32)
print('bbox',P.min(0),P.max(0),'verts',len(P),'tris',len(F))
t=time.time()
atlas=xatlas.Atlas();atlas.add_mesh(P,F)
co=xatlas.ChartOptions();co.max_iterations=2
po=xatlas.PackOptions();po.resolution=512;po.padding=2;po.bilinear=True
atlas.generate(co,po)
vm,ind,uv=atlas[0]
print('new verts',len(vm),'growth %.2f'%(len(vm)/len(P)),'charts',atlas.chart_count,'util',atlas.utilization,time.time()-t)
print('face order same?', np.all(np.sort(vm[ind],1)==np.sort(F,1)) if len(ind)==len(F) else 'nf differ')
