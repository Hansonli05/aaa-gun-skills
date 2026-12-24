"""Shape plan: the table SHAPE in a weapon recipe. It is checked before anything is modeled, and shape_kit.forms()
builds the parts from the same table. Needs numpy only.

    python shape_plan.py Wren/Wren.py          forecast in 2 seconds, before Blender starts

SHAPE = dict(
  parts=[   # what the side view consists of. y is half the width in cm. Later cuts belong to one part
    dict(name='receiver', surface=P, y=1.9, line=[(x, z, radius), ...]),            flat sided: body, handguard, guard
    dict(name='upper', surface=P, x=(-11, 14), section=[(y, z, radius), ...]),      one cross section along X, right half from top to bottom
    dict(name='barrel', surface=G, axis=-1.9, rows=[(x, radius), ...], bore=.45),   turned
    dict(name='stock', surface=R, power=3., rows=[(x, low, high, y), ...]),         rounded along X
    dict(name='grip', surface=R, along='Z', rows=[(z, back, front, y), ...])],      rounded along Z
  levels=[  # in the order of the work. mm counts from the outermost face of the part: -2 is 2 mm deep, +1 stands out
    dict(on='receiver', what='cover seat', mm=-1.6, line=[(x, z, radius), ...], side='LR'),
    dict(on='receiver', what='slots', mm=-4, line=pill(...), repeat=(4, 1.9))],     count and distance along X, or lines=[...]
  clear=[dict(what='left hand', box=(x0, x1, z0, z1), y=1.95)],                     gloves pass here: nothing stands out further
  view='rifle')                                                                     or 'pistol'
A part with a cross section ends square. For a slanted end cut it with a level of mm=-30 whose outline runs past the end.
A slope of more than 10 degrees is not a flat plane: a chamfer in a cross section breaks up a side better than any cut.
build=False keeps a part in the forecast when assemble() makes it with other shapes, like a rail.
A level above the ground it lies on is a raised pad, a level below it is a cut. side is L (the player's), R or LR.
"""
import numpy as np

import shape_kit as sk
from patches import patches, write_png

TRIGGER = (-2.14, -7.43)
VIEWS = {'rifle': (34, 19.1, (3, 3)), 'pistol': (20, 11.25, (1, 3))}          # same window as score_shape.py
LIMITS = dict(flat=.15, three=.30, levels=11, marks=5)                         # sights, guard and screws add the last two levels
S = 20                                                                         # pixels per cm, as in score_shape.py


def fail(text):
    raise ValueError(text)


def parts(plan):
    out, seen = [], set()
    for raw in plan['parts']:
        r = dict(raw); name = r.get('name') or fail('A part has no name')
        name in seen and fail(f'{name} is listed twice'); seen.add(name)
        r['kind'] = 'plate' if 'line' in r else 'bar' if 'section' in r else 'turned' if 'axis' in r else 'limb' if 'rows' in r else fail(f'{name} needs line, section or rows')
        if r['kind'] == 'plate':
            r.setdefault('edge', sk.EDGE); 'y' in r or fail(f'{name} needs y, half its width')
        elif r['kind'] == 'bar':
            r.setdefault('edge', sk.EDGE); r['y'] = max(q[0] for q in r['section'])
        else:
            r['y'] = max(row[1] if r['kind'] == 'turned' else row[3] for row in r['rows'])
        r.setdefault('surface', 'Parkerized'); out.append(r)
    return out


def body(r):
    """The uncut form of a part."""
    if r['kind'] == 'plate':
        return sk.plate(r['line'], -r['y'], r['y'], r['edge'])
    if r['kind'] == 'bar':
        return sk.plate(sk.mirrored(r['section']), *r['x'], r['edge'], 'X')
    if r['kind'] == 'turned':
        return sk.turned(r['rows'], r['axis'], bore=r.get('bore', 0.))
    return sk.limb(sk.smooth_rows(r['rows']), r.get('power', 2.6), r.get('along', 'X'))


