"""Reverb: environment impulse responses and the send bus.

- Presets: the EFX reverb presets (I3DL2/EAX parameter sets, ``soundstage/presets.py``), from which a
  impulse response is synthesized: sparse early reflections, then a late tail of
  exponentially decaying noise whose decay time follows the preset's low/mid/high decay times over
  frequency (Moorer: decaying noise is a natural late reverberation; high frequencies decay
  faster), in complementary 1/3-octave bands. Low diffusion gives a sparse ("velvet") tail. Left
  and right use independent noise (decorrelated); in ambisonics and in surround every reflection has a direction, and
  the tail comes from all sides alike. Each section's energy is set by the preset's gains; ``gain_hf``/``gain_lf`` shelve the whole
  response. Seeded from the preset name: renders are reproducible (NFR-2).
- Files: a WAV/FLAC impulse response, resampled to the output rate, used as recorded.
- For the ears of a head (``engine/hrtf.py``) presets and AmbiX files are decoded from ambisonics once, as
  impulse responses; what reaches the two ears is then as different as in a sound field from all sides.
- ``ReverbBus``: the sum of all sources' sends is convolved once per chunk (FFT overlap-add); the
  tail carries over to the next chunk, so chunked output equals one long convolution.
- ``SendLaw``: how much of a source goes to the reverb. Its sound power (its level 1 m away, however
  large its reference distance) times the environment's level, given by the distance at which reverb and
  direct sound are equally loud: the critical distance of the place, and for a mix 10 dB less reverb
  than there. Over distance: the EFX room rolloff (normally 0:
  constant), times the revised theory of Barron and Lee within the listener's space (the reverberation
  a source excites has decayed by 60 dB per c T60 of distance by the time its direct sound arrives),
  and spherical spreading beyond it (sound from outside reaches the listener's space as it reaches
  the listener).

Model and choices: research/models/reverb.md; spec: docs/spec/signal-model.md#reverb.
"""

from __future__ import annotations

import functools
import hashlib
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.fft import next_fast_len
from scipy.signal import oaconvolve, sosfilt

from soundstage.engine import ambisonics, hrtf, surround
from soundstage.engine.layout import STEREO, Layout, ambisonic
from soundstage.engine.signals import resample
from soundstage.presets import OPEN_AIR, is_file, preset

MAX_SECONDS = 15.0
SPEED_OF_SOUND = 343.0
MID_BAND_HZ = (500.0, 2000.0)
"""Where levels and decay times of reverberation are compared: both are given for mid frequencies."""
CALIBRATION_RATE = 48000
"""Rate at which the presets' gains are read: the synthesis spreads their energy over all frequencies up
to half the output rate, so at another rate the same gains would mean another mid-frequency level."""
OPEN_AIR_DISTANCE = 2.5
"""Critical distance of the open-air presets, as a multiple of what their gains give: measured outdoor
places are this much drier against them than measured rooms are against the room presets (E25)."""
MIX_DB = 10.0
"""How far below its level in the place itself the presets' reverberation is mixed: a choice made by ear, on
films (E25), not a measurement. Through the ears of a measured head it keeps its level: there the room is what
brings a sound out of the listener's head (E36)."""


def decay_times(p: dict) -> tuple[float, float, float]:
    """Low, mid and high band decay times (s) of a preset, with EFX's HF limit from air absorption."""
    t_mid = p["decay_time"]
    t_lf = t_mid * p["decay_lf_ratio"]
    t_hf = t_mid * p["decay_hf_ratio"]
    if p.get("decay_hf_limit") and p["air_absorption_gain_hf"] < 1.0:
        db_per_m = -20.0 * math.log10(p["air_absorption_gain_hf"])
        t_hf = min(t_hf, 60.0 / (db_per_m * SPEED_OF_SOUND))
    return t_lf, t_mid, t_hf


def _shelf_sos(freq: float, gain: float, rate: int, high: bool) -> np.ndarray:
    """First-order shelf (bilinear) with ``gain`` above (high) or below (low) ``freq``."""
    k = math.tan(math.pi * min(freq, 0.45 * rate) / rate)
    if high:  # H(s) = (g s + w) / (s + w)
        b0, b1 = gain + k, k - gain
    else:  # H(s) = (s + g w) / (s + w)
        b0, b1 = 1.0 + gain * k, gain * k - 1.0
    a0, a1 = 1.0 + k, k - 1.0
    return np.array([[b0 / a0, b1 / a0, 0.0, 1.0, a1 / a0, 0.0]])


