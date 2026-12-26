"""Load, validate and represent a scene file (scene.json + scene.npz).

- Check ``format`` and ``version``; refuse unknown versions (ADR 0004). Version 1 files (without
  the listener's frame edges) still load. Check the arrays' shapes,
  so a hand-made scene file fails with a message instead of deep inside a render.
- Apply overrides of the scene settings and changes of single sounds (``soundstage.changes``) and
  validate them with ``blender.schema``.
- ``Scene`` and ``Source`` dataclasses with time-base helpers (frame -> seconds -> samples with
  ``fps / fps_base``, exact for 29.97).
- ``build_manifest`` and ``write_scene`` for tests and hand-made scenes without Blender.

Spec: docs/spec/scene-format.md.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from soundstage import changes
from soundstage.blender import schema

FORMAT = "soundstage.scene"
VERSION = 2
READABLE_VERSIONS = (1, 2)


class SceneError(Exception):
    """Invalid or unsupported scene file."""


@dataclass
class Source:
    id: str
    track: int | None
    params: dict  # resolved tag parameters (docs/spec/tagging.md)
    automation: int | None = None  # column in Scene.src_gain and Scene.src_pitch
    object: str | None = None  # the Blender object it sits on
    contacts: dict | None = None  # speeds and touched objects, if the bake found its frames at contacts

    @property
    def spatial(self) -> bool:
        return bool(self.params["spatial"])

    @property
    def group(self) -> str:
        return self.params["group"]


@dataclass
class Scene:
    path: Path
    manifest: dict
    settings: dict
    sources: list[Source]
    frames: np.ndarray  # (N,) baked frame numbers
    listener_matrix: np.ndarray  # (N, 4, 4)
    listener_index: np.ndarray  # (N,)
    cuts: np.ndarray  # (C,) frames
    src_pos: np.ndarray  # (N, S, 3)
    src_fwd: np.ndarray | None = None  # (N, S, 3) emitter forward vectors (absent: omnidirectional)
    src_cuts: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))  # (K, 2) (track, frame)
    listener_frame: np.ndarray | None = None  # (N, 2) x / -z of the left and right frame edges (NaN: none)
    vis_frames: np.ndarray | None = None  # (M,) frames of the visibility samples
    src_visibility: np.ndarray | None = None  # (M, S, bands) open share of each band
    src_detour: np.ndarray | None = None  # (M, S, 4) m by which the ways around an obstacle are longer (0: none in the way)
    ground_frames: np.ndarray | None = None  # (M,) frames of the ground samples
    src_ground: np.ndarray | None = None  # (M, S, 5) ground under the sound's way: normal, height, resistivity (NaN: none)
    src_gain: np.ndarray | None = None  # (N, G) animated volume, linear, relative to gain_db
    src_pitch: np.ndarray | None = None  # (N, G) animated playback speed, relative to pitch
    changes: list[changes.Change] = field(default_factory=list)  # made to the sounds after the bake
    warnings: list[str] = field(default_factory=list)

    @property
    def names(self) -> list[tuple[str, str, str | None]]:
        """What patterns are matched with: id, group and object of every source."""
        return [(s.id, s.group, s.object) for s in self.sources]

    @property
    def fps(self) -> float:
        t = self.manifest["time"]
        return t["fps"] / t["fps_base"]

    @property
    def frame_start(self) -> int:
        return self.manifest["time"]["frame_start"]

    @property
    def frame_end(self) -> int:
        return self.manifest["time"]["frame_end"]

    @property
    def visibility_bands(self) -> list[float]:
        occ = self.manifest.get("occlusion") or {}
        return occ.get("bands_hz", [250.0, 1000.0, 4000.0])

    @property
    def sample_rate(self) -> int:
        return int(self.settings["sample_rate"])

    def seconds(self, frame) -> np.ndarray | float:
        """Time of a frame relative to the first frame of the shot."""
        return (np.asarray(frame, dtype=np.float64) - self.frame_start) / self.fps

    def sample_of(self, frame: float) -> int:
        """Output sample index of a frame (sample 0 = frame_start)."""
        return int(round((frame - self.frame_start) * self.sample_rate / self.fps))

    def length_samples(self, frame_a: int | None = None, frame_b: int | None = None) -> int:
        """Samples from the start of frame_a to the end of frame_b (default: the whole shot)."""
        a = self.frame_start if frame_a is None else frame_a
        b = self.frame_end if frame_b is None else frame_b
        return self.sample_of(b + 1) - self.sample_of(a)


def check_arrays(arrays: dict[str, np.ndarray], manifest: dict, where: Path) -> None:
    """Shapes and consistency of the scene.npz arrays (docs/spec/scene-format.md#scenenpz)."""
    for key in ("frames", "listener_matrix", "src_pos"):
        if key not in arrays:
            raise SceneError(f"{where}: array {key!r} missing")
    frames = arrays["frames"]
    n = len(frames)
    if frames.ndim != 1 or n < 1 or np.any(np.diff(frames) <= 0):
        raise SceneError(f"{where}: 'frames' must be a non-empty, strictly increasing 1-D array")
    t = manifest.get("time", {})
    if n and not (frames[0] <= t.get("frame_start", frames[0]) and t.get("frame_end", frames[-1]) <= frames[-1]):
        raise SceneError(f"{where}: 'frames' ({frames[0]:g}..{frames[-1]:g}) do not cover the shot "
                         f"{t.get('frame_start')}-{t.get('frame_end')}")
    shapes = {"listener_matrix": (n, 4, 4), "listener_index": (n,), "listener_frame": (n, 2)}
    for key, shape in shapes.items():
        if key in arrays and arrays[key].shape != shape:
            raise SceneError(f"{where}: {key!r} has shape {arrays[key].shape}, expected {shape}")
    pos = arrays["src_pos"]
    if pos.shape[0] != n or (pos.size and (pos.ndim != 3 or pos.shape[2] != 3)):
        raise SceneError(f"{where}: 'src_pos' has shape {pos.shape}, expected ({n}, tracks, 3)")
    if "src_fwd" in arrays and arrays["src_fwd"].shape != pos.shape:
        raise SceneError(f"{where}: 'src_fwd' has shape {arrays['src_fwd'].shape}, expected {pos.shape}")
    if ("vis_frames" in arrays) != ("src_visibility" in arrays):
        raise SceneError(f"{where}: 'vis_frames' and 'src_visibility' go together")
    if "src_visibility" in arrays:
        vis, m = arrays["src_visibility"], len(arrays["vis_frames"])
        bands = len((manifest.get("occlusion") or {}).get("bands_hz", [250.0, 1000.0, 4000.0]))
        tracks = pos.shape[1] if pos.ndim == 3 else 0
        if vis.shape != (m, tracks, bands):
            raise SceneError(f"{where}: 'src_visibility' has shape {vis.shape}, expected ({m}, {tracks}, {bands})")
    if "src_detour" in arrays:
        if "src_visibility" not in arrays:
            raise SceneError(f"{where}: 'src_detour' needs 'src_visibility'")
        detour, expected = arrays["src_detour"], (*arrays["src_visibility"].shape[:2], 4)
        if detour.shape != expected:
            raise SceneError(f"{where}: 'src_detour' has shape {detour.shape}, expected {expected}")
        if not (detour >= 0.0).all():
            raise SceneError(f"{where}: 'src_detour' must be 0 or more everywhere")
    if ("ground_frames" in arrays) != ("src_ground" in arrays):
        raise SceneError(f"{where}: 'ground_frames' and 'src_ground' go together")
    if "src_ground" in arrays:
        ground, m, tracks = arrays["src_ground"], len(arrays["ground_frames"]), pos.shape[1] if pos.ndim == 3 else 0
        if ground.shape != (m, tracks, 5):
            raise SceneError(f"{where}: 'src_ground' has shape {ground.shape}, expected ({m}, {tracks}, 5)")
        there = ground[~np.isnan(ground).any(axis=2)]
        if not (np.isfinite(there).all() and (there[:, 4] > 0.0).all()
                and np.allclose(np.linalg.norm(there[:, :3], axis=1), 1.0, atol=1e-3)):
            raise SceneError(f"{where}: 'src_ground' needs a unit normal, a height and a flow resistivity above 0 "
                             "in every row, or NaN where there is no ground")
    if ("src_gain" in arrays) != ("src_pitch" in arrays):
        raise SceneError(f"{where}: 'src_gain' and 'src_pitch' go together")
    if "src_gain" in arrays:
        gain, pitch = arrays["src_gain"], arrays["src_pitch"]
        if gain.ndim != 2 or gain.shape[0] != n or pitch.shape != gain.shape:
            raise SceneError(f"{where}: 'src_gain' and 'src_pitch' have shapes {gain.shape} and {pitch.shape}, "
                             f"expected ({n}, animated sources) for both")
        if not (np.isfinite(gain).all() and np.isfinite(pitch).all() and (gain >= 0.0).all() and (pitch > 0.0).all()):
            raise SceneError(f"{where}: 'src_gain' must be 0 or more and 'src_pitch' more than 0 everywhere")


def changed(raw: dict, params: dict, sounds: list[changes.Change]) -> dict:
    """The parameters ``params`` of the source ``raw`` with the changes ``sounds``. SceneError for values
    that are invalid or that only a bake can give effect to."""
    where = f"source {params['id']}"
    new = changes.apply(params, sounds, params["id"], params["group"], raw.get("object"))
    if new == params:
        return params
    if errors := schema.validate_source(new):
        raise SceneError(f"{where}: " + "; ".join(errors))
    baked = [key for key in schema.BAKED_KEYS if new[key] != params[key]]
    baked += ["mode"] if new["mode"] == "contact" else []
    baked += ["spatial"] if new["spatial"] and raw.get("track") is None else []
    baked += ["occlusion"] if new["occlusion"] and not params["occlusion"] else []
    if baked:
        raise SceneError(f"{where}: {', '.join(baked)} cannot change after the bake: give it to 'soundstage bake' or "
                         "'soundstage make' instead")
    return schema.resolve_source(new)


def load_scene(path: str | Path, overrides: dict | None = None, sounds: list[changes.Change] = ()) -> Scene:
    """The scene file at ``path`` with ``overrides`` of its settings and changes of its sounds."""
    path = Path(path)
    if path.suffix.lower() == ".blend":
        raise SceneError(f"{path} is a Blender file, not a baked scene: 'soundstage make {path.name}' goes from it to "
                         f"the sound in one step, 'soundstage bake {path.name} --out <folder>' writes the scene file")
    if path.is_dir():
        path = path / "scene.json"  # the folder a bake wrote
    if not path.exists():
        raise SceneError(f"{path} not found")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise SceneError(f"cannot read {path}: {e.strerror}") from None
    except ValueError as e:  # not JSON, or not even text
        raise SceneError(f"{path} is not a scene file (the scene.json that 'soundstage bake' writes): {e}") from None
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise SceneError(f"{path} is not a scene file (the scene.json that 'soundstage bake' writes)")
    if manifest.get("version") not in READABLE_VERSIONS:
        raise SceneError(f"{path}: unsupported version {manifest.get('version')} "
                         f"(supported: {', '.join(map(str, READABLE_VERSIONS))})")

    settings = {**manifest.get("settings", {}), **(overrides or {})}
    errors = schema.validate_settings(settings)
    if errors:
        raise SceneError("settings: " + "; ".join(errors))
    settings = schema.resolve_settings(settings)
    settings["speed_of_sound"] = schema.speed_of_sound(settings)

    sources = []
    for raw in manifest["sources"]:
        params = {k: v for k, v in raw.items() if k in schema.SOURCE_KEYS}
        errors = schema.validate_source(params)
        if errors:
            raise SceneError(f"source {raw.get('id')}: " + "; ".join(errors))
        params = changed(raw, schema.resolve_source(params, default_id=raw.get("id")), sounds)
        sources.append(Source(params["id"], raw.get("track"), params, raw.get("automation"), raw.get("object"),
                              raw.get("contacts")))

    arrays_path = path.parent / manifest.get("arrays", "scene.npz")
    try:
        with np.load(arrays_path) as a:
            arrays = {k: a[k] for k in a.files}
    except (OSError, ValueError) as e:
        raise SceneError(f"cannot read {arrays_path}: {e}") from None
    check_arrays(arrays, manifest, arrays_path)
    if "src_ground" in arrays:
        straight = [s.track for s in sources if s.spatial and not s.params["ground_reflection"]]
        arrays["src_ground"][:, straight] = np.nan

    n_tracks = arrays["src_pos"].shape[1] if arrays["src_pos"].ndim == 3 else 0
    animated = arrays["src_gain"].shape[1] if "src_gain" in arrays else 0
    for s in sources:
        if s.spatial and (s.track is None or not 0 <= s.track < n_tracks):
            raise SceneError(f"source {s.id}: track {s.track} not in scene.npz")
        if s.automation is not None and not 0 <= s.automation < animated:
            raise SceneError(f"source {s.id}: automation {s.automation} not in scene.npz")
    scene = Scene(
        path=path,
        manifest=manifest,
        settings=settings,
        sources=sources,
        frames=arrays["frames"].astype(np.float64),
        listener_matrix=arrays["listener_matrix"].astype(np.float64),
        listener_index=arrays.get("listener_index", np.zeros(len(arrays["frames"]), np.int16)),
        listener_frame=arrays["listener_frame"].astype(np.float64) if "listener_frame" in arrays else None,
        cuts=arrays.get("cuts", np.zeros(0)),
        src_pos=arrays["src_pos"].astype(np.float64).reshape(len(arrays["frames"]), n_tracks, 3),
        src_fwd=(arrays["src_fwd"].astype(np.float64).reshape(len(arrays["frames"]), n_tracks, 3)
                 if "src_fwd" in arrays else None),
        src_cuts=arrays.get("src_cuts", np.zeros((0, 2))).reshape(-1, 2),
        vis_frames=arrays["vis_frames"].astype(np.float64) if "vis_frames" in arrays else None,
        src_visibility=arrays["src_visibility"].astype(np.float64) if "src_visibility" in arrays else None,
        src_detour=arrays["src_detour"].astype(np.float64) if "src_detour" in arrays else None,
        ground_frames=arrays["ground_frames"].astype(np.float64) if "ground_frames" in arrays else None,
        src_ground=arrays["src_ground"].astype(np.float64) if "src_ground" in arrays else None,
        src_gain=arrays["src_gain"].astype(np.float64) if animated else None,
        src_pitch=arrays["src_pitch"].astype(np.float64) if animated else None,
        changes=list(sounds),
        warnings=list(manifest.get("warnings", [])),
    )
    scene.warnings += filter(None, (changes.unknown(str(c), c.sounds, scene.names) for c in sounds))
    return scene


def build_manifest(
    *,
    sources: list[dict],
    frame_start: int = 1,
    frame_end: int = 100,
    fps: float = 30,
    fps_base: float = 1.0,
    substeps: int = 1,
    settings: dict | None = None,
) -> dict:
    """A complete manifest from partial source entries; spatial sources get tracks in order. An entry may
    name its column in ``src_gain`` and ``src_pitch`` as ``automation``, and its ``object``."""
    resolved, track = [], 0
    for i, given in enumerate(sources):
        more = {k: given[k] for k in ("automation", "object") if k in given}
        entry = {k: v for k, v in given.items() if k not in more}
        errors = schema.validate_source(entry)
        if errors:
            raise SceneError(f"source {i}: " + "; ".join(errors))
        r = schema.resolve_source(entry, default_id=f"source:{i}")
        r["track"] = track if r["spatial"] else None
        track += 1 if r["spatial"] else 0
        resolved.append({**r, **more})
    return {
        "format": FORMAT,
        "version": VERSION,
        "generator": {"tool": "soundstage.engine.scene.build_manifest"},
        "time": {
            "fps": fps,
            "fps_base": fps_base,
            "frame_start": frame_start,
            "frame_end": frame_end,
            "substeps": substeps,
            "pad_frames_before": 0,
            "pad_frames_after": 0,
        },
        "units": {"scale_length": 1.0},
        "settings": schema.resolve_settings(settings or {}),
        "listener": {"objects": ["listener"]},
        "sources": resolved,
        "arrays": "scene.npz",
        "warnings": [],
    }


def write_scene(directory: str | Path, manifest: dict, arrays: dict[str, np.ndarray]) -> Path:
    """Write scene.json and scene.npz; return the path of scene.json."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(directory / manifest.get("arrays", "scene.npz"), **arrays)
    out = directory / "scene.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return out
