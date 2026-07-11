#!/usr/bin/env python3
"""Stop hook for phase documentation and completion audits."""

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
MAX_RECENT_CHARS = 120_000
MAX_GOAL_CHARS = int(os.environ.get("DOC_PHASE_GUARD_MAX_GOAL_CHARS", "2000"))
GLOBAL_GOAL_FILE = os.environ.get("DOC_PHASE_GUARD_GLOBAL_GOAL_FILE", "AGENT_GOAL.md")
STATE_DIR = Path(os.environ.get("DOC_PHASE_GUARD_STATE_DIR", "~/.doc-phase-guard/session-goals")).expanduser()
ENABLE_SESSION_GOAL = os.environ.get("DOC_PHASE_GUARD_ENABLE_SESSION_GOAL", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
AGENT_DOC_FILE = os.environ.get(
    "DOC_PHASE_GUARD_AGENT_DOC_FILE", "CLAUDE.md" if ENABLE_SESSION_GOAL else "AGENTS.md"
).strip() or ("CLAUDE.md" if ENABLE_SESSION_GOAL else "AGENTS.md")

DOC_AUDIT_PROMPT_MARKER = "阶段性文档审计和完成度审计"
DOC_AUDIT_DONE_RE = re.compile(r"文档审计\s*[:：]\s*(?:已更新|无需更新)\s*[-:：]")
COMPLETION_AUDIT_DONE_RE = re.compile(
    r"完成度审计\s*[:：]\s*已完成所有任务(?:\s|[。.!！?？]|$)"
)
COMPLETION_AUDIT_STOP_RE = re.compile(
    r"完成度审计\s*[:：]\s*(?:需要用户交互|外部阻塞|用户要求停止)\s*[-:：]\s*\S"
)
COMMAND_GOAL_RE = re.compile(r"^\s*/doc-phase-guard(?:\s+(.*))?\s*$", re.DOTALL)
COMMAND_CLEAR_RE = re.compile(r"^\s*/doc-phase-guard\s+clear\s*$", re.IGNORECASE)
COMMAND_MARKER_RE = re.compile(r"^\s*DOC_PHASE_GUARD_SESSION_GOAL\s*:\s*(.*?)\s*$", re.MULTILINE)
PROPOSED_PLAN_RE = re.compile(r"^\s*<proposed_plan>\s*.*?\s*</proposed_plan>\s*$", re.DOTALL)

DOC_AUDIT_PROMPT = f"""在最终回答前，先执行一次阶段性文档审计和完成度审计。

请基于本轮实际工作、文件变更、用户最新请求和当前计划判断：

1. 文档审计
- 检查本阶段是否改变了用户使用方式、使用说明、命令、API、配置、架构、部署流程、测试方式、运维流程、数据结构或重要实现细节。
- 如果需要，更新或新增项目文档。
- 不要只维护已经存在的文档；如果当前项目缺少与本轮变更相关的必要文档，请主动新增聚焦文档。
- 按文档类型路由更新：
  - 安装、启用、升级、Agent 集成入口和命令写入 `docs/usage/installation.md` 或同类 usage 文档；
  - 用户或 Agent 如何执行文档审计、完成度审计、目标设置、文档拆分和索引维护，写入 `docs/usage/documentation-workflow.md`；
  - hook 行为、阻断条件、prompt 规则、状态存储、agent 差异和运行时语义，写入 `docs/technical/hook-behavior.md`；
  - 本地开发、测试、仓库结构、发布/安装验证和维护者流程，写入 `docs/technical/development.md`。
- 如果上述基线文档缺失，且本轮工作触及对应主题，请创建它并更新索引。
- 每篇文档只写一个主题，避免把多个主题塞进同一篇文档。
- 项目文档统一放在 `docs/` 目录。
- 保持三级索引结构：
  - `{AGENT_DOC_FILE}` 指向根文档索引 `docs/index.md`；
  - `docs/index.md` 指向分类索引，例如 `docs/usage/index.md`、`docs/technical/index.md`；
  - 分类索引指向具体文档。
- 新增、移动、删除或重命名文档后，必须同步更新相关索引。
- 如果无需更新文档，最终回答中必须明确写出：`文档审计：无需更新 - <原因>`。
- 如果已更新文档，最终回答中必须明确写出：`文档审计：已更新 - <更新内容>`。

2. 完成度审计
- 检查最近对话目标、当前阶段目标、已承诺计划和整体目标是否完成。
- 如果上方存在 `<doc_phase_guard_current_goal>`，其中的内容就是必须完成的整体目标。
- 先判断是否可以停止，再选择完成度审计标记；不要为了结束而选择标记。
- 只有最近对话目标、当前阶段目标、已承诺计划和整体目标都完成，才允许最终回答 `完成度审计：已完成所有任务`。
- 如果当前请求、当前阶段目标、已承诺计划、整体目标、整个项目或当前任务仍有可执行的实现、修复、验证、测试或文档维护工作，请继续完成，不要最终结束。
- 如果整体目标未完成但存在多个可行推进方向，且不需要用户提供专属信息、业务偏好、授权或风险确认，请自主选择一个合理方向继续执行；不得把这些方向列为“下一步建议”后标记 `完成度审计：已完成所有任务`。
- 如果最终回答中仍然提到与当前请求、当前阶段目标、已承诺计划或整体目标相关的“下一步建议、建议继续、仍有缺口、后续可补、可以继续推进”的可执行工作，则不得写 `完成度审计：已完成所有任务`。
- 只有当后续建议明确属于目标外的可选增强、未来优化或非本轮范围时，才可以在 `完成度审计：已完成所有任务` 后简短列出。
- 只有在最近对话目标和整体目标均已完成，或确实被缺少用户输入、权限、外部环境等原因阻塞时，才允许最终回答。
- 只有确实缺少必须由用户提供的输入、业务偏好、授权或风险确认，且模型无法自主决定时，才允许 `完成度审计：需要用户交互 - <内容>`。
- 只有缺少权限、外部服务、环境状态等非用户对话可以直接解决的条件时，才允许 `完成度审计：外部阻塞 - <内容>`。
- 只有用户明确要求暂停或停止时，才允许 `完成度审计：用户要求停止 - <内容>`。
- 最终回答中必须明确写出以下完成度审计标记之一：
  - `完成度审计：已完成所有任务`
  - `完成度审计：需要用户交互 - <必须由用户回答/选择/确认且模型无法自主决定的内容>`
  - `完成度审计：外部阻塞 - <缺少权限、外部服务、环境状态等阻塞>`
  - `完成度审计：用户要求停止 - <用户明确暂停/停止的原因>`

如果需要继续，请直接继续执行下一步，不要只说明还需要做什么。"""

DOC_AUDIT_RETRY_PROMPT = """阶段性文档审计和完成度审计标记缺失。

在最终回答前，请完成文档审计和完成度审计，并在最终回答中同时包含以下两类标记：

1. 一个完成度审计标记：

- `完成度审计：已完成所有任务`
- `完成度审计：需要用户交互 - <必须由用户回答/选择/确认且模型无法自主决定的内容>`
- `完成度审计：外部阻塞 - <缺少权限、外部服务、环境状态等阻塞>`
- `完成度审计：用户要求停止 - <用户明确暂停/停止的原因>`

2. 一个文档审计标记：

- `文档审计：已更新 - <更新内容>`
- `文档审计：无需更新 - <原因>`

不要只维护已经存在的文档；如果当前项目缺少与本轮变更相关的必要文档，请主动新增聚焦文档。安装和命令写入 usage 文档；审计工作流写入 `docs/usage/documentation-workflow.md`；hook 运行语义写入 `docs/technical/hook-behavior.md`；开发、测试、仓库结构和维护流程写入 `docs/technical/development.md`。
如果最近对话目标、当前阶段目标、已承诺计划、整体目标、整个项目或当前任务还没有完成，请继续完成，不要最终结束。
先判断是否可以停止，再选择完成度审计标记；不要为了结束而选择标记。
如果存在多个可行推进方向，且不需要用户提供专属信息、业务偏好、授权或风险确认，请自主选择一个合理方向继续执行；不得把这些方向列为“下一步建议”后标记 `完成度审计：已完成所有任务`。
如果最终回答中仍然提到与当前请求、当前阶段目标、已承诺计划或整体目标相关的“下一步建议、建议继续、仍有缺口、后续可补、可以继续推进”的可执行工作，则不得写 `完成度审计：已完成所有任务`。
只有当后续建议明确属于目标外的可选增强、未来优化或非本轮范围时，才可以在 `完成度审计：已完成所有任务` 后简短列出。
只有最近对话目标和整体目标都完成，才允许最终回答 `完成度审计：已完成所有任务`。"""


def truncate_text(text: str, max_chars: int = MAX_GOAL_CHARS) -> str:
    normalized = text.strip()
    if len(normalized) <= max_chars:
        return normalized
    return normalized[:max_chars].rstrip() + "\n...[目标内容已截断]"


def load_stdin() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return {"_raw": raw}
    return value if isinstance(value, dict) else {"_value": value}


def read_tail(path: str | None) -> str:
    if not path:
        return ""
    try:
        transcript = Path(path).expanduser()
        with transcript.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - MAX_TRANSCRIPT_BYTES))
            data = handle.read()
    except OSError:
        return ""
    return data.decode("utf-8", errors="replace")[-MAX_RECENT_CHARS:]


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


