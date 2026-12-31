// Fixed synthetic previews only; keyboard checks run with page scripts disabled.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const AXE = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const NAMES = ['reversal', 'missing', 'gap', 'hidden-loss', 'consistent'];
const CAPTIONS = ['Workload contrasts and their weights', 'Success by workload and original arm'];
// Independent public-fixture census: assigned, successes, failures, missing, displayed rate.
const EXPECTED = {
  reversal: {cards: ['+33', '−7.5'], flag: 'direction reversal',
    contrasts: [['complex', '100', '1/2', '−10'], ['routine', '100', '1/2', '−5']],
    cells: [[20, 4, 16, 0, '20%'], [80, 24, 56, 0, '30%'], [80, 72, 8, 0, '90%'], [20, 19, 1, 0, '95%']]},
  missing: {cards: ['+33 to +38', '−7.5 to +5'], flag: 'missing outcomes',
    contrasts: [['complex', '100', '1/2', '−10 to +15'], ['routine', '100', '1/2', '−5']],
    cells: [[20, 4, 11, 5, '20% to 45%'], [80, 24, 56, 0, '30%'], [80, 72, 8, 0, '90%'], [20, 19, 1, 0, '95%']]},
  gap: {cards: ['+47', 'Withheld'], flag: 'missing arm',
    contrasts: [['complex', '80', '2/5', 'Withheld'], ['routine', '120', '3/5', '−5']],
    cells: [[0, 0, 0, 0, 'No assignments'], [80, 24, 56, 0, '30%'], [100, 90, 10, 0, '90%'], [20, 19, 1, 0, '95%']]},
  'hidden-loss': {cards: ['+3', '+3'], flag: 'within group loss',
    contrasts: [['complex', '100', '1/2', '−4'], ['routine', '100', '1/2', '+10']],
    cells: [[50, 10, 40, 0, '20%'], [50, 12, 38, 0, '24%'], [50, 45, 5, 0, '90%'], [50, 40, 10, 0, '80%']]},
  consistent: {cards: ['+10', '+10'], flag: 'No configured flags',
    contrasts: [['complex', '100', '1/2', '+10'], ['routine', '100', '1/2', '+10']],
    cells: [[50, 21, 29, 0, '42%'], [50, 16, 34, 0, '32%'], [50, 46, 4, 0, '92%'], [50, 41, 9, 0, '82%']]},
};

function read(file) {
  const info = fs.lstatSync(file);
  assert.ok(info.isFile() && !info.isSymbolicLink() && info.size > 0 && info.size <= 2_000_000,
    'bounded regular local HTML required');
  return fs.readFileSync(file);
}

async function focusByTab(page, target) {
  const budget = await page.locator('a[href],[tabindex="0"]').count() + 4;
  for (let step = 0; step <= budget; step++) {
    if (await target.evaluate(node => node === document.activeElement)) {
      assert.ok(await target.evaluate(node => parseFloat(getComputedStyle(node).outlineWidth) >= 2),
        'keyboard focus must be visible');
      return;
    }
    await page.keyboard.press('Tab');
  }
  assert.fail('native Tab did not reach the requested link or table');
}

const TIME = {
  reopened: ['+25', '+5 d', '15.5 d', 'success', '1', '28 d'],
  continuous: ['+25', '−1.5 d', '9 d', 'success', '0', '2 d'],
  partial: ['0 to +25', '−2 d to +5.5 d', '8.5 d to 16 d', 'missing', 'Unknown', '0 d to 30 d'],
  'at-deadline': ['0', '−1.5 d', '9 d', 'failure', '1', '2 d'],
  'after-deadline': ['+25', '−1.5 d', '9 d', 'success', '0', '2 d'],
};

function timeRows(name, index) {
  const [, , mean, state, reopened, duration] = TIME[name];
  if (!index) return [
    ['candidate', '4', state === 'success' ? '4' : '3', state === 'missing' ? '1' : '0', mean],
    ['comparator', '4', '3', '0', '10.5 d'],
  ];
  const result = {success: 'fulfilled at deadline', missing: 'partial coverage', failure: 'not fulfilled at deadline'};
  return [
    ['1', 'candidate', state, reopened, duration, result[state]],
    ...['2','3','4'].map(i => [i, 'candidate', 'success', '0', i === '4' ? '30 d' : '2 d', result.success]),
    ...['5','6','7'].map(i => [i, 'comparator', 'success', '0', '4 d', result.success]),
    ['8', 'comparator', 'failure', '0', '30 d', result.failure],
  ];
}