class Grid:
    def __init__(s, x0, x1, z0, z1, res):
        s.res, s.x0, s.z1 = res, x0, z1
        s.x = x0+(np.arange(int((x1-x0)*res))+.5)/res; s.z = z1-(np.arange(int((z1-z0)*res))+.5)/res
        s.X, s.Z = np.meshgrid(s.x, s.z)

    def inside(s, line):
        """Pixels inside an outline, computed only where it lies."""
        out = np.zeros(s.X.shape, bool); p = np.asarray([q[:2] for q in line], float)
        i0, i1 = np.searchsorted(s.x, (p[:, 0].min(), p[:, 0].max())); j0, j1 = np.searchsorted(-s.z, (-p[:, 1].max(), -p[:, 1].min()))
        X, Z = s.X[j0:j1, i0:i1], s.Z[j0:j1, i0:i1]; m = np.zeros(X.shape, bool)
        for (ax, az), (bx, bz) in zip(p, np.roll(p, -1, 0)):
            if az != bz:
                m ^= ((az <= Z) != (bz <= Z)) & (X < ax+(Z-az)*(bx-ax)/(bz-az))
        out[j0:j1, i0:i1] = m
        return out


def surface(r, g):
    """Depth and flatness of an uncut part on a grid."""
    y = np.full(g.X.shape, -9.)
    if r['kind'] == 'plate':
        m = g.inside(sk.outline(r['line'])); y[m] = r['y']
        return y, m & g.inside(sk.outline(sk.grow(r['line'], -r['edge'])))
    if r['kind'] == 'bar':
        w = np.full(len(g.z), -1.); q = sk.outline(sk.mirrored(r['section']))
        for (ay, az), (by, bz) in edges(q):
            k = (min(az, bz) <= g.z) & (g.z < max(az, bz)); w[k] = np.maximum(w[k], ay+(g.z[k]-az)*(by-ay)/(bz-az) if az != bz else -1)
        m = (w[:, None] > 0) & (g.X > r['x'][0]) & (g.X < r['x'][1]); y[m] = np.broadcast_to(w[:, None], y.shape)[m]
    elif r['kind'] == 'turned':
        q = np.array([row[:2] for row in r['rows']], float); w = np.interp(g.x, q[:, 0], q[:, 1], -1, -1)[None]
        d = w*w-(g.Z-r['axis'])**2; m = (w > 0) & (d > 0); y[m] = np.sqrt(d[m])
    else:
        q = np.array(sk.smooth_rows(r['rows']), float); q = q[np.argsort(q[:, 0])]; up = r.get('along') == 'Z'
        at = g.z[:, None] if up else g.x[None]
        lo, hi, w = [np.interp(at, q[:, 0], q[:, i], -1, -1) if i == 3 else np.interp(at, q[:, 0], q[:, i]) for i in (1, 2, 3)]
        u = np.abs(((g.X if up else g.Z)-(lo+hi)/2)/np.maximum((hi-lo)/2, 1e-6)); p = r.get('power', 2.6)
        m = (w > 0) & (u < 1); y[m] = (w*(1-np.minimum(u, 1)**p)**(1/p))[m]
    gz, gx = np.gradient(np.where(y > -5, y, np.nan), 1/g.res)
    with np.errstate(invalid='ignore'):
        return y, m & (1/np.sqrt(1+gx**2+gz**2) > .985)


