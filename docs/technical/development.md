# Development

This project keeps the Stop hook deterministic and local-first. The hook should inspect local hook input and transcript tails, then return a block or allow response. It must not call external AI services or send project data to remote services.

## Repository Layout

- `src/doc_phase_guard_hook.py`: shared hook runtime used by Codex and Claude Code installs.
- `codex-plugin/`: Codex plugin template.
- `codex-plugin/scripts/doc_phase_guard_hook.py`: wrapper that runs the bundled runtime from `codex-plugin/lib/` after installation.
- `codex-plugin/skills/doc-phase-guard/SKILL.md`: Codex-facing operating rules.
- `claude/`: Claude Code settings fragment and slash-command skill source.
- `install.py`: installer for Codex and Claude Code integrations.
- `tests/test_hook.py`: fixture-style tests for hook decisions, injected prompts, goal behavior, state security, and Plan Mode bypass.
- `tests/test_install.py`: isolated install, idempotency, path quoting, failure safety, backup retention, and installed-wrapper smoke tests.
- `.github/`: CI, issue forms, and the pull request template used for public collaboration.
- `docs/`: project documentation with root and category indexes.

The installer copies `src/doc_phase_guard_hook.py` into the installed Codex plugin runtime and into `~/.doc-phase-guard/` for Claude Code. Change the shared runtime first, then verify install behavior through tests or an isolated temporary-home install.

## Local Checks

Run these checks before opening a pull request:

```bash
python3 -m py_compile src/doc_phase_guard_hook.py install.py tests/test_hook.py tests/test_install.py codex-plugin/scripts/doc_phase_guard_hook.py
python3 tests/test_hook.py
python3 tests/test_install.py
```

Use a temporary home, including a path with spaces, to inspect install output without changing your real environment:

```bash
python3 install.py --target all --home "/tmp/doc-phase-guard home" --skip-codex-add
```

This command writes a complete isolated installation below the supplied home. It is not a no-write dry run.

## Change Guidelines

When changing blocking behavior or prompt wording:

- Update `src/doc_phase_guard_hook.py`.
- Add or update fixture coverage in `tests/test_hook.py`.
- Update `docs/technical/hook-behavior.md`.
- Update `codex-plugin/skills/doc-phase-guard/SKILL.md` when model-facing operating rules change.
- Update usage docs when the change affects installation, commands, supported agents, or user workflow.

When changing installer behavior:

- Update `install.py`.
- Add or update coverage in `tests/test_install.py`.
- Test the changed target with a temporary `--home` when practical.
- Update `docs/usage/installation.md`.
- Update `docs/technical/development.md` if maintainer workflow changes.

When changing repository structure:

- Update the repository layout in this document.
- Update root and category indexes when documentation files move.
- Update `README.md` if the public structure summary changes.

When changing any Codex plugin payload, including its skill, hook configuration, wrapper, or bundled runtime:

- Replace the existing `+codex.<cachebuster>` suffix in `codex-plugin/.codex-plugin/plugin.json`; do not append a second suffix. If the Codex `plugin-creator` development tools are available, use their `update_plugin_cachebuster.py` helper and run `validate_plugin.py` plus the skill quick validator. Otherwise, update the single suffix manually and at minimum run `python3 -m json.tool codex-plugin/.codex-plugin/plugin.json` plus the repository checks above.
- Copy the updated source with `python3 install.py --target codex --skip-codex-add`, then reinstall it with `codex plugin add doc-phase-guard@personal`.
- Confirm `codex plugin list --json` reports the new version. With the default Codex home, run the cached wrapper using the commands below, then start a new Codex thread before testing model-facing skill changes.

```bash
version=$(python3 -c 'import json; print(json.load(open("codex-plugin/.codex-plugin/plugin.json"))["version"])')
cache="$HOME/.codex/plugins/cache/personal/doc-phase-guard/$version"
printf '%s\n' '{"hook_event_name":"Other"}' | env PLUGIN_ROOT="$cache" "$cache/scripts/doc_phase_guard_hook.py"
```

## Documentation Expectations

Development changes should leave documentation in a state where another maintainer or coding agent can continue without reverse-engineering the repository.

Create a new focused document when a topic does not fit the existing usage or technical pages. Keep index files current whenever documents are added, moved, renamed, or removed.

## Release Checks

Before publishing `main`:

- Run the compile, hook, and installer checks above on Python 3.10 or newer.
- Run `git diff --check` and inspect `git status` for generated files or accidental secrets.
- Confirm `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, and the docs indexes match current behavior.
- Verify an isolated install with a path containing spaces.
- For a Codex payload change, update the cachebuster and verify the newly cached runtime rather than only the source tree.
- Confirm the public GitHub repository has a description, topics, private vulnerability reporting, and a successful CI run for the published commit.