const BRIEF = {
  tradeoff: ['+33', '−7.5', '+10.85 d'],
  partial: ['+33 to +38', '−7.5 to +5', '+9.35 d to +10.85 d'],
  placement: ['+33 to +38', '−7.5 to +1.25', '+9.35 d to +10.85 d'],
  consistent: ['+10', '+10', '−6.22 d'],
};

function briefRows(name, index) {
  const split = name === 'placement', partial = name === 'partial' || split, clean = name === 'consistent';
  if (!index) return [
    ['candidate', '100', clean ? '67' : '76', partial ? '5' : '0',
      clean ? '67%' : partial ? '76% to 81%' : '76%',
      clean ? '11.24 d' : partial ? '27.74 d to 29.24 d' : '29.24 d'],
    ['comparator', '100', clean ? '57' : '43', '0', clean ? '57%' : '43%', clean ? '17.46 d' : '18.39 d'],
  ];
  return clean ? [
    ['complex', '1/2', '21/50 · 0 unknown', '16/50 · 0 unknown', '+10'],
    ['routine', '1/2', '46/50 · 0 unknown', '41/50 · 0 unknown', '+10'],
  ] : [
    ['complex', '1/2', split ? '4/20 · 3 unknown' : partial ? '4/20 · 5 unknown' : '4/20 · 0 unknown',
      '24/80 · 0 unknown', split ? '−10 to +5' : partial ? '−10 to +15' : '−10'],
    ['routine', '1/2', split ? '72/80 · 2 unknown' : '72/80 · 0 unknown',
      '19/20 · 0 unknown', split ? '−5 to −2.5' : '−5'],
  ];
}

async function briefThresholds(page, name) {
  const points = page.locator('.sensitivity .steps li');
  if (!['placement', 'partial'].includes(name)) {
    assert.equal(await points.count(), 0);
    return;
  }
  const split = name === 'placement';
  assert.deepEqual(await page.locator('.sensitivity ul li').allTextContents(), split ? [
    'complex · candidate: 3 unknown; +2.5 points each.',
    'routine · candidate: 2 unknown; +0.625 points each.',
  ] : []);
  assert.deepEqual(await points.locator('strong').allTextContents(), [
    'Always behind', 'Always behind', 'Always behind', split ? 'Tie at best' : 'Tie',
    split ? 'Depends on placement' : 'Always ahead', 'Always ahead',
  ]);
  const values = split ? ['−7.5', '−6.875 to −5', '−6.25 to −2.5', '−3.75 to 0', '−1.25 to +0.625', '+1.25']
    : ['−7.5', '−5', '−2.5', '0', '+2.5', '+5'];
  assert.deepEqual(await points.locator('span:last-child').allTextContents(), values.map(v => v + ' points'));
  assert.deepEqual(await points.locator('span:first-child').allTextContents(),
    values.map((_, k) => k + ' of 5 favorable'));
}

const PRICING = {
  surge: ['+$400', '$368,400'],
  even: ['−$600', '$367,400'],
  'unknown-timing': ['Not supplied', 'Not supplied'],
  'unknown-exit': ['+$400', 'Unknown'],
  fixed: ['−$600', '$367,400'],
};

const PRICE_HEADERS = [
  ['Calendar', 'Excess', 'Unused', 'Line', 'Peak month', 'Line change', 'Subtotal', 'Total'],
  ['Month', 'Balanced', 'Concentrated', 'Supplied', 'Excess', 'Unused', 'Charge'],
];