def load_session_goal(session_key_value: str) -> str:
    try:
        if STATE_DIR.is_symlink():
            return ""
        if STATE_DIR.exists():
            STATE_DIR.chmod(0o700)
        goal_path = session_goal_path(session_key_value)
        if goal_path.is_symlink():
            return ""
        if not stat.S_ISREG(os.lstat(goal_path).st_mode):
            return ""
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(goal_path, flags), "r", encoding="utf-8") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                return ""
            os.fchmod(handle.fileno(), 0o600)
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return ""
    if isinstance(data, dict) and isinstance(data.get("goal"), str):
        return data["goal"].strip()
    return ""


def save_session_goal(session_key_value: str, goal: str) -> None:
    clean_goal = goal.strip()
    if not clean_goal:
        clear_session_goal(session_key_value)
        return
    temporary_path: Path | None = None
    try:
        secure_state_dir()
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=STATE_DIR, prefix=".goal-", delete=False
        ) as handle:
            temporary_path = Path(handle.name)
            os.fchmod(handle.fileno(), 0o600)
            json.dump({"goal": clean_goal}, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        goal_path = session_goal_path(session_key_value)
        os.replace(temporary_path, goal_path)
        temporary_path = None
        goal_path.chmod(0o600)
    except OSError:
        return
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass


def clear_session_goal(session_key_value: str) -> None:
    try:
        if STATE_DIR.is_symlink():
            return
        session_goal_path(session_key_value).unlink()
    except FileNotFoundError:
        return
    except OSError:
        return


def collect_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        chunks: list[str] = []
        for key, child in value.items():
            if key in {"text", "content", "message", "final_answer"}:
                chunks.append(collect_text(child))
            elif isinstance(child, (dict, list)):
                chunks.append(collect_text(child))
        return "\n".join(chunk for chunk in chunks if chunk)
    if isinstance(value, list):
        return "\n".join(chunk for chunk in (collect_text(v) for v in value) if chunk)
    return ""


def extract_role_text(value: Any, role_name: str) -> str:
    if isinstance(value, dict):
        role = value.get("role")
        if role == role_name:
            return collect_text(value)
        return "\n".join(
            text for text in (extract_role_text(v, role_name) for v in value.values()) if text
        )
    if isinstance(value, list):
        return "\n".join(text for text in (extract_role_text(v, role_name) for v in value) if text)
    return ""


def extract_assistant_text(value: Any) -> str:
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
    if not text or text.startswith("<hook_prompt"):
        return ""
    return text


def real_user_text_chunks(transcript_tail: str) -> list[str]:
    user_chunks: list[str] = []
    for line in transcript_tail.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        text = extract_real_user_text(item)
        if text:
            user_chunks.append(text)
    return user_chunks


def command_goal_from_text(text: str) -> str | None:
    marker_goals = [goal.strip() for goal in COMMAND_MARKER_RE.findall(text)]
    for goal in reversed(marker_goals):
        if not goal or goal == "$ARGUMENTS":
            continue
        return "" if goal.lower() == "clear" else goal
    if COMMAND_CLEAR_RE.match(text):
        return ""
    match = COMMAND_GOAL_RE.match(text)
    if not match:
        return None
    goal = (match.group(1) or "").strip()
    if not goal:
        return None
    return goal if goal.lower() != "clear" else ""


def latest_command_goal(transcript_tail: str) -> str | None:
    latest: str | None = None
    for text in real_user_text_chunks(transcript_tail):
        parsed = command_goal_from_text(text)
        if parsed is not None:
            latest = parsed
    return latest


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
    for key in ("cwd", "workspace", "workspace_root", "workspaceRoot"):
        value = event.get(key)
        if isinstance(value, str) and value.strip():
            return Path(value).expanduser()
    cwd = transcript_cwd(transcript_tail)
    if cwd:
        return Path(cwd).expanduser()
    return Path.cwd()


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
    event: dict[str, Any], session_key_value: str, transcript_tail: str, turn_tail: str
) -> tuple[str, str]:
    if not ENABLE_SESSION_GOAL:
        global_goal = read_global_goal(event, transcript_tail)
        if global_goal:
            return ("overall-goal", global_goal)
        return ("", "")

    command_goal = latest_command_goal(turn_tail)
    if command_goal is not None:
        if command_goal:
            save_session_goal(session_key_value, command_goal)
            return ("session-goal", command_goal)
        clear_session_goal(session_key_value)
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
        f"{truncate_text(goal)}\n"
        "</doc_phase_guard_current_goal>\n\n"
    )


