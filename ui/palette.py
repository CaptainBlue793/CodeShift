"""Tokyo Night and Day: every colour the dashboard shows, in a dark and a light mode.

The one place a colour is written down. Generated from it:

- the page's CSS variables        (`ui.theme.page_css`)
- the syntax highlighting         (`ui.codetheme.style_for`)
- Streamlit's own theme options   (`streamlit_theme`)

Tokens are named for their role, never their value, so both modes share every
CSS rule and a re-theme is a value swap. `tests/unit/test_palette.py` checks
that the modes define the same tokens and that text reads on every surface.

`.streamlit/config.toml` has to repeat four of the dark values, because a TOML
file cannot import this module; the same tests fail if they drift.
"""
from __future__ import annotations

MODES = ("light", "dark")

DARK: dict[str, str] = {
    # Surfaces
    "bg": "#1A1B26",
    "panel": "#24283B",          # top bar, pane headers, widget surfaces
    "card": "#1F2130",           # code panes, tables, inputs
    "border": "#343A55",
    "border-strong": "#474E70",
    "shadow": "0 10px 30px rgba(0, 0, 0, 0.45)",
    # Ink
    "heading": "#DCE2FF",
    "text": "#C0CAF5",
    "muted": "#A9B1D6",
    # Accent: actions and selection only, never a verdict
    "accent": "#BB9AF7",
    "accent-strong": "#CDB4FA",  # hover
    "on-accent": "#1A1B26",
    "tint": "#352F52",
    "tint-edge": "#5C4C8A",
    # Verdicts, each an ink and the tint it can sit on
    "ok": "#9ECE6A",
    "ok-bg": "#26321F",
    "warn": "#E0AF68",
    "warn-bg": "#352B1E",
    "bad": "#F7768E",
    "bad-bg": "#3A2030",
    # The two sides of the comparison
    "source": "#BB9AF7",
    "target": "#2AC3DE",
    # Syntax
    "syn-keyword": "#BB9AF7",
    "syn-function": "#7AA2F7",
    "syn-type": "#2AC3DE",
    "syn-string": "#9ECE6A",
    "syn-escape": "#73DACA",
    "syn-number": "#FF9E64",
    "syn-comment": "#8D96BF",
    "syn-operator": "#89DDFF",
}

LIGHT: dict[str, str] = {
    "bg": "#ECEDF3",
    "panel": "#E1E2E7",
    "card": "#F7F7FB",
    "border": "#CDD0DC",
    "border-strong": "#B4B9CC",
    "shadow": "0 10px 30px rgba(38, 49, 95, 0.16)",
    "heading": "#26315F",
    "text": "#343B59",
    "muted": "#565C7E",
    "accent": "#7A3FD1",
    "accent-strong": "#6630B8",
    "on-accent": "#FFFFFF",
    "tint": "#E6DDF8",
    "tint-edge": "#CDB9F0",
    "ok": "#3F6212",
    "ok-bg": "#E2EBD3",
    "warn": "#7A5210",
    "warn-bg": "#F3E8CF",
    "bad": "#B3264A",
    "bad-bg": "#F7DFE5",
    "source": "#7A3FD1",
    "target": "#006A83",
    "syn-keyword": "#7A3FD1",
    "syn-function": "#2459C4",
    "syn-type": "#006A83",
    "syn-string": "#3F6212",
    "syn-escape": "#0F665A",
    "syn-number": "#A2480B",
    "syn-comment": "#5D6382",
    "syn-operator": "#3B5A8C",
}

_BY_MODE = {"light": LIGHT, "dark": DARK}


def palette(mode: str) -> dict[str, str]:
    """A copy of the tokens for `mode` ("light" or "dark")."""
    if mode not in _BY_MODE:
        raise ValueError(f"Unknown mode {mode!r}: expected one of {MODES}")
    return dict(_BY_MODE[mode])


def streamlit_theme(mode: str) -> dict[str, str]:
    """Streamlit's own theme options, so its widgets match our components."""
    p = palette(mode)
    return {
        "base": mode,
        "primaryColor": p["accent"],
        "backgroundColor": p["bg"],
        "secondaryBackgroundColor": p["panel"],
        "textColor": p["text"],
    }
