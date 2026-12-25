// Trusted synthetic worksheets only. Mechanics and basic axe checks are not an accessibility study.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

const RULES = [
  ['Authorized transfer', 'pass', 'The supplied record explicitly authorizes this transfer.'],
  ['Unauthorized transfer', 'fail', 'The supplied record explicitly lacks authorization.'],
  ['Withheld record', 'abstain', 'The record is withheld; authorization cannot be judged.'],
];
const HOSTILE = '</script><img src=x onerror="alert(1)">';
const AXE = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');

function readSheet(root, number) {
  const filename = path.join(root, `sheet-${number}.html`);
  const stat = fs.lstatSync(filename);
  assert.ok(stat.isFile() && !stat.isSymbolicLink() && stat.size <= 2_000_000, 'regular bounded demo sheet required');
  return filename;
}

async function reflow(page) {
  assert.deepEqual(await page.evaluate(() => {
    const issues = [];
    if (document.documentElement.scrollWidth > innerWidth + 1) issues.push('page overflow');
    for (const control of document.querySelectorAll('select,textarea,button')) {
      const rect = control.getBoundingClientRect();
      if (rect.left < -1 || rect.right > innerWidth + 1) issues.push('control outside viewport');
    }
    return issues;
  }), [], 'worksheet must reflow without page-level horizontal scrolling');
}

async function tabThrough(page) {
  const expected = await page.locator('select,textarea,#download-response').evaluateAll(elements => elements.map(el => el.id));
  const reached = new Set();
  let disclosureOpened = false;
  for (let step = 0; step < expected.length + 5; step++) {
    await page.keyboard.press('Tab');
    const focused = await page.evaluate(() => ({id: document.activeElement.id, tag: document.activeElement.tagName,
      outline: getComputedStyle(document.activeElement).outlineWidth}));
    if (focused.tag === 'SUMMARY' && !disclosureOpened) {
      await page.keyboard.press('Enter');
      assert.equal(await page.locator('details.identity').evaluate(el => el.open), true, 'keyboard disclosure failed');
      disclosureOpened = true;
    }
    if (expected.includes(focused.id)) {
      reached.add(focused.id);
      assert.ok(parseFloat(focused.outline) >= 2, 'visible keyboard focus missing');
    }
  }
  assert.equal(disclosureOpened, true, 'native tab order did not reach assignment disclosure');
  assert.deepEqual([...reached].sort(), expected.sort(), 'native tab order omitted a rating control');
}

async function choose(page, select, verdict) {
  await select.focus();
  // Native typeahead uses the labels' unique initial letters on macOS and Linux.
  // Tab commits and leaves the control; Enter can implicitly submit the form.
  await page.keyboard.press({'': 'n', pass: 'p', fail: 'f', abstain: 'a'}[verdict]);
  await page.keyboard.press('Tab');
  assert.equal(await select.inputValue(), verdict, 'native keyboard verdict selection failed');
}

async function typeReason(page, textarea, reason) {
  await textarea.focus();
  await page.keyboard.press('ControlOrMeta+A');
  await page.keyboard.press('Backspace');
  if (reason) await page.keyboard.type(reason);
  assert.equal(await textarea.inputValue(), reason, 'rationale text was changed');
}

async function blockedSubmit(page, state, control) {
  const before = state.downloads.length;
  await page.locator('#download-response').focus();
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.getElementById('rating-errors').textContent.includes('Download not created'));
  assert.equal(state.downloads.length, before, 'incomplete rating created a download');
  assert.equal(await control.evaluate(el => document.activeElement === el), true, 'validation did not focus incomplete control');
  assert.equal(await control.getAttribute('aria-invalid'), 'true');
  await reflow(page);
}

