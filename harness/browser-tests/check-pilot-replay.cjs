// Trusted publication builds only. Download the three artifacts; never execute their contents.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const {read, reflow, focusByTab, scan} = require('./check-pilot-self.cjs');

const LINKS = ['pilot-replay.zip', '../pilot-guide/pilot-field-guide.zip',
  '../evaluator-workbook/evaluator-start.zip'];
const BOUND = 64_000_000;
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const COMMAND = 'python3 -I -B -S pilot-replay/harness/tools/replay_pilot_pair.py';

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 2, 'usage: node check-pilot-replay.cjs SITE NEW_DOWNLOAD_FOLDER');
  const [root, out] = argv.map(item => path.resolve(item));
  assert.ok(fs.lstatSync(root).isDirectory());
  fs.mkdirSync(out);
  const url = name => pathToFileURL(path.resolve(root, name)).href;
  const build = JSON.parse(read(path.join(root, 'build.json'), 2_000_000));
  assert.equal(build.schema, 'aau-pilot-replay-downloads/1.0');
  assert.match(build.source_commit, /^[0-9a-f]{40}$/);
  assert.match(build.source_url, /^https:\/\/github\.com\/[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+\/commit\/[0-9a-f]{40}$/);
  assert.ok(build.source_url.endsWith('/' + build.source_commit));
  const names = LINKS.map(item => path.basename(item));
  assert.deepEqual(Object.keys(build.downloads).sort(), [...names].sort());
  const hashes = LINKS.map((link, i) => {
    const bytes = read(path.resolve(root, link), BOUND), hash = digest(bytes);
    assert.deepEqual(build.downloads[names[i]], {sha256: hash, bytes: bytes.length});
    return hash;
  });
  assert.equal(read(path.join(root, 'SHA256SUMS'), 1024).toString(),
    names.map((name, i) => hashes[i] + '  ' + name + '\n').join(''));
  const scans = [], unexpected = [];
  const browser = await chromium.launch({headless: true});
  try {
    for (const javaScriptEnabled of [false, true]) {
      const context = await browser.newContext({javaScriptEnabled, offline: true, serviceWorkers: 'block',
        reducedMotion: 'reduce', acceptDownloads: true});
      try {
        let allowed = url('index.html'), expected = null;
        await context.route('**/*', route => {
          if (route.request().url() === allowed) return route.continue();
          unexpected.push(route.request().url()); return route.abort();
        });
        const page = await context.newPage();
        page.on('pageerror', e => unexpected.push(e.message));
        page.on('console', m => unexpected.push(m.text()));
        page.on('popup', p => { unexpected.push('popup'); p.close(); });
        page.on('download', d => {
          if (!expected || d.url() !== expected) unexpected.push('unsolicited download');
          expected = null;
        });
        for (const width of [1280, 320]) {
          await page.setViewportSize({width, height: 900});
          allowed = url('index.html');
          await page.goto(allowed);
          assert.equal(await page.locator('main h1').count(), 1);
          assert.equal(await page.locator('script,form,iframe,img,link,object,embed,style[src]').count(), 0);
          assert.deepEqual(await page.locator('a').evaluateAll(links => links.map(a => a.getAttribute('href'))),
            [...LINKS, 'SHA256SUMS', 'build.json', build.source_url]);
          assert.deepEqual(await page.locator('a[download]').evaluateAll(links => links.map(a => a.getAttribute('href'))), LINKS);
          assert.deepEqual(await page.locator('.hash code').allTextContents(), hashes);
          assert.deepEqual(await page.locator('pre code').allTextContents(), [
            COMMAND + ' receive --guide pilot-field-guide.zip --workbook evaluator-start.zip --out meeting',
            COMMAND + ' verify-folder meeting']);
          await reflow(page, 'pilot replay ' + width);
          if (javaScriptEnabled) {
            scans.push(await scan(page, 'pilot replay ' + width));
            continue;
          }
          for (const [i, link] of LINKS.entries()) {
            await focusByTab(page, page.locator('a[download]').nth(i));
            allowed = expected = url(link);
            const [download] = await Promise.all([page.waitForEvent('download'), page.keyboard.press('Enter')]);
            assert.equal(download.suggestedFilename(), names[i]);
            assert.equal(await download.failure(), null);
            assert.equal(digest(read(await download.path(), BOUND)), hashes[i]);
            if (width === 320) await download.saveAs(path.join(out, names[i]));
          }
          for (const selector of ['a[href="SHA256SUMS"]', 'a[href="build.json"]', 'a[rel="noreferrer"]']) {
            await focusByTab(page, selector);
          }
        }
      } finally { await context.close(); }
    }
    assert.deepEqual(unexpected, []);
    assert.deepEqual(fs.readdirSync(out).sort(), [...names].sort());
    console.log(JSON.stringify({scans, downloads: names, keyboard: [1280, 320], scripts: 'disabled for downloads'}));
  } finally { await browser.close(); }
}

if (require.main === module) main().catch(error => {console.error(error); process.exitCode = 2;});
