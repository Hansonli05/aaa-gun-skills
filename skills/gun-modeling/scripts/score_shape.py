"""Blender: the shape gate. How much depth does the side have that the player looks at?

    python run_blender.py score_shape.py -- --scene Wren/Wren.blend

It draws the left side (+Y) as a depth map with 20 pixels per cm and counts: the share of the largest flat planes, the depth
levels that fill 1 % or more, and faces that lie folded back over their neighbour. PASS or FAIL, exit code 0 or 2.
Score.json beside the scene keeps the numbers and names the planes to break up next.
"""
import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig
from patches import patches

S = 20
LIMITS = [('Largest flat plane', 'largest_flat_share', '<', .15, '%'), ('Three largest planes', 'three_largest_share', '<', .30, '%'),
          ('Depth levels', 'levels', '>', 13, ''), ('Folded faces', 'folded_faces', '<', 1, '')]
PISTOL_LEVELS = 9                       # a slide has no room for more


def parts(R):
    """Visible rigid meshes in the rest pose: (name, points, triangles)."""
    arm = bpy.context.scene.objects.get(R['armature'])
    if arm:
        arm.data.pose_position = 'REST'; bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get(); out = []
    for ob in bpy.context.scene.objects:
        if ob.type != 'MESH' or ob.name in R['skin'] or ob.hide_render or ob.get('spare'):
            continue
        ev = ob.evaluated_get(dg); me = ev.to_mesh(); me.calc_loop_triangles()
        co = np.empty(len(me.vertices)*3, np.float32); me.vertices.foreach_get('co', co); tri = np.empty(len(me.loop_triangles)*3, np.int32); me.loop_triangles.foreach_get('vertices', tri)
        w = np.array(ob.matrix_world); co = co.reshape(-1, 3)@w[:3, :3].T+w[:3, 3]; ev.to_mesh_clear()
        if len(tri) and np.ptp(co, axis=0).max() > .1:
            out.append((ob.name, co.astype(float), tri.reshape(-1, 3)))
    at = np.array(arm.matrix_world@arm.data.bones[R['bones']['trigger']].head_local) if arm and R['bones']['trigger'] in arm.data.bones else None
    return out, at


def folded(co, tri):
    a, b, c = (co[tri[:, i]] for i in range(3)); n = np.cross(b-a, c-a); size = np.linalg.norm(n, axis=1); n /= np.maximum(size, 1e-12)[:, None]; area = size/2
    e = np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1); f = np.tile(np.arange(len(tri)), 3)
    key = e[:, 0].astype(np.int64)*(int(tri.max())+1)+e[:, 1]; o = np.argsort(key, kind='stable'); key, f = key[o], f[o]
    first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]]); pair = first[np.diff(np.r_[first, len(key)]) == 2]
    x, y = f[pair], f[pair+1]; bad = (n[x]*n[y]).sum(1) < -.9
    hit = np.unique(np.where(area[x] <= area[y], x, y)[bad])
    return hit[area[hit] > 1e-5], area


def depth(T, own, mid, wx, wz):
    """z-buffer from +Y: depth, how squarely a face looks at the viewer, owner."""
    x, z, y = (T[..., 0]-(mid[0]-wx/2))*S, ((mid[2]+wz/2)-T[..., 2])*S, T[..., 1]; W, H = int(wx*S), int(wz*S)
    Z, N, O = np.full((H, W), -1e9), np.zeros((H, W)), np.zeros((H, W), int)
    n = np.cross(T[:, 1]-T[:, 0], T[:, 2]-T[:, 0]); n /= np.linalg.norm(n, axis=1, keepdims=True)+1e-12
    x0, x1 = np.ceil(x.min(1)-.5).astype(int).clip(0), np.floor(x.max(1)-.5).astype(int).clip(max=W-1)
    z0, z1 = np.ceil(z.min(1)-.5).astype(int).clip(0), np.floor(z.max(1)-.5).astype(int).clip(max=H-1)
    det = (x[:, 1]-x[:, 0])*(z[:, 2]-z[:, 0])-(x[:, 2]-x[:, 0])*(z[:, 1]-z[:, 0])
    for i in np.flatnonzero((x1 >= x0) & (z1 >= z0) & (np.abs(det) > 1e-9)):
        X, Y = np.arange(x0[i], x1[i]+1)[None]+.5, np.arange(z0[i], z1[i]+1)[:, None]+.5
        b1 = ((X-x[i, 0])*(z[i, 2]-z[i, 0])-(x[i, 2]-x[i, 0])*(Y-z[i, 0]))/det[i]
        b2 = ((x[i, 1]-x[i, 0])*(Y-z[i, 0])-(X-x[i, 0])*(z[i, 1]-z[i, 0]))/det[i]
        d = y[i, 0]+b1*(y[i, 1]-y[i, 0])+b2*(y[i, 2]-y[i, 0]); s = (slice(z0[i], z1[i]+1), slice(x0[i], x1[i]+1))
        m = (b1 >= -1e-6) & (b2 >= -1e-6) & (b1+b2 <= 1+1e-6) & (d > Z[s])
        Z[s][m] = d[m]; N[s][m] = abs(n[i, 1]); O[s][m] = own[i]
    return Z, N, O


