"""blender -b <file.blend> --python astra_blend_fingerprint.py -- <out.json>
Per-object fingerprint: transform, vertex-coord hash, UV hash, material slots, each material's image names + pixel hash."""
import bpy, sys, json, hashlib, numpy as np
OUT = sys.argv[sys.argv.index("--") + 1]
h = lambda arr: hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()[:16]
fp = {}
for o in bpy.data.objects:
    r = {"type": o.type, "matrix": h(np.array(o.matrix_world, np.float32)), "parent": o.parent.name if o.parent else None,
         "collections": sorted(c.name for c in o.users_collection), "hide_render": o.hide_render}
    if o.type == "MESH":
        me = o.data; co = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co); r["verts"] = h(co)
        if me.uv_layers.active:
            uv = np.zeros(len(me.loops) * 2, np.float32); me.uv_layers.active.data.foreach_get("uv", uv); r["uv"] = h(uv)
        r["mods"] = [m.type for m in o.modifiers]; mats = {}
        for s in o.material_slots:
            m = s.material
            if m and m.use_nodes:
                mats[m.name] = {n.name: (n.image.name, h(np.array(n.image.pixels[:], np.float32))) for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image}
        r["materials"] = mats
    fp[o.name] = r
json.dump(fp, open(OUT, "w"), indent=1, sort_keys=True)
print("FP", OUT, len(fp))
