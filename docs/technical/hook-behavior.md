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
完成度审计：需要用户交互 - <需要用户回答/选择/确认的内容>
完成度审计：外部阻塞 - <缺少权限、外部服务、环境状态等阻塞>
完成度审计：用户要求停止 - <用户明确暂停/停止的原因>
```

If either marker is missing, the hook blocks the Stop event with a single-line prompt: `doc-phase-guard 阻止停止，需要检查文档和完成情况。`

Blocked responses omit `systemMessage` so Codex does not show a separate verbose warning line. The hook uses the `reason` field only for the single-line prompt.

The hook no longer tries to infer unfinished work from broad natural-language phrases such as "remaining", "未完成", or "剩余缺口". The model performs the completion judgment; the hook only enforces explicit audit status markers.

The hook fails open for non-Stop events.
