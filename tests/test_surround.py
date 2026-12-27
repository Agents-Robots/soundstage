"""5.1 and 7.1: which loudspeaker plays what, how loud, and how the files name them."""

import math
import shutil
import struct
import subprocess
from pathlib import Path

import numpy as np
import pyloudnorm
import pytest
import soundfile as sf
from test_ambisonics import camera, sphere

from soundstage import preview
from soundstage.blender import schema
from soundstage.cli import main
from soundstage.engine import ambisonics, layout, loudness, mix, panning, render, report, reverb, surround

from conftest import RATE

NAMES = list(layout.SURROUND)
TO_WORLD = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]  # from camera space, for a listener who looks along +Y


def speakers(name: str) -> dict[str, np.ndarray]:
    """Where the loudspeakers stand, in camera space."""
    at = layout.SURROUND[name]
    return {c: camera(-a, 0) for c, a in zip(at.channels, at.azimuths) if a is not None}


def energy_direction(g: np.ndarray, name: str) -> np.ndarray:
    """Mean of the loudspeakers' directions, weighted by their power (Gerzon's energy vector)."""
    at = layout.SURROUND[name]
    return sum(np.square(g[..., at.channels.index(c)])[..., None] * d for c, d in speakers(name).items())


@pytest.mark.parametrize("name", NAMES)
def test_layouts(name):
    at = layout.SURROUND[name]
    assert at.count == len(at.weights) == len(at.azimuths) == bin(at.mask).count("1") == {"5.1": 6, "7.1": 8}[name]
    assert at.azimuths.index(None) == at.channels.index("LFE") == 3 and at.weights[3] == 0.0
    for channel, azimuth in zip(at.channels, at.azimuths):  # BS.1770-4, annex 3
        if azimuth is not None:
            assert at.weights[at.channels.index(channel)] == (1.41 if 60 <= abs(azimuth) <= 120 else 1.0)
            assert (azimuth < 0) == channel.startswith("L")


@pytest.mark.parametrize("name", NAMES)
def test_gains(name):
    """A loudspeaker plays its own direction alone; the ones between are played by its neighbors, at constant power."""
    at = layout.SURROUND[name]
    for channel, d in speakers(name).items():
        assert surround.gains(d, at) == pytest.approx(np.eye(at.count)[at.channels.index(channel)], abs=1e-9)
    q = sphere(5000)
    g = surround.gains(q, at)
    assert g.shape == (5000, at.count) and np.sum(g ** 2, axis=1) == pytest.approx(1.0) and not g[:, 3].any()
    turn = np.radians(np.arange(-180, 180, 0.5))
    level = np.stack([np.sin(turn), 0 * turn, -np.cos(turn)], axis=1)
    g = surround.gains(level, at)
    assert (np.count_nonzero(g > 1e-9, axis=1) <= 2).all()
    around = np.vstack([g, g[:1]])
    assert np.abs(np.diff(around, axis=0)).max() < 0.03  # nothing jumps, also not behind
    mirrored = surround.gains(level * [-1, 1, 1], at)
    pairs = [at.channels.index(c.replace("L", "R", 1) if c.startswith("L") and c != "LFE" else
                               c.replace("R", "L", 1) if c.startswith("R") else c) for c in at.channels]
    assert mirrored[:, pairs] == pytest.approx(g, abs=1e-9)


@pytest.mark.parametrize("name", NAMES)
def test_tangent_law(name):
    """The sum of the loudspeakers' directions, weighted by their gains, points to the source."""
    at = layout.SURROUND[name]
    for azimuth in (-170, -100, -60, -12, 5, 25, 45, 95, 130, 160):
        d = camera(-azimuth, 0)
        total = sum(surround.gains(d, at)[at.channels.index(c)] * s for c, s in speakers(name).items())
        assert total / np.linalg.norm(total) == pytest.approx(d, abs=1e-9)