def steps(plan, r, g=None, side=1):
    """The levels of one part, each with its height from the middle, the height above it and whether it is a cut.
    With a grid it also returns the depth map of that side."""
    own = g is None
    if own:
        pts = r.get('line') or [(x, q[1]) for q in r.get('section', ()) for x in r['x']] or [(q[0], q[1]) for q in r['rows']]
        lo, hi = np.min([p[:2] for p in pts], 0)-3, np.max([p[:2] for p in pts], 0)+3
        if r['kind'] == 'limb' and r.get('along') == 'Z':
            zs, xs = [q[0] for q in r['rows']], [v for q in r['rows'] for v in q[1:3]]; lo, hi = (min(xs)-3, min(zs)-3), (max(xs)+3, max(zs)+3)
        elif r['kind'] in ('turned', 'limb'):
            low = r.get('axis', 0); lo = (min(q[0] for q in r['rows'])-1, min([q[1] for q in r['rows']]) if r['kind'] == 'limb' else low-r['y']-1)
            hi = (max(q[0] for q in r['rows'])+1, max(q[2] for q in r['rows']) if r['kind'] == 'limb' else low+r['y']+1)
        g = Grid(lo[0], hi[0], lo[1], hi[1], 12)
    maps = {s: surface(r, g) for s in ((1, -1) if own else (side,))}
    names = np.full(g.X.shape, -1); out = []
    for i, lv in enumerate(plan.get('levels', ())):
        if lv['on'] != r['name']:
            continue
        sides = [s for s, k in ((1, 'L'), (-1, 'R')) if k in lv.get('side', 'LR') and s in maps]
        n, dx = lv.get('repeat', (1, 0.)); y = r['y']+lv['mm']/10; what = f"{r['name']}, {lv['what']}"
        lines = lv.get('lines') or [[(p[0]+dx*j, *p[1:]) for p in lv['line']] for j in range(n)]
        for s in sides:
            D, F = maps[s]; row = dict(lv, index=i, sides=[s], lines=lines, y=y)
            hit = [g.inside(sk.outline(q)) for q in lines]; m = np.any(hit, 0) & (D > -5)
            if not m.any():
                if own:
                    fail(f'{what} lies outside the part')
                continue
            ground = D[m].max() if r['kind'] in ('plate', 'bar') else np.median(D[m])      # on a round part a pad may dip into the sides
            row['cut'] = bool(y < ground-1e-6)
            rim = np.any([g.inside(sk.outline(sk.grow(q, .12))) for q in lines], 0) & ~np.any(hit, 0) & (D > -5)
            row['top'] = float(D[rim].max() if rim.any() else D[m].max()) if row['cut'] and r['kind'] in ('plate', 'bar') else float(max(D[m].max(), D[rim].max() if rim.any() else 0))
            row['even'] = bool(r['kind'] in ('plate', 'bar') and rim.any() and np.ptp(D[rim]) < .02 and D[m].max() < row['top']+.001)
            if own and row['cut']:
                row['shallow'] = shallow(g, D, lines, y)
            row['base'] = float(D[m].min()); row['over'] = float(D[m].max())
            if own and row['cut'] and row['top']-y < .03:
                fail(f'{what}: {row["top"]-y:.2f} cm deep where it starts. Make it deeper or shift it')
            low = m & (D > y) if row['cut'] else m
            D[low] = y; F[low] = False; names[low] = i
            band = .1 if row['cut'] else sk.EDGE
            flat = np.any([g.inside(sk.outline(sk.grow(q, -min(band, sk.room(q))))) for q in lines], 0) & low
            F[flat] = True
            if row['cut']:
                F[np.any([g.inside(sk.outline(sk.grow(q, sk.EDGE))) for q in lines], 0) & ~np.any(hit, 0)] = False
            same = next((o for o in out if o['what'] == lv['what'] and o['index'] == i and all(abs(o[k]-row[k]) < 1e-3 for k in ('top', 'base')) and all(o[k] == row[k] for k in ('cut', 'even'))), None)
            if same:
                same['sides'].append(s)
            else:
                out.append(row)
    return out if own else (*maps[side], names)


def shallow(g, D, lines, y, least=.06, long=.3):
    """The stretch of a rim where a cut is less than .6 mm deep: it dies out slowly, leaves slivers and folds the edge."""
    for q in lines:
        run = 0.; pts = sk.outline(sk.grow(q, .05)); n = len(pts)
        for a, b in zip(pts, pts[1:]+pts[:1]):
            size = float(np.hypot(b[0]-a[0], b[1]-a[1])); k = max(1, int(size/.05))
            for j in range(k):
                x, z = a[0]+(b[0]-a[0])*j/k, a[1]+(b[1]-a[1])*j/k
                u, v = int((x-g.x0)*g.res), int((g.z1-z)*g.res); d = D[min(max(v, 0), D.shape[0]-1), min(max(u, 0), D.shape[1]-1)]-y
                run = run+size/k if -.005 < d < least and D[min(max(v, 0), D.shape[0]-1), min(max(u, 0), D.shape[1]-1)] > -5 else 0.
                if run > long:
                    return round(x, 1), round(z, 1), round(max(0., float(d))*10, 2)
    return None


