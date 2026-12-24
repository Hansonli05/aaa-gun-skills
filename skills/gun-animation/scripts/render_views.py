"""Blender: the same light and framing for every gun, so two versions can be compared.

    python run_blender.py render_views.py -- --scene Wren/Wren.blend --out Wren/Renders
    ... --views "side,close,back,port,hip,aim"   --modes "clay,full"   --width 1600   --transparent

side, close, back and port show the gun alone. hip and aim look through the player's eye and show the hands too, when the
scene has them. clay is plain gray: judge the shape there. full uses the materials. Nothing is saved but the pictures.
"""
import argparse
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector as V

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig
from patches import write_png

# direction from the gun to the camera, offset from the trigger, width in cm. Second row for pistols
VIEWS = dict(side=((0, 1, .10), (8.5, 0, 1), 96), close=((-.42, 1, .42), (3, 0, 3), 36), back=((-1, .75, .6), (-1, 0, 5), 36), port=((-.3, -1, .45), (6, 0, 6), 26))
SMALL = dict(side=((0, 1, .10), (0, 0, 0), 26), close=((-.42, 1, .42), (1, 0, 3), 20), back=((-1, .75, .6), (-3, 0, 3), 20), port=((-.3, -1, .45), (-3.5, 0, 8), 14))


def cycles(sc, samples):
    sc.render.engine = 'CYCLES'; sc.cycles.samples = samples; sc.cycles.max_bounces = 4; sc.cycles.use_denoising = False
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA', 'HIP', 'METAL', 'ONEAPI'):
        try:
            prefs.compute_device_type = kind; prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == kind
            if any(d.use for d in prefs.devices):
                sc.cycles.device = 'GPU'; return kind
        except TypeError:
            pass
    sc.cycles.device = 'CPU'
    return 'CPU'


class Studio:
    """Two ceiling strips, a cool key from the upper left and a warm rim, all placed relative to the camera."""
    def __init__(s, width):
        s.sc = sc = bpy.context.scene; s.lights = []
        for ob in list(sc.objects):
            if ob.type == 'LIGHT':
                bpy.data.objects.remove(ob, do_unlink=True)
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = width, width*9//16, 100; sc.render.film_transparent = True
        world = bpy.data.worlds.new('Studio'); sc.world = world; s.sky = world.node_tree.nodes['Background']; s.sky.inputs[0].default_value = (.8, .87, 1, 1); s.sky.inputs[1].default_value = .22; s.softbox(world.node_tree)
        s.cam = bpy.data.objects.new('Studio', bpy.data.cameras.new('Studio')); sc.collection.objects.link(s.cam); sc.camera = s.cam; s.cam.data.clip_start, s.cam.data.clip_end = .5, 1000
        sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.view_settings.exposure = .55

    def softbox(s, t):
        """Bare metal shows only what it mirrors, so the room is a bright ceiling over a dark floor. Off for clay."""
        at, xyz, up = (t.nodes.new('ShaderNode'+k) for k in ('TexCoord', 'SeparateXYZ', 'ValToRGB')); t.links.new(at.outputs['Generated'], xyz.inputs[0]); t.links.new(xyz.outputs[2], up.inputs[0])
        e = up.color_ramp.elements; e[0].position, e[0].color = .0, (.10, .11, .13, 1); e[1].position, e[1].color = .75, (3.6, 3.7, 3.9, 1); m = e.new(.30); m.color = (.75, .78, .85, 1); s.room = up.outputs[0]

    def mode(s, name):
        t = s.sc.world.node_tree; [t.links.remove(l) for l in list(s.sky.inputs[0].links)]
        if name != 'clay':
            t.links.new(s.room, s.sky.inputs[0])
        s.sky.inputs[1].default_value = .22 if name == 'clay' else .5; s.sc.view_settings.exposure = .55 if name == 'clay' else .8

    def aim(s, at, toward):
        rot = V(toward).to_track_quat('-Z', 'Y'); s.cam.location = at; s.cam.rotation_euler = rot.to_euler(); frame = Matrix.Translation(at)@rot.to_matrix().to_4x4()
        for o in s.lights:
            bpy.data.objects.remove(o, do_unlink=True)
        s.lights = []
        for pos, aim, size, power, col in (((-60, 120, 60), (0, 0, -40), (120, 12), 90000, (1, 1, 1)), ((90, 90, 20), (5, 0, -45), (12, 90), 45000, (1, .93, .84)), ((-110, 25, 10), (0, 0, -45), (30, 60), 26000, (.85, .92, 1))):
            L = bpy.data.lights.new('Studio', 'AREA'); L.shape = 'RECTANGLE'; L.size, L.size_y = size; L.energy = power; L.color = col
            o = bpy.data.objects.new('Studio', L); s.sc.collection.objects.link(o); o.location = frame@V(pos); o.rotation_euler = (frame@V(aim)-frame@V(pos)).to_track_quat('-Z', 'Y').to_euler(); s.lights.append(o)


