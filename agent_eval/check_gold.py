import json
import math
import operator
import re
from collections import Counter
from pathlib import Path
from statistics import mean

from kb_build.common import config_args, csv_rows, jsonl, report, sha

SPLITS = {'dev': 8, 'eval': 4, 'dry_run': 1}
TYPES = ('document_fact', 'table_lookup', 'table_calc', 'doc_plus_calc', 'no_evidence')
OPS = {'sum': sum, 'mean': mean, 'diff': lambda v: operator.sub(*v),
       'ratio': lambda v: operator.truediv(*v),
       'pct_change': lambda v: operator.sub(*reversed(v)) / v[0] * 100}


def calculation(gold, table):
    spec = gold['calc_spec']
    if gold['qtype'] not in ('doc_plus_calc', 'table_calc'):
        return spec is None
    try:
        if not spec['row_ids'] or not set(spec['row_ids']) <= set(gold['evidence_ids']):
            return False
        values = [float(table[r][spec['column']]) for r in spec['row_ids']]
        value = OPS[spec['op']](values)
        return any(abs(answer-value) <= (0.01 if value == 0 else abs(value)*gold['tol'])
                   for answer in gold['expected'] if type(answer) in (int, float))
    except (TypeError, ValueError, KeyError, ArithmeticError):
        return False


def check(cfg, freeze=False):
    folder, kb = Path(cfg['eval']), Path(cfg['kb'])
    table = {r['row_id']: r for r in csv_rows(kb/'policy_table.csv')}
    pages = {p for c in jsonl(kb/'chunks.jsonl') for p in c['pages']}
    checks = dict.fromkeys(('질문·정답 ID', '질문 유형', '분할별 수량', '근거 ID',
                            '계산과 허용 오차', '근거 없음 규칙', '질문 중복', '파일 해시'), True)
    seen, hashes = set(), {}
    for split, n in SPLITS.items():
        qpath, gpath = (folder/f'{name}_{split}.jsonl' for name in ('questions', 'gold'))
        questions, gold = jsonl(qpath), jsonl(gpath)
        qids, gids = ([r['question_id'] for r in rows] for rows in (questions, gold))
        checks['질문·정답 ID'] &= (Counter(qids) == Counter(gids) and len(set(qids)) == len(qids)
                                and all(re.fullmatch(split+r'_q\d{3}', i) for i in qids))
        checks['분할별 수량'] &= Counter(g['qtype'] for g in gold) == dict.fromkeys(TYPES, n)
        for q in questions:
            text = ' '.join(q['question'].split())
            checks['질문 중복'] &= bool(text) and text not in seen
            seen.add(text)
        for g in gold:
            kind, ev = g['qtype'], g['evidence_ids']
            checks['질문 유형'] &= kind in TYPES
            ids = set(ev)
            checks['근거 ID'] &= ids <= (pages | table.keys())
            if kind in ('document_fact', 'doc_plus_calc'):
                checks['근거 ID'] &= bool(ids & pages)
            if kind in ('table_calc', 'table_lookup', 'doc_plus_calc'):
                checks['근거 ID'] &= bool(ids & table.keys())
            absent = kind == 'no_evidence'
            checks['근거 없음 규칙'] &= g['abstain_expected'] is absent and bool(ev) != absent
            expected = g['expected']
            valid = isinstance(expected, list) and (absent or bool(expected))
            if valid:
                valid = all((isinstance(x, str) and bool(x.strip())) or
                            (type(x) in (int, float) and math.isfinite(x)) for x in expected)
            tol = g['tol']
            numeric = isinstance(expected,list) and any(type(x) in (int,float) for x in expected)
            tol_ok = type(tol) in (int, float) and 0 <= tol <= 0.01
            checks['계산과 허용 오차'] &= valid and (tol_ok or (tol is None and not numeric)) and calculation(g, table)
        for path in (qpath, gpath):
            hashes[path.as_posix()] = sha(path)
    manifest = folder/'manifest.json'
    if freeze and all(checks.values()) and not manifest.exists():
        with manifest.open('x') as file:
            json.dump(hashes, file, ensure_ascii=False, indent=2)
            file.write('\n')
    checks['파일 해시'] = manifest.exists() and json.loads(manifest.read_text()) == hashes
    return report(checks)


if __name__ == '__main__':
    cfg, args = config_args('configs/eval.yaml', lambda p: p.add_argument('--freeze', action='store_true'))
    try:
        code = check(cfg, args.freeze)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f'[Fail] 평가셋 입력 {exc}')
        code = 1
    raise SystemExit(code)
