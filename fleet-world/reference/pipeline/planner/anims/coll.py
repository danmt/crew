# Fast rigid-skin collision scoring on a riglib Pose (no depsgraph): per-bone BVH overlap counts.
import numpy as np
from mathutils.bvhtree import BVHTree
from riglib import _mesh, _vg, HEAD, np as _np
PV = {}; PF = {}
_part = {}
for v in _mesh.data.vertices:
    if len(v.groups): _part[v.index] = _vg[max(v.groups, key=lambda g: g.weight).group]
_loc = {}
for vi, n in _part.items():
    PV.setdefault(n, []).append(tuple(_mesh.matrix_world @ _mesh.data.vertices[vi].co)); _loc[vi] = len(PV[n]) - 1
for p in _mesh.data.polygons:
    ns = {_part.get(i) for i in p.vertices}
    if len(ns) == 1 and None not in ns:
        n = ns.pop(); PF.setdefault(n, []).append([_loc[i] for i in p.vertices])
PV = {k: np.array(v) for k, v in PV.items()}
def tree(pose, n):
    R = np.array(pose.D[n].to_matrix()); hw = np.array(pose.head(n))
    co = (PV[n] - np.array(HEAD[n])) @ R.T + hw
    return BVHTree.FromPolygons([tuple(c) for c in co], PF[n], all_triangles=False), co
def score(pose, pairs, cache=None):
    t = {}
    out = {}
    for a, c in pairs:
        for n in (a, c):
            if n not in t: t[n] = tree(pose, n)[0]
        out[(a, c)] = len(t[a].overlap(t[c]))
    return out
def centroid(pose, n):
    return tree(pose, n)[1].mean(axis=0)
