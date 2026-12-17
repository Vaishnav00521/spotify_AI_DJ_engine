import json
import random
from pathlib import Path
from typing import Any

SEED = 2026
OUT = Path(__file__).resolve().parent.parent / "data" / "tracks.json"

ARTISTS: dict[str, str] = {
    "Nova Circuit": "A fictional electronic duo invented for this project. Known, in this world, "
    "for late-night synth arpeggios and tight four-on-the-floor drums.",
    "Velvet Static": "A fictional producer who layers distorted textures over club rhythms.",
    "Saffron Yard": "A fictional quartet blending bright pop hooks with dance percussion.",
    "Kite Season": "A fictional solo project making warm, melodic house with a sunny feel.",
    "Quiet Orchard": "A fictional ambient act recording slow, spacious pieces for late evenings.",
    "Marrow & Pine": "A fictional duo making hushed, sample-based beats for rainy afternoons.",
    "Ember Lines": "A fictional breakbeat trio that favours fast, syncopated drum programming.",
    "Hollow Parade": "A fictional band writing brooding, minor-key songs with sparse arrangements.",
    "Atlas Bloom": "A fictional funk collective built around a rubbery bass guitar sound.",
    "Rook & Ribbon": "A fictional pair of producers crossing disco strings with modern drums.",
    "Lumen Park": "A fictional DJ who builds long, euphoric club sets from short loops.",
    "Dust Choir": "A fictional vocal group that stacks whispered harmonies over dusty drums.",
    "Cobalt Avenue": "A fictional producer of rolling, bass-heavy drum and bass.",
    "Mirror Mile": "A fictional duo making glossy disco-funk with live-sounding horns.",
    "Pale Harbour": "A fictional songwriter working in slow, moody electronica.",
}

