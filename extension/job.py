"""One render of the scene's sound in the background: ``soundstage make`` as a program of its own, on a copy
of the file as it stands in Blender.

The panel reads the state of ``current``; a timer keeps it up to date while Blender goes on working. The
program is Blender's Python with the packages that Blender installed for the extension.
"""

import importlib.util
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import bpy

from soundstage import console
from soundstage.produce import work_folder

EVERY_S = 0.2
KINDS = {"warning: ": "warnings", "hint: ": "hints", "error: ": "errors", console.PROGRESS_MARK: "progress"}
STEPS = ("Following the motion", "Making the sound")


def python() -> str | None:
    """Blender's Python as a program."""
    folder = Path(sys.prefix) / "bin"
    names = ("python.exe",) if sys.platform == "win32" else \
        (f"python{sys.version_info[0]}.{sys.version_info[1]}", "python3", "python")
    return next((str(folder / name) for name in names if (folder / name).is_file()), None)


def cache_folder() -> Path:
    """Where the engine keeps its compiled code, so that only the first render waits for it."""
    return Path(bpy.utils.extension_path_user(__package__, path="compiled", create=True))


def prepared() -> bool:
    return any(cache_folder().rglob("*.nbi"))


def environment() -> dict:
    """The environment for the program: the packages of Blender's extensions, and nothing of the user's
    own Python."""
    packages = {str(Path(importlib.util.find_spec(name).origin).parents[1]) for name in ("soundstage", "numba")}
    own = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "NUMBA_", "SOUNDSTAGE_"))}
    return {**own, "PYTHONPATH": os.pathsep.join(sorted(packages)), "PYTHONSAFEPATH": "1", "PYTHONNOUSERSITE": "1",
            "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "NUMBA_CACHE_DIR": str(cache_folder()),
            console.PROGRESS_VARIABLE: "1"}


class Job:
    """A running or finished render."""

    def __init__(self, scene, output: Path, options: list[str], place: bool):
        self.scene_uid, self.output, self.place = scene.session_uid, output, place
        self.folder = Path(tempfile.mkdtemp(prefix="soundstage-", dir=bpy.app.tempdir))
        self.warnings, self.hints, self.errors, self.log = [], [], [], []
        self.step, self.share, self.detail = 0, 0.0, "starting Blender in the background"
        self.first_time = not prepared()
        self.started, self.seconds = time.time(), None
        self.cancelled, self.report = False, None
        original = bpy.data.filepath
        copy = self.folder / Path(original).name
        bpy.ops.wm.save_as_mainfile(filepath=str(copy), copy=True)
        command = [python(), "-m", "soundstage", "make", str(copy), "--copy-of", original, "-o", str(output),
                   "--scene", scene.name, "--blender", bpy.app.binary_path, *options]
        group = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
        self.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, encoding="utf-8", errors="replace", env=environment(),
                                        cwd=self.folder, **group)
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self.process.stdout:
            self.lines.put(line.rstrip("\n"))
        self.lines.put(None)

    @property
    def running(self) -> bool:
        return self.seconds is None

    @property
    def done(self) -> bool:
        """Finished with a mix."""
        return not self.running and self.report is not None

    @property
    def stereo(self) -> bool:
        """Whether that is something for Blender to play."""
        return self.done and self.report["channels"] == "stereo"

    def scene(self):
        """The scene of the render, None if it was deleted meanwhile."""
        return next((s for s in bpy.data.scenes if s.session_uid == self.scene_uid), None)

    def listen(self, wait: bool = False) -> bool:
        """Take in what the program has said since the last call (``wait``: until it says something).
        Returns whether it has ended."""
        while True:
            try:
                line = self.lines.get(block=wait)
            except queue.Empty:
                return False
            if line is None:
                self._end()
                return True
            wait = False
            self._take(line)

    def join(self) -> None:
        """Stay until the program has ended."""
        while not self.listen(wait=True):
            pass

    def _take(self, line: str) -> None:
        for mark, kind in KINDS.items():
            if line.startswith(mark):
                text = line[len(mark):]
                if kind == "progress":
                    self._progress(text)
                else:
                    getattr(self, kind).append(text)
                    self.log.append(line)
                return
        self.log.append(line)
        if line.startswith("following "):
            self.detail = ""

    def _progress(self, text: str) -> None:
        percent = re.search(r"(\d+) %", text)
        self.step = 1 if text.startswith("rendering") else 0
        self.share = int(percent[1]) / 100 if percent else 0.0
        left = re.search(r"about (\d+) s to go", text)
        self.detail = f"{left[1]} s left" if left else ""

    def _end(self) -> None:
        code = self.process.wait()
        self.seconds = time.time() - self.started
        shutil.rmtree(self.folder, ignore_errors=True)
        if self.cancelled:
            return
        if code == 0:
            self.report = json.loads((work_folder(self.output) / "report.json").read_text(encoding="utf-8"))
        elif not self.errors:
            self.errors.append(next((x for x in reversed(self.log) if x.strip()), f"the engine stopped with code {code}"))

    def cancel(self) -> None:
        """Stop the program and the Blender that it may be running."""
        self.cancelled = True
        if self.process.poll() is not None:
            return
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], capture_output=True, check=False,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.killpg(self.process.pid, signal.SIGKILL)


current: Job | None = None
_finished = None


def start(scene, output: Path, options: list[str], place: bool, finished) -> Job:
    """Start a render. ``finished(job)`` is called in Blender's main thread when it has ended."""
    global current, _finished
    current, _finished = Job(scene, output, options, place), finished
    if not bpy.app.background:
        bpy.app.timers.register(_tick, first_interval=EVERY_S, persistent=True)
    return current


def _tick() -> float | None:
    if current is None:
        return None
    ended = current.listen()
    if ended:
        _finished(current)
    redraw()
    return None if ended else EVERY_S


def wait() -> None:
    """Stay until the render has ended (Blender without a window has no timers)."""
    current.join()
    _finished(current)


def redraw() -> None:
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in ("VIEW_3D", "SEQUENCE_EDITOR"):
                area.tag_redraw()


@bpy.app.handlers.persistent
def _leave_file(*_args) -> None:
    """Another file is opened: the render belongs to the one that is left."""
    stop()


def stop() -> None:
    global current
    if current is not None and current.running:
        current.cancel()
        current.join()
    current = None


def register() -> None:
    bpy.app.handlers.load_pre.append(_leave_file)


def unregister() -> None:
    bpy.app.handlers.load_pre.remove(_leave_file)
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    stop()
