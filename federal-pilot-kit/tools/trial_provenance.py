"""Emit a small IRI-only PROV-O graph from an already reconstructed trial comparison."""
from hashlib import sha256
import re


AAU = 'https://immu4989.github.io/awesome-agentic-usecases/ns/pilot/'
PROV = 'http://www.w3.org/ns/prov#'
TYPE = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#type'


def _entity(stamp):
    if not re.fullmatch('[0-9a-f]{64}', stamp):
        raise ValueError('invalid_entity_digest')
    return AAU + 'sha256/' + stamp


def graph(report, raw):
    """Name the logical comparison by its result; do not infer dates, people or revisions."""
    stamp = sha256(raw).hexdigest()
    result, activity = _entity(stamp), AAU + 'comparison/' + stamp
    triples = set()

    def add(subject, predicate, target):
        triples.add(f'<{subject}> <{predicate}> <{target}> .\n')

    def used(entity):
        add(entity, TYPE, PROV + 'Entity')
        add(activity, PROV + 'used', entity)

    add(activity, TYPE, PROV + 'Activity')
    add(result, TYPE, PROV + 'Entity')
    add(result, PROV + 'wasGeneratedBy', activity)
    series = report['before']['input_receipt']['series_sha256']
    used(_entity(series))
    add(activity, AAU + 'seriesPlan', _entity(series))
    for side in ('before', 'after'):
        snapshot = report[side]
        receipt = snapshot['input_receipt']
        if receipt['series_sha256'] != series:
            raise ValueError('different_trial_series')
        inventory = _entity(snapshot['returns_sha256'])
        used(inventory)
        add(activity, AAU + side + 'Inventory', inventory)
        add(inventory, TYPE, PROV + 'Collection')
        for run, member in receipt['returns'].items():
            if not re.fullmatch('run-(?:0[1-9]|10)', run):
                raise ValueError('unexpected_trial_run')
            slot = AAU + 'series/' + series + '/' + run
            add(_entity(series), AAU + 'plannedRun', slot)
            if member is None:
                add(inventory, AAU + 'missingRun', slot)
            else:
                source = _entity(member)
                used(source)
                add(inventory, PROV + 'hadMember', source)
                add(source, AAU + 'forRun', slot)
    return ''.join(sorted(triples)).encode('ascii')
