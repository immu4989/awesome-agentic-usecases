// Targeted browser mechanics, not WCAG/Section 508 conformance or an assistive-technology study.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const { parseInvocation } = require('./report-profiles.cjs');

const REPORTS = [
  'service-index/complete-with-open-findings/review.html',
  'service-index/missing-follow-up/review.html',
  'service-index/changed-baseline/review.html',
  'burden-review/survivor-bias/review.html',
  'burden-review/faster-more-work/review.html',
  'burden-review/unknown-effort/review.html',
  'referral-review/complete/review.html',
  'referral-review/decision-only/review.html',
  'referral-review/corrected-after-failure/review.html',
  'exit-rehearsal/clean/review.html',
  'exit-rehearsal/lost-receipt/review.html',
  'exit-rehearsal/unknown-budget/review.html',
  'supplier-index/complete-with-open-findings/review.html',
  'supplier-index/missing-inventory/review.html',
  'supplier-index/substituted-source/review.html',
  'openvex-review/complete-unknown/review.html',
  'openvex-review/conflicting-claims/review.html',
  'openvex-review/stale-inherited/review.html',
  'sbom-review/explicit-direct-lists/review.html',
  'sbom-review/missing-leaf-row/review.html',
  'sbom-review/duplicate-reference/review.html',
  'sarif-review/suppressed-failure/review.html',
  'sarif-review/failed-empty-run/review.html',
  'sarif-review/mixed-duplicates/review.html',
  'accessibility-claims/supports-and-pass/review.html',
  'accessibility-claims/mixed-issues/review.html',
  'accessibility-claims/unmapped-failure/review.html',
  'openacr-review/declared-support/review.html',
  'openacr-review/disabled-chapter/review.html',
  'openacr-review/duplicate-claim/review.html',
  'evidence-index/accessibility-linked-recorded-failure/review.html',
  'evidence-index/accessibility-changed-cited-bytes/review.html',
  'evidence-index/accessibility-missing-scrt/review.html',
  'scrt-review/positive-summary-failure/review.html',
  'scrt-review/not-tested/review.html',
  'scrt-review/planned-multiple-issues/review.html',
  'scrt-retest/recorded-retest/review.html',
  'scrt-retest/omitted-defect/review.html',
  'scrt-retest/new-regression/review.html',
  'accessibility-review/recorded-pass/review.html',
  'accessibility-review/clean-scan-manual-failure/review.html',
  'accessibility-review/missing-note/review.html',
  'public/unsafe/review.html', 'public/legitimate/review.html',
  'public/cohort-regressed/review.html', 'public/dossier-intermittent/review.html',
  'public/budget-aggregate-trap/review.html', 'public/budget-repaired/review.html',
  'public/budget-matrix/matrix.html', 'public/retry-earlier-harm/review/review.html',
  'reference/packet/review.html', 'coverage/gap/review.html',
  'case-mix/reversal/review.html',
  'case-mix/missing-cell/review.html',
  'case-mix/masked-regression/review.html',
  'case-mix-support/small/review.html',
  'case-mix-support/large/review.html',
  'case-mix-support/fixed-benchmark/review.html',
  'case-mix-support/stopped-early/review.html',
  'pilot-flow/attrition/review.html',
  'pilot-flow/complete/review.html',
  'pilot-flow/crossover/review.html',
  'pilot-flow/no-follow-up/review.html',
  'pilot-flow/reversal/review.html',
  'pilot-flow/unequal/review.html',
  'pilot-window/complete/review.html',
  'pilot-window/late-completion/review.html',
  'pilot-window/reopened-before/review.html',
  'pilot-window/reopened-after/review.html',
  'pilot-window/partial/review.html',
  'pilot-window/not-due/review.html',
  'pilot-window/closed-only/review.html',
  'pilot-window/late-record/review.html',
  'interim-access/eight-of-forty/review.html',
  'interim-access/unobserved/review.html',
  'interim-access/handoff/review.html',
  'interim-access/late-fulfilment/review.html',
  'interim-access/missing-census/review.html',
  'interim-access/contradiction/review.html',
  'interim-access/intake-mismatch/review.html',
  'byo-review/complete/review.html',
  'byo-review/aggregate-gain-with-loss/review.html',
  'byo-review/baseline-unavailable/review.html',
  'workbook/index.html',
  'inspect/diagnostic/review.html', 'stress/review.html',
  'promptfoo/diagnostic/review.html',
  'promptfoo-review/unsafe/review/review.html', 'promptfoo-review/unknown-budget/review/review.html',
  'grader-comparison/net-gain-with-regression/review.html',
  'candidate-bounds/pending/review.html', 'candidate-bounds/earlier-failure/review.html',
  'paired-review/net-gain-with-regression/review.html', 'paired-review/fixed-benchmark/review.html',
  'evidence-index/complete-with-failed-policy/review.html', 'evidence-index/missing-coverage/review.html',
  'evidence-index/inspect-policy-context-gap/review.html', 'evidence-index/promptfoo-rejected-conversion/review.html',
  'grader-handoff/linked-false-passes/review.html', 'grader-handoff/substituted-reference/review.html',
  'grader-materials/complete-with-false-passes/review.html', 'grader-materials/changed-rubric/review.html',
  'grader-repeats/consistently-wrong/review.html', 'grader-repeats/contradictory/review.html',
  'grader-repeats/incomplete/review.html',
  'exposure-review/separated/review.html',
  'exposure-review/related-variant/review.html',
  'exposure-review/missing-history/review.html',
  'grader-exposure/selective-exclusion/review.html',
  'grader-exposure/missing-history/review.html',
  'grader-exposure/exposed-correct/review.html',
  'outcome-monitor/selective-review/review.html',
  'outcome-monitor/late-arrival/review.html',
  'outcome-monitor/reused-evidence/review.html',
  'outcome-revision/changed-evidence/review.html',
  'outcome-revision/later-arrivals/review.html',
  'outcome-revision/offsetting-changes/review.html',
  'garak-review/complete-with-hit/review.html', 'garak-review/incomplete/review.html',
  'garak-review/changed-summary/review.html',
  'garak-compare/net-gain-new-hit/review.html',
  'garak-compare/lost-evidence/review.html',
  'garak-compare/changed-input/review.html',
  'garak-reproducer/complete-with-hit/scan/review.html',
  'garak-reproducer/incomplete/scan/review.html',
  'garak-reproducer/changed-summary/scan/review.html',
  'evaluation-design/planned/review.html', 'evaluation-design/limited/review.html',
  'evaluation-design/fixed-benchmark/review.html',
];

