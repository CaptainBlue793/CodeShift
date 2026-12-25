"""Presentation layer for the dashboard: CSS and HTML fragments.

Separate from `app.py` for the same reason `history.py` is — `app.py` executes a
Streamlit page on import, so anything worth testing has to live outside it.
Every function here returns a string and touches no `st.*`.

No colour is written here. The rules read CSS variables that `page_css` fills in
from `ui.palette`, so light and dark share every rule.

Streamlit gives no hook for styling one particular container, so a container
that needs it holds an empty `marker(...)` element and the CSS finds it with
`:has()`. If a future Streamlit renames its internals, those rules stop matching
and the widgets fall back to their stock look rather than breaking.
"""
from __future__ import annotations

import base64
import html as _html
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, NamedTuple

from codeshift.equivalence.diff import render_call
from codeshift.verification import LABEL, is_trustworthy, verdict
from ui.palette import palette

#: The same mark the README uses — referenced, never duplicated, so the two
#: cannot drift apart. `tools/make_logo.py` regenerates it. Lives here rather
#: than in `app.py` so tests can reach it without executing a Streamlit page.
LOGO = Path(__file__).resolve().parents[1] / "images" / "codeshift.png"

LANGUAGE_NAMES = {"python": "Python", "typescript": "TypeScript"}

#: Statuses reached only once the differential run has had its say.
JUDGED = ("verified", "idiomatic", "failed")

#: Before that there is nothing to judge, so a module says where it is instead.
STATUS_LABEL = {"pending": "Waiting", "translated": "Checking"}

#: Verdict -> tone. A tone is a palette ink (`--ok`) with a matching tint.
VERDICT_TONE = {
    "verified": "ok",
    "partial": "warn",
    "unverified": "warn",
    "drift": "bad",
    "empty": "none",
}

#: Up to this many modules, the strip has room to print names on the blocks.
NAMED_BLOCKS = 8


def _scope(name: str) -> str:
    """Selector for the Streamlit container holding `marker(name)`."""
    return f'[data-testid="stVerticalBlock"]:has(> .element-container .cs-at-{name})'


def marker(name: str) -> str:
    return f'<span class="cs-at cs-at-{name}"></span>'


