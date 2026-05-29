#!/usr/bin/env python3
"""Install Doc Phase Guard for Codex and/or Claude Code."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
PLUGIN_NAME = "doc-phase-guard"
COPY_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def load_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def backup(path: Path) -> None:
    if not path.exists():
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    shutil.copy2(path, path.with_suffix(path.suffix + f".bak.{stamp}"))


def copy_codex_plugin(home: Path) -> Path:
    target = home / "plugins" / PLUGIN_NAME
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ROOT / "codex-plugin", target, ignore=COPY_IGNORE)
    lib = target / "lib"
    lib.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "src" / "doc_phase_guard_hook.py", lib / "doc_phase_guard_hook.py")
    (target / "scripts" / "doc_phase_guard_hook.py").chmod(0o755)
    (lib / "doc_phase_guard_hook.py").chmod(0o755)
    return target


def update_personal_marketplace(home: Path) -> Path:
    marketplace = home / ".agents" / "plugins" / "marketplace.json"
    data = load_json(
        marketplace,
        {"name": "personal", "interface": {"displayName": "Personal"}, "plugins": []},
    )
    plugins = data.setdefault("plugins", [])
    if not isinstance(plugins, list):
        raise ValueError(f"{marketplace} field plugins must be an array")

    entry = {
        "name": PLUGIN_NAME,
        "source": {"source": "local", "path": f"./plugins/{PLUGIN_NAME}"},
        "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
        "category": "Productivity",
    }
    for idx, plugin in enumerate(plugins):
        if isinstance(plugin, dict) and plugin.get("name") == PLUGIN_NAME:
            plugins[idx] = entry
            break
    else:
        plugins.append(entry)

    write_json(marketplace, data)
    return marketplace


def install_codex(home: Path, skip_codex_add: bool) -> None:
    target = copy_codex_plugin(home)
    update_personal_marketplace(home)
    print(f"Installed Codex plugin source: {target}")
    if skip_codex_add:
        print("Skipped codex plugin add.")
    elif home != Path.home().resolve():
        print("Custom --home was used; run codex plugin add manually in that environment if needed.")
    elif shutil.which("codex"):
        subprocess.run(["codex", "plugin", "add", f"{PLUGIN_NAME}@personal"], check=False)
    else:
        print("codex command not found; run this later: codex plugin add doc-phase-guard@personal")


def claude_settings_path(scope: str, project_dir: Path, home: Path) -> Path:
    if scope == "project":
        return project_dir / ".claude" / "settings.json"
    if scope == "local":
        return project_dir / ".claude" / "settings.local.json"
    return home / ".claude" / "settings.json"


def claude_skills_dir(scope: str, project_dir: Path, home: Path) -> Path:
    if scope == "user":
        return home / ".claude" / "skills"
    return project_dir / ".claude" / "skills"


def merge_stop_hook(settings: dict[str, Any], command: str) -> dict[str, Any]:
    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("Claude settings field hooks must be an object")
    stop_hooks = hooks.setdefault("Stop", [])
    if not isinstance(stop_hooks, list):
        raise ValueError("Claude settings field hooks.Stop must be an array")

    new_entry = {
        "matcher": "",
        "hooks": [{"type": "command", "command": command}],
    }
    for entry in stop_hooks:
        if not isinstance(entry, dict):
            continue
        for hook in entry.get("hooks", []):
            if isinstance(hook, dict) and hook.get("command") == command:
                return settings
    stop_hooks.append(new_entry)
    return settings


def install_claude(home: Path, scope: str, project_dir: Path) -> None:
    runtime_dir = home / ".doc-phase-guard"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    runtime = runtime_dir / "doc_phase_guard_hook.py"
    shutil.copy2(ROOT / "src" / "doc_phase_guard_hook.py", runtime)
    runtime.chmod(0o755)

    settings_path = claude_settings_path(scope, project_dir, home)
    settings = load_json(settings_path, {})
    backup(settings_path)
    command = f"DOC_PHASE_GUARD_ENABLE_SESSION_GOAL=1 python3 {runtime}"
    write_json(settings_path, merge_stop_hook(settings, command))
    print(f"Installed Claude Code hook in: {settings_path}")

    skill_target = claude_skills_dir(scope, project_dir, home) / PLUGIN_NAME
    if skill_target.exists():
        shutil.rmtree(skill_target)
    shutil.copytree(ROOT / "claude" / "skills" / PLUGIN_NAME, skill_target, ignore=COPY_IGNORE)
    print(f"Installed Claude Code skill in: {skill_target}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=["codex", "claude", "all"], default="all")
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--claude-scope", choices=["user", "project", "local"], default="user")
    parser.add_argument("--project-dir", type=Path, default=Path.cwd())
    parser.add_argument("--skip-codex-add", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    home = args.home.expanduser().resolve()
    project_dir = args.project_dir.expanduser().resolve()
    if args.target in {"codex", "all"}:
        install_codex(home, args.skip_codex_add)
    if args.target in {"claude", "all"}:
        install_claude(home, args.claude_scope, project_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
