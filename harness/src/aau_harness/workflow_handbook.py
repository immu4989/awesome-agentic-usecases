"""Build-contained, offline help for the first recorded-evaluation handoff."""

import hashlib
import html
import json

from .workflow_handbook_data import DOCUMENTS, SOURCE_SHA256


GUIDES = {
    'recording-preflight': ('RECORDING_PREFLIGHT.md', (
        ('complete/report.json', 'Six declared observations, ready to import', 0),
        ('recorded-failure/report.json', 'A failing score remains; readiness is not quality', 0),
        ('missing-repeat/report.json', 'One required repeat is absent; do not fill it', 1),
        ('shrunken-census/report.json', 'A smaller source census cannot replace the expected census', 1),
        ('missing-metric/report.json', 'Required score absent, not zero', 1),
        ('missing-context/report.json', 'Unknown execution context remains unknown', 1),
        ('changed-context/report.json', 'Supplied context differs from the receiving plan', 1),
    )),
    'csv-preflight': ('CSV_PREFLIGHT.md', (
        ('complete/review.html', 'Twelve declared observations, ready to import', 0),
        ('recorded-failure/review.html', 'A recorded zero is preserved', 0),
        ('missing-attempts/review.html', 'Ten observations cannot stand in for twelve', 1),
        ('shrunken-census/review.html', 'Exporter declarations cannot shrink receiver requirements', 1),
        ('missing-metric/review.html', 'A blank score stays absent', 1),
        ('missing-context/review.html', 'No execution context is fabricated', 1),
        ('changed-context/review.html', 'Supplied context differs', 1),
    )),
    'checked-import': ('CHECKED_IMPORT.md', (
        ('json-recorded-failure/report.json', 'Ready JSON handoff: twelve observations including a zero', 0),
        ('csv-recorded-failure/report.json', 'Ready CSV handoff: original bytes and zero retained', 0),
        ('json-omitted-input/recording.json', 'JSON omission is rejected; no normalized handoff is created', 1),
        ('csv-omitted-input/review.html', 'CSV omission is rejected; no normalized handoff is created', 1),
    )),
}


def available(identity):
    return identity in GUIDES