function pricingRows(name, index) {
  const missing = name === 'unknown-timing', fixed = name === 'fixed', even = name === 'even';
  // The zero overage rate changes charges, not the number of excess or unused cases.
  if (index === 1) return Array.from({length: 12}, (_, month) => {
    const counts = [String(month + 1), '25,000', month ? '0' : '300,000'];
    if (missing) return [...counts, ...Array(4).fill('Not supplied')];
    if (even) return [...counts, '25,000', '0', '0', '$200'];
    return month < 10 ? [...counts, '20,000', '0', '5,000', '$200']
      : [...counts, '50,000', '25,000', '0', fixed ? '$200' : '$700'];
  });
  // Removing the $15,000 exit quote lowers the known subtotal but withholds the total.
  const unknown = name === 'unknown-exit';
  const base = ['$2,400', '$200', '−$600', unknown ? '$352,400' : '$367,400'];
  const high = ['$7,900', '$5,700', '+$4,900', unknown ? '$357,900' : '$372,900'];
  const surge = ['$3,400', '$700', '+$400', unknown ? '$353,400' : '$368,400'];
  const row = (label, cases, amounts) => [
    label, cases, cases, ...amounts, unknown ? 'Unknown' : amounts[3],
  ];
  return [
    row('Balanced', '0', base),
    row('Concentrated', '275,000', fixed ? base : high),
    missing ? ['Supplied', ...Array(7).fill('Not supplied')]
      : row('Supplied', even ? '0' : '50,000', even || fixed ? base : surge),
  ];
}

// FIFO and the supplied alternative have different finishes, not different work.
// Keep both symptoms (late/unscheduled) and proofs (gap/cannot fit) in the oracle.
const CAPACITY = {
  pressure: {cards: ['1', '1'], due: [6, 6, 6, 12], other: [9, 3, 6, 12],
    checks: ['In gap', 'In gap', 'In gap', 'No proof']},
  order: {cards: ['1', '0'], due: [12, 6, 6, 12], other: [9, 3, 6, 12]},
  fits: {cards: ['0', 'Not supplied'], due: [3, 6, 9, 12]},
  fragmented: {cards: ['2', 'Not supplied'], due: [4, 12, 12, 12], service: [3, 2, 2, 2],
    finish: [7, 9, 11, 'Unscheduled'], checks: ['Cannot fit', 'No proof', 'No proof', 'No proof'],
    slots: [['review-slot-a', 0, 2, 2], ['review-slot-a', 2, 4, 2], ['review-slot-a', 4, 12, 8]]},
  packing: {cards: ['2', 'Not supplied'], due: [6, 6, 6, 6], service: [4, 4, 3, 1],
    finish: [4, 4, 'Unscheduled', 'Unscheduled'], slots: [['review-slot-a', 0, 6, 6], ['review-slot-b', 0, 6, 6]]},
  unknown: {cards: ['0', 'Not supplied'], due: [3, 6, 'Unknown', 15],
    finish: [3, 6, 'Unscheduled', 'Unscheduled'], checks: ['No proof', 'No proof', 'Unknown', 'Later'],
    slots: [['review-slot-a', 0, 6, 6]]},
};

function capacityRows(name, index) {
  const {due, service = [3, 3, 3, 3], finish = [3, 6, 9, 12], other,
    checks, slots = [['review-slot-a', 0, 12, 12]]} = CAPACITY[name];
  if (index) return slots.map(row => row.map(String));
  return due.map((deadline, i) => [i + 1, 0, service[i], deadline, finish[i],
    other ? other[i] : 'Not supplied', checks ? checks[i] : 'No proof'].map(String));
}

// The same seven contacts and six attempts can conceal a new first-try loss.
// The handoff changes channel but remains a single successful assisted attempt.
const ORDINARY = ['4', '4', '380', '4 of 4', '4 of 4', '0', '0', '0', '0'];
const RETRIED = ['4', '7', '380', '4 of 4', '4 of 6', '1', '1', '1', '0'];
const HANDOFF = ['4', '5', '380', '4 of 4', '4 of 4', '1', '0', '0', '0'];
const ACCESS = {
  matched: {cards: ['3 of 4', '3 of 4'], baseline: RETRIED, candidate: RETRIED,
    changes: {4: ['Recovered', 'Recovered', 'Same', '3', '3']}},
  'retry-shift': {cards: ['3 of 4', '2 of 4'], baseline: RETRIED,
    candidate: ['4', '7', '380', '4 of 4', '4 of 6', '1', '2', '2', '0'],
    changes: {3: ['First try', 'Recovered', 'Loss', '1', '2'], 4: ['Recovered', 'Recovered', 'Same', '3', '2']}},
  'assisted-handoff': {cards: ['4 of 4', '4 of 4'], baseline: HANDOFF, candidate: HANDOFF, changes: {}},
  'unknown-history': {cards: ['4 of 4', '3 to 4 of 4'],
    baseline: ['4', '5', '380', '4 of 4', '4 of 4', '0', '0', '0', '0'],
    candidate: ['4', '5', '380', '3 of 4', '3 of 3', '0', '0', '0', '0'],
    changes: {1: ['First try', 'Unknown', 'Unresolved', '1', 'Unknown']}},
  'not-started': {cards: ['4 of 4', '2 to 3 of 4'], baseline: ORDINARY,
    candidate: ['2', '2', '150 to 750', '3 of 4', '2 of 2', '0', '0', '0', '1'],
    changes: {3: ['First try', 'No start', 'Loss', '1', '0'], 4: ['First try', 'Unknown', 'Unresolved', '1', 'Unknown']}},
};

