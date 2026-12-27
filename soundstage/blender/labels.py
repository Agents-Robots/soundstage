"""The settings in words for people who do not write scripts: a name, a sentence and usual values for every
key of ``schema``, the reverb environments in groups, and the engine's messages in these words.

Used by the Blender extension (``extension/``), which shows every key of the schema; the meaning in full is in
docs/spec/tagging.md. Standard library only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from soundstage import presets


@dataclass(frozen=True)
class Label:
    """How one key appears in a panel."""

    name: str
    help: str  # a tooltip: one or two sentences without the last full stop
    unit: str = ""  # of a number, shown with it
    usual: tuple[float, float] | None = None  # range of a slider; the schema's limits still hold for typed values
    start: object = None  # value when a setting that can be off (null) is switched on
    choices: dict[str, tuple[str, str]] = field(default_factory=dict)  # value: name, sentence


AXES = {axis: (axis, f"The object's own {axis} axis") for axis in ("X", "-X", "Y", "-Y", "Z", "-Z")}

SOURCE: dict[str, Label] = {
    "sample": Label("Sound File", "The sound, as dry as possible (without echo). Mono is best for a sound that has a "
                    "place; a stereo file is mixed down there"),
    "id": Label("Name", "How messages and reports call this sound; empty: the object's name and a number. "
                "Where a loop starts is drawn from this name, so another name gives another start"),
    "muted": Label("Mute", "Leave this sound out of the mix"),
    "mode": Label("Plays", "Whether the sound goes on and on or is heard at certain moments", choices={
        "loop": ("Loop", "Repeats without a gap: engines, hums, water, wind, ambience"),
        "once": ("At Frames", "Plays once at each of the given frames: doors, shots, calls"),
        "contact": ("At Contacts", "Plays each time that the object meets the ground or another object, louder the "
                    "faster it does: steps, impacts, things that fall")}),
    "frame": Label("Frames", "Frames at which the sound starts, separated by commas. The sound then needs its time to the "
                   "camera, one second for 343 m, unless Sync to Picture is on"),
    "frame_gain_db": Label("Levels", "Change of the volume at each of the frames, in dB, separated by commas; empty: "
                           "all alike"),
    "end_frame": Label("Until Frame", "The sound fades out from this frame on; off: it plays to the end of the shot"),
    "contact_with": Label("Touches", "Object or collection that the sound comes from touching: a drum, a wall, a ball; "
                          "empty: the ground, or whatever else is below"),
    "contact_level": Label("Level by Speed", "How much louder a faster contact is: 1 in proportion to the speed, which "
                           "is 6 dB for twice the speed; 0 all alike", "", (0, 2)),
    "contact_speed": Label("Full Volume At", "Speed of a contact that has the full volume; off: the fastest one of this "
                           "sound in the shot. Set it for sounds that are compared, as two feet of one walk", "m/s",
                           (0.1, 10), 2.0),
    "contact_min_speed": Label("Slowest", "Contacts slower than this are not heard", "m/s", (0, 2)),
    "contact_reach": Label("Reach", "How close counts as touching, since animated feet rarely meet the ground exactly; "
                           "off: a tenth of the size of what lands, 0.1 m at most", "m", (0, 1), 0.1),
    "fade_in": Label("Fade In", "Time until the sound has its full level; off: none, or 0.05 s for a sound that "
                     "starts within the shot and repeats", "s", (0, 5), 0.5),
    "fade_out": Label("Fade Out", "Time that the sound takes to end at Until Frame", "s", (0, 5)),
    "loop_phase": Label("Begins At", "Place in the file at which it starts to play; random: "
                        "another one for each object, so that ten equal engines do not sound as one", "s", (0, 10), 0.0),
    "loop_crossfade": Label("Crossfade", "Time over which the end of the file blends into its start. "
                            "Longer hides a click or a jump at the seam; 0 for a file made to repeat", "s", (0, 2)),
    "gain_db": Label("Volume", "Level of the sound within its full-volume distance. 0 leaves the file as it is, "
                     "-6 is half its amplitude", "dB", (-40, 12)),
    "pitch": Label("Pitch", "Speed and pitch of the file: 2 is an octave higher and half as long", "", (0.25, 4)),
    "group": Label("Group", "Sounds that belong together, for example engines or voices. Render writes one file per "
                   "group on request"),
    "spatial": Label("Has a Place", "On: the sound comes from the object, with distance, direction, Doppler and obstacles. "
                     "Off: it plays as it is, everywhere: music, wind, a narrator"),
    "distance_model": Label("Falls Off", "How the level falls beyond the full-volume distance", choices={
        "inverse_clamped": ("As in Air", "6 dB less for every doubling of the distance, as sound spreads outdoors"),
        "exponential_clamped": ("Exponential", "Like As in Air, in the form that games use; the same with a "
                                "steepness of 1"),
        "linear_clamped": ("Linear", "Falls evenly and is silent at the distance Falls Off Until. Not physical; for "
                           "a sound that has to end somewhere"),
        "none": ("Not at All", "The same level at any distance")}),
    "ref_distance": Label("Full Volume To", "Distance to the camera up to which the sound has its full volume; from there on "
                          "it falls by 6 dB per doubling. The most important setting: about 1 m for steps, 3 m for a "
                          "voice, 8 m for a car, 30 m for a plane or a waterfall", "m", (0.1, 100)),
    "max_distance": Label("Falls Off Until", "Beyond this distance the level stops falling, or the sound is silent with "
                          "Linear", "m", (1, 1000), 100.0),
    "rolloff": Label("Steepness", "How fast the level falls with the distance: 1 as in air, 0.5 half as many dB", "", (0, 3)),
    "bone": Label("Bone", "Bone of the character that the sound comes from, and that touches the ground: a foot, a hand; "
                  "empty: the object as a whole"),
    "offset": Label("Offset", "Where on the object the sound comes from, in the object's own axes", "m"),
    "forward_axis": Label("Points Along", "The object's own axis that a directed sound points along", choices=AXES),
    "cone_inner_deg": Label("Inner Cone", "Angle in which a directed sound has its full volume: a loudspeaker, a "
                            "megaphone, a jet's exhaust. 360: the same in all directions", "°", (0, 360)),
    "cone_outer_deg": Label("Outer Cone", "Angle beyond which only the volume outside remains", "°", (0, 360)),
    "cone_outer_gain_db": Label("Outside", "Change of the level outside the cone", "dB", (-40, 0)),
    "cone_size_m": Label("Front Width", "Width of what a directed sound comes out of. Bass goes around it in all "
                         "directions, only the treble stays within the cone: 0.18 m for a head that speaks, 0.3 m for a "
                         "loudspeaker; off: the cone holds for all frequencies", "m", (0.05, 2), 0.18),
    "doppler": Label("Doppler", "How much of the change of pitch and level through motion this sound gets: 1 as in air, 0 "
                     "for a recording of a real pass, which contains it already", "", (0, 2)),
    "boom_length_m": Label("Boom Length", "Length of what flies, for its sonic boom when it is faster than sound: 15 for a "
                           "fighter, 0.07 for a rifle bullet; off: no boom", "m", (0.01, 60), 15.0),
    "boom_gap_s": Label("Boom Gap", "Time between the two bangs of the sonic boom. Off: at least 0.12 s for things of 5 m "
                        "and more, so that both are heard; 0: as computed from length, speed and distance", "s", (0, 0.5), 0.12),
    "boom_db": Label("Boom Level", "Change of the level of the sonic boom alone", "dB", (-24, 24)),
    "air_absorption": Label("Air Absorption", "How much of its treble the sound loses on its way through the air: 1 as "
                            "in air", "", (0, 3)),
    "sync_to_picture": Label("Sync to Picture", "Heard on the frame itself, without the time that the sound needs to the "
                             "camera. For effects that must sit on the cut"),
    "occlusion": Label("Obstacles", "Objects between this sound and the camera make it quieter and duller"),
    "occlusion_radius": Label("Source Size", "Radius of the thing that makes the sound. Large sources disappear "
                              "behind an obstacle gradually", "m", (0, 10)),
    "occlusion_mode": Label("Muffles", "What an obstacle takes away", choices={
        "obstruction": ("Direct Sound Only", "Same room: the echo is still heard, as of a car behind a pillar"),
        "occlusion": ("Echo as Well", "Another room: as of a radio behind a closed door")}),
    "ground_reflection": Label("Off the Ground", "The sound also reaches the camera by way of the ground, where the scene has "
                               "one that reflects. Off for a recording from the open, which contains it already"),
    "reverb_send_db": Label("Echo", "More or less echo of the environment for this sound alone; off: the "
                            "usual share, and none for a sound without a place", "dB", (-24, 12), 0.0),
    "variants": Label("Variants", "Further sound files, separated by semicolons. One is drawn at random each time that "
                      "the sound starts, never the same twice in a row"),
    "gain_jitter_db": Label("Varies By", "Random change of the volume, up or down by at most so much, another one each time "
                            "that the sound starts", "dB", (0, 6)),
    "pitch_jitter": Label("Pitch Varies By", "Random change of the pitch, up or down by at most this share, another one "
                          "each time that the sound starts: 0.05 for steps and knocks", "", (0, 0.2)),
    "gain_prop": Label("Volume From", "Animated custom property of the object that changes the volume, in dB"),
    "pitch_prop": Label("Pitch From", "Animated custom property of the object that multiplies the pitch"),
}

SCENE: dict[str, Label] = {
    "samples_root": Label("Sound Folder", "Where sounds without a folder of their own are searched"),
    "sample_rate": Label("Sample Rate", "Samples per second of the result. 48000 is the rate of film and video", "",
                         (44100, 96000)),
    "speed_of_sound": Label("Sound Speed", "Off: that of air at the temperature below, 343 at 20 °C. 1480 in water. "
                            "Slower: stronger Doppler and longer delays", "m/s", (100, 2000), 343.0),
    "doppler_factor": Label("Doppler", "Change of pitch through motion, for all sounds: 1 as in air, 0 none, above 1 "
                            "exaggerated", "", (0, 2)),
    "doppler_level": Label("Doppler Level", "Change of level through motion: a source is louder ahead of itself and "
                           "quieter behind. 1 as in air, 0 none", "", (0, 2)),
    "air_absorption": Label("Air Absorption", "How much treble is lost on the way through the air: 1 as in air, 0 none, "
                            "above 1 thicker air", "", (0, 3)),
    "air_temperature_c": Label("Air Temp.", "Temperature of the air, for the absorption and the speed of sound", "°C", (-30, 45)),
    "air_humidity_pct": Label("Humidity", "Relative humidity of the air, for the absorption. Dry air swallows more "
                              "treble", "%", (0, 100)),
    "teleport_speed": Label("Jump Above", "Speed above which a motion counts as a jump: the sound does not howl from "
                            "one place to the other; off: three times the speed of sound", "m/s", (100, 5000), 1029.0),
    "channels": Label("Format", "What the sound is for", choices={
        "stereo": ("Stereo", "For films: two channels, for headphones and loudspeakers"),
        "5.1": ("5.1 Surround", "For films in cinemas and home theaters: five loudspeakers around the listener. The channel "
                "of the subwoofer stays empty"),
        "7.1": ("7.1 Surround", "As 5.1, with loudspeakers at the sides and behind"),
        "ambisonic": ("360°", "For 360° videos and VR: the sound from all around (ambisonics, AmbiX), which the player turns "
                              "with the head of the viewer")}),
    "ambisonic_order": Label("360° Detail", "How exactly the player can tell directions: the order of the ambisonics. 1 "
                             "(4 channels) for YouTube, 3 (16 channels) and more where the player takes it", "", (1, 7)),
    "panner": Label("Ears", "What tells left from right", choices={
        "hybrid": ("Natural", "Level, arrival time and the shadow of the head, for headphones and loudspeakers"),
        "amplitude": ("Level Only", "Plain stereo panning, for a mix that is played back in mono as well"),
        "binaural": ("Headphones Only", "What reaches the ears of a measured head: also above, below and behind. Loudspeakers "
                     "color it")}),
    "hrtf": Label("Own Head", "Another measured head for headphones, as a SOFA file; empty: the one that comes with "
                  "SoundStage"),
    "pan_law": Label("Panning Law", "How the level is shared between left and right", choices={
        "sine": ("Sine", "The usual constant-power law"),
        "power": ("Power", "Softer at the sides, as Blender's own speakers")}),
    "pan_reference": Label("Left and Right", "What a sound's side goes by", choices={
        "screen": ("As on Screen", "Sounds in the picture come from where they are seen, through the lens"),
        "camera": ("As at the Camera", "The true direction from the camera, whatever the lens")}),
    "screen_edge_deg": Label("Screen Edge", "Angle at which the viewer sees the left and right edge of the picture. "
                             "16.5: a television at the usual distance; 25: large or close", "°", (5, 29)),
    "itd_scale": Label("Ear Delay", "Share of the true difference in arrival time between left and right. 1 on "
                       "headphones, less for loudspeakers", "", (0, 1)),
    "ild_limit_db": Label("Side Limit", "Largest difference in level between the ears, so that no sound sits in "
                          "one ear alone; off: no limit", "dB", (3, 30), 12.0),
    "near_ild": Label("Near the Ear", "How much a sound beside the head leaves the other ear, the more the closer it "
                      "is: a whisper, an insect", "", (0, 1)),
    "head_shadow": Label("Head Shadow", "How much the head dulls a sound for the ear on its far side", "", (0, 1)),
    "head_radius": Label("Head Radius", "Half the distance between the ears", "m", (0.05, 0.15)),
    "rear_cutoff_hz": Label("Rear Cut", "Sounds behind the camera lose treble above this frequency; off: they keep it",
                            "Hz", (1000, 20000), 6000.0),
    "rear_gain_db": Label("Rear Level", "Change of the level of sounds behind the camera", "dB", (-12, 0)),
    "master_gain_db": Label("Mix Volume", "Level of the whole mix, before the loudness is set", "dB", (-24, 24)),
    "substeps": Label("Steps per Frame", "Positions read per frame. More for fast curves within a frame; the reading takes "
                      "longer", "", (1, 16)),
    "pad_seconds": Label("Extra Time", "Time read before and after the shot, for sounds that are still on their way when "
                         "it begins", "s", (0, 10)),
    "listener": Label("Listener", "Object that hears the scene instead of the camera"),
    "quality": Label("Quality", "Precision of moving sounds", choices={
        "standard": ("Standard", "Enough for nearly every shot"),
        "high": ("High", "Cleaner treble with extreme Doppler; takes about a quarter longer in small scenes")}),
    "occlusion_gain_db": Label("Lowers By", "Change of the level of a sound that passes through what hides it; what comes "
                               "around the obstacle is computed", "dB", (-60, 0)),
    "occlusion_cutoff_hz": Label("Dulls From", "A sound that passes through what hides it loses treble above this frequency",
                                 "Hz", (100, 8000)),
    "reverb": Label("Environment", "The place around the camera: its echo is added to all sounds"),
    "reverb_send_db": Label("Echo", "More or less echo for all sounds", "dB", (-24, 12)),
    "reverb_room_rolloff": Label("Echo Falls Off", "How fast the echo of a sound falls with its distance; off: as the "
                                 "environment has it", "", (0, 2), 0.0),
    "reverb_send_law": Label("Distance Law", "How much echo a sound gets", choices={
        "power": ("As in Rooms", "By how strong the sound is and how far away, as measured in halls: at the same place "
                  "loud and quiet sounds have the same share of echo"),
        "revised": ("Per Sound", "As in rooms, but each sound is balanced with its echo at its own reference distance"),
        "efx": ("As in Games", "The same echo at any distance")}),
    "reverb_critical_m": Label("Balance At", "Distance at which the echo is as loud as the sound itself: nearer, the sound "
                               "stands out, farther away the echo covers it. Off: as the environment has it", "m", (1, 100),
                               10.0),
    "reverb_radius_m": Label("Room Radius", "Size of the space around the camera; farther sounds excite less of its "
                             "echo. Off: follows from the length of the echo", "m", (5, 1000), 100.0),
    "read_speakers": Label("Read Speakers", "Blender's own Speaker objects are part of the mix"),
    "occlusion_rate": Label("Check Rate", "How often per second the way from each sound to the camera is checked for "
                            "obstacles; 0: never", "Hz", (0, 30)),
    "occluder_min_size": Label("Smallest Size", "Smaller objects do not stand in the way of a sound", "m", (0, 20)),
    "ground": Label("Ground", "What the ground is made of: it mirrors the sound, which gives weight on hard ground and a duller "
                    "sound over grass. Counts for all wide, flat meshes; an object can be set apart", choices={
        "snow": ("Snow", "Fresh snow or thick moss, the softest"),
        "moss": ("Forest Floor", "Moss, dense heather, a soft forest floor"),
        "soil": ("Loose Soil", "Loose ground: a dug field, litter in a wood"),
        "grass": ("Grass", "Lawn, pasture, usual ground outdoors"),
        "gravel": ("Gravel", "Gravel, a trodden field"),
        "dirt": ("Dirt Road", "Dense ground: a dirt road, a gravel car park"),
        "asphalt": ("Asphalt", "Roads and squares"),
        "concrete": ("Concrete", "Concrete, stone, the floor of a hall"),
        "water": ("Water", "Water, polished stone: mirrors nearly all of the sound")}),
    "instance_limit": Label("Copies Heard", "Of an object with a sound that is instanced many times, this many copies "
                            "are heard, those that come closest; 0: all", "", (0, 256)),
    "cull_db": Label("Cull Below", "Sounds that lie this far below the others, all together, are left out where nobody "
                     "hears them. Lower is more exact and slower; off: everything is reckoned", "dB", (-80, -20), -40.0),
    "detail_voices": Label("Detailed Sounds", "In each group the loudest ones, this many, get every effect; the rest are "
                           "reckoned as distant sounds. Off: all of them", "", (8, 256), 64),
}

ENVIRONMENTS: dict[str, tuple[str, ...]] = {
    "Open Country": ("plain", "outdoors_rollingplains", "forest", "outdoors_backyard", "outdoors_creek", "outdoors_valley",
                     "mountains", "outdoors_deepcanyon", "quarry"),
    "Town and Traffic": ("city", "city_streets", "alley", "city_abandoned", "city_underpass", "driving_tunnel", "city_subway",
                         "parkinglot", "driving_pitgarage", "driving_emptygrandstand", "driving_fullgrandstand",
                         "driving_commentator"),
    "Rooms": ("generic", "room", "livingroom", "dustyroom", "stoneroom", "bathroom", "smallwaterroom", "hallway",
              "carpetedhallway", "stonecorridor", "prefab_schoolroom", "prefab_practiseroom", "prefab_workshop",
              "prefab_outhouse", "prefab_caravan", "paddedcell"),
    "Halls and Public Places": ("auditorium", "concerthall", "chapel", "dome_saintpauls", "dome_tomb", "city_library",
                                "city_museum", "arena", "hangar"),
    "Sport": ("sport_gymnasium", "sport_squashcourt", "sport_smallswimmingpool", "sport_largeswimmingpool",
              "sport_fullstadium", "sport_emptystadium", "sport_stadiumtannoy"),
    "Inside a Vehicle": ("driving_incar_luxury", "driving_incar_sports", "driving_incar_racer"),
    "Caves, Pipes and Water": ("cave", "sewerpipe", "pipe_small", "pipe_large", "pipe_longthin", "pipe_resonant",
                               "underwater"),
    "Factory": tuple(f"factory_{x}" for x in ("cupboard", "smallroom", "mediumroom", "largeroom", "hall", "shortpassage",
                                              "longpassage", "alcove", "courtyard")),
    "Castle": tuple(f"castle_{x}" for x in ("cupboard", "smallroom", "mediumroom", "largeroom", "hall", "shortpassage",
                                            "longpassage", "alcove", "courtyard")),
    "Wooden House": tuple(f"wooden_{x}" for x in ("cupboard", "smallroom", "mediumroom", "largeroom", "hall", "shortpassage",
                                                  "longpassage", "alcove", "courtyard")),
    "Space Station": tuple(f"spacestation_{x}" for x in ("cupboard", "smallroom", "mediumroom", "largeroom", "hall",
                                                         "shortpassage", "longpassage", "alcove")),
    "Ice Palace": tuple(f"icepalace_{x}" for x in ("cupboard", "smallroom", "mediumroom", "largeroom", "hall", "shortpassage",
                                                   "longpassage", "alcove", "courtyard")),
    "Effects": ("mood_heaven", "mood_hell", "mood_memory", "dizzy", "drugged", "psychotic"),
}
"""The reverb presets in groups, from common to rare."""

DISTANCES: tuple[tuple[str, float], ...] = (
    ("Watch, Keyboard, Footsteps", 1.0), ("Voice, Door, Small Engine", 3.0), ("Car, Large Machine", 8.0),
    ("Plane, Ship, Waterfall, Explosion", 30.0))
"""Usual values of ``ref_distance``."""


def environment(name: str) -> str:
    """A reverb preset in words ("Forest or woods, soft late echo")."""
    text = presets.descriptions()[name].removeprefix("effect: ").removeprefix("spaceship or space station: ")
    return text[0].upper() + text[1:]


_WORDS = (
    (r"\w+ \((?:a speaker's|its) (Volume|Distance Reference)\)",
     lambda m: {"Volume": '"Volume"', "Distance Reference": f'"{SOURCE["ref_distance"].name}"'}[m[1]]),
    (r"--set (\w+)=\.\.\. lowers it", lambda m: f'a lower "{SCENE[m[1]].name}" avoids it' if m[1] in SCENE else m[0]),
    (r"--set (\w+)=(\S+)", lambda m: f'"{SCENE[m[1]].name}" at {m[2]}' if m[1] in SCENE else m[0]),
    (r"--loudness (-?\d+)", lambda m: f"a loudness of {m[1]} LUFS"),
    (r"give the speaker the custom property sfx_loop \(value: true\)", lambda m: 'set "Plays" to "Loop"'),
    (r"\(custom property sfx_loop: [\w ]+\)", lambda m: '("Loop" repeats it)'),
    (r": choose it with --scene", lambda m: ""),
    (r"or tag objects in a script \(--run\)", lambda m: "or select an object and add a sound to it"),
    (r"the scene setting read_speakers is off", lambda m: f'"{SCENE["read_speakers"].name}" is off'),
)


def in_words(message: str) -> str:
    """A message of the command line with the names that the panels use: "--set reverb_send_db=-8" becomes
    "Echo" at -8."""
    for pattern, replacement in _WORDS:
        message = re.sub(pattern, replacement, message)

    def name(m: re.Match) -> str:
        key = m[0].removeprefix("sfx_")
        label = SOURCE.get(key) or SCENE.get(key)
        return f'"{label.name}"' if label else m[0]

    return re.sub(r"\b[a-z]+(?:_[a-z]+)+\b", name, message)