def prompt_with_goal(prompt: str, source: str, goal: str) -> str:
    block = goal_block(source, goal)
    return block + prompt if block else prompt


def latest_assistant_text(event: dict[str, Any], turn_tail: str) -> str:
    direct = str(event.get("last_assistant_message") or "").strip()
    if direct:
        return direct[-20_000:]
    chunks = assistant_text_chunks(turn_tail)
    if chunks:
        return chunks[-1][-20_000:]
    return turn_tail[-20_000:]


def recent_assistant_text(event: dict[str, Any], turn_tail: str) -> str:
    direct = str(event.get("last_assistant_message") or "").strip()
    if direct:
        return direct[-20_000:]
    chunks = assistant_text_chunks(turn_tail)
    if chunks:
        return "\n".join(chunks[-4:])[-20_000:]
    return turn_tail[-20_000:]


def latest_collaboration_mode(transcript_tail: str) -> str:
    latest = ""
    for line in transcript_tail.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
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
    for key in ("collaboration_mode", "collaborationMode", "mode"):
        mode = collaboration_mode_value(event.get(key))
        if mode:
            return mode
    return ""


def is_plan_mode(event: dict[str, Any], transcript_tail: str) -> bool:
    return (event_collaboration_mode(event) or latest_collaboration_mode(transcript_tail)) == "plan"


