// Trusted synthetic kits only: browser mechanics are not human-study evidence.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const AXE = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const VALUES = ['', 'supported', 'contradicted', 'insufficient', 'wrong_source', 'unknown', 'abandoned'];

function regular(filename) {
  const stat = fs.lstatSync(filename);
  assert.ok(stat.isFile() && !stat.isSymbolicLink() && stat.size <= 2_000_000,
    'bounded regular trusted input required');
  return filename;
}

async function reflow(page, label) {
  const issues = await page.evaluate(() => {
    const rows = [];
    if (document.documentElement.scrollWidth > innerWidth + 1) {
      rows.push({kind: 'page', width: document.documentElement.scrollWidth, viewport: innerWidth});
    }
    for (const node of document.querySelectorAll('select,button,h1,h2,h3,p')) {
      const box = node.getBoundingClientRect();
      if (box.width && (box.left < -1 || box.right > innerWidth + 1)) {
        rows.push({tag: node.tagName, id: node.id, left: box.left, right: box.right,
          text: node.textContent.slice(0, 100)});
      }
    }
    return rows;
  });
  assert.deepEqual(issues, [], `${label}: viewport overflow`);
}

async function keyboard(page) {
  const selector = 'a[href],button,select,summary,textarea,input:not([type="hidden"]),[tabindex="0"]';
  const expected = await page.locator(selector).evaluateAll(nodes => nodes.map((node, index) =>
    !node.disabled && node.getBoundingClientRect().width ? index : -1).filter(index => index >= 0));
  const reached = new Set();
  for (let n = 0; n < expected.length + 4; n++) {
    await page.keyboard.press('Tab');
    const focus = await page.evaluate(selector => {
      const node = document.activeElement;
      return {index: [...document.querySelectorAll(selector)].indexOf(node),
        outline: parseFloat(getComputedStyle(node).outlineWidth), tag: node.tagName};
    }, selector);
    if (expected.includes(focus.index)) {
      reached.add(focus.index);
      assert.ok(focus.outline >= 2, `visible keyboard focus missing on ${focus.tag}`);
    }
  }
  assert.deepEqual([...reached].sort((a, b) => a - b), expected,
    'native tab order omitted an interactive control');
}

async function choose(page, locator, value) {
  const index = await locator.locator('option').evaluateAll((nodes, wanted) =>
    nodes.findIndex(node => node.value === wanted), value);
  assert.ok(index >= 0, `missing choice ${value}`);
  await locator.focus();
  // Native macOS selects can open a menu on ArrowDown. Use the unique label initials.
  await page.keyboard.press(value[0]);
  await page.keyboard.press('Tab');
  assert.equal(await locator.inputValue(), value, 'native keyboard selection failed');
}

async function axe(page, label) {
  const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
  assert.ok(policy && policy.includes("default-src 'none'"), 'production CSP missing');
  // Test-engine evaluation only; no injected script element or bypassCSP.
  await page.evaluate(AXE);
  const scan = await page.evaluate(async () => {
    const result = await window.axe.run(document, {preload: false,
      runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}});
    const brief = rows => rows.map(row => ({id: row.id,
      nodes: row.nodes.map(node => ({target: node.target, reason: node.failureSummary}))}));
    return {violations: brief(result.violations), incomplete: brief(result.incomplete), passes: result.passes.length};
  });
  assert.deepEqual(scan.violations, [], `${label}: axe violations`);
  assert.deepEqual(scan.incomplete, [], `${label}: incomplete axe checks`);
  assert.ok(scan.passes > 0, 'axe did not run applicable checks');
  assert.equal(await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content'), policy);
  return {label, ...scan};
}

async function initialForm(page) {
  const selects = page.locator('select[data-case]');
  assert.equal(await selects.count(), 20);
  const ids = await selects.evaluateAll(nodes => nodes.map(node => node.dataset.case));
  assert.equal(new Set(ids).size, 20);
  for (let n = 0; n < ids.length; n++) {
    assert.match(ids[n], /^[a-f0-9]{16}$/);
    const select = selects.nth(n);
    assert.equal(await select.getAttribute('id'), `response-${ids[n]}`);
    assert.equal(await select.inputValue(), '');
    assert.deepEqual(await select.locator('option').evaluateAll(nodes => nodes.map(node => node.value)), VALUES);
  }
  assert.deepEqual(await page.locator('#round option').evaluateAll(nodes => nodes.map(node => node.value)),
    ['1', '2', '3', '4', '5']);
  assert.equal(await page.locator('#round').inputValue(), '1');
  const progress = page.locator('#progress');
  assert.ok(['polite', 'assertive'].includes(await progress.getAttribute('aria-live'))
    || (await progress.getAttribute('role') === 'status' && await progress.getAttribute('aria-live') !== 'off'),
    'progress must be a live status');
  const text = await progress.textContent();
  assert.match(text, /\b0\b/);
  assert.match(text, /\b20\b/);
  return {ids, text};
}

