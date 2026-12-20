"""The Strands layer holds Linux files for the architecture of the Lambdas, and nothing from Windows."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_strands_layer as layer

ARCHITECTURE = layer.lambda_architecture((ROOT / "template.yaml").read_text(encoding="utf-8"))


def library(machine):
    return b"\x7fELF" + bytes(14) + machine.to_bytes(2, "little") + bytes(40)


def package(folder, name, tag, needs=(), files=()):
    info = folder / f"{name}-1.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(
        f"Name: {name}\nVersion: 1.0\n" + "".join(f"Requires-Dist: {need}\n" for need in needs), encoding="utf-8")
    (info / "WHEEL").write_text(f"Wheel-Version: 1.0\nTag: {tag}\n", encoding="utf-8")
    for file, content in files:
        path = folder / name / file
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(content)


def good(folder):
    package(folder, "strands-agents", "py3-none-any", ["boto3>=1.26", "fastlib", 'pywin32; sys_platform == "win32"'])
    package(folder, "fastlib", "cp312-cp312-manylinux_2_17_x86_64",
            files=[("_fast.cpython-312-x86_64-linux-gnu.so", library(62))])


def test_a_good_layer_passes(tmp_path):
    good(tmp_path)
    assert layer.problems(tmp_path, "x86_64") == []


@pytest.mark.parametrize("name, tag, files, problem", [
    ("pywin32", "cp312-cp312-win_amd64", [], "wheel is not for Linux"),
    ("other", "cp312-cp312-win_amd64", [("_x.cp312-win_amd64.pyd", b"MZ")], "Windows file"),
    ("other", "py3-none-any", [("helper.DLL", b"MZ")], "Windows file"),
    ("other", "cp312-cp312-macosx_11_0_arm64", [], "wheel is not for Linux"),
    ("other", "cp312-cp312-manylinux_2_17_aarch64", [], "wheel is not for Linux"),
    ("other", "py3-none-any", [("_x.so", library(183))], "not a Linux x86_64 library"),
    ("other", "py3-none-any", [("_x.so", b"MZ windows inside")], "not a Linux x86_64 library"),
])
def test_anything_lambda_cannot_run_is_found(tmp_path, name, tag, files, problem):
    good(tmp_path)
    package(tmp_path, name, tag, files=files)
    assert any(problem in found for found in layer.problems(tmp_path, "x86_64"))


def test_the_other_architecture_is_not_good_enough(tmp_path):
    good(tmp_path)
    assert layer.problems(tmp_path, "arm64")


def test_a_missing_package_is_found(tmp_path):
    package(tmp_path, "strands-agents", "py3-none-any", ["pydantic>=2"])
    assert layer.problems(tmp_path, "x86_64") == ["strands-agents needs pydantic, which is not in the layer"]
    assert "strands-agents is missing" in layer.problems(tmp_path / "empty", "x86_64")[0]


def test_the_architecture_is_read_from_the_template():
    assert ARCHITECTURE == "x86_64"
    with pytest.raises(ValueError):
        layer.lambda_architecture("Architectures: [x86_64]\nArchitectures: [arm64]")


def test_the_pinned_list_has_no_windows_package():
    rows = [row for row in layer.REQUIREMENTS.read_text(encoding="utf-8").splitlines() if not row.startswith("#")]
    assert all("==" in row for row in rows) and any(row.startswith("strands-agents==") for row in rows)
    assert not any("win" in row for row in rows)


@pytest.mark.skipif(not layer.TARGET.exists(), reason="run scripts/fetch_strands_layer.py first")
def test_the_real_layer_is_good():
    assert layer.problems(layer.TARGET, ARCHITECTURE) == []
