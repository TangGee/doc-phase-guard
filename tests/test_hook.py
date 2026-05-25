#!/usr/bin/env python3
"""Basic fixture tests for Doc Phase Guard."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "src" / "doc_phase_guard_hook.py"


def write_jsonl(lines: list[dict]) -> Path:
    handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False)
    with handle:
        for line in lines:
            handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    return Path(handle.name)


def run_hook(transcript: Path) -> dict:
    event = {"hook_event_name": "Stop", "transcript_path": str(transcript)}
    proc = subprocess.run(
        ["python3", str(HOOK)],
        input=json.dumps(event),
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(proc.stdout)


def run_hook_event(event: dict) -> dict:
    proc = subprocess.run(
        ["python3", str(HOOK)],
        input=json.dumps(event),
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(proc.stdout)


def msg(role: str, text: str) -> dict:
    return {
        "type": "response_item",
        "payload": {
            "type": "message",
            "role": role,
            "content": [{"type": "output_text" if role == "assistant" else "input_text", "text": text}],
        },
    }


def tool_call() -> dict:
    return {
        "type": "response_item",
        "payload": {"type": "function_call", "name": "exec_command", "arguments": "{}", "call_id": "c1"},
    }


def turn_context(mode: str) -> dict:
    return {
        "type": "turn_context",
        "payload": {"collaboration_mode": {"mode": mode}},
    }


def main() -> int:
    missing = write_jsonl([msg("user", "实现功能"), tool_call(), msg("assistant", "已完成。")])
    missing_result = run_hook(missing)
    assert missing_result["decision"] == "block"
    assert "systemMessage" not in missing_result
    assert "the final response is missing" not in missing_result["reason"]
    assert missing_result["reason"] == "doc-phase-guard 阻止停止，需要检查文档和完成情况。"

    docs_only = write_jsonl(
        [
            msg("user", "实现功能"),
            tool_call(),
            msg("assistant", "已完成。\n\n文档审计：无需更新 - 只是内部测试。"),
        ]
    )
    assert run_hook(docs_only)["decision"] == "block"

    complete = write_jsonl(
        [
            msg("user", "实现功能"),
            tool_call(),
            msg(
                "assistant",
                "已完成。\n\n"
                "完成度审计：已完成所有任务\n\n"
                "文档审计：无需更新 - 只是内部测试。",
            ),
        ]
    )
    assert run_hook(complete)["suppressOutput"] is True

    needs_user = write_jsonl(
        [
            msg("user", "部署到生产环境"),
            tool_call(),
            msg(
                "assistant",
                "需要选择目标环境。\n\n"
                "完成度审计：需要用户交互 - 需要用户确认部署到 staging 还是 production。\n\n"
                "文档审计：无需更新 - 未形成仓库变更。",
            ),
        ]
    )
    assert run_hook(needs_user)["suppressOutput"] is True

    external_blocked = write_jsonl(
        [
            msg("user", "部署到生产环境"),
            tool_call(),
            msg(
                "assistant",
                "无法继续。\n\n"
                "完成度审计：外部阻塞 - 缺少生产环境权限。\n\n"
                "文档审计：无需更新 - 未形成仓库变更。",
            ),
        ]
    )
    assert run_hook(external_blocked)["suppressOutput"] is True

    user_stopped = write_jsonl(
        [
            msg("user", "先停一下"),
            tool_call(),
            msg(
                "assistant",
                "已暂停。\n\n"
                "完成度审计：用户要求停止 - 用户明确要求先停一下。\n\n"
                "文档审计：无需更新 - 未形成仓库变更。",
            ),
        ]
    )
    assert run_hook(user_stopped)["suppressOutput"] is True

    semantic_gap_without_marker = write_jsonl(
        [
            msg("user", "继续完成所有产品化缺口"),
            tool_call(),
            msg(
                "assistant",
                "已提交。\n\n"
                "剩余主要缺口还是较大的产品化部分：真正客户端原生 UI 渲染、OAuth、远程 share/publish。\n\n"
                "文档审计：已更新 - README 已同步新增能力。",
            ),
        ]
    )
    assert run_hook(semantic_gap_without_marker)["decision"] == "block"

    plan_mode = write_jsonl(
        [
            turn_context("plan"),
            msg("user", "只计划一下"),
            msg("assistant", "<proposed_plan>\n计划内容\n</proposed_plan>"),
        ]
    )
    assert run_hook(plan_mode)["suppressOutput"] is True

    assert run_hook_event({"hook_event_name": "Stop", "collaboration_mode": {"mode": "plan"}})[
        "suppressOutput"
    ] is True

    pure_qa_without_markers = write_jsonl(
        [msg("user", "解释 hook"), msg("assistant", "hook 是生命周期回调。")]
    )
    assert run_hook(pure_qa_without_markers)["decision"] == "block"

    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
