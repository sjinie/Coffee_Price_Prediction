from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from types import SimpleNamespace

import numpy as np
import pandas as pd
from coffee import sources

def opening():
    from coffee import validation
    gate = Barrier(2)
    dates = pd.to_datetime(["2019-01-03", "2022-01-03", "2022-01-04"])
    data = pd.DataFrame({"x": [1, 2, 3], "y": [-1, 1, -1], "target_date": dates}, index=dates)
    class Model:
        def fit(self, data, rows, y):
            pass
        def predict(self, data, rows):
            return np.full(len(rows), 0.5)
    def score(table):
        gate.wait(timeout=5)
        return {"records": len(table)}
    with TemporaryDirectory() as directory, ThreadPoolExecutor(2) as pool:
        path = Path(directory) / "openings.jsonl"
        def open_once(run):
            try:
                return validation.open_period("sealed", run, "candidate", "review", data, ["x"], "y",
                                              "target_date", Model, {}, score, path)
            except Exception as exc:
                return type(exc).__name__
        print("opening:", list(pool.map(open_once, ["run-a", "run-b"])), "entries:", len(path.read_text().splitlines()))

def broken_store():
    with TemporaryDirectory() as directory:
        d = Path(directory)
        (d / "broken.parquet").write_bytes(b"broken")
        def fetch(start, end):
            return pd.DataFrame({"date": [pd.Timestamp("2019-01-02")], "value": [1.]})
        jobs = [(name, fetch, ["value"], date(2019, 1, 1)) for name in ("broken", "next")]
        original = sources.source_jobs
        sources.source_jobs = lambda: iter(jobs)
        try:
            values = [(x["source"], x["status"], x.get("last_date")) for x in
                      sources.update_all(date(2019, 1, 3), directory=d)]
        except Exception as exc:
            values = type(exc).__name__
        finally:
            sources.source_jobs = original
        print("broken store:", values, "next saved:", (d / "next.parquet").exists())

def malformed_cot():
    start, end = date(2019, 3, 1), date(2019, 3, 31)
    columns = list(sources.COT_COLUMNS.values())[1:]
    header = ",".join(sources.COT_COLUMNS)
    original = sources._get
    def fixture(text):
        return lambda *args, **kwargs: SimpleNamespace(text=text)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "candidate_cot.parquet"
        sources._get = fixture(header + "\n2019-03-19,69517,124651,167587,126780,331973\n")
        sources.update_parquet(path, sources.fetch_cot, start, end, columns)
        before = path.read_bytes()
        sources._get = fixture(header + "\n2019-03-19,,124651,167587,126780,331973\n")
        out = sources.update_all(end, directory=path.parent,
                                 jobs=[("candidate_cot", sources.fetch_cot, columns, start)])
        print("malformed COT:", out, "file unchanged:", path.read_bytes() == before,
              "noncomm_long:", pd.read_parquet(path)["noncomm_long"].iloc[0])
    sources._get = original

def future_price():
    with TemporaryDirectory() as directory:
        sources.SOURCES_DIR = Path(directory)
        def fetch(symbol, start, end):
            print("requested end:", end)
            return pd.DataFrame({"date": pd.to_datetime(["2019-12-02"]), "close": [100.]})
        sources.source_jobs = lambda: iter([("prices", lambda s, e: fetch("KC=F", s, e), ["close"], date(2019, 11, 1))])
        sources.candidate_jobs = lambda: iter([])
        pd.DataFrame({"date": pd.to_datetime(["2019-12-03"]), "close": [101.]}).to_parquet(
            sources.SOURCES_DIR / "prices.parquet")
        print("CLI exit:", sources.main(datetime(2019, 12, 3, 22, tzinfo=timezone.utc)))

def f1_only():
    from coffee import validation
    up = np.tile([0, 1], 100)
    out = validation.binary_verdict(up, np.where(up, .49, .01), np.full(len(up), .5), 5)
    print("F1-only failure:", {k: out[k] for k in ["pass_auc", "pass_f1", "pass_brier", "passed"]})

cases = {"opening": opening, "broken": broken_store, "cot": malformed_cot, "price": future_price, "f1": f1_only}
if __name__ == "__main__":
    import sys
    for name in sys.argv[1:]:
        cases[name]()
