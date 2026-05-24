# doc-phase-guard

Stop-hook guardrails for coding agents. The hook prevents an agent from ending a coding turn before it performs a phase documentation audit and a completion audit.

## Why

Long-running agent work often drifts away from documentation. This project turns documentation into a phase gate: every meaningful coding phase must either update the relevant docs or explicitly state why no docs changed.

It is designed for:

- Codex plugins
- Claude Code hooks

The hook does not call another model. It injects a continuation prompt back into the main agent so the main agent decides whether docs need to be updated.

## Status

Early personal-tooling release. The Codex path is tested locally. Claude Code support uses the documented Stop hook shape and should be validated in your Claude Code environment before broad rollout.

## What It Enforces

Before a coding turn ends, the agent must check:

- Whether the phase changed user usage, usage docs, commands, APIs, config, architecture, deployment, tests, operations, data structures, or important implementation details.
- Whether docs need to be created or updated.
- Whether docs stay under `docs/`.
- Whether the index structure is maintained:
  - `AGENTS.md` points to `docs/index.md`
  - `docs/index.md` points to category indexes such as `docs/usage/index.md` and `docs/technical/index.md`
  - category indexes point to focused leaf docs
- Whether the current request, phase goal, promised plan, or full project still has actionable unfinished work.

The final answer must include one of these markers:

```text
文档审计：已更新 - <更新内容>
文档审计：无需更新 - <原因>
```

## One-Command Install

From this repository:

```bash
python3 install.py --target all
```

This edits local agent configuration. For review-only checks, install into a temporary home:

```bash
python3 install.py --target all --home /tmp/doc-phase-guard-home --skip-codex-add
```

Targets:

```bash
python3 install.py --target codex
python3 install.py --target claude
python3 install.py --target all
```

Claude Code install defaults to user settings:

```bash
~/.claude/settings.json
```

To install into the current project instead:

```bash
python3 install.py --target claude --claude-scope project --project-dir /path/to/project
```

For dry runs or custom homes where you do not want to invoke the local `codex` command:

```bash
python3 install.py --target codex --home /tmp/example-home --skip-codex-add
```

## Codex Install Details

The installer:

- Copies the Codex plugin to `~/plugins/doc-phase-guard`
- Adds or updates `~/.agents/plugins/marketplace.json`
- Runs `codex plugin add doc-phase-guard@personal` when the `codex` command is available

After installing, start a new Codex session so the plugin cache is loaded.

If Codex asks you to trust the hook after install, approve it once. Hook trust is managed by Codex and may be required when the plugin source changes.

## Claude Code Install Details

The installer:

- Copies the shared hook runtime to `~/.doc-phase-guard/doc_phase_guard_hook.py`
- Adds a `Stop` hook to Claude settings
- Backs up existing settings before editing

Claude Code hooks are configured in settings JSON and `Stop` hooks can block stopping with top-level `decision: "block"` and `reason`.

## Test

Run the local hook tests:

```bash
python3 tests/test_hook.py
```

Run all local checks used by CI:

```bash
python3 -m py_compile src/doc_phase_guard_hook.py install.py tests/test_hook.py codex-plugin/scripts/doc_phase_guard_hook.py
python3 tests/test_hook.py
```

## Repository Layout

```text
.
├── codex-plugin/              # Codex plugin template
├── claude/                    # Claude Code settings fragment
├── docs/                      # Project docs
├── src/doc_phase_guard_hook.py
├── install.py
└── tests/test_hook.py
```

## Contributing

Keep the hook deterministic and local-first. Do not add network calls to the hook path. Changes that affect blocking behavior should include fixture coverage in `tests/test_hook.py`.

## Safety

- The hook reads only the recent transcript tail.
- It does not send data to external services.
- It fails open for non-Stop events.
- It caps repeated documentation-audit blocks to reduce loop risk.
