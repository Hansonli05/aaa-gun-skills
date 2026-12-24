"""Check that every rigid part follows exactly one bone, and that parts move (or stay still) in the clips as planned.

    python run_blender.py audit_parts.py -- --scene Gun.blend --inventory --out inventory.json
    python run_blender.py audit_parts.py -- --scene Gun.blend --plan plan.json --exhaustive --out parts.json"""
import argparse
from collections import defaultdict
from fnmatch import fnmatchcase
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig

RIG = rig.load()


def bindings(obj, arm):
    """Identify the one deform owner of every source vertex."""
    reasons = []
    if not obj.data.vertices or not obj.data.polygons:
        reasons.append('empty mesh')
    mods = [m for m in obj.modifiers if m.type == 'ARMATURE']
    if len(mods) != 1 or mods[0].object != arm:
        reasons.append('expected one Armature modifier on target rig')
    else:
        mod = mods[0]
        if (not mod.show_viewport or not mod.show_render or not mod.use_vertex_groups
                or mod.vertex_group or mod.use_bone_envelopes):
            reasons.append('disabled, masked or nonstandard armature binding')
    if obj.parent_type == 'BONE' and obj.parent:
        reasons.append('bone parent and skin can double-transform a part')
    deform = {b.name for b in arm.data.bones if b.use_deform}
    groups = {g.index: g.name for g in obj.vertex_groups if g.name in deform}
    owners = set()
    invalid = 0
    for v in obj.data.vertices:
        active = [(groups[g.group], g.weight) for g in v.groups
                  if g.group in groups and g.weight > 1e-6]
        if len(active) != 1 or abs(active[0][1] - 1.0) > 1e-5:
            invalid += 1
        owners.update(g for g, w in active)
    if invalid:
        reasons.append(f'{invalid} vertices without exactly one unit deform weight')
    if len(owners) != 1:
        reasons.append(f'expected one rigid owner, got {sorted(owners)}')
    return dict(vertices=len(obj.data.vertices), owners=sorted(owners), issues=reasons)


def inventory(arm, extra_skin):
    objects = list(bpy.context.scene.objects)
    widgets = {b.custom_shape for b in arm.pose.bones if b.custom_shape}
    skin_names = set(RIG['skin'])|set(extra_skin)
    skin = [o for o in objects if o.type == 'MESH' and o.name in skin_names]
    props = [o for o in objects if o.type == 'MESH' and o not in widgets and o not in skin]
    controls = {b.name: {'bone_parent': b.parent.name if b.parent else None,
                         'pivot': list(b.head_local), 'deform': b.use_deform}
                for b in arm.data.bones}
    return dict(rig=arm.name, controls=controls, skinned=[o.name for o in skin],
                clips={a.name: list(a.frame_range) for a in bpy.data.actions},
                objects={o.name: bindings(o, arm) for o in props})


def unique(rows, field):
    items = {row[field]: row for row in rows}
    if len(items) != len(rows) or not all(isinstance(k, str) and k for k in items):
        raise ValueError('Expected distinct named ' + field + ' entries')
    return items


def measure(arm, clip, checks):
    """Compare each control to its own first pose in a moving parent frame."""
    anim = arm.animation_data_create()
    anim.use_nla = False
    anim.action = clip
    slots = list(clip.slots)
    if len(slots) != 1:
        slots = [s for s in slots if s.identifier == 'OB' + arm.name]
    if len(slots) != 1:
        raise ValueError('Export a single armature action slot for ' + clip.name)
    anim.action_slot = slots[0]
    start, end = map(float, clip.frame_range)
    if not start.is_integer() or not end.is_integer() or end < start:
        raise ValueError('Bake to whole frames before audit ' + clip.name)
    references = {}
    result = {key: dict(translation=0., rotation_deg=0., frames=int(end-start)+1)
              for key in checks}
    scene = bpy.context.scene
    for frame in range(int(start), int(end)+1):
        scene.frame_set(frame)
        bones = arm.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones
        for key, (control, parent) in checks.items():
            mat = bones[parent].matrix.inverted() @ bones[control].matrix
            if not all(math.isfinite(x) for row in mat for x in row):
                raise ValueError(f'{clip.name} frame {frame} {control} nonfinite transform')
            if frame == start:
                references[key] = mat.copy()
            ref = references[key]
            translation = (mat.translation - ref.translation).length
            delta = ref.to_quaternion().rotation_difference(mat.to_quaternion())
            angle = math.degrees(2 * math.atan2(math.hypot(delta.x, delta.y, delta.z), abs(delta.w)))
            for label, val in (('translation', translation), ('rotation_deg', angle)):
                if val > result[key][label]:
                    result[key][label] = val
                    result[key][label + '_frame'] = frame
    return result


