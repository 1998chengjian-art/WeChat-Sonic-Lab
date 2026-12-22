"""One definition per native case, with explicit membership in each suite."""
import json
from pathlib import Path

MESSAGE_ORDER=('M01','M02','M03')+tuple(f'M{i:02}' for i in range(5,13))+('M04',)
CALL_ORDER=('M01','M04','L01','L02')
FULL_ORDER=MESSAGE_ORDER+CALL_ORDER[2:]+('P01',)
ORDER={2:MESSAGE_ORDER,4:CALL_ORDER,5:FULL_ORDER}

def ordered_cases(cfg,suite):
    if 'caseOrder' not in suite:
        return suite['cases']
    all_cases=[c for group in cfg['suites'] for c in group['cases']]
    by_code={c['name'].split()[0]:c for c in all_cases}
    number=int(suite['name'][:2])
    order=tuple(suite['caseOrder'])
    # Standalone 01 remains available for the original assignment. It must
    # never supply a case, receipt or prerequisite to the paired demo.
    paired={c['name'].split()[0] for s in cfg['suites'] if not s['name'].startswith('01 ')
            for c in s['cases']}
    if (len(by_code)!=len(all_cases) or ORDER.get(number)!=order or
            len(order)!=len(set(order)) or not set(order).issubset(paired) or
            (number==5 and paired!=set(order))):
        raise ValueError('Unexpected suite order or duplicate case')
    return [by_code[code] for code in order]

def full_title(number=5):
    cfg=json.loads((Path(__file__).resolve().parents[1]/'cases/sonic.json').read_text())
    suite=cfg['suites'][number-1]
    ordered_cases(cfg,suite)
    return suite['name']
