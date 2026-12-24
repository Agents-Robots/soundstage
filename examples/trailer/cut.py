"""The trailer's cut (README.md): which frames of which film, how loud, and what is drawn over them.
Everything else (texts, times inside a shot) is in ``picture.py``."""

from dataclasses import dataclass

FPS = 30
SIZE = (3840, 1606)
"""The race's own frame size; the city's frames (2048 x 858) are scaled up to it."""
RATE = 48000
SPEED_OF_SOUND = 343.0


@dataclass(frozen=True)
class Film:
    """A film the trailer is cut from; its project folder is named in ``sources.local.toml``."""

    fps: float
    frame: str
    """Frame file inside the project folder (``take``, ``frame``)."""


FILMS = {
    "race": Film(30000 / 1001, "final/film/{take}/sdr/{take}.{frame:06d}.jpg"),
    "metropolis": Film(30.0, "flamenco/scifi_city_drone/merged_2026-10-30/{frame:06d}.png"),
}


@dataclass(frozen=True)
class Shot:
    key: str
    film: str
    bake: str
    """Folder of the film's bake that this shot is heard from, inside the project folder (``speaker`` has its own)."""
    first: int
    last: int
    look: str
    """What ``picture.py`` draws: ``wave``, ``sources``, ``flyby``, ``speaker``, ``how``, ``plain`` or ``end``."""
    gain_db: float = 0.0
    lead_s: float = 0.03
    """The sound starts this long before the picture, fading in ..."""
    tail_s: float = 0.25
    """... and rings on this long into the next shot, fading out."""
    carrier: str = ""
    """The racer whose pass the shot is about; the others are ``OTHERS_DB`` lower."""

    @property
    def frames(self) -> int:
        return self.last - self.first + 1


WAVE_FRAME = 18
"""The city's sources all start at this frame of the opening; each is heard, and lights up, when its
sound has travelled to the camera."""
WINDOW_FIRST, WINDOW_LAST = 3996, 4204
"""Race frames of SWAMP-06's camera filmed in Blender's window (``window.py``); the film cuts to that
camera at 4092."""
MOMENT, SPEAKER_FRAMES, PICK = 4196, 162, 92
"""``speaker``: the race frame that is held still, the shot's length, and the frame of the shot at which the
sound is chosen and starts to play."""
END_FRAMES = 135
RACE_LAYERS_DB = {"jet:": 4.0, "whine:": -10.0, "bed:air": -16.0}
"""The race's layers against its bake, by the start of the source's id. There the racers' turbine whine (a
tone at 1 kHz) is as loud as their exhaust; the race's own mix sets it 12 to 14 dB lower in close shots. The
wind is that of a camera that flies along: at a standing one it covers all but the last half second of a
racer's approach."""
OTHERS_DB = -12.0
"""Six racers pass within a second and a half, and each one's falling pitch covers the next one's. As in the
race's own mix, one racer carries such a pass and the others stand back; where the camera is so close that
each pass stands out by itself, all are equal."""
REVERB_DB = {"race": -9.0, "metropolis": -6.0}
"""Reverb against the films' bakes. The race is a deep canyon throughout, 3.9 s long and under music; without the
music it is about as loud as a racer and holds the level up after the pass. At -9 dB it stays below the
direct sound in every shot."""

SHOTS = (
    Shot("wave", "metropolis", "audio/bake/drone", 1, 190, "wave", -5.0, 0.0, 0.5),
    Shot("statue", "metropolis", "audio/bake/drone", 1190, 1399, "sources", -6.0, 0.3, 0.5),
    Shot("party", "metropolis", "audio/bake/drone", 2445, 2652, "sources", -6.0, 0.3, 1.0),
    Shot("COAST2-03", "race", "out/audio/bake/coast2/cut_0", 2762, 2887, "flyby", 16.0, 0.5, 0.6, "b"),
    Shot("GORGE-04", "race", "out/audio/bake/gorge/cut_0", 194, 257, "flyby", 10.0, 0.5, 0.6),
    Shot("SWAMP-03", "race", "out/audio/bake/swamp/cut_0", 3719, 3825, "flyby", 15.5, 0.4, 3.0, "b"),
    Shot("speaker", "race", "", MOMENT, MOMENT + SPEAKER_FRAMES - 1, "speaker", 17.5, 0.0, 0.5),
    Shot("SWAMP-06", "race", "out/audio/bake/swamp/cut_0", WINDOW_FIRST, 4283, "how", 12.0, 0.5, 0.5),
    Shot("BAY-08", "race", "out/audio/bake/bay/cut_0", 1851, 1901, "plain", 14.5, 0.5, 0.5, "b"),
    Shot("SADDLE-06", "race", "out/audio/bake/saddle/cut_0", 5754, 5817, "plain", 16.0, 0.4, 0.5, "d"),
    Shot("CITY2-05", "race", "out/audio/bake/city2/cut_0", 875, 912, "plain", 15.0, 0.5, 0.5, "e"),
    Shot("CITY-20", "race", "out/audio/bake/city/cut_0", 1427, 1465, "plain", 20.5, 0.5, 0.5, "b"),
    Shot("CITY-18", "race", "out/audio/bake/city/cut_0", 1324, 1375, "plain", 5.0, 0.5, 0.5),
    Shot("CITY2-17", "race", "out/audio/bake/city2/cut_0", 1350, 1388, "plain", 5.0, 0.6, 0.0),
    Shot("end", "race", "out/audio/bake/city2/cut_0", 1389, 1388 + END_FRAMES, "end", 0.0, 0.0, 0.0),
)
"""``end`` goes on from CITY2-17: its last picture held under the end card, its sound going on from the
same camera."""


def starts() -> dict[str, int]:
    """First trailer frame of every shot."""
    out, at = {}, 0
    for s in SHOTS:
        out[s.key] = at
        at += s.frames
    return out


def total() -> int:
    return sum(s.frames for s in SHOTS)
