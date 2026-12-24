"""Shape kit: stepped, milled hard-surface parts for game weapons. Centimetres, +X muzzle, +Y the side the player sees, +Z up.

The method: start from one wide body and take material away in levels. One cutter carries the rounded lip (.4 to .5 mm),
the wall and the floor radius, so nothing depends on a bevel modifier that gives up on thin triangles or folds over.

    import shape_kit as sk                       # inside assemble(arm, api)
    gun = sk.Kit(arm, api, 'Proof')
    body = sk.plate([(-12,-7,.3),(12,-7,.3),(12,-1,.1),(-12,-1,.1)], -1.9, 1.9)
    body = sk.mill(body, sk.step([(-9,-6,.4),(3,-6,.4),(3,-3,.4),(-9,-3,.4)], 1.9, 1.7, side=1))
    gun.put('Receiver', 'Parkerized', body, sk.screw(-10, -4, 1.9, .3), bone='gun')

Outlines are lists of (x, z, radius). A shape is a pair (points, faces) and can be joined with put() or milled.
`forms(SHAPE)` builds every part of a shape plan. Outlines work without Blender, the plan check uses them.
build_gray.py calls assemble() of a recipe. starter_rifle.py is a complete example.
"""
from math import acos, atan2, ceil, cos, hypot, pi, radians, sin, tan
from pathlib import Path
import hashlib

try:
    import bpy
    import bmesh
    from mathutils import Vector as V
    from mathutils.bvhtree import BVHTree
except ImportError:                       # plan check outside Blender
    bpy = bmesh = V = None

EDGE = .045                               # edge radius that reads at arm's length, 0.45 mm
ARC = .3                                  # turn of one segment on a rounded corner


# ---------------------------------------------------------------- outlines, no Blender needed
def outline(points, arc=ARC):
    """Closed outline from (a, b, radius) corners, with true fillets. The number of points depends only on the corners."""
    out, n = [], len(points)
    for i, row in enumerate(points):
        px, py, r = row[0], row[1], row[2] if len(row) > 2 else 0.
        ax, ay = points[i-1][0]-px, points[i-1][1]-py
        bx, by = points[(i+1) % n][0]-px, points[(i+1) % n][1]-py
        la, lb = hypot(ax, ay), hypot(bx, by)
        ax, ay, bx, by = ax/la, ay/la, bx/lb, by/lb
        half = .5*acos(max(-1., min(1., ax*bx+ay*by)))
        if r <= 0. or half > 1.555:
            out.append((px, py)); continue
        t = min(r/tan(half), .48*la, .48*lb); r = t*tan(half)
        k = hypot(ax+bx, ay+by); cx, cy = px+(ax+bx)/k*r/sin(half), py+(ay+by)/k*r/sin(half)
        a0 = atan2(py+ay*t-cy, px+ax*t-cx); a1 = atan2(py+by*t-cy, px+bx*t-cx)
        turn = (a1-a0+pi) % (2*pi)-pi
        m = max(2, ceil((pi-2*half)/arc-1e-6))
        out += [(cx+r*cos(a0+turn*j/m), cy+r*sin(a0+turn*j/m)) for j in range(m+1)]
    return out

def grow(points, d):
    """Move every edge outwards by d, inwards when negative. The rounded corners stay concentric."""
    n = len(points)
    area = sum(points[i-1][0]*points[i][1]-points[i][0]*points[i-1][1] for i in range(n))
    s, out = (1. if area > 0 else -1.), []
    for i, p in enumerate(points):
        a, b, r = points[i-1], points[(i+1) % n], p[2] if len(p) > 2 else 0.
        ux, uy, vx, vy = p[0]-a[0], p[1]-a[1], b[0]-p[0], b[1]-p[1]
        lu, lv = hypot(ux, uy), hypot(vx, vy); ux, uy, vx, vy = ux/lu, uy/lu, vx/lv, vy/lv
        mx, my, qx, qy = s*uy, -s*ux, s*vy, -s*vx
        k = d/max(.2, 1.+mx*qx+my*qy)
        bend = s*(ux*vy-uy*vx)
        out.append((p[0]+k*(mx+qx), p[1]+k*(my+qy), max(.004, r+(d if bend > 0 else -d)) if r > 0 else 0.))
    return out

def room(points):
    """How far an outline can shrink before it folds over."""
    e = list(zip(points, list(points[1:])+[points[0]]))
    return .35*abs(sum(p[0]*q[1]-q[0]*p[1] for p, q in e))/sum(hypot(q[0]-p[0], q[1]-p[1]) for p, q in e)

