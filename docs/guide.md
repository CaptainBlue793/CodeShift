# CodeShift Guide

Everything about installing, setting up and using CodeShift. For a short introduction, see the
[README](../README.md). For how it is built, see [How CodeShift works](how-it-works.md).

## Getting started

### Requirements

- **Python 3.12.** Any environment works: a virtual environment, conda or a plain install.
- **[Ollama](https://ollama.com)**, running on your computer, with a model pulled. It runs the
  language model.
- **[Node.js](https://nodejs.org)**, for the TypeScript side. CodeShift uses `npx` to run three
  tools: `tsx` runs the translation, `tsc` type-checks it and Prettier formats it. The first run
  downloads them, so it needs an internet connection and takes longer.

No API key or `.env` file is needed.

### Install

```bash
git clone https://github.com/CaptainBlue793/CodeShift.git
cd CodeShift
python -m pip install -r requirements.txt
ollama pull qwen3:14b
```

### Configuration

The settings live in `codeshift/config.py`. These are the ones you are most likely to change:

| Setting | Default | Effect |
|---|---|---|
| `model` | `qwen3:14b` | The Ollama model that writes the translation. `qwen2.5:7b` is faster, with lower quality. |
| `ollama_host` | none | The address of Ollama, if it runs on another computer. The `OLLAMA_HOST` environment variable works too. |
| `max_retries` | `3` | The number of attempts each module gets, counting the first. |
| `max_tokens` | `16384` | The most the model may write per attempt, including its reasoning. If it is too low, the model can use it all up before writing any code. |
| `run_timeout` | `60` | Seconds allowed for each batch of calls to the original Python. |
| `float_rel_tol`, `float_abs_tol` | `1e-9`, `1e-12` | How close two floats must be to count as equal. Whole numbers are always compared exactly. |
| `use_tsc_oracle`, `use_mypy_oracle` | `True` | Whether to type-check the TypeScript, and to use mypy to work out types in the Python. |
| `tsc_strict` | `False` | Whether to use TypeScript's strict mode. It reports many more errors on model-written code. |

## Using CodeShift

> [!WARNING]
> CodeShift runs both your code and the model's translation on your computer, with your permissions
> and no sandbox. Only use it on code you trust.

### The dashboard

```bash
python -m streamlit run ui/app.py
```

Open <http://localhost:8501> if your browser doesn't open by itself.

**Starting a run.** **New run** opens the form. Pick one of the examples, or **Custom path** for your
own folder, then choose the output folder and the number of retries.

| Example | What is in it |
|---|---|
| `sample_app` | 4 modules of plain functions |
| `class_app` | Classes, methods and object state |
| `cyclic_app` | Modules that import each other in a circle |
| `ledger_app` | 31 modules in 8 packages. Takes hours, not minutes. |

**The strip.** Each block is one module, in the order they are translated. Its colour is the verdict,
and a mark in the corner means the module doesn't type-check. While a run is going, the page follows
the module being worked on until you click a block yourself.

**The tabs.**

- **Compare**: the module's Python beside its TypeScript. Red marks where a function that behaved
  differently begins, and a table lists the calls that gave different results. **Show formatter
  changes** shows what Prettier changed.
- **All modules**: every module's verdict, with the error count for each attempt, such as
  `1 → 0 → 1`, labelled *improving*, *stuck* or *regressed*.
- **Report**: the migration report, once the run is finished.

**Light and dark.** Choose System, Light or Dark at the top of the page. The choice is remembered.

**Who can open it.** Only your own computer. The dashboard has no login and starts runs that execute
code, so think carefully before changing `address` in `.streamlit/config.toml`.

### The command line

```bash
python main.py --source ./tests/fixtures/sample_app --from python --to typescript
```

| Option | Default | Purpose |
|---|---|---|
| `--source` | required | The folder to translate |
| `--from`, `--to` | `python`, `typescript` | The languages. This is the only pair supported today. |
| `--output` | `data/output` | Where the TypeScript and the report go |
| `--max-retries` | `3` | The number of attempts each module gets |

The report is written to `REPORT.md` in the output folder, and printed as well.

### Reading the verdicts

| In the report | What it means |
|---|---|
| **verified** | Everything that could be called ran in both languages and matched |
| **partial** | What ran matched, but some functions couldn't be run. They are listed by name. |
| **drift** | At least one call gave a different result |
| **not verified** | Nothing in the module could be run, so nothing is known |
| **nothing to run** | The module has no functions or methods to call |

Type errors are counted separately, so a module can be verified and still not type-check. Treat that
as unfinished.

Verified means the two versions matched on the inputs CodeShift tried. It isn't a proof for every
possible input.

## Known limitations

See [Limitations](how-it-works.md#limitations) in *How CodeShift works*.
