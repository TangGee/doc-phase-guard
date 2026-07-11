# Hook Behavior

Doc Phase Guard is a Stop hook. It runs when the agent is about to end a turn.

Plan Mode is skipped. When the hook sees Codex turn context with `collaboration_mode.mode` set to `plan`, or an equivalent hook event field, it allows Stop without injecting an audit prompt or requiring audit markers. As a compatibility fallback for events without mode metadata, it also allows a final response whose complete trimmed content is `<proposed_plan>...</proposed_plan>`.

For non-Plan Stop and SubagentStop events, the hook reads the recent transcript tail and validates explicit final-answer markers. The latest assistant answer must include one documentation audit marker:

```text
文档审计：已更新 - <更新内容>
文档审计：无需更新 - <原因>
```

It must also include one completion audit marker:

```text
完成度审计：已完成所有任务
完成度审计：需要用户交互 - <必须由用户回答/选择/确认且模型无法自主决定的内容>
完成度审计：外部阻塞 - <缺少权限、外部服务、环境状态等阻塞>
完成度审计：用户要求停止 - <用户明确暂停/停止的原因>
```

If either marker is missing, the hook blocks the Stop event and injects the phase documentation and completion audit prompt. That prompt tells the agent to re-check the actual work, file changes, latest user request, and current plan before ending, then include one completion audit marker and one documentation audit marker in the final answer. Repeated blocks use a shorter retry prompt.

The documentation audit prompt tells the agent not to only maintain documents that already exist. If a change touches a topic whose focused document is missing, the agent should create that document and update the indexes.

The prompt routes baseline documentation topics this way:

- Installation, enablement, upgrade notes, Agent integration entry points, and user-facing commands belong in `docs/usage/installation.md` or another focused usage document.
- Documentation audit workflow, completion audit workflow, goal setting, document splitting, and index maintenance belong in `docs/usage/documentation-workflow.md`.
- Stop hook runtime behavior, blocking rules, prompt semantics, state storage, and agent-specific differences belong in `docs/technical/hook-behavior.md`.
- Local development, tests, repository structure, release or install verification, and maintainer workflow belong in `docs/technical/development.md`.

The documentation audit prompt names the agent-specific entry document for the three-level index. Codex uses `AGENTS.md`; Claude Code installation sets `DOC_PHASE_GUARD_AGENT_DOC_FILE=CLAUDE.md`, so the injected prompt tells Claude to keep `CLAUDE.md` pointing at `docs/index.md`.

The completion audit prompt tells the agent to decide whether it can stop before choosing a completion marker. It treats multiple actionable follow-up directions as work the agent should continue autonomously, and tells the agent not to report `完成度审计：已完成所有任务` while also listing actionable next steps, remaining gaps, or follow-up work that belongs to the latest request, current phase goal, promised plan, or injected overall goal. Optional future improvements may be mentioned after completion only when clearly outside that scope. The hook still only enforces explicit markers; it does not run a natural-language contradiction classifier.

When an explicit goal exists, the hook prepends a final-goal reminder to both the first audit prompt and the retry prompt. The reminder uses `<doc_phase_guard_current_goal>` so the model can treat the tag body as the overall goal without reading the original goal source again. By default, the hook only reads the project-root `AGENT_GOAL.md` file. Session goals are disabled unless the hook process has `DOC_PHASE_GUARD_ENABLE_SESSION_GOAL=1`.

Codex uses the default behavior. Tested Codex versions 0.133.0 and 0.144.1 do not automatically register plugin files as root slash commands, so the Codex integration does not parse `/doc-phase-guard` user messages or `DOC_PHASE_GUARD_SESSION_GOAL` markers. Codex goals come from `AGENT_GOAL.md`.

Claude Code installation enables session goals by setting `DOC_PHASE_GUARD_ENABLE_SESSION_GOAL=1` on the Stop hook command and installing a `doc-phase-guard` skill. The skill emits `DOC_PHASE_GUARD_SESSION_GOAL: $ARGUMENTS`, which the hook stores as the current session goal. `/doc-phase-guard clear` or a marker value of `clear` clears the session goal. An empty `/doc-phase-guard` message is ignored instead of clearing the goal.

The session goal is stored as unencrypted JSON under `~/.doc-phase-guard/session-goals` using the session id from hook input or transcript metadata, with the transcript path as a fallback key, so resuming the same session can restore the target. The hook writes goals atomically and, on POSIX systems, enforces mode `0700` on the state directory and `0600` on goal files. It tightens permissions on legacy state when read, refuses symlinked state paths instead of following them, and opens state non-blockingly before rejecting non-regular files such as FIFOs. Transcript content is not persisted. Goal text should not contain secrets.

If session goals are disabled or absent, the hook reads `AGENT_GOAL.md` from the project root. The repository ignores `AGENT_GOAL.md` by default to reduce accidental publication of project context. If neither source exists, no goal reminder is injected.

Session goals take priority over `AGENT_GOAL.md`. A final answer that contains both a documentation audit marker and `完成度审计：已完成所有任务` clears the session goal. Answers that report user interaction, external blocking, or user-requested stop keep the session goal for later continuation.

Blocked responses omit `systemMessage` so Codex does not show a separate verbose warning line. The hook uses the `reason` field for the injected audit prompt.

The hook no longer tries to infer unfinished work from broad natural-language phrases such as "remaining", "未完成", or "剩余缺口". The model performs the completion judgment; the hook only enforces explicit audit status markers.

The hook fails open for non-Stop events.
