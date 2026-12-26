"""Culling in the bake (FR-68): visibility rays only for sources that may be heard.

At every visibility sample, ``Culler.keep`` estimates each spatial source's power at the listener:
gain (animated or not), distance law and level change by motion at the place where the sound heard now
was emitted (for the occluding sources; the others from where they are, as if at rest),
the sample's level (its highest 10 ms mean square for the candidates, its mean square for the group
totals), one-shots only while they sound. The rule of ``soundstage.levels.skip_mask`` then skips,
per group, the quietest occluding sources ``BOUND_MARGIN_DB`` below ``cull_db``. ``fill`` gives the
skipped samples the visibility interpolated from the source's computed samples, so the scene file
keeps its format; whatever is filled in belongs to sources that contribute far below the budget.
Sources about as fast as sound or faster are never skipped: they are heard from several places at once.

Level of detail (FR-56): with ``detail_voices`` set, the sources that rank beyond ``DETAIL_MARGIN``
times ``detail_voices`` in their group (by the mean-square estimate, as the render's tiers) get the
direct path only: the far field uses one broadband visibility per source.

Sample levels come from ``samples.level``. Runs inside Blender (Blender's numpy only).
Spec: docs/spec/signal-model.md#culling.
"""

from __future__ import annotations

import numpy as np

from soundstage.blender import samples, schema
from soundstage.blender.animated import Animated
from soundstage.blender.util import detail
from soundstage.levels import BOUND_MARGIN_DB, NEAR_SONIC, distance_gain, motion_gains, motion_strength, skip_mask
from soundstage.takes import takes

ACTIVE_SLACK_S = 0.5
"""One-shots count as sounding this long before and after their sample (visibility smoothing)."""
DETAIL_MARGIN = 2.0
"""Sources ranked within this many times ``detail_voices`` at a visibility sample get every path:
the render's hysteresis (1.5) and its ranking per 4 s chunk instead of per sample."""


