"""The ground reflection (FR-72): the coefficient against the wave equation, renders against the formula,
changes of the ground, turbulence, the far field and culling."""

import numpy as np
import pytest
from scipy.integrate import quad_vec
from scipy.optimize import brentq
from scipy.signal import csd, welch

from soundstage import changes
from soundstage.engine import cull, geometry, ground, kernels, output, render
from soundstage.engine.control import ControlGrid
from soundstage.engine.geometry import Bounce, SceneGeometry
from soundstage.engine.scene import SceneError, load_scene

from conftest import RATE, listener_at, rms_db

C = 343.0
PLAIN = {"pan_reference": "camera", "panner": "amplitude", "air_absorption": 0.0, "cull_db": None, "detail_voices": None}
ASPHALT, GRASS = 20000.0, 200.0
EARS = 1.7


@pytest.fixture
def noise(wav):
    return wav("noise.wav", 0.2 * np.random.default_rng(1).standard_normal(RATE * 6))


@pytest.fixture
def calm(monkeypatch):
    monkeypatch.setattr(ground, "WIND_STRUCTURE", 0.0)
    monkeypatch.setattr(ground, "TEMPERATURE_STRUCTURE", 0.0)


def plane(resistivity, height=0.0):
    return (0.0, 0.0, 1.0, height, resistivity)


def standing(frames, height=EARS):
    return listener_at(np.tile([0.0, 0.0, height], (frames + 1, 1)))


def test_the_coefficient_solves_the_wave_equation():
    """Against the exact integral over image sources below the plane (Di and Gilbert 1993)."""
    for resistivity in (GRASS, 2000.0):
        for f in (125.0, 1000.0):
            d, height = 20.0, 0.5 + EARS
            r2 = np.hypot(d, height)
            k, b = 2 * np.pi * f / C, np.conj(ground.admittance(f, resistivity))

            def image(q):
                r = np.sqrt(d * d + (height + 1j * q) ** 2)
                r = r if r.imag >= 0 else -r
                return np.exp(-k * b * q) * np.exp(1j * k * (r - r2)) / r

            total, _ = quad_vec(image, 0.0, 60.0 / (k * b.real), epsrel=1e-7, points=[d], limit=2000)
            exact = np.conj(1.0 - 2.0 * k * b * r2 * total)
            q = ground.reflection_coefficient(f, resistivity, r2, height / r2, C)
            assert abs(q - exact) < 0.03


def test_the_kernel_matches_its_reference_in_blocks():
    rng = np.random.default_rng(2)
    x, at = rng.standard_normal(3000), np.array([1000, 1384, 1385, 2000, 3500])
    gains, jump = rng.standard_normal((5, 5)), np.array([0, 0, 1, 0, 0], np.uint8)
    coef = np.array([0.01, 0.1, 0.3, 0.7])
    expected = kernels.ref_pole_bank(x, 1000, coef, at, gains, jump, np.zeros(4))
    state, got = np.zeros(4), []
    for a, b in ((0, 377), (377, 1024), (1024, 3000)):
        got.append(kernels.pole_bank(x[a:b], 1000 + a, coef, at, gains, jump, state, np.empty(b - a)))
    np.testing.assert_allclose(np.concatenate(got), expected, atol=1e-12)


