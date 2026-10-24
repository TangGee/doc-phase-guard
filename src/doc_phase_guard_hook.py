#!/usr/bin/env python3
"""Session guidance and Stop audits for documentation, testing, and completion."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any


MAX_TRANSCRIPT_BYTES = 600_000
GLOBAL_GOAL_FILE = os.environ.get("DOC_PHASE_GUARD_GLOBAL_GOAL_FILE", "AGENT_GOAL.md")
STATE_DIR = Path(os.environ.get("DOC_PHASE_GUARD_STATE_DIR", "~/.doc-phase-guard/session-goals")).expanduser()
ENABLE_SESSION_GOAL = os.environ.get("DOC_PHASE_GUARD_ENABLE_SESSION_GOAL", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
AGENT_KIND = os.environ.get(
    "DOC_PHASE_GUARD_AGENT", "claude" if ENABLE_SESSION_GOAL else "codex"
)
AGENT_DOC_FILE = os.environ.get(
    "DOC_PHASE_GUARD_AGENT_DOC_FILE", "CLAUDE.md" if ENABLE_SESSION_GOAL else "AGENTS.md"
).strip() or ("CLAUDE.md" if ENABLE_SESSION_GOAL else "AGENTS.md")

DOC_AUDIT_PROMPT_MARKER = "阶段性文档审计和完成度审计"
MAX_AUDIT_ATTEMPTS = 3
AUDIT_POLICY_VERSION = 3
DOC_AUDIT_DONE_RE = re.compile(r"文档审计[ \t]*[:：][ \t]*(已更新|无需更新)[ \t]*[-:：][ \t]*(\S.*)")
TEST_AUDIT_RE = re.compile(r"测试审计[ \t]*[:：][ \t]*(已核查|无需更新|未完成)[ \t]*[-:：][ \t]*(\S.*)")
COMPLETION_AUDIT_DONE_RE = re.compile(r"完成度审计[ \t]*[:：][ \t]*(已完成所有任务)[。.]?")
COMPLETION_AUDIT_STOP_RE = re.compile(
    r"完成度审计[ \t]*[:：][ \t]*(需要用户交互|外部阻塞|用户要求停止)[ \t]*[-:：][ \t]*(\S.*)"
)
COMMAND_GOAL_RE = re.compile(r"^\s*/doc-phase-guard(?:\s+(.*))?\s*$", re.DOTALL)
COMMAND_MARKER_RE = re.compile(
    r"\A(?:# Doc Phase Guard\s+)?DOC_PHASE_GUARD_SESSION_GOAL[ \t]*:[ \t]*(.*?)"
    r"(?:\nDOC_PHASE_GUARD_SESSION_GOAL_END(?:\n.*)?|\Z)", re.DOTALL
)
PROPOSED_PLAN_RE = re.compile(r"^\s*<proposed_plan>\s*.*?\s*</proposed_plan>\s*$", re.DOTALL)

TEST_MAINTENANCE_PROMPT = """测试守护 / Test guard
- 功能澄清、新增特性、修改特性和缺陷修复都应核对相关单元测试，即使本轮没有修改产品代码。把已确认的业务规则和验收条件对应到用例，检查正常、边界和异常场景；已有用例足够时复用，不为凑数量重复添加。
- 在授权范围内同步新增缺失用例、修正失效断言，保留仍有效的回归保护。用例预期来自已确认需求，不照抄实现逻辑；检查断言是否真正验证行为、mock 是否绕过被测逻辑、用例是否稳定可重复。不得仅为通过而删掉、跳过有效用例、削弱断言或把错误实现当成预期。
- 测试守护主要检查用例完整性与正确性，结束前说明需求对应的测试文件或场景、已补充或修正的用例及剩余必要缺口。优先沿用项目现有框架；没有测试基础时，在授权范围内补齐最小必要用例，不以没有框架为由忽略覆盖缺口，也不为局部变化重建全项目测试体系。
- 用例审计与测试运行分别判断。无需每轮执行全部用例，也不以实际执行作为用例审计完成的固定前提；按本轮改动、用户要求和项目验证规则决定是否运行，优先选择受影响用例，仅在必要时扩大范围。若执行，另行如实报告命令与结果；未运行不代表用例审计未完成，但不得把审计已核查写成测试运行通过。必要执行或失败修复仍由完成度审计跟进，不能借用例审计已完成跳过。
- 仅讨论需求、Plan Mode 或用户限制写入和执行时，先明确验收场景和待维护用例，不擅自实现功能或执行测试。按当前任务范围核查，不宣称未完成的实现或维护已经完成。无相关需求变化或已有用例充分覆盖且无需修改时，说明无需更新的依据；用例尚未核对或必要维护未完成时，应继续处理或说明具体阻塞。

