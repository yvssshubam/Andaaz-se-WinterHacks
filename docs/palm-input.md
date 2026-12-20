# What S14 hands to the palm-ratio maths

S14 builds to this page. The reader is `frame_from_plain` in `backend/andaaz/palm_input.py`: it refuses
a record with a missing field, an extra field or a number that is not finite. A test reads the example
below, so this page and the code cannot drift apart.

**S14 sends positions, never conclusions.** No palm width, ratio, angle or size in cm. Those are worked
out in `palm.py`, so there is one place where they can be wrong.

## One record for each frame

| Field | What it is |
| --- | --- |
| `name` | The frame's key in S3, or the photo's file name. Unique in the clip |
| `width`, `height` | Whole pixels of the original frame, upright (the video's rotation tag applied), not cropped and not made smaller |
| `seconds` | Where the frame is in its part. `null` for a single photo. Used to notice points that jump |
| `focal_px` | The lens's focal length in pixels of this frame, only when the file itself says it. Else `null`. Never a guess: with `null` the maths allows for every main phone camera |
| `sharp` | `false` when the frame is blurred. S14 sets the limit |
| `hand` | The hand on the katori, or `null`. With two hands: the one whose knuckles show |
| `rim` | The oval of the katori she holds, or `null` when too little of the rim shows to fit one |

`hand`:

| Field | What it is |
| --- | --- |
| `points` | 21 pairs, x and y, in pixels of the original frame (MediaPipe `hand_landmarks` times width and height; from a crop, moved back to the full frame). Order as MediaPipe: 0 wrist, 4 thumb tip, 5 index knuckle, 17 little-finger knuckle, 20 little fingertip |
| `depth_points` | 21 triples, x, y and z, as MediaPipe gives them in `hand_world_landmarks`. x right, y down, z away from the phone. **They are made for a typical hand, so only directions are used, never lengths.** Nobody may read a size from them |
| `knuckles_visible` | `false` when the katori or the other hand hides point 5 or 17. MediaPipe then invents the point and does not say so |

`rim`, the oval through the **outside** edge of the rim, fitted in original pixels:

| Field | What it is |
| --- | --- |
| `x`, `y` | Its middle |
| `long_px`, `short_px` | The **whole** axes, edge to edge, not half |
| `angle_deg` | From the picture's x axis to the long axis, towards y (down) |

## Which frames

1. **One list for each "katori":** 6 to 10 frames spread over the 2 seconds before she says it, while she
   holds it. This goes to `read_clip`. The maths needs 3 good ones after skipping.
2. **One list for the whole video:** 20 or more frames with her hand in them, holding something or not (`rim`
   may be `null`). This goes to `learn_shape`, which needs 3 frames in which her palm faces the phone.
   Without them no turned hand can be corrected and there is no ratio. The frames of list 1 belong in it too.

S14 skips nothing: it sends every frame with its flags, and `read_clip` says why each one was skipped.

## Example (made up, not a real hand)

```json
{
  "name": "frames/r1/p1/000123.jpg",
  "width": 1080, "height": 1920,
  "seconds": 123.25, "focal_px": null, "sharp": true,
  "hand": {
    "points": [
      [567.0, 642.3], [540.4, 714.7], [512.5, 783.7], [504.2, 817.6],
      [490.0, 863.6], [686.2, 936.7], [687.5, 1027.7], [690.2, 1085.3],
      [687.4, 1133.7], [598.4, 924.4], [594.7, 1022.9], [600.6, 1090.4],
      [600.3, 1153.3], [515.6, 907.1], [518.3, 1002.8], [522.0, 1063.5],
      [519.2, 1108.1], [447.1, 903.0], [504.3, 975.6], [551.5, 1029.7],
      [581.4, 1079.8]
    ],
    "depth_points": [
      [-0.0001, -0.0671, 0.0042], [-0.0097, -0.0424, 0.0279], [-0.0193, -0.0177, 0.0515], [-0.0257, -0.0012, 0.0672],
      [-0.0322, 0.0152, 0.0829], [0.0438, 0.0396, -0.0143], [0.0439, 0.0726, -0.0164], [0.0439, 0.0946, -0.0177],
      [0.0439, 0.1129, -0.0189], [0.0118, 0.0349, -0.0168], [0.0118, 0.072, -0.0191], [0.0119, 0.0967, -0.0207],
      [0.0119, 0.1173, -0.022], [-0.0174, 0.0309, -0.0087], [-0.0174, 0.0638, -0.0108], [-0.0174, 0.0858, -0.0122],
      [-0.0173, 0.1041, -0.0133], [-0.0438, 0.0275, 0.01], [-0.0208, 0.057, 0.0019], [-0.0055, 0.0766, -0.0036],
      [0.0073, 0.093, -0.0081]
    ],
    "knuckles_visible": true
  },
  "rim": {"x": 540.4, "y": 968.3, "long_px": 317.1, "short_px": 229.5, "angle_deg": -176.7}
}
```

## How S14 fills it (2026-12-20)

- **Which lines:** every line whose amount is one of her bowls (katori, katora, cup), at most 12 a
  recipe. A glass is held round its side and a spoon is far smaller than her knuckles, so neither is
  measured. List 1 is 8 frames spread over the 2 seconds before the utensil word starts; list 2 is 40
  frames over the whole video, spread by the length of each part (`backend/andaaz/palm_frames.py`).
- **`name`:** `F{part}T{milliseconds}`, the id the picture tools give a frame, so the agent's
  `measure_frame` takes the same ids. Frames are cut at their original size by ffmpeg from `raw/`
  and never saved; only the records are, in `stages/{recipe}/palm.json`.
- **`focal_px`:** always `null` for her videos (a video file does not say it).
- **`sharp`:** the variance of the Laplacian over her hand, on a picture scaled so her palm is 64 pixels
  wide, at least 30. A frame with no hand is not sharp. Provisional (open issue 59).
- **`knuckles_visible`:** `false` when point 5 or 17 is outside the picture or inside her other hand.
  A knuckle hidden by the katori itself is not seen yet (open issue 59).
- **`rim`:** searched in a square 8 palm widths across around her knuckles, with her hands, her arm and
  her own skin colour taken out, at 0.9 to 6 palm widths and no flatter than 0.45. Most of the outline
  that shows must lie on an edge running the same way, all round it; otherwise `null`. The rules
  and their reasons are at the top of `backend/functions/palm/measure.py`.
