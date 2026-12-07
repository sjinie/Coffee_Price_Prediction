FAIL

- **모드와 대상** — Hard code, Run 4 루프 3 Task 3-1, `f8e382b..66fe447`. 계획의 Task 원문과 지시서에 옮긴 원문은 일치했다. 작업 트리 HEAD `dcb4cbc`는 끝 커밋에 리뷰 지시서만 더한 상태였으며 리뷰 전후 동일했다. `git status --porcelain`은 비어 있었다.
- **실행한 명령과 결과**
  - 지정 venv의 `PY -m pytest -o cache_dir=/private/tmp/orca-79e1-pytest-cache`에서 258개를 수집했고 **241 passed, 17 skipped**였다. `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb`는 `OK`, 종료 코드 0이었다.
  - `grep -c 04-tail-event-features notebooks/period_openings.jsonl`에서 `1`을 확인했다. 저장 셀이 JSON과 그림을 쓰므로 `66fe447`의 저장소 밖 사본에서 `PY -m jupyter nbconvert --to notebook --execute notebooks/16_tail_event_features.ipynb --output-dir /private/tmp/tail-review-3.qMNpiT/output`을 실행했다. 종료 코드 0, 실행 셀 14개, 셀 오류 0개였다. 커널 종료 중 `psutil`의 `sysctl` 권한 오류가 출력됐다.
  - 사본 재실행 전후와 원본의 `shasum`은 개봉 기록 `b2fa9299a38fe13fe9515ecaf144571601c51287`, 결과 JSON `34a2730e16f8d53da058b3c0f189bdaafa9ac8f4`로 `6e79d34`와 일치했다. 기록 diff는 `1\t0`이며, Run 4 리허설 한 줄을 빼면 Run 2·3 줄이 `main`과 바이트 단위로 같았다. 봉인 줄은 0개였다. 완료 기준 10의 운영·이전 실험 diff는 비어 있었고 `coffee/features.py`의 numstat은 `55\t0`이었다.
  - 탐색 표, 연도별 표, 저장·리허설 출력은 `6e79d34`, `66fe447`, 재실행의 텍스트가 일치했다. X0–X3의 기존 수치도 모두 일치했다. JSON은 후보와 판정 A 각 12개, 판정 E 30칸, 묶음 비교 6쌍이었다. 예외 출력은 실제 표에서 사건 수 10 이상 10칸 중 주기 이하 0칸, 최소 206행(주기 60)을 계산했다. 첫 셀은 앞 커밋과 계획의 등록 본문에 글자 그대로 일치했고, 별도 markdown은 탐색·리허설 결과를 본 뒤 예외를 더했다고 기록한다.
  - `PY /private/tmp/tail-review-79e1-probe.py mutations`에서 원본은 PASS였다. 비교 assert 삭제와 config 비교 삭제는 `AssertionError`(불일치 검사), `> h` 조건 삭제는 `AssertionError`(퇴화 구간 −0.165), X2 `notna` 삭제는 `AssertionError`(분모 1, 개선 0, 기각)였다. 앞 루프의 `if True`는 `AssertionError`(개봉 호출 검사), `is not None`은 `AssertionError: 기록에 이 Run의 리허설 줄이 없다`, try/except 삭제는 `ValueError: 합성 채점 오류`, 학습 assert 삭제는 `AssertionError`(중단 검사)였다. `> h`를 `>= h`로 바꾼 변이는 PASS였다.
- **동작**
  1. 실제 자료보다 먼저 `synthetic_run`이 채점, 저장 대역, 임시 기록을 검증한다. `notebooks/16_tail_event_features.ipynb:869`
  2. `score`는 켜진 평가 행의 거래일 위치로 사건을 세고, 사건 수가 10 이상이며 켜진 행 수가 `h`보다 클 때만 사건 행 구간을 계산한다. 같은 채점에서 판정 E는 `call_verdict`가 낸다. `notebooks/16_tail_event_features.ipynb:272`
  3. `hypotheses`는 X2에 구간이 있는 칸만 쓰고 X3에는 사건 수 기준을 만족한 칸을 쓴다. 이어 가설 셀이 결과와 예외 적용 건수를 출력한다. `notebooks/16_tail_event_features.ipynb:343`, `notebooks/16_tail_event_features.ipynb:3225`
  4. 탐색 결과는 `save_explore`가 날짜를 검사한 뒤 저장한다. `notebooks/16_tail_event_features.ipynb:3302`
  5. `rehearsal_pair`가 고른 쌍으로 `open_rehearsal`을 부르면 기존 Run 줄이 있을 때 개봉 호출을 건너뛰고, 후보·모델·JSON 형태의 설정을 대조한다. `notebooks/16_tail_event_features.ipynb:499`, `notebooks/16_tail_event_features.ipynb:543`
  6. 대조를 통과한 줄은 `rehearsal_result`를 거쳐 탐색 JSON에 리허설 항목으로 들어간다. `notebooks/16_tail_event_features.ipynb:565`, `notebooks/16_tail_event_features.ipynb:3462`