def pill(a, b, length, height, r=None, lean=0.):
    """Rounded bar around (a, b). lean shifts the upper edge along a."""
    r = .499*min(length, height) if r is None else r
    return [(a+x*length/2+(lean/2 if z > 0 else -lean/2), b+z*height/2, r) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

def disc(a, b, r, n=24):
    return [(a+r*cos(2*pi*i/n), b+r*sin(2*pi*i/n)) for i in range(n)]

def mirrored(points):
    """The other half of a cross section (y, z, radius), so that only one side has to be written."""
    return list(points)+[(-p[0], *p[1:]) for p in reversed(points) if abs(p[0]) > 1e-6]


# ---------------------------------------------------------------- closed shapes: (points, faces)
def loft(rows, ring=False):
    n, m = len(rows[0]), len(rows)
    assert all(len(r) == n for r in rows), 'every row needs the same number of points'
    faces = [(n*k+i, n*k+(i+1) % n, n*((k+1) % m)+(i+1) % n, n*((k+1) % m)+i) for k in range(m if ring else m-1) for i in range(n)]
    if not ring:
        faces += [tuple(reversed(range(n))), tuple(range(n*(m-1), n*m))]
    return [tuple(p) for r in rows for p in r], faces

PLACE = {'X': lambda a, b, c: (c, a, b), 'Y': lambda a, b, c: (a, c, b), 'Z': lambda a, b, c: (a, b, c)}

def plate(points, lo, hi, edge=EDGE, axis='Y', ends=(1, 1), k=3):
    """Outline with thickness and round rims: body, pad, boss, collar, rib. ends=(0, 1) leaves the buried end square.
    axis 'X' takes a cross section (y, z, radius), axis 'Z' a plan view (x, y, radius)."""
    lo, hi = sorted((lo, hi))
    e = min(edge, .45*(hi-lo), room(points)); put = PLACE[axis]
    turn = [(e*(1.-sin(j*pi/2/k)), e*(1.-cos(j*pi/2/k))) for j in range(k+1)] if e > 0 else [(0., 0.)]
    a = [(d, lo+q) for d, q in turn] if ends[0] else [(0., lo)]
    b = [(d, hi-q) for d, q in reversed(turn)] if ends[1] else [(0., hi)]
    return loft([[put(x, z, c) for x, z in outline(grow(points, -d) if d else points)] for d, c in a+b])

def raised(points, base, top, side=1, edge=EDGE):
    """Pad, maker's plate or boss that stands on a level. base is the level under it."""
    return plate(points, *((base-.05, top) if side > 0 else (-top, .05-base)), edge, 'Y', (0, 1) if side > 0 else (1, 0))

def step(points, top, floor, side=1, lip=EDGE, fillet=.07, draft=.03, clear=0., skin=None, cell=.3):
    """Cutter for one level or pocket: rounded lip at `top`, filleted floor. Both are measured from the middle of the gun.
    On a curved body give skin=sk.skin(form, side): the lip follows the surface, the floor stays level. Use rounded corners there
    and make every cutter at its own place, repeat() would copy the wrong height.
    lip=0 with clear > 0 is a plain cutter for cuts that run out over a slope. mill() rounds the rim."""
    deep = top-floor
    if skin:
        clear = max(clear, .6); deep = min(skin(x, z) for x, z in outline(points))-floor      # the shallowest place sets the radii
    if deep < .02:
        raise ValueError(f'A step from {top} to {floor} is too shallow')
    # Lip and floor radius stay under .84 of the depth. Without a steep wall between them the edge folds over.
    lip = min(lip, .42*deep); fillet = min(fillet, .84*deep-lip, .75*room(points)); draft = min(draft, .25*room(points), .25*(deep-lip-fillet))
    rings = [(1.5*lip, -clear)] if clear else []
    if lip:
        rings += [(1.5*lip, -.134*lip)]+[(lip*(1.-sin(j*pi/6)), lip*(1.-cos(j*pi/6))) for j in (1, 2, 3)]
    elif not clear:
        rings += [(0., -.05)]
    floors = [(-draft-fillet*(1.-cos(j*pi/6)), top-floor-fillet*(1.-sin(j*pi/6))) for j in range(4)]
    lines = [outline(grow(points, d) if abs(d) > 1e-9 else points) for d, _ in rings+floors]
    if skin:
        part = [max(1, ceil(hypot(b[0]-a[0], b[1]-a[1])/cell)) for a, b in zip(lines[0], lines[0][1:]+lines[0][:1])]
        lines = [[(a[0]+(b[0]-a[0])*j/n, a[1]+(b[1]-a[1])*j/n) for a, b, n in zip(q, q[1:]+q[:1], part) for j in range(n)] for q in lines]
    return loft([[(x, side*((skin(x, z) if skin and i < len(rings) else top)-q), z) for x, z in line] for i, (line, (_, q)) in enumerate(zip(lines, rings+floors))])

def skin(form, side=1):
    """Height of a body at (x, z), for cuts into curved parts."""
    bm = bmesh.new(); mesh = solid(form); bm.from_mesh(mesh); tree = BVHTree.FromBMesh(bm); bm.free()
    if isinstance(form, tuple):
        bpy.data.meshes.remove(mesh)
    def height(x, z):
        hit = tree.ray_cast(V((x, side*9., z)), V((0., -side, 0.)))[0]
        return abs(hit.y) if hit else 0.
    return height

def through(points, lo=-4., hi=4., axis='Y'):
    """Tool that goes right through."""
    return loft([[PLACE[axis](a, b, c) for a, b in outline(points)] for c in (lo, hi)])

def repeat(shape, n, dx=0., dz=0., dy=0.):
    """n copies in a row: ribs, slots, serrations, rail teeth."""
    return [([(x+dx*i, y+dy*i, z+dz*i) for x, y, z in shape[0]], shape[1]) for i in range(n)]

def ribs(x, z, width, height, n, pitch, base, top, side=1, lean=0.):
    return repeat(raised(pill(x, z, width, height, .3*width, lean), base, top, side, .035), n, pitch)

def slots(x, z, length, height, n, pitch, top, floor, side=1, r=None):
    return repeat(step(pill(x, z, length, height, r), top, floor, side, .035, .05), n, pitch)

def serrations(x, z, height, n, pitch, top, depth=.07, side=1, lean=0., width=None):
    """Grip grooves. The land between two of them keeps at least 40 % of the pitch."""
    return repeat(step(pill(x, z, width or .5*pitch, height, .2*pitch, lean), top, top-depth, side, .02, .03, .01), n, pitch)

def collar(section, x0, x1, by=.08, edge=EDGE):
    """Raised band around a body. section is the cross section (y, z, radius) of that body."""
    return plate(grow(section, by), x0, x1, edge, 'X')

def well(points, z0, z1, wall=.2, flare=.12, edge=EDGE):
    """Magazine well lip: an open ring around a plan outline (x, y, radius). z0 is the mouth, which opens by flare."""
    e = min(edge, .4*wall); q = [(e*(1.-sin(j*pi/6)), e*(1.-cos(j*pi/6))) for j in range(4)]
    rows = [(0., z1), (0., z0+max(.25, 2*flare)), (flare-e*.6, z0+e*1.4), (flare, z0+e*.3)]
    rows += [(flare+wall-d, z0+c) for d, c in q]
    rows += [(flare+wall-d, z1-c) for d, c in reversed(q)] if flare+wall > .1 else []
    return loft([[(x, y, z) for x, y in outline(grow(points, d) if abs(d) > 1e-9 else points)] for d, z in rows], True)

def sweep(path, half, thick, edge=.05, closed=False, n=2):
    """Rounded strip along an (x, z) line: trigger guard, lever, hook. half and thick can be lists along the line."""
    rows, m = [], len(path)
    at = lambda v, i: v[i] if isinstance(v, (list, tuple)) else v
    for i, p in enumerate(path):
        a, b = path[i-1] if closed or i else path[0], path[(i+1) % m] if closed or i < m-1 else path[-1]
        l = hypot(b[0]-a[0], b[1]-a[1]); nx, nz = -(b[1]-a[1])/l, (b[0]-a[0])/l
        w, t = at(half, i), at(thick, i)/2; e = min(edge, .9*t, .9*w)
        sec = outline([(-w, -t, e), (w, -t, e), (w, t, e), (-w, t, e)], pi/2/n)
        rows.append([(p[0]+nx*v, u, p[1]+nz*v) for u, v in sec])
        if i:                                               # the inner side must not run backwards in a corner
            q = path[i-1]; before = rows[-2]
            if any((b[0]-a[0])*(p[0]-q[0])+(b[2]-a[2])*(p[1]-q[1]) <= 0 for a, b in zip(before, rows[-1])):
                print(f'SHAPE sweep: folds near x {p[0]:.2f} z {p[1]:.2f}. The corner needs a radius of more than half the thickness, {t:.2f}', flush=True)
    return loft(rows, closed)

def lip(path, y, side=1, r=.07):
    """Rolled edge of a cover: a half round bead along an (x, z) line on a flank."""
    rows, m = [], len(path)
    for i, p in enumerate(path):
        a, b = path[max(i-1, 0)], path[min(i+1, m-1)]; l = hypot(b[0]-a[0], b[1]-a[1]); nx, nz = -(b[1]-a[1])/l, (b[0]-a[0])/l
        s = r*(.45 if i in (0, m-1) else 1.)
        rows.append([(p[0]+nx*s*cos(q), side*(y+s*(.9*sin(q)-.1)), p[1]+nz*s*cos(q)) for q in [pi*j/6 for j in range(7)]]+[(p[0], side*(y-.05), p[1])])
    return loft(rows)

def curve(points, n=6):
    """Smooth open line through the points."""
    q = [tuple(2*a-b for a, b in zip(points[0], points[1])), *points, tuple(2*a-b for a, b in zip(points[-1], points[-2]))]
    out = []
    for a, b, c, d in zip(q, q[1:], q[2:], q[3:]):
        for i in range(n):
            u = i/n
            out.append(tuple(.5*(2*f+(g-e)*u+(2*e-5*f+4*g-h)*u*u+(3*f-e-3*g+h)*u*u*u) for e, f, g, h in zip(a, b, c, d)))
    return out+[tuple(points[-1])]

def turned(rows, z=0., axis='X', at=(0., 0., 0.), n=40, bore=0., edge=.03):
    """Turned part. rows are (station, radius[, edge]) along the axis, bore > 0 makes a tube."""
    pts = [(r[0], r[1], r[2] if len(r) > 2 else edge) for r in rows]
    a, b = pts[0][0], pts[-1][0]
    if bore:
        line = outline([(a, bore, .5*edge), *pts, (b, bore, .5*edge)], .55); ring = True
    else:
        line = [p for p in outline([(a, 0.), *pts, (b, 0.)], .55) if p[1] > 1e-6]; ring = False
    spin = {'X': lambda d, u, v: (d, u, v), 'Y': lambda d, u, v: (u, d, v), 'Z': lambda d, u, v: (u, v, d)}[axis]
    c = (at[0], at[1], at[2]+z)
    return loft([[tuple(p+q for p, q in zip(c, spin(d, r*cos(2*pi*i/n), r*sin(2*pi*i/n)))) for i in range(n)] for d, r in line], ring)

def pin(x, z, y, r, side=1, dome=.05):
    """Round pin head with a dark ring around it. Cut pin_seat() first."""
    return turned([(side*(y-.12), r, 0.), (side*(y+.2*dome), r, .4*dome), (side*(y+dome), .55*r, .3*dome)], axis='Y', at=(x, 0., z), n=26, edge=.02)

def pin_seat(x, z, y, r, side=1, gap=.045):
    return step(pill(x, z, 2*(r+gap), 2*(r+gap)), y, y-.1, side, .03, .02, 0.)

def screw(x, z, y, r, side=1, head=.10, drive='hex', turn=.3):
    """Flat head with a hex socket or a slot. y is the face it sits on."""
    n, e = 24, min(.03, .3*head)
    ang = [2*pi*i/n for i in range(n)]
    circle = lambda q: [(q*cos(a), q*sin(a)) for a in ang]
    if drive == 'slot':
        socket = lambda q: [(max(-1.3*q, min(1.3*q, 2.6*q*cos(a))), max(-.2*q, min(.2*q, 2.6*q*sin(a)))) for a in ang]
    else:
        socket = lambda q: [(q*cos(pi/6)/cos(a % (pi/3)-pi/6)*cos(a), q*cos(pi/6)/cos(a % (pi/3)-pi/6)*sin(a)) for a in ang]
    rows = [(circle(r), -.06), (circle(r), head-e), (circle(r-.3*e), head-.3*e), (circle(r-e), head),
            (socket(.60*r), head), (socket(.55*r), head-.02), (socket(.54*r), .25*head)]
    c, s = cos(turn), sin(turn)
    return loft([[(x+a*c-b*s, side*(y+h), z+a*s+b*c) for a, b in p] for p, h in rows])

def limb(rows, power=2.6, axis='X', n=36, cap=.12):
    """Rounded grip, stock or handguard. rows are (station, low, high, half width) along X, or along Z with low and high in x."""
    f = lambda q: (abs(q)**(2./power))*(1 if q >= 0 else -1)
    # Even spacing along the middle section, the same parameters for every ring: quads without needles.
    lo, hi, w = [sum(r[i] for r in rows)/len(rows) for i in (1, 2, 3)]
    fine = [(w*f(cos(2*pi*i/720)), (hi-lo)/2*f(sin(2*pi*i/720))) for i in range(721)]
    way = [0.]
    for a, b in zip(fine, fine[1:]):
        way.append(way[-1]+hypot(b[0]-a[0], b[1]-a[1]))
    turn, j = [], 0
    for i in range(n):
        while way[j+1] < way[-1]*i/n:
            j += 1
        turn.append(2*pi/720*(j+(way[-1]*i/n-way[j])/max(1e-9, way[j+1]-way[j])))
    def ring(s, lo, hi, w):
        pts = [(w*f(cos(a)), (lo+hi)/2+(hi-lo)/2*f(sin(a))) for a in turn]
        return [(s, y, z) for y, z in pts] if axis == 'X' else [(z, y, s) for y, z in pts]
    def end(row, other):
        d = 1. if other[0] > row[0] else -1.
        s, lo, hi, w = row
        return [(s+d*cap*(1.-cos(j*pi/6)), lo+cap*(1.-sin(j*pi/6)), hi-cap*(1.-sin(j*pi/6)), w-cap*(1.-sin(j*pi/6))) for j in range(3)]
    rows = [tuple(r) for r in rows]
    inner = [(r[0]+(cap if r is rows[0] else -cap if r is rows[-1] else 0.)*(1. if rows[-1][0] > rows[0][0] else -1.), *r[1:]) for r in rows] if cap else rows
    if cap:
        inner = end(rows[0], rows[-1])+inner+end(rows[-1], rows[0])[::-1]
    return loft([ring(*r) for r in inner])

def bent(x, z, radius=16.3, straight=3.2):
    """Curved magazine: returns box(s0, s1, u0, u1, r), an outline from s0 to s1 cm below (x, z), u to the front."""
    def at(s, u):
        a = max(0., s-straight)/radius
        return x+radius*(1-cos(a))+u*cos(a), z-min(straight, s)-radius*sin(a)+u*sin(a)
    def box(s0, s1, u0, u1, r=.2):
        n = max(1, round((s1-s0)/1.6)); s = [s0+(s1-s0)*i/n for i in range(n+1)]
        return [(*at(q, u0), r if q in (s0, s1) else 0.) for q in s]+[(*at(q, u1), r if q in (s0, s1) else 0.) for q in s[::-1]]
    return box

def rounds(x, z, n=3, length=6.9, r=.46, drop=.68):
    """Cartridges at the top of a magazine: (brass forms, copper forms). They show when the magazine is out."""
    brass, tip, a = [], [], x-length/2
    for i in range(n):
        at = (0., .45*r*2*(1 if i % 2 else -1), z-i*drop)
        brass.append(turned([(a, .93*r), (a+.15, r), (a+.26, .8*r), (a+.38, r), (a+.62*length, .92*r), (a+.68*length, .74*r), (a+.72*length, .72*r)], at=at, n=20, edge=.015))
        tip.append(turned([(a+.71*length, .69*r, 0.), (a+.82*length, .67*r, .4), (a+.93*length, .42*r, .4), (a+length, .1*r, .03)], at=at, n=20))
    return brass, tip

def smooth_rows(rows, n=5):
    """More stations between the given ones, on a smooth line."""
    return curve(rows, n)

def rail(x0, z, n, pitch=1.0, low=1.70, wide=1.05):
    """Sight rail along X: a grooved foot and n separate teeth. z is the top of the teeth."""
    foot = mirrored([(.78, low, .03), (.78, z-.64, .05), (wide, z-.36, .05), (wide, z-.30, .02)])
    tooth = mirrored([(wide-.01, z-.34, .02), (wide, z-.25, .05), (.80, z, .06)])
    return [plate(foot, x0, x0+n*pitch-.45, .03, 'X')]+repeat(plate(tooth, x0, x0+pitch-.45, .04, 'X'), n, pitch)


# ---------------------------------------------------------------- meshes
def solid(shape):
    """Blender mesh from a shape, normals outwards. A mesh passes through."""
    if not isinstance(shape, tuple):
        return shape
    mesh = bpy.data.meshes.new('Form'); mesh.from_pydata(shape[0], [], shape[1])
    bm = bmesh.new(); bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if bm.calc_volume(signed=True) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(mesh); bm.free()
    return mesh

def evaluated(mesh, setup):
    """Apply the modifiers that setup(object) adds. It returns helper objects to remove. The input mesh is consumed."""
    ob = bpy.data.objects.new('Bench', mesh); bpy.context.scene.collection.objects.link(ob)
    extra = setup(ob) or []
    out = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    for o in (ob, *extra):
        data = o.data; bpy.data.objects.remove(o, do_unlink=True); bpy.data.meshes.remove(data)
    return out

def folds(bm, limit=-.9):
    """Faces that lie folded back over their neighbour. They glitter and tear in the light, no gray picture shows them."""
    bm.normal_update()
    return list(dict.fromkeys(min(e.link_faces, key=lambda f: f.calc_area()) for e in bm.edges
                              if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < limit))

def turn(bm, edge):
    """Give the two triangles of an edge the other diagonal, but only when both stay on their surface."""
    if len(edge.link_faces) != 2:
        return False
    a, b = [next(v for v in g.verts if v not in edge.verts) for g in edge.link_faces]
    if a == b or bm.edges.get((a, b)):
        return False
    up = sum((g.normal*g.calc_area() for g in edge.link_faces), V())
    c, d = edge.verts
    n1, n2 = (a.co-c.co).cross(b.co-c.co), (b.co-d.co).cross(a.co-d.co)
    if n1.dot(up) < 0 and n2.dot(up) < 0:
        n1, n2 = -n1, -n2
    if min(n1.length, n2.length) < 1e-9 or min(n1.normalized().dot(up), n2.normalized().dot(up)) < .5*up.length or n1.normalized().dot(n2.normalized()) < 0:
        return False
    bmesh.ops.rotate_edges(bm, edges=[edge], use_ccw=False)
    return True

def bend(a, b):
    """Worst turn of the faces around corner a when it moves onto corner b."""
    worst = 0.
    for f in a.link_faces:
        if b in f.verts or 2*f.calc_area() < 1e-3*max(e.calc_length() for e in f.edges):
            continue
        q = [b.co if v == a else v.co for v in f.verts]; n = (q[1]-q[0]).cross(q[2]-q[0])
        worst = max(worst, n.angle(f.normal) if n.length > 1e-9 and f.normal.length > .5 else 3.)
    return worst

def tidy(bm, thin=6e-4):
    """Triangulate, then remove folds and triangles that are too thin for a texel or a normal. The surface stays closed."""
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method='BEAUTY', ngon_method='BEAUTY')
    def shrink(edge):
        near = [{e.other_vert(v) for e in v.link_edges} for v in edge.verts]
        if len(near[0] & near[1]) == 2:                     # move the corner that bends its surroundings least
            how, a, b = min(((bend(u, v), u, v) for u, v in (tuple(edge.verts), tuple(edge.verts)[::-1])), key=lambda q: q[0])
            if how < radians(2.5):
                bmesh.ops.weld_verts(bm, targetmap={a: b})
            else:
                bmesh.ops.collapse(bm, edges=[edge], uvs=False)
            return True
        return False
    for _ in range(12):
        bad = 0; bm.normal_update()
        for f in list(bm.faces):
            if not f.is_valid:
                continue
            edges = sorted(f.edges, key=lambda e: e.calc_length()); far = edges[-1].calc_length()
            if far > 1e-6 and 2*f.calc_area() > thin*far:
                continue
            bad += 1; short, long = edges[0], edges[-1]; f.normal_update()
            if not (short.calc_length() < max(.012, .55*far if far < .12 else 0.) and shrink(short)):
                turn(bm, long)
        for f in folds(bm):
            if f.is_valid:
                bad += 1; back = min((e for e in f.edges if len(e.link_faces) == 2), key=lambda e: e.link_faces[0].normal.dot(e.link_faces[1].normal))
                short = min(f.edges, key=lambda e: e.calc_length())
                if not turn(bm, back) and short.calc_length() < .03:
                    shrink(short)
        if not bad:
            break
    bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges], context='VERTS')

