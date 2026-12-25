"""The palette: both modes complete, readable, and in step with Streamlit."""
import re
import tomllib
from pathlib import Path

import pytest

from ui.codetheme import style_for
from ui.palette import DARK, LIGHT, MODES, palette, streamlit_theme

ROOT = Path(__file__).resolve().parents[2]


def _luminance(colour: str) -> float:
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_both_modes_define_the_same_tokens():
    assert LIGHT.keys() == DARK.keys()


def test_an_unknown_mode_is_an_error():
    with pytest.raises(ValueError):
        palette("sepia")


@pytest.mark.parametrize("mode", MODES)
def test_text_reads_on_every_surface(mode):
    p = palette(mode)
    for ink in ("heading", "text", "muted", "accent", "ok", "warn", "bad"):
        for surface in ("bg", "panel", "card"):
            assert contrast(p[ink], p[surface]) >= 4.5, (mode, ink, surface)


@pytest.mark.parametrize("mode", MODES)
def test_text_reads_on_its_tint(mode):
    p = palette(mode)
    pairs = [("on-accent", "accent"), ("on-accent", "accent-strong"), ("accent", "tint"),
             ("ok", "ok-bg"), ("warn", "warn-bg"), ("bad", "bad-bg")]
    for ink, ground in pairs:
        assert contrast(p[ink], p[ground]) >= 4.5, (mode, ink, ground)


@pytest.mark.parametrize("mode", MODES)
def test_code_reads_on_the_pane_and_on_highlighted_lines(mode):
    """A highlighted line is the one the reader is being sent to."""
    p = palette(mode)
    inks = [name for name in p if name.startswith("syn-")] + ["text", "muted"]
    for ink in inks:
        for ground in ("card", "ok-bg", "bad-bg"):
            assert contrast(p[ink], p[ground]) >= 4.5, (mode, ink, ground)


def test_the_streamlit_config_matches_the_palette():
    """A TOML file cannot import the palette, so nothing but this stops them
    drifting into two subtly different shades of the same colour."""
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert config["theme"] == streamlit_theme("dark")


def test_the_dashboard_is_not_reachable_from_the_network():
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert config["server"]["address"] == "localhost"


def test_no_colour_is_written_outside_the_palette():
    for path in (ROOT / "ui").glob("*.py"):
        if path.name != "palette.py":
            found = re.findall(r"#[0-9a-fA-F]{6}\b|rgba?\(", path.read_text(encoding="utf-8"))
            assert not found, f"{path.name}: {found}"


def test_each_mode_has_its_own_code_style():
    assert style_for("dark").name == "tokyo-night"
    assert style_for("light").name == "tokyo-night-day"
    assert style_for("light").background_color == LIGHT["card"]
