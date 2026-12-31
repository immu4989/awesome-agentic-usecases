// Only the embedded public fixture and closed judgments may reach the page.
const byId = id => document.getElementById(id);
const sides = ['left', 'right'];
const names = {left: 'Left', right: 'Right'};
const model = {form_sha256: teaching.form_sha256, ids: teaching.ids, key: teaching.key};
let generation = 0;

function node(tag, text, id) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (id) el.id = id;
  return el;
}
function statusText(text, error = false) {
  byId('message').classList.toggle('error', error);
  byId('message').textContent = text;
}
function reset(clearFiles = false) {
  generation++;
  byId('results').hidden = byId('identical').hidden = true;
  for (const id of ['scope', 'scores', 'cases']) byId(id).replaceChildren();
  for (const side of sides) {
    if (clearFiles) byId(side).value = '';
    byId(side).removeAttribute('aria-invalid');
    byId(side + '-error').replaceChildren();
  }
  byId('compare').disabled = sides.some(side => !byId(side).files.length);
}

function checkpoint(id, title, view) {
  const card = node('article');
  card.className = 'score';
  const ratio = view.agreement_among_decided;
  const agreed = node('strong', ratio ? ratio.numerator + '/' + ratio.denominator : 'Not available',
    id + '-agreement');
  agreed.className = 'ratio';
  const bar = node('div');
  bar.className = 'bar';
  bar.setAttribute('aria-hidden', 'true');
  const list = node('dl');
  function stat(name, value, suffix, segmentClass) {
    const line = node('div'), term = node('dt', name);
    if (segmentClass) {
      const segment = node('span'), swatch = node('span');
      segment.className = segmentClass;
      segment.style.width = 100 * value / view.planned + '%';
      bar.append(segment);
      swatch.className = 'swatch ' + segmentClass;
      term.prepend(swatch);
    }
    line.append(term, node('dd', value, suffix && id + '-' + suffix));
    list.append(line);
  }
  stat('Both decided', view.both_decided + '/' + view.planned, 'decided');
  stat('Same correct answer', view.agree_correct, 'correct', 'correct');
  stat('Same wrong answer', view.agree_wrong, 'incorrect', 'incorrect');
  stat('Different answers', view.disagree, 'different', 'different');
  stat('One unresolved', view.one_unresolved, 'one', 'unresolved');
  stat('Both unresolved', view.both_unresolved, 'neither', 'unresolved');
  stat('Both missed a defect', view.joint_missed_defects + '/' + view.defects, 'missed');
  stat('Both raised a false alert', view.joint_false_alerts + '/' + view.controls, 'alerts');
  card.append(node('h3', title), agreed, 'agreement among cases both decided', bar, list);
  return card;
}

const finding = {agree_correct: 'Both correct', agree_wrong: 'Same wrong answer',
  disagree: 'Different answers', one_unresolved: 'One unresolved', both_unresolved: 'Both unresolved'};
const label = value => value === null ? 'blank' : value.replaceAll('_', ' ');
const number = id => String(teaching.ids.indexOf(id) + 1).padStart(2, '0');

function evidence(id, initial, latest) {
  const item = teaching.cases[teaching.ids.indexOf(id)];
  const card = node('article');
  card.className = 'evidence';
  card.append(node('h4', 'Record ' + number(id) + ' · key: ' + label(initial.expected)));
  for (const [title, row] of [['First round', initial], ['Latest', latest]]) {
    const text = node('p');
    let verdict = finding[row.outcome];
    if (row.joint_missed_defect) verdict += ' · shared miss';
    if (row.joint_false_alert) verdict += ' · shared false alert';
    text.append(node('strong', title + ': ' + verdict), node('br'),
      'Left: ' + label(row.left) + ' · Right: ' + label(row.right));
    card.append(text);
  }
  const events = node('ol');
  for (const event of item.events) {
    events.append(node('li', 'Day ' + event.occurred_day + ': ' + event.kind +
      ' (available day ' + event.available_day + ')'));
  }
  card.append(node('p', 'Day 30 claim: ' + item.claim + '. Coverage: ' + item.coverage +
    ' through day ' + item.through_day + '. Snapshot day ' + item.snapshot_day + '.'),
    node('p', 'Requested run / request: ' + item.requested_run + ' / ' + item.requested_request),
    node('p', 'Supplied run / request: ' + item.source_run + ' / ' + item.source_request), events);
  return card;
}

