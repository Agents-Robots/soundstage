"""Binaural filters: what head and outer ears do to sound from every direction (head-related transfer functions).

- ``fit``: from a set of measurements to a ``Head``. The measured directions are a grid; a source moves between them.
  Every response is split into a delay and a filter of minimum phase; both are smooth over the sphere and are kept as
  its harmonics (``engine/ambisonics.py``): the delay up to ``DELAY_ORDER``, the filters' taps up to ``ORDER``. The
  mean power over all directions is made flat, as headphones are (diffuse-field equalization).
- ``EarStage``: a source on its way to one ear, through the filters of the directions it passes.
- ``read_sofa``: a set of the user's own, a SOFA file (AES69, needs ``h5py``); ``head``: that, or the one that comes
  with SoundStage: a Neumann KU 100 dummy head (University of York, SADIE II; ``tools/make_hrtf.py``).
- ``decoder``: ambisonics to the two ears of a head, for the far field and the reverberation, which sum up many sounds
  in few channels. Magnitude least squares (Schörkhuber, Zaunschirm and Höldrich 2018): above the frequency up to which
  the order can tell both ears' signals, the magnitudes are fitted and the phase is free. ``Ears`` applies it chunk by
  chunk.

Directions are vectors in camera space (X right, Y up, -Z ahead), length 1 for a full direction. Model and choices:
research/models/binaural.md; spec: docs/spec/signal-model.md#binaural; decision: ADR 0024.
"""

from __future__ import annotations

import functools
import math
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.fft import irfft, next_fast_len, rfft

from soundstage.engine import ambisonics, kernels

ORDER = 15
"""Of the filters over the sphere (E33)."""
DELAY_ORDER = 8
TAPS_S = 128 / 48000
"""Length of the filters."""
FADE = 0.25
"""Share of the filters' length that fades out."""
SMOOTHING, DELAY_SMOOTHING = 1e-6, 1e-7
"""Weight of the harmonics' roughness, ``(l (l + 1))^2``, against the error at the measured directions."""
DELAY_BAND_HZ = (200.0, 1500.0)
"""Where the delay is taken from the phase: the ears compare the phases there."""
HIGHEST_HZ = 20000.0
"""Above it (and above 0.45 of a set's sampling rate) a response keeps the level it has there."""
MOST_EQUALIZED_DB = 20.0
"""A set whose mean lies further below its loudest band keeps the rest: that is the end of a loudspeaker's range."""
FEWEST = 64
"""Directions of a set."""

DECODER_ORDER = 3
DECODER_LEAD_S, DECODER_TAPS_S = 64 / 48000, 192 / 48000
"""The decoder's filters have no minimum phase: they begin before the sound arrives."""
HEAD_RADIUS = 0.0875
SPEED_OF_SOUND = 343.0
SHARE = 0.5 ** 0.5
"""Gain of each ear in a mix: a sound from all sides has at both ears together the power it has in stereo."""
POINTS = 2400
"""Directions, evenly over the sphere, at which a head is evaluated for another fit."""

SHIPPED = Path(__file__).parent / "data" / "head_ku100.npz"

_lock = threading.Lock()


@dataclass(frozen=True)
class Head:
    """Both ears (left, right) of a head. An ear's filters have, over all directions, a mean power of 1 at every
    frequency."""

    name: str
    rate: int
    distance: float  # of the measurements (m)
    taps: np.ndarray  # (2, harmonics, taps): the ear's filter for a direction is ``encode(q, ORDER) @ taps[ear]``
    delays: np.ndarray  # (2, harmonics): seconds after the centre of the head

    def filters(self, q: np.ndarray, ear: int) -> np.ndarray:
        """Taps (n, taps) for the directions ``q`` (n, 3). A shorter vector is less of a direction."""
        return self.combined(ambisonics.encode(q, ORDER), ear)

    def combined(self, harmonics: np.ndarray, ear: int) -> np.ndarray:
        """Taps (n, taps) for directions given by their harmonics (n, harmonics)."""
        return kernels.combine(harmonics, self.taps[ear], np.empty((len(harmonics), self.taps.shape[2])))

    def delay(self, q: np.ndarray) -> np.ndarray:
        """Seconds (n, 2) by which each ear hears a direction after the centre of the head."""
        out, delays = np.empty((len(q), 2)), np.ascontiguousarray(self.delays.T)
        for a in range(0, len(q), 8192):
            kernels.combine(ambisonics.encode(q[a:a + 8192], DELAY_ORDER), delays, out[a:a + 8192])
        return out


