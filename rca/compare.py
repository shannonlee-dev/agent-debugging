"""개선 전후 eval 평가와 원인 분류를 비교해 compare_summary.json을 만든다."""
import argparse
import json
from collections import Counter
from pathlib import Path

from kb_build.common import csv_rows, dump

CAUSES = ('검색', '추론', '계산', '프롬프트', '도구 정의')


def side(run, analysis):
    metrics = json.loads((run/'eval_metrics.json').read_text())
    counts = Counter(r['root_cause'] for r in analysis)
    return metrics, dict(answer_accuracy=metrics['overall']['answer_accuracy'],
                         groundedness=metrics['overall']['groundedness'],
                         calc_accuracy=metrics['overall']['calc_accuracy'], by_qtype=metrics['by_qtype'],
                         failures_by_cause={c: counts.get(c, 0) for c in CAUSES})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--before', type=Path, required=True)
    parser.add_argument('--after', type=Path, required=True)
    parser.add_argument('--fixlog', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    before_rows = [r for r in csv_rows(args.output/'failure_analysis.csv') if r['split'] == 'eval']
    m_before, before = side(args.before, before_rows)
    m_after, after = side(args.after, csv_rows(args.output/'failure_analysis_after.csv'))
    failed_before = {r['question_id'] for r in csv_rows(args.before/'failures.csv')}
    failed_after = {r['question_id'] for r in csv_rows(args.after/'failures.csv')}
    recorded = json.loads((args.before/'eval_run_before.json').read_text())['gold_sha256']
    gates = [
        dict(name='rca_coverage', passed=failed_before <= {r['question_id'] for r in before_rows}),
        dict(name='comparison_valid', passed=m_before['gold_sha256'] == m_after['gold_sha256'] == recorded and
             all(set(s['failures_by_cause']) == set(CAUSES) for s in (before, after))),
    ]
    targets = {r['root_cause'] for r in csv_rows(args.fixlog)}
    summary = dict(
        before=before, after=after, regressions=sorted(failed_after - failed_before), gates=gates,
        improvement=dict(accuracy_not_lower=after['answer_accuracy'] >= before['answer_accuracy'],
                         reduced_causes=[c for c in CAUSES if c in targets and
                                         after['failures_by_cause'][c] < before['failures_by_cause'][c]]),
        passed=all(g['passed'] for g in gates))
    dump(args.output/'compare_summary.json', summary)
    print(f"passed={str(summary['passed']).lower()} regressions={len(summary['regressions'])} "
          f"reduced_causes={summary['improvement']['reduced_causes']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
