"""Blender: paint and bake a gun into three game textures, then measure whether the metal is calm enough.

    python run_blender.py finish.py -- --scene Gun.blend --out Gun_Finished.blend                 any gun, one object per part
    ... --recipe Wren.py       a Python file with the two tables below       --size 4096       --opengl

Your scene is not changed. New UVs are made. Units are cm. Without a recipe a part takes its look from the name of its
material, see LOOKS, or Gunmetal.

Writes Wren_BaseColor.png (sRGB), Wren_Normal.png (DirectX, --opengl for the other green) and Wren_ORM.png (occlusion, roughness,
metallic, linear) beside the scene. The tables:

FINISH = dict(wear=.12, grime=.35, default='Gunmetal', parts=dict(handguard='Sand'), looks=dict(Sand=dict(base=(150, 132, 100))))
MARKS  = [dict(text='LOT 3', center=(8.9, -3.2), width=1.2, side='left')]        pressed text, x and z in cm

A look has base, burnish (rubbed edge) and bare (worn through) as sRGB 0 to 255, metal 0 or 1, rough 0 to 1, grain, wood.
"""
import argparse
import importlib.util
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig
from render_views import Studio, anchor, cycles, frame_gun, gun_meshes, is_small, V

LOOKS = dict(
    Gunmetal=dict(base=(50, 51, 53), burnish=(70, 70, 69), bare=(124, 122, 118), metal=1, rough=.44, grain=.35),
    Parkerized=dict(base=(55, 55, 56), burnish=(73, 72, 70), bare=(126, 124, 119), metal=1, rough=.56, grain=.6),
    SteelEdge=dict(base=(84, 84, 83), burnish=(108, 107, 104), bare=(140, 138, 134), metal=1, rough=.36, grain=.2),
    BlackRubber=dict(base=(37, 37, 38), burnish=(48, 48, 48), bare=(55, 55, 54), metal=0, rough=.66, grain=.9),
    Sand=dict(base=(146, 129, 99), burnish=(158, 142, 113), bare=(166, 151, 124), metal=0, rough=.62, grain=.9),
    Wood=dict(base=(96, 56, 34), burnish=(122, 77, 48), bare=(139, 94, 62), metal=0, rough=.46, grain=.3, wood=1),
    SightPaint=dict(base=(205, 204, 196), burnish=(205, 204, 196), bare=(205, 204, 196), metal=0, rough=.5, grain=0),
    Brass=dict(base=(186, 146, 82), burnish=(200, 162, 98), bare=(200, 162, 98), metal=1, rough=.3, grain=.1),
    Copper=dict(base=(176, 116, 84), burnish=(190, 130, 98), bare=(190, 130, 98), metal=1, rough=.32, grain=.1))
STAMP = (92, 91, 88)          # a pressed letter, a little lighter than the metal around it


def tables(path):
    """FINISH and MARKS of a recipe. A recipe of the gun-modeling skill also needs shape_kit from there."""
    if not path:
        return {}, ()
    sys.path[:0] = [str(path.resolve().parent), str(Path(__file__).resolve().parents[2]/'gun-modeling/scripts')]
    spec = importlib.util.spec_from_file_location('recipe', path); module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except ModuleNotFoundError as e:
        raise SystemExit(f'{path.name} needs {e.name}. Install the gun-modeling skill next to this one, or put FINISH and MARKS into a file of their own')
    return getattr(module, 'FINISH', {}), getattr(module, 'MARKS', ())


def adopt(table, R):
    """Give parts that were not built by build_gray.py a name, a look and a UV layer."""
    for o in gun_meshes(R):
        if not o.get('surface'):
            own = next((m.name for m in o.data.materials if m and m.name in LOOKS), None); o['surface'] = own or table.get('default', 'Gunmetal'); o['part'] = o.name
            if o.data.users > 1:
                o.data = o.data.copy()
        if not o.data.uv_layers:
            o.data.uv_layers.new()
    x = [(o.matrix_world@V(c)).x for o in gun_meshes(R) for c in o.bound_box]
    if not x or not 8 < max(x)-min(x) < 250:
        raise SystemExit(f'The gun is {max(x, default=0)-min(x, default=0):.1f} units long. Work in cm, with the muzzle toward +X')


