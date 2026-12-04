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
AUDIT_POLICY_VERSION = 5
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

def load_messages() -> tuple[str, dict[str, str]]:
    runtime = Path(__file__).resolve().parent
    configured = "en"
    config = runtime / "guard-config.json"
    if config.exists():
        configured = json.loads(config.read_text(encoding="utf-8"))["language"]
    language = os.environ.get("DOC_PHASE_GUARD_LANGUAGE", configured)
    if language not in {"en", "zh"}:
        raise ValueError("DOC_PHASE_GUARD_LANGUAGE must be en or zh")
    messages = json.loads((runtime / "prompts" / f"{language}.json").read_text(encoding="utf-8"))
    return language, {
        key: value.replace("{AGENT_DOC_FILE}", AGENT_DOC_FILE).replace("{GOAL_FILE}", GLOBAL_GOAL_FILE)
        for key, value in messages.items()
    }


LANGUAGE, MESSAGES = load_messages()
SESSION_START_PROMPT = MESSAGES["startup_intro"] + "\n\n" + MESSAGES["rules"]
AUDIT_INSTRUCTIONS = MESSAGES["audit_checklist"] + "\n\n" + MESSAGES["declarations"]
DOC_AUDIT_PROMPT = MESSAGES["stop"] + "\n\n" + AUDIT_INSTRUCTIONS
DOC_AUDIT_RETRY_PROMPT = MESSAGES["retry"] + "\n\n" + AUDIT_INSTRUCTIONS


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
    if isinstance(value, dict) and value.get("isMeta") and text.startswith("Stop hook feedback:"):
        return ""
    if not text or text.startswith((
        MESSAGES["stop"], MESSAGES["retry"], MESSAGES["pending_docs"],
        'Current goal reminder:\n<doc_phase_guard_current_goal source="',
        "Before the final answer, audit documentation, completion, and tests independently.",
        "The documentation, completion, and test audits still lack valid, consistent conclusions.",
        "Documentation review deferred in Plan Mode remains pending.",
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
        MESSAGES["goal_intro"] + "\n"
        + f'<doc_phase_guard_current_goal source="{source}">\n'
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
        line = normalize_declaration(line)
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


def normalize_declaration(line: str) -> str:
    aliases = {
        "Completion audit": ("完成度审计", {
            "Completed all tasks": "已完成所有任务", "Needs user input": "需要用户交互",
            "Externally blocked": "外部阻塞", "Stopped by user": "用户要求停止",
        }),
        "Documentation audit": ("文档审计", {
            "Updated": "已更新", "No update needed": "无需更新",
        }),
        "Test audit": ("测试审计", {
            "Reviewed": "已核查", "No update needed": "无需更新", "Incomplete": "未完成",
        }),
    }
    for name, (canonical, statuses) in aliases.items():
        match = re.match(re.escape(name) + r"[ \t]*[:：][ \t]*(.*)$", line)
        if not match:
            continue
        value = match.group(1)
        for english, chinese in statuses.items():
            value, count = re.subn(r"^" + re.escape(english) + r"(?=$|[ \t:：.。-])", chinese, value, count=1)
            if count:
                break
        return canonical + "：" + value
    return line


def final_is_proposed_plan(final_text: str) -> bool:
    return bool(PROPOSED_PLAN_RE.match(final_text))


def allow_response() -> dict[str, Any]:
    return {"suppressOutput": True}


def block_response(prompt: str) -> dict[str, Any]:
    return {"decision": "block", "reason": prompt}


def audit_unavailable(message: str) -> dict[str, Any]:
    return {"systemMessage": message + MESSAGES["unavailable_suffix"]}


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
            return audit_unavailable(MESSAGES["save_plan_error"])
        return allow_response()

    request_id = next(
        (identity for identity, item in reversed(records) if extract_real_user_text(item)),
        str(event.get("turn_id") or event.get("turnId") or state.get("request_id", "unknown-turn")),
    )
    if agent in {"dsh", "antigravity"}:
        request_id = str(event.get("request_id") or request_id)
    scope = hashlib.sha256(
        json.dumps([AUDIT_POLICY_VERSION, LANGUAGE, request_id, goal_source, goal_text], ensure_ascii=False).encode()
    ).hexdigest()
    same_scope = state.get("scope") == scope
    attempts = state.get("attempts", 0) if same_scope else 0
    if not isinstance(attempts, int) or attempts < 0:
        attempts = 0
    answer_id = next(
        (identity for identity, item in reversed(records) if extract_assistant_text(item)), ""
    )
    if agent in {"dsh", "antigravity"}:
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
        return audit_unavailable(MESSAGES["limit_error"])
    prompt = DOC_AUDIT_RETRY_PROMPT if attempts else DOC_AUDIT_PROMPT
    if state.get("pending_plan_docs"):
        prompt = MESSAGES["pending_docs"] + "\n\n" + prompt
    if state.get("pending_plan_tests"):
        prompt += "\n\n" + MESSAGES["pending_tests"]
    state.update({
        "scope": scope, "request_id": request_id, "attempts": attempts + 1,
        "answer_id": answer_id, "final_digest": final_digest, "status": "pending",
    })
    if not save_state(audit_key, state):
        return audit_unavailable(MESSAGES["save_error"])
    return block_response(prompt_with_goal(prompt, goal_source, goal_text))


def main() -> int:
    print(json.dumps(handle_event(load_stdin()), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
