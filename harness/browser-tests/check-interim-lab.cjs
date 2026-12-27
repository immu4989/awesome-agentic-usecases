// Trusted synthetic exercise only; not conformance, a user study or validation of real access.
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const { VERSION, summarize } = require('./check-axe.cjs');

const VALUES = {
  desk: ['available', 'unavailable', 'unrecorded', 'conflicting'],
  fulfilment: ['timely', 'late', 'missing'],
  census: ['supplied', 'absent'],
  prediction: ['covered', 'gap', 'unknown', 'conflict'],
};
const HOURS = { available: [40, 0, 0, 0], unavailable: [8, 32, 0, 0],
  unrecorded: [8, 0, 32, 0], conflicting: [38, 0, 0, 2] };
const PREDICTION = { available: 'covered', unavailable: 'gap', unrecorded: 'unknown', conflicting: 'conflict' };
const SCANS = new Set(['available|timely|supplied', 'unavailable|timely|supplied', 'unrecorded|timely|supplied',
  'conflicting|timely|supplied', 'available|late|supplied', 'available|missing|absent']);
const AXE = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const BOUNDARY = 'Browser mechanics and pinned automated rules on one synthetic offline exercise. '
  + 'Not WCAG/Section 508 conformance, screen-reader testing, all-browser coverage, a user study or evidence of actual service access. '
  + 'Print checks cover rendered visibility and PDF generation, not manual pagination or printed readability. '
  + 'Browser offline mode and request denial are not an OS-enforced air gap.';

function invocation(args) {
  assert.ok(args.length === 1 || args.length === 2 && args[1] === '--chrome',
    'usage: node check-interim-lab.cjs FILE [--chrome]');
  assert.ok(args[0] && !args[0].startsWith('--'), 'provide the trusted synthetic HTML file');
  const filename = path.resolve(args[0]);
  assert.equal(path.basename(filename), 'interim-access-lab.html', 'only the fixed synthetic exercise is supported');
  for (let member = filename; ; member = path.dirname(member)) {
    assert.ok(!fs.lstatSync(member).isSymbolicLink(), 'fixture symlinks are not supported');
    if (path.dirname(member) === member) break;
  }
  const info = fs.statSync(filename);
  assert.ok(info.isFile() && info.size > 0 && info.size <= 2_000_000, 'provide one bounded regular exercise');
  return { filename, chrome: args.length === 2 };
}

async function reflow(page) {
  assert.deepEqual(await page.evaluate(() => {
    const problems = [];
    if (document.documentElement.scrollWidth > innerWidth + 1) problems.push('page-wide overflow');
    for (const control of document.querySelectorAll('#exercise input,#exercise button')) {
      if (!control.getClientRects().length) continue;
      const rect = control.getBoundingClientRect();
      if (rect.left < -1 || rect.right > innerWidth + 1) problems.push('control outside viewport');
    }
    return problems;
  }), [], 'exercise controls must reflow without page-level horizontal scrolling');
}

async function tabThrough(page) {
  const reached = new Set();
  const steps = await page.locator('a[href],input,button,summary,[tabindex="0"]').count();
  for (let i = 0; i < steps + 8; i++) {
    await page.keyboard.press('Tab');
    const focused = await page.evaluate(() => ({ name: document.activeElement.name, id: document.activeElement.id,
      outline: getComputedStyle(document.activeElement).outlineWidth }));
    const key = focused.name in VALUES ? focused.name : ['reveal', 'reset'].includes(focused.id) ? focused.id : null;
    if (key) {
      reached.add(key);
      assert.ok(parseFloat(focused.outline) >= 2, 'visible keyboard focus missing');
    }
  }
  assert.deepEqual([...reached].sort(), [...Object.keys(VALUES), 'reveal', 'reset'].sort(),
    'native Tab order omitted a radio group or action');
}

async function choose(page, name, value) {
  const input = page.locator(`#exercise input[type="radio"][name="${name}"][value="${value}"]`);
  assert.equal(await input.count(), 1);
  await input.focus();
  await page.keyboard.press('Space');
  assert.equal(await input.isChecked(), true, `keyboard did not select ${name}`);
}

async function select(page, desk, fulfilment, census, prediction = PREDICTION[desk]) {
  for (const [name, value] of Object.entries({ desk, fulfilment, census, prediction })) await choose(page, name, value);
}