- Clarified product behavior, new features, changed features, and bug fixes require a review of relevant unit tests, even without production-code edits. Map confirmed rules and acceptance criteria to normal, boundary, and error cases; reuse sufficient existing coverage.
- Within the authorized scope, add missing cases and correct obsolete assertions while preserving valid regressions. Derive expectations from confirmed requirements, not implementation logic. Check meaningful assertions, mocks that do not bypass tested behavior, and repeatability. Never delete or skip valid cases, weaken assertions, or bless incorrect behavior merely to pass.
- The test guard primarily reviews case completeness and correctness. Report requirement-to-case mapping, test files or scenarios, maintained cases, and necessary gaps. Use the existing framework; if none exists, add minimal necessary coverage within scope rather than ignoring gaps or rebuilding the entire test suite.
- Separate case review from test execution. Do not run the full suite every turn or require execution merely to complete this audit. Decide whether to run tests from the current changes, user requests, and project verification rules; prefer affected cases and broaden only when needed. Report actual commands and results separately when run. Not running tests does not make a case review incomplete, and a completed review does not mean tests passed. Required execution and failure fixes remain part of the completion audit.
- For discussion-only work, Plan Mode, or user restrictions, identify acceptance cases and pending maintenance without unauthorized implementation or execution. Review within the current scope without claiming unfinished work is complete. Explain when no relevant requirements changed or existing cases need no updates. Continue outstanding review or necessary maintenance, or identify its specific blocker."""

TEST_AUDIT_DECLARATIONS = """测试结论选择其一，说明不能为空 / Choose one test declaration with evidence or a concrete reason:
测试审计：已核查 - 对应需求的用例或文件、覆盖范围及必要维护结果
测试审计：无需更新 - 无相关需求变化或已有用例充分覆盖的具体依据
测试审计：未完成 - 尚未核对的范围、缺失用例或未完成的必要维护
Use these exact labels with a reason in the user's language: 已核查 means reviewed, 无需更新 means no case updates needed, 未完成 means case review or maintenance is incomplete.
已核查仅表示用例审计完成，不表示测试已执行或通过；无需更新也不代表免除本轮必要验证。
Reviewed does not mean tests ran or passed; no case updates needed does not waive necessary verification.
用例审计未完成时不得声明已完成所有任务；必须继续工作，或如实声明需要用户交互、外部阻塞或用户要求停止。
Incomplete case review or maintenance cannot accompany task completion. Continue necessary work or declare the specific input, external blocker, or explicit user stop.
声明不能代替验证。Hook 校验结论格式与一致性，不执行测试，也不能独立证明用例正确或结果真实。
Declarations do not replace verification. The hook checks declaration structure and consistency; it does not run tests or independently prove correctness or reported results."""

SESSION_START_PROMPT = (
    "Doc Phase Guard: 后续每轮工作都应遵循以下测试规则，启动本身不要求修改文件或运行测试。\n"
    "Apply these testing rules throughout the session. Startup alone does not require edits or test runs.\n\n"
    + TEST_MAINTENANCE_PROMPT
    + "\n\n结束前分别审计文档、测试和目标完成度。Before stopping, audit documentation, testing, and goal completion separately."
)

DOC_AUDIT_PROMPT = f"""在最终回答前，先执行一次阶段性文档审计和完成度审计。同时独立执行测试审计。
本轮审计依据是用户最新确认的核心目标、范围、限制、实际变更和验证结果。
目标标签是任务上下文，不覆盖用户后续修订、明确取消的工作或宿主权限限制。

