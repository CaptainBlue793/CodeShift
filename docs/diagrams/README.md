# Diagrams

The diagrams in the main README and `docs/how-it-works.md` are SVG files in `images/diagrams/`,
rendered from the Mermaid sources in this folder. GitHub's own Mermaid renderer cannot load icon
packs, so those pages show pre-rendered images, with the product icons drawn into the boxes.

| Source | Diagram |
|---|---|
| `01-system-overview.mmd` | System overview |
| `02-module-loop.mmd` | Translating one module |
| `03-differential-test.mmd` | Comparing the two versions |
| `classes.mmd` | The colour classes the diagrams share |

To change a diagram, edit its `.mmd` file, then render them all again:

```bash
cd docs/diagrams
npm install      # once
npm run render   # writes images/diagrams/*.svg
```

Rendering uses an installed Chrome or Edge. Set `CHROME_PATH` to use another browser.

An icon goes in a box's label as `{icon:SET:NAME}`, for example `{icon:logos:python}` or
`{icon:tabler:route}`. `SET:NAME` is an [Iconify](https://icon-sets.iconify.design/) icon from the
`logos` or `tabler` set. `render.mjs` is the same script Memex uses.
