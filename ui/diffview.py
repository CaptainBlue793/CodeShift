"""Line-aligned comparison of two versions of the same translated file.

Kept separate from `app.py` and free of any `st.*` call so the alignment can be
tested without rendering a page.

The two sides are padded to the same length so row *n* on the left and row *n*
on the right describe the same place in the file. Without that the columns drift
apart after the first inserted line and the reader has to re-find their place on
every change.

Highlighting marks changed lines only. Two files that agree produce no
highlighting at all, which is the signal: a clean module should look calm.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Collection, Iterable, Literal, Optional

from pygments import highlight as _highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

from ui.codetheme import style_for

Side = Literal["left", "right"]


@dataclass(frozen=True)
class Row:
    """One visual line of the comparison. `None` is padding, not an empty line."""
    left: Optional[str]
    right: Optional[str]
    changed: bool


def align(before: str, after: str) -> list[Row]:
    """Pair up the lines of two versions, padding so both sides stay in step."""
    left_lines = before.splitlines()
    right_lines = after.splitlines()
    rows: list[Row] = []

    for tag, i1, i2, j1, j2 in SequenceMatcher(None, left_lines, right_lines).get_opcodes():
        if tag == "equal":
            rows += [Row(left_lines[i], right_lines[j], False)
                     for i, j in zip(range(i1, i2), range(j1, j2))]
            continue
        # replace/delete/insert all become "these lines differ", padded to the
        # longer side. Distinguishing them further would buy nothing here: the
        # reader wants "look at this line", not the edit-script verb.
        left_block = left_lines[i1:i2]
        right_block = right_lines[j1:j2]
        for k in range(max(len(left_block), len(right_block))):
            rows.append(Row(
                left_block[k] if k < len(left_block) else None,
                right_block[k] if k < len(right_block) else None,
                True,
            ))
    return rows


def changed_rows(rows: list[Row]) -> int:
    return sum(1 for r in rows if r.changed)


def whitespace_only(before: str, after: str) -> bool:
    """True when the two differ by nothing but whitespace.

    Deliberately narrow. A run with no retries still goes through the formatter,
    so its "first attempt" and "shipped" versions differ by indentation and line
    breaks alone — worth saying plainly rather than lighting up every line as if
    something had been fixed. Anything beyond whitespace (a changed quote, an
    added semicolon) counts as a real difference: over-reporting a change is a
    smaller sin here than hiding one.
    """
    return "".join(before.split()) == "".join(after.split())


#: Every pane renders through this one block, so the columns share a font, a
#: size and a baseline. Colours are the page's CSS variables; only the token
#: colours below come from Pygments.
_PANE_CSS = """
.cs-pane { border: 1px solid var(--border); border-radius: 9px; overflow: hidden;
           background: var(--card); }
.cs-pane-h { display: flex; align-items: center; gap: .55rem; padding: .5rem .85rem;
             font-size: .82rem; border-bottom: 1px solid var(--border);
             background: var(--panel); color: var(--muted); }
.cs-pane-h b { color: var(--heading); font-weight: 600; }
.cs-dot { width: .6rem; height: .6rem; border-radius: 2px; flex: none; }
.cs-dot-source { background: var(--source); }
.cs-dot-target { background: var(--target); }
/* Ligatures off: `->` and `<=` have to show as typed in a tool for comparing code. */
.cs-diff { font-family: "Fira Code", ui-monospace, Consolas, monospace;
           font-variant-ligatures: none; font-size: .8rem; line-height: 1.65; tab-size: 4;
           overflow: auto; max-height: 50vh; padding: .5rem 0; color: var(--text); }
/* As wide as the longest line, so a highlight still covers a line scrolled sideways. */
.cs-lines { width: max-content; min-width: 100%; }
.cs-lines > div { white-space: pre; padding-right: .8rem; }
.cs-num { display: inline-block; width: 2.6rem; margin-right: .95rem; text-align: right;
          user-select: none; color: var(--muted); }
