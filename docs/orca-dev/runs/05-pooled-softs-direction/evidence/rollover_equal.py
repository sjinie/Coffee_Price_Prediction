"""영향 범위의 증명: 기본 인자의 roll_adjusted를 부르게 된 adjusted_prices가 Run 전(3c8baea)과 같은 값을 내는가.
가격 보정 함수 둘의 출력이 같은지만 본다(타깃·예측·판정은 계산하지 않는다). 실행: PYTHONPATH=. PY <이 파일>"""
import subprocess, sys, types
import pandas as pd
from coffee import rollover
from coffee.features import trading_sessions

old = types.ModuleType("old_rollover")
old.__package__ = "coffee"
exec(subprocess.check_output(["git", "show", "3c8baea:coffee/rollover.py"]).decode(), old.__dict__)

prices = pd.read_parquet("data/sources/prices.parquet").dropna(subset=["close"]).set_index("date")["close"]
sessions = trading_sessions(prices.index.min(), prices.index.max())
close = prices.reindex(sessions)
pd.testing.assert_frame_equal(old.adjusted_prices(close), rollover.adjusted_prices(close), check_exact=True)
print(f"같음: {len(close)}행 ({close.index[0].date()} – {close.index[-1].date()}), 열 {list(rollover.adjusted_prices(close).columns)}")
