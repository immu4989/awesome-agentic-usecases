// Trusted local synthetic previews only. Never extract or execute the downloaded ZIP.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const AXE = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const sha = raw => createHash('sha256').update(raw).digest('hex');

function read(root, name, limit = 2_000_000) {
  const file = path.join(root, name), stat = fs.lstatSync(file);
  assert.ok(stat.isFile() && !stat.isSymbolicLink() && stat.size <= limit,
    `bounded regular preview input required: ${name}`);
  return fs.readFileSync(file);
}

async function reflow(page, label) {
  const issues = await page.evaluate(() => {
    const rows = [];
    if (document.documentElement.scrollWidth > innerWidth + 1) {
      rows.push({kind: 'page', width: document.documentElement.scrollWidth, viewport: innerWidth});
    }
    for (const node of document.querySelectorAll('a,summary,select,button,h1,h2,h3,p,code')) {
      for (const box of node.getClientRects()) {
        if (box.width && (box.left < -1 || box.right > innerWidth + 1)) {
          rows.push({tag: node.tagName, id: node.id, left: box.left, right: box.right,
            text: node.textContent.slice(0, 100)});
        }
      }
    }
    return rows;
  });
  assert.deepEqual(issues, [], `${label}: horizontal overflow`);
}

async function focusByTab(page, selector) {
  const budget = await page.locator('a[href],summary,select,button,input,textarea,[tabindex="0"]').count() + 4;
  for (let step = 0; step < budget; step++) {
    await page.keyboard.press('Tab');
    if (await page.locator(selector).evaluate(node => node === document.activeElement)) {
      assert.ok(await page.locator(selector).evaluate(node =>
        parseFloat(getComputedStyle(node).outlineWidth) >= 2), `keyboard focus invisible: ${selector}`);
      return;
    }
  }
  assert.fail(`native Tab did not reach ${selector}`);
}

async function scan(page, label) {
  const meta = page.locator('meta[http-equiv="Content-Security-Policy"]');
  const policy = await meta.getAttribute('content');
  assert.ok(policy.includes("default-src 'none'"), 'production CSP required');
  await page.evaluate(AXE); // Authorized test engine only, with production CSP unchanged.
  const result = await page.evaluate(async () => {
    const r = await window.axe.run(document, {preload: false,
      runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}});
    const brief = rows => rows.map(row => ({id: row.id,
      nodes: row.nodes.map(node => ({target: node.target, reason: node.failureSummary}))}));
    return {violations: brief(r.violations), incomplete: brief(r.incomplete), passes: r.passes.length};
  });
  assert.deepEqual(result.violations, [], `${label}: axe violations`);
  assert.deepEqual(result.incomplete, [], `${label}: incomplete axe checks`);
  assert.ok(result.passes > 0);
  assert.equal(await meta.getAttribute('content'), policy);
  return {label, ...result};
}

async function download(page, state, selector, filename, limit) {
  const before = state.downloads;
  state.requested = true;
  try {
    await focusByTab(page, selector);
    const pending = page.waitForEvent('download', {timeout: 5000});
    await page.keyboard.press('Enter');
    const item = await pending;
    assert.equal(item.suggestedFilename(), filename);
    assert.equal(await item.failure(), null);
    assert.equal(state.downloads, before + 1);
    const stream = await item.createReadStream(), chunks = [];
    assert.ok(stream, 'actual native browser download required');
    let size = 0;
    for await (const chunk of stream) {
      size += chunk.length;
      assert.ok(size <= limit, 'download exceeds expected bound');
      chunks.push(chunk);
    }
    return {item, raw: Buffer.concat(chunks)};
  } finally { state.requested = false; }
}

