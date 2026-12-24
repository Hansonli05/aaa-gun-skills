---
name: gun-texturing
description: Paint and bake a game gun in Blender into base color, normal and ORM textures with believable metal, polymer, wood and rubber, then check brightness and wear by measurement. Use for a new gun, or when a gun looks like plastic, too bright, too scratched or generated. Works on any gun model with separate parts.
---

# Gun texturing

| You give | You get |
| --- | --- |
| a .blend with one object per part | a finished .blend and three textures: `_BaseColor`, `_Normal`, `_ORM` |

Needs Python 3.10 with numpy and Blender 5. `S` is `${CLAUDE_SKILL_DIR}/scripts`, the `scripts` folder beside this file. If Blender is not found, set the variable `BLENDER` to its program file.

## Steps

**1. Bake.** Your scene is not changed. New UVs are made.

```
python S/run_blender.py finish.py -- --scene Gun.blend --out Gun_Finished.blend --size 2048
```

Add `--recipe Wren.py` for a gun from the gun-modeling skill, or for any Python file with this table:

```python
FINISH = dict(wear=.12, grime=.35, default='Gunmetal', parts=dict(handguard='Sand', grip='Sand'))
```

`parts` uses the names of the objects. The looks are at the top of `finish.py`, and `looks=dict(...)` adds your own. `MARKS` adds pressed lettering.

**2. Read the check.**

| | Goal |
| --- | --- |
| Brightness of a dark gun | 15 to 25 of 100 |
| Bright chips | under 2.5 % of the surface |

A sand or wood colored gun may miss the brightness goal. Then only the chips count.

**3. Look at it in color.**

```
python S/run_blender.py render_views.py -- --scene Gun_Finished.blend --out Renders --modes full
```

**4. Bake at 4096** when it looks right, for a gun that fills the screen. `audit_surface.py` checks UVs and open edges.

## What makes it believable

- **Calm first.** Too bright and too scratched is the most common mistake. Keep `wear` at .1 to .15.
- **A rubbed edge is only 15 to 25 steps lighter** than the base (of 255), a letter about 40.
- **Neighbouring parts stay close in brightness,** within about 10 steps. No thin light strip beside a dark part.
- **Dark and rough near the sights,** and on faces that point at the player.
- **Color, then roughness, then small detail.** If two materials look alike in gray light, scratches will not separate them.
- **Metal is metallic 1, everything else is 0.** Dark paint is not half metal.
- **Uneven roughness makes metal look real.** One even value looks like plastic.
- **Give metal something to reflect** before you judge it. In an empty gray scene it is black.
- **No cloudy noise on light colors,** and no fine noise that sparkles in motion.

## In the engine

| Map | Setting |
| --- | --- |
| `_BaseColor` | sRGB on |
| `_Normal` | DirectX. For Unity, Godot and glTF bake with `--opengl` |
| `_ORM` | sRGB off. Red is occlusion, green roughness, blue metallic |

If the light seems to come from below, the green channel of the normal map is the wrong way round.

## Limits

Work in centimetres with the muzzle toward +X. A texture cannot save a flat model: fix the shape first.
