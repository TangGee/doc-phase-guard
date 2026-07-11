# Installation

## Requirements

- Python 3.10 or newer.
- Linux, macOS, or another environment with a POSIX-compatible shell. Native Windows hook commands are not currently supported.
- Codex CLI and/or Claude Code already installed for the integration you select.

The Codex path has been exercised with Codex CLI 0.144.1. Tested Codex versions 0.133.0 and 0.144.1 do not automatically expose plugin-provided root slash commands. Claude Code installation follows the current settings hook and skill layout; validate it in a non-sensitive project before broad rollout.

## First Install

Clone the repository and run the installer from its root:

```bash
git clone https://github.com/TangGee/doc-phase-guard.git
cd doc-phase-guard
python3 install.py --target all
```

Use `--target codex` or `--target claude` to install only one integration.

The installer changes local Agent configuration. To inspect the generated files without changing your real home, install into an isolated temporary home:

```bash
python3 install.py --target all --home "/tmp/doc-phase-guard home" --skip-codex-add
```

This is an isolated installation, not a no-write dry run. It creates files under the supplied `--home` path.

## Codex

The installer:

- Copies the plugin to `~/plugins/doc-phase-guard`.
- Adds or updates its entry in `~/.agents/plugins/marketplace.json`.
- Backs up an existing marketplace file before replacing it atomically.
- Runs `codex plugin add doc-phase-guard@personal` when installing into the real home and the `codex` command is available.

Start a new Codex session after installation so the plugin cache is loaded. If Codex requests hook trust, review and approve the local hook.

Codex goal reminders come from `AGENT_GOAL.md` in the project root. The repository ignores that file by default because goal text can contain project context; do not put credentials or other secrets in it.

## Claude Code

Claude Code installation adds one Stop hook and installs the `doc-phase-guard` skill. It validates and merges settings before replacing the runtime, backs up existing settings, and writes the new JSON atomically. If settings or marketplace JSON is managed through a symlink, the installer updates the resolved target atomically and preserves the link. Rerunning the installer removes older doc-phase-guard Stop hook commands from the same settings file before adding the current command, while preserving unrelated hooks.

Use `/doc-phase-guard <goal>` to set a session goal and `/doc-phase-guard clear` to clear it. Session goals are stored locally as unencrypted JSON under `~/.doc-phase-guard/session-goals`; on POSIX systems the hook enforces mode `0700` for the directory and `0600` for goal files. Do not put secrets in goal text.

Install Claude Code support into a project instead of the user settings:

```bash
python3 install.py --target claude --claude-scope project --project-dir /path/to/project
```

Use `--claude-scope local` for `.claude/settings.local.json`.

## Verify

Run the same local checks as CI:

```bash
python3 -m py_compile src/doc_phase_guard_hook.py install.py tests/test_hook.py tests/test_install.py codex-plugin/scripts/doc_phase_guard_hook.py
python3 tests/test_hook.py
python3 tests/test_install.py
```

For Codex, run `codex plugin list` and confirm `doc-phase-guard` is installed, then start a new session. For Claude Code, start a new session in a non-sensitive project and confirm a non-Plan final answer without the required audit markers is blocked once.

## Upgrade And Rollback

Pull the desired revision and rerun the same installer target:

```bash
git pull --ff-only
python3 install.py --target all
```

The installer replaces the copied runtime and plugin files. Before changing existing Claude settings or the personal marketplace, it writes a timestamped sibling backup such as `settings.json.bak.20260711090000123456`, without overwriting an existing backup. To roll back, check out the earlier repository revision, rerun the installer, and restore the relevant settings or marketplace backup if needed.

## Uninstall

For Codex, run `codex plugin remove doc-phase-guard@personal`, remove `~/plugins/doc-phase-guard`, and remove only the `doc-phase-guard` entry from `~/.agents/plugins/marketplace.json`.

For Claude Code, remove Stop hook entries whose command contains `doc_phase_guard_hook.py`, then remove the installed skill directory (`~/.claude/skills/doc-phase-guard` for user scope, or the corresponding project directory). Remove `~/.doc-phase-guard` only when you also want to delete the shared runtime and all stored session goals.
