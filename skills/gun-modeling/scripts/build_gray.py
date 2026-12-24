"""Blender: build a weapon recipe as separate, rigidly bound parts.

    python run_blender.py build_gray.py -- Wren/Wren.py --out Wren/Wren.blend
    python run_blender.py --scene Arms.blend build_gray.py -- Wren/Wren.py --out Wren/Wren.blend

Without a scene it makes a small armature with one bone per moving part, enough to model, score and finish a gun.
With --scene the parts go onto your armature, see rig.py for the names. Older parts of the same gun are replaced.
"""
import argparse
import importlib.util
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig

# base color (linear), metallic, roughness: calm stand-ins until finish.py paints the gun
LOOK = dict(Gunmetal=((.021, .022, .024), 1., .42), Parkerized=((.030, .030, .031), 1., .52), SteelEdge=((.10, .10, .098), 1., .34), BlackRubber=((.017, .017, .017), 0., .62),
            SightPaint=((.62, .62, .58), 0., .5), Brass=((.55, .36, .13), 1., .3), Copper=((.48, .20, .11), 1., .32), Wood=((.115, .042, .018), 0., .45), Sand=((.27, .20, .125), 0., .6))


class Binder:
    """bind() is what a recipe calls for every finished part."""
    def __init__(s, bones):
        s.bones, s.made = bones, []

    def bind(s, arm, key, mesh, bone, surface):
        name = s.bones.get(bone, bone)
        if name not in arm.data.bones:
            raise ValueError(f'{key} wants bone {name!r}, which the armature does not have. See rig.py')
        old = bpy.data.objects.get(key)
        if old:
            bpy.data.objects.remove(old, do_unlink=True)
        ob = bpy.data.objects.new(key, mesh); bpy.context.scene.collection.objects.link(ob)
        ob.parent = arm; ob['surface'] = surface; ob['part'] = key.split()[1]; ob['weapon'] = key.split()[0]
        ob.vertex_groups.new(name=name).add(range(len(mesh.vertices)), 1., 'REPLACE')
        mod = ob.modifiers.new('Armature', 'ARMATURE'); mod.object = arm
        mesh.materials.clear(); mesh.materials.append(material(surface))
        if bone in ('mag_spare', 'insert'):
            ob.hide_render = True; ob['spare'] = True            # it only shows inside a reload
        s.made.append(ob)


def material(surface):
    m = bpy.data.materials.get(surface)
    if not m:
        m = bpy.data.materials.new(surface)
        color, metal, rough = LOOK.get(surface, ((.18, .18, .18), 0., .5))
        b = m.node_tree.nodes['Principled BSDF']
        b.inputs['Base Color'].default_value = (*color, 1); b.inputs['Metallic'].default_value = metal; b.inputs['Roughness'].default_value = rough
        m.diffuse_color = (*color, 1)
    return m


def small_rig(R):
    sc = bpy.context.scene
    for ob in list(sc.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    sc.unit_settings.system = 'METRIC'; sc.unit_settings.scale_length = .01; sc.unit_settings.length_unit = 'CENTIMETERS'; sc.render.fps = R['fps']
    data = bpy.data.armatures.new(R['armature']); arm = bpy.data.objects.new(R['armature'], data); sc.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode='EDIT')
    for role, at in rig.PIVOTS.items():
        b = data.edit_bones.new(R['bones'][role]); b.head = at; b.tail = (at[0], at[1]+2, at[2])         # along +Y, so the axes of the bone are those of the gun
        if role != 'gun':
            b.parent = data.edit_bones[R['bones']['gun']]
    bpy.ops.object.mode_set(mode='OBJECT')
    return arm


def recipe(path):
    spec = importlib.util.spec_from_file_location('recipe', path); module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('recipe', type=Path); p.add_argument('--out', type=Path, required=True); p.add_argument('--rig', type=Path)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    R = rig.load(a.rig); module = recipe(a.recipe.resolve())
    arm = bpy.context.scene.objects.get(R['armature']) if bpy.data.filepath else small_rig(R)
    if arm is None or arm.type != 'ARMATURE':
        raise SystemExit(f'The scene has no armature called {R["armature"]!r}, see rig.py')
    arm.data.pose_position = 'REST'; bpy.context.view_layer.update()
    api = Binder(R['bones']); module.assemble(arm, api); arm.data.pose_position = 'POSE'
    bpy.context.scene['weapon'] = a.recipe.stem; bpy.context.scene['recipe'] = a.recipe.name
    a.out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out.resolve()), compress=True)
    print(f'BUILT {a.recipe.stem}: {len(api.made)} parts, {sum(len(p.vertices)-2 for o in api.made for p in o.data.polygons)} triangles -> {a.out}')


if __name__ == '__main__':
    main()
