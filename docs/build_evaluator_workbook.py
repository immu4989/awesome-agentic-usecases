"""Build a fixed synthetic Pages preview in a clean checkout; never publish a supplied folder."""

import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = 'harness/src/aau_harness'
BUILDERS = ('docs/build_evaluator_workbook.py', 'docs/evaluator_workbook_archive.py',
            'harness/tools/receive_workbook.py')
ARCHIVE = 'evaluator-start.zip'
DEFAULT_REPO = 'immu4989/awesome-agentic-usecases'


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _source_revision(root, requested):
    """Compare raw implementation bytes (including line endings) with the declared Git commit."""
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=root)

    revision = git('rev-parse', 'HEAD').decode().strip()
    _require(re.fullmatch('[a-f0-9]{40}', revision) and requested == revision,
             'workbook_revision_must_match_checkout')
    tracked = set()
    bundle = git('archive', '--format=tar', revision, '--', PACKAGE, *BUILDERS)
    with tarfile.open(fileobj=io.BytesIO(bundle), mode='r:') as source:
        for item in source:
            if item.isdir():
                continue
            path = root / item.name
            _require(item.isfile() and path.is_file() and not path.is_symlink()
                     and source.extractfile(item).read() == path.read_bytes(),
                     'workbook_source_does_not_match_commit')
            tracked.add(item.name)
    actual = {p.relative_to(root).as_posix() for p in (root / PACKAGE).rglob('*.py')}
    _require(actual and actual | set(BUILDERS) == tracked, 'workbook_source_inventory_mismatch')
    return revision


def _preview(index, descriptor):
    anchor = '</header>'
    _require(index.count(anchor) == 1, 'workbook_index_template_changed')
    size = (descriptor['zip_bytes'] + 1023) // 1024
    revision = descriptor['source_commit']
    url = descriptor['source_url']
    panel = (
        '<section class="example" style="padding:1rem 1.2rem" aria-labelledby="take-home">'
        '<h2 id="take-home" style="margin-top:0">Read here or take it offline</h2>'
        '<p>Start with any lesson below. No software installation is needed to read the reports.</p>'
        f'<p><a class="example-link" download href="{ARCHIVE}">Download the complete workbook '
        f'(ZIP, {size:,} KiB)</a> · <a href="SHA256SUMS">SHA-256 checksum</a> · '
        '<a href="build.json">Build details</a></p>'
        '<details><summary class="example-summary">How to verify the download</summary>'
        '<p><strong>No package installation or extraction needed.</strong> Use Python 3.11 or later '
        'at the root of a separately trusted checkout of the '
        f'<a href="{url}">source commit <code>{revision[:12]}</code> on GitHub</a> '
        'with original LF line endings. Place the ZIP there and choose a new output folder:</p>'
        '<pre><code>python -I -B -S harness/tools/receive_workbook.py evaluator-start.zip '
        '--out evaluator-start</code></pre>'
        '<p>This checks the entire ZIP and rebuilds a copy from trusted source. Only on success, '
        'open <code>evaluator-start/index.html</code>. On error, stop. Do not extract the ZIP '
        'or open partial output.</p>'
        '<p><strong>Alternative with a matching installed harness:</strong> verify before extraction.</p>'
        '<pre><code>aau workflows verify-workbook-archive evaluator-start.zip</code></pre>'
        '<p>On a match, extract the ZIP, preserving empty folders. From the parent of the '
        'extracted folder, check it again:</p>'
        '<pre><code>aau workflows verify-workbook evaluator-start</code></pre>'
        '<p>Run example commands from inside the verified folder with the matching harness installed. '
        'A same-site checksum detects transfer errors, not publisher identity. '
        'Three examples return 0 and fifteen deliberately return 1.</p></details></section>')
    return index.replace(anchor, anchor + panel)


def _write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(raw)


def build(destination, revision, repository=DEFAULT_REPO):
    """No input directory or downloaded evidence: every example comes from the trusted generators."""
    _require(re.fullmatch('[0-9a-f]{40}', revision) and
             re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9._-]*', repository),
             'invalid_workbook_source_reference')
    _require(not destination.exists() and not destination.is_symlink(), 'new_preview_directory_required')
    from aau_harness.evaluator_workbook import create_workbook
    from evaluator_workbook_archive import write_archive

    with TemporaryDirectory(prefix='aau-pages-workbook-') as scratch:
        workbook = Path(scratch) / 'evaluator-start'
        guide = create_workbook(workbook)
        examples = [entry for lesson in guide['lessons'] for entry in lesson['examples']]
        _require(sorted(e['exit_code'] for e in examples) == [0] * 3 + [1] * 15,
                 'unexpected_native_outcome_census')
        destination.mkdir()
        archive = destination / ARCHIVE
        checksum = write_archive(workbook, archive)
        # Publish just the linked reports, read from the exact verified archive bytes.
        with ZipFile(archive) as package:
            manifest = package.read('evaluator-start/manifest.json')
            index = package.read('evaluator-start/index.html').decode()
            for entry in examples:
                name = entry['report_path']
                _require(re.fullmatch(r'[a-z-]+/[a-z-]+/review\.html', name)
                         and index.count(f'href="{name}"') == 1, 'unexpected_workbook_link')
                _write(destination / name, package.read('evaluator-start/' + name))
        descriptor = {
            'schema': 'aau-evaluator-workbook-preview/1.0', 'source_commit': revision,
            'source_url': f'https://github.com/{repository}/commit/{revision}',
            'zip_file': ARCHIVE, 'zip_bytes': archive.stat().st_size, 'zip_sha256': checksum,
            'workbook_manifest_sha256': hashlib.sha256(manifest).hexdigest(),
            'synthetic': True, 'evidence_acceptance': 'not_assessed',
            'examples': len(examples), 'native_exit_counts': {'0': 3, '1': 15},
            'boundary': 'Build identifiers, not independent authentication, approval or field results.',
        }
        _write(destination / 'index.html', _preview(index, descriptor).encode())
        _write(destination / 'build.json', (json.dumps(descriptor, indent=2, sort_keys=True) + '\n').encode())
        _write(destination / 'SHA256SUMS', f'{checksum}  {ARCHIVE}\n'.encode())
        return descriptor


