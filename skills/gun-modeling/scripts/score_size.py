"""Blender: the size gate. Does the gun look strong in the player's hands, or like a toy?

    python run_blender.py score_size.py -- --scene Wren/Wren.blend --recipe Wren/Wren.py
    python run_blender.py score_size.py -- --scene Gun.blend --kind rifle

A gun can be true to scale and still look thin, because the player sees it from behind. This looks through the player's camera
(hip and fov in rig.json) and finds the largest circle that fits into the gun in the front, middle and near third of the picture.
Scope, belt, pouch and bipod do not count, so name those parts honestly. Arms in the scene hide what they hide in the game.
PASS or FAIL, exit code 0 or 2. Size.json beside the scene keeps the numbers.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig
from render_views import Studio, cycles, gun_meshes, player_eye
from score_shape import parts
from shape_plan import KINDS, NEAR, SPANS

EXTRA = re.compile(r'(?i)scope|optic|lens|sight|mount|riser|turret|reticle|belt|pouch|cloth|link|round|cartridge|bipod')
W, H = 640, 400


def extra(name):
    return bool(EXTRA.search(name.replace('SightPaint', '')))       # a surface name says nothing about the part


def flat(name, color):
    m = bpy.data.materials.new(name); t = m.node_tree; t.nodes.clear(); e = t.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value = (*color, 1)
    t.links.new(e.outputs[0], t.nodes.new('ShaderNodeOutputMaterial').inputs[0])
    return m


def picture():
    sc = bpy.context.scene; path = Path(bpy.app.tempdir)/'size.png'; s = sc.render.image_settings; s.file_format, s.color_mode, s.color_depth = 'PNG', 'RGBA', '8'; sc.render.filepath = str(path); bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(str(path)); im.colorspace_settings.name = 'Non-Color'; a = np.empty(W*H*4, np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im)
    return a.reshape(H, W, 4)[::-1, :, :3] > .5


def radius(mask):
    """Distance in pixels from each pixel to the nearest one outside the mask."""
    h, w = mask.shape; far = h+w; up = np.zeros((h, w)); run = np.full(w, float(far))
    for y in range(h):
        run = np.where(mask[y], run+1, 0); up[y] = run
    run = np.full(w, float(far))
    for y in range(h-1, -1, -1):
        run = np.where(mask[y], run+1, 0); up[y] = np.minimum(up[y], run)
    best = up**2; most = int(min(best.max()**.5, w))+1
    for k in range(1, most+1):
        best[:, k:] = np.minimum(best[:, k:], up[:, :-k]**2+k*k); best[:, :-k] = np.minimum(best[:, :-k], up[:, k:]**2+k*k)
    return np.sqrt(best)


def widths(rows):
    """Width in cm of receiver, front and stock: the middle one of 2 cm slices, so one knob does not count."""
    P = []
    for name, co, tri in rows:
        if not extra(name):
            a, b, c = (co[tri[:, i]] for i in range(3)); n = np.clip((np.linalg.norm(np.cross(b-a, c-a), axis=1)*20).astype(int), 1, 300); i = np.repeat(np.arange(len(tri)), n)
            r = np.random.default_rng(1).random((len(i), 2)); f = r.sum(1) > 1; r[f] = 1-r[f]; P.append(a[i]+(b-a)[i]*r[:, :1]+(c-a)[i]*r[:, 1:])
    p = np.concatenate(P); out = {}
    for name, (x0, x1) in SPANS.items():
        q = p[(p[:, 2] > (-9 if name == 'stock' else -5)) & (p[:, 2] < 4.2)]; got = []
        for x in range(x0, x1, 2):
            y = q[(q[:, 0] >= x) & (q[:, 0] < x+2), 1]
            if len(y) > 40:
                got.append(np.percentile(y, 98.5)-np.percentile(y, 1.5))
        out[name] = round(float(np.median(got)), 1) if got else 0.
    out['length'] = round(float(np.ptp(p[:, 0])), 1)
    return out


def measure(R):
    sc = bpy.context.scene; arm = sc.objects.get(R['armature']); rows, _ = parts(R); r = widths(rows); guns = gun_meshes(R)
    if arm:
        arm.data.pose_position = 'POSE'
    studio = Studio(W); sc.render.resolution_y = H; cam = studio.cam.data; cam.type = 'PERSP'; cam.angle = math.radians(R['fov']); studio.aim(*player_eye(R, arm))
    sc.world.node_tree.nodes['Background'].inputs[1].default_value = 0; sc.view_settings.look = 'None'; sc.view_settings.view_transform = 'Raw'; sc.view_settings.exposure = 0
    look = dict(body=flat('body', (1, 0, 0)), extra=flat('extra', (0, 1, 0)), hand=flat('hand', (0, 0, 1))); kinds = dict(body=[], extra=[], hand=[])
    for o in sc.objects:
        if o.type == 'MESH' and not o.hide_render:
            k = 'extra' if o in guns and extra(o.name) else 'body' if o in guns else 'hand'; kinds[k].append(o); o.data.materials.clear(); o.data.materials.append(look[k])
    seen = picture(); body, more = seen[..., 0], seen[..., 1]
    for o in kinds['extra']+kinds['hand']:
        o.hide_render = True
    bare = picture()[..., 0]
    if not bare.any():
        raise SystemExit('The gun is not in the picture. Check hip in rig.json, and that the muzzle points toward +X')
    disc = radius(np.vstack([bare, np.repeat(bare[-1:], 120, 0)]))[:H]*200/W; top = int(np.nonzero(bare.any(1))[0][0])       # the gun goes on below the picture
    r['circle'] = [round(float(disc[int(top+(H-top)*a):int(top+(H-top)*b)].max()), 1) for a, b in ((.1, .4), (.4, .7), (.7, 1.))]
    y, x = np.ogrid[:H, :W]; r['share'] = round(100*float(body.mean()), 1); r['hands'] = bool(kinds['hand'])
    r['aim_free'] = not bool((((x-W/2)**2+(y-H/2)**2 < (.022*W)**2) & (body | more)).any())
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('--scene', type=Path, required=True); p.add_argument('--recipe', type=Path); p.add_argument('--kind', choices=KINDS); p.add_argument('--rig', type=Path)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:]); R = rig.load(a.rig); kind = a.kind
    if not kind and a.recipe:
        found = re.search(r"^KIND = '(\w+)'", a.recipe.read_text(encoding='utf8'), re.M); kind = found and found[1]
    if kind not in KINDS:
        raise SystemExit(f"Say what the gun is: --kind {', '.join(KINDS)}, or KIND = 'carbine' in the recipe")
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()), use_scripts=False); cycles(bpy.context.scene, 4); r = measure(R); goal = KINDS[kind]; missed = []
    print(f"\nSIZE GATE  {a.scene.stem} as {kind}")
    rows = [(f'{n} width, cm', r[n], goal.get(n)) for n in SPANS]+[(f'circle, {n}, %', v, g) for n, v, g in zip(('front third', 'middle third', 'near third'), r['circle'], goal['screen'])]+[('share of the picture, %', r['share'], goal['screen'][3])]
    for title, v, g in rows:
        ok = g is None or v >= g*NEAR; print(f"  {title:26} {v:6.1f}  {'' if g is None else f'goal {g:g} or more':18} {'' if g is None else 'ok' if ok else 'MISSED'}"); ok or missed.append(title)
    lo, hi = goal['length']; ok = lo*.92 <= r['length'] <= hi*1.08; print(f"  {'length, cm':26} {r['length']:6.1f}  {f'goal {lo} to {hi}':18} {'ok' if ok else 'MISSED'}"); ok or missed.append('length')
    print(f"  {'crosshair free':26} {'yes' if r['aim_free'] else 'no':>6}  {'':18} {'ok' if r['aim_free'] else 'MISSED'}"); r['aim_free'] or missed.append('crosshair free')
    if not r['hands']:
        print('  No arms in the scene: with hands on the gun its share of the picture will be smaller.')
    r.update(kind=kind, passed=not missed, missed=missed); a.scene.with_name('Size.json').write_text(json.dumps(r, indent=1), encoding='utf8')
    print('PASS' if not missed else 'FAIL: '+', '.join(missed), flush=True); sys.exit(2 if missed else 0)


if __name__ == '__main__':
    main()
