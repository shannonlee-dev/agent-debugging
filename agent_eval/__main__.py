"""답변, 실행 기록, 정답, 지식 베이스 파일만 읽어 정답률, 근거 충실성, 계산 정확도와 게이트 3개를 계산한다."""
import argparse
import csv
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from agent.tools import calc
from kb_build.common import csv_rows, dump, jsonl, sha

CALC_TYPES = ('table_calc', 'doc_plus_calc')
COMMON = ('trace_id', 'question_id', 'step', 'kind', 'started_at', 'duration_ms')
KIND_KEYS = {
    'question': ('text',),
    'model_call': ('prompt_version', 'prompt_sha256', 'model', 'params', 'cache_hit', 'response_text', 'requested'),
    'tool_call': ('tool', 'args', 'result', 'error'),
    'answer': ('final_value', 'answer_text', 'citations', 'abstained'),
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        return float(str(value).replace(',', ''))
    except ValueError:
        return None


def close(value, target, tol):
    return value is not None and abs(value - target) <= (0.01 if target == 0 else abs(target) * tol)


def matches(final_value, gold):
    for target in gold['expected']:
        if isinstance(target, str):
            if ' '.join(str(final_value).split()) == ' '.join(target.split()):
                return True
        elif close(number(final_value), target, gold['tol']):
            return True
    return False


def trace_ok(spans, qid):
    """요구사항 5의 스팬 규칙"""
    if not spans or spans[0].get('kind') != 'question' or spans[-1].get('kind') != 'answer':
        return False
    for i, span in enumerate(spans, 1):
        keys = KIND_KEYS.get(span.get('kind'))
        if keys is None or any(k not in span for k in COMMON + keys):
            return False
        if span['step'] != i or span['question_id'] != qid or span['trace_id'] != spans[0]['trace_id']:
            return False
        if span['kind'] == 'tool_call' and span['error'] is None:
            id_key = {'search_docs': 'chunk_ids', 'query_table': 'row_ids'}.get(span['tool'])
            if id_key and not isinstance((span['result'] or {}).get(id_key), list):
                return False
    return True


def seen_ids(spans):
    """같은 실행 기록의 검색 결과와 표 조회 결과에 나온 ID"""
    ids = set()
    for span in spans:
        if span.get('kind') == 'tool_call' and span.get('error') is None and isinstance(span.get('result'), dict):
            ids.update(span['result'].get('chunk_ids') or [])
            ids.update(span['result'].get('row_ids') or [])
    return ids


def last_calc_value(spans):
    calls = [s for s in spans if s.get('kind') == 'tool_call' and s.get('tool') == 'calculate']
    return number((calls[-1].get('result') or {}).get('value')) if calls and calls[-1].get('error') is None else None


def reference(gold, table):
    spec = gold['calc_spec']
    return calc(spec['op'], [float(table[r][spec['column']]) for r in spec['row_ids']])


def ratio(hits):
    return round(sum(hits) / len(hits), 4) if hits else None


def record_run(run, gold_path, eval_folder, output):
    """eval 정답을 읽기 전에 코드, 설정, 프롬프트의 버전과 동결 때 기록한 정답 해시를 남긴다."""
    run_args = json.loads((run/'run_args_agent.json').read_text())
    config = Path(run_args['config'])
    prompts = yaml.safe_load(config.read_text())['prompt']
    prompt = Path(prompts['baseline' if '--mode baseline' in run_args['command'] else 'agent'])
    manifest = json.loads((eval_folder/'manifest.json').read_text())
    dump(output/'eval_run_before.json', dict(
        code_commit=subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip(),
        config_sha256=sha(config), prompt_sha256=sha(prompt),
        gold_sha256=manifest[gold_path.as_posix()], recorded_at=now()))


def evaluate(run, gold_path, kb):
    answers = {a['question_id']: a for a in jsonl(run/'answers.jsonl')} if (run/'answers.jsonl').exists() else {}
    pages = {c['chunk_id']: set(c['pages']) for c in jsonl(kb/'chunks.jsonl')}
    table = {r['row_id']: r for r in csv_rows(kb/'policy_table.csv')}
    golds = jsonl(gold_path)
    rows, failures = [], []
    bad_citations = total_citations = 0
    for gold in golds:
        qid, kind = gold['question_id'], gold['qtype']
        path = run/'traces'/f'{qid}.jsonl'
        spans = jsonl(path) if path.exists() else []
        answer = answers.get(qid)
        complete = answer is not None and trace_ok(spans, qid)
        cites = answer['citations'] if answer and isinstance(answer.get('citations'), list) else []
        invalid = [c for c in cites if c not in seen_ids(spans)]
        bad_citations, total_citations = bad_citations + len(invalid), total_citations + len(cites)
        if answer is None:
            correct = grounded = False
        elif gold['abstain_expected']:
            correct, grounded = answer['abstained'] is True, (not cites if answer['abstained'] else False)
        else:
            correct = not answer['abstained'] and matches(answer['final_value'], gold)
            cited = {p for c in cites for p in pages.get(c, ())} | {c for c in cites if c in table}
            grounded = not cites if answer['abstained'] else \
                bool(cites) and not invalid and bool(cited & set(gold['evidence_ids']))
        calc_ok = None
        if kind in CALC_TYPES:
            calc_ok = close(last_calc_value(spans), reference(gold, table), gold['tol'])
        rows.append(dict(qtype=kind, correct=correct, grounded=grounded, calc_ok=calc_ok))
        flags = ['wrong_answer', 'trace_incomplete'] if answer is None else \
            [f for f, bad in (('wrong_answer', not correct), ('not_grounded', not grounded),
                              ('trace_incomplete', not complete), ('citation_invalid', bool(invalid)),
                              ('calc_mismatch', calc_ok is False)) if bad]
        if flags:
            failures.append(dict(question_id=qid, qtype=kind, flags=';'.join(flags),
                                 answer_text=answer['answer_text'] if answer else ''))
        rows[-1]['complete'] = complete

    def summary(part, kind=None):
        out = dict(n=len(part), answer_accuracy=ratio([r['correct'] for r in part]),
                   groundedness=ratio([r['grounded'] for r in part]))
        if kind in CALC_TYPES or kind is None:
            out['calc_accuracy'] = ratio([r['calc_ok'] for r in part if r['calc_ok'] is not None])
        if kind == 'no_evidence':
            out['abstain_accuracy'] = out['answer_accuracy']
        return out

    kinds = list(dict.fromkeys(g['qtype'] for g in golds))
    calc_rows = [r for r in rows if r['calc_ok'] is not None]
    gates = [dict(name=name, count=count, value=round(count / total, 4) if total else 0.0, threshold=0, passed=count == 0)
             for name, count, total in (
                 ('trace_complete', sum(not r['complete'] for r in rows), len(rows)),
                 ('citation_valid', bad_citations, total_citations),
                 ('calc_tool_match', sum(not r['calc_ok'] for r in calc_rows), len(calc_rows)))]
    metrics = dict(by_qtype={k: summary([r for r in rows if r['qtype'] == k], k) for k in kinds},
                   overall=summary(rows), gates=gates, gold_sha256=sha(gold_path),
                   passed=all(g['passed'] for g in gates), computed_at=now())
    return metrics, failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default='configs/eval.yaml')
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--gold', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--record-run', action='store_true')
    args = parser.parse_args()
    cfg = yaml.safe_load(Path(args.config).read_text())
    kb = Path(cfg['kb'])
    args.output.mkdir(parents=True, exist_ok=True)
    if args.record_run:
        record_run(args.run, args.gold, Path(cfg['eval']), args.output)
    metrics, failures = evaluate(args.run, args.gold, kb)
    dump(args.output/'eval_metrics.json', metrics)
    with (args.output/'failures.csv').open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=['question_id', 'qtype', 'flags', 'answer_text'])
        writer.writeheader()
        writer.writerows(failures)
    outputs = ['eval_metrics.json', 'failures.csv'] + (['eval_run_before.json'] if args.record_run else [])
    dump(args.output/'run_args_eval.json', dict(
        command=' '.join(['python -m agent_eval'] + sys.argv[1:]), config=args.config,
        inputs=[str(p) for p in (args.run/'answers.jsonl', args.run/'traces', args.gold,
                                 kb/'chunks.jsonl', kb/'policy_table.csv')],
        outputs=[str(args.output/n) for n in outputs]))
    o = metrics['overall']
    print(f"answer_accuracy={o['answer_accuracy']} groundedness={o['groundedness']} "
          f"calc_accuracy={o['calc_accuracy']} failures={len(failures)} passed={str(metrics['passed']).lower()}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