def predict(plan, side=1):
    """The numbers of score_shape.py, from the table alone, plus the largest planes by name."""
    wx, wz, off = VIEWS[plan.get('view', 'rifle')]; mx, mz = TRIGGER[0]+off[0], TRIGGER[1]+off[1]
    g = Grid(mx-wx/2, mx+wx/2, mz-wz/2, mz+wz/2, S)
    D, F, N, P = np.full(g.X.shape, -9.), np.zeros(g.X.shape, bool), np.full(g.X.shape, -1), np.full(g.X.shape, -1)
    rows = parts(plan)
    for i, r in enumerate(rows):
        d, f, n = steps(plan, r, g, side); m = d > D
        D[m], F[m], N[m], P[m] = d[m], f[m], n[m], i
    M = D > -5; seen = M.sum(); lv = np.round(D/.04).astype(int); planes = []
    for v in np.unique(lv[M & F]):
        n, lab, st = patches((lv == v) & M & F)
        for j in range(1, n):
            if st[j, 4] > 40:
                k = lab == j; o, q = rows[np.bincount(P[k]).argmax()], np.bincount(N[k]+1).argmax()-1
                planes.append(dict(share=st[j, 4]/seen, name=o['name']+(', '+plan['levels'][q]['what'] if q >= 0 else ', outer face'), y=round(v*.04, 2),
                                   box=[round(float(t), 1) for t in (g.x[st[j, 0]], g.x[min(st[j, 0]+st[j, 2], len(g.x))-1], g.z[min(st[j, 1]+st[j, 3], len(g.z))-1], g.z[st[j, 1]])], mask=k))
    planes.sort(key=lambda p: -p['share'])
    _, count = np.unique(np.round(D[M]/.1).astype(int), return_counts=True)
    return dict(flat=planes[0]['share'] if planes else 0., three=sum(p['share'] for p in planes[:3]), levels=int((count > .01*seen).sum()),
                seen_cm2=float(seen/S/S), planes=planes, depth=D, flat_mask=F, grid=g)


def edges(line):
    line = list(line)
    return [(a, b) for a, b in zip(line, line[1:]+line[:1])]

def too_close(plan):
    """Edges of two levels, or of a level and its part, that almost lie on each other: they make slivers."""
    out = []
    for r in parts(plan):
        shell = r.get('line') or ([(x, z) for x, z in ((r['x'][0], r['section'][0][1]), (r['x'][1], r['section'][0][1]), (r['x'][1], r['section'][-1][1]), (r['x'][0], r['section'][-1][1]))] if r['kind'] == 'bar' else [])
        known = [('its outline', None, e) for e in edges([p[:2] for p in shell])] if shell else []
        if r['kind'] == 'bar':                        # the creases of a cross section run along the whole part
            known += [(f'the crease of its cross section at z {q[1]}', None, ((r['x'][0], q[1]), (r['x'][1], q[1]))) for q in r['section'][1:-1]]
        for lv in plan.get('levels', ()):
            if lv['on'] != r['name']:
                continue
            mine = [e for line in lv.get('lines') or [lv['line']] for e in edges([p[:2] for p in line])]
            for a, b in mine:
                a, b = np.array(a, float), np.array(b, float); d = (b-a)/np.linalg.norm(b-a)
                for what, sides, (c, e) in known:
                    if sides and not set(sides) & set(lv.get('side', 'LR')):
                        continue
                    c, e = np.array(c, float), np.array(e, float); f = (e-c)/np.linalg.norm(e-c)
                    if abs(d@f) < .995:
                        continue
                    gap = abs((c-a)@np.array([-d[1], d[0]])); t = sorted(((c-a)@d, (e-a)@d))
                    if gap < .1 and min(t[1], np.linalg.norm(b-a))-max(t[0], 0) > .25:
                        out.append(f"{r['name']}, {lv['what']}: the edge {tuple(a.round(2).tolist())} to {tuple(b.round(2).tolist())} runs {gap:.2f} cm beside {what}. Leave .12 or go well past it")
            known += [(lv['what'], lv.get('side', 'LR'), e) for e in mine]
    return list(dict.fromkeys(out))