BANDS_PER_OCTAVE = 3
LOWEST_BAND_HZ = 20.0


def decay_curve(f: np.ndarray, p: dict) -> np.ndarray:
    """Decay time T60(f): the preset's low, mid and high decay times, blended in decay *rate* with
    steep (4th-order) transitions at ``lf_reference`` and ``hf_reference``."""
    t_lf, t_mid, t_hf = decay_times(p)
    fl = np.maximum(f, 1.0)
    low = 1.0 / (1.0 + (fl / p["lf_reference"]) ** 4)
    high = (fl / p["hf_reference"]) ** 4 / (1.0 + (fl / p["hf_reference"]) ** 4)
    rate = 1.0 / t_mid + (1.0 / t_lf - 1.0 / t_mid) * low + (1.0 / t_hf - 1.0 / t_mid) * high
    return 1.0 / rate


def _decaying(noise: np.ndarray, p: dict, rate: int) -> np.ndarray:
    """Apply the frequency-dependent exponential decay to ``noise``: complementary 1/3-octave bands
    (raised-cosine crossfades between neighbouring centres on a log-frequency axis, summing to 1,
    applied in one FFT over the whole signal), each times the decay of T60 at its centre."""
    n = len(noise)
    spec = np.fft.rfft(noise)
    f = np.fft.rfftfreq(n, 1.0 / rate)
    x = np.log2(np.maximum(f, LOWEST_BAND_HZ / 2) / LOWEST_BAND_HZ) * BANDS_PER_OCTAVE  # band-index axis
    count = int(x[-1]) + 1
    t60 = decay_curve(LOWEST_BAND_HZ * 2.0 ** (np.arange(count) / BANDS_PER_OCTAVE), p)
    t = np.arange(n) / rate
    out = np.zeros(n)
    band = np.zeros_like(spec)
    for k in range(count):
        a = 0 if k == 0 else int(np.searchsorted(x, k - 1, side="right"))
        b = len(x) if k == count - 1 else int(np.searchsorted(x, k + 1))
        band[:] = 0.0
        w = 0.5 + 0.5 * np.cos(np.pi * np.clip(x[a:b] - k, -1.0, 1.0))
        if k == 0:
            w[x[a:b] < 0] = 1.0
        if k == count - 1:
            w[x[a:b] > k] = 1.0
        band[a:b] = spec[a:b] * w
        out += np.fft.irfft(band, n) * np.exp(-3.0 * math.log(10.0) * t / t60[k])
    return out


def _diffuse(layout: Layout) -> np.ndarray:
    """Amplitude of every channel in a sound from all sides, as loud as a source of level 1."""
    return surround.diffuse(layout) if layout.order is None else ambisonics.diffuse(layout.order)


def _placed(towards: np.ndarray, layout: Layout) -> np.ndarray:
    """Gains (n, channels) of sounds from the directions ``towards`` (n, 3)."""
    return surround.gains(towards, layout) if layout.order is None else ambisonics.encode(towards, layout.order)


def synthesize(p: dict, rate: int, seed: int, layout: Layout = STEREO) -> np.ndarray:
    """Impulse response (n, channels) for EFX preset parameters ``p``. The channels that make up the loudness have
    together the energy of a stereo one."""
    rng = np.random.default_rng(seed)
    t_lf, t_mid, t_hf = decay_times(p)
    late_start = p["reflections_delay"] + p["late_reverb_delay"]
    n = int(min(late_start + 1.1 * max(t_lf, t_mid, t_hf), MAX_SECONDS) * rate)
    ir = np.zeros((n, layout.count))
    strength = np.ones(2) if layout == STEREO else math.sqrt(2.0) * _diffuse(layout)

    # early reflections: sparse taps between the first reflection and the start of the late tail
    e0 = int(p["reflections_delay"] * rate)
    e1 = max(int(late_start * rate), e0 + int(0.01 * rate))
    taps = int(round(8 + 16 * p["density"]))
    for ch in range(2):
        pos = np.sort(rng.integers(e0, min(e1, n - 1), taps))
        amp = rng.choice([-1.0, 1.0], taps) * np.exp(-3.0 * (pos - e0) / max(e1 - e0, 1))
        early = np.zeros(n)
        np.add.at(early, pos, amp)
        level = p["gain"] * p["reflections_gain"] / math.sqrt(np.sum(early ** 2))
        if layout == STEREO:
            early *= level
            ir[:, ch] += early
        else:
            towards = rng.standard_normal((taps, 3))
            towards /= np.linalg.norm(towards, axis=1, keepdims=True)
            np.add.at(ir, pos, level * amp[:, None] * _placed(towards, layout))

    # late tail: decaying noise per band; sparse (velvet) when diffusion is low
    l0 = int(late_start * rate)
    m = n - l0
    density = 300.0 + 3700.0 * p["diffusion"] ** 2  # pulses per second
    ramp = int(0.005 * rate)
    def excitation(length: int) -> np.ndarray:
        if p["diffusion"] >= 0.99:
            return rng.standard_normal(length)
        period = rate / density  # velvet noise: one +-1 pulse per period
        noise = np.zeros(length)
        idx = (np.arange(0, length, period) + rng.uniform(0, period, int(np.ceil(length / period)))).astype(int)
        idx = idx[idx < length]
        noise[idx] = rng.choice([-1.0, 1.0], len(idx))
        return noise

    for ch, share in enumerate(strength):
        if share == 0.0:
            continue
        late = _decaying(excitation(next_fast_len(m, real=True)), p, rate)[:m]
        late[:ramp] *= np.linspace(0.0, 1.0, ramp)  # no click at the onset
        late *= share * p["gain"] * p["late_reverb_gain"] / math.sqrt(np.sum(late ** 2))
        ir[l0:, ch] += late

    if p["gain_hf"] != 1.0:
        ir = sosfilt(_shelf_sos(p["hf_reference"], p["gain_hf"], rate, high=True), ir, axis=0)
    if p["gain_lf"] != 1.0:
        ir = sosfilt(_shelf_sos(p["lf_reference"], p["gain_lf"], rate, high=False), ir, axis=0)
    return ir


