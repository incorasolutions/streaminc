"""Draws Streaminc's icon (the phone app's rounded play mark on navy) as a Windows .ico: python3 make_icon.py out.ico"""
import sys
from PIL import Image, ImageDraw

def draw(size: int) -> Image.Image:
    s = 4 * size                               # draw large, scale down (smooth edges)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.22), fill=(10, 21, 48, 255))   # Navy900
    # play mark (from logo_mark.xml, viewport 108) with the blue gradient, light top-left to deeper bottom-right
    pts = [(33, 30), (33, 78), (78, 54)]
    k = s / 108
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).polygon([(x * k, y * k) for x, y in pts], fill=255)
    grad = Image.new("RGBA", (s, s))
    a, b = (181, 205, 255), (90, 134, 230)
    gp = grad.load()
    for y in range(s):
        for x in range(0, s, 1):
            t = min(1.0, max(0.0, ((x + y) / (2 * s) - 0.28) / 0.45))
            gp[x, y] = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)) + (255,)
    img.paste(grad, (0, 0), mask)
    return img.resize((size, size), Image.LANCZOS)

big = draw(256)
big.save(sys.argv[1], sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
if len(sys.argv) > 2:
    big.save(sys.argv[2])   # optional PNG preview
