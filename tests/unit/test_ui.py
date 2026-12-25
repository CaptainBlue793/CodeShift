"""Dashboard tests: the history fold, the diff view, and headless page renders."""
import pytest

from ui import appearance
from ui.diffview import align, changed_rows, definition_lines, to_html, whitespace_only
from ui.history import counts, record_history, trace, trend
from ui.runner import RunHandle


@pytest.fixture(autouse=True)
def _own_appearance(tmp_path, monkeypatch):
    """Page tests must neither read nor overwrite the developer's saved choice."""
    monkeypatch.setattr(appearance, "STORE", tmp_path / "appearance")


def _snapshot(attempts, type_errors=0, divergences=0, module="utils"):
    return {
        "files": {
            module: {
                "attempts": attempts,
                "type_errors": [{"code": "TS1"}] * type_errors,
                "divergences": [{"function": "f"}] * divergences,
            }
        }
    }


# ------------------------------------------------------------------- history

def test_one_attempt_refines_a_single_row():
    """The translator, type oracle and differential run each emit a snapshot for
    the same attempt; they must not become three rows."""
    history: dict = {}
    record_history(history, _snapshot(1))                       # translator
    record_history(history, _snapshot(1, type_errors=1))        # type oracle
    record_history(history, _snapshot(1, type_errors=1, divergences=4))

    assert list(history["utils"]) == [1]
    assert history["utils"][1] == {"type_errors": 1, "divergences": 4, "rejected": None}


def test_trace_renders_the_observed_oscillation():
    history: dict = {}
    for attempt, errors in enumerate([1, 0, 1], start=1):
        record_history(history, _snapshot(attempt, type_errors=errors))

    assert counts(history["utils"], "type_errors") == [1, 0, 1]
    assert trace(history["utils"], "type_errors") == "1 → 0 → 1"


@pytest.mark.parametrize(
    "sequence, expected",
    [([1], ""), ([1, 1], "stuck"), ([1, 0], "improving"), ([0, 1], "regressed")],
)
def test_trend_labels_the_last_transition(sequence, expected):
    history: dict = {}
    for attempt, errors in enumerate(sequence, start=1):
        record_history(history, _snapshot(attempt, type_errors=errors))

    assert expected in trend(history["utils"], "type_errors")


def test_untranslated_modules_are_skipped():
    history: dict = {}
    record_history(history, _snapshot(0))
    assert history == {}


# ------------------------------------------------------------------ diffview

def test_identical_versions_highlight_nothing():
    """The calm case: a module that shipped what it first produced."""
    code = "export function add(a: number, b: number): number {\n  return a + b;\n}\n"
    rows = align(code, code)

    assert changed_rows(rows) == 0
    assert all(r.left == r.right for r in rows)
    assert "cs-chg" not in to_html(rows, "left")


def test_changed_line_is_marked_on_both_sides():
    before = "export function add(a: number, b: number) {\n  return a - b;\n}\n"
    after = "export function add(a: number, b: number) {\n  return a + b;\n}\n"
    rows = align(before, after)

    assert changed_rows(rows) == 1
    changed = next(r for r in rows if r.changed)
    assert changed.left is not None and changed.right is not None  # both sides real
    assert changed.left.strip() == "return a - b;"
    assert changed.right.strip() == "return a + b;"


def test_sides_stay_in_step_when_a_line_is_added():
    """Without padding the columns drift apart after the first insertion and the
    reader has to re-find their place on every change."""
    rows = align("a\nb\n", "a\nNEW\nb\n")

    assert len(rows) == 3
    assert [r.left for r in rows] == ["a", None, "b"]
    assert [r.right for r in rows] == ["a", "NEW", "b"]


def test_padding_rows_are_not_numbered_as_code():
    """Line numbers must count real lines, or they stop matching the file."""
    html = to_html(align("a\nb\n", "a\nNEW\nb\n"), "left")
    assert html.count("cs-pad") == 1
    assert ">1<" in html and ">2<" in html and ">3<" not in html


