"""Judge generated or recorded takes by measurement and rank the usable ones. Python with numpy.

    python pick_takes.py shot  Raw/Close/*.wav
    python pick_takes.py metal Raw/MagIn/*.wav --keep 5

Kinds: shot, metal, cloth, tail. WAV files work directly, others such as mp3 need ffmpeg on the PATH.
Numbers find a dull, noisy, clipped, late or doubled take. They cannot tell whether it sounds good: listen to what is left.
"""
import argparse
import glob
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

RATE = 48000
# edge: highs must reach this many Hz. noise: quietest moment under the hit, dB. alone: no second hit later than ms within dB. tail: ms until 40 dB down
KINDS = dict(shot=dict(edge=10000, noise=-30, alone=(170, -6), tail=(60, 2800)), metal=dict(edge=9000, noise=-28, alone=(420, -6), tail=(10, 900)),
             cloth=dict(edge=6000, noise=-22, alone=(700, -3), tail=(10, 1200)), tail=dict(edge=4000, noise=-30, alone=(700, -9), tail=(350, 5000)))


def load(path):
    if not Path(path).is_file():
        raise SystemExit(f'No file {path}')
    if Path(path).suffix.lower() != '.wav':
        if not shutil.which('ffmpeg'):
            raise SystemExit(f'{path}: only WAV works without ffmpeg')
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'f32le', '-ac', '1', '-ar', str(RATE), '-'], capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.float32).astype(float)
    with wave.open(str(path)) as f:
        n, c, rate, raw = f.getsampwidth(), f.getnchannels(), f.getframerate(), f.readframes(f.getnframes())
    if n == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3); x = (b[:, 0].astype(np.int32) | b[:, 1].astype(np.int32) << 8 | b[:, 2].astype(np.int8).astype(np.int32) << 16)/2**23
    elif n in (2, 4):
        x = np.frombuffer(raw, np.int16 if n == 2 else np.int32)/2**(8*n-1)
    else:
        raise SystemExit(f'{path}: {8*n} bit WAV is not supported')
    x = x.reshape(-1, c).mean(1)
    return x if rate == RATE else np.interp(np.arange(0, len(x), rate/RATE), np.arange(len(x)), x)


def level(x, ms):
    """RMS over a sliding window, one value per millisecond."""
    k = max(1, int(RATE*ms/1000)); c = np.concatenate([[0], np.cumsum(x*x)]); at = np.arange(0, max(len(x)-k, 1), RATE//1000)
    return np.sqrt(np.maximum((c[np.minimum(at+k, len(x))]-c[at])/k, 0))


def judge(path, kind):
    x = load(path); k = KINDS[kind]; db = lambda v: 20*np.log10(max(float(v), 1e-7)); bad = []
    if len(x) < RATE//20 or np.abs(x).max() < 1e-3:
        return dict(score=-99., faults=['almost silent'], at=0.)
    peak = int(np.abs(x).argmax()); loud = np.abs(x[max(0, peak-RATE//20):peak+1]); at = peak-len(loud)+1+int(np.flatnonzero(loud > .126*loud.max())[0]); fine = level(x, 5); top = fine.max(); ms = at//48
    slow = level(x, 60); floor = db(slow.min()/top); fall = np.flatnonzero(fine[ms+10:] < top*.01); fall = int(fall[0])+10 if len(fall) else None
    hits, last = [], ms
    for i in range(1, len(fine)-1):           # another peak that rises 6 dB out of the decay
        if i > last+40 and fine[i] >= fine[i-1] and fine[i] > fine[i+1] and fine[i] > 2*fine[last+5:i].min():
            hits.append((i, db(fine[i]/top))); last = i
    late = [i for i, d in hits if i > ms+k['alone'][0] and d > k['alone'][1]]
    part = x[max(0, at-480):at+RATE//5]; soft = np.minimum(1, np.minimum(np.arange(len(part)), np.arange(len(part))[::-1])/480); f = np.abs(np.fft.rfft(part*np.sin(soft*np.pi/2)**2, RATE)); f = np.convolve(f, np.ones(200)/200, 'same'); edge = int(np.flatnonzero(f > f.max()*.0032)[-1])
    front = db(np.sqrt((x[at:at+144]**2).mean()))-db(np.sqrt((x[at+288:at+1248]**2).mean())) if len(x) > at+1300 else 0.; crest = db(np.abs(x).max()/np.sqrt((x[at:at+RATE//10]**2).mean()))
    clipped = int((np.abs(x) > .9995).sum())
    for test, text in ((clipped > 3, f'clipped {clipped} times'), (edge < k['edge'], f'dull, ends at {edge} Hz'), (floor > k['noise'], f'noise at {floor:.0f} dB'), (bool(late), f'second hit at {late[:2]} ms'),
                       (fall is not None and fall < k['tail'][0], f'over after {fall} ms'), (fall is not None and fall > k['tail'][1], f'too long, {fall} ms'), (len(x)-at < 60*48, 'cut off at the end')):
        test and bad.append(text)
    score = .12*min(crest, 20)+.10*float(np.clip(front, -5, 18))+.10*min(edge, 20000)/1000-.04*max(-60, floor)
    if kind == 'tail':
        score += min(fall or 3000, 3000)/1000-.2*float(np.clip(front, -5, 18))
    return dict(score=round(score, 2), faults=bad, at=round(at/48, 1), front=round(front, 1), edge=edge, noise=round(floor), fall=fall)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('kind', choices=KINDS); p.add_argument('files', nargs='+'); p.add_argument('--keep', type=int, default=8); a = p.parse_args()
    files = sorted({q for f in a.files for q in (glob.glob(f) or [f])}); rows = sorted(((judge(f, a.kind), f) for f in files), key=lambda r: (bool(r[0]['faults']), -r[0]['score'])); good = [r for r in rows if not r[0]['faults']]
    for i, (r, f) in enumerate(rows):
        print(f"{'KEEP ' if not r['faults'] and i < a.keep else 'spare' if not r['faults'] else 'NO   '} {r['score']:6.2f}  hit at {r['at']:6.1f} ms  {Path(f).name}  {'; '.join(r['faults'])}")
    print(f'{len(good)} of {len(rows)} usable'); sys.exit(0 if good else 2)


if __name__ == '__main__':
    main()
