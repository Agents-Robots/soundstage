"""The visibility of every spatial source over a bake: which part of its sound passes the occluders.

``Visibility`` ties the rays (occlusion.py) and their culling (cull.py) to the samples of a shot: at
``occlusion_rate`` it moves the occluders, finds where the sound heard now was emitted, computes the
sources that may be heard, the ways around what hides them (detours.py), and counts which objects block
them. The rest are filled in at the end.
"""

from __future__ import annotations

import time
from collections import Counter

import numpy as np

from soundstage.blender import cull, detours, heard, occlusion, schema
from soundstage.blender.animated import Animated
from soundstage.blender.tracks import Shot
from soundstage.blender.util import detail

FAR_SEARCH_S = 0.8
"""How often the ways around an obstacle are looked for again for a source the far field renders. They cost
ten times what its visibility does, and it is one of many."""
NAMED_BLOCKERS = 3
"""Objects named per source in the scene file, those that block the most paths."""


class Visibility:
    """Visibility of the sources ``spatial`` over the samples of ``shot``; ``None`` from ``of`` if no
    source asks for it."""

    @classmethod
    def of(cls, scene, shot: Shot, spatial: list[dict], settings: dict, changes: Animated) -> Visibility | None:
        wanted = [j for j, s in enumerate(spatial) if s["occlusion"]]
        return cls(scene, shot, spatial, wanted, settings, changes) if wanted and settings["occlusion_rate"] > 0 else None

    def __init__(self, scene, shot: Shot, spatial: list[dict], wanted: list[int], settings: dict, changes: Animated):
        self.shot, self.spatial, self.wanted = shot, spatial, wanted
        self.radii = [spatial[j]["occlusion_radius"] for j in wanted]
        self.speed_of_sound = schema.speed_of_sound(settings)
        self.every = max(1, round(shot.fps * shot.substeps / settings["occlusion_rate"]))
        self.far_every = max(1, round(FAR_SEARCH_S * shot.fps * shot.substeps / self.every))
        self.first = shot.sample_of(shot.start)  # one of the computed samples falls on the first frame of the shot
        self.hiding = np.zeros((1, len(wanted)), dtype=int)  # per sample: which time in hiding it is, 0 if in sight
        self.fast, self.last = np.zeros(len(wanted), dtype=bool), 0  # faster than sound up to the last sample
        self.cuts = self.times = self.searches = 0
        self.frames: list[float] = []
        self.values: list[np.ndarray] = []  # per computed sample (sources, bands), NaN where culled
        self.ways: list[np.ndarray] = []  # the same for the detours (sources, ways), 0 where the line of sight is open
        self.blockers = [Counter() for _ in spatial]  # per source: blocked paths by object, over the shot
        self.seconds = self.update_seconds = self.ways_seconds = 0.0
        t0 = time.perf_counter()
        self.occluders = occlusion.Occluders(scene, [float(shot.first), (shot.first + shot.last) / 2, float(shot.last)],
                                             settings["occluder_min_size"], shot.scale, settings["listener"])
        found = self.occluders.counts
        detail(f"occluders: {found['static']} static, {found['moving']} moving boxes, "
               f"{found['carried']} travelling with the listener ({time.perf_counter() - t0:.1f} s; "
               f"{self.occluders.walked} moving boxes looked up per sample in the instances); "
               f"visibility every {self.every} samples")
        self.culler, self.problem = None, None
        if settings["cull_db"] is not None or settings["detail_voices"] is not None:
            try:
                self.culler = cull.Culler(spatial, wanted, settings, shot.fps, changes)
            except Exception as e:  # a sample aud cannot decode: compute every source's visibility
                self.problem = f"culling off in the bake: sample levels not readable ({e})"

    def look_ahead(self, depsgraph) -> None:
        """Note where the occluders are, first one frame after the first one of the shot, then two."""
        self.occluders.look_ahead(depsgraph)

    def sample(self, k: int, depsgraph, listener: np.ndarray, src_pos: np.ndarray, cuts: int = 0) -> None:
        """Compute sample ``k`` if its turn has come: ``depsgraph`` stands at it, the listener is at
        ``listener`` (scene units), the sources were at ``src_pos`` (metres) at the samples up to ``k``,
        among which there were ``cuts`` cuts."""
        t0 = time.perf_counter()
        if k <= self.first and k % self.shot.substeps == 0:
            self.occluders.approach(depsgraph, self.shot, k)
        if (k - self.first) % self.every:
            return
        scale, c, now = self.shot.scale, self.speed_of_sound, self.shot.frames[k] / self.shot.fps
        # the path of the sound heard now: from where the source emitted it to the listener and occluders now
        self.occluders.update(depsgraph, now, listener, c / scale)
        self.update_seconds += time.perf_counter() - t0
        times, places = self.shot.frames[:k + 1] / self.shot.fps, src_pos[:, self.wanted]
        self.fast |= heard.overtaking(times[self.last:], places[self.last:], c)
        self.last = k
        emitted, velocity = heard.retarded_positions(times, places, listener * scale, c, self.fast)
        v = np.ones((len(self.spatial), len(occlusion.BANDS_HZ)), dtype=np.float32)
        hidden = np.zeros(len(self.wanted), dtype=bool)
        todo, direct = np.arange(len(self.wanted)), np.zeros(len(self.wanted), dtype=bool)
        if self.culler is not None:
            todo, direct = self.culler.keep(now, listener * scale, emitted, velocity, src_pos[k])
            v[np.setdiff1d(self.wanted, np.asarray(self.wanted)[todo])] = np.nan  # filled in by finish
        for few, part in ((False, todo[~direct]), (True, todo[direct])):
            sel = [self.wanted[i] for i in part]
            counts = [Counter() for _ in sel]
            if not sel:
                continue
            if few:  # far-field sources: one broadband visibility
                v[sel] = occlusion.direct_visibility(self.occluders, listener, emitted[part] / scale, counts)
                hidden[part] = v[sel, 0] == 0.0
            else:
                v[sel], hidden[part] = occlusion.visibility(self.occluders, listener, emitted[part] / scale,
                                                            [self.radii[i] for i in part], scale, c, counts)
            for j, blocked in zip(sel, counts):
                self.blockers[j].update(blocked)
        t1 = time.perf_counter()
        ways = np.where(np.isnan(v[:, :1]), np.nan, np.zeros((1, len(detours.WAYS))))
        ways[np.asarray(self.wanted)[hidden]] = self._ways(listener, emitted / scale, hidden, todo[direct], cuts)
        self.ways_seconds += time.perf_counter() - t1
        self.frames.append(float(self.shot.frames[k]))
        self.values.append(v)
        self.ways.append(ways)
        self.seconds += time.perf_counter() - t0

    def _ways(self, listener: np.ndarray, emitted: np.ndarray, hidden: np.ndarray, far: np.ndarray, cuts: int) -> np.ndarray:
        """The ways around what hides the sources ``hidden``. For those in ``far`` they are looked for when they
        go into hiding, after a cut and when their turn comes, a few at every sample; NaN in between."""
        before = self.hiding[-1] * (cuts == self.cuts)
        begins = hidden & (before == 0)
        times = np.where(hidden, before, 0)
        times[begins] = self.times + 1
        self.hiding, self.cuts, self.times = np.vstack([self.hiding, times]), cuts, self.times + int(begins.any())
        waits = np.zeros(len(hidden), dtype=bool)
        waits[far] = (len(self.values) + far) % self.far_every != 0
        due = begins | (hidden & ~waits)
        found = np.full((len(hidden), len(detours.WAYS)), np.nan)
        found[due] = detours.detours(self.occluders, listener, emitted[due], self.shot.scale)
        self.searches += int(due.sum())
        return found[hidden]

    def finish(self) -> tuple[dict[str, np.ndarray], dict]:
        """The arrays of the scene file and the entry ``occlusion`` of its manifest."""
        n = len(self.values)
        detail(f"visibility: {n} samples x {len(self.wanted)} sources in {self.seconds:.1f} s "
               f"({self.seconds / n * 1000:.0f} ms per sample, {self.update_seconds / n * 1000:.0f} ms of it "
               f"moving the occluders, {self.ways_seconds / n * 1000:.0f} ms looking for ways around them "
               f"for {self.searches / n:.1f} sources)")
        values, ways = np.array(self.values, dtype=np.float32), np.array(self.ways, dtype=np.float32)
        ways[:, self.wanted] = detours.fill_nearest(ways[:, self.wanted], self.hiding[1:])
        culled, direct = None, None
        if self.culler is not None:
            culled, direct = (None if x is None else round(x, 4) for x in self.culler.report())
            values, ways = cull.fill(values), detours.fill_nearest(ways)
        paths = n * occlusion.PATHS
        blockers = {s["id"]: [[name, round(count / paths, 3)] for name, count in blocked.most_common(NAMED_BLOCKERS)]
                    for s, blocked in zip(self.spatial, self.blockers) if blocked}
        return {"vis_frames": np.array(self.frames), "src_visibility": values, "src_detour": ways}, {
            "bands_hz": list(occlusion.BANDS_HZ), "samples": n, "occluders": self.occluders.counts,
            "geometry": "boxes", "culled_share": culled, "direct_share": direct, "blockers": blockers}
