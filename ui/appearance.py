"""Light or dark: the saved choice, or the operating system's setting.

Standard library only. The choice is one word in a file under `data/cache/`,
which is gitignored and safe to delete; anything missing or unreadable counts
as "system".
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PREFERENCES = ("system", "light", "dark")

STORE = Path(__file__).resolve().parents[1] / "data" / "cache" / "appearance"

_PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
_LINUX = ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"]
_MAC = ["defaults", "read", "-g", "AppleInterfaceStyle"]


def _output(command: list[str]) -> str:
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout or ""


def system_mode() -> str:
    """The operating system's setting, "light" when it cannot be read."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PERSONALIZE) as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        except OSError:                      # no such key: older Windows
            return "light"
        return "dark" if value == 0 else "light"
    if sys.platform == "darwin":
        return "dark" if "Dark" in _output(_MAC) else "light"
    return "dark" if "prefer-dark" in _output(_LINUX) else "light"


def preference() -> str:
    """The saved choice: "system", "light" or "dark"."""
    try:
        value = STORE.read_text(encoding="utf-8").strip().lower()
    except (OSError, UnicodeDecodeError):
        return "system"
    return value if value in PREFERENCES else "system"


def save_preference(value: str) -> None:
    if value not in PREFERENCES:
        raise ValueError(f"Unknown appearance {value!r}: expected one of {PREFERENCES}")
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(value, encoding="utf-8")


def resolved_mode() -> str:
    """The mode to show now."""
    choice = preference()
    return system_mode() if choice == "system" else choice
