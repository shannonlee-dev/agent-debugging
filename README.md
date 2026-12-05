# 서민·청년 금융 지원 정책 질의응답 에이전트

공개 정책 기사와 미소금융 지원 실적으로 질문에 답하는 에이전트를 만들고, 틀린 답의 원인을 실행 기록에서 찾아 개선한다. 자료의 출처와 이용 조건은 [데이터 카드](data/DATA_CARD.md), 분석과 판단은 [보고서](docs/REPORT.md)에 있다. 정답은 수집 자료에 기록된 사실이며 실제 정책 안내가 아니다.

| 모듈 | 요구사항 | 담당자 |
| --- | --- | --- |
| 자료와 평가셋 | 1~3 | shannonlee-dev |
| 에이전트와 실행 기록 | 4~5 | shannonlee-dev |
| 평가와 원인 분류 | 6~7 | shannonlee-dev |
| 개선과 보고 | 8~9 | shannonlee-dev |

Python 3.11 이상에서 저장소 루트를 작업 디렉터리로 쓴다. 아래 명령은 이 순서대로 실행한다.

```bash
python3 -m venv .venv && . .venv/bin/activate
python -m pip install -r requirements.txt
```

## 지식 베이스

첫 `fetch`만 네트워크가 필요하고, 이후에는 `data/raw/`의 원본을 재사용한다. 기사 한 건을 한 쪽으로 보고 본문 문단을 `chunk_chars`(550자) 안에서 묶는다.

```bash
python -m kb_build.fetch --config configs/kb.yaml
python -m kb_build.build --config configs/kb.yaml --output data/kb
python -m kb_build.validate --config configs/kb.yaml > outputs/kb_validate.log; echo "exit=$?" >> outputs/kb_validate.log
python -m kb_build.build --config configs/kb.yaml --invalid --output data/kb/invalid_cases
python -m kb_build.validate --config configs/kb.yaml --input data/kb/invalid_cases > outputs/kb_invalid.log; echo "exit=$?" >> outputs/kb_invalid.log
```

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

`data/eval/`에 dev 40, eval 20, dry_run 5문항이 있고 다섯 유형을 같은 수로 담는다. 답이 있는 52문항은 근거 원문, 행 값, 재계산과 대조했고, 근거 없음 13문항은 보류해야 맞는다. 허용 오차는 0이며 반올림한 비율은 dev_q003, dev_q008이 0.0001, dev_q034가 0.0005다. dev에는 여러 행 계산, 단위가 다른 열, 비슷한 용어, 기사 속 다른 연도 같은 함정을 넣었다.

파일 6개의 SHA-256은 `check_gold --freeze`로 `data/eval/manifest.json`에 기록했다. 이 옵션은 검사가 모두 통과하고 manifest가 없을 때만 동작하며, 동결 뒤에는 eval 정답을 수정하지 않는다.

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

