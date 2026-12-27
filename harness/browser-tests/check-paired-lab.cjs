// Fixed trusted synthetic document only; never a submitted packet or remote site.
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const { VERSION, summarize } = require('./check-axe.cjs');

const BOUNDARY = 'Keyboard, reflow, print visibility and pinned automated checks on one trusted synthetic lab. '
  + 'Not WCAG/Section 508 conformance, screen-reader coverage, a user study or evidence approval. '
  + 'Print checks establish rendered answer visibility, not manual pagination or printed readability. '
  + 'Browser request denial and offline mode are not OS-enforced isolation. No input is uploaded.';

async function guarded(browser, url, javaScriptEnabled) {
  const context = await browser.newContext({javaScriptEnabled, offline: true, serviceWorkers: 'block',
    acceptDownloads: false, reducedMotion: 'reduce'});
  const unexpected = [];
  await context.route('**/*', route => {
    if (route.request().isNavigationRequest() && route.request().url().split('#')[0] === url) return route.continue();
    unexpected.push('request'); return route.abort();
  });
  await context.routeWebSocket('**', socket => { unexpected.push('websocket'); socket.close(); });
  const page = await context.newPage();
  page.setDefaultTimeout(5000);
  page.on('download', item => { unexpected.push('download'); void item.cancel(); });
  page.on('popup', item => { unexpected.push('popup'); void item.close(); });
  page.on('dialog', item => { unexpected.push('dialog'); void item.dismiss(); });
  page.on('pageerror', () => unexpected.push('pageerror'));
  return {page, context, check: () => assert.deepEqual(unexpected, [], 'unexpected browser activity')};
}

