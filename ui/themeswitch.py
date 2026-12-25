"""The System / Light / Dark switch, and keeping Streamlit's widgets in step.

Streamlit 1.36 has no public way to change its theme while running, but it
re-sends its theme options at the start of every script run. So options set
during a run reach the page on the *next* one, and until then our CSS stays in
the mode Streamlit was sent — otherwise the two would disagree for a run.

That leaves two moments when a second run is needed: after the switch is used,
and on a session's first run, when Streamlit has only the config file to go on
and that may not be the mode the person wants. Both rerun at the *end* of the
script, because Streamlit forgets the state of any widget a run did not draw.
"""
from __future__ import annotations

import streamlit as st
from streamlit import config

from ui.appearance import preference, resolved_mode, save_preference
from ui.palette import MODES, streamlit_theme

CHOICES = ("System", "Light", "Dark")


def _sent_mode() -> str:
    """The mode Streamlit's options held when this run began."""
    base = config.get_option("theme.base")
    return base if base in MODES else "dark"


def prepare_theme() -> str:
    """Start of a run: set the options for the wanted mode, return the mode for our CSS."""
    sent, wanted = _sent_mode(), resolved_mode()
    first_run = not st.session_state.get("theme_ready", False)
    st.session_state["theme_ready"] = True
    if sent != wanted:
        for name, value in streamlit_theme(wanted).items():
            config.set_option(f"theme.{name}", value)
        if first_run:
            st.session_state["theme_rerun"] = True
    return sent


def finish_theme() -> None:
    """End of a run: rerun once if this one was drawn in the old mode."""
    if st.session_state.pop("theme_rerun", False):
        st.rerun()


def _on_switch() -> None:
    save_preference(st.session_state["appearance"].lower())
    st.session_state["theme_rerun"] = True


def render_switch() -> None:
    # Told the saved choice on every run instead of starting from `index`, which
    # is part of a radio's identity: Streamlit would treat each choice as a new
    # widget, and a second tab would keep showing the old one.
    st.session_state["appearance"] = preference().capitalize()
    st.radio(
        "Appearance", CHOICES, horizontal=True, key="appearance",
        on_change=_on_switch, label_visibility="collapsed",
    )
