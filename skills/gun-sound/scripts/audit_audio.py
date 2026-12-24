"""Do the sounds land on the frames of the animation? Compares a cue map with 48 kHz 16-bit WAV files. Reads only.

    python audit_audio.py --example cues.json
    python audit_audio.py cues.json --plan
    python audit_audio.py cues.json --report result.json
"""
import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import wave


def check(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def output(path, data):
    text = json.dumps(data, indent=2, allow_nan=False) + '\n'
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf8') as file:
            file.write(text)
    else:
        print(text, end='')


def example():
    def cue(action, frame, contact, anchor, names, prompt, **extra):
        return dict(action=action, frame=frame, contact=contact, anchor=anchor, takes=names.split(), prompt=prompt, **extra)
    return dict(fps=60, prefix='S_Rifle', bank='Audio/Rifle',
        reference='Say which clip the frames were read from.', context='Own gun, first and third person. The room adds the echo.',
        actions=dict(fire=dict(last=8, starts=[0]), reload=dict(last=108, starts=[0])),
        cues=[cue('fire', 0, 0, 'onset', 'Shot1 Shot2 Shot3', 'One close rifle shot, instant hard crack at the start, dry.', variation='rotate', channels=2),
              cue('reload', 20, 22, 'peak', 'MagOut', 'One steel magazine pulled out, short scrape, dry.'),
              cue('reload', 55, 58, 'peak', 'MagIn', 'One steel magazine pushed in, hard dull stop, dry.')])


def plan(m):
    check(1 <= m['fps'] <= 1000 and re.fullmatch(r'\w+', m['prefix']), 'Invalid fps or file prefix')
    check(m['reference'].strip() and m['context'].strip(), 'Say where the frames come from and where the sound is heard')
    check(m['actions'] and m['cues'], 'Empty cue plan')
    entries = {}
    for a, spec in m['actions'].items():
        check(spec['starts'] and all(type(x) is int and 0 <= x < spec['last'] for x in spec['starts']), 'Bad action bounds for '+a)
    for c in m['cues']:
        action=m['actions'][c['action']]
        check(0 <= c['frame'] <= c['contact'] <= action['last'], 'Invalid cue frame '+str(c['takes']))
        check(c['anchor'] in ('peak','onset') and c['prompt'].strip()
              and isinstance(c['takes'], list) and c['takes']
              and all(isinstance(n,str) for n in c['takes']),
              'Missing cue anchor, generation brief or take')
        check(c.get('variation','any') in ('rotate','avoid_repeat','any'), 'Unknown variation rule')
        check(c.get('variation')!='avoid_repeat' or len(c['takes'])>=2,
              'avoid_repeat needs at least two distinct takes')
        check(c.get('channels',1) in (1,2), 'Expected mono or stereo WAV channels')
        check(isinstance(c.get('restart_at',[]), list)
              and all(k in action['starts'] and k>c['frame'] for k in c.get('restart_at',[])),
              'Invalid loop retrigger')
        check(min(action['starts'])<=c['frame'] or c.get('restart_at'),
              'Cue precedes every entry and has no retrigger '+str(c['takes']))
        for n in c['takes']:
            check(re.fullmatch(r'\w+',n) and n.casefold() not in {key.casefold() for key in entries},
                  'Invalid or case-insensitive duplicate asset ID '+n)
            entries[n]=c
    return entries


def pcm(path):
    with wave.open(str(path),'rb') as w:
        check(w.getsampwidth()==2 and w.getframerate()==48000 and w.getnframes()>0,
              f'{path.name} needs 48 kHz 16-bit PCM')
        data=array('h',w.readframes(w.getnframes()))
        channels=w.getnchannels()
        check(len(data)==w.getnframes()*channels, 'Truncated '+path.name)
    if sys.byteorder=='big':
        data.byteswap()
    check(max(data)<32767 and min(data)>-32768, 'Full-scale sample in '+path.name)
    return channels,data


def assets(m, entries, root):
    checks, hashes = {}, set()
    for take,c in entries.items():
        name=m['prefix']+take
        file=root/m['bank']/(name+'.wav')
        channels,x=pcm(file)
        check(channels==c.get('channels',1), 'Channel mismatch '+name)
        width=48*channels
        rms=[sum(s*s for s in x[i:i+width])/width for i in range(0,len(x),width)]
        top=max(rms)
        threshold=c.get('min_rms_dbfs',-65)
        check(top>0 and 10*math.log10(top/32768**2)>=threshold,
              'Silent take or insufficient 1 ms energy '+name)
        digest=hashlib.sha256(x.tobytes()).hexdigest()
        check(digest not in hashes,'Duplicate PCM '+name)
        hashes.add(digest)
        onset=next(i for i,v in enumerate(rms) if v >= top*.01)
        peak=rms.index(top)
        expected=1000*(c['contact']-c['frame'])/m['fps']
        delta=(peak if c['anchor']=='peak' else onset)-expected
        check(abs(delta)<=c.get('tolerance_ms',1000/m['fps']),f'{name} {c["anchor"]} off contact by {delta:.2f} ms')
        sha=hashlib.sha256(file.read_bytes()).hexdigest()
        checks[take]=dict(sha256=sha,onset_ms=onset,peak_ms=peak,contact_delta_ms=round(delta,3),
              sample_peak_dbfs=round(20*math.log10(max(abs(s) for s in x)/32768),2))
    return checks


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('map', type=Path, nargs='?')
    p.add_argument('--root', type=Path, default=Path.cwd(), help='folder that the bank path in the map starts from')
    p.add_argument('--report', type=Path)
    p.add_argument('--example', type=Path, help='write an example cue map to edit')
    p.add_argument('--plan', action='store_true', help='check the map only, no sound files yet')
    args = p.parse_args()
    if args.example:
        return output(args.example, example())
    check(args.map is not None, 'Name a cue map, or write one with --example')
    m = load(args.map)
    entries = plan(m)
    report = dict(status='plan checked', prompts={k: c['prompt'] for k, c in entries.items()})
    if not args.plan:
        report.update(bank=assets(m, entries, args.root), status='sound files checked')
    output(args.report, report)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, TypeError, KeyError, AttributeError, OSError, EOFError, wave.Error) as error:
        raise SystemExit(f'Audio check failed: {error}')
