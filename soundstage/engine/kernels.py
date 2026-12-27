"""Per-sample kernels (numba) and their reference implementations.

Everything that loops over samples lives here (ADR 0002, ADR 0009): fractional-delay reads and
recursive filters with per-sample parameters. Each kernel is ``numba.njit(cache=True, nogil=True)``
so source renderers can run in threads, and has a plain numpy/Python reference (``ref_*``) written
independently, which the tests compare against. No fastmath: results must be bit-identical between
runs (NFR-2).

Read kernels take a buffer and fractional positions in buffer samples; samples outside the buffer
count as zero. Filter kernels update their ``state`` array in place, so calling them chunk by chunk
equals one call over the whole signal.

Spec: docs/spec/signal-model.md (fractional-delay read, filters).
"""

from __future__ import annotations

import functools
import math

import numba
import numpy as np

_jit = numba.njit(cache=True, nogil=True)

# Niemitalo, "Polynomial Interpolators for High-Quality Resampling of Oversampled Audio" (2001):
# optimal 2x, 6-point, 5th-order, z-form. Rows c0..c5; columns pair (y[1], y[0]), (y[2], y[-1]),
# (y[3], y[-2]); even rows use sums, odd rows differences of the pair.
OPT2X_6P5O = np.array([
    [0.40513396007145713, 0.09251794438424393, 0.00234806603570670],
    [0.28342806338906690, 0.21703277024054901, 0.01309294748731515],
    [-0.191337682540351941, 0.16187844487943592, 0.02946017143111912],
    [-0.16471626190554542, -0.00154547203542499, 0.03399271444851909],
    [0.03845798729588149, -0.05712936104242644, 0.01866750929921070],
    [0.04317950185225609, -0.01802814255926417, 0.00152170021558204],
])

OPT2X_PREEMPHASIS_TAPS = 63
"""The optimal-2x polynomial assumes its passband droop (-0.3 dB at 5 kHz, -1.2 dB at 10 kHz, -4.9 dB at
20 kHz for 48 kHz audio) is corrected by a pre-emphasis in the oversampling stage; 63 taps bring the
read error below -90 dB up to 18 kHz (research/experiments/E04-preemphasis.md)."""

SINC_ZERO_CROSSINGS = 16
SINC_TABLE_PER_CROSSING = 512
SINC_KAISER_BETA = 9.0
SINC_CUTOFF = 0.92  # of the Nyquist frequency of the output, at rate <= 1


@_jit
def _at(buf, k):
    if k < 0 or k >= buf.shape[0]:
        return 0.0
    return buf[k]


@_jit
def _optimal2x_at(buf, p, c):
    k = math.floor(p)
    z = p - k - 0.5
    ym2, ym1, y0 = _at(buf, k - 2), _at(buf, k - 1), _at(buf, k)
    y1, y2, y3 = _at(buf, k + 1), _at(buf, k + 2), _at(buf, k + 3)
    e1, o1 = y1 + y0, y1 - y0
    e2, o2 = y2 + ym1, y2 - ym1
    e3, o3 = y3 + ym2, y3 - ym2
    c0 = e1 * c[0, 0] + e2 * c[0, 1] + e3 * c[0, 2]
    c1 = o1 * c[1, 0] + o2 * c[1, 1] + o3 * c[1, 2]
    c2 = e1 * c[2, 0] + e2 * c[2, 1] + e3 * c[2, 2]
    c3 = o1 * c[3, 0] + o2 * c[3, 1] + o3 * c[3, 2]
    c4 = e1 * c[4, 0] + e2 * c[4, 1] + e3 * c[4, 2]
    c5 = o1 * c[5, 0] + o2 * c[5, 1] + o3 * c[5, 2]
    return ((((c5 * z + c4) * z + c3) * z + c2) * z + c1) * z + c0


@_jit
def _optimal2x_inside(buf, p, c):
    """``_optimal2x_at`` for positions with all six taps inside the buffer (no bounds checks)."""
    k = int(math.floor(p))
    z = p - k - 0.5
    ym2, ym1, y0, y1, y2, y3 = buf[k - 2], buf[k - 1], buf[k], buf[k + 1], buf[k + 2], buf[k + 3]
    e1, o1 = y1 + y0, y1 - y0
    e2, o2 = y2 + ym1, y2 - ym1
    e3, o3 = y3 + ym2, y3 - ym2
    c0 = e1 * c[0, 0] + e2 * c[0, 1] + e3 * c[0, 2]
    c1 = o1 * c[1, 0] + o2 * c[1, 1] + o3 * c[1, 2]
    c2 = e1 * c[2, 0] + e2 * c[2, 1] + e3 * c[2, 2]
    c3 = o1 * c[3, 0] + o2 * c[3, 1] + o3 * c[3, 2]
    c4 = e1 * c[4, 0] + e2 * c[4, 1] + e3 * c[4, 2]
    c5 = o1 * c[5, 0] + o2 * c[5, 1] + o3 * c[5, 2]
    return ((((c5 * z + c4) * z + c3) * z + c2) * z + c1) * z + c0


@_jit
def read_optimal2x(buf, pos, out):
    """6-point, 5th-order optimal-2x polynomial read of a 2x-oversampled buffer."""
    c = OPT2X_6P5O
    for i in range(pos.shape[0]):
        out[i] = _optimal2x_at(buf, pos[i], c)
    return out


