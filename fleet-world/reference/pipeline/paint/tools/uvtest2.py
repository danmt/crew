import json,sys,numpy as np,xatlas
d=sys.argv[1]; m=json.load(open(d+'/meta.json')); B=np.array(m['bind0']).reshape(4,4).T
P=[];F=[];off=0
for e in m['prims']:
    pos=np.fromfile(f"{d}/p{e['pi']}_POSITION.bin",dtype=np.int16).reshape(-1,3)/32767.0
    pos=(B@np.c_[pos,np.ones(len(pos))].T).T[:,:3]
    idx=np.fromfile(f"{d}/p{e['pi']}_indices.bin",dtype=np.uint32).reshape(-1,3)
    P.append(pos);F.append(idx+off);off+=len(pos)
P=np.vstack(P).astype(np.float32);F=np.vstack(F).astype(np.uint32)
for mc,nd,it in [(2,2,1),(8,1,1),(16,0.5,2),(40,0.2,2),(100,0.1,2)]:
    a=xatlas.Atlas();a.add_mesh(P,F);co=xatlas.ChartOptions();co.max_cost=mc;co.normal_deviation_weight=nd;co.max_iterations=it
    po=xatlas.PackOptions();po.resolution=512;po.padding=2;a.generate(co,po);vm,ind,uv=a[0]
    print(mc,nd,'growth %.2f charts %d util %.2f'%(len(vm)/len(P),a.chart_count,a.utilization))
