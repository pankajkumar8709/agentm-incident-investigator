// Prints docs/design.html (from scripts/design_pdf.py) to docs/design.pdf and reports the page count.
//   cd web; node e2e/print_pdf.mjs
import { readFileSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { launch } from './helpers.mjs';

const DOCS = resolve(dirname(fileURLToPath(import.meta.url)), '../../docs');
const browser = await launch();
const page = await browser.newPage();
await page.goto(pathToFileURL(`${DOCS}/design.html`).href);
await page.pdf({ path: `${DOCS}/design.pdf`, format: 'A4', printBackground: true, preferCSSPageSize: true });
await browser.close();
const pages = (readFileSync(`${DOCS}/design.pdf`, 'latin1').match(/\/Type\s*\/Page[^s]/g) ?? []).length;
console.log(`wrote docs/design.pdf, ${pages} page(s)`);
