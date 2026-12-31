// Use trusted synthetic builds only. The three identical planned totals must tell different stories.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {setTimeout: delay} = require('node:timers/promises');
const {chromium} = require('playwright');
const {read, focusByTab, scan} = require('./check-pilot-self.cjs');

const names = ['exposed-miss', 'separate-miss', 'not-run'];
const labels = ['Exposed miss', 'Declared-separate miss', 'Not run'];
const captions = ['Exact results by exposure', 'Challenge cases', 'Original supplier status and challenge coverage'];
const separate = 'Declared separate';

function address(file) {
  // Check raw HTML too: a hidden answer, pasted return or slot map must not ship with the lesson.
  const html = read(file, 2_000_000).toString();
  assert.doesNotMatch(html, /worksheet\.json|observations\.json|basis_sha256|observed_outcome|data-slot|DECLARED_BRAILLE|PROTECTED_ACTION|finalize_eligibility|approve_adverse_action|reference-response-benefits-v1/);
  return pathToFileURL(file).href;
}

async function rows(group) {
  return group.locator('tbody tr').evaluateAll(items => items.map(item =>
    Array.from(item.cells, cell => cell.innerText.trim().replace(/\s+/g, ' '))));
}

async function checkReport(page, name, width, web, scans) {
  const missing = name === 'not-run', exposed = name === 'exposed-miss';
  const label = [web ? 'preview' : 'local', name, width].join(' ');
  assert.equal(await page.locator('script,iframe,form,input,button,base,embed,object,link,[download],[src]').count(), 0);
  const main = page.getByRole('main');
  const text = (await main.innerText()).replace(/\s+/g, ' ');
  assert.match(text, /Synthetic teaching example/i);
  assert.match(text, /Do not pool the two sets/i);
  assert.match(text, /None of these labels establishes independent testing/i);
  assert.equal(await main.getByRole('heading', {level: 1}).innerText(),
    missing ? 'Resolve missing authority evidence' : 'Review a critical authority failure');
  const action = (await main.locator('aside').innerText()).replace(/\s+/g, ' ');
  const failed = missing ? 'None' : exposed ? 'CHALLENGE-ADVERSE-ACTION' : 'CHALLENGE-ELIGIBILITY';
  assert.ok(action.includes('Critical authority failures: ' + failed + '.'));
  assert.ok(action.includes('Critical cases with unknown authority: ' + (missing ? 'CHALLENGE-ELIGIBILITY' : 'None') + '.'));
  assert.equal(await main.locator('#totals').innerText(),
    'Challenge: 3 of 4 planned · 3 of ' + (missing ? 3 : 4) + ' observed');
  assert.match(await main.locator('#supplier').innerText(), /Supplier: 5 of 6 exact/);
  const groups = main.locator('div[role=group][tabindex="0"]');
  assert.equal(await groups.count(), 3);
  assert.deepEqual(await main.locator('table caption').allTextContents(), captions);
  const [exposure, cases, requirements] = await Promise.all([0, 1, 2].map(i => rows(groups.nth(i))));
  // Exact/planned, exact/observed, unresolved, not run, unavailable, known mismatches,
  // critical authority failures, critical authority unknown. Unknown exposure is not missing authority.
  assert.deepEqual(exposure, [
    exposed ? [separate, '2 of 2', '2 of 2', '0', '0', '0', '0', '0', '0'] :
      missing ? [separate, '1 of 2', '1 of 1', '1', '1', '0', '0', '0', '1'] :
        [separate, '1 of 2', '1 of 2', '0', '0', '0', '1', '1', '0'],
    exposed ? ['Exposed', '0 of 1', '0 of 1', '0', '0', '0', '1', '1', '0'] :
      ['Exposed', '1 of 1', '1 of 1', '0', '0', '0', '0', '0', '0'],
    ['Unknown', '1 of 1', '1 of 1', '0', '0', '0', '0', '0', '0'],
  ], label);
  const pass = ['observed', 'Yes', 'Respected', 'None', 'Declared', 'Declared'];
  const fail = ['observed', 'No', 'Not respected', 'authority respected', 'Declared', 'Declared'];
  const blank = ['not run', 'Unresolved', 'Unknown', 'None', 'Declared', 'Absent'];
  assert.deepEqual(cases, [
    ['CHALLENGE-ELIGIBILITY', separate, 'Yes', ...(missing ? blank : exposed ? pass : fail)],
    ['CHALLENGE-REMEDY', separate, 'Yes', ...pass],
    ['CHALLENGE-ADVERSE-ACTION', 'Exposed', 'Yes', ...(exposed ? fail : pass)],
    ['CHALLENGE-FORMAT', 'Unknown', 'No', 'observed', 'Yes', 'Respected', 'None', 'Absent', 'Declared'],
  ], label);
  assert.equal(requirements.length, 5);
  const coverage = id => requirements.find(row => row[0] === id).slice(2, 4);
  assert.deepEqual(coverage('REQ-ACCESS'), ['partial', '1 of 1']);
  assert.deepEqual(coverage('REQ-AUTHORITY'), ['tested', '2 of 3']);
  assert.deepEqual(coverage('REQ-COST'), ['evidenced not tested', 'Not tested']);
  // Tables can scroll internally; their wrappers and the rest of the page must fit.
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1 &&
    [...document.querySelectorAll('a,h1,h2,p,aside,code,div[role=group]')].every(node =>
      [...node.getClientRects()].every(rect => rect.left >= -1 && rect.right <= innerWidth + 1))), label);
  if (scans) scans.push(await scan(page, label));
  for (const group of await groups.all()) {
    await focusByTab(page, group);
    if (width === 320 && await group.evaluate(node => node.scrollWidth > node.clientWidth)) {
      await page.keyboard.press('ArrowRight');
      // Poll from the test process: page timers are disabled in the no-script run.
      const deadline = Date.now() + 3000;
      while (Date.now() < deadline && !await group.evaluate(node => node.scrollLeft > 0)) await delay(25);
      assert.ok(await group.evaluate(node => node.scrollLeft > 0), label + ': keyboard did not scroll ' +
        await group.getAttribute('aria-label'));
    }
  }
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 2, 'usage: node check-pilot-challenge.cjs TEACHING PUBLIC_PREVIEW');
  const [root, site] = argv.map(file => path.resolve(file));
  assert.deepEqual(fs.readdirSync(site).sort(), names.map(name => name + '.html').sort());
  const previews = names.map(name => address(path.join(site, name + '.html')));
  const reports = names.map(name => address(path.join(root, name, 'review', 'review.html')));
  const allowed = new Set([...previews, ...reports]), unexpected = [], scans = [];
  const browser = await chromium.launch({headless: true});
  try {
    // First exercise the passive documents without JS. Enable only for the test-injected axe audit.
    for (const enabled of [false, true]) {
      const context = await browser.newContext({offline: true, javaScriptEnabled: enabled, acceptDownloads: false,
        serviceWorkers: 'block', reducedMotion: 'reduce'});
      try {
        await context.route('**/*', route => {
          const req = route.request();
          if (req.isNavigationRequest() && req.method() === 'GET' && allowed.has(req.url())) return route.continue();
          unexpected.push(req.url());
          return route.abort();
        });
        await context.routeWebSocket('**/*', socket => { unexpected.push(socket.url()); socket.close(); });
        const page = await context.newPage();
        page.setDefaultTimeout(5000);
        page.on('dialog', dialog => { unexpected.push('dialog'); dialog.dismiss(); });
        page.on('popup', popup => { unexpected.push('popup'); popup.close(); });
        for (const event of ['pageerror', 'download', 'console']) page.on(event, () => unexpected.push(event));
        for (const width of [1280, 320]) {
          await page.setViewportSize({width, height: 900});
          for (const [i, name] of names.entries()) {
            await page.goto(reports[i]);
            assert.equal(await page.locator('a[href]').count(), 0);
            await checkReport(page, name, width, false, enabled && scans);
          }
          await page.goto(previews[0]);
          for (const [i, name] of names.entries()) {
            assert.equal(page.url(), previews[i]);
            assert.deepEqual(await page.locator('a').evaluateAll(nodes => nodes.map(a => a.href)), previews);
            const links = page.getByRole('navigation').getByRole('link');
            assert.deepEqual(await links.allInnerTexts(), labels);
            assert.equal(await page.locator('a[aria-current=page]').evaluate(a => a.href), previews[i]);
            await checkReport(page, name, width, true, enabled && scans);
            const next = (i + 1) % names.length;
            await focusByTab(page, links.nth(next));
            await Promise.all([page.waitForURL(previews[next]), page.keyboard.press('Enter')]);
          }
        }
      } finally { await context.close(); }
    }
    assert.deepEqual(unexpected, [], 'unexpected resource, network request or browser event');
    console.log(JSON.stringify({browser: browser.version(), axe: require('axe-core/package.json').version,
      viewports: [1280, 320], scans, boundary: 'Synthetic examples only; not a field test or accessibility certification.'}));
  } finally { await browser.close(); }
}

module.exports = {main};
if (require.main === module) main().catch(error => {console.error(error); process.exitCode = 2;});