@_jit
def _far_range(buf, period, offset, origin, pitch, phase, e_ctl, g, pan, every, gs, lo, wts, frac, n_bands, ctl_start,
               step, a, buses, sends, used, peaks, bus, w_start, w_step, sbus, s_start, s_step, v, dv, xs):
    """One far voice (see ``far_mix``)."""
    c = OPT2X_6P5O
    count = e_ctl.shape[0]
    channels = pan.shape[1]
    i, n = 0, buses.shape[1]
    while i < n:
        k = min(max(int(math.floor((a + i - ctl_start) / step)), 0), count - 2)
        end = min(n, ctl_start + (k + 1) * step - a)
        if end <= i:
            end = n
        # the buses this interval touches: two bands x (open, occluded) at each end, merged
        m = 0
        for side in range(2):
            kk = k + side
            for q in range(4):
                bb = lo[kk] + (q & 1) + (n_bands if q >= 2 else 0)
                wv = wts[kk, q]
                found = -1
                for r in range(m):
                    if bus[r] == bb:
                        found = r
                if found < 0:
                    bus[m] = bb
                    w_start[m] = 0.0
                    w_step[m] = 0.0
                    found = m
                    m += 1
                if side == 0:
                    w_start[found] += wv
                else:
                    w_step[found] += wv  # end value for now
        mm = 0
        for r in range(m):
            if w_start[r] != 0.0 or w_step[r] != 0.0:
                bus[mm], w_start[mm], w_step[mm] = bus[r], w_start[r], w_step[r]
                mm += 1
        m = mm
        # the send: two bands at each end, merged likewise
        ms = 0
        if gs[k] != 0.0 or gs[k + 1] != 0.0:
            for side in range(2):
                kk = k + side
                gv = gs[kk]
                for q in range(2):
                    bb = lo[kk] + q
                    wv = gv * (frac[kk] if q == 1 else 1.0 - frac[kk])
                    found = -1
                    for r in range(ms):
                        if sbus[r] == bb:
                            found = r
                    if found < 0:
                        sbus[ms] = bb
                        s_start[ms] = 0.0
                        s_step[ms] = 0.0
                        found = ms
                        ms += 1
                    if side == 0:
                        s_start[found] += wv
                    else:
                        s_step[found] += wv
        if m == 0 and ms == 0:
            i = end
            continue
        f0 = (a + i - ctl_start) / step - k
        inv = 1.0 / step
        for r in range(m):
            used[bus[r]] = True
            w_end = w_step[r]
            w_step[r] = (w_end - w_start[r]) * inv
            w_start[r] = w_start[r] + (w_end - w_start[r]) * f0
        for r in range(ms):
            used[2 * n_bands + sbus[r]] = True
            w_end = s_step[r]
            s_step[r] = (w_end - s_start[r]) * inv
            s_start[r] = s_start[r] + (w_end - s_start[r]) * f0
        de = (e_ctl[k + 1] - e_ctl[k]) * inv
        e = e_ctl[k] + (e_ctl[k + 1] - e_ctl[k]) * f0
        q, q1 = k // every, (k + 1) // every
        h, h1 = (k - q * every) / every, (k + 1 - q1 * every) / every
        for ch in range(channels):
            start = g[k] * (pan[q, ch] + (pan[q + 1, ch] - pan[q, ch]) * h if h > 0.0 else pan[q, ch])
            stop = g[k + 1] * (pan[q1, ch] + (pan[q1 + 1, ch] - pan[q1, ch]) * h1 if h1 > 0.0 else pan[q1, ch])
            dv[ch] = (stop - start) * inv
            v[ch] = start + (stop - start) * f0
        u = (e - origin) * pitch + phase
        du = de * pitch
        if period > 0:
            u = u - period * math.floor(u / period)
        peak = peaks[k]
        size = buf.shape[0]
        for j in range(i, end):
            if period > 0:
                x = _optimal2x_inside(buf, u + offset, c)  # the padding keeps every tap inside
            elif 2.0 <= u < size - 4.0:
                x = _optimal2x_inside(buf, u, c)
            elif -4.0 < u < size + 3.0:
                x = _optimal2x_at(buf, u, c)
            else:
                x = 0.0
            for r in range(ms):
                sends[sbus[r], j] += x * s_start[r]
                s_start[r] += s_step[r]
            if m > 0:
                for ch in range(channels):
                    xs[ch] = x * v[ch]
                    peak = max(peak, abs(xs[ch]))
                for r in range(m):
                    bb = bus[r]
                    for ch in range(channels):
                        buses[bb, j, ch] += xs[ch] * w_start[r]
                    w_start[r] += w_step[r]
            u += du
            if period > 0:
                while u >= period:
                    u -= period
                while u < 0.0:
                    u += period
            for ch in range(channels):
                v[ch] += dv[ch]
        peaks[k] = peak
        i = end


@_jit
def far_mix(bufs, buf_start, buf_len, period, offset, origin, pitch, phase, e_ctl, g, pan, every, gs, lo, wts, frac,
            n_bands, ctl_start, step, a, buses, sends, used, peaks):
    """Far-field voices added into ``buses`` (2 n_bands, n, channels) and the send buses ``sends`` (n_bands, n)
    over output samples [a, a + n); ``used`` (3 n_bands,) is set for those that got anything.

    Per voice v: its buffer ``bufs[buf_start[v]: buf_start[v] + buf_len[v]]``; control values every
    ``step`` output samples from ``ctl_start`` (linear in between): emission index ``e_ctl[v]``,
    gains ``g`` and ``gs``, ``pan[v]`` (points, channels) with the share of each channel at every ``every``-th control
    value, the lower distance band ``lo[v]`` and the weights ``wts[v]``
    (count, 4) of the buses lo, lo + 1 (open) and n_bands + lo, n_bands + lo + 1 (occluded); the send
    ``gs`` goes to the send buses lo and lo + 1 with the weights 1 - ``frac[v]`` and ``frac[v]``.
    Buffer position at emission index e: ``u = (e - origin) * pitch + phase``; a loop
    (``period`` > 0) reads ``offset + (u mod period)`` from a buffer padded with the cycle's ends, a
    one-shot reads ``u`` directly (zero outside). ``peaks[v]`` (count,) gets the largest
    |gain * x| per interval (of any channel), before the buses' filters."""
    bus = np.empty(8, np.int64)
    w_start = np.empty(8)
    w_step = np.empty(8)
    sbus = np.empty(4, np.int64)
    s_start = np.empty(4)
    s_step = np.empty(4)
    v_, dv, xs = np.empty(pan.shape[2]), np.empty(pan.shape[2]), np.empty(pan.shape[2])
    for v in range(e_ctl.shape[0]):
        buf = bufs[buf_start[v]: buf_start[v] + buf_len[v]]
        _far_range(buf, period[v], offset[v], origin[v], pitch[v], phase[v], e_ctl[v], g[v], pan[v],
                   every, gs[v], lo[v], wts[v], frac[v], n_bands, ctl_start, step, a, buses, sends, used,
                   peaks[v], bus, w_start, w_step, sbus, s_start, s_step, v_, dv, xs)


