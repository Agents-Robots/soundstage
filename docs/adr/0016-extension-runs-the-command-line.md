# 0016. The Blender extension edits the tags and runs the command line

- Status: Accepted
- Date: 2026-12-26
- Ticket: #59

## Context

SoundStage was a command-line tool. Speaker objects made it usable without scripts, but a terminal, a
Python environment and custom properties remained between an animator and the first sound. Most
people who animate in Blender expect a panel and a button.

An extension runs in Blender's own Python, under the rules of extensions.blender.org: packages come as
wheels inside the zip, nothing is fetched while it runs. The engine needs numba, scipy, soxr and
others. Blender's Python has a program of its own next to it in the builds from blender.org.

The existing ways to use SoundStage (scripts, agents, headless farms) must stay as they are, and
[ADR 0003](0003-tags-as-custom-properties.md) had rejected property groups because a bake with
`--factory-startup` cannot read them.

## Decision

1. **The panel is an editor for the existing data.** Blender properties with getters and setters read
   and write `obj["sfx"]`, the fields and `sfx_` properties of speakers, and `scene["sfx_settings"]`.
   Only what is an option of the command line (output, loudness) is stored by the extension itself.
2. **A render is `soundstage make` as a program of its own**, run by Blender's Python on a temporary
   copy of the .blend. Progress and messages come over its output. The extension contains no second
   way to bake or render.
3. **The engine never runs in Blender's own process.** The panel uses the modules of `soundstage`
   that need the standard library or numpy only.
4. **`soundstage` is bundled as a wheel** like its dependencies, with the versions and hashes of these
   in `extension/wheels.txt`. The extension has the version of the package.
5. **The mix goes into the video sequencer**, which plays it with the animation and writes it into
   rendered videos.
6. **Blender 5.1 is the minimum** for the extension. The command line keeps the oldest LTS.

## Alternatives considered

- **The engine inside Blender** (a thread or a modal operator): no second program and no copy. But
  loading numba takes seconds and compiling longer, Python's threads would share the interpreter with
  Blender's interface, the bake steps through the frames of the scene that the user is working on, and
  a crash takes unsaved work with it.
- **An extension that calls an installed `soundstage`**: a zip of 100 kB instead of 100 MB, but the
  terminal and the Python environment stay in the way of the first sound.
- **Property groups as the store**: simpler code, but two sources of truth, and files that make
  another mix on the command line than in the panel.
- **Without numba**, in numpy alone: a zip a third as large. The time-varying loops would be slower by
  orders of magnitude.
- **Blender 4.5 LTS as well**: its numpy (and that of 5.0) corrupts memory when its linear algebra runs
  on several threads, which a bake needs; its Python is also another version, so every system would
  need a second set of wheels.
- **Live preview while the timeline runs**: another engine with other models. Out of scope
  (requirements).

## Consequences

- One zip per system, about 100 MB. A new Python version in Blender needs new wheels and a new
  release.
- Every setting in the schema needs a label and a place in the panels; tests fail without.
- Each render saves a copy of the .blend and starts Blender a second time, which costs a few
  seconds, more for files of several gigabytes.
- The first render after an installation compiles the engine's loops.
- In Blender, speakers are muted while the mix is in the sequencer; `sfx_muted` keeps them in the mix.
