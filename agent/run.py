"""질문마다 모델이 도구를 요청하고 답할 때까지(최대 max_steps번 모델 호출) 반복하며 실행 기록을 남긴다."""
import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import yaml

from agent.model_client import CacheMiss, ModelClient
from agent.tool_contracts import TOOLS
from agent.tools import Tools
from kb_build.common import dump, jsonl, write_lines

NUDGE = '아직 도구를 부르지 않았다. 근거는 도구 결과뿐이니 search_docs나 query_table을 먼저 불러 확인한 뒤 답한다.'
ABSTAIN = dict(final_value=None, answer_text='자료에 근거가 없어 답하지 않습니다.', citations=[], abstained=True)


class Trace:
    def __init__(self, question_id):
        self.spans, self.base = [], dict(trace_id=uuid.uuid4().hex, question_id=question_id)

    def start(self):
        return datetime.now(timezone.utc), time.perf_counter()

    def add(self, began, kind, **fields):
        at, t0 = began
        self.spans.append(dict(self.base, step=len(self.spans) + 1, kind=kind,
                               started_at=at.isoformat(timespec='milliseconds').replace('+00:00', 'Z'),
                               duration_ms=round((time.perf_counter() - t0) * 1000, 3), **fields))


def parse_answer(content):
    try:
        raw = json.loads(content[content.index('{'):content.rindex('}') + 1])
        citations = [str(c) for c in raw.get('citations') or []]
        if raw.get('abstained') or raw.get('final_value') is None:
            return ABSTAIN
        return dict(final_value=raw['final_value'], answer_text=str(raw.get('answer_text', '')),
                    citations=citations, abstained=False)
    except (ValueError, TypeError, AttributeError):
        return dict(ABSTAIN, answer_text='응답 형식을 해석하지 못해 답을 보류합니다.')


def solve(question, client, tools, cfg, prompt, baseline):
    trace = Trace(question['question_id'])
    trace.add(trace.start(), 'question', text=question['question'])
    messages = [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': question['question']}]
    answer, used_tool, nudged = ABSTAIN, False, False
    for _ in range(cfg['max_steps']):
        began = trace.start()
        message, fields = client.chat(messages, None if baseline else TOOLS)
        calls = [] if baseline else message.get('tool_calls') or []
        names = [c['function']['name'] for c in calls]
        trace.add(began, 'model_call', prompt_version=cfg['prompt']['version'], **fields,
                  requested=','.join(names) or 'answer')
        if not calls:
            if baseline or used_tool or nudged:
                answer = parse_answer(message.get('content') or '')
                break
            nudged = True  # 도구 결과 없이 답하면 한 번 되묻는다
            messages += [{'role': 'assistant', 'content': message.get('content') or ''}, {'role': 'user', 'content': NUDGE}]
            continue
        used_tool = True
        messages.append({'role': 'assistant', 'content': message.get('content') or '',  # 무작위 호출 id 제외
                         'tool_calls': [{'function': c['function']} for c in calls]})
        for call, name in zip(calls, names):
            began = trace.start()
            args = call['function'].get('arguments') or {}
            if name == 'search_docs' and isinstance(args, dict):
                args = dict(args, k=cfg['search']['k'])
            shown, logged, error = tools.call(name, args)
            trace.add(began, 'tool_call', tool=name, args=args, result=logged, error=error)
            messages.append({'role': 'tool', 'tool_name': name, 'content': json.dumps(shown, ensure_ascii=False)})
    trace.add(trace.start(), 'answer', **answer)
    return dict(question_id=question['question_id'], **answer), trace.spans


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default='configs/agent.yaml')
    parser.add_argument('--questions', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--replay', action='store_true')
    parser.add_argument('--mode', choices=('agent', 'baseline'), default='agent')
    parser.add_argument('--cache-dir', default='outputs/llm_cache')
    args = parser.parse_args()
    cfg = yaml.safe_load(Path(args.config).read_text())
    baseline = args.mode == 'baseline'
    prompt_path = Path(cfg['prompt']['baseline' if baseline else 'agent'])
    kb = Path(cfg['kb'])
    questions = [dict(question_id=q['question_id'], question=q['question']) for q in jsonl(args.questions)]
    client, tools = ModelClient(cfg['model'], args.cache_dir, args.replay), Tools(kb, cfg['search']['k'])
    answers, traces = [], args.output / 'traces'
    traces.mkdir(parents=True, exist_ok=True)
    for question in questions:
        try:
            answer, spans = solve(question, client, tools, cfg, prompt_path.read_text(), baseline)
        except CacheMiss as miss:
            print(f'[CacheMiss] {question["question_id"]} {miss}')
            return 1
        answers.append(answer)
        write_lines(traces / f'{question["question_id"]}.jsonl', spans)
        print(question['question_id'], 'abstained' if answer['abstained'] else answer['final_value'], flush=True)
    write_lines(args.output / 'answers.jsonl', answers)
    inputs = [args.questions, Path(args.config), prompt_path] + \
        ([] if baseline else [kb/'chunks.jsonl', kb/'index/postings.json', kb/'policy_table.csv'])
    dump(args.output / 'run_args_agent.json', dict(
        command=' '.join(['python -m agent.run'] + sys.argv[1:]), config=args.config,
        inputs=[str(p) for p in inputs], outputs=[str(args.output / n) for n in ('answers.jsonl', 'traces')]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
