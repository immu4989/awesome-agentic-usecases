// Trusted synthetic build and independently regenerated meeting only. Never unpack a download.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const AXE = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const ZIP = 'pilot-brief.zip';
const REPORTS = {
  'tradeoff.html': /conflicting findings/i,
  'partial.html': /incomplete histories/i,
  'placement.html': /same count, different workloads/i,
  'consistent.html': /consistent gains/i,
};

function read(root, name) {
  const file = path.join(root, name), stat = fs.lstatSync(file);
  assert.ok(stat.isFile() && stat.size > 0 && stat.size <= (name === ZIP ? 16_000_000 : 2_000_000),
    'bounded regular local file required: ' + name);
  return fs.readFileSync(file);
}

async function landing(page, entry, archive, digest) {
  const online = entry === 'index.html';
  assert.equal(await page.locator('script,iframe,form,base,link').count(), 0);
  assert.equal(await page.getByRole('main').count(), 1);
  assert.equal(await page.getByRole('heading', {level: 1}).count(), 1);
  assert.match(await page.title(), online ? /pilot briefing kit/i : /offline review/i);
  const links = {...REPORTS};
  if (online) {
    links[ZIP] = /download.*kit/i;
    links.SHA256SUMS = /checksum/i;
    assert.ok(await page.getByText(digest, {exact: true}).isVisible(), 'missing visible ZIP digest');
    const zip = page.locator('a[download][href="pilot-brief.zip"]');
    assert.ok((await zip.innerText()).includes(Math.ceil(archive.length / 1024) + ' KiB'));
  }
  assert.equal(await page.locator('a[href]').count(), Object.keys(links).length);
  for (const [href, name] of Object.entries(links)) {
    const link = page.getByRole('link', {name});
    assert.ok(await link.isVisible(), 'missing accessible link: ' + href);
    assert.equal(await link.getAttribute('href'), href, 'wrong destination for ' + name);
  }
  const overflow = await page.evaluate(() => {
    const bad = document.documentElement.scrollWidth > innerWidth + 1 ? ['page'] : [];
    for (const el of document.querySelectorAll('a,code,h1,h2,p,strong,span')) {
      for (const box of el.getClientRects()) {
        if (box.width && (box.left < -1 || box.right > innerWidth + 1)) bad.push(el.tagName);
      }
    }
    return bad;
  });
  assert.deepEqual(overflow, [], entry + ': horizontal overflow');
}

async function scan(page, label) {
  const csp = page.locator('meta[http-equiv="Content-Security-Policy"]');
  const before = await csp.getAttribute('content');
  assert.match(before, /default-src 'none'/);
  await page.evaluate(AXE); // Only the installed test engine; no change to the page policy.
  const result = await page.evaluate(async () => {
    const audit = await window.axe.run(document, {preload: false,
      runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}});
    const brief = rows => rows.map(row => ({id: row.id, targets: row.nodes.map(n => n.target)}));
    return {violations: brief(audit.violations), incomplete: brief(audit.incomplete), passes: audit.passes.length};
  });
  assert.deepEqual(result.violations, [], label + ': axe violations');
  assert.deepEqual(result.incomplete, [], label + ': incomplete axe checks');
  assert.ok(result.passes > 0);
  assert.equal(await csp.getAttribute('content'), before);
  return {label, ...result};
}