function accessRows(name, index) {
  const {baseline, candidate, changes} = ACCESS[name];
  if (!index) return [['Baseline', ...baseline], ['Candidate', ...candidate]];
  const unchanged = ['First try', 'First try', 'Same', '1', '1'];
  return ['1', '2', '3', '4'].map(row => [row, ...(changes[row] || unchanged)]);
}

const PREVIEWS = {
  strata: {
    names: NAMES, captions: CAPTIONS, cards: name => EXPECTED[name].cards,
    boundary: 'Neither a causal estimate nor a confidence interval',
    rows: (name, index) => index === 0 ? EXPECTED[name].contrasts : EXPECTED[name].cells.map((cells, i) =>
      [i < 2 ? 'complex' : 'routine', i % 2 ? 'comparator' : 'candidate', ...cells.map(String)]),
  },
  '--time': {
    names: Object.keys(TIME), cards: name => TIME[name].slice(0, 2), rows: timeRows,
    captions: ['Keep all original assignments', 'Recorded unfulfilled time by original plan row'],
    boundary: 'not applicant effort',
  },
  '--brief': {
    names: Object.keys(BRIEF), cards: name => BRIEF[name], rows: briefRows,
    captions: ['All original assignments', 'Workload breakdown: fulfilled / assigned'],
    boundary: 'not confidence intervals',
  },
  '--pricing': {
    names: Object.keys(PRICING), cards: name => PRICING[name], rows: pricingRows,
    headers: PRICE_HEADERS,
    captions: ['Same volume, different timing', 'Monthly cases and supplied charges'],
    boundary: 'Not a quote, forecast, funding decision or award recommendation.',
  },
  '--capacity': {
    names: Object.keys(CAPACITY), cards: name => CAPACITY[name].cards, rows: capacityRows,
    headers: [['Row', 'Arrival', 'Service', 'Due', 'FIFO finish', 'Other finish', 'Capacity check'],
      ['Slot', 'Opens', 'Closes', 'Seconds']],
    captions: ['Every referral in FIFO order', 'Available review slots'],
    boundary: 'A timing diagnostic, not a scheduling policy',
  },
  '--access': {
    names: Object.keys(ACCESS), cards: name => ACCESS[name].cards, rows: accessRows,
    headers: [['Service', 'Submitted', 'Contacts', 'Active seconds', 'Histories known', 'Successful attempts',
      'Assisted', 'Retried', 'Recovered', 'No start'],
      ['Row', 'Baseline', 'Candidate', 'Change', 'Baseline attempts', 'Candidate attempts']],
    captions: ['Every planned case stays in the comparison', 'First-attempt outcome by original plan row'],
    boundary: 'Submission is not approval',
  },
};

