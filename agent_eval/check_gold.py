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


NAMES = ('질문·정답 ID', '질문 유형', '분할별 수량', '근거 ID', '계산과 허용 오차', '근거 없음 규칙', '질문 중복', '파일 해시')


def calculation(gold, table):
    """실패 이유. 통과하면 None"""
    spec = gold['calc_spec']
    if gold['qtype'] not in ('doc_plus_calc', 'table_calc'):
        return None if spec is None else '계산 유형이 아닌데 calc_spec이 있음'
    try:
        rows = spec['row_ids']
        if not rows or len(set(rows)) != len(rows) or not set(rows) <= set(gold['evidence_ids']):
            return 'row_ids가 비었거나 중복되거나 근거 ID에 없음'
        values = [float(table[r][spec['column']]) for r in rows]
        value = OPS[spec['op']](values)
        margin = 0.01 if value == 0 else abs(value) * gold['tol']
        if not any(abs(a - value) <= margin for a in gold['expected'] if type(a) in (int, float)):
            return f'재계산 {value:g}가 expected와 다름'
    except (TypeError, ValueError, KeyError, ArithmeticError) as exc:
        return f'{type(exc).__name__} {exc}'
    return None


def check(cfg, freeze=False):
    folder, kb = Path(cfg['eval']), Path(cfg['kb'])
    table = {r['row_id']: r for r in csv_rows(kb/'policy_table.csv')}
    pages = {p for c in jsonl(kb/'chunks.jsonl') for p in c['pages']}
    fails = {name: [] for name in NAMES}
    seen, hashes = set(), {}
    for split, n in SPLITS.items():
        qpath, gpath = (folder/f'{name}_{split}.jsonl' for name in ('questions', 'gold'))
        questions, gold = jsonl(qpath), jsonl(gpath)
        qids, gids = ([r['question_id'] for r in rows] for rows in (questions, gold))
        if not (Counter(qids) == Counter(gids) and len(set(qids)) == len(qids)
                and all(re.fullmatch(split+r'_q\d{3}', i) for i in qids)):
            fails['질문·정답 ID'].append(split)
        if Counter(g['qtype'] for g in gold) != dict.fromkeys(TYPES, n):
            fails['분할별 수량'].append(split)
        for q in questions:
            text = ' '.join(q['question'].split())
            if not text or text in seen:
                fails['질문 중복'].append(q['question_id'])
            seen.add(text)
        for g in gold:
            qid, kind, ev = g['question_id'], g['qtype'], g['evidence_ids']
            if kind not in TYPES:
                fails['질문 유형'].append(qid)
            ids = set(ev)
            if not (ids <= (pages | table.keys())
                    and (kind not in ('document_fact', 'doc_plus_calc') or ids & pages)
                    and (kind not in ('table_calc', 'table_lookup', 'doc_plus_calc') or ids & table.keys())):
                fails['근거 ID'].append(qid)
            absent = kind == 'no_evidence'
            if not (g['abstain_expected'] is absent and bool(ev) != absent):
                fails['근거 없음 규칙'].append(qid)
            expected, tol = g['expected'], g['tol']
            valid = isinstance(expected, list) and (absent or bool(expected)) and \
                all((isinstance(x, str) and bool(x.strip())) or (type(x) in (int, float) and math.isfinite(x))
                    for x in expected)
            numeric = isinstance(expected, list) and any(type(x) in (int, float) for x in expected)
            tol_ok = (type(tol) in (int, float) and 0 <= tol <= 0.01) or (tol is None and not numeric)
            reason = calculation(g, table) if valid and tol_ok else 'expected 또는 tol 형식 오류'
            if reason:
                fails['계산과 허용 오차'].append(f'{qid}({reason})')
        for path in (qpath, gpath):
            hashes[path.as_posix()] = sha(path)
    manifest = folder/'manifest.json'
    if freeze and not any(fails.values()) and not manifest.exists():
        with manifest.open('x') as file:
            json.dump(hashes, file, ensure_ascii=False, indent=2)
            file.write('\n')
    recorded = json.loads(manifest.read_text()) if manifest.exists() else {}
    fails['파일 해시'] = sorted(p for p in hashes.keys() | recorded.keys() if hashes.get(p) != recorded.get(p))
    return report({name: (not items, f"{'어긋난 파일' if name == '파일 해시' else '실패'} {len(items)}개 "
                                     f"{' '.join(items)}".rstrip()) for name, items in fails.items()})


if __name__ == '__main__':
    cfg, args = config_args('configs/eval.yaml', lambda p: p.add_argument('--freeze', action='store_true'))
    try:
        code = check(cfg, args.freeze)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f'[Fail] 평가셋 입력 {exc}')
        code = 1
    raise SystemExit(code)
