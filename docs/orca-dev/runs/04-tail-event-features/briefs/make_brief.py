"""지시서를 만든다: 역할의 시스템 프롬프트 + spec.md의 완료 기준 + plan.md의 Task와 절.

쓰는 법: PY make_brief.py <Task 번호(예: 1-1)> <역할 프롬프트 파일(roles/worker.md)> <작업 칸 덧붙임 파일> <출력 파일>
- 제목(#)은 코드 블록(```) 밖의 줄만 제목으로 읽는다.
- 절이 비어 있거나 완료 기준이 spec.md와 글자 그대로 같지 않으면 실패한다.
- 끝에 절마다 줄 수를 출력한다(빈 절이 없는지 눈으로 한 번 더 본다).
"""
import re
import sys
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
SPEC = (RUN / "spec.md").read_text(encoding="utf-8")
PLAN = (RUN / "plan.md").read_text(encoding="utf-8")


def section(text: str, heading: str) -> str:
    """heading으로 시작하는 제목 줄부터, 같은 수준 이상의 다음 제목 앞까지. 코드 블록 안의 #은 제목이 아니다."""
    lines, out, level, fenced = text.splitlines(), [], None, False
    for line in lines:
        if line.lstrip().startswith("```"):
            fenced = not fenced
        title = None if fenced else re.match(r"^(#+) ", line)
        if level is None:
            if title and line.startswith(heading):
                level = len(title.group(1))
                out.append(line)
            continue
        if title and len(title.group(1)) <= level:
            break
        out.append(line)
    body = "\n".join(out).strip()
    assert level is not None, f"제목을 찾지 못했다: {heading}"
    assert len(body.splitlines()) >= 3, f"절이 비어 있다: {heading}"
    return body


def demote(body: str) -> str:
    """제목을 두 단계 내린다(지시서의 '## 작업' 아래에 들어가게). 코드 블록 안의 #은 그대로 둔다."""
    out, fenced = [], False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        out.append(line if fenced else re.sub(r"^(#+) ", r"##\1 ", line))
    return "\n".join(out)


def criteria() -> dict[int, str]:
    """spec.md의 완료 기준: 번호 → 문장."""
    body = section(SPEC, "## 완료 기준")
    found = {int(m.group(1)): m.group(2) for m in re.finditer(r"^(\d+)\. (.+)$", body, re.M)}
    assert found, "완료 기준을 읽지 못했다"
    return found


def system_prompt(role_file: str) -> str:
    """역할 문서의 '## 시스템 프롬프트' 아래 ```markdown 블록에서 '## 작업' 앞까지."""
    text = Path(role_file).read_text(encoding="utf-8")
    block = text.split("## 시스템 프롬프트", 1)[1].split("```markdown\n", 1)[1]
    prompt = block.split("\n## 작업", 1)[0].rstrip().removesuffix("---").rstrip()
    assert len(prompt.splitlines()) > 50, "시스템 프롬프트가 잘렸다"
    return prompt


def main(task: str, role_file: str, extra_file: str, out_file: str) -> None:
    block = section(PLAN, f"#### Task {task}:")
    spec_criteria = criteria()
    # Task가 인용한 완료 기준(  - N. 문장)이 spec.md의 문장을 글자 그대로 담고 있는지 본다
    quoted = re.findall(r"^  - (\d+)\. (.+)$", block, re.M)
    assert quoted, f"Task {task}에 인용한 완료 기준이 없다"
    for number, sentence in quoted:
        assert spec_criteria[int(number)] in sentence, f"완료 기준 {number}이 spec.md와 다르다"
    extra = Path(extra_file).read_text(encoding="utf-8").strip()
    parts = {"시스템 프롬프트": system_prompt(role_file), "작업 칸": extra, "계획의 Task 원문": block}
    for heading in re.findall(r"^<!-- 계획의 절: (.+) -->$", extra, re.M):
        parts[heading] = section(PLAN, heading)
    text = parts["시스템 프롬프트"] + "\n\n---\n\n## 작업\n\n" + extra
    text += "\n\n### 계획의 Task 원문 (맡은 완료 기준, 수락 기준, 검증 명령, 수정 가능한 파일)\n\n" + block
    for heading, body in list(parts.items())[3:]:
        text += f"\n\n### 계획에서 옮긴 절: {heading.lstrip('# ')}\n\n" + demote(body)
    if "<!-- 계획의 등록 글 -->" in extra:  # 첫 셀에 옮길 글. 제목(# 16.)이 있어 절로 읽지 않고 표시 사이를 그대로 싣는다
        registration = PLAN.split("<!-- 등록 시작 -->\n", 1)[1].split("\n<!-- 등록 끝 -->", 1)[0]
        assert "```" not in registration and len(registration.splitlines()) > 40, "등록 글을 읽지 못했다"
        parts["등록 글"] = registration
        text += "\n\n### 계획의 등록 글 (아래 블록 안이 첫 셀의 글이다)\n\n````markdown\n" + registration + "\n````"
    Path(out_file).write_text(text + "\n", encoding="utf-8")
    for name, body in parts.items():
        print(f"{len(body.splitlines()):5d}줄  {name}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
