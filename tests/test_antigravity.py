#!/usr/bin/env python3
"""Antigravity native protocol, language, registration, and failure behavior."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('installer', ROOT / 'install.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)
COMPLETE = ('Completion audit: Completed all tasks\n'
            'Documentation audit: No update needed - No documentation changes.\n'
            'Test audit: Reviewed - Required cases reviewed.')


class AntigravityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='guard-antigravity-')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "home with space's $value"
        self.workspace = Path(temp.name) / 'workspace'
        self.workspace.mkdir()
        self.bundle = self.home / 'plugins/doc-phase-guard-antigravity'
        self.transcript = self.workspace / 'transcript.jsonl'
        self.transcript.touch()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('DOC_PHASE_GUARD_')}
        self.env['DOC_PHASE_GUARD_STATE_DIR'] = str(self.home / 'state')
        self.payload = {'conversationId': 'native-session', 'workspacePaths': [str(self.workspace)],
                        'transcriptPath': str(self.transcript), 'lastUserInput': 'Complete the feature.',
                        'executionNum': 0, 'terminationReason': 'NO_TOOL_CALL', 'fullyIdle': True,
                        'continuationActive': False, 'hookEventName': 'Stop',
                        'cwd': str(self.workspace), 'error': ''}
        self.install()

    def install(self, language='en'):
        with contextlib.redirect_stdout(io.StringIO()):
            installer.install_antigravity(self.home, True, language=language)

    def append(self, kind, content='', **fields):
        with self.transcript.open('a') as stream:
            stream.write(json.dumps({'type': kind, 'content': content, **fields}) + '\n')

    def hook(self, event='Stop', **fields):
        hooks = json.loads((self.bundle / 'hooks.json').read_text())
        command = hooks['doc-phase-guard'][event][0]['command']
        result = subprocess.run(['sh', '-c', command], cwd=self.bundle, env=self.env,
                                input=json.dumps({**self.payload, **fields}), capture_output=True,
                                text=True, check=True)
        return json.loads(result.stdout), result.stderr

    def test_startup_uses_native_injection_and_installed_language(self):
        for language in ('en', 'zh'):
            self.install(language)
            result, _ = self.hook('SessionStart')
            message = result['injectSteps'][0]['systemMessage']['systemMessage']
            self.assertNotIn('hookSpecificOutput', result)
            if language == 'en':
                self.assertNotRegex(message, r'[\u4e00-\u9fff]')
            else:
                self.assertIn('单元测试', message)
                self.assertNotIn('Test guard', message)
            self.assertFalse((self.home / 'state').exists())

    def test_native_transcript_continuation_new_request_and_workspace_goal(self):
        (self.workspace / 'AGENT_GOAL.md').write_text('Verify the required feature.')
        self.append('USER_INPUT', self.payload['lastUserInput'], step_index=0)
        self.append('PLANNER_RESPONSE', COMPLETE, step_index=1, status='DONE', tool_calls=[])
        result, _ = self.hook()
        self.assertEqual(result['decision'], 'continue')
        self.assertIn('Verify the required feature.', result['reason'])
        self.append('SYSTEM_MESSAGE', result['reason'], step_index=2)
        self.append('PLANNER_RESPONSE', COMPLETE, step_index=3, tool_calls=[])
        self.assertEqual(self.hook(executionNum=1, continuationActive=True)[0], {})
        self.append('USER_INPUT', self.payload['lastUserInput'], step_index=4)
        self.append('PLANNER_RESPONSE', COMPLETE, step_index=5)
        self.assertEqual(self.hook(executionNum=2)[0]['decision'], 'continue')

    def test_retry_limit_ignores_system_feedback_and_keeps_goal(self):
        goal = self.workspace / 'AGENT_GOAL.md'
        goal.write_text('Still pending.')
        self.append('USER_INPUT', 'Implement feature.')
        for i in range(4):
            self.append('PLANNER_RESPONSE', 'No audit yet.', step_index=i * 2 + 1)
            result, stderr = self.hook(executionNum=i, continuationActive=i > 0)
            if i < 3:
                self.assertEqual(result['decision'], 'continue')
                self.append('SYSTEM_MESSAGE', result['reason'])
            else:
                self.assertEqual(result, {})
                self.assertIn('audit has not passed', stderr)
        self.assertEqual(goal.read_text(), 'Still pending.')

    def test_errors_limits_cancellation_and_background_work_are_not_restarted(self):
        for reason in ('ERROR', 'MAX_INVOCATIONS', 'MAX_FORCED_INVOCATIONS',
                       'MAX_TOKEN_BUDGET_EXCEEDED', 'USER_CANCELED', 'TERMINAL_STEP_TYPE',
                       'TERMINAL_CUSTOM_HOOK', 'INJECTED_RESPONSE', 'unknown', 'model_stop', None):
            self.assertEqual(self.hook(terminationReason=reason)[0], {})
        for idle in (False, None, 'true'):
            self.assertEqual(self.hook(fullyIdle=idle)[0], {})
        self.assertFalse((self.home / 'state').exists())

    def test_reported_error_never_forces_continuation(self):
        self.assertEqual(self.hook(error='Model invocation failed.')[0], {})
        self.assertFalse((self.home / 'state').exists())

    def test_documented_normal_stop_triggers_audit_in_both_languages(self):
        for language in ('en', 'zh'):
            with self.subTest(language=language):
                self.install(language)
                self.append('USER_INPUT', 'Finish the requested change.')
                self.append('PLANNER_RESPONSE', 'Done.', tool_calls=[])
                output, _ = self.hook(conversationId=language)
                self.assertEqual(output.get('decision'), 'continue')
                for required in ('docs/index.md', 'AGENT_GOAL.md', 'mock'):
                    self.assertIn(required, output['reason'])
                if language == 'en':
                    self.assertIn('Test audit:', output['reason'])
                    self.assertNotRegex(output['reason'], r'[\u4e00-\u9fff]')
                else:
                    self.assertIn('测试审计', output['reason'])
                    self.assertNotIn('Test audit:', output['reason'])

    def test_tools_reasoning_and_prior_turn_answers_cannot_supply_markers(self):
        cases = [
            ('PLANNER_RESPONSE', '', {'thinking': COMPLETE}),
            ('PLANNER_RESPONSE', COMPLETE, {'tool_calls': [{'name': 'run_command'}]}),
            ('GENERIC', COMPLETE, {'status': 'DONE'}),
            ('SYSTEM_MESSAGE', COMPLETE, {}),
            ('PLANNER_RESPONSE', COMPLETE, {'status': 'ERROR'}),
        ]
        for i, (kind, content, fields) in enumerate(cases):
            self.append('USER_INPUT', f'Request {i}')
            self.append('PLANNER_RESPONSE', COMPLETE)
            self.append('USER_INPUT', f'New request {i}')
            self.hook(conversationId=f'case-{i}')
            self.append(kind, content, **fields)
            self.assertEqual(self.hook(conversationId=f'case-{i}')[0]['decision'], 'continue')

    def test_invalid_metadata_and_unreadable_transcript_do_not_claim_success(self):
        for fields in ({'conversationId': ''}, {'workspacePaths': []}, {'workspacePaths': ['relative']}):
            output, stderr = self.hook(**fields)
            self.assertEqual(output, {})
            self.assertIn('audit unavailable', stderr)
        output, _ = self.hook(transcriptPath=str(self.workspace / 'absent.jsonl'))
        self.assertEqual(output['decision'], 'continue')

    def test_registration_validates_custom_command_and_rolls_back_on_failure(self):
        marker = self.bundle / 'previous-installation'
        marker.write_text('keep')
        command = str(self.home / "company agy's $binary")
        with patch.object(Path, 'home', return_value=self.home), patch.object(installer.shutil, 'which', return_value=command), patch.object(installer.subprocess, 'run') as run, contextlib.redirect_stdout(io.StringIO()):
            installer.install_antigravity(self.home, False, command, 'zh')
        self.assertEqual(run.call_args_list[0].args[0], [command, 'plugin', 'validate', '--strict', str(self.bundle)])
        self.assertEqual(run.call_args_list[1].args[0], [command, 'plugin', 'install', str(self.bundle)])
        marker.write_text('keep')
        with patch.object(Path, 'home', return_value=self.home), patch.object(installer.shutil, 'which', return_value=command), patch.object(installer.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, command)):
            with self.assertRaises(subprocess.CalledProcessError):
                installer.install_antigravity(self.home, False, command)
        self.assertEqual(marker.read_text(), 'keep')

    def test_cli_custom_command_and_single_target(self):
        result = subprocess.run(['python3', str(ROOT / 'install.py'), '--target', 'antigravity',
                                 '--home', str(self.home), '--antigravity-command', 'company-agy',
                                 '--skip-antigravity-install', '--language', 'zh'],
                                capture_output=True, text=True, check=True)
        self.assertIn('company-agy plugin install', result.stdout)
        self.assertFalse((self.home / '.claude').exists())
        self.assertFalse((self.home / '.agents').exists())
        self.assertTrue((self.bundle / 'skills/doc-phase-guard-init/SKILL.md').exists())


if __name__ == '__main__':
    unittest.main()
