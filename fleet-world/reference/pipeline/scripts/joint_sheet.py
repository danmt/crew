import sys, json, os
from PIL import Image, ImageDraw
d = sys.argv[1]; T = json.load(open(os.path.join(d, "tests.json")))
R = Image.open(os.path.join(d, "t00_v0.png")).size[0]
per = 4  # tests per row → 12 images per row
rows = (len(T) + per - 1) // per
for page in range(0, rows, 3):
    sheet = Image.new("RGB", (R * 3 * per, R * 3), (20, 20, 20)); dr = ImageDraw.Draw(sheet)
    for r in range(3):
        for k in range(per):
            ti = (page + r) * per + k
            if ti >= len(T): continue
            for v in range(3):
                im = Image.open(os.path.join(d, f"t{ti:02d}_v{v}.png")).convert("RGB")
                sheet.paste(im, ((k * 3 + v) * R, r * R))
            dr.rectangle([(k * 3 * R, r * R), (k * 3 * R + 150, r * R + 16)], fill=(0, 0, 0))
            dr.text((k * 3 * R + 3, r * R + 2), f"{ti}:{T[ti][0]} {T[ti][1]}{T[ti][2]}", fill=(255, 255, 0))
    sheet.save(os.path.join(d, f"sheet_{page//3}.png"))
    print(os.path.join(d, f"sheet_{page//3}.png"))
