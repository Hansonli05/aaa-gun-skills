---
name: gun-export
description: Export a Blender gun, its moving parts and its clips as FBX or glTF for Unreal, Unity or Godot, and connect it in the engine. Use when a finished gun has to get into a game, or when an imported gun has the wrong scale, normals or animation.
---

# Gun export

| You give | You get |
| --- | --- |
| a .blend with the gun, and optionally clips | one skinned mesh with a bone per moving part, and one file per clip |

Needs Python 3.10 with numpy and Blender 5. `S` is `${CLAUDE_SKILL_DIR}/scripts`, the `scripts` folder beside this file. If Blender is not found, set the variable `BLENDER` to its program file.

## Export

```
python S/run_blender.py export_game.py -- --scene Motion.blend --out Export --clips "A_WrenReload,A_WrenInspect"
```

`--format glb` writes glTF, `--hands` takes the arms along. Without an armature the gun is written as a plain mesh. The scene itself is not changed. Bone names come from `rig.json`: write one with `python S/rig.py > rig.json` and change what differs.

| Engine | Format | Note |
| --- | --- | --- |
| Unreal | FBX | import as a skeletal mesh, then the clips on the same skeleton |
| Unity | FBX | needs the normal map with `--opengl`, see gun-texturing |
| Godot | glTF | needs the normal map with `--opengl` |

## Connect

1. Attach the gun where the clip expects it. With the test dummy the gun follows the right wrist.
2. Hide the spare magazine until the reload needs it.
3. Let markers or notifies start the sounds, each once.
4. Add the ammunition at one fixed moment. A reload that is cancelled earlier gives nothing.
5. Aim by moving the gun until the sight lies on the middle of the screen.

## Done when

- [ ] Size and direction are right beside a character
- [ ] Hip, aim, fire, both reloads, inspect and draw play
- [ ] Every action can be stopped halfway: shoot, sprint, change the gun
- [ ] Third person and other players look right, if your game has them

## Limits

We checked the files by importing them into Blender again, not in every engine.
