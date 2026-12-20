# P6 checklist: how well does MediaPipe measure a real hand on a real katori?

You do this with your Android phone, a few katoris and one hand. Plan about half an hour for the photos and
about the same for marking them on the laptop. Nothing here is deployed, nothing goes to AWS, and no photo
leaves the laptop.

**Why:** the palm-ratio code (`backend/andaaz/palm.py`) allows for certain errors of MediaPipe. Those
allowances were chosen on made-up hands. These photos show the real errors, next to each allowance.

**What you need:** the phone, the laptop and a USB cable, a ruler with millimetres, a dark pen (a washable
marker or an eyeliner pencil), **3 round katoris** of clearly different widths (small, middle, big, each at
least 20 percent wider than the one before), and someone to take the photos while the other person holds.
If you have one: a 4th katori only a little wider than one of the three (less than 15 percent).

## Setup on the laptop (already done on this one, 2026-12-20)

In the repository folder, in a terminal:

```
.venv/Scripts/python -m venv local/p6/.venv
local/p6/.venv/Scripts/python -m pip install -r tests/eval/p6-requirements.txt
curl.exe -o local/p6/hand_landmarker.task https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task
```

Check that it works, on drawn hands: `local/p6/.venv/Scripts/python tests/eval/p6_photos.py drawn`. It ends
with a report that has some EXCEEDED lines. That is fine: they are about a drawing.

The MediaPipe version is fixed on purpose: newer ones send usage numbers (not photos) to Google, and the
tool refuses them. Everything in `local/` is ignored by git.

## Step 1: measure each katori

1. Lay the ruler across the **outside** of the rim, over the middle, from outer edge to outer edge.
2. Measure in 3 directions. **Are they more than 2 mm apart?** Then it is not round: use another katori.
3. Take the middle of the three, in whole **mm**. That number goes in the file names.
4. Give each katori a short name in small letters, without spaces or digits: `choti`, `badi`, `steel`.

## Step 2: three pen dots on the hand, and measure them

Use the same hand for everything. Let the hand hold a katori the usual way while you put the dots and while
you measure, because skin moves over the knuckles.

1. Three small dots (about 2 mm) on the **back** of the hand:
   - **index**: on top of the index finger's big knuckle, where the finger meets the hand
   - **little**: the same on the little finger
   - **wrist**: in the middle of the wrist, on the crease you see when the hand bends back
2. Measure the three straight distances between the dots, in mm, each 3 times, and take the middle value.
   Hold the ruler straight from dot to dot; do not bend it over the skin.
3. Write them in a new file `local/p6/hand.toml`, with your numbers:

```
index_little_mm = ...
index_wrist_mm = ...
little_wrist_mm = ...
```

The dots are there because the file name gives the true katori, but only a ruler can say how wide and how
turned the hand really is. Without them the tool could not tell which allowance is wrong.

## Step 3: the photos

**Phone settings:** the normal camera at **1x** (not 0.5x, no zoom), photo mode (not portrait), no filters,
and **JPG** (Samsung: Camera settings, Advanced picture options, "High efficiency pictures" off).

**In every photo:**
- the whole rim and the whole hand with the wrist are inside the picture, not cut off
- hand and katori together fill about half of the picture, near its middle
- all three dots can be seen (the resting photos are the exception)
- sharp, normal kitchen light. Delete blurred ones and take them again
- the katori is empty and held level, over the counter. No other hand, no face

**The usual grip:** the hand comes from above, the thumb on one edge of the rim and the little finger on the
opposite edge.

**5 photos for each set.** Between two photos of a set, move the hand or the phone a little, as in a video.