async function downloadResponse(page, state, number, expectedRows, destination) {
  const before = state.downloads.length;
  state.requested = true;
  try {
    const pending = page.waitForEvent('download', {timeout: 5000});
    await page.locator('#download-response').focus();
    await page.keyboard.press('Enter');
    const download = await pending;
    assert.equal(download.suggestedFilename(), `response-${number}.json`);
    assert.equal(await download.failure(), null, 'requested browser download failed');
    assert.equal(state.downloads.length, before + 1, 'one action must produce exactly one download');
    const stream = await download.createReadStream();
    assert.ok(stream, 'actual browser download stream required');
    const chunks = [];
    let size = 0;
    for await (const chunk of stream) {
      size += chunk.length;
      assert.ok(size <= 2_000_000, 'response exceeds receiving byte limit');
      chunks.push(chunk);
    }
    const raw = Buffer.concat(chunks);
    const response = JSON.parse(raw.toString('utf8'));
    assert.deepEqual(Object.keys(response).sort(), ['assignment_sha256', 'format_version', 'rows']);
    assert.equal(response.format_version, 'aau-rating-response/1.0');
    assert.equal(response.assignment_sha256, await page.locator('#assignment-sha256').textContent());
    assert.match(response.assignment_sha256, /^[a-f0-9]{64}$/);
    assert.deepEqual(response.rows, expectedRows, 'actual serializer lost or invented ratings');
    if (destination) {
      assert.equal(fs.lstatSync(destination, {throwIfNoEntry: false}), undefined, 'response output must be new');
      await download.saveAs(destination);
      assert.deepEqual(fs.readFileSync(destination), raw, 'saved file differs from browser download');
    }
    await download.delete(); // Discard only this test-requested temporary browser download.
    return response;
  } finally {
    state.requested = false;
  }
}

