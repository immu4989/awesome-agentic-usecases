"""Show both the supplied calendar and the two witnesses, even if a price is missing."""
from html import escape

from aau_harness.report_html import STYLE, table


EXAMPLES = {'surge': 'Late surge', 'even': 'Even demand', 'unknown-timing': 'Missing schedule',
            'unknown-exit': 'Missing exit cost', 'fixed': 'No overage fee'}
CSS = STYLE + """
:root{background:#faf8f3;color:#182e38;font-variant-numeric:tabular-nums}
body{max-width:1040px;padding:28px clamp(1rem,4vw,3rem)}p{max-width:72ch}
h1{font:500 clamp(2.2rem,5vw,4rem)/1.1 Georgia,serif;letter-spacing:-.025em;margin:.45em 0}
a{color:#075b52}a[aria-current]{text-decoration-thickness:3px;font-weight:700}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));gap:1rem}
article{padding:1.2rem;background:white;border-top:4px solid #075b52}
article h2{font-size:1.1rem;margin:0 0 .7rem}article strong{font:500 2.2rem/1.2 Georgia,serif;color:#075b52}
.notice{background:#e9f2ee;border-color:#075b52}td,th{padding:.75rem .6rem;min-width:9ch}
@media print{th,td{min-width:0;padding:3px}table{font-size:8pt}article,tr{break-inside:avoid}}
"""


def money(value, signed=False):
    if value is None:
        return 'Unknown'
    whole, _, fraction = value.lstrip('-').partition('.')
    fraction = fraction.rstrip('0')
    sign = '−' if value.startswith('-') else '+' if signed and (int(whole) or fraction) else ''
    return f'{sign}${int(whole):,}' + ('.' + fraction.ljust(2, '0') if fraction else '')


def limits(report):
    thresholds = report['thresholds']
    low, high = (report[key]['overage_cases'] for key in ('minimum', 'maximum'))
    if not thresholds:
        return 'Unknown flat line charge. No price ordering can be established.'

    def span(first, last):
        return f'{first:,}' if first == last else f'{first:,}–{last:,}'

    parts = []
    if thresholds['last_lower'] is not None:
        parts.append('lower at ' + span(low, thresholds['last_lower']))
    if thresholds['tie']:
        parts.append('equal at ' + span(*thresholds['tie']))
    if thresholds['first_higher'] is not None:
        parts.append('higher at ' + span(thresholds['first_higher'], high))
    return 'Compared with the flat line, the monthly plan is ' + '; '.join(parts) + ' excess cases.'


def tables(report):
    selected = report['selected']
    rows, months = [], []
    for label, key in (('Balanced', 'minimum'), ('Concentrated', 'maximum'), ('Supplied', 'selected')):
        data = report[key]
        if not data:
            rows.append([label] + ['Not supplied'] * 7)
            continue
        rows.append([label, f"{data['overage_cases']:,}", f"{data['unused_cases']:,}", money(data['charge_usd']),
                     money(data['peak_month_usd']), money(data['difference_usd'], True),
                     money(data['known_subtotal_usd']), money(data['declared_total_usd'])])
    allowance = report['terms']['included_cases']
    for i, count in enumerate(report['minimum']['monthly_cases']):
        row = [i + 1, f'{count:,}', f"{report['maximum']['monthly_cases'][i]:,}"]
        if selected:
            n = selected['monthly_cases'][i]
            row += [f'{n:,}', f'{max(0, n - allowance):,}', f'{max(0, allowance - n):,}',
                    money(selected['monthly_charges_usd'][i])]
        else:
            row += ['Not supplied'] * 4
        months.append(row)
    return (table('Same volume, different timing',
                  ['Calendar', 'Excess', 'Unused', 'Line', 'Peak month', 'Line change', 'Subtotal', 'Total'], rows),
            table('Monthly cases and supplied charges',
                  ['Month', 'Balanced', 'Concentrated', 'Supplied', 'Excess', 'Unused', 'Charge'], months))