async function download(page, state, ids, round, selected, out) {
  state.requested = true;
  const before = state.downloads;
  try {
    const pending = page.waitForEvent('download', {timeout: 5000});
    await page.locator('#download').focus();
    await page.keyboard.press('Enter');
    const item = await pending;
    assert.equal(item.suggestedFilename(), `round-${round}.json`);
    assert.equal(await item.failure(), null);
    assert.equal(state.downloads, before + 1, 'one action must cause one download');
    const stream = await item.createReadStream(), chunks = [];
    assert.ok(stream, 'real browser download stream required');
    let bytes = 0;
    for await (const chunk of stream) {
      bytes += chunk.length;
      assert.ok(bytes <= 2_000_000);
      chunks.push(chunk);
    }
    const raw = Buffer.concat(chunks), response = JSON.parse(raw.toString('utf8'));
    assert.deepEqual(Object.keys(response).sort(), ['form_sha256', 'judgments', 'round', 'schema']);
    assert.equal(response.schema, 'aau-pilot-response/1.0');
    assert.equal(response.round, round);
    assert.match(response.form_sha256, /^[a-f0-9]{64}$/);
    assert.equal(response.form_sha256, state.formPin, 'response must bind exact supplied cases bytes');
    assert.deepEqual(response.judgments, Object.fromEntries(ids.map(id => [id, selected[id] ?? null])),
      'download must retain all 20 cases without inventing or carrying forward responses');
    const destination = path.join(out, `round-${round}.json`);
    assert.equal(fs.lstatSync(destination, {throwIfNoEntry: false}), undefined);
    await item.saveAs(destination);
    assert.deepEqual(fs.readFileSync(destination), raw);
    await item.delete();
    return response.form_sha256;
  } finally { state.requested = false; }
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 2, 'usage: node check-pilot-exercise.cjs KIT NEW_OUT');
  const root = path.resolve(argv[0]), out = path.resolve(argv[1]);
  assert.ok(fs.lstatSync(root).isDirectory() && !fs.lstatSync(root).isSymbolicLink());
  assert.ok(out !== root && !out.startsWith(root + path.sep) && !root.startsWith(out + path.sep),
    'output and kit must not overlap');
  assert.equal(fs.lstatSync(out, {throwIfNoEntry: false}), undefined, 'output must be new');
  assert.ok(fs.lstatSync(path.dirname(out)).isDirectory() && !fs.lstatSync(path.dirname(out)).isSymbolicLink());
  const files = ['participant/index.html', 'evaluator/debrief.html'].map(name => regular(path.join(root, name)));
  const original = files.map(filename => fs.readFileSync(filename));
  const casesFile = regular(path.join(root, 'participant/cases.json'));
  const casesRaw = fs.readFileSync(casesFile);
  const browser = await chromium.launch({headless: true});
  const context = await browser.newContext({offline: true, serviceWorkers: 'block', acceptDownloads: true,
    reducedMotion: 'reduce'});
  const denied = [], errors = [], unsolicited = [], scans = [];
  const state = {requested: false, downloads: 0,
    formPin: createHash('sha256').update(casesRaw).digest('hex')};
  try {
    fs.mkdirSync(out);
    const allowed = new Set(files.map(filename => pathToFileURL(filename).href));
    await context.route('**/*', route => {
      if (allowed.has(route.request().url())) return route.continue();
      denied.push(route.request().url()); return route.abort();
    });
    await context.routeWebSocket('**/*', socket => {denied.push(socket.url()); socket.close();});
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    page.on('dialog', async dialog => {unsolicited.push('dialog'); await dialog.dismiss();});
    page.on('popup', popup => {unsolicited.push('popup'); popup.close();});
    page.on('download', item => {
      state.downloads++;
      if (!state.requested) unsolicited.push(item.suggestedFilename());
    });
    let expectedIds;
    for (const width of [1280, 320]) {
      await page.setViewportSize({width, height: 900});
      for (const [index, filename] of files.entries()) {
        await page.goto(pathToFileURL(filename).href);
        if (!index) {
          const {ids} = await initialForm(page);
          if (expectedIds) assert.deepEqual(ids, expectedIds); else expectedIds = ids;
        }
        await keyboard(page);
        await reflow(page, `${index ? 'debrief' : 'form'} ${width}`);
        scans.push(await axe(page, `${index ? 'debrief' : 'form'} ${width}`));
      }
    }
    assert.equal(state.downloads, 0, 'navigation or tabbing must not submit');
    await page.goto(pathToFileURL(files[0]).href);
    const {ids, text} = await initialForm(page);
    await choose(page, page.locator(`#response-${ids[0]}`), 'supported');
    await choose(page, page.locator(`#response-${ids[1]}`), 'unknown');
    const progress = await page.locator('#progress').textContent();
    assert.notEqual(progress, text);
    assert.match(progress, /\b2\b/);
    assert.match(progress, /\b20\b/);
    await reflow(page, 'edited form 320');
    const pin = await download(page, state, ids, 1, {[ids[0]]: 'supported', [ids[1]]: 'unknown'}, out);
    await page.goto(pathToFileURL(files[0]).href); // Fresh load must not restore round-one answers.
    assert.deepEqual((await initialForm(page)).ids, ids);
    await choose(page, page.locator('#round'), '2');
    await choose(page, page.locator(`#response-${ids[0]}`), 'abandoned');
    assert.equal(await download(page, state, ids, 2, {[ids[0]]: 'abandoned'}, out), pin);
    assert.equal(state.downloads, 2);
    assert.deepEqual(denied, [], 'unexpected resource or network request');
    assert.deepEqual(errors, [], 'page script error');
    assert.deepEqual(unsolicited, [], 'unrequested browser action');
    files.forEach((filename, index) => assert.deepEqual(fs.readFileSync(filename), original[index]));
    assert.deepEqual(fs.readFileSync(casesFile), casesRaw);
    assert.deepEqual(fs.readdirSync(out).sort(), ['round-1.json', 'round-2.json']);
    console.log(JSON.stringify({cases: 20, rounds: [1, 2], viewports: [1280, 320], scans,
      browser: browser.version(), axe: require('axe-core/package.json').version,
      boundary: 'Synthetic browser regression only; not human performance, verified blinding or accessibility conformance.'}));
  } finally { await context.close(); await browser.close(); }
}

module.exports = {main};
if (require.main === module) main().catch(error => {console.error(error); process.exitCode = 2;});
