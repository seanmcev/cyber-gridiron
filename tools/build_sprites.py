#!/usr/bin/env python3
"""Build the Cyber Gridiron sprite atlases.

Input : three 4x2 source sheets (human / cyborg / robot), teal or orange uniforms.
Output: sprites/<species>_<team>.webp  (8 frames, uniform cells, feet bottom-aligned)
        sprites/meta.json              (per-sheet frame metadata, also inlined into index.html)

Usage: build_sprites.py HUMAN.png CYBORG.png ROBOT.png [outdir]
Needs: pillow numpy scipy
"""
import json, sys, os
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

SRC = dict(zip(('human', 'cyborg', 'robot'), sys.argv[1:4]))
OUT = sys.argv[4] if len(sys.argv) > 4 else 'sprites'
os.makedirs(OUT, exist_ok=True)


def rgb2hsv(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    d = mx - mn
    h = np.zeros_like(mx)
    m = d > 1e-6
    rc = m & (mx == r)
    gc = m & (mx == g) & ~rc
    bc = m & ~rc & ~gc
    h[rc] = ((g - b)[rc] / d[rc]) % 6
    h[gc] = (b - r)[gc] / d[gc] + 2
    h[bc] = (r - g)[bc] / d[bc] + 4
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0)
    return h * 60, s, mx


def hsv2rgb(h, s, v):
    h = (h % 360) / 60
    i = np.floor(h).astype(int) % 6
    f = h - np.floor(h)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    out = np.zeros(h.shape + (3,))
    for k, (r, g, b) in enumerate([(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)]):
        m = i == k
        out[m, 0], out[m, 1], out[m, 2] = r[m], g[m], b[m]
    return out


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# team target hues (degrees)
TEAM_HUE = {'blue': 218, 'red': 357}


def recolor(img, species, team):
    a = np.asarray(img).astype(np.float64) / 255
    rgb, al = a[..., :3], a[..., 3]
    h, s, v = rgb2hsv(rgb)
    tgt = TEAM_HUE[team]
    if species == 'robot':
        # orange armour / visor (hue ~5-50, saturated) -> team colour
        m = ((h > 3) & (h < 55) & (s > .45) & (v > .25)).astype(float)
        w = ndi.gaussian_filter(m, .6) * m  # keep the edge tidy
        nh = tgt + (h - 25) * .35
    else:
        # teal / navy uniform family (hue 150-260) -> team colour
        m = ((h > 150) & (h < 260) & (s > .28)).astype(float)
        w = ndi.gaussian_filter(m, .6) * m
        nh = tgt + (h - 192) * .45
    ns, nv = s.copy(), v.copy()
    if team == 'red':
        # push saturation up on the bright jersey so it reads red, not salmon
        ns = np.where(m > 0, np.clip(s * 1.08 + .08 * smooth(v, .4, .8), 0, 1), s)
    else:
        ns = np.where(m > 0, np.clip(s * 1.05, 0, 1), s)
    rec = hsv2rgb(nh, ns, nv)
    out = rgb * (1 - w[..., None]) + rec * w[..., None]
    res = np.dstack([out, al])
    return Image.fromarray((np.clip(res, 0, 1) * 255 + .5).astype(np.uint8), 'RGBA'), m


MASKS = {}


def slice_frames(img):
    a = np.asarray(img)
    al = a[..., 3] > 24
    mid = img.size[1] / 2
    # shrink the join radius until the sheet separates into a clean 4 + 4 grid
    for it in (7, 5, 4, 3, 2, 1):
        lab, n = ndi.label(ndi.binary_dilation(al, iterations=it))
        objs = ndi.find_objects(lab)
        sizes = ndi.sum(al, lab, range(1, n + 1))
        keep = sorted(np.argsort(sizes)[-8:])
        boxes = []
        for k in keep:
            sl = objs[k]
            sub = (lab[sl] == k + 1) & al[sl]
            ys, xs = np.where(sub)
            boxes.append((int(sl[1].start + xs.min()), int(sl[0].start + ys.min()),
                          int(sl[1].start + xs.max() + 1), int(sl[0].start + ys.max() + 1)))
            MASKS[boxes[-1]] = lab == k + 1
        top = sorted([b for b in boxes if (b[1] + b[3]) / 2 < mid], key=lambda b: b[0])
        bot = sorted([b for b in boxes if (b[1] + b[3]) / 2 >= mid], key=lambda b: b[0])
        small = min(sizes[keep]) < .25 * np.median(sizes[keep])
        if len(top) == 4 and len(bot) == 4 and not small:
            print('  sliced with dilation', it)
            return top + bot
    raise SystemExit('could not split sheet into 4+4 frames')


def lean(mask):
    ys, xs = np.where(mask)
    h = ys.max() - ys.min() + 1
    hi = xs[ys < ys.min() + h * .2].mean()
    lo = xs[ys > ys.max() - h * .15].mean()
    return float(hi - lo)


meta = {}
for sp, path in SRC.items():
    src = Image.open(path).convert('RGBA')
    boxes = slice_frames(src)
    # jersey mask measured on the *source* (teal), used to place the back number
    base = {}
    for team in ('blue', 'red'):
        rec, m = recolor(src, sp, team)
        base[team] = (rec, m)
    cw = max(b[2] - b[0] for b in boxes) + 4
    ch = max(b[3] - b[1] for b in boxes) + 4
    frames = []
    for i, b in enumerate(boxes):
        fr = dict(w=int(b[2] - b[0]), h=int(b[3] - b[1]))
        al = np.asarray(src)[b[1]:b[3], b[0]:b[2], 3] > 24
        fr['lean'] = round(float(lean(al)), 1)
        if sp != 'robot':
            m = base['blue'][1][b[1]:b[3], b[0]:b[2]] > 0
            # bright jersey only (exclude dark pants): top 62% of the figure
            vv = np.asarray(src)[b[1]:b[3], b[0]:b[2], :3].max(-1) > 110
            yy, xx = np.where(m & vv & (np.arange(m.shape[0])[:, None] < m.shape[0] * .62))
            if len(xx) > 200:
                fr['nx'] = round(float(np.median(xx)) + (cw - fr['w']) / 2 - cw / 2, 1)  # px from cell centre
                fr['ny'] = round(float(np.median(yy)) - fr['h'], 1)  # px from the feet (negative = up)
                fr['nw'] = int(np.percentile(xx, 95) - np.percentile(xx, 5))
        frames.append(fr)
    meta[sp] = dict(cw=int(cw), ch=int(ch), ref=int(frames[0]['h']), frames=frames)
    for team, (rec, _m) in base.items():
        atlas = Image.new('RGBA', (cw * 4, ch * 2), (0, 0, 0, 0))
        for i, b in enumerate(boxes):
            crop = rec.crop(b)
            own = MASKS[b][b[1]:b[3], b[0]:b[2]]  # drop pixels that belong to a neighbouring frame
            ca = np.asarray(crop).copy(); ca[~own, 3] = 0
            crop = Image.fromarray(ca, 'RGBA')
            ox = (i % 4) * cw + (cw - crop.width) // 2
            oy = (i // 4) * ch + (ch - crop.height)
            atlas.paste(crop, (ox, oy))
        atlas.save(f'{OUT}/{sp}_{team}.webp', 'WEBP', quality=86, method=6, alpha_quality=90)
    print(sp, 'cell', cw, 'x', ch, 'ref', frames[0]['h'])
    for i, f in enumerate(frames):
        print('  ', i, f)

json.dump(meta, open(f'{OUT}/meta.json', 'w'), separators=(',', ':'))
print('wrote', OUT)
