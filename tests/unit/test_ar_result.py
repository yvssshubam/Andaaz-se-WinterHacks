"""The AR capture's result (web/setup/ar/result.js), taken by the backend's own size rules.
Made by the real browser code, run in node: no phone and no AWS."""

import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest
from andaaz.card import card_amount
from andaaz.contracts import SizeState, UtensilSize
from andaaz.sizes import UtensilLink, size_text
from test_card import worked_out

ROOT = Path(__file__).parent.parent.parent
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")

SHAPE = {"low": 0.23, "high": 0.28, "depthLow": 0.36, "depthHigh": 0.44, "wall": "straight", "foot": False}
GOOD_MOVE = {"halfWidthCm": 5, "travelCm": 12, "scatter": 0.004}
# As sure as the code can ever be: no scatter, and only the smallest shape error, 5 percent each way
BEST_SHAPE = {**SHAPE, "low": 0.256 * 0.95, "high": 0.256 * 1.05}
BEST_MOVE = {"halfWidthCm": 5, "travelCm": 12, "scatter": 0}


def ar_result(size, shape, kind="katori"):
    module = (ROOT / "web" / "setup" / "ar" / "result.js").as_uri()
    script = (f"import {{ captureResult }} from {json.dumps(module)};"
              f"console.log(JSON.stringify(captureResult({json.dumps(kind)}, {json.dumps(size)}, {json.dumps(shape)})))")
    run = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(run.stdout)


def as_size(result):
    """Only the fields UtensilSize has. The rest (width, depth, wall) is for S12a to store."""
    number = {key: Fraction(str(result[key])) for key in ("low", "high", "shape", "shape_error") if key in result}
    return UtensilSize(SizeState(result["state"]), measure=result.get("measure"), source=result.get("source"), **number)


def test_a_measured_katori_is_an_approximate_size_the_backend_takes():
    size = as_size(ar_result(GOOD_MOVE, SHAPE))
    assert size.state is SizeState.APPROXIMATE
    assert size.low < size.high
    assert UtensilLink("katori", size, confirmed=True)
    assert size_text(size).startswith("about ") and " to " in size_text(size)


@pytest.mark.parametrize("size", [{"problem": "moved_too_little"}, {"halfWidthCm": 5, "travelCm": 12, "scatter": 0.2}])
def test_a_width_that_is_not_sure_is_stored_as_shape_only(size):
    stored = as_size(ar_result(size, SHAPE))
    assert stored.state is SizeState.SHAPE_KNOWN_WIDTH_UNKNOWN
    assert stored.low is stored.high is None
    assert size_text(stored) == "size unknown"


def test_a_capture_with_no_shape_is_unknown():
    assert as_size(ar_result(GOOD_MOVE, {"problem": "wall_hidden"})) == UtensilSize()


def test_even_the_best_ar_size_alone_is_too_wide_for_grams_on_the_card():
    """Not a wish, a consequence (open issue 15): grams need high over low of at most 1.22, and AR's
    own errors are wider than that even for water. The card keeps her words and the weighing hint."""
    result = ar_result(BEST_MOVE, BEST_SHAPE)
    assert result["high"] / result["low"] > 1.1 / 0.9
    link = UtensilLink("katori", as_size(result), confirmed=True)
    shown = card_amount(*worked_out("दो कटोरी पानी डालो", link, said=None))
    assert shown.grams is None
    assert "दो" in shown.words