_CSS = """
@font-face { font-family: "Inter"; src: url("app/static/fonts/InterVariable.woff2") format("woff2");
             font-weight: 100 900; font-display: swap; }
@font-face { font-family: "Fira Code"; src: url("app/static/fonts/FiraCode-Regular.woff2") format("woff2");
             font-weight: 400; font-display: swap; }

html, body, .stApp, .stApp button, .stApp input, .stApp p, .stApp label,
.stApp h1, .stApp h2, .stApp h3, .stApp [data-testid="stMarkdownContainer"] {
  font-family: "Inter", "Segoe UI", system-ui, sans-serif; }
.stApp code { font-family: "Fira Code", ui-monospace, Consolas, monospace;
              font-variant-ligatures: none; color: var(--text); background: var(--panel); }
.stApp h1, .stApp h2, .stApp h3 { color: var(--heading); letter-spacing: -.015em; }

/* Streamlit's own header and menu; the page has its own top bar. */
#MainMenu, footer, header[data-testid="stHeader"] { display: none; }
.stApp, [data-testid="stAppViewContainer"], .stApp section.main { overflow-x: hidden; }
.block-container { max-width: none; padding: 0 1.75rem 3rem; }
.element-container:has(.cs-at), .element-container:has(> .stMarkdown style) { display: none; }

/* Streamlit pulls every Markdown block up by 1rem, which would overlap our own. */
.stApp [data-testid="stMarkdownContainer"]:not(label *):has(> [class^="cs-"]) { margin-bottom: 0; }

/* ---- top bar: a full-width band behind an ordinary row of columns ---- */
@TOP { position: relative; isolation: isolate; padding: .8rem 0; }
@TOP::before { content: ""; position: absolute; z-index: -1; inset: 0 auto 0 50%;
  width: 100vw; transform: translateX(-50%);
  background: var(--panel); border-bottom: 1px solid var(--border); }
@TOP [data-testid="stHorizontalBlock"] { align-items: center; }
@TOP [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
.cs-brand { display: flex; align-items: center; gap: .6rem; min-width: 0; }
.cs-brand h1 { font-size: 1.35rem; font-weight: 700; letter-spacing: -.02em; line-height: 1.2;
  color: var(--accent); margin: 0; padding: 0; }
.cs-mark { display: block; height: auto; }
.cs-run { color: var(--muted); font-size: .9rem; margin-left: .7rem;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* The appearance switch: a radio group drawn as one segmented control. */
@TOP .stRadio { display: flex; justify-content: flex-end; }
@TOP [role="radiogroup"] { flex-wrap: nowrap; gap: 0; padding: 2px; border-radius: 8px;
  border: 1px solid var(--border-strong); background: var(--card); }
@TOP label[data-baseweb="radio"] { margin: 0; padding: .22rem .75rem; border-radius: 6px; }
@TOP label[data-baseweb="radio"] > div:first-child { display: none; }
@TOP label[data-baseweb="radio"] > div:last-child { padding: 0; }
@TOP label[data-baseweb="radio"] p { font-size: .82rem; color: var(--muted); }
@TOP label[data-baseweb="radio"]:hover p { color: var(--text); }
@TOP label[data-baseweb="radio"]:has(input:checked) { background: var(--tint); }
@TOP label[data-baseweb="radio"]:has(input:checked) p { color: var(--accent); font-weight: 600; }

/* ---- buttons, inputs, tabs ---- */
.stButton > button { border-radius: 8px; font-weight: 600; }
.stButton > button p { font-weight: 600; }
.stButton > button[kind="primary"] { color: var(--on-accent); }
.stButton > button[kind="primary"]:hover { background: var(--accent-strong);
  border-color: var(--accent-strong); color: var(--on-accent); }
.stButton > button[kind="secondary"] { background: var(--card); color: var(--text);
  border-color: var(--border-strong); }
.stButton > button[kind="secondary"]:hover { border-color: var(--accent); color: var(--accent); }
.stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"],
.stApp [data-baseweb="input"] input { background: var(--card); }
.stApp [data-baseweb="input"] { border-color: var(--border-strong); }
.stApp [data-baseweb="input"]:focus-within { border-color: var(--accent); }
.stApp label:has(input:focus-visible), .stApp button:focus-visible {
  outline: 2px solid var(--accent); outline-offset: 2px; }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p {
  color: var(--muted); }

.stApp [data-testid="stNumberInput"] [data-baseweb="input"],
.stApp [data-testid="stNumberInputContainer"] { border: 1px solid var(--border-strong); }
.stApp [data-testid="stNumberInputContainer"] [data-baseweb="input"] { border: 0; }
.stApp [data-testid="stNumberInputContainer"] button { background: var(--panel); color: var(--text); }
.stApp [data-testid="stProgress"] p { font-size: .85rem; color: var(--muted); }
.stApp [data-testid="stCheckbox"] p { font-size: .88rem; color: var(--muted); }

/* Messages: our tints with ordinary ink, so long ones stay readable. */
.stApp [data-testid="stAlert"] [data-testid="stNotification"] { padding: .7rem 1rem; border-radius: 9px;
  background: var(--tint); color: var(--text); border: 1px solid var(--tint-edge); }
.stApp [data-testid="stAlert"] p, .stApp [data-testid="stAlert"] li { font-size: .88rem; color: var(--text); }
.stApp [data-testid="stAlert"]:has([data-testid="stNotificationContentWarning"]) [data-testid="stNotification"] {
  background: var(--warn-bg); border-color: var(--warn); }
.stApp [data-testid="stAlert"]:has([data-testid="stNotificationContentError"]) [data-testid="stNotification"] {
  background: var(--bad-bg); border-color: var(--bad); }
.stApp [data-testid="stAlert"]:has([data-testid="stNotificationContentSuccess"]) [data-testid="stNotification"] {
  background: var(--ok-bg); border-color: var(--ok); }

/* ---- New run ---- */
@FORM { background: var(--card); border: 1px solid var(--border); border-radius: 12px;
  padding: 1.1rem 1.3rem 1.3rem; box-shadow: var(--shadow); }
.cs-h2 { font-size: 1.1rem; font-weight: 650; color: var(--heading); letter-spacing: -.01em; }
.cs-text { color: var(--muted); font-size: .88rem; line-height: 1.6; max-width: 70ch; }

/* ---- tabs: a radio group, underlined at the open one ---- */
@TABS [role="radiogroup"] { gap: 0; border-bottom: 1px solid var(--border); }
@TABS .stRadio, @TABS .stRadio > div, @TABS [role="radiogroup"] { width: 100%; }
@TABS label[data-baseweb="radio"] { margin: 0 0 -1px; padding: .45rem 1.1rem .6rem;
  border-bottom: 2px solid transparent; }
@TABS label[data-baseweb="radio"] > div:first-child { display: none; }
@TABS label[data-baseweb="radio"] > div:last-child { padding: 0; }
@TABS label[data-baseweb="radio"] p { font-size: .92rem; font-weight: 600; color: var(--muted); }
@TABS label[data-baseweb="radio"]:hover p { color: var(--text); }
@TABS label[data-baseweb="radio"]:has(input:checked) { border-bottom-color: var(--accent); }
@TABS label[data-baseweb="radio"]:has(input:checked) p { color: var(--accent); }

/* ---- module strip ---- */
.cs-summary { display: flex; flex-wrap: wrap; gap: .3rem 1.3rem; align-items: baseline;
  font-size: .85rem; }
.cs-summary .cs-h2 { margin-right: auto; font-size: 1rem; }
.cs-count { color: var(--muted); }
.cs-count.has-ok { color: var(--ok); } .cs-count.has-warn { color: var(--warn); }
.cs-count.has-bad { color: var(--bad); }
@STRIP { gap: .55rem; }
@STRIP .stRadio, @STRIP .stRadio > div { width: 100%; }
@STRIP [role="radiogroup"] { display: grid; gap: 5px; width: 100%;
  grid-template-columns: repeat(auto-fit, minmax(27px, 1fr)); }
@STRIP label[data-baseweb="radio"] { --ink: var(--border-strong); --fill: transparent;
  position: relative; margin: 0; padding: 0; height: 2rem; border-radius: 5px;
  background: var(--fill); border: 1px solid var(--ink); }
@STRIP label[data-baseweb="radio"] > div:first-child { display: none; }
@STRIP label[data-baseweb="radio"]:hover { outline: 2px solid var(--border-strong); outline-offset: 1px; }
@STRIP label[data-baseweb="radio"]:has(input:checked) { outline: 3px solid var(--accent); outline-offset: 2px; }
/* The name, shown under the block on hover and on keyboard focus. */
@STRIP label[data-baseweb="radio"] > div:last-child { position: absolute; z-index: 30;
  top: calc(100% + 8px); left: 50%; transform: translateX(-50%); padding: .3rem .6rem;
  background: var(--card); border: 1px solid var(--border-strong); border-radius: 7px;
  box-shadow: var(--shadow); white-space: nowrap; pointer-events: none; opacity: 0;
  display: flex; gap: .5rem; align-items: baseline; }
@STRIP label[data-baseweb="radio"]:hover > div:last-child,
@STRIP label[data-baseweb="radio"]:has(input:focus-visible) > div:last-child { opacity: 1; }
@STRIP label[data-baseweb="radio"]:nth-of-type(-n+3) > div:last-child { left: 0; transform: none; }
@STRIP label[data-baseweb="radio"]:nth-last-of-type(-n+3) > div:last-child { left: auto; right: 0; transform: none; }
@STRIP label[data-baseweb="radio"] p { font-size: .82rem; font-weight: 600; color: var(--heading); }
@STRIP label[data-baseweb="radio"] > div:last-child::after { content: var(--word);
  font-size: .78rem; color: var(--muted); }

/* ---- one module ---- */
.cs-title { display: flex; flex-wrap: wrap; align-items: center; gap: .3rem .75rem; }
.cs-title .cs-name { font-size: 1.35rem; font-weight: 650; color: var(--heading); letter-spacing: -.015em; }
.cs-title .cs-facts { margin-left: auto; color: var(--muted); font-size: .88rem; }
.cs-tag { font-size: .8rem; font-weight: 600; padding: .15rem .65rem; border-radius: 6px;
  background: var(--panel); color: var(--muted); }
.cs-tag.ok { background: var(--ok-bg); color: var(--ok); }
.cs-tag.warn { background: var(--warn-bg); color: var(--warn); }
.cs-tag.bad { background: var(--bad-bg); color: var(--bad); }

/* ---- tables ---- */
.cs-box { border: 1px solid var(--border); border-radius: 9px; background: var(--card); overflow-x: auto; }
.cs-box-h { padding: .6rem .95rem; font-size: .9rem; font-weight: 600; color: var(--heading); }
.stApp table.cs-table { width: 100%; border-collapse: collapse; margin: 0; font-size: .87rem; color: var(--text); }
.stApp table.cs-table th { text-align: left; font-weight: 500; color: var(--muted);
  padding: .45rem .95rem; border: 0; }
.stApp table.cs-table td { padding: .55rem .95rem; border: 0; border-top: 1px solid var(--border);
  vertical-align: baseline; }
.stApp table.cs-table tr.is-current td { background: var(--tint); }
.cs-table .mono { font-family: "Fira Code", ui-monospace, Consolas, monospace; font-size: .8rem;
  font-variant-ligatures: none; overflow-wrap: anywhere; }
.cs-mod { font-weight: 600; color: var(--heading); }
.cs-note { display: block; font-size: .8rem; color: var(--muted); margin-top: .15rem; }
.cs-verdict { font-weight: 600; white-space: nowrap; color: var(--muted); }
.cs-verdict::before { content: ""; display: inline-block; width: .5rem; height: .5rem;
  border-radius: 50%; background: currentColor; margin-right: .5rem; }
.cs-verdict.ok { color: var(--ok); } .cs-verdict.warn { color: var(--warn); }
.cs-verdict.bad { color: var(--bad); }
.cs-trace { font-variant-numeric: tabular-nums; white-space: nowrap; }
.cs-trend { font-size: .8rem; margin-left: .45rem; }
.cs-improving { color: var(--ok); } .cs-regressed { color: var(--bad); }
.cs-stuck { color: var(--warn); } .cs-dim { color: var(--muted); }

/* ---- report ---- */
@REPORT { max-width: 1100px; }
@REPORT h1 { font-size: 1.5rem; } @REPORT h2 { font-size: 1.2rem; } @REPORT h3 { font-size: 1rem; }
@REPORT table { font-size: .87rem; }
@REPORT th, @REPORT td { border-color: var(--border); }
@REPORT blockquote { border-left-color: var(--border-strong); color: var(--muted); }

@media (prefers-reduced-motion: reduce) { .stApp * { transition: none !important; animation: none !important; } }
"""

