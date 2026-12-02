// Optional native serializer probe. Fixed synthetic inputs only; no accessibility testing occurs.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const PIN = 'f90d625f49fa26c1180406a3d04e141e3f875acd';
const HASHES = {
  'createReport.html': '60017132212f6f08711b91f2cc9c5eb5139606460182af6112967fed4be8b4b9',
  'JS/AngularJS1.6.9/angular.min.js': '58e690fb8fb0f2afd73e86febd717dea9324e43dc05c6954700715c37f030c99',
  'JS/FileSaver.min.js': 'fb4fb2703a8baba2c194e93ba254451de4594ff60d4b3cf426c0a2f07d658f58',
  'JS/common.js': '65bcbb24df13fd0c5295f84b45d1de59cd3d40090ef5bb5ecd24844385775097',
  'JS/createReport.js': '6c7fa4a9f07c060db0f98dfb5b2e6173c4569436930cd4f1e83ea2cd2fefd3ab',
  'CSS/acrt_styles.css': '313d1e5c637c3ce2756375248307f19eca4ea7f2fe327b5f5001af39ecbf5458',
  'Resources/acrt-logo-lrg.png': 'e40e5a9f219fad0928e28ac8b67038d2ddcd1487efd6e31e0348633b6487740c',
  'Resources/chkMrk.jpg': '3b7a18c61105c2ae65e393d31e3b0fd28b79540bfcca63d01f67b72ad56fae24',
  'Resources/SuccessCriteriaTT5.1.3.json': '8f5daabdc9890d0c8f2cc3089f82971cbbf41be2343dbaf6d4fb16ae2cdc6d4c',
};
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');

function capture(root) {
  assert.ok(fs.lstatSync(root).isDirectory() && !fs.lstatSync(root).isSymbolicLink());
  const sources = {};
  for (const [name, expected] of Object.entries(HASHES)) {
    let current = root;
    for (const part of name.split('/')) {
      current = path.join(current, part);
      assert.ok(!fs.lstatSync(current).isSymbolicLink(), 'source symlink rejected');
    }
    const stat = fs.lstatSync(current);
    assert.ok(stat.isFile() && stat.size <= 2_000_000, 'unsupported source file');
    const raw = fs.readFileSync(current);
    assert.equal(sha(raw), expected, 'pinned source changed: ' + name);
    sources[name] = raw;
  }
  return sources;
}

