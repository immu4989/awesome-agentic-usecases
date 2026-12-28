// Only trusted, generated synthetic Pages previews. Not a conformance or user-study assessment.
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const { VERSION, summarize, readFixture } = require('./check-axe.cjs');

const LESSONS = {
  'outcome-revision': ['later-arrivals', 'changed-evidence', 'offsetting-changes', 'removed-overturn', 'backfilled', 'reordered'],
  'grader-exposure': ['selective-exclusion', 'exposed-correct', 'missing-history', 'unknown-family', 'reordered-plan', 'complete-separated'],
  'case-mix': ['reversal', 'masked-regression', 'missing-cell', 'unclassified', 'incomplete', 'stable-mix'],
};
const REPORTS = Object.entries(LESSONS).flatMap(([family, variants]) => variants.map(v => `${family}/${v}/review.html`));
const TITLES = {'outcome-revision': 'Outcome history comparison', 'grader-exposure': 'Grader agreement by exposure',
  'case-mix': 'Fixed case-mix comparison'};
const DOWNLOADS = ['evaluator-start.zip', 'SHA256SUMS', 'build.json'];
const COMMIT = /^https:\/\/github\.com\/[A-Za-z0-9][A-Za-z0-9-]*\/[A-Za-z0-9_][A-Za-z0-9_.-]*\/commit\/([a-f0-9]{40})$/;
const VERIFY_COMMANDS = ['python -I -B -S harness/tools/receive_workbook.py evaluator-start.zip --out evaluator-start',
  'aau workflows verify-workbook-archive evaluator-start.zip',
  'aau workflows verify-workbook evaluator-start'];

async function structure(page, title) {
  assert.equal(await page.locator('h1').count(), 1);
  assert.equal(await page.locator('h1').innerText(), title);
  assert.equal(await page.locator('html').getAttribute('lang'), 'en');
  assert.equal(await page.locator('main').count(), 1);
  assert.equal(await page.locator('script,form,input,button,select,textarea,iframe,object,embed,img,video,audio,link').count(), 0,
    'unexpected active content, form or external asset');
  assert.deepEqual(await page.evaluate(() => {
    const problems = [];
    if (document.documentElement.scrollWidth > innerWidth + 1) problems.push('page overflow');
    if ([...document.querySelectorAll('*')].some(el => [...el.attributes].some(a => /^on/i.test(a.name)))) problems.push('event handler');
    for (const table of document.querySelectorAll('table')) {
      const wrapper = table.parentElement, caption = table.caption?.textContent.trim();
      if (!caption || wrapper.tabIndex !== 0 || wrapper.getAttribute('role') !== 'group' ||
          wrapper.getAttribute('aria-label') !== `Scrollable table: ${caption}`) problems.push('table access');
      if (!table.querySelector('thead th[scope="col"]')) problems.push('column headers');
    }
    for (const a of document.querySelectorAll('a[href^="#"]')) if (!document.getElementById(a.hash.slice(1))) problems.push('broken anchor');
    return problems;
  }), [], `structure at ${page.url()}`);
  assert.ok(await page.locator('table').count() > 0, 'no table checked');
}

async function openDisclosures(page) {
  const summaries = page.locator('summary');
  for (let i = 0; i < await summaries.count(); i++) {
    const summary = summaries.nth(i);
    if (!await summary.evaluate(el => el.parentElement.open)) {
      await summary.focus();
      await page.keyboard.press('Enter');
      assert.equal(await summary.evaluate(el => el.parentElement.open), true, 'native disclosure failed');
    }
  }
}

