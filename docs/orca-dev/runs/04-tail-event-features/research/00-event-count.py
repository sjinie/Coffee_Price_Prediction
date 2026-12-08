"""탐색 구간의 극단치 사건 수 (타깃 열은 읽지 않는다). 규칙: research/00-event-count-rule.md"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, ".")
from coffee.dataset import build
from coffee.targets import realized_sigma

sources = {p.stem: pd.read_parquet(p) for p in Path("data/sources").glob("*.parquet")}
cut = pd.Timestamp("2019-12-31")
for k, f in sources.items():  # 2019-12-31 뒤의 원자료는 읽지 않는다
    for c in ("date", "release_date"):
        if c in f: f = f[f[c] <= cut]
    sources[k] = f
data = build(sources)
data = data[[c for c in data.columns if not c.startswith(("y_", "z_", "m_1", "target_date"))]]
print("입력 관측일 최댓값:", data.index.max().date())

sigma = realized_sigma(data["ret"]).shift(1)
big = (data["ret"].abs() > 2 * sigma)
n_big = big.astype(float).rolling(20, min_periods=20).sum()
L = data["log_price"]
dd = L - L.rolling(250, min_periods=250).max()
cot = data["cot_net_oi"]
def pct(window):  # 오늘 값보다 작은 직전 값의 비율 (오늘 제외)
    cur, past = window[-1], window[:-1]
    past = past[~np.isnan(past)]
    return np.nan if np.isnan(cur) or len(past) < 504 else np.mean(past < cur)
cot_pct = cot.rolling(757, min_periods=1).apply(pct, raw=True)
frost = data["br_tmin7_z_frost"]
cold = (frost <= -2).astype(float).where(frost.notna()).rolling(21, min_periods=21).max()

events = {
    "E1 큰 움직임의 몰림": (n_big >= 3, n_big),
    "E2 고점 대비 낙폭 -20%": (dd <= np.log(0.8), dd),
    "E3 투기 순매수 극단": (cot_pct >= 0.95, cot_pct),
    "E4 투기 순매도 극단": (cot_pct <= 0.05, cot_pct),
    "E5 브라질 서리철 한파": (cold > 0, cold),
    "E6 브라질 가뭄": (data["br_drought_days90"] > 0, data["br_drought_days90"]),
}
span = (data.index >= "2012-01-01") & (data.index <= "2019-12-31")
print("탐색 구간 거래일:", int(span.sum()))

def episodes(on, gap):
    pos = np.flatnonzero(on)
    if len(pos) == 0: return []
    out, start, prev = [], pos[0], pos[0]
    for p in pos[1:]:
        if p - prev - 1 >= gap:
            out.append((start, prev)); start = p
        prev = p
    return out + [(start, prev)]

for name, (flag, value) in events.items():
    on = flag[span].to_numpy(bool); idx = data.index[span]
    by_year = pd.Series(on, index=idx).groupby(idx.year).sum()
    eps = {h: episodes(on, h) for h in (5, 20, 60)}
    print(f"\n{name}: 켜진 날 {on.sum()} ({on.mean():.1%}), 결측 {int(value[span].isna().sum())}, "
          f"사건 수 h=5:{len(eps[5])} h=20:{len(eps[20])} h=60:{len(eps[60])}, 켜진 연도 {(by_year>0).sum()}/8")
    print("  연도별 켜진 날:", dict(by_year))
    print("  사건(h=60):", ", ".join(f"{idx[a].date()}~{idx[b].date()}" for a, b in eps[60]))

print("\n--- 아래는 위의 수를 본 뒤에 더한 것(타깃은 여전히 읽지 않았다): E2를 뺀 다섯 사건 중 하나라도 켜진 날 ---")
any_on = np.zeros(int(span.sum()), bool)
for name, (flag, _) in events.items():
    if not name.startswith("E2"): any_on |= flag[span].to_numpy(bool)
idx = data.index[span]
by_year = pd.Series(any_on, index=idx).groupby(idx.year).sum()
print(f"E_any(E1,E3,E4,E5,E6): 켜진 날 {any_on.sum()} ({any_on.mean():.1%}), 사건 수 "
      + " ".join(f"h={h}:{len(episodes(any_on, h))}" for h in (5, 20, 60)) + f", 켜진 연도 {(by_year>0).sum()}/8")
print("  연도별 켜진 날:", {int(k): int(v) for k, v in by_year.items()})
