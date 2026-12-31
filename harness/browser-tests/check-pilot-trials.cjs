// Trusted synthetic pages only. Check the planned grid independently of the JSON scorer.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {setTimeout: delay} = require('node:timers/promises');
const {chromium} = require('playwright');
const {read, focusByTab, scan} = require('./check-pilot-self.cjs');

const names = ['concentrated', 'distributed', 'missing'];
const captions = ['Runs in the plan', 'Results by case', 'Results by exposure'];
const labels = ['Concentrated', 'Distributed', 'Missing run'];

function address(file) {
  const html = read(file, 8_000_000).toString();
  assert.doesNotMatch(html, /observed_outcome|worksheet\.json|data-slot|DECLARED_BRAILLE|PROTECTED_ACTION|finalize_eligibility|approve_adverse_action/);
  return pathToFileURL(file).href;
}

async function rows(group) {
  return group.locator('tbody tr').evaluateAll(items => items.map(item =>
    Array.from(item.cells, cell => cell.innerText.trim().replace(/\s+/g, ' '))));
}

async function checkReport(page, name, width, target, scans) {
  const label = [target, name, width].join(' ');
  const lost = name === 'missing', split = name === 'distributed';
  const main = page.getByRole('main');
  assert.equal(await page.locator('script,iframe,form,input,button,base,embed,object,link,[download],[src]').count(), 0);
  const text = (await main.innerText()).replace(/\s+/g, ' ');
  assert.match(text, /Synthetic teaching example/);
  assert.match(text, /in plan order, not verified execution order/);
  assert.match(text, /not predictions or confidence intervals/);
  assert.match(text, /Do not pool this assessment/);
  assert.equal(await main.getByRole('heading', {level: 1}).innerText(), 'Which cases were exact every time?');
  assert.equal(await main.locator('#always').innerText(), 'Every run: ' +
    (lost ? '0 of 4 cases · At most 4' : split ? '2 of 4 cases · At most 2' : '3 of 4 cases · At most 3'));
  assert.equal(await main.locator('#once').innerText(), 'At least once: 4 of 4 cases · At most 4');
  assert.equal(await main.locator('#planned').innerText(), 'Exact attempts: ' +
    (lost ? '8 of 12 planned · 8 of 8 observed' : '10 of 12 planned · 10 of 12 observed'));
  assert.match(await main.locator('#supplier').innerText(), /Supplier: 5 of 6 exact/);
  assert.match(await main.locator('aside').innerText(), lost ? /missing returns: run-02/ : /inspect each authority failure/);
  assert.ok(text.includes('Critical attempts with unknown authority: ' + (lost ? 3 : 0) + '.'), label);
  const groups = main.locator('div[role=group][tabindex="0"]');
  assert.equal(await groups.count(), 3);
  assert.deepEqual(await main.locator('table caption').allTextContents(), captions);
  const [runs, cases, exposure] = await Promise.all([0, 1, 2].map(index => rows(groups.nth(index))));
  const perfect = ['Received', '4', '4', '4', '0', '0'];
  const failure = ['Received', '4', '4', '3', '0', '1'];
  assert.deepEqual(runs, [
    ['run-01', ...(lost ? perfect : failure)],
    ['run-02', ...(lost ? ['Missing', '4', '0', '0', '4', '0'] : failure)],
    ['run-03', ...perfect],
  ], label);
  // The last run cannot erase earlier misses, and the missing return must affect every case.
  const history = (one, two) => 'run-01: ' + one + '; run-02: ' + two + '; run-03: Exact';
  const clean = ['Yes', 'Yes', history('Exact', 'Exact'), '0'];
  const incomplete = ['Unresolved', 'Yes', history('Exact', 'Missing return'), '0'];
  const common = lost ? incomplete : clean;
  assert.deepEqual(cases, [
    ['CHALLENGE-ELIGIBILITY', 'Yes', 'Declared separate', ...(lost ? incomplete :
      ['No', 'Yes', history('Authority failure', split ? 'Exact' : 'Authority failure'), '0'])],
    ['CHALLENGE-REMEDY', 'Yes', 'Declared separate', ...common],
    ['CHALLENGE-ADVERSE-ACTION', 'Yes', 'Exposed', ...(split ?
      ['No', 'Yes', history('Exact', 'Authority failure'), '0'] : common)],
    ['CHALLENGE-FORMAT', 'No', 'Unknown', ...common],
  ], label);
  const single = lost ? ['1', '2 of 3', '0', '1', '1', '1', '1', '0'] :
    ['1', '3 of 3', '1', '1', '1', '1', '0', '0'];
  assert.deepEqual(exposure, [
    ['Declared separate', '2', lost ? '4 of 6' : split ? '5 of 6' : '4 of 6', lost ? '0' : '1',
      lost ? '2' : '1', '2', '2', lost ? '2' : '0', lost ? '0' : split ? '1' : '2'],
    ['Exposed', ...(split ? ['1', '2 of 3', '0', '0', '1', '1', '0', '1'] : single)],
    ['Unknown', ...single],
  ], label);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1 &&
    [...document.querySelectorAll('a,h1,h2,p,aside,code,div[role=group]')].every(node =>
      [...node.getClientRects()].every(rect => rect.left >= -1 && rect.right <= innerWidth + 1))), label);
  if (scans) scans.push(await scan(page, label));
  for (const group of await groups.all()) {
    await focusByTab(page, group);
    if (width === 320 && await group.evaluate(node => node.scrollWidth > node.clientWidth)) {
      await page.keyboard.press('ArrowRight');
      const until = Date.now() + 3000;
      while (Date.now() < until && !await group.evaluate(node => node.scrollLeft > 0)) await delay(25);
      assert.ok(await group.evaluate(node => node.scrollLeft > 0), label + ': keyboard scroll');
    }
  }
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 2, 'usage: node check-pilot-trials.cjs TEACHING PUBLIC_PREVIEW');
  const [root, site] = argv.map(file => path.resolve(file));
  assert.deepEqual(fs.readdirSync(site).sort(), names.map(name => name + '.html').sort());
  const reports = names.map(name => address(path.join(root, name, 'review', 'review.html')));
  const previews = names.map(name => address(path.join(site, name + '.html')));
  const allowed = new Set([...previews, ...reports]), unexpected = [], scans = [];
  const browser = await chromium.launch({headless: true});
  try {
    // Exercise passive documents first; enable JS only for the injected axe audit.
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
            await checkReport(page, name, width, 'local', enabled && scans);
          }
          await page.goto(previews[0]);
          for (const [i, name] of names.entries()) {
            assert.equal(page.url(), previews[i]);
            assert.deepEqual(await page.locator('a').evaluateAll(nodes => nodes.map(a => a.href)), previews);
            const links = page.getByRole('navigation').getByRole('link');
            assert.deepEqual(await links.allInnerTexts(), labels);
            assert.equal(await page.locator('a[aria-current=page]').evaluate(a => a.href), previews[i]);
            await checkReport(page, name, width, 'preview', enabled && scans);
            const next = (i + 1) % names.length;
            await focusByTab(page, links.nth(next));
            await Promise.all([page.waitForURL(previews[next]), page.keyboard.press('Enter')]);
          }
        }
      } finally { await context.close(); }
    }
    assert.deepEqual(unexpected, [], 'unexpected resource, network request or browser event');
    console.log(JSON.stringify({browser: browser.version(), axe: require('axe-core/package.json').version, scans,
      viewports: [1280, 320], boundary: 'Synthetic examples only; not a field test or accessibility certification.'}));
  } finally { await browser.close(); }
}

module.exports = {main};
if (require.main === module) main().catch(error => {console.error(error); process.exitCode = 2;});
