# doc-phase-guard

[![CI](https://github.com/TangGee/doc-phase-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/TangGee/doc-phase-guard/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> 中文说明在前，English follows.

`doc-phase-guard` 是一个面向 Codex / Claude Code 等编程 Agent 的 Stop hook 守卫。它会在 Agent 准备结束一轮编程工作前，要求 Agent 先完成“阶段性文档审计”和“完成度审计”。

它不调用额外 AI，不把代码或 transcript 发到外部服务。hook 只是在合适的 Stop 阶段把提示词注入回主 Agent，让主 Agent 基于完整上下文判断是否需要更新文档、是否还应该继续完成任务。

Codex Plan Mode 会直接跳过 Stop 审计。Plan Mode 只产出计划，不要求文档审计或完成度审计标记；如果事件里缺少 mode 元数据，精确的 `<proposed_plan>...</proposed_plan>` 最终响应也会作为兼容路径放行。

## 为什么需要它

长时间使用编程 Agent 维护项目时，最容易落下的是文档：

- 功能改了，但使用文档没改。
- 命令、配置、API 改了，但索引没更新。
- Agent 说“未完成 / 还需要 / 未验证”，却提前停下。
- 文档越写越大，一篇文档塞进太多主题。

这个项目把“文档维护”和“完成度判断”变成 Stop 检查点：

> 非 Plan Mode 的 Stop 前，Agent 必须明确声明完成度状态，并更新相关文档或说明为什么无需更新。

## 支持的工具

- Codex plugin
- Claude Code hooks and slash-command skill

当前状态：

- Codex 0.144.1 路径已在本机真实测试通过。
- Claude Code 路径使用 Claude Code Stop hook 的标准配置形态，建议你在自己的 Claude Code 环境里先小范围验证。

## 约束什么

在编程轮次结束前，Agent 必须检查：

- 本阶段是否改变了用户使用方式、使用说明、命令、API、配置、架构、部署流程、测试方式、运维流程、数据结构或重要实现细节。
- 是否需要新增或更新文档。
- 是否缺少与本轮变更相关的必要聚焦文档；不能只维护已经存在的文档。
- 项目文档是否统一放在 `docs/` 目录。
- 是否维护三级索引结构：
  - Agent 入口文档指向 `docs/index.md`，Codex 使用 `AGENTS.md`，Claude Code 使用 `CLAUDE.md`
  - `docs/index.md` 指向分类索引，例如 `docs/usage/index.md`、`docs/technical/index.md`
  - 分类索引指向具体单主题文档
- 当前用户请求、阶段目标、已承诺计划或整个项目是否仍有可执行的未完成事项。

文档审计提示会按主题路由必要文档：

- 安装、启用、升级、Agent 集成入口和命令：`docs/usage/installation.md` 或同类 usage 文档
- 文档审计、完成度审计、目标设置、文档拆分和索引维护：`docs/usage/documentation-workflow.md`
- hook 行为、阻断条件、prompt 规则、状态存储和 agent 差异：`docs/technical/hook-behavior.md`
- 本地开发、测试、仓库结构、发布/安装验证和维护流程：`docs/technical/development.md`

非 Plan Mode 的最终回答必须包含一个完成度审计标记：

```text
完成度审计：已完成所有任务
完成度审计：需要用户交互 - <必须由用户回答/选择/确认且模型无法自主决定的内容>
完成度审计：外部阻塞 - <缺少权限、外部服务、环境状态等阻塞>
完成度审计：用户要求停止 - <用户明确暂停/停止的原因>
```

并且必须包含以下文档审计标记之一：

```text
文档审计：已更新 - <更新内容>
文档审计：无需更新 - <原因>
```

hook 不再用关键词猜测“是否未完成”。模型负责判断是否已完成全部任务，hook 只检查明确的审计标记。

完成度审计提示会要求模型先判断是否可以停止，再选择完成度标记。如果整体目标未完成但存在多个可行的后续推进方向，模型应自主选择一个合理方向继续执行；不得把这些方向列为“下一步建议”后标记 `完成度审计：已完成所有任务`。只有后续建议明确属于目标外的可选增强、未来优化或非本轮范围时，才可以在完成后简短列出。只有缺少必须由用户提供的输入、业务偏好、授权或风险确认时，才应使用 `完成度审计：需要用户交互`。

如果缺少标记，hook 会注入完整的阶段性文档审计和完成度审计提示词，要求 Agent 重新基于本轮实际工作、文件变更、用户最新请求和当前计划判断是否可以结束，并在最终回答中同时包含一个完成度审计标记和一个文档审计标记；重复拦截时会注入较短的 retry 提示。

如果存在显式目标，hook 会在审计提示词前增加最终目标提醒。目标内容会被注入到机器可读标签中，模型只需要检查标签里的整体目标，不需要再读取目标来源文件：

```text
最终目标提醒：
<doc_phase_guard_current_goal source="overall-goal">
...
</doc_phase_guard_current_goal>
```

Codex 目标只来自项目根目录的 `AGENT_GOAL.md`。已测试的 Codex 0.133.0 和 0.144.1 不支持通过插件自动注册 `/doc-phase-guard` 根级命令，所以 Codex 路径不解析 `/doc-phase-guard` 用户消息或会话目标标记。仓库默认忽略 `AGENT_GOAL.md`，避免意外公开项目上下文；目标文本中不要放凭据或其他秘密。

Claude Code 安装会启用会话级目标，并安装 `/doc-phase-guard` skill：

```text
/doc-phase-guard 完成本轮目标说明
/doc-phase-guard clear
```

Claude Code 会话级目标优先于项目全局目标，并绑定当前 session；恢复同一会话后仍会继续生效。完成度审计为 `已完成所有任务` 时自动清除。没有会话级目标时，hook 会读取项目根目录的 `AGENT_GOAL.md`。如果两者都不存在，hook 不额外注入目标提醒，保持默认审计提示。

## 一键安装

运行前提是 Python 3.10+、POSIX 兼容 shell，以及已安装的 Codex CLI 和/或 Claude Code。当前不支持原生 Windows hook 命令。

克隆仓库并安装全部集成：

```bash
git clone https://github.com/TangGee/doc-phase-guard.git
cd doc-phase-guard
python3 install.py --target all
```

只安装 Codex：

```bash
python3 install.py --target codex
```

只安装 Claude Code：

```bash
python3 install.py --target claude
```

安装脚本会修改本地 Agent 配置。想先检查安装结果，可以安装到临时 HOME：

```bash
python3 install.py --target all --home "/tmp/doc-phase-guard home" --skip-codex-add
```

该命令会在指定的临时 HOME 下写入完整安装结果，并非无写入 dry run。升级、回滚、卸载和安装后验证见[安装文档](docs/usage/installation.md)。

## Codex 安装细节

安装器会：

- 复制 Codex 插件到 `~/plugins/doc-phase-guard`
- 添加或更新 `~/.agents/plugins/marketplace.json`
- 如果本机有 `codex` 命令，执行 `codex plugin add doc-phase-guard@personal`

安装后请新开一个 Codex 会话，让插件缓存生效。Codex 不安装 `/doc-phase-guard` 根级命令；需要目标提醒时，在项目根目录创建 `AGENT_GOAL.md`。

如果 Codex 提示信任 hook，请确认一次。Codex 会管理 hook trust，插件源码变化后可能需要重新信任。

## Claude Code 安装细节

默认安装到用户级 settings：

```text
~/.claude/settings.json
```

安装器会：

- 复制共享 hook 到 `~/.doc-phase-guard/doc_phase_guard_hook.py`
- 添加一个 `Stop` hook 到 Claude settings
- 清理同一个 settings 文件里旧的 doc-phase-guard Stop hook，避免重复运行
- 安装 `doc-phase-guard` skill 到 Claude Code skills 目录，用于 `/doc-phase-guard <goal>`
- 修改 settings 前自动备份

安装到当前项目：

```bash
python3 install.py --target claude --claude-scope project --project-dir /path/to/project
```

Claude Code hooks 使用 settings JSON 配置。Stop hook 可以通过顶层 `decision: "block"` 和 `reason` 阻止 Agent 停止。

## 测试

运行基础测试：

```bash
python3 tests/test_hook.py
```

运行 CI 同等检查：

```bash
python3 -m py_compile src/doc_phase_guard_hook.py install.py tests/test_hook.py tests/test_install.py codex-plugin/scripts/doc_phase_guard_hook.py
python3 tests/test_hook.py
python3 tests/test_install.py
```

## 仓库结构

```text
.
├── .github/                    # CI、Issue 表单和 PR 模板
├── AGENTS.md                  # 指向 docs/index.md
├── CLAUDE.md                  # Claude Code 文档入口，指向 docs/index.md
├── codex-plugin/              # Codex 插件模板
│   └── skills/                # Codex skill metadata
├── claude/                    # Claude Code settings 片段
├── docs/                      # 项目文档
│   ├── usage/                 # 安装和文档审计工作流
│   └── technical/             # hook 行为和开发维护
├── src/doc_phase_guard_hook.py # 共享 hook 逻辑
├── install.py                 # 一键安装器
└── tests/                     # hook 与安装器回归测试
```

## 参与贡献

项目采用 MIT 许可证。提交 Issue 或 PR 前请阅读[贡献指南](CONTRIBUTING.md)和[行为准则](CODE_OF_CONDUCT.md)。安全问题请按[安全策略](SECURITY.md)私密报告。完整项目文档从[文档索引](docs/index.md)开始。

## 安全边界

- hook 只读取最近的 transcript tail。
- hook 不访问外部网络。
- hook 不调用额外模型。
- hook 不持久化 transcript。Claude Code 会话目标会以未加密 JSON 保存在 `~/.doc-phase-guard/session-goals`；POSIX 系统上目录/文件权限强制为 `0700/0600`。
- 非 Stop 事件默认放行。
- Plan Mode 默认跳过，避免规划阶段被完成度审计打断。
- 安装器会修改本地 Codex / Claude Code 配置，敏感环境请先阅读 `install.py`。

## English

`doc-phase-guard` is a Stop-hook guardrail for coding agents such as Codex and Claude Code. Before an agent ends a non-Plan turn, the hook requires a phase documentation audit and a completion audit.

It does not call another model or send transcript data to external services. The hook injects a continuation prompt back into the main agent, and the main agent decides whether documentation needs to be updated.

Codex Plan Mode is skipped. Planning-only turns do not require documentation or completion audit markers. If mode metadata is unavailable, an exact `<proposed_plan>...</proposed_plan>` final response is also allowed as a compatibility fallback.

### Why

Long-running agent work often drifts away from documentation:

- Features change, but usage docs do not.
- Commands, config, APIs, or architecture change, but indexes are stale.
- The final answer says work is unfinished or unverified, but the agent stops.
- Documentation grows into large mixed-topic files.

This project turns docs and completion into a Stop gate: every non-Plan Stop must declare completion status and either update the relevant docs or explicitly state why no docs changed.

### Supported Tools

- Codex plugins
- Claude Code hooks and slash-command skills

Status:

- The Codex 0.144.1 path has been tested locally.
- Claude Code support uses the documented Stop hook shape and should be validated in your own Claude Code environment before broad rollout.

### What It Enforces

Before a coding turn ends, the agent must check:

- Whether the phase changed user usage, usage instructions, commands, APIs, config, architecture, deployment, tests, operations, data structures, or important implementation details.
- Whether docs need to be created or updated.
- Whether a focused document needed by the change is missing; the agent should not only maintain documents that already exist.
- Whether docs stay under `docs/`.
- Whether the three-level index structure is maintained:
  - the agent entry doc points to `docs/index.md`; Codex uses `AGENTS.md`, Claude Code uses `CLAUDE.md`
  - `docs/index.md` points to category indexes such as `docs/usage/index.md` and `docs/technical/index.md`
  - category indexes point to focused leaf docs
- Whether the current request, phase goal, promised plan, or full project still has actionable unfinished work.

The documentation audit prompt routes baseline topics this way:

- Installation, enablement, upgrades, integration entry points, and commands: `docs/usage/installation.md` or another focused usage doc
- Documentation audits, completion audits, goal setting, document splitting, and index maintenance: `docs/usage/documentation-workflow.md`
- Hook behavior, blocking rules, prompt semantics, state storage, and agent differences: `docs/technical/hook-behavior.md`
- Local development, tests, repository structure, release or install verification, and maintainer workflow: `docs/technical/development.md`

Outside Plan Mode, the final answer must include one completion audit marker:

```text
完成度审计：已完成所有任务
完成度审计：需要用户交互 - <user-only answer/choice/confirmation the model cannot decide>
完成度审计：外部阻塞 - <missing permission, service, or external state>
完成度审计：用户要求停止 - <user explicitly paused/stopped>
```

It must also include one documentation audit marker:

```text
文档审计：已更新 - <what changed>
文档审计：无需更新 - <why>
```

The hook does not infer unfinished work from broad wording. The model makes the completion judgment; the hook enforces explicit audit markers.

The completion prompt tells the model to decide whether it can stop before choosing a completion marker. If the overall goal is unfinished but several actionable follow-up directions are available, the model should choose a reasonable direction and continue, not list those directions as next-step suggestions and then report `完成度审计：已完成所有任务`. Optional future improvements may be mentioned after completion only when clearly outside the current request, phase goal, promised plan, and overall goal. `完成度审计：需要用户交互` is only for missing user-only input, business preference, authorization, or risk confirmation.

When markers are missing, the hook injects the full phase documentation and completion audit prompt, asking the agent to re-check the actual work, file changes, latest user request, and current plan before ending, then include one completion audit marker and one documentation audit marker in the final answer. Repeated blocks use a shorter retry prompt.

When an explicit goal exists, the hook prepends a final-goal reminder to the audit prompt using `<doc_phase_guard_current_goal>`. The model should treat the tag body as the overall goal and should not read the original goal source again. Codex goals come only from project-root `AGENT_GOAL.md`; tested Codex versions 0.133.0 and 0.144.1 do not support plugin-provided root `/doc-phase-guard` commands, so the Codex path does not parse `/doc-phase-guard` user messages or session goal markers. The repository ignores `AGENT_GOAL.md` by default to reduce accidental disclosure of project context. Claude Code installation enables session goals and installs a `/doc-phase-guard` skill. Claude session goals take priority over project-level `AGENT_GOAL.md`, are restored when the same session is resumed, and are cleared after a successful `完成度审计：已完成所有任务`. If neither goal source exists, no goal reminder is injected.

### Install

Requirements are Python 3.10+, a POSIX-compatible shell, and the selected Agent CLI. Native Windows hook commands are not currently supported.

Clone the repository and install all supported integrations:

```bash
git clone https://github.com/TangGee/doc-phase-guard.git
cd doc-phase-guard
python3 install.py --target all
```

Install only Codex:

```bash
python3 install.py --target codex
```

Install only Claude Code:

```bash
python3 install.py --target claude
```

For review-only checks, install into a temporary home:

```bash
python3 install.py --target all --home "/tmp/doc-phase-guard home" --skip-codex-add
```

This writes a complete isolated installation under the supplied home; it is not a no-write dry run. See the [installation guide](docs/usage/installation.md) for upgrades, rollback, removal, and verification.

### Codex Details

The installer:

- Copies the Codex plugin to `~/plugins/doc-phase-guard`
- Adds or updates `~/.agents/plugins/marketplace.json`
- Runs `codex plugin add doc-phase-guard@personal` when the `codex` command is available

After installing, start a new Codex session so the plugin cache is loaded. Codex does not install `/doc-phase-guard`; create `AGENT_GOAL.md` in the project root when a goal reminder is needed. If Codex asks you to trust the hook, approve it once.

### Claude Code Details

The installer:

- Copies the shared hook runtime to `~/.doc-phase-guard/doc_phase_guard_hook.py`
- Adds a `Stop` hook to Claude settings
- Removes old doc-phase-guard Stop hook commands from the same settings file to avoid duplicate runs
- Installs the `doc-phase-guard` skill for `/doc-phase-guard <goal>`
- Backs up existing settings before editing

Install into a project:

```bash
python3 install.py --target claude --claude-scope project --project-dir /path/to/project
```

### Test

```bash
python3 -m py_compile src/doc_phase_guard_hook.py install.py tests/test_hook.py tests/test_install.py codex-plugin/scripts/doc_phase_guard_hook.py
python3 tests/test_hook.py
python3 tests/test_install.py
```

### Contributing

Keep the hook deterministic and local-first. Do not add network calls to the hook path. Changes that affect blocking behavior should include fixture coverage in `tests/test_hook.py`.

Read the [contribution guide](CONTRIBUTING.md) and [Code of Conduct](CODE_OF_CONDUCT.md) before opening an issue or pull request. Report vulnerabilities privately under the [security policy](SECURITY.md). Project documentation starts at the [documentation index](docs/index.md). The project is licensed under the [MIT License](LICENSE).
