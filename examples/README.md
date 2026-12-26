# examples

Script-built example scenes and tagging scripts.

| File | What it is |
|---|---|
| `yard.py` | Builds a yard with its sounds: a ball bounces off a roof, crates and a sheet of metal slide off shelves (rigid bodies), somebody walks past (bones), a buggy idles, revs up and drives away (a property with keyframes). No frame of a sound is written down; the sounds are the starter sounds. 30 fps, frames 1-420. |
| `flyby.py` | Builds the flyby scene from scratch: a camera dollies forward, a ship passes left to right at 30 m/s, a beacon on the left, a crate falls and lands at frame 180. 30 fps, frames 1-240. |
| `flyby_sounds.py` | Tags for the flyby scene, applied at bake time with `--run` (the pattern for existing animations). |
| `sounds_template.py` | Template tagging script to copy next to your own animation ([agent guide](../docs/agent-guide.md)). |
| `showcase/` | Feature showcase: one chapter per feature with simple shapes and synthetic sounds, build, bake, per-pass render and known-answer checks ([README](showcase/README.md)). |
| `race_sounds.py` | Tags for six racers at half the speed of sound: the script of [how a race film got its sound](../docs/race-film.md). The film's scene is not in this repository. |
| `trailer/` | The trailer, cut from two films outside this repository, with their sources drawn in ([README](trailer/README.md)). |

```bash
blender -b --factory-startup --python examples/yard.py -- --save out/yard/yard.blend
.venv/bin/soundstage make out/yard/yard.blend --plot

.venv/bin/python tools/make_test_samples.py
blender -b --factory-startup --python examples/flyby.py -- --save out/flyby.blend
.venv/bin/soundstage bake out/flyby.blend --run examples/flyby_sounds.py --out out/flyby
.venv/bin/soundstage render out/flyby/scene.json -o out/flyby/mix.wav --report --plot --set reverb=city
```
