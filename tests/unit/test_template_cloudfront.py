"""Static checks on template.yaml: CloudFront with origin access control, both buckets private."""

import re
from pathlib import Path

TEMPLATE = (Path(__file__).resolve().parents[2] / "template.yaml").read_text(encoding="utf-8")


def _block(name: str) -> str:
    """Text of one top-level resource: from its name line to the next resource."""
    match = re.search(rf"^  {name}:\n(.*?)(?=^  \w+:\n|^Outputs:)", TEMPLATE, re.DOTALL | re.MULTILINE)
    assert match, f"resource {name} not found"
    return match.group(1)


def test_both_buckets_block_all_public_access():
    for bucket in ("MediaBucket", "SiteBucket"):
        block = _block(bucket)
        for setting in ("BlockPublicAcls", "BlockPublicPolicy", "IgnorePublicAcls", "RestrictPublicBuckets"):
            assert f"{setting}: true" in block, f"{bucket} {setting}"


def test_distribution_uses_origin_access_control_on_both_buckets():
    block = _block("Distribution")
    assert block.count("OriginAccessControlId: !GetAtt OriginAccessControl.Id") == 2
    assert "SiteBucket.RegionalDomainName" in block
    assert "MediaBucket.RegionalDomainName" in block


def test_only_kept_media_prefixes_are_served():
    block = _block("Distribution")
    for prefix in ("clips/*", "out/*", "utensils/*"):
        assert f'PathPattern: "{prefix}"' in block
    for private in ("raw", "audio", "stages", "frames"):
        assert f'PathPattern: "{private}/' not in block


def test_bucket_policies_allow_only_this_distribution():
    for policy in ("SiteBucketPolicy", "MediaBucketPolicy"):
        block = _block(policy)
        assert "Principal: {Service: cloudfront.amazonaws.com}" in block
        assert "AWS:SourceArn" in block and "distribution/${Distribution}" in block
        assert "Principal: \"*\"" not in block and "Principal: '*'" not in block
    media = _block("MediaBucketPolicy")
    for private in ("raw", "audio", "stages", "frames"):
        assert f"/{private}/" not in media


def test_no_lambda_url_site_fallback_left():
    assert "SiteFunction" not in TEMPLATE
    assert "functions/site" not in TEMPLATE
