import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { quotes } from './quotes.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const backend = join(root, 'backend');
const python = process.env.LIO_BENCHMARK_PYTHON || join(backend, '.venv/bin/python');

function renderAndRead(pdf) {
  const directory = mkdtempSync(join(tmpdir(), 'lio-ocr-'));
  try {
    execFileSync('pdftoppm', ['-r', '200', '-gray', pdf, join(directory, 'page')]);
    const pages = readdirSync(directory).sort((a, b) => a.localeCompare(b, 'en', { numeric: true }));
    return pages.map((page) => execFileSync('tesseract', [join(directory, page), 'stdout', '-l', 'eng'], {
      encoding: 'utf8',
    })).join('\n');
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

const engines = {
  pypdf: (pdf) => execFileSync(python, ['-c', [
    'from sys import argv',
    'from pypdf import PdfReader',
    'print("\\n".join(page.extract_text() for page in PdfReader(argv[1]).pages))',
  ].join('\n'), pdf], { cwd: backend, encoding: 'utf8' }),
  'pypdf-layout': (pdf) => execFileSync(python, ['-c', [
    'from pathlib import Path',
    'from sys import argv',
    'from app.services.pdf import extract_text',
    'print(extract_text(Path(argv[1]).read_bytes()))',
  ].join('\n'), pdf], { cwd: backend, encoding: 'utf8' }),
  poppler: (pdf) => execFileSync('pdftotext', ['-layout', pdf, '-'], { encoding: 'utf8' }),
  ocr: renderAndRead,
};

function amountPattern(value) {
  const [whole, cents] = value.toFixed(2).split('.');
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',?');
  return new RegExp(String.raw`(?<![\d.,])${grouped}\.${cents}(?!\d)`);
}

function checkEvidence(quote, text) {
  const normalized = text.normalize('NFKC').replace(/\s+/g, ' ');
  const checks = {
    vendor: quote.vendors.some((vendor) => normalized.toLowerCase().includes(vendor.toLowerCase())),
    'grand total amount': amountPattern(quote.total).test(normalized),
  };
  if (quote.taxId) {
    const digits = quote.taxId.replace(/\D/g, '');
    const taxId = new RegExp(String.raw`(?<!\d)${digits.slice(0, 2)}[- ]?${digits.slice(2)}(?!\d)`);
    checks['vendor tax ID'] = taxId.test(normalized);
  }
  for (const [index, line] of quote.lines.entries()) {
    const name = `line ${index + 1}`;
    checks[`${name} description`] = line.description.test(normalized);
    checks[`${name} printed unit price`] = amountPattern(line.unitPrices[0]).test(normalized);
    checks[`${name} extended amount`] = amountPattern(line.total).test(normalized);
  }
  return checks;
}

function checkRows(quote, text) {
  const rows = text.normalize('NFKC').split(/\r?\n/);
  return Object.fromEntries(quote.lines.map((line, index) => {
    const unitPrice = amountPattern(line.unitPrices[0]);
    const extendedPrice = amountPattern(line.total);
    const priceColumns = new RegExp(`${unitPrice.source}.*${extendedPrice.source}`);
    return [`line ${index + 1}`, rows.some((row) => line.description.test(row) && priceColumns.test(row))];
  }));
}

const { values, positionals } = parseArgs({
  allowPositionals: true,
  options: { 'text-dir': { type: 'string' } },
});
if (values['text-dir']) {
  const directory = resolve(values['text-dir']);
  engines.saved = (pdf) => readFileSync(join(directory, `${basename(pdf, extname(pdf))}.txt`), 'utf8');
}
const selected = positionals.length ? positionals : Object.keys(engines);
for (const engine of selected) {
  if (!Object.hasOwn(engines, engine)) throw new Error(`Unknown transcription engine: ${engine}`);
}

const results = [];
for (const engine of selected) {
  for (const quote of quotes) {
    const start = performance.now();
    try {
      const transcription = engines[engine](join(root, 'data/quotes', quote.file));
      const elapsedMs = Math.round(performance.now() - start);
      const checks = checkEvidence(quote, transcription);
      const rowChecks = checkRows(quote, transcription);
      results.push({ engine, quote: quote.id, file: quote.file, elapsedMs, checks, rowChecks });
      const missed = Object.keys(checks).filter((key) => !checks[key]);
      const rows = Object.values(rowChecks);
      console.log(`${engine} ${quote.id} ${Object.keys(checks).length - missed.length}/${Object.keys(checks).length} values, ${rows.filter(Boolean).length}/${rows.length} aligned rows (${elapsedMs} ms)`);
      if (missed.length) console.log(`  Missing ${missed.join(', ')}`);
    } catch (error) {
      results.push({ engine, quote: quote.id, file: quote.file, error: error.message });
      console.error(`${engine} ${quote.id} failed: ${error.message}`);
      process.exitCode = 1;
    }
  }
}

const report = join(root, 'artifacts', 'transcription-benchmark.json');
mkdirSync(join(root, 'artifacts'), { recursive: true });
writeFileSync(report, `${JSON.stringify(results, null, 2)}\n`);
console.log(`Report saved to ${report}`);
