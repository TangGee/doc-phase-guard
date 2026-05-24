#!/usr/bin/env python3
"""Stop hook for phase documentation and completion audits."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any


MAX_TRANSCRIPT_BYTES = 600_000
MAX_RECENT_CHARS = 120_000
MAX_DOC_AUDIT_BLOCKS = int(os.environ.get("DOC_PHASE_GUARD_MAX_BLOCKS", "2"))

DOC_AUDIT_PROMPT_MARKER = "阶段性文档审计和完成度审计"
DOC_AUDIT_DONE_RE = re.compile(r"文档审计\s*[:：]\s*(?:已更新|无需更新)\s*[-:：]")

UNFINISHED_STATUS_RE = re.compile(
    r'"status"\s*:\s*"(?:pending|in_progress)"|'
    r"\bstatus[=:]\s*(?:pending|in_progress)\b|"
    r"\[(?:\s|x|-)*\]\s+.*\b(?:pending|in_progress)\b",
    re.IGNORECASE,
)

FINAL_UNFINISHED_RE = re.compile(
    r"\b("
    r"not (?:done|complete|finished)|"
    r"unfinished|"
    r"incomplete|"
    r"still need(?:s)?|"
    r"remaining|"
    r"pending|"
    r"todo|"
    r"blocked|"
    r"could not|"
    r"was not able|"
    r"unable to|"
    r"did not (?:run|finish|complete)|"
    r"need(?:s)? (?:to )?(?:run|verify|test|fix|implement)"
    r")\b",
    re.IGNORECASE,
)

CHINESE_UNFINISHED_RE = re.compile(
    r"(还没有|尚未|未完成|没完成|没有完成|待完成|仍需|还需要|无法|不能|未能|没有运行|未验证|待验证)"
)

FINAL_BLOCKED_RE = re.compile(
    r"\b("
    r"blocked|"
    r"cannot continue|"
    r"can't continue|"
    r"need(?:s)? (?:user|external|permission|approval|input)|"
    r"requires? (?:user|external|permission|approval|input)|"
    r"missing (?:input|permission|dependency)|"
    r"sandbox|permission|approval"
    r")\b",
    re.IGNORECASE,
)

CHINESE_BLOCKED_RE = re.compile(
    r"(阻塞|无法继续|不能继续|需要用户|需要外部|需要权限|需要批准|缺少输入|缺少权限|沙箱|权限)"
)

DOC_AUDIT_PROMPT = """在最终回答前，先执行一次阶段性文档审计和完成度审计。

请基于本轮实际工作、文件变更、用户最新请求和当前计划判断：

1. 文档审计
- 检查本阶段是否改变了用户使用方式、使用说明、命令、API、配置、架构、部署流程、测试方式、运维流程、数据结构或重要实现细节。
- 如果需要，更新或新增项目文档。
- 每篇文档只写一个主题，避免把多个主题塞进同一篇文档。
- 项目文档统一放在 `docs/` 目录。
- 保持三级索引结构：
  - `AGENTS.md` 指向根文档索引 `docs/index.md`；
  - `docs/index.md` 指向分类索引，例如 `docs/usage/index.md`、`docs/technical/index.md`；
  - 分类索引指向具体文档。
- 新增、移动、删除或重命名文档后，必须同步更新相关索引。
- 如果无需更新文档，最终回答中必须明确写出：`文档审计：无需更新 - <原因>`。
- 如果已更新文档，最终回答中必须明确写出：`文档审计：已更新 - <更新内容>`。

2. 完成度审计
- 检查当前用户请求、当前阶段目标和你已经承诺的计划是否完成。
- 如果用户明确要求完成整个项目，则检查整个项目是否仍有可继续推进的未完成事项。
- 如果整个项目或当前任务还没有完成，请继续完成，不要最终结束。
- 如果还有可执行的实现、修复、验证、测试或文档维护工作，请继续完成，不要最终结束。
- 只有在当前请求/阶段目标已完成，或确实被缺少用户输入、权限、外部环境等原因阻塞时，才允许最终回答。

如果需要继续，请直接继续执行下一步，不要只说明还需要做什么。"""

DOC_AUDIT_RETRY_PROMPT = """阶段性文档审计和完成度审计标记缺失。

在最终回答前，请完成文档审计和完成度审计，并在最终回答中明确包含以下两种标记之一：

- `文档审计：已更新 - <更新内容>`
- `文档审计：无需更新 - <原因>`

