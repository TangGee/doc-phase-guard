#!/usr/bin/env python3
"""Behavioral regression tests for documentation, testing, and completion audits."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / 'src' / 'doc_phase_guard_hook.py'
TWO_AUDITS = '完成度审计：已完成所有任务\n文档审计：无需更新 - 本轮只做内部验证。'
TEST_REVIEWED = '测试审计：已核查 - tests/test_login.py 覆盖登录、退出及会话过期，已补齐边界断言，本轮未运行测试。'
COMPLETE = TWO_AUDITS + '\n' + TEST_REVIEWED


def msg(role: str, text: str) -> dict:
    return {
        'type': 'response_item',
        'payload': {'type': 'message', 'role': role, 'content': [{'type': 'text', 'text': text}]},
    }


class HookTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix='doc-phase-guard-test-')
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.workspace = self.base / 'workspace'
        self.workspace.mkdir()
        self.state = self.base / 'state'
        self.transcript = self.base / 'transcript.jsonl'
        self.transcript.touch()
        self.environment = {
            key: value for key, value in os.environ.items()
            if not key.startswith('DOC_PHASE_GUARD_')
        }
        self.environment['DOC_PHASE_GUARD_STATE_DIR'] = str(self.state)
        self.environment['DOC_PHASE_GUARD_LANGUAGE'] = 'zh'
        self.append(msg('user', '完成登录和退出，并覆盖会话过期。'))

    def append(self, *items: dict) -> None:
        with self.transcript.open('a', encoding='utf-8') as handle:
            for item in items:
                handle.write(json.dumps(item, ensure_ascii=False) + '\n')

    def run_hook(self, *, claude: bool = False, **fields) -> dict:
        event = {
            'hook_event_name': 'Stop', 'session_id': 'test-session',
            'cwd': str(self.workspace), 'transcript_path': str(self.transcript), **fields,
        }
        env = self.environment.copy()
        if claude:
            env['DOC_PHASE_GUARD_ENABLE_SESSION_GOAL'] = '1'
        result = subprocess.run(
            ['python3', str(HOOK)], input=json.dumps(event), text=True,
            capture_output=True, check=True, env=env, timeout=5,
        )
        return json.loads(result.stdout)

    def goal_path(self, session: str = 'test-session') -> Path:
        return self.state / (hashlib.sha256(session.encode()).hexdigest() + '.json')

    def goal(self) -> str:
        if not self.goal_path().exists():
            return ''
        return json.loads(self.goal_path().read_text()).get('goal', '')

    def begin_audit(self, *, claude: bool = False, answer: str = '工作已完成。') -> dict:
        self.append(msg('assistant', answer))
        result = self.run_hook(claude=claude)
        self.assertEqual(result.get('decision'), 'block')
        self.append(msg('user', '<hook_prompt>' + result['reason'] + '</hook_prompt>'))
        return result

    def test_session_start_provides_selected_context_without_writes(self) -> None:
        for claude in (False, True):
            for source in ('startup', 'resume', 'clear', 'compact', 'fork'):
                with self.subTest(claude=claude, source=source):
                    before = self.transcript.read_bytes()
                    result = self.run_hook(claude=claude, hook_event_name='SessionStart', source=source)
                    self.assertNotIn('decision', result)
                    context = result['hookSpecificOutput']
                    self.assertEqual(context['hookEventName'], 'SessionStart')
                    self.assertIn('单元测试', context['additionalContext'])
                    self.assertNotIn('unit tests', context['additionalContext'])
                    self.assertIn('Plan Mode', context['additionalContext'])
                    self.assertNotIn('完成度审计：', context['additionalContext'])
                    self.assertFalse(self.state.exists())
                    self.assertEqual(list(self.workspace.iterdir()), [])
                    self.assertEqual(self.transcript.read_bytes(), before)

    def test_session_start_does_not_read_transcript_or_clear_saved_goal(self) -> None:
        self.append(msg('user', '/doc-phase-guard 保留当前目标。'))
        self.begin_audit(claude=True)
        state_before = {path.name: path.read_bytes() for path in self.state.iterdir()}
        fifo = self.base / 'unreadable-transcript'
        os.mkfifo(fifo)
        result = self.run_hook(
            claude=True, hook_event_name='SessionStart', source='compact',
            transcript_path=str(fifo), collaboration_mode={'mode': 'plan'},
        )
        self.assertIn('additionalContext', result['hookSpecificOutput'])
        self.assertEqual({path.name: path.read_bytes() for path in self.state.iterdir()}, state_before)

    def test_session_start_does_not_satisfy_stop_audit(self) -> None:
        self.run_hook(hook_event_name='SessionStart', source='startup')
        self.append(msg('assistant', COMPLETE))
        first = self.run_hook()
        self.assertEqual(first['decision'], 'block')
        self.assertIn('单元测试', first['reason'])
        self.assertNotIn('unit tests', first['reason'])
        self.append(msg('user', '<hook_prompt>' + first['reason'] + '</hook_prompt>'))
        self.append(msg('assistant', '继续核对测试。'))
        retry = self.run_hook()
        self.assertEqual(retry['decision'], 'block')
        self.assertIn('测试审计', retry['reason'])
        self.assertNotIn('unit tests', retry['reason'])
        self.append(msg('assistant', COMPLETE))
        self.assertTrue(self.run_hook()['suppressOutput'])

    def test_plan_permission_does_not_force_execution_audit(self) -> None:
        self.append(msg('assistant', '仅确认验收场景和待补测试。'))
        for claude in (False, True):
            with self.subTest(claude=claude):
                self.assertTrue(self.run_hook(claude=claude, permission_mode='plan')['suppressOutput'])

    def test_initialization_command_is_not_a_session_goal_command(self) -> None:
        self.append(msg('user', '/doc-phase-guard 保留项目目标。'))
        self.begin_audit(claude=True)
        self.append(msg('user', '/doc-phase-guard-init 只初始化使用文档。'), msg('assistant', '开始核对文档。'))
        self.run_hook(claude=True)
        self.assertEqual(self.goal(), '保留项目目标。')

    def test_two_audits_no_longer_satisfy_stop_or_clear_goal(self) -> None:
        for claude in (False, True):
            with self.subTest(claude=claude):
                self.append(msg('user', '/doc-phase-guard 核对已澄清的登录规则。'))
                self.begin_audit(claude=claude, answer=TWO_AUDITS)
                self.append(msg('assistant', TWO_AUDITS))
                result = self.run_hook(claude=claude, stop_hook_active=True)
                self.assertEqual(result['decision'], 'block')
                self.assertIn('测试审计', result['reason'])
                if claude:
                    self.assertEqual(self.goal(), '核对已澄清的登录规则。')
                self.append(msg('assistant', COMPLETE))
                self.assertTrue(self.run_hook(claude=claude)['suppressOutput'])

    def test_invalid_test_declarations_cannot_complete_goal(self) -> None:
        self.append(msg('user', '/doc-phase-guard 完成必要测试。'))
        invalid = (
            '',
            '测试审计：已核查',
            '测试审计：已核查 -',
            '测试审计：已核查 - ...',
            '测试审计：已核查 - <原因>',
            '测试审计：已核查 - <evidence>',
            '测试审计：无需更新 - <reason>',
            '测试审计：已通过 - python3 -m unittest 全部通过，未核对需求覆盖。',
            '测试审计：无需执行 - 本轮没有运行测试。',
            '测试审计：通过 - unit tests passed',
            '测试审计：未完成 - 未补齐边界用例。',
            '```text\n' + TEST_REVIEWED + '\n```',
            '~~~text\n' + TEST_REVIEWED + '\n~~~',
            '> ' + TEST_REVIEWED,
            '    ' + TEST_REVIEWED,
            '- ' + TEST_REVIEWED,
            TEST_REVIEWED + '\n' + TEST_REVIEWED,
            TEST_REVIEWED + '\n测试审计：未完成 - 仍缺少过期会话用例。',
        )
        for index, declaration in enumerate(invalid):
            with self.subTest(declaration=declaration):
                self.append(msg('user', f'继续核对第 {index} 项测试。'))
                self.begin_audit(claude=True)
                self.append(msg('assistant', TWO_AUDITS + '\n' + declaration))
                self.assertEqual(self.run_hook(claude=True)['decision'], 'block')
                self.assertEqual(self.goal(), '完成必要测试。')

    def test_case_review_without_execution_and_english_evidence_are_accepted(self) -> None:
        for declaration in (
            TEST_REVIEWED,
            '测试审计：无需更新 - 本轮仅解释既有验收条件，现有用例已覆盖会话过期，无需修改。',
            '测试审计: 已核查 - tests/test_login.py covers login, logout, and expiry; boundary assertions updated; tests not run.',
            '测试审计: 无需更新 - Explanation only; existing tests cover unchanged behavior; no case updates needed.',
        ):
            with self.subTest(declaration=declaration):
                self.append(msg('user', declaration))
                self.begin_audit()
                self.append(msg('assistant', TWO_AUDITS + '\n' + declaration))
                self.assertTrue(self.run_hook()['suppressOutput'])

    def test_review_complete_with_execution_blocked_preserves_goal(self) -> None:
        self.append(msg('user', '/doc-phase-guard 修复登录并运行相关回归。'))
        self.begin_audit(claude=True)
        self.append(msg('assistant', (
            '完成度审计：外部阻塞 - 本轮要求执行的回归测试缺少依赖。\n'
            '文档审计：无需更新 - 需求未改变。\n' + TEST_REVIEWED
        )))
        self.assertTrue(self.run_hook(claude=True)['suppressOutput'])
        self.assertEqual(self.goal(), '修复登录并运行相关回归。')

    def test_previous_test_policy_state_requires_new_review(self) -> None:
        self.begin_audit()
        path = next(self.state.glob('*.json'))
        state = json.loads(path.read_text())
        state['scope'] = hashlib.sha256(
            json.dumps([2, state['request_id'], '', ''], ensure_ascii=False).encode()
        ).hexdigest()
        state['attempts'] = 3
        state['status'] = '已完成所有任务'
        path.write_text(json.dumps(state))
        self.append(msg('assistant', TWO_AUDITS + '\n测试审计：已通过 - 测试全部通过。'))
        result = self.run_hook(stop_hook_active=True)
        self.assertEqual(result['decision'], 'block')
        self.assertIn('测试审计：已核查', result['reason'])
        self.assertEqual(json.loads(path.read_text())['attempts'], 1)

    def test_test_status_and_completion_combinations(self) -> None:
        self.append(msg('user', '/doc-phase-guard 测试通过后再完成目标。'))
        for completion in ('已完成所有任务', '需要用户交互', '外部阻塞', '用户要求停止'):
            for testing in ('已核查', '无需更新', '未完成'):
                with self.subTest(completion=completion, testing=testing):
                    goal = f'核对组合 {completion} {testing}'
                    self.append(msg('user', '/doc-phase-guard ' + goal))
                    self.begin_audit(claude=True)
                    reason = '' if completion == '已完成所有任务' else ' - 具体停止原因。'
                    self.append(msg('assistant', (
                        f'完成度审计：{completion}{reason}\n'
                        '文档审计：无需更新 - 未改变文档范围。\n'
                        f'测试审计：{testing} - 具体用例覆盖范围及维护结论。'
                    )))
                    result = self.run_hook(claude=True)
                    if completion == '已完成所有任务' and testing == '未完成':
                        self.assertEqual(result.get('decision'), 'block')
                        self.assertEqual(self.goal(), goal)
                    else:
                        self.assertTrue(result.get('suppressOutput'))
                        self.assertEqual(self.goal(), '' if completion == '已完成所有任务' else goal)

    def test_incomplete_case_review_retry_limit_preserves_goal(self) -> None:
        self.append(msg('user', '/doc-phase-guard 补齐过期会话用例。'))
        self.begin_audit(claude=True)
        for _ in range(2):
            self.append(msg('assistant', TWO_AUDITS + '\n测试审计：未完成 - 缺少过期会话断言。'))
            self.assertEqual(self.run_hook(claude=True)['decision'], 'block')
        result = self.run_hook(claude=True)
        self.assertIn('审计未通过', result['systemMessage'])
        self.assertEqual(self.goal(), '补齐过期会话用例。')

    def test_policy_upgrade_reaudits_old_exhausted_state(self) -> None:
        self.begin_audit()
        path = next(self.state.glob('*.json'))
        state = json.loads(path.read_text())
        state['scope'] = hashlib.sha256(
            json.dumps([state['request_id'], '', ''], ensure_ascii=False).encode()
        ).hexdigest()
        state['attempts'] = 3
        state['status'] = '已完成所有任务'
        path.write_text(json.dumps(state))
        self.append(msg('assistant', TWO_AUDITS))
        result = self.run_hook(stop_hook_active=True)
        self.assertEqual(result['decision'], 'block')
        self.assertIn('测试审计', result['reason'])
        self.assertEqual(json.loads(path.read_text())['attempts'], 1)

    def test_plan_defers_testing_until_execution_and_blockers_preserve_it(self) -> None:
        self.append(msg('assistant', '仅确认用例计划。'))
        self.assertTrue(self.run_hook(permission_mode='plan')['suppressOutput'])
        self.append(msg('user', '实现已确认功能。'), msg('assistant', TWO_AUDITS))
        first = self.run_hook()
        self.assertEqual(first['decision'], 'block')
        self.assertIn('此前规划阶段的测试审计尚未完成', first['reason'])
        self.append(msg('user', '<hook_prompt>' + first['reason'] + '</hook_prompt>'))
        self.append(msg('assistant', '完成度审计：外部阻塞 - 测试源码不可访问。\n文档审计：无需更新 - 未改变需求。\n测试审计：未完成 - 无法核对现有用例。'))
        self.assertTrue(self.run_hook()['suppressOutput'])
        self.append(msg('user', '测试源码已提供，继续。'), msg('assistant', COMPLETE))
        result = self.run_hook()
        self.assertIn('此前规划阶段的测试审计尚未完成', result['reason'])
        self.append(msg('user', '<hook_prompt>' + result['reason'] + '</hook_prompt>'), msg('assistant', COMPLETE))
        self.assertTrue(self.run_hook()['suppressOutput'])
        self.append(msg('user', '解释结果。'), msg('assistant', COMPLETE))
        self.assertNotIn('此前规划阶段的测试审计尚未完成', self.run_hook()['reason'])

    def test_initial_markers_do_not_skip_goal_reminder(self) -> None:
        (self.workspace / 'AGENT_GOAL.md').write_text('必须完成登录和退出。', encoding='utf-8')
        result = self.begin_audit(answer=COMPLETE)
        self.assertIn('必须完成登录和退出。', result['reason'])
        self.append(msg('assistant', COMPLETE))
        self.assertTrue(self.run_hook()['suppressOutput'])

    def test_success_requires_actual_continuation(self) -> None:
        self.append(msg('assistant', COMPLETE))
        self.assertEqual(self.run_hook()['decision'], 'block')
        self.assertEqual(self.run_hook()['decision'], 'block')
        self.assertTrue(self.run_hook(stop_hook_active=True)['suppressOutput'])

    def test_new_user_request_requires_new_audit(self) -> None:
        self.begin_audit()
        self.append(msg('assistant', COMPLETE))
        self.assertTrue(self.run_hook()['suppressOutput'])
        self.append(msg('user', '现在补充管理员登录。'), msg('assistant', COMPLETE))
        self.assertEqual(self.run_hook()['decision'], 'block')

    def test_identical_later_user_request_requires_new_audit(self) -> None:
        self.begin_audit()
        self.append(msg('assistant', COMPLETE))
        self.assertTrue(self.run_hook()['suppressOutput'])
        self.append(msg('user', '完成登录和退出，并覆盖会话过期。'), msg('assistant', COMPLETE))
        self.assertEqual(self.run_hook()['decision'], 'block')

    def test_goal_change_invalidates_audit(self) -> None:
        goal = self.workspace / 'AGENT_GOAL.md'
        goal.write_text('实现登录。', encoding='utf-8')
        self.begin_audit()
        goal.write_text('实现登录和退出。', encoding='utf-8')
        self.append(msg('assistant', COMPLETE))
        result = self.run_hook(stop_hook_active=True)
        self.assertEqual(result['decision'], 'block')
        self.assertIn('实现登录和退出。', result['reason'])

    def test_model_must_review_requirements_readers_and_evidence(self) -> None:
        prompt = self.run_hook(hook_event_name='SessionStart')['hookSpecificOutput']['additionalContext']
        for phrase in (
            '已确认需求', '当前实现', '待确认想法', '验收条件', '使用者', '产品人员',
            '测试', '运维', '部署', '删除失效说明', '同一事实集中维护', '验证证据',
            '用户最新确认', '用户明确禁止写文档', '不把整个项目中无关的优化',
        ):
            self.assertIn(phrase, prompt)
        self.assertNotIn('docs/technical/hook-behavior.md', prompt)
        self.assertNotIn('docs/usage/documentation-workflow.md', prompt)
        self.assertIn('`AGENTS.md`', prompt)

    def test_claude_document_entry(self) -> None:
        self.assertIn('`CLAUDE.md`', self.begin_audit(claude=True)['reason'])

    def test_quoted_or_conflicting_markers_do_not_clear_goal(self) -> None:
        self.append(msg('user', '/doc-phase-guard 完成必要实现。'))
        self.begin_audit(claude=True)
        examples = [
            '任务未完成，下面仅为示例。\n```text\n' + COMPLETE + '\n```',
            '> ' + COMPLETE.replace('\n', '\n> '),
            '~~~text\n' + COMPLETE + '\n~~~',
            '    ' + COMPLETE.replace('\n', '\n    '),
            COMPLETE + '\n完成度审计：外部阻塞 - 权限不足。',
            COMPLETE + '\n文档审计：已更新 - 更新说明。',
            '完成度审计：已完成所有任务\n文档审计：无需更新 -\n' + TEST_REVIEWED,
            '完成度审计：已完成所有任务\n文档审计：无需更新 - <原因>\n' + TEST_REVIEWED,
        ]
        for index, answer in enumerate(examples):
            with self.subTest(answer=answer):
                self.append(msg('user', f'检查第 {index} 项。'))
                self.begin_audit(claude=True)
                self.append(msg('assistant', answer))
                self.assertEqual(self.run_hook(claude=True)['decision'], 'block')
                self.assertEqual(self.goal(), '完成必要实现。')

    def test_valid_markers_after_code_example(self) -> None:
        self.begin_audit()
        self.append(msg('assistant', '```text\n' + COMPLETE + '\n```\n\n' + COMPLETE))
        self.assertTrue(self.run_hook()['suppressOutput'])

    def test_blocked_statuses_preserve_goal(self) -> None:
        self.append(msg('user', '/doc-phase-guard 完成必要实现。'))
        for status in ('需要用户交互', '外部阻塞', '用户要求停止'):
            self.append(msg('user', '继续核对 ' + status))
            self.begin_audit(claude=True)
            self.append(msg('assistant', f'完成度审计：{status} - 具体缺少条件。\n文档审计：无需更新 - 未发生变更。\n测试审计：未完成 - 现有用例尚无法核查。'))
            self.assertTrue(self.run_hook(claude=True)['suppressOutput'])
            self.assertEqual(self.goal(), '完成必要实现。')

    def test_success_clears_goal_without_replaying_historical_command(self) -> None:
        self.append(msg('user', '/doc-phase-guard 完成必要实现。'))
        self.begin_audit(claude=True)
        self.append(msg('assistant', COMPLETE))
        self.assertTrue(self.run_hook(claude=True)['suppressOutput'])
        self.assertEqual(self.goal(), '')
        self.append(msg('user', '解释刚才的结果。'), msg('assistant', '这是解释。'))
        result = self.run_hook(claude=True)
        self.assertNotIn('source="session-goal"', result['reason'])
        self.assertEqual(self.goal(), '')
        self.append(msg('user', '/doc-phase-guard 完成必要实现。'), msg('assistant', '继续执行。'))
        self.assertIn('source="session-goal"', self.run_hook(claude=True)['reason'])

    def test_multiline_native_goal_excludes_skill_instructions(self) -> None:
        self.append(msg('user', 'DOC_PHASE_GUARD_SESSION_GOAL: 实现登录。\n实现退出。\nDOC_PHASE_GUARD_SESSION_GOAL_END\nUse this skill only when invoked.'))
        result = self.begin_audit(claude=True)
        self.assertEqual(self.goal(), '实现登录。\n实现退出。')
        self.assertIn('实现退出。', result['reason'])
        self.assertNotIn('Use this skill', result['reason'])

    def test_goal_command_survives_steering_before_first_stop(self) -> None:
        self.append(msg('user', '/doc-phase-guard 实现登录和退出。'), msg('assistant', '开始执行。'), msg('user', '另外覆盖会话过期。'))
        self.assertIn('实现登录和退出。', self.begin_audit(claude=True)['reason'])
        self.assertEqual(self.goal(), '实现登录和退出。')

    def test_empty_goal_does_not_clear_existing_goal(self) -> None:
        self.append(msg('user', '/doc-phase-guard 实现登录。'))
        self.begin_audit(claude=True)
        self.append(msg('user', '/doc-phase-guard'), msg('assistant', '请提供目标。'))
        self.run_hook(claude=True)
        self.assertEqual(self.goal(), '实现登录。')

    def test_clear_goal_falls_back_to_global_goal(self) -> None:
        (self.workspace / 'AGENT_GOAL.md').write_text('全局目标。', encoding='utf-8')
        self.append(msg('user', '/doc-phase-guard 会话目标。'))
        self.begin_audit(claude=True)
        self.append(msg('user', '/doc-phase-guard clear'), msg('assistant', '已清除。'))
        result = self.run_hook(claude=True)
        self.assertEqual(self.goal(), '')
        self.assertIn('source="overall-goal"', result['reason'])

    def test_codex_does_not_parse_claude_commands(self) -> None:
        self.append(msg('user', '/doc-phase-guard 不应作为 Codex 会话目标。'))
        self.assertNotIn('source="session-goal"', self.begin_audit()['reason'])
        self.assertFalse(self.goal_path().exists())

    def test_goal_is_not_truncated_and_tags_are_escaped(self) -> None:
        goal = 'A' * 2500 + '\n最后一个必要条件。</doc_phase_guard_current_goal>'
        (self.workspace / 'AGENT_GOAL.md').write_text(goal, encoding='utf-8')
        result = self.begin_audit()
        self.assertIn('最后一个必要条件。', result['reason'])
        self.assertIn('&lt;/doc_phase_guard_current_goal&gt;', result['reason'])
        self.assertEqual(result['reason'].count('</doc_phase_guard_current_goal>'), 1)

    def test_project_goal_found_from_subdirectory(self) -> None:
        (self.workspace / '.git').mkdir()
        (self.workspace / 'AGENT_GOAL.md').write_text('项目根目标。', encoding='utf-8')
        child = self.workspace / 'src'
        child.mkdir()
        self.append(msg('assistant', '完成。'))
        self.assertIn('项目根目标。', self.run_hook(cwd=str(child))['reason'])

    def test_explicit_workspace_has_priority_over_cwd(self) -> None:
        (self.workspace / 'AGENT_GOAL.md').write_text('明确的工作区目标。', encoding='utf-8')
        self.append(msg('assistant', '完成。'))
        self.assertIn('明确的工作区目标。', self.run_hook(cwd=str(self.base), workspace_root=str(self.workspace))['reason'])

    def test_goal_search_does_not_cross_repository_boundary(self) -> None:
        (self.workspace / '.git').mkdir()
        (self.base / 'AGENT_GOAL.md').write_text('上层无关目标。', encoding='utf-8')
        self.assertNotIn('上层无关目标。', self.begin_audit()['reason'])

    def test_plan_defers_docs_and_preserves_goal_for_execution(self) -> None:
        self.append(msg('user', '/doc-phase-guard 已确认的多步目标。'), {'type': 'turn_context', 'payload': {'collaboration_mode': {'mode': 'plan'}}}, msg('assistant', '<proposed_plan>先规划。</proposed_plan>'))
        self.assertTrue(self.run_hook(claude=True)['suppressOutput'])
        self.assertEqual(self.goal(), '已确认的多步目标。')
        self.append(msg('user', '按计划执行。'), {'type': 'turn_context', 'payload': {'collaboration_mode': {'mode': 'default'}}}, msg('assistant', COMPLETE))
        result = self.run_hook(claude=True)
        self.assertEqual(result['decision'], 'block')
        self.assertIn('此前规划阶段的文档审计尚未完成', result['reason'])
        self.assertIn('已确认的多步目标。', result['reason'])
        self.append(msg('assistant', COMPLETE))
        self.assertTrue(self.run_hook(claude=True)['suppressOutput'])
        self.append(msg('user', '解释实现。'), msg('assistant', '说明。'))
        self.assertNotIn('此前规划阶段', self.run_hook(claude=True)['reason'])

    def test_plan_markup_only_bypasses_without_mode_metadata(self) -> None:
        self.append(msg('assistant', '<proposed_plan>计划。</proposed_plan>'))
        self.assertTrue(self.run_hook()['suppressOutput'])
        self.assertEqual(self.run_hook(collaboration_mode={'mode': 'default'})['decision'], 'block')

    def test_tool_payload_cannot_set_plan_mode(self) -> None:
        self.append({'type': 'response_item', 'payload': {'type': 'function_call_output', 'output': {'collaboration_mode': {'mode': 'plan'}}}}, msg('assistant', '解释完成。'))
        self.assertEqual(self.run_hook()['decision'], 'block')

    def test_retry_limit_does_not_clear_goal_or_report_success(self) -> None:
        self.append(msg('user', '/doc-phase-guard 尚未完成的目标。'))
        self.begin_audit(claude=True)
        for _ in range(2):
            self.append(msg('assistant', '还在说明，没有有效结论。'))
            self.assertEqual(self.run_hook(claude=True, stop_hook_active=True)['decision'], 'block')
        result = self.run_hook(claude=True, stop_hook_active=True)
        self.assertNotIn('decision', result)
        self.assertIn('审计未通过', result['systemMessage'])
        self.assertEqual(self.goal(), '尚未完成的目标。')
        self.append(msg('user', '继续处理这个目标。'), msg('assistant', '准备继续。'))
        self.assertEqual(self.run_hook(claude=True)['decision'], 'block')

    def test_session_resume_and_isolation(self) -> None:
        self.append(msg('user', '/doc-phase-guard 恢复时保留的目标。'))
        self.begin_audit(claude=True)
        self.transcript = self.base / 'resumed.jsonl'
        self.append(msg('user', '继续'), msg('assistant', '继续执行。'))
        self.assertIn('恢复时保留的目标。', self.run_hook(claude=True)['reason'])
        self.assertNotIn('恢复时保留的目标。', self.run_hook(claude=True, session_id='another-session')['reason'])

    def test_goal_and_audit_state_permissions(self) -> None:
        self.append(msg('user', '/doc-phase-guard 目标。'))
        self.begin_audit(claude=True)
        self.assertEqual(stat.S_IMODE(self.state.stat().st_mode), 0o700)
        for path in self.state.glob('*.json'):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.goal_path().chmod(0o644)
        self.state.chmod(0o755)
        self.run_hook(claude=True)
        self.assertEqual(stat.S_IMODE(self.goal_path().stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.state.stat().st_mode), 0o700)

    def test_symlink_goal_not_followed(self) -> None:
        self.state.mkdir()
        outside = self.base / 'outside.json'
        outside.write_text('{"goal": "不应读取的目标。"}', encoding='utf-8')
        outside.chmod(0o644)
        self.goal_path().symlink_to(outside)
        self.assertNotIn('不应读取的目标。', self.begin_audit(claude=True)['reason'])
        self.assertEqual(stat.S_IMODE(outside.stat().st_mode), 0o644)

    def test_fifo_goal_does_not_block(self) -> None:
        self.state.mkdir()
        os.mkfifo(self.goal_path())
        self.begin_audit(claude=True)
        self.assertTrue(stat.S_ISFIFO(self.goal_path().stat().st_mode))

    def test_invalid_state_encoding_does_not_crash(self) -> None:
        self.state.mkdir()
        self.goal_path().write_bytes(b'\xff')
        self.begin_audit(claude=True)

    def test_state_failure_is_visible_and_does_not_follow_symlink(self) -> None:
        outside = self.base / 'outside-state'
        outside.mkdir()
        self.state.symlink_to(outside, target_is_directory=True)
        self.append(msg('assistant', COMPLETE))
        result = self.run_hook()
        self.assertIn('无法保存', result['systemMessage'])
        self.assertEqual(list(outside.iterdir()), [])

    def test_oversized_final_record_keeps_valid_footer(self) -> None:
        self.begin_audit()
        self.append(msg('assistant', 'A' * 121000 + '\n' + COMPLETE))
        self.assertTrue(self.run_hook()['suppressOutput'])

    def test_large_tool_output_does_not_invalidate_issued_audit(self) -> None:
        self.begin_audit()
        self.append({'type': 'response_item', 'payload': {'type': 'function_call_output', 'output': 'A' * 650000}})
        self.append(msg('assistant', COMPLETE))
        self.assertTrue(self.run_hook()['suppressOutput'])

    def test_raw_hook_prompt_does_not_become_new_user_request(self) -> None:
        self.append(msg('assistant', '完成。'))
        result = self.run_hook()
        self.append(msg('user', result['reason']), msg('assistant', COMPLETE))
        self.assertTrue(self.run_hook()['suppressOutput'])

    def test_hook_continuation_turn_id_does_not_override_real_user_request(self) -> None:
        self.append(msg('assistant', '完成。'))
        result = self.run_hook(turn_id='initial')
        self.append(msg('user', '<hook_prompt>' + result['reason'] + '</hook_prompt>'), msg('assistant', COMPLETE))
        self.assertTrue(self.run_hook(turn_id='continuation')['suppressOutput'])

    def test_claude_tool_results_are_not_user_requests_or_answers(self) -> None:
        self.begin_audit(claude=True)
        self.append({'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'content': COMPLETE}]}})
        self.append({'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': COMPLETE}]}})
        self.assertTrue(self.run_hook(claude=True)['suppressOutput'])

    def test_tool_input_is_not_final_answer(self) -> None:
        self.begin_audit(claude=True)
        self.append({'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'tool_use', 'input': {'text': COMPLETE}}]}})
        self.assertEqual(self.run_hook(claude=True)['decision'], 'block')

    def test_user_markers_cannot_substitute_for_assistant(self) -> None:
        self.append(msg('user', COMPLETE))
        self.assertEqual(self.run_hook()['decision'], 'block')

    def test_subagent_cannot_clear_parent_goal(self) -> None:
        self.append(msg('user', '/doc-phase-guard 父会话目标。'))
        self.begin_audit(claude=True)
        self.append(msg('assistant', COMPLETE))
        self.run_hook(claude=True, hook_event_name='SubagentStop', agent_id='child')
        self.append(msg('assistant', COMPLETE))
        self.run_hook(claude=True, hook_event_name='SubagentStop', agent_id='child')
        self.assertEqual(self.goal(), '父会话目标。')

    def test_other_and_invalid_events_are_allowed_without_state(self) -> None:
        for name in ('Other', ''):
            self.assertTrue(self.run_hook(hook_event_name=name)['suppressOutput'])
        self.assertFalse(self.state.exists())

    def test_dsh_uses_host_message_ids_without_a_transcript(self) -> None:
        self.environment['DOC_PHASE_GUARD_AGENT'] = 'dsh'
        event = {
            'transcript_path': '', 'request_id': 'request-1', 'assistant_message_id': 'answer-1',
            'turn_id': '1', 'last_assistant_message': COMPLETE,
        }
        self.assertEqual(self.run_hook(**event)['decision'], 'block')
        self.assertEqual(self.run_hook(**event)['decision'], 'block')
        event['assistant_message_id'] = 'answer-2'
        self.assertTrue(self.run_hook(**event)['suppressOutput'])
        event['turn_id'] = '2'
        self.assertTrue(self.run_hook(**event)['suppressOutput'])
        event['request_id'] = 'request-2'
        self.assertEqual(self.run_hook(**event)['decision'], 'block')

    def test_dsh_audits_are_isolated_from_codex(self) -> None:
        event = {'transcript_path': '', 'turn_id': '1', 'last_assistant_message': COMPLETE}
        self.assertEqual(self.run_hook(**event)['decision'], 'block')
        self.assertTrue(self.run_hook(**event, stop_hook_active=True)['suppressOutput'])
        self.environment['DOC_PHASE_GUARD_AGENT'] = 'dsh'
        self.assertEqual(self.run_hook(**event, stop_hook_active=True)['decision'], 'block')


if __name__ == '__main__':
    unittest.main()
