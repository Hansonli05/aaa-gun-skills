"""Copy a shared script from one skill to all others that have it.

    python tests/sync.py rig.py skills/gun-modeling
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    name, source = sys.argv[1], (ROOT/sys.argv[2]/'scripts'/sys.argv[1]).resolve()
    for p in ROOT.glob(f'skills/*/scripts/{name}'):
        if p.resolve() != source:
            shutil.copyfile(source, p); print('updated', p.relative_to(ROOT))
