"""노트북의 코드 셀에 함수 밖의 검사·저장·개봉 코드가 없는지 본다 (완료 기준 7).

쓰는 법: PY nb_check.py <노트북 경로>
- 셀의 최상위에 assert, if, for, while, try가 있으면 실패.
- assert 문, save_result 호출, open_period 호출이 def 본문 밖에 있으면 실패.
  def의 기본 인자, 데코레이터, 어노테이션은 정의할 때 실행되므로 본문 밖으로 본다.
- assert 문이나 save_result·open_period 호출을 가진 함수는 synthetic_run에서 호출을 따라가 닿아야 한다.
  호출의 인자로 넘기는 것도 닿는 것으로 본다(이름만 읽는 것은 아니다). synthetic_run이 없으면 실패.
  실제로 불렸는지는 이 스크립트가 아니라 노트북의 합성 확인이 본다.
문제가 없으면 OK를 출력하고 종료 코드 0, 있으면 셀 번호와 줄을 출력하고 1.
"""
import ast
import json
import sys

FORBIDDEN_TOP = (ast.Assert, ast.If, ast.For, ast.While, ast.Try)
GUARDED_CALLS = {"save_result", "open_period"}
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def call_name(node):
    return getattr(node.func, "attr", getattr(node.func, "id", None))


def outside_def(node):
    """node 아래에서 def 본문에 들지 않은 노드를 차례로 낸다. 기본 인자와 데코레이터는 본문 밖이다."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, DEFS):
            at_definition = child.args.defaults + [d for d in child.args.kw_defaults if d is not None]
            at_definition += getattr(child, "decorator_list", [])
            every = child.args.posonlyargs + child.args.args + child.args.kwonlyargs + [child.args.vararg, child.args.kwarg]
            at_definition += [a.annotation for a in every if a is not None and a.annotation is not None]
            at_definition += [child.returns] if getattr(child, "returns", None) is not None else []
            for expression in at_definition:
                yield expression
                yield from outside_def(expression)
            continue
        yield child
        yield from outside_def(child)


def guarded(node) -> bool:
    return isinstance(node, ast.Assert) or (isinstance(node, ast.Call) and call_name(node) in GUARDED_CALLS)


def problems(path):
    found, functions = [], {}
    cells = json.load(open(path, encoding="utf-8"))["cells"]
    for number, cell in enumerate(cells):
        if cell["cell_type"] != "code":
            continue
        source = "".join(cell["source"])
        if any(line.lstrip().startswith(("%", "!")) for line in source.splitlines()):
            found.append(f"셀 {number}: 매직 명령이 있어 검사할 수 없다")
            continue
        tree = ast.parse(source)
        for statement in tree.body:
            if isinstance(statement, FORBIDDEN_TOP):
                found.append(f"셀 {number} {statement.lineno}행: 최상위 {type(statement).__name__}")
        for node in outside_def(tree):
            if isinstance(node, ast.Assert):
                found.append(f"셀 {number} {node.lineno}행: 함수 밖의 assert")
            if isinstance(node, ast.Call) and call_name(node) in GUARDED_CALLS:
                found.append(f"셀 {number} {node.lineno}행: 함수 밖의 {call_name(node)} 호출")
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions[node.name] = node

    # synthetic_run에서 호출로 닿는 함수
    reached, queue = set(), ["synthetic_run"]
    while queue:
        name = queue.pop()
        if name in reached or name not in functions:
            continue
        reached.add(name)
        for node in ast.walk(functions[name]):
            if isinstance(node, ast.Call):  # 부른 함수와, 인자로 넘긴 함수
                for used in [node.func] + node.args + [k.value for k in node.keywords]:
                    queue.append(getattr(used, "attr", getattr(used, "id", "")))
    if "synthetic_run" not in functions:
        found.append("synthetic_run 함수가 없다")
    for name, node in functions.items():
        if name not in reached and any(guarded(child) for child in ast.walk(node)):
            found.append(f"함수 {name}: assert·저장·개봉이 있는데 synthetic_run에서 닿지 않는다")
    return sorted(set(found))


if __name__ == "__main__":
    result = problems(sys.argv[1])
    print("\n".join(result) if result else "OK")
    sys.exit(1 if result else 0)
