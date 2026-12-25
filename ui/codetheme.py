"""Tokyo Night and Tokyo Night Day as Pygments styles, for the code panes.

Pygments ships neither, so they are built here from `ui.palette`. Both modes
share one token map: the roles are the same and only the colours differ.
"""
from __future__ import annotations

from functools import lru_cache

from pygments.style import Style
from pygments.token import (
    Comment,
    Error,
    Generic,
    Keyword,
    Literal,
    Name,
    Number,
    Operator,
    Punctuation,
    String,
    Text,
    Token,
)

from ui.palette import palette

STYLE_NAMES = {"dark": "tokyo-night", "light": "tokyo-night-day"}


@lru_cache(maxsize=2)
def style_for(mode: str) -> type[Style]:
    """The Pygments style for `mode`."""
    p = palette(mode)
    text, comment = p["text"], p["syn-comment"]
    keyword, function, type_ = p["syn-keyword"], p["syn-function"], p["syn-type"]
    string, escape, number = p["syn-string"], p["syn-escape"], p["syn-number"]

    class TokyoNight(Style):
        name = STYLE_NAMES[mode]
        background_color = p["card"]
        highlight_color = p["panel"]
        line_number_color = p["muted"]

        styles = {
            Token: text,
            Text: text,
            Text.Whitespace: comment,

            Comment: f"italic {comment}",
            Comment.Preproc: keyword,
            Comment.Special: f"italic {p['bad']}",

            Keyword: keyword,
            Keyword.Constant: number,
            Keyword.Declaration: keyword,
            Keyword.Namespace: keyword,
            Keyword.Reserved: keyword,
            Keyword.Type: type_,

            Name: text,
            Name.Attribute: function,
            Name.Builtin: type_,
            Name.Builtin.Pseudo: number,
            Name.Class: type_,
            Name.Constant: number,
            Name.Decorator: function,
            Name.Entity: number,
            Name.Exception: type_,
            Name.Function: function,
            Name.Function.Magic: function,
            Name.Label: function,
            Name.Namespace: text,
            Name.Other: text,
            Name.Tag: keyword,
            Name.Variable: text,
            Name.Variable.Magic: number,

            Literal: number,
            String: string,
            String.Doc: f"italic {comment}",
            String.Escape: escape,
            String.Interpol: text,
            String.Regex: escape,
            String.Symbol: number,
            Number: number,

            Operator: p["syn-operator"],
            Operator.Word: keyword,
            Punctuation: text,

            Error: p["bad"],
            Generic.Deleted: p["bad"],
            Generic.Inserted: p["ok"],
            Generic.Heading: f"bold {function}",
            Generic.Subheading: f"bold {keyword}",
            Generic.Emph: "italic",
            Generic.Strong: "bold",
            Generic.Error: p["bad"],
        }

    return TokyoNight