def mid_band_energy(ir: np.ndarray, rate: int) -> float:
    """Energy of an impulse response in ``MID_BAND_HZ``, its channels together, as a multiple of a unit
    impulse's: how much louder than the direct sound of a source in the middle it is, in power."""
    spectrum = np.abs(np.fft.rfft(ir, axis=0)) ** 2
    f = np.fft.rfftfreq(len(ir), 1.0 / rate)
    band = (f >= MID_BAND_HZ[0]) & (f <= MID_BAND_HZ[1])
    return float(spectrum.sum(axis=1)[band].mean()) if band.any() else 0.0


def critical_distance(name: str) -> float:
    """Distance (m) at which the reverberation of a preset is as loud as the direct sound at mid
    frequencies, in the classical diffuse field. From the preset's gains: the energy that ``synthesize``
    gives its impulse response, in closed form, for a source as loud as its sample at 1 m."""
    p = preset(name)
    f = np.linspace(0.0, 0.5 * CALIBRATION_RATE, 4801)
    t60 = decay_curve(f, p)  # white noise that decays with T60(f) has an energy per hertz proportional to it
    density = p["reflections_gain"] ** 2 + p["late_reverb_gain"] ** 2 * t60 / t60.mean()
    for reference, gain, above in ((p["hf_reference"], p["gain_hf"], True), (p["lf_reference"], p["gain_lf"], False)):
        r2 = (f / reference) ** 2
        density = density * ((gain ** 2 * r2 + 1.0) / (r2 + 1.0) if above else (r2 + gain ** 2) / (r2 + 1.0))
    band = (f >= MID_BAND_HZ[0]) & (f <= MID_BAND_HZ[1])
    distance = 1.0 / math.sqrt(2.0 * p["gain"] ** 2 * density[band].mean())
    return distance * (OPEN_AIR_DISTANCE if name.lower() in OPEN_AIR else 1.0)


def mix_distance(name: str) -> float:
    """Distance (m) at which the reverberation of a preset is as loud as the direct sound in a mix, except in one for
    headphones alone."""
    return critical_distance(name) * 10.0 ** (MIX_DB / 20.0)


def seed_for(name: str) -> int:
    return int.from_bytes(hashlib.sha256(f"reverb:{name}".encode()).digest()[:8], "little")


@dataclass
class Environment:
    name: str  # preset name or file path
    ir: np.ndarray  # (n, channels) at the output rate
    room_rolloff: float  # rolloff factor of the send with distance (EFX room rolloff)
    decay_s: float | None = None  # mid-frequency T60 (preset decay time, or measured on a file)
    critical_m: float | None = None  # where it is as loud as the direct sound; None: the level of the file as it is
    layout: Layout = STEREO


LN1000 = 3.0 * math.log(10.0)
"""Amplitude decay of a 60 dB reverberation, in nepers."""


