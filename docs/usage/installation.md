# Installation

Install all supported integrations:

```bash
python3 install.py --target all
```

Install only Codex:

```bash
python3 install.py --target codex
```

Install only Claude Code:

```bash
python3 install.py --target claude
```

For a dry run against a temporary home:

```bash
python3 install.py --target all --home /tmp/doc-phase-guard-home --skip-codex-add
```

After installing Codex support, start a new Codex session so the plugin cache is loaded.

Current Codex 0.133.0 does not automatically register plugin files as root slash commands, so `/doc-` will not show `/doc-phase-guard` in completion. Codex goal reminders come from `AGENT_GOAL.md` in the project root.

Claude Code installation adds the Stop hook and installs a `doc-phase-guard` skill. Use `/doc-phase-guard <goal>` to set a Claude Code session goal and `/doc-phase-guard clear` to clear it.
