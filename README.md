# AAA Gun Skills for AI

**Make AAA-style first-person guns with AI: model, textures, animations and sound. Seven skills, use one or run them all.**

Give your coding agent (Claude Code, Codex) a photo. It models the gun in Blender, textures it, animates the hands, plans the sound and exports to your engine. Scripts **measure the result and reject slop** before you build on it.

![Shooting, reloading and inspecting an AK in the game](docs/images/hero.webp)

*Real gameplay in Unreal Engine 5, with a gun made this way. The arms are not part of this repo.*

## Pick a skill

| Skill | Use it when | You give | You get |
| --- | --- | --- | --- |
| [gun-workflow](skills/gun-workflow/SKILL.md) | you want a gun from start to finish | photo or description | everything below, in order |
| [gun-modeling](skills/gun-modeling/SKILL.md) | you need a model, or yours looks flat or thin | side photo | gray model with moving parts |
| [gun-texturing](skills/gun-texturing/SKILL.md) | it looks like plastic, or too scratched | any .blend gun | base color, normal, ORM |
| [gun-animation](skills/gun-animation/SKILL.md) | a reload or inspect looks stiff | gun and arms | draw, reload, inspect clips |
| [gun-sound](skills/gun-sound/SKILL.md) | shots sound dull or repeat | a clip, or raw takes | cue map, prompts, chosen takes |
| [gun-feel](skills/gun-feel/SKILL.md) | shooting feels weak | a gun that fires | recoil and effect values |
| [gun-rendering](skills/gun-rendering/SKILL.md) | the gun smears in motion | Unreal 5 project | cause, settings, presets |
| [gun-export](skills/gun-export/SKILL.md) | it has to get into a game | finished .blend | FBX or glTF |

Each skill works alone, so you can copy just one folder. Only gun-workflow needs the others.

## Install

You need Python 3.10 or newer with numpy (`pip install numpy`) and [Blender 5](https://www.blender.org/download/). Sound, feel and rendering work without Blender.

**Claude Code**

```
/plugin marketplace add Hansonli05/aaa-gun-skills
/plugin install aaa-gun-skills@aaa-gun-skills
```

**Codex and others:** copy the folders you want from `skills` into the skills folder of your agent, for example `~/.codex/skills`.

## Ask for it

Attach a photo and write what you want. The agent picks the skill.

| You write | Runs |
| --- | --- |
| *Make a carbine from this photo, with textures and an inspect.* | gun-workflow |
| *My rifle looks like a toy. Score it and tell me why.* | gun-modeling |
| *Texture gun.blend. Dark metal, sand colored grip.* | gun-texturing |
| *Here is my reload clip. Why does it look stiff?* | gun-animation |
| *Pick the best of these 20 gunshot takes.* | gun-sound |
| *My gun ghosts when I turn in Unreal.* | gun-rendering |

You can also call a skill by name: `/aaa-gun-skills:gun-modeling`.

## The full workflow

```mermaid
flowchart LR
    P[Photo] --> M[Model]
    M --> G1{Shape and size}
    G1 -- fail --> M
    G1 -- pass --> T[Texture]
    T --> G2{Surface}
    G2 -- fail --> T
    G2 -- pass --> A[Animate]
    A --> G3{Hands}
    G3 -- fail --> A
    G3 -- pass --> S[Sound]
    S --> G4{Crisp}
    G4 -- fail --> S
    G4 -- pass --> E[Export]
    E --> F[Feel and picture]
    G2 -. model only .-> E
```

**Always needed:** model, texture, export. **Optional:** animation, sound, feel, rendering.

After every check the agent also has to look at the picture. A check only finds known mistakes.

## What the checks look for

| | Slop | AAA | Check |
| --- | --- | --- | --- |
| **Shape** | a flat box with details drawn on it | many layers, light catches an edge everywhere | largest flat plane under 15 % |
| **Size** | true to scale, thin on screen | fills the hands | measured through the player's camera |
| **Surface** | bright, scratched everywhere | calm dark metal, wear where hands rub | bright chips under 2.5 % |
| **Hands** | glued to the gun | let go, regrip, every finger moves | 10 left finger joints move |
| **Motion** | one speed | fast moves, short holds, weight | 8 moves, 400 degrees per second |
| **Sound** | one soft bang | instant crack, separate layers | peak within .15 ms |
| **Picture** | smears in motion | sharp | motion vectors, by eye |

## Proof

**Shape.** Same gun, same camera, no textures. Left is our first AI version, right is after the shape gate.

![Before and after the shape gate](docs/images/before-after.jpg)

**Motion.** The example inspect from this repo on the test dummy, seen by the player. The agent gets this strip for every clip.

![An inspect as a strip of pictures](docs/images/strip.jpg)

| Measured on our own guns | Before | After |
| --- | --- | --- |
| Rifle: largest flat plane | 34 % | **7 %** |
| Shotgun: largest flat plane | 28 % | **10 %** |
| Shotgun inspect: fastest turn | 198 °/s | **752 °/s** |
| Shotgun inspect: path of the left hand | 0 cm | **66 cm** |

**In the game.** Two more guns, recorded in Unreal Engine 5.

| Shoot | Reload | Inspect |
| --- | --- | --- |
| ![Submachine gun firing](docs/images/burst.webp) | ![Belt-fed machine gun reload](docs/images/reload.webp) | ![Submachine gun inspect](docs/images/inspect.webp) |

## Try it without an agent

```
python skills/gun-modeling/scripts/new_weapon.py Wren --folder guns/Wren
```

In about half a minute you have a gray gun in `guns/Wren` that passes both gates. Change the outlines in `Wren.py`, add `--again`, and see what the gates say.

![The starter gun, straight from the scripts](docs/images/starter.jpg)

## Honest limits

- **Not one click.** Expect several rounds, and look at every picture yourself.
- **One photo shows one side.** The rest is a guess that you should check.
- **The starter is a rifle.** A pistol, shotgun or belt-fed gun takes more changes, and pistols have no size goals yet.
- **Arms are not included,** only a test dummy.
- **Tested on Windows with Blender 5.3.** macOS and Linux should work, nobody has tried. Exports were checked in Blender, not in every engine.

This is for virtual art. It does not describe how to make or change a real weapon.

[Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)
