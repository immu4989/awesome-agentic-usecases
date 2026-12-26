// Trusted synthetic report fixtures only. This is not a conformance or user-study assessment.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { REPORTS } = require('./check-reports.cjs');
const { parseInvocation } = require('./report-profiles.cjs');

const VERSION = '4.14.1';
const CATEGORIES = ['violations', 'incomplete', 'passes', 'inapplicable'];
const URL = 'https://aau-reports.invalid/fixture';
const CSP = "default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; connect-src 'none'; img-src 'none'; font-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'";
const BOUNDARY = 'Pinned axe-core automated rules on fixed synthetic HTML reports in Chromium. Not WCAG/Section 508 conformance, an ACR, certification, manual testing, assistive-technology coverage, agency adoption, or a user study. Violations AND incomplete results fail this narrow gate; inapplicable rules are not passes. Source hashes identify tested bytes, not authenticity. Run metadata and timestamps are observations, not signed execution evidence. CSP, browser offline mode and request denial are defense in depth, not OS-enforced isolation. Use only trusted generated synthetic fixtures; data classification is not verified. No live website is fetched and no native result files are uploaded by this runner.';
const sha = value => crypto.createHash('sha256').update(value).digest('hex');

function summarize(result) {
  assert.equal(result?.testEngine?.name, 'axe-core', 'unexpected accessibility engine');
  assert.equal(result.testEngine.version, VERSION, 'unexpected axe-core version');
  const counts = {};
  for (const category of CATEGORIES) {
    assert.ok(Array.isArray(result[category]), `missing result category ${category}`);
    const ids = new Set();
    let nodes = 0;
    for (const rule of result[category]) {
      assert.ok(typeof rule.id === 'string' && rule.id.length > 0 && !ids.has(rule.id), 'invalid/duplicate rule within category');
      assert.ok(Array.isArray(rule.nodes), 'missing rule nodes');
      assert.ok(category === 'inapplicable' ? rule.nodes.length === 0 : rule.nodes.length > 0, 'invalid category node coverage');
      ids.add(rule.id);
      nodes += rule.nodes.length;
    }
    counts[category] = { rules: result[category].length, nodeOccurrences: nodes };
  }
  assert.ok(CATEGORIES.some(c => counts[c].rules > 0), 'empty engine result');
  return { status: counts.violations.rules || counts.incomplete.rules ? 'automated_review_required' : 'no_automated_findings', counts,
    findingRules: { violations: result.violations.map(r => r.id), incomplete: result.incomplete.map(r => r.id) } };
}

function readFixture(root, relative) {
  const components = relative.split('/');
  assert.ok(components.length && components.every(c => /^[A-Za-z0-9_.-]+$/.test(c) && c !== '.' && c !== '..'), 'invalid fixture path');
  let filename = root;
  for (const component of components) {
    filename = path.join(filename, component);
    assert.ok(!fs.lstatSync(filename).isSymbolicLink(), 'fixture symlink rejected');
  }
  const info = fs.statSync(filename);
  assert.ok(info.isFile() && info.size <= 2_000_000, 'fixture must be a bounded regular file');
  return fs.readFileSync(filename);
}

function casesFor(relative, bytes) {
  const states = /<details\b/i.test(bytes.toString('utf8')) ? ['as-rendered', 'expanded'] : ['as-rendered'];
  return [1280, 320].flatMap(width => states.map(state => ({ report: relative, width, state })));
}

