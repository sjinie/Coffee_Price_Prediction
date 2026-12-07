PASS

- **모드와 대상** — Hard code 재확인. Run 4 루프 3 Task 3-1, 끝 커밋 `f63c7cc`, 이전 끝 커밋 `66fe447`. 현재 HEAD `00b4c1d`는 대상 커밋에 리뷰 지시서만 추가한 상태이며 리뷰 전후 동일했다. 작업 트리는 리뷰 전후 깨끗했다. 계획과 원래 지시서의 Task 3-1 원문은 일치했다.
- **실행한 명령과 결과**
  - 지정 venv의 `PY -m pytest -p no:cacheprovider`는 258개 수집, **241 passed, 17 skipped**. `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb`는 `OK`, 종료 코드 0이었다.
  - Run 4 개봉 기록이 정확히 한 줄인 것을 확인한 뒤, 저장 셀이 JSON과 그림을 쓰므로 `f63c7cc`의 저장소 밖 사본에서 `PY -m jupyter nbconvert --to notebook --execute notebooks/16_tail_event_features.ipynb --output-dir /private/tmp/tail-recheck.sTfPc2/output`을 실행했다. 종료 코드 0, 실행 셀 14개, 셀 오류 0개였다.
  - 재실행 전후 사본과 원본의 SHA-1은 개봉 기록 `b2fa9299a38fe13fe9515ecaf144571601c51287`, 결과 JSON `34a2730e16f8d53da058b3c0f189bdaafa9ac8f4`로 `6e79d34`와 같았다. `git diff --numstat main -- notebooks/period_openings.jsonl`은 추가 1줄, 삭제 0줄이었다. Run 2·3 기록은 `main`과 바이트 단위로 같았고 봉인 기록은 0줄이었다.
  - 완료 기준 5의 후보·판정 A 각 12개, 판정 E 30칸, 묶음 비교 6쌍을 JSON에서 확인했다. 탐색 표, 연도별 표, X0–X3 수치와 후보 선택, 탐색·리허설 저장 출력은 `6e79d34`와 같았다. 추가 출력은 사건 수 10 이상인 10칸 중 주기 이하 0칸, 최솟값 206행(주기 60, LogisticModel · E1)으로 실제 표에서 계산됐다. 첫 셀은 계획의 등록 본문과 글자 그대로 일치했고 별도 markdown은 탐색·리허설 결과를 본 뒤 예외를 추가했다고 기록한다.
  - 완료 기준 10의 운영 경로·이전 실험 diff는 비어 있었고 `git diff --numstat main -- coffee/features.py`는 추가 55줄, 삭제 0줄이었다. `git diff --stat 6e79d34..f63c7cc`에서 `coffee/`·`tests/`·구조 문서는 그대로였고 개발 기록은 리뷰 이력과 검증 내역이 갱신됐다.
  - `PY /private/tmp/tail-recheck-probe.py mutations`로 합성 확인까지의 셀 소스만 변이해 실행했다. 원본은 통과했다. 비교 assert 삭제·config 제외·`> h` 삭제·`>= h` 변경·X2의 `notna` 삭제·`if True`·`is not None`·학습 assert 삭제는 모두 `AssertionError`였다. `except` 삭제는 `ValueError: 합성 채점 오류`, 빈 표 가드 삭제는 `ValueError: attempt to get argmin of an empty sequence`였다.
