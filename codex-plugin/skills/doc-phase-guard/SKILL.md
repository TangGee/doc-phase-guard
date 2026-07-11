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
- If a phase documentation audit is requested, update needed docs under `docs/`, keep `AGENTS.md` pointing at `docs/index.md`, keep category indexes as `docs/<category>/index.md`, or explicitly state why no docs changed.
- Do not only maintain existing docs. If the current project lacks a focused doc needed for the change, create it and update indexes.
- Route installation, enablement, upgrade, integration entry points, and commands to `docs/usage/installation.md` or another focused usage doc.
- Route documentation audit workflow, completion audit workflow, goal setting, doc splitting, and index maintenance to `docs/usage/documentation-workflow.md`.
- Route hook runtime behavior, blocking rules, prompt semantics, state storage, and agent-specific differences to `docs/technical/hook-behavior.md`.
- Route local development, testing, repository structure, release/install verification, and maintainer workflow to `docs/technical/development.md`.
- Continue working if there are actionable pending or in-progress items.
- If several actionable next directions are available and no user-only input, business preference, authorization, or risk confirmation is required, choose a reasonable direction yourself and continue.
- Do not report `完成度审计：已完成所有任务` while also listing actionable next steps, remaining gaps, or follow-up work that belongs to the latest request, current phase goal, promised plan, or injected overall goal.
- Optional future improvements may be mentioned after completion only when clearly outside the current request, phase goal, promised plan, and overall goal.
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
