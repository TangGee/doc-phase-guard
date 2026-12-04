---
name: doc-phase-guard
description: Maintain project documentation and relevant tests when code or confirmed requirements change, and audit the user's core goal before ending implementation work.
---

# Doc Phase Guard

Use this skill for implementation, debugging, setup, verification, and confirmed requirement changes. Follow the user's latest scope and restrictions and the host's current permissions.

Before ending a turn, separately audit documentation, testing, and completion. The Stop hook requests an audit for the current request and goal even when an answer already contains status markers. Markers declare the result; they do not replace the audit.

For a user-requested documentation baseline in an existing project, use the separate `doc-phase-guard-init` skill. Ordinary implementation and session startup do not automatically initialize all project documentation.

## Test Guard

SessionStart supplies documentation, completion, and testing guidance in the installed language (English by default) when a session starts, resumes, clears, or compacts. Apply it throughout later turns. Startup alone does not require edits or test execution. The Stop hook requires a separate case-review declaration and rejects task completion paired with incomplete review or necessary maintenance. It validates declarations, not the truth of test results or correctness of cases.

- Review unit tests when product behavior is clarified, a feature is added or changed, or a bug is fixed, even without production-code edits. Map confirmed rules and acceptance criteria to affected normal, boundary, and error cases. Reuse sufficient coverage without duplicating cases.
- Add missing cases and correct obsolete assertions within the authorized scope. Derive expectations from requirements, preserve valid regressions, and check meaningful assertions, mocks that do not bypass tested behavior, and repeatability. Never delete or skip valid cases, weaken assertions, or bless incorrect behavior merely to pass.
- Use the project's existing framework and conventions. Without a test setup, establish the smallest runnable coverage within scope rather than claiming an exemption. Add integration tests when needed and reproduce bugs before verifying fixes where practical.
- Primarily review case completeness and correctness. Report requirement-to-case mapping, files or scenarios, maintained cases, and necessary gaps. Continue resolving outstanding review and necessary maintenance within scope.
- Separate case review from execution. Do not require a full suite every turn or make execution a fixed condition of this audit. Decide whether to run from current changes, user requests, and project rules; prefer affected cases and broaden only when needed. Report commands and actual results separately when run. A completed review does not mean tests ran or passed; required execution and failure fixes still belong to the completion audit.
- During discussion-only work or Plan Mode, identify acceptance scenarios and pending cases without unauthorized implementation or execution. Review within the current task scope without claiming unfinished work is complete. Explain when no relevant requirements changed or existing coverage needs no updates. No case updates needed does not waive necessary verification.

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

After performing the requested audit outside Plan Mode, include exactly one completion declaration, one documentation declaration, and one test declaration as separate plain text lines outside code blocks, quotations, or examples. Use the exact labels supplied by the active Stop hook in the installation's selected language (`--language en|zh`, default `en`). Do not print both language versions. Reasons may use the user's language. The parser accepts either language for compatibility with existing sessions, but duplicate declarations in two languages are still duplicates.

SessionStart supplies operating rules. Both the first Stop and retries supply a self-contained documentation, completion, and test checklist before declaration choices, so audits do not depend on startup context being retained. The checklist includes the documentation index hierarchy, effective goal source, case quality, execution scope, and user restrictions. Each injection contains only the selected language and one copy of the checklist. Markers alone do not prove that the goal, documentation, or tests have been verified.

Never combine incomplete case review or maintenance with task completion. Continue required work or declare the specific input, external blocker, or explicit user stop. On resuming implementation after planning, revisit deferred test maintenance as well as documentation. Execution alone cannot substitute for reviewing coverage and correctness.

Never leave reasons empty, repeat conflicting declarations, or copy example markers as a substitute for an actual audit.
