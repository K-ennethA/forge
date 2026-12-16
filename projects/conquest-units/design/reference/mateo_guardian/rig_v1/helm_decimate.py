"""Game helm decimation (meshlab venv: python helm_decimate.py <in.obj> <out.obj> <ratio_big> <ratio_small> [big_faces]): the helm is
22 closed pieces layered on each other (gold band, black mask, turquoise insets, ear inners, gems) - one global collapse starves
the flat inset plates first, their outlines go polygonal and the band under them pokes through (wavy colour borders). Each piece
is simplified on its own (texture-aware quadric, civilian s1m settings): pieces over big_faces at ratio_big, the rest at ratio_small."""
import sys, pymeshlab as ml
IN, OUT, RB, RS = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]); BIG = int(sys.argv[5]) if len(sys.argv) > 5 else 5000
ms = ml.MeshSet(); ms.load_new_mesh(IN)
ms.meshing_merge_close_vertices(threshold=ml.PureValue(1e-6)); ms.meshing_remove_duplicate_faces(); ms.meshing_remove_null_faces()
ms.generate_splitting_by_connected_components(delete_source_mesh=True)
tot = 0
for mid in [m for m in range(ms.mesh_number() + 2) if ms.mesh_id_exists(m)]:
    ms.set_current_mesh(mid); n = ms.current_mesh().face_number(); tgt = max(8, int(n * (RB if n > BIG else RS)))
    if tgt < n:
        ms.meshing_decimation_quadric_edge_collapse_with_texture(targetfacenum=tgt, qualitythr=0.6, extratcoordw=1.0, preserveboundary=True, boundaryweight=1.0,
                                                                  optimalplacement=True, preservenormal=True, planarquadric=True)
    tot += ms.current_mesh().face_number()
ms.generate_by_merging_visible_meshes(mergevisible=True, deletelayer=True, mergevertices=False)
m = ms.current_mesh(); print("HD pieces out", m.vertex_number(), m.face_number(), "sum", tot)
ms.save_current_mesh(OUT, save_wedge_texcoord=True, save_vertex_color=False, save_vertex_normal=False, save_textures=False)
