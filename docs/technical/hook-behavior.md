# Hook Behavior

Doc Phase Guard is a Stop hook. It runs when the agent is about to end a turn.

Plan Mode is skipped. When the hook sees Codex turn context with `collaboration_mode.mode` set to `plan`, or an equivalent hook event field, it allows Stop without injecting an audit prompt or requiring audit markers.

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

The completion audit prompt treats multiple actionable follow-up directions as work the agent should continue autonomously. The agent should only use `完成度审计：需要用户交互` when progress depends on user-only input, business preference, authorization, or risk confirmation that the model cannot decide by itself.

When an explicit goal exists, the hook prepends a final-goal reminder to both the first audit prompt and the retry prompt. The reminder uses `<doc_phase_guard_current_goal>` so the model can treat the tag body as the overall goal without reading the original goal source again. By default, the hook only reads the project-root `AGENT_GOAL.md` file. Session goals are disabled unless the hook process has `DOC_PHASE_GUARD_ENABLE_SESSION_GOAL=1`.

Codex uses the default behavior. Current Codex 0.133.0 does not automatically register plugin files as root slash commands, so the Codex integration does not parse `/doc-phase-guard` user messages or `DOC_PHASE_GUARD_SESSION_GOAL` markers. Codex goals come from `AGENT_GOAL.md`.

Claude Code installation enables session goals by setting `DOC_PHASE_GUARD_ENABLE_SESSION_GOAL=1` on the Stop hook command and installing a `doc-phase-guard` skill. The skill emits `DOC_PHASE_GUARD_SESSION_GOAL: $ARGUMENTS`, which the hook stores as the current session goal. `/doc-phase-guard clear` or a marker value of `clear` clears the session goal. An empty `/doc-phase-guard` message is ignored instead of clearing the goal.

The session goal is stored under `~/.doc-phase-guard/session-goals` using the session id from hook input or transcript metadata, with the transcript path as a fallback key, so resuming the same session can restore the target. If session goals are disabled or absent, the hook reads `AGENT_GOAL.md` from the project root. If neither source exists, no goal reminder is injected.

Session goals take priority over `AGENT_GOAL.md`. A final answer that contains both a documentation audit marker and `完成度审计：已完成所有任务` clears the session goal. Answers that report user interaction, external blocking, or user-requested stop keep the session goal for later continuation.

Blocked responses omit `systemMessage` so Codex does not show a separate verbose warning line. The hook uses the `reason` field for the injected audit prompt.

The hook no longer tries to infer unfinished work from broad natural-language phrases such as "remaining", "未完成", or "剩余缺口". The model performs the completion judgment; the hook only enforces explicit audit status markers.

The hook fails open for non-Stop events.
