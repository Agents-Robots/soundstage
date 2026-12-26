"""Check in a real window what the tests cannot: Blender without a window has no timers and plays no sound.

    python tools/build_extension.py --platform windows-x64
    python tools/check_extension_window.py                # opens Blender for about a minute; "ok" or "FAILED" per line

Installs the newest zip for this system into a user folder of its own and works with the panel's operators: a render
(the first compiles the engine), one more while its mix is being played, one that is cancelled, one whose file is
left for another, and one during which Blender quits. After each the disk and the list of processes are looked at.
On a machine without a display: ``xvfb-run -a python tools/check_extension_window.py``.

The same file is the script that runs inside Blender (``work``).
"""

from __future__ import annotations

import hashlib
import os
import random
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SYSTEMS = {"linux": "linux_x64", "win32": "windows_x64", "darwin": "macos_arm64"}
SECONDS = 600
FRAMES = 1440


def tell(what: str, good: bool = True, detail: str = "") -> None:
    print(f"{'ok' if good else 'FAILED'}: {what}{f' ({detail})' if detail else ''}", flush=True)


def programs() -> str:
    """The command lines of all processes."""
    command = ["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }"] \
        if sys.platform == "win32" else ["ps", "-axww", "-o", "args="]
    return subprocess.run(command, capture_output=True, text=True, errors="replace").stdout


def gone(folder: Path) -> tuple[bool, str]:
    """Whether a render has left neither its folder nor a process (every one of them names the folder)."""
    for _ in range(20):
        left = [text for there, text in ((folder.exists(), "folder"), (folder.name in programs(), "process")) if there]
        if not left:
            break
        time.sleep(0.25)
    return not left, "left: " + ", ".join(left) if left else ""


