"""Blender: what the player sees during a clip, as one picture, and how much the hands hide.

    python run_blender.py clip_strip.py -- --scene Motion.blend --clip A_WrenInspect --out inspect.png [--count 16]

Frames run from left to right, then down. The camera is the player's eye at the hip (hip and fov in rig.json).
The numbers are hints, not a gate: open the picture and watch the clip as well.
"""
import argparse
import math
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig
from patches import write_png
from render_views import Studio, cycles, gun_meshes, player_eye

W, H, ACROSS = 480, 270, 4


def shot():
    sc = bpy.context.scene; path = Path(bpy.app.tempdir)/'strip.png'; s = sc.render.image_settings; s.file_format, s.color_mode, s.color_depth = 'PNG', 'RGBA', '8'; sc.render.filepath = str(path); bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(str(path)); im.colorspace_settings.name = 'Non-Color'; a = np.empty(W*H*4, np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im)
    return a.reshape(H, W, 4)[::-1]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('--scene', type=Path, required=True); p.add_argument('--clip', required=True); p.add_argument('--out', type=Path, required=True); p.add_argument('--count', type=int, default=16); p.add_argument('--rig', type=Path)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:]); R = rig.load(a.rig); bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()), use_scripts=False); sc = bpy.context.scene; arm = sc.objects[R['armature']]
    act = bpy.data.actions.get(a.clip)
    if act is None:
        raise SystemExit(f'No action {a.clip}. This scene has: {", ".join(sorted(x.name for x in bpy.data.actions))}')
    for b in arm.pose.bones:
        b.matrix_basis.identity()
    ad = arm.animation_data_create(); ad.action = act; ad.action_slot = act.slots[0]; lo, hi = map(int, act.frame_range); frames = sorted({round(v) for v in np.linspace(lo, hi, a.count)})
    cycles(sc, 16); studio = Studio(W); studio.mode('full'); cam = studio.cam.data; cam.type = 'PERSP'; cam.angle = math.radians(R['fov']); eye, ahead = player_eye(R, arm); studio.aim(eye, ahead)
    guns = gun_meshes(R); hands = [sc.objects[n] for n in R['skin'] if n in sc.objects]; clay = bpy.data.materials.new('Clay'); clay.diffuse_color = (.2, .2, .2, 1); tiles, notes = [], []
    # the gun in light gray, so a hand in front of it can be told apart
    ink = bpy.data.materials.new('Ink'); t = ink.node_tree; t.nodes.clear(); e = t.nodes.new('ShaderNodeEmission'); t.links.new(e.outputs[0], t.nodes.new('ShaderNodeOutputMaterial').inputs[0])
    for f in frames:
        sc.frame_set(f); full = shot(); back = np.linspace(.80, .58, H)[:, None, None]; tiles.append(((full[..., :3]*full[..., 3:]+back*(1-full[..., 3:])).clip(0, 1)*255).astype(np.uint8))
        if guns and hands:
            keep = [(o, list(o.data.materials)) for o in guns+hands]; samples = sc.cycles.samples; sc.cycles.samples = 2
            for o in guns+hands:
                o.data.materials.clear(); o.data.materials.append(ink if o in guns else None)
            hold = [(o, o.is_holdout) for o in hands]
            for o in hands:
                o.is_holdout = True
            seen = (shot()[..., 3] > .5).sum()
            for o in hands:
                o.hide_render = True
            alone = (shot()[..., 3] > .5).sum()
            for o, was in hold:
                o.is_holdout = was; o.hide_render = False
            for o, mats in keep:
                o.data.materials.clear(); [o.data.materials.append(m) for m in mats]
            sc.cycles.samples = samples; hidden = 1-seen/max(alone, 1); dg = bpy.context.evaluated_depsgraph_get(); near = 1e9
            for o in hands:
                ev = o.evaluated_get(dg); me = ev.to_mesh(); co = np.empty(len(me.vertices)*3, np.float32); me.vertices.foreach_get('co', co); m = np.array(ev.matrix_world); d = co.reshape(-1, 3)@m[:3, :3].T+m[:3, 3]-np.array(eye); ahead_of = d@np.array(ahead) > 0; ev.to_mesh_clear()
                near = min(near, float(np.linalg.norm(d[ahead_of], axis=1).min())) if ahead_of.any() else near
            notes.append((f, hidden, near)); print(f'  frame {f:4}  hands hide {hidden*100:3.0f} % of the gun, nearest point {near:5.1f} cm from the eye', flush=True)
    names = [R['bones'][k] for k in ('gun', 'wrist_l', 'wrist_r') if R['bones'][k] in arm.pose.bones]; last, worst = None, (0, 0, '')
    for o in guns+hands:
        o.hide_viewport = True
    for f in range(lo, hi+1):
        sc.frame_set(f); now = {n: arm.pose.bones[n].matrix.translation.copy() for n in names}
        worst = max(worst, *((round((now[n]-last[n]).length, 1), f, n) for n in names)) if last else worst; last = now
    rows = [tiles[i:i+ACROSS] for i in range(0, len(tiles), ACROSS)]; rows[-1] += [np.full((H, W, 3), 200, np.uint8)]*(ACROSS-len(rows[-1])); a.out.parent.mkdir(parents=True, exist_ok=True); write_png(a.out, np.vstack([np.hstack(r) for r in rows]))
    print(f'STRIP {a.out}, frames {frames}')
    print(f'  Fastest step: {worst[2]} moves {worst[0]} cm in one frame, at frame {worst[1]}'+('. LOOK: more than 6 cm reads as a jump' if worst[0] > 6 else ''))
    for f, hidden, near in notes:
        if hidden > .4:
            print(f'  LOOK at frame {f}: the hands hide {hidden*100:.0f} % of the gun, 40 is the most')
        if near < 4:
            print(f'  LOOK at frame {f}: a hand is {near:.1f} cm from the eye, keep 4')


if __name__ == '__main__':
    main()
