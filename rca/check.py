"""원인 분류 파일을 검사한다. 틀린 질문은 개선 전 실행 폴더의 failures.csv에 오른 질문이다."""
import re
from collections import Counter
from pathlib import Path

from kb_build.common import config_args, csv_rows, jsonl, report


def module2_owner(readme):
    """README 담당자 표에서 요구사항 4~5(모듈 2) 행의 담당자"""
    for line in readme.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) == 3 and re.fullmatch(r'4\s*~\s*5', cells[1]):
            return cells[2]
    return None


def check(cfg):
    rows = csv_rows(Path(cfg['analysis']))
    failed = {(split, f['question_id']) for split, run in cfg['runs'].items()
              for f in csv_rows(Path(run)/'failures.csv')}
    counts = Counter((r['split'], r['question_id']) for r in rows)
    missing = sorted(q for _, q in failed - counts.keys())
    extra = sorted(q for (s, q), n in counts.items() if n != 1 or (s, q) not in failed)
    bad_cause = [r['question_id'] for r in rows if r['root_cause'] not in cfg['causes']]
    bad_step = []
    for r in rows:
        trace = Path(cfg['runs'].get(r['split'], ''))/'traces'/f"{r['question_id']}.jsonl"
        steps = {str(s['step']) for s in jsonl(trace)} if trace.is_file() else set()
        if r['evidence_step'] not in steps:
            bad_step.append(r['question_id'])
    empty = [r['question_id'] for r in rows if not r['explanation'].strip()]
    owner = module2_owner(Path(cfg['readme']))
    same = [r['question_id'] for r in rows if not owner or r['analyst'].strip() in ('', owner)]

    def detail(items, label='어긋난 질문'):
        return f"{label} {len(items)}개 {' '.join(items)}".rstrip()

    code = report({
        '틀린 질문마다 분류 한 행': (not missing and not extra, f'누락 {len(missing)}개, 중복 또는 초과 {len(extra)}개 '
                                                     f"{' '.join(missing + extra)}".rstrip()),
        'root_cause 값': (not bad_cause, detail(bad_cause)),
        'evidence_step 존재': (not bad_step, detail(bad_step)),
        'explanation 작성': (not empty, detail(empty)),
        'analyst와 모듈 2 담당자 분리': (not same, f"분석자 {', '.join(sorted({r['analyst'] for r in rows}))}, "
                                               f'모듈 2 담당자 {owner}'),
    })
    by_split = {s: Counter(r['root_cause'] for r in rows if r['split'] == s) for s in cfg['runs']}
    print(' '.join(f"{s}_causes={len(c)} {dict(c)}" for s, c in by_split.items()))
    return code


if __name__ == '__main__':
    cfg, _ = config_args('configs/rca.yaml')
    try:
        code = check(cfg)
    except (OSError, KeyError, ValueError) as exc:
        print(f'[Fail] 원인 분류 입력 {exc}')
        code = 1
    raise SystemExit(code)
