"""Blender: lay the outline of the model over a side photo and measure how well they agree.

    python run_blender.py match_photo.py -- --scene Wren/Wren.blend --photo ref.png --pairs pairs.json --out Wren/match.png

pairs.json names two or more points that are easy to find on both. Photo pixels count from the top left corner:

    {"points": [{"label": "trigger", "gun_xz": [-2.1, -7.4], "photo_xy": [812, 540]},
                {"label": "muzzle",  "gun_xz": [51.2, -1.9], "photo_xy": [96, 402]}]}

Works with a side view on a plain background or a cut-out PNG. Green is shared, red is only in the photo, blue only in the model.
The score is the shared area divided by the whole area. It is a guide for the outline and says nothing about depth.
"""
import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig
from patches import patches, write_png
from score_shape import parts


def outline(photo, limit):
    im = bpy.data.images.load(str(photo.resolve())); im.colorspace_settings.name = 'Non-Color'; W, H = im.size; a = np.empty(W*H*im.channels, np.float32); im.pixels.foreach_get(a); a = a.reshape(H, W, im.channels)[::-1]; rgb = a[..., :3]
    if im.channels == 4 and (a[..., 3] < .5).mean() > .05:
        m = a[..., 3] > .5
    else:
        k = max(4, H//100); rim = np.concatenate([rgb[:k].reshape(-1, 3), rgb[-k:].reshape(-1, 3), rgb[:, :k].reshape(-1, 3), rgb[:, -k:].reshape(-1, 3)]); m = np.abs(rgb-np.median(rim, 0)).max(-1) > limit
    n, lab, st = patches(m); m = np.isin(lab, np.flatnonzero(st[:, 4] > .002*W*H)) & m                    # specks go
    n, lab, st = patches(~m); return rgb, m | (np.isin(lab, np.flatnonzero(st[:, 4] < .0004*W*H)) & ~m)     # so do pinholes


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('--scene', type=Path, required=True); p.add_argument('--photo', type=Path, required=True); p.add_argument('--pairs', type=Path, required=True); p.add_argument('--out', type=Path, required=True); p.add_argument('--limit', type=float, default=.12, help='how far a color must be from the background'); p.add_argument('--rig', type=Path)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:]); points = json.loads(a.pairs.read_text(encoding='utf-8-sig'))['points']; rgb, mask = outline(a.photo, a.limit)
    g, q = np.array([r['gun_xz'] for r in points], float), np.array([r['photo_xy'] for r in points], float)
    if len(points) < 2:
        raise SystemExit('Name at least two points')
    # one scale, one turn, one shift, mirrored when the muzzle points left
    best = None
    for flip in (1, -1):
        z = g[:, 0]*flip-1j*g[:, 1]; t = q[:, 0]+1j*q[:, 1]; zc, tc = z.mean(), t.mean(); k = (np.conj(z-zc)@(t-tc))/(np.abs(z-zc)**2).sum(); err = np.abs((z-zc)*k+tc-t)
        tilt = abs(np.degrees(np.angle(k)))
        if best is None or (round(err.max(), 1), tilt) < (round(best[0].max(), 1), best[5]):
            best = (err, flip, k, zc, tc, tilt)
    err, flip, k, zc, tc, tilt = best; bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()), use_scripts=False); rows, _ = parts(rig.load(a.rig)); H, W = mask.shape; model = np.zeros((H, W), bool)
    for _, co, tri in rows:
        z = ((co[:, 0]*flip-1j*co[:, 2])-zc)*k+tc; P = np.stack([z.real, z.imag], -1)[tri]; lo, hi = np.floor(P.min(1)).astype(int), np.ceil(P.max(1)).astype(int)
        for T, (x0, y0), (x1, y1) in zip(P, lo, hi):
            x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W-1), min(y1, H-1); (ax, ay), (bx, by), (cx, cy) = T; d = (bx-ax)*(cy-ay)-(cx-ax)*(by-ay)
            if x1 < x0 or y1 < y0 or abs(d) < 1e-9:
                continue
            X, Y = np.arange(x0, x1+1)[None]+.5, np.arange(y0, y1+1)[:, None]+.5; u = ((X-ax)*(cy-ay)-(cx-ax)*(Y-ay))/d; v = ((bx-ax)*(Y-ay)-(X-ax)*(by-ay))/d; model[y0:y1+1, x0:x1+1] |= (u >= 0) & (v >= 0) & (u+v <= 1)
    both, score = mask & model, (mask & model).sum()/max((mask | model).sum(), 1); img = rgb*.55+.35
    for m, c in ((both, (.25, .75, .35)), (mask & ~model, (.90, .20, .18)), (model & ~mask, (.20, .42, .95))):
        img[m] = .5*img[m]+.5*np.array(c)
    miss = ', '.join('%s %.0f px' % (r.get('label', i+1), v) for i, (r, v) in enumerate(zip(points, err)))
    write_png(a.out, (img.clip(0, 1)*255).astype(np.uint8)); print(f'OUTLINE {score*100:.0f} % shared. Points miss by {miss}. {abs(k):.1f} photo pixels per cm -> {a.out}')


if __name__ == '__main__':
    main()
