"""세 동결 번들의 예측 해시와 unpickle이 찾는 coffee.* 클래스를 출력한다.

실행: 저장소 루트에서 PYTHONPATH=<코드 루트> python 이 파일. 데이터·번들은 작업 폴더 기준.
"""
import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from joblib.numpy_pickle import NumpyUnpickler

import coffee
from coffee.dataset import build_serving_dataset
from coffee.models import load_bundle
from coffee.sources import load_sources

VERSIONS = ["2026-10-06", "2026-12-08", "2026-12-08b"]
found = {}  # (찾은 경로) -> 정의된 모듈


def _record(original):
    def find_class(self, module, name):
        cls = original(self, module, name)
        if module.startswith("coffee"):
            found[f"{module}.{name}"] = cls.__module__
        return cls
    return find_class


NumpyUnpickler.find_class = _record(NumpyUnpickler.find_class)

print(coffee.__file__, file=sys.stderr)
data = build_serving_dataset(load_sources(Path("data/sources")))
data["news_score"] = 0.0
rows = np.arange(len(data))
digest = hashlib.sha256("|".join(map(str, data.columns)).encode("utf-8"))
digest.update(pd.util.hash_pandas_object(data, index=True).to_numpy().tobytes())
print(f"input rows={len(data)} cols={data.shape[1]} sha256={digest.hexdigest()}")

for version in VERSIONS:
    found.clear()
    models, _ = load_bundle(Path("model_artifacts") / version / "distribution")
    classes = " ".join(f"{k}->{v}" for k, v in sorted(found.items()))
    for horizon in sorted(models):
        model = models[horizon]
        mu, sigma = model.distribution(data, rows)
        out = np.concatenate([np.ravel(a) for a in (mu, sigma, model.quantiles(data, rows),
                                                    model.prob_up(data, rows), model.spread(data, rows))])
        out = out.astype("float64")
        print(f"{version} h{horizon} {type(model).__name__} "
              f"sha256={hashlib.sha256(out.tobytes()).hexdigest()} nan={int(np.isnan(out).sum())}")
    print(f"{version} classes {classes}")
