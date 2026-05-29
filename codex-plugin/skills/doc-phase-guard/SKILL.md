---
name: doc-phase-guard
description: Use for coding or automation tasks where the agent should maintain project documentation and avoid stopping before phase documentation and completion audits are done.
---

# Doc Phase Guard

Use this skill for implementation, debugging, refactoring, setup, verification, or automation tasks where documentation should stay current as work progresses.

## Operating Rule

Before a final response:

- Re-read the user's latest request and newest messages.
- If the hook injects `<doc_phase_guard_current_goal>`, treat the tag body as the overall goal that must be completed before reporting success.
- Do not read the original goal source again; the injected tag is the model-facing goal interface.
- Check the current plan, file diff/status, running commands, and verification results when relevant.
- If a phase documentation audit is requested, update needed docs under `docs/`, keep `docs/index.md` as the root index, keep category indexes as `docs/<category>/index.md`, or explicitly state why no docs changed.
- Continue working if there are actionable pending or in-progress items.
- If several actionable next directions are available and no user-only input, business preference, authorization, or risk confirmation is required, choose a reasonable direction yourself and continue.
- Stop only when the requested outcome is complete, the user explicitly pauses/stops, or progress is genuinely blocked by missing input or an external condition.
- In Plan Mode, planning-only turns may stop after producing the requested plan.

When required by the hook outside Plan Mode, include one completion marker:

- `完成度审计：已完成所有任务`
- `完成度审计：需要用户交互 - ...`
- `完成度审计：外部阻塞 - ...`
- `完成度审计：用户要求停止 - ...`

Also include one documentation marker:

- `文档审计：已更新 - ...`
- `文档审计：无需更新 - ...`
