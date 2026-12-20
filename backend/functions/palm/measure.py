"""The picture work of the palm step, inside the container: MediaPipe finds her hand, OpenCV fits the
rim. One frame in, one record out, exactly as docs/palm-input.md says (palm_frames.frame_record).

Measuring doc, "Measuring the katori against her own hand", steps 2 to 4:
2. MediaPipe Hand Landmarker marks her knuckles and wrist (21 points, and its own 3D points).
3. A crop near the hand, so clutter further away cannot be taken for the rim.
4. An oval fitted to the outside edge of the rim, in original pixels.

Positions only. No width in cm, no palm width and no ratio is worked out here (palm.py does that).
Every limit below is PROVISIONAL (open issue 59): chosen on drawn hands, to be checked on the P6 photos.
"""

import hashlib
import math
from pathlib import Path

import cv2
import numpy as np
from andaaz.palm_frames import frame_record, knuckles_visible, pick_hand
from andaaz.palm_input import INDEX_KNUCKLE, LITTLE_KNUCKLE

MEDIAPIPE_VERSION = "0.10.21"  # from 0.10.35 on, MediaPipe sends usage numbers to Google
HAND_MODEL_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"

# The blur flag: variance of the Laplacian of the hand, on a picture where her palm is PALM_PIXELS wide
PALM_PIXELS = 64
SHARP_AT = 30.0  # PROVISIONAL

# The rim search, all in palm widths (index to little-finger knuckle) of this frame. These say where to
# look and what shape counts as an oval, never how big a katori is: palm.py compares sizes, and a
# frame outside them only loses its rim, never gains one
CROP = 4.0  # half the side of the crop, around the middle of the knuckles
LONGEST = 6.0  # the rim's long axis
SHORTEST = 0.9  # her thumb and little finger hold opposite edges, so the rim is about as wide as her knuckles at least
FLATTEST = 0.45  # short over long axis: the phone looks down at the rim at 27 degrees or more. Flatter
# ovals were fingers and shadows on the drawn hands; such a frame loses its rim, it never gains a wrong one
FURTHEST = 2.5  # the oval's middle from the knuckles; palm.py allows 2.0, so palm.py decides
FINGER_COVER = 0.4  # how thick her fingers are drawn when they are taken out of the edges
SKIN_NEAREST, SKIN_SPREADS, SKIN_GROW = 6.0, 3.0, 0.06  # Lab a-b distance, spreads, palm widths
SKIN_NEAR_HAND = 0.25  # palm widths around her hands where her skin colour is looked for
ARM_LENGTH, ARM_WIDTH = 3.0, 1.3  # her forearm, from the wrist away from the fingers: its two sides are no rim

EDGE_PERCENTILE, EDGE_FLOOR, EDGE_LOW_SHARE = 95, 24.0, 0.4  # Canny's limits, from the crop's own edges
WORK_SIDE = 960  # the crop is searched at this size, then fitted again in original pixels
FACING_BLUR = 2.0  # pixels: the softer picture whose edges say which way they run
SAME_WAY = 0.9  # cosine: an edge counts for the oval only when it runs along it
ON_EDGE_PX = 2.0  # an outline point this near an edge pixel lies on the rim (in the searched crop)
OUTLINE_POINTS = 180
LEAST_SEEN = 0.3  # share of the outline in the picture and not under a hand: her hand covers much of it
SECTORS, LEAST_SECTORS = 8, 5  # the edge must lie round the oval, in two opposite pieces at least:
# an oval fitted to one short arc can be any size
LEAST_ON_EDGE = 0.6  # share of the seen outline that lies on an edge
SAME_MIDDLE = 0.08  # of the long axis: two ovals around the same middle are two edges of one rim
OUTER_AT_MOST = 1.1  # the outside edge of the lip is at most this much wider than its inside edge
REFITS = 3
MOST_CONTOURS, PAIRED_CONTOURS = 30, 10

FINGERS = ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20))
PALM_OUTLINE = (0, 1, 5, 9, 13, 17)
PALM_MIDDLE = (0, 5, 9, 13, 17)  # where her skin colour is sampled


