---
name: doc-phase-guard
description: Use for coding or automation tasks where the agent should maintain project documentation and avoid stopping before phase documentation and completion audits are done.
---

# Doc Phase Guard

Use this skill for implementation, debugging, refactoring, setup, verification, or automation tasks where documentation should stay current as work progresses.

## Operating Rule

Before a final response:

- Re-read the user's latest request and newest messages.
- Check the current plan, file diff/status, running commands, and verification results when relevant.
- If a phase documentation audit is requested, update needed docs under `docs/`, keep `docs/index.md` as the root index, keep category indexes as `docs/<category>/index.md`, or explicitly state why no docs changed.
- Continue working if there are actionable pending or in-progress items.
- Stop only when the requested outcome is complete, the user explicitly pauses/stops, or progress is genuinely blocked by missing input or an external condition.

When required by the hook, include one of these final markers:

- `文档审计：已更新 - ...`
- `文档审计：无需更新 - ...`
