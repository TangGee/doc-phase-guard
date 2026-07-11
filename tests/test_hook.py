#!/usr/bin/env python3
"""Basic fixture tests for Doc Phase Guard."""

from __future__ import annotations

import hashlib
import json
import os
import stat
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


def run_hook(transcript: Path, *, cwd: Path | None = None, state_dir: Path | None = None) -> dict:
    event = {"hook_event_name": "Stop", "transcript_path": str(transcript)}
    if cwd is not None:
        event["cwd"] = str(cwd)
    return run_hook_event(event, state_dir=state_dir)


def run_claude_hook(
    transcript: Path, *, cwd: Path | None = None, state_dir: Path | None = None
) -> dict:
    event = {"hook_event_name": "Stop", "transcript_path": str(transcript)}
    if cwd is not None:
        event["cwd"] = str(cwd)
    return run_hook_event(event, state_dir=state_dir, enable_session_goal=True)


def run_hook_event(
    event: dict, *, state_dir: Path | None = None, enable_session_goal: bool = False
) -> dict:
    env = os.environ.copy()
    if state_dir is not None:
        env["DOC_PHASE_GUARD_STATE_DIR"] = str(state_dir)
    if enable_session_goal:
        env["DOC_PHASE_GUARD_ENABLE_SESSION_GOAL"] = "1"
        env["DOC_PHASE_GUARD_AGENT_DOC_FILE"] = "CLAUDE.md"
    else:
        env.pop("DOC_PHASE_GUARD_ENABLE_SESSION_GOAL", None)
        env.pop("DOC_PHASE_GUARD_AGENT_DOC_FILE", None)
    proc = subprocess.run(
        ["python3", str(HOOK)],
        input=json.dumps(event),
        text=True,
        capture_output=True,
        check=True,
        env=env,
        timeout=5,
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


def session_meta(session_id: str) -> dict:
    return {
        "type": "session_meta",
        "payload": {"id": session_id, "cwd": "/tmp/doc-phase-guard-test"},
    }


def session_meta_with_cwd(session_id: str, cwd: Path) -> dict:
    return {
        "type": "session_meta",
        "payload": {"id": session_id, "cwd": str(cwd)},
    }


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        state_dir = tmp_path / "state"
        workspace = tmp_path / "workspace"
        workspace.mkdir()

        missing = write_jsonl([msg("user", "实现功能"), tool_call(), msg("assistant", "已完成。")])
        missing_result = run_hook(missing, state_dir=state_dir, cwd=workspace)
        assert missing_result["decision"] == "block"
        assert "systemMessage" not in missing_result
        assert "最终目标提醒" not in missing_result["reason"]
        assert "在最终回答前，先执行一次阶段性文档审计和完成度审计。" in missing_result["reason"]
        assert "检查最近对话目标、当前阶段目标、已承诺计划和整体目标是否完成。" in missing_result["reason"]
        assert "先判断是否可以停止" in missing_result["reason"]
        assert "不得把这些方向列为“下一步建议”后标记" in missing_result["reason"]
        assert "下一步建议、建议继续、仍有缺口、后续可补、可以继续推进" in missing_result["reason"]
        assert "目标外的可选增强、未来优化或非本轮范围" in missing_result["reason"]
        assert "模型无法自主决定" in missing_result["reason"]
        assert "完成度审计：已完成所有任务" in missing_result["reason"]
        assert "文档审计：已更新 - <更新内容>" in missing_result["reason"]
        assert "不要只维护已经存在的文档" in missing_result["reason"]
        assert "docs/usage/documentation-workflow.md" in missing_result["reason"]
        assert "docs/technical/hook-behavior.md" in missing_result["reason"]
        assert "docs/technical/development.md" in missing_result["reason"]
        assert "`AGENTS.md` 指向根文档索引 `docs/index.md`" in missing_result["reason"]
        assert "`CLAUDE.md` 指向根文档索引 `docs/index.md`" not in missing_result["reason"]

        claude_missing_result = run_claude_hook(missing, state_dir=state_dir, cwd=workspace)
        assert claude_missing_result["decision"] == "block"
        assert "`CLAUDE.md` 指向根文档索引 `docs/index.md`" in claude_missing_result["reason"]
        assert "`AGENTS.md` 指向根文档索引 `docs/index.md`" not in claude_missing_result["reason"]

        retry = write_jsonl(
            [
                msg("user", "实现功能"),
                msg("user", "在最终回答前，先执行一次阶段性文档审计和完成度审计。"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        retry_result = run_hook(retry, state_dir=state_dir, cwd=workspace)
        assert retry_result["decision"] == "block"
        assert "最终目标提醒" not in retry_result["reason"]
        assert "阶段性文档审计和完成度审计标记缺失。" in retry_result["reason"]
        assert "同时包含以下两类标记" in retry_result["reason"]
        assert "先判断是否可以停止" in retry_result["reason"]
        assert "不得把这些方向列为“下一步建议”后标记" in retry_result["reason"]
        assert "下一步建议、建议继续、仍有缺口、后续可补、可以继续推进" in retry_result["reason"]
        assert "目标外的可选增强、未来优化或非本轮范围" in retry_result["reason"]
        assert "模型无法自主决定" in retry_result["reason"]
        assert "完成度审计：已完成所有任务" in retry_result["reason"]
        assert "文档审计：无需更新 - <原因>" in retry_result["reason"]
        assert "不要只维护已经存在的文档" in retry_result["reason"]
        assert "docs/usage/documentation-workflow.md" in retry_result["reason"]
        assert "docs/technical/hook-behavior.md" in retry_result["reason"]
        assert "docs/technical/development.md" in retry_result["reason"]

        global_goal = workspace / "AGENT_GOAL.md"
        global_goal.write_text("完成全局目标文件里的项目目标。\n", encoding="utf-8")
        global_goal_result = run_hook(missing, state_dir=state_dir, cwd=workspace)
        assert global_goal_result["decision"] == "block"
        assert "最终目标提醒" in global_goal_result["reason"]
        assert '<doc_phase_guard_current_goal source="overall-goal">' in global_goal_result["reason"]
        assert "</doc_phase_guard_current_goal>" in global_goal_result["reason"]
        assert "完成全局目标文件里的项目目标。" in global_goal_result["reason"]
        assert "只有最近对话目标、当前阶段目标、已承诺计划和整体目标都完成" in global_goal_result["reason"]

        global_goal_from_transcript = write_jsonl(
            [
                session_meta_with_cwd("session-cwd", workspace),
                msg("user", "实现功能"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        cwd_goal_result = run_hook(global_goal_from_transcript, state_dir=state_dir)
        assert '<doc_phase_guard_current_goal source="overall-goal">' in cwd_goal_result["reason"]
        assert "完成全局目标文件里的项目目标。" in cwd_goal_result["reason"]

        command_goal = write_jsonl(
            [
                session_meta("session-a"),
                msg("user", "/doc-phase-guard 完成会话级目标。"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        command_goal_result = run_hook(command_goal, state_dir=state_dir, cwd=workspace)
        assert command_goal_result["decision"] == "block"
        assert '<doc_phase_guard_current_goal source="overall-goal">' in command_goal_result["reason"]
        assert "完成会话级目标。" not in command_goal_result["reason"]

        claude_command_goal_result = run_claude_hook(
            command_goal, state_dir=state_dir, cwd=workspace
        )
        assert claude_command_goal_result["decision"] == "block"
        assert '<doc_phase_guard_current_goal source="session-goal">' in claude_command_goal_result["reason"]
        assert "</doc_phase_guard_current_goal>" in claude_command_goal_result["reason"]
        assert "完成会话级目标。" in claude_command_goal_result["reason"]
        assert "完成全局目标文件里的项目目标。" not in claude_command_goal_result["reason"]
        assert stat.S_IMODE(state_dir.stat().st_mode) == 0o700
        state_files = list(state_dir.glob("*.json"))
        assert len(state_files) == 1
        assert stat.S_IMODE(state_files[0].stat().st_mode) == 0o600

        state_dir.chmod(0o755)
        state_files[0].chmod(0o644)

        codex_resume_after_command = write_jsonl(
            [
                session_meta("session-a"),
                msg("user", "继续"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        codex_resume_after_command_result = run_hook(
            codex_resume_after_command, state_dir=state_dir, cwd=workspace
        )
        assert '<doc_phase_guard_current_goal source="overall-goal">' in codex_resume_after_command_result["reason"]
        assert "完成会话级目标。" not in codex_resume_after_command_result["reason"]

        claude_resume_after_command_result = run_claude_hook(
            codex_resume_after_command, state_dir=state_dir, cwd=workspace
        )
        assert '<doc_phase_guard_current_goal source="session-goal">' in claude_resume_after_command_result["reason"]
        assert "完成会话级目标。" in claude_resume_after_command_result["reason"]
        assert stat.S_IMODE(state_dir.stat().st_mode) == 0o700
        assert stat.S_IMODE(state_files[0].stat().st_mode) == 0o600

        symlink_goal = write_jsonl(
            [
                session_meta("session-symlink"),
                msg("user", "/doc-phase-guard 原始会话目标。"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        run_claude_hook(symlink_goal, state_dir=state_dir, cwd=workspace)
        symlink_state_file = next(
            path for path in state_dir.glob("*.json") if path not in state_files
        )
        outside_goal = tmp_path / "outside-goal.json"
        outside_goal.write_text('{"goal": "不应读取的外部目标。"}\n', encoding="utf-8")
        outside_goal.chmod(0o644)
        symlink_state_file.unlink()
        symlink_state_file.symlink_to(outside_goal)
        symlink_resume = write_jsonl(
            [
                session_meta("session-symlink"),
                msg("user", "继续"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        symlink_result = run_claude_hook(
            symlink_resume, state_dir=state_dir, cwd=workspace
        )
        assert '<doc_phase_guard_current_goal source="overall-goal">' in symlink_result["reason"]
        assert "不应读取的外部目标。" not in symlink_result["reason"]
        assert stat.S_IMODE(outside_goal.stat().st_mode) == 0o644

        fifo_session_id = "fifo-session"
        fifo_state_file = state_dir / (
            hashlib.sha256(fifo_session_id.encode()).hexdigest() + ".json"
        )
        os.mkfifo(fifo_state_file)
        fifo_resume = write_jsonl(
            [
                session_meta(fifo_session_id),
                msg("user", "继续"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        fifo_result = run_claude_hook(fifo_resume, state_dir=state_dir, cwd=workspace)
        assert '<doc_phase_guard_current_goal source="overall-goal">' in fifo_result["reason"]
        assert stat.S_ISFIFO(fifo_state_file.stat().st_mode)

        real_state_dir = tmp_path / "real-state"
        real_state_dir.mkdir()
        linked_state_dir = tmp_path / "linked-state"
        linked_state_dir.symlink_to(real_state_dir, target_is_directory=True)
        linked_session_id = "linked-session"
        linked_state_file = real_state_dir / (
            hashlib.sha256(linked_session_id.encode()).hexdigest() + ".json"
        )
        linked_state_file.write_text('{"goal": "必须保留。"}\n', encoding="utf-8")
        linked_clear = write_jsonl(
            [
                session_meta(linked_session_id),
                msg("user", "/doc-phase-guard clear"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        linked_result = run_claude_hook(
            linked_clear, state_dir=linked_state_dir, cwd=workspace
        )
        assert '<doc_phase_guard_current_goal source="overall-goal">' in linked_result["reason"]
        assert linked_state_file.is_file()

        clear_goal = write_jsonl(
            [
                session_meta("session-a"),
                msg("user", "/doc-phase-guard clear"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        clear_result = run_claude_hook(clear_goal, state_dir=state_dir, cwd=workspace)
        assert '<doc_phase_guard_current_goal source="overall-goal">' in clear_result["reason"]
        assert "完成会话级目标。" not in clear_result["reason"]

        plain_command_again = run_hook(command_goal, state_dir=state_dir, cwd=workspace)
        assert '<doc_phase_guard_current_goal source="overall-goal">' in plain_command_again["reason"]
        assert "完成会话级目标。" not in plain_command_again["reason"]

        claude_command_again = run_claude_hook(command_goal, state_dir=state_dir, cwd=workspace)
        assert '<doc_phase_guard_current_goal source="session-goal">' in claude_command_again["reason"]
        assert "完成会话级目标。" in claude_command_again["reason"]

        native_command_goal = write_jsonl(
            [
                session_meta("session-native"),
                msg(
                    "user",
                    "# Doc Phase Guard\n\n"
                    "DOC_PHASE_GUARD_SESSION_GOAL: 完成 native slash command 目标。\n",
                ),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        native_command_result = run_claude_hook(
            native_command_goal, state_dir=state_dir, cwd=workspace
        )
        assert native_command_result["decision"] == "block"
        assert '<doc_phase_guard_current_goal source="session-goal">' in native_command_result["reason"]
        assert "完成 native slash command 目标。" in native_command_result["reason"]
        assert "完成全局目标文件里的项目目标。" not in native_command_result["reason"]

        codex_native_command_result = run_hook(
            native_command_goal, state_dir=state_dir, cwd=workspace
        )
        assert '<doc_phase_guard_current_goal source="overall-goal">' in codex_native_command_result["reason"]
        assert "完成 native slash command 目标。" not in codex_native_command_result["reason"]

        native_command_resume = write_jsonl(
            [
                session_meta("session-native"),
                msg("user", "继续"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        native_command_resume_result = run_claude_hook(
            native_command_resume, state_dir=state_dir, cwd=workspace
        )
        assert '<doc_phase_guard_current_goal source="session-goal">' in native_command_resume_result["reason"]
        assert "完成 native slash command 目标。" in native_command_resume_result["reason"]

        native_command_clear = write_jsonl(
            [
                session_meta("session-native"),
                msg(
                    "user",
                    "# Doc Phase Guard\n\n"
                    "DOC_PHASE_GUARD_SESSION_GOAL: clear\n",
                ),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        native_command_clear_result = run_claude_hook(
            native_command_clear, state_dir=state_dir, cwd=workspace
        )
        assert '<doc_phase_guard_current_goal source="overall-goal">' in native_command_clear_result["reason"]
        assert "完成 native slash command 目标。" not in native_command_clear_result["reason"]

        complete_with_goal = write_jsonl(
            [
                session_meta("session-b"),
                msg("user", "/doc-phase-guard 完成后清理目标。"),
                tool_call(),
                msg(
                    "assistant",
                    "已完成。\n\n"
                    "完成度审计：已完成所有任务\n\n"
                    "文档审计：无需更新 - 只是内部测试。",
                ),
            ]
        )
        assert run_claude_hook(complete_with_goal, state_dir=state_dir, cwd=workspace)[
            "suppressOutput"
        ] is True
        global_goal.unlink()
        after_complete = write_jsonl(
            [
                session_meta("session-b"),
                msg("user", "继续"),
                tool_call(),
                msg("assistant", "已完成。"),
            ]
        )
        after_complete_result = run_hook(after_complete, state_dir=state_dir, cwd=workspace)
        assert "最终目标提醒" not in after_complete_result["reason"]
        after_claude_complete_result = run_claude_hook(
            after_complete, state_dir=state_dir, cwd=workspace
        )
        assert "最终目标提醒" not in after_claude_complete_result["reason"]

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

    proposed_plan = write_jsonl(
        [
            msg("user", "只计划一下"),
            msg("assistant", "<proposed_plan>\n计划内容\n</proposed_plan>"),
        ]
    )
    assert run_hook(proposed_plan)["suppressOutput"] is True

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