async function reveal(page, desk, fulfilment, census, correct = true) {
  await page.locator('#reveal').focus();
  await page.keyboard.press('Enter');
  assert.equal(await page.locator('#result').isVisible(), true, 'explicit reveal did not show the result');
  assert.equal(await page.locator('#verdict').getAttribute('tabindex'), '-1');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'verdict', 'revealed feedback did not receive focus');
  assert.equal(await page.locator('#result').getAttribute('data-key'), [desk, fulfilment, census].join('|'));
  assert.equal(await page.locator('#result').getAttribute('data-correct'), String(correct));
  const hours = [];
  for (const field of ['covered', 'gap', 'unknown', 'conflict']) {
    const text = (await page.locator(`#${field}-hours`).innerText()).trim();
    assert.match(text, /^(0|[1-9][0-9]*)$/, 'hours must be explicit nonnegative integers');
    hours.push(Number(text));
  }
  assert.deepEqual(hours, HOURS[desk], 'covered, unavailable, unknown and conflicting hours were conflated');
  assert.equal(hours.reduce((sum, value) => sum + value, 0), 40);
  const timing = { timely: 'on time', late: 'late', missing: 'overdue' }[fulfilment];
  assert.ok((await page.locator('#fulfilment-result').innerText()).toLowerCase().includes(timing));
  assert.ok((await page.locator('#census-result').innerText()).toLowerCase().includes(census === 'supplied' ? 'reconciled' : 'unverified'));
  const code = desk === 'available' && fulfilment === 'timely' && census === 'supplied' ? '0' : '1';
  assert.equal((await page.locator('#exit-code').innerText()).trim(), code, 'a correct guess must not clear adverse evidence');
  await reflow(page);
}

async function scan(page, width, state) {
  await page.evaluate(AXE); // Test-engine evaluation only; preserve the page's actual CSP.
  const native = await page.evaluate(async () => window.axe.run(document, {
    reporter: 'v2', resultTypes: ['violations', 'incomplete', 'passes', 'inapplicable'], preload: false,
  }));
  const result = summarize(native);
  assert.equal(result.status, 'no_automated_findings', `axe findings at ${width}px / ${state}: ${JSON.stringify(result.findingRules)}`);
  return { width, state, ...result };
}

