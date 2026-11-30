#!/usr/bin/env python3
"""Install Doc Phase Guard for Codex, Claude Code, DeepSeek Harness, and Antigravity."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator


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
    destination = path.resolve(strict=False) if path.is_symlink() else path
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    temporary_path = Path(temporary_name)
    try:
        mode = destination.stat().st_mode & 0o777 if destination.exists() else 0o600
        os.fchmod(fd, mode)
        handle = os.fdopen(fd, "w", encoding="utf-8")
        fd = -1
        with handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, destination)
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            temporary_path.unlink()
        except FileNotFoundError:
            pass


def backup(path: Path) -> None:
    if not path.exists():
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    candidate = path.with_suffix(path.suffix + f".bak.{stamp}")
    counter = 1
    while candidate.exists():
        candidate = path.with_suffix(path.suffix + f".bak.{stamp}.{counter}")
        counter += 1
    shutil.copy2(path, candidate)


def copy_file_atomic(source: Path, target: Path, mode: int) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    os.close(fd)
    temporary_path = Path(temporary_name)
    try:
        shutil.copy2(source, temporary_path)
        temporary_path.chmod(mode)
        os.replace(temporary_path, target)
    finally:
        try:
            temporary_path.unlink()
        except FileNotFoundError:
            pass


@contextmanager
def replace_directory(
    source: Path, target: Path, prepare: Callable[[Path], None] | None = None,
) -> Iterator[Path]:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise ValueError(f"refusing to replace symlink directory: {target}")
    temporary = Path(tempfile.mkdtemp(prefix=f".{target.name}-", dir=target.parent))
    preserve_previous = False
    try:
        staging = temporary / "new"
        previous = temporary / "previous"
        shutil.copytree(source, staging, ignore=COPY_IGNORE)
        if prepare is not None:
            prepare(staging)
        had_previous = target.exists()
        if had_previous:
            os.replace(target, previous)
        try:
            os.replace(staging, target)
            yield target
        except BaseException:
            try:
                if target.exists():
                    shutil.rmtree(target)
                if had_previous:
                    os.replace(previous, target)
            except OSError as error:
                preserve_previous = had_previous
                raise OSError(f"Rollback failed; previous installation retained at {previous}") from error
            raise
    finally:
        if not preserve_previous:
            shutil.rmtree(temporary)


def validate_language(language: str) -> str:
    if language not in {"en", "zh"}:
        raise ValueError("language must be en or zh")
    return language


def prepare_runtime(target: Path, language: str) -> None:
    validate_language(language)
    target.mkdir(parents=True, exist_ok=True)
    copy_file_atomic(ROOT / "src" / "doc_phase_guard_hook.py", target / "doc_phase_guard_hook.py", 0o755)
    with replace_directory(ROOT / "src" / "prompts", target / "prompts"):
        pass
    write_json(target / "guard-config.json", {"language": language})


def prepare_codex_plugin(target: Path, language: str = "en") -> None:
    prepare_runtime(target / "lib", language)
    (target / "scripts" / "doc_phase_guard_hook.py").chmod(0o755)
    manifest = target / ".codex-plugin" / "plugin.json"
    data = load_json(manifest, {})
    data["version"] += "." + language
    write_json(manifest, data)


def personal_marketplace_data(home: Path) -> dict[str, Any]:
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

    return data


def executable_name(value: str) -> str:
    if not value.strip() or any(char in value for char in ("\0", "\n", "\r")):
        raise argparse.ArgumentTypeError("Specify an executable name or path without command arguments")
    return os.path.expanduser(value)


def install_codex(home: Path, skip_codex_add: bool, codex_command: str = "codex", language: str = "en") -> None:
    validate_language(language)
    codex_command = executable_name(codex_command)
    command = [codex_command, "plugin", "add", f"{PLUGIN_NAME}@personal"]
    manual = shlex.join(command)
    data = personal_marketplace_data(home)
    marketplace = home / ".agents" / "plugins" / "marketplace.json"
    target = home / "plugins" / PLUGIN_NAME
    with replace_directory(ROOT / "codex-plugin", target, lambda path: prepare_codex_plugin(path, language)):
        backup(marketplace)
        write_json(marketplace, data)
    print(f"Installed Codex plugin source: {target}")
    if skip_codex_add:
        print(f"Skipped plugin registration; run later: {manual}")
    elif home != Path.home().resolve():
        print(f"Custom --home was used; run in the target environment: {manual}")
    elif shutil.which(codex_command):
        subprocess.run(command, check=True)
    else:
        print(f"{codex_command} command not found; run this later: {manual}")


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


def is_doc_phase_guard_hook(command: Any) -> bool:
    if not isinstance(command, str):
        return False
    try:
        tokens = shlex.split(command)
    except ValueError:
        return False
    while tokens and "=" in tokens[0] and not tokens[0].startswith(("/", "./")):
        name, _, _ = tokens[0].partition("=")
        if not name or not name.replace("_", "a").isalnum() or name[0].isdigit():
            break
        tokens.pop(0)
    if len(tokens) < 2 or not Path(tokens[0]).name.startswith("python"):
        return False
    return Path(tokens[1]).name == "doc_phase_guard_hook.py"


def merge_hook(settings: dict[str, Any], event_name: str, command: str) -> dict[str, Any]:
    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("Claude settings field hooks must be an object")
    event_hooks = hooks.setdefault(event_name, [])
    if not isinstance(event_hooks, list):
        raise ValueError(f"Claude settings field hooks.{event_name} must be an array")

    new_entry = {
        "hooks": [{"type": "command", "command": command}],
    }
    if event_name == "Stop":
        new_entry["matcher"] = ""

    cleaned_hooks = []
    for entry in event_hooks:
        if not isinstance(entry, dict):
            cleaned_hooks.append(entry)
            continue
        entry_hooks = entry.get("hooks", [])
        if not isinstance(entry_hooks, list):
            cleaned_hooks.append(entry)
            continue
        removed_guard = False
        kept_hooks = []
        for hook in entry_hooks:
            if isinstance(hook, dict) and is_doc_phase_guard_hook(hook.get("command")):
                removed_guard = True
            else:
                kept_hooks.append(hook)
        if not removed_guard:
            cleaned_hooks.append(entry)
            continue
        if kept_hooks:
            next_entry = dict(entry)
            next_entry["hooks"] = kept_hooks
            cleaned_hooks.append(next_entry)
    event_hooks[:] = cleaned_hooks
    event_hooks.append(new_entry)
    return settings


def install_claude(
    home: Path, scope: str, project_dir: Path, config_dir: Path | None = None,
    language: str = "en",
) -> None:
    validate_language(language)
    runtime_dir = home / ".doc-phase-guard"
    runtime = runtime_dir / "doc_phase_guard_hook.py"

    settings_path = (
        config_dir / ("settings.local.json" if scope == "local" else "settings.json")
        if config_dir is not None else claude_settings_path(scope, project_dir, home)
    )
    skills_dir = config_dir / "skills" if config_dir is not None else claude_skills_dir(scope, project_dir, home)
    settings = load_json(settings_path, {})
    command = (
        "DOC_PHASE_GUARD_ENABLE_SESSION_GOAL=1 "
        "DOC_PHASE_GUARD_AGENT_DOC_FILE=CLAUDE.md "
        f"DOC_PHASE_GUARD_LANGUAGE={language} "
        f"python3 {shlex.quote(str(runtime))}"
    )
    for event_name in ("Stop", "SessionStart"):
        merge_hook(settings, event_name, command)

    backup(settings_path)
    prepare_runtime(runtime_dir, language)
    write_json(settings_path, settings)
    print(f"Installed Claude Code SessionStart and Stop hooks in: {settings_path}")

    skill_sources = (
        ROOT / "claude" / "skills" / PLUGIN_NAME,
        ROOT / "codex-plugin" / "skills" / f"{PLUGIN_NAME}-init",
    )
    for source in skill_sources:
        skill_target = skills_dir / source.name
        with replace_directory(source, skill_target):
            pass
        print(f"Installed Claude Code skill in: {skill_target}")


def prepare_dsh_plugin(target: Path, language: str = "en") -> None:
    prepare_runtime(target / "lib", language)
    for name in (PLUGIN_NAME, f"{PLUGIN_NAME}-init"):
        shutil.copytree(
            ROOT / "codex-plugin" / "skills" / name,
            target / "skills" / name, ignore=COPY_IGNORE,
        )


def install_dsh(
    home: Path, dsh_home: Path, profile: str, skip_dsh_add: bool, dsh_command: str = "dsh",
    language: str = "en",
) -> None:
    validate_language(language)
    dsh_command = executable_name(dsh_command)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", profile):
        raise ValueError("DSH profile must be a name, not a path or option")
    target = dsh_home / "plugins" / PLUGIN_NAME
    command = [dsh_command, "plugin", "--profile", profile, "add", f"file:{target}"]
    manual = f"DSH_HOME={shlex.quote(str(dsh_home))} {shlex.join(command)}"
    with replace_directory(ROOT / "dsh-plugin", target, lambda path: prepare_dsh_plugin(path, language)):
        if not skip_dsh_add and home == Path.home().resolve() and shutil.which(dsh_command):
            subprocess.run(command, env={**os.environ, "DSH_HOME": str(dsh_home)}, check=True)
            print(f"Registered DSH plugin for profile: {profile}; restart that profile to load changes.")
        else:
            print(f"DSH profile registration skipped; run in the target environment: {manual}")
    print(f"Installed DSH plugin bundle: {target}")


def prepare_antigravity_plugin(target: Path, language: str = "en") -> None:
    prepare_runtime(target / "lib", language)
    for name in (PLUGIN_NAME, f"{PLUGIN_NAME}-init"):
        shutil.copytree(ROOT / "codex-plugin" / "skills" / name,
                        target / "skills" / name, ignore=COPY_IGNORE)


def install_antigravity(
    home: Path, skip_install: bool, command: str = "agy", language: str = "en",
) -> None:
    validate_language(language)
    command = executable_name(command)
    target = home / "plugins" / f"{PLUGIN_NAME}-antigravity"
    install_command = [command, "plugin", "install", str(target)]
    with replace_directory(ROOT / "antigravity-plugin", target,
                           lambda path: prepare_antigravity_plugin(path, language)):
        if not skip_install and home == Path.home().resolve() and shutil.which(command):
            subprocess.run([command, "plugin", "validate", "--strict", str(target)], check=True)
            subprocess.run(install_command, check=True)
        else:
            print(f"Antigravity registration skipped; run in the target environment: {shlex.join(install_command)}")
    print(f"Installed Antigravity plugin bundle: {target}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", choices=["en", "zh"], default="en",
                        help="Guard prompt and audit declaration language (default: en)")
    parser.add_argument("--target", choices=["codex", "claude", "dsh", "antigravity", "all"], default="all")
    parser.add_argument("--antigravity-command", type=executable_name, default="agy",
                        help="Antigravity-compatible executable name or path (default: agy)")
    parser.add_argument("--skip-antigravity-install", action="store_true",
                        help="Prepare the Antigravity bundle without registering it")
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--claude-scope", choices=["user", "project", "local"], default="user")
    parser.add_argument(
        "--claude-config-dir", type=Path,
        help="Override the Claude-compatible settings and skills directory; local scope uses settings.local.json",
    )
    parser.add_argument("--project-dir", type=Path, default=Path.cwd())
    parser.add_argument("--skip-codex-add", action="store_true")
    parser.add_argument(
        "--codex-command", type=executable_name, default="codex",
        help="Codex-compatible executable name or path, without arguments (default: codex)",
    )
    parser.add_argument(
        "--dsh-command", type=executable_name, default="dsh",
        help="DSH-compatible executable name or path, without arguments (default: dsh)",
    )
    parser.add_argument("--dsh-profile", default="web", help="DSH profile receiving the plugin (default: web)")
    parser.add_argument("--dsh-home", type=Path, help="DSH config root; defaults to DSH_HOME or ~/.dsh")
    parser.add_argument("--skip-dsh-add", action="store_true", help="Prepare the DSH bundle without registering it")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    home = args.home.expanduser().resolve()
    project_dir = args.project_dir.expanduser().resolve()
    if args.target in {"codex", "all"}:
        install_codex(home, args.skip_codex_add, args.codex_command, args.language)
    if args.target in {"claude", "all"}:
        config_dir = args.claude_config_dir.expanduser().resolve() if args.claude_config_dir is not None else None
        install_claude(home, args.claude_scope, project_dir, config_dir, args.language)
    if args.target in {"dsh", "all"}:
        default_dsh_home = (
            os.environ.get("DSH_HOME") if home == Path.home().resolve() else None
        ) or home / ".dsh"
        dsh_home = (args.dsh_home or Path(default_dsh_home)).expanduser().resolve()
        install_dsh(home, dsh_home, args.dsh_profile, args.skip_dsh_add, args.dsh_command, args.language)
    if args.target in {"antigravity", "all"}:
        install_antigravity(home, args.skip_antigravity_install, args.antigravity_command, args.language)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
