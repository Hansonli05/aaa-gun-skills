"""Cross-check the current motion plan against Blender geometry and optional action proofs."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan_actions import require, resolve, sha


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def verify(plan_path,audit_path,recipe_path=None,report_path=None):
    plan=read(plan_path)
    audit=read(audit_path)
    require(resolve(plan)==plan,'Plan stale or edited after routing. Resolve from the brief again.')
    require(not plan['unresolved'],'Unresolved decisions or missing mesh patterns')
    require(not audit['errors'] and audit['status'] in ('partial','passed'),'Missing successful parts audit')
    partial=plan['scope']=='subset'
    require(partial or (not audit['partial'] and audit['status']=='passed'),'Full profile requires a full audit')
    require(partial or audit.get('exhaustive'),'Run the full audit with --exhaustive')
    require(audit['plan_sha256']==sha(Path(plan_path)),'Different plan used for parts audit')
    require(audit['scene_sha256']==sha(Path(audit['scene'])),'Audited Blender scene changed')
    actions={a['clip']:a for a in plan['actions']}
    for p in plan['parts']:
        if p['motion']=='optional':continue
        key=p['id']
        require(key in audit['parts'] and audit['parts'][key]['objects'],'Unaudited part '+key)
        for name in p['actions']:
            obs=audit['parts'][key]['observed'].get(name,{})
            require(obs.get('observed_motion') and obs.get('expected_motion'),'Unproven movement '+key+' / '+name)
    require(bool(recipe_path)==bool(report_path),'Provide both recipe and report')
    checked=[]
    if recipe_path:
        recipe,report=read(recipe_path),read(report_path)
        require(report['plan_sha256']==sha(Path(recipe_path)),'Recipe changed')
        require(report['blend_sha256']==audit['scene_sha256'],'Different authored and audited scenes')
        rows={r['name']:r for r in report['actions']}
        require(len(rows)==len(report['actions'])==len(recipe['actions']) and rows,'Action count mismatch')
        for take in recipe['actions']:
            clip=take['name']
            require(clip in actions and clip in rows and clip not in checked,'Unplanned or missing take '+clip)
            a=actions[clip]
            r=rows[clip]
            require(take['mode']==r['mode']==a['route'],clip+' action route mismatch')
            require(take['source']==r['source'],clip+' wrong source')
            if a.get('source'):require(a['source']==r['source'],clip+' source differs from plan')
            if 'end' in take:require(r['samples']==take['end']+1,clip+' length changed')
            require(max(r['hold_drift']+r['readback_error'])<.05,clip+' excessive drift')
            if a.get('loop'):require(take.get('loop') and max(r['seam'])<.05,clip+' loop not proven')
            checked.append(clip)
    outside=sorted(set(actions)-set(checked))
    return {'scope':'subset' if partial else 'profile', 'scene':audit['scene'],
            'verified_recipe_actions':checked, 'other_clips_require_direct_review':outside,
            'runtime':plan['runtime']['path'],'game_verified':False}


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for field in ('plan','audit','recipe','report'):
        ap.add_argument('--'+field,type=Path,required=field in ('plan','audit'))
    args=ap.parse_args()
    try:
        print(json.dumps(verify(args.plan,args.audit,args.recipe,args.report),indent=2))
    except (KeyError,ValueError,TypeError,AttributeError,OSError) as e:
        sys.exit('Trial check failed: '+str(e))
