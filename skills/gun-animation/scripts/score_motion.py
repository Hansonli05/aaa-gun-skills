"""Blender: the hand gate. Is the draw a real action, and does the inspect look alive?

    python run_blender.py score_motion.py -- --scene Motion.blend --inspect A_WrenInspect --draw A_WrenRaise
    python run_blender.py score_motion.py -- --scene Motion.blend --clips "A_WrenReload,A_WrenFire"       numbers only, no goals

It samples the bones, not the pictures. It cannot see a thumb inside the handguard: watch the clip as well.
PASS or FAIL, exit code 0 or 2. Motion.json beside the scene keeps the numbers.
"""
import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig
from takes import armatures_only

GOALS = dict(inspect=[('separate moves', 'moves', 8), ('fastest turn, deg/s', 'peak_deg_s', 400), ('support hand travel, cm', 'support_hand_cm', 40), ('left finger joints', 'left_joints', 10), ('right finger joints', 'right_joints', 5)],
             draw=[('support hand travel, cm', 'support_hand_cm', 15), ('left finger joints', 'left_joints', 3)])


def rot(M):
    A = M[..., :3, :3]; s = np.linalg.norm(A, axis=-2, keepdims=True)
    return A/np.maximum(s, 1e-9), s[..., 0, :].mean(-1)


def angle(A, B):
    return np.degrees(np.arccos(np.clip((np.einsum('...ij,...ij', A, B)-1)/2, -1, 1)))


def smooth(v, n=5):
    return np.convolve(np.pad(v, n//2, 'edge'), np.ones(n)/n, 'valid') if len(v) > n else v


def moves(speed, floor=12.):
    """Separate pushes: peaks above the floor with a dip to 60 % between neighbours."""
    s = smooth(speed); out = []
    for i in range(1, len(s)-1):
        if s[i] >= s[i-1] and s[i] > s[i+1] and s[i] > floor:
            if out and s[out[-1]:i+1].min() > .6*min(s[out[-1]], s[i]):
                out[-1] = i if s[i] > s[out[-1]] else out[-1]
            else:
                out.append(i)
    return out


def measure(arm, clip, R):
    act = bpy.data.actions.get(clip)
    if act is None:
        raise SystemExit(f'No action {clip}. This scene has: {", ".join(sorted(a.name for a in bpy.data.actions))}')
    sc = bpy.context.scene; B = R['bones']; dt = 1/R['fps']; cm = 100*sc.unit_settings.scale_length
    for b in arm.pose.bones:
        b.matrix_basis.identity()
    ad = arm.animation_data_create(); ad.action = act; ad.action_slot = act.slots[0]; lo, hi = map(int, act.frame_range); names = [b.name for b in arm.pose.bones]; ix = {n: i for i, n in enumerate(names)}
    M = np.empty((hi-lo+1, len(names), 4, 4))
    for f in range(lo, hi+1):
        sc.frame_set(f); M[f-lo] = [np.array(b.matrix) for b in arm.pose.bones]
    if hi-lo < 2:
        raise SystemExit(f'{clip} is a still pose')
    G = M[:, ix[B['gun']]]; Rg, _ = rot(G); v = np.linalg.norm(np.diff(G[:, :3, 3], axis=0), axis=1)*cm/dt; w = angle(Rg[1:], Rg[:-1])/dt
    beat = moves(v+np.radians(w)*25)              # a 25 cm lever turns degrees into the travel seen at the ends of the gun
    r = dict(seconds=round((hi-lo)*dt, 2), moves=len(beat), at=[int(i) for i in beat], peak_deg_s=round(float(smooth(w).max())), peak_cm_s=round(float(smooth(v).max()))); inv = np.linalg.inv(G)
    for side, bone in (('support', B['wrist_l']), ('firing', B['wrist_r'])):
        if bone in ix:
            H = inv@M[:, ix[bone]]; r[side+'_hand_cm'] = round(float(np.linalg.norm(np.diff(H[:, :3, 3], axis=0), axis=1).sum()*cm), 1)
    for side, key in (('l', 'left_joints'), ('r', 'right_joints')):
        used = 0
        for n in R['fingers'][side]:
            if n in ix and arm.data.bones[n].parent:
                q, _ = rot(np.linalg.inv(M[:, ix[arm.data.bones[n].parent.name]])@M[:, ix[n]]); used += float(angle(q[1:], q[:-1]).sum()) > 3
        r[key] = used
    parts = {}
    for role in ('trigger', 'mag', 'mag_spare', 'bolt', 'mag_release', 'fire_select', 'slide', 'insert'):
        if B[role] in ix:
            L = inv@M[:, ix[B[role]]]; q, _ = rot(L); d = np.linalg.norm(L[:, :3, 3]-L[0, :3, 3], axis=1).max()*cm; t = angle(q, q[:1]).max()
            if d > .02 or t > .5:
                parts[B[role]] = [round(float(d), 2), round(float(t), 1)]
    r['moving_parts'] = parts
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('--scene', type=Path, required=True); p.add_argument('--inspect'); p.add_argument('--draw'); p.add_argument('--clips', default=''); p.add_argument('--rig', type=Path)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:]); R = rig.load(a.rig); bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()), use_scripts=False); arm = bpy.context.scene.objects[R['armature']]; out, missed = {}, []
    jobs = [(k, getattr(a, k)) for k in ('inspect', 'draw') if getattr(a, k)]+[(None, c) for c in a.clips.split(',') if c]
    if not jobs:
        raise SystemExit('Name a clip with --inspect, --draw or --clips')
    with armatures_only():
        for kind, clip in jobs:
            r = out[clip] = measure(arm, clip, R); print(f"\n{clip}  {r['seconds']} s, moves at frames {r['at']}, moving parts (cm, degrees) {r['moving_parts']}")
            for title, key, goal in GOALS.get(kind, [(k, k, None) for k in ('moves', 'peak_deg_s', 'support_hand_cm', 'left_joints', 'right_joints')]):
                v = r.get(key, 0); ok = goal is None or v >= goal; print(f"  {title:26} {v:7g}  {'' if goal is None else f'goal {goal:g} or more':18} {'' if goal is None else 'ok' if ok else 'MISSED'}"); ok or missed.append(f'{clip}: {title}')
    a.scene.with_name('Motion.json').write_text(json.dumps(dict(clips=out, missed=missed), indent=1), encoding='utf8'); print('PASS' if not missed else 'FAIL: '+'; '.join(missed), flush=True); sys.exit(2 if missed else 0)


if __name__ == '__main__':
    main()
