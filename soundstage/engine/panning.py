"""Pan laws and panners.

- Pan laws (registry ``PAN_LAWS``, setting ``pan_law``): ``sine`` (phi = (lambda+1) pi/4) and
  ``power`` (g^2 = (1 +- lambda)/2, Blender's speakers). Both constant power.
- Panners (registry ``PANNERS``, setting ``panner``): ``amplitude`` (pan law only) and ``hybrid``
  (pan law with the level difference limited to ``ild_limit_db`` off-screen and growing to that of a sphere
  close to the head, scaled by ``near_ild``; Woodworth ITD scaled by ``itd_scale``, Brown-Duda head
  shadow per ear scaled by ``head_shadow``, rear cue) and ``binaural`` (measured ears, ``engine/hrtf.py``, for
  headphones only). For another output than stereo (setting ``channels``) there is a panner of its own:
  ``AmbisonicPanner``, ``SurroundPanner``. A panner states the channels it renders (``engine/layout.py``) and supplies, from the
  path, the signals that make them (``Feed``, ADR 0009). Many sounds at once, the far field and the reverberation,
  may be summed in other channels first (``bus``, ``decoder``).
- Screen-relative panning (setting ``pan_reference = "screen"``, the default): the lateral sine is remapped so
  that a source in the frame is heard, on loudspeakers at +-30 deg, where a viewer sees it on a
  screen whose edges are ``screen_edge_deg`` from the centre (tangent law); off-screen directions
  are stretched to +-90 deg, directions behind the camera are kept. With loudspeakers all around the
  same is done to the direction itself (``through_screen``).

Spec: docs/spec/signal-model.md#panning; decision: ADR 0007.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from soundstage.engine import ambisonics, filters, hrtf, layout, surround


def sine_law(lateral: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Left and right gains for lateral sines in [-1, 1]; gL^2 + gR^2 = 1, centre -3.01 dB each."""
    phi = (np.clip(lateral, -1.0, 1.0) + 1.0) * (np.pi / 4.0)
    return np.cos(phi), np.sin(phi)