@dataclass(frozen=True)
class Measured:
    """A set of measurements."""

    name: str
    rate: float
    distance: float
    q: np.ndarray  # (directions, 3)
    ir: np.ndarray  # (directions, 2, samples), left ear first
    delay: np.ndarray  # (directions, 2): seconds before their first sample


# ---------------------------------------------------------------- a sphere of directions


def sphere(n: int) -> np.ndarray:
    """``n`` directions, evenly over the sphere (a Fibonacci lattice)."""
    i = np.arange(n) + 0.5
    y, turn = 1.0 - 2.0 * i / n, math.pi * (1.0 + math.sqrt(5.0)) * i
    across = np.sqrt(1.0 - y * y)
    return np.stack([across * np.cos(turn), y, across * np.sin(turn)], axis=1)


def mirror(order: int) -> np.ndarray:
    """Sign of every harmonic when left and right change places."""
    return np.array([-1.0 if m < 0 else 1.0 for degree in range(order + 1) for m in range(-degree, degree + 1)])


def _shares(q: np.ndarray) -> np.ndarray:
    """The share of the sphere that is nearest to every direction."""
    from scipy.spatial import SphericalVoronoi

    try:
        area = SphericalVoronoi(q).calculate_areas()
    except ValueError as e:
        raise ValueError(f"its directions do not go round the head on all sides ({e})") from None
    return area / area.sum()


def _harmonics_of(q: np.ndarray, share: np.ndarray, values: np.ndarray, order: int, smoothing: float) -> np.ndarray:
    """What ``encode(q, order)`` is to be multiplied by for ``values`` (directions, ...): least squares over the
    sphere, the smoother the larger ``smoothing``."""
    size = ambisonics.diffuse(order)  # to harmonics of the same power
    y = ambisonics.encode(q, order) / size
    degree = np.floor(np.sqrt(np.arange((order + 1) ** 2)))
    weighted = y * share[:, None]
    found = np.linalg.solve(weighted.T @ y + np.diag(smoothing * (degree * (degree + 1.0)) ** 2), weighted.T @ values)
    return found / size.reshape((-1,) + (1,) * (values.ndim - 1))


# ---------------------------------------------------------------- from measurements to a head


def _length(rate: float) -> int:
    """Of the Fourier transforms, 21 ms."""
    return 2 ** math.ceil(math.log2(rate * 1024 / 48000))


def _spectrum(x: np.ndarray, rate: float, f: np.ndarray) -> np.ndarray:
    """Fourier transform of ``x`` (..., samples) at the frequencies ``f``."""
    turn = 2.0 * np.pi / rate * np.outer(np.arange(x.shape[-1]), f)
    return x @ np.cos(turn) - 1j * (x @ np.sin(turn))


def _held(magnitude: np.ndarray, f: np.ndarray, rate: float) -> np.ndarray:
    last = np.searchsorted(f, min(HIGHEST_HZ, 0.45 * rate, f[-1]))
    return np.concatenate([magnitude[..., :last], np.repeat(magnitude[..., last:last + 1], len(f) - last, axis=-1)], axis=-1)


