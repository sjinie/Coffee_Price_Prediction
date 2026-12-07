PASS

- **모드와 대상** — Hard code 재확인. Run 4 마지막 루프의 Task 2-1·2-2를 `e702e1c..6e79d34`에서 검토하고, 수정분은 `25b13c1..6e79d34`에서 결정 기록 경로를 제외해 확인했다. 검증 당시 HEAD `bbbc6b6`에는 대상 끝 커밋 이후 재확인 지시서만 추가돼 있었다.
- **실행한 명령과 결과**
  - 기준 1–3·11. 지정 venv의 `PY -m pytest -p no:cacheprovider`는 **241 passed, 17 skipped**였다. 258개를 수집해 Run 전 236개보다 늘었다. 극단치 피처의 계산·시점·결측, 사건 간격 경계, 두 묶음의 예측 일치와 `walk_forward` 연동 테스트가 통과했다.
  - 기준 4–6. `git merge-base --is-ancestor 99d0d16 c405d4a`는 종료 코드 0이었다. 등록 커밋의 노트북은 첫 셀 하나이고, 해당 셀은 끝 커밋과 계획의 등록 문구에 일치했다. 재실행 출력과 JSON에 후보·판정 A 12개, 판정 E 30칸, 묶음 비교 6쌍이 있었다. A·E 통과는 각각 0, E 판정 불가는 20칸, X0–X3은 모두 기각이다. 사건 수 10 이상인 10칸에는 사건 행 평균 차와 구간이 있으며 1–9인 칸에는 평균 차만 있다. 탐색 입력·기준일·목표일 최댓값은 각각 2019-12-31, 2019-12-23, 2019-12-31이고, 리허설 키를 뺀 JSON은 루프 기준 커밋과 같았다.
  - 기준 7–8. `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb`는 `OK`, 종료 코드 0이었다. 실제 개봉 셀 앞의 `synthetic_run`이 정상 통과했고, 임시 기록에서 정상·오류 줄을 각각 한 줄 만들었다. 기존 줄이 있을 때 개봉 대역 호출 횟수가 두 경우 모두 0이었다.
  - 기준 9·11. Run 4의 기록을 확인한 뒤 `PY -m jupyter nbconvert --to notebook --execute notebooks/16_tail_event_features.ipynb --output-dir /private/tmp/tail-nb-recheck.sAyzMU`를 실행했다. 종료 코드 0, 실행 셀 14개, 셀 오류 0개였다. 커널 종료 시 `psutil`의 `sysctl` 권한 오류가 출력됐다. 재실행 전후 SHA-1은 기록 `b2fa9299a38fe13fe9515ecaf144571601c51287`, 결과 JSON `34a2730e16f8d53da058b3c0f189bdaafa9ac8f4`로 같았다. `git diff --numstat main -- notebooks/period_openings.jsonl`은 `1\t0`이고 삭제 줄은 없었다. Run 2·3 줄은 `main`과 바이트 단위로 같았다. Run 4 리허설 줄이 하나이고 봉인 줄은 없었다.
  - 기준 10. 명세의 운영 경로와 이전 노트북 `git diff --stat main`은 빈 출력이었다. `git diff --numstat main -- coffee/features.py`는 `55\t0`이었다.
  - 기준 12. 개발 기록의 삭제 줄은 없었다. 42번 및 구조 문서의 판정 수, 사건 수, 가설, Brier 차와 리허설 결과를 JSON 및 개봉 기록과 대조했다. 리허설은 485행이며 두 묶음 모두 탈락했다. E1·E3·E4·E5·E6의 사건 수는 5·7·0·2·1, 묶음의 Brier 차는 −0.0367(95% 구간 −0.0839~0.0094)이었다. 두 문서 모두 세 번째 개봉과 2021년 7월 서리의 결과를 알고 피처를 정한 사실을 적었다. 43번의 발견자 표기를 계획·코드 리뷰 네 편과 대조했다.
