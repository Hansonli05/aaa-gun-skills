"""Blender: write the gun and its clips as FBX or glTF for a game engine. The scene itself is not changed.

    python run_blender.py export_game.py -- --scene Wren/Wren_Finished.blend --out Wren/Export
    ... --clips "A_WrenReload,A_WrenInspect"     one file per clip        --format glb        --hands     take the arm meshes along

Works with any scene whose bone names are in rig.json, see rig.py. Parts are joined into one skinned mesh, each still tied to its own bone. Spare parts come along: hide them in the engine.
"""
import argparse
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig


def write(path, kind, clip):
    if kind == 'glb':
        bpy.ops.export_scene.gltf(filepath=str(path), use_selection=True, export_animations=clip, export_animation_mode='ACTIVE_ACTIONS', export_yup=True)
    else:
        bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={'ARMATURE', 'MESH'}, add_leaf_bones=False, use_armature_deform_only=False, mesh_smooth_type='FACE', use_tspace=True, use_mesh_modifiers=False,
                                 bake_anim=clip, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0., bake_anim_force_startend_keying=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('--scene', type=Path, required=True); p.add_argument('--out', type=Path, required=True); p.add_argument('--clips', default=''); p.add_argument('--format', choices=('fbx', 'glb'), default='fbx'); p.add_argument('--hands', action='store_true'); p.add_argument('--rig', type=Path)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:]); R = rig.load(a.rig); bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()), use_scripts=False); sc = bpy.context.scene; arm = sc.objects.get(R['armature']); out = a.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    parts = [o for o in sc.objects if o.type == 'MESH' and o.get('surface')] or [o for o in sc.objects if o.type == 'MESH' and o.name not in R['skin'] and not o.hide_render]; name = sc.get('weapon', a.scene.stem); bpy.ops.object.select_all(action='DESELECT')
    if not parts:
        raise SystemExit('No gun meshes in this scene')
    for o in parts:
        o.hide_render = False; o.hide_set(False); o.hide_viewport = False; o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]; len(parts) > 1 and bpy.ops.object.join(); gun = parts[0]; gun.name = gun.data.name = name
    if arm is None:                       # a gun without moving parts
        if a.clips:
            raise SystemExit(f'No armature called {R["armature"]!r}, so there are no clips. See rig.py')
        if a.format == 'glb':
            gun.scale = [v*sc.unit_settings.scale_length for v in gun.scale]
        write(out/f'{name}.{a.format}', a.format, False); print('EXPORTED', out/f'{name}.{a.format}'); return
    arm.select_set(True); bpy.context.view_layer.objects.active = arm
    for n in R['skin'] if a.hands else ():
        if n in sc.objects:
            sc.objects[n].select_set(True)
    if arm.animation_data:
        arm.animation_data.action = None
    for b in arm.pose.bones:
        b.matrix_basis.identity()
    if a.format == 'glb':                 # glTF counts in metres and ignores the unit of the scene
        arm.scale = [v*sc.unit_settings.scale_length for v in arm.scale]
    write(out/f'{name}.{a.format}', a.format, False); print('EXPORTED', out/f'{name}.{a.format}')
    for o in sc.objects:
        o.select_set(o == arm)
    for clip in [c for c in a.clips.split(',') if c]:
        act = bpy.data.actions[clip]; ad = arm.animation_data_create(); ad.action = act; ad.action_slot = act.slots[0]; sc.frame_start, sc.frame_end = map(int, act.frame_range); write(out/f'{clip}.{a.format}', a.format, True); print('EXPORTED', out/f'{clip}.{a.format}', f'{sc.frame_end-sc.frame_start} frames')


if __name__ == '__main__':
    main()