def linear(rgb):
    return tuple((v/255/12.92 if v/255 <= .04045 else ((v/255+.055)/1.055)**2.4) for v in rgb)


class Nodes:
    """Short names for the shader nodes used below."""
    def __init__(s, mat):
        s.t = mat.node_tree; s.t.nodes.clear()

    def add(s, kind, out=0, _in=(), **props):
        n = s.t.nodes.new('ShaderNode'+kind)
        for k, v in props.items():
            setattr(n, k, v)
        for key, v in dict(_in).items():
            if isinstance(v, bpy.types.NodeSocket):
                s.t.links.new(v, n.inputs[key])
            else:
                n.inputs[key].default_value = v
        return n.outputs[out]

    def math(s, op, a, b=0., clamp=True):
        return s.add('Math', _in={0: a, 1: b}, operation=op, use_clamp=clamp)

    def ramp(s, v, lo, hi):
        return s.add('MapRange', _in={'Value': v, 'From Min': lo, 'From Max': hi, 'To Min': 0., 'To Max': 1.}, interpolation_type='SMOOTHSTEP')

    def mix(s, f, a, b):
        a, b = ((*q, 1) if isinstance(q, tuple) else q for q in (a, b))
        return s.add('Mix', out=2, _in={0: f, 6: a, 7: b}, data_type='RGBA')

    def noise(s, at, scale, detail=4., stretch=None):
        if stretch:
            at = s.add('Mapping', _in={'Vector': at, 'Scale': stretch})
        return s.add('TexNoise', _in={'Vector': at, 'Scale': scale, 'Detail': detail, 'Roughness': .6})


