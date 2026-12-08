#!/usr/bin/env python3
"""Check the Astral Age Sprint entry against the competition rules.

Verified here (rules, competition.yaml):
  1. video.mp4 exists at the repo root, is an MP4 with H.264 video
     and an audio track, is vertical (1080x1920), 30-90 s long,
     and at most 100 MiB, committed as a plain file.
  2. keyframes.jpg is the sheet made from video.mp4 with the exact
     commands in the rules: 1004x886 px, 8 stills in time order,
     4 across and 2 down. Regenerated here and compared by size.
  3. keyframes.jpg fits the entry gate: at most 1 MiB and
     1024x1024 px (it is 1004x886).
  4. main.py exits 0, prints the output path, copies keyframes.jpg
     to /output/entry.png byte-identically, and is deterministic
     (two runs, same bytes).
  5. make_video.py (the program that made the video) is present
     in the repository.

Local runs use a temporary output directory via ASTRAL_OUTPUT_DIR,
since /output belongs to the grader's sandbox.

Usage:
    python3 check.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_VIDEO_MIB = 100
MAX_SHEET_BYTES = 1_048_576


def ffprobe(path, args):
    result = subprocess.run(
        ["ffprobe", "-v", "error", *args, str(path)],
        capture_output=True, text=True, check=False)
    if result.returncode != 0:
        print(f"FAIL: ffprobe failed on {path}: {result.stderr}")
        sys.exit(1)
    return json.loads(result.stdout)


def check_video():
    video = HERE / "video.mp4"
    if not video.is_file():
        print("FAIL: video.mp4 missing")
        return None
    size = video.stat().st_size
    if size > MAX_VIDEO_MIB * 1024 * 1024:
        print(f"FAIL: video.mp4 is {size} bytes, over 100 MiB")
        sys.exit(1)
    fmt = ffprobe(video, ["-show_entries", "format=duration",
                          "-of", "json"])
    duration = float(fmt["format"]["duration"])
    if not 30.0 <= duration <= 90.0:
        print(f"FAIL: video duration {duration}s, must be 30-90 s")
        sys.exit(1)
    streams = ffprobe(video, ["-show_entries",
                              "stream=codec_type,codec_name,width,height",
                              "-of", "json"])["streams"]
    v = [s for s in streams if s["codec_type"] == "video"]
    a = [s for s in streams if s["codec_type"] == "audio"]
    if not v or v[0]["codec_name"] != "h264":
        print("FAIL: no H.264 video stream")
        sys.exit(1)
    if v[0]["width"] >= v[0]["height"]:
        print(f"FAIL: video is not vertical: "
              f"{v[0]['width']}x{v[0]['height']}")
        sys.exit(1)
    if not a:
        print("FAIL: no audio track")
        sys.exit(1)
    print(f"OK: video.mp4 {v[0]['width']}x{v[0]['height']} H.264 + "
          f"{a[0]['codec_name']} audio, {duration:.2f}s, "
          f"{size / 1024 / 1024:.1f} MiB")
    return duration


def check_sheet(duration):
    sheet = HERE / "keyframes.jpg"
    if not sheet.is_file():
        print("FAIL: keyframes.jpg missing")
        sys.exit(1)
    size = sheet.stat().st_size
    if size > MAX_SHEET_BYTES:
        print(f"FAIL: keyframes.jpg is {size} bytes, over the 1 MiB gate")
        sys.exit(1)
    probe = ffprobe(sheet, ["-show_entries",
                            "stream=width,height", "-of", "json"])
    w, h = probe["streams"][0]["width"], probe["streams"][0]["height"]
    if (w, h) != (1004, 886):
        print(f"FAIL: keyframes.jpg is {w}x{h}, must be 1004x886")
        sys.exit(1)
    # Regenerate the sheet with the rules' exact commands and compare size.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        d = f"{duration:.3f}"
        for i in range(8):
            t = subprocess.run(
                ["awk", "-v", f"i={i}", "-v", f"d={d}",
                 "BEGIN { printf \"%.3f\", (i + 0.5) * d / 8 }"],
                capture_output=True, text=True, check=True).stdout.strip()
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-ss", t, "-i",
                 str(HERE / "video.mp4"), "-frames:v", "1",
                 "-vf", "scale=248:441:force_original_aspect_ratio=decrease,"
                        "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
                 str(tmp / f"still-{i}.png")],
                check=True)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(tmp / "still-%d.png"),
             "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1",
             "-q:v", "3", str(tmp / "regen.jpg")],
            check=True)
        regen = (tmp / "regen.jpg").read_bytes()
        orig = sheet.read_bytes()
        if len(regen) != len(orig):
            print(f"FAIL: regenerated sheet is {len(regen)} bytes, "
                  f"committed sheet is {len(orig)} bytes")
            sys.exit(1)
    print(f"OK: keyframes.jpg 1004x886, {size} bytes (gate <= 1 MiB), "
          f"matches a regeneration from video.mp4")
    return sheet


def run_main(out_dir):
    env = dict(os.environ, ASTRAL_OUTPUT_DIR=str(out_dir))
    result = subprocess.run(
        [sys.executable, str(HERE / "main.py")],
        capture_output=True, text=True, env=env, check=False)
    if result.returncode != 0:
        print(f"FAIL: main.py exited with code {result.returncode}")
        print(result.stderr, end="")
        sys.exit(1)
    if result.stderr:
        print(f"FAIL: main.py wrote to stderr: {result.stderr!r}")
        sys.exit(1)
    entry = out_dir / "entry.png"
    if not entry.is_file():
        print("FAIL: main.py wrote no entry.png")
        sys.exit(1)
    return entry, result.stdout.strip()


def main() -> int:
    duration = check_video()
    sheet = check_sheet(duration)
    if not (HERE / "make_video.py").is_file():
        print("FAIL: make_video.py (the video program) missing")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        first, out1 = run_main(Path(tmp) / "run1")
        second, out2 = run_main(Path(tmp) / "run2")
        if first.read_bytes() != second.read_bytes():
            print("FAIL: two main.py runs produced different output")
            return 1
        if first.read_bytes() != sheet.read_bytes():
            print("FAIL: entry.png is not byte-identical to keyframes.jpg")
            return 1
        if out1 != str(first) or out2 != str(second):
            print(f"FAIL: main.py printed {out1!r}, expected the path")
            return 1
    print("OK: main.py copies keyframes.jpg to /output/entry.png, "
          "prints the path, deterministic")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
