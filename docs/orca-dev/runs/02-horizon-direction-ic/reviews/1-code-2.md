PASS

**모드와 대상** — Hard code 재확인, Run 2 루프 1. 이전 끝 커밋 `dce146b`, 이번 끝 커밋 `fe656ae`. 이전 차단 두 건이 해결됐고 수정으로 생긴 차단 문제는 없다.

**실행한 명령과 결과**

- `fe656ae`를 저장소 밖에 펼치고 Python 소켓 요청을 차단한 상태에서 `pytest -p no:cacheprovider -k 'not (rehearsal_drops or period_folds_follow or open_period or sealed_period or rehearsal_opens or failed_model_is_logged or failed_score_is_logged or interrupted_or_unwritable_opening)'`를 실행했다. 197개 수집, 160개 통과, 17개 건너뜀, 20개 제외. 수집 기준인 179개를 넘겼다.
- `PY -B -m pytest -q -p no:cacheprovider tests/test_validation.py -k information_coefficient` — 원본은 15개 통과, 36개 제외. 두 임시 사본에서 이전 리뷰의 변이를 각각 적용하자 해당 새 테스트만 실패했다. 두 변이 모두 종료 코드 1, 1개 실패, 14개 통과, 36개 제외였다.
- `git diff --stat main -- frontend model_artifacts configs coffee/pipeline.py coffee/api.py coffee/db.py coffee/models.py coffee/features.py coffee/evaluate.py coffee/portfolio.py coffee/sources.py coffee/news.py coffee/jev.py`와 `git diff --stat main -- 'notebooks/0*.ipynb' 'notebooks/1[0-2]*.ipynb'`는 둘 다 출력이 없었다. 명세 9의 운영 경로 import `grep`도 일치 항목 없이 종료 코드 1이었다. `git grep -n binary_verdict fe656ae -- notebooks/14_direction_by_horizon.ipynb`는 798행의 실제 호출을 찾았다.
- `git diff dce146b..fe656ae -- . ':(exclude)docs/orca-dev/runs/02-horizon-direction-ic/decisions/'`에서 테스트 변경은 `tests/test_validation.py`의 25줄 추가뿐이었다. `coffee/`, 노트북, 연구용 JSON과 그림의 diff는 비어 있었다. 원본 워크트리는 리뷰 전후 HEAD `21f72d5`였고 `git status --porcelain` 출력은 비어 있었다.

**동작**

1. 노트북 13과 14는 원자료를 2019-12-31 이하로 자르고 `build(sources, horizons=H)`를 부른다. `notebooks/13_ic_by_horizon.ipynb:80`, `notebooks/14_direction_by_horizon.ipynb:96`.
2. `build`는 거래일 축에서 주기별 타깃과 목표일을 만드는 `base_targets`에 `horizons`를 전달한다. `coffee/dataset.py:17`, `coffee/dataset.py:40`, `coffee/targets.py:38`.
3. 노트북 13은 탐색 범위의 행에서 피처별 IC를 계산한다. `information_coefficient`는 결측을 빼고 유효한 블록 재표본에서 구간을 구한다. 노트북은 연도별 부호 일치와 I1·I2 판정을 계산하고 JSON에 쓴다. `notebooks/13_ic_by_horizon.ipynb:5025`, `coffee/validation.py:241`, `notebooks/13_ic_by_horizon.ipynb:7136`.
4. 방향 예측은 해마다 목표일이 평가 연도 전에 끝난 행으로 학습하고, 평가 표의 실제 상승 여부·예측 확률·학습 상승 비율을 `binary_verdict(block=h)`에 넘긴다. D2의 비교용 기본 모델에는 확장 묶음의 fold를 쓴다. `coffee/validation.py:36`, `coffee/validation.py:63`, `notebooks/14_direction_by_horizon.ipynb:798`, `notebooks/14_direction_by_horizon.ipynb:803`.
5. 노트북 14는 통과 후보 수와 통과한 모델·주기 수를 따로 세고 D1에 후자를 쓴다. AUC 5% 분위와 등록한 동률 규칙으로 리허설 후보를 골라 JSON에 쓴다. `notebooks/14_direction_by_horizon.ipynb:1117`, `notebooks/14_direction_by_horizon.ipynb:1236`.

**차단 지적** — 없음.

**사소한 지적** — 없음.

**이전 지적의 해결 여부**

1. **해결.** 임시 사본의 `coffee/validation.py:266`에서 `n < 2 * block`을 `n < block`으로 바꾸니 새 경계 테스트가 39행의 `low=-0.10456024242901583`을 보고 실패했다. 기대값은 NaN이다. 원본 직접 호출에서는 `block=20`일 때 39행에는 구간이 없고 40행에는 유한한 구간이 나왔다. 다른 임시 사본에서 `if not boot:` 분기를 빼니 새 테스트가 `IndexError: index -1 is out of bounds for axis 0 with size 0`으로 실패했다. 원본은 유효 재표본 0개에서 `ic=1.0, low=NaN, high=NaN, valid=0.0, significant=False`를 반환했다.
2. **해결. 명세 완료 기준 3 충족.** `spec.md:49`의 대조 대상은 첫 셀에 적힌 “가설, 후보, 판정 규칙”이다. 두 Worker 지시서 149행은 제목 한 줄을 허용했고, `bcf6b33`의 `plan.md:73`은 제목과 빈 줄을 허용하는 문장을 추가했다. `git show`의 노트북 첫 셀과 계획 블록을 파싱한 결과 두 노트북 모두 셀 전체 비교는 `first_exact=False`였고, 제목과 빈 줄을 제외한 본문은 수정 전후 계획 모두와 일치했다(`body_exact_before=True`, `body_exact_after=True`). 등록 커밋 `81302b1`, `d2f4201`은 각각 마크다운 셀 하나가 든 노트북 한 파일만 추가했다. `git merge-base --is-ancestor`로 각각 결과 커밋 `dce146b`, `c9da4c5`보다 앞선 것을 확인했고, 끝 커밋까지 첫 셀 전체가 같았다. 계산 전에 기록된 가설·후보·판정 규칙과 그 커밋 순서가 그대로다.

**영향 범위**

- Task 1-5의 diff에는 기존 테스트 삭제와 공개 인터페이스 변경이 없었다. 합성 입력을 쓴 직접 호출과 두 변이 실행에서 변경된 테스트가 원래 구현을 통과시키고 깨진 동작을 각각 잡는 것을 확인했다. `tests/test_dataset.py`의 18개 테스트도 통과했다.
- 이전 리뷰가 실행한 두 노트북과 저장 결과는 이번 수정 범위에서 바이트가 같았다. 완료 기준 4, 5의 탐색 부분, 6의 실행 근거는 이전 리뷰의 노트북 재실행 결과를 사용했다.

**확인 못 한 것**

- 제한 없는 `PY -m pytest`는 실행하지 않았다. 자료 개봉 금지에 따라 `open_period`를 호출하는 합성 테스트 20개를 제외했고, DB 접속 설정 없이 실행해 DB 테스트 17개를 건너뛰었다. 외부 요청과 자료 개봉은 없었으며 `notebooks/period_openings.jsonl`도 생성되지 않았다.
- 재확인 지시서에 따라 노트북은 다시 실행하지 않았다.