function show(report, example) {
  const {initial_round: first, latest} = report;
  byId('scope').textContent = (example
    ? 'Worked example: both reviews first accept every claim, then use the answer key. This is not a learning effect.'
    : 'Selected practice files. No identity or independence check.') +
    ' Rounds supplied: left ' + report.left_rounds + ', right ' + report.right_rounds + '.';
  byId('identical').hidden = !report.identical_responses;
  byId('scores').append(checkpoint('initial', 'First round', first), checkpoint('latest', 'Latest per case', latest));
  const index = view => new Map(view.rows.map(row => [row.case_id, row]));
  const entry = index(first), current = index(latest);
  for (const pair of teaching.pairs) {
    const detail = node('details'), group = node('div');
    group.className = 'grid';
    const ids = [pair.control, pair.contrast];
    const wrong = rows => ids.some(id => rows.get(id).outcome === 'agree_wrong');
    const flag = wrong(current) ? ' · Shared error now' : wrong(entry) ? ' · Shared error at entry' : '';
    detail.append(node('summary', 'Records ' + ids.map(number).join(' and ') + ' · ' + pair.topic + flag));
    for (const id of ids) group.append(evidence(id, entry.get(id), current.get(id)));
    detail.append(node('p', pair.reason), group);
    byId('cases').append(detail);
  }
  byId('results').hidden = false;
  statusText((example ? 'Example ready. ' : 'Compared locally. ') +
    'Both missed ' + first.joint_missed_defects + ' of 10 defects at entry and ' +
    latest.joint_missed_defects + ' of 10 at the latest checkpoint. Both decided ' +
    latest.both_decided + ' of 20 cases at that checkpoint.');
  byId('headline').focus({preventScroll: true});
  byId('headline').scrollIntoView({block: 'start'});
}

async function readSide(side) {
  const files = byId(side).files;
  try {
    if (!files.length || files.length > 5) throw new Error();
    const chosen = Array.from(files);
    if (chosen.some(file => !file.size || file.size > 8192)) throw new Error();
    return await Promise.all(chosen.map(async file => {
      const bytes = await file.arrayBuffer();
      return new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes);
    }));
  } catch {
    throw new Error('pilot_compare_invalid_' + side);
  }
}

for (const side of sides) byId(side).addEventListener('change', () => {
  reset();
  statusText('Files selected: left ' + byId('left').files.length + ', right ' + byId('right').files.length +
    (byId('compare').disabled ? '. Choose both sets to continue.' : '. Press Compare locally.'));
});
byId('compare').addEventListener('click', async () => {
  reset();
  const current = generation;
  statusText('Reading the selected files locally…');
  try {
    const [left, right] = await Promise.all(sides.map(readSide));
    if (generation !== current) return;
    show(comparePractice(model, left, right), false);
  } catch (error) {
    if (generation !== current) return;
    reset();
    const side = sides.find(name => error.message === 'pilot_compare_invalid_' + name);
    if (!side) return statusText('Cannot compare these files. No results are shown. Try the source starter.', true);
    byId(side).setAttribute('aria-invalid', 'true');
    const hint = 'Choose 1–5 original public JSON downloads up to 8 KiB each, starting at round 1 with no gaps or duplicates.';
    byId(side + '-error').textContent = hint;
    statusText('Cannot compare. ' + names[side] + ' review: ' + hint + ' No results are shown.', true);
  }
});
byId('example').addEventListener('click', () => {
  reset(true);
  const sheet = (round, answer) => JSON.stringify({schema: 'aau-pilot-response/1.0',
    form_sha256: model.form_sha256, round, judgments: Object.fromEntries(model.ids.map(id =>
      [id, answer(model.key[id])]))}, null, 2);
  const first = sheet(1, () => 'supported');
  const corrections = sheet(2, key => key === 'supported' ? null : key);
  show(comparePractice(model, [first, corrections], [first, sheet(2, key => key)]), true);
});
function clear() {
  reset(true);
  statusText('Selections and results cleared. The original files are unchanged.');
}
byId('clear').addEventListener('click', () => { clear(); byId('left').focus(); });
window.addEventListener('pageshow', event => { if (event.persisted) clear(); });
byId('example').disabled = false;