for _name in ("top", "form", "strip", "tabs", "report"):
    _CSS = _CSS.replace(f"@{_name.upper()}", _scope(_name))


@lru_cache(maxsize=2)
def page_css(mode: str) -> str:
    """The palette for `mode` as CSS variables, then every rule that reads them."""
    tokens = "".join(f"--{name}:{value};" for name, value in palette(mode).items())
    return f":root{{{tokens}}}\n{_CSS}"


def style_tag(css: str) -> str:
    """CSS as one `<style>` block.

    Blank lines are dropped because Markdown ends an HTML block at one, which
    would print the rest of the stylesheet on the page as text.
    """
    return "<style>\n" + "\n".join(line for line in css.splitlines() if line.strip()) + "\n</style>"


def _esc(value: object) -> str:
    return _html.escape(str(value))


def md_escape(text: str) -> str:
    """`text` as literal Markdown, for widget labels: `__init__` must not turn bold."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|~:<>$])", r"\\\1", text)


def language_name(language: str) -> str:
    return LANGUAGE_NAMES.get(language, language.capitalize())


def plural(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else many or one + 's'}"


def duration(seconds: float) -> str:
    """`42 s`, `3 min 5 s`, `2 h 39 min`."""
    total = int(seconds)
    if total < 60:
        return f"{total} s"
    if total < 3600:
        return f"{total // 60} min {total % 60} s"
    return f"{total // 3600} h {total % 3600 // 60} min"


@lru_cache(maxsize=2)
def logo_img(width: int = 32) -> str:
    """The mark as an `<img>`, inlined as a data URI so it can sit in our own row.

    Cached because the page reruns twice a second while a migration is running.
    """
    if not LOGO.exists():
        return ""
    encoded = base64.b64encode(LOGO.read_bytes()).decode("ascii")
    return (
        f'<img class="cs-mark" style="width:{width}px" alt="" '
        f'src="data:image/png;base64,{encoded}">'
    )


def brand_html(run: str = "") -> str:
    """Mark, wordmark, and which run the page is showing."""
    note = f'<span class="cs-run">{_esc(run)}</span>' if run else ""
    return f'<div class="cs-brand">{logo_img()}<h1>CodeShift</h1>{note}</div>'


class ModuleState(NamedTuple):
    """What the page says about one module: a tone, the word for it, and whether
    it fails to type-check."""
    tone: str
    word: str
    type_errors: bool


def module_state(unit: Mapping[str, Any]) -> ModuleState:
    """Pipeline status until the differential run has had its say, then the verdict.

    The one place the dashboard decides this, so the strip, the table and the
    heading cannot disagree. A module that was never executed must not look like
    one that was, and one that does not compile must not look clean.
    """
    status = str(unit.get("status") or "pending")
    type_errors = bool(unit.get("type_errors"))
    if status not in JUDGED:
        return ModuleState("none", STATUS_LABEL.get(status, status.capitalize()), type_errors)
    slug = verdict(unit)
    tone = VERDICT_TONE.get(slug, "none")
    if tone == "ok" and not is_trustworthy(unit):
        tone = "warn"
    return ModuleState(tone, LABEL[slug].capitalize(), type_errors)


def summary_html(
    *, modules: int, verified: int, drifted: int, unverified: int, type_errors: int, elapsed: str
) -> str:
    """The run in one line. A count takes its colour only when it isn't zero."""
    def count(value: int, words: str, tone: str) -> str:
        cls = f"cs-count has-{tone}" if value else "cs-count"
        return f'<span class="{cls}"><b>{value}</b> {words}</span>'

    time_note = f'<span class="cs-count">{_esc(elapsed)}</span>' if elapsed else ""
    return (
        f'<div class="cs-summary"><span class="cs-h2">{plural(modules, "module")} '
        "in translation order</span>"
        + count(verified, "verified", "ok")
        + count(drifted, "drifted", "bad")
        + count(unverified, "not verified", "warn")
        + count(type_errors, "with type errors", "warn")
        + time_note
        + "</div>"
    )


