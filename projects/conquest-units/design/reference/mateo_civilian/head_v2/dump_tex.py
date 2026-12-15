import bpy, sys, os
out = sys.argv[sys.argv.index("--") + 1]
for m in bpy.data.materials:
    if not m.node_tree: continue
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            links = [(l.to_node.name, l.to_socket.name) for o in n.outputs for l in o.links]
            print("TEX", m.name, n.image.name, n.image.size[:], n.image.colorspace_settings.name, links)
            im = n.image; p = os.path.join(out, im.name.replace(" ", "_") + ".png")
            im.filepath_raw = p; im.file_format = "PNG"; im.save()