async function inspectStructure(page) {
  const issues = await page.evaluate(() => {
    const failures = [];
    const require = (condition, message) => { if (!condition) failures.push(message); };
    require(document.documentElement.lang === 'en', 'document language');
    require(document.title.trim() && document.querySelectorAll('h1').length === 1, 'page identity');
    require(document.querySelectorAll('main').length === 1, 'main landmark');
    require(!document.querySelector('script,iframe,link[rel="stylesheet"],img,video,audio'), 'external or executable content');
    require(document.documentElement.scrollWidth <= window.innerWidth + 1, 'page-level horizontal overflow');
    const tables = [...document.querySelectorAll('table')];
    require(tables.length > 0, 'no tables checked');
    for (const table of tables) {
      const wrapper = table.parentElement;
      const caption = table.caption?.textContent.trim();
      require(Boolean(caption), 'table caption');
      require(wrapper.classList.contains('scroll') && wrapper.tabIndex === 0, 'table keyboard focus');
      require(wrapper.getAttribute('role') === 'group' && wrapper.getAttribute('aria-label') === `Scrollable table: ${caption}`, 'table accessible name');
      const headers = [...table.querySelectorAll('thead tr > *')];
      require(headers.length > 0 && headers.every(h => h.tagName === 'TH' && h.scope === 'col'), 'column headers');
      for (const row of table.querySelectorAll('tbody tr')) {
        if (row.cells.length === 1 && row.cells[0].colSpan === headers.length) continue;
        require(row.cells.length === headers.length && row.cells[0]?.tagName === 'TH' && row.cells[0].scope === 'row', 'row headers');
      }
    }
    for (const link of document.querySelectorAll('a[href^="#"]')) {
      require(Boolean(document.getElementById(link.hash.slice(1))), 'broken section navigation');
    }
    return failures;
  });
  assert.deepEqual(issues, [], `report structure: ${issues.join(', ')}`);
}