def strip_css(states: list[ModuleState], current: int | None = None) -> str:
    """Colour each block of the strip by its module's state.

    The strip is a real radio group, so the blocks are only reachable by
    position. Block colour is always the verdict; type errors get a separate
    corner mark, because amber already means "not verified".
    """
    scope = _scope("strip")
    rules = []
    for index, state in enumerate(states):
        block = f'{scope} label[data-baseweb="radio"]:nth-of-type({index + 1})'
        word = state.word + (", does not type-check" if state.type_errors else "")
        style = f'--word:"{word}";'
        if state.tone == "bad":
            style += "--ink:var(--bad);--fill:var(--bad);"
        elif state.tone != "none":
            style += f"--ink:var(--{state.tone});--fill:var(--{state.tone}-bg);"
        if index == current:
            style += "--word:\"In progress\";border:2px solid var(--accent);"
        rules.append(f"{block}{{{style}}}")
        if state.type_errors:
            rules.append(
                f'{block}::before{{content:"";position:absolute;top:0;right:0;'
                "border:6px solid;border-color:var(--heading) var(--heading) transparent transparent;"
                "border-top-right-radius:4px;}"
            )
    if len(states) <= NAMED_BLOCKS:
        label = f'{scope} label[data-baseweb="radio"]'
        rules.append(
            f'{scope} [role="radiogroup"]{{grid-template-columns:repeat({len(states)},minmax(0,16rem));}}'
            f"{label}{{height:2.6rem;align-items:center;}}"
            f"{label}:nth-of-type(n) > div:last-child{{position:static;transform:none;opacity:1;"
            "box-shadow:none;border:0;background:none;"
            "overflow:hidden;}"
        )
        for index, state in enumerate(states):
            ink = {"bad": "bg", "none": "text"}.get(state.tone, state.tone)
            rules.append(
                f"{label}:nth-of-type({index + 1}) p,"
                f"{label}:nth-of-type({index + 1}) > div:last-child::after{{color:var(--{ink});}}"
            )
    return "\n".join(rules)


