# doc-phase-guard

> 中文说明在前，English follows.

`doc-phase-guard` 是一个面向 Codex / Claude Code 等编程 Agent 的 Stop hook 守卫。它会在 Agent 准备结束一轮编程工作前，要求 Agent 先完成“阶段性文档审计”和“完成度审计”。

它不调用额外 AI，不把代码或 transcript 发到外部服务。hook 只是在合适的 Stop 阶段把提示词注入回主 Agent，让主 Agent 基于完整上下文判断是否需要更新文档、是否还应该继续完成任务。

Codex Plan Mode 会直接跳过 Stop 审计。Plan Mode 只产出计划，不要求文档审计或完成度审计标记。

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

- Codex 路径已在本机真实测试通过。
- Claude Code 路径使用 Claude Code Stop hook 的标准配置形态，建议你在自己的 Claude Code 环境里先小范围验证。

## 约束什么

在编程轮次结束前，Agent 必须检查：

- 本阶段是否改变了用户使用方式、使用说明、命令、API、配置、架构、部署流程、测试方式、运维流程、数据结构或重要实现细节。
- 是否需要新增或更新文档。
- 项目文档是否统一放在 `docs/` 目录。
- 是否维护三级索引结构：
  - 根目录 `AGENTS.md` 指向 `docs/index.md`
  - `docs/index.md` 指向分类索引，例如 `docs/usage/index.md`、`docs/technical/index.md`
  - 分类索引指向具体单主题文档
- 当前用户请求、阶段目标、已承诺计划或整个项目是否仍有可执行的未完成事项。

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

如果整体目标未完成但存在多个可行的后续推进方向，模型应自主选择一个合理方向继续执行。只有缺少必须由用户提供的输入、业务偏好、授权或风险确认时，才应使用 `完成度审计：需要用户交互`。

如果缺少标记，hook 会注入完整的阶段性文档审计和完成度审计提示词，要求 Agent 重新基于本轮实际工作、文件变更、用户最新请求和当前计划判断是否可以结束，并在最终回答中同时包含一个完成度审计标记和一个文档审计标记；重复拦截时会注入较短的 retry 提示。

如果存在显式目标，hook 会在审计提示词前增加最终目标提醒。目标内容会被注入到机器可读标签中，模型只需要检查标签里的整体目标，不需要再读取目标来源文件：

```text
最终目标提醒：
<doc_phase_guard_current_goal source="overall-goal">
...
</doc_phase_guard_current_goal>
```

Codex 目标只来自项目根目录的 `AGENT_GOAL.md`。当前 Codex 0.133.0 不支持通过插件自动注册 `/doc-phase-guard` 根级命令，所以 Codex 路径不解析 `/doc-phase-guard` 用户消息或会话目标标记。

Claude Code 安装会启用会话级目标，并安装 `/doc-phase-guard` skill：

```text
/doc-phase-guard 完成本轮目标说明
/doc-phase-guard clear
```

Claude Code 会话级目标优先于项目全局目标，并绑定当前 session；恢复同一会话后仍会继续生效。完成度审计为 `已完成所有任务` 时自动清除。没有会话级目标时，hook 会读取项目根目录的 `AGENT_GOAL.md`。如果两者都不存在，hook 不额外注入目标提醒，保持默认审计提示。

## 一键安装

从本仓库根目录运行：

```bash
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
python3 install.py --target all --home /tmp/doc-phase-guard-home --skip-codex-add
```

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
python3 -m py_compile src/doc_phase_guard_hook.py install.py tests/test_hook.py codex-plugin/scripts/doc_phase_guard_hook.py
python3 tests/test_hook.py
```

## 仓库结构

```text
.
├── AGENTS.md                  # 指向 docs/index.md
├── codex-plugin/              # Codex 插件模板
│   └── skills/                # Codex skill metadata
├── claude/                    # Claude Code settings 片段
├── docs/                      # 项目文档
├── src/doc_phase_guard_hook.py # 共享 hook 逻辑
├── install.py                 # 一键安装器
└── tests/test_hook.py         # hook fixture 测试
```

## 安全边界

- hook 只读取最近的 transcript tail。
- hook 不访问外部网络。
- hook 不调用额外模型。
- 非 Stop 事件默认放行。
- Plan Mode 默认跳过，避免规划阶段被完成度审计打断。
- 安装器会修改本地 Codex / Claude Code 配置，敏感环境请先阅读 `install.py`。

## English

`doc-phase-guard` is a Stop-hook guardrail for coding agents such as Codex and Claude Code. Before an agent ends a non-Plan turn, the hook requires a phase documentation audit and a completion audit.

It does not call another model or send transcript data to external services. The hook injects a continuation prompt back into the main agent, and the main agent decides whether documentation needs to be updated.

Codex Plan Mode is skipped. Planning-only turns do not require documentation or completion audit markers.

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

- The Codex path has been tested locally.
- Claude Code support uses the documented Stop hook shape and should be validated in your own Claude Code environment before broad rollout.

### What It Enforces

Before a coding turn ends, the agent must check:

- Whether the phase changed user usage, usage instructions, commands, APIs, config, architecture, deployment, tests, operations, data structures, or important implementation details.
- Whether docs need to be created or updated.
- Whether docs stay under `docs/`.
- Whether the three-level index structure is maintained:
  - root `AGENTS.md` points to `docs/index.md`
  - `docs/index.md` points to category indexes such as `docs/usage/index.md` and `docs/technical/index.md`
  - category indexes point to focused leaf docs
- Whether the current request, phase goal, promised plan, or full project still has actionable unfinished work.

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

If the overall goal is unfinished but several actionable follow-up directions are available, the model should choose a reasonable direction and continue. `完成度审计：需要用户交互` is only for missing user-only input, business preference, authorization, or risk confirmation.

When markers are missing, the hook injects the full phase documentation and completion audit prompt, asking the agent to re-check the actual work, file changes, latest user request, and current plan before ending, then include one completion audit marker and one documentation audit marker in the final answer. Repeated blocks use a shorter retry prompt.

When an explicit goal exists, the hook prepends a final-goal reminder to the audit prompt using `<doc_phase_guard_current_goal>`. The model should treat the tag body as the overall goal and should not read the original goal source again. Codex goals come only from project-root `AGENT_GOAL.md`; current Codex 0.133.0 does not support plugin-provided root `/doc-phase-guard` commands, so the Codex path does not parse `/doc-phase-guard` user messages or session goal markers. Claude Code installation enables session goals and installs a `/doc-phase-guard` skill. Claude session goals take priority over project-level `AGENT_GOAL.md`, are restored when the same session is resumed, and are cleared after a successful `完成度审计：已完成所有任务`. If neither goal source exists, no goal reminder is injected.

### Install

Install all supported integrations:

```bash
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
python3 install.py --target all --home /tmp/doc-phase-guard-home --skip-codex-add
```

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
- Installs the `doc-phase-guard` skill for `/doc-phase-guard <goal>`
- Backs up existing settings before editing

Install into a project:

```bash
python3 install.py --target claude --claude-scope project --project-dir /path/to/project
```

### Test

```bash
python3 -m py_compile src/doc_phase_guard_hook.py install.py tests/test_hook.py codex-plugin/scripts/doc_phase_guard_hook.py
python3 tests/test_hook.py
```

### Contributing

Keep the hook deterministic and local-first. Do not add network calls to the hook path. Changes that affect blocking behavior should include fixture coverage in `tests/test_hook.py`.
