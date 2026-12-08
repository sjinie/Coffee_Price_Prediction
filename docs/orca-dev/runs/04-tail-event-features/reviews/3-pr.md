# PR #23 리뷰 (별도 세션, 사용자 계정으로 게시, 2026-12-07T02:08:00Z, 검토 커밋 10e470e)

출처: https://github.com/sjinie/Coffee_Price_Prediction/pull/23#pullrequestreview-6214754025

## 검토 결과 · 수정 후 병합

검토한 커밋은 `10e470e9049f9b916d855c606828ca0f736805e0`입니다. CI의 Python·프런트엔드·Docker 작업은 모두 통과했습니다. 아래 두 경우에는 노트북이 연구 결과를 잘못 해석하거나 다른 후보에 귀속할 수 있어 병합을 보류합니다.

1. **리허설 재실행 시 기존 개봉 결과의 후보를 검증해 주세요.** `open_rehearsal`은 Run 이름과 구간이 같으면 기존 줄을 반환하고, `save_rehearsal`은 현재 탐색에서 고른 후보 이름으로 그 결과를 저장합니다. 실제 기록의 임시 사본에 합성 5거래일 후보를 넘기자 기존 20거래일 후보의 평가 485행이 5거래일 결과로 저장됐습니다. 기존 줄의 후보·모델·설정을 현재 선택과 비교해 불일치 시 저장 전에 멈추고, 기존 개봉 기록은 보존해 주세요. 불일치 경로를 합성 테스트에 추가하면 재개봉과 잘못된 저장을 함께 검증할 수 있습니다. [기록 재사용](https://github.com/sjinie/Coffee_Price_Prediction/blob/10e470e9049f9b916d855c606828ca0f736805e0/notebooks/16_tail_event_features.ipynb#L535-L550) · [결과 저장](https://github.com/sjinie/Coffee_Price_Prediction/blob/10e470e9049f9b916d855c606828ca0f736805e0/notebooks/16_tail_event_features.ipynb#L570-L580)
2. **희소 사건에서 퇴화한 95% 구간이 X2의 근거가 되지 않게 해 주세요.** 60거래일 주기에 서로 61거래일 떨어진 사건 10개가 각각 하루씩 켜지면, 사건 수 기준을 통과하지만 압축된 표에는 10행만 있습니다. `block=60`인 원형 bootstrap은 매번 같은 10행의 순서만 바꿉니다. 손실 차가 섞인 합성 입력에서 점추정과 구간 양끝이 모두 −0.025였고, 현재 X2는 이 칸을 개선으로 셉니다. 켜진 평가 행이 블록 길이 이하일 때는 평균만 저장하고 구간과 X2 판정 근거를 비워 주세요. 사전 등록 규칙에 추가되는 예외도 기록해 주세요. 체크인된 결과에서 사건 수가 10 이상인 칸은 모두 켜진 행이 블록 길이보다 많았습니다. [사건 행 채점](https://github.com/sjinie/Coffee_Price_Prediction/blob/10e470e9049f9b916d855c606828ca0f736805e0/notebooks/16_tail_event_features.ipynb#L269-L280) · [원형 bootstrap](https://github.com/sjinie/Coffee_Price_Prediction/blob/10e470e9049f9b916d855c606828ca0f736805e0/coffee/evaluate.py#L201-L211)

로컬 `pytest`는 241개 통과, DB 테스트 17개 건너뜀이며, 노트북 구조 검사와 빈 fold·한 클래스·채점 오류 합성 확인은 통과했습니다. Parquet을 2019-12-31 이하로 읽어 탐색을 재실행했고 결과 JSON의 탐색 값 전체가 일치했습니다. 학습·평가 기준일과 목표일의 최댓값은 각각 2019-12-23과 2019-12-31입니다. 두 피처 묶음은 동일한 적격 행을 사용했고 극단치 피처는 그날까지 공개된 입력으로 계산했습니다. 리허설은 기존 기록과 임시 기록으로 확인했고 봉인 구간은 열지 않았습니다. 검토 시점에 미해결 리뷰 스레드는 없었습니다.

