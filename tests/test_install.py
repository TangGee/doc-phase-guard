#!/usr/bin/env python3
"""Installer smoke tests for isolated Codex and Claude Code homes."""

from __future__ import annotations

import json
import contextlib
import importlib.util
import io
import os
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "install.py"


def read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    assert isinstance(value, dict)
    return value


def guard_commands(settings: dict, event_name: str = "Stop") -> list[str]:
    commands: list[str] = []
    for entry in settings.get("hooks", {}).get(event_name, []):
        if not isinstance(entry, dict):
            continue
        for hook in entry.get("hooks", []):
            command = hook.get("command")
            if (
                isinstance(command, str)
                and "DOC_PHASE_GUARD_ENABLE_SESSION_GOAL=1" in command
                and "doc_phase_guard_hook.py" in command
            ):
                commands.append(command)
    return commands


def run_installer(home: Path) -> None:
    subprocess.run(
        [
            "python3",
            str(INSTALLER),
            "--target",
            "all",
            "--home",
            str(home),
            "--skip-codex-add",
        ],
        check=True,
        text=True,
        capture_output=True,
    )


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp) / "home with space's $value"
        settings_path = home / ".claude" / "settings.json"
        settings_path.parent.mkdir(parents=True)
        settings_path.write_text(
            json.dumps(
                {
                    "hooks": {
                        "SessionStart": [
                            {
                                "matcher": "resume",
                                "hooks": [
                                    {"type": "command", "command": "python3 keep_session.py"},
                                    {"type": "command", "command": "python3 /old/doc_phase_guard_hook.py"},
                                ],
                            },
                        ],
                        "Stop": [
                            {
                                "matcher": "",
                                "hooks": [
                                    {"type": "command", "command": "python3 keep_me.py"},
                                    {
                                        "type": "command",
                                        "command": "python3 /old/doc_phase_guard_hook.py",
                                    },
                                    {
                                        "type": "command",
                                        "command": "python3 keep_me.py doc_phase_guard_hook.py",
                                    },
                                ],
                            },
                            "preserve-this-non-object",
                            {"matcher": "empty", "hooks": []},
                        ]
                    }
                }
            ),
            encoding="utf-8",
        )

        run_installer(home)
        run_installer(home)

        settings = read_json(settings_path)
        assert len(list(settings_path.parent.glob("settings.json.bak.*"))) == 2
        commands = guard_commands(settings)
        assert len(commands) == 1
        session_commands = guard_commands(settings, "SessionStart")
        assert len(session_commands) == 1
        assert settings["hooks"]["SessionStart"][0] == {
            "matcher": "resume",
            "hooks": [{"type": "command", "command": "python3 keep_session.py"}],
        }
        assert "matcher" not in settings["hooks"]["SessionStart"][-1]
        assert "/old/doc_phase_guard_hook.py" not in json.dumps(settings)
        assert "python3 keep_me.py" in json.dumps(settings)
        assert "python3 keep_me.py doc_phase_guard_hook.py" in json.dumps(settings)
        assert "preserve-this-non-object" in settings["hooks"]["Stop"]
        assert {"matcher": "empty", "hooks": []} in settings["hooks"]["Stop"]

        hook_result = subprocess.run(
            ["sh", "-c", commands[0]],
            input=json.dumps({"hook_event_name": "Other"}),
            text=True,
            capture_output=True,
            check=True,
        )
        assert json.loads(hook_result.stdout)["suppressOutput"] is True

        plugin = home / "plugins" / "doc-phase-guard"
        configured_command = read_json(plugin / "hooks" / "hooks.json")["hooks"]["Stop"][0]["hooks"][0]["command"]
        wrapper_result = subprocess.run(
            ["sh", "-c", configured_command],
            input=json.dumps({"hook_event_name": "Other"}),
            text=True,
            capture_output=True,
            check=True,
            env={**os.environ, "PLUGIN_ROOT": str(plugin)},
        )
        assert json.loads(wrapper_result.stdout)["suppressOutput"] is True

        codex_start_entries = read_json(plugin / "hooks" / "hooks.json")["hooks"]["SessionStart"]
        assert len(codex_start_entries) == 1
        assert "matcher" not in codex_start_entries[0]
        codex_start = codex_start_entries[0]["hooks"][0]["command"]
        for command in (codex_start, session_commands[0]):
            start_state = home / "startup-state"
            for source in ("startup", "resume", "clear", "compact"):
                start = subprocess.run(
                    ["sh", "-c", command],
                    input=json.dumps({"hook_event_name": "SessionStart", "source": source}),
                    text=True, capture_output=True, check=True,
                    env={**os.environ, "PLUGIN_ROOT": str(plugin), "DOC_PHASE_GUARD_STATE_DIR": str(start_state)},
                )
                context = json.loads(start.stdout)["hookSpecificOutput"]
                assert context["hookEventName"] == "SessionStart"
                assert "unit tests" in context["additionalContext"]
                assert "单元测试" not in context["additionalContext"]
                assert not start_state.exists()

        for command in (configured_command, commands[0]):
            runtime_env = {
                key: value for key, value in os.environ.items()
                if not key.startswith("DOC_PHASE_GUARD_")
            }
            runtime_env.update({
                "PLUGIN_ROOT": str(plugin),
                "DOC_PHASE_GUARD_STATE_DIR": str(home / ("state-codex" if command == configured_command else "state-claude")),
            })
            event = {
                "hook_event_name": "Stop", "session_id": "installed-test", "cwd": str(home),
                "last_assistant_message": "完成度审计：已完成所有任务\n文档审计：无需更新 - 内部测试。",
            }
            first = subprocess.run(
                ["sh", "-c", command], input=json.dumps(event), text=True,
                capture_output=True, check=True, env=runtime_env,
            )
            assert json.loads(first.stdout)["decision"] == "block"
            event["stop_hook_active"] = True
            second = subprocess.run(
                ["sh", "-c", command], input=json.dumps(event), text=True,
                capture_output=True, check=True, env=runtime_env,
            )
            assert json.loads(second.stdout)["decision"] == "block"
            assert "Test audit" in json.loads(second.stdout)["reason"]
            event["last_assistant_message"] += "\n测试审计：已核查 - 安装后 wrapper 用例覆盖三项审计及旧结论拒绝场景，本轮未运行项目测试。"
            third = subprocess.run(
                ["sh", "-c", command], input=json.dumps(event), text=True,
                capture_output=True, check=True, env=runtime_env,
            )
            assert json.loads(third.stdout)["suppressOutput"] is True

        marketplace = read_json(home / ".agents" / "plugins" / "marketplace.json")
        matching_plugins = [
            plugin_entry
            for plugin_entry in marketplace["plugins"]
            if plugin_entry.get("name") == "doc-phase-guard"
        ]
        assert len(matching_plugins) == 1
        assert (home / ".claude" / "skills" / "doc-phase-guard" / "SKILL.md").is_file()
        init_source = ROOT / "codex-plugin" / "skills" / "doc-phase-guard-init" / "SKILL.md"
        for init_target in (
            plugin / "skills" / "doc-phase-guard-init" / "SKILL.md",
            home / ".claude" / "skills" / "doc-phase-guard-init" / "SKILL.md",
        ):
            assert init_target.read_bytes() == init_source.read_bytes()
        assert len(list((home / ".agents" / "plugins").glob("marketplace.json.bak.*"))) == 1

        for invalid_settings in ("not json", '{"hooks": {"Stop": {}}}', '{"hooks": {"SessionStart": {}}}'):
            failed_home = Path(tmp) / f"failed-{len(invalid_settings)}"
            failed_settings = failed_home / ".claude" / "settings.json"
            failed_settings.parent.mkdir(parents=True)
            failed_settings.write_text(invalid_settings, encoding="utf-8")
            failed_runtime = failed_home / ".doc-phase-guard" / "doc_phase_guard_hook.py"
            failed_runtime.parent.mkdir(parents=True)
            failed_runtime.write_text("old runtime\n", encoding="utf-8")

            failed = subprocess.run(
                [
                    "python3",
                    str(INSTALLER),
                    "--target",
                    "claude",
                    "--home",
                    str(failed_home),
                ],
                text=True,
                capture_output=True,
            )
            assert failed.returncode != 0
            assert failed_runtime.read_text(encoding="utf-8") == "old runtime\n"
            assert not list(failed_settings.parent.glob("settings.json.bak.*"))

        symlink_home = Path(tmp) / "symlink-home"
        dotfiles = Path(tmp) / "dotfiles"
        dotfiles.mkdir()
        settings_target = dotfiles / "claude-settings.json"
        settings_target.write_text("{}\n", encoding="utf-8")
        settings_link = symlink_home / ".claude" / "settings.json"
        settings_link.parent.mkdir(parents=True)
        settings_link.symlink_to(settings_target)
        marketplace_target = dotfiles / "marketplace.json"
        marketplace_target.write_text(
            '{"name":"personal","interface":{"displayName":"Personal"},"plugins":[]}\n',
            encoding="utf-8",
        )
        marketplace_link = symlink_home / ".agents" / "plugins" / "marketplace.json"
        marketplace_link.parent.mkdir(parents=True)
        marketplace_link.symlink_to(marketplace_target)

        run_installer(symlink_home)

        assert settings_link.is_symlink()
        assert marketplace_link.is_symlink()
        assert len(guard_commands(read_json(settings_target))) == 1
        assert any(
            entry.get("name") == "doc-phase-guard"
            for entry in read_json(marketplace_target)["plugins"]
        )

        for scope in ("project", "local"):
            project = Path(tmp) / (scope + " project")
            custom_skill = project / ".claude" / "skills" / "keep-existing" / "SKILL.md"
            custom_skill.parent.mkdir(parents=True)
            custom_skill.write_text("Existing project skill\n", encoding="utf-8")
            for _ in range(2):
                subprocess.run(
                    [
                        "python3", str(INSTALLER), "--target", "claude", "--home", str(home),
                        "--claude-scope", scope, "--project-dir", str(project),
                    ],
                    check=True, text=True, capture_output=True,
                )
            filename = "settings.json" if scope == "project" else "settings.local.json"
            scoped_settings = read_json(project / ".claude" / filename)
            assert len(guard_commands(scoped_settings, "SessionStart")) == 1
            assert len(guard_commands(scoped_settings)) == 1
            assert custom_skill.read_text() == "Existing project skill\n"
            assert (project / ".claude" / "skills" / "doc-phase-guard-init" / "SKILL.md").read_bytes() == init_source.read_bytes()

        spec = importlib.util.spec_from_file_location("guard_installer", INSTALLER)
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        stable_marker = plugin / "old-version-marker"
        stable_marker.write_text("old version", encoding="utf-8")
        marketplace_file = home / ".agents" / "plugins" / "marketplace.json"
        original_marketplace = marketplace_file.read_bytes()

        for invalid in ("not json", '{"plugins": {}}'):
            marketplace_file.write_text(invalid, encoding="utf-8")
            try:
                installer.install_codex(home, True)
            except ValueError:
                pass
            else:
                raise AssertionError("Invalid marketplace must fail before replacement")
            assert stable_marker.read_text() == "old version"
            assert marketplace_file.read_text() == invalid
        marketplace_file.write_bytes(original_marketplace)

        for operation in ("copytree", "write_json"):
            owner = installer.shutil if operation == "copytree" else installer
            with patch.object(owner, operation, side_effect=OSError("simulated failure")):
                try:
                    installer.install_codex(home, True)
                except OSError:
                    pass
                else:
                    raise AssertionError("Installation failure must propagate")
            assert stable_marker.read_text() == "old version"
            assert marketplace_file.read_bytes() == original_marketplace

        original_replace = installer.os.replace

        def fail_restore(source, destination):
            if Path(source).name == "previous":
                raise OSError("simulated rollback failure")
            return original_replace(source, destination)

        original_write_json = installer.write_json

        def fail_marketplace(path, value):
            if path == marketplace_file:
                raise OSError("simulated config failure")
            return original_write_json(path, value)

        with (
            patch.object(installer, "write_json", side_effect=fail_marketplace),
            patch.object(installer.os, "replace", side_effect=fail_restore),
        ):
            try:
                installer.install_codex(home, True)
            except OSError as error:
                assert "previous installation retained" in str(error)
            else:
                raise AssertionError("Rollback failure must retain recovery files")
        retained = list(plugin.parent.glob(".doc-phase-guard-*/previous/old-version-marker"))
        assert len(retained) == 1
        assert retained[0].read_text() == "old version"
        original_replace(retained[0].parent, plugin)

        with (
            patch.object(installer.Path, "home", return_value=home),
            patch.object(installer.shutil, "which", return_value="/fake/codex"),
            patch.object(installer.subprocess, "run", side_effect=subprocess.CalledProcessError(7, ["codex"])) as run,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            try:
                installer.install_codex(home, False)
            except subprocess.CalledProcessError as error:
                assert error.returncode == 7
            else:
                raise AssertionError("Codex registration failure must propagate")
            assert run.call_args.kwargs["check"] is True

    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