def _minimum_phase(magnitude: np.ndarray) -> np.ndarray:
    """The spectrum of minimum phase with the magnitudes (..., n / 2 + 1): its cepstrum is causal."""
    n = 2 * (magnitude.shape[-1] - 1)
    cepstrum = irfft(np.log(np.maximum(magnitude, 1e-5 * magnitude.max())), n, axis=-1)
    cepstrum[..., 1:n // 2] *= 2.0
    cepstrum[..., n // 2 + 1:] = 0.0
    return np.exp(rfft(cepstrum, axis=-1))


def _filters(magnitude: np.ndarray, rate: int) -> np.ndarray:
    """Taps (..., taps) of minimum phase."""
    taps = int(round(TAPS_S * rate))
    fade = int(FADE * taps)
    h = irfft(_minimum_phase(magnitude), axis=-1)[..., :taps]
    h[..., taps - fade:] *= 0.5 + 0.5 * np.cos(np.pi * (np.arange(fade) + 0.5) / fade)
    return h


def _delays(h: np.ndarray, f: np.ndarray) -> np.ndarray:
    """Seconds by which the spectra ``h`` (..., f) are later than their minimum phase, from ``DELAY_BAND_HZ``."""
    cross = h * _minimum_phase(np.abs(h)).conj()
    band = (f > DELAY_BAND_HZ[0]) & (f < DELAY_BAND_HZ[1])
    weight = np.zeros(len(f))
    weight[band] = np.hanning(band.sum() + 2)[1:-1]
    r = irfft(cross / np.maximum(np.abs(cross), 1e-30) * weight, axis=-1)
    n = r.shape[-1]
    j = r.argmax(axis=-1)
    before, at, after = (np.take_along_axis(r, ((j + k) % n)[..., None], axis=-1)[..., 0] for k in (-1, 0, 1))
    return (j + 0.5 * (before - after) / (before - 2.0 * at + after)) / (2.0 * f[-1])


def fit(measured: Measured, rate: int, symmetric: bool = False) -> Head:
    """A head for the output rate ``rate``. ``symmetric``: both ears are the same, from what was measured at both."""
    n = _length(rate)
    f = np.fft.rfftfreq(n, 1.0 / rate)
    q, at = np.unique(np.round(measured.q / np.linalg.norm(measured.q, axis=1, keepdims=True), 6), axis=0, return_index=True)
    if len(q) < FEWEST:
        raise ValueError(f"it has {len(q)} directions, {FEWEST} are needed")
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    share = _shares(q)
    magnitudes, delays = [], []
    for ear in range(2):
        h = _spectrum(measured.ir[at, ear], measured.rate, f)
        delays.append(_delays(h, f) + measured.delay[at, ear])
        magnitudes.append(_held(np.abs(h), f, measured.rate))
    mean = np.sqrt(0.5 * sum(share @ m ** 2 for m in magnitudes))
    mean = np.maximum(mean, 10.0 ** (-MOST_EQUALIZED_DB / 20.0) * mean.max())
    filters = [_filters(m / mean, rate) for m in magnitudes]
    if symmetric:  # the right ear is a left one with the directions mirrored
        both = np.concatenate([q, q * [-1.0, 1.0, 1.0]])
        shares = np.concatenate([share, share]) / 2.0
        taps = _harmonics_of(both, shares, np.concatenate(filters), ORDER, SMOOTHING)
        delay = _harmonics_of(both, shares, np.concatenate(delays), DELAY_ORDER, DELAY_SMOOTHING)
        taps, delay = _both(taps, delay)
    else:
        taps = np.stack([_harmonics_of(q, share, x, ORDER, SMOOTHING) for x in filters])
        delay = np.stack([_harmonics_of(q, share, x, DELAY_ORDER, DELAY_SMOOTHING) for x in delays])
    # zero: the mean of both ears over the directions in the middle between them
    turn = np.radians(np.arange(0, 360, 5))
    middle = ambisonics.encode(np.stack([0.0 * turn, np.sin(turn), -np.cos(turn)], axis=1), DELAY_ORDER)
    delay[:, 0] -= (middle @ delay.T).mean()
    return Head(measured.name, rate, measured.distance, taps, delay)


def _both(taps: np.ndarray, delays: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The left ear's harmonics, and those of a right ear that is the same."""
    return np.stack([taps, taps * mirror(ORDER)[:, None]]), np.stack([delays, delays * mirror(DELAY_ORDER)])


def at_rate(head: Head, rate: int) -> Head:
    """The same head, with two equal ears, for another output rate."""
    if rate == head.rate:
        return head
    q = sphere(POINTS)
    f = np.fft.rfftfreq(_length(rate), 1.0 / rate)
    magnitude = _held(np.abs(_spectrum(head.filters(q, 0), head.rate, f)), f, head.rate)
    taps = _harmonics_of(q, np.full(POINTS, 1.0 / POINTS), _filters(magnitude, rate), ORDER, 0.0)
    return Head(head.name, rate, head.distance, *_both(taps, head.delays[0]))


# ---------------------------------------------------------------- files


def read_sofa(path: Path) -> Measured:
    """A set of head-related impulse responses in the free field (SOFA convention SimpleFreeFieldHRIR)."""
    try:
        import h5py
    except ImportError:
        raise ValueError("reading a SOFA file needs h5py: pip install 'soundstage[hrtf]'") from None

    def text(value) -> str:
        return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)

    try:
        with h5py.File(path, "r") as file:
            kind = text(file.attrs.get("SOFAConventions", "?"))
            if "Data.IR" not in file or file["Data.IR"].ndim != 3 or file["Data.IR"].shape[1] != 2:
                raise ValueError(f"it holds no impulse responses for two ears (convention {kind})")
            ir = np.asarray(file["Data.IR"], dtype=np.float64)
            rate = float(np.ravel(file["Data.SamplingRate"])[0])
            late = np.broadcast_to(np.asarray(file["Data.Delay"], dtype=np.float64), ir.shape[:2]) / rate \
                if "Data.Delay" in file else np.zeros(ir.shape[:2])
            source = file["SourcePosition"]
            place = np.broadcast_to(np.asarray(source, dtype=np.float64), (len(ir), 3))
            spherical = text(source.attrs.get("Type", "spherical")) == "spherical"
    except (OSError, KeyError) as e:
        raise ValueError(f"it is not a SOFA file ({e})") from None
    if spherical:  # azimuth to the left, elevation, distance
        azimuth, elevation, distance = np.radians(place[:, 0]), np.radians(place[:, 1]), place[:, 2]
        ahead, left, up = np.cos(azimuth) * np.cos(elevation), np.sin(azimuth) * np.cos(elevation), np.sin(elevation)
    else:
        distance = np.linalg.norm(place, axis=1)
        ahead, left, up = place.T / np.maximum(distance, 1e-9)
    far = distance > distance.max() - 0.05  # of several distances the largest
    q = np.stack([-left, up, -ahead], axis=1)
    return Measured(path.name, rate, float(distance.max()), q[far], ir[far], late[far])


def save(head: Head, path: Path) -> None:
    """The left ear of a head with two equal ones."""
    np.savez_compressed(path, name=head.name, rate=head.rate, distance=head.distance,
                        taps=head.taps[0].astype(np.float32), delays=head.delays[0].astype(np.float32))


def head(spec: str | None, rate: int) -> Head:
    """The head in a SOFA file, or the one that comes with SoundStage (None)."""
    with _lock:  # several sources may ask for it at once
        return _head(spec, rate)


@functools.lru_cache(maxsize=2)
def _head(spec: str | None, rate: int) -> Head:
    if spec is None:
        with np.load(SHIPPED) as file:
            taps, delays = _both(file["taps"].astype(np.float64), file["delays"].astype(np.float64))
            return at_rate(Head(str(file["name"]), int(file["rate"]), float(file["distance"]), taps, delays), rate)
    path = Path(spec).expanduser()
    if not path.is_file():
        raise ValueError(f"hrtf: no such file: {path}")
    try:
        return fit(read_sofa(path), rate)
    except ValueError as e:
        raise ValueError(f"hrtf: {path} cannot be used: {e}") from None


# ---------------------------------------------------------------- one source


class EarStage:
    """Reception-side stage: the filters of one ear for the directions ``q`` (points, 3) of a path, computed as they are
    needed and interpolated from one control point to the next."""

    def __init__(self, head: Head, ear: int, grid, q: np.ndarray, jumps=None, harmonics=None):
        """``harmonics(first, stop)``: those of the directions between two control points, if they are at hand."""
        self.head, self.ear, self.grid, self.q, self.jumps = head, ear, grid, q, jumps
        self.harmonics = harmonics or (lambda first, stop: ambisonics.encode(q[first:stop], ORDER))
        self.state = np.zeros(head.taps.shape[2] - 1)

    def process(self, x: np.ndarray, a: int, b: int) -> np.ndarray:
        """Output samples [a, b)."""
        part = self.grid.between(a, b)
        filters = self.head.combined(self.harmonics(part.start, part.stop), self.ear)
        return self.grid.convolve(x, filters, part.start, a, self.state, self.jumps)

    def power_response(self, freqs_hz: np.ndarray, idx: np.ndarray) -> np.ndarray:
        """Power gains at control points ``idx``."""
        f = np.minimum(np.asarray(freqs_hz, dtype=np.float64), 0.49 * self.head.rate)
        return np.abs(_spectrum(self.head.filters(self.q[idx], self.ear), self.head.rate, f)) ** 2

    def held(self, index: int) -> EarStage:
        """A copy with the direction frozen at a control index and the current state (crossfades)."""
        copy = EarStage(self.head, self.ear, self.grid, np.broadcast_to(self.q[index], self.q.shape))
        copy.state = self.state.copy()
        return copy


# ---------------------------------------------------------------- ambisonics to two ears


@dataclass(frozen=True)
class Decoder:
    order: int
    taps: np.ndarray  # (channels, taps, 2)
    lead: int  # samples by which the filters begin before the sound

    def whole(self, x: np.ndarray) -> np.ndarray:
        """Two ears (n, 2) from ambisonics (n, channels), at the same time."""
        return Ears(self).process(np.concatenate([x, np.zeros((self.lead, x.shape[1]))]))[self.lead:]


def decoder(head: Head, order: int = DECODER_ORDER, cutoff_hz: float | None = None) -> Decoder:
    """Filters from the ambisonic channels to the ears of ``head``: least squares over all directions, below
    ``cutoff_hz`` of the spectra, above it of their magnitudes, with an octave in between. A sound from all sides keeps
    its power at every frequency, half of it at each ear."""
    rate, n = head.rate, _length(head.rate)
    if cutoff_hz is None:  # as far as an order describes the sound at the ears
        cutoff_hz = order * SPEED_OF_SOUND / (2.0 * math.pi * HEAD_RADIUS)
    f = np.fft.rfftfreq(n, 1.0 / rate)
    share = np.clip(np.log2(np.maximum(f, 1.0) / cutoff_hz) + 0.5, 0.0, 1.0)
    q = sphere(POINTS)
    size = ambisonics.diffuse(order)
    y = ambisonics.encode(q, order) / size
    inverse = np.linalg.solve(y.T @ y, y.T)
    late, out = head.delay(q), []
    for ear in range(2):
        wanted = rfft(head.filters(q, ear), n, axis=1) * np.exp(-2j * np.pi * late[:, ear, None] * f)
        found = inverse @ wanted
        for k in np.flatnonzero(share):
            before = y @ found[:, k - 1]
            free = inverse @ (np.abs(wanted[:, k]) * before / np.maximum(np.abs(before), 1e-30))
            found[:, k] = (1.0 - share[k]) * found[:, k] + share[k] * free
        found *= np.sqrt((np.abs(wanted) ** 2).mean(axis=0) / (np.abs(found) ** 2).sum(axis=0))
        out.append(irfft(SHARE * found, n, axis=1) / size[:, None])
    lead, taps = int(round(DECODER_LEAD_S * rate)), int(round(DECODER_TAPS_S * rate))
    h = np.roll(np.stack(out, axis=2), lead, axis=1)[:, :taps]
    for part, ends in ((lead // 4, slice(None, lead // 4)), (lead // 2, slice(-1, -1 - lead // 2, -1))):
        h[:, ends] *= (0.5 - 0.5 * np.cos(np.pi * (np.arange(part) + 0.5) / part))[:, None]
    return Decoder(order, h, lead)


@functools.lru_cache(maxsize=2)
def _decoder(spec: str | None, rate: int, order: int) -> Decoder:
    return decoder(_head(spec, rate), order)


def decoder_for(spec: str | None, rate: int, order: int = DECODER_ORDER) -> Decoder:
    with _lock:
        return _decoder(spec, rate, order)


class Ears:
    """A decoder at work, chunk by chunk (overlap-add with a tail). What it returns is ``lead`` samples late."""

    def __init__(self, decoder: Decoder):
        taps = decoder.taps.shape[1]
        self.size = next_fast_len(16 * taps, real=True)
        self.step = self.size - taps + 1
        self.response = rfft(decoder.taps, self.size, axis=1).transpose(1, 0, 2)  # (frequencies, channels, 2)
        self.tail = np.zeros((taps - 1, 2))

    def process(self, x: np.ndarray) -> np.ndarray:
        n = len(x)
        out = np.zeros((n + len(self.tail), 2))
        out[:len(self.tail)] = self.tail
        for a in range(0, n, self.step):
            part = x[a:a + self.step]
            if part.any():
                y = irfft(np.einsum("fc,fce->fe", rfft(part, self.size, axis=0), self.response), self.size, axis=0)
                b = min(a + self.size, len(out))
                out[a:b] += y[:b - a]
        self.tail = out[n:].copy()
        return out[:n]
