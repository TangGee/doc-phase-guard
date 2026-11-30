#!/usr/bin/env python3
"""Custom executable and configuration-directory installation regressions."""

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
spec = importlib.util.spec_from_file_location('guard_installer', ROOT / 'install.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class CustomInstallTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='guard-custom-install-')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.home = self.base / 'home'
        self.capture = self.base / 'arguments.json'

    def executable(self, name, exit_code=0):
        path = self.base / name
        path.write_text(
            '#!/usr/bin/env python3\n'
            'import json, os, pathlib, sys\n'
            f'pathlib.Path({str(self.capture)!r}).write_text(json.dumps('
            '{"args": sys.argv[1:], "dsh_home": os.environ.get("DSH_HOME")}))\n'
            f'sys.exit({exit_code})\n'
        )
        path.chmod(0o755)
        return str(path)

    def test_custom_executable_paths_are_passed_as_single_arguments(self):
        command = self.executable("company tool's $value")
        with patch.object(Path, 'home', return_value=self.home), contextlib.redirect_stdout(io.StringIO()):
            installer.install_codex(self.home, False, command)
            self.assertEqual(json.loads(self.capture.read_text())['args'], ['plugin', 'add', 'doc-phase-guard@personal'])
            dsh_home = self.home / 'company-dsh'
            installer.install_dsh(self.home, dsh_home, 'headless', False, command)
        result = json.loads(self.capture.read_text())
        self.assertEqual(result['args'], ['plugin', '--profile', 'headless', 'add', f'file:{dsh_home}/plugins/doc-phase-guard'])
        self.assertEqual(result['dsh_home'], str(dsh_home))

    def test_command_name_is_resolved_from_path(self):
        self.executable('ducx')
        with patch.object(Path, 'home', return_value=self.home), patch.dict(os.environ, {'PATH': str(self.base) + os.pathsep + os.environ['PATH']}), contextlib.redirect_stdout(io.StringIO()):
            installer.install_codex(self.home, False, 'ducx')
        self.assertEqual(json.loads(self.capture.read_text())['args'], ['plugin', 'add', 'doc-phase-guard@personal'])

    def test_missing_custom_commands_do_not_fall_back_to_defaults(self):
        output = io.StringIO()
        with patch.object(Path, 'home', return_value=self.home), patch.object(installer.shutil, 'which', return_value=None) as which, patch.object(installer.subprocess, 'run') as run, contextlib.redirect_stdout(output):
            installer.install_codex(self.home, False, 'missing-ducx')
            installer.install_dsh(self.home, self.home / '.dsh', 'web', False, 'missing-dsh')
        self.assertEqual([call.args[0] for call in which.call_args_list], ['missing-ducx', 'missing-dsh'])
        run.assert_not_called()
        self.assertIn('missing-ducx plugin add', output.getvalue())
        self.assertIn('missing-dsh plugin --profile web add', output.getvalue())

    def test_custom_command_failures_propagate(self):
        command = self.executable('failed-command', 7)
        with patch.object(Path, 'home', return_value=self.home), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(subprocess.CalledProcessError) as failure:
                installer.install_codex(self.home, False, command)
            self.assertEqual(failure.exception.returncode, 7)
            with self.assertRaises(subprocess.CalledProcessError) as failure:
                installer.install_dsh(self.home, self.home / '.dsh', 'web', False, command)
            self.assertEqual(failure.exception.returncode, 7)

    def test_custom_claude_directory_preserves_existing_configuration(self):
        for scope in ('user', 'project', 'local'):
            with self.subTest(scope=scope):
                directory = self.base / f'company claude {scope}'
                directory.mkdir()
                filename = 'settings.local.json' if scope == 'local' else 'settings.json'
                settings = directory / filename
                settings.write_text(json.dumps({'permissions': {'allow': ['Read']}, 'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'keep-hook'}]}]}}))
                foreign = directory / 'skills/keep/SKILL.md'
                foreign.parent.mkdir(parents=True)
                foreign.write_text('keep skill')
                for _ in range(2):
                    with contextlib.redirect_stdout(io.StringIO()):
                        installer.install_claude(self.home, scope, self.base / 'project', directory)
                data = json.loads(settings.read_text())
                self.assertEqual(data['permissions'], {'allow': ['Read']})
                self.assertEqual(len(data['hooks']['Stop']), 2)
                self.assertEqual(len(data['hooks']['SessionStart']), 1)
                self.assertEqual(foreign.read_text(), 'keep skill')
                self.assertTrue((directory / 'skills/doc-phase-guard-init/SKILL.md').is_file())
        self.assertFalse((self.home / '.claude').exists())
        self.assertFalse((self.base / 'project/.claude').exists())

    def test_cli_forwards_all_overrides_and_skip_output(self):
        directory = self.base / 'custom-claude'
        result = subprocess.run([
            'python3', str(ROOT / 'install.py'), '--target', 'all', '--home', str(self.home),
            '--codex-command', 'ducx', '--dsh-command', 'company-dsh',
            '--claude-config-dir', str(directory), '--skip-codex-add', '--skip-dsh-add',
        ], text=True, capture_output=True, check=True)
        self.assertIn('ducx plugin add', result.stdout)
        self.assertIn('company-dsh plugin --profile web add', result.stdout)
        self.assertTrue((directory / 'settings.json').is_file())
        self.assertFalse((self.home / '.claude').exists())

    def test_empty_commands_fail_before_installation(self):
        for flag in ('--codex-command', '--dsh-command', '--antigravity-command'):
            result = subprocess.run([
                'python3', str(ROOT / 'install.py'), '--target', 'all', '--home', str(self.home), flag, ' ',
            ], text=True, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(self.home.exists())


if __name__ == '__main__':
    unittest.main()
