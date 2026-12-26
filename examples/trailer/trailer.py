"""Makes the trailer (README.md): ``speaker``, ``window``, ``session``, ``sound``, ``frames``, ``join``.

    .venv/bin/python examples/trailer/trailer.py speaker          # a Speaker object added in Blender's window, filmed and baked (20 min)
    .venv/bin/python examples/trailer/trailer.py window           # Blender's window, filmed (30 min)
    .venv/bin/python examples/trailer/trailer.py session          # the commands in the window, run (5 min)
    .venv/bin/python examples/trailer/trailer.py sound            # out/trailer/trailer.wav, sound.json
    .venv/bin/python examples/trailer/trailer.py frames [N ...]   # out/trailer/frames/*.jpg (all, or some)
    .venv/bin/python examples/trailer/trailer.py join             # out/trailer/trailer.mp4, trailer_1080.mp4
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import cut
import films

HERE = films.HERE
FRAMES = films.OUT / "frames"


def draw(n: int) -> int:
    import picture

    picture.frame(n).save(FRAMES / f"{n:05d}.jpg", quality=96, subsampling=0)
    return n


def frames(numbers: list[int], jobs: int) -> None:
    FRAMES.mkdir(parents=True, exist_ok=True)
    if not numbers:
        for old in FRAMES.glob("*.jpg"):  # of a longer cut
            if int(old.stem) >= cut.total():
                old.unlink()
    with Pool(jobs) as pool:
        for k, _ in enumerate(pool.imap(draw, numbers or range(cut.total()), chunksize=4), 1):
            if k % 100 == 0:
                print(f"{k} frames", flush=True)


def in_window(script: str, *args: str) -> None:
    """Runs a script on the race's scene in Blender's window, on a virtual display of the picture's size."""
    w, h = cut.SIZE
    subprocess.run(
        ["xvfb-run", "-a", "-s", f"-screen 0 {w}x{h}x24 +extension GLX",
         "blender", "--gpu-backend", "opengl", "--enable-event-simulate", "--factory-startup", "-y", "--window-geometry", "0", "0", str(w), str(h),
         str(films.projects()["race"] / "film_test.blend"), "--python", str(HERE / script), "--", *args], check=True)


def speaker() -> None:
    """Films the racer getting its Speaker object, and bakes the scene that comes out."""
    out = films.OUT / "speaker"
    out.mkdir(parents=True, exist_ok=True)
    in_window("speaker.py", "--out", str(out))
    subprocess.run([str(Path(sys.executable).parent / "soundstage"), "bake", str(films.projects()["race"] / "film_test.blend"),
                    "--run", str(HERE / "speaker_shot.py"), "--out", str(films.OUT / "bakes" / "speaker")], check=True)


def window() -> None:
    out = films.OUT / "window"
    out.mkdir(parents=True, exist_ok=True)
    in_window("window.py", "--out", str(out), "--frames", f"{cut.WINDOW_FIRST}-{cut.WINDOW_LAST}")


def session() -> None:
    """Runs the two commands the window shows, with the script it shows, and keeps what they answer."""
    out = films.OUT / "window"
    soundstage = str(Path(sys.executable).parent / "soundstage")
    run = lambda *cmd: subprocess.run([soundstage, *cmd], check=True, cwd=out, capture_output=True, text=True).stdout.splitlines()  # noqa: E731
    bake = run("bake", "--verbose", str(films.projects()["race"] / "film_test.blend"), "--run", str(HERE / "race_shot.py"), "--run", str(HERE / "sounds.py"), "--out", "race")
    render = run("render", "race/scene.json", "-o", "mix.wav", "--normalize", "-20")
    first = next(n for n, line in enumerate(render) if line.startswith("wrote"))
    answers = {"bake": next(line for line in bake if line.startswith("baking")).split(";")[0], "render": "\n".join(render[first:first + 6])}
    (out / "session.json").write_text(json.dumps(answers, indent=1))
    print("\n".join(answers.values()))


def join() -> None:
    """The master at full size, and a copy 1920 wide."""
    common = ["-c:v", "libx264", "-preset", "slow", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
              "-c:a", "aac", "-b:a", "320k", "-shortest", "-movflags", "+faststart", "-map_metadata", "-1", "-fflags", "+bitexact"]
    matrix = "scale={}:out_color_matrix=bt709:out_range=tv:flags=lanczos"
    for name, size, crf in (("trailer", "3840:1606", 17), ("trailer_1080", "1920:804", 19)):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(cut.FPS), "-i", str(FRAMES / "%05d.jpg"), "-i", str(films.OUT / "trailer.wav"),
                        "-vf", matrix.format(size), "-crf", str(crf), *common, str(films.OUT / f"{name}.mp4")], check=True)
        print(films.OUT / f"{name}.mp4")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=("speaker", "window", "session", "sound", "frames", "join"))
    p.add_argument("only", nargs="*", help="sound: shots to render again; frames: trailer frames to draw")
    p.add_argument("--jobs", type=int, default=16)
    a = p.parse_args()
    if a.step == "sound":
        import sound

        sound.make(a.only or None)
    elif a.step == "speaker":
        speaker()
    elif a.step == "window":
        window()
    elif a.step == "session":
        session()
    elif a.step == "frames":
        frames([int(n) for n in a.only], a.jobs)
    else:
        join()


if __name__ == "__main__":
    main()