@pytest.mark.parametrize("name", NAMES)
def test_what_is_above_comes_from_all_around(name):
    at = layout.SURROUND[name]
    for up in (90, -90):
        assert surround.gains(camera(0, up), at) == pytest.approx(surround.diffuse(at))
    assert surround.gains(camera(20, 44), at) == pytest.approx(surround.gains(camera(20, 0), at))
    over = surround.gains(np.stack([camera(0, e) for e in np.arange(0, 180.5, 0.5)]), at)  # from ahead to behind
    assert np.abs(np.diff(over, axis=0)).max() < 0.06
    panner = panning.panner_for({"channels": name, "head_radius": 0.0875})
    way = panner.gains(np.linspace(-1, 1, 401)[:, None] * camera(90, 0))  # through the listener, at 5 m/s in ms
    assert way[200] == pytest.approx(surround.diffuse(at))
    assert np.abs(np.diff(way, axis=0)).max() < 0.1


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("azimuth, elevation", [(0, 0), (-90, 0), (90, 0), (180, 0), (25, 30), (-140, -20)])
def test_direction_and_level(make_scene, sine, name, azimuth, elevation):
    at = layout.SURROUND[name]
    place = 10 * camera(azimuth, elevation) @ TO_WORLD
    result = render.render(make_scene([{"sample": sine}], [list(place)],
                                      settings={"channels": name, "pan_reference": "camera"}))
    assert result.audio.shape[1] == at.count and result.layout == at
    level = np.sqrt(np.mean(result.audio[RATE // 2: RATE] ** 2, axis=0))
    stereo = render.render(make_scene([{"sample": sine}], [[0, 10, 0]],
                                      settings={"panner": "amplitude", "pan_reference": "camera"})).audio
    loud = np.sqrt(np.mean(np.sum(stereo[RATE // 2: RATE] ** 2, axis=1)))
    assert level == pytest.approx(loud * surround.gains(camera(azimuth, elevation), at), abs=1e-3 * loud)


@pytest.mark.parametrize("focal_mm", [18, 50, 200])
def test_the_picture_lies_on_the_screen(focal_mm):
    """Seen at the edge of the frame, heard at the edge of the screen, whatever the lens: as in stereo."""
    edge, tan = 16.5, 18 / focal_mm
    u = np.linspace(-1, 1, 41)
    q = np.stack([u * tan, 0.1 + 0 * u, 0 * u - 1], axis=1)
    frame = np.full(41, -tan), np.full(41, tan)
    turned = panning.through_screen(q, *frame, edge)
    heard = np.degrees(np.arctan2(turned[:, 0], -turned[:, 2]))
    assert heard == pytest.approx(np.degrees(np.arctan(u * math.tan(math.radians(edge)))))
    assert np.hypot(turned[:, 0], turned[:, 2]) == pytest.approx(np.hypot(q[:, 0], q[:, 2]))
    assert np.array_equal(turned[:, 1], q[:, 1])
    lateral = panning.screen_lateral(q / np.linalg.norm(q, axis=1, keepdims=True), *frame, edge, panning.sine_law, 0.0875)
    side = np.degrees(np.arctan(np.tan(np.radians(30)) * np.subtract(*panning.sine_law(lateral)[::-1])
                                / np.sum(panning.sine_law(lateral), axis=0)))  # of the phantom source of two at 30 degrees
    assert heard == pytest.approx(side, abs=0.6)


def test_outside_the_picture():
    """From the edge of the screen the direction opens up to the side; what is behind stays where it is."""
    turn = np.radians(np.arange(-180, 180.0))
    q = 7 * np.stack([np.sin(turn), 0 * turn, -np.cos(turn)], axis=1)
    frame = np.full(360, -0.1), np.full(360, 0.1)  # a long lens
    out = panning.through_screen(q, *frame, 16.5)
    heard = np.arctan2(out[:, 0], -out[:, 2])
    behind = np.abs(turn) > np.pi / 2 + 1e-9
    assert np.array_equal(out[behind], q[behind])
    assert (np.diff(heard) > 0).all() and heard[[90, 180, 270]] == pytest.approx([-np.pi / 2, 0, np.pi / 2])
    nowhere = np.full(360, np.nan)
    assert np.array_equal(panning.through_screen(q, nowhere, nowhere, 16.5), q)


def test_screen_in_a_render(make_scene, sine):
    """At the right edge of a long lens: between C and R at 16.5 degrees, not almost in C."""
    at = layout.SURROUND["5.1"]
    for reference, azimuth in (("screen", 16.5), ("camera", math.degrees(math.atan(0.09)))):
        scene = make_scene([{"sample": sine}], [[0.9, 10, 0]], frame=[-0.09, 0.09],
                           settings={"channels": "5.1", "pan_reference": reference})
        level = np.sqrt(np.mean(render.render(scene).audio[RATE // 2: RATE] ** 2, axis=0))
        assert level / np.linalg.norm(level) == pytest.approx(surround.gains(camera(-azimuth, 0), at), abs=2e-3)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("more", [{"pan_reference": "camera"}, {}])
def test_far_field_as_near(make_scene, sine, tiers, name, more):
    n, t = 6, np.linspace(-0.3, 0.5, 61)
    places = np.stack([np.stack([20 * np.sin(k + t), 20 * np.cos(k + t), 5 * np.sin(2 * k + t)], axis=1)
                       for k in range(n)], axis=1)
    here = {"channels": name, **more}
    near = render.render(make_scene([{"sample": sine}] * n, places, frame=[-0.36, 0.36],
                                    settings={**here, "detail_voices": None})).audio
    tiers(lambda i, c: False)
    far = render.render(make_scene([{"sample": sine}] * n, places, frame=[-0.36, 0.36],
                                   settings={**here, "detail_voices": 1})).audio
    used = [c for c in range(near.shape[1]) if c != 3]
    assert not near[:, 3].any() and not far[:, 3].any()
    error = np.sqrt(np.sum((far - near)[:, used] ** 2) / np.sum(near ** 2))
    assert error < 0.045


@pytest.mark.parametrize("name", NAMES)
def test_a_bed_stays_in_front(make_scene, wav, name):
    x = 0.1 * np.random.default_rng(5).standard_normal((2 * RATE, 2))
    bed = [{"sample": wav("bed.wav", x), "spatial": False}]
    stereo = render.render(make_scene(bed, [[0, 0, 0]])).audio
    got = render.render(make_scene(bed, [[0, 0, 0]], settings={"channels": name})).audio
    assert np.array_equal(got[:, :2], stereo) and not got[:, 2:].any()


@pytest.mark.parametrize("name", NAMES)
def test_reverberation(name):
    """From all loudspeakers but the centre alike, independent of each other, as strong as in stereo."""
    at = layout.SURROUND[name]
    stereo, env = reverb.environment("hangar", RATE), reverb.environment("hangar", RATE, layout=at)
    late = int(0.3 * RATE)
    power = np.sum(env.ir[late:] ** 2, axis=0)
    assert power.sum() == pytest.approx(np.sum(stereo.ir[late:] ** 2), rel=0.1)
    assert np.sqrt(power / power.sum()) == pytest.approx(surround.diffuse(at), abs=0.03)
    used = np.flatnonzero(surround.diffuse(at))
    assert not power[[2, 3]].any()
    assert np.abs(np.corrcoef(env.ir[late:, used].T) - np.eye(len(used))).max() < 0.1
    assert env.ir[:late, 2].any() and not env.ir[:, 3].any()  # single reflections may come from ahead


@pytest.mark.parametrize("name", NAMES)
def test_reverberation_is_as_loud_as_in_stereo(name):
    more = []
    for preset in ("alley", "arena", "cave", "city_streets", "forest", "hangar", "livingroom", "sewerpipe", "underwater"):
        env = [reverb.environment(preset, RATE, layout=at) for at in (layout.STEREO, layout.SURROUND[name])]
        more.append(10 * math.log10(np.divide(*(reverb.mid_band_energy(e.layout.heard(e.ir), RATE) for e in env[::-1]))))
    assert np.mean(more) == pytest.approx(0.0, abs=0.5) and np.abs(more).max() < 2.5


@pytest.mark.parametrize("name", NAMES)
def test_a_recorded_room(wav, name):
    """A file with the channels of the mix as it is, stereo in front, AmbiX over all loudspeakers."""
    at = layout.SURROUND[name]
    ir = 0.1 * np.random.default_rng(2).standard_normal((4800, 16)) * np.exp(-np.arange(4800) / 800)[:, None]

    def room(x):
        env = reverb.environment(wav(f"{x.shape[1]}.wav", x), RATE, layout=at)
        assert env.ir.shape[1] == at.count
        return env.ir

    own = room(ir[:, :at.count])
    assert all(np.corrcoef(own[:, c], ir[:len(own), c])[0, 1] > 0.999 for c in range(at.count))
    assert not room(ir[:, :2])[:, 2:].any()
    left = ir[:, :1] * ambisonics.encode(camera(90, 0), 3)  # one direction, third order
    power = np.sum(room(left) ** 2, axis=0)
    heard = energy_direction(np.sqrt(power / power.sum()), name)
    assert math.degrees(math.atan2(-heard[0], -heard[2])) == pytest.approx(90, abs=16)
    assert not power[3]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("order", [1, 2, 3])
def test_ambisonics_on_loudspeakers(name, order):
    """All directions together as loud as the first channel; no direction much louder than another."""
    at = layout.SURROUND[name]
    power = np.sum((ambisonics.encode(sphere(20_000), order) @ surround.decoder(order, at)) ** 2, axis=1)
    assert power.mean() == pytest.approx(1.0, abs=0.01)
    assert np.abs(10 * np.log10(power)).max() < 2.1


def test_loudness_against_pyloudnorm():
    """Its channels are L, R, C, Ls, Rs, with the weights of 5.1."""
    x = np.random.default_rng(3).standard_normal((8 * RATE, 5)) * np.geomspace(0.001, 0.3, 8 * RATE)[:, None]
    lfe = np.random.default_rng(4).standard_normal((len(x), 1))
    got = report.metrics(np.hstack([x[:, :3], lfe, x[:, 3:]]), RATE, layout.SURROUND["5.1"])["lufs_integrated"]
    assert got == pytest.approx(pyloudnorm.Meter(RATE).integrated_loudness(x), abs=0.006)


def test_loudness_counts_whole_windows_only():
    power = np.concatenate([np.ones(RATE), np.full(RATE // 20, 1e6)])  # 50 ms too late for one more window
    assert loudness.windows(power, RATE, loudness.BLOCK_S) == pytest.approx(np.ones(7))
    assert len(loudness.windows(power[: RATE // 4], RATE, loudness.BLOCK_S)) == 0
    assert loudness.integrated(np.zeros(0)) == loudness.integrated(np.zeros(5)) == -math.inf


@pytest.mark.parametrize("name", NAMES)
def test_normalized_and_limited(make_scene, sine, name):
    scene = make_scene([{"sample": sine}], [[-8, -8, 1]], settings={"channels": name})
    result = render.render(scene)
    mix.finish(result.audio, result.stems, result.rate, normalize=-16.0, limit=-1.0, layout=result.layout)
    got = report.build_report(scene, result, Path("m.wav"), {})
    assert got["master"]["lufs_integrated"] == pytest.approx(-16.0, abs=0.05) and got["master"]["true_peak_dbtp"] <= -0.99
    assert (got["channels"], got["channel_names"]) == (name, " ".join(layout.SURROUND[name].channels))


def channel_mask(path: Path) -> int | None:
    """dwChannelMask of a WAV file; None in the plain form, which has none."""
    data = path.read_bytes()
    at = data.index(b"fmt ") + 8
    return struct.unpack_from("<I", data, at + 20)[0] if struct.unpack_from("<H", data, at)[0] == 0xFFFE else None


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("large", [False, True])
def test_wav_files_name_their_loudspeakers(name, large, tmp_path, monkeypatch):
    if large:
        monkeypatch.setattr(mix, "WAV_BYTES", 1000)
    at = layout.SURROUND[name]
    x = np.arange(1000)[:, None] * np.arange(1, at.count + 1) / 10000
    for pcm24 in (False, True):
        path = mix.write_wav(tmp_path / f"{pcm24}.wav", x, RATE, pcm24=pcm24, layout=at)
        assert channel_mask(path) == at.mask
        assert sf.read(path)[0] == pytest.approx(x, abs=1e-6)
        if shutil.which("ffprobe"):
            says = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channel_layout", "-of", "csv=p=0",
                                   str(path)], capture_output=True, text=True, timeout=60).stdout.strip()
            assert says == name


def test_other_wav_files_name_none(tmp_path, monkeypatch):
    x = np.zeros((1000, 4))
    assert channel_mask(mix.write_wav(tmp_path / "a.wav", x, RATE, layout=layout.ambisonic(1))) is None
    monkeypatch.setattr(mix, "WAV_BYTES", 1000)
    assert channel_mask(mix.write_wav(tmp_path / "b.wav", x, RATE, layout=layout.ambisonic(1))) == 0  # not a square of four
    assert channel_mask(mix.write_wav(tmp_path / "c.wav", x[:, :2], RATE)) == 0x3


def test_files(make_scene, sine, tmp_path, capsys):
    scene = make_scene([{"sample": sine}], [[2, 8, 1]], frame=[-0.36, 0.36])
    for name, channels in (("5.1", 6), ("7.1", 8)):
        here = ["--set", f"channels={name}"]
        for file in ("m.wav", "m.flac"):
            assert main(["render", str(scene.path), "-o", str(tmp_path / file), *here, "--stems"]) == 0
            for one in (file, file.replace(".", "_stem_sfx.")):
                assert sf.info(tmp_path / one).channels == channels
        assert channel_mask(tmp_path / "m_stem_sfx.wav") == layout.SURROUND[name].mask
        assert main(["render", str(scene.path), "-o", str(tmp_path / "m.mp3"), *here]) == 1
        assert ".wav or .flac" in capsys.readouterr().err


def test_fold_down_of_the_preview():
    """ITU-R BS.775-4, annex 4."""
    assert preview.stereo_filter(6) == "pan=stereo|c0=c0+0.7071*c2+0.7071*c4|c1=c1+0.7071*c2+0.7071*c5"
    assert preview.stereo_filter(8) == ("pan=stereo|c0=c0+0.7071*c2+0.7071*c4+0.7071*c6|"
                                        "c1=c1+0.7071*c2+0.7071*c5+0.7071*c7")
    assert preview.stereo_filter(2) is None


def test_a_number_is_a_name():
    """``tag.settings(channels=5.1)`` in a script."""
    assert schema.validate_settings({"channels": 5.1}) == []
    assert schema.resolve_settings({"channels": 5.1})["channels"] == "5.1"
    assert "not one of stereo, 5.1, 7.1" in schema.validate_settings({"channels": 5.2})[0]


def test_what_depends_on_ears_changes_nothing(make_scene, sine):
    one = render.render(make_scene([{"sample": sine}], [[2, -8, 1]], settings={"channels": "5.1"}))
    other = render.render(make_scene([{"sample": sine}], [[2, -8, 1]], settings={
        "channels": "5.1", "panner": "binaural", "rear_gain_db": -12.0, "rear_cutoff_hz": 500.0, "head_shadow": 0.0,
        "itd_scale": 1.0, "near_ild": 0.0, "pan_law": "power", "ild_limit_db": None}))
    assert np.array_equal(one.audio, other.audio)
    assert [w for w in one.warnings if "pan_reference" in w]  # this scene file has no frame