모델은 [Ollama](https://ollama.com) v0.13.5의 `qwen2.5:7b-instruct`(digest `845dbda0ea48`)이고, `temperature 0, seed 0, num_ctx 8192, num_predict 512`로 호출한다(`configs/agent.yaml`). 다른 호스트는 `OLLAMA_HOST`로 지정한다. 모든 호출은 `agent/model_client.py`를 거치고, 응답은 요청 SHA-256 이름으로 `outputs/llm_cache/`에 저장된다. `--replay`는 캐시만 읽고, 없으면 `[CacheMiss]`를 출력하고 종료 코드 1로 끝난다.

```bash
ollama pull qwen2.5:7b-instruct
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dry_run.jsonl --output outputs/dry_run
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dry_run.jsonl --output outputs/dry_run --replay
python -m agent_eval --config configs/eval.yaml --run outputs/dry_run --gold data/eval/gold_dry_run.jsonl --output outputs/dry_run
python -m agent.trace_view --trace outputs/dry_run/traces/dry_run_q001.jsonl
```

- 도구 3개의 명세는 `agent/tool_contracts.py`, 구현은 `agent/tools.py`에 있다. 오류는 실행을 멈추지 않고 오류 코드로 돌려준다.
- 검색은 KB 인덱스의 단어 일치에 희귀도 가중치를 더하는 한 가지 방식이며 k=4다.
- 모델 호출은 질문당 최대 6번이고, 그 안에 답하지 않으면 보류한다. 도구를 부르지 않고 답하면 한 번 되묻는다.
- `--mode baseline`은 도구 없이 모델만으로 답한다.
- 청크 크기는 dev 질문으로 값별로 비교할 예정이다.

## 평가와 원인 분류

`agent_eval`은 모델과 네트워크 없이 답변, 실행 기록, 정답, KB 파일만 읽어 실행 폴더마다 `eval_metrics.json`, `failures.csv`, `run_args_eval.json`을 쓴다. 개선 전 eval은 `--record-run`으로 정답을 읽기 전에 `eval_run_before.json`을 먼저 쓴다. 틀린 질문은 `docs/REPORT.md`의 기준으로 `outputs/rca/failure_analysis.csv`에 분류했다.

```bash
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dev.jsonl --output outputs/dev_before
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dev.jsonl --output outputs/dev_baseline --mode baseline
python -m agent_eval --config configs/eval.yaml --run outputs/dev_before --gold data/eval/gold_dev.jsonl --output outputs/dev_before
python -m agent_eval --config configs/eval.yaml --run outputs/dev_baseline --gold data/eval/gold_dev.jsonl --output outputs/dev_baseline
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_eval.jsonl --output outputs/eval_before
python -m agent_eval --config configs/eval.yaml --run outputs/eval_before --gold data/eval/gold_eval.jsonl --output outputs/eval_before --record-run
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_eval.jsonl --output outputs/eval_baseline --mode baseline
python -m agent_eval --config configs/eval.yaml --run outputs/eval_baseline --gold data/eval/gold_eval.jsonl --output outputs/eval_baseline
python -m rca.check --config configs/rca.yaml
```

```text
[Pass] 틀린 질문마다 분류 한 행: 누락 0개, 중복 또는 초과 0개
[Pass] root_cause 값: 어긋난 질문 0개
[Pass] evidence_step 존재: 어긋난 질문 0개
[Pass] explanation 작성: 어긋난 질문 0개
[Fail] analyst와 모듈 2 담당자 분리: 분석자 shannonlee-dev, 모듈 2 담당자 shannonlee-dev
dev_causes=5 {'검색': 1, '도구 정의': 4, '계산': 4, '프롬프트': 10, '추론': 5} eval_causes=3 {'프롬프트': 5, '도구 정의': 3, '추론': 3}
exit=1
```

## 개선과 비교

개선 전 dev 분류를 근거로 조치 4건을 커밋 `6c51ca8`에 반영하고 `outputs/rca/fix_log.csv`에 적었다. 개선 후 eval 실패는 `failure_analysis_after.csv`에 같은 기준으로 분류했다.

```bash
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dev.jsonl --output outputs/dev_after
python -m agent_eval --config configs/eval.yaml --run outputs/dev_after --gold data/eval/gold_dev.jsonl --output outputs/dev_after
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_eval.jsonl --output outputs/eval_after
python -m agent_eval --config configs/eval.yaml --run outputs/eval_after --gold data/eval/gold_eval.jsonl --output outputs/eval_after
python -m rca.compare --before outputs/eval_before --after outputs/eval_after --fixlog outputs/rca/fix_log.csv --output outputs/rca
```

```text
passed=true regressions=2 reduced_causes=['추론', '프롬프트', '도구 정의']
```

| 실행 | 정답률 | 근거 충실성 | 계산 정확도 | 게이트 어긋남(trace_complete / citation_valid / calc_tool_match) |
| --- | ---: | ---: | ---: | --- |
| dev 베이스라인 | 0.175 | 0.775 | 0.0 | 0 / 0 / 16 |
| dev 개선 전 | 0.4 | 0.95 | 0.3125 | 0 / 0 / 11 |
| dev 개선 후 | 0.6 | 0.925 | 0.375 | 0 / 0 / 10 |
| eval 베이스라인 | 0.2 | 0.8 | 0.0 | 0 / 0 / 8 |
| eval 개선 전 | 0.45 | 0.9 | 0.375 | 0 / 0 / 5 |
| eval 개선 후 | 0.6 | 0.95 | 0.375 | 0 / 0 / 5 |

`outputs/dry_run`은 최종 에이전트로 다시 만들었다. 모든 실행은 `outputs/llm_cache/`만으로 `--replay`가 끝까지 돌며, 개선 전 실행은 커밋 `5b0e629`에서 replay한다. 실패 사례는 `notebooks/failures.ipynb`로 훑어본다.
