---
name: gun-feel
description: Tune how a game gun feels to shoot - recoil, camera climb, sway, muzzle flash, tracers and hit effects - with values in a table and a fixed order. Use when a gun feels weak, floaty, too easy or unreadable, or when all guns feel the same. For any engine.
---

# Gun feel

| You give | You get |
| --- | --- |
| a gun that fires in your engine | one row of numbers per gun, tuned in order, and a list of effects to change |

A guide without scripts. Keep feel as data, one row per gun, so no gun needs its own code.

| Value | Meaning |
| --- | --- |
| Back | how far one shot pushes the gun toward the shoulder, hip and aimed |
| Turn | how far the muzzle turns: up, sideways, roll |
| Return | how fast the gun swings back. Slower feels heavier |
| Climb | how far the camera rises. The player learns to pull against it |
| Camera shake | small. It never moves the shot, and it can be switched off |
| Sway | how far the gun trails when the player turns |

## Tune in this order

1. **Rate and damage.** Work out the time to kill, near and far, for all guns together.
2. **Weight.** A heavy gun moves far and slowly, a light one is back before the next round. The gun should be most of the way back when the next round fires.
3. **Aimed kick.** The target stays visible through a whole burst. Raise Back before Turn: travel toward the eye reads as power, turning hides the target.
4. **Hip kick.** Stronger, and in another direction than the neighbouring guns.
5. **Climb.** The same pattern every time, so it can be learned.
6. **Reload.** Once the magazine is in, let the player cancel the rest.

Change one value at a time and record before and after with the same camera. The sight and the shot must agree.

## Flash, tracers and hits

- **Flash:** one or two frames, a new shape each time, a hard white core. It lights the room and is gone within 50 ms.
- **Keep the sight line clear.** While aiming, let the flash burn to the left and right.
- **Tracers:** only some rounds glow, for example 1, 4 and 7. A faint trail stays for about 80 ms. A line on every shot looks like a laser.
- **Hits:** dust hangs for about .7 s and marks stay. Draw far hits a little larger, or nobody sees them.
- **Every material answers differently,** in picture and sound.

## Done when

- [ ] A full burst while aiming keeps the target visible
- [ ] The first aimed shot lands on the sight
- [ ] With the names hidden, a player can tell the guns apart
- [ ] It feels the same at 30 and 120 frames per second
