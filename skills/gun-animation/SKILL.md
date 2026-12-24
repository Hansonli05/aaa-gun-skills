---
name: gun-animation
description: Animate first-person hands and gun parts in Blender - draw, reload, inspect, fire, bolt, pump and belt - and check by measurement and from the player's camera that they look alive. Use for new gun clips, or when a reload or inspect looks stiff, floaty, glued on or hides the gun. Works with your own rig.
---

# Gun animation

| You give | You get |
| --- | --- |
| a .blend with arms, gun and one bone per moving part | clips named `A_<Gun><Action>`, a score, a picture strip from the player's eye |

Needs Python 3.10 with numpy and Blender 5. `S` is `${CLAUDE_SKILL_DIR}/scripts`, the `scripts` folder beside this file. If Blender is not found, set the variable `BLENDER` to its program file.

**No arms yet?** `demo_arms.py` makes a test dummy. It is not art for a game.
**Own rig?** `python S/rig.py > rig.json`, then change the names to those of your bones and set `hip` to your camera. Scripts read `rig.json` from the current folder.

## Steps

**1. Decide per clip,** not per gun.

| Route | When |
| --- | --- |
| Reuse | same hands, same contacts, same timing |
| Adapt | same performance, but a contact or the timing differs |
| Create | other hand, other control, other order, or nothing to start from |

Idle, run and fire can often be shared. Draw, reload and inspect give a gun its character: make them for each gun.

**2. Fix the hip pose first.** Every clip starts and ends there. Close to the player and straight: roll within 1 degree, muzzle 1 to 4 degrees inward, crosshair free.

**3. Write the clip and bake it.** Format: [references/recipe.md](references/recipe.md)

```
python S/run_blender.py author_action.py -- --scene Gun.blend --plan actions.json --out Motion.blend
```

**4. Score it.**

```
python S/run_blender.py score_motion.py -- --scene Motion.blend --inspect A_WrenInspect --draw A_WrenRaise
```

| Clip | Hand gate | Goal |
| --- | --- | --- |
| Inspect | separate moves with short holds | 8 or more |
| | fastest turn | 400 degrees per second or more |
| | path of the left hand along the gun | 40 cm or more |
| | finger joints that move, left and right | 10 and 5 or more |
| Draw | path of the left hand | 15 cm or more |
| | left finger joints that move | 3 or more |

**5. See what the player sees,** then watch the clip at full speed.

```
python S/run_blender.py clip_strip.py -- --scene Motion.blend --clip A_WrenInspect --out inspect.png
```

A clip can pass the gate and still push the stock into the camera. Only the strip shows that.

## What makes it alive

- **Draw:** one real action while the gun comes up. Put it on the left side, controls at the back are hard to see.
- **Inspect:** at least one real action, such as pulling the handle or looking into the port.
- **Holds:** 5 to 10 nearly still frames between fast moves. Even speed is what looks generated.
- **Overlap:** the gun leads, the hand follows, the fingers close last, one after the other.
- **Weight:** a heavy gun starts slowly and overshoots a little.
- **Whatever a hand pulls moves with it,** in every clip.

## What to look for in the strip

- The left hand enters from the left. From elsewhere it looks like a third arm.
- Hands hide at most 40 % of the gun, and no control for more than 10 frames.
- Nothing comes closer than 4 cm to the eye.
- Nothing moves more than 6 cm in one frame.
- Fingers open before they close on a soft part. No thumb inside the handguard.
- The wrist stays within about 45 degrees of straight. The elbow follows one smooth curve.
- Hidden parts, such as the spare magazine, move only while fully hidden.

## Special actions

- **Bolt by hand:** each metal stop is an event. The next shot waits for the end of the clip. The last round leaves the bolt alone. The eyepiece moves at most .6 cm.
- **Pump:** tie the left hand to the pump and move the pump.
- **Single rounds:** split the reload into start, one insert and end. The insert begins and ends in the same pose.
- **Belt:** one bone per visible round, hidden when fewer are left. Plan 4.5 to 5.2 seconds with one clear picture per step. One hand always holds the gun.

## Many moving parts

`plan_actions.py draft` lists parts and clips, `resolve` checks them, `audit_parts.py` and `verify_trial.py` prove that each part moves in the clips that need it. Worth it for a full set of clips, not for one. The usage is at the top of each script.
