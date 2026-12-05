# 서민·청년 금융 지원 정책 지식 베이스

공개 정책 문서와 미소금융 지원 실적으로 평가 질문의 근거를 재현한다. 자료의 출처, 이용 조건, 변환 과정은 [데이터 카드](data/DATA_CARD.md)에 있다. 수록 자료와 정답은 발표 시점의 평가용 기록이며 실제 정책 안내가 아니다.

| 모듈 | 요구사항 | 담당자 |
| --- | --- | --- |
| 자료와 평가셋 | 1~3 | shannonlee-dev |
| 에이전트와 실행 기록 | 4~5 | shannonlee-dev |
| 평가와 원인 분류 | 6~7 | shannonlee-dev |

## 지식 베이스

Python 3.11 이상에서 저장소 루트를 작업 디렉터리로 쓴다. 첫 `fetch`만 네트워크가 필요하고, 이후에는 `data/raw/`의 원본을 재사용한다.

```bash
python3 -m venv .venv && . .venv/bin/activate
python -m pip install -r requirements.txt
python -m kb_build.fetch --config configs/kb.yaml
python -m kb_build.build --config configs/kb.yaml --output data/kb
python -m kb_build.validate --config configs/kb.yaml > outputs/kb_validate.log; echo "exit=$?" >> outputs/kb_validate.log
python -m kb_build.build --config configs/kb.yaml --invalid --output data/kb/invalid_cases
python -m kb_build.validate --config configs/kb.yaml --input data/kb/invalid_cases > outputs/kb_invalid.log; echo "exit=$?" >> outputs/kb_invalid.log
```

기사 한 건을 한 쪽으로 보고, 본문 문단을 `chunk_chars`(550자) 안에서 묶는다. 표의 행 ID는 설정에 적은 CSV 순서와 원본 행 순서로 정한다.

```text
$ cat outputs/kb_validate.log
[Pass] 청크 읽힘: 41개 중 읽지 못한 청크 0개
[Pass] 출처 필드: 비어 있는 청크 0개
[Pass] chunk_id 고유성: 중복 0개
[Pass] 문서 수: documents=8
[Pass] 표 규모: table_rows=128 numeric_columns=4
[Pass] row_id 고유성: 중복 0개
[Pass] 숫자 열: 숫자로 바꿀 수 없는 값 0개
[Pass] manifest 해시: 어긋난 파일 0개
documents=8 chunks=41 table_rows=128 numeric_columns=4
exit=0
$ cat outputs/kb_invalid.log
[Pass] 청크 읽힘: 41개 중 읽지 못한 청크 0개
[Fail] 출처 필드: 비어 있는 청크 1개
[Fail] chunk_id 고유성: 중복 1개
[Pass] 문서 수: documents=8
[Pass] 표 규모: table_rows=128 numeric_columns=4
[Pass] row_id 고유성: 중복 0개
[Fail] 숫자 열: 숫자로 바꿀 수 없는 값 1개
[Fail] manifest 해시: 어긋난 파일 1개 documents.csv
documents=8 chunks=41 table_rows=128 numeric_columns=4
exit=1
```

## 평가셋

`data/eval/`에 dev 40, eval 20, dry_run 5문항이 있다. 다섯 유형(문서 사실, 표 조회, 표 계산, 문서와 계산의 결합, 근거 없음)을 이 순서로 반복한다. 답이 있는 52문항은 근거 쪽 원문, 근거 행 값, 재계산과 대조했다. 근거 없음 13문항은 답을 보류해야 맞는다.

- 허용 오차(`tol`)는 0이다. 반올림한 비율·증감률은 dev_q003, dev_q008이 0.0001, dev_q034가 0.0005다.
- dev에는 개선 전 실패가 여러 원인에 걸치도록 함정을 넣었다.
  - 여러 행 계산: dev_q013, dev_q028
  - 단위가 다른 열: dev_q007
  - 비슷한 수치와 용어: dev_q016, dev_q021, dev_q022
  - 기사 속 다른 연도: dev_q024
  - 표에 없는 교차 집단: dev_q015
  - 근거 없는 유사 사실: dev_q025
- 원인이 2가지 미만으로 나오면 eval은 그대로 두고 dev를 고쳐 다시 측정한다.

파일 6개의 SHA-256은 `check_gold --freeze`로 `data/eval/manifest.json`에 기록했다. 이 옵션은 검사가 모두 통과하고 manifest가 없을 때만 동작한다. 동결 뒤에는 eval 정답을 수정하지 않는다.

```bash
python -m agent_eval.check_gold --config configs/eval.yaml > outputs/check_gold.log; echo "exit=$?" >> outputs/check_gold.log
```

```text
$ cat outputs/check_gold.log
[Pass] 질문·정답 ID: 실패 0개
[Pass] 질문 유형: 실패 0개
[Pass] 분할별 수량: 실패 0개
[Pass] 근거 ID: 실패 0개
[Pass] 계산과 허용 오차: 실패 0개
[Pass] 근거 없음 규칙: 실패 0개
[Pass] 질문 중복: 실패 0개
[Pass] 파일 해시: 어긋난 파일 0개
exit=0
```