def test_whitespace_only_change_is_recognised():
    """A run with no retries still passes through the formatter."""
    assert whitespace_only("function f(){return 1;}", "function f() {\n  return 1;\n}")
    assert not whitespace_only("return a + b;", "return a - b;")


def test_code_is_escaped_not_injected():
    rows = align("const x = a < b && c > d;", "const x = a < b;")
    html = to_html(rows, "left")
    assert "&lt; b &amp;&amp; c &gt;" in html
    assert "<b" not in html


# -------------------------------------------------------------------- runner

def test_drain_records_terminal_events_on_the_handle():
    handle = RunHandle()
    handle.events.put(("state", {"a": 1}))
    handle.events.put(("error", "boom"))
    handle.events.put(("done", None))

    snapshots = handle.drain()

    assert snapshots == [{"a": 1}]      # only state is returned
    assert handle.error == "boom"
    assert handle.finished
    assert handle.drain() == []         # queue is consumed


# --------------------------------------------------------------- page render

@pytest.mark.parametrize("mode", ["light", "dark"])
def test_page_renders_without_exception(mode):
    """Catches import errors and unsupported Streamlit APIs, which a plain HTTP
    check cannot — the script only executes once a client connects.

    Streamlit starts in the other mode here, so this also checks that a first
    visit ends up in the saved mode without anything being clicked."""
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    from ui.palette import palette, streamlit_theme

    other = "dark" if mode == "light" else "light"
    for name, value in streamlit_theme(other).items():
        st._config.set_option(f"theme.{name}", value)
    appearance.save_preference(mode)
    app = AppTest.from_file("ui/app.py", default_timeout=30)
    app.run()

    assert not app.exception, app.exception
    page = _page(app)
    assert "<h1>CodeShift</h1>" in page
    assert f"--bg:{palette(mode)['bg']}" in page
    # With no run to show, the page opens on the form that starts one.
    assert "Run migration" in [button.label for button in app.button]


def test_the_switch_saves_the_choice_and_loses_nothing_else():
    """Changing the theme takes a second run of the page, which must not send the
    reader back to the first module, the first tab, or the default comparison."""
    appearance.save_preference("dark")
    app = _render_with({
        name: _unit(module=name, translated_code="x", source_code="x") for name in "abc"
    })
    app.radio(key="strip").set_value("b").run()
    app.toggle(key="show_formatter").set_value(True).run()
    app.radio(key="view").set_value("Report").run()
    app.radio(key="appearance").set_value("Light").run()

    assert not app.exception, app.exception
    assert appearance.preference() == "light"
    assert app.radio(key="view").value == "Report"
    app.radio(key="view").set_value("Compare").run()
    assert _shown(app) == "b"
    assert app.toggle(key="show_formatter").value is True


def test_the_mark_and_the_wordmark_share_one_row():
    """Side by side, not stacked — which is only possible if both are emitted
    in a single block."""
    from ui.theme import brand_html

    brand = brand_html("ledger_app, Python to TypeScript")
    assert brand.index("<img") < brand.index("<h1>") < brand.index("ledger_app")
    assert "data:image/png;base64," in brand


def _unit(**fields):
    return {"module": "m", "status": "idiomatic", "attempts": 1, "divergences": [],
            "type_errors": [], "verified_functions": ["f"], "unverified": [], **fields}


def _page(app):
    return "".join(block.value for block in app.markdown)


def _render_with(files: dict, **extra):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file("ui/app.py", default_timeout=30)
    app.session_state["snapshot"] = {
        "translation_order": list(files), "files": files,
        "source_lang": "python", "target_lang": "typescript",
        **extra,
    }
    app.run()
    assert not app.exception, app.exception
    return app


