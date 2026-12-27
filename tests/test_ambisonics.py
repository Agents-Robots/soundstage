"""Sound for 360° videos: AmbiX files with known directions, levels and reverberation."""

import math
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from scipy.special import sph_harm_y

from soundstage.cli import main
from soundstage.engine import ambisonics, layout, mix, panning, render, report, reverb

from conftest import RATE

HERE = {"channels": "ambisonic", "itd_scale": 1.0}


def sphere(n: int, seed: int = 1) -> np.ndarray:
    q = np.random.default_rng(seed).standard_normal((n, 3))
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def camera(azimuth_deg: float, elevation_deg: float) -> np.ndarray:
    """Direction in camera space (X right, Y up, -Z ahead); azimuth to the left, as in AmbiX."""
    a, e = math.radians(azimuth_deg), math.radians(elevation_deg)
    return np.array([-math.sin(a) * math.cos(e), math.sin(e), -math.cos(a) * math.cos(e)])


def aim(audio: np.ndarray) -> tuple[float, float]:
    """Azimuth and elevation that the first four channels of AmbiX point to: the mean intensity."""
    y, z, x = (float(np.sum(audio[:, 0] * audio[:, c])) for c in (1, 2, 3))
    return math.degrees(math.atan2(y, x)), math.degrees(math.atan2(z, math.hypot(x, y)))


def test_harmonics_against_scipy():
    q = sphere(200)
    got = ambisonics.encode(q, 7)
    azimuth, polar = np.arctan2(-q[:, 0], -q[:, 2]), np.arccos(q[:, 1])
    for degree in range(8):
        for m in range(degree + 1):  # scipy: orthonormal, with the Condon-Shortley sign
            y = sph_harm_y(degree, m, polar, azimuth) * (-1) ** m * math.sqrt(4 * math.pi / (2 * degree + 1))
            y *= 1.0 if m == 0 else math.sqrt(2.0)
            assert got[:, ambisonics.channel(degree, m)] == pytest.approx(y.real, abs=1e-12)
            if m:
                assert got[:, ambisonics.channel(degree, -m)] == pytest.approx(y.imag, abs=1e-12)


def test_ambix_as_published():
    """Channel order and signs of the first order: W, Y (left), Z (up), X (ahead); all of a degree together have the power
    of the first."""
    assert ambisonics.encode(camera(0, 0), 1) == pytest.approx([1, 0, 0, 1])
    assert ambisonics.encode(camera(90, 0), 1) == pytest.approx([1, 1, 0, 0])
    assert ambisonics.encode(camera(0, 90), 1) == pytest.approx([1, 0, 1, 0])
    assert layout.ambisonic(1).channels == ("W", "Y", "Z", "X")
    g = ambisonics.encode(sphere(50), 5)
    for degree in range(6):
        assert np.sum(g[:, degree ** 2: (degree + 1) ** 2] ** 2, axis=1) == pytest.approx(1.0)
    assert np.abs(g).max() <= 1.0 + 1e-12


def test_diffuse_is_the_mean_over_all_directions():
    g = ambisonics.encode(sphere(200_000), 3)
    assert np.sqrt(np.mean(g ** 2, axis=0)) == pytest.approx(ambisonics.diffuse(3), rel=0.01)


