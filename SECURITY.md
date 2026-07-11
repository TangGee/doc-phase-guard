# Security Policy

## Supported Versions

This project is early-stage. Security fixes target the latest version on the default branch.

## Reporting a Vulnerability

Use [GitHub private vulnerability reporting](https://github.com/TangGee/doc-phase-guard/security/advisories/new). Do not include vulnerability details, secrets, goal text, or transcript content in a public issue.

## Security Model

- The hook runs locally as a command hook.
- The hook reads recent transcript content to decide whether to block agent shutdown.
- The hook does not send transcript data to external services.
- The hook does not persist transcripts. Claude Code session goals are persisted as unencrypted JSON under `~/.doc-phase-guard/session-goals` so resumed sessions can recover them.
- On POSIX systems, the session-goal directory is forced to mode `0700` and each goal file to `0600`, including legacy files when they are read. Symlinked state paths and non-regular goal files such as FIFOs are refused. Do not use goal text to store credentials or other secrets.
- `/doc-phase-guard clear` removes the current Claude Code session goal. Removing `~/.doc-phase-guard/session-goals` clears all saved session goals.
- The installer edits local Codex and/or Claude Code configuration files.

Review `install.py` before running it in sensitive environments.