# What fills the hands. Width in cm of receiver, front and stock, length from butt to muzzle, then the player's picture from the hip:
# largest circle that fits into the gun in the front, middle and near third, and the share of the picture, all in % (score_size.py).
KINDS = dict(smg=dict(receiver=4.4, front=3.8, length=(55, 80), screen=(9.5, 17, 24, 6.)),
             carbine=dict(receiver=4.9, front=5.8, stock=4.8, length=(80, 100), screen=(9, 16, 23, 7.3)),
             rifle=dict(receiver=4.8, front=5.1, stock=4.7, length=(85, 105), screen=(10, 16.5, 23, 7.3)),
             shotgun=dict(receiver=4.6, front=4.9, stock=4.7, length=(90, 110), screen=(9.5, 15, 20, 6.6)),
             sniper=dict(receiver=5.4, front=6.6, stock=5., length=(110, 130), screen=(10, 17, 23, 8.5)),
             machinegun=dict(receiver=6.8, front=8.3, stock=5., length=(90, 110), screen=(12, 19, 26, 10.)))
SPANS = dict(receiver=(-12, 6), front=(14, 30), stock=(-34, -20))
NEAR = .97                                                                     # a size goal is met from here on


def widths(plan):
    """Width in cm of receiver, front and stock, the middle one of 2 cm slices."""
    out = {}
    for name, (x0, x1) in SPANS.items():
        got = []
        for x in range(x0+1, x1, 2):
            here = []
            for r in parts(plan):
                if r.get('along') == 'Z':
                    continue
                xs = [q[0] for q in r['line']] if 'line' in r else list(r['x']) if 'section' in r else [q[0] for q in r['rows']]
                if min(xs) <= x <= max(xs):
                    here.append(2*r['y'])
            here and got.append(max(here))
        out[name] = sorted(got)[len(got)//2] if got else None
    return out


def check(plan, marks=None, kind=None):
    """(prediction, problems, hints). Problems reject the plan."""
    found = predict(plan); bad, hint = too_close(plan), []
    if kind:
        for name, wide in widths(plan).items():
            goal = KINDS[kind].get(name)
            if goal and wide is not None and wide < goal*NEAR:
                bad.append(f"{name} is {wide:.1f} cm wide, a {kind} needs {goal:g}. Thin guns look like toys in the hand")
    else:
        hint.append(f"KIND is not set, so the size is not checked. Choose one: {', '.join(KINDS)}")
    for r in parts(plan):
        for lv in steps(plan, r):                     # raises when a level misses its part or is too shallow
            if lv.get('shallow'):
                x, z, d = lv['shallow']
                bad.append(f"{r['name']}, {lv['what']}: only {d:.2f} mm deep along its edge near x {x} z {z}, the radius would fold over. Cut .6 mm or more, or run the outline well past the slope")
    unknown = {lv['on'] for lv in plan.get('levels', ())}-{r['name'] for r in parts(plan)}
    unknown and fail(f'Levels on unknown parts: {", ".join(sorted(unknown))}')
    p = found['planes']
    where = lambda q: f"{q['name']} (x {q['box'][0]} to {q['box'][1]}, z {q['box'][2]} to {q['box'][3]})"
    if found['flat'] >= LIMITS['flat']:
        bad.append(f"The largest flat plane is {found['flat']*100:.0f} % of the view, less than {LIMITS['flat']*100:.0f} is needed: break up {where(p[0])}")
    if found['three'] >= LIMITS['three']:
        bad.append(f"The three largest planes are {found['three']*100:.0f} %, less than {LIMITS['three']*100:.0f} is needed: "+'; '.join(map(where, p[:3])))
    if found['levels'] <= LIMITS['levels']:
        bad.append(f"{found['levels']} depth levels, more than {LIMITS['levels']} are needed: use other heights, a level counts from 1 % of the view")
    g = found['grid']
    for c in plan.get('clear', ()):
        x0, x1, z0, z1 = c['box']; m = (g.X > x0) & (g.X < x1) & (g.Z > z0) & (g.Z < z1) & (found['depth'] > c['y']+1e-6)
        if m.any():
            bad.append(f"{c['what']}: something stands out to {found['depth'][m].max():.2f}, the glove needs {c['y']} at x {g.X[m].mean():.1f} z {g.Z[m].mean():.1f}")
    if not plan.get('clear'):
        hint.append('clear is empty: name the faces where the gloves pass')
    if marks is not None:
        left = [m for m in marks if m.get('side') == 'left' and m.get('style', 'engrave') in ('engrave', 'raised')]
        if len(left) < LIMITS['marks']:
            bad.append(f"{len(left)} pressed marks on the left side, {LIMITS['marks']} are needed (MARKS with style engrave or raised)")
        for m in left:
            x, z = m['center']; w = m['width']/2; i = [int((q-g.x0)*S) for q in np.linspace(x-w, x+w, 9)]; j = int((g.z1-z)*S)
            if 0 <= min(i) and max(i) < g.X.shape[1] and 0 <= j < g.X.shape[0]:
                d = found['depth'][j, i]
                if np.ptp(d) > .03 or not found['flat_mask'][j, i].all():
                    word = m['text'] if isinstance(m['text'], str) else m['text'][0] if isinstance(m['text'][0], str) else m['text'][0][0]
                    hint.append(f"The mark {word!r} at {m['center']} hangs over an edge of the plan")
    return found, bad, hint


def table(plan, found):
    """The plan in words, one line per level."""
    out = []
    for r in parts(plan):
        out.append(f"{r['name']:12} {r['kind']:7} half width {r['y']*10:4.1f} mm")
        for lv in steps(plan, r):
            share = sum(p['share'] for p in found['planes'] if p['name'] == f"{r['name']}, {lv['what']}")
            side = ''.join('L' if s > 0 else 'R' for s in lv['sides'])
            out.append(f"  {lv['what']:26} {'cut' if lv['cut'] else 'pad'} {side:3} {lv['mm']:+5.1f} mm, step {abs(lv['top']-lv['y'] if lv['cut'] else lv['y']-lv['base'])*10:3.1f}"
                       +(f"  x{lv['repeat'][0]}" if 'repeat' in lv else '')+(f"  {share*100:4.1f} % of the view" if share else ''))
    return out


def picture(found, path):
    """Depth as gray, the six largest planes in color."""
    D = found['depth']; M = D > -5; img = np.full((*D.shape, 3), 235, np.uint8)
    img[M] = (60+150*(D[M]-D[M].min())/max(np.ptp(D[M]), 1e-6))[:, None]
    for i, (p, c) in enumerate(zip(found['planes'][:6], ((70, 70, 225), (70, 180, 70), (220, 130, 50), (60, 190, 220), (190, 80, 190), (190, 190, 60)))):
        img[p['mask']] = (.45*img[p['mask']]+.55*np.array(c)).astype(np.uint8)
    write_png(path, img[..., ::-1].repeat(2, 0).repeat(2, 1))


def main():
    import argparse
    import importlib.util
    import sys
    from pathlib import Path
    p = argparse.ArgumentParser(description='Check the SHAPE table of a recipe before anything is modeled.'); p.add_argument('recipe', type=Path); p.add_argument('--picture', type=Path, help='default: beside the recipe')
    a = p.parse_args(); spec = importlib.util.spec_from_file_location('recipe', a.recipe); module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    found, bad, hints = check(module.SHAPE, getattr(module, 'MARKS', None), getattr(module, 'KIND', None))
    print('\n'.join(table(module.SHAPE, found)))
    print(f"\nForecast: largest flat plane {found['flat']*100:.0f} % (below {LIMITS['flat']*100:.0f}), three largest {found['three']*100:.0f} % (below {LIMITS['three']*100:.0f}), "
          f"{found['levels']} depth levels (more than {LIMITS['levels']}, small parts add two or three)")
    out = a.picture or a.recipe.with_name(a.recipe.stem+'_plan.png'); picture(found, out); print('Side view of the plan:', out)
    for line in hints:
        print('Hint:', line)
    for line in bad:
        print('CHANGE:', line)
    print('PLAN REJECTED' if bad else 'PLAN OK'); sys.exit(2 if bad else 0)


if __name__ == '__main__':
    main()
