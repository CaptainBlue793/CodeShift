<div align="center">

<img src="images/codeshift.png" width="96" alt="CodeShift logo">

# CodeShift

**Translate Python into TypeScript, then run both to check they behave the same. Everything runs on your computer.**

<a href="#install"><b>Get Started</b></a>

<sub>Free, no API key · Needs Ollama and Node.js · <a href="docs/guide.md">Guide</a> · <a href="docs/how-it-works.md">How It Works</a></sub>

</div>

<p align="center">
  <img src="images/screenshot-compare.png" width="880" alt="The CodeShift dashboard during a run: a strip with one coloured block per module, and the selected module's Python source beside its TypeScript translation">
</p>

## What It Does

CodeShift translates a Python project one module at a time. It then calls the original and the
translation with the same inputs and compares what comes back.

- **Runs the code, not just the compiler.** A module is only called verified when its functions ran
  in both languages and matched.
- **Tries again with the evidence.** Type errors and differing results go back to the model, for up
  to three attempts per module. The best attempt is kept, not the last.
- **Says what it didn't check.** Anything it couldn't run is listed by name in the report.
- **Works in the right order.** It follows your imports, so a module is translated after the modules
  it depends on.
- **Stays private and free.** The model runs on your computer through Ollama.

## What It Catches

These all came up in real runs, and none of them is a type error:

| The Translation | What Went Wrong |
|---|---|
| Used `trim()` for Python's `strip()` | They disagree about which characters count as whitespace, such as `\x1c` |
| Used a regex for Python's `split()` | They disagree about Unicode whitespace |
| Doubled the backslashes in a regex | The function returned an empty string for every input |

## How Well It Works

The largest run so far was a 31-module accounting engine. **15 of the 31 modules came out
verified**, in 2 hours 39 minutes on a local model. CodeShift is reliable at finding what changed; it
does not yet produce a finished translation of a real project.

That is one run, and results vary between runs. The
[full report](docs/scale-run-2026-08-19.md) and
[what it taught us](docs/how-it-works.md#results) are in the docs.

## Install

You need Python 3.12, [Node.js](https://nodejs.org) and [Ollama](https://ollama.com). Then run:

```bash
git clone https://github.com/CaptainBlue793/CodeShift.git
cd CodeShift
python -m pip install -r requirements.txt
ollama pull qwen3:14b                   # the model that writes the translation
python -m streamlit run ui/app.py       # opens the dashboard at http://localhost:8501
```

For a faster but weaker model, see [the guide](docs/guide.md#configuration).

## Your First Run

1. In the dashboard, open **New run** and keep **sample_app**, a small example with 4 modules.
2. Click **Run migration**. Each block in the strip is one module, and it changes colour when the
   module is finished.
3. Click a block to see the Python beside its TypeScript, and any calls that gave different results.

Or run it from the command line:

```bash
python main.py --source ./tests/fixtures/sample_app --from python --to typescript
```

The TypeScript files and `REPORT.md` are written to `data/output/`.

> [!WARNING]
> CodeShift runs both your code and the model's translation on your computer, with your permissions
> and no sandbox. Only use it on code you trust.

## How It Works

<p align="center">
  <img src="images/diagrams/01-system-overview.svg" alt="System overview: the mapper reads your Python code and puts its modules in dependency order; each module is translated by qwen3:14b in Ollama, type-checked with mypy and tsc, run beside the original and compared, and its best attempt is kept; the output is TypeScript files, REPORT.md and the Streamlit dashboard">
</p>

<p align="center"><sub>🟦 your code · 🟨 decides what happens next · 🟪 uses an AI model · 🟩 processing · 🟧 stored on this computer · 🟥 interface</sub></p>

1. **Plan.** CodeShift reads the imports and puts the modules in order.
2. **Translate and check.** A language model on your computer translates one module, and CodeShift
   type-checks it and runs it against the original.
3. **Report.** You get the TypeScript files and a report of what was verified, what differed and what
   was never checked.

### Translating One Module

Each check can send the module back with the reason it failed. All three share the same three
attempts. When they run out, the best attempt is kept and its problems go in the report.

<p align="center">
  <img src="images/diagrams/02-module-loop.svg" alt="Translating one module: translate, check that the output is not empty, type-check with tsc, run both sides and compare, then keep the best attempt and format it with Prettier; empty output, type errors and differences each go back to the translator, for up to 3 attempts">
</p>

### Comparing The Two Versions

CodeShift makes up inputs for each function and runs both versions on them. For methods, it also
compares the object afterwards.

<p align="center">
  <img src="images/diagrams/03-differential-test.svg" alt="Comparing the two versions: Hypothesis makes up to 25 inputs per function, the original runs in Python and the translation runs with tsx, and the return value, error type and object state are compared; if all match the module is verified, if any differ it is marked as drift, and functions that can't be run are named in the report">
</p>

### Built With

Python, LangGraph, Ollama, tree-sitter, networkx, Hypothesis, mypy, `tsc`, Prettier and Streamlit,
with 294 tests. [How CodeShift works](docs/how-it-works.md) has the full design, the results and the
known gaps.

## Good To Know

- Python to TypeScript is the only pair supported today.
- Modules that import each other in a circle work, but some code is duplicated in the output.
- `async` functions, properties and some classes can't be run, so they are reported as not checked.
- A few values, such as `NaN` and dates without a time zone, can be reported as different when they
  aren't.

The [full list](docs/how-it-works.md#limitations) is in the docs.

## Licence

CodeShift is free to use, change and share under the [MIT licence](LICENSE).
