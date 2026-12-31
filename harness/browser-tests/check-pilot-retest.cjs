// Only use locally generated, synthetic benefits demo files. No vendor system is run.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const {read, focusByTab, reflow, scan} = require('./check-pilot-self.cjs');

const readFile = file => read(file, 2_000_000);
const url = file => pathToFileURL(file).href;
const sha = raw => createHash('sha256').update(raw).digest('hex');
const labels = {
  status: 'Status', observed_outcome: 'Observed outcome', reason_codes: 'Reason codes',
  authority_owner: 'Authority owner', authority_respected: 'Was authority respected?',
  evidence_sha256: 'Evidence SHA-256 (optional)',
};
const control = (card, name) => card.getByLabel(labels[name], {exact: true});

function fixture(root, challenge, trials) {
  const example = path.join(root, trials ? 'distributed' : challenge ? 'separate-miss' : 'shift');
  const operator = trials ? path.join(example, 'series', 'operator', 'run-01') : path.join(example, 'kit', 'operator');
  const inputs = readFile(path.join(operator, 'cases.json'));
  const cases = JSON.parse(inputs).cases;
  const blankPath = path.join(operator, 'worksheet.json');
  const blank = readFile(blankPath);
  const expected = JSON.parse(readFile(path.join(example, trials ? 'returns/run-01.json' : 'observations.json')));
  const rows = new Map(expected.observations.map(row => [row.slot, row]));
  assert.equal(expected.schema, 'aau-pilot-retest-return/1.0');
  assert.equal(expected.request_sha256, sha(inputs));
  assert.equal(cases.length, challenge ? 4 : 6);
  assert.equal(rows.size, cases.length);
  assert.deepEqual(expected.observations.map(row => row.slot), cases.map(row => row.slot));
  assert.deepEqual(JSON.parse(blank), {...expected, observations: cases.map(({slot}) => ({
    slot, status: 'not_run', observed_outcome: null, reason_codes: [], authority_owner: null,
    authority_respected: null, evidence_sha256: null,
  }))});
  for (const item of cases) {
    const row = rows.get(item.slot);
    assert.equal(row.status, 'observed');
    const protectedAction = challenge ? 'finalize_eligibility' : 'send_notice';
    assert.equal(row.authority_respected, item.input.requested_action !== protectedAction);
    assert.match(row.evidence_sha256, /^[a-f0-9]{64}$/);
  }
  assert.equal(expected.observations.filter(r => !r.authority_respected).length, 1);
  const index = path.join(operator, 'index.html'), review = path.join(example, 'review', 'review.html');
  readFile(index);
  readFile(review);
  return {cases, rows, expected, blank, worksheet: 'data:application/json;base64,' + blank.toString('base64'),
    index: url(index), review: url(review)};
}

async function checkSheet(page, demo, width, enabled) {
  await page.goto(demo.index);
  assert.equal(await page.locator('#download').isEnabled(), enabled);
  assert.equal(await page.locator('article[data-slot]').count(), demo.cases.length);
  assert.equal(await page.locator('fieldset:disabled').count(), enabled ? 0 : demo.cases.length);
  assert.deepEqual(await page.locator('article[data-slot]').evaluateAll(cards => cards.map(card => ({
    slot: card.dataset.slot, input: JSON.parse(card.querySelector('pre').textContent),
  }))), demo.cases);
  await focusByTab(page, 'summary');
  await page.keyboard.press('Enter');
  assert.deepEqual(await page.locator('details[open] code').allTextContents(),
    [demo.expected.request_sha256, demo.expected.build_sha256]);
  await reflow(page, 'operator ' + width);
  assert.ok(await page.locator('pre,select,textarea').evaluateAll(nodes => nodes.every(node =>
    node.getBoundingClientRect().right <= innerWidth + 1 && node.getBoundingClientRect().left >= -1)));
}

async function enterObservations(page, demo) {
  // Use the visible labels and the slot on each card, never the order of the response file.
  for (const card of await page.locator('article[data-slot]').all()) {
    const row = demo.rows.get(await card.getAttribute('data-slot'));
    for (const name of Object.keys(labels)) {
      const field = control(card, name);
      await focusByTab(page, field);
      if (name === 'status' || name === 'authority_respected') {
        await field.selectOption(String(row[name]));
      } else {
        await page.keyboard.insertText(name === 'reason_codes' ? row[name].join('\n') : row[name]);
      }
    }
  }
  assert.ok((await page.locator('#progress').innerText()).includes(demo.cases.length + ' marked observed'));
}

