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
    unread = sum(not (c['text'].strip() and c['doc_id'] in ids) for c in chunks)
    empty = sum(not all(c.get(k) for k in ('source_url', 'license', 'retrieved_at')) for c in chunks)
    dup_chunks = len(chunks) - len({c['chunk_id'] for c in chunks})
    dup_rows = len(table) - len({r['row_id'] for r in table})
    bad = sum(not numeric(r.get(k)) for r in table for k in cols)
    stale = sorted(n for n in files.keys() | manifest['files'].keys() if files.get(n) != manifest['files'].get(n))
    checks = {
        '청크 읽힘': (bool(chunks) and not unread, f'{len(chunks)}개 중 읽지 못한 청크 {unread}개'),
        '출처 필드': (not empty, f'비어 있는 청크 {empty}개'),
        'chunk_id 고유성': (not dup_chunks, f'중복 {dup_chunks}개'),
        '문서 수': (len(ids) >= 8 and ids == {c['doc_id'] for c in chunks}, f'documents={len(ids)}'),
        '표 규모': (len(table) >= 100 and len(cols) >= 3, f'table_rows={len(table)} numeric_columns={len(cols)}'),
        'row_id 고유성': (not dup_rows, f'중복 {dup_rows}개'),
        '숫자 열': (not bad, f'숫자로 바꿀 수 없는 값 {bad}개'),
        'manifest 해시': (not stale, f"어긋난 파일 {len(stale)}개 {' '.join(stale)}".rstrip()),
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
