// Fixed public teaching form only. Use one real worksheet download; keep other trials in memory.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const {judgment, read, focusByTab, reflow, scan} = require('./check-pilot-self.cjs');
const sha = (raw, encoding = 'hex') => createHash('sha256').update(raw).digest(encoding);

async function activate(page, selector) {
  await focusByTab(page, selector);
  await page.keyboard.press('Enter');
}

async function cleared(page) {
  assert.ok(await page.locator('#results').isHidden(), 'old results must disappear');
  assert.equal(await page.locator('#cases details, #scores article').count(), 0, 'stale feedback retained');
}

async function emptyInputs(page) {
  assert.deepEqual(await page.locator('input[type=file]').evaluateAll(nodes => nodes.map(n => n.files.length)), [0, 0]);
  assert.ok(await page.locator('#compare').isDisabled());
}

async function select(page, side, files) {
  await focusByTab(page, '#' + side);
  await page.locator('#' + side).setInputFiles(files);
  await cleared(page);
}

async function submit(page, invalidSide) {
  assert.ok(await page.locator('#compare').isEnabled());
  await activate(page, '#compare');
  if (!invalidSide) {
    await page.locator('#results').waitFor({state: 'visible'});
    return;
  }
  await page.locator('#message.error').waitFor({state: 'visible'});
  const message = await page.locator('#message').innerText();
  assert.match(message, /cannot compare/i);
  assert.match(message, new RegExp(invalidSide, 'i'));
  assert.equal(await page.locator('#' + invalidSide).getAttribute('aria-invalid'), 'true');
  await cleared(page);
}

async function checkpoint(page, view, agreement, decided, missed) {
  const values = {agreement, decided: decided + '/20', missed: missed + '/10'};
  for (const [name, expected] of Object.entries(values)) {
    const field = page.locator('#' + view + '-' + name);
    assert.ok(await field.isVisible(), view + ' ' + name + ' hidden');
    assert.equal((await field.innerText()).trim(), expected, view + ' ' + name);
  }
}

