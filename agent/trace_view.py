"""실행 기록을 스팬마다 한 줄(step, kind, 도구 이름 또는 요청, 오류, 결과 요약)로 출력한다."""
import argparse
from pathlib import Path

from kb_build.common import jsonl


def line(span):
    kind = span['kind']
    if kind == 'question':
        detail = span['text']
    elif kind == 'model_call':
        detail = f"requested={span['requested']} cache_hit={str(span['cache_hit']).lower()}"
    elif kind == 'tool_call':
        result = span['result'] or {}
        ids = result.get('chunk_ids') or result.get('row_ids') or ([result['value']] if 'value' in result else [])
        detail = f"{span['tool']} error={span['error']} result={','.join(map(str, ids))}"
    else:
        detail = f"abstained={str(span['abstained']).lower()} final_value={span['final_value']} citations={len(span['citations'])}개"
    return f"step {span['step']} {kind:<11} {detail}"


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--trace', type=Path, required=True)
    for span in jsonl(parser.parse_args().trace):
        print(line(span))