def mark_image(marks, font, size=4096):
    """Text of the left side as a black and white picture, and where it lies: (image, x at its left edge, z at its foot, width, height)."""
    marks = [m for m in marks if m.get('side', 'left') == 'left']
    if not marks:
        return None
    xs = [m['center'][0]+s*m['width']*.6 for m in marks for s in (-1, 1)]; zs = [m['center'][1]+s*max(.6, m['width']*.5) for m in marks for s in (-1, 1)]
    wide = max(max(xs)-min(xs), 1.); high = max(max(zs)-min(zs), 1.); sc = bpy.data.scenes.new('Marks'); m = bpy.data.materials.new('Ink'); n = Nodes(m)
    e = n.add('Emission', _in={'Color': (1, 1, 1, 1)}); n.t.links.new(e, n.t.nodes.new('ShaderNodeOutputMaterial').inputs[0])
    for row in marks:
        text = row['text'] if isinstance(row['text'], str) else '\n'.join(row['text']); c = bpy.data.curves.new('Mark', 'FONT'); c.body = text; c.align_x, c.align_y = 'CENTER', 'CENTER'; c.space_line = 1.05; c.space_character = 1.08
        if font:
            c.font = bpy.data.fonts.load(str(font))
        o = bpy.data.objects.new('Mark', c); sc.collection.objects.link(o); c.materials.append(m); bpy.context.window.scene = sc; bpy.context.view_layer.update()
        o.rotation_euler = (math.pi/2, 0, math.pi); o.location = (row['center'][0], 0, row['center'][1]); k = row['width']/max(o.dimensions.x, 1e-3); o.scale = (k, k, k)
    w = bpy.data.worlds.new('Dark'); w.node_tree.nodes['Background'].inputs[1].default_value = 0; sc.world = w
    cam = bpy.data.objects.new('Marks', bpy.data.cameras.new('Marks')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = max(wide, high); cam.location = ((max(xs)+min(xs))/2, 50, (max(zs)+min(zs))/2); cam.rotation_euler = (math.pi/2, 0, math.pi)
    k = size/max(wide, high); sc.render.resolution_x, sc.render.resolution_y = int(wide*k), int(high*k); sc.render.resolution_percentage = 100; cycles(sc, 16); sc.cycles.max_bounces = 0; sc.view_settings.view_transform = 'Raw'
    path = Path(bpy.app.tempdir)/'marks.png'; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'BW'; sc.render.filepath = str(path); bpy.ops.render.render(write_still=True, scene=sc.name)
    im = bpy.data.images.load(str(path)); im.colorspace_settings.name = 'Non-Color'; im.pack()
    return im, max(xs), min(zs), wide, high


def paint(mat, look, table, stamp, seed):
    """Layers from below: coat, slow tone changes, rubbed edges, bare spots, dirt in the corners, pressed marks."""
    n = Nodes(mat); wear, grime = table.get('wear', .12), table.get('grime', .35); at = n.add('TexCoord', out=3); geo = n.t.nodes.new('ShaderNodeNewGeometry'); normal = geo.outputs['Normal']
    at = n.add('VectorMath', _in={0: at, 1: (seed*7.3, seed*3.1, seed*5.7)}, operation='ADD')
    # an edge is where a rounded normal leaves the real one
    soft = n.add('Bevel', _in={'Radius': .10}, samples=8); edge = n.math('SUBTRACT', 1., n.add('VectorMath', out=1, _in={0: soft, 1: normal}, operation='DOT_PRODUCT'))
    ao = n.add('AmbientOcclusion', out=1, _in={'Distance': 1.2}, samples=16, only_local=True); open_ = n.ramp(ao, .55, .95)
    patchy = n.ramp(n.noise(at, .35, 5.), .42, .66); fine = n.noise(at, 5., 5.); slow = n.noise(at, .16, 3.)
    rub = n.math('MULTIPLY', n.math('MULTIPLY', n.ramp(edge, .003, .03), n.ramp(ao, .72, .97)), n.math('ADD', n.math('MULTIPLY', patchy, .75), .25))
    bare = n.math('MULTIPLY', n.math('MULTIPLY', n.ramp(edge, .03, .12), n.ramp(n.noise(at, 1.5, 6.), .60-.25*wear, .74-.25*wear)), n.math('MULTIPLY', patchy, min(1., wear*4)))
    color = linear(look['base'])
    if look.get('wood'):
        g = n.noise(at, .9, 8., (.10, 1.6, 1.6)); color = n.mix(n.ramp(g, .36, .64), tuple(v*.62 for v in color), tuple(min(1., v*1.35) for v in color))
    tone = n.ramp(slow, .3, .7); color = n.mix(n.math('MULTIPLY', tone, .16), color, (0., 0., 0.))
    color = n.mix(n.math('MULTIPLY', rub, min(1., .55+wear)), color, linear(look['burnish'])); color = n.mix(bare, color, linear(look['bare']))
    color = n.mix(n.math('MULTIPLY', n.math('SUBTRACT', 1., open_), grime), color, linear((24, 21, 18)))
    rough = n.math('ADD', look['rough'], n.math('MULTIPLY', n.math('SUBTRACT', fine, .5, clamp=False), .16*look['grain']+.06, clamp=False)); rough = n.math('SUBTRACT', rough, n.math('MULTIPLY', rub, .13)); rough = n.math('ADD', rough, n.math('MULTIPLY', n.math('SUBTRACT', 1., open_), .18*grime))
    metal = n.math('MULTIPLY', float(look['metal']), n.math('SUBTRACT', 1., n.math('MULTIPLY', n.math('SUBTRACT', 1., open_), .5*grime)))
    bump = n.add('Bump', _in={'Height': n.noise(at, 26., 3.), 'Strength': min(1., .5*look['grain']), 'Distance': .004})
    if stamp:
        im, x0, z0, wide, high = stamp; sep = n.t.nodes.new('ShaderNodeSeparateXYZ'); n.t.links.new(n.add('TexCoord', out=3), sep.inputs[0])
        u = n.math('DIVIDE', n.math('SUBTRACT', x0, sep.outputs[0], clamp=False), wide, clamp=False); v = n.math('DIVIDE', n.math('SUBTRACT', sep.outputs[2], z0, clamp=False), high, clamp=False)
        ink = n.add('TexImage', _in={'Vector': n.add('CombineXYZ', _in={0: u, 1: v})}, image=im, extension='CLIP'); side = n.t.nodes.new('ShaderNodeSeparateXYZ'); n.t.links.new(geo.outputs['True Normal'], side.inputs[0])
        ink = n.math('MULTIPLY', ink, n.math('GREATER_THAN', side.outputs[1], .9)); color = n.mix(n.math('MULTIPLY', ink, .85), color, linear(STAMP))
        bump = n.add('Bump', _in={'Height': ink, 'Strength': 1., 'Distance': .02, 'Normal': bump}, invert=True)
    orm = n.add('CombineColor', _in={0: n.math('ADD', n.math('MULTIPLY', ao, .85), .15), 1: rough, 2: metal}); emit = n.add('Emission', _in={'Color': color}); out = n.t.nodes.new('ShaderNodeOutputMaterial')
    body = n.add('BsdfPrincipled', _in={'Base Color': color, 'Roughness': rough, 'Metallic': metal, 'Normal': bump}); target = n.t.nodes.new('ShaderNodeTexImage')

    def show(what, image):
        n.t.links.new(body if what == 'normal' else emit, out.inputs[0])
        if what != 'normal':
            n.t.links.new(orm if what == 'orm' else color, emit.node.inputs['Color'])
        target.image = image; n.t.nodes.active = target
    return show


def unwrap(parts, size):
    bpy.ops.object.select_all(action='DESELECT')
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]; bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0., area_weight=.3, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.average_islands_scale(); bpy.ops.uv.pack_islands(udim_source='CLOSEST_UDIM', rotate=True, margin_method='FRACTION', margin=3./size, shape_method='AABB'); bpy.ops.object.mode_set(mode='OBJECT')
    area = space = 0.
    for o in parts:
        o.data.calc_loop_triangles(); uv = np.empty(len(o.data.loops)*2, np.float32); o.data.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
        t = np.empty(len(o.data.loop_triangles)*3, np.int32); o.data.loop_triangles.foreach_get('loops', t); q = uv[t.reshape(-1, 3)]; a, b = q[:, 1]-q[:, 0], q[:, 2]-q[:, 0]
        space += float(np.abs(a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0]).sum()/2); area += sum(f.area for f in o.data.polygons)
    return space, size*math.sqrt(space/area)


