// Renders the README diagrams (docs/diagrams/*.mmd) to SVG in images/diagrams/,
// with real product icons drawn into the boxes.
//
// GitHub's Mermaid renderer cannot load icon packs, so the README shows these
// pre-rendered files instead of live ```mermaid blocks. Edit a .mmd file, then run:
//
//     cd docs/diagrams
//     npm install        # once
//     npm run render
//
// Icon markers in the .mmd sources:
//   {icon:SET:NAME}       in a flowchart label: the icon, above the label's text.
//                         SET is an Iconify set: logos or tabler.
//   {icon:file:PATH}      the same, from an image file (path relative to this folder).
//   %%icon ID SET:NAME    in a sequence diagram: above the participant ID's name;
//                         in an ER diagram: beside the table ID's name.
//   %%include FILE        replaced by FILE's contents (the shared colour classes).
//
// Uses an installed Chrome or Edge; set CHROME_PATH to point at another browser.

import { readFileSync, writeFileSync, mkdirSync, existsSync, readdirSync } from 'node:fs';
import { dirname, join, resolve, extname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import puppeteer from 'puppeteer-core';
import { getIconData, iconToSVG, iconToHTML, replaceIDs } from '@iconify/utils';

const here = dirname(fileURLToPath(import.meta.url));
const outDir = resolve(here, '../../images/diagrams');
const require = createRequire(import.meta.url);

const FONT = 'Arial, Helvetica, sans-serif';
const FLOW_ICON = 28; // px, icons in flowchart boxes
const SEQ_ICON = 30; // px, icons above sequence participants
const ER_ICON = 18; // px, icons in ER table headers

// Icons go in as images (data URIs), not inline paths: Mermaid's node styles
// would otherwise repaint every path in a logo with the box's own colours.
const ICON_INK = '#1E293B'; // colour for single-colour (Tabler) icons
const sets = {};
function iconImage(spec, size) {
  const [set, ...rest] = spec.split(':');
  const name = rest.join(':');
  if (set === 'file') {
    const path = resolve(here, name);
    const mime = { '.png': 'image/png', '.svg': 'image/svg+xml', '.jpg': 'image/jpeg' }[extname(path)];
    return { uri: `data:${mime};base64,${readFileSync(path).toString('base64')}`, w: size, h: size };
  }
  sets[set] ??= require(`@iconify-json/${set}/icons.json`);
  const data = getIconData(sets[set], name);
  if (!data) throw new Error(`Unknown icon ${spec}`);
  const svg = iconToSVG(data, { height: size });
  const markup = iconToHTML(replaceIDs(svg.body, `${set}-${name}-`), svg.attributes)
    .replaceAll('currentColor', ICON_INK);
  return {
    uri: `data:image/svg+xml;base64,${Buffer.from(markup).toString('base64')}`,
    w: Math.round(Number(svg.attributes.width) * 10) / 10,
    h: size,
  };
}

function findBrowser() {
  const candidates = [
    process.env.CHROME_PATH,
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ];
  const found = candidates.find((p) => p && existsSync(p));
  if (!found) throw new Error('No Chrome or Edge found: set CHROME_PATH');
  return found;
}

// Reads a source file: expands %%include, collects %%icon lines, and swaps each
// {icon:...} marker for an <img> of the icon.
function prepare(file) {
  let text = readFileSync(join(here, file), 'utf8');
  text = text.replace(/^%%include (.+)$/gm, (_, f) => readFileSync(join(here, f.trim()), 'utf8').trimEnd());
  const placed = [];
  const er = text.includes('erDiagram');
  for (const [, id, spec] of text.matchAll(/^%%icon (\S+) (\S+)$/gm)) {
    const icon = { id, ...iconImage(spec, er ? ER_ICON : SEQ_ICON) };
    placed.push(icon);
    // ER tables: lead the shown name with spaces, so the header is laid out
    // wide enough to hold the icon in front of it.
    if (er) text = text.replace(new RegExp(`^(\\s+)${id} \\{`, 'm'), `$1${id}["${'\u00A0'.repeat(Math.ceil((icon.w + 5) / 3.9))}${id}"] {`);
  }
  text = text.replace(/\{icon:([^}]+)\}/g, (_, spec) => {
    const { uri, w, h } = iconImage(spec, FLOW_ICON);
    return `<img width='${w}' height='${h}' src='${uri}'><br/>`;
  });
  return { text, placed };
}