@dataclass(frozen=True)
class SendLaw:
    """The reverb send's gain of a source: ``room law (EFX) x power x level x factor``.

    With ``by_power`` a source excites the environment as strongly as a point source would whose direct
    sound arrives as loud as this one's: its reference distance, or its distance where it is nearer than
    that and its direct sound does not grow any more. Direct sound and reverberation then balance by the
    distance alone. Without, the power is 1 and they balance at each source's own reference distance.

    With a decay time the factor over distance is ``exp(-ln(1000) d / (c T))`` up to the radius R (Barron
    and Lee: the reflected energy a source excites decays from its emission on, and reaches a listener at
    d only after d / c) and ``factor(R) R / d`` beyond (spherical spreading into the listener's space). The
    default R, c T / ln(1000), is where both fall equally fast per log distance: the law is smooth there."""

    room_rolloff: float
    decay_s: float | None = None  # None: the EFX law alone
    radius_m: float | None = None
    speed_of_sound: float = SPEED_OF_SOUND
    by_power: bool = False
    critical_m: float | None = None  # with by_power: where reverberation and direct sound are equally loud
    level: float = 1.0  # what brings the impulse response there

    def reference(self, params: dict) -> float:
        """The reference distance of a source as ``gain`` takes it (``params``: its parameters)."""
        falls = params["distance_model"] != "none" and params["rolloff"] > 0.0
        return params["ref_distance"] if self.by_power and falls else 0.0

    def gain(self, distance: np.ndarray, reference: float | np.ndarray) -> np.ndarray:
        """The gain without the room law. ``reference`` 0: a power of 1."""
        power = np.where(np.asarray(reference) > 0.0, np.minimum(reference, distance), 1.0)
        return self.level * power * self.factor(distance)

    @property
    def radius(self) -> float | None:
        if self.decay_s is None:
            return None
        return self.radius_m if self.radius_m is not None else self.speed_of_sound * self.decay_s / LN1000

    def factor(self, distance: np.ndarray) -> np.ndarray:
        d = np.maximum(np.asarray(distance, dtype=np.float64), 0.0)
        if self.decay_s is None:
            return np.ones_like(d)
        k = LN1000 / (self.speed_of_sound * self.decay_s)
        r = self.radius
        return np.where(d <= r, np.exp(-k * d), math.exp(-k * r) * r / np.maximum(d, 1e-9))


def send_law(env: Environment | None, settings: dict) -> SendLaw | None:
    """The send law of a render (None without a reverb)."""
    if env is None:
        return None
    law = settings["reverb_send_law"]
    decay, c = env.decay_s if law != "efx" else None, float(settings["speed_of_sound"])
    if law != "power":
        return SendLaw(env.room_rolloff, decay, settings["reverb_radius_m"], c)
    level, critical = 1.0, settings["reverb_critical_m"] or env.critical_m
    if critical is not None:
        level = 1.0 / (critical * math.sqrt(max(mid_band_energy(env.layout.heard(env.ir), settings["sample_rate"]), 1e-12)))
    return SendLaw(env.room_rolloff, decay, settings["reverb_radius_m"], c, True, critical, level)


@functools.lru_cache(maxsize=4)
def _synthesized(name: str, rate: int, layout: Layout) -> np.ndarray:
    return synthesize(preset(name), rate, seed_for(name), layout)


def _is_ambix(data: np.ndarray) -> bool:
    return data.shape[1] in [(n + 1) ** 2 for n in range(1, ambisonics.MAX_ORDER + 1)]


def _recorded(data: np.ndarray, layout: Layout) -> np.ndarray:
    """A recorded impulse response (n, any number of channels) in the channels of the output. Ambisonics takes a file in
    AmbiX as it is, whatever its order, and a stereo one as from the left and the right. Surround takes a file with its
    own channels as it is, plays one in AmbiX on its loudspeakers, and a stereo one on those in front."""
    if layout.azimuths:
        if data.shape[1] == layout.count:
            return data
        if _is_ambix(data):
            return data @ surround.decoder(math.isqrt(data.shape[1]) - 1, layout)
    if layout.order is not None and _is_ambix(data):
        out = np.zeros((len(data), layout.count))
        out[:, : data.shape[1]] = data[:, : layout.count]
        return out
    mono = data.shape[1] == 1
    data = np.repeat(data, 2, axis=1) if mono else data[:, :2]
    if layout.azimuths:
        return surround.bed(data, layout)
    if layout.order is None:
        return data
    return ambisonics.bed(data, layout.order) * (math.sqrt(0.5) if mono else 1.0)  # as loud as in stereo