def bake_copies(parts):
    """One joined copy per bone. A fixed neighbour may darken a corner, a moving part must not leave its shadow behind."""
    groups = {}
    for o in parts:
        groups.setdefault(o.vertex_groups[0].name if o.vertex_groups else '', []).append(o)
    out = []
    for rows in groups.values():
        bpy.ops.object.select_all(action='DESELECT'); copies = []
        for o in rows:
            c = o.copy(); c.data = o.data.copy(); c.modifiers.clear(); bpy.context.scene.collection.objects.link(c); c.select_set(True); copies.append(c)
        bpy.context.view_layer.objects.active = copies[0]
        if len(copies) > 1:
            bpy.ops.object.join()
        out.append(copies[0])
    bpy.ops.object.select_all(action='DESELECT')
    for c in out:
        c.select_set(True)
    bpy.context.view_layer.objects.active = out[0]
    return out


def final(name, images, opengl):
    m = bpy.data.materials.new(name); n = Nodes(m); tex = {k: n.add('TexImage', image=i, label=k) for k, i in images.items()}; orm = n.t.nodes.new('ShaderNodeSeparateColor'); n.t.links.new(tex['ORM'], orm.inputs[0]); nrm = tex['Normal']
    if not opengl:                      # Blender reads OpenGL normals, the file on disk is DirectX
        s = n.t.nodes.new('ShaderNodeSeparateColor'); n.t.links.new(nrm, s.inputs[0]); nrm = n.add('CombineColor', _in={0: s.outputs[0], 1: n.math('SUBTRACT', 1., s.outputs[1]), 2: s.outputs[2]})
    b = n.add('BsdfPrincipled', _in={'Base Color': tex['BaseColor'], 'Roughness': orm.outputs[1], 'Metallic': orm.outputs[2], 'Normal': n.add('NormalMap', _in={'Color': nrm})}); n.t.links.new(b, n.t.nodes.new('ShaderNodeOutputMaterial').inputs[0])
    return m