如果当前用户请求、当前阶段目标、已承诺计划、整个项目或当前任务还没有完成，请继续完成，不要最终结束。"""

KEEP_WORKING_PROMPT = (
    "Keep working. Before ending the turn, inspect the current task state, update the plan, "
    "finish any pending or in-progress items that are still actionable, run focused "
    "verification when feasible, and only stop when the task is complete or genuinely "
    "blocked. If blocked, state the exact blocker and what user input or external change is "
    "required."
)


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


def latest_structured_plan_unfinished(transcript_tail: str) -> bool | None:
    latest: bool | None = None
    for line in transcript_tail.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        state = structured_plan_unfinished(item)
        if state is not None:
            latest = state
    return latest


def structured_plan_unfinished(value: Any) -> bool | None:
    if isinstance(value, dict):
        if value.get("type") == "todo_list" and isinstance(value.get("items"), list):
            return any(todo_item_unfinished(item) for item in value["items"])
        payload = value.get("payload")
        if isinstance(payload, dict):
            item = payload.get("item")
            if isinstance(item, dict) and item.get("type") == "todo_list":
                items = item.get("items")
                if isinstance(items, list):
                    return any(todo_item_unfinished(entry) for entry in items)
            plan = payload.get("plan")
            if isinstance(plan, list):
                return any(plan_item_unfinished(entry) for entry in plan)
        for child in value.values():
            state = structured_plan_unfinished(child)
            if state is not None:
                return state
    elif isinstance(value, list):
        for child in value:
            state = structured_plan_unfinished(child)
            if state is not None:
                return state
    return None


def todo_item_unfinished(value: Any) -> bool:
    return isinstance(value, dict) and value.get("completed") is False


def plan_item_unfinished(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    return str(value.get("status") or "").lower() in {"pending", "in_progress"}


def has_active_plan(transcript_tail: str) -> bool:
    structured = latest_structured_plan_unfinished(transcript_tail)
    if structured is not None:
        return structured
    return bool(UNFINISHED_STATUS_RE.search(transcript_tail[-80_000:]))


def contains_task_activity(value: Any) -> bool:
    if isinstance(value, dict):
        item_type = value.get("type")
        if item_type in {"function_call", "function_call_output", "todo_list", "tool_use"}:
            return True
        if "call_id" in value or "tool_call_id" in value or "tool_name" in value:
            return True
        payload = value.get("payload")
        if isinstance(payload, dict):
            payload_type = payload.get("type")
            if payload_type in {"function_call", "function_call_output", "todo_list", "tool_use"}:
                return True
            if isinstance(payload.get("plan"), list):
                return True
            item = payload.get("item")
            if isinstance(item, dict) and item.get("type") == "todo_list":
                return True
        return any(contains_task_activity(child) for child in value.values())
    if isinstance(value, list):
        return any(contains_task_activity(child) for child in value)
    return False


def has_task_activity(transcript_tail: str) -> bool:
    for line in transcript_tail.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if contains_task_activity(item):
            return True
    return False


def final_has_doc_audit(final_text: str) -> bool:
    return bool(DOC_AUDIT_DONE_RE.search(final_text))


def final_mentions_unfinished(final_text: str) -> bool:
    return bool(FINAL_UNFINISHED_RE.search(final_text) or CHINESE_UNFINISHED_RE.search(final_text))


def final_mentions_blocked(final_text: str) -> bool:
    return bool(FINAL_BLOCKED_RE.search(final_text) or CHINESE_BLOCKED_RE.search(final_text))


def doc_audit_prompt_count(transcript_tail: str) -> int:
    return transcript_tail.count(DOC_AUDIT_PROMPT_MARKER)


def allow_response() -> dict[str, Any]:
    return {"suppressOutput": True}


def block_response(reason: str, prompt: str) -> dict[str, Any]:
    return {"decision": "block", "reason": prompt, "systemMessage": reason}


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
    turn_tail = current_turn_tail(transcript_tail)
    latest_final = latest_assistant_text(event, turn_tail)
    final_text = recent_assistant_text(event, turn_tail)

    if latest_final and has_task_activity(turn_tail) and not final_has_doc_audit(latest_final):
        prompt_count = doc_audit_prompt_count(turn_tail)
        if prompt_count < MAX_DOC_AUDIT_BLOCKS:
            prompt = DOC_AUDIT_PROMPT if prompt_count == 0 else DOC_AUDIT_RETRY_PROMPT
            print(
                json.dumps(
                    block_response("the final response is missing a documentation audit marker", prompt),
                    ensure_ascii=False,
                )
            )
            return 0

    blocked_final = final_mentions_blocked(final_text)
    reasons: list[str] = []
    if has_active_plan(turn_tail) and not blocked_final:
        reasons.append("the task plan still contains pending or in_progress items")
    if final_mentions_unfinished(final_text) and not blocked_final:
        reasons.append("the final response says work is still unfinished, unverified, or blocked")
    if reasons:
        print(json.dumps(block_response("; ".join(reasons), KEEP_WORKING_PROMPT), ensure_ascii=False))
        return 0

    print(json.dumps(allow_response(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
