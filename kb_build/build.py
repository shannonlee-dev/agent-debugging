import platform
import re
from collections import defaultdict
from pathlib import Path

import bs4
import yaml
from bs4 import BeautifulSoup

from kb_build.common import config_args, csv_rows, dump, sha, write_csv, write_lines

SCHEMA = {
    'row_id': ('string', '', '표 행 식별자'),
    'dimension': ('string', '', '미소금융 집계 기준'),
    'group': ('string', '', '대상 집단'),
    'year': ('integer', '년', '실적 연도'),
    'amount': ('integer', '억원', '지원 금액'),
    'count': ('integer', '건', '지원 건수'),
    'mean_amount': ('number', '만원/건', '금액 × 10000 / 건수, 소수 둘째 자리 반올림'),
}


def paragraphs(body):
    for el in body.select('figure, table, .imageWrap, script, style'):
        el.decompose()
    for p in body.find_all(['p', 'div']):
        if p.find(['p', 'div']):
            continue
        text = ' '.join(p.get_text(' ', strip=True).split())
        if text and not any(t in text for t in ('문의', '@', '재배포', '사진=', '저작권자', 'ⓒ')):
            yield text


def document(cfg, source):
    html = (Path(cfg['raw']) / source['file']).read_text()
    if '텍스트에 한하여 공공누리 제1유형' not in html:
        raise ValueError(f"이용 조건 확인 필요 {source['file']}")
    soup = BeautifulSoup(html, 'html.parser')
    doc_id = source['id']
    doc = dict(doc_id=doc_id, title=soup.title.get_text().split(' - 정책뉴스')[0],
               publisher='대한민국 정책브리핑', source_url=source['url'],
               license='공공누리 제1유형 (본문 텍스트)', retrieved_at=cfg['retrieved_at'])
    date = re.search(r"const regiDate = '([0-9.]+)'", html)[1]
    body = soup.select_one('.view_cont')
    if body is None:
        raise ValueError(f"정책 뉴스 본문을 찾을 수 없음 {source['file']}")
    chunks = []
    block = ''
    for para in paragraphs(body):
        if block and len(block) + len(para) + 1 > cfg['chunk_chars']:
            chunks.append(block)
            block = ''
        block = (block + ' ' + para).strip()
    if block:
        chunks.append(block)
    if not chunks:
        raise ValueError(doc_id)
    return doc, [dict(chunk_id=f'{doc_id}#c{i:03}', doc_id=doc_id, text=f"{date} {doc['title']} — {text}",
                      pages=[doc_id+'#p001'], source_url=doc['source_url'],
                      license=doc['license'], retrieved_at=doc['retrieved_at'])
                 for i, text in enumerate(chunks, 1)]


def build(cfg, out, invalid):
    out.mkdir(parents=True, exist_ok=True)
    docs, chunks, rows = [], [], []
    for source in cfg['documents']:
        doc, parts = document(cfg, source)
        docs.append(doc)
        chunks.extend(parts)
    for source in cfg['tables']:
        for original in csv_rows(Path(cfg['raw']) / source['file'], source['encoding']):
            r = {key: original[column].strip() for key, column in source['columns'].items()}
            amount, count = int(r['amount']), int(r['count'])
            rows.append(dict(row_id=f'R{len(rows)+1:04}', dimension=source['group'],
                             group=r['group'], year=r['year'], amount=amount, count=count,
                             mean_amount=round(amount * 10000 / count, 2)))
    if invalid:
        chunks[0]['source_url'] = ''
        chunks[1]['chunk_id'] = chunks[0]['chunk_id']
        rows[0]['amount'] = '비숫자'
    write_csv(out/'documents.csv', docs)
    write_csv(out/'policy_table.csv', rows)
    write_lines(out/'chunks.jsonl', chunks)
    dump(out/'table_schema.json', {k: dict(type=v[0], unit=v[1], description=v[2]) for k,v in SCHEMA.items()})
    index = defaultdict(list)
    for chunk in chunks:
        for token in sorted(set(re.findall(r'\w+', chunk['text'].lower()))):
            index[token].append(chunk['chunk_id'])
    (out/'index').mkdir(exist_ok=True)
    dump(out/'index/postings.json', index)
    files = {p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file() and p.name != 'manifest.json'}
    if invalid:
        files['documents.csv'] = '0' * 64
    dump(out/'manifest.json', dict(rule_version=1, python=platform.python_version(),
         libraries={'beautifulsoup4': bs4.__version__, 'PyYAML': yaml.__version__},
         documents=len(docs), chunks=len(chunks), table_rows=len(rows), files=files))


def options(parser):
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--invalid', action='store_true')


if __name__ == '__main__':
    cfg, args = config_args('configs/kb.yaml', options)
    build(cfg, args.output, args.invalid)
