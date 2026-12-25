# How CodeShift Works

The technical side of CodeShift: how it is built, how a module is checked, how well it does, and
where it falls short. For installing and using it, see the [guide](guide.md).

## Architecture

### System overview

Six agents run as steps in a LangGraph state machine. The outer loop takes modules in dependency
order. The inner loop translates a module and checks it, until it passes or runs out of attempts.

<p align="center">
  <img src="../images/diagrams/01-system-overview.svg" alt="System overview: the mapper reads your Python code and puts its modules in dependency order; each module is translated by qwen3:14b in Ollama, type-checked with mypy and tsc, run beside the original and compared, and its best attempt is kept; the output is TypeScript files, REPORT.md and the Streamlit dashboard">
</p>

<sub>🟦 your code · 🟨 decides what happens next · 🟪 uses an AI model · 🟩 processing · 🟧 stored on this computer · 🟥 interface</sub>
<br><sub>The diagrams are drawn from the sources in <a href="diagrams/"><code>docs/diagrams/</code></a>.</sub>

### Components

| Folder | Module | Responsibility |
|---|---|---|
| `codeshift/` | `graph.py`, `state.py` | Connect the agents into one pipeline and hold the state they share |
| | `config.py` | The settings: model, attempts, timeouts, tolerances |
| | `candidates.py` | Scores each attempt and remembers the best |
| | `verification.py` | The one rule for what counts as verified, used by the report and the dashboard |
| `codeshift/agents/` | `mapper.py` | Reads the imports and works out the translation order |
| | `translator.py` | Asks the model for a translation, or for a revision of the last one |
| | `type_inference.py` | Gets type hints from mypy and type-checks the result with `tsc` |
| | `test_equivalence.py` | Runs both versions and records what differed |
| | `idiom.py` | Restores the best attempt and formats it |
| | `reviewer.py` | Writes the report |
| `codeshift/adapters/` | `python/`, `typescript/` | Everything specific to one language: parsing, running, type-checking |
| `codeshift/depgraph/` | `builder.py` | The dependency graph, import cycles and the order |
| `codeshift/equivalence/` | `inputs.py`, `harness.py`, `diff.py` | Generate inputs, run both sides and compare the results |
| `codeshift/llm/` | `client.py`, `prompts/` | The only place that talks to a model, and the prompts |
| `codeshift/report/` | `builder.py` | Builds `REPORT.md` |
| `ui/` | `app.py`, `runner.py` | The Streamlit dashboard, and the thread that runs a migration behind it |
| | `palette.py`, `theme.py` | The light and dark colours, and the page styles built from them |
| `tests/fixtures/` | | The example projects: `sample_app`, `class_app`, `cyclic_app`, `ledger_app` |

The rest of the pipeline doesn't know about Python or TypeScript, so a new language is a new adapter.
Swapping Ollama for another model provider is a change to `client.py` alone.

## Step by step

### 1. Map

Every module is parsed, and its imports are narrowed down to those inside the project. Sorting that
graph means a module's dependencies are already translated when its turn comes, and their signatures
go into the prompt.

### 2. Translate

<p align="center">
  <img src="../images/diagrams/02-module-loop.svg" alt="Translating one module: translate, check that the output is not empty, type-check with tsc, run both sides and compare, then keep the best attempt and format it with Prettier; empty output, type errors and differences each go back to the translator, for up to 3 attempts">
</p>

One module at a time. On a retry, the prompt carries the previous attempt with line numbers and asks
the model to revise it. Without that, the model starts again from the same source and makes the same
mistake, which is what happened for the first several weeks of this project.

Output that is empty or exports nothing is rejected straight away, because an empty module
type-checks perfectly. Every kind of retry uses the same budget, so a module can't spend its attempts
twice.

The prompt also includes a list of known differences between the two languages, in
`codeshift/llm/prompts/pitfalls/`.

### 3. Type-check

mypy reads the source for type hints, and `tsc` checks the output. While attempts remain, code that
doesn't type-check goes straight back to the translator without being run.

### 4. Run both and compare

This is the step that matters most, because compiling is not evidence that the behavior survived.

<p align="center">
  <img src="../images/diagrams/03-differential-test.svg" alt="Comparing the two versions: Hypothesis makes up to 25 inputs per function, the original runs in Python and the translation runs with tsx, and the return value, error type and object state are compared; if all match the module is verified, if any differ it is marked as drift, and functions that can't be run are named in the report">
</p>

| Stage | What it does | Why |
|---|---|---|
| **Make inputs** | Generates values for each parameter type, and constructor arguments for methods | Each method call gets a new object, so one wrong call can't spoil the ones after it and put the blame on the wrong method |
| **Run both sides** | Runs the original and the translation in separate processes, on the same inputs | It is the only way to catch what types can't show, such as `strip()` and `trim()` disagreeing on `\x1c`, or `split()` and a regex disagreeing on Unicode whitespace |
| **Compare** | Checks the return value, the error type and the object's attributes after the call | Without the attributes, a method that changes its object and returns nothing would pass without being tested |
| **Name what was skipped** | Records `async` functions, properties and classes that can't be built, each by name | A module nobody tested must not look like one that passed |