def width(face):
    """Width of a long face, half the width of a square one."""
    return 2*face.calc_area()/max(1e-9, sum(e.calc_length() for e in face.edges))

def thin_faces(bm, limit=.004):
    """Faces narrower than .04 mm: the reason why bevels fail."""
    return [f for f in bm.faces if width(f) < limit]

def apart(shapes):
    """Put shapes that do not touch each other into one tool. Many small cuts in a row stay clean and fast this way."""
    groups = []
    for vs, fs in shapes:
        lo, hi = [[f(p[i] for p in vs) for i in range(3)] for f in (min, max)]
        for g in groups:
            if all(any(a[i] > hi[i]+.01 or b[i] < lo[i]-.01 for i in range(3)) for a, b in g[2]):
                fs = [tuple(i+len(g[0]) for i in f) for f in fs]; g[0].extend(vs); g[1].extend(fs); g[2].append((lo, hi)); break
        else:
            groups.append((list(vs), list(fs), [(lo, hi)]))
    return [(g[0], g[1]) for g in groups]

def mill(form, *tools, join=(), keep=(), edge=EDGE, limit=40., name='', probe=False):
    """Take tools away from a form (lists are fine), add `join`, leave only what lies inside `keep` (an end block cut from a
    slightly larger body with edge=0 and corners of .3 or more, for example), then round every sharp outer edge that this left.
    Edges next to a thin face are not rounded and are named in the log: move an outline there.
    limit=60 for curved bodies: a lip from skin() meets a slope at 45 degrees and is soft already."""
    def flat(items):
        for t in items:
            if isinstance(t, list):
                yield from flat(t)
            else:
                yield t
    def flat_faces(mesh):
        """Split twisted faces. A cut through one leaves a long bent face that folds over later."""
        bm = bmesh.new(); bm.from_mesh(mesh); bmesh.ops.connect_verts_nonplanar(bm, angle_limit=radians(.02), faces=bm.faces[:])
        bm.to_mesh(mesh); bm.free(); return mesh
    mesh = flat_faces(solid(form))
    jobs = [('DIFFERENCE', t) for t in apart(flat(tools))]+[('UNION', t) for t in apart(flat(join))]+[('INTERSECT', t) for t in flat(keep)]
    if jobs:
        def cut(ob):
            made = []
            for op, t in jobs:
                tool = bpy.data.objects.new('Tool', solid(t)); bpy.context.scene.collection.objects.link(tool); made.append(tool)
                mod = ob.modifiers.new('Cut', 'BOOLEAN'); mod.solver, mod.operation, mod.object = 'EXACT', op, tool
            return made
        mesh = evaluated(mesh, cut)
    bm = bmesh.new(); bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=.0012)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=.0012)
    bmesh.ops.dissolve_limit(bm, angle_limit=radians(.03), verts=bm.verts[:], edges=bm.edges[:])
    if folds(bm):
        c = folds(bm)[0].calc_center_median()
        raise ValueError(f'{name or "part"}: the cut form folds over near x {c.x:.2f} y {c.y:.2f} z {c.z:.2f}. Move an outline there')
    # Sharp miters keep the most radius on a receiver, arcs in tight rows of holes. The better one wins.
    best = soften(bm, edge, limit, 'MITER_SHARP')
    if best is None or best['tries'] > 1:
        best = max((q for q in (best, soften(bm, edge, limit, 'MITER_ARC')) if q), key=lambda q: q['full'], default=None)
    if best is None:
        c = max(thin_faces(bm) or bm.faces, key=lambda f: max(e.calc_length() for e in f.edges)).calc_center_median()
        bm.free(); bpy.data.meshes.remove(mesh)
        if probe:
            raise ValueError('no clean edge')
        every, guilty = list(flat(tools)), []
        for i, t in enumerate(every):                       # which single cutter spoils it?
            try:
                bpy.data.meshes.remove(mill(form, *every[:i], *every[i+1:], join=join, keep=keep, edge=edge, limit=limit, name=name, probe=True))
            except ValueError:
                continue
            lo, hi = [[f(p[k] for p in t[0]) for k in range(3)] for f in (min, max)]
            guilty.append(f'x {lo[0]:.2f} to {hi[0]:.2f}, y {lo[1]:.2f} to {hi[1]:.2f}, z {lo[2]:.2f} to {hi[2]:.2f}')
        if guilty:
            raise ValueError(f'{name or "part"}: no clean edge. It works without the cutter at '+' or without the one at '.join(guilty[:3])+'. Move that outline')
        raise ValueError(f'{name or "part"}: no clean edge, and no single cutter causes it. The longest thin face lies near x {c.x:.2f} y {c.y:.2f} z {c.z:.2f}, the cause may be elsewhere')
    for n, c, why in best['notes']:
        print(f'SHAPE {name or "part"}: {n} {why} near x {c.x:.2f} y {c.y:.2f} z {c.z:.2f}', flush=True)
    bm.free(); bpy.data.meshes.remove(mesh)
    best['mesh']['full_edges'] = best['full']/best['total'] if best['total'] > .5 else 1.     # share of the cut edges with .27 mm radius or more
    return best['mesh']

