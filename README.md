# 서민·청년 금융 지원 정책 지식 베이스

1인 수행 과제로 공개 정책 문서와 미소금융 지원 실적을 결합해 평가 질문의 근거를 재현한다. 현재 범위는 자료 확보, 지식 베이스 구축, 평가셋 작성·검증이다. 원본별 이용 조건, 출처, 변환 과정은 [데이터 카드](data/DATA_CARD.md)에 있다.

| 모듈 | 요구사항 | 담당자 |
| --- | --- | --- |
| 자료와 평가셋 | 1~3 | shannonlee-dev |

## 실행

Python 3.11 이상에서 저장소 루트를 작업 디렉터리로 사용한다.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m kb_build.fetch --config configs/kb.yaml
python -m kb_build.build --config configs/kb.yaml --output data/kb
python -m kb_build.validate --config configs/kb.yaml
python -m kb_build.build --config configs/kb.yaml --invalid --output data/kb/invalid_cases
python -m kb_build.validate --config configs/kb.yaml --input data/kb/invalid_cases
```

첫 다운로드에는 네트워크가 필요하다. 이후에는 로컬 원본을 재사용한다. 설정의 수집일은 이번 스냅샷 기준이며 공식 기사가 수정되면 재수집 결과가 달라질 수 있다. 두 CSV의 순서와 원본 행 순서로 행 ID를 정한다. HTML 한 건을 한 쪽으로 보고 설정의 목표 글자 수에 맞춰 본문 문단을 묶는다. 긴 문단은 보존한다. 검색 인덱스는 단어별 청크 ID 목록이다. 정상 검증은 종료 코드 0, 오류 데이터는 출처 누락·중복 청크 ID·숫자 변환·해시 검사 실패로 종료 코드 1을 반환한다. 실행 원문은 `outputs/kb_validate.log`와 `outputs/kb_invalid.log`에 있다.

```bash
python -m kb_build.validate --config configs/kb.yaml > outputs/kb_validate.log; echo "exit=$?" >> outputs/kb_validate.log; cat outputs/kb_validate.log
```

```text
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
```

## 평가셋 작성과 동결

`data/eval/questions_<split>.jsonl`은 문서 사실, 표 조회, 표 계산, 문서와 계산의 결합, 근거 없음 순서로 다섯 유형을 반복한다. dev 40개, eval 20개, dry_run 5개다. 문서와 계산의 결합 문항은 기사에서 발표 연도를 찾은 뒤 해당 연도와 직전 연도의 표를 비교한다.

같은 폴더의 `gold_<split>.jsonl`에 답이 있는 52문항의 허용 정답과 근거를 기록했다. 나머지 13문항은 자료에 근거가 없어 답변을 보류한다. 답이 있는 52문항 모두 정답이 근거와 일치하는지 확인했다. 문서 사실은 근거 쪽 원문에서, 표 조회는 근거 행 값에서, 계산형은 `agent_eval.check_gold`의 재계산으로 확인했다. 숫자는 질문에 지정한 단위와 정밀도로 비교한다. dev의 비율·증감률 문항은 반올림을 고려해 상대 허용 오차 0.0001(dev_q003, dev_q008) 또는 0.0005(dev_q034)를 적용하고, 나머지 숫자 문항은 0을 적용한다. 참값이 0인 경우 규격의 절대 허용 오차 0.01을 적용한다.

질문·정답 파일 6개의 SHA-256은 `python -m agent_eval.check_gold --config configs/eval.yaml --freeze`로 `data/eval/manifest.json`에 기록했다. 이 옵션은 8개 검사가 모두 통과하고 manifest가 아직 없을 때만 파일을 만든다. eval 정답은 동결 후 수정하지 않는다. 동결 상태를 확인하려면 다음 명령을 실행한다.

```bash
python -m agent_eval.check_gold --config configs/eval.yaml > outputs/check_gold.log
status=$?
echo "exit=$status" >> outputs/check_gold.log
cat outputs/check_gold.log
```

```text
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

현재 검사 결과는 `outputs/check_gold.log`에 있다. 개선 전 dev 실패가 서로 다른 원인에 걸치도록 여러 행 계산(dev_q013, dev_q028), 단위가 다른 열(dev_q007), 비슷한 수치와 용어(dev_q016, dev_q021, dev_q022), 기사 속 다른 연도(dev_q024), 표에 없는 교차 집단(dev_q015)과 근거 없는 유사 사실(dev_q025) 문항을 넣었다. 원인 분포는 개선 전 dev 평가에서 확인하고, 2가지 미만이면 eval은 그대로 두고 dev를 수정해 다시 측정한다. 수록된 정책 자료는 발표 시점의 평가용 기록이다.
