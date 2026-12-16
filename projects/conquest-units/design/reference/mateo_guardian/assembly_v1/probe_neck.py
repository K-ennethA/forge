import bpy, math, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import bmesh
NCY=-0.004
b=bpy.data.objects["gd_body"]; bm=bmesh.new(); bm.from_mesh(b.data); bvh=BVHTree.FromBMesh(bm)
h=bpy.data.objects["gd_head"]; H=np.array([v.co[:] for v in h.data.vertices])
for z in (1.16,1.19,1.21,1.23,1.25,1.26):
    row=[]
    for a in range(0,360,30):
        t=math.radians(a); d=Vector((math.sin(t),math.cos(t),0)); o=Vector((0,NCY,z)); hits=[]; p=o.copy()
        for k in range(6):
            r=bvh.ray_cast(p+d*0.0005,d,0.15)
            if r[0] is None: break
            hits.append(round((r[0]-o).length*1000)); p=r[0]
        m=(np.abs(H[:,2]-z)<0.004); ang=np.degrees(np.arctan2(H[:,0],H[:,1]-NCY))%360; mm=m&(np.abs(((ang-a)+180)%360-180)<8)
        nr=round(np.hypot(H[mm,0],H[mm,1]-NCY).max()*1000) if mm.sum() else -1
        row.append("%d:n%d|%s"%(a,nr,",".join(map(str,hits[:4]))))
    print("z%.2f "%z+"  ".join(row))
