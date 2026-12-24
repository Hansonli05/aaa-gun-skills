# Contributing

- **A bug:** the command, the full output and your Blender version.
- **A gun you made:** the side view, the `close` view, `Score.json` and `Size.json`.
- **A change:** keep it small. For anything visual add a picture before and after.

Run the tests. They need numpy, not Blender:

```
python -m unittest discover tests
```

After a change to a Blender script, also run the skill it belongs to once.

**Shared scripts:** every skill folder works alone, so `rig.py`, `run_blender.py`, `render_views.py`, `patches.py` exist in several skills. They must stay identical. Change one, then run `python tests/sync.py rig.py skills/gun-modeling`.

Contribute only work that you made or may share. No ripped assets, no real brands, nothing about making real weapons.