async function structure(page, name, mode) {
  const {names, captions, cards, rows: expectedRows, boundary, headers} = PREVIEWS[mode];
  if (mode === '--brief') await briefThresholds(page, name);
  assert.equal(await page.locator('script,iframe,object,embed,img,video,audio,form,input,button,link').count(), 0,
    'preview must remain passive and self-contained');
  assert.equal(await page.locator('html').getAttribute('lang'), 'en');
  assert.equal(await page.locator('h1').count(), 1);
  assert.equal(await page.locator('main').count(), 1);
  assert.ok((await page.title()).trim());
  const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
  assert.ok(policy.includes("default-src 'none'") && policy.includes("form-action 'none'"));
  assert.deepEqual(await page.locator('a').evaluateAll(nodes => nodes.map(node => node.getAttribute('href'))),
    names.map(value => `${value}.html`), 'only approved local navigation targets are allowed');
  assert.deepEqual(await page.locator('a[aria-current="page"]').evaluateAll(nodes => nodes.map(node => node.getAttribute('href'))),
    [`${name}.html`]);
  assert.deepEqual(await page.locator('.grid > article > strong').allTextContents(), cards(name));
  if (mode === 'strata') assert.ok((await page.locator('.notice').textContent()).includes(EXPECTED[name].flag));
  assert.ok((await page.locator('body').textContent()).includes(boundary));
  if (mode === '--pricing') {
    const crossing = name === 'fixed' ? 'lower at 0–275,000'
      : 'lower at 0–29,999; equal at 30,000; higher at 30,001–275,000';
    assert.equal(await page.locator('.notice').first().innerText(),
      `Compared with the flat line, the monthly plan is ${crossing} excess cases.`);
  }
  if (mode === '--capacity') {
    const noGap = 'No interval with more fully contained work than available time was found.';
    const evidence = name === 'pressure'
      ? 'Between seconds 0 and 6, rows 1, 2, 3 need 9 seconds of work. The slots provide 6. ' +
        'Shortfall: 3 slot-seconds. Minimum number of missed deadlines from this comparison: 1 ' +
        '(a lower bound, not a predicted count).'
      : noGap + (name === 'fragmented' ? ' No single window can fit these rows by their deadlines: 1.' : '');
    assert.equal(await page.locator('.notice').innerText(), evidence);
    const unserved = {fragmented: 1, packing: 2, unknown: 2};
    const other = {pressure: 'Missed rows: 1.', order: 'Missed rows: none.'};
    assert.deepEqual(await page.locator('.grid > article > p').allTextContents(),
      [`Unscheduled: ${unserved[name] || 0}.`, other[name] || 'No alternative tested.']);
    assert.ok((await page.locator('main').innerText()).includes('Finding no shortage does not prove a schedule exists.'));
  }
  if (headers) {
    assert.equal(await page.locator('table').count(), 2);
    assert.equal(await page.locator('nav a:visible').count(), names.length);
    assert.equal(await page.locator('article strong:visible').count(), 2);
  }
  assert.deepEqual(await page.locator('table caption').allTextContents(), captions);
  assert.equal(await page.locator('.scroll').count(), 2);
  for (let index = 0; index < 2; index++) {
    const region = page.locator('.scroll').nth(index);
    assert.equal(await region.getAttribute('tabindex'), '0');
    assert.equal(await region.getAttribute('role'), 'group');
    assert.equal(await region.getAttribute('aria-label'), `Scrollable table: ${captions[index]}`);
    assert.equal(await region.locator('thead th:not([scope="col"]),tbody tr > :first-child:not(th[scope="row"])').count(), 0);
    const rows = await region.locator('tbody tr').evaluateAll(nodes => nodes.map(row =>
      Array.from(row.cells, cell => cell.textContent.trim())));
    const wanted = expectedRows(name, index);
    if (headers) {
      assert.deepEqual(await region.locator('thead th').allTextContents(), headers[index]);
      assert.equal(await region.locator('tbody tr:visible').count(), wanted.length);
    }
    assert.deepEqual(rows, wanted, `${name}: table census or values differ`);
  }
  return policy;
}

async function reflow(page, label) {
  const issues = await page.evaluate(() => {
    const bad = [];
    if (document.documentElement.scrollWidth > innerWidth + 1) bad.push('page');
    for (const node of document.querySelectorAll('a,h1,h2,p,strong,article,nav,section,.scroll')) {
      if (node.closest('.scroll') && !node.classList.contains('scroll')) continue; // Tables may scroll internally.
      for (const box of node.getClientRects()) {
        if (box.width && (box.left < -1 || box.right > innerWidth + 1)) bad.push(node.tagName + '.' + node.className);
      }
    }
    return bad;
  });
  assert.deepEqual(issues, [], `${label}: overflow outside the table scroll regions`);
}

async function tablesByKeyboard(page, width) {
  let scrolled = 0;
  for (let index = 0; index < 2; index++) {
    const region = page.locator('.scroll').nth(index);
    await focusByTab(page, region);
    const overflowing = await region.evaluate(node => node.scrollWidth > node.clientWidth + 2);
    if (width === 320) assert.equal(overflowing, true, 'narrow fixture must exercise each table scroll region');
    if (overflowing) {
      const before = await region.evaluate(node => node.scrollLeft);
      await page.keyboard.press('ArrowRight');
      let moved = false;
      // Timers run in the Node test process, not in the script-disabled page.
      for (let attempt = 0; attempt < 40; attempt++) {
        if (await region.evaluate((node, initial) => node.scrollLeft > initial, before)) { moved = true; break; }
        await new Promise(resolve => setTimeout(resolve, 25));
      }
      assert.ok(moved, 'ArrowRight did not scroll the focused table');
      scrolled++;
    }
    await page.keyboard.press('Tab');
    assert.equal(await region.evaluate(node => node === document.activeElement), false, 'table traps keyboard focus');
  }
  return scrolled;
}

