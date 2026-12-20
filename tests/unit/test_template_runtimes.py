"""Static check on template.yaml: an image function (the palm container) cannot carry Runtime,
Handler or Layers, and SAM copies Globals into every function before it resolves
!Ref AWS::NoValue. So Runtime lives on each zip function, never in Globals.
(Seen on 2026-12-20: the change set failed with "Runtime, Handler, Layers cannot be present
when PackageType is of type Image".)"""

import re
from pathlib import Path

TEMPLATE = (Path(__file__).resolve().parents[2] / "template.yaml").read_text(encoding="utf-8")


def function_blocks() -> dict[str, str]:
    """Each AWS::Serverless::Function resource's text, by its logical id."""
    starts = list(re.finditer(r"^  (\w+):\n    Type: (\S+)", TEMPLATE, re.MULTILINE))
    blocks = {}
    for index, match in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(TEMPLATE)
        if match.group(2) == "AWS::Serverless::Function":
            blocks[match.group(1)] = TEMPLATE[match.start():end]
    return blocks


def test_globals_set_no_runtime_handler_or_layers():
    globals_block = TEMPLATE.split("\nGlobals:", 1)[1].split("\nResources:", 1)[0]
    for key in ("Runtime:", "Handler:", "Layers:"):
        assert key not in globals_block


def test_image_functions_carry_no_runtime_handler_or_layers():
    images = {name: text for name, text in function_blocks().items() if "PackageType: Image" in text}
    assert "PalmFunction" in images
    for name, text in images.items():
        for key in ("Runtime:", "Handler:", "Layers:"):
            assert f"\n      {key}" not in text, f"{name} has {key}"


def test_every_zip_function_sets_its_own_runtime():
    zips = {name: text for name, text in function_blocks().items() if "PackageType: Image" not in text}
    assert len(zips) >= 14
    for name, text in zips.items():
        assert "\n      Runtime: python3.12" in text, f"{name} has no Runtime"
