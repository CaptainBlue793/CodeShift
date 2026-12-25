# CodeShift dashboard: Workbench layout, Tokyo Night and Day

Status: approved and built, 2026-12-25

## What was asked for

Change the dashboard's overall UI/UX and give it a light and dark theme the way
Memex has one. From the browser mockups, the choice was the **Tokyo Night and
Day** colours with the **Workbench** layout.

Items marked *(my call)* were not discussed and are open to correction.

## Goals

- A System / Light / Dark switch that is remembered between sessions.
- Every colour written down once, so the page, the code panes and Streamlit's
  own widgets always agree.
- The state of a whole run readable at a glance, and source and translation
  compared at full width.

## Non-goals

- No change to the migration pipeline, the CLI, or the contents of `REPORT.md`.
- No change to the logo or the README image.
- No move away from Streamlit.

It has failed if a module that was never tested can look verified, or if
anything the dashboard reports today can no longer be found.

## Approaches

| | Trade-off |
|---|---|
| **Streamlit with our own CSS (chosen, my call)** | How Memex does it, and it runs on the installed Streamlit 1.36. The CSS depends on some of Streamlit's internal markup, so an upgrade can need touch-ups. |
| Streamlit plus a custom component for the module strip | More control over the strip, but adds a JavaScript build to a pure Python project. |
| Separate web front end with an API | Full control of the page, but replaces a working dashboard for a change of look. |

## The page, top to bottom

```
[logo] CodeShift   ledger_app, Python to TypeScript    System|Light|Dark  [New run]
-----------------------------------------------------------------------------------
31 modules in translation order            15 verified  16 drifted  0 not verified
[ ][#][ ][#][#][#][#][ ][#] ...                      6 with type errors   2 h 39 min
-----------------------------------------------------------------------------------
core.text  Drift    Compare | All modules | Report      3 attempts, 7 checked
[ Python  core/text.py        ]  [ TypeScript  core/text.ts      ]
27 calls gave different results
```

- **Top bar.** Logo, the current run, the appearance switch, and **New run**,
  which opens today's sidebar form. The sidebar goes away. Model, oracle and
  retry settings, now in the subtitle, move into the New run panel.
- **Module strip.** One block per module in translation order; clicking a block
  selects it. It is a real radio group, so arrow keys work. Runs of eight
  modules or fewer show names on the blocks; longer runs show the name on hover
  and focus *(my call)*.
- **During a run.** Untranslated blocks are empty outlines and the current one
  has an accent outline. The selection follows the current module until the
  person picks one *(my call)*. Progress and elapsed time stay visible.
- **Compare.** The selected module's code and mismatches, replacing the Code tab.
- **All modules.** Today's table, including the attempt traces (`1 → 0 → 1`),
  the improving / stuck / regressed labels, and the notes.
- **Report.** The Markdown report, restyled.
- **Before any run.** The page says there is no run yet and points to New run.

Circular import, rejected output, type error and "not checked" messages all stay.

## Where this differs from the mockup

1. **Three panes become two, plus a toggle.** Today's Code tab shows the source,
   what the model wrote, and the file on disk; the mockup showed two panes.
   Compare opens on source beside the file on disk. A **Show formatter changes**
   toggle switches to what the model wrote beside the file on disk, with today's
   highlighting. The captions about the formatter and retries stay *(my call)*.
2. **Highlighting marks functions, not exact lines.** The mockup tinted the lines
   that caused a mismatch. CodeShift only knows which function differed, so it
   tints that function's definition line on each side. If the name can't be
   found, nothing is tinted *(my call)*.
3. **Type errors get their own mark.** The mockup used amber for them, but amber
   already means "not verified". Block colour is always the verdict, and a small
   corner mark means type errors *(my call)*.

## Colour and type

New `ui/palette.py` holds the light and dark tokens under identical role names,
using the values from the mockup. `ui/theme.py`, `ui/codetheme.py` and
`ui/diffview.py` read from it. `.streamlit/config.toml` has to repeat four
values, so a test checks they match.

- Green is verified, amber is partial or not verified, red is drift. Today these
  are cyan, amber and lavender; lavender becomes the accent only.
- Verdicts always carry a word as well as a colour. Emoji icons are replaced by
  coloured dots.
- Text is at least 4.5:1 against every surface it sits on, checked by a test.
  Code comments on a tinted line miss this in the mockup and will be adjusted.
- Inter for text and Fira Code for code, bundled in `ui/static/fonts` with their
  licences, as in Memex, so the page works offline. Code ligatures are off, so
  `->` and `<=` show as typed.

## The switch

Ported from Memex's `utils/appearance.py` and `ui/theme.py`, which already handle
Streamlit 1.36 applying a theme change one rerun late. System follows the
Windows setting. The choice is saved in `data/cache/`, which is gitignored
*(my call)*. Switching during a run must not interrupt it or lose the selection.

## Tests

- Existing dashboard tests keep their intent. Those that check the old layout,
  colours or labels are rewritten for the new ones, not deleted.
- New tests: both modes define the same tokens; contrast; config matches the
  palette; the choice is saved and read back; an unreadable saved choice falls
  back to System; the page renders in both modes; an untested module is never
  shown as verified in the strip.
- Final check in a real browser: both modes, at 1280 and 1920 wide, with a small
  run and a 31-module snapshot.

## Left to the builder

Exact spacing, hover styles, and how the CSS and helper functions are organised.