def _teaching_page(path, label, navigation, command, report_path):
    html = path.read_text(encoding='utf-8')
    _require(html.count('<main>') == html.count('</main>') == html.count('<title>') == 1, 'pilot_template_changed')
    heading = (f'<p class="eyebrow">Synthetic exercise · {label}</p>'
               f'<nav aria-label="Compare synthetic pilots">{navigation}</nav>')
    footer = ('<p>This public example contains only synthetic HTML. To inspect the exact fractions '
              f'in <code>{report_path}</code>, run <code>aau {command} demo --out pilot-examples</code> '
              'with a matching checkout and open that file inside <code>pilot-examples</code>.</p>')
    return (html.replace('<title>', f'<title>{label} · ')
            .replace('<main>', '<main>' + heading).replace('</main>', footer + '</main>')).encode()


def build_pilot_previews(destination):
    """Publish only rendered synthetic comparisons, never supplied rosters or outcome ledgers."""
    from aau_harness.pilot_flow import verify_pack
    from aau_harness.pilot_flow_demo import create_demo

    labels = {'attrition': 'Missing outcomes', 'complete': 'Full follow-up', 'crossover': 'Switched routes',
              'no-follow-up': 'No follow-up', 'reversal': 'Recorded decline', 'unequal': 'Unequal groups'}
    _require(not destination.exists() and not destination.is_symlink(), 'new_pilot_directory_required')
    pages = {}
    with TemporaryDirectory(prefix='aau-public-pilot-') as scratch:
        demo = Path(scratch) / 'synthetic'
        create_demo(demo)
        pins = json.loads((demo / 'controls.json').read_bytes())
        _require(set(pins) == set(labels), 'pilot_demo_inventory_changed')
        for name, label in labels.items():
            packet = demo / name
            report = verify_pack(packet, **pins[name])
            _require(report['exit_code'] == int(name != 'complete'), 'pilot_demo_outcome_changed')
            links = ' · '.join(f'<a href="{key}.html">{text}</a>' if key != name else
                               f'<strong aria-current="page">{text}</strong>' for key, text in labels.items())
            pages[name] = _teaching_page(packet / 'review.html', label, links, 'pilot-flow', f'{name}/report.json')
    destination.mkdir()
    for name, content in pages.items():
        _write(destination / f'{name}.html', content)


def build_service_previews(destination):
    """Publish the fixed timelines and their native assigned-arm reviews, but no input JSON."""
    from aau_harness.pilot_window import verify_pack
    from aau_harness.pilot_window_demo import create_demo

    labels = {'complete': 'Full window', 'late-completion': 'Late fulfillment',
              'reopened-before': 'Reopened on day 29', 'reopened-after': 'Reopened on day 31',
              'partial': 'Partial log', 'not-due': 'Not due', 'closed-only': 'Closed ticket',
              'late-record': 'Late record'}
    _require(not destination.exists() and not destination.is_symlink(), 'new_service_directory_required')
    pages = {}
    with TemporaryDirectory(prefix='aau-public-window-') as scratch:
        demo = Path(scratch) / 'synthetic'
        create_demo(demo)
        pins = json.loads((demo / 'controls.json').read_bytes())
        _require(set(pins) == set(labels), 'service_demo_inventory_changed')
        for name, label in labels.items():
            packet = demo / name
            report = verify_pack(packet, **pins[name])
            _require(report['exit_code'] == int(name not in ('complete', 'reopened-after')),
                     'service_demo_outcome_changed')
            links = ' · '.join(f'<a href="../{key}/review.html">{text}</a>' if key != name else
                               f'<strong aria-current="page">{text}</strong>' for key, text in labels.items())
            comparison = f'{name}/comparison/report.json'
            pages[f'{name}/review.html'] = _teaching_page(
                packet / 'review.html', label, links, 'pilot-window', comparison)
            pages[f'{name}/comparison/review.html'] = _teaching_page(
                packet / 'comparison/review.html', label, '<a href="../review.html">Back to service records</a>',
                'pilot-window', comparison)
    destination.mkdir()
    for name, content in pages.items():
        _write(destination / name, content)


def main():
    _require(len(sys.argv) == 1, 'no_workbook_build_arguments_allowed')
    revision = _source_revision(ROOT, os.environ.get('GITHUB_SHA'))
    sys.path[:0] = [str(ROOT / 'harness/src'), str(ROOT / 'docs')]
    result = build(ROOT / 'docs/evaluator-workbook', revision, os.environ.get('GITHUB_REPOSITORY', DEFAULT_REPO))
    build_pilot_previews(ROOT / 'docs/pilot-flow')
    build_service_previews(ROOT / 'docs/pilot-window')
    print(f"Built {result['examples']} synthetic reports from {revision}; ZIP SHA-256 {result['zip_sha256']}")


if __name__ == '__main__':
    main()