HEROES: list[tuple[Any, ...]] = [
    (
        "t_2001",
        "Night Drive",
        "Nova Circuit",
        214,
        124,
        "8A",
        0.78,
        0.65,
        [
            (12, "sample_credit", "Vocal chop sampled from a 1981 soul record."),
            (
                45,
                "trivia",
                "The main arpeggio was written on a train between two fictional cities.",
            ),
            (
                88,
                "glossary",
                "A riser is a rising sweep of sound that builds tension before a drop.",
            ),
            (
                131,
                "trivia",
                "The bassline reuses the same four notes as the intro, one octave lower.",
            ),
            (
                176,
                "artist_bio",
                "Nova Circuit formed after two friends swapped synthesisers at a market.",
            ),
            (
                198,
                "glossary",
                "An outro is the closing section of a track, built for mixing into the next.",
            ),
        ],
    ),
    (
        "t_2002",
        "Paper Lanterns",
        "Saffron Yard",
        118,
        126,
        "3B",
        0.70,
        0.72,
        [
            (10, "trivia", "The hook was first hummed into a phone during a bus ride."),
            (52, "sample_credit", "Handclaps recorded in a stairwell for the natural echo."),
            (96, "glossary", "A key change moves the whole song up or down to a new tonal centre."),
        ],
    ),
    (
        "t_2003",
        "Afterglow Run",
        "Nova Circuit",
        128,
        128,
        "9A",
        0.72,
        0.60,
        [
            (8, "trivia", "Written as the closing piece for a fictional night-time radio show."),
            (34, "sample_credit", "The shaker loop is a slowed-down recording of rice in a tin."),
            (71, "glossary", "Four on the floor means a kick drum on every beat of the bar."),
            (
                104,
                "artist_bio",
                "This was the first Nova Circuit single mixed entirely on headphones.",
            ),
        ],
    ),
    (
        "t_2004",
        "Redline",
        "Velvet Static",
        110,
        140,
        "8A",
        0.90,
        0.55,
        [
            (6, "trivia", "The distorted lead is an overdriven recording of a bicycle bell."),
            (40, "glossary", "BPM, beats per minute, measures a track's tempo."),
            (78, "sample_credit", "Crowd shout sampled from a fictional stadium recording."),
        ],
    ),
    (
        "t_2005",
        "Static Bloom",
        "Velvet Static",
        124,
        126,
        "9B",
        0.68,
        0.70,
        [
            (
                14,
                "trivia",
                "Started life as a rejected soundtrack cue for a fictional garden film.",
            ),
            (
                49,
                "glossary",
                "A pad is a sustained, soft synth sound that fills out the background.",
            ),
            (90, "sample_credit", "Choir swell built from a single sung vowel, pitched in layers."),
            (112, "artist_bio", "Velvet Static records most tracks in one long overnight session."),
        ],
    ),
    (
        "t_2006",
        "Copper Skyline",
        "Kite Season",
        132,
        125,
        "10B",
        0.66,
        0.74,
        [
            (
                9,
                "trivia",
                "The marimba line was played on a borrowed, slightly out-of-tune instrument.",
            ),
            (58, "sample_credit", "Rain-on-a-tin-roof texture recorded during a storm."),
            (101, "glossary", "Syncopation places accents on the off-beats, giving rhythm a skip."),
        ],
    ),
    (
        "t_2007",
        "Midnight Relay",
        "Nova Circuit",
        126,
        122,
        "10A",
        0.62,
        0.52,
        [
            (11, "trivia", "The title refers to handing a track from one DJ to the next."),
            (
                47,
                "glossary",
                "Harmonic mixing blends tracks whose keys sit close on the Camelot wheel.",
            ),
            (
                83,
                "sample_credit",
                "Vinyl crackle layered from three different fictional pressings.",
            ),
            (115, "artist_bio", "Nova Circuit often finishes a set with a slower, quieter piece."),
        ],
    ),
    (
        "t_2008",
        "Slow Orbit",
        "Quiet Orchard",
        140,
        84,
        "12A",
        0.35,
        0.40,
        [
            (15, "trivia", "Recorded at dawn with the studio windows open."),
            (63, "glossary", "Ambient music favours atmosphere and texture over a strong beat."),
            (118, "sample_credit", "Field recording of a distant train used as the low drone."),
        ],
    ),
    (
        "t_2009",
        "Cedar Rain",
        "Quiet Orchard",
        138,
        86,
        "1A",
        0.33,
        0.45,
        [
            (12, "trivia", "The piano part was recorded with a blanket draped over the strings."),
            (70, "glossary", "Reverb is the lingering echo of a sound in a space."),
            (121, "artist_bio", "Quiet Orchard releases music only in the autumn, by tradition."),
        ],
    ),
    (
        "t_2010",
        "Porch Light",
        "Marrow & Pine",
        144,
        82,
        "1B",
        0.30,
        0.62,
        [
            (13, "trivia", "Built around a guitar loop played once and never re-recorded."),
            (66, "sample_credit", "Soft tape hiss kept deliberately for warmth."),
            (
                125,
                "glossary",
                "Lo-fi describes music with intentional roughness, such as hiss or wobble.",
            ),
        ],
    ),
    (
        "t_2011",
        "Honey Hours",
        "Marrow & Pine",
        130,
        80,
        "12B",
        0.28,
        0.70,
        [
            (
                10,
                "trivia",
                "The title comes from a fictional cafe that closed at four every afternoon.",
            ),
            (57, "sample_credit", "Spoken-word fragment recorded from a kitchen radio."),
            (104, "artist_bio", "Marrow & Pine write most of their songs in a single sitting."),
        ],
    ),
    (
        "t_2012",
        "Breakpoint",
        "Ember Lines",
        112,
        140,
        "5A",
        0.88,
        0.48,
        [
            (7, "trivia", "The drum break is chopped from a fictional rehearsal recording."),
            (38, "glossary", "A breakbeat is a looped drum pattern pulled from a short drum solo."),
            (76, "sample_credit", "Bass stab recorded from a detuned practice amplifier."),
            (96, "artist_bio", "Ember Lines tour with a single suitcase of equipment."),
        ],
    ),
    (
        "t_2013",
        "Breakpoint (Half-Time Mix)",
        "Ember Lines",
        120,
        70,
        "5A",
        0.55,
        0.45,
        [
            (12, "trivia", "The same drum break as the original, played at half the speed."),
            (
                60,
                "glossary",
                "Half-time feel keeps the tempo but spreads the beat over twice the space.",
            ),
            (99, "sample_credit", "Added strings recorded in a single take."),
        ],
    ),
    (
        "t_2014",
        "Low Tide",
        "Marrow & Pine",
        136,
        72,
        "6A",
        0.40,
        0.50,
        [
            (14, "trivia", "Written while waiting for a fictional ferry that never arrived."),
            (65, "glossary", "A sub-bass is a very low note felt as much as heard."),
            (108, "sample_credit", "Waves recorded on a quiet winter beach."),
        ],
    ),
    (
        "t_2015",
        "Tidal Rush",
        "Ember Lines",
        104,
        144,
        "6B",
        0.86,
        0.60,
        [
            (6, "trivia", "The fastest Ember Lines track, built around a double-time hi-hat."),
            (
                33,
                "glossary",
                "Double-time doubles the felt pace without changing the underlying tempo.",
            ),
            (71, "sample_credit", "Cymbal crash reversed and pitched up for the build."),
        ],
    ),
]

