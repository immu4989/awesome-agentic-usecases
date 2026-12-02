const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { test } = require('node:test');
const { capture, HASHES } = require('./check-scrt-exporter.cjs');

test('native executable sources and input template are all pinned', () => {
  assert.equal(Object.keys(HASHES).length, 9);
  for (const hash of Object.values(HASHES)) assert.match(hash, /^[a-f0-9]{64}$/);
  assert.ok(HASHES['JS/createReport.js'] && HASHES['Resources/SuccessCriteriaTT5.1.3.json']);
});
for (const kind of ['changed', 'symlink', 'directory', 'oversized']) test(`reject ${kind} source before browser execution`, () => {
  const scratch = fs.mkdtempSync(path.join(os.tmpdir(), 'aau-scrt-capture-'));
  try {
    const target = path.join(scratch, 'createReport.html');
    if (kind === 'symlink') fs.symlinkSync(scratch, target);
    else if (kind === 'directory') fs.mkdirSync(target);
    else fs.writeFileSync(target, kind === 'oversized' ? Buffer.alloc(2_000_001) : 'changed source');
    assert.throws(() => capture(scratch));
  } finally {fs.rmSync(scratch, {recursive:true,force:true});}
});
