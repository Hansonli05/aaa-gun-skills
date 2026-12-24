"""Read and write whole poses of an armature. Used inside Blender by the action scripts."""
import contextlib

import bpy


def seek(frame):
    bpy.context.scene.frame_set(int(frame), subframe=frame % 1)


@contextlib.contextmanager
def armatures_only():
    """Avoid reskinning the full scene for each frame of a skeleton test."""
    hidden = [o for o in bpy.context.scene.objects if o.type == 'MESH' and not o.hide_viewport]
    for obj in hidden:
        obj.hide_viewport = True
    try:
        yield
    finally:
        for obj in hidden:
            obj.hide_viewport = False
        bpy.context.view_layer.update()


def sample_bones(arm):
    return {p.name: p.matrix.copy() for p in arm.pose.bones}


def new_action(obj, name):
    anim = obj.animation_data_create()
    if anim.action:
        anim.action.use_fake_user = True
    action = bpy.data.actions.new(name)
    slot = action.slots.new('OBJECT', obj.name)
    strip = action.layers.new('Performance').strips.new(type='KEYFRAME')
    anim.action, anim.action_slot = action, slot
    return strip.channelbag(slot, ensure=True)


def curve(bag, name, path, frames, values, index=0, interpolation='LINEAR'):
    fc = bag.fcurves.new(path, index=index, group_name=name)
    points = fc.keyframe_points
    points.add(len(frames))
    points.foreach_set('co', [x for pair in zip(frames, values) for x in pair])
    for point in points:
        point.interpolation = interpolation
    fc.update()


def key_matrices(bag, name, frames, matrices):
    """Write local visual keys in bulk. Preserve explicit non-uniform scale."""
    prefix = f'pose.bones["{name}"].' if name else ''
    locations, rotations, scales = [], [], []
    for matrix in matrices:
        t, q, s = matrix.decompose()
        if rotations:
            q.make_compatible(rotations[-1])
        locations.append(t)
        rotations.append(q)
        scales.append(s)
    for path, samples, default in (('location', locations, (0.,) * 3),
                                   ('rotation_quaternion', rotations, (1., 0., 0., 0.)),
                                   ('scale', scales, (1.,) * 3)):
        for index, values in enumerate(zip(*samples)):
            if max(abs(v - default[index]) for v in values) < 1e-6:
                continue
            constant = max(values) - min(values) < 1e-7
            curve(bag, name or 'Receiver', prefix + path,
                  frames[:1] if constant else frames, values, index)


def visual_basis(bone, poses):
    """Invert the evaluated pose, including any nonstandard inheritance."""
    args = {}
    if bone.parent:
        args.update(parent_matrix=poses[bone.parent.name], parent_matrix_local=bone.parent.matrix_local)
    return bone.convert_local_to_pose(poses[bone.name], bone.matrix_local, invert=True, **args)
