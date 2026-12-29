"use strict";

function scorePractice(model, texts) {
  try {
    const answers = ["supported", "contradicted", "insufficient", "wrong_source"];
    const defects = answers.slice(1);
    const judgments = [...answers, "unknown", "abandoned"];
    const requireValue = condition => {
      if (!condition) throw new Error("pilot_practice_invalid_input");
    };
    const exactKeys = (value, keys) => {
      if (value === null || typeof value !== "object" || Array.isArray(value)) return false;
      const actual = Reflect.ownKeys(value);
      return actual.length === keys.length && actual.every(key => keys.includes(key));
    };
    const validId = value => typeof value === "string" && /^[a-f0-9]{16}$/.test(value);

    requireValue(exactKeys(model, ["form_sha256", "ids", "key"]));
    requireValue(typeof model.form_sha256 === "string" && /^[0-9a-f]{64}$/.test(model.form_sha256));
    requireValue(Array.isArray(model.ids) && model.ids.length === 20 && Array.from(model.ids).every(validId));
    const ids = model.ids.slice();
    requireValue(new Set(ids).size === 20 && exactKeys(model.key, ids));
    requireValue(ids.every(id => answers.includes(model.key[id])));
    requireValue(ids.filter(id => model.key[id] === "supported").length === 10);
    requireValue(Array.isArray(texts) && texts.length >= 1 && texts.length <= 5);
    requireValue(Array.from(texts).every(text => typeof text === "string"));

    const rounds = texts.map(text => {
      requireValue(typeof text === "string" && text.length > 0 && text.length <= 8192);
      const payload = JSON.parse(text);
      requireValue(exactKeys(payload, ["schema", "form_sha256", "round", "judgments"]));
      requireValue(payload.schema === "aau-pilot-response/1.0" && payload.form_sha256 === model.form_sha256);
      requireValue(Number.isInteger(payload.round) && payload.round >= 1 && payload.round <= 5);
      requireValue(exactKeys(payload.judgments, ids));
      requireValue(ids.every(id => payload.judgments[id] === null || judgments.includes(payload.judgments[id])));
      const canonical = {
        schema: "aau-pilot-response/1.0",
        form_sha256: model.form_sha256,
        round: payload.round,
        judgments: Object.fromEntries(ids.map(id => [id, payload.judgments[id]]))
      };
      // Rebuilding the exact browser download also rejects duplicate keys, extra
      // whitespace, alternate encodings/order and trailing newlines. No repair.
      requireValue(text === JSON.stringify(canonical, null, 2));
      return canonical;
    }).sort((left, right) => left.round - right.round);
    requireValue(rounds.every((round, index) => round.round === index + 1));

    const status = (judgment, expected) => {
      if (judgment === null) return "not_attempted";
      if (judgment === "unknown" || judgment === "abandoned") return judgment;
      return judgment === expected ? "correct" : "incorrect";
    };
    const rows = ids.map(id => {
      const choices = rounds.map(round => round.judgments[id]);
      const attempts = choices.filter(value => value !== null);
      const first = attempts.length ? attempts[0] : null;
      const latest = attempts.length ? attempts[attempts.length - 1] : null;
      const expected = model.key[id];
      const firstCorrect = first === expected;
      const latestCorrect = latest === expected;
      const transition = latestCorrect && !firstCorrect ? "recovered"
        : firstCorrect && !latestCorrect ? "regressed"
        : firstCorrect ? "remained_correct" : "remained_noncorrect";
      return { case_id: id, expected, rounds: choices, attempts, first, latest, transition };
    });
    const count = (values, predicate) => values.filter(predicate).length;
    const ratio = (numerator, denominator) => ({ numerator, denominator });
    const metrics = selection => {
      const selected = rows.map(row => {
        const judgment = selection === "entry" ? row.rounds[0] : row[selection];
        return { expected: row.expected, judgment, status: status(judgment, row.expected) };
      });
      const counts = Object.fromEntries(["correct", "incorrect", "unknown", "abandoned", "not_attempted"]
        .map(name => [name, count(selected, row => row.status === name)]));
      const negative = selected.filter(row => row.expected !== "supported");
      const positive = selected.filter(row => row.expected === "supported");
      const unresolved = row => ["not_attempted", "unknown", "abandoned"].includes(row.status);
      return {
        planned: 20,
        attempted: 20 - counts.not_attempted,
        not_attempted: counts.not_attempted,
        decided: counts.correct + counts.incorrect,
        unknown: counts.unknown,
        abandoned: counts.abandoned,
        unresolved: counts.not_attempted + counts.unknown + counts.abandoned,
        correct: counts.correct,
        incorrect: counts.incorrect,
        exact_match: ratio(counts.correct, 20),
        defect_detection: ratio(count(negative, row => defects.includes(row.judgment)), 10),
        false_alerts: ratio(count(positive, row => defects.includes(row.judgment)), 10),
        missed_defects: ratio(count(negative, row => row.judgment === "supported"), 10),
        unresolved_defects: count(negative, unresolved),
        unresolved_supported: count(positive, unresolved),
        by_reference: Object.fromEntries(answers.map(expected => [expected, ratio(
          count(selected, row => row.expected === expected && row.judgment === expected),
          count(selected, row => row.expected === expected)
        )]))
      };
    };
    const entryMisses = rows.filter(row => row.rounds[0] !== row.expected);
    return {
      initial_round: metrics("entry"),
      first: metrics("first"),
      latest: metrics("latest"),
      entry_recovery: entryMisses.length
        ? ratio(count(entryMisses, row => row.latest === row.expected), entryMisses.length) : null,
      attempt_count: rows.reduce((total, row) => total + row.attempts.length, 0),
      retried_cases: count(rows, row => row.attempts.length > 1),
      retry_attempts: rows.reduce((total, row) => total + Math.max(0, row.attempts.length - 1), 0),
      recoveries: count(rows, row => row.transition === "recovered"),
      regressions: count(rows, row => row.transition === "regressed"),
      ever_correct: count(rows, row => row.attempts.includes(row.expected)),
      rows: rows.map(row => ({ case_id: row.case_id, expected: row.expected,
        rounds: row.rounds, transition: row.transition }))
    };
  } catch {
    throw new Error("pilot_practice_invalid_input");
  }
}
