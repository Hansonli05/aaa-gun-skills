"""Run one of these scripts inside Blender, without a window.

    python run_blender.py build_gray.py -- Wren/Wren.py --out Wren/Wren.blend
    python run_blender.py score_shape.py -- --scene Wren/Wren.blend

Blender is taken from the variable BLENDER, the PATH or the usual install folders. --log FILE keeps the whole output.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLACES = ('C:/Program Files/Blender Foundation/Blender */blender.exe', '/Applications/Blender*.app/Contents/MacOS/Blender',
          '/opt/blender*/blender', '/usr/local/blender*/blender', '/snap/bin/blender')
NOISE = re.compile(r'^(Fra:|Info: (Baking|Total)|Blender quit|\d\d:\d\d\.\d+ |Info: Saved|Blender \d|Read blend|Saved: |Time: |\s*$)')


def blender():
    own = os.environ.get('BLENDER')
    found = [own] if own else [shutil.which('blender')] if shutil.which('blender') else sorted((p for q in PLACES for p in glob.glob(q)), key=lambda p: [int(n) for n in re.findall(r'\d+', p)])
    if not found or not Path(found[-1]).is_file():
        raise SystemExit('Blender was not found. Install Blender 5 or set the variable BLENDER to its program file')
    return found[-1]


def run(script, args=(), scene=None):
    script = Path(script)
    script = script if script.is_file() else HERE/script.name
    command = [blender(), '-b', *([str(scene)] if scene else []), '--factory-startup', '--disable-autoexec', '--python-exit-code', '1', '-P', str(script), '--', *map(str, args)]
    done = subprocess.run(command, text=True, encoding='utf8', errors='replace', stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return done.returncode, done.stdout


if __name__ == '__main__':
    own, rest = sys.argv[1:], []
    if '--' in own:
        at = own.index('--'); own, rest = own[:at], own[at+1:]
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('script'); p.add_argument('--scene', type=Path, help='open this .blend first'); p.add_argument('--log', type=Path)
    a = p.parse_args(own); start = time.time()
    code, text = run(a.script, rest, a.scene)
    if a.log:
        a.log.write_text(text, encoding='utf8')
    print('\n'.join([t for t in text.splitlines() if not NOISE.match(t)][-60:]))
    print(f'exit {code}, {time.time()-start:.0f} s')
    sys.exit(code)