class Culler:
    """Per visibility sample: which occluding sources get their visibility computed, and which of
    them from the direct path only."""

    def __init__(self, spatial: list[dict], occluding: list[int], settings: dict, fps: float, changes: Animated):
        self.occluding = np.asarray(occluding, dtype=np.int64)
        self.cull_db = settings["cull_db"]
        self.budget = None if self.cull_db is None else self.cull_db - BOUND_MARGIN_DB
        self.detail = settings.get("detail_voices")
        self.c = schema.speed_of_sound(settings)
        self.spatial, self.changes = spatial, changes
        self.groups = [s["group"] for s in spatial]
        self.windows = [_windows(s, fps) for s in spatial]
        self.motion = np.array([motion_strength(settings, spatial[j]) for j in occluding])
        self.cullable = np.zeros(len(spatial), dtype=bool)
        self.cullable[self.occluding] = True
        labels = np.asarray([str(g) for g in self.groups], dtype=object)
        self.members = [np.nonzero(labels == g)[0] for g in dict.fromkeys(labels)]
        self.samples = 0
        self.skipped = 0
        self.direct = 0

    def keep(self, t: float, listener_m: np.ndarray, emitted_m: np.ndarray, velocity: np.ndarray,
             positions_m: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Indices into the occluding sources to compute at time ``t`` (s), and per index whether
        the direct path is enough: ``emitted_m`` are their retarded positions (metres), ``velocity``
        their velocities there (m/s), ``positions_m`` every spatial source's position now."""
        d = np.linalg.norm(positions_m - listener_m, axis=1)
        d[self.occluding] = np.linalg.norm(emitted_m - listener_m, axis=1)
        dg2 = np.array([distance_gain(dj, s["distance_model"], s["ref_distance"], s["max_distance"], s["rolloff"])
                        for dj, s in zip(d, self.spatial)], dtype=np.float64) ** 2
        toward = np.einsum("ni,ni->n", listener_m - emitted_m, velocity) / np.maximum(d[self.occluding] * self.c, 1e-12)
        dg2[self.occluding] *= motion_gains(toward, np.zeros(len(toward)), self.motion)[0] ** 2
        te = t - d / self.c
        emitted = np.zeros((len(te), 2))
        for source, level, tj, plays in zip(self.spatial, emitted, te, self.windows):
            for first, last, *power in plays:
                if first - ACTIVE_SLACK_S <= tj and self._plays_on(source, first, last, tj - ACTIVE_SLACK_S):
                    level += power
            if "automation" in source:
                level *= self.changes.gain_at(source["automation"], tj) ** 2
        power = emitted[:, 0] * dg2
        fast = np.zeros(len(power), dtype=bool)
        fast[self.occluding] = np.linalg.norm(velocity, axis=1) >= NEAR_SONIC * self.c
        skip = np.zeros(len(power), dtype=bool)
        if self.budget is not None:
            skip = skip_mask(emitted[:, 1] * dg2, self.groups, self.budget, cullable=self.cullable & ~fast,
                             totals=power)
        far = np.zeros(len(power), dtype=bool)
        if self.detail is not None:
            limit = DETAIL_MARGIN * self.detail
            for idx in self.members:
                if len(idx) > limit:
                    rank = np.empty(len(idx), dtype=np.int64)
                    rank[np.argsort(-power[idx], kind="stable")] = np.arange(len(idx))
                    far[idx] = rank >= limit
        keep = np.nonzero(~skip[self.occluding])[0]
        direct = (far & ~fast)[self.occluding][keep]
        self.samples += len(self.occluding)
        self.skipped += len(self.occluding) - len(keep)
        self.direct += int(direct.sum())
        return keep, direct

    def _plays_on(self, source: dict, first: float, last: float, t: float) -> bool:
        """Whether the take of ``source`` that started at ``first`` has not come to its end at ``t``."""
        if "automation" in source and source["mode"] == "once":  # the pitch makes it shorter or longer
            return self.changes.played(source["automation"], first, t) <= last - first
        return t <= last

    def report(self) -> tuple[float | None, float | None]:
        """Shares of the source samples that culling skipped and that got the direct path only
        (None when off)."""
        n = max(self.samples, 1)
        culled = None if self.budget is None else self.skipped / n
        direct = None if self.detail is None else self.direct / n
        if culled is not None:
            detail(f"culling: visibility skipped for {100 * culled:.0f} % of source samples "
                f"({self.cull_db:g} dB budget, {BOUND_MARGIN_DB:g} dB margin)")
        if direct is not None:
            detail(f"level of detail: direct path only for {100 * direct:.0f} % of source samples "
                f"(beyond {DETAIL_MARGIN:g} x detail_voices {self.detail} per group)")
        return culled, direct


def _windows(source: dict, fps: float) -> list[tuple[float, float, float, float]]:
    """From when to when (s) each take of a source sounds, a one-shot at a steady pitch, and its mean square:
    mean, and highest in 10 ms."""
    out = []
    for take in takes(source):
        mean, peak, length = samples.level(take.sample)
        g2 = 10.0 ** (source["gain_db"] / 10.0) * take.gain ** 2
        first = -np.inf if take.frame is None else take.frame / fps
        if source["mode"] == "once":
            last = first + length / take.pitch
        else:
            last = np.inf if source["end_frame"] is None else source["end_frame"] / fps + source["fade_out"]
        out.append((first, last, mean * g2, peak * g2))
    return out


def fill(vis: np.ndarray) -> np.ndarray:
    """Visibility (M, S, bands) with skipped samples (NaN) interpolated from each source's computed
    samples; a source never computed is open (1)."""
    out = vis.copy()
    idx = np.arange(len(vis))
    for j in range(vis.shape[1]):
        done = ~np.isnan(vis[:, j, 0])
        if done.all():
            continue
        for b in range(vis.shape[2]):
            out[:, j, b] = np.interp(idx, idx[done], vis[done, j, b]) if done.any() else 1.0
    return out
