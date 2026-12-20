#!/bin/sh
# Placeholder clips and frames for web/fixtures (SUI). Colour bars or a test pattern with a label drawn on
# them: no stock images, nothing downloaded. Runs the repository's static ffmpeg in a local container:
#   MSYS_NO_PATHCONV=1 docker run --rm --entrypoint /bin/sh \
#     -v "C:/andaaz-se/layers/ffmpeg/bin:/ff:ro" -v "C:/Windows/Fonts:/fonts:ro" \
#     -v "C:/andaaz-se/tests/fixtures/ui:/script:ro" -v "C:/andaaz-se/web/fixtures:/out" \
#     public.ecr.aws/lambda/python:3.12 /script/make_media.sh
# The font only draws the labels into the pixels; it is not copied into the site.
set -e
FF=/ff/ffmpeg
OUT=/out
mkdir -p "$OUT/clips/demo" "$OUT/utensils/demo"
TMP=$(mktemp -d)
STYLE="FontName=Arial,FontSize=15,Alignment=10,BorderStyle=3,Outline=6,Shadow=0,OutlineColour=&H00201D22,PrimaryColour=&H00DCE6EC"

label() { # $1 file, $2 seconds, $3 text
  printf '1\n00:00:00,000 --> 00:00:%02d,000\n%s\n' "$2" "$3" > "$1"
}

loop() { # $1 name, $2 text, $3 pattern
  label "$TMP/$1.srt" 9 "$2"
  $FF -v error -y -f lavfi -i "$3=size=320x180:rate=15:duration=6" \
    -vf "subtitles=$TMP/$1.srt:fontsdir=/fonts:force_style='$STYLE'" \
    -an -c:v libvpx -b:v 160k -deadline good "$OUT/clips/demo/$1.webm"
}

with_sound() { # $1 name, $2 text, $3 seconds
  label "$TMP/$1.srt" 20 "$2"
  $FF -v error -y -f lavfi -i "testsrc2=size=320x180:rate=15:duration=$3" \
    -f lavfi -i "sine=frequency=330:sample_rate=48000:duration=$3" \
    -vf "subtitles=$TMP/$1.srt:fontsdir=/fonts:force_style='$STYLE'" -af "volume=0.08" \
    -c:v libvpx -b:v 160k -deadline good -c:a libvorbis -q:a 2 "$OUT/clips/demo/$1.webm"
}

frame() { # $1 path, $2 text, $3 pattern
  label "$TMP/frame.srt" 9 "$2"
  $FF -v error -y -f lavfi -i "$3=size=320x180:rate=1:duration=1" \
    -vf "subtitles=$TMP/frame.srt:fontsdir=/fonts:force_style='$STYLE'" -frames:v 1 -q:v 5 "$OUT/$1"
}

loop loop-1 "Placeholder loop. Phase 1, cooker" smptebars
loop loop-2 "Placeholder loop. Phase 2, tadka" testsrc2
loop loop-3 "Placeholder loop. Phase 3, finish" smptehdbars

with_sound watch-whistle "Placeholder: her clip with sound. Third whistle" 8
with_sound watch-jeera "Placeholder: her clip with sound. Jeera crackling" 8
with_sound watch-garlic "Placeholder: her clip with sound. Garlic golden" 8
with_sound watch-kaju "Placeholder: her clip with sound. Kaju light brown" 8
with_sound salt "Placeholder: her clip. One small spoon of salt" 4
with_sound hing "Placeholder: her clip. One pinch of hing" 4

frame clips/demo/whistle-done.jpg "Placeholder frame. Cooker, third whistle" smptebars
frame clips/demo/jeera-start.jpg "Placeholder frame. Jeera, start" testsrc2
frame clips/demo/jeera-visit.jpg "Placeholder frame. Jeera, not yet" testsrc2
frame clips/demo/jeera-done.jpg "Placeholder frame. Jeera, done" smptebars
frame clips/demo/garlic-start.jpg "Placeholder frame. Garlic, start" testsrc2
frame clips/demo/garlic-done.jpg "Placeholder frame. Garlic, done" smptebars
frame clips/demo/kaju-done.jpg "Placeholder photo. Kaju, added later" smptehdbars
frame utensils/demo/badi-katori.jpg "Placeholder. Her badi katori" testsrc2
frame utensils/demo/chhota-chammach.jpg "Placeholder. Her chhota chammach" testsrc2
rm -rf "$TMP"
echo "made: $(ls "$OUT/clips/demo" "$OUT/utensils/demo" | wc -l) files"