def soften(bm, edge, limit, miter):
    """Round the sharp outer edges of a cut form. Where a radius folds over, that spot gets a smaller one. None when nothing helps."""
    tree, bm, spots, notes = BVHTree.FromBMesh(bm), bm.copy(), [], []
    lay = bm.edges.layers.float.get('bevel_weight_edge') or bm.edges.layers.float.new('bevel_weight_edge')
    thin = thin_faces(bm); near = {v for f in thin for v in f.verts}
    left, sharp = 0, []
    for e in list(bm.edges):                                # only the last millimetres beside a thin face stay sharp
        if len(e.link_faces) == 2 and e.is_convex and e.calc_face_angle(0.) > radians(limit) and e.calc_length() > .4:
            for v in [v for v in e.verts if v in near]:
                e = max(e, bmesh.utils.edge_split(e, v, .1/e.calc_length())[0], key=lambda q: q.calc_length())
    for e in bm.edges:
        e[lay] = 0.
        if len(e.link_faces) == 2 and e.is_convex and e.calc_face_angle(0.) > radians(limit):
            sharp.append(e); blocked = any(v in near for v in e.verts)
            e[lay] = 0. if blocked else min(1., .8*min(width(f) for f in e.link_faces)/max(edge, 1e-6))
            left += bool(blocked and e.calc_length() > .15)
    if left:
        notes.append((left, max(thin, key=lambda f: max(e.calc_length() for e in f.edges)).calc_center_median(), 'edges stay sharp beside a thin face, move an outline by .1'))
    def bevel(ob):
        mod = ob.modifiers.new('Edge', 'BEVEL'); mod.limit_method, mod.width, mod.segments = 'WEIGHT', edge, 2
        mod.use_clamp_overlap, mod.miter_outer, mod.harden_normals, mod.loop_slide = False, miter, False, miter == 'MITER_ARC'
    def wrong(new):                                         # a rounded edge stays near the cut form and never turns back over itself
        return [f.calc_center_median() for f in folds(new)]+[c for c in (f.calc_center_median() for f in new.faces) if tree.find_nearest(c)[3] > .6*edge+.004]
    def spot(e, c):
        a, b = (v.co for v in e.verts); d = b-a; u = max(0., min(1., (c-a).dot(d)/max(d.length_squared, 1e-12)))
        return u, (c-a-d*u).length
    base = bpy.data.meshes.new('Cut'); done = None
    for go in range(14):
        bm.to_mesh(base)
        done = evaluated(base.copy(), bevel) if edge and any(e[lay] > 0 for e in sharp) else base.copy()
        new = bmesh.new(); new.from_mesh(done); bmesh.ops.remove_doubles(new, verts=new.verts[:], dist=.0012)
        tidy(new); bad = wrong(new); new.to_mesh(done); new.free()
        if not bad:
            break
        spots += bad; bpy.data.meshes.remove(done); done = None
        reach = (1.6+.3*go)*edge
        for c in bad:                                       # cut long edges, so that only the piece at the spot changes
            for e in list(sharp):
                u, far = spot(e, c)
                for at in (u*e.calc_length()-.12, (1-u)*e.calc_length()-.12):
                    if far < reach and at > .12:
                        v = e.verts[0] if at == u*e.calc_length()-.12 else e.verts[1]; w = e[lay]
                        piece = bmesh.utils.edge_split(e, v, at/e.calc_length())[0]; piece[lay] = e[lay] = w; sharp.append(piece)
                        break
        for e in sharp:
            if any(spot(e, c)[1] < reach for c in bad):
                e[lay] = .5*e[lay] if e[lay] > .3 else 0.
    total, full, small = (sum(e.calc_length() for e in sharp if test(e[lay])) for test in (lambda w: True, lambda w: w >= .6, lambda w: w < .1))
    if spots and small > 1.:
        notes.append((f'{small:.1f} cm', spots[0], 'of edges stay sharp, a radius folds over'))
    bm.free(); bpy.data.meshes.remove(base)
    return dict(mesh=done, tries=go+1, full=full, total=total, notes=notes) if done else None