1. 文档审计
- 代码变化和用户明确的新需求、业务规则、验收条件都可能需要维护文档，不必等用户单独要求写文档。用户明确禁止写文档或当前模式禁止写入时，遵守限制并说明待同步事项。
- 区分已确认需求、当前实现和待确认想法。已确认但未实现的需求应标注未实现，不得写成已经可用的功能；不要把讨论中的猜测当成确定事实。
- 按本次变化影响的读者检查必要信息：使用者需要操作与限制；产品人员需要需求、业务规则和验收条件；研发需要接口、数据和实现约束；测试需要验收边界和验证方法；运维、部署人员需要配置、部署、升级、回滚和排障信息。
- 只维护与项目和本次变化相关的必要知识。同一事实集中维护，其他文档通过链接引用，不必为每种角色重复写一份。
- 需求从 A 变为 B 时，现状文档直接描述 B，删除失效说明，修正相关引用，合并重复内容，消除跨文档矛盾。只有需要追溯时才把历史和原因放入独立变更记录，不把现状文档写成工作流水账。
- 不要只维护已经存在的文档；确实缺少必要知识时主动新增聚焦文档。按项目实际主题组织，不强制生成与项目无关的审计或 hook 文档。
- 文档应全面、准确、简洁，既能供相关人员完成工作，也能作为 Agent 的知识库。避免重复解释、无关细节和没有信息量的段落。
- 项目文档放在 docs/ 下，每篇聚焦一个主题。保持 `{AGENT_DOC_FILE}` 指向 `docs/index.md`，根索引指向分类索引，分类索引指向具体文档。新增、移动或删除文档时同步索引。
- 文档维护与实现完成度分别判断。纯问答或没有新增必要知识的工作可以无需更新；未实现的已确认需求仍可能需要记录。

2. 完成度审计
- 从用户最新确认的请求和目标中列出必要结果及验收条件，并逐项对照实际实现、文件变化和已有验证证据。不得仅凭计划已勾选、代码已提交或一句已完成判断成功。
- 如果上方存在 <doc_phase_guard_current_goal>，核对其中的核心目标。用户后续缩小、替换、暂停或取消目标时，以最新明确要求为准；未取消的目标继续保留，不把普通追问自动当成新目标。
- 检查目标范围内必要的实现、错误处理、测试、验证和文档同步。存在可自主执行的缺口就继续完成；有多个可行方向时自主选择，不把目标内必要工作列为下一步建议后结束。
- 不把整个项目中无关的优化扩展为本轮任务。只有用户要求完成整个项目时，才按整个项目的验收范围检查。
- 先判断是否可以停止，再选择完成度审计标记。完成必须有相应证据；确实缺少用户专属输入、授权或外部条件时说明具体阻塞；用户明确要求暂停或停止时尊重该要求。
- 如果需要继续，请直接执行，不要只说明还需要做什么。继续工作后，在最终回答前根据最新结果重新核对文档、测试和完成度三项审计。

3. 测试审计
{TEST_MAINTENANCE_PROMPT}

最终回答必须在代码块、引用和示例之外，用独立的普通文本行分别声明一个完成度结论、一个文档结论和一个测试结论。
完成度结论选择其一：
完成度审计：已完成所有任务
完成度审计：需要用户交互 - 具体缺少的用户输入或授权
完成度审计：外部阻塞 - 具体缺少的外部条件
完成度审计：用户要求停止 - 用户明确暂停或停止的要求
文档结论选择其一，原因或更新内容不能为空：
文档审计：已更新 - 实际同步的必要知识
文档审计：无需更新 - 本轮无需更新或不能写入的具体原因
{TEST_AUDIT_DECLARATIONS}
标记只是审计结果声明，不能代替核对目标、测试证据和文档。"""

DOC_AUDIT_RETRY_PROMPT = f"""阶段性文档审计和完成度审计、测试审计尚未全部得到有效且一致的结论。
请先核对最新核心目标、验收证据和必要文档；有目标内可执行缺口就继续完成。
维护文档时区分已确认需求与当前实现，更新现状并清理过时、重复或矛盾信息。
遵守用户最新范围和写入限制，不为补标记而宣称成功。

