# Contributing

Thanks for improving Doc Phase Guard.

## Development

Detailed maintainer workflow lives in [docs/technical/development.md](docs/technical/development.md).

Run checks before opening a pull request:

```bash
python3 -m py_compile src/doc_phase_guard_hook.py install.py tests/test_hook.py tests/test_install.py codex-plugin/scripts/doc_phase_guard_hook.py
python3 tests/test_hook.py
python3 tests/test_install.py
```

## Design Rules

- Keep the Stop hook deterministic.
- Do not call external AI services from the hook.
- Keep blocking prompts short enough to avoid wasting context.
- Add fixture coverage for new blocking behavior.
- Follow the documentation workflow in [docs/usage/documentation-workflow.md](docs/usage/documentation-workflow.md).
- Preserve the documented docs layout:
  - Agent entry doc (`AGENTS.md` for Codex, `CLAUDE.md` for Claude Code)
  - `docs/index.md`
  - `docs/<category>/index.md`
  - `docs/<category>/<topic>.md`

## Pull Requests

Include:

- What behavior changed.
- Which agents were tested.
- The exact local checks that passed.
