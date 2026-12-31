"""Pairs of synthetic trial inventories sharing a single fixed plan."""
import trial_review


def examples():
    """Change only the second return, never the planned assignments or other runs."""
    files = trial_review.demonstration()

    def under(prefix):
        return {key.removeprefix(prefix): raw for key, raw in files.items() if key.startswith(prefix)}

    series = under('distributed/series/')
    distributed = under('distributed/returns/')
    concentrated = under('concentrated/returns/')
    # The native missing-run lesson also changes run 01. Here it must stay fixed.
    partial = {key: raw for key, raw in distributed.items() if key != 'run-02.json'}
    yield 'late', series.copy(), partial.copy(), distributed.copy()
    yield 'replaced', series.copy(), distributed.copy(), concentrated
    yield 'withdrawn', series, distributed, partial