async function keyboard(page) {
  for (const id of Object.keys(LESSONS)) {
    await page.locator(`nav.report-nav a[href="#${id}"]`).focus();
    await page.keyboard.press('Enter');
    assert.equal(await page.evaluate(() => location.hash), `#${id}`);
    assert.equal(await page.evaluate(() => document.activeElement.id), id, 'section focus did not follow navigation');
  }
  assert.equal(await page.locator('details').count(), 16);
  assert.equal(await page.locator('details.example').count(), 15);
  assert.equal(await page.locator('summary').filter({hasText: /^How to verify the download$/}).count(), 1);
  await openDisclosures(page);
  for (const command of VERIFY_COMMANDS) {
    const code = page.locator('pre code').filter({hasText: command});
    assert.equal(await code.count(), 1, 'missing or repeated verification command');
    assert.equal(await code.innerText(), command, 'verification command is not exact');
    assert.ok(await code.isVisible(), 'verification command is hidden');
    assert.ok(await code.evaluate(el => {
      for (let node = el; node; node = node.parentElement) {
        if (getComputedStyle(node).userSelect === 'none') return false;
      }
      const selection = getSelection(), range = document.createRange();
      range.selectNodeContents(el); selection.removeAllRanges(); selection.addRange(range);
      const selected = selection.toString() === el.textContent;
      selection.removeAllRanges();
      return selected;
    }), 'verification command cannot be selected');
  }
  const selector = 'a[href],summary,[tabindex="0"]';
  const count = await page.locator(selector).count(), reached = new Set();
  for (let i = 0; i < count + 4; i++) {
    await page.keyboard.press('Tab');
    const focused = await page.evaluate(selector => ({
      index: [...document.querySelectorAll(selector)].indexOf(document.activeElement),
      outline: getComputedStyle(document.activeElement).outlineWidth,
    }), selector);
    if (focused.index >= 0) {
      reached.add(focused.index);
      assert.ok(parseFloat(focused.outline) >= 2, 'visible keyboard focus missing');
    }
  }
  assert.equal(reached.size, count, 'native Tab order omits workbook controls');
  const group = page.locator('.scroll').first();
  await group.focus();
  if (await group.evaluate(el => el.scrollWidth > el.clientWidth + 2)) {
    await group.evaluate(el => { el.scrollLeft = 0; });
    await page.keyboard.press('ArrowRight');
    for (let i = 0; i < 60 && !await group.evaluate(el => el.scrollLeft > 0); i++) {
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    assert.ok(await group.evaluate(el => el.scrollLeft > 0), 'overview table did not scroll with ArrowRight');
  }
  await page.keyboard.press('Tab');
  assert.equal(await group.evaluate(el => document.activeElement === el), false, 'table trapped focus');
  await page.emulateMedia({forcedColors: 'active'});
  await group.focus();
  assert.ok(parseFloat(await group.evaluate(el => getComputedStyle(el).outlineWidth)) >= 2);
  await page.emulateMedia({forcedColors: 'none'});
}

async function guardedPage(browser, javaScriptEnabled, downloadURL = null) {
  const context = await browser.newContext({offline: true, javaScriptEnabled, serviceWorkers: 'block',
    acceptDownloads: downloadURL !== null, reducedMotion: 'reduce'});
  const unexpected = [];
  let allowed = '';
  await context.route('**/*', route => {
    const request = route.request();
    if (request.isNavigationRequest() && request.url().split('#')[0] === allowed) return route.continue();
    unexpected.push('request: ' + request.url());
    return route.abort();
  });
  await context.routeWebSocket('**', socket => { unexpected.push('websocket'); socket.close(); });
  const page = await context.newPage();
  let received = false;
  page.on('download', download => {
    if (!received && downloadURL && allowed === downloadURL && download.url() === downloadURL) {
      received = true;
    } else { unexpected.push('download'); download.cancel(); }
  });
  page.on('popup', popup => { unexpected.push('popup'); popup.close(); });
  page.on('dialog', dialog => { unexpected.push('dialog'); dialog.dismiss(); });
  page.on('pageerror', error => unexpected.push(error.message));
  return {page, context, allow: url => { allowed = url; }, check: () => assert.deepEqual(unexpected, [], 'unrequested browser activity')};
}

async function keyboardDownload(browser, url, build, expected) {
  // The report and axe contexts still reject every download. Allow one local ZIP here only.
  const name = 'evaluator-start.zip';
  const transfer = await guardedPage(browser, false, url(name));
  const {page} = transfer;
  try {
    transfer.allow(url('index.html'));
    await page.goto(url('index.html'));
    await page.locator('a[download][href="evaluator-start.zip"]').focus();
    transfer.allow(url(name));
    const [download] = await Promise.all([
      page.waitForEvent('download', {timeout: 15000}), page.keyboard.press('Enter'),
    ]);
    assert.equal(download.url(), url(name));
    assert.equal(download.suggestedFilename(), name);
    assert.equal(await download.failure(), null);
    assert.equal(page.url(), url('index.html'), 'download navigated away from preview');
    const file = await download.path();
    assert.equal(fs.statSync(file).size, expected.length);
    const raw = fs.readFileSync(file);
    assert.ok(raw.equals(expected), 'browser download differs from generated archive');
    assert.equal(createHash('sha256').update(raw).digest('hex'), build.zip_sha256, 'download digest mismatch');
    transfer.check();
    return raw;
  } finally { await transfer.context.close(); }
}

async function main(argv = process.argv.slice(2)) {
  assert.ok(argv.length === 1 || argv.length === 2,
    'usage: node check-workbook-preview.cjs GENERATED_PREVIEW_DIRECTORY [NEW_TRANSFER_DIRECTORY]');
  const root = path.resolve(argv[0]);
  assert.ok(fs.lstatSync(root).isDirectory() && !fs.lstatSync(root).isSymbolicLink(), 'regular preview directory required');
  for (const relative of ['index.html', ...REPORTS, 'SHA256SUMS']) readFixture(root, relative);
  const build = JSON.parse(readFixture(root, 'build.json').toString('utf8'));
  assert.equal(build.schema, 'aau-evaluator-workbook-preview/1.0');
  assert.equal(build.examples, 18);
  assert.equal(typeof build.source_url, 'string');
  const commit = build.source_url.match(COMMIT);
  assert.ok(commit, 'build metadata must name a GitHub repository at a full commit');
  assert.equal(commit[1], build.source_commit, 'source URL disagrees with recorded build commit');
  const zip = fs.lstatSync(path.join(root, 'evaluator-start.zip'));
  assert.ok(zip.isFile() && !zip.isSymbolicLink() && zip.size > 0 && zip.size <= 128_000_000, 'bounded regular workbook download required');
  assert.equal(build.zip_file, 'evaluator-start.zip');
  assert.equal(build.zip_bytes, zip.size);
  assert.match(build.zip_sha256, /^[a-f0-9]{64}$/);
  assert.equal(readFixture(root, 'SHA256SUMS').toString(), build.zip_sha256 + '  evaluator-start.zip\n');
  assert.equal(require('axe-core/package.json').version, VERSION);
  const engine = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
  const url = relative => pathToFileURL(path.join(root, relative)).href;
  const browser = await chromium.launch({headless: true});
  let scans = 0, reportLinks = 0;
  try {
    const raw = await keyboardDownload(browser, url, build, fs.readFileSync(path.join(root, 'evaluator-start.zip')));
    const interaction = await guardedPage(browser, false), automated = await guardedPage(browser, true);
    const page = interaction.page, axePage = automated.page;
    for (const width of [1280, 320]) {
      await page.setViewportSize({width, height: 900});
      interaction.allow(url('index.html'));
      await page.goto(url('index.html'));
      await structure(page, 'Evaluator workbook');
      const hrefs = await page.locator('a[href]').evaluateAll(links => links.map(a => a.getAttribute('href')));
      const external = hrefs.filter(href => /^https?:/.test(href));
      assert.deepEqual(external, [build.source_url]); // Never navigate to the recorded commit, including forks.
      assert.deepEqual(hrefs.filter(href => !href.startsWith('#') && !COMMIT.test(href)).sort(), [...REPORTS, ...DOWNLOADS].sort());
      assert.notEqual(await page.locator('a[href="evaluator-start.zip"]').getAttribute('download'), null);
      await keyboard(page);
      await structure(page, 'Evaluator workbook');
      for (const relative of REPORTS) {
        await openDisclosures(page);
        await page.locator(`a[href="${relative}"]`).focus();
        interaction.allow(url(relative));
        await Promise.all([page.waitForURL(url(relative)), page.keyboard.press('Enter')]);
        await structure(page, TITLES[relative.split('/')[0]]);
        reportLinks++;
        interaction.allow(url('index.html'));
        await page.goBack();
      }
      // Test-only engine evaluation; never inject a script tag or relax the document's CSP.
      await axePage.setViewportSize({width, height: 900});
      for (const relative of ['index.html', ...REPORTS]) {
        automated.allow(url(relative));
        await axePage.goto(url(relative));
        await structure(axePage, relative === 'index.html' ? 'Evaluator workbook' : TITLES[relative.split('/')[0]]);
        const policy = await axePage.locator('meta[http-equiv="Content-Security-Policy"]').evaluateAll(items => items.map(el => el.content));
        await axePage.evaluate(engine);
        for (const state of ['as-rendered', 'expanded']) {
          if (state === 'expanded') {
            if (!await axePage.locator('details').count()) continue;
            await openDisclosures(axePage);
          }
          const result = await axePage.evaluate(async () => window.axe.run(document, {reporter: 'v2', preload: false,
            resultTypes: ['violations', 'incomplete', 'passes', 'inapplicable']}));
          const summary = summarize(result);
          assert.equal(summary.status, 'no_automated_findings', `${relative} ${width}px ${state}: ${JSON.stringify(summary.findingRules)}`);
          assert.ok(summary.counts.passes.rules > 0, 'no applicable axe checks ran');
          scans++;
        }
        assert.deepEqual(await axePage.locator('meta[http-equiv="Content-Security-Policy"]').evaluateAll(items => items.map(el => el.content)), policy);
      }
      interaction.check(); automated.check();
    }
    await interaction.context.close(); await automated.context.close();
    if (argv.length === 2) {
      fs.mkdirSync(argv[1]);
      fs.writeFileSync(path.join(argv[1], 'evaluator-start.zip'), raw, {flag: 'wx'});
    }
    console.log(JSON.stringify({reports: REPORTS.length, viewports: [1280, 320], keyboardReportLinks: reportLinks,
      axeScans: scans, axe: VERSION, browser: browser.version(), keyboardDownloadBytes: raw.length,
      keyboardDownloadSHA256: build.zip_sha256,
      boundary: 'Trusted synthetic local preview mechanics and automated checks only; not conformance, user testing or evidence approval.'}));
  } finally { await browser.close(); }
}

module.exports = {REPORTS, main};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
