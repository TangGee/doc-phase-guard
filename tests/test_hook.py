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


def main() -> int:
    missing = write_jsonl([msg("user", "实现功能"), tool_call(), msg("assistant", "已完成。")])
    assert run_hook(missing)["decision"] == "block"

    done = write_jsonl(
        [
            msg("user", "实现功能"),
            tool_call(),
            msg("assistant", "已完成。\n\n文档审计：无需更新 - 只是内部测试。"),
        ]
    )
    assert run_hook(done)["suppressOutput"] is True

    unfinished = write_jsonl(
        [
            msg("user", "实现功能"),
            tool_call(),
            msg("assistant", "还需要运行测试，未完成。\n\n文档审计：无需更新 - 尚未形成文档变化。"),
        ]
    )
    assert run_hook(unfinished)["decision"] == "block"

    pure_qa = write_jsonl([msg("user", "解释 hook"), msg("assistant", "hook 是生命周期回调。")])
    assert run_hook(pure_qa)["suppressOutput"] is True

    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
