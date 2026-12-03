# 정책금융 자료와 평가셋

프로젝트 구조와 검증 순서는 README.md에 있다. 필수 요구사항 1~3을 1인이 담당한다.

## 검증 명령

```bash
python3 -m kb_build.validate --config configs/kb.yaml
python3 -m agent_eval.check_gold --config configs/eval.yaml
```

평가셋 동결은 작성자가 정답과 허용 오차를 입력하고 검토한 뒤에 수행한다.