def joined(*forms):
    """One triangulated mesh from any number of shapes, meshes and lists, with even normals on the flats."""
    bm = bmesh.new()
    def add(items):
        for f in items:
            if isinstance(f, list):
                add(f); continue
            made = isinstance(f, tuple); mesh = solid(f); bm.from_mesh(mesh)
            if made:
                bpy.data.meshes.remove(mesh)
    add(forms)
    tidy(bm)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        e.smooth = e.calc_face_angle(0.) < radians(36.)
    mesh = bpy.data.meshes.new('Part'); bm.to_mesh(mesh); bm.free()
    def weigh(ob):
        mod = ob.modifiers.new('Flats', 'WEIGHTED_NORMAL'); mod.keep_sharp, mod.weight = True, 80
    return evaluated(mesh, weigh)

def check(mesh):
    """What a clean part must show: 0 open edges, 0 flat (zero area), 0 thin and 0 folded triangles."""
    bm = bmesh.new(); bm.from_mesh(mesh); bmesh.ops.triangulate(bm, faces=bm.faces[:])
    area = [(f.calc_area(), max(e.calc_length() for e in f.edges)) for f in bm.faces]
    out = dict(triangles=len(bm.faces), open=sum(len(e.link_faces) != 2 for e in bm.edges), zero=sum(a < 1e-8 for a, _ in area),
               thin=sum(a < 2e-7 or a/l**2 < 2e-5 for a, l in area), folded=len(folds(bm)), inside_out=bm.calc_volume(signed=True) <= 0)
    bm.free()
    return out