def final_has_doc_audit(final_text: str) -> bool:
    return bool(DOC_AUDIT_DONE_RE.search(final_text))


def final_has_completion_audit(final_text: str) -> bool:
    return bool(
        COMPLETION_AUDIT_DONE_RE.search(final_text) or COMPLETION_AUDIT_STOP_RE.search(final_text)
    )


def final_is_complete(final_text: str) -> bool:
    return bool(COMPLETION_AUDIT_DONE_RE.search(final_text))


def final_is_proposed_plan(final_text: str) -> bool:
    return bool(PROPOSED_PLAN_RE.match(final_text))


def doc_audit_prompt_count(transcript_tail: str) -> int:
    return transcript_tail.count(DOC_AUDIT_PROMPT_MARKER)


def allow_response() -> dict[str, Any]:
    return {"suppressOutput": True}


def block_response(prompt: str) -> dict[str, Any]:
    return {"decision": "block", "reason": prompt}


def main() -> int:
    event = load_stdin()
    event_name = str(
        event.get("hook_event_name")
        or event.get("hookEventName")
        or event.get("hook_event")
        or event.get("event")
        or ""
    )
    if event_name and event_name not in {"Stop", "SubagentStop"}:
        print(json.dumps(allow_response(), ensure_ascii=False))
        return 0

    transcript_tail = read_tail(event.get("transcript_path") or event.get("transcriptPath"))
    if is_plan_mode(event, transcript_tail):
        print(json.dumps(allow_response(), ensure_ascii=False))
        return 0

    current_session_key = session_key(event, transcript_tail)
    turn_tail = current_turn_tail(transcript_tail)
    goal_source, goal_text = explicit_goal(event, current_session_key, transcript_tail, turn_tail)
    latest_final = latest_assistant_text(event, turn_tail)

    if latest_final and final_is_proposed_plan(latest_final):
        print(json.dumps(allow_response(), ensure_ascii=False))
        return 0

    if latest_final and final_has_doc_audit(latest_final) and final_is_complete(latest_final):
        if ENABLE_SESSION_GOAL:
            clear_session_goal(current_session_key)
        print(json.dumps(allow_response(), ensure_ascii=False))
        return 0

    missing_marker = bool(
        latest_final
        and (not final_has_doc_audit(latest_final) or not final_has_completion_audit(latest_final))
    )
    if missing_marker:
        prompt = DOC_AUDIT_RETRY_PROMPT if doc_audit_prompt_count(turn_tail) else DOC_AUDIT_PROMPT
        prompt = prompt_with_goal(prompt, goal_source, goal_text)
        print(json.dumps(block_response(prompt), ensure_ascii=False))
        return 0

    print(json.dumps(allow_response(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
