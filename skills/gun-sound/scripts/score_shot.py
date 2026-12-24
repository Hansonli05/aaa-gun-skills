"""The crisp gate: is a finished shot sharp enough, or a dull thump? Python with numpy.

    python score_shot.py Final/Shot*.wav
    python score_shot.py Final/Shot*.wav --weight shotgun --bolt Final/Bolt*.wav --echo Final/Echo*.wav --rpm 700

Give all takes of one gun. --bolt and --echo are what plays together with the shot, at the volume of the game. --rpm also checks
a burst. --weight heavy or shotgun allows a deeper sound. PASS or FAIL, exit code 0 or 2. Then listen: a number has no ears.
"""
import argparse
import glob
import sys

import numpy as np

from pick_takes import RATE, load

# how far the part above 1 kHz and above 4 kHz may lie under the whole shot, dB
LEAST = dict(normal=(-6., -13.), heavy=(-7.5, -13.5), shotgun=(-8.5, -14.5))


def db(v):
    return 20*np.log10(max(float(v), 1e-9))


def power(x, low, high):
    x = np.array(x, float); n = min(len(x), RATE//200); x[-n:] *= np.linspace(1, 0, n); size = max(1 << 15, 1 << int(np.ceil(np.log2(len(x))))); p = np.abs(np.fft.rfft(x, size))**2; f = np.fft.rfftfreq(size, 1/RATE)
    return 10*np.log10(p[(f >= low) & (f < high)].sum()+1e-20)


def ms(v):
    return int(RATE*v/1000)


def trimmed(x):
    """From the start of the bang on."""
    return x[int(np.flatnonzero(np.abs(x) > .05*np.abs(x).max())[0]):]


def burst(x, rpm, rounds=12):
    """dB that the highs fall between two rounds."""
    gap = int(RATE*60/rpm); y = np.zeros(gap*rounds+len(x))
    for i in range(rounds):
        y[i*gap:i*gap+len(x)] += x
    f = np.fft.rfft(y); f[np.fft.rfftfreq(len(y), 1/RATE) < 4000] = 0; y = np.fft.irfft(f, len(y)); k = ms(2); c = np.concatenate([[0], np.cumsum(y*y)]); level = np.sqrt(np.maximum(c[k:]-c[:-k], 0)/k)
    return float(np.mean([db(level[i*gap:i*gap+ms(15)].max())-db(np.percentile(level[i*gap+gap//2:(i+1)*gap-k], 20)) for i in range(3, rounds-1)]))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('shots', nargs='+'); p.add_argument('--weight', choices=LEAST, default='normal'); p.add_argument('--bolt', nargs='*', default=[]); p.add_argument('--echo', nargs='*', default=[]); p.add_argument('--rpm', type=float); a = p.parse_args()
    read = lambda names: [load(f) for f in sorted({q for n in names for q in (glob.glob(n) or [n])})]; shots = [trimmed(x) for x in read(a.shots)]; least = LEAST[a.weight]; rows = []
    if any(len(x) < ms(60) for x in shots):
        raise SystemExit('A shot is shorter than 60 ms')
    rise = [np.flatnonzero(np.abs(x[:ms(60)]) >= .9*np.abs(x[:ms(60)]).max())[0]/RATE*1000 for x in shots]
    front = [db(np.sqrt((x[:ms(4)]**2).mean()))-db(np.sqrt((x[ms(4):ms(60)]**2).mean())) for x in shots]
    part = lambda low: [power(x[:ms(100)], low, 18000)-power(x[:ms(100)], 60, 18000) for x in shots]
    rows += [('time to the peak, ms', np.mean(rise), '<=', .15), ('first 4 ms over the rest, dB', np.mean(front), '>=', 3.5), ('part above 1 kHz, dB', np.mean(part(1000)), '>=', least[0]), ('part above 4 kHz, dB', np.mean(part(4000)), '>=', least[1]),
             ('dullest take above 1 kHz, dB', min(part(1000)), '>=', least[0]-4)]
    crack = np.mean([power(x[:ms(120)], 4000, 18000) for x in shots])
    for name, files, want in (('shot over its bolt, dB', a.bolt, 0.), ('shot over its echo, dB', a.echo, -2.)):
        if files:
            rows.append((name, crack-np.mean([power(x[:ms(120)], 4000, 18000) for x in read(files)]), '>=', want))
    if a.rpm:
        rows.append(('highs fall in a burst, dB', np.mean([burst(x, a.rpm) for x in shots]), '>=', 14.))
    missed = []; print(f'\nCRISP GATE  {len(shots)} takes, {a.weight}')
    for title, v, sign, goal in rows:
        ok = v <= goal if sign == '<=' else v >= goal; print(f"  {title:30} {v:7.2f}  goal {sign} {goal:<6g} {'ok' if ok else 'MISSED'}"); ok or missed.append(title)
    print('PASS' if not missed else 'FAIL: '+', '.join(missed)); sys.exit(2 if missed else 0)


if __name__ == '__main__':
    main()
