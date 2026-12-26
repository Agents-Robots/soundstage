"""Directed sources (FR-7): the cone's level and tone towards the listener, and what the environment gets."""

import numpy as np
import pytest
from scipy.signal import welch

from soundstage.engine import directivity, filters, render
from soundstage.engine.scene import load_scene

from conftest import RATE, rms_db

SETTINGS = {"panner": "amplitude", "air_absorption": 0.0, "cull_db": None, "pan_reference": "camera"}
CONE = {"cone_inner_deg": 60.0, "cone_outer_deg": 240.0, "cone_outer_gain_db": -20.0}
TOWARD, AWAY = (0.0, -1.0, 0.0), (0.0, 1.0, 0.0)
FRAMES = 90


def params(**changes) -> dict:
    return {**CONE, "cone_size_m": None, **changes}


@pytest.fixture
def noise(wav):
    return wav("noise.wav", 0.1 * np.random.default_rng(1).standard_normal(RATE * 2))


@pytest.fixture
def click_ir(wav):
    """An impulse response of one sample: the reverb stem is the send."""
    x = np.zeros((4800, 2))
    x[0] = 1.0
    return wav("ir.wav", x)


@pytest.fixture
def shot(make_scene, noise):
    """The scene with a noise source 10 m in front of the listener that points along ``forward``
    ((3,) or per baked sample)."""

    def make(forward, source=(), settings=(), **options):
        directions = np.tile(np.asarray(forward, dtype=float), (FRAMES + 1, 1)) if np.ndim(forward) == 1 else np.asarray(forward)
        return make_scene([{"sample": noise, "loop_phase": 0.0, "ref_distance": 10.0, **CONE, **dict(source)}], [[0.0, 10.0, 0.0]],
                          frame_end=FRAMES, src_fwd=directions[:, None, :], settings={**SETTINGS, **dict(settings)}, **options)

    return make


def turning(frames: int = FRAMES) -> np.ndarray:
    a = np.linspace(0.0, 2.0 * np.pi, frames + 1)
    return np.stack([np.sin(a), -np.cos(a), np.zeros_like(a)], axis=1)


@pytest.mark.parametrize("inner, outer, outside", [
    (360, 360, -12), (60, 240, -20), (0, 360, -30), (90, 90, -6), (0, 0, -9), (180, 60, -12), (0, 180, -100), (20, 280, 3)])
def test_radiated_gain_is_the_mean_over_the_sphere(inner, outer, outside):
    p = params(cone_inner_deg=float(inner), cone_outer_deg=float(outer), cone_outer_gain_db=float(outside))
    b = (np.arange(200000) + 0.5) * np.pi / 200000
    power = np.sum(directivity.beam(p, np.cos(b)) ** 2 * np.sin(b)) * np.pi / 200000 / 2
    assert directivity.radiated_gain(p) == pytest.approx(np.sqrt(power), rel=1e-4)


