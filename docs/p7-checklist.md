# P7 checklist: can this phone do the AR utensil measurement?

You do this on your Android phone. It takes about 45 minutes. Nothing here is deployed, and nothing is
sent to AWS. Write each result down as you go (see "What to send back" at the end).

**What you need:** the phone, a USB cable, a laptop with Chrome, a ruler or tape measure (no measuring app is needed), a box
(cereal box or similar), a steel tumbler (glass), a few small pieces of tape, a plain cloth or a wooden
table (a glossy counter gives AR too little to track).

## Setup A: run the check page through localhost, with no deploy

1. **Phone:** Settings, About phone, tap "Build number" 7 times. Then Settings, System, Developer options,
   turn on **USB debugging**.
2. Plug the phone into the laptop. Accept "Allow USB debugging?" on the phone.
3. **Laptop**, in the repository folder, in a terminal:
   `python tests/web/preview/serve.py`
   (it listens on 127.0.0.1 port 8765 only; stop it with Ctrl+C when you are done).
4. **Laptop Chrome:** open `chrome://inspect/#devices`.
   - Tick **Discover USB devices**. Your phone should be listed. If not, check the cable, and that
     Chrome on the phone is open.
   - Click **Port forwarding...**, add: port `8765`, address `localhost:8765`, tick **Enable port forwarding**,
     Done. The status next to it should turn green.
5. **Phone Chrome:** open `http://localhost:8765/tests/p7/phone_check.html`.
   It says "Secure page: true" because localhost counts as secure. If you see "This site can't be
   reached", step 3 or step 4 is not running.

The hit-test sample in test 2 is a public page on the internet. It needs no forwarding, only mobile data
or Wi-Fi.

## Test 1: ARCore is there

1. Play Store, search **Google Play Services for AR**, open it.
   - Look at the button: **Install** or **Update** or **Open** is fine. "Your device isn't compatible with
     this version" or no install button means the phone is not supported.
2. Open `http://localhost:8765/tests/p7/phone_check.html`. Read the "1. AR support" box.

| | Pass | Fail |
| --- | --- | --- |
| Play Store | installs or is already installed | not compatible |
| Check page | `immersive-ar supported: true` in green | `false`, or "navigator.xr is missing" |

**Fail on either line: AR does not work on this phone.** Tests 2 and 3 cannot run, so skip them and do test 4
(the tilt sensor does not need AR). Note the phone model, Android version and Chrome version, and tell me.
This does not drop AR: see "What counts as P7 passed".

## Test 2: steady hit-test at 20 to 30 cm

Do this on the plain cloth or wooden table, in normal room light.

1. Phone Chrome: open `https://immersive-web.github.io/webxr-samples/hit-test.html`, tap **Start AR**, allow
   the camera.
2. Put the box and the steel tumbler on the table. Put a small piece of tape exactly at the base edge of
   each (where it meets the table).
3. Hold the phone about 25 cm from the tape (about the length of your hand from the wrist to the fingertip,
   plus a bit). Move it slowly, like scanning a room.
4. Do these three things, each three times:
   - **Find:** how long until a reticle (the little marker ring) sits on the table?
   - **Land:** put the reticle on the tape at the base edge. Hold still for 10 seconds. How far does it drift
     from the tape?
   - **Move back:** keep the reticle on the tape and walk the phone back about 10 cm slowly. Does it stay
     put?

| | Pass | Fail |
| --- | --- | --- |
| Find | within about 5 seconds, 3 of 3 times | longer, or sometimes never |
| Land | stays within about 5 mm of the tape, 3 of 3 | wanders about 1 cm or more, or jumps |
| Move back | stays on the tape as you move | slides, jumps, or the surface is lost |

These limits are my reading of "quickly" and "steady" in the design (it only gives 5 mm and 1 cm for the ruler
test). Tell me if you want them different. **If the reticle is shaky:** try a cloth or a wooden table, brighter
light, and move more slowly, then repeat. A glossy counter is a known problem, so a fail on a glossy surface
that passes on a cloth is a pass with a note ("needs a cloth").

## Test 3: ruler test, within 5 mm on the tumbler

This uses my own two-tap page, which runs the same WebXR hit-test path that the AR capture will use. It
measures under the same conditions as our measuring technique (`docs/design/measuring-design.md`): the phone
**20 to 30 cm** from the surface, and the camera at **30 to 45 degrees** above the counter (the same band
as the angle guide). It only checks how accurate the phone is. It is not our measuring method; that is S17.
It sends nothing anywhere: no network calls, the numbers stay on the screen.

1. With the ruler, measure the **outside width of the tumbler at its base**, to the millimetre. Do it 3
   times and take the middle value. Do the same for one side of the box.
2. Phone Chrome: open `http://localhost:8765/tests/p7/two_tap_measure.html` (Setup A must be running).
   - Under the title it must say `immersive-ar supported: true`.
   - Type the ruler value (in mm) into "Ruler value" so the page can compare for you.
   - Tap **Start AR** and allow the camera.