- **차단 지적**
  1. **Worker 3-1** — 사건 수 10 이상인 칸이 없으면 가설 셀이 탐색 저장 전에 중단된다. `hyp` 셀이 빈 표의 `idxmin()`을 호출한다. `PY /private/tmp/tail-review-79e1-probe.py repro`에서 노트북의 `fold_free_data → explore → 실제 hyp 셀 → save_explore`를 저장 대역으로 실행했다. 기대 출력은 수정 전과 같은 `fold-free actual hyp old PASS 12 30 writes 1`이며, 변경 뒤에는 `fold-free actual hyp new ValueError attempt to get argmin of an empty sequence writes 0`이었다. 완료 기준 5의 가설·후보 결과 저장과 기준 8(e)의 “fold가 없는 자료 … 탐색 함수부터 가설, 후보 고르기, 결과 저장 함수 … 까지”라는 경로에 어긋난다. **원인은 Worker 판단.** 결정 기록은 “4절 코드 셀이 계산해 출력한다(켜진 평가 행 수가 주기 이하인 칸 수와 최솟값)”라고 적었다. 실제 합성 확인은 가설 함수와 저장 함수를 부르는 경로여서 새 출력 셀의 빈 표 처리를 검증하지 않았다. `notebooks/16_tail_event_features.ipynb:3225`
- **사소한 지적**
  1. **Worker 3-1** — `>= h` 변이에서 `synthetic_run`이 PASS였다. `mutations` 실행의 기대값은 경계 위반을 잡는 `AssertionError`였다. 수락 기준의 “켜진 평가 행의 수가 `h` 이하” 중 정확히 `h`인 사례를 합성 확인이 놓친다. 현재 구현은 독립 재현에서 이 경계를 통과했다. `notebooks/16_tail_event_features.ipynb:842`
  2. **Worker 3-1** — 개봉 markdown은 “이 Run의 리허설 줄이 있으면 다시 열지 않고 그 줄을 쓴다”라고 설명한다. 수락 기준은 “`candidate`, `model`, `config` 가운데 하나라도 지금의 쌍과 다르면 `open_rehearsal`이 `AssertionError`로 멈춘다”이다. 오류 줄에도 적용되는 중단 조건을 설명에 반영해야 한다. `notebooks/16_tail_event_features.ipynb:3362`
- **영향 범위** — `PY /private/tmp/tail-review-79e1-probe.py repro`에서 실제 개봉 기록의 임시 사본과 실제 개봉·결과·저장 셀을 사용했다. 5거래일 합성 쌍은 예전 코드에서 485행을 저장했으나, 변경 후에는 이름만·설정만·모델만 바꾼 경우와 함께 `AssertionError`, 개봉 0회, 저장 0회, 기록 바이트 동일이었다. 일치하는 20거래일 쌍은 개봉 0회, 저장 1회, 평가 485행, 기록 바이트 동일이었다. 탐색 결과에서 재구성한 실제 쌍의 이름과 JSON 설정도 기록과 일치했다. 주기 60에 61거래일 간격의 사건 10개를 넣으면 기존의 −0.025 단일점 구간이 사라지고 평균 −0.025가 남았다. 켜진 행 60개는 구간 없음, 61개는 구간 `[-0.02721, -0.01836]`이었다. X2는 구간이 없을 때 분모·분자 0·0에 판정 불가, 혼합 표에서는 1·1이었다. 판정 E와 X3은 수정 전과 일치했다.
- **확인 못 한 것** — DB 테스트 17개는 건너뛰었다. 최초 실제 개봉은 기록으로 대조했다. 루프 2 검토 이후 개발 기록 43번과 Run 문서가 바뀌었으며, 구조 문서와 `coffee/`·`tests/`에는 변경이 없었다. 개발 기록 diff는 리뷰 이력과 검증 내역 갱신이었다.
- **reportPath** — `/private/tmp/claude-501/-Users-sj-orca-workspaces-Coffee_Price_Prediction-Run-4/1eeb359a-1ef4-48da-8a92-5d9112b9ea4f/scratchpad/3-code-review.md`