def test_the_bass_goes_around_a_source_with_a_size(shot):
    size = 0.3
    front, back = (render.render(shot(way, {"cone_size_m": size})).audio[RATE // 2:, 0] for way in (TOWARD, AWAY))
    f, a = welch(front, RATE, nperseg=2048)
    _, b = welch(back, RATE, nperseg=2048)
    band = (f > 60) & (f < 12000)
    x2 = (f[band] / directivity.corner_hz(size, 343.2)) ** 2
    expected = 10 * np.log10((1 + 0.01 * x2) / (1 + x2))
    assert np.abs(10 * np.log10(b[band] / a[band]) - expected).max() < 0.5
    assert expected[0] > -0.2 and expected[-1] < -19.5


def test_without_a_size_the_cone_holds_for_all_frequencies(shot):
    front, back = (render.render(shot(way)).audio for way in (TOWARD, AWAY))
    assert np.allclose(back, 0.1 * front, rtol=0, atol=1e-6)


def test_a_point_sounds_alike_in_all_directions(shot):
    front, back = (render.render(shot(way, {"cone_size_m": 0.002})).audio for way in (TOWARD, AWAY))
    assert np.array_equal(front, back)


def test_the_corner_follows_the_doppler_shift(make_scene):
    grid = type("Grid", (), {"linear": None})()
    p, rate = params(cone_size_m=0.2), np.array([0.5, 1.0, 2.0])
    spectrum = (np.array([1000.0]), np.array([1.0]))
    beam = directivity.Directivity.of(p, -np.ones(3), True, spectrum, 343.0, grid, rate, RATE, np.array([], dtype=int))
    assert np.allclose(beam.stage().gains, filters.tpt_gain(343.0 / (np.pi * 0.2) * rate, RATE))


@pytest.mark.parametrize("size", [None, 0.3])
def test_the_environment_gets_what_goes_in_all_directions(shot, click_ir, size):
    source, settings = {"cone_size_m": size}, {"reverb": click_ir}
    front, back = (render.render(shot(way, source, settings), stems=True).stems["reverb"][RATE:] for way in (TOWARD, AWAY))
    whole = render.render(shot(TOWARD, {**source, "cone_inner_deg": 360.0, "cone_outer_deg": 360.0}, settings),
                          stems=True).stems["reverb"][RATE:]
    assert np.array_equal(front, back)
    f, a = welch(front[:, 0], RATE, nperseg=2048)
    _, b = welch(whole[:, 0], RATE, nperseg=2048)
    high = 20 * np.log10(directivity.radiated_gain(params()))
    level = 10 * np.log10(a / b)
    assert level[(f > 9000) & (f < 15000)] == pytest.approx(high, abs=0.1)
    assert level[(f > 40) & (f < 80)] == pytest.approx(high if size is None else 0.0, abs=0.2)


def test_with_the_older_send_laws_the_environment_gets_what_the_listener_gets(shot, click_ir):
    settings = {"reverb": click_ir, "reverb_send_law": "revised"}
    front, back = (render.render(shot(way, (), settings), stems=True).stems["reverb"][RATE:] for way in (TOWARD, AWAY))
    assert rms_db(back[:, 0]) - rms_db(front[:, 0]) == pytest.approx(-20.0, abs=0.01)


@pytest.mark.parametrize("size", [None, 0.3])
@pytest.mark.parametrize("law", ["power", "revised"])
def test_the_far_field_has_the_level_of_the_full_chain(shot, click_ir, tiers, size, law):
    tiers(lambda i, c: False)
    scene = shot(turning(), {"cone_size_m": size}, {"reverb": click_ir, "reverb_send_law": law})
    far = render.render(scene, stems=True)
    near = render.render(load_scene(scene.path, {"detail_voices": None}), stems=True)
    assert far.lod["far_sources"] == 1
    for stem in ("sfx", "reverb"):
        a, b = (np.array([rms_db(part[:, 0]) for part in np.array_split(out.stems[stem][RATE // 4:], 12)]) for out in (near, far))
        # short pieces of a noise with little treble differ by chance
        assert np.abs(a - b).max() < (0.05 if size is None else 0.6) and abs(np.mean(a - b)) < 0.15, stem


def test_a_cut_goes_on_with_the_tone_of_the_send(shot, click_ir):
    """Two cameras on opposite sides, as far from the source: what the environment gets does not change."""
    source, settings = {"cone_size_m": 0.3}, {"reverb": click_ir}
    there = np.tile(np.eye(4), (FRAMES + 1, 1, 1))
    there[:, :3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
    there[45:, :3, :3] = [[-1, 0, 0], [0, 0, 1], [0, 1, 0]]  # looks back at the source
    there[45:, :3, 3] = [0.0, 20.0, 0.0]
    cut = render.render(shot(TOWARD, source, settings, listener=there, cuts=[46.0]), stems=True)
    steady = render.render(shot(TOWARD, source, settings), stems=True)
    a, b = (x.stems["reverb"][:, 0] for x in (cut, steady))
    differs = np.flatnonzero(np.abs(a - b) > 1e-6)
    fade = np.arange(differs[0], differs[0] + 480)
    assert differs[-1] <= fade[-1]
    w = (np.arange(480) + 0.5) / 480 * np.pi / 2  # the crossfade at a cut
    assert rms_db(a[fade] - b[fade] * (np.sin(w) + np.cos(w))) - rms_db(b[fade]) < -20.0
    direct = cut.audio[RATE:RATE * 5 // 2, 0]
    assert np.abs(np.diff(direct)).max() < 1.0  # and the direct sound goes on without a burst


@pytest.mark.parametrize("forward", [TOWARD, AWAY])
def test_the_filters_tell_the_culling_estimate_what_they_pass(forward):
    grid = type("Grid", (), {"linear": None})()
    p, f = params(cone_size_m=0.3), np.array([50.0, 400.0, 3000.0, 12000.0])
    cosine = np.full(4, -np.dot(forward, (0.0, 1.0, 0.0)))
    beam = directivity.Directivity.of(p, cosine, True, (f, np.full(4, 0.25)), 343.2, grid, np.ones(4), RATE,
                                      np.array([], dtype=int))
    x2 = (f / directivity.corner_hz(0.3, 343.2)) ** 2
    for stage, gain in ((beam.stage(), directivity.beam(p, cosine)[0]), (beam.send_stage(), directivity.radiated_gain(p))):
        assert np.allclose(stage.power_response(f, np.arange(4))[0], (1 + gain ** 2 * x2) / (1 + x2), rtol=0.06)
    assert np.allclose(beam.level ** 2, np.mean((1 + directivity.beam(p, cosine)[0] ** 2 * x2) / (1 + x2)))