@_jit
def add_filtered(x, coef, low, state, held, out):
    """The channels of a bus ``x`` (n, channels) added to ``out`` (n, channels), each through the same state-variable
    sections ``coef`` (S, 4) (``svf_coefficients``) and a one-pole low-pass of gain ``low`` (1: open): what
    ``svf_cascade`` and ``onepole_cascade`` give per channel. ``state`` (S, 2, channels), ``held`` (channels,)."""
    n_sec, channels = coef.shape[0], x.shape[1]
    h, v = np.empty(n_sec), np.empty(channels)
    for s in range(n_sec):
        h[s] = 1.0 / (1.0 + coef[s, 0] * coef[s, 1])
    for i in range(x.shape[0]):
        for ch in range(channels):
            v[ch] = x[i, ch]
        for s in range(n_sec):
            g, k, c, m = coef[s, 0], coef[s, 1], coef[s, 2], coef[s, 3]
            for ch in range(channels):
                s1, s2 = state[s, 0, ch], state[s, 1, ch]
                hp = (v[ch] - k * s1 - s2) * h[s]
                v1 = g * hp
                bp = v1 + s1
                v2 = g * bp
                lp = v2 + s2
                state[s, 0, ch] = bp + v1
                state[s, 1, ch] = lp + v2
                v[ch] = lp + c * bp + m * hp
        if low < 1.0:
            for ch in range(channels):
                u = low * (v[ch] - held[ch])
                y = u + held[ch]
                held[ch] = y + u
                v[ch] = y
        for ch in range(channels):
            out[i, ch] += v[ch]


@_jit
def _rings(state):
    """Whether filters go on sounding without input; what has died away is set to zero (without end it would stay among
    the smallest numbers, with which computing is slow)."""
    flat, rings = state.ravel(), False
    for i in range(flat.shape[0]):
        if abs(flat[i]) > 1e-30:
            rings = True
    if not rings:
        flat[:] = 0.0
    return rings


@_jit
def far_field(bufs, buf_start, buf_len, period, offset, origin, pitch, phase, e_ctl, g, pan, every, gs, lo, wts, frac,
              ctl_start, step, a, block, air, filtered, low, bus_state, bus_held, send_state, out, send, peaks):
    """Far-field voices (``far_mix``) over output samples [a, a + n), through the filters of their buses into ``out``
    (n, channels) and ``send`` (n, 1), ``block`` samples at a time, so that the buses stay in cache.

    ``air`` (n_bands, S, 4) are the sections of each distance band, where ``filtered``; ``low`` is the gain of the
    occluded buses' low-pass. States: ``bus_state`` (2 n_bands, S, 2, channels), ``bus_held`` (2 n_bands, channels),
    ``send_state`` (n_bands, S, 2, 1)."""
    n, channels, n_bands = out.shape[0], out.shape[1], air.shape[0]
    buses, sends = np.zeros((2 * n_bands, block, channels)), np.zeros((n_bands, block, 1))
    used, none = np.zeros(3 * n_bands, np.bool_), np.zeros(1)
    for b0 in range(0, n, block):
        m = min(block, n - b0)
        far_mix(bufs, buf_start, buf_len, period, offset, origin, pitch, phase, e_ctl, g, pan, every, gs, lo, wts, frac,
                n_bands, ctl_start, step, a + b0, buses[:, :m], sends[:, :m, 0], used, peaks)
        for b in range(2 * n_bands):
            band = b % n_bands
            if used[b] or _rings(bus_state[b]) or _rings(bus_held[b]):
                add_filtered(buses[b, :m], air[band] if filtered[band] else air[band, :0], low if b >= n_bands else 1.0,
                             bus_state[b], bus_held[b], out[b0: b0 + m])
            if used[b]:
                buses[b] = 0.0
        for band in range(n_bands):
            if used[2 * n_bands + band] or _rings(send_state[band]):
                add_filtered(sends[band, :m], air[band] if filtered[band] else air[band, :0], 1.0, send_state[band],
                             none, send[b0: b0 + m])
            if used[2 * n_bands + band]:
                sends[band] = 0.0
        used[:] = False


@_jit
def read_hermite4(buf, pos, out):
    """4-point, 3rd-order Hermite (Catmull-Rom) read (reference quality only)."""
    for i in range(pos.shape[0]):
        p = pos[i]
        k = math.floor(p)
        x = p - k
        ym1, y0, y1, y2 = _at(buf, k - 1), _at(buf, k), _at(buf, k + 1), _at(buf, k + 2)
        c1 = 0.5 * (y1 - ym1)
        c2 = ym1 - 2.5 * y0 + 2.0 * y1 - 0.5 * y2
        c3 = 0.5 * (y2 - ym1) + 1.5 * (y0 - y1)
        out[i] = ((c3 * x + c2) * x + c1) * x + y0
    return out