class WrongMediaPipe(RuntimeError):
    """Another MediaPipe or another hand model than the pinned ones. Nothing is measured."""


class HandFinder:
    """MediaPipe Hand Landmarker, at most two hands, on one still picture at a time."""

    def __init__(self, model_path: str | Path):
        import mediapipe
        from mediapipe.tasks import python as tasks

        if mediapipe.__version__ != MEDIAPIPE_VERSION:
            raise WrongMediaPipe(f"MediaPipe {mediapipe.__version__} may send usage numbers to Google")
        model = Path(model_path).read_bytes()
        if hashlib.sha256(model).hexdigest() != HAND_MODEL_SHA256:
            raise WrongMediaPipe("the hand model is another version")
        self._mediapipe = mediapipe
        self._model = tasks.vision.HandLandmarker.create_from_options(tasks.vision.HandLandmarkerOptions(
            base_options=tasks.BaseOptions(model_asset_buffer=model), num_hands=2))

    def hands(self, rgb: np.ndarray) -> list[tuple[list[list[float]], list[list[float]]]]:
        """(21 points in pixels of this picture, 21 of MediaPipe's own 3D points) for each hand."""
        height, width = rgb.shape[:2]
        found = self._model.detect(self._mediapipe.Image(image_format=self._mediapipe.ImageFormat.SRGB,
                                                         data=np.ascontiguousarray(rgb)))
        return [([[point.x * width, point.y * height] for point in flat],
                 [[point.x, point.y, point.z] for point in deep])
                for flat, deep in zip(found.hand_landmarks, found.hand_world_landmarks, strict=True)]


def measure_picture(rgb: np.ndarray, name: str, seconds: float | None, finder: HandFinder,
                    focal_px: float | None = None) -> dict:
    """One upright frame at its original size: its record for palm.py."""
    height, width = rgb.shape[:2]
    grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    found = finder.hands(rgb)
    every_hand = [points for points, _ in found]
    candidates = []
    for at, (points, depth) in enumerate(found):
        others = every_hand[:at] + every_hand[at + 1:]
        candidates.append({"points": points, "depth_points": depth,
                           "knuckles_visible": knuckles_visible(points, others, width, height),
                           "rim": find_rim(grey, lab, points, every_hand)})
    hand = pick_hand(candidates)
    sharp = hand_sharpness(grey, hand["points"]) >= SHARP_AT if hand else False
    return frame_record(name, width, height, seconds, sharp, hand, focal_px)


def palm_width(points) -> float:
    """Only to scale the search and the blur measure of this one frame. Never sent anywhere."""
    return math.dist(points[INDEX_KNUCKLE], points[LITTLE_KNUCKLE])


