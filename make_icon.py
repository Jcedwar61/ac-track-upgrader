"""Draws app.ico: a racing line through grass on a rounded tile."""
from PIL import Image, ImageDraw, ImageFilter

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
# gradient tile
tile = Image.new("RGBA", (S, S))
td = ImageDraw.Draw(tile)
for y in range(S):
    t = y / S
    td.line([(0, y), (S, y)], fill=(int(24 + 20 * t), int(140 - 50 * t), int(84 - 30 * t), 255))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([40, 40, S - 40, S - 40], radius=220, fill=255)
img.paste(tile, (0, 0), mask)
d = ImageDraw.Draw(img)
# grass blades
import random
random.seed(4)
for _ in range(140):
    x = random.randint(110, S - 110); y = random.randint(560, S - 120)
    h = random.randint(40, 110)
    d.line([(x, y), (x + random.randint(-18, 18), y - h)], fill=(120, 220, 120, 200), width=10)
# track ribbon (S curve)
pts = []
for i in range(101):
    t = i / 100
    x = 150 + t * (S - 300)
    y = 700 - 380 * t + 170 * __import__("math").sin(t * 3.14159 * 2)
    pts.append((x, y))
d.line(pts, fill=(40, 44, 52, 255), width=150, joint="curve")
d.line(pts, fill=(255, 255, 255, 255), width=10, joint="curve")
# kerb stripes at the ends
for (x, y) in (pts[0], pts[-1]):
    d.ellipse([x - 75, y - 75, x + 75, y + 75], fill=(40, 44, 52, 255))
# sparkle = "upgrade"
cx, cy, r = S - 250, 250, 120
d.polygon([(cx, cy - r), (cx + 30, cy - 30), (cx + r, cy), (cx + 30, cy + 30), (cx, cy + r),
           (cx - 30, cy + 30), (cx - r, cy), (cx - 30, cy - 30)], fill=(255, 214, 64, 255))
img.save("app.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.resize((256, 256), Image.LANCZOS).save("app-preview.png")
