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

DOC_AUDIT_DONE_RE = re.compile(r"文档审计\s*[:：]\s*(?:已更新|无需更新)\s*[-:：]")
COMPLETION_AUDIT_DONE_RE = re.compile(
    r"完成度审计\s*[:：]\s*已完成所有任务(?:\s|[。.!！?？]|$)"
)
COMPLETION_AUDIT_STOP_RE = re.compile(
    r"完成度审计\s*[:：]\s*(?:需要用户交互|外部阻塞|用户要求停止)\s*[-:：]\s*\S"
)

AUDIT_GATE_PROMPT = "doc-phase-guard 阻止停止，需要检查文档和完成情况。"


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

    turn_tail = current_turn_tail(transcript_tail)
    latest_final = latest_assistant_text(event, turn_tail)

    missing_marker = bool(
        latest_final
        and (not final_has_doc_audit(latest_final) or not final_has_completion_audit(latest_final))
    )
    if missing_marker:
        print(json.dumps(block_response(AUDIT_GATE_PROMPT), ensure_ascii=False))
        return 0

    print(json.dumps(allow_response(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
