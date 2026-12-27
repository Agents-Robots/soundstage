"""Two ears of a measured head: times, levels and tone for known directions, and a set of measurements that is known."""

import math

import numpy as np
import pytest
from scipy.signal import fftconvolve

from soundstage.cli import main
from soundstage.engine import ambisonics, hrtf, kernels, output, panning, render, reverb
from soundstage.engine.control import ControlGrid

from conftest import RATE, rms_db

EARS = {"panner": "binaural"}
OUT_THERE = {"panner": "binaural", "detail_voices": 1}
PAIRS = [([10.0, 3.0, 2.0], [-10.0, 3.0, 2.0]), ([4.0, -8.0, -1.0], [-4.0, -8.0, -1.0])]


@pytest.fixture
def noise(wav):
    return wav("noise.wav", 0.1 * np.random.default_rng(1).standard_normal(2 * RATE))


def third_db(x: np.ndarray, f: float) -> float:
    """Level of ``x`` in the third octave round ``f``."""
    spectrum = np.abs(np.fft.rfft(x)) ** 2
    at = np.fft.rfftfreq(len(x), 1 / RATE)
    return 10 * math.log10(spectrum[(at > f / 2 ** (1 / 6)) & (at < f * 2 ** (1 / 6))].sum())


def later_ms(left: np.ndarray, right: np.ndarray) -> float:
    """By how much the left ear hears it later, below 1.5 kHz."""
    n = len(left)
    f = np.fft.rfftfreq(n, 1 / RATE)
    cross = np.fft.rfft(right) * np.fft.rfft(left).conj() * ((f > 200) & (f < 1500))
    c = np.fft.irfft(cross, 8 * n)
    reach = 8 * 60
    c = np.concatenate([c[-reach:], c[:reach + 1]])
    return -(int(c.argmax()) - reach) / 8 / RATE * 1000