async function structure(page) {
  assert.equal(await page.locator('html').getAttribute('lang'), 'en');
  assert.equal(await page.locator('main').count(), 1);
  assert.equal(await page.locator('h1').count(), 1);
  assert.equal(await page.locator('script,form,input,button,select,textarea,iframe,object,embed,img,video,audio,link,base').count(), 0);
  const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
  assert.match(policy, /(?:^|;)\s*default-src\s+'none'\s*(?:;|$)/);
  for (const directive of policy.split(';').map(s => s.trim()).filter(Boolean)) {
    if (directive.startsWith('style-src ')) assert.equal(directive, "style-src 'unsafe-inline'");
    else assert.match(directive, /^[a-z-]+ 'none'$/, 'CSP permits an unexpected resource or behavior');
  }
  const articles = page.locator('article[id]');
  assert.equal(await articles.count(), 8);
  const summaries = [], ids = await articles.evaluateAll(items => items.map(el => el.id));
  assert.equal(new Set(ids).size, 8);
  for (const article of await articles.all()) {
    for (const selector of ['h3', 'details', 'summary', 'details p.decision', 'table', 'table caption']) {
      assert.equal(await article.locator(selector).count(), 1, `missing/duplicate article ${selector}`);
    }
    // A closed native disclosure suppresses rendered text. Check its DOM first.
    assert.ok((await article.locator('table caption').textContent()).trim());
    assert.equal(await article.locator('table tbody tr').count(), 4);
    for (const row of await article.locator('table tbody tr').all()) assert.equal(await row.locator('th[scope="row"]').count(), 1);
    assert.ok(await article.locator('table thead th[scope="col"]').count());
    summaries.push((await article.locator('summary').innerText()).trim());
  }
  assert.ok(summaries.every(Boolean)); assert.equal(new Set(summaries).size, 8, 'disclosures need distinct accessible labels');
  const problems = await page.evaluate(() => {
    const issues = [], allIds = [...document.querySelectorAll('[id]')].map(el => el.id);
    if (new Set(allIds).size !== allIds.length) issues.push('duplicate document id');
    for (const link of document.querySelectorAll('a[href]')) {
      const href = link.getAttribute('href');
      if (!/^#[A-Za-z][\w-]*$/.test(href) || !document.getElementById(href.slice(1))) issues.push('nonlocal or broken link');
    }
    for (const element of document.querySelectorAll('*')) {
      if ([...element.attributes].some(a => /^on/i.test(a.name))) issues.push('event handler');
    }
    return issues;
  });
  assert.deepEqual(problems, []);
  return policy;
}

async function reflow(page) {
  const result = await page.evaluate(() => {
    const problems = [];
    if (document.documentElement.scrollWidth > innerWidth + 1) problems.push({problem: 'page overflow', width: document.documentElement.scrollWidth});
    for (const el of document.querySelectorAll('main *')) {
      const collapsed = el.closest('details:not([open])');
      if (collapsed && !el.closest('summary')) continue;
      const rect = el.getBoundingClientRect(), style = getComputedStyle(el);
      if (!el.getClientRects().length || style.display === 'none') continue;
      if (rect.right > innerWidth + 1 || rect.left < -1 ||
          (el.scrollWidth > el.clientWidth + 2 && (el.matches('table,th,td') || ['hidden', 'clip'].includes(style.overflowX)))) {
        problems.push({tag: el.tagName, id: el.id, left: rect.left, right: rect.right,
          clientWidth: el.clientWidth, scrollWidth: el.scrollWidth, font: style.font, wrap: style.overflowWrap});
      }
    }
    return {width: innerWidth, problems: problems.slice(0, 12)};
  });
  assert.deepEqual(result.problems, [], `reflow: ${JSON.stringify(result)}`);
}

async function expand(page) {
  for (const summary of await page.locator('article summary').all()) {
    if (!await summary.evaluate(el => el.parentElement.open)) { await summary.focus(); await page.keyboard.press('Enter'); }
    assert.equal(await summary.evaluate(el => el.parentElement.open), true);
  }
}

async function keyboard(page) {
  for (const article of await page.locator('article').all()) {
    const summary = article.locator('summary'), decision = article.locator('p.decision');
    assert.equal(await decision.isVisible(), false, 'answer exposed before disclosure');
    await summary.focus(); await page.keyboard.press('Enter');
    assert.equal(await decision.isVisible(), true, 'Enter did not reveal answer');
    assert.ok((await article.locator('table caption').innerText()).trim(), 'empty caption after disclosure');
    await page.keyboard.press('Space'); assert.equal(await decision.isVisible(), false, 'Space did not close answer');
  }
  await expand(page);
  const selector = 'a[href],summary', count = await page.locator(selector).count(), reached = new Set();
  for (let i = 0; i < count + 4; i++) {
    await page.keyboard.press('Tab');
    const active = await page.evaluate(selector => ({index: [...document.querySelectorAll(selector)].indexOf(document.activeElement),
      outline: getComputedStyle(document.activeElement).outlineWidth}), selector);
    if (active.index >= 0) { reached.add(active.index); assert.ok(parseFloat(active.outline) >= 2, 'missing visible focus'); }
  }
  assert.equal(reached.size, count, 'native Tab order omitted a control');
  return count;
}

async function main(args = process.argv.slice(2)) {
  assert.equal(args.length, 2, 'usage: node check-paired-lab.cjs docs/paired-review-lab.html NEW_RESULTS');
  const filename = path.resolve(args[0]), output = path.resolve(args[1]);
  assert.equal(path.basename(filename), 'paired-review-lab.html', 'only the fixed trusted lab is supported');
  const info = fs.lstatSync(filename);
  assert.ok(info.isFile() && !info.isSymbolicLink() && info.size > 0 && info.size <= 2_000_000);
  assert.ok(!fs.existsSync(output) && !fs.lstatSync(path.dirname(output)).isSymbolicLink(), 'new results directory required');
  assert.equal(require('axe-core/package.json').version, VERSION);
  const raw = fs.readFileSync(filename), engine = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
  const url = pathToFileURL(filename).href, browser = await chromium.launch({headless: true}), cases = [], prints = [];
  fs.mkdirSync(output);
  let keyboardStops = 0;
  try {
    const interactive = await guarded(browser, url, false), automated = await guarded(browser, url, true);
    for (const width of [1280, 320]) {
      const page = interactive.page;
      await page.setViewportSize({width, height: 900}); await page.goto(url); await structure(page); await reflow(page);
      await page.screenshot({path: path.join(output, `lab-${width}-closed.png`), fullPage: true});
      keyboardStops += await keyboard(page); await reflow(page);
      await page.screenshot({path: path.join(output, `lab-${width}-expanded.png`), fullPage: true});
      const axePage = automated.page;
      await axePage.setViewportSize({width, height: 900}); await axePage.goto(url);
      const policy = await structure(axePage);
      await axePage.evaluate(engine); // Trusted test engine only; no injected script element or CSP bypass.
      for (const state of ['closed', 'expanded']) {
        if (state === 'expanded') await expand(axePage);
        await reflow(axePage);
        const scan = await axePage.evaluate(async () => window.axe.run(document, {reporter: 'v2', preload: false,
          resultTypes: ['violations', 'incomplete', 'passes', 'inapplicable']}));
        const summary = summarize(scan); cases.push({width, state, ...summary});
        fs.writeFileSync(path.join(output, `axe-${width}-${state}.json`), JSON.stringify(scan, null, 2) + '\n', {flag: 'wx'});
        assert.ok(summary.counts.passes.rules > 0);
        assert.equal(summary.status, 'no_automated_findings', JSON.stringify(summary.findingRules));
      }
      assert.equal(await axePage.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content'), policy);
      await page.goto(url); await page.emulateMedia({media: 'print'});
      assert.equal(await page.locator('details[open]').count(), 0, 'print check must retain closed disclosures');
      for (const decision of await page.locator('article p.decision, article caption').all()) {
        assert.ok(await decision.evaluate(el => el.getBoundingClientRect().height > 0 && el.innerText.trim()),
          'printed answer or table caption has no rendered text');
      }
      const printStyles = await page.locator('article details').evaluateAll(items => items.map(el => {
        const style = getComputedStyle(el, '::details-content');
        return {contentVisibility: style.contentVisibility, display: style.display};
      }));
      assert.ok(printStyles.every(s => s.contentVisibility === 'visible' && s.display !== 'none'), 'print pseudo-element remains hidden');
      prints.push({width, closedAnswersVisible: 8});
      if (width === 1280) await page.pdf({path: path.join(output, 'lab-print.pdf'), printBackground: true});
      await page.emulateMedia({media: 'screen'}); interactive.check(); automated.check();
    }
    await automated.page.evaluate(() => document.documentElement.removeAttribute('lang'));
    const negative = await automated.page.evaluate(async () => window.axe.run(document, {preload: false,
      runOnly: {type: 'rule', values: ['html-has-lang']}}));
    assert.ok(negative.violations.some(item => item.id === 'html-has-lang'), 'negative control did not fail');
    interactive.check(); automated.check();
    await interactive.context.close(); await automated.context.close();
    assert.deepEqual(fs.readFileSync(filename), raw, 'source fixture changed during checks');
    const result = {format: 'aau-paired-lab-browser-check/1.0', source_sha256: createHash('sha256').update(raw).digest('hex'),
      browser: browser.version(), axe: VERSION, keyboardStops, cases, prints,
      negativeControl: {name: 'missing-language', detected: true}, boundary: BOUNDARY};
    fs.writeFileSync(path.join(output, 'summary.json'), JSON.stringify(result, null, 2) + '\n', {flag: 'wx'});
    console.log(JSON.stringify({scans: cases.length, keyboardStops, prints, boundary: BOUNDARY}));
  } finally { await browser.close(); }
}

module.exports = {main};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
