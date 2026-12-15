// Render the existing master Markdown to its single A4 PDF using the project's
// installed Playwright and Chrome. Run from the project root with Node.js.
const fs = require('fs');
const path = require('path');
const { chromium } = require(path.join(process.cwd(), 'demo_website/node_modules/playwright'));
const input = fs.readFileSync('docs/FINAL_DATA_PREPARATION_REPORT.md', 'utf8').replace(/\r\n/g, '\n');
function escape(s) { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
function inline(s) { return escape(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>'); }
const lines = input.split('\n'); let out = [], para = [];
function flush() { if (para.length) { out.push('<p>' + inline(para.join(' ')) + '</p>'); para = []; } }
for (let i = 0; i < lines.length; i++) {
  const line = lines[i];
  if (!line.trim()) { flush(); continue; }
  const h = line.match(/^(#{1,3})\s+(.*)$/);
  if (h) { flush(); out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); continue; }
  const image = line.match(/^!\[([^\]]+)\]\(([^)]+)\)$/);
  if (image) {
    flush();
    const file = path.resolve('docs', image[2]);
    if (!file.startsWith(path.resolve('results') + path.sep)) throw new Error('Image must be within project results: ' + file);
    const data = fs.readFileSync(file).toString('base64');
    out.push(`<figure><img src="data:image/png;base64,${data}" alt="${escape(image[1])}"><figcaption>${inline(image[1])}</figcaption></figure>`);
    continue;
  }
  if (line.startsWith('|') && i + 1 < lines.length && /^\|[\s:|\-]+\|$/.test(lines[i + 1])) {
    flush(); const cells = x => x.trim().slice(1, -1).split('|').map(c => c.trim());
    const headers = cells(line); let rows = []; i += 2;
    for (; i < lines.length && lines[i].startsWith('|'); i++) rows.push(cells(lines[i])); i--;
    const classes = [headers[0] === 'Method' ? 'model-table' : '', headers[0] === 'Model input' ? 'feature-compatibility' : '', headers.length >= 8 ? 'compact' : '', rows.length <= 8 ? 'small' : ''].filter(Boolean).join(' ');
    out.push('<table class="' + classes + '"><thead><tr>' + headers.map(c => '<th>' + inline(c) + '</th>').join('') + '</tr></thead><tbody>' + rows.map(r => '<tr>' + r.map(c => '<td>' + inline(c) + '</td>').join('') + '</tr>').join('') + '</tbody></table>');
    continue;
  }
  para.push(line.trim());
}
flush();
const body = out.join('\n').replace(/(<h3>Fold-wise validation results<\/h3>[\s\S]*?<\/table>)/, '<section class="keep-fold">$1</section>');
const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><style>
@page { size: A4; margin: 19mm 19mm 20mm 22mm; }
* { box-sizing: border-box; } body { font-family: Georgia, 'Times New Roman', serif; color: #202731; font-size: 10.2pt; line-height: 1.37; }
h1 { font-size: 22pt; color: #17354a; margin: 2mm 0 8mm; border-bottom: 1.5pt solid #40667c; padding-bottom: 4mm; }
h2 { font-size: 14pt; color: #17354a; margin: 6mm 0 2.4mm; } h3 { font-size: 11.4pt; color: #294e62; margin: 5mm 0 2mm; }
.keep-fold,figure { break-inside: avoid; } h1,h2,h3 { break-after: avoid; } p { margin: 0 0 2.8mm; orphans: 3; widows: 3; }
table { width: 100%; border-collapse: collapse; margin: 3mm 0 4mm; font-size: 9pt; line-height: 1.32; }
table.small { break-inside: avoid; } table.compact { font-size: 7.7pt; } table.compact th, table.compact td { padding: 1.5mm 1mm; overflow-wrap: normal; }
table.model-table th:first-child, table.model-table td:first-child { width: 23%; overflow-wrap: normal; }
table.feature-compatibility th:nth-child(1), table.feature-compatibility td:nth-child(1) { width: 20%; }
table.feature-compatibility th:nth-child(2), table.feature-compatibility td:nth-child(2) { width: 32%; }
table.feature-compatibility th:nth-child(3), table.feature-compatibility td:nth-child(3) { width: 48%; }
thead { display: table-header-group; } tr { break-inside: avoid; } th,td { border: .5pt solid #b8c3c9; padding: 1.7mm 1.5mm; text-align: left; vertical-align: top; overflow-wrap: normal; }
th { background: #e8eff2; color: #17354a; } code { font-family: Consolas, monospace; font-size: .87em; overflow-wrap: anywhere; }
figure { margin: 4mm auto; text-align: center; } figure img { max-width: 100%; max-height: 115mm; object-fit: contain; }
figcaption { font-size: 8.5pt; font-style: italic; margin-top: 1mm; }
</style></head><body>${body}</body></html>`;
(async () => {
  const executablePath = process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
  const browser = await chromium.launch({ headless: true, executablePath });
  const page = await browser.newPage(); await page.setContent(html, { waitUntil: 'load' });
  const checks = await page.evaluate(() => ({ headings: [...document.querySelectorAll('h1,h2,h3')].map(e => e.textContent),
    paragraphs: document.querySelectorAll('p').length, tables: document.querySelectorAll('table').length,
    images: [...document.images].map(e => ({ loaded: e.complete && e.naturalWidth > 0, alt: e.alt })),
    wide: [...document.querySelectorAll('p,table,h1,h2,h3,figure')].filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.textContent.slice(0, 100)) }));
  if (checks.wide.length || checks.images.some(x => !x.loaded)) throw new Error('Report layout or figure loading failed: ' + JSON.stringify(checks));
  await page.pdf({ path: 'docs/FRICTIONMAP_MASTER_PROJECT_REPORT.pdf', format: 'A4', printBackground: true,
    displayHeaderFooter: true, headerTemplate: '<div></div>',
    footerTemplate: '<div style="font:8px Arial; color:#697b84; width:100%; text-align:center;">FrictionMap project report &nbsp; | &nbsp; Page <span class="pageNumber"></span> of <span class="totalPages"></span></div>',
    margin: { top: '19mm', right: '19mm', bottom: '20mm', left: '22mm' }, preferCSSPageSize: true });
  console.log(JSON.stringify(checks, null, 2)); await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
