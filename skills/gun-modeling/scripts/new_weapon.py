"""Start a gun from one that already has depth: copy the starter recipe, build it in gray, render it, run both gates.

    python new_weapon.py Wren --kind carbine     makes ./Wren with the recipe, the .blend, pictures, Score.json and Size.json
    python new_weapon.py Wren --rig Arms.blend   the same, bound to the armature in your own scene
    python new_weapon.py Wren --again            build and score Wren/Wren.py again after a change

Kinds: smg, carbine, rifle, shotgun, sniper, machinegun. The kind sets how thick and long the gun has to be.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from shape_plan import KINDS


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('name'); p.add_argument('--kind', choices=KINDS, default='carbine'); p.add_argument('--folder', type=Path); p.add_argument('--rig', type=Path, help='.blend with your arms')
    p.add_argument('--again', action='store_true'); p.add_argument('--no-render', action='store_true')
    a = p.parse_args()
    if not re.fullmatch('[A-Z][A-Za-z0-9]{1,25}', a.name):
        raise SystemExit('Use a name such as Wren: a capital letter first, then letters and digits')
    folder = a.folder or Path(a.name); recipe = folder/f'{a.name}.py'; scene = folder/f'{a.name}.blend'
    if a.again:
        if not recipe.is_file():
            raise SystemExit(f'There is no {recipe}')
    else:
        if recipe.exists():
            raise SystemExit(f'{recipe} exists. Use --again to build it, or choose another name')
        folder.mkdir(parents=True, exist_ok=True)
        text = (HERE/'starter_rifle.py').read_text(encoding='utf8')
        head = text.index('"""', 3)
        text = f'"""{a.name.upper()}. {text[3:head].replace("STARTER, an invented", "It began as the starter, an invented", 1)}'+text[head:]
        text = text.replace("label='STARTER'", f"label='{a.name.upper()}'").replace("'STUDIO STARTER'", f"'STUDIO {a.name.upper()[:10]}'").replace("api, 'Starter')", f"api, '{a.name}')")
        goal = KINDS[a.kind]; old = 'W, H, K = 2.47, 2.92, 2.42'; assert old in text
        text = text.replace(old, f"W, H, K = {goal['receiver']/2+.06:.2f}, {max(goal['front'], 4.2)/2+.02:.2f}, {goal.get('stock', 4.4)/2+.02:.2f}").replace("KIND = 'carbine'", f'KIND = {a.kind!r}')
        recipe.write_text(text, encoding='utf8', newline='\n')

    def step(*args):
        return subprocess.run([sys.executable, '-B', *map(str, args)]).returncode
    run = HERE/'run_blender.py'
    if step(HERE/'shape_plan.py', recipe):
        raise SystemExit('Change the plan first')
    if step(run, '--log', folder/'build.log', *(('--scene', a.rig) if a.rig else ()), 'build_gray.py', '--', recipe, '--out', scene):
        raise SystemExit(f'The build failed, see {folder/"build.log"}')
    code = step(run, 'score_shape.py', '--', '--scene', scene)
    code = step(run, 'score_size.py', '--', '--scene', scene, '--recipe', recipe) or code
    if not a.no_render:
        step(run, 'render_views.py', '--', '--scene', scene, '--out', folder/'Renders')
    print(f'\nOpen {folder/"Renders"} and compare the side view with your photo. Then edit {recipe} and run: new_weapon.py {a.name} --again')
    sys.exit(code)


if __name__ == '__main__':
    main()
