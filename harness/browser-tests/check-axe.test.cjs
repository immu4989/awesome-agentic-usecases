const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { test } = require('node:test');
const { VERSION, CATEGORIES, summarize, readFixture, casesFor } = require('./check-axe.cjs');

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
