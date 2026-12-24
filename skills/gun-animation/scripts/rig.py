"""Names and units of YOUR rig. Every other script asks here, so nothing else has to be edited.

    python rig.py > rig.json        writes the defaults. Change what differs, delete the rest

The file is looked up in this order: --rig where a script offers it, the variable VIEWMODEL_RIG, rig.json in the
current folder. Without a file the defaults below count.
"""
import json
import os
from pathlib import Path

FINGERS = ('thumb', 'index', 'middle', 'ring', 'pinky')
DEFAULT = dict(
    armature='Armature',            # name of the armature object
    prefix='A_',                    # clips are called prefix + weapon + action, for example A_WrenReload
    fps=60,
    skin=['Hands', 'Sleeves'],      # meshes of the arms. They are never measured or changed
    bones=dict(gun='gun', trigger='trigger', mag='mag', mag_spare='mag_spare', bolt='bolt', mag_release='mag_release',
               fire_select='fire_select', slide='slide', insert='insert', wrist_l='wrist_l', wrist_r='wrist_r'),
    arms=dict(l=['shoulder_l', 'elbow_l', 'wrist_l'], r=['shoulder_r', 'elbow_r', 'wrist_r']),
    fingers={s: [f'{f}_{i}_{s}' for f in FINGERS for i in (1, 2, 3)] for s in 'lr'},
    hip=[25., 7.5, -9., 3., -2., 0.],   # where the player's eye sees the gun: cm forward, right, up, then degrees pitch, yaw, roll
    aim_x=-23., sight_z=5.5,        # while aiming the eye sits at (aim_x, 0, sight_z)
    fov=95., aim_fov=60.,           # horizontal, degrees
)

# Rest places of the control bones when a script has to make an armature itself. They fit the starter rifle
PIVOTS = dict(gun=(0, 0, 0), trigger=(-2.14, 0, -7.43), mag=(6.94, 0, -4.6), mag_spare=(6.94, 0, -4.6), bolt=(11.16, 0, -.46), mag_release=(2.35, 0, -6.35),
              fire_select=(-4.16, 0, -5.35), slide=(23, 0, -4.2), insert=(5, 0, -8))


def load(path=None):
    path = path or os.environ.get('VIEWMODEL_RIG') or 'rig.json'
    out = json.loads(json.dumps(DEFAULT))
    if Path(path).is_file():
        own = json.loads(Path(path).read_text(encoding='utf-8-sig'))
        unknown = set(own)-set(DEFAULT)
        if unknown:
            raise ValueError(f'{path}: unknown keys {sorted(unknown)}, use {sorted(DEFAULT)}')
        for key, value in own.items():
            out[key] = {**out[key], **value} if isinstance(value, dict) else value
    elif path != 'rig.json':
        raise FileNotFoundError(f'No rig config at {path}')
    return out


if __name__ == '__main__':
    print(json.dumps(DEFAULT, indent=2))