3. The page shows two live figures: **Tilt** (the camera's angle above the counter, 0 is level and 90 is
   straight down, need 30 to 45) and **Distance** (from the phone to the surface point under the ring, need
   20 to 30 cm). Each says OK or outside. The ring is **green** only when the surface is found and both are OK,
   and **red** when one is outside. **Mark point is switched off** unless both are OK, so you cannot take a
   reading outside the bands. Tilt comes from the AR tracking; the phone's motion sensor value is shown under it
   so you can compare them (they should agree within a few degrees).
4. Put the ring on the tumbler's **left base edge** (where it meets the table), hold still, tap **Mark
   point**. Move the ring to the **right base edge**, hold still, tap **Mark point**. That is one reading.
   Keep tilt and distance inside the bands for both taps.
5. Do 5 readings of the tumbler, moving the phone a little between them (you can walk around it, and use
   different tilts and distances inside the bands). **Undo** takes back the last reading or a first point.
   Tap **Finish** when done, and the readings stay on the screen. Then do the same for the box (reload the
   page to clear it).
6. Write down all five numbers with the tilt and distance the page shows under each (they are recorded for
   both taps), the mean and spread, "Over all taps", and the line "Worst reading is ...".

| | Pass | Fail |
| --- | --- | --- |
| Tumbler | every reading within about 5 mm of the ruler ("inside 5 mm") | readings off by about 1 cm or more, or a spread of about 1 cm or more |
| In between | 5 to 10 mm: write it down and tell me, I will say if it is enough | |

The design says: within about 5 mm on the tumbler is AR solid; around 1 cm or shaky is a fail. Because
the page records tilt and distance with every reading, a bad reading can be traced to, say, the 30 cm end
of the band or the 45 degree end.

**If Mark point never turns on:** read the two figures. If tilt is the problem, tilt the phone up or down
until it says OK. If distance is the problem, move closer or further. If the ring never turns green at all and
the status says "Looking for the surface", use the cloth or the wooden table (see test 2).

The page also says `raw-camera-access granted: true` or `false` after Start AR. It is not part of the
pass or fail of test 3, but S17 needs it, so write it down. If it says `false`, tell me: the AR capture
needs the camera pictures, so that would be a failure of the live part.

**If Start AR does not work here but test 1 passed**, copy the red error line and send it to me.

## Test 4: the tilt band is easy to hold

1. Phone Chrome (still on the check page): section 4. Tap **Start the tilt sensor**, allow motion if it asks.
2. Hold the phone upright like taking a photo. The number is the camera's angle above the counter (0 means
   level, 90 means straight down). The green band is 30 to 45.
3. Put the box on the table and hold the phone over it. Get into the green band and **hold for 3 seconds**.
   Do it 3 times.
4. Give the phone to someone who has never seen it (a first-time person) and time how long it takes them
   to get into the band, with no help beyond "keep the dot in the green".

| | Pass | Fail |
| --- | --- | --- |
| You | in the band and held for 3 s within 10 s, 3 of 3 | cannot hold it, or the number jumps around |
| First-time person | in the band within 30 s without help | gives up, or needs you to show them |
| Sensor | the angle moves smoothly and matches how tilted the phone is | frozen, or always 0 or always 90 |

(If the number is frozen: Chrome, Site settings, Motion sensors, allow, then reload.)

## Optional: a phone without ARCore

If you have an older phone that does not support ARCore, open the check page there. Pass: nothing asks to
install anything, and the page just says `immersive-ar supported: false`. If you have no such phone, skip it;
S17 will show nothing and never prompt on such a phone.

## What counts as P7 passed

All four tests pass (test 3 either passes or you and I agree that a 5 to 10 mm result is enough).

**AR is never dropped.** If test 1 or test 3 fails, the S17 session still builds and tests the geometry core
(rim ellipse, move-back sizing, shape model, the angle guide maths) on synthetic ellipses, which needs no
phone. It writes down the failure and the phone model in `PROJECT_CONTEXT.md`, and then **stops and asks you
what to do with the live part** (the WebXR capture on the phone): try another phone, change the approach,
or leave it for later. It does not build the live part on its own, and nothing is stubbed. A fail in test 2
only on a glossy surface is a design note ("needs a cloth"). A fail in test 4 means the angle guide needs
changing (for example a wider band), which S17 handles.

## What to send back

- Phone model, Android version, Chrome version.
- Test 1: Play Store result, and the `immersive-ar supported` line.
- Test 2: find time, drift in mm, move-back result, and the surface used.
- Test 3: ruler value, the five readings with the tilt and distance shown under each, mean and spread, "Over all taps", the "Worst reading" line, `raw-camera-access granted`.
- Test 4: your time, the first-time person's time, anything awkward.
- Then I record it in `PROJECT_CONTEXT.md` and `TASK.md` (P7) and you open the S17 session (Opus, high).

When you are finished, stop the server (Ctrl+C) and, in `chrome://inspect`, you can untick port forwarding.
