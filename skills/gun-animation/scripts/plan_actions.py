"""Plan the actions of a gun: which parts move, and which clips to reuse, adapt or create.

    python plan_actions.py draft --kit Wren --reference photo.png --preset rifle --out brief.json
    python plan_actions.py resolve brief.json --out plan.json

The draft is a proposal. It does not look at the picture: you or the agent review it. Everything describes virtual art.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig

RIG = rig.load()
B = RIG['bones']
GUN = B['gun']

# A signature describes ordered on-screen contacts. A different order or hand
# creates a new performance, even for an unchanged weapon family or action ID.
CARRY = ['Raise','Drop','Carry','CarryWorld','Aim','Idle']
FIRE = ['Fire','FireCarry','FireADS','FireCarryADS']
RELOAD = ['Reload','Empty']
INSPECT = ['Inspect','InspectEmpty']
RIFLE = CARRY + FIRE + RELOAD + INSPECT
DONOR = {name:[f'both.{name}.body'] for name in CARRY}
DONOR.update({name:['right.press.trigger','both.recover.body'] for name in FIRE})
EXCHANGE = ['left.release.support','left.catch.mag','left.present.spare','left.regrip.support']
DONOR.update(Reload=EXCHANGE,Empty=EXCHANGE[:-1]+['left.touch.handle',EXCHANGE[-1]])
DONOR.update({name:['left.release.support','left.show.mag','left.regrip.support'] for name in INSPECT})
KNOWN = {B[k] for k in ('gun','trigger','mag','mag_spare','bolt','mag_release','fire_select')}
MOVES = {n:[] for n in CARRY}
MOVES.update({n:['trigger'] for n in FIRE})
MOVES.update(Reload=['mag','spare'],Empty=['mag','spare','handle'],Inspect=['mag'],InspectEmpty=['mag'])
PRESETS = ('rifle','smg','alternate','pump','custom')


def require(condition,message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def reference(path):
    p=Path(path).resolve(strict=True)
    require(p.is_file() and p.stat().st_size>0,'Empty reference')
    return {'file':str(p),'sha256':sha(p)}


def draft(kit,preset,ref):
    parts=[]
    actions=[]
    def part(pid, ctrl, pivot, verb='', motion=None):
        parts.append(dict(id=pid, motion=motion or ('fixed' if ctrl==GUN else 'animated'),
                          evidence='unreviewed', control=ctrl, parent=GUN,
                          pivot=pivot, travel=verb or 'rigid', objects=[]))
    def act(name, moves=(), beats=None, changes=None, start='ready', end='ready',
            cancel='blend to prior ready pose', event='', loop=False):
        actions.append(dict(id=name, donor=name if name in DONOR else None, moves=list(moves),
                            beats=list(DONOR[name] if beats is None else beats),
                            changes=list(changes if changes is not None else ['grip fit']),
                            start=start,end=end,interrupt=cancel,commit=event,loop=loop))
    part('body',GUN,'receiver reference')
    if preset!='custom':
        part('stock',GUN,'shoulder contact')
        part('trigger',B['trigger'],'existing trigger pivot','rotate')
        if preset=='pump':
            part('support',B['slide'],'moving palm target','slide')
            part('insert',B['insert'],'hand-held prop','transfer')
        else:
            part('support',GUN,'fore-end contact')
            part('mag',B['mag'],'installed magazine','detach and return')
            part('spare',B['mag_spare'],'spare magazine','hand transfer')
            part('handle',B['bolt'],'charging control','slide')
        changes=['shorter support reach','carry clearance'] if preset=='smg' else ['grip fit']
        for name in CARRY:
            act(name,changes=changes,start='lowered' if name=='Raise' else 'ready',
                end='lowered' if name=='Drop' else 'ready')
        for name in FIRE:
            act(name,['trigger'],changes=changes,end='cycle_due' if preset=='pump' else 'ready',
                event='shot cue',cancel='finish the shot cue once')
        if preset=='pump':
            act('Cycle',['support'],['left.follow.support','left.return.support'],
                start='cycle_due',event='cycle complete',cancel='resume pending cycle')
            act('LoadStart',beats=['left.release.support','right.hold.body'],end='loading',
                cancel='recover without awarding a unit')
            act('LoadOne',['insert'],['left.present.insert','left.release.insert'],
                start='loading',end='loading',loop=True,event='one unit per accepted insert',
                cancel='before commit discard preview, after commit keep unit and exit')
            actions[-1].update(gameplay_change=True,entry_action='LoadStart',exit_action='LoadEnd')
            act('LoadEnd',beats=['left.regrip.support'],start='loading',cancel='recover to ready')
            for name in INSPECT:
                act(name,beats=['both.turn.body','left.show.support','both.return.body'])
        else:
            for name in RELOAD:
                seq=list(DONOR[name])
                if preset=='alternate':
                    seq[1]='left.rotate.mag'
                    seq.insert(3,'left.rock.spare')
                act(name,['mag','spare']+(['handle'] if name=='Empty' else []),seq,changes,
                    event='refill once on valid server completion',cancel='no refill on cancel before completion, recover the visible prop')
            for name in INSPECT:
                act(name,['mag'],changes=changes)
    return dict(version=2,kit=kit,starting_point=preset,reference=reference(ref),
                review='',scope='full',parts=parts,actions=actions)


def index(items,kind):
    require(isinstance(items,list) and items,'Missing '+kind)
    result={}
    for row in items:
        k=row['id']
        require(isinstance(k,str) and re.fullmatch('[A-Za-z][A-Za-z0-9_]*',k),'Bad '+kind+' ID')
        require(k.casefold() not in {x.casefold() for x in result},'Duplicate '+kind+' '+k)
        result[k]=row
    return result


def texts(values,where):
    require(isinstance(values,list) and all(isinstance(x,str) and x.strip() for x in values),where)
    require(len(set(values))==len(values),'Duplicate value in '+where)


def present(s):
    return isinstance(s,str) and bool(s.strip())


def resolve(raw):
    p=copy.deepcopy(raw)
    require(p.get('version')==2 and p['scope'] in ('full','subset'),'Use a v2 full or subset brief')
    kit=p['kit']
    require(re.fullmatch('[A-Z][A-Za-z0-9]{1,25}',kit),'Invalid kit ID')
    require(sha(Path(p['reference']['file']))==p['reference']['sha256'],'Reference changed since intake')
    require(present(p['review']),'Review the supplied image or mesh and record visual decisions')
    parts=index(p['parts'],'part')
    actions=index(p['actions'],'action')
    sweep=p.get('donor_sweep')
    inv=None
    if sweep:
        f=Path(sweep['file'])
        require(sha(f)==sweep['sha256'],'Donor sweep changed')
        inv=json.loads(f.read_text(encoding='utf-8-sig'))
        require(inv.get('status')=='inventory' and inv.get('sweep') and inv.get('sweep_reference')==GUN,'Expected a receiver-relative sweep')
        require(inv['scene_sha256']==sha(Path(inv['scene'])),'Donor scene changed since sweep')
    reasons=[]
    pending=[]
    used={}
    for pid,r in parts.items():
        kind=r['motion']
        require(kind in ('fixed','animated','optional','unknown'),pid+' has invalid motion')
        require(r.get('evidence') in ('visible','inferred','confirmed','unknown'),pid+' needs reference evidence')
        r['actions']=[]
        if kind=='unknown' or r['evidence']=='unknown':
            pending.append('unresolved '+pid)
            continue
        if kind=='optional':
            require(present(r.get('reason')),pid+' needs a reason for omission')
            continue
        for k in ('control','parent','pivot','travel'):
            require(present(r.get(k)),pid+' missing '+k)
        texts(r.get('objects'),pid+' mesh patterns')
        if not r['objects']:pending.append('select meshes for '+pid)
        ctrl=r['control']
        if kind=='animated':
            require(ctrl!=r['parent'] and ctrl!=GUN,pid+' needs an independent motion control')
            owner=r.get('shared_with',pid)
            require(owner in parts and parts[owner].get('control')==ctrl and parts[owner]['motion']=='animated',
                    pid+' has inconsistent shared control')
            require(ctrl not in used or used[ctrl]==owner,'Shared control needs a declared rigid group: '+ctrl)
            used[ctrl]=owner
        if ctrl not in KNOWN or 'new_control' in r:
            reasons.append('review rig control '+ctrl)
    def active(pid):
        return pid in parts and parts[pid]['motion'] in ('animated','fixed') and parts[pid]['evidence']!='unknown'
    for name,a in actions.items():
        for k in ('start','end','interrupt'):
            require(present(a.get(k)),name+' missing '+k)
        for k in ('moves','changes'):
            texts(a[k],name+' '+k)
        require(isinstance(a['beats'],list) and a['beats'],name+' needs contact beats')
        for beat in a['beats']:
            nodes=beat.split('.') if isinstance(beat,str) else []
            require(len(nodes)==3 and all(nodes) and active(nodes[-1]),name+' has invalid contact '+str(beat))
        for pid in a['moves']:
            require(active(pid) and parts[pid]['motion']=='animated',name+' moves inactive or fixed '+pid)
            parts[pid]['actions'].append(name)
        texts(a.get('holds',[]),name+' stationary parts')
        for pid in a.get('holds',[]):
            require(active(pid) and pid not in a['moves'],name+' has invalid stationary part '+pid)
        require(type(a['loop']) is bool,name+' invalid loop')
        if a['loop']:
            require(a['start']==a['end'],name+' loop needs matching state at both ends')
            if a.get('gameplay_change') or name=='LoadOne':
                require(present(a.get('commit')),name+' needs an event for every repetition')
                ent=a.get('entry_action')
                out=a.get('exit_action')
                require(ent in actions and out in actions and len({ent,out,name})==3,
                        name+' needs separate entry_action and exit_action IDs')
                require(actions[ent]['end']==a['start'] and actions[out]['start']==a['end']
                        and actions[ent]['start']!=a['start'] and actions[out]['end']!=a['end'],
                        name+' has incompatible entry or exit states')
                reasons.append(name+' requires repeat and interruption logic')
            elif name not in ('Idle','Carry','CarryWorld'):
                reasons.append(name+' needs a cosmetic loop')
        elif name=='LoadOne' and p.get('starting_point')=='pump':
            raise ValueError('LoadOne must loop for the repeatable preset')
        if name in RELOAD+FIRE or a.get('donor') in RELOAD+FIRE or a.get('gameplay_change'):
            require(present(a.get('commit')),name+' needs a gameplay cue')
        donor=a.get('donor')
        require(donor is None or donor in DONOR,name+' unknown donor slot')
        observed=False
        same_moves=set(MOVES.get(donor,[]))==set(a['moves'])
        if donor and inv:
            clip=a.get('source_clip') or sweep['prefix']+donor
            require(clip in inv['sweep'],name+' missing donor clip '+clip)
            observed=True
            measured=sorted(c for c,row in inv['sweep'][clip].items() if row['moving'] and c not in (B['wrist_l'],B['wrist_r']))
            frames=list(inv['clips'][clip])
            same_moves=(set(measured)=={parts[k]['control'] for k in a['moves']} and
                        a.get('frames',frames)==frames)
            a['donor_motion']={'clip':clip,'moving_controls':measured,'frames':frames}
        if donor is None or DONOR[donor]!=a['beats'] or a.get('author_new') or (not observed and not set(MOVES[donor]).issubset(a['moves'])):
            route='create'
            why='new contact order, changed targets, missing performance or explicit direction'
        elif a['changes'] or not same_moves or a['start']!=('lowered' if donor=='Raise' else 'ready') or a['end']!=('lowered' if donor=='Drop' else 'ready'):
            route='adapt'
            why=', '.join(a['changes']) or ('changed controls or frame range' if not same_moves else 'changed action boundary')
        else:
            route='reuse'
            why='matching contacts and no declared fit changes'
        a.update(clip=RIG['prefix']+kit+name,route=route,reason=why)
        if name not in RIFLE:reasons.append('new action '+name)
        if a.get('runtime_change'):reasons.append('new game rules for '+name)
        if name in RIFLE and (a['start']!=('lowered' if name=='Raise' else 'ready') or a['end']!=('lowered' if name=='Drop' else 'ready')):
            reasons.append('changed transition '+name)
    for pid,r in parts.items():
        if r.get('shared_with'):
            owner=parts[r['shared_with']]
            require(owner.get('shared_with') is None and owner is not r,'Declare one primary group')
            if not r['actions']:r['actions']=owner['actions'][:]
            require(set(r['actions'])==set(owner['actions']),pid+' must move with its group')
        if r['motion']=='animated' and not r['actions']:
            raise ValueError(pid+' marked movable without an action')
        still=[k for k,a in actions.items() if pid in a.get('holds',[])]
        if still:r['still_actions']=still
        require(set(r.get('still_actions',[])).issubset(actions),pid+' unknown stationary action')
        require(not set(r.get('still_actions',[])).intersection(r['actions']),pid+' conflicting actions')
    # A control can only inherit from one reference for comparison.
    graph={}
    for pid,r in parts.items():
        if r['motion']!='animated' or r['evidence']=='unknown':continue
        ctrl,parent=r['control'],r['parent']
        require(graph.setdefault(ctrl,parent)==parent,pid+' inconsistent reference space')
    for source in graph:
        seen=set()
        while source in graph:
            require(source not in seen,'Parent cycle at '+source)
            seen.add(source)
            source=graph[source]
    if p['scope']=='full':
        start={'ready','lowered'}
        for side,other in [('start','end'),('end','start')]:
            known=set(start)
            for _ in actions:
                known.update(a[other] for a in actions.values() if a[side] in known)
            for a in actions.values():
                require(a[side] in known and a[other] in known,a['id']+' unreachable or no return to ready')
    else:
        reasons.append('subset only')
    if set(actions)!=set(RIFLE):
        reasons.append('action roster differs from the magazine rifle')
    for ctrl in (B['mag'],B['mag_spare']):
        if ctrl not in used:reasons.append('missing rifle binding '+ctrl)
    p['runtime']={'path':'extension' if reasons else 'rifle_candidate',
                  'reasons':list(dict.fromkeys(reasons)),
                  'verified':False}
    p['unresolved']=pending
    p['routing']={m:[a['id'] for a in actions.values() if a['route']==m]
                  for m in ('reuse','adapt','create')}
    return p


def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='op',required=True)
    make=sub.add_parser('draft',help='make a tentative editable inventory for a supplied asset')
    make.add_argument('--kit',required=True)
    make.add_argument('--reference',type=Path,required=True)
    make.add_argument('--preset',choices=PRESETS,default='custom')
    check=sub.add_parser('resolve',help='compute routes and control assignments from a reviewed brief')
    check.add_argument('brief',type=Path)
    check.add_argument('--sweep',type=Path,help='Evidence from audit_parts.py --inventory --sweep')
    check.add_argument('--prefix',help='Donor clip prefix such as AS_Rifle. Override per action with source_clip.')
    check.add_argument('--bound',action='store_true',help='require mesh selections and resolved decisions')
    for opt in (check,make):opt.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    if args.op=='draft':
        data=draft(args.kit,args.preset,args.reference)
        print('Proposed parts only. Inspect the reference, revise the brief and resolve.')
    else:
        brief=json.loads(args.brief.read_text(encoding='utf-8-sig'))
        require(bool(args.sweep)==bool(args.prefix),'Use --sweep and --prefix together')
        if args.sweep:brief['donor_sweep']=dict(reference(args.sweep),prefix=args.prefix)
        data=resolve(brief)
        if args.bound:require(not data['unresolved'],'Unresolved: '+str(data['unresolved']))
        print(json.dumps({k:data[k] for k in ('routing','runtime','unresolved')},indent=2))
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open('x',encoding='utf8') as f:
        json.dump(data,f,indent=2,ensure_ascii=False)
        f.write('\n')


if __name__=='__main__':
    try:
        cli()
    except (OSError,KeyError,TypeError,ValueError,AttributeError) as err:
        sys.exit('Plan error: '+str(err))