async function checkDownloads(browser, allowed, unexpected, errors) {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'aau-interim-lab-downloads-'));
  let context;
  try {
    // Only this separate context accepts downloads, and only an explicitly armed click is expected.
    context = await browser.newContext({ offline: true, serviceWorkers: 'block', acceptDownloads: true,
      reducedMotion: 'reduce' });
    await context.route('**/*', route => {
      if (route.request().isNavigationRequest() && route.request().url().split('#')[0] === allowed) return route.continue();
      unexpected.push('request: ' + route.request().url());
      return route.abort();
    });
    await context.routeWebSocket('**/*', socket => { unexpected.push('websocket'); socket.close(); });
    const page = await context.newPage();
    page.setDefaultTimeout(5000);
    page.on('pageerror', error => errors.push(error.message));
    page.on('dialog', async dialog => { unexpected.push('dialog'); await dialog.dismiss(); });
    page.on('popup', popup => { unexpected.push('popup'); popup.close(); });
    let expectedDownload = null;
    page.on('download', download => {
      if (expectedDownload === download.suggestedFilename() && download.url().startsWith('blob:')) {
        expectedDownload = null;
      } else {
        unexpected.push('download');
        void download.cancel().catch(() => {});
      }
    });
    await page.goto(allowed);
    const fixture = JSON.parse(await page.locator('#fixtures').textContent());
    const downloads = [], saved = [];
    for (const [index, choices] of [['unavailable', 'timely', 'supplied'], ['unrecorded', 'missing', 'absent']].entries()) {
      const [desk, fulfilment, census] = choices;
      if (index === 0) {
        for (const [name, value] of Object.entries({ desk, fulfilment, census })) {
          assert.equal(await page.locator(`#exercise input[name="${name}"]:checked`).inputValue(), value,
            'initial downloads must exercise the actual default selections');
        }
        await choose(page, 'prediction', PREDICTION[desk]);
      } else {
        await select(page, desk, fulfilment, census);
        assert.equal(await page.locator('#result').isVisible(), false, 'changed selections retained stale downloads');
      }
      await reveal(page, desk, fulfilment, census);
      await page.locator('#result details > summary').click();
      const command = (await page.locator('#replay').innerText()).trim();
      const pins = /^aau interim-access create plan\.json records\.json --plan-sha256 ([a-f0-9]{64}) --records-sha256 ([a-f0-9]{64}) --out exercise-review$/.exec(command);
      assert.ok(pins, 'downloaded inputs need explicit matching replay filenames and SHA-256 controls');
      const state = choices.join('|'), target = path.join(directory, String(index));
      fs.mkdirSync(target, { mode: 0o700 });
      const pair = {};
      for (const [kind, advertised, text] of [['plan', pins[1], fixture.plan_json],
        ['records', pins[2], fixture.states[state].records_json]]) {
        const name = `${kind}.json`;
        expectedDownload = name;
        const [download] = await Promise.all([page.waitForEvent('download'), page.locator(`#save-${kind}`).click()]);
        assert.equal(expectedDownload, null, 'the explicit button did not produce its expected local blob');
        assert.equal(download.suggestedFilename(), name);
        const destination = path.join(target, name);
        await download.saveAs(destination);
        assert.equal(await download.failure(), null);
        const info = fs.lstatSync(destination);
        assert.ok(info.isFile() && !info.isSymbolicLink() && info.size > 0 && info.size <= 2_000_000);
        const raw = fs.readFileSync(destination), digest = createHash('sha256').update(raw).digest('hex');
        assert.equal(digest, advertised, 'saved bytes differ from the advertised replay control');
        assert.deepEqual(raw, Buffer.from(text, 'utf8'), 'button saved a different input or stale state');
        pair[kind] = raw;
        downloads.push({ state, file: name, bytes: raw.length, sha256: digest });
      }
      assert.deepEqual(fs.readdirSync(target).sort(), ['plan.json', 'records.json']);
      const plan = JSON.parse(pair.plan), records = JSON.parse(pair.records);
      assert.equal(plan.plan_version, 'aau-interim-access-plan/1.0');
      assert.equal(plan.cutoff_s, 144000);
      assert.deepEqual(plan.tasks[0].required_intervals, [{ start_s: 0, end_s: 144000 }]);
      assert.equal(records.records_version, 'aau-interim-access-records/1.0');
      assert.deepEqual(records.requests, [{ request_id: 'request-1', task_id: 'submit-application', route_id: 'phone',
        requested_s: 3600, acknowledged_s: 3660, fulfilled_s: index === 0 ? 7200 : null }]);
      assert.deepEqual(records.request_census, index === 0 ? [{ task_id: 'submit-application', request_ids: ['request-1'] }] : []);
      assert.deepEqual(records.availability.filter(row => row.route_id === 'assisted-desk')
        .map(row => [row.start_s, row.end_s, row.state]), index === 0
        ? [[0, 28800, 'unavailable'], [28800, 144000, 'unavailable']] : [[0, 28800, 'unavailable']]);
      saved.push(pair);
    }
    assert.deepEqual(saved[0].plan, saved[1].plan, 'changing evidence unexpectedly changed the common plan');
    assert.notDeepEqual(saved[0].records, saved[1].records, 'changed selections reused the original records');
    assert.deepEqual(fs.readdirSync(directory).sort(), ['0', '1']);
    return downloads;
  } finally {
    try { if (context) await context.close(); }
    finally {
      fs.rmSync(directory, { recursive: true, force: true });
      assert.equal(fs.existsSync(directory), false, 'temporary synthetic downloads were not cleaned');
    }
  }
}

