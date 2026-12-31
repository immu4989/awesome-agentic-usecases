// Trusted builds only. Exercise the web layout via local files, never unpack a browser download.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const {read, focusByTab, reflow, scan} = require('./check-pilot-self.cjs');

const ZIP = 'pilot-field-guide.zip';
const SHEET = 'worksheet.html';
// Independent census: the landing page and the meeting must not silently lose the same case.
const CASES = {
  brief: ['tradeoff', 'partial', 'placement', 'consistent'],
  strata: ['reversal', 'missing', 'gap', 'hidden-loss', 'consistent'],
  time: ['reopened', 'continuous', 'partial', 'at-deadline', 'after-deadline'],
  pricing: ['surge', 'even', 'unknown-timing', 'unknown-exit', 'fixed'],
  capacity: ['pressure', 'order', 'fits', 'fragmented', 'packing', 'unknown'],
  access: ['matched', 'retry-shift', 'assisted-handoff', 'unknown-history', 'not-started'],
};
const families = Object.keys(CASES);
const noFindings = new Set(['consistent', 'continuous', 'after-deadline', 'fixed', 'fits', 'matched', 'assisted-handoff']);
const preview = (web, family, slug) =>
  (web ? '../pilot-' : 'reports/') + family + '/' + slug + '.html';
const file = (root, name) => read(path.join(root, name), name === ZIP ? 16_000_000 : 2_000_000);
const sha = data => createHash('sha256').update(data).digest('hex');

function inventory(site, meeting) {
  const digest = sha(file(site, ZIP));
  assert.equal(file(site, 'SHA256SUMS').toString(), digest + '  ' + ZIP + '\n');
  assert.ok(file(site, SHEET).equals(file(meeting, SHEET)), 'worksheet changed in transit');
  for (const family of families) for (const slug of CASES[family]) {
    const web = file(site, preview(true, family, slug));
    assert.ok(web.equals(file(meeting, preview(false, family, slug))), family + '/' + slug);
    const folder = path.join(meeting, 'evidence', family, slug);
    const report = JSON.parse(file(folder, 'review/report.json'));
    assert.equal(report.approval, 'not_assessed');
    assert.equal(report.human_review_required, true);
    assert.equal(report.exit_code, Number(!noFindings.has(slug)), family + '/' + slug);
    assert.deepEqual(report.source_sha256, JSON.parse(file(folder, 'pins.json')));
    file(folder, 'review/review.html');
  }
  return digest;
}

async function structure(page, label, sheet = false) {
  assert.equal(await page.locator('script,iframe,form,base,link,object,embed').count(), 0);
  assert.equal(await page.getByRole('main').count(), 1);
  assert.equal(await page.getByRole('heading', {level: 1}).count(), 1);
  assert.deepEqual(await page.locator('section.question').evaluateAll(nodes => nodes.map(n => n.id)), families);
  for (const family of families) {
    const section = page.locator('section#' + family);
    assert.ok(await section.getByRole('heading', {level: 2}).isVisible(), family);
    if (sheet) assert.ok(await section.locator('.lines').first().isVisible(), 'no writing space: ' + family);
  }
  if (sheet) assert.equal(await page.locator('a[href]').count(), 0);
  await reflow(page, label);
}

async function links(page, web, digest) {
  const expected = ['#questions', SHEET];
  assert.equal(await page.locator('nav#questions p').innerText(),
    families.length + ' questions · ' + Object.values(CASES).flat().length + ' synthetic examples');
  assert.deepEqual(await page.locator('section#access a.featured').evaluateAll(nodes =>
    nodes.map(a => a.getAttribute('href'))), ['matched', 'retry-shift'].map(slug => preview(web, 'access', slug)));
  if (web) {
    expected.push(ZIP, 'SHA256SUMS');
    assert.ok(await page.locator('a[download][href="' + ZIP + '"]').isVisible());
    assert.ok((await page.locator('body').innerText()).includes(digest), 'missing visible ZIP checksum');
  }
  const hrefs = nodes => nodes.map(n => n.getAttribute('href')).sort();
  for (const family of families) {
    assert.ok(await page.locator('nav#questions a[href="#' + family + '"]').isVisible());
    const targets = CASES[family].map(slug => preview(web, family, slug));
    const section = page.locator('section#' + family);
    assert.deepEqual(await section.getByRole('link').evaluateAll(hrefs), targets.sort());
    expected.push('#' + family, ...targets);
  }
  assert.deepEqual(await page.locator('a[href]').evaluateAll(hrefs), expected.sort());
}

async function follow(page, href) {
  const destination = new URL(href, page.url()).href;
  await focusByTab(page, 'a[href="' + href + '"]');
  await Promise.all([page.waitForURL(destination), page.keyboard.press('Enter')]);
}

