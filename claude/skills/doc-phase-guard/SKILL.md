---
name: doc-phase-guard
description: Set or clear the Doc Phase Guard session goal used by Stop-hook audits.
argument-hint: [goal | clear]
disable-model-invocation: true
---

DOC_PHASE_GUARD_SESSION_GOAL: $ARGUMENTS
DOC_PHASE_GUARD_SESSION_GOAL_END

Use this skill only when the user invokes `/doc-phase-guard`.

If `$ARGUMENTS` is empty, ask the user for the goal text instead of changing files.
If `$ARGUMENTS` is exactly `clear`, treat it as clearing the current session goal.
Otherwise, treat `$ARGUMENTS` as the explicit Doc Phase Guard goal for the current Claude Code session.