async function main() {
  const { filename, chrome } = invocation(process.argv.slice(2));
  const allowed = pathToFileURL(filename).href;
  const browser = await chromium.launch({ headless: true, ...(chrome ? { channel: 'chrome' } : {}) });
  try {
    const context = await browser.newContext({ offline: true, serviceWorkers: 'block', acceptDownloads: false,
      reducedMotion: 'reduce' });
    const unexpected = [], errors = [], scans = [], cases = [], prints = [];
    await context.route('**/*', route => {
      if (route.request().isNavigationRequest() && route.request().url().split('#')[0] === allowed) return route.continue();
      unexpected.push('request: ' + route.request().url());
      return route.abort();
    });
    await context.routeWebSocket('**/*', socket => { unexpected.push('websocket'); socket.close(); });
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    page.on('dialog', async dialog => { unexpected.push('dialog'); await dialog.dismiss(); });
    page.on('download', () => unexpected.push('download'));
    page.on('popup', popup => { unexpected.push('popup'); popup.close(); });
    page.setDefaultTimeout(5000);
    let wrongAnswers = 0, staleChecks = 0, resetChecks = 0;
    for (const width of [1280, 320]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(allowed);
      assert.equal(await page.locator('html').getAttribute('lang'), 'en');
      assert.equal(await page.locator('main').count(), 1);
      assert.equal(await page.locator('h1').count(), 1);
      assert.ok((await page.title()).trim());
      assert.equal(await page.locator('form#exercise').count(), 1);
      assert.equal(await page.locator('script[src],iframe,object,embed,link[rel="stylesheet"],img,video,audio').count(), 0);
      assert.equal(await page.locator('#result').isVisible(), false, 'answers appeared before an explicit reveal');
      for (const [name, values] of Object.entries(VALUES)) {
        const actual = await page.locator(`#exercise input[type="radio"][name="${name}"]`).evaluateAll(inputs => inputs.map(i => i.value));
        assert.deepEqual(actual.sort(), [...values].sort(), `unexpected ${name} choices`);
      }
      await reflow(page);
      await tabThrough(page);
      scans.push(await scan(page, width, 'initial'));
      const census = new Set();
      for (const desk of VALUES.desk) for (const fulfilment of VALUES.fulfilment) for (const supplied of VALUES.census) {
        await select(page, desk, fulfilment, supplied);
        await reveal(page, desk, fulfilment, supplied);
        const key = [desk, fulfilment, supplied].join('|');
        assert.ok(!census.has(key)); census.add(key); cases.push({ width, key });
        if (SCANS.has(key)) scans.push(await scan(page, width, key));
      }
      assert.equal(census.size, 24);
      await select(page, 'available', 'timely', 'supplied', 'unknown');
      await reveal(page, 'available', 'timely', 'supplied', false); wrongAnswers++;
      for (const [field, changed] of [['desk', 'unrecorded'], ['fulfilment', 'missing'], ['census', 'absent'], ['prediction', 'gap']]) {
        await select(page, 'available', 'timely', 'supplied');
        await reveal(page, 'available', 'timely', 'supplied');
        await choose(page, field, changed);
        assert.equal(await page.locator('#result').isVisible(), false, `stale answer remained visible after changing ${field}`);
        staleChecks++;
      }
      await select(page, 'conflicting', 'missing', 'absent');
      await reveal(page, 'conflicting', 'missing', 'absent');
      await page.emulateMedia({ forcedColors: 'active' });
      await page.locator('#reset').focus();
      assert.ok(parseFloat(await page.locator('#reset').evaluate(el => getComputedStyle(el).outlineWidth)) >= 2);
      await page.emulateMedia({ forcedColors: 'none', media: 'print' });
      assert.equal(await page.locator('#result').isVisible(), true, 'print hid the revealed result');
      assert.equal(await page.locator('#verdict').isVisible(), true);
      for (const field of ['covered', 'gap', 'unknown', 'conflict']) assert.equal(await page.locator(`#${field}-hours`).isVisible(), true);
      const pdf = await page.pdf({ format: 'Letter', printBackground: true });
      assert.ok(pdf.length > 1000 && pdf.subarray(0, 5).toString() === '%PDF-');
      prints.push({ width, pdfBytes: pdf.length });
      await page.emulateMedia({ media: 'screen' });
      await page.locator('#reset').focus(); await page.keyboard.press('Enter');
      assert.equal(await page.locator('#result').isVisible(), false, 'reset retained revealed answers'); resetChecks++;
      await page.reload();
      assert.equal(await page.locator('#result').isVisible(), false, 'reload restored a previous answer');
    }
    const downloads = await checkDownloads(browser, allowed, unexpected, errors);
    assert.deepEqual(unexpected, [], 'exercise attempted unexpected external activity');
    assert.deepEqual(errors, [], 'exercise raised browser errors');
    assert.equal(cases.length, 48); assert.equal(scans.length, 14);
    console.log(JSON.stringify({ reports: 1, states: 24, checkedCases: cases.length, viewports: [1280, 320],
      wrongAnswers, staleChecks, resetChecks, axeScans: scans.length, scans, prints, downloads,
      browser: browser.version(), browserChannel: chrome ? 'installed-chrome' : 'playwright-chromium',
      playwright: require('playwright/package.json').version, axe: VERSION, unexpectedRequests: unexpected.length,
      boundary: BOUNDARY }));
  } finally { await browser.close(); }
}

if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