## 에이전트

모델은 [Ollama](https://ollama.com) v0.13.5의 `qwen2.5:7b-instruct`(digest `845dbda0ea48`)이고, 결정적 설정 `temperature 0, seed 0, num_ctx 8192, num_predict 512`로 호출한다(`configs/agent.yaml`). 다른 호스트를 쓰려면 `OLLAMA_HOST`를 지정한다. 모든 모델 호출은 `agent/model_client.py`를 거친다. 응답은 요청 SHA-256 이름으로 `outputs/llm_cache/`에 저장된다. `--replay`는 이 캐시만 읽고, 캐시가 없으면 `[CacheMiss]`를 출력하고 종료 코드 1로 끝난다.

```bash
ollama pull qwen2.5:7b-instruct
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dry_run.jsonl --output outputs/dry_run
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dry_run.jsonl --output outputs/dry_run --replay
python -m agent.trace_view --trace outputs/dry_run/traces/dry_run_q001.jsonl
```

- 도구 3개의 명세는 `agent/tool_contracts.py`, 구현은 `agent/tools.py`에 있다. 오류가 나도 실행을 멈추지 않고 오류 코드를 결과로 돌려준다.
- 검색은 KB 인덱스의 단어 일치에 희귀도 가중치를 더하는 한 가지 방식이며 k=4다.
- 모델 호출은 질문당 최대 6번이다. 그 안에 답하지 않으면 답을 보류한다.
- `--mode baseline`은 도구 없이 모델만으로 답한다.
- 청크 크기(`chunk_chars`, 현재 550)는 평가 명령을 만든 뒤 dev 질문으로 값별로 비교할 예정이다.

## 평가

`agent_eval`은 모델과 네트워크 없이 답변, 실행 기록, 정답, KB 파일만 읽는다. 실행 폴더마다 `eval_metrics.json`, `failures.csv`, `run_args_eval.json`을 쓴다. 개선 전 eval은 `--record-run`으로 정답을 읽기 전에 `eval_run_before.json`을 먼저 쓴다. 숫자 답은 문자열이어도 쉼표를 뺀 숫자로 읽어 비교한다.

```bash
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dev.jsonl --output outputs/dev_before
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dev.jsonl --output outputs/dev_baseline --mode baseline
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_eval.jsonl --output outputs/eval_before
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_eval.jsonl --output outputs/eval_baseline --mode baseline
python -m agent_eval --config configs/eval.yaml --run outputs/dev_before --gold data/eval/gold_dev.jsonl --output outputs/dev_before
python -m agent_eval --config configs/eval.yaml --run outputs/dev_baseline --gold data/eval/gold_dev.jsonl --output outputs/dev_baseline
python -m agent_eval --config configs/eval.yaml --run outputs/eval_before --gold data/eval/gold_eval.jsonl --output outputs/eval_before --record-run
python -m agent_eval --config configs/eval.yaml --run outputs/eval_baseline --gold data/eval/gold_eval.jsonl --output outputs/eval_baseline
```

| 실행 | 정답률 | 근거 충실성 | 계산 정확도 | 게이트 어긋남(trace_complete / citation_valid / calc_tool_match) |
| --- | ---: | ---: | ---: | --- |
| dev 베이스라인 | 0.175 | 0.775 | 0.0 | 0 / 0 / 16 |
| dev 개선 전 | 0.4 | 0.95 | 0.3125 | 0 / 0 / 11 |
| eval 베이스라인 | 0.2 | 0.8 | 0.0 | 0 / 0 / 8 |
| eval 개선 전 | 0.45 | 0.9 | 0.375 | 0 / 0 / 5 |

## 원인 분류

개선 전 dev와 eval의 틀린 질문 35개를 `docs/REPORT.md`의 기준으로 `outputs/rca/failure_analysis.csv`에 분류했다. dev 실패는 원인 5가지에 모두 걸친다.

```bash
python -m rca.check --config configs/rca.yaml
```

```text
[Pass] 틀린 질문마다 분류 한 행: 누락 0개, 중복 또는 초과 0개
[Pass] root_cause 값: 어긋난 질문 0개
[Pass] evidence_step 존재: 어긋난 질문 0개
[Pass] explanation 작성: 어긋난 질문 0개
[Fail] analyst와 모듈 2 담당자 분리: 어긋난 질문 35개 dev_q001 dev_q002 dev_q004 dev_q005 dev_q006 dev_q007 dev_q009 dev_q013 dev_q014 dev_q016 dev_q018 dev_q019 dev_q021 dev_q022 dev_q024 dev_q025 dev_q026 dev_q027 dev_q028 dev_q029 dev_q031 dev_q033 dev_q036 dev_q039 eval_q001 eval_q003 eval_q006 eval_q008 eval_q009 eval_q010 eval_q011 eval_q012 eval_q016 eval_q018 eval_q019
dev_causes=5 {'검색': 1, '도구 정의': 4, '계산': 4, '프롬프트': 10, '추론': 5} eval_causes=3 {'프롬프트': 5, '도구 정의': 3, '추론': 3}
exit=1
```
