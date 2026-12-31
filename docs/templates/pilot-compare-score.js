"use strict";

function comparePractice(model, leftTexts, rightTexts) {
  // Use the same strict download parser and round ordering as the individual check.
  const index = (texts, error) => {
    try {
      const { rows } = scorePractice(model, texts);
      return new Map(rows.map(row => [row.case_id, row]));
    } catch {
      throw new Error(error);
    }
  };
  const a = index(leftTexts, "pilot_compare_invalid_left");
  const b = index(rightTexts, "pilot_compare_invalid_right");
  const ids = [...a.keys()].sort();
  const defects = ["contradicted", "insufficient", "wrong_source"];
  const decided = value => value === "supported" || defects.includes(value);
  const classify = (left, right, expected) => {
    if (!decided(left) || !decided(right)) {
      return decided(left) || decided(right) ? "one_unresolved" : "both_unresolved";
    }
    if (left !== right) return "disagree";
    return left === expected ? "agree_correct" : "agree_wrong";
  };

  const view = select => {
    const counts = { agree_correct: 0, agree_wrong: 0, disagree: 0, one_unresolved: 0, both_unresolved: 0 };
    const rows = ids.map(case_id => {
      const { expected } = a.get(case_id);
      const left = select(a.get(case_id).rounds);
      const right = select(b.get(case_id).rounds);
      const outcome = classify(left, right, expected);
      counts[outcome]++;
      return {
        case_id, expected, left, right, outcome,
        joint_missed_defect: defects.includes(expected) && left === "supported" && right === "supported",
        joint_false_alert: expected === "supported" && defects.includes(left) && defects.includes(right)
      };
    });
    const agreed = counts.agree_correct + counts.agree_wrong;
    const both = agreed + counts.disagree;
    return {
      planned: rows.length, both_decided: both, ...counts,
      defects: rows.filter(row => defects.includes(row.expected)).length,
      controls: rows.filter(row => row.expected === "supported").length,
      joint_missed_defects: rows.filter(row => row.joint_missed_defect).length,
      joint_false_alerts: rows.filter(row => row.joint_false_alert).length,
      agreement_among_decided: both ? { numerator: agreed, denominator: both } : null,
      rows
    };
  };

  // Unknown and abandoned supersede older decisions; only a blank is skipped.
  const latest = rounds => {
    for (let i = rounds.length - 1; i >= 0; i--) {
      if (rounds[i] !== null) return rounds[i];
    }
    return null;
  };
  return {
    left_rounds: leftTexts.length,
    right_rounds: rightTexts.length,
    identical_responses: leftTexts.length === rightTexts.length &&
      ids.every(id => a.get(id).rounds.every((value, i) => value === b.get(id).rounds[i])),
    initial_round: view(rounds => rounds[0]),
    latest: view(latest)
  };
}
