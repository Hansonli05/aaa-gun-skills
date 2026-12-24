"""Tests that need Python and numpy, but not Blender."""
import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SKILLS = sorted(p.parent for p in ROOT.glob('skills/*/SKILL.md'))
MODEL, MOTION, SOUND = (ROOT/'skills'/n/'scripts' for n in ('gun-modeling', 'gun-animation', 'gun-sound'))
RATE = 48000


def run(*args, cwd=None):
    return subprocess.run([sys.executable, '-B', *map(str, args)], cwd=cwd, capture_output=True, text=True, encoding='utf8', errors='replace')


def take(path, *hits, noise=0., cut=None, gain=.25, slow=0.):
    r = np.random.default_rng(4); t = np.arange(RATE)/RATE; x = r.normal(size=RATE)*noise
    for at, loud in hits:
        x = x+np.where(t >= at, np.exp(-(t-at)/.03)*(np.minimum((t-at)/slow, 1) if slow else 1), 0)*r.normal(size=RATE)*gain*loud
    if cut:
        f = np.fft.rfft(x); f[cut:] = 0; x = np.fft.irfft(f, RATE)
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(RATE); f.writeframes((x.clip(-1, 1)*32767).astype('<i2').tobytes())


class Repo(unittest.TestCase):
    def test_every_skill_has_a_name_and_a_description(self):
        self.assertEqual(len(SKILLS), 8)
        for s in SKILLS:
            head = (s/'SKILL.md').read_text(encoding='utf8').split('---')[1]
            self.assertIn(f'name: {s.name}\n', head); text = re.search(r'description: (.+)', head)[1]
            self.assertLess(len(text), 1024, s.name); self.assertNotIn(': ', text, s.name)

    def test_every_skill_works_alone(self):
        """Its scripts import nothing from another skill, and its guide names only scripts it has."""
        ours = {p.stem for p in ROOT.glob('skills/*/scripts/*.py')}
        for s in SKILLS:
            own = {p.stem for p in s.glob('scripts/*.py')}
            for p in s.glob('scripts/*.py'):
                tree = ast.parse(p.read_text(encoding='utf8'))
                used = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
                self.assertFalse((used & ours)-own, p)
            for p in s.rglob('*.md'):
                self.assertFalse(set(re.findall(r'S/(\w+)\.py', p.read_text(encoding='utf8')))-own, p)

    def test_shared_scripts_are_identical(self):
        seen = {}
        for p in ROOT.glob('skills/*/scripts/*.py'):
            self.assertEqual(seen.setdefault(p.name, p.read_bytes()), p.read_bytes(), f'{p} differs, see tests/sync.py')

    def test_json(self):
        for p in [*ROOT.glob('.claude-plugin/*.json'), *ROOT.glob('skills/*/assets/*.json')]:
            json.loads(p.read_text(encoding='utf8'))

    def test_links(self):
        for p in ROOT.rglob('*.md'):
            for link in re.findall(r'\]\(([^)#]+)', p.read_text(encoding='utf8')):
                if '://' not in link:
                    self.assertTrue((p.parent/link).exists(), f'{p.name}: {link}')


class Modeling(unittest.TestCase):
    def plan(self, change):
        with tempfile.TemporaryDirectory() as d:
            for n in ('shape_kit', 'shape_plan', 'patches'):
                shutil.copy2(MODEL/f'{n}.py', d)
            (Path(d)/'Gun.py').write_text(change((MODEL/'starter_rifle.py').read_text(encoding='utf8')), encoding='utf8')
            return run(Path(d)/'shape_plan.py', Path(d)/'Gun.py')

    def test_starter_passes(self):
        r = self.plan(lambda t: t); self.assertEqual(r.returncode, 0, r.stdout+r.stderr); self.assertIn('PLAN OK', r.stdout)

    def test_flat_gun_fails(self):
        r = self.plan(lambda t: t[:t.index('    levels=[')]+'    levels=[],\n'+t[t.index('    clear=['):]); self.assertEqual(r.returncode, 2, r.stderr); self.assertIn('flat plane', r.stdout)

    def test_thin_gun_fails(self):
        r = self.plan(lambda t: t.replace("KIND = 'carbine'", "KIND = 'machinegun'")); self.assertEqual(r.returncode, 2, r.stderr); self.assertIn('a machinegun needs', r.stdout)


class Animation(unittest.TestCase):
    def test_rig_names(self):
        self.assertIn('bones', json.loads(run(MOTION/'rig.py').stdout))

    def test_action_plan(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'photo.png').write_bytes(b'x'); r = run(MOTION/'plan_actions.py', 'draft', '--kit', 'Wren', '--reference', 'photo.png', '--preset', 'rifle', '--out', 'brief.json', cwd=d)
            self.assertEqual(r.returncode, 0, r.stdout+r.stderr); self.assertIn('actions', json.loads((Path(d)/'brief.json').read_text(encoding='utf8')))


class Sound(unittest.TestCase):
    def test_picks_the_good_take(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); take(d/'good.wav', (.02, 1)); take(d/'double.wav', (.02, 1), (.5, .9)); take(d/'dull.wav', (.02, 1), cut=6000); take(d/'noisy.wav', (.02, 1), noise=.03); take(d/'clipped.wav', (.02, 12))
            out = run(SOUND/'pick_takes.py', 'shot', *d.glob('*.wav')).stdout; keep = [line for line in out.splitlines() if line.startswith('KEEP')]
            self.assertEqual(len(keep), 1, out); self.assertIn('good.wav', keep[0])

    def test_crisp_gate(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); t = np.arange(RATE)/RATE; r = np.random.default_rng(2).normal(size=RATE)
            crack = np.where(t < .5, r*np.exp(-t/.012)*.1, 0); crack[0] = .9
            for name, x in (('crisp', crack), ('soft', np.convolve(crack, np.hanning(480)/240)[:RATE])):
                with wave.open(str(d/f'{name}.wav'), 'wb') as f:
                    f.setnchannels(1); f.setsampwidth(2); f.setframerate(RATE); f.writeframes((x.clip(-1, 1)*32767).astype('<i2').tobytes())
            a, b = run(SOUND/'score_shot.py', d/'crisp.wav'), run(SOUND/'score_shot.py', d/'soft.wav')
            self.assertEqual(a.returncode, 0, a.stdout+a.stderr); self.assertEqual(b.returncode, 2, b.stdout+b.stderr)

    def test_cue_map(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run(SOUND/'audit_audio.py', '--example', 'cues.json', cwd=d).returncode, 0); r = run(SOUND/'audit_audio.py', 'cues.json', '--plan', cwd=d)
            self.assertEqual(r.returncode, 0, r.stdout+r.stderr)


if __name__ == '__main__':
    unittest.main()