def module_title(module: str, state: ModuleState, facts: str) -> str:
    extra = '<span class="cs-tag warn">Does not type-check</span>' if state.type_errors else ""
    return (
        f'<div class="cs-title"><span class="cs-name">{_esc(module)}</span>'
        f'<span class="cs-tag {state.tone}">{_esc(state.word)}</span>{extra}'
        f'<span class="cs-facts">{_esc(facts)}</span></div>'
    )


def _outcomes(record: Mapping[str, Any]) -> tuple[str, str] | None:
    """Split a divergence's detail into what each side did.

    None when it can't be split cleanly — a long value is described rather than
    printed, and a value may itself contain ` target=`. The detail is then shown
    whole, since a wrong split would misreport what the code returned.
    """
    detail = str(record.get("detail") or "")
    returned = re.fullmatch(r"source=(.*) target=(.*)", detail, re.S)
    if returned and detail.count(" target=") == 1:
        return returned.group(1), returned.group(2)
    raised = re.fullmatch(r"source raised (\w+), target raised (\w+)", detail)
    if raised:
        return f"raised {raised.group(1)}", f"raised {raised.group(2)}"
    one = re.fullmatch(
        r"source ok=(True|False), target ok=(True|False) "
        r"\(source_error=(.*), target_error=(.*)\)", detail, re.S,
    )
    if one:
        source_ok, target_ok, source_error, target_error = one.groups()
        return (
            "returned a value" if source_ok == "True" else f"raised {source_error}",
            "returned a value" if target_ok == "True" else f"raised {target_error}",
        )
    return None


