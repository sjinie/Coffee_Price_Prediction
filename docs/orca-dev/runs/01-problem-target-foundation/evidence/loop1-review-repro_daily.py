from datetime import date, datetime, timezone
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from pytest import MonkeyPatch
from coffee import pipeline, sources
from conftest import make_sources
from test_pipeline import FakeConn, daily_stubs, small_models

with TemporaryDirectory() as directory, MonkeyPatch.context() as mp:
    folder = Path(directory)
    data = make_sources()
    daily_stubs.__wrapped__(mp, data, small_models.__wrapped__(data))

    def good(start, end):
        return pd.DataFrame({"date": pd.to_datetime(["2016-12-30"]), "value": [1.]})

    def fail(start, end):
        raise sources.SourceError("fixture")

    mp.setattr(sources, "source_jobs", lambda: iter([
        (name, fetch, ["value"], date(2016, 12, 1))
        for name, fetch in [("macro_brl", fail), ("macro_oil", good)]
    ]))
    mp.setattr(pipeline, "update_all", partial(sources.update_all, directory=folder))
    good(None, None).to_parquet(folder / "macro_brl.parquet")
    _, steps = pipeline.daily(FakeConn(), datetime(2016, 12, 31, 12, tzinfo=timezone.utc))
    print("daily source step:", steps[0])
