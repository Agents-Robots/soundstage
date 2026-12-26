"""E21: fast motion. (1) When a click is heard that a source emits before or after a pass near the speed of
sound, with the playback rate clamped by re-integrating the rate (until 0.1.3) and by the envelope of the
delay (``propagation.within_rates``). (2) The same click with ``doppler`` 0.5 and ``sync_to_picture``, with
the reference delay found by fixed-point steps (until 0.1.3) and from the place of the emission. (3) The
velocity between the samples of smooth and kinked motion, with kinks found by an absolute acceleration
(until 0.1.3) and against the neighbouring samples.
"""

import numpy as np

from soundstage.engine import farfield, geometry, propagation, source

from common import RATE, render, sample, scene, table

C, SIDE, AHEAD = 343.0, 5.0, 800.0
PLAIN = {"panner": "amplitude", "air_absorption": 0.0, "cull_db": None}


def reintegrated(delay: np.ndarray, dt: float) -> np.ndarray:
    rate = 1.0 - np.gradient(delay, dt)
    clamped = np.clip(rate, propagation.RATE_MIN, propagation.RATE_MAX)
    if np.array_equal(rate, clamped):
        return delay.copy()
    return np.concatenate([delay[:1], delay[0] + np.cumsum((1.0 - 0.5 * (clamped[1:] + clamped[:-1])) * dt)])


def fixed_point_reference(self, ctx, sync):
    t_emit = t = float(ctx.scene.seconds(self.params["frame"]))
    for _ in range(6):
        t = t_emit + ctx.geometry.delay_at(self.source.track, t)
    return ctx.geometry.delay_at(self.source.track, t)


def heard(click: str, mach: float, trigger_s: float, far: bool = False, **options) -> float:
    """How late (ms) after its physical arrival a click is heard that a source emits ``trigger_s`` after the
    start; it flies past the listener at ``mach``, ``SIDE`` m beside it, from ``AHEAD`` m before it."""
    frames = np.arange(1, 302, dtype=float)
    y = AHEAD - mach * C * (frames - 1) / 30
    pos = np.stack([np.full_like(y, SIDE), y, np.zeros_like(y)], axis=1)[:, None, :]
    sc = scene([{"sample": click, "mode": "once", "frame": 1 + 30 * trigger_s, **options}], pos, frame_end=300,
               settings=PLAIN)
    near = farfield.assign_tiers
    if far:
        farfield.assign_tiers = lambda energy, groups, spatial, spans, n_chunks, detail: np.zeros((1, n_chunks), bool)
    try:
        out = render.render(sc).audio
    finally:
        farfield.assign_tiers = near
    travel = 0.0 if options.get("sync_to_picture") else np.hypot(SIDE, AHEAD - mach * C * trigger_s) / C
    return (np.argmax(np.abs(out).max(axis=1)) / RATE - trigger_s - travel) * 1000


def kinks_absolute(times, positions):
    v = np.diff(positions, axis=0) / np.diff(times)[:, None]
    accel = np.linalg.norm(np.diff(v, axis=0), axis=1) / (0.5 * (times[2:] - times[:-2]))
    return np.nonzero(accel > geometry.KINK_ACCELERATION)[0] + 1


def motions():
    """Name, position and velocity (functions of t) of the motions of table 3."""
    def circle(v, r):
        w = v / r
        return (lambda t: np.stack([r * np.cos(w * t), r * np.sin(w * t), 0 * t], axis=1),
                lambda t: np.stack([-v * np.sin(w * t), v * np.cos(w * t), 0 * t], axis=1))

    def plus(a, v, t0):  # a straight velocity v (m/s, upwards) from t0 on
        return (lambda t: a[0](t) + np.stack([0 * t, 0 * t, v * np.maximum(t - t0, 0.0)], axis=1),
                lambda t: a[1](t) + np.stack([0 * t, 0 * t, v * (t >= t0)], axis=1))

    rest = (lambda t: np.zeros((len(t), 3)),) * 2
    rng = np.random.default_rng(1)
    f, phase, direction = rng.uniform(0.1, 6.0, 12), rng.uniform(0, 2 * np.pi, 12), rng.normal(size=(12, 3))
    w, amp = 2 * np.pi * f, 667.0 / (2 * np.pi * f) ** 2
    shaken = (lambda t: np.sin(w * t[:, None] + phase) @ (amp[:, None] * direction),
              lambda t: np.cos(w * t[:, None] + phase) @ ((amp * w)[:, None] * direction))
    return [("curve of 36 m at 56 m/s (9 g)", *circle(56.0, 36.0)), ("curve of 40 m at 170 m/s (74 g)", *circle(170.0, 40.0)),
            ("random, up to 6 Hz, about 2000 m/s²", *shaken), ("starts instantly at 30 m/s", *plus(rest, 30.0, 1.0)),
            ("the 74 g curve, climbs at 20 m/s from 1 s on", *plus(circle(170.0, 40.0), 20.0, 1.0))]


def main() -> None:
    x = np.zeros(RATE // 2)
    x[0] = 1.0
    click = sample("click.wav", x)
    envelope, limited = propagation.within_rates, propagation.LIMITED_S
    reference, kinks = source.SpatialRenderer._reference_delay, geometry.kinks

    rows = []
    for mach in (0.7, 0.8, 0.9, 0.95):
        row = [mach]
        for trigger_s in (AHEAD / (mach * C) - 1.0, AHEAD / (mach * C) + 1.0):
            for limit, threshold in ((reintegrated, -np.inf), (envelope, limited)):
                propagation.within_rates, propagation.LIMITED_S = limit, threshold  # -inf: also where it is later
                row.append(f"{heard(click, mach, trigger_s):+.1f}")
        rows.append(row)
    print("Click 1 s before and 1 s after the pass: heard late by (ms)\n")
    print(table(["Mach", "before: re-integrated", "before: envelope", "after: re-integrated", "after: envelope"], rows))

    rows = []
    for mach in (0.3, 0.6, 0.7):
        for name, options in (("`doppler` 0.5", {"doppler": 0.5}), ("`sync_to_picture`", {"sync_to_picture": True})):
            source.SpatialRenderer._reference_delay = fixed_point_reference
            before = heard(click, mach, 1.0, **options)
            source.SpatialRenderer._reference_delay = reference
            rows.append([mach, name, f"{before:+.1f}", f"{heard(click, mach, 1.0, **options):+.2f}",
                         f"{heard(click, mach, 1.0, far=True, **options):+.2f}"])
    print("\nClick 1 s after the start, long before the pass: heard late by (ms)\n")
    print(table(["Mach", "Option", "until 0.1.3", "now", "now, far field"], rows))

    rows = []
    for rate in (120, 30):
        t, tt = np.arange(0, 3.0, 1 / rate), np.linspace(0.2, 2.7, 20011)
        for name, position, velocity in motions():
            row = [name, rate]
            for find in (kinks_absolute, kinks):
                geometry.kinks = find
                error = geometry.Track(t, position(t), np.array([0]))(tt, nu=1) - velocity(tt)
                row += [len(find(t, position(t))), f"{np.linalg.norm(error, axis=1).max():.3f}"]
            rows.append(row)
    geometry.kinks = kinks
    print("\nLargest velocity error between the samples (m/s)\n")
    print(table(["Motion", "Samples per s", "absolute: kinks", "error", "relative: kinks", "error"], rows))


if __name__ == "__main__":
    main()