async function main() {
  assert.equal(process.argv.length, 4, 'usage: node check-scrt-exporter.cjs PINNED_SOURCE_DIRECTORY NEW_OUTPUT_DIRECTORY');
  const root = path.resolve(process.argv[2]), out = path.resolve(process.argv[3]);
  assert.ok(out !== root && !out.startsWith(root + path.sep), 'output must be separate from source');
  assert.ok(!fs.existsSync(out) && !fs.lstatSync(path.dirname(out)).isSymbolicLink(), 'new output required');
  const sources = capture(root);
  const browser = await chromium.launch();
  const outputs = {}, cases = [];
  try {
    for (const variant of ['mixed', 'all-reported-pass', 'multiple-issues']) {
      const context = await browser.newContext({offline: true, serviceWorkers: 'block'});
      const denied = [], errors = [];
      await context.routeWebSocket('**/*', socket => socket.close());
      await context.route('**/*', async route => {
        const url = new URL(route.request().url());
        const name = decodeURIComponent(url.pathname.slice(1));
        if (url.origin !== 'https://scrt-fixture.invalid' || !Object.hasOwn(sources, name)) {
          denied.push(url.href);
          return route.abort();
        }
        const type = name.endsWith('.js') ? 'text/javascript' : name.endsWith('.css') ? 'text/css'
          : name.endsWith('.html') ? 'text/html' : 'application/octet-stream';
        await route.fulfill({body: sources[name], contentType: type});
      });
      const page = await context.newPage();
      page.on('dialog', d => d.accept());
      page.on('pageerror', e => errors.push(e.message));
      await page.goto('https://scrt-fixture.invalid/createReport.html');
      await page.locator('#fileinput').setInputFiles({name: 'synthetic-template.json', mimeType: 'application/json',
        buffer: sources['Resources/SuccessCriteriaTT5.1.3.json']});
      await page.evaluate(() => angular.element(document.querySelector('[ng-controller]')).scope().loadFile());
      await page.waitForFunction(() => angular.element(document.querySelector('[ng-controller]')).scope().dataLoaded);
      await page.evaluate(variant => {
        const s = angular.element(document.querySelector('[ng-controller]')).scope();
        Object.assign(s, {productID: 'SYNTHETIC SCRT COMPATIBILITY', versionID: 'fixture-1',
          prodDescID: 'Constructed report, no accessibility testing performed.', firstname: 'Synthetic', lastname: 'Fixture',
          companyname: 'No organization', testerContact: 'nobody@example.invalid',
          testScope: 'Synthetic exporter compatibility only; no human tests or conformance assessment.'});
        if (variant === 'multiple-issues') s.addIssue(0);
        if (variant === 'mixed') {
          ['Pass', 'Fail', 'Does Not Apply', 'Not Tested'].forEach((r, i) => {s.selected_name_tstgrp[i] = r;});
          s.testerCommentID[1] = 'SYNTHETIC failure declaration, not an observed barrier.';
        } else s.selected_name_tstgrp.fill('Pass');
        s.$apply();
        // Capture the actual export Blob; do not replace the serializer or its result construction.
        window.saveAs = async blob => {window.__nativeExport = await blob.text();};
        s.submit1();
      }, variant);
      await page.waitForFunction(() => typeof window.__nativeExport === 'string');
      const raw = Buffer.from(await page.evaluate(() => window.__nativeExport));
      const report = JSON.parse(raw)[0];
      const counts = {};
      report.Criteria.forEach(r => {counts[r.TestResult || '(blank)'] = (counts[r.TestResult || '(blank)'] || 0) + 1;});
      assert.equal(report.Criteria.length, variant === 'multiple-issues' ? 62 : 61);
      assert.deepEqual(counts, variant === 'mixed' ? {Pass:1, Fail:1, 'Does Not Apply':1, 'Not Tested':1, '(blank)':57}
        : {Pass: variant === 'multiple-issues' ? 62 : 61});
      assert.deepEqual(errors, [], 'native exporter raised an error');
      assert.deepEqual(denied, [], 'unexpected request attempted');
      const blocked = await page.evaluate(() => fetch('https://blocked.invalid/probe').then(() => false, () => true));
      assert.equal(blocked, true, 'network denial control failed');
      assert.deepEqual(denied, ['https://blocked.invalid/probe']);
      outputs[variant + '.json'] = raw;
      cases.push({variant, rows: report.Criteria.length, reported_counts: counts, network_control: 'blocked'});
      await context.close();
    }
    outputs['summary.json'] = Buffer.from(JSON.stringify({upstream_commit: PIN, source_sha256: HASHES,
      runner_sha256: sha(fs.readFileSync(__filename)), playwright: require('playwright/package.json').version,
      browser: browser.version(), cases, boundary: 'Actual native serialization of fixed synthetic declarations only. No human accessibility tests, conformance assessment, authenticity or government endorsement. Browser restrictions are not OS isolation. No private input or automatic uploads.'}, null, 2) + '\n');
  } finally {await browser.close();}
  const manifest = Object.fromEntries(Object.entries(outputs).map(([n, b]) => [n, sha(b)]));
  fs.mkdirSync(out);
  for (const [name, raw] of Object.entries(outputs)) fs.writeFileSync(path.join(out, name), raw, {flag:'wx'});
  fs.writeFileSync(path.join(out, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n', {flag:'wx'});
  console.log(JSON.stringify({cases: cases.length, native_rows: cases.map(c => c.rows), network_controls: cases.length}));
}

if (require.main === module) main().catch(() => {console.error('SCRT native probe failed; no successful compatibility claim.');process.exitCode=2;});
module.exports = {capture, HASHES};
