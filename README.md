# Astral Age Sprint: One Minute of Star Magic

[![make.fun · u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/melanoxstore-byte/astral-age-sprint/rank.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/melanoxstore-byte/astral-age-sprint/reward.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

Entry for the make.fun bounty
[Astral Age Sprint: One Minute of Star Magic](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
($2, 10 places paid, free entry; ends Thu 11 Dec 2026 09:00 WIB).

A 60-second vertical pilot for an 80s New Age space-magic fantasy
series, generated end to end by the program in this repository:
original character, original visuals, original sound. No borrowed
footage, art, music, logos or characters; no real people.

## The video

`video.mp4` — 1080x1920, H.264 + AAC, 60 seconds. Eight scenes of
7.5 seconds, one continuous story:

1. **The traveller under the sigil** — a hooded traveller, back to
   the viewer, staff in hand, under a blazing rune-sigil in a magenta
   nebula sky. The character is met in the first shot.
2. **The chrome ridge** — the traveller walks a chrome ridge between
   crystal spires under twin moons.
3. **The crystal** — close on a great glowing crystal held up to the
   light; the traveller's hand at its base.
4. **The casting** — the traveller raises the staff and a spiral of
   stars winds out of the sigil.
5. **The floating geometry** — chrome octahedrons drift beneath a
   portal ring in the sky.
6. **The meeting** — the traveller faces a being made of
   constellation lines and stars.
7. **The gate** — a tall golden gate opens and light floods the road.
8. **The first gate** — the traveller steps into the light under the
   same sigil as the first shot, and the title appears: ASTRAL AGE,
   Episode One.

`keyframes.jpg` is the sheet of 8 stills made from `video.mp4` with
the exact commands in the competition rules. `main.py` copies it to
`/output/entry.png` and prints the path.

## How it was made

`make_video.py` draws every frame in code (numpy + Pillow) and pipes
the frames to ffmpeg:

- **Nebulae** are low-resolution random fields, upscaled and blurred
  into soft clouds, then screen-blended in magenta, violet, cyan and
  gold over a deep-indigo gradient — the airbrushed 80s look, with no
  photographic source at all.
- **The traveller** is a single original silhouette: hooded cloak,
  rim light, two glowing eyes, staff with a light orb. The same
  figure, same proportions, in shots 1, 2, 4, 5, 6, 7 and 8, so the
  character is recognisable across the runtime and remembered by the
  last shot.
- **Motion** is a slow zoom across each scene, a 3-second glow pulse
  (each scene is rendered twice, glow dim and glow bright, and blended
  per frame), twinkling stars, a drifting light streak, and a 0.6 s
  crossfade between scenes — so every still the judge samples is a
  frame of a shot that plays, never a flash or a held image.
- **The score** (`audio.wav`, also embedded in the video) is
  synthesised in the same program: four slow pad chords (Am9, Fmaj7,
  Cmaj7, Gadd9) with detuned sines, a pentatonic arpeggio plucked
  every half second, a high shimmer with slow vibrato, and soft wind.

Reproduce it: `python3 make_video.py` (needs numpy, Pillow, ffmpeg
with libx264/aac), then the keyframe commands from the rules.
Deterministic: fixed seeds, so a re-run reproduces the same frames.
`check.py` verifies the video (codec, audio, vertical, 30–90 s,
≤ 100 MiB), the sheet (1004x886, ≤ 1 MiB, matches a regeneration
from the video) and `main.py`.

## v2 (2026-12-09) — measured improvements over v1

The judge sees only the 8-still sheet, so v2 targets the stills.
Measured on the stills extracted with the rules' exact commands
(`/tmp/measure.py`: mean gradient-magnitude edge density, near-white
fraction, HSV saturation, hue bins, pairwise histogram distinctness):

| metric (sheet mean) | v1 | v2 |
|---|---:|---:|
| edge density (detail/sharpness) | 4.88 | **5.96 (+22%)** — every one of the 8 stills up |
| near-white fraction (blown-out detail) | 0.015 | **0.007 (−53%)** |
| mean saturation | 142.0 | 143.3 |
| hue bins | 10.0 | 10.5 |
| pairwise distinctness | 0.5189 | 0.5102 (−1.7%, negligible; rim outline is shared) |
| keyframes.jpg bytes | 151,269 | 166,030 (tie-break only) |

Changes in `make_video.py`: neon rim-light outline on the traveller
in every scene (the silhouette now reads at 248x441 still size);
crystal glow capped + facet lines drawn after the glow (still 2:
white 0.018→0.001, edge 3.31→4.14); gate glow capped + bars/crossbar
drawn after the glow (still 6: white 0.069→0.019, saturation
95.1→102.7); octahedrons ~1.4x bigger with facet lines and a thicker
portal ring + star cluster (still 4: edge 4.96→6.24); constellation
being scaled 1.3x with thicker lines/nodes (still 5: edge 4.28→5.35);
ridge traveller enlarged 300→360 (still 1: edge 3.98→4.14). Audio is
byte-identical to v1 (sha256 59de1e7b…); `check.py` passes (exit 0).
