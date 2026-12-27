"""Storyboard of ``boom`` (README.md): a jet faster than sound passes a standing camera, and when each part of its
sound is heard."""

import math

from kit.story import FPS, Pass, Section, TitlePage

SECTION = Section(
    key="boom",
    title="Faster than sound",
    title_page=TitlePage(
        title="Faster than sound",
        claim="A jet at Mach 1.5 overtakes its own sound. Nothing is heard until its Mach cone has passed; then come "
              "the sonic boom and the engine, from where it came and from where it went at once.",
        code="boom_length_m = 15",
        listen="the silence while the jet passes, and the double bang after it.",
    ),
    passes=(Pass("jet", 300, "Jet at Mach 1.5, 150 m away", "boom_length_m=15  boom_db=6"),),
    reverb="mountains",
    loudness_reported_only=True,
    limit_dbtp=-1.5,
)

C = 343.0
MACH = 1.5
SPEED = MACH * C
PASS_S = 3.0
"""Seconds into the pass at which the jet is closest to the camera."""
CAMERA_Z = 1.7
HEIGHT = 25.0
CLOSEST = 150.0
"""Distance of the nozzle's path from the camera (m)."""
SIDE = math.sqrt(CLOSEST ** 2 - (HEIGHT - CAMERA_Z) ** 2)
LENGTH = 15.0
BOOM_DB = 6.0
NOSE_X = 7.6
NOZZLE_X = -6.6
"""Nose and nozzle, ahead of and behind the middle of the jet (m); the sound comes from the nozzle."""
FADE_IN_S = 0.5
FADE_OUT_S = 0.8
SILENT_END_S = 1.6
"""Before the end of the pass the last sound has arrived: the echo from the mountains takes 1.5 s to die away."""


def nozzle_x(t: float) -> float:
    """Place of the nozzle along its path, t seconds into the pass: 0 at the closest approach."""
    return SPEED * (t - PASS_S)


def heard(t_emitted: float) -> float:
    """When the sound emitted at t_emitted (s into the pass) reaches the camera."""
    return t_emitted + math.hypot(nozzle_x(t_emitted), CLOSEST) / C


def cone_s() -> float:
    """When the Mach cone reaches the camera (s into the pass): t = b √(M² − 1) / (M c) after the closest approach."""
    return PASS_S + CLOSEST * math.sqrt(MACH ** 2 - 1) / (MACH * C)


def end_s() -> float:
    """When the engine's sound begins to fade out, so that the last of it arrives SILENT_END_S before the end."""
    t = PASS_S
    for _ in range(60):
        t -= (heard(t) - (SECTION.passes[0].frames / FPS - SILENT_END_S)) / (1 + MACH)
    return t - FADE_OUT_S


def frequencies(t_heard: float) -> tuple[float, float]:
    """Playback rates of the two sounds heard at t_heard: of the flight away, and of the approach (backwards)."""
    out = []
    for lo, hi in ((cone_emitted_s(), t_heard), (t_heard - 60.0, cone_emitted_s())):
        rising = heard(hi) > heard(lo)
        for _ in range(80):
            mid = (lo + hi) / 2
            if (heard(mid) < t_heard) == rising:
                lo = mid
            else:
                hi = mid
        x = nozzle_x((lo + hi) / 2)
        out.append(abs(1 / (1 + MACH * x / math.hypot(x, CLOSEST))))
    return out[0], out[1]


def cone_emitted_s() -> float:
    """When the sound left that is heard first: −b / (c √(M² − 1)) from the closest approach."""
    return PASS_S - CLOSEST / (C * math.sqrt(MACH ** 2 - 1))