@functools.lru_cache(maxsize=4)
def optimal2x_preemphasis(taps: int = OPT2X_PREEMPHASIS_TAPS) -> np.ndarray:
    """Symmetric FIR (at the 2x rate) that flattens the optimal-2x read up to 0.47 of the 1x rate.

    Least-squares fit of ``FIR(f) * H(f) = 1`` on 0-0.234 fe (fe = 2x rate), where ``H`` is the
    Fourier transform of the interpolator's continuous impulse response; above 0.266 fe (no content
    after 2x oversampling) the FIR is only kept bounded.
    """
    half = (taps - 1) // 2
    step = 1.0 / 512
    impulse = np.zeros(41)
    impulse[20] = 1.0
    t = np.arange(16.0, 24.0, step)
    h = read_optimal2x(impulse, t, np.empty(len(t)))
    t = t - 20.0

    def response(f):  # f in units of fe; real because h is symmetric
        return (h[None, :] * np.cos(2 * np.pi * np.outer(f, t))).sum(axis=1) * step

    def basis(f):
        return np.hstack([np.ones((len(f), 1)), 2 * np.cos(2 * np.pi * np.outer(f, np.arange(1, half + 1)))])

    passband, stopband = np.linspace(0, 0.234, 600), np.linspace(0.266, 0.5, 300)
    weight = 0.05
    a = np.vstack([basis(passband) * response(passband)[:, None], weight * basis(stopband)])
    b = np.concatenate([np.ones(len(passband)), np.full(len(stopband), weight / response(np.array([0.25]))[0])])
    c = np.linalg.lstsq(a, b, rcond=None)[0]
    return np.concatenate([c[:0:-1], c])


def sinc_table(zero_crossings: int = SINC_ZERO_CROSSINGS, per_crossing: int = SINC_TABLE_PER_CROSSING,
               beta: float = SINC_KAISER_BETA) -> np.ndarray:
    """Right wing of a Kaiser-windowed sinc, sampled ``per_crossing`` times per zero crossing."""
    x = np.arange(zero_crossings * per_crossing + 2) / per_crossing
    u = np.clip(x / zero_crossings, 0.0, 1.0)
    return np.sinc(x) * np.i0(beta * np.sqrt(1.0 - u * u)) / np.i0(beta)


@_jit
def read_sinc(buf, pos, rate, table, zero_crossings, per_crossing, cutoff, out):
    """Windowed-sinc read; the cutoff falls to ``cutoff / rate`` when reading faster than real time."""
    nz = float(zero_crossings)
    for i in range(pos.shape[0]):
        p = pos[i]
        s = cutoff * min(1.0, 1.0 / rate[i])
        half = nz / s
        k0 = math.ceil(p - half)
        k1 = math.floor(p + half)
        acc = 0.0
        for k in range(k0, k1 + 1):
            if k < 0 or k >= buf.shape[0]:
                continue
            x = abs(p - k) * s * per_crossing
            j = int(x)
            if j + 1 >= table.shape[0]:
                continue
            f = x - j
            acc += buf[k] * (table[j] + f * (table[j + 1] - table[j]))
        out[i] = acc * s
    return out


_SINC_TABLE = sinc_table()


def windowed_sinc(buf: np.ndarray, pos: np.ndarray, rate: np.ndarray) -> np.ndarray:
    """``read_sinc`` with the engine's window and cutoff."""
    return read_sinc(buf, pos, np.ascontiguousarray(rate), _SINC_TABLE, SINC_ZERO_CROSSINGS,
                     SINC_TABLE_PER_CROSSING, SINC_CUTOFF, np.empty(len(pos)))


@_jit
def onepole_cascade(x, gains, state, out):
    """Cascade of TPT one-pole low-passes; ``gains`` (n, P) holds G = g/(1+g) per sample and pole. An open one
    (G = 1) keeps its input as the state: the recursion would turn it over at every sample without end,
    and give that back as a burst at half the rate when it closes."""
    n_poles = gains.shape[1]
    for i in range(x.shape[0]):
        v = x[i]
        for j in range(n_poles):
            if gains[i, j] >= 1.0:
                state[j] = v
                continue
            u = gains[i, j] * (v - state[j])
            y = u + state[j]
            state[j] = y + u
            v = y
        out[i] = v
    return out


def svf_coefficients(params: np.ndarray) -> np.ndarray:
    """(g, R, c, m) (..., 4) -> what the TPT state-variable kernels use per section (..., 4):
    g, k = 2R + g, c, m. The kernels compute h = 1 / (1 + g k) themselves: interpolating h with g
    and k makes the section inconsistent, and unstable where the corner moves fast (#42)."""
    g, r, c, m = (params[..., i] for i in range(4))
    return np.stack([g, 2.0 * r + g, c, m], axis=-1)


@_jit
def _svf(v, g, k, h, c, m, state, s):
    """One sample of TPT state-variable section ``s`` (Zavalishin): y = lp + c bp + m hp."""
    s1, s2 = state[s, 0], state[s, 1]
    hp = (v - k * s1 - s2) * h
    v1 = g * hp
    bp = v1 + s1
    v2 = g * bp
    lp = v2 + s2
    state[s, 0] = bp + v1
    state[s, 1] = lp + v2
    return lp + c * bp + m * hp


@_jit
def svf_cascade(x, coef, state, out):
    """Cascade of TPT state-variable sections with fixed coefficients ``coef`` (S, 4)
    (``svf_coefficients``); ``state`` (S, 2)."""
    n_sec = coef.shape[0]
    h = np.empty(n_sec)
    for s in range(n_sec):
        h[s] = 1.0 / (1.0 + coef[s, 0] * coef[s, 1])
    for i in range(x.shape[0]):
        v = x[i]
        for s in range(n_sec):
            v = _svf(v, coef[s, 0], coef[s, 1], h[s], coef[s, 2], coef[s, 3], state, s)
        out[i] = v
    return out


