"""blender -b <in.blend> --python swaptex.py -- <base_png> <out.blend> [mr_png|-] [normal_png]
Replace the image feeding each material input (found by link target, not by name), pack, save as."""
import bpy, sys
a = sys.argv[sys.argv.index("--") + 1:]
def feeds(n):
    return {(l.to_node.type, l.to_socket.name) for o in n.outputs for l in o.links}
def swap(kind, path, cs):
    new = bpy.data.images.load(path); new.colorspace_settings.name = cs; hit = 0
    for m in bpy.data.materials:
        if not m.node_tree: continue
        for n in m.node_tree.nodes:
            if n.type != "TEX_IMAGE": continue
            f = feeds(n)
            ok = (kind == "base" and ("BSDF_PRINCIPLED", "Base Color") in f) or \
                 (kind == "mr" and any(t == "SEPARATE_COLOR" for t, _ in f)) or \
                 (kind == "nrm" and any(t == "NORMAL_MAP" for t, _ in f))
            if ok: print("SWAP", kind, n.image.name, "->", new.name); n.image = new; hit += 1
    assert hit, "no node for " + kind
    new.pack()
swap("base", a[0], "sRGB")
if len(a) > 2 and a[2] != "-": swap("mr", a[2], "Non-Color")
if len(a) > 3: swap("nrm", a[3], "Non-Color")
bpy.ops.wm.save_as_mainfile(filepath=a[1])
