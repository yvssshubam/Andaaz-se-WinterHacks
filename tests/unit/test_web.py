"""The browser side (web/): its node tests, the build, and checks that need no browser."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_web

WEB = ROOT / "web"
# web/vendor is third-party (OpenCV.js): its encoded binary holds look-alikes of anything
WEB_FILES = [p for p in WEB.rglob("*") if p.suffix in {".js", ".html", ".css"} and "vendor" not in p.relative_to(WEB).parts]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_browser_code_tests_pass():
    run = subprocess.run(
        ["node", "--test", *[str(p) for p in sorted((ROOT / "tests" / "web").glob("*.test.mjs"))]],
        capture_output=True, text=True, cwd=ROOT, timeout=120, check=False,
    )
    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-1000:]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize("path", [p for p in WEB_FILES if p.suffix == ".js"], ids=lambda p: p.name)
def test_every_script_parses(path):
    assert subprocess.run(["node", "--check", str(path)], capture_output=True, check=False).returncode == 0


def test_no_em_dash_anywhere_in_the_site():
    for path in WEB_FILES:
        assert "\u2014" not in path.read_text(encoding="utf-8"), path.name


def test_no_hindi_text_has_a_double_space_or_an_end_space():
    literal = re.compile(r'"([^"\n]*)"|`([^`\n]*)`')
    for path in WEB_FILES:
        for match in literal.finditer(path.read_text(encoding="utf-8")):
            text = match.group(1) if match.group(1) is not None else match.group(2)
            if re.search(r"[\u0900-\u097f]", text):
                assert "  " not in text, f"{path.name}: {text}"
                assert text == text.strip(), f"{path.name}: {text!r}"


# The recipe page reads one thing from its address, ?id= (SUI, the user's request, 2026-12-20), and
# fetches only a published recipe or a demo fixture with it (web/recipe/rules.js, recipeSource).
# Every other page, the cook's flow above all, reads nothing from it (S09).
ADDRESS_READER = WEB / "recipe" / "recipe.js"


def test_the_page_reads_nothing_from_its_own_address():
    for path in WEB_FILES:
        text = path.read_text(encoding="utf-8")
        allowed = ("location.search", "URLSearchParams") if path == ADDRESS_READER else ()
        for forbidden in ("location.search", "location.hash", "URLSearchParams", "document.referrer"):
            if forbidden not in allowed:
                assert forbidden not in text, f"{path.name} uses {forbidden}"


def test_the_recipe_page_reads_only_the_id_from_its_address():
    text = ADDRESS_READER.read_text(encoding="utf-8")
    assert text.count("URLSearchParams") == 1 and text.count("location.search") == 1
    (reading,) = [line for line in text.splitlines() if "URLSearchParams" in line]
    assert reading.count(".get(") == 1 and '.get("id")' in reading


def test_no_aws_keys_or_cross_region_names_in_the_site():
    for path in WEB_FILES:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"AKIA[0-9A-Z]{12}|aws_secret", text), path.name
        assert "us-east-1" not in text and "ap-south-1" not in text


# ---- the build keeps the development skip out of a normal build ----

def build_into(tmp_path, dev):
    build_web.build(WEB, tmp_path, "https://api.example", dev)
    return {p.relative_to(tmp_path).as_posix(): p.read_text(encoding="utf-8") for p in tmp_path.rglob("*")
            if p.is_file() and p.suffix in {".js", ".html", ".css", ".json"}}  # not the demo clips and pictures


def test_a_production_build_has_no_trace_of_the_skip(tmp_path):
    files = build_into(tmp_path, dev=False)
    assert not any(name.startswith("dev/") for name in files)
    everything = "\n".join(files.values())
    for trace in ("skip-kitchen", "addSkipLink", "devSkip", "DEV-ONLY", "अभी छोड़ें", "DEV BUILD", "dev-banner"):
        assert trace not in everything, trace
    assert "DEV_SKIP_KITCHEN = false" in files["config.js"]
    assert 'API_URL = "https://api.example"' in files["config.js"]
    assert "gateButton" in files["js/strings.js"] and "S.gateButton" in files["js/app.js"]  # the gate itself stays


def test_a_development_build_has_the_skip_and_says_so(tmp_path):
    files = build_into(tmp_path, dev=True)
    assert "dev/skip-kitchen.js" in files and "devSkip" in files["js/strings.js"]
    assert "DEV_SKIP_KITCHEN = true" in files["config.js"]


def test_a_development_build_shows_a_banner_that_no_screen_can_remove(tmp_path):
    page = build_into(tmp_path, dev=True)["index.html"]
    assert "DEV BUILD" in page
    assert page.index("dev-banner") < page.index('id="app"')  # outside the part the screens replace
    assert "position:fixed" in page


def test_the_stripped_production_scripts_still_parse(tmp_path):
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    build_into(tmp_path, dev=False)
    for path in tmp_path.rglob("*.js"):
        assert subprocess.run(["node", "--check", str(path)], capture_output=True, check=False).returncode == 0, path.name


def test_the_only_way_past_the_gate_is_the_build_flag():
    app = (WEB / "js" / "app.js").read_text(encoding="utf-8")
    assert app.count("home") and app.count("DEV_SKIP_KITCHEN") == 2  # the import and the one check
    gate = app.split("async function gate()")[1].split("async function home()")[0]
    skip_block = gate.split("// DEV-ONLY-BEGIN")[1].split("// DEV-ONLY-END")[0]
    assert "if (DEV_SKIP_KITCHEN)" in skip_block
    outside = gate.replace(skip_block, "")
    assert "home" in outside.split("count > 0")[1].split("\n")[0]  # the real way in: she has utensils
    assert outside.count("home") == 1  # nothing else leads to home from the gate


# ---- the model notice (CLAUDE.md section 8: never removed) ----

def test_the_notice_comes_from_the_api_and_not_from_the_build(tmp_path):
    files = build_into(tmp_path, dev=False)
    everything = "\n".join(files.values())
    assert "MODEL_ON" not in everything and "--model" not in (ROOT / "scripts" / "build_web.py").read_text(encoding="utf-8")
    assert "model_setting" in files["js/app.js"] and "off" in files["js/notice.js"]


def test_the_notice_is_in_every_way_into_recording_and_it_is_never_built_out(tmp_path):
    files = build_into(tmp_path, dev=False)
    app = files["js/app.js"]
    for screen in ("function questions(", "function resumeCard(", "function finishedCard("):
        body = app.split(screen)[1].split("\nfunction ")[0].split("\nasync function ")[0]
        assert "modelCard()" in body, screen
    assert "Groq" in files["js/strings.js"] and "AWS Sydney" in files["js/strings.js"]
    assert "modelNoticeFor" in files["js/notice.js"]


def test_the_preview_is_not_part_of_the_site(tmp_path):
    files = build_into(tmp_path, dev=False)
    assert not any("preview" in name or "serve.py" in name for name in files)
