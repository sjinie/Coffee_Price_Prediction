"""tail_features를 실제 자료에 붙여, 탐색 구간(2012–2019)에서 사건이 켜진 날 수를 센다. 타깃 열은 읽지 않는다.

쓰는 법(저장소 루트에서): PY docs/orca-dev/runs/04-tail-event-features/evidence/tail_counts.py
Task 1-1의 수락 기준: 첫 세 줄이 225, 139, 433이다(Coordinator가 구현 전에 따로 센 수).
"""
import sys

import pandas as pd

sys.path.insert(0, ".")
from coffee.dataset import build
from coffee.features import tail_features
from coffee.sources import candidate_jobs, load_sources, source_jobs

END = pd.Timestamp("2019-12-31")
sources = {name: frame[frame["date"] <= END].reset_index(drop=True)
           for name, frame in load_sources(jobs=list(source_jobs()) + list(candidate_jobs())).items()}
frame = build(sources)
frame = frame[[c for c in frame.columns if not c.startswith(("y_", "z_", "m_1", "target_date"))]]
tail = tail_features(frame).loc["2012-01-01":"2019-12-31"]
print("big_move_n20 >= 3:", int((tail["big_move_n20"] >= 3).sum()))
print("cot_net_pct_3y >= 0.95:", int((tail["cot_net_pct_3y"] >= 0.95).sum()))
print("cot_net_pct_3y <= 0.05:", int((tail["cot_net_pct_3y"] <= 0.05).sum()))
print("br_cold_since <= 20:", int((tail["br_cold_since"] <= 20).sum()))
print("br_drought_since <= 62:", int((tail["br_drought_since"] <= 62).sum()))
print("결측인 날 수:", tail.isna().sum().to_dict())