def _metric(app, words: str) -> str:
    """Read one count from the summary line above the strip.

    The line is custom HTML, so there is no widget to query — the value is
    pulled back out of the rendered markup."""
    import re

    pattern = re.compile(r"<b>(\d+)</b> " + re.escape(words) + "</span>")
    for block in app.markdown:
        found = pattern.search(block.value)
        if found:
            return found.group(1)
    raise AssertionError(f"no {words!r} count on the page")


def test_dashboard_does_not_count_an_untested_module_as_verified():
    """The page's own copy of the silent pass: 0 divergences read as clean."""
    app = _render_with({"models": {
        "module": "models", "status": "idiomatic", "attempts": 1,
        "divergences": [], "type_errors": [], "verified_functions": [],
        "unverified": [{"name": "User", "reason": "class"}],
    }})

    assert _metric(app, "verified") == "0"
    assert _metric(app, "not verified") == "1"


def test_dashboard_counts_a_genuinely_checked_module():
    app = _render_with({"utils": {
        "module": "utils", "status": "idiomatic", "attempts": 1,
        "divergences": [], "type_errors": [], "verified_functions": ["slugify"],
        "unverified": [],
    }})

    assert _metric(app, "verified") == "1"
    assert _metric(app, "not verified") == "0"


# ----------------------------------------------------------------- comparison
# Compare opens on the source beside the file on disk. A toggle swaps in what
# the model emitted beside the file on disk, so the highlighting is then the
# formatter's contribution. That is only recoverable because `idiom` records the
# code before formatting - `translated_code` is re-read from the file.

def _compare(emitted, on_disk, attempts=1, first=None):
    return _render_with({"utils": {
        "module": "utils", "path": "utils.py", "status": "idiomatic",
        "attempts": attempts, "source_code": "def slugify(text):\n    return text\n",
        "pre_format_code": emitted, "translated_code": on_disk,
        "first_code": first, "target_path": "utils.ts",
        "divergences": [], "type_errors": [], "verified_functions": ["slugify"],
        "unverified": [],
    }})


def _captions(app):
    return " ".join(c.value for c in app.caption)


def test_a_module_still_being_checked_is_not_called_shipped():
    unit = _unit(attempts=2, first_code="a", translated_code="b", pre_format_code="b",
                 source_code="a")
    assert "Shipped after 2 attempts" in _captions(_render_with({"m": unit}))
    captions = _captions(_render_with({"m": {**unit, "status": "translated"}}))
    assert "Shipped" not in captions
    assert "So far 2 attempts" in captions


def test_compare_opens_on_source_beside_the_file_on_disk():
    page = _page(_compare("const a=1;", "const a = 1;"))

    # Match the rendered attribute, not the bare class name — the stylesheet on
    # the same page mentions the class too.
    assert page.count('class="cs-pane-h"') == 2
    assert "<b>Python</b><span>utils.py</span>" in page
    assert "<b>TypeScript</b><span>utils.ts</span>" in page
    assert 'class="cs-chg-' not in page


def test_the_toggle_shows_what_the_formatter_changed():
    app = _compare("const a=1;", "const a = 1;")
    app.toggle(key="show_formatter").set_value(True).run()
    page = _page(app)

    assert not app.exception, app.exception
    assert page.count('class="cs-pane-h"') == 2
    assert "as the model wrote it" in page and "on disk, utils.ts" in page
    assert 'class="cs-chg-left"' in page and 'class="cs-chg-right"' in page


def test_the_source_pane_uses_the_same_renderer_as_the_target_pane():
    """The complaint this fixes: `st.code` gave the source a different typeface
    and size from the pane beside it, so the columns would not line up."""
    code = "export function slugify(text: string) {\n  return text;\n}\n"
    assert _page(_compare(code, code)).count('class="cs-diff"') == 2


def test_untouched_file_says_the_formatter_changed_nothing():
    code = "export function slugify(text: string) {\n  return text;\n}\n"
    assert "byte-for-byte" in _captions(_compare(code, code))


