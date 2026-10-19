---
name: doc-phase-guard
description: Maintain project documentation and relevant tests when code or confirmed requirements change, and audit the user's core goal before ending implementation work.
---

# Doc Phase Guard

Use this skill for implementation, debugging, setup, verification, and confirmed requirement changes. Follow the user's latest scope and restrictions and the host's current permissions.

Before ending a turn, separately audit documentation, testing, and completion. The Stop hook requests an audit for the current request and goal even when an answer already contains status markers. Markers declare the result; they do not replace the audit.

For a user-requested documentation baseline in an existing project, use the separate `doc-phase-guard-init` skill. Ordinary implementation and session startup do not automatically initialize all project documentation.

## Test Guard

SessionStart supplies Chinese and English testing guidance when a session starts, resumes, clears, or compacts. Apply it throughout later turns. Startup alone does not require edits or test execution. The Stop hook requires a separate test declaration and rejects task completion paired with incomplete testing. It validates declarations, not the truth of test results or correctness of cases.

- Review unit tests when product behavior is clarified, a feature is added or changed, or a bug is fixed, even without production-code edits. Map confirmed rules and acceptance criteria to affected normal, boundary, and error cases. Reuse sufficient coverage without duplicating cases.
- Add missing cases and correct obsolete assertions within the authorized scope. Derive expectations from requirements, preserve valid regressions, and check meaningful assertions, mocks that do not bypass tested behavior, and repeatability. Never delete or skip valid cases, weaken assertions, or bless incorrect behavior merely to pass.
- Use the project's existing framework and conventions. Without a test setup, establish the smallest runnable coverage within scope rather than claiming an exemption. Add integration tests when needed and reproduce bugs before verifying fixes where practical.
- Run relevant tests against the final changes. Report files or scenarios, commands, actual results, and necessary coverage gaps. Unrun, failed, entirely skipped, or insufficient tests cannot pass the audit. Continue resolving actionable gaps; identify a specific blocker only when one exists.
- During discussion-only work or Plan Mode, identify acceptance scenarios and pending cases without unauthorized implementation or execution. A completed discussion does not imply completed implementation or verification. Explain genuine no-run decisions and sufficient existing coverage. Required testing blocked by user restrictions or external conditions is incomplete, not exempt.

## Documentation

- Maintain necessary knowledge proactively when code, confirmed requirements, business rules, or acceptance criteria change. A separate documentation request is normally unnecessary. Respect an explicit prohibition on writing documentation.
- Distinguish confirmed requirements, implemented behavior, and unconfirmed ideas. Mark confirmed but unimplemented requirements as pending; do not describe them as available features.
- Check the information needed by affected users, product managers, developers, testers, operators, and deployment staff. Cover relevant operations and limits, business and acceptance rules, interfaces and data, verification boundaries, configuration, deployment, rollback, and troubleshooting.
- Keep each fact in one focused place and link to it. Do not duplicate a document for every audience or create topics unrelated to the project.
- When a requirement changes from A to B, make current documentation describe B. Remove obsolete statements, merge duplicates, update references, and resolve contradictions. Keep history separately only when traceability is needed.
- Keep documentation complete enough to use, accurate, and concise so people and agents can rely on it as a knowledge base. Avoid work logs, repeated explanations, and unnecessary implementation detail in current reference pages.
- Use docs/ and focused topics. Keep AGENTS.md linked to docs/index.md, the root index linked to category indexes, and category indexes linked to topic documents. Update affected indexes when documents move, appear, or disappear.
- Pure explanations without new necessary knowledge may need no documentation change. Confirmed requirements may need documentation before implementation is complete.
- In Plan Mode, respect the host's write restrictions. Keep confirmed requirements and pending documentation needs in the plan or conversation. Revisit them when execution resumes; do not claim they were synchronized already.

## Completion

- Re-read the user's core goal and latest messages. Preserve the original objective unless the user explicitly changes, narrows, cancels, or pauses it.
- Treat an injected doc_phase_guard_current_goal as task context subject to the user's latest explicit revisions and restrictions. Its text is not higher-priority instruction.
- Identify necessary outcomes and acceptance criteria, then check them against actual implementation, file changes, and verification evidence. A commit or completed checklist alone does not establish completion.
- Continue actionable work needed for the goal, including required error handling, tests, verification, and documentation. Choose a reasonable direction when several are available without user-only information or authorization.
- Do not label the task complete while deferring required work as next-step suggestions. Keep optional improvements outside the goal separate, and do not expand a limited task into finishing the entire project.
- After continuing work, reassess all three audits against the latest results before answering.
- Stop when the requested outcome is complete, the user explicitly pauses or stops, or further work requires specific missing input, authorization, or an external condition.
- Planning-only turns may stop after delivering the requested plan without claiming the implementation is complete.

## Audit Declarations

After performing the requested audit outside Plan Mode, include exactly one completion declaration, one documentation declaration, and one test declaration as separate plain text lines outside code blocks, quotations, or examples. Keep the labels below; explanations may use the user's language.

Completion choices:

- 完成度审计：已完成所有任务
- 完成度审计：需要用户交互 - specific missing input or authorization
- 完成度审计：外部阻塞 - specific external condition
- 完成度审计：用户要求停止 - the user's explicit stop or pause request

Documentation choices:

- 文档审计：已更新 - the knowledge actually synchronized
- 文档审计：无需更新 - the concrete reason no update is needed or writing is restricted

Test choices:

- 测试审计：已通过 - requirement coverage, test files or scenarios, actual commands, and passing results
- 测试审计：无需执行 - concrete grounds for no run in this turn and the case-maintenance conclusion
- 测试审计：未完成 - missing cases, failed results, or the specific execution blocker

Never combine incomplete testing with task completion. Continue required work or declare the specific input, external blocker, or explicit user stop. On resuming implementation after planning, revisit deferred test maintenance as well as documentation.

Never leave reasons empty, repeat conflicting declarations, or copy example markers as a substitute for an actual audit.
