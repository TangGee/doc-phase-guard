# Security Policy

## Supported Versions

This project is early-stage. Security fixes target the latest version on the default branch.

## Reporting a Vulnerability

Please open a private security advisory on GitHub if available. If not, open an issue with minimal reproduction details and avoid including secrets or private transcript content.

## Security Model

- The hook runs locally as a command hook.
- The hook reads recent transcript content to decide whether to block agent shutdown.
- The hook does not send transcript data to external services.
- The installer edits local Codex and/or Claude Code configuration files.

Review `install.py` before running it in sensitive environments.