def test_formatting_only_difference_is_named_as_the_formatter():
    app = _compare(
        "export function slugify(text: string){return text;}",
        "export function slugify(text: string) {\n  return text;\n}\n",
    )
    assert "formatter's work only" in _captions(app)


def test_a_real_code_difference_between_panes_is_reported():
    app = _compare(
        "export function slugify(text: string) {\n  return text.split(/\\s+/);\n}\n",
        "export function slugify(text: string) {\n  return text.split(/[\\s\\x1c]+/);\n}\n",
    )
    captions = _captions(app)
    assert "1 line differs" in captions
    assert "what the model emitted" in captions


def test_the_retry_count_is_still_reported_without_a_column():
    """The retry loop lost its pane, not its visibility - it is the project's
    core diagnostic and must not quietly disappear from this tab."""
    app = _compare(
        "export function f() { return 1; }",
        "export function f() {\n  return 1;\n}\n",
        attempts=3,
        first="export function f() { return 2; }",
    )
    captions = _captions(app)
    assert "3 attempts" in captions
    assert "first attempt" in captions


def test_missing_pre_format_code_does_not_break_the_view():
    """Snapshots predating the field, and modules that never reached `idiom`,
    must still render rather than blanking the tab."""
    app = _render_with({"utils": {
        "module": "utils", "path": "utils.py", "status": "idiomatic", "attempts": 1,
        "source_code": "def slugify(text):\n    return text\n",
        "translated_code": "export function slugify(t: string) { return t; }",
        "divergences": [], "type_errors": [], "verified_functions": ["slugify"],
        "unverified": [],
    }})
    assert "byte-for-byte" in _captions(app)


# ------------------------------------------------------------------- theming

def test_trace_names_the_last_transition():
    """The retry trace is the page's most diagnostic element; its label has to
    match what the numbers actually did."""
    from ui.theme import trace_html

    assert "improving" in trace_html([1, 0])
    assert "regressed" in trace_html([0, 1])
    assert "stuck" in trace_html([1, 1])
    assert "1 &rarr; 0 &rarr; 1" in trace_html([1, 0, 1])
    # One attempt has no transition to label, and none has nothing to show.
    assert "improving" not in trace_html([1])
    assert trace_html([]) == '<span class="cs-dim">-</span>'


@pytest.mark.parametrize("unit, tone, word", [
    (_unit(), "ok", "Verified"),
    (_unit(divergences=[{"function": "f"}], status="failed"), "bad", "Drift"),
    (_unit(unverified=[{"name": "g", "reason": "class"}]), "warn", "Partial"),
    (_unit(verified_functions=[], unverified=[{"name": "g", "reason": "class"}]),
     "warn", "Not verified"),
    (_unit(verified_functions=[]), "none", "Nothing to run"),
    (_unit(status="translated"), "none", "Checking"),
    (_unit(status="pending", verified_functions=[]), "none", "Waiting"),
    # Matched on every input it was given, but it does not compile.
    (_unit(type_errors=[{"code": "TS1"}]), "warn", "Verified"),
])
def test_only_a_module_that_earned_it_is_green(unit, tone, word):
    from ui.theme import module_state

    state = module_state(unit)
    assert (state.tone, state.word) == (tone, word)


def test_the_strip_marks_type_errors_apart_from_the_verdict():
    from ui.theme import ModuleState, strip_css

    clean = strip_css([ModuleState("ok", "Verified", False)])
    broken = strip_css([ModuleState("bad", "Drift", True)])

    assert "var(--ok)" in clean and "::before" not in clean
    assert "var(--bad)" in broken and "var(--warn)" not in broken
    assert "::before" in broken and "does not type-check" in broken


def test_module_names_and_notes_are_escaped_not_injected():
    """Rows are raw HTML, and a module name reaches them from the filesystem."""
    from ui.theme import ModuleState, brand_html, module_row, module_title

    state = ModuleState("ok", "Verified", False)
    row = module_row(
        module="<img src=x>", state=state, attempts=0, checked=0, type_errors=[],
        divergences=[], notes=["<script>"], is_current=False,
    )
    assert "&lt;img src=x&gt;" in row and "<img" not in row
    assert "&lt;script&gt;" in row and "<script>" not in row
    assert "<i>" not in module_title("<i>", state, "<i>") + brand_html("<i>")


