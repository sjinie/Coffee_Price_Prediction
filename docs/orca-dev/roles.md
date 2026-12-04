# Role 명세

이 프로젝트에서 orca-dev가 쓰는 역할 구성이다. 프로젝트 셋업 단계에서 사용자와 함께 정하고 저장한다. 사용자가 언제든 직접 고칠 수 있다.

- 확정한 날짜: 2026-12-03 (모델 배치와 권한 설정은 사용자가 지정)
- 사용 중인 요금제: 사용자가 배치를 직접 정해 따로 묻지 않았다

## 모델

| 역할 | 등급 | 에이전트 | 모델 ID | Effort |
|---|---|---|---|---|
| Orchestrator | 고성능 | claude | claude-fable-5-2 | high |
| Worker 1 | 가성비 | antigravity | gemini-4-neon-high | (모델 ID에 포함) |
| Worker 2 | 가성비 | claude | claude-opus-5-5 | medium |
| Reviewer | 가성비 | codex | gpt-6.2-sol | xhigh |
| Researcher | 경량 | antigravity | gemini-4-hydrogen-medium | (모델 ID에 포함) |
| Documenter | 경량 | claude | claude-sonnet-5-5 | medium |
| Utility | 경량 | codex | gpt-6-luna | high |

모델 목록은 2026-12-03에 각 CLI에서 조회했다(`agy models`, `~/.codex/models_cache.json`, Claude Code 환경 정보).

- **워커를 띄우는 방법:** `orca orchestration worker-start --environment local --spec-file <지시서> --worktree current --agent <에이전트> --model <모델 ID>`에, Effort 칸이 채워진 역할은 `--effort <Effort>`를 붙인다. 권한은 Orca의 새 에이전트 탭 설정과 각 CLI의 설정을 따른다. 2026-12-03에 이 저장소에서 에이전트마다 같은 다섯 명령으로 확인했다.
  - **claude:** `.git` 쓰기, Orca 명령, 저장소 밖 venv 실행이 모두 승인 요청 없이 됐다. 커밋할 수 있다.
  - **codex:** workspace-write 샌드박스와 자동 승인 검토(auto_review)로 뜬다. Orca 명령과 venv 실행은 승인 요청 없이 됐다. `.git` 쓰기는 `Operation not permitted`로 막혔다. 커밋할 수 없다.
  - **antigravity:** 저장소 밖 파일 읽기와 셸 명령마다 사용자 승인을 물어 멈췄다. 사용자가 이 설정을 그대로 두기로 했다(`--dangerously-skip-permissions`는 워커에게 권한을 너무 많이 준다). antigravity 워커의 승인 요청은 사용자가 Orca 화면에서 직접 허용하거나 거부한다. Orchestrator는 대신 승인하지 않는다. 승인 대기로 멈춘 워커가 있으면 Orchestrator가 사용자에게 알린다.
- **Worker 커밋:**
  - Worker 1 (antigravity): 가능. 사용자가 커밋 명령을 승인하면 된다(2026-12-03, Run 1의 Task 1-1에서 커밋 `e8e029a`, `b9925fd`로 확인). 승인되지 않아 막히면 Utility처럼 Orchestrator가 커밋한다.
  - Worker 2 (claude): 가능
  - Utility (codex): 불가. Utility가 보고한 뒤 Orchestrator가 Task마다 같은 형식으로 커밋한다.
- **배치 원칙 예외:** Utility가 Reviewer와 같은 프로바이더(OpenAI)다. Utility는 판단이 없는 단순 작업만 맡으므로 사용자가 정한 대로 둔다. Reviewer(OpenAI)가 Orchestrator(Anthropic)·Worker(Google, Anthropic)와 다른 프로바이더라는 핵심 원칙은 지킨다.

## When to Use와 프롬프트

| 역할 | When to Use | 프롬프트 |
|---|---|---|
| Worker | 기본값 | 기본값 |
| Reviewer | 기본값 | 기본값 |
| Researcher | 기본값 | 기본값 |
| Documenter | 기본값 | 기본값 |
| Utility | 기본값 | 기본값 |

### 바꾼 내용

없음.

### 추가한 역할

없음.
