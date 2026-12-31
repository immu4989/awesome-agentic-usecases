// Trusted synthetic local previews only; no remote pages or participant submissions.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const AXE = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const sha = raw => createHash('sha256').update(raw).digest('hex');

function read(file, limit) {
  const info = fs.lstatSync(file);
  assert.ok(info.isFile() && !info.isSymbolicLink() && info.size > 0 && info.size <= limit,
    'a bounded regular synthetic input is required');
  return fs.readFileSync(file);
}

// Independent timeline/source oracle, not the page's embedded answer key.
function judgment(row) {
  if (row.requested_run !== row.source_run || row.requested_request !== row.source_request) return 'wrong_source';
  if (row.snapshot_day > row.cutoff_day || row.coverage !== 'complete' || row.through_day < row.deadline_day) {
    return 'insufficient';
  }
  const events = row.events.filter(event => ['fulfilled', 'reopened'].includes(event.kind) &&
    event.occurred_day <= row.deadline_day);
  if (events.some((event, index) => event.available_day > row.cutoff_day ||
      event.kind !== (index % 2 ? 'reopened' : 'fulfilled') ||
      (index && events[index - 1].occurred_day >= event.occurred_day))) return 'insufficient';
  return row.claim === (events.length % 2 ? 'success' : 'failure') ? 'supported' : 'contradicted';
}

async function focusByTab(page, selector) {
  const target = typeof selector === 'string' ? page.locator(selector) : selector;
  const budget = await page.locator('a[href],summary,button,input,[tabindex="0"]').count() + 4;
  for (let step = 0; step <= budget; step++) {
    if (await target.evaluate(node => node === document.activeElement)) {
      assert.ok(await target.evaluate(node => parseFloat(getComputedStyle(node).outlineWidth) >= 2),
        `keyboard focus must be visible: ${selector}`);
      return;
    }
    await page.keyboard.press('Tab');
  }
  assert.fail(`native Tab did not reach ${selector}`);
}

async function reflow(page, label) {
  const issues = await page.evaluate(() => {
    const bad = [];
    if (document.documentElement.scrollWidth > innerWidth + 1) bad.push('page');
    for (const node of document.querySelectorAll('a,summary,input,button,h1,h2,h3,p,code,th,td')) {
      for (const box of node.getClientRects()) {
        if (box.width && (box.left < -1 || box.right > innerWidth + 1)) bad.push(`${node.tagName}#${node.id}`);
      }
    }
    return bad;
  });
  assert.deepEqual(issues, [], `${label}: horizontal overflow`);
}

async function scan(page, label) {
  const meta = page.locator('meta[http-equiv="Content-Security-Policy"]');
  const policy = await meta.getAttribute('content');
  assert.ok(policy.includes("default-src 'none'"), 'production CSP required');
  await page.evaluate(AXE); // Authorized test-only engine; no CSP bypass or production mutation.
  const result = await page.evaluate(async () => {
    const audit = await window.axe.run(document, {preload: false,
      runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}});
    const brief = rows => rows.map(row => ({id: row.id,
      nodes: row.nodes.map(node => ({target: node.target, reason: node.failureSummary}))}));
    return {violations: brief(audit.violations), incomplete: brief(audit.incomplete), passes: audit.passes.length};
  });
  assert.deepEqual(result.violations, [], `${label}: axe violations`);
  assert.deepEqual(result.incomplete, [], `${label}: incomplete axe checks`);
  assert.ok(result.passes > 0);
  assert.equal(await meta.getAttribute('content'), policy);
  return {label, ...result};
}

async function select(page, files) {
  await focusByTab(page, '#rounds');
  await page.locator('#rounds').setInputFiles(files);
  assert.equal(await page.locator('#results').isHidden(), true, 'file changes must hide stale feedback');
}

async function submit(page, accepted) {
  assert.equal(await page.locator('#score').isEnabled(), true);
  await focusByTab(page, '#score');
  await page.keyboard.press('Enter');
  if (accepted) await page.locator('#results').waitFor({state: 'visible', timeout: 5000});
  else {
    await page.waitForFunction(() => document.querySelector('#message').textContent.includes('Cannot score'));
    assert.equal(await page.locator('#results').isHidden(), true, 'rejection must not retain visible scores');
  }
}

