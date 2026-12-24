---
name: gun-modeling
description: Model a first-person game gun in Blender from a photo or description, as separate moving parts with real depth, and check its shape and size by measurement. Use for a new gun model, or when a gun looks flat, boxy, thin or like a toy. Also scores guns made elsewhere.
---

# Gun modeling

| You give | You get |
| --- | --- |
| a side photo or a description, and the kind of gun | a gray .blend with one object per part, each on its own bone, clay pictures, two scores |

Needs Python 3.10 with numpy and Blender 5. `S` is `${CLAUDE_SKILL_DIR}/scripts`, the `scripts` folder beside this file. If Blender is not found, set the variable `BLENDER` to its program file.

## Steps

**1. Look at the photo.** List the big forms from front to back, what lies on top of what, and which parts move. One photo shows one side: mark what you guess.

**2. Start from a gun that already has depth,** never from an empty scene.

```
python S/new_weapon.py Wren --kind carbine       makes ./Wren, builds it, runs both gates
python S/new_weapon.py Wren --rig Arms.blend     the same, on arms you already have
```

**3. Edit `Wren/Wren.py`:** first the outlines, then the levels, then the details.

```
python S/shape_plan.py Wren/Wren.py              forecast in 2 seconds, without Blender
python S/new_weapon.py Wren --again              build, both gates, pictures
```

**4. Compare with the photo.** `match_photo.py` lays the outline over it. Fix the largest red and blue areas. Do not chase 100 %, a photo has perspective.

**5. Open the clay pictures** in `Wren/Renders` and judge them yourself.

Writing the recipe: [references/shape.md](references/shape.md)

## The gates

| Shape gate, the side the player sees | Goal |
| --- | --- |
| Largest flat plane | under 15 % |
| Three largest planes | under 30 % |
| Depth levels | more than 13, pistol more than 9 |
| Folded faces | none |

The size gate looks through the player's camera. A gun can be true to scale and still look like a toy, because the player sees it from behind, where only thickness counts.

| Kind | Receiver, front, stock: cm wide | Length, cm | Largest circle on screen: front, middle, near |
| --- | --- | --- | --- |
| smg | 4.4, 3.8, any | 55 to 80 | 9.5, 17, 24 % |
| carbine | 4.9, 5.8, 4.8 | 80 to 100 | 9, 16, 23 % |
| rifle | 4.8, 5.1, 4.7 | 85 to 105 | 10, 16.5, 23 % |
| shotgun | 4.6, 4.9, 4.7 | 90 to 110 | 9.5, 15, 20 % |
| sniper | 5.4, 6.6, 5.0 | 110 to 130 | 10, 17, 23 % |
| machinegun | 6.8, 8.3, 5.0 | 90 to 110 | 12, 19, 26 % |

These are our goals for a 95 degree camera, from guns that felt right in the hand. The starter is 85 cm long, so a sniper fails until you make it longer. There are no size goals for pistols.

## Score a gun made elsewhere

```
python S/run_blender.py score_shape.py -- --scene Gun.blend
python S/run_blender.py score_size.py -- --scene Gun.blend --kind rifle
```

Centimetres, muzzle toward +X, the side the player sees toward +Y, trigger near `(-2, 0, -7)`. Arms are listed under `skin` in `rig.json`, see `rig.py`.

## Limits

- The starter is a rifle with a magazine. A shotgun, a belt or a scope needs its own parts in the recipe.
- The gates do not see a boring outline. You do.
