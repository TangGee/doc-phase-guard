#!/usr/bin/env python3
"""Translate Antigravity native hooks and trajectory logs to the shared audit."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import sys

os.environ['DOC_PHASE_GUARD_AGENT'] = 'antigravity'
os.environ['DOC_PHASE_GUARD_AGENT_DOC_FILE'] = 'AGENTS.md'
os.environ.pop('DOC_PHASE_GUARD_ENABLE_SESSION_GOAL', None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import doc_phase_guard_hook as guard


def handle(event: dict, name: str) -> dict:
    if name == 'SessionStart':
        output = guard.handle_event({'hook_event_name': name})
        return {'injectSteps': [{'systemMessage': {
            'systemMessage': output['hookSpecificOutput']['additionalContext'],
        }}]}
    # Native normal completion is NO_TOOL_CALL; other reasons can represent
    # cancellation, resource limits, errors, or an intentional terminal action.
    if (name != 'Stop' or event.get('terminationReason') != 'NO_TOOL_CALL'
            or event.get('fullyIdle') is not True or event.get('error')):
        return {}
    session = event.get('conversationId')
    workspaces = event.get('workspacePaths')
    if not isinstance(session, str) or not session or not isinstance(workspaces, list) or not workspaces:
        print('doc-phase-guard: audit unavailable: missing conversation or workspace metadata', file=sys.stderr)
        return {}
    root = workspaces[0]
    if not isinstance(root, str) or not Path(root).is_absolute():
        print('doc-phase-guard: audit unavailable: workspace path must be absolute', file=sys.stderr)
        return {}

    records = guard.read_records(event.get('transcriptPath'))
    # USER_INPUT and PLANNER_RESPONSE are the trajectory record types used by agy.
    # Hook feedback is SYSTEM_MESSAGE and must never become a new request.
    request_id = hashlib.sha256(str(event.get('lastUserInput') or '').encode()).hexdigest()
    answer_id = ''
    answer = ''
    for identity, step in records:
        if step.get('type') == 'USER_INPUT':
            request_id = identity
            answer_id, answer = '', ''
        elif step.get('type') == 'PLANNER_RESPONSE':
            answer_id = identity
            content = step.get('content')
            answer = content if isinstance(content, str) and not step.get('tool_calls') and step.get('status') != 'ERROR' else ''
        elif step.get('type') in {'GENERIC', 'ERROR_MESSAGE'}:
            answer_id, answer = '', ''
    output = guard.handle_event({
        'hook_event_name': 'Stop', 'session_id': session,
        'workspace_root': root, 'cwd': root,
        'request_id': request_id, 'assistant_message_id': answer_id,
        'last_assistant_message': answer,
    })
    if output.get('decision') == 'block':
        return {'decision': 'continue', 'reason': output['reason']}
    if output.get('systemMessage'):
        print('doc-phase-guard: ' + output['systemMessage'], file=sys.stderr)
    return {}


if __name__ == '__main__':
    import json
    print(json.dumps(handle(guard.load_stdin(), sys.argv[1] if len(sys.argv) > 1 else ''), ensure_ascii=False))