CLUSTERS: dict[str, dict[str, Any]] = {
    "club_edm": {
        "bpm": (123, 130),
        "keys": ["8A", "9A", "10A", "9B", "10B", "8A", "9A", "10B", "9B"],
        "energy": (0.72, 0.95),
        "valence": (0.50, 0.80),
        "artists": ["Lumen Park", "Nova Circuit", "Kite Season"],
    },
    "chill_lofi": {
        "bpm": (77, 83),
        "keys": ["12A", "1A", "2A", "12B", "1B", "12A", "1A", "1B", "2A"],
        "energy": (0.20, 0.45),
        "valence": (0.40, 0.70),
        "artists": ["Dust Choir", "Quiet Orchard", "Marrow & Pine"],
    },
    "moody_minor": {
        "bpm": (96, 104),
        "keys": ["4A", "5A", "6A", "7A", "4A", "5A", "6A", "5B", "6B"],
        "energy": (0.40, 0.65),
        "valence": (0.15, 0.40),
        "artists": ["Hollow Parade", "Pale Harbour", "Velvet Static"],
    },
    "disco_funk": {
        "bpm": (118, 126),
        "keys": ["2B", "3B", "4B", "3A", "4A", "2A", "3B", "2B", "4B"],
        "energy": (0.60, 0.82),
        "valence": (0.70, 0.92),
        "artists": ["Atlas Bloom", "Rook & Ribbon", "Mirror Mile"],
    },
    "breaks": {
        "bpm": (136, 144),
        "keys": ["5A", "6A", "7A", "8A", "9A", "6B", "5B", "7A", "6A"],
        "energy": (0.80, 0.97),
        "valence": (0.35, 0.60),
        "artists": ["Cobalt Avenue", "Ember Lines", "Velvet Static"],
    },
}

ADJECTIVES = [
    "Velvet",
    "Midnight",
    "Golden",
    "Neon",
    "Hollow",
    "Silver",
    "Amber",
    "Crimson",
    "Quiet",
    "Electric",
    "Distant",
    "Slow",
    "Bright",
    "Fading",
    "Wild",
    "Lunar",
    "Copper",
    "Glass",
    "Salt",
    "Paper",
    "Marble",
    "Violet",
    "Northern",
    "Open",
]
NOUNS = [
    "Harbour",
    "Signal",
    "Garden",
    "Skyline",
    "Echo",
    "Tide",
    "Engine",
    "Lanterns",
    "Orbit",
    "Parade",
    "Static",
    "Bloom",
    "Relay",
    "Drift",
    "Mirage",
    "Frequency",
    "Avenue",
    "Weather",
    "Satellite",
    "Circuit",
    "Window",
    "Current",
    "Season",
    "Atlas",
]

