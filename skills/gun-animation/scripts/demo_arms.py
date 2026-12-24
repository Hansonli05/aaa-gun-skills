"""Blender: simple mannequin arms that hold the starter rifle, to try the hand and motion steps without a character of your own.

    python run_blender.py demo_arms.py -- --out Arms.blend
    python new_weapon.py Wren --rig Arms.blend         from the gun-modeling skill, puts a gun into the hands

They are made of capsules and are a test dummy, not art. For a game use your own arms and tell rig.py their bone names.
"""
import argparse
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Matrix, Vector as V

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig
from takes import key_matrices, new_action, sample_bones, visual_basis

# shoulder, elbow, wrist and the direction in which the fingers leave the palm
ARM = dict(l=((-30, 20, -20), (-2, 29, -32), (19, 7.5, -10.5), (.72, -.62, .30)), r=((-40, -17, -18), (-32, -26, -34), (-14, -3.4, -13.5), (.93, .30, .16)))
CURL = dict(l=(.0, -.75, .95), r=(-.1, 1., .15))


def capsule(bm, a, b, r0, r1, n=14):
    """Returns its points. Blender does not keep them in the order in which they were made."""
    a, b = V(a), V(b); d = b-a; q = d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    made = bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r0, radius2=r1, depth=d.length, matrix=Matrix.Translation((a+b)/2)@q)['verts']
    for p, r in ((a, r0), (b, r1)):
        made += bmesh.ops.create_uvsphere(bm, u_segments=n, v_segments=8, radius=r, matrix=Matrix.Translation(p))['verts']
    return made


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--out', type=Path, required=True); p.add_argument('--rig', type=Path)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:]); R = rig.load(a.rig); B = R['bones']; sc = bpy.context.scene
    for ob in list(sc.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    sc.unit_settings.system = 'METRIC'; sc.unit_settings.scale_length = .01; sc.unit_settings.length_unit = 'CENTIMETERS'; sc.render.fps = R['fps']
    data = bpy.data.armatures.new(R['armature']); arm = bpy.data.objects.new(R['armature'], data); sc.collection.objects.link(arm); bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.new(); owner = []

    def bone(name, head, tail, parent=None, r=None):
        b = data.edit_bones.new(name); b.head, b.tail = head, tail
        if parent:
            b.parent = data.edit_bones[parent]
        if r:
            owner.append((name, capsule(bm, head, tail, *r)))
    for side, (s, e, h, out) in ARM.items():
        S_, E_, W_ = R['arms'][side]; out = V(out).normalized(); wide = V((0, 0, 1)).cross(out).normalized() if side == 'r' else V((1, .1, 0)).normalized(); wide = (wide-out*wide.dot(out)).normalized(); palm = V(h)+out*7
        bone(S_, s, e, None, (5., 4.2)); bone(E_, e, h, S_, (4.2, 3.0)); bone(W_, h, palm, E_, (3.0, 3.6)); curl = V(CURL[side]).normalized()
        for i in range(5):
            at = palm+wide*((i-2.5)*1.9 if i else -4.2)-out*(4. if i == 0 else 0); d = out if i else (out*.6+V((0, 0, 1))*.8).normalized(); up = W_
            for j in range(3):
                name = R['fingers'][side][i*3+j]; end = at+d*(3.4, 2.4, 1.9)[j]; bone(name, at, end, up, (.95-.08*j, .87-.08*j)); up, at = name, end; d = (d*.62+curl*.62).normalized() if i else (d*.8+out*.5).normalized()
    for role, at in rig.PIVOTS.items():
        bone(B[role], at, (at[0], at[1]+2, at[2]), B['wrist_r'] if role == 'gun' else B['gun'])
    bpy.ops.object.mode_set(mode='OBJECT'); bm.verts.index_update(); owner = [(name, [v.index for v in verts]) for name, verts in owner]; mesh = bpy.data.meshes.new(R['skin'][0]); bm.to_mesh(mesh); bm.free(); ob = bpy.data.objects.new(R['skin'][0], mesh); sc.collection.objects.link(ob); ob.parent = arm
    for name, verts in owner:
        ob.vertex_groups.new(name=name).add(verts, 1., 'REPLACE')
    for f in mesh.polygons:
        f.use_smooth = True
    ob.modifiers.new('Armature', 'ARMATURE').object = arm; m = bpy.data.materials.new('Glove'); b = m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (.10, .085, .06, 1); b.inputs['Roughness'].default_value = .8; mesh.materials.append(m)
    for q in arm.pose.bones:
        q.rotation_mode = 'QUATERNION'
    pose = sample_bones(arm); bag = new_action(arm, R['prefix']+'DemoHold')
    for q in data.bones:
        key_matrices(bag, q.name, [0, 1], [visual_basis(q, pose)]*2)
    # without a key the action would have no length
    if not bag.fcurves:
        q = bag.fcurves.new(f'pose.bones["{B["gun"]}"].location', index=0); [q.keyframe_points.insert(f, 0.) for f in (0, 1)]
    arm.animation_data.action.use_fake_user = True; a.out.parent.mkdir(parents=True, exist_ok=True); bpy.ops.wm.save_as_mainfile(filepath=str(a.out.resolve()), compress=True); print('ARMS', a.out)


if __name__ == '__main__':
    main()
