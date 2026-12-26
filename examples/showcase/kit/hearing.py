"""What the engine's ear model does with a direction, for expected values in checks (stdlib only):
pan law, screen-relative lateral, head shadow, rear cue (docs/spec/signal-model.md, "Panning"); and what
an obstacle leaves of a sound ("Occlusion").

A camera is given by its position, its compass yaw (0 = +Y, 90 = -X, as ``base.aim``) and its pitch
(up positive), with no roll. The defaults are the engine's.
"""

from __future__ import annotations

import cmath
import math

C = 343.0
HEAD_RADIUS = 0.0875
HEAD_SHADOW = 0.5
ITD_SCALE = 0.5
R_MIN = 0.25
"""Near-field softening of the direction."""
SCREEN_EDGE_DEG = 16.5
SPEAKER_DEG = 30.0
REAR_DEFAULTS = (-2.0, 6000.0)
REAR_OFF = {"rear_gain_db": 0.0, "rear_cutoff_hz": None}
SCATTERED_DB = -25.0
THROUGH_DEFAULTS = (-30.0, 1500.0)


def camera_space(p, cam, yaw_deg: float, pitch_deg: float) -> tuple[float, float, float]:
    """(x right, y up, z towards the camera) of point p."""
    yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    fwd = (-math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), math.sin(pitch))
    right = (math.cos(yaw), math.sin(yaw), 0.0)
    up = (right[1] * fwd[2] - right[2] * fwd[1], right[2] * fwd[0] - right[0] * fwd[2],
          right[0] * fwd[1] - right[1] * fwd[0])
    d = [a - b for a, b in zip(p, cam)]
    dot = lambda u, v: sum(a * b for a, b in zip(u, v))  # noqa: E731
    return dot(d, right), dot(d, up), -dot(d, fwd)


def law_ratio(lam: float) -> float:
    """(g_R - g_L) / (g_R + g_L) of the sine law for the lateral sine ``lam``."""
    return math.tan(lam * math.pi / 4)


def law_inverse(ratio: float) -> float:
    """The lateral sine whose sine-law ratio (g_R - g_L) / (g_R + g_L) is ``ratio``."""
    return math.atan(ratio) * 4 / math.pi


def lateral(p, cam, yaw_deg: float, pitch_deg: float, focal_mm: float, reference: str = "screen") -> float:
    """The lateral sine the engine pans with, for a point in the picture."""
    x, y, z = camera_space(p, cam, yaw_deg, pitch_deg)
    r_e = math.sqrt(x * x + y * y + z * z + R_MIN * R_MIN)
    if reference == "camera":
        return x / r_e
    u = (x / -z) / (18.0 / focal_mm)
    k = math.tan(math.radians(SCREEN_EDGE_DEG)) / math.tan(math.radians(SPEAKER_DEG))
    return law_inverse(u * k) * math.hypot(x, z) / r_e


def itd_ms(lam: float, scale: float = ITD_SCALE) -> float:
    """Arrival-time difference (ms) for the lateral sine ``lam``, Woodworth: positive when the right
    ear hears first."""
    th = math.asin(lam)
    return 1000 * scale * HEAD_RADIUS / C * (th + math.sin(th))


def head_shadow_db(f: float, cos_theta: float) -> float:
    """Brown-Duda shelf of one ear at f, ``cos_theta`` the cosine of the angle from that ear's axis."""
    theta = math.degrees(math.acos(max(-1.0, min(1.0, cos_theta))))
    a = 1.05 + 0.95 * math.cos(math.radians(theta * 180.0 / 150.0))
    alpha = 1 + HEAD_SHADOW * (a - 1)
    w = f / (2 * C / HEAD_RADIUS / (2 * math.pi))
    return 10 * math.log10((1 + (alpha * w) ** 2) / (1 + w * w))


def right_minus_left_db(lam: float, f: float = 283.0) -> float:
    """Level of the right channel over the left at f: the sine law and the head shadow."""
    phi = (lam + 1) * math.pi / 4
    return 20 * math.log10(math.tan(phi)) + head_shadow_db(f, lam) - head_shadow_db(f, -lam)


def rear_factor(p, cam, yaw_deg: float, pitch_deg: float) -> float:
    """How far behind the listener a point is: 1 straight behind, 0 at the sides and in front."""
    x, y, z = camera_space(p, cam, yaw_deg, pitch_deg)
    return max(0.0, z / math.sqrt(x * x + y * y + z * z + R_MIN * R_MIN))


def rear_db(f: float, rho: float, gain_db: float = REAR_DEFAULTS[0], cutoff_hz: float | None = REAR_DEFAULTS[1],
            rate: int = 48000) -> float:
    """The rear cue's effect at f: the dry signal mixed with a one-pole low-pass (TPT, prewarped at the
    cutoff) by rho, and the rear gain scaled by rho. No low-pass when ``cutoff_hz`` is None."""
    if cutoff_hz is None:
        return gain_db * rho
    g = math.tan(math.pi * cutoff_hz / rate)
    z = cmath.exp(1j * 2 * math.pi * f / rate)
    s = (z - 1) / (z + 1)
    lp = g / (s + g)
    return 20 * math.log10(abs(1 + rho * (lp - 1))) + gain_db * rho


def tight_m(a: tuple[float, float], b: tuple[float, float], corners) -> float:
    """Length of the band drawn tight from a to b over the corners that lie to the left of the line."""
    d = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    points = sorted((ux * (x - a[0]) + uy * (y - a[1]), ux * (y - a[1]) - uy * (x - a[0])) for x, y in corners)
    band = [(0.0, 0.0)]
    for p in [*(p for p in points if p[1] > 0), (d, 0.0)]:
        while len(band) > 1 and ((band[-1][0] - band[-2][0]) * (p[1] - band[-2][1])
                                 >= (band[-1][1] - band[-2][1]) * (p[0] - band[-2][0])):
            band.pop()
        band.append(p)
    return sum(math.dist(p, q) for p, q in zip(band, band[1:]))


def behind_db(f: float, detours_m, through_db: float = THROUGH_DEFAULTS[0], cutoff_hz: float = THROUGH_DEFAULTS[1]) -> float:
    """Level at f behind an obstacle that hides the source, for ways around it that are ``detours_m`` longer than
    the straight line: ISO 9613-2 for each, what is scattered into the shadow, what passes through."""
    around = sum(1 / (3 + 20 * 2 * d * f / C) for d in detours_m)
    through = 10 ** (through_db / 10) / (1 + (f / cutoff_hz) ** 2)
    return 10 * math.log10(min(1.0, around + 10 ** (SCATTERED_DB / 10) + through))
