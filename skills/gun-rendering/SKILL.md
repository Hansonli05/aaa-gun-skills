---
name: gun-rendering
description: Get a sharp first-person gun in Unreal Engine 5 - fix ghosting and smearing, choose TSR or DLSS, set screen percentage, Lumen, shadows and light on the gun. Use when a gun or hands blur in motion, look noisy or flat, or when picking quality presets for a first-person game.
---

# Gun rendering

| You give | You get |
| --- | --- |
| an Unreal Engine 5 project with a first-person gun | a cause for the smear, settings to paste, quality presets |

Written for Unreal Engine 5.9. Settings to copy: [assets/first_person.ini](assets/first_person.ini)

## 1. Fix ghosting first

The gun, the hands and the camera move every frame. If code moves them **as a teleport**, the engine forgets how fast they moved. Every method that reuses old frames then smears them: TSR, DLSS, FSR and motion blur.

- In the update of every frame, leave Teleport off (in C++, `ETeleportType::None`).
- Use teleport only for a real jump, such as a respawn.
- Check with `ShowFlag.VisualizeMotionBlur 1`. A moving gun must have color.

No setting repairs missing motion vectors.

## 2. TSR or DLSS

| | TSR | DLSS |
| --- | --- | --- |
| Runs on | every card that runs UE5 | NVIDIA RTX |
| Setup | built in | plugin from NVIDIA |
| Use | as the default | as an option in the menu |

We built and measured with TSR. We have not measured DLSS.

## 3. Quality steps

| Preset | Render scale | Sharpening | Frame time |
| --- | --- | --- | --- |
| Low | 50 % | .5 | 4.1 ms |
| Medium | 58 % | .5 | 4.8 ms |
| High | 66.7 % | .45 | 6.6 ms |
| Ultra | 77 % | .75 | 10.9 ms |
| Native | 100 % | .3 | 15.1 ms |

One of our scenes at 2560 x 1600 on a laptop with an RTX 5070 Ti, standing still. Your numbers will differ. A texture bias of `-.3` brings back detail that upscaling loses.

## 4. Light on the gun

- **Lumen** for light and reflections. Dark metal needs something to reflect.
- **Virtual shadow maps,** and the gun casts shadows on itself. Without them the parts seem to float.
- **A weak key light from one side and a cool rim from the other,** on the gun only.
- **Fixed exposure.** Otherwise the gun changes color when the player looks at the sky.
- **No motion blur** as the default.
- **Near clip plane** at about 3 cm, or the stock gets cut.
- **A restrained grade:** contrast 1.10, saturation .96, bloom .4, vignette .2, ambient occlusion .55. If you notice the grade, it is too strong.

## Done when

- [ ] Turn fast and look at the edges of the gun: no smear
- [ ] Look from the dark into the light: the gun keeps its color
- [ ] Each preset holds its frame time during a burst