@_jit
def svf_cascade_track(x, a, rate, times, coef, state, out):
    """Cascade of TPT state-variable sections whose coefficients (n_ctl, S, 4) (``svf_coefficients``)
    are given at increasing ``times`` (s) and interpolated linearly at the sample times (a + i) / rate
    (stepped per sample between two control points, h recomputed per sample); held outside ``times``."""
    n, n_sec = times.shape[0], coef.shape[1]
    cur = np.empty((n_sec, 4))
    step = np.empty((n_sec, 4))
    j = 0
    i = 0
    total = x.shape[0]
    while i < total:
        tt = (a + i) / rate
        if tt <= times[0] or tt >= times[n - 1]:
            jj = 0 if tt <= times[0] else n - 1
            end = i + 1
            while end < total and ((a + end) / rate <= times[0]) == (tt <= times[0]) and \
                    ((a + end) / rate >= times[n - 1]) == (tt >= times[n - 1]):
                end += 1
            for s in range(n_sec):
                for q in range(4):
                    cur[s, q] = coef[jj, s, q]
                    step[s, q] = 0.0
        else:
            if times[j] > tt:
                j = 0
            while times[j + 1] < tt:
                j += 1
            w = times[j + 1] - times[j]
            f = 0.0 if w <= 0 else (tt - times[j]) / w
            df = 0.0 if w <= 0 else 1.0 / (w * rate)
            end = i + 1
            while end < total and (a + end) / rate <= times[j + 1]:
                end += 1
            for s in range(n_sec):
                for q in range(4):
                    d = coef[j + 1, s, q] - coef[j, s, q]
                    cur[s, q] = coef[j, s, q] + d * f
                    step[s, q] = d * df
        for ii in range(i, end):
            v = x[ii]
            for s in range(n_sec):
                g, k = cur[s, 0], cur[s, 1]
                v = _svf(v, g, k, 1.0 / (1.0 + g * k), cur[s, 2], cur[s, 3], state, s)
                for q in range(4):
                    cur[s, q] += step[s, q]
            out[ii] = v
        i = end
    return out


@_jit
def first_order(x, b0, b1, a1, state, out):
    """y[n] = b0[n] x[n] + b1[n] x[n-1] - a1 y[n-1]; ``state`` = [x[n-1], y[n-1]]."""
    x1, y1 = state[0], state[1]
    for i in range(x.shape[0]):
        y = b0[i] * x[i] + b1[i] * x1 - a1 * y1
        x1, y1 = x[i], y
        out[i] = y
    state[0], state[1] = x1, y1
    return out


@_jit
def pole_bank(x, a, coef, at, gains, jump, state, out):
    """y = g[0] x + sum g[k + 1] LP_k(x) with one-pole low-passes s += coef (x - s) (``state``: one value
    each) and gains (n, 1 + poles) given at the output samples ``at``, linear between them; samples between
    a knot and the next one take the next one's gains where that has ``jump`` set. x[0] is sample ``a``."""
    n, poles, last = x.shape[0], coef.shape[0], at.shape[0] - 2
    j = min(max(np.searchsorted(at, a, side="right") - 1, 0), last)
    i = 0
    while i < n:
        while j < last and at[j + 1] <= a + i:
            j += 1
        end = min(n, at[j + 1] - a) if j < last else n
        width = float(at[j + 1] - at[j])
        for ii in range(i, end):
            f = 1.0 if jump[j + 1] else min(max((a + ii - at[j]) / width, 0.0), 1.0)
            v = x[ii]
            y = (gains[j, 0] + f * (gains[j + 1, 0] - gains[j, 0])) * v
            for k in range(poles):
                state[k] += coef[k] * (v - state[k])
                y += (gains[j, k + 1] + f * (gains[j + 1, k + 1] - gains[j, k + 1])) * state[k]
            out[ii] = y
        i = end
    return out


@_jit
def control_linear(values, jump, start, step, a, out):
    """Linear interpolation of control values to samples a, a+1, ...; never across a jump."""
    last = values.shape[0] - 2
    for i in range(out.shape[0]):
        u = (a + i - start) / step
        k = min(max(int(math.floor(u)), 0), last)
        f = min(max(u - k, 0.0), 1.0)
        if jump[k + 1]:
            f = 1.0
        out[i] = values[k] * (1.0 - f) + values[k + 1] * f
    return out


@_jit
def spread(y, values, first, last, jump, start, step, a, out, column):
    """``y`` times each column of the control values, interpolated as by ``control_linear``, into the columns of
    ``out`` from ``column`` on. ``values`` begins with control point ``first``; the last step of the grid begins at
    control point ``last``."""
    for i in range(y.shape[0]):
        u = (a + i - start) / step
        k = min(max(int(math.floor(u)), 0), last)
        f = min(max(u - k, 0.0), 1.0)
        if jump[k + 1]:
            f = 1.0
        for c in range(values.shape[1]):
            out[i, column + c] = y[i] * (values[k - first, c] * (1.0 - f) + values[k - first + 1, c] * f)
    return out


