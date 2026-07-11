#!/usr/bin/env python3
"""Installer smoke tests for isolated Codex and Claude Code homes."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "install.py"


def read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    assert isinstance(value, dict)
    return value


def guard_commands(settings: dict) -> list[str]:
    commands: list[str] = []
    for entry in settings.get("hooks", {}).get("Stop", []):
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
        wrapper_result = subprocess.run(
            [str(plugin / "scripts" / "doc_phase_guard_hook.py")],
            input=json.dumps({"hook_event_name": "Other"}),
            text=True,
            capture_output=True,
            check=True,
        )
        assert json.loads(wrapper_result.stdout)["suppressOutput"] is True

        marketplace = read_json(home / ".agents" / "plugins" / "marketplace.json")
        matching_plugins = [
            plugin_entry
            for plugin_entry in marketplace["plugins"]
            if plugin_entry.get("name") == "doc-phase-guard"
        ]
        assert len(matching_plugins) == 1
        assert (home / ".claude" / "skills" / "doc-phase-guard" / "SKILL.md").is_file()
        assert len(list((home / ".agents" / "plugins").glob("marketplace.json.bak.*"))) == 1

        for invalid_settings in ("not json", '{"hooks": {"Stop": {}}}'):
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

    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
