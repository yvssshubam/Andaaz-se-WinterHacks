# The palm Lambda: MediaPipe Hand Landmarker, OpenCV and ffmpeg (S14). Built by `sam build` with the
# repository as the context; .dockerignore lets in only the files copied below, so no photo, video or
# key on this laptop can reach the image.
FROM public.ecr.aws/lambda/python:3.12

COPY backend/functions/palm/requirements.txt /tmp/palm-requirements.txt
RUN pip install --no-cache-dir --no-deps -r /tmp/palm-requirements.txt && rm /tmp/palm-requirements.txt

# The hand model, pinned by its SHA-256 as tests/eval/p6_photos.py pins it. Another file stops the build.
ARG HAND_MODEL_URL=https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task
ARG HAND_MODEL_SHA256=fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1
RUN python -c "import hashlib, sys, urllib.request; \
data = urllib.request.urlopen(sys.argv[1], timeout=60).read(); \
found = hashlib.sha256(data).hexdigest(); \
sys.exit(f'hand model is another version: {found}') if found != sys.argv[2] else None; \
open('/opt/hand_landmarker.task', 'wb').write(data)" "${HAND_MODEL_URL}" "${HAND_MODEL_SHA256}"

# The same static ffmpeg as the FfmpegLayer (docs/deploy-runbook.md, step 2). A container takes no layers
COPY layers/ffmpeg/bin/ffmpeg /opt/bin/ffmpeg
RUN chmod 755 /opt/bin/ffmpeg

COPY backend/andaaz ${LAMBDA_TASK_ROOT}/andaaz
COPY backend/schemas ${LAMBDA_TASK_ROOT}/schemas
COPY backend/prompts ${LAMBDA_TASK_ROOT}/prompts
COPY backend/functions/palm/app.py backend/functions/palm/measure.py ${LAMBDA_TASK_ROOT}/

ENV HAND_MODEL=/opt/hand_landmarker.task FFMPEG=/opt/bin/ffmpeg
CMD ["app.handler"]
