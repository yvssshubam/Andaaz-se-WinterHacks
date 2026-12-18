"""Fetch a static Linux x86_64 ffmpeg into layers/ffmpeg/bin/ffmpeg for the audio Lambda layer.

Source: the imageio-ffmpeg wheel from PyPI (pip checks the download's hash against PyPI's
index). Nothing is installed: the wheel is unpacked into a temp folder and one file copied.
Run once, before the first `sam build`. Not an AWS command and costs nothing.
"""

import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "layers" / "ffmpeg" / "bin" / "ffmpeg"


def main() -> int:
    if TARGET.exists():
        print(f"already there: {TARGET} ({TARGET.stat().st_size // 1_000_000} MB)")
        return 0
    with tempfile.TemporaryDirectory() as download:
        subprocess.run(
            [sys.executable, "-m", "pip", "download", "imageio-ffmpeg", "--no-deps",
             "--only-binary=:all:", "--platform", "manylinux2014_x86_64",
             "--python-version", "3.12", "--implementation", "py", "--abi", "none",
             "-d", download, "-q"],
            check=True,
        )
        wheels = list(Path(download).glob("imageio_ffmpeg-*manylinux*.whl"))
        if len(wheels) != 1:
            print(f"expected one Linux wheel, found {len(wheels)}")
            return 1
        with zipfile.ZipFile(wheels[0]) as wheel:
            names = [n for n in wheel.namelist() if "/binaries/ffmpeg-linux-x86_64" in n]
            if len(names) != 1:
                print(f"expected one ffmpeg binary in the wheel, found {names}")
                return 1
            TARGET.parent.mkdir(parents=True, exist_ok=True)
            TARGET.write_bytes(wheel.read(names[0]))
        print(f"wrote {TARGET} ({TARGET.stat().st_size // 1_000_000} MB) from {wheels[0].name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
