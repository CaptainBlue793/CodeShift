"""CodeShift live dashboard.

Run with:  streamlit run ui/app.py

Shows a migration as it happens. The interesting thing to watch is the
translate<->verify loop: a module bounces between the translator and the type
oracle, and its error count either moves or doesn't. That trace ("1 -> 0 -> 1")
is the project's core behavior and is otherwise only visible by grepping logs.

Top to bottom: the top bar, the New run panel when it is open, a strip with one
block per module, and tabs for the selected module, all modules, and the report.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

# `streamlit run ui/app.py` puts ui/ on sys.path, not the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

from codeshift.config import settings  # noqa: E402
from codeshift.verification import is_trustworthy, unverified_names, verdict  # noqa: E402
from ui import theme  # noqa: E402
from ui.diffview import (  # noqa: E402
    align, changed_rows, code_css, definition_lines, pane, plain_html, to_html, whitespace_only,
)
from ui.history import counts, record_history  # noqa: E402
from ui.runner import RunHandle, start_run  # noqa: E402
from ui.themeswitch import finish_theme, prepare_theme, render_switch  # noqa: E402

REFRESH_SECONDS = 0.5

#: Source presets. Typing a fixture path by hand is the most common way to
#: start a run that fails before the mapper even sees it.
CUSTOM = "Custom path"
PRESETS: dict[str, str] = {
    "sample_app": "4 modules, plain functions",
    "class_app": "Classes, methods, object state",
    "cyclic_app": "Circular imports",
    "ledger_app": "31 modules in 8 packages. Takes hours, not minutes",
    CUSTOM: "Point it at any folder",
}
VIEWS = ("Compare", "All modules", "Report")
FIXTURE_PATHS = {name: f"./tests/fixtures/{name}" for name in PRESETS if name != CUSTOM}


# --------------------------------------------------------------- state plumbing

def _init_state() -> None:
    for key, value in {
        "handle": None,
        "snapshot": {},
        "history": {},
        "started_at": None,
        "finished_at": None,
        "module": None,        # the module the Compare tab shows
        "picked": False,       # whether a person chose it, or it is following the run
        "form_open": None,     # None: open only while there is no run to show
        "form": {},            # the last run's settings, to start the next one from
    }.items():
        st.session_state.setdefault(key, value)
    # Streamlit forgets a widget the moment a run doesn't draw it, and the toggle
    # is only on the Compare view. Assigning it to itself keeps it.
    st.session_state.show_formatter = st.session_state.get("show_formatter", False)


def _drain(handle: RunHandle) -> None:
    for snapshot in handle.drain():
        st.session_state.snapshot = snapshot
        record_history(st.session_state.history, snapshot)
    if handle.finished and st.session_state.finished_at is None:
        st.session_state.finished_at = time.time()


def _html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


# --------------------------------------------------------------------- top bar

def _toggle_form(is_open: bool) -> None:
    st.session_state.form_open = not is_open


def _render_top(snapshot: dict, form_open: bool) -> None:
    run = ""
    if snapshot:
        name = Path(snapshot.get("source_root") or "").name
        languages = (
            f"{theme.language_name(snapshot.get('source_lang', 'python'))} to "
            f"{theme.language_name(snapshot.get('target_lang', 'typescript'))}"
        )
        run = f"{name}, {languages}" if name else languages

    with st.container():
        _html(theme.marker("top"))
        brand, switch, action = st.columns([6, 3, 1.4])
        with brand:
            _html(theme.brand_html(run))
        with switch:
            render_switch()
        with action:
            # Keyed, so the button survives its own label changing.
            st.button(
                "Close" if form_open else "New run", key="form_toggle",
                type="secondary" if form_open else "primary",
                use_container_width=True, on_click=_toggle_form, args=(form_open,),
            )


# --------------------------------------------------------------------- new run

def _render_form(running: bool) -> None:
    last = st.session_state.form
    with st.container():
        _html(theme.marker("form"))
        _html('<div class="cs-h2">New run</div>')
        source_col, options_col, about_col = st.columns([1.1, 1.3, 1], gap="large")

        with source_col:
            names = list(PRESETS)
            # `st.radio` is typed as optional (it returns None only when the option
            # list is empty), so pin it back to a real key for the lookups below.
            preset = st.radio(
                "Codebase", names, captions=list(PRESETS.values()),
                index=names.index(last.get("preset", names[0])),
            ) or names[0]

        with options_col:
            if preset == CUSTOM:
                source = st.text_input(
                    "Codebase folder", last.get("source", "./tests/fixtures/sample_app")
                )
            else:
                source = FIXTURE_PATHS[preset]
            output = st.text_input("Output folder", last.get("output", "./data/output"))
            col_a, col_b = st.columns(2)
            source_lang = col_a.text_input("From", last.get("source_lang", "python"))
            target_lang = col_b.text_input("To", last.get("target_lang", "typescript"))
            retries = st.number_input(
                "Retries per module", min_value=1, max_value=10,
                value=last.get("retries", settings.max_retries),
            )

        with about_col:
            _html(
                '<div class="cs-text">Each module is translated, type-checked, then run '
                "beside the original on the same inputs to see whether the behavior "
                "survived.<br><br>"
                f"Model: {theme._esc(settings.model)}<br>"
                f"TypeScript type check: {'on' if settings.use_tsc_oracle else 'off'}<br>"
                f"Python type check: {'on' if settings.use_mypy_oracle else 'off'}</div>"
            )
            start = st.button(
                "Run migration", disabled=running, type="primary", use_container_width=True
            )
            if running:
                st.caption(
                    "A run is in progress. Closing this page doesn't stop it; "
                    "stopping the server does."
                )

        if start:
            # Typed as optional, though a widget with a default never returns None.
            source, output = source or "", output or ""
            source_lang, target_lang = source_lang or "", target_lang or ""
            max_retries = int(retries or settings.max_retries)
            if not source or not Path(source).exists():
                with options_col:
                    st.error(
                        f"There is no folder at {source}. Check the path and try again."
                        if source else "Enter the folder that holds the codebase."
                    )
                return
            st.session_state.update(
                history={}, snapshot={}, started_at=time.time(), finished_at=None,
                module=None, picked=False, form_open=False,
                form={
                    "preset": preset, "source": source, "output": output,
                    "source_lang": source_lang, "target_lang": target_lang,
                    "retries": max_retries,
                },
                handle=start_run(
                    source_root=source,
                    output_root=output,
                    source_lang=source_lang,
                    target_lang=target_lang,
                    max_retries=max_retries,
                ),
            )
            st.rerun()


# ----------------------------------------------------------------------- strip

def _on_pick() -> None:
    st.session_state.module = st.session_state.strip
    st.session_state.picked = True


def _choose_module(order: list[str], current: str | None, running: bool) -> str:
    """Which module to show: the person's pick, or the one being worked on.

    A pick that isn't in this run falls back to the first module.
    """
    state = st.session_state
    if running and not state.picked and current in order:
        state.module = current
    if state.module not in order:
        state.module, state.picked = order[0], False
    return state.module


def _elapsed() -> str:
    started = st.session_state.started_at
    if not started:
        return ""
    return theme.duration((st.session_state.finished_at or time.time()) - started)


def _render_strip(order: list[str], files: dict, current: str | None, running: bool) -> str:
    units: list[dict] = [files.get(m) or {} for m in order]
    judged = [u for u in units if u.get("status") in theme.JUDGED]
    done = len([u for u in units if u.get("status") in ("idiomatic", "failed")])
    selected = _choose_module(order, current, running)
    # The widget is told the selection on every run rather than remembering it,
    # so a run moving on, or a new run's modules, cannot leave it out of step.
    st.session_state.strip = selected

    with st.container():
        _html(theme.marker("strip"))
        _html(theme.style_tag(theme.strip_css(
            [theme.module_state(u) for u in units],
            current=order.index(current) if running and current in order else None,
        )))
        _html(theme.summary_html(
            modules=len(order),
            verified=len([u for u in judged if is_trustworthy(u)]),
            drifted=len([u for u in judged if verdict(u) == "drift"]),
            # Reached the differential run without earning a clean verdict.
            unverified=len([u for u in judged if verdict(u) in ("partial", "unverified")]),
            type_errors=len([u for u in units if u.get("type_errors")]),
            elapsed=_elapsed(),
        ))
        st.radio(
            "Module", order, key="strip", horizontal=True, format_func=theme.md_escape,
            on_change=_on_pick, label_visibility="collapsed",
        )
        # Progress tracks modules finished, not modules that came out clean — an
        # unverifiable module still advances the run.
        if running:
            st.progress(
                min(done / len(order), 1.0), text=f"{done} of {len(order)} modules finished"
            )
    return selected


# --------------------------------------------------------------------- compare

def _render_compare(module: str, unit: dict, snapshot: dict) -> None:
    on_disk = unit.get("translated_code")
    # What the model emitted, before the formatter rewrote the file. Absent for
    # modules that have not reached the idiom step, and for snapshots predating
    # the field — fall back to the final code, which renders as "no changes".
    emitted = unit.get("pre_format_code") or on_disk or ""
    src_lang = snapshot.get("source_lang", "python")
    tgt_lang = snapshot.get("target_lang", "typescript")
    source_name, target_name = theme.language_name(src_lang), theme.language_name(tgt_lang)

    attempts = unit.get("attempts", 0)
    checked = len(unit.get("verified_functions") or [])
    facts = [theme.plural(attempts, "attempt")] if attempts else []
    if unit.get("status") in theme.JUDGED:
        facts.append(theme.plural(checked, "function") + " checked")
    _html(theme.module_title(module, theme.module_state(unit), ", ".join(facts)))

    divergences = unit.get("divergences") or []
    differed = list(dict.fromkeys(d.get("function") or "" for d in divergences))
    symbols = unit.get("symbol_map") or {}

    show_formatter = bool(on_disk) and st.toggle(
        "Show formatter changes", key="show_formatter",
        help="Compare what the model wrote with the file on disk after formatting.",
    )
    rows = align(emitted, on_disk) if on_disk else []
    left, right = st.columns(2)
    target_path = unit.get("target_path") or "not written"
    if show_formatter:
        with left:
            _html(pane(target_name, "as the model wrote it",
                       to_html(rows, "left", tgt_lang), "target"))
        with right:
            _html(pane(target_name, f"on disk, {target_path}",
                       to_html(rows, "right", tgt_lang), "target"))
    else:
        source = unit.get("source_code") or ""
        with left:
            _html(pane(source_name, unit.get("path", ""), plain_html(
                source, src_lang, definition_lines(source, differed)), "source"))
        with right:
            if on_disk:
                targets = [symbols.get(name, name) for name in differed]
                _html(pane(target_name, target_path, plain_html(
                    on_disk, tgt_lang, definition_lines(on_disk, targets)), "target"))
            else:
                st.info("This module has not been translated yet.")

    if on_disk:
        _render_provenance(unit, rows, emitted, on_disk)
    if unit.get("rejected"):
        st.warning(f"The last output was rejected: {unit['rejected']}")
    if unit.get("type_errors"):
        errors = "\n".join(
            f"- `line {err.get('line')}` **{err.get('code')}**: {err.get('message')}"
            for err in unit["type_errors"]
        )
        st.error(f"The translation does not type-check\n\n{errors}")
    skipped = unverified_names(unit)
    if skipped:
        names = ", ".join(theme.md_escape(name) for name in skipped)
        st.warning(f"Not differential-tested: {names}. Translated, but with no "
                   "evidence that the behavior matches.")
    if divergences:
        _html(theme.mismatch_table(
            divergences, f"{source_name} (original)", f"{target_name} (translation)"))


def _render_provenance(unit: dict, rows: list, emitted: str, on_disk: str) -> None:
    """Where the file on disk came from: the formatter's share, and the retries'."""
    changed = changed_rows(rows)
    lines = theme.plural(changed, "line differs", "lines differ")
    if not changed:
        note = "The file on disk is byte-for-byte what the model emitted."
    elif whitespace_only(emitted, on_disk):
        note = (f"{lines} from what the model emitted. That is the formatter's work only: "
                "whitespace, no code changed.")
    else:
        note = f"{lines} between what the model emitted and the file on disk."

    # The retry loop's effect is the project's core diagnostic, so it is always stated.
    attempts, first = unit.get("attempts", 0), unit.get("first_code")
    judged = unit.get("status") in theme.JUDGED
    if attempts > 1 and first:
        retried = changed_rows(align(first, on_disk))
        note += (f" {'Shipped after' if judged else 'So far'} {attempts} attempts; "
                 f"{theme.plural(retried, 'line differs', 'lines differ')} from the model's "
                 "first attempt.")
    elif attempts == 1 and judged:
        note += " The first attempt shipped, with no retries."
    st.caption(note)


# ----------------------------------------------------------------- all modules

def _render_modules(order: list[str], files: dict, history: dict, current: str | None) -> None:
    rows = []
    for module in order:
        unit = files.get(module) or {}
        per_module = history.get(module, {})
        notes = []
        skipped = unverified_names(unit)
        if skipped:
            notes.append(f"Not checked: {', '.join(skipped)}")
        if unit.get("rejected"):
            notes.append(f"Output rejected: {unit['rejected']}")
        rows.append(theme.module_row(
            module=module,
            state=theme.module_state(unit),
            attempts=unit.get("attempts", 0),
            checked=len(unit.get("verified_functions") or []),
            # A snapshot loaded without its history still has its final counts.
            type_errors=counts(per_module, "type_errors") or [len(unit.get("type_errors") or [])],
            divergences=counts(per_module, "divergences") or [len(unit.get("divergences") or [])],
            notes=notes,
            is_current=module == current,
        ))
    _html(theme.module_table(rows))


# ------------------------------------------------------------------------ page

def _render_run(snapshot: dict, running: bool) -> None:
    files = snapshot.get("files") or {}
    order = snapshot.get("translation_order") or []
    current = snapshot.get("current")
    if not order:
        st.info("Working out the order to translate the modules in.")
        return

    module = _render_strip(order, files, current, running)

    # A cycle changes what a verdict means: one module in it was translated
    # before its dependencies existed. Same reasoning as the report's notice.
    for cycle in snapshot.get("cycles") or []:
        names = [theme.md_escape(name) for name in cycle]
        st.warning(
            f"Circular imports: {' → '.join(names)} → back to {names[0]}. Broken at "
            f"**{names[0]}**, which was translated before its own dependencies existed."
        )

    # A radio drawn as tabs, not `st.tabs`: that one keeps the open tab only in the
    # browser, and Streamlit resets it to the first whenever the theme changes.
    with st.container():
        _html(theme.marker("tabs"))
        view = st.radio(
            "View", VIEWS, key="view", horizontal=True, label_visibility="collapsed"
        )
    if view == "All modules":
        _render_modules(
            order, files, st.session_state.history, current if running else None)
    elif view == "Report":
        with st.container():
            _html(theme.marker("report"))
            if snapshot.get("report"):
                st.markdown(snapshot["report"])
            else:
                st.info("The report is written at the end of a run.")
    else:
        _render_compare(module, files.get(module) or {}, snapshot)


def main() -> None:
    # The mark doubles as the favicon, so a pinned tab is identifiable.
    st.set_page_config(
        page_title="CodeShift", layout="wide",
        page_icon=str(theme.LOGO) if theme.LOGO.exists() else None,
    )
    _init_state()
    mode = prepare_theme()
    _html(theme.style_tag(theme.page_css(mode) + code_css(mode)))

    handle: RunHandle | None = st.session_state.handle
    # Read before draining: a worker that ends in between is caught by one more
    # refresh, instead of its last snapshot waiting for the next click.
    running = bool(handle and handle.running)
    if handle:
        _drain(handle)
    snapshot = st.session_state.snapshot

    form_open = st.session_state.form_open
    if form_open is None:
        form_open = not snapshot and handle is None
    _render_top(snapshot, form_open)

    # Both come and go above the tabs, so they sit in a container that is always
    # there. Streamlit identifies elements by position, so shifting everything
    # below down by one would rebuild it and lose scroll positions and focus.
    with st.container():
        if handle and handle.error:
            st.error(f"The run failed: {handle.error}")
        elif handle and handle.finished and not running:
            st.success("Run complete.")
        if form_open:
            _render_form(running)
    if snapshot:
        _render_run(snapshot, running)
    elif running:
        st.info("Starting the run.")
    elif not form_open:
        st.info("There is no run to show yet. Choose New run to start one.")

    finish_theme()
    # Poll for new snapshots while the worker is alive.
    if running:
        time.sleep(REFRESH_SECONDS)
        st.rerun()


main()
