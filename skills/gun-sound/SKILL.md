---
name: gun-sound
description: Plan, prompt, choose and check game gun sounds - shot, bolt, magazine, belt, echo - and time them to the frames of an animation. Use when a shot sounds dull, soft or fake, when a burst hisses or repeats, or when reload sounds do not match the hands. Works with recordings, libraries or a sound generator such as ElevenLabs.
---

# Gun sound

| You give | You get |
| --- | --- |
| a finished clip, or only the kind of gun | cue map, prompts, chosen takes, a crisp score, a timing check |

Needs Python 3.10 with numpy, no Blender. `S` is `${CLAUDE_SKILL_DIR}/scripts`, the `scripts` folder beside this file.

**No sound tool?** Stop after step 2. The user can record, buy or generate the sounds from the cue map and prompts.

## Steps

**1. Write the cue map.** Read the frames from the finished clip, not from the plan.

```
python S/audit_audio.py --example cues.json      an example to edit
python S/audit_audio.py cues.json --plan         check it before there are sounds
```

`frame` is where a sound starts, `contact` where it is loudest. A scrape starts before its click. Hang sounds on named events, so they survive a change of timing.

**2. Write the prompts.** Material, one movement, how it ends. One event per take.

| Sound | Prompt that worked |
| --- | --- |
| Rifle or shotgun | Single 12 gauge shotgun blast, extremely close, instant hard crack at the very start, huge dry boom. |
| Pistol | Single loud close pistol gunshot outdoors, crisp bark, realistic isolated single shot. |
| Metal part | One massive steel slam with a short spring rattle. |
| Echo | One shot only, then the echo fades naturally into silence. |

- Technical names and model numbers mostly failed.
- Light latches ring like a bell. Ask for "hard dull stop" and "dry".
- Prompt influence .45 for shots, .5 to .55 for metal.
- Order the shot crisp from the start: 5 prompts with 4 takes each. More treble does not save a dull take.
- State the price and wait for a yes before you generate. A take cost us about 2.6 ElevenLabs credits.

**3. Choose.** Refuses dull, noisy, clipped, doubled and cut takes, ranks the rest.

```
python S/pick_takes.py shot  Raw/Shot/*.wav
python S/pick_takes.py metal Raw/MagIn/*.wav --keep 5
```

**4. Mix, then score the finished shots.**

```
python S/score_shot.py Final/Shot*.wav --bolt Final/Bolt*.wav --echo Final/Echo*.wav --rpm 700
```

| Crisp gate | Goal | heavy | shotgun |
| --- | --- | --- | --- |
| Time to the peak | .15 ms or less | same | same |
| First 4 ms over the next 56 | 3.5 dB or more | same | same |
| Part above 1 kHz | -6 dB or more | -7.5 | -8.5 |
| Part above 4 kHz | -13 dB or more | -13.5 | -14.5 |
| Shot over its own bolt, above 4 kHz | 0 dB or more | same | same |
| Shot over its echo, above 4 kHz | -2 dB or more | same | same |
| Highs fall between two rounds | 14 dB or more | same | same |

**5. Check the timing:** `python S/audit_audio.py cues.json --report timing.json`

**6. Listen.** Numbers have no ears. The user listens before anything goes into the game, and your report says who listened.

## What makes a shot sound real

- **The first millisecond.** Generated shots often take 3 to 15 ms to their peak and sound like plastic. Cut the slow start, or lay a crack of 3 to 4 ms over it.
- **Separate layers:** shot, bolt, first round, last round, echo, falling case.
- **No room in the shot.** The echo is its own sound, chosen by place.
- **Enough takes:** 8 for a slow gun, 12 for an automatic, 16 for a belt-fed gun. The ear finds a repeat at once.
- **Bolt and belt on their own rows** with about 10 takes. In a fast gun keep the belt near 20 ms.
- **A bolt worked by hand:** one sound per metal stop.
- **A suppressor removes the boom,** never the crack.
- **Level:** a shot sits about 14 dB above the magazine of the same gun.
- **Voices at a time:** about 5 shots, 3 mechanical sounds, 2 echoes. Fade the oldest.