# ---------------------------------------------------------------- binding
class Kit:
    """Binds finished parts. Objects are named "<Gun> <Part> <Surface>"."""
    def __init__(s, arm, api, name):
        s.arm, s.api, s.name, s.used = arm, api, name, {}

    def put(s, part, surface, *forms, bone='gun', spare=None):
        """Bind one part. spare='mag_spare' adds the second magazine of the reload clips."""
        mesh = joined(*forms)
        bad = check(mesh)
        if bad['open'] or bad['zero']:
            raise ValueError(f'{part} is not a clean closed form: {bad}')
        if bad['folded']:
            print(f"SHAPE {part} {surface}: {bad['folded']} folded faces. The gate will refuse them", flush=True)
        key = f'{s.name} {part} {surface}'; s.used[key] = s.used.get(key, 0)+1
        if s.used[key] > 1:
            key += f' {s.used[key]}'
        mesh.name = key; mesh['shape_kit'] = VERSION
        for layer in list(mesh.uv_layers):
            mesh.uv_layers.remove(layer)
        uv = mesh.uv_layers.new(name='UVMap')
        for face in mesh.polygons:
            a, b, c = map(abs, face.normal)
            for i in face.loop_indices:
                x, y, z = mesh.vertices[mesh.loops[i].vertex_index].co
                u, v = (y, z) if a > max(b, c) else (x, z) if b > c else (x, y)
                uv.data[i].uv = (u/26+.5, v/26+.47)
        if spare:
            s.api.bind(s.arm, key.replace(part, part+' spare', 1), mesh.copy(), spare, surface)
        s.api.bind(s.arm, key, mesh, bone, surface)
        return mesh