const browser = await puppeteer.launch({ executablePath: findBrowser(), headless: true });
const page = await browser.newPage();
await page.setContent('<!DOCTYPE html><html><body style="margin:0;background:#fff"><div id="out"></div></body></html>');
await page.addScriptTag({ path: require.resolve('mermaid/dist/mermaid.min.js') });
await page.evaluate((font) => {
  window.mermaid.initialize({
    startOnLoad: false,
    securityLevel: 'loose',
    maxTextSize: 5_000_000, // the embedded icons make the sources long
    theme: 'base',
    fontFamily: font,
    themeVariables: {
      fontFamily: font,
      fontSize: '14px',
      primaryColor: '#F8FAFC',
      primaryBorderColor: '#64748B',
      primaryTextColor: '#0F172A',
      lineColor: '#475569',
      textColor: '#0F172A',
      actorBkg: '#F8FAFC',
      actorBorder: '#64748B',
      noteBkgColor: '#FFFBEB',
      noteBorderColor: '#D97706',
      labelBoxBkgColor: '#F1F5F9',
      signalColor: '#334155',
      edgeLabelBackground: '#FFFFFF',
    },
    flowchart: { htmlLabels: true, curve: 'basis' },
  });
}, FONT);

mkdirSync(outDir, { recursive: true });
const files = readdirSync(here).filter((f) => /^\d\d-.*\.mmd$/.test(f)).sort();
for (const file of files) {
  const { text, placed } = prepare(file);
  const svg = await page.evaluate(
    async ({ text, placed, id }) => {
      const out = document.getElementById('out');
      const { svg } = await window.mermaid.render(id, text);
      out.innerHTML = svg;
      const root = out.querySelector('svg');
      const NS = 'http://www.w3.org/2000/svg';
      const image = ({ uri, w, h }, x, y) => {
        const el = document.createElementNS(NS, 'image');
        Object.entries({ href: uri, x, y, width: w, height: h }).forEach(([k, v]) => el.setAttribute(k, v));
        return el;
      };

      // Sequence diagrams: an icon above the participant's name, in the top and
      // bottom boxes alike.
      for (const icon of placed) {
        const pid = icon.id;
        const seqBoxes = root.querySelectorAll(`rect.actor[name="${pid}"]`);
        for (const rect of seqBoxes) {
          const g = rect.parentNode;
          const x = +rect.getAttribute('x');
          const y = +rect.getAttribute('y');
          const w = +rect.getAttribute('width');
          g.appendChild(image(icon, x + (w - icon.w) / 2, y + 8));
          for (const t of g.querySelectorAll('text')) {
            t.setAttribute('y', +t.getAttribute('y') + icon.h / 2 + 2);
          }
        }
        // ER diagrams: an icon in the space left in front of the table's name.
        const entity = root.querySelector(`g.node[id*="entity-${pid}-"]`);
        if (entity && !seqBoxes.length) {
          const name = entity.querySelector('.label.name') || entity.querySelector('.label');
          const box = name.getBBox();
          const holder = document.createElementNS(NS, 'g');
          holder.setAttribute('transform', name.getAttribute('transform') || '');
          holder.appendChild(image(icon, box.x, box.y + (box.height - icon.h) / 2));
          name.parentNode.appendChild(holder);
        }
      }

      // A white card behind the drawing, so it reads in GitHub's dark theme too.
      const vb = root.getAttribute('viewBox').split(/\s+/).map(Number);
      const pad = 12;
      const [x, y, w, h] = [vb[0] - pad, vb[1] - pad, vb[2] + 2 * pad, vb[3] + 2 * pad];
      root.setAttribute('viewBox', `${x} ${y} ${w} ${h}`);
      root.setAttribute('width', w);
      root.setAttribute('height', h);
      root.style.maxWidth = '';
      root.style.backgroundColor = '';
      const card = document.createElementNS(NS, 'rect');
      Object.entries({ x, y, width: w, height: h, rx: 10, fill: '#FFFFFF', stroke: '#E2E8F0' }).forEach(([k, v]) =>
        card.setAttribute(k, v),
      );
      root.insertBefore(card, root.firstChild);
      return new XMLSerializer().serializeToString(root);
    },
    { text, placed, id: `d${file.slice(0, 2)}` },
  );
  const name = file.replace(/\.mmd$/, '.svg');
  writeFileSync(join(outDir, name), svg);
  console.log(`images/diagrams/${name}  ${(svg.length / 1024).toFixed(0)} KB`);
}
await browser.close();
