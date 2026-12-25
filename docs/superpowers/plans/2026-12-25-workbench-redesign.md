# Workbench Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the dashboard the Workbench layout in Tokyo Night and Day, with a remembered System / Light / Dark switch.

**Architecture:** One palette module feeds the page CSS, the Pygments styles and Streamlit's own theme options. HTML and CSS stay in modules that never touch `st.*`; only `app.py` and the theme switch call Streamlit.

**Tech Stack:** Python 3.12, Streamlit 1.36, Pygments. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-25-workbench-redesign-design.md`

## Global Constraints

- Works on Streamlit 1.36: no `segmented_control`, `dialog` or `fragment`.
- No hex colour outside `ui/palette.py` and `.streamlit/config.toml`.
- Text contrast is at least 4.5:1 on every surface it sits on.
- Verdicts carry a word as well as a colour; no emoji icons.
- Nothing in `codeshift/` changes.
- Nothing is committed until the owner asks. Run tests with the `starGPU` environment.

## Review Focus

1. A light-mode user's first page load: must not stay in the config file's dark theme until they click something.
2. Picking a module during a run: the half-second refresh must not move the selection.
3. A new run with different modules: a selection left over from the last run must not raise.
4. A module name containing markup or Markdown: shown literally in the strip, table and headings.
5. A mismatch whose function name isn't found in the code: nothing tinted, no error.

---

### Task 1: Palette and code styles

**Files:** Create `ui/palette.py`; modify `ui/codetheme.py`, `.streamlit/config.toml`; test `tests/unit/test_palette.py`

**Produces:** `MODES`, `LIGHT`, `DARK`, `palette(mode) -> dict[str, str]`, `streamlit_theme(mode) -> dict[str, str]`, `codetheme.style_for(mode) -> type[Style]`

- [x] Tests: same token names in both modes; contrast of inks on `bg`/`panel`/`card`, of verdict inks on their tints, and of every syntax colour on `card` and on the drift and diff tints; config values equal `streamlit_theme("dark")`; unknown mode raises `ValueError`
- [x] Implement, then run `pytest tests/unit/test_palette.py`

### Task 2: Remembered appearance

**Files:** Create `ui/appearance.py`, `ui/themeswitch.py`; test `tests/unit/test_appearance.py`

**Produces:** `appearance.STORE: Path`, `preference() -> str`, `save_preference(value) -> None`, `resolved_mode() -> str`; `themeswitch.prepare_theme() -> str`, `finish_theme() -> None`, `render_switch() -> None`

- [x] Tests: save then read back; missing, unreadable or unknown content gives `"system"`; saving an unknown value raises; `system` follows `system_mode()`; a first page load whose wanted mode differs from the config ends in the wanted mode (Review Focus 1)
- [x] Implement; `finish_theme` reruns after a switch, and once per session when the first run was sent the wrong mode

### Task 3: Page fragments

**Files:** Modify `ui/theme.py`, `ui/diffview.py`; create `ui/static/fonts/*`; test `tests/unit/test_ui.py`

**Produces:** `theme.page_css(mode)`, `theme.brand_html(run)`, `theme.summary_html(...)`, `theme.strip_css(blocks)`, `theme.module_title(...)`, `theme.mismatch_table(...)`, `diffview.code_css(mode)`, `diffview.definition_lines(code, names) -> set[int]`, `diffview.to_html(..., marked=frozenset())`

- [x] Tests: escaping (Review Focus 4); definition lines found in Python and TypeScript, for functions and `Class.method`, and empty for unknown names (Review Focus 5); strip colours come from the verdict, with a separate type-error mark
- [x] Implement

### Task 4: Workbench page

**Files:** Modify `ui/app.py`; test `tests/unit/test_ui.py`

- [x] Tests: renders empty and with a run in both modes; two panes by default and the formatter pair behind the toggle; an untested module is never verified in the strip; the selection follows `current` until picked, then stays (Review Focus 2); a stale selection falls back to the first module (Review Focus 3)
- [x] Implement: top bar, New run panel (open when there is no run), strip, tabs

### Task 5: Browser check and docs

- [x] Drive the real app at 1280 and 1920 wide, light and dark, with small and 31-module snapshots; check the switch, block selection, toggle, keyboard focus and a refresh during a run
- [x] Update the README's dashboard section and test count; run the full unit suite