def environment(spec: str, rate: int, room_rolloff: float | None = None, layout: Layout = STEREO,
                decoder: hrtf.Decoder | None = None) -> Environment:
    """A preset name (``hangar``, ``city``, ``spacestation_hall`` ...) or an impulse-response file. ``decoder``: makes
    the channels of the output from ambisonics."""
    bus = layout if decoder is None else ambisonic(decoder.order)
    if is_file(spec):
        import soundfile as sf

        path = Path(spec).expanduser()
        try:
            data, file_rate = sf.read(str(path), dtype="float64", always_2d=True)
        except sf.LibsndfileError as e:
            raise ValueError(f"reverb: impulse response {path} not readable: {e.error_string}") from None
        decoded = decoder is not None and _is_ambix(data)
        data = _recorded(data, bus if decoded else layout)
        if file_rate != rate:
            data = resample(data, file_rate, rate)
        if decoded:
            data = decoder.whole(data)
        try:
            decay = rt60(layout.heard(data), rate, band=MID_BAND_HZ)
        except (ValueError, TypeError, np.linalg.LinAlgError):  # too short or no decay to measure
            decay = math.nan
        return Environment(str(path), np.ascontiguousarray(data), 0.0 if room_rolloff is None else room_rolloff,
                           decay if math.isfinite(decay) and decay > 0 else None, layout=layout)
    name = spec.lower()
    p = preset(name)
    ir = _synthesized(name, rate, bus)
    if decoder is not None:
        ir = decoder.whole(ir)
    return Environment(name, ir, p["room_rolloff_factor"] if room_rolloff is None else room_rolloff,
                       decay_times(p)[1], mix_distance(name) if decoder is None else critical_distance(name), layout)


class ReverbBus:
    """Convolves the summed mono send with every channel of the IR, chunk by chunk (overlap-add with a tail)."""

    def __init__(self, env: Environment):
        self.ir = env.ir
        self.tail = np.zeros((len(env.ir) - 1, env.ir.shape[1]))

    def process(self, send: np.ndarray) -> np.ndarray:
        n = len(send)
        if not np.any(send) and not np.any(self.tail):
            return np.zeros((n, self.ir.shape[1]))
        full = oaconvolve(send[:, None], self.ir, axes=0)  # (n + len(ir) - 1, channels)
        full[: len(self.tail)] += self.tail
        out = full[:n].copy()
        rest = full[n:]
        self.tail = np.zeros_like(self.tail)
        self.tail[: len(rest)] = rest
        return out


def rt60(ir: np.ndarray, rate: int, band: tuple[float, float] | None = None) -> float:
    """Reverberation time from Schroeder backward integration (T30 fit, -5 to -35 dB), mono sum."""
    x = ir.sum(axis=1) if ir.ndim == 2 else ir
    if band is not None:
        from scipy.signal import butter, sosfiltfilt

        x = sosfiltfilt(butter(4, band, btype="bandpass", fs=rate, output="sos"), x)
    edc = np.cumsum((x ** 2)[::-1])[::-1]
    edc_db = 10 * np.log10(edc / edc[0] + 1e-30)
    i5, i35 = int(np.argmax(edc_db <= -5)), int(np.argmax(edc_db <= -35))
    t = np.arange(len(x)) / rate
    slope = np.polyfit(t[i5:i35], edc_db[i5:i35], 1)[0]
    return -60.0 / slope


def expected_rt60(p: dict, rate: int, band: tuple[float, float]) -> float:
    """The T30 that ``rt60`` should measure in ``band`` on an impulse response of preset ``p``: the
    energy decay of white noise with decay time ``decay_curve(f)``, weighted by the band filter."""
    from scipy.signal import butter, sosfreqz

    f = np.linspace(max(1.0, band[0] / 4), min(band[1] * 4, 0.5 * rate - 1), 800)
    _, h = sosfreqz(butter(4, band, btype="bandpass", fs=rate, output="sos"), worN=f, fs=rate)
    weight = np.abs(h) ** 4 * np.gradient(f)  # filtered forward and backward: |H|^4 in power
    t60 = decay_curve(f, p)
    k = 6.0 * math.log(10.0) / t60  # energy decay rate
    t = np.linspace(0.0, 3.0 * t60.max(), 600)  # within 0.3 % of a 5x finer grid
    edc = (weight * np.exp(-np.outer(t, k)) / k).sum(axis=1)
    edc_db = 10 * np.log10(edc / edc[0])
    i5, i35 = int(np.argmax(edc_db <= -5)), int(np.argmax(edc_db <= -35))
    return -60.0 / np.polyfit(t[i5:i35], edc_db[i5:i35], 1)[0]
