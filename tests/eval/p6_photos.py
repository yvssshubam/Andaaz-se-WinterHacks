"""The P6 photos on this laptop: mark them, let MediaPipe find the hand, and score it (p6_score.py).

    local/p6/.venv/Scripts/python tests/eval/p6_photos.py mark     three pen dots and the rim, by mouse
    local/p6/.venv/Scripts/python tests/eval/p6_photos.py score    MediaPipe, then local/p6/report.txt
    local/p6/.venv/Scripts/python tests/eval/p6_photos.py drawn    the same on drawn hands, no photo

Setup and the photos: docs/p6-checklist.md. This is a test tool, not the Lambda: S14 builds that.
Nothing leaves the laptop. MediaPipe runs here, and other versions than REPORTS_NOTHING are refused.
"""

import argparse
import hashlib
import json
import math
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(Path(__file__).parent)]

import p6_score
from andaaz.palm_input import frame_from_plain

FOLDER = ROOT / "local" / "p6"
MODEL = FOLDER / "hand_landmarker.task"
MODEL_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
REPORTS_NOTHING = "0.10.21"  # from 0.10.35 on, MediaPipe sends usage numbers to Google
DOTS = ("index", "little", "wrist")
FEWEST_RIM_MARKS = 8  # with 6, one wrong click moved the width by 8 percent unnoticed
RIM_OFF = 0.01  # of the rim's width: a mark further from the oval is a wrong click
WINDOW = (1300, 820)
FILM_DIAGONAL = 43.27  # mm, what "35 mm equivalent" in a photo's own data refers to


class CannotScore(Exception):
    """Something the user has to do first. The message says what."""


# The photos

def photo_files(folder: Path) -> list[Path]:
    files = sorted(path for path in folder.iterdir()
                   if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".heic", ".heif"})
    if not files:
        raise CannotScore(f"no photos in {folder}")
    p6_score.check_names([path.name for path in files])
    return files


def open_photo(path: Path):
    """The picture upright, as an array, and its focal length in pixels if the file says it."""
    import numpy as np
    from PIL import Image, ImageOps

    with Image.open(path) as image:
        about = image.getexif().get_ifd(0x8769)
        upright = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
    focal_mm, zoom = about.get(0xA405), float(about.get(0xA404) or 1)
    if zoom > 1.01:
        print(f"{path.name}: taken with zoom, so its focal length is not used")
        focal_mm = None
    diagonal = math.hypot(*upright.shape[:2])
    return upright, (focal_mm / FILM_DIAGONAL * diagonal if focal_mm else None)


def read_ruler(folder: Path) -> p6_score.Ruler:
    path = folder / "hand.toml"
    if not path.exists():
        raise CannotScore(f"{path} is missing: the three distances between the pen dots")
    said = tomllib.loads(path.read_text(encoding="utf-8"))
    names = ("index_little_mm", "index_wrist_mm", "little_wrist_mm")
    if set(said) != set(names) or not all(30 <= said[name] <= 200 for name in names):
        raise CannotScore(f"{path} needs {', '.join(names)}, each in mm")
    sides = [said[name] / 10 for name in names]
    if 2 * max(sides) >= sum(sides):
        raise CannotScore(f"{path}: these three distances make no triangle. Measure again")
    return p6_score.Ruler(*sides)


# Marking

class Marking:
    """The marks of one photo, in pixels of the photo. First the three dots, then the rim."""

    def __init__(self, has_rim: bool):
        self.has_rim = has_rim
        self.dots: list[list[float] | None] = []
        self.rim: list[list[float]] = []

    def add(self, x: float, y: float) -> None:
        if len(self.dots) < len(DOTS):
            self.dots.append([x, y])
        elif self.has_rim:
            self.rim.append([x, y])

    def not_visible(self) -> None:
        if len(self.dots) < len(DOTS):
            self.dots.append(None)

    def undo(self) -> None:
        if self.rim or self.dots:
            (self.rim or self.dots).pop()

    @property
    def done(self) -> bool:
        return len(self.dots) == len(DOTS) and (not self.has_rim or len(self.rim) >= FEWEST_RIM_MARKS)

    @property
    def asks(self) -> str:
        if len(self.dots) < len(DOTS):
            where = ("INDEX finger knuckle", "LITTLE finger knuckle", "WRIST")[len(self.dots)]
            return f"Click the pen dot at the {where}.  h: the dot is hidden   u: undo   q: save and stop"
        if self.has_rim and not self.done:
            return f"Click the OUTSIDE edge of the rim, all round: {len(self.rim)} of {FEWEST_RIM_MARKS}.  u: undo"
        return "Enter: next photo   u: undo   q: save and stop" + ("   (more rim marks are fine)"
                                                                   if self.has_rim else "")

    def plain(self) -> dict:
        return {"dots": dict(zip(DOTS, self.dots, strict=True)), "rim": self.rim}