def test_a_module_name_is_not_read_as_markdown():
    """Widget labels are Markdown, where `pkg.__init__` would lose its underscores."""
    from ui.theme import md_escape

    assert md_escape("pkg.__init__") == r"pkg\.\_\_init\_\_"


def test_every_module_is_in_the_strip_and_the_table_in_order():
    app = _render_with({
        "models": _unit(module="models"),
        "utils": _unit(module="utils", status="pending", attempts=0),
    })
    assert app.radio(key="strip").options == ["models", "utils"]
    app.radio(key="view").set_value("All modules").run()
    page = _page(app)
    assert page.index('class="cs-mod">models') < page.index('class="cs-mod">utils')


def test_a_cycle_is_surfaced_on_the_page():
    """The report warns about cycles; the page must not be quieter than it."""
    app = _render_with(
        {"a": {"module": "a", "status": "pending", "attempts": 0, "divergences": [],
               "type_errors": [], "verified_functions": [], "unverified": []}},
        cycles=[["a", "b"]],
    )
    assert any("Circular imports" in w.value for w in app.warning)


def test_the_logo_the_page_uses_actually_exists():
    """The page renders the mark only `if LOGO.exists()`, so a moved or renamed
    file would silently produce a logo-less header rather than an error.

    Imported from `theme`, not `app` - importing `app` executes the page."""
    from ui.theme import LOGO

    assert LOGO.exists(), f"dashboard logo missing at {LOGO}"
    assert LOGO.stat().st_size > 0


# ------------------------------------------------------ syntax highlighting

def test_both_languages_are_highlighted():
    from ui.diffview import highlight_lines

    py = highlight_lines(["def f(x):", "    return x"], "python")
    ts = highlight_lines(["export function f(a: string) {", "  return a;"], "typescript")

    assert any('class="k"' in line for line in py)          # keyword tokens
    assert any("<span" in line for line in ts)


def test_a_multiline_string_does_not_break_line_alignment():
    """The reason the whole block is lexed at once: a line inside a docstring
    is only recognisable with the lines around it. Splitting afterwards is safe
    because Pygments closes and reopens its spans at every newline."""
    from ui.diffview import highlight_lines

    lines = ['def f():', '    """doc', '    spans', '    lines"""', '    return 1']
    rendered = highlight_lines(lines, "python")

    assert len(rendered) == len(lines)                      # rows stay in step
    for line in rendered:
        assert line.count("<span") == line.count("</span>")  # each row balanced


def test_an_unknown_language_falls_back_to_plain_text():
    """A new target language should render unhighlighted, not fail."""
    from ui.diffview import highlight_lines

    assert highlight_lines(["a < b"], "klingon") == ["a &lt; b"]
    assert highlight_lines(["a < b"], None) == ["a &lt; b"]


def test_highlighted_code_is_still_escaped():
    """Source text reaches the page as raw HTML either way — the highlighter
    must not become a way around the escaping."""
    from ui.diffview import highlight_lines

    rendered = highlight_lines(['x = "<img src=x>"'], "python")[0]
    assert "&lt;img src=x&gt;" in rendered
    assert "<img" not in rendered


def test_each_mode_gets_its_own_syntax_colours():
    from ui.diffview import code_css
    from ui.palette import palette

    for mode in ("light", "dark"):
        css = code_css(mode)
        assert ".cs-diff .k " in css          # Pygments rules, scoped to the panes
        assert palette(mode)["syn-keyword"].lower() in css.lower()


def test_a_blank_line_cannot_end_the_stylesheet_early():
    """Markdown closes an HTML block at a blank line, and the rest of the CSS
    would then be printed on the page."""
    from ui.diffview import code_css
    from ui.theme import page_css, style_tag

    assert "\n\n" not in style_tag(page_css("dark") + code_css("dark"))


