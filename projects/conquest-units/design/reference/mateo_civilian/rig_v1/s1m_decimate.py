"""Mateo rig v2 s1m step 2 (meshlab venv: C:/Users/kenne/.venvs/meshlab/Scripts/python.exe s1m_decimate.py <in.obj> <out.obj> <faces> [qual]):
MeshLab's texture-aware quadric edge collapse - a quality term keeps triangles well-shaped (Blender's collapse left slivers and
fold-overs at the joints that tore under the rig). UV-seam duplicates are welded first so seams collapse as seams, not as holes."""
import sys, pymeshlab as ml
IN, OUT, N = sys.argv[1], sys.argv[2], int(sys.argv[3]); Q = float(sys.argv[4]) if len(sys.argv) > 4 else 0.6
ms = ml.MeshSet(); ms.load_new_mesh(IN)
m = ms.current_mesh(); print("S1M in", m.vertex_number(), m.face_number())
ms.meshing_merge_close_vertices(threshold=ml.PureValue(1e-6))   # exact UV-seam duplicates only: 0.85 mm fused the cuff layer onto the wrist skin
ms.meshing_remove_duplicate_faces(); ms.meshing_remove_null_faces()
m = ms.current_mesh(); print("S1M welded", m.vertex_number(), m.face_number())
ms.meshing_decimation_quadric_edge_collapse_with_texture(targetfacenum=N, qualitythr=Q, extratcoordw=1.0, preserveboundary=True,
                                                          boundaryweight=1.0, optimalplacement=True, preservenormal=True, planarquadric=True,
                                                          )
ms.meshing_remove_folded_faces()
m = ms.current_mesh(); print("S1M out", m.vertex_number(), m.face_number())
ms.save_current_mesh(OUT, save_wedge_texcoord=True, save_vertex_color=False, save_vertex_normal=False, save_textures=False)