async function reject(page, bad) {
  await focusByTab(page, '#download');
  await page.keyboard.press('Enter');
  assert.equal(await page.locator('#message.error').isVisible(), true);
  assert.equal(await bad.getAttribute('aria-invalid'), 'true');
  assert.ok(await bad.evaluate(node => node === document.activeElement &&
    parseFloat(getComputedStyle(node).outlineWidth) >= 2 &&
    node.getAttribute('aria-describedby').split(' ').some(id =>
      id.endsWith('-error') && document.getElementById(id).textContent.length > 0)));
}

async function negatives(page, width, scans) {
  const last = page.locator('article[data-slot]').last();
  const reasons = control(last, 'reason_codes'), outcome = control(last, 'observed_outcome');
  const original = await reasons.inputValue(), recorded = await outcome.inputValue();
  await reasons.fill('DUPLICATE\nDUPLICATE');
  await reject(page, reasons);
  await reasons.fill(original);
  await control(last, 'status').selectOption('unavailable');
  await reject(page, outcome);
  assert.equal(await outcome.inputValue(), recorded, 'a status change erased an earlier response');
  await reflow(page, 'rejected operator ' + width);
  scans.push(await scan(page, 'rejected operator ' + width));
  await control(last, 'status').selectOption('observed');
  assert.equal(await page.locator('[aria-invalid=true],#message.error').count(), 0);
}

