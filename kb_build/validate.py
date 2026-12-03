import json
import math
from pathlib import Path

from kb_build.common import config_args, csv_rows, jsonl, report, sha


def numeric(value):
    try:
        return math.isfinite(float(value))
    except (ValueError, TypeError):
        return False


def validate(path):
    chunks = jsonl(path/'chunks.jsonl')
    docs = csv_rows(path/'documents.csv')
    table = csv_rows(path/'policy_table.csv')
    schema = json.loads((path/'table_schema.json').read_text())
    manifest = json.loads((path/'manifest.json').read_text())
    cols = [k for k, v in schema.items() if v['type'] in ('integer', 'number')]
    files = {p.name: sha(p) for p in sorted(path.iterdir()) if p.is_file() and p.name != 'manifest.json'}
    ids = {d['doc_id'] for d in docs}
    checks = {
        '청크 읽힘': bool(chunks) and all(c['text'].strip() and c['doc_id'] in ids for c in chunks),
        '출처 필드': all(c.get(k) for c in chunks for k in ('source_url', 'license', 'retrieved_at')),
        'chunk_id 고유성': len({c['chunk_id'] for c in chunks}) == len(chunks),
        '문서 수': len(ids) >= 8 and ids == {c['doc_id'] for c in chunks},
        '표 규모': len(table) >= 100 and len(cols) >= 3,
        'row_id 고유성': len({r['row_id'] for r in table}) == len(table),
        '숫자 열': all(numeric(r.get(k)) for r in table for k in cols),
        'manifest 해시': files == manifest['files'],
    }
    code = report(checks)
    print(f'documents={len(ids)} chunks={len(chunks)} table_rows={len(table)} numeric_columns={len(cols)}')
    return code


if __name__ == '__main__':
    cfg, args = config_args('configs/kb.yaml', lambda p: p.add_argument('--input', type=Path))
    try:
        code = validate(args.input or Path(cfg['kb']))
    except (OSError, ValueError, KeyError) as exc:
        print(f'[Fail] 입력 읽기 {exc}')
        code = 1
    raise SystemExit(code)
