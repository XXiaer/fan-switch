# -*- coding: utf-8 -*-
"""生成托盘图标：三叶风扇，极简灰阶"""
import math
from PIL import Image, ImageDraw, ImageChops, ImageFilter

BASE = 1024


def glyph_mask(scale=1.0):
    """返回灰度蒙版：三叶风扇 + 中心轴"""
    img = Image.new('L', (BASE, BASE), 0)
    d = ImageDraw.Draw(img)
    cx = cy = BASE / 2
    R = BASE * 0.455 * scale
    r_hub = BASE * 0.105 * scale
    r_in = BASE * 0.155 * scale
    span = 94

    for k in range(3):
        base = -90 + k * 120
        a0, a1 = base - span / 2, base + span / 2
        steps = 64
        outer, inner = [], []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            outer.append((cx + R * math.cos(a), cy + R * math.sin(a)))
            t = i / steps
            bulge = math.sin(math.pi * t) ** 0.65
            ri = r_in + (R * 0.30 - r_in) * bulge
            inner.append((cx + ri * math.cos(a), cy + ri * math.sin(a)))
        d.polygon(outer + inner[::-1], fill=255)

    d.ellipse([cx - r_hub, cy - r_hub, cx + r_hub, cy + r_hub], fill=255)
    return img


def colorize(mask, rgb):
    img = Image.new('RGBA', mask.size, rgb + (0,))
    img.putalpha(mask)
    return img


def make_filled(rgb):
    return colorize(glyph_mask(1.0), rgb)


def make_outline(rgb, erode=31, tmp=256):
    """腐蚀法做等宽描边，保留叶片轮廓"""
    mask = glyph_mask(1.0).resize((tmp, tmp), Image.LANCZOS)
    eroded = mask.filter(ImageFilter.MinFilter(erode))
    ring = ImageChops.subtract(mask, eroded)
    ring = ring.resize((BASE, BASE), Image.LANCZOS)
    return colorize(ring, rgb)


def save(img, path):
    sizes = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40),
             (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(path, format='ICO', sizes=sizes)
    print('saved', path)


save(make_outline((168, 174, 182)), r'F:\ai-projects\fan-switch\icons\fan_off.ico')
save(make_filled((255, 255, 255)), r'F:\ai-projects\fan-switch\icons\fan_on.ico')

# 预览
for name, im in [('fan_off', make_outline((168, 174, 182))),
                 ('fan_on', make_filled((255, 255, 255)))]:
    prev = Image.new('RGBA', (860, 200), (28, 28, 30, 255))
    x = 10
    for s in [16, 20, 24, 32, 48, 64, 128]:
        prev.alpha_composite(im.resize((s, s), Image.LANCZOS), (x, 100 - s // 2))
        x += s + 20
    prev.save(r'F:\ai-projects\fan-switch\preview_%s.png' % name)
print('previews saved')
