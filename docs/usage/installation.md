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