def hand_sharpness(grey: np.ndarray, points) -> float:
    """Variance of the Laplacian over her hand, at a scale set by her palm in this frame, so a hand
    far away is not called blurred for being small."""
    palm = palm_width(points)
    if palm < 4:
        return 0.0
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    margin = 0.3 * palm
    x0, y0 = max(0, int(min(xs) - margin)), max(0, int(min(ys) - margin))
    x1, y1 = min(grey.shape[1], int(max(xs) + margin) + 1), min(grey.shape[0], int(max(ys) + margin) + 1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return 0.0
    scale = PALM_PIXELS / palm
    box = cv2.resize(grey[y0:y1, x0:x1], None, fx=scale, fy=scale,
                     interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    return float(cv2.Laplacian(box, cv2.CV_64F).var())


# The rim

class Edges:
    """The edges of one crop with her hands taken out, and which way each one faces."""

    def __init__(self, grey: np.ndarray, cover: np.ndarray):
        smooth = cv2.GaussianBlur(grey, (5, 5), 0)
        gx, gy = cv2.Sobel(smooth, cv2.CV_32F, 1, 0), cv2.Sobel(smooth, cv2.CV_32F, 0, 1)
        strength = cv2.magnitude(gx, gy)
        outside = strength[cover == 0]
        high = max(EDGE_FLOOR, float(np.percentile(outside, EDGE_PERCENTILE))) if outside.size else EDGE_FLOOR
        self.map = cv2.Canny(smooth, high * EDGE_LOW_SHARE, high, L2gradient=True)
        self.map[cover > 0] = 0
        self.cover = cover
        # Directions from a softer picture, so a point a pixel or two beside an edge still shows its way
        soft = cv2.GaussianBlur(grey, (0, 0), FACING_BLUR)
        self.gx, self.gy = cv2.Sobel(soft, cv2.CV_32F, 1, 0), cv2.Sobel(soft, cv2.CV_32F, 0, 1)
        self.distance = cv2.distanceTransform(255 - self.map, cv2.DIST_L2, 3)
        self.ys, self.xs = np.nonzero(self.map)

    def faces(self, oval, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
        """True where the edge at (x, y) runs along the oval: its gradient points across the outline."""
        across = _across(oval, xs, ys)
        gx, gy = self.gx[ys, xs], self.gy[ys, xs]
        length = np.hypot(gx, gy) * np.hypot(across[:, 0], across[:, 1])
        agree = np.abs(gx * across[:, 0] + gy * across[:, 1]) / np.maximum(length, 1e-9)
        return (agree >= SAME_WAY) & (length > 0)


def find_rim(grey: np.ndarray, lab: np.ndarray, points, every_hand) -> dict | None:
    """The oval through the outside edge of the rim of the katori in this hand, in pixels of the whole
    frame, or None when too little of a rim shows to fit one. lab: the same frame in CIE Lab, for
    the colour of her skin."""
    palm = palm_width(points)
    if palm < 6:
        return None
    knuckles = np.mean([points[INDEX_KNUCKLE], points[LITTLE_KNUCKLE]], axis=0)
    half = CROP * palm
    x0, y0 = max(0, int(knuckles[0] - half)), max(0, int(knuckles[1] - half))
    x1, y1 = min(grey.shape[1], int(knuckles[0] + half)), min(grey.shape[0], int(knuckles[1] + half))
    if x1 - x0 < 16 or y1 - y0 < 16:
        return None
    crop = grey[y0:y1, x0:x1]
    shift = np.array([x0, y0], float)
    skin = _her_skin(lab[y0:y1, x0:x1], np.asarray(points, float) - shift,
                     [np.asarray(hand, float) - shift for hand in every_hand], palm)
    scale = min(1.0, WORK_SIDE / max(crop.shape))
    work = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else crop
    work_skin = cv2.resize(skin, (work.shape[1], work.shape[0]), interpolation=cv2.INTER_NEAREST)
    edges = Edges(work, _hand_cover(work.shape, [(np.asarray(hand, float) - shift) * scale
                                                 for hand in every_hand], palm * scale, work_skin))
    anchor = (knuckles - shift) * scale
    found = _best_oval(edges, anchor, palm * scale)
    if found is None:
        return None
    # Fitted again in original pixels, on the edges of the crop at its full size, and checked again
    if scale < 1:
        full = Edges(crop, _hand_cover(crop.shape, [np.asarray(hand, float) - shift for hand in every_hand],
                                       palm, skin))
        oval = _scaled(found, 1 / scale)
        refitted = _refit(full, oval, ON_EDGE_PX / scale)
        if refitted is not None and _could_be_rim(refitted, knuckles - shift, palm) \
                and _well_supported(_support(refitted, full, ON_EDGE_PX / scale)):
            oval = refitted
    else:
        oval = found
    (x, y), (one, other), angle = oval
    return {"x": x + x0, "y": y + y0, "long_px": max(one, other), "short_px": min(one, other),
            "angle_deg": _towards_y(angle if one >= other else angle + 90)}


def _towards_y(angle: float) -> float:
    """The long axis is a line, so its angle is kept in -90 to 90 degrees."""
    return (angle + 90) % 180 - 90


def _her_skin(lab: np.ndarray, points: np.ndarray, every_hand, palm: float) -> np.ndarray:
    """Every pixel near her hands as coloured as the middle of her palm in this frame, a little
    widened: a finger MediaPipe put in the wrong place, the edge of her arm. Her own colour in this
    light, so no typical skin colour is used. Only near her hands, so a wooden table of the same
    colour does not cover the rim."""
    inside = np.zeros(lab.shape[:2], np.uint8)
    cv2.fillConvexPoly(inside, np.round(points[list(PALM_MIDDLE)]).astype(np.int32), 255)
    sample = lab[inside > 0][:, 1:].astype(np.float32)  # a and b only: light changes L most
    if len(sample) < 20:
        return np.zeros(lab.shape[:2], np.uint8)
    middle = np.median(sample, axis=0)
    spread = np.median(np.abs(sample - middle), axis=0)
    near = max(SKIN_NEAREST, SKIN_SPREADS * float(np.hypot(*spread)))
    apart = np.hypot(*(lab[:, :, 1:].astype(np.float32) - middle).transpose(2, 0, 1))
    reach = max(1, round(SKIN_NEAR_HAND * palm))
    near_hand = cv2.dilate(_hand_cover(lab.shape, every_hand, palm),
                           cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * reach + 1, 2 * reach + 1)))
    skin = np.where((apart <= near) & (near_hand > 0), 255, 0).astype(np.uint8)
    grow = max(1, round(SKIN_GROW * palm))
    return cv2.dilate(skin, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1, 2 * grow + 1)))