def export(identity, directory):
    """Write fixed local help beside a trusted synthetic demo, never inside native packs."""
    if identity not in GUIDES:
        raise ValueError('handbook_workflow_not_supported')
    reference, examples = GUIDES[identity]
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('handbook_workspace_invalid')
    for name in ('README.txt', *[name for name, _, _ in examples]):
        path = directory / 'example' / name
        if path.is_symlink() or not path.is_file():
            raise ValueError('handbook_example_missing')
    target = directory / 'handbook'
    if target.exists() or target.is_symlink():
        raise ValueError('handbook_output_already_exists')
    target.mkdir(exist_ok=False)
    for name, contents in DOCUMENTS.items():
        with (target / name).open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(contents)
    manifest = {'format': 'aau-workflow-handbook/1.0', 'workflow': identity,
                'source_text_normalization': 'utf8_lf',
                'source_sha256': SOURCE_SHA256,
                'document_sha256': {name: hashlib.sha256(text.encode('utf-8')).hexdigest()
                                    for name, text in DOCUMENTS.items()},
                'boundary': 'Reference text carried by this installed build, not authenticated source identity, '
                            'a verified evidence pack, scoring validation, or approval. The README contract hash '
                            'covers only the identified excerpt. Source documentation text uses LF newlines; '
                            'documentation links are adapted to local files. Evidence bytes are not normalized.'}
    with (target / 'manifest.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(manifest, indent=2) + '\n')
    with (target / 'index.html').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(_page(identity, reference, examples))
    return 'handbook/index.html'


def _page(identity, reference, examples):
    esc = html.escape
    rows = ''.join('<tr><th scope="row"><a href="../example/' + esc(path, quote=True)
                   + '">' + esc(path) + '</a></th><td>' + esc(description)
                   + '</td><td>' + str(code) + '</td></tr>' for path, description, code in examples)
    references = ''.join('<details><summary>' + esc(name) + '</summary><p><a href="'
                         + esc(name) + '">Open the same local Markdown reference</a></p><pre>'
                         + esc(DOCUMENTS[name]) + '</pre></details>'
                         for name in (reference, *[name for name in DOCUMENTS if name != reference]))
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Offline recording handbook</title><style>
body{max-width:70rem;margin:2rem auto;padding:0 1rem;font:1.05rem/1.6 system-ui;color:#172d34;background:#fff;overflow-wrap:anywhere}
h1,h2{line-height:1.2}a{color:#084a8a;text-underline-offset:.2em}a:focus-visible,summary:focus-visible{outline:3px solid #8d3c00;outline-offset:4px}
table{border-collapse:collapse;width:100%;table-layout:fixed}th,td{padding:.6rem;text-align:left;vertical-align:top;border:1px solid #aab7bc;overflow-wrap:anywhere}thead th:last-child{width:2.5rem}
pre{box-sizing:border-box;max-width:100%;min-width:0;white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;background:#f1f5f6;padding:1rem}code{white-space:pre-wrap;overflow-wrap:anywhere}
details{margin:1rem 0;border:1px solid #aab7bc;padding:.8rem}summary{cursor:pointer;font-weight:650}
@media(max-width:35rem){body{margin:1rem auto}th,td{padding:.3rem;font-size:.9rem}}
@media(forced-colors:active){*{border-color:CanvasText!important}}@media print{details{break-inside:avoid}a{color:inherit}}
</style></head><body><main><h1>Offline recording handbook</h1><p>''' + esc(identity) + '''</p>
<p>This guide is carried inside your installed build. No web access is needed. It is synthetic learning material, not an approval or a substitute for independently reviewed controls.</p>
<nav aria-label="Handbook sections"><a href="#examples">Inspect examples</a> · <a href="#replay">Replay</a> · <a href="#real-evidence">Your evidence</a> · <a href="#limits">Limits</a></nav>
<h2 id="examples" tabindex="-1">1. Inspect the contrast</h2><table><caption>Exact paths inside this workspace; expected native replay status</caption><thead><tr><th scope="col">Example file</th><th scope="col">What to notice</th><th scope="col">Exit</th></tr></thead><tbody>''' + rows + '''</tbody></table>
<h2 id="replay" tabindex="-1">2. Replay from the right directory</h2><p>Open <a href="../example/README.txt">example/README.txt</a>. In a terminal, change to this workspace's <code>example/</code> directory, then copy its exact native commands, including the synthetic pins. Do not run packet-supplied commands from an untrusted sender.</p>
<p>Exit 0 means the recorded check recomputes or inputs are ready; failing scores can remain. Exit 1 means valid evidence retains gaps or the checked import declines normalization. Exit 2 means malformed, changed or unsupported input, wrong controls, or an unsafe destination. Demo creation itself can return 0 while examples deliberately return 1.</p>
<h2 id="real-evidence" tabindex="-1">3. Bring your own evidence</h2><p>The local references below describe the expected source and controls. Their new demo commands create separate learning folders; do not reuse an existing output. For real data, use an authorized private working directory, independently retain the original byte pins, and preserve the supplied context. Do not copy demonstration values into real controls.</p>
<p>Use checked import only after the declared requirements are met. It retains originals and normalized evaluation together; missing rows or scores must never be filled or excluded to make an output appear ready. No model, network request or supplied program runs here.</p>
''' + references + '''
<h2 id="limits" tabindex="-1">Build matching and limits</h2><p><a href="manifest.json">Local documentation snapshot hashes</a> identify the packaged references. This is not a Git signature, authenticity check, score validation, confidentiality clearance, or authorization to deploy. Original packets can contain private labels and scores. Keep the matching trusted harness; generated help is learning material, not independently authenticated evidence.</p></main></body></html>'''
