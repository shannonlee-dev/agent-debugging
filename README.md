# 서민·청년 금융 지원 정책 지식 베이스

공개 정책 문서와 미소금융 지원 실적으로 평가 질문의 근거를 재현한다. 자료의 출처, 이용 조건, 변환 과정은 [데이터 카드](data/DATA_CARD.md)에 있다. 수록 자료와 정답은 발표 시점의 평가용 기록이며 실제 정책 안내가 아니다.

| 모듈 | 요구사항 | 담당자 |
| --- | --- | --- |
| 자료와 평가셋 | 1~3 | shannonlee-dev |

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
[Pass] 청크 읽힘
[Pass] 출처 필드
[Pass] chunk_id 고유성
[Pass] 문서 수
[Pass] 표 규모
[Pass] row_id 고유성
[Pass] 숫자 열
[Pass] manifest 해시
documents=8 chunks=39 table_rows=128 numeric_columns=4
exit=0
$ cat outputs/kb_invalid.log
[Pass] 청크 읽힘
[Fail] 출처 필드
[Fail] chunk_id 고유성
[Pass] 문서 수
[Pass] 표 규모
[Pass] row_id 고유성
[Fail] 숫자 열
[Fail] manifest 해시
documents=8 chunks=39 table_rows=128 numeric_columns=4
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
[Pass] 질문·정답 ID
[Pass] 질문 유형
[Pass] 분할별 수량
[Pass] 근거 ID
[Pass] 계산과 허용 오차
[Pass] 근거 없음 규칙
[Pass] 질문 중복
[Pass] 파일 해시
exit=0
```
