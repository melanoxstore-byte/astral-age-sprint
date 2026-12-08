#!/usr/bin/env python3
"""Hand in the Astral Age Sprint entry sheet.

Usage:
    python3 main.py

Copies keyframes.jpg (the sheet of 8 stills from video.mp4, made
with the exact ffmpeg commands in the competition rules) to
/output/entry.png and prints that path, as the rules require.

The output directory can be overridden for local testing with the
ASTRAL_OUTPUT_DIR environment variable; the grader runs with the
default, /output.
"""

import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUTPUT_DIR = Path(os.environ.get("ASTRAL_OUTPUT_DIR", "/output"))


def main() -> int:
    sheet = HERE / "keyframes.jpg"
    if not sheet.is_file():
        print("error: keyframes.jpg not found beside main.py",
              file=sys.stderr)
        return 1
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUTPUT_DIR / "entry.png"
    shutil.copyfile(sheet, out)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
