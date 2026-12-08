from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from time import sleep
from types import SimpleNamespace
from unittest.mock import patch
import sys

import numpy as np
import pandas as pd

from coffee import sources, validation


def openings(mode):
    start_gate = Barrier(2)
    dates = pd.to_datetime(["2019-01-03", "2022-01-03", "2022-01-04"])
    data = pd.DataFrame({"x": [1, 2, 3], "y": [-1, 1, -1], "target_date": dates}, index=dates)
    calls = []

    class Model:
        def fit(self, data, rows, y):
            pass

        def predict(self, data, rows):
            return np.full(len(rows), 0.5)

    def score(table):
        calls.append(len(table))
        if len(calls) == 1:
            if mode == "interrupt":
                raise KeyboardInterrupt
            if mode == "serialization":
                return {"per_fold": np.array([0.5, 0.6])}
            sleep(0.25)
        return {"records": len(table)}

    with TemporaryDirectory() as directory:
        root = Path(directory)
        path = root if mode == "unopenable" else root / "openings.jsonl"

        def open_once(run):
            if mode == "concurrent":
                start_gate.wait(timeout=5)
            try:
                return validation.open_period("sealed", run, "candidate", "review", data, ["x"], "y",
                                              "target_date", Model, {}, score, path)
            except (Exception, KeyboardInterrupt) as exc:
                return type(exc).__name__

        if mode == "concurrent":
            with ThreadPoolExecutor(2) as pool:
                outcomes = sorted(pool.map(open_once, ["run-a", "run-b"]), key=str)
            print(mode, "outcomes:", outcomes, "score calls:", calls, "log rows:", len(path.read_text().splitlines()))
        else:
            print(mode, "first:", open_once("run-a"), "score calls:", calls,
                  "log rows:", len(path.read_text().splitlines()) if path.is_file() else 0)
            if mode != "unopenable":
                print(mode, "retry:", open_once("run-b"), "score calls:", calls,
                      "log rows:", len(path.read_text().splitlines()) if path.is_file() else 0)


def bad_store():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        pd.DataFrame({"date": ["not-a-date"], "value": [1.0]}).to_parquet(root / "broken.parquet", index=False)

        def fetch(start, end):
            return pd.DataFrame({"date": pd.to_datetime(["2019-12-02"]), "close": [100.0], "value": [1.0]})

        def operational():
            yield "prices", fetch, ["close"], date(2019, 11, 1)
            yield "broken", fetch, ["value"], date(2019, 11, 1)
            yield "next", fetch, ["value"], date(2019, 11, 1)

        with patch.multiple(sources, SOURCES_DIR=root, source_jobs=operational, candidate_jobs=lambda: iter(())):
            try:
                print("main exit:", sources.main(datetime(2019, 12, 3, 22, tzinfo=timezone.utc)))
            except Exception as exc:
                print("main exception:", type(exc).__name__, str(exc))
        print("next saved:", (root / "next.parquet").exists())


def cot():
    start, end = date(2019, 3, 1), date(2019, 3, 31)
    columns = list(sources.COT_COLUMNS.values())[1:]
    header = ",".join(sources.COT_COLUMNS)
    good = "2019-03-19,69517,124651,167587,126780,331973"
    rows = {
        "empty_numeric": header + "\n2019-03-19,,124651,167587,126780,331973\n",
        "empty_body": "",
        "nat_date": header + "\n" + good + "\nNaT,69517,124651,167587,126780,331973\n",
        "bad_quotes": header + '\n"2019-03-19,69517,124651,167587,126780,331973\n',
    }
    for name, text in rows.items():
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "candidate_cot.parquet"
            with patch.object(sources, "_get", return_value=SimpleNamespace(text=header + "\n" + good + "\n")):
                sources.update_parquet(path, sources.fetch_cot, start, end, columns)
            before = path.read_bytes()
            try:
                with patch.object(sources, "_get", return_value=SimpleNamespace(text=text)):
                    sources.update_parquet(path, sources.fetch_cot, start, end, columns)
                result = "ok"
            except Exception as exc:
                result = type(exc).__name__
            print(name, "result:", result, "same bytes:", before == path.read_bytes(),
                  "dates:", pd.read_parquet(path)["date"].tolist())


if __name__ == "__main__":
    for mode in sys.argv[1:]:
        if mode == "store":
            bad_store()
        elif mode == "cot":
            cot()
        else:
            openings(mode)
