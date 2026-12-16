import bpy, sys, numpy as np
for o in bpy.data.objects:
    if o.type=="MESH":
        V=np.array([o.matrix_world@v.co for v in o.data.vertices])
        print("MESH",o.name,len(o.data.vertices),len(o.data.polygons),"min",V.min(0).round(3),"max",V.max(0).round(3),"mats",[m.name if m else None for m in o.data.materials], "mods",[m.type for m in o.modifiers],"parent",o.parent.name if o.parent else None)
        for m in o.data.materials:
            if m and m.use_nodes:
                print("  MAT",m.name,[(n.type,n.image.name if n.type=="TEX_IMAGE" and n.image else "",n.image.size[:] if n.type=="TEX_IMAGE" and n.image else "") for n in m.node_tree.nodes])
    elif o.type=="ARMATURE":
        print("ARM",o.name,len(o.data.bones))
        for b in o.data.bones:
            print("  BONE",b.name,(o.matrix_world@b.head_local).to_tuple(3),(o.matrix_world@b.tail_local).to_tuple(3),b.parent.name if b.parent else None)
    else: print("OBJ",o.type,o.name)
