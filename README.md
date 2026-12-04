# doc-phase-guard

[![CI](https://github.com/TangGee/doc-phase-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/TangGee/doc-phase-guard/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[中文](#中文) | [English](#english)

## 中文

Doc Phase Guard 为 Codex、Claude Code、DeepSeek Harness（dsh）和 Google Antigravity 提供文档、单元测试和目标完成度守护。启动时注入工作规则；结束前要求独立核对三项审计。

- 文档：代码或已确认需求变化时，维护必要、准确、简洁的现状文档；补齐缺失知识，清理过时或重复内容，遵守用户写入限制。
- 测试：核对需求对应的正常、边界和异常用例，维护断言与回归保护。用例核查与实际执行分别判断，不要求每轮运行全量测试。
- 目标：检查最新范围及验收证据，继续可自主完成的必要工作；明确区分完成、用户输入、外部阻塞和用户要求停止。

插件不调用额外模型，不上传代码或会话。模型负责实际审计，hook 只校验结论格式与一致性，不能独立证明任务或测试已完成。

### 安装和语言

需要 Python 3.10+、POSIX shell，以及对应的宿主。安装器不会安装宿主客户端。

```bash
git clone https://github.com/TangGee/doc-phase-guard.git
cd doc-phase-guard
python3 install.py --target all --language zh
```

`--language` 支持 `en` 和 `zh`，**省略时默认英文**。每次只注入一种语言；升级时继续传 `--language zh` 才会保留中文。此选项不强制翻译项目文档或用户对话。

```bash
python3 install.py --target codex --language zh
python3 install.py --target claude --language zh
python3 install.py --target dsh --language zh
python3 install.py --target antigravity --language zh
```

定制宿主命令可使用 `--codex-command ducx`、`--dsh-command company-dsh` 或 `--antigravity-command company-agy`。Claude 通过配置文件安装，不调用 CLI；定制目录使用 `--claude-config-dir /path/to/config`。

安装后新开宿主会话。缺少宿主命令时，安装器准备插件目录并输出手动注册命令。完整参数、作用域、升级和卸载见[安装文档](docs/usage/installation.md)。

### 工作方式

SessionStart 提供工作规则；首次 Stop 和重试均携带可独立执行的文档、目标和测试清单，包含分级索引、目标来源、用例质量及执行范围，不依赖启动上下文。首次 Stop 即使回答已经带标记，也会要求一次审计。每个审计范围最多提醒三次，超过后停止重复注入并报告审计未通过。

中文安装的正常完成示例：

```text
完成度审计：已完成所有任务
文档审计：已更新 - 已同步安装参数与使用限制。
测试审计：已核查 - 已检查相关正常、边界和异常用例；受影响测试已执行通过。
```

按实际结果填写，不复制示例作为证据。完整状态选择见[审计工作流](docs/usage/documentation-workflow.md)。英文安装使用对应英文标记；解析器兼容旧中文标记，但不接受同一审计同时输出两种语言。

宿主提供可识别的 Plan Mode 元数据时跳过 Stop，保留文档和测试待核查事项，执行阶段再处理。Antigravity 原生 Stop 没有已确认的模式字段，因此不承诺自动识别其 Plan Mode；具体差异见[hook 行为](docs/technical/hook-behavior.md)。

Codex、dsh 和 Antigravity 的显式目标来自项目 `AGENT_GOAL.md`。Claude 另外支持 `/doc-phase-guard <goal>` 和 `/doc-phase-guard clear`。只有明确需要老项目文档基线时才使用 `doc-phase-guard-init` 技能；安装和会话启动不会自动初始化全项目文档。

### 开发与验证

```bash
python3 tests/test_hook.py
python3 tests/test_language.py
python3 tests/test_install.py
python3 tests/test_dsh_install.py
python3 tests/test_custom_install.py
python3 tests/test_antigravity.py
npm ci --prefix tests/dsh --ignore-scripts --no-audit --no-fund
npm test --prefix tests/dsh
```

Antigravity 包通过官方 CLI 1.5.20 严格校验和本地协议测试，未进行登录后的模型会话或 GUI 验证。主机限制、源码结构与测试细节见[开发说明](docs/technical/development.md)。

## English

Doc Phase Guard maintains necessary documentation and unit tests and reviews task completion for Codex, Claude Code, DeepSeek Harness (dsh), and Google Antigravity.

It supplies operating rules at session startup and requests independent documentation, test, and completion conclusions before stopping. Documentation describes current requirements and behavior concisely. Test review covers normal, boundary, and error cases without requiring a full suite every turn. Completion depends on the confirmed scope and acceptance evidence.

The hook is local and deterministic: it does not call another model, upload transcripts, execute project tests, or independently establish that reported results are true. The main agent performs the review.

### Install and choose a language

Requirements: Python 3.10+, a POSIX shell, and the selected host installed separately.

```bash
git clone https://github.com/TangGee/doc-phase-guard.git
cd doc-phase-guard
python3 install.py --target all
```

The default is **English**. Select `--language zh` for Chinese or `--language en` explicitly for English. Each invocation injects only the chosen language. Reinstall with the desired flag when upgrading or switching languages, then start a new host session. Project documentation and conversation language remain governed by user and project requirements.

```bash
python3 install.py --target codex --language en
python3 install.py --target claude --language en
python3 install.py --target dsh --language en
python3 install.py --target antigravity --language en
```

Custom executables use `--codex-command`, `--dsh-command`, or `--antigravity-command` (defaults: `codex`, `dsh`, `agy`). Claude installation edits settings directly; use `--claude-config-dir` for a custom configuration directory. Missing commands leave a prepared bundle and print manual registration instructions. See [installation](docs/usage/installation.md) for isolated homes, scopes, upgrades, rollback, and removal.

### Audit lifecycle

SessionStart provides operating rules. Both the first Stop and retries include a self-contained checklist covering documentation indexes, goal sources, case quality, and execution scope without relying on startup context. The first Stop requests an audit even when an answer already has markers. After three unsuccessful reminders in the same audit scope, the hook stops reinjection and reports that the audit did not pass.

A completed English audit might look like:

```text
Completion audit: Completed all tasks
Documentation audit: Updated - Installation options and limits synchronized.
Test audit: Reviewed - Normal, boundary, and error cases checked; affected tests ran successfully.
```

Use actual evidence. Reviewed does not itself mean tests ran or passed. See the [audit workflow](docs/usage/documentation-workflow.md) for other statuses. Both language variants remain accepted for compatibility, but printing both counts as duplicate declarations.

Recognized Plan Mode metadata skips Stop and defers documentation and test review until execution. Antigravity's documented native Stop payload does not establish a plan-mode field, so automatic detection is not claimed there. See [hook behavior](docs/technical/hook-behavior.md) for host differences and stopping limits.

Codex, DSH, and Antigravity read explicit project goals from `AGENT_GOAL.md`. Claude additionally supports `/doc-phase-guard <goal>` and `/doc-phase-guard clear`. Use `doc-phase-guard-init` only for a requested existing-project documentation baseline; startup does not initialize all project documentation.

### Development and project information

Use the test commands in the Chinese section above; [development](docs/technical/development.md) explains source layout and verification. The Antigravity bundle passed official agy 1.5.20 strict validation and local protocol tests; no authenticated model or GUI session was exercised.

- [Documentation index](docs/index.md)
- [Contributing](CONTRIBUTING.md)
- [Code of conduct](CODE_OF_CONDUCT.md)
- [Security policy](SECURITY.md)
- [MIT license](LICENSE)

Goal state is local, unencrypted, and protected with POSIX permissions. Keep credentials and secrets out of goal files. The repository ignores `AGENT_GOAL.md` by default. Generated installation copies belong outside the source repository.