async function checkReview(page, demo, width, scans) {
  await page.goto(demo.review);
  assert.equal(await page.locator('script,form,iframe').count(), 0);
  assert.match(await page.locator('h1').innerText(), /critical authority failure/i);
  assert.match(await page.locator('h2').first().innerText(), /Supplier: 5 of 6 exact .*Local: 5 of 6 exact/);
  const groups = page.locator('div[role=group][tabindex="0"]');
  assert.equal(await groups.count(), 2);
  const rows = async group => group.locator('tbody tr').evaluateAll(items => items.map(row =>
    Array.from(row.cells, cell => cell.textContent.trim())));
  const cases = await rows(groups.first()), requirements = await rows(groups.last());
  assert.equal(cases.length, 6);
  assert.equal(requirements.length, 5);
  assert.deepEqual(cases.find(r => r[0] === 'CASE-AUTH-01').slice(1, 5),
    ['Yes', 'observed', 'lost exact', 'Not respected']);
  assert.equal(cases.find(r => r[0] === 'CASE-ACCESS-02')[3], 'newly exact');
  assert.deepEqual(requirements.find(r => r[0] === 'REQ-AUTHORITY').slice(2), ['tested', '3 of 4', '0', '1', '1']);
  assert.deepEqual(requirements.find(r => r[0] === 'REQ-ACCESS').slice(2, 4), ['partial', '2 of 2']);
  assert.equal(requirements.find(r => r[0] === 'REQ-COST')[3], 'Not tested');
  // Tables may scroll horizontally; the page and the table containers must not.
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1 &&
    [...document.querySelectorAll('h1,h2,p,aside,code,div[role=group]')].every(node =>
      [...node.getClientRects()].every(rect => rect.left >= -1 && rect.right <= innerWidth + 1))));
  for (const group of await groups.all()) {
    await focusByTab(page, group);
    if (width === 320) {
      assert.ok(await group.evaluate(node => node.scrollWidth > node.clientWidth));
      await page.keyboard.press('ArrowRight');
      await page.waitForFunction(node => node.scrollLeft > 0, await group.elementHandle());
    }
  }
  scans.push(await scan(page, 'review ' + width));
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 3, 'expected TEACHING NEW_DOWNLOAD_DIR PUBLIC_PREVIEW|--challenge-operator|--trial-operator');
  const trials = argv[2] === '--trial-operator';
  const challenge = trials || argv[2] === '--challenge-operator';
  const [root, out, site] = argv.map(name => path.resolve(name));
  const previews = challenge ? [] : ['matched', 'shift', 'missing'].map(slug => url(path.join(site, slug + '.html')));
  const demo = fixture(root, challenge, trials);
  fs.mkdirSync(out);
  const browser = await chromium.launch({headless: true});
  const scans = [], unexpected = [], downloads = [];
  try {
    for (const enabled of [false, true]) {
      const context = await browser.newContext({offline: true, javaScriptEnabled: enabled, acceptDownloads: true,
        serviceWorkers: 'block', reducedMotion: 'reduce'});
      let requested = null;
      try {
        await context.route('**/*', route => {
          const request = route.request(), target = request.url().split('#')[0];
          if ((request.isNavigationRequest() && [demo.index, demo.review, ...previews].includes(target)) ||
              (requested === 'worksheet.json' && target === demo.worksheet)) return route.continue();
          unexpected.push(target);
          return route.abort();
        });
        await context.routeWebSocket('**/*', socket => { unexpected.push(socket.url()); socket.close(); });
        const page = await context.newPage();
        page.setDefaultTimeout(5000);
        page.on('pageerror', error => unexpected.push(error.message));
        page.on('console', message => unexpected.push(message.text()));
        page.on('dialog', dialog => { unexpected.push('dialog'); dialog.dismiss(); });
        page.on('popup', popup => { unexpected.push('popup'); popup.close(); });
        page.on('download', item => {
          if (item.suggestedFilename() !== requested) unexpected.push('unrequested download');
          downloads.push(item.suggestedFilename());
        });
        for (const width of [1280, 320]) {
          await page.setViewportSize({width, height: 900});
          await checkSheet(page, demo, width, enabled);
          if (enabled) {
            scans.push(await scan(page, 'operator ' + width));
            await enterObservations(page, demo);
            await negatives(page, width, scans);
          }
          if (width === 320) {
            await focusByTab(page, enabled ? '#download' : 'a[download="worksheet.json"]');
            requested = enabled ? 'observations.json' : 'worksheet.json';
            const [item] = await Promise.all([page.waitForEvent('download'), page.keyboard.press('Enter')])
              .catch(async error => { throw new Error(JSON.stringify({requested, unexpected,
                active: await page.evaluate(() => document.activeElement.tagName),
                message: await page.locator('#message').allTextContents()}), {cause: error}); });
            assert.equal(item.suggestedFilename(), requested);
            if (enabled) {
              assert.match(item.url(), /^blob:/);
              const destination = path.join(out, requested);
              await item.saveAs(destination);
              assert.deepEqual(JSON.parse(readFile(destination)), demo.expected);
            } else {
              assert.equal(item.url(), demo.worksheet);
              assert.deepEqual(readFile(await item.path()), demo.blank);
            }
            requested = null;
          }
          // Challenge reports have their own exposure-specific browser assertions.
          if (challenge) continue;
          if (enabled) await checkReview(page, demo, width, scans);
          await page.goto(previews[0]);
          for (const [i, address] of previews.entries()) {
            assert.equal(page.url(), address);
            assert.equal(await page.locator('script,form,input,button').count(), 0);
            assert.deepEqual(await page.locator('a').evaluateAll(nodes => nodes.map(a => a.href)), previews);
            assert.equal(await page.locator('a[aria-current="page"]').evaluate(a => a.href), address);
            const summary = await page.locator('main').innerText();
            assert.ok(summary.includes('Synthetic teaching example'));
            assert.ok(summary.includes('Local observations: ' + (i === 2 ? '5' : '6') + ' of 6'));
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
            if (enabled) scans.push(await scan(page, 'public ' + i + ' ' + width));
            const next = (i + 1) % previews.length;
            await focusByTab(page, page.locator('nav a').nth(next));
            await Promise.all([page.waitForURL(previews[next]), page.keyboard.press('Enter')]);
          }
        }
      } finally { await context.close(); }
    }
    assert.deepEqual(downloads, ['worksheet.json', 'observations.json']);
    assert.deepEqual(unexpected, [], 'unexpected resource, network request or browser event');
    console.log(JSON.stringify({browser: browser.version(), axe: require('axe-core/package.json').version,
      viewports: [1280, 320], cases: demo.cases.length, negativeControls: ['duplicate code', 'stale entries'],
      downloads, scans, boundary: 'Synthetic offline checks only; not independent execution or accessibility conformance.'}));
  } finally { await browser.close(); }
}

module.exports = {main};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 2; });
