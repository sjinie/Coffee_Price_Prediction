"""기준 커밋 models.py의 최상위 정의가 models.py와 research_models.py로 글자 그대로 옮겨졌는지 검사한다.

실행: 저장소 루트에서 PYTHONPATH=. python 이 파일. 실패 항목을 모두 출력하고 종료 코드 1, 없으면 0.
"""
import ast
import subprocess
import sys
from pathlib import Path

import coffee.models

BASE = "76421e3"
KEEP = ["Naive", "HAR_FEATURES", "buy_signal", "Z80", "price_range", "LEVELS", "CLIP", "DistributionModel",
        "_sha256", "_json_safe", "save_bundle", "load_bundle", "_fit_scaler", "_transform_scaled",
        "_inner_year_folds", "CatBoostModel", "TargetScaledModel", "ForecastCombinationModel", "crps_from_shape",
        "_expanding_oos_splits", "HorizonDistributionModel", "_build_model_spec"]
SPEC_LINE = "from .research_models import RESEARCH_MODELS"


def definitions(src):
    """최상위 정의 이름 -> (AST 노드, 본문 줄 목록). 정의가 아닌 문장의 위치는 따로 돌려준다."""
    lines = src.splitlines()
    defs, others = {}, []
    for i, node in enumerate(ast.parse(src).body):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            name = node.name
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        else:
            if not isinstance(node, (ast.Import, ast.ImportFrom)) and not (i == 0 and isinstance(node, ast.Expr)):
                others.append(node.lineno)
            continue
        defs[name] = (node, lines[node.lineno - 1:node.end_lineno])
    return defs, others


def module_names(src):
    """모듈 수준 이름: 최상위 정의와 import한 이름."""
    names = set(definitions(src)[0])
    for node in ast.parse(src).body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names |= {(a.asname or a.name).split(".")[0] for a in node.names}
    return names


base_src = subprocess.run(["git", "show", f"{BASE}:coffee/models.py"], capture_output=True, text=True,
                          check=True).stdout
paths = {"models": Path("coffee/models.py"), "research": Path("coffee/research_models.py")}
if not paths["research"].exists():
    print(f"{paths['research']}가 없습니다(이동 전)")
    sys.exit(1)
srcs = {k: p.read_text(encoding="utf-8") for k, p in paths.items()}
new = {k: definitions(s) for k, s in srcs.items()}
new_names = {k: module_names(s) for k, s in srcs.items()}
base_defs, _ = definitions(base_src)
base_names = module_names(base_src)
fails = []

# (가) 본문이 정한 파일 한 곳에 글자 그대로 있다. (나) 참조하던 모듈 수준 이름이 그 파일에 있다
for name, (node, body) in base_defs.items():
    home, other = ("models", "research") if name in KEEP else ("research", "models")
    if name in new[other][0]:
        fails.append(f"(가) {name}: {paths[other]}에도 정의되어 있다")
    if name not in new[home][0]:
        fails.append(f"(가) {name}: {paths[home]}에 없다")
        continue
    moved = new[home][0][name][1]
    if name == "_build_model_spec":
        if sum(SPEC_LINE in line for line in moved) != 1:
            fails.append(f"(가) {name}: '{SPEC_LINE}'가 든 줄이 하나가 아니다")
        moved = [line for line in moved if SPEC_LINE not in line]
    if moved != body:
        fails.append(f"(가) {name}: 본문이 기준 파일과 다르다")
    used = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} & base_names
    if name == "_build_model_spec":
        used.discard("RESEARCH_MODELS")  # 함수 안 import로 가져온다
    missing = sorted(used - new_names[home])
    if missing:
        fails.append(f"(나) {name}: {paths[home]}의 모듈 수준에 없는 이름 {missing}")

# (다) 두 파일에 정해진 정의만, 기준 파일의 순서대로 있다
order = list(base_defs)
expected = {"models": [n for n in order if n in KEEP] + ["__getattr__"],
            "research": [n for n in order if n not in KEEP]}
for k in paths:
    if list(new[k][0]) != expected[k]:
        fails.append(f"(다) {paths[k]}의 최상위 정의가 다르다: {list(new[k][0])}")
    if new[k][1]:
        fails.append(f"(다) {paths[k]}에 정의가 아닌 최상위 문장이 있다(줄 {new[k][1]})")

# (라) 기준 파일의 최상위 이름을 모두 coffee.models에서 가져올 수 있다
for name in sorted(n for n in base_names if not n.startswith("__")):
    try:
        getattr(coffee.models, name)
    except AttributeError as e:
        fails.append(f"(라) {name}: {e}")

for f in fails:
    print(f)
if fails:
    sys.exit(1)
print(f"OK 정의 {len(base_defs)}개, 이름 {len([n for n in base_names if not n.startswith('__')])}개 검사")
