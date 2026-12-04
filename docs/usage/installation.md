# Installation

## Requirements and language

Use Python 3.10+ and a POSIX-compatible shell on Linux or macOS. Install the desired host separately; this installer does not download Codex, Claude Code, DSH, or Antigravity. Native Windows shell integration is not provided.

```bash
git clone https://github.com/TangGee/doc-phase-guard.git
cd doc-phase-guard
python3 install.py --target all
```

`--language en|zh` selects the guard language for every selected target. English (`en`) is the default on every installer run, including upgrades. To retain Chinese, include `--language zh` when reinstalling. Prompts and requested audit declarations use only that language; the parser still accepts existing English or Chinese declarations. This choice does not force translation of project documentation or the user's conversation.

```bash
python3 install.py --target codex --language en
python3 install.py --target claude --language zh
python3 install.py --target dsh --language zh
python3 install.py --target antigravity --language zh
```

中文用户：安装时加 `--language zh`，省略则使用英文。`--target all` 包含 Codex、Claude、dsh 和 Google Antigravity。升级或切换语言后重新启动宿主会话，让新配置生效。无需在同一次提示里同时输出中英文。

For an isolated installation, use a temporary home. This writes files below that directory; it is not a no-write dry run. Host registration is skipped for custom homes.

```bash
python3 install.py --target all --home "/tmp/doc-phase-guard home" --language zh \
  --skip-codex-add --skip-dsh-add --skip-antigravity-install
```

## Codex

The installer stages a complete bundle at `~/plugins/doc-phase-guard`, merges the personal marketplace in `~/.agents/plugins/marketplace.json`, and invokes `codex plugin add doc-phase-guard@personal` when available in the real home. `--skip-codex-add` prepares files without registration. Existing marketplace configuration is backed up and unrelated entries are preserved.

The installed manifest appends `.en` or `.zh` to the source version, so a language switch selects a different cache version. Reinstall and start a new session. If the host requests hook trust, review the installed local hook.

Company CLI names and executable paths are supported without shell argument splitting:

```bash
python3 install.py --target codex --codex-command ducx --language zh
```

## Claude Code

The installer adds one SessionStart and one Stop hook to `~/.claude/settings.json`, installs the runtime and catalogs in `~/.doc-phase-guard`, and installs the guard and documentation-initialization skills. It preserves unrelated hooks and settings, backs up JSON before changes, and replaces its own entries on reinstall. Each hook command stores its language, so differently configured scopes retain their selection.

```bash
python3 install.py --target claude --claude-scope project --project-dir /path/to/project --language zh
python3 install.py --target claude --claude-config-dir /path/to/company-claude --language en
```

Scopes are `user` (default), `project`, and `local`; local uses `settings.local.json`. `--claude-config-dir` overrides the settings and skills directory. No Claude executable is invoked, so a custom binary name needs no installer flag.

`/doc-phase-guard <goal>` sets a session goal; `/doc-phase-guard clear` clears it. `/doc-phase-guard-init` requests an existing-project documentation baseline.

## DeepSeek Harness

The installer stages a native bundle in `~/.dsh/plugins/doc-phase-guard` and runs `dsh plugin --profile web add file:<bundle>`. The `file:` dependency is required for package dependencies to be installed.

```bash
python3 install.py --target dsh --dsh-command company-dsh --dsh-profile headless --language zh
```

Use `--dsh-home` to override the config root, or `DSH_HOME` when installing into the real home. `--skip-dsh-add` only prepares the bundle. The bundle stores its selected language; restart the profile after installation.

## Google Antigravity

Antigravity support is a native plugin with SessionStart and Stop adapters, plus both shared skills. The installer prepares `~/plugins/doc-phase-guard-antigravity`. With the real home and an available CLI it validates the bundle, then invokes `agy plugin install <bundle>`. Google's [plugin guide](https://antigravity.google/docs/build-plugins) describes plugin registration and discovery.

```bash
python3 install.py --target antigravity --language en
python3 install.py --target antigravity --antigravity-command company-agy --language zh
```

Use `--skip-antigravity-install` to prepare without registration. If the command is missing, the installer prints the exact registration command; it does not fall back to a different executable or install the host. Restart the host session after registration. This targets the documented native plugin/hook API shared by current Antigravity surfaces; version 0.1.2 was validated and installed with official agy 1.5.23, and its installed hooks were exercised with native protocol fixtures; no authenticated model or GUI session was tested.

反重力安装示例：`python3 install.py --target antigravity --language zh`。公司定制命令用 `--antigravity-command`。本机没有 `agy` 时会准备插件目录并输出手动注册命令，不会自动安装反重力客户端。

### Antigravity troubleshooting

If no guard is visible, run `agy plugin list --json` in the same environment where you run the agent. Confirm `doc-phase-guard` is installed and enabled. An empty list means that CLI environment has not registered the plugin; installing for Codex does not install it for Antigravity. Rerun the Antigravity installer with the intended language and executable, then start a new conversation: SessionStart fires only for a new conversation.

Version 0.1.1 fixes the Stop filter to accept the documented `NO_TOOL_CALL` reason. Version 0.1.0 incorrectly checked `model_stop`, so ordinary native completion could skip the audit even with the plugin installed. Update from the fixed repository revision and reinstall. Errors, cancellation, resource limits, and active background work intentionally do not force continuation. A startup rule may be supplied as internal context rather than displayed as a separate chat message; lack of a visible startup message alone does not prove the hook failed.

中文排障：在实际运行 agy 的环境中执行 `agy plugin list --json`，核对插件是否安装、启用及版本。旧版 0.1.0 的结束事件过滤值错误，需升级到 0.1.1 后重新安装并新建会话。仅安装 Codex 版本不会安装 agy 版本；启动规则可能作为内部上下文注入，不一定单独显示在聊天窗口中。

## Goals and verification

Codex, DSH, and Antigravity use project `AGENT_GOAL.md` for explicit goal reminders. Keep secrets out of this file and local session state. Ask the agent to use `doc-phase-guard-init` to initialize documentation; installation itself does not initialize project docs.

For Codex, check `codex plugin list --json`; for Antigravity, check `agy plugin list`. Start a new session and verify the selected language. Test a normal task through the first audit reminder and a valid three-part conclusion. See [hook behavior](../technical/hook-behavior.md) for adapters, limits, and Plan Mode differences, and [development](../technical/development.md) for isolated checks.

## Upgrade, rollback, and removal

Pull the desired revision and rerun the relevant target with the intended `--language`. Existing marketplace and Claude settings receive timestamped sibling backups. Restore an earlier source revision and reinstall to roll back; restore settings backups where needed. Generated plugin bundles are replaced as units; failed DSH or Antigravity validation/registration restores the previous bundle, although external host side effects cannot be rolled back by the installer.

Remove Codex with `codex plugin remove doc-phase-guard@personal` and remove its source and marketplace entry. Remove Antigravity with `agy plugin uninstall doc-phase-guard` and then remove its prepared bundle. For Claude, remove this guard's SessionStart/Stop entries and its two skills, preserving unrelated configuration. Remove DSH's registered plugin dependency from the chosen profile before deleting its bundle. Delete `~/.doc-phase-guard` only if you also want to remove its runtime and stored goals.