async function saveComparison(browser, originals, destination) {
  // Test the web-only download on a real same-origin link. Chromium handles
  // downloads outside route.fulfill, and file: links can be cross-origin.
  const hits = [], unexpected = [];
  const server = http.createServer((request, response) => {
    const page = request.url === '/' ? 'index.html' : request.url === '/compare.html' ? 'compare.html' : null;
    if (request.method !== 'GET' || !page) return response.writeHead(404).end();
    hits.push(page);
    response.writeHead(200, {'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store'});
    response.end(originals[page]);
  });
  const web = await browser.newContext({serviceWorkers: 'block', acceptDownloads: true, javaScriptEnabled: false});
  try {
    await new Promise((resolve, reject) => server.once('error', reject).listen(0, '127.0.0.1', resolve));
    const base = 'http://127.0.0.1:' + server.address().port + '/';
    await web.route('**/*', route => {
      const request = route.request();
      if (request.method() === 'GET' && [base, base + 'compare.html'].includes(request.url())) return route.continue();
      unexpected.push(request.url());
      return route.abort();
    });
    const page = await web.newPage(), state = {requested: false, downloads: 0};
    page.on('download', item => {
      state.downloads++;
      if (!state.requested) unexpected.push(item.suggestedFilename());
    });
    await page.goto(base);
    const result = await download(page, state, 'a[download][href="./compare.html"]', 'compare.html', 2_000_000);
    assert.deepEqual(result.raw, originals['compare.html']);
    await result.item.saveAs(destination);
    assert.deepEqual(read(path.dirname(destination), 'compare.html'), originals['compare.html']);
    assert.deepEqual(hits, ['index.html', 'compare.html']);
    assert.deepEqual(unexpected, []);
  } finally {
    await web.close();
    if (server.listening) await new Promise(resolve => server.close(resolve));
  }
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 2, 'usage: node check-pilot-starter.cjs STARTER NEW_OUT');
  const root = path.resolve(argv[0]), out = path.resolve(argv[1]);
  assert.ok(fs.lstatSync(root).isDirectory() && !fs.lstatSync(root).isSymbolicLink());
  assert.ok(out !== root && !out.startsWith(root + path.sep) && !root.startsWith(out + path.sep));
  assert.equal(fs.lstatSync(out, {throwIfNoEntry: false}), undefined, 'output must be new');
  assert.ok(fs.lstatSync(path.dirname(out)).isDirectory() && !fs.lstatSync(path.dirname(out)).isSymbolicLink());
  const names = ['index.html', 'agreement.html', 'compare.html', 'pilot-starter.zip', 'SHA256SUMS', 'build.json',
    'practice/index.html', 'practice/cases.json', 'practice/worksheet.json'];
  const originals = Object.fromEntries(names.map(name => [name, read(root, name,
    name.endsWith('.zip') ? 16_000_000 : 2_000_000)]));
  const archiveHash = sha(originals['pilot-starter.zip']);
  const build = JSON.parse(originals['build.json']);
  assert.equal(build.zip_sha256, archiveHash);
  assert.equal(build.agreement_sha256, sha(originals['agreement.html']));
  assert.equal(build.compare_sha256, sha(originals['compare.html']));
  assert.ok(typeof build.source_commit === 'string' && build.source_commit.length > 0);
  assert.ok(originals.SHA256SUMS.toString('utf8').split(/\r?\n/).some(line =>
    line === `${archiveHash}  pilot-starter.zip`), 'checksum sidecar must bind the exact ZIP');
  const landing = pathToFileURL(path.join(root, 'index.html')).href;
  const practice = pathToFileURL(path.join(root, 'practice/index.html')).href;
  const agreement = pathToFileURL(path.join(root, 'agreement.html')).href;
  const saved = path.join(out, 'compare.html');
  const zipURL = pathToFileURL(path.join(root, 'pilot-starter.zip')).href;
  const browser = await chromium.launch({headless: true});
  const context = await browser.newContext({offline: true, serviceWorkers: 'block', acceptDownloads: true,
    reducedMotion: 'reduce'});
  const denied = [], errors = [], unsolicited = [], scans = [];
  const state = {requested: false, downloads: 0};
  try {
    fs.mkdirSync(out);
    await context.route('**/*', route => {
      const url = route.request().url();
      if ([landing, practice, agreement, zipURL, pathToFileURL(saved).href].includes(url)) return route.continue();
      denied.push(route.request().url()); return route.abort();
    });
    await context.routeWebSocket('**/*', socket => {denied.push(socket.url()); socket.close();});
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    page.on('popup', popup => {unsolicited.push('popup'); popup.close();});
    page.on('dialog', async dialog => {unsolicited.push('dialog'); await dialog.dismiss();});
    page.on('download', item => {
      state.downloads++;
      if (!state.requested) unsolicited.push(item.suggestedFilename());
    });
    let ids;
    for (const width of [1280, 320]) {
      await page.setViewportSize({width, height: 900});
      await page.goto(landing);
      assert.equal(await page.locator('script').count(), 0, 'starter landing must remain script-free');
      assert.equal(await page.locator('.hash code').textContent(), archiveHash);
      assert.equal(await page.locator('details').count(), 1);
      assert.equal(await page.locator('details').evaluate(node => node.open), false);
      await reflow(page, `landing closed ${width}`);
      scans.push(await scan(page, `landing closed ${width}`));
      await focusByTab(page, 'details summary');
      await page.keyboard.press('Enter');
      assert.equal(await page.locator('details').evaluate(node => node.open), true);
      assert.equal(await page.locator('details p').isVisible(), true);
      assert.match(await page.locator('details p').textContent(), /A is supported\. B is contradicted\./);
      await reflow(page, `landing expanded ${width}`);
      scans.push(await scan(page, `landing expanded ${width}`));
      await page.keyboard.press('Space');
      assert.equal(await page.locator('details').evaluate(node => node.open), false);
      await focusByTab(page, 'a[href="practice/index.html"]');
      await Promise.all([page.waitForURL(practice), page.keyboard.press('Enter')]);
      assert.equal(await page.locator('select[data-case]').count(), 20);
      const current = await page.locator('select[data-case]').evaluateAll(nodes => nodes.map(node => node.dataset.case));
      assert.equal(new Set(current).size, 20);
      current.forEach(id => assert.match(id, /^[a-f0-9]{16}$/));
      if (ids) assert.deepEqual(current, ids); else ids = current;
      assert.deepEqual(await page.locator('select[data-case]').evaluateAll(nodes => nodes.map(node => node.value)),
        Array(20).fill(''));
      await focusByTab(page, `#response-${ids[0]}`);
      await reflow(page, `practice ${width}`);
      scans.push(await scan(page, `practice ${width}`));
      await page.goto(landing);
      await focusByTab(page, 'a[href="agreement.html"]');
      await Promise.all([page.waitForURL(agreement), page.keyboard.press('Enter')]);
      assert.equal(await page.locator('script').count(), 0);
      for (const id of ['initial', 'latest', 'debrief']) {
        assert.equal(await page.locator('#' + id).isVisible(), true);
      }
      const checkpoints = page.locator('.twins section');
      assert.equal(await checkpoints.count(), 2);
      for (const [index, misses] of [[0, 10], [1, 0]]) {
        const text = await checkpoints.nth(index).innerText();
        assert.ok(text.includes('Agreement among decided: 20/20'));
        assert.ok(text.includes('Both missed a defect: ' + misses + '/10'));
        assert.equal(await page.locator('table').nth(index).locator('tbody tr').count(), 20);
      }
      await focusByTab(page, 'a[href="#latest"]');
      await page.keyboard.press('Enter');
      assert.equal(await page.evaluate(() => document.activeElement.id), 'latest');
      await reflow(page, `agreement ${width}`);
      scans.push(await scan(page, `agreement ${width}`));
    }
    assert.equal(state.downloads, 0, 'navigation and disclosures must not download');
    await saveComparison(browser, originals, saved);
    // Only an exact copy of our trusted generated page is opened, with networking disabled.
    await page.goto(pathToFileURL(saved).href);
    await focusByTab(page, '#example');
    await page.keyboard.press('Enter');
    assert.equal(await page.locator('#initial-missed').innerText(), '10/10');
    assert.equal(await page.locator('#latest-missed').innerText(), '0/10');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'headline');
    await page.goto(landing);
    const zip = await download(page, state, 'a[download][href="pilot-starter.zip"]', 'pilot-starter.zip', 16_000_000);
    assert.deepEqual(zip.raw, originals['pilot-starter.zip'], 'native ZIP download differs from preview bytes');
    assert.equal(sha(zip.raw), build.zip_sha256);
    await zip.item.delete(); // Only the test-requested browser temporary copy; no extraction.
    await focusByTab(page, 'a[href="practice/index.html"]');
    await Promise.all([page.waitForURL(practice), page.keyboard.press('Enter')]);
    await focusByTab(page, `#response-${ids[0]}`);
    await page.keyboard.press('s'); // Native select typeahead, then change-event commit.
    await page.keyboard.press('Tab');
    assert.equal(await page.locator(`#response-${ids[0]}`).inputValue(), 'supported');
    assert.match(await page.locator('#progress').textContent(), /^1 of 20 responses recorded/);
    assert.equal(await page.locator('#round').inputValue(), '1');
    await reflow(page, 'practice edited 320');
    const response = await download(page, state, '#download', 'round-1.json', 2_000_000);
    const parsed = JSON.parse(response.raw.toString('utf8'));
    assert.deepEqual(parsed, {schema: 'aau-pilot-response/1.0', form_sha256: sha(originals['practice/cases.json']),
      round: 1, judgments: Object.fromEntries(ids.map((id, index) => [id, index ? null : 'supported']))});
    await response.item.saveAs(path.join(out, 'round-1.json'));
    assert.deepEqual(fs.readFileSync(path.join(out, 'round-1.json')), response.raw);
    await response.item.delete();
    assert.equal(state.downloads, 2);
    assert.deepEqual(denied, [], 'unexpected resource or network request');
    assert.deepEqual(errors, [], 'page script error');
    assert.deepEqual(unsolicited, [], 'unrequested browser action');
    names.forEach(name => assert.deepEqual(read(root, name, name.endsWith('.zip') ? 16_000_000 : 2_000_000), originals[name]));
    assert.deepEqual(fs.readdirSync(out).sort(), ['compare.html', 'round-1.json']);
    console.log(JSON.stringify({viewports: [1280, 320], cases: 20, response_rows: 1,
      zip_sha256: archiveHash, zip_bytes: zip.raw.length, browser: browser.version(),
      axe: require('axe-core/package.json').version, scans,
      boundary: 'Synthetic offline browser checks only; no ZIP extraction, human study, independent blinding or accessibility conformance.'}));
  } finally { await context.close(); await browser.close(); }
}

module.exports = {main};
if (require.main === module) main().catch(error => {console.error(error); process.exitCode = 2;});