def main() -> None:
    zips = sorted((REPO / "out" / "extension").glob(f"soundstage-*-{SYSTEMS[sys.platform]}.zip"), key=os.path.getmtime)
    if not zips:
        sys.exit("run tools/build_extension.py for this system first")
    with tempfile.TemporaryDirectory(prefix="soundstage window ü ") as tmp:
        user = Path(tmp) / "user"
        user.mkdir()  # without the folder Blender takes the user's own one
        env = {**os.environ, "BLENDER_USER_RESOURCES": str(user), "PYTHONUTF8": "1"}
        subprocess.run(["blender", "--command", "extension", "install-file", "-r", "user_default", "-e", str(zips[-1])],
                       check=True, env=env, stdout=subprocess.DEVNULL)
        opengl = ["--gpu-backend", "opengl"] if sys.platform == "linux" else []
        ran = subprocess.run(["blender", "--factory-startup", *opengl, "--python", __file__, "--", tmp], env=env, timeout=SECONDS,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        lines = ran.stdout.splitlines()
        print("\n".join(x for x in lines if x.startswith(("ok: ", "FAILED: ", "Traceback", "  File ", "Error", "note: "))))
        last = next((x.removeprefix("last render: ") for x in lines if x.startswith("last render: ")), None)
        if last is None:
            print("\n".join(lines[-20:]))
            sys.exit("FAILED: Blender ended early")
        tell("quitting during a render", *gone(Path(last)))
    sys.exit("FAILED: " in ran.stdout)


# inside Blender


def noise(path: Path, seconds: float = 2.0, rate: int = 48000) -> None:
    drawn = random.Random(1)
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", ""))
        f.writeframes(b"".join(struct.pack("<h", int(9000 * drawn.uniform(-1, 1))) for _ in range(int(seconds * rate))))


def work(tmp: Path):
    """The check itself. Yields the seconds until the next step."""
    import addon_utils
    import bpy

    addon_utils.enable("bl_ext.user_default.soundstage", default_set=True)
    from bl_ext.user_default.soundstage import job, place

    window = bpy.context.window_manager.windows[0]
    scene, cube = bpy.context.scene, bpy.data.objects["Cube"]

    def ops(name: str, module=bpy.ops.soundstage, **options):
        area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
        with bpy.context.temp_override(window=window, area=area, region=next(r for r in area.regions if r.type == "WINDOW")):
            return getattr(module, name)(**options)

    def digest() -> str:
        return hashlib.sha256(mix.read_bytes()).hexdigest()

    noise(tmp / "Rauschen é.wav")
    scene.frame_end, scene.render.fps = FRAMES, 24
    for frame, x in ((1, -20), (FRAMES, 20)):
        cube.location.x = x
        cube.keyframe_insert("location", frame=frame)
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp / "Möwe 1.blend"))
    ops("add_sound", directory=str(tmp), files=[{"name": "Rauschen é.wav"}], plays="loop", distance="8")
    mix = tmp / "Möwe 1.wav"

    def rendered(what: str):
        start = time.perf_counter()
        ops("render")
        blocked = time.perf_counter() - start
        while job.current.running:
            yield 0.1
        done = job.current
        tell(what, done.done, f"{done.seconds:.1f} s, Blender stood still for {blocked:.2f} s" if done.done else "; ".join(done.errors))

    yield from rendered("first render")
    mix = next(iter(tmp.glob("*1*.wav")), mix)
    strip, before = place.strip_of(scene), digest()
    tell("the mix is in the sequencer", strip is not None and strip.frame_final_duration == FRAMES)
    sound = strip.sound
    print(f"note: audio device {bpy.context.preferences.system.audio_device}, Blender {bpy.app.version_string}", flush=True)

    ops("animation_play", bpy.ops.screen)
    yield 1.5
    frame = scene.frame_current
    tell("the animation plays", window.screen.is_animation_playing and frame > 1, f"at frame {frame}")
    cube["sfx"][0]["gain_db"] = -6.0
    cube["sfx"][0]["pitch"] = 1.3
    yield from rendered("a render while the mix is played")
    tell("the file of the mix is new", digest() != before)
    tell("the strip has the new file, read from disk", place.strip_of(scene).sound == sound and not sound.use_memory_cache)
    tell("the animation still plays", window.screen.is_animation_playing and scene.frame_current != frame, f"at frame {scene.frame_current}")
    left = [p.name for p in tmp.iterdir() if p.suffix not in (".blend", ".blend1", ".wav", ".soundstage") and p.name != "user"]
    tell("nothing else beside the file", not left, ", ".join(left))

    for after, stage in ((1.5, "while the scene is read"), (None, "while the sound is made")):
        before = digest()
        ops("render")
        running, limit = job.current, time.time() + 60
        while time.time() < limit and running.running and (time.time() - running.started < after if after else running.step == 0):
            yield 0.02
        tell(f"cancelled {stage}: was running", running.running, f"step {running.step}")
        ops("cancel")
        yield 0.6
        tell(f"cancelled {stage}: over", not running.running and running.cancelled, "")
        tell(f"cancelled {stage}: nothing left", *gone(running.folder))
        tell(f"cancelled {stage}: the earlier mix stays", digest() == before and place.strip_of(scene) is not None)
        yield 0.5
    ops("animation_cancel", bpy.ops.screen)

    bpy.ops.wm.save_as_mainfile(filepath=str(tmp / "Möwe 2.blend"))
    ops("render")
    running = job.current
    yield 1.5
    bpy.ops.wm.open_mainfile(filepath=str(tmp / "Möwe 1.blend"))
    yield 0.5
    tell("another file opened: the render is over", job.current is None and running.process.poll() is not None)
    tell("another file opened: nothing left", *gone(running.folder))

    window = bpy.context.window_manager.windows[0]
    ops("render")
    print(f"last render: {job.current.folder}", flush=True)
    yield 1.5
    tell("a render runs when Blender quits", job.current.running)
    bpy.ops.wm.quit_blender()


def run(steps) -> None:
    """Take the next step each time the seconds that the last one yielded are over."""
    import bpy

    def step():
        try:
            return next(steps)
        except StopIteration:
            return None
        except Exception:
            traceback.print_exc()
            print("FAILED: the check itself", flush=True)
            os._exit(1)

    bpy.context.preferences.view.show_splash = False
    bpy.context.preferences.view.use_save_prompt = False
    bpy.app.timers.register(step, first_interval=2, persistent=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "bpy" in sys.modules:
        run(work(Path(sys.argv[sys.argv.index("--") + 1])))
    else:
        main()
