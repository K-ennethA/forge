"""blender -b --python frames_to_video.py -- <frames_dir> <prefix> <out.mp4> <fps>
Image sequence <prefix>####.png -> H.264 MP4 through the sequencer (no ffmpeg on this machine)."""
import bpy, sys, os, glob
a = sys.argv[sys.argv.index("--") + 1:]
D, pre, out, fps = a[0], a[1], a[2], int(a[3])
fs = sorted(glob.glob(os.path.join(D, pre + "[0-9][0-9][0-9][0-9].png")))
sc = bpy.context.scene; sc.render.fps = fps
img = bpy.data.images.load(fs[0]); W, H = img.size
sc.render.resolution_x, sc.render.resolution_y = W, H; sc.render.resolution_percentage = 100
se = sc.sequence_editor_create()
strips = se.strips if hasattr(se, "strips") else se.sequences
st = strips.new_image("seq", fs[0], 1, 1)
for f in fs[1:]:
    st.elements.append(os.path.basename(f))
sc.frame_start, sc.frame_end = 1, len(fs)
ims = sc.render.image_settings
ims.media_type = "VIDEO"; ims.file_format = "FFMPEG"
sc.render.ffmpeg.format = "MPEG4"; sc.render.ffmpeg.codec = "H264"; sc.render.ffmpeg.constant_rate_factor = "HIGH"
sc.render.filepath = out
bpy.ops.render.render(animation=True)
print("VIDEO", out, len(fs), "frames")
