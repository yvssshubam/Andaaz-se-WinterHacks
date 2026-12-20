"""Check every file in web/ against the banned list of docs/design/ui-spec.md section 3.

    python scripts/check_ui.py        exit 0 when clean, 1 with one line per finding

Local only: it reads files and nothing else. tests/unit/test_ui.py runs it, so the Stop hook enforces it.
Fails on: backdrop-filter or a blur, a gradient, a shadow or glow, an emoji, an em dash, a colour
written anywhere but web/styles/tokens.css, and a token that is not in ALLOWED_TOKENS or is more
than 75% saturated (HSL).
"""

import colorsys
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
TEXT_SUFFIXES = {".css", ".js", ".mjs", ".html", ".json", ".svg"}
MAX_SATURATION = 0.75

# The only colours of the site: name -> (light, dark). Listed, never guessed (ui-spec.md section 1).
ALLOWED_TOKENS = {
    "--bg": ("#f4f2ee", "#141312"),
    "--card": ("#ffffff", "#1e1c1a"),
    "--ink": ("#1f1d1a", "#f1ede6"),
    "--muted": ("#6b665e", "#a59f95"),
    "--line": ("#e4dfd6", "#34312d"),
    "--accent": ("#ae501b", "#e4935f"),
    "--accent-soft": ("#fbeee4", "#3a2618"),
    "--on-accent": ("#ffffff", "#1f1d1a"),
    "--good": ("#2f7a3b", "#7cc487"),
    "--good-soft": ("#e6f2e6", "#1d2e20"),
    "--approx": ("#3d6466", "#8fb8b8"),
    "--warn": ("#a3361f", "#e9967f"),
    "--video": ("#22201d", "#0b0a09"),
    "--video-ink": ("#ece6dc", "#ece6dc"),
    "--video-muted": ("#b9b1a5", "#b9b1a5"),
}

EM_DASH = "\u2014"
# Pictographs, dingbats, symbols and the emoji variation selector. Devanagari and the multiplication
# sign are outside every range.
EMOJI = re.compile(
    "[\U0001f000-\U0001faff\U0001fc00-\U0001ffff\u2190-\u21ff\u2300-\u23ff\u2460-\u24ff"
    "\u25a0-\u27bf\u2900-\u297f\u2b00-\u2bff\u3030\u303d\u3297\u3299\ufe0f\u200d]"
)
HEX = re.compile(r"(?<![\w&#-])#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![\w-])")
FUNCTION_COLOUR = re.compile(r"\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(", re.IGNORECASE)
NAMED_COLOUR = re.compile(
    r"(?:color|background(?:-color)?|fill|stroke|border(?:-[a-z]+)*|outline(?:-color)?)\s*:\s*[^;{}\"']*?"
    r"\b(white|black|red|green|blue|yellow|orange|purple|pink|cyan|magenta|lime|gold|navy|teal|violet|indigo|gray|grey|silver|brown)\b",
    re.IGNORECASE,
)
BANNED = [
    (re.compile(r"backdrop-filter", re.IGNORECASE), "backdrop-filter (glassmorphism)"),
    (re.compile(r"\bblur\s*\(", re.IGNORECASE), "a blur filter"),
    (re.compile(r"gradient\s*\(", re.IGNORECASE), "a gradient"),
    (re.compile(r"(?:box|text)-shadow\s*:\s*(?!none\b)", re.IGNORECASE), "a shadow or glow"),
    (re.compile(r"drop-shadow\s*\(", re.IGNORECASE), "a shadow or glow"),
]
TOKEN_LINE = re.compile(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{3,8})\s*;")


def saturation(hex_colour: str) -> float:
    value = hex_colour.lstrip("#")
    if len(value) in (3, 4):
        value = "".join(ch * 2 for ch in value[:3])
    red, green, blue = (int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))
    _, _, sat = colorsys.rgb_to_hls(red, green, blue)
    return sat


def check_tokens(text: str) -> list[str]:
    found = []
    dark_at = text.find("prefers-color-scheme: dark")
    seen = {"light": {}, "dark": {}}
    for match in TOKEN_LINE.finditer(text):
        theme = "dark" if dark_at != -1 and match.start() > dark_at else "light"
        seen[theme][match.group(1)] = match.group(2).lower()
    for theme, index in (("light", 0), ("dark", 1)):
        for name, value in seen[theme].items():
            if name not in ALLOWED_TOKENS:
                found.append(f"tokens.css: {name} is not an allowed token")
            elif ALLOWED_TOKENS[name][index] != value:
                found.append(f"tokens.css: {name} ({theme}) is {value}, the list says {ALLOWED_TOKENS[name][index]}")
            if saturation(value) > MAX_SATURATION:
                found.append(f"tokens.css: {name} ({theme}) {value} is {saturation(value):.0%} saturated")
        for name in ALLOWED_TOKENS:
            if name not in seen[theme]:
                found.append(f"tokens.css: {name} has no {theme} value")
    return found


def check_file(path: Path, web: Path = WEB) -> list[str]:
    text = path.read_text(encoding="utf-8")
    name = "web/" + path.relative_to(web).as_posix()
    tokens = web / "styles" / "tokens.css"
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        where = f"{name}:{number}"
        if EM_DASH in line:
            found.append(f"{where}: an em dash")
        if EMOJI.search(line):
            found.append(f"{where}: an emoji or pictograph {EMOJI.search(line).group()!r}")
        for pattern, what in BANNED:
            if pattern.search(line):
                found.append(f"{where}: {what}")
        if path == tokens or path.suffix == ".json":
            continue
        for match in HEX.finditer(line):
            if path.suffix in {".css", ".html"} and re.match(r"\s*[{,.:\[>~+]", line[match.end():]):
                continue  # an id selector such as #app {
            found.append(f"{where}: colour {match.group()} written outside tokens.css")
        if FUNCTION_COLOUR.search(line):
            found.append(f"{where}: colour function outside tokens.css")
        if NAMED_COLOUR.search(line):
            found.append(f"{where}: named colour {NAMED_COLOUR.search(line).group(1)!r}")
    return found


def findings(web: Path = WEB) -> list[str]:
    found = []
    tokens = web / "styles" / "tokens.css"
    if not tokens.exists():
        found.append("web/styles/tokens.css is missing")
    else:
        found += check_tokens(tokens.read_text(encoding="utf-8"))
    for path in sorted(web.rglob("*")):
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            found += check_file(path, web)
    return found


def main() -> int:
    found = findings()
    for line in found:
        print(line)
    print(f"check_ui: {len(found)} finding(s)" if found else "check_ui: clean")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
