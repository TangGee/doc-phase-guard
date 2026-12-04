# Development

This project keeps the Stop hook deterministic and local-first. The hook should inspect local hook input and transcript tails, then return a block or allow response. It must not call external AI services or send project data to remote services.

## Repository Layout

- `src/doc_phase_guard_hook.py`: shared hook runtime used by all four host integrations.
- `src/prompts/en.json` and `src/prompts/zh.json`: language catalogs; only the selected catalog is injected.
- `antigravity-plugin/`: native plugin manifest, hook definitions, and protocol adapter.
- `dsh-plugin/`: native DSH lifecycle adapter and session projection.
- `codex-plugin/`: Codex plugin template.
- `codex-plugin/scripts/doc_phase_guard_hook.py`: wrapper that runs the bundled runtime from `codex-plugin/lib/` after installation.
- `codex-plugin/skills/doc-phase-guard/SKILL.md`: Codex-facing operating rules.
- `claude/`: Claude Code settings fragment and slash-command skill source.
- `install.py`: installer for Codex, Claude Code, DSH, and Antigravity integrations.
- `tests/test_hook.py`: fixture-style tests for hook decisions, injected prompts, goal behavior, state security, and Plan Mode bypass.
- `tests/test_install.py`: isolated install, idempotency, path quoting, failure safety, backup retention, and installed-wrapper smoke tests.
- `tests/test_language.py`: installed language defaults, switching, scope isolation, translated declarations, and native Claude feedback.
- `tests/test_antigravity.py`: native hook payloads, trajectory filtering, stop limits, custom commands, and registration rollback.
- `tests/test_dsh_install.py`, `tests/test_custom_install.py`, and `tests/dsh/`: DSH packaging, custom installation paths, and native lifecycle tests.
- `.github/`: CI, issue forms, and the pull request template used for public collaboration.
- `docs/`: project documentation with root and category indexes.

The installer packages the shared runtime, both prompt catalogs, and selected language configuration for each target. Claude additionally pins the language on each hook command so scopes do not overwrite each other. Change the shared runtime first, then verify install behavior through tests or an isolated temporary-home install.

## Local Checks

Run these checks before opening a pull request:

```bash
python3 -m py_compile src/doc_phase_guard_hook.py install.py tests/test_hook.py tests/test_install.py codex-plugin/scripts/doc_phase_guard_hook.py
python3 tests/test_hook.py
python3 tests/test_language.py
python3 tests/test_install.py
python3 tests/test_dsh_install.py
python3 tests/test_custom_install.py
python3 tests/test_antigravity.py
npm ci --prefix tests/dsh --ignore-scripts --no-audit --no-fund
npm test --prefix tests/dsh
```

Use a temporary home, including a path with spaces, to inspect install output without changing your real environment:

```bash
python3 install.py --target all --home "/tmp/doc-phase-guard home" --skip-codex-add --skip-dsh-add --skip-antigravity-install --language zh
```

This command writes a complete isolated installation below the supplied home. It is not a no-write dry run.

## Change Guidelines

When changing blocking behavior or prompt wording:

- Update the shared runtime and both catalogs; preserve equivalent policy while emitting only one language.
- Keep startup guidance and self-contained Stop/retry checklists. Both Stop paths must preserve documentation indexes, goal-source handling, meaningful tests, execution limits, and user restrictions without relying on SessionStart. Test both languages directly without a startup event; retain retry limits and feedback filtering.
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
- Verify the generated bundle in an isolated home first. When installing into the active system is requested, copy the source with the intended `--language` and register it with `codex plugin add doc-phase-guard@personal`. Installed versions append `.en` or `.zh` to avoid reusing the other language cache.
- Confirm `codex plugin list --json` reports the new version. With the default Codex home, run the cached wrapper using the commands below, then start a new Codex thread before testing model-facing skill changes.

```bash
version=$(python3 -c 'import json; print(json.load(open("codex-plugin/.codex-plugin/plugin.json"))["version"] + ".en")')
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

## Antigravity verification

Use `python3 install.py --target antigravity --home /tmp/guard-check --language en --skip-antigravity-install` to prepare an isolated bundle, then `agy plugin validate --strict /tmp/guard-check/plugins/doc-phase-guard-antigravity --json`. Registration uses `agy plugin install`; the executable can be overridden with `--antigravity-command`. Local protocol tests execute generated hook commands from the plugin directory. They do not invoke an authenticated model.

Native fixtures follow Google's documented camelCase hook payloads and the `USER_INPUT`, `PLANNER_RESPONSE`, `SYSTEM_MESSAGE`, and tool/error records consumed by the transcript reader embedded in official agy 1.5.20. Keep request identities separate from execution attempts and injected system feedback. Use the official `NO_TOOL_CALL` Stop fixture and all documented uppercase non-normal termination reasons. Verify normal completion actually requests an audit, and do not continue error, cancellation, limit, terminal-action, or busy-background termination. CLI manifest validation does not exercise these runtime decisions. An unknown transcript cannot provide successful audit evidence. Document any host-runtime verification limitations rather than treating mocked registration as a live model test.
