const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { test } = require('node:test');
const { spawnSync } = require('node:child_process');
const { VERSION, CATEGORIES, summarize, readFixture, casesFor } = require('./check-axe.cjs');
const { REPORTS } = require('./check-reports.cjs');
const { KIT_WORKFLOW_REPORTS, parseInvocation } = require('./report-profiles.cjs');

const SUPPORT_ACCESS_REPORTS = [
  ...['small', 'large', 'fixed-benchmark', 'stopped-early'].map(name => `case-mix-support/${name}/review.html`),
  ...['eight-of-forty', 'unobserved', 'handoff', 'late-fulfilment', 'missing-census', 'contradiction', 'intake-mismatch']
    .map(name => `interim-access/${name}/review.html`),
];
const BYO_REPORTS = ['complete', 'aggregate-gain-with-loss', 'baseline-unavailable']
  .map(name => `byo-review/${name}/review.html`);

test('default keyboard and axe inventory includes all eleven support/access contrasts exactly once', () => {
  assert.deepEqual(REPORTS.filter(name => /^(case-mix-support|interim-access)\//.test(name)), SUPPORT_ACCESS_REPORTS);
  assert.equal(new Set(REPORTS).size, REPORTS.length);
  assert.equal(SUPPORT_ACCESS_REPORTS.flatMap(name => casesFor(name, Buffer.from('<main>Fixed report</main>'))).length, 22);
});

test('default keyboard and axe inventory retains paired native gains, losses and unavailable comparisons', () => {
  assert.deepEqual(REPORTS.filter(name => name.startsWith('byo-review/')), BYO_REPORTS);
  assert.equal(new Set(REPORTS).size, REPORTS.length);
  assert.equal(BYO_REPORTS.flatMap(name => casesFor(name, Buffer.from('<main>Fixed report</main>'))).length, 6);
});

test('pilot review includes every missingness and uptake example at both widths', () => {
  const pilots = REPORTS.filter(name => name.startsWith('pilot-flow/'));
  assert.deepEqual(pilots, ['attrition', 'complete', 'crossover', 'no-follow-up', 'reversal', 'unequal']
    .map(name => `pilot-flow/${name}/review.html`));
  assert.equal(pilots.flatMap(name => casesFor(name, Buffer.from('<main>Fixed report</main>'))).length, 12);
});

test('service endpoint examples cover both sides of the deadline and missing evidence', () => {
  assert.deepEqual(REPORTS.filter(name => name.startsWith('pilot-window/')),
    ['complete', 'late-completion', 'reopened-before', 'reopened-after', 'partial', 'not-due', 'closed-only', 'late-record']
      .map(name => `pilot-window/${name}/review.html`));
});

for (const script of ['check-reports.cjs', 'check-axe.cjs']) {
  for (const omitted of ['case-mix-support/stopped-early/review.html', 'interim-access/intake-mismatch/review.html',
    'byo-review/baseline-unavailable/review.html', 'pilot-flow/no-follow-up/review.html']) {
    test(`${script} refuses an incomplete default inventory missing ${omitted}`, () => {
      const root = fs.mkdtempSync(path.join(os.tmpdir(), 'aau-support-access-inventory-'));
      try {
        for (const relative of REPORTS.filter(name => name !== omitted)) {
          const filename = path.join(root, relative);
          fs.mkdirSync(path.dirname(filename), { recursive: true });
          fs.writeFileSync(filename, '<main>Trusted placeholder; never opened.</main>');
        }
        fs.mkdirSync(path.dirname(path.join(root, omitted)), { recursive: true });
        const output = path.join(root, 'new-output');
        const run = spawnSync(process.execPath, [path.join(__dirname, script), root, output],
          { encoding: 'utf8', timeout: 10000 });
        assert.equal(run.error, undefined);
        assert.notEqual(run.status, 0);
        assert.match(run.stderr, /ENOENT/);
        assert.ok(run.stderr.includes(omitted));
        assert.equal(fs.existsSync(output), false);
      } finally { fs.rmSync(root, { recursive: true }); }
    });
  }
}

test('the optional kit profile selects exactly six fixed paths without changing the default inventory', () => {
  assert.equal(parseInvocation(['root'], REPORTS).reports, REPORTS);
  assert.deepEqual(parseInvocation(['root', 'new-output'], REPORTS),
    { root: 'root', output: 'new-output', profile: null, reports: REPORTS });
  assert.deepEqual(KIT_WORKFLOW_REPORTS, [
    'outcome-revision/example/changed-evidence/review.html',
    'outcome-revision/example/later-arrivals/review.html',
    'outcome-revision/example/offsetting-changes/review.html',
    'grader-exposure/example/selective-exclusion/review.html',
    'grader-exposure/example/missing-history/review.html',
    'grader-exposure/example/exposed-correct/review.html',
  ]);
  const selected = parseInvocation(['root', 'new-output', '--profile', 'kit-workflows'], REPORTS);
  assert.equal(selected.reports, KIT_WORKFLOW_REPORTS);
  assert.equal(selected.profile, 'kit-workflows');
  assert.equal(selected.output, 'new-output');
  assert.ok(Object.isFrozen(KIT_WORKFLOW_REPORTS));
  assert.ok(REPORTS.includes('stress/review.html'));
  assert.ok(!REPORTS.some(name => name.includes('/example/')));
});

test('profile selection rejects unknown, repeated, missing and path-list options', () => {
  for (const args of [[], ['root', '--profile'], ['root', '--profile', 'other'],
    ['root', '--profile', 'kit-workflows', 'output'],
    ['root', '--profile', 'kit-workflows', '--profile', 'kit-workflows'],
    ['root', '--reports', '*.html'], ['root', 'output', 'extra'],
    ['root', '--profile=kit-workflows'], ['root', 'output', '--profile', '../kit-workflows']]) {
    assert.throws(() => parseInvocation(args, REPORTS));
  }
});

for (const script of ['check-reports.cjs', 'check-axe.cjs']) {
  test(`${script} rejects a missing kit page before browser launch or output creation`, () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'aau-kit-browser-unit-'));
    try {
      for (const relative of KIT_WORKFLOW_REPORTS.slice(0, -1)) {
        const filename = path.join(root, relative);
        fs.mkdirSync(path.dirname(filename), { recursive: true });
        fs.writeFileSync(filename, '<main>Trusted placeholder; not opened.</main>');
      }
      const output = path.join(root, 'new-output');
      const run = spawnSync(process.execPath, [path.join(__dirname, script), root, output, '--profile', 'kit-workflows'],
        { encoding: 'utf8', timeout: 10000 });
      assert.equal(run.error, undefined);
      assert.notEqual(run.status, 0);
      assert.match(run.stderr, /ENOENT/);
      assert.match(run.stderr, /exposed-correct/);
      assert.equal(fs.existsSync(output), false);
      const unknown = spawnSync(process.execPath, [path.join(__dirname, script), root, output, '--profile', 'unknown'],
        { encoding: 'utf8', timeout: 10000 });
      assert.match(unknown.stderr, /unknown report profile/);
      assert.notEqual(unknown.status, 0);
      assert.equal(fs.existsSync(output), false);
    } finally { fs.rmSync(root, { recursive: true }); }
  });
}

