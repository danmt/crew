# sheet.py out.png cols img1 img2 ... : tile screenshots
import sys
from PIL import Image
out, cols, fs = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
ims = [Image.open(f).convert("RGB") for f in fs]; w, h = ims[0].size
c = Image.new("RGB", (w * cols, h * ((len(ims) + cols - 1) // cols)))
for i, im in enumerate(ims): c.paste(im, (w * (i % cols), h * (i // cols)))
c.save(out)