def blur(a, s):
    k = np.exp(-.5*(np.arange(-3*s, 3*s+1)/s)**2); k /= k.sum()
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]; pad[axis] = (3*s, 3*s); a = np.apply_along_axis(np.convolve, axis, np.pad(a, pad), k, 'valid')
    return a


def calm(mat, base, R):
    """Brightness (CIE L) of the plain base color in the close view, and the share of spots 8 steps lighter than around them."""
    sc = bpy.context.scene; studio = Studio(1200); small = is_small(R); frame_gun(studio, 'close', anchor(R, small), small)
    flat = bpy.data.materials.new('Flat'); n = Nodes(flat); n.t.links.new(n.add('Emission', _in={'Color': n.add('TexImage', image=base)}), n.t.nodes.new('ShaderNodeOutputMaterial').inputs[0]); bpy.context.view_layer.material_override = flat
    keep = sc.view_settings.view_transform; sc.view_settings.look = 'None'; sc.view_settings.view_transform = 'Raw'; sc.view_settings.exposure = 0; sc.cycles.samples = 16; path = Path(bpy.app.tempdir)/'flat.png'; s = sc.render.image_settings; s.file_format, s.color_mode, s.color_depth = 'PNG', 'RGBA', '16'; sc.render.filepath = str(path); bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(str(path)); im.colorspace_settings.name = 'Non-Color'; W, H = im.size; a = np.empty(W*H*4, np.float32); im.pixels.foreach_get(a); a = a.reshape(H, W, 4); bpy.context.view_layer.material_override = None; sc.view_settings.view_transform = keep
    Y = a[..., :3]@(.2126, .7152, .0722); L = np.where(Y > .008856, 116*np.cbrt(np.maximum(Y, 1e-9))-16, 903.3*Y); solid = a[..., 3] > .99; near = blur(L*solid, 10)/(blur(solid.astype(float), 10)+1e-4); inner = blur(solid.astype(float), 2) > .999
    return float(np.median(L[inner])), float((L-near > 8)[inner].mean())


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('--scene', type=Path, required=True); p.add_argument('--recipe', type=Path); p.add_argument('--out', type=Path, required=True)
    start = time.time(); p.add_argument('--size', type=int, default=4096, choices=(1024, 2048, 4096)); p.add_argument('--opengl', action='store_true'); p.add_argument('--font', type=Path); p.add_argument('--rig', type=Path)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:]); R = rig.load(a.rig); table, marks = tables(a.recipe)
    looks = {k: dict(v) for k, v in LOOKS.items()}
    for k, v in table.get('looks', {}).items():
        looks[k] = {**looks.get(k, looks['Parkerized']), **v}
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()), use_scripts=False); sc = bpy.context.scene; adopt(table, R); every = [o for o in sc.objects if o.type == 'MESH' and o.get('surface')]; parts = [o for o in every if not o.get('spare')]
    chosen = {k.casefold(): v for k, v in table.get('parts', {}).items()}; unknown = set(chosen)-{o['part'].casefold() for o in every}
    if unknown:
        raise SystemExit(f'FINISH names parts this gun does not have: {sorted(unknown)}. Parts: {sorted({o["part"] for o in every})}')
    stamp = mark_image(marks, a.font); bpy.context.window.scene = sc; print('Rendering on', cycles(sc, 8), flush=True)
    for o in every:
        for k, v in (('hide_render', False), ('hide_viewport', False)):
            setattr(o, k, v)
    space, density = unwrap(parts, a.size); print(f'ATLAS {a.size} px, {space*100:.0f} % used, {density:.0f} texels per cm, {time.time()-start:.0f} s', flush=True)
    show = []
    for i, o in enumerate(parts):
        look = chosen.get(o['part'].casefold(), o['surface']) if o['surface'] not in ('SightPaint', 'Brass', 'Copper') else o['surface']
        if look not in looks:
            raise SystemExit(f'{o.name} wants the look {look!r}. Choose from {sorted(looks)} or add it to FINISH looks')
        m = bpy.data.materials.new(o.name); show.append(paint(m, looks[look], table, stamp, (i*.618) % 1)); o.data.materials.clear(); o.data.materials.append(m)
    copies = bake_copies(parts)
    for o in every:
        o.hide_render = True
    name = (a.recipe or a.out).stem.removesuffix('_Finished'); images = {}; a.out.parent.mkdir(parents=True, exist_ok=True); sc.render.bake.margin = 6; sc.render.bake.margin_type = 'EXTEND'
    for kind, what in (('BaseColor', 'color'), ('ORM', 'orm'), ('Normal', 'normal')):
        im = bpy.data.images.new(f'{name}_{kind}', a.size, a.size, alpha=False); im.colorspace_settings.name = 'sRGB' if what == 'color' else 'Non-Color'; images[kind] = im
        for fn in show:
            fn(what, im)
        sc.cycles.samples = 8 if what == 'normal' else 24
        bpy.ops.object.bake(type='NORMAL' if what == 'normal' else 'EMIT', use_clear=True, **(dict(normal_space='TANGENT', normal_g='POS_Y' if a.opengl else 'NEG_Y') if what == 'normal' else {}))
        im.filepath_raw = str((a.out.parent/f'{name}_{kind}.png').resolve()); im.file_format = 'PNG'; im.save(); print(f'BAKED {Path(im.filepath_raw).name}, {time.time()-start:.0f} s', flush=True)
    for c in copies:
        d = c.data; bpy.data.objects.remove(c, do_unlink=True); bpy.data.meshes.remove(d)
    m = final(f'{name}_Finish', images, a.opengl)
    for o in every:
        if o.get('spare'):                # a spare is a copy of its twin, so it shares the twin's texels
            twin = next(t for t in parts if t.name == o.name.replace(' spare', '', 1)); uv = np.empty(len(twin.data.loops)*2, np.float32); twin.data.uv_layers.active.data.foreach_get('uv', uv); o.data.uv_layers.active.data.foreach_set('uv', uv)
        o.hide_render = bool(o.get('spare'))
        o.data.materials.clear(); o.data.materials.append(m)
    light, chips = calm(m, images['BaseColor'], R); ok = 14 <= light <= 26 and chips < .025
    print(f"FINISH  brightness {light:.0f} (goal 15 to 25 for dark guns), bright chips {chips*100:.1f} % (goal below 2.5)  {'ok' if ok else 'LOOK AGAIN: lower wear or darken burnish'}")
    for o in [o for o in sc.objects if o.name.startswith('Studio')]:
        bpy.data.objects.remove(o, do_unlink=True)
    for q in [q for q in bpy.data.scenes if q != sc]:
        bpy.data.scenes.remove(q)
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out.resolve()), compress=True); bpy.ops.file.make_paths_relative(); bpy.ops.wm.save_mainfile(compress=True)
    a.out.with_name('Finish.json').write_text(json.dumps(dict(brightness=round(light, 1), bright_chips=round(chips, 4), texels_per_cm=round(density), size=a.size, passed=ok), indent=1), encoding='utf8')


if __name__ == '__main__':
    main()