async function scan(page, label) {
  const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
  await page.evaluate(AXE); // Test engine only; authored content stays script-free under unchanged CSP.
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
  assert.equal(await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content'), policy);
  return {label, ...result};
}

async function main(argv = process.argv.slice(2)) {
  const options = Object.keys(PREVIEWS).filter(mode => mode.startsWith('--'));
  assert.ok(argv.length === 1 || (argv.length === 2 && options.includes(argv[1])),
    'usage: node check-pilot-strata.cjs SITE [' + options.join('|') + ']');
  const mode = argv[1] || 'strata';
  const {names} = PREVIEWS[mode];
  const root = path.resolve(argv[0]);
  assert.ok(fs.lstatSync(root).isDirectory() && !fs.lstatSync(root).isSymbolicLink());
  const originals = new Map(names.map(name => [name, read(path.join(root, `${name}.html`))]));
  const urls = Object.fromEntries(names.map(name => [name, pathToFileURL(path.join(root, `${name}.html`)).href]));
  const allowed = new Set(Object.values(urls));
  const denied = [], consoleMessages = [], errors = [], unsolicited = [], scans = [];
  const browser = await chromium.launch({headless: true});
  let keyboardScrolls = 0;
  try {
    for (const javaScriptEnabled of [false, true]) {
      const context = await browser.newContext({javaScriptEnabled, offline: true, reducedMotion: 'reduce',
        serviceWorkers: 'block', acceptDownloads: false});
      try {
        await context.route('**/*', route => {
          if (allowed.has(route.request().url())) return route.continue();
          denied.push(route.request().url()); return route.abort();
        });
        await context.routeWebSocket('**/*', socket => {denied.push(socket.url()); socket.close();});
        const page = await context.newPage();
        page.on('console', message => consoleMessages.push({type: message.type(), text: message.text()}));
        page.on('pageerror', error => errors.push(error.message));
        page.on('popup', popup => {unsolicited.push('popup'); popup.close();});
        page.on('dialog', async dialog => {unsolicited.push('dialog'); await dialog.dismiss();});
        page.on('download', () => unsolicited.push('download'));
        for (const width of [1280, 320]) {
          await page.setViewportSize({width, height: 900});
          await page.goto(urls[names[0]]);
          for (const [index, name] of names.entries()) {
            if (javaScriptEnabled) await page.goto(urls[name]);
            assert.equal(page.url(), urls[name]);
            await structure(page, name, mode);
            await reflow(page, `${name} ${width}`);
            if (javaScriptEnabled) scans.push(await scan(page, `${name} ${width}`));
            else {
              keyboardScrolls += await tablesByKeyboard(page, width);
              await reflow(page, `${name} ${width} after keyboard scroll`);
              const next = names[(index + 1) % names.length];
              await focusByTab(page, page.locator(`nav a[href="${next}.html"]`));
              await Promise.all([page.waitForURL(urls[next]), page.keyboard.press('Enter')]);
            }
          }
        }
      } finally { await context.close(); }
    }
    assert.ok(keyboardScrolls >= names.length * 2, 'both tables of every narrow preview must actually scroll');
    assert.deepEqual(denied, [], 'unexpected resource or network request');
    assert.deepEqual(consoleMessages, [], 'preview wrote to the browser console');
    assert.deepEqual(errors, [], 'page script errors');
    assert.deepEqual(unsolicited, [], 'unrequested browser action');
    for (const [name, before] of originals) assert.deepEqual(read(path.join(root, `${name}.html`)), before);
    console.log(JSON.stringify({reports: names, viewports: [1280, 320], keyboard_scripts: 'disabled',
      keyboardScrolls, browser: browser.version(), axe: require('axe-core/package.json').version, scans,
      boundary: 'Synthetic offline DOM, keyboard, reflow and automated rule checks; not accessibility conformance or service outcomes.'}));
  } finally { await browser.close(); }
}

module.exports = {main};
if (require.main === module) main().catch(error => {console.error(error); process.exitCode = 2;});