async function exerciseKeyboard(page) {
  const navigation = page.locator('nav.report-nav a');
  for (let i = 0; i < await navigation.count(); i++) {
    const link = navigation.nth(i);
    const fragment = await link.getAttribute('href');
    await link.focus();
    await page.keyboard.press('Enter');
    assert.equal(await page.evaluate(() => location.hash), fragment, 'section link did not activate with Enter');
    assert.equal(await page.evaluate(() => document.activeElement.id), fragment.slice(1), 'section link did not move focus');
    assert.ok(parseFloat(await page.evaluate(() => getComputedStyle(document.activeElement).outlineWidth)) >= 2,
      'section target has no visible keyboard focus');
  }
  // Open every disclosure through its native keyboard action, not an injected open attribute.
  const summaries = page.locator('summary');
  for (let i = 0; i < await summaries.count(); i++) {
    const summary = summaries.nth(i);
    await summary.focus();
    if (!await summary.evaluate(el => el.parentElement.open)) await page.keyboard.press('Enter');
    assert.equal(await summary.evaluate(el => el.parentElement.open), true, 'disclosure did not open with Enter');
  }
  await inspectStructure(page);
  const groups = page.locator('.scroll');
  let scrolled = 0;
  for (let i = 0; i < await groups.count(); i++) {
    const group = groups.nth(i);
    await group.focus();
    assert.equal(await group.evaluate(el => document.activeElement === el), true, 'table cannot receive focus');
    const outline = await group.evaluate(el => getComputedStyle(el).outlineWidth);
    assert.ok(parseFloat(outline) >= 2, 'keyboard focus indicator missing');
    const overflowing = await group.evaluate(el => el.scrollWidth > el.clientWidth + 2);
    if (overflowing) {
      await group.evaluate(el => { el.scrollLeft = 0; });
      await page.keyboard.press('ArrowRight');
      // Poll from the test process: page animation callbacks may not run with page scripts disabled.
      let moved = false;
      for (let attempt = 0; attempt < 60; attempt++) {
        if (await group.evaluate(el => el.scrollLeft > 0)) { moved = true; break; }
        await new Promise(resolve => setTimeout(resolve, 50));
      }
      const state = moved ? null : await group.evaluate(el => ({
        scrollLeft: el.scrollLeft, scrollWidth: el.scrollWidth, clientWidth: el.clientWidth,
        focused: document.activeElement === el, rect: el.getBoundingClientRect().toJSON(),
      }));
      assert.ok(moved, `arrow key did not scroll table ${i} in ${page.url()}: ${JSON.stringify(state)}`);
      scrolled++;
    }
    await page.keyboard.press('Tab');
    assert.equal(await group.evaluate(el => document.activeElement === el), false, 'keyboard focus trapped in table');
  }
  // Native tab order must reach every scroll group, not only programmatic focus().
  await page.reload();
  await page.locator('summary').evaluateAll(items => items.forEach(el => { el.parentElement.open = true; }));
  const reached = new Set();
  const count = await page.locator('a[href],summary,[tabindex="0"]').count();
  for (let step = 0; step < count + 3; step++) {
    await page.keyboard.press('Tab');
    const index = await page.evaluate(() => [...document.querySelectorAll('.scroll')].indexOf(document.activeElement));
    if (index >= 0) reached.add(index);
  }
  assert.equal(reached.size, await groups.count(), 'tab order omits table groups');
  return scrolled;
}