- **동작**
  1. `synthetic_run`은 본 실행보다 먼저 합성 자료를 평가하고, 임시 경로에 개봉이 정상·오류로 기록되는 경우와 기존 줄이 있는 경우를 확인한다. `notebooks/16_tail_event_features.ipynb:835`
  2. 리허설 자료 셀은 원자료를 2021-12-31 이하로 자른 뒤 데이터셋을 만들고 극단치 피처를 붙인다. `notebooks/16_tail_event_features.ipynb:3277`
  3. `rehearsal_pair`가 탐색 `conclude`의 선택을 후보 이름·사유·모델 설정으로 바꾼다. `notebooks/16_tail_event_features.ipynb:495`
  4. `open_rehearsal`은 기존 줄을 먼저 검사한다. 줄이 없을 때만 첫 학습 구간의 클래스를 검사하고 기본 개봉 함수인 `open_period`를 호출한다. `notebooks/16_tail_event_features.ipynb:536`
  5. `open_period`는 잠금 안에서 중복을 막고 연도별 예측을 채점해 결과나 오류를 기록한다. 콜백은 탐색 `score`에 평가 기준일·목표일 범위를 붙인다. `coffee/validation.py:118`, `notebooks/16_tail_event_features.ipynb:545`
  6. 노트북은 기록으로부터 판정과 결론 문장을 만들고 탐색 결과에 리허설 항목을 더해 저장한다. `notebooks/16_tail_event_features.ipynb:553`, `notebooks/16_tail_event_features.ipynb:3396`
- **차단 지적** — 없음.
- **사소한 지적** — 이전 두 지적 모두 수정됐다. 구조 문서가 창 집계·COT·경과일의 결측 규칙을 각각 설명하고, 구조 문서와 개발 기록 모두 채점 콜백이 탐색 판정에 평가 날짜 범위를 더한다고 적었다.
- **영향 범위** — `PY /private/tmp/tail-review-recheck.j8jp5u`로 노트북의 실제 함수와 실행 셀을 임시 기록으로 검증했다. 기존 세 줄을 복사한 기록에서 호출하면 즉시 실패하는 대역을 둔 채 저장까지 도달했다(`recorded 3 None 485`). 조건을 `if True:`로 바꾸면 `unexpected open_period`로 실패했다. 새 임시 기록에서 fold가 없으면 정상 줄 1개와 평가 0행이 저장됐고, 채점 대역이 `ValueError`를 내면 오류 줄 1개와 “리허설 결과가 없다”가 저장됐다. 합성 확인의 변이 실험은 `except` 제거에서 `ValueError 합성 채점 오류`, 기존 줄 조건 반전에서 `AssertionError 기록에 이 Run의 리허설 줄이 없다`, 학습 클래스 `assert` 제거에서 `AssertionError`를 냈다. 실제 기록의 `candidate`, `model`, `config`, `reason`을 탐색 함수의 선택과 대조했다. `LogisticModel`·20거래일의 `BundlePairModel`이며 기본 45개, 추가 7개, `C=0.1`이 일치했다. 리허설 입력 관측일 최댓값은 2021-12-31, 평가 기준일은 2020-01-02~2021-12-02, 목표일은 2020-01-31~2021-12-31이었다.
- **이전 지적의 해결 여부** — 차단 1 해결. 이전 리뷰에서 `unguarded PASS`였던 동일한 조건 변이가 이제 `unguarded AssertionError`를 냈다. 정상 기록과 오류 기록 모두 기존 줄에서 대역 호출 횟수를 검사한다.
- **확인 못 한 것** — DB 테스트 17개는 건너뛰었다. 최초 실자료 개봉의 실행 순서는 커밋과 남은 기록으로 대조했으며 개봉을 반복하지 않았다. 재실행 뒤 `git status --porcelain`에는 리뷰 시작 후 생긴 미추적 `docs/orca-dev/runs/04-tail-event-features/evidence/run-wide.txt`가 표시됐다. 이 리뷰에서 생성한 파일이 아니며, HEAD와 추적 파일의 diff는 바뀌지 않았다.
- **reportPath** — `/private/tmp/claude-501/-Users-sj-orca-workspaces-Coffee-Price-Prediction-Run-4/1eeb359a-1ef4-48da-8a92-5d9112b9ea4f/scratchpad/2-code-review-2.md`
