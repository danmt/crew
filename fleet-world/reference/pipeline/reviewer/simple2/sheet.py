import sys
from PIL import Image
T = sys.argv[1]; names = ["v0", "v1", "v2", "v3", "head", "Walk", "Working", "Death"]
ims = [Image.open(f"{T}_{n}.png").convert("RGB") for n in names]
c = Image.new("RGB", (520 * 4, 1040))
for i, im in enumerate(ims): c.paste(im, (520 * (i % 4), 520 * (i // 4)))
c.save(f"{T}_sheet.png")