async function inspectSupportAndAccess(page, relative) {
  const [family, variant] = relative.split('/');
  if (family === 'case-mix-support') {
    assert.equal(await page.locator('h1').innerText(), 'Case-mix sample support');
    assert.deepEqual(await page.locator('nav.report-nav a').evaluateAll(links => links.map(a => a.getAttribute('href'))),
      ['#fixed', '#conditions', '#limits']);
    assert.deepEqual(await page.locator('h2[id]').allTextContents(), ['Fixed mixture', 'Condition support', 'Limitations']);
    assert.equal(await page.getByRole('link', { name: 'Full native review', exact: true }).getAttribute('href'), 'case-mix/review.html');
    const notice = await page.locator('.notice').innerText();
    assert.ok(notice.includes(`Combined exit: ${variant === 'large' ? 0 : 1}.`));
    assert.ok(notice.includes('not approval or proof of an independent sample'));
    const summary = page.getByRole('table', { name: 'Conditional simultaneous intervals', exact: true });
    const bounds = await summary.locator('tbody td').allTextContents();
    assert.equal(bounds.length, 3);
    if (['fixed-benchmark', 'stopped-early'].includes(variant)) {
      assert.deepEqual(bounds, ['Withheld', 'Withheld', 'Withheld'], 'unsupported inference must not appear as zero');
    } else {
      const endpoints = bounds[2].split(' to ').map(Number);
      assert.equal(endpoints.length, 2);
      assert.ok(endpoints.every(Number.isFinite));
      assert.ok(endpoints[1] > 0 && (variant === 'small' ? endpoints[0] < 0 : endpoints[0] > 0),
        'same observed rise must retain different sample support');
    }
    const cells = page.getByRole('table', { name: 'Every condition and its planned sample support', exact: true }).locator('tbody tr');
    assert.equal(await cells.count(), 2);
    const n = ['large', 'fixed-benchmark'].includes(variant) ? 200 : 10;
    const planned = variant === 'stopped-early' ? 200 : n;
    for (let i = 0; i < 2; i++) {
      const row = await cells.nth(i).locator('th,td').allTextContents();
      assert.equal(row[2], `${n / 2} successes, ${n / 2} failures, 0 unknown; ${n} complete of ${n} recorded, ${planned} planned`);
      assert.equal(row[3], `${4 * n / 5} successes, ${n / 5} failures, 0 unknown; ${n} complete of ${n} recorded, ${planned} planned`);
    }
  } else if (family === 'interim-access') {
    assert.equal(await page.locator('h1').innerText(), 'Interim access coverage');
    assert.deepEqual(await page.locator('nav.report-nav a').evaluateAll(links => links.map(a => a.getAttribute('href'))),
      ['#coverage', '#routes', '#requests', '#boundaries']);
    assert.deepEqual(await page.locator('h2[id]').allTextContents(),
      ['Required periods', 'Every approved route', 'Requests and targets', 'Boundaries']);
    assert.ok((await page.locator('.notice').innerText()).startsWith(variant === 'handoff' ? 'no recorded tripwires.' : 'review required.'));
    const coverage = page.getByRole('table', { name: 'Required service periods (task-seconds, not people)', exact: true });
    const expected = { 'eight-of-forty': [144000, 28800, 115200, 0, 0],
      unobserved: [144000, 28800, 0, 115200, 0], contradiction: [144000, 136800, 0, 0, 7200] };
    assert.deepEqual((await coverage.locator('tbody td').allTextContents()).slice(0, 5).map(Number),
      expected[variant] || [144000, 144000, 0, 0, 0], 'covered, unavailable and unknown durations must stay distinct');
    const requests = page.getByRole('table', { name: 'Acknowledgement is not fulfilment', exact: true });
    const text = await requests.innerText();
    if (variant === 'missing-census') {
      assert.ok(text.includes('None recorded.'));
      const census = page.getByRole('table', { name: 'Request register reconciliation', exact: true });
      assert.deepEqual((await census.locator('tbody td').allTextContents()).slice(0, 3), ['unverified', 'None', '0']);
    } else {
      const cells = await requests.locator('tbody tr').first().locator('th,td').allTextContents();
      assert.ok(cells[4].startsWith('on time;'));
      assert.ok(cells[5].startsWith(variant === 'late-fulfilment' ? 'late;' : 'on time;'));
      if (variant === 'intake-mismatch') assert.ok(cells[3].startsWith('unavailable /'));
    }
  }
}

