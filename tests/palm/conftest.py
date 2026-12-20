"""Tests of the palm container's picture work (backend/functions/palm/measure.py). They need OpenCV and
MediaPipe 0.10.21, which the project's .venv does not have, so they live outside tests/unit and run
in the P6 environment (docs/p6-checklist.md, Setup) or in the container:

    local/p6/.venv/Scripts/python -m pytest tests/palm -q -p no:cacheprovider
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend" / "functions" / "palm"), str(Path(__file__).parent)]