def transfer(scene, ground_there):
    """What the ground adds: frequencies and the ratio of the render with it to the one without."""
    wet = render.render(ground_there).audio.sum(axis=1)[RATE // 2:]
    dry = render.render(scene).audio.sum(axis=1)[RATE // 2:]
    f, cross = csd(dry, wet, RATE, nperseg=4096)
    return f, cross / welch(dry, RATE, nperseg=4096)[1]


@pytest.mark.parametrize("source, resistivity, within", [((0, 10, 1.0), ASPHALT, 0.06), ((3, 20, 0.5), GRASS, 0.04),
                                                         ((0, 50, 0.5), GRASS, 0.05)])
def test_a_render_has_the_combs_and_tone_of_the_formula(make_scene, noise, calm, source, resistivity, within):
    loop = [{"sample": noise, "mode": "loop"}]
    scene = make_scene(loop, [source], frame_end=119, listener=standing(119), settings=PLAIN)
    f, got = transfer(scene, make_scene(loop, [source], frame_end=119, listener=standing(119), settings=PLAIN,
                                        ground=plane(resistivity)))
    s, ears = np.array(source, float), np.array([0.0, 0.0, EARS])
    r1, r2 = np.linalg.norm(s - ears), np.linalg.norm(s - ears * [1, 1, -1])
    there = (f > 40) & (f < 8000)
    q = ground.reflection_coefficient(f[there], resistivity, r2, (s[2] + EARS) / r2, C)
    expected = 1.0 + q * r1 / r2 * np.exp(-2j * np.pi * f[there] * (r2 - r1) / C)
    assert np.sqrt(np.mean(np.abs(got[there] - expected) ** 2)) < within


def test_hard_ground_doubles_low_sounds_and_the_power_of_noise(make_scene, noise):
    loop = [{"sample": noise, "mode": "loop"}]
    scene = make_scene(loop, [(0, 10, 2.0)], frame_end=119, listener=standing(119), settings=PLAIN)
    over = make_scene(loop, [(0, 10, 2.0)], frame_end=119, listener=standing(119), settings=PLAIN,
                      ground=plane(200000.0))
    f, got = transfer(scene, over)
    low, r1, r2 = (f > 25) & (f < 50), np.hypot(10, 0.3), np.hypot(10, 3.7)
    in_phase = 1.0 + r1 / r2 * np.exp(-2j * np.pi * f[low] * (r2 - r1) / C)
    assert abs(got[low]).mean() == pytest.approx(abs(in_phase).mean(), abs=0.04)
    power = [welch(render.render(x).audio[RATE // 2:, 0], RATE, nperseg=4096)[1] for x in (over, scene)]
    combs = (f > 1000) & (f < 12000)
    assert np.mean(power[0][combs] / power[1][combs]) == pytest.approx(1.0 + (r1 / r2) ** 2, rel=0.05)


def test_grass_takes_the_middle_out_of_a_distant_sound(make_scene, noise, calm):
    loop = [{"sample": noise, "mode": "loop"}]
    scene = make_scene(loop, [(0, 60, 0.5)], frame_end=119, listener=standing(119), settings=PLAIN)
    f, got = transfer(scene, make_scene(loop, [(0, 60, 0.5)], frame_end=119, listener=standing(119), settings=PLAIN,
                                        ground=plane(GRASS)))
    level = 20 * np.log10(np.abs(got))
    assert level[(f > 40) & (f < 80)].mean() > 5.0
    assert level[(f > 400) & (f < 700)].mean() < -8.0


def test_no_ground_found_changes_nothing(make_scene, noise):
    loop = [{"sample": noise, "mode": "loop"}]
    without = render.render(make_scene(loop, [(0, 10, 1.0)], settings=PLAIN))
    nothing = render.render(make_scene(loop, [(0, 10, 1.0)], settings=PLAIN, ground=(np.nan,) * 5))
    assert np.array_equal(without.audio, nothing.audio)


def test_a_source_that_the_ground_does_not_reflect(make_scene, noise):
    loops = [{"sample": noise, "mode": "loop", "id": name} for name in ("a", "b")]
    places = [(0, 10, 1.0), (3, 10, 1.0)]
    dry = make_scene(loops, places, settings=PLAIN, listener=standing(60))
    dry = [render.render(dry, solo=[name]).audio for name in ("a", "b")]
    scene = make_scene(loops, places, settings=PLAIN, listener=standing(60), ground=plane(ASPHALT))
    scene = load_scene(scene.path, sounds=changes.parse_set(["b.ground_reflection=false"])[1])
    assert not np.array_equal(render.render(scene, solo=["a"]).audio, dry[0])
    assert np.array_equal(render.render(scene, solo=["b"]).audio, dry[1])


def test_the_reflection_of_a_moving_source_left_earlier(make_scene, noise):
    """The way by the ground solves its own travel-time equation, towards the listener below the ground."""
    n, v = 61, np.array([40.0, -15.0, 2.0])
    at = np.arange(n) / 30
    pos = np.array([-30.0, 25.0, 1.0]) + at[:, None] * v
    scene = make_scene([{"sample": noise, "mode": "loop"}], pos[:, None], listener=standing(n - 1), settings=PLAIN,
                       ground=plane(ASPHALT))
    grid = ControlGrid.covering(0, 2 * RATE, RATE)
    path = SceneGeometry(scene, grid).path(0)
    for i in range(400, 1900, 300):
        t, below = grid.times[i], np.array([0.0, 0.0, -EARS])
        late = brentq(lambda tau: tau - np.linalg.norm(pos[0] + (t - tau) * v - below) / C, 0.0, 1.0, xtol=1e-14)
        assert path.tau[i] + path.bounce.delay[i] == pytest.approx(late, abs=1e-8)
        assert path.bounce.source_height[i] == pytest.approx(1.0 + 2.0 * (t - late), abs=1e-6)


def edge(make_scene, sample, **options):
    """A sound that drives off a roof 8 m high while the listener stands on another."""
    n = 61
    pos = np.stack([np.linspace(-30, 30, n), np.full(n, 20.0), np.full(n, 10.0)], axis=1)
    planes = np.array([plane(ASPHALT, 8.0) if x < 0 else plane(GRASS) for x in pos[:, 0]])[:, None]
    return make_scene([{"sample": sample, "mode": "loop"}], pos[:, None], listener=standing(n - 1, 12.0),
                      settings={**PLAIN, **options}, ground=(np.arange(1, n + 1.0), planes))


def test_another_ground_fades_in(make_scene, wav, calm):
    t = np.arange(RATE) / RATE
    scene = edge(make_scene, wav("tone.wav", 0.5 * np.sin(2 * np.pi * 400 * t)))
    grid = ControlGrid.covering(0, 2 * RATE, RATE)
    bounce = SceneGeometry(scene, grid).path(0).bounce
    assert len(bounce.switches) == 1
    j = bounce.switches[0]
    assert bounce.weight[j - 1] == bounce.weight[j] == 0.0
    assert np.abs(np.diff(bounce.weight)).max() < 0.1
    assert abs(bounce.delay[j] - bounce.delay[j - 1]) > 1e-3
    x = render.render(scene).audio[RATE // 10:, 0]
    f, p = welch(x, RATE, nperseg=2048)
    assert p[f > 3000].sum() < 1e-7 * p.sum()  # a click would fill the spectrum


def test_chunks_and_parts_of_a_shot_do_not_change_it(make_scene, noise, monkeypatch):
    scene = edge(make_scene, noise)
    whole = render.render(scene)
    monkeypatch.setattr(output, "CHUNK_BLOCKS", 100)
    np.testing.assert_allclose(render.render(scene).audio, whole.audio, atol=1e-9)
    part, settled = render.render(scene, frames=(31, 60)), RATE // 20  # its filters start at rest
    np.testing.assert_allclose(part.audio[settled:], whole.audio[RATE + settled:], atol=1e-6)


def test_a_cut_between_grounds_does_not_mix_them(make_scene, noise):
    n = 61
    ears = np.tile([0.0, 0.0, 1.7], (n, 1))
    ears[31:, 0] = 300.0
    planes = np.array([plane(ASPHALT) if k < 31 else plane(GRASS, 0.5) for k in range(n)])[:, None]
    scene = make_scene([{"sample": noise, "mode": "loop"}], [(0, 20, 1.0)], listener=listener_at(ears), cuts=[32],
                       settings=PLAIN, ground=(np.arange(1, n + 1.0), planes))
    grid = ControlGrid.covering(0, 2 * RATE, RATE)
    path = SceneGeometry(scene, grid).path(0)
    j = path.jumps[0]
    np.testing.assert_allclose(path.bounce.resistivity[:j], ASPHALT)
    np.testing.assert_allclose(path.bounce.resistivity[j:], GRASS)
    assert (path.bounce.weight == 1.0).all() and not len(path.bounce.switches)
    assert np.isfinite(render.render(scene).audio).all()


def test_turbulence_wanders_with_place_and_time_alone():
    field = ground.Turbulence(7)
    rng = np.random.default_rng(0)
    values = field(rng.uniform(-500, 500, (20000, 3)), np.zeros(20000))
    assert values.std() == pytest.approx(1.0, abs=0.1) and abs(values.mean()) < 0.05
    place = np.tile([3.0, 4.0, 0.0], (5, 1))
    np.testing.assert_array_equal(field(place, np.arange(5.0))[2:], field(place[2:], np.arange(2.0, 5.0)))


@pytest.mark.parametrize("resistivity", [ASPHALT, GRASS])
def test_the_far_field_has_the_level_of_the_reflection(make_scene, noise, tiers, resistivity):
    tiers(lambda i, c: False)
    settings = {**PLAIN, "detail_voices": 1}
    scene = make_scene([{"sample": noise, "mode": "loop"}], [(0, 40, 1.0)], frame_end=119, listener=standing(119),
                       settings=settings, ground=plane(resistivity))
    near = render.render(load_scene(scene.path, {"detail_voices": None})).audio[RATE:]
    assert rms_db(render.render(scene).audio[RATE:]) == pytest.approx(rms_db(near), abs=0.4)


def test_the_culling_bound_covers_the_reflection(make_scene, noise):
    for resistivity in (ASPHALT, GRASS):
        scene = make_scene([{"sample": noise, "mode": "loop"}], [(0, 10, 0.3)], listener=standing(60), settings=PLAIN,
                           ground=plane(resistivity))
        spans = [(0, RATE // 2, 0), (RATE // 2, RATE, 0)]
        bound, _ = cull.estimates(scene, scene.sources, spans, None)
        audio = render.render(scene).audio
        for (a, b, _), limit in zip(spans, bound[0]):
            assert np.square(audio[a:b]).sum() / RATE < limit


def test_a_source_at_or_below_the_ground():
    ears = np.array([[0.0, 0.0, 1.7]])
    for z, weight in ((0.0, 1.0), (-0.4, 1.0), (-0.75, 0.5), (-2.0, 0.0)):
        bounce = Bounce.over(np.array([plane(ASPHALT)]), np.array([[0.0, 10.0, z]]), ears, C)
        assert bounce.source_height[0] == geometry.GROUND_LEAST_M and bounce.weight[0] == pytest.approx(weight)
        assert 0.0 <= bounce.delay[0] < 1e-3


@pytest.mark.parametrize("planes, message", [
    (np.zeros((61, 1, 4)), "expected"), (np.tile((0, 0, 2.0, 0, 200), (61, 1, 1)), "unit normal"),
    (np.tile((0, 0, 1.0, 0, 0), (61, 1, 1)), "flow resistivity")])
def test_a_scene_file_with_a_wrong_ground_is_refused(make_scene, noise, planes, message):
    with pytest.raises(SceneError, match=message):
        make_scene([{"sample": noise}], [(0, 10, 1.0)], ground=(np.arange(61.0), planes))