def shoot(path, backdrop):
    sc = bpy.context.scene; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'; sc.render.image_settings.color_depth = '8'; sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    if backdrop:
        im = bpy.data.images.load(str(path)); W, H = im.size; im.colorspace_settings.name = 'Non-Color'; a = np.empty(W*H*4, np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im)
        a = a.reshape(H, W, 4)[::-1]; g = np.linspace(.80, .58, H)[:, None, None]; write_png(path, ((a[..., :3]*a[..., 3:]+g*(1-a[..., 3:])).clip(0, 1)*255+.5).astype(np.uint8))


def frame_gun(studio, name, trig, small):
    d, off, width = (SMALL if small else VIEWS)[name]; d = V(d).normalized(); mid = trig+V(off)
    studio.cam.data.type = 'ORTHO'; studio.cam.data.ortho_scale = width; studio.aim(mid+d*60, -d)


def player_eye(R, arm, aim=False):
    """Place and direction of the player's eye."""
    base = arm.matrix_world if arm else Matrix()
    if aim:
        return base@V((R['aim_x'], 0, R['sight_z'])), base.to_3x3()@V((1, 0, 0))
    fwd, right, up, pitch, yaw, roll = R['hip']; pitch, yaw, roll = map(math.radians, (pitch, yaw, roll))
    gun = Matrix.Translation((fwd, -right, up))@Matrix.Rotation(-yaw, 4, 'Z')@Matrix.Rotation(-pitch, 4, 'Y')@Matrix.Rotation(roll, 4, 'X')
    eye = base@gun.inverted()
    return eye.translation, eye.to_3x3()@V((1, 0, 0))


def anchor(R, small):
    """The trigger. A gun without an armature is framed around its middle."""
    arm = bpy.context.scene.objects.get(R['armature'])
    if arm and R['bones']['trigger'] in arm.pose.bones:
        return (arm.matrix_world@arm.pose.bones[R['bones']['trigger']].matrix).translation
    at = [o.matrix_world@V(c) for o in gun_meshes(R) for c in o.bound_box]
    if not at:
        raise SystemExit('No gun meshes in this scene. Are they listed under skin in rig.json?')
    return V([(min(p[i] for p in at)+max(p[i] for p in at))/2 for i in range(3)])-V((SMALL if small else VIEWS)['side'][1])


def gun_meshes(R):
    return [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name not in R['skin'] and not o.get('spare') and not o.hide_render]


def is_small(R):
    x = [(o.matrix_world@V(c)).x for o in gun_meshes(R) for c in o.bound_box]
    return max(x)-min(x) < 26


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--scene', type=Path, required=True); p.add_argument('--out', type=Path, required=True); p.add_argument('--views', default='side,close,back,port'); p.add_argument('--modes', default='clay')
    p.add_argument('--width', type=int, default=1600); p.add_argument('--samples', type=int, default=96); p.add_argument('--transparent', action='store_true'); p.add_argument('--rig', type=Path)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:]); R = rig.load(a.rig); bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()), use_scripts=False); sc = bpy.context.scene; print('Rendering on', cycles(sc, a.samples))
    arm = sc.objects.get(R['armature']); small = is_small(R); trig = anchor(R, small); a.out.mkdir(parents=True, exist_ok=True); studio = Studio(a.width)
    clay = bpy.data.materials.new('Clay'); b = clay.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (.16, .16, .16, 1); b.inputs['Roughness'].default_value = .42
    for view in a.views.split(','):
        first = view in ('hip', 'aim')
        for o in sc.objects:
            if o.name in R['skin']:
                o.hide_render = not first
        if first:
            cam = studio.cam.data; cam.type = 'PERSP'; cam.angle = math.radians(R['fov' if view == 'hip' else 'aim_fov']); studio.aim(*player_eye(R, arm, view == 'aim'))
        else:
            frame_gun(studio, view, trig, small)
        for mode in a.modes.split(','):
            bpy.context.view_layer.material_override = clay if mode == 'clay' else None
            studio.mode(mode); shoot((a.out/f'{a.scene.stem}_{view}_{mode}.png').resolve(), not a.transparent); print('RENDERED', f'{a.scene.stem}_{view}_{mode}.png', flush=True)


if __name__ == '__main__':
    main()