def power_law(lateral: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Power split linearly with the lateral sine (Blender's speakers): gL^2 = (1 - l)/2."""
    lam = np.clip(lateral, -1.0, 1.0)
    return np.sqrt(0.5 * (1.0 - lam)), np.sqrt(0.5 * (1.0 + lam))


PAN_LAWS = {"sine": sine_law, "power": power_law}

NEAREST = 1.25
"""Distance from the head's centre, in head radii, below which the level difference grows no further."""

NEAR = 50.0
"""Distance in head radii beyond which a source counts as distant: with the default limit of the level difference
nearness adds 0.01 dB there."""

PASSING = 2.0
"""Distance in head radii from which on a source has its full direction (``direction_distance``)."""

SPEAKER_DEG = 30.0
"""Loudspeaker angle the screen mapping is calibrated for (ITU-R BS.775 stereo)."""


def _law_inverse(law, ratio: np.ndarray) -> np.ndarray:
    """Lateral sine at which ``law`` gives the channel ratio (g_R - g_L) / (g_R + g_L)."""
    lam = np.linspace(-1.0, 1.0, 4097)
    gl, gr = law(lam)
    return np.interp(ratio, (gr - gl) / (gr + gl), lam)


def direction_distance(r: np.ndarray, head_radius: float) -> np.ndarray:
    """What to divide a position by for its direction: the distance ``r``. Within ``PASSING`` head radii the
    direction fades out towards the middle of the head, with no step or bend up to its second derivative,
    so that a source passing through the listener pans without a click."""
    reach = PASSING * head_radius
    u2 = np.minimum(r / reach, 1.0) ** 2
    return np.where(u2 < 1.0, 8.0 * reach / (15.0 - 10.0 * u2 + 3.0 * u2 * u2), r)


def through_lens(settings: dict) -> bool:
    """Whether directions are heard where a viewer sees them on the screen. Ears of their own take them as they are, and so
    does ambisonics."""
    on_loudspeakers = settings["channels"] in layout.SURROUND or (
        settings["channels"] == "stereo" and settings["panner"] != "binaural")
    return on_loudspeakers and settings["pan_reference"] == "screen"


def screen_lateral(q: np.ndarray, tan_left: np.ndarray, tan_right: np.ndarray, edge_deg: float, law,
                   head_radius: float) -> np.ndarray:
    """Lateral sine (n,) for camera-space vectors q (n, 3), panning through the lens.

    ``tan_left``/``tan_right`` (n,) are x / -z of the frame edges (NaN: no perspective camera, the
    direction relative to the camera is used). In the frame, the image coordinate
    u = (tan(azimuth) - centre) / half width is heard at atan(u * tan(edge_deg)) by the tangent law;
    between the frame edges and +-90 deg the lateral sine runs linearly in azimuth to +-1.
    """
    x, z = q[:, 0], q[:, 2]
    horizontal = np.hypot(x, z)
    r_e = direction_distance(np.sqrt(np.einsum("ni,ni->n", q, q)), head_radius)
    theta = np.arctan2(x, -z)  # azimuth, 0 ahead, positive right
    lam = np.sin(theta)  # camera mode, also behind the camera and without a frame
    ok = np.isfinite(tan_left) & np.isfinite(tan_right) & (tan_right > tan_left)
    tl, tr = np.where(ok, tan_left, -1.0), np.where(ok, tan_right, 1.0)
    th_l, th_r = np.arctan(tl), np.arctan(tr)
    k = np.tan(np.radians(edge_deg)) / np.tan(np.radians(SPEAKER_DEG))
    edge = _law_inverse(law, np.array([-k, k]))
    with np.errstate(divide="ignore", invalid="ignore"):
        u = (np.tan(theta) - 0.5 * (tr + tl)) / (0.5 * (tr - tl))
        inside = _law_inverse(law, np.clip(u, -1.0, 1.0) * k)
        right = edge[1] + (1.0 - edge[1]) * (theta - th_r) / (np.pi / 2 - th_r)
        left = edge[0] - (1.0 + edge[0]) * (th_l - theta) / (th_l + np.pi / 2)
    front = np.abs(theta) <= np.pi / 2
    mapped = np.where(theta > th_r, right, np.where(theta < th_l, left, inside))
    lam = np.where(ok & front, mapped, lam)
    return lam * horizontal / r_e


def through_screen(q: np.ndarray, tan_left: np.ndarray, tan_right: np.ndarray, edge_deg: float) -> np.ndarray:
    """Places in camera space (n, 3), turned about the vertical to where loudspeakers around the listener play them:
    ``screen_lateral`` for the direction itself. In the frame that is atan(u * tan(edge_deg)), between the
    frame edges and +-90 deg the azimuth runs linearly on to there."""
    x, z = q[:, 0], q[:, 2]
    theta = np.arctan2(x, -z)
    turned = np.isfinite(tan_left) & np.isfinite(tan_right) & (tan_right > tan_left) & (np.abs(theta) <= np.pi / 2)
    tl, tr = np.where(turned, tan_left, -1.0), np.where(turned, tan_right, 1.0)
    th_l, th_r, edge = np.arctan(tl), np.arctan(tr), np.radians(edge_deg)
    u = np.clip((np.tan(theta) - 0.5 * (tr + tl)) / (0.5 * (tr - tl)), -1.0, 1.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        right = edge + (np.pi / 2 - edge) * (theta - th_r) / (np.pi / 2 - th_r)
        left = -edge - (np.pi / 2 - edge) * (th_l - theta) / (th_l + np.pi / 2)
    to = np.where(theta > th_r, right, np.where(theta < th_l, left, np.arctan(u * np.tan(edge))))
    horizontal = np.hypot(x, z)
    out = q.copy()
    out[:, 0] = np.where(turned, horizontal * np.sin(to), x)
    out[:, 2] = np.where(turned, -horizontal * np.cos(to), z)
    return out


def on_screen(q: np.ndarray, frame: tuple[np.ndarray, np.ndarray], settings: dict) -> tuple[np.ndarray, np.ndarray]:
    """Places in camera space (n, 3) as a panner gets them, and their lateral sines, with the picture's edges ``frame``
    (tan left, tan right). Loudspeakers around the listener take the places, stereo the sines."""
    if settings["channels"] in layout.SURROUND:
        q = through_screen(q, *frame, settings["screen_edge_deg"])
        return q, _directions(q, settings["head_radius"])[:, 0]
    return q, screen_lateral(q, *frame, settings["screen_edge_deg"], PAN_LAWS[settings["pan_law"]], settings["head_radius"])


def limited_lateral(lateral: np.ndarray, knee: float, limit: float) -> np.ndarray:
    """Lateral sine for the pan gains with the channel level difference limited: unchanged up to
    ``knee`` (the screen edge), then linear in the lateral sine to ``limit`` at +-1. A limit below the
    knee scales the whole range by ``limit`` instead."""
    if limit >= 1.0:
        return lateral
    a = np.abs(lateral)
    if limit < knee:
        return lateral * limit
    return np.sign(lateral) * np.where(a <= knee, a, knee + (limit - knee) * (a - knee) / (1.0 - knee))


def ild_limits(law, limit_db: float | None, edge_deg: float) -> tuple[float, float]:
    """(knee, limit) of ``limited_lateral``: the lateral sines at which ``law`` puts the screen edge
    (tangent law on loudspeakers at +-30 deg) and gives a level difference of ``limit_db``."""
    if limit_db is None:
        return 1.0, 1.0
    k = np.tan(np.radians(edge_deg)) / np.tan(np.radians(SPEAKER_DEG))
    f = 10.0 ** (-limit_db / 20.0)
    knee, limit = _law_inverse(law, np.array([k, (1.0 - f) / (1.0 + f)]))
    return float(knee), float(limit)


def near_ild_db(distance: np.ndarray, head_radius: float) -> np.ndarray:
    """Level difference between the ears of a source at the side that comes from its nearness alone (dB): that
    of a rigid sphere at 0 Hz, where a distant source has none. At higher frequencies nearness adds about as
    much (E28)."""
    x = head_radius / np.maximum(distance, NEAREST * head_radius)
    return 20.0 * np.log10((2.0 / (1.0 - x) + np.log1p(-x) / x) / (2.0 / (1.0 + x) - np.log1p(x) / x))


def woodworth_itd(lateral: np.ndarray, head_radius: float, speed_of_sound: float, scale: float) -> np.ndarray:
    """ITD in seconds, positive when the source is on the right (right ear leads)."""
    theta = np.arcsin(np.clip(lateral, -1.0, 1.0))
    return scale * (head_radius / speed_of_sound) * (theta + np.sin(theta))


@dataclass
class Feed:
    """One signal of a source on its way from the delay line to the output: read at its own time, through its own
    filters, then into one or more channels."""

    pan: Callable[[slice], np.ndarray]  # gains (points, channels) of a stretch of control points
    power: np.ndarray | float  # the sum of their squares, over the channels that say how loud a sound is
    first: int = 0  # its first channel in the output
    later: np.ndarray | float = 0.0  # seconds after the centre of the head
    stages: list = field(default_factory=list)


class AmplitudePanner:
    name = "amplitude"
    layout = bus = layout.STEREO
    """``bus``: the channels of the far field and the reverberation, before ``decoder``."""
    rear_cue = False
    coherence = 1.0
    """Expected correlation of what this panner makes of a sound with the pan law alone (the far field)."""

    def __init__(self, settings: dict):
        self.settings = settings
        self.law = PAN_LAWS[settings["pan_law"]]

    def pan_gains(self, lateral: np.ndarray, distance: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return self.law(lateral)

    def far(self, q: np.ndarray, every: int, lateral: np.ndarray, distance: np.ndarray) -> tuple[np.ndarray, int]:
        """Gains (points, voices, channels) of voices in the far field, and how many control points these points are
        apart. Given are the voices' places ``q`` (points, voices, 3) at every ``every``-th control point, and their
        lateral position and distance at all of them."""
        return np.stack(self.pan_gains(lateral, distance), axis=2), 1

    def decoder(self, rate: int) -> hrtf.Decoder | None:
        """What makes the output of ``bus``, if that is not the same."""
        return None

    def feeds(self, path, rate: int) -> list[Feed]:
        gains = np.stack(self.pan_gains(path.lateral, path.distance), axis=1)
        return [Feed(gains.__getitem__, (gains ** 2).sum(axis=1))]

    def bed(self, x: np.ndarray) -> np.ndarray:
        """A stereo bed (n, 2) in the output's channels."""
        return x


class HybridPanner(AmplitudePanner):
    name = "hybrid"
    rear_cue = True
    coherence = 0.5  # time difference and head shadow decorrelate the highs

    def __init__(self, settings: dict):
        super().__init__(settings)
        self.knee, self.limit = ild_limits(self.law, settings["ild_limit_db"], settings["screen_edge_deg"])

    def pan_gains(self, lateral: np.ndarray, distance: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The pan law with the level difference limited (ADR 0007): on headphones a source at the
        side is otherwise in one ear only. Close to the head the difference grows to that of a sphere
        (ADR 0020), from the screen edge to the side and at the same power; sources in the frame stay where
        they are seen."""
        gl, gr = self.law(limited_lateral(lateral, self.knee, self.limit))
        s = self.settings
        near = (distance < NEAR * s["head_radius"]) & (np.abs(lateral) > self.knee)
        if s["near_ild"] <= 0 or not near.any():
            return gl, gr
        lateral, limit = lateral[near], s["ild_limit_db"]
        more = np.hypot(limit, near_ild_db(np.broadcast_to(distance, near.shape)[near], s["head_radius"])) - limit
        beside = np.sign(lateral) * (np.abs(lateral) - self.knee) / (1.0 - self.knee)
        f = 10.0 ** (s["near_ild"] * more * beside / 40.0)
        left, right = gl[near] / f, gr[near] * f
        level = np.sqrt(left * left + right * right)
        gl[near], gr[near] = left / level, right / level
        return gl, gr

    def feeds(self, path, rate: int) -> list[Feed]:
        """One for each ear."""
        s, out = self.settings, []
        half = 0.0
        if s["itd_scale"] > 0:
            half = 0.5 * woodworth_itd(path.lateral, s["head_radius"], s["speed_of_sound"], s["itd_scale"])
        for ear, (side, gain) in enumerate(zip((-1.0, 1.0), self.pan_gains(path.lateral, path.distance))):
            stages = []
            if s["head_shadow"] > 0:
                alpha = filters.head_shadow_alpha(side * path.lateral, s["head_shadow"])  # ear axis -X or +X
                b0, b1, a1 = filters.head_shadow_coefficients(alpha, s["head_radius"], s["speed_of_sound"], rate)
                stages = [filters.ShelfStage(path.grid, b0, b1, a1, path.jumps)]
            out.append(Feed(gain[:, None].__getitem__, gain ** 2, ear, -side * half, stages))
        return out


def _directions(q: np.ndarray, head_radius: float) -> np.ndarray:
    """Directions (..., 3) of places in camera space, shorter than 1 close to the head (``direction_distance``)."""
    return q / direction_distance(np.linalg.norm(q, axis=-1), head_radius)[..., None]


class BinauralPanner(AmplitudePanner):
    """Both ears of a measured head (``engine/hrtf.py``). Sources near enough to be rendered one by one have the filter
    and the delay of every direction they pass; the far field and the reverberation are ambisonics, decoded with the
    same ears."""

    name = "binaural"
    coherence = 0.7
    """Of the decoded far field with a source's own filters (E33)."""
    bus = layout.ambisonic(hrtf.DECODER_ORDER)

    def __init__(self, settings: dict):
        self.settings = settings

    def far(self, q: np.ndarray, every: int, lateral: np.ndarray, distance: np.ndarray) -> tuple[np.ndarray, int]:
        return ambisonics.encode(_directions(q, self.settings["head_radius"]), hrtf.DECODER_ORDER), every

    def decoder(self, rate: int) -> hrtf.Decoder:
        return hrtf.decoder_for(self.settings["hrtf"], rate)

    def feeds(self, path, rate: int) -> list[Feed]:
        """One for each ear. What nearness adds to the difference between the ears (ADR 0020), beyond the distance at
        which the head was measured, is taken from the far ear: the other one hardly gains (E28)."""
        s, head = self.settings, hrtf.head(self.settings["hrtf"], rate)
        q = _directions(path.q, s["head_radius"])
        late = head.delay(q)
        more = near_ild_db(path.distance, s["head_radius"]) - near_ild_db(np.array(head.distance), s["head_radius"])
        beside = s["near_ild"] * np.maximum(more, 0.0) * q[:, 0]
        harmonics = functools.lru_cache(maxsize=1)(lambda first, stop: ambisonics.encode(q[first:stop], hrtf.ORDER))
        out = []
        for ear, side in enumerate((-1.0, 1.0)):
            gain = hrtf.SHARE * 10.0 ** (np.minimum(side * beside, 0.0) / 20.0)
            stage = hrtf.EarStage(head, ear, path.grid, q, path.jumps, harmonics)
            out.append(Feed(gain[:, None].__getitem__, gain ** 2, ear, late[:, ear], [stage]))
        return out


PANNERS = {"amplitude": AmplitudePanner, "hybrid": HybridPanner, "binaural": BinauralPanner}
"""The panners of the stereo output."""


class AmbisonicPanner:
    """The whole sphere around the listener (``engine/ambisonics.py``). Ears, screen and lens come in later, when
    the file is played: nothing here depends on them."""

    rear_cue = False
    coherence = 1.0

    def __init__(self, settings: dict):
        self.head_radius = settings["head_radius"]
        self.layout = self.bus = self.layout_of(settings)

    def layout_of(self, settings: dict) -> layout.Layout:
        return layout.ambisonic(settings["ambisonic_order"])

    def decoder(self, rate: int) -> None:
        return None

    def gains(self, q: np.ndarray) -> np.ndarray:
        """Gains (..., channels) for places in camera space (..., 3)."""
        return ambisonics.encode(_directions(q, self.head_radius), self.layout.order)

    def far(self, q: np.ndarray, every: int, lateral: np.ndarray, distance: np.ndarray) -> tuple[np.ndarray, int]:
        return self.gains(q), every

    def feeds(self, path, rate: int) -> list[Feed]:
        return [Feed(lambda part: self.gains(path.q[part]), 1.0)]

    def bed(self, x: np.ndarray) -> np.ndarray:
        return ambisonics.bed(x, self.layout.order)


class SurroundPanner(AmbisonicPanner):
    """Loudspeakers around the listener (``engine/surround.py``). The ears are the listener's own."""

    def layout_of(self, settings: dict) -> layout.Layout:
        return layout.SURROUND[settings["channels"]]

    def gains(self, q: np.ndarray) -> np.ndarray:
        return surround.gains(_directions(q, self.head_radius), self.layout)

    def bed(self, x: np.ndarray) -> np.ndarray:
        return surround.bed(x, self.layout)


def panner_for(settings: dict):
    """The panner of a render."""
    if settings["channels"] == "stereo":
        return PANNERS[settings["panner"]](settings)
    return (AmbisonicPanner if settings["channels"] == "ambisonic" else SurroundPanner)(settings)