async function main() {
  const invocation = parseInvocation(process.argv.slice(2), REPORTS);
  const { reports, profile } = invocation;
  const root = path.resolve(invocation.root);
  const output = invocation.output ? path.resolve(invocation.output) : null;
  assert.ok(!fs.lstatSync(root).isSymbolicLink() && fs.statSync(root).isDirectory(), 'provide a trusted generated synthetic-fixture directory');
  assert.ok(output && !fs.existsSync(output), 'provide a NEW output directory');
  assert.equal(new Set(reports).size, reports.length, 'duplicate report in test inventory');
  const sources = new Map(reports.map(relative => [relative, readFixture(root, relative)]));
  const expected = [...sources].flatMap(([relative, bytes]) => casesFor(relative, bytes));
  const engineFile = require.resolve('axe-core/axe.min.js');
  const engine = fs.readFileSync(engineFile, 'utf8');
  assert.equal(require('axe-core/package.json').version, VERSION, 'installed dependency differs from pinned version');
  fs.mkdirSync(output, { recursive: false });
  const artifacts = {};
  function save(name, value) {
    const bytes = Buffer.from(JSON.stringify(value, null, 2) + '\n');
    fs.writeFileSync(path.join(output, name), bytes, { flag: 'wx' });
    artifacts[name] = sha(bytes);
  }
  const browser = await chromium.launch({ headless: true });
  const results = [];
  let negativeControls = [];
  try {
    // Report-authored scripts stay blocked by CSP. Only the pinned test engine is explicitly
    // evaluated through the browser driver. This is separate from the script-disabled keyboard test.
    const context = await browser.newContext({ javaScriptEnabled: true, offline: true, reducedMotion: 'reduce', serviceWorkers: 'block' });
    let documentBytes = Buffer.from('');
    const unexpected = [];
    await context.route('**/*', route => {
      const request = route.request();
      if (request.isNavigationRequest() && request.url() === URL) {
        return route.fulfill({ status: 200, headers: { 'content-type': 'text/html; charset=utf-8', 'content-security-policy': CSP }, body: documentBytes });
      }
      unexpected.push(request.url());
      return route.abort();
    });
    await context.routeWebSocket('**', socket => { unexpected.push('websocket'); socket.close(); });
    const page = await context.newPage();
    async function scan(bytes, width, state) {
      documentBytes = bytes;
      await page.setViewportSize({ width, height: 900 });
      await page.goto(URL);
      assert.equal(await page.locator('iframe,object,embed,link[rel="stylesheet"]').count(), 0, 'unsupported report content');
      if (state === 'expanded') {
        assert.ok(await page.locator('details').count() > 0, 'expanded state has no disclosures');
        await page.locator('details').evaluateAll(items => items.forEach(el => { el.open = true; }));
      }
      await page.evaluate(engine);
      return page.evaluate(async () => window.axe.run(document, {
        reporter: 'v2', resultTypes: ['violations', 'incomplete', 'passes', 'inapplicable'], preload: false,
      }));
    }
    for (const [index, testCase] of expected.entries()) {
      const bytes = sources.get(testCase.report);
      const raw = await scan(bytes, testCase.width, testCase.state);
      const summary = summarize(raw);
      const filename = `case-${String(index).padStart(3, '0')}.json`;
      save(filename, raw);
      results.push({ ...testCase, source_sha256: sha(bytes), result_file: filename, ...summary });
    }
    assert.deepEqual(unexpected, [], 'fixture attempted resources or network access');
    const head = '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Constructed control</title></head><body><main><h1>Constructed control</h1>';
    const end = '</main></body></html>';
    const controls = [
      ['missing-language', 'html-has-lang', (head + '<p>Text</p>' + end).replace('lang="en"', '')],
      ['button-name', 'button-name', head + '<button></button>' + end],
      ['link-name', 'link-name', head + '<a href="#destination"></a><p id="destination">Target</p>' + end],
      ['low-contrast', 'color-contrast', head + '<p style="color:#eee;background:#fff">Visible low contrast text.</p>' + end],
    ];
    const clean = await scan(Buffer.from(head + '<p>Control text.</p>' + end), 1280, 'as-rendered');
    assert.equal(summarize(clean).status, 'no_automated_findings', 'positive control failed');
    save('control-positive.json', clean);
    for (const [name, rule, html] of controls) {
      const raw = await scan(Buffer.from(html), 1280, 'as-rendered');
      assert.ok(raw.violations.some(r => r.id === rule), `negative control not detected: ${name}`);
      assert.equal(summarize(raw).status, 'automated_review_required');
      save(`control-${name}.json`, raw);
      negativeControls.push({ name, expectedRule: rule, detected: true });
    }
    const hidden = Buffer.from(head + '<details><summary>Open the test control</summary><button></button></details>' + end);
    const closed = await scan(hidden, 1280, 'as-rendered');
    const open = await scan(hidden, 1280, 'expanded');
    assert.ok(!closed.violations.some(r => r.id === 'button-name') && open.violations.some(r => r.id === 'button-name'), 'disclosure control did not distinguish hidden and exposed content');
    save('control-hidden-closed.json', closed);
    save('control-hidden-expanded.json', open);
    negativeControls.push({ name: 'hidden-disclosure', expectedRule: 'button-name', detected: true });
    // Defense checks: document scripts cannot run and fetch is rejected. No real endpoint is contacted.
    const guarded = Buffer.from(head + '<script>window.__report_script_ran=true</script><p>Guard control.</p>' + end);
    documentBytes = guarded;
    await page.goto(URL);
    assert.equal(await page.evaluate(() => typeof window.__report_script_ran), 'undefined', 'report script bypassed CSP');
    assert.equal(await page.evaluate(async () => { try { await fetch('https://network-denied.invalid/'); return false; } catch { return true; } }), true, 'network control was not rejected');
    assert.deepEqual(unexpected, [], 'unexpected requests escaped CSP');
    const failed = results.filter(r => r.status !== 'no_automated_findings');
    const summary = { schema: 'aau-report-axe-check/1.0', status: failed.length ? 'automated_review_required' : 'no_automated_findings',
      ...(profile ? { profile, profile_inventory_sha256: sha(fs.readFileSync(path.join(__dirname, 'report-profiles.cjs'))) } : {}),
      reports: reports.length, expectedCases: expected.length, completedCases: results.length, viewports: [1280, 320],
      axe: VERSION, browser: browser.version(), playwright: require('playwright/package.json').version,
      engine_sha256: sha(engine), package_lock_sha256: sha(fs.readFileSync(path.join(__dirname, 'package-lock.json'))),
      runner_sha256: sha(fs.readFileSync(__filename)), report_inventory_sha256: sha(fs.readFileSync(path.join(__dirname, 'check-reports.cjs'))),
      negativeControls, positiveControl: 'no_automated_findings', defenseControls: ['document-script-blocked', 'fetch-blocked'],
      cases: results, boundary: BOUNDARY };
    save('summary.json', summary);
    save('manifest.json', { schema: 'aau-report-axe-files/1.0', files_sha256: { ...artifacts } });
    console.log(JSON.stringify({ ...(profile ? { profile } : {}), reports: reports.length, completedCases: results.length, failedCases: failed.length,
      negativeControls: negativeControls.length, axe: VERSION, browser: browser.version(), boundary: BOUNDARY,
      findings: failed.map(r => ({ report: r.report, width: r.width, state: r.state, counts: r.counts, rules: r.findingRules })) }));
    if (failed.length) process.exitCode = 1;
  } finally {
    await browser.close();
  }
}

module.exports = { VERSION, CATEGORIES, summarize, readFixture, casesFor };
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 2; });
