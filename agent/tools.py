"""도구 구현. 지식 베이스 파일만 읽고 정답 파일은 읽지 않는다."""
import json
import math
import re
from collections import Counter
from statistics import mean

from agent.tool_contracts import OPS
from kb_build.common import csv_rows, jsonl


def calc(op, values):
    if op == 'sum':
        return sum(values)
    if op == 'mean':
        return mean(values)
    a, b = values
    return {'diff': a - b, 'ratio': a / b if b else None,
            'pct_change': (b - a) / a * 100 if a else None}[op]


class Tools:
    def __init__(self, kb, k):
        self.k = k
        self.chunks = {c['chunk_id']: c for c in jsonl(kb/'chunks.jsonl')}
        self.postings = json.loads((kb/'index/postings.json').read_text())
        self.rows = csv_rows(kb/'policy_table.csv')

    def search_docs(self, query=None, k=None, **_):
        if not isinstance(query, str) or not query.strip():
            return {'error': 'EMPTY_QUERY'}
        scores = Counter()
        for term in set(re.findall(r'\w+', query.lower())):
            ids = self.postings.get(term, [])
            for chunk_id in ids:
                scores[chunk_id] += math.log(1 + len(self.chunks) / len(ids))
        top = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:k or self.k]
        return [dict(chunk_id=c, score=round(s, 4), text=self.chunks[c]['text']) for c, s in top]

    def query_table(self, filters=None, columns=None, **_):
        filters, columns = filters or {}, columns or list(self.rows[0])[1:]
        if not isinstance(filters, dict) or not isinstance(columns, list) or \
                not set(filters) | set(columns) <= set(self.rows[0]):
            return {'error': 'UNKNOWN_COLUMN'}
        want = {key: {str(int(x) if isinstance(x, float) and x.is_integer() else x)
                      for x in (v if isinstance(v, list) else [v])} for key, v in filters.items()}
        rows = [{'row_id': r['row_id'], **{c: r[c] for c in columns}} for r in self.rows
                if all(r[key] in v for key, v in want.items())]
        return rows or {'error': 'NO_ROWS'}

    def calculate(self, op=None, values=None, **_):
        if op not in OPS:
            return {'error': 'UNKNOWN_OP'}
        if not isinstance(values, list) or not values or \
                any(type(v) not in (int, float) or not math.isfinite(v) for v in values) or \
                (op in ('diff', 'ratio', 'pct_change') and len(values) != 2):
            return {'error': 'BAD_VALUES'}
        value = calc(op, values)
        return {'error': 'DIVIDE_BY_ZERO'} if value is None else dict(value=value, op=op, inputs=values)

    def call(self, name, args):
        """(모델에게 줄 결과, 실행 기록용 결과, 오류 코드)"""
        tool = getattr(self, name, None) if name in ('search_docs', 'query_table', 'calculate') else None
        out = tool(**args) if tool and isinstance(args, dict) else {'error': 'UNKNOWN_TOOL' if not tool else 'BAD_VALUES'}
        if isinstance(out, dict) and 'error' in out:
            return out, None, out['error']
        if name == 'search_docs':
            return out, {'chunk_ids': [h['chunk_id'] for h in out], 'scores': [h['score'] for h in out]}, None
        if name == 'query_table':
            return out, {'row_ids': [r['row_id'] for r in out], 'rows': out}, None
        return out, out, None