async function clearWhileReading(page) {
  // Hold each real read's completion, not the page's scoring logic or its generation counter.
  const release = await page.evaluateHandle(() => {
    const original = File.prototype.arrayBuffer, pending = [];
    const descriptor = Object.getOwnPropertyDescriptor(File.prototype, 'arrayBuffer');
    File.prototype.arrayBuffer = function () {
      const bytes = original.call(this);
      return new Promise(resolve => pending.push(async () => resolve(await bytes)));
    };
    return async () => {
      if (descriptor) Object.defineProperty(File.prototype, 'arrayBuffer', descriptor);
      else delete File.prototype.arrayBuffer;
      await Promise.all(pending.map(resume => resume()));
      // Flush the comparison's promise chain before checking whether stale UI came back.
      await new Promise(requestAnimationFrame);
      return pending.length;
    };
  });
  await activate(page, '#compare');
  await activate(page, '#clear');
  await emptyInputs(page);
  await cleared(page);
  const message = await page.locator('#message').innerText();
  assert.equal(await release.evaluate(resume => resume()), 2, 'both reads must have been pending');
  await release.dispose();
  await cleared(page);
  await emptyInputs(page);
  assert.equal(await page.locator('#message').innerText(), message, 'late read overwrote clear status');
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 2, 'usage: node check-pilot-compare.cjs SITE ROUND1');
  const [site, response] = argv.map(value => path.resolve(value));
  assert.ok(fs.lstatSync(site).isDirectory());
  const file = name => path.join(site, name);
  const originals = new Map(['index.html', 'compare.html', 'practice/cases.json', 'build.json']
    .map(name => [file(name), read(file(name), 2_000_000)]));
  const raw = read(response, 8192);
  originals.set(response, raw);
  const cases = originals.get(file('practice/cases.json'));
  const key = Object.fromEntries(JSON.parse(cases).cases.map(row => [row.case_id, judgment(row)]));
  const ids = Object.keys(key), first = JSON.parse(raw);
  assert.equal(ids.length, 20);
  assert.equal(Object.values(key).filter(v => v === 'supported').length, 10);
  const fill = choice => Object.fromEntries(ids.map(id => [id, choice]));
  const blank = fill(null), allYes = fill('supported');
  assert.deepEqual(first, {schema: 'aau-pilot-response/1.0', form_sha256: sha(cases),
    round: 1, judgments: {...blank, [ids[0]]: 'supported'}});
  assert.equal(raw.toString(), JSON.stringify(first, null, 2));
  assert.equal(JSON.parse(originals.get(file('build.json'))).compare_sha256, sha(originals.get(file('compare.html'))));
  const marker = 'PRIVATE_SYNTHETIC_ONLY';
  const payload = text => ({name: marker + '.json', mimeType: 'application/json', buffer: Buffer.from(text)});
  const sheet = (round, judgments = blank) => payload(JSON.stringify({...first, round, judgments}, null, 2));
  const invalids = [
    ['wrong form', [payload(JSON.stringify({...first, form_sha256: '0'.repeat(64)}, null, 2))]],
    ['duplicate round', [sheet(1), sheet(1, key)]],
    ['gap', [sheet(1), sheet(3)]],
    ['six files', [1, 2, 3, 4, 5, 5].map(round => sheet(round))],
    ['duplicate key', [payload(raw.toString().replace('"round": 1,', '"round": 1,\n  "round": 1,'))]],
    ['oversize', [payload(' '.repeat(8193))]],
    ['invalid choice', [sheet(1, {...blank, [ids[0]]: marker + '<img src=x>'})]],
  ];
  const landing = pathToFileURL(file('index.html')).href, compare = pathToFileURL(file('compare.html')).href;
  const browser = await chromium.launch({headless: true});
  const context = await browser.newContext({offline: true, serviceWorkers: 'block', acceptDownloads: false,
    reducedMotion: 'reduce'});
  const issues = [], scans = [];
  try {
    await context.route('**/*', route => {
      const request = route.request();
      if (request.method() === 'GET' && [landing, compare].includes(request.url())) return route.continue();
      issues.push('unexpected request'); return route.abort();
    });
    await context.routeWebSocket('**/*', socket => {issues.push('socket'); socket.close();});
    const page = await context.newPage();
    page.setDefaultTimeout(5000);
    page.on('pageerror', error => issues.push(error.message));
    page.on('popup', popup => {issues.push('popup'); popup.close();});
    page.on('dialog', async dialog => {issues.push('dialog'); await dialog.dismiss();});
    page.on('download', () => issues.push('download'));
    page.on('console', message => {if (message.text().includes(marker)) issues.push('file data logged');});
    for (const width of [1280, 320]) {
      await page.setViewportSize({width, height: 900});
      await page.goto(landing);
      await Promise.all([page.waitForURL(compare), activate(page, 'a[href="compare.html"]')]);
      assert.equal(await page.locator('#message').getAttribute('role'), 'status');
      assert.equal(await page.locator('input[type=file][multiple]').count(), 2);
      const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
      const script = await page.locator('script').textContent();
      assert.ok(policy.split(';').map(s => s.trim()).includes("script-src 'sha256-" + sha(script, 'base64') + "'"));
      await emptyInputs(page);
      await cleared(page);
      await reflow(page, 'ready ' + width);
      scans.push(await scan(page, 'ready ' + width));

      await select(page, 'left', [response]);
      assert.ok(await page.locator('#compare').isDisabled());
      await select(page, 'right', [response]);
      await submit(page);
      assert.ok(await page.locator('#identical').isVisible());
      for (const view of ['initial', 'latest']) {
        await checkpoint(page, view, '1/1', 1, key[ids[0]] === 'supported' ? 0 : 1);
      }
      await activate(page, '#example');
      await emptyInputs(page);
      await checkpoint(page, 'initial', '20/20', 20, 10);
      await checkpoint(page, 'latest', '20/20', 20, 0);
      const summaries = page.locator('#cases details summary');
      assert.equal(await summaries.count(), 10);
      for (let i = 0; i < 10; i++) {
        await activate(page, summaries.nth(i));
        assert.ok(await summaries.nth(i).evaluate(node => node.parentElement.open));
      }
      await reflow(page, 'all pairs open ' + width);
      scans.push(await scan(page, 'all pairs open ' + width));
      await activate(page, '#clear');
      await emptyInputs(page);
      await cleared(page);
    }

    await select(page, 'right', [sheet(1)]);
    assert.ok(await page.locator('#compare').isDisabled());
    await select(page, 'left', [sheet(1)]);
    await submit(page);
    for (const view of ['initial', 'latest']) await checkpoint(page, view, 'Not available', 0, 0);
    await reflow(page, 'no joint decisions 320');

    // Reversed, unequal histories. Blank retries retain decisions; explicit unresolved ones replace them.
    const defect = ids.find(id => key[id] !== 'supported'), control = ids.find(id => key[id] === 'supported');
    await select(page, 'left', [sheet(2, key), sheet(1, allYes)]);
    await select(page, 'right', [sheet(5), sheet(4, {...blank, [control]: 'abandoned'}),
      sheet(3, {...blank, [defect]: 'unknown'}), sheet(2), sheet(1, allYes)]);
    await submit(page);
    assert.ok(await page.locator('#identical').isHidden());
    await checkpoint(page, 'initial', '20/20', 20, 10);
    await checkpoint(page, 'latest', '9/18', 18, 0);
    assert.ok(!(await page.locator('body').textContent()).includes(marker));
    await reflow(page, 'partial retry 320');
    // Distinct negative reasons can still be a shared false alert on a supported control.
    await select(page, 'left', [sheet(1, {...key, [control]: 'insufficient'})]);
    await select(page, 'right', [sheet(1, {...key, [control]: 'wrong_source'})]);
    await submit(page);
    await checkpoint(page, 'initial', '19/20', 20, 0);
    assert.equal(await page.locator('#initial-alerts').innerText(), '1/10');
    for (const [index, [label, files]] of invalids.entries()) {
      const side = index % 2 ? 'left' : 'right';
      await select(page, side, files);
      await submit(page, side);
      assert.ok(!(await page.locator('body').textContent()).includes(marker), label + ': file data reflected');
      assert.equal(await page.locator('img').count(), 0);
      await reflow(page, 'rejected ' + label);
      if (!index) scans.push(await scan(page, 'rejected 320'));
      await select(page, side, [response]);
      await submit(page); // Each rejection must clear a real prior comparison and permit recovery.
    }
    assert.ok(await page.locator('#identical').isVisible());
    assert.deepEqual(await page.evaluate(async () => [localStorage.length, sessionStorage.length,
      (await indexedDB.databases()).length, document.cookie]), [0, 0, 0, '']);
    await clearWhileReading(page);
    await select(page, 'left', [response]);
    await select(page, 'right', [response]);
    await submit(page);
    await page.reload();
    await emptyInputs(page);
    await cleared(page);
    assert.deepEqual(issues, []);
    for (const [filename, original] of originals) assert.deepEqual(read(filename, 2_000_000), original);
    console.log(JSON.stringify({browser: browser.version(), axe: require('axe-core/package.json').version,
      viewports: [1280, 320], scans, rejected: invalids.map(([label]) => label), pairs: 10,
      boundary: 'Offline synthetic interaction checks, not independent reviewer evidence or accessibility conformance.'}));
  } finally { await context.close(); await browser.close(); }
}

module.exports = {main};
if (require.main === module) main().catch(error => {console.error(error); process.exitCode = 2;});