async function counts(page, expected) {
  for (const [id, value] of Object.entries(expected)) {
    assert.equal((await page.locator(`#${id}`).textContent()).trim(), String(value), `incorrect ${id}`);
  }
}

async function clear(page) {
  await focusByTab(page, '#clear');
  await page.keyboard.press('Enter');
  assert.equal(await page.locator('#results').isHidden(), true);
  assert.equal(await page.locator('#rounds').evaluate(node => node.files.length), 0);
  assert.equal(await page.locator('#score').isDisabled(), true);
}

async function main(argv = process.argv.slice(2)) {
  assert.equal(argv.length, 2, 'usage: node check-pilot-self.cjs SITE RESPONSE (absolute paths)');
  assert.ok(argv.every(value => path.isAbsolute(value)), 'absolute local paths required');
  const [root, response] = argv.map(value => path.resolve(value));
  assert.ok(fs.lstatSync(root).isDirectory() && !fs.lstatSync(root).isSymbolicLink());
  const originals = new Map(['index.html', 'self-check.html', 'practice/cases.json'].map(name =>
    [path.join(root, name), read(path.join(root, name), 2_000_000)]));
  const raw = read(response, 8192), first = JSON.parse(raw.toString('utf8'));
  originals.set(response, raw);
  assert.equal(raw.toString('utf8'), JSON.stringify(first, null, 2), 'native canonical response required');
  const casesRaw = originals.get(path.join(root, 'practice/cases.json'));
  const cases = JSON.parse(casesRaw).cases;
  assert.equal(cases.length, 20);
  const key = Object.fromEntries(cases.map(row => [row.case_id, judgment(row)]));
  assert.equal(Object.keys(key).length, 20);
  assert.equal(Object.values(key).filter(value => value === 'supported').length, 10);
  assert.deepEqual(Object.keys(first).sort(), ['schema', 'form_sha256', 'round', 'judgments'].sort());
  assert.equal(first.schema, 'aau-pilot-response/1.0');
  assert.equal(first.form_sha256, sha(casesRaw));
  assert.equal(first.round, 1);
  assert.deepEqual(Object.keys(first.judgments).sort(), Object.keys(key).sort());
  assert.equal(Object.values(first.judgments).filter(value => value === 'supported').length, 1);
  assert.equal(Object.values(first.judgments).filter(value => value === null).length, 19);
  const firstCorrect = Object.entries(first.judgments).filter(([id, value]) => value === key[id]).length;
  const temp = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), 'aau-pilot-self-'));
  const write = (name, value) => {
    const file = path.join(temp, name);
    fs.writeFileSync(file, typeof value === 'string' ? value : JSON.stringify(value, null, 2), {flag: 'wx'});
    return file;
  };
  let browser, context;
  const scans = [], denied = [], errors = [], unsolicited = [];
  try {
    const second = write('round-2.json', {...first, round: 2, judgments: key});
    const marker = 'SYNTHETIC_REJECTED_PAYLOAD_<img src=x onerror=alert(1)>';
    const invalids = [
      ['wrong-form', [write('wrong-form.json', {...first, form_sha256: '0'.repeat(64)})]],
      ['duplicate-key', [write('duplicate-key.json', raw.toString('utf8').replace('"round": 1,', '"round": 1,\n  "round": 1,'))]],
      ['gap', [response, write('round-3.json', {...first, round: 3})]],
      ['duplicate-round', [response, write('round-1-copy.json', first)]],
      ['oversized', [write('oversized.json', raw.toString('utf8') + ' '.repeat(8193))]],
      ['invalid-judgment', [write('invalid-judgment.json', {...first,
        judgments: {...first.judgments, [cases[0].case_id]: marker}})]],
    ];
    const landing = pathToFileURL(path.join(root, 'index.html')).href;
    const self = pathToFileURL(path.join(root, 'self-check.html')).href;
    const allowed = new Set([landing, self]);
    browser = await chromium.launch({headless: true});
    context = await browser.newContext({offline: true, serviceWorkers: 'block', acceptDownloads: false,
      reducedMotion: 'reduce'});
    await context.route('**/*', route => {
      if (allowed.has(route.request().url())) return route.continue();
      denied.push(route.request().url()); return route.abort();
    });
    await context.routeWebSocket('**/*', socket => {denied.push(socket.url()); socket.close();});
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    page.on('popup', popup => {unsolicited.push('popup'); popup.close();});
    page.on('dialog', async dialog => {unsolicited.push('dialog'); await dialog.dismiss();});
    page.on('download', () => unsolicited.push('download'));
    for (const width of [1280, 320]) {
      await page.setViewportSize({width, height: 900});
      await page.goto(landing);
      await focusByTab(page, 'a[href="self-check.html"]');
      await Promise.all([page.waitForURL(self), page.keyboard.press('Enter')]);
      assert.equal(await page.locator('#rounds').getAttribute('type'), 'file');
      assert.equal(await page.locator('#rounds').evaluate(node => node.multiple), true);
      assert.equal(await page.locator('#message').getAttribute('role'), 'status');
      assert.equal(await page.locator('#results').isHidden(), true);
      assert.equal(await page.locator('#score').isDisabled(), true);
      await reflow(page, `initial ${width}`);
      scans.push(await scan(page, `initial ${width}`));
      await select(page, [response]);
      await submit(page, true);
      await counts(page, {'round-one': `${firstCorrect}/20`, 'first-answer': `${firstCorrect}/20`,
        latest: `${firstCorrect}/20`, unattempted: 19, 'attempt-count': 1, 'retry-count': 0});
      assert.equal(await page.locator('#results details').count(), 10);
      for (let index = 1; index <= 10; index++) {
        // All ten matched pairs must be reachable and revealable by keyboard.
        const summary = page.locator('#results details summary').nth(index - 1);
        await focusByTab(page, summary);
        await page.keyboard.press('Enter');
        assert.equal(await summary.evaluate(node => node.parentElement.open), true);
      }
      await reflow(page, `all pairs expanded ${width}`);
      scans.push(await scan(page, `all pairs expanded ${width}`));
      // Selection order is deliberately reversed; round numbers govern chronology.
      await select(page, [second, response]);
      await submit(page, true);
      await counts(page, {'round-one': `${firstCorrect}/20`, 'first-answer': `${firstCorrect + 19}/20`,
        latest: '20/20', unattempted: 0, 'attempt-count': 21, 'retry-count': 1});
      await reflow(page, `retry ${width}`);
      await clear(page);
    }
    for (const [label, files] of invalids) {
      await select(page, [response]);
      await submit(page, true); // An invalid selection must erase an actual previous score.
      await select(page, files);
      await submit(page, false);
      assert.equal((await page.locator('body').textContent()).includes(marker), false, `${label}: raw data reflected`);
      assert.equal(await page.locator('img').count(), 0, `${label}: unexpected injected element`);
      await reflow(page, `rejected ${label} 320`);
    }
    scans.push(await scan(page, 'rejected 320'));
    await clear(page);
    await select(page, [response]);
    await submit(page, true);
    await counts(page, {latest: `${firstCorrect}/20`, unattempted: 19});
    await clear(page);
    assert.deepEqual(denied, [], 'unexpected resource or network request');
    assert.deepEqual(errors, [], 'page script errors');
    assert.deepEqual(unsolicited, [], 'unrequested browser actions');
    for (const [file, before] of originals) assert.deepEqual(read(file, 2_000_000), before);
    console.log(JSON.stringify({viewports: [1280, 320], cases: 20, matched_pairs: 10,
      negative_controls: invalids.map(([label]) => label), browser: browser.version(),
      axe: require('axe-core/package.json').version, scans,
      boundary: 'Synthetic offline browser regression checks; not participant performance or accessibility conformance.'}));
  } finally {
    if (context) await context.close();
    if (browser) await browser.close();
    fs.rmSync(temp, {recursive: true}); // Only this test's newly created, explicit temporary directory.
  }
}

module.exports = {main, judgment, read, reflow, focusByTab, scan};
if (require.main === module) main().catch(error => {console.error(error); process.exitCode = 2;});
