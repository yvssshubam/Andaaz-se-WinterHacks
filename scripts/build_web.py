"""Build the static site into dist/web (no network, no AWS: it only copies and edits files).

    python scripts/build_web.py --api-url https://xxxx.lambda-url.ap-southeast-2.on.aws

The API address is the ApiUrl output of the stack. Upload dist/web to the site bucket yourself.

The kitchen-set gate has one development-only way past it. It is compiled in only when the
environment variable VITE_DEV_SKIP_KITCHEN=1 is set while building. In a normal build the code
is cut out of the files (web/dev/ is not copied, and the marked blocks are removed), so nothing
on the deployed site, and no address parameter, can switch it on.
"""

import argparse
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEV_BLOCK = re.compile(r"[ \t]*// DEV-ONLY-BEGIN.*?// DEV-ONLY-END[ \t]*\r?\n", re.DOTALL)
TEXT_SUFFIXES = {".js", ".html", ".css"}
# Shown on every screen of a development build (it sits outside #app, so no screen can remove it).
DEV_BANNER = (
    '<div id="dev-banner" style="position:fixed;top:0;left:0;right:0;z-index:2147483647;'
    'background:#c00;color:#fff;font:bold 14px/1.6 sans-serif;text-align:center;pointer-events:none">'
    "DEV BUILD: the kitchen-set skip is on. Not for cooks.</div>"
    '<div style="height:28px"></div>'
)


def strip_dev_blocks(text: str) -> str:
    return DEV_BLOCK.sub("", text)


def with_dev_banner(html: str) -> str:
    return re.sub(r"(<body[^>]*>)", lambda found: found.group(1) + "\n" + DEV_BANNER, html, count=1)


def config_text(api_url: str, dev_skip_kitchen: bool) -> str:
    flag = "true" if dev_skip_kitchen else "false"
    return (
        "// Written by scripts/build_web.py.\n"
        f"export const API_URL = {api_url!r};\n".replace("'", '"')
        + f"export const DEV_SKIP_KITCHEN = {flag};\n"
    )


def build(source: Path, target: Path, api_url: str, dev_skip_kitchen: bool) -> None:
    if target.exists():
        shutil.rmtree(target)
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if path.is_dir() or (not dev_skip_kitchen and relative.parts[0] == "dev"):
            continue
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if relative.as_posix() == "config.js":
            destination.write_text(config_text(api_url, dev_skip_kitchen), encoding="utf-8")
        elif dev_skip_kitchen and relative.as_posix() == "index.html":
            destination.write_text(with_dev_banner(path.read_text(encoding="utf-8")), encoding="utf-8")
        elif path.suffix in TEXT_SUFFIXES and not dev_skip_kitchen:
            destination.write_text(strip_dev_blocks(path.read_text(encoding="utf-8")), encoding="utf-8")
        else:
            shutil.copyfile(path, destination)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api-url", required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "web")
    args = parser.parse_args()
    dev = os.environ.get("VITE_DEV_SKIP_KITCHEN") == "1"
    build(ROOT / "web", args.out, args.api_url.rstrip("/"), dev)
    print(f"built {args.out}" + ("  (DEVELOPMENT BUILD: the kitchen-set skip is on, do not deploy)" if dev else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
