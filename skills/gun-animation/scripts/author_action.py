"""Create, adapt and verify Blender actions from authored keys.

    python run_blender.py author_action.py -- --scene Gun.blend --plan actions.json --out Motion.blend [--rig weapon.json]

See references/recipe.md for the recipe format. The source scene is never changed.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig
from takes import armatures_only, key_matrices, new_action, sample_bones, seek, visual_basis

RIG = rig.load()
MM = 10.          # millimetres per scene unit, set from the scene in main()
I = Matrix.Identity(4)
T = Matrix.Translation


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fields(record, allowed):
    extra = record.keys() - set(allowed.split())
    require(not extra, f'Unknown fields {extra}')


def finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def mount(arm, action):
    require(len(action.slots) == 1 and action.slots[0].target_id_type == 'OBJECT',
            f'{action.name} must be a single object action')
    anim = arm.animation_data_create()
    if anim.action:
        anim.action.use_fake_user = True
    anim.action = None
    for b in arm.pose.bones:
        b.matrix_basis = I
    anim.action = action
    anim.action_slot = action.slots[0]
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = [round(f) for f in action.frame_range]
    scene.use_preview_range = False
    seek(scene.frame_start)


def difference(a, b):
    q = a.to_quaternion().rotation_difference(b.to_quaternion())
    return ((a.translation-b.translation).length*MM,
            math.degrees(2*math.atan2(Vector((q.x,q.y,q.z)).length, abs(q.w))))


def add_delta(pose, group, delta):
    for name in group:
        pose[name] = delta @ pose[name]


def solve_arm(arm, raw, pose, side):
    """Two-bone correction. Preserve the wrist pose, source bend and lengths."""
    s, e, w = RIG['arms'][side]
    S, E, W = (raw[k].translation for k in (s, e, w))
    goal = pose[w].translation
    reach = goal-S
    d, a, b = reach.length, (E-S).length, (W-E).length
    if (goal-W).length < 1e-5:
        return
    require(abs(a-b) < d < a+b, f'Unreachable {side} wrist, {d:.1f} from the shoulder with an arm of {a+b:.1f}. Bring the target closer or move the shoulder.')
    axis = reach.normalized()
    bend = E-S-axis*(E-S).dot(axis)
    require(bend.length > 1e-4, f'Singular {side} elbow. Author a bent source pose.')
    x = (a*a-b*b+d*d)/(2*d)
    elbow = S+axis*x+bend.normalized()*math.sqrt(max(0.,a*a-x*x))
    for name, skip, origin, dest, before, after in (
            (s,e,S,S,E-S,elbow-S), (e,w,E,elbow,W-E,goal-elbow)):
        delta = T(dest) @ before.rotation_difference(after).to_matrix().to_4x4() @ T(-origin)
        for n in descendants(arm, name) - descendants(arm, skip):
            pose[n] = delta @ raw[n]


def descendants(arm, name):
    require(name in arm.data.bones, f'Missing bone {name}. Bind a rig revision before animating it.')
    return {name} | {c.name for c in arm.data.bones[name].children_recursive}


def check_times(keys, end, size):
    require(len(keys)>=2 and all(len(k)==size and type(k[0])==int and all(map(finite,k)) for k in keys),
            'Expected numeric keys with integer output frames')
    require(keys[0][0]==0 and keys[-1][0]==end and all(a[0]<b[0] for a,b in zip(keys,keys[1:])),
            f'Keys must span frames 0..{end} in strict order')


def segment(keys, t):
    for a,b in zip(keys,keys[1:]):
        if a[0] <= t <= b[0]:
            return a,b,(t-a[0])/(b[0]-a[0])
    raise ValueError('Frame outside keys')


def prepare_track(arm, t, end):
    fields(t, 'roots pivot space keys ease')
    roots = t['roots']
    require(isinstance(roots,list) and roots, 'Specify one or more subtree roots')
    moved = set()
    for n in roots:
        group = descendants(arm, n)
        require(not moved.intersection(group), f'Overlapping roots at {n}')
        moved.update(group)
    pivot = t.get('pivot', roots[0])
    space = t.get('space')
    for n in (pivot,space):
        if n is not None:
            descendants(arm,n)
    keys = t['keys']
    check_times(keys,end,7)
    ease = t.get('ease','smooth')
    require(ease in ('smooth','linear'), 'Choose smooth or linear')
    transforms = [(f, Vector(k[:3]), Euler(tuple(map(math.radians,k[3:])),'XYZ').to_quaternion())
                  for f,*k in keys]

    def apply(frame, pose):
        a,b,u = segment(transforms,frame)
        if ease=='smooth':
            u = u*u*(3-2*u)
        basis = pose[space].to_quaternion().to_matrix().to_4x4() if space else I
        loc = a[1].lerp(b[1],u)
        rot = a[2].slerp(b[2],u)
        center = T(pose[pivot].translation)
        delta = center @ basis @ T(loc) @ rot.to_matrix().to_4x4() @ basis.inverted() @ center.inverted()
        add_delta(pose,moved,delta)
    return apply


def prepare_hold(arm, record, end):
    fields(record, 'follower target start stop release')
    f,t = record['follower'],record['target']
    group = descendants(arm,f)
    require(t in arm.data.bones and t not in group, f'Invalid target {t} for {f}')
    start,stop = record['start'],record['stop']
    release = record.get('release',stop)
    require(all(type(i)==int for i in (start,stop,release)) and 0<=start<stop<=release<=end, 'Invalid hold range')
    offset = None

    def apply(frame,pose):
        nonlocal offset
        if frame==start:
            offset = pose[t].inverted() @ pose[f]
        if start<frame<=release:
            wanted = pose[t] @ offset
            if frame>stop:
                u = (frame-stop)/(release-stop)
                wanted = wanted.lerp(pose[f],u*u*(3-2*u))
            add_delta(pose,group,wanted @ pose[f].inverted())
    return apply


def create(arm, spec):
    fields(spec, 'name source mode end source_frame map tracks holds markers ik loop watch max_step_mm max_step_deg')
    name,mode,source = spec['name'],spec['mode'],spec['source']
    require(isinstance(name,str) and name and name not in bpy.data.actions and len(name.encode())<=63,
            f'Expected unique action name {name}')
    require(mode in ('create','adapt','reuse'), f'Unknown mode {mode}')
    require(source in bpy.data.actions, f'Missing source {source}')
    act = bpy.data.actions[source]
    act.use_fake_user = True
    mount(arm,act)
    lo,hi = map(float, act.frame_range)
    end = spec.get('end',round(hi))
    require(type(end)==int and end>=1, 'Use a positive integer end frame')
    if mode=='create':
        require('end' in spec and 'source_frame' in spec and 'map' not in spec, 'Create from one held pose')
        mapping = [[0,spec['source_frame']],[end,spec['source_frame']]]
    else:
        require('source_frame' not in spec, 'Use map to adapt an existing performance')
        mapping = spec.get('map',[[0,lo],[end,hi]])
    check_times(mapping,end,2)
    require(all(lo<=k[1]<=hi for k in mapping), f'Mapping extends beyond {source}')
    holds = spec.get('holds',[])
    if mode=='reuse':
        require(lo==0 and hi==end and not any(k in spec for k in ('map','tracks','holds','ik','markers')),
                'Reuse preserves the source action')
    if mode=='adapt':
        require(mapping[0][1]!=mapping[-1][1] or len(set(k[1] for k in mapping))>1,
                'Use create for a static source pose')
    steps = [prepare_track(arm,t,end) for t in spec.get('tracks',[])]
    steps += [prepare_hold(arm,h,end) for h in holds]
    watch = spec.get('watch', [RIG['bones'][k] for k in ('wrist_l','wrist_r','gun') if RIG['bones'][k] in arm.data.bones])
    require(isinstance(watch,list) and watch and all(n in arm.data.bones for n in watch), 'Invalid watch list')
    markers = spec.get('markers',{})
    require(all(type(t)==int and 0<=t<=end for t in markers.values()), 'Invalid marker')
    poses = []
    changed = False
    for frame in range(end+1):
        a,b,u = segment(mapping,frame)
        at = a[1]+(b[1]-a[1])*u
        seek(at)
        raw = sample_bones(arm)
        pose = {n:p.copy() for n,p in raw.items()}
        for fn in steps:
            fn(frame,pose)
        for side in spec.get('ik',[]):
            require(side in RIG['arms'], 'ik takes the arm names of the rig config: '+', '.join(RIG['arms']))
            try:
                solve_arm(arm,raw,pose,side)
            except ValueError as error:
                raise ValueError(f'{name} frame {frame}: {error}') from None
        if not changed:
            changed = any(max(difference(pose[n],raw[n]))>.005 for n in pose)
        poses.append(pose)
    if mode=='reuse':
        new = act.copy()
        new.name = name
    else:
        # Retiming is a valid adaptation only if its sampled performance changes.
        if not changed and mode=='adapt':
            for frame,pose in enumerate(poses):
                seek(lo+(hi-lo)*frame/end)
                if any(max(difference(pose[n],b.matrix))>.005 for n,b in arm.pose.bones.items()):
                    changed=True
                    break
        require(changed or (mode=='adapt' and end!=hi-lo and
                any(max(difference(p[n],poses[0][n]))>.005 for p in poses for n in p)),
                f'{mode} left the performance unchanged')
        arm.animation_data.action=None
        bag = new_action(arm,name)
        for bone in arm.data.bones:
            key_matrices(bag,bone.name,range(end+1),[visual_basis(bone,p) for p in poses])
        new=arm.animation_data.action
        new.use_frame_range=True
        new.frame_start,new.frame_end=0,end
        for cue,t in markers.items():
            new.pose_markers.new(cue).frame=t
    require(new.name==name,'Action name truncated or conflicted')
    new.use_fake_user=True
    return poses

def verify(arm, spec, expected):
    name = spec['name']
    mount(arm,bpy.data.actions[name])
    holds = spec.get('holds',[])
    watch = spec.get('watch',[RIG['bones'][k] for k in ('wrist_l','wrist_r','gun') if RIG['bones'][k] in arm.data.bones])
    limits = [spec[k] for k in ('max_step_mm','max_step_deg')]
    require(all(finite(x) and x>0 for x in limits), 'Declare positive per-frame motion limits')
    prev = None
    peak = {n:[0.,0.] for n in watch}
    travel = {n:[0.,0.] for n in watch}
    offsets = {}
    error = [0.,0.]
    contact = [0.,0.]
    for frame,ref in enumerate(expected):
        seek(frame)
        pose=sample_bones(arm)
        if frame==0:
            first=pose
        for n,p in pose.items():
            require(all(math.isfinite(v) for row in p for v in row), f'Invalid pose {n} at {frame}')
            error=list(map(max,error,difference(p,ref[n])))
            require((p.to_scale()-ref[n].to_scale()).length<.001,f'Scale changed on {n} at {frame}')
        for index,h in enumerate(holds):
            if h['start']<=frame<=h['stop']:
                rel=pose[h['target']].inverted() @ pose[h['follower']]
                contact=list(map(max,contact,difference(rel,offsets.setdefault(index,rel))))
        if prev:
            for n in watch:
                peak[n]=list(map(max,peak[n],difference(prev[n],pose[n])))
                travel[n]=list(map(max,travel[n],difference(first[n],pose[n])))
                require(all(a<=b for a,b in zip(peak[n],limits)),
                        f'{n} jumps on {name} frame {frame}, observed {peak[n]} vs {limits}')
        prev=pose
    require(max(error)<.05, f'Baked pose differs in {name}, {error}')
    require(max(contact)<.05, f'Hold drift in {name}, {contact}')
    seam=[max(difference(first[n],pose[n])[i] for n in first) for i in range(2)]
    if spec.get('loop'):
        require(max(seam)<.05, f'Loop seam in {name}, {seam}')
    if spec['mode']!='reuse':
        require(any(max(v)>.01 for v in travel.values()), f'No measurable performance on watched bones of {name}')
    return dict(name=name,mode=spec['mode'],source=spec['source'],samples=len(expected),
                units=['mm','degrees'],readback_error=error,hold_drift=contact,
                seam=seam,max_step=peak,max_displacement=travel)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('scene','plan','out'):
        parser.add_argument('--'+name,required=True,type=Path)
    parser.add_argument('--rig',type=Path,help='rig config, default weapon.json in the current folder')
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    global RIG, MM
    RIG=rig.load(args.rig)
    scene,plan,out=(p.resolve() for p in (args.scene,args.plan,args.out))
    report=out.with_suffix('.report.json')
    require(out.suffix=='.blend' and not out.exists() and not report.exists(), 'Choose a fresh .blend output name')
    require(bpy.app.background, 'Run in a dedicated background process')
    recipe=json.loads(plan.read_text(encoding='utf-8-sig'))
    fields(recipe,'armature actions')
    require(recipe['actions'], 'No actions requested')
    armature=recipe.get('armature',RIG['armature'])
    bpy.ops.wm.open_mainfile(filepath=str(scene),use_scripts=False)
    sc=bpy.context.scene
    require(abs(sc.render.fps/sc.render.fps_base-RIG['fps'])<1e-6, f"The scene does not run at {RIG['fps']} fps, see the rig config")
    MM=1000*sc.unit_settings.scale_length
    arm=sc.objects[armature]
    require(all(p.rotation_mode=='QUATERNION' and not p.constraints for p in arm.pose.bones)
            and not (arm.animation_data and (arm.animation_data.nla_tracks or arm.animation_data.drivers)),
            'Bake constraints, driver and NLA layers to single-slot quaternion actions before editing')
    expected=[]
    with armatures_only():
        for spec in recipe['actions']:
            print('Authoring',spec['name'],flush=True)
            poses=create(arm,spec)
            verify(arm,spec,poses)
            expected.append(poses)
    mount(arm,bpy.data.actions[recipe['actions'][0]['name']])
    out.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out),compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(out),use_scripts=False)
    arm=bpy.context.scene.objects[armature]
    with armatures_only():
        rows=[verify(arm,spec,poses) for spec,poses in zip(recipe['actions'],expected)]
    results=dict(scope='Blender action proof only',source_sha256=digest(scene),
                 plan_sha256=digest(plan),blend_sha256=digest(out),actions=rows)
    with report.open('x',encoding='utf8') as fh:
        json.dump(results,fh,indent=2,allow_nan=False)
    print('Readback passed',report)


if __name__=='__main__':
    main()

