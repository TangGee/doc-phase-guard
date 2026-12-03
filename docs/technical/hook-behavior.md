# Hook Behavior

The shared Python runtime handles documentation, unit-test case review, and task completion locally. It never calls another model, runs project tests, or proves that a model's claims are true.

## Language and prompt lifecycle

`install.py --language en|zh` selects one language, defaulting to English. `src/prompts/en.json` and `src/prompts/zh.json` contain equivalent policy. Only the selected catalog is loaded. Codex, DSH, and Antigravity bundles store the selection in `lib/guard-config.json`; Claude commands set `DOC_PHASE_GUARD_LANGUAGE` individually so scopes can use different languages despite sharing a runtime. The runtime defaults to English without configuration. A process-level `DOC_PHASE_GUARD_LANGUAGE` overrides the adjacent configuration and must be `en` or `zh`. The DSH adapter clears inherited guard variables and uses its bundled configuration.

SessionStart supplies complete documentation, completion, and test rules. It does not inspect transcripts, modify project files, run tests, or clear goals. The first non-Plan Stop in each audit scope requests a compact checklist, even if the first answer already has markers. Retries repeat conclusion requirements without repeating the full operating rules. Explicit goals and deferred Plan reviews are added when applicable.

Use the selected language's declarations listed in the [audit workflow](../usage/documentation-workflow.md#required-audit-markers). Both English and Chinese declarations are accepted for existing-session compatibility. Translated declarations are normalized before validation: printing both translations creates duplicate declarations and is rejected. The parser rejects missing, repeated, conflicting, empty, and known placeholder conclusions and ignores fenced code, indented code, and blockquotes. Completed tasks cannot accompany an incomplete test review.

## State and stopping

Audit scope includes policy version, language, request identity, and explicit goal. A language or policy change requires a new audit. A valid answer after actual continuation allows Stop. Up to three audit prompts are issued per scope; exhaustion stops reinjection without reporting success or clearing goals. State failures also release Stop with a diagnostic rather than entering a loop.

Codex and Claude read a bounded transcript tail of 600,000 bytes, retaining complete JSON records with stable byte-position identities. Tool results, reasoning, and recognized hook messages cannot become user requests or final answers. Claude's native `isMeta: true` messages starting with `Stop hook feedback:` are excluded from request identity, so feedback cannot reset the retry limit. Genuine new user requests, including identical text at a later transcript position, start a new scope.

Plan Mode bypasses Stop when the host supplies recognized mode metadata. Without mode metadata, an exact `<proposed_plan>...</proposed_plan>` final response is a compatibility bypass. Documentation and test review deferred in Plan Mode are revisited during implementation. Do not infer Plan Mode from tool output. Native Antigravity Stop does not document a plan-mode field, so automatic mode detection is not claimed there; prompts still require respecting discussion-only scope and writing restrictions.

## Goals and storage

By default, explicit goals come from project `AGENT_GOAL.md`. The hook uses the supplied workspace or finds the project boundary from cwd. With no explicit goal, the model must review goals from the conversation itself; the hook does not automatically build a goal ledger from natural language.

Claude enables session goals through `/doc-phase-guard <goal>`; `/doc-phase-guard clear` clears them, while an empty argument is ignored. Session goals take priority over the project goal. A valid three-part audit declaring completion clears the session goal; user input, external blocking, and user-requested stop preserve it. Codex, DSH, and Antigravity use the project goal file and do not interpret Claude's command. Subagent state is isolated from parent state.

State is unencrypted JSON in `~/.doc-phase-guard/session-goals`, written atomically with directory mode 0700 and file mode 0600 on POSIX. Reads tighten legacy permissions, reject symlinks and non-regular files, and avoid blocking on FIFOs. Audit state is separated by host, workspace, and session. Transcript contents are not copied to state. Keep secrets out of goal files.

## Host adapters

- Codex and Claude receive shared `decision: block` and `reason` responses; SessionStart uses `hookSpecificOutput.additionalContext`. The first uses `AGENTS.md` as its documentation entry, the second `CLAUDE.md`.
- DSH registers native lifecycle events and a session projection, supplies stable request/answer IDs, and translates block responses to steering. Its filesystem skill provider loads the packaged skills; context is restored after compaction.
- Antigravity uses a native `plugin.json` and named groups in `hooks.json`, with flat SessionStart and Stop handler arrays. Its wrapper maps startup context to `injectSteps[].systemMessage.systemMessage` and a blocked Stop to `decision: continue`. Registration uses `agy plugin validate --strict` and `agy plugin install`. These contracts follow Google's [hook documentation](https://antigravity.google/docs/hooks) and [plugin documentation](https://antigravity.google/docs/build-plugins).

Antigravity's adapter uses `conversationId`, the first `workspacePaths` entry, and `transcriptPath`. It audits only `terminationReason: NO_TOOL_CALL` with `fullyIdle: true` and no reported `error`. Cancellation (`USER_CANCELED`), errors (`ERROR`), invocation/token limits, terminal steps or hooks, injected responses, unknown reasons, and active background work do not trigger forced continuation. It reads native `USER_INPUT` boundaries and final `PLANNER_RESPONSE.content`, excluding thinking, tool calls, tool results, and system feedback. These record fields were checked against the transcript reader bundled in official agy 1.5.20. Request fallback uses `lastUserInput` when the bounded tail has no user record. Missing workspace/session metadata releases Stop with a stderr diagnostic; an unreadable transcript cannot provide successful audit evidence and remains subject to the retry cap. Retry exhaustion is logged to stderr. Multi-workspace goal lookup uses the first workspace only.

The Antigravity 0.1.1 bundle passed official agy 1.5.23 strict validation, installation, and protocol replay against the installed hooks. Stop fixtures use the documented uppercase termination reasons; manifest validation alone cannot detect a wrong runtime event filter. No authenticated model session or GUI session was exercised. Other events return an allow/empty response without starting an audit.
