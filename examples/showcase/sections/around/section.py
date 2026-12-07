"""Storyboard of ``around`` (README.md): a scooter circling the camera at 12 m, one lap heard with the
full ear model (time difference, head shadow, rear cue)."""

import math

from kit import hearing
from kit.hearing import REAR_OFF
from kit.story import FPS, Pass, Section, TitlePage

AMPLITUDE = {"panner": "amplitude", **REAR_OFF}
HYBRID = {"panner": "hybrid", **REAR_OFF}
"""Level difference only, and time difference and head shadow without the rear cue: the lap rendered
with these by the checks, as references; not shown."""
SECTION = Section(
    key="around",
    title="Around the listener",
    title_page=TitlePage(
        title="Around the listener",
        claim="Two channels, two ears: level, arrival time and timbre tell where a sound comes from.",
        code='panner = "hybrid"',
        listen="the scooter leaving the picture, passing behind you and coming back. Use headphones.",
        headphones=True,
    ),
    passes=(
        Pass("lap", 360, "Time difference, head shadow, rear cue", 'panner="hybrid"  rear_gain_db=-2  rear_cutoff_hz=6000'),
    ),
    gain_db=-4.5,
)

CAMERA = (0.0, 0.0, 1.6)
"""The camera in the middle of the island, looking along +Y."""
LENS = 24.0
RADIUS = 12.0
LAP_S = 12.0
EMITTER_Z = 1.0
"""The engine and the probe ride 1 m above the ground (the camera is 0.6 m higher)."""
FADE_IN_S = 0.2
FADE_OUT_S = 0.4
MARGIN_S = 0.25
"""The faded end arrives this long before its pass ends (S3; C5 asks for 0.2 s of silence at the end)."""
ILD_LIMIT_DB = 12.0
"""``hybrid``'s largest pan level difference between the ears, reached at the sides (#46)."""


def angle(t: float) -> float:
    """Clockwise angle from straight ahead (radians), t seconds after the first pass starts."""
    return 2 * math.pi * t / LAP_S


def position(t: float) -> tuple[float, float, float]:
    a = angle(t)
    return (CAMERA[0] + RADIUS * math.sin(a), CAMERA[1] + RADIUS * math.cos(a), EMITTER_Z)


def lateral(t: float) -> float:
    """The engine's lateral sine (positive to the right) as seen from the camera (yaw 0: along +Y)."""
    return hearing.lateral(position(t), CAMERA, 0.0, 0.0, LENS, reference="camera")


def rear_factor(t: float) -> float:
    return hearing.rear_factor(position(t), CAMERA, 0.0, 0.0)


def itd_ms(t: float, scale: float = hearing.ITD_SCALE) -> float:
    """Arrival-time difference (ms), positive when the right ear hears first."""
    return hearing.itd_ms(lateral(t), scale)


def frames_per_lap() -> int:
    return round(LAP_S * FPS)