async function keyboard(page, entry, web) {
  await follow(page, '#questions');
  // A transposed label can still leave a perfect set of destinations.
  const labels = nodes => Object.fromEntries(nodes.map(a => [a.href.split('/').pop(), a.textContent.trim()]));
  for (const family of families) {
    await follow(page, '#' + family);
    assert.equal(await page.evaluate(() => document.activeElement.id), family);
    const titles = await page.locator('section#' + family + ' a[href]').evaluateAll(labels);
    const slug = CASES[family][0];
    await follow(page, preview(web, family, slug));
    assert.equal(await page.locator('a[aria-current="page"]').getAttribute('href'), slug + '.html');
    assert.deepEqual(await page.locator('nav.report-nav a').evaluateAll(labels), titles, family + ' case labels');
    await page.goBack();
    assert.equal(page.url(), entry + '#' + family);
    await page.goBack();
    assert.equal(page.url(), entry + '#questions');
  }
  await follow(page, SHEET);
}

async function printSheet(page) {
  await page.emulateMedia({media: 'print'});
  try {
    await structure(page, 'printed worksheet', true);
    const breaks = await page.locator('section.question').evaluateAll(nodes =>
      nodes.map(n => getComputedStyle(n).breakInside));
    assert.ok(breaks.every(value => value === 'avoid' || value === 'avoid-page'));
    const pdf = await page.pdf({format: 'Letter'});
    assert.equal(pdf.subarray(0, 5).toString(), '%PDF-');
    // Chromium's own print output uses an uncompressed page dictionary per sheet.
    assert.equal((pdf.toString('latin1').match(/\/Type\s*\/Page\b/g) || []).length, 2,
      'worksheet must fit two Letter pages');
  } finally { await page.emulateMedia({media: 'screen'}); }
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 3, 'usage: node check-pilot-field-guide.cjs SITE MEETING NEW_DOWNLOAD_DIR');
  const [site, meeting, out] = argv.map(dir => path.resolve(dir));
  for (const root of [site, meeting]) assert.ok(fs.lstatSync(root).isDirectory());
  assert.notEqual(fs.realpathSync(site), fs.realpathSync(meeting));
  const digest = inventory(site, meeting);
  fs.mkdirSync(out);
  const browser = await chromium.launch({headless: true});
  const unexpected = [], scans = [], downloaded = [];
  try {
    for (const root of [site, meeting]) {
      const web = root === site, entry = web ? 'index.html' : 'START_HERE.html';
      const url = name => pathToFileURL(path.join(root, name)).href;
      file(root, entry);
      for (const javaScriptEnabled of [false, true]) {
        const context = await browser.newContext({offline: true, javaScriptEnabled, serviceWorkers: 'block',
          reducedMotion: 'reduce', acceptDownloads: web && !javaScriptEnabled});
        let requestingZip = false;
        try {
          const allowed = new Set([url(entry), url(SHEET)]);
          if (!javaScriptEnabled) for (const family of families) allowed.add(url(preview(web, family, CASES[family][0])));
          await context.route('**/*', route => {
            const request = route.request(), target = request.url().split('#')[0];
            if ((request.isNavigationRequest() && allowed.has(target)) ||
                (requestingZip && target === url(ZIP))) return route.continue();
            unexpected.push(target);
            return route.abort();
          });
          await context.routeWebSocket('**/*', socket => { unexpected.push(socket.url()); socket.close(); });
          const page = await context.newPage();
          page.setDefaultTimeout(5000);
          page.on('console', message => unexpected.push(message.text()));
          page.on('pageerror', error => unexpected.push(error.message));
          page.on('popup', popup => { unexpected.push('popup'); popup.close(); });
          page.on('dialog', dialog => { unexpected.push('dialog'); dialog.dismiss(); });
          page.on('download', item => {
            if (!requestingZip) unexpected.push('unrequested download');
            downloaded.push(item.suggestedFilename());
          });
          for (const width of [1280, 320]) {
            const label = entry + ' ' + width;
            await page.setViewportSize({width, height: 900});
            await page.goto(url(entry));
            await structure(page, label);
            await links(page, web, digest);
            if (javaScriptEnabled) {
              scans.push(await scan(page, label));
              await page.goto(url(SHEET));
            } else {
              await keyboard(page, url(entry), web);
            }
            await structure(page, label + ' worksheet', true);
            if (javaScriptEnabled) scans.push(await scan(page, label + ' worksheet'));
            else if (width === 1280) await printSheet(page);
            if (web && !javaScriptEnabled && width === 320) {
              await page.goBack();
              await focusByTab(page, 'a[download][href="' + ZIP + '"]');
              requestingZip = true;
              const [item] = await Promise.all([page.waitForEvent('download'), page.keyboard.press('Enter')]);
              assert.equal(item.url(), url(ZIP));
              assert.equal(item.suggestedFilename(), ZIP);
              await item.saveAs(path.join(out, ZIP));
              requestingZip = false;
              assert.ok(file(out, ZIP).equals(file(site, ZIP)), 'native download differs from build');
            }
          }
        } finally { await context.close(); }
      }
    }
    assert.deepEqual(unexpected, [], 'unexpected resource request or browser event');
    assert.deepEqual(downloaded, [ZIP]);
    console.log(JSON.stringify({browser: browser.version(), axe: require('axe-core/package.json').version,
      cases: Object.values(CASES).flat().length, scans, downloaded, sha256: digest, keyboard_scripts: 'disabled',
      boundary: 'Synthetic local browser checks only; not conformance, authentic origin or field results.'}));
  } finally { await browser.close(); }
}

module.exports = {main};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 2; });