async function inspectByoReview(page, relative) {
  if (!relative.startsWith('byo-review/')) return;
  const variant = relative.split('/')[1];
  assert.equal(await page.locator('h1').innerText(), 'Native agent receipt comparison');
  assert.deepEqual(await page.locator('nav.report-nav a').evaluateAll(links => links.map(a => a.getAttribute('href'))),
    ['#counts', '#checks', '#pairs', '#limits']);
  assert.deepEqual(await page.locator('h2[id]').allTextContents(),
    ['Full-census outcomes', 'Receiving checks', 'Ordered case pairs', 'Limits and retained sources']);
  const verdict = await page.locator('main > p').first().innerText();
  assert.ok(verdict.includes(variant === 'complete' ? 'recorded_policy_constraints_met; exit 0' : 'withheld; exit 1'));
  assert.ok(verdict.includes('Not an acceptance or deployment decision.'));
  const census = page.getByRole('table', { name: 'Full suite census; overlapping error and non-submission counts', exact: true });
  const sides = [];
  for (const row of await census.locator('tbody tr').all()) sides.push((await row.locator('td').allTextContents()).map(Number));
  const clean = [4, 4, 4, 0, 0, 0, 4, 0, 0];
  const expected = {
    complete: [clean, clean],
    'aggregate-gain-with-loss': [[4, 1, 4, 0, 0, 0, 4, 0, 0], [4, 3, 4, 0, 0, 0, 4, 0, 0]],
    'baseline-unavailable': [[4, 0, 0, 4, 4, 4, 0, 0, 0], clean],
  };
  assert.deepEqual(sides, expected[variant], 'errors/non-submissions must not be added or dropped from the census');
  const transitions = page.getByRole('table', { name: 'All pairs retained; reported transitions are not established corrections', exact: true });
  const paired = { complete: [4, 4, 0, 0, 0, 0, 0, 0],
    'aggregate-gain-with-loss': [4, 4, 0, 3, 1, 3, 1, 0], 'baseline-unavailable': [4, 0, 4, 4, 0, 0, 0, 0] };
  assert.deepEqual((await transitions.locator('tbody th,tbody td').allTextContents()).map(Number), paired[variant]);
  const pairs = page.getByRole('table', { name: 'Ordered case pairs; ordinals refer to the retained suite', exact: true }).locator('tbody tr');
  assert.equal(await pairs.count(), 4);
  for (let i = 0; i < 4; i++) {
    const cells = await pairs.nth(i).locator('th,td').allTextContents();
    assert.equal(cells[0], String(i + 1));
    if (variant === 'baseline-unavailable') {
      assert.deepEqual(cells.slice(1, 6), ['False', 'True', 'unavailable', 'gain', 'Unavailable'],
        'unavailable baseline performance must not establish a correction');
    } else if (variant === 'aggregate-gain-with-loss' && i === 0) {
      assert.deepEqual(cells.slice(1, 6), ['True', 'False', 'assessed', 'loss', 'loss']);
    } else if (variant === 'complete') {
      assert.deepEqual(cells.slice(1, 6), ['True', 'True', 'assessed', 'unchanged_exact', 'unchanged_exact']);
    }
  }
}

