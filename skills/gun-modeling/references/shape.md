# Writing the recipe

Most generated guns are one box with details drawn on it. A good gun is a stack of layers at different depths, so light finds an edge everywhere.

## The file

One Python file per gun. Centimetres, +X is the muzzle, +Y the side the player sees, +Z up.

| Part | Holds |
| --- | --- |
| `KIND`, `W, H, K` | kind of gun, half the width of receiver, front and stock |
| `SHAPE` | outlines of the parts, then the levels cut in or raised. Fields: top of `shape_plan.py` |
| `MARKS` | lettering, five or more, at least 1.5 mm high |
| `FINISH` | colors and wear, read by the gun-texturing skill |
| `assemble()` | screws, controls, sights, inner parts, and the bone of each part |

The places of the hands are at the top of `starter_rifle.py`. Move them to fit your arms first.

## Make it thick

- **Take the real width and add 10 to 25 %,** through the form of each part. Do not scale the whole gun.
- **Parts meet without thin necks.** Height counts too.
- **Grip, trigger and guard keep the size of a hand.**
- **Order the kinds:** machine gun largest, then sniper, then rifle and carbine, then shotgun and smg.
- **Name parts honestly.** Scope, mount, belt and pouch do not count toward size.

## Break up the side

1. **Start wide, then cut.** The outer face is the highest level.
2. **Four to six levels on every large part,** each at another depth.
3. **Break the largest face with something that has a job:** a slot for the handle, a cover, a rib.
4. **Slope the cross section.** More than 10 degrees is no longer a flat plane. This helps more than any cut.
5. **Vary the outline.** Step the lower edge, let parts overlap, slant the ends.
6. **Show depth behind openings.** Behind the port runs a channel with a rod and spring, not a black hole.
7. **Round the edges** by .4 to .5 mm.
8. **Leave room for the hands.** Enter the places where a hand passes in `clear`.

## The kit

`shape_kit.py`, imported as `sk`. Outlines are lists of `(x, z, radius)`.

| For | Use |
| --- | --- |
| Body, cover, collar | `plate`, `collar` |
| Level, pocket, stepped edge | `step` |
| Pad, plate, boss | `raised` |
| Ribs, slots, grooves, holes | `ribs`, `slots`, `serrations`, `through`, `repeat` |
| Magazine and its opening | `well`, `bent`, `rounds` |
| Trigger, guard, hook, rolled edge | `sweep`, `curve`, `lip` |
| Grip, stock, handguard | `limb` |
| Barrel, muzzle, knob, rail | `turned`, `rail` |
| Pins and screws | `pin`, `pin_seat`, `screw` |

`sk.mill(body, tools)` cuts. `gun.put(name, surface, *forms, bone='bolt')` adds a part and ties it to a bone.

## Folded faces

A rounded edge can turn over itself in a narrow place and glitter in motion. No still picture shows it.

- Cut at least .6 mm deep along the whole edge, or run the cut well past the slope.
- Keep two outlines at least 1.2 mm apart.
- Give a bent strip a corner radius of more than half its thickness.
- If the build stops with `no clean edge`, the message names the cutter to move.

## Scope

- Its axis lies on the sight line, low and close to the gun.
- The tube is open, the eyepiece round (96 segments or more), dark and rough (.6 or more).
- Nothing stands above the axis within 14 cm behind the eyepiece.

## Compare with the photo

```
python S/run_blender.py match_photo.py -- --scene Wren/Wren.blend --photo ref.png --pairs pairs.json --out Wren/match.png
```

`pairs.json` names two or more points that are easy to find on both, such as trigger and muzzle. The format is at the top of the script.