def measure(R):
    rows, trig = parts(R)
    if not rows:
        raise SystemExit('No weapon meshes in this scene. Are they listed under skin in the rig config?')
    T, own, turned = [], [], []
    for i, (name, co, tri) in enumerate(rows):
        hit, area = folded(co, tri); T.append(co[tri]); own += [i]*len(tri)
        if len(hit):
            turned.append(dict(part=name, faces=len(hit), mm2=round(float(area[hit].sum()*100), 2), at=[round(float(v), 2) for v in co[tri[hit[area[hit].argmax()]]].mean(0)]))
    T, own, names = np.concatenate(T), np.array(own), [r[0] for r in rows]
    pistol = np.ptp(T[..., 0]) < 26; wx, wz = (20, 11.25) if pistol else (34, 19.1)
    if trig is None:
        trig = np.array([T[..., 0].mean(), 0, T[..., 2].mean()])
    mid = trig+((1, 0, 3) if pistol else (3, 0, 3)); Z, N, O = depth(T, own, mid, wx, wz)
    M = Z > -1e8; face = M & (N > .985); lv = np.round(Z/.04).astype(int); seen = max(int(M.sum()), 1); sizes, planes = [], []
    for v in np.unique(lv[face]):
        n, lab, st = patches((lv == v) & face); sizes += [int(a) for a in st[1:, 4] if a > 4]
        for j in np.flatnonzero(st[1:, 4] > .02*seen)+1:
            a, b, w, h, area = st[j]
            planes.append(dict(share=round(area/seen, 3), part=names[np.bincount(O[lab == j]).argmax()], y=round(float(v)*.04, 2), x=[round(float(q/S+mid[0]-wx/2), 1) for q in (a, a+w)], z=[round(float(mid[2]+wz/2-q/S), 1) for q in (b+h, b)]))
    sizes = sorted(sizes, reverse=True) or [0]; _, count = np.unique(np.round(Z[M]/.1).astype(int), return_counts=True)
    return dict(pistol=bool(pistol), triangles=len(T), seen_cm2=round(seen/S/S, 1), largest_flat_share=round(sizes[0]/seen, 3), three_largest_share=round(sum(sizes[:3])/seen, 3), levels=int((count > .01*seen).sum()),
                folded_faces=sum(q['faces'] for q in turned), folded=sorted(turned, key=lambda q: -q['mm2']), planes=sorted(planes, key=lambda p: -p['share'])[:6])


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--scene', type=Path, required=True); p.add_argument('--out', type=Path); p.add_argument('--rig', type=Path)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:]); R = rig.load(a.rig)
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()), use_scripts=False)
    r = measure(R); missed = []
    print(f"\nSHAPE GATE  {a.scene.stem}  {r['triangles']} triangles")
    for title, key, sign, limit, unit in LIMITS:
        limit = PISTOL_LEVELS if key == 'levels' and r['pistol'] else limit
        ok = r[key] < limit if sign == '<' else r[key] > limit; k = 100 if unit else 1
        print(f"  {title:22} {r[key]*k:6.0f} {unit:1}  goal {'none' if key == 'folded_faces' else f'{sign} {limit*k:g} {unit}':8} {'ok' if ok else 'MISSED'}")
        ok or missed.append(title)
    if missed:
        for q in r['planes'][:3]:
            print(f"  Break up {q['part']}: {q['share']*100:.0f} % at x {q['x'][0]} to {q['x'][1]}, z {q['z'][0]} to {q['z'][1]}")
        for q in r['folded'][:5]:
            print(f"  Folded: {q['part']}, {q['faces']} faces near {q['at']}")
    r.update(passed=not missed, missed=missed); (a.out or a.scene.with_name('Score.json')).write_text(json.dumps(r, indent=1), encoding='utf8')
    print('PASS' if not missed else 'FAIL: '+', '.join(missed), flush=True)
    sys.exit(2 if missed else 0)


if __name__ == '__main__':
    main()
