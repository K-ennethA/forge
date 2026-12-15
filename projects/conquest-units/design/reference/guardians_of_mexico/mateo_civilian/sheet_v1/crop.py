import sys
from PIL import Image
src, out = sys.argv[1], sys.argv[2]
im = Image.open(src)
print(im.size)
# civilian Mateo panels 1-2 of the activation strip (board is 1536x1024)
im.crop((628, 45, 1015, 300)).resize((774, 510), Image.LANCZOS).save(out + "/ref_mateo_civilian_panels.png")
im.crop((1188, 570, 1536, 800)).save(out + "/ref_concept_sketches.png")