def render(report, demo=None):
    terms, base, selected = report['terms'], report['baseline'], report['selected']
    flat = next(row for row in base['cost_items'] if row['cost_id'] == terms['cost_id'])
    label, nav, lesson = 'Offline review · Monthly pricing', '', ''
    if demo:
        label = 'Synthetic example · ' + EXAMPLES[demo]
        links = ''.join(f'<a href="{name}.html"' + (' aria-current="page"' if name == demo else '')
                        + f'>{text}</a>' for name, text in EXAMPLES.items())
        nav = f'<nav class="report-nav" aria-label="Synthetic examples">{links}</nav>'
        lesson = '<p>' + {
            'surge': 'Ten quiet months leave 50,000 unused cases. The final two months still incur '
                     '50,000 excess cases. Compare Even demand: the same annual volume costs $1,000 less.',
            'even': 'Every month uses the full allowance. Switch to Late surge to see the same plan '
                    'go from $600 below the flat charge to $400 above it without adding a case.',
            'unknown-timing': 'An annual count alone cannot tell you which line costs less. Ask for '
                              'monthly volumes before using a single number.',
            'unknown-exit': 'The model charge still rises by $400. The exit cost is missing from both '
                            'scenarios, so neither subtotal is a complete budget.',
            'fixed': 'The last two months still exceed the allowance. With the excess rate set to zero, '
                     'the monthly charge stays at $200. Compare Late surge for the original rate.',
        }[demo] + '</p>'
    title = 'What changes when cases move between months?'
    delta = money(selected['difference_usd'], True) if selected else 'Not supplied'
    total = money(selected['declared_total_usd']) if selected else 'Not supplied'
    comparison, months = tables(report)
    flags = ', '.join(flag.replace('_', ' ') for flag in report['flags']) or 'No configured flags'
    missing = ', '.join(base['unknown_active_cost_ids']) or 'none'
    remaining = ', '.join(report['alternative_unknown_cost_ids']) or 'none'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'base-uri \'none\'; form-action \'none\'">'
            f'<title>{label} · Monthly pricing</title><style>{CSS}</style></head><body><main>'
            f'<p class="eyebrow">{label}</p><h1>{title}</h1>{nav}'
            f'<p>Hold <b>{base["cases"]:,} cases</b> and {base["reviews"]:,} reviews over {base["months"]} months fixed. '
            f'Replace only <b>{flat["cost_id"]}</b> at {money(flat["unit_cost_usd"])} per case with '
            f'{money(terms["monthly_fee_usd"])} every month, including empty months. The first '
            f'{terms["included_cases"]:,} cases each month are included. Additional cases cost '
            f'{money(terms["overage_usd"])} each. Unused allowances expire.</p>'
            '<div class="grid"><article><h2>Supplied schedule · line change</h2>'
            f'<strong>{delta}</strong><p>Monthly plan minus flat charge of {money(flat["extended_cost_usd"])}. '
            'Positive means more expensive.</p></article><article><h2>New declared lifecycle total</h2>'
            f'<strong>{total}</strong><p>Original total: {money(base["declared_total_usd"])}. '
            f'Original known subtotal: {money(base["known_subtotal_usd"])}.</p></article></div>'
            f'{lesson}<h2>When does the price order change?</h2><p class="notice">{limits(report)}</p>'
            '<p>Count only cases above each month’s allowance, then add these excess counts. Balanced demand '
            'minimizes the excess. Putting all cases in one month maximizes it. These are attainable bounds '
            f'without monthly limits, not forecasts. Peak month covers the model line only.</p>{comparison}'
            f'<p>Unknown active costs · original: {missing}; monthly plan: {remaining}. '
            'A known subtotal excludes missing costs and is not a complete total.</p>'
            '<h2>Reconcile the monthly charges</h2><p>The last three columns apply only to the supplied calendar. '
            f'If timing is missing, neither illustration is substituted.</p>{months}'
            f'<h2>What needs review?</h2><p class="notice">{flags}.</p>'
            f'<p>Plan: {escape(report["plan_assumptions"])} Scenario {base["scenario_id"]}: {escape(base["assumptions"])}</p>'
            f'<p>Flat line ({flat["rate_status"]} · {flat["rate_basis"]}): '
            f'{escape(flat["rate_source_ref"] or "Not supplied")}. {escape(flat["rate_assumptions"] or "")}</p>'
            f'<p>Monthly terms ({terms["basis"]}): {escape(terms["source_ref"])}. {escape(terms["assumptions"])}</p>'
            f'<p>{escape(report["boundary"])}</p></main></body></html>').encode()