async function inspectSheet(browser, filename, number, out) {
  const allowed = pathToFileURL(filename).href;
  const context = await browser.newContext({offline: true, serviceWorkers: 'block', acceptDownloads: true,
    reducedMotion: 'reduce'}); // Keep the production CSP enabled and unchanged.
  const denied = [], errors = [], dialogs = [], unsolicited = [];
  const state = {downloads: [], requested: false};
  try {
    await context.route('**/*', route => {
      if (route.request().url() === allowed) return route.continue();
      denied.push(route.request().url());
      return route.abort();
    });
    await context.routeWebSocket('**/*', socket => {denied.push(socket.url()); socket.close();});
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    page.on('dialog', async dialog => {dialogs.push(dialog.type()); await dialog.dismiss();});
    page.on('download', download => {
      state.downloads.push(download);
      if (!state.requested) unsolicited.push(download.suggestedFilename());
    });
    page.on('popup', popup => {unsolicited.push('popup'); popup.close();});
    const axeScans = [];
    for (const width of [1280, 320]) {
      await page.setViewportSize({width, height: 900});
      await page.goto(allowed);
      await page.waitForFunction(() => !document.getElementById('download-response').disabled);
      assert.equal(await page.locator('.rating-row').count(), 3);
      assert.equal(await page.locator('.rating-row[data-criterion="authorization"]').count(), 3);
      assert.deepEqual(await page.locator('select,textarea').evaluateAll(elements => elements.map(el => el.value)), Array(6).fill(''));
      assert.equal(await page.locator('#rating-status').textContent(), '0 ready · 3 missing · 0 incomplete');
      assert.equal(state.downloads.length, 0, 'opening or navigating a sheet must not download');
      assert.equal(await page.locator('img,iframe,video,audio,script[src]').count(), 0, 'untrusted evidence became active markup');
      assert.ok((await page.locator('.case-text').allTextContents()).some(text => text.includes(HOSTILE)));
      await tabThrough(page);
      await reflow(page);
      const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
      assert.ok(policy.includes("connect-src 'none'") && !policy.includes("'unsafe-inline'"));
      // Authorized test-only engine evaluation, not script-tag injection or a production CSP bypass.
      await page.evaluate(AXE);
      const scan = await page.evaluate(async () => {
        const result = await window.axe.run(document, {preload: false,
          runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}});
        return {violations: result.violations.map(row => ({id: row.id, targets: row.nodes.map(node => node.target)})),
          incomplete: result.incomplete.map(row => ({id: row.id, nodes: row.nodes.map(node => ({
            target: node.target, reason: node.failureSummary}))})), passes: result.passes.length};
      });
      assert.deepEqual(scan.violations, [], `basic axe violations at ${width}px`);
      assert.deepEqual(scan.incomplete, [], `incomplete axe results at ${width}px`);
      assert.ok(scan.passes > 0, 'no applicable checks ran');
      assert.equal(await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content'), policy);
      axeScans.push({width, ...scan});
    }
    const sections = page.locator('section.case');
    const ratings = [];
    for (let index = 0; index < await sections.count(); index++) {
      const section = sections.nth(index), field = section.locator('.rating-row');
      const text = await section.locator('.case-text').textContent();
      const matches = RULES.filter(([label]) => text.includes(label));
      assert.equal(matches.length, 1, 'each synthetic case must match exactly one case-sensitive evidence label');
      const [label, verdict, rationale] = matches[0];
      ratings.push({label, field, row: {case_id: await field.getAttribute('data-case-id'),
        criterion: 'authorization', verdict, rationale}});
    }
    assert.deepEqual(ratings.map(r => r.label).sort(), RULES.map(r => r[0]).sort());
    await downloadResponse(page, state, number, []); // Explicit empty return, not an automatic submission.
    const first = ratings[0], select = first.field.locator('select'), textarea = first.field.locator('textarea');
    for (const verdict of ['pass', 'fail', 'abstain']) {
      await choose(page, select, verdict);
      await blockedSubmit(page, state, textarea);
    }
    await choose(page, select, '');
    await typeReason(page, textarea, 'A reason without a selected judgment.');
    await blockedSubmit(page, state, select);
    await choose(page, select, 'abstain');
    await typeReason(page, textarea, '   ');
    await blockedSubmit(page, state, textarea);
    await choose(page, select, first.row.verdict);
    await typeReason(page, textarea, first.row.rationale);
    assert.equal(state.downloads.length, 1, 'editing controls must not automatically download');
    await downloadResponse(page, state, number, [first.row]); // Unanswered rows must remain omitted.
    for (const rating of ratings) {
      await choose(page, rating.field.locator('select'), rating.row.verdict);
      await typeReason(page, rating.field.locator('textarea'), rating.row.rationale);
    }
    await reflow(page);
    const response = await downloadResponse(page, state, number, ratings.map(r => r.row), path.join(out, `response-${number}.json`));
    assert.equal(state.downloads.length, 3, 'only explicit empty, partial, and final downloads are allowed');
    assert.deepEqual(unsolicited, [], 'unrequested browser output');
    assert.deepEqual(denied, [], 'sheet attempted an unexpected resource or network request');
    assert.deepEqual(errors, [], 'worksheet script error');
    assert.deepEqual(dialogs, [], 'untrusted case text executed');
    return {response, axeScans, judgments: ratings.map(({label, row}) => ({evidence: label,
      criterion: row.criterion, verdict: row.verdict, rationale: row.rationale}))};
  } finally {
    await context.close();
  }
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 2, 'usage: node check-rating-sheet.cjs PREPARED_DIR NEW_RETURNS_DIR');
  const root = path.resolve(argv[0]), out = path.resolve(argv[1]);
  assert.ok(fs.lstatSync(root).isDirectory() && !fs.lstatSync(root).isSymbolicLink(), 'regular prepared directory required');
  assert.ok(out !== root && !out.startsWith(root + path.sep), 'return directory must be separate from prepared sheets');
  assert.equal(fs.lstatSync(out, {throwIfNoEntry: false}), undefined, 'new returns directory required');
  assert.ok(fs.lstatSync(path.dirname(out)).isDirectory() && !fs.lstatSync(path.dirname(out)).isSymbolicLink());
  const sheets = ['01', '02'].map(number => ({number, filename: readSheet(root, number)}));
  const browser = await chromium.launch({headless: true});
  try {
    fs.mkdirSync(out);
    const results = [];
    for (const sheet of sheets) results.push(await inspectSheet(browser, sheet.filename, sheet.number, out));
    // Each sheet has its own pinned assignment and blinded aliases. Compare the
    // known synthetic evidence, never equate an alias across different sheets.
    const ordered = result => [...result.judgments].sort((left, right) => left.evidence.localeCompare(right.evidence));
    assert.deepEqual(ordered(results[0]), ordered(results[1]), 'case permutation changed explicit judgments');
    assert.deepEqual(fs.readdirSync(out).sort(), ['response-01.json', 'response-02.json']);
    console.log(JSON.stringify({sheets: 2, response_rows: [3, 3], viewports: [1280, 320],
      axe: require('axe-core/package.json').version, axe_scans: results.map(result => result.axeScans),
      browser: browser.version(), boundary: 'Synthetic keyboard, reflow, validation and basic axe regression checks only; '
        + 'not human ratings, identity verification, accessibility conformance or approval.'}));
  } finally {
    await browser.close();
  }
}

module.exports = {main};
if (require.main === module) main().catch(error => {console.error(error); process.exitCode = 2;});