- **동작**
  1. `synthetic_run`은 실제 자료 계산에 앞서 채점·저장 대역과 임시 개봉 기록을 검사한다. `notebooks/16_tail_event_features.ipynb:899`
  2. 탐색 셀은 `explore`로 후보·사건·묶음 비교·연도별 표를 만든다. `score`는 사건 수가 10 이상이고 켜진 평가 행 수가 주기보다 클 때 사건 행 구간을 계산한다. `notebooks/16_tail_event_features.ipynb:1380`, `notebooks/16_tail_event_features.ipynb:251`
  3. 가설 셀은 `hypotheses`의 X2에서 구간이 있는 칸만 세고, `exception_line`으로 예외 적용 건수 또는 해당 칸이 없다는 문장을 출력한다. `notebooks/16_tail_event_features.ipynb:343`, `notebooks/16_tail_event_features.ipynb:367`, `notebooks/16_tail_event_features.ipynb:3256`
  4. `save_explore`는 관측일과 사용한 날짜를 확인한 뒤 JSON을 저장한다. `notebooks/16_tail_event_features.ipynb:410`, `notebooks/16_tail_event_features.ipynb:3329`
  5. `open_rehearsal`은 기존 기록이 있으면 개봉 호출을 건너뛰고 후보·모델·설정을 대조한다. `notebooks/16_tail_event_features.ipynb:555`
  6. 대조에 성공한 기록으로 리허설 결론을 계산하고 탐색 JSON에 리허설 항목을 더한다. `notebooks/16_tail_event_features.ipynb:576`, `notebooks/16_tail_event_features.ipynb:3489`
- **차단 지적** — 없음. 2단계 결정 기록에서도 추가 차단 근거가 없었다.
- **사소한 지적** — 이전 두 건 모두 해결됐다. `>= h` 변이에서 정확히 60행인 사례가 실패했다. 리허설 함수와 개봉 절의 markdown 모두 `opener`와 불일치 시 `AssertionError`를 설명한다.
- **영향 범위**
  - `PY /private/tmp/tail-recheck-probe.py repro`에서 실제 기록의 임시 사본과 개봉·판정·리허설 저장 셀을 실행했다. 5거래일 합성 후보, 이름만 다른 후보, 설정만 다른 후보, 모델만 다른 기록은 모두 `AssertionError`, 개봉 0회, 저장 0회, 기록 바이트 동일이었다. 탐색 결과에서 재구성한 20거래일 쌍은 기록과 일치했다. 일치 경로는 개봉 0회, 저장 1회, 평가 485행이었다.
  - 같은 명령에서 61거래일 간격으로 하루씩 켜진 사건 10개의 평균 차는 −0.025였고 구간은 비었다. 켜진 행 60개는 구간 없음, 61개는 구간 `[-0.02721, -0.01836]`이었다. X2는 구간이 없는 표에서 분모·분자 0·0에 판정 불가, 혼합 표에서는 1·1이었다. 판정 E와 X3은 수정 전과 같았다.
  - `PY /private/tmp/tail-recheck-cells.py cells`에서 fold가 없는 입력은 3절 표·빈 연도별 표·가설·그림·탐색 저장·임시 기록을 통한 리허설 저장까지 통과했다(저장 대역 2회). 평가 행은 있고 사건은 0개인 입력도 탐색의 표·가설·그림과 저장까지 통과했다(연도별 96행, 저장 대역 1회).
- **이전 지적의 해결 여부** — 차단 1 **해결**. `PY /private/tmp/tail-recheck-probe.py repro`에서 `fold_free_data → explore → 실제 4절 셀 → save_explore`를 같은 방식으로 실행했다. `66fe447`은 `ValueError: attempt to get argmin of an empty sequence`로 저장 0회, `f63c7cc`는 기대대로 `PASS 12 30 writes 1`이었다.
- **확인 못 한 것** — DB 테스트 17개는 건너뛰었다. 실제 리허설 최초 개봉은 기존 기록으로 대조했다. 노트북 커널 종료 중 `psutil`의 `sysctl` 권한 오류가 출력됐고 프로세스 조회도 샌드박스에서 거부됐다. 노트북 출력 파일과 셀 실행 결과는 확인했다.
- **reportPath** — `/private/tmp/claude-501/-Users-sj-orca-workspaces-Coffee-Price-Prediction-Run-4/1eeb359a-1ef4-48da-8a92-5d9112b9ea4f/scratchpad/3-code-review-2.md`
