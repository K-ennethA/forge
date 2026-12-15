"""blender -b --python astra_lookdev_compose.py -- <render_dir> <out.png> <tag> <tile> [passes,csv] [views,csv]
Contact sheet: rows = views, cols = passes, from <tag>_<pass>_<view>.png (small renders are upscaled nearest)."""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]; R, OUT, TAG, T = a[0], a[1], a[2], int(a[3])
PASSES = a[4].split(",") if len(a) > 4 else ["studio", "game"]
VIEWS = a[5].split(",") if len(a) > 5 else ["front", "side", "back", "q34", "dd_close", "conquest_top"]
def load(p):
    im = bpy.data.images.load(p); w, h = im.size; x = np.array(im.pixels[:], np.float32).reshape(h, w, 4); bpy.data.images.remove(im)
    ys = (np.arange(T) * h / T).astype(int); xs = (np.arange(T) * w / T).astype(int); return x[ys][:, xs]
rows = [np.concatenate([load("%s/%s_%s_%s.png" % (R, TAG, p, v)) for p in PASSES], 1) for v in VIEWS]
S = np.concatenate(rows[::-1], 0)
img = bpy.data.images.new("sheet", S.shape[1], S.shape[0]); img.pixels = S.ravel(); img.filepath_raw = OUT; img.file_format = "PNG"; img.save()
