"""Saved stage outputs in S3 (stages/{recipe}/part-{nn}.<stage>.json)."""

import json

from andaaz.contracts import Segment, from_plain, to_plain


def read_json(s3, bucket: str, key: str):
    return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())


def write_json(s3, bucket: str, key: str, data) -> None:
    s3.put_object(
        Bucket=bucket, Key=key, ContentType="application/json",
        Body=json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"),
    )


def segments_to_saved(part_number: int, segments, word_count: int) -> dict:
    """The "segments" stage. "outline" is for people reading the file; code reads "segments"."""
    return {
        "part_number": part_number,
        "word_count": word_count,
        "segments": [to_plain(segment) for segment in segments],
        "outline": [
            {"segment_id": s.segment_id, "start": s.start, "end": s.end, "text": s.text}
            for s in segments
        ],
    }


def segments_from_saved(saved: dict) -> list[Segment]:
    return [from_plain(Segment, item) for item in saved["segments"]]