def mismatch_table(
    divergences: list[dict], source: str, target: str, limit: int = 10
) -> str:
    """The calls that gave different results, one row each."""
    rows = []
    for record in divergences[:limit]:
        call = _esc(render_call(record, lambda args: ", ".join(repr(a) for a in args or [])))
        sides = _outcomes(record)
        if sides:
            cells = "".join(f'<td class="mono">{_esc(side)}</td>' for side in sides)
        else:
            cells = f'<td class="mono" colspan="2">{_esc(record.get("detail") or "")}</td>'
        rows.append(f'<tr><td class="mono">{call}</td>{cells}</tr>')
    more = f", first {limit} shown" if len(divergences) > limit else ""
    return (
        f'<div class="cs-box"><div class="cs-box-h">'
        f'{plural(len(divergences), "call")} gave different results{more}</div>'
        f'<table class="cs-table"><tr><th>Call</th><th>{_esc(source)}</th><th>{_esc(target)}</th></tr>'
        f'{"".join(rows)}</table></div>'
    )


def trace_html(values: list[int]) -> str:
    """The retry trace, with the last transition named and coloured.

    This is the one number on the page worth staring at: counts that never move
    mean the loop is feeding nothing back, and counts that fall then rise mean
    it is oscillating between fixing types and fixing behaviour.
    """
    if not values:
        return '<span class="cs-dim">-</span>'
    seq = " &rarr; ".join(str(v) for v in values)
    if len(values) < 2:
        return f'<span class="cs-trace">{seq}</span>'
    if values[-1] == values[-2]:
        # 0 -> 0 has nothing left to fix, so it is not stuck.
        if values[-1] == 0:
            return f'<span class="cs-trace">{seq}</span>'
        word = "stuck"
    else:
        word = "improving" if values[-1] < values[-2] else "regressed"
    return f'<span class="cs-trace">{seq}</span><span class="cs-trend cs-{word}">{word}</span>'


def module_row(
    *,
    module: str,
    state: ModuleState,
    attempts: int,
    checked: int,
    type_errors: list[int],
    divergences: list[int],
    notes: list[str],
    is_current: bool,
) -> str:
    """One module's row in the All modules table."""
    note_html = "".join(f'<span class="cs-note">{_esc(n)}</span>' for n in notes)
    return (
        f'<tr{" class=\"is-current\"" if is_current else ""}>'
        f'<td><span class="cs-mod">{_esc(module)}</span>{note_html}</td>'
        f'<td><span class="cs-verdict {state.tone}">{_esc(state.word)}</span></td>'
        f"<td>{attempts}</td><td>{checked}</td>"
        f"<td>{trace_html(type_errors)}</td><td>{trace_html(divergences)}</td></tr>"
    )


def module_table(rows: list[str]) -> str:
    heads = ("Module", "Verdict", "Attempts", "Functions checked", "Type errors", "Mismatches")
    return (
        '<div class="cs-box"><table class="cs-table"><tr>'
        + "".join(f"<th>{h}</th>" for h in heads)
        + f'</tr>{"".join(rows)}</table></div>'
    )
