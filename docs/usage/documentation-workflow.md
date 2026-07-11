# Documentation Workflow

Doc Phase Guard expects coding agents to keep project documentation useful while they work, not only after a release.

When a non-Plan turn is about to end, the agent must decide whether the work changed anything a future user, operator, maintainer, or agent needs to know. If it did, the agent should update or create the focused document before giving the final answer.

## Required Audit Markers

Final answers outside Plan Mode must include one documentation audit marker:

```text
文档审计：已更新 - <更新内容>
文档审计：无需更新 - <原因>
```

They must also include one completion audit marker:

```text
完成度审计：已完成所有任务
完成度审计：需要用户交互 - <必须由用户回答/选择/确认且模型无法自主决定的内容>
完成度审计：外部阻塞 - <缺少权限、外部服务、环境状态等阻塞>
完成度审计：用户要求停止 - <用户明确暂停/停止的原因>
```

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
