"""Fill layers/strands/python with Strands Agents for the agent Lambda, and check what is in it.

    python scripts/fetch_strands_layer.py           fetch, then check
    python scripts/fetch_strands_layer.py --check   only check what is there (before a deploy)

Lambda runs Linux, and this is usually run on Windows. A plain "pip install" would bring Windows
wheels, and the layer would fail only on the first real run. So every package is pinned in
layers/strands/requirements.txt, fetched as a Linux wheel for the architecture in template.yaml, and
then checked: any Windows-only file, wrong architecture or missing package fails the build.

boto3 is left out: the Lambda runtime has it. Downloads from PyPI only. No AWS command, no cost.
"""

import re
import shutil
import subprocess
import sys
from email import message_from_string
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parent.parent
LAYER = ROOT / "layers" / "strands"
TARGET = LAYER / "python"
REQUIREMENTS = LAYER / "requirements.txt"
PYTHON = "3.12"
# What pip calls each Lambda architecture, and the machine number in the header of a Linux library
ARCHITECTURES = {"x86_64": ("x86_64", 62), "arm64": ("aarch64", 183)}
GLIBC = ("2_28", "2_17", "2_34")  # Amazon Linux 2023 has 2.34
WINDOWS_FILES = {".pyd", ".dll", ".exe", ".lib"}
IN_THE_RUNTIME = {"boto3", "botocore"}
MOST_MEGABYTES = 200  # Lambda allows 250 unzipped, our code included
LINUX = {"sys_platform": "linux", "platform_system": "Linux", "os_name": "posix",
         "python_version": PYTHON, "python_full_version": f"{PYTHON}.0",
         "platform_python_implementation": "CPython", "implementation_name": "cpython", "extra": ""}


def lambda_architecture(template: str) -> str:
    """From Globals: every function of this project has the same one."""
    found = set(re.findall(r"Architectures:\s*\[(\w+)\]", template))
    if len(found) != 1 or not found <= set(ARCHITECTURES):
        raise ValueError(f"expected one Lambda architecture in template.yaml, found {sorted(found)}")
    return found.pop()


def problems(folder: Path, architecture: str) -> list[str]:
    """Everything that would break on Lambda. Empty when the layer is good."""
    pip_name, machine = ARCHITECTURES[architecture]
    found = []
    size = 0
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        size += path.stat().st_size
        name = path.relative_to(folder).as_posix()
        if path.suffix.lower() in WINDOWS_FILES:
            found.append(f"Windows file: {name}")
        elif path.suffix == ".so" or ".so." in path.name:
            with path.open("rb") as library:
                header = library.read(20)
            if header[:4] != b"\x7fELF" or int.from_bytes(header[18:20], "little") != machine:
                found.append(f"not a Linux {architecture} library: {name}")
    packages = {}
    for info in sorted(folder.glob("*.dist-info")):
        about = message_from_string((info / "METADATA").read_text(encoding="utf-8"))
        packages[canonicalize_name(about["Name"])] = about.get_all("Requires-Dist") or []
        wheel = message_from_string((info / "WHEEL").read_text(encoding="utf-8"))
        tags = wheel.get_all("Tag") or []
        if not any(tag.endswith("-any") or ("linux" in tag and tag.endswith(f"_{pip_name}")) for tag in tags):
            found.append(f"wheel is not for Linux {architecture}: {info.name} ({', '.join(tags)})")
    if "strands-agents" not in packages:
        found.append("strands-agents is missing: run scripts/fetch_strands_layer.py")
    for name, needs in packages.items():
        for text in needs:
            need = Requirement(text)
            needed = canonicalize_name(need.name)
            if (need.marker is None or need.marker.evaluate(LINUX)) and \
                    needed not in packages and needed not in IN_THE_RUNTIME:
                found.append(f"{name} needs {needed}, which is not in the layer")
    if size > MOST_MEGABYTES * 1_000_000:
        found.append(f"{size // 1_000_000} MB is too big for a layer")
    return found


def fetch(architecture: str) -> None:
    pip_name, _ = ARCHITECTURES[architecture]
    if TARGET.exists():
        shutil.rmtree(TARGET)
    platforms = [part for glibc in GLIBC for part in ("--platform", f"manylinux_{glibc}_{pip_name}")]
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--no-deps",
         "--only-binary=:all:", "--no-compile", "--target", str(TARGET), *platforms,
         "--platform", f"manylinux2014_{pip_name}", "--implementation", "cp", "--python-version", PYTHON,
         "-r", str(REQUIREMENTS)], check=True)
    # Command-line launchers. On Windows pip makes them as .exe files, and Lambda uses none of them
    shutil.rmtree(TARGET / "bin", ignore_errors=True)


def main(arguments: list[str]) -> int:
    architecture = lambda_architecture((ROOT / "template.yaml").read_text(encoding="utf-8"))
    if "--check" not in arguments:
        fetch(architecture)
    found = problems(TARGET, architecture)
    for problem in found:
        print(f"PROBLEM: {problem}")
    if not found:
        packages = len(list(TARGET.glob("*.dist-info")))
        size = sum(path.stat().st_size for path in TARGET.rglob("*") if path.is_file())
        print(f"good: {packages} packages for Linux {architecture}, {size // 1_000_000} MB")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