function result() {
  return { testEngine: { name: 'axe-core', version: VERSION }, violations: [], incomplete: [],
    passes: [{ id: 'document-title', nodes: [{}] }], inapplicable: [{ id: 'image-alt', nodes: [] }] };
}

test('inapplicable rules are retained separately, not added to passes', () => {
  const summary = summarize(result());
  assert.equal(summary.status, 'no_automated_findings');
  assert.deepEqual(summary.counts.passes, { rules: 1, nodeOccurrences: 1 });
  assert.deepEqual(summary.counts.inapplicable, { rules: 1, nodeOccurrences: 0 });
});

for (const category of ['violations', 'incomplete']) test(`${category} fail the narrow gate regardless of impact`, () => {
  const raw = result();
  raw[category].push({ id: 'color-contrast', impact: null, nodes: [{}] });
  assert.equal(summarize(raw).status, 'automated_review_required');
});

for (const category of CATEGORIES) test(`missing ${category} array cannot silently become empty`, () => {
  const raw = result();
  delete raw[category];
  assert.throws(() => summarize(raw), /missing result category/);
});

test('wrong engine/version, empty results, duplicate rules and absent nodes are rejected', () => {
  for (const mutate of [
    r => { r.testEngine.name = 'other'; }, r => { r.testEngine.version = '0'; },
    r => { for (const key of CATEGORIES) r[key] = []; },
    r => { r.passes.push(r.passes[0]); }, r => { delete r.passes[0].nodes; },
    r => { r.passes[0].nodes = []; }, r => { r.inapplicable[0].nodes = [{}]; },
  ]) { const raw = result(); mutate(raw); assert.throws(() => summarize(raw)); }
});

test('same rule may contribute to different result categories without being pooled', () => {
  const raw = result();
  raw.incomplete.push({ id: 'document-title', nodes: [{}] });
  assert.equal(summarize(raw).counts.incomplete.rules, 1);
  assert.equal(summarize(raw).counts.passes.rules, 1);
});

test('all disclosures are tested both as rendered and expanded at both widths', () => {
  assert.equal(casesFor('plain.html', Buffer.from('<main>Text</main>')).length, 2);
  assert.deepEqual(casesFor('disclosure.html', Buffer.from('<details open>Text</details>')).map(r => [r.width, r.state]),
    [[1280, 'as-rendered'], [1280, 'expanded'], [320, 'as-rendered'], [320, 'expanded']]);
});

test('fixture reader rejects escape paths, symlinks and oversized sources', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'aau-axe-unit-'));
  try {
    fs.writeFileSync(path.join(root, 'ok.html'), '<main>Text</main>');
    assert.equal(readFixture(root, 'ok.html').toString(), '<main>Text</main>');
    assert.throws(() => readFixture(root, '../ok.html'));
    fs.symlinkSync(path.join(root, 'ok.html'), path.join(root, 'linked.html'));
    assert.throws(() => readFixture(root, 'linked.html'), /symlink/);
    fs.writeFileSync(path.join(root, 'large.html'), Buffer.alloc(2_000_001));
    assert.throws(() => readFixture(root, 'large.html'), /bounded regular file/);
  } finally { fs.rmSync(root, { recursive: true }); }
});
