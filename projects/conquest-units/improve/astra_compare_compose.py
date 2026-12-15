"""blender -b --python astra_compare_compose.py -- <out.png> <tile> <views,csv> <col1> <col2> ...
Each col is <dir>|<tag>|<pass>. Rows = views. Grid of tiles (nearest resample)."""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]; OUT, T, VIEWS, COLS = a[0], int(a[1]), a[2].split(","), [c.split("|") for c in a[3:]]
def load(p):
    im = bpy.data.images.load(p); w, h = im.size; x = np.array(im.pixels[:], np.float32).reshape(h, w, 4); bpy.data.images.remove(im)
    ys = (np.arange(T) * h / T).astype(int); xs = (np.arange(T) * w / T).astype(int); return x[ys][:, xs]
rows = [np.concatenate([load("%s/%s_%s_%s.png" % (d, t, p, v)) for d, t, p in COLS], 1) for v in VIEWS]
S = np.concatenate(rows[::-1], 0); S[..., 3] = 1
img = bpy.data.images.new("cmp", S.shape[1], S.shape[0]); img.pixels = S.ravel(); img.filepath_raw = OUT; img.file_format = "PNG"; img.save()
