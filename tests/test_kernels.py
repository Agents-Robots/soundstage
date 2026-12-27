"""numba kernels against their reference implementations, chunking, and interpolation accuracy."""

import numpy as np
import pytest

from soundstage.engine import kernels as k
from soundstage.engine.control import ControlGrid

RATE = 48000
rng = np.random.default_rng(7)


def test_optimal2x_and_hermite_match_references():
    buf = rng.standard_normal(400)
    pos = rng.uniform(-5, 405, 2000)  # includes reads past both ends (zeros outside)
    assert np.allclose(k.read_optimal2x(buf, pos, np.empty(len(pos))), k.ref_read_optimal2x(buf, pos), atol=1e-12)
    assert np.allclose(k.read_hermite4(buf, pos, np.empty(len(pos))), k.ref_read_hermite4(buf, pos), atol=1e-12)


def _far_voices(channels, every):
    """Arguments of ``far_mix`` for four voices, its number of bands and its control step."""
    cycle, once = rng.standard_normal(200), rng.standard_normal(300)
    bufs = np.concatenate([cycle[-4:], cycle, cycle[:4], once])  # a loop padded with its ends, a one-shot
    n_bands, count, step = 5, 14, 32
    voices = 4
    buf_start = np.array([0, 208, 0, 208], np.int64)
    buf_len = np.array([208, 300, 208, 300], np.int64)
    period, offset = np.array([200.0, 0.0, 200.0, 0.0]), np.array([4.0, 0.0, 4.0, 0.0])
    origin, pitch, phase = rng.uniform(0, 50, voices), rng.uniform(0.85, 1.15, voices), rng.uniform(0, 199, voices)
    e_ctl = 2.0 * step * np.arange(count)[None, :] + rng.uniform(-3, 3, (voices, count)) + rng.uniform(-80, 40, (voices, 1))
    g, gs = (rng.uniform(0, 1, (voices, count)) for _ in range(2))
    pan = rng.uniform(-1, 1, (voices, (count - 1) // every + 2, channels))
    gs[1] = 0.0  # no reverb send
    lo = rng.integers(0, n_bands - 1, (voices, count))
    wts = rng.uniform(0, 1, (voices, count, 4)) * (rng.uniform(size=(voices, count, 4)) > 0.3)
    wts[2, 5:8] = 0.0  # silent intervals
    frac = rng.uniform(0, 1, (voices, count))
    return (bufs, buf_start, buf_len, period, offset, origin, pitch, phase, e_ctl, g, pan, every, gs, lo, wts, frac), \
        n_bands, step


@pytest.mark.parametrize("channels, every", [(2, 1), (4, 4), (1, 3)])
def test_far_mix_matches_reference(channels, every):
    voices, n_bands, step = _far_voices(channels, every)
    a, n, peaks = 10, 400, np.zeros_like(voices[8])
    buses, sends, used = np.zeros((2 * n_bands, n, channels)), np.zeros((n_bands, n)), np.zeros(3 * n_bands, bool)
    k.far_mix(*voices, n_bands, 0, step, a, buses, sends, used, peaks)
    for got, want in zip((buses, sends, peaks), k.ref_far_mix(*voices, n_bands, 0, step, a, n)):
        assert np.allclose(got, want, atol=1e-9)
    assert np.abs(buses).max() > 0.1 and np.abs(sends).max() > 0.1
    assert np.array_equal(used, np.concatenate([buses.any(axis=(1, 2)), sends.any(axis=1)]))


@pytest.mark.parametrize("block, channels", [(1024, 2), (37, 2), (64, 16)])
def test_far_field_is_the_mix_through_the_filters_of_its_buses(block, channels):
    """In two chunks and any blocks, the second one without voices (only what still rings)."""
    voices, n_bands, step = _far_voices(channels, 1)
    a, n, silent, sections, low = 10, 400, 90, 2, 0.3
    params = np.stack([rng.uniform(0.1, 0.9, (n_bands, sections)) for _ in range(4)], axis=-1)
    air, filtered = k.svf_coefficients(params), np.arange(n_bands) != 0
    want, want_send = np.zeros((n + silent, channels)), np.zeros(n + silent)
    buses, sends, _ = k.ref_far_mix(*voices, n_bands, 0, step, a, n)
    for b in range(2 * n_bands):
        for ch in range(channels):
            y = np.append(buses[b, :, ch], np.zeros(silent))
            if filtered[b % n_bands]:
                y = k.svf_cascade(y, air[b % n_bands], np.zeros((sections, 2)), np.empty(len(y)))
            if b >= n_bands:
                y = k.onepole_cascade(y, np.full((len(y), 1), low), np.zeros(1), np.empty(len(y)))
            want[:, ch] += y
    for band in range(n_bands):
        y = np.append(sends[band], np.zeros(silent))
        want_send += k.svf_cascade(y, air[band], np.zeros((sections, 2)), np.empty(len(y))) if filtered[band] else y
    states = (np.zeros((2 * n_bands, sections, 2, channels)), np.zeros((2 * n_bands, channels)),
              np.zeros((n_bands, sections, 2, 1)))
    out, send, peaks = np.zeros((n + silent, channels)), np.zeros((n + silent, 1)), np.zeros_like(voices[8])
    k.far_field(*voices, 0, step, a, block, air, filtered, low, *states, out[:n], send[:n], peaks)
    nobody = [x[:0] if isinstance(x, np.ndarray) and i else x for i, x in enumerate(voices)]
    k.far_field(*nobody, 0, step, a + n, block, air, filtered, low, *states, out[n:], send[n:], peaks[:0])
    assert np.allclose(out, want, atol=1e-9) and np.allclose(send[:, 0], want_send, atol=1e-9)
    assert np.abs(out[n:]).max() > 1e-6


def test_spread_matches_reference_from_any_stretch_of_control_points():
    grid = ControlGrid(start=-96, count=30, rate=RATE)
    values, y = rng.uniform(-1, 1, (grid.count, 3)), rng.standard_normal(2000)
    mask = np.zeros(grid.count + 2)
    mask[[7, 8, 20]] = 1
    for a, b in ((-150, 1500), (0, 48), (431, 432), (900, 1420)):  # beyond both ends, one step, one sample, a stretch
        out, points = np.full((b - a, 5), 9.0), grid.between(a, b)
        grid.spread(y[: b - a], values[points], points.start, a, out, 1, jumps=[7, 8, 20])
        assert np.allclose(out[:, 1:4], k.ref_spread(y[: b - a], values, mask, grid.start, grid.step, a), atol=1e-12)
        assert np.allclose(out[:, 1:4], y[: b - a, None] * grid.linear(values, a, b, [7, 8, 20]), atol=1e-12)
        assert (out[:, [0, 4]] == 9.0).all()


def test_svf_cascade_matches_the_bilinear_transform():
    # constant parameters: the TPT sections equal the direct-form bilinear transform of H(s), in one
    # call or chunk by chunk, with a parameter track or fixed
    x = rng.standard_normal(3000)
    params = np.array([[0.3, 0.6, 0.0, 0.05], [0.9, 1.2, 0.4, 0.2]])
    want = k.ref_svf_cascade(x, np.broadcast_to(params, (len(x),) + params.shape))
    coef = k.svf_coefficients(params)
    whole = k.svf_cascade(x, coef, np.zeros((2, 2)), np.empty(len(x)))
    st = np.zeros((2, 2))
    parts = np.concatenate([k.svf_cascade(x[:1234], coef, st, np.empty(1234)),
                            k.svf_cascade(x[1234:], coef, st, np.empty(len(x) - 1234))])
    track = k.svf_cascade_track(x, 0, 1000, np.array([0.0, 10.0]), np.stack([coef, coef]), np.zeros((2, 2)),
                                np.empty(len(x)))
    assert np.allclose(whole, want, atol=1e-9)
    assert np.array_equal(parts, whole) and np.allclose(track, whole, atol=1e-12)


def test_svf_track_interpolates_between_control_points():
    # the coefficients stepped per sample equal the per-sample interpolation, in one call or in chunks
    x = rng.standard_normal(2000)
    times = np.array([0.0, 0.4, 0.5, 1.3, 2.0])
    params = np.stack([[[0.2 + 0.1 * i, 0.7, 0.0, 0.1 * i]] for i in range(5)])
    coef = k.svf_coefficients(params)
    whole = k.svf_cascade_track(x, 0, 1000, times, coef, np.zeros((1, 2)), np.empty(len(x)))
    st = np.zeros((1, 2))
    parts = np.concatenate([k.svf_cascade_track(x[:777], 0, 1000, times, coef, st, np.empty(777)),
                            k.svf_cascade_track(x[777:], 777, 1000, times, coef, st, np.empty(len(x) - 777))])
    tt = np.arange(len(x)) / 1000
    per = np.stack([np.stack([np.interp(tt, times, coef[:, 0, q]) for q in range(4)], axis=1)], axis=1)
    st, want = np.zeros((1, 2)), np.empty(len(x))
    for i in range(len(x)):
        k.svf_cascade(x[i:i + 1], np.ascontiguousarray(per[i]), st, want[i:i + 1])
    assert np.allclose(whole, want, atol=1e-9) and np.allclose(parts, whole, atol=1e-12)


def test_hermite_passes_through_samples():
    buf = rng.standard_normal(50)
    pos = np.arange(2, 48, dtype=float)
    assert np.allclose(k.read_hermite4(buf, pos, np.empty(len(pos))), buf[2:48])


def test_sinc_matches_direct_evaluation():
    buf = rng.standard_normal(300)
    pos = rng.uniform(40, 260, 200)
    rate = rng.uniform(0.5, 3.0, 200)
    table = k.sinc_table()
    got = k.read_sinc(buf, pos, rate, table, k.SINC_ZERO_CROSSINGS, k.SINC_TABLE_PER_CROSSING, k.SINC_CUTOFF,
                      np.empty(len(pos)))
    assert np.allclose(got, k.ref_read_sinc(buf, pos, rate), atol=2e-5)


def _sine_read_error_db(read, fs, f, oversample, prefilter=None):
    """RMS error (dB re. signal) reading a sine at fractional positions with a varying rate."""
    fe = fs * oversample
    n = np.arange(int(0.2 * fe))
    buf = np.sin(2 * np.pi * f * n / fe)
    if prefilter is not None:
        buf = np.convolve(buf, prefilter, mode="same")
    t_out = 0.05 + np.arange(int(0.1 * fs)) / fs * (1 + 0.05 * np.sin(np.arange(int(0.1 * fs)) / 300))
    pos = t_out * fe
    y = read(buf, pos)
    err = y - np.sin(2 * np.pi * f * t_out)
    return 20 * np.log10(np.sqrt(np.mean(err ** 2)) / np.sqrt(0.5))


@pytest.mark.parametrize("f", [1000, 10000, 18000])
def test_optimal2x_with_preemphasis_reads_oversampled_input_accurately(f):
    pre = k.optimal2x_preemphasis()
    assert len(pre) == k.OPT2X_PREEMPHASIS_TAPS and np.allclose(pre, pre[::-1])
    opt = _sine_read_error_db(lambda b, p: k.read_optimal2x(b, p, np.empty(len(p))), 48000, f, 2, pre)
    assert opt < -85, opt


def test_hermite_on_plain_input_is_poor_at_high_frequencies():
    her = _sine_read_error_db(lambda b, p: k.read_hermite4(b, p, np.empty(len(p))), 48000, 10000, 1)
    assert her > -30, her  # why the standard path oversamples (research/experiments/E03-interpolators.md)


def test_sinc_lowers_cutoff_when_reading_fast():
    fs = 48000
    n = np.arange(fs)
    buf = np.sin(2 * np.pi * 18000 * n / fs)  # 18 kHz: read at rate 2 it would alias to 12 kHz
    pos = 2000 + np.arange(4000) * 2.0
    table = k.sinc_table()
    fast = k.read_sinc(buf, pos, np.full(len(pos), 2.0), table, k.SINC_ZERO_CROSSINGS, k.SINC_TABLE_PER_CROSSING,
                       k.SINC_CUTOFF, np.empty(len(pos)))
    slow = k.read_sinc(buf, 2000 + np.arange(4000) * 1.0, np.ones(4000), table, k.SINC_ZERO_CROSSINGS,
                       k.SINC_TABLE_PER_CROSSING, k.SINC_CUTOFF, np.empty(4000))
    assert np.sqrt(np.mean(fast ** 2)) < 1e-3  # suppressed, not aliased
    assert np.sqrt(np.mean(slow ** 2)) == pytest.approx(np.sqrt(0.5), rel=0.01)  # passband at rate 1


def test_onepole_cascade_matches_reference_and_chunks():
    x = rng.standard_normal(1000)
    gains = rng.uniform(0.05, 0.95, (1000, 3))
    whole = k.onepole_cascade(x, gains, np.zeros(3), np.empty(1000))
    assert np.allclose(whole, k.ref_onepole_cascade(x, gains, np.zeros(3)), atol=1e-12)
    state = np.zeros(3)
    parts = [k.onepole_cascade(x[a:b], gains[a:b], state, np.empty(b - a)) for a, b in ((0, 333), (333, 1000))]
    assert np.array_equal(np.concatenate(parts), whole)


def test_onepole_gain_one_passes_signal():
    x = rng.standard_normal(100)
    assert np.allclose(k.onepole_cascade(x, np.ones((100, 2)), np.zeros(2), np.empty(100)), x)


def test_onepole_that_closes_after_a_long_time_open_gives_no_burst():
    """Its state is the last input, not all the noise near half the rate that has passed since it opened."""
    x = 0.1 * rng.standard_normal(20 * RATE)
    gains = np.where(np.arange(len(x)) < 19 * RATE, 1.0, 0.97)[:, None]
    y = k.onepole_cascade(x, gains, np.zeros(1), np.empty(len(x)))
    assert np.allclose(y[-RATE - 50:], k.ref_onepole_cascade(x, gains, np.zeros(1))[-RATE - 50:], atol=1e-12)
    assert np.abs(y[19 * RATE:19 * RATE + 400]).max() < 0.5  # 7.1 with a state that alternates


def test_first_order_matches_reference_and_chunks():
    x = rng.standard_normal(500)
    b0, b1 = rng.uniform(0.5, 1.5, 500), rng.uniform(-0.5, 0.5, 500)
    whole = k.first_order(x, b0, b1, -0.6, np.zeros(2), np.empty(500))
    assert np.allclose(whole, k.ref_first_order(x, b0, b1, -0.6, np.zeros(2)), atol=1e-12)
    state = np.zeros(2)
    parts = [k.first_order(x[a:b], b0[a:b], b1[a:b], -0.6, state, np.empty(b - a)) for a, b in ((0, 100), (100, 500))]
    assert np.array_equal(np.concatenate(parts), whole)