| Set | File names | Katori | What to do |
| --- | --- | --- | --- |
| Open hand | `hand_open_a_1.jpg` to `_5` | none | The back of the flat hand straight to the phone, fingers a little apart |
| Grip, near | `<katori>_<mm>mm_grip_a_1` to `_5` | each of the 3 | Usual grip. Phone about 40 cm away, looking straight at the back of the hand |
| Grip, far | `..._grip_b_1` to `_5` | each of the 3 | The same from about 70 cm, the phone held sideways and a bit lower (about 60 degrees above the counter) |
| Turned a little | `..._turned_a_1` to `_5` | middle | Usual grip, the hand turned 20 to 35 degrees like a door on its hinge: one knuckle comes nearer to the phone |
| Turned more | `..._turned_b_1` to `_5` | middle | The same, 35 to 55 degrees |
| Tipped | `..._tipped_a_1` to `_5` | middle | Usual grip, the wrist clearly lower or higher than the knuckles as seen from the phone, 30 to 50 degrees |
| Resting | `..._resting_a_1` to `_5` | middle | The katori sits in the open palm, the fingers below the rim |
| If you have it: nearly the same size | `..._grip_a_1`, `..._grip_b_1` and so on | the 4th | As "Grip, near" and "Grip, far" |

That is 55 photos, or 65 with the 4th katori. The angles need not be exact: the dots say what they really were.
The **turned** sets matter most. A flat hand looks nearly the same when it turns a few degrees, so there even
a ruler cannot say who is right, and the report says "not clear".

**File names** are `<katori>_<mm>mm_<grip, turned, tipped or resting>_<set letter>_<number>.jpg`. For example, a
katori you call `badi` with a rim of 126 mm: `badi_126mm_grip_a_1.jpg`. The tool lists every name it cannot
read, and stops if one katori has two widths.

## Step 4: onto the laptop

1. Copy the photos with the USB cable (not WhatsApp: it shrinks them and removes the lens data).
2. Put them straight into `C:\andaaz-se\local\p6\`, next to `hand.toml`, with the names above.

A second person's hand goes into its own folder with its own `hand.toml`, for example `local/p6/second/`. Then add
`--folder local/p6/second` to both commands below.

## Step 5: mark the photos

`local/p6/.venv/Scripts/python tests/eval/p6_photos.py mark`

A window shows each photo, and the corner shows the place under the mouse four times as large.

1. Click the three pen dots: index, little, wrist. If a dot is hidden, press **h** instead.
2. Click **8 or more** places on the **outside** edge of the rim, as far all round as you can see it. Skip
   the parts behind fingers. Do not guess where it might be.
3. **Enter** for the next photo. **u** takes back the last click. **q** saves and stops; the same command goes on
   where you stopped.

If it says a rim mark is beside the oval, one click was off: press **u** until it is gone, and click again.

## Step 6: the report

`local/p6/.venv/Scripts/python tests/eval/p6_photos.py score`

It is shown on the screen and saved as `local/p6/report.txt`. It has no pictures, only numbers and file names.

| Part | Pass | Fail |
| --- | --- | --- |
| Allowances | no EXCEEDED line with "whole sets" above 0, and at most a few "not clear" | an allowance exceeded in a whole set: it is too small |
| Size from another katori | MISSED: 0 | any MISSED |
| Which katori is it | WRONG: 0. "unsure" and "no reading" are fine: she is asked | any WRONG |
| Resting | taken for the usual grip: 0 | more than 0 |
| No hand found | a few | most photos of a set |

A fail does not drop the palm ratio. I show you the numbers, propose a new allowance, and change it only
with your approval. A larger allowance means more questions for her, not wrong answers.

**Tipped hands:** the report lists each photo skipped because the hand was tipped, with its real angle and how
far off the katori would have been. With that you decide whether 25 degrees stays the limit.

**What these photos cannot show:** whether the app finds the rim by itself and notices a hidden knuckle (you did
both by hand; S14 tests them against your marks), and how much worse video frames are than photos.

## What to send back

- The text of `local/p6/report.txt`. Please do not send the photos: I do not need them.
- Phone model, which hand (left or right), and whether the hand had rings, mehndi or wet skin.
- Anything awkward: a pose that felt unnatural, a rim that was hard to see on steel.

Keep the photos, `hand.toml` and `marks.json` in `local/p6/`: S14 tests its own rim finder on them.
