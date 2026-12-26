// Closed inventories for trusted synthetic reports, never an input-supplied path list.
const assert = require('node:assert/strict');

const KIT_WORKFLOW_REPORTS = Object.freeze([
  'outcome-revision/example/changed-evidence/review.html',
  'outcome-revision/example/later-arrivals/review.html',
  'outcome-revision/example/offsetting-changes/review.html',
  'grader-exposure/example/selective-exclusion/review.html',
  'grader-exposure/example/missing-history/review.html',
  'grader-exposure/example/exposed-correct/review.html',
]);

function parseInvocation(argv, defaultReports) {
  const positional = [...argv];
  const option = positional.indexOf('--profile');
  let profile = null;
  if (option !== -1) {
    assert.equal(option, positional.length - 2, '--profile must be the final option and have one value');
    profile = positional[option + 1];
    assert.equal(profile, 'kit-workflows', 'unknown report profile');
    positional.splice(option);
  }
  assert.ok(positional.length >= 1 && positional.length <= 2 &&
    positional.every(value => typeof value === 'string' && value.length > 0 && !value.startsWith('-')),
  'expected ROOT [NEW_OUTPUT] [--profile kit-workflows]');
  return { root: positional[0], output: positional[1], profile,
    reports: profile === 'kit-workflows' ? KIT_WORKFLOW_REPORTS : defaultReports };
}

module.exports = { KIT_WORKFLOW_REPORTS, parseInvocation };