def _hand_cover(shape, hands, palm: float, skin: np.ndarray | None = None) -> np.ndarray:
    """Her hands drawn in: their edges are not the rim, and the rim under them is not seen."""
    cover = np.zeros(shape[:2], np.uint8) if skin is None else skin.copy()
    thick = max(2, round(FINGER_COVER * palm))
    for hand in hands:
        cv2.fillConvexPoly(cover, cv2.convexHull(np.round(hand[list(PALM_OUTLINE)]).astype(np.int32)), 255)
        for finger in FINGERS:
            line = np.round(hand[[0, *finger] if finger[0] != 1 else list(finger)]).astype(np.int32)
            cv2.polylines(cover, [line], False, 255, thick)
        wrist, middle = hand[0], hand[9]
        away = wrist - middle
        if np.hypot(*away) > 0:
            elbow = wrist + away / np.hypot(*away) * ARM_LENGTH * palm
            cv2.line(cover, tuple(np.round(wrist).astype(int)), tuple(np.round(elbow).astype(int)), 255,
                     max(2, round(ARM_WIDTH * palm)))
    return cover


def _best_oval(edges: Edges, anchor: np.ndarray, palm: float):
    contours, _ = cv2.findContours(edges.map, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    shortest = max(12, round(0.15 * palm))
    long_ones = sorted((c.reshape(-1, 2) for c in contours if len(c) >= shortest), key=len,
                       reverse=True)[:MOST_CONTOURS]
    tries = [*long_ones, *(np.vstack([one, other]) for at, one in enumerate(long_ones[:PAIRED_CONTOURS])
                           for other in long_ones[at + 1:PAIRED_CONTOURS])]
    scored = []
    for points in tries:
        oval = cv2.fitEllipseDirect(points.astype(np.float32))
        for _ in range(REFITS):
            if not _could_be_rim(oval, anchor, palm):
                break
            oval = _refit(edges, oval, ON_EDGE_PX) or oval
        if not _could_be_rim(oval, anchor, palm):
            continue
        support = _support(oval, edges, ON_EDGE_PX)
        if _well_supported(support):
            scored.append((support[0] * support[1], oval))
    if not scored:
        return None
    best = max(scored, key=lambda row: row[0])[1]
    same_rim = [oval for _, oval in scored
                if math.dist(oval[0], best[0]) <= SAME_MIDDLE * max(best[1])
                and max(best[1]) <= max(oval[1]) <= OUTER_AT_MOST * max(best[1])]
    return max(same_rim, key=lambda oval: max(oval[1]))  # the outside edge of the rim


def _could_be_rim(oval, anchor: np.ndarray, palm: float) -> bool:
    (x, y), (one, other), _ = oval
    if not all(map(math.isfinite, (x, y, one, other))) or min(one, other) <= 0:
        return False
    long, short = max(one, other), min(one, other)
    return (SHORTEST * palm <= long <= LONGEST * palm and short / long >= FLATTEST
            and math.dist((x, y), anchor) <= FURTHEST * palm)


def _outline(oval, count: int = OUTLINE_POINTS) -> np.ndarray:
    (x, y), (one, other), angle = oval
    turn = math.radians(angle)
    t = np.linspace(0, 2 * math.pi, count, endpoint=False)
    a, b = one / 2 * np.cos(t), other / 2 * np.sin(t)
    return np.stack([x + a * math.cos(turn) - b * math.sin(turn),
                     y + a * math.sin(turn) + b * math.cos(turn)], axis=1)


def _across(oval, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """At each point, the direction across the oval's outline (the normal of the oval through it)."""
    (x, y), (one, other), angle = oval
    turn = math.radians(angle)
    dx, dy = xs - x, ys - y
    u, v = dx * math.cos(turn) + dy * math.sin(turn), -dx * math.sin(turn) + dy * math.cos(turn)
    nu, nv = u / (one / 2) ** 2, v / (other / 2) ** 2
    return np.stack([nu * math.cos(turn) - nv * math.sin(turn), nu * math.sin(turn) + nv * math.cos(turn)],
                    axis=1)


def _support(oval, edges: Edges, near: float) -> tuple[float, float, set[int]]:
    """Share of the outline that can be seen (in the crop, not under a hand), share of that on an
    edge running the same way, and in which of SECTORS equal pieces of the outline one was found."""
    outline = np.round(_outline(oval)).astype(int)
    sector = np.arange(len(outline)) * SECTORS // len(outline)
    height, width = edges.map.shape
    inside = (outline[:, 0] >= 0) & (outline[:, 0] < width) & (outline[:, 1] >= 0) & (outline[:, 1] < height)
    outline, sector = outline[inside], sector[inside]
    seen = edges.cover[outline[:, 1], outline[:, 0]] == 0
    outline, sector = outline[seen], sector[seen]
    if not len(outline):
        return 0.0, 0.0, set()
    xs, ys = outline[:, 0], outline[:, 1]
    on_edge = (edges.distance[ys, xs] <= near) & edges.faces(oval, xs, ys)
    return len(outline) / OUTLINE_POINTS, float(on_edge.mean()), set(sector[on_edge].tolist())


def _well_supported(support: tuple[float, float, set[int]]) -> bool:
    seen, on_edge, sectors = support
    return (seen >= LEAST_SEEN and on_edge >= LEAST_ON_EDGE and len(sectors) >= LEAST_SECTORS
            and any((one + SECTORS // 2) % SECTORS in sectors for one in sectors))


def _refit(edges: Edges, oval, near: float):
    """The oval fitted again to every edge pixel within `near` of it that runs the same way. None
    when too few are there."""
    xs, ys = edges.xs, edges.ys
    if len(xs) < 5:
        return None
    (x, y), (one, other), angle = oval
    turn = math.radians(angle)
    dx, dy = xs - x, ys - y
    u, v = dx * math.cos(turn) + dy * math.sin(turn), -dx * math.sin(turn) + dy * math.cos(turn)
    radius = np.sqrt((u / (one / 2)) ** 2 + (v / (other / 2)) ** 2)
    off = np.abs(radius - 1) * np.hypot(u, v) / np.maximum(radius, 1e-9)
    close = off <= near
    close[close] = edges.faces(oval, xs[close], ys[close])
    if close.sum() < 12:
        return None
    return cv2.fitEllipseDirect(np.stack([xs[close], ys[close]], axis=1).astype(np.float32))


def _scaled(oval, factor: float):
    (x, y), (one, other), angle = oval
    return (x * factor, y * factor), (one * factor, other * factor), angle