def forms(plan, **tools):
    """Meshes for every part of a shape plan: {part: (surface, [forms])}. See shape_plan.py for the table.
    Cuts that no side view shows come as extra tools per part: forms(SHAPE, receiver=[chamber], lower=[well])."""
    import shape_plan
    out = {}
    for row in shape_plan.parts(plan):
        if not row.get('build', True):
            continue
        cuts, pads = list(tools.get(row['name'], ())), []; body = shape_plan.body(row)
        ground = {}
        for lv in shape_plan.steps(plan, row):
            for side in lv['sides']:
                for line in lv['lines']:
                    if not lv['cut']:
                        pads.append(raised(line, lv['base'], lv['y'], side)); continue
                    # Even ground: the cutter brings the lip. Curved ground: its lip follows the surface. A cut that runs out: mill() rounds the rim.
                    how = {} if lv['even'] else dict(lip=0., clear=1.)
                    if row['kind'] in ('limb', 'turned'):
                        if side not in ground:
                            ground[side] = skin(body, side)
                        how = dict(skin=ground[side])
                    cuts.append(step(line, lv['top'], lv['y'], side, **how))
        out[row['name']] = (row['surface'], [mill(body, *cuts, name=row['name'], limit=60. if row['kind'] in ('limb', 'turned') else 40.) if cuts else body, *pads])
    return out


VERSION = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]