def audit(plan, report, arm, options):
    errors = report['errors']
    parts = unique(plan['parts'], 'id')
    actions = unique(plan['actions'], 'id')
    if plan.get('scope') == 'subset':
        report['partial'] = True
    if not parts or not actions:
        errors.append('empty part or action list')
    if plan.get('version') == 2:
        if not report['partial'] and plan.get('unresolved'):
            errors.append('Resolve open decisions before a full audit')
        if 'routing' not in plan:
            errors.append('Use the resolved plan from plan_actions.py')
        for name, action in actions.items():
            for key in action.get('moves', []):
                if name not in parts.get(key, {}).get('actions', []):
                    errors.append(f'{name}: inconsistent motion assignment for {key}')
            for key in action.get('holds', []):
                if name not in parts.get(key, {}).get('still_actions', []):
                    errors.append(f'{name}: inconsistent hold assignment for {key}')
    clip_names = [a['clip'] for a in actions.values()]
    if len(set(clip_names)) != len(clip_names):
        errors.append('duplicate action clips')
    objects = report['objects']
    owners, users, requests = {}, {}, defaultdict(dict)
    checks = report['parts'] = {}
    chosen = set(options.part or parts)
    for key in sorted(chosen - parts.keys()):
        errors.append('undeclared part ' + key)
    for key, part in parts.items():
        if key not in chosen:
            continue
        motion = part['motion']
        if motion == 'unknown' or part.get('evidence') in ('unknown', 'unreviewed'):
            errors.append(key + ': resolve unknown status before auditing')
            continue
        if motion not in ('animated', 'fixed', 'optional'):
            raise ValueError(key + ': invalid motion')
        patterns, exclude = part.get('objects', []), part.get('exclude', [])
        if not all(isinstance(v, list) and all(isinstance(p, str) and p for p in v)
                   for v in (patterns, exclude)):
            raise ValueError(key + ': invalid object patterns')
        hits = {p: [n for n in objects if fnmatchcase(n, p) and
                    not any(fnmatchcase(n, x) for x in exclude)] for p in patterns}
        names = sorted({o for matches in hits.values() for o in matches})
        moving = set(part.get('actions', []))
        stationary = set(part.get('still_actions', []))
        if not names and motion == 'optional' and not moving and not stationary:
            report['skipped'].append(key)
            continue
        if motion == 'optional':
            errors.append(f'{key}: present or active optional part must be resolved')
        if not names or not all(hits.values()):
            errors.append(f'{key}: missing object assignment or pattern {[k for k,v in hits.items() if not v]}')
        control = part.get('control')
        parent = part.get('parent') or RIG['bones']['gun']
        info = checks[key] = dict(control=control, parent=parent, objects=names, observed={})
        for name in names:
            if name in owners:
                errors.append(f'{key}: {name} already claimed by {owners[name]}')
            owners[name] = key
            if objects[name]['owners'] != [control] or objects[name]['issues']:
                errors.append(f'{key}: {name} expected {control}, got {objects[name]}')
        if motion == 'animated' and not moving:
            errors.append(f'{key}: animated part has no motion test')
        if motion == 'fixed' and moving or moving & stationary:
            errors.append(key + ': conflicting motion expectations')
        if motion == 'fixed':
            stationary.update(actions)
        if control not in report['controls'] or parent not in report['controls']:
            errors.append(f'{key}: missing control or parent {control!r}, {parent!r}')
            continue
        if part.get('new_control'):
            actual = arm.data.bones[control]
            if (not actual.parent or actual.parent.name != parent or
                    any(math.dist(getattr(actual, end + '_local'), part['new_control'][end]) > 1e-4
                        for end in ('head', 'tail'))):
                errors.append(f'{key}: new control parent, pivot or axis differs from plan')
        if moving and control == parent:
            errors.append(f'{key}: animated control cannot be the parent frame')
        shared = part.get('shared_with')
        if shared:
            primary = parts.get(shared, {})
            if shared == key or primary.get('control') != control or primary.get('shared_with'):
                errors.append(f'{key}: invalid shared_with {shared}')
        if control in users:
            prev = parts[users[control]]
            if not (motion == prev['motion'] == 'fixed' or
                    (shared or key) == (prev.get('shared_with') or users[control])):
                errors.append(f'{key}: {control} already assigned to {users[control]}')
        else:
            users[control] = key
        if motion=='animated' and options.exhaustive:
            stationary.update(set(actions) - moving)
        for action in moving | stationary:
            if action not in actions:
                errors.append(f'{key}: undeclared action {action}')
            elif parent == control and not moving:
                info['observed'][action] = dict(fixed_to_parent=True)
            else:
                requests[action][key] = (control, parent)
    if not report['partial']:
        unmatched = sorted(set(objects) - owners.keys())
        if unmatched:
            errors.append(f'Unassigned rigid meshes {unmatched}')
    for action, spec in actions.items():
        clip = bpy.data.actions.get(spec['clip'])
        if clip is None:
            errors.append(f"{action}: missing clip {spec['clip']}")
            continue
        if not requests[action]:
            continue
        for key, stats in measure(arm, clip, requests[action]).items():
            part = parts[key]
            lo = float(part.get('min_translation', .001))
            deg = float(part.get('min_rotation_deg', .05))
            if not (math.isfinite(lo) and lo > 0 and math.isfinite(deg) and deg > 0):
                raise ValueError(key + ': invalid motion thresholds')
            moved = stats['translation'] >= lo or stats['rotation_deg'] >= deg
            expected = action in part.get('actions', [])
            stats.update(expected_motion=expected, observed_motion=moved)
            checks[key]['observed'][action] = stats
            if expected != moved:
                errors.append(f'{key}: {action} ' + ('unexpected movement' if moved else 'control stayed static'))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--scene', type=Path)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--inventory', action='store_true')
    mode.add_argument('--plan', type=Path)
    ap.add_argument('--out', type=Path)
    ap.add_argument('--rig', default=RIG['armature'])
    ap.add_argument('--sweep',action='store_true',help='With --inventory, sample all prop owners relative to the receiver')
    ap.add_argument('--reference-control',default=RIG['bones']['gun'])
    ap.add_argument('--exhaustive',action='store_true',help='Treat unlisted actions as stationary for every animated part')
    ap.add_argument('--subset', action='store_true')
    ap.add_argument('--part', action='append')
    ap.add_argument('--skin', action='append', default=[])
    args = ap.parse_args(sys.argv[sys.argv.index('--')+1:])
    if args.scene:
        bpy.ops.wm.open_mainfile(filepath=str(args.scene.resolve()), use_scripts=False)
    path = Path(bpy.data.filepath)
    if not path.is_file():
        ap.error('Provide --scene or open a saved .blend')
    if args.out and (args.out.suffix.lower() != '.json' or
                     (args.plan and args.out.resolve() == args.plan.resolve())):
        ap.error('Use a separate .json output')
    arm = bpy.context.scene.objects.get(args.rig)
    if not arm or arm.type != 'ARMATURE':
        ap.error('Missing armature ' + args.rig)
    report = inventory(arm, args.skin)
    report.update(scene=str(path), scene_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  partial=bool(args.subset or args.part), errors=[], skipped=[])
    if args.sweep:
        if not args.inventory or args.reference_control not in report['controls']:
            ap.error('Use --sweep with --inventory and an existing reference control')
        owners = {n for o in report['objects'].values() for n in o['owners']}
        controls = sorted((owners | set(RIG['bones'].values())) & report['controls'].keys() - {args.reference_control})
        report['sweep_reference']=args.reference_control
        report['sweep']={}
        for name in sorted(report['clips']):
            if not name.startswith(RIG['prefix']): continue
            rows=measure(arm,bpy.data.actions[name],{n:(n,args.reference_control) for n in controls})
            for row in rows.values():
                row['moving']=row['translation']>.001 or row['rotation_deg']>.05
            report['sweep'][name]=rows
    if args.plan:
        report['exhaustive']=args.exhaustive
        report['plan_sha256'] = hashlib.sha256(args.plan.read_bytes()).hexdigest()
        audit(json.loads(args.plan.read_text(encoding='utf-8-sig')), report, arm, args)
    report['status'] = ('failed' if report['errors'] else 'inventory' if args.inventory
                        else 'partial' if report['partial'] else 'passed')
    data = json.dumps(report, indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(exist_ok=True, parents=True)
        args.out.write_text(data+'\n', encoding='utf8')
    else:
        print(data)
    print('AUDIT_PARTS', report['status'], len(report['objects']), 'rigid meshes')
    if report['errors']:
        raise ValueError(report['errors'][:8])


if __name__ == '__main__':
    main()