@pytest.mark.parametrize("azimuth, elevation", [(0, 0), (90, 0), (-90, 0), (180, 0), (30, 45), (-120, -60)])
def test_direction_and_level(make_scene, sine, azimuth, elevation):
    """A source at 10 m: the level of the plain distance law in W, and the direction as it is, whatever is behind or
    outside the picture."""
    scene = make_scene([{"sample": sine}], [list(10 * camera(azimuth, elevation) @ [[1, 0, 0], [0, 0, 1], [0, -1, 0]])],
                       settings=HERE)
    result = render.render(scene)
    assert result.audio.shape[1] == 4 and result.layout.name == "ambisonic"
    middle = result.audio[RATE // 2: RATE]
    got = aim(middle)
    assert (got[0] - azimuth + 180) % 360 - 180 == pytest.approx(0, abs=0.01)
    assert got[1] == pytest.approx(elevation, abs=0.01)
    stereo = render.render(make_scene([{"sample": sine}], [[0, 10, 0]], settings={"panner": "amplitude", "pan_reference": "camera"})).audio
    assert np.sqrt(np.mean(middle[:, 0] ** 2)) == pytest.approx(
        np.sqrt(np.mean(np.sum(stereo[RATE // 2: RATE] ** 2, axis=1))), rel=1e-3)


def test_higher_orders_begin_with_the_lower_ones(make_scene, sine):
    sources, places = [{"sample": sine}, {"sample": sine, "spatial": False}], [[3, 8, 2]]
    first = render.render(make_scene(sources, places, settings=HERE)).audio
    third = render.render(make_scene(sources, places, settings={**HERE, "ambisonic_order": 3})).audio
    assert third.shape[1] == 16
    assert third[:, :4] == pytest.approx(first, abs=1e-12)
    assert np.abs(third[:, 9:]).max() > 0.01 * np.abs(first).max()


def test_through_the_listener():
    """What passes through the camera, at 10 m/s, is heard from all sides on the way instead of jumping to the other one."""
    panner = panning.panner_for({"channels": "ambisonic", "ambisonic_order": 3, "head_radius": 0.0875})
    way = np.linspace(-1, 1, 201)[:, None] * camera(90, 0)
    g = panner.gains(way)
    assert g[:, 0] == pytest.approx(1.0)
    assert g[100, 1:] == pytest.approx(0.0, abs=1e-9)
    assert g[[0, -1], 1] == pytest.approx([-1, 1])
    assert np.abs(np.diff(g, axis=0)).max() < 0.25


def test_far_field_as_near(make_scene, sine, tiers):
    """In every channel as exact as the far field is in stereo."""
    n, t = 6, np.linspace(-0.3, 0.5, 61)
    places = np.stack([np.stack([20 * np.sin(k + t), 20 * np.cos(k + t), 5 * np.sin(2 * k + t)], axis=1)
                       for k in range(n)], axis=1)
    scene = make_scene([{"sample": sine}] * n, places, settings={**HERE, "ambisonic_order": 2, "detail_voices": None})
    near = render.render(scene).audio
    tiers(lambda i, c: False)
    far = render.render(make_scene([{"sample": sine}] * n, places,
                                   settings={**HERE, "ambisonic_order": 2, "detail_voices": 1})).audio
    error = np.sqrt(np.mean((far - near) ** 2, axis=0) / np.mean(near ** 2, axis=0))
    assert error.max() < 0.045 and np.ptp(error) < 0.002


def test_a_bed_comes_back_from_a_stereo_player(make_scene, wav):
    rng = np.random.default_rng(5)
    x = 0.1 * rng.standard_normal((2 * RATE, 2))
    scene = make_scene([{"sample": wav("bed.wav", x), "spatial": False}], [[0, 0, 0]], settings=HERE)
    stereo = make_scene([{"sample": wav("bed.wav", x), "spatial": False}], [[0, 0, 0]])
    a, expected = render.render(scene).audio, render.render(stereo).audio
    assert 0.5 * np.stack([a[:, 0] + a[:, 1], a[:, 0] - a[:, 1]], axis=1) == pytest.approx(expected, abs=1e-12)
    assert np.abs(a[:, 2:]).max() == 0.0


@pytest.mark.parametrize("name", ["hangar", "city_streets"])
def test_reverberation_from_all_sides(name):
    """As strong as in stereo, decaying as fast, and in every channel what a diffuse field has there."""
    stereo = reverb.environment(name, RATE)
    env = reverb.environment(name, RATE, layout=layout.ambisonic(2))
    assert env.ir.shape == (len(stereo.ir), 9)
    late = int(0.3 * RATE)
    power = np.sum(env.ir[late:] ** 2, axis=0)
    assert power[0] == pytest.approx(np.sum(stereo.ir[late:] ** 2), rel=0.1)
    assert np.sqrt(power / power[0]) == pytest.approx(ambisonics.diffuse(2), rel=0.1)
    c = np.corrcoef(env.ir[late:].T)
    assert np.abs(c - np.eye(9)).max() < 0.1


def test_reverberation_is_as_loud_as_in_stereo():
    """In the mid band by which the sends are set, over some environments: each is drawn at random."""
    more = []
    for name in ("alley", "arena", "cave", "city_streets", "forest", "hangar", "livingroom", "sewerpipe", "underwater"):
        env = [reverb.environment(name, RATE, layout=at) for at in (layout.STEREO, layout.ambisonic(1))]
        more.append(10 * math.log10(np.divide(*(reverb.mid_band_energy(e.layout.heard(e.ir), RATE) for e in env[::-1]))))
    assert np.mean(more) == pytest.approx(0.0, abs=0.5) and np.abs(more).max() < 2.5


def test_a_recorded_room(tmp_path, wav):
    """AmbiX files keep their directions; stereo ones come from the sides, as loud as in stereo."""
    ir = np.random.default_rng(2).standard_normal((4800, 16)) * np.exp(-np.arange(4800) / 800)[:, None]
    env = reverb.environment(wav("third.wav", 0.1 * ir), RATE, layout=layout.ambisonic(1))
    assert env.ir.shape[1] == 4 and np.corrcoef(env.ir[:, 3], ir[:len(env.ir), 3])[0, 1] > 0.999
    env = reverb.environment(wav("third.wav", 0.1 * ir), RATE, layout=layout.ambisonic(4))
    assert env.ir.shape[1] == 25 and not env.ir[:, 16:].any() and env.ir[:, 15].any()
    for channels in (1, 2):
        path = wav(f"{channels}.wav", 0.1 * ir[:, :channels])
        loud = [np.sum(e.layout.heard(e.ir) ** 2) for e in (
            reverb.environment(path, RATE), reverb.environment(path, RATE, layout=layout.ambisonic(1)))]
        assert loud[1] == pytest.approx(loud[0], rel=0.03)


def test_reverb_in_the_mix(make_scene, click):
    """The echo in W is as loud beside the direct sound as in stereo."""
    share = []
    for more in ({"pan_reference": "camera"}, HERE):
        scene = make_scene([{"sample": click}], [[0, 20, 0]], settings={"reverb": "hangar", "panner": "amplitude", **more})
        result = render.render(scene, stems=True)
        heard = result.layout.heard
        share.append(np.sum(heard(result.stems["reverb"]) ** 2) / np.sum(heard(result.stems["sfx"]) ** 2))
    assert 10 * math.log10(share[1] / share[0]) == pytest.approx(0, abs=1.0)


def test_loudness_is_that_of_the_first_channel(make_scene, sine):
    scene = make_scene([{"sample": sine}], [[2, 8, 1]], settings={**HERE, "ambisonic_order": 2})
    result = render.render(scene)
    info = mix.finish(result.audio, result.stems, result.rate, normalize=-16.0, limit=-1.0, layout=result.layout)
    assert "normalize_gain_db" in info
    got = report.metrics(result.audio, result.rate, result.layout)
    assert got["lufs_integrated"] == pytest.approx(-16.0, abs=0.05)
    assert got == {**report.metrics(result.audio[:, :1], result.rate), "true_peak_dbtp": got["true_peak_dbtp"]}
    whole = report.build_report(scene, result, Path("m.wav"), {})
    assert (whole["channels"], whole["channel_names"]) == ("ambisonic", "W Y Z X 2-2 2-1 2+0 2+1 2+2")


def test_files(make_scene, sine, tmp_path, capsys, monkeypatch):
    scene = make_scene([{"sample": sine}], [[2, 8, 1]])
    ambisonic = ["--set", "channels=ambisonic"]
    for name, more, channels in (("m.wav", [], 4), ("m.flac", [], 4), ("m3.wav", ["--set", "ambisonic_order=3"], 16)):
        assert main(["render", str(scene.path), "-o", str(tmp_path / name), *ambisonic, *more]) == 0
        assert sf.info(tmp_path / name).channels == channels
    for name, more, words in (("m.mp3", [], "stereo"), ("m.flac", ["--set", "ambisonic_order=3"], "8 channels")):
        assert main(["render", str(scene.path), "-o", str(tmp_path / name), *ambisonic, *more]) == 1
        err = capsys.readouterr().err
        assert words in err and ".wav" in err
    monkeypatch.setattr(mix, "WAV_BYTES", 1000)
    mix.write_wav(tmp_path / "large.wav", np.ones((1000, 4)) * 0.5, RATE, layout=layout.ambisonic(1))
    assert open(tmp_path / "large.wav", "rb").read(4) == b"RF64"
    assert sf.read(tmp_path / "large.wav")[0] == pytest.approx(0.5)


def test_what_depends_on_ears_and_screen_changes_nothing(make_scene, sine):
    one = render.render(make_scene([{"sample": sine}], [[2, -8, 1]], settings={"channels": "ambisonic"}))
    other = render.render(make_scene([{"sample": sine}], [[2, -8, 1]], settings={
        "channels": "ambisonic", "panner": "amplitude", "rear_gain_db": -12.0, "rear_cutoff_hz": 500.0, "head_shadow": 0.0,
        "pan_law": "power", "ild_limit_db": None, "pan_reference": "camera"}))
    assert np.array_equal(one.audio, other.audio)
    assert not [w for w in one.warnings if "pan_reference" in w]


def test_panner_for():
    assert type(panning.panner_for({"channels": "stereo", "panner": "amplitude", "pan_law": "sine"})).__name__ == "AmplitudePanner"