def made_up_head(q: np.ndarray, rate: int = RATE) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Impulse responses (n, 2, 256) with gains and delays (n, 2) that follow a simple rule."""
    side = np.stack([-q[:, 0], q[:, 0]], axis=1)  # towards the ear
    gain, late = 1.0 + 0.5 * side, 40.0 - 12.0 * side
    t = np.arange(256)
    ir = np.sinc(t - late[..., None]) * gain[..., None]
    return ir, gain, (late - 40.0) / rate


# ---------------------------------------------------------------- the head


def test_a_set_that_is_known():
    q = hrtf.sphere(900)
    ir, gain, late = made_up_head(q)
    head = hrtf.fit(hrtf.Measured("made up", RATE, 2.0, q, ir, np.full((900, 2), 0.01)), RATE)
    at = hrtf.sphere(37)
    _, gain, late = made_up_head(at)
    assert head.delay(at) == pytest.approx(late, abs=1e-6)  # the constant part belongs to the measurement
    f = np.array([200.0, 1000.0, 5000.0, 15000.0])
    for ear in range(2):
        got = np.abs(hrtf._spectrum(head.filters(at, ear), RATE, f))
        assert got == pytest.approx(np.repeat(gain[:, ear, None] / math.sqrt(1 + 0.25 / 3), 4, axis=1), rel=0.01)


@pytest.mark.parametrize("rate", [44100, 48000, 96000])
def test_the_head_that_comes_along(rate):
    """Every ear hears all directions together with a flat spectrum; the ears are 0.7 ms apart."""
    head = hrtf.head(None, rate)
    q = hrtf.sphere(500)
    f = np.geomspace(100, 16000, 30)
    for ear in range(2):
        mean = 10 * np.log10((np.abs(hrtf._spectrum(head.filters(q, ear), rate, f)) ** 2).mean(axis=0))
        assert np.abs(mean).max() < 1.0 and np.abs(mean[f < 4000]).max() < 0.2
    right, ahead = np.array([[1.0, 0, 0]]), np.array([[0, 0, -1.0]])
    apart = -np.diff(head.delay(right)[0])[0]
    assert 0.6e-3 < apart < 0.85e-3 and np.diff(head.delay(ahead)[0])[0] == pytest.approx(0.0, abs=1e-9)
    mirrored = q * [-1.0, 1.0, 1.0]
    assert head.filters(q, 0) == pytest.approx(head.filters(mirrored, 1), abs=1e-12)
    assert head.delay(q)[:, 0] == pytest.approx(head.delay(mirrored)[:, 1], abs=1e-12)


def sofa(path, q, ir, rate=RATE, **more):
    h5py = pytest.importorskip("h5py")
    azimuth = np.degrees(np.arctan2(-q[:, 0], -q[:, 2])) % 360
    place = np.stack([azimuth, np.degrees(np.arcsin(np.clip(q[:, 1], -1, 1))), np.full(len(q), 1.4)], axis=1)
    if more.get("cartesian"):
        place = 1.4 * np.stack([-q[:, 2], -q[:, 0], q[:, 1]], axis=1)
    with h5py.File(path, "w") as file:
        file.attrs["SOFAConventions"] = np.bytes_("SimpleFreeFieldHRIR")
        file["Data.IR"] = ir
        file["Data.SamplingRate"] = np.array([float(rate)])
        file["Data.Delay"] = np.array([[3.0, 5.0]])
        file["SourcePosition"] = place
        file["SourcePosition"].attrs["Type"] = "cartesian" if more.get("cartesian") else "spherical"
    return path


@pytest.mark.parametrize("cartesian", [False, True])
def test_a_sofa_file(tmp_path, cartesian):
    q = hrtf.sphere(300)
    ir, _, late = made_up_head(q)
    got = hrtf.read_sofa(sofa(tmp_path / "own.sofa", q, ir, cartesian=cartesian))
    assert got.q == pytest.approx(q, abs=1e-9) and np.array_equal(got.ir, ir)
    assert (got.rate, got.distance) == (RATE, pytest.approx(1.4))
    assert got.delay[7] == pytest.approx([3 / RATE, 5 / RATE])
    head = hrtf.head(str(tmp_path / "own.sofa"), RATE)
    assert np.diff(head.delay(q)).ravel() == pytest.approx(np.diff(late).ravel() + 2 / RATE, abs=2e-6)


def test_files_that_are_none(tmp_path, make_scene, noise, capsys):
    scene = make_scene([{"sample": noise}], [[0, 5, 0]], settings=EARS)

    def refused(name):
        assert main(["render", str(scene.path), "-o", str(tmp_path / "m.wav"), "--set", f"hrtf={tmp_path / name}"]) == 1
        return capsys.readouterr().err

    assert "no such file" in refused("missing.sofa")
    pytest.importorskip("h5py")
    (tmp_path / "text.sofa").write_text("no measurements here")
    assert "not a SOFA file" in refused("text.sofa")
    q = hrtf.sphere(300)
    ir = made_up_head(q)[0]
    sofa(tmp_path / "few.sofa", q[:20], ir[:20])
    assert "20 directions" in refused("few.sofa")
    sofa(tmp_path / "one.sofa", q, ir[:, :1])
    assert "two ears" in refused("one.sofa")
    a = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    ring = np.stack([np.sin(a), 0 * a, -np.cos(a)], axis=1)
    sofa(tmp_path / "ring.sofa", ring, made_up_head(ring)[0])
    assert "all sides" in refused("ring.sofa")


def test_without_h5py(tmp_path, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "h5py", None)
    (tmp_path / "own.sofa").write_bytes(b"")
    with pytest.raises(ValueError, match=r"pip install 'soundstage\[hrtf\]'"):
        hrtf.head(str(tmp_path / "own.sofa"), RATE)


# ---------------------------------------------------------------- a source


@pytest.mark.parametrize("taps", [16, 19])
def test_taps_that_change_against_numpy(taps):
    rng = np.random.default_rng(3)
    grid = ControlGrid(100, 31, RATE)
    filters = rng.standard_normal((grid.count, taps))
    jumps = [12]
    x = rng.standard_normal(1440)
    expected = kernels.ref_fir_track(x, filters, np.isin(np.arange(31), jumps), grid.start, grid.step, 100)
    whole = grid.convolve(x, filters, 0, 100, np.zeros(taps - 1), jumps)
    assert whole == pytest.approx(expected, abs=1e-12)
    state, parts = np.zeros(taps - 1), []
    for a, b in ((0, 7), (7, 500), (500, 501), (501, 1440)):
        part = grid.between(100 + a, 100 + b)
        parts.append(grid.convolve(x[a:b], filters[part], part.start, 100 + a, state, jumps))
    assert np.array_equal(np.concatenate(parts), whole)


@pytest.mark.parametrize("points, rows, columns", [(1, 1, 1), (33, 81, 2), (70, 256, 128), (40, 18, 5)])
def test_a_product_in_one_thread(points, rows, columns):
    rng = np.random.default_rng(4)
    weights, table = rng.standard_normal((points, rows)), rng.standard_normal((rows, columns))
    assert kernels.combine(weights, table, np.empty((points, columns))) == pytest.approx(weights @ table, abs=1e-12)


@pytest.mark.parametrize("place", [[0, 10, 0], [6, 8, 0], [10, 0, 0], [-7, -7, 0], [0, -10, 0], [3, 4, 8], [-5, 5, -6]])
def test_what_each_ear_hears_is_the_filter_of_the_direction(make_scene, wav, place):
    """A loop of a second, heard for a second: the same spectrum wherever it starts."""
    x = 0.1 * np.random.default_rng(1).standard_normal(RATE)
    settings = {**EARS, "air_absorption": 0.0}
    source = {"sample": wav("loop.wav", x), "loop_crossfade": 0.0, "ref_distance": 100.0}
    audio = render.render(make_scene([source], [place], settings=settings)).audio
    head = hrtf.head(None, RATE)
    q = np.array([[place[0], place[2], -place[1]]]) / np.linalg.norm(place)
    heard = []
    for ear, late in enumerate(head.delay(q)[0]):
        turn = np.exp(-2j * np.pi * late * np.fft.rfftfreq(RATE, 1 / RATE))
        heard.append(np.fft.irfft(np.fft.rfft(x) * turn * np.fft.rfft(math.sqrt(0.5) * head.filters(q, ear)[0], RATE)))
        for f in (125, 500, 1000, 2000, 4000, 8000, 12000):
            assert third_db(audio[RATE // 2: 3 * RATE // 2, ear], f) == pytest.approx(third_db(heard[ear], f), abs=0.05), (ear, f)
    assert later_ms(*audio[RATE // 2: 3 * RATE // 2].T) == pytest.approx(later_ms(*heard), abs=0.003)


def test_left_and_right_are_mirrored(make_scene, noise):
    for one, other in PAIRS:
        a, b = (render.render(make_scene([{"sample": noise}], [p], settings=EARS)).audio for p in (one, other))
        assert a[:, ::-1] == pytest.approx(b, abs=1e-7)
        assert rms_db(a[:, 1]) - rms_db(a[:, 0]) > 5


def test_as_loud_as_in_stereo(make_scene, noise):
    """From all sides together."""
    power = {"binaural": [], "amplitude": []}
    for q in hrtf.sphere(24):
        for panner, got in power.items():
            scene = make_scene([{"sample": noise}], [10 * q], frame_end=15, settings={"panner": panner, "rear_gain_db": 0.0})
            got.append(np.mean(render.render(scene).audio ** 2) * 2)
    assert 10 * math.log10(np.mean(power["binaural"]) / np.mean(power["amplitude"])) == pytest.approx(0.0, abs=0.5)


def test_above_and_behind_sound_different(make_scene, noise):
    """The same for both ears, so that only the tone tells them from what is ahead."""
    tones = []
    for place in ([0, 10, 0], [0, -10, 0], [0, 0, 10]):
        x = render.render(make_scene([{"sample": noise}], [place], settings=EARS)).audio
        assert x[:, 0] == pytest.approx(x[:, 1], abs=1e-9)
        tones.append([third_db(x[:, 0], f) for f in (1000, 3150, 8000, 12500)])
    for a, b in ((0, 1), (0, 2), (1, 2)):
        assert np.abs(np.subtract(tones[a], tones[b])).max() > 6


def test_close_to_an_ear(make_scene, noise):
    """The other one hears less of it than at the distance at which the head was measured; the near one no more."""
    def ears(d, near):
        scene = make_scene([{"sample": noise, "distance_model": "none"}], [[d, 0, 0]],
                           settings={**EARS, "near_ild": near, "air_absorption": 0.0})
        return [rms_db(x) for x in render.render(scene).audio.T]

    far, close, half = ears(3.0, 1.0), ears(0.25, 1.0), ears(0.25, 0.5)
    more = float(panning.near_ild_db(np.array(0.25), 0.0875) - panning.near_ild_db(np.array(1.2), 0.0875))
    assert more > 3
    assert np.subtract(close, far) == pytest.approx([-more, 0.0], abs=0.1)
    assert np.subtract(half, far) == pytest.approx([-more / 2, 0.0], abs=0.1)
    assert ears(1.5, 1.0) == pytest.approx(far, abs=0.02)


def test_through_the_head_and_over_a_cut(make_scene, sine):
    """No click in either case: nothing above the tone."""
    from scipy.signal import butter, sosfilt

    t = np.linspace(0, 2, 61)
    through = np.stack([6 * (t - 1), 0 * t, 0 * t], axis=1)[:, None]
    listener = np.repeat(np.eye(4)[None], 61, axis=0)
    listener[:, :3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
    turned = listener.copy()
    turned[31:, :3, :3] = [[0, 0, 1], [1, 0, 0], [0, 1, 0]]
    high = butter(6, 6000, "high", fs=RATE, output="sos")
    for scene in (make_scene([{"sample": sine, "doppler": 0.0, "distance_model": "none"}], through, settings=EARS),
                  make_scene([{"sample": sine}], [[5, 5, 0]], settings=EARS, listener=turned, cuts=(32,))):
        x = render.render(scene).audio
        rest = np.abs(sosfilt(high, x[4800:], axis=0)[4800:])
        assert rest.max() < 10 ** (-55 / 20) * np.abs(x).max()


def test_the_decoder_piece_by_piece():
    decoder = hrtf.decoder_for(None, RATE)
    x = np.random.default_rng(5).standard_normal((20000, 16))
    whole = np.stack([sum(fftconvolve(x[:, c], decoder.taps[c, :, ear]) for c in range(16)) for ear in range(2)], axis=1)
    ears = hrtf.Ears(decoder)
    parts = [ears.process(x[a:b]) for a, b in ((0, 50), (50, 51), (51, 9000), (9000, 20000))]
    assert np.concatenate(parts) == pytest.approx(whole[:20000], abs=1e-11)
    assert ears.tail == pytest.approx(whole[20000:], abs=1e-11)


def test_chunks_change_nothing(make_scene, noise, monkeypatch):
    t = np.linspace(0, 2, 61)
    way = np.stack([np.stack([20 * np.sin(k + t), 20 * np.cos(k + t), 3 * t], axis=1) for k in range(3)], axis=1)
    settings = {**EARS, "reverb": "hangar"}
    whole = render.render(make_scene([{"sample": noise}] * 3, way, settings=settings)).audio
    monkeypatch.setattr(output, "CHUNK_BLOCKS", 300)
    parts = render.render(make_scene([{"sample": noise}] * 3, way, settings=settings)).audio
    assert parts == pytest.approx(whole, abs=1e-9 * np.abs(whole).max())


# ---------------------------------------------------------------- many sources and the echo


@pytest.mark.parametrize("place", [[0, 20, 0], [14, 14, 0], [20, 0, 0], [-10, -15, 5]])
def test_the_far_field_hears_with_the_same_ears(make_scene, noise, tiers, place):
    """Times and levels at both ears close to those of a source of its own; sums of many are what it is for."""
    near = render.render(make_scene([{"sample": noise}] * 2, [place] * 2, settings=EARS)).audio
    tiers(lambda i, c: False)
    far = render.render(make_scene([{"sample": noise}] * 2, [place] * 2, settings=OUT_THERE)).audio
    part = slice(RATE // 2, RATE)
    assert later_ms(*far[part].T) == pytest.approx(later_ms(*near[part].T), abs=0.06)
    for ear in range(2):
        assert later_ms(near[part, ear], far[part, ear]) == pytest.approx(0.0, abs=0.05)
        for f, within in ((250, 1.5), (1000, 2.0), (2000, 4.0)):
            assert third_db(far[part, ear], f) == pytest.approx(third_db(near[part, ear], f), abs=within), (ear, f)


def test_the_far_field_ends_with_its_tail(make_scene, wav, tiers):
    """What the decoder still holds when the last far source ends comes in the next chunk."""
    tiers(lambda i, c: False)
    x = 0.1 * np.random.default_rng(1).standard_normal(4 * RATE)
    scene = make_scene([{"sample": wav("long.wav", x), "mode": "once", "frame": 1}] * 2, [[0, 10, 0]] * 2, frame_end=180,
                       settings={**OUT_THERE, "cull_db": None})
    audio = render.render(scene).audio
    end = int((4 + 10 / 343.2) * RATE)
    assert np.abs(audio[end - 100: end]).max() > 0.001 and np.abs(audio[end + 300:]).max() < 1e-5


def test_the_echo_at_two_ears():
    """As loud as in stereo. The ears hear nearly the same of its low tones (in a field from all sides 0.9 of it is common
    to both at 125 Hz, E33), and something of their own of the high ones."""
    decoder = hrtf.decoder_for(None, RATE)
    stereo, env = reverb.environment("hangar", RATE), reverb.environment("hangar", RATE, decoder=decoder)
    late = slice(int(0.3 * RATE), int(2.5 * RATE))
    assert 10 * math.log10(np.sum(env.ir[late] ** 2) / np.sum(stereo.ir[late] ** 2)) == pytest.approx(0.0, abs=0.7)

    def coherence(ir, f):
        left, right = (np.fft.rfft(x) for x in ir[late].T)
        at = np.fft.rfftfreq(late.stop - late.start, 1 / RATE)
        band = (at > f / 2 ** 0.5) & (at < f * 2 ** 0.5)
        cross = np.sum((left * right.conj())[band])
        return abs(cross) / math.sqrt(np.sum(np.abs(left[band]) ** 2) * np.sum(np.abs(right[band]) ** 2))

    assert coherence(env.ir, 125) > 0.8 and coherence(env.ir, 2000) < 0.3
    assert coherence(stereo.ir, 125) < 0.3


def test_recorded_rooms(wav):
    """AmbiX goes through the ears; a recording for headphones or loudspeakers stays as it is."""
    rng = np.random.default_rng(2)
    ir = 0.1 * rng.standard_normal((4800, 9)) * np.exp(-np.arange(4800) / 800)[:, None]
    decoder = hrtf.decoder_for(None, RATE)
    env = reverb.environment(wav("second.wav", ir), RATE, decoder=decoder)
    inner = np.concatenate([ir, np.zeros((4800, 9))])
    expected = sum(np.stack([fftconvolve(inner[:, c], decoder.taps[c, :, ear]) for ear in range(2)], axis=1) for c in range(9))
    n = min(len(env.ir), 4800)
    assert env.ir[:n] == pytest.approx(expected[decoder.lead:decoder.lead + n], abs=1e-6)
    plain = reverb.environment(wav("two.wav", ir[:, :2]), RATE, decoder=decoder)
    assert plain.ir == pytest.approx(ir[:len(plain.ir), :2], abs=1e-7)


def test_the_decoder_keeps_the_power():
    """A sound from all sides, whatever the frequency, half of it at each ear."""
    decoder = hrtf.decoder_for(None, RATE)
    size = ambisonics.diffuse(decoder.order)
    spectrum = np.abs(np.fft.rfft(decoder.taps, 2048, axis=1)) ** 2 * size[:, None, None] ** 2
    f = np.fft.rfftfreq(2048, 1 / RATE)
    total = 10 * np.log10(2 * spectrum.sum(axis=0)[(f > 100) & (f < 16000)])
    assert np.abs(total).max() < 1.2


# ---------------------------------------------------------------- settings


def test_settings_that_do_nothing(make_scene, noise):
    def warnings(**settings):
        return [w for w in render.render(make_scene([{"sample": noise}], [[2, 8, 0]], frame_end=5, settings=settings)).warnings
                if "hrtf" in w or "pan_reference" in w]

    assert not warnings(panner="binaural")  # the screen is no matter of the ears: no frame edges needed
    assert "hrtf has no effect" in " ".join(warnings(hrtf="/no/where.sofa", pan_reference="camera"))
    assert "hrtf has no effect" in " ".join(warnings(hrtf="/no/where.sofa", panner="binaural", channels="ambisonic"))


def test_what_belongs_to_the_other_panners_changes_nothing(make_scene, noise):
    one = render.render(make_scene([{"sample": noise}], [[2, -8, 1]], settings=EARS)).audio
    other = render.render(make_scene([{"sample": noise}], [[2, -8, 1]], settings={
        **EARS, "rear_gain_db": -12.0, "rear_cutoff_hz": 500.0, "head_shadow": 0.0, "itd_scale": 0.0, "pan_law": "power",
        "ild_limit_db": None, "pan_reference": "camera"})).audio
    assert np.array_equal(one, other)
