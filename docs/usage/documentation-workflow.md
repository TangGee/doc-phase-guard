# Documentation Workflow

Doc Phase Guard expects coding agents to keep project documentation useful while they work, not only after a release.

When a non-Plan turn is about to end, the agent must decide whether the work changed anything a future user, operator, maintainer, or agent needs to know. If it did, the agent should update or create the focused document before giving the final answer.

## Audit checklist

Both the first Stop and subsequent audit reminders contain a standalone checklist. Read the project entry document and affected docs, verify the root/category/topic index chain, synchronize confirmed knowledge, and remove stale or duplicate facts. Review the supplied project goal, latest confirmed conversation, phase goals, and uncancelled commitments against implementation and acceptance evidence; the latest explicit user instructions take precedence. A reference to a goal filename in the checklist does not mean a goal was loaded; without a block, use the confirmed conversation rather than inventing file contents or creating a goal file just for the audit.

Review requirement-to-case coverage, behavioral assertions, mocks, repeatability, and valid regression protection. Select test execution separately according to affected behavior and project rules, reporting actual commands and results. Respect discussion-only scope, Plan Mode, and writing/execution restrictions. The declarations below summarize this work; they are not the work itself.

首次 Stop 和重试均保留完整必要检查项，不依赖启动提示：核对文档分级索引和现状知识、目标来源与验收证据、用例覆盖与断言质量，并区分测试核查与实际执行。存在必要缺口先处理，不能只补结论标记。

## Required Audit Markers

Final answers outside Plan Mode declare exactly one completion, documentation, and test conclusion using the installed language. English is the default. Put declarations on separate plain lines outside quotes and code blocks; include a concrete reason after ` - ` except for successful completion. Do not print both translations.

| English | Chinese |
| --- | --- |
| `Completion audit: Completed all tasks` | `完成度审计：已完成所有任务` |
| `Completion audit: Needs user input - reason` | `完成度审计：需要用户交互 - 原因` |
| `Completion audit: Externally blocked - reason` | `完成度审计：外部阻塞 - 原因` |
| `Completion audit: Stopped by user - reason` | `完成度审计：用户要求停止 - 原因` |
| `Documentation audit: Updated - changes` | `文档审计：已更新 - 更新内容` |
| `Documentation audit: No update needed - reason` | `文档审计：无需更新 - 原因` |
| `Test audit: Reviewed - evidence` | `测试审计：已核查 - 核查依据` |
| `Test audit: No update needed - reason` | `测试审计：无需更新 - 原因` |
| `Test audit: Incomplete - remaining work` | `测试审计：未完成 - 未完成内容` |

Reviewed means case coverage and correctness were checked, not that tests ran or passed. Review normal, boundary, and error scenarios against confirmed requirements, preserve valid regression protection, and maintain necessary cases. Decide execution independently from changes and project rules; report actual commands and results if run. Incomplete case review cannot accompany task completion. Discussion-only turns should identify pending scenarios without claiming implementation is complete.

文档、目标和测试分别审计。默认使用英文标记；安装时指定 `--language zh` 使用中文。用例核查不等于执行通过，无需每轮运行全量测试。用户限制写文档时说明限制及待同步知识，不能把缺失知识描述为已经更新。

The agent should choose the completion marker after checking the latest request, current phase goal, promised plan, explicit overall goal, file changes, and verification results. It should continue working when actionable implementation, repair, testing, verification, or documentation work remains.

## Documentation Layout

Project documentation lives under `docs/`.

The index structure is:

```text
AGENTS.md or CLAUDE.md
└── docs/index.md
    └── docs/<category>/index.md
        └── docs/<category>/<topic>.md
```

Each leaf document should cover one topic. Do not merge unrelated usage, runtime, and development material into one large page.

## Baseline Document Types

Maintain these baseline documents when the related topic exists:

- `docs/usage/installation.md`: installation, enablement, upgrade notes, supported integrations, entry points, and user-facing commands.
- `docs/usage/documentation-workflow.md`: documentation audit workflow, completion audit workflow, goal setting behavior from the user's perspective, document splitting, and index maintenance expectations.
- `docs/technical/hook-behavior.md`: Stop hook runtime behavior, blocking rules, prompt semantics, state storage, agent-specific behavior, and failure modes.
- `docs/technical/development.md`: local development, tests, repository structure, release or install verification, and maintainer workflow.

If one of these documents is missing and a change touches its topic, create it instead of forcing the new material into an existing document.

## Routing Changes

Use the smallest focused document that fits the change:

- Commands, install flags, supported agents, slash commands, plugin registration, and setup instructions go in usage docs.
- Prompt wording, audit markers, Plan Mode behavior, Stop/SubagentStop handling, goal reminders, session state, and hook decisions go in technical hook behavior docs.
- Test commands, fixture policy, source layout, generated copies, release checks, and contribution workflow go in technical development docs.
- Documentation policy, when to update docs, how to split docs, and index upkeep go in this workflow document.

When adding, moving, renaming, or deleting a document, update both `docs/index.md` and the relevant category index.