.cs-chg-left  { background: var(--bad-bg); }
.cs-chg-right { background: var(--ok-bg); }
.cs-def       { background: var(--bad-bg); box-shadow: inset 3px 0 0 var(--bad); }
.cs-pad       { background: var(--panel); }
"""


@lru_cache(maxsize=2)
def code_css(mode: str) -> str:
    """The pane styles plus `mode`'s syntax colours, injected once per page.

    Pygments' own class names (`.k`, `.nf`, `.s2`) are scoped to the panes so
    they cannot leak into the rest of the page.
    """
    formatter = HtmlFormatter(style=style_for(mode))
    tokens = "\n".join(
        line for line in formatter.get_style_defs(".cs-diff").splitlines()
        if line.startswith(".cs-diff .")
    )
    return _PANE_CSS + tokens


#: Only top-level functions are run on their own, so an indented match is a
#: method or a nested helper that happens to share the name.
_FUNCTION = r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:def|function|const|let)\s+{}(?![\w$])"
_METHOD = (
    r"^\s+(?:(?:public|private|protected|static|override|async|get|set|def)\s+)*"
    # A body, or a signature carried onto the next line; a plain call has neither.
    r"{}\s*(?:<[^>]*>)?\((?:.*\).*{{|.*[(,:{{]\s*$)"
)
_CLASS = r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+{}(?![\w$])"


def _find(lines: list[str], pattern: str, name: str, start: int = 0) -> Optional[int]:
    regex = re.compile(pattern.format(re.escape(name)))
    return next((i for i in range(start, len(lines)) if regex.search(lines[i])), None)


def definition_lines(code: str, names: Iterable[str]) -> set[int]:
    """1-based lines where `names` are defined; a name that isn't found is skipped.

    The differential run knows *which* callable differed, not which line made it
    differ, so the definition is the most precise thing that can be pointed at.
    `Class.method` is looked up after its class, because two classes in one
    module may share a method name.
    """
    lines = code.splitlines()
    found: set[int] = set()
    for name in names:
        owner, _, member = name.rpartition(".")
        if owner:
            at = _find(lines, _CLASS, owner)
            if at is not None:
                members = ("__init__", "constructor") if member == "__init__" else (member,)
                hits = [_find(lines, _METHOD, m, at + 1) for m in members]
                at = next((h for h in hits if h is not None), at)
        else:
            at = _find(lines, _FUNCTION, member)
        if at is not None:
            found.add(at + 1)
    return found


def highlight_lines(lines: list[str], language: Optional[str]) -> list[str]:
    """Syntax-highlight `lines`, returning one HTML fragment per input line.

    Highlighting the whole block at once and splitting afterwards is what keeps
    it correct: a lexer needs the surrounding context to know that a line is
    inside a docstring or a block comment, which a line-at-a-time pass cannot
    see. Pygments closes and reopens its spans at every newline, so each
    fragment is independently balanced and safe to drop into its own row.

    Falls back to escaped plain text for an unknown language, so a new target
    language renders unhighlighted rather than failing.
    """
    if not lines:
        return []
    escaped = [html.escape(line) for line in lines]
    if not language:
        return escaped
    try:
        lexer = get_lexer_by_name(language)
    except ClassNotFound:
        return escaped

    rendered = _highlight(
        "\n".join(lines), lexer, HtmlFormatter(nowrap=True)
    ).split("\n")
    # Pygments appends a trailing newline; anything shorter than the input means
    # an assumption broke, and plain text is better than misaligned rows.
    return rendered[: len(lines)] if len(rendered) >= len(lines) else escaped


def plain_html(
    code: str, language: Optional[str] = None, marked: Collection[int] = frozenset()
) -> str:
    """One pane with no comparison, typeset exactly like `to_html`.

    `marked` is the 1-based line numbers to point the reader at.
    """
    rows = [Row(line, line, False) for line in code.splitlines()]
    return to_html(rows, "left", language, marked)


def pane(label: str, detail: str, body: str, side: Literal["source", "target"]) -> str:
    """Wrap rendered code in a titled, bordered box."""
    note = f"<span>{html.escape(detail)}</span>" if detail else ""
    return (
        f'<div class="cs-pane"><div class="cs-pane-h">'
        f'<span class="cs-dot cs-dot-{side}"></span>'
        f"<b>{html.escape(label)}</b>{note}</div>{body}</div>"
    )


def to_html(
    rows: list[Row],
    side: Side,
    language: Optional[str] = None,
    marked: Collection[int] = frozenset(),
) -> str:
    """Render one column. Changed lines are tinted; padding is inert.

    Returns the markup only; the caller injects `code_css` once for the page.
    """
    texts = [row.left if side == "left" else row.right for row in rows]
    # Padding rows are not part of the file, so they are held out of the lexer
    # and put back afterwards — feeding them in would shift every line.
    rendered = iter(highlight_lines([t for t in texts if t is not None], language))

    out = ['<div class="cs-diff"><div class="cs-lines">']
    number = 0
    for row, text in zip(rows, texts):
        if text is None:
            out.append('<div class="cs-pad"><span class="cs-num"></span>&nbsp;</div>')
            continue
        number += 1
        cls = f"cs-chg-{side}" if row.changed else "cs-def" if number in marked else ""
        body = next(rendered) or "&nbsp;"
        out.append(
            f'<div class="{cls}"><span class="cs-num">{number}</span>{body}</div>'
        )
    out.append("</div></div>")
    return "".join(out)
