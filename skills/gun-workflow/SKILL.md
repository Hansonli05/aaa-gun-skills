---
name: gun-workflow
description: Build a complete first-person game gun from a photo or description, from gray model to a gun that plays in the engine. Runs the single gun skills in order, with a check after each. Use when the user wants more than one part, such as a model with textures and animations. For one part alone, use that skill directly.
---

# Gun workflow

One gun, start to finish. Each step belongs to a skill that knows the details. This page says which step comes next and when it is done.

## 1. Settle the job

Ask only what the request leaves open, all at once:

- **What:** photo or description, and the kind of gun (smg, carbine, rifle, shotgun, sniper, machinegun).
- **How far:** model only, with animations, or ready to play.
- **What exists:** arms and rig, engine, a sound tool.

No photo? Agree on three things that make the outline, and on the colors. Show the gray side view early.

## 2. Run the steps

| Step | Skill | Needed for | Done when |
| --- | --- | --- | --- |
| Model | `gun-modeling` | every gun | shape gate and size gate PASS, clay pictures look right |
| Texture | `gun-texturing` | every gun | surface check ok, looks right in color |
| Animate | `gun-animation` | hands on screen | hand gate PASS, the strip and the clip look right |
| Sound | `gun-sound` | ready to play | crisp gate PASS, cues land on their frames, the user has listened |
| Export | `gun-export` | every gun | files open in the engine at the right size |
| Feel | `gun-feel` | ready to play | a full burst keeps the target visible |
| Picture | `gun-rendering` | Unreal, or ghosting | a fast turn leaves no smear |

If a skill is missing, say so and name it. Do not improvise its step.

## 3. Rules for every step

- **Do not start a step on a failed one.** Scratches on a flat box still look like a flat box.
- **PASS is the floor, the picture decides.** A gate only finds known mistakes. Put each result beside the reference, and beside the best gun the project already has, at the same scale.
- **Show the user the gray model before texturing,** and the first clip before making the others. These are the cheap moments to change direction.
- **Work on copies.** Every take gets a new file.
- **Ask before spending** credits or money, and name the price.
- **Use invented names and markings.** Note where every mesh, clip and sound came from. Never ship ripped assets.
- **Report plainly:** what passed, what failed, what nobody has looked at or listened to.

This makes art for games. It does not explain how real firearms work or are made.
