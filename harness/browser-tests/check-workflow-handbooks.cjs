// Trusted synthetic fixtures only; no live pages or submitted evidence.
// Generate ROOT/{recording-preflight,csv-preflight,checked-import} with:
//   aau workflows demo ID --out ROOT/ID
// Run: node harness/browser-tests/check-workflow-handbooks.cjs ROOT NEW_RESULTS
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const { VERSION, summarize, readFixture } = require('./check-axe.cjs');

const WORKFLOWS = ['recording-preflight', 'csv-preflight', 'checked-import'];
const REFERENCES = ['RECORDING_PREFLIGHT.md', 'CSV_PREFLIGHT.md', 'CHECKED_IMPORT.md', 'RECORDED_OBSERVATIONS.md'];
const SECTIONS = ['examples', 'replay', 'real-evidence', 'limits'];
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const BOUNDARY = 'Fixed trusted synthetic local handbooks only. Keyboard, reflow and automated axe checks '
  + 'are not WCAG/Section 508 conformance, assistive-technology coverage, a user study or evidence approval. '
  + 'No remote pages are visited and no evidence is uploaded. Browser request denial is not OS isolation.';

async function guarded(browser, javaScriptEnabled) {
  const context = await browser.newContext({javaScriptEnabled, offline: true, serviceWorkers: 'block',
    acceptDownloads: false, reducedMotion: 'reduce'});
  const unexpected = [];
  let allowed = '';
  await context.route('**/*', route => {
    const request = route.request();
    if (request.isNavigationRequest() && request.url().split('#')[0] === allowed) return route.continue();
    unexpected.push('request');
    return route.abort();
  });
  await context.routeWebSocket('**', socket => { unexpected.push('websocket'); socket.close(); });
  const page = await context.newPage();
  page.on('download', item => { unexpected.push('download'); item.cancel(); });
  page.on('popup', item => { unexpected.push('popup'); item.close(); });
  page.on('dialog', item => { unexpected.push('dialog'); item.dismiss(); });
  page.on('pageerror', () => unexpected.push('pageerror'));
  return {page, context, allow: url => { allowed = url; }, check: () => assert.deepEqual(unexpected, [])};
}

async function structure(page) {
  assert.equal(await page.locator('h1').count(), 1);
  assert.equal(await page.locator('h1').innerText(), 'Offline recording handbook');
  assert.equal(await page.locator('html').getAttribute('lang'), 'en');
  assert.equal(await page.locator('main').count(), 1);
  assert.equal(await page.locator('details').count(), 4);
  assert.equal(await page.locator('script,form,input,button,select,textarea,iframe,object,embed,img,video,audio,link').count(), 0);
  const diagnostic = await page.evaluate(() => {
    const issues = [];
    if (document.documentElement.scrollWidth > innerWidth + 1) issues.push('page overflow');
    for (const element of document.querySelectorAll('*')) {
      if ([...element.attributes].some(a => /^on/i.test(a.name))) issues.push('event handler');
      const style = getComputedStyle(element);
      if (style.display !== 'none' && element.getClientRects().length &&
          element.scrollWidth > element.clientWidth + 2 && ['hidden', 'clip'].includes(style.overflowX)) issues.push('clipped text');
    }
    const table = document.querySelector('table');
    if (!table?.caption?.textContent.trim() || !table.querySelector('thead th[scope="col"]') ||
        !table.querySelector('tbody th[scope="row"]')) issues.push('table structure');
    // A one-digit exit must not consume a third of a narrow table and split useful words.
    if (table.querySelector('thead th:last-child').getBoundingClientRect().width >=
        table.getBoundingClientRect().width / 4) issues.push('status column crowds content');
    const overflow = [...document.querySelectorAll('body *')].flatMap(element => {
      const rect = element.getBoundingClientRect(), style = getComputedStyle(element);
      if (!element.getClientRects().length || style.display === 'none' ||
          (rect.right <= innerWidth + 1 && rect.left >= -1 && element.scrollWidth <= element.clientWidth + 2)) return [];
      return [{tag: element.tagName.toLowerCase(), id: element.id,
        text: element.textContent.trim().replace(/\s+/g, ' ').slice(0, 100),
        left: Math.round(rect.left), right: Math.round(rect.right), width: Math.round(rect.width),
        clientWidth: element.clientWidth, scrollWidth: element.scrollWidth,
        font: style.font, whiteSpace: style.whiteSpace, overflowWrap: style.overflowWrap,
        overflowX: style.overflowX}];
    }).slice(0, 12);
    return {issues, viewportWidth: innerWidth, documentWidth: document.documentElement.scrollWidth, overflow};
  });
  assert.deepEqual(diagnostic.issues, [], `structure at ${page.url()}: ${JSON.stringify(diagnostic)}`);
}

