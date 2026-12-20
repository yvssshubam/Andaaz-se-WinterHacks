"""Fetch OpenCV.js (Apache 2.0) into web/vendor/opencv.js for the AR measuring page.

Run once, before scripts/build_web.py. It is served from our own site, so the phone talks to no
other host. Not an AWS command and costs nothing.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

URL = "https://docs.opencv.org/4.10.0/opencv.js"
TARGET = Path(__file__).resolve().parent.parent / "web" / "vendor" / "opencv.js"


def main() -> int:
    if not TARGET.exists():
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(URL) as answer:
            TARGET.write_bytes(answer.read())
    print(f"{TARGET}: {TARGET.stat().st_size} bytes, sha256 {hashlib.sha256(TARGET.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