async function tabTo(page, href) {
  const link = page.locator('a[href="' + href + '"]');
  const budget = await page.locator('a[href]').count() + 2;
  for (let step = 0; step < budget; step++) {
    await page.keyboard.press('Tab');
    if (await link.evaluate(el => document.activeElement === el)) {
      assert.ok(await link.evaluate(el => parseFloat(getComputedStyle(el).outlineWidth) >= 2),
        'missing keyboard focus on ' + href);
      return;
    }
  }
  assert.fail('Tab did not reach ' + href);
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 2, 'usage: node check-pilot-brief-pack.cjs SITE RECEIVED');
  const [site, received] = argv.map(dir => path.resolve(dir));
  for (const root of [site, received]) assert.ok(fs.lstatSync(root).isDirectory());
  assert.notEqual(fs.realpathSync(site), fs.realpathSync(received));
  const archive = read(site, ZIP), digest = createHash('sha256').update(archive).digest('hex');
  assert.equal(read(site, 'SHA256SUMS').toString(), digest + '  ' + ZIP + '\n');
  for (const name of Object.keys(REPORTS)) {
    assert.ok(read(site, name).equals(read(received, name)), 'preview and meeting differ: ' + name);
  }
  const browser = await chromium.launch({headless: true});
  const unexpected = [], scans = [], downloaded = [];
  try {
    for (const [root, entry] of [[site, 'index.html'], [received, 'START_HERE.html']]) {
      read(root, entry);
      const url = file => pathToFileURL(path.join(root, file)).href;
      for (const javaScriptEnabled of [false, true]) {
        const context = await browser.newContext({offline: true, javaScriptEnabled, serviceWorkers: 'block',
          reducedMotion: 'reduce', acceptDownloads: root === site && !javaScriptEnabled});
        let requestingZip = false;
        try {
          await context.route('**/*', route => {
            const requested = route.request().url();
            if (requested === url(entry) || (!javaScriptEnabled && requested === url('placement.html')) ||
                (requestingZip && requested === url(ZIP))) return route.continue();
            unexpected.push(requested);
            return route.abort();
          });
          await context.routeWebSocket('**/*', socket => {unexpected.push(socket.url()); socket.close();});
          const page = await context.newPage();
          page.setDefaultTimeout(5000);
          page.on('console', message => unexpected.push(message.text()));
          page.on('pageerror', error => unexpected.push(error.message));
          page.on('popup', popup => {unexpected.push('popup'); popup.close();});
          page.on('dialog', dialog => {unexpected.push('dialog'); dialog.dismiss();});
          page.on('download', item => {
            if (!requestingZip) unexpected.push('unrequested download');
            downloaded.push(item.suggestedFilename());
          });
          for (const width of [1280, 320]) {
            await page.setViewportSize({width, height: 900});
            await page.goto(url(entry));
            await landing(page, entry, archive, digest);
            if (javaScriptEnabled) {
              scans.push(await scan(page, entry + ' ' + width));
              continue;
            }
            if (root === site && width === 320) {
              await tabTo(page, ZIP);
              requestingZip = true;
              const [item] = await Promise.all([page.waitForEvent('download'), page.keyboard.press('Enter')]);
              assert.equal(item.url(), url(ZIP));
              assert.equal(await item.failure(), null);
              const file = await item.path();
              assert.equal(fs.statSync(file).size, archive.length);
              assert.ok(fs.readFileSync(file).equals(archive), 'native download differs from the tested archive');
              requestingZip = false;
            }
            await tabTo(page, 'placement.html');
            await Promise.all([page.waitForURL(url('placement.html')), page.keyboard.press('Enter')]);
            assert.match(await page.locator('[aria-current="page"]').innerText(), REPORTS['placement.html']);
            await page.goBack();
            assert.equal(page.url(), url(entry));
            assert.ok(await page.locator('main h1').isVisible());
          }
        } finally { await context.close(); }
      }
    }
    assert.deepEqual(unexpected, [], 'unexpected resource request or browser event');
    assert.deepEqual(downloaded, [ZIP]);
    console.log(JSON.stringify({browser: browser.version(), axe: require('axe-core/package.json').version,
      scans, downloaded, sha256: digest, keyboard_scripts: 'disabled',
      boundary: 'Synthetic local navigation and download checks only; not conformance or sender authentication.'}));
  } finally { await browser.close(); }
}

module.exports = {main};
if (require.main === module) main().catch(error => {console.error(error); process.exitCode = 2;});