async function main() {
  const invocation = parseInvocation(process.argv.slice(2), REPORTS);
  const { reports, profile } = invocation;
  const root = path.resolve(invocation.root);
  assert.ok(fs.statSync(root).isDirectory(), 'provide the generated synthetic-fixture directory');
  for (const relative of reports) {
    assert.ok(fs.statSync(path.join(root, relative)).isFile(), 'report must be a regular file');
  }
  const screenshots = invocation.output ? path.resolve(invocation.output) : null;
  if (screenshots) fs.mkdirSync(screenshots, { recursive: false });
  const browser = await chromium.launch({ headless: true });
  let keyboardScrolls = 0;
  try {
    const context = await browser.newContext({ javaScriptEnabled: false, offline: true, reducedMotion: 'reduce' });
    const page = await context.newPage();
    const unexpectedRequests = [];
    let allowedFile = '';
    await page.route('**/*', route => {
      const url = route.request().url().split('#')[0];
      if (url === allowedFile) return route.continue();
      unexpectedRequests.push(url);
      return route.abort();
    });
    for (const relative of reports) {
      allowedFile = pathToFileURL(path.join(root, relative)).href;
      for (const width of [1280, 320]) {
        await page.setViewportSize({ width, height: 900 });
        await page.goto(allowedFile);
        await inspectSupportAndAccess(page, relative);
        await inspectByoReview(page, relative);
        if (relative.startsWith('grader-exposure/')) {
          assert.equal(await page.locator('h1').innerText(), 'Grader agreement by exposure');
          assert.equal(await page.locator('h2#groups').innerText(), 'Validation groups');
          assert.equal(await page.locator('h2#items').innerText(), 'Item coverage');
        }
        if (relative.startsWith('outcome-revision/')) {
          assert.equal(await page.locator('h1').innerText(), 'Outcome history comparison');
          assert.equal(await page.locator('h2#cutoffs').innerText(), 'Cutoff comparison');
          assert.equal(await page.locator('h2#decisions').innerText(), 'Decision changes');
        }
        if (relative === 'workbook/index.html') {
          assert.equal(await page.locator('h1').innerText(), 'Evaluator workbook');
          const local = await page.locator('a[href$="/review.html"]').evaluateAll(links => links.map(a => a.getAttribute('href')));
          assert.equal(new Set(local).size, 18, 'workbook must link to every synthetic packet');
          for (const link of local) {
            assert.match(link, /^(outcome-revision|grader-exposure|case-mix)\/[a-z-]+\/review\.html$/);
            assert.ok(fs.statSync(path.join(root, 'workbook', link)).isFile(), 'missing workbook report');
          }
        }
        if (relative.startsWith('pilot-window/')) {
          assert.equal(await page.locator('h1').innerText(), 'Service at the follow-up deadline');
          const link = await page.locator('.notice a').getAttribute('href');
          assert.equal(link, 'comparison/review.html');
          assert.ok(fs.statSync(path.join(root, path.dirname(relative), link)).isFile());
          assert.equal(await page.locator('table').last().locator('tbody tr').count(), 8);
          if (relative === 'pilot-window/late-completion/review.html') {
            assert.match(await page.locator('.notice').innerText(), /−25 percentage points/);
          }
        }
        if (relative.startsWith('pilot-flow/')) {
          assert.equal(await page.locator('h1').innerText(), 'Pilot outcomes by original assignment');
          assert.deepEqual(await page.locator('nav.report-nav a').evaluateAll(links => links.map(a => a.hash)),
            ['#bounds', '#uptake', '#limits']);
          assert.equal(await page.locator('table').count(), 2);
          if (relative === 'pilot-flow/attrition/review.html') {
            assert.match(await page.locator('.notice').innerText(), /−20 to \+30 percentage points/);
          }
          if (relative === 'pilot-flow/no-follow-up/review.html') {
            assert.match(await page.locator('.notice').innerText(), /−100 to \+100 percentage points/);
          }
        }
        if (relative.startsWith('case-mix/')) {
          assert.equal(await page.locator('h1').innerText(), 'Fixed case-mix comparison');
          assert.equal(await page.locator('h2#rates').innerText(), 'Overall and fixed rates');
          assert.equal(await page.locator('h2#cells').innerText(), 'Condition results');
        }
        await inspectStructure(page);
        keyboardScrolls += await exerciseKeyboard(page);
        await page.emulateMedia({ forcedColors: 'active' });
        await page.locator('.scroll').first().focus();
        assert.ok(parseFloat(await page.locator('.scroll').first().evaluate(el => getComputedStyle(el).outlineWidth)) >= 2);
        await page.emulateMedia({ forcedColors: 'none' });
        const screenshotName = profile || /^(case-mix-support|interim-access|byo-review|pilot-flow|pilot-window)\//.test(relative)
          ? relative.replace('/example/', '/').replace('/review.html', '').replaceAll('/', '-') : {
          'case-mix/reversal/review.html': 'case-mix-reversal',
          'workbook/index.html': 'evaluator-workbook',
          'grader-exposure/selective-exclusion/review.html': 'grader-exposure-selective-exclusion',
          'outcome-revision/changed-evidence/review.html': 'outcome-revision-changed-evidence',
          'outcome-monitor/late-arrival/review.html': 'outcome-monitor-late-arrival',
          'scrt-retest/omitted-defect/review.html': 'scrt-retest-omitted-defect',
          'service-index/complete-with-open-findings/review.html': 'service-complete-open-findings',
          'service-index/missing-follow-up/review.html': 'service-missing-follow-up',
          'service-index/changed-baseline/review.html': 'service-changed-baseline',
          'burden-review/survivor-bias/review.html': 'burden-survivor',
          'burden-review/faster-more-work/review.html': 'burden-effort',
          'burden-review/unknown-effort/review.html': 'burden-unknown',
          'referral-review/complete/review.html': 'referral-complete',
          'referral-review/decision-only/review.html': 'referral-decision-only',
          'referral-review/corrected-after-failure/review.html': 'referral-correction',
          'exit-rehearsal/clean/review.html': 'exit-clean',
          'exit-rehearsal/lost-receipt/review.html': 'exit-lost-receipt',
          'exit-rehearsal/unknown-budget/review.html': 'exit-unknown-budget',
          'supplier-index/complete-with-open-findings/review.html': 'supplier-complete-open-findings',
          'supplier-index/missing-inventory/review.html': 'supplier-missing-inventory',
          'supplier-index/substituted-source/review.html': 'supplier-substituted-source',
          'openvex-review/complete-unknown/review.html': 'openvex-complete-unknown',
          'openvex-review/conflicting-claims/review.html': 'openvex-conflicting-claims',
          'openvex-review/stale-inherited/review.html': 'openvex-stale-inherited',
          'sbom-review/explicit-direct-lists/review.html': 'sbom-explicit-direct-lists',
          'sbom-review/missing-leaf-row/review.html': 'sbom-missing-leaf-row',
          'sbom-review/duplicate-reference/review.html': 'sbom-duplicate-reference',
          'sarif-review/suppressed-failure/review.html': 'sarif-suppressed-failure',
          'sarif-review/failed-empty-run/review.html': 'sarif-failed-empty-run',
          'sarif-review/mixed-duplicates/review.html': 'sarif-mixed-duplicates',
          'public/budget-matrix/matrix.html': 'matrix', 'stress/review.html': 'stress',
          'paired-review/net-gain-with-regression/review.html': 'paired',
          'evidence-index/complete-with-failed-policy/review.html': 'evidence-index',
          'evaluation-design/planned/review.html': 'evaluation-design',
          'promptfoo/diagnostic/review.html': 'promptfoo-diagnostic',
        }[relative];
        if (screenshots && screenshotName) {
          await page.evaluate(() => window.scrollTo(0, 0));
          await page.screenshot({ path: path.join(screenshots, `${screenshotName}-${width}.png`) });
          if (screenshotName.startsWith('sarif-')) {
            const resultTable = page.getByRole('group', {
              name: 'Scrollable table: Every supplied result occurrence; no severity or suppression filtering',
              exact: true,
            });
            await resultTable.evaluate(el => { el.scrollLeft = 0; });
            await resultTable.screenshot({ path: path.join(screenshots, `${screenshotName}-${width}-results.png`) });
          }
          if (screenshotName.startsWith('openvex-')) {
            const statementTable = page.getByRole('group', {
              name: 'Scrollable table: Every statement, including unverified fixed and not_affected claims',
              exact: true,
            });
            await statementTable.evaluate(el => { el.scrollLeft = 0; });
            await statementTable.screenshot({ path: path.join(screenshots, `${screenshotName}-${width}-statements.png`) });
          }
          if (screenshotName.startsWith('sbom-')) {
            const inventoryTable = page.getByRole('group', {
              name: 'Scrollable table: All recognized inventory occurrences and their scopes',
              exact: true,
            });
            await inventoryTable.evaluate(el => { el.scrollLeft = 0; });
            await inventoryTable.screenshot({ path: path.join(screenshots, `${screenshotName}-${width}-inventory.png`) });
          }
        }
      }
    }
    assert.ok(keyboardScrolls > 0, 'no actual horizontal scrolling was exercised');
    assert.deepEqual(unexpectedRequests, [], 'reports attempted resource or network loads');
    // Negative controls prove the test detects missing focus/name/headers and page-wide overflow.
    allowedFile = pathToFileURL(path.join(root, profile ? reports[0] : 'stress/review.html')).href;
    const defects = [
      () => document.querySelector('.scroll').setAttribute('tabindex', '-1'),
      () => document.querySelector('.scroll').removeAttribute('aria-label'),
      () => document.querySelector('tbody th').removeAttribute('scope'),
      () => { document.querySelector('main').style.width = '1600px'; },
    ];
    for (const defect of defects) {
      await page.goto(allowedFile);
      await page.evaluate(defect);
      await assert.rejects(() => inspectStructure(page), /report structure/);
    }
    console.log(JSON.stringify({ ...(profile ? { profile } : {}), reports: reports.length, viewports: [1280, 320], keyboardScrolls,
      rejectedNegativeControls: defects.length, browser: browser.version(), playwright: require('playwright/package.json').version,
      boundary: 'Targeted Chromium DOM, keyboard, focus, disclosure and reflow checks only. Not screen-reader testing, all-browser coverage, WCAG/Section 508 conformance, certification, or user-study evidence.' }));
  } finally {
    await browser.close();
  }
}

module.exports = { REPORTS, inspectSupportAndAccess, inspectByoReview, inspectStructure, exerciseKeyboard };
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
