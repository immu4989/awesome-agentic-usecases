// Only trusted teaching fixtures and validated closed labels reach the DOM.
const byId = id => document.getElementById(id);
const files = byId('rounds'), scoreButton = byId('score'), section = byId('results');
let generation = 0;
function element(tag, content, id) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (id) node.id = id;
  return node;
}
function message(text, error = false) {
  byId('message').classList.toggle('error', error);
  byId('message').textContent = text;
}
function resetView() {
  generation++;
  section.hidden = true;
  for (const name of ['scores', 'changes', 'pairs']) byId(name).replaceChildren();
  scoreButton.disabled = files.files.length === 0;
}
function number(index) { return String(index + 1).padStart(2, '0'); }
function label(value) { return (value || 'blank').replaceAll('_', ' '); }
function ratio(value) { return value.numerator + '/' + value.denominator; }
function checkpoint(title, metrics, id) {
  const card = element('article');
  const count = element('strong', ratio(metrics.exact_match), id);
  count.className = 'big';
  const omissions = element('p', 'No attempt: ');
  omissions.append(element('span', metrics.not_attempted, id === 'latest' ? 'unattempted' : null),
    ' · Unknown: ' + metrics.unknown + ' · Abandoned: ' + metrics.abandoned);
  card.append(element('h3', title), count, 'exact judgments', omissions,
    element('p', 'Unresolved: ' + metrics.unresolved + '/20, including ' + metrics.unresolved_defects +
      ' of 10 defects.'),
    element('p', 'Defects cleared in error: ' + ratio(metrics.missed_defects) +
      '. False alerts: ' + ratio(metrics.false_alerts) + '.'));
  return card;
}
function record(id, rows) {
  const i = teaching.ids.indexOf(id), item = teaching.cases[i], row = rows[i];
  const card = element('article');
  const history = element('p', 'Your rounds: ' + row.rounds.map(label).join(' → '));
  history.className = 'history';
  const events = element('ol');
  for (const event of item.events) {
    events.append(element('li', 'Day ' + event.occurred_day + ': ' + event.kind +
      ' (available day ' + event.available_day + ')'));
  }
  card.append(element('h3', 'Record ' + number(i) + ' · ' + label(row.expected)), history,
    element('p', 'Claim at day 30: ' + item.claim + '. Coverage: ' + item.coverage +
      ' through day ' + item.through_day + '. Snapshot day ' + item.snapshot_day + '.'),
    element('p', 'Requested run / request: ' + item.requested_run + ' / ' + item.requested_request),
    element('p', 'Supplied run / request: ' + item.source_run + ' / ' + item.source_request), events);
  return card;
}
function show(report) {
  byId('scores').append(checkpoint('Entry', report.initial_round, 'round-one'),
    checkpoint('First answer', report.first, 'first-answer'), checkpoint('Latest', report.latest, 'latest'));
  byId('changes').append(element('strong', report.attempt_count, 'attempt-count'), ' attempts, including ',
    element('strong', report.retry_attempts, 'retry-count'), ' retries. From first answer to latest: ' +
    report.recoveries + ' recovered, ' + report.regressions + ' regressed. First-round misses now correct: ' +
    (report.entry_recovery ? ratio(report.entry_recovery) : 'not applicable (no entry misses)') + '.');
  for (const pair of teaching.pairs) {
    const detail = element('details'), cards = element('div');
    cards.className = 'grid';
    const numbers = [pair.control, pair.contrast].map(id => number(teaching.ids.indexOf(id)));
    cards.append(record(pair.control, report.rows), record(pair.contrast, report.rows));
    detail.append(element('summary', 'Records ' + numbers.join(' and ') + ' · ' + pair.topic),
      element('p', pair.reason), cards);
    byId('pairs').append(detail);
  }
  section.hidden = false;
}
files.addEventListener('change', () => {
  resetView();
  message(files.files.length ? 'Files selected. Press Check to see feedback.' : 'Choose a saved round to begin.');
});
function clearSelection() {
  files.value = '';
  resetView();
  message('Selection and feedback cleared. Your downloaded files are unchanged.');
}
byId('clear').addEventListener('click', () => { clearSelection(); files.focus(); });
window.addEventListener('pageshow', event => { if (event.persisted) clearSelection(); });
scoreButton.addEventListener('click', async () => {
  resetView();
  const current = generation, chosen = Array.from(files.files);
  message('Checking local files…');
  try {
    if (!chosen.length || chosen.length > 5 || chosen.some(file => !file.size || file.size > 8192)) {
      throw new Error('Invalid selection');
    }
    const texts = await Promise.all(chosen.map(async file => {
      const bytes = await file.arrayBuffer();
      return new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes);
    }));
    if (current !== generation) return;
    const {form_sha256, ids, key} = teaching;
    const report = scorePractice({form_sha256, ids, key}, texts);
    show(report);
    message('Checked ' + texts.length + ' round(s). Latest: ' + ratio(report.latest.exact_match) +
      ' exact. Review your records below.');
  } catch {
    if (current !== generation) return;
    resetView();
    message('Cannot score this selection. Choose one to five original downloads from the same public sheet, ' +
      'starting with round 1, with no gaps or duplicate rounds. No results are shown.', true);
  }
});