# ------------------------------------------------------------------ mismatches

def test_a_mismatch_shows_what_each_side_did():
    from ui.theme import mismatch_table

    table = mismatch_table([
        {"function": "slugify", "args": ["W"], "detail": "source='w' target=''"},
        {"function": "code", "args": [], "detail": "source ok=False, target ok=True "
                                                   "(source_error=ValueError, target_error=None)"},
    ], "Python", "TypeScript")

    assert "2 calls gave different results" in table
    assert "slugify(&#x27;W&#x27;)" in table and "&#x27;w&#x27;" in table
    assert "raised ValueError" in table and "returned a value" in table


def test_a_mismatch_that_cannot_be_split_is_shown_whole():
    """A returned string may itself contain ` target=`, and a wrong split would
    misreport what the code returned."""
    from ui.theme import mismatch_table

    detail = "source='a target=b' target='c'"
    table = mismatch_table([{"function": "f", "args": [], "detail": detail}], "A", "B")
    assert 'colspan="2"' in table and "a target=b" in table


PY = """class A:
    def total(self):
        return total(1)

class B:
    def total(self):
        return 2

def total(x):
    return x
"""


TS = """export class A {
  constructor(private n: number) {}
  total(): number {
    return total(1);
  }
}
export class B {
  total(): number { return 2; }
}
export async function total(x: number) {
  return x;
}
export const toSlug = (s: string) => s;
"""


@pytest.mark.parametrize("code, name, line", [
    (PY, "total", 9), (PY, "A.total", 2), (PY, "B.total", 6),
    (TS, "total", 10), (TS, "A.total", 3), (TS, "B.total", 8),
    (TS, "A.__init__", 2), (TS, "toSlug", 13),
])
def test_a_differing_function_is_found_where_it_is_defined(code, name, line):
    assert definition_lines(code, [name]) == {line}


def test_a_function_that_is_not_in_the_code_marks_nothing():
    assert definition_lines(PY, ["missing", "Nope.total", "", "a(b"]) == set()
    assert definition_lines("", ["total"]) == set()


# ------------------------------------------------------------------- selection

class _LiveRun:
    """A run that reports each module in turn and then ends, so the page's
    refresh loop ends with it."""
    finished, error = False, None

    def __init__(self, *modules):
        self.left = list(modules)

    @property
    def running(self):
        return bool(self.left)

    def drain(self):
        if not self.left:
            self.finished = True
            return []
        return [_live_snapshot(self.left.pop(0))]


def _live_snapshot(current):
    return {
        "translation_order": ["a", "b", "c"], "current": current,
        "files": {name: _unit(module=name, status="pending") for name in "abc"},
    }


def _shown(app) -> str:
    import re

    return re.findall(r'class="cs-name">([^<]*)<', _page(app))[-1]


@pytest.mark.parametrize("picked, shown", [(None, "b"), ("c", "c")])
def test_the_selection_follows_the_run_until_someone_picks(picked, shown):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file("ui/app.py", default_timeout=30)
    app.session_state["snapshot"] = _live_snapshot("a")
    app.run()
    if picked:
        app.radio(key="strip").set_value(picked).run()
    app.session_state["handle"] = _LiveRun("a", "b")
    app.run()

    assert not app.exception, app.exception
    assert _shown(app) == shown


def test_a_selection_from_the_last_run_falls_back_to_the_first_module():
    app = _render_with({"a": _unit(module="a"), "b": _unit(module="b")})
    app.radio(key="strip").set_value("b").run()
    app.session_state["snapshot"] = {
        "translation_order": ["x", "y"],
        "files": {"x": _unit(module="x"), "y": _unit(module="y")},
    }
    app.run()

    assert not app.exception, app.exception
    assert _shown(app) == "x" and not app.session_state["picked"]
