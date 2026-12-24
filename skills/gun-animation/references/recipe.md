# The clip recipe

A JSON file with `{"actions": [...]}`. [inspect_example.json](../assets/inspect_example.json) is a complete inspect that passes the hand gate on the test dummy:

```
python S/run_blender.py demo_arms.py -- --out Arms.blend
python S/run_blender.py author_action.py -- --scene Arms.blend --plan inspect_example.json --out Motion.blend
python S/run_blender.py score_motion.py -- --scene Motion.blend --inspect A_DemoInspect
```

With the gun-modeling skill, `new_weapon.py Wren --rig Arms.blend` puts a gun into its hands first.

| Field | Meaning |
| --- | --- |
| `mode` | `create` from one still pose (`source_frame`, `end`), `adapt` a clip, or `reuse` it unchanged |
| `source` | the action to start from |
| `map` | adapt only: pairs of new frame and source frame, to change the timing |
| `tracks` | `roots` are the bones that move, with everything below them. `keys` are `[frame, x, y, z, rx, ry, rz]`, offsets in cm and degrees |
| `space` | the bone whose axes count, or none for the axes of the armature |
| `pivot`, `ease` | the bone to turn around, `smooth` or `linear` |
| `holds` | `follower` stays fixed to `target` from `start` to `stop` and lets go until `release` |
| `ik` | `["l", "r"]` keeps shoulder and wrist in place and bends the elbow |
| `markers` | named frames for sounds and game events |
| `loop` | checks that the last pose equals the first |
| `watch`, `max_step_mm`, `max_step_deg` | bones that may not jump further than this in one frame |

- Every track has keys at frame 0 and at `end`.
- Move the wrist that carries the gun first, then the parts on it.
- Put the hand in the right place before a hold begins. A hold keeps mistakes too.
- Check the axes of your own bones with one small move and a strip. In the test dummy, bones of the gun use x forward, y left, z up.
- The scene needs plain quaternion keys. Bake constraints, drivers and NLA first.
- The output file must be new. Your scene is never changed.
