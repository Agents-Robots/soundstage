"""Level laws and the culling rule, shared by the bake (inside Blender) and the engine.

- ``distance_gain``: the distance models (as in OpenAL and Blender).
- ``motion_gains``: how a source's own motion changes its level (louder ahead of it, quieter behind).
- ``skip_mask``: the culling rule. Per group and chunk, the quietest entries are skipped while
  their summed energy stays within ``10^(budget_db / 10)`` of the group's total, so the error of
  everything skipped stays within the budget however many quiet sources add up (a per-source
  threshold does not bound it). Entries that may not be skipped (beds) count towards the total.

numpy only (no bpy, no scipy), so both halves can import it (NFR-7).
Spec: docs/spec/signal-model.md#distance-gain, #level-of-moving-sources, #culling; models:
research/models/source-motion.md, culling.md.
"""

from __future__ import annotations

import numpy as np

DISTANCE_MODELS = ("inverse_clamped", "linear_clamped", "exponential_clamped", "none")

BOUND_MARGIN_DB = 20.0
"""Upper-bound estimates (the render before setup, the bake) skip only this far below the budget."""

MOTION_MACH_MAX = 0.75
"""Motion counts up to this Mach number, where the playback rate reaches its limit of 4 (+24 dB); towards the
listener it counts again from as far beyond Mach 1."""
SUPERSONIC_MARGIN = 0.5
"""Of a source at Mach 1.25 and faster, motion towards the listener counts only this far from Mach 1 (+12 dB)."""
NEAR_SONIC = 0.8
"""From this Mach number on a source may be heard far louder than its place suggests, or later: culling keeps it."""


def distance_gain(d: np.ndarray, model: str, ref: float, max_distance: float | None, rolloff: float) -> np.ndarray:
    """Linear gain for distances ``d`` (metres); 1 at and inside the reference distance."""
    d = np.asarray(d, dtype=np.float64)
    hi = np.inf if max_distance is None else max_distance
    dc = np.clip(d, ref, hi)
    if model == "inverse_clamped":
        return ref / (ref + rolloff * (dc - ref))
    if model == "linear_clamped":
        return np.maximum(0.0, 1.0 - rolloff * (dc - ref) / (hi - ref)) if hi > ref else np.ones_like(dc)
    if model == "exponential_clamped":
        return (dc / ref) ** (-rolloff)
    if model == "none":
        return np.ones_like(dc)
    raise ValueError(f"unknown distance model {model!r}")


def motion_gains(toward: np.ndarray, speed: np.ndarray, strength: float) -> tuple[np.ndarray, np.ndarray]:
    """Linear gains of the direct sound and of the reverb send of a source that moves through the air.

    ``toward``: the Mach number of its motion towards the listener (negative: away), ``speed``: of its
    motion in any direction, both when the sound was emitted; ``strength``: share of the physical level
    change in decibels. The direct sound of a moving source has the pressure of one at rest times
    ``1 / (1 - toward)^2``; the room gets its power, the mean over all directions: ``1 / (1 - speed^2)``.
    Faster than sound towards the listener it is ``1 / (toward - 1)^2``: 0 dB at Mach 2, quieter above.
    Near Mach 1 towards the listener the limit is +24 dB, +12 dB for a source that is itself faster than sound.
    """
    margin = np.clip(np.asarray(speed) - MOTION_MACH_MAX, 1.0 - MOTION_MACH_MAX, SUPERSONIC_MARGIN)
    direct = np.maximum(np.abs(1.0 - np.asarray(toward)), margin) ** (-2.0 * strength)
    return direct, (1.0 - np.minimum(speed, MOTION_MACH_MAX) ** 2) ** (-strength)


def motion_strength(settings: dict, params: dict) -> float:
    """``strength`` for ``motion_gains``: ``doppler_level``, less where the source's Doppler is reduced."""
    return float(settings["doppler_level"] * min(settings["doppler_factor"] * params["doppler"], 1.0))


def skip_mask(energy: np.ndarray, groups: list, budget_db: float, cullable: np.ndarray | None = None,
              totals: np.ndarray | None = None) -> np.ndarray:
    """Entries to skip, (S, C) bool, from their energy (S, C) in C chunks (or (S,) for one chunk).

    ``groups`` (S labels): each group has its own budget. ``cullable`` (S,) bool: entries that may
    be skipped (default all). ``totals`` (S, C): energies the group totals are summed from, when
    they differ from the ones compared against the budget (upper bounds against estimates).
    Ties are broken by entry order, so the result is deterministic.
    """
    e = np.asarray(energy, dtype=np.float64)
    one = e.ndim == 1
    if one:
        e = e[:, None]
    tot = e if totals is None else np.asarray(totals, dtype=np.float64).reshape(e.shape)
    may = np.ones(len(e), dtype=bool) if cullable is None else np.asarray(cullable, dtype=bool)
    factor = 10.0 ** (budget_db / 10.0)
    labels = np.asarray([str(g) for g in groups], dtype=object)
    out = np.zeros(e.shape, dtype=bool)
    for g in dict.fromkeys(labels):
        members = labels == g
        cand = np.nonzero(members & may)[0]
        if not len(cand):
            continue
        limit = tot[members].sum(axis=0) * factor
        ec = e[cand]
        order = np.argsort(ec, axis=0, kind="stable")
        cum = np.cumsum(np.take_along_axis(ec, order, axis=0), axis=0)
        skip = np.zeros(ec.shape, dtype=bool)
        np.put_along_axis(skip, order, cum <= limit, axis=0)
        out[cand] = skip
    return out[:, 0] if one else out
