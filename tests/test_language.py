#!/usr/bin/env python3
"""Language selection, installed hook behavior, and native feedback regressions."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / 'src/doc_phase_guard_hook.py'
COMPLETE = ('Completion audit: Completed all tasks\n'
            'Documentation audit: No update needed - No affected documentation.\n'
            'Test audit: Reviewed - Normal, boundary, and error cases verified.')
CHINESE = ('完成度审计：已完成所有任务\n文档审计：无需更新 - 无必要文档变更。\n'
           '测试审计：已核查 - 已核对正常、边界和异常用例。')


class LanguageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='guard-language-')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.home = self.base / "home with space's $value"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('DOC_PHASE_GUARD_')}
        self.env['DOC_PHASE_GUARD_STATE_DIR'] = str(self.base / 'state')

    def install(self, *args, check=True):
        return subprocess.run([
            'python3', str(ROOT / 'install.py'), '--target', 'all', '--home', str(self.home),
            '--skip-codex-add', '--skip-dsh-add', *args,
        ], text=True, capture_output=True, check=check, env=self.env)

    def hook(self, command=None, **event):
        value = {'hook_event_name': 'Stop', 'session_id': 'language-test', 'cwd': str(self.base), **event}
        result = subprocess.run(command or ['python3', str(HOOK)], input=json.dumps(value),
                                text=True, capture_output=True, check=True, env=self.env)
        return json.loads(result.stdout)

    def commands(self):
        codex = self.home / 'plugins/doc-phase-guard'
        settings = json.loads((self.home / '.claude/settings.json').read_text())
        claude = settings['hooks']['Stop'][0]['hooks'][0]['command']
        return {
            'codex': [str(codex / 'scripts/doc_phase_guard_hook.py')],
            'claude': ['sh', '-c', claude],
            'dsh': ['python3', str(self.home / '.dsh/plugins/doc-phase-guard/lib/doc_phase_guard_hook.py')],
        }

    def assert_language(self, text, language):
        if language == 'en':
            self.assertNotRegex(text, r'[\u4e00-\u9fff]')
        else:
            self.assertRegex(text, r'[\u4e00-\u9fff]')
            self.assertNotIn('Test guard', text)
            self.assertNotIn('Test audit:', text)

    def test_all_installed_hosts_default_explicit_languages_and_reinstall(self):
        versions = {}
        for choice in (None, 'zh', 'en'):
            language = choice or 'en'
            with self.subTest(language=choice):
                self.install(*(['--language', choice] if choice else []))
                manifest = self.home / 'plugins/doc-phase-guard/.codex-plugin/plugin.json'
                versions[language] = json.loads(manifest.read_text())['version']
                for host, command in self.commands().items():
                    session = f'{host}-{choice}'
                    start = self.hook(command, hook_event_name='SessionStart', session_id=session)
                    text = start['hookSpecificOutput']['additionalContext']
                    self.assert_language(text, language)
                    first = self.hook(command, session_id=session, last_assistant_message='Done.')
                    self.assertEqual(first['decision'], 'block')
                    self.assert_language(first['reason'], language)
                    retry = self.hook(command, session_id=session, stop_hook_active=True,
                                      last_assistant_message='Still no audit.')
                    self.assertEqual(retry['decision'], 'block')
                    self.assert_language(retry['reason'], language)
                    for output in (first, retry):
                        for required in ('docs/index.md', 'AGENT_GOAL.md', 'mock'):
                            self.assertIn(required, output['reason'])
                    self.assertLess(len(retry['reason']), len(first['reason']))
                    answer = COMPLETE if language == 'en' else CHINESE
                    allowed = self.hook(command, session_id=session, stop_hook_active=True,
                                        last_assistant_message=answer)
                    self.assertTrue(allowed['suppressOutput'])
        self.assertNotEqual(versions['en'], versions['zh'])
        settings = json.loads((self.home / '.claude/settings.json').read_text())
        for event in ('Stop', 'SessionStart'):
            self.assertEqual(len(settings['hooks'][event]), 1)

    def test_invalid_language_fails_before_writes(self):
        result = self.install('--language', '../fr', check=False)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.home.exists())

    def test_stop_and_retry_are_self_contained_without_startup_context(self):
        requirements = {
            'en': ('category indexes', 'pending requirements', 'acceptance criteria',
                   'normal, boundary, and error', 'mocks', 'repeatability',
                   'weaken assertions', 'full suite', 'actual commands',
                   'Plan Mode', 'latest confirmed conversation', 'AGENT_GOAL.md'),
            'zh': ('分类索引', '未实现', '验收条件', '正常、边界、异常',
                   'mock', '稳定可重复', '削弱断言', '全量', '实际命令',
                   'Plan Mode', '最新确认的对话', 'AGENT_GOAL.md'),
        }
        for language, phrases in requirements.items():
            self.env['DOC_PHASE_GUARD_LANGUAGE'] = language
            for attempt in range(2):
                with self.subTest(language=language, attempt=attempt):
                    output = self.hook(session_id='standalone-' + language,
                                       last_assistant_message='No audit yet.')
                    self.assertEqual(output['decision'], 'block')
                    prompt = output['reason']
                    self.assert_language(prompt, language)
                    for phrase in (*phrases, 'AGENTS.md', 'docs/index.md'):
                        self.assertIn(phrase, prompt)
                    self.assertEqual(prompt.count('docs/index.md'), 1)
                    self.assertNotIn('doc_phase_guard_current_goal', prompt)
            self.assertFalse((self.base / 'AGENT_GOAL.md').exists())

    def test_stop_reads_configured_goal_and_refreshes_it_on_retry(self):
        self.env['DOC_PHASE_GUARD_GLOBAL_GOAL_FILE'] = 'PROJECT_GOAL.md'
        goal = self.base / 'PROJECT_GOAL.md'
        goal.write_text('Implement the confirmed login rules.')
        first = self.hook(last_assistant_message='Done.')['reason']
        self.assertIn('PROJECT_GOAL.md', first)
        self.assertIn('Implement the confirmed login rules.', first)
        self.assertIn('<doc_phase_guard_current_goal source="overall-goal">', first)
        self.assertNotIn('{GOAL_FILE}', first)
        retry = self.hook(last_assistant_message='Not reviewed.')['reason']
        self.assertIn('Implement the confirmed login rules.', retry)
        goal.write_text('Implement login and session expiry.')
        changed = self.hook(last_assistant_message=COMPLETE, stop_hook_active=True)
        self.assertEqual(changed['decision'], 'block')
        self.assertIn('Implement login and session expiry.', changed['reason'])
        self.assertNotIn('Implement the confirmed login rules.', changed['reason'])

    def test_language_switch_requires_a_fresh_audit(self):
        self.assertEqual(self.hook(last_assistant_message=COMPLETE)['decision'], 'block')
        self.assertTrue(self.hook(last_assistant_message=COMPLETE, stop_hook_active=True)['suppressOutput'])
        self.env['DOC_PHASE_GUARD_LANGUAGE'] = 'zh'
        switched = self.hook(last_assistant_message=COMPLETE, stop_hook_active=True)
        self.assertEqual(switched['decision'], 'block')
        self.assert_language(switched['reason'], 'zh')
        self.assertTrue(self.hook(last_assistant_message=CHINESE, stop_hook_active=True)['suppressOutput'])

    def test_claude_scopes_keep_their_own_language(self):
        self.install('--language', 'zh')
        user_command = self.commands()['claude']
        project = self.base / 'project'
        self.install('--target', 'claude', '--language', 'en', '--claude-scope', 'project',
                     '--project-dir', str(project))
        project_settings = json.loads((project / '.claude/settings.json').read_text())
        project_command = ['sh', '-c', project_settings['hooks']['Stop'][0]['hooks'][0]['command']]
        self.assert_language(self.hook(user_command, hook_event_name='SessionStart')['hookSpecificOutput']['additionalContext'], 'zh')
        self.assert_language(self.hook(project_command, hook_event_name='SessionStart')['hookSpecificOutput']['additionalContext'], 'en')

    def test_english_audits_preserve_validation_and_chinese_compatibility(self):
        invalid = [
            COMPLETE.replace('Reviewed - Normal, boundary, and error cases verified.', 'Incomplete - Missing tests.'),
            COMPLETE + '\n测试审计：已核查 - 重复的结论。',
            COMPLETE + '\nCompletion audit: Externally blocked - No network.',
            '```text\n' + COMPLETE + '\n```',
            '> ' + COMPLETE.replace('\n', '\n> '),
            COMPLETE.replace('No affected documentation.', '<reason>'),
            COMPLETE.replace('No affected documentation.', ''),
        ]
        blocked = [COMPLETE.replace('Completed all tasks', status + ' - Specific condition.')
                   for status in ('Needs user input', 'Externally blocked', 'Stopped by user')]
        for i, answer in enumerate(invalid + [COMPLETE, CHINESE] + blocked):
            with self.subTest(answer=answer):
                session = f'declarations-{i}'
                self.assertEqual(self.hook(session_id=session, last_assistant_message=answer)['decision'], 'block')
                result = self.hook(session_id=session, last_assistant_message=answer, stop_hook_active=True)
                if answer in invalid:
                    self.assertEqual(result['decision'], 'block')
                else:
                    self.assertTrue(result['suppressOutput'])

    def test_native_claude_feedback_does_not_reset_retry_budget(self):
        self.env['DOC_PHASE_GUARD_ENABLE_SESSION_GOAL'] = '1'
        for language in ('en', 'zh'):
            self.env['DOC_PHASE_GUARD_LANGUAGE'] = language
            transcript = self.base / f'{language}.jsonl'
            def append(role, text, meta=False):
                with transcript.open('a') as stream:
                    stream.write(json.dumps({'type': role, 'isMeta': meta,
                                             'message': {'role': role, 'content': text}}) + '\n')
            append('user', 'Implement the feature.')
            event = {'session_id': language, 'transcript_path': str(transcript)}
            for index in range(4):
                append('assistant', 'Not audited yet.')
                result = self.hook(**event, stop_hook_active=index > 0)
                if index < 3:
                    self.assertEqual(result['decision'], 'block')
                    append('user', 'Stop hook feedback:\n' + result['reason'], True)
                else:
                    self.assertNotIn('decision', result)
                    self.assert_language(result['systemMessage'], language)
            append('user', 'Continue the feature.')
            first = self.hook(**event)
            self.assertEqual(first['decision'], 'block')
            append('user', 'Stop hook feedback:\n' + first['reason'], True)
            append('assistant', COMPLETE if language == 'en' else CHINESE)
            self.assertTrue(self.hook(**event, stop_hook_active=True)['suppressOutput'])

    def test_source_defaults_to_english_and_raw_feedback_is_not_a_new_request(self):
        self.assert_language(self.hook(hook_event_name='SessionStart')['hookSpecificOutput']['additionalContext'], 'en')
        for language in ('en', 'zh'):
            self.env['DOC_PHASE_GUARD_LANGUAGE'] = language
            transcript = self.base / f'raw-{language}.jsonl'
            transcript.write_text(json.dumps({'role': 'user', 'content': 'Review changes.'}) + '\n')
            event = {'session_id': f'raw-{language}', 'transcript_path': str(transcript)}
            result = self.hook(**event)
            with transcript.open('a') as stream:
                stream.write(json.dumps({'role': 'user', 'content': result['reason']}) + '\n')
                stream.write(json.dumps({'role': 'assistant', 'content': COMPLETE}) + '\n')
            self.assertTrue(self.hook(**event, stop_hook_active=True)['suppressOutput'])


if __name__ == '__main__':
    unittest.main()