@_jit
def fir_track(x, filters, first, last, jump, start, step, a, state, out):
    """Convolution with taps that change: ``filters`` (points, taps) are those of the control points from ``first``
    on, and the output goes over from one's to the next one's as in ``spread``. ``state``: the last taps - 1 samples
    of the input."""
    n, taps = x.shape[0], filters.shape[1]
    buf = np.concatenate((state, x))
    here, more = np.empty(step), np.empty(step)  # with the taps of a point, and what those of the next one add
    i = 0
    while i < n:
        k = min(max((a + i - start) // step, 0), last)
        size = min(n, i + step, start + (k + 1) * step - a if k < last else n) - i
        now, then = filters[k - first], filters[k - first + 1]
        here[:] = 0.0
        more[:] = 0.0
        for t in range(0, taps - 3, 4):  # outside, the samples inside: vectorized, and no sum changes its order
            p = taps - 1 + i - t
            c0, c1, c2, c3 = now[t], now[t + 1], now[t + 2], now[t + 3]
            d0, d1, d2, d3 = then[t] - c0, then[t + 1] - c1, then[t + 2] - c2, then[t + 3] - c3
            for j in range(size):
                x0, x1, x2, x3 = buf[p + j], buf[p + j - 1], buf[p + j - 2], buf[p + j - 3]
                here[j] += c0 * x0 + c1 * x1 + c2 * x2 + c3 * x3
                more[j] += d0 * x0 + d1 * x1 + d2 * x2 + d3 * x3
        for t in range(taps - taps % 4, taps):
            p, c0 = taps - 1 + i - t, now[t]
            d0 = then[t] - c0
            for j in range(size):
                here[j] += c0 * buf[p + j]
                more[j] += d0 * buf[p + j]
        for j in range(size):
            f = 1.0 if jump[k + 1] else min(max((a + i + j - start) / step - k, 0.0), 1.0)
            out[i + j] = here[j] + f * more[j]
        i += size
    state[:] = buf[n:]
    return out


@_jit
def combine(weights, table, out):
    """``weights @ table`` for (points, rows) and (rows, columns): in the calling thread alone, where the BLAS of numpy
    would start threads of its own for every one of the pool."""
    points, rows, columns = weights.shape[0], table.shape[0], table.shape[1]
    out[:] = 0.0
    for i0 in range(0, points, 32):  # a few points and rows at a time: they stay in the nearest cache
        for r0 in range(0, rows, 16):
            r1 = min(rows, r0 + 16)
            for i in range(i0, min(points, i0 + 32)):
                for r in range(r0, r1 - 3, 4):
                    w0, w1, w2, w3 = weights[i, r], weights[i, r + 1], weights[i, r + 2], weights[i, r + 3]
                    for c in range(columns):
                        out[i, c] += (w0 * table[r, c] + w1 * table[r + 1, c] + w2 * table[r + 2, c]
                                      + w3 * table[r + 3, c])
                for r in range(r1 - (r1 - r0) % 4, r1):
                    w0 = weights[i, r]
                    for c in range(columns):
                        out[i, c] += w0 * table[r, c]
    return out


@_jit
def control_cubic(values, jump, start, step, a, out):
    """Catmull-Rom interpolation of control values to samples; neighbours never across a jump."""
    last = values.shape[0] - 1
    for i in range(out.shape[0]):
        u = (a + i - start) / step
        k = min(max(int(math.floor(u)), 0), last - 1)
        x = min(max(u - k, 0.0), 1.0)
        y0, y1 = values[k], values[k + 1]
        if jump[k + 1]:
            out[i] = y1
            continue
        ym1 = y0 if (k == 0 or jump[k]) else values[k - 1]
        y2 = y1 if (k + 2 > last or jump[k + 2]) else values[k + 2]
        c1 = 0.5 * (y1 - ym1)
        c2 = ym1 - 2.5 * y0 + 2.0 * y1 - 0.5 * y2
        c3 = 0.5 * (y2 - ym1) + 1.5 * (y0 - y1)
        out[i] = ((c3 * x + c2) * x + c1) * x + y0
    return out


@_jit
def rear_shelf_track(x, a, rate, times, weight, gain, state, out):
    """y = x + w (LP(x) - x) with a TPT one-pole LP (fixed ``gain``) and w interpolated at
    the sample times from ``weight`` given at increasing ``times``."""
    n = times.shape[0]
    j = 0
    s = state[0]
    for i in range(x.shape[0]):
        tt = (a + i) / rate
        if tt <= times[0]:
            w = weight[0]
        elif tt >= times[n - 1]:
            w = weight[n - 1]
        else:
            if times[j] > tt:
                j = 0
            while times[j + 1] < tt:
                j += 1
            d = times[j + 1] - times[j]
            w = weight[j] if d <= 0 else weight[j] + (weight[j + 1] - weight[j]) * (tt - times[j]) / d
        u = gain * (x[i] - s)
        y = u + s
        s = y + u
        out[i] = x[i] + w * (y - x[i])
    state[0] = s
    return out


@_jit
def follow(x, down, up, out):
    """One-pole follower with separate coefficients for falling (``down``) and rising (``up``) input."""
    y = x[0]
    for i in range(x.shape[0]):
        c = down if x[i] < y else up
        y = y + (x[i] - y) * (1.0 - c)
        out[i] = y
    return out


@_jit
def follow_tracks(t, at, x, tracks, down, up, state, out):
    """``x`` (T, S, F), sampled at the times ``at``, read at the times ``t`` between its samples for each of
    ``tracks``, and followed like ``follow``: ``out`` (n, B, F). ``state`` (B, F) is where the followers stand,
    NaN where they start; it is carried on."""
    last = at.shape[0] - 1
    for i in range(t.shape[0]):
        j = min(max(np.searchsorted(at, t[i], side="right") - 1, 0), last)
        inside = j < last and t[i] > at[j]
        for b in range(tracks.shape[0]):
            for f in range(x.shape[2]):
                v = x[j, tracks[b], f]
                if inside:
                    v = (x[j + 1, tracks[b], f] - v) / (at[j + 1] - at[j]) * (t[i] - at[j]) + v
                y = state[b, f]
                if np.isnan(y):
                    y = v
                y = y + (v - y) * (1.0 - (down if v < y else up))
                state[b, f] = y
                out[i, b, f] = y
    return out


def warmup() -> None:
    """Compile (or load from cache) every kernel in the calling thread, before threads use them."""
    buf, pos, one = np.zeros(16), np.full(2, 8.0), np.ones(2)
    read_optimal2x(buf, pos, np.empty(2))
    far_field(buf, np.zeros(1, np.int64), np.full(1, 16, np.int64), np.full(1, 8.0), np.full(1, 4.0), np.zeros(1),
              np.ones(1), np.zeros(1), np.zeros((1, 2)), np.ones((1, 2)), np.ones((1, 2, 2)), 1, np.ones((1, 2)),
              np.zeros((1, 2), np.int64), np.ones((1, 2, 4)), np.zeros((1, 2)), 0, 48, 0, 2, np.ones((2, 1, 4)),
              np.ones(2, np.bool_), 0.5, np.zeros((4, 1, 2, 2)), np.zeros((4, 2)), np.zeros((2, 1, 2, 1)),
              np.zeros((2, 2)), np.zeros((2, 1)), np.zeros((1, 2)))
    read_hermite4(buf, pos, np.empty(2))
    read_sinc(buf, pos, one, sinc_table(2, 4), 2, 4, SINC_CUTOFF, np.empty(2))
    onepole_cascade(buf[:2], np.ones((2, 1)), np.zeros(1), np.empty(2))
    first_order(buf[:2], one, one, 0.0, np.zeros(2), np.empty(2))
    pole_bank(buf[:2], 0, one, np.arange(2), np.ones((2, 3)), np.zeros(2, np.uint8), np.zeros(2), np.empty(2))
    flags = np.zeros(4, dtype=np.uint8)
    control_linear(buf[:2], flags, 0, 48, 0, np.empty(2))
    control_cubic(buf[:2], flags, 0, 48, 0, np.empty(2))
    spread(buf[:2], np.zeros((2, 1)), 0, 0, flags, 0, 48, 0, np.empty((2, 2)), 1)
    combine(np.ones((2, 5)), np.ones((5, 2)), np.empty((2, 2)))
    fir_track(buf[:2], np.zeros((2, 4)), 0, 0, flags, 0, 48, 0, np.zeros(3), np.empty(2))
    svf_cascade(buf[:2], np.ones((1, 4)), np.zeros((1, 2)), np.empty(2))
    svf_cascade_track(buf[:2], 0, 48000, np.arange(2.0), np.ones((2, 1, 4)), np.zeros((1, 2)), np.empty(2))
    rear_shelf_track(buf[:2], 0, 48000, np.arange(2.0), one, 0.5, np.zeros(1), np.empty(2))
    follow(one, 0.5, 0.5, np.empty(2))
    follow_tracks(one, np.arange(2.0), np.ones((2, 1, 3)), np.zeros(1, np.int64), 0.5, 0.5, np.ones((1, 3)),
                  np.empty((2, 1, 3)))


# ---------------------------------------------------------------- reference implementations


def _taps(buf: np.ndarray, idx: np.ndarray) -> np.ndarray:
    padded = np.concatenate([np.zeros(1), buf, np.zeros(1)])
    return padded[np.clip(idx + 1, 0, len(buf) + 1)]


def ref_read_optimal2x(buf: np.ndarray, pos: np.ndarray) -> np.ndarray:
    k = np.floor(pos).astype(np.int64)
    z = pos - k - 0.5
    y = {d: _taps(buf, k + d) for d in range(-2, 4)}
    pairs = [(y[1], y[0]), (y[2], y[-1]), (y[3], y[-2])]
    coeffs = []
    for row in range(6):
        terms = [(a + b) if row % 2 == 0 else (a - b) for a, b in pairs]
        coeffs.append(sum(c * term for c, term in zip(OPT2X_6P5O[row], terms)))
    return np.polyval(coeffs[::-1], z)


def ref_far_mix(bufs, buf_start, buf_len, period, offset, origin, pitch, phase, e_ctl, g, pan, every: int, gs, lo,
                wts, frac, n_bands: int, ctl_start: int, step: int, a: int, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``far_mix`` per output sample with numpy: control values interpolated at every sample, the
    weights summed per bus at the control points. Returns buses (2 n_bands, n, channels), send buses
    (n_bands, n) and peaks."""
    count = e_ctl.shape[1]
    buses, sends, peaks = np.zeros((2 * n_bands, n, pan.shape[2])), np.zeros((n_bands, n)), np.zeros(e_ctl.shape)
    fpos = (a + np.arange(n) - ctl_start) / step
    k = np.clip(np.floor(fpos).astype(np.int64), 0, count - 2)
    f = fpos - k
    for v in range(len(e_ctl)):
        def lerp(x):
            return x[k] + (x[k + 1] - x[k]) * f
        buf = bufs[buf_start[v]: buf_start[v] + buf_len[v]]
        u = (lerp(e_ctl[v]) - origin[v]) * pitch[v] + phase[v]
        x = ref_read_optimal2x(buf, offset[v] + np.mod(u, period[v]) if period[v] > 0 else u)
        ws = np.zeros((n_bands, count))
        np.add.at(ws, (lo[v], np.arange(count)), gs[v] * (1.0 - frac[v]))
        np.add.at(ws, (lo[v] + 1, np.arange(count)), gs[v] * frac[v])
        sends += x * (ws[:, k] + (ws[:, k + 1] - ws[:, k]) * f)
        w = np.zeros((2 * n_bands, count))
        for q in range(4):
            np.add.at(w, (lo[v] + (q & 1) + (n_bands if q >= 2 else 0), np.arange(count)), wts[v][:, q])
        wb = w[:, k] + (w[:, k + 1] - w[:, k]) * f
        at = np.arange(count) / every
        shares = np.stack([np.interp(at, np.arange(pan.shape[1]), p) for p in pan[v].T])
        y = np.stack([x * lerp(g[v] * share) for share in shares], axis=1)
        buses += y * wb[:, :, None]
        on = (w[:, k] != 0).any(axis=0) | (w[:, k + 1] != 0).any(axis=0)
        np.maximum.at(peaks[v], k[on], np.abs(y).max(axis=1)[on])
    return buses, sends, peaks


def ref_spread(y: np.ndarray, values: np.ndarray, jump: np.ndarray, start: int, step: int, a: int) -> np.ndarray:
    """``values`` (points, channels) are those of all control points here."""
    u = (a + np.arange(len(y)) - start) / step
    k = np.clip(np.floor(u).astype(int), 0, len(values) - 2)
    f = np.where(jump[k + 1], 1.0, np.clip(u - k, 0.0, 1.0))[:, None]
    return y[:, None] * (values[k] * (1.0 - f) + values[k + 1] * f)


def ref_fir_track(x: np.ndarray, filters: np.ndarray, jump: np.ndarray, start: int, step: int, a: int) -> np.ndarray:
    """``filters`` (points, taps) are those of all control points here; the input was silent before."""
    u = (a + np.arange(len(x)) - start) / step
    k = np.clip(np.floor(u).astype(int), 0, len(filters) - 2)
    f = np.where(jump[k + 1], 1.0, np.clip(u - k, 0.0, 1.0))[:, None]
    taps = filters[k] * (1.0 - f) + filters[k + 1] * f
    return sum(taps[:, t] * np.concatenate([np.zeros(t), x])[:len(x)] for t in range(filters.shape[1]))


def ref_read_hermite4(buf: np.ndarray, pos: np.ndarray) -> np.ndarray:
    k = np.floor(pos).astype(np.int64)
    x = pos - k
    ym1, y0, y1, y2 = (_taps(buf, k + d) for d in (-1, 0, 1, 2))
    return (y0 + 0.5 * x * (y1 - ym1 + x * (2 * ym1 - 5 * y0 + 4 * y1 - y2 + x * (3 * (y0 - y1) + y2 - ym1))))


def ref_read_sinc(buf: np.ndarray, pos: np.ndarray, rate: np.ndarray, zero_crossings: int = SINC_ZERO_CROSSINGS,
                  beta: float = SINC_KAISER_BETA, cutoff: float = SINC_CUTOFF) -> np.ndarray:
    """Direct evaluation of the windowed sinc (no table)."""
    out = np.zeros(len(pos))
    for i, (p, r) in enumerate(zip(pos, rate)):
        s = cutoff * min(1.0, 1.0 / r)
        k = np.arange(int(np.ceil(p - zero_crossings / s)), int(np.floor(p + zero_crossings / s)) + 1)
        k = k[(k >= 0) & (k < len(buf))]
        x = (p - k) * s
        u = np.clip(np.abs(x) / zero_crossings, 0.0, 1.0)
        w = np.i0(beta * np.sqrt(1.0 - u * u)) / np.i0(beta)
        out[i] = s * np.sum(buf[k] * np.sinc(x) * w)
    return out


def ref_onepole_cascade(x: np.ndarray, gains: np.ndarray, state: np.ndarray) -> np.ndarray:
    """Same recursion written as the bilinear-transform low-pass per pole, sample by sample."""
    state = state.copy()
    out = np.empty(len(x))
    for i, v in enumerate(x):
        for j in range(gains.shape[1]):
            if gains[i, j] >= 1.0:
                state[j] = v
                continue
            g = gains[i, j] / (1.0 - gains[i, j])  # back from G to g = tan(pi fc / fs)
            y = (g * v + state[j]) / (1.0 + g)
            state[j] = 2.0 * y - state[j]
            v = y
        out[i] = v
    return out


def ref_svf_cascade(x: np.ndarray, params: np.ndarray) -> np.ndarray:
    """``svf_cascade`` with per-sample parameters (n, S, 4) from rest, written as the bilinear transform of
    each section's H(s) = (1 + c s + m s^2) / (1 + 2R s + s^2) (direct form I per sample, so the
    state is the last two inputs and outputs, not the integrators'); equal for constant parameters."""
    out = np.empty(len(x))
    hist = [[0.0, 0.0, 0.0, 0.0] for _ in range(params.shape[1])]  # x1, x2, y1, y2 per section
    for i, v in enumerate(x):
        for s in range(params.shape[1]):
            g, r, c, m = params[i, s]
            k = 1.0 / g  # s = k (1 - z^-1) / (1 + z^-1)
            b = [1.0 + c * k + m * k * k, 2.0 - 2.0 * m * k * k, 1.0 - c * k + m * k * k]
            a = [1.0 + 2.0 * r * k + k * k, 2.0 - 2.0 * k * k, 1.0 - 2.0 * r * k + k * k]
            x1, x2, y1, y2 = hist[s]
            y = (b[0] * v + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2) / a[0]
            hist[s] = [v, x1, y, y1]
            v = y
        out[i] = v
    return out


def ref_first_order(x: np.ndarray, b0: np.ndarray, b1: np.ndarray, a1: float, state: np.ndarray) -> np.ndarray:
    out = np.empty(len(x))
    xp, yp = state
    for i in range(len(x)):
        out[i] = b0[i] * x[i] + b1[i] * xp - a1 * yp
        xp, yp = x[i], out[i]
    return out


def ref_pole_bank(x: np.ndarray, a: int, coef: np.ndarray, at: np.ndarray, gains: np.ndarray, jump: np.ndarray,
                  state: np.ndarray) -> np.ndarray:
    """The gains per sample first, then every low-pass over the whole signal on its own."""
    t = a + np.arange(len(x))
    k = np.clip(np.searchsorted(at, t, side="right") - 1, 0, len(at) - 2)
    f = np.where(jump[k + 1] > 0, 1.0, np.clip((t - at[k]) / (at[k + 1] - at[k]), 0.0, 1.0))[:, None]
    g = gains[k] * (1.0 - f) + gains[k + 1] * f
    out = g[:, 0] * x
    for p, c in enumerate(coef):
        s = state[p]
        for i, v in enumerate(x):
            s = c * v + (1.0 - c) * s
            out[i] += g[i, p + 1] * s
    return out