TRIVIA = [
    "Recorded in a single evening, then left untouched for a week before mixing.",
    "The main riff was first played on a toy keyboard.",
    "Started as a voice memo hummed on a walk home.",
    "The drums were built from sounds of kitchen objects.",
    "The title came from a street sign the artist passed daily.",
    "Mixed on a pair of borrowed speakers in a spare room.",
    "The bass part was played in one take and never edited.",
]
SAMPLES = [
    "Background texture recorded from a busy street at night.",
    "Percussion layer sampled from a fictional folk recording.",
    "Vocal fragment taken from a fictional 1970s radio jingle.",
    "Ambient wash made from a slowed-down piano note.",
    "A short horn stab recorded in a school hall.",
    "Tape-saturated drum loop from a fictional rehearsal room.",
]
GLOSSARY = [
    "A drop is the moment a track returns to full energy after a quiet build.",
    "A loop is a short passage of sound that repeats.",
    "A transition is how one track blends into the next.",
    "A breakdown strips a track back to a few elements before it builds again.",
    "A hook is the catchy part of a song that listeners remember.",
    "A bar is a group of beats; most dance music counts in bars of four.",
]


def _title(rng: random.Random, taken: set[str]) -> str:
    while True:
        title = f"{rng.choice(ADJECTIVES)} {rng.choice(NOUNS)}"
        if title not in taken:
            taken.add(title)
            return title


def _events(rng: random.Random, seconds: int, artist: str) -> list[tuple[int, str, str]]:
    count = rng.randint(3, 5)
    stamps = sorted(rng.sample(range(5, seconds - 5), count))
    kinds = ["trivia", "sample_credit", "glossary", "artist_bio", "trivia"]
    rng.shuffle(kinds)
    out: list[tuple[int, str, str]] = []
    for ts, kind in zip(stamps, kinds, strict=False):
        text = {
            "trivia": rng.choice(TRIVIA),
            "sample_credit": rng.choice(SAMPLES),
            "glossary": rng.choice(GLOSSARY),
            "artist_bio": f"{artist} is a fictional act created for this project.",
        }[kind]
        out.append((ts, kind, text))
    return out


def _track_dict(
    tid: str, title: str, artist: str, seconds: int, bpm: int, key: str, energy: float,
    valence: float, notes: list[tuple[int, str, str]], genre: str,
) -> dict[str, Any]:  # fmt: skip
    number = int(tid[2:]) - 2000
    base = 5531 + 10 * number
    return {
        "id": tid,
        "title": title,
        "artist": artist,
        "durationSeconds": seconds,
        "bpm": bpm,
        "camelotKey": key,
        "energy": round(energy, 2),
        "valence": round(valence, 2),
        "artistBio": ARTISTS[artist],
        "genre": genre,
        "timeline": [
            {"id": f"evt_{base + i}", "ts": ts, "type": kind, "text": text}
            for i, (ts, kind, text) in enumerate(notes)
        ],
    }


def build() -> dict[str, Any]:
    rng = random.Random(SEED)
    tracks = [
        _track_dict(*hero[:8], hero[8], "hero") for hero in HEROES
    ]  # fmt: skip
    taken = {t["title"] for t in tracks}
    number = 2016
    for genre, spec in CLUSTERS.items():
        for slot in range(9):
            artist = rng.choice(spec["artists"])
            seconds = rng.randint(90, 150)
            tracks.append(
                _track_dict(
                    f"t_{number}",
                    _title(rng, taken),
                    artist,
                    seconds,
                    rng.randint(*spec["bpm"]),
                    spec["keys"][slot],
                    rng.uniform(*spec["energy"]),
                    rng.uniform(*spec["valence"]),
                    _events(rng, seconds, artist),
                    genre,
                )
            )
            number += 1
    return {"version": 1, "seed": SEED, "tracks": tracks}


def main() -> None:
    data = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"wrote {len(data['tracks'])} tracks to {OUT}")


if __name__ == "__main__":
    main()