def mark(folder: Path) -> None:
    marks = read_marks(folder)
    left = [path for path in photo_files(folder) if path.name not in marks]
    for number, path in enumerate(left, 1):
        made = _mark_one(path, f"{path.name}   ({number} of {len(left)})")
        if made is None:
            break
        marks[path.name] = made.plain()
        (folder / "marks.json").write_text(json.dumps(marks, indent=1), encoding="utf-8")
    print(f"{len(marks)} photos are marked. To mark one again, take it out of {folder / 'marks.json'}")


def _mark_one(path: Path, title: str) -> Marking | None:
    import cv2

    picture = cv2.cvtColor(open_photo(path)[0], cv2.COLOR_RGB2BGR)
    height, width = picture.shape[:2]
    small = min(1.0, WINDOW[0] / width, WINDOW[1] / height)
    shown = cv2.resize(picture, None, fx=small, fy=small, interpolation=cv2.INTER_AREA)
    marking, mouse = Marking(p6_score.read_name(path.name).katori is not None), [0, 0]

    def on_mouse(event, x, y, *_):
        mouse[:] = x, y
        if event == cv2.EVENT_LBUTTONDOWN:
            marking.add(x / small, y / small)

    window = "P6 marks"
    cv2.namedWindow(window, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(window, on_mouse)
    while True:
        cv2.imshow(window, _view(shown, picture, small, marking, mouse, title))
        key = cv2.waitKey(30) & 0xFF
        if key == ord("u"):
            marking.undo()
        elif key == ord("h"):
            marking.not_visible()
        elif key == 13 and marking.done:
            try:
                _oval(path.name, marking.rim)
                return marking
            except CannotScore as problem:
                title = f"{problem}. u: undo"
        elif key == ord("q") or cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
            cv2.destroyAllWindows()
            return None


def _view(shown, picture, small: float, marking: Marking, mouse, title: str):
    """The photo with the marks so far, and the place under the mouse four times as large."""
    import cv2
    import numpy as np

    view = shown.copy()
    for marks, colour in ((marking.dots, (0, 255, 0)), (marking.rim, (0, 200, 255))):
        for place in filter(None, marks):
            cv2.circle(view, tuple(round(value * small) for value in place), 4, colour, 1)
    side, half = 220, 28
    x, y = (round(value / small) for value in mouse)
    around = cv2.copyMakeBorder(picture, half, half, half, half, cv2.BORDER_CONSTANT)
    near = around[max(0, y):y + 2 * half, max(0, x):x + 2 * half]
    if near.shape[:2] == (2 * half, 2 * half):
        near = cv2.resize(near, (side, side), interpolation=cv2.INTER_CUBIC)
        cv2.drawMarker(near, (side // 2, side // 2), (0, 0, 255), cv2.MARKER_CROSS, 24, 1)
        left = 0 if mouse[0] > view.shape[1] / 2 else view.shape[1] - side  # never under the mouse
        if view.shape[0] > side and view.shape[1] > side:
            view[:side, left:left + side] = near
    bar = np.zeros((54, max(view.shape[1], 900), 3), np.uint8)
    for line, text in enumerate((title, marking.asks)):
        cv2.putText(bar, text, (8, 20 + 24 * line), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1,
                    cv2.LINE_AA)
    view = cv2.copyMakeBorder(view, 0, 0, 0, bar.shape[1] - view.shape[1], cv2.BORDER_CONSTANT)
    return cv2.vconcat([view, bar])


def read_marks(folder: Path) -> dict:
    path = folder / "marks.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


# Finding and scoring

def score(folder: Path) -> str:
    files, ruler, marks = photo_files(folder), read_ruler(folder), read_marks(folder)
    unmarked = [path.name for path in files if path.name not in marks]
    if unmarked:
        raise CannotScore(f"{len(unmarked)} photos are not marked yet, such as {unmarked[0]}. Run: mark")
    with _hand_model() as model:
        photos = [_read(path, marks[path.name], model) for path in files]
    text = p6_score.report(p6_score.score(photos, ruler))
    (folder / "report.txt").write_text(text, encoding="utf-8")
    return text


def _hand_model():
    import mediapipe
    from mediapipe.tasks import python as tasks

    if mediapipe.__version__ != REPORTS_NOTHING:
        raise CannotScore(f"MediaPipe {mediapipe.__version__} may send usage numbers to Google. "
                          "Install tests/eval/p6-requirements.txt")
    if not MODEL.exists() or hashlib.sha256(MODEL.read_bytes()).hexdigest() != MODEL_SHA256:
        raise CannotScore(f"{MODEL} is missing or another version. See docs/p6-checklist.md, Setup")
    return tasks.vision.HandLandmarker.create_from_options(tasks.vision.HandLandmarkerOptions(
        base_options=tasks.BaseOptions(model_asset_buffer=MODEL.read_bytes()), num_hands=2))


def _read(path: Path, marks: dict, model) -> p6_score.Photo:
    """One frame record as in docs/palm-input.md. focal_px stays null, as for her videos."""
    import mediapipe

    picture, file_focal = open_photo(path)
    height, width = picture.shape[:2]
    rim = _oval(path.name, marks["rim"])
    found = model.detect(mediapipe.Image(image_format=mediapipe.ImageFormat.SRGB, data=picture))
    hands = [([[p.x * width, p.y * height] for p in flat], [[p.x, p.y, p.z] for p in deep])
             for flat, deep in zip(found.hand_landmarks, found.hand_world_landmarks, strict=True)]
    dots = [marks["dots"][name] for name in DOTS]
    hand = None
    if hands:
        points, depth = min(hands, key=lambda one: _not_hers(one[0], rim))
        hand = {"points": points, "depth_points": depth,
                "knuckles_visible": dots[0] is not None and dots[1] is not None}
    frame = frame_from_plain({"name": path.name, "width": width, "height": height, "seconds": None,
                              "focal_px": None, "sharp": True, "hand": hand, "rim": rim})
    return p6_score.Photo(path.name, p6_score.read_name(path.name), frame,
                          tuple(map(tuple, dots)) if all(dots) else None, file_focal)


def _not_hers(points, rim: dict | None) -> float:
    """Of two hands: the one on the katori, or without a katori the larger one."""
    if rim:
        return math.dist(points[9], (rim["x"], rim["y"]))
    return -math.dist(points[0], points[9])


def _oval(name: str, marks: list) -> dict | None:
    import cv2
    import numpy as np

    if not marks:
        return None
    if len(marks) < FEWEST_RIM_MARKS:
        raise CannotScore(f"{name}: mark at least {FEWEST_RIM_MARKS} places on the rim")
    (x, y), (one, other), angle = cv2.fitEllipseDirect(np.array(marks, np.float32))
    cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    off = max(abs(math.hypot((cos * (a - x) + sin * (b - y)) / one, (cos * (b - y) - sin * (a - x)) / other)
                  - 0.5) for a, b in marks)
    if off > RIM_OFF:
        raise CannotScore(f"{name}: a rim mark is {off:.1%} of the width beside the oval")
    return {"x": x, "y": y, "long_px": max(one, other), "short_px": min(one, other),
            "angle_deg": angle if one >= other else angle + 90}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description="P6: MediaPipe against the allowances in palm.py")
    ask.add_argument("what", choices=("mark", "score", "drawn"))
    ask.add_argument("--folder", type=Path, default=FOLDER, help="one folder for each hand")
    said = ask.parse_args()
    try:
        if said.what == "mark":
            mark(said.folder)
        elif said.what == "score":
            print(score(said.folder))
        else:
            from p6_drawn import draw_all

            draw_all(FOLDER / "drawn")
            print("DRAWN HANDS, NOT PHOTOS: this tests the tool, not MediaPipe\n\n" + score(FOLDER / "drawn"))
    except (CannotScore, p6_score.WrongName) as problem:
        print(problem)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