### 5. Keep the best attempt

Each attempt that reaches the comparison is scored by its type errors, then by how many different
ways it fails. The best one is kept, not the last, because the loop doesn't always improve: fixing a
type error lets the code run for the first time, which can show a difference in behavior, and fixing
that can bring the type error back. Prettier then formats the file.

### 6. Report

`REPORT.md` lists each module's verdict and attempts, what was checked and what wasn't.

## Results

On 2026-08-19, CodeShift translated `tests/fixtures/ledger_app`, a double-entry accounting engine that
uses only the standard library.

| | |
|---|---|
| Size | 31 modules in 8 packages, 88 dependencies, 9 layers deep, 1 import cycle |
| Modules verified | **15 of 31** |
| Functions and methods run in both languages | 197 |
| Differences recorded | 976 |
| Time and cost | 2 h 39 min, $0 |

The [full report](scale-run-2026-08-19.md) is in this folder. There is also a write-up,
[Trial Balance](https://claude.ai/code/artifact/38f2af29-db90-4f82-a5c4-ec32e5153047), including the
failure that best makes the case for running the code.

The run also found four bugs in CodeShift that the small examples couldn't reach:

| Bug | Now |
|---|---|
| Imports across packages were written as `./core/money` from inside `reporting/` | Fixed |
| A crash when a step returned no changes to the state | Fixed |
| A module in an import cycle was graded against a file that didn't exist yet | Reduced, by changing the prompt |
| Empty output from a model that spent its whole token limit reasoning | Worked around, with a higher limit |

**Results vary between runs**, because the model does. The best runs seen are 4 of 4 modules on
`sample_app`, 3 of 3 on `class_app`, 3 of 3 on `cyclic_app` and 15 of 31 on `ledger_app`. Every figure
here comes from a single run, so none of them is a measurement.

## Limitations

Everything below is known and not fixed.

**Under half the modules survive a real project.** CodeShift finds and reports differences reliably.
It doesn't reliably produce a working translation. Nothing is known about projects of 100 modules or
more. What went wrong at 31 was rarely the dependency graph and usually the translation: Unicode
rules, which error is raised, and one regex with doubled backslashes that made a function return an
empty string for every input while type-checking clean.

**A note in the prompt is not a fix.** Each entry in the list of known differences came from a real
run, but the model applies perhaps half of them, and it got one wrong in a way that was worse than
the bug the note was meant to prevent. A new entry needs a run to confirm it, like a code change.

**Import cycles work, but duplicate code.** A cycle is broken at its least dependent module, which is
named in the report. That module is translated, type-checked and run before the modules it needs
exist, so it is told to write its own copy of what it calls, and the copy stays in the output. On
`cyclic_app`, three ways of asking gave:

| The model was told to | Result |
|---|---|
| Import the missing module | `TS2307`, 2 of 3 verified |
| Not copy the code | A `declare module` that type-checks and then fails on every call, 2 of 3 verified |
| Write a local copy | 3 of 3 verified |

The real fix is to wait until the whole cycle is translated before grading it, and that isn't done.

**Code runs without a sandbox.** Both the original and the translation run as ordinary processes with
your permissions. Only use CodeShift on code you trust.

**Some comparisons can be wrong:**

- `NaN` and `Infinity` become `null` on the TypeScript side but not on the Python side, so a function
  that correctly returns one is still reported as different.
- Values that JSON can't hold are converted to a shared form first: sets become sorted lists, `Map`s
  become plain objects, dates become milliseconds and objects become their attributes. An object that
  contains itself is cut off at the repeat, on both sides.
- A Python `datetime` without a time zone is read as UTC. If your code means local time, the
  comparison is wrong.
- Other types, such as `Decimal` and `bytes`, are compared as text, so they can differ in formatting
  alone.

**Some problems are hidden or repeated:**

- A file that can't be parsed is skipped without appearing in the run's errors
  (`adapters/python/parser.py`).
- One bug can show up as dozens of similar failures, because inputs aren't reduced to the smallest
  failing case (`equivalence/inputs.py`). The retry prompt removes the duplicates.
- A class whose constructor is inherited is reported as not checked, not tested.

## Tests

```bash
python -m pytest tests -q     # 294 tests
python -m mypy codeshift
python -m pyright             # needs: pip install pyright
```

For Pyright, copy `pyrightconfig.example.json` to `pyrightconfig.json` and set `venvPath` and `venv` to
your environment. Without them it can't find the installed packages. The real file is ignored by git,
because those paths differ on every computer.
