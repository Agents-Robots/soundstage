"""Storyboard of ``screen`` (README.md): a tennis rally filmed from the side with a zoom, heard with
the direction from the camera, then with the direction on the screen."""

import math

from kit import hearing
from kit.story import FPS, Pass, Section, TitlePage

SECTION = Section(
    key="screen",
    title="Sound follows the lens",
    title_page=TitlePage(
        title="Sound follows the lens",
        claim="A source in the picture is heard where it is seen, also when the lens zooms.",
        code='pan_reference = "screen"',
        listen="the hits moving apart as the players reach the frame's edges.",
    ),
    passes=(
        Pass("camera", 360, "Direction from the camera", 'pan_reference="camera"',
             settings={"pan_reference": "camera"}),
        Pass("screen", 360, "Direction on the screen", 'pan_reference="screen"  screen_edge_deg=16.5'),
    ),
    gain_db=8.0,
    limit_dbtp=-1.0,
    loudness_reported_only=True,
)

CAMERA = (0.0, -40.0, 6.0)
"""On the line of the net (the net runs along Y at x = 0), 40 m from the middle of the court."""
AIM = (0.0, 0.0, 1.0)
"""The camera looks at the middle of the court at the height of the hits: the hits lie on the
picture's horizontal midline."""
YAW_DEG = math.degrees(math.atan2(-(AIM[0] - CAMERA[0]), AIM[1] - CAMERA[1]))
PITCH_DEG = math.degrees(math.atan2(AIM[2] - CAMERA[2], math.hypot(AIM[0] - CAMERA[0], AIM[1] - CAMERA[1])))
HIT_X = 11.9
"""The hits are on the baselines, left (-X) and right (+X) of the net."""
HIT_Z = 1.0
LENS_WIDE, LENS_TELE = 24.0, 55.0
ZOOM_S = (3.0, 8.0)
"""24 mm until 3 s into the pass, a zoom to 55 mm until 8 s, then 55 mm."""
HITS = 10
FIRST_HIT_S = 0.6
HIT_EVERY_S = 1.2


def lens(t: float) -> float:
    """Focal length (mm) t seconds into a pass."""
    a, b = ZOOM_S
    if t <= a:
        return LENS_WIDE
    if t >= b:
        return LENS_TELE
    return LENS_WIDE + (LENS_TELE - LENS_WIDE) * (t - a) / (b - a)


def hit_times() -> list[float]:
    return [FIRST_HIT_S + i * HIT_EVERY_S for i in range(HITS)]


def hitter(i: int) -> str:
    """The left player hits first."""
    return "left" if i % 2 == 0 else "right"


def hit_point(side: str) -> tuple[float, float, float]:
    return ((-HIT_X if side == "left" else HIT_X), 0.0, HIT_Z)


def image_u(side: str, focal_mm: float) -> float:
    """Horizontal position of a hit in the frame, -1 (left edge) to 1 (right edge)."""
    x, _, z = hearing.camera_space(hit_point(side), CAMERA, YAW_DEG, PITCH_DEG)
    return (x / -z) / (18.0 / focal_mm)


def lateral(side: str, focal_mm: float, reference: str) -> float:
    """The lateral sine the engine pans with (docs/spec/signal-model.md, "Panning")."""
    return hearing.lateral(hit_point(side), CAMERA, YAW_DEG, PITCH_DEG, focal_mm, reference)


def level_difference_db(side: str, focal_mm: float, reference: str, f: float = 283.0) -> float:
    """Near channel minus far channel at f: the sine law plus the head shadow."""
    rl = hearing.right_minus_left_db(lateral(side, focal_mm, reference), f)
    return rl if side == "right" else -rl


def heard_u(side: str, focal_mm: float, reference: str) -> float:
    """Where the hit is heard, as a position on the screen (-1 to 1): its channel ratio read back
    through the tangent law on loudspeakers at +-30 deg and a screen edge at the viewer's angle."""
    k = math.tan(math.radians(hearing.SCREEN_EDGE_DEG)) / math.tan(math.radians(hearing.SPEAKER_DEG))
    return hearing.law_ratio(lateral(side, focal_mm, reference)) / k


def frames_per_pass() -> int:
    return round(12 * FPS)
