"""노트북의 코드 셀에 함수 밖의 검사·저장·개봉 코드가 없는지 본다 (완료 기준 7).

쓰는 법: PY nb_check.py <노트북 경로>
- 셀의 최상위에 assert, if, for, while, try가 있으면 실패.
- assert 문, save_result 호출, open_period 호출이 def 본문 밖에 있으면 실패.
문제가 없으면 OK를 출력하고 종료 코드 0, 있으면 셀 번호와 줄을 출력하고 1.
"""
import ast
import json
import sys

FORBIDDEN_TOP = (ast.Assert, ast.If, ast.For, ast.While, ast.Try)
GUARDED_CALLS = {"save_result", "open_period"}


def outside_def(node):
    """node 아래에서 def 본문에 들지 않은 노드를 차례로 낸다."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        yield child
        yield from outside_def(child)


def problems(path):
    found = []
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
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", getattr(node.func, "id", None))
                if name in GUARDED_CALLS:
                    found.append(f"셀 {number} {node.lineno}행: 함수 밖의 {name} 호출")
    return sorted(set(found))


if __name__ == "__main__":
    result = problems(sys.argv[1])
    print("\n".join(result) if result else "OK")
    sys.exit(1 if result else 0)