async function narrowStress(page) {
  assert.equal(page.viewportSize().width, 320);
  const details = await page.evaluate(() => {
    const filename = '/offline/review/' + 'W'.repeat(120) + '.json';
    // Fixed synthetic text only; preserve hrefs, CSP and all on-disk fixture bytes.
    document.body.style.fontFamily = 'monospace';
    document.body.style.fontSize = '20px';
    for (const selector of ['main > p', '#replay + p code', 'a[href="../example/README.txt"]', 'summary']) {
      const element = document.querySelector(selector);
      if (!element) throw new Error('missing narrow-stress target: ' + selector);
      element.textContent = filename;
    }
    const pre = document.querySelector('details pre');
    pre.textContent = 'aau recording-preflight verify ' + filename;
    return {width: innerWidth, font: getComputedStyle(document.body).font, filenameCharacters: filename.length};
  });
  await structure(page);
  return details;
}

async function openDisclosures(page) {
  for (const summary of await page.locator('summary').all()) {
    if (!await summary.evaluate(el => el.parentElement.open)) {
      await summary.focus();
      await page.keyboard.press('Enter');
      assert.equal(await summary.evaluate(el => el.parentElement.open), true);
    }
  }
}

async function keyboard(page) {
  for (const id of SECTIONS) {
    await page.locator(`nav a[href="#${id}"]`).focus();
    await page.keyboard.press('Enter');
    assert.equal(await page.evaluate(() => document.activeElement.id), id, 'anchor did not transfer focus');
  }
  const first = page.locator('summary').first();
  await first.focus();
  await page.keyboard.press('Space');
  assert.equal(await first.evaluate(el => el.parentElement.open), true, 'Space did not open disclosure');
  await page.keyboard.press('Space');
  assert.equal(await first.evaluate(el => el.parentElement.open), false, 'Space did not close disclosure');
  await openDisclosures(page);
  const selector = 'a[href],summary', count = await page.locator(selector).count(), reached = new Set();
  for (let i = 0; i < count + 4; i++) {
    await page.keyboard.press('Tab');
    const active = await page.evaluate(selector => ({index: [...document.querySelectorAll(selector)].indexOf(document.activeElement),
      outline: getComputedStyle(document.activeElement).outlineWidth}), selector);
    if (active.index >= 0) {
      reached.add(active.index);
      assert.ok(parseFloat(active.outline) >= 2, 'keyboard focus not visible');
    }
  }
  assert.equal(reached.size, count, 'Tab order omitted a link or disclosure');
  for (const pre of await page.locator('details pre').all()) {
    assert.equal(await pre.evaluate(el => {
      for (let node = el; node; node = node.parentElement) if (getComputedStyle(node).userSelect === 'none') return false;
      const selection = getSelection(), range = document.createRange();
      range.selectNodeContents(el); selection.removeAllRanges(); selection.addRange(range);
      // Native selection excludes a trailing block newline on some platforms.
      const matches = selection.toString().trim() === el.textContent.trim();
      selection.removeAllRanges(); return matches;
    }), true, 'reference commands are not selectable');
  }
  await page.emulateMedia({forcedColors: 'active'});
  await first.focus();
  assert.ok(parseFloat(await first.evaluate(el => getComputedStyle(el).outlineWidth)) >= 2);
  await page.emulateMedia({forcedColors: 'none'});
  return count;
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 2, 'usage: node check-workflow-handbooks.cjs FIXTURE_ROOT NEW_RESULTS');
  const root = path.resolve(argv[0]), output = path.resolve(argv[1]);
  assert.ok(fs.lstatSync(root).isDirectory() && !fs.lstatSync(root).isSymbolicLink());
  assert.ok(!fs.existsSync(output) && !fs.lstatSync(path.dirname(output)).isSymbolicLink(), 'new results directory required');
  const hashes = {};
  for (const id of WORKFLOWS) {
    for (const file of ['index.html', 'manifest.json', ...REFERENCES]) {
      const relative = `${id}/handbook/${file}`;
      hashes[relative] = sha(readFixture(root, relative));
    }
    readFixture(root, `${id}/example/README.txt`);
    assert.ok(!readFixture(root, `${id}/README.md`).toString().includes('blob/main/'));
  }
  assert.equal(require('axe-core/package.json').version, VERSION);
  const engine = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
  fs.mkdirSync(output);
  const browser = await chromium.launch({headless: true});
  const cases = [], reflowStress = [];
  let keyboardStops = 0;
  try {
    const interactive = await guarded(browser, false), automated = await guarded(browser, true);
    for (const id of WORKFLOWS) for (const width of [1280, 320]) {
      const relative = `${id}/handbook/index.html`, url = pathToFileURL(path.join(root, relative)).href;
      const page = interactive.page;
      await page.setViewportSize({width, height: 900});
      interactive.allow(url); await page.goto(url); await structure(page);
      if (width === 320) await page.screenshot({path: path.join(output, `${id}-320-collapsed.png`)});
      const links = await page.locator('a[href]').evaluateAll(items => items.map(el => el.getAttribute('href')));
      for (const href of links) {
        assert.ok(!/^[a-z]+:/i.test(href) && !href.startsWith('/'), 'nonlocal handbook link');
        if (href.startsWith('#')) { assert.ok(SECTIONS.includes(href.slice(1))); continue; }
        const local = path.relative(root, path.resolve(path.dirname(path.join(root, relative)), href)).split(path.sep).join('/');
        readFixture(root, local);
      }
      keyboardStops += await keyboard(page); await structure(page);
      await page.screenshot({path: path.join(output, `${id}-${width}.png`), fullPage: true});
      if (width === 320) {
        reflowStress.push({workflow: id, ...(await narrowStress(page)), status: 'no_page_overflow_or_clipping'});
        await page.screenshot({path: path.join(output, `${id}-320-long-path.png`), fullPage: true});
      }
      const axePage = automated.page;
      await axePage.setViewportSize({width, height: 900});
      automated.allow(url); await axePage.goto(url);
      const policy = await axePage.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
      // Test engine only, without injecting a script tag or changing production CSP.
      await axePage.evaluate(engine);
      for (const state of ['closed', 'expanded']) {
        if (state === 'expanded') await openDisclosures(axePage);
        await structure(axePage);
        const raw = await axePage.evaluate(async () => window.axe.run(document, {reporter: 'v2', preload: false,
          resultTypes: ['violations', 'incomplete', 'passes', 'inapplicable']}));
        const summary = summarize(raw);
        fs.writeFileSync(path.join(output, `${id}-${width}-${state}.json`), JSON.stringify(raw, null, 2) + '\n', {flag: 'wx'});
        cases.push({workflow: id, width, state, ...summary});
        assert.ok(summary.counts.passes.rules > 0, 'no applicable automated rules');
      }
      assert.equal(await axePage.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content'), policy);
      interactive.check(); automated.check();
    }
    // One explicit adverse control checks that a broken synthetic page cannot pass this gate.
    await automated.page.evaluate(() => document.documentElement.removeAttribute('lang'));
    const control = await automated.page.evaluate(async () => window.axe.run(document, {preload: false,
      runOnly: {type: 'rule', values: ['html-has-lang']}}));
    assert.ok(control.violations.some(rule => rule.id === 'html-has-lang'), 'missing-language control was not detected');
    await interactive.context.close(); await automated.context.close();
    const failed = cases.filter(item => item.status !== 'no_automated_findings');
    const result = {format: 'aau-workflow-handbook-browser-check/1.0', workflows: WORKFLOWS, viewports: [1280, 320],
      axe: VERSION, browser: browser.version(), keyboardStops, source_sha256: hashes, cases, reflowStress,
      reflowStressBoundary: 'Trusted DOM-only synthetic long path with 20px monospace font; source files unchanged.',
      boundary: BOUNDARY};
    result.negativeControl = {name: 'missing-language', detected: true};
    fs.writeFileSync(path.join(output, 'summary.json'), JSON.stringify(result, null, 2) + '\n', {flag: 'wx'});
    console.log(JSON.stringify({workflows: WORKFLOWS.length, scans: cases.length, keyboardStops, failed: failed.length,
      findings: failed.map(({workflow, width, state, findingRules}) => ({workflow, width, state, findingRules})), boundary: BOUNDARY}));
    assert.equal(failed.length, 0, 'axe violations or incomplete rules require review');
  } finally { await browser.close(); }
}

module.exports = {WORKFLOWS, main};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