{TEST_MAINTENANCE_PROMPT}

最终回答中，用代码块、引用和示例之外的独立普通文本行，各声明一个结论：
完成度审计：已完成所有任务
完成度审计：需要用户交互 - 具体原因
完成度审计：外部阻塞 - 具体原因
完成度审计：用户要求停止 - 具体原因
文档审计：已更新 - 具体内容
文档审计：无需更新 - 具体原因
{TEST_AUDIT_DECLARATIONS}
不要同时声明多个完成度、文档或测试结论。"""


def load_stdin() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return {"_raw": raw}
    return value if isinstance(value, dict) else {"_value": value}


def read_records(path: str | None) -> list[tuple[str, dict[str, Any]]]:
    """Read complete recent records with stable byte-position identities."""
    if not path:
        return []
    try:
        transcript = Path(path).expanduser()
        with transcript.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            start = max(0, size - MAX_TRANSCRIPT_BYTES)
            handle.seek(start)
            if start:
                handle.readline()
            offset = handle.tell()
            data = handle.read()
    except OSError:
        return []
    records = []
    transcript_identity = os.fsencode(transcript.resolve())
    for line in data.splitlines(keepends=True):
        identity = hashlib.sha256(
            transcript_identity + str(offset).encode() + line
        ).hexdigest()
        offset += len(line)
        try:
            item = json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(item, dict):
            records.append((identity, item))
    return records


def safe_state_name(value: str) -> str:
    digest = hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()
    return f"{digest}.json"


def session_id_from_item(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    if value.get("type") == "session_meta":
        payload = value.get("payload")
        if isinstance(payload, dict) and isinstance(payload.get("id"), str):
            return payload["id"].strip()
    payload = value.get("payload")
    if isinstance(payload, dict):
        session_id = payload.get("session_id") or payload.get("sessionId")
        if isinstance(session_id, str):
            return session_id.strip()
    for key in ("session_id", "sessionId", "thread_id", "threadId"):
        if isinstance(value.get(key), str):
            return value[key].strip()
    return ""


def cwd_from_item(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    if value.get("type") == "session_meta":
        payload = value.get("payload")
        if isinstance(payload, dict) and isinstance(payload.get("cwd"), str):
            return payload["cwd"].strip()
    payload = value.get("payload")
    if isinstance(payload, dict):
        cwd = payload.get("cwd") or payload.get("workspace") or payload.get("workspace_root")
        if isinstance(cwd, str):
            return cwd.strip()
    for key in ("cwd", "workspace", "workspace_root", "workspaceRoot"):
        if isinstance(value.get(key), str):
            return value[key].strip()
    return ""


def session_key(event: dict[str, Any], transcript_tail: str) -> str:
    for key in ("session_id", "sessionId", "thread_id", "threadId"):
        value = event.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    for line in transcript_tail.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        found = session_id_from_item(item)
        if found:
            return found
    transcript_path = str(event.get("transcript_path") or event.get("transcriptPath") or "").strip()
    return transcript_path or "unknown-session"


def transcript_cwd(transcript_tail: str) -> str:
    latest = ""
    for line in transcript_tail.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        cwd = cwd_from_item(item)
        if cwd:
            latest = cwd
    return latest


def session_goal_path(session_key_value: str) -> Path:
    return STATE_DIR / safe_state_name(session_key_value)


def secure_state_dir() -> None:
    if STATE_DIR.is_symlink():
        raise OSError(f"refusing symlink state directory: {STATE_DIR}")
    STATE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    if STATE_DIR.is_symlink():
        raise OSError(f"refusing symlink state directory: {STATE_DIR}")
    STATE_DIR.chmod(0o700)


def load_state(session_key_value: str) -> dict[str, Any]:
    try:
        if STATE_DIR.is_symlink():
            return {}
        if STATE_DIR.exists():
            STATE_DIR.chmod(0o700)
        goal_path = session_goal_path(session_key_value)
        if goal_path.is_symlink():
            return {}
        if not stat.S_ISREG(os.lstat(goal_path).st_mode):
            return {}
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(goal_path, flags), "r", encoding="utf-8") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                return {}
            os.fchmod(handle.fileno(), 0o600)
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_state(session_key_value: str, data: dict[str, Any]) -> bool:
    temporary_path: Path | None = None
    try:
        secure_state_dir()
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=STATE_DIR, prefix=".goal-", delete=False
        ) as handle:
            temporary_path = Path(handle.name)
            os.fchmod(handle.fileno(), 0o600)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        goal_path = session_goal_path(session_key_value)
        os.replace(temporary_path, goal_path)
        temporary_path = None
        goal_path.chmod(0o600)
        return True
    except OSError:
        return False
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except OSError:
                pass


def clear_session_goal(session_key_value: str) -> None:
    data = load_state(session_key_value)
    if data.get("command_id"):
        data.pop("goal", None)
        save_state(session_key_value, data)
        return
    try:
        if STATE_DIR.is_symlink():
            return
        session_goal_path(session_key_value).unlink()
    except FileNotFoundError:
        return
    except OSError:
        return


def load_session_goal(session_key_value: str) -> str:
    goal = load_state(session_key_value).get("goal", "")
    return goal.strip() if isinstance(goal, str) else ""


def collect_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        if value.get("type") in {"tool_use", "tool_result", "thinking", "redacted_thinking"}:
            return ""
        chunks: list[str] = []
        for key, child in value.items():
            if key in {"text", "content", "message", "final_answer"}:
                chunks.append(collect_text(child))
        return "\n".join(chunk for chunk in chunks if chunk)
    if isinstance(value, list):
        return "\n".join(chunk for chunk in (collect_text(v) for v in value) if chunk)
    return ""


def extract_role_text(value: Any, role_name: str) -> str:
    if not isinstance(value, dict):
        return ""
    if value.get("type") == "response_item":
        value = value.get("payload", {})
    elif value.get("type") in {"user", "assistant"}:
        value = value.get("message", {})
    if isinstance(value, dict) and value.get("role") == role_name:
        return collect_text(value.get("content", ""))
    return ""


def extract_assistant_text(value: Any) -> str:
    if isinstance(value, dict):
        payload = value.get("payload", value)
        if isinstance(payload, dict) and payload.get("channel") in {"analysis", "commentary"}:
            return ""
    text = extract_role_text(value, "assistant")
    if text:
        return text
    if isinstance(value, dict):
        payload = value.get("payload")
        if isinstance(payload, dict) and payload.get("type") == "agent_message":
            return str(payload.get("message") or "")
    return ""


def extract_real_user_text(value: Any) -> str:
    text = extract_role_text(value, "user").strip()
    if not text and isinstance(value, dict):
        payload = value.get("payload")
        if isinstance(payload, dict) and payload.get("type") == "user_message":
            text = str(payload.get("message") or "").strip()
    if not text or text.startswith((
        "<hook_prompt", DOC_AUDIT_PROMPT_MARKER,
        "在最终回答前，先执行一次阶段性文档审计和完成度审计。",
        '最终目标提醒：\n<doc_phase_guard_current_goal source="',
        "此前规划阶段的文档审计尚未完成。",
    )):
        return ""
    return text


def command_goal_from_text(text: str) -> str | None:
    match = COMMAND_MARKER_RE.fullmatch(text.strip()) or COMMAND_GOAL_RE.fullmatch(text)
    if not match:
        return None
    goal = (match.group(1) or "").strip()
    if not goal or goal == "$ARGUMENTS":
        return None
    return goal if goal.lower() != "clear" else ""


def assistant_text_chunks(transcript_tail: str) -> list[str]:
    assistant_chunks: list[str] = []
    for line in transcript_tail.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        text = extract_assistant_text(item)
        if text:
            assistant_chunks.append(text)
    return assistant_chunks


def current_turn_tail(transcript_tail: str) -> str:
    lines = transcript_tail.splitlines()
    latest_user_idx: int | None = None
    for idx, line in enumerate(lines):
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if extract_real_user_text(item):
            latest_user_idx = idx
    if latest_user_idx is None:
        return transcript_tail
    return "\n".join(lines[latest_user_idx:])


def workspace_root(event: dict[str, Any], transcript_tail: str) -> Path:
    for key in ("workspace_root", "workspaceRoot", "workspace"):
        value = event.get(key)
        if isinstance(value, str) and value.strip():
            return Path(value).expanduser().resolve()
    cwd = event.get("cwd") or transcript_cwd(transcript_tail) or str(Path.cwd())
    start = Path(cwd).expanduser().resolve()
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
        if (candidate / GLOBAL_GOAL_FILE).is_file():
            return candidate
    return start


def read_global_goal(event: dict[str, Any], transcript_tail: str) -> str:
    configured = Path(GLOBAL_GOAL_FILE).expanduser()
    goal_path = configured if configured.is_absolute() else workspace_root(event, transcript_tail) / configured
    try:
        if goal_path.is_file():
            return goal_path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    return ""


def explicit_goal(
    event: dict[str, Any], session_key_value: str, transcript_tail: str,
    records: list[tuple[str, dict[str, Any]]],
) -> tuple[str, str]:
    if not ENABLE_SESSION_GOAL:
        global_goal = read_global_goal(event, transcript_tail)
        if global_goal:
            return ("overall-goal", global_goal)
        return ("", "")

    state = load_state(session_key_value)
    for identity, item in reversed(records):
        command_goal = command_goal_from_text(extract_real_user_text(item))
        if command_goal is None:
            continue
        if identity != state.get("command_id"):
            state = {"command_id": identity, "goal": command_goal}
            save_state(session_key_value, state)
            if command_goal:
                return ("session-goal", command_goal)
        break
    stored_goal = load_session_goal(session_key_value)
    if stored_goal:
        return ("session-goal", stored_goal)
    global_goal = read_global_goal(event, transcript_tail)
    if global_goal:
        return ("overall-goal", global_goal)
    return ("", "")


def goal_block(source: str, goal: str) -> str:
    if not goal:
        return ""
    return (
        "最终目标提醒：\n"
        f'<doc_phase_guard_current_goal source="{source}">\n'
        f"{goal.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')}\n"
        "</doc_phase_guard_current_goal>\n\n"
    )


def prompt_with_goal(prompt: str, source: str, goal: str) -> str:
    block = goal_block(source, goal)
    return block + prompt if block else prompt


def latest_assistant_text(event: dict[str, Any], turn_tail: str) -> str:
    direct = str(event.get("last_assistant_message") or "").strip()
    if direct:
        return direct
    chunks = assistant_text_chunks(turn_tail)
    if chunks:
        return chunks[-1]
    return ""


def latest_collaboration_mode(transcript_tail: str) -> str:
    latest = ""
    for line in transcript_tail.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(item, dict) or item.get("type") != "turn_context":
            continue
        mode = extract_collaboration_mode(item)
        if mode:
            latest = mode
    return latest


def extract_collaboration_mode(value: Any) -> str:
    if isinstance(value, dict):
        direct = value.get("collaboration_mode") or value.get("collaborationMode")
        mode = collaboration_mode_value(direct)
        if mode:
            return mode
        if value.get("type") == "turn_context":
            mode = collaboration_mode_value(value.get("payload"))
            if mode:
                return mode
        payload = value.get("payload")
        if isinstance(payload, dict):
            mode = collaboration_mode_value(payload.get("collaboration_mode") or payload.get("collaborationMode"))
            if mode:
                return mode
        for child in value.values():
            mode = extract_collaboration_mode(child)
            if mode:
                return mode
    elif isinstance(value, list):
        for child in value:
            mode = extract_collaboration_mode(child)
            if mode:
                return mode
    return ""


def collaboration_mode_value(value: Any) -> str:
    if isinstance(value, str):
        return value.strip().lower()
    if isinstance(value, dict):
        mode = value.get("mode") or value.get("name")
        if isinstance(mode, str):
            return mode.strip().lower()
    return ""


def event_collaboration_mode(event: dict[str, Any]) -> str:
    if event.get("permission_mode") == "plan":
        return "plan"
    for key in ("collaboration_mode", "collaborationMode", "mode"):
        mode = collaboration_mode_value(event.get(key))
        if mode:
            return mode
    return ""


def audit_status(final_text: str) -> str:
    """Accept exactly one plain declaration per audit, excluding Markdown examples."""
    declarations: dict[str, list[str]] = {"文档审计": [], "完成度审计": [], "测试审计": []}
    fence = ""
    fence_size = 0
    for raw in final_text.splitlines():
        line = raw.strip()
        if line.startswith(">"):
            continue
        marker = re.match(r"(`{3,}|~{3,})(.*)$", line)
        if marker:
            token, rest = marker.groups()
            if not fence:
                fence, fence_size = token[0], len(token)
            elif token[0] == fence and len(token) >= fence_size and not rest.strip():
                fence = ""
            continue
        if fence or raw.startswith(("    ", "\t")):
            continue
        for name in declarations:
            if line.startswith(name):
                declarations[name].append(line)
    docs, completion, testing = declarations.values()
    if any(len(values) != 1 for values in declarations.values()):
        return ""
    doc_match = DOC_AUDIT_DONE_RE.fullmatch(docs[0])
    test_match = TEST_AUDIT_RE.fullmatch(testing[0])
    result = COMPLETION_AUDIT_DONE_RE.fullmatch(completion[0])
    if result is None:
        result = COMPLETION_AUDIT_STOP_RE.fullmatch(completion[0])
    if doc_match is None or result is None or test_match is None:
        return ""
    if result.group(1) == "已完成所有任务" and test_match.group(1) == "未完成":
        return ""
    reasons = [doc_match.group(2), test_match.group(2)]
    if result.lastindex == 2:
        reasons.append(result.group(2))
    if any(reason.strip() in {"...", "<原因>", "<内容>", "<更新内容>", "<reason>", "<evidence>"} for reason in reasons):
        return ""
    return result.group(1)


def final_is_proposed_plan(final_text: str) -> bool:
    return bool(PROPOSED_PLAN_RE.match(final_text))


def allow_response() -> dict[str, Any]:
    return {"suppressOutput": True}


def block_response(prompt: str) -> dict[str, Any]:
    return {"decision": "block", "reason": prompt}


def audit_unavailable(message: str) -> dict[str, Any]:
    return {"systemMessage": message + " 审计未通过，未将任务标记为完成或清除目标。"}


def handle_event(event: dict[str, Any]) -> dict[str, Any]:
    event_name = str(
        event.get("hook_event_name") or event.get("hookEventName")
        or event.get("hook_event") or event.get("event") or ""
    )
    if event_name == "SessionStart":
        return {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": SESSION_START_PROMPT,
            }
        }
    if event_name not in {"Stop", "SubagentStop"}:
        return allow_response()

    records = read_records(event.get("transcript_path") or event.get("transcriptPath"))
    transcript_tail = "\n".join(json.dumps(item, ensure_ascii=False) for _, item in records)
    current_session_key = session_key(event, transcript_tail)
    if event_name == "SubagentStop":
        child = event.get("agent_id") or event.get("agentId") or event.get("transcript_path")
        current_session_key += f":subagent:{child or 'unknown'}"
    root = workspace_root(event, transcript_tail)
    agent = AGENT_KIND
    audit_key = f"audit:{agent}:{root}:{current_session_key}"
    state = load_state(audit_key)
    goal_source, goal_text = explicit_goal(event, current_session_key, transcript_tail, records)
    turn_tail = current_turn_tail(transcript_tail)
    latest_final = latest_assistant_text(event, turn_tail)
    mode = event_collaboration_mode(event) or latest_collaboration_mode(transcript_tail)
    if mode == "plan" or (not mode and final_is_proposed_plan(latest_final)):
        state["pending_plan_docs"] = True
        state["pending_plan_tests"] = True
        state.pop("scope", None)
        if not save_state(audit_key, state):
            return audit_unavailable("无法保存规划阶段的待审计状态。")
        return allow_response()

    request_id = next(
        (identity for identity, item in reversed(records) if extract_real_user_text(item)),
        str(event.get("turn_id") or event.get("turnId") or state.get("request_id", "unknown-turn")),
    )
    if agent == "dsh":
        request_id = str(event.get("request_id") or request_id)
    scope = hashlib.sha256(
        json.dumps([AUDIT_POLICY_VERSION, request_id, goal_source, goal_text], ensure_ascii=False).encode()
    ).hexdigest()
    same_scope = state.get("scope") == scope
    attempts = state.get("attempts", 0) if same_scope else 0
    if not isinstance(attempts, int) or attempts < 0:
        attempts = 0
    answer_id = next(
        (identity for identity, item in reversed(records) if extract_assistant_text(item)), ""
    )
    if agent == "dsh":
        answer_id = str(event.get("assistant_message_id") or answer_id)
    final_digest = hashlib.sha256(latest_final.encode()).hexdigest()
    continued = (
        event.get("stop_hook_active") is True
        or answer_id != state.get("answer_id")
        or final_digest != state.get("final_digest")
    )
    status = audit_status(latest_final)
    if same_scope and attempts and continued and status:
        if status == "已完成所有任务" and ENABLE_SESSION_GOAL:
            clear_session_goal(current_session_key)
        state["pending_plan_docs"] = bool(state.get("pending_plan_docs") and status != "已完成所有任务")
        state["pending_plan_tests"] = bool(state.get("pending_plan_tests") and status != "已完成所有任务")
        state["status"] = status
        save_state(audit_key, state)
        return allow_response()

    if attempts >= MAX_AUDIT_ATTEMPTS:
        return audit_unavailable("连续审计未得到有效结论，停止重复注入以避免循环。")
    prompt = DOC_AUDIT_RETRY_PROMPT if attempts else DOC_AUDIT_PROMPT
    if state.get("pending_plan_docs"):
        prompt = (
            "此前规划阶段的文档审计尚未完成。请从对话和当前计划核对已确认的需求，"
            "按当前写入权限同步必要文档；不要把尚未实现的需求写成可用功能。\n\n" + prompt
        )
    if state.get("pending_plan_tests"):
        prompt += (
            "\n\n此前规划阶段的测试审计尚未完成。请核对确认过的验收场景，按当前授权补齐或修正单元测试；是否运行及执行范围按本轮验证需要决定。"
            "\nCase review deferred in Plan Mode remains pending. Revisit confirmed acceptance cases and maintain unit tests within current authorization; decide execution scope from current verification needs."
        )
    state.update({
        "scope": scope, "request_id": request_id, "attempts": attempts + 1,
        "answer_id": answer_id, "final_digest": final_digest, "status": "pending",
    })
    if not save_state(audit_key, state):
        return audit_unavailable("无法保存本轮审计状态，请检查本地状态目录。")
    return block_response(prompt_with_goal(prompt, goal_source, goal_text))


def main() -> int:
    print(json.dumps(handle_event(load_stdin()), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